---
description: Hoe Fien elke dag de oude develop-versies van onze npm-packages uit Nexus (sonatype.pompkracht.nl) opruimt, wat er blijft staan en hoe ik het met de hand draai
tags: [pompkracht, nexus, npm, fien, routine]
cssclasses: [wide-page]
---

# Oude npm-develop-versies opruimen in Nexus

De frontends publiceren elke develop-build naar `npm-repo` op sonatype.pompkracht.nl als
`X.Y.Z-develop.<commit-hash>`. Agent [[fien]] ruimt die elke dag om 8:05 op, zodat ik dat niet meer
met de hand in de Sonatype-UI hoef te doen. Waarom het zo werkt: [[npm-develop-versies-opruimen-beslissingen]].
Hoe het tot stand kwam: [[npm-develop-versies-opruimen-logboek]]. YouTrack: PKI-1145.

## Wat blijft staan

Per package `@pompkracht/<repo>`:

- alle releases (en andere versies zonder `-develop.`);
- de **3 nieuwste** develop-versies, op publicatietijd (niet op semver, want de hash sorteert niet);
- elke versie waar een dist-tag naar wijst (`develop`, `latest`).

Alle andere develop-versies gaan weg, ook als de bijbehorende release nog niet uit is. De taak
"Cleanup blob store" in Nexus maakt 's nachts de ruimte vrij.

## Hoe het draait

- launchd-job `nl.crimsoncricket.fien-npm` (`scripts/fien/nl.crimsoncricket.fien-npm.plist`) start
  elke dag om 8:05 `scripts/fien_runner.py --alleen npm`, log in `~/.fien/logs/npm.log`.
- De runner gebruikt `scripts/nexus_opruimen.py` en verwijdert hooguit 50 versies per run
  (`--max-npm`), de oudste eerst.
- Per dag een run-notitie `fien-<jjjj-mm-dd>-npm.md` in `gebieden/werk/uren/logmytime-taken-archiveren/runs/`
  (onderwerp `npm`), met de verwijderde versies, de verschoven dist-tags en per package de aantallen.
  Die staat op het agents-dashboard ([[agents-dashboard]]).
- Aandachtspunten: versies die door `--max-npm` of een fout bleven liggen, en packages zonder
  publicatietijd. Verandert een andere dist-tag dan `latest`, dan stopt de taak als `failed`.
- Toegang: Nexus-gebruiker `repo-cleanup` met rol `nx-npm-cleanup` (browse, read en delete op
  `npm-repo`), uit `.env`. Gedefinieerd in `helm/charts/sonatype/values.yaml` in infra.

## `latest` verschuift, en dat is verwacht

Nexus zet `latest` bij het verwijderen van een versie op de hoogste versie volgens semver, dus vaak
op een develop-build (nexus-public #437), en laat `latest` niet terugzetten via de API. De run-notitie
meldt het (`latest: 4.7.0 → 4.8.0-develop.b0f8c91`), zonder aandachtspunt. Niemand gebruikt `latest`:
de builds werken met de dist-tag `develop` of vaste versies, en elke release zet het weer goed
(`npm publish --tag latest`). Installeer een package dus nooit met `@latest`. Een upgrade van Nexus
(de fix zou in 3.92 zitten) staat als PKI-1146 op het bord.

## Met de hand

Altijd met `/usr/bin/python3` (de pyenv-Python heeft geen SSL):

- Plan bekijken, niets verwijderen: `/usr/bin/python3 -I scripts/nexus_opruimen.py`
- Eén package: `--pakket @pompkracht/iam-login-ui`
- Uitvoeren: `--uitvoeren` (standaard hooguit 20, `--max N`)
- De taak van Fien nu draaien: `launchctl kickstart gui/$(id -u)/nl.crimsoncricket.fien-npm`

Een verwijderde versie komt niet terug; de CI publiceert bij de volgende develop-build een nieuwe, en
werkt de lock files van de frontends zelf bij.
