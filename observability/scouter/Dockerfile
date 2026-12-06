# syntax=docker/dockerfile:1.7
# Scouter Server 2.21.3 (arm64). 공식 배포 이미지(scouterapm/scouter-server)는 2.21.3/2.20.0/latest 태그가 조회되지 않아
# (docker manifest inspect: no such manifest) 서비스 Dockerfile 과 같은 릴리스 tar.gz(같은 sha256)로 non-root 이미지를 직접 빌드한다.
#   docker build -t 192.168.67.28:30500/observability/scouter-server:2.21.3-3 observability/scouter
ARG JDK_IMAGE=eclipse-temurin:21.0.13_9-jdk-noble
ARG JRE_IMAGE=eclipse-temurin:21.0.13_9-jre-noble

FROM ${JDK_IMAGE} AS fetch
ARG SCOUTER_VERSION=2.21.3
ARG SCOUTER_SHA256=510414ce8a060100fe15f7fd2f6f8095edbcd917d38c1daabbaa866cc6d75c46
RUN set -eux; mkdir -p /out /tmp/s; \
    curl -fsSL -o /tmp/scouter.tgz "https://github.com/scouter-project/scouter/releases/download/v${SCOUTER_VERSION}/scouter-all-${SCOUTER_VERSION}.tar.gz"; \
    echo "${SCOUTER_SHA256}  /tmp/scouter.tgz" | sha256sum -c -; \
    tar -xzf /tmp/scouter.tgz -C /tmp/s scouter/server; \
    cp -r /tmp/s/scouter/server /out/server; test -f /out/server/scouter-server-boot.jar

FROM ${JRE_IMAGE} AS runtime
RUN set -eux; mkdir -p /opt/scouter /data; chown 10001:10001 /data
COPY --from=fetch /out/server /opt/scouter/server
USER 10001:10001
WORKDIR /data
# 6100 TCP+UDP: 에이전트/클라이언트, 6180: HTTP API(net_http_api_enabled)
EXPOSE 6100/tcp 6100/udp 6180/tcp
ENTRYPOINT ["java", "-Xms128m", "-Xmx384m", "-XX:+ExitOnOutOfMemoryError", "-Dcom.sun.xml.bind.v2.bytecode.ClassTailor.noOptimize=true", "-Dscouter.config=/etc/scouter/scouter.conf", \
            "-classpath", "/opt/scouter/server/scouter-server-boot.jar", "scouter.boot.Boot", "/opt/scouter/server/lib"]
