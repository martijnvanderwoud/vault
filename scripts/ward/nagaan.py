#!/usr/bin/python3
"""Read-only nagaan op één host, voor Ward: een vast commando per onderwerp, nooit iets anders.

    nagaan.py HOST ONDERWERP [ARGUMENTEN]
    nagaan.py laptop publiek HOSTNAAM

ONDERWERP is een van de sleutels van COMMANDO_S of MET_ARGUMENTEN. HOST moet in ~/.ssh/config staan.
Zo krijgt Ward geen vrije SSH: de allowlist laat alleen dit script toe, en het script kiest het
commando. De onderwerpen in MET_ARGUMENTEN (PKI-1172: herstarts) krijgen namen van een namespace,
pod, container of node, die alleen kleine letters, cijfers, `-` en `.` mogen bevatten (zoals bij Loes,
scripts/loes/logs.py), zodat ze niets aan het commando kunnen toevoegen.
`laptop publiek` (PKI-1181) gaat niet over SSH: het toont het certificaat dat een publieke hostnaam aan
de laptop serveert, alleen voor hostnamen uit data/ward/baseline.json.
Achtergrond: gebieden/werk/pompkracht/bewaking/ward-bewaking/ward-bewaking-logboek.md, stap 3.
"""
import json
import os
import sys
from pathlib import Path

# Met `python3 -I` staat de map van het script niet in sys.path.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(1, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'loes'))
import ssh  # noqa: E402
import logs  # noqa: E402  (scripts/loes/logs.py: veilige namen en het commando voor --previous)
from checks import bareos, certificaten, certificaten_publiek  # noqa: E402

COMMANDO_S = {
    'cpu': "grep -E '^(model name|flags)' /proc/cpuinfo | sort | uniq -c",
    'lscpu': 'lscpu',
    'uname': 'uname -a',
    'uptime': 'uptime',
    'dmi': 'cat /sys/class/dmi/id/sys_vendor /sys/class/dmi/id/product_name 2>/dev/null',
    # sudo alleen als het zonder wachtwoord kan (-n vraagt nooit); anders zonder, en dat staat erbij.
    # Mappen die er niet zijn (geen k3s op de HAProxy-hosts) of die niet leesbaar zijn, geven een
    # foutregel van du in de uitvoer.
    'schijf': ("df -h /; echo; "
               "if sudo -n true 2>/dev/null; then S='sudo -n'; "
               "else S=''; echo '(geen sudo zonder wachtwoord: du telt alleen wat leesbaar is)'; fi; "
               "$S du -xsh /var/lib/rancher/k3s/agent/containerd /var/log 2>&1"),
    # PKI-1162: de gemounte PVC's op een k3s-node, en de PV's en PVC's van het cluster op de
    # server-node (de namen bij de uuid's, de grootte en de storage class).
    'pvc': "sudo -n df -h -a | awk 'NR == 1 || /kubernetes\\.io~csi\\/pvc-/'",
    'pv': 'sudo -n k3s kubectl get pv,pvc -A -o wide',
    # PKI-1172, op de server-node: pods met herstarts (kolom RESTARTS niet 0), de nodes, en de
    # waarschuwingen van het hele cluster.
    'herstarts': "sudo -n k3s kubectl get pods -A -o wide | awk 'NR == 1 || $5 != \"0\"'",
    'nodes': 'sudo -n k3s kubectl get nodes -o wide',
    'events': 'sudo -n k3s kubectl get events -A --field-selector type=Warning --sort-by=.lastTimestamp | tail -n 150',
    # PKI-1156, op een server-node: de Certificates van cert-manager, met de notAfter van het
    # certificaat dat cert-manager in het secret zette en wanneer het vernieuwt. Wijkt NOTAFTER af van
    # wat de pod serveert (`geserveerd`), dan heeft de pod het vernieuwde certificaat niet ingelezen.
    'certificaten': ('sudo -n k3s kubectl get certificates -A -o custom-columns='
                     'NAMESPACE:.metadata.namespace,NAAM:.metadata.name,SECRET:.spec.secretName,'
                     'READY:.status.conditions[0].status,NOTAFTER:.status.notAfter,'
                     'VERNIEUWEN:.status.renewalTime,REVISIE:.status.revision'),
    # PKI-1181, op een server-node: de ingresses met hun issuer en hostnamen, en de lopende en mislukte
    # ACME-orders en -challenges (met de reden), voor een vernieuwing die niet lukt.
    'ingresses': ('sudo -n k3s kubectl get ingress -A -o custom-columns='
                  "'NAMESPACE:.metadata.namespace,NAAM:.metadata.name,"
                  'ISSUER:.metadata.annotations.cert-manager\\.io/cluster-issuer,'
                  "HOSTS:.spec.rules[*].host,TLS:.spec.tls[*].hosts[*]'"),
    'acme': 'sudo -n k3s kubectl get orders.acme.cert-manager.io,challenges.acme.cert-manager.io -A -o wide',
}
# PKI-1172, op de server-node: (namen van de argumenten, commando). De logs van de vorige instantie
# met hetzelfde commando als Loes, beperkt tot de laatste 300 regels.
MET_ARGUMENTEN = {
    'vorige': (('NAMESPACE', 'POD', 'CONTAINER'),
               lambda ns, pod, c: logs.logs_commando(ns, pod, c, vorige=True) + ' --tail=300'),
    'pod': (('NAMESPACE', 'POD'), lambda ns, pod: 'sudo -n k3s kubectl describe pod -n %s %s' % (ns, pod)),
    'podevents': (('NAMESPACE', 'POD'), lambda ns, pod: (
        'sudo -n k3s kubectl get events -n %s --field-selector involvedObject.name=%s --sort-by=.lastTimestamp'
        % (ns, pod))),
    'node': (('NODE',), lambda node: 'sudo -n k3s kubectl describe node %s' % node),
    # PKI-1182, op een server-node: de pools van Bareos met het aantal volumes, zoals de check `bareos`.
    'pools': (('NAMESPACE',), bareos.commando),
    # PKI-1156, op een server-node: het certificaat dat elke pod achter de service serveert, zoals de
    # check `certificaten` het leest, met meer velden.
    'geserveerd': (('NAMESPACE', 'SERVICE', 'POORT'), lambda ns, svc, poort: (
        certificaten.functie('-noout -subject -issuer -serial -dates')
        + 'geserveerd %s %s %d' % certificaten.endpoint_lezen('%s/%s:%s' % (ns, svc, poort)))),
}
STAART = {'vorige', 'events'}  # bij logs telt het eind, niet het begin
MAX = 20000  # tekens per stroom
REFERENTIE = Path(__file__).resolve().parent.parent.parent / 'data/ward/baseline.json'


def gebruik():
    return 'gebruik: nagaan.py laptop publiek HOSTNAAM, nagaan.py HOST {%s}, of nagaan.py HOST %s' % (','.join(COMMANDO_S), ' | '.join(
        '%s %s' % (onderwerp, ' '.join(namen)) for onderwerp, (namen, _) in MET_ARGUMENTEN.items()))


def commando(onderwerp, argumenten):
    """Het commando voor een onderwerp, of SystemExit bij een onbekend onderwerp, het verkeerde aantal
    argumenten of een naam met andere tekens."""
    if onderwerp in COMMANDO_S and not argumenten:
        return COMMANDO_S[onderwerp]
    if onderwerp not in MET_ARGUMENTEN or len(argumenten) != len(MET_ARGUMENTEN[onderwerp][0]):
        raise SystemExit(gebruik())
    try:
        namen = [logs.veilige_naam(a) for a in argumenten]
    except ValueError as e:
        raise SystemExit(str(e)) from e
    return MET_ARGUMENTEN[onderwerp][1](*namen)


def publiek(argumenten):
    """Het certificaat dat een publieke hostnaam aan de laptop serveert. Alleen hostnamen uit de
    referentie: Ward leest uitvoer van hosts, en mag niet met een zelfgekozen naam verbinden."""
    if len(argumenten) != 1:
        raise SystemExit(gebruik())
    clusters = json.loads(REFERENTIE.read_text())[certificaten_publiek.NAAM]['clusters']
    if not any(argumenten[0] in deel['hostnamen'] for deel in clusters.values()):
        raise SystemExit('onbekende hostnaam: %s (niet in %s)' % (argumenten[0], REFERENTIE.name))
    try:
        print(certificaten_publiek.geserveerd(argumenten[0]), end='')
    except OSError as e:
        print('geen certificaat van %s: %s' % (argumenten[0], e))
        return 1
    return 0


def main():
    if len(sys.argv) < 3:
        raise SystemExit(gebruik())
    host, onderwerp, argumenten = sys.argv[1], sys.argv[2], sys.argv[3:]
    if (host, onderwerp) == ('laptop', 'publiek'):
        return publiek(argumenten)
    uit_te_voeren = commando(onderwerp, argumenten)
    if host not in ssh.hosts():
        raise SystemExit('onbekende host: %s (niet in %s)' % (host, ssh.SSH_CONFIG))
    ssh.sleutels_laden()
    returncode, stdout, stderr = ssh.uitvoeren(host, uit_te_voeren)
    print('$ %s  (op %s, exit %d)' % (uit_te_voeren, host, returncode))
    print(stdout[-MAX:] if onderwerp in STAART else stdout[:MAX], end='')
    if stderr.strip():
        print('--- stderr\n' + stderr[:MAX], end='')
    return 0 if returncode == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
