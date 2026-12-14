---
description: Logboek van het bouwen van de weekplanning, van het plan op 15-11 tot het afronden op 14-12-2026, stap voor stap met de bevindingen
tags: [weekplanning, hardlopen, uren]
cssclasses: [wide-page]
---

# Weekplanning: logboek

Hoe [[weekplanning]] stap voor stap tot stand kwam, van 15-11 tot 14-12-2026. De beslissingen die
eruit volgden, staan in [[weekplanning-beslissingen]]. Het plan kwam uit het interview (zie
[[interview-voortgang]]) en had negen stappen, elk in een eigen sessie. Op 19-11 is het herzien: een
weektarget dat op zondag wordt vastgezet, en ruimte in plaats van lucht. Een deel van wat hieronder
tot 19-11 staat, is daardoor vervangen; dat staat er als geschiedenis.

## 2026-11-15, stap 1: tempo's en trainingsduur

- `data/hardlopen/tempos.json`: 5K-tempo 3:45/km en de zones als percentage van het 5K-tempo: very
  easy 40–50%, easy 50–60%, moderate 60–75%. Strides 20 s, oplopend van 95% naar 110%.
- `scripts/trainingsduur.py` rekent per training km en duur, met het midden van de bandbreedte en de
  langzame en snelle kant ernaast. De opbouw volgt hoe ik het in TrainingPeaks zet (zie
  [[weekplanning-beslissingen]]); duur van strides per training, want niet altijd 20 s.
- Vergeleken met TrainingPeaks (Wind week 1): ma 43:06 en di 57:57 gelijk (TP 43:06, 57:58); wo, do
  en vr binnen 15 s. De Kenyan-style progression geeft 59:34 (midden), TP 1:01:56 met een simpele
  helling van 1% naar 95%.
- De trainingsweek loopt ma t/m zo: de maandagtraining van het boek komt aan het eind, op zondag.
  Week 1 begon ma 16-11.

## 2026-11-15, stap 2: soorten dagen en regels als data

- `data/weekplanning/` met `dagsoorten.json` (blokken per soort dag), `weekdagen.json` (werkdoel,
  klusjes en avond per weekdag) en `regels.json` (de uitgangspunten, plus `excel_week`: de toewijzing
  uit de Excel). `scripts/weekplanning.py --controleer` bouwde de Excel-week op: alle begintijden,
  activiteiten en werkuren gelijk, 28,0 u.
- Werkblokken rekenen zich uit: `vul` tot een vaste tijd, een vast aantal uren, of `rest`.
- Aannames, bevestigd: `lang` (lange loop zonder heuvels) stond niet in de Excel en werd een variant
  van `lang_heuvels` zonder reistijd; `rust` en `weekend_training` hebben geen tijdsindeling.

## 2026-11-15, stap 3: weekplanning doorrekenen

- `weekplanning.py data/weekplanning/weken/<maandag>.json` rekent de week door, met de soort dag uit
  het veld `dagsoort` per training. Duur van `Hardlopen` = berekende duur naar boven op een kwartier
  (op 22-11 naar 5 min): easy 45 min (Excel 60), zwaar 60 (75), lang 1:45 (2:30). De werkdagen werden
  korter, de werkuren bleven gelijk.
- Zware dag: het werkblok voor de training is `vul`, `Hardlopen` heeft `minstens_na` 120 min na het
  ontbijt.
- Klusjes en avond blijven aan de weekdag vast. Ontbreekt het blok waar een klusje aan vastzit, dan
  komt het klusje voor de lucht, met een melding.
- Afspraken krijgen reistijd en omschakelen en knippen het werkblok. Uitloop ging toen van de eigen
  lucht af, dan van de stabiliteitsroutines, dan van de lucht van de andere werkdagen.
- Week van 23-11 (ortho ma 9:25–10:35 met reistijd): stabiliteitsroutines vervallen, maandag houdt
  5 min lucht, week 28,0 u.
- Eerste echte week, 16-11: gepland met Wind week 1 en beide agenda's. Erbij gekomen: avondafspraken
  tussen de avondblokken, vaste avondtijden met `om` (Week(end) bespreken 18:30, Ellie bellen 17:30),
  `vervalt` (kracht op di 17-11 door de rechterknie), eten vast om 18:00 met 30 min speling,
  `reistijd_terug_min` en `aanpassen` (di 17-11: eten zonder afwas).
- Bedtijd: op om 6:00, om 21:50 in bed, 20 min bedroutine. Na een avondafspraak 10 min bijkomen, en
  zoveel later in bed, zoveel later op. Di 17-11 om 22:44 in bed, dus wo om 7:00 op.
- `--schrijf` schrijft de planning als notitie naar `gebieden/weekplanning/<maandag>.md`.
- Afspraak thuis (`"thuis": true`): geen reistijd, loopt hooguit tot de bedroutine.

## 2026-11-15, stap 4: skill `/weekplanning`

Skill in `.claude/skills/weekplanning/SKILL.md`. Haalt in één keer de urenstand en beide agenda's
op, vraagt bij een ontbrekende trainingsweek om de foto of screenshot, legt de afspraken voor (thuis
of op locatie, reistijd uit een screenshot van Google Maps), schrijft het weekbestand en draait
`weekplanning.py --schrijf`. Proefgedraaid op `weken/2026-11-23.json`.

## 2026-11-15, stap 5: herplannen tijdens de week

- `herplannen` in het weekbestand, één blok; een nieuwe herplanning vervangt het. De dagen voor
  `vanaf` zijn voorbij en hun gepland werk bleef staan. Eerst rekende ik voorbije dagen opnieuw uit,
  maar dan veranderde het target van maandag alsnog als later in de week een afspraak werd afgezegd.
- Vooraf herplannen ("morgen later op") gaat altijd vanaf vandaag, met de stand tot en met gisteren.
- `trainingsduur: [{dag, duur_min, reden}]` voor een run die langer duurde. Eerst rekende het einde van
  de dag mee met de langere run; dan kostte die niets en schoof de avond op (conflict met Week(end)
  bespreken om 18:30).
- Een afspraak die in een werkblok begint, mag over de blokken erna heen lopen. Past een afspraak niet
  en raakt hij de training, dan schuift de training naar erna; op een zware dag komt de lunch om 12:00
  dan vaak in conflict, en dat beslis ik per geval.
- Te veel werk na een late afspraak: het teveel gaat van de laatste `vul`-blokken af.

## 2026-11-15 en 16-11, voor of achter en blokken van 5 min

Toen nog met een vast weektarget van 28 u en "vrij na reservering" als maat voor voor of achter.

- **Voor:** wat een dag uitloopt, ging eerst van het werk af, tot de voorsprong op was; wat dan over
  was, maakte de laatste werkdagen korter. Week van 16-11 (+1,10 u): wo 45 min minder, vr 21 min korter.
- **Achter:** inhalen vanaf de eerste werkdag, sinds 16-11 eerst in de vrije tijd na het werk, dan in
  de lucht (`vrij_inzetten`). Proef met −1,50 u: di 30 min en vr 45 min doorwerken.
- **Blokken van 5 min** (`kleinste_blok_min`), op mijn verzoek. Eerste proef: ma 16-11 om 6:20 op.

## 2026-11-15, stap 6: target per dag in `uren.py`

`weekplanning.py --schrijf` zette per datum `gepland_min` en `target_min` in
`data/weekplanning/werkuren.csv`, en `uren.py` nam het target per dag daaruit. Week van 16-11: ma 6,5 /
di 5,5 / wo 6 / do 6 / vr 4, gelijk aan het vaste schema. Vervallen met stap 8 en 9.

## 2026-11-19, herziening

In een gesprek bleek het urenoverzicht een kopie van de Excel: kalenderjaar, voor of achter tegenover
een target per dag. Nieuw: een weekgebaseerd jaar, een weektarget dat op zondag wordt vastgezet, vrije
dagen van 5,6 u en ruimte in plaats van lucht. Illustratie per 19-11: declarabel sinds 5-1 1127,7 u, nog
132,3 u + 34 u gereserveerd over 6,2 weken = 26,8 u per week. De stappen zijn opnieuw genummerd; de
oude stappen voor gelopen trainingen en workouts voor TrainingPeaks gingen naar [[hardlopen-plan]].

## 2026-11-19, stap 7: vrije dagen met datum

- `data/vrije-dagen.csv` (`omschrijving`, `datum`, `tot`, `half`) met do 24-12, vr 25-12 t/m do 31-12
  en vr 1-1-2027 (Nieuwjaarsdag valt in week 53 van 2026). De oude `vrije-dagen-2026.csv` is weg.
- `scripts/vrije_dagen.py` met `vrije_dagen(vanaf, tot)` en `nog_gereserveerd_uren(peildatum)`:
  39,2 u per 19-11, 33,6 u per 24-12.
- Het onderhoud in de skill `/uren` (voorbije reservering op 0 zetten) vervalt.

## 2026-11-19, stap 8: weektarget in `uren.py`

- `uren.py` rekent met het weekgebaseerde jaar: per 19-11 declarabel sinds 5-1 1127,70 u, nog te gaan
  132,30 u, nog gereserveerd 39,20 u, weken over 6,2, weektarget 27,66 u. Weken over = werkdagen na de
  peildatum / 5, zodat midden in de week ook een zinnig getal uitkomt.
- `--zet-week` (peildatum een zondag) schrijft `data/weekplanning/weektargets.csv` en weigert een week
  die er al staat. Week 47 eerst met 28 u, daarna op mijn verzoek met de hand 27 u.
- `nog_gereserveerd_uren` kreeg een grens `tot` (eind van het jaar), anders telde Nieuwjaarsdag 2027
  ook mee in 2027.
- Voor 2027: zonder reserveringen is het weektarget in week 1 1260 / 52 = 24,23 u. De vrije dagen van
  2027 moeten er dus voor zo 3-1-2027 in staan.

## 2026-11-19, stap 9: weektarget en ruimte in de weekplanning

- `weekplanning.py` plant met het declarabele doel uit `weektargets.csv` en gelijke ruimte; 1052 → 886
  regels. Weg: de lucht, `werkdoel_uren` per weekdag, `minder` en de voorsprong,
  `achterstand_ingehaald`, `vrij_inzetten`, `lucht_inzetten`, de prognose, `werkuren.csv`, en in
  `uren.py` de regel "Vrij na reservering". Ook weg, buiten het plan: de Excel-modus.
- Verdelen: elke werkdag begint met het werk dat hij uit zichzelf heeft. Een dag met negatieve ruimte
  geeft eerst werk af; dan gaat er steeds 5 min bij op de dag met de meeste ruimte. Is de week vol, dan
  vervalt de stabiliteit op de dag waar dat de meeste ruimte geeft, daarna is het een conflict.
- Weektarget nog niet vastgezet: voorlopig 28 u (`voorlopig_weektarget_uren`), met een melding.
- Herplannen met `gewerkt_uren` uit `uren.py --tot`. Gewerkt per voorbije dag komt voor de notitie live
  uit LogMyTime (alleen met `/usr/bin/python3`; de `python3` van Homebrew heeft geen https).
- Proeven: week van 21-12 met do 24-12 en vr 25-12 vrij, declarabel doel 16,80 u, ruimte 1:10 / 1:15 /
  1:15; herpland vanaf di na 4,5 u op ma, ruimte ongeveer 50 min lager. 33 u in de week:
  stabiliteit vervalt op ma; 37 u: conflict van 2:30 u.
- De lopende week 16-11 omgezet: herpland vanaf do 19-11 met 17,70 u gewerkt t/m wo.

## 2026-11-22, eerste zondagrun (week 48)

Wind 90 week 2 uit TrainingPeaks, de week van 23-11 met de ortho. Verbeteringen aan het script:

- Hardloopduur naar boven op 5 min in plaats van een kwartier.
- `aanpassen` met `"vervalt": true` laat een blok of klusje voor één dag wegvallen (ma 23-11: ontbijt
  bij het opstaan, lunch op de plek van het ontbijt).
- Klusjes met een vaste tijd komen na de afspraken in de dag (do 26-11: was opruimen direct na de
  speech).
- `"werk_erna": false`: na de afspraak direct verder met het blok erna (di 24-11: na de boodschappen
  naar de sportschool).
- Fysio-oefeningen altijd direct na het ontbijt; ze schuiven mee als het ontbijt verschuift.
- Ruimte gelijk trekken na een vervallen stabiliteitsroutine (week van 23-11: wo had 0:25, de rest
  0:00; daarna elke werkdag 0:05).
- `--schrijf` verwijdert de notities van eerdere weken.

## 2026-11-23 tot 2026-12-13, de weken erna

- **25-11:** uitgezocht waarom "nog te gaan" bij herplannen iets meer is dan in `uren.py` (10,50 u in
  plaats van 10,44 u): het script rondt naar boven af op 5 min. Zo bedoeld; op 30-11 is de skill
  aangepast om het verschil niet meer te melden.
- **26-11:** vr 27-11 hardlopen om 15:00 vanwege de kou 's ochtends. Een vast klusje dat via
  `aanpassen` vervalt, gaf nog een conflict; opgelost.
- **29-11:** week 49 met Wind week 3, 5K-tempo naar 3:42/km. Daarna herpland op 30-11, 1-12 en 2-12.
- **6-12:** week 50 met Wind week 4 en één vrije dag. M❤️F vast op donderdag om 19:30 in
  `weekdagen.json`. Het urenoverzicht toont de volgende week zodra het weektarget vastligt.
- **9-12:** herpland vanaf do 10-12, met een tekort van 0:30 u geaccepteerd.
- **13-12:** week 51 met Wind week 5, 5K-tempo naar 3:40/km.

## 2026-12-14, afgerond

Na vier weken met de skill (week 48 tot en met 51, met herplannen midden in de week) werkt het zoals
bedoeld. Het plan is opgesplitst in [[weekplanning]], [[weekplanning-beslissingen]] en dit logboek; de
weeknotities staan sinds nu in `gebieden/weekplanning/weken/`.
