---
description: Logboek van het opzetten van Loes, de bewaking van de applicatielogs van Pompkracht, stap voor stap
tags: [pompkracht, loes, monitoring, logs]
cssclasses: [wide-page]
---

# Loes: logboek

Hoe [[loes-logbewaking]] stap voor stap tot stand kwam. De beslissingen die eruit volgden, staan in
[[loes-logbewaking-beslissingen]].

## Aanleiding

In de maandelijkse systeemcheck zocht ik per applicatie met `kubectl logs --since=1000h` en een
grep op `ERROR` en `WARN` naar problemen. Dat kost tijd, vindt problemen tot een maand te laat,
mist alles van voor een herstart van een pod, en de Next.js-app schoot er vaak bij in omdat zijn
logs er anders uitzien. Op 2026-12-07 kwamen PKI-1168 (hoofdissue), PKI-1166 (deze opzet) en
PKI-1167 (pieken, na twee weken tellingen).

## Stap 1: runner, parsers en sessie (07-12, PKI-1166)

- De applicaties uit infra: namespace `prd-1`, pods op `app.kubernetes.io/instance` met de naam
  van de ArgoCD-app (`helm/charts/flow-web-apps` en `rostering-apps`). Eén container per pod.
- De logformaten uit de broncode, niet uit echte logs (SSH is geblokkeerd in auto mode):
  - De Spring Boot-apps gebruiken `base.xml`, dus de standaardopmaak.
  - notifications is Scala, met een eigen pattern in `logback.xml`.
  - rostering-api is geen Spring Boot maar Node, met tslog 5 (standaard `pretty`, geen kleuren
    zonder terminal) en de JSON-logger van kafkajs.
  - profile-presentation-ui logt met `console.log` (`ERROR:`, `WARN:`, `INFO:`), Next.js zelf met `⨯`.
- `scripts/loes/`: `loes_runner.py`, `logs.py`, `parsers.py`, `nagaan.py`, de prompt en allowlist in
  `headless/`, en de plist. Configuratie in `data/loes/config.json`, een lege `negeren.json`.
- De mailhook van Ward (`scripts/ward/mail_hook.py`) kreeg de naam van de agent als argument, zodat
  Loes hem kan gebruiken; Ward geeft `Ward` mee. Hij verhuisde naar `scripts/agent_mail_hook.py`,
  naast `agentruns.py`, nu hij niet meer alleen van Ward is. Zonder naam weigert de hook alles.
- Offline getest (`test_loes.py`, 18 tests): de vier parsers, normalisatie (andere uuid of id geeft
  dezelfde fingerprint, een ander regelnummer ook), de overlap zonder dubbelen, een gemiste run
  (beginpunt is de laatste regel min 5 minuten), een verdwenen pod, een nieuwe pod en een herstart,
  een onbekend formaat, logs die niet op te halen zijn, en de runner als geheel met een nagemaakte
  sessie: één sessie voor twee nieuwe fingerprints en daarna geen, een genegeerde fingerprint
  nooit, en na een mislukte sessie opnieuw.

## Stap 2: eerste echte dry-run (07-12)

- Martijn draaide `--dry-run --opslaan ~/loes-voorbeelden`. Alle twaalf applicaties hadden pods,
  dus de labels kloppen. Maar elke regel was `regel zonder tijd van kubectl`: kubectl geeft de tijd in
  de tijdzone van de node (`2026-12-01T15:51:59.823358005+01:00`, in de zomer `+02:00`), niet in
  UTC. `logs.tijd_lezen` leest de offset van elke regel en rekent om naar UTC, dus zomertijd en het
  dubbele uur bij de overgang naar wintertijd gaan goed (getest).
- De parsers op de bewaarde logs (ruim 100.000 regels) lieten drie afwijkingen van de broncode zien:
  - Spring: de threadnaam is afgekapt (`[agaProcessor]-0]`), en de regex stopte bij die `]`. Er
    werden duizenden regels gemist (toevallig alleen INFO). Nu is de logger het woord voor ` : `.
  - tslog in productie: `2026-12-01 14:36:51.768`, niet `2026.12.01 14:36:51:768`. Daardoor werden
    2134 ERRORs van rostering-api gemist (CSRF-blokkades van Apollo); alleen kafkajs werd herkend.
  - notifications logt ook in logfmt (ZIO, 313 regels) en java.util.logging (OpenTelemetry). Die
    `WARNING` zat eerst ongezien in de entry van een INFO.
- profile-presentation-ui: 665 WARNs gaven 402 fingerprints, omdat scanners paden opvragen als
  presentation id. Een eigen normalisatie in de configuratie maakt er één van.
- Daarna, per applicatie: rostering-api 3 fingerprints (2134 CSRF, 15 kafkajs-heartbeat, 1
  rebalance), ats 5, notifications, profile-presentation-ui, cata, iam, more, portal en roep elk 1,
  rostering-engine, rostering-application en insights geen.
- De tests hebben nu ook regels uit de echte logs (23 tests).

## Stap 3: eerste run en inventaris (07-12)

- Martijn draaide `--zonder-loes` om 15:35: 12 containers, 15 fingerprints, allemaal bekend, en
  de inventaris in [[inventaris-2026-12-07]].
- Samen een voor een doorgenomen; de beslissingen staan in de inventaris. Kort samengevat:
  - 7 genegeerd (in `data/loes/negeren.json`).
  - 8 bekend laten zonder negeren, omdat een piek ervan een signaal is (DNS, FeatBit, de CSRF-blokkades).
  - Twee issues: PKI-1169 (de JWKS cachen in ats, cata, more en roep, na de DNS-haperingen) en
    RPAAS-546 (de CSRF-blokkades in rostering-api).
- Belangrijk inzicht: na de eerste run is elke fingerprint al bekend en start hij nooit meer een
  sessie. Negeren legt de reden vast en haalt de fingerprint uit de piekdetectie van PKI-1167. Ruis
  waarvan ook een piek niets zegt (scanners) wordt genegeerd; iets waarvan een piek wel telt, blijft
  bekend.
- De normalisatie van profile-presentation-ui is gesplitst: alleen een id die geen uuid is, wordt
  `<id>`. De scanners hielden zo hun fingerprint (`5262d2e1df5a`, genegeerd), en echte presentaties
  zonder code krijgen een eigen (`... presentation id <uuid>`, niet genegeerd en nog niet bekend: de
  eerste die opduikt, start een sessie met Loes). Het ene voorbeeld met een uuid bleek in stap 5
  `<uuid>.html` te zijn, dus ook een scanner.

## Stap 4: sessie met Loes getest (07-12)

- Nagemaakte invoer: de 12 echte pods, en in cata één ERROR (Elasticsearch weigert de verbinding
  in `OrganizationQueryService.organizationsWithSearchTerm`, een echte methode). Gedraaid door
  Martijn met `--invoer` en een tijdelijke `--status`.
- Eén sessie: 15 beurten, $0,59. Loes vond de methode en de configuratie van Elasticsearch in de
  broncode, keek naar pods, events en de echte logs (`nagaan.py`), stelde vast dat de echte log de
  fout niet laat zien, schreef [[loes-2026-12-07]] (`TEST` in de titel) en mailde.
- De runner crashte daarna bij het uitlezen van de log: een event `system/permission_denied` heeft
  `message` als tekst. Hersteld in Loes en in Ward (dezelfde code), met een test. Op de log van deze
  sessie keurt de runner de sessie nu goed.
- Loes heeft geen Grep-tool. `grep` via Bash mag binnen de toegevoegde mappen, maar een
  `--include=*.kt` zonder quotes faalt in zsh, en grep op opgeslagen uitvoer (buiten die mappen)
  werd geweigerd. De prompt zegt nu hoe ze zoekt en dat ze grote uitvoer met Read leest.

## Stap 5: launchd en de eerste uurlijkse run (07-12)

- Martijn installeerde `nl.crimsoncricket.loes` en startte hem met `launchctl kickstart` (met alleen
  `StartInterval` start launchd niet bij het laden). De run om 16:29 slaagde: SSH via de keychain
  werkt onder launchd, en Loes staat op het dashboard.
- Eén vals aandachtspunt: `profile-presentation-ui: logformaat niet herkend`. Het uur had alleen
  requestlog, en bij `nextjs` telde alleen een regel met level als herkend. Nu tellen de regels met
  `[ISO-tijd]` vooraan ook.
- Daarbij bleek dat Next.js zijn eigen fouten ook als kale `Error: ...` logt, met `Read more:` en
  `    at ` eronder: 12 keer `The Server Reference ID did not match the expected format. Received "x"`
  (een scanner op Server Actions), gemist in de inventaris. De parser herkent ze nu; de fingerprint
  (`ada732a1edae`) is genegeerd. De chunk-hash in het frame wordt genormaliseerd.
- De uitzondering voor uuid's bij profile-presentation-ui is strenger: alleen een kale uuid, want het
  enige voorbeeld was `<uuid>.html`.
- 26 tests.

## Stap 6: meldingen blijven staan tot ze afgehandeld zijn (07-12)

- Vraag van Martijn: blijven aandachtspunten staan als er een nieuwe run komt? Voor problemen met de
  logs wel (elke run bepaalt ze opnieuw), maar een nieuwe fingerprint was nooit een aandachtspunt:
  na de mail was hij een uur later van het dashboard verdwenen.
- Nu blijft elke bekende fingerprint die niet genegeerd en niet afgehandeld is, als aandachtspunt
  staan, in elke run, met een link naar de melding (de status bewaart `melding` per fingerprint).
  Afhandelen met een regel in `data/loes/negeren.json` of in het nieuwe
  `data/loes/afgehandeld.json` (met een notitie).
- De 8 fingerprints die bij de inventaris bekend bleven (JWKS/DNS, CSRF, FeatBit), staan in
  `afgehandeld.json` met de beslissing en het issue. Er staat nu niets open.
- 28 tests.

Alle acceptatiecriteria van PKI-1166 zijn gehaald.

## Meldingen van 11-12 tot en met 14-12 doorgenomen (14-12)

- Samen één voor één doorgenomen, acht openstaande fingerprints:
  - Genegeerd: `85c9bb1de9ff` (rostering-api, lege GraphQL-request; WARN-logging volgt via RPAAS-548),
    `166f608a59de` (profile-presentation-ui, scanner op Server Actions) en `76d336b92ff0` (portal,
    POST-bots, net als `bee1ea4219ce` bij iam).
  - Afgehandeld: de vier FlexService-fingerprints in cata en more (storing van een kwartier op
    12-12, vanzelf hersteld, een piek blijft tellen) en `db4e66bfbb62` (ats, catch-all bij een
    afgebroken download; geen issue tenzij hij in een piek terugkomt).
- De catch-all van ats is minder riskant dan Loes dacht: de fingerprint neemt het bovenste eigen
  frame uit de hele entry, inclusief `Caused by`, dus een fout uit onze eigen code krijgt een eigen
  fingerprint.
- Nieuwe normalisatieregel voor profile-presentation-ui: `Received "<id>"`. Scanners sturen steeds
  andere Server Action-ID's (`x`, `z34fdde3ab…`), en elke waarde gaf een nieuwe fingerprint en een
  sessie. `ada732a1edae` is opgegaan in `166f608a59de`. 29 tests.

## Storing bij TransIP: 74 fingerprints afgehandeld (16-12)

- Storing op het OpenStack-platform van TransIP, 06:02 tot 07:02: 74 nieuwe fingerprints in één melding.
  71 staan in `afgehandeld.json` (een piek blijft tellen), 3 in `negeren.json` (vervolgregels van
  kafkajs en Hibernate zonder eigen informatie).
- Loes had gelijk over insights: JobRunr was om 07:00 gestopt en bleef stilstaan. De health van de pod
  was `DOWN`, maar liveness en readiness waren `UP`. Insights is rond 11:43 met de hand herstart. De
  structurele oplossing, JobRunr in de liveness-check, is PI-216.
- Nieuwe normalisatieregel voor insights: de podnaam in `BackgroundJobServer (<pod> - <uuid>)`. Anders
  gaf elke nieuwe pod een nieuwe fingerprint. De fingerprints met de nieuwe regel (`7b83a9d3d8c0` en
  `594b089d1027`) staan ook in `afgehandeld.json`. De eerste keer dat ze voorkomen, start er nog wel
  een sessie: de runner kent ze dan nog niet. 30 tests.
- De herstart gaf twee nieuwe opstartwaarschuwingen van insights. Loes stelde voor ze te negeren; ze
  staan in `afgehandeld.json`, elk met een issue: `9c843588f5b2` (Kafka Streams, PI-218) en
  `d5bce37dcf31` (Kotlin-module voor Jackson 3, PI-217).

## Geweigerde Server Actions: scanner, en een blinde vlek in de parser (16-12)

- `756b35b0b4a0` (profile-presentation-ui, `Invalid Server Actions request.`) was een scanner: in de
  podlog staan om 13:26:28 drie keer `POST /` binnen een halve seconde, de derde met een verzonnen
  Server Action-ID (`166f608a59de`, al genegeerd). Hij staat in `afgehandeld.json` en niet in
  `negeren.json`: een `origin` die niet bij de host past, geeft dezelfde fout en kan echte bezoekers
  raken, dus een piek blijft tellen.
- De regel waarin Next.js die tweede oorzaak logt, heeft geen level en werd door de parser niet
  herkend. Nu telt hij als ERROR met een eigen fingerprint. 31 tests.
