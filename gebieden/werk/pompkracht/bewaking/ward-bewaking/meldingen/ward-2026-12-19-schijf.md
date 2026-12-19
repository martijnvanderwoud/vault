---
description: "Ward 2026-12-19 - warn, alle 20 hosts onbereikbaar via SSH (Permission denied (publickey)), geen schijfprobleem"
tags:
  - "ward"
---
# Ward 2026-12-19: alle hosts onbereikbaar via SSH

## Bevinding

De check `schijf` (run 2026-12-19T09:00:06+01:00) gaf voor alle 20 hosts `warn` in plaats van `ok`:

- De drie HAProxy-hosts (`shared-hosting-ha-proxy-0`, `pompkracht-dev-ha-proxy-0`, `pompkracht-prd-ha-proxy-0`): `onbereikbaar: ubuntu@<ip>: Permission denied (publickey).`
- Alle k3s-nodes van `shared-hosting` (k3s-0 t/m 2), `pompkracht-dev` (k3s-0 t/m 5) en `pompkracht-prd` (k3s-0, k3s-2 t/m 8): `onbereikbaar: Connection closed by UNKNOWN port 65535`.

Dit is geen schijfprobleem. Bij de vorige run zaten alle hosts ruim onder 75% (hoogste: `pompkracht-prd-k3s-7` met 51%). De SSH-verbinding vanaf de laptop wordt geweigerd: de HAProxy-hosts accepteren de sleutel niet. De k3s-nodes zijn waarschijnlijk via die HAProxy-hosts als jump host bereikbaar, dus die verbinding valt daardoor ook weg (vandaar `Connection closed by UNKNOWN port 65535`). De schijfstatus van de hosts is op dit moment dus onbekend.

## Nagegaan

- `ward_runner.py --dry-run --alleen schijf` (09:00:13): hetzelfde resultaat, 20 keer `warn` met dezelfde foutmeldingen.
- `nagaan.py pompkracht-prd-k3s-0 uptime`: exit 255, `ubuntu@85.10.188.153: Permission denied (publickey).` gevolgd door `Connection closed by UNKNOWN port 65535`. 85.10.188.153 is `pompkracht-prd-ha-proxy-0`, dus de jump host weigert de sleutel en daarna valt de verbinding met de node weg.
- `nagaan.py shared-hosting-ha-proxy-0 uptime`: exit 255, `ubuntu@85.10.189.152: Permission denied (publickey).`

Drie clusters bij elkaar weigeren tegelijk dezelfde sleutel. Dat wijst sterk op de laptop (SSH-agent zonder geladen sleutel, een vergrendelde wachtwoordmanager/agent, of een gewijzigde `~/.ssh/config` of sleutel) en niet op de hosts. Dat de hosts zelf in orde zijn, kon ik niet nagaan: met deze fout lukt geen enkel `nagaan.py`-commando. Waar de ruimte op de schijven zit, kon ik daarom ook niet bekijken.

## Volgende stap

1. Controleer op de laptop of de SSH-sleutel geladen is (`ssh-add -l`) en of de SSH-agent (of de wachtwoordmanager die als agent dient) ontgrendeld is en draait. Kijk ook of `~/.ssh/config` of het sleutelbestand recent veranderd is.
2. Test met de hand `ssh pompkracht-prd-ha-proxy-0`. Lukt dat wel en blijft Ward falen, dan ziet de runner (launchd/cron) de agent niet, bijvoorbeeld door een ontbrekende `SSH_AUTH_SOCK`.
3. Wordt de sleutel ook met de hand geweigerd, kijk dan via de TransIP-console of `~ubuntu/.ssh/authorized_keys` op de HAProxy-hosts nog klopt.
4. Draai daarna `ward_runner.py --dry-run` voor alle checks: andere checks die via SSH lopen (`cpu`, `pvc`, `herstarts`, `certificaten`, `bareos`) hebben vandaag waarschijnlijk dezelfde fout, en het herstel moet bij alle checks zichtbaar zijn. De referentie hoeft niet aangepast te worden.
