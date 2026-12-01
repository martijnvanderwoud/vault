#!/usr/bin/python3
"""Infra-PR voor een productie-uitrol: -release-branches gerebased en alle productietags, naar develop.

Stap 3 van de productie-uitrol. Werkt in een eigen clone in ~/productie-runs/infra. Maakt
feature/production-release-<datum> vanaf origin/develop en rebaset daar de -release-branches
(feature/<ISSUE>-release) op, alleen van hoofdissues met de YouTrack-tag "release candidate".
Daarna één commit met de productietags: per image-repo de release-tag X.Y.Z op de tip van master,
in de bestanden en regels onder `productie` in data/staging-repos.json (bij een chart ook `version`
en `appVersion` in Chart.yaml). De diff van die commit mag alleen die regels raken.
Slaagt alles, dan pusht het script alleen die branch (nooit --force) en maakt het de PR naar
develop. Mergen, en daarna develop → staging → master, doe ik zelf. Geeft een rebase een conflict,
dan stopt het script: los het op in de clone, rond af met `git rebase --continue` en draai het
script opnieuw; het gaat dan verder waar het was. --opnieuw gooit die stand weg, --droog pusht niet
en maakt geen PR.
Gebruik: productie_infra_pr.py [--droog] [--opnieuw] [--uit BESTAND]. Met --uit komt de samenvatting
als sectie in de uitrolnotitie, na de sectie van productie_releases.py.
"""
import datetime
import importlib.util
import json
import os
import re
import subprocess
import sys


def laad(naam):
    spec = importlib.util.spec_from_file_location(
        naam, os.path.join(os.path.dirname(os.path.abspath(__file__)), naam + '.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


pr = laad('productie_releases')
po, ip = pr.po, pr.po.ip
git, Afwijking, vervang_eenmaal = pr.git, pr.Afwijking, pr.vervang_eenmaal

RUNS = pr.RUNS
INFRA_STATE = os.path.join(RUNS, 'infra.json')
START, EIND = '<!-- infra-pr:start -->', '<!-- infra-pr:eind -->'
YOUTRACK = 'https://crimsoncricket.myjetbrains.com/youtrack/issue/'
VERSIE_RE = re.compile(r'refs/tags/(\d+\.\d+\.\d+)\^\{\}$')


def release_tag(org, repo):
    """De release-tag X.Y.Z op de tip van master; zonder zo'n tag een afwijking."""
    out = subprocess.run(['git', 'ls-remote', 'git@github.com:%s/%s.git' % (org, repo), 'refs/heads/master',
                          'refs/tags/*'], check=True, capture_output=True, text=True).stdout
    refs = [r.split('\t') for r in out.split('\n') if r]
    tip = next(sha for sha, ref in refs if ref == 'refs/heads/master')
    tags = [m.group(1) for sha, ref in refs for m in [VERSIE_RE.match(ref)] if m and sha == tip]
    if len(tags) != 1:
        raise Afwijking('%s release-tag(s) op de tip van `master` (%s), verwacht 1' % (len(tags), tip[:8]))
    return tags[0]


def voorbereiden(cfg):
    """Nieuwe stand: clone, branch, de release-tags per repo en de -release-branches die meegaan."""
    org, infra = cfg['org'], cfg['infra']
    pad_infra = os.path.join(RUNS, infra)
    if ip.rebase_bezig(pad_infra):
        git(pad_infra, 'rebase', '--abort')
    pad = pr.clone(org, infra)
    datum = datetime.date.today().isoformat()
    s = {'datum': datum, 'branch': 'feature/production-release-' + datum,
         'develop': git(pad, 'rev-parse', 'origin/develop').strip(), 'tags': {}, 'rc': [], 'niet_mee': []}
    if git(pad, 'ls-remote', '--heads', 'origin', s['branch']).strip():
        raise SystemExit('%s staat al op de remote' % s['branch'])
    for entry in cfg['repos']:
        if entry['rol'] != 'image':
            continue
        try:
            s['tags'][entry['repo']] = {'versie': release_tag(org, entry['repo'])}
        except Afwijking as e:
            s['tags'][entry['repo']] = {'fout': str(e)}
    s['hoofdissues'] = {h['id']: h['summary'] for h in po.hoofdissues()}
    # De -release-branches staan onder 'rc', zodat de rebase uit staging_infra_pr.py ongewijzigd werkt.
    for root_id, branch in sorted(po.release_branches(org, infra).items()):
        if root_id in s['hoofdissues']:
            s['rc'].append({'hoofdissue': root_id, 'branch': branch, 'status': 'open',
                            'tip': git(pad, 'rev-parse', 'origin/' + branch).strip()})
        else:
            s['niet_mee'].append({'hoofdissue': root_id, 'branch': branch})
    git(pad, 'checkout', '-q', '-B', s['branch'])
    return pad, s


def tags_committen(cfg, pad, s):
    """Eén commit met de productietags, met de diff-controle op alleen die regels."""
    wijzigingen = []
    for entry in cfg['repos']:
        t = s['tags'].get(entry['repo'])
        if not t or 'versie' not in t:
            continue
        t['oud'] = []
        for bestand, soorten in entry['productie'].items():
            for soort in soorten:
                regel = cfg['productie_regels'][soort]
                oud, nieuw = vervang_eenmaal(pad, bestand, regel,
                                             lambda m: m.group(0)[:m.start('tag') - m.start()] + t['versie'])
                t['oud'].append(re.search(regel, oud).group('tag'))
                if oud != nieuw:
                    wijzigingen.append((bestand, oud, nieuw))
        t['oud'] = sorted(set(t['oud']))
    if not wijzigingen:
        raise SystemExit('Geen productietags te wijzigen')
    git(pad, 'add', *sorted({w[0] for w in wijzigingen}))
    git(pad, 'commit', '-q', '-m', 'Production release ' + s['datum'])
    bestanden, weg, erbij = ip.diff_regels(pad, 'HEAD~1', 'HEAD')
    if bestanden != {w[0] for w in wijzigingen}:
        raise SystemExit('diff van de tag-commit raakt onverwachte bestanden: %s' % ', '.join(sorted(bestanden)))
    if weg != sorted(w[1] for w in wijzigingen) or erbij != sorted(w[2] for w in wijzigingen):
        raise SystemExit('diff van de tag-commit bevat andere regels dan de productietags')
    s['sha'] = git(pad, 'rev-parse', 'HEAD').strip()


def controleren_voor_push(pad, s):
    git(pad, 'fetch', '-q', '--prune', 'origin')
    if git(pad, 'rev-parse', 'origin/develop').strip() != s['develop']:
        raise SystemExit('origin/develop is veranderd sinds het begin; draai opnieuw met --opnieuw')
    for rc in s['rc']:
        if git(pad, 'rev-parse', 'origin/' + rc['branch']).strip() != rc['tip']:
            raise SystemExit('%s is veranderd sinds het begin; draai opnieuw met --opnieuw' % rc['branch'])
    if git(pad, 'rev-parse', 'refs/heads/' + s['branch']).strip() != s['sha']:
        raise SystemExit('lokale %s is veranderd na de tag-commit' % s['branch'])
    if git(pad, 'ls-remote', '--heads', 'origin', s['branch']).strip():
        raise SystemExit('%s staat intussen al op de remote' % s['branch'])


def tag_cel(t):
    oud = ', '.join('`%s`' % o for o in t.get('oud', []))
    return '%s → `%s`' % (oud, t['versie']) if oud and t.get('oud') != [t['versie']] else '`%s`' % t['versie']


def pr_body(s):
    regels = ['Production release, prepared on %s by `productie_infra_pr.py`.' % s['datum'], '',
              '## Image tags', '', '| Repo | Old | New |', '| --- | --- | --- |']
    regels += ['| `%s` | %s | `%s` |' % (r, ', '.join('`%s`' % o for o in t.get('oud', [])), t['versie'])
               for r, t in sorted(s['tags'].items()) if 'versie' in t]
    fouten = [r for r, t in sorted(s['tags'].items()) if 'versie' not in t]
    if fouten:
        regels += ['', 'Unchanged: ' + ', '.join('`%s`' % r for r in fouten) + '.']
    regels += ['', '## Configuration from release branches (rebased)', '']
    regels += ['- `%s` (%s): %s' % (rc['branch'], rc['hoofdissue'], '; '.join(rc['commits']))
               for rc in s['rc']] or ['- none']
    regels += ['', '## Main issues', '']
    regels += ['- [%s](%s%s) %s' % (i, YOUTRACK, i, summary) for i, summary in sorted(s['hoofdissues'].items())]
    regels += ['', 'After merging: `develop` → `staging` → `master`.']
    return '\n'.join(regels + ['', '🤖 Generated with [Claude Code](https://claude.com/claude-code)', ''])


def pushen(cfg, pad, s):
    controleren_voor_push(pad, s)
    ref = 'refs/heads/' + s['branch']
    git(pad, 'push', '-q', 'origin', '%s:%s' % (ref, ref))
    s['gepusht'] = datetime.datetime.now().isoformat(timespec='seconds')
    s['pr'] = subprocess.run(['gh', 'pr', 'create', '-R', '%s/%s' % (cfg['org'], cfg['infra']), '--base', 'develop',
                              '--head', s['branch'], '--title', 'Production release ' + s['datum'],
                              '--body', pr_body(s)],
                             check=True, capture_output=True, text=True).stdout.strip().split('\n')[-1]


def samenvatting(s):
    pad = os.path.join(RUNS, 'infra')
    if 'pr' in s:
        intro = 'Gepusht op %s: %s. Mergen, en daarna `develop` → `staging` → `master`, doe ik zelf.' % (
            s['gepusht'][:16].replace('T', ' '), s['pr'])
    elif any(rc['status'] == 'conflict' for rc in s['rc']):
        intro = ('**Conflict, wacht op mij.** Los het op in `%s`, rond af met `git rebase --continue` en draai '
                 '`productie_infra_pr.py` opnieuw.' % pad)
    elif 'sha' in s:
        intro = 'Klaar in `%s` (`%s`), niet gepusht (`--droog`).' % (pad, s['branch'])
    else:
        intro = 'Bezig in `%s`.' % pad
    regels = [START, '## Infra-PR', '', intro, '', '### Productietags', '', '| Repo | Tag in infra |', '| --- | --- |']
    for repo, t in sorted(s['tags'].items()):
        regels.append('| `%s` | %s |' % (repo, tag_cel(t) if 'versie' in t else '**fout:** ' + t['fout']))
    regels += ['', '### Release-branches', '']
    for rc in s['rc']:
        extra = (': conflict in ' + ', '.join('`%s`' % f for f in rc.get('conflict', []))
                 if rc['status'] == 'conflict' else ': ' + '; '.join(rc.get('commits', [])) if rc.get('commits') else '')
        regels.append('- `%s` (%s), %s%s' % (rc['branch'], rc['hoofdissue'], rc['status'], extra))
    regels += ['- `%s` (%s): **niet meegenomen**, het hoofdissue zit niet in de release' % (n['branch'], n['hoofdissue'])
               for n in s['niet_mee']]
    if not s['rc'] and not s['niet_mee']:
        regels.append('- geen')
    return '\n'.join(regels + ['', EIND])


def schrijf_sectie(pad, sectie):
    """Vervangt de eigen sectie, of zet hem direct na de releases (anders vóór de eerste ##)."""
    tekst = open(pad).read() if os.path.exists(pad) else ''
    if START in tekst and EIND in tekst:
        tekst = tekst[:tekst.index(START)] + sectie + tekst[tekst.index(EIND) + len(EIND):]
    elif pr.EIND in tekst:
        i = tekst.index(pr.EIND) + len(pr.EIND)
        tekst = tekst[:i] + '\n\n' + sectie + tekst[i:]
    else:
        m = re.search(r'^## ', tekst, re.M)
        tekst = (tekst[:m.start()] + sectie + '\n\n' + tekst[m.start():]) if m else tekst.rstrip('\n') + '\n\n' + sectie + '\n'
    open(pad, 'w').write(tekst)


def main():
    args = sys.argv[1:]
    uit = args[args.index('--uit') + 1] if '--uit' in args else None
    cfg = json.load(open(po.so.DATA))
    s = json.load(open(INFRA_STATE)) if os.path.exists(INFRA_STATE) and '--opnieuw' not in args else None
    if s and 'pr' in s:
        raise SystemExit('De PR staat er al: %s. Begin een nieuwe met --opnieuw.' % s['pr'])
    if s and any(rc['status'] == 'conflict' for rc in s['rc']):
        pad = os.path.join(RUNS, 'infra')
    else:
        pad, s = voorbereiden(cfg)
    try:
        if ip.rebasen(pad, s):
            if 'sha' not in s:
                tags_committen(cfg, pad, s)
            if '--droog' not in args:
                pushen(cfg, pad, s)
    except Afwijking as e:
        raise SystemExit(str(e))
    except subprocess.CalledProcessError as e:
        raise SystemExit('`%s` faalde: %s' % (' '.join(e.cmd), (e.stderr or '').strip()))
    finally:
        json.dump(s, open(INFRA_STATE, 'w'), indent=2)
        sectie = samenvatting(s)
        if uit:
            schrijf_sectie(uit, sectie)
            print('Samenvatting geschreven in %s' % uit, file=sys.stderr)
        else:
            print(sectie)


if __name__ == '__main__':
    main()
