# syntax=docker/dockerfile:1.7
# Reusable multi-stage pattern for every service. Build context = services/ :
#   docker build -f notification-audit-worker/Dockerfile -t ${REGISTRY:-192.168.67.28:30500}/ticketing/notification-audit-worker:0.1.3 .
# Stages: agents (verified OTel + Scouter javaagents) | build (Gradle bootJar + layer extraction) | runtime (JRE, USER 10001)
ARG JDK_IMAGE=eclipse-temurin:21.0.13.1_2-jdk-noble
ARG JRE_IMAGE=eclipse-temurin:21.0.13.1_2-jre-noble

# ---------------------------------------------------------------- agents
FROM ${JDK_IMAGE} AS agents
ARG OTEL_VERSION=2.34.0
# sha256 of the release asset (observed 2026-12-03; GitHub publishes no digest for this asset)
ARG OTEL_SHA256=da44154cea128257779c8a782b9651fd7c0c6aa177cd3810f9a867ac8509555d
ARG SCOUTER_VERSION=2.21.3
# sha256 == the "digest" GitHub reports for scouter-all-2.21.3.tar.gz
ARG SCOUTER_SHA256=510414ce8a060100fe15f7fd2f6f8095edbcd917d38c1daabbaa866cc6d75c46
RUN set -eux; \
    mkdir -p /opt/agents/scouter /tmp/scouter; \
    curl -fsSL -o /opt/agents/opentelemetry-javaagent.jar \
      "https://github.com/open-telemetry/opentelemetry-java-instrumentation/releases/download/v${OTEL_VERSION}/opentelemetry-javaagent.jar"; \
    echo "${OTEL_SHA256}  /opt/agents/opentelemetry-javaagent.jar" | sha256sum -c -; \
    curl -fsSL -o /tmp/scouter.tgz \
      "https://github.com/scouter-project/scouter/releases/download/v${SCOUTER_VERSION}/scouter-all-${SCOUTER_VERSION}.tar.gz"; \
    echo "${SCOUTER_SHA256}  /tmp/scouter.tgz" | sha256sum -c -; \
    tar -xzf /tmp/scouter.tgz -C /tmp/scouter scouter/agent.java; \
    cp -r /tmp/scouter/scouter/agent.java /opt/agents/scouter/; \
    test -f /opt/agents/scouter/agent.java/scouter.agent.jar; \
    chmod -R a+rX /opt/agents; \
    rm -rf /tmp/scouter /tmp/scouter.tgz

# ---------------------------------------------------------------- build
FROM ${JDK_IMAGE} AS build
ARG MODULE=notification-audit-worker
WORKDIR /src
COPY gradlew settings.gradle.kts build.gradle.kts gradle.properties ./
COPY gradle ./gradle
COPY . .
RUN --mount=type=cache,target=/root/.gradle \
    ./gradlew --no-daemon ":${MODULE}:bootJar" -x test \
 && java -Djarmode=tools -jar "${MODULE}/build/libs/app.jar" extract --layers --destination /extracted

# ---------------------------------------------------------------- runtime
FROM ${JRE_IMAGE} AS runtime
ARG MODULE=notification-audit-worker
LABEL org.opencontainers.image.title="${MODULE}" org.opencontainers.image.version="0.1.3"
# TS-137: the base image still ships login/passwd with CVE-2026-150246; upgrade just those until it catches up.
RUN apt-get update \
 && apt-get install -y --no-install-recommends --only-upgrade login passwd \
 && rm -rf /var/lib/apt/lists/*
RUN groupadd --gid 10001 app && useradd --uid 10001 --gid 10001 --no-create-home --shell /usr/sbin/nologin app
WORKDIR /app
COPY --from=agents --chown=10001:10001 /opt/agents /opt/agents
COPY --from=build --chown=10001:10001 /extracted/dependencies/ ./
COPY --from=build --chown=10001:10001 /extracted/spring-boot-loader/ ./
COPY --from=build --chown=10001:10001 /extracted/snapshot-dependencies/ ./
COPY --from=build --chown=10001:10001 /extracted/application/ ./

# JVM tuning defaults live in JAVA_TOOL_OPTIONS so a manifest that sets JAVA_TOOL_OPTIONS replaces them as a whole.
# TS-126: they used to be in JDK_JAVA_OPTIONS, which the `java` launcher appends AFTER JAVA_TOOL_OPTIONS, so the
# image's MaxRAMPercentage=75 silently beat whatever the manifest asked for. JDK_JAVA_OPTIONS now carries only
# flags no deployment needs to tune.
# Agents are opt-in via JAVA_TOOL_OPTIONS, e.g.
#   -javaagent:/opt/agents/opentelemetry-javaagent.jar
#   -javaagent:/opt/agents/scouter/agent.java/scouter.agent.jar -Dscouter.config=/opt/agents/scouter/agent.java/conf/scouter.conf -Dobj_name=notification-audit-worker
ENV JAVA_TOOL_OPTIONS="-XX:+UseG1GC -XX:MaxRAMPercentage=75.0 -XX:+HeapDumpOnOutOfMemoryError -XX:HeapDumpPath=/tmp -XX:+ExitOnOutOfMemoryError"
ENV JDK_JAVA_OPTIONS="-Djava.security.egd=file:/dev/urandom -Djdk.attach.allowAttachSelf=true"
ENV SERVER_PORT=8080 MANAGEMENT_SERVER_PORT=8081

USER 10001:10001
EXPOSE 8080 8081
# exec form, no shell: signals reach the JVM (graceful shutdown)
ENTRYPOINT ["java", "-jar", "/app/app.jar"]
