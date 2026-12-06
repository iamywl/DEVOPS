#!/usr/bin/env bash
# Usage: watch-pod-memory.sh <namespace> <pod> <interval-sec> <count>  — platform 클러스터 파드의 메모리/재시작/마지막 종료 사유를 주기적으로 기록
export KUBECONFIG="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)/infra/cluster/kubeconfig/platform.yaml"
NS="$1"; POD="$2"; IV="$3"; N="$4"
echo "time_utc,top(cpu/mem),restarts,ready,lastTerminated"
for i in $(seq 1 "$N"); do
  top=$(kubectl -n "$NS" top pod "$POD" --no-headers 2>/dev/null | awk '{print $2"/"$3}')
  st=$(kubectl -n "$NS" get pod "$POD" -o jsonpath='{.status.containerStatuses[0].restartCount},{.status.containerStatuses[0].ready},{.status.containerStatuses[0].lastState.terminated.reason}' 2>/dev/null)
  echo "$(date -u +%T),${top:-n/a},$st"; sleep "$IV"
done
