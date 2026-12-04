#!/usr/bin/env bash
# Usage: infra/cicd/argocd/build-snapshot.sh [--no-push]
#   "지금 작업 트리의 infra/k8s" 를 클러스터 내부 git 서버(platform, argocd NS)로 배포해 ArgoCD 의 임시 소스로 쓴다.
#   원격 GitHub main 이 옛 상태이고 이 작업은 아직 커밋/푸시되지 않았기 때문이다 (사용자 승인 전 commit/push 금지).
#
#   - 저장소의 HEAD/인덱스/브랜치/오브젝트 DB 는 건드리지 않는다: `git ls-files --cached --others --exclude-standard`(읽기 전용)로
#     파일 목록만 얻어 임시 디렉터리에 복사하고, 그 임시 디렉터리에서 별도의 git 저장소를 만든다.
#   - .gitignore 가 걸러 주는 것(kubeconfig, .state, *.pem/*.key/*.crt ...)은 목록에 나오지 않는다. 추가로 비밀키/평문 비밀번호 패턴을 검사해 발견 시 중단.
#   - 서버: lighttpd+git-http-backend (smart HTTP, 읽기 전용) -> http://gitsnap.argocd.svc.cluster.local:8080/git/repo.git
#   - 이미지 태그는 스냅샷 트리 해시로 유일하게 만든다(TS-020: 같은 태그 재푸시 금지).
set -euo pipefail
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
REGISTRY="${REGISTRY:-192.168.67.28:30500}"
SRC_PATHS=(infra/k8s)
WORK="$(mktemp -d)"; trap 'rm -rf "$WORK"' EXIT
STAGE="$WORK/tree"; mkdir -p "$STAGE"

cd "$REPO_ROOT"
n=0
while IFS= read -r -d '' f; do
  [ -f "$f" ] || continue          # 작업 트리에서 삭제된(추적 중) 파일 제외
  mkdir -p "$STAGE/$(dirname "$f")"; cp -p "$f" "$STAGE/$f"; n=$((n + 1))
done < <(git ls-files -z --cached --others --exclude-standard -- "${SRC_PATHS[@]}")
echo "snapshot files: $n"

# 참조(secretName/secretKeyRef/secretRef)는 값이 아니므로 제외
if grep -rInE -- '-----BEGIN [A-Z ]*PRIVATE KEY-----|(^|[^A-Za-z_])(password|passwd|secret|token)[A-Za-z_]*: *["'"'"']?[A-Za-z0-9+/=_-]{12,}' "$STAGE" 2>/dev/null | grep -vE 'secretName|secretKeyRef|secretRef'; then
  echo "ERROR: 스냅샷에 비밀로 보이는 패턴이 있다 — 중단" >&2; exit 1
fi

( cd "$STAGE" && git init -q -b main && git add -A \
  && git -c user.name=gitsnap -c user.email=gitsnap@invalid commit -q -m "working-tree snapshot $(date -u +%FT%TZ)" )
TREE=$(cd "$STAGE" && git rev-parse HEAD^{tree})
# 태그 = 스냅샷 트리 + 서버 이미지 정의(Dockerfile/lighttpd.conf) 해시 -> 내용이 바뀌면 반드시 태그가 바뀐다 (TS-020)
SRV=$(cat "$REPO_ROOT"/infra/cicd/argocd/gitsnap/Dockerfile "$REPO_ROOT"/infra/cicd/argocd/gitsnap/lighttpd.conf | shasum -a 256 | cut -c1-6)
TAG="snap-${TREE:0:12}-${SRV}"
git clone -q --bare "$STAGE" "$WORK/repo.git"
( cd "$WORK/repo.git" && git update-server-info )
# 스냅샷 매니페스트가 실제로 렌더되는지(= ArgoCD 가 보게 될 것) 확인
for o in dev prod; do kubectl kustomize "$STAGE/infra/k8s/overlays/$o" >/dev/null || { echo "ERROR: overlay $o 렌더 실패" >&2; exit 1; }; done
echo "snapshot tree=$TREE tag=$TAG commit=$(cd "$STAGE" && git rev-parse --short HEAD)"

cp "$REPO_ROOT/infra/cicd/argocd/gitsnap/Dockerfile" "$REPO_ROOT/infra/cicd/argocd/gitsnap/lighttpd.conf" "$WORK/"
IMG="$REGISTRY/argocd/gitsnap:$TAG"
docker build -q -t "$IMG" "$WORK" >/dev/null
echo "image: $IMG"
[ "${1:-}" = "--no-push" ] && { echo "(--no-push)"; exit 0; }

CRANE="$(command -v crane || echo "$(go env GOPATH)/bin/crane")"
docker save "$IMG" -o "$WORK/img.tar"
"$CRANE" push --insecure "$WORK/img.tar" "$IMG"
echo "pushed $IMG"
sed "s#__GITSNAP_IMAGE__#$IMG#" "$REPO_ROOT/infra/cicd/argocd/gitsnap.yaml" \
  | kubectl --kubeconfig "$REPO_ROOT/infra/cluster/kubeconfig/platform.yaml" apply -f -
kubectl --kubeconfig "$REPO_ROOT/infra/cluster/kubeconfig/platform.yaml" -n argocd rollout status deploy/gitsnap --timeout=120s
