---
name: urenfactuur
description: Maakt aan het begin van de maand de urenfactuur voor een klant over de vorige maand - controleert de uren uit LogMyTime tegen YouTrack, archiveert het urenoverzicht (PDF uit LogMyTime) op Google Drive, zet de factuur met een regel per project als concept in Acumulus, haalt na mijn akkoord de factuur-PDF op en zet de mail met factuur en urenoverzicht als concept in Gmail. Werkt per klant met een klantbestand in data/urenfactuur/. Gebruik deze skill zodra ik vraag om mijn uren te factureren, de urenfactuur of maandfactuur te maken voor Pompkracht, Arbeidskracht, Construct of een andere klant, de tijdverantwoording te sturen, of een gepauzeerde urenfactuur af te maken, ook als ik het woord skill niet gebruik. Niet voor de hostingfactuur (dat is hostingfactuur-flow of hostingfactuur-vast), niet voor de urenstand (dat is uren) en niet voor uren naar YouTrack.
allowed-tools: Bash(/usr/bin/python3 -I ~/vault/scripts/urenfactuur.py*), Bash(/usr/bin/python3 -I ~/vault/scripts/acumulus.py*), Bash(ls*), Read, Write, Edit, mcp__claude_ai_Gmail__search_threads, mcp__claude_ai_Gmail__get_thread, mcp__claude_ai_Gmail__create_draft
---

# Urenfactuur

Draai vanuit `~/vault`. Achtergrond: [[urenfactuur]] (het proces en het klantbestand),
[[acumulus]] (API, script, valkuilen), [[facturen-archief]] (waar de PDF's staan),
[[gmail-concept-met-bijlage]] (bijlagen in een concept-mail).

Uitgangspunt: voer alleen uit wat hieronder als regel staat. Een situatie zonder regel leg je aan
mij voor met wat je ziet. Ga nooit om een fout van een script heen.

## Regels

- **Reken nooit zelf.** Uren, tarief en totalen komen uit `urenfactuur.py` en `acumulus.py`.
- **Alleen concepten.** De factuur zet je als concept in Acumulus; ik maak hem zelf definitief.
  De mail is ook een concept; ik verstuur hem zelf.
- **Lees `.env` niet.** De scripts lezen de sleutels zelf.
- Gaat er iets mis in een concept, dan pas je het factuurbestand aan en verwijder ik het oude
  concept. Daarna maak je een nieuw concept. Een concept aanpassen kan niet via de API.

## 1. Klant en maand

Noem ik geen maand, neem dan de vorige maand. Per klant moet `data/urenfactuur/<klant>.json`
bestaan (kleine letters, zoals `pompkracht`). Bestaat het niet, stop dan en stel voor het samen
te maken uit de vorige factuur (in `verkoop/<jaar>/` en via `acumulus.py`) en de vorige mail aan
de klant (`search_threads` met `in:sent`), zoals beschreven in [[urenfactuur]].

Bestaat `data/facturen/<JJJJ-MM>-uren-<klant>.json` al, ga dan naar `Hervatten`.

## 2. Urenoverzicht

Vraag mij het urenoverzicht van de maand in LogMyTime te maken (Detailed Timesheet van de klant,
als PDF in Downloads). Wacht tot ik zeg dat het er staat en zoek het dan op met `ls -t ~/Downloads`.

## 3. Controle

```bash
/usr/bin/python3 -I ~/vault/scripts/urenfactuur.py controle <klant> <JJJJ-MM>
```

- **Exitcode 2 (VERSCHILLEN):** leg de verschillen per dag en issue aan mij voor en stop. Ik los
  ze op in LogMyTime of YouTrack; draai de controle daarna opnieuw. Een nieuw urenoverzicht is dan
  ook nodig als ik in LogMyTime iets heb veranderd.
- **KLOPT:** lees pagina 1 van de PDF met de Read-tool. Het totaal en de tijd per project moeten
  gelijk zijn aan de uitvoer. Wijkt iets af, leg het voor en stop.

Noem in je verslag ook de work items in YouTrack die bij een andere klant horen: het verschil
tussen "alle work items" en "issues van deze klant".

## 4. Archiveren

```bash
/usr/bin/python3 -I ~/vault/scripts/urenfactuur.py archiveer <klant> <JJJJ-MM> ~/Downloads/<pdf>
```

Onthoud de `Bestandsnaam` uit de uitvoer. Het origineel blijft in Downloads.

## 5. Factuur als concept

```bash
/usr/bin/python3 -I ~/vault/scripts/urenfactuur.py factuur <klant> <JJJJ-MM> --overzicht <bestandsnaam>
/usr/bin/python3 -I ~/vault/scripts/acumulus.py factuur data/facturen/<JJJJ-MM>-uren-<klant>.json --test
```

Geen fouten? Draai `acumulus.py factuur` zonder `--test` en zet het `conceptid` uit de uitvoer als
`"conceptid": <id>` in het factuurbestand.

## 6. Stoppunt: ik kijk het concept na

Geef me de regels, de totalen uit de uitvoer, het conceptid en wat ik moet nakijken: klant,
omschrijving, regels, kostenplaats, factuurdatum, en de betaalstatus op **niet betaald** (bij een
concept bewaart Acumulus die niet). Wacht tot ik zeg dat de factuur definitief is.

## 7. PDF ophalen

```bash
/usr/bin/python3 -I ~/vault/scripts/acumulus.py pdf <conceptid>
```

Lees de opgeslagen PDF met de Read-tool en controleer klant, omschrijving, regels en totaal tegen
de uitvoer van stap 5. Zet `"factuurnummer": "<nummer>"` en `"entryid": "<boekstuk>"` uit de
uitvoer in het factuurbestand.

## 8. Concept-mail

```bash
/usr/bin/python3 -I ~/vault/scripts/urenfactuur.py mail <klant> <JJJJ-MM> --bijlagen <scratchpad>/bijlagen
```

met het volledige pad van je scratchpad-directory. Maak met `create_draft` (claude.ai Gmail,
zakelijk account) een concept met `to`, `subject`, `body` en `attachments` letterlijk uit de
uitvoer. Lukt de bijlage niet, maak het concept dan zonder en zeg me welke bestanden ik zelf moet
bijvoegen, met het volledige pad.

## Hervatten

Bestaat het factuurbestand al:

- **Geen `conceptid`**: vraag of er in Acumulus al een concept staat. Zo niet, ga verder bij
  stap 5 met `acumulus.py factuur` (niet opnieuw `urenfactuur.py factuur`, dat weigert).
- **Wel een `conceptid`, geen `factuurnummer`**: vraag of de factuur definitief is en ga verder
  bij stap 7. Zegt het script dat het concept nog niet definitief is, meld dat dan.
- **Wel een `factuurnummer`**: kijk in Gmail of er al een verzonden mail met dat nummer is
  (`search_threads`). Een concept kun je niet zien: vraag mij of het er al staat. Zo niet, ga
  verder bij stap 8.

## Antwoord

Kort, in het Nederlands: het factuurnummer, het totaal incl. btw uit de uitvoer, waar de PDF's
staan, de link naar het concept in Gmail en de vraag om na te kijken dat beide bijlagen eraan
hangen.
