#!/usr/bin/env bash
# 02 선착순(기본 500 VU / 재고 1,000)을 run-load 로 돌리고, 전후 메트릭(Hikari 타임아웃·재고 확정 거절·서킷)과
# DB 연결 한도 오류(로그)를 함께 저장한다.   CONFIRM_LOAD=yes load02-measure.sh <출력디렉토리> [run-load 옵션...]
# shellcheck source=lib.sh
. "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
OUT="${1:?out dir}"; shift || true
confirm_load || die "CONFIRM_LOAD=yes 필요"
mkdir -p "$OUT"
msnap() {
  for app in inventory-lock-service order-payment-service; do
    for p in $(app_pods "$app"); do
      echo "## $p"; pod_metrics "$p" 8081 | grep -E '^(inventory_|order_|hikaricp_connections_(timeout_total|max|active|pending|acquire_seconds_max)|resilience4j_circuitbreaker_(state|calls_seconds_count))' | grep -v '^#'
    done
  done > "$OUT/metrics-$1.txt"
}
msnap before
SINCE=$(date -u '+%Y-%m-%dT%H:%M:%SZ'); echo "since=$SINCE" > "$OUT/target.txt"
kc -n ticketing get hpa -o wide > "$OUT/hpa-before.txt"
# pg_stat_activity 표본(3s): 롤·상태·대기 이벤트별 연결 수 — Hikari 가 무엇을 기다리는지 보려는 진단
( while [ ! -e "$OUT/.stop" ]; do t=$(now_ms); psql_db postgres "select usename||'|'||coalesce(state,'-')||'|'||coalesce(wait_event_type,'-')||'/'||coalesce(wait_event,'-')||'|'||count(*) from pg_stat_activity where usename like '%_app' group by usename,state,wait_event_type,wait_event order by 1" | sed "s/^/$t|/" >> "$OUT/pgactivity.txt"; sleep 3; done ) &
PGS=$!
"$SRE_ROOT/scripts/run-load.sh" 02 --allow-preflight-fail "$@" > "$OUT/run-load.log" 2>&1 &
RL=$!
if [ "${THREAD_DUMP_AT:-0}" -gt 0 ]; then
  # 진단: k6 시작 +N초에 재고 서비스 파드 1개에 SIGQUIT(스레드 덤프는 stdout=파드 로그로 나온다. 종료되지 않음)
  i=0; while ! grep -q 'k6 start' "$OUT/run-load.log" 2>/dev/null; do sleep 0.2; i=$((i+1)); [ $i -gt 900 ] && break; done
  sleep "$THREAD_DUMP_AT"
  TDP=$(app_pods "${THREAD_DUMP_APP:-inventory-lock-service}" | awk '{print $1}'); echo "threaddump_pod=$TDP at=$(now_ms)" >> "$OUT/target.txt"
  kc -n ticketing exec "$TDP" -- kill -3 1 2>>"$OUT/threaddump-err.txt"
  sleep 3; kc -n ticketing logs "$TDP" --since=20s > "$OUT/threaddump-1.log" 2>&1
fi
wait $RL; echo "run_load_rc=$?" >> "$OUT/target.txt"
touch "$OUT/.stop"; kill $PGS 2>/dev/null
sleep 5
msnap after
kc -n ticketing get hpa -o wide > "$OUT/hpa-after.txt"; kc -n ticketing get pods -o wide > "$OUT/pods-ticketing-after.txt"; kc -n data get pods -o wide > "$OUT/pods-data-after.txt"
for p in $(kc -n data get pods -l cnpg.io/cluster=pg-main -o name); do echo "## $p"; kc -n data logs "$p" -c postgres --since-time="$SINCE" 2>/dev/null | grep -ciE 'too many connections|remaining connection slots' ; done > "$OUT/pg-toomany-count.txt"
for app in inventory-lock-service order-payment-service; do for p in $(app_pods "$app"); do echo "## $p"; kc -n ticketing logs "$p" --since-time="$SINCE" 2>/dev/null | grep -ciE 'too many connections|Connection is not available'; done; done > "$OUT/app-conn-errors-count.txt"
RAWDIR=$(grep -o 'raw/[0-9T]*-02' "$OUT/run-load.log" | tail -1); echo "raw_dir=$RAWDIR" >> "$OUT/target.txt"
[ -n "$RAWDIR" ] && cp -R "$SRE_ROOT/reports/$RAWDIR"/. "$OUT/" 2>/dev/null
cat "$OUT/target.txt"
