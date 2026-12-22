#!/usr/bin/env bash
# Usage: infra/k8s/scripts/smoke.sh <dev|prod|staging>
#   Phase 2 배포 E2E 스모크. macOS 호스트에서 edge-gateway NodePort(HTTPS 30843 / HTTP 30880)로 curl 하고,
#   내부 확인(재고 적재·Redis·PG·Kafka)은 kubectl 로 한다. 각 단계는 'PASS <id>: ...' / 'FAIL <id>: ...' 로 출력하고
#   FAIL 이 하나라도 있으면 exit 1. 재실행 가능(고유 userId/Idempotency-Key 를 매번 새로 만든다; 재고는 리셋).
#   bash 3.2(macOS) 호환. 필요 도구: kubectl curl jq (python3 불필요).
set -uo pipefail

CLUSTER="${1:-}"
case "$CLUSTER" in dev|staging|prod) ;; *) echo "usage: $0 <dev|prod|staging>" >&2; exit 2 ;; esac
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
KUBECONFIG_FILE="${KUBECONFIG_FILE:-$REPO_ROOT/infra/cluster/kubeconfig/$CLUSTER.yaml}"
IPS_ENV="$REPO_ROOT/infra/cluster/.state/ips.env"
for c in kubectl curl jq; do command -v "$c" >/dev/null || { echo "ERROR: $c required" >&2; exit 2; }; done
[ -f "$KUBECONFIG_FILE" ] || { echo "ERROR: kubeconfig $KUBECONFIG_FILE not found" >&2; exit 2; }

kc() { kubectl --kubeconfig "$KUBECONFIG_FILE" "$@"; }
NODE_IP="${NODE_IP:-$(grep "^${CLUSTER}-w1=" "$IPS_ENV" | cut -d= -f2)}"
[ -n "$NODE_IP" ] || { echo "ERROR: ${CLUSTER}-w1 IP not found in $IPS_ENV" >&2; exit 2; }
HTTPS="https://$NODE_IP:30843"
HTTP="http://$NODE_IP:30880"
EVENT="${SMOKE_EVENT:-evt-1001}"
SKU="${SMOKE_SKU:-VIP}"
RUN="$(date +%s)-$$"
FAILED=0
PF_PIDS=""
TMP="$(mktemp -d)"
cleanup() { for p in $PF_PIDS; do kill "$p" 2>/dev/null; done; rm -rf "$TMP"; }
trap cleanup EXIT

pass() { printf 'PASS %s\n' "$*"; }
fail() { printf 'FAIL %s\n' "$*"; FAILED=1; }
note() { printf 'INFO %s\n' "$*"; }
check_eq() { if [ "$2" = "$3" ]; then pass "$1: $3"; else fail "$1: expected '$2' got '$3'"; fi; }
check_ge() { if [ "${3:-0}" -ge "$2" ] 2>/dev/null; then pass "$1: $3 (>= $2)"; else fail "$1: expected >= $2 got '${3:-}'"; fi; }
# 조건이 참이 될 때까지 폴링: wait_for <timeout-sec> <command...>
wait_for() { local t="$1" i=0; shift; while [ "$i" -lt "$t" ]; do if "$@" >/dev/null 2>&1; then return 0; fi; sleep 2; i=$((i + 2)); done; return 1; }

# ------------------------------------------------------------------ helpers
pg_primary() { kc -n data get cluster.postgresql.cnpg.io pg-main -o 'jsonpath={.status.currentPrimary}'; }
psql_db() { # <db> <sql>
  kc -n data exec "$(pg_primary)" -c postgres -- psql -U postgres -d "$1" -Atc "$2" 2>/dev/null
}
redis_master_pod() {
  kc -n data exec redis-0 -c sentinel -- redis-cli -p 26379 sentinel get-master-addr-by-name mymaster 2>/dev/null | head -n 1 | cut -d. -f1
}
# shellcheck disable=SC2016  # $REDIS_PASSWORD 는 컨테이너 안에서 확장되어야 한다
redis_cli() { kc -n data exec "$(redis_master_pod)" -c redis -- sh -c 'REDISCLI_AUTH="$REDIS_PASSWORD" redis-cli "$@"' sh "$@" 2>/dev/null | tr -d '\r'; }
KAFKA_BIN=/opt/kafka/bin
kafka_x() { kc -n data exec kafka-main-dual-0 -c kafka -- "$@" 2>/dev/null; }

# 파드 :8081 메트릭을 API 서버 pod proxy 로 읽는다(포트포워드 불필요)
pod_metric_sum() { # <app-label> <metric-ERE>
  local sum=0 pod v
  for pod in $(kc -n ticketing get pods -l "app.kubernetes.io/name=$1" -o 'jsonpath={.items[*].metadata.name}'); do
    v=$(kc get --raw "/api/v1/namespaces/ticketing/pods/$pod:8081/proxy/actuator/prometheus" 2>/dev/null \
        | grep -E "$2" | awk '{s+=$NF} END{printf "%d", s}')
    sum=$((sum + ${v:-0}))
  done
  echo "$sum"
}

PF_PORT=""
port_forward() { # <svc> <remote-port>  -> PF_PORT
  PF_PORT=$((20000 + RANDOM % 20000))
  kc -n ticketing port-forward "svc/$1" "$PF_PORT:$2" >"$TMP/pf-$1.log" 2>&1 &
  PF_PIDS="$PF_PIDS $!"
  wait_for 20 curl -s -o /dev/null --max-time 2 "http://127.0.0.1:$PF_PORT/"
  return 0
}

echo "== smoke $CLUSTER  node=$NODE_IP  event=$EVENT sku=$SKU  run=$RUN"

# ------------------------------------------------------------------ 1. 배포 상태
BAD=""
for d in edge-gateway queue-service catalog-search-service inventory-lock-service order-payment-service settlement-ledger-service notification-audit-worker; do
  # Argo Rollouts 로 전환된 서비스(prod catalog)는 Deployment 가 0 replicas 로 남으므로 Rollout 의 Healthy/availableReplicas 로 판정한다.
  # (Deployment 0/0 을 "Ready" 로 오판하지 않도록 Rollout 이 존재하면 반드시 Rollout 경로만 사용)
  if kc -n ticketing get rollout "$d" >/dev/null 2>&1; then
    want=$(kc -n ticketing get rollout "$d" -o 'jsonpath={.spec.replicas}' 2>/dev/null)
    ready=$(kc -n ticketing get rollout "$d" -o 'jsonpath={.status.availableReplicas}' 2>/dev/null)
    phase=$(kc -n ticketing get rollout "$d" -o 'jsonpath={.status.phase}' 2>/dev/null)
    if [ "${ready:-0}" != "$want" ] || [ -z "$want" ] || [ "$want" = "0" ] || [ "$phase" != "Healthy" ]; then BAD="$BAD $d(rollout ${ready:-0}/${want:-?} $phase)"; fi
    continue
  fi
  want=$(kc -n ticketing get deploy "$d" -o 'jsonpath={.spec.replicas}' 2>/dev/null)
  ready=$(kc -n ticketing get deploy "$d" -o 'jsonpath={.status.readyReplicas}' 2>/dev/null)
  if [ "${ready:-0}" != "$want" ] || [ -z "$want" ]; then BAD="$BAD $d(${ready:-0}/${want:-?})"; fi
done
if [ -z "$BAD" ]; then pass "deploy.ready: 7/7 workloads Ready (Deployment 또는 Rollout)"; else fail "deploy.ready: not Ready ->$BAD"; fi

# ------------------------------------------------------------------ 2. 카탈로그 (캐시 미스 -> 히트)
# TS-135: 엣지 nginx 가 같은 URL 을 1초간 캐시한다(키 = 쿼리 포함 URI). 아래 두 요청은 쿼리를 달리해 반드시 catalog 까지 보낸다.
redis_cli del catalog:events >/dev/null
miss0=$(pod_metric_sum catalog-search-service '^catalog_cache_total\{.*result="miss"')
hit0=$(pod_metric_sum catalog-search-service '^catalog_cache_total\{.*result="hit"')
code=$(curl -ks -o "$TMP/cat1.json" -w '%{http_code} %{time_total}' --max-time 15 "$HTTPS/api/catalog/events?smoke=$$-1")
check_eq catalog.list.first.status 200 "${code%% *}"
check_ge catalog.list.events-in-body 1 "$(jq 'length' "$TMP/cat1.json" 2>/dev/null)"
check_eq catalog.list.contains-$EVENT true "$(jq --arg e "$EVENT" 'any(.[]; .id == $e or .eventId == $e)' "$TMP/cat1.json" 2>/dev/null)"
check_eq catalog.cache.key-populated-after-miss 1 "$(redis_cli exists catalog:events)"
miss1=$(pod_metric_sum catalog-search-service '^catalog_cache_total\{.*result="miss"')
check_ge catalog.cache.miss-counter-delta 1 "$((miss1 - miss0))"
code2=$(curl -ks -o "$TMP/cat2.json" -w '%{http_code} %{time_total}' --max-time 15 "$HTTPS/api/catalog/events?smoke=$$-2")
check_eq catalog.list.second.status 200 "${code2%% *}"
hit1=$(pod_metric_sum catalog-search-service '^catalog_cache_total\{.*result="hit"')
check_ge catalog.cache.hit-counter-delta 1 "$((hit1 - hit0))"
if cmp -s "$TMP/cat1.json" "$TMP/cat2.json"; then pass "catalog.cache.same-body-miss-vs-hit"; else fail "catalog.cache.same-body-miss-vs-hit"; fi
note "catalog latency miss=${code#* }s hit=${code2#* }s"
# 엣지 캐시: 한 연결로 6번 부르면 같은 파드에서 HIT 이 나와야 하고, 404 는 저장되지 않아야 한다
u="$HTTP/api/catalog/events?smoke=$$-edge"; n="$HTTP/api/catalog/events/none-$$"
check_ge catalog.edge-cache.hits-of-6 4 "$(curl -s -D - -o /dev/null -o /dev/null -o /dev/null -o /dev/null -o /dev/null -o /dev/null --max-time 15 "$u" "$u" "$u" "$u" "$u" "$u" | grep -ci '^x-cache: hit')"
check_eq catalog.edge-cache.404-not-cached 0 "$(curl -s -D - -o /dev/null -o /dev/null -o /dev/null --max-time 15 "$n" "$n" "$n" | grep -ci '^x-cache: hit')"
check_eq catalog.http-nodeport.status 200 "$(curl -s -o /dev/null -w '%{http_code}' --max-time 10 "$HTTP/api/catalog/events")"

# ------------------------------------------------------------------ 3. 재고 적재 (내부 API, 게이트웨이 비노출)
check_eq gateway.internal-api-not-exposed 404 "$(curl -ks -o /dev/null -w '%{http_code}' --max-time 10 -X POST -H 'Content-Type: application/json' -d '{}' "$HTTPS/internal/inventory/stock")"
port_forward inventory-lock-service 8080
INV="http://127.0.0.1:$PF_PORT"
code=$(curl -s -o "$TMP/stock.json" -w '%{http_code}' --max-time 15 -X POST -H 'Content-Type: application/json' \
  -d "{\"eventId\":\"$EVENT\",\"sku\":\"$SKU\",\"quantity\":100,\"unitPrice\":220000.00}" "$INV/internal/inventory/stock")
check_eq inventory.stock.load.status 200 "$code"
check_eq inventory.stock.available 100 "$(curl -s --max-time 10 "$INV/internal/inventory/stock/$EVENT/$SKU" | jq -r '.available')"

# ------------------------------------------------------------------ 4. 대기열 입장 -> 토큰
USER_ID="smoke-$RUN"
code=$(curl -ks -o "$TMP/enter.json" -w '%{http_code}' --max-time 15 -X POST -H 'Content-Type: application/json' \
  -d "{\"userId\":\"$USER_ID\"}" "$HTTPS/api/queue/$EVENT/enter")
check_eq queue.enter.status 200 "$code"
TICKET=$(jq -r '.ticketId // empty' "$TMP/enter.json")
if [ -n "$TICKET" ]; then pass "queue.enter.ticketId: $TICKET rank=$(jq -r '.rank' "$TMP/enter.json")"; else fail "queue.enter.ticketId: missing ($(cat "$TMP/enter.json"))"; fi
TOKEN=""
i=0
while [ "$i" -lt 40 ] && [ -n "$TICKET" ]; do
  curl -ks --max-time 10 "$HTTPS/api/queue/$EVENT/status?ticketId=$TICKET" >"$TMP/status.json"
  if [ "$(jq -r '.admitted' "$TMP/status.json" 2>/dev/null)" = "true" ]; then TOKEN=$(jq -r '.admissionToken // empty' "$TMP/status.json"); break; fi
  sleep 1; i=$((i + 1))
done
if [ -n "$TOKEN" ]; then pass "queue.status.admitted-with-token: after ${i}s (token ${#TOKEN} chars)"; else fail "queue.status.admitted-with-token: not admitted in 40s ($(cat "$TMP/status.json" 2>/dev/null))"; fi

# ------------------------------------------------------------------ 5. 주문 (멱등성 / 토큰 검증)
KEY="smoke-key-$RUN"
BODY="{\"eventId\":\"$EVENT\",\"sku\":\"$SKU\",\"quantity\":2,\"amount\":440000.00,\"currency\":\"KRW\",\"userId\":\"$USER_ID\"}"
check_eq order.without-token.status 403 "$(curl -ks -o /dev/null -w '%{http_code}' --max-time 15 -X POST -H 'Content-Type: application/json' -H "Idempotency-Key: $KEY-notoken" -d "$BODY" "$HTTPS/api/orders")"
check_eq order.invalid-token.status 403 "$(curl -ks -o /dev/null -w '%{http_code}' --max-time 15 -X POST -H 'Content-Type: application/json' -H "Idempotency-Key: $KEY-badtoken" -H 'X-Admission-Token: not.a.token' -d "$BODY" "$HTTPS/api/orders")"
code=$(curl -ks -o "$TMP/order1.json" -D "$TMP/order1.hdr" -w '%{http_code}' --max-time 30 -X POST -H 'Content-Type: application/json' \
  -H "Idempotency-Key: $KEY" -H "X-Admission-Token: $TOKEN" -d "$BODY" "$HTTPS/api/orders")
check_eq order.create.status 201 "$code"
ORDER_ID=$(jq -r '.orderId // empty' "$TMP/order1.json")
check_eq order.create.body-status PAID "$(jq -r '.status' "$TMP/order1.json")"
code=$(curl -ks -o "$TMP/order2.json" -D "$TMP/order2.hdr" -w '%{http_code}' --max-time 30 -X POST -H 'Content-Type: application/json' \
  -H "Idempotency-Key: $KEY" -H "X-Admission-Token: $TOKEN" -d "$BODY" "$HTTPS/api/orders")
check_eq order.replay.status 201 "$code"
check_eq order.replay.header-Idempotent-Replay true "$(grep -i '^idempotent-replay:' "$TMP/order2.hdr" | tr -d '\r' | awk '{print tolower($2)}')"
if [ -n "$ORDER_ID" ] && [ "$(jq -r '.orderId' "$TMP/order2.json")" = "$ORDER_ID" ]; then pass "order.replay.same-orderId: $ORDER_ID"; else fail "order.replay.same-orderId"; fi
check_eq order.reuse-key-different-body.status 422 "$(curl -ks -o /dev/null -w '%{http_code}' --max-time 15 -X POST -H 'Content-Type: application/json' -H "Idempotency-Key: $KEY" -H "X-Admission-Token: $TOKEN" -d "${BODY/\"quantity\":2/\"quantity\":3}" "$HTTPS/api/orders")"
check_eq order.get.status 200 "$(curl -ks -o "$TMP/order-get.json" -w '%{http_code}' --max-time 15 "$HTTPS/api/orders/$ORDER_ID")"
check_eq inventory.stock.after-order 98 "$(curl -s --max-time 10 "$INV/internal/inventory/stock/$EVENT/$SKU" | jq -r '.available')"

# ------------------------------------------------------------------ 6. 비동기 경로: Outbox -> Kafka -> 원장/감사
if [ -n "$ORDER_ID" ]; then
  outbox_state() { psql_db orders "select count(*) filter (where sent_at is not null) || '/' || count(*) from outbox where aggregate_id='$ORDER_ID'"; }
  i=0; while [ "$i" -lt 60 ] && [ "$(outbox_state)" != "2/2" ]; do sleep 2; i=$((i + 2)); done
  check_eq outbox.order-events-sent "2/2" "$(outbox_state)"
  check_eq outbox.global-unsent-backlog 0 "$(psql_db orders 'select count(*) from outbox where sent_at is null')"
  check_eq db.orders.row-for-order 1 "$(psql_db orders "select count(*) from orders where id='$ORDER_ID'")"
  check_eq db.orders.rows-for-idempotency-key 1 "$(psql_db orders "select count(*) from orders where idempotency_key='$KEY'")"
  check_eq db.payments.succeeded 1 "$(psql_db orders "select count(*) from payments where order_id='$ORDER_ID' and status='SUCCEEDED'")"

  ledger_has() { [ "$(psql_db ledger "select count(*) from journal_entry where order_id='$ORDER_ID'")" = "1" ]; }
  i=0; while [ "$i" -lt 60 ]; do ledger_has && break; sleep 2; i=$((i + 2)); done
  check_eq db.ledger.journal_entry-for-order 1 "$(psql_db ledger "select count(*) from journal_entry where order_id='$ORDER_ID'")"
  check_eq db.ledger.balanced-postings 2 "$(psql_db ledger "select count(distinct direction) from ledger_posting where order_id='$ORDER_ID'")"
  PAID_DATE=$(psql_db ledger "select paid_date from order_paid_projection where order_id='$ORDER_ID'")
  note "ledger paid_date=$PAID_DATE"
  code=$(curl -ks -o "$TMP/recon.json" -w '%{http_code}' --max-time 20 "$HTTPS/api/ledger/reconciliation?date=$PAID_DATE")
  check_eq ledger.reconciliation.status 200 "$code"
  check_ge ledger.reconciliation.orderCount 1 "$(jq -r '.orderCount' "$TMP/recon.json")"
  check_eq ledger.reconciliation.consistent true "$(jq -r '.consistent' "$TMP/recon.json")"
  note "reconciliation: $(jq -c '{date,orderCount,projectionTotal,ledgerDebitTotal,ledgerCreditTotal,difference,consistent}' "$TMP/recon.json")"

  audit_n() { psql_db audit "select count(*) from audit_log where aggregate_id='$ORDER_ID'"; }
  i=0; while [ "$i" -lt 60 ] && [ "$(audit_n)" -lt 2 ] 2>/dev/null; do sleep 2; i=$((i + 2)); done
  check_ge db.audit.audit_log-rows-for-order 2 "$(audit_n)"
  note "audit event types: $(psql_db audit "select string_agg(event_type, ',' order by id) from audit_log where aggregate_id='$ORDER_ID'")"
else
  fail "async.skipped: no orderId"
fi
note "row counts: orders=$(psql_db orders 'select count(*) from orders') outbox(orders-db)=$(psql_db orders 'select count(*) from outbox') journal_entry=$(psql_db ledger 'select count(*) from journal_entry') audit_log=$(psql_db audit 'select count(*) from audit_log')"

# ------------------------------------------------------------------ 7. Kafka 컨슈머 그룹 lag
total_lag() {
  local g sum=0 l
  for g in settlement-ledger notification-audit inventory-compensation; do
    l=$(kafka_x "$KAFKA_BIN/kafka-consumer-groups.sh" --bootstrap-server localhost:9092 --describe --group "$g" | awk 'NR>1 && $6 ~ /^[0-9]+$/ {s+=$6} END{printf "%d", s}')
    sum=$((sum + ${l:-0}))
  done
  echo "$sum"
}
i=0; while [ "$i" -lt 40 ] && [ "$(total_lag)" != "0" ]; do sleep 2; i=$((i + 2)); done
check_eq kafka.consumer-lag.total 0 "$(total_lag)"
for g in settlement-ledger notification-audit inventory-compensation; do
  kafka_x "$KAFKA_BIN/kafka-consumer-groups.sh" --bootstrap-server localhost:9092 --describe --group "$g" | awk -v g="$g" 'NR>1 && $1==g {t[$2]+=$6; n[$2]++} END{for (k in t) printf "INFO lag %s %s partitions=%d lag=%d\n", g, k, n[k], t[k]}' | sort
done
note "settlement-ledger group state line: $(kafka_x "$KAFKA_BIN/kafka-consumer-groups.sh" --bootstrap-server localhost:9092 --describe --group settlement-ledger --state | tail -n 1 | tr -s ' ')"

echo
if [ "$FAILED" -ne 0 ]; then echo "RESULT FAIL ($CLUSTER)"; exit 1; fi
echo "RESULT PASS ($CLUSTER)"
