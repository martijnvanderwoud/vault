---
description: Aanvullingen op de Dependabot-routine voor rostering-ui (YouTrack-gegevens, controle van tijdelijke ignore-regels)
repo: Flow-Cloud-Systems/rostering-ui
autonoom: true
---

# Dependabot-routine: rostering-ui

## Stap 0. YouTrack-issue

- YouTrack-project: `pompkracht-roepaas` (key `RPAAS`).
- Board: `Pompkracht Kanban Board`, sprint `Kanban workflow`.
- Titel parent: `Rostering UI - Dependabot upgrades <jaar> w<bereik>`.
- Titel subtask: `Rostering UI - apply Dependabot upgrades <jaar> w<week>`.
- Subsystem op parent en subtask: `rostering UI`.

## Stap 6. Openstaande wijzigingen via één PR

Controleer eerst, bij elke routine, of de tijdelijke `ignore`-regels in `.github/dependabot.yml`
weg kunnen (besloten 2026-12-21, RPAAS-564). Een regel die er niet meer staat, sla je over.

- **`typescript` (majors):** `typescript-eslint` ondersteunt TypeScript 7 nog niet.
  `npm view typescript-eslint@latest peerDependencies.typescript` gaf `>=4.8.4 <6.1.0`. Haal de
  regel weg zodra dat bereik TypeScript 7 toestaat.
- **`sass` (majors):** Bootstrap 5.3.9 compileert niet met Sass 2 (`Undefined operation
  "red(#0d6efd) > 0"`). Vergelijk `npm ls bootstrap --depth=0` met de Bootstrap-versie in het
  commentaar boven de regel. Is de geïnstalleerde versie nieuwer, haal de regel dan weg: de build
  van de volgende sass-PR van Dependabot laat zien of het werkt. Is die PR rood met dezelfde fout,
  zet de regel dan terug met de nieuwe Bootstrap-versie in het commentaar, en sluit de PR zoals in
  stap 6 van de skill.

Haal bij een regel ook het commentaar erboven weg, en laat geen leeg `ignore`-blok staan. Noem in
het verslag per regel of hij is gebleven of weg is, zonder `RUN_ATTENTION`.
