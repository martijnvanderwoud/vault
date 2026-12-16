"""Logregels van de applicaties ontleden tot entries, en entries tot fingerprints, voor Loes (PKI-1166).

Elke applicatie heeft een `formaat` in data/loes/config.json:

- `spring`: de standaard console-opmaak van Spring Boot (`base.xml`), zoals
  `2026-12-07T14:01:02.123+01:00  WARN 1 --- [iam] [main] o.s.b.Foo : bericht`, ook de oudere vorm
  zonder `[app]` en met een spatie in plaats van `T`.
  Spring kapt de threadnaam af op 15 tekens, dus daarin kan een `]` staan
  (`[agaProcessor]-0]`): de logger is het woord vlak voor ` : `.
- `logback`: het eigen pattern van notifications,
  `%d{yyyy-MM-dd HH:mm:ss.SSS} [%thread] %-5level %logger{36} - %msg%n`.
- `logfmt`: de logger van ZIO in notifications,
  `timestamp=... level=INFO thread=... message="..." location=nl.pompkracht.... file=... line=...`.
- `jul`: java.util.logging (in notifications via OpenTelemetry), twee regels:
  `Dec 04, 2026 12:32:19 AM klasse methode` en dan `WARNING: bericht`.
- `tslog`: tslog 5 in rostering-api (Node), in productie
  `2026-12-01 14:36:51.768<TAB>ERROR<TAB>dist/server.js:58<TAB>bericht`, en de JSON-regels van de
  logger van kafkajs (`{"level":"ERROR","logger":"kafkajs","message":...}`).
- `nextjs`: profile-presentation-ui. Een entry begint met `ERROR:`, `WARN:` of `INFO:` (eigen
  berichten via `console.log`), of met `⨯` of een kale `Error: ...`/`TypeError: ...` (fouten van
  Next.js zelf, level ERROR), of met de regel over een `origin` die niet bij de host past (ook
  ERROR); alleen regels die met `    at ` of `Read more: ` beginnen, horen erbij.
  De requestlog (`proxy.ts`) en de geheugenregels (`actions.ts`) beginnen met `[ISO-tijd]`: die tellen
  als herkend, maar zijn geen entry.

Een applicatie kan meer formaten door elkaar hebben (een lijst in de configuratie); een regel begint
een entry als een van de formaten hem herkent. Behalve bij `nextjs` hoort elke regel tot de volgende
start bij de entry (de stack trace). Kleurcodes (ANSI) gaan er altijd eerst af. De formaten zijn
nagekeken op echte logs van 2026-12-07.

Een fingerprint is applicatie + level + logger + genormaliseerd bericht + de bovenste stack frame
uit onze eigen code (zonder regelnummer, dat bij elke release verschuift).
"""
import hashlib
import json
import re
from dataclasses import dataclass, field

LEVELS = ('ERROR', 'WARN')  # alleen deze tellen voor Loes
ANSI = re.compile(r'\x1b\[[0-9;?]*[A-Za-z]')
MAX_BERICHT = 300

FORMATEN = ('spring', 'logback', 'logfmt', 'jul', 'tslog', 'nextjs')
SPRING = re.compile(
    r'^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}[.,]\d{3}\S*\s+(?P<level>ERROR|WARN|INFO|DEBUG|TRACE)\s+\d+\s+---\s+'
    r'(?:.*?\]\s+)?(?P<logger>\S+)\s+:\s?(?P<bericht>.*)$')
LOGBACK = re.compile(
    r'^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}\.\d{3} \[.*\] (?P<level>ERROR|WARN|INFO|DEBUG|TRACE)\s+'
    r'(?P<logger>\S+) - (?P<bericht>.*)$')
LOGFMT = re.compile(
    r'^timestamp=\S+ level=(?P<level>[A-Z]+) .*?message="(?P<bericht>(?:[^"\\]|\\.)*)"(?:.*? location=(?P<logger>\S+))?')
JUL_KOP = re.compile(r'^[A-Z][a-z]{2} \d{1,2}, \d{4} \d{1,2}:\d{2}:\d{2} [AP]M (?P<logger>\S+)(?: \S+)?$')
JUL = re.compile(r'^(?P<level>SEVERE|WARNING|INFO|CONFIG|FINE|FINER|FINEST): (?P<bericht>.*)$')
JUL_LEVELS = {'SEVERE': 'ERROR', 'WARNING': 'WARN', 'CONFIG': 'DEBUG', 'FINE': 'DEBUG', 'FINER': 'TRACE',
              'FINEST': 'TRACE'}
TSLOG = re.compile(
    r'^\d{4}[.-]\d{2}[.-]\d{2} \d{2}:\d{2}:\d{2}[.:]\d{3}\t(?P<level>SILLY|TRACE|DEBUG|INFO|WARN|ERROR|FATAL)\t'
    r'(?P<logger>[^\t]*)\t(?P<bericht>.*)$')
NEXTJS = re.compile(r'^(?P<level>ERROR|WARN|INFO):\s?(?P<bericht>.*)$')
NEXTJS_EIGEN = re.compile(r'^\s*⨯\s?(?P<bericht>.*)$')
NEXTJS_FOUT = re.compile(r'^(?P<bericht>(?:[A-Z]\w*)?Error(?: \[[^\]]+\])?: .*)$')
# De controle op de herkomst van een Server Action (action-handler.js): Next.js logt deze regel zonder
# level, vlak voor `Error: Invalid Server Actions request.`, en alleen hier staat de oorzaak in.
NEXTJS_ORIGIN = re.compile(
    r'^(?P<bericht>`(?:x-forwarded-host|host)` header with value `.*` does not match `origin` header .*'
    r'|`x-forwarded-host` or `host` headers are not provided\..*)$')
NEXTJS_TIJDREGEL = re.compile(r'^\[\d{4}-\d{2}-\d{2}T[\d:.]+Z\] ')
NEXTJS_VERVOLG = re.compile(r'^(    at |Read more: )')
CHUNK_HASH = re.compile(r'__[0-9a-z]{6,}(?=\._?\.js)')

JAVA_FRAME = re.compile(r'^\s+at (?:[\w.$/-]+/)?(?P<methode>[\w.$<>]+)\((?P<bron>[^)]*)\)')
NODE_FRAME = re.compile(r'^\s+at (?:(?P<functie>[^(]+?) \()?(?P<pad>[^():]+(?::\d+)*)\)?\s*$')
TSLOG_FRAME = re.compile(r'^\t(?P<pad>[^\t]+?)(?::\d+)+\s*$')
LOGGER_REGEL = re.compile(r':\d+(?::\d+)?$')

NORMALISATIES = [
    (re.compile(r'[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}'), '<uuid>'),
    (re.compile(r'\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(?::\d{2}(?:[.,]\d+)?)?(?:Z|[+-]\d{2}:?\d{2})?'), '<tijd>'),
    (re.compile(r'\d{4}-\d{2}-\d{2}'), '<datum>'),
    (re.compile(r'[\w.+-]+@[\w-]+(?:\.[\w-]+)+'), '<email>'),
    (re.compile(r'\b(?=[0-9a-fA-F]*\d)[0-9a-fA-F]{8,}\b'), '<hex>'),
    # Ids als presentatie-ids en tokens: lang, met letters en cijfers door elkaar.
    (re.compile(r'\b(?=[A-Za-z0-9_-]*\d)(?=[A-Za-z0-9_-]*[A-Za-z])[A-Za-z0-9_-]{16,}\b'), '<id>'),
    (re.compile(r'\d+'), '<n>'),
]


@dataclass
class Entry:
    level: str
    logger: str
    bericht: str  # de eerste regel, zonder tijd en level
    regels: list = field(default_factory=list)  # alle regels, ruw (zonder de tijd van kubectl)
    tijd: int = 0  # nanoseconden sinds epoch, van kubectl (`--timestamps`)


def zonder_ansi(tekst):
    return ANSI.sub('', tekst)


def normaliseren(tekst, extra=()):
    """Het bericht zonder ids, getallen en tijden. `extra` zijn eigen regels van de applicatie
    ([(patroon, vervanging)], uit de configuratie), die eerst gaan."""
    tekst = zonder_ansi(tekst).strip()
    for patroon, vervanging in list(extra) + NORMALISATIES:
        tekst = patroon.sub(vervanging, tekst)
    return re.sub(r'\s+', ' ', tekst)[:MAX_BERICHT]


def formaten_van(formaat):
    """De formaten van een applicatie: één naam of een lijst."""
    formaten = [formaat] if isinstance(formaat, str) else list(formaat)
    onbekend = [f for f in formaten if f not in FORMATEN]
    if not formaten or onbekend:
        raise ValueError('onbekend logformaat: %r' % (formaat,))
    if 'nextjs' in formaten and len(formaten) > 1:
        raise ValueError('nextjs gaat niet samen met andere formaten: %r' % (formaat,))
    return formaten


def _start(formaat, regel, jul_logger):
    """(level, logger, bericht) als `regel` in `formaat` een entry begint, anders None. `jul_logger` is
    de logger uit de kopregel van java.util.logging op de regel ervoor, of None."""
    if formaat == 'spring':
        m = SPRING.match(regel)
    elif formaat == 'logback':
        m = LOGBACK.match(regel)
    elif formaat == 'logfmt':
        m = LOGFMT.match(regel)
        if m:
            level = {'WARNING': 'WARN'}.get(m.group('level'), m.group('level'))
            return level, m.group('logger') or '', m.group('bericht').replace('\\"', '"')
        return None
    elif formaat == 'jul':
        m = JUL.match(regel) if jul_logger is not None else None
        return (JUL_LEVELS.get(m.group('level'), m.group('level')), jul_logger, m.group('bericht')) if m else None
    elif formaat == 'tslog':
        m = TSLOG.match(regel)
        if not m and regel.startswith('{'):
            try:
                data = json.loads(regel)
            except ValueError:
                return None
            if isinstance(data, dict) and isinstance(data.get('level'), str) and 'message' in data:
                level = data['level'].upper()
                level = {'NOTHING': 'INFO', 'WARNING': 'WARN'}.get(level, level)
                return level, str(data.get('logger', '')), str(data['message'])
            return None
    elif formaat == 'nextjs':
        m = NEXTJS.match(regel)
        if not m:
            eigen = NEXTJS_EIGEN.match(regel) or NEXTJS_FOUT.match(regel) or NEXTJS_ORIGIN.match(regel)
            return ('ERROR', 'next.js', eigen.group('bericht')) if eigen else None
        return m.group('level'), '', m.group('bericht')
    else:
        raise ValueError('onbekend logformaat: %r' % formaat)
    if not m:
        return None
    level = 'ERROR' if m.group('level') == 'FATAL' else m.group('level')
    return level, m.group('logger'), m.group('bericht')


def ontleden(formaat, regels):
    """(entries, herkend): alle entries (elk level) uit [(tijd, regel)], en hoeveel regels een entry
    begonnen. `herkend == 0` bij regels die er wel zijn, betekent een onbekende opmaak. `formaat` is
    één naam of een lijst."""
    formaten = formaten_van(formaat)
    entries, huidige, herkend, jul_logger = [], None, 0, None
    for tijd, ruw in regels:
        regel = zonder_ansi(ruw)
        if 'jul' in formaten:
            kop = JUL_KOP.match(regel)
            if kop:  # de kopregel sluit de vorige entry af; de entry begint op de volgende regel
                huidige, jul_logger = None, kop.group('logger')
                herkend += 1
                continue
        if formaten == ['nextjs'] and NEXTJS_TIJDREGEL.match(regel):  # requestlog of geheugenregel
            huidige = None
            herkend += 1
            continue
        start = next((s for s in (_start(f, regel, jul_logger) for f in formaten) if s), None)
        jul_logger = None
        if start:
            herkend += 1
            huidige = Entry(start[0], start[1], start[2], [regel], tijd)
            entries.append(huidige)
        elif huidige is None:
            continue
        elif formaten == ['nextjs']:
            if NEXTJS_VERVOLG.match(regel):
                huidige.regels.append(regel)
            else:
                huidige = None  # een regel zonder level: de entry is af
        else:
            huidige.regels.append(regel)
    return entries, herkend


def bovenste_frame(entry, eigen):
    """De bovenste stack frame uit onze eigen code, zonder regelnummer, of ''. `eigen` is de lijst
    met Java-pakketten (zoals `nl.pompkracht.`); voor Node telt elk pad buiten `node_modules`."""
    for regel in entry.regels[1:]:
        java = JAVA_FRAME.match(regel)
        if java:
            if any(java.group('methode').startswith(p) for p in eigen):
                return re.sub(r'\$\d+', '$<n>', java.group('methode'))
            continue
        node = NODE_FRAME.match(regel) or TSLOG_FRAME.match(regel)
        if node:
            pad = node.group('pad')
            if 'node_modules' in pad or pad.startswith(('node:', 'internal/')) or '<anonymous>' in pad:
                continue
            pad = CHUNK_HASH.sub('__<hash>', re.sub(r'(?::\d+)+$', '', pad.strip()))  # hash wisselt per build
            functie = (node.groupdict().get('functie') or '').strip()
            return normaliseren('%s (%s)' % (functie, pad) if functie else pad)
    return ''


def fingerprint(app, entry, eigen, extra=()):
    """(id, velden): de fingerprint van een entry. Het id is kort en stabiel; de velden zijn voor
    mensen (de lijst met genegeerde fingerprints, de prompt van Loes)."""
    velden = {'app': app, 'level': entry.level, 'logger': LOGGER_REGEL.sub('', entry.logger.strip()),
              'bericht': normaliseren(entry.bericht, extra), 'frame': bovenste_frame(entry, eigen)}
    sleutel = '\x1f'.join(velden[k] for k in ('app', 'level', 'logger', 'bericht', 'frame'))
    return hashlib.sha1(sleutel.encode('utf-8')).hexdigest()[:12], velden
