"""SSH naar de hosts voor Ward: de hostlijst uit ~/.ssh/config en één commando op alle hosts tegelijk.

Geen wachtwoordprompt (BatchMode) en een korte timeout: een host die niet antwoordt, levert een
fout op in plaats van een hangende run. De sleutels komen uit de agent. Vóór de eerste verbinding
laadt `sleutels_laden` ze daarin uit de macOS-keychain (`ssh-add --apple-load-keychain`) als ze er nog
niet in zitten. Op UseKeychain en AddKeysToAgent alleen (stap 1 in
gebieden/werk/pompkracht/bewaking/ward-bewaking/ward-bewaking-logboek.md) kan Ward niet bouwen: op
2026-12-19 vond ssh onder launchd na een herstart geen sleutel, terwijl de passphrases wel in de
keychain stonden (2026-12-19 in dat logboek).
"""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
import fcntl
import os
import subprocess

SSH_CONFIG = Path.home() / '.ssh/config'
SSH_LOCK = Path.home() / '.ward/locks/ssh.lock'  # gedeeld door alle checks, zie ssh_lock
SSH = '/usr/bin/ssh'
SSH_ADD = '/usr/bin/ssh-add'
SSH_KEYGEN = '/usr/bin/ssh-keygen'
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


def sleutels(config=SSH_CONFIG):
    """De `IdentityFile`-paden uit de ssh-config, met ~ uitgebreid, in volgorde."""
    result = []
    for regel in Path(config).read_text().splitlines():
        delen = regel.split('#', 1)[0].split()
        if len(delen) == 2 and delen[0].lower() == 'identityfile':
            pad = Path(delen[1]).expanduser()
            if pad not in result:
                result.append(pad)
    return result


def vingerafdruk(sleutel):
    """De SHA256-vingerafdruk van een sleutel, uit zijn .pub-bestand (dat vraagt geen passphrase)."""
    proc = subprocess.run([SSH_KEYGEN, '-lf', '%s.pub' % sleutel], capture_output=True, text=True,
                          stdin=subprocess.DEVNULL)
    if proc.returncode != 0:
        raise RuntimeError('geen vingerafdruk van %s.pub: %s' % (sleutel, proc.stderr.strip()))
    return proc.stdout.split()[1]


def in_agent():
    """De vingerafdrukken in de ssh-agent. Exit 1 van ssh-add betekent een lege agent, 2 geen agent."""
    proc = subprocess.run([SSH_ADD, '-l'], capture_output=True, text=True, stdin=subprocess.DEVNULL)
    if proc.returncode == 1:
        return set()
    if proc.returncode != 0:
        raise RuntimeError('geen ssh-agent bereikbaar (SSH_AUTH_SOCK=%s): %s'
                           % (os.environ.get('SSH_AUTH_SOCK'), proc.stderr.strip()))
    return {regel.split()[1] for regel in proc.stdout.splitlines() if regel.strip()}


def sleutels_laden(config=SSH_CONFIG):
    """Zorg dat elke sleutel uit de ssh-config in de agent zit: ontbreekt er een, laad dan alle sleutels
    waarvan de passphrase in de keychain staat. Lukt dat niet, dan een RuntimeError, want zonder
    sleutel weigert elke host en lijkt het of alles onbereikbaar is."""
    nodig = {str(s): vingerafdruk(s) for s in sleutels(config)}
    if not nodig:
        raise RuntimeError('geen IdentityFile in %s' % config)
    if set(nodig.values()) <= in_agent():
        return
    proc = subprocess.run([SSH_ADD, '--apple-load-keychain'], capture_output=True, text=True,
                          stdin=subprocess.DEVNULL, timeout=30)
    ontbreekt = sorted(pad for pad, vinger in nodig.items() if vinger not in in_agent())
    if ontbreekt:
        raise RuntimeError('SSH-sleutels niet in de agent en niet uit de keychain te laden: %s '
                           '(ssh-add --apple-load-keychain, exit %d: %s). Zet ze terug met '
                           '`ssh-add --apple-use-keychain <sleutel>` in een gewone Terminal.'
                           % (', '.join(ontbreekt), proc.returncode, proc.stderr.strip()))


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
    with ssh_lock():
        sleutels_laden()
        with ThreadPoolExecutor(max_workers=max(1, len(hosts))) as pool:
            return dict(zip(hosts, pool.map(lambda h: uitvoeren(h, commando), hosts)))
