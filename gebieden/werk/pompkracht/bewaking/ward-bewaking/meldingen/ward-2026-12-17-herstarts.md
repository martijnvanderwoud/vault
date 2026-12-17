---
description: "Ward 2026-12-17 - herstel bij herstarts: 3 weer ok"
tags:
  - "ward"
---
# Ward 2026-12-17: herstarts weer ok

De runner (2026-12-17T08:30:04+01:00) ziet bij de check `herstarts` weer `ok`:

- `golf`: was warn, golf 2026-12-16 06:25 | 4 herstarts in 4 workloads tussen 2026-12-16 06:25 en 2026-12-16 06:30 (2 golf/golven in 24 uur): kube-system/csi-cinder-controllerplugin/csi-resizer/Error/1, kube-system/metrics-server/metrics-server/Error/137, prd-1/mongo-notifications-p-rs0/mongod/Completed/0, traefik/traefik/traefik/Completed/0
- `prd-1/notifications/notifications/Error/143`: was warn, onbekend, laatste 2026-12-16 07:01 | 1 keer in 24 uur, pod notifications-5b7dbfdc6d-dvb2z
- `prd-1/rostering-api/rostering-api/Error/137`: was warn, onbekend, laatste 2026-12-16 07:02 | 1 keer in 24 uur, pod rostering-api-789c56d99c-dl6cs

Er is geen sessie met Ward gestart en geen mail gestuurd.
