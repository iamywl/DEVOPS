# edge-gateway Nginx 사이드카 (TS-027). 공식 nginx-unprivileged 1.31.7-alpine3.24 는 CRITICAL 1(brotli-libs 1.2.0-r1, CVE-2026-111497)이
# 남아 있다 — Alpine 3.24 저장소에는 수정본 brotli-libs 1.2.1-r0 가 있으나 공식 이미지가 아직 재빌드되지 않았다.
# 그 패키지 하나만 올려 CRITICAL 0 으로 만든다. 사용자(101)·엔트리포인트는 베이스 그대로.
FROM nginxinc/nginx-unprivileged:1.31.7-alpine3.24
USER root
RUN apk upgrade --no-cache brotli-libs && apk info -v brotli-libs
USER 101
