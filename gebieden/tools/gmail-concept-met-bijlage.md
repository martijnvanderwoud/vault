---
description: Hoe Claude een concept-mail met PDF-bijlage in mijn zakelijke Gmail zet - via een bestandsreferentie naar een kopie in de scratchpad, want een pad in Mijn Drive wordt geweigerd
tags: [tools, gmail, facturatie]
---

# Concept-mail met bijlage in zakelijke Gmail

De claude.ai Gmail-koppeling (`create_draft`, account martijn@crimsoncricket.nl) neemt een bijlage
aan als **bestandsreferentie** in plaats van base64: `content` is
`sha256:<hash>:<absoluut pad>`, met `filename` en `mimeType` erbij. De app vult de inhoud zelf in.

**Een pad in `~/Mijn Drive` wordt geweigerd** ("either does not exist or can't be attached by
reference from here"). Een kopie in de scratchpad-directory van de sessie werkt wel. Gezien bij
de doorbelasting (29-11-2026) en opnieuw bij de urenfactuur Pompkracht (02-12-2026, factuur
20260089, twee bijlagen in één concept).

```bash
cp ~/"Mijn Drive/crimsoncricket-documents/<map>/<bestand>.pdf" <scratchpad>/bijlagen/
shasum -a 256 <scratchpad>/bijlagen/<bestand>.pdf
```

Daarna `create_draft` met per bijlage
`{"content": "sha256:<hash>:<volledig pad in de scratchpad>", "filename": "<bestand>.pdf", "mimeType": "application/pdf"}`.

- `get_thread` slaat concepten over, maar `get_draft` met `FULL_CONTENT` leest de tekst en de
  HTML van een concept wel. Of de bijlagen eraan hangen, moet ik zelf nakijken.
- Elke link in een concept wordt bij het opslaan herschreven naar een redirect via
  `https://www.google.com/url?q=…`, in de HTML (`href`) en in de platte tekst, ook als de domeinnaam
  alleen als tekst in een platte mail staat. Vanuit de API is daar niets aan te doen. De ontvanger
  krijgt dan eerst een melding van Google en komt na doorgaan op de goede site. Dat laat ik zo
  (besloten op 11-12-2026, factuur aan Afke).
- `update_draft` haalt de bijlagen van een concept weg. Wijzigen = een nieuw concept maken met
  dezelfde bijlagen (en het oude laat ik zelf weg).

Hiermee was het plan voor een eigen Gmail-script niet meer nodig (zie [[vault-beslissingen]]).
Gebruikt in de skills `doorbelasting`, `hostingfactuur-flow`, `hostingfactuur-vast` en de urenfactuur.
