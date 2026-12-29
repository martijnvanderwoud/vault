---
description: MemBirds, het platform van White Sun Qigong (Franca) voor bestellingen en betaalpagina's - de MCP-koppeling, het aparte beheerdersaccount voor Claude en hoe dat Franca's eigen koppeling niet raakt
tags: [werk, administratie, white-sun, membirds, mcp]
---

# MemBirds

Franca verkoopt via MemBirds (lessen, cursussen, abonnementen). Betalingen lopen via Mollie; in
Acumulus staan de facturen voor MemBirds-bestellingen op rekening Mollie (227282). Zie
[[acumulus]] en [[betalingen-white-sun]].

MemBirds maakt bij elke betaalde bestelling zelf een factuur (en een creditfactuur bij een
terugbetaling), maar daar doe ik niets mee. Ik maak in Acumulus **één eigen factuur per
MemBirds-bestelling** (besluit 2026-11-23). Uitgangspunt is dus de bestelling, niet de
MemBirds-factuur. Documentatie facturen: https://docs.membirds.com/nl/shop/invoices.

## Bron van de bestellingen (besluit 2026-11-23)

- De REST API van MemBirds is alleen voor intern gebruik en heeft geen beschreven endpoints, dus
  daar bouwen we niet op (geen `membirds.py` op de API).
- Voorkeursroute: een **export van de bestellingen** (Shop → Bestellingen → Export, CSV) naar
  `~/Downloads`, die een script leest, zoals `knab.py` het Knab-overzicht leest. Opties in het
  exportvenster: periode (maximaal 12 maanden), "Elk product op nieuwe regel", filters (zoals
  Betaald). Een export bevat persoonsgegevens, blijft 6 dagen staan en is zichtbaar voor alle
  beheerders: na gebruik verwijderen. Zie https://docs.membirds.com/nl/shop/orders#exporteren.
- De kolommen van de export zijn nog niet bekend; het script volgt na een echt bestand.

## MCP-koppeling

Documentatie: https://docs.membirds.com/nl/get-started/mcp.

- Adres `https://mcp.membirds.com/mcp`, inloggen met OAuth met een persoonlijk
  MemBirds-beheerdersaccount. Geen API-sleutel.
- De koppeling hoort bij één MemBirds-gebruiker: hij ziet alle actieve sites waar die beheerder
  is, met de rechten van zijn rol per site.
- Kan bestellingen, facturen, abonnementen, leden en meer lezen, en ook aanmaken, wijzigen en
  verwijderen. De docs geven geen lijst met tools.
- Limiet: 120 verzoeken per minuut, 3000 per uur, per beheerder.

## Apart account voor Claude (besluit 2026-11-23)

Tot nu toe logde ik in MemBirds in met Franca's account. Franca heeft vanuit haar eigen
Claude-account ook een MemBirds-koppeling. Wat er gebeurt als dezelfde MemBirds-gebruiker vanuit
twee Claude-accounts koppelt, staat niet in de docs. Daarom koppel ik met een **eigen
beheerdersaccount** op haar site, rol **Financieel manager** (bestellingen, facturen,
abonnementen, termijnen, leden; geen content, instellingen of beheerders). Rollen:
https://docs.membirds.com/nl/settings/admin-users.

Stand van zaken:

- [x] Apart beheerdersaccount voor Claude werkt (inloggen lukte). De rol is niet gecontroleerd; bedoeld is Financieel manager.
- [x] Koppeling toegevoegd in Claude Code, niet in claude.ai (2026-11-23; de knop voor een eigen
  connector ontbrak in de desktop-app): `claude mcp add --transport http --scope user membirds
  https://mcp.membirds.com/mcp`. Staat dus alleen in Claude Code op deze Mac.
- [x] Ingelogd via `/mcp` (2026-11-23). `list_sites` geeft alleen White Sun Qigong
  (site_id `23e73fa9a497a59311634fffbac1e14f`, academy.whitesunqigong.nl).
- Tools: alleen `list_sites`, `search_tools`, `execute_tools` en wat uploads en screenshots zijn
  direct beschikbaar. Alle andere tools (ook schrijvende, zoals `send_invoice`,
  `update_site_settings`, `delete_checkout`) lopen via de ene tool `execute_tools`. Een
  permissieregel per tool in settings is dus niet mogelijk. Leestools voor ons doel:
  `list_orders`, `get_order`, `list_invoices`, `get_invoice`, `download_invoice` (alle
  `readOnlyHint`).
- [x] In Claude Code gecontroleerd dat de koppeling er is en welke tools hij heeft
- [x] Vraagregel (`ask`) op `mcp__membirds__execute_tools` in `.claude/settings.json`, zodat elke
  aanroep eerst langskomt (2026-11-23). De MCP is optioneel; de bron voor facturen is de export.
- [x] Skill `membirds-facturen` geschreven (2026-11-23).
- [ ] Werkwijze voor een creditfactuur vastleggen (nu maakt Martijn die zelf in Acumulus)

## Werkwijze facturen voor bestellingen

1. Martijn exporteert de bestellingen (CSV, "Elk product op nieuwe regel" aan) naar `~/Downloads`.
2. `membirds.py <csv>` toont per bestelling relatie (op lidnummer), Acumulus-product en bedragen;
   met `--schrijf` komt er per bestelling een bestand in `data/facturen/white-sun/`. Koppelingen
   staan in `data/membirds-white-sun.json`. Bestellingen met korting, terugboeking, btw verlegd,
   onbekend lid of onbekend product zet het script niet klaar, en ook niet bij een andere status dan `completed` of `pending`. Pending krijgt gewoon een factuur: dat is meestal
   een incasso die nog loopt (besluit 2026-11-29). Bij mislukt en dergelijke: waarschuwen.
   Een termijn van een standaard product (bijv. "Rooted to Rise - winter edition (2/2)", in twee
   gelijke termijnen) is het standaard product met `"aantal": "0.5"` in de koppeling.
   Een bestelling met bedrijfsnaam gaat naar een zakelijke relatie (besluit 2026-12-06): maak die
   aan met `acumulus.py relatie "<voornaam achternaam>" --bedrijf "<bedrijfsnaam>" --email <adres>`
   (btw-type zakelijk; `--btw-vrijgesteld` voor bijv. een huisarts), ook als dezelfde persoon al
   een particuliere relatie heeft. De koppeling van het lid krijgt `"bedrijf": "<bedrijfsnaam>"`;
   het script zet de bestelling alleen klaar als de bedrijfsnaam in de export daaraan gelijk is.
   Een bestelling die al een factuurbestand met factuurnummer heeft (op bestelnummer, ongeacht de
   datum) slaat het script over en meldt het; een bestand zonder factuurnummer laat het stoppen.
   Een export die overlapt met een eerdere kan dus gewoon opnieuw door het script.
3. Controle met `acumulus.py --administratie white-sun factuur <bestand> --test`, na akkoord
   zonder `--test`.
- Factuurdatum: altijd vandaag, zodat factuurnummers in Acumulus op volgorde blijven.
- Beschrijving: "Membirds bestelling <bestelnummer>" (het bestelnummer, niet het factuurnummer
  van MemBirds). Rekening Mollie (227282), niet betaald: de factuur wordt pas betaald als de
  Mollie-uitbetaling is verwerkt.
- Terugbetaling: creditfactuur (werkwijze nog niet vastgelegd).

## Logboek

- 2026-11-23: bestellingen MB2026-00000150, 151 en 152 (20-11-2026) verwerkt: facturen 20260320
  (Brenda Ott, 42,30), 20260321 (Cynthia van Zelm, 54,00) en 20260322 (Lucinda Heikamp, 42,30).
  Eerder, zonder script: bestellingen 144 t/m 149.
- 2026-11-29: bestellingen MB2026-00000153 en 154 (27 en 29-11-2026) verwerkt: facturen 20260329
  (Vera Maas, 115,00, 5-rittenkaart 90 min) en 20260330 (Sanne Heijneman, 148,50, Rooted to Rise
  - winter edition × 0,5, termijn 2/2, status pending). Nieuwe koppelingen: leden 25 en 45,
  producten 5-rittenkaart 90 min en Rooted to Rise (2/2). E-mailadres van Vera Maas in Acumulus
  gezet (nieuw commando `acumulus.py email`); Acumulus zette daarbij haar standaard factuurtype op
  gewone factuur. Termijn 1/2 van Sanne Heijneman zat niet in deze export.
- 2026-12-06: bestellingen MB2026-00000155 t/m 160 (03 t/m 06-12-2026) verwerkt: facturen
  20260334 (Fleur van der Starren, 42,30), 20260335 (Jet Kamphorst, 54,00), 20260336 (Michel
  Gauthier, 54,00), 20260337 (Sylvia Peters, 54,00), 20260338 (Rike Tollenaar, 54,00) en 20260339
  (Huisarts en Ouderenzorg, Brenda Ott, 67,00, EHBO Wiel). Nieuwe koppelingen: leden 7, 8, 18, 26,
  31 en 51, product EHBO Wiel. Bestelling 156 had een bedrijfsnaam (tweede account van Brenda Ott):
  nieuwe zakelijke relatie 11189186, btw-vrijgesteld (huisarts), naast haar particuliere relatie
  10411520. Scripts uitgebreid: `relatie --bedrijf`, `btwtype`, bedrijfsnaam in de koppeling, en
  `membirds.py` slaat al gefactureerde bestellingen over.
- 2026-12-13: bestelling MB2026-00000161 (08-12-2026) verwerkt: factuur 20260341 (Monique Wieman,
  95,00, 5-rittenkaart 60 min). Nieuwe koppelingen: lid 52 (relatie 11077459), product
  5-rittenkaart 60 min. E-mailadres van Monique Wieman in Acumulus gezet; Acumulus zette daarbij
  haar standaard factuurtype op gewone factuur. Niets overgeslagen.
- 2026-12-20: bestellingen MB2026-00000162 t/m 164 (15 en 20-12-2026) verwerkt: facturen 20260343
  (Nelette Brouwer - van den Akker, 42,30), 20260344 (Brenda Ott, 42,30) en 20260345 (Lucinda
  Heikamp, 42,30), alle Jaartraject 60 min. Nieuwe koppeling: lid 39 (relatie 10863970). Niets
  overgeslagen.
- 2026-12-29: bestellingen MB2026-00000165 t/m 173 en 175 (21 t/m 25-12-2026) verwerkt, alle De
  twaalf heilige nachten, 22,00: facturen 20260349 (Roos Maas), 20260350 (Lieke Ypma), 20260351
  (Marjan de Bruijn), 20260352 (Yvon van Logchem), 20260353 (Kitty Zeegers), 20260354 (Diny Post),
  20260355 (Karen van de Bunt), 20260356 (Hanneke Veugelers), 20260357 (Fleur van der Starren) en
  20260358 (Annemarieke Veldhorst). Nieuw product De twaalf heilige nachten; nieuwe koppelingen voor
  lid 11, 23, 34, 49, 53, 54, 55, 56 en 57. Nieuwe relaties Roos Maas (11216092), Yvon van Logchem
  (11216093) en Karen van de Bunt (11216094). E-mailadres gezet bij Lieke Ypma, Marjan de Bruijn,
  Diny Post en Annemarieke Veldhorst (standaard factuurtype daarbij op gewone factuur).
  Overgeslagen: MB2026-00000174 (Kitty Zeegers, status expired, mislukte tweede poging naast 169).
  Per ongeluk aangemaakt: lege relatie "--help" (11216091) door `acumulus.py relatie --help`; aan
  Martijn gemeld.
