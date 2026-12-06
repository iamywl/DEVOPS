#!/usr/bin/env bash
# Usage: apply-data.sh <dev|prod> [--rollback]
# data NS CiliumNetworkPolicy 를 순서대로 적용한다: allow 정책 -> 클러스터별 extra -> (마지막) default-deny-data.
# 적용 후 verify.sh · smoke.sh 를 실행하고, 하나라도 실패하면 default-deny 부터 거꾸로 즉시 삭제(롤백)한다. 오류는 숨기지 않는다.
set -uo pipefail
C="${1:?usage: apply-data.sh <dev|prod> [--rollback]}"; MODE="${2:-}"
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"; ROOT="$(cd "$DIR/../../.." && pwd)"
export KUBECONFIG="$ROOT/infra/cluster/kubeconfig/$C.yaml"
rollback() { echo "== ROLLBACK ($C)"; kubectl delete -f "$DIR/00-default-deny-data.yaml" --ignore-not-found; kubectl delete -f "$DIR/$C" --ignore-not-found; for f in "$DIR"/[1-3]*.yaml; do kubectl delete -f "$f" --ignore-not-found; done; }
[ "$MODE" = "--rollback" ] && { rollback; exit 0; }
for f in "$DIR"/[1-3]*.yaml; do kubectl apply -f "$f" || { rollback; exit 1; }; done
kubectl apply -f "$DIR/$C" || { rollback; exit 1; }
kubectl apply -f "$DIR/00-default-deny-data.yaml" || { rollback; exit 1; }
echo "== policies applied; waiting 20s for datapath"; sleep 20
fail=0
"$ROOT/infra/data-ha/scripts/verify.sh" "$C" || fail=1
"$ROOT/infra/k8s/scripts/smoke.sh" "$C" || fail=1
if [ "$fail" -ne 0 ]; then echo "== verify/smoke FAILED -> rollback"; rollback; exit 1; fi
echo "== OK ($C)"
