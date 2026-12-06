#!/usr/bin/env bash
# usage: set-variant.sh <V0|V1|V2|V3|V5|V6>   -- applies env to both deployments (one rollout each), waits for rollout
. "$(dirname "$0")/env.sh"
V=$1
OTEL=1; SCO=1; SAMP=0; HIST=1
case $V in V0|V5) ;; V1) OTEL=0; SCO=0;; V2) SAMP=1;; V3) SCO=0;; V6) HIST=0;; *) echo bad variant; exit 2;; esac
for dep in $CAT $GW; do
  base=$CAT_BASE; [ $dep = $GW ] && base=$GW_BASE
  opts="$base"; [ $OTEL = 1 ] && opts="$opts $OTEL_AG"; [ $SCO = 1 ] && opts="$opts $SCOUTER_AG"; opts="$opts -Dobj_name=$dep"
  args=("JAVA_TOOL_OPTIONS=$opts"
    "OTEL_EXPORTER_OTLP_ENDPOINT=http://192.168.67.28:30317" "OTEL_EXPORTER_OTLP_PROTOCOL=grpc"
    "OTEL_RESOURCE_ATTRIBUTES=service.namespace=ticketing,k8s.cluster.name=dev,deployment.environment=dev,k8s.namespace.name=ticketing"
    "OTEL_SERVICE_NAME=$dep" "OTEL_METRICS_EXPORTER=none" "OTEL_LOGS_EXPORTER=none" "MANAGEMENT_TRACING_ENABLED=false")
  if [ $SAMP = 1 ]; then args+=("OTEL_TRACES_SAMPLER=parentbased_traceidratio" "OTEL_TRACES_SAMPLER_ARG=0.05"); else args+=("OTEL_TRACES_SAMPLER-" "OTEL_TRACES_SAMPLER_ARG-"); fi
  if [ $HIST = 0 ]; then args+=("SPRING_APPLICATION_JSON=$HIST_OFF_JSON"); else args+=("SPRING_APPLICATION_JSON-"); fi
  kubectl -n $NS set env deploy/$dep -c $dep "${args[@]}" >/dev/null || exit 1
done
for dep in $CAT $GW; do kubectl -n $NS rollout status deploy/$dep --timeout=300s || exit 1; done
echo "variant $V applied"
