---
description: Logboek van het automatisch opruimen van oude Docker-tags in Nexus door Fien, stap voor stap
tags: [pompkracht, nexus, docker, fien]
cssclasses: [wide-page]
---

# Docker-images opruimen: logboek

Hoe [[docker-images-opruimen]] stap voor stap tot stand kwam. De beslissingen staan in
[[docker-images-opruimen-beslissingen]]. YouTrack: hoofdtaak PKI-1163 (Maintenance), met PKI-1164
(rol in infra) en PKI-1165 (taak van Fien) als subtaken.

## Aanleiding (07-12)

De Ward-check `pvc` (PKI-1162) meldde de PVC van Nexus (`prd-1/data-sonatype-nexus3-0` op
`pompkracht-prd-k3s-7`) op 85%. Oude Docker-images in `docker-repo` werden met de hand opgeruimd.

## Stap 1: rol in infra (07-12, PKI-1164)

Een rol die mag verwijderen in `docker-repo`, voor de gebruiker `repo-cleanup`. Done.

## Stap 2: tags in kaart (07-12)

`repo-cleanup` ziet 21 images met 119 tags. Elke tag is een eigen component met één manifest-asset
`/v2/<image>/manifests/<tag>`; de sha256 daarvan is de digest. `X.Y.Z` en zijn laatste `X.Y.Z-rc.N`
delen de digest, zoals verwacht. Geen develop- of commit-tags. Buiten het schema alleen
`pompkracht/argocd:3.1.7_4.6.10` en `pompkracht/diis:buildcache`; die werden bekende uitzonderingen.

## Stap 3: script en runner in plan-modus (07-12)

`scripts/nexus_docker_opruimen.py` en de taak `docker` in `scripts/fien_runner.py`. Het plan:
34 tags weg (bij 15 images de op twee na nieuwste productieversies met hun RC's), 85 blijven,
0 onbekend. `nexus.componenten()` kreeg zoekfilters (`name=`).

## Stap 4: test op één image (07-12)

Plan goedgekeurd door Martijn. `--image pompkracht/cata --uitvoeren --max 1` verwijderde
`4.14.1-rc.0`; `4.14.1`, met dezelfde digest, bleef staan. Nexus verwijdert een Docker-component dus
per tag, niet per digest. De controle na de verwijdering in het script vond geen andere verdwenen tags.

## Stap 5: launchd-job en eerste run (07-12)

Martijn installeerde `nl.crimsoncricket.fien-docker` (elke dag 8:10). De eerste run, met de hand
gestart om 14:10, verwijderde de overige 33 tags in 9 seconden: `done`, zonder aandachtspunten. Daarna
geeft het plan 85 tags die blijven en 0 die weg moeten. De ruimte komt vrij na de Nexus-taken "Docker
cleanup artifacts" en "Cleanup blob store".
