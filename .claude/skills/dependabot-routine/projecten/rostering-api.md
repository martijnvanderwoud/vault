---
description: Aanvullingen op de Dependabot-routine voor rostering-api (Gradle-codegen)
repo: Flow-Cloud-Systems/rostering-api
autonoom: true
---

# Dependabot-routine: rostering-api

Base branch: `develop`. Een PR heeft 3 checks: `Validate GitFlow Branch Rules`,
`codegen / build` en `node-build / build`. `/codegen` is een Gradle-project met wrapper.

## Stap 0. YouTrack-issue

- YouTrack-project: `pompkracht-roepaas` (key `RPAAS`).
- Board: `Pompkracht Kanban Board`, sprint `Kanban workflow`.
- Titel parent: `Rostering API - Dependabot upgrades <jaar> w<bereik>`.
- Titel subtask: `Rostering API - apply Dependabot upgrades <jaar> w<week>`.
- Subsystem op parent en subtask: `rostering API`.

## Stap 3. `.sdkmanrc` bijwerken

Dependabot werkt de wrapper in `/codegen` bij, maar niet `.sdkmanrc`. Neem voor Gradle
daarom de versie over uit `codegen/gradle/wrapper/gradle-wrapper.properties`, ook als dat
een nieuwe major is, in plaats van de nieuwste versie bij SDKMAN. Voor Java geldt de
regel uit de skill.

CI en `npm run codegen` draaien `./gradlew`, dus de wrapper. Zo staat in `.sdkmanrc`
dezelfde Gradle-versie als die CI test.

## Stap 8. Build op de base branch

Volg de build op `develop` (workflow `Develop build`).
