---
description: "Ward 2026-12-15 - warn, golf herstarts in pompkracht-prd om 15:38 doordat de API-server op k3s-0 kort weg was, vrijwel zeker een herstart van k3s; oorzaak: uitrol van PKI-1160, afgehandeld"
tags:
  - "ward"
---
# Ward 2026-12-15: golf herstarts door korte uitval API-server

**Afgehandeld (2026-12-15):** de golf was het gevolg van de uitrol van PKI-1160 door Martijn. Er is geen verdere actie nodig voor de herstarts.

## Bevinding

Om 15:38 was de API-server van `pompkracht-prd` (op `k3s-0`) zo'n 10 tot 20 seconden niet bruikbaar. Daardoor herstartten controllers in zes workloads. Alles draait weer. Vrijwel zeker is het k3s-proces op `k3s-0` herstart; de host zelf niet. Waarom k3s herstartte, kon ik niet nagaan.

Nieuw sinds de vorige run (allemaal `warn`):

- `golf`: 8 herstarts in `trust-manager`, `elastic-operator`, `strimzi-cluster-operator`, `csi-cinder-controllerplugin` (attacher, resizer, snapshotter), `openstack-cloud-controller-manager` en `psmdb-operator`.
- `reden verloren` bij `elastic-operator`, `psmdb-operator` en `csi-provisioner`. Dit hoort bij dezelfde golf. De 15:42 in die meldingen is niet het moment van de herstart: de huidige containers startten tussen 15:38:58 en 15:39:29.

## Nagegaan

**Check opnieuw gedraaid (15:42):** dezelfde zes `warn`, geen nieuwe herstarts. Alle herstarte pods zijn volledig `READY`, alle acht nodes zijn `Ready`.

**API-server weg:**

- `trust-manager` kreeg van 15:38:34 tot 15:38:44 `dial tcp 10.43.0.1:443: connect: connection refused` en stopte met `leader election lost`.
- `csi-attacher` zag hetzelfde, om 15:38:46 gevolgd door `apiserver not ready`, en stopte om 15:38:47 met `Stopped leading`.
- `strimzi-cluster-operator` kreeg om 15:38:52 een 403 op zijn lease en stopte met `Stopped being a leader => exiting`. De 403 past bij een API-server die net opstart en zijn rechten nog niet geladen heeft.

**k3s herstart, niet de host:**

- `k3s-0` is 214 dagen up, met een load van ongeveer 2. Er is geen geheugen-, schijf- of PID-druk en `/` zit op 45%.
- Om ongeveer 15:38:50 staan op `k3s-0` de events `CertificateExpirationOK`, `RegisteredNode` en `NodePasswordValidationComplete`. Die passen bij een k3s-server die opstart.
- Van de pods op `k3s-0` herstartte alleen `openstack-cloud-controller-manager` (`Unknown`, 255). De databases daar, zoals `mysql-iam-0` en `mongodb-iam-0`, liepen door.

**Reden verloren:**

- `elastic-operator` en `psmdb-operator` herstartten twee keer kort na elkaar. Van de tweede keer is de log er nog: `apiserver not ready` en `the server is currently unable to handle the request`. De log van de eerste keer is weg; verlies van de leader election ligt voor de hand.
- Van `csi-provisioner` bewaart Kubernetes geen vorige instantie. Hij startte om 15:39:29, samen met de rest van de pod. Dezelfde oorzaak is aannemelijk, maar niet bewezen.

**Niet bekeken:** de logs van `csi-resizer` en `csi-snapshotter`, en het journal van k3s (daar kan ik niet bij).

**Ook gezien:**

- Dezelfde logs tonen korte haperingen van de API-server op 2, 4, 9 en 10 december, steeds tussen 06:37 en 06:55 (`connection reset by peer`, op 2 december een timeout). `trust-manager`, `csi-attacher` en `openstack-cloud-controller-manager` startten alle drie op 1 december rond 06:19. Dat wijst op een eerdere golf.
- `k3s-2` meldde om ongeveer 15:39 `FreeDiskSpaceFailed`: het image-bestandssysteem zit op 71% en image-GC kon 0 bytes vrijmaken. Dat is nog onder de 75% van de check `schijf`.

## Volgende stap

1. Heb je k3s op `k3s-0` vanmiddag om 15:38 zelf herstart, bijvoorbeeld door een configuratiewijziging of een uitrol? Dan is dit verklaard en hoef je niets te doen. De meldingen verdwijnen na 24 uur zonder nieuwe herstart.
2. Zo niet, zoek dan de oorzaak op `k3s-0`: `sudo journalctl -u k3s --since "2026-12-15 15:30" --until "2026-12-15 15:45"`. Let op een stop door systemd, een panic of fatal, en trage of mislukte schrijfacties naar de datastore.
3. Kijk, zonder haast, wat er op `pompkracht-prd` tussen 06:15 en 07:00 draait (back-ups, automatische updates), vanwege de haperingen in december.
4. Houd de schijf van `k3s-2` in de gaten: image-GC kan daar niets meer opruimen.

De referentie hoeft hiervoor niet aangepast te worden.
