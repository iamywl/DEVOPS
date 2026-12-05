#!/usr/bin/env bash
# E4d 보조: 부하·장애 동안 Redis 잔량(stock:*) 과 hold 합을 ~2s 간격으로 기록한다 (가드 효과 vs watchdog 효과 분리용).
#   e4d-redis-sampler.sh <out.tsv> <stop-file>      (읽기 전용: SCAN/GET/ZRANGE)
# shellcheck source=lib.sh
. "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
OUT="$1"; STOP="$2"
while [ ! -e "$STOP" ]; do
  m=$(redis_master_pod 2>/dev/null || echo none)
  if [ "$m" != none ]; then
    r=$(kc -n data exec "$m" -c redis --request-timeout=4s -- sh -c 'export REDISCLI_AUTH="$REDIS_PASSWORD"; for k in $(redis-cli --scan --pattern "stock:*"); do echo "$k=$(redis-cli get $k)"; done' 2>/dev/null | tr -d '\r' | tr '\n' ' ')
  else r=""; fi
  printf '%s\t%s\t%s\n' "$(now_ms)" "$m" "$r" >> "$OUT"
  sleep 1
done
