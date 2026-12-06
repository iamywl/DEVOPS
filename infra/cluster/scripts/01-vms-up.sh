#!/usr/bin/env bash
# Usage: 01-vms-up.sh [core|full|<cluster>]
# Clone (if absent), size, and start Tart VMs headless; wait for their IPs.
set -euo pipefail
# shellcheck source=lib.sh
. "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

SEL="${1:-core}"
require_cmd tart jq nohup
mkdir_state
case "${SEL}" in core|full) printf '%s\n' "${SEL}" > "${STATE_DIR}/profile" ;; esac

for n in $(select_nodes "${SEL}"); do
  cpu="$(node_field "$n" 4)"; mem_gb="$(node_field "$n" 5)"; disk="$(node_field "$n" 6)"

  if ! vm_exists "$n"; then
    log "clone ${BASE_IMAGE} -> ${n}"
    tart clone "${BASE_IMAGE}" "$n"
  fi

  if vm_running "$n"; then
    log "${n}: already running (cpu/mem/disk not changed while running)"
  else
    # tart set only accepts a larger disk; never shrink
    cur_disk="$(vm_disk_gb "$n")"
    disk_args=""
    if [ "${cur_disk}" -lt "${disk}" ]; then disk_args="--disk-size ${disk}"; fi
    log "${n}: tart set --cpu ${cpu} --memory $(( mem_gb * 1024 )) ${disk_args}"
    # shellcheck disable=SC2086  # disk_args is intentionally word-split
    tart set "$n" --cpu "${cpu}" --memory $(( mem_gb * 1024 )) ${disk_args}

    log "${n}: starting headless (log: ${LOG_DIR}/${n}.log)"
    # shellcheck disable=SC2086  # TART_NET_ARGS is intentionally word-split
    nohup tart run --no-graphics ${TART_NET_ARGS} "$n" >> "${LOG_DIR}/${n}.log" 2>&1 < /dev/null &
    disown || true
  fi

  ip="$(tart ip "$n" --wait 180)" || die "${n}: no IP within 180s, see ${LOG_DIR}/${n}.log"
  log "${n}: ip=${ip}"
done

log "VMs up. Next: scripts/02-ssh-bootstrap.sh ${SEL}"
