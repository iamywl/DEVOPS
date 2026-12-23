#!/usr/bin/env bash
# Usage: services/build-base.sh [--force]
# Makes the two local base images (Dockerfile.base) available: local Docker -> local registry -> build (the only step that uses the internet).
# --force rebuilds them; bump base-image.tag first, because a pushed tag is never overwritten (TS-020).
set -euo pipefail
cd "$(dirname "$0")"
REGISTRY="${REGISTRY:-192.168.67.28:30500}"; TAG="$(cat base-image.tag)"; CRANE="$(command -v crane || echo "$HOME/go/bin/crane")"
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
for t in build-base runtime-base; do
  img="$REGISTRY/ticketing/$t:$TAG"
  if [ "${1:-}" != --force ]; then
    docker image inspect "$img" >/dev/null 2>&1 && { echo "local docker: $img"; continue; }
    if "$CRANE" pull --insecure --platform "linux/$(docker version -f '{{.Server.Arch}}')" "$img" "$TMP/i.tar" 2>/dev/null; then docker load -q -i "$TMP/i.tar"; continue; fi
  fi
  "$CRANE" digest --insecure "$img" >/dev/null 2>&1 && { echo "ERROR: $img already pushed; bump base-image.tag" >&2; exit 1; }
  docker build -f Dockerfile.base --target "$t" -t "$img" .
  docker save "$img" -o "$TMP/i.tar"; "$CRANE" push --insecure "$TMP/i.tar" "$img"
done
