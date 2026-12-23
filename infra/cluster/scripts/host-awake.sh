#!/usr/bin/env bash
# Usage: host-awake.sh start|stop|status  -- 호스트(MacBook) 유휴 슬립 방지(caffeinate). 덮개 닫힘 슬립은 막지 못한다(TS-046).
set -euo pipefail
PIDFILE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/.state/host-awake.pid"
running() { [ -f "${PIDFILE}" ] && kill -0 "$(cat "${PIDFILE}")" 2>/dev/null; }
advice() {
  echo "--- pmset (현재) ---"; pmset -g | grep -E '^ *(sleep|displaysleep|disksleep|powernap|hibernatemode|SleepDisabled|disablesleep)' || true
  cat <<'MSG'
주의: caffeinate -ims 는 '유휴' 슬립만 막는다. 덮개를 닫으면(Clamshell Sleep) 여전히 잠들고 모든 Tart VM 이 함께 멈춘다.
  - 덮개를 닫아도 계속 돌리려면(사용자 결정 필요): sudo pmset -a disablesleep 1   (되돌리기: sudo pmset -a disablesleep 0)
  - 또는 전원 연결 + 외장 디스플레이 연결(클램셸 모드) 상태로 덮개를 닫는다.
  - 이 스크립트는 sudo pmset 을 실행하지 않는다.
  - 깨어난 뒤 절차: scripts/fix-clock.sh -> secops/vault/scripts/init-unseal.sh -> infra/data-ha/scripts/verify.sh prod (HOWTOUSE.md §2)
  - smoke.sh prod 는 evt-1001/VIP 재고를 초기화한다. HOWTOUSE.md §2 의 조건을 만족할 때만 돌린다.
MSG
}
case "${1:-status}" in
  start)
    if running; then echo "already running (pid $(cat "${PIDFILE}"))"; else
      mkdir -p "$(dirname "${PIDFILE}")"; nohup caffeinate -ims >/dev/null 2>&1 & echo $! > "${PIDFILE}"; echo "caffeinate -ims started (pid $!)"; fi
    advice ;;
  stop)
    if running; then kill "$(cat "${PIDFILE}")"; rm -f "${PIDFILE}"; echo stopped; else echo "not running (이 스크립트로 띄운 caffeinate 없음)"; fi ;;
  status)
    if running; then echo "caffeinate: running (pid $(cat "${PIDFILE}"))"; else echo "caffeinate: not started by this script"; fi
    echo "pmset assertions:"; pmset -g assertions | grep -E 'PreventUserIdleSystemSleep|PreventSystemSleep|caffeinate' | head -5 || true
    advice ;;
  *) echo "Usage: $0 start|stop|status" >&2; exit 2 ;;
esac
