#!/usr/bin/env bash
# Usage: 00-preflight.sh [core|full|<cluster>]
# Checks host (Darwin arm64), required CLIs and the RAM budget of the profile.
set -euo pipefail
# shellcheck source=lib.sh
. "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

SEL="${1:-core}"

[ "$(uname -s)" = "Darwin" ] || die "must run on macOS (Darwin); got $(uname -s)"
[ "$(uname -m)" = "arm64" ]  || die "must run on Apple Silicon (arm64); got $(uname -m)"

require_cmd tart kubectl helm ansible-playbook jq expect ssh ssh-keygen ssh-copy-id curl awk

mem_bytes="$(sysctl -n hw.memsize)"
ncpu="$(sysctl -n hw.ncpu)"
phys_gb=$(( mem_bytes / 1024 / 1024 / 1024 ))

printf '\n%-14s %-9s %-7s %5s %7s %8s\n' NODE CLUSTER ROLE VCPU RAM_GB DISK_GB
sum_mem=0; sum_cpu=0; sum_disk=0
for n in $(select_nodes "${SEL}"); do
  c="$(node_field "$n" 2)"; r="$(node_field "$n" 3)"
  v="$(node_field "$n" 4)"; m="$(node_field "$n" 5)"; d="$(node_field "$n" 6)"
  printf '%-14s %-9s %-7s %5s %7s %8s\n' "$n" "$c" "$r" "$v" "$m" "$d"
  sum_mem=$(( sum_mem + m )); sum_cpu=$(( sum_cpu + v )); sum_disk=$(( sum_disk + d ))
done
need=$(( sum_mem + HOST_RESERVE_GB ))
printf '%-14s %-9s %-7s %5s %7s %8s\n' TOTAL - - "${sum_cpu}" "${sum_mem}" "${sum_disk}"
printf '\nselector=%s  host=%sGB RAM / %s cores | VM RAM=%sGB + reserve=%sGB = %sGB\n' \
  "${SEL}" "${phys_gb}" "${ncpu}" "${sum_mem}" "${HOST_RESERVE_GB}" "${need}"
printf 'vCPU overcommit: %s vCPU on %s cores\n' "${sum_cpu}" "${ncpu}"

# disk is thin-provisioned by Tart (sparse); report free space for information
avail_gb="$(df -g "${HOME}" | awk 'NR == 2 { print $4 }')"
# shellcheck disable=SC2016
printf 'free disk on $HOME volume: %sGB (VM disks are sparse; budget=%sGB worst case)\n' "${avail_gb}" "${sum_disk}"

if [ "${need}" -gt "${phys_gb}" ]; then
  die "RAM budget exceeded: ${need}GB needed (VMs + ${HOST_RESERVE_GB}GB host reserve) > ${phys_gb}GB physical. Use profile 'core' or a single cluster."
fi
log "preflight OK"
