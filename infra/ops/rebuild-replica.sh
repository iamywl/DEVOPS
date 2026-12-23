#!/usr/bin/env bash
# Usage: rebuild-replica.sh <번호> [--apply]
# prod PostgreSQL 의 고장 난 복제본(pg-main-<번호>)을 지워 CNPG 가 새로 만들게 한다(TS-047).
# --apply 가 없으면 확인만 한다. 아래 조건 중 하나라도 어긋나거나 읽지 못하면 아무것도 지우지 않는다.
#   주 서버가 정해져 있고 전환 중이 아니다 · 대상이 주 서버가 아니다 · 대상이 복제 목록에 없다
#   다른 복제본이 streaming 이다 · WAL 보관이 정상이다
set -euo pipefail
N="${1:-}"; MODE="${2:-}"
[[ "$N" =~ ^[0-9]+$ ]] || { echo "사용법: $0 <번호> [--apply]" >&2; exit 2; }
[ -z "$MODE" ] || [ "$MODE" = "--apply" ] || { echo "모르는 옵션: $MODE" >&2; exit 2; }
KC="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)/infra/cluster/kubeconfig/prod.yaml"
kc() { kubectl --request-timeout=20s --kubeconfig "$KC" -n data "$@"; }
stop() { echo "멈춤: $1. 아무것도 지우지 않았다." >&2; exit 1; }
T="pg-main-$N"

check() {
  local st cur tgt arch rows
  st="$(kc get cluster.postgresql.cnpg.io pg-main -o 'jsonpath={.status.currentPrimary}|{.status.targetPrimary}|{.status.conditions[?(@.type=="ContinuousArchiving")].status}')" || stop "클러스터 상태를 읽지 못했다"
  IFS='|' read -r cur tgt arch <<< "$st"
  [ -n "$cur" ] || stop "주 서버를 모른다"
  [ "$cur" = "$tgt" ] || stop "주 서버가 바뀌는 중이다($cur → $tgt)"
  [ "$T" != "$cur" ] || stop "$T 은 지금 주 서버다"
  [ "$arch" = "True" ] || stop "WAL 보관이 정상이 아니다(${arch:-값 없음}). 백업 저장소부터 고친다"
  [ "$(kc exec "$cur" -c postgres -- psql -U postgres -Atc 'select pg_is_in_recovery()')" = "f" ] || stop "$cur 이 주 서버로 동작하지 않는다"
  rows="$(kc exec "$cur" -c postgres -- psql -U postgres -Atc 'select application_name, state from pg_stat_replication')" || stop "복제 상태를 읽지 못했다"
  if printf '%s\n' "$rows" | grep -q "^$T|"; then stop "$T 은 주 서버에 붙어 있다. 고장 난 번호가 맞는지 본다"; fi
  printf '%s\n' "$rows" | grep -Eq '^pg-main-[0-9]+\|streaming$' || stop "streaming 인 다른 복제본이 없다"
  kc get pvc "$T" "$T-wal" -o name >/dev/null || stop "$T 의 디스크를 찾지 못했다"
  echo "확인됨: 주 서버 $cur, 정상 복제본 $(printf '%s\n' "$rows" | grep -E '\|streaming$' | cut -d'|' -f1 | paste -sd, -), 대상 $T"
}

check
if [ "$MODE" != "--apply" ]; then echo "확인만 했다. 지우고 다시 만들려면 --apply 를 붙인다."; exit 0; fi
kc delete pvc "$T" "$T-wal" --wait=false
kc delete pod "$T" --ignore-not-found --wait=false
echo "지웠다. 2~3분 뒤 infra/data-ha/scripts/verify.sh prod 로 확인한다."
