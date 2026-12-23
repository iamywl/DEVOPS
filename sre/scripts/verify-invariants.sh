#!/usr/bin/env bash
# 정합성 검증 — 부하/장애 시험이 끝난 뒤 "초과판매 0 · 중복결제 0 · 장부 오차 0" 을 DB/Redis/Kafka 에서 직접 확인한다.
# 클라이언트(k6) 응답이 아니라 저장소의 실제 상태를 읽는다. 각 항목은 PASS / FAIL / INFO 로 출력하고, FAIL 이 하나라도 있으면 exit 1.
#
# 사용:
#   verify-invariants.sh --capture-baseline FILE                       # 시험 전: DLQ 오프셋 · 고아 결제 수 등 기준선 저장
#   verify-invariants.sh --event E --sku S --initial N [옵션]            # 시험 후: 검증
# 옵션:
#   --cluster prod|dev (기본 prod)   --baseline FILE (캡처한 기준선; DLQ 증분 판정에 필요)
#   --client-201 N      k6 가 본 201 수(summary.json 의 derived.client_201_created) — 클라이언트가 확인한 성공과 DB 를 대조
#   --keys-file FILE    응답을 못 받은 Idempotency-Key 목록(한 줄 1개) — 각 키의 DB 상태를 조회해 분류
#   --settle-timeout S  outbox/컨슈머 lag 가 0 이 될 때까지 최대 S 초 대기(기본 180)
#   --allow-dlq         DLQ 증분을 FAIL 이 아닌 INFO 로 본다(장애 주입 시험에서 DLQ 가 정상 경로일 때)
#   --json-out FILE     주요 수치를 JSON 으로 저장
# 이 스크립트는 읽기 전용이다(SELECT / redis GET·ZRANGE / kafka describe·get-offsets 만).
# 비밀번호는 쓰지 않는다: psql 은 primary 파드의 postgres 소켓, redis-cli 는 컨테이너 안 $REDIS_PASSWORD 를 쓴다(출력되지 않음).
# shellcheck source=lib.sh
. "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

EVENT=""; SKU=""; INITIAL=""; BASELINE=""; CAPTURE=""; CLIENT201=""; KEYS_FILE=""; SETTLE=180; ALLOW_DLQ=0; JSON_OUT=""
while [ $# -gt 0 ]; do
  case "$1" in
    --cluster) CLUSTER="$2"; KUBECONFIG_FILE="$REPO_ROOT/infra/cluster/kubeconfig/$CLUSTER.yaml"; shift 2 ;;
    --event) EVENT="$2"; shift 2 ;;
    --sku) SKU="$2"; shift 2 ;;
    --initial) INITIAL="$2"; shift 2 ;;
    --baseline) BASELINE="$2"; shift 2 ;;
    --capture-baseline) CAPTURE="$2"; shift 2 ;;
    --client-201) CLIENT201="$2"; shift 2 ;;
    --keys-file) KEYS_FILE="$2"; shift 2 ;;
    --settle-timeout) SETTLE="$2"; shift 2 ;;
    --allow-dlq) ALLOW_DLQ=1; shift ;;
    --json-out) JSON_OUT="$2"; shift 2 ;;
    -h|--help) sed -n 2,20p "$0"; exit 0 ;;
    *) die "unknown option $1" ;;
  esac
done
need kubectl jq python3
[ -f "$KUBECONFIG_FILE" ] || die "kubeconfig $KUBECONFIG_FILE not found"

TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
FAILED=0
pass() { printf 'PASS %s\n' "$*"; }
fail() { printf 'FAIL %s\n' "$*"; FAILED=1; }
info() { printf 'INFO %s\n' "$*"; }
eq() { if [ "$2" = "$3" ]; then pass "$1: $3"; else fail "$1: expected '$2' got '$3'"; fi; }
le() { if [ "${2:-x}" -le "${3:-x}" ] 2>/dev/null; then pass "$1: $2 <= $3"; else fail "$1: $2 <= $3 아님"; fi; }
numeq() { if awk -v a="${2:-0}" -v b="${3:-0}" 'BEGIN{exit !(a+0==b+0)}'; then pass "$1: $3"; else fail "$1: expected $2 got $3"; fi; }

DLQ_TOPICS="order.paid.dlq payment.failed.dlq ledger.posted.dlq order.created.dlq inventory.released.dlq"
RETRY_TOPICS="order.paid.retry payment.failed.retry ledger.posted.retry"
topic_end_offset_sum() { # <topic> -> 전체 파티션 끝 오프셋 합
  kafka_x "$KAFKA_BIN/kafka-get-offsets.sh" --bootstrap-server localhost:9092 --topic "$1" | awk -F: '{s+=$3} END{printf "%d", s}'
}
orphan_payments() { psql_db orders "select count(*) from payments p where not exists (select 1 from orders o where o.id = p.order_id)"; }
stuck_idem() { psql_db orders "select count(*) from idempotency_keys where status = 'IN_PROGRESS'"; }
initiated_payments() { psql_db orders "select count(*) from payments where status in ('INITIATED','REFUNDING')"; }

# ---------------------------------------------------------------- 기준선 캡처
if [ -n "$CAPTURE" ]; then
  {
    echo "captured_ms=$(now_ms)"
    for t in $DLQ_TOPICS $RETRY_TOPICS; do echo "offset.$t=$(topic_end_offset_sum "$t")"; done
    echo "orphan_payments=$(orphan_payments)"
    echo "stuck_idempotency=$(stuck_idem)"
    echo "initiated_payments=$(initiated_payments)"
  } > "$CAPTURE"
  echo "baseline saved: $CAPTURE"; cat "$CAPTURE"; exit 0
fi

[ -n "$EVENT" ] && [ -n "$SKU" ] && [ -n "$INITIAL" ] || die "--event --sku --initial 필수 (또는 --capture-baseline)"
case "$EVENT$SKU" in *[!A-Za-z0-9_-]*) die "event/sku 는 [A-Za-z0-9_-] 만";; esac   # SQL/키에 그대로 들어가므로 입력 검증
case "$INITIAL" in ''|*[!0-9]*) die "--initial 은 정수";; esac
bl() { [ -n "$BASELINE" ] && grep "^$1=" "$BASELINE" | cut -d= -f2; }

echo "== verify-invariants cluster=$CLUSTER event=$EVENT sku=$SKU initial=$INITIAL"

# ---------------------------------------------------------------- 정착 대기: outbox 미발송 0 + 컨슈머 lag 0
outbox_unsent() { # 세 DB 의 합
  local s=0 d v
  for d in orders inventory ledger; do v=$(psql_db "$d" "select count(*) from outbox where sent_at is null"); s=$((s + ${v:-0})); done
  echo "$s"
}
total_lag() {
  local g sum=0 l
  for g in settlement-ledger notification-audit inventory-compensation; do
    l=$(kafka_x "$KAFKA_BIN/kafka-consumer-groups.sh" --bootstrap-server localhost:9092 --describe --group "$g" | awk 'NR>1 && $6 ~ /^[0-9]+$/ {s+=$6} END{printf "%d", s}')
    sum=$((sum + ${l:-0}))
  done
  echo "$sum"
}
i=0
while [ "$i" -lt "$SETTLE" ]; do
  if [ "$(outbox_unsent)" = "0" ] && [ "$(total_lag)" = "0" ]; then break; fi
  sleep 3; i=$((i + 3))
done
info "settle: waited ${i}s (limit ${SETTLE}s)"

# ---------------------------------------------------------------- 주문 DB (권위 있는 원천)
IFS='|' read -r PAID_N PAID_QTY PAID_AMT <<EOF2
$(psql_db orders "select count(*), coalesce(sum(quantity),0), coalesce(sum(amount),0) from orders where event_id='$EVENT' and sku='$SKU' and status='PAID'")
EOF2
info "orders by status: $(psql_db orders "select string_agg(status || '=' || n, ', ' order by status) from (select status, count(*) n from orders where event_id='$EVENT' group by status) x")"

# I1 초과판매: 확정 판매 수량 <= 초기 재고
le "I1 oversell: PAID 수량 합(${PAID_QTY}) <= 초기 재고" "${PAID_QTY:-0}" "$INITIAL"

# ---------------------------------------------------------------- Redis
STOCK_KEY="stock:$EVENT:$SKU"
R_STOCK=$(redis_cli get "$STOCK_KEY")
HOLDS=$(redis_cli zrange resv:expiry 0 -1 | awk -F'|' -v k="$STOCK_KEY" '$2==k {s+=$3} END{printf "%d", s}')
if [ -z "$R_STOCK" ]; then fail "I2 redis stock key $STOCK_KEY 없음"; R_STOCK=0; else
  if [ "$R_STOCK" -ge 0 ] 2>/dev/null; then pass "I2 redis 잔여 재고 >= 0: $R_STOCK"; else fail "I2 redis 잔여 재고 < 0: $R_STOCK"; fi
fi
# I3 보존: 잔여 + 판매 + 살아있는 예약(hold) = 초기. 이 값이 초기보다 크면 "응답했던 차감이 사라진 것"(known-limitations 2·3)
SUM3=$(( ${R_STOCK:-0} + ${PAID_QTY:-0} + ${HOLDS:-0} ))
if [ "$SUM3" -eq "$INITIAL" ]; then pass "I3 보존: redis(${R_STOCK}) + PAID(${PAID_QTY}) + 진행중 hold(${HOLDS}) = $SUM3 = 초기($INITIAL)"
else fail "I3 보존 깨짐: redis(${R_STOCK}) + PAID(${PAID_QTY}) + hold(${HOLDS}) = $SUM3 != 초기($INITIAL); 차이 $((SUM3 - INITIAL)) (양수=되살아난 재고/사라진 차감, 음수=사라진 재고(미판매))"; fi
LOST=$((SUM3 - INITIAL))

# ---------------------------------------------------------------- 재고 DB
IFS='|' read -r INV_TOTAL INV_SOLD <<EOF2
$(psql_db inventory "select coalesce(max(total_quantity),0), coalesce(max(sold_quantity),0) from inventory_item where event_id='$EVENT' and sku='$SKU'")
EOF2
IFS='|' read -r CONF_N CONF_QTY <<EOF2
$(psql_db inventory "select count(*), coalesce(sum(quantity),0) from reservation where event_id='$EVENT' and sku='$SKU' and status='CONFIRMED'")
EOF2
eq "I4a 재고 DB sold_quantity = PAID 수량 합" "$PAID_QTY" "${INV_SOLD:-0}"
if [ "${INV_SOLD:-0}" -le "${INV_TOTAL:-0}" ]; then pass "I4b 재고 DB sold(${INV_SOLD}) <= total(${INV_TOTAL})"; else fail "I4b 재고 DB sold(${INV_SOLD}) > total(${INV_TOTAL}) — PG 쪽에서도 초과판매가 보임(제약 없음: known-limitations 2)"; fi
eq "I4c 확정 예약(CONFIRMED) 수량 합 = PAID 수량 합" "$PAID_QTY" "${CONF_QTY:-0}"
psql_db orders "select reservation_id from orders where event_id='$EVENT' and sku='$SKU' and status='PAID' and reservation_id is not null order by 1" > "$TMP/paid_resv.txt"
psql_db inventory "select id from reservation where event_id='$EVENT' and sku='$SKU' and status='CONFIRMED' order by 1" > "$TMP/conf_resv.txt"
N_CONF_NOT_PAID=$(comm -13 "$TMP/paid_resv.txt" "$TMP/conf_resv.txt" | wc -l | tr -d ' ')
N_PAID_NOT_CONF=$(comm -23 "$TMP/paid_resv.txt" "$TMP/conf_resv.txt" | wc -l | tr -d ' ')
eq "I4d 확정됐지만 PAID 가 아닌 예약(환불됐는데 좌석은 팔림 — known-limitations 5)" 0 "$N_CONF_NOT_PAID"
eq "I4e PAID 인데 확정 기록이 없는 예약" 0 "$N_PAID_NOT_CONF"
# 0.2.1 버킷화: inventory_item 은 집계 뷰. 버킷 테이블 직접 확인(Σcapacity=total, Σsold=PAID 수량, sold<=capacity 위반 버킷 0)
IFS='|' read -r BK_N BK_CAP BK_SOLD BK_OVER <<EOF2
$(psql_db inventory "select count(*), coalesce(sum(capacity),0), coalesce(sum(sold),0), count(*) filter (where sold>capacity) from inventory_bucket where event_id='$EVENT' and sku='$SKU'")
EOF2
eq "I4f 버킷 Σcapacity = total_quantity (버킷 ${BK_N}개)" "${INV_TOTAL:-0}" "${BK_CAP:-0}"
eq "I4g 버킷 Σsold = PAID 수량 합" "$PAID_QTY" "${BK_SOLD:-0}"
eq "I4h sold > capacity 인 버킷" 0 "${BK_OVER:-0}"

# ---------------------------------------------------------------- 결제
IFS='|' read -r PAY_OK_PAID PAY_OK_NOTPAID PAY_INIT <<EOF2
$(psql_db orders "select count(*) filter (where p.status='SUCCEEDED' and o.status='PAID'), count(*) filter (where p.status='SUCCEEDED' and o.status<>'PAID'), count(*) filter (where p.status in ('INITIATED','REFUNDING')) from payments p join orders o on o.id=p.order_id where o.event_id='$EVENT'")
EOF2
eq "I5a 결제 SUCCEEDED 수 = PAID 주문 수 (중복/누락 결제 없음)" "$PAID_N" "${PAY_OK_PAID:-0}"
eq "I5b PAID 가 아닌 주문의 SUCCEEDED 결제(돈은 받았는데 주문 실패)" 0 "${PAY_OK_NOTPAID:-0}"
eq "I5c 주문당 결제 행이 2개 이상인 주문(중복 청구 기록)" 0 "$(psql_db orders "select count(*) from (select order_id from payments group by order_id having count(*) > 1) x")"
eq "I5d 결제가 끝나지 않은(INITIATED·REFUNDING) 이 이벤트의 주문" 0 "${PAY_INIT:-0}"
ORPH=$(orphan_payments); STUCK=$(stuck_idem); INITG=$(initiated_payments)
B_ORPH=$(bl orphan_payments); B_STUCK=$(bl stuck_idempotency)
if [ -n "$BASELINE" ]; then
  eq "I5e 시험 중 늘어난 고아 결제(주문 행 없는 payments; known-limitations 4)" 0 "$((ORPH - ${B_ORPH:-0}))"
  eq "I5f 시험 중 늘어난 IN_PROGRESS 로 남은 멱등키" 0 "$((STUCK - ${B_STUCK:-0}))"
else
  info "I5e 고아 결제 총계=$ORPH, 멱등키 IN_PROGRESS=$STUCK (기준선 없음 — 증분 판정 생략)"
fi

# ---------------------------------------------------------------- 장부(원장)
psql_db orders "select id from orders where event_id='$EVENT' and sku='$SKU' and status='PAID' order by 1" > "$TMP/paid_ids.txt"
CSV=$(paste -sd, "$TMP/paid_ids.txt")
IFS='|' read -r J_N J_TOT D_SUM C_SUM PROJ_N <<EOF2
$(printf "with ids as (select unnest(string_to_array('%s', ',')) as oid)\nselect (select count(*) from journal_entry j join ids on j.order_id = ids.oid), (select coalesce(sum(j.total_amount),0) from journal_entry j join ids on j.order_id = ids.oid), (select coalesce(sum(p.amount) filter (where p.direction='D'),0) from ledger_posting p join ids on p.order_id = ids.oid), (select coalesce(sum(p.amount) filter (where p.direction='C'),0) from ledger_posting p join ids on p.order_id = ids.oid), (select count(*) from order_paid_projection pr join ids on pr.order_id = ids.oid);\n" "$CSV" | psql_db_stdin ledger)
EOF2
eq "I6a 분개(journal_entry) 수 = PAID 주문 수" "$PAID_N" "${J_N:-0}"
eq "I6b 투영(order_paid_projection) 수 = PAID 주문 수" "$PAID_N" "${PROJ_N:-0}"
numeq "I6c 차변 합 = PAID 금액 합" "$PAID_AMT" "${D_SUM:-0}"
numeq "I6d 대변 합 = PAID 금액 합" "$PAID_AMT" "${C_SUM:-0}"
numeq "I6e 분개 total_amount 합 = PAID 금액 합 (Ledger Diff)" "$PAID_AMT" "${J_TOT:-0}"
LEDGER_DIFF=$(awk -v a="${D_SUM:-0}" -v b="${C_SUM:-0}" -v p="${PAID_AMT:-0}" 'BEGIN{printf "%.2f", (a-p)}')
info "ledger diff (차변합 - PAID금액합) = $LEDGER_DIFF"
AUD=$(printf "select count(*) from audit_log where topic = 'order.paid' and aggregate_id = any(string_to_array('%s', ','))\n" "$CSV" | psql_db_stdin audit)
eq "I6f 감사 로그(order.paid) 수 = PAID 주문 수" "$PAID_N" "${AUD:-0}"
RECON_DATE=$(date -u '+%Y-%m-%d')
RC=$(curl -ks --max-time 20 "http://$(node_ip w1):30880/api/ledger/reconciliation?date=$RECON_DATE" 2>/dev/null)
info "reconciliation API(UTC $RECON_DATE, 게이트웨이 경유): $(printf '%s' "$RC" | jq -c '{orderCount,projectionTotal,ledgerDebitTotal,ledgerCreditTotal,difference,consistent}' 2>/dev/null || echo 'n/a')  — 대사는 장부 DB 내부 두 표만 비교(known-limitations 1)하므로 I6a~e 가 더 강한 증거"

# ---------------------------------------------------------------- 비동기 정착: outbox / lag / DLQ
UNSENT=$(outbox_unsent)
eq "I7 outbox 미발송(orders+inventory+ledger)" 0 "$UNSENT"
LAG=$(total_lag)
eq "I8 컨슈머 lag 합(settlement-ledger, notification-audit, inventory-compensation)" 0 "$LAG"
DLQ_TOTAL=0
for t in $DLQ_TOPICS; do
  now=$(topic_end_offset_sum "$t"); b=$(bl "offset.$t"); d=$((now - ${b:-0})); DLQ_TOTAL=$((DLQ_TOTAL + d))
  [ "$d" != 0 ] && info "DLQ $t 증분 $d"
done
if [ -n "$BASELINE" ]; then
  if [ "$DLQ_TOTAL" = 0 ]; then pass "I9 DLQ 증분 0"
  elif [ "$ALLOW_DLQ" = 1 ]; then info "I9 DLQ 증분 $DLQ_TOTAL (--allow-dlq). 주의: retry/dlq 는 컨슈머 그룹 수만큼 부풀려 보일 수 있다(known-limitations O1)"
  else fail "I9 DLQ 증분 $DLQ_TOTAL (O1: 실제 실패 수의 배수일 수 있음)"; fi
else info "I9 DLQ 총 끝 오프셋 합(기준선 없음)=$DLQ_TOTAL"; fi

# ---------------------------------------------------------------- 클라이언트 관측 대조
if [ -n "$CLIENT201" ]; then
  if [ "$CLIENT201" = "$PAID_N" ]; then pass "I10 클라이언트 201 수($CLIENT201) = DB PAID 수($PAID_N)"
  elif [ "$PAID_N" -lt "$CLIENT201" ]; then fail "I10 클라이언트가 성공(201)으로 확인한 $CLIENT201 건 중 DB PAID 는 $PAID_N — 응답한 성공이 저장소에 없다"
  else info "I10 DB PAID($PAID_N) > 클라이언트 201($CLIENT201): 서버는 처리했지만 클라이언트가 성공 응답을 못 받은 주문 $((PAID_N - CLIENT201))건(타임아웃/503 재시도 중 등)"; fi
fi
if [ -n "$KEYS_FILE" ] && [ -s "$KEYS_FILE" ]; then
  KEYS_CSV=$(sort -u "$KEYS_FILE" | paste -sd, -)
  psql_db_stdin orders > "$TMP/keystate.txt" <<EOF2
with k as (select unnest(string_to_array('$KEYS_CSV', ',')) as key)
select coalesce(o.status, 'NO_ORDER_ROW') || '/' || coalesce(i.status, 'NO_IDEM_ROW'), count(*)
from k left join orders o on o.idempotency_key = k.key left join idempotency_keys i on i.idempotency_key = k.key
group by 1 order by 1;
EOF2
  info "응답 미확인 키 $(sort -u "$KEYS_FILE" | wc -l | tr -d ' ')개의 서버 상태(주문상태/멱등키상태 -> 개수): $(tr '\n' ' ' < "$TMP/keystate.txt")"
fi

# ---------------------------------------------------------------- 요약
echo
printf 'SUMMARY oversell=%s duplicate_charge_rows=%s ledger_diff=%s redis_conservation_delta=%s\n' \
  "$([ "${PAID_QTY:-0}" -gt "$INITIAL" ] && echo "$((PAID_QTY - INITIAL))" || echo 0)" \
  "$(psql_db orders "select count(*) from (select order_id from payments group by order_id having count(*) > 1) x")" "$LEDGER_DIFF" "$LOST"
if [ -n "$JSON_OUT" ]; then
  jq -n --arg event "$EVENT" --arg sku "$SKU" --argjson initial "$INITIAL" --argjson paid_n "${PAID_N:-0}" --argjson paid_qty "${PAID_QTY:-0}" \
    --arg paid_amt "${PAID_AMT:-0}" --argjson redis_stock "${R_STOCK:-0}" --argjson holds "${HOLDS:-0}" --argjson conservation_delta "$LOST" \
    --argjson inv_sold "${INV_SOLD:-0}" --argjson inv_total "${INV_TOTAL:-0}" --argjson journal_n "${J_N:-0}" --arg debit "${D_SUM:-0}" --arg credit "${C_SUM:-0}" \
    --argjson unsent "$UNSENT" --argjson lag "$LAG" --argjson dlq_delta "$DLQ_TOTAL" --argjson failed "$FAILED" \
    '{event:$event,sku:$sku,initial:$initial,paid_orders:$paid_n,paid_qty:$paid_qty,paid_amount:$paid_amt,redis_stock:$redis_stock,redis_holds:$holds,redis_conservation_delta:$conservation_delta,inventory_db:{sold:$inv_sold,total:$inv_total},ledger:{journals:$journal_n,debit:$debit,credit:$credit},outbox_unsent:$unsent,consumer_lag:$lag,dlq_delta:$dlq_delta,any_fail:($failed==1)}' > "$JSON_OUT"
fi
if [ "$FAILED" -ne 0 ]; then echo "RESULT FAIL"; exit 1; fi
echo "RESULT PASS"
