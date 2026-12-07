---
description: Ward, de bewaker van system health - controleert de hosts van Pompkracht met een launchd-job per check en meldt een verandering
tags: [agents, ward, monitoring]
runs: gebieden/werk/ward-bewaking/runs
interval: [hosts 2d, cpu 2d, schijf 2d, pvc 2d]
proces: Python
---

# Ward

Ward controleert elke dag om 9:00 de 20 hosts van Pompkracht en meldt alleen een verandering. Elke
check (`hosts`, `cpu`, `schijf`, `pvc`) is een eigen launchd-job met een eigen schedule, status en
lock: mislukt of hangt de ene, dan draaien de andere toch. Een script doet de checks; een sessie met
Ward start alleen als een subject (nu altijd een host) slechter wordt. Hoe het werkt: [[ward-bewaking]].

- Run-notities: `gebieden/werk/ward-bewaking/runs/`, één per check (`ward-<check>.md`), bij elke
  run van die check opnieuw geschreven. Subjects die niet `ok` zijn, staan erin als aandachtspunten.
- `interval: [hosts 2d, cpu 2d, schijf 2d, pvc 2d]`: per check de langste tijd tussen twee runs. Is
  een check langer dan twee dagen niet begonnen, dan staat Ward met die check onder `Stil`. Een check
  met een ander schedule krijgt hier een eigen duur.
- `proces: Python`: de runner draait als `/usr/bin/python3`, en dat heet `Python` in `ps`.
- Schedule: `scripts/ward/nl.crimsoncricket.ward-<check>.plist`, gekopieerd naar
  `~/Library/LaunchAgents/`, met log `~/.ward/logs/<check>.log`.

## Hervatten

Een `failed`-run (de check gaf een fout, of de sessie met Ward mislukte) heeft in `resume` het
commando om die check opnieuw te starten: `launchctl kickstart gui/$(id -u)/nl.crimsoncricket.ward-<check>`,
zoals `nl.crimsoncricket.ward-schijf`. Met de hand kan ook:
`/usr/bin/python3 -I ~/vault/scripts/ward/ward_runner.py --alleen <check>` (zonder `--alleen` draaien
alle checks na elkaar). De status van de laatste geslaagde run van die check blijft staan, dus de
nieuwe run ziet dezelfde verandering en start Ward opnieuw. Doe ik niets, dan probeert de volgende
geplande run van die check het ook.
