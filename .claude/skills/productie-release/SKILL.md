---
name: productie-release
description: Brengt bij Pompkracht de goedgekeurde release candidates van staging naar productie - het overzicht van releases, infra-branches en hoofdissues maken, per image-repo de release naar master en de versiebump naar develop klaarzetten, pushen en mergen, de infra-PR met alle productietags en configuratie maken, en na de uitrol YouTrack opruimen (Done/Released, van het bord, tag `release candidate` eraf). Gebruik deze skill zodra ik vraag om een productie-uitrol of productierelease voor te bereiden, de release candidates naar productie te brengen, releases af te ronden na goedkeuring van staging, YouTrack op te ruimen na een productie-uitrol, of een gepauzeerde productie-uitrol te hervatten, ook als ik het woord skill niet gebruik. Niet voor release candidates op staging (dat is staging-release-candidates), niet voor het mergen van de infra-PR of de uitrol in infra, en niet voor vragen over één losse repo.
---

# Productie-uitrol

Draai vanuit `~/vault`. Alle stappen gaan via scripts in `scripts/`; jij start ze, leest hun
uitvoer en legt de stoppunten aan mij voor. Het proces in het kort: [[productie-releases]]; de
beslissingen erachter: [[productie-releases-beslissingen]].

Uitgangspunt: voer alleen uit wat hieronder als regel staat. Een situatie zonder regel leg je
aan mij voor met wat je ziet. Ga nooit om een fout van een script heen.

## Regels

- **Nooit zelf pushen, mergen of taggen.** Geen `git push`, `gh pr merge` of YouTrack-command
  met de hand: alleen de scripts doen dat, binnen hun eigen controles. De allow-regels in
  `.claude/settings.json` staan daarom op de scripts, niet op git.
- **De infra-PR en `develop → staging → master` in infra merge ik zelf.**
- **Wijzig niets in `~/productie-runs`** of `~/staging-runs`, behalve als ik het vraag. Een
  conflict in de infra-PR los ik zelf op.
- **Wijzig de scripts of `data/staging-repos.json` niet midden in een uitrol** zonder het
  eerst voor te leggen. Een bug noteer je en leg je voor, met een voorstel.
- **De uitrolnotitie is de plek van de stoppunten.** De secties tussen `<!-- …:start -->`- en
  `<!-- …:eind -->`-markers schrijven de scripts; bewerk die niet.
- **Lange stappen op de achtergrond.** Stap 1 duurt ongeveer 1,5 minuut, stap 2 met `--push`
  tot een halfuur. Start ze met `run_in_background` en wacht op de melding; poll niet.
- Wat de scripts op GitHub en in YouTrack zetten, is Engels; dat regelen de scripts zelf.

## Uitrolnotitie

De uitrolnotitie is `gebieden/werk/pompkracht/releases/productie-releases/uitrollen/<datum>.md`, met `<datum>` de dag
van stap 1. Bepaal bij de start eerst of er nog een uitrol loopt. Neem de nieuwste notitie in die
map en kijk of de opruiming van YouTrack er al in staat:

```bash
ls gebieden/werk/pompkracht/releases/productie-releases/uitrollen/ | grep -E '^[0-9]{4}-[0-9]{2}-[0-9]{2}\.md$' | tail -1
grep -c '^Opgeruimd op ' gebieden/werk/pompkracht/releases/productie-releases/uitrollen/<nieuwste>.md
```

- **Geen notitie, of de opruiming staat erin (1):** de vorige uitrol is af. Begin een nieuwe bij
  stap 1, met `<datum>` = `date +%F`.
- **De opruiming staat er niet in (0):** die uitrol loopt nog, ook als hij van een eerdere dag is.
  Ga verder in die notitie, met die datum, via `Hervatten`. Meld dat eerst. Wil ik toch een nieuwe
  uitrol beginnen, dan zeg ik dat.

## 1. Overzicht

Staat de uitrolnotitie van vandaag er al, draai dit dan niet zonder mijn akkoord:
`productie_overzicht.py --uit` overschrijft het hele bestand, ook de secties van de latere stappen.

```bash
/usr/bin/python3 -I scripts/productie_overzicht.py --uit gebieden/werk/pompkracht/releases/productie-releases/uitrollen/<datum>.md
```

Het script leest alleen (GitHub en YouTrack) en linkt de nieuwste notitie van de release
candidates; een andere kies je met `--rc <datum>`.

**Stoppunt.** Dit is het enige stoppunt vóór de uitrol: daarna mergen de scripts zelf. Leg voor,
kort:

- de waarschuwingen bovenaan: een RC op de tip die niet gelijk is aan wat op staging staat, een
  `master` met wijzigingen die niet in de release zitten, productiebestanden die elkaar
  tegenspreken. Een `master` met wijzigingen die niet in de release zitten (vaak een hotfix na de
  staging-uitrol) stopt de uitrol van die repo: los het nooit op tijdens de productie-uitrol, want
  een commit op de release branch geeft een build die niet op staging is getest. Eerst merge ik
  master in de release branch, dan gaat de nieuwe RC naar staging, en pas daarna naar productie;
- per repo de release (productie nu → straks) en de bron-RC als dat niet `rc.0` is;
- Flyway-migraties die hernoemd worden en open PR's op de release branches;
- de `-release`-branches in infra, en welke **niet** meegaan omdat hun hoofdissue de tag
  `release candidate` niet heeft (zoals een issue dat nog in ontwikkeling is);
- het aantal hoofdissues, en de hoofdissues met een subtaak die nog niet af is: vaak werk dat pas
  na de uitrol kan, zoals een feature flag in productie weghalen.

Ga pas verder als ik akkoord geef.

## 2. Releases afronden

Eerst klaarzetten (pusht niets, een paar minuten):

```bash
/usr/bin/python3 -I scripts/productie_releases.py --uit gebieden/werk/pompkracht/releases/productie-releases/uitrollen/<datum>.md
```

Per repo maakt dit in `~/productie-runs/<repo>` `feature/next-version` vanaf de release branch met
de versiebump, merget zo nodig `origin/develop` erin (conflict of Flyway-rename) en controleert de
diff. Lees de sectie Releases in de uitrolnotitie.

- **Geen afwijkingen:** ga zonder stoppunt door met `--push`.
- **Afwijkingen:** leg ze voor, per repo met de reden, en wacht. Een conflict dat het script niet
  zelf kon oplossen (alleen als de ene kant de andere bevat, of als het een versieregel is) los je
  niet zelf op. Na mijn akkoord kan de rest door: `--push` slaat repo's met een fout over.

Wil ik een diff zien, toon dan:

```bash
git -C ~/productie-runs/<repo> diff origin/develop..feature/next-version
```

Daarna, op de achtergrond:

```bash
/usr/bin/python3 -I scripts/productie_releases.py --push --uit gebieden/werk/pompkracht/releases/productie-releases/uitrollen/<datum>.md
```

Elke repo in een eigen thread: controles, push van `feature/next-version`, de PR's "Release X.Y.Z"
(→ `master`) en "Update for next development version" (→ `develop`), mergen met een merge commit
zodra de checks groen zijn, `release.yml` volgen tot de tag `X.Y.Z` op de merge commit staat, en
controleren dat GitHub de branches heeft opgeruimd. Een herstart gaat met hetzelfde commando; het
slaat over wat al klaar is. Alleen bepaalde repo's: `--repos A,B`.

Meld daarna per repo de release en de PR's, en elke repo met een fout of een rode run (met de
link). Zonder fouten ga je door naar stap 3; een fout leg je voor.

## 3. Infra-PR

De eerste keer in een uitrol met `--opnieuw`: `~/productie-runs/infra.json` bevat anders nog de
stand van de vorige uitrol.

```bash
/usr/bin/python3 -I scripts/productie_infra_pr.py --opnieuw --uit gebieden/werk/pompkracht/releases/productie-releases/uitrollen/<datum>.md
```

Het script rebaset de `-release`-branches van de getagde hoofdissues op een nieuwe
`feature/production-release-<datum>`, zet in één commit alle productietags (de release-tag op de
tip van `master`), pusht en maakt de PR naar `develop`. Geen stoppunt als alles slaagt. Wil je
eerst zien wat het doet, dan kan `--droog` (pusht niet, geen PR).

**Bij een conflict** stopt het script. Leg voor welke branch en welke bestanden, en wacht. Ik los
het op in `~/productie-runs/infra` (vaak in versleutelde secrets-bestanden: los het nooit zelf op)
en rond af met `git rebase --continue`. Zeg ik dat het klaar is, draai dan hetzelfde commando
**zonder** `--opnieuw`: het gaat verder waar het was.

Faalt het script om een andere reden (bijvoorbeeld geen release-tag op de tip van `master`), leg
dat dan voor.

## 4. Uitrollen

**Stoppunt.** Meld:

- de link naar de infra-PR (uit de sectie Infra-PR van de uitrolnotitie), met de productietags en
  de gerebasede branches;
- dat mergen en `develop → staging → master` aan mij zijn;
- de subtaken die na de uitrol nog moeten (uit stap 1), met hun hoofdissue.

Wacht tot ik zeg dat productie draait en dat die subtaken af zijn. Ruim YouTrack niet eerder op.

## 5. YouTrack opruimen

Eerst droog (wijzigt niets, schrijft de sectie YouTrack in de uitrolnotitie):

```bash
/usr/bin/python3 -I scripts/productie_youtrack.py --uit gebieden/werk/pompkracht/releases/productie-releases/uitrollen/<datum>.md
```

**Stoppunt.** Leg voor: het aantal hoofdissues naar Released en naar Done (met de Released-issues
bij naam), het aantal subtaken dat van het bord gaat, hoofdissues die alleen de tag kwijtraken
omdat ze al af zijn en niet op het bord staan, en de hoofdissues die blijven staan omdat een
subtaak nog open is (met die subtaak). Na mijn akkoord:

```bash
/usr/bin/python3 -I scripts/productie_youtrack.py --uitvoeren --uit gebieden/werk/pompkracht/releases/productie-releases/uitrollen/<datum>.md
```

Het script leest daarna terug wat er nog op het bord staat, welke issues de tag nog hebben en of
de state klopt; problemen staan in de notitie en in de uitvoer. Het werkt ook de waarschuwing
bovenaan de notitie en de kolom "Nog niet af" bij voor subtaken die sinds het overzicht af zijn.
Meldingen die beginnen met "overzicht in de notitie" betekenen dat dit niet lukte: leg ze aan me voor.

Bleef er een hoofdissue staan met een open subtaak, dan houdt het de tag. Ruim het later op door
het script opnieuw te draaien (eerst droog) zodra ik zeg dat de subtaak af is. De eerdere opruiming
blijft in de notitie staan, de nieuwe komt eronder.

## 6. Afsluiten

Eindig met:

- de releases per repo en de infra-PR;
- wat er in YouTrack is gebeurd, en wat bleef staan;
- wat je onderweg tegenkwam aan bugs of verbeterpunten in de scripts, als voorstel.

Commit niets: de SessionEnd-hook commit de uitrolnotitie.

## Hervatten

Loopt er nog een uitrol (zie `Uitrolnotitie`), of vraag ik om er een te hervatten, bepaal dan
de stap uit de state en de notitie:

```bash
jq -c '{datum, repos: (.repos|map_values({versie, gepusht, klaar, fout}))}' ~/productie-runs/state.json
jq -c '{datum, pr, rc: [.rc[]|{branch,status}]}' ~/productie-runs/infra.json
grep -E '^(Droge run van|Opgeruimd op) ' gebieden/werk/pompkracht/releases/productie-releases/uitrollen/<datum>.md
```

- De datum in `state.json` ligt vóór die van de uitrolnotitie: dat is nog de state van de vorige
  uitrol. Stap 1 is gedaan, het stoppunt van stap 1 komt nog.
- Repo's zonder `gepusht` en zonder `fout`: er is klaargezet, `--push` komt nog (na de controle van
  de afwijkingen).
- Repo's met `gepusht` maar zonder `klaar` en zonder `fout`: de push-run is onderbroken; draai
  `--push` opnieuw.
- Alle repo's `klaar` (of met een fout die ik al heb gezien), `infra.json` van een eerdere uitrol:
  stap 3 met `--opnieuw`.
- `infra.json` van deze uitrol met een branch op `conflict`: stap 3 zonder `--opnieuw`, na mijn
  bevestiging dat het conflict is opgelost.
- `infra.json` van deze uitrol met een `pr`, zonder sectie YouTrack: het stoppunt van stap 4.
- Alleen een droge run in de sectie YouTrack: het stoppunt van stap 5.

Meld wat je vond voordat je iets start.
