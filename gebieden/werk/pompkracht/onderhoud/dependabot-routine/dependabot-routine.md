---
description: Hoe de Dependabot-routine werkt, met de hand als skill of autonoom door Debbie, met wat er bij een pauze gebeurt en waar alles staat
tags: [dependabot, routine, debbie]
cssclasses: [wide-page]
---

# Dependabot-routine

Elke week opent Dependabot (in `notifications` Scala Steward) PR's met dependency-updates in de 21
repo's van Pompkracht. De routine handelt ze af: groene PR's squash-mergen, de oorzaak van rode
PR's uitzoeken, `.sdkmanrc` bijwerken, een schone build draaien, kwetsbaarheden patchen zonder
breaking changes, alles in één eigen PR, de build op de base branch controleren en verslag doen in
een YouTrack-issue.

De routine is de skill `dependabot-routine`. Debbie is de agent die hem zelf start, zonder dat ik
een sessie open. Waarom het zo werkt: [[dependabot-routine-beslissingen]]. Hoe het zo gekomen is:
[[dependabot-routine-logboek]].

## Hoe een autonome run verloopt

```mermaid
flowchart TD
    tik["Elk half uur: launchd start de runner"]
    sel{"Per repo met autonoom: true:<br>open PR's, alle checks klaar,<br>nog geen run met dezelfde PR's?"}
    niets["Niets doen<br>(geen model)"]
    run["Run met Debbie in de eigen clone<br>~/dependabot-runs/&lt;repo&gt;"]
    eind{"Uitkomst"}
    done["done: verslag in de subtask,<br>zonder aandachtspunten zelf op Done"]
    aandacht["done met aandachtspunten:<br>subtask blijft In Progress"]
    pauze["paused: pauze-comment in de subtask,<br>repo geblokkeerd"]
    dash["Run-notitie op het agents-dashboard,<br>melding bij paused, failed en aandacht"]
    tik --> sel
    sel -- nee --> niets
    sel -- ja --> run --> eind
    eind --> done --> dash
    eind --> aandacht --> dash
    eind --> pauze --> dash
```

1. **Selectie.** `scripts/dependabot_runner.py` kijkt met `gh` per repo of er open PR's zijn van
   de auteurs uit het projectbestand, en of alle checks klaar zijn. Er is geen model bij
   betrokken. Een repo met een lopende, gepauzeerde of mislukte run slaat hij over, net als een
   repo die deze week al een run had met dezelfde PR's (nummer plus commit). Een rebase door
   Dependabot geeft dus wel een nieuwe run.
2. **Run.** Per repo één run tegelijk, de repo's achter elkaar. Debbie draait op Opus 5.5 in
   `-p`-modus, met alleen de YouTrack-MCP en een vaste lijst toegestane commando's
   (`scripts/dependabot-runner/settings.json`). Ze stelt nooit een vraag: elk punt dat ze anders aan
   mij zou voorleggen, is een stop of een aandachtspunt in het verslag.
3. **Uitkomst.** Het verslag (`Debbie (Dependabot routine) report`) staat in de subtask in YouTrack.
   De runner schrijft de status in de run-notitie, niet het model.

## DayPilot-check

DayPilot Pro React staat in onze eigen Nexus, dus Dependabot ziet nieuwe versies niet (PKP-966).
Daarom heeft de runner een tweede trigger, ook zonder model, voor een project met `daypilot:
<pakket>` in het projectbestand:

- Eén keer per dag leest hij de laatste release van het pakket op `https://npm.daypilot.org/`
  (`data-version` van `textarea#command-release-react`, zie PKP-972) en vergelijkt die met de versie
  in `package.json` op `develop`. De uitkomst van die dag staat in `~/dependabot-runs/.daypilot.json`.
- Is de release nieuwer en is er voor die versie nog geen run (in welke status ook, ook `resolved`),
  dan start hij een DayPilot-run: `/dependabot-routine autonoom daypilot=<versie>`, met run-notitie
  `<jaar>-w<week>-<repo>-daypilot-<versie>.md` en het veld `daypilot`. Wat die run doet, staat
  hieronder bij [[#DayPilot-run]].
- Het blijft één run per project: na de Dependabot-runs, en niet zolang de laatste run van het
  project loopt, gepauzeerd is of mislukt.
- Een fout (pagina niet te lezen of veranderd, het pakket niet in `package.json`) geeft één
  macOS-melding per dag en staat in `runner.log`. De Dependabot-runs gaan gewoon door.
- Na `daypilot_licentie_tot` (het einde van het onderhoudsabonnement, nu 2027-05-03, niet verlengd)
  leest de runner de pagina niet meer en start hij geen DayPilot-runs. Hij schrijft dan één keer een
  melding-notitie ([[agent-runs]]) met onderwerp `<repo>-daypilot-licentie-<datum>` en een
  aandachtspunt. Die blijft onder `Aandacht nodig` tot ik haar op `resolved` zet, en blokkeert het
  project niet. Na een verlenging met een nieuwe einddatum komt er bij het volgende einde weer een.

## DayPilot-run

Een DayPilot-run doet niet de Dependabot-stappen, maar de stappen `D1` tot en met `D6` uit
`DayPilot-run` in de skill (PKP-974):

```mermaid
flowchart TD
    d1["D1: develop schoon en bijgewerkt,<br>huidige versie uit package.json, npm ci"]
    d2{"D2: release notes en datum<br>(daypilot.py notities)"}
    buiten["paused zonder issue:<br>verlengen of versie overslaan"]
    d3["D3: subtask 'Employee UI - update DayPilot Pro to &lt;versie&gt;'<br>onder de Dependabot-parent, met samenvatting en breaking changes"]
    d4{"D4: downloaden en herverpakken<br>(daypilot.py ophalen)"}
    dlfout["paused: download mislukt,<br>met de hand herverpakken"]
    nexus{"Al in Nexus?"}
    pub["paused: 'ready to publish<br>daypilot-pro-react-&lt;versie&gt;.tgz to Nexus'"]
    d5["D5: branch, alias en lockfile,<br>build en tests, PR (niet mergen)"]
    d6["D6: verslag, aandachtspunt:<br>PR reviewen en mergen"]
    d1 --> d2
    d2 -- buiten abonnement --> buiten
    d2 -- binnen --> d3 --> d4
    d4 -- fout --> dlfout
    d4 -- ok --> nexus
    nexus -- nee --> pub -- "ik publiceer en hervat" --> d5
    nexus -- ja --> d5 --> d6
```

- **Release notes:** `daypilot.py notities` haalt van `javascript.daypilot.org/history/` de releases
  na de huidige versie op, met de tekst van elke release-pagina. Debbie vat ze samen in de subtask,
  met per breaking change de bestanden in `src` die hem gebruiken.
- **Licentie:** is `<versie>` uitgebracht na `daypilot_licentie_tot`, dan stopt de run vóór het issue
  (reden in de run-notitie). De runner start na die datum al geen runs meer; dit is het vangnet,
  bijvoorbeeld bij een run met de hand (PKP-972).
- **Download:** `daypilot.py ophalen` bouwt de URL met `DAYPILOT_TOKEN` uit `~/vault/.env` (nooit
  getoond) en draait `scripts/repack-daypilot.mjs` uit de clone. De tarball komt in
  `~/dependabot-runs/.scratch/<repo>/daypilot-repack-…/`. Het script meldt ook of de
  licentieovereenkomst is veranderd (`DAYPILOT-<datum>` in de PDF); dat komt in de PR.
- **Publiceren** doe ik zelf: in de Nexus UI, ingelogd met het account met schrijfrechten, Upload →
  `npm-repo`, met de tarball uit het pauze-comment. Daarna hervatten met het `Resume`-commando uit
  het pauze-comment, bijvoorbeeld `"published, continue from step D5"`. Staat de versie al in Nexus,
  dan pauzeert de run niet.
- **De PR** merget Debbie niet: ik review hem (DayPilot is het rooster in de Employee UI) en zet de
  subtask op `Done` na de merge.
- Een gepauzeerde DayPilot-run blokkeert ook de Dependabot-runs van `portal-employee-ui`, zoals elke
  gepauzeerde run. Publiceer dus snel, of zet de run op een andere manier af.

Dependabot heeft per repo een vaste dag, dus er is bijna elke werkdag werk (maandag het meest, en
donderdag veel kleine npm-repo's). Een run kost meestal $0,60 tot $1,70 en duurt 2 tot 10 minuten.

## Wat ik moet doen

Op het agents-dashboard (`gebieden/agents/dashboard.md`) staat onder `Aandacht nodig` elke run die
op mij wacht. Ik krijg er ook een macOS-melding van.

- **Aandachtspunt bij een `done`-run:** iets waar ik een besluit over neem, zoals een
  kwetsbaarheid die alleen met een breaking fix weg kan, warnings in de build, of een rode PR met
  een voorstel. Afhandelen, en de subtask op `Done` zetten. Binnen een paar minuten is de run weg
  uit `Aandacht nodig`.
- **`paused`:** Debbie is gestopt en wacht. Het pauze-comment in de subtask zegt wat ze zag, wat ik
  moet beslissen, met een voorstel, en de stand (gemergede PR's, branch, base). Hervatten:
  - `Resume`: `cd ~/dependabot-runs/<repo> && claude --resume <sessie> "<mijn besluit>, continue
    from step <n>"`. Opent de sessie interactief. Bij een clone die de runner zelf aanmaakte,
    vraagt Claude eerst of ik de map vertrouw: ja.
  - `Fallback`, als de sessie weg is: `cd ~/dependabot-runs/<repo> && claude
    "/dependabot-routine <subtask>" --add-dir ~/vault`. Bouwt de stand op uit het pauze-comment.

  Na het verslag zet de runner de run op `done`. Zet ik de subtask op `Done`, dan doet de watcher
  dat.
- **`failed`:** de run crashte, liep over de time-out (120 minuten) of werd gestopt. Kijk in de log
  (`~/dependabot-runs/.logs/<run>.jsonl`) en hervat zoals bij `paused`.
- **Run zonder issue**, zoals een vuile clone of een fout in YouTrack vóór stap 0: oorzaak
  verhelpen en in de run-notitie `status: resolved` zetten. Dan is de repo weer vrij.

Een `paused`- of `failed`-run blokkeert alleen zijn eigen repo.

### Een DayPilot-versie opnieuw laten draaien

De runner start per DayPilot-versie maar één run, wat er ook mee gebeurd is: ook een run die ik op
`resolved` heb gezet, telt. Een gepauzeerde of mislukte DayPilot-run hervat ik daarom normaal zoals
hierboven. Wil ik voor een versie toch helemaal opnieuw beginnen:

1. Haal de run-notitie (of notities) van die versie weg:
   `gebieden/werk/pompkracht/onderhoud/dependabot-routine/runs/<jaar>-w<week>-<repo>-daypilot-<versie>*.md`.
   De log in `~/dependabot-runs/.logs/` mag blijven; de nieuwe run krijgt een volgnummer.
2. Bij de volgende tik van de runner (binnen een half uur) start er een nieuwe run voor de laatste
   release, mits die nog nieuwer is dan `develop` en de laatste run van het project niet loopt,
   gepauzeerd is of mislukt. `dependabot_runner.py --dry-run` laat zien of dat zo is.

## Met de hand

In een project: `/dependabot-routine`. Dezelfde stappen, maar Debbie legt elk punt aan mij voor in
plaats van te stoppen. `/dependabot-routine <issue>` hervat een gepauzeerde run vanuit het issue,
`/dependabot-routine autonoom <issue>` doet dat autonoom.

## Beheer

- **Een repo aan of uit:** `autonoom: true` in de frontmatter van
  `.claude/skills/dependabot-routine/projecten/<repo>.md`. Regel weg, en de runner slaat de repo
  over. Met `--repo <naam>` draait de runner een project ook zonder `autonoom`, voor een test.
- **Een repo erbij:** projectbestand met `description`, `repo` (`Flow-Cloud-Systems/<repo>`),
  eventueel `authors` (standaard `[app/dependabot]`), de YouTrack-gegevens en eigen stappen. Dan
  `/usr/bin/python3 -I ~/vault/scripts/dependabot_runner.py --prepare --repo <naam>` in
  `env -i HOME=$HOME`: zet de clone klaar en toont welke Java, Maven, Gradle, sbt en Node de run
  krijgt.
- **Kijken wat de runner nu zou doen:** `dependabot_runner.py --dry-run`, per repo `run`, `wacht`,
  `overslaan` of `niets`, en per DayPilot-project een regel `DayPilot — …`.
- **DayPilot-check aan:** `daypilot: daypilot-pro-react` en `daypilot_licentie_tot: 2027-05-03` in het
  projectbestand (zie [[#DayPilot-check]]), plus de sectie `DayPilot` met de titel van de subtask, en
  `DAYPILOT_TOKEN` in `~/vault/.env` (het token uit de download-URL van de customer area).
- **De schedule:** `~/Library/LaunchAgents/nl.crimsoncricket.dependabot-runner.plist` (bron in
  `scripts/dependabot-runner/`). Herladen in twee stappen: `launchctl bootout
  gui/$(id -u)/nl.crimsoncricket.dependabot-runner`, controleren dat `launchctl print` de job niet
  meer vindt, dan `launchctl bootstrap gui/$(id -u) <plist>`. `launchctl kickstart
  gui/$(id -u)/nl.crimsoncricket.dependabot-runner` start hem meteen. Elke start zet een regel
  `-- <tijd>` in `~/dependabot-runs/.logs/runner.log`.
- **Een commando dat geweigerd wordt:** staat als `geweigerd` in de run-notitie, met het commando
  in de tekst. Alleen toevoegen aan `settings.json` als het niets kan schrijven buiten de clone en
  de scratch-map; anders liever de skill aanpassen.

## Waar alles staat

| Wat | Waar |
| --- | --- |
| De stappen | `.claude/skills/dependabot-routine/SKILL.md` |
| Per repo: YouTrack, autonoom, eigen stappen | `.claude/skills/dependabot-routine/projecten/<repo>.md` |
| Scripts van de skill (OSV, overrides, sbt, DayPilot) | `.claude/skills/dependabot-routine/scripts/` |
| Runner | `scripts/dependabot_runner.py` |
| Allowlist, MCP-config, omgeving, plist | `scripts/dependabot-runner/` |
| Run-notities | `gebieden/werk/pompkracht/onderhoud/dependabot-routine/runs/<jaar>-w<week>-<repo>.md`, bij DayPilot `…-<repo>-daypilot-<versie>.md` |
| Laatste DayPilot-release per dag, gemelde fouten | `~/dependabot-runs/.daypilot.json` |
| De agent en de afspraak voor run-notities | [[debbie]], [[agent-runs]] |
| Clones, scratch-mappen, logs | `~/dependabot-runs/<repo>`, `.scratch/<repo>`, `.logs/` |
