---
description: "Ward 2026-12-21 - warn, API-server van pompkracht-prd reageerde tussen 07:50 en 08:21 elke 5 minuten te traag, controllers met leader election herstartten"
tags:
  - "ward"
---
# Ward 2026-12-21: haperende API-server in pompkracht-prd, golf van herstarts

## Bevinding

Twee nieuwe `warn`-bevindingen van `herstarts`, vrijwel zeker met dezelfde oorzaak:

- `golf`: 5 herstarts in 4 workloads om 08:05 (`elastic-operator`, `csi-attacher`, `csi-provisioner`, `openstack-cloud-controller-manager`, `psmdb-operator`).
- `cert-manager/trust-manager`, `reden verloren`: twee herstarts, waarvan Kubernetes alleen de laatste bewaart.

De API-server (`10.43.0.1:443`) antwoordde tussen 07:50 en 08:21 ongeveer elke 5 minuten niet binnen 5 seconden. Controllers die daardoor hun lease niet op tijd konden vernieuwen, stopten zichzelf. Alles draait weer. Ward heeft niet vastgesteld waarom de API-server haperde; zie [Oorzaak](#oorzaak-achteraf-toegevoegd).

## Nagegaan

- **Check opnieuw gedraaid (11:32)**: dezelfde twee bevindingen, 0 nieuwe herstarts sinds 11:31.
- **Logs van de vorige instanties**: alle vijf containers van de golf verloren tussen 08:05:39 en 08:05:41 hun lease. Bij vier staat de time-out naar de API-server in de log; bij `elastic-operator` is in de opgehaalde regels alleen `leader election lost` te zien.
- **`elastic-operator`**: `Completed/0` is dus geen gewone afsluiting, maar dezelfde oorzaak.
- **`trust-manager`** (pod `trust-manager-787df958c6-g4cpk`, node k3s-7):
  - De laatste herstart was om 08:21, niet om 11:31. De 11:31 in de details is vermoedelijk het moment waarop de runner het zag.
  - Reden om 08:21:20: `Failed to renew lease ... context deadline exceeded`, daarna `error: leader election lost` (exitcode 1).
  - De instantie daarvoor stopte vlak voor 08:05:56, dus tegelijk met de golf. De log daarvan is weg; dezelfde oorzaak is aannemelijk, niet bewezen.
  - Teller staat op 13 in 261 dagen. De laatste beëindiging was geen `OOMKilled`.
- **Regelmaat**: time-outs naar de API-server rond 07:50:07, 07:55:16, 08:00:25, 08:05:35, 08:10:48, 08:15:56 en 08:21:03 tot 08:21:20 (uit de logs van `openstack-cloud-controller-manager`, `psmdb-operator` en `trust-manager`). Dat is steeds ruim 5 minuten uit elkaar. Of het na 08:21 doorging, is niet gezien: de logs van de huidige instanties kan Ward niet opvragen.
- **Nodes**: alle 8 `Ready`. k3s-0 en k3s-7 zijn in detail bekeken: geen geheugen-, schijf- of PID-druk, en geen statuswissel vandaag.
- **Server-node k3s-0**: niet herstart (219 dagen up), load 1,2 op 4 cores, `/` op 46%. Dat is de stand van 11:32, niet die van 08:05.
- **Events**: niets over de golf; de enige warning gaat over een image pull secret (`registry-pullsecret-sonatype`) bij `axon-server-insights-event-store-0` en staat hier los van.

## Oorzaak (achteraf toegevoegd)

Nagegaan door Claude Code op 2026-12-21, na de melding. De oorzaak lag bij Claude Code zelf, niet bij het platform; zie [PKI-1175](https://crimsoncricket.myjetbrains.com/youtrack/issue/PKI-1175#focus=Comments-120-914.0-0).

- **Oorzaak**: tijdens het onderzoek voor PKI-1175 bleef vanaf 07:44 een `journalctl` van Claude Code draaien op k3s-0, nadat de SSH-opdracht was afgebroken. De rootschijf was daardoor ongeveer 80% bezet.
- **Gevolg**: de compaction van de k3s-datastore (elke 5 minuten, normaal 1,5 tot 2,5 seconden) duurde vanaf 07:50 7 tot 12,6 seconden. De API-server reageerde dan te traag, en om 08:05 verloren de controllers hun lease.
- **Herstel**: het proces is rond 08:19 gestopt. De inhaalslag om 08:21 duurde 35 seconden, waardoor `trust-manager` nog een keer herstartte. Om 08:26 waren er nog timeouts.
- **Daarna**: vanaf 08:31 tot de controle rond 11:35 geen `Handler timeout` meer en geen nieuwe herstarts. De compactions duurden hooguit 2,3 seconden, behalve die van 11:32 (4,7 seconden, oorzaak niet vastgesteld).

Stap 1 en 3 hieronder zijn hiermee beantwoord. Stap 2 en een vraag aan TransIP zijn voor dit incident niet nodig.

## Volgende stap

Geen spoed: er zijn geen nieuwe herstarts sinds 08:21. Wel uitzoeken, want bij een langere hapering herstarten deze controllers opnieuw.

1. Kijk op `pompkracht-prd-k3s-0` in de log van k3s tussen 07:45 en 08:25, bijvoorbeeld met `journalctl -u k3s --since "2026-12-21 07:45" --until "2026-12-21 08:25"`. Let op trage queries naar de datastore (`Slow SQL`) en op `compact`. Het ritme van 5 minuten kan passen bij een periodieke taak zoals compaction van de datastore; dat is een vermoeden.
2. Vergelijk dat met de grafieken van k3s-0 in dezelfde periode: disk-latency, iowait en CPU steal. Is de schijf traag zonder eigen belasting, dan is het een vraag voor TransIP.
3. Kijk of de time-outs na 08:21 doorgaan in de huidige log van `openstack-cloud-controller-manager` (zoek op `Failed to update lease`).
4. De referentie hoeft hiervoor niet aangepast te worden. Beide bevindingen verdwijnen vanzelf na 24 uur zonder nieuwe herstart.
