---
description: Logboek van het automatisch opruimen van oude npm-develop-versies in Nexus, van servicegebruiker tot dagelijkse taak van Fien, stap voor stap
tags: [pompkracht, nexus, npm, fien]
cssclasses: [wide-page]
---

# npm-develop-versies opruimen: logboek

Hoe [[npm-develop-versies-opruimen]] stap voor stap tot stand kwam, van 20-11 tot 01-12-2026. De
beslissingen die eruit volgden, staan in [[npm-develop-versies-opruimen-beslissingen]]. YouTrack:
hoofdtaak PKI-1145 (Maintenance), met PKI-1142 t/m 1144 als subtaken.

## Aanleiding (20-11)

De frontends publiceren elke develop-build naar `npm-repo` op sonatype.pompkracht.nl. Daardoor
stonden er tientallen develop-versies per package (portal-employee-ui 76 versies, portal-ui-common 36,
iam-login-ui 33), die ik met de hand opruimde in de Sonatype-UI. Nexus draait 3.91.0 Community
Edition, beheerd vanuit de chart `helm/charts/sonatype` in infra. Die staat niet in Argo CD:
productie werk je met de hand bij met `helm secrets upgrade`. De taak "Cleanup blob store" draaide
al elke nacht.

## Stap 1: servicegebruiker in infra (20-11, PKI-1142)

Rol `nx-npm-cleanup` en gebruiker `repo-cleanup` via infra #1014 (develop), #1015 (staging) en
#1016 (master); `helm secrets upgrade` door Martijn, `.env` bijgewerkt. Volgens PKI-1101 kan een
redeploy van Sonatype ook taken bijwerken. In Quartz-cron betekent `0 0 1 * * ?` elke dag om 01:00
(seconden, minuten, uren), niet maandelijks; dat verklaart de dagelijkse run om 03:00 CEST uit dat
issue, dus chart en live instantie verschilden niet.

## Stap 2: toegang testen (20-11)

`scripts/nexus.py` leest de gegevens uit `.env` en haalt alle componenten van `npm-repo` op.
`repo-cleanup` zag 7 packages met 218 versies: 29 releases en 189 develop-versies, geen andere
prereleases. `docker-repo` gaf 0 componenten, dus de rol is beperkt tot npm. De ontwerp-library heet
`@pompkracht/pk-react-profile-presentation-design`.

## Stap 3: script in plan-modus (20-11)

`scripts/nexus_opruimen.py` toont per package wat blijft en wat weg gaat. `nexus.py` kreeg
`packument()` en `verwijder()`. Het plan: 169 van de 189 develop-versies weg, 49 versies blijven.
Opvallend: bij pk-react-profile-presentation-design wees `latest` naar `2.8.0-develop.af0ee60` in
plaats van release `2.7.0`.

## Stap 4: proefrun (20-11)

`repo-cleanup` mag verwijderen: de 5 oudste develop-versies van portal-worker-ui gingen weg. Maar
`latest` wees daarna naar `1.2.0-develop.fac2038`, de hoogste versie op semver, niet meer naar
release `1.1.0`. Nexus rekent `latest` bij het verwijderen dus opnieuw uit; waarschijnlijk was de
verkeerde `latest` van pk-react-profile-presentation-design zo ontstaan, door eerder opruimen met de
hand. Terugzetten met `npm dist-tag add` gaf 403, ook voor Nexus-gebruiker `martijn`.

## Stap 5: rechten voor dist-tags (20-11, PKI-1143 en PKI-1144)

Nexus beeldt de HTTP-methode af op een BREAD-actie (`SecurityFacetSupport.action()` in nexus-public):
GET/HEAD read, POST/PATCH add, PUT edit, DELETE delete. Een dist-tag zetten (PUT) vraagt dus `edit`.
Toegevoegd via infra #1017, #1018 en #1019. `develop` zetten lukte daarna, maar `latest` gaf altijd
`400 {"success":false,"error":"Unable to update latest tag"}`, ook naar de waarde die het al had.
Uitgezocht wie `latest` gebruikt: niemand in de builds (`develop`-dist-tag of vaste versies in
`pom.xml`, ranges in lock files), de master-workflows publiceren met `--tag latest`, en Dependabot
slaat de develop-builds over. Gevonden: de bug nexus-public #437, gesloten op 7-5-2026 met "should be
fixed in 3.92" (niet in de release notes van 3.92 t/m 3.98.3). Besloten het verschuiven te
accepteren; het recht `edit` ging weer weg via infra #1020, #1021 en #1022 (PKI-1144), gecontroleerd:
weer 403 op dist-tags, zoeken werkt nog. Upgrade van Nexus als PKI-1146.

## Stap 6: script meldt verschoven dist-tags (20-11)

Het script legt per package de dist-tags vast, haalt na elke verwijdering de metadata opnieuw op en
meldt per veranderde tag een regel; verandert een andere tag dan `latest`, dan stopt het. Test met
`--pakket @pompkracht/portal-worker-ui --uitvoeren --max 2`: geen tag veranderde, want `latest`
stond al op de hoogste versie. De meldregel is toen alleen los getest; live werkte hij later bij Fien.

## Stap 7: de rest uitvoeren (20-11)

8 runs van hooguit 20, samen 159 develop-versies weg; met de proefrun en de test 166. Er bleven 52
versies over: 29 releases en 23 develop-versies. Geen andere tag dan `latest` veranderde. `latest`
verschoof bij iam-login-ui, portal-ui-common, portal-enrollment-ui, react-notifications en
portal-employee-ui, zodat het daarna bij alle zeven packages naar een develop-build wees.

## Stap 8: taak voor Fien (23-11)

`nexus_opruimen.py` kreeg `opruimplan()` en `verwijderen()` (een generator die per versie de
veranderde dist-tags geeft, en `AndereTagVeranderd` bij een andere tag). `fien_runner.py` draait de
taak `npm` naast `taken`, los van elkaar, met een eigen run-notitie en `--alleen taken|npm`. De
eerste run met de hand verwijderde 3 develop-versies van react-notifications, en `latest` verschoof
daarbij van de release `4.6.0` van die dag naar `4.7.0-develop.1993e65`. Dezelfde dag op verzoek van
Martijn dagelijks gemaakt: eigen launchd-job `nl.crimsoncricket.fien-npm` om 8:05, één notitie per
dag, en het `interval` van Fien per onderwerp (`[taken 8d, npm 4d]`). De test met
`launchctl kickstart` overschreef de notitie van de eerste run.

## Stap 9: afronden (01-12)

Fien draaide van 24-11 t/m 01-12 elke dag, 8 runs, alle `done` en zonder aandachtspunten. In de
run-notities van 23-11 t/m 01-12 staan samen 53 verwijderde versies, plus de 3 van de overschreven
eerste run. `latest` verschoof in de notities drie keer, zoals verwacht (pk-react-profile-presentation-design,
iam-login-ui en react-notifications); geen andere tag veranderde. Op 26-11 verscheen een achtste
package, `@pompkracht/daypilot-pro-react` (2 versies), dat zonder aanpassing meedeed. Het plan werd
deze map, met de documentatie, de beslissingen en dit logboek.
