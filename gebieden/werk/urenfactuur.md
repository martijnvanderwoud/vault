---
description: Hoe ik aan het begin van de maand mijn gewerkte uren factureer per klant - het proces, het klantbestand, het uurtarief en de skill urenfactuur met scripts/urenfactuur.py
tags: [werk, facturatie, uren, acumulus]
---

# Urenfactuur

Aan het begin van de maand factureer ik de uren van de vorige maand, per klant waarvoor ik heb
gewerkt (meestal Pompkracht en Construct). De skill `urenfactuur` doet dit samen met mij. Eerste
keer zo gedaan op 02-12-2026: Pompkracht, november 2026, factuur 20260089.

## Proces

1. Ik maak in LogMyTime het urenoverzicht (Detailed Timesheet) van de klant over de maand, als
   PDF. De LogMyTime API heeft geen rapportage-endpoint, dus dit blijft handwerk.
2. Controle: de uren in LogMyTime en mijn work items in YouTrack moeten per dag en issue gelijk
   zijn, zodat ik niets vergeten ben over te zetten. Work items op issues van een andere klant
   (in LogMyTime staat bij welke klant een issue hoort) tellen niet mee.
3. Het urenoverzicht gaat naar de klantmap op Drive, onder `correspondentie/`.
4. De factuur gaat als concept in Acumulus, met per project een regel (uren in twee decimalen
   tegen het uurtarief, 21% btw). Ik maak hem zelf definitief.
5. De factuur-PDF gaat naar `verkoop/<jaar>/` (zie [[facturen-archief]]).
6. Een concept-mail aan de klant met factuur en urenoverzicht als bijlage. Ik verstuur hem zelf.

## Uurtarief

Per klant spreek ik per kalenderjaar een uurtarief af en indexeer het jaarlijks met de inflatie.
Het geldt voor het jaar waarin de uren **gewerkt** zijn, niet het jaar van de factuur. Bedragen
ex btw, in `data/uurtarieven.csv` (Pompkracht: 2026 € 91,69, 2027 € 95,08; Construct: 2026 € 99,92, 2027 € 103,62).

## Klantbestand

`data/urenfactuur/<klant>.json`, met:

- `logmytime_klant`: de klantnaam in LogMyTime; `tarief_klant`: de naam in `uurtarieven.csv`.
- `regels`: de opbouw van de factuur. Alleen `per_project` bestaat: één regel per LogMyTime-project
  met de projectnaam, in de volgorde van het project-ID (zo staan ze ook op het urenoverzicht).
- `acumulus`: `contactid`, `template` en `costcenter` (zie de vaste id's in [[acumulus]]).
- `omschrijving`, `overzicht` (`map` onder `crimsoncricket-documents/` en `naam`) en `mail`
  (`aan`, `onderwerp`, `tekst`). In de teksten kunnen `{maand}` (voluit, kleine letters),
  `{jaar}`, `{vandaag}` (JJJJ-MM-DD) en in de mail `{factuurnummer}`.

Een nieuw klantbestand maak je uit de vorige factuur aan die klant (regels, omschrijving,
kostenplaats via `entry_info`) en de vorige mail met het urenoverzicht (aan, onderwerp, tekst,
bestandsnaam van de bijlage).

### Pompkracht

Klant in Acumulus is Arbeidskracht Personeelsdiensten B.V. (Hendrik Witteveen), kostenplaats Web
Development (9421). Urenoverzicht in `correspondentie/pompkracht/` als
`<datum>-tijdverantwoording-<maand>.pdf`, met de datum van het archiveren.

### Construct

Klant in Acumulus is Construct Bedrijfspsychologie (Jeroen Meliëzer, contact 154430), kostenplaats
Web Development (9421), net als de vorige urenfactuur 20230005 van 01-02-2023. Mail naar
info@cbpsy.com (zie [[hostingklanten]]). Urenoverzicht in `correspondentie/Construct-Bedrijfspsychologie/`.

Het tarief volgt dezelfde jaarlijkse correcties als Pompkracht. Gemaild aan Construct: 2023
€ 93,94, 2024 € 93,55, 2025 € 96,92. Voor 2026 (€ 99,92, +3,1%) en 2027 (€ 103,62, +3,7%) stuur
ik Construct geen tariefmail: Jeroen huurt me weinig in en doet daar niet moeilijk over
(besloten 03-12-2026).

## Script

`scripts/urenfactuur.py` met `controle`, `archiveer`, `factuur` en `mail` (zie de docstring).
Het overschrijft nooit een bestaand bestand en stopt met een melding bij alles wat niet klopt:
geen tarief voor het jaar, uren die niet in twee decimalen passen, een urenoverzicht dat niet is
gearchiveerd. Gevalideerd op 02-12-2026: voor Pompkracht november komt het exact uit op de met de
hand gemaakte factuur 20260089 (regels, omschrijving, kostenplaats, bijlagen).

Acumulus rondt per regel af en telt dan op; daardoor kan het totaal een cent afwijken van
totaal uren × tarief (november: € 10.558,11 tegen € 10.558,10).
