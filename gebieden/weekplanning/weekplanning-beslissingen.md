---
description: Beslissingen achter de weekplanning (weektarget, ruimte, soorten dagen, herplannen, trainingsduur), met de reden erachter
tags: [weekplanning, hardlopen, uren]
cssclasses: [wide-page]
---

# Weekplanning: beslissingen

Waarom [[weekplanning]] werkt zoals het werkt. Hoe het zo gekomen is, staat in
[[weekplanning-logboek]].

## Uren en weektarget

- **Weekgebaseerd jaar (19-11).** Het jaar volgt de ISO-weken, niet de kalender. Jaardoel = aantal
  weken × 28 − 196 (vrij-budget). 2026 begint als overgang bij week 2 (ma 5-1) en loopt tot en met
  week 53 (zo 3-1-2027): 52 weken, jaardoel 1260 u. Wat ik op 1 en 2 januari 2026 werkte, telt niet
  mee. Vanaf 2027 gewoon week 1 tot en met de laatste week. Elk jaar begint met een schone lei. Met
  het jaar vanaf 1 januari (53 weken) lag ik 16 u achter, omdat 29 t/m 31-12-2025 dan bij 2026
  hoorden.
- **Weektarget, vast op zondag (19-11).** Weektarget = (jaardoel − declarabel tot en met zondag + nog
  gereserveerde vrije uren) / hele weken die nog over zijn. Het blijft de hele week staan en wordt
  opgeslagen; midden in de week opnieuw rekenen zou het met elk gewerkt uur laten verschuiven. Een
  achterstand of voorsprong wordt zo gelijk verdeeld over de rest van het jaar, in plaats van meteen
  ingehaald of opgemaakt. Het mag boven of onder 28 u uitkomen. Wat ik in werkelijkheid meer of minder
  werk (ziek, een dag die anders liep), komt vanzelf in het target van de weken erna; de planning
  schuift het nooit zelf door. Het meet hetzelfde als het oude "vrij na reservering" (28 − vrij na
  reservering / weken over), maar verdeelt het verschil over de rest van het jaar.
- **Verdelen over beschikbare werkdagen (24-12).** Vervangt de formules van 19-11 hierboven en bij "Vrije
  dag". Weektarget = 5 × (jaardoel − declarabel tot en met zondag) / beschikbare werkdagen (werkdagen min
  vrije dagen); declarabel doel = weektarget × beschikbare werkdagen in de week / 5. Reden: in week 52 ging
  een deel van de achterstand naar week 53, waarin ik alleen vrije dagen had. Het doel was 18,28 u, terwijl
  er nog 19,75 u te gaan was. Al vastgezette weken blijven staan.
- **Vervangt het target per dag en de voorsprong-logica.** Tot 19-11 bleef het weektarget altijd
  28 u, en stuurde de planning op voor of achter tegenover een target per dag (inhalen in de vrije tijd
  en de lucht, minder werk bij een voorsprong). Dat maakte het script groot en de planning onrustig.
- **Vrije dag = 5,6 u (19-11).** Vaste waarde (28 / 5; halve dag 2,8 u), los van het target en de
  planning, zodat een reservering het target bepaalt en niet andersom. 196 u = 35 dagen. Declarabel
  doel van een week = weektarget − 5,6 u per vrije dag in die week. Niet gereserveerd budget telt
  vanzelf als voorsprong, vrij zonder reservering als minder declarabel. Vrije dagen staan met datum in
  `data/vrije-dagen.csv`, niet per kalenderjaar, omdat week 53 van 2026 doorloopt tot 3-1-2027.
- **Een vrije dag die er na het vastzetten bij komt,** telt niet mee in het weektarget van die week:
  dat ligt vast.
- **Weektarget met de hand verlaagd in week 47 (19-11).** Eerst 28 u, op mijn verzoek 27 u omdat ik
  de week anders niet haalde. Het verschil gaat vanzelf naar de weektargets van de weken erna.

## Ruimte en wat wijkt

- **Ruimte in plaats van lucht (19-11).** Wat er op een werkdag overblijft tot het eten, nadat het werk
  is ingepland. Het werk wordt zo verdeeld dat de ruimte per werkdag gelijk is (minimaal 0). Geen vaste
  ondergrens: zie ik geen ruimte meer in de week, dan weet ik dat ik iets moet schrappen of aanpassen.
  Vervangt de vaste 30 min lucht per werkdag; het rollende weektarget is de buffer over de weken heen.
- **Wat als eerste wijkt:** de ruimte, tot 0, dan de stabiliteitsroutines. Hardlopen gaat altijd door.
  Werk schuift in de planning nooit door naar volgende week. Past het dan nog niet, dan is het een
  conflict en pas ik het plan zelf aan.
- **De stabiliteitsroutines vervallen helemaal** (45 min), ook als er maar 5 min tekort is; wat dan
  overblijft wordt ruimte. Vervalt er een, dan gaat er werk van de dagen met minder ruimte naar die dag,
  per 5 min, zolang de ruimte daardoor dichter bij elkaar komt.
- **Een conflict met een vast blok beslis ik zelf,** zoals een lunch om 12:00 die niet meer past
  nadat een afspraak de training verschoof, of een afspraak die over het eten heen loopt.
- **Een tekort mag ik accepteren.** Past het declarabele doel niet in de week, dan kan ik een tekort
  laten staan; het gaat via de urenstand vanzelf naar het weektarget van de weken erna. Voor het eerst
  op 9-12 (week 50, 0:30 u).

## Opbouw van de planning

- **Planning per soort dag, niet per weekdag.** Een week is een toewijzing van soorten dagen aan
  weekdagen, met de afspraken uit de agenda erbovenop. Zo schuift alles mee als het schema de zware
  training naar een andere dag zet.
- **Wat aan de weekdag vastzit:** de klusjes overdag (bakker op ma, was op wo/do/vr) en de hele avond
  (Week(end) bespreken op wo, Ellie bellen op vr, M❤️F op do). Ook bij een andere soort dag.
- **Vaste tijden:** lunch om 12:00, eten om 18:00 (tot 18:30 geen conflict), op om 6:00, om 21:50 in
  bed met 20 min bedroutine ervoor. Op een zware dag loop ik niet eerder dan 2 uur na het ontbijt.
- **Later naar bed is later op.** Na een avondafspraak 10 min bijkomen, dan de bedroutine. Zoveel later
  in bed dan 21:50, zoveel later opstaan de volgende dag. Later opstaan gaat van de ruimte af, zoals
  een afspraak. Een afspraak thuis loopt hooguit tot de bedroutine.
- **Blokken van 5 min (15-11, op mijn verzoek).** Afgerond bij de invoer, de rest volgt vanzelf:
  reistijd naar boven, begin van een afspraak naar beneden en einde naar boven, trainingsduur naar boven.
  Een kwartier was te grof (een run van 59:25 werd 1:00, een van 1:02 werd 1:15).
- **Het declarabele doel naar boven op 5 min.** De planning heeft daardoor hooguit een paar minuten te
  veel, nooit te weinig. De cijfers van `uren.py` zijn de bron; de skill meldt het verschil niet
  (30-11).

## Herplannen

- **Herplannen zit in de skill `/weekplanning`,** geen aparte skill (15-11).
- **Wat ik op voorbije dagen echt werkte, telt via de urenstand** (`gewerkt_uren` uit `uren.py --tot`),
  niet via de geplande uren. Nog te gaan = declarabel doel − gewerkt, opnieuw verdeeld over de rest van
  de week met gelijke ruimte. Uitloop van één dag wordt zo over de rest van de week uitgesmeerd.
- **Altijd vanaf vandaag,** met de stand tot en met gisteren, ook bij een wijziging voor later in de
  week. Vanaf morgen zou de stand tot en met vandaag nodig zijn, terwijl de uren van vandaag nog niet in
  LogMyTime staan. Uitzondering: 's avonds, als vandaag klaar is en de uren gelogd zijn.
- **Herpland vanaf morgen toont vandaag alleen de avond** (alles na het laatste werkblok en de ruimte),
  met de gewerkte uren uit LogMyTime. Een planning voor de werkdag van vandaag bestaat dan niet meer: die
  zou werkblokken en ruimte tonen die niet kloppen met wat ik deed. De avond blijft staan, omdat die de
  bedtijd en het opstaan van morgen bepaalt (17-12).
- **`gewerkt_uren` staat in het weekbestand,** zodat opnieuw doorrekenen hetzelfde geeft.
- **Een langere run kost tijd, geen avond.** Het einde van de dag (waartegen de wijkregels rekenen)
  komt uit de berekende duur; de werkelijke duur loopt uit zoals later opstaan.
- **Later opstaan bij een voorsprong** gaat niet automatisch: dat blijft een zelf gekozen `opstaan`.

## Trainingen

- **Geen interne API van TrainingPeaks.** Automatiseren via de interne API, een browser of Playwright
  is verboden door de Terms of Use (zie de backlog in [[vault-roadmap]]). Bron voor de trainingen is
  een foto van de weekpagina uit het boek, of een screenshot van TrainingPeaks als Nils iets heeft
  aangepast.
- **Duur uit tempo's, niet uit TrainingPeaks.** Per onderdeel afstand of tijd × tempo, in een script.
  Tempo's als percentage van het 5K-tempo zijn **percentages van tempo, niet van snelheid**: doeltempo
  = 5K-tempo × (2 − p). Bij 3:45/km is 80% dus 4:30/km, niet 4:41/km. Bron:
  https://apps.runningwritings.com/pace-percent/
- **Het midden van de bandbreedte** voor de planning; de langzame en snelle kant staan ernaast. Bij een
  bandbreedte in km de ondergrens; het weekdoel in km is de richtlijn.
- **Opbouw zoals ik het in TrainingPeaks zet:** progressive warm-up = 1 km very easy, 1 km easy, 0,5 km
  moderate; "easy progressing to moderate" = eerste helft easy, tweede helft moderate; strides midden
  in een easy run, met 1 min very easy herstel na elke stride; een jog na elke herhaling.
- **Kenyan-style progression** (boek p. 38–39) loop ik op gevoel. De opbouw per stuk (3,5 km very easy →
  easy, 1,5 km easy → 80–85%, 3 km op 80–85%, laatste 2 km naar 92–95%) gaf een te korte duur: de
  run van 12 km progressie plus 2 km cool-down (week 6) kwam uit op 1:06:51, TrainingPeaks op 1:11:06. Daarom reken ik de progressie
  als één stuk op het gemiddelde tempo van de vorige Kenyan run, als percentage van het 5K-tempo
  (5:02/km = 62,7% bij 3:40/km), en daarna 2 km easy cool-down. Loop ik er een met een ander gemiddeld
  tempo, dan wordt dat het nieuwe tempo (besloten 19-12-2026).
- **Trainingsweek loopt ma t/m zo,** met de dagen een plek naar voren (zie [[weekplanning]]).

## Invoer en uitvoer

- **Agenda's:** zakelijk (CrimsonCricket en Feestdagen in Nederland) en privé (Martijn en Auto), niet
  die van Franca: afspraken samen met haar staan in mijn eigen agenda (15-11). De agenda's zijn
  alleen-lezen.
- **Reistijd zoekt Claude niet zelf op:** 9292 en Google Maps laden het reisadvies via JavaScript. Ik
  maak een screenshot van Google Maps met de aankomsttijd ingesteld. Heen telt vanaf het vertrek van
  huis tot het begin van de afspraak, wachten meegerekend.
- **Afspraken legt de skill eerst voor** en vraagt per afspraak wat ontbreekt; hij neemt niets aan.
- **Alleen de notitie van de lopende week blijft staan (22-11).** Door het herplannen toont een
  notitie alleen de laatste stand, dus als archief zegt hij weinig; git bewaart elke versie. De
  weekbestanden blijven: daarin staan de beslissingen en de reistijden die de skill als voorstel
  gebruikt.
- **De Excel-modus is weg (19-11).** Die rekende met vaste werkuren per weekdag en de lucht-blokken uit
  de Excel en kon na het nieuwe model niet meer kloppen. `data/weekschema-excel-2026-11.csv` blijft als
  bron.
