#!/usr/bin/env bash
# Usage: operators/install.sh <dev|staging|prod>
# CloudNativePG 0.29.2 + Strimzi 1.3.1 (watch: data). prod 는 cert-manager + Barman Cloud Plugin 추가.
set -euo pipefail
# shellcheck source=../scripts/_common.sh
. "$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/scripts/_common.sh"

require_cluster "${1:-}"
case "$CLUSTER" in dev|staging|prod) ;; *) echo "operators are installed on dev|staging|prod only" >&2; exit 2 ;; esac
need_cmd kubectl helm

echo "== [$CLUSTER] namespaces (Strimzi RoleBinding 이 data 를 요구하므로 선행)"
kc apply -k "$DATA_HA_DIR/namespaces"

echo "== [$CLUSTER] CloudNativePG chart $CNPG_CHART_VERSION"
hl upgrade --install cnpg cloudnative-pg \
  --repo https://cloudnative-pg.github.io/charts \
  --version "$CNPG_CHART_VERSION" \
  --namespace cnpg-system --create-namespace \
  -f "$DATA_HA_DIR/operators/values/cnpg.yaml" \
  --wait --timeout 5m

echo "== [$CLUSTER] Strimzi chart $STRIMZI_CHART_VERSION (watch: data)"
hl upgrade --install strimzi oci://quay.io/strimzi-helm/strimzi-kafka-operator \
  --version "$STRIMZI_CHART_VERSION" \
  --namespace strimzi-system --create-namespace \
  -f "$DATA_HA_DIR/operators/values/strimzi.yaml" \
  --wait --timeout 5m

if [ "$CLUSTER" = "prod" ]; then
  # CNPG 1.30: in-tree barmanObjectStore 는 deprecated(1.32 에서 제거) -> Barman Cloud Plugin 사용.
  # 플러그인은 cert-manager(mTLS 인증서)를 요구한다.
  echo "== [prod] cert-manager $CERT_MANAGER_CHART_VERSION"
  hl upgrade --install cert-manager cert-manager \
    --repo https://charts.jetstack.io \
    --version "$CERT_MANAGER_CHART_VERSION" \
    --namespace cert-manager --create-namespace \
    -f "$DATA_HA_DIR/operators/values/cert-manager.yaml" \
    --wait --timeout 5m

  echo "== [prod] plugin-barman-cloud chart $PLUGIN_BARMAN_CHART_VERSION"
  hl upgrade --install plugin-barman-cloud plugin-barman-cloud \
    --repo https://cloudnative-pg.github.io/charts \
    --version "$PLUGIN_BARMAN_CHART_VERSION" \
    --namespace cnpg-system \
    -f "$DATA_HA_DIR/operators/values/plugin-barman-cloud.yaml" \
    --wait --timeout 5m
fi

echo "== [$CLUSTER] wait for CRDs / deployments"
kc wait --for=condition=Established --timeout=120s \
  crd/clusters.postgresql.cnpg.io crd/databases.postgresql.cnpg.io crd/scheduledbackups.postgresql.cnpg.io \
  crd/kafkas.kafka.strimzi.io crd/kafkanodepools.kafka.strimzi.io crd/kafkatopics.kafka.strimzi.io
if [ "$CLUSTER" = "prod" ]; then
  kc wait --for=condition=Established --timeout=120s crd/objectstores.barmancloud.cnpg.io
fi
for ns in cnpg-system strimzi-system; do
  for d in $(kc -n "$ns" get deployment -o name); do
    kc -n "$ns" rollout status "$d" --timeout=180s
  done
done
echo "OK operators installed on $CLUSTER"
