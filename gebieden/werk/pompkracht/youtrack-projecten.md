---
description: De repo's van Pompkracht en het YouTrack-project (met key) waar ze bij horen - de repo's uit de Dependabot-routine, en de gedeelde workflows in .github (PKI)
tags: [pompkracht, youtrack, dependabot]
---

# YouTrack-projecten per repo

Details per repo staan in `.claude/skills/dependabot-routine/projecten/<repo>.md`. Zonder
`diis` en `infra`, die doen niet mee aan de routine.
`notifications` is een Scala-project en gebruikt Scala Steward in plaats van Dependabot.

| Repo | Key | YouTrack-project |
| --- | --- | --- |
| `ats` | PA | pompkracht-ats |
| `axon-stomp-event-publishing` | PMD | pomkracht-maven-dependencies |
| `cata` | PCATA | pompkracht-cata |
| `iam` | PKIAM | pompkracht-iam |
| `iam-login-ui` | PKIAM | pompkracht-iam |
| `insights` | PI | pompkracht-insights |
| `more` | PM | pompkracht-more |
| `notifications` | PN | pompkracht-notifications |
| `portal` | PKP | pompkracht-portal |
| `portal-employee-ui` | PKP | pompkracht-portal |
| `portal-enrollment-ui` | PKP | pompkracht-portal |
| `portal-ui-common` | PKP | pompkracht-portal |
| `portal-worker-ui` | PKP | pompkracht-portal |
| `profile-presentation-design` | PRC | pompkracht-ui-components |
| `profile-presentation-ui` | PPP | pompkracht-profile-presentation-ui |
| `react-notifications` | PRC | pompkracht-ui-components |
| `roep` | ROEP | pompkracht-roep |
| `rostering-api` | RPAAS | pompkracht-roepaas |
| `rostering-application` | RPAAS | pompkracht-roepaas |
| `rostering-engine` | RPAAS | pompkracht-roepaas |
| `rostering-ui` | RPAAS | pompkracht-roepaas |

## Buiten de Dependabot-routine

| Repo | Key | YouTrack-project |
| --- | --- | --- |
| `.github` | PKI | pompkracht-infra |

`.github` bevat de gedeelde workflows van de organisatie (`jvm-build.yml`, `node-build.yml`), die de
repo's aanroepen met `@master`. Een merge daar geldt dus meteen voor alle aanroepers. Wijzigingen
erin horen bij PKI, zoals PKI-1141 (Java- en Maven-versie uit `.sdkmanrc`) en PKI-1186 (`npm ls`
in `node-build.yml`). Vastgelegd op 22-12-2026.
