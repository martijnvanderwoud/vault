---
description: Beslissingen achter het opruimen van oude npm-develop-versies in Nexus door Fien, met de reden erachter
tags: [pompkracht, nexus, npm, fien]
cssclasses: [wide-page]
---

# npm-develop-versies opruimen: beslissingen

Waarom [[npm-develop-versies-opruimen]] werkt zoals het werkt. Hoe het zo gekomen is, staat in
[[npm-develop-versies-opruimen-logboek]].

## De regel

- **Releases, de 3 nieuwste develop-versies en versies met een dist-tag blijven (20-11).** Alle
  andere `-develop.`-versies gaan weg, ook als de bijbehorende release nog niet uit is.
- **Sorteren op publicatietijd, niet op semver.** `-develop.<hash>` sorteert op de hash, niet op de
  bouwtijd. De tijden komen uit de npm-metadata van Nexus zelf (`/repository/npm-repo/<package>`),
  niet uit `npm view`.
- **Geen controle op lock files:** de CI van de frontends werkt de lock files automatisch bij zodra
  er een nieuwe develop-versie is gepubliceerd (Martijn, 20-11).

## Waarom een script en geen cleanup-policy

- **Geen cleanup-policy van Nexus.** "Retain last N versions" vraagt Nexus Pro met PostgreSQL
  (3.95.4 of later) en sorteert npm-versies op semver. Policies op leeftijd in Community Edition
  ruimen bij een stilliggend project ook de laatste develop-builds op.
- **Een script in de vault met een plan-modus**, `--uitvoeren` en `--max`, zoals
  `logmytime_taken_archiveren.py`, en daarna als taak van een bestaande agent, [[fien]] (ruimt op
  wat af is), in plaats van een nieuwe agent.

## Toegang

- **Servicegebruiker via infra, niet met de hand:** rol `nx-npm-cleanup` (browse, read en delete op
  `npm-repo`) en gebruiker `repo-cleanup` in `helm/charts/sonatype/values.yaml` (PKI-1142). Het
  npm-token werkt niet op de REST API, daarvoor is een Nexus-gebruiker nodig.
- **Eén gebruiker voor alle opruimtaken, een rol per repository.** De Docker-opruiming kreeg
  een eigen rol op dezelfde gebruiker (PKI-1164, zie [[docker-images-opruimen]]).
- **Geen recht `edit` (20-11).** Het recht om dist-tags te zetten (PKI-1143) werkte wel voor andere
  tags, maar Nexus weigert `latest` altijd. Andere tags hoeven niet hersteld te worden, want het
  script verwijdert nooit een versie met een dist-tag. Het recht ging weer weg (PKI-1144), ook omdat
  `edit` waarschijnlijk ook `npm publish` toestaat.

## `latest`

- **Het verschuiven van `latest` accepteren (20-11).** Nexus zet `latest` bij verwijderen op de
  hoogste versie volgens semver (bug nexus-public #437) en laat het niet terugzetten. De builds, de
  RC-skill en Dependabot gebruiken `latest` niet, en elke release zet het weer goed
  (`npm publish --tag latest`).
- **Melden, niet als aandachtspunt.** Het script legt de dist-tags vóór het verwijderen vast, haalt
  na elke verwijdering de metadata opnieuw op en meldt per veranderde tag een regel. Een verschoven
  `latest` is verwacht en staat alleen in de tekst. Verandert een andere tag, dan stopt het script:
  dat zou betekenen dat de regel niet klopt.
- **Upgrade van Nexus los:** de fix zou in 3.92 zitten (onbevestigd), als Task PKI-1146 op het bord.

## Fien

- **Dagelijks in plaats van wekelijks (23-11, Martijn),** als eigen launchd-job
  `nl.crimsoncricket.fien-npm` om 8:05, los van `taken` op maandag. Mislukt de ene, dan draait de
  andere toch.
- **Hooguit 50 versies per run** (`--max-npm`); wat blijft liggen is een aandachtspunt.
- **Een run-notitie per dag,** want een notitie per week zou elke dag de verwijderde versies van de
  vorige dag overschrijven. De notities staan in de runs-map van Fien
  (`gebieden/werk/uren/logmytime-taken-archiveren/runs/`), want `runs` in [[fien]] is één map per agent.
- **Interval per onderwerp:** `npm 4d` overbrugt een weekend met de laptop uit, zonder dat een
  stilgevallen `taken`-job onzichtbaar wordt. Zie [[agents-dashboard-beslissingen]].
- **Afgerond na een week dagelijkse runs zonder aandachtspunten** (24-11 t/m 01-12).
