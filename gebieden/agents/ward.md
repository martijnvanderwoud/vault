---
description: Ward, de bewaker van system health - controleert de hosts van Pompkracht en shared hosting met een launchd-job per check en meldt een verandering
tags: [agents, ward, monitoring]
runs: gebieden/werk/pompkracht/bewaking/ward-bewaking/runs
interval: [hosts 2d, cpu 2d, schijf 2d, pvc 2d, herstarts 12h, certificaten 2d, certificaten-publiek 2d, bareos 2d]
proces: Python
---

# Ward

Ward controleert elke dag om 9:00 de 20 hosts van Pompkracht en shared hosting, en elk uur de herstarts in het
productiecluster van Pompkracht, en meldt alleen een verandering. Elke check (`hosts`, `cpu`, `schijf`, `pvc`,
`herstarts`, `certificaten`, `certificaten-publiek`, `bareos`) is een eigen launchd-job met een eigen schedule, status en
lock: mislukt of hangt de ene, dan draaien de andere toch. Een script doet de checks; een sessie met
Ward start alleen als een subject (een host, of bij `herstarts` een herstart) slechter wordt. Hoe het werkt: [[ward-bewaking]].

- Run-notities: `gebieden/werk/pompkracht/bewaking/ward-bewaking/runs/`, één per check (`ward-<check>.md`), bij elke
  run van die check opnieuw geschreven. Subjects die niet `ok` zijn, staan erin als aandachtspunten.
- `interval: [hosts 2d, cpu 2d, schijf 2d, pvc 2d, herstarts 12h, certificaten 2d, certificaten-publiek 2d, bareos 2d]`: per check de langste tijd tussen
  twee runs. Is een check langer dan dat niet begonnen, dan staat Ward met die check onder `Stil`.
  `herstarts` draait elk uur, maar 's nachts slaapt de laptop: daarom `12h`, zoals bij Loes.
- `proces: Python`: de runner draait als `/usr/bin/python3`, en dat heet `Python` in `ps`.
- Schedule: `scripts/ward/nl.crimsoncricket.ward-<check>.plist`, gekopieerd naar
  `~/Library/LaunchAgents/`, met log `~/.ward/logs/<check>.log`.

## Afhandelen

Zet `status` in de run-notitie (`ward-<check>.md`) op `resolved`: de check verdwijnt dan uit
`Aandacht nodig` en blijft `resolved` bij volgende runs, tot er een aandachtspunt bij komt of verandert
(een nieuwe herstart, een andere band). Dan is de run weer `done` en staat hij er weer. Terugzetten
op `done` maakt het ongedaan. Tijdens een run en na een mislukte run onthoudt de runner de afgehandelde
punten in het veld `afgehandeld`.

## Hervatten

Een `failed`-run (de check gaf een fout, of de sessie met Ward mislukte) heeft in `resume` het
commando om die check opnieuw te starten: `launchctl kickstart gui/$(id -u)/nl.crimsoncricket.ward-<check>`,
zoals `nl.crimsoncricket.ward-schijf`. Met de hand kan ook:
`/usr/bin/python3 -I ~/vault/scripts/ward/ward_runner.py --alleen <check>` (zonder `--alleen` draaien
alle checks na elkaar). De status van de laatste geslaagde run van die check blijft staan, dus de
nieuwe run ziet dezelfde verandering en start Ward opnieuw. Doe ik niets, dan probeert de volgende
geplande run van die check het ook.
