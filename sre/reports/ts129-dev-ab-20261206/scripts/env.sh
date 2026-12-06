# shared by set-variant.sh / run-variant.sh  (dev cluster only)
REPO=/Users/ywlee/sideproejct/DEVOPS
export KUBECONFIG=$REPO/infra/cluster/kubeconfig/dev.yaml
case "$KUBECONFIG" in */dev.yaml) ;; *) echo "dev only"; exit 9;; esac
NS=ticketing
OUT=$REPO/sre/reports/ts129-dev-ab-20261206
CAT=catalog-search-service; GW=edge-gateway
CAT_BASE="-XX:MaxRAMPercentage=75 -XX:+UseG1GC -XX:+ExitOnOutOfMemoryError -XX:+HeapDumpOnOutOfMemoryError -XX:HeapDumpPath=/tmp"
GW_BASE="-XX:MaxRAMPercentage=55 -XX:MaxDirectMemorySize=128m -XX:ReservedCodeCacheSize=96m -XX:+UseG1GC -XX:+ExitOnOutOfMemoryError -XX:+HeapDumpOnOutOfMemoryError -XX:HeapDumpPath=/tmp"
OTEL_AG="-javaagent:/opt/agents/opentelemetry-javaagent.jar"
SCOUTER_AG="-javaagent:/opt/agents/scouter/agent.java/scouter.agent.jar -Dscouter.config=/tmp/scouter.conf -Dlog_dir=/tmp/scouter -Dnet_collector_ip=192.168.67.28 -Dnet_collector_udp_port=30610 -Dnet_collector_tcp_port=30610 -Dprofile_http_header_enabled=true -Dprofile_http_header_keys=traceparent"
HIST_OFF_JSON='{"management":{"metrics":{"distribution":{"percentiles-histogram":{"http.server.requests":false}}}}}'
