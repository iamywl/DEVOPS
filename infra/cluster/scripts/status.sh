#!/usr/bin/env bash
# Usage: status.sh [core|full|<cluster>]  -- VM state, IP drift, node readiness
set -euo pipefail
# shellcheck source=lib.sh
. "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

SEL="${1:-$(saved_profile)}"
require_cmd tart jq
printf '%-14s %-8s %-16s %-16s %s\n' NODE RUNNING RECORDED_IP CURRENT_IP DRIFT
rc=0
for n in $(select_nodes "${SEL}"); do
  rec="$(recorded_ip "$n")"; cur="-"; run="no"
  if vm_exists "$n" && vm_running "$n"; then
    run="yes"; cur="$(tart ip "$n")" || cur="?"
  fi
  d="-"
  if [ -n "${rec}" ] && [ "${cur}" != "-" ] && [ "${cur}" != "${rec}" ]; then d="DRIFT"; rc=1; fi
  printf '%-14s %-8s %-16s %-16s %s\n' "$n" "${run}" "${rec:--}" "${cur}" "${d}"
done
[ "${rc}" -eq 0 ] || warn "IP drift present. See README 'IP drift' before touching the clusters."

# 호스트-VM 시계 차이(호스트 슬립/VM 정지 뒤 VM 시계가 뒤처진다 — TS-046). 2초 초과 시 경고하고 fix-clock.sh 안내.
printf '\n%-14s %s\n' NODE 'HOST-VM CLOCK SKEW (s)'
skew_bad=0
for n in $(select_nodes "${SEL}"); do
  ip="$(recorded_ip "$n")"; [ -n "${ip}" ] || continue
  vm_exists "$n" && vm_running "$n" || continue
  if vt="$(ssh_node "${ip}" 'date -u +%s' 2>/dev/null)"; then
    sk=$(( $(date -u +%s) - vt ))
    flag=""; if [ "${sk#-}" -gt 2 ]; then flag="  <-- WARN (>2s)"; skew_bad=1; fi
    printf '%-14s %s%s\n' "$n" "${sk}" "${flag}"
  else
    printf '%-14s %s\n' "$n" "ssh failed"
  fi
done
[ "${skew_bad}" -eq 0 ] || warn "VM clock skew > 2s. Run scripts/fix-clock.sh ${SEL} (chronyc burst + makestep)."

if command -v kubectl >/dev/null; then
  for c in $(clusters_of "${SEL}"); do
    kc="${KUBECONFIG_DIR}/${c}.yaml"
    [ -f "${kc}" ] || continue
    printf '\n--- %s ---\n' "${c}"
    kubectl --kubeconfig "${kc}" --context "${c}" --request-timeout=10s get nodes -o wide \
      || warn "${c}: API not reachable (VMs stopped?)"
  done
fi
exit "${rc}"
