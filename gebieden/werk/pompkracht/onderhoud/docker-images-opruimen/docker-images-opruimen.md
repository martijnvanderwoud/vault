---
description: Hoe Fien elke dag de oude tags van onze Docker-images uit Nexus (docker-repo op sonatype.pompkracht.nl) opruimt, wat er blijft staan en hoe ik het met de hand draai
tags: [pompkracht, nexus, docker, fien, routine]
cssclasses: [wide-page]
---

# Oude Docker-images opruimen in Nexus

De release-flow zet elke release candidate als `X.Y.Z-rc.N` in `docker-repo` op
sonatype.pompkracht.nl, en bij de productierelease hetzelfde image nog eens als `X.Y.Z`. Agent
[[fien]] ruimt de oude tags elke dag om 8:10 op, zodat ik dat niet meer met de hand doe en de PVC
van Nexus niet volloopt. Waarom het zo werkt: [[docker-images-opruimen-beslissingen]]. Hoe het tot
stand kwam: [[docker-images-opruimen-logboek]]. YouTrack: PKI-1163 (met PKI-1164 en PKI-1165).

## Wat blijft staan

Per image:

- de nieuwste productieversie (hoogste `X.Y.Z`, op semver) en de versie daarvoor, elk met al hun
  release candidates `X.Y.Z-rc.N`;
- alle release candidates van versies boven de nieuwste productieversie (die kunnen op staging staan);
- `latest`, altijd;
- de bekende uitzonderingen in `BEKEND` in het script: `pompkracht/argocd:3.1.7_4.6.10` en
  `pompkracht/diis:buildcache`;
- elke tag waarvan de manifest-digest ook bij een tag hoort die blijft.

Alle andere `X.Y.Z`- en `X.Y.Z-rc.N`-tags gaan weg, ook release candidates van een versie onder de
nieuwste productieversie die nooit is uitgebracht. Een onbekende tag buiten het schema blijft staan
en is een aandachtspunt. De Nexus-taken "Docker cleanup artifacts" (`repository.docker.gc`) en
"Cleanup blob store" (`blobstore.compact`) maken de ruimte daarna vrij.

## Hoe het draait

- launchd-job `nl.crimsoncricket.fien-docker` (`scripts/fien/nl.crimsoncricket.fien-docker.plist`)
  start elke dag om 8:10 `scripts/fien_runner.py --alleen docker`, log in `~/.fien/logs/docker.log`.
- De runner gebruikt `scripts/nexus_docker_opruimen.py` en verwijdert hooguit 50 tags per run
  (`--max-docker`), de oudste eerst (op `blobCreated` van het manifest).
- In Nexus is elke tag een eigen component met één manifest-asset (`/v2/<image>/manifests/<tag>`);
  de sha256 daarvan is de digest. Het script verwijdert per component en haalt daarna de tags van
  het image opnieuw op: is er een andere tag verdwenen, dan stopt het als `failed`.
- Per dag een run-notitie `fien-<jjjj-mm-dd>-docker.md` in `gebieden/werk/uren/logmytime-taken-archiveren/runs/`
  (onderwerp `docker`), met de verwijderde tags en per image de aantallen. Die staat op het
  agents-dashboard ([[agents-dashboard]]).
- Aandachtspunten: tags die door `--max-docker` of een fout bleven liggen, en onbekende tags.
- Toegang: Nexus-gebruiker `repo-cleanup` uit `.env`, met een eigen rol voor `docker-repo` naast
  `nx-npm-cleanup` (PKI-1164). Gedefinieerd in `helm/charts/sonatype/values.yaml` in infra.

## Met de hand

Altijd met `/usr/bin/python3` (de pyenv-Python heeft geen SSL):

- Plan bekijken, niets verwijderen: `/usr/bin/python3 -I scripts/nexus_docker_opruimen.py`
- Eén image: `--image pompkracht/cata`
- Uitvoeren: `--uitvoeren` (standaard hooguit 20, `--max N`)
- De taak van Fien nu draaien: `launchctl kickstart gui/$(id -u)/nl.crimsoncricket.fien-docker`

Een verwijderde tag komt niet terug. Is een oud image toch nodig, dan bouwt de release-workflow het
opnieuw vanaf de tag in git.
