---
description: Hoe Loes elk uur de logs van de applicaties van Pompkracht in productie leest en alleen nieuwe fouten en waarschuwingen meldt, met wat ik doe bij een melding en waar alles staat
tags: [pompkracht, loes, monitoring, logs, routine]
cssclasses: [wide-page]
---

# Loes: bewaking van de applicatielogs

Loes leest elk uur de logs van de applicaties van Pompkracht in productie en waarschuwt mij als er
een ERROR of WARN opduikt die nog nooit gezien is. Het vervangt de stap in de maandelijkse
systeemcheck waarin ik per applicatie `kubectl logs --since=1000h` doorzocht op `ERROR` en `WARN`.
Het draait op mijn laptop, onder launchd, naast [[ward]] en [[fien]]. "Loes leest de logs."
YouTrack: PKI-1168 (hoofdissue), PKI-1166 (deze opzet), PKI-1167 (pieken van bekende meldingen).

## Hoe een run verloopt

```mermaid
flowchart TD
    start["Elk uur: launchd start de runner"]
    pods["kubectl get pods over SSH<br>op pompkracht-prd-k3s-0"]
    logs["Per container kubectl logs<br>sinds de laatste regel min 5 minuten"]
    dedup["Al geziene regels eruit,<br>ontleden tot entries"]
    fp["ERROR en WARN naar fingerprints"]
    vgl{"Nieuwe fingerprint,<br>niet genegeerd?"}
    niets["Status en tellingen bijwerken"]
    loes["Eén sessie met Loes: nagaan in<br>cluster en broncode, melding en mail"]
    dash["Run-notitie op het agents-dashboard"]
    start --> pods --> logs --> dedup --> fp --> vgl
    vgl -- nee --> niets --> dash
    vgl -- ja --> loes --> niets
```

1. **Pods.** Over SSH op de server-node van productie (`sudo -n k3s kubectl`, net als de check
   `pvc` van Ward): de pods van de applicaties in `prd-1`, op het label
   `app.kubernetes.io/instance` (de naam van de ArgoCD-app, zoals `web-app-iam`).
2. **Logs.** Per container `kubectl logs --timestamps --since-time=...`, vanaf de tijd van de
   laatst geziene regel min 5 minuten overlap. Een nieuwe pod wordt helemaal opgehaald, een
   herstarte container ook met `--previous`.
3. **Ontdubbelen en ontleden.** Regels die al gezien zijn (pod + container + tijd in nanoseconden +
   regel) gaan eruit. De rest wordt per applicatie ontleed tot entries: een regel met level, plus
   de stack trace eronder.
4. **Fingerprints.** Van elke ERROR en WARN: applicatie + level + logger + genormaliseerd bericht
   (uuid's, ids, getallen, tijden en e-mailadressen eruit) + de bovenste stack frame uit onze eigen
   code, zonder regelnummer.
5. **Alleen bij iets nieuws** (nooit gezien en niet genegeerd) start één headless sessie met Loes,
   voor alle nieuwe fingerprints van die run. Loes zoekt de melding op in de broncode, kijkt in het
   cluster met een vaste set read-only commando's, beoordeelt elke fingerprint (actie nodig,
   uitzoeken of negeren), schrijft een melding in `meldingen/` en mailt mij vanaf de zakelijke
   Gmail, met `Loes` in het onderwerp. Mail kan alleen naar martijn@crimsoncricket.nl.
6. **Status.** Alleen een geslaagde run schrijft de status: per container waar hij gebleven is,
   per fingerprint wanneer hij voor het eerst en het laatst gezien is, en de aantallen per
   fingerprint per uur (voor PKI-1167).
7. **Dashboard.** De run-notitie `runs/loes-logs.md` staat op het agents-dashboard, met per
   applicatie het aantal nieuwe regels, ERRORs en WARNs.

## Applicaties en logformaten

Welke applicaties, met hun release, logformaat en repo, staat in `data/loes/config.json`. Alleen
productie (`prd-1`): staging gebruiken alleen Hendrik en ik, en Hendrik meldt wat hem opvalt.

| Formaat | Applicaties | Begin van een entry |
| --- | --- | --- |
| `spring` | rostering-engine, rostering-application, iam, more, roep, cata, ats, insights, portal | tijd, level, pid, `---`, threadnaam, logger, ` : ` (de standaardopmaak van Spring Boot; de threadnaam is afgekapt en kan een `]` bevatten) |
| `logback` | notifications (Scala) | `yyyy-MM-dd HH:mm:ss.SSS [thread] LEVEL logger - ` (eigen pattern in `logback.xml`) |
| `logfmt` | notifications | `timestamp=... level=... message="..." location=...` (de logger van ZIO) |
| `jul` | notifications | kopregel `Dec 04, 2026 12:32:19 AM klasse methode`, dan `WARNING: ...` (java.util.logging, via OpenTelemetry) |
| `tslog` | rostering-api (Node) | `yyyy-MM-dd HH:mm:ss.SSS<TAB>LEVEL<TAB>bestand:regel<TAB>`, en de JSON-regels van kafkajs |
| `nextjs` | profile-presentation-ui | `ERROR:`, `WARN:`, `INFO:`, `⨯`, een kale `Error: ...` van Next.js zelf of de regel over een verkeerde `origin`; alleen regels met `    at ` of `Read more: ` horen erbij |

Notifications logt in drie formaten door elkaar; het formaat in de configuratie is dan een lijst
(`["logback", "logfmt", "jul"]`). Behalve bij `nextjs` hoort elke regel tot de volgende start bij
de entry. Bij `nextjs` tellen de requestlog (`proxy.ts`) en de geheugenregels (`actions.ts`), die
met `[ISO-tijd]` beginnen, als herkend maar niet als entry; zo levert een uur met alleen
health checks geen vals alarm op. Wordt in de nieuwe regels van een container geen enkele regel
herkend, dan is dat een aandachtspunt (`logformaat niet herkend`), nooit stil niets.

Ids die de algemene normalisatie niet herkent, krijgen een eigen regel in de configuratie
(`normaliseren`, een lijst `[patroon, vervanging]` per applicatie). Bij profile-presentation-ui is
dat de presentation id: scanners vragen daar paden op als `.env` of `id_rsa`, en zonder die regel
gaven 665 WARNs 402 fingerprints. Alleen een id die geen uuid is, wordt `<id>`: zo hebben de
scanners één fingerprint (genegeerd) en echte presentaties zonder code een eigen (`<uuid>`, niet
genegeerd), zodat een piek van echte bezoekers zonder code, zoals door een kapotte link, niet wegvalt.
Alleen een kale uuid telt: `<uuid>.html` is ook een scanner. Een tweede regel maakt van het
verzonnen Server Action-ID in `Server Reference ID did not match ... Received "..."` altijd `<id>`:
scanners sturen steeds andere waarden, en anders gaf elke waarde een nieuwe melding.

`Error: Invalid Server Actions request.` (`756b35b0b4a0`, afgehandeld) heeft twee oorzaken: een scanner
die een POST zonder geldige action-id stuurt, of een `origin` die niet bij de host past. Alleen het
tweede kan echte bezoekers raken. Next.js logt dan vlak ervoor een regel zonder level (`... does not
match ...` of `... headers are not provided`); die telt als ERROR met een eigen
fingerprint. De hostnamen blijven erin staan: een eigen domein als origin is een echt probleem, een
vreemd domein niet.

## Wat ik doe bij een melding

- **Mail van Loes:** per fingerprint de beoordeling. Elke gemelde fingerprint blijft als
  aandachtspunt op het dashboard staan, ook in de runs daarna, tot ik hem afhandel met een regel in
  één van twee lijsten:
  - `data/loes/negeren.json`, met een `reden`: ruis of verwacht gedrag, waarvan ook een piek niets
    zegt (Loes stelt de regel voor). Nooit meer gemeld, en niet meegeteld voor pieken (PKI-1167).
  - `data/loes/afgehandeld.json`, met een `notitie`: een echt probleem met een eigen issue in het
    project van de applicatie, of iets dat ik bewust bekend laat omdat een piek ervan wel telt.
    Het telt nog mee voor pieken.

  Die lijsten pas ik altijd zelf aan. Een regel zonder reden of notitie, of een fingerprint in
  beide lijsten, laat de runner stoppen. De watcher meldt elk aandachtspunt één keer.
- **`<app>: geen pods`:** de applicatie draait niet, of het label klopt niet meer. Nagaan met
  `nagaan.py APP pods` of in het cluster, en zo nodig `release` in de configuratie aanpassen.
- **`<app>: logs niet op te halen`:** in de run-notitie staat de foutmelding van kubectl. De oude
  stand van die container blijft staan, dus de volgende run probeert het opnieuw.
- **`<app>: logformaat niet herkend`:** de opmaak van de logs is veranderd. De parser in
  `scripts/loes/parsers.py` aanpassen, met een test erbij.
- **`kubectl get pods mislukt`:** SSH of de server-node. Er is niets bijgewerkt; de volgende run
  haalt alles in.
- **Gemiste pods** (in de tekst van de run-notitie): een pod die tussen twee runs verdween, zoals
  bij een rollout. Wat hij na de vorige run nog logde, is niet meer op te halen. Bij een uitrol is
  dat normaal; anders even kijken waarom de pod weg is.
- **Loes-run mislukt** (`failed`, melding van de watcher): opnieuw starten met
  `launchctl kickstart gui/$(id -u)/nl.crimsoncricket.loes`, of wachten op het volgende uur.

## De eerste run

De eerste run vindt alle bestaande ERROR- en WARN-fingerprints van alle applicaties tegelijk. Die
draai ik zonder sessie met Loes: `loes_runner.py --zonder-loes`. Alles wordt bekend, en de lijst
komt in `meldingen/inventaris-<datum>.md`. Die nemen we door: elke fingerprint komt op de lijst
met genegeerde fingerprints of krijgt een eigen issue.

## Handmatig draaien en testen

- Alleen ophalen en tonen, zonder status, sessie of dashboard:
  `/usr/bin/python3 -I ~/vault/scripts/loes/loes_runner.py --dry-run`. Dit moet ik zelf doen: in
  een Claude-sessie in auto mode is SSH naar de hosts geblokkeerd.
- Logvoorbeelden bewaren: `--dry-run --opslaan MAP` (de ruwe uitvoer van kubectl per container).
- Offline tests (parsers, normalisatie, overlap, gemiste runs en pods, sessies):
  `/usr/bin/python3 -I ~/vault/scripts/loes/test_loes.py`.
- Loes testen met nagemaakte logs: `--invoer PAD` (JSON met `pods` en `logs`, zie
  `logs.BestandBron`). Loes krijgt te horen dat het een test is, en `TEST` komt in het onderwerp.
  Een test raakt de echte status alleen met `--status MAP`.
- De plist installeren of gewijzigd: kopiëren naar `~/Library/LaunchAgents/` en
  `launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/nl.crimsoncricket.loes.plist`
  (eerst `launchctl bootout gui/$(id -u)/nl.crimsoncricket.loes` als hij al geladen is).

## Waar alles staat

| Wat | Waar |
| --- | --- |
| Runner | `scripts/loes/loes_runner.py`, `logs.py` (ophalen over SSH), `parsers.py` (entries en fingerprints) |
| Configuratie | `data/loes/config.json` (server-node, namespace, overlap, applicaties) |
| Genegeerde fingerprints | `data/loes/negeren.json` (elk met een reden) |
| Afgehandelde fingerprints | `data/loes/afgehandeld.json` (elk met een notitie: het issue, of waarom bekend gelaten) |
| Sessie met Loes | prompt en allowlist in `scripts/loes/headless/`, `nagaan.py` (read-only: `pods`, `logs`, `vorige`, `events`), `scripts/agent_mail_hook.py Loes` (alleen mail aan mij) |
| Schedule | `scripts/loes/nl.crimsoncricket.loes.plist`, elk uur |
| Meldingen en inventaris | `meldingen/` in deze map |
| Run-notitie voor het dashboard | `runs/loes-logs.md` in deze map, niet in git |
| Status, tellingen, lock en logs | `~/.loes/` (`status.json`, `tellingen.jsonl`, `runner.lock`, `logs/runner.log`, per sessie `logs/<melding>.jsonl`) |
| Tests | `scripts/loes/test_loes.py` |
| Agentnotitie | [[loes]] |

## Meer

- [[loes-logbewaking-beslissingen]]: waarom het zo werkt.
- [[loes-logbewaking-logboek]]: hoe het tot stand kwam.
