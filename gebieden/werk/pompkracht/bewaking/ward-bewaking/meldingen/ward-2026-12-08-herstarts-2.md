---
description: "Ward 2026-12-08 - warn, TEST: OOMKilled mongodb-iam en niet bevestigde herstart psmdb-operator, op het cluster niet terug te vinden"
tags:
  - "ward"
---
# Ward 2026-12-08: TEST - herstarts mongodb-iam en psmdb-operator niet terug te vinden

Dit is een test met nagemaakte uitkomsten van de runner (run 2026-12-08T12:20:04+01:00).

## Bevinding

De check `herstarts` meldde twee nieuwe warns (vorige run: ok):

- `prd-1/mongodb-iam/mongodb/OOMKilled/137`: OOMKilled 2026-12-08 11:51, 1 keer in 24 uur, geheugenlimiet 1Gi, pod mongodb-iam-0.
- `percona/psmdb-operator/psmdb-operator/Error/1`: niet bevestigd, laatste 2026-12-08 11:42. Het patroon `leader ?election lost|failed to renew lease` stond niet in de logs; laatste regel volgens de runner: `panic: runtime error: invalid memory address or nil pointer dereference`.

Op het echte cluster is van geen van beide iets te zien: er waren vandaag geen herstarts van deze containers.

## Nagegaan

- `ward_runner.py --dry-run --alleen herstarts` (12:20:09): `ok pompkracht-prd: 97 pods, 150 containers, 0 nieuwe herstarts`, veranderd: niets.
- `nagaan.py pompkracht-prd-k3s-0 herstarts`: psmdb-operator-7f6fcdc78b-bw6lj heeft 51 herstarts, de laatste 7d6h geleden. mongodb-iam-0 heeft 3 herstarts, de laatste 206 dagen geleden.
- psmdb-operator (`pod` en `vorige`, node k3s-6):
  - Laatste beëindiging: Reason Error, exit 1, beëindigd op 2026-12-01 06:19:21. Geen herstart op 2026-12-08 11:42. Limiet 170Mi, geen events.
  - De logs van de vorige instantie eindigen met precies de bekende reden, niet met een panic:
    - `leaderelection.go:472] Failed to update lock: Put "https://10.43.0.1:443/.../leases/08db0feb.percona.com?timeout=5s": context deadline exceeded`
    - `failed to renew lease percona/08db0feb.percona.com: context deadline exceeded`
    - `ERROR setup problem running manager {"error": "leader election lost"}`
  - Het patroon uit de referentie past dus wel op de echte herstart. De panic uit de testdata komt niet in de logs voor.
- mongodb-iam-0 (`pod` en `vorige`, node k3s-0):
  - Laatste beëindiging: Reason Error, exit 143 (SIGTERM), van 2026-05-15 13:24:44. Er is geen OOMKilled met exit 137. Limiet en request zijn 1Gi, met `--wiredTigerCacheSizeGB=0.25`. Geen events.
  - De logs van de vorige instantie eindigen met een gewone shutdown: `EXTRA-INIT: Terminating entrypoint`, `Received signal 15 (Terminated)`, `Stepping down the ReplicationCoordinator for shutdown`. Dat past bij een geplande herstart in mei, niet bij een OOM.
  - Groei of piek van het geheugen is niet te beoordelen, want er is geen OOM.
- `nodes`: alle 8 nodes (k3s-0, k3s-2 t/m k3s-8) zijn Ready. Er zijn geen aanwijzingen voor een probleem met een node.

## Volgende stap

- Geen ingreep nodig op het cluster: de echte toestand spreekt beide bevindingen tegen. Dat werd verwacht bij nagemaakte uitkomsten.
- Als dit een echte melding was geweest:
  - Bij de OOMKilled van mongodb-iam: met `pod` en de metrics nagaan of het geheugen geleidelijk groeide of plots piekte, en dan de limiet van 1Gi verhogen of het lek zoeken.
  - Bij een panic in psmdb-operator: dat is een andere oorzaak dan leader election, dus een bug in de operator (1.20.1). Kijk dan of er een nieuwere versie is. Pas het patroon in `data/ward/baseline.json` daarvoor niet aan.
- Los van de test: psmdb-operator staat op 51 herstarts. De laatste kwam door een API-server-timeout bij het verlengen van de lease (2026-12-01 06:19). Als dit vaker gebeurt, kijk dan naar de API-server op k3s-0 rond die tijden.
