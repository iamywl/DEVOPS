#!/usr/bin/env bash
# Usage: fix-clock.sh [core|full|<cluster>]  -- 호스트 슬립/VM 정지 뒤 VM 시계를 즉시 교정한다(TS-046).
# chronyd 는 "makestep 1 3"(기본값) 이면 기동 직후 3회 갱신에서만 step 하므로, 깨어난 뒤 수 분~수십 분 뒤처진 시계는
# 수 시간에 걸쳐 slew 될 뿐이다. 절차: chronyc burst(측정 가속) -> chronyc makestep(즉시 step). 읽기 전용 확인 후 교정.
set -euo pipefail
# shellcheck source=lib.sh
. "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
SEL="${1:-$(saved_profile)}"
require_cmd ssh
rc=0
for n in $(select_nodes "${SEL}"); do
  ip="$(recorded_ip "$n")"; [ -n "${ip}" ] || { warn "${n}: no recorded IP"; continue; }
  before="$(( $(date -u +%s) - $(ssh_node "${ip}" 'date -u +%s') ))"
  ssh_node "${ip}" 'sudo chronyc burst 4/4 >/dev/null && sleep 6 && sudo chronyc makestep >/dev/null' || { warn "${n}: chronyc failed"; rc=1; continue; }
  after="$(( $(date -u +%s) - $(ssh_node "${ip}" 'date -u +%s') ))"
  printf '%-14s host-vm skew before=%ss after=%ss\n' "${n}" "${before}" "${after}"
  [ "${after#-}" -le 2 ] || rc=1
done
[ "${rc}" -eq 0 ] || warn "일부 노드가 2초 이내로 수렴하지 않았다. 다시 실행하거나 'chronyc sources' 를 확인."
exit "${rc}"
