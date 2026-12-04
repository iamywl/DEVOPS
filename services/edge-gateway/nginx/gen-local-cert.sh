#!/usr/bin/env bash
# Creates a self-signed TLS cert for LOCAL docker-compose only, in the gitignored ./certs directory.
# Idempotent: keeps an existing cert unless --force is given.
set -euo pipefail
cd "$(dirname "$0")"
out=certs
mkdir -p "$out"
if [[ -f "$out/tls.crt" && -f "$out/tls.key" && "${1:-}" != "--force" ]]; then
  echo "cert already present in $(pwd)/$out (use --force to regenerate)"
  exit 0
fi
openssl req -x509 -newkey rsa:2048 -nodes -days 365 \
  -subj "/CN=localhost" \
  -addext "subjectAltName=DNS:localhost,DNS:nginx,IP:127.0.0.1" \
  -keyout "$out/tls.key" -out "$out/tls.crt"
# the unprivileged nginx user (uid 101) must be able to read the bind-mounted key; local dev only
chmod 644 "$out/tls.key" "$out/tls.crt"
echo "generated $(pwd)/$out/tls.crt (self-signed, 365 days). These files are gitignored."
