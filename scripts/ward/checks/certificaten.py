"""Certificatencheck: de vervaldatum van het TLS-certificaat dat interne endpoints echt serveren (PKI-1156).

Aanleiding (PKI-1153): de `Certificate` `kurrentdb-notifications-tls` bleef `Ready` terwijl KurrentDB
een verlopen certificaat serveerde. cert-manager had het secret vernieuwd, maar de pod las het niet
opnieuw. Daarom kijkt deze check niet naar de `Certificate` of het secret, maar naar wat de pod
serveert.

De endpoints staan per cluster in de referentie (`clusters.<cluster>.endpoints`), als
`namespace/service:poort`, met de server-node van het cluster (`clusters.<cluster>.server`). Per
cluster één SSH-verbinding naar de server-node, die met `sudo -n k3s kubectl get endpointslices` de pods
achter elke service zoekt en van elke pod die klaar is met `openssl s_client` het geserveerde
certificaat leest (`openssl x509 -noout -enddate`). De poort is de poort van de pod: de verbinding
gaat naar het pod-IP, niet naar het ClusterIP, zodat bij meer pods elke pod meetelt. Het subject is
`cluster/namespace/service:poort`, zoals `pompkracht-prd/prd-1/kurrentdb-notifications:2113`.

cert-manager vernieuwt 30 dagen voor het verlopen. Een geserveerd certificaat met minder dagen is dus
niet opnieuw ingelezen. `warn` onder de drempel `warn` (dagen), `alarm` onder `alarm`, en `alarm` met
de band `verlopen` als het al verlopen is. `warn` ook bij een server-node die niet antwoordt, uitvoer
die niet te lezen is, een service zonder pods die klaar zijn, een pod waarvan het certificaat niet te
lezen is en een server-node die niet in `~/.ssh/config` staat: nooit `ok` zonder datum.

Het aantal dagen verandert elke dag. De details beginnen daarom per pod met de band of de reden,
gescheiden door `; `, dan ` | ` en per pod het aantal dagen en de datum; `fingerprint` geeft het deel
voor ` | ` (zoals bij `pvc`). Zo levert een certificaat dat in dezelfde band blijft niet elke dag een
mail op.
"""
import re
from datetime import datetime, timezone

import ssh

from .pvc import SCHEIDING, laatste_regel, samenvatten

NAAM = 'certificaten'
ENDPOINT = re.compile(r'^([a-z0-9]([a-z0-9.-]*[a-z0-9])?)/([a-z0-9]([a-z0-9.-]*[a-z0-9])?):([0-9]{1,5})$')
MARKER = '### '
MAANDEN = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
TIMEOUT = 15  # seconden per pod voor openssl

# Per endpoint: een marker, dan per pod die klaar is `POD <naam> <uitvoer van openssl x509>` op één
# regel, `REGEL <regel>` voor een regel van kubectl zonder IPv4-adres, of één regel `KUBECTL <fout>` als
# kubectl faalt. De pods komen uit de EndpointSlices van de service (`Endpoints` is deprecated sinds
# Kubernetes 1.33, en kubectl zet daar een waarschuwing over op stderr), als `ip,ready,pod`; een pod
# met `ready` `false` telt niet mee, een lege `ready` wel (onbekend telt als klaar, zoals in de API).
# stderr van kubectl komt alleen in de uitvoer als kubectl faalt: dan draait het nog een keer, voor de
# foutmelding. De namen komen uit de referentie en zijn gecontroleerd (ENDPOINT), dus ze kunnen niets
# aan het commando toevoegen. `%(x509)s` zijn de opties van `openssl x509`: hier alleen de vervaldatum,
# in nagaan.py (onderwerp `geserveerd`) meer.
SJABLOON = (
    "slices() { sudo -n k3s kubectl get endpointslices -n \"$1\" -l \"kubernetes.io/service-name=$2\" "
    "-o jsonpath='{range .items[*].endpoints[*]}{.addresses[0]},{.conditions.ready},{.targetRef.name}{\"\\n\"}{end}'; }; "
    "geserveerd() { "
    "echo '%(marker)s'\"$1/$2:$3\"; "
    "pods=$(slices \"$1\" \"$2\" 2>/dev/null) "
    "|| { echo \"KUBECTL $(slices \"$1\" \"$2\" 2>&1 >/dev/null)\" | tr '\\n' ' '; echo; return; }; "
    "echo \"$pods\" | while IFS=, read -r ip klaar pod; do "
    "[ -n \"$ip$klaar$pod\" ] || continue; "
    "case \"$ip\" in ''|*[!0-9.]*) echo \"REGEL $ip,$klaar,$pod\"; continue;; esac; "
    "[ \"$klaar\" = false ] && continue; "
    "uit=$(timeout %(timeout)d openssl s_client -connect \"$ip:$3\" -servername \"$2.$1.svc.cluster.local\" "
    "</dev/null 2>/dev/null | openssl x509 %(x509)s 2>&1); "
    "echo \"POD ${pod:-$ip} $uit\" | tr '\\n' ' '; echo; "
    "done; }; "
)
X509 = '-noout -enddate'


def functie(x509=X509):
    return SJABLOON % {'marker': MARKER, 'timeout': TIMEOUT, 'x509': x509}


def endpoint_lezen(endpoint):
    """(namespace, service, poort) uit `namespace/service:poort`, of ValueError."""
    gevonden = ENDPOINT.match(endpoint) if isinstance(endpoint, str) else None
    if not gevonden or not 0 < int(gevonden.group(5)) < 65536:
        raise ValueError('certificaten: onverwacht endpoint %r, verwacht namespace/service:poort' % (endpoint,))
    return gevonden.group(1), gevonden.group(3), int(gevonden.group(5))


def commando(endpoints):
    """Het commando voor de server-node van één cluster, voor alle endpoints van dat cluster."""
    return functie() + '; '.join('geserveerd %s %s %d' % endpoint_lezen(e) for e in endpoints)


def datum_lezen(tekst):
    """De datum uit `notAfter=Jan 30 08:26:43 2027 GMT` (zo schrijft openssl hem, altijd in het Engels
    en in GMT), of None. Zonder strptime, want `%b` hangt af van de locale."""
    gevonden = re.search(r'notAfter=(\w{3}) +(\d{1,2}) (\d{2}):(\d{2}):(\d{2}) (\d{4}) GMT', tekst)
    if not gevonden or gevonden.group(1) not in MAANDEN:
        return None
    maand, dag, uur, minuut, seconde, jaar = gevonden.groups()
    return datetime(int(jaar), MAANDEN.index(maand) + 1, int(dag), int(uur), int(minuut), int(seconde),
                    tzinfo=timezone.utc)


def uitvoer_lezen(stdout):
    """{endpoint: [regels]} uit de uitvoer van het commando, per marker."""
    result, huidig = {}, None
    for regel in stdout.splitlines():
        if regel.startswith(MARKER):
            huidig = regel[len(MARKER):].strip()
            result[huidig] = []
        elif huidig is not None and regel.strip():
            result[huidig].append(regel.strip())
    return result


def band(dagen, referentie):
    """(uitkomst, band) voor een aantal dagen, of ('ok', None)."""
    if dagen < 0:
        return 'alarm', 'verlopen'
    if dagen < referentie['alarm']:
        return 'alarm', 'minder dan %d dagen' % referentie['alarm']
    if dagen < referentie['warn']:
        return 'warn', 'minder dan %d dagen' % referentie['warn']
    return 'ok', None


def beoordeel(regels, referentie, nu):
    """(uitkomst, details) voor één endpoint, uit zijn regels in de uitvoer."""
    if regels is None:
        return 'warn', 'geen uitvoer voor dit endpoint'
    bevindingen = []
    for regel in regels:
        soort, _, rest = regel.partition(' ')
        if soort == 'KUBECTL':
            return 'warn', 'pods niet op te halen%s%s' % (SCHEIDING, rest.strip() or 'geen foutmelding')
        if soort == 'REGEL':
            bevindingen.append(('warn', 'regel van kubectl niet te lezen', rest.strip()))
            continue
        pod, _, uit = rest.partition(' ')
        if soort != 'POD' or not pod:
            return 'warn', 'uitvoer niet te lezen%s%s' % (SCHEIDING, regel)
        datum = datum_lezen(uit)
        if datum is None:
            bevindingen.append(('warn', 'certificaat niet te lezen: %s' % pod,
                                '%s: %s' % (pod, uit.strip() or 'geen certificaat ontvangen')))
            continue
        dagen = (datum - nu).days  # afgerond naar beneden, ook onder nul
        uitkomst, wat = band(dagen, referentie)
        tekst = '%s: nog %d dagen, tot %s' % (pod, dagen, datum.strftime('%Y-%m-%d %H:%M UTC'))
        bevindingen.append((uitkomst, '%s: %s' % (wat, pod) if wat else pod, tekst))
    if not bevindingen:
        return 'warn', 'geen pods klaar achter de service'
    return samenvatten(bevindingen, '; '.join(b[2] for b in bevindingen))


def fingerprint(details):
    """Wat telt als verandering: het deel voor de scheiding, zonder het aantal dagen."""
    return details.partition(SCHEIDING)[0]


def check(hosts, referentie, nu=None):
    if not 0 < referentie['alarm'] < referentie['warn']:
        raise ValueError('certificaten: drempel alarm (%s) moet boven 0 en onder warn (%s) liggen' % (
            referentie['alarm'], referentie['warn']))
    if not referentie['clusters']:
        raise ValueError('certificaten: geen clusters in de referentie')
    nu = nu or datetime.now(timezone.utc)
    result = {}
    for cluster, deel in referentie['clusters'].items():
        endpoints, server = deel['endpoints'], deel['server']
        if not endpoints:
            raise ValueError('certificaten: geen endpoints voor %s in de referentie' % cluster)
        uit_te_voeren = commando(endpoints)  # controleert ook de endpoints
        subjects = {e: '%s/%s' % (cluster, e) for e in endpoints}
        if server not in hosts:
            for subject in subjects.values():
                result[subject] = ('warn', 'server-node %s staat niet in %s' % (server, ssh.SSH_CONFIG))
            continue
        returncode, stdout, stderr = ssh.op_alle([server], uit_te_voeren)[server]
        if returncode == 255:
            fout = 'onbereikbaar: %s' % laatste_regel(stderr, standaard='onbekende ssh-fout')
            for subject in subjects.values():
                result[subject] = ('warn', fout)
            continue
        gelezen = uitvoer_lezen(stdout)
        for endpoint, subject in subjects.items():
            if returncode != 0 and endpoint not in gelezen:
                result[subject] = ('warn', 'uitvoer niet te lezen (exit %d)%s%s' % (
                    returncode, SCHEIDING, laatste_regel(stderr, stdout)))
            else:
                result[subject] = beoordeel(gelezen.get(endpoint), referentie, nu)
    return result
