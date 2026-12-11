---
name: hostingfactuur-vast
description: Maakt de maandelijkse hostingfactuur met vaste bedragen voor Construct Bedrijfspsychologie (Beroepenzoeker, Jeroen Meliëzer) en Afke Hennus Coacht (WordPress, domein, Google Workspace) - neemt de tarieven uit hostingklanten, zet de factuur als concept in Acumulus (december in halve maanden), haalt na mijn akkoord de PDF op naar Google Drive en zet de mail als concept in Gmail. Gebruik deze skill zodra ik vraag om de hostingfactuur voor Construct, Jeroen, de Beroepenzoeker, Afke of Afke Hennus te maken, of een gepauzeerde hostingfactuur voor een van hen af te maken, ook als ik het woord skill niet gebruik. Niet voor de hostingfactuur van FLOW (dat is hostingfactuur-flow), niet voor de urenfactuur en niet voor het doorrekenen van een prijsverhoging.
allowed-tools: Bash(/usr/bin/python3 -I ~/vault/scripts/acumulus.py*), Bash(ls*), Bash(cp*), Bash(shasum*), Read, Write, mcp__claude_ai_Gmail__search_threads, mcp__claude_ai_Gmail__get_thread, mcp__claude_ai_Gmail__create_draft
---

# Hostingfactuur met vaste bedragen (Construct, Afke Hennus)

Draai vanuit `~/vault`. Achtergrond: [[hostingklanten]] (tarieven, prijsgeschiedenis, adressen,
contactpersonen), [[acumulus]] (API, script, vaste id's), [[facturen-archief]] (waar de PDF's
staan).

Uitgangspunt: voer alleen uit wat hieronder als regel staat. Een situatie zonder regel leg je aan
mij voor met wat je ziet. Ga nooit om een fout van het script heen.

## Regels

- **Bedragen neem je letterlijk over** uit de tarieftabellen in [[hostingklanten]]. Totalen en btw
  komen uit de uitvoer van `acumulus.py factuur`. Reken nooit zelf.
- **Alleen concepten.** Het script maakt in Acumulus alleen concepten. Ik kijk ze na en maak ze
  zelf definitief. Ook de mail is een concept: ik verstuur hem zelf.
- **Lees `.env` niet.** Het script leest de inloggegevens zelf.
- Gaat er iets mis in een concept, dan pas je het databestand aan en verwijder ik het oude
  concept. Daarna maak je een nieuw concept. Een concept aanpassen kan niet via de API.
- Elke klant krijgt een eigen factuur. Vraag ik om "de hostingfacturen", doe dan beide klanten,
  na elkaar door dezelfde stappen.

## Klanten

| | Construct | Afke |
|---|---|---|
| Acumulus-klant | Construct Bedrijfspsychologie, contactid 154430 | Afke Hennus Coacht, contactid 6334913 |
| Bestandsnaam | `<JJJJ-MM>-hosting-construct.json` | `<JJJJ-MM>-hosting-afke.json` |
| Mail aan | `info@cbpsy.com` | `info@afkehennus.nl` |
| Aanhef | Beste Jeroen, | Beste Afke, |
| Producten (volgorde) | `Beroepenzoeker` | `WordPress - www.afkehennus.nl`, `Domeinregistratie NL`, `Google Workspace - afkehennus.nl` |

Sjabloon Standaard (2982), kostenplaats Hosting (9418), btw 21%.

## 1. Maand bepalen

De factuur gaat achteraf, rond de 10e van de volgende maand. Noem ik geen maand, neem dan de
vorige maand.

Controleer dat de maand nog niet is gefactureerd:

- `data/facturen/<JJJJ-MM>-hosting-<klant>.json` bestaat nog niet. Bestaat het wel, ga dan verder
  bij `Hervatten`.
- In de verzonden mail aan de klant staat nog geen "hosting - <maand> <jaar>" (`search_threads`
  met `in:sent to:<adres>`).

## 2. Regels bepalen

Zoek in [[hostingklanten]] per product het tarief dat in die maand geldt. Een kolom "2026" geldt
vanaf 15 december 2026, dus voor januari t/m november 2027 en de tweede helft van december 2026.

- **Januari t/m november**: per product één regel met aantal 1 tegen het geldende tarief.
- **December**: per product waarvan het tarief op 15 december wijzigt, twee regels met aantal 0,5:
  `<product> - 01-12 t/m 14-12` tegen het oude tarief en `<product> - 15-12 t/m 31-12` tegen het
  nieuwe. Wijzigt het tarief niet (bij Afke meestal Google Workspace), dan één regel met aantal 1.
  Voorbeelden: factuur 20260002 (Construct) en 20260003 (Afke), december 2025.

Vergelijk de regels met de vorige factuur aan deze klant (het databestand van vorige maand in
`data/facturen/`, anders de PDF van de vorige verzonden mail in `verkoop/<JJJJ>/`). Een ander
tarief dan vorige maand mag alleen door een prijsverhoging per 15 december die in de tabel staat.
Wijkt het op een andere manier af, of mist er een tarief in de tabel (een nieuw jaar zonder
kolom, bijvoorbeeld omdat de prijsverhoging nog niet is doorgerekend): leg het voor en stop.

Google Workspace van Afke berekent Google 1 op 1 door, los van TransIP. Staat er een prijswijziging
van Google in de mail (zie [[hostingklanten]]) die nog niet in de tabel staat, leg dat dan voor.

## 3. Databestand schrijven

Schrijf `data/facturen/<JJJJ-MM>-hosting-<klant>.json`, zoals
`data/facturen/2026-11-hosting-construct.json`:

```json
{
  "contactid": 154430,
  "template": 2982,
  "costcenter": 9418,
  "description": "Hosting - <maand> <jaar>",
  "regels": [
    {"product": "Beroepenzoeker", "unitprice": "46.14", "vatrate": 21, "quantity": 1}
  ]
}
```

De maand voluit en in kleine letters ("november 2026"). `unitprice` als string met een punt,
`quantity` als getal (`1`, of `0.5` in december). Geen `issuedate`: Acumulus neemt dan vandaag.

## 4. Testen en concept maken

```bash
/usr/bin/python3 -I ~/vault/scripts/acumulus.py factuur data/facturen/<JJJJ-MM>-hosting-<klant>.json --test
```

Geen fouten of waarschuwingen? Maak dan het concept aan:

```bash
/usr/bin/python3 -I ~/vault/scripts/acumulus.py factuur data/facturen/<JJJJ-MM>-hosting-<klant>.json
```

Het script zet het `conceptid` niet zelf in het bestand. Zet het als `"conceptid": <id>` in het
databestand, zodat je later kunt hervatten.

## 5. Stoppunt: ik kijk het concept na

Geef me de regels, de totalen uit de uitvoer, het conceptid en wat ik moet nakijken: klant,
titel, regels en bedragen, factuurdatum, sjabloon Standaard en kostenplaats Hosting. Noem het
totaal van de vorige factuur erbij, zodat ik een afwijking zie. Wacht tot ik zeg dat de factuur
definitief is.

## 6. PDF ophalen

```bash
/usr/bin/python3 -I ~/vault/scripts/acumulus.py pdf <conceptid>
```

Lees de opgeslagen PDF met de Read-tool en controleer dat klant, adres (zie [[hostingklanten]]),
titel, regels en totaal kloppen met het databestand en de uitvoer van stap 4. Zet
`"factuurnummer": "<nummer>"` en `"entryid": "<boekstuk>"` uit de uitvoer in het databestand.

## 7. Concept-mail

Maak met `create_draft` (claude.ai Gmail, zakelijk account) een concept:

- Aan: het adres uit de tabel `Klanten`
- Onderwerp: `Factuur <nummer> - hosting - <maand> <jaar>`
- Tekst Construct:

  ```
  Beste Jeroen,

  Bijgevoegd stuur ik je mijn factuur voor de hosting van de Beroepenzoeker in de maand <maand> <jaar>.

  Met vriendelijke groet,
  Martijn van der Woud
  The Crimson Cricket Internet Services
  ```

- Tekst Afke:

  ```
  Beste Afke,

  Bijgevoegd stuur ik je mijn factuur voor de hosting van de WordPress website en voor het Google Workspace abonnement op afkehennus.nl in de maand <maand> <jaar>.

  Met vriendelijke groet,
  Martijn van der Woud
  The Crimson Cricket Internet Services
  ```

  Stuur de tekst voor Afke als `htmlBody`, met `afkehennus.nl` als link
  `<a href="https://www.afkehennus.nl">afkehennus.nl</a>` en de alinea's als `<p>` (de regels van
  de groet gescheiden door `<br>`). Geef in `body` de platte tekst mee met
  `afkehennus.nl (https://www.afkehennus.nl)`.

De PDF gaat mee als bijlage via een bestandsreferentie naar een kopie in je scratchpad (een pad
in `~/Mijn Drive` wordt geweigerd), zie [[gmail-concept-met-bijlage]]:

```bash
cp ~/"Mijn Drive/crimsoncricket-documents/verkoop/<JJJJ>/Factuur_<nummer>.pdf" <scratchpad>/
shasum -a 256 <scratchpad>/Factuur_<nummer>.pdf
```

Bijlage in `create_draft`: `content` `sha256:<hash>:<volledig pad in de scratchpad>`, `filename`
`Factuur_<nummer>.pdf`, `mimeType` `application/pdf`. Lukt de bijlage niet, maak het concept dan
zonder en zeg me dat ik de PDF zelf moet bijvoegen, met het volledige pad.

## Hervatten

Bestaat het databestand al:

- **Geen `conceptid`**: ga verder bij stap 4.
- **Wel een `conceptid`, geen `factuurnummer`**: vraag of de factuur definitief is en ga verder
  bij stap 6. Zegt het script dat het concept nog niet definitief is, meld dat dan.
- **Wel een `factuurnummer`**: kijk of er in Gmail al een concept of verzonden mail met dat
  nummer is. Is die er niet, ga dan verder bij stap 7.

## Antwoord

Kort, in het Nederlands: per klant het factuurnummer, het totaal incl. btw uit de uitvoer, het
pad van de PDF, de link naar het concept in Gmail en de vraag om na te kijken dat de bijlage
eraan hangt.
