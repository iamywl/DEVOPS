#!/usr/bin/env bash
# Usage: infra/cicd/argocd/register-cluster.sh <dev|prod>
#   대상 클러스터에 argocd-manager SA/RBAC 를 만들고, 그 토큰으로 platform 의 ArgoCD 에 "cluster Secret" 을 등록한다.
#   토큰/CA 는 이 스크립트 실행 중에만 메모리·파이프로 흐르고 파일/출력/git 어디에도 남기지 않는다.
#   멱등. 전제: platform 에 ArgoCD 설치 완료, infra/cluster/kubeconfig/{platform,<cluster>}.yaml 존재.
set -euo pipefail
CL="${1:?usage: $0 <dev|prod>}"
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
KC_DIR="$REPO_ROOT/infra/cluster/kubeconfig"
TGT=(kubectl --kubeconfig "$KC_DIR/$CL.yaml")
PLAT=(kubectl --kubeconfig "$KC_DIR/platform.yaml")

"${TGT[@]}" apply -f "$REPO_ROOT/infra/cicd/argocd/target-cluster-rbac.yaml" >/dev/null
for i in $(seq 1 20); do
  TOKEN_B64=$("${TGT[@]}" -n kube-system get secret argocd-manager-token -o 'jsonpath={.data.token}')
  [ -n "$TOKEN_B64" ] && break; sleep 1
done
[ -n "$TOKEN_B64" ] || { echo "ERROR: SA 토큰이 채워지지 않음" >&2; exit 1; }
SERVER=$("${TGT[@]}" config view --minify -o 'jsonpath={.clusters[0].cluster.server}')
CA_B64=$("${TGT[@]}" config view --minify --raw -o 'jsonpath={.clusters[0].cluster.certificate-authority-data}')
TOKEN=$(printf %s "$TOKEN_B64" | base64 -d)

CFG=$(jq -nc --arg t "$TOKEN" --arg ca "$CA_B64" '{bearerToken:$t, tlsClientConfig:{insecure:false, caData:$ca}}')
"${PLAT[@]}" -n argocd create secret generic "cluster-$CL" \
  --from-literal=name="$CL" --from-literal=server="$SERVER" \
  --from-literal=namespaces=ticketing --from-literal=clusterResources=false \
  --from-literal=config="$CFG" --dry-run=client -o json \
  | jq '.metadata.labels={"argocd.argoproj.io/secret-type":"cluster","app.kubernetes.io/part-of":"ticketing","app.kubernetes.io/component":"delivery"}' \
  | "${PLAT[@]}" apply -f - >/dev/null
echo "registered cluster '$CL' -> $SERVER (Secret argocd/cluster-$CL; namespaces=ticketing, clusterResources=false)"
