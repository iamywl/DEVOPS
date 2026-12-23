#!/usr/bin/env bash
# Usage: infra/cicd/push-images.sh [version] [service ...]
#   빌드된 로컬 Docker 이미지를 platform 레지스트리(192.168.67.28:30500)로 올린다 (TS-015).
#
# 왜 `docker push` 가 아닌가: Docker Desktop 의 dockerd 는 Linux VM 안에서 돌아 호스트의 NodePort/port-forward 에
# 직접 닿지 않고, 레지스트리가 plain HTTP 라 insecure-registries 설정(= daemon.json 수정)도 필요하다.
# 대신 `docker save` 로 tar 를 만들고 호스트의 `crane push --insecure` 로 NodePort 에 직접 올린다.
#
# 환경 변수
#   REGISTRY      대상 레지스트리 (기본 192.168.67.28:30500)
#   BUILD=1       올리기 전에 services/ 에서 docker build 도 수행 (기본: 이미 빌드된 로컬 이미지 사용)
#   AUTO_INSTALL=1  crane 이 없으면 `go install` 로 설치(~/go/bin) — go 필요
#
# 로컬 이미지는 아래 이름 중 먼저 발견되는 것을 사용한다(옛 VIP 경로/포트포워드 태그가 남아 있을 수 있음):
#   $REGISTRY/ticketing/<svc>:<ver>, 192.168.67.201:5000/ticketing/<svc>:<ver>, localhost:15000/ticketing/<svc>:<ver>, ticketing/<svc>:<ver>
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
REGISTRY="${REGISTRY:-192.168.67.28:30500}"
VERSION="${1:-0.1.3}"
[ "$#" -gt 0 ] && shift
ALL_SERVICES="edge-gateway queue-service catalog-search-service inventory-lock-service order-payment-service settlement-ledger-service notification-audit-worker"
SERVICES="${*:-$ALL_SERVICES}"
CRANE_VERSION="v0.22.1"

case "$VERSION" in latest|"") echo "ERROR: ':latest' 태그/빈 버전은 금지" >&2; exit 2 ;; esac
command -v docker >/dev/null || { echo "ERROR: docker 가 필요합니다" >&2; exit 2; }

# --- crane 확보 ---------------------------------------------------------------------------
CRANE="$(command -v crane || true)"
if [ -z "$CRANE" ] && [ -x "$(go env GOPATH 2>/dev/null)/bin/crane" ]; then CRANE="$(go env GOPATH)/bin/crane"; fi
if [ -z "$CRANE" ]; then
  if [ "${AUTO_INSTALL:-0}" = "1" ] && command -v go >/dev/null; then
    echo "== crane 설치: go install github.com/google/go-containerregistry/cmd/crane@$CRANE_VERSION"
    GOBIN="${GOBIN:-$(go env GOPATH)/bin}" go install "github.com/google/go-containerregistry/cmd/crane@$CRANE_VERSION"
    CRANE="$(go env GOPATH)/bin/crane"
  else
    cat >&2 <<EOF
ERROR: crane 이 없습니다. 다음 중 하나로 설치하세요.
  brew install crane
  go install github.com/google/go-containerregistry/cmd/crane@$CRANE_VERSION   # ~/go/bin/crane
  AUTO_INSTALL=1 $0 ...                                                       # 위 go install 을 대신 실행
EOF
    exit 2
  fi
fi
echo "crane: $CRANE ($("$CRANE" version))"

# --- 레지스트리 도달성 -----------------------------------------------------------------------
code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 10 "http://$REGISTRY/v2/" || true)
[ "$code" = "200" ] || { echo "ERROR: http://$REGISTRY/v2/ -> $code (레지스트리 NodePort 도달 불가)" >&2; exit 1; }

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
FAILED=0

[ "${BUILD:-0}" = "1" ] && "$REPO_ROOT/services/build-base.sh"
for svc in $SERVICES; do
  dest="$REGISTRY/ticketing/$svc:$VERSION"
  if [ "${BUILD:-0}" = "1" ]; then
    echo "== [$svc] docker build"
    (cd "$REPO_ROOT/services" && docker build -f "$svc/Dockerfile" -t "$dest" .)
  fi
  src=""
  for cand in "$REGISTRY/ticketing/$svc:$VERSION" "192.168.67.201:5000/ticketing/$svc:$VERSION" \
              "localhost:15000/ticketing/$svc:$VERSION" "ticketing/$svc:$VERSION"; do
    if docker image inspect "$cand" >/dev/null 2>&1; then src="$cand"; break; fi
  done
  if [ -z "$src" ]; then echo "FAIL [$svc] 로컬 이미지 없음 (BUILD=1 로 빌드하거나 services/README.md 참조)"; FAILED=1; continue; fi

  echo "== [$svc] docker save $src -> crane push --insecure $dest"
  docker save "$src" -o "$TMP/$svc.tar"
  # --insecure: plain HTTP 레지스트리 허용 (노드 containerd 도 hosts.toml 로 HTTP pull)
  if ! "$CRANE" push --insecure "$TMP/$svc.tar" "$dest"; then echo "FAIL [$svc] push"; FAILED=1; continue; fi
  rm -f "$TMP/$svc.tar"
  digest=$("$CRANE" digest --insecure "$dest")
  echo "PASS [$svc] $dest@$digest"
done

echo "== catalog"
curl -s "http://$REGISTRY/v2/_catalog"; echo
[ "$FAILED" -eq 0 ] || { echo "RESULT FAIL"; exit 1; }
echo "RESULT PASS"
