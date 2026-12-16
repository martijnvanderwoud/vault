"""Publieke certificaten: wat elke publieke hostnaam van de ingresses echt serveert (PKI-1181).

De check `certificaten` kijkt naar interne endpoints. Deze kijkt naar de certificaten van Let's Encrypt
die cert-manager ophaalt en Traefik serveert, zodat een mislukte vernieuwing (ACME-challenge, rate limit,
DNS) of een certificaat dat Traefik niet oppakte opvalt voor het verloopt.

Twee delen:

1. Over SSH op de server-node van elk cluster `kubectl get ingress -A -o json`: de hostnamen van de
   ingresses met de ClusterIssuer van dat cluster (`issuer` in de referentie: `pk-infra` bij Pompkracht,
   `infra` bij shared-hosting). Die vergelijkt de check met `hostnamen` in de referentie: een hostnaam erbij
   of weg is `warn`, zoals bij `hosts`. De referentie pas ik met de hand aan. Het subject
   `cluster/ingresses` zegt of de ingresses te lezen waren.
2. Vanaf de laptop een TLS-verbinding met elke hostnaam (subject `cluster/hostnaam`), zoals een client:
   zo tellen DNS, HAProxy en Traefik mee. Met `ssl` van Python, dat ook de keten en de hostnaam
   controleert. Alleen de vervaldatum is niet genoeg: zonder bruikbaar certificaat serveert Traefik zijn
   eigen `TRAEFIK DEFAULT CERT`, en dat is een jaar geldig.

`warn` onder de drempel `warn` (dagen), `alarm` onder `alarm`, en `alarm` bij `verlopen`, `verkeerde
hostnaam` en `niet vertrouwd`. `warn` bij een hostnaam die niet antwoordt of geen TLS-verbinding geeft,
en bij ingresses die niet op te halen zijn: nooit `ok` zonder gecontroleerd certificaat. Een verbinding die
mislukt, krijgt één nieuwe poging, want één hapering van het netwerk is geen bevinding.

De details beginnen bij een bevinding met de band of de reden, dan ` | ` en het aantal dagen, de datum of de
foutmelding; `fingerprint` geeft het deel voor ` | ` (zoals bij `pvc`).
"""
import json
import re
import socket
import ssl
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import ssh

from .certificaten import band
from .pvc import SCHEIDING, laatste_regel, samenvatten

NAAM = 'certificaten-publiek'
COMMANDO = 'sudo -n k3s kubectl get ingress -A -o json'
ANNOTATIE = 'cert-manager.io/cluster-issuer'
HOSTNAAM = re.compile(r'^(?=.{1,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z][a-z0-9-]*[a-z0-9]$')
POORT = 443
TIMEOUT = 10  # seconden per verbinding
WACHTEN = 5  # seconden voor de tweede poging
TEGELIJK = 10
OPENSSL = '/usr/bin/openssl'
# Codes van OpenSSL (X509_V_ERR_*) die een eigen reden krijgen; de rest is `niet vertrouwd`.
VERIFICATIE = {10: 'verlopen', 62: 'verkeerde hostnaam'}


def hostnamen_lezen(stdout, issuer):
    """De hostnamen van de ingresses met deze ClusterIssuer, uit `kubectl get ingress -o json`, of
    ValueError. Uit `tls` en uit `rules`: een host zonder `tls` krijgt geen certificaat, en dat moet
    juist opvallen."""
    try:
        items = json.loads(stdout)['items']
        result = set()
        for item in items:
            if (item['metadata'].get('annotations') or {}).get(ANNOTATIE) != issuer:
                continue
            spec = item['spec']
            namen = [h for tls in spec.get('tls') or [] for h in tls.get('hosts') or []]
            namen += [regel['host'] for regel in spec.get('rules') or [] if regel.get('host')]
            if not namen:
                raise ValueError('ingress %s/%s heeft geen hostnaam' % (
                    item['metadata']['namespace'], item['metadata']['name']))
            result.update(namen)
    except (KeyError, TypeError, AttributeError) as e:
        raise ValueError('onverwachte JSON van kubectl: %r' % e) from e
    return result


def verbinden(hostnaam):
    """De `notAfter` van het geserveerde certificaat, als datum. Een fout van de verbinding of de
    controle komt als exception."""
    context = ssl.create_default_context()
    with socket.create_connection((hostnaam, POORT), timeout=TIMEOUT) as sock, \
            context.wrap_socket(sock, server_hostname=hostnaam) as tls:
        return datetime.fromtimestamp(ssl.cert_time_to_seconds(tls.getpeercert()['notAfter']), timezone.utc)


def meten(hostnaam, referentie, nu):
    """(uitkomst, reden of None, detail) voor één hostnaam."""
    for poging in (1, 2):
        try:
            datum = verbinden(hostnaam)
            break
        except ssl.SSLCertVerificationError as e:
            return 'alarm', VERIFICATIE.get(e.verify_code, 'niet vertrouwd'), e.verify_message
        except OSError as e:  # ook ssl.SSLError, DNS en timeouts
            if poging == 1:
                time.sleep(WACHTEN)
                continue
            reden = 'TLS-verbinding mislukt' if isinstance(e, ssl.SSLError) else 'onbereikbaar'
            return 'warn', reden, str(e) or type(e).__name__
    dagen = (datum - nu).days  # afgerond naar beneden, ook onder nul
    uitkomst, wat = band(dagen, referentie)
    return uitkomst, wat, 'nog %d dagen, tot %s' % (dagen, datum.strftime('%Y-%m-%d %H:%M UTC'))


def beoordeel(hostnaam, verwacht, gevonden, meting):
    """(uitkomst, details) voor één hostnaam. `gevonden` is None als de ingresses niet te lezen waren:
    dan telt alleen de meting."""
    uitkomst, wat, detail = meting
    if gevonden is not None and hostnaam not in gevonden:
        # De ingress is weg, dus wat er nog geserveerd wordt, is een gevolg. Wel in de details.
        return 'warn', 'geen ingress met deze hostnaam en issuer%s%s' % (
            SCHEIDING, '%s: %s' % (wat, detail) if wat else detail)
    if hostnaam not in verwacht:
        nieuw = 'nieuwe hostnaam, niet in de referentie'
        return ('warn', nieuw + SCHEIDING + detail) if uitkomst == 'ok' else (
            uitkomst, '%s; %s%s%s' % (wat, nieuw, SCHEIDING, detail))
    return samenvatten([(uitkomst, wat, detail)], detail)


def ingresses(uitvoer, issuer, verwacht):
    """(uitkomst, details, hostnamen of None) uit (returncode, stdout, stderr) van COMMANDO."""
    returncode, stdout, stderr = uitvoer
    if returncode == 255:
        return 'warn', 'onbereikbaar: %s' % laatste_regel(stderr, standaard='onbekende ssh-fout'), None
    if returncode != 0:
        return 'warn', 'ingresses niet op te halen%s%s (exit %d)' % (
            SCHEIDING, laatste_regel(stderr, stdout), returncode), None
    try:
        gevonden = hostnamen_lezen(stdout, issuer)
    except ValueError as e:
        return 'warn', 'ingresses niet te lezen%s%s' % (SCHEIDING, e), None
    return 'ok', '%d hostnamen met issuer %s, %d in de referentie' % (len(gevonden), issuer, len(verwacht)), gevonden


def fingerprint(details):
    """Wat telt als verandering: het deel voor de scheiding, zonder het aantal dagen."""
    return details.partition(SCHEIDING)[0]


def referentie_controleren(referentie):
    if not 0 < referentie['alarm'] < referentie['warn']:
        raise ValueError('%s: drempel alarm (%s) moet boven 0 en onder warn (%s) liggen' % (
            NAAM, referentie['alarm'], referentie['warn']))
    if not referentie['clusters']:
        raise ValueError('%s: geen clusters in de referentie' % NAAM)
    for cluster, deel in referentie['clusters'].items():
        namen = deel['hostnamen']
        if not deel['issuer'] or not deel['server'] or not namen:
            raise ValueError('%s: server, issuer of hostnamen leeg voor %s' % (NAAM, cluster))
        if len(set(namen)) != len(namen):
            raise ValueError('%s: dubbele hostnaam voor %s' % (NAAM, cluster))
        for naam in namen:
            if not isinstance(naam, str) or not HOSTNAAM.match(naam):
                raise ValueError('%s: onverwachte hostnaam %r voor %s' % (NAAM, naam, cluster))


def check(hosts, referentie, nu=None):
    referentie_controleren(referentie)
    nu = nu or datetime.now(timezone.utc)
    clusters = referentie['clusters']
    servers = [deel['server'] for deel in clusters.values() if deel['server'] in hosts]
    uitvoer = ssh.op_alle(servers, COMMANDO) if servers else {}
    result, te_meten = {}, []
    for cluster, deel in clusters.items():
        subject, server, verwacht = '%s/ingresses' % cluster, deel['server'], deel['hostnamen']
        if server in uitvoer:
            uitkomst, details, gevonden = ingresses(uitvoer[server], deel['issuer'], verwacht)
        else:
            uitkomst, details, gevonden = 'warn', 'server-node %s staat niet in %s' % (server, ssh.SSH_CONFIG), None
        result[subject] = (uitkomst, details)
        for naam in verwacht + sorted((gevonden or set()) - set(verwacht)):
            if HOSTNAAM.match(naam):
                te_meten.append((cluster, naam, verwacht, gevonden))
            else:  # alleen mogelijk bij een naam uit het cluster, zoals een wildcard
                result['%s/%s' % (cluster, naam)] = ('warn', 'nieuwe hostnaam, niet te controleren (wildcard of ongeldig)')
    with ThreadPoolExecutor(max_workers=TEGELIJK) as pool:
        metingen = list(pool.map(lambda t: meten(t[1], referentie, nu), te_meten))
    for (cluster, naam, verwacht, gevonden), meting in zip(te_meten, metingen):
        result['%s/%s' % (cluster, naam)] = beoordeel(naam, verwacht, gevonden, meting)
    return result


def geserveerd(hostnaam):
    """Het certificaat dat `hostnaam` nu serveert, zonder het te controleren, als tekst van openssl: voor
    nagaan.py, want bij een fout in de controle geeft `ssl` het certificaat zelf niet."""
    context = ssl.create_default_context()
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    with socket.create_connection((hostnaam, POORT), timeout=TIMEOUT) as sock:
        adres = sock.getpeername()[0]
        with context.wrap_socket(sock, server_hostname=hostnaam) as tls:
            der = tls.getpeercert(binary_form=True)
    tekst = subprocess.run([OPENSSL, 'x509', '-inform', 'der', '-noout', '-subject', '-issuer', '-serial', '-dates'],
                           input=der, capture_output=True, check=True).stdout.decode()
    return 'adres=%s\n%s' % (adres, tekst)
