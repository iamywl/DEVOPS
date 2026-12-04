#!/usr/bin/env bash
# Vault 설정 (멱등): audit(stdout) · Database secrets engine · dev PG 연결(root 자격증명 rotate) · 역할 ticketing-rw/ro · 정책.
#   - PG 쪽: group role vault_ro/vault_rw(NOLOGIN, 권한 보유) + vault_admin(CREATEROLE, NOT SUPERUSER) 를 SQL 로 준비
#   - Vault 쪽: database/config/ticketing-pg -> database/roles/ticketing-{rw,ro} -> policy ticketing-db-{rw,ro}
# vault_admin 비밀번호는 openssl 로 생성해 stdin 으로만 전달하고, 곧바로 Vault 가 rotate-root 로 바꿔 아무도 모르게 된다.
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
DEV_PG_NODE_IP="${DEV_PG_NODE_IP:-$(grep '^dev-w1=' "$REPO_ROOT/infra/cluster/.state/ips.env" | cut -d= -f2)}"
DEV_PG_NODEPORT=30532
PG_DB=catalog
[ -n "$DEV_PG_NODE_IP" ] || die "dev-w1 IP 를 찾지 못함"

say "== 1) dev PG NodePort 노출 (pg-main primary 한정)"
kd apply -f "$VAULT_DIR/dev-pg-nodeport.yaml" >/dev/null && say "applied Service data/pg-main-vault-nodeport -> $DEV_PG_NODE_IP:$DEV_PG_NODEPORT"

say "== 2) Vault 기본: audit(stdout), database engine"
vault_sh 'vault audit list -format=json | grep -q "file/" || vault audit enable file file_path=stdout >/dev/null; echo "audit: file(stdout) enabled"' </dev/null
vault_sh 'vault secrets list -format=json | grep -q "database/" || vault secrets enable database >/dev/null; echo "secrets: database/ enabled"' </dev/null

say "== 3) PG 준비 (group role, vault_admin) — 비밀번호가 필요한 경우에만 생성"
PRIMARY=$(kd -n data get cluster.postgresql.cnpg.io pg-main -o 'jsonpath={.status.currentPrimary}')
CFG_EXISTS=$(vault_sh 'vault list -format=json database/config 2>&1 | grep -q ticketing-pg && echo yes || echo no' </dev/null)
ROOTPW=""
if [ "$CFG_EXISTS" != "yes" ]; then ROOTPW=$(openssl rand -base64 33 | tr -dc 'A-Za-z0-9' | head -c 32); fi
{
  cat <<SQL
\set ON_ERROR_STOP on
DO \$\$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='vault_ro') THEN CREATE ROLE vault_ro NOLOGIN; END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='vault_rw') THEN CREATE ROLE vault_rw NOLOGIN; END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='vault_admin') THEN CREATE ROLE vault_admin LOGIN CREATEROLE NOSUPERUSER; END IF;
END \$\$;
GRANT CONNECT ON DATABASE $PG_DB TO vault_ro, vault_rw, vault_admin;
\connect $PG_DB
GRANT USAGE ON SCHEMA public TO vault_ro, vault_rw;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO vault_ro, vault_rw;
GRANT INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO vault_rw;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO vault_rw;
ALTER DEFAULT PRIVILEGES FOR ROLE catalog_app IN SCHEMA public GRANT SELECT ON TABLES TO vault_ro, vault_rw;
ALTER DEFAULT PRIVILEGES FOR ROLE catalog_app IN SCHEMA public GRANT INSERT, UPDATE, DELETE ON TABLES TO vault_rw;
ALTER DEFAULT PRIVILEGES FOR ROLE catalog_app IN SCHEMA public GRANT USAGE, SELECT ON SEQUENCES TO vault_rw;
GRANT vault_ro TO vault_admin WITH ADMIN OPTION;
GRANT vault_rw TO vault_admin WITH ADMIN OPTION;
GRANT pg_signal_backend TO vault_admin;
SQL
  # 최초(Vault 에 설정 없음)에만 vault_admin 비밀번호를 설정 — 이후엔 Vault 가 rotate-root 로 소유
  if [ -n "$ROOTPW" ]; then printf "ALTER ROLE vault_admin WITH PASSWORD '%s';\n" "$ROOTPW"; fi
} | kd -n data exec -i "$PRIMARY" -c postgres -- psql -U postgres -d postgres -q -v ON_ERROR_STOP=1 >/dev/null && say "PG: vault_ro/vault_rw/vault_admin 준비 완료 (primary=$PRIMARY, db=$PG_DB)"

say "== 4) Vault database 연결 / 역할 / 정책  (JSON 을 stdin 으로 전달 — 시크릿이 argv 에 남지 않고 인용 문제도 없다)"
CONN="postgresql://{{username}}:{{password}}@$DEV_PG_NODE_IP:$DEV_PG_NODEPORT/$PG_DB?sslmode=require"
if [ "$CFG_EXISTS" != "yes" ]; then
  jq -n --arg conn "$CONN" --arg pw "$ROOTPW" '{plugin_name:"postgresql-database-plugin",allowed_roles:"ticketing-rw,ticketing-ro",connection_url:$conn,username:"vault_admin",password:$pw}' \
    | vault_sh 'vault write database/config/ticketing-pg - >/dev/null && echo "config: ticketing-pg 생성" && vault write -f database/rotate-root/ticketing-pg >/dev/null && echo "config: root 자격증명 rotate 완료 (이후 Vault 만 안다)"'
  ROOTPW=""
else
  jq -n --arg conn "$CONN" '{plugin_name:"postgresql-database-plugin",allowed_roles:"ticketing-rw,ticketing-ro",connection_url:$conn}' \
    | vault_sh 'vault write database/config/ticketing-pg - >/dev/null && echo "config: ticketing-pg 갱신(연결 정보만, 비밀번호 유지)"'
fi
REVOKE_SQL='SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE usename = '"'"'{{name}}'"'"'; DROP ROLE IF EXISTS "{{name}}";'
for ROLE in ro rw; do
  CREATE_SQL='CREATE ROLE "{{name}}" WITH LOGIN PASSWORD '"'"'{{password}}'"'"' VALID UNTIL '"'"'{{expiration}}'"'"' IN ROLE vault_'"$ROLE"';'
  jq -n --arg c "$CREATE_SQL" --arg r "$REVOKE_SQL" '{db_name:"ticketing-pg",default_ttl:"1h",max_ttl:"24h",creation_statements:[$c],revocation_statements:[$r]}' \
    | vault_sh "vault write database/roles/ticketing-$ROLE - >/dev/null && echo 'role: ticketing-$ROLE (ttl 1h / max 24h, group vault_$ROLE)'"
  printf 'path "database/creds/ticketing-%s" {\n  capabilities = ["read"]\n}\n' "$ROLE" \
    | vault_sh "vault policy write ticketing-db-$ROLE - >/dev/null && echo 'policy: ticketing-db-$ROLE'"
done
