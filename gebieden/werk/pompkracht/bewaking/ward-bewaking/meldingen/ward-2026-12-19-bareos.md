---
description: "Ward 2026-12-19 - warn, Bareos-pools niet op te halen: SSH weigert de sleutel (Permission denied publickey) op alle hosts"
tags:
  - "ward"
---
# Ward 2026-12-19: SSH-sleutel geweigerd, Bareos niet te controleren

## Bevinding

De check `bareos` (09:00) kon de pools van beide clusters niet ophalen:

- `pompkracht-prd/prd-1/scratch-pool`: ok -> warn, `onbereikbaar: Connection closed by UNKNOWN port 65535` (vorige run: 38.5% in Scratch, 193 van 501)
- `shared-hosting/prd-1/scratch-pool`: ok -> warn, `onbereikbaar: Connection closed by UNKNOWN port 65535` (vorige run: 77.0% in Scratch, 385 van 500)

Er is dus niets bekend over de toestand van Bareos zelf; het probleem zit in de SSH-verbinding vanaf de laptop.

## Nagegaan

- `ward_runner.py --dry-run --alleen bareos` (09:00:14): dezelfde uitkomst, 2 warn, `onbereikbaar`.
- `nagaan.py pompkracht-prd-k3s-0 pools prd-1`: exit 255, `ubuntu@85.10.188.153: Permission denied (publickey).`
- `nagaan.py shared-hosting-k3s-0 pools prd-1`: exit 255, `ubuntu@85.10.189.152: Permission denied (publickey).`
- `nagaan.py pompkracht-prd-k3s-0 pv`: zelfde fout (`85.10.188.153`, Permission denied (publickey)).
- `nagaan.py shared-hosting-k3s-0 events`: zelfde fout (`85.10.189.152`).
- `nagaan.py pompkracht-prd-k3s-8 uptime`: zelfde fout, ook via `ubuntu@85.10.188.153`.
- Ter controle een host buiten de check: `nagaan.py pompkracht-dev-k3s-0 uptime`: zelfde fout (`ubuntu@85.10.191.128`).

Conclusie: de hosts zijn wel bereikbaar (de SSH-server antwoordt en weigert), maar de publieke sleutel wordt op alle drie de clusters geweigerd. Dat k3s-0 en k3s-8 van pompkracht-prd allebei via `85.10.188.153` lopen, wijst op een jump host per cluster. Omdat het overal tegelijk gebeurt, ligt het vrijwel zeker aan de laptop (SSH-agent zonder geladen sleutel of vergrendeld, bijvoorbeeld na een herstart) en niet aan de clusters of aan Bareos. Bareos-pools, PVC-gebruik van de opslag en events konden daardoor niet worden bekeken. De andere checks via SSH (`cpu`, `schijf`, `pvc`, `herstarts`, `certificaten`) zullen dezelfde fout geven.

## Volgende stap

1. Controleer op de laptop of de SSH-agent een sleutel heeft (`ssh-add -l`) en ontgrendel of laad hem (bijvoorbeeld de agent van de wachtwoordmanager), en test `ssh pompkracht-prd-k3s-0 true`.
2. Werkt het met de sleutel wel handmatig maar niet vanuit Ward, kijk dan of de runner de agent-socket (`SSH_AUTH_SOCK`) meekrijgt.
3. Wordt de sleutel ook dan geweigerd, kijk dan of `authorized_keys` voor `ubuntu` op de jump hosts (85.10.188.153, 85.10.189.152, 85.10.191.128) gewijzigd is.
4. Draai daarna `ward_runner.py --dry-run --alleen bareos` opnieuw. Bij de vorige run zat 38.5% (pompkracht-prd) en 77.0% (shared-hosting) van de volumes in Scratch, ruim boven de 20%; er is geen reden om aan te nemen dat Bareos zelf een probleem heeft, maar zolang SSH faalt is dat niet te controleren.
