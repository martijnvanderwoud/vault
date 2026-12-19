"""Logs ophalen voor Loes (PKI-1166): pods en `kubectl logs` op de server-node van productie, over SSH.

Zoals de check `pvc` van Ward: `sudo -n k3s kubectl` over SSH op de server-node, geen lokale
kubeconfig of tunnel. De SSH-instellingen (BatchMode, timeout, de hosts uit ~/.ssh/config) komen
uit scripts/ward/ssh.py.

Elke regel van `kubectl logs --timestamps` begint met de tijd in RFC3339 met nanoseconden, in de
tijdzone van de node: `+01:00` in de winter, `+02:00` in de zomer. Omdat elke regel zijn eigen offset
heeft, is ook het dubbele uur bij de overgang naar wintertijd eenduidig; alles wordt omgerekend
naar nanoseconden sinds epoch.
Die tijd is het beginpunt voor de volgende run, en met pod + container + tijd + regel worden de
regels uit de overlap herkend.
"""
import calendar
import hashlib
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'ward'))
import ssh  # noqa: E402

NAAM = re.compile(r'^[a-z0-9]([a-z0-9.-]*[a-z0-9])?$')  # pods, containers, namespaces, releases
TIJD = re.compile(r'^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})(?:\.(\d{1,9}))?(Z|[+-]\d{2}:\d{2})$')
TIMEOUT = 300  # seconden per aanroep: de eerste run haalt de hele log van een container op
LABEL = 'app.kubernetes.io/instance'
NS = 1_000_000_000


def veilige_naam(naam):
    if not isinstance(naam, str) or not NAAM.match(naam):
        raise ValueError('onverwachte naam voor kubectl: %r' % (naam,))
    return naam


def tijd_lezen(tekst):
    """Nanoseconden sinds epoch uit een tijd van kubectl, zoals `2026-12-07T13:01:02.123456789+01:00`
    of met `Z`."""
    m = TIJD.match(tekst)
    if not m:
        raise ValueError('onverwachte tijd van kubectl: %r' % tekst)
    seconden = calendar.timegm(datetime.strptime(m.group(1), '%Y-%m-%dT%H:%M:%S').timetuple())
    if m.group(3) != 'Z':
        teken = 1 if m.group(3)[0] == '+' else -1
        seconden -= teken * (int(m.group(3)[1:3]) * 3600 + int(m.group(3)[4:6]) * 60)
    return seconden * NS + int((m.group(2) or '').ljust(9, '0'))


def tijd_schrijven(ns):
    """RFC3339 op de seconde naar beneden, voor `--since-time`."""
    return datetime.fromtimestamp(ns // NS, tz=timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def tijd_lokaal(ns):
    return datetime.fromtimestamp(ns // NS, tz=timezone.utc).astimezone().replace(microsecond=0).isoformat()


def regels_lezen(tekst):
    """([(tijd, regel)], fouten): de regels van `kubectl logs --timestamps`. Een regel zonder tijd
    vooraan is een fout, nooit stil overgeslagen."""
    regels, fouten = [], []
    for ruw in tekst.splitlines():
        tijd, _, regel = ruw.partition(' ')
        try:
            regels.append((tijd_lezen(tijd), regel))
        except ValueError:
            fouten.append(ruw[:200])
    return regels, fouten


def sleutel(pod, container, tijd, regel):
    return hashlib.sha1(('%s|%s|%d|%s' % (pod, container, tijd, regel)).encode('utf-8')).hexdigest()[:16]


def pods_commando(namespace, releases):
    return "sudo -n k3s kubectl get pods -n %s -l '%s in (%s)' -o json" % (
        veilige_naam(namespace), LABEL, ','.join(veilige_naam(r) for r in releases))


def logs_commando(namespace, pod, container, sinds=None, vorige=False):
    args = ['sudo -n k3s kubectl logs -n', veilige_naam(namespace), veilige_naam(pod), '-c',
            veilige_naam(container), '--timestamps']
    if sinds is not None:
        args.append('--since-time=%s' % tijd_schrijven(sinds))
    if vorige:
        args.append('--previous')
    return ' '.join(args)


def pods_lezen(tekst, releases):
    """[{pod, release, containers: {naam: herstarts}}] uit `kubectl get pods -o json`. Alleen
    `spec.containers`, geen init-containers."""
    pods = []
    for item in json.loads(tekst)['items']:
        release = item['metadata'].get('labels', {}).get(LABEL)
        if release not in releases:
            raise ValueError('pod %s heeft een onverwachte %s: %r' % (item['metadata']['name'], LABEL, release))
        herstarts = {s['name']: s.get('restartCount', 0) for s in item.get('status', {}).get('containerStatuses') or []}
        pods.append({'pod': veilige_naam(item['metadata']['name']), 'release': release,
                     'containers': {veilige_naam(c['name']): herstarts.get(c['name'], 0)
                                    for c in item['spec']['containers']}})
    return pods


class SshBron:
    """De echte logs: elk commando over SSH op de server-node."""

    def __init__(self, server):
        if server not in ssh.hosts():
            raise ValueError('server-node %s staat niet in %s' % (server, ssh.SSH_CONFIG))
        self.server = server
        ssh.sleutels_laden()

    def uitvoeren(self, commando):
        try:
            proc = subprocess.run([ssh.SSH] + ssh.OPTIES + [self.server, commando], capture_output=True,
                                  text=True, errors='replace', stdin=subprocess.DEVNULL, timeout=TIMEOUT)
        except subprocess.TimeoutExpired:
            return 255, '', 'geen antwoord binnen %d seconden' % TIMEOUT
        return proc.returncode, proc.stdout, proc.stderr

    def pods(self, namespace, releases):
        return self.uitvoeren(pods_commando(namespace, releases))

    def logs(self, namespace, pod, container, sinds, vorige):
        return self.uitvoeren(logs_commando(namespace, pod, container, sinds, vorige))


class BestandBron:
    """Nagemaakte logs uit een JSON-bestand, om te testen zonder SSH:
    `{"pods": <kubectl get pods -o json>, "logs": {"pod/container": "...", "pod/container/vorige": "..."}}`.
    `--since-time` werkt hier zoals bij kubectl: alleen regels vanaf die seconde."""

    def __init__(self, data):
        self.data = data

    def pods(self, namespace, releases):
        return 0, json.dumps(self.data['pods']), ''

    def logs(self, namespace, pod, container, sinds, vorige):
        naam = '%s/%s%s' % (pod, container, '/vorige' if vorige else '')
        if naam not in self.data['logs']:
            return 1, '', 'Error from server (BadRequest): geen logs voor %s' % naam
        regels = self.data['logs'][naam].splitlines()
        if sinds is not None:
            grens = (sinds // NS) * NS
            regels = [r for r in regels if tijd_lezen(r.split(' ', 1)[0]) >= grens]
        return 0, ''.join(r + '\n' for r in regels), ''


def laatste_regel(*teksten):
    for tekst in teksten:
        regels = (tekst or '').strip().splitlines()
        if regels:
            return regels[-1][:300]
    return 'geen uitvoer'
