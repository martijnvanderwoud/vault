#!/usr/bin/python3
"""Helpers voor de maandelijkse urenfactuur per klant (skill urenfactuur).

Gebruik:
  urenfactuur.py controle <klant> <JJJJ-MM>
      Uren per project van de klant uit LogMyTime (volgorde van het project-ID, zoals op het
      urenoverzicht), en een vergelijking per dag en issue met mijn work items in YouTrack.
      Exitcode 2 bij verschillen.
  urenfactuur.py archiveer <klant> <JJJJ-MM> <pdf>
      Kopieert het urenoverzicht naar de klantmap op Drive, met de naam uit het klantbestand.
  urenfactuur.py factuur <klant> <JJJJ-MM> --overzicht <bestandsnaam>
      Schrijft data/facturen/<JJJJ-MM>-uren-<klant>.json voor acumulus.py factuur.
  urenfactuur.py mail <klant> <JJJJ-MM> --bijlagen <map>
      Kopieert factuur en urenoverzicht naar <map> (de scratchpad) en geeft aan, onderwerp,
      tekst en de bijlagen als bestandsreferentie voor create_draft, als JSON.

<klant> is de naam van data/urenfactuur/<klant>.json. Het tarief komt uit data/uurtarieven.csv,
voor het jaar waarin de uren gewerkt zijn. Bestaande bestanden worden nooit overschreven.
"""
import argparse
import csv
import filecmp
import hashlib
import json
import os
import shutil
import sys
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from logmytime import get_all, lokale_datum, odata_datum  # noqa: E402
from youtrack import ISSUE_ID, yt  # noqa: E402

VAULT = os.path.expanduser('~/vault')
DOCUMENTEN = os.path.expanduser('~/Mijn Drive/crimsoncricket-documents')
MAANDEN = ['januari', 'februari', 'maart', 'april', 'mei', 'juni', 'juli', 'augustus',
           'september', 'oktober', 'november', 'december']


def klantbestand(klant):
    pad = os.path.join(VAULT, 'data', 'urenfactuur', klant + '.json')
    if not os.path.exists(pad):
        raise SystemExit('Geen klantbestand %s' % pad)
    return json.load(open(pad))


def maand_van(tekst):
    try:
        jaar, maand = map(int, tekst.split('-'))
        begin = date(jaar, maand, 1)
    except ValueError:
        raise SystemExit('Maand %r is niet van de vorm JJJJ-MM' % tekst)
    eind = date(jaar + (maand == 12), maand % 12 + 1, 1)
    return begin, eind


def velden(begin, **extra):
    return dict(maand=MAANDEN[begin.month - 1], jaar=begin.year, vandaag=date.today().isoformat(), **extra)


def duur(minuten):
    return '%d:%02d' % divmod(minuten, 60)


def minuten(seconden, wat):
    if seconden % 60:
        raise SystemExit('%s: %d seconden is geen heel aantal minuten' % (wat, seconden))
    return seconden // 60


def logmytime_maand(begin, eind):
    """Alle time entries van de maand (lokale datum), met klant, project-ID en -naam en issue."""
    klanten = {c['ID']: c['Name'] for c in get_all('Clients', {'$select': 'ID,Name'})}
    projecten = {p['ID']: p for p in get_all('Projects', {'$select': 'ID,Name,ClientID'})}
    taken = {t['ID']: (t['Description'] or '').strip() for t in get_all('Tasks', {'$select': 'ID,Description'})}
    entries = get_all('TimeEntries', {
        '$filter': 'StartTime ge %s and StartTime lt %s' % (
            odata_datum(begin - timedelta(days=1)), odata_datum(eind + timedelta(days=1))),
        '$select': 'TaskID,ProjectID,StartTime,DurationSeconds,AbsenceID',
    })
    resultaat = []
    for e in entries:
        dag = lokale_datum(e['StartTime'])
        if e['AbsenceID'] is not None or not begin <= dag < eind:
            continue
        project = projecten.get(e['ProjectID'])
        if project is None:
            raise SystemExit('Time entry op %s met onbekend project %s' % (dag, e['ProjectID']))
        taak = taken.get(e['TaskID'], '')
        match = ISSUE_ID.match(taak)
        resultaat.append({'dag': dag, 'klant': klanten.get(project['ClientID']), 'project_id': project['ID'],
                          'project': project['Name'], 'issue': match.group(1) if match else None,
                          'taak': taak, 'seconden': e['DurationSeconds']})
    return resultaat


def per_project(entries, klantnaam):
    """[(projectnaam, minuten)] van de klant, in de volgorde van het project-ID."""
    seconden, namen = defaultdict(int), {}
    for e in entries:
        if e['klant'] == klantnaam:
            seconden[e['project_id']] += e['seconden']
            namen[e['project_id']] = e['project']
    if not seconden:
        raise SystemExit('Geen uren van klant %s in LogMyTime in deze maand' % klantnaam)
    return [(namen[p], minuten(seconden[p], namen[p])) for p in sorted(seconden)]


def youtrack_maand(begin, eind):
    """Mijn work items van de maand: minuten per (dag, issue). YouTrack slaat de dag op als middernacht UTC."""
    items = yt('/workItems?fields=duration(minutes),date,issue(idReadable)&author=me'
               '&startDate=%s&endDate=%s&$top=10000' % (begin.isoformat(), (eind - timedelta(days=1)).isoformat()))
    if len(items) >= 10000:
        raise SystemExit('YouTrack gaf 10000 work items terug; de lijst is mogelijk afgekapt')
    per = defaultdict(int)
    for w in items:
        dag = datetime.fromtimestamp(w['date'] / 1000, timezone.utc).date()
        per[(dag, w['issue']['idReadable'])] += w['duration']['minutes']
    return per


def controle(args):
    k = klantbestand(args.klant)
    begin, eind = maand_van(args.maand)
    entries = logmytime_maand(begin, eind)
    projecten = per_project(entries, k['logmytime_klant'])
    totaal = sum(m for _, m in projecten)
    print('LogMyTime, %s, %s %d' % (k['logmytime_klant'], MAANDEN[begin.month - 1], begin.year))
    for naam, m in projecten:
        print('  %-30s %7s' % (naam, duur(m)))
    print('  %-30s %7s  (%s uur)' % ('Totaal', duur(totaal), Decimal(totaal) / 60))

    lmt = defaultdict(int)
    klant_issues = set()
    zonder_issue = defaultdict(int)
    for e in entries:
        if e['issue']:
            lmt[(e['dag'], e['issue'])] += e['seconden']
            if e['klant'] == k['logmytime_klant']:
                klant_issues.add(e['issue'])
        elif e['klant'] == k['logmytime_klant']:
            zonder_issue[e['taak'] or '(geen taak)'] += e['seconden']
    lmt = {s: minuten(v, '%s %s' % s) for s, v in lmt.items()}
    ytm = youtrack_maand(begin, eind)

    verschillen = []
    for sleutel in sorted(set(lmt) | set(ytm)):
        a, b = lmt.get(sleutel, 0), ytm.get(sleutel, 0)
        if a != b:
            verschillen.append((sleutel, a, b))
    yt_klant = sum(m for (_, issue), m in ytm.items() if issue in klant_issues)
    print('\nYouTrack, work items op issues die in LogMyTime bij %s horen: %s' % (k['logmytime_klant'], duur(yt_klant)))
    print('YouTrack, alle work items van de maand: %s' % duur(sum(ytm.values())))
    for naam, s in sorted(zonder_issue.items()):
        print('  ZONDER ISSUE  %7s  %s (staat niet in YouTrack)' % (duur(minuten(s, naam)), naam))
    if not verschillen:
        print('\nKLOPT: per dag en issue zijn LogMyTime en YouTrack gelijk.')
        return
    print('\nVERSCHILLEN per dag en issue (LogMyTime, alle klanten, tegenover YouTrack):')
    klant_van = {e['issue']: e['klant'] for e in entries if e['issue']}
    for (dag, issue), a, b in verschillen:
        print('  %s  %-14s LogMyTime %7s  YouTrack %7s  (klant in LogMyTime: %s)' % (
            dag, issue, duur(a), duur(b), klant_van.get(issue, 'niet in LogMyTime')))
    sys.exit(2)


def archiveer(args):
    k = klantbestand(args.klant)
    begin, _ = maand_van(args.maand)
    if not os.path.isfile(args.pdf):
        raise SystemExit('%s bestaat niet' % args.pdf)
    with open(args.pdf, 'rb') as f:
        if not f.read(4) == b'%PDF':
            raise SystemExit('%s is geen PDF' % args.pdf)
    naam = k['overzicht']['naam'].format(**velden(begin))
    doel = os.path.join(DOCUMENTEN, k['overzicht']['map'], naam)
    if not os.path.isdir(os.path.dirname(doel)):
        raise SystemExit('Map %s bestaat niet' % os.path.dirname(doel))
    if os.path.exists(doel):
        raise SystemExit('%s bestaat al; niet overschreven' % doel)
    shutil.copyfile(args.pdf, doel)
    if not filecmp.cmp(args.pdf, doel, shallow=False):
        raise SystemExit('Kopie %s wijkt af van het origineel' % doel)
    print('Gearchiveerd als %s' % doel)
    print('Bestandsnaam: %s' % naam)


def tarief(klantnaam, jaar):
    pad = os.path.join(VAULT, 'data', 'uurtarieven.csv')
    for r in csv.DictReader(open(pad)):
        if r['klant'] == klantnaam and int(r['jaar']) == jaar:
            return r['tarief_ex_btw']
    raise SystemExit('Geen uurtarief voor %s in %d in %s' % (klantnaam, jaar, pad))


def factuurpad(klant, begin):
    return os.path.join(VAULT, 'data', 'facturen', '%d-%02d-uren-%s.json' % (begin.year, begin.month, klant))


def factuur(args):
    k = klantbestand(args.klant)
    begin, eind = maand_van(args.maand)
    pad = factuurpad(args.klant, begin)
    if os.path.exists(pad):
        raise SystemExit('%s bestaat al; niet overschreven' % pad)
    overzicht = os.path.join(DOCUMENTEN, k['overzicht']['map'], args.overzicht)
    if not os.path.isfile(overzicht):
        raise SystemExit('Urenoverzicht %s bestaat niet; eerst archiveren' % overzicht)
    if k['regels'] != 'per_project':
        raise SystemExit('Regelopbouw %r wordt nog niet ondersteund' % k['regels'])
    prijs = tarief(k['tarief_klant'], begin.year)
    regels = []
    for naam, m in per_project(logmytime_maand(begin, eind), k['logmytime_klant']):
        if (m * 100) % 60:
            raise SystemExit('%s: %s is geen exact aantal uren in twee decimalen' % (naam, duur(m)))
        regels.append({'product': naam, 'unitprice': prijs, 'vatrate': 21,
                       'quantity': str((Decimal(m) / 60).quantize(Decimal('0.01')))})
    data = {'contactid': k['acumulus']['contactid'], 'template': k['acumulus']['template'],
            'costcenter': k['acumulus']['costcenter'],
            'description': k['omschrijving'].format(**velden(begin)),
            'bron': args.overzicht, 'regels': regels}
    with open(pad, 'w') as uit:
        uit.write(json.dumps(data, indent=2, ensure_ascii=False) + '\n')
    print('Geschreven: %s (%d regels, tarief %s)' % (pad, len(regels), prijs))


def mail(args):
    k = klantbestand(args.klant)
    begin, _ = maand_van(args.maand)
    f = json.load(open(factuurpad(args.klant, begin)))
    if not f.get('factuurnummer'):
        raise SystemExit('Nog geen factuurnummer in het factuurbestand; eerst de PDF ophalen')
    nummer = f['factuurnummer']
    bronnen = [os.path.join(DOCUMENTEN, 'verkoop', nummer[:4], 'Factuur_%s.pdf' % nummer),
               os.path.join(DOCUMENTEN, k['overzicht']['map'], f['bron'])]
    os.makedirs(args.bijlagen, exist_ok=True)
    bijlagen = []
    for bron in bronnen:
        if not os.path.isfile(bron):
            raise SystemExit('%s bestaat niet' % bron)
        kopie = os.path.join(os.path.abspath(args.bijlagen), os.path.basename(bron))
        shutil.copyfile(bron, kopie)
        sha = hashlib.sha256(open(kopie, 'rb').read()).hexdigest()
        bijlagen.append({'content': 'sha256:%s:%s' % (sha, kopie), 'filename': os.path.basename(bron),
                         'mimeType': 'application/pdf'})
    v = velden(begin, factuurnummer=nummer)
    print(json.dumps({'to': [k['mail']['aan']], 'subject': k['mail']['onderwerp'].format(**v),
                      'body': k['mail']['tekst'].format(**v), 'attachments': bijlagen},
                     indent=2, ensure_ascii=False))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='commando', required=True)
    for naam in ('controle', 'archiveer', 'factuur', 'mail'):
        p = sub.add_parser(naam)
        p.add_argument('klant')
        p.add_argument('maand')
        if naam == 'archiveer':
            p.add_argument('pdf')
        if naam == 'factuur':
            p.add_argument('--overzicht', required=True)
        if naam == 'mail':
            p.add_argument('--bijlagen', required=True)
    args = ap.parse_args()
    {'controle': controle, 'archiveer': archiveer, 'factuur': factuur, 'mail': mail}[args.commando](args)


if __name__ == '__main__':
    main()
