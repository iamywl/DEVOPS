#!/usr/bin/env bash
# PDB 가용성 검증 (03-hpa-cascade 와 짝): Eviction API 는 PDB 를 지키고, pod-kill(Chaos Mesh)은 지키지 않는다는 차이를 실측한다.
#   pdb-check.sh <앱 이름> [--plan]       예: pdb-check.sh order-payment-service
#   CONFIRM_CHAOS=yes pdb-check.sh <앱>   실제 실행 — 파드 2개에 연속으로 Eviction 을 요청한다(첫 요청은 성공해 파드 1개가 교체되고, 두 번째는 PDB 때문에 거절(429)되어야 한다)
# 기대(가설): minAvailable 2 / replicas 3 -> disruptionsAllowed 1 -> 1번째 201(허용), 즉시 2번째 429(거절). 교체 파드가 Ready 가 되면 다시 허용.
# 판정은 출력된 HTTP 결과 그대로 보고한다(기대와 다르면 다른 대로).
# shellcheck source=lib.sh
. "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
APP="${1:-}"; MODE="${2:-}"; [ -n "$APP" ] || die "usage: $0 <app> [--plan]"
need kubectl jq
echo "== PDB 현황(읽기)"; kc -n ticketing get pdb "$APP" -o 'jsonpath={.metadata.name} minAvailable={.spec.minAvailable} currentHealthy={.status.currentHealthy} disruptionsAllowed={.status.disruptionsAllowed}{"\n"}'
PODS=$(kc -n ticketing get pods -l "app.kubernetes.io/name=$APP" -o 'jsonpath={.items[*].metadata.name}'); set -- $PODS
echo "파드: $PODS"
if [ "$MODE" = "--plan" ] || ! confirm_chaos; then echo "(계획만 — 실행하려면 CONFIRM_CHAOS=yes)"; exit 0; fi
evict() { printf '{"apiVersion":"policy/v1","kind":"Eviction","metadata":{"name":"%s","namespace":"ticketing"}}' "$1" | kc create --raw "/api/v1/namespaces/ticketing/pods/$1/eviction" -f - 2>&1 | tr '\n' ' ' | cut -c1-300; }
T1=$(now_ms); R1=$(evict "$1"); T2=$(now_ms); R2=$(evict "$2"); T3=$(now_ms)
echo "eviction #1 ($1) @${T1}: $R1"
echo "eviction #2 ($2) @${T2}: $R2   (요청 간격 $((T3 - T2))ms 이내 연속)"
kc -n ticketing get pdb "$APP" -o 'jsonpath=직후 disruptionsAllowed={.status.disruptionsAllowed} currentHealthy={.status.currentHealthy}{"\n"}'
