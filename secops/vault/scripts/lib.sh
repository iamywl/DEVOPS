#!/usr/bin/env bash
# secops/vault 공용 함수. source 해서 사용. 시크릿은 argv/로그에 올리지 않고 stdin 으로만 전달한다.
set -uo pipefail
VAULT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
REPO_ROOT="$(cd "$VAULT_DIR/../.." && pwd)"
STATE_DIR="$VAULT_DIR/.state"              # .gitignore 대상 (secops/.gitignore)
INIT_FILE="$STATE_DIR/vault-init.json"     # unseal keys + root token (0600)
TLS_DIR="$STATE_DIR/tls"
KC_DIR="${KC_DIR:-$REPO_ROOT/infra/cluster/kubeconfig}"
kp() { kubectl --kubeconfig "$KC_DIR/platform.yaml" "$@"; }
kd() { kubectl --kubeconfig "$KC_DIR/dev.yaml" "$@"; }
say() { printf '%s\n' "$*"; }
die() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }

# vault_sh '<shell snippet>'  : vault-0 안에서 root 토큰을 export 한 채 snippet 실행. 추가 stdin 은 snippet 이 읽는다.
# 토큰은 stdin 첫 줄로만 전달 (kubectl argv / 로그에 남지 않음).
vault_sh() {
  [ -f "$INIT_FILE" ] || die "$INIT_FILE 없음 — init-unseal.sh 먼저"
  { jq -r .root_token "$INIT_FILE"; cat; } | kp -n vault exec -i vault-0 -c vault -- sh -c 'IFS= read -r VAULT_TOKEN; export VAULT_TOKEN; '"$1"
}
vault_status_json() { kp -n vault exec vault-0 -c vault -- vault status -format=json || true; }   # 봉인 상태면 exit 2 — 정상. stderr 는 숨기지 않는다
