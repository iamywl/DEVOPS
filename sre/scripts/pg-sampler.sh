#!/usr/bin/env bash
# pg_stat_activity 표본(3초): 롤|상태|대기이벤트|연결수 (대기 이벤트 IPC/SyncRep = 동기복제 커밋 대기, LWLock/WALWrite = WAL fsync 대기)
# 사용: pg-sampler.sh --cluster prod --out FILE --stop-file FILE   (읽기 전용)
# shellcheck source=lib.sh
. "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
OUT=""; STOP=""
while [ $# -gt 0 ]; do case "$1" in
  --cluster) CLUSTER="$2"; KUBECONFIG_FILE="$REPO_ROOT/infra/cluster/kubeconfig/$CLUSTER.yaml"; shift 2 ;;
  --out) OUT="$2"; shift 2 ;; --stop-file) STOP="$2"; shift 2 ;; *) die "unknown $1" ;; esac; done
[ -n "$OUT" ] && [ -n "$STOP" ] || die "--out --stop-file 필요"
while [ ! -e "$STOP" ]; do
  t=$(now_ms)
  psql_db postgres "select usename||'|'||coalesce(state,'-')||'|'||coalesce(wait_event_type,'-')||'/'||coalesce(wait_event,'-')||'|'||count(*) from pg_stat_activity where usename like '%_app' group by usename,state,wait_event_type,wait_event order by 1" | sed "s/^/$t|/" >> "$OUT"
  sleep 3
done
