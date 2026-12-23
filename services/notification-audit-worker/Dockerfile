# Reusable multi-stage pattern for every service. Build context = services/ :
#   services/build-base.sh && docker build -f notification-audit-worker/Dockerfile -t ${REGISTRY:-192.168.67.28:30500}/ticketing/notification-audit-worker:0.1.3 .
# Stages: build (Gradle bootJar + layer extraction) | runtime (JRE, USER 10001). Both start from the local base images
# (Dockerfile.base), so this build downloads nothing: the RUN step has no network and Gradle is --offline (TS-142).
ARG BASE_TAG=21.0.13.1_2-1
ARG BASE_REPO=192.168.67.28:30500/ticketing

# ---------------------------------------------------------------- build
FROM ${BASE_REPO}/build-base:${BASE_TAG} AS build
ARG MODULE=notification-audit-worker
WORKDIR /src
COPY . .
RUN --network=none ./gradlew --no-daemon --offline ":${MODULE}:bootJar" -x test \
 && java -Djarmode=tools -jar "${MODULE}/build/libs/app.jar" extract --layers --destination /extracted

# ---------------------------------------------------------------- runtime
FROM ${BASE_REPO}/runtime-base:${BASE_TAG} AS runtime
ARG MODULE=notification-audit-worker
LABEL org.opencontainers.image.title="${MODULE}" org.opencontainers.image.version="0.1.3"
WORKDIR /app
COPY --from=build --chown=10001:10001 /opt/agents /opt/agents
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
