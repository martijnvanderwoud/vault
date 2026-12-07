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

## Nog te doen

- Een sessie met Loes testen met nagemaakte logs (`--invoer`).
- De eerste run met `--zonder-loes`, de inventaris doornemen en elke fingerprint negeren of een
  issue geven.
- De launchd-job installeren.
