#!/usr/bin/python3
"""Overzicht van wat er naar productie gaat: de release branches, de configuratie in infra en de hoofdissues.

Stap 1 van de productie-uitrol. Schrijft niets naar GitHub of YouTrack. Per image-repo uit
data/staging-repos.json: de open release branch, de hoogste RC-tag op de tip, de tag op staging
(branch `staging` van infra) en die op productie (branch `master` van infra, in de bestanden onder
`productie`). Verder de `feature/<ISSUE>-release`-branches in infra en de hoofdissues met de tag
`release candidate`, met hun subtaken die nog niet af zijn en de state die ze na de uitrol krijgen.

Gebruik: productie_overzicht.py [--uit BESTAND] [--rc NOTITIE]. Zonder --uit gaat de markdown naar
stdout. --rc is de uitrolnotitie van de release candidates (standaard de nieuwste in
staging-releases/), voor de link bovenaan. Het token komt uit YOUTRACK_TOKEN in ~/vault/.env en
wordt nooit getoond.
"""
import base64
import datetime
import importlib.util
import json
import os
import re
import subprocess
import sys
import urllib.parse


# Staat in de waarschuwing bovenaan de notitie; productie_youtrack.py zoekt er na de opruiming op.
OPEN_TEKST = 'subtaak/subtaken die nog niet af zijn'


def laad(naam):
    spec = importlib.util.spec_from_file_location(
        naam, os.path.join(os.path.dirname(os.path.abspath(__file__)), naam + '.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


so = laad('staging_overzicht')
ip = laad('staging_infra_pr')
gh, youtrack, Afwijking = so.gh, so.youtrack, ip.Afwijking

TAG = 'release candidate'
RELEASE_RE = re.compile(r'^feature/([A-Z][A-Z0-9]+-\d+)-release$')
RC_NOTITIES = os.path.expanduser('~/vault/gebieden/werk/pompkracht/releases/release-candidates-staging/staging-releases')
# Na de uitrol: Feature en Bug worden Released, de rest (Maintenance, Support, Task) Done.
RELEASED = {'Feature', 'Bug'}
# Flyway-migratie: SQL zoals db/migration/V12.10.0.0__remove_hook.sql, of Java zoals
# db/migration/V5_0_0_7__migrate_events.java.
MIGRATIE_RE = re.compile(r'(?:^|/)db/migration/V(\d+)([._])(\d+)[._](\d+)[._](\d+)(__[^/]+)$')


def bestand(org, repo, pad, ref):
    """Inhoud van een bestand op een branch, of None als het er niet is."""
    try:
        data = gh('repos/%s/%s/contents/%s?ref=%s' % (org, repo, pad, ref), pogingen=2)
    except subprocess.CalledProcessError:
        return None
    return base64.b64decode(data['content']).decode()


def tags_in(tekst, regels):
    """De waarden van de regels in een bestand; een regel die niet precies één keer matcht, geeft None."""
    uit = []
    for regel in regels:
        gevonden = re.findall(regel, tekst or '', re.M)
        uit.append(gevonden[0] if len(gevonden) == 1 else None)
    return uit


def volgende(versie):
    x, y, _ = versie.split('.')
    return '%s.%d.0' % (x, int(y) + 1)


def te_hernoemen(org, repo, branch, versie, afwijkingen):
    """Flyway-migraties die alleen in develop staan, met een versie tot en met die van de release.

    Die zijn doorgenummerd met de versie die nu naar productie gaat, maar zitten niet in de release:
    ze moeten de versie van de volgende release krijgen. Geeft [(pad, nieuwe naam)].
    """
    cmp = gh('repos/%s/%s/compare/%s...develop' % (org, repo, branch))
    if len(cmp.get('files', [])) >= 300:
        afwijkingen.append('meer dan 300 bestanden tussen `%s` en `develop`: controleer de Flyway-migraties '
                           'met de hand' % branch)
    grens = tuple(int(d) for d in versie.split('.'))
    uit = []
    for f in cmp.get('files', []):
        m = MIGRATIE_RE.search(f['filename'])
        if not m or f['status'] not in ('added', 'renamed', 'copied'):
            continue
        x, sep, y, z, n, rest = m.groups()
        if (int(x), int(y), int(z)) <= grens:
            nieuw = 'V' + sep.join(volgende(versie).split('.') + [n]) + rest
            uit.append((f['filename'], nieuw))
    for pad, nieuw in uit:
        extra = ' (Java: ook de klassenaam in het bestand)' if pad.endswith('.java') else ''
        afwijkingen.append('Flyway-migratie alleen in `develop`, met een versie van deze release of ouder: `%s` '
                           '→ hernoemen naar `%s`%s' % (pad, nieuw, extra))
    return uit


def release(cfg, r):
    """Gegevens van de release van één image-repo. Afwijkingen gaan in de lijst 'afwijkingen'."""
    org, infra = cfg['org'], cfg['infra']
    uit = {'repo': r['repo'], 'afwijkingen': []}
    try:
        rc = ip.rc_tag(org, r['repo'])
    except Afwijking as e:
        uit['afwijkingen'].append(str(e))
        rc = None
    if rc is None and not uit['afwijkingen']:
        uit['geen_release'] = True
        return uit
    if rc:
        uit.update(rc)
        uit['versie'] = rc['rc'].split('-rc.')[0]
        cmp = gh('repos/%s/%s/compare/master...%s' % (org, r['repo'], rc['branch']))
        uit['commits'] = cmp['ahead_by']
        if cmp['behind_by']:
            # Merge commits van eerdere releases staan nooit in de release branch, maar veranderen niets.
            # Alleen een inhoudelijk verschil (zoals een hotfix die niet terug is gemerged) is een afwijking.
            terug = gh('repos/%s/%s/compare/%s...master' % (org, r['repo'], rc['branch']))
            if terug['files']:
                uit['afwijkingen'].append('`master` bevat wijzigingen die niet in `%s` staan (een hotfix?): %s'
                                          % (rc['branch'], ', '.join('`%s`' % f['filename'] for f in terug['files'][:5])))
        uit['migraties'] = te_hernoemen(org, r['repo'], rc['branch'], uit['versie'], uit['afwijkingen'])
        prs = gh('repos/%s/%s/pulls?state=open&head=%s:%s' % (org, r['repo'], org, rc['branch']))
        uit['open_prs'] = ['#%d naar `%s`' % (p['number'], p['base']['ref']) for p in prs]

    staging = tags_in(bestand(org, infra, r['infra'], 'staging'), [cfg['infra_tag']])[0]
    uit['staging'] = staging
    if rc and staging != rc['rc']:
        uit['afwijkingen'].append('op staging staat `%s`, niet de RC op de tip (`%s`)' % (staging, rc['rc']))

    productie = []
    for pad, soorten in r['productie'].items():
        waarden = tags_in(bestand(org, infra, pad, 'master'), [cfg['productie_regels'][s] for s in soorten])
        for soort, waarde in zip(soorten, waarden):
            if waarde is None:
                uit['afwijkingen'].append('geen eenduidige `%s` in `%s` op `master` van infra' % (soort, pad))
            productie.append(waarde)
    verschillend = sorted({p for p in productie if p})
    uit['productie'] = ', '.join(verschillend) or '?'
    if len(verschillend) > 1:
        uit['afwijkingen'].append('de productiebestanden spreken elkaar tegen: %s' % uit['productie'])
    return uit


def veld(issue, naam):
    for c in issue.get('customFields', []):
        if c['name'] == naam:
            v = c.get('value')
            return v.get('name') if isinstance(v, dict) else v
    return None


def hoofdissues():
    fields = ('idReadable,summary,resolved,customFields(name,value(name)),'
              'subtasks(issues(idReadable,summary,resolved,customFields(name,value(name))))')
    query = urllib.parse.quote('tag: {%s}' % TAG)
    uit = []
    for i in youtrack('issues', fields, '&query=%s&$top=500' % query):
        subtaken = (i.get('subtasks') or {}).get('issues') or []
        type_ = veld(i, 'Type') or ''
        uit.append({
            'id': i['idReadable'], 'summary': i['summary'], 'type': type_, 'state': veld(i, 'State') or '',
            'doel': 'Released' if type_ in RELEASED else 'Done',
            'subtaken': len(subtaken),
            'open': [(s['idReadable'], s['summary'], veld(s, 'State') or '') for s in subtaken if not s.get('resolved')],
        })
    return sorted(uit, key=lambda h: (h['id'].split('-')[0], int(h['id'].split('-')[1])))


def release_branches(org, infra):
    out = subprocess.run(['gh', 'api', '--paginate', 'repos/%s/%s/branches?per_page=100' % (org, infra),
                          '--jq', '.[].name'], check=True, capture_output=True, text=True).stdout
    return {m.group(1): naam for naam in out.split() for m in [RELEASE_RE.match(naam)] if m}


def rc_notitie(args):
    if '--rc' in args:
        return args[args.index('--rc') + 1]
    namen = sorted(n[:-3] for n in os.listdir(RC_NOTITIES) if re.fullmatch(r'\d{4}-\d{2}-\d{2}\.md', n))
    return namen[-1] if namen else None


def markdown(releases, issues, branches, statussen, rc):
    vandaag = datetime.date.today().isoformat()
    regels = ['---', 'description: Productie-uitrol van %s, gegenereerd door scripts/productie_overzicht.py' % vandaag,
              'tags: [pompkracht, productie]', 'cssclasses: [wide-page]', '---', '', '# Productie-uitrol', '']
    if rc:
        regels += ['Release candidates: [[release-candidates-staging/staging-releases/%s|%s]].' % (rc, rc), '']

    afwijkingen = [(r['repo'], a) for r in releases for a in r['afwijkingen']]
    open_issues = [h for h in issues if h['open']]
    if afwijkingen or open_issues:
        regels += ['> [!warning] Let op']
        for repo, a in afwijkingen:
            regels.append('> - **%s**: %s' % (repo, a))
        for h in open_issues:
            regels.append('> - **%s** heeft %d %s: daar blijft het hoofdissue op het bord staan' % (
                h['id'], len(h['open']), OPEN_TEKST))
        regels.append('')

    regels += ['## Releases', '', 'Overzicht van %s.' % vandaag, '',
               '| Repo | Release branch | Commits | RC op de tip | Op staging | Productie nu → straks | Flyway hernoemen | Open PR\'s |',
               '| --- | --- | --- | --- | --- | --- | --- | --- |']
    for r in releases:
        if r.get('geen_release'):
            continue
        regels.append('| `%s` | %s | %s | %s | %s | %s → %s | %s | %s |' % (
            r['repo'], '`%s`' % r['branch'] if r.get('branch') else '-', r.get('commits', '-'),
            '`%s`' % r['rc'] if r.get('rc') else '-', '`%s`' % r['staging'] if r.get('staging') else '-',
            '`%s`' % r['productie'], '`%s`' % r['versie'] if r.get('versie') else '?',
            '<br>'.join('`%s`' % n for _, n in r['migraties']) if r.get('migraties') else '-',
            ', '.join(r.get('open_prs') or []) or '-'))
    zonder = [r['repo'] for r in releases if r.get('geen_release')]
    if zonder:
        regels += ['', 'Geen release branch, gaat niet mee: %s.' % ', '.join('`%s`' % z for z in zonder)]

    ids = {h['id'] for h in issues}
    regels += ['', '## Configuratie klaar in infra', '']
    mee = sorted(i for i in branches if i in ids)
    if mee:
        regels += ['| Hoofdissue | Branch | Voor/achter develop | Commits in branch | Bestanden |',
                   '| --- | --- | --- | --- | --- |']
        for i in mee:
            s = statussen[i]
            regels.append('| %s | `%s` | %d / %d | %s | %s |' % (
                i, branches[i], s['vooruit'], s['achter'], '<br>'.join(s['commits']) or '-',
                '<br>'.join('`%s`' % b for b in s['bestanden']) or '-'))
    else:
        regels.append('Geen `feature/<ISSUE>-release`-branches voor de hoofdissues in deze release.')
    niet = sorted(i for i in branches if i not in ids)
    if niet:
        regels += ['', 'Gaan niet mee (hoofdissue zonder tag `%s`): %s.' % (TAG, ', '.join('`%s`' % branches[i] for i in niet))]

    regels += ['', '## Hoofdissues', '', '%d hoofdissues met de tag `%s`.' % (len(issues), TAG), '',
               '| Hoofdissue | Type | State → na de uitrol | Subtaken | Nog niet af |', '| --- | --- | --- | --- | --- |']
    for h in issues:
        regels.append('| %s %s | %s | %s → %s | %d | %s |' % (
            h['id'], h['summary'].replace('|', '\\|'), h['type'], h['state'], h['doel'], h['subtaken'],
            '<br>'.join('%s %s (%s)' % (i, s.replace('|', '\\|'), st) for i, s, st in h['open']) or '-'))
    return '\n'.join(regels) + '\n'


def main():
    args = sys.argv[1:]
    uit = args[args.index('--uit') + 1] if '--uit' in args else None
    cfg = json.load(open(so.DATA))
    releases = [release(cfg, r) for r in cfg['repos'] if r['rol'] == 'image']
    issues = hoofdissues()
    branches = release_branches(cfg['org'], cfg['infra'])
    ids = {h['id'] for h in issues}
    statussen = {i: so.infra_status(cfg['org'], cfg['infra'], b) for i, b in branches.items() if i in ids}
    tekst = markdown(releases, issues, branches, statussen, rc_notitie(args))
    if uit:
        os.makedirs(os.path.dirname(os.path.abspath(uit)), exist_ok=True)
        open(uit, 'w').write(tekst)
        print('Geschreven naar', uit)
    else:
        print(tekst)


if __name__ == '__main__':
    main()
