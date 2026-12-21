---
description: Beslissingen achter Ward, de dagelijkse bewaking van de hosts van Pompkracht en shared hosting, met de reden erachter
tags: [pompkracht, ward, monitoring]
cssclasses: [wide-page]
---

# Ward: beslissingen

Waarom [[ward-bewaking]] werkt zoals het werkt. Hoe het zo gekomen is, staat in
[[ward-bewaking-logboek]].

## Opzet

- **Vanaf mijn laptop, niet in het cluster.** Er is geen monitoring in het cluster, en
  UptimeRobot doet alleen HTTP-checks van buitenaf. Een CronJob ziet de HAProxy-hosts niet en
  heeft geen kanaal om te melden. Via SSH vanaf mijn laptop doen alle 20 hosts mee, zoals bij de
  handmatige check op 2026-11-17. Nadeel: staat de laptop uit, dan is er geen run (zie `Stil`
  hieronder).
- **De hosts komen uit `~/.ssh/config`** (de `Host`-regels zonder wildcard). Daar staan precies de
  20 hosts van `pompkracht-prd`, `pompkracht-dev` en `shared-hosting`. De k3s-nodes lopen via
  `ProxyJump` over de HAProxy-host van hun cluster.
- **SSH via de keychain:** `UseKeychain yes` en `AddKeysToAgent yes`, en per cluster een
  `IdentityFile`, buiten de blokken van `infra/Justfile`. Geen aparte sleutel met een forced
  command op de hosts. Werkt SSH onder launchd niet, dan meldt de check onbereikbare hosts, dus
  een stille fout is uitgesloten.
- **Dagelijks om 9:00, met launchd.** launchd haalt een gemiste run in na slaapstand, maar niet als
  de laptop uit staat.
- **Een launchd-job per check** (PKI-1171), zoals bij Fien (een job per taak). Checks hebben een
  ander ritme nodig (herstarts van pods elk uur, de CPU-flags dagelijks), en zo houdt een mislukte
  of trage check de andere niet op. Elke check heeft daarom ook een eigen lock, status, run-notitie
  en sessie met Ward. Wat ze nog delen is de runner zelf; een fout daarin raakt alle checks, net als
  de SSH- en mailcode die Ward en Loes delen.
- **De agent heet Ward,** van *ward* (bewaken, vergelijk *warden*) en omdat het een Nederlandse
  naam is. De naam staat in de sessienaam, in de meldingen en in de onderwerpregel van de mails.

## Checks en uitkomsten

- **De checks zijn deterministisch, Ward is een agent.** Een gewone dag kost geen model. De runner
  start alleen een sessie met Ward als een subject slechter wordt.
- **Checks als losse modules** in `scripts/ward/checks/`, met één interface: hostlijst en referentie
  erin, per subject `ok`, `warn` of `alarm` met details eruit. Ook de check `hosts` (de hostlijst
  tegenover de referentie) is sinds PKI-1171 zo'n module, zodat hij een eigen job kan hebben; eerder
  zat hij in de runner.
- **Een subject in plaats van een host** (PKI-1171). Tot PKI-1171 gaf een check per host een
  uitkomst. Een herstart van een pod hoort bij een workload, niet bij een node: pods verhuizen tussen
  nodes. Een host is daarom één soort subject; de runner kijkt niet wat een subject is.
- **Drie uitkomsten:** `ok`, `warn` (ander CPU-model, host onbereikbaar, host erbij of weg) en
  `alarm` (`avx512vbmi` aanwezig). Een ander model zonder VBMI is nog niet gevaarlijk, maar wel een
  vroeg teken dat TransIP iets verandert.
- **De referentie pas ik met de hand aan, nooit automatisch** (`data/ward/baseline.json`).
- **Drempels van `pvc`: `warn` vanaf 80%, `alarm` vanaf 90%** (PKI-1162). Rond 60% is een goede
  benutting; boven 80% wordt het krap. De PVC's zijn klein (1 tot 6 GB), dus 90% laat soms maar
  100 MB over: hoger dan 90 gaat `alarm` niet.
- **Eigen drempels voor de opslag van Bareos: `warn` vanaf 90%, `alarm` vanaf 95%** (PKI-1173). Het
  gebruik schommelt van nature: het groeit terwijl back-ups draaien, en Bareos geeft daarna volumes
  vrij (op 7-12 van 73% naar 83% zonder dat er iets mis was). Rond 80% gaf dat steeds een sessie of een
  herstelmelding. De PVC is ongeveer 250 GB, dus bij 95% is er nog ongeveer 12 GB vrij; de grens van 90%
  voor `alarm` hierboven gaat over kleine PVC's.
- **Sleutel van `per_pvc` is `cluster/namespace/naam`, niet `namespace/naam`** (PKI-1173, anders dan in
  het issue stond). `prd-1/backups-bareos-storage-0` bestaat ook in shared-hosting, op een PVC van
  ongeveer 10 GB; die zou anders stil dezelfde hogere drempels krijgen.
- **Bareos: het aandeel in `Scratch`, als eigen check naast `pvc`** (PKI-1182). De schijf zegt te weinig:
  vrijgegeven volumes houden ruimte bezet tot de truncate van 03:50, terwijl ze al herbruikbaar zijn. Een
  eigen check houdt een fout van `bconsole` los van de PVC's.
- **Drempels van `bareos`: `warn` onder 20%, `alarm` onder 10%**, voor beide clusters (PKI-1182). Bij
  ongeveer 500 volumes is dat onder de 100 en onder de 50 vrije volumes; op 15-12 had Pompkracht 38,3%
  (192 van 501). Bij Pompkracht zitten de meeste volumes in gebruik in `HourlyPoolShortRetention` (232, 24 uur
  bewaard) en `DailyPoolShortRetention` (71, 7 dagen), niet in `MonthlyPool` (2).
- **Het verloop van de Bareos-volumes in een CSV in de vault, de logs niet** (PKI-1182). De logs en de
  status in `~/.ward/` zijn machine-uitvoer en zouden elke commit laten groeien. Het aantal volumes per pool
  is wel iets om terug te lezen, en hoort dus bij de data in `data/ward/`. Per pool en niet alleen het
  percentage, anders is niet te zien welke pool groeit.
- **Namen van de PVC's via `k3s kubectl` op de server-node, niet via een tunnel** (PKI-1162). Een
  tunnel vanaf de laptop vraagt eigen lokale poorten (anders botst hij met de tunnels uit het
  infra-project) en een tunnelproces dat ook na een afgebroken run opgeruimd moet worden. Over SSH
  blijft Ward bij wat hij al doet. Welke node per cluster server is, staat in de referentie
  (`pvc.clusters`), niet afgeleid: dev en prd uit de Ansible-inventaris van infra
  (`k3s_api_host`), shared-hosting aangenomen (`shared-hosting-k3s-0`, niet in infra). Is een naam
  niet te vinden, dan is dat `warn` en blijft de uuid staan, nooit stil alleen de uuid.
- **`sudo -n df -P -a` voor de PVC's** (PKI-1162): root omdat `df` anders de mounts onder
  `/var/lib/kubelet/pods` niet leest, en `-a` omdat `df` van een dubbel gemount device (pod-mount
  en globalmount van de CSI-driver) zonder `-a` er één kiest, niet per se de pod-mount.
- **Drempels van `schijf`: `warn` vanaf 75%, `alarm` vanaf 90%** (PKI-1161). De kubelet ruimt
  sinds PKI-1160 boven 70% zelf ongebruikte images op (tot 60%) en zet pods uit bij 95%
  (`evictionHard` 5% in de k3s-standaard). Boven 75% lost image-GC het dus niet op; 90% laat nog
  ruimte om in te grijpen voor de evictie. Nagekeken op 2026-12-15: `df` en de kubelet schelen
  minder dan 1 procentpunt, dus de drempels blijven staan. Uitzondering is shared-hosting, dat niet
  onder PKI-1160 valt: daar begint image-GC pas boven 85%. Dezelfde drempels gelden voor de HAProxy-hosts, die geen
  k3s hebben. Uitvoer van `df` die niet te lezen is, is `warn` met de reden, nooit `ok`.
- **Herstarts: elke bevinding een eigen subject** (PKI-1172): de sleutel
  `namespace/workload/container/reden/exitcode`, met in de fingerprint alleen de tijd van de laatste
  herstart (of `boven verwacht`). Met alle bevindingen van een workload in één subject zou een
  bevinding die na 24 uur wegvalt de fingerprint veranderen, en dat start een sessie met Ward terwijl
  er alleen iets beter werd. De container zit in de sleutel, omdat een workload meerdere containers kan
  hebben (zoals `csi-cinder-controllerplugin`); het voorbeeld in PKI-1172 liet hem weg.
- **Herstarts: een bekende herstart moet bevestigd worden door de log** (veld `log` in de
  referentie, verplicht). De sleutel zegt alleen welke reden en exitcode Kubernetes noteerde; een echte
  crash met exitcode 1 zou anders stil als leader election doorgaan, want onder het maximum kijkt
  niemand. De check haalt de `--previous`-logs zelf op, zonder model, meteen bij de run die de herstart
  ziet: na de volgende herstart zijn ze weg. Niet gevonden of niet op te halen is `niet bevestigd`,
  met de tijd in de fingerprint. Een herstart zonder controle (de sleutel kwam later in de referentie)
  telt ook als niet bevestigd.
- **Herstarts: de eerste bekende herstarts pas na het nakijken van de logs** (2026-12-08). Alle acht
  controllers stopten bij hun laatste herstart met `leader election lost` of `failed to renew lease`;
  ook `psmdb-operator`, die met 51 herstarts afweek, maar die telt sinds september 2025, de rest pas
  sinds hun pod in 2026 opnieuw gemaakt is. Voorlopig allemaal max 1 per 7 dagen.
- **Herstarts: `psmdb-operator`, `elastic-operator` en `csi-snapshotter` niet meer bekend**
  (2026-12-21). De eerste twee draaien sinds PKI-1175 zonder leader election, dus een verloren lease
  verklaart een herstart niet meer. `csi-snapshotter` bestaat niet meer (PKI-1176). De andere vijf
  blijven bekend: hun leases duren nu 60 seconden, maar bij een langere hapering stoppen ze nog steeds.
- **Herstarts: alles `warn`, geen `alarm`.** Elke bevinding levert al een sessie en een mail op;
  `alarm` zou alleen het dashboard kleuren, en voor een herstart is er geen drempel die dat
  rechtvaardigt zoals bij schijf of PVC.
- **Herstarts: een geschiedenis naast de status** (`~/.ward/status/herstarts-geschiedenis.json`,
  `GESCHIEDENIS` in de module). De check moet weten wat hij vorige keer zag (tellers) en welke
  herstarts er waren (maximum per periode, 24 uur tot herstel, golven). De runner schrijft hem na elke
  geslaagde check, ook als Ward daarna mislukt: de bevinding blijft dan in de geschiedenis, en de oude
  status laat de volgende run hem opnieuw zien. Zonder bruikbare uitvoer blijft de geschiedenis zoals
  hij was en beoordeelt de check die opnieuw, zodat een onbereikbare server-node geen vals herstel
  geeft. Een onleesbare geschiedenis is een fout, geen eerste run.
- **Herstarts: een verloren reden telt, nooit stil.** Herstart een container vaker dan de laatste
  beëindiging laat zien, dan zijn de eerdere herstarts `reden verloren` (sleutel met `?`), elk een
  melding.
- **Herstarts: workload uit de eigenaar** (`ownerReferences` met `controller`): ReplicaSet zonder
  `pod-template-hash` (de Deployment), StatefulSet, DaemonSet, Job zonder de geplande minuut (de
  CronJob). Wat daar niet in past, is `niet toe te schrijven`, met de podnaam in de sleutel.
- **Herstarts: een golf is minstens drie workloads, met telkens hooguit vijf minuten ertussen** (in
  de referentie). Op 2026-12-01 stopten vijf controllers binnen vier seconden; drie houdt een losse
  crash van twee samenhangende workloads erbuiten. Gemeten vanaf de vorige herstart, niet vanaf de
  eerste: de node-herstart van 2026-05-15 duurde zes minuten (13:24 tot 13:30) en viel bij de eerste
  inventaris in twee golven uiteen.
- **Herstarts: een init-container zonder laatste beëindiging telt met zijn huidige** (`state.terminated`,
  met `startedAt`). Na een herstart van de pod draait hij opnieuw, zonder `lastState`; anders gold hij
  als `reden verloren` zonder tijd, buiten de golf, met een eigen melding per init-container. De herstarts in een golf tellen niet mee voor het maximum van een
  bekende herstart, anders meldt dezelfde hapering twee keer. Een `OOMKilled` meldt wel, want die
  komt niet door een hapering.
- **Herstarts: interval `12h` op het dashboard,** zoals bij Loes: elk uur, maar de laptop slaapt 's nachts.
- **Certificaten: Ward in plaats van een blackbox exporter** (PKI-1156). Er is geen Prometheus of
  Alertmanager in de clusters en geen kanaal om vanuit daar te melden; een blackbox exporter zou die
  hele stack vragen. Ward komt al over SSH op de server-nodes, en heeft referentie, bevindingen, mail
  en dashboard.
- **Certificaten: het geserveerde certificaat, niet de `Certificate` of het secret** (PKI-1156). Bij
  PKI-1153 bleef de `Certificate` `Ready` en was het secret vernieuwd, terwijl KurrentDB nog het oude
  certificaat serveerde. Alleen wat de pod serveert zegt of clients kunnen verbinden.
- **Certificaten: per pod, via de EndpointSlices van de service** (PKI-1156), niet via het ClusterIP. Het
  ClusterIP kiest één pod; met meer pods zou een pod met een oud certificaat soms onzichtbaar blijven.
  Een service zonder pods die klaar zijn is `warn`, nooit stil `ok`. EndpointSlices en niet
  `Endpoints`: dat is deprecated sinds Kubernetes 1.33, en de waarschuwing van kubectl kwam bij de
  eerste dry-run als pod `v1` in de uitvoer. stderr komt nu alleen mee als kubectl faalt, en een regel
  zonder IPv4-adres is een eigen bevinding in plaats van een host om naar te verbinden. Over SSH op de server-node, zoals
  `pvc` en `herstarts`: geen tunnel, en de server-node bereikt pod-IP's via het podnetwerk.
- **Certificaten: `warn` onder 25 dagen, `alarm` onder 7** (PKI-1156). cert-manager vernieuwt 30
  dagen voor het verlopen; onder 25 dagen is het vernieuwde certificaat dus al vijf dagen niet
  ingelezen, en is er nog ruim drie weken. Een verlopen certificaat is een eigen band (`verlopen`),
  zodat de melding het zegt.
- **Certificaten: endpoints in de referentie, niet afgeleid** (PKI-1156), zoals de hosts en de
  server-nodes. Alleen KurrentDB gebruikt nu de interne issuer. Een endpoint dat niet antwoordt of
  geen pods heeft, geeft `warn` in plaats van dat het stil uit de check valt.
- **Certificaten: geen secrets lezen in `nagaan.py`.** Wat cert-manager in het secret zette, staat al
  in de status van de `Certificate` (`notAfter`); het secret zelf hoeft Ward niet te zien.
- **Publieke certificaten: een eigen check naast `certificaten`** (PKI-1181). De meting is anders (vanaf de
  laptop, per hostnaam), en een fout in de ene houdt de andere niet op.
- **Publieke certificaten: hostnamen in de referentie, vergeleken met de ingresses** (PKI-1181). Alleen
  afleiden uit de ingresses kost minder onderhoud, maar dan valt een verdwenen hostnaam na één melding weg.
  Alleen een lijst mist een nieuwe hostnaam. Nu geeft elk verschil `warn`, zoals bij `hosts`.
- **Publieke certificaten: de issuer per cluster in de referentie** (PKI-1181). Het issue noemde `pk-infra` voor
  alle clusters, maar in shared-hosting heet hij `infra`; met één vaste naam was dat cluster niet bewaakt.
- **Publieke certificaten: meten vanaf de laptop** (PKI-1181), zoals een client. Zo tellen DNS, HAProxy en
  Traefik mee. Nadeel: zonder internet op de laptop is alles `onbereikbaar`.
- **Publieke certificaten: ook keten en hostnaam, met `ssl` van Python** (PKI-1181). De vervaldatum alleen zou
  `TRAEFIK DEFAULT CERT` goedkeuren, want dat is een jaar geldig. Een fout in de controle is `alarm`: clients
  weigeren de verbinding dan nu al.
- **Publieke certificaten: is de ingress weg, dan is dat de enige bevinding** (PKI-1181), als `warn`. Wat er dan
  nog geserveerd wordt, is een gevolg en staat alleen in de details.
- **Publieke certificaten: `nagaan.py laptop publiek` alleen voor hostnamen uit de referentie** (PKI-1181).
  Ward leest uitvoer van hosts en mag niet met een zelfgekozen naam verbinden.
- **Een `alarm` komt van de host, niet van de referentie.** Testen kan daarom alleen met nagemaakte
  uitkomsten (`--uitkomsten`), niet met een aangepaste referentie.

## Alleen melden bij een verandering

- **Vergelijken met de laatste geslaagde run van dezelfde check** in `~/.ward/status/<check>.json`
  (tot PKI-1171 één `status.json` voor alle checks), buiten de vault, zodat er niet elke dag een
  bestand in git wijzigt. Een verandering is een andere uitkomst, of bij `warn`
  of `alarm` een andere reden. Een bekend probleem levert niet elke dag een nieuwe mail op.
- **Bij onbereikbaar telt de foutmelding van ssh niet,** want die verschilt van dag tot dag. Een
  host die er vorige keer niet was, telt als vorige `ok`.
- **Herstel naar `ok` gaat zonder agent:** een korte melding van de runner en een macOS-melding,
  geen mail. Mailen kan alleen via de claude.ai-koppeling, dus via een sessie, en daar is herstel
  de kosten niet waard. Wordt tegelijk een host slechter, dan start Ward en staat het herstel in
  zijn prompt.
- **Bij `schijf` telt alleen de band, niet het percentage** (PKI-1161). Het percentage verandert
  elke dag; zat het in de vergelijking, dan startte een host boven de drempel elke dag een sessie
  met Ward. De details beginnen daarom met de band (`75% of meer: 82% van / gebruikt, ...`), en de
  module heeft een `fingerprint(details)` die alleen de band teruggeeft. De runner gebruikt die bij het
  vergelijken en voor de aandachtspunten op het dashboard (de watcher meldt elk nieuw aandachtspunt,
  dus ook die moeten stabiel zijn). Het percentage staat in de run-notitie en in de prompt van Ward.
  Van `warn` naar `alarm` en terug is wel een verandering.
- **Bij `pvc` telt per node welke PVC in welke band zit** (PKI-1162). Een node kan meerdere
  bevindingen hebben, dus de details beginnen met alle bevindingen zonder percentage (gescheiden
  door `; `), dan ` | ` en de percentages. `fingerprint` geeft het deel voor ` | `.
- **`fingerprint`, niet `kern`** (PKI-1171), voor het deel van een bevinding dat bepaalt of hij
  veranderd is: hetzelfde woord als bij Loes, en duidelijker.
- **Mislukt Ward, dan blijft de oude status staan.** Zo probeert de volgende run het opnieuw, in
  plaats van dat een alarm alleen in een gemiste macOS-melding staat.
- **Een lock per check** (`flock` op `~/.ward/locks/<check>.lock`), zodat twee runs van dezelfde
  check niet overlappen, terwijl verschillende checks wel tegelijk mogen draaien.
- **Om de beurt over SSH** (`flock` op `~/.ward/locks/ssh.lock` in `ssh.op_alle`, PKI-1171). Binnen
  een check gaan alle hosts tegelijk, maar twee checks samen waren te veel verbindingen voor de
  HAProxy-hosts waar de k3s-nodes via `ProxyJump` achter zitten: die weigerden ze of lieten ze in een
  timeout lopen, en dan leken nodes onbereikbaar. Schedules een paar minuten uit elkaar zetten helpt
  niet genoeg: na slaapstand haalt launchd gemiste runs samen in. Vergelijken, de sessie met Ward en
  het dashboard blijven per check los van elkaar.
- **Een onleesbaar statusbestand is een fout,** geen lege status (PKI-1171). Als lege status zou
  elke bekende bevinding opnieuw een sessie en een mail opleveren, zonder dat duidelijk is waarom.
  Alleen een check die nog nooit geslaagd is, heeft geen status.
- **Een fout in een check maakt de run `failed`** (PKI-1171), met de reden op het dashboard. Eerder
  bleef de run dan op `running` staan tot het dashboard zag dat het proces weg was.

## De sessie met Ward

- **Mail via de zakelijke Gmail-koppeling van claude.ai,** niet via `google-prive`, want dit is
  werk. Daarom geen `--strict-mcp-config` (dat zet de claude.ai-koppelingen uit, zie
  [[dependabot-routine-logboek]], stap 6).
- **Rechten:** `--permission-mode dontAsk` met een allowlist, plus een `PreToolUse`-hook die alleen
  `send_message` aan martijn@crimsoncricket.nl doorlaat (ook in cc en bcc), en geen concept of
  reply. Een allowlist bepaalt niet aan wie een tool mailt, en Ward leest uitvoer van hosts.
- **Geen vrije SSH voor Ward.** Een allowlist op `ssh host *` laat elk commando toe. Ward krijgt
  `nagaan.py HOST ONDERWERP`, met een vast read-only commando per onderwerp, alleen voor hosts uit
  `~/.ssh/config`.
- **De runner schrijft de frontmatter van de melding van Ward opnieuw,** met quotes. Ward schrijft
  hem zelf, en één `: ` in een `description` zonder quotes maakt hem ongeldig in Obsidian.
- **De sessie draait in `~/.ward/`, buiten de vault,** zodat de projectinstellingen, hooks en de
  auto-commit van de vault niet meedoen. Ward mag alleen zijn eigen melding schrijven.
- **De runner schrijft de status, niet het model,** en keurt de sessie pas goed als de melding er
  is, een mail gelukt is en Ward `WARD_STATUS: done` meldt.
- **Ward krijgt de veranderingen in de prompt** (`[vorige, nu]` per subject), naast alle subjects
  die niet `ok` zijn, van één check: elke check met een verandering naar slechter heeft een eigen
  sessie. Melding en mail gaan over de verandering.

## Dashboard en geschiedenis

- **Geen eigen dashboard.** Ward sluit aan op de gedeelde statusvorm en het agents-dashboard
  ([[agents-dashboard]], [[agent-runs]]), zonder aanpassingen aan watcher of dashboard.
- **Eén run-notitie per check, bij elke run opnieuw geschreven.** Zo staat de status per check op
  het dashboard, en houdt de watcher per notitie bij wat hij gemeld heeft, waardoor een bekende
  bevinding niet elke dag een nieuwe melding geeft. Tijdens `running` blijven de aandachtspunten
  van de vorige run staan, om dezelfde reden. Sinds PKI-1171 is elke rij ook echt een aparte run.
- **Subjects die niet `ok` zijn, zijn aandachtspunten** en blijven op het dashboard tot het subject weer
  `ok` is of ik de referentie aanpas. `resolved` zetten helpt niet: de volgende run schrijft de
  notitie opnieuw.
- **`failed` alleen voor de checks waarvoor Ward nodig was.** De melding komt van de watcher, niet
  van de runner, zodat er niet twee komen.
- **Een verouderde run valt op via `interval`, per check** (het blok `Stil` op het dashboard), zoals
  bij Fien: `[hosts 2d, cpu 2d, schijf 2d, pvc 2d]`. Een check met een ander schedule krijgt een
  eigen duur.
- **De run-notities staan niet in git:** ze wijzigen elke dag, en de geschiedenis staat elders.
- **De geschiedenis staat in `meldingen/`, niet in `inbox/`.** Een melding per bevinding of herstel
  is geschiedenis, en die vervuilt de inbox.
- **Alles van Ward in één map** (`gebieden/werk/pompkracht/bewaking/ward-bewaking/`): documentatie, beslissingen,
  logboek, meldingen en run-notities, zoals bij [[release-candidates-staging]]. De agentnotitie
  [[ward]] staat in `gebieden/agents/`, omdat de watcher de agents daar vindt.
- **`resolved` blijft staan tot er een nieuw aandachtspunt is** (15-12-2026). De runner schrijft de
  run-notitie bij elke run opnieuw, dus zonder dit kwam een afgehandelde herstart elk uur terug op het
  dashboard. Vergeleken wordt de tekst van het aandachtspunt (subject, uitkomst, fingerprint): een
  nieuwe herstart of een andere band is nieuw. Een hersteld punt dat terugkomt, is ook nieuw.
