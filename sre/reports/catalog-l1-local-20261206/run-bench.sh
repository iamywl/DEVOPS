#!/usr/bin/env bash
# usage: run-bench.sh <before|after> <agents:on|off>
# Starts the catalog image under test with --cpus 1 --memory 1g (+ optional OTel/Scouter javaagents, as prod),
# runs the k6 steps from the macOS host and samples `docker stats` during each step.
set -euo pipefail
LABEL=$1; AGENTS=${2:-on}
HERE="$(cd "$(dirname "$0")" && pwd)"
OUT="$HERE/${RAWDIR:-raw}/$LABEL-agents-$AGENTS"; mkdir -p "$OUT"
NET=l1bench; NAME=catalog-$LABEL
STEPS=${STEPS:-"list:500 list:1000 list:2000 list:4000 detail:1000"}
DUR=${DUR:-30}; WARM=${WARM:-10}

docker rm -f $NAME >/dev/null 2>&1 || true
docker exec l1bench-redis redis-cli -a benchpw --no-auth-warning FLUSHALL >/dev/null

BASE_OPTS="-XX:MaxRAMPercentage=75 -XX:+UseG1GC -XX:+ExitOnOutOfMemoryError"
AGENT_OPTS=""; EXTRA=()
if [ "$AGENTS" = on ]; then
  AGENT_OPTS="-javaagent:/opt/agents/opentelemetry-javaagent.jar -javaagent:/opt/agents/scouter/agent.java/scouter.agent.jar -Dscouter.config=/tmp/scouter.conf -Dlog_dir=/tmp/scouter -Dnet_collector_ip=127.0.0.1 -Dnet_collector_udp_port=6100 -Dnet_collector_tcp_port=6100 -Dprofile_http_header_enabled=true -Dprofile_http_header_keys=traceparent"
  EXTRA=(-e OTEL_SERVICE_NAME=catalog-search-service -e OTEL_TRACES_EXPORTER=none -e OTEL_METRICS_EXPORTER=none -e OTEL_LOGS_EXPORTER=none -e MANAGEMENT_TRACING_ENABLED=false)
fi
docker run -d --name $NAME --network $NET --cpus 1 --memory 1g --read-only --tmpfs /tmp \
  --security-opt no-new-privileges:true --cap-drop ALL -p 127.0.0.1:18080:8080 -p 127.0.0.1:18081:8081 \
  -e DB_URL=jdbc:postgresql://l1bench-pg:5432/catalog -e DB_USERNAME=catalog_app -e DB_PASSWORD=benchpw \
  -e DB_WRITE_POOL_MAX=2 -e DB_READ_POOL_MAX=6 -e REDIS_HOST=l1bench-redis -e REDIS_PASSWORD=benchpw \
  -e KAFKA_BOOTSTRAP_SERVERS=none:9092 -e JAVA_TOOL_OPTIONS="$BASE_OPTS $AGENT_OPTS -Dobj_name=catalog-search-service" \
  ${EXTRA[@]+"${EXTRA[@]}"} ticketing/catalog-search-service:local-$LABEL >/dev/null
for i in $(seq 1 90); do
  [ "$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:18081/actuator/health/readiness)" = 200 ] && break; sleep 2
done
echo "ready after ~$((i*2))s" | tee "$OUT/ready.txt"
curl -s http://127.0.0.1:18080/api/catalog/events -o "$OUT/list-body.json" -D "$OUT/list-headers.txt"
curl -s http://127.0.0.1:18080/api/catalog/events/evt-1001 -o "$OUT/detail-body.json" -D "$OUT/detail-headers.txt"
curl -s -o "$OUT/notfound-body.json" -w '%{http_code}\n' http://127.0.0.1:18080/api/catalog/events/nope-xyz > "$OUT/notfound-status.txt"
# JIT warm-up shared by all steps (same for before/after): 20 s at 500 rps
k6 run -q -e RPS=500 -e DUR=40 -e WARM=5 -e MODE=list "$HERE/bench.js" >/dev/null 2>&1 || true
k6 run -q -e RPS=500 -e DUR=15 -e WARM=2 -e MODE=detail "$HERE/bench.js" >/dev/null 2>&1 || true
sleep 3
metric() { curl -s http://127.0.0.1:18081/actuator/prometheus | grep -E '^catalog_cache(_l1)?_total' | sed -E 's/application="[^"]*",?//; s/,\}/}/'; }
cpu_us() { docker exec $NAME cat /sys/fs/cgroup/cpu.stat | awk '/^usage_usec/{print $2}'; }
for s in $STEPS; do
  mode=${s%%:*}; rps=${s##*:}; tag="$mode-$rps"
  metric > "$OUT/$tag.cache-before.txt"
  ( sleep $((WARM+2)); t0=$(cpu_us); w0=$(date +%s.%N)
    for i in $(seq 1 $(((DUR-6)/2))); do docker stats --no-stream --format '{{.CPUPerc}} {{.MemUsage}}' $NAME; done
    t1=$(cpu_us); w1=$(date +%s.%N)
    echo "cpu_usec_delta=$((t1-t0)) wall_s=$(echo "$w1 - $w0" | bc)" > "$OUT/$tag.cgroup-cpu.txt" ) > "$OUT/$tag.docker-stats.txt" &
  SP=$!
  k6 run -q -e RPS=$rps -e DUR=$DUR -e WARM=$WARM -e MODE=$mode --summary-export "$OUT/$tag.k6.json" "$HERE/bench.js" > "$OUT/$tag.k6.txt" 2>&1 || true
  wait $SP || true
  metric > "$OUT/$tag.cache-after.txt"
  echo "== $LABEL agents=$AGENTS $tag done"
done
docker logs $NAME > "$OUT/container.log" 2>&1 || true
docker rm -f $NAME >/dev/null
