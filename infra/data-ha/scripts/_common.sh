# shellcheck shell=bash
# Sourced by deploy/verify/create-secrets/install. macOS bash 3.2 compatible.
# 모든 kubectl/helm 은 macOS 호스트에서 kubeconfig 를 명시해 실행한다.

DATA_HA_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
REPO_ROOT="$(cd "$DATA_HA_DIR/../.." && pwd)"

# 버전 고정 (docs/platform-contract.md §2)
export CNPG_CHART_VERSION="0.29.2"
export STRIMZI_CHART_VERSION="1.3.1"
export PLUGIN_BARMAN_CHART_VERSION="0.9.0"      # plugin v0.16.0 (CNPG >= 1.30 필요)
export CERT_MANAGER_CHART_VERSION="v1.21.3"

require_cluster() {
  CLUSTER="${1:-}"
  case "$CLUSTER" in
    platform|dev|staging|prod) ;;
    *) echo "usage: $0 <platform|dev|staging|prod>" >&2; exit 2 ;;
  esac
  KUBECONFIG_FILE="${KUBECONFIG_FILE:-$REPO_ROOT/infra/cluster/kubeconfig/$CLUSTER.yaml}"
  if [ ! -f "$KUBECONFIG_FILE" ]; then
    echo "ERROR: kubeconfig not found: $KUBECONFIG_FILE" >&2
    exit 2
  fi
  export KUBECONFIG_FILE CLUSTER
}

kc() { kubectl --kubeconfig "$KUBECONFIG_FILE" "$@"; }
hl() { helm --kubeconfig "$KUBECONFIG_FILE" "$@"; }

need_cmd() {
  for c in "$@"; do
    if ! command -v "$c" >/dev/null; then
      echo "ERROR: required command not found: $c" >&2
      exit 2
    fi
  done
}
