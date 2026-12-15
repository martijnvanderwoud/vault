---
description: "Ward 2026-12-15 - warn, notifications herstartte twee keer rond 08:21 doordat KurrentDB net vervangen werd; draait weer"
tags:
  - "ward"
---
# Ward 2026-12-15: notifications herstart door vervangen KurrentDB-pod

## Bevinding

`notifications` (`prd-1`, pod `notifications-5b7dbfdc6d-dvb2z`) herstartte vanochtend twee keer, vlak nadat de pod `kurrentdb-notifications-0` vervangen was. Sinds 08:22:13 draait hij zonder nieuwe herstart en is hij `Ready`. Er is geen acute actie nodig.

De runner meldt twee subjects, beide `warn`:

- `prd-1/notifications/notifications/Error/1`: onbekend, laatste 08:21.
- `prd-1/notifications/notifications/?/None`: reden verloren, laatste 08:33.

## Nagegaan

De check opnieuw gedraaid (11:34, dry-run): dezelfde twee `warn`s, geen nieuwe herstarts.

Tijdlijn uit `pod` en `vorige`:

- 08:21:24: nieuwe pod `kurrentdb-notifications-0` op k3s-0.
- 08:21:35: de container `kurrentdb` start. In dezelfde seconde start `notifications` voor de tweede keer; de eerste herstart was dus al gebeurd.
- 08:21:43 tot 08:21:45: `notifications` krijgt geen verbinding met KurrentDB.
- 08:21:47: `notifications` stopt met exitcode 1.
- 08:22:13: `notifications` start opnieuw en blijft draaien.

De regels uit de vorige instantie die de exit verklaren:

```
finishConnect(..) failed: Connection refused: kurrentdb-notifications/10.43.103.199:2113
ERROR i.kurrent.dbclient.ConnectionService - Maximum discovery attempt count reached: 3
level=ERROR ... io.kurrent.dbclient.ConnectionShutdownException: The connection is closed
  at nl.pompkracht.notifications.kurrentdb.KurrentDbEventSource.subscriptionExists(KurrentDbEventSource.scala:64)
  at nl.pompkracht.notifications.Main.run.program(Main.scala:162)
```

De app controleert bij het opstarten of de subscription group bestaat. De KurrentDB-client geeft na 3 pogingen op, en daarna stopt het proces.

- **Reden verloren:** de pod heeft 2 herstarts, en Kubernetes bewaart alleen de laatste beëindiging. De reden en de logs van de eerste zijn weg. Waarschijnlijk was dat het wegvallen van de oude KurrentDB-pod, maar dat is niet te bewijzen. De tijd 08:33 klopt niet als tijdstip van een herstart: de huidige instantie draait al sinds 08:22:13.
- **Waarom KurrentDB vervangen werd:** niet vastgesteld; er zijn geen events meer. De pod heeft een sidecar `cert-reloader` en een annotatie `checksum/cert-reloader`, dus het kan de uitrol van PKI-1155 zijn.
- **KurrentDB nu:** alle drie de containers zijn `Ready`, zonder herstarts. Het geserveerde certificaat is geldig tot 30 januari 2027.
- **Geheugen:** geen `OOMKilled`. De limiet van `notifications` is 483Mi.
- **Nodes:** alle nodes zijn `Ready`. Op k3s-7, waar `notifications` draait, is er geen druk op geheugen, schijf of PID's.

## Volgende stap

1. Ga na of je KurrentDB vanochtend rond 08:21 zelf hebt uitgerold (bijvoorbeeld PKI-1155). Zo niet, zoek dan uit waarom de pod vervangen werd.
2. Dit gebeurt waarschijnlijk bij elke vervanging van de KurrentDB-pod, en de app herstelt zelf. Je kunt `prd-1/notifications/notifications/Error/1` daarom als bekende herstart in `data/ward/baseline.json` zetten:
   - reden: KurrentDB niet bereikbaar bij het opstarten
   - logpatroon: `Maximum discovery attempt count reached`
   - maximum en periode: bijvoorbeeld 3 per 24 uur (een voorstel, op basis van dit ene geval)
3. Wil je de herstarts voorkomen, laat `notifications` dan bij het opstarten langer opnieuw proberen te verbinden.

Zonder nieuwe herstart verdwijnen de twee bevindingen na 24 uur vanzelf.
