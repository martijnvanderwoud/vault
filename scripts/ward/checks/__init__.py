"""De checks van Ward. Elke check is een module met:

- `NAAM`: de naam van de check, ook de sleutel van zijn deel in data/ward/baseline.json
- `check(hosts, referentie)`: krijgt de hostlijst en zijn deel van de referentie, en geeft
  {subject: (uitkomst, details)} terug, met uitkomst `ok`, `warn` of `alarm`. Een subject is waar
  een uitkomst over gaat: bij de huidige checks een host, maar het kan ook iets anders zijn, zoals
  een workload (de pods ervan verhuizen tussen nodes).
- optioneel `fingerprint(details)`: het deel van de details bij `warn` of `alarm` dat bepaalt of een
  bevinding veranderd is, voor details met een waarde die elke dag anders is (zoals het
  schijfgebruik). Zonder `fingerprint` telt de hele reden.
- optioneel `GESCHIEDENIS = True`, voor een check die moet weten wat hij de vorige keer zag (zoals
  `herstarts`, die de toename van tellers bekijkt): dan is het `check(hosts, referentie, vorige)`,
  met de geschiedenis van de vorige run of None bij de eerste, en geeft hij
  (uitkomsten, geschiedenis, inventaris) terug. De runner bewaart de geschiedenis; een inventaris
  (Markdown, of None) schrijft hij als melding.
- optioneel `METINGEN = (bestand, kolommen)`, voor een check waarvan het verloop bewaard blijft (zoals
  `bareos`): dan geeft hij (uitkomsten, metingen) terug, met per meting een tuple in de volgorde van de
  kolommen. De runner zet ze bij elke echte run, met het tijdstip ervoor, onderaan data/ward/<bestand>.
  Niet samen met `GESCHIEDENIS`.

Een nieuwe check komt in `CHECKS` en krijgt een eigen launchd-job (scripts/ward/).
"""
from . import bareos, certificaten, certificaten_publiek, cpu, herstarts, hosts, pvc, schijf

CHECKS = [hosts, cpu, schijf, pvc, herstarts, certificaten, certificaten_publiek, bareos]
PER_NAAM = {check.NAAM: check for check in CHECKS}
UITKOMSTEN = ['ok', 'warn', 'alarm']  # van goed naar slecht
