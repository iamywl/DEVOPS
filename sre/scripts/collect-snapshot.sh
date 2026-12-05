#!/usr/bin/env bash
# 측정 중 관측 스냅샷 수집기 (읽기 전용: kubectl top/get, API 서버 pod proxy 로 actuator 메트릭 GET).
# 사용: collect-snapshot.sh --out DIR [--interval 15] [--jvm] [--duration S | --stop-file FILE] [--cluster prod|dev]
#   --stop-file: 이 파일이 생기면 종료(run-load.sh 가 사용).  --duration: S 초 후 종료.  둘 다 없으면 1회만 수집.
# 산출(모두 TSV, 첫 열 = 호스트 epoch ms):
#   top-nodes.tsv   epoch node cpu(m) cpu% mem(Mi) mem%
#   top-pods.tsv    epoch ns pod cpu(m) mem(Mi)                     (ticketing, data, loadgen — loadgen 은 분산 부하 발생기 파드의 CPU/메모리)
#   hpa.tsv         epoch name current desired min max cpuNow%      (HPA 연쇄 확장 판정)
#   pdb.tsv         epoch name currentHealthy desiredHealthy disruptionsAllowed expectedPods
#   pods.tsv        epoch ns pod phase ready restarts lastTerminatedReason   (OOMKilled/재시작 감시)
#   gateway-cb.tsv  epoch pod route cb_open(1/0) failed_buffered not_permitted_total bulkhead_available   (G1: 서킷브레이커·bulkhead)
#   server-req.tsv  epoch app pod http_server_requests_count(actuator 제외 합)   (서버측 요청 수 — k6 가 센 값과 대조)
#   jvm.tsv         (--jvm) epoch app pod heap_used_B gc_pause_count gc_pause_sum_s hikari_active hikari_pending hikari_max
# shellcheck source=lib.sh
. "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

OUT=""; INTERVAL=15; JVM=0; DURATION=""; STOPFILE=""
while [ $# -gt 0 ]; do
  case "$1" in
    --out) OUT="$2"; shift 2 ;;
    --interval) INTERVAL="$2"; shift 2 ;;
    --jvm) JVM=1; shift ;;
    --duration) DURATION="$2"; shift 2 ;;
    --stop-file) STOPFILE="$2"; shift 2 ;;
    --cluster) CLUSTER="$2"; KUBECONFIG_FILE="$REPO_ROOT/infra/cluster/kubeconfig/$CLUSTER.yaml"; shift 2 ;;
    -h|--help) sed -n 2,20p "$0"; exit 0 ;;
    *) die "unknown option $1" ;;
  esac
done
[ -n "$OUT" ] || die "--out DIR 필요"
need kubectl jq awk python3
mkdir -p "$OUT"

tick() {
  local t; t=$(now_ms)
  kc top nodes --no-headers 2>/dev/null | awk -v t="$t" '{gsub(/m|%|Mi/,"",$2); gsub(/%/,"",$3); printf "%s\t%s\t%s\t%s\t%s\t%s\n", t,$1,$2,$3,$4,$5}' >> "$OUT/top-nodes.tsv"
  for ns in ticketing data loadgen; do
    kc -n "$ns" top pods --no-headers 2>/dev/null | awk -v t="$t" -v ns="$ns" '{gsub(/m/,"",$2); gsub(/Mi/,"",$3); printf "%s\t%s\t%s\t%s\t%s\n", t,ns,$1,$2,$3}' >> "$OUT/top-pods.tsv"
  done
  kc -n ticketing get hpa -o json 2>/dev/null | jq -r --arg t "$t" '.items[] | [$t, .metadata.name, (.status.currentReplicas//0), (.status.desiredReplicas//0), .spec.minReplicas, .spec.maxReplicas, (.status.currentMetrics[0].resource.current.averageUtilization // "")] | @tsv' >> "$OUT/hpa.tsv"
  kc -n ticketing get pdb -o json 2>/dev/null | jq -r --arg t "$t" '.items[] | [$t, .metadata.name, .status.currentHealthy, .status.desiredHealthy, .status.disruptionsAllowed, .status.expectedPods] | @tsv' >> "$OUT/pdb.tsv"
  for ns in ticketing data; do
    kc -n "$ns" get pods -o json 2>/dev/null | jq -r --arg t "$t" --arg ns "$ns" '.items[] | [$t, $ns, .metadata.name, .status.phase, (((.status.containerStatuses//[])|map(select(.ready))|length|tostring) + "/" + ((.status.containerStatuses//[])|length|tostring)), ((.status.containerStatuses//[])|map(.restartCount)|add//0), ((.status.containerStatuses//[])|map(.lastState.terminated.reason // empty)|join(","))] | @tsv' >> "$OUT/pods.tsv"
  done
  local pod
  for pod in $(app_pods edge-gateway); do
    pod_metrics "$pod" 9090 | awk -v t="$t" -v p="$pod" '
      function nm(s,   a) { match(s, /name="[a-z]+"/); return substr(s, RSTART+6, RLENGTH-7) }
      /^resilience4j_circuitbreaker_state\{.*state="open"\}/ { open[nm($0)] = $NF }
      /^resilience4j_circuitbreaker_buffered_calls\{.*kind="failed"/ { failed[nm($0)] = $NF }
      /^resilience4j_circuitbreaker_not_permitted_calls_total/ { np[nm($0)] = $NF }
      /^resilience4j_bulkhead_available_concurrent_calls/ { bh[nm($0)] = $NF }
      END { for (n in open) printf "%s\t%s\t%s\t%s\t%s\t%s\t%s\n", t, p, n, open[n], failed[n], np[n], bh[n] }' >> "$OUT/gateway-cb.tsv"
  done
  local app port
  for app in edge-gateway queue-service catalog-search-service inventory-lock-service order-payment-service settlement-ledger-service notification-audit-worker; do
    port=$(mgmt_port "$app")
    for pod in $(app_pods "$app"); do
      local m; m=$(pod_metrics "$pod" "$port")
      printf '%s' "$m" | awk -v t="$t" -v a="$app" -v p="$pod" '/^http_server_requests_seconds_count/ && $0 !~ /uri="\/actuator/ {s+=$NF} END{printf "%s\t%s\t%s\t%.0f\n", t,a,p,s}' >> "$OUT/server-req.tsv"
      if [ "$JVM" = 1 ]; then
        printf '%s' "$m" | awk -v t="$t" -v a="$app" -v p="$pod" '
          /^jvm_memory_used_bytes\{.*area="heap"/ { heap += $NF }
          /^jvm_gc_pause_seconds_count/ { gc_n += $NF }
          /^jvm_gc_pause_seconds_sum/ { gc_s += $NF }
          /^hikaricp_connections_active/ { h_a += $NF }
          /^hikaricp_connections_pending/ { h_p += $NF }
          /^hikaricp_connections_max/ { h_m += $NF }
          END { printf "%s\t%s\t%s\t%.0f\t%.0f\t%.3f\t%.0f\t%.0f\t%.0f\n", t,a,p,heap,gc_n,gc_s,h_a,h_p,h_m }' >> "$OUT/jvm.tsv"
      fi
    done
  done
}

START=$(date +%s)
if [ -z "$DURATION" ] && [ -z "$STOPFILE" ]; then tick; exit 0; fi
while :; do
  tick || true
  [ -n "$STOPFILE" ] && [ -e "$STOPFILE" ] && break
  [ -n "$DURATION" ] && [ $(( $(date +%s) - START )) -ge "$DURATION" ] && break
  sleep "$INTERVAL"
done
tick || true
kc -n ticketing get events --sort-by=.lastTimestamp > "$OUT/events-ticketing.txt" 2>/dev/null
kc -n data get events --sort-by=.lastTimestamp > "$OUT/events-data.txt" 2>/dev/null
