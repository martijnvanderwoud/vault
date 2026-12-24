---
name: weekplanning
description: Maakt op zondag mijn weekplanning voor de komende week - haalt de agenda's (privé en zakelijk) en de urenstand op, zet de trainingen van de week uit een foto of screenshot in de vault, schrijft het weekbestand en rekent de planning door met scripts/weekplanning.py. Herplant ook midden in de week de rest van de dag en de week na een wijziging, zoals later opgestaan, een run die langer duurde of een afspraak erbij of afgezegd. Gebruik deze skill zodra ik vraag om de week te plannen, de weekplanning te maken, bij te werken of opnieuw door te rekenen, of om /weekplanning, ook als ik het woord skill niet gebruik. Niet voor de urenstand alleen (dat is /uren).
allowed-tools: Bash(/usr/bin/python3 -I ~/vault/scripts/weekplanning.py*), Bash(/usr/bin/python3 -I ~/vault/scripts/trainingsduur.py*), Bash(/usr/bin/python3 -I ~/vault/scripts/uren.py*)
---

# Weekplanning

Maakt de planning van de komende week (ma t/m zo) en schrijft die naar
`gebieden/weekplanning/weken/<maandag>.md`. Midden in de week: zie
[Herplannen tijdens de week](#herplannen-tijdens-de-week). Achtergrond en regels:
`gebieden/weekplanning/weekplanning.md`, de redenen in `weekplanning-beslissingen.md`. De rekenregels zitten in `scripts/weekplanning.py`; jij
verzamelt alleen de invoer.

## Regels

- Reken nooit zelf: geen duur, werkuren, ruimte of opstaantijd uit het hoofd. Alles komt uit
  `weekplanning.py` en `trainingsduur.py`. Klopt iets niet, pas dan de invoer aan, niet de uitkomst.
- `gebieden/weekplanning/weken/*.md` is gegenereerd: niet met de hand bewerken. `data/weekplanning/weektargets.csv`
  schrijft alleen `uren.py --zet-week`.
- Reistijd zoek je niet zelf op (9292 en Google Maps laden het reisadvies via JavaScript). Vraag om
  een screenshot van Google Maps met de aankomsttijd ingesteld. Heen telt vanaf het vertrek van huis
  tot het begin van de afspraak, wachten meegerekend.
- De agenda's zijn alleen-lezen: zet niets in de agenda.

## Uitvoeren

`<maandag>` is de maandag van de komende week (op zondag: morgen), als `JJJJ-MM-DD`. Noem ik een
andere week, neem dan die maandag.

Is het geen zondag, heeft de lopende week al een weekbestand in `data/weekplanning/weken/` en zeg ik
niet welke week ik bedoel, vraag dan eerst of ik de lopende week wil herplannen (zie
[Herplannen tijdens de week](#herplannen-tijdens-de-week)) of de volgende week wil plannen. Haal
niets op voordat ik heb gekozen.

### 1. Ophalen, in één keer

Doe deze drie tegelijk:

- **Urenstand:** op zondag `/usr/bin/python3 -I ~/vault/scripts/uren.py --zet-week` (zonder
  `--schrijf`): dat zet ook het weektarget van de komende week vast in `data/weekplanning/weektargets.csv`.
  Staat het er al, dan meldt het script dat en stopt het; draai het dan zonder `--zet-week`. Plan je op een
  andere dag dan zondag, dan zonder `--zet-week`: `weekplanning.py` plant dan voorlopig met 28 u en meldt
  dat. Het declarabele doel leest `weekplanning.py` zelf uit `weektargets.csv`; je neemt niets over.
- **Zakelijke agenda** via `mcp__claude_ai_Google_Calendar__list_events`, ma 00:00 t/m zo 23:59:
  `martijn@crimsoncricket.nl` en `nl.dutch#holiday@group.v.calendar.google.com` (feestdagen).
- **Privé-agenda** via `mcp__google-prive__get_events` met `detailed: true`:
  `martijnvanderwoud@gmail.com` en de agenda "Auto" (`oau40nsce6ka38eoos2qbe5f50@group.calendar.google.com`).

De agenda's van Franca (privé en White Sun Qigong) haal je niet op; afspraken samen met haar staan
in mijn eigen agenda.

### 2. Trainingen

Kijk of `data/hardlopen/trainingen/` de trainingsweek voor `<maandag>` al heeft (`start` gelijk aan
`<maandag>`). Zo niet: vraag om een foto van de weekpagina uit het boek, of een screenshot van
TrainingPeaks als Nils iets heeft aangepast. Maak dan `wind-90-week-<NN>.json` naar het voorbeeld
van `wind-90-week-01.json`:

- Dagen een plek naar voren: boekdag di → `dag` ma, wo → di, do → wo, vr → do, za → vr, zo (off) →
  za, ma → zo. Zet de boekdag in `boekdag`.
- Bij een bandbreedte in km de ondergrens; `doel_km` is het weekdoel uit het boek.
- Opbouw van de onderdelen zoals onder Trainingen in `weekplanning-beslissingen.md` (progressive warm-up,
  strides midden in een easy run met herstel na elke stride, jog na elke herhaling, "easy progressing
  to moderate" in twee helften, Kenyan-style progression op het tempo van de vorige keer).
- `dagsoort` per training: `easy` (easy run, ook met strides), `zwaar` (herhalingen, tempo,
  workout), `lang_heuvels` (lange loop door rolling hills, met reistijd naar het Doornse Gat), `lang`
  (lange loop zonder heuvels), `weekend_training` (de training op zondag). Dagen zonder training
  worden vanzelf `rust`. Twijfel je over de soort, vraag het.

Draai daarna `/usr/bin/python3 -I ~/vault/scripts/trainingsduur.py data/hardlopen/trainingen/wind-90-week-<NN>.json`
en laat de tabel zien: km, duur en het weekdoel. Vraag of het klopt met wat ik in TrainingPeaks zie.

### 3. Afspraken uitzoeken

Zet alle gevonden agenda-items in één lijst (dag, tijd, titel, agenda, locatie) en deel ze in:

- **Neem mee:** afspraken met een tijd op ma t/m vr, en avondafspraken in de hele week.
- **Laat weg en noem:** wat al vastligt in `data/weekplanning/weekdagen.json` (Week(end) bespreken,
  Ellie bellen), hele-dag-items die geen tijd kosten, en wat duidelijk niet van mij is.
- **Feestdag of vrije dag op een werkdag:** meld het, en kijk of hij in `data/vrije-dagen.csv`
  staat (`python3 scripts/vrije_dagen.py`); zo niet, vraag of hij erbij moet. Een vrije dag in de CSV
  krijgt vanzelf geen werk, een halve dag 2,8 u vrij aan het eind van de werkdag. Een vrije dag die er
  pas na het vastzetten bij komt, telt niet mee in het weektarget van die week (dat ligt vast): meld dat.
- **Afspraak op za of zo:** meenemen mag, het script meldt hem alleen (geen tijdsindeling).

Leg de lijst aan mij voor en vraag per afspraak wat ontbreekt:

- Thuis of op locatie? Thuis: `"thuis": true` (geen reistijd, op de normale tijd naar bed).
- Op locatie: reistijd heen en terug uit een screenshot van Google Maps (`reistijd_min`,
  `reistijd_terug_min` als die anders is) en omschakelen (`omschakelen_min`). Staat dezelfde
  afspraak al in een eerder weekbestand in `data/weekplanning/weken/`, stel die waarden dan voor.
- Vervalt er deze week iets (`vervalt`, bv. kracht bij een blessure) of gaat een blok anders
  (`aanpassen`, bv. Franca doet de afwas)? Zelf gekozen opstaantijd (`opstaan`)?

Twijfel je of een item meetelt, vraag het; neem niets aan.

### 4. Weekbestand schrijven

Schrijf `data/weekplanning/weken/<maandag>.json` met de velden zoals in `weken/2026-11-16.json`:
`toelichting` (bronnen, zoals de reistijd uit Google Maps), `maandag`, `trainingen` (bestandsnaam),
`afspraken`, en waar nodig `vervalt`, `aanpassen`, `opstaan`. Bestaat
het bestand al (zoals een voorlopige versie met de trainingen van een andere week), lees het eerst,
neem over wat nog klopt en vervang de rest.

### 5. Doorrekenen

```bash
/usr/bin/python3 -I ~/vault/scripts/weekplanning.py ~/vault/data/weekplanning/weken/<maandag>.json --schrijf
```

Altijd met `--schrijf`: dat zet de notitie in `gebieden/weekplanning/weken/<maandag>.md`. Het verwijdert ook de
notities van eerdere weken: die tonen alleen de laatste herplanning, en git bewaart elke versie. De
weekbestanden in `data/weekplanning/weken/` blijven staan. Geeft het script een
fout, meld die letterlijk en zoek de oorzaak in de invoer.

## Antwoord

Kort, in het Nederlands, met getallen uit de output:

- het overzicht per dag (soort dag, training, opstaan, werk, ruimte) en het weektotaal tegen het
  declarabele doel (weektarget naar rato van de beschikbare werkdagen in de week)
- de ruimte per werkdag: het script verdeelt het werk zo dat die gelijk is. Is er geen ruimte meer, of
  vervallen er stabiliteitsroutines, dan moet ik iets schrappen of aanpassen; niets schuift door naar
  volgende week
- alle meldingen en conflicten van het script, en wat ik daarvoor moet beslissen
- welke agenda-items je hebt weggelaten

Vraag wat er moet schuiven. Pas bij een wijziging het weekbestand aan en reken opnieuw door, tot ik
tevreden ben. Noem tot slot dat de planning in `gebieden/weekplanning/weken/<maandag>.md` staat.

## Herplannen tijdens de week

Als ik midden in de week iets meld dat de planning raakt: later opgestaan, een run die langer (of
korter) duurde, een afspraak erbij of afgezegd, iets dat vervalt. Ook vooraf, voor een latere dag in
de week (bv. "morgen sta ik later op"). En elke avond, ook zonder wijziging, om de gewerkte uren van
vandaag bij te werken. `<maandag>` is de maandag van deze week, `<vanaf>` is altijd
vandaag, ook als de wijziging pas later in de week valt, `<gisteren>` de dag ervoor. Herplan niet vanaf
morgen: dan ontbreken de uren van vandaag nog in LogMyTime en telt het script ze niet als gewerkt.
Uitzondering: is vandaag klaar en staan al mijn uren van vandaag in LogMyTime (bv. 's avonds, omdat ik
vandaag meer of minder werkte dan gepland), dan is `<vanaf>` morgen en `<gisteren>` vandaag.

's Avonds (vanaf 18:00) is dat mijn dagelijkse routine: de gewerkte uren wijken bijna altijd af van de
planning, dus herplan ik elke avond. Start ik de skill 's avonds, neem dan aan dat mijn uren van vandaag
in LogMyTime staan en herplan vanaf morgen, zonder het te vragen. Noem ik geen wijziging, dan is de
enige wijziging het bijwerken van de gewerkte uren. Vraag alleen na of mijn uren erin staan als ik vóór
18:00 herplan en het niet zeg.

De dagen voor `<vanaf>` zijn voorbij. Nog te gaan = declarabel doel − wat ik t/m `<gisteren>` werkte;
het script verdeelt dat opnieuw over de dagen vanaf `<vanaf>`, met gelijke ruimte. Vandaag rekent het
helemaal opnieuw door, vanaf het opstaan.

1. **Lees** `data/weekplanning/weken/<maandag>.json`. Bestaat het niet, maak dan eerst de weekplanning
   zoals hierboven.
2. **Gewerkt** tot het begin van `<vanaf>`: `/usr/bin/python3 -I ~/vault/scripts/uren.py --tot <gisteren>`
   (zonder `--schrijf`). Neem "Gewerkt t/m" van deze week over, precies zoals het script het toont. Is
   `<vanaf>` maandag, dan is het 0.
3. **Wijziging in het weekbestand:**
   - Later opgestaan: `opstaan` met `{dag, om}`.
   - Run duurde anders: `trainingsduur` met `{dag, duur_min, reden}`, de looptijd zelf (zoals op de
     Garmin), zonder warming-up en uitloop. Vraag de duur als ik alleen "langer" zeg.
   - Afspraak erbij: zoals in stap 3 hierboven (thuis of op locatie, reistijd uit een screenshot van
     Google Maps). Haal bij twijfel de agenda van die dag op.
   - Afspraak afgezegd: haal hem uit `afspraken`, alleen voor `<vanaf>` of later.
   - Laat de invoer van voorbije dagen staan zoals hij was.
   - `herplannen`: `{"vanaf": "<vanaf>", "gewerkt_uren": <gewerkt>, "reden": "<wat er veranderde>"}`.
     Staat er al een `herplannen`, vervang die.
   - Vul `toelichting` aan met wat er veranderde en waarom.
4. **Doorrekenen** met `--schrijf`, zoals in stap 5 hierboven.

Antwoord kort: wat er vandaag en de rest van de week verandert (opstaan, werk, ruimte, wat vervalt of
schuift), gewerkt en nog te gaan, en alle meldingen en conflicten. Liep de dag tot nu toe anders dan gepland op
een manier die niet in de invoer zit (bv. later begonnen met werken), zeg dan dat de tijden van vandaag
voor nu niet kloppen en kijk naar de rest van de dag.

Noemt `weekplanning.py` bij "nog te gaan" een paar minuten meer dan `uren.py`, of komt het weektotaal net
boven het declarabele doel uit, dan is dat bedoeld: het script rondt het doel en wat er nog te gaan is naar
boven af op 5 min (`kleinste_blok_min`, via `op_blok`), zodat de planning nooit te weinig heeft. Geef het
getal van het script, maar meld het verschil niet en vraag er niet naar. Achtergrond: "Het declarabele doel naar boven
op 5 min" in `gebieden/weekplanning/weekplanning-beslissingen.md`.
