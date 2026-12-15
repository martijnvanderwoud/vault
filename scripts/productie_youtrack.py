#!/usr/bin/python3
"""Stap 5 van de productie-uitrol: YouTrack opruimen na de uitrol.

Per hoofdissue met de tag `release candidate`:
- heeft het een subtaak die nog niet af is, dan blijft alles staan (hoofdissue, tag en subtaken);
- anders: de subtaken van het bord, het hoofdissue naar Released (Feature, Bug) of Done (de rest),
  de tag eraf en het hoofdissue van het bord.

Zonder --uitvoeren is het een droge run: alleen de lijst, niets wordt gewijzigd.
Gebruik: productie_youtrack.py [--uitvoeren] [--uit BESTAND]
De sectie `youtrack` komt in de uitrolnotitie (standaard die van vandaag). Met --uitvoeren worden ook
de waarschuwing bovenaan en de kolom "Nog niet af" bijgewerkt voor hoofdissues waarvan de subtaken
sinds het overzicht zijn afgerond. Eerdere opruimingen blijven in de sectie staan, de nieuwe komt eronder.
"""
import datetime
import importlib.util
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request


def laad(naam):
    spec = importlib.util.spec_from_file_location(
        naam, os.path.join(os.path.dirname(os.path.abspath(__file__)), naam + '.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


po = laad('productie_overzicht')
so = po.so

BORD = 'Pompkracht Kanban Board'
SPRINT = 'Kanban workflow'
START, EIND = '<!-- youtrack:start -->', '<!-- youtrack:eind -->'
AF_TEKST = 'stond open bij het overzicht en is af bij de opruiming'
BLIJVEN = 'Blijven staan, met de tag, omdat een subtaak nog niet af is:'
UITROLLEN = os.path.expanduser('~/vault/gebieden/werk/pompkracht/releases/productie-releases/uitrollen')
YOUTRACK = 'https://crimsoncricket.myjetbrains.com/youtrack/issue/'


def zoek(query, fields='idReadable'):
    return so.youtrack('issues', fields, '&query=%s&$top=2000' % urllib.parse.quote(query))


def command(issue, query):
    so.youtrack_post('commands', {'query': query, 'issues': [{'idReadable': issue}]})


def tag_weg(issue, tag_id):
    url = '%s/issues/%s/tags/%s' % (so.BASE, issue, tag_id)
    headers = {'Authorization': 'Bearer ' + so.TOKEN, 'Accept': 'application/json'}
    urllib.request.urlopen(urllib.request.Request(url, headers=headers, method='DELETE')).read()


def plan():
    fields = ('idReadable,summary,resolved,customFields(name,value(name)),'
              'subtasks(issues(idReadable,summary,resolved,customFields(name,value(name))))')
    op_bord = {i['idReadable'] for i in zoek('has: {Board %s}' % BORD)}
    uit = []
    for i in zoek('tag: {%s}' % po.TAG, fields):
        subtaken = [{'id': s['idReadable'], 'summary': s['summary'], 'state': po.veld(s, 'State') or '',
                     'af': bool(s.get('resolved')), 'op_bord': s['idReadable'] in op_bord}
                    for s in (i.get('subtasks') or {}).get('issues') or []]
        type_ = po.veld(i, 'Type') or ''
        uit.append({'id': i['idReadable'], 'summary': i['summary'], 'type': type_,
                    'state': po.veld(i, 'State') or '', 'doel': 'Released' if type_ in po.RELEASED else 'Done',
                    'op_bord': i['idReadable'] in op_bord, 'subtaken': subtaken,
                    'open': [s for s in subtaken if not s['af']]})
    return sorted(uit, key=lambda h: (h['id'].split('-')[0], int(h['id'].split('-')[1])))


def uitvoeren(h, tag_id):
    """Voert de stappen voor één hoofdissue uit; geeft de gelukte stappen en de fouten terug."""
    gedaan, fouten = [], []

    def stap(omschrijving, functie, *args):
        try:
            functie(*args)
            gedaan.append(omschrijving)
        except urllib.error.HTTPError as e:
            fouten.append('%s: HTTP %s %s' % (omschrijving, e.code, e.read().decode(errors='replace')[:200]))

    for s in h['subtaken']:
        if s['op_bord']:
            stap('%s van het bord' % s['id'], command, s['id'], 'remove Board %s %s' % (BORD, SPRINT))
    if h['state'] != h['doel']:
        stap('%s naar %s' % (h['id'], h['doel']), command, h['id'], 'State %s' % h['doel'])
    stap('%s: tag eraf' % h['id'], tag_weg, h['id'], tag_id)
    if h['op_bord'] and not fouten:
        stap('%s van het bord' % h['id'], command, h['id'], 'remove Board %s %s' % (BORD, SPRINT))
    return gedaan, fouten


def controle(hoofdissues):
    """Leest na het uitvoeren terug wat er nog staat."""
    op_bord = {i['idReadable'] for i in zoek('has: {Board %s}' % BORD)}
    getagd = {i['idReadable'] for i in zoek('tag: {%s}' % po.TAG)}
    states = {i['idReadable']: po.veld(i, 'State') for i in
              zoek('issue id: ' + ', '.join(h['id'] for h in hoofdissues), 'idReadable,customFields(name,value(name))')}
    problemen = []
    for h in hoofdissues:
        if h['open']:
            continue
        ids = [h['id']] + [s['id'] for s in h['subtaken']]
        problemen += ['%s staat nog op het bord' % i for i in ids if i in op_bord]
        if h['id'] in getagd:
            problemen.append('%s heeft de tag nog' % h['id'])
        if states.get(h['id']) != h['doel']:
            problemen.append('%s staat op %s, niet op %s' % (h['id'], states.get(h['id']), h['doel']))
    return problemen


def sectie(hoofdissues, resultaten, problemen, droog):
    link = lambda i: '[%s](%s%s)' % (i, YOUTRACK, i)
    opruimen = [h for h in hoofdissues if not h['open']]
    blijven = [h for h in hoofdissues if h['open']]
    regels = [START, '## YouTrack', '',
              ('Droge run van %s: er is nog niets gewijzigd.' if droog else 'Opgeruimd op %s.') % datetime.date.today().isoformat(),
              '']
    if problemen:
        regels += ['> [!warning] Controle achteraf'] + ['> - %s' % p for p in problemen] + ['']
    regels += ['| Hoofdissue | Type | State nu → doel | Subtaken van het bord | %s |' % ('Gedaan' if not droog else 'Hoofdissue van het bord'),
               '| --- | --- | --- | --- | --- |']
    for h in opruimen:
        subs = ', '.join(s['id'] for s in h['subtaken'] if s['op_bord']) or '-'
        if droog:
            laatste = 'ja' if h['op_bord'] else 'staat er al niet op'
        else:
            gedaan, fouten = resultaten[h['id']]
            laatste = '%d stappen' % len(gedaan) + ('; **fout**: ' + '; '.join(fouten) if fouten else '')
        regels.append('| %s %s | %s | %s → %s | %s | %s |' % (
            link(h['id']), h['summary'].replace('|', '\\|'), h['type'], h['state'], h['doel'], subs, laatste))
    if blijven:
        regels += ['', BLIJVEN, '']
        for h in blijven:
            regels.append('- %s %s: %s' % (link(h['id']), h['summary'], ', '.join(
                '%s (%s)' % (link(s['id']), s['state']) for s in h['open'])))
    regels.append(EIND)
    return '\n'.join(regels)


def eerdere_opruimingen(oud):
    """Haalt de eerdere opruimingen uit de bestaande sectie.

    Een droge run vervalt, net als een opruiming zonder hoofdissues. De lijst met wat bleef staan ook:
    de nieuwe run geeft daarvan de actuele stand.
    """
    blokken = re.split(r'^(?=Opgeruimd op |Droge run van )', oud.replace(EIND, ''), flags=re.M)[1:]
    return [b.split(BLIJVEN)[0].rstrip('\n') for b in blokken if b.startswith('Opgeruimd op ') and '\n| [' in b]


def schrijf_sectie(pad, tekst):
    """Werkt de eigen sectie bij met behoud van eerdere opruimingen, of zet hem vóór de eerste ##."""
    inhoud = open(pad).read() if os.path.exists(pad) else ''
    if START in inhoud and EIND in inhoud:
        eerder = eerdere_opruimingen(inhoud[inhoud.index(START):inhoud.index(EIND)])
        kop = START + '\n## YouTrack\n\n'
        tekst = kop + '\n\n'.join(eerder + [tekst[len(kop):]])
        inhoud = inhoud[:inhoud.index(START)] + tekst + inhoud[inhoud.index(EIND) + len(EIND):]
    else:
        m = re.search(r'^## ', inhoud, re.M)
        inhoud = (inhoud[:m.start()] + tekst + '\n\n' + inhoud[m.start():]) if m else inhoud.rstrip('\n') + '\n\n' + tekst + '\n'
    open(pad, 'w').write(inhoud)


def werk_overzicht_bij(inhoud, ids, datum):
    """Werkt de waarschuwing en de tabel Hoofdissues van het overzicht bij voor hoofdissues zonder open subtaak.

    Geeft de nieuwe inhoud en de meldingen terug over wat niet in de notitie te vinden was.
    """
    regels = inhoud.split('\n')
    if '## Hoofdissues' not in regels:
        return inhoud, ['sectie "## Hoofdissues" niet gevonden, overzicht niet bijgewerkt']
    tabel = regels.index('## Hoofdissues')
    meldingen = []
    for id_ in ids:
        rijen = [n for n in range(tabel, len(regels)) if regels[n].startswith('| %s ' % id_)]
        if len(rijen) != 1:
            meldingen.append('%s staat %d keer in de tabel Hoofdissues, verwacht 1' % (id_, len(rijen)))
            continue
        m = re.fullmatch(r'(.* \| )(.+) \|', regels[rijen[0]])
        if not m:
            meldingen.append('%s: rij in de tabel Hoofdissues niet herkend' % id_)
            continue
        if m.group(2).startswith('-'):  # niets open bij het overzicht, of al bijgewerkt
            continue
        subtaken = ', '.join(s.split(' ')[0] for s in m.group(2).split('<br>'))
        waarschuwing = [n for n in range(tabel) if regels[n].startswith('> - **%s** heeft ' % id_)
                        and po.OPEN_TEKST in regels[n]]
        if len(waarschuwing) != 1:
            meldingen.append('%s: %d waarschuwingen over open subtaken, verwacht 1' % (id_, len(waarschuwing)))
            continue
        regels[rijen[0]] = '%s- (%s afgerond na het overzicht) |' % (m.group(1), subtaken)
        regels[waarschuwing[0]] = '> - **%s**: %s %s (%s)' % (id_, subtaken, AF_TEKST, datum)
    if '> [!warning] Let op' in regels:
        kop = eind = regels.index('> [!warning] Let op')
        while regels[eind + 1].startswith('> - '):
            eind += 1
        if eind > kop and all(AF_TEKST in r for r in regels[kop + 1:eind + 1]):
            regels[kop] = '> [!success] Afgerond'
    return '\n'.join(regels), meldingen


def main():
    args = sys.argv[1:]
    droog = '--uitvoeren' not in args
    uit = args[args.index('--uit') + 1] if '--uit' in args else os.path.join(
        UITROLLEN, datetime.date.today().isoformat() + '.md')
    hoofdissues = plan()
    if not hoofdissues:
        raise SystemExit('Geen hoofdissues met de tag "%s"' % po.TAG)
    resultaten, problemen = {}, []
    if not droog:
        tag_ids = [t['id'] for t in so.youtrack('tags', 'id,name', '&query=%s&$top=50' % urllib.parse.quote(po.TAG))
                   if t['name'] == po.TAG]
        if len(tag_ids) != 1:
            raise SystemExit('Tag "%s" niet precies één keer gevonden (%d)' % (po.TAG, len(tag_ids)))
        for h in hoofdissues:
            if not h['open']:
                resultaten[h['id']] = uitvoeren(h, tag_ids[0])
                print('%s: %s' % (h['id'], '; '.join(resultaten[h['id']][1]) or 'klaar'), file=sys.stderr)
        problemen = controle(hoofdissues)
    schrijf_sectie(uit, sectie(hoofdissues, resultaten, problemen, droog))
    opruimen = [h for h in hoofdissues if not h['open']]
    meldingen = []
    if not droog:
        inhoud, meldingen = werk_overzicht_bij(
            open(uit).read(), [h['id'] for h in opruimen], datetime.date.today().isoformat())
        open(uit, 'w').write(inhoud)
    print('%s: %d hoofdissues opruimen (%d Released, %d Done), %d subtaken van het bord, %d blijven staan%s' % (
        'droog' if droog else 'uitgevoerd', len(opruimen), sum(h['doel'] == 'Released' for h in opruimen),
        sum(h['doel'] == 'Done' for h in opruimen), sum(s['op_bord'] for h in opruimen for s in h['subtaken']),
        len(hoofdissues) - len(opruimen), '' if droog else ', %d problemen bij de controle' % len(problemen)))
    for p in problemen:
        print('  ' + p)
    for m in meldingen:
        print('  overzicht in de notitie: ' + m)


if __name__ == '__main__':
    main()
