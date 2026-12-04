#!/usr/bin/env bash
# Usage: scripts/create-secrets.sh <platform|dev|staging|prod>
# 멱등: 이미 존재하는 Secret 의 값은 유지하고, 없을 때만 `openssl rand` 로 생성한다.
# 시크릿 값은 외부 명령 argv/로그/파일에 남기지 않는다 (bash 함수 인자 -> printf 내장 -> kubectl stdin).
# Phase 3 에서 Vault 로 대체.
set -euo pipefail
# shellcheck source=_common.sh
. "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/_common.sh"

require_cluster "${1:-}"
need_cmd kubectl openssl base64

# secret_field <kubeconfig> <ns> <name> <key> -> 복호화된 값 (없으면 빈 문자열)
secret_field() {
  local v
  v=$(kubectl --kubeconfig "$1" -n "$2" get secret "$3" --ignore-not-found -o "jsonpath={.data.$4}")
  if [ -n "$v" ]; then
    printf '%s' "$v" | base64 -d
  fi
}

# existing_or_new <ns> <name> <key> <bytes> -> 기존 값 유지, 없으면 openssl rand -hex
existing_or_new() {
  local v
  v=$(secret_field "$KUBECONFIG_FILE" "$1" "$2" "$3")
  if [ -z "$v" ]; then
    v=$(openssl rand -hex "$4")
    echo "generated new value for $1/$2 ($3)" >&2
  fi
  printf '%s' "$v"
}

# apply_secret <ns> <name> <type> <extra-label-or--> <key> <value> [<key> <value> ...]
apply_secret() {
  local ns="$1" name="$2" type="$3" label="$4"
  shift 4
  {
    printf 'apiVersion: v1\nkind: Secret\nmetadata:\n  name: %s\n  namespace: %s\n  labels:\n    app.kubernetes.io/part-of: ticketing-platform\n' "$name" "$ns"
    if [ "$label" != "-" ]; then printf '    %s\n' "$label"; fi
    printf 'type: %s\nstringData:\n' "$type"
    while [ "$#" -ge 2 ]; do
      printf '  %s: "%s"\n' "$1" "$2"
      shift 2
    done
  } | kc apply -f - >/dev/null
  echo "ensured secret $ns/$name"
}

if [ "$CLUSTER" = "platform" ]; then
  kc get namespace backup >/dev/null
  root_pw=$(existing_or_new backup minio-root MINIO_ROOT_PASSWORD 24)
  apply_secret backup minio-root Opaque - MINIO_ROOT_USER minio-admin MINIO_ROOT_PASSWORD "$root_pw"
  # CNPG 전용 백업 사용자 (버킷 cnpg-backups 한정 권한; minio-init Job 이 MinIO 안에 생성)
  bk_secret=$(existing_or_new backup minio-backup-user ACCESS_SECRET_KEY 24)
  apply_secret backup minio-backup-user Opaque - ACCESS_KEY_ID cnpg-backup ACCESS_SECRET_KEY "$bk_secret"
  echo "OK secrets ready on platform"
  exit 0
fi

kc get namespace data ticketing >/dev/null

# --- PostgreSQL app roles (kubernetes.io/basic-auth, username = role name). data 에 생성 후 ticketing 으로 항상 동기화.
# cnpg.io/reload 라벨: 비밀번호 변경을 CNPG 가 감지
for pair in pg-catalog-app:catalog_app pg-inventory-app:inventory_app pg-orders-app:order_app pg-ledger-app:ledger_app pg-audit-app:audit_app; do
  name="${pair%%:*}"
  role="${pair#*:}"
  pw=$(existing_or_new data "$name" password 24)
  apply_secret data "$name" kubernetes.io/basic-auth 'cnpg.io/reload: "true"' username "$role" password "$pw"
  apply_secret ticketing "$name" kubernetes.io/basic-auth - username "$role" password "$pw"
done

# --- Redis (data, ticketing 동일 값)
redis_pw=$(existing_or_new data redis-auth password 24)
apply_secret data redis-auth Opaque - password "$redis_pw"
apply_secret ticketing redis-auth Opaque - password "$redis_pw"

# --- 대기열 입장 토큰 HMAC (ticketing)
hmac=$(existing_or_new ticketing queue-admission-hmac secret 32)
apply_secret ticketing queue-admission-hmac Opaque - secret "$hmac"

# --- prod: CNPG 백업용 MinIO 자격증명 (platform 의 backup/minio-backup-user 와 동일 값)
if [ "$CLUSTER" = "prod" ]; then
  platform_kc="${PLATFORM_KUBECONFIG:-$REPO_ROOT/infra/cluster/kubeconfig/platform.yaml}"
  if [ ! -f "$platform_kc" ]; then
    echo "ERROR: platform kubeconfig not found ($platform_kc); run create-secrets.sh platform first" >&2
    exit 1
  fi
  bk_access=$(secret_field "$platform_kc" backup minio-backup-user ACCESS_KEY_ID)
  bk_secret=$(secret_field "$platform_kc" backup minio-backup-user ACCESS_SECRET_KEY)
  if [ -z "$bk_access" ] || [ -z "$bk_secret" ]; then
    echo "ERROR: platform backup/minio-backup-user missing; run create-secrets.sh platform first" >&2
    exit 1
  fi
  apply_secret data minio-backup-creds Opaque - ACCESS_KEY_ID "$bk_access" ACCESS_SECRET_KEY "$bk_secret"
fi
echo "OK secrets ready on $CLUSTER"
