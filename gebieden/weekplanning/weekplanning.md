---
description: Hoe mijn weekplanning werkt - op zondag uit trainingsschema, agenda's en weektarget, en tijdens de week opnieuw door te rekenen - met het model, de invoer en waar alles staat
tags: [weekplanning, hardlopen, uren, routine]
cssclasses: [wide-page]
---

# Weekplanning

Elke week wil ik het weektarget declarabel halen, alle hardlooptrainingen doen en wat ruimte
overhouden, met afspraken en klusjes tussendoor. Op zondag, tijdens de weekly review, maakt de skill
`/weekplanning` de planning voor de komende week ("plan de week"). Mijn handwerk is alleen nakijken
en zeggen wat er moet schuiven. Tijdens de week reken ik een wijziging ("later opgestaan", "run
duurde 20 min langer", "afspraak erbij") met dezelfde skill opnieuw door.

Het vervangt het vaste weekschema in de Excel (`weekschema-Two-Rivers-general-phase.xlsx`, buiten de
vault; inhoud in `data/weekschema-excel-2026-11.csv`), dat per weekdag vastlag en niet meeschoof als
de trainingsdagen wisselden. Waarom het zo werkt: [[weekplanning-beslissingen]]. Hoe het tot stand
kwam: [[weekplanning-logboek]].

## Op zondag

```mermaid
flowchart TD
    ophalen["Ophalen, tegelijk:<br>urenstand en weektarget vastzetten (uren.py --zet-week),<br>zakelijke en privé-agenda"]
    trainingen{"Trainingsweek<br>al in de vault?"}
    foto["Foto van de weekpagina of screenshot van TrainingPeaks<br>→ trainingsbestand, duur uit trainingsduur.py"]
    afspraken{{"STOP<br>afspraken: thuis of op locatie, reistijd"}}
    weekbestand["Weekbestand schrijven<br>data/weekplanning/weken/&lt;maandag&gt;.json"]
    rekenen["weekplanning.py --schrijf<br>→ notitie gebieden/weekplanning/weken/&lt;maandag&gt;.md"]
    nakijken{{"STOP<br>nakijken, zeggen wat er moet schuiven"}}
    ophalen --> trainingen
    trainingen -- nee --> foto --> afspraken
    trainingen -- ja --> afspraken
    afspraken --> weekbestand --> rekenen --> nakijken
    nakijken -- wijziging --> weekbestand
```

- **Urenstand en weektarget:** `uren.py --zet-week` zet op zondag het weektarget van de komende
  week vast in `data/weekplanning/weektargets.csv`. Plan ik op een andere dag, dan plant het script
  voorlopig met 28 u en meldt dat.
- **Agenda's:** zakelijk (CrimsonCricket en Feestdagen in Nederland) en privé (Martijn en Auto). De
  agenda's van Franca niet: afspraken samen met haar staan in mijn eigen agenda. Wat al vastligt in
  `weekdagen.json` (Week(end) bespreken, Ellie bellen, M❤️F) laat de skill weg.
- **Trainingen:** uit een foto van de weekpagina uit het boek, of een screenshot van TrainingPeaks als
  Nils iets heeft aangepast. De skill maakt `data/hardlopen/trainingen/wind-90-week-<NN>.json`, met
  per training een `dagsoort`, en ik vergelijk de duur uit `trainingsduur.py` met TrainingPeaks.
- **Afspraken:** per afspraak thuis of op locatie. Reistijd komt uit een screenshot van Google Maps
  met de aankomsttijd ingesteld; staat dezelfde afspraak al in een eerder weekbestand, dan stelt de
  skill die waarden voor.

## Tijdens de week

Later opgestaan, een run die langer of korter duurde, een afspraak erbij of afgezegd, iets dat
vervalt: ik zeg het, en de skill zet de wijziging in het weekbestand met `herplannen: {vanaf,
gewerkt_uren, reden}`. De dagen voor `vanaf` zijn voorbij. Wat er van het declarabele doel nog over is
(doel − gewerkt tot en met gisteren, uit `uren.py --tot`), verdeelt het script opnieuw over de rest
van de week, met gelijke ruimte. Vandaag rekent het helemaal opnieuw door, vanaf het opstaan.

`vanaf` is altijd vandaag, ook bij een wijziging voor later in de week ("morgen later op"). Alleen
als vandaag klaar is en de uren van vandaag al in LogMyTime staan, mag het vanaf morgen.

## Het model

- **Weektarget:** op zondag vastgezet uit het weekgebaseerde jaar: 5 × (jaardoel − declarabel tot en
  met zondag) / beschikbare werkdagen (werkdagen min vrije dagen) in de rest van het jaar. Declarabel doel
  van de week = weektarget × beschikbare werkdagen in de week / 5. Zie [[urenregistratie]] voor het jaar en de vrije dagen.
- **Soort dag, niet weekdag:** een week is een toewijzing van soorten dagen (`easy`, `zwaar`, `lang`,
  `lang_heuvels`, `rust`, `weekend_training`) aan weekdagen, met de afspraken uit de agenda erbovenop.
  De soort dag komt uit het veld `dagsoort` van de training; dagen zonder training zijn `rust`.
  Klusjes overdag en de avond horen bij de weekdag, niet bij de soort dag.
- **Trainingsduur** uit de tempo's (`data/hardlopen/tempos.json`, percentages van het 5K-tempo),
  het midden van de bandbreedte, naar boven op 5 min.
- **Ruimte:** wat er op een werkdag overblijft tot het eerste vaste blok na het werk (eten om 18:00,
  Ellie bellen, of het vertrek naar een afspraak). Het script verdeelt het declarabele doel zo dat de
  ruimte op alle werkdagen gelijk is, minimaal 0.
- **Wat als eerste wijkt:** de ruimte, tot 0, dan de stabiliteitsroutines (pedestal & hip
  stability). Past het dan nog niet, dan is het een conflict en pas ik het plan zelf aan. Werk schuift
  nooit door naar volgende week; hardlopen wijkt nooit.
- **Afspraken** krijgen reistijd en omschakelen ervoor en erna, en knippen het werkblok waar ze in
  beginnen. Valt een afspraak over de training, dan schuift de training naar erna.
- **Bedtijd en opstaan:** op om 6:00, om 21:50 in bed, 20 min bedroutine ervoor. Wordt het na een
  avondafspraak later, dan sta ik de volgende dag zoveel later op (naar boven op 5 min).
- **Vrije dag:** geen werk en geen tijdsindeling, zoals de zondag. Een halve vrije dag is een blok
  "Vrij (halve vrije dag)" van 2:50 u aan het eind van de werkdag.
- **Blokken van 5 min** (`kleinste_blok_min`). Het script rondt het declarabele doel en wat er nog te
  gaan is naar boven af, dus de planning heeft hooguit een paar minuten meer dan `uren.py`, nooit
  minder.

### Uitgangspunten van mijn week

- **Easy run:** vroeg lopen, een banaan is genoeg, daarna stabiliteitsroutines, ontbijt en werken.
- **Zware of lange training:** eerst ontbijten, 2 tot 3 uur later lopen.
- **Kracht:** twee keer per week, op de workout-dagen, niet direct na de training: eerst lunchen en de
  lunch laten zakken.
- **Rolling hills:** eens in de twee weken op de lange loop, bij het Doornse Gat, met reistijd.
- **Fysio-oefeningen:** direct na het ontbijt (en de vaatwasser), voor het tanden poetsen.
- **Weekend:** nooit werkuren. Zaterdag vrij, wandelen met Franca. Zondag geen tijdsindeling, alleen
  de training en de weekly review.
- **Trainingsschema:** *Marathon Excellence for Everyone* (John Davis), plan Wind 90. Ik zet het zelf
  in TrainingPeaks; Nils (Loopwijzer) geeft feedback en helpt met aanpassingen.
- **Dagen een plek naar voren:** de lange loop van zaterdag doe ik op vrijdag, zodat zaterdag vrij
  is. Boek di → ma, wo → di, do → wo, vr → do, za → vr, zo (off) → za, en ma → de zondag aan het eind
  van de week.

## Het weekbestand

`data/weekplanning/weken/<maandag>.json`, de invoer van één week. Het voorbeeld met de meeste velden
is `weken/2026-11-16.json`.

| Veld | Wat |
|---|---|
| `toelichting` | Bronnen en wat er veranderde, zoals de reistijd uit Google Maps |
| `maandag`, `trainingen` | De week en het trainingsbestand |
| `afspraken` | `dag`, `van`, `tot`, `reistijd_min`, `reistijd_terug_min`, `omschakelen_min`, `thuis`, `werk_erna` (false: na de afspraak direct verder met het blok erna) |
| `vervalt` | Blokken van een soort die deze week wegvallen (kracht bij een blessure) |
| `aanpassen` | Een blok of klusje anders voor één dag: andere naam, andere tijd (`om`), of `"vervalt": true` |
| `opstaan` | Zelf gekozen opstaantijd `{dag, om}`; zonder rekent het script later opstaan na een late avond uit |
| `trainingsduur` | Werkelijke looptijd `{dag, duur_min, reden}` als een run anders duurde |
| `herplannen` | `{vanaf, gewerkt_uren, reden}` bij herplannen tijdens de week |

## Waar alles staat

| Wat | Waar |
|---|---|
| Skill | `.claude/skills/weekplanning/SKILL.md` |
| Planning doorrekenen | `scripts/weekplanning.py <weekbestand> --schrijf` |
| Duur van de trainingen | `scripts/trainingsduur.py`, tempo's in `data/hardlopen/tempos.json` |
| Weektarget en urenstand | `scripts/uren.py` (`--zet-week` op zondag, `--tot` bij herplannen) |
| Vrije dagen | `data/vrije-dagen.csv`, `scripts/vrije_dagen.py` |
| Soorten dagen, weekdagen, regels | `data/weekplanning/dagsoorten.json`, `weekdagen.json`, `regels.json` |
| Weektargets | `data/weekplanning/weektargets.csv` (alleen `uren.py --zet-week` schrijft erin) |
| Weekbestanden | `data/weekplanning/weken/` (blijven staan) |
| Trainingsweken | `data/hardlopen/trainingen/` |
| De planning zelf | `gebieden/weekplanning/weken/<maandag>.md`, gegenereerd |

De notitie van een week is gegenereerd: niet met de hand bewerken, wijzigingen gaan via het
weekbestand. `--schrijf` verwijdert de notities van eerdere weken; git bewaart elke versie.

## Meer

- [[weekplanning-beslissingen]]: waarom het zo werkt
- [[weekplanning-logboek]]: hoe het tot stand kwam, stap voor stap
- [[urenregistratie]]: het weekgebaseerde jaar, het weektarget en de vrije dagen in `uren.py`
- [[hardlopen-plan]]: gelopen trainingen importeren en workouts voor TrainingPeaks
