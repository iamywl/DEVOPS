#!/usr/bin/env bash
# Usage: mem-guard.sh <cluster> <namespace> <job> [pct=85] [stop-file]
# 부하 시험 중 워커 노드 메모리가 pct 이상이 되면 부하 Job 을 지운다(TS-143). Job 이 끝나거나 stop-file 이 생기면 종료.
# 종료 코드 3 = 기준을 넘어 중단했다.
set -uo pipefail
C="${1:?cluster}"; NS="${2:?namespace}"; JOB="${3:?job}"; PCT="${4:-85}"; STOP="${5:-}"
K="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)/infra/cluster/kubeconfig/$C.yaml"
kc() { kubectl --request-timeout=15s --kubeconfig "$K" "$@"; }
while :; do
  [ -n "$STOP" ] && [ -e "$STOP" ] && exit 0
  hot="$(kc top nodes --no-headers 2>/dev/null | awk -v p="$PCT" '$1 !~ /-cp/ && $5+0 >= p {print $1"="$5}' | paste -sd' ' -)"
  if [ -n "$hot" ]; then
    echo "$(date '+%F %T') ABORT: 워커 메모리 $hot (기준 ${PCT}%) -> job/$JOB 삭제"
    kc -n "$NS" delete job "$JOB" --ignore-not-found --wait=false; exit 3
  fi
  sleep 10
done
