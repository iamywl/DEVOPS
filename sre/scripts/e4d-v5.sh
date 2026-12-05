#!/usr/bin/env bash
# E4d v5 (0.2.5): e4d-run.sh 를 감싸 (a) 종료 직후 (b) hold 만료+sweeper 뒤 (c) raise 가능 시점 3번 verify 하고
# 재고 서비스 메트릭(raise/clamp/deadlock_retry/master_switch)·로그·PG deadlocks 전후를 저장한다.
#   CONFIRM_LOAD=yes CONFIRM_CHAOS=yes e4d-v5.sh <outdir>
. "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
OUT="${1:?out}"; mkdir -p "$OUT"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
invm() { for p in $(app_pods inventory-lock-service); do echo "## $p"; pod_metrics "$p" 8081 | grep -E '^(inventory_stock_rebuilt_total|inventory_redis_master_switch_total|inventory_confirm_deadlock_retry_total)'; done; }
invlogs() { for p in $(app_pods inventory-lock-service); do echo "## $p"; kc -n ticketing logs "$p" --since-time="$(cat "$OUT/since.txt")" 2>/dev/null | grep -E 'raised|clamp|lowered|Redis master switched|already sold in PostgreSQL|deadlock|rebuil' ; done; }
pgdl() { psql_db postgres "select datname||'='||deadlocks from pg_stat_database where datname in ('inventory','orders','ledger') order by 1" | tr '\n' ' '; }
stg() { echo "$(date '+%T') $*" | tee -a "$OUT/stages.txt"; }
echo "before $(pgdl)" > "$OUT/pg-deadlocks.txt"
date -u '+%Y-%m-%dT%H:%M:%SZ' > "$OUT/since.txt"
invm > "$OUT/inv-metrics-before.txt"
rm -f "$OUT/.rs-stop"
"$HERE/e4d-redis-sampler.sh" "$OUT/redis-stock-samples.tsv" "$OUT/.rs-stop" &
SMP=$!
"$HERE/e4d-run.sh" "$OUT" > "$OUT/e4d-run.out" 2>&1; echo "e4d_rc=$?" >> "$OUT/e4d-run.out"
stg "e4d-run done"; END_MS=$(now_ms)
EV=$(jq -r .event "$OUT/manifest.json"); echo "event=$EV" > "$OUT/post.txt"
invm > "$OUT/inv-metrics-a.txt"; invlogs > "$OUT/inv-logs-a.txt"; echo "a $(pgdl)" >> "$OUT/pg-deadlocks.txt"
vf() { "$HERE/verify-invariants.sh" --event "$EV" --sku VIP --initial 600 --baseline "$OUT/baseline.kv" --allow-dlq > "$OUT/$1" 2>&1; echo "rc=$?" >> "$OUT/$1"; }
stg "verify (a) 종료 직후"; vf verify-a-immediate.txt
# (b) hold TTL 300s + sweeper: 종료 후 >= 330s
while [ $(( $(now_ms) - END_MS )) -lt 330000 ]; do sleep 5; done
stg "verify (b) hold 만료·sweeper 이후"; vf verify-b-post-expiry.txt
invm > "$OUT/inv-metrics-b.txt"; invlogs > "$OUT/inv-logs-b.txt"; echo "b $(pgdl)" >> "$OUT/pg-deadlocks.txt"
# (c) 그 뒤 60s+ (watchdog 30s 주기, raise 는 2회 연속 관측)
sleep 75
stg "verify (c) raise 가능 시점"; vf verify-c-post-raise.txt
invm > "$OUT/inv-metrics-c.txt"; invlogs > "$OUT/inv-logs-c.txt"; echo "c $(pgdl)" >> "$OUT/pg-deadlocks.txt"
touch "$OUT/.rs-stop"; sleep 2; kill $SMP 2>/dev/null
python3 -I "$HERE/../reports/e4-redis-kill-v4/extract-stock.py" "$EV" "$(grep -o 'T0_ms=[0-9]*' "$OUT/target.txt" | cut -d= -f2)" "$OUT/redis-stock-samples.tsv" > "$OUT/redis-stock-timeline.txt" 2>&1
stg "all done"
