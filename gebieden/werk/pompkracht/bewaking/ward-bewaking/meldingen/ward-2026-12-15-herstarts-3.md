---
description: "Ward 2026-12-15 - warn, csi-attacher en csi-provisioner herstartten eenmalig bij de start van een nieuwe controllerplugin-pod, geen leader election; oorzaak: uitrol van PKI-1176, afgehandeld"
tags:
  - "ward"
---
# Ward 2026-12-15: CSI-sidecars herstart bij start nieuwe pod

**Afgehandeld (2026-12-15):** de herstarts waren het gevolg van de uitrol van PKI-1176 door Martijn. Er is geen verdere actie nodig.

## Bevinding

In `pompkracht-prd` zijn `csi-attacher` en `csi-provisioner` van `kube-system/csi-cinder-controllerplugin` rond 16:26 elk één keer gestopt met exitcode 1. De runner meldt `niet bevestigd`: de bekende reden (leader election, PKI-1172) staat niet in de logs.

Het is inderdaad een andere oorzaak, en hij is voorbij. De pod was net vervangen, en beide sidecars gaven na 30 seconden op omdat de CSI-driver in dezelfde pod nog niet draaide. Sinds 16:26:57 draait alles.

## Nagegaan

- **Check opnieuw gedraaid (16:44:47):** dezelfde 8 `warn`, geen nieuwe herstarts.
- **Logs van de vorige instanties:** beide containers wachtten vanaf hun start op `/var/lib/csi/sockets/pluginproxy/csi.sock`. Geen van beide logs noemt leader election.
  - `csi-attacher`, 16:26:22: `"Failed to connect to the CSI driver" err="context deadline exceeded"`. Daarvoor steeds `connect: no such file or directory`.
  - `csi-provisioner`, 16:26:29: `context deadline exceeded`, na drie keer `Still connecting`.
- **Volgorde in pod `csi-cinder-controllerplugin-7ddd8b4cd7-dg67k` (node `k3s-7`):**

  | Tijd | Gebeurtenis |
  | --- | --- |
  | 16:25:35 | pod start |
  | 16:25:52 | `csi-attacher` start |
  | 16:25:59 | `csi-provisioner` start |
  | 16:26:22 | `csi-attacher` stopt |
  | 16:26:29 | `csi-provisioner` stopt; `cinder-csi-plugin` (de driver) start |
  | 16:26:51 | `csi-attacher` draait weer |
  | 16:26:57 | `csi-provisioner` draait weer |

- **Nu:** de pod is 5/5 `Ready`; de driver zelf is niet herstart.
- **De pod is vervangen door een gewijzigde Deployment:** de hash ging van `5559b5b55d` naar `7ddd8b4cd7`. De oude pod had een container `csi-snapshotter`, de nieuwe niet. Wie of wat de Deployment wijzigde, is hier niet te zien.
- **Node `k3s-7`:** `Ready`, geen druk op geheugen, schijf of PID's, load rond 1 op 4 cores, 214 dagen up. Waarom het 54 seconden duurde voor de driver startte, heb ik niet kunnen vaststellen.
- **Los van de golf van 15:38:** die trof de oude pod en was al gemeld.

## Volgende stap

1. Ga na of de wijziging van `csi-cinder-controllerplugin` rond 16:25, waarbij `csi-snapshotter` verdween, de bedoeling was. Zo ja, dan is er niets te herstellen.
2. De referentie hoeft niet aangepast voor deze ene keer: de twee meldingen verdwijnen na 24 uur zonder nieuwe herstart, dus rond 16:26 op 16 december.
3. Komt dit bij elke uitrol terug, zet het dan in `data/ward/baseline.json` als tweede bekende reden. Voor `csi-attacher` is `Failed to connect to the CSI driver` een bruikbaar patroon. Voor `csi-provisioner` is er alleen `Still connecting` of het algemene `context deadline exceeded`. Een driver die echt niet start geeft dezelfde regels, dus houd het maximum laag.
