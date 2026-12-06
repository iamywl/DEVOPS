#!/usr/bin/env bash
# E4d 재현: 부하 02(재고 600, 60 VU x 25) 도중 +12s 에 Redis master 를 pod-failure 45s 로 불능화하고
# Sentinel 승격 시각 · 게이트웨이 프로브 · 재고 서비스 메트릭 전/후를 기록한다.
#   CONFIRM_LOAD=yes CONFIRM_CHAOS=yes e4d-run.sh <출력디렉토리> [--vus 60 --buys 25 --stock 600 --after-orders 50 | --at SEC] [--plan]
# 주입 시점 (TS-107): 기본 = 상태 기반(재고 확정 주문이 k6 시작 뒤 N=50 건 늘면 주입). --at SEC 은 시간 기반(옛 방식, 처리량이 바뀌면 무효가 될 수 있음).
# 종료 때 injection-validity.py 가 T0 가 부하 구간 안인지 판정해 validity.txt 에 VALID/INVALID 를 남긴다(INVALID 면 종료코드 3).
# shellcheck source=lib.sh
. "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
OUT="${1:?out dir}"; shift || true
VUS=60; BUYS=25; STOCK=600; AT=""; AFTER=50; PLAN=0; TRIG_TO=120
while [ $# -gt 0 ]; do case "$1" in --vus) VUS=$2; shift 2;; --buys) BUYS=$2; shift 2;; --stock) STOCK=$2; shift 2;; --at) AT=$2; AFTER=0; shift 2;; --after-orders) AFTER=$2; AT=""; shift 2;; --plan) PLAN=1; shift;; *) die "unknown $1";; esac; done
# 사전 검사: 상태 기반이면 부하의 최대 주문 수(VUS x BUYS)가 트리거 건수의 2배 이상이어야 주입 뒤에도 부하가 남는다
if [ "$AFTER" -gt 0 ] && [ $((VUS * BUYS)) -lt $((AFTER * 2)) ]; then die "사전 검사 실패: VUS*BUYS=$((VUS * BUYS)) < 2 x after-orders($AFTER) — 주입 뒤 남을 부하가 없다. --buys 를 늘리거나 --after-orders 를 줄여라"; fi
echo "== e4d plan: vus=$VUS buys=$BUYS stock=$STOCK trigger=$([ -n "$AT" ] && echo "time +${AT}s" || echo "state: confirmed orders +$AFTER (timeout ${TRIG_TO}s)")"
if [ "$PLAN" = 1 ] || ! { confirm_load && confirm_chaos; }; then echo "(계획만 출력 — 클러스터 변경 없음. 실행은 CONFIRM_LOAD=yes CONFIRM_CHAOS=yes)"; exit 0; fi
mkdir -p "$OUT"
BASE="$(default_base_url)"
msnap() { # <label>: 재고·주문 파드의 관련 메트릭 원문(파드별)
  for app in inventory-lock-service order-payment-service; do
    for p in $(app_pods "$app"); do
      echo "## $p"; pod_metrics "$p" 8081 | grep -E '^(inventory_|order_|hikaricp_connections_(timeout_total|max|active|pending)|resilience4j_circuitbreaker_(state|calls_seconds_count))' | grep -v '^#'
    done
  done > "$OUT/metrics-$1.txt"
}
msnap before
OLD_MASTER=$(redis_master_pod); echo "master_before=$OLD_MASTER" > "$OUT/target.txt"
if [ "${E4D_MODE:-kill}" = partition ]; then   # 격리형: master 를 나머지 Redis 파드(센티널+복제본)로부터만 분리, 클라이언트는 그대로(옛 master 에 쓰기 가능). duration 45s
  OTHERS=$(for p in redis-0 redis-1 redis-2; do [ "$p" != "$OLD_MASTER" ] && printf '%s, ' "$p"; done | sed 's/, $//')
  sed -e "s/__REDIS_MASTER_POD__/$OLD_MASTER/" -e "s/__REDIS_OTHER_PODS__/$OTHERS/" -e 's/duration: "60s"/duration: "45s"/' "$SRE_ROOT/chaos/06-redis-master-partition.yaml" > "$OUT/applied.yaml"
else
  sed "s/__REDIS_MASTER_POD__/$OLD_MASTER/" "$SRE_ROOT/chaos/04b-redis-master-podfailure-45s.yaml" > "$OUT/applied.yaml"
fi
LOG="$OUT/run-load.log"
CONF_BASE=$(confirm_count)   # k6 시작 전 기준(상태 트리거의 분모)
"$SRE_ROOT/scripts/run-load.sh" 02 --vus "$VUS" --stock "$STOCK" --set BUYS_PER_VU="$BUYS" --set THINK_MS=800 --allow-preflight-fail > "$LOG" 2>&1 &
RL=$!
i=0; while ! grep -q 'k6 start' "$LOG" 2>/dev/null; do sleep 0.2; i=$((i+1)); [ $i -gt 900 ] && { kill $RL; die "k6 start 없음"; }; done
if [ -n "$AT" ]; then sleep "$AT"
elif ! wait_confirmed_orders "$AFTER" "$TRIG_TO" "$CONF_BASE"; then
  kill $RL 2>/dev/null; echo "injection_validity=INVALID  (상태 트리거 timeout — 주입하지 않음)" | tee "$OUT/validity.txt"; exit 3
fi
T0=$(now_ms); echo "T0_ms=$T0" >> "$OUT/target.txt"
# 프로브 + sentinel 폴링 (1s)
( while [ -z "$(ls "$OUT/.stop" 2>/dev/null)" ]; do
    m=$(redis_master_pod 2>/dev/null); printf '%s\t%s\n' "$(now_ms)" "${m:-none}" >> "$OUT/sentinel.tsv"; sleep 0.3; done ) &
SP=$!
( while [ -z "$(ls "$OUT/.stop" 2>/dev/null)" ]; do
    c=$(curl -s -o /dev/null -w '%{http_code}' --max-time 3 "$BASE/api/catalog/events"); q=$(curl -s -o /dev/null -w '%{http_code}' --max-time 3 -X POST "$BASE/api/queue/probe-e4/enter" -H 'Content-Type: application/json' -d '{}')
    printf '%s\t%s\t%s\n' "$(now_ms)" "$c" "$q" >> "$OUT/probe.tsv"; sleep 1; done ) &
PP=$!
kc apply -f "$OUT/applied.yaml" > "$OUT/apply.txt" 2>&1; echo "applied_ms=$(now_ms)" >> "$OUT/target.txt"
wait $RL; RC=$?; echo "run_load_rc=$RC" >> "$OUT/target.txt"
# 45s 가 지나 파드가 돌아올 때까지 보장
while [ $(( $(now_ms) - T0 )) -lt 60000 ]; do sleep 2; done
kc delete -f "$OUT/applied.yaml" --ignore-not-found >> "$OUT/apply.txt" 2>&1
sleep 15; touch "$OUT/.stop"; sleep 2; kill $SP $PP 2>/dev/null
kc -n data get pods -o wide > "$OUT/pods-data-after.txt"; kc -n ticketing get pods -o wide > "$OUT/pods-ticketing-after.txt"
msnap after
RAWDIR=$(grep -o 'raw/[0-9T]*-02' "$LOG" | tail -1); echo "raw_dir=$RAWDIR" >> "$OUT/target.txt"
[ -n "$RAWDIR" ] && cp -R "$SRE_ROOT/reports/$RAWDIR"/. "$OUT/" 2>/dev/null
cat "$OUT/target.txt"
# 무효 실행 자동 판정 (TS-107): 주입 시각이 주문 구간 안이었나
python3 -I "$SRE_ROOT/scripts/injection-validity.py" --t0 "$T0" --manifest "$OUT/manifest.json" --out "$OUT/validity.txt" || exit 3
