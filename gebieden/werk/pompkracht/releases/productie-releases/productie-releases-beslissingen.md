---
description: Beslissingen achter de productie-uitrol bij Pompkracht
tags: [pompkracht, release, productie]
cssclasses: [wide-page]
---

# Productie-uitrol: beslissingen

Waarom [[productie-releases]] werkt zoals het werkt. Hoe het zo gekomen is, staat in
[[productie-releases-logboek]]. Veel volgt uit [[release-candidates-staging-beslissingen]].

- **Zelfde opzet als de release candidates** (besloten 2026-12-01): stappen per repo plus één
  infra-PR, eerst stap 1 als script, daarna een paar repo's met de hand, dan steeds meer automatiseren.
  Wat parallel kan, loopt parallel; elke taak wacht alleen op wat hij echt nodig heeft.
- **Eén stoppunt vóór de uitrol, niet één per repo** (besloten 2026-12-01). Na akkoord op het overzicht
  van stap 1 mergen de scripts zelf alle PR's in de repo's (naar `master` en naar `develop`) zodra de
  checks groen zijn.
- **Release naar `develop` en versiebump in één PR** (besloten 2026-12-01). `feature/next-version`
  vanaf de release branch, met de versiebump, als PR naar `develop`, gemerged met een merge commit.
  Dat scheelt een PR en een build ten opzichte van de oude werkwijze (eerst "Merge release/X.Y.Z into
  develop", dan een aparte versiebump-PR). Zo werkt het ook al bij `axon-stomp-event-publishing`.
- **Naar `master` met een merge commit, vanaf de release branch zelf.** `derive-release-tag.yml` zoekt
  de PR bij de merge commit en neemt de hoogste RC-tag op de tip van de gemergde branch. Daarom mag er
  op de release branch niets meer bij na de laatste RC.
- **Eén infra-PR met alle productietags en alle configuratie** (besloten 2026-12-01), naar `develop`,
  zoals bij de release candidates. Niet meer één PR per issue. De infra-PR en `develop → staging →
  master` merge ik zelf.
- **Frontends doen niet mee.** Die zijn bij de release candidates al gereleased en zitten in de images.
- **De tag `release candidate` gaat eraf bij het opruimen** (besloten 2026-12-01): het is dan geen
  candidate meer maar een release.
- **YouTrack opruimen na een tweede stoppunt** (besloten 2026-12-01). Sommige subtaken moeten na de
  uitrol nog gebeuren (zoals een feature flag in productie weghalen). Pas als ik zeg dat die af zijn,
  ruimt het script op. Een hoofdissue met een open subtaak blijft op het bord.
- **Doel-state:** `Released` voor Feature en Bug, `Done` voor Maintenance, Support en Task. Alle
  Pompkracht-projecten hebben dezelfde states.
- **Wat er naar productie gaat, is wat op staging staat.** Stap 1 vergelijkt de RC op de tip van elke
  release branch met de tag op branch `staging` van infra.
- **Productiebestanden per repo in `data/staging-repos.json`** (onder `productie`), met de regels
  bovenaan in `productie_regels`. Bij `profile-presentation-ui` en de `rostering`-repo's staat de
  productietag in de chart zelf (`values.yaml` en `Chart.yaml`, `version` en `appVersion`), niet in
  `helm/vars/prd/prd-1`. Geen aparte repolijst voor productie.
- **Flyway-migraties die alleen in `develop` staan, krijgen de versie van de volgende release**
  (besloten 2026-12-01). Zo'n migratie is meestal doorgenummerd met de versie die nu naar productie
  gaat, maar zit niet in de release. Stap 1 controleert dat per repo (`release/X.Y.Z...develop`, SQL en
  Java, versie tot en met X.Y.Z) en zet de nieuwe naam in de notitie. Bij een Java-migratie moet de
  klassenaam mee. Meestal is er niets te hernoemen; bij `ats` gebeurde het bij 12.9.0 wel.
- **De rename gebeurt in `feature/next-version`, na een merge van `develop`** (besloten 2026-12-01).
  `feature/next-version` begint op de release branch, waar de migratie niet in staat. Alleen als stap 1
  iets te hernoemen vindt, wordt eerst `origin/develop` in `feature/next-version` gemerged en daarna in
  dezelfde PR hernoemd (`git mv`, bij Java ook de klassenaam). Zonder rename blijft de branch zonder die
  merge.
- **Een conflict met `develop` wordt in `feature/next-version` opgelost** (besloten 2026-12-01). Gaat
  de merge naar `develop` niet schoon (proef met `git merge-tree`), dan wordt `origin/develop` in
  `feature/next-version` gemerged en daar opgelost, zodat het bij één conflictvrije PR blijft. Het
  script lost het alleen zelf op als de ene kant een deelverzameling is van de andere (bijvoorbeeld een
  cherry-pick op de release branch waarvan het origineel in `develop` staat, met daar nog meer
  wijzigingen in hetzelfde bestand). Anders stopt het bij die repo en legt het het conflict voor.
- **De volgende app-versie begint op `.0`**: `roep.app.version=7.29.0.1` (opgehoogd door een
  cherry-pick op de release branch) wordt `7.30.0.0`. Het vierde cijfer telt binnen een release.
- **Een `master` met wijzigingen die niet in de release zitten, stopt de uitrol van die repo**
  (besloten 2026-12-14). Zo'n conflict oplossen tijdens de productie-uitrol geeft een commit op de
  release branch, dus een nieuwe build, en die tag gaat via Nexus naar productie zonder op staging te
  zijn getest. Eerst gaat master in de release branch, dan de nieuwe RC naar staging, pas daarna naar
  productie. De staging-uitrol voorkomt dit nu met proefmerges naar master vóór de infra-PR (zie
  [[release-candidates-staging-logboek]]); de waarschuwing in stap 1 blijft het vangnet voor een
  hotfix na de staging-uitrol. Staat in het stoppunt van stap 1 van de skill.
- **Na de merge van de infra-PR worden de gemergede `-release`-branches opgeruimd** (besloten
  2026-12-14, nog te bouwen). Op 14-12 stonden `feature/PKI-1106-release` en `feature/PKI-906-release`
  nog in infra, terwijl die hoofdissues al in productie waren. Net als stap 6 bij staging
  (`staging_infra_pr.py --opruimen`): eerst droog, alleen als de PR gemerged is met de gepushte head
  en de branch sinds de PR niet veranderd is, en een uitrol is pas af als alles is opgeruimd. Bij het
  bouwen ook die twee branches opruimen. Volgende stap in [[vault-roadmap]].
