---
description: "Ward 2026-12-19 - warn, ingresses van alle drie clusters niet op te halen: SSH-sleutel geweigerd (Permission denied (publickey))"
tags:
  - "ward"
---
# Ward 2026-12-19: SSH-sleutel geweigerd, ingresses niet op te halen

## Bevinding

De check `certificaten-publiek` (09:00) geeft `warn` voor `pompkracht-dev/ingresses`, `pompkracht-prd/ingresses` en `shared-hosting/ingresses`: `onbereikbaar: Connection closed by UNKNOWN port 65535`. Bij de vorige run waren ze alle drie `ok` (14, 23 en 9 hostnamen in de referentie).

De publieke certificaten zelf zijn in orde: alle 46 hostnamen `ok`, de kortste nog 30 dagen (onder meer `ats-staging`, `cata-staging`, `iam-staging`, `more-staging`, `roep-staging` en `www-staging.pompkracht.nl` in `pompkracht-dev`, tot 2027-01-18/19). Het probleem zit niet in de certificaten of het netwerk van de laptop, maar in de SSH-toegang tot de clusters.

## Nagegaan

- `ward_runner.py --dry-run --alleen certificaten-publiek` (09:00:14): zelfde uitkomst, 46 ok en 3 warn. De publieke hostnamen zijn wel bereikbaar vanaf de laptop.
- `nagaan.py pompkracht-prd-k3s-0 ingresses` en `nagaan.py shared-hosting-k3s-0 ingresses`: exit 255, `ubuntu@85.10.188.153: Permission denied (publickey).` resp. `ubuntu@85.10.189.152: Permission denied (publickey).`, daarna `Connection closed by UNKNOWN port 65535`.
- `nagaan.py pompkracht-prd-k3s-0 uptime` en `nagaan.py pompkracht-dev-k3s-0 uptime`: zelfde fout (`85.10.191.128` voor dev). Het ligt dus niet aan kubectl, sudo of de ingresses: SSH zelf komt niet binnen.
- `nagaan.py pompkracht-prd-k3s-6 uptime`: ook `ubuntu@85.10.188.153: Permission denied (publickey).` Een gewone node meldt hetzelfde adres als `pompkracht-prd-k3s-0`, dus de weigering zit waarschijnlijk bij de jump host/ProxyJump van dat cluster (de `UNKNOWN port 65535` past bij een verbinding via een ProxyCommand).

De sleutel wordt in alle drie clusters tegelijk geweigerd. Dat wijst eerder op de laptop (geen sleutel in de SSH-agent, agent vergrendeld of niet gestart na een herstart, gewijzigde `~/.ssh/config` of `IdentityFile`) dan op drie servers die tegelijk veranderd zijn. Uitsluiten kan ik het niet: ook een gewijzigde `authorized_keys` op de jump hosts geeft deze fout.

Gevolg: niet alleen deze check, maar alle checks die via SSH lopen (`cpu`, `schijf`, `pvc`, `herstarts`, `certificaten`, `bareos`) zullen nu falen of `warn` geven zolang dit duurt.

## Volgende stap

1. Kijk op de laptop of de SSH-agent draait en de sleutel heeft (`ssh-add -l`); ontgrendel of laad hem zo nodig (1Password/agent na herstart, verlopen sleutel).
2. Probeer handmatig `ssh -v pompkracht-prd-k3s-0` en kijk welke sleutel aangeboden wordt en bij welke hop (jump host 85.10.188.153) hij geweigerd wordt.
3. Werkt de sleutel lokaal wel, kijk dan of `authorized_keys` voor `ubuntu` op de jump hosts/server-nodes veranderd is.
4. Draai daarna `ward_runner.py --dry-run --alleen certificaten-publiek` (of alle checks) opnieuw. De referentie hoeft niet aangepast te worden: er is geen hostnaam bijgekomen of verdwenen.
