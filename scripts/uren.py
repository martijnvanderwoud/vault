#!/usr/bin/python3
"""Toont de urenstand uit LogMyTime (alleen lezen): het weekgebaseerde jaar, het weektarget en deze week.

Gebruik: uren.py [--tot JJJJ-MM-DD] [--vanaf JJJJ-MM-DD] [--details] [--schrijf] [--zet-week]
Peildatum (--tot) is standaard vandaag. Het jaar volgt de ISO-weken van de peildatum (2026 begint als
overgang bij week 2, ma 5-1); --vanaf (standaard het begin van dat jaar) geldt alleen voor declarabel per
klant. Tijden worden niet afgerond: de som van DurationSeconds, zoals ik ze zelf al afgerond log.
Met --schrijf (alleen voor de standaardperiode) wordt de stand ook weggeschreven naar
gebieden/werk/uren/uren-overzicht.md; zijn er dit jaar geen beschikbare werkdagen meer, dan is dat het overzicht
van het volgende jaar. Met --zet-week (peildatum een zondag) wordt het weektarget van de week
erna vastgezet in data/weekplanning/weektargets.csv; een week die er al staat, verandert niet meer.
De sleutel komt uit LOGMYTIME_API_KEY in ~/vault/.env en wordt nooit getoond.
"""
import argparse
import csv
import os
import sys
from collections import defaultdict
from datetime import date, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from logmytime import get_all, lokale_datum, odata_datum  # noqa: E402
import vrije_dagen  # noqa: E402

UREN_PER_WEEK = 28
VRIJ_BUDGET = vrije_dagen.VRIJE_DAGEN_PER_JAAR * vrije_dagen.UREN_PER_DAG  # 196 u
WEEKTARGETS = os.path.expanduser('~/vault/data/weekplanning/weektargets.csv')
OVERZICHT = os.path.expanduser('~/vault/gebieden/werk/uren/uren-overzicht.md')


def jaar(iso_jaar):
    """Begin (maandag) en eind (zondag) van het weekgebaseerde jaar; 2026 begint als overgang bij week 2."""
    begin = date.fromisocalendar(iso_jaar, 2 if iso_jaar == 2026 else 1, 1)
    laatste_week = date(iso_jaar, 12, 28).isocalendar().week
    return begin, date.fromisocalendar(iso_jaar, laatste_week, 7)


def werkdagen(vanaf, tot):
    """Aantal werkdagen (ma t/m vr) van vanaf t/m tot."""
    return sum(1 for i in range((tot - vanaf).days + 1) if (vanaf + timedelta(days=i)).weekday() < 5)


def beschikbare_werkdagen(vanaf, tot):
    """Werkdagen van vanaf t/m tot min de vrije dagen met datum; een halve vrije dag telt voor de helft."""
    return werkdagen(vanaf, tot) - sum(vrije_dagen.vrije_dagen(vanaf, tot).values())


def haal_stand(vanaf, tot):
    klanten = {k['ID']: k['Name'] for k in get_all('Clients', {'$select': 'ID,Name'})}
    # Projecten zonder klant (zoals "Niet declarabel") tellen niet mee als declarabel.
    projecten = {p['ID']: klanten.get(p['ClientID']) for p in get_all('Projects', {'$select': 'ID,ClientID'})}
    # Ruim filteren op UTC; de lokale datum wordt hieronder exact bepaald.
    entries = get_all('TimeEntries', {
        '$filter': 'StartTime ge %s and StartTime lt %s' % (
            odata_datum(vanaf - timedelta(days=1)), odata_datum(tot + timedelta(days=2))),
        '$select': 'ProjectID,StartTime,DurationSeconds,TypeID,AbsenceID',
    })

    stand = {'per_dag_klant': defaultdict(float), 'per_dag': defaultdict(float),
             'niet_declarabel': 0.0, 'per_type': defaultdict(float)}
    for e in entries:
        dag = lokale_datum(e['StartTime'])
        if not vanaf <= dag <= tot:
            continue
        uren = e['DurationSeconds'] / 3600
        stand['per_type'][(e['TypeID'], e['AbsenceID'] is not None)] += uren
        if e['AbsenceID'] is not None:
            continue
        klant = projecten.get(e['ProjectID'])
        if klant is None:
            stand['niet_declarabel'] += uren
        else:
            stand['per_dag_klant'][(dag, klant)] += uren
            stand['per_dag'][dag] += uren
    return stand


def declarabel(per_dag, vanaf, tot):
    return sum(uren for dag, uren in per_dag.items() if vanaf <= dag <= tot)


def jaarstand(per_dag, peildatum, iso_jaar=None):
    """Stand van het weekgebaseerde jaar t/m de peildatum en het weektarget dat daaruit volgt.

    Weektarget = 5 × (jaardoel − declarabel) / beschikbare werkdagen: de uren voor een week zonder vrije dagen.
    Beschikbaar zijn de werkdagen na de peildatum min de vrije dagen, zodat een vrije week geen uren krijgt.
    Vrije dagen zonder datum (vanaf 2027) gaan er ook af (tot minimaal 0) en tellen mee als gereserveerd. Zonder beschikbare werkdagen is er geen weektarget (None). iso_jaar is standaard het jaar van de peildatum;
    --zet-week geeft het jaar van de maandag erna, zodat de zondag aan het eind van een jaar het nieuwe jaar
    vastzet."""
    iso_jaar = iso_jaar or peildatum.isocalendar().year
    begin, eind = jaar(iso_jaar)
    weken = ((eind - begin).days + 1) // 7
    zonder_datum = vrije_dagen.dagen_zonder_datum(iso_jaar)
    s = {'begin': begin, 'eind': eind, 'weken': weken, 'jaardoel': weken * UREN_PER_WEEK - VRIJ_BUDGET,
         'declarabel': declarabel(per_dag, begin, peildatum),
         'zonder_datum': zonder_datum,
         'gereserveerd': (vrije_dagen.nog_gereserveerd_uren(max(peildatum, begin - timedelta(days=1)), eind)
                          + zonder_datum * vrije_dagen.UREN_PER_DAG),
         'beschikbaar': max(0, beschikbare_werkdagen(max(peildatum + timedelta(days=1), begin), eind) - zonder_datum)}
    s['nog_te_gaan'] = s['jaardoel'] - s['declarabel']
    s['weektarget'] = 5 * s['nog_te_gaan'] / s['beschikbaar'] if s['beschikbaar'] else None
    return s


def lees_weektargets():
    """Vastgezette weektargets per maandag: {maandag: {'weektarget', 'vrije_dagen', 'declarabel_doel'}}.

    Een leeg weektarget (None) betekent: bij het vastzetten waren er geen beschikbare werkdagen meer in het jaar."""
    if not os.path.exists(WEEKTARGETS):
        return {}
    with open(WEEKTARGETS, newline='') as f:
        return {date.fromisoformat(r['maandag']): {
                    'weektarget': float(r['weektarget']) if r['weektarget'] else None,
                    'vrije_dagen': float(r['vrije_dagen']), 'declarabel_doel': float(r['declarabel_doel'])}
                for r in csv.DictReader(f)}


def zet_week(per_dag, zondag):
    """Zet het weektarget van de week na de zondag vast, met de stand t/m die zondag."""
    if zondag.weekday() != 6:
        raise SystemExit('--zet-week kan alleen met een zondag als peildatum (--tot), niet %s' % zondag)
    maandag = zondag + timedelta(days=1)
    targets = lees_weektargets()
    if maandag in targets:
        raise SystemExit('Het weektarget van de week van %s staat al vast: %s' % (
            maandag, target_tekst(targets[maandag]['weektarget'])))
    s = jaarstand(per_dag, zondag, maandag.isocalendar().year)
    week_eind = maandag + timedelta(days=6)
    vrij = sum(vrije_dagen.vrije_dagen(maandag, week_eind).values())
    if s['weektarget'] is None:
        # Geen beschikbare werkdag meer in het jaar, dus ook niet in deze week.
        target, doel = '', 0
    else:
        target = '%.2f' % s['weektarget']
        doel = s['nog_te_gaan'] * beschikbare_werkdagen(maandag, week_eind) / s['beschikbaar']
    rij = {'maandag': maandag.isoformat(), 'weektarget': target, 'vrije_dagen': '%g' % vrij,
           'declarabel_doel': '%.2f' % doel}
    nieuw = not os.path.exists(WEEKTARGETS)
    with open(WEEKTARGETS, 'a', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rij))
        if nieuw:
            w.writeheader()
        w.writerow(rij)
    return rij


def week_van(per_dag, peildatum, targets):
    """Deze week: het vastgezette weektarget, vrije dagen, declarabel doel, gewerkt t/m de peildatum."""
    maandag = peildatum - timedelta(days=peildatum.weekday())
    w = {'maandag': maandag, 'week': maandag.isocalendar().week, 'vast': targets.get(maandag),
         'vrije_dagen': vrije_dagen.vrije_dagen(maandag, maandag + timedelta(days=6)),
         'gewerkt': declarabel(per_dag, maandag, peildatum)}
    if w['vast']:
        w['nog_te_gaan'] = w['vast']['declarabel_doel'] - w['gewerkt']
    return w


def nl(getal):
    return ('%.2f' % getal).replace('.', ',')


def target_tekst(weektarget):
    return 'geen (geen beschikbare werkdagen meer)' if weektarget is None else nl(weektarget) + ' u'


def target_cel(weektarget):
    return '–' if weektarget is None else nl(weektarget)


def dag_nl(dag):
    return '%s %s' % (vrije_dagen.WEEKDAGEN[dag.weekday()], dag.strftime('%d-%m-%Y'))


def overzicht_jaar(peildatum):
    """Het jaar van het urenoverzicht: dat van de peildatum, of het volgende jaar als er vanaf de peildatum alleen nog
    vrije dagen met datum (of weekenden) in het jaar over zijn."""
    iso_jaar = peildatum.isocalendar().year
    eind = jaar(iso_jaar)[1]
    return iso_jaar if beschikbare_werkdagen(peildatum, eind) > 0 else iso_jaar + 1


def schrijf_overzicht(tot, stand, s, w, targets):
    """Schrijft het overzicht van het jaar van s. Is dat jaar nog niet begonnen, dan zonder deze week en de weken
    tot nu: die horen bij het vorige jaar."""
    jaar_naam = s['begin'].isocalendar().year
    begonnen = s['begin'] <= tot
    regels = [
        '---',
        'description: Urenoverzicht %s (weekgebaseerd jaar) met jaardoel, weektarget, deze week, volgende week'
        ' (als vastgezet), de weken tot nu en de vrije dagen' % jaar_naam,
        'tags: [werk, uren]',
        '---',
        '',
        '# Urenoverzicht %s' % jaar_naam,
        '',
        '> Gegenereerd door `scripts/uren.py --schrijf` (skill `/uren`) uit LogMyTime. Niet met de hand bewerken.',
        '> Peildatum **%s**. Achtergrond en logica: [[urenregistratie]].' % dag_nl(tot),
        '',
        '## Jaar',
        '',
        'Week %d (%s) t/m week %d (%s): %d weken.' % (
            s['begin'].isocalendar().week, dag_nl(s['begin']), s['eind'].isocalendar().week, dag_nl(s['eind']),
            s['weken']),
        '',
        '| Jaar | Uren |',
        '|---|---:|',
        '| Declarabel | %s |' % nl(s['declarabel']),
        '| Jaardoel (%d × %d − %d) | %s |' % (s['weken'], UREN_PER_WEEK, VRIJ_BUDGET, nl(s['jaardoel'])),
        '| Nog te gaan | %s |' % nl(s['nog_te_gaan']),
        '| Nog gereserveerd | %s |' % nl(s['gereserveerd']),
        '| Vrije dagen zonder datum | %s |' % ('%g' % s['zonder_datum']).replace('.', ','),
        '| Beschikbare werkdagen | %g |' % s['beschikbaar'],
        '| **Weektarget** | **%s** |' % target_cel(s['weektarget']),
        '',
        'Weektarget = 5 × nog te gaan / beschikbare werkdagen (werkdagen na de peildatum min vrije dagen,'
        ' ook die zonder datum); zonder'
        ' beschikbare werkdagen is er geen weektarget. Het weektarget van een week staat vast vanaf de zondag'
        ' ervoor (`--zet-week`).',
    ]
    if begonnen:
        regels += ['',
                   '## Deze week',
                   '',
                   '| Week %d (vanaf %s) | Uren |' % (w['week'], dag_nl(w['maandag'])),
                   '|---|---:|']
    if begonnen and w['vast']:
        regels += ['| Weektarget | %s |' % target_cel(w['vast']['weektarget']),
                   '| Vrije dagen | %g |' % w['vast']['vrije_dagen'],
                   '| Declarabel doel | %s |' % nl(w['vast']['declarabel_doel']),
                   '| Gewerkt t/m %s | %s |' % (dag_nl(tot), nl(w['gewerkt'])),
                   '| **Nog te gaan** | **%s** |' % nl(w['nog_te_gaan'])]
    elif begonnen:
        regels += ['| Weektarget | niet vastgezet |',
                   '| Gewerkt t/m %s | %s |' % (dag_nl(tot), nl(w['gewerkt']))]
    # Volgende week alleen als het weektarget al vastligt (op zondag, na --zet-week).
    volgende = w['maandag'] + timedelta(days=7)
    vast_volgende = targets.get(volgende)
    if vast_volgende:
        regels += ['',
                   '## Volgende week',
                   '',
                   '| Week %d (vanaf %s) | Uren |' % (volgende.isocalendar().week, dag_nl(volgende)),
                   '|---|---:|',
                   '| Weektarget | %s |' % target_cel(vast_volgende['weektarget']),
                   '| Vrije dagen | %g |' % vast_volgende['vrije_dagen'],
                   '| **Declarabel doel** | **%s** |' % nl(vast_volgende['declarabel_doel'])]
    if begonnen:
        regels += ['',
                   '## Weken tot nu',
                   '',
                   '| Week | Maandag | Weektarget | Vrije dagen | Declarabel doel | Gewerkt |',
                   '|---:|---|---:|---:|---:|---:|']
        maandag = s['begin']
        while maandag <= tot:
            vast = targets.get(maandag)
            gewerkt = declarabel(stand['per_dag'], maandag, min(maandag + timedelta(days=6), tot))
            regels.append('| %d | %s | %s | %s | %s | %s |' % (
                maandag.isocalendar().week, maandag.strftime('%d-%m-%Y'),
                target_cel(vast['weektarget']) if vast else '', '%g' % vast['vrije_dagen'] if vast else '',
                nl(vast['declarabel_doel']) if vast else '', nl(gewerkt)))
            maandag += timedelta(days=7)
        if vast_volgende and volgende <= s['eind']:
            regels.append('| %d | %s | %s | %g | %s |  |' % (
                volgende.isocalendar().week, volgende.strftime('%d-%m-%Y'), target_cel(vast_volgende['weektarget']),
                vast_volgende['vrije_dagen'], nl(vast_volgende['declarabel_doel'])))
        regels += ['',
                   'Weken zonder weektarget liggen voor het weektarget (sinds week 47 van 2026); de volgende week staat'
                   ' erbij zodra het weektarget vastligt, nog zonder gewerkte uren. Bron:'
                   ' `data/weekplanning/weektargets.csv`.']
    regels += ['',
               '## Vrije dagen',
               '',
               '| Datum | Omschrijving | Dag |',
               '|---|---|---:|']
    regels += ['| %s | %s | %s |' % (dag_nl(d), o, '1' if deel == 1 else '½')
               for d, deel, o in vrije_dagen.lees() if d > tot and d >= s['begin']]
    # Ook voor een volgend jaar waarvan al vrije dagen in de lijst staan.
    for iso_jaar in sorted({jaar_naam} | {d.isocalendar().year for d, _, _ in vrije_dagen.lees() if d > tot}):
        zonder_datum = vrije_dagen.dagen_zonder_datum(iso_jaar)
        if zonder_datum:
            regels.append('| nog geen datum | Gereserveerd in %d | %s |' % (
                iso_jaar, ('%g' % zonder_datum).replace('.', ',')))
    regels += ['',
               'Bron: `data/vrije-dagen.csv`. Een vrije dag telt %s u, een halve dag de helft. Voorbije vrije dagen'
               ' zitten al in het declarabele totaal.' % nl(vrije_dagen.UREN_PER_DAG).rstrip('0')]
    with open(OVERZICHT, 'w') as f:
        f.write('\n'.join(regels) + '\n')


def main():
    vandaag = date.today()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--vanaf', type=date.fromisoformat, help='begin voor declarabel per klant')
    ap.add_argument('--tot', type=date.fromisoformat, default=vandaag, help='peildatum')
    ap.add_argument('--details', action='store_true', help='toon ook uren per TypeID en afwezigheid')
    ap.add_argument('--schrijf', action='store_true', help='schrijf de stand naar gebieden/werk/uren/uren-overzicht.md')
    ap.add_argument('--zet-week', action='store_true',
                    help='zet het weektarget van de week na de peildatum (een zondag) vast')
    args = ap.parse_args()
    if args.schrijf and (args.vanaf or args.tot != vandaag):
        raise SystemExit('--schrijf kan alleen voor de standaardperiode (begin van het jaar t/m vandaag)')

    begin = jaar(args.tot.isocalendar().year)[0]
    vanaf = args.vanaf or begin
    maandag = args.tot - timedelta(days=args.tot.weekday())
    stand = haal_stand(min(vanaf, begin, maandag), args.tot)
    per_dag = stand['per_dag']

    if args.zet_week:
        rij = zet_week(per_dag, args.tot)
        print('Weektarget vastgezet voor de week van %s: %s, %s vrije dag(en), declarabel doel %s u' % (
            rij['maandag'], target_tekst(float(rij['weektarget']) if rij['weektarget'] else None), rij['vrije_dagen'],
            rij['declarabel_doel'].replace('.', ',')))

    s = jaarstand(per_dag, args.tot)
    targets = lees_weektargets()
    w = week_van(per_dag, args.tot, targets)

    per_klant = defaultdict(float)
    for (dag, klant), uren in stand['per_dag_klant'].items():
        if vanaf <= dag <= args.tot:
            per_klant[klant] += uren
    print('Declarabel per klant van %s t/m %s' % (vanaf, args.tot))
    for naam, uren in sorted(per_klant.items(), key=lambda kv: -kv[1]):
        print('  %-20s %9.2f u' % (naam, uren))
    print('Jaar %d: %s t/m %s, %d weken' % (s['begin'].isocalendar().year, s['begin'], s['eind'], s['weken']))
    print('  Declarabel           %9.2f u' % s['declarabel'])
    print('  Jaardoel             %9.2f u' % s['jaardoel'])
    print('  Nog te gaan          %9.2f u' % s['nog_te_gaan'])
    print('  Nog gereserveerd     %9.2f u' % s['gereserveerd'])
    print('  Vrije dagen zonder datum %5g' % s['zonder_datum'])
    print('  Beschikbare werkdagen %8g' % s['beschikbaar'])
    if s['weektarget'] is not None:
        print('  Weektarget           %9.2f u (als het nu werd vastgezet)' % s['weektarget'])
    elif s['nog_te_gaan'] > 0:
        print('  LET OP: geen beschikbare werkdagen meer dit jaar; wat nog te gaan is, past alleen op een vrije dag'
              ' of in het weekend')
    else:
        print('  Weektarget: geen (geen beschikbare werkdagen meer)')
    print('Deze week (week %d, vanaf %s)' % (w['week'], w['maandag']))
    if w['vast']:
        print('  Weektarget           %s (vastgezet)' % (
            '%9.2f u' % w['vast']['weektarget'] if w['vast']['weektarget'] is not None else target_tekst(None)))
        print('  Vrije dagen          %9g' % w['vast']['vrije_dagen'])
        print('  Declarabel doel      %9.2f u' % w['vast']['declarabel_doel'])
        print('  Gewerkt t/m %s %9.2f u' % (args.tot.strftime('%d-%m'), w['gewerkt']))
        print('  Nog te gaan          %9.2f u' % w['nog_te_gaan'])
    else:
        print('  Weektarget niet vastgezet; gewerkt t/m %s %.2f u' % (args.tot.strftime('%d-%m'), w['gewerkt']))
    print('Niet declarabel      %9.2f u' % stand['niet_declarabel'])
    if args.details:
        print('Per TypeID (afwezigheid ja/nee):')
        for (type_id, afwezig), uren in sorted(stand['per_type'].items()):
            print('  TypeID %s, afwezigheid=%s: %.2f u' % (type_id, afwezig, uren))
    if args.schrijf:
        iso_jaar = overzicht_jaar(args.tot)
        schrijf_overzicht(args.tot, stand, jaarstand(per_dag, args.tot, iso_jaar), w, targets)
        print('Overzicht %d geschreven naar %s' % (iso_jaar, OVERZICHT))


if __name__ == '__main__':
    main()
