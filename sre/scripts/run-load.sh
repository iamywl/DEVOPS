#!/usr/bin/env bash
# 부하 시험 실행 래퍼: 사전 조건 -> (재고 적재) -> 기준선 -> k6 + 관측 수집 -> 원시 결과 저장 -> 사후 정합성 검증
#
#   CONFIRM_LOAD=yes run-load.sh <01|02|03|04|05> [옵션]      실제 실행(부하 발생 · 재고 적재 · 클러스터 쓰기)
#   run-load.sh <01|02|03|04|05> [옵션]                        CONFIRM_LOAD 가 없으면 "계획만" 출력하고 아무것도 하지 않는다
#
# 옵션:  --cluster prod|dev (기본 prod)   --base-url URL (기본 http://<prod-w1>:30880)   --vus N   --stock N
#        --set KEY=VAL            k6 에 -e KEY=VAL 추가(여러 번 가능; 스크립트별 환경변수는 각 .js 머리말 참고)
#        --chaos NAME --chaos-at SEC   k6 시작 SEC 초 뒤 measure-mttr.sh NAME 실행(02 에서만 의미; CONFIRM_CHAOS=yes 도 필요)
#        --chaos-after-orders N   (TS-107) 시간 대신 상태 기반: 확정 주문이 k6 시작 뒤 N 건 늘면 주입(--chaos-at 무시, 최대 --chaos-trigger-timeout 초 대기)
#        --raw-points             k6 원시 샘플을 json.gz 로도 저장(01/03/04 는 매우 커진다)
#        --force-preflight        호스트 CPU 여유 부족 경고를 무시
#        --no-verify              사후 정합성 검증 생략
# 결과: sre/reports/raw/<RUN_ID>-<test>/   (이 경로는 .gitignore 대상 — 확정할 결과만 sre/reports/ 로 복사)
# shellcheck source=lib.sh
. "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

TEST="${1:-}"; shift || true
case "$TEST" in 01|02|03|04|05) ;; *) sed -n 2,16p "$0"; exit 2 ;; esac
SCRIPT=""; DEF_STOCK=0; DEF_VUS=""
case "$TEST" in
  01) SCRIPT=01-read-spike.js ;;
  02) SCRIPT=02-flash-sale-contention.js; DEF_STOCK=1000; DEF_VUS=500 ;;
  03) SCRIPT=03-hpa-cascade.js; DEF_STOCK=100000 ;;
  04) SCRIPT=04-soak-gc.js; DEF_STOCK=100000 ;;
  05) SCRIPT=05-gateway-burst.js; DEF_STOCK=100000 ;;
esac
BASE_URL_ARG=""; VUS="$DEF_VUS"; STOCK="$DEF_STOCK"; SETS=""; CHAOS=""; CHAOS_AT=30; CHAOS_AFTER=0; CHAOS_TO=180; RAW=0; FORCE=0; VERIFY=1; ALLOW_PF=0
while [ $# -gt 0 ]; do
  case "$1" in
    --cluster) CLUSTER="$2"; KUBECONFIG_FILE="$REPO_ROOT/infra/cluster/kubeconfig/$CLUSTER.yaml"; shift 2 ;;
    --base-url) BASE_URL_ARG="$2"; shift 2 ;;
    --vus) VUS="$2"; shift 2 ;;
    --stock) STOCK="$2"; shift 2 ;;
    --set) SETS="$SETS $2"; shift 2 ;;
    --chaos) CHAOS="$2"; shift 2 ;;
    --chaos-at) CHAOS_AT="$2"; shift 2 ;;
    --chaos-after-orders) CHAOS_AFTER="$2"; shift 2 ;;
    --chaos-trigger-timeout) CHAOS_TO="$2"; shift 2 ;;
    --raw-points) RAW=1; shift ;;
    --force-preflight) FORCE=1; shift ;;
    --no-verify) VERIFY=0; shift ;;
    --allow-preflight-fail) ALLOW_PF=1; shift ;;   # 알려진 사전 점검 FAIL 을 안고 진행(preflight.txt 에 FAIL 이 그대로 남는다)
    *) die "unknown option $1" ;;
  esac
done
need kubectl k6 jq curl python3
BASE="${BASE_URL_ARG:-$(default_base_url)}"
RUN_ID="$(iso_now)"
EVENT="evt-k6-$RUN_ID"; SKU="VIP"
DIR="$SRE_ROOT/reports/raw/$RUN_ID-$TEST"
SNAP="$DIR/snapshots"
JVM_FLAG=""; [ "$TEST" = "04" ] && JVM_FLAG="--jvm"
[ "$TEST" = "03" ] && JVM_FLAG="--jvm"

K6_ENV="-e BASE_URL=$BASE -e RUN_ID=$RUN_ID -e EVENT_ID=$EVENT -e SKU=$SKU -e SUMMARY_PATH=$DIR/summary.json -e STOCK=$STOCK"
[ -n "$VUS" ] && K6_ENV="$K6_ENV -e VUS=$VUS"
for kv in $SETS; do K6_ENV="$K6_ENV -e $kv"; done

cat <<PLAN
== run-load plan
  test       $TEST  ($SCRIPT)
  cluster    $CLUSTER   base-url $BASE
  run id     $RUN_ID   event $EVENT sku $SKU stock $STOCK
  out dir    $DIR
  k6 env     $K6_ENV
  chaos      ${CHAOS:-none} ${CHAOS:+($([ "$CHAOS_AFTER" -gt 0 ] && echo "상태 기반: 확정 주문 +${CHAOS_AFTER}건, 대기 ${CHAOS_TO}s" || echo "k6 시작 +${CHAOS_AT}s"))}
  steps      preflight -> [재고 적재 $STOCK] -> baseline -> (host-sampler + collect-snapshot${JVM_FLAG:+ $JVM_FLAG} + cache-ratio) -> k6 -> 정착 대기 -> verify-invariants
PLAN
if ! confirm_load; then echo "(CONFIRM_LOAD=yes 가 아니므로 계획만 출력하고 종료 — 클러스터 변경 없음)"; exit 0; fi
[ -n "$CHAOS" ] && { confirm_chaos || die "--chaos 는 CONFIRM_CHAOS=yes 도 필요"; }

mkdir -p "$SNAP"
PFARGS=""; [ "$FORCE" = 1 ] && PFARGS="--force"
log "preflight"
# shellcheck disable=SC2086
BASE_URL="$BASE" "$SRE_ROOT/scripts/preflight.sh" --cluster "$CLUSTER" $PFARGS > "$DIR/preflight.txt" 2>&1; PF_RC=$?
cat "$DIR/preflight.txt"
if [ "$PF_RC" != 0 ]; then [ "$ALLOW_PF" = 1 ] && log "WARN preflight FAIL 을 허용하고 진행 — $DIR/preflight.txt" || die "preflight FAIL — $DIR/preflight.txt"; fi

STOPFILE="$DIR/.stop"; rm -f "$STOPFILE"
BG_PIDS=""
cleanup() { touch "$STOPFILE"; for p in $BG_PIDS; do kill "$p" 2>/dev/null; done; pf_stop; }
trap cleanup EXIT

# ---- 재고 적재 (이번 RUN 전용 eventId 라 기존 데이터와 섞이지 않는다)
if [ "$STOCK" -gt 0 ]; then
  log "load stock $EVENT/$SKU = $STOCK"
  load_stock "$EVENT" "$SKU" "$STOCK" > "$DIR/stock-load.txt"; LS_RC=$?
  cat "$DIR/stock-load.txt"
  [ "$LS_RC" = 0 ] || die "재고 적재 실패"
  "$SRE_ROOT/scripts/verify-invariants.sh" --cluster "$CLUSTER" --capture-baseline "$DIR/baseline.kv" >/dev/null
else
  "$SRE_ROOT/scripts/verify-invariants.sh" --cluster "$CLUSTER" --capture-baseline "$DIR/baseline.kv" >/dev/null
fi
[ "$TEST" = "01" ] && "$SRE_ROOT/scripts/cache-ratio.sh" snap "$DIR/cache-before.txt" >/dev/null

# ---- 관측 수집 시작
"$SRE_ROOT/scripts/collect-snapshot.sh" --cluster "$CLUSTER" --out "$SNAP" --interval 15 $JVM_FLAG --stop-file "$STOPFILE" >/dev/null 2>&1 &
BG_PIDS="$BG_PIDS $!"

# ---- k6
ulimit -n 65536 2>/dev/null || true
K6_OUT=""; [ "$RAW" = 1 ] && K6_OUT="--out json=$DIR/k6-points.json.gz"
CONF_BASE=$(confirm_count)
T_START=$(now_ms)
log "k6 start"
# shellcheck disable=SC2086
( cd "$SRE_ROOT/k6" && exec k6 run --no-usage-report $K6_OUT $K6_ENV "$SCRIPT" ) > "$DIR/k6.txt" 2>&1 &
K6_PID=$!
"$SRE_ROOT/scripts/host-sampler.sh" --out "$DIR/host.tsv" --pid "$K6_PID" --interval 5 --stop-file "$STOPFILE" >/dev/null 2>&1 &
BG_PIDS="$BG_PIDS $!"
if [ -n "$CHAOS" ]; then
  ( if [ "$CHAOS_AFTER" -gt 0 ]; then wait_confirmed_orders "$CHAOS_AFTER" "$CHAOS_TO" "$CONF_BASE" || { echo "상태 트리거 timeout — 주입하지 않음(INVALID)" > "$DIR/chaos-$CHAOS.txt"; exit 0; }; else sleep "$CHAOS_AT"; fi
    CONFIRM_CHAOS=yes "$SRE_ROOT/scripts/measure-mttr.sh" "$CHAOS" --cluster "$CLUSTER" --out "$DIR/chaos-$CHAOS" --base-url "$BASE" --skip-preflight > "$DIR/chaos-$CHAOS.txt" 2>&1 ) &
  BG_PIDS="$BG_PIDS $!"
fi
wait "$K6_PID"; K6_RC=$?
T_END=$(now_ms)
log "k6 exit=$K6_RC"
sleep 2; touch "$STOPFILE"
[ -n "$CHAOS" ] && wait $(echo "$BG_PIDS" | awk '{print $NF}') 2>/dev/null

# ---- 원시 결과 정리
grep -o 'KEYLOG [0-9]* [A-Za-z_0-9]* k6-[A-Za-z0-9_-]*' "$DIR/k6.txt" | awk '{print $4}' | sort -u > "$DIR/keys-unresolved.txt"
grep 'BURSTLEVEL' "$DIR/k6.txt" | sed 's/.*msg="BURSTLEVEL //; s/" source=console.*//; s/\\"/"/g' > "$DIR/burst-levels.jsonl"
[ "$TEST" = "01" ] && { "$SRE_ROOT/scripts/cache-ratio.sh" snap "$DIR/cache-after.txt" >/dev/null; "$SRE_ROOT/scripts/cache-ratio.sh" diff "$DIR/cache-before.txt" "$DIR/cache-after.txt" | tee "$DIR/cache-ratio.txt"; }
CLIENT201=""; [ -f "$DIR/summary.json" ] && CLIENT201=$(jq -r '.derived.client_201_created // empty' "$DIR/summary.json")

# ---- 사후 정합성 검증 (재고를 적재한 시험만)
VRC=NA
if [ "$STOCK" -gt 0 ] && [ "$VERIFY" = 1 ]; then
  VARGS=""; [ -n "$CLIENT201" ] && VARGS="--client-201 $CLIENT201"
  [ -s "$DIR/keys-unresolved.txt" ] && VARGS="$VARGS --keys-file $DIR/keys-unresolved.txt"
  [ -n "$CHAOS" ] && VARGS="$VARGS --allow-dlq"
  log "verify-invariants"
  # shellcheck disable=SC2086
  "$SRE_ROOT/scripts/verify-invariants.sh" --cluster "$CLUSTER" --event "$EVENT" --sku "$SKU" --initial "$STOCK" --baseline "$DIR/baseline.kv" \
    --json-out "$DIR/verify.json" $VARGS | tee "$DIR/verify.txt"
  VRC=${PIPESTATUS[0]}
fi

jq -n --arg test "$TEST" --arg run "$RUN_ID" --arg event "$EVENT" --arg base "$BASE" --arg cluster "$CLUSTER" --argjson stock "$STOCK" \
  --argjson t0 "$T_START" --argjson t1 "$T_END" --arg k6rc "$K6_RC" --arg vrc "$VRC" --arg chaos "${CHAOS:-none}" --arg git "$(git -C "$REPO_ROOT" rev-parse --short HEAD 2>/dev/null)" --arg k6v "$(k6 version | head -1)" --arg env "$K6_ENV" \
  '{test:$test,run_id:$run,event:$event,base_url:$base,cluster:$cluster,stock:$stock,k6_start_ms:$t0,k6_end_ms:$t1,k6_exit:$k6rc,verify_exit:$vrc,chaos:$chaos,git_head:$git,k6_version:$k6v,k6_env:$env}' > "$DIR/manifest.json"
{ echo "k6_exit=$K6_RC  (0=임계값 모두 통과, 99=임계값 위반)"; echo "verify_exit=$VRC  (0=PASS, 1=FAIL, NA=미실행)"; } | tee "$DIR/result.txt"
# ---- 무효 실행 자동 판정 (TS-107): 주입 시각이 k6 구간 안이었나
INVALID_RUN=0
if [ -n "$CHAOS" ]; then
  CT0=$(grep -o 'T0_ms=[0-9]*' "$DIR/chaos-$CHAOS/target.txt" 2>/dev/null | cut -d= -f2)
  if [ -z "$CT0" ]; then echo "injection_validity=INVALID  (주입 기록 없음 — 상태 트리거 timeout 또는 주입 실패)" | tee "$DIR/validity.txt"
  else python3 -I "$SRE_ROOT/scripts/injection-validity.py" --t0 "$CT0" --manifest "$DIR/manifest.json" --out "$DIR/validity.txt"; fi
  grep -q INVALID "$DIR/validity.txt" && INVALID_RUN=1
  cat "$DIR/validity.txt" >> "$DIR/result.txt"
fi
echo "결과 디렉토리: $DIR"
[ "$INVALID_RUN" = 1 ] && exit 3
[ "$K6_RC" = 0 ] && [ "$VRC" != 1 ]
