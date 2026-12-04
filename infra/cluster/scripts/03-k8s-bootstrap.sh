#!/usr/bin/env bash
# Usage: 03-k8s-bootstrap.sh [cluster|all]
# Runs the Ansible site.yml (limited per cluster) from this macOS host over SSH,
# then fetches kubeconfig to kubeconfig/<cluster>.yaml (context = cluster name).
set -euo pipefail
# shellcheck source=lib.sh
. "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

require_cmd ansible-playbook kubectl tart jq ssh
[ -f "${INVENTORY}" ] || die "missing ${INVENTORY}; run scripts/02-ssh-bootstrap.sh first"
mkdir_state

for c in $(resolve_clusters "${1:-all}"); do
  log "=== cluster ${c} ==="
  check_ip_drift "${c}" || die "IP drift detected for ${c}; refusing to run kubeadm against stale addresses"

  ( cd "${CLUSTER_DIR}/ansible" && \
    ANSIBLE_CONFIG="${CLUSTER_DIR}/ansible/ansible.cfg" \
    ansible-playbook -i "${INVENTORY}" site.yml --limit "${c}" )

  cp_name="$(cluster_nodes "${c}" cp | head -n 1)"
  ip="$(cp_ip "${c}")"
  out="${KUBECONFIG_DIR}/${c}.yaml"
  tmp="${out}.tmp"
  log "fetching admin.conf from ${cp_name} (${ip})"
  ssh_node "${ip}" sudo cat /etc/kubernetes/admin.conf > "${tmp}"
  chmod 600 "${tmp}"
  # ClusterConfiguration.clusterName=<cluster> => context "kubernetes-admin@<cluster>"
  if ! KUBECONFIG="${tmp}" kubectl config get-contexts -o name | grep -qx "${c}"; then
    KUBECONFIG="${tmp}" kubectl config rename-context "kubernetes-admin@${c}" "${c}"
  fi
  KUBECONFIG="${tmp}" kubectl config use-context "${c}"
  mv "${tmp}" "${out}"
  log "kubeconfig: ${out}  (kubectl --kubeconfig ${out} get nodes; nodes are NotReady until 04-cilium.sh)"
done
