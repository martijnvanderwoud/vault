---
description: "Ward 2026-12-08 - inventaris bij de eerste run van herstarts"
tags:
  - "ward"
---
# Ward 2026-12-08: inventaris herstarts

De eerste run van de check `herstarts` op `pompkracht-prd` (2026-12-08T12:19:09+01:00). De runner legt alleen de huidige tellers vast: vanaf de volgende run telt elke herstart. Hieronder alle containers met herstarts, met de sleutel van hun **laatste** beëindiging (eerdere redenen bewaart Kubernetes niet). Kies hieruit de bekende herstarts voor `herstarts.bekend` in `data/ward/baseline.json`, elk met een reden, een maximum en een periode.

## Containers met herstarts

| Sleutel (laatste beëindiging) | Herstarts | Pod | Pod sinds | Laatste beëindiging |
| --- | --- | --- | --- | --- |
| `argocd/argocd-application-controller/application-controller/Completed/0` | 2 | `argocd-application-controller-0` | 2025-12-23T12:23:27Z | 2026-05-15 13:29 |
| `argocd/argocd-applicationset-controller/applicationset-controller/Completed/0` | 2 | `argocd-applicationset-controller-66f59cc85c-952dr` | 2025-10-30T12:33:46Z | 2026-05-15 13:29 |
| `argocd/argocd-dex-server/dex-server/Error/2` | 2 | `argocd-dex-server-67bd79468d-fxbsz` | 2025-10-30T12:33:46Z | 2026-05-15 13:29 |
| `argocd/argocd-dex-server/copyutil/Completed/0` | 1 | `argocd-dex-server-67bd79468d-fxbsz` | 2025-10-30T12:33:46Z | 2026-05-15 13:18 |
| `argocd/argocd-notifications-controller/notifications-controller/Completed/0` | 3 | `argocd-notifications-controller-7677df6dbf-jsnd7` | 2025-10-30T12:33:46Z | 2026-05-15 13:24 |
| `argocd/argocd-redis/redis/Completed/0` | 3 | `argocd-redis-5f5d9bdcd5-k972b` | 2025-10-30T12:33:46Z | 2026-05-15 13:24 |
| `argocd/argocd-repo-server/repo-server/Completed/0` | 2 | `argocd-repo-server-66948d6b79-4922n` | 2025-12-23T12:23:18Z | 2026-05-15 13:29 |
| `argocd/argocd-server/server/Completed/0` | 2 | `argocd-server-69b876448d-tj88g` | 2025-12-23T12:23:18Z | 2026-05-15 13:29 |
| `cert-manager/cert-manager-cainjector/cert-manager-cainjector/Completed/0` | 4 | `cert-manager-cainjector-58d95c9487-m2crk` | 2026-01-05T07:50:54Z | 2026-05-15 13:29 |
| `cert-manager/cert-manager-webhook/cert-manager-webhook/Completed/0` | 2 | `cert-manager-webhook-9d69f8b66-gvgd7` | 2025-09-29T09:41:57Z | 2026-05-15 13:29 |
| `cert-manager/trust-manager/trust-manager/Error/1` | 9 | `trust-manager-787df958c6-g4cpk` | 2026-04-03T11:12:43Z | 2026-12-01 06:19 |
| `cert-manager/trust-manager/cert-manager-package-debian/Completed/0` | 1 | `trust-manager-787df958c6-g4cpk` | 2026-04-03T11:12:43Z | 2026-05-15 13:18 |
| `default/pk-infra-nfs-server-provisioner/nfs-server-provisioner/Error/2` | 4 | `pk-infra-nfs-server-provisioner-0` | 2024-11-13T10:07:32Z | 2026-05-15 13:24 |
| `elastic-system/elastic-operator/manager/Completed/0` | 8 | `elastic-operator-0` | 2026-06-10T11:30:33Z | 2026-12-01 06:19 |
| `grafana-alloy/grafana-alloy/alloy/Completed/0` | 2 | `grafana-alloy-585f858775-x992l` | 2026-03-10T16:00:43Z | 2026-05-15 13:30 |
| `grafana-alloy/grafana-alloy/config-reloader/Error/2` | 2 | `grafana-alloy-585f858775-x992l` | 2026-03-10T16:00:43Z | 2026-05-15 13:30 |
| `kafka/strimzi-cluster-operator/strimzi-cluster-operator/Completed/0` | 9 | `strimzi-cluster-operator-6bb6d9c7f9-gfs96` | 2025-09-01T08:30:15Z | 2026-05-15 13:29 |
| `kube-system/csi-cinder-controllerplugin/csi-attacher/Error/1` | 5 | `csi-cinder-controllerplugin-5559b5b55d-b6n5n` | 2026-05-15T11:31:59Z | 2026-12-01 06:19 |
| `kube-system/csi-cinder-controllerplugin/csi-provisioner/Error/1` | 3 | `csi-cinder-controllerplugin-5559b5b55d-b6n5n` | 2026-05-15T11:31:59Z | 2026-12-01 06:19 |
| `kube-system/csi-cinder-controllerplugin/csi-resizer/Error/1` | 4 | `csi-cinder-controllerplugin-5559b5b55d-b6n5n` | 2026-05-15T11:31:59Z | 2026-11-27 17:40 |
| `kube-system/csi-cinder-controllerplugin/csi-snapshotter/Error/1` | 4 | `csi-cinder-controllerplugin-5559b5b55d-b6n5n` | 2026-05-15T11:31:59Z | 2026-11-27 17:40 |
| `kube-system/metrics-server/metrics-server/Completed/0` | 1 | `metrics-server-786d997795-4k5qf` | 2026-05-15T11:24:41Z | 2026-05-15 13:30 |
| `kube-system/openstack-cloud-controller-manager/openstack-cloud-controller-manager/Error/1` | 3 | `openstack-cloud-controller-manager-mbqsh` | 2026-05-15T11:31:59Z | 2026-12-01 06:19 |
| `kubernetes-dashboard/kubernetes-dashboard-api/kubernetes-dashboard-api/Error/2` | 3 | `kubernetes-dashboard-api-6c876f8969-v9s6m` | 2024-12-11T15:03:07Z | 2026-05-15 13:29 |
| `kubernetes-dashboard/kubernetes-dashboard-auth/kubernetes-dashboard-auth/Error/2` | 3 | `kubernetes-dashboard-auth-86dfc4b85-52ns6` | 2024-12-11T15:03:07Z | 2026-05-15 13:28 |
| `kubernetes-dashboard/kubernetes-dashboard-kong/proxy/Completed/0` | 3 | `kubernetes-dashboard-kong-787cd784c-42gbb` | 2024-12-11T15:03:07Z | 2026-05-15 13:29 |
| `kubernetes-dashboard/kubernetes-dashboard-kong/clear-stale-pid/Completed/0` | 2 | `kubernetes-dashboard-kong-787cd784c-42gbb` | 2024-12-11T15:03:07Z | 2026-05-15 13:17 |
| `kubernetes-dashboard/kubernetes-dashboard-metrics-scraper/kubernetes-dashboard-metrics-scraper/Error/2` | 2 | `kubernetes-dashboard-metrics-scraper-766bb9db9c-xwpls` | 2024-12-11T15:03:07Z | 2026-05-15 13:28 |
| `kubernetes-dashboard/kubernetes-dashboard-web/kubernetes-dashboard-web/Error/2` | 3 | `kubernetes-dashboard-web-7854c6c764-b6vnp` | 2024-12-11T15:03:07Z | 2026-05-15 13:29 |
| `percona/psmdb-operator/psmdb-operator/Error/1` | 51 | `psmdb-operator-7f6fcdc78b-bw6lj` | 2025-09-29T09:43:09Z | 2026-12-01 06:19 |
| `prd-1/featbit-featbit-mongodb/mongodb/Error/143` | 2 | `featbit-featbit-mongodb-0` | 2025-07-07T07:44:42Z | 2026-05-15 13:28 |
| `prd-1/featbit-featbit-mongodb/mongodb-init/Completed/0` | 1 | `featbit-featbit-mongodb-0` | 2025-07-07T07:44:42Z | 2026-05-15 13:17 |
| `prd-1/kafka-ui/kafka-ui/Error/143` | 2 | `kafka-ui-6f67969484-mvvqx` | 2025-08-27T12:33:45Z | 2026-05-15 13:29 |
| `prd-1/mongodb-ats/mongodb/Error/143` | 2 | `mongodb-ats-0` | 2025-12-23T12:54:14Z | 2026-05-15 13:29 |
| `prd-1/mongodb-ats/mongodb-init/Completed/0` | 1 | `mongodb-ats-0` | 2025-12-23T12:54:14Z | 2026-05-15 13:17 |
| `prd-1/mongodb-cata/mongodb/Error/143` | 2 | `mongodb-cata-0` | 2025-12-23T12:54:12Z | 2026-05-15 13:28 |
| `prd-1/mongodb-cata/mongodb-init/Completed/0` | 1 | `mongodb-cata-0` | 2025-12-23T12:54:12Z | 2026-05-15 13:17 |
| `prd-1/mongodb-iam/mongodb/Error/143` | 3 | `mongodb-iam-0` | 2025-12-23T12:54:46Z | 2026-05-15 13:24 |
| `prd-1/mongodb-iam/mongodb-init/Completed/0` | 2 | `mongodb-iam-0` | 2025-12-23T12:54:46Z | 2026-05-15 13:17 |
| `prd-1/mongodb-more/mongodb/Error/143` | 2 | `mongodb-more-0` | 2025-12-23T12:54:20Z | 2026-05-15 13:28 |
| `prd-1/mongodb-more/mongodb-init/Completed/0` | 1 | `mongodb-more-0` | 2025-12-23T12:54:20Z | 2026-05-15 13:17 |
| `prd-1/mongodb-rostering-problem-store/mongodb/Error/143` | 2 | `mongodb-rostering-problem-store-0` | 2026-01-07T12:25:02Z | 2026-05-15 13:29 |
| `prd-1/mongodb-rostering-problem-store/mongodb-init/Completed/0` | 1 | `mongodb-rostering-problem-store-0` | 2026-01-07T12:25:02Z | 2026-05-15 13:17 |
| `prd-1/mongodb-rostering-read-model-store/mongodb/Error/143` | 2 | `mongodb-rostering-read-model-store-0` | 2026-01-07T12:25:21Z | 2026-05-15 13:28 |
| `prd-1/mongodb-rostering-read-model-store/mongodb-init/Completed/0` | 1 | `mongodb-rostering-read-model-store-0` | 2026-01-07T12:25:21Z | 2026-05-15 13:17 |
| `prd-1/mysql-cata/mysql/Completed/0` | 2 | `mysql-cata-0` | 2025-12-23T12:54:09Z | 2026-05-15 13:28 |
| `prd-1/mysql-iam/mysql/Completed/0` | 3 | `mysql-iam-0` | 2025-12-23T12:54:12Z | 2026-05-15 13:24 |
| `prd-1/mysql-more/mysql/Completed/0` | 2 | `mysql-more-0` | 2025-12-23T12:54:15Z | 2026-05-15 13:28 |
| `prd-1/mysql-roep/mysql/Completed/0` | 2 | `mysql-roep-0` | 2025-12-23T12:54:43Z | 2026-05-15 13:29 |
| `prd-1/mysql-wordpress/mysql/Completed/0` | 2 | `mysql-wordpress-0` | 2025-12-23T12:54:08Z | 2026-05-15 13:28 |
| `prd-1/mysql-wordpress-plankabouters/mysql/Completed/0` | 2 | `mysql-wordpress-plankabouters-0` | 2026-02-10T09:24:55Z | 2026-05-15 13:29 |
| `prd-1/rabbitmq/rabbitmq/Completed/0` | 2 | `rabbitmq-0` | 2025-05-09T11:56:26Z | 2026-05-15 13:28 |

## OOMKilled als laatste beëindiging

Geen.

## Golven in de laatste beëindigingen

Minstens 3 workloads, met telkens hooguit 5 minuten ertussen:

- 2026-05-15 13:17 tot 2026-05-15 13:18: 10 containers in 10 workloads (argocd/argocd-dex-server, cert-manager/trust-manager, kubernetes-dashboard/kubernetes-dashboard-kong, prd-1/featbit-featbit-mongodb, prd-1/mongodb-ats, prd-1/mongodb-cata, prd-1/mongodb-iam, prd-1/mongodb-more, prd-1/mongodb-rostering-problem-store, prd-1/mongodb-rostering-read-model-store)
- 2026-05-15 13:24 tot 2026-05-15 13:30: 34 containers in 33 workloads (argocd/argocd-application-controller, argocd/argocd-applicationset-controller, argocd/argocd-dex-server, argocd/argocd-notifications-controller, argocd/argocd-redis, argocd/argocd-repo-server, argocd/argocd-server, cert-manager/cert-manager-cainjector, cert-manager/cert-manager-webhook, default/pk-infra-nfs-server-provisioner, grafana-alloy/grafana-alloy, kafka/strimzi-cluster-operator, kube-system/metrics-server, kubernetes-dashboard/kubernetes-dashboard-api, kubernetes-dashboard/kubernetes-dashboard-auth, kubernetes-dashboard/kubernetes-dashboard-kong, kubernetes-dashboard/kubernetes-dashboard-metrics-scraper, kubernetes-dashboard/kubernetes-dashboard-web, prd-1/featbit-featbit-mongodb, prd-1/kafka-ui, prd-1/mongodb-ats, prd-1/mongodb-cata, prd-1/mongodb-iam, prd-1/mongodb-more, prd-1/mongodb-rostering-problem-store, prd-1/mongodb-rostering-read-model-store, prd-1/mysql-cata, prd-1/mysql-iam, prd-1/mysql-more, prd-1/mysql-roep, prd-1/mysql-wordpress, prd-1/mysql-wordpress-plankabouters, prd-1/rabbitmq)
- 2026-12-01 06:19 tot 2026-12-01 06:19: 6 containers in 5 workloads (cert-manager/trust-manager, elastic-system/elastic-operator, kube-system/csi-cinder-controllerplugin, kube-system/openstack-cloud-controller-manager, percona/psmdb-operator)

Er is geen sessie met Ward gestart en geen mail gestuurd.
