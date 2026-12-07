#!/usr/bin/python3
"""Read-only nagaan in het productiecluster, voor Loes: een vast kubectl-commando per onderwerp.

    nagaan.py APP ONDERWERP

APP is een applicatie uit data/loes/config.json, ONDERWERP een van de sleutels van COMMANDO_S. Zo
krijgt Loes geen vrije SSH of kubectl: de allowlist laat alleen dit script toe, en het script kiest
het commando, met de server-node en de namespace uit de configuratie.
"""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import logs  # noqa: E402

CONFIG = Path(__file__).resolve().parent.parent.parent / 'data/loes/config.json'
K = 'sudo -n k3s kubectl -n {ns}'
SELECTOR = "-l '%s={release}'" % logs.LABEL
COMMANDO_S = {
    'pods': K + ' get pods -o wide ' + SELECTOR,
    'logs': K + ' logs --timestamps --prefix --tail=300 --max-log-requests=10 ' + SELECTOR,
    'vorige': K + ' logs --timestamps --prefix --tail=300 --previous ' + SELECTOR,
    'events': K + " get events --sort-by=.lastTimestamp | grep -E '^LAST|{release}'",
}
MAX = 40000  # tekens per stroom


def main():
    config = json.loads(CONFIG.read_text())
    if len(sys.argv) != 3 or sys.argv[1] not in config['apps'] or sys.argv[2] not in COMMANDO_S:
        raise SystemExit('gebruik: nagaan.py {%s} {%s}' % (','.join(config['apps']), ','.join(COMMANDO_S)))
    app, onderwerp = sys.argv[1:]
    commando = COMMANDO_S[onderwerp].format(ns=logs.veilige_naam(config['namespace']),
                                            release=logs.veilige_naam(config['apps'][app]['release']))
    returncode, stdout, stderr = logs.SshBron(config['server']).uitvoeren(commando)
    print('$ %s  (op %s, exit %d)' % (commando, config['server'], returncode))
    print(stdout[-MAX:], end='')
    if stderr.strip():
        print('--- stderr\n' + stderr[:MAX], end='')
    return 0 if returncode == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
