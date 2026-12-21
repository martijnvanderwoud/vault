---
description: Logboek van het opzetten van Ward, de dagelijkse bewaking van de hosts van Pompkracht en shared hosting, stap voor stap
tags: [pompkracht, ward, monitoring]
cssclasses: [wide-page]
---

# Ward: logboek

Hoe [[ward-bewaking]] stap voor stap tot stand kwam, op 2026-11-18. De beslissingen die eruit
volgden, staan in [[ward-bewaking-beslissingen]].

## Aanleiding

Op 17-11 bleek bij Java4Shell (CVE-2026-114938, PKI-1132) dat we niet kwetsbaar zijn: alle 20 hosts
hebben een virtuele `Intel Xeon Processor (Cascadelake)` zonder `avx512vbmi`. Het besluit om de
upgrade van het base image mee te laten gaan met de volgende reguliere staging-ronde, hangt daaraan.
Verandert TransIP het CPU-model, dan moet ik dat meteen weten. Daarvoor kwam Ward, met het plan
vastgelegd op 18-11 en YouTrack-issue PKI-1133 (subtaak van PKI-1132). Het plan had zes stappen, elk
in een eigen sessie.

## Stap 1: SSH onder launchd

Doel: een proces dat door launchd is gestart, komt op alle 20 hosts zonder te vragen, ook na een
herstart.

- In een Claude-sessie in auto mode blokkeert de classifier SSH naar de hosts ("Unauthorized
  Access"). De test draaide ik dus zelf. Voor Ward zelf telt dat niet: die draait met
  `--permission-mode dontAsk` en een allowlist, niet in auto mode.
- In een interactieve shell wijst `SSH_AUTH_SOCK` naar de socket van launchd
  (`/var/run/com.apple.launchd.*/Listeners`). Debbie liep eerder vast omdat die variabele ontbrak.
- `UseKeychain yes` en `AddKeysToAgent yes` onder `Host *` onderaan `~/.ssh/config`, buiten de
  blokken van `infra/Justfile`. Vorige versie: `~/.ssh/config.before-ward`.
- Een test-LaunchAgent in `~/Library/Application Support/ward-ssh-test/` logde naar
  `~/Library/Logs/ward-ssh-test.log`: `SSH_AUTH_SOCK`, `ssh-add -l` en per host `OK` of `FAIL`.
- De eerste run (15:38) bevestigde dat launchd `SSH_AUTH_SOCK` meegeeft, maar alle 20 hosts
  weigerden `~/.ssh/id_rsa` (`Permission denied (publickey)`). De config noemde geen
  `IdentityFile`; de clustersleutels zaten op 17-11 vermoedelijk met de hand in de agent. Nu staat
  er per cluster een `IdentityFile` (`Host pompkracht-prd-*` naar `~/.ssh/pompkracht-prd`,
  enzovoort). Vorige versie: `~/.ssh/config.before-ward-identity`.
- Na `ssh-add --apple-use-keychain` van de drie clustersleutels (in een gewone Terminal: `!` in
  Claude Code kan geen passphrase ontvangen) haalde de test om 15:40 alle 20 hosts, ook die achter
  `ProxyJump`.
- Na een herstart (15:47) was de agent leeg (`The agent has no identities`, nieuwe socket), en toch
  haalde de test alle 20 hosts: de sleutels kwamen uit de keychain. De runner hoeft dus
  `SSH_AUTH_SOCK` niet zelf te zetten en geen sleutels te laden. Test-agent en testscript zijn
  opgeruimd.

## Stap 2: runner en CPU-check

Doel: `scripts/ward/ward_runner.py` draait de checks en geeft per check en host een uitkomst, nog
zonder agent en zonder schedule.

- `ward_runner.py` met `ssh.py` (hostlijst en parallelle SSH met `BatchMode=yes` en een korte
  timeout) en `checks/cpu.py`. De referentie in `data/ward/baseline.json` met de 20 hosts. Het
  vergelijken van de hostlijst werd de check `hosts` in de runner. Exitcode 0/1/2 voor
  `ok`/`warn`/`alarm`.
- Getest met nagemaakte SSH-uitvoer: `ok`, ander model, onbereikbaar, nieuwe en ontbrekende host,
  `avx512vbmi`, en `avx512_vbmi2` zonder `avx512vbmi` blijft `ok`.
- Mijn echte run met `--dry-run` gaf 20 keer `ok` voor `hosts` en `cpu`, alle hosts Cascadelake.
  De `warn` met een aangepaste referentie is alleen getest met nagemaakte uitvoer.
- Gevonden: een echte `alarm` komt niet uit een aangepaste referentie. Zet je `avx512vbmi: true`,
  dan geeft elke host `warn` (verwacht aanwezig, is afwezig). Ward moest daarom testen met
  nagemaakte uitkomsten van de runner.

## Stap 3: Ward headless

Doel: de runner start bij een `warn` of `alarm` een sessie met Ward, die de bevinding nagaat, een
notitie schrijft en mij mailt.

- `claude -p` in `~/.ward/` (buiten de vault), naar de opzet van Debbie: `--settings` met de
  allowlist, `claudeMdExcludes` en de hook, `--setting-sources project,local`,
  `--permission-mode dontAsk`, `--session-id`, `-n ward-<datum>`, `stdin` op `/dev/null`. De
  prompt in `scripts/ward/headless/prompt.md`, de allowlist in `scripts/ward/headless/settings.json`.
  `Edit` alleen op het pad van de notitie van die run. Model `claude-opus-5-5` (`--model`).
- De notitie kwam toen in `inbox/` (`--add-dir ~/vault/inbox`). In de opruimronde verhuisde dat
  naar `meldingen/`, zie onder.
- De runner keurt de sessie goed bij exitcode 0, geen fout, een bestaande notitie, een gelukte
  `send_message` en `WARD_STATUS: done`. Anders volgde een macOS-melding (`Ward-run mislukt`).
- Geen vrije SSH: `nagaan.py HOST ONDERWERP` met een vast read-only commando per onderwerp (`cpu`,
  `lscpu`, `uname`, `uptime`, `dmi`). Daarnaast mag Ward `ward_runner.py --dry-run` draaien.
- SSH werkt headless: de sessie (`dontAsk`) kwam via `nagaan.py` op de hosts. De runner geeft
  `SSH_AUTH_SOCK` door.
- De claude.ai-koppelingen laden headless, maar staan niet in `mcp_servers` van het init-event (de
  lijst was leeg). Ward laadt `send_message` uitgesteld via `ToolSearch`. Een check op `connected`
  werkt dus niet; de runner kijkt naar het resultaat van `send_message`.
- De hook (`mail_hook.py`, `PreToolUse` op `mcp__claude_ai_Gmail__.*`) laat alleen `send_message`
  door met mij in `to`, `cc` en `bcc`, en weigert een `draftId`, een reply en onleesbare invoer.
  Getest in een echte sessie: een mail aan `ward-hooktest@example.com` (met mij in cc) werd
  geweigerd.
- `--uitkomsten PAD` voor nagemaakte uitkomsten; Ward hoort dan dat het een test is, en `TEST` komt
  in het onderwerp. De testrun met een nagemaakte `alarm` (prd-k3s-4) en `warn` (dev-k3s-2) kostte
  $0,22 in 7 beurten. Ward ging het na op de echte hosts, zag geen `avx512vbmi`, schreef een notitie
  en mailde "Ward TEST: CPU-alarm niet bevestigd".

## Stap 4: schedule met launchd en status vastleggen

Doel: Ward draait elke dag om 9:00 en meldt alleen een verandering.

- De runner vergelijkt met `~/.ward/status.json` (`laatste_run` en de uitkomsten per check en host).
  Een verandering is een andere uitkomst, of bij `warn` of `alarm` een andere reden, zonder de
  foutmelding van ssh.
- Herstel naar `ok` zonder agent: een korte notitie en een macOS-melding, geen mail.
- Ward krijgt de veranderingen in de prompt. Mislukt Ward, dan blijft de oude status staan.
- Lock met `flock` op `~/.ward/runner.lock`; een tweede runner stopt met exitcode 0. `--dry-run`
  neemt de lock niet, want Ward draait die zelf binnen de sessie van de runner.
- Tests: met `--uitkomsten` of een andere `--referentie` geldt de status alleen met `--status PAD`.
  Getest met een testscript dat de checks, de sessie en de meldingen vervangt: nieuw alarm, zelfde
  alarm, andere ssh-fout, andere warn-reden, herstel, mislukte sessie, dry-run en een bezette lock.
- LaunchAgent `nl.crimsoncricket.ward` (`scripts/ward/nl.crimsoncricket.ward.plist`), gekopieerd
  naar `~/Library/LaunchAgents/` en geladen met `launchctl bootstrap`. Log in
  `~/.ward/logs/runner.log`.
- Echte run onder launchd (`launchctl kickstart`, 16:05): 20 keer `ok` voor `hosts` en `cpu`,
  `veranderd: niets`, exitcode 0, `status.json` geschreven, geen sessie. De run duurde ruim een
  minuut.

## Stap 5: aansluiten op het agents-dashboard

Doel: Ward staat op het agents-dashboard met zijn laatste run en de status per check, zonder dat
watcher of dashboard voor Ward veranderen.

- Stap 1 van [[agents-dashboard-logboek]] was al klaar. Ward sluit aan met de agentnotitie [[ward]]
  (`runs`, `interval: 2d`, `proces: Python`). Watcher en dashboard zijn niet aangepast.
- Eén run-notitie per check (`ward-hosts.md`, `ward-cpu.md`), bij elke run opnieuw geschreven: bij
  de start `running` met het pid van de runner en `resume` (`launchctl kickstart`), aan het eind
  `done` met de hosts die niet `ok` zijn als `aandacht`. De tekst van een punt gebruikt `kern()`,
  dus een andere ssh-fout is geen nieuw punt.
- Gevonden bij het testen: als de aandachtspunten tijdens `running` leeg zijn, legt de watcher dat
  vast en meldt hij dezelfde punten aan het eind elke dag opnieuw. Daarom blijven ze tijdens
  `running` staan.
- `failed` alleen voor de checks waarvoor Ward nodig was, met `reason`, `step: ward` en `resume`.
  De runner meldt dat niet meer zelf (alleen nog bij een test zonder run-notities). Kosten,
  beurten, model en log staan bij elke check die de sessie nodig had; het is één sessie voor alle
  checks, dus tel ze niet op.
- `/usr/bin/python3` heet in `ps` `.../Python.app/Contents/MacOS/Python`, daarom `proces: Python`.
  Crasht de runner, dan zet de watcher de run na 15 s op `failed`.
- Een verouderde run valt op via `interval: 2d` (blok `Stil`). `Stil` kijkt naar de laatste
  `started`, niet naar de laatste geslaagde run, maar een mislukte run staat al onder `Aandacht
  nodig`.
- De run-notities kwamen in `.gitignore`. Op mijn verzoek gingen de notities van Ward en van herstel
  niet langer naar `inbox/`, want geschiedenis vervuilt de inbox.
- Getest met een testscript in een tijdelijke map, met de echte meldlogica van de watcher en het
  echte dashboard: eerste run, ok, nieuw alarm (één melding), zelfde alarm (geen), mislukte sessie
  (`failed`, één melding), daarna gelukt (geen), andere ssh-fout (geen), herstel (melding van de
  runner), dry-run schrijft niets, `Stil` na twee dagen. Tijdens de test kwam een herstelnotitie in
  de echte `inbox/` terecht; die is weggehaald.
- Echte run (kickstart 16:12): 20 keer `ok` voor beide checks, geen sessie, de run-notities gingen
  in 15 s van `running` naar `done`, op het dashboard ✅, en de watcher meldde niets.

## Stap 6: PKI-1132 en PKI-1133 bijwerken

- In de beschrijving van PKI-1132 is punt 4 van het plan ("to do") doorgestreept en vervangen door
  de werkende check; de hotfix-trigger noemt de mail van Ward.
- Comments in PKI-1132 (wat de check doet, wat er bij een alarm gebeurt) en PKI-1133 (samenvatting
  van de zes stappen, en dat de laptop aan moet staan). PKI-1133 staat sinds 18-11 op Done.

## Opruimen

- Het plan (`ward-plan.md`) is opgesplitst in [[ward-bewaking]] (documentatie),
  [[ward-bewaking-beslissingen]] en dit logboek, zoals bij [[release-candidates-staging]]. Alles
  van Ward staat nu in `gebieden/werk/pompkracht/bewaking/ward-bewaking/`, met `meldingen/` (eerst
  `gebieden/werk/ward-meldingen/`) en `runs/` (eerst `gebieden/werk/ward-runs/`). De beschrijving
  van PKI-1133 is bijgewerkt naar de nieuwe map.
- Een rij per check op het dashboard blijft, ook al lijken de rijen op aparte runs.
- De testmelding van stap 3 is weg. Obsidian gaf er "ongeldige eigenschappen" bij: Ward had de
  `description` zonder quotes geschreven, met `(TEST): ` erin, en de voorbeeldopbouw in de prompt
  had zelf al een `: ` na de uitkomst. Nu vraagt de prompt om quotes (en heeft de opbouw geen `: `
  meer), en schrijft de runner na de sessie de frontmatter opnieuw met `agentruns`, dat altijd
  quotes zet. Getest op een kopie van de testmelding.

## Stap 7: schijfcheck (PKI-1161)

- De schijfruimte werd alleen in de maandelijkse systeemcheck bekeken (`df -h /` op elke host).
  Nu een check `schijf` in `scripts/ward/checks/schijf.py`: één SSH-commando per host (`df -P /`),
  drempels in de referentie (`warn` 75, `alarm` 90). Waarom deze drempels: zie
  [[ward-bewaking-beslissingen]].
- Het percentage verandert elke dag, dus checks kunnen nu een `kern(details)` hebben: wat als
  verandering telt. De runner gebruikt die bij het vergelijken en voor de aandachtspunten; de
  volledige details van de hosts die niet `ok` zijn, staan nu in de tekst van elke run-notitie.
- `nagaan.py` kreeg het onderwerp `schijf`: `df -h /` en `du -xsh` van
  `/var/lib/rancher/k3s/agent/containerd` en `/var/log`, met `sudo -n` als dat zonder wachtwoord
  kan en anders zonder (dat staat dan in de uitvoer). De prompt van Ward zegt wat hij met een
  bevinding van `schijf` doet.
- Getest zonder SSH (geblokkeerd in auto mode): parsing van `df -P` (ok, 75, 89, 90, 100%,
  onbereikbaar, foutmelding, rommel, lege uitvoer), de veranderingen (ok naar `warn` en `warn`
  naar `alarm` wel, 80 naar 83% en 92 naar 95% niet, `alarm` naar ok als herstel) en een dry-run
  met nagemaakte uitkomsten en een tijdelijke status.
- Echte dry-run (11:12, door mij): `schijf` 20 keer `ok`, alle regels van `df` gelezen. Het hoogst
  zitten `pompkracht-prd-k3s-2` (68%) en `pompkracht-dev-k3s-4` (65%).
- Sessie met Ward getest met nagemaakte uitkomsten (`alarm` 92% op `pompkracht-dev-k3s-0`, `warn`
  78% op `pompkracht-dev-k3s-1`): één sessie, $0,27, 7 beurten, niets geweigerd. Ward draaide de
  checks opnieuw en `nagaan.py ... schijf` op beide hosts, schreef de melding en mailde. `sudo -n`
  werkt op de k3s-nodes zonder wachtwoord, dus de `du`-tellingen zijn volledig (containerd 7,6 en
  11 GB, `/var/log` ongeveer 4 GB).

## Stap 8: PVC-check (PKI-1162)

- Het gebruik van de PVC's werd maandelijks met de hand bekeken (`sudo df -h | grep pvc` op de
  nodes). Nu een check `pvc` in `scripts/ward/checks/pvc.py`: per k3s-node `sudo -n df -P -a`,
  alleen de pod-mounts van CSI-volumes, en per cluster `sudo -n k3s kubectl get pv` op de
  server-node voor de namen. Drempels en server-nodes in de referentie (`pvc`). Waarom zo: zie
  [[ward-bewaking-beslissingen]].
- `nagaan.py` kreeg de onderwerpen `pvc` (de gemounte PVC's op een node, `df -h -a`) en `pv`
  (`kubectl get pv,pvc -A -o wide` op een server-node). De prompt van Ward zegt wat hij met een
  bevinding van `pvc` doet.
- Getest zonder SSH (geblokkeerd in auto mode), met nagemaakte uitvoer: dubbel gemounte PV en
  globalmount (één keer geteld), twee PVC's boven de drempels op één node (`alarm`, beide in de
  kern), naam onbekend, `kubectl` faalt (`warn`, namen niet op te halen), node onbereikbaar,
  `sudo` met wachtwoord, onleesbare regel, geen PVC's, k3s-node van een onbekend cluster, HAProxy
  overgeslagen, en `warn` niet onder `alarm` (fout). Veranderingen: 81 naar 86% niet, naar `alarm`
  wel, een tweede PVC in de band wel. Dry-run van de runner met nagemaakte uitkomsten.
- Echte dry-run (11:36, door mij): `pvc` 16 keer `ok`, 1 keer `warn`. `sudo -n df` en
  `sudo -n k3s kubectl` werken op alle nodes, alle PVC's hebben een naam, en `shared-hosting-k3s-0`
  is de server van shared-hosting. `shared-hosting-k3s-2` heeft geen PVC's. De `warn`:
  `prd-1/data-sonatype-nexus3-0` op `pompkracht-prd-k3s-7` zit op 85% (20,7 GB vrij). Verder het
  hoogst: `prd-1/backups-bareos-storage-0` 73%, `staging/testdata-manager` 68%.

## Stap 9: mailhook gedeeld met Loes (PKI-1166)

- `mail_hook.py` kreeg de naam van de agent als argument, zodat Loes ([[loes-logbewaking]])
  dezelfde hook gebruikt, en verhuisde naar `scripts/agent_mail_hook.py`, naast `agentruns.py`.
  Zonder naam weigert de hook elke aanroep. De runner van Ward geeft `Ward` mee; verder is er niets
  veranderd.
- `log_uitlezen` crashte op een event `system/permission_denied`, waarin `message` tekst is in plaats
  van een object. Gevonden bij de test van Loes (zelfde code), in beide runners hersteld (07-12).

## Stap 10: een job per check, subjects die geen host zijn (PKI-1171)

- Voorbereiding op de herstartcheck (PKI-1172, elk uur), onder PKI-1170. Elke check heeft nu een
  eigen launchd-job (`scripts/ward/nl.crimsoncricket.ward-<check>.plist`, `ward_runner.py --alleen
  <check>`), alle vier nog elke dag om 9:00, en een eigen lock (`~/.ward/locks/`), status
  (`~/.ward/status/`), log (`~/.ward/logs/<check>.log`), run-notitie en sessie met Ward. De oude job
  `nl.crimsoncricket.ward` en `~/.ward/status.json` vervallen. Zonder `--alleen` draaien alle checks
  na elkaar, elk apart.
- De check `hosts` verhuisde uit de runner naar `scripts/ward/checks/hosts.py`. Een check geeft nu
  `{subject: (uitkomst, details)}`; bij de bestaande checks is een subject nog steeds een host.
- `kern` heet nu `fingerprint`, in de code en de documentatie (hetzelfde woord als bij Loes).
- Meldingen heten nu `ward-<datum>-<check>.md`: twee checks die tegelijk een melding schrijven,
  kiezen zo nooit hetzelfde pad.
- Een fout in een check maakt de run `failed` (eerder bleef hij op `running`), en een onleesbaar
  statusbestand is een fout in plaats van een lege status.
- `interval` in [[ward]] is per check: `[hosts 2d, cpu 2d, schijf 2d, pvc 2d]`.
- Getest zonder SSH: offline tests in `scripts/ward/test_ward.py` (fingerprints, veranderingen,
  `hosts`, lock en status per check, twee checks naast elkaar, een fout in een check, een mislukte
  sessie, de runner met `--dry-run --uitkomsten`). De veranderingen en aandachtspunten van de oude
  en de nieuwe runner vergeleken op alle combinaties van nagemaakte uitkomsten per check (124
  gevallen): gelijk.
- Overgezet (07-12): `~/.ward/status.json` gesplitst in `~/.ward/status/{hosts,cpu,schijf}.json`
  (`pvc` had nog geen geslaagde run; het oude bestand staat als `status.json.voor-pki-1171`), de oude
  job uit launchd gehaald en de vier nieuwe geladen.
- Echte dry-run per check (17:08, door mij, `--dry-run --alleen <check>`): `hosts`, `cpu` en
  `schijf` 20 keer `ok`, `veranderd: niets` (de opgesplitste status klopt). `pvc` 15 keer `ok` en 2
  keer `warn`: `prd-1/data-sonatype-nexus3-0` op `pompkracht-prd-k3s-7` 85% (bekend), en nieuw
  `prd-1/backups-bareos-storage-0` op `pompkracht-prd-k3s-8` 83% (42,4 GB vrij), om 11:36 nog 73%.
  Omdat `pvc` nog geen status had, zijn beide een verandering; de eerste run van `ward-pvc` start
  daarom een sessie met Ward.
- Eerste runs onder launchd (17:15, `hosts`, `cpu` en `schijf` met `launchctl kickstart`, tegelijk):
  `hosts` goed, maar `cpu` en `schijf` zagen 8 en 9 k3s-nodes als onbereikbaar
  (`Connection to UNKNOWN port 65535 timed out` of `Connection closed by UNKNOWN port 65535`) en
  startten elk een sessie met Ward. Oorzaak: twee checks met elk 20 SSH-verbindingen tegelijk, via
  `ProxyJump` over de HAProxy-hosts; de oude runner deed de checks na elkaar. Beide sessies gestopt
  voordat ze mailden (de runs werden `failed`, de status bleef staan). Daarna gaan de checks om de
  beurt over SSH, met een gedeelde lock in `ssh.op_alle` (test in `test_ward.py`, die zonder de lock
  faalt). Opnieuw tegelijk gestart (17:16): `cpu` en `schijf` 20 keer `ok`, `veranderd: niets`, `done`.

## Stap 11: herstarts van containers op productie, elk uur (PKI-1172)

- Nieuwe check `herstarts` (`scripts/ward/checks/herstarts.py`), onder PKI-1170: elk uur
  `k3s kubectl get pods -A -o json` op `pompkracht-prd-k3s-0`, de toename van `restartCount` sinds de
  vorige run, per sleutel `namespace/workload/container/reden/exitcode`. Bevindingen en fingerprints
  in [[ward-bewaking]], de keuzes in [[ward-bewaking-beslissingen]].
- De runner kent nu checks met een geschiedenis (`GESCHIEDENIS`): hij geeft de geschiedenis van de
  vorige run mee, schrijft de nieuwe na een geslaagde check (niet bij `--dry-run` of een test) en
  schrijft een inventaris van de eerste run in `meldingen/`.
- `nagaan.py` kreeg onderwerpen voor de server-node (`herstarts`, `nodes`, `events`) en met namen
  (`vorige` met de logs van de vorige instantie, zoals Loes ze ophaalt, `pod`, `podevents`, `node`).
  De namen gaan door `veilige_naam` uit `scripts/loes/logs.py`.
- Launchd-job `nl.crimsoncricket.ward-herstarts` (`StartInterval` 3600), interval `herstarts 12h` in
  [[ward]]. In de referentie `herstarts` met cluster, server-node, golf (3 workloads, 5 minuten) en
  een lege lijst `bekend`.
- Getest zonder SSH (`test_ward.py`): workload uit de eigenaar, eerste run met inventaris, onbekend,
  bekend tot en boven het maximum (geen nieuwe mail bij 4 na 3), `OOMKilled` elke keer nieuw, golf als
  één bevinding, herstel na 24 uur, verloren reden, vervangen pod, pod zonder workload, onbereikbaar
  (bevindingen blijven, geschiedenis ongewijzigd), onleesbare uitvoer, gedaalde teller, en via de
  runner: dry-run schrijft niets, geschiedenis ook als Ward mislukt.
- Eerste echte dry-run (08-12, door mij): 96 pods, 149 containers, 52 met herstarts. De golf van
  2026-05-15 (13:24 tot 13:30) viel in twee golven uiteen, omdat de groepering vanaf de eerste herstart
  mat: nu vanaf de vorige. Init-containers kregen `?/None` omdat ze na een herstart van de pod geen
  `lastState` hebben: nu telt hun huidige `state.terminated`.
- Logs van de vorige instantie nagekeken (08-12, `nagaan.py ... vorige`): alle acht controllers
  stopten met `leader election lost` of `failed to renew lease` doordat de API-server niet binnen de
  timeout antwoordde; op 12-01 06:19 en op 11-27 17:40 (alleen `csi-cinder` en `psmdb-operator`, twee
  workloads, geen golf). Daarom moet een bekende herstart nu ook bevestigd worden door een logpatroon
  (`log`), dat de check bij elke nieuwe herstart zelf controleert. De acht staan in `herstarts.bekend`,
  elk max 1 per 7 dagen.
- Wat de logs verder lieten zien, als eigen issues: de API-server die 5 tot 10 seconden niet
  antwoordt (PKI-1175), `csi-snapshotter` zonder de VolumeSnapshot-CRD's (PKI-1176) en de
  `openstack-cloud-controller-manager` die de metadata van instances niet kan lezen (PKI-1177).
- Tweede dry-run (08-12, door mij): de golf van 13:24 tot 13:30 is er één (34 containers in 33
  workloads), de init-containers hebben `Completed/0` met een tijd. Er staat nu een aparte golf om
  13:17 (de init-containers die opnieuw draaiden), meer dan vijf minuten voor de hoofdcontainers
  stopten; zo gelaten.
- Job geladen en met de hand gestart (08-12, 12:19): eerste run `done`, inventaris in
  [[ward-2026-12-08-herstarts]], tellers in `~/.ward/status/herstarts-geschiedenis.json`.
- Sessie met Ward met nagemaakte uitkomsten (08-12, 12:20, `--uitkomsten`: `niet bevestigd` bij
  `psmdb-operator` met een nagemaakte panic, `OOMKilled` bij `mongodb-iam`): $0,54, 12 beurten. Ward
  haalde met `vorige`, `pod` en `nodes` de echte toestand op, zag dat beide bevindingen niet klopten
  (psmdb stopte op 12-01 met `leader election lost`, mongodb-iam in mei met SIGTERM), schreef
  [[ward-2026-12-08-herstarts-2]] en mailde. Twee aanroepen geweigerd: commando's met een
  shellvariabele (`N=...; $N`), daarna deed Ward ze los. De prompt zegt nu dat dat niet kan.

## Stap 12: certificaten die interne endpoints serveren (PKI-1156)

2026-12-14. Aanleiding: PKI-1153, KurrentDB serveerde een verlopen certificaat terwijl de
`Certificate` `Ready` bleef.

- Endpoints uit infra: alleen de chart `kurrentdb` maakt een `Certificate` met de interne issuer
  (`pk-infra-internal`), en er is één instantie per cluster: `kurrentdb-notifications` in `staging`
  (dev) en `prd-1` (prd), poort 2113 (service en pod), één replica. De rest gebruikt `pk-infra` via
  de ingress.
- Check `certificaten` (`scripts/ward/checks/certificaten.py`): per cluster één SSH-verbinding naar de
  server-node, `kubectl get endpointslices` voor de pods, `openssl s_client` naar elk pod-IP. Details en
  fingerprint zoals bij `pvc` (helpers daaruit hergebruikt). Endpoints worden gecontroleerd op
  `namespace/service:poort` voordat ze in het commando komen.
- `nagaan.py`: `certificaten` (de `Certificate`s met `notAfter` en `renewalTime`) en `geserveerd
  NAMESPACE SERVICE POORT` (hetzelfde commando als de check, met subject, issuer, serienummer en
  datums). Een onderwerp dat het certificaat uit het secret leest, liet ik weg: een hook blokkeert het
  uitlezen van secrets, en `notAfter` in de status zegt hetzelfde.
- Referentie `certificaten` (warn 25, alarm 7), plist `nl.crimsoncricket.ward-certificaten` (dagelijks
  9:00), interval `certificaten 2d` in [[ward]], prompt van Ward bijgewerkt.
- Getest zonder SSH (`test_ward.py`, klasse `Certificaten`): banden en verlopen, zelfde band met
  minder dagen is geen verandering, elke pod telt, nooit `ok` zonder datum, kubectl-fout, ontbrekend
  endpoint, onbereikbaar en onbekende server-node, onveilige endpoints en drempels laten de runner
  falen, en het commando met `sh -n`. Het commando ook gedraaid met nagemaakte `sudo`, `openssl` en
  `timeout`.
- Eerste echte dry-run (14-12, door mij): beide endpoints `warn`, `certificaat niet te lezen: v1`.
  `kubectl get endpoints` zette een deprecation-waarschuwing op stderr, en die kwam door `2>&1` als
  pod `v1` in de lijst. Nu EndpointSlices, stderr alleen bij een fout van kubectl, en een regel zonder
  IPv4-adres als bevinding `regel van kubectl niet te lezen`.
- Tweede dry-run (14-12, 18:06, door mij): beide `ok`. Staging serveert een certificaat tot
  2027-03-14 (89 dagen), productie tot 2027-01-30 (46 dagen), het certificaat van de workaround in
  PKI-1153.
- Job `nl.crimsoncricket.ward-certificaten` geladen (14-12, 18:08), eerste geplande run 15-12 om 9:00.
- Job met de hand gestart (14-12, 18:07): exit 0, beide `ok`, status en run-notitie geschreven.

## 2026-12-15: crash bij het starten van Ward, en afhandelen

- `herstarts` mislukte sinds 8-12 bij elke run die Ward wilde starten (`KeyError: 'N'`): in `prompt.md`
  stond `$N` als voorbeeld, en `Template` zag dat als variabele. Nu `$$N`, met een test die de echte
  prompt voor elke check invult. Door de crash is over de onbereikbare server-node op 9-12 en 10-12
  geen mail gestuurd.
- Een run op `resolved` blijft dat zolang er geen nieuw aandachtspunt is (veld `afgehandeld` tijdens
  een run en na een mislukte run). Getest in `test_ward.py`, klasse `PerCheck`.

## 2026-12-15: drempels per PVC (PKI-1173)

- `pvc.per_pvc` in de referentie, met eigen `warn` en `alarm` per `cluster/namespace/naam`. Eerste
  gebruik: de opslag van Bareos in productie, 90% en 95%. Metingen tot nu toe: 73% en 83% op 7-12, daarna
  bij de runs van 9:00 67 tot 71%.
- De sleutel kreeg het cluster erbij: in de log van `pvc` staat `prd-1/backups-bareos-storage-0` ook op
  `shared-hosting-k3s-2`.
- Prompt van Ward: het gebruik van Bareos schommelt, en wat een subject `cluster/namespace/naam` is.
- Getest zonder SSH (`test_ward.py`, klasse `PvcEigenDrempels`): banden, andere PVC's en dezelfde naam in
  een ander cluster houden de standaard, schommelen binnen de band is geen verandering, ongeldige
  overrides zijn een fout, een onbekende PVC en niet op te halen namen zijn `warn`.
- Echte dry-run (13:08, door mij): `pvc` 17 keer `ok`, `veranderd: niets`. De override komt overeen met
  `kubectl get pv`; Bareos in productie zat op 75% (60,2 GB vrij).

## 2026-12-15: de Scratch pool van Bareos (PKI-1182)

- Aanleiding: bij PKI-1173 bleek dat de schijfruimte van Bareos weinig zegt over de vrije volumes. Het
  recipe `bareos::scratch-pool-usage` gaf voor Pompkracht 38,3% (192 van 501).
- Check `bareos` (`scripts/ward/checks/bareos.py`) voor `pompkracht-prd` en `shared-hosting`, met dezelfde
  berekening. Ward voert hiervoor voor het eerst een commando in een pod uit: een vast `list pools`.
- `nagaan.py SERVER pools NAMESPACE`, plist `nl.crimsoncricket.ward-bareos` (dagelijks 9:00), interval
  `bareos 2d` in [[ward]], en de prompt van Ward bijgewerkt.
- In de prompt en documentatie stond dat Ward alleen hosts van Pompkracht bewaakt; `hosts`, `cpu`, `schijf`
  en `pvc` deden shared hosting al mee. Herstarts op shared hosting: SH-11.
- Getest zonder SSH (`test_ward.py`, klasse `Bareos`): banden, schommelen binnen de band, duizendtallen,
  nooit `ok` zonder meting, een fout in het ene cluster raakt het andere niet, ongeldige referentie, en het
  commando door een shell.
- Echte dry-run (13:20, door mij): beide `ok`, Pompkracht 37,9% (190 van 501) en shared hosting 86,8%
  (434 van 500). De drempels blijven 20% en 10%.
- Job `nl.crimsoncricket.ward-bareos` geladen, eerste geplande run 16-12 om 9:00.
- Job met de hand gestart (13:21, door mij): exit 0, beide `ok`, status en run-notitie geschreven.
- Daarna `data/ward/bareos-volumes.csv` erbij: per echte run het aantal volumes per cluster en pool. Offline
  getest (`MetingenInDeRunner`): runs komen onder elkaar, niet bij een dry-run, test of mislukte meting, en
  andere kolommen in het bestand zijn een fout.
- Tweede run met de hand (13:24, door mij): exit 0, eerste metingen in de CSV. De verwachting dat vooral
  `MonthlyPool` zou groeien, klopt niet voor Pompkracht: die heeft 2 volumes, `HourlyPoolShortRetention`
  232. Het totaal was 500, bij de runs van 13:20 en 13:21 nog 501; niet uitgezocht waarom.

## 2026-12-16: publieke certificaten (PKI-1181)

- Hostnamen uit de charts en values van infra en shared-hosting: 14 voor dev, 23 voor prd en 9 voor
  shared-hosting. De issuer heet in shared-hosting `infra`, niet `pk-infra` zoals in het issue stond.
- `argocd.pompkracht.nl` heeft nog DNS en serveert `TRAEFIK DEFAULT CERT`, een jaar geldig. De ingress van ArgoCD
  staat bewust uit, dus die hostnaam hoort niet in de check, maar hij liet zien dat de vervaldatum alleen
  niet genoeg is.
- Check `certificaten-publiek` (`scripts/ward/checks/certificaten_publiek.py`), `nagaan.py` met `ingresses`,
  `acme` en `laptop publiek HOSTNAAM`, plist `nl.crimsoncricket.ward-certificaten-publiek` (dagelijks 9:00),
  interval `certificaten-publiek 2d` in [[ward]], en de prompt van Ward bijgewerkt.
- Getest zonder SSH en netwerk (`test_ward.py`, klasse `CertificatenPubliek`): banden, zelfde band is geen
  verandering, fouten in de controle, tweede poging, hostnaam erbij of weg, andere issuer, ingresses niet te
  lezen, ongeldige referentie, en `nagaan.py` alleen voor hostnamen uit de referentie.
- Meting vanaf de laptop, zonder het deel over SSH: alle 46 hostnamen `ok`, de kortste nog 33 dagen.
- Echte dry-run (15:03, door mij): 49 keer `ok`, `veranderd: niets`. De hostnamen van de ingresses komen in
  alle drie de clusters overeen met de referentie (14, 23 en 9).
- Job `nl.crimsoncricket.ward-certificaten-publiek` geladen, eerste geplande run 17-12 om 9:00.
- Job met de hand gestart (15:04, door mij): exit 0, 49 keer `ok`, status en run-notitie geschreven.

## 2026-12-19: sleutels uit de keychain laden vóór SSH

- Om 9:00 faalden alle checks: op alle 20 hosts `Permission denied (publickey)` op de HA-proxies, en
  daarachter `Connection closed`. De laptop was om 8:09 herstart, ik was om 8:10 ingelogd. De agent
  was leeg (`The agent has no identities`).
- De passphrases stonden wel in de keychain: `ssh-add --apple-load-keychain` laadde alle vier de
  sleutels. Met `security dump-keychain` zie je ze niet (ze staan niet in de login-keychain die
  `security` toont), dus dat zegt niets.
- Na de herstarts van 15 en 17 december ging het wel goed, en `~/.ssh/config` is sinds 18 november
  niet veranderd. Waarom ssh vandaag via `UseKeychain` geen sleutel vond, is niet gevonden. Het
  enige verschil dat opviel: om 8:15 werden de Command Line Tools 27.3 geïnstalleerd.
- Daarom vertrouwt Ward niet meer alleen op `UseKeychain`: `ssh.sleutels_laden()` vergelijkt de
  vingerafdrukken van de `IdentityFile`-sleutels uit `~/.ssh/config` met `ssh-add -l`, en draait
  bij een ontbrekende sleutel `ssh-add --apple-load-keychain`. Ontbreekt er daarna nog een, of is er
  geen agent, dan volgt een `RuntimeError` met de ontbrekende sleutels. De runner crasht dan en de
  watcher meldt `failed`, in plaats van 20 keer `warn` en een sessie met Ward per check.
- Aangeroepen in `op_alle` (binnen de SSH-lock, dus voor alle checks), in `nagaan.py` en in
  `SshBron` van Loes, dat dezelfde SSH-instellingen gebruikt.
- Getest: `test_ward.py` (klasse `SleutelsLaden`: al in de agent, lege agent, niet te laden, geen
  agent) en `test_loes.py` slagen. Daarna echt onder launchd (tijdelijke job, opgeruimd): na
  `ssh-add -D` ging de agent van leeg naar alle vier de sleutels. Een herstart is nog niet getest.

## 2026-12-21: drie bekende herstarts uit de referentie

- PKI-1175 is uitgerold in productie: langere leases (60 seconden) voor de controllers met leader
  election, en geen leader election meer voor `elastic-operator` en `psmdb-operator`. De laatste
  draait nu als `psmdb-operator-single`.
- Uit `herstarts.bekend` in `data/ward/baseline.json` gehaald: `psmdb-operator`, `elastic-operator` en
  `csi-snapshotter` (die sidecar is weg sinds PKI-1176). Er blijven vijf bekende herstarts over.
- De golf van herstarts van die ochtend kwam door een achtergebleven `journalctl` op k3s-0; zie
  [[ward-2026-12-21-herstarts]].
