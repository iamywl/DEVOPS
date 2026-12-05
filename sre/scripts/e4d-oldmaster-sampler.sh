#!/usr/bin/env bash
# 격리형 주입 보조: 고정한 파드(옛 master)를 직접 exec 해 ~1s 간격으로 role·stock:* ·connected_slaves·master_link_status·rejected-write 관련 info 를 기록한다.
#   e4d-oldmaster-sampler.sh <pod> <out.tsv> <stop-file>   (읽기 전용)
. "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
POD="$1"; OUT="$2"; STOP="$3"
while [ ! -e "$STOP" ]; do
  r=$(kc -n data exec "$POD" -c redis --request-timeout=4s -- sh -c 'export REDISCLI_AUTH="$REDIS_PASSWORD"; i=$(redis-cli info replication | tr -d "\r"); echo "role=$(echo "$i" | sed -n "s/^role://p") slaves=$(echo "$i" | sed -n "s/^connected_slaves://p") link=$(echo "$i" | sed -n "s/^master_link_status://p") $(for k in $(redis-cli --scan --pattern "stock:*"); do echo "$k=$(redis-cli get $k)"; done | tr "\n" " ")"' 2>/dev/null | tr -d '\r')
  printf '%s\t%s\t%s\n' "$(now_ms)" "$POD" "${r:-exec-failed}" >> "$OUT"
  sleep 0.5
done
