---
description: Hoe Ward de hosts en clusters van Pompkracht en shared hosting controleert en alleen bij een verandering meldt, met wat er bij een alarm gebeurt en waar alles staat
tags: [pompkracht, ward, monitoring, routine]
cssclasses: [wide-page]
---

# Ward: bewaking van de hosts

Ward controleert elke ochtend om 9:00 de 20 hosts van Pompkracht en shared hosting (`pompkracht-prd`,
`pompkracht-dev` en `shared-hosting`, de HAProxy-hosts en de k3s-nodes) en waarschuwt mij als er
iets verandert. Het draait op mijn laptop, onder launchd, met een eigen job per check (PKI-1171),
zodat elke check een eigen schedule kan hebben en een mislukte of trage check de andere niet
ophoudt.

De eerste check hoort bij Java4Shell (CVE-2026-114938, PKI-1132): zolang de hosts een CPU zonder
`avx512vbmi` hebben, zijn we niet kwetsbaar. Verschijnt die flag, dan is een hotfix nodig. Sinds
PKI-1161 controleert Ward ook elke dag de schijfruimte, die eerder alleen in de maandelijkse
systeemcheck met de hand werd bekeken, en sinds PKI-1162 het gebruik van de persistent volume
claims in de k3s-clusters. Sinds PKI-1172 kijkt Ward elk uur naar herstarts van containers in het
productiecluster, wat eerder met de hand gebeurde in de maandelijkse systeemcheck. Sinds PKI-1156
controleert Ward elke dag de vervaldatum van de TLS-certificaten die interne endpoints (KurrentDB)
echt serveren, en sinds PKI-1181 de publieke certificaten van Let's Encrypt. Sinds PKI-1182 kijkt Ward elke dag of Bareos genoeg vrije volumes heeft, bij Pompkracht en
bij shared hosting.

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
   runner met `--alleen <check>` start. `herstarts` draait elk uur, de andere zeven elke dag om 9:00, tegelijk: elke check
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
| `pvc` | gebruik van de gemounte PVC's per k3s-node (`sudo -n df -P -a`), met namen uit `k3s kubectl get pv` op de server-node | een PVC op 80% of meer, node onbereikbaar, uitvoer niet te lezen, naam van een PVC niet te vinden, eigen drempels voor een PVC die niet bestaat, of k3s-node van een onbekend cluster | een PVC op 90% of meer |
| `certificaten` | vervaldatum van het certificaat dat elke pod achter een intern TLS-endpoint serveert (`openssl s_client` vanaf de server-node naar het pod-IP) | minder dan 25 dagen, pods, een regel van kubectl of certificaat niet te lezen, geen pod klaar, server-node onbereikbaar | minder dan 7 dagen, of verlopen |
| `certificaten-publiek` | het certificaat dat elke publieke hostnaam serveert, vanaf de laptop (keten, hostnaam en vervaldatum), en de hostnamen van de ingresses tegenover de referentie | minder dan 25 dagen, onbereikbaar, TLS-verbinding mislukt, hostnaam erbij of weg, ingresses niet op te halen of niet te lezen | minder dan 7 dagen, verlopen, verkeerde hostnaam of niet vertrouwd |
| `bareos` | aandeel van de volumes in de pool `Scratch` (`list pools` in `bconsole`, via `k3s kubectl exec` op de server-node), voor `pompkracht-prd` en `shared-hosting` | minder dan 20%, server-node onbereikbaar, pools niet op te halen of niet te lezen | minder dan 10% |
| `herstarts` | elk uur de herstarts van containers in `pompkracht-prd`, alle namespaces (`k3s kubectl get pods -A -o json` op de server-node) | `OOMKilled`, een onbekende herstart, een bekende boven zijn maximum, een golf, een verloren reden, een herstart zonder workload, server-node onbereikbaar of uitvoer niet te lezen | - |

Een ander CPU-model zonder VBMI is nog niet gevaarlijk, maar wel een vroeg teken dat TransIP iets
verandert. Alles wat niet `ok` is, blijft als aandachtspunt op het dashboard staan tot het subject
weer `ok` is, ik de referentie aanpas, of ik de run op `resolved` zet. Dat laatste blijft gelden tot
er een aandachtspunt bij komt of verandert; zie `Afhandelen` in [[ward]].

Wat telt als verandering, is de fingerprint van een uitkomst: bij `ok` alleen de uitkomst, bij een
host die niet antwoordt `onbereikbaar` (zonder de foutmelding van ssh), en anders de reden, of het
deel ervan dat de `fingerprint` van de check overhoudt. Hetzelfde woord als bij Loes
([[loes-logbewaking]]).

De drempels van `schijf` staan in de referentie (`warn` en `alarm`, in procenten). Bij `schijf` telt
alleen een andere band als verandering (`75% of meer`, `90% of meer`), niet een ander percentage:
een host die boven 75% blijft, levert niet elke dag een mail op. Het aandachtspunt op het dashboard
noemt daarom alleen de band; het percentage en wat er vrij is, staan in de run-notitie
`runs/ward-schijf.md`. Op de k3s-nodes van dev en prd ruimt de kubelet zelf images op boven 70%
(PKI-1160), op die van shared-hosting pas boven 85%; pods zet hij overal uit bij 95%.

De check `pvc` werkt hetzelfde: drempels `warn` en `alarm` in de referentie, en alleen een andere
bevinding telt (welke PVC in welke band zit), niet een ander percentage. In de referentie staat ook
per cluster de server-node (`clusters`), waar de runner over SSH `sudo -n k3s kubectl get pv` draait
voor de namen (`namespace/naam`) bij de uuid's: geen tunnel, dus geen conflict met mijn eigen
tunnels. De nodes van een cluster zijn de hosts die met `<cluster>-k3s-` beginnen. Alleen PVC's die
op een pod gemount zijn, tellen mee; local-path-volumes staan op `/` en vallen onder `schijf`.

Een PVC kan eigen drempels hebben, in `pvc.per_pvc` met als sleutel `cluster/namespace/naam`
(PKI-1173). Dat geldt nu alleen voor de opslag van Bareos in productie,
`pompkracht-prd/prd-1/backups-bareos-storage-0`: `warn` vanaf 90%, `alarm` vanaf 95%, omdat het gebruik
van nature schommelt. Een override die niet klopt (`warn` niet onder `alarm`, een onbekend cluster, een
andere sleutel) laat de check mislukken. Staat de PVC niet in `kubectl get pv`, of zijn de namen van het
cluster niet op te halen, dan is dat `warn`, met de sleutel als subject.

### Certificaten

Aanleiding is PKI-1153: de `Certificate` `kurrentdb-notifications-tls` bleef `Ready` terwijl
KurrentDB een verlopen certificaat serveerde, omdat de pod het vernieuwde secret niet had ingelezen.
De check kijkt daarom naar wat de pod serveert, niet naar cert-manager.

In de referentie (`certificaten`): de drempels `warn` en `alarm` (in dagen) en per cluster de
server-node en de endpoints, als `namespace/service:poort`:

```json
"clusters": {
  "pompkracht-dev": {"server": "pompkracht-dev-k3s-0", "endpoints": ["staging/kurrentdb-notifications:2113"]},
  "pompkracht-prd": {"server": "pompkracht-prd-k3s-0", "endpoints": ["prd-1/kurrentdb-notifications:2113"]}
}
```

Per cluster één SSH-verbinding naar de server-node. Die zoekt met `sudo -n k3s kubectl get endpointslices`
(label `kubernetes.io/service-name`) de pods achter elke service die klaar zijn, en leest van elke pod het certificaat met
`openssl s_client -connect <pod-IP>:<poort>` en `openssl x509 -noout -enddate`. De poort is dus de
poort van de pod (bij KurrentDB gelijk aan die van de service). Het subject is
`cluster/namespace/service:poort`, zoals `pompkracht-prd/prd-1/kurrentdb-notifications:2113`.

cert-manager vernieuwt 30 dagen voor het verlopen. Een pod die een certificaat met minder dan 25
dagen serveert, heeft het vernieuwde certificaat dus niet ingelezen, zo'n 3,5 week voor het
verloopt. Zoals bij `pvc` beginnen de details per pod met de band of de reden, zonder het aantal
dagen, en telt alleen dat deel als verandering.

KurrentDB is in beide clusters het enige endpoint met een certificaat van de interne issuer
(`pk-infra-internal`, alleen in de chart `kurrentdb` van infra). Komt er een bij, dan zet ik hem in
de referentie.

### Publieke certificaten

De check `certificaten-publiek` (PKI-1181) bewaakt de certificaten die cert-manager bij Let's Encrypt haalt
en Traefik serveert. Hij merkt een mislukte vernieuwing op (ACME-challenge, rate limit, DNS), en een
certificaat dat Traefik niet oppakte.

In de referentie (`certificaten-publiek`) staan de drempels en per cluster de server-node, de ClusterIssuer
en de verwachte hostnamen. De issuer heet `pk-infra` bij Pompkracht en `infra` bij shared-hosting.

1. Over SSH haalt de check op elke server-node de ingresses op en neemt daaruit de hostnamen met die issuer.
   Een hostnaam die niet in de referentie staat, of er wel in staat maar geen ingress meer heeft, is `warn`.
   Het subject `cluster/ingresses` zegt of het ophalen lukte; lukt het niet, dan gaat de meting wel door.
2. Vanaf de laptop maakt hij met elke hostnaam een TLS-verbinding (subject `cluster/hostnaam`), met `ssl` van
   Python. Dat controleert ook de keten en de hostnaam: zonder bruikbaar certificaat serveert Traefik
   `TRAEFIK DEFAULT CERT`, en dat is een jaar geldig. Mislukt de verbinding, dan volgt na vijf seconden één
   nieuwe poging.

Een nieuwe publieke hostnaam geeft dus één melding, en blijft als aandachtspunt staan tot ik hem in de
referentie zet.

### Bareos

Is de pool `Scratch` leeg en is er geen ander volume te hergebruiken, dan wachten de back-upjobs en
komen er geen back-ups meer. De check rekent zoals het Just recipe `bareos::scratch-pool-usage`:
`NumVols` van `Scratch` gedeeld door de som over alle pools. Hij draait over SSH op de server-node, dus
zonder tunnel of kubectl-context. In de referentie (`bareos.clusters`) staan per cluster de server-node,
de namespace en de drempels. Het subject is `cluster/namespace/scratch-pool`. Alleen een andere band telt
als verandering, niet een ander percentage.

Het verloop staat in `data/ward/bareos-volumes.csv`: bij elke echte run per cluster en pool het aantal
volumes (`tijdstip,cluster,namespace,pool,volumes`), om te zien welke pool groeit.
Lukte een meting niet, dan staan er geen regels, ook geen nul.

### Herstarts

`restartCount` telt over het hele leven van een pod, dus de check kijkt naar de toename sinds de
vorige run. Daarvoor houdt hij een geschiedenis bij in `~/.ward/status/herstarts-geschiedenis.json`:
per container de laatste teller en elke herstart die hij zag (31 dagen). Kubernetes bewaart alleen
de laatste beëindiging van een container; herstart hij twee keer tussen twee runs, dan is de reden van
de eerste weg. Daarom elk uur.

Een herstart heet naar wat stabiel is: `namespace/workload/container/reden/exitcode`, zoals
`kube-system/openstack-cloud-controller-manager/openstack-cloud-controller-manager/Error/1`. De
workload is de eigenaar van de pod (Deployment, StatefulSet, DaemonSet of de CronJob van een Job),
dus een vervangen pod met een nieuwe naam valt onder dezelfde sleutel. Die sleutel is het subject van
de bevinding. Een init-container die opnieuw draaide na een herstart van de pod, heeft geen laatste
beëindiging; dan telt zijn huidige (meestal `Completed/0`), met de starttijd.

| Bevinding | Fingerprint (telt als verandering) | Wanneer |
| --- | --- | --- |
| `OOMKilled` | `OOMKilled 2026-12-07 10:14` | altijd, ook bij een bekende workload: elke OOM-kill is een nieuwe melding |
| onbekende herstart | `onbekend, laatste <tijd>` | sleutel niet in `herstarts.bekend`: elke herstart een nieuwe melding |
| bekende herstart boven verwacht | `boven verwacht` | meer dan `max` in `periode`: één melding, niet elk uur |
| bekende herstart niet bevestigd | `niet bevestigd, laatste <tijd>` | het logpatroon (`log`) staat niet in de vorige instantie, of de logs zijn niet op te halen |
| golf | `golf <tijd van de eerste>` (subject `golf`) | herstarts in minstens `golf.workloads` workloads, met telkens hooguit `golf.minuten` ertussen: één melding in plaats van een per container |
| reden verloren | `reden verloren, laatste <tijd>` | vaker herstart dan de laatste beëindiging laat zien |
| niet toe te schrijven | `niet toe te schrijven, laatste <tijd>` | pod zonder workload als eigenaar |
| cluster | `onbereikbaar`, of de reden (subject `pompkracht-prd`) | server-node antwoordt niet, uitvoer niet te lezen, of een teller daalde |

Na 24 uur zonder nieuwe herstart van die sleutel (of golf) is de bevinding weg: herstel, zonder
model en zonder mail. De herstarts in een golf tellen verder niet mee, behalve een `OOMKilled`.
Antwoordt de server-node niet, dan beoordeelt de check de geschiedenis zonder nieuwe gegevens: de
bekende bevindingen blijven staan en de geschiedenis verandert niet.

In de referentie (`herstarts`): het cluster, de server-node, de drempels van een golf, en de bekende
herstarts in `bekend`, elk met `reden`, `log`, `max` en `periode` (zoals `7d` of `12h`, hooguit 30
dagen):

```json
"bekend": {
  "kube-system/openstack-cloud-controller-manager/openstack-cloud-controller-manager/Error/1": {
    "reden": "leader election: ...", "log": "leader ?election lost|failed to renew lease",
    "max": 1, "periode": "7d"}
}
```

`log` is een reguliere expressie (zonder onderscheid tussen hoofd- en kleine letters). Bij elke nieuwe
herstart van een bekende sleutel haalt de check meteen de laatste 300 regels van de vorige instantie
op (`kubectl logs --previous`, weg na de volgende herstart) en zoekt het patroon. Alleen een
bevestigde herstart telt als bekend; anders is het `niet bevestigd`, want dezelfde sleutel betekent
alleen dezelfde exitcode. Een bekende herstart zonder reden of logpatroon laat de runner falen, en
`OOMKilled` kan niet bekend zijn.

De vijf bekende herstarts zijn controllers met leader election: de
`openstack-cloud-controller-manager`, de sidecars `csi-attacher`, `csi-provisioner` en `csi-resizer`
van `csi-cinder-controllerplugin`, en `trust-manager`, elk max 1 per 7 dagen. Ze stoppen met
`leader election lost` of `failed to renew lease` als de API-server niet op tijd antwoordt.
`elastic-operator` en `psmdb-operator` (workload `psmdb-operator-single`) draaien zonder leader
election: elke herstart daarvan is onbekend en dus een melding.

De eerste run (nog geen geschiedenis) legt alleen de tellers vast en schrijft een inventaris in
`meldingen/` (alle containers met herstarts, met de sleutel van hun laatste beëindiging, de
OOM-kills en de golven), zonder sessie met Ward. Met `--dry-run` toont hij die alleen. Daaruit kies
ik de bekende herstarts.

Op het dashboard heeft `herstarts` interval `12h`: hij draait elk uur, maar 's nachts slaapt de
laptop, en `Stil` na een paar uur zou elke ochtend vals alarm zijn.

## Wat ik doe bij een melding

- **`alarm` (`avx512vbmi`):** de hotfix uit PKI-1132 uitrollen: alleen de upgrade van het base
  image, of `JAVA_TOOL_OPTIONS=-XX:-UseBASE64Intrinsics` als er nog geen gepatcht Temurin-image is.
- **`warn`, ander CPU-model:** nagaan wat TransIP veranderd heeft. Is het bewust en veilig, dan pas
  ik `model` in de referentie aan.
- **`alarm`, schijf 90% of meer:** vandaag ingrijpen, want bij 95% zet de kubelet pods uit. In de
  melding staat waar de ruimte zit (containerd-images of `/var/log`).
- **`warn`, schijf 75% of meer:** binnen een paar dagen uitzoeken wat er groeit. Op dev en
  prd lost image-GC het niet op, dus zijn het images in gebruik, logs of iets anders. Op
  shared-hosting ruimt de kubelet pas boven 85% op, dus daar kunnen het ook ongebruikte images zijn.
- **`alarm`, PVC 90% of meer:** vandaag de PVC vergroten of opruimen; een volle PVC laat de
  database of app vastlopen.
- **`warn`, PVC 80% of meer:** binnen een paar dagen vergroten of uitzoeken wat er groeit. Rond 60%
  is een goede benutting.
- **`warn`, eigen drempels voor een PVC die niet in `kubectl get pv` staat:** is de PVC hernoemd of
  verwijderd, dan pas ik `pvc.per_pvc` in de referentie aan.
- **`warn`, naam van een PVC niet te vinden, of namen niet op te halen:** met `nagaan.py SERVER pv`
  kijken of de PV bestaat en een claim heeft, of waarom `kubectl` op de server-node faalt.
- **`herstarts`, `OOMKilled`:** de geheugenlimiet verhogen of het lek zoeken; de melding noemt de
  limiet en de laatste regels van de vorige instantie.
- **`herstarts`, onbekend:** past het bij normaal gedrag, dan zet ik de sleutel in `herstarts.bekend`
  met een reden, een maximum en een periode; anders de oorzaak oplossen.
- **`herstarts`, boven verwacht:** nagaan wat er anders is dan normaal, of het maximum bijstellen.
- **`herstarts`, golf:** node of API-server nagaan (melding van Ward: node-status, events).
- **`herstarts`, reden verloren of niet toe te schrijven:** de pod bekijken; bij een pod zonder
  workload nagaan waar hij vandaan komt.
- **`certificaten`, minder dan 25 dagen:** de pod heeft het vernieuwde certificaat niet ingelezen.
  Met `nagaan.py SERVER certificaten` (`NOTAFTER` van cert-manager) en `nagaan.py SERVER geserveerd
  NAMESPACE SERVICE POORT` (wat de pod serveert) nagaan of het secret wel vernieuwd is. Zo ja: waarom
  de `cert-reloader` (PKI-1155) het niet oppakte, en de pod herstarten; zo nee: cert-manager nagaan.
- **`certificaten`, minder dan 7 dagen of verlopen:** vandaag de pod herstarten (of cert-manager
  repareren): met een verlopen certificaat verbinden clients zoals `notifications` niet meer.
- **`certificaten`, niet te lezen of geen pod klaar:** met `nagaan.py SERVER geserveerd ...` en
  `pod`/`podevents` kijken of de pod draait en TLS serveert.
- **`certificaten-publiek`, minder dan 25 dagen:** de vernieuwing is mislukt, of Traefik serveert nog het oude
  certificaat. `nagaan.py laptop publiek HOSTNAAM` toont wat er geserveerd wordt, `nagaan.py SERVER
  certificaten` wat cert-manager heeft, en `nagaan.py SERVER acme` waarom een order of challenge mislukt.
- **`certificaten-publiek`, `alarm`:** hetzelfde, maar vandaag: bezoekers krijgen een certificaatfout, of
  krijgen die binnen een week.
- **`certificaten-publiek`, hostnaam erbij of weg:** klopt de wijziging (`nagaan.py SERVER ingresses`), dan pas
  ik `hostnamen` in de referentie aan.
- **`certificaten-publiek`, onbereikbaar:** DNS en HAProxy nagaan. Alles tegelijk onbereikbaar wijst op het
  netwerk van de laptop.
- **`bareos`, minder dan 20% of 10% in `Scratch`:** bij `warn` binnen een paar dagen, bij `alarm` vandaag
  de schijf vergroten en volumes labelen (`docs/bareos-operations.md` in infra of shared-hosting), of
  bewaartermijnen inkorten. `nagaan.py SERVER pools prd-1` laat zien in welke pools de volumes zitten.
- **`bareos`, pools niet op te halen of niet te lezen:** nagaan of de Director-pod draait en of `bconsole`
  antwoordt.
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
  lagere drempels voor `schijf` of `pvc`. Bij `herstarts` leest ook zo'n test de echte geschiedenis,
  maar schrijft hij niets.
- Ward testen met nagemaakte uitkomsten: `--uitkomsten PAD` (JSON `{check: {subject: [uitkomst,
  details]}}`), eventueel met `--alleen <check>`. Ward krijgt dan te horen dat het een test is, en
  `TEST` komt in het onderwerp. Een test raakt een status alleen met `--status MAP` (een map met
  `<check>.json`).
- Een andere check toevoegen: een module in `scripts/ward/checks/` met `NAAM` en
  `check(hosts, referentie)`, die `{subject: (uitkomst, details)}` teruggeeft, een eigen deel in de
  referentie, een regel in `CHECKS`, een plist `scripts/ward/nl.crimsoncricket.ward-<check>.plist`
  met het schedule, en een duur in `interval` van [[ward]]. Bevatten de details een waarde die elke
  dag verschilt, geef de module dan ook `fingerprint(details)`, met alleen wat als verandering telt
  (zoals `schijf`). Moet de check weten wat hij vorige keer zag, geef hem dan `GESCHIEDENIS = True`
  (zoals `herstarts`): dan krijgt hij de geschiedenis van de vorige run en geeft hij een nieuwe terug.
  Moet het verloop bewaard blijven, geef hem dan `METINGEN` (zoals `bareos`).
- Een plist gewijzigd of erbij: `launchctl bootout gui/$(id -u)/nl.crimsoncricket.ward-<check>`
  (niet nodig bij een nieuwe), opnieuw kopiëren naar `~/Library/LaunchAgents/` en
  `launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/nl.crimsoncricket.ward-<check>.plist`.

## Waar alles staat

| Wat | Waar |
| --- | --- |
| Runner en checks | `scripts/ward/ward_runner.py`, `ssh.py`, `checks/`, offline tests in `test_ward.py` |
| Referentie | `data/ward/baseline.json` |
| Verloop van de Bareos-volumes | `data/ward/bareos-volumes.csv` |
| Sessie met Ward | prompt en allowlist in `scripts/ward/headless/`, `nagaan.py` (read-only commando's, ook `schijf`: `df -h /` en `du` van containerd en `/var/log`; `pvc`: de gemounte PVC's op een node; `pv`: `kubectl get pv,pvc -A` op een server-node; `certificaten`: de `Certificate`s van cert-manager, en met namen `geserveerd` (het certificaat dat elke pod serveert); `ingresses` en `acme`: de ingresses met issuer en hostnamen, en de orders en challenges; `laptop publiek HOSTNAAM`: het certificaat dat een publieke hostnaam uit de referentie serveert, zonder SSH; `pools` met een namespace: de pools van Bareos; voor `herstarts` op de server-node `herstarts`, `nodes`, `events`, en met namen `vorige` (logs met `--previous`), `pod`, `podevents` en `node`), `scripts/agent_mail_hook.py Ward` (alleen mail aan mij, gedeeld met Loes) |
| Schedule | per check `scripts/ward/nl.crimsoncricket.ward-<check>.plist`, geladen in `~/Library/LaunchAgents/` |
| Meldingen (bevindingen en herstel) | `meldingen/ward-<datum>-<check>.md` in deze map (eerder `ward-<datum>.md`) |
| Run-notities voor het dashboard | `runs/ward-<check>.md` in deze map, niet in git |
| Status, locks en logs | `~/.ward/`, per check: `status/<check>.json`, `locks/<check>.lock`, `logs/<check>.log`; `status/herstarts-geschiedenis.json` (tellers en herstarts); gedeeld: `locks/ssh.lock`; per sessie `logs/<melding>.jsonl` |
| Agentnotitie voor het dashboard | [[ward]] |
| YouTrack | PKI-1133 (opzet), PKI-1132 (Java4Shell en de hotfix), PKI-1161 (schijfcheck), PKI-1162 (PVC-check), PKI-1173 (drempels per PVC), PKI-1171 (job per check, subjects), PKI-1170 en PKI-1172 (herstarts), PKI-1156 (certificaten), PKI-1181 (publieke certificaten), PKI-1182 (Bareos), SH-11 (herstarts op shared hosting) |

## Openstaand

- Meer checks: kernelversies, en of de back-ups zelf slagen.
- Het log toont per check elke run de hele tabel (tot 20 regels per check). Korter maken als het te groot wordt.

## Meer

- [[ward-bewaking-beslissingen]]: waarom het zo werkt.
- [[ward-bewaking-logboek]]: hoe het tot stand kwam.
