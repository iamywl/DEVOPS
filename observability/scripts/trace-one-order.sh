#!/usr/bin/env bash
# Usage: observability/scripts/trace-one-order.sh [count=1]
#   prod 에서 주문 1건을 만들고(create-order.sh = smoke.sh 주문 절차 재사용, 클라이언트가 traceparent 부여) 그 trace_id 하나로
#   Tempo / Loki / Prometheus / Hubble / Scouter 를 조회한 응답 원문을 docs/evidence/phase4/trace-<trace_id>/ 에 저장한다.
#   Hubble 은 flow 링버퍼(노드당 약 4k 이벤트, ticketing 에서는 1분 이내로 덮임) 때문에 주문 전에 `observe --follow` 를 띄워 둔다.
set -uo pipefail
N="${1:-1}"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
PLAT="$ROOT/infra/cluster/kubeconfig/platform.yaml"; PROD="$ROOT/infra/cluster/kubeconfig/prod.yaml"
export GRAFANA_PW="$(kubectl --kubeconfig "$PLAT" -n monitoring get secret grafana-admin -o jsonpath='{.data.admin-password}' | base64 -d)"
PFPIDS=""; trap 'for p in $PFPIDS; do kill $p 2>/dev/null; done' EXIT
kubectl --kubeconfig "$PLAT" -n observability port-forward svc/scouter-server-http 36180:6180 >/dev/null 2>&1 & PFPIDS="$PFPIDS $!"
kubectl --kubeconfig "$PROD" -n kube-system port-forward svc/hubble-relay 34245:80 >/dev/null 2>&1 & PFPIDS="$PFPIDS $!"
sleep 4
for i in $(seq 1 "$N"); do
  TID="$(openssl rand -hex 16)"; DIR="$ROOT/docs/evidence/phase4/trace-$TID"; mkdir -p "$DIR"
  hubble observe --server localhost:34245 --namespace ticketing --follow --since 1s -o jsonpb > "$DIR/hubble-flows-raw.jsonl" 2>"$DIR/hubble-observe.stderr" & HPID=$!
  sleep 2
  LINE="$(OUT_DIR="$DIR" "$ROOT/observability/scripts/create-order.sh" prod "$TID" | tail -1)"
  echo "$LINE" | tee "$DIR/order-result.txt"
  eval "$(echo "$LINE" | tr ' ' '\n' | grep -E '^(ORDER_ID|HTTP|T_START|T_END)=' | sed 's/^/export /')"
  sleep 25; kill "$HPID" 2>/dev/null; wait "$HPID" 2>/dev/null
  python3 -I "$ROOT/observability/scripts/trace_pillars.py" "$DIR" "$TID" "$ORDER_ID" "$T_START" "$T_END" "$DIR/hubble-flows-raw.jsonl" > "$DIR/summary.stdout" 2>&1
  echo "== trace $TID order $ORDER_ID -> $DIR"; python3 -I -c "import json,sys; print(json.dumps(json.load(open('$DIR/summary.json')), ensure_ascii=False, indent=1))" | head -120
done
