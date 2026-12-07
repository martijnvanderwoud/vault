---
description: Beslissingen achter Loes, de bewaking van de applicatielogs van Pompkracht, met de reden erachter
tags: [pompkracht, loes, monitoring, logs]
cssclasses: [wide-page]
---

# Loes: beslissingen

Waarom [[loes-logbewaking]] werkt zoals het werkt. Hoe het zo gekomen is, staat in
[[loes-logbewaking-logboek]].

## Opzet

- **Geen Sentry, GlitchTip, Loki of Elasticsearch** (PKI-1166). Sentry en GlitchTip vragen
  wijzigingen in alle applicaties, Loki (Grafana Cloud) en een eigen logstack nieuwe
  infrastructuur. `kubectl logs` vraagt niets van beide. De Elasticsearch in het cluster is
  applicatie-infrastructuur (Hibernate Search, de statistieken van Insights) en blijft vrij van logs.
- **Een eigen agent, geen check van Ward.** Ward bewaakt de gezondheid van hosts, met per host een
  uitkomst (`check(hosts, referentie)`). Applicatielogs zijn een ander domein, met een eigen status
  en een eigen lijst met genegeerde meldingen.
- **De naam:** "Loes leest de logs". Een Nederlandse naam, zoals Ward, Fien en Debbie.
- **Alleen productie.** Staging gebruiken alleen Hendrik en ik, en Hendrik meldt wat hem opvalt.
- **Elk uur, met launchd** (`StartInterval` 3600). Een script zonder model doet het werk, en een
  sessie met Loes start alleen bij iets nieuws, dus een run per uur is goedkoop.
- **Logs ophalen zoals de check `pvc` van Ward:** `sudo -n k3s kubectl` over SSH op de server-node,
  geen lokale kubeconfig of tunnel. Loes gebruikt `scripts/ward/ssh.py` voor de SSH-instellingen.
- **Pods op het label `app.kubernetes.io/instance`**, met de naam van de ArgoCD-app (`web-app-iam`,
  `rostering-engine`, `notifications`, ...). Alle charts in infra zetten dat label in hun selector.
  Een applicatie zonder pods is een aandachtspunt, zodat een label dat niet meer klopt opvalt.
- **Log-fragmenten mogen in de prompt en de mail:** de logs zijn platte tekst, en in de praktijk
  staan er geen persoonsgegevens in de berichten en exceptions.

## Ophalen en ontdubbelen

- **Het beginpunt is de laatst geziene regel per container, niet de tijd van de run.** Zo haalt de
  volgende run een gemiste run in (laptop uit of in slaapstand), zolang kubectl de logs nog heeft.
- **5 minuten overlap,** omdat `--since-time` op de seconde werkt en regels die geschreven worden
  tussen het opslaan van het beginpunt en het ophalen anders gemist kunnen worden. Regels die al
  gezien zijn, gaan eruit op pod + container + tijd (nanoseconden, van `--timestamps`) + regel, zodat
  de aantallen kloppen. De sleutels van de laatste 6 minuten staan per container in de status.
- **Rekenen in UTC, niet in de tijdzone van de node.** kubectl geeft de tijd met de offset van de
  node (`+01:00` in de winter, `+02:00` in de zomer). De runner rekent elke regel met zijn eigen
  offset om naar nanoseconden sinds epoch, en `--since-time` gaat in UTC. Zo is het uur dat bij de
  overgang naar wintertijd twee keer voorkomt geen probleem. Om dezelfde reden telt
  `tellingen.jsonl` per uur in UTC.
- **Een nieuwe pod helemaal ophalen,** een herstarte container ook met `--previous`. Herstartte een
  container meer dan eens sinds de vorige run, dan is alleen de laatste vorige instantie op te
  halen; dat staat in de run-notitie.
- **Een verdwenen pod is niet meer op te halen.** De run-notitie noemt hem, met de tijd van de
  laatste geziene regel, zodat het niet stil verloren gaat. Geen aandachtspunt: bij elke uitrol
  verdwijnen pods.
- **Mislukt het ophalen van één container, dan blijft zijn oude stand staan,** en probeert de
  volgende run het opnieuw. Mislukt `kubectl get pods`, dan wordt er niets bijgewerkt: anders
  zouden alle pods als verdwenen tellen.

## Ontleden en fingerprints

- **Zes logformaten, niet twee.** PKI-1166 noemde Spring Boot en Next.js, maar rostering-api is
  Node (tslog 5, met daarnaast de JSON-logger van kafkajs) en notifications is Scala en logt in drie
  formaten door elkaar: een eigen logback-pattern, logfmt van ZIO en java.util.logging. Elk formaat
  heeft een eigen parser in `parsers.py`; welk formaat (of welke lijst) een applicatie heeft, staat
  in de configuratie. De parsers zijn nagekeken op de echte logs, niet alleen op de broncode: daar
  week de opmaak op drie punten af (zie [[loes-logbewaking-logboek]], stap 2).
- **De logger van Spring is het woord vlak voor ` : `,** niet wat na de laatste `[...]` komt. Spring
  kapt de threadnaam af op 15 tekens, zodat er een `]` midden in kan staan (`[agaProcessor]-0]`).
- **Eigen normalisaties per applicatie** in de configuratie, voor ids die de algemene regels niet
  herkennen. Zo blijven de algemene regels voorzichtig, en staat wat specifiek is bij de applicatie.
- **Next.js:** `⨯` en een kale `Error: ...` (of `TypeError: ...`) tellen als ERROR, want zo logt
  Next.js zijn eigen fouten, en die mist een grep op `ERROR`. Alleen regels die met `    at ` of
  `Read more: ` beginnen, horen bij een entry. De requestlog en de geheugenregels (`[ISO-tijd]` vooraan)
  tellen als herkend, maar zijn geen entry: anders gaf een rustig uur `logformaat niet herkend`.
- **De chunk-hash in een frame van Next.js telt niet** (`__15bjnu5yieigz._.js` wordt `__<hash>._.js`):
  die verandert bij elke build, en dan kreeg elke release nieuwe fingerprints.
- **Niets herkend is een aandachtspunt.** Nieuwe regels zonder één herkende start betekenen een
  andere opmaak, en dan zou Loes stil niets meer vinden.
- **Fingerprint:** applicatie + level + logger + genormaliseerd bericht + de bovenste stack frame uit
  onze eigen code. Het bericht verliest uuid's, tijden, e-mailadressen, hex-strings, ids (lang, met
  letters en cijfers) en getallen, zodat dezelfde melding voor een andere presentatie of kandidaat
  dezelfde fingerprint heeft. Het frame verliest zijn regelnummer, want dat verschuift bij elke
  release. Eigen code is `nl.pompkracht.` voor Java en Scala, en elk pad buiten `node_modules` voor
  Node.
- **Alleen ERROR en WARN** (en FATAL van tslog, als ERROR).

## Melden

- **Alleen een nieuwe fingerprint start een sessie,** één per run voor alle nieuwe fingerprints.
  Een bekende fingerprint komt niet opnieuw, ook niet als hij blijft voorkomen; pieken van bekende
  meldingen zijn PKI-1167.
- **Genegeerde fingerprints staan in git** (`data/loes/negeren.json`), elk met een reden. Een
  genegeerde fingerprint start nooit een sessie. Een regel zonder reden laat de runner stoppen.
- **Loes leest de broncode.** Met Read op `~/IdeaProjects/pompkracht/` kan ze een melding
  terugvinden en inschatten, zonder vrije shell. Bestanden met geheimen (`.env`, `secrets.yaml`,
  sleutels) staan op de deny-lijst.
- **Geen vrije kubectl voor Loes:** `nagaan.py APP ONDERWERP` met een vast read-only commando per
  onderwerp (`pods`, `logs`, `vorige`, `events`), net als bij Ward.
- **Dezelfde mailhook als Ward** (`scripts/agent_mail_hook.py`, met de naam van de agent als
  argument; verhuisd uit `scripts/ward/`, nu hij niet meer alleen van Ward is): alleen `send_message` aan martijn@crimsoncricket.nl, geen concept of reply.
- **Mislukt de sessie, dan blijft de oude status staan,** en ziet de volgende run dezelfde nieuwe
  fingerprints. Ook de tellingen worden dan niet bijgewerkt, anders tellen de opnieuw opgehaalde
  regels dubbel.
- **De eerste run zonder sessie** (`--zonder-loes`), met een inventaris in `meldingen/`. Alle
  bestaande meldingen in één sessie en één mail is te veel om goed na te gaan; die nemen we samen
  door.

## Status en dashboard

- **Status buiten de vault** (`~/.loes/status.json`): hij wijzigt elk uur.
- **Aantallen per fingerprint per uur** in `~/.loes/tellingen.jsonl`, per uur van de logregel (UTC),
  niet per run: een run na een gemiste run bevat meerdere uren. Voor de piekregel van PKI-1167.
- **Eén run-notitie, elk uur opnieuw geschreven,** zoals bij Ward, niet in git. Aandachtspunten zijn
  de problemen met het ophalen en lezen van de logs in die run (met een vaste tekst per applicatie,
  zonder podnaam) en elke gemelde fingerprint die nog openstaat (met een vaste tekst per
  fingerprint). Zo meldt de watcher elk punt één keer, en blijft het staan zolang het geldt.
- **Een melding blijft staan tot ik hem afhandel** (07-12). Eerst meldde Loes nieuwe fingerprints
  alleen per mail, en was er een uur later op het dashboard niets meer van te zien, terwijl ik niet
  alles binnen een uur afhandel. Nu is elke bekende fingerprint die niet genegeerd en niet
  afgehandeld is, een aandachtspunt. Afhandelen gaat met een regel in git: `negeren.json` (met een
  reden, ook uit de piekdetectie) of `afgehandeld.json` (met een notitie, zoals het issue; telt nog
  mee voor pieken). Twee lijsten, omdat "bekend laten" iets anders is dan negeren: van een
  DNS-hapering of een uitval van FeatBit wil ik een piek wel zien.
- **`interval: 12h`:** de laptop slaapt 's nachts, en `Stil` na een paar uur zou elke ochtend
  vals alarm zijn.
