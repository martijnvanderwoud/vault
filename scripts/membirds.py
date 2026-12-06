"""Leest een bestellingenexport (CSV) uit MemBirds en zet er factuurbestanden voor Acumulus van klaar.

De export maak je in MemBirds met Shop > Bestellingen > Export, met "Elk product op nieuwe regel"
aan. Het script bundelt de regels per bestelnummer tot één factuur per bestelling, zoekt de relatie
op lidnummer en het Acumulus-product op productnaam (data/membirds-white-sun.json), en controleert
de bedragen tegen de export. Er wordt niets in Acumulus aangeroepen: het aanmaken doet
acumulus.py --administratie white-sun factuur <bestand>.

Een bestelling met korting, terugboeking, btw verlegd, een andere status dan completed of
pending (pending is meestal een lopende incasso; mislukt en dergelijke niet), een onbekend lid of
een onbekend product wordt niet klaargezet: die leg je voor. Een bestelling met bedrijfsnaam wordt
klaargezet als de koppeling van het lid dezelfde "bedrijf" heeft (de zakelijke relatie, aan te
maken met acumulus.py relatie --bedrijf); een lid zonder "bedrijf" in de koppeling moet ook in de
export zonder bedrijfsnaam bestellen.
De factuurdatum is altijd vandaag (factuurnummers blijven zo op volgorde).
Een bestelling die al een factuurbestand met factuurnummer heeft in data/facturen/white-sun/ (op
bestelnummer, ongeacht de datum) wordt overgeslagen en gemeld; een bestand zonder factuurnummer
(nog niet aangemaakt of mislukt) laat het script stoppen.

Een product in de koppeling kan een "aantal" hebben: het aantal Acumulus-producten per stuk in de
export, als tekst met hoogstens twee decimalen (Acumulus rondt het aantal af op twee decimalen).
Bijvoorbeeld "0.5" voor een termijn van een betaling in twee gelijke termijnen.

Gebruik:
  membirds.py <csv>              toont het voorstel per bestelling, schrijft niets
  membirds.py <csv> --schrijf    schrijft per bestelling een bestand in data/facturen/white-sun/
"""
import csv
import json
import os
import re
import sys
from datetime import date
from decimal import Decimal, ROUND_HALF_UP

ZOEK = os.path.expanduser('~/vault/data/membirds-white-sun.json')
MAP = os.path.expanduser('~/vault/data/facturen/white-sun')
CENT = Decimal('0.01')


def decimaal(tekst):
    return Decimal(tekst) if tekst not in ('', None) else Decimal(0)


def lees(bestand):
    """De bestellingen uit de export: bestelnummer -> {kop, regels}, in de volgorde van het bestand."""
    with open(bestand, encoding='utf-8-sig', newline='') as f:
        rijen = list(csv.DictReader(f))
    if rijen and 'Product Naam' not in rijen[0]:
        raise SystemExit('Geen productkolommen in %s: maak de export opnieuw met "Elk product op nieuwe regel" aan.' % bestand)
    bestellingen = {}
    for r in rijen:
        b = bestellingen.setdefault(r['Bestelnummer'], {'kop': r, 'regels': []})
        b['regels'].append(r)
    return bestellingen


def beoordeel(nr, b, kaart):
    """Geeft (factuurbestand of None, lijst met opmerkingen) voor een bestelling."""
    kop = b['kop']
    opm = []
    if kop['Status'] not in ('completed', 'pending'):
        opm.append('status %s' % kop['Status'])
    for veld in ('Totaal Korting incl.', 'Totaal Terugboeking prijs incl.'):
        if decimaal(kop[veld]) != 0:
            opm.append('%s is %s' % (veld, kop[veld]))
    if kop['BTW verlegd'] not in ('', '0'):
        opm.append('btw verlegd')
    if kop['Land'] != 'NL':
        opm.append('land %s' % kop['Land'])
    lid = kaart['leden'].get(kop['Lid nummer'])
    if not lid:
        if kop['Bedrijfsnaam']:
            opm.append('onbekend lid %s (%s %s, %s) met bedrijfsnaam %s: zoek de zakelijke relatie met acumulus.py '
                       'klanten, of maak hem aan met acumulus.py relatie --bedrijf' %
                       (kop['Lid nummer'], kop['Voornaam'], kop['Achternaam'], kop['Email'], kop['Bedrijfsnaam']))
        else:
            opm.append('onbekend lid %s (%s %s, %s): zoek de relatie met acumulus.py klanten' %
                       (kop['Lid nummer'], kop['Voornaam'], kop['Achternaam'], kop['Email']))
    elif kop['Bedrijfsnaam'] != lid.get('bedrijf', ''):
        # De koppeling legt vast of het lid op een zakelijke relatie factureert; de export moet daarbij passen.
        opm.append('bedrijfsnaam in export "%s", in de koppeling van lid %s "%s"' %
                   (kop['Bedrijfsnaam'], kop['Lid nummer'], lid.get('bedrijf', '')))
    regels, totaal_incl = [], Decimal(0)
    for r in b['regels']:
        p = kaart['producten'].get(r['Product Naam'])
        if not p:
            opm.append('onbekend product "%s"' % r['Product Naam'])
            continue
        if decimaal(r['Product Korting incl.']) != 0 or decimaal(r['Product Terugboeking prijs incl.']) != 0:
            opm.append('korting of terugboeking op een productregel')
        factor = Decimal(p.get('aantal', '1'))
        if factor != factor.quantize(CENT):
            raise SystemExit('aantal %s bij "%s" heeft meer dan twee decimalen' % (factor, r['Product Naam']))
        aantal = int(r['Product Aantal']) * factor
        regels.append({'product': p['acumulus'], 'unitprice': p['unitprice'], 'vatrate': int(p['vatrate']),
                       'quantity': int(aantal) if aantal == int(aantal) else str(aantal.normalize())})
        # Controle: de prijs in de export moet gelijk zijn aan de prijs van het Acumulus-product.
        excl = Decimal(p['unitprice']) * aantal
        incl = (excl + (excl * int(p['vatrate']) / 100).quantize(CENT, ROUND_HALF_UP)).quantize(CENT, ROUND_HALF_UP)
        totaal_incl += incl
        if incl != decimaal(r['Product Prijs incl.']):
            opm.append('prijs "%s" in export %s, in Acumulus %s' % (r['Product Naam'], r['Product Prijs incl.'], incl))
    if regels and totaal_incl != decimaal(kop['Totaal Prijs incl.']):
        opm.append('totaal in export %s, berekend %s' % (kop['Totaal Prijs incl.'], totaal_incl))
    if opm or not regels:
        return None, opm
    d, m, j = kop['Datum'].split('/')
    bestand = {
        'administratie': 'white-sun', 'contactid': lid['contactid'], 'template': kaart['factuur']['template'],
        'costcenter': kaart['factuur']['costcenter'], 'accountnumber': kaart['factuur']['accountnumber'],
        'description': 'Membirds bestelling %s' % nr, 'issuedate': date.today().isoformat(), 'concept': 0,
        'bron': {'systeem': 'MemBirds', 'bestelnummer': nr, 'besteldatum': '%s-%s-%s' % (j, m, d),
                 'order_id': kop['Id'], 'lid': kop['Lid nummer'], 'klant': '%s %s' % (kop['Voornaam'], kop['Achternaam'])},
        'regels': regels}
    return bestand, opm


def bestandsnaam(nr, kop):
    achternaam = re.sub(r'[^a-z0-9]+', '-', kop['Achternaam'].lower()).strip('-')
    return os.path.join(MAP, '%s-%s-%s.json' % (date.today().isoformat(), achternaam, nr[-3:]))


def verwerkt():
    """Bestelnummer -> (bestand, factuurnummer of None) voor elk factuurbestand in de map."""
    gevonden = {}
    for naam in sorted(os.listdir(MAP)):
        if not naam.endswith('.json'):
            continue
        d = json.load(open(os.path.join(MAP, naam)))
        nr = (d.get('bron') or {}).get('bestelnummer')
        if not nr:
            continue
        if nr in gevonden:
            raise SystemExit('Bestelling %s staat in twee bestanden: %s en %s' % (nr, gevonden[nr][0], naam))
        gevonden[nr] = (naam, d.get('factuurnummer'))
    return gevonden


def main(csvbestand, schrijf):
    kaart = json.load(open(ZOEK))
    al = verwerkt()
    bestellingen = lees(csvbestand)
    print('nr\tbestelnummer\tbesteld\tklant\tlid\trelatie\tproduct\taantal\texcl\tbtw\tincl\topmerking')
    te_schrijven = []
    for i, (nr, b) in enumerate(bestellingen.items(), 1):
        bestand, opm = beoordeel(nr, b, kaart)
        if nr in al:
            naam, factuurnummer = al[nr]
            if not factuurnummer:
                raise SystemExit('Bestelling %s heeft al een bestand zonder factuurnummer: %s. Maak die factuur eerst '
                                 'aan of kijk wat er misging.' % (nr, naam))
            bestand, opm = None, ['al gefactureerd: factuur %s (%s)' % (factuurnummer, naam)] + opm
        kop = b['kop']
        lid = kaart['leden'].get(kop['Lid nummer'])
        relatie = '%s (%s)' % (lid['relatie'], lid['contactid']) if lid else '?'
        for r in b['regels']:
            print('\t'.join([str(i), nr, kop['Datum'], '%s %s' % (kop['Voornaam'], kop['Achternaam']), kop['Lid nummer'],
                             relatie, r['Product Naam'], r['Product Aantal'], r['Product Prijs excl.'],
                             r['Product Totaal BTW'], r['Product Prijs incl.'],
                             '; '.join(opm) if opm else 'klaar']))
        if bestand:
            te_schrijven.append((bestandsnaam(nr, kop), bestand))
    print()
    gedaan = sum(1 for nr in bestellingen if nr in al)
    print('%d bestellingen, %d al gefactureerd, %d klaar om te schrijven, %d voor te leggen' %
          (len(bestellingen), gedaan, len(te_schrijven), len(bestellingen) - gedaan - len(te_schrijven)))
    if not schrijf:
        return
    for pad, inhoud in te_schrijven:
        if os.path.exists(pad):
            raise SystemExit('Bestand bestaat al: %s' % pad)
    for pad, inhoud in te_schrijven:
        with open(pad, 'w') as f:
            json.dump(inhoud, f, indent=2, ensure_ascii=False)
            f.write('\n')
        print('geschreven: %s' % os.path.relpath(pad, os.path.expanduser('~/vault')))


if __name__ == '__main__':
    args = sys.argv[1:]
    schrijf = '--schrijf' in args
    args = [a for a in args if a != '--schrijf']
    if len(args) != 1:
        raise SystemExit(__doc__)
    main(args[0], schrijf)
