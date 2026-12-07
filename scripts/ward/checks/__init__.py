"""De checks van Ward. Elke check is een module met:

- `NAAM`: de naam van de check, ook de sleutel van zijn deel in data/ward/baseline.json
- `check(hosts, referentie)`: krijgt de hostlijst en zijn deel van de referentie, en geeft
  {host: (uitkomst, details)} terug, met uitkomst `ok`, `warn` of `alarm`
- optioneel `kern(details)`: het deel van de details bij `warn` of `alarm` dat telt als verandering,
  voor details met een waarde die elke dag anders is (zoals het schijfgebruik). Zonder `kern` telt
  de hele reden.

Een nieuwe check komt in `CHECKS`.
"""
from . import cpu, pvc, schijf

CHECKS = [cpu, schijf, pvc]
UITKOMSTEN = ['ok', 'warn', 'alarm']  # van goed naar slecht
