#!/usr/bin/env bash
# 부하 발생기(k6)와 VM 이 같은 호스트 CPU 를 나눠 쓰므로, 시험 중 호스트 CPU 를 5초 간격으로 기록한다(읽기 전용).
#   host-sampler.sh --out FILE [--pid K6PID] [--interval 5] [--stop-file F]
# 열: epoch_ms  host_user%  host_sys%  host_idle%  k6_cpu%(코어 1개=100)  k6_rss_MB  vm_cpu%(Virtualization 프로세스 합, 코어 1개=100)  load1
# shellcheck source=lib.sh
. "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
OUT=""; PID=""; INT=5; STOP=""
while [ $# -gt 0 ]; do
  case "$1" in --out) OUT="$2"; shift 2;; --pid) PID="$2"; shift 2;; --interval) INT="$2"; shift 2;; --stop-file) STOP="$2"; shift 2;; *) die "unknown $1";; esac
done
[ -n "$OUT" ] || die "--out 필요"
printf 'epoch_ms\thost_user\thost_sys\thost_idle\tk6_cpu\tk6_rss_mb\tvm_cpu\tload1\n' > "$OUT"
while :; do
  cpu=$(top -l 2 -n 0 -s 1 2>/dev/null | grep 'CPU usage' | tail -1 | sed 's/[^0-9. ]//g' | awk '{printf "%s\t%s\t%s", $1,$2,$3}')
  k6=""; [ -n "$PID" ] && k6=$(ps -p "$PID" -o %cpu=,rss= 2>/dev/null | awk '{printf "%s\t%.0f", $1, $2/1024}')
  [ -z "$k6" ] && k6="\t"
  vm=$(ps -axo pcpu,comm | awk '/Virtualization.VirtualMachine/ {s+=$1} END{printf "%.1f", s}')
  load=$(sysctl -n vm.loadavg | awk '{print $2}')
  printf '%s\t%b\t%b\t%s\t%s\n' "$(now_ms)" "$cpu" "$k6" "$vm" "$load" >> "$OUT"
  [ -n "$STOP" ] && [ -e "$STOP" ] && break
  [ -n "$PID" ] && ! kill -0 "$PID" 2>/dev/null && break
  sleep "$INT"
done
