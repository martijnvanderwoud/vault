---
description: Hoe Ward elke ochtend de hosts van Pompkracht controleert en alleen bij een verandering meldt, met wat er bij een alarm gebeurt en waar alles staat
tags: [pompkracht, ward, monitoring, routine]
cssclasses: [wide-page]
---

# Ward: bewaking van de hosts

Ward controleert elke ochtend om 9:00 de 20 hosts van Pompkracht (`pompkracht-prd`,
`pompkracht-dev` en `shared-hosting`, de HAProxy-hosts en de k3s-nodes) en waarschuwt mij als er
iets verandert. Het draait op mijn laptop, onder launchd, met een eigen job per check (PKI-1171),
zodat elke check een eigen schedule kan hebben en een mislukte of trage check de andere niet
ophoudt.

De eerste check hoort bij Java4Shell (CVE-2026-114938, PKI-1132): zolang de hosts een CPU zonder
`avx512vbmi` hebben, zijn we niet kwetsbaar. Verschijnt die flag, dan is een hotfix nodig. Sinds
PKI-1161 controleert Ward ook elke dag de schijfruimte, die eerder alleen in de maandelijkse
systeemcheck met de hand werd bekeken, en sinds PKI-1162 het gebruik van de persistent volume
claims in de k3s-clusters. Later komen er meer checks bij, zoals certificaten, kernelversies en
back-ups.

## Hoe een run verloopt

```mermaid
flowchart TD
    start["launchd start de job van één check<br>(eigen schedule)"]
    checks["De check via SSH op alle hosts<br>(script, geen model)"]
    vgl{"Veranderd sinds de vorige<br>geslaagde run van deze check?"}
    niets["Alleen een logregel<br>en de tijd van de run"]
    slechter["Een subject slechter:<br>sessie met Ward"]
    ward["Ward gaat het na op de host,<br>schrijft een melding en mailt mij"]
    herstel["Alleen herstel naar ok:<br>korte melding en macOS-melding"]
    dash["Run-notitie van de check<br>op het agents-dashboard"]
    start --> checks --> vgl
    vgl -- nee --> niets --> dash
    vgl -- slechter --> slechter --> ward --> dash
    vgl -- alleen herstel --> herstel --> dash
```

1. **Check.** Elke check heeft een eigen launchd-job (`nl.crimsoncricket.ward-<check>`), die de
   runner met `--alleen <check>` start. Nu draaien alle vier elke dag om 9:00, tegelijk: elke check
   heeft een eigen lock en status. Alleen over SSH gaan ze om de beurt (een gedeelde lock), want
   tegelijk zijn het te veel verbindingen voor de HAProxy-hosts. Een script maakt per host één SSH-verbinding en vergelijkt het
   resultaat met de referentie in `data/ward/baseline.json`. Er is geen model bij betrokken. Een
   check geeft per subject een uitkomst: bij de huidige checks is een subject een host, maar het kan
   ook iets anders zijn, zoals een workload waarvan de pods tussen nodes verhuizen.
2. **Vergelijken.** De runner vergelijkt de uitkomsten met de laatste geslaagde run van dezelfde
   check, op hun fingerprint (zie hieronder). Een bekend probleem levert niet elke dag opnieuw iets
   op.
3. **Alleen bij een verandering naar slechter** start een headless sessie met Ward, één per check
   die het nodig heeft. Ward gaat de
   bevinding na op de host (met een vaste set read-only commando's), schrijft een melding in
   `meldingen/` en mailt mij vanaf de zakelijke Gmail, met `Ward` in het onderwerp. Mail kan alleen
   naar martijn@crimsoncricket.nl.
4. **Alleen herstel naar `ok`:** de runner schrijft zelf een korte melding en geeft een
   macOS-melding, zonder model en zonder mail.
5. **Dashboard.** Per check staat de laatste run op het agents-dashboard
   (`gebieden/agents/dashboard.md`), ook als er niets aan de hand is. Geeft de check een fout, dan
   staat hij daar als `failed`. Is een check langer dan zijn interval niet begonnen, dan staat hij
   onder `Stil` (`interval` in [[ward]], per check).

## De checks en hun uitkomsten

| Check | Wat | `warn` | `alarm` |
| --- | --- | --- | --- |
| `hosts` | de hostlijst in `~/.ssh/config` tegenover de referentie | een host erbij of verdwenen | - |
| `cpu` | CPU-model en flags uit `/proc/cpuinfo` | ander model dan Cascadelake, of host onbereikbaar | `avx512vbmi` aanwezig |
| `schijf` | gebruik van `/` uit `df -P /` | 75% of meer, host onbereikbaar, of uitvoer van `df` niet te lezen | 90% of meer |
| `pvc` | gebruik van de gemounte PVC's per k3s-node (`sudo -n df -P -a`), met namen uit `k3s kubectl get pv` op de server-node | een PVC op 80% of meer, node onbereikbaar, uitvoer niet te lezen, naam van een PVC niet te vinden, of k3s-node van een onbekend cluster | een PVC op 90% of meer |

Een ander CPU-model zonder VBMI is nog niet gevaarlijk, maar wel een vroeg teken dat TransIP iets
verandert. Alles wat niet `ok` is, blijft als aandachtspunt op het dashboard staan tot het subject
weer `ok` is of ik de referentie aanpas.

Wat telt als verandering, is de fingerprint van een uitkomst: bij `ok` alleen de uitkomst, bij een
host die niet antwoordt `onbereikbaar` (zonder de foutmelding van ssh), en anders de reden, of het
deel ervan dat de `fingerprint` van de check overhoudt. Hetzelfde woord als bij Loes
([[loes-logbewaking]]).

De drempels van `schijf` staan in de referentie (`warn` en `alarm`, in procenten). Bij `schijf` telt
alleen een andere band als verandering (`75% of meer`, `90% of meer`), niet een ander percentage:
een host die boven 75% blijft, levert niet elke dag een mail op. Het aandachtspunt op het dashboard
noemt daarom alleen de band; het percentage en wat er vrij is, staan in de run-notitie
`runs/ward-schijf.md`. Op de k3s-nodes ruimt de kubelet zelf images op boven 70% en zet hij pods uit
bij 95% (PKI-1160).

De check `pvc` werkt hetzelfde: drempels `warn` en `alarm` in de referentie, en alleen een andere
bevinding telt (welke PVC in welke band zit), niet een ander percentage. In de referentie staat ook
per cluster de server-node (`clusters`), waar de runner over SSH `sudo -n k3s kubectl get pv` draait
voor de namen (`namespace/naam`) bij de uuid's: geen tunnel, dus geen conflict met mijn eigen
tunnels. De nodes van een cluster zijn de hosts die met `<cluster>-k3s-` beginnen. Alleen PVC's die
op een pod gemount zijn, tellen mee; local-path-volumes staan op `/` en vallen onder `schijf`.

## Wat ik doe bij een melding

- **`alarm` (`avx512vbmi`):** de hotfix uit PKI-1132 uitrollen: alleen de upgrade van het base
  image, of `JAVA_TOOL_OPTIONS=-XX:-UseBASE64Intrinsics` als er nog geen gepatcht Temurin-image is.
- **`warn`, ander CPU-model:** nagaan wat TransIP veranderd heeft. Is het bewust en veilig, dan pas
  ik `model` in de referentie aan.
- **`alarm`, schijf 90% of meer:** vandaag ingrijpen, want bij 95% zet de kubelet pods uit. In de
  melding staat waar de ruimte zit (containerd-images of `/var/log`).
- **`warn`, schijf 75% of meer:** binnen een paar dagen uitzoeken wat er groeit. Image-GC lost het
  niet op, dus het zijn images in gebruik, logs of iets anders.
- **`alarm`, PVC 90% of meer:** vandaag de PVC vergroten of opruimen; een volle PVC laat de
  database of app vastlopen.
- **`warn`, PVC 80% of meer:** binnen een paar dagen vergroten of uitzoeken wat er groeit. Rond 60%
  is een goede benutting.
- **`warn`, naam van een PVC niet te vinden, of namen niet op te halen:** met `nagaan.py SERVER pv`
  kijken of de PV bestaat en een claim heeft, of waarom `kubectl` op de server-node faalt.
- **`warn`, k3s-node van een onbekend cluster:** het cluster met zijn server-node toevoegen aan
  `pvc.clusters` in de referentie.
- **`warn`, uitvoer van `df` niet te lezen:** met de hand `df -P /` op de host draaien en de check
  aanpassen als de uitvoer er anders uitziet.
- **`warn`, host erbij of weg:** klopt de wijziging in `~/.ssh/config`, dan pas ik `hosts` in de
  referentie aan.
- **`warn`, onbereikbaar:** de host bekijken. Verdwijnt vanzelf zodra de host weer antwoordt.
- **Ward-run mislukt** (`failed` op het dashboard, melding van de watcher): de check gaf een fout
  (de traceback staat in `~/.ward/logs/<check>.log`) of de sessie met Ward mislukte. Opnieuw starten
  met `launchctl kickstart gui/$(id -u)/nl.crimsoncricket.ward-<check>` (het staat in `resume`), of
  wachten op de volgende run van die check. De oude status blijft staan, dus de verandering wordt
  niet gemist.
- **Ward onder `Stil`** met een check (langer dan zijn interval geen run, bijvoorbeeld omdat de
  laptop uit stond): die check met de hand starten, zoals hierboven.

De referentie pas ik altijd met de hand aan, nooit automatisch.

## Handmatig draaien en testen

- Alleen de uitkomsten bekijken, zonder sessie, status of dashboard:
  `/usr/bin/python3 -I ~/vault/scripts/ward/ward_runner.py --dry-run` (alle checks) of met
  `--alleen <check>`. Dit moet ik zelf doen: in een Claude-sessie in auto mode is SSH naar de hosts
  geblokkeerd.
- De offline tests (zonder SSH en zonder model): `/usr/bin/python3 -I ~/vault/scripts/ward/test_ward.py`.
- Een `warn` testen: `--referentie` met een kopie van de referentie met een ander `model`, of met
  lagere drempels voor `schijf` of `pvc`.
- Ward testen met nagemaakte uitkomsten: `--uitkomsten PAD` (JSON `{check: {subject: [uitkomst,
  details]}}`), eventueel met `--alleen <check>`. Ward krijgt dan te horen dat het een test is, en
  `TEST` komt in het onderwerp. Een test raakt een status alleen met `--status MAP` (een map met
  `<check>.json`).
- Een andere check toevoegen: een module in `scripts/ward/checks/` met `NAAM` en
  `check(hosts, referentie)`, die `{subject: (uitkomst, details)}` teruggeeft, een eigen deel in de
  referentie, een regel in `CHECKS`, een plist `scripts/ward/nl.crimsoncricket.ward-<check>.plist`
  met het schedule, en een duur in `interval` van [[ward]]. Bevatten de details een waarde die elke
  dag verschilt, geef de module dan ook `fingerprint(details)`, met alleen wat als verandering telt
  (zoals `schijf`).
- Een plist gewijzigd of erbij: `launchctl bootout gui/$(id -u)/nl.crimsoncricket.ward-<check>`
  (niet nodig bij een nieuwe), opnieuw kopiëren naar `~/Library/LaunchAgents/` en
  `launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/nl.crimsoncricket.ward-<check>.plist`.

## Waar alles staat

| Wat | Waar |
| --- | --- |
| Runner en checks | `scripts/ward/ward_runner.py`, `ssh.py`, `checks/`, offline tests in `test_ward.py` |
| Referentie | `data/ward/baseline.json` |
| Sessie met Ward | prompt en allowlist in `scripts/ward/headless/`, `nagaan.py` (read-only commando's, ook `schijf`: `df -h /` en `du` van containerd en `/var/log`; `pvc`: de gemounte PVC's op een node; `pv`: `kubectl get pv,pvc -A` op een server-node), `scripts/agent_mail_hook.py Ward` (alleen mail aan mij, gedeeld met Loes) |
| Schedule | per check `scripts/ward/nl.crimsoncricket.ward-<check>.plist`, geladen in `~/Library/LaunchAgents/` |
| Meldingen (bevindingen en herstel) | `meldingen/ward-<datum>-<check>.md` in deze map (eerder `ward-<datum>.md`) |
| Run-notities voor het dashboard | `runs/ward-<check>.md` in deze map, niet in git |
| Status, locks en logs | `~/.ward/`, per check: `status/<check>.json`, `locks/<check>.lock`, `logs/<check>.log`; gedeeld: `locks/ssh.lock`; per sessie `logs/<melding>.jsonl` |
| Agentnotitie voor het dashboard | [[ward]] |
| YouTrack | PKI-1133 (opzet), PKI-1132 (Java4Shell en de hotfix), PKI-1161 (schijfcheck), PKI-1162 (PVC-check), PKI-1171 (job per check, subjects) |

## Openstaand

- Meer checks: certificaten, kernelversies, back-ups.
- Het log toont per check elke run de hele tabel (tot 20 regels per check). Korter maken als het te groot wordt.

## Meer

- [[ward-bewaking-beslissingen]]: waarom het zo werkt.
- [[ward-bewaking-logboek]]: hoe het tot stand kwam.
