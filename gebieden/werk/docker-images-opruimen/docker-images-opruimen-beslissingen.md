---
description: Beslissingen achter het opruimen van oude Docker-tags in Nexus door Fien, met de reden erachter
tags: [pompkracht, nexus, docker, fien]
cssclasses: [wide-page]
---

# Docker-images opruimen: beslissingen

Waarom [[docker-images-opruimen]] werkt zoals het werkt. Hoe het zo gekomen is, staat in
[[docker-images-opruimen-logboek]].

## De regel

- **Twee productieversies met hun release candidates, plus alles daarboven (PKI-1163).** De vorige
  productieversie blijft voor een rollback. Release candidates boven de nieuwste productieversie
  kunnen op staging staan.
- **Sorteren op semver, niet op tijd.** Bij Docker zijn de tags gewone versies (`12.10.0` > `12.9.0`),
  anders dan de npm-develop-versies met een hash.
- **`latest` blijft altijd,** ook als hij naar een oud image wijst (bij de meeste images is `latest`
  uit 2025).
- **Nooit een tag met de digest van een tag die blijft.** De release-workflow tagt het RC-image ook
  als `X.Y.Z`, dus tags delen een digest. Nexus verwijdert per tag (getest op 07-12 met
  `cata:4.14.1-rc.0`, waarbij `4.14.1` bleef staan), maar de regel blijft als extra zekerheid.
- **Bekende uitzonderingen in het script, onbekende tags als aandachtspunt (07-12, Martijn).**
  `pompkracht/argocd:3.1.7_4.6.10` en `pompkracht/diis:buildcache` vallen buiten het schema. Als
  aandachtspunt zou elke dagelijkse run op mij wachten; daarom staan ze met reden in `BEKEND` en
  alleen in de tekst. Een nieuwe onbekende tag blijft staan en is wel een aandachtspunt.

## Veiligheid

- **Na elke verwijdering controleren.** Het script haalt de tags van het image opnieuw op en stopt
  als `failed` als er meer weg is dan de ene tag, of als de tag er nog staat.
- **Geen stille fouten.** Een component met meer of minder dan één manifest-asset, een onverwacht
  asset-pad of een ontbrekende digest of `blobCreated` stopt het plan als `failed`.

## Fien

- **Een derde taak van [[fien]], niet een nieuwe agent,** op dezelfde manier als `npm`: eigen
  launchd-job `nl.crimsoncricket.fien-docker` om 8:10, run-notitie per dag, `interval` `docker 4d`.
- **Hooguit 50 tags per run** (`--max-docker`), de oudste eerst; wat blijft liggen is een aandachtspunt.
- **Eén Nexus-gebruiker, een rol per repository** (`repo-cleanup`, zoals bij npm, zie
  [[npm-develop-versies-opruimen-beslissingen]]).
