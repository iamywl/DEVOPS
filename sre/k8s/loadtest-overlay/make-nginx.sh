#!/usr/bin/env bash
# nginx.loadtest.conf 재생성(기반 nginx.conf 가 바뀌었을 때). 읽기/쓰기는 이 디렉토리 안에서만.
set -euo pipefail
cd "$(dirname "$0")"
{ echo "# 자동 생성: infra/k8s/base/edge-gateway/nginx.conf 에서 속도 제한 두 값만 바꾼 사본 (make-nginx.sh). 직접 고치지 말 것."
  echo "# 변경: limit_req_zone rate 100r/s -> 100000r/s, limit_req burst 200 -> 20000 (부하 시험 전용 — 운영 값이 아니다)"
  sed -e 's/rate=100r\/s/rate=100000r\/s/' -e 's/burst=200 nodelay/burst=20000 nodelay/' ../../../infra/k8s/base/edge-gateway/nginx.conf; } > nginx.loadtest.conf
diff <(sed 1,2d nginx.loadtest.conf) ../../../infra/k8s/base/edge-gateway/nginx.conf || true
