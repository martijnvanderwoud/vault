"""SSH naar de hosts voor Ward: de hostlijst uit ~/.ssh/config en één commando op alle hosts tegelijk.

Geen wachtwoordprompt (BatchMode) en een korte timeout: een host die niet antwoordt, levert een
fout op in plaats van een hangende run. De sleutels komen uit de agent, die ze onder launchd zelf
uit de keychain laadt (UseKeychain en AddKeysToAgent, zie stap 1 in gebieden/werk/pompkracht/bewaking/ward-bewaking/ward-bewaking-logboek.md).
"""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
import fcntl
import subprocess

SSH_CONFIG = Path.home() / '.ssh/config'
SSH_LOCK = Path.home() / '.ward/locks/ssh.lock'  # gedeeld door alle checks, zie ssh_lock
SSH = '/usr/bin/ssh'
OPTIES = ['-o', 'BatchMode=yes', '-o', 'ConnectTimeout=10']
TIMEOUT = 45  # seconden per host, ruim genoeg voor een ProxyJump


def hosts(config=SSH_CONFIG):
    """De `Host`-namen uit de ssh-config zonder wildcard of negatie, in volgorde."""
    result = []
    for regel in Path(config).read_text().splitlines():
        delen = regel.split('#', 1)[0].split()
        if len(delen) < 2 or delen[0].lower() != 'host':
            continue
        for naam in delen[1:]:
            if not any(c in naam for c in '*?!') and naam not in result:
                result.append(naam)
    return result


def uitvoeren(host, commando):
    """(returncode, stdout, stderr) van `commando` op `host`. Returncode 255 is een fout van ssh
    zelf, zoals een onbereikbare host of een geweigerde sleutel."""
    try:
        proc = subprocess.run([SSH] + OPTIES + [host, commando], capture_output=True, text=True,
                              stdin=subprocess.DEVNULL, timeout=TIMEOUT)
    except subprocess.TimeoutExpired:
        return 255, '', 'geen antwoord binnen %d seconden' % TIMEOUT
    return proc.returncode, proc.stdout, proc.stderr


@contextmanager
def ssh_lock(path=None):
    """Wacht op de gedeelde SSH-lock van Ward. Elke check heeft een eigen launchd-job, en die starten
    tegelijk (zelfde tijd, of samen ingehaald na slaapstand). Twee checks die elk 20 hosts tegelijk
    benaderen, zijn te veel verbindingen voor de HAProxy-hosts waar de k3s-nodes via ProxyJump achter
    zitten: die weigeren ze dan of laten ze in een timeout lopen, en dan lijken nodes onbereikbaar
    (PKI-1171). Daarom gaan de checks om de beurt over SSH."""
    path = path or SSH_LOCK
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, 'a+') as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)


def op_alle(hosts, commando):
    """{host: (returncode, stdout, stderr)}, alle hosts tegelijk, met de gedeelde SSH-lock."""
    with ssh_lock(), ThreadPoolExecutor(max_workers=max(1, len(hosts))) as pool:
        return dict(zip(hosts, pool.map(lambda h: uitvoeren(h, commando), hosts)))
