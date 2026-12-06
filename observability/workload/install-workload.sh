#!/usr/bin/env bash
# Usage: observability/workload/install-workload.sh <dev|prod>
# 워크로드 클러스터에 수집기(monitoring NS)를 설치한다. 멱등. 차트: alloy 1.16.0, kube-state-metrics 9.1.1.
set -euo pipefail
C="${1:?usage: $0 <dev|prod>}"; case "$C" in dev|prod) ;; *) echo "dev|prod"; exit 2;; esac
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
export KUBECONFIG="$ROOT/infra/cluster/kubeconfig/$C.yaml"
W="$ROOT/observability/workload"
kubectl apply -f "$W/namespace.yaml"
# Redis exporter 용 비밀번호: data/redis-auth 를 monitoring 으로 복사 (Git 에 없음, 값은 출력하지 않는다)
kubectl -n data get secret redis-auth -o jsonpath='{.data.password}' | base64 -d \
  | kubectl -n monitoring create secret generic redis-auth-exporter --from-file=password=/dev/stdin \
      --dry-run=client -o yaml | kubectl apply -f - >/dev/null
helm upgrade --install kube-state-metrics prometheus-community/kube-state-metrics --version 9.1.1 \
  -n monitoring -f "$W/ksm-values.yaml" --wait --timeout 5m
helm upgrade --install alloy-metrics grafana/alloy --version 1.16.0 -n monitoring \
  -f "$W/alloy-common-values.yaml" -f "$W/alloy-metrics-values.yaml" \
  --set-string "alloy.extraEnv[0].value=$C" --set-file "alloy.configMap.content=$W/alloy-metrics.alloy" --wait --timeout 5m
helm upgrade --install alloy-logs grafana/alloy --version 1.16.0 -n monitoring \
  -f "$W/alloy-common-values.yaml" -f "$W/alloy-logs-values.yaml" \
  --set-string "alloy.extraEnv[0].value=$C" --set-file "alloy.configMap.content=$W/alloy-logs.alloy" --wait --timeout 5m
