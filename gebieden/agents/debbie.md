---
description: Debbie, de autonome Dependabot-routine - handelt elke week de Dependabot-PR's in mijn repo's af
tags: [agents, dependabot]
runs: gebieden/werk/pompkracht/onderhoud/dependabot-routine/runs
lijsten: [prs]
interval: 8d
---

# Debbie

Debbie handelt de Dependabot- en Scala Steward-PR's af in de projecten met `autonoom: true` in
`.claude/skills/dependabot-routine/projecten/`. De runner (`scripts/dependabot_runner.py`, onder
launchd elk half uur) start per project met open PR's waarvan de checks klaar zijn een run met de
skill [[dependabot-routine]]. Voor een project met `daypilot` in het projectbestand start ze ook een
run als er een nieuwe DayPilot Pro-release is (zie de DayPilot-check in [[dependabot-routine]]). Die
run maakt een subtask met de release notes, downloadt en herverpakt de release en pauzeert tot ik hem
in Nexus heb gepubliceerd; na het hervatten maakt ze de PR, die ik zelf merge (zie de DayPilot-run in
[[dependabot-routine]]). Per project (het `onderwerp`) loopt hooguit één run tegelijk.

Dependabot opent elke week PR's, dus Debbie draait minstens één keer per week. Is er langer dan acht
dagen geen run begonnen (`interval: 8d`), dan staat ze op het dashboard onder `Stil`.

- Run-notities: `gebieden/werk/pompkracht/onderhoud/dependabot-routine/runs/`, één per run (`<jaar>-w<week>-<project>.md`,
  bij DayPilot `<jaar>-w<week>-<project>-daypilot-<versie>.md`). Daar staat ook de melding-notitie
  over het einde van de DayPilot-licentie (zie [[agent-runs]]).
- Logs: `~/dependabot-runs/.logs/`.
- Hoe het werkt: [[dependabot-routine]]; beslissingen en logboek: [[dependabot-routine-beslissingen]], [[dependabot-routine-logboek]].

## Hervatten

Een `paused`- of `failed`-run heeft in `resume` het commando, zoals
`cd ~/dependabot-runs/cata && claude --resume <sessie>`. Na een hervatting zet de runner de run op
`done` zodra er een verslag van Debbie in het issue staat. Zet ik het issue op Done, dan doet de
watcher dat binnen een paar minuten. Zonder issue geef ik hem vrij met `status: resolved`. De
melding bij `paused` en `failed` komt van de watcher, niet van de runner. Een `paused`- of `failed`-run blokkeert zijn project tot hij is afgehandeld.
