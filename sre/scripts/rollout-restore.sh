#!/usr/bin/env bash
# catalog-search-service Rollout 을 "드릴 이전(Git/overlay)" 상태로 되돌린다 — 중단(abort)·Degraded 도 처리 (TS-106).
#   rollout-restore.sh [--cluster prod] [--out DIR] [--dry-run] [--timeout-s 180]
# 분기:
#   Healthy              -> drill.py restore (어노테이션 제거 + kubectl apply -k overlays/prod; 카나리 없이 새 리비전이 stable)
#   Degraded/abort/기타  -> drill.py 는 "Healthy 가 아님" 으로 거부하므로 수동 절차와 동일하게
#                           Deployment 템플릿의 drill.ticketing/revision 어노테이션을 제거(kubectl patch) -> Rollout 이 옛 stable
#                           템플릿과 같아져 Healthy 로 복귀하는 것을 대기. (sre/reports/e2-canary-delay/*/manual-restore.txt 와 같은 결과)
#   --dry-run            상태만 읽고 "무엇을 할지" 출력(클러스터 변경 없음). 읽기 조회는 항상 수행.
# shellcheck source=lib.sh
. "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
OUT=""; DRY=0; TIMEOUT_S=180
while [ $# -gt 0 ]; do
  case "$1" in
    --cluster) CLUSTER="$2"; KUBECONFIG_FILE="$REPO_ROOT/infra/cluster/kubeconfig/$CLUSTER.yaml"; shift 2 ;;
    --out) OUT="$2"; shift 2 ;; --dry-run) DRY=1; shift ;; --timeout-s) TIMEOUT_S="$2"; shift 2 ;;
    *) die "unknown option $1" ;;
  esac
done
need kubectl jq python3
ANN='drill.ticketing/revision'
ro() { kc -n ticketing get rollout catalog-search-service -o json; }
J=$(ro) || die "rollout 조회 실패"
PHASE=$(echo "$J" | jq -r '.status.phase // ""'); ABORT=$(echo "$J" | jq -r '.status.abort // false'); MSG=$(echo "$J" | jq -r '.status.message // ""')
HAS=$(kc -n ticketing get deployment catalog-search-service -o json | jq -r --arg a "$ANN" '(.spec.template.metadata.annotations // {}) | has($a)')
log "상태: rollout phase=$PHASE abort=$ABORT / 템플릿 $ANN 어노테이션=$HAS / message=$MSG"
if [ "$PHASE" = Healthy ] && [ "$ABORT" != true ]; then
  ACTION="drill.py restore (Healthy 경로)"
else
  ACTION="어노테이션 제거 patch 후 Healthy 대기 (abort/Degraded 경로)"
fi
log "계획: $ACTION"
[ "$DRY" = 1 ] && { echo "(dry-run — 클러스터 변경 없음)"; exit 0; }
if [ "$PHASE" = Healthy ] && [ "$ABORT" != true ]; then
  python3 "$REPO_ROOT/infra/cicd/argo-rollouts/drill.py" restore "restore-$(iso_now)" "${OUT:-$SRE_ROOT/reports/raw/restore-$(iso_now)}"; exit $?
fi
if [ "$HAS" = true ]; then
  log "patch: Deployment 템플릿에서 $ANN 제거"
  kc -n ticketing patch deployment catalog-search-service --type=json -p '[{"op":"remove","path":"/spec/template/metadata/annotations/drill.ticketing~1revision"}]' || die "patch 실패"
else
  log "어노테이션이 이미 없음 — patch 생략(원인은 다른 변경일 수 있음: Rollout message 확인)"
fi
t0=$(date +%s); while [ $(( $(date +%s) - t0 )) -lt "$TIMEOUT_S" ]; do
  J=$(ro); PHASE=$(echo "$J" | jq -r '.status.phase // ""'); ABORT=$(echo "$J" | jq -r '.status.abort // false')
  if [ "$PHASE" = Healthy ] && [ "$ABORT" != true ]; then log "복구 완료: Rollout Healthy ($(( $(date +%s) - t0 ))s)"; exit 0; fi
  sleep 2
done
log "FAIL: ${TIMEOUT_S}s 안에 Healthy 가 되지 않음 (phase=$PHASE abort=$ABORT)"; exit 1
