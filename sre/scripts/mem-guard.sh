#!/usr/bin/env bash
# Usage: mem-guard.sh <cluster> <namespace> <job> [pct=85] [stop-file]
# 부하 시험 중 워커 노드 메모리가 pct 이상이 되면 부하 Job 을 지운다(TS-143). stop-file 이 생기면 종료한다(loadgen.sh 가 시험이 끝나면 만든다).
# 메모리를 읽지 못하는 상태가 MEM_BLIND_MAX(기본 3)번 이어져도 지운다. TS-143 에서는 메모리가 바닥난 동안 kubectl top 이 멈췄다.
# 지우지 못하면 지워지거나 stop-file 이 생길 때까지 계속 시도한다. Job 이 이미 없으면 끝낸다.
# 종료 코드 3 = 중단했다.
set -uo pipefail
C="${1:?cluster}"; NS="${2:?namespace}"; JOB="${3:?job}"; PCT="${4:-85}"; STOP="${5:-}"
BLIND_MAX="${MEM_BLIND_MAX:-3}"; EVERY="${MEM_INTERVAL:-10}"; blind=0
K="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)/infra/cluster/kubeconfig/$C.yaml"
kc() { kubectl --request-timeout=15s --kubeconfig "$K" "$@"; }
abort() {
  echo "$(date '+%F %T') ABORT: $1 -> job/$JOB 삭제"
  until kc -n "$NS" delete job "$JOB" --ignore-not-found --wait=false; do
    [ -n "$STOP" ] && [ -e "$STOP" ] && exit 3
    echo "$(date '+%F %T') ABORT: job/$JOB 을 지우지 못했다. 다시 시도한다"; sleep "${MEM_RETRY:-5}"
  done
  exit 3
}
while :; do
  [ -n "$STOP" ] && [ -e "$STOP" ] && exit 0
  case "$(kc -n "$NS" get job "$JOB" -o name 2>&1)" in
    *NotFound*) echo "$(date '+%F %T') job/$JOB 이 없다. 감시를 끝낸다"; exit 0 ;;
  esac
  # 워커 한 대라도 값이 숫자%가 아니면(<unknown> 등) 못 읽은 것으로 본다.
  out="$(kc top nodes --no-headers 2>/dev/null | awk '$1 !~ /-cp/')"
  if [ -z "$out" ] || printf '%s\n' "$out" | awk '$5 !~ /^[0-9]+%$/ {bad=1} END {exit !bad}'; then
    blind=$((blind + 1))
    echo "$(date '+%F %T') WARN: 노드 메모리를 읽지 못했다 ($blind/$BLIND_MAX)"
    [ "$blind" -ge "$BLIND_MAX" ] && abort "노드 메모리를 연속 ${blind}번 읽지 못함"
  else
    blind=0
    hot="$(printf '%s\n' "$out" | awk -v p="$PCT" '$5+0 >= p {print $1"="$5}' | paste -sd' ' -)"
    [ -n "$hot" ] && abort "워커 메모리 $hot (기준 ${PCT}%)"
  fi
  sleep "$EVERY"
done
