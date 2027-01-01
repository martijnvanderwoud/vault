"""Toegang tot de Acumulus API (SIEL), voor het maken van verkoopfacturen en het boeken van uitgaven.

Twee administraties: crimson-cricket (standaard, The Crimson Cricket) en white-sun (White Sun
Qigong, van Franca), te kiezen met --administratie <naam> voor het commando. De inloggegevens komen
uit ~/vault/.env, met prefix ACUMULUS_ resp. ACUMULUS_WHITESUN_ voor CONTRACTCODE, USERNAME,
PASSWORD en EMAILONERROR, en worden nooit getoond. Een databestand voor white-sun heeft
"administratie": "white-sun"; factuur en uitgave weigeren een bestand van de andere administratie.
Documentatie: https://www.siel.nl/acumulus/API/

Gebruik:
  acumulus.py [--administratie white-sun] <commando> ...
  acumulus.py klanten <zoekterm>   contacten zoeken (contactid, naam, actief/inactief, e-mail)
  acumulus.py sjablonen            factuursjablonen (invoicetemplateid, naam)
  acumulus.py kostenplaatsen       kostenplaatsen (costcenterid, naam)
  acumulus.py kostensoorten        kostensoorten (costheadingid, naam)
  acumulus.py rekeningen           rekeningen (de id voor accountnumber in een uitgave, en meer)
  acumulus.py openstaand           onbetaalde verkoop- en inkoopfacturen (entryid, nummer, datum,
                                   relatie, rekening, bedrag)
  acumulus.py producten            actieve standaard producten en diensten (productid, prijs
                                   excl. en incl. btw, omschrijving)
  acumulus.py product <omschrijving> <prijs excl. btw> <btw%> [--test]
                                   een standaard product aanmaken (prijs excl. btw met vier
                                   decimalen, zoals in producten); weigert als de omschrijving al
                                   bestaat en vergelijkt daarna het product in Acumulus met wat er
                                   verstuurd is; --test toont alleen wat er verstuurd wordt
  acumulus.py relatie <naam> [--bedrijf <bedrijfsnaam> [--btw-vrijgesteld]] [--email <adres>]
                     [--telefoon <nummer>] [--test]
                                   een klant (debiteur) aanmaken, met de naam als contactpersoon
                                   en zonder aanhef; particulier, of met --bedrijf zakelijk met de
                                   bedrijfsnaam als naam (btw-type 2, met --btw-vrijgesteld 1); weigert als de naam (of bedrijfsnaam) al
                                   bestaat en vergelijkt daarna de relatie in Acumulus met wat er
                                   verstuurd is; --test toont alleen wat er verstuurd wordt
  acumulus.py leverancier <json> [--test]
                                   een zakelijke leverancier (crediteur) aanmaken uit een bestand
                                   in data/relaties/ (naam, adres, landcode en land, optioneel
                                   e-mail en btw-nummer) en het contactid in dat bestand zetten;
                                   vergelijkt daarna de relatie in Acumulus met het bestand;
                                   --test toont alleen wat er verstuurd wordt (contact_manage
                                   negeert de testmode)
  acumulus.py email <contactid> <adres> [--test]
                                   een e-mailadres zetten bij een bestaande relatie zonder adres;
                                   stuurt de hele relatie terug (contact_manage wist weggelaten
                                   velden) en controleert daarna dat de rest gelijk is gebleven;
                                   --test toont alleen wat er verstuurd wordt, want contact_manage
                                   negeert de testmode en voert de wijziging echt uit
  acumulus.py btwtype <contactid> <1|2> [--test]
                                   het btw-type van een relatie zetten: 1 particulier en/of
                                   btw-vrijgesteld, 2 zakelijk; zoals email: hele relatie terug,
                                   daarna controle, --test stuurt niets
  acumulus.py factuur <json> [--test]
                                   conceptfactuur aanmaken uit een bestand in data/facturen/;
                                   met --test alleen controleren (testmode), er verandert niets;
                                   met "concept": 0 in het bestand meteen definitief, en het
                                   factuurnummer en entryid komen in het bestand
  acumulus.py pdf <conceptid>      na het definitief maken: nummer en token opzoeken en de PDF
                                   opslaan in de verkoopmap op Google Drive (alleen crimson-cricket)
  acumulus.py ontvangen <contactid>
                                   de laatste ontvangen facturen (uitgaven) van een leverancier,
                                   als voorbeeld voor een nieuwe boeking
  acumulus.py uitgave <json> [--test]
                                   een uitgave (inkoopfactuur) boeken uit een bestand in
                                   data/uitgaven/ en het entryid in dat bestand zetten;
                                   "vattype": 4 voor een levering van buiten de EU, "vattype": 3
                                   voor btw verlegd binnen de EU (intracommunautair), met het
                                   btw-nummer van de leverancier als "vatnumber"; met --test
                                   alleen controleren (testmode), er wordt niets geboekt
"""
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from decimal import ROUND_HALF_UP, Decimal
from xml.sax.saxutils import escape

BASE = 'https://api.sielsystems.nl/acumulus/stable/'
CENT = Decimal('0.01')
VERKOOP = os.path.expanduser('~/Mijn Drive/crimsoncricket-documents/verkoop')
# Administratie en de prefix van haar inloggegevens in .env.
ADMINISTRATIES = {'crimson-cricket': 'ACUMULUS_', 'white-sun': 'ACUMULUS_WHITESUN_'}
administratie = 'crimson-cricket'


def env(naam):
    path = os.path.expanduser('~/vault/.env')
    for line in reversed(open(path).read().splitlines()):
        if line.startswith(naam + '='):
            waarde = line.split('=', 1)[1].strip()
            if waarde:
                return waarde
    raise SystemExit(naam + ' ontbreekt of is leeg in ' + path)


def xml(velden):
    """Zet een dict (met geneste dicts en lijsten) om naar XML-elementen, met escaping."""
    delen = []
    for tag, waarde in velden.items():
        for w in (waarde if isinstance(waarde, list) else [waarde]):
            inhoud = xml(w) if isinstance(w, dict) else escape(str(w))
            delen.append('<%s>%s</%s>' % (tag, inhoud, tag))
    return ''.join(delen)


def call(pad, velden=None, testmode=False):
    """Roept een API-pad aan (bijv. 'contacts/contacts_list.php') en geeft het response-deel terug."""
    prefix = ADMINISTRATIES[administratie]
    bericht = {
        'contract': {
            'contractcode': env(prefix + 'CONTRACTCODE'),
            'username': env(prefix + 'USERNAME'),
            'password': env(prefix + 'PASSWORD'),
            'emailonerror': env(prefix + 'EMAILONERROR'),
            'emailonwarning': env(prefix + 'EMAILONERROR'),
        },
        'format': 'json',
        'testmode': 1 if testmode else 0,
        'lang': 'nl',
    }
    bericht.update(velden or {})
    body = urllib.parse.urlencode({'xmlstring': '<?xml version="1.0" encoding="UTF-8"?><myxml>%s</myxml>' % xml(bericht)})
    try:
        antwoord = json.load(urllib.request.urlopen(BASE + pad, body.encode(), timeout=30))
    except urllib.error.HTTPError as e:
        raise SystemExit('Acumulus API gaf HTTP %s %s voor %s' % (e.code, e.reason, pad))
    meldingen(antwoord, pad)
    return antwoord


def meldingen(antwoord, pad):
    """Toont fouten en waarschuwingen; stopt bij fouten. Status: 0 ok, 1 fouten, 2 waarschuwingen, 3 exceptie."""
    for soort in ('errors', 'warnings'):
        blok = antwoord.get(soort) or {}
        for lijst in blok.values():
            if isinstance(lijst, dict):
                lijst = next(iter(lijst.values()), [])
            for m in (lijst if isinstance(lijst, list) else []):
                print('%s %s: %s' % (soort[:-1].upper(), m.get('code', ''), m.get('message', '')), file=sys.stderr)
    if str(antwoord.get('status')) in ('1', '3'):
        raise SystemExit('Acumulus API gaf status %s voor %s' % (antwoord.get('status'), pad))


def lijst(antwoord, *sleutels):
    """Haalt een lijst uit het antwoord; Acumulus geeft bij één element een dict in plaats van een lijst."""
    for s in sleutels:
        antwoord = (antwoord or {}).get(s)
    if antwoord is None:
        return []
    return antwoord if isinstance(antwoord, list) else [antwoord]


def klanten(zoekterm):
    antwoord = call('contacts/contacts_list.php', {'filter': zoekterm, 'rowcount': 50})
    for c in lijst(antwoord, 'contacts', 'contact'):
        status = 'actief' if str(c.get('contactstatus')) == '1' else 'inactief'
        print('%s\t%s\t%s\t%s' % (c.get('contactid'), c.get('contactname'), status, c.get('contactemail') or ''))


def sjablonen():
    antwoord = call('picklists/picklist_invoicetemplates.php')
    for t in lijst(antwoord, 'invoicetemplates', 'invoicetemplate'):
        print('%s\t%s' % (t.get('invoicetemplateid'), t.get('invoicetemplatename')))


def kostenplaatsen():
    antwoord = call('picklists/picklist_costcenters.php')
    for k in lijst(antwoord, 'costcenters', 'costcenter'):
        print('%s\t%s' % (k.get('costcenterid'), k.get('costcentername')))


def kostensoorten():
    antwoord = call('picklists/picklist_costheadings.php')
    for k in lijst(antwoord, 'costheadings', 'costheading'):
        print('%s\t%s' % (k.get('costheadingid'), k.get('costheadingname')))


def rekeningen():
    """Toont alle velden per rekening: welke daarvan accountnumber in een uitgave is, staat in acumulus.md."""
    antwoord = call('picklists/picklist_accounts.php')
    for r in lijst(antwoord, 'accounts', 'account'):
        print('\t'.join('%s=%s' % (k, v) for k, v in r.items()))


def openstaand():
    """Onbetaalde verkoop- en inkoopfacturen, om betalingen op de bank aan te koppelen."""
    for soort, pad, sleutel in (('verkoop', 'reports/report_unpaid_debtors.php', 'unpaiddebtorinvoices'),
                                ('inkoop', 'reports/report_unpaid_creditors.php', 'unpaidcreditorinvoices')):
        for e in lijst(call(pad), sleutel, 'entry'):
            omschrijving = e.get('invoicenote') or e.get('entrydescription') or ''
            print('\t'.join(str(v) for v in (soort, e.get('entryid'), e.get('number') or '-', e.get('issuedate'),
                                              e.get('contactid'), e.get('contactname'), e.get('accountnumber'),
                                              e.get('amount'), omschrijving)))


def producten():
    """Actieve standaard producten. De prijs in Acumulus is excl. btw (vier decimalen); incl. btw is berekend."""
    antwoord = call('picklists/picklist_products.php', {'producttagid': 0})
    for p in lijst(antwoord, 'products', 'product'):
        excl, btw = Decimal(p['productprice']), Decimal(p['productvatrate'])
        incl = (excl * (100 + btw) / 100).quantize(CENT, ROUND_HALF_UP)
        print('%s\t%s\t%s%%\tincl. %s\t%s' % (p['productid'], excl, btw.normalize(), incl, p['productdescription']))


def product(omschrijving, prijs, btw, testmode=False):
    """Maakt een standaard product aan via products/product_manage.php (zonder productid = nieuw).

    Weigert als er al een actief product met deze omschrijving is. Of product_manage de testmode
    respecteert is niet bekend, dus --test stuurt niets. Na het aanmaken wordt de productlijst
    opgehaald en het nieuwe product vergeleken met wat er is verstuurd.
    """
    try:
        excl, tarief = Decimal(prijs), Decimal(btw)
    except Exception:
        raise SystemExit('Prijs en btw moeten getallen zijn, bijv. 43.3884 en 21.')
    if excl.as_tuple().exponent != -4:
        raise SystemExit('Geef de prijs excl. btw met vier decimalen, bijv. 43.3884.')
    def actief():
        return lijst(call('picklists/picklist_products.php', {'producttagid': 0}), 'products', 'product')
    bestaand = [p for p in actief() if str(p.get('productdescription')).lower() == omschrijving.lower()]
    if bestaand:
        raise SystemExit('Er is al een product %s: productid %s.' % (omschrijving, ', '.join(p['productid'] for p in bestaand)))
    velden = {'productdescription': omschrijving, 'productprice': str(excl), 'productvatrate': str(tarief.normalize())}
    if testmode:
        for k, v in velden.items():
            print('%s\t%s' % (k, v))
        print('Test: er is niets naar Acumulus gestuurd.')
        return
    a = call('products/product_manage.php', {'product': velden}).get('product') or {}
    if a.get('productproc') != 'added':
        raise SystemExit('Acumulus gaf %s terug; kijk in Acumulus of het product goed is aangemaakt.' % a)
    nieuw = [p for p in actief() if str(p.get('productdescription')) == omschrijving]
    if len(nieuw) != 1:
        raise SystemExit('Product %s is aangemaakt, maar staat %d keer in de productlijst: kijk in Acumulus.' % (omschrijving, len(nieuw)))
    n = nieuw[0]
    if Decimal(n['productprice']) != excl or Decimal(n['productvatrate']) != tarief:
        raise SystemExit('Product %s (%s) is aangemaakt, maar met prijs %s en btw %s in plaats van %s en %s: herstel het in '
                         'Acumulus.' % (omschrijving, n['productid'], n['productprice'], n['productvatrate'], excl, tarief))
    print('Product %s aangemaakt, productid %s' % (omschrijving, n['productid']))


def relatie(naam, bedrijf=None, adres=None, telefoon=None, vrijgesteld=False, testmode=False):
    """Maakt een klant (debiteur) aan zoals Franca dat doet: naam als contactpersoon, geen aanhef.

    Zonder bedrijf een particuliere klant (contactvattypeid 1). Met bedrijf een zakelijke klant
    (contactvattypeid 2) met de bedrijfsnaam als naam en de persoon als contactpersoon, voor een
    bestelling met bedrijfsnaam; met vrijgesteld een btw-vrijgesteld bedrijf (contactvattypeid 1,
    zoals een huisartsenpraktijk). Optioneel een e-mailadres en een telefoonnummer. Weigert als de
    naam (of de bedrijfsnaam) al bestaat. De velden horen binnen <contact>; ernaast maakt Acumulus een lege relatie aan, ook
    in testmode. contact_manage negeert testmode, dus --test stuurt niets. Na het aanmaken wordt de
    relatie opgehaald en vergeleken met wat er is verstuurd.
    """
    if vrijgesteld and not bedrijf:
        raise SystemExit('--btw-vrijgesteld hoort bij --bedrijf; een particuliere klant is al btw-type 1.')
    if adres is not None and ('@' not in adres or any(t in adres for t in ' ,;')):
        raise SystemExit('Geen geldig e-mailadres: %s' % adres)
    for zoek in [naam] + ([bedrijf] if bedrijf else []):
        bestaand = [c for c in lijst(call('contacts/contacts_list.php', {'filter': zoek, 'rowcount': 50}),
                                     'contacts', 'contact') if str(c.get('contactname')).lower() == zoek.lower()]
        if bestaand and (bedrijf is None or zoek == bedrijf):
            raise SystemExit('Er is al een relatie %s: contactid %s.' % (zoek, ', '.join(c['contactid'] for c in bestaand)))
        if bestaand:
            print('Let op: er is al een relatie %s (contactid %s); de nieuwe zakelijke relatie komt ernaast.'
                  % (zoek, ', '.join(c['contactid'] for c in bestaand)))
    contact = {'contactperson': naam, 'contactsalutation': '', 'contacttype': 1,
               'contactvattypeid': 2 if bedrijf and not vrijgesteld else 1, 'contactcountrycode': 'NL'}
    if bedrijf:
        contact['contactname1'] = bedrijf
    if adres:
        contact['contactemail'] = adres
    if telefoon:
        contact['contacttelephone'] = telefoon
    if testmode:
        for k, v in contact.items():
            print('%s\t%s' % (k, v))
        print('Test: er is niets naar Acumulus gestuurd.')
        return
    c = call('contacts/contact_manage.php', {'contact': contact}).get('contact') or {}
    if c.get('contactproc') != 'added' or not c.get('contactid'):
        raise SystemExit('Acumulus gaf %s terug; kijk in Acumulus of de relatie goed is aangemaakt.' % c)
    contactid = c['contactid']
    na = relatie_ophalen(contactid)
    anders = [(k, str(v), na.get(k, '')) for k, v in contact.items() if str(v) != na.get(k, '')]
    if anders:
        for k, verwacht, echt in anders:
            print('AFWIJKING %s: verwacht %r, in Acumulus %r' % (k, verwacht, echt), file=sys.stderr)
        raise SystemExit('Relatie %s (%s) is aangemaakt, maar met afwijkingen (zie hierboven): herstel ze in '
                         'Acumulus.' % (contactid, bedrijf or naam))
    print('Relatie %s aangemaakt, contactid %s' % ('%s (%s)' % (bedrijf, naam) if bedrijf else naam, contactid))


# Velden die een databestand voor leverancier mag hebben, naast administratie en contactid.
LEVERANCIER_VERPLICHT = ('contactname1', 'contactaddress1', 'contactpostalcode', 'contactcity',
                         'contactcountrycode', 'contactcountry')
LEVERANCIER_OPTIONEEL = ('contactaddress2', 'contactemail', 'contactvatnumber')


def leverancier(bestand, testmode):
    """Maakt een zakelijke leverancier (crediteur) aan uit een databestand en zet het contactid erin.

    Zoals de bestaande buitenlandse leveranciers (Long White Cloud Qigong, OpenAI): contacttype 2
    (crediteur), contactvattypeid 2 (zakelijk). contact_manage negeert testmode, dus --test stuurt
    niets. Volgens de API-documentatie zet Acumulus een onbekende landcode stil op NL; daarom wordt
    de relatie na het aanmaken opgehaald en vergeleken met het bestand.
    """
    d = databestand(bestand)
    if d.get('contactid'):
        raise SystemExit('%s is al aangemaakt als relatie %s.' % (bestand, d['contactid']))
    onbekend = set(d) - {'administratie'} - set(LEVERANCIER_VERPLICHT) - set(LEVERANCIER_OPTIONEEL)
    if onbekend:
        raise SystemExit('Onbekende velden in %s: %s' % (bestand, ', '.join(sorted(onbekend))))
    ontbreekt = [k for k in LEVERANCIER_VERPLICHT if not d.get(k)]
    if ontbreekt:
        raise SystemExit('Verplichte velden ontbreken in %s: %s' % (bestand, ', '.join(ontbreekt)))
    naam = d['contactname1']
    bestaand = [c for c in lijst(call('contacts/contacts_list.php', {'filter': naam, 'rowcount': 50}),
                                 'contacts', 'contact') if str(c.get('contactname')).lower() == naam.lower()]
    if bestaand:
        raise SystemExit('Er is al een relatie %s: contactid %s.' % (naam, ', '.join(c['contactid'] for c in bestaand)))
    contact = {k: d[k] for k in LEVERANCIER_VERPLICHT + LEVERANCIER_OPTIONEEL if d.get(k)}
    contact.update({'contacttype': 2, 'contactvattypeid': 2})
    if testmode:
        for k, v in contact.items():
            print('%s\t%s' % (k, v))
        print('Test: er is niets naar Acumulus gestuurd.')
        return
    c = call('contacts/contact_manage.php', {'contact': contact}).get('contact') or {}
    if c.get('contactproc') != 'added' or not c.get('contactid'):
        raise SystemExit('Acumulus gaf %s terug; kijk in Acumulus of de relatie goed is aangemaakt.' % c)
    contactid = c['contactid']
    # Eerst het contactid vastleggen, zodat een tweede poging niet nog een relatie aanmaakt.
    d['contactid'] = int(contactid)
    with open(bestand, 'w') as uit:
        json.dump(d, uit, indent=2, ensure_ascii=False)
        uit.write('\n')
    na = relatie_ophalen(contactid)
    anders = [(k, str(v), na.get(k, '')) for k, v in contact.items() if str(v) != na.get(k, '')]
    if anders:
        for k, verwacht, echt in anders:
            print('AFWIJKING %s: verwacht %r, in Acumulus %r' % (k, verwacht, echt), file=sys.stderr)
        raise SystemExit('Relatie %s (%s) is aangemaakt, maar met afwijkingen (zie hierboven): herstel ze in '
                         'Acumulus.' % (contactid, naam))
    print('Leverancier %s aangemaakt, contactid %s; contactid staat in %s' % (naam, contactid, bestand))


# Velden uit contact_get die Acumulus zelf afleidt; die sturen we niet terug naar contact_manage.
AFGELEID = {'contacttypename', 'contacttypenamenl', 'contactvattypeen', 'contactvattypenl', 'contactcountryid',
            'contactcountrytypeid', 'contactaltcountryid', 'contactaltcountrytypeid'}


def relatie_ophalen(contactid):
    """Alle velden van een relatie; lege velden (in de JSON een {}) als lege tekst."""
    c = call('contacts/contact_get.php', {'contactid': contactid}).get('contact') or {}
    if str(c.get('contactid')) != str(contactid):
        raise SystemExit('Relatie %s niet gevonden.' % contactid)
    return {k: ('' if v == {} or v is None else str(v)) for k, v in c.items()}


def bijwerken(contactid, wijziging, testmode):
    """Wijzigt velden van een bestaande relatie en controleert dat de rest gelijk blijft.

    contact_manage wist bij een update elk veld dat ontbreekt, dus de hele relatie gaat terug, met
    alleen de velden in wijziging aangepast. Na de update wordt de relatie opnieuw opgehaald en
    vergeleken (zonder de velden die Acumulus zelf afleidt). contact_manage negeert testmode (op
    29-11-2026 werd een update in testmode echt uitgevoerd), dus --test stuurt niets naar Acumulus.
    Een niet ingesteld standaard factuurtype (contactvattype 0) zet Acumulus bij de update op 1
    (gewone factuur); dat wordt gemeld. Geeft de relatie van voor de update terug.
    """
    voor = relatie_ophalen(contactid)
    contact = {k: v for k, v in voor.items() if k not in AFGELEID}
    contact.update({k: str(v) for k, v in wijziging.items()})
    contact['overwriteifexists'] = 1
    if testmode:
        for k, v in contact.items():
            print('%s\t%s' % (k, v))
        print('Test: er is niets naar Acumulus gestuurd. Relatie %s (%s): %s'
              % (contactid, voor.get('contactname1') or voor.get('contactperson'),
                 ', '.join('%s %r -> %r' % (k, voor.get(k, ''), str(v)) for k, v in wijziging.items())))
        return voor
    antwoord = call('contacts/contact_manage.php', {'contact': contact})
    proc = (antwoord.get('contact') or {}).get('contactproc')
    if proc != 'updated':
        raise SystemExit('Acumulus gaf contactproc %s; kijk in Acumulus naar relatie %s.' % (proc, contactid))
    na = relatie_ophalen(contactid)
    anders = [(k, voor.get(k, ''), na.get(k, '')) for k in sorted(set(voor) | set(na))
              if k not in wijziging and k not in AFGELEID and voor.get(k, '') != na.get(k, '')]
    anders += [(k, str(v), na.get(k, '')) for k, v in wijziging.items() if na.get(k, '') != str(v)]
    if ('contactvattype', '0', '1') in anders:
        anders.remove(('contactvattype', '0', '1'))
        print('Let op: standaard factuurtype (contactvattype) was niet ingesteld, Acumulus zette het op 1 '
              '(gewone factuur).')
    if anders:
        for k, oud, nieuw in anders:
            print('AFWIJKING %s: verwacht %r, nu %r' % (k, oud, nieuw), file=sys.stderr)
        raise SystemExit('Relatie %s is bijgewerkt, maar met afwijkingen (zie hierboven): herstel ze in Acumulus.'
                         % contactid)
    return voor


def email(contactid, adres, testmode):
    """Zet een e-mailadres bij een relatie zonder e-mailadres (zie bijwerken)."""
    if '@' not in adres or any(t in adres for t in ' ,;'):
        raise SystemExit('Geen geldig e-mailadres: %s' % adres)
    if relatie_ophalen(contactid).get('contactemail'):
        raise SystemExit('Relatie %s heeft al een e-mailadres.' % contactid)
    voor = bijwerken(contactid, {'contactemail': adres}, testmode)
    if not testmode:
        print('E-mailadres %s gezet bij relatie %s (%s); de andere velden zijn ongewijzigd.'
              % (adres, contactid, voor.get('contactname1') or voor.get('contactperson')))


# contactvattypeid in Acumulus.
BTWTYPES = {'1': 'particulier en/of btw-vrijgesteld', '2': 'zakelijk (btw-plichtig)'}


def btwtype(contactid, typeid, testmode):
    """Zet het btw-type van een relatie: 1 particulier en/of btw-vrijgesteld, 2 zakelijk (zie bijwerken)."""
    if typeid not in BTWTYPES:
        raise SystemExit('Onbekend btw-type %s; kies %s' % (typeid, ', '.join('%s (%s)' % kv for kv in BTWTYPES.items())))
    huidig = relatie_ophalen(contactid).get('contactvattypeid')
    if huidig == typeid:
        raise SystemExit('Relatie %s heeft al btw-type %s (%s).' % (contactid, typeid, BTWTYPES[typeid]))
    voor = bijwerken(contactid, {'contactvattypeid': typeid}, testmode)
    if not testmode:
        print('Btw-type van relatie %s (%s) gewijzigd van %s naar %s (%s); de andere velden zijn ongewijzigd.'
              % (contactid, voor.get('contactname1') or voor.get('contactperson'), huidig, typeid, BTWTYPES[typeid]))


def databestand(bestand):
    """Leest een databestand en controleert dat het bij de gekozen administratie hoort."""
    d = json.load(open(bestand))
    if d.get('administratie', 'crimson-cricket') != administratie:
        raise SystemExit('%s hoort bij administratie %s, niet bij %s.'
                         % (bestand, d.get('administratie', 'crimson-cricket'), administratie))
    return d


def factuur(bestand, testmode):
    """Maakt een (concept)factuur aan. Bedragen komen als string uit het bestand (geen floats)."""
    f = databestand(bestand)
    regels = [{'product': r['product'], 'unitprice': r['unitprice'], 'vatrate': r['vatrate'],
               'quantity': r['quantity']} for r in f['regels']]
    # Betaalstatus 1 (niet betaald) is de standaard; 2 (betaald) alleen als het bestand dat zegt.
    # Standaard een concept; "concept": 0 maakt de factuur meteen definitief.
    concept = f.get('concept', 1)
    if concept == 0 and f.get('entryid') and not testmode:
        raise SystemExit('%s is al aangemaakt als factuur %s.' % (bestand, f.get('factuurnummer')))
    invoice = {'concept': concept, 'description': f['description'], 'template': f['template'],
               'costcenter': f['costcenter'], 'paymentstatus': f.get('paymentstatus', 1), 'line': regels}
    for veld in ('issuedate', 'accountnumber'):
        if f.get(veld):
            invoice[veld] = f[veld]
    antwoord = call('invoices/invoice_add.php', {
        'customer': {'contactid': f['contactid'], 'overwriteifexists': 0, 'invoice': invoice},
    }, testmode)
    for r in regels:
        print('%s\t%s x %s\t%s%% btw' % (r['product'], r['quantity'], r['unitprice'], r['vatrate']))
    # Zoals Acumulus het op de factuur zet: btw per regel afgerond, daarna opgeteld. De btw gaat over
    # het onafgeronde bedrag, wat telt bij prijzen met vier decimalen (8.2645 wordt 8.26 + 1.74).
    exact = [Decimal(str(r['unitprice'])) * Decimal(str(r['quantity'])) for r in regels]
    subtotaal = sum(s.quantize(CENT, ROUND_HALF_UP) for s in exact)
    btw = sum((s * Decimal(r['vatrate']) / 100).quantize(CENT, ROUND_HALF_UP) for s, r in zip(exact, regels))
    print('Totaal excl. btw %s, btw %s, totaal %s' % (subtotaal, btw, subtotaal + btw))
    resultaat = antwoord.get('invoice') or {}
    if testmode:
        print('Testmode: geen fouten, er is niets aangemaakt.')
    elif concept == 0:
        f['factuurnummer'], f['entryid'] = resultaat.get('invoicenumber'), resultaat.get('entryid')
        with open(bestand, 'w') as uit:
            uit.write(json.dumps(f, indent=2, ensure_ascii=False) + '\n')
        print('Factuur %s aangemaakt, entryid %s' % (f['factuurnummer'], f['entryid']))
    else:
        print('Concept aangemaakt, conceptid %s' % resultaat.get('conceptid'))


def pdf(conceptid):
    """Zoekt bij een definitief gemaakt concept het nummer en de token op en slaat de PDF op."""
    if administratie != 'crimson-cricket':
        raise SystemExit('pdf kan alleen voor crimson-cricket: de verkoopmap is die van The Crimson Cricket.')
    concept = call('invoices/invoice_concept_info.php', {'conceptid': conceptid})
    entryids = lijst(concept, 'concept', 'entryid')
    if not entryids:
        raise SystemExit('Concept %s is nog niet definitief gemaakt.' % conceptid)
    if len(entryids) > 1:
        raise SystemExit('Concept %s is meerdere keren definitief gemaakt (boekstukken %s); kies zelf.'
                         % (conceptid, ', '.join(map(str, entryids))))
    entry = call('entry/entry_info.php', {'entryid': entryids[0]})['entry']
    if entry.get('deleted'):
        raise SystemExit('Boekstuk %s is verwijderd op %s.' % (entryids[0], entry['deleted']))
    nummer, token = str(entry['invoicenumber']), entry['token']
    url = BASE + 'invoices/invoice_get_pdf.php?' + urllib.parse.urlencode({'token': token})
    inhoud = urllib.request.urlopen(url, timeout=30).read()
    if not inhoud.startswith(b'%PDF'):
        raise SystemExit('Acumulus gaf geen PDF terug voor factuur %s.' % nummer)
    jaarmap = os.path.join(VERKOOP, nummer[:4])
    pad = os.path.join(jaarmap, 'Factuur_%s.pdf' % nummer)
    if os.path.exists(pad):
        raise SystemExit('%s bestaat al; niet overschreven.' % pad)
    if not os.path.isdir(jaarmap):
        # Alleen de jaarmap: ontbreekt de verkoopmap zelf, dan staat Google Drive niet klaar en
        # faalt os.mkdir.
        os.mkdir(jaarmap)
        print('Jaarmap %s aangemaakt' % jaarmap)
    with open(pad, 'wb') as uit:
        uit.write(inhoud)
    print('Factuur %s (boekstuk %s, %s incl. btw) opgeslagen in %s'
          % (nummer, entryids[0], entry.get('totalvalue'), pad))


def ontvangen(contactid):
    """Toont de laatste ontvangen facturen van een leverancier, met de details per boeking.

    contact_invoices_incoming verwisselt costcenterid en costheadingid, daarom komen die uit entry_info.
    """
    antwoord = call('contacts/contact_invoices_incoming.php', {'contactid': contactid})
    facturen = sorted(lijst(antwoord, 'contact', 'invoice'), key=lambda f: str(f.get('entrydate')))
    print('entryid\tdatum\tomschrijving\tincl. btw\texcl. btw\trekening\tkostensoort\tkostenplaats\tbetaalstatus')
    for f in facturen[-6:]:
        e = call('entry/entry_info.php', {'entryid': f['entryid']})['entry']
        print('\t'.join(str(e.get(k)) for k in ('entryid', 'entrydate', 'entrydescription', 'totalvalue',
                                                 'totalvalueexclvat', 'accountnumber', 'costheadingid',
                                                 'costcenterid', 'paymentstatus')))


def uitgave(bestand, testmode=False):
    """Boekt een uitgave en zet het entryid in het bestand. Het bedrag komt als string uit het bestand (geen floats)."""
    u = databestand(bestand)
    if u.get('entryid') and not testmode:
        # Opnieuw boeken mag alleen als ik de vorige boeking in Acumulus heb verwijderd.
        oud = call('entry/entry_info.php', {'entryid': u['entryid']})['entry']
        if not oud.get('deleted'):
            raise SystemExit('%s is al geboekt als boekstuk %s. Verwijder dat eerst in Acumulus om opnieuw '
                             'te boeken.' % (bestand, u['entryid']))
        print('Boekstuk %s is verwijderd op %s; opnieuw boeken.' % (u['entryid'], oud['deleted']))
    expense = {k: u[k] for k in ('description', 'amountinclvat', 'vatrate', 'issuedate', 'costheading',
                                 'costcenter', 'accountnumber', 'paymentstatus')}
    # Optioneel btw-type van de factuur (1 nationaal, standaard; 3 btw verlegd binnen de EU; 4 buiten
    # de EU), zie expense_add. Bij verlegde btw (2 en 3) is het btw-nummer van de leverancier verplicht;
    # dat hoort in <supplier>, niet in <expense>.
    supplier = {'contactid': u['contactid'], 'overwriteifexists': 0}
    if 'vattype' in u:
        expense['vattype'] = u['vattype']
    if 'vatnumber' in u:
        supplier['vatnumber'] = u['vatnumber']
    if str(u.get('vattype')) in ('2', '3') and not u.get('vatnumber'):
        raise SystemExit('vattype %s (verlegde btw) vraagt het btw-nummer van de leverancier als "vatnumber" '
                         'in %s.' % (u['vattype'], bestand))
    # Zoals Acumulus het splitst: excl. btw afgerond op centen, btw is het verschil.
    # vatrate -1 is btw-vrijgesteld (zoals de ING-bankkosten): geen btw, excl. is incl.
    incl = Decimal(u['amountinclvat'])
    tarief = Decimal(u['vatrate'])
    if tarief == -1:
        excl, tariefnaam = incl, 'vrijgesteld'
    elif tarief < 0:
        raise SystemExit('Onbekend negatief btw-tarief %s in %s; alleen -1 (vrijgesteld) wordt ondersteund.'
                         % (u['vatrate'], bestand))
    else:
        excl, tariefnaam = (incl * 100 / (100 + tarief)).quantize(CENT, ROUND_HALF_UP), '%s%%' % u['vatrate']
    supplier['expense'] = expense
    antwoord = call('expenses/expense_add.php', {'supplier': supplier}, testmode=testmode)
    print('%s %s: %s\tincl. btw %s, excl. btw %s, btw %s (%s)'
          % (u['issuedate'], u['contactid'], u['description'], incl, excl, incl - excl, tariefnaam))
    if testmode:
        print('Testmode: Acumulus accepteerde de uitgave, er is niets geboekt.')
        return
    entryid = (antwoord.get('expense') or {}).get('entryid')
    if not entryid:
        raise SystemExit('Acumulus gaf geen entryid terug; kijk in Acumulus of de uitgave is geboekt.')
    u['entryid'] = int(entryid)
    with open(bestand, 'w') as uit:
        json.dump(u, uit, indent=2, ensure_ascii=False)
        uit.write('\n')
    print('Geboekt als boekstuk (entryid) %s; entryid staat in %s' % (entryid, bestand))


if __name__ == '__main__':
    args = sys.argv[1:]
    if args[:1] == ['--administratie']:
        if args[1:2] == [] or args[1] not in ADMINISTRATIES:
            raise SystemExit('Kies een administratie: %s' % ', '.join(ADMINISTRATIES))
        administratie, args = args[1], args[2:]
    if args[:1] == ['klanten'] and len(args) == 2:
        klanten(args[1])
    elif args == ['sjablonen']:
        sjablonen()
    elif args == ['kostenplaatsen']:
        kostenplaatsen()
    elif args == ['kostensoorten']:
        kostensoorten()
    elif args == ['rekeningen']:
        rekeningen()
    elif args == ['openstaand']:
        openstaand()
    elif args == ['producten']:
        producten()
    elif args[:1] == ['product'] and len(args) in (4, 5) and args[4:] in ([], ['--test']):
        product(args[1], args[2], args[3], args[4:] == ['--test'])
    elif args[:1] == ['relatie'] and len(args) >= 2:
        opties, rest, i = {}, args[2:], 0
        while i < len(rest):
            if rest[i] in ('--test', '--btw-vrijgesteld') and rest[i] not in opties:
                opties[rest[i]], i = True, i + 1
            elif rest[i] in ('--bedrijf', '--email', '--telefoon') and i + 1 < len(rest) and rest[i][2:] not in opties:
                opties[rest[i][2:]], i = rest[i + 1], i + 2
            else:
                raise SystemExit(__doc__)
        relatie(args[1], opties.get('bedrijf'), opties.get('email'), opties.get('telefoon'),
                opties.get('--btw-vrijgesteld', False), opties.get('--test', False))
    elif args[:1] == ['leverancier'] and len(args) in (2, 3) and args[2:] in ([], ['--test']):
        leverancier(args[1], args[2:] == ['--test'])
    elif args[:1] == ['email'] and len(args) in (3, 4) and args[3:] in ([], ['--test']):
        email(args[1], args[2], args[3:] == ['--test'])
    elif args[:1] == ['btwtype'] and len(args) in (3, 4) and args[3:] in ([], ['--test']):
        btwtype(args[1], args[2], args[3:] == ['--test'])
    elif args[:1] == ['factuur'] and len(args) in (2, 3) and args[2:] in ([], ['--test']):
        factuur(args[1], args[2:] == ['--test'])
    elif args[:1] == ['pdf'] and len(args) == 2:
        pdf(args[1])
    elif args[:1] == ['ontvangen'] and len(args) == 2:
        ontvangen(args[1])
    elif args[:1] == ['uitgave'] and len(args) in (2, 3) and args[2:] in ([], ['--test']):
        uitgave(args[1], args[2:] == ['--test'])
    else:
        raise SystemExit(__doc__)
