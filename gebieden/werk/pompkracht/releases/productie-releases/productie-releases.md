---
description: Hoe een productie-uitrol bij Pompkracht verloopt, van goedgekeurde release candidates tot opgeruimd YouTrack-bord, met het proces, de stoppunten en waar alles staat
tags: [pompkracht, release, productie, routine]
cssclasses: [wide-page]
---

# Productie-uitrol

Het vervolg op [[release-candidates-staging]]. Zodra Hendrik de release candidates op staging heeft
goedgekeurd, worden de release branches afgerond: ze gaan naar `master` (CI tagt het RC-image dan als
release) en terug naar `develop`, met daarbij de versie voor de volgende ontwikkelronde. In infra gaan
alle productietags en de productieconfiguratie samen in één PR naar `develop`. Na de uitrol worden de
hoofdissues afgerond in YouTrack.

**Status:** gescript en gebruikt op 01-12. De skill is `productie-release` (`.claude/skills/productie-release/`);
de volgende uitrol is de eerste die er helemaal mee loopt.

## Het proces

```mermaid
flowchart TD
    s1["1. Overzicht<br>release branches, RC's, configuratie, hoofdissues"]
    c1{{"STOP<br>klopt dit met wat op staging is goedgekeurd?"}}
    s2["2. Releases afronden<br>per repo: master-PR en develop-PR, mergen na groene checks"]
    s3["3. Infra-PR<br>-release-branches en productietags"]
    h["conflict: ik los het op"]
    s4["4. Ik merge de infra-PR<br>en develop → staging → master"]
    c2{{"STOP<br>productie draait, subtaken na de uitrol gedaan"}}
    s5["5. YouTrack opruimen<br>Done/Released, van het bord, tag eraf"]
    s1 --> c1 --> s2 --> s3 --> s4 --> c2 --> s5
    s3 -.-> h -.-> s3
```

1. **Overzicht** (`scripts/productie_overzicht.py`). Per image-repo de open release branch, de hoogste
   RC op de tip, de tag op staging en die op productie. Een RC die niet gelijk is aan wat op staging
   staat, of een `master` met wijzigingen die niet in de release zitten, is een afwijking. Verder de
   `feature/<ISSUE>-release`-branches in infra en de hoofdissues met de tag `release candidate`, met de
   subtaken die nog niet af zijn. Dit is het enige stoppunt vóór de uitrol: daarna gaat alles door.
2. **Releases afronden**, per repo een eigen keten, alle repo's parallel:
   - PR `release/X.Y.Z` → `master` ("Release X.Y.Z"), merge commit zodra de checks groen zijn.
     `release.yml` tagt dan het RC-image op de tip als `X.Y.Z` en zet de git-tag. Er wordt niets
     opnieuw gebouwd.
   - Tegelijk: `feature/next-version` vanaf de release branch, met de versie voor de volgende ronde,
     als PR naar `develop` ("Update for next development version"), merge commit zodra de checks
     groen zijn. Dat is de merge van de release naar `develop` en de versiebump in één, zoals bij
     `axon-stomp-event-publishing`.
     Vindt stap 1 een Flyway-migratie die alleen in `develop` staat met de versie van deze release,
     dan wordt eerst `origin/develop` in `feature/next-version` gemerged en de migratie in dezelfde PR
     hernoemd naar de volgende versie.
     Ook een conflict met `develop` wordt zo opgelost: `origin/develop` mergen in `feature/next-version`.
     Het script doet dat alleen zelf als de ene kant de andere al bevat; anders stopt die repo.
   - Als beide gemerged zijn: de release branch weg.

   Frontends doen niet mee: die zijn al gereleased en zitten in de images.
3. **Infra-PR.** `feature/production-release-<datum>` vanaf `develop`, met de `-release`-branches van de
   hoofdissues erop gerebased en één commit met alle productietags. Wacht alleen op de release-tags uit
   stap 2. Een conflict (vaak in versleutelde secrets) los ik zelf op.
4. **Uitrollen.** De infra-PR en daarna `develop → staging → master` in infra merge ik zelf.
5. **YouTrack opruimen**, na het tweede stoppunt. Per hoofdissue met de tag `release candidate`: de
   subtaken die af zijn gaan van het bord. Zijn alle subtaken af, dan krijgt het hoofdissue `Released`
   (Feature, Bug) of `Done` (Maintenance, Support, Task), gaat de tag eraf en gaat het van het bord.
   Met een open subtaak blijft het hoofdissue staan, met de tag.

## Waar alles staat

| Wat | Waar |
| --- | --- |
| Scripts | `scripts/productie_overzicht.py` (stap 1), `productie_releases.py` (stap 2), `productie_infra_pr.py` (stap 3), `productie_youtrack.py` (opruiming, droog tenzij `--uitvoeren`) |
| Clones en state | `~/productie-runs/` (`state.json`, `infra.json`) |
| Repo's en productiebestanden | `data/staging-repos.json`, per repo `productie` |
| Uitrolnotities | `uitrollen/<datum>.md` in deze map, bijvoorbeeld [[uitrollen/2026-12-01\|2026-12-01]] |
| Productietags in infra | `helm/vars/prd/prd-1/<map>/values.yaml`; bij `profile-presentation-ui` en `rostering-*` in de chart: `helm/charts/<repo>/values.yaml` en `Chart.yaml` |

## Meer

- [[productie-releases-beslissingen]]: waarom het zo werkt.
- [[productie-releases-logboek]]: hoe het tot stand kwam.
