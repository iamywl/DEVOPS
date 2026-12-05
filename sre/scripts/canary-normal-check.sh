#!/usr/bin/env bash
# 정상 카나리 배포(롤백 없음)를 N 회 연속 실행해 오탐 abort 가 없는지 확인한다 (TS-073 분석 변경 검증).
#   CONFIRM_CHAOS=yes canary-normal-check.sh [--cluster prod] [--runs 3] [--out DIR] [--timeout-s 300]
# 트리거 = Deployment 템플릿 어노테이션 drill.ticketing/revision 값 변경(무해). 1회라도 abort/Degraded 면 즉시 중단(exit 1).
# 각 회차: 롤아웃 상태 1s 폴링(state.tsv), AnalysisRun/잡 파드(생성~완료 시각)/로그(elapsed_s, p95) 수집.
. "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
RUNS=3; OUT=""; TIMEOUT_S=300
while [ $# -gt 0 ]; do case "$1" in
  --cluster) CLUSTER="$2"; KUBECONFIG_FILE="$REPO_ROOT/infra/cluster/kubeconfig/$CLUSTER.yaml"; shift 2 ;;
  --runs) RUNS="$2"; shift 2 ;; --out) OUT="$2"; shift 2 ;; --timeout-s) TIMEOUT_S="$2"; shift 2 ;; *) die "unknown $1" ;; esac; done
confirm_chaos || { echo "(계획만: $RUNS 회 정상 카나리. CONFIRM_CHAOS=yes 로 실행)"; exit 0; }
need kubectl jq
[ -n "$OUT" ] || OUT="$SRE_ROOT/reports/raw/$(iso_now)-canary-normal"; mkdir -p "$OUT"
for n in $(seq 1 "$RUNS"); do
  D="$OUT/normal$n"; mkdir -p "$D"; TAG="normal$n-$(iso_now)"
  J=$(kc -n ticketing get rollout catalog-search-service -o json); [ "$(echo "$J" | jq -r .status.phase)" = Healthy ] || die "시작 전 Healthy 아님"
  kc -n ticketing get analysisrun -o name > "$D/ar-before.txt"
  T=$(now_ms); echo "trigger_ms=$T tag=$TAG" > "$D/meta.txt"
  kc -n ticketing patch deployment catalog-search-service --type=json -p "[{\"op\":\"add\",\"path\":\"/spec/template/metadata/annotations/drill.ticketing~1revision\",\"value\":\"$TAG\"}]" >/dev/null || die patch
  RES=timeout; sleep 3
  while [ $(( $(now_ms) - T )) -lt $((TIMEOUT_S*1000)) ]; do
    J=$(kc -n ticketing get rollout catalog-search-service -o json)
    PH=$(echo "$J" | jq -r .status.phase); AB=$(echo "$J" | jq -r '.status.abort // false'); ST=$(echo "$J" | jq -r '.status.currentStepIndex // ""'); CUR=$(echo "$J" | jq -r .status.currentPodHash); SR=$(echo "$J" | jq -r .status.stableRS)
    AN=$(kc -n ticketing get analysisrun -o json | jq -r --arg h "$CUR" '[.items[]|select(.metadata.name|startswith("catalog-search-service-"+$h+"-"))]|sort_by(.metadata.creationTimestamp)|last|.status.phase // ""')
    printf '%s\t%s\t%s\t%s\t%s\t%s\n' "$(now_ms)" "$PH" "$AB" "$ST" "$AN" "$([ "$CUR" = "$SR" ] && echo stable=cur || echo canary)" >> "$D/state.tsv"
    [ "$AB" = true ] && { RES=ABORT; break; }
    [ "$PH" = Degraded ] && { RES=DEGRADED; break; }
    [ "$PH" = Healthy ] && [ "$CUR" = "$SR" ] && { RES=HEALTHY; break; }
    sleep 1
  done
  TE=$(now_ms); echo "end_ms=$TE result=$RES duration_s=$(( (TE-T)/1000 ))" >> "$D/meta.txt"
  CUR=$(kc -n ticketing get rollout catalog-search-service -o jsonpath='{.status.currentPodHash}')
  kc -n ticketing get analysisrun -o json | jq --arg h "$CUR" '[.items[]|select(.metadata.name|startswith("catalog-search-service-"+$h+"-"))]' > "$D/analysisruns.json"
  kc -n ticketing get pods -l app.kubernetes.io/name=catalog-canary-probe -o json | jq -r '.items[]|[.metadata.name,.metadata.creationTimestamp,(.status.startTime//""),(.status.containerStatuses[0].state.terminated.startedAt//""),(.status.containerStatuses[0].state.terminated.finishedAt//""),.status.phase]|@tsv' > "$D/probe-pods.tsv"
  kc -n ticketing logs -l app.kubernetes.io/name=catalog-canary-probe --tail=3 --prefix --ignore-errors > "$D/probe-logs.txt" 2>&1
  kc -n ticketing get analysisrun -o json | jq -r --arg h "$CUR" '.items[]|select(.metadata.name|startswith("catalog-search-service-"+$h+"-"))|.metadata.name as $n|.status.metricResults[]?|.measurements[]?|[$n,.phase,.startedAt,.finishedAt,(.metadata.["job-name"]//"")]|@tsv' > "$D/measurements.tsv" 2>/dev/null
  echo "normal$n: $RES ($(( (TE-T)/1000 ))s)"
  [ "$RES" = HEALTHY ] || { echo "중단: $RES"; exit 1; }
  sleep 5
done
