#!/usr/bin/env bash
# platform 클러스터에 관측 스택을 설치한다 (멱등: helm upgrade --install). 차트 버전은 모두 고정.
#   monitoring   : kube-prometheus-stack 94.4.2, loki 7.7.0
#   observability: tempo 1.24.4, opentelemetry-collector 0.184.1, scouter (observability/scouter/)
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
export KUBECONFIG="$ROOT/infra/cluster/kubeconfig/platform.yaml"
V="$ROOT/observability/platform"
kubectl apply -f "$V/namespaces.yaml"
# Grafana admin 비밀번호: 무작위 생성, 클러스터 Secret 에만 존재 (Git/로그에 남기지 않는다). 조회: observability/README.md
if ! kubectl -n monitoring get secret grafana-admin >/dev/null 2>&1; then
  kubectl -n monitoring create secret generic grafana-admin \
    --from-literal=admin-user=admin --from-literal=admin-password="$(openssl rand -base64 18 | tr -d '/+=')"
fi
helm upgrade --install kube-prometheus-stack prometheus-community/kube-prometheus-stack --version 94.4.2 \
  -n monitoring -f "$V/kps-values.yaml" --wait --timeout 10m
helm upgrade --install loki grafana/loki --version 7.7.0 -n monitoring -f "$V/loki-values.yaml" --wait --timeout 10m
kubectl apply -f "$V/nodeports.yaml"
helm upgrade --install tempo grafana/tempo --version 1.24.4 -n observability -f "$V/tempo-values.yaml" --wait --timeout 10m
helm upgrade --install otel-collector open-telemetry/opentelemetry-collector --version 0.184.1 \
  -n observability -f "$V/otel-collector-values.yaml" --wait --timeout 10m
