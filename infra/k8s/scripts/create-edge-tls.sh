#!/usr/bin/env bash
# Idempotently create secret `edge-gateway-tls` (self-signed CA + server cert) in namespace ticketing.
# Nothing is written into git: key material lives in a 0700 temp dir that is removed on exit.
# Usage: KUBECONFIG=infra/cluster/kubeconfig/dev.yaml infra/k8s/scripts/create-edge-tls.sh
#        FORCE=1 ... to rotate; NAMESPACE / SECRET_NAME / EXTRA_SANS (comma-separated DNS names) overridable.
set -euo pipefail

NAMESPACE="${NAMESPACE:-ticketing}"
SECRET_NAME="${SECRET_NAME:-edge-gateway-tls}"
EXTRA_SANS="${EXTRA_SANS:-}"
FORCE="${FORCE:-0}"

if ! kubectl get namespace "$NAMESPACE" >/dev/null; then
  echo "namespace $NAMESPACE not found (created by infra/data-ha); aborting" >&2
  exit 1
fi

if [ "$FORCE" != "1" ] && kubectl -n "$NAMESPACE" get secret "$SECRET_NAME" >/dev/null 2>&1; then
  echo "secret $NAMESPACE/$SECRET_NAME already exists; keeping it (FORCE=1 to rotate)"
  exit 0
fi

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
chmod 700 "$TMP"

SAN="DNS:localhost,DNS:edge-gateway,DNS:edge-gateway.${NAMESPACE},DNS:edge-gateway.${NAMESPACE}.svc,DNS:edge-gateway.${NAMESPACE}.svc.cluster.local,IP:127.0.0.1"
if [ -n "$EXTRA_SANS" ]; then
  IFS=',' read -ra extra <<<"$EXTRA_SANS"
  for d in "${extra[@]}"; do SAN="${SAN},DNS:${d}"; done
fi

openssl req -x509 -newkey rsa:4096 -nodes -sha256 -days 825 \
  -keyout "$TMP/ca.key" -out "$TMP/ca.crt" -subj "/O=ticketing/CN=ticketing-edge-ca" >/dev/null
openssl req -newkey rsa:2048 -nodes -keyout "$TMP/tls.key" -out "$TMP/tls.csr" \
  -subj "/O=ticketing/CN=edge-gateway" >/dev/null
printf 'subjectAltName=%s\nbasicConstraints=CA:FALSE\nkeyUsage=digitalSignature,keyEncipherment\nextendedKeyUsage=serverAuth\n' "$SAN" >"$TMP/ext.cnf"
openssl x509 -req -in "$TMP/tls.csr" -CA "$TMP/ca.crt" -CAkey "$TMP/ca.key" -CAcreateserial \
  -out "$TMP/tls.crt" -days 397 -sha256 -extfile "$TMP/ext.cnf" >/dev/null

kubectl -n "$NAMESPACE" create secret generic "$SECRET_NAME" --type=kubernetes.io/tls \
  --from-file=tls.crt="$TMP/tls.crt" --from-file=tls.key="$TMP/tls.key" --from-file=ca.crt="$TMP/ca.crt" \
  --dry-run=client -o yaml | kubectl apply -f -
echo "secret $NAMESPACE/$SECRET_NAME applied"
