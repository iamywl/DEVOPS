#!/usr/bin/env bash
# TS-042/TS-065 재확인: 주문 trace 가 Kafka 경계를 넘어 한 trace 로 이어지는지 Tempo 에서 판정한다.
# 사용: check-kafka-trace-boundary.sh [trace_id]      (생략 시 최근 15분 내 POST /api/orders 루트 trace 최대 5건을 검사)
# 판정(trace 단위): 한 trace 안에 (a) edge-gateway 스팬 (b) order-payment-service 스팬 (c) kafka 스팬(publish/process: messaging.system=kafka 또는 이름에 'publish'/'process')
#   (d) notification-audit-worker 또는 settlement-ledger-service 의 스팬 이 모두 있어야 CONNECTED. (d) 가 없으면 BROKEN(경계에서 끊김).
# 세 번째 판정 NO_PUBLISH (2026-12-05 기준 변경): 그 trace 가 Kafka 발행 대상이 아니면(order-payment 에 'INSERT … outbox' 스팬도 없고 inventory-lock 스팬도 없음
#   = 4xx 거절, 멱등 재응답(replay) 등) Kafka 스팬이 없는 것이 정상이므로 BROKEN 이 아니라 NO_PUBLISH 로 분류한다(종료코드 0).
#   느슨해진 것이 아니다: outbox INSERT 가 있는데 Kafka 스팬이 없거나, inventory 스팬만 있고 outbox INSERT 가 없으면(= 발행해야 했는데 기록이 없음) 여전히 BROKEN 이다.
#   이전 기준은 이런 trace 도 BROKEN 으로 찍어 거짓 경보였다(예: 재응답 201 trace bd9e0411…).
# 환경: GRAFANA_PW 필수(Grafana 프록시 경유, 인자·파일에 남기지 않음). 의존: curl, python3.
set -euo pipefail
GF="${GRAFANA:-http://192.168.67.28:30300}"; : "${GRAFANA_PW:?GRAFANA_PW 필요}"
get(){ curl -s -u "admin:${GRAFANA_PW}" -G "$GF/api/datasources/proxy/uid/tempo/$1" "${@:2}"; }
export TRACE_ID="${1:-}"
if [[ -z "$TRACE_ID" ]]; then
  NOW=$(date +%s); IDS=$(get api/search --data-urlencode 'q={ resource.service.name="edge-gateway" && span.http.route=~".*orders.*" && kind=server }' \
      --data-urlencode "start=$((NOW-900))" --data-urlencode "end=$NOW" --data-urlencode limit=5 | python3 -c "import json,sys;print(' '.join(t['traceID'] for t in json.load(sys.stdin).get('traces',[])))")
else IDS="$TRACE_ID"; fi
[[ -n "$IDS" ]] || { echo "검사할 trace 없음 (최근 15분 내 주문 없음?)"; exit 2; }
rc=0
for id in $IDS; do
  echo -n "$id  "; get "api/traces/$id" | python3 -c '
import json,sys,os
raw=sys.stdin.read()
try: d=json.loads(raw)
except Exception:
    print("NOT_FOUND (Tempo 에 trace 없음/응답 비JSON):", raw[:80]); sys.exit(1)
svc={}; kafka=0; outbox=False; inv=False
for b in d.get("batches",[]):
    name=next((a["value"].get("stringValue") for a in b["resource"]["attributes"] if a["key"]=="service.name"),"?")
    for ss in b.get("scopeSpans",[]):
        for s in ss["spans"]:
            svc[name]=svc.get(name,0)+1
            if name=="order-payment-service" and "outbox" in s["name"].lower() and s["name"].upper().startswith("INSERT"): outbox=True
            if name=="inventory-lock-service": inv=True
            attrs={a["key"]:a["value"] for a in s.get("attributes",[])}
            if "kafka" in json.dumps(attrs.get("messaging.system",{})) or any(k in s["name"].lower() for k in ("publish","process","receive")): kafka+=1
need_a="edge-gateway" in svc; need_b="order-payment-service" in svc; need_d=any(x in svc for x in ("notification-audit-worker","settlement-ledger-service"))
ok=need_a and need_b and kafka>0 and need_d
nopub=need_b and not outbox and not inv and not ok
v="CONNECTED" if ok else ("NO_PUBLISH" if nopub else "BROKEN   ")
print(v, "services=",svc, "kafka_spans=",kafka, "outbox_insert=",outbox, "inventory_span=",inv)
sys.exit(0 if (ok or nopub) else 1)' || rc=1
done
exit $rc
