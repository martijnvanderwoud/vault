"""Schijfcheck: het gebruik van `/` per host, uit `df -P /` (PKI-1161).

`warn` vanaf de drempel `warn` in de referentie, `alarm` vanaf `alarm` (in procenten). De kubelet
ruimt op pompkracht-dev en pompkracht-prd zelf ongebruikte images op boven 70% (PKI-1160), dus een
node daar die boven de `warn`-drempel blijft, heeft een probleem dat image-GC niet oplost. Op
shared-hosting begint dat pas boven 85%. Pods gaan overal uit bij 95%. `warn` ook bij een
host die niet antwoordt en bij uitvoer die niet te lezen is, nooit `ok`.

Het percentage verandert elke dag. Daarom begint `details` bij `warn` en `alarm` met de band
(bijvoorbeeld `75% of meer`), gevolgd door `: ` en het percentage; `fingerprint` geeft alleen de band, en
alleen die telt als verandering. Zo start een host die in dezelfde band blijft niet elke dag een
sessie met Ward.
"""
import ssh

NAAM = 'schijf'
COMMANDO = 'df -P /'


def band(drempel):
    return '%d%% of meer' % drempel


def lezen(stdout):
    """(procent, vrij in bytes) uit de uitvoer van `df -P /`, of None als die niet te lezen is."""
    regels = [r.split() for r in stdout.splitlines() if r.strip()]
    if len(regels) != 2 or len(regels[1]) < 6 or regels[1][5] != '/':
        return None
    capaciteit, vrij = regels[1][4], regels[1][3]
    if not capaciteit.endswith('%') or not capaciteit[:-1].isdigit() or not vrij.isdigit():
        return None
    return int(capaciteit[:-1]), int(vrij) * 1024


def beoordeel(returncode, stdout, stderr, referentie):
    """(uitkomst, details) voor de uitvoer van COMMANDO op één host."""
    if returncode == 255:
        fout = (stderr.strip().splitlines() or ['onbekende ssh-fout'])[-1]
        return 'warn', 'onbereikbaar: %s' % fout
    gelezen = lezen(stdout) if returncode == 0 else None
    if gelezen is None:
        reden = (stderr.strip().splitlines() or stdout.strip().splitlines() or ['geen uitvoer'])[-1]
        return 'warn', 'uitvoer van df niet te lezen (exit %d): %s' % (returncode, reden)
    procent, vrij = gelezen
    gebruik = '%d%% van / gebruikt, %.1f GB vrij' % (procent, vrij / 1e9)
    if procent >= referentie['alarm']:
        return 'alarm', '%s: %s' % (band(referentie['alarm']), gebruik)
    if procent >= referentie['warn']:
        return 'warn', '%s: %s' % (band(referentie['warn']), gebruik)
    return 'ok', gebruik


def fingerprint(details):
    """Wat telt als verandering: bij een drempel alleen de band, anders de hele reden."""
    voor, scheiding, _ = details.partition(': ')
    if scheiding and voor.endswith('% of meer'):
        return voor
    return details


def check(hosts, referentie):
    if not referentie['warn'] < referentie['alarm']:
        raise ValueError('schijf: drempel warn (%s) moet onder alarm (%s) liggen' % (
            referentie['warn'], referentie['alarm']))
    return {host: beoordeel(*uitvoer, referentie) for host, uitvoer in ssh.op_alle(hosts, COMMANDO).items()}
