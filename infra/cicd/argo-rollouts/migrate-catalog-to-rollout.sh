#!/usr/bin/env bash
# prod 의 catalog-search-service 를 Deployment -> Rollout(workloadRef) 으로 무중단 전환한다.
# 순서가 핵심: (1) Rollout/Service/AnalysisTemplate 만 먼저 apply  (2) Rollout Healthy 대기(컨트롤러가 Deployment 를 0 으로)
#              (3) 전체 overlay apply (Deployment replicas 0 + HPA 대상 Rollout 으로).
# 이미 전환된 상태에서 재실행해도 안전(멱등).
set -euo pipefail
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
export KUBECONFIG="${KUBECONFIG:-$REPO_ROOT/infra/cluster/kubeconfig/prod.yaml}"
echo "== $(date '+%F %T') [1/3] Rollout + canary/stable Service + AnalysisTemplate apply"
kubectl kustomize "$REPO_ROOT/infra/k8s/overlays/prod" \
  | python3 -c '
import sys, yaml
docs = [d for d in yaml.safe_load_all(sys.stdin) if d]
keep = [d for d in docs if d["kind"] in ("Rollout", "AnalysisTemplate") or (d["kind"] == "Service" and d["metadata"]["name"].startswith("catalog-search-service-"))]
print(yaml.safe_dump_all(keep))' | kubectl apply -f -
echo "== $(date '+%F %T') [2/3] Rollout Healthy 대기 (파드 3개 기동, 이후 Deployment 가 0 으로)"
kubectl argo rollouts status catalog-search-service -n ticketing --timeout 300s
for i in $(seq 1 30); do
  r=$(kubectl -n ticketing get deploy catalog-search-service -o 'jsonpath={.spec.replicas}')
  [ "$r" = "0" ] && break; sleep 2
done
echo "Deployment catalog-search-service spec.replicas=$r (기대: 0)"
echo "== $(date '+%F %T') [3/3] 전체 overlay apply"
kubectl apply -k "$REPO_ROOT/infra/k8s/overlays/prod"
kubectl -n ticketing get rollout,deploy,hpa,svc | grep -E "NAME|catalog"
