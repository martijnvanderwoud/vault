#!/usr/bin/python3
"""Runner van Ward, de bewaker van system health: draait de checks voor Pompkracht en shared hosting.

De checks staan in scripts/ward/checks/ (`hosts`, `cpu`, `schijf`, `pvc`, `herstarts`,
`certificaten`, `certificaten-publiek`, `bareos`), de verwachte waarden in
data/ward/baseline.json. Die referentie pas ik bewust met de hand aan, nooit automatisch. Een check
geeft per subject een uitkomst: bij de huidige checks is dat een host, maar het kan ook iets anders
zijn (zoals een workload). Documentatie: gebieden/werk/pompkracht/bewaking/ward-bewaking/ward-bewaking.md.

    ward_runner.py [--alleen CHECK] [--dry-run] [--referentie PAD] [--uitkomsten PAD] [--status MAP]
                   [--model MODEL]

Elke check heeft een eigen launchd-job, die `--alleen CHECK` draait (scripts/ward/nl.crimsoncricket.
ward-<check>.plist); `herstarts` elk uur, de andere elke dag om 9:00. Zonder `--alleen` draaien alle checks na elkaar, elk
apart verwerkt: mislukt de ene, dan draaien de andere toch. Elke check heeft een eigen lock
(~/.ward/locks/<check>.lock), status (~/.ward/status/<check>.json), run-notitie en sessie met Ward,
zodat een trage of mislukte check de andere niet ophoudt en twee jobs tegelijk kunnen draaien. Een
tweede run van dezelfde check stopt meteen. Logs in ~/.ward/logs/ (<check>.log van launchd).

Toont per check en subject de uitkomst (`ok`, `warn` of `alarm`) met details, en wat er veranderd is
sinds de vorige geslaagde run van die check. Exitcode 0 als alles `ok` is, 1 bij een `warn`, 2 bij
een `alarm`, 3 als een check een fout gaf. Alleen een verandering levert iets op, een bekend probleem
niet elke dag opnieuw; wat telt als verandering is de fingerprint van een uitkomst (zie
`fingerprint`). Wordt een subject slechter of anders niet `ok`, dan start een headless sessie met
Ward (`claude -p`) voor die check, die de bevinding nagaat, een notitie in
gebieden/werk/pompkracht/bewaking/ward-bewaking/meldingen/ schrijft en mij mailt. Is er alleen herstel naar `ok`, dan
schrijft de runner zelf een korte notitie daar en volgt een macOS-melding, zonder model en zonder
mail (mailen kan alleen via de claude.ai-koppeling, dus via een sessie). Mislukt de sessie, dan volgt
een macOS-melding (van de watcher, via de run-notitie) en blijft de oude status staan, zodat de
volgende run het opnieuw probeert. De status, met de tijd van de laatste geslaagde run, schrijft
alleen een geslaagde run.
Voor het agents-dashboard schrijft de runner per check een run-notitie in
gebieden/werk/pompkracht/bewaking/ward-bewaking/runs/ (gebieden/agents/agent-runs.md): bij de start `running`, aan het
eind `done` met de subjects die niet `ok` zijn als aandachtspunten, of `failed` als de check een fout
gaf of de sessie met Ward mislukte. Elke run schrijft dezelfde notitie opnieuw: per check telt alleen
de laatste run. De melding bij `failed` komt van de watcher.
`--dry-run` toont alleen de uitkomsten en veranderingen, zonder lock, sessie of status. `--referentie`
neemt een andere referentie, om `warn` te testen. `--uitkomsten` leest de uitkomsten uit een
JSON-bestand ({check: {subject: [uitkomst, details]}}) in plaats van de checks te draaien: een test,
die Ward als test meekrijgt. Bij een test geldt de status alleen met `--status` (een map met
<check>.json); zonder vergelijkt de runner met niets en schrijft hij niets.
Een check met een geschiedenis (`GESCHIEDENIS` in de module, zoals `herstarts`) krijgt de geschiedenis
van de vorige run (~/.ward/status/<check>-geschiedenis.json) en geeft een nieuwe terug. De runner
schrijft die na elke geslaagde check, ook als de sessie met Ward daarna mislukt (de bevinding staat
dan nog in de geschiedenis, en de oude status laat de volgende run hem opnieuw zien); niet bij
`--dry-run` of een test. Geeft de check bij de eerste run een inventaris, dan schrijft de runner die in
gebieden/werk/pompkracht/bewaking/ward-bewaking/meldingen/, zonder sessie met Ward; bij `--dry-run` toont hij hem.
Een check met metingen (`METINGEN` in de module, zoals `bareos`) krijgt per echte run regels in een CSV in
data/ward/, ook als de sessie met Ward daarna mislukt; niet bij `--dry-run` of een test.
"""
import argparse
import csv
import fcntl
import io
import json
import os
import subprocess
import sys
import traceback
import uuid
from datetime import datetime
from pathlib import Path
from string import Template

# Met `python3 -I` (zoals onder launchd) staat de map van het script niet in sys.path.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(1, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import agentruns  # noqa: E402
import ssh  # noqa: E402
from checks import CHECKS, PER_NAAM, UITKOMSTEN  # noqa: E402

VAULT = Path(__file__).resolve().parent.parent.parent
REFERENTIE = VAULT / 'data/ward/baseline.json'
METINGEN = VAULT / 'data/ward'  # CSV's met het verloop, zie `metingen_schrijven`
HEADLESS = Path(__file__).resolve().parent / 'headless'
MAIL_HOOK = VAULT / 'scripts/agent_mail_hook.py'
MELDINGEN = VAULT / 'gebieden/werk/pompkracht/bewaking/ward-bewaking/meldingen'  # bevindingen en herstel, de geschiedenis van Ward

HOME = Path.home()
WARD = HOME / '.ward'  # werkmap van de sessie, buiten de vault: geen projectinstellingen of hooks
LOGS = WARD / 'logs'
STATUS = WARD / 'status'  # <check>.json per check
LOCKS = WARD / 'locks'  # <check>.lock per check
RUNS = VAULT / 'gebieden/werk/pompkracht/bewaking/ward-bewaking/runs'
# Volgorde van de velden in een run-notitie; een gestopte run start je opnieuw met launchd.
VELDEN = ('description', 'agent', 'onderwerp', 'status', 'started', 'ended', 'reason', 'step', 'aandacht',
          'afgehandeld', 'resume', 'pid', 'kosten', 'beurten', 'model', 'log', 'notitie')
# PATH zonder mijn shellprofiel, zoals onder launchd: ~/.local/bin voor claude.
BASIS_PATH = [str(HOME / '.local/bin'), '/opt/homebrew/bin', '/usr/bin', '/bin', '/usr/sbin', '/sbin']
DEFAULT_MODEL = 'claude-opus-5-5'
TIMEOUT = 20  # minuten
SEND = 'mcp__claude_ai_Gmail__send_message'
FOUT = 3  # exitcode als een check een fout gaf


def resume(naam):
    """Het commando om de launchd-job van een check opnieuw te starten."""
    return 'launchctl kickstart gui/$(id -u)/nl.crimsoncricket.ward-%s' % naam


def geschiedenis_pad(naam, status_map):
    return status_map / ('%s-geschiedenis.json' % naam)


def geschiedenis_lezen(path):
    """De geschiedenis van de vorige run, of None als er nog geen is. Een bestand dat er is maar niet
    te lezen is, is een fout: als lege geschiedenis zou de check opnieuw een inventaris maken."""
    try:
        tekst = path.read_text()
    except FileNotFoundError:
        return None
    try:
        return json.loads(tekst)
    except ValueError as e:
        raise ValueError('geschiedenis %s niet te lezen: %s' % (path, e)) from e


def metingen_schrijven(naam, metingen, moment):
    """Zet de metingen van een check onderaan zijn CSV in METINGEN, met het tijdstip ervoor. Een bestand
    met andere kolommen is een fout: anders staan de waarden stil onder de verkeerde kop."""
    bestand, kolommen = PER_NAAM[naam].METINGEN
    path, kop = METINGEN / bestand, ('tijdstip',) + tuple(kolommen)
    tekst = path.read_text() if path.exists() else ','.join(kop) + '\n'
    if tekst.split('\n', 1)[0] != ','.join(kop) or not tekst.endswith('\n'):
        raise ValueError('%s: andere kolommen dan %s, of een afgebroken laatste regel' % (path, ','.join(kop)))
    uit = io.StringIO()
    for meting in metingen:
        if len(meting) != len(kolommen):
            raise ValueError('%s: meting %r past niet bij de kolommen' % (naam, meting))
        csv.writer(uit, lineterminator='\n').writerow((moment.isoformat(),) + tuple(meting))
    agentruns.atomair_schrijven(path, tekst + uit.getvalue())


def draaien(naam, referentie, geschiedenis=None):
    """(uitkomsten, geschiedenis, inventaris, metingen) voor één check: uitkomsten als {subject:
    (uitkomst, details)}. Wat een check niet heeft, is None; `geschiedenis` is alleen nodig voor een
    check met een geschiedenis."""
    check = PER_NAAM[naam]
    if getattr(check, 'GESCHIEDENIS', False):
        return (*check.check(ssh.hosts(), referentie[naam], geschiedenis_lezen(geschiedenis)), None)
    if hasattr(check, 'METINGEN'):
        uitkomsten, metingen = check.check(ssh.hosts(), referentie[naam])
        return uitkomsten, None, None, metingen
    return check.check(ssh.hosts(), referentie[naam]), None, None, None


def ergste(per_subject):
    return max((u for u, _ in per_subject.values()), key=UITKOMSTEN.index, default='ok')


def aantallen(per_subject):
    return {u: sum(1 for v, _ in per_subject.values() if v == u) for u in UITKOMSTEN}


def tellen(per_subject):
    return ', '.join('%d %s' % (n, u) for u, n in aantallen(per_subject).items() if n) or 'geen subjects'


FINGERPRINTS = {check.NAAM: check.fingerprint for check in CHECKS if hasattr(check, 'fingerprint')}  # optioneel


def fingerprint(naam, uitkomst, details):
    """Wat bepaalt of een bevinding veranderd is. Bij `ok` alleen de uitkomst; bij onbereikbaar niet
    de foutmelding van ssh, die van dag tot dag kan verschillen; anders de reden, of wat de
    `fingerprint` van de check ervan overhoudt (bij `schijf` de band zonder het percentage)."""
    if uitkomst == 'ok':
        return uitkomst, ''
    if details.startswith('onbereikbaar'):
        return uitkomst, 'onbereikbaar'
    return uitkomst, FINGERPRINTS[naam](details) if naam in FINGERPRINTS else details


def veranderingen(naam, vorige, uitkomsten):
    """{subject: [vorige, nu]} voor elk subject van check `naam` waarvan de fingerprint veranderd is.
    Een subject dat er vorige keer niet was, telt als vorige `ok`; een subject dat nu ontbreekt, als
    nu `ok`."""
    result = {}
    for subject in list(uitkomsten) + [s for s in vorige if s not in uitkomsten]:
        was, is_ = tuple(vorige.get(subject, ('ok', ''))), tuple(uitkomsten.get(subject, ('ok', '')))
        if fingerprint(naam, *was) != fingerprint(naam, *is_):
            result[subject] = [list(was), list(is_)]
    return result


def status_lezen(path):
    """De uitkomsten van de laatste geslaagde run, of {} als die check nog nooit geslaagd is. Een
    bestand dat er is maar niet te lezen is, is een fout."""
    try:
        tekst = path.read_text()
    except FileNotFoundError:
        return {}
    try:
        return json.loads(tekst)['uitkomsten']
    except (ValueError, KeyError) as e:
        raise ValueError('status %s niet te lezen: %s' % (path, e)) from e


def status_schrijven(path, uitkomsten, moment):
    path.parent.mkdir(parents=True, exist_ok=True)
    agentruns.atomair_schrijven(path, json.dumps(
        {'laatste_run': moment.isoformat(), 'uitkomsten': {s: list(v) for s, v in uitkomsten.items()}},
        indent=2, ensure_ascii=False) + '\n')


def lock_nemen(naam, locks=None):
    """Exclusieve lock voor deze check, of None als er al een run van die check draait."""
    locks = locks or LOCKS
    locks.mkdir(parents=True, exist_ok=True)
    f = open(locks / ('%s.lock' % naam), 'a+')
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        f.close()
        return None
    return f


def tonen(naam, per_subject):
    breedte = max((len(s) for s in per_subject), default=0)
    print('%s: %s' % (naam, tellen(per_subject)))
    for subject, (uitkomst, details) in per_subject.items():
        print('  %-5s  %-*s  %s' % (uitkomst, breedte, subject, details))


# --- Ward headless --------------------------------------------------------------------------

def nu_lokaal():
    return datetime.now().astimezone().replace(microsecond=0)


def tilde(path):
    """Het pad met ~ voor de thuismap, zoals in de allowlist."""
    return str(path).replace(str(HOME), '~', 1)


def nieuwe_notitie(datum, naam):
    """Een vrij pad in MELDINGEN, met de check in de naam: zo kiezen twee checks die tegelijk draaien
    nooit hetzelfde pad (elke check heeft een eigen lock)."""
    stem, n = 'ward-%s-%s' % (datum, naam), 1
    MELDINGEN.mkdir(parents=True, exist_ok=True)
    while (MELDINGEN / (stem + '.md')).exists() or (LOGS / (stem + '.jsonl')).exists():
        n += 1
        stem = 'ward-%s-%s-%d' % (datum, naam, n)
    return MELDINGEN / (stem + '.md'), stem


def herstel_noteren(naam, veranderd, moment):
    """Alleen herstel naar `ok`: een korte notitie in MELDINGEN, zonder model. Geeft het pad."""
    datum = moment.date().isoformat()
    notitie, _ = nieuwe_notitie(datum, naam)
    regels = ['- `%s`: was %s, %s' % (subject, was[0], was[1]) for subject, (was, _) in veranderd.items()]
    agentruns.notitie_schrijven(notitie, {
        'description': 'Ward %s - herstel bij %s: %d weer ok' % (datum, naam, len(regels)),
        'tags': ['ward']}, '# Ward %s: %s weer ok\n\nDe runner (%s) ziet bij de check `%s` weer `ok`:\n\n%s\n\n'
        'Er is geen sessie met Ward gestart en geen mail gestuurd.\n' % (
            datum, naam, moment.isoformat(), naam, '\n'.join(regels)))
    subprocess.run([sys.executable, str(VAULT / 'scripts/build_index.py')], check=False, capture_output=True)
    return notitie


def inventaris_noteren(naam, inventaris, moment):
    """De inventaris van de eerste run van een check in MELDINGEN, zonder model. Geeft het pad."""
    datum = moment.date().isoformat()
    notitie, _ = nieuwe_notitie(datum, naam)
    agentruns.notitie_schrijven(notitie, {
        'description': 'Ward %s - inventaris bij de eerste run van %s' % (datum, naam), 'tags': ['ward']},
        '# Ward %s: inventaris %s\n\n%s\nEr is geen sessie met Ward gestart en geen mail gestuurd.\n' % (
            datum, naam, inventaris))
    subprocess.run([sys.executable, str(VAULT / 'scripts/build_index.py')], check=False, capture_output=True)
    return notitie


def prompt(naam, uitkomsten, veranderd, notitie, moment, test):
    niet_ok = {s: list(v) for s, v in uitkomsten.items() if v[0] != 'ok'}
    return Template((HEADLESS / 'prompt.md').read_text()).substitute(
        check=naam, moment=moment.isoformat(), datum=moment.date().isoformat(), notitie=tilde(notitie),
        ergste=ergste(uitkomsten), uitkomsten=json.dumps(niet_ok, indent=2, ensure_ascii=False),
        veranderd=json.dumps(veranderd, indent=2, ensure_ascii=False), aantallen=tellen(uitkomsten),
        test=('**Dit is een test met nagemaakte uitkomsten.** Ga ze toch na, zet `TEST` in de titel van '
              'de notitie, en verwacht dat de echte hosts iets anders laten zien.\n') if test else '',
        onderwerp='Ward TEST:' if test else 'Ward:')


def claude_args(naam, notitie):
    """De vaste flags: allowlist, mailhook, en alleen schrijven op het pad van de notitie."""
    settings = json.loads((HEADLESS / 'settings.json').read_text())
    settings['permissions']['allow'] += [
        'Edit(%s)' % tilde(notitie),
        'Bash(/usr/bin/python3 -I ~/vault/scripts/ward/ward_runner.py --dry-run --alleen %s)' % naam]
    # Mijn globale CLAUDE.md noemt tools en scripts die Ward niet mag.
    settings['claudeMdExcludes'] = [str(HOME / '.claude/CLAUDE.md')]
    settings['hooks'] = {'PreToolUse': [{'matcher': 'mcp__claude_ai_Gmail__.*', 'hooks': [
        {'type': 'command', 'command': '/usr/bin/python3 -I "%s" Ward' % MAIL_HOOK}]}]}
    # Geen --strict-mcp-config: dat zet de claude.ai-koppelingen uit, en de mail gaat via Gmail daar.
    return ['--add-dir', str(MELDINGEN), '--setting-sources', 'project,local', '--settings', json.dumps(settings),
            '--permission-mode', 'dontAsk', '--permission-prompts', 'none']


def omgeving():
    env = {'HOME': str(HOME), 'USER': HOME.name, 'LOGNAME': HOME.name, 'LANG': 'en_US.UTF-8',
           'PATH': ':'.join(BASIS_PATH)}
    # launchd geeft SSH_AUTH_SOCK mee (stap 1); nagaan.py heeft hem nodig voor de sleutels.
    if os.environ.get('SSH_AUTH_SOCK'):
        env['SSH_AUTH_SOCK'] = os.environ['SSH_AUTH_SOCK']
    return env


def log_uitlezen(log):
    """(result, mails): het result-event en per send_message of hij lukte. De claude.ai-koppelingen
    staan niet in het init-event; Ward laadt send_message uitgesteld, via ToolSearch."""
    result, aanroepen, mails = None, set(), []
    for regel in log.read_text(encoding='utf-8', errors='replace').splitlines():
        try:
            event = json.loads(regel)
        except ValueError:
            continue  # stderr staat ook in de log
        if event.get('type') == 'result':
            result = event
        bericht = event.get('message')
        if not isinstance(bericht, dict):  # bij system-events (zoals permission_denied) is het tekst
            continue
        for blok in bericht.get('content') or []:
            if not isinstance(blok, dict):
                continue
            if blok.get('type') == 'tool_use' and blok.get('name') == SEND:
                aanroepen.add(blok.get('id'))
            elif blok.get('type') == 'tool_result' and blok.get('tool_use_id') in aanroepen:
                mails.append(not blok.get('is_error'))
    return result, mails


def melding_normaliseren(notitie):
    """Schrijft de frontmatter van de melding van Ward opnieuw, met quotes. Ward schrijft hem zelf, en een
    `: ` in een `description` zonder quotes maakt hem ongeldig voor Obsidian."""
    if notitie.exists():
        fm, tekst = agentruns.notitie_lezen(notitie)
        if fm:
            agentruns.notitie_schrijven(notitie, fm, tekst)


def ward_starten(naam, uitkomsten, veranderd, model, test):
    """Eén sessie met Ward voor check `naam`. Geeft (gelukt, reden, sessie): `sessie` met model, log en
    eventueel kosten en beurten, voor de run-notitie."""
    LOGS.mkdir(parents=True, exist_ok=True)
    moment = nu_lokaal()
    notitie, stem = nieuwe_notitie(moment.date().isoformat(), naam)
    log = LOGS / (stem + '.jsonl')
    sessie = str(uuid.uuid4())
    args = (['claude', '-p', prompt(naam, uitkomsten, veranderd, notitie, moment, test), '--session-id', sessie,
             '-n', stem, '--model', model, '--output-format', 'stream-json', '--verbose']
            + claude_args(naam, notitie))
    info = {'model': model, 'log': tilde(log), 'notitie': notitie.stem}
    print('Ward gestart: sessie %s, log %s' % (sessie, tilde(log)))
    with open(log, 'w') as uit:
        try:
            returncode = subprocess.run(args, cwd=WARD, env=omgeving(), stdin=subprocess.DEVNULL, stdout=uit,
                                        stderr=subprocess.STDOUT, timeout=TIMEOUT * 60).returncode
        except subprocess.TimeoutExpired:
            return False, 'sessie duurde langer dan %d minuten' % TIMEOUT, info
    melding_normaliseren(notitie)
    subprocess.run([sys.executable, str(VAULT / 'scripts/build_index.py')], check=False, capture_output=True)

    result, mails = log_uitlezen(log)
    if result:
        info.update(kosten=round(result.get('total_cost_usd') or 0, 4), beurten=result.get('num_turns') or 0)
        print('kosten $%.2f, %s beurten, %d geweigerd' % (result.get('total_cost_usd') or 0, result.get('num_turns'),
                                                         len(result.get('permission_denials') or [])))
    tekst = (result or {}).get('result') or ''
    if returncode != 0:
        return False, 'exitcode %d' % returncode, info
    if (result or {}).get('is_error'):
        return False, 'sessie gaf een fout', info
    if not notitie.exists():
        return False, 'geen notitie in %s' % tilde(notitie), info
    if not any(mails):
        return False, 'geen mail verstuurd', info
    if 'WARD_STATUS: done' not in tekst:
        return False, 'geen WARD_STATUS: done', info
    return True, tilde(notitie), info


# --- Run-notities voor het agents-dashboard -------------------------------------------------

def aandacht(naam, per_subject):
    """De subjects die niet `ok` zijn, als aandachtspunten. Met de fingerprint van de details, zodat
    dezelfde bevinding elke dag dezelfde tekst heeft en de watcher hem niet elke dag opnieuw meldt. De
    volledige details (zoals het percentage van `schijf`) staan in de tekst van de run-notitie."""
    return ['%s: %s, %s' % (subject, *fingerprint(naam, *v)) for subject, v in per_subject.items() if v[0] != 'ok']


def run_pad(naam):
    return RUNS / ('ward-%s.md' % naam)  # uniek in de vault, voor de wikilinks op het dashboard


def run_vorige(naam):
    """De frontmatter van de run-notitie zoals hij nu is, of {} als die er nog niet is."""
    path = run_pad(naam)
    return agentruns.notitie_lezen(path)[0] if path.exists() else {}


def afgehandelde_punten(vorige):
    """De aandachtspunten die ik heb afgehandeld door de run op `resolved` te zetten. Tijdens een run en
    na een mislukte run staan ze in `afgehandeld`, want dan is de status overschreven."""
    if vorige.get('status') == 'resolved':
        return vorige.get('aandacht') or []
    if vorige.get('status') in ('running', 'failed'):
        return vorige.get('afgehandeld') or []
    return []


def run_schrijven(naam, velden, tekst):
    """Schrijft de run-notitie van deze check opnieuw. Staat `aandacht` niet in `velden` (bij `running`),
    dan blijft die van de vorige versie. Bij `running` en `failed` blijven ook de afgehandelde punten
    bewaard. Velden met `None` vallen weg."""
    path, vorige = run_pad(naam), run_vorige(naam)
    fm = dict({'agent': 'ward', 'onderwerp': naam, 'aandacht': vorige.get('aandacht', [])}, **velden)
    if fm['status'] in ('running', 'failed'):
        fm['afgehandeld'] = afgehandelde_punten(vorige) or None
    fm = {k: v for k, v in fm.items() if v is not None}
    fm['description'] = agentruns.beschrijving(fm)
    agentruns.notitie_schrijven(path, fm, tekst, VELDEN)


def run_starten(naam, moment):
    """De check op `running`. De aandachtspunten van de vorige run blijven staan: anders ziet de
    watcher ze aan het eind als nieuw en meldt hij ze elke dag."""
    RUNS.mkdir(parents=True, exist_ok=True)
    run_schrijven(naam, {'status': 'running', 'started': moment.isoformat(), 'ended': '',
                         'resume': resume(naam), 'pid': os.getpid()},
                  '# Ward: %s\n\nDe runner draait sinds %s.\n' % (naam, moment.isoformat()))


def run_fout(naam, moment, fout):
    """De check op `failed` na een fout in de check of de runner. De aandachtspunten van de vorige run
    blijven staan, want er is geen nieuwe uitkomst."""
    run_schrijven(naam, {'status': 'failed', 'started': moment.isoformat(), 'ended': nu_lokaal().isoformat(),
                         'reason': fout, 'step': 'check', 'resume': resume(naam), 'pid': None},
                  '# Ward: %s\n\nRun van %s mislukt: %s\n\nDe traceback staat in de log van de runner '
                  '(`~/.ward/logs/%s.log`). De runner schrijft deze notitie bij elke run opnieuw; zie '
                  '[[ward-bewaking]].\n' % (naam, moment.isoformat(), fout, naam))


def run_afsluiten(naam, per_subject, veranderd, moment, gelukt, reden, sessie):
    """`done`, of `failed` als Ward nodig was en de sessie mislukte. Heb ik alle aandachtspunten al
    afgehandeld, dan blijft de run `resolved`; één nieuw punt maakt hem weer `done`."""
    nodig = sessie is not None
    mislukt = nodig and not gelukt
    punten = aandacht(naam, per_subject)
    afgehandeld = bool(punten) and set(punten) <= set(afgehandelde_punten(run_vorige(naam)))
    velden = {'status': 'failed' if mislukt else 'resolved' if afgehandeld else 'done', 'started': moment.isoformat(),
              'ended': nu_lokaal().isoformat(), 'aandacht': punten,
              'reason': 'sessie met Ward mislukt: %s' % reden if mislukt else None,
              'step': 'ward' if mislukt else None, 'resume': resume(naam) if mislukt else None, 'pid': None}
    if nodig:
        velden.update(sessie)
    regels = ['# Ward: %s' % naam, '', 'Laatste run: %s, %s.' % (moment.isoformat(), tellen(per_subject))]
    if veranderd:
        regels.append('Veranderd sinds de vorige run: %s.' % '; '.join(
            '%s %s -> %s' % (subject, was[0], nu[0]) for subject, (was, nu) in veranderd.items()))
    if nodig:
        regels.append('Ward: %s ([[%s]]).' % ('klaar' if gelukt else 'mislukt, %s' % reden, sessie['notitie']))
    niet_ok = ['- `%s`: %s, %s' % (subject, u, d) for subject, (u, d) in per_subject.items() if u != 'ok']
    if niet_ok:
        regels += ['', 'Niet `ok`:', ''] + niet_ok
    regels += ['', 'De runner schrijft deze notitie bij elke run opnieuw; zie [[ward-bewaking]].']
    run_schrijven(naam, velden, '\n'.join(regels) + '\n')


# --- Eén check verwerken --------------------------------------------------------------------

def check_verwerken(naam, args, nagemaakt, status_map):
    """Draait en verwerkt één check. Geeft de exitcode: 0, 1 of 2 voor de ergste uitkomst, FOUT als
    de check een fout gaf, of None als er al een run van deze check draait."""
    lock = None if args.dry_run else lock_nemen(naam)
    if not args.dry_run and lock is None:
        print('%s: er draait al een run van %s, gestopt' % (nu_lokaal().isoformat(), naam))
        return None
    try:
        moment = nu_lokaal()
        print('--- %s %s' % (moment.isoformat(), naam))
        status = status_map / ('%s.json' % naam) if status_map else None
        # Alleen de echte runs staan op het dashboard, geen tests en geen dry-run.
        dashboard = bool(status) and not args.dry_run
        if dashboard:
            run_starten(naam, moment)
        try:
            geschiedenis = inventaris = metingen = None
            if nagemaakt is not None:
                uitkomsten = {s: tuple(v) for s, v in nagemaakt[naam].items()}
            else:
                # De geschiedenis komt ook bij een test met een andere referentie uit de echte statusmap.
                uitkomsten, geschiedenis, inventaris, metingen = draaien(
                    naam, json.loads(args.referentie.read_text()), geschiedenis_pad(naam, status_map or STATUS))
            tonen(naam, uitkomsten)
            # Zonder status (een test) telt alles wat niet ok is als verandering.
            veranderd = veranderingen(naam, status_lezen(status) if status else {}, uitkomsten)
            if geschiedenis is not None and status and not args.dry_run:
                status.parent.mkdir(parents=True, exist_ok=True)
                agentruns.atomair_schrijven(geschiedenis_pad(naam, status_map),
                                            json.dumps(geschiedenis, indent=1, ensure_ascii=False) + '\n')
            if metingen and status and not args.dry_run and args.referentie == REFERENTIE:
                metingen_schrijven(naam, metingen, moment)
            if inventaris is not None:
                if status and not args.dry_run:
                    notitie = inventaris_noteren(naam, inventaris, moment)
                    print('inventaris: %s' % tilde(notitie))
                    agentruns.melden('Ward: inventaris %s' % naam, 'eerste run, zie %s' % notitie.name)
                else:
                    print('inventaris (niet geschreven):\n%s' % inventaris)
        except Exception as e:  # noqa: BLE001 - elke fout moet als `failed` op het dashboard komen
            traceback.print_exc()
            fout = '%s: %s' % (type(e).__name__, e)
            print('%s: mislukt, %s' % (naam, fout))
            if dashboard:
                run_fout(naam, moment, fout)
            elif not args.dry_run:
                agentruns.melden('Ward-check %s mislukt' % naam, fout)
            return FOUT
        slechtste = ergste(uitkomsten)
        slechter = any(nu[0] != 'ok' for _, nu in veranderd.values())
        print('veranderd: %s' % ('; '.join('%s: %s -> %s' % (subject, was[0], nu[0])
                                           for subject, (was, nu) in veranderd.items()) or 'niets'))
        if args.dry_run:
            return UITKOMSTEN.index(slechtste)

        gelukt, reden, sessie = True, '', None
        if slechter:
            gelukt, reden, sessie = ward_starten(naam, uitkomsten, veranderd, args.model, nagemaakt is not None)
            print('Ward: %s' % ('klaar, %s' % reden if gelukt else 'mislukt, %s' % reden))
            if not gelukt and not dashboard:  # anders meldt de watcher de `failed`-run
                agentruns.melden('Ward-run mislukt', '%s, bij een %s: %s' % (naam, slechtste, reden))
        elif veranderd:
            notitie = herstel_noteren(naam, veranderd, moment)
            print('herstel: %s' % tilde(notitie))
            agentruns.melden('Ward: weer ok', '%s: %d hersteld, zie %s' % (naam, len(veranderd), notitie.name))
        if gelukt and status:
            status_schrijven(status, uitkomsten, moment)
        if dashboard:
            run_afsluiten(naam, uitkomsten, veranderd, moment, gelukt, reden, sessie)
            subprocess.run([sys.executable, str(VAULT / 'scripts/build_index.py')], check=False, capture_output=True)
        return UITKOMSTEN.index(slechtste)
    finally:
        if lock:
            lock.close()


def main():
    parser = argparse.ArgumentParser(description='Runner van Ward: de checks van Pompkracht.')
    parser.add_argument('--alleen', choices=list(PER_NAAM), help='alleen deze check (standaard alle)')
    parser.add_argument('--dry-run', action='store_true', help='alleen de uitkomsten tonen')
    parser.add_argument('--referentie', type=Path, default=REFERENTIE, help='andere baseline.json')
    parser.add_argument('--uitkomsten', type=Path, help='nagemaakte uitkomsten uit JSON, om Ward te testen')
    parser.add_argument('--status', type=Path,
                        help='andere statusmap met <check>.json (standaard %s, bij een test geen)' % tilde(STATUS))
    parser.add_argument('--model', default=DEFAULT_MODEL, help='model voor Ward (standaard %(default)s)')
    args = parser.parse_args()
    sys.stdout.reconfigure(line_buffering=True)

    nagemaakt = None
    if args.uitkomsten:
        nagemaakt = json.loads(args.uitkomsten.read_text())
        onbekend = [naam for naam in nagemaakt if naam not in PER_NAAM]
        if onbekend:
            parser.error('onbekende check in %s: %s' % (args.uitkomsten, ', '.join(onbekend)))
        if args.alleen and args.alleen not in nagemaakt:
            parser.error('geen uitkomsten voor %s in %s' % (args.alleen, args.uitkomsten))
    if args.alleen:
        namen = [args.alleen]
    elif nagemaakt is not None:
        namen = [check.NAAM for check in CHECKS if check.NAAM in nagemaakt]
    else:
        namen = [check.NAAM for check in CHECKS]
    status_map = args.status or (None if nagemaakt is not None or args.referentie != REFERENTIE else STATUS)

    codes = [code for code in (check_verwerken(naam, args, nagemaakt, status_map) for naam in namen)
             if code is not None]
    sys.exit(max(codes, default=0))


if __name__ == '__main__':
    main()
