#!/usr/bin/env bash
# Usage: up.sh [core|full]   (default core)  -- runs 00 -> 05
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
profile="${1:-core}"
case "${profile}" in core|full) ;; *) echo "profile must be core|full" >&2; exit 2 ;; esac
export PROFILE="${profile}"

"${here}/00-preflight.sh" "${profile}"
"${here}/01-vms-up.sh" "${profile}"
"${here}/02-ssh-bootstrap.sh" "${profile}"
"${here}/03-k8s-bootstrap.sh" all
"${here}/04-cilium.sh" all
"${here}/05-addons.sh" all
"${here}/status.sh" "${profile}"
