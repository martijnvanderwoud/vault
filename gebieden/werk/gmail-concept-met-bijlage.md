---
description: Hoe Claude een concept-mail met PDF-bijlage in mijn zakelijke Gmail zet - via een bestandsreferentie naar een kopie in de scratchpad, want een pad in Mijn Drive wordt geweigerd
tags: [werk, gmail, facturatie]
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

- Een concept kan Claude niet teruglezen (`get_thread` slaat drafts over). Vraag mij om te kijken
  of de bijlagen eraan hangen.
- `update_draft` haalt de bijlagen van een concept weg. Wijzigen = een nieuw concept maken met
  dezelfde bijlagen (en het oude laat ik zelf weg).

Hiermee was het plan voor een eigen Gmail-script niet meer nodig (zie [[vault-beslissingen]]).
Gebruikt in de skills `doorbelasting`, `hostingfactuur-flow` en de urenfactuur.
