"""Bareos-check: het aandeel van de volumes dat in de Scratch pool zit, per cluster (PKI-1182).

Is `Scratch` leeg en is er geen ander volume te hergebruiken, dan wachten de back-upjobs op een volume
en komen er geen back-ups meer. De check `pvc` ziet dat niet: vrijgegeven volumes houden schijfruimte
bezet tot de dagelijkse truncate (03:50), terwijl ze al wel herbruikbaar zijn.

Dezelfde berekening als het Just recipe `bareos::scratch-pool-usage` (in infra en in shared-hosting):
`NumVols` van `Scratch` gedeeld door de som over alle pools, uit `list pools` in `bconsole`. Over SSH op
de server-node, met `sudo -n k3s kubectl exec` in de Director: geen tunnel en geen kubectl-context. Het
commando ligt vast en leest alleen.

Per cluster staan de server-node, de namespace en de drempels in de referentie (`clusters`). Het
subject is `cluster/namespace/scratch-pool`. Minder is slechter: `warn` onder de drempel `warn`, `alarm`
onder `alarm` (in procenten). `warn` ook bij een server-node die niet antwoordt of niet in
`~/.ssh/config` staat, een fout van kubectl of bconsole, uitvoer die niet te lezen is, geen pool
`Scratch` en nul volumes: nooit `ok` of 0% zonder meting.

De details beginnen bij een bevinding met de band of de reden, dan ` | ` en het percentage of de
foutmelding; `fingerprint` geeft het deel voor ` | ` (zoals bij `pvc`).

De check geeft ook het aantal volumes per pool als metingen. De runner zet die bij elke echte run in
`data/ward/bareos-volumes.csv`, om de groei per pool (zoals `MonthlyPool`) te volgen.
"""
import re

import ssh

from .pvc import SCHEIDING, laatste_regel

NAAM = 'bareos'
POOL = 'Scratch'
METINGEN = ('bareos-volumes.csv', ('cluster', 'namespace', 'pool', 'volumes'))
NAMESPACE = re.compile(r'^[a-z0-9]([a-z0-9-]*[a-z0-9])?$')


def commando(namespace):
    """Het commando voor de server-node: `list pools` in de Director in `namespace`."""
    if not isinstance(namespace, str) or not NAMESPACE.match(namespace):
        raise ValueError('bareos: onverwachte namespace %r' % (namespace,))
    return ('sudo -n k3s kubectl exec -n %s deploy/bareos-director -- '
            'sh -c "echo \'list pools\' | bconsole"' % namespace)


def pools_lezen(stdout):
    """{pool: aantal volumes} uit de tabel van `list pools`, of ValueError. De kolommen komen uit de
    kop, want hun plaats kan per versie verschillen."""
    kop, pools = None, {}
    for regel in stdout.splitlines():
        if not regel.startswith('|'):
            continue
        velden = [v.strip() for v in regel.strip().strip('|').split('|')]
        if kop is None:
            kop = [v.lower() for v in velden]
            if 'name' not in kop or 'numvols' not in kop:
                raise ValueError('geen kolommen Name en NumVols: %s' % regel.strip())
            continue
        if len(velden) != len(kop):
            raise ValueError('regel niet te lezen: %s' % regel.strip())
        aantal = velden[kop.index('numvols')].replace(',', '')  # bconsole schrijft 1,000
        if not aantal.isdigit():
            raise ValueError('aantal volumes niet te lezen: %s' % regel.strip())
        pools[velden[kop.index('name')]] = int(aantal)
    if kop is None:
        raise ValueError('geen tabel met pools: %s' % laatste_regel(stdout))
    if POOL not in pools:
        raise ValueError('geen pool %s' % POOL)
    if not sum(pools.values()):
        raise ValueError('nul volumes in alle pools')
    return pools


def beoordeel(uitvoer, drempels):
    """(uitkomst, details, pools) voor één cluster: `uitvoer` is (returncode, stdout, stderr) van het
    commando, `pools` de aantallen per pool, of {} als die niet te lezen zijn."""
    returncode, stdout, stderr = uitvoer
    if returncode == 255:
        return 'warn', 'onbereikbaar: %s' % laatste_regel(stderr, standaard='onbekende ssh-fout'), {}
    if returncode != 0:
        return 'warn', 'pools niet op te halen%s%s (exit %d)' % (SCHEIDING, laatste_regel(stderr, stdout), returncode), {}
    try:
        pools = pools_lezen(stdout)
    except ValueError as e:
        return 'warn', 'uitvoer van bconsole niet te lezen%s%s' % (SCHEIDING, e), {}
    vrij, totaal = pools[POOL], sum(pools.values())
    tekst = '%.1f%% van de volumes in %s (%d van %d)' % (100 * vrij / totaal, POOL, vrij, totaal)
    for uitkomst in ('alarm', 'warn'):
        if 100 * vrij < drempels[uitkomst] * totaal:
            return uitkomst, 'minder dan %d%% in %s%s%s' % (drempels[uitkomst], POOL, SCHEIDING, tekst), pools
    return 'ok', tekst, pools


def fingerprint(details):
    """Wat telt als verandering: het deel voor de scheiding, zonder het percentage."""
    return details.partition(SCHEIDING)[0]


def check(hosts, referentie):
    """(uitkomsten, metingen), zie METINGEN."""
    if not referentie['clusters']:
        raise ValueError('bareos: geen clusters in de referentie')
    for cluster, deel in referentie['clusters'].items():
        if not 0 < deel['alarm'] < deel['warn'] < 100:
            raise ValueError('bareos: bij %s moet gelden 0 < alarm (%s) < warn (%s) < 100' % (
                cluster, deel['alarm'], deel['warn']))
        commando(deel['namespace'])
    result, metingen = {}, []
    for cluster, deel in referentie['clusters'].items():
        subject, server = '%s/%s/scratch-pool' % (cluster, deel['namespace']), deel['server']
        if server not in hosts:
            result[subject] = ('warn', 'server-node %s staat niet in %s' % (server, ssh.SSH_CONFIG))
            continue
        uitkomst, details, pools = beoordeel(ssh.op_alle([server], commando(deel['namespace']))[server], deel)
        result[subject] = (uitkomst, details)
        metingen += [(cluster, deel['namespace'], pool, aantal) for pool, aantal in sorted(pools.items())]
    return result, metingen
