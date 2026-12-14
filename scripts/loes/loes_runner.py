#!/usr/bin/python3
"""Runner van Loes, die de logs leest: elk uur de nieuwe ERROR- en WARN-meldingen van de applicaties
van Pompkracht in productie (PKI-1166).

Welke applicaties, hun logformaat en de server-node staan in data/loes/config.json, de genegeerde
fingerprints (elk met een reden) in data/loes/negeren.json. Documentatie:
gebieden/werk/pompkracht/bewaking/loes-logbewaking/loes-logbewaking.md.

    loes_runner.py [--dry-run] [--zonder-loes] [--invoer PAD] [--opslaan MAP] [--status MAP] [--model MODEL]

Per container haalt de runner de logs op sinds de laatst geziene regel min de overlap (5 minuten),
gooit de regels weg die hij al zag (pod + container + tijd + regel), ontleedt de rest tot entries en
maakt van elke ERROR en WARN een fingerprint. Een fingerprint die nog nooit gezien is en niet
genegeerd wordt, is nieuw: dan start één headless sessie met Loes (`claude -p`) voor alle nieuwe
fingerprints van de run, die ze nagaat, een melding in gebieden/werk/pompkracht/bewaking/loes-logbewaking/meldingen/
schrijft en mij mailt. Mislukt die sessie, dan blijft de oude status staan en probeert de volgende
run het opnieuw. Alleen een geslaagde run schrijft de status (~/.loes/status.json) en de aantallen
per fingerprint per uur (~/.loes/tellingen.jsonl, voor PKI-1167). Een tweede runner stopt meteen
(lock). launchd start de runner elk uur (scripts/loes/nl.crimsoncricket.loes.plist). Log in
~/.loes/logs/.
Voor het agents-dashboard schrijft de runner één run-notitie, gebieden/werk/pompkracht/bewaking/loes-logbewaking/runs/loes-logs.md
(gebieden/agents/agent-runs.md): bij de start `running`, aan het eind `done`, of `failed` als de
sessie met Loes mislukt. Aandachtspunten zijn de problemen met het ophalen of lezen van de logs in
deze run, en elke gemelde fingerprint die ik nog niet heb afgehandeld: die staat niet in
data/loes/negeren.json en niet in data/loes/afgehandeld.json, en blijft zo bij elke run staan.

`--dry-run` haalt op en toont, zonder lock, status, sessie of dashboard. `--zonder-loes` is voor
de eerste run: alles wat nieuw is, wordt bekend zonder sessie, en de lijst met fingerprints komt in
een inventaris in gebieden/werk/pompkracht/bewaking/loes-logbewaking/meldingen/, om door te nemen. `--invoer` leest pods
en logs uit een JSON-bestand in plaats van over SSH (zie logs.BestandBron): een test, die Loes als
test meekrijgt. `--opslaan` bewaart de ruwe logs die opgehaald zijn, als voorbeelden. Bij een test
geldt de status alleen met `--status MAP`; zonder vergelijkt de runner met niets en schrijft hij niets.
"""
import argparse
import fcntl
import json
import os
import re
import subprocess
import sys
import uuid
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from string import Template

# Met `python3 -I` (zoals onder launchd) staat de map van het script niet in sys.path.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(1, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import agentruns  # noqa: E402
import logs  # noqa: E402
import parsers  # noqa: E402

VAULT = Path(__file__).resolve().parent.parent.parent
CONFIG = VAULT / 'data/loes/config.json'
NEGEREN = VAULT / 'data/loes/negeren.json'
AFGEHANDELD = VAULT / 'data/loes/afgehandeld.json'
HEADLESS = Path(__file__).resolve().parent / 'headless'
MAIL_HOOK = VAULT / 'scripts/agent_mail_hook.py'
MAP = VAULT / 'gebieden/werk/pompkracht/bewaking/loes-logbewaking'
MELDINGEN = MAP / 'meldingen'
RUNS = MAP / 'runs'
PROJECTEN = Path.home() / 'IdeaProjects/pompkracht'

HOME = Path.home()
LOES = HOME / '.loes'  # werkmap van de sessie en de status, buiten de vault
LOGS = LOES / 'logs'
LOCK = LOES / 'runner.lock'
ONDERWERP = 'logs'
VELDEN = ('description', 'agent', 'onderwerp', 'status', 'started', 'ended', 'reason', 'step', 'aandacht',
          'resume', 'pid', 'kosten', 'beurten', 'model', 'log', 'notitie')
RESUME = 'launchctl kickstart gui/$(id -u)/nl.crimsoncricket.loes'
BASIS_PATH = [str(HOME / '.local/bin'), '/opt/homebrew/bin', '/usr/bin', '/bin', '/usr/sbin', '/sbin']
DEFAULT_MODEL = 'claude-opus-5-5'
TIMEOUT = 20  # minuten voor de sessie
SEND = 'mcp__claude_ai_Gmail__send_message'
VOORBEELDEN = 2  # entries per fingerprint in de prompt
MAX_REGELS = 60  # regels per voorbeeld
MARGE = 60 * logs.NS  # de regelsleutels blijven een minuut langer dan de overlap


def nu_lokaal():
    return datetime.now().astimezone().replace(microsecond=0)


def tilde(path):
    return str(path).replace(str(HOME), '~', 1)


# --- Configuratie en status ------------------------------------------------------------------

def config_lezen(path):
    config = json.loads(path.read_text())
    for app, instellingen in config['apps'].items():
        parsers.formaten_van(instellingen['formaat'])
        logs.veilige_naam(instellingen['release'])
        # Eigen normalisaties: [[patroon, vervanging]], voor ids die de algemene regels niet zien.
        instellingen['normalisaties'] = [(re.compile(patroon), vervanging)
                                         for patroon, vervanging in instellingen.get('normaliseren', [])]
    if len({a['release'] for a in config['apps'].values()}) != len(config['apps']):
        raise ValueError('twee applicaties met dezelfde release in %s' % path)
    return config


def lijst_lezen(path, veld):
    """{fingerprint: regel} uit een lijst met fingerprints. Elke regel moet `veld` hebben, niet leeg."""
    result = {}
    for regel in json.loads(path.read_text()):
        if not str(regel.get('fingerprint', '')).strip() or not str(regel.get(veld, '')).strip():
            raise ValueError('regel zonder fingerprint of %s in %s: %s' % (veld, path, json.dumps(regel)))
        if regel['fingerprint'] in result:
            raise ValueError('fingerprint %s staat twee keer in %s' % (regel['fingerprint'], path))
        result[regel['fingerprint']] = regel
    return result


def negeren_lezen(path):
    """De genegeerde fingerprints: nooit gemeld, en niet meegeteld voor pieken. Elk met een reden."""
    return lijst_lezen(path, 'reden')


def afgehandeld_lezen(path, negeren):
    """De afgehandelde fingerprints: gemeld en door mij afgehandeld (een issue, of bewust bekend
    gelaten), maar niet genegeerd. Elk met een notitie. Een fingerprint staat in één van beide lijsten."""
    afgehandeld = lijst_lezen(path, 'notitie')
    dubbel = sorted(set(afgehandeld) & set(negeren))
    if dubbel:
        raise ValueError('fingerprint(s) zowel genegeerd als afgehandeld: %s' % ', '.join(dubbel))
    return afgehandeld


def openstaand(status, negeren, afgehandeld):
    """[(fingerprint, velden)]: wat bekend is, maar niet genegeerd en niet afgehandeld. Die blijven als
    aandachtspunt op het dashboard tot ik ze afhandel. De ERRORs eerst."""
    open_ = [(fp, v) for fp, v in status['fingerprints'].items() if fp not in negeren and fp not in afgehandeld]
    return sorted(open_, key=lambda fv: (fv[1]['level'] != 'ERROR', fv[1]['app'], fv[0]))


def aandachtspunt(fp, velden):
    """Een stabiele tekst per fingerprint, zodat de watcher hem één keer meldt."""
    return '%s %s `%s`: %s' % (velden['app'], velden['level'], fp, velden['bericht'][:120])


def status_lezen(map_):
    """De status van de laatste geslaagde run, of een lege als er nog geen is."""
    path = map_ / 'status.json'
    if not path.exists():
        return {'containers': {}, 'fingerprints': {}}
    return json.loads(path.read_text())  # een kapotte status is een fout, geen nieuwe start


def status_schrijven(map_, status, per_uur, moment):
    map_.mkdir(parents=True, exist_ok=True)
    status['laatste_run'] = moment.isoformat()
    agentruns.atomair_schrijven(map_ / 'status.json', json.dumps(status, indent=1, ensure_ascii=False) + '\n')
    with open(map_ / 'tellingen.jsonl', 'a', encoding='utf-8') as f:
        f.write(json.dumps({'run': moment.isoformat(), 'per_uur': per_uur}, ensure_ascii=False) + '\n')


def lock_nemen():
    LOES.mkdir(exist_ok=True)
    f = open(LOCK, 'a+')
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        f.close()
        return None
    return f


# --- Ophalen en ontleden ---------------------------------------------------------------------

class Run:
    """Alles wat één run ophaalt en vindt."""

    def __init__(self):
        self.containers = {}  # nieuwe status per container
        self.entries = []  # (app, Entry), alleen ERROR en WARN
        self.per_app = {}  # app: Counter met regels, entries per level
        self.problemen = []  # aandachtspunten: stabiele tekst
        self.details = []  # bij de problemen, met pods en meldingen, voor de run-notitie
        self.gemist = []  # tekst per pod die tussen twee runs verdween
        self.herstarts = []  # tekst per container die vaker herstartte dan opgehaald kon worden
        self.actief = set()  # pod/container van de pods die er nu zijn

    def probleem(self, kort, detail):
        if kort not in self.problemen:
            self.problemen.append(kort)
        self.details.append('%s: %s' % (kort, detail))


def container_ophalen(run, bron, config, app, pod, container, herstarts, oud, opslaan):
    """Haalt de nieuwe regels van één container op en ontleedt ze. Schrijft de nieuwe status van de
    container in `run.containers`; lukt het ophalen niet, dan blijft de oude staan."""
    namespace, overlap = config['namespace'], config['overlap_minuten'] * 60 * logs.NS
    formaat = config['apps'][app]['formaat']
    sleutel = '%s/%s' % (pod, container)
    sinds = oud['tot'] - overlap if oud and oud['tot'] else None  # zonder regels: alles ophalen
    vorige_nodig = herstarts > (0 if oud is None else oud['herstarts'])
    if oud is not None and herstarts - oud['herstarts'] > 1:
        run.herstarts.append('%s %s: %d keer herstart sinds de vorige run, alleen de laatste vorige instantie '
                             'is opgehaald' % (app, sleutel, herstarts - oud['herstarts']))
    recent = dict(oud['recent']) if oud else {}  # regelsleutel: tijd
    tot = oud['tot'] if oud else 0
    tellen = run.per_app.setdefault(app, Counter())
    for vorige in ([True] if vorige_nodig else []) + [False]:
        returncode, stdout, stderr = bron.logs(namespace, pod, container, sinds, vorige)
        if opslaan:
            (opslaan / ('%s%s.log' % (sleutel.replace('/', '__'), '__vorige' if vorige else ''))).write_text(stdout)
        if returncode != 0:
            run.probleem('%s: logs niet op te halen' % app, '%s%s, exit %d: %s' % (
                sleutel, ' (--previous)' if vorige else '', returncode, logs.laatste_regel(stderr, stdout)))
            return
        regels, fouten = logs.regels_lezen(stdout)
        for fout in fouten:
            run.probleem('%s: regel zonder tijd van kubectl' % app, '%s: %s' % (sleutel, fout))
        nieuw = []
        for tijd, regel in regels:
            k = logs.sleutel(pod, container, tijd, regel)
            if k in recent:
                continue
            recent[k] = tijd
            nieuw.append((tijd, regel))
            tot = max(tot, tijd)
        entries, herkend = parsers.ontleden(formaat, nieuw)
        tellen['regels'] += len(nieuw)
        if nieuw and not herkend:
            run.probleem('%s: logformaat niet herkend' % app, '%s: %d nieuwe regels, geen enkele herkend als %s, '
                         'eerste: %s' % (sleutel, len(nieuw), formaat, nieuw[0][1][:200]))
        for entry in entries:
            tellen[entry.level] += 1
            if entry.level in parsers.LEVELS:
                run.entries.append((app, entry))
    grens = tot - overlap - MARGE
    run.containers[sleutel] = {'app': app, 'herstarts': herstarts, 'tot': tot,
                               'recent': sorted([k, t] for k, t in recent.items() if t >= grens)}


def ophalen(bron, config, status, opslaan=None):
    """Een Run met alle nieuwe entries, of None (met de reden) als de pods niet op te halen zijn."""
    run = Run()
    releases = {a['release']: app for app, a in config['apps'].items()}
    returncode, stdout, stderr = bron.pods(config['namespace'], list(releases))
    if returncode != 0:
        return None, 'kubectl get pods mislukt (exit %d): %s' % (returncode, logs.laatste_regel(stderr, stdout))
    pods = logs.pods_lezen(stdout, releases)
    for app in config['apps']:
        if not any(releases[p['release']] == app for p in pods):
            run.probleem('%s: geen pods' % app, 'geen pods met %s=%s in %s' % (
                logs.LABEL, config['apps'][app]['release'], config['namespace']))
    for pod in pods:
        app = releases[pod['release']]
        for container, herstarts in pod['containers'].items():
            sleutel = '%s/%s' % (pod['pod'], container)
            run.actief.add(sleutel)
            container_ophalen(run, bron, config, app, pod['pod'], container, herstarts,
                              status['containers'].get(sleutel), opslaan)
    for sleutel, oud in status['containers'].items():
        if sleutel not in run.actief:
            run.gemist.append('%s %s: verdwenen sinds de vorige run; regels na %s zijn niet meer op te halen' % (
                oud['app'], sleutel, logs.tijd_lokaal(oud['tot'])))
    return run, None


def fingerprints(run, config):
    """({id: fp}, {uur: {id: aantal}}): per fingerprint de velden, het aantal, de eerste en laatste tijd
    en een paar voorbeelden, en de aantallen per uur (UTC) voor PKI-1167."""
    fps, per_uur = {}, {}
    for app, entry in run.entries:
        id_, velden = parsers.fingerprint(app, entry, config['eigen_pakketten'], config['apps'][app]['normalisaties'])
        fp = fps.setdefault(id_, {'velden': velden, 'aantal': 0, 'eerst': entry.tijd, 'laatst': entry.tijd,
                                  'voorbeelden': []})
        fp['aantal'] += 1
        fp['eerst'], fp['laatst'] = min(fp['eerst'], entry.tijd), max(fp['laatst'], entry.tijd)
        if len(fp['voorbeelden']) < VOORBEELDEN:
            fp['voorbeelden'].append(entry)
        uur = datetime.fromtimestamp(entry.tijd // logs.NS, tz=timezone.utc).strftime('%Y-%m-%dT%HZ')
        per_uur.setdefault(uur, Counter())[id_] += 1
    return fps, {u: dict(c) for u, c in sorted(per_uur.items())}


def status_bijwerken(status, run, fps, gemeld):
    """De nieuwe status: de containers van de pods die er nog zijn (met de oude stand als het ophalen
    mislukte), en per fingerprint wanneer hij voor het eerst en het laatst gezien is. `gemeld` is
    {fingerprint: (moment, melding)} voor wat deze run meldde, met de notitie waarin het staat."""
    containers = {k: v for k, v in status['containers'].items() if k in run.actief}
    containers.update(run.containers)
    bekend = dict(status['fingerprints'])
    for id_, fp in fps.items():
        laatst = logs.tijd_lokaal(fp['laatst'])
        if id_ in bekend:
            bekend[id_] = dict(bekend[id_], laatst=laatst, totaal=bekend[id_]['totaal'] + fp['aantal'])
        else:
            moment, melding = gemeld.get(id_, ('', ''))
            bekend[id_] = dict(fp['velden'], eerst=logs.tijd_lokaal(fp['eerst']), laatst=laatst,
                               totaal=fp['aantal'], gemeld=moment, melding=melding)
    return {'containers': containers, 'fingerprints': bekend}


def nieuwe_fingerprints(fps, negeren, status):
    """De fingerprints die nog nooit gezien zijn en niet genegeerd worden, de ERRORs eerst."""
    nieuw = [fp for fp in fps if fp not in negeren and fp not in status['fingerprints']]
    return sorted(nieuw, key=lambda fp: (fps[fp]['velden']['level'] != 'ERROR', fps[fp]['velden']['app'],
                                         -fps[fp]['aantal']))


def tonen(run, fps, nieuw, genegeerd):
    for app, tellen in sorted(run.per_app.items()):
        print('  %-24s %6d regels, %4d ERROR, %4d WARN' % (app, tellen['regels'], tellen['ERROR'], tellen['WARN']))
    print('fingerprints: %d, waarvan %d nieuw en %d genegeerd' % (len(fps), len(nieuw), len(genegeerd)))
    for fp in nieuw:
        v = fps[fp]['velden']
        print('  nieuw %s %s %s %dx: %s%s' % (fp, v['app'], v['level'], fps[fp]['aantal'], v['bericht'][:120],
                                              ' @ %s' % v['frame'] if v['frame'] else ''))
    for regel in run.problemen + run.gemist + run.herstarts:
        print('  ! %s' % regel)


# --- Loes headless ---------------------------------------------------------------------------

def nieuwe_notitie(datum, soort='loes'):
    stem, n = '%s-%s' % (soort, datum), 1
    MELDINGEN.mkdir(parents=True, exist_ok=True)
    while (MELDINGEN / (stem + '.md')).exists() or (LOGS / (stem + '.jsonl')).exists():
        n += 1
        stem = '%s-%s-%d' % (soort, datum, n)
    return MELDINGEN / (stem + '.md'), stem


def voorbeeld(entry):
    regels = entry.regels[:MAX_REGELS]
    if len(entry.regels) > MAX_REGELS:
        regels.append('... (%d regels meer)' % (len(entry.regels) - MAX_REGELS))
    return '[%s]\n%s' % (logs.tijd_lokaal(entry.tijd), '\n'.join(regels))


def fingerprint_blok(fp, fps, config):
    v = fps[fp]['velden']
    regels = ['### `%s` (%s, %s, %dx in deze run)' % (fp, v['app'], v['level'], fps[fp]['aantal']), '',
              '- logger: `%s`' % (v['logger'] or '-'), '- bericht (genormaliseerd): `%s`' % v['bericht'],
              '- bovenste eigen frame: `%s`' % (v['frame'] or '-'),
              '- broncode: `%s`' % tilde(PROJECTEN / config['apps'][v['app']]['repo']), '', '```text']
    regels += [voorbeeld(e) for e in fps[fp]['voorbeelden']]
    return '\n'.join(regels + ['```'])


def prompt(run, nieuw, fps, config, notitie, moment, test):
    datum = moment.date().isoformat()
    blokken = '\n\n'.join(fingerprint_blok(fp, fps, config) for fp in nieuw)
    overig = run.problemen + run.gemist + run.herstarts
    return Template((HEADLESS / 'prompt.md').read_text()).substitute(
        moment=moment.isoformat(), datum=datum, notitie=tilde(notitie), aantal=len(nieuw), fingerprints=blokken,
        apps=', '.join(config['apps']), namespace=config['namespace'],
        overig='\n'.join('- %s' % r for r in overig) or '- niets',
        test=('**Dit is een test met nagemaakte logs.** Ga ze toch na, zet `TEST` in de titel van de notitie, '
              'en verwacht dat de echte logs iets anders laten zien.\n') if test else '',
        onderwerp='Loes TEST:' if test else 'Loes:')


def claude_args(notitie):
    settings = json.loads((HEADLESS / 'settings.json').read_text())
    settings['permissions']['allow'].append('Edit(%s)' % tilde(notitie))
    settings['claudeMdExcludes'] = [str(HOME / '.claude/CLAUDE.md')]
    settings['hooks'] = {'PreToolUse': [{'matcher': 'mcp__claude_ai_Gmail__.*', 'hooks': [
        {'type': 'command', 'command': '/usr/bin/python3 -I "%s" Loes' % MAIL_HOOK}]}]}
    return ['--add-dir', str(MELDINGEN), '--add-dir', str(PROJECTEN), '--setting-sources', 'project,local',
            '--settings', json.dumps(settings), '--permission-mode', 'dontAsk', '--permission-prompts', 'none']


def omgeving():
    env = {'HOME': str(HOME), 'USER': HOME.name, 'LOGNAME': HOME.name, 'LANG': 'en_US.UTF-8',
           'PATH': ':'.join(BASIS_PATH)}
    if os.environ.get('SSH_AUTH_SOCK'):  # nagaan.py heeft hem nodig
        env['SSH_AUTH_SOCK'] = os.environ['SSH_AUTH_SOCK']
    return env


def log_uitlezen(log):
    """(result, mails): het result-event en per send_message of hij lukte."""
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


def build_index():
    subprocess.run([sys.executable, str(VAULT / 'scripts/build_index.py')], check=False, capture_output=True)


def loes_starten(run, nieuw, fps, config, model, test):
    """Eén sessie met Loes. Geeft (gelukt, reden, sessie)."""
    LOGS.mkdir(parents=True, exist_ok=True)
    moment = nu_lokaal()
    notitie, stem = nieuwe_notitie(moment.date().isoformat())
    log = LOGS / (stem + '.jsonl')
    sessie = str(uuid.uuid4())
    args = (['claude', '-p', prompt(run, nieuw, fps, config, notitie, moment, test),
             '--session-id', sessie, '-n', stem, '--model', model, '--output-format', 'stream-json', '--verbose']
            + claude_args(notitie))
    info = {'model': model, 'log': tilde(log), 'notitie': notitie.stem}
    print('Loes gestart: sessie %s, log %s' % (sessie, tilde(log)))
    with open(log, 'w') as uit:
        try:
            returncode = subprocess.run(args, cwd=LOES, env=omgeving(), stdin=subprocess.DEVNULL, stdout=uit,
                                        stderr=subprocess.STDOUT, timeout=TIMEOUT * 60).returncode
        except subprocess.TimeoutExpired:
            return False, 'sessie duurde langer dan %d minuten' % TIMEOUT, info
    if notitie.exists():  # frontmatter opnieuw, met quotes (zie Ward)
        fm, tekst = agentruns.notitie_lezen(notitie)
        if fm:
            agentruns.notitie_schrijven(notitie, fm, tekst)
    build_index()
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
    if 'LOES_STATUS: done' not in tekst:
        return False, 'geen LOES_STATUS: done', info
    return True, tilde(notitie), info


def inventaris_schrijven(nieuw, fps, config, moment):
    """De eerste run (`--zonder-loes`): alle nieuwe fingerprints in één notitie, om door te nemen."""
    notitie, _ = nieuwe_notitie(moment.date().isoformat(), 'inventaris')
    per_app = Counter(fps[fp]['velden']['app'] for fp in nieuw)
    tekst = ['# Loes: inventaris van %s' % moment.date().isoformat(), '',
             'De run van %s zonder sessie met Loes vond %d fingerprints die nog niet bekend waren en niet '
             'genegeerd worden (%s). Ze zijn nu bekend. Neem ze door: elk komt op de lijst met genegeerde '
             'fingerprints (`data/loes/negeren.json`, met een reden) of krijgt een eigen issue in het project '
             'van de applicatie. Zie [[loes-logbewaking]].' % (
                 moment.isoformat(), len(nieuw), ', '.join('%s %d' % kv for kv in sorted(per_app.items()))), '']
    for fp in sorted(nieuw, key=lambda f: (fps[f]['velden']['app'], fps[f]['velden']['level'], -fps[f]['aantal'])):
        tekst += [fingerprint_blok(fp, fps, config), '']
    agentruns.notitie_schrijven(notitie, {
        'description': 'Loes %s - inventaris van %d fingerprints bij de eerste run' % (
            moment.date().isoformat(), len(nieuw)), 'tags': ['loes']}, '\n'.join(tekst))
    build_index()
    return notitie


# --- Run-notitie voor het agents-dashboard ---------------------------------------------------

def run_schrijven(velden, tekst):
    path = RUNS / 'loes-logs.md'
    vorige = agentruns.notitie_lezen(path)[0] if path.exists() else {}
    fm = dict({'agent': 'loes', 'onderwerp': ONDERWERP, 'aandacht': vorige.get('aandacht', [])}, **velden)
    fm = {k: v for k, v in fm.items() if v is not None}
    fm['description'] = agentruns.beschrijving(fm)
    agentruns.notitie_schrijven(path, fm, tekst, VELDEN)


def run_starten(moment):
    RUNS.mkdir(parents=True, exist_ok=True)
    run_schrijven({'status': 'running', 'started': moment.isoformat(), 'ended': '', 'resume': RESUME,
                   'pid': os.getpid()}, '# Loes: logs\n\nDe runner draait sinds %s.\n' % moment.isoformat())


def run_afsluiten(moment, run, fout, nieuw, fps, gelukt, reden, sessie, open_):
    """Aandachtspunten: de problemen van deze run, en alle fingerprints die nog openstaan (ook van
    eerdere runs), zodat een melding blijft staan tot ik hem afhandel."""
    mislukt = not gelukt
    punten = ([fout] if fout else []) + (run.problemen if run else []) + [aandachtspunt(fp, v) for fp, v in open_]
    regels = ['# Loes: logs', '', 'Laatste run: %s.' % moment.isoformat()]
    if fout:
        regels += ['', 'De pods waren niet op te halen: %s. De status is niet bijgewerkt.' % fout]
    if run:
        regels += ['', '| Applicatie | Nieuwe regels | ERROR | WARN |', '| --- | --- | --- | --- |']
        regels += ['| %s | %d | %d | %d |' % (app, t['regels'], t['ERROR'], t['WARN'])
                   for app, t in sorted(run.per_app.items())]
        regels += ['', '%d fingerprints in deze run, %d nieuw.' % (len(fps), len(nieuw))]
        regels += ['- `%s` %s %s %dx: %s' % (fp, fps[fp]['velden']['app'], fps[fp]['velden']['level'],
                                             fps[fp]['aantal'], fps[fp]['velden']['bericht'][:160]) for fp in nieuw]
        if sessie:
            regels.append('Loes: %s ([[%s]]).' % ('klaar' if gelukt else 'mislukt, %s' % reden, sessie['notitie']))
        for kop, lijst in (('Problemen', run.details), ('Gemiste pods', run.gemist), ('Herstarts', run.herstarts)):
            if lijst:
                regels += ['', '%s:' % kop, ''] + ['- %s' % r for r in lijst]
    if open_:
        regels += ['', 'Openstaand: gemeld, nog niet afgehandeld. Afhandelen met een regel in '
                   '`data/loes/negeren.json` (met een reden) of `data/loes/afgehandeld.json` (met een notitie).', '']
        regels += ['- `%s` %s %s: %s (sinds %s%s)' % (
            fp, v['app'], v['level'], v['bericht'][:160], v.get('gemeld') or v['eerst'],
            ', [[%s]]' % v['melding'] if v.get('melding') else '') for fp, v in open_]
    regels += ['', 'De runner schrijft deze notitie bij elke run opnieuw; zie [[loes-logbewaking]].']
    velden_run = {'status': 'failed' if mislukt else 'done', 'started': moment.isoformat(),
                  'ended': nu_lokaal().isoformat(), 'aandacht': punten,
                  'reason': 'sessie met Loes mislukt: %s' % reden if mislukt else None,
                  'step': 'loes' if mislukt else None, 'resume': RESUME if mislukt else None, 'pid': None}
    if sessie:
        velden_run.update(sessie)
    run_schrijven(velden_run, '\n'.join(regels) + '\n')


# --- Main ------------------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description='Runner van Loes: nieuwe fouten en waarschuwingen in de logs.')
    parser.add_argument('--dry-run', action='store_true', help='alleen ophalen en tonen')
    parser.add_argument('--zonder-loes', action='store_true', help='eerste run: geen sessie, wel een inventaris')
    parser.add_argument('--invoer', type=Path, help='pods en logs uit JSON in plaats van over SSH, om te testen')
    parser.add_argument('--opslaan', type=Path, help='map om de ruwe opgehaalde logs in te bewaren')
    parser.add_argument('--status', type=Path, help='andere statusmap (standaard %s, bij een test geen)' % tilde(LOES))
    parser.add_argument('--model', default=DEFAULT_MODEL, help='model voor Loes (standaard %(default)s)')
    args = parser.parse_args()
    sys.stdout.reconfigure(line_buffering=True)
    test = bool(args.invoer)
    statusmap = args.status or (None if test else LOES)

    lock = None if args.dry_run else lock_nemen()
    if not args.dry_run and lock is None:
        print('%s: er draait al een runner, gestopt' % nu_lokaal().isoformat())
        sys.exit(0)
    moment = nu_lokaal()
    print('--- %s' % moment.isoformat())
    config, negeren = config_lezen(CONFIG), negeren_lezen(NEGEREN)
    afgehandeld = afgehandeld_lezen(AFGEHANDELD, negeren)
    dashboard = bool(statusmap) and not args.dry_run and not test
    if dashboard:
        run_starten(moment)
    status = status_lezen(statusmap) if statusmap else {'containers': {}, 'fingerprints': {}}
    bron = logs.BestandBron(json.loads(args.invoer.read_text())) if test else logs.SshBron(config['server'])
    if args.opslaan:
        args.opslaan.mkdir(parents=True, exist_ok=True)
    run, fout = ophalen(bron, config, status, args.opslaan)
    if fout:
        print('! %s' % fout)
        if dashboard:
            run_afsluiten(moment, None, fout, [], {}, True, '', None, openstaand(status, negeren, afgehandeld))
            build_index()
        sys.exit(2)

    fps, per_uur = fingerprints(run, config)
    genegeerd = [fp for fp in fps if fp in negeren]
    nieuw = nieuwe_fingerprints(fps, negeren, status)
    tonen(run, fps, nieuw, genegeerd)
    if args.dry_run:
        sys.exit(1 if nieuw or run.problemen else 0)

    gelukt, reden, sessie, gemeld = True, '', None, {}
    if nieuw and args.zonder_loes:
        inventaris = inventaris_schrijven(nieuw, fps, config, moment)
        print('inventaris: %s' % tilde(inventaris))
        gemeld = {fp: (moment.isoformat(), inventaris.stem) for fp in nieuw}
    elif nieuw:
        gelukt, reden, sessie = loes_starten(run, nieuw, fps, config, args.model, test)
        print('Loes: %s' % ('klaar, %s' % reden if gelukt else 'mislukt, %s' % reden))
        gemeld = {fp: (moment.isoformat(), sessie['notitie']) for fp in nieuw} if gelukt else {}
        if not gelukt and not dashboard:  # anders meldt de watcher de `failed`-run
            agentruns.melden('Loes-run mislukt', reden)
    if gelukt and statusmap:
        status = status_bijwerken(status, run, fps, gemeld)
        status_schrijven(statusmap, status, per_uur, moment)
    open_ = openstaand(status, negeren, afgehandeld)
    print('openstaand: %d' % len(open_))
    if dashboard:
        run_afsluiten(moment, run, None, nieuw, fps, gelukt, reden, sessie, open_)
        build_index()
    sys.exit(0 if gelukt else 1)


if __name__ == '__main__':
    main()
