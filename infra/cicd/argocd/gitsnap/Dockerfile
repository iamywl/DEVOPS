# 읽기 전용 smart-HTTP git 서버: lighttpd + git-http-backend (CGI). bare repo 는 이미지에 구워 넣는다(빌드 시 repo.git 복사).
# (dumb HTTP/nginx 는 ArgoCD 의 go-git ls-remote 가 지원하지 않아 실패 — TS-032)
FROM alpine:3.22.8
RUN apk add --no-cache git git-daemon lighttpd && mkdir -p /www
COPY lighttpd.conf /etc/lighttpd/gitsnap.conf
COPY --chown=10001:10001 repo.git /srv/git/repo.git
USER 10001:10001
EXPOSE 8080
CMD ["lighttpd", "-D", "-f", "/etc/lighttpd/gitsnap.conf"]
