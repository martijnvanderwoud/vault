---
description: "Ward 2026-12-16 - warn, storing rond k3s-0 in pompkracht-prd van 06:02 tot 07:02, met herstarts van onder meer rostering-api en notifications; oorzaak: storing op het OpenStack-platform van TransIP, afgehandeld"
tags:
  - "ward"
---
# Ward 2026-12-16: storing rond k3s-0 in pompkracht-prd

**Afgehandeld (2026-12-16):** de oorzaak was een storing op het OpenStack-platform van TransIP, volgens
Martijn en bevestigd in de kernellogs. Op 17 van de 20 hosts, in alle drie de clusters, meldde de kernel
tussen 06:05 en 07:00 taken die vaststonden (`blocked for more than ... seconds`). Op `k3s-0` ging het om
het journal van de schijf (`jbd2/sda1`), en kwam er van 06:02 tot 06:25 en van 06:37 tot 07:00 geen
logregel bij. Er zijn geen I/O-fouten gelogd, alle schijven zijn schrijfbaar en geen host is herstart. Om
11:57 waren er geen nieuwe herstarts. De punten van 15 december in dezelfde run waren al verklaard (PKI-1160
en PKI-1176). Dat de check tussen 07:00 en 10:00 niets meldde, klopt: na 15 december 16:44 was de
eerstvolgende run die van 10:03.

Verbeterpunten: dat `rostering-api` niet vanzelf stopt, is RPAAS-560 (onder RPAAS-559). `notifications`
blijft zoals het is: hij herstelt vanzelf zodra IAM er weer is (besluit van Martijn).

## Bevinding

Tussen ongeveer 06:02 en 07:02 was er een storing in `pompkracht-prd`. De API-server op `k3s-0` was
vanaf 06:02 slecht of niet bereikbaar, en `k3s-0` werd pas om 07:00:23 blijvend `Ready`. De nieuwe herstarts
horen daar vrijwel zeker allemaal bij. Sinds 07:02:04 is er geen container meer herstart en alle nodes zijn `Ready`.

De oorzaak van de storing zelf is niet gevonden. Gisteren om 15:38 was er ook een golf, met
dezelfde soort herstarts. Dit is dus de tweede storing in 15 uur.

## Nagegaan

Check opnieuw gedraaid (10:04): zelfde uitkomst, 12 `warn`, 0 nieuwe herstarts sinds 10:03.

**Verloop**

| Tijd | Wat |
| --- | --- |
| 06:02:47 - 06:02:55 | `openstack-cloud-controller-manager` en `csi-attacher` kunnen hun lease niet verlengen (timeout op `10.43.0.1:443`) en stoppen |
| 06:04:21 | Traefik op `k3s-2` verliest de verbinding met de API-server |
| 06:07:00 | Strimzi-operator stopt: `Stopped being a leader => exiting` |
| 06:25 | metrics-server krijgt van geen enkele kubelet op tijd antwoord; mongod (`mongo-notifications-p`) en Traefik op `k3s-2` sluiten netjes af |
| 06:25 - 06:36 | `k3s-3`, `-4`, `-5` en `-6` weer `Ready` rond 06:25, `k3s-7` om 06:35:38, `k3s-2` om 06:36:32 |
| 06:30:31 | `csi-resizer` stopt: `failed to renew lease` |
| 07:00:23 | `k3s-0` weer `Ready` |
| 07:00:57 - 07:01:30 | KurrentDB en Kafka starten als nieuwe pods op `k3s-0`, `web-app-iam` op `k3s-7` |
| 07:02:03 - 07:02:04 | `rostering-api` en `notifications` starten voor het laatst |

**Per herstart**

- `rostering-api` (Error/137): geen `OOMKilled`. Kafka was weg (`ECONNREFUSED 10.43.183.18:9092`). De app
  begon om 07:01:33 met afsluiten en meldde `Shutdown complete`, maar het proces bleef Kafka proberen en
  stopte pas om 07:02:03. Dat is precies 30 seconden later, dus waarschijnlijk een SIGKILL na de
  grace period. In de log staat ook `Replies consumer has timed out. This API instance should be killed`.
- `notifications` (Error/143): een SIGTERM na 69 seconden. De app wachtte op IAM (`OIDC discovery failed,
  retrying in 5s`), dat zelf pas om 07:01:12 startte. Waarschijnlijk greep de liveness probe in (30 s
  wachten, daarna 5 keer 10 s); de events om dat te bevestigen zijn weg.
- `golf` van 06:25: hoort bij de storing, zie het verloop.
- `reden verloren` (`psmdb-operator`, `redis` van FeatBit, `csi-provisioner`, `csi-resizer`, `rostering-api`,
  `notifications`): de tijd 10:03 is het moment waarop de runner ze zag, niet de herstart. De containers
  draaien sinds 06:25:25 (`psmdb-operator`), 06:26:15 (`csi-provisioner`), 06:26:22 (`redis`),
  06:36:52 (`csi-resizer`) en 07:02 (de andere twee). Van `psmdb-operator`, `redis` en
  `csi-provisioner` zijn de vorige logs niet meer op te halen. Dat ze bij de storing horen, leid ik af uit de tijd.

**Pods die verplaatst of opnieuw aangemaakt zijn**

Deze ziet de check niet, want een nieuwe pod heeft 0 herstarts. Op `k3s-0` zijn rond 07:01 opnieuw
aangemaakt: `kafka-dual-role-0`, `kurrentdb-notifications-0`, `mongodb-iam-0`, `mysql-iam-0`,
`mongo-insights-psmdb-rs0-0` en `pk-infra-nfs-server-provisioner-0`. `web-app-iam` is rond 06:48 opnieuw
aangemaakt en startte om 07:01:12. IAM en Kafka waren dus een tijd weg; vanaf wanneer precies weet ik niet.
Kafka, KurrentDB en `web-app-iam` zijn nu `Ready`. Van de andere pods heb ik de status niet nagekeken.

**Nodes**

- `k3s-0`, `k3s-2` en `k3s-7` zijn niet herstart (uptime 214 dagen).
- `k3s-0` nu: load 1,87 op 4 cores, schijf 45%, geen geheugen- of schijfdruk. Dit zegt niets over de
  toestand om 06:00.
- Op `k3s-0` draaien naast de API-server ook Kafka, KurrentDB en drie databases. Hapert die node, dan raakt
  dat alles tegelijk. Of die belasting ook de oorzaak is, weet ik niet.

**Late melding**

De check hoort elk uur te draaien, maar de herstarts van 06:02 tot 07:02 kwamen pas in de run van 10:03 als
nieuw naar voren. Waarschijnlijk is er tussendoor geen run geslaagd; dat kon ik niet nakijken.

## Volgende stap

1. Zoek vandaag de oorzaak op `k3s-0`. De logs van k3s en de kernel mag ik niet lezen:
   - `journalctl -u k3s --since "2026-12-16 05:55" --until "2026-12-16 07:05"`
   - `journalctl -k --since "2026-12-16 05:55" --until "2026-12-16 07:05"`
   - hetzelfde voor gisteren, 15:30 tot 15:45

   Let op trage datastore-queries, I/O-wachttijd, geheugentekort en een herstart van k3s. Kijk ook of
   TransIP in die periodes een storing of onderhoud had.
2. Controleer of inloggen via IAM, `notifications` en `rostering-api` goed werken, en of
   `mongodb-iam-0`, `mysql-iam-0` en `mongo-insights-psmdb-rs0-0` `Ready` zijn.
3. Zet `rostering-api` Error/137 en `notifications` Error/143 niet als bekende herstart in de referentie: ze
   volgen uit deze storing. Twee verbeterpunten: `rostering-api` stopt niet vanzelf na `Shutdown complete`, en
   `notifications` overleeft het niet als IAM bij het starten ontbreekt.
4. Kijk waarom de check tussen 07:00 en 10:00 niets meldde.
5. Komt de storing terug, overweeg dan Kafka, KurrentDB en de databases van `k3s-0` af te halen.
