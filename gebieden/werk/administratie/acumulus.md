---
description: Acumulus (SIEL), het boekhoud- en factuurprogramma van mij en van White Sun Qigong (Franca) - de API, de API-gebruikers en het script waarmee Claude verkoopfacturen als concept aanmaakt, de PDF ophaalt en uitgaven boekt
tags: [werk, facturatie, administratie, acumulus]
---

# Acumulus

Mijn verkoopfacturen maak ik in Acumulus (van SIEL; ik schrijf het zelf vaak als "Accumulus").
Ik verstuur nooit facturen vanuit Acumulus: ik download de PDF, zet die in de verkoopmap op
Google Drive (zie [[facturen-archief]]) en stuur hem als bijlage in een mail die ik zelf opstel.

Franca heeft een eigen Acumulus voor White Sun Qigong, waarin ik beheerrechten heb. Daarin boek
ik haar inkoopfacturen, ook de facturen die ik haar zelf stuur (zoals [[ziggo-doorbelasting]] en [[vodafone-doorbelasting]]).

## API

Documentatie: https://www.siel.nl/acumulus/API/. Elke aanroep is een POST naar
`https://api.sielsystems.nl/acumulus/stable/<pad>.php` met één formulierveld `xmlstring`: een
`<myxml>`-bericht met een `<contract>`-blok (contractcode, gebruikersnaam, wachtwoord). Antwoord
in JSON met `<format>json</format>`. Met `<testmode>1</testmode>` controleert Acumulus de invoer
zonder iets te veranderen.

Valkuilen:

- Bij `invoice_add` hoort `<invoice>` **binnen** `<customer>`, niet ernaast.
- Een factuur met `concept=1` geeft alleen een `conceptid` terug, geen nummer of token. Na het
  definitief maken: `invoice_concept_info` (geeft `entryid`) en dan `entry_info` (geeft
  `invoicenumber` en `token`). Met de token haal je de PDF op via `invoice_get_pdf.php`, zonder
  inloggen.
- Bij een concept (`concept=1`) bewaart Acumulus de meegestuurde `paymentstatus` niet: na het
  definitief maken stond hij leeg (gezien bij de Vodafone-facturen van 29-11-2026). Zet hem bij
  het nakijken zelf op niet betaald.
- Een bestaand concept aanpassen kan niet via de API. Fout in een concept: ik verwijder het en
  het wordt opnieuw aangemaakt.
- Uitgaven (inkoopfacturen) gaan via `expenses/expense_add.php`. Ook daar hoort `<expense>`
  **binnen** `<supplier>`; staat het ernaast, dan krijg je een misleidende HTTP 400 "Ongeldige
  numerieke waarde voor accountnumber". Een uitgave heeft geen concept: hij is meteen definitief.
  Er is geen veld voor het factuurnummer van de leverancier en geen bijlage-upload (de PDF gaat
  naar Drive, zie [[facturen-archief]]).
- Een uitgave van buiten de EU (zoals Anthropic, PBC, btw "verlegd" maar geen intracommunautaire
  levering) boek je met `vattype` 4 en `vatrate` 0 in `<expense>`. Acumulus zet dan
  `foreignnoneu` op 1 (rubriek 4a van de aangifte) en plakt zelf " - Levering van buiten EU"
  achter de omschrijving. `vattype` 3 is voor intracommunautair (binnen de EU) en vraagt het
  btw-nummer van de leverancier, in `<supplier><vatnumber>` (niet in `<expense>`); in het
  databestand als `"vatnumber"`, met `"vatrate": 0`. Acumulus zet dan `foreigneu` op 1 en plakt
  " - Levering uit EU door <btw-nummer>" achter de omschrijving (zo staan de Google
  Workspace-boekingen van White Sun). Anthropic factureert sinds december 2026 vanuit Ierland
  (Anthropic Ireland, Limited, `IE4276970QH`): dat is `vattype` 3, ook bij mij (boekstuk 63917824). `uitgave <json> --test` controleert in testmode. Getest op 01-12-2026 (boekstuk 63691653): Martijn zag hem in
  het btw-overzicht van Acumulus onder rubriek 4a.
- Gemengde kosten (kostensoorten als Cursussen/seminars/studiereizen en representatie): in de
  webinterface heet het vinkje "Gemengde kosten automatisch corrigeren". In `expense_add` is dat
  `disablelimiteddeduction`, en dat staat **standaard aan** (0 = beperkte aftrek actief). Acumulus
  boekt dan 20% van het bedrag als privé-onttrekking: Long White Cloud Qigong (boekstuk 62421879)
  staat op €172,06 incl. en €137,65 excl., met €34,41 privé. Dat is iets anders dan
  `privatepercentage` (veld "Percentage privé", standaard 0). Het script stuurt geen van beide
  mee, dus de standaard geldt. Volgens de API-documentatie mag `disablelimiteddeduction` 1 alleen
  bij 100% zakelijke kosten. Nog niet via de API gezien (bron: API-documentatie, 02-12-2026):
  controleer na de eerste boeking met `ontvangen` dat excl. 80% van incl. is.
- `contacts/contact_invoices_incoming.php` (ontvangen facturen per relatie) verwisselt
  `costcenterid` en `costheadingid`. De juiste waarden staan in `entry_info`.
- Inactieve relaties komen gewoon mee in `contacts_list` (`contactstatus` 0). Neem de actieve.
- `contacts/contact_manage.php`: de velden horen **binnen** `<contact>`. Staan ze ernaast, dan
  maakt Acumulus een lege relatie aan, en dat gebeurt ook in testmode (die negeert dit endpoint).
  Een update met `contactid` wist elk veld dat je niet meestuurt, en gaat alleen door met
  `overwriteifexists` 1. Haal de relatie dus eerst op met `contacts/contact_get.php` en stuur alles
  terug. Ook een update in testmode wordt echt uitgevoerd (29-11-2026, het e-mailadres van Vera
  Maas; het antwoord was `updated`, niet `testmode`). Een niet ingesteld standaard factuurtype
  (`contactvattype` 0) zet Acumulus bij een update op 1 (gewone factuur).
  Een leverancier is `contacttype` 2 (crediteur; 1 is debiteur, 3 relatie en de standaard),
  `contactvattypeid` 2 is zakelijk. `contactcountrycode` is volgens de documentatie "alleen voor
  de EU" en wordt bij een onbekende code stil NL; US werkte op 02-12-2026 wel (Holden QiGong).
- Een nieuwe klant via `invoice_add` zonder `contactid` en zonder e-mail geeft HTTP 400
  "Ongeldige relatie". Maak de relatie eerst aan met `contact_manage`.
- Een factuurregel kan niet naar een standaard product (`picklist_products`) verwijzen; neem
  omschrijving, prijs exclusief btw (vier decimalen) en btw over.
- Bij `invoice_add` rondt Acumulus het aantal (`quantity`) af op **twee decimalen**, ook al
  stuurt het script het ongewijzigd mee. In de webinterface kunnen er wel meer decimalen in. Op
  29-11-2026 werd 2/7 (0,28571) afgerond tot 0,29, en dan staat een Seizoensreeks van 112,00 op
  32,48 in plaats van 32,00. De `--test` van het script rekent met het onafgeronde aantal en ziet
  dit niet. Gebruik daarom geen breuk als aantal, maar een heel aantal tegen een prijs per stuk
  (bijv. 2 × 16,00 incl. btw = 2 × 13,2231 excl.). Een aantal met hoogstens twee decimalen,
  zoals 0,5 voor een termijn van een betaling in twee gelijke delen, gaat wel goed (factuur
  20260330, 29-11-2026).
- `acumulus.py` heeft geen `--help`: bij `relatie` wordt `--help` gelezen als naam en maakt het
  script echt een relatie "--help" aan (29-12-2026, contactid 11216091, White Sun). Lees de opties
  in de code van `scripts/acumulus.py`, en draai `relatie` alleen met `--test` om iets uit te
  proberen.

## API-gebruikers

Per administratie een aparte gebruiker voor Claude, met de rol **API gebruiker**. Gegevens in
`~/vault/.env` (namen in `.env.example`):

- **The Crimson Cricket**: sinds 17-11-2026, `ACUMULUS_*`.
- **White Sun Qigong**: `ACUMULUS_WHITESUN_*`. Maak ik zelf aan in Franca's Acumulus.

Fouten en waarschuwingen mailt Acumulus naar het adres in `..._EMAILONERROR`.

De rollen zijn anders dan je zou denken: een **API invoerder** mag minder dan een API gebruiker.
Een invoerder mag facturen toevoegen, maar geen klanten opzoeken (`contacts_list`) en geen
boekingen lezen (`entry_info`). Zonder dat laatste lukt het ophalen van de PDF na een concept niet.
Een API beheerder mag alles.

## Script

`scripts/acumulus.py`. Standaard werkt het op The Crimson Cricket; met `--administratie
white-sun` vóór het commando op White Sun Qigong. Een databestand voor White Sun heeft
`"administratie": "white-sun"`, en `factuur` en `uitgave` weigeren een bestand van de andere
administratie. `pdf` kan alleen voor The Crimson Cricket.

- `klanten <zoekterm>` (met actief/inactief), `sjablonen`, `kostenplaatsen`, `kostensoorten`,
  `rekeningen`: opzoeken van de vaste id's. Het veld `accountnumber` in een uitgave is de
  `accountid` uit `rekeningen`, niet het rekeningnummer.
- `openstaand`: onbetaalde verkoop- en inkoopfacturen. `producten`: de actieve standaard
  producten met prijs excl. (vier decimalen) en incl. btw. `product <omschrijving> <prijs excl.>
  <btw%> [--test]`: een standaard product aanmaken via `products/product_manage.php`; weigert een
  omschrijving die al bestaat en vergelijkt daarna prijs en btw in de productlijst. Of dat endpoint
  de testmode respecteert is niet bekend, dus `--test` stuurt niets. `relatie <naam> [--bedrijf
  <bedrijfsnaam> [--btw-vrijgesteld]] [--email <adres>] [--telefoon <nummer>] [--test]`: een klant
  aanmaken met de naam als contactpersoon en zonder aanhef (voor White Sun, zie
  [[betalingen-white-sun]] en [[membirds]]). Zonder `--bedrijf` particulier (btw-type 1); met
  `--bedrijf` de bedrijfsnaam als naam (`contactname1`, zoals bij Stichting Woonin) en btw-type 2
  (zakelijk), of 1 met `--btw-vrijgesteld` (bijv. een huisarts). Vergelijkt de relatie na het
  aanmaken met wat er verstuurd is; `--test` stuurt niets. `email <contactid> <adres> [--test]`:
  een e-mailadres zetten bij een relatie die er nog geen heeft. `btwtype <contactid> <1|2>
  [--test]`: het btw-type (`contactvattypeid`) van een relatie wijzigen. Beide halen de relatie op,
  sturen alles terug met alleen dat veld gewijzigd en vergelijken daarna de rest; `--test` stuurt
  niets (zie de valkuil bij `contact_manage`).
- `leverancier <json> [--test]`: maakt een zakelijke leverancier (crediteur) aan uit
  `data/relaties/[white-sun/]<Leverancier>.json`, met `contactname1`, `contactaddress1`,
  `contactpostalcode`, `contactcity`, `contactcountrycode`, `contactcountry` en optioneel
  `contactaddress2`, `contactemail` en `contactvatnumber`. Weigert als de naam al bestaat, zet het
  `contactid` in het bestand en vergelijkt daarna de relatie in Acumulus met het bestand.
  `--test` stuurt niets.
- `factuur <json> [--test]`: maakt een conceptfactuur uit een bestand in `data/facturen/`, met
  betaalstatus niet betaald (tenzij het bestand `"paymentstatus": 2` heeft; bij een concept
  bewaart Acumulus die niet, zie de valkuilen), en
  toont de regels en de totalen (btw per regel afgerond, zoals Acumulus dat doet). Met `--test`
  verandert er niets. Met `"concept": 0` maakt het de factuur meteen definitief en zet het
  factuurnummer en entryid in het bestand; `"accountnumber"` kiest de rekening.
- `pdf <conceptid>`: na het definitief maken nummer en token opzoeken en de PDF opslaan als
  `verkoop/<jaar>/Factuur_<nummer>.pdf`. Controleert dat het echt een PDF is en overschrijft
  geen bestaand bestand. Maakt de jaarmap aan als die er nog niet is (bij de eerste factuur van
  een jaar); ontbreekt de verkoopmap zelf, dan faalt het.
- `ontvangen <contactid>`: de laatste ontvangen facturen van een leverancier, met omschrijving,
  rekening, kostensoort en kostenplaats. Het voorbeeld voor een nieuwe boeking.
- `uitgave <json>`: boekt een uitgave uit `data/uitgaven/<Leverancier>-<factuurnummer>.json`
  (White Sun: `data/uitgaven/white-sun/`; zelfde naam als de PDF in het archief) en zet het `entryid` in het bestand. Staat er al een
  `entryid` in, dan boekt het alleen opnieuw als ik dat boekstuk in Acumulus heb verwijderd (zo
  corrigeer ik een boeking: verwijderen, databestand aanpassen, opnieuw boeken). Geen testmode:
  ik kijk de boeking zelf na in Acumulus.

## Vaste id's The Crimson Cricket

| Wat | Id |
|---|---|
| Klant Arbeidskracht Personeelsdiensten B.V. | contactid 2318938 |
| Klant Construct Bedrijfspsychologie | contactid 154430 |
| Klant Afke Hennus Coacht | contactid 6334913 |
| Sjabloon Standaard / UK | 2982 / 134714 |
| Kostenplaats Hosting / Consultancy / Contracting / Web Development / Algemeen | 9418 / 104381 / 9419 / 9421 / 9410 |
| Leverancier Ziggo B.V. (actief) | contactid 10445127 |
| Rekening NL79 INGB 0005 0608 34 / ING Businesscard | accountnumber 13039 / 25072 |
| Kostensoort Telefoon en internet | costheading 6 |
| Kostensoort SaaS diensten (LogMyTime, Google Workspace) | costheading 43 |
| Leverancier LogMyTime (actief) | contactid 2555352 |
| Leverancier Anthropic, PBC (VS, tot en met november 2026) | contactid 10711322 |
| Leverancier Anthropic Ireland, Limited (actief, sinds december 2026) | contactid 11218312 |
| Leverancier ING (actief) | contactid 180172 |
| Kostensoort Bankkosten (ING), btw vrijgesteld: `"vatrate": -1` | costheading 19 |

## Vaste id's White Sun Qigong

Aanvullen bij nieuwe leveranciers (`--administratie white-sun` met `klanten`, `kostensoorten`,
`kostenplaatsen` en `rekeningen`). Dezelfde id kan per administratie een andere kostensoort zijn:
sommige kostensoorten krijgen hun naam in Acumulus zelf (43 is SaaS diensten bij The Crimson
Cricket en Betaaldiensten bij White Sun). Neem de naam dus altijd uit de tabel van de eigen
administratie.

| Wat | Id |
|---|---|
| Leverancier The Crimson Cricket Internet Services (actief) | contactid 141521 |
| Kostenplaats Algemeen (de enige) | costcenter 10213 |
| Rekening Knab (NL11 KNAB …) | accountnumber 227201 |
| Kostensoort Telefoon en internet | costheading 6 |
| Kostensoort Huisvesting (Karbonkel) | costheading 5 |
| Kostensoort Software As A Service (Google Workspace) | costheading 42 |
| Kostensoort Betaaldiensten (Mollie) | costheading 43 |
| Rekening Mollie | accountnumber 227282 |
| Rekening Creditcard | accountnumber 227929 |
| Leverancier Anthropic Ireland, Limited (actief) | contactid 11150342 |
| Kostensoort Cursussen/seminars/studiereizen (gemengde kosten) | costheading 15 |
| Leverancier Long White Cloud Qigong (Nieuw-Zeeland) | contactid 9619050 |
| Leverancier Holden QiGong (VS) | contactid 11184366 |
| Leverancier Centrum voor Zijn (actief) | contactid 10256728 |
| Leverancier MemBirds B.V. (actief) | contactid 10529355 |
| Sjabloon White Sun Qigong | 133249 |

Gebruikt door de skills `hostingfactuur-flow` (zie [[hosting-transip]]), `hostingfactuur-vast` (zie [[hostingklanten]]), `urenfactuur`, `inkoopfactuur`, `doorbelasting` en `betalingen-white-sun`.
