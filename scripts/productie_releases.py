#!/usr/bin/python3
"""Release branches afronden voor een productie-uitrol: stap 2, in eigen clones.

Klaarzetten (standaard, pusht niets): per image-repo uit data/staging-repos.json met een open
release branch maakt het in ~/productie-runs/<repo> de branch feature/next-version vanaf de
release branch, met één commit "Update for next development version": de volgende minor
(Maven, Gradle, sbt: met -SNAPSHOT; npm: zonder, in package.json en package-lock.json), de
app-versie in application.properties (vierde cijfer op .0) en bij npm het base image weer los.
Daarna een proefmerge met develop. Geeft die een conflict, of moet er een Flyway-migratie
hernoemd worden (zie productie_overzicht.py), dan wordt origin/develop in feature/next-version
gemerged. Een conflict lost het script alleen zelf op als de ene kant de andere al bevat; anders
is het een afwijking. Na de merge volgen de renames. Tot slot controleert het per repo de diff:
de versiebump mag alleen de verwachte regels raken, en het resultaat van de merge naar develop
alleen de versie-, app-versie- en base-imagebestanden. De stand komt in ~/productie-runs/state.json.

--push (per repo een eigen thread): controleert dat de branch, de release branch en (na een merge
van develop) origin/develop nog zo staan als bij het klaarzetten, pusht alleen feature/next-version
(nooit --force), maakt de PR's "Release X.Y.Z" (release branch → master) en "Update for next
development version" (→ develop), merget ze met een merge commit zodra de checks groen zijn en
GitHub ze mergeable vindt, en volgt release.yml op master tot de tag X.Y.Z op de merge commit staat.
Daarna controleert het dat GitHub de branches heeft opgeruimd.

Gebruik: productie_releases.py [--push] [--repos A,B] [--uit BESTAND]. Met --uit komt de
samenvatting als sectie in de uitrolnotitie.
"""
import datetime
import difflib
import importlib.util
import json
import os
import re
import subprocess
import sys
import threading
import time

RUNS = os.path.expanduser('~/productie-runs')
STATE = os.path.join(RUNS, 'state.json')
START, EIND = '<!-- releases:start -->', '<!-- releases:eind -->'
BRANCH = 'feature/next-version'
BUMP = 'Update for next development version'
CO_AUTHOR = 'Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>'
OPGELOST_NL = {'regels': 'per regel samengevoegd (versieregel opnieuw gebumpt)', 'develop': 'kant van develop genomen',
               'release': 'kant van de release genomen'}
OPGELOST_EN = {'regels': 'merged line by line, with the version bump reapplied to version lines',
               'develop': 'kept the `develop` side, which already contained the release change',
               'release': 'kept the release side, which already contained the `develop` change'}
PR_VOET = '\n\nOpened by `productie_releases.py` for a production release.\n\n🤖 Generated with [Claude Code](https://claude.com/claude-code)'


def laad(naam):
    spec = importlib.util.spec_from_file_location(
        naam, os.path.join(os.path.dirname(os.path.abspath(__file__)), naam + '.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


po = laad('productie_overzicht')
rb, fe = po.ip.rb, laad('staging_frontends')
Afwijking, git, vervang_eenmaal = rb.Afwijking, rb.git, rb.vervang_eenmaal
checks_afwachten, mergen = fe.checks_afwachten, fe.mergen


def gh(*args):
    return subprocess.run(['gh', *args], check=True, capture_output=True, text=True).stdout


def clone(org, repo):
    pad = os.path.join(RUNS, repo)
    if not os.path.isdir(os.path.join(pad, '.git')):
        os.makedirs(RUNS, exist_ok=True)
        subprocess.run(['git', 'clone', '-q', 'git@github.com:%s/%s.git' % (org, repo), pad],
                       check=True, capture_output=True, text=True)
    git(pad, 'config', 'core.autocrlf', 'false')
    if os.path.exists(os.path.join(pad, '.git', 'MERGE_HEAD')):
        git(pad, 'merge', '--abort')
    git(pad, 'fetch', '-q', '--prune', '--prune-tags', '--tags', 'origin')
    git(pad, 'checkout', '-q', '--detach', 'origin/develop')
    git(pad, 'reset', '-q', '--hard')
    git(pad, 'clean', '-qfdx')
    return pad


# --- klaarzetten ---------------------------------------------------------------------------------

def npm_versie(pad, oud, nieuw):
    """Zet de versie in package.json en bovenin package-lock.json; geeft de gewijzigde regels."""
    wijzigingen = [vervang_eenmaal(pad, 'package.json', r'^  "version": "%s",$' % re.escape(oud),
                                   lambda m: '  "version": "%s",' % nieuw)]
    lock = os.path.join(pad, 'package-lock.json')
    tekst = open(lock, newline='').read()
    for patroon, inspring in [(r'\A\{\n  "name": "[^"]+",\n(  "version": )"%s"', '  '),
                              (r'\n  "packages": \{\n    "": \{\n      "name": "[^"]+",\n(      "version": )"%s"', '      ')]:
        p = re.compile(patroon % re.escape(oud))
        if len(p.findall(tekst)) != 1:
            raise Afwijking('versie %s niet precies één keer op de verwachte plek in package-lock.json' % oud)
        tekst = p.sub(lambda m: m.group(0)[:-len(oud) - 2] + '"%s"' % nieuw, tekst)
        wijzigingen.append(('%s"version": "%s",' % (inspring, oud), '%s"version": "%s",' % (inspring, nieuw)))
    open(lock, 'w', newline='').write(tekst)
    return wijzigingen


def versiebump(cfg, entry, pad, versie):
    """Doet de versiebump in de working copy; geeft (bestanden, [(oud, nieuw)])."""
    soort = cfg['versies'][entry['versie']]
    volgende = po.volgende(versie)
    bestanden, wijzigingen = {soort['bestand']}, []
    if entry['versie'] == 'npm':
        bestanden.add('package-lock.json')
        wijzigingen += npm_versie(pad, versie, volgende)
        image = cfg['images'][entry['image']['soort']]
        oud, nieuw = vervang_eenmaal(pad, entry['image']['bestand'], image['huidig'], lambda m: image['los'])
        if oud != nieuw:
            bestanden.add(entry['image']['bestand'])
            wijzigingen.append((oud, nieuw))
    else:
        regel = soort['regel'].replace('-SNAPSHOT', '')
        oud, nieuw = vervang_eenmaal(pad, soort['bestand'], regel,
                                     lambda m: m.group(0).replace(m.group('v'), volgende + '-SNAPSHOT'))
        if re.search(regel, oud).group('v') != versie:
            raise Afwijking('versie in `%s` is niet %s' % (soort['bestand'], versie))
        wijzigingen.append((oud, nieuw))
    if entry.get('app_versie'):
        app = entry['app_versie']
        oud_v = [None]

        def app_nieuw(m):
            oud_v[0] = m.group('v')
            delen = m.group('v').split('.')
            return m.group(0).replace(m.group('v'), volgende + ('.0' if len(delen) == 4 else ''))
        oud, nieuw = vervang_eenmaal(pad, app['bestand'], app['regel'], app_nieuw)
        if not oud_v[0].startswith(versie):
            raise Afwijking('app-versie `%s` hoort niet bij %s' % (oud_v[0], versie))
        bestanden.add(app['bestand'])
        wijzigingen.append((oud, nieuw))
    return bestanden, wijzigingen


def regels_diff(pad, van, tot):
    weg, erbij = [], []
    for regel in git(pad, 'diff', '--unified=0', van, tot).split('\n'):
        if regel.startswith('-') and not regel.startswith('---'):
            weg.append(regel[1:])
        elif regel.startswith('+') and not regel.startswith('+++'):
            erbij.append(regel[1:])
    return sorted(weg), sorted(erbij)


def bevat(basis, van, naar):
    """True als 'naar' de wijzigingen van basis → van al bevat (op regelniveau)."""
    erbij, weg = set(), set()
    for regel in difflib.ndiff(basis, van):
        if regel.startswith('+ '):
            erbij.add(regel[2:])
        elif regel.startswith('- '):
            weg.add(regel[2:])
    naar_set = set(naar)
    return erbij <= naar_set and not ((weg - erbij) & naar_set)


def hunks(basis, kant):
    """Wijzigingen van basis naar kant als [(i1, i2, nieuwe regels)], zonder context."""
    sm = difflib.SequenceMatcher(None, basis, kant, autojunk=False)
    return [(i1, i2, kant[j1:j2]) for op, i1, i2, j1, j2 in sm.get_opcodes() if op != 'equal']


def overlap(a, b):
    """Raken twee hunks dezelfde regels van de basis (of voegen ze op dezelfde plek in)?"""
    (a1, a2, _), (b1, b2, _) = a, b
    if a1 < a2 and b1 < b2:
        return a1 < b2 and b1 < a2
    if a1 == a2 and b1 == b2:
        return a1 == b1
    if a1 == a2:
        return b1 < a1 < b2
    return a1 < b1 < a2


def merge_per_regel(basis, ours, theirs, herhaal):
    """Driewegmerge zonder context. Overlappende hunks alleen als ze gelijk zijn, of als het één
    versieregel is die aan beide kanten veranderde: dan de regel van develop met de versiebump erop.
    Geeft de samengevoegde regels, of None."""
    alle = sorted([(h, 'o') for h in hunks(basis, ours)] + [(h, 't') for h in hunks(basis, theirs)],
                  key=lambda x: (x[0][0], x[0][1]))
    # Groepen van hunks die elkaar (via elkaar) overlappen.
    groepen = []
    for h, kant in alle:
        if groepen and any(overlap(h, g) for g, _ in groepen[-1]):
            groepen[-1].append((h, kant))
        else:
            groepen.append([(h, kant)])
    gekozen = []
    for groep in groepen:
        if len(groep) == 1:
            gekozen.append(groep[0][0])
            continue
        if len(groep) != 2 or groep[0][1] == groep[1][1]:
            return None
        o, t = [h for h, k in sorted(groep, key=lambda x: x[1])]  # 'o' vóór 't'
        if o == t:
            gekozen.append(o)
        elif o[:2] == t[:2] and o[1] - o[0] == 1 and len(o[2]) == len(t[2]) == 1 and herhaal(t[2][0]):
            gekozen.append((t[0], t[1], [herhaal(t[2][0])]))
        else:
            return None
    uit, pos = [], 0
    for i1, i2, nieuw in gekozen:
        uit += basis[pos:i1] + nieuw
        pos = i2
    return uit + basis[pos:]


def herhaler(cfg, entry, volgende):
    """Past de versiebump toe op een versieregel van develop; None als de regel geen versieregel is."""
    patronen = []
    if entry['versie'] != 'npm':
        patronen.append((cfg['versies'][entry['versie']]['regel'], False))
    if entry.get('app_versie'):
        patronen.append((entry['app_versie']['regel'], True))

    def herhaal(regel):
        for patroon, app in patronen:
            m = re.search(patroon, regel)
            if m:
                v = volgende + ('.0' if app and len(m.group('v').split('.')) == 4 else '')
                return regel[:m.start('v')] + v + regel[m.end('v'):]
        return None
    return herhaal


def conflict_oplossen(pad, bestand, herhaal):
    """Lost een conflict op als het kan zonder iets te verliezen; geeft wat er gekozen is."""
    try:
        basis, ours, theirs = [git(pad, 'show', ':%d:%s' % (n, bestand)).split('\n') for n in (1, 2, 3)]
    except subprocess.CalledProcessError:
        raise Afwijking('conflict in `%s` is geen gewone inhoudelijke wijziging (toegevoegd of verwijderd)' % bestand)
    samen = merge_per_regel(basis, ours, theirs, herhaal)
    if samen is not None:
        open(os.path.join(pad, bestand), 'w', newline='').write('\n'.join(samen))
        git(pad, 'add', '--', bestand)
        return 'regels'
    if bevat(basis, ours, theirs):
        git(pad, 'checkout', '--theirs', '--', bestand)
        kant = 'develop'
    elif bevat(basis, theirs, ours):
        git(pad, 'checkout', '--ours', '--', bestand)
        kant = 'release'
    else:
        raise Afwijking('conflict met develop in `%s`: geen van beide kanten bevat de andere, los het met de '
                        'hand op' % bestand)
    git(pad, 'add', '--', bestand)
    return kant


def renames(pad, migraties):
    """Hernoemt Flyway-migraties (pad, nieuwe naam); bij Java ook de klassenaam in het bestand."""
    gedaan = []
    for oud, nieuw_naam in migraties:
        nieuw = os.path.join(os.path.dirname(oud), nieuw_naam)
        git(pad, 'mv', oud, nieuw)
        if nieuw.endswith('.java'):
            van, naar = os.path.basename(oud)[:-5], nieuw_naam[:-5]
            bestand = os.path.join(pad, nieuw)
            tekst = open(bestand, newline='').read()
            if van not in tekst:
                raise Afwijking('klassenaam `%s` niet gevonden in `%s`' % (van, nieuw))
            open(bestand, 'w', newline='').write(tekst.replace(van, naar))
            git(pad, 'add', nieuw)
        gedaan.append('%s → %s' % (os.path.basename(oud), nieuw_naam))
    return gedaan


def klaarzetten(cfg, entry):
    org, repo = cfg['org'], entry['repo']
    info = po.release(cfg, entry)
    if info.get('geen_release'):
        return None
    andere = [a for a in info['afwijkingen'] if not a.startswith('Flyway-migratie')]
    if andere:
        raise Afwijking('; '.join(andere))
    versie, branch = info['versie'], info['branch']
    pad = clone(org, repo)
    if git(pad, 'ls-remote', '--heads', 'origin', BRANCH).strip():
        raise Afwijking('`%s` staat al op de remote' % BRANCH)
    if git(pad, 'rev-parse', 'origin/' + branch).strip() != info['sha']:
        raise Afwijking('`%s` is veranderd sinds het opvragen van de RC' % branch)

    git(pad, 'checkout', '-q', '-B', BRANCH, 'origin/' + branch)
    bestanden, wijzigingen = versiebump(cfg, entry, pad, versie)
    git(pad, 'add', *sorted(bestanden))
    git(pad, 'commit', '-q', '-m', BUMP)
    gewijzigd = set(git(pad, 'diff', '--name-only', 'origin/' + branch, 'HEAD').split())
    if gewijzigd != bestanden:
        raise Afwijking('versiebump raakt andere bestanden dan verwacht: %s' % ', '.join(sorted(gewijzigd ^ bestanden)))
    weg, erbij = regels_diff(pad, 'origin/' + branch, 'HEAD')
    if weg != sorted(w[0] for w in wijzigingen) or erbij != sorted(w[1] for w in wijzigingen):
        raise Afwijking('versiebump bevat andere regels dan verwacht')

    proef = subprocess.run(['git', 'merge-tree', '--write-tree', '--name-only', 'origin/develop', 'HEAD'],
                           cwd=pad, capture_output=True, text=True)
    conflicten = [r for r in proef.stdout.split('\n\n')[0].split('\n')[1:] if r] if proef.returncode == 1 else []
    if proef.returncode not in (0, 1):
        raise Afwijking('proefmerge met develop faalde: %s' % proef.stderr.strip())
    opgelost, hernoemd, develop_gemerged = [], [], False
    if conflicten or info['migraties']:
        develop_gemerged = True
        r = subprocess.run(['git', 'merge', '--no-ff', '--no-commit', 'origin/develop'], cwd=pad,
                           capture_output=True, text=True)
        open_ = git(pad, 'diff', '--name-only', '--diff-filter=U').split()
        if r.returncode and not open_:
            raise Afwijking('merge van develop faalde: %s' % (r.stderr or r.stdout).strip())
        herhaal = herhaler(cfg, entry, po.volgende(versie))
        for bestand in open_:
            opgelost.append([bestand, conflict_oplossen(pad, bestand, herhaal)])
        git(pad, 'commit', '-q', '--no-edit', '-m', 'Merge develop into %s' % BRANCH)
        if info['migraties']:
            hernoemd = renames(pad, info['migraties'])
            git(pad, 'commit', '-q', '-m', 'Rename Flyway migrations for the next release')
        resultaat = 'HEAD'
    else:
        resultaat = proef.stdout.split('\n')[0].strip()

    image_bestand = entry['image']['bestand']
    toegestaan = bestanden | {image_bestand} | {os.path.join(os.path.dirname(o), n) for o, n in info['migraties']} \
        | {o for o, _ in info['migraties']}
    naar_develop = set(git(pad, 'diff', '--name-only', 'origin/develop', resultaat).split())
    if not naar_develop <= toegestaan:
        raise Afwijking('de merge naar develop verandert meer dan de versie en het base image: %s'
                        % ', '.join('`%s`' % b for b in sorted(naar_develop - toegestaan)))
    weg_d, erbij_d = regels_diff(pad, 'origin/develop', resultaat)
    return {'versie': versie, 'volgende': po.volgende(versie), 'branch': branch, 'rc': info['rc'],
            'release_sha': info['sha'], 'sha': git(pad, 'rev-parse', 'HEAD').strip(),
            'develop': git(pad, 'rev-parse', 'origin/develop').strip(), 'develop_gemerged': develop_gemerged,
            'bump': [list(w) for w in wijzigingen], 'opgelost': opgelost, 'hernoemd': hernoemd,
            'naar_develop': {'weg': weg_d, 'erbij': erbij_d}}


# --- pushen en mergen ----------------------------------------------------------------------------

def pr_maken(org, repo, base, head, titel, tekst):
    url = gh('pr', 'create', '-R', '%s/%s' % (org, repo), '--base', base, '--head', head,
             '--title', titel, '--body', tekst + PR_VOET).strip().split('\n')[-1]
    return int(url.rstrip('/').rsplit('/', 1)[1])


def mergeable(org, repo, nr, pogingen=10):
    for _ in range(pogingen):
        pr = json.loads(gh('pr', 'view', str(nr), '-R', '%s/%s' % (org, repo), '--json', 'mergeable,mergeStateStatus'))
        if pr['mergeable'] == 'MERGEABLE':
            return
        if pr['mergeable'] == 'CONFLICTING':
            raise Afwijking('PR #%d heeft een conflict' % nr)
        time.sleep(6)
    raise Afwijking('GitHub vindt PR #%d niet mergeable (%s)' % (nr, pr['mergeStateStatus']))


def release_volgen(org, repo, sha, versie, max_minuten=20):
    """Wacht op release.yml voor de merge commit op master; controleert de tag."""
    einde = time.time() + max_minuten * 60
    run = None
    while time.time() < einde:
        time.sleep(15)
        runs = json.loads(gh('run', 'list', '-R', '%s/%s' % (org, repo), '--workflow', 'release.yml', '--commit', sha,
                             '--json', 'databaseId,status,conclusion,url'))
        if runs and runs[0]['status'] == 'completed':
            run = runs[0]
            break
    if not run:
        raise Afwijking('release.yml voor %s na %d minuten nog niet klaar' % (sha[:8], max_minuten))
    if run['conclusion'] != 'success':
        raise Afwijking('release.yml %s: %s' % (run['conclusion'], run['url']))
    tags = git(os.path.join(RUNS, repo), 'ls-remote', '--tags', 'origin', 'refs/tags/%s^{}' % versie).split()
    if not tags or tags[0] != sha:
        raise Afwijking('tag %s staat niet op de merge commit %s' % (versie, sha[:8]))
    return run['url']


def afronden(cfg, repo, m, bewaar):
    org, pad = cfg['org'], os.path.join(RUNS, repo)
    git(pad, 'fetch', '-q', '--prune', 'origin')
    if git(pad, 'rev-parse', 'refs/heads/' + BRANCH).strip() != m['sha']:
        raise Afwijking('lokale %s is veranderd sinds het klaarzetten' % BRANCH)
    if git(pad, 'rev-parse', 'origin/' + m['branch']).strip() != m['release_sha']:
        raise Afwijking('%s is veranderd sinds het klaarzetten; zet opnieuw klaar' % m['branch'])
    if m['develop_gemerged'] and git(pad, 'rev-parse', 'origin/develop').strip() != m['develop']:
        raise Afwijking('origin/develop is veranderd sinds de merge in %s; zet opnieuw klaar' % BRANCH)

    if 'gepusht' not in m:
        fe.pushen(pad, BRANCH)
        m['gepusht'] = datetime.datetime.now().isoformat(timespec='seconds')
        bewaar()
    titel = 'Release ' + m['versie']
    if 'master_pr' not in m:
        m['master_pr'] = pr_maken(org, repo, 'master', m['branch'], titel,
                                  'Release %s to production. Merging this PR with a merge commit makes `release.yml` '
                                  'retag RC `%s` as `%s`.' % (m['versie'], m['rc'], m['versie']))
        bewaar()
    if 'develop_pr' not in m:
        extra = ''
        if m['opgelost']:
            extra += '\n\n`develop` was merged into this branch first to resolve a conflict: ' + '; '.join(
                '`%s`: %s' % (b, OPGELOST_EN[k]) for b, k in m['opgelost']) + '.'
        if m['hernoemd']:
            extra += '\n\nFlyway migrations only on `develop` renamed to the next version: ' + ', '.join(
                '`%s`' % h for h in m['hernoemd']) + '.'
        m['develop_pr'] = pr_maken(org, repo, 'develop', BRANCH, BUMP,
                                   'Merges `%s` into `develop` and sets the version for the next development '
                                   'iteration (%s).%s' % (m['branch'], m['volgende'], extra))
        bewaar()
    head = json.loads(gh('pr', 'view', str(m['master_pr']), '-R', '%s/%s' % (org, repo), '--json', 'headRefOid'))
    if head['headRefOid'] != m['release_sha']:
        raise Afwijking('PR #%d wijst niet naar de tip met RC %s' % (m['master_pr'], m['rc']))

    for sleutel, nr, onderwerp, tekst in [
            ('master_merge', m['master_pr'], titel, 'Release %s to production (RC %s).' % (m['versie'], m['rc'])),
            ('develop_merge', m['develop_pr'], BUMP, 'Merge %s into develop and set the next development version %s.'
             % (m['branch'], m['volgende']))]:
        if sleutel in m:
            continue
        checks_afwachten(org, repo, nr)
        mergeable(org, repo, nr)
        m[sleutel] = mergen(org, repo, nr, '--merge', '--subject', '%s (#%d)' % (onderwerp, nr),
                            '--body', '%s\n\n%s' % (tekst, CO_AUTHOR))
        bewaar()
    if 'release_run' not in m:
        m['release_run'] = release_volgen(org, repo, m['master_merge'], m['versie'])
        bewaar()
    over = git(pad, 'ls-remote', '--heads', 'origin', m['branch'], BRANCH).split('\n')
    m['branches_over'] = [r.split('refs/heads/')[1] for r in over if r]
    m['klaar'] = datetime.datetime.now().isoformat(timespec='seconds')
    bewaar()


# --- state en samenvatting -----------------------------------------------------------------------

LOCK = threading.Lock()


def schrijf(state):
    with LOCK:
        json.dump(state, open(STATE, 'w'), indent=2)


def fout(m, e):
    if isinstance(e, subprocess.CalledProcessError):
        m['fout'] = '`%s` faalde: %s' % (' '.join(e.cmd[:3]), (e.stderr or e.stdout or '').strip()[:300])
    else:
        m['fout'] = str(e)


def status(m):
    if 'fout' in m:
        return '**fout**'
    if 'klaar' in m:
        s = 'klaar, [release.yml](%s)' % m['release_run']
        return s + (', branches nog op de remote: %s' % ', '.join(m['branches_over']) if m['branches_over'] else '')
    if 'master_merge' in m or 'develop_merge' in m:
        return 'deels gemerged'
    if 'gepusht' in m:
        return 'gepusht'
    return 'klaar voor `--push`'


def samenvatting(state):
    repos = state['repos']
    gepusht = any('gepusht' in m for m in repos.values())
    regels = [START, '## Releases afronden', '',
              ('Klaargezet op %s in `~/productie-runs`%s.' % (
                  state['datum'], ' en doorgezet met `--push`' if gepusht else
                  ', nog niets gepusht. Na controle: `productie_releases.py --push`')), '']
    fouten = [(r, m) for r, m in repos.items() if 'fout' in m]
    if fouten:
        regels += ['### Afwijkingen', ''] + ['- **%s**: %s' % (r, m['fout']) for r, m in fouten] + ['']
    rijen = [(r, m) for r, m in repos.items() if 'versie' in m]
    if rijen:
        regels += ['| Repo | Release | Versiebump | Merge van develop | Naar develop | PR\'s | Status |',
                   '| --- | --- | --- | --- | --- | --- | --- |']
        for r, m in rijen:
            bump = '<br>'.join('`%s` → `%s`' % (o.strip(), n.strip()) for o, n in m['bump'])
            merge = '<br>'.join(['`%s`: %s' % (b, OPGELOST_NL[k]) for b, k in m['opgelost']] +
                                ['hernoemd: ' + h for h in m['hernoemd']]) or \
                ('ja' if m['develop_gemerged'] else '-')
            naar = '<br>'.join('+`%s`' % e.strip() for e in m['naar_develop']['erbij']) or '-'
            prs = ', '.join('#%d' % m[k] for k in ('master_pr', 'develop_pr') if k in m) or '-'
            regels.append('| `%s` | `%s` (`%s`) | %s | %s | %s | %s | %s |' % (
                r, m['versie'], m['rc'], bump, merge, naar, prs, status(m)))
        regels.append('')
    zonder = [r for r, m in repos.items() if m.get('geen_release')]
    if zonder:
        regels += ['Geen open release branch (al afgerond of niet in deze release): %s.' % ', '.join(
            '`%s`' % z for z in zonder), '']
    return '\n'.join(regels + [EIND])


def schrijf_sectie(pad, sectie):
    """Vervangt de eigen sectie, of zet hem vóór de eerste ## (boven het overzicht van stap 1)."""
    tekst = open(pad).read() if os.path.exists(pad) else ''
    if START in tekst and EIND in tekst:
        tekst = tekst[:tekst.index(START)] + sectie + tekst[tekst.index(EIND) + len(EIND):]
    else:
        m = re.search(r'^## ', tekst, re.M)
        tekst = (tekst[:m.start()] + sectie + '\n\n' + tekst[m.start():]) if m else tekst.rstrip('\n') + '\n\n' + sectie + '\n'
    open(pad, 'w').write(tekst)


def main():
    args = sys.argv[1:]
    uit = args[args.index('--uit') + 1] if '--uit' in args else None
    alleen = set(args[args.index('--repos') + 1].split(',')) if '--repos' in args else None
    cfg = json.load(open(po.so.DATA))
    images = [e for e in cfg['repos'] if e['rol'] == 'image' and (alleen is None or e['repo'] in alleen)]
    if alleen and alleen - {e['repo'] for e in images}:
        raise SystemExit('Onbekende image-repo: %s' % ', '.join(sorted(alleen - {e['repo'] for e in images})))

    if '--push' in args:
        if not os.path.exists(STATE):
            raise SystemExit('Geen %s: zet eerst klaar' % STATE)
        state = json.load(open(STATE))
        threads = []
        for repo, m in state['repos'].items():
            if (alleen and repo not in alleen) or 'fout' in m or 'versie' not in m or 'klaar' in m:
                continue

            def werk(repo=repo, m=m):
                print('%s: afronden' % repo, file=sys.stderr)
                try:
                    afronden(cfg, repo, m, lambda: schrijf(state))
                except (Afwijking, subprocess.CalledProcessError) as e:
                    fout(m, e)
                schrijf(state)
                print('%s: %s' % (repo, m.get('fout') or 'klaar'), file=sys.stderr)
            t = threading.Thread(target=werk, daemon=True)
            t.start()
            threads.append(t)
        for t in threads:
            t.join()
    else:
        datum = datetime.date.today().isoformat()
        resultaten = {}
        for entry in images:
            print('%s …' % entry['repo'], file=sys.stderr)
            try:
                resultaten[entry['repo']] = klaarzetten(cfg, entry) or {'geen_release': True}
            except Afwijking as e:
                resultaten[entry['repo']] = {'fout': str(e)}
            except subprocess.CalledProcessError as e:
                resultaten[entry['repo']] = {}
                fout(resultaten[entry['repo']], e)
        vorige = json.load(open(STATE)) if alleen and os.path.exists(STATE) else {}
        if vorige.get('datum') == datum:
            resultaten = {**vorige['repos'], **resultaten}
        state = {'datum': datum, 'repos': resultaten}
        os.makedirs(RUNS, exist_ok=True)
        schrijf(state)

    sectie = samenvatting(state)
    if uit:
        schrijf_sectie(uit, sectie)
        print('Samenvatting geschreven in %s' % uit, file=sys.stderr)
    else:
        print(sectie)


if __name__ == '__main__':
    main()
