#!/usr/bin/env bash
# E4d 후처리: since.txt 이후 재고·주문·게이트웨이 로그에서 Redis 쓰기 거부(NOREPLICAS)·'redis refused'·INTERNAL_ERROR·DEPENDENCY_UNAVAILABLE 수와
# 쓰기 거부 구간(첫~마지막 NOREPLICAS 로그 시각)을 센다.  사용: e4d-logscan.sh <run dir>
. "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
OUT="${1:?run dir}"; S=$(cat "$OUT/since.txt"); : > "$OUT/logscan.txt"
for app in inventory-lock-service order-payment-service edge-gateway; do
  kc -n ticketing logs -l app.kubernetes.io/name=$app --all-containers=false --since-time="$S" --tail=-1 --max-log-requests=10 --prefix=false 2>/dev/null > "$OUT/log-$app.txt" || true
  echo "## $app lines=$(wc -l < "$OUT/log-$app.txt")  NOREPLICAS=$(grep -c NOREPLICAS "$OUT/log-$app.txt")  'redis refused'=$(grep -c 'redis refused' "$OUT/log-$app.txt")  INTERNAL_ERROR=$(grep -c INTERNAL_ERROR "$OUT/log-$app.txt")  DEPENDENCY_UNAVAILABLE=$(grep -c DEPENDENCY_UNAVAILABLE "$OUT/log-$app.txt")  INVENTORY_UNAVAILABLE=$(grep -c INVENTORY_UNAVAILABLE "$OUT/log-$app.txt")" >> "$OUT/logscan.txt"
done
grep -h NOREPLICAS "$OUT"/log-inventory-lock-service.txt | grep -o '"@timestamp":"[^"]*"' | cut -d'"' -f4 | sort > "$OUT/noreplicas-ts.txt"
python3 -I - "$OUT/noreplicas-ts.txt" >> "$OUT/logscan.txt" <<'PY'
import sys,datetime as d
ts=[d.datetime.fromisoformat(l.strip().replace('Z','+00:00')) for l in open(sys.argv[1]) if l.strip()]
if ts: print(f"write-reject window (NOREPLICAS logs, inventory): first={ts[0].isoformat()} last={ts[-1].isoformat()} span={(ts[-1]-ts[0]).total_seconds():.1f}s n={len(ts)}")
else: print("write-reject window: NOREPLICAS 로그 0건")
PY
cat "$OUT/logscan.txt"
