#!/usr/bin/env bash
# Usage: 04-cilium.sh [cluster|all]
# Installs Cilium ${CILIUM_VERSION} (kube-proxy replacement, ClusterMesh-ready
# cluster.name/id, Hubble, L2 announcements) and applies the LB-IPAM pool +
# L2 announcement policy from manifests/.
set -euo pipefail
# shellcheck source=lib.sh
. "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

require_cmd helm kubectl jq
helm repo add cilium https://helm.cilium.io --force-update
helm repo update cilium

for c in $(resolve_clusters "${1:-all}"); do
  log "=== cilium on ${c} ==="
  kc="${KUBECONFIG_DIR}/${c}.yaml"
  [ -f "${kc}" ] || die "missing ${kc}; run scripts/03-k8s-bootstrap.sh ${c}"
  check_ip_drift "${c}" || die "IP drift detected for ${c}"
  ip="$(cp_ip "${c}")"

  helm --kubeconfig "${kc}" --kube-context "${c}" upgrade --install cilium cilium/cilium \
    --version "${CILIUM_VERSION}" --namespace kube-system \
    -f "${CLUSTER_DIR}/helm-values/cilium-common.yaml" \
    --set "cluster.name=${c}" \
    --set "cluster.id=$(net_field "${c}" 2)" \
    --set "k8sServiceHost=${ip}" \
    --set "k8sServicePort=6443" \
    --set "ipam.operator.clusterPoolIPv4PodCIDRList[0]=$(net_field "${c}" 3)" \
    --wait --timeout 10m

  for crd in ciliumloadbalancerippools.cilium.io ciliuml2announcementpolicies.cilium.io; do
    # The operator registers its CRDs shortly AFTER helm --wait returns; `kubectl wait` on a CRD that does
    # not exist yet fails immediately with NotFound (hit on dev, 2026-12-04). Poll for existence first.
    tries=0
    until kubectl --kubeconfig "${kc}" --context "${c}" get "crd/${crd}" >/dev/null 2>&1; do
      tries=$(( tries + 1 ))
      [ "${tries}" -lt 60 ] || die "${c}: CRD ${crd} was not registered within 300s"
      sleep 5
    done
    kubectl --kubeconfig "${kc}" --context "${c}" wait --for=condition=Established "crd/${crd}" --timeout=180s
  done

  sed -e "s/__CLUSTER__/${c}/g" \
      -e "s/__POOL_START__/$(net_field "${c}" 5)/g" \
      -e "s/__POOL_STOP__/$(net_field "${c}" 6)/g" \
      "${CLUSTER_DIR}/manifests/lb-ippool.yaml.tpl" \
    | kubectl --kubeconfig "${kc}" --context "${c}" apply -f -
  kubectl --kubeconfig "${kc}" --context "${c}" apply -f "${CLUSTER_DIR}/manifests/l2-announcement-policy.yaml"

  log "waiting for all nodes Ready"
  kubectl --kubeconfig "${kc}" --context "${c}" wait --for=condition=Ready nodes --all --timeout=300s
done
