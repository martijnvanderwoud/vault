---
description: "Ward 2026-12-16 - herstel bij herstarts: 3 weer ok"
tags:
  - "ward"
---
# Ward 2026-12-16: herstarts weer ok

De runner (2026-12-16T18:26:22+01:00) ziet bij de check `herstarts` weer `ok`:

- `elastic-system/elastic-operator/manager/?/None`: was warn, reden verloren, laatste 2026-12-15 15:42 | 1 keer in 24 uur vaker herstart dan de laatste beëindiging laat zien, pod elastic-operator-0
- `kube-system/csi-cinder-controllerplugin/csi-attacher/Error/1`: was warn, niet bevestigd, laatste 2026-12-15 16:26 | 1 keer in 24 uur zonder bevestiging dat het leader election: stopt als de lease niet te verlengen is omdat de API-server niet antwoordt (nagekeken in de logs op 2026-12-08, PKI-1172) is: patroon 'leader ?election lost|failed to renew lease' niet in de laatste 300 regels; laatste regel: 2026-12-15T16:26:22.887135421+01:00 E1215 15:26:22.886907       1 main.go:172] "Failed to connect to the CSI driver" err="context deadline exceeded" csiAddress="/var/lib/csi/sockets/pluginproxy/csi.sock"; pod csi-cinder-controllerplugin-7ddd8b4cd7-dg67k
- `kube-system/csi-cinder-controllerplugin/csi-provisioner/Error/1`: was warn, niet bevestigd, laatste 2026-12-15 16:26 | 1 keer in 24 uur zonder bevestiging dat het leader election: stopt als de lease niet te verlengen is omdat de API-server niet antwoordt (nagekeken in de logs op 2026-12-08, PKI-1172) is: patroon 'leader ?election lost|failed to renew lease' niet in de laatste 300 regels; laatste regel: 2026-12-15T16:26:29.293711144+01:00 E1215 15:26:29.293542       1 csi-provisioner.go:231] context deadline exceeded; pod csi-cinder-controllerplugin-7ddd8b4cd7-dg67k

Er is geen sessie met Ward gestart en geen mail gestuurd.
