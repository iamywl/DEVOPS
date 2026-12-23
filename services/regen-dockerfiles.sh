#!/usr/bin/env bash
# Regenerates every <service>/Dockerfile from Dockerfile.template (single source for the multi-stage pattern).
set -euo pipefail
cd "$(dirname "$0")"
BASE_TAG="$(cat base-image.tag)"
gen() { sed -e "s/@MODULE@/$1/g" -e "s/@PORT@/$2/g" -e "s/@MGMT@/$3/g" -e "s/@BASE_TAG@/$BASE_TAG/g" Dockerfile.template > "$1/Dockerfile"; echo "generated $1/Dockerfile"; }
gen edge-gateway 8081 9090
for s in queue-service catalog-search-service inventory-lock-service order-payment-service settlement-ledger-service notification-audit-worker; do
  gen "$s" 8080 8081
done
