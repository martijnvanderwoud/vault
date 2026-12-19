---
description: "Ward 2026-12-19 - warn, certificaten niet te lezen: SSH van de laptop naar de server-nodes geweigerd (publickey)"
tags:
  - "ward"
---
# Ward 2026-12-19: SSH-sleutel geweigerd, certificaten niet te lezen

## Bevinding

De check `certificaten` (09:00) geeft `warn` voor beide KurrentDB-endpoints:

- `pompkracht-dev/staging/kurrentdb-notifications:2113`: was `ok` (nog 86 dagen, tot 2027-03-14 16:49 UTC), nu `onbereikbaar: Connection closed by UNKNOWN port 65535`
- `pompkracht-prd/prd-1/kurrentdb-notifications:2113`: was `ok` (nog 42 dagen, tot 2027-01-30 08:26 UTC), nu `onbereikbaar: Connection closed by UNKNOWN port 65535`

Het ligt niet aan KurrentDB of aan de certificaten: de runner komt niet via SSH binnen op de server-nodes. De server weigert de sleutel (`Permission denied (publickey)`). Over de certificaten zelf zegt deze run dus niets.

## Nagegaan

- `ward_runner.py --dry-run --alleen certificaten` (09:00:17): dezelfde uitkomst, 2 warn, `onbereikbaar: Connection closed by UNKNOWN port 65535`.
- `nagaan.py pompkracht-prd-k3s-0 geserveerd prd-1 kurrentdb-notifications 2113`: exit 255, `ubuntu@85.10.188.153: Permission denied (publickey).`
- `nagaan.py pompkracht-dev-k3s-0 geserveerd staging kurrentdb-notifications 2113`: exit 255, `ubuntu@85.10.191.128: Permission denied (publickey).`
- `nagaan.py pompkracht-prd-k3s-0 uptime`: ook `Permission denied (publickey)`. Het gaat dus om elke SSH-verbinding, niet om de certificaatcommando's.
- `nagaan.py shared-hosting-k3s-0 uptime`: ook `ubuntu@85.10.189.152: Permission denied (publickey).` Het speelt dus in alle drie de clusters.

De hosts antwoorden wel (het is een weigering, geen timeout), maar geen enkele host accepteert de sleutel van de laptop. Waarschijnlijk is de SSH-agent leeg of vergrendeld (bijvoorbeeld na een herstart of een vergrendeld scherm, met de sleutel niet in de agent), of is de sleutel of `authorized_keys` aangepast. `geserveerd` en `certificaten` kon ik daardoor niet vergelijken. De laatste bekende stand is van de vorige run: prd serveerde een certificaat tot 2027-01-30 (42 dagen), dev tot 2027-03-14 (86 dagen). Daar zit nog geen vernieuwing aan te komen.

## Volgende stap

1. Zorg dat SSH vanaf de laptop weer werkt: kijk met `ssh-add -l` of de sleutel in de agent zit, voeg hem anders toe (en laat de 1Password/keychain-agent ontgrendeld als Ward daarvan afhangt). Lukt `ssh pompkracht-prd-k3s-0 uptime` met de juiste sleutel nog steeds niet, kijk dan of `authorized_keys` voor `ubuntu` op de nodes is veranderd.
2. Draai daarna `ward_runner.py --dry-run --alleen certificaten` opnieuw. Komen beide endpoints weer op `ok` uit, dan was dit alleen de SSH-toegang.
3. Andere checks via SSH (`cpu`, `schijf`, `pvc`, `herstarts`, `bareos`) lopen waarschijnlijk tegen hetzelfde aan, dus verwacht vergelijkbare meldingen tot dit is opgelost.
4. De referentie hoeft niet aangepast te worden.
