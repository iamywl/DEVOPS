#!/usr/bin/env bash
# Usage: observability/scripts/create-order.sh <dev|prod> <traceparent-trace-id(32hex)>
#   infra/k8s/scripts/smoke.sh 의 주문 절차(재고 적재 -> 대기열 입장/토큰 -> 주문)를 재사용하되, 클라이언트가 W3C `traceparent` 를
#   직접 만들어 주문 요청에 실어 보낸다 -> 주문 1건이 처음부터 알려진 trace_id 를 갖는다 (게이트웨이의 OTel 에이전트가 이어 받음).
#   stdout: 마지막 줄에 `ORDER_ID=<uuid> HTTP=<code> T_START=<epoch> T_END=<epoch>`, 응답 원문은 $OUT_DIR 아래에 저장.
set -uo pipefail
CLUSTER="${1:?cluster}"; TID="${2:?trace id}"; OUT="${OUT_DIR:-/dev/null}"
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
KCFG="$REPO_ROOT/infra/cluster/kubeconfig/$CLUSTER.yaml"
NODE_IP="$(grep "^${CLUSTER}-w1=" "$REPO_ROOT/infra/cluster/.state/ips.env" | cut -d= -f2)"
HTTPS="https://$NODE_IP:30843"; EVENT=evt-1001; SKU=VIP; RUN="$(date +%s)-$$"
kc() { kubectl --kubeconfig "$KCFG" "$@"; }
mkdir -p "$OUT"
PF=$((20000 + RANDOM % 20000))
kc -n ticketing port-forward svc/inventory-lock-service "$PF:8080" >/dev/null 2>&1 & PFPID=$!
trap 'kill $PFPID 2>/dev/null' EXIT
for i in $(seq 1 20); do curl -s -o /dev/null --max-time 2 "http://127.0.0.1:$PF/" && break; sleep 1; done
curl -s --max-time 15 -X POST -H 'Content-Type: application/json' -d "{\"eventId\":\"$EVENT\",\"sku\":\"$SKU\",\"quantity\":100,\"unitPrice\":220000.00}" "http://127.0.0.1:$PF/internal/inventory/stock" > "$OUT/01-stock-load.json"
USER_ID="trace-$RUN"
curl -ks --max-time 15 -X POST -H 'Content-Type: application/json' -d "{\"userId\":\"$USER_ID\"}" "$HTTPS/api/queue/$EVENT/enter" > "$OUT/02-queue-enter.json"
TICKET=$(jq -r '.ticketId // empty' "$OUT/02-queue-enter.json"); TOKEN=""
for i in $(seq 1 40); do
  curl -ks --max-time 10 "$HTTPS/api/queue/$EVENT/status?ticketId=$TICKET" > "$OUT/03-queue-status.json"
  [ "$(jq -r '.admitted' "$OUT/03-queue-status.json")" = "true" ] && { TOKEN=$(jq -r '.admissionToken // empty' "$OUT/03-queue-status.json"); break; }
  sleep 1
done
# 토큰 값은 증빙 파일에서 가린다
jq '.admissionToken = "<redacted>"' "$OUT/03-queue-status.json" > "$OUT/03-queue-status.json.tmp" && mv "$OUT/03-queue-status.json.tmp" "$OUT/03-queue-status.json"
SPAN=$(openssl rand -hex 8)
KEY="trace-key-$RUN"
BODY="{\"eventId\":\"$EVENT\",\"sku\":\"$SKU\",\"quantity\":2,\"amount\":440000.00,\"currency\":\"KRW\",\"userId\":\"$USER_ID\"}"
T_START=$(date +%s)
CODE=$(curl -ks -o "$OUT/04-order-response.json" -D "$OUT/04-order-response.headers" -w '%{http_code}' --max-time 30 -X POST \
  -H 'Content-Type: application/json' -H "Idempotency-Key: $KEY" -H "X-Admission-Token: $TOKEN" \
  -H "traceparent: 00-$TID-$SPAN-01" -d "$BODY" "$HTTPS/api/orders")
T_END=$(date +%s)
ORDER_ID=$(jq -r '.orderId // empty' "$OUT/04-order-response.json")
curl -ks --max-time 15 -H "traceparent: 00-$TID-$(openssl rand -hex 8)-01" "$HTTPS/api/orders/$ORDER_ID" > "$OUT/05-order-get.json"
echo "request: POST $HTTPS/api/orders  traceparent: 00-$TID-$SPAN-01  Idempotency-Key: $KEY  (token redacted)" > "$OUT/04-order-request.txt"
echo "ORDER_ID=$ORDER_ID HTTP=$CODE T_START=$T_START T_END=$T_END"
