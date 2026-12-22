---
description: Extra stappen van de Dependabot-routine voor profile-presentation-design (GitFlow met release naar master)
repo: Flow-Cloud-Systems/profile-presentation-design
autonoom: true
---

# Dependabot-routine: profile-presentation-design

Base branch: `develop`. Releases gaan via een PR van `develop` naar `master`.

## Stap 0. YouTrack-issue

- YouTrack-project: `pompkracht-ui-components` (key `PRC`).
- Board: `Pompkracht Kanban Board`, sprint `Kanban workflow`.
- Parent: geen. De taak wordt direct aangemaakt, zonder parent.
- Titel subtask: `Profile presentation design - apply Dependabot upgrades <jaar> w<week>`.

## Stap 4. Schone install

- Build: `npm run build-library`. Er is geen script `build`.

## Stap 6. Openstaande wijzigingen via één PR

Controleer eerst, bij elke routine, of de tijdelijke `ignore`-regels in `.github/dependabot.yml`
weg kunnen. Een regel die er niet meer staat, sla je over.

- **`sass-embedded` (majors):** vite ondersteunt sass-embedded 2 nog niet (besloten 2026-12-22,
  PRC-76, na de revert van #87 in #89). `npm view vite@latest peerDependencies.sass-embedded`
  gaf `^1.70.0`. Haal de regel weg zodra dat bereik sass-embedded 2 toestaat. De
  `Check dependency tree`-stap in de PR-build (`npm ls --all`, PKI-1186) laat bij de volgende
  sass-embedded-PR van Dependabot zien of de boom klopt.

Haal bij een regel ook het commentaar erboven weg, en laat geen leeg `ignore`-blok staan. Noem in
het verslag per regel of hij is gebleven of weg is, zonder `RUN_ATTENTION`.

## Stap 7. Projectstappen

### Release-PR

Bekijk wat er op `develop` staat en nog niet op `master`:

```bash
git fetch -q origin
git log --oneline origin/master..origin/develop
```

Is die lijst leeg, leg het mij dan voor. Autonoom: verslag, en sla de rest van stap 7
over. Anders maak je een PR van `develop` naar
`master`, met als titel `Release <versie>`, de versie uit `package.json`. Noem in de
beschrijving alle commits uit de lijst.

### Volgende development-versie

Doe dit terwijl de checks van de release-PR lopen.

```bash
git switch -c feature/next-version
```

Hoog de minor-versie in `package.json` op, bijvoorbeeld 2.6.0 naar 2.7.0. Het bestand
springt in met twee spaties. Draai daarna `npm install`, zodat `package-lock.json`
meegaat. Controleer met `git diff` dat alleen de versieregels wijzigen: één in
`package.json`, twee in `package-lock.json`. Wijzigt er meer, leg het mij dan voor. Autonoom: stop.

Commit, push en maak een PR naar `develop`, met als titel
`Update for next development version`.

### Mergen

Wacht tot beide PR's groen zijn en controleer de status opnieuw zoals in stap 1. De
release-PR heeft meer checks dan een gewone PR, omdat de push-build van `develop`
meetelt.

Merge eerst de release-PR. De head daarvan is `develop` zelf, dus als de versiebump
eerder gemerged wordt, komt die in de release terecht.

```bash
gh pr merge <release-pr> --merge --subject "Release <versie>" --body ""
gh pr merge <versiebump-pr> --squash
```

De release-PR krijgt een merge commit, zonder squash, met alleen de titel als bericht.

### Opruimen

```bash
git switch develop
git pull --ff-only origin develop
git branch -d feature/next-version
git fetch --prune
git fetch origin master:master
```

De laatste regel werkt de lokale `master` bij zonder die uit te checken.

## Stap 8. Build op de base branch

Volg de build op `develop` (workflow `Develop build`) en ook die op `master` (workflow
`Master build`).
