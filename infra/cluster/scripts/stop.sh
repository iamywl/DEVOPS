#!/usr/bin/env bash
# Usage: stop.sh [core|full|<cluster>]   e.g. `stop.sh dev` before a prod load test.
# Gracefully stops VMs (state kept). Restart with 01-vms-up.sh <selector>, then
# run status.sh and check for IP drift.
set -euo pipefail
# shellcheck source=lib.sh
. "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

SEL="${1:-$(saved_profile)}"
require_cmd tart jq
# workers first, control-plane last
for role in worker cp; do
  for n in $(select_nodes "${SEL}"); do
    [ "$(node_field "$n" 3)" = "${role}" ] || continue
    if vm_exists "$n" && vm_running "$n"; then
      log "stopping ${n}"
      tart stop "$n"
    fi
  done
done
log "stopped selector=${SEL}"
