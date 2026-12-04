#!/usr/bin/env bash
# Usage: 05-addons.sh [cluster|all]
# local-path-provisioner (default StorageClass 'local-path') and metrics-server.
#
# metrics-server TLS decision: we do NOT use --kubelet-insecure-tls.
# kubelets run with serverTLSBootstrap=true (see ansible control_plane template),
# so each kubelet requests a serving cert signed by the cluster CA through a
# kubernetes.io/kubelet-serving CSR. kubeadm does not auto-approve these, so this
# script approves PENDING kubelet-serving CSRs whose requestor is system:node:*
# (lab trade-off: the check is requestor-prefix based, not SAN-verified).
# Re-run after adding nodes or when kubelet serving certs rotate (~1 year).
set -euo pipefail
# shellcheck source=lib.sh
. "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

require_cmd kubectl curl jq

LP_URL="https://raw.githubusercontent.com/rancher/local-path-provisioner/${LOCAL_PATH_VERSION}/deploy/local-path-storage.yaml"
MS_URL="https://github.com/kubernetes-sigs/metrics-server/releases/download/${METRICS_SERVER_VERSION}/components.yaml"
BUSYBOX_PIN="docker.io/library/busybox:1.37.0"

approve_kubelet_csrs() { # <kc> <ctx> <expected node count>
  local kc="$1" ctx="$2" want="$3" i=0 pending approved=0 csr
  while [ "${i}" -lt 30 ]; do
    pending="$(kubectl --kubeconfig "${kc}" --context "${ctx}" get csr -o json \
      | jq -r '.items[] | select(.spec.signerName == "kubernetes.io/kubelet-serving")
               | select(.status.conditions == null)
               | select(.spec.username | startswith("system:node:")) | .metadata.name')"
    if [ -n "${pending}" ]; then
      for csr in ${pending}; do
        kubectl --kubeconfig "${kc}" --context "${ctx}" certificate approve "${csr}"
      done
    fi
    approved="$(kubectl --kubeconfig "${kc}" --context "${ctx}" get csr -o json \
      | jq '[.items[] | select(.spec.signerName == "kubernetes.io/kubelet-serving")
             | select(.status.certificate != null)] | length')"
    # one serving cert per node issued => done
    if [ "${approved}" -ge "${want}" ]; then return 0; fi
    i=$(( i + 1 )); sleep 5
  done
  warn "${ctx}: only ${approved}/${want} kubelet serving certs issued; metrics-server may fail until CSRs are approved"
}

for c in $(resolve_clusters "${1:-all}"); do
  log "=== addons on ${c} ==="
  kc="${KUBECONFIG_DIR}/${c}.yaml"
  [ -f "${kc}" ] || die "missing ${kc}"
  k() { kubectl --kubeconfig "${kc}" --context "${c}" "$@"; }

  # local-path: patch the untagged helper-pod busybox (-> :latest) to a pinned tag
  curl -fsSL "${LP_URL}" \
    | sed "s#image: docker.io/library/busybox\$#image: ${BUSYBOX_PIN}#" \
    | k apply -f -
  k patch storageclass local-path \
    -p '{"metadata":{"annotations":{"storageclass.kubernetes.io/is-default-class":"true"}}}'
  k -n local-path-storage rollout status deploy/local-path-provisioner --timeout=180s

  nodes="$(k get nodes --no-headers | wc -l | tr -d ' ')"
  curl -fsSL "${MS_URL}" | k apply -f -
  approve_kubelet_csrs "${kc}" "${c}" "${nodes}"
  k -n kube-system rollout status deploy/metrics-server --timeout=180s
  k get storageclass
  k top nodes || warn "${c}: 'kubectl top nodes' not ready yet (metrics need ~30-60s)"
done
