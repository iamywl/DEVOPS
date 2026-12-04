#!/usr/bin/env bash
# Vault 동적 시크릿 실증 (실제 PG 접속). 비밀번호는 로그에 출력하지 않는다(길이만).
#  1) 제한 토큰(정책 ticketing-db-ro)으로 `vault read database/creds/ticketing-ro` -> 발급
#  2) 호스트에서 NodePort(30820, TLS 검증)로도 같은 경로 접근 가능한지 확인
#  3) 발급 계정으로 dev PG 접속: SELECT 성공 / INSERT 거부(RO)
#  4) rw 계정 권한 확인
#  5) vault lease revoke 후 접속 실패
#  6) 짧은 TTL 역할로 만료 후 접속 실패 (임시 역할은 삭제)
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
NODE_IP=192.168.67.28; NODEPORT=30820
PRIMARY=$(kd -n data get cluster.postgresql.cnpg.io pg-main -o 'jsonpath={.status.currentPrimary}')
FAILED=0
ok()   { say "PASS $*"; }
bad()  { say "FAIL $*"; FAILED=1; }

# pg_try <user> <password> <sql> : 비밀번호는 stdin 으로만. 출력(stdout/stderr 합침)과 종료코드를 그대로 돌려준다.
pg_try() {
  printf '%s\n' "$2" | kd -n data exec -i "$PRIMARY" -c postgres -- sh -c 'IFS= read -r PGPASSWORD; export PGPASSWORD PGCONNECT_TIMEOUT=5; psql -h pg-main-rw.data.svc -U "$0" -d catalog -Atq -c "$1"' "$1" "$3" 2>&1
}

TOK=$(vault_sh 'vault token create -policy=ticketing-db-ro -ttl=30m -field=token' </dev/null)
[ -n "$TOK" ] || die "제한 토큰 생성 실패"
say "== 1) 제한 토큰(policy ticketing-db-ro, ttl 30m)으로 vault read database/creds/ticketing-ro  (in-pod CLI)"
RO_JSON=$(printf '%s\n' "$TOK" | kp -n vault exec -i vault-0 -c vault -- sh -c 'IFS= read -r VAULT_TOKEN; export VAULT_TOKEN; vault read -format=json database/creds/ticketing-ro')
RO_USER=$(echo "$RO_JSON" | jq -r .data.username); RO_PW=$(echo "$RO_JSON" | jq -r .data.password); RO_LEASE=$(echo "$RO_JSON" | jq -r .lease_id)
say "issued: username=$RO_USER password=<${#RO_PW} chars, 비공개> lease_id=$RO_LEASE lease_duration=$(echo "$RO_JSON" | jq -r .lease_duration)s"
echo "$RO_JSON" | jq -r '"renewable=\(.renewable)"'

say "== 2) 호스트 -> https://$NODE_IP:$NODEPORT (NodePort, 자체 CA 로 TLS 검증)"
HC=$(printf 'header = "X-Vault-Token: %s"\n' "$TOK" | curl -sS -K - --cacert "$TLS_DIR/ca.crt" -o /dev/null -w '%{http_code}' "https://$NODE_IP:$NODEPORT/v1/auth/token/lookup-self")
[ "$HC" = 200 ] && ok "host->NodePort token lookup-self HTTP $HC" || bad "host->NodePort HTTP $HC"
DENY=$(printf 'header = "X-Vault-Token: %s"\n' "$TOK" | curl -sS -K - --cacert "$TLS_DIR/ca.crt" -o /dev/null -w '%{http_code}' "https://$NODE_IP:$NODEPORT/v1/database/creds/ticketing-rw")
[ "$DENY" = 403 ] && ok "RO 토큰으로 ticketing-rw 발급 시도 -> HTTP $DENY (정책이 막음)" || bad "RO 토큰이 rw 를 읽을 수 있음 HTTP $DENY"

say "== 3) 발급된 RO 계정으로 dev PG 접속"
OUT=$(pg_try "$RO_USER" "$RO_PW" "select current_user, count(*) from event group by 1"); rc=$?
[ $rc -eq 0 ] && ok "SELECT 성공: $OUT" || bad "SELECT 실패 rc=$rc: $OUT"
OUT=$(pg_try "$RO_USER" "$RO_PW" "insert into event select * from event limit 1"); rc=$?
[ $rc -ne 0 ] && ok "INSERT 거부(RO): $(echo "$OUT" | head -1)" || bad "RO 계정이 INSERT 성공"
say "PG 쪽에서 본 동적 계정:"
kd -n data exec "$PRIMARY" -c postgres -- psql -U postgres -Atc "select rolname, rolcanlogin, rolvaliduntil from pg_roles where rolname='$RO_USER'"

say "== 4) ticketing-rw 발급 (root 토큰) 및 권한 확인"
RW_JSON=$(vault_sh 'vault read -format=json database/creds/ticketing-rw' </dev/null)
RW_USER=$(echo "$RW_JSON" | jq -r .data.username); RW_PW=$(echo "$RW_JSON" | jq -r .data.password); RW_LEASE=$(echo "$RW_JSON" | jq -r .lease_id)
OUT=$(pg_try "$RW_USER" "$RW_PW" "select has_table_privilege(current_user,'public.event','INSERT') as can_insert, has_table_privilege(current_user,'public.event','SELECT') as can_select, has_table_privilege(current_user,'public.event','TRUNCATE') as can_truncate"); rc=$?
[ $rc -eq 0 ] && ok "rw 계정($RW_USER) 권한: $OUT  (can_truncate 는 f 여야 함 — DDL/TRUNCATE 권한 없음)" || bad "rw 접속 실패: $OUT"

say "== 5) vault lease revoke -> 접속 실패"
vault_sh "vault lease revoke '$RO_LEASE'" </dev/null
vault_sh "vault lease revoke '$RW_LEASE'" </dev/null
OUT=$(pg_try "$RO_USER" "$RO_PW" "select 1"); rc=$?
[ $rc -ne 0 ] && ok "revoke 후 RO 접속 실패: $(echo "$OUT" | head -1)" || bad "revoke 후에도 접속됨"
OUT=$(pg_try "$RW_USER" "$RW_PW" "select 1"); rc=$?
[ $rc -ne 0 ] && ok "revoke 후 RW 접속 실패: $(echo "$OUT" | head -1)" || bad "revoke 후에도 접속됨"
N=$(kd -n data exec "$PRIMARY" -c postgres -- psql -U postgres -Atc "select count(*) from pg_roles where rolname in ('$RO_USER','$RW_USER')")
[ "$N" = 0 ] && ok "PG 에서 동적 롤 삭제 확인 (남은 롤 $N)" || bad "롤이 남아 있음 $N"

say "== 6) TTL 만료 (임시 역할 ticketing-ro-ttl-demo: default_ttl=20s, max_ttl=30s)"
CREATE_SQL='CREATE ROLE "{{name}}" WITH LOGIN PASSWORD '"'"'{{password}}'"'"' VALID UNTIL '"'"'{{expiration}}'"'"' IN ROLE vault_ro;'
REVOKE_SQL='SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE usename = '"'"'{{name}}'"'"'; DROP ROLE IF EXISTS "{{name}}";'
jq -n --arg c "$CREATE_SQL" --arg r "$REVOKE_SQL" '{db_name:"ticketing-pg",default_ttl:"20s",max_ttl:"30s",creation_statements:[$c],revocation_statements:[$r]}' \
  | vault_sh 'vault write database/roles/ticketing-ro-ttl-demo - >/dev/null'
# 임시 역할을 연결의 allowed_roles 에 잠시 추가 (연결 정보/비밀번호는 유지되는 부분 갱신)
vault_sh 'vault write database/config/ticketing-pg allowed_roles="ticketing-rw,ticketing-ro,ticketing-ro-ttl-demo" >/dev/null' </dev/null
T_JSON=$(vault_sh 'vault read -format=json database/creds/ticketing-ro-ttl-demo' </dev/null)
T_USER=$(echo "$T_JSON" | jq -r .data.username); T_PW=$(echo "$T_JSON" | jq -r .data.password)
say "issued: username=$T_USER lease_duration=$(echo "$T_JSON" | jq -r .lease_duration)s"
OUT=$(pg_try "$T_USER" "$T_PW" "select 'connected-before-expiry'"); rc=$?
[ $rc -eq 0 ] && ok "만료 전 접속 성공: $OUT" || bad "만료 전 접속 실패: $OUT"
say "… 50초 대기 (TTL 20s + Vault 만료 처리)"; sleep 50
OUT=$(pg_try "$T_USER" "$T_PW" "select 1"); rc=$?
[ $rc -ne 0 ] && ok "TTL 만료 후 접속 실패: $(echo "$OUT" | head -1)" || bad "TTL 만료 후에도 접속됨"
N=$(kd -n data exec "$PRIMARY" -c postgres -- psql -U postgres -Atc "select count(*) from pg_roles where rolname='$T_USER'")
say "만료 후 PG 에 남은 롤 수: $N (0 이면 Vault 가 revocation_statements 로 삭제)"
vault_sh 'vault delete database/roles/ticketing-ro-ttl-demo >/dev/null; vault write database/config/ticketing-pg allowed_roles="ticketing-rw,ticketing-ro" >/dev/null; echo "임시 역할 삭제, allowed_roles 원복"' </dev/null
printf '%s\n' "$TOK" | kp -n vault exec -i vault-0 -c vault -- sh -c 'IFS= read -r VAULT_TOKEN; export VAULT_TOKEN; vault token revoke -self' >/dev/null || bad "제한 토큰 폐기 실패"
say; [ "$FAILED" -eq 0 ] && say "RESULT PASS (vault demo)" || { say "RESULT FAIL (vault demo)"; exit 1; }
