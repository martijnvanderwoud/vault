---
description: Aanvullingen op de Dependabot-routine voor portal-employee-ui (YouTrack-gegevens)
repo: Flow-Cloud-Systems/portal-employee-ui
autonoom: true
daypilot: daypilot-pro-react
daypilot_licentie_tot: 2027-05-03
---

# Dependabot-routine: portal-employee-ui

## Stap 0. YouTrack-issue

- YouTrack-project: `pompkracht-portal` (key `PKP`).
- Board: `Pompkracht Kanban Board`, sprint `Kanban workflow`.
- Titel parent: `Dependabot upgrades <jaar> w<bereik>`.
- Titel subtask: `Employee UI - apply Dependabot upgrades <jaar> w<week>`.

## DayPilot

Voor de DayPilot-run (`daypilot=<versie>`, zie `DayPilot-run` in de skill).

- Titel subtask: `Employee UI - update DayPilot Pro to <versie>`.
- Het repack-script is `scripts/repack-daypilot.mjs` (`just repack-daypilot`); de README beschrijft
  de handmatige update onder `DayPilot Pro React`.
- De `build_command` in `.github/workflows/pr.yml` is `npm run build` en daarna
  `npm run build:profile-presentation`. `npm run build` draait ook lint, typecheck en de tests.
