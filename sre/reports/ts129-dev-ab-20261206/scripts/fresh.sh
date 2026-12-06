#!/usr/bin/env bash
# restart both pods (delete pod; Deployment recreates) and wait Ready, so every run starts from a cold JVM
. "$(dirname "$0")/env.sh"
kubectl -n $NS delete pod -l 'app.kubernetes.io/name in (edge-gateway,catalog-search-service)' --wait=true >/dev/null
for d in $CAT $GW; do kubectl -n $NS rollout status deploy/$d --timeout=300s >/dev/null; done
sleep 15
kubectl -n $NS get pods | grep -E 'edge-gateway|catalog'
