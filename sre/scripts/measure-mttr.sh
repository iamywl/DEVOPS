#!/usr/bin/env bash
# Chaos 실험 1건을 주입하고 MTTR 을 "정의대로" 계측한다 (정의는 각 sre/chaos/*.yaml 머리말과 sre/README.md 참조).
#
#   measure-mttr.sh <실험> --plan                      계획만 출력(클러스터 변경 없음). CONFIRM_CHAOS 가 없어도 항상 계획만.
#   CONFIRM_CHAOS=yes measure-mttr.sh <실험> [옵션]     실제 주입(= 파드 종료/네트워크 지연·분리 — 클러스터 상태 변경)
#
# 실험:  was-kill | canary-delay | canary-delay-300 | cnpg-kill | redis-kill | kafka-kill | redis-partition
# 옵션:  --cluster prod   --out DIR   --base-url URL   --baseline-s 20 (주입 전 정상 구간)   --timeout-s 180 (복구 대기 상한)
#        --inject-when canary-ready|canary-running  (canary-delay 계열; 기본 canary-ready = 카나리 파드 Ready 확인 후 주입, TS-105)
#        --post-ready-wait-s N  (canary-delay 계열; 카나리 Ready 확인 뒤 N 초 더 기다렸다 주입 — 분석 측정 주기의 다른 위상에서 주입해 검출 시간 분포를 본다. 기본 0)
#        --settle-s 30 (복구 후 추가 관측)   --consecutive 5 (연속 성공 판정 횟수)   --skip-preflight
# 측정 원칙: 모든 시각은 이 호스트의 epoch ms. 프로브 해상도 = 폴링 간격(게이트웨이 1s, 상태 0.5~3s) — 보고 시 함께 적는다.
# 사용자 체감 프로브(전 실험 공통, 1Hz): GET /api/catalog/events(200) · POST /api/orders(201) · POST /api/queue/{e}/enter(200)  — 전부 게이트웨이 경유
# 상태 프로브(실험별): was-kill=deploy ready · canary-delay=rollout/analysis/파드 · cnpg-kill=currentPrimary/phase/rw endpoint · redis=sentinel master · kafka=ISR/outbox
# 선행 조건: Chaos Mesh 설치(sre/README.md), 이 스크립트가 프로브용 이벤트 재고(100000)를 적재한다(상태 변경).
# shellcheck source=lib.sh
. "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

EXP="${1:-}"; shift || true
case "$EXP" in was-kill|canary-delay|canary-delay-300|cnpg-kill|redis-kill|kafka-kill|redis-partition) ;; *) sed -n 2,16p "$0"; exit 2 ;; esac
OUT=""; BASE_ARG=""; BASELINE_S=20; TIMEOUT_S=180; SETTLE_S=30; CONSEC=5; PLAN=0; SKIP_PF=0; INJECT_WHEN=canary-ready; POST_READY_S=0
while [ $# -gt 0 ]; do
  case "$1" in
    --cluster) CLUSTER="$2"; KUBECONFIG_FILE="$REPO_ROOT/infra/cluster/kubeconfig/$CLUSTER.yaml"; shift 2 ;;
    --out) OUT="$2"; shift 2 ;;
    --base-url) BASE_ARG="$2"; shift 2 ;;
    --baseline-s) BASELINE_S="$2"; shift 2 ;;
    --timeout-s) TIMEOUT_S="$2"; shift 2 ;;
    --settle-s) SETTLE_S="$2"; shift 2 ;;
    --consecutive) CONSEC="$2"; shift 2 ;;
    --inject-when) INJECT_WHEN="$2"; shift 2 ;;
    --post-ready-wait-s) POST_READY_S="$2"; shift 2 ;;
    --plan) PLAN=1; shift ;;
    --skip-preflight) SKIP_PF=1; shift ;;
    *) die "unknown option $1" ;;
  esac
done
case "$INJECT_WHEN" in canary-ready|canary-running) ;; *) die "--inject-when 은 canary-ready|canary-running" ;; esac
need kubectl jq curl python3
BASE="${BASE_ARG:-$(default_base_url)}"
TS="$(iso_now)"
[ -n "$OUT" ] || OUT="$SRE_ROOT/reports/raw/$TS-mttr-$EXP"
CHAOS_DIR="$SRE_ROOT/chaos"
MANIFEST=""
case "$EXP" in
  was-kill) MANIFEST="01-pod-kill-was.yaml"; CR_KIND=podchaos; CR_NAME=was-kill-order-payment ;;
  canary-delay) MANIFEST="02-network-delay-canary.yaml"; CR_KIND=networkchaos; CR_NAME=net-delay-canary-700ms ;;
  canary-delay-300) MANIFEST="02b-network-delay-canary-300ms.yaml"; CR_KIND=networkchaos; CR_NAME=net-delay-canary-300ms ;;
  cnpg-kill) MANIFEST="03-cnpg-primary-kill.yaml"; CR_KIND=podchaos; CR_NAME=cnpg-primary-kill ;;
  redis-kill) MANIFEST="04-redis-master-kill.yaml"; CR_KIND=podchaos; CR_NAME=redis-master-kill ;;
  kafka-kill) MANIFEST="05-kafka-broker-kill.yaml"; CR_KIND=podchaos; CR_NAME=kafka-broker-kill ;;
  redis-partition) MANIFEST="06-redis-master-partition.yaml"; CR_KIND=networkchaos; CR_NAME=redis-master-partition; TIMEOUT_S=120 ;;
esac

cat <<PLANTXT
== measure-mttr plan: $EXP
  manifest   sre/chaos/$MANIFEST  (CR $CR_KIND/$CR_NAME in ns chaos-mesh)
  cluster    $CLUSTER   gateway $BASE   out $OUT
  순서       preflight -> 프로브 이벤트 재고 적재/티켓 입장 -> 프로브 시작(게이트웨이 3종 + 상태) -> ${BASELINE_S}s 정상 구간
             -> T0 기록 -> kubectl apply(주입) -> 복구 조건 대기(최대 ${TIMEOUT_S}s) -> ${SETTLE_S}s 추가 관측 -> CR 삭제(원상복구) -> mttr_analyze.py
  주입시점   ${INJECT_WHEN} (canary-delay 계열만 의미: canary-ready=카나리 파드 Ready 확인 뒤 주입 / canary-running=Running 즉시)
  판정       사용자 체감 중단 = T0 이후 첫 실패 ~ 연속 ${CONSEC}회 성공 시작 (outage_s). 구간별 시각은 mttr.json 참조.
PLANTXT
if [ "$PLAN" = 1 ] || ! confirm_chaos; then echo "(계획만 출력 — 클러스터 변경 없음. 실행: CONFIRM_CHAOS=yes $0 $EXP)"; exit 0; fi

# ---------------------------------------------------------------- 실행
mkdir -p "$OUT"
STOP="$OUT/.stop"; rm -f "$STOP"
BG=""
cleanup() { touch "$STOP"; for p in $BG; do kill "$p" 2>/dev/null; done; pf_stop; }
trap cleanup EXIT

kc get crd podchaos.chaos-mesh.org networkchaos.chaos-mesh.org >/dev/null 2>&1 || die "Chaos Mesh CRD 없음 — sre/README.md 의 설치 절차를 먼저 수행"
if [ "$SKIP_PF" = 0 ]; then "$SRE_ROOT/scripts/preflight.sh" --cluster "$CLUSTER" --skip-host > "$OUT/preflight.txt" 2>&1 || { cat "$OUT/preflight.txt"; die "preflight FAIL"; }; fi

# ---- 프로브용 이벤트: 재고 충분 + 티켓 1장(토큰은 240초마다 갱신)
PE="evt-probe-$TS"; PQ="evt-probeq-$TS"; PUSER="probe-$TS"
load_stock "$PE" VIP 100000 1000 > "$OUT/probe-stock-load.txt" || die "프로브 재고 적재 실패"
TICKET=$(curl -s --max-time 10 -X POST -H 'Content-Type: application/json' -d "{\"userId\":\"$PUSER\"}" "$BASE/api/queue/$PE/enter" | jq -r '.ticketId // empty')
[ -n "$TICKET" ] || die "프로브 티켓 입장 실패"
TOKEN=""; i=0
while [ "$i" -lt 60 ] && [ -z "$TOKEN" ]; do TOKEN=$(curl -s --max-time 10 "$BASE/api/queue/$PE/status?ticketId=$TICKET" | jq -r 'select(.admitted==true) | .admissionToken // empty'); [ -z "$TOKEN" ] && sleep 1; i=$((i + 1)); done
[ -n "$TOKEN" ] || die "프로브 토큰 획득 실패"

probe_gw_catalog() {
  while [ ! -e "$STOP" ]; do
    ts=$(now_ms); r=$(curl -s -o /dev/null -m 3 -w '%{http_code}\t%{time_total}' "$BASE/api/catalog/events") || r=$(printf '000\t3.000')
    printf '%s\t%s\n' "$ts" "$r" >> "$OUT/probe-gw-catalog.tsv"; sleep 1
  done
}
probe_gw_queue() {
  while [ ! -e "$STOP" ]; do
    ts=$(now_ms); r=$(curl -s -o /dev/null -m 5 -w '%{http_code}\t%{time_total}' -X POST -H 'Content-Type: application/json' -d '{}' "$BASE/api/queue/$PQ/enter") || r=$(printf '000\t5.000')
    printf '%s\t%s\n' "$ts" "$r" >> "$OUT/probe-gw-queue.tsv"; sleep 1
  done
}
probe_gw_order() {
  local n=0 tok="$TOKEN" tok_at; tok_at=$(date +%s)
  while [ ! -e "$STOP" ]; do
    if [ $(( $(date +%s) - tok_at )) -gt 240 ]; then
      t2=$(curl -s -m 5 "$BASE/api/queue/$PE/status?ticketId=$TICKET" | jq -r '.admissionToken // empty'); [ -n "$t2" ] && tok="$t2"; tok_at=$(date +%s)
    fi
    n=$((n + 1)); ts=$(now_ms)
    r=$(curl -s -o /dev/null -m 10 -w '%{http_code}\t%{time_total}' -X POST -H 'Content-Type: application/json' -H "Idempotency-Key: mttr-$TS-$n" -H "X-Admission-Token: $tok" \
        -d "{\"eventId\":\"$PE\",\"sku\":\"VIP\",\"quantity\":1,\"amount\":1000,\"currency\":\"KRW\",\"userId\":\"$PUSER\"}" "$BASE/api/orders") || r=$(printf '000\t10.000')
    printf '%s\t%s\n' "$ts" "$r" >> "$OUT/probe-gw-order.tsv"; sleep 1
  done
}
state_deploy() { while [ ! -e "$STOP" ]; do r=$(kc -n ticketing get deploy order-payment-service -o 'jsonpath={.status.readyReplicas}{"\t"}{.spec.replicas}' 2>/dev/null); [ -z "$r" ] && r=$(printf '0\t0'); printf '%s\t%s\n' "$(now_ms)" "$r" >> "$OUT/state-deploy.tsv"; sleep 1; done; }
state_rollout() {
  while [ ! -e "$STOP" ]; do
    ro=$(kc -n ticketing get rollout catalog-search-service -o json 2>/dev/null); pods=$(kc -n ticketing get pods -l app.kubernetes.io/name=catalog-search-service -o json 2>/dev/null)
    stable=$(printf '%s' "$ro" | jq -r '.status.stableRS // ""'); cur=$(printf '%s' "$ro" | jq -r '.status.currentPodHash // ""')
    an=$(kc -n ticketing get analysisrun -o json 2>/dev/null | jq -r --arg h "$cur" '[.items[] | select(.metadata.name | startswith("catalog-search-service-" + $h + "-"))] | sort_by(.metadata.creationTimestamp) | last | .status.phase // ""')
    line=$(printf '%s' "$pods" | jq -r --arg s "$stable" --argjson ro "$ro" --arg an "$an" '
      def rdy: (.metadata.deletionTimestamp == null) and ((.status.conditions // []) | any(.type == "Ready" and .status == "True"));
      [.items[] | select(.metadata.labels["rollouts-pod-template-hash"] != $s and .metadata.deletionTimestamp == null)] as $c |
      [.items[] | select(.metadata.labels["rollouts-pod-template-hash"] == $s and rdy)] as $st |
      [($ro.status.phase // ""), (($ro.status.abort // false) | tostring), ($c | length | tostring), ([$c[] | select(rdy)] | length | tostring), ($st | length | tostring), (($ro.spec.replicas // 0) | tostring), $an] | join("\t")' 2>/dev/null)
    [ -n "$line" ] && printf '%s\t%s\n' "$(now_ms)" "$line" >> "$OUT/state-rollout.tsv"; sleep 1
  done
}
state_cnpg() {
  while [ ! -e "$STOP" ]; do
    c=$(kc -n data get cluster.postgresql.cnpg.io pg-main -o 'jsonpath={.status.currentPrimary}{"\t"}{.status.phase}{"\t"}{.status.readyInstances}' 2>/dev/null)
    e=$(kc -n data get endpointslices -l kubernetes.io/service-name=pg-main-rw -o 'jsonpath={.items[*].endpoints[?(@.conditions.ready==true)].targetRef.name}' 2>/dev/null)
    printf '%s\t%s\t%s\n' "$(now_ms)" "$c" "$e" >> "$OUT/state-cnpg.tsv"; sleep 0.5
  done
}
state_redis() { while [ ! -e "$STOP" ]; do m=$(redis_master_pod 2>/dev/null); printf '%s\t%s\n' "$(now_ms)" "${m:-none}" >> "$OUT/state-redis.tsv"; sleep 1; done; }
state_kafka() {
  while [ ! -e "$STOP" ]; do
    u=$(kafka_x "$KAFKA_BIN/kafka-topics.sh" --bootstrap-server localhost:9092 --describe --under-replicated-partitions | grep -c Topic); o=$(kafka_x "$KAFKA_BIN/kafka-topics.sh" --bootstrap-server localhost:9092 --describe --unavailable-partitions | grep -c Topic)
    printf '%s\t%s\t%s\n' "$(now_ms)" "$u" "$o" >> "$OUT/state-kafka.tsv"; sleep 2
  done
}
state_outbox() { while [ ! -e "$STOP" ]; do v=$(psql_db orders "select count(*) from outbox where sent_at is null"); printf '%s\t%s\n' "$(now_ms)" "${v:-err}" >> "$OUT/state-outbox.tsv"; sleep 2; done; }

# ---- 대상 결정(주입 직전 실제 상태 조회) + 매니페스트 렌더
OLD_PRIMARY=""; OLD_MASTER=""; KILLED_NOTE=""
RENDER="$OUT/applied.yaml"
TRIGGER_TAG=""
case "$EXP" in
  was-kill) kc -n ticketing get pods -l app.kubernetes.io/name=order-payment-service -o name > "$OUT/pods-before.txt"; cp "$CHAOS_DIR/$MANIFEST" "$RENDER" ;;
  canary-delay|canary-delay-300)
    TRIGGER_TAG="mttr-$TS"
    log "카나리 트리거: Deployment 템플릿에 무해한 어노테이션 추가 (drill.py normal 과 동일 패치)"
    cp "$CHAOS_DIR/$MANIFEST" "$RENDER"   # 카나리 파드 이름은 트리거 후에 치환
    [ -n "${DELAY_MS:-}" ] && { sed -i '' "s/latency: .*/latency: \"${DELAY_MS}ms\"/" "$RENDER"; log "지연 크기 덮어쓰기: ${DELAY_MS}ms (DELAY_MS)"; } ;;
  cnpg-kill) OLD_PRIMARY=$(pg_primary); [ -n "$OLD_PRIMARY" ] || die "primary 조회 실패"; sed "s/__PRIMARY_POD__/$OLD_PRIMARY/" "$CHAOS_DIR/$MANIFEST" > "$RENDER"; KILLED_NOTE="primary=$OLD_PRIMARY" ;;
  redis-kill) OLD_MASTER=$(redis_master_pod); [ -n "$OLD_MASTER" ] || die "redis master 조회 실패"; sed "s/__REDIS_MASTER_POD__/$OLD_MASTER/" "$CHAOS_DIR/$MANIFEST" > "$RENDER"; KILLED_NOTE="master=$OLD_MASTER" ;;
  kafka-kill)
    KAFKA_TARGET="${KAFKA_TARGET:-kafka-main-dual-0}"
    [ "$KAFKA_TARGET" = "kafka-main-dual-1" ] && KAFKA_EXEC_POD=kafka-main-dual-2 || KAFKA_EXEC_POD=kafka-main-dual-1
    sed "s/__KAFKA_POD__/$KAFKA_TARGET/" "$CHAOS_DIR/$MANIFEST" > "$RENDER"; KILLED_NOTE="broker=$KAFKA_TARGET (관측 exec 는 $KAFKA_EXEC_POD)" ;;
  redis-partition)
    OLD_MASTER=$(redis_master_pod); [ -n "$OLD_MASTER" ] || die "redis master 조회 실패"
    OTHERS=$(for p in redis-0 redis-1 redis-2; do [ "$p" != "$OLD_MASTER" ] && printf '%s, ' "$p"; done | sed 's/, $//')
    sed -e "s/__REDIS_MASTER_POD__/$OLD_MASTER/" -e "s/__REDIS_OTHER_PODS__/$OTHERS/" "$CHAOS_DIR/$MANIFEST" > "$RENDER"; KILLED_NOTE="isolated master=$OLD_MASTER from $OTHERS"
    log "사전 확인: min-replicas-to-write = $(redis_cli config get min-replicas-to-write | tr '\n' ' ')" ;;
esac
echo "target: ${KILLED_NOTE:-n/a}" | tee "$OUT/target.txt"

# ---- 프로브 시작
probe_gw_catalog & BG="$BG $!"; probe_gw_queue & BG="$BG $!"; probe_gw_order & BG="$BG $!"
case "$EXP" in
  was-kill) state_deploy & BG="$BG $!" ;;
  canary-delay|canary-delay-300) state_rollout & BG="$BG $!" ;;
  cnpg-kill) state_cnpg & BG="$BG $!" ;;
  redis-kill|redis-partition) state_redis & BG="$BG $!" ;;
  kafka-kill) state_kafka & BG="$BG $!"; state_outbox & BG="$BG $!" ;;
esac
log "baseline ${BASELINE_S}s (정상 구간 프로브)"; sleep "$BASELINE_S"
BASE_FAILS=$(awk -F'\t' '$2 !~ /^(200|201)$/' "$OUT"/probe-gw-*.tsv 2>/dev/null | wc -l | tr -d ' ')
[ "$BASE_FAILS" != 0 ] && log "WARN: 주입 전 정상 구간에 이미 비정상 프로브 $BASE_FAILS 건 — 결과 해석 시 구분할 것"

# ---- 주입
if [ -n "$TRIGGER_TAG" ]; then
  kc -n ticketing patch deployment catalog-search-service --type=json -p "[{\"op\":\"add\",\"path\":\"/spec/template/metadata/annotations/drill.ticketing~1revision\",\"value\":\"$TRIGGER_TAG\"}]" >/dev/null || die "카나리 트리거 실패"
  T_TRIGGER=$(now_ms); echo "canary_trigger_ms=$T_TRIGGER" >> "$OUT/target.txt"
  # 카나리 파드(안정 RS 와 다른 pod-template-hash)가 Ready 가 되면(기본) 지연 주입 — readiness 프로브가 지연 때문에 카나리를 먼저 막는 문제(TS-105) 회피. canary-running 은 옛 방식
  STABLE=$(kc -n ticketing get rollout catalog-search-service -o 'jsonpath={.status.stableRS}')
  READY_GATE=yes; [ "$INJECT_WHEN" = canary-running ] && READY_GATE=no
  log "주입 시점 정책: $INJECT_WHEN (Ready 요구=$READY_GATE)"; echo "inject_when=$INJECT_WHEN" >> "$OUT/target.txt"
  CANARY=""; i=0
  while [ "$i" -lt 240 ] && [ -z "$CANARY" ]; do
    CANARY=$(kc -n ticketing get pods -l app.kubernetes.io/name=catalog-search-service -o json | jq -r --arg s "$STABLE" --arg ready "$READY_GATE" '[.items[] | select(.metadata.labels["rollouts-pod-template-hash"] != $s and .status.phase == "Running" and .metadata.deletionTimestamp == null and ($ready == "no" or ((.status.conditions // []) | any(.type == "Ready" and .status == "True"))))] | .[0].metadata.name // empty')
    [ -z "$CANARY" ] && { sleep 0.5; i=$((i + 1)); }
  done
  [ -n "$CANARY" ] || die "카나리 파드가 조건($INJECT_WHEN)을 만족하지 못함(120s)"
  [ "$POST_READY_S" != 0 ] && { log "Ready 확인 후 ${POST_READY_S}s 대기 뒤 주입"; echo "post_ready_wait_s=$POST_READY_S" >> "$OUT/target.txt"; sleep "$POST_READY_S"; }
  sed -i '' "s/__CANARY_POD__/$CANARY/" "$RENDER"; echo "canary_pod=$CANARY" >> "$OUT/target.txt"
fi
T0=$(now_ms); echo "T0_ms=$T0" >> "$OUT/target.txt"
log "INJECT $EXP ($CR_KIND/$CR_NAME) T0=$T0"
kc apply -f "$RENDER" > "$OUT/apply.txt" 2>&1; APPLY_RC=$?
T_APPLIED=$(now_ms); echo "applied_ms=$T_APPLIED apply_rc=$APPLY_RC" >> "$OUT/target.txt"
[ "$APPLY_RC" = 0 ] || { cat "$OUT/apply.txt"; die "chaos apply 실패"; }
sleep 3; kc -n chaos-mesh get "$CR_KIND" "$CR_NAME" -o yaml > "$OUT/chaos-status-t+3s.yaml" 2>&1

# ---- 복구 대기
last() { tail -n 1 "$OUT/$1" 2>/dev/null; }
recovered() {
  case "$EXP" in
    was-kill) l=$(last state-deploy.tsv); r=$(echo "$l" | cut -f2); w=$(echo "$l" | cut -f3); dropped=$(awk -F'\t' -v t0="$T0" '$1>=t0 && $2+0 < $3+0' "$OUT/state-deploy.tsv" | wc -l); [ "${dropped:-0}" -gt 0 ] && [ "$r" = "$w" ] && [ "${w:-0}" -gt 0 ] ;;
    canary-delay|canary-delay-300) l=$(last state-rollout.tsv); ph=$(echo "$l" | cut -f2); ab=$(echo "$l" | cut -f3); ct=$(echo "$l" | cut -f4); sr=$(echo "$l" | cut -f6); w=$(echo "$l" | cut -f7)
      { [ "$ab" = true ] && [ "$ct" = 0 ] && [ "${sr:-0}" -ge "${w:-1}" ]; } || { [ "$ph" = Healthy ] && [ "$ct" = 0 ] && [ "$ab" != true ] && [ "$(( $(now_ms) - T_TRIGGER ))" -gt 20000 ]; } ;;
    cnpg-kill) l=$(last state-cnpg.tsv); p=$(echo "$l" | cut -f2); ph=$(echo "$l" | cut -f3); rd=$(echo "$l" | cut -f4); [ -n "$p" ] && [ "$p" != "$OLD_PRIMARY" ] && [ "$ph" = "Cluster in healthy state" ] && [ "$rd" = 3 ] ;;
    redis-kill) l=$(last state-redis.tsv); m=$(echo "$l" | cut -f2); [ "$m" != "$OLD_MASTER" ] && [ "$m" != none ] && [ "$(kc -n data get pods -l app.kubernetes.io/name=redis -o json | jq '[.items[] | select(((.status.containerStatuses // []) | length == 2) and ((.status.containerStatuses // []) | all(.ready)))] | length')" = 3 ] ;;
    redis-partition) [ "$(( $(now_ms) - T0 ))" -gt 75000 ] ;;
    kafka-kill) l=$(last state-kafka.tsv); u=$(echo "$l" | cut -f2); o=$(echo "$l" | cut -f3); ob=$(last state-outbox.tsv | cut -f2); seen=$(awk -F'\t' -v t0="$T0" '$1>=t0 && $2+0>0' "$OUT/state-kafka.tsv" | wc -l); [ "$u" = 0 ] && [ "$o" = 0 ] && [ "$ob" = 0 ] && { [ "${seen:-0}" -gt 0 ] || [ "$(( $(now_ms) - T0 ))" -gt 60000 ]; } ;;
  esac
}
log "복구 조건 대기 (최대 ${TIMEOUT_S}s)"
W=0; REC=no
while [ "$W" -lt "$TIMEOUT_S" ]; do
  if recovered 2>/dev/null; then REC=yes; break; fi
  sleep 2; W=$((W + 2))
done
echo "recovery_condition_met=$REC waited_s=$W" >> "$OUT/target.txt"; log "recovery_condition_met=$REC (waited ${W}s)"
sleep "$SETTLE_S"

# ---- 원상복구 + 증빙
kc -n chaos-mesh get "$CR_KIND" "$CR_NAME" -o yaml > "$OUT/chaos-status-final.yaml" 2>&1
kc delete -f "$RENDER" --ignore-not-found > "$OUT/cleanup-chaos.txt" 2>&1
kc -n ticketing get pods -o wide > "$OUT/pods-ticketing-after.txt" 2>&1
kc -n data get pods -o wide > "$OUT/pods-data-after.txt" 2>&1
kc get events -A --sort-by=.lastTimestamp > "$OUT/events-after.txt" 2>&1
case "$EXP" in
  canary-delay|canary-delay-300)
    kubectl argo rollouts get rollout catalog-search-service -n ticketing --kubeconfig "$KUBECONFIG_FILE" --no-color > "$OUT/rollout-get-final.txt" 2>&1
    kc -n ticketing get analysisrun -o yaml > "$OUT/analysisruns.yaml" 2>&1
    kc -n ticketing logs -l app.kubernetes.io/name=catalog-canary-probe --tail=5 --prefix --ignore-errors > "$OUT/probe-job-logs.txt" 2>&1
    log "restore: 드릴 이전 상태로 복귀 (rollout-restore.sh — Healthy/abort·Degraded 모두 처리, TS-106)"
    "$SRE_ROOT/scripts/rollout-restore.sh" --cluster "$CLUSTER" --out "$OUT/drill-restore" > "$OUT/drill-restore.txt" 2>&1; echo "restore_rc=$?" >> "$OUT/drill-restore.txt" ;;
esac
touch "$STOP"; sleep 2
python3 -I "$SRE_ROOT/scripts/mttr_analyze.py" --exp "$(echo "$EXP" | sed 's/canary-delay-300/canary-delay/')" --dir "$OUT" --t0 "$T0" --consecutive "$CONSEC" --old-primary "$OLD_PRIMARY" --old-master "$OLD_MASTER" | tee "$OUT/mttr-report.txt"
echo "결과 디렉토리: $OUT  (사후 정합성은 verify-invariants.sh 로 별도 확인)"
