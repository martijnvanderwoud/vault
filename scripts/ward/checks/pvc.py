"""PVC-check: het gebruik van de persistent volume claims die op de k3s-nodes gemount zijn (PKI-1162).

Per k3s-node `sudo -n df -P -a`, en daarvan alleen de mounts van CSI-volumes
(`/var/lib/kubelet/pods/<pod>/volumes/kubernetes.io~csi/pvc-<uuid>/mount`). `-a` omdat `df` zonder
`-a` van een device dat twee keer gemount is (de pod-mount en de globalmount van de CSI-driver) er
maar één toont, en dat is niet altijd de pod-mount. Root is nodig: zonder kan `df` de mounts onder
`/var/lib/kubelet/pods` niet lezen. Een PVC zonder pod is nergens gemount en valt erbuiten; een PVC
die niet over CSI gaat (zoals local-path) staat op `/` en valt onder de check `schijf`.

De namen (`namespace/naam`) komen uit `sudo -n k3s kubectl get pv` op de server-node van elk cluster,
over SSH: geen tunnel en geen lokale poorten. Welke node dat is, staat per cluster in de referentie
(`clusters`); de nodes van een cluster zijn de hosts die beginnen met `<cluster>-k3s-`.

`warn` vanaf de drempel `warn`, `alarm` vanaf `alarm` (in procenten). `warn` ook bij een node die
niet antwoordt, uitvoer die niet te lezen is, een PVC waarvan de naam niet te vinden is (de uuid
blijft dan in de details staan) en een k3s-node van een cluster dat niet in de referentie staat.

Een PVC kan eigen drempels hebben (PKI-1173), in `per_pvc` in de referentie, met als sleutel
`cluster/namespace/naam`: dezelfde `namespace/naam` komt in meer clusters voor. Een override die niet
klopt, is een fout; een override voor een PVC die niet in `kubectl get pv` staat, is `warn`, met de
sleutel als subject.

Per node kunnen meerdere PVC's een bevinding hebben. De details beginnen daarom met de fingerprint: per
bevinding de band of de reden, zonder percentage, gescheiden door `; `. Daarna `` | `` en het
percentage en wat er vrij is. `fingerprint` geeft alleen het deel voor `` | ``, en alleen dat telt als
verandering: een PVC die in dezelfde band blijft, start niet elke dag een sessie met Ward.
"""
import re

import ssh

NAAM = 'pvc'
DF = 'sudo -n df -P -a'
KUBECTL = ('sudo -n k3s kubectl get pv --no-headers '
           '-o custom-columns=PV:.metadata.name,NS:.spec.claimRef.namespace,PVC:.spec.claimRef.name')
MOUNT = re.compile(r'^/var/lib/kubelet/pods/[^/]+/volumes/kubernetes\.io~csi/(pvc-[0-9a-f-]+)/mount$')
SCHEIDING = ' | '
UITKOMSTEN = ['ok', 'warn', 'alarm']


def band(drempel):
    return '%d%% of meer' % drempel


def laatste_regel(*teksten, standaard='geen uitvoer'):
    for tekst in teksten:
        regels = tekst.strip().splitlines()
        if regels:
            return regels[-1]
    return standaard


def df_lezen(stdout):
    """({pv: (procent, vrij in bytes)}, fouten) uit de uitvoer van DF. Alleen de pod-mounts van
    CSI-volumes; een PV die op meer pods gemount is, telt één keer."""
    volumes, fouten = {}, []
    for regel in stdout.splitlines()[1:]:
        velden = regel.split()
        if len(velden) < 6:
            continue
        gevonden = MOUNT.match(velden[5])
        if not gevonden:
            continue
        capaciteit, vrij = velden[4], velden[3]
        if not capaciteit.endswith('%') or not capaciteit[:-1].isdigit() or not vrij.isdigit():
            fouten.append('regel van df niet te lezen: %s' % regel.strip())
            continue
        volumes[gevonden.group(1)] = (int(capaciteit[:-1]), int(vrij) * 1024)
    return volumes, fouten


def namen_lezen(returncode, stdout, stderr):
    """{pv: 'namespace/naam'} uit de uitvoer van KUBECTL, of (None, reden) als die niet te lezen is.
    Een PV zonder claim (`<none>`) krijgt geen naam."""
    if returncode != 0:
        return None, '%s (exit %d)' % (laatste_regel(stderr, stdout), returncode)
    namen = {}
    for regel in stdout.splitlines():
        velden = regel.split()
        if not velden:
            continue
        if len(velden) != 3:
            return None, 'regel van kubectl niet te lezen: %s' % regel.strip()
        pv, namespace, claim = velden
        if '<none>' not in (namespace, claim):
            namen[pv] = '%s/%s' % (namespace, claim)
    return namen, None


def samenvatten(bevindingen, ok_tekst):
    """(uitkomst, details) uit een lijst (uitkomst, fingerprint, detail) voor één node."""
    niet_ok = sorted((b for b in bevindingen if b[0] != 'ok'), key=lambda b: (-UITKOMSTEN.index(b[0]), b[1]))
    if not niet_ok:
        return 'ok', ok_tekst
    uitkomst = niet_ok[0][0]
    return uitkomst, '%s%s%s' % ('; '.join(b[1] for b in niet_ok), SCHEIDING,
                                 '; '.join(b[2] for b in niet_ok))


def drempels_controleren(wat, drempels):
    if not drempels['warn'] < drempels['alarm']:
        raise ValueError('%s: drempel warn (%s) moet onder alarm (%s) liggen' % (
            wat, drempels['warn'], drempels['alarm']))


def per_pvc_lezen(referentie):
    """{cluster: {'namespace/naam': drempels}} uit `per_pvc`. Een override die niet klopt, is een fout."""
    result = {cluster: {} for cluster in referentie['clusters']}
    for sleutel, drempels in referentie.get('per_pvc', {}).items():
        wat = 'pvc.per_pvc %s' % sleutel
        delen = sleutel.split('/')
        if len(delen) != 3 or not all(delen):
            raise ValueError('%s: de sleutel moet cluster/namespace/naam zijn' % wat)
        cluster, naam = delen[0], '/'.join(delen[1:])
        if cluster not in result:
            raise ValueError('%s: cluster %s staat niet in pvc.clusters' % (wat, cluster))
        if set(drempels) != {'warn', 'alarm'}:
            raise ValueError('%s: precies warn en alarm verwacht, niet %s' % (wat, ', '.join(sorted(drempels)) or 'niets'))
        drempels_controleren(wat, drempels)
        result[cluster][naam] = drempels
    return result


def beoordeel(uitvoer, namen, namen_fout, referentie, per_pvc):
    """(uitkomst, details) voor één node: `uitvoer` is (returncode, stdout, stderr) van DF, `namen`
    de namen van zijn cluster of None, met de reden in `namen_fout`, en `per_pvc` de eigen drempels
    van PVC's in zijn cluster."""
    returncode, stdout, stderr = uitvoer
    if returncode == 255:
        return 'warn', 'onbereikbaar: %s' % laatste_regel(stderr, standaard='onbekende ssh-fout')
    if returncode != 0:
        return 'warn', 'uitvoer van df niet te lezen (exit %d): %s' % (returncode, laatste_regel(stderr, stdout))
    volumes, fouten = df_lezen(stdout)
    bevindingen = [('warn', 'uitvoer van df niet te lezen', fout) for fout in fouten]
    if volumes and namen is None:
        bevindingen.append(('warn', 'namen van de PVC\'s niet op te halen', namen_fout))
    gebruik = []
    for pv, (procent, vrij) in sorted(volumes.items()):
        naam = (namen or {}).get(pv)
        if namen is not None and naam is None:
            bevindingen.append(('warn', 'naam onbekend: %s' % pv, '%s staat niet (met een claim) in kubectl get pv' % pv))
        wie = naam or pv
        tekst = '%s %d%% (%.1f GB vrij)' % (wie, procent, vrij / 1e9)
        gebruik.append(tekst)
        drempels = per_pvc.get(naam, referentie)
        if procent >= drempels['alarm']:
            bevindingen.append(('alarm', '%s: %s' % (band(drempels['alarm']), wie), tekst))
        elif procent >= drempels['warn']:
            bevindingen.append(('warn', '%s: %s' % (band(drempels['warn']), wie), tekst))
    return samenvatten(bevindingen, ', '.join(gebruik) or 'geen PVC\'s gemount')


def fingerprint(details):
    """Wat telt als verandering: het deel voor de scheiding, zonder percentages."""
    return details.partition(SCHEIDING)[0]


def clusters_van(hosts, clusters):
    """({node: cluster}, [k3s-nodes zonder cluster in de referentie])."""
    nodes, onbekend = {}, []
    for host in hosts:
        cluster = next((c for c in clusters if host.startswith('%s-k3s-' % c)), None)
        if cluster:
            nodes[host] = cluster
        elif '-k3s-' in host:
            onbekend.append(host)
    return nodes, onbekend


def check(hosts, referentie):
    drempels_controleren('pvc', referentie)
    if not referentie['clusters']:
        raise ValueError('pvc: geen clusters in de referentie')
    per_pvc = per_pvc_lezen(referentie)
    nodes, onbekend = clusters_van(hosts, referentie['clusters'])

    namen = {}  # cluster: (namen of None, reden)
    servers = {c: s for c, s in referentie['clusters'].items() if s in hosts}
    for cluster, server in referentie['clusters'].items():
        if server not in hosts:
            namen[cluster] = (None, 'server-node %s staat niet in %s' % (server, ssh.SSH_CONFIG))
        elif server not in nodes:
            namen[cluster] = (None, 'server-node %s is geen node van %s' % (server, cluster))
    uitvoer_servers = ssh.op_alle(list(servers.values()), KUBECTL) if servers else {}
    for cluster, server in servers.items():
        if cluster not in namen:
            gelezen, reden = namen_lezen(*uitvoer_servers[server])
            namen[cluster] = (gelezen, reden and 'kubectl op %s: %s' % (server, reden))

    result = {host: beoordeel(uitvoer, *namen[nodes[host]], referentie, per_pvc[nodes[host]])
              for host, uitvoer in ssh.op_alle(list(nodes), DF).items()}
    for host in onbekend:
        result[host] = ('warn', 'k3s-node van een cluster dat niet in de referentie staat (pvc.clusters)')
    for cluster, overrides in per_pvc.items():
        gelezen, reden = namen[cluster]
        for naam in overrides:
            if gelezen is None:
                details = 'eigen drempels niet te controleren%s%s' % (SCHEIDING, reden)
            elif naam not in gelezen.values():
                details = 'eigen drempels voor een PVC die niet in kubectl get pv staat (pvc.per_pvc)'
            else:
                continue
            result['%s/%s' % (cluster, naam)] = ('warn', details)
    return result
