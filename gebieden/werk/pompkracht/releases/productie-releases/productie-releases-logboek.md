---
description: Logboek van het opbouwen en automatiseren van de productie-uitrol bij Pompkracht
tags: [pompkracht, release, productie]
cssclasses: [wide-page]
---

# Productie-uitrol: logboek

Hoe [[productie-releases]] tot stand kwam. De beslissingen die eruit volgden, staan in
[[productie-releases-beslissingen]].

## 2026-12-01, inventaris en stap 1

- Aanleiding: Hendrik heeft de release candidates van [[release-candidates-staging/staging-releases/2026-11-12|2026-11-12]]
  goedgekeurd.
- De vorige uitrol (2026-10-19) nagelopen. Per image-repo waren dat drie PR's: `release/X.Y.Z` →
  `master` ("Release X.Y.Z", merge commit), `release/X.Y.Z` → `develop` ("Merge release/X.Y.Z into
  develop") en `feature/next-version` → `develop` ("Update for next development version"). Daarna is
  de release branch weggehaald. `release.yml` op `master` tagt het RC-image als `X.Y.Z` (via
  `derive-release-tag.yml` en `docker-retag.yml`) en zet de git-tag.
- De versiebump verschilt per repo, en moet dus configuratie worden:
  - Maven en sbt: de volgende minor met `-SNAPSHOT`.
  - npm (`rostering-api`, en waarschijnlijk ook `rostering-ui` en `profile-presentation-ui`): de
    volgende minor zonder `-SNAPSHOT`, in `package.json` en `package-lock.json`.
  - `roep`, `portal` en `ats`: ook `*.app.version` / `*.application.version` in
    `src/main/resources/application.properties` (bij `roep` en `portal` met een vierde `.0`).
  - `rostering-api`: het base image in de `Dockerfile` weer los (`node:24`). Nog uitzoeken of dat
    bij de andere repo's met een gepind base image ook gebeurde.
- Infra vorige keer: één PR per issue vanaf `feature/<ISSUE>-release` naar `develop` (#931–#941),
  daarna `develop → staging → master` (#945). Productietags in `helm/vars/prd/prd-1/<map>/values.yaml`;
  bij `profile-presentation-ui` en `rostering-*` in `helm/charts/<repo>/values.yaml` en `Chart.yaml`.
- `scripts/productie_overzicht.py` gemaakt (alleen lezen, ongeveer 1,5 minuut), met hergebruik van
  `staging_overzicht.py` en `rc_tag` uit `staging_infra_pr.py`. `data/staging-repos.json` heeft per
  image-repo `productie` gekregen.
- Eerste versie meldde bij elke repo dat `master` commits heeft die niet in de release branch staan.
  Dat waren alleen de merge commits van eerdere releases (zonder bestandswijziging). Nu telt alleen
  een inhoudelijk verschil.
- Resultaat: [[uitrollen/2026-12-01|2026-12-01]]. Alle 13 image-repo's hebben een RC op de tip die
  gelijk is aan staging. 38 hoofdissues; PA-1078 (PKI-1089) en PKP-685 (PKP-781) hebben een subtaak
  die pas na de uitrol kan (feature flag in productie weghalen). `feature/PKP-940-release` gaat niet
  mee: PKP-940 is nog in ontwikkeling.
- Controle op Flyway-migraties toegevoegd aan stap 1 (punt van Martijn). Flyway zit in `ats`, `cata`,
  `iam`, `more` en `roep`: SQL als `V<X.Y.Z>.<n>__…sql`, en in `cata`, `iam` en `roep` ook Java als
  `V<X>_<Y>_<Z>_<n>__…java`. Getest op `ats` met tag `12.9.0` als release branch: `V12.10.0.0` werd
  `V12.11.0.0`, zoals toen met de hand in de versiebump. Bij deze uitrol is er niets te hernoemen.
- Waar de rename gebeurt: alleen als er iets te hernoemen is, eerst `origin/develop` in
  `feature/next-version` mergen en dan in dezelfde PR hernoemen. Voorgesteld en door Martijn akkoord
  bevonden.

## 2026-12-01, stap 2: `more` met de hand

- Clone in `~/productie-runs/more` (niet in `~/staging-runs`). `feature/next-version` vanaf
  `origin/release/3.16.0`, één commit "Update for next development version": `pom.xml` `3.16.0` →
  `3.17.0-SNAPSHOT`, `more.app.version` `3.16.0` → `3.17.0`. Een proefmerge met `develop`
  (`git merge-tree`) gaf geen conflict; behalve de versie gaat alleen de pin van het base image mee.
  Gepusht door Martijn.
- PR's #217 ("Release 3.16.0" naar `master`) en #218 ("Update for next development version" naar
  `develop`) tegelijk aangemaakt; checks na een paar minuten groen (GitFlow-validator en build).
  Op #217 stonden ook de oude checks van de pre-release-run van 13-11.
- #217 gemerged (merge commit, `--subject`). `release.yml` (run 46628471844) was groen: derive_tag vond
  `3.16.0-rc.0`, het image is hertagd en de git-tag `3.16.0` staat op merge commit `c1fa05e`.
- #218 gemerged (`eab9770`). `develop` staat op `3.17.0-SNAPSHOT`.
- GitHub verwijdert de head branch na de merge zelf (`delete_branch_on_merge` in `more`): `release/3.16.0`
  en `feature/next-version` waren daarna al weg. De stap "release branch weghalen" kan dus een controle
  worden in plaats van een actie, als dat in alle repo's zo staat.

## 2026-12-01, stap 2: `roep` met de hand

- `delete_branch_on_merge` staat in alle 13 image-repo's aan: release branch weghalen wordt een controle.
- `roep.app.version` op `release/7.29.0` was `7.29.0.1`, niet `7.29.0.0`: de cherry-pick van ROEP-1091
  (#221, voor rc.1) hoogde het vierde cijfer op. De `sed` miste dat; nu `7.\d+.\d+.\d+` → `7.30.0.0`.
- De proefmerge met `develop` gaf een conflict in `.github/workflows/develop.yml`. De cherry-pick zette
  `build_command` op `mvn verify jib:build -P develop,integration-tests`; `develop` had dezelfde regel
  (het origineel, #219) en had daarnaast `java_version` en `maven_version` weggehaald (ROEP-1083, #210).
  Opgelost met akkoord van Martijn: `origin/develop` gemerged in `feature/next-version`, `develop.yml`
  van `develop` genomen. Daarna verschilt de branch van `develop` alleen in de versie, de app-versie en
  de pin van het base image. Vastgelegd als regel.
- Les voor het script: een cherry-pick op de release branch (een fix na de infra-PR) geeft bijna altijd
  zo'n deelverzameling-conflict, en verandert de app-versie.- PR's #222 ("Release 7.29.0") en #223 (next version, met uitleg over de merge van `develop` in de
  beschrijving); checks groen na een paar minuten, beide `MERGEABLE CLEAN`. Gemerged door Martijn.
- `release.yml` (run 46630130560) groen, met `sourceTag: 7.29.0-rc.1`: bij meer RC's neemt
  `derive-release-tag.yml` inderdaad de hoogste op de tip. Git-tag `7.29.0` op `da1aabb`. #223 gemerged
  als `4f8c155`; branches door GitHub opgeruimd.

## 2026-12-01, stap 2: script `productie_releases.py`

- Versiebumps van vorige keer bij alle repo's nagelopen. Configuratie in `data/staging-repos.json`:
  `app_versie` (bestand en regex) bij de zes Maven-repo's, en `los` (de base image-ref voor develop)
  bij de soorten `node`, `node-slim` en `nginx-alpine`.
- Script gemaakt naar het model van `staging_release_branches.py`: klaarzetten zonder push (clones
  in `~/productie-runs`, state in `~/productie-runs/state.json`, sectie `releases` in de uitrolnotitie),
  daarna `--push` met per repo een eigen thread.
- Eerste klaarzet-run: negen repo's goed, `cata` en `notifications` met een conflict dat de regel "de
  ene kant bevat de andere" niet aankon:
  - `notifications`, `build.sbt`: `develop` veranderde `scalaVersion` (regel 1), de release de versie
    (regel 2). Naast elkaar liggende regels, voor git een conflict.
  - `cata`, `application.properties`: `develop` zette in PCATA-625 de app-versie op drie delen
    (`4.16.0`) en haalde de `fixed.version`-instellingen weg; de release zette dezelfde regel op
    `4.17.0.0`.
- Conflictoplossing uitgebreid: eerst een driewegmerge per regel zonder context (wijzigingen aan
  verschillende regels gaan allebei mee); raken beide kanten dezelfde versieregel, dan krijgt de regel
  van `develop` opnieuw de bump (`cata.app.version=4.17.0`, in het formaat van `develop`); pas daarna
  "de ene kant bevat de andere" (zo ging `roep`). Getest op alle drie. Daarna stonden alle elf klaar.
- Allow-regels voor `productie_overzicht.py` en `productie_releases.py` in `.claude/settings.json`: Claude
  mag die niet zelf toevoegen; zet Martijn er zelf in.
- Eerste echte `--push` (na de allow-regels en een herstart van de sessie): alle elf repo's in één run
  klaar, zonder fouten. 22 PR's aangemaakt en gemerged, `release.yml` overal groen, de tags `X.Y.Z` op de
  tip van `master`, en GitHub ruimde de branches overal op. Met `more` en `roep` staan alle 13 releases.

## 2026-12-01, stap 3: `productie_infra_pr.py`

- Gemaakt naar het model van `staging_infra_pr.py`; de rebase (`rebasen`) en de diff-controle komen daar
  ongewijzigd uit. Verschillen: de tag is de release-tag `X.Y.Z` op de tip van `master` (niet de RC),
  per repo meerdere regels (`productie` en `productie_regels`), de hoofdissues uit YouTrack (tag
  `release candidate`), branch `feature/production-release-<datum>`, state in `~/productie-runs/infra.json`.
- Droge run: PI-207, PKI-1106 en PKI-906 zonder conflict gerebased, 13 productietags in één commit (20
  bestanden), PKP-940 niet mee. Daarna echt: https://github.com/Flow-Cloud-Systems/infra/pull/1029.


## 2026-12-01, uitrol en stap 5: `productie_youtrack.py`

- #1029 per ongeluk gesquash-merged; Martijn heeft `develop` teruggezet (force push) en dezelfde inhoud als
  #1030 opnieuw gemerged, nu met een merge commit. Daarna `develop → staging → master` (#1031, #1032).
- Na de uitrol een opruiming door Martijn: PKIAM-847, de flag weg na de autorisatie in productie
  (`feature/PI-207-post-release`, #1033 → #1034 → #1035). PKI-1089 en PKP-781 (feature flags in productie) af.
- `scripts/productie_youtrack.py` gemaakt: droge run standaard, `--uitvoeren` voert uit en leest daarna terug.
  Droge run: 38 hoofdissues (2 Released, 36 Done), 242 subtaken van het bord, geen enkele blijft staan.
- Uitgevoerd met `--uitvoeren`: alle 38 zonder fout, de controle achteraf vond niets meer op het bord, geen
  tag en overal de juiste state. Het `remove Board …`-command werkt dus zoals verwacht.
- Skill `productie-release` gemaakt naar het model van `staging-release-candidates`: stoppunten na het
  overzicht, bij afwijkingen na het klaarzetten, na de infra-PR (uitrol en subtaken na de uitrol) en na
  de droge run van de opruiming. Hervatten via `state.json`, `infra.json` en de sectie YouTrack.

## 2026-12-15, `productie_youtrack.py` werkt ook het overzicht bij

- De notitie [[uitrollen/2026-12-01|2026-12-01]] meldde nog open subtaken bij PA-1078 en PKP-685, terwijl die
  op 2026-12-01 al af waren: het script verving alleen de sectie YouTrack. De notitie is met de hand bijgewerkt.
- Met `--uitvoeren` werkt het script nu ook de waarschuwing bovenaan en de kolom "Nog niet af" bij. Staat een
  hoofdissue niet zoals verwacht in de notitie, dan meldt de uitvoer dat.
- Opnieuw draaien (voor een hoofdissue dat bleef staan) verving de hele sectie YouTrack. Nu blijven eerdere
  opruimingen staan en komt de nieuwe eronder; alleen een droge run en de oude lijst "Blijven staan" vervallen.
