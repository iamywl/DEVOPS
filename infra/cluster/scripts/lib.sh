#!/usr/bin/env bash
# Shared helpers. Source only; bash 3.2 (macOS) compatible: no associative
# arrays, no mapfile, no ${var,,}. Never hide stderr.
# shellcheck disable=SC2034  # variables are consumed by the sourcing scripts

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CLUSTER_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
CLUSTERS_CONF="${CLUSTER_DIR}/clusters.conf"
NETWORKS_CONF="${CLUSTER_DIR}/networks.conf"
STATE_DIR="${CLUSTER_DIR}/.state"
LOG_DIR="${STATE_DIR}/logs"
IPS_ENV="${STATE_DIR}/ips.env"
SSH_KEY="${STATE_DIR}/id_ed25519"
KUBECONFIG_DIR="${CLUSTER_DIR}/kubeconfig"
INVENTORY="${CLUSTER_DIR}/ansible/inventory/hosts.ini"

BASE_IMAGE="${BASE_IMAGE:-ghcr.io/cirruslabs/ubuntu:24.04}"
SSH_USER="${SSH_USER:-admin}"
# Default shared NAT isolated VM<->VM traffic on this host (workers got "no route to host" to the
# control plane, ARP INCOMPLETE; found 2026-12-04). Softnet with allow-all removes the bridge isolation.
TART_NET_ARGS="${TART_NET_ARGS---net-softnet-allow=0.0.0.0/0}"
HOST_RESERVE_GB="${HOST_RESERVE_GB:-24}"
CILIUM_VERSION="1.20.5"
LOCAL_PATH_VERSION="v0.0.38"
METRICS_SERVER_VERSION="v0.9.1"

log()  { printf '[%s] %s\n' "$(date +%H:%M:%S)" "$*"; }
warn() { printf '\n!!! WARNING: %s\n\n' "$*" >&2; }
die()  { printf 'ERROR: %s\n' "$*" >&2; exit 1; }

require_cmd() {
  local c
  for c in "$@"; do
    command -v "$c" >/dev/null || die "required command not found: ${c}"
  done
}

mkdir_state() { mkdir -p "${STATE_DIR}" "${LOG_DIR}" "${KUBECONFIG_DIR}"; }

# ---- table access -----------------------------------------------------------
# select_nodes <core|full|cluster-name>  -> node names, one per line (file order)
select_nodes() {
  local sel="${1:-core}" out
  out="$(awk -v sel="${sel}" '
    /^[[:space:]]*#/ || NF == 0 { next }
    { if (sel == "full" || (sel == "core" && $7 == "core") || sel == $2) print $1 }
  ' "${CLUSTERS_CONF}")"
  [ -n "${out}" ] || die "no nodes for selector '${sel}' (use core|full|<cluster>)"
  printf '%s\n' "${out}"
}

# node_field <node> <col>  (1 name 2 cluster 3 role 4 vcpu 5 mem_gb 6 disk_gb 7 profile)
node_field() {
  awk -v n="$1" -v c="$2" '!/^[[:space:]]*#/ && $1 == n { print $c; found = 1 } END { exit !found }' "${CLUSTERS_CONF}" \
    || die "unknown node: $1"
}

# clusters_of <selector> -> distinct cluster names in file order
clusters_of() {
  local n
  for n in $(select_nodes "$1"); do node_field "$n" 2; done | awk '!seen[$0]++'
}

# cluster_nodes <cluster> [role]
cluster_nodes() {
  awk -v c="$1" -v r="${2:-}" '
    !/^[[:space:]]*#/ && NF > 0 && $2 == c && (r == "" || $3 == r) { print $1 }
  ' "${CLUSTERS_CONF}"
}

# net_field <cluster> <col> (1 cluster 2 id 3 pod 4 svc 5 pool_start 6 pool_stop)
net_field() {
  awk -v n="$1" -v c="$2" '!/^[[:space:]]*#/ && $1 == n { print $c; found = 1 } END { exit !found }' "${NETWORKS_CONF}" \
    || die "unknown cluster: $1"
}

# Selector for scripts taking [cluster|all]; "all" = clusters of the saved profile
saved_profile() {
  if [ -n "${PROFILE:-}" ]; then printf '%s\n' "${PROFILE}"
  elif [ -f "${STATE_DIR}/profile" ]; then cat "${STATE_DIR}/profile"
  else printf 'core\n'; fi
}

resolve_clusters() {
  local arg="${1:-all}"
  if [ "${arg}" = "all" ]; then clusters_of "$(saved_profile)"
  else
    net_field "${arg}" 1 >/dev/null
    printf '%s\n' "${arg}"
  fi
}

# ---- tart helpers -----------------------------------------------------------
vm_exists() { tart list --format json | jq -e --arg n "$1" '.[] | select(.Name == $n)' >/dev/null; }
vm_running() {
  [ "$(tart list --format json | jq -r --arg n "$1" '[.[] | select(.Name == $n) | .Running] | first // false')" = "true" ]
}
vm_disk_gb() { tart list --format json | jq -r --arg n "$1" '[.[] | select(.Name == $n) | .Disk] | first // 0'; }

# ---- IP bookkeeping (.state/ips.env : "<node>=<ip>") -------------------------
recorded_ip() {
  if [ -f "${IPS_ENV}" ]; then awk -F= -v n="$1" '$1 == n { print $2 }' "${IPS_ENV}"; fi
}

record_ip() {
  local tmp="${IPS_ENV}.tmp"
  mkdir_state
  { if [ -f "${IPS_ENV}" ]; then grep -v "^$1=" "${IPS_ENV}" || true; fi; printf '%s=%s\n' "$1" "$2"; } > "${tmp}"
  mv "${tmp}" "${IPS_ENV}"
}

forget_ip() {
  [ -f "${IPS_ENV}" ] || return 0
  { grep -v "^$1=" "${IPS_ENV}" || true; } > "${IPS_ENV}.tmp"
  mv "${IPS_ENV}.tmp" "${IPS_ENV}"
}

# cp_ip <cluster> -> recorded IP of the control-plane
cp_ip() {
  local n ip
  n="$(cluster_nodes "$1" cp | head -n 1)"
  ip="$(recorded_ip "${n}")"
  [ -n "${ip}" ] || die "no recorded IP for ${n}; run scripts/02-ssh-bootstrap.sh first"
  printf '%s\n' "${ip}"
}

# check_ip_drift <selector>: returns 1 (loudly) if any running VM's IP differs
# from the one recorded at bootstrap. kubeadm certs / kubeconfigs bind to IPs.
check_ip_drift() {
  local n rec cur drift=0
  for n in $(select_nodes "$1"); do
    rec="$(recorded_ip "${n}")"
    [ -n "${rec}" ] || continue
    if ! vm_running "${n}"; then
      log "drift-check: ${n} is not running (skipped)"; continue
    fi
    cur="$(tart ip "${n}")" || die "tart ip ${n} failed"
    if [ "${cur}" != "${rec}" ]; then
      drift=1
      warn "IP DRIFT on ${n}: recorded=${rec} current=${cur}. kubeadm certificates and kubeconfig are bound to the old IP. See README 'IP drift'."
    fi
  done
  return "${drift}"
}

# ---- ssh --------------------------------------------------------------------
ssh_node() {
  local ip="$1"; shift
  ssh -i "${SSH_KEY}" -o IdentitiesOnly=yes -o BatchMode=yes \
      -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null \
      -o LogLevel=ERROR -o ConnectTimeout=10 "${SSH_USER}@${ip}" "$@"
}
