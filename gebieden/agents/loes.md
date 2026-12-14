---
description: Loes leest de logs - controleert elk uur de logs van de applicaties van Pompkracht in productie en meldt nieuwe fouten en waarschuwingen
tags: [agents, loes, monitoring, logs]
runs: gebieden/werk/pompkracht/bewaking/loes-logbewaking/runs
interval: 12h
proces: Python
---

# Loes

Loes leest elk uur de logs van de twaalf applicaties van Pompkracht in productie en meldt alleen
ERROR- en WARN-meldingen die nog nooit gezien zijn. Een script haalt de logs op en maakt de
fingerprints; een sessie met Loes start alleen als er een nieuwe fingerprint is. Hoe het werkt:
[[loes-logbewaking]].

- Run-notitie: `gebieden/werk/pompkracht/bewaking/loes-logbewaking/runs/loes-logs.md`, bij elke run opnieuw
  geschreven. Aandachtspunten: de problemen met ophalen of lezen van de logs in die run, en elke
  gemelde fingerprint die ik nog niet heb afgehandeld (in `data/loes/negeren.json` of
  `data/loes/afgehandeld.json`). Die blijven bij elke run staan tot ik ze afhandel.
- `interval: 12h`: de runner draait elk uur, maar 's nachts slaapt de laptop. Pas na twaalf uur
  zonder run staat Loes onder `Stil`.
- `proces: Python`: de runner draait als `/usr/bin/python3`, en dat heet `Python` in `ps`.

## Hervatten

Een `failed`-run (de sessie met Loes mislukte) heeft in `resume` het commando om de runner opnieuw
te starten: `launchctl kickstart gui/$(id -u)/nl.crimsoncricket.loes`. De status van de laatste
geslaagde run blijft staan, dus de nieuwe run ziet dezelfde nieuwe fingerprints en start Loes
opnieuw. Doe ik niets, dan probeert de run van het volgende uur het ook.
