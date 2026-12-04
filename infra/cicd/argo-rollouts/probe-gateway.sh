#!/usr/bin/env bash
# Usage: probe-gateway.sh <logfile> [node-ip] [interval-sec]   (Ctrl-C/SIGTERM 로 종료)
# 게이트웨이 NodePort(HTTPS 30843) 경유 GET /api/catalog/events 를 interval 마다 호출해
# "epoch_ms http_code time_total" 한 줄씩 기록한다. 롤백 드릴 동안의 사용자 체감 실패 응답 수 집계용.
set -u
LOG="${1:?logfile}"; IP="${2:-192.168.67.33}"; INT="${3:-1}"
: > "$LOG"
while :; do
  ts=$(python3 -c 'import time;print(int(time.time()*1000))')
  out=$(curl -ks -o /dev/null -m 3 -w '%{http_code} %{time_total}' "https://$IP:30843/api/catalog/events") || out="000 3.000"
  echo "$ts $out" >> "$LOG"
  sleep "$INT"
done
