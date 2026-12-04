#!/usr/bin/env bash
# Vault 리스너용 자체 CA + 서버 인증서 (OpenSSL). 멱등: 이미 있고 만료 30일 이상 남았으면 유지. FORCE=1 로 재발급.
# 산출물은 secops/vault/.state/tls (gitignore). K8s Secret vault-tls 로만 클러스터에 올라간다.
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
mkdir -p "$TLS_DIR" && chmod 700 "$STATE_DIR" "$TLS_DIR"
cd "$TLS_DIR" || exit 1
if [ -z "${FORCE:-}" ] && [ -f tls.crt ] && openssl x509 -in tls.crt -noout -checkend $((30*86400)) >/dev/null 2>&1; then
  say "tls: 기존 인증서 유지 ($(openssl x509 -in tls.crt -noout -enddate))"
else
  [ -f ca.key ] && [ -z "${FORCE:-}" ] || { openssl genrsa -out ca.key 4096 2>/dev/null; openssl req -x509 -new -key ca.key -sha256 -days 1825 -subj "/O=ticketing-platform/CN=ticketing-vault-ca" -out ca.crt; }
  openssl genrsa -out tls.key 2048 2>/dev/null
  openssl req -new -key tls.key -subj "/O=ticketing-platform/CN=vault.vault.svc" -out tls.csr
  cat > ext.cnf <<EXT
subjectAltName = DNS:vault,DNS:vault.vault,DNS:vault.vault.svc,DNS:vault.vault.svc.cluster.local,DNS:vault-0.vault-internal,DNS:localhost,IP:127.0.0.1,IP:192.168.67.27,IP:192.168.67.28,IP:192.168.67.29
extendedKeyUsage = serverAuth
keyUsage = digitalSignature,keyEncipherment
EXT
  openssl x509 -req -in tls.csr -CA ca.crt -CAkey ca.key -CAcreateserial -out tls.crt -days 365 -sha256 -extfile ext.cnf 2>/dev/null
  rm -f tls.csr ext.cnf
  say "tls: 발급 완료 ($(openssl x509 -in tls.crt -noout -enddate))"
fi
chmod 600 ./*.key
kp apply -f "$VAULT_DIR/namespace.yaml" >/dev/null
kp -n vault create secret generic vault-tls --from-file=tls.crt --from-file=tls.key --from-file=ca.crt --dry-run=client -o yaml | kp apply -f - >/dev/null
say "tls: Secret vault/vault-tls 적용"
