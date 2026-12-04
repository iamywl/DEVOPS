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
