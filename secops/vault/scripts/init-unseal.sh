#!/usr/bin/env bash
# init(최초 1회) + unseal(재기동마다). 멱등. 키/토큰은 .state/vault-init.json(0600)에만 저장하고 출력하지 않는다.
# 랩 타협: 키 조각 3개를 한 파일에 둔다(Shamir 3/2 의 이점 없음). 운영에서는 조각을 분산 보관하거나 KMS auto-unseal 을 쓴다.
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
umask 077; mkdir -p "$STATE_DIR"; chmod 700 "$STATE_DIR"
kp -n vault wait --for=jsonpath='{.status.phase}'=Running pod/vault-0 --timeout=180s >/dev/null || die "vault-0 not Running"
S=$(vault_status_json)
if [ "$(echo "$S" | jq -r .initialized)" != "true" ]; then
  [ -f "$INIT_FILE" ] && die "Vault 는 미초기화인데 $INIT_FILE 이 이미 있음 — 수동 확인 필요(덮어쓰지 않음)"
  kp -n vault exec vault-0 -c vault -- vault operator init -key-shares=3 -key-threshold=2 -format=json > "$INIT_FILE.tmp" || { rm -f "$INIT_FILE.tmp"; die "init 실패"; }
  mv "$INIT_FILE.tmp" "$INIT_FILE"; chmod 600 "$INIT_FILE"
  say "init: 완료 (키/토큰은 $INIT_FILE 에 저장, 출력하지 않음)"
else
  say "init: 이미 초기화됨"
fi
S=$(vault_status_json)
if [ "$(echo "$S" | jq -r .sealed)" = "true" ]; then
  for i in 0 1; do
    jq -r ".unseal_keys_b64[$i]" "$INIT_FILE" | kp -n vault exec -i vault-0 -c vault -- sh -c 'IFS= read -r K; vault operator unseal "$K"' >/dev/null || die "unseal $i 실패"
  done
  say "unseal: 완료"
else
  say "unseal: 이미 unsealed"
fi
vault_status_json | jq -r '"vault status: initialized=\(.initialized) sealed=\(.sealed) version=\(.version) storage=\(.storage_type)"'
