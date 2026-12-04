#!/usr/bin/env bash
# Usage: destroy.sh --yes [core|full|<cluster>]
# Stops and DELETES the VMs (irreversible), removes kubeconfig + recorded IPs.
set -euo pipefail
# shellcheck source=lib.sh
. "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

YES=0; SEL=""
for a in "$@"; do
  case "$a" in
    --yes) YES=1 ;;
    *) SEL="$a" ;;
  esac
done
SEL="${SEL:-$(saved_profile)}"
require_cmd tart jq

if [ "${YES}" -ne 1 ]; then
  echo "This would DELETE these VMs (and their disks):" >&2
  select_nodes "${SEL}" >&2
  die "refusing without --yes"
fi

for n in $(select_nodes "${SEL}"); do
  if vm_exists "$n"; then
    if vm_running "$n"; then tart stop "$n"; fi
    log "deleting ${n}"
    tart delete "$n"
  fi
  forget_ip "$n"
done
for c in $(clusters_of "${SEL}"); do
  rm -f "${KUBECONFIG_DIR}/${c}.yaml"
done
log "destroyed selector=${SEL}. Re-run scripts/02-ssh-bootstrap.sh after recreating VMs to regenerate the inventory."
