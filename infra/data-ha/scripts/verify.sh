#!/usr/bin/env bash
# Usage: scripts/verify.sh <platform|dev|staging|prod>   (Gate 1 data-layer checks)
# 출력: 'PASS <check-id>: ...' / 'FAIL <check-id>: ...' / 'WARN ...'  (grep 용). FAIL 이 하나라도 있으면 exit 1.
set -euo pipefail
# shellcheck source=_common.sh
. "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/_common.sh"

require_cluster "${1:-}"
need_cmd kubectl curl

FAILED=0
pass() { printf 'PASS %s\n' "$*"; }
fail() { printf 'FAIL %s\n' "$*"; FAILED=1; }
warn() { printf 'WARN %s\n' "$*"; }
check_eq() { # id expected actual
  if [ "$2" = "$3" ]; then pass "$1: $3"; else fail "$1: expected '$2' got '$3'"; fi
}

verify_platform() {
  local ready
  ready=$(kc -n backup get statefulset minio -o 'jsonpath={.status.readyReplicas}')
  check_eq minio.statefulset.ready 1 "${ready:-0}"
  local ok
  ok=$(kc -n backup get job minio-init -o 'jsonpath={.status.succeeded}')
  check_eq minio.bucket-job.succeeded 1 "${ok:-0}"
  local np
  np=$(kc -n backup get svc minio -o 'jsonpath={.spec.ports[?(@.name=="api")].nodePort}')
  check_eq minio.svc.nodeport 30900 "${np:-}"
  # S3 게이트웨이 실제 응답: 백업 계정으로 cnpg-backups 목록 조회 (SigV4, 자격증명은 argv 에 노출하지 않고 stdin 으로 전달)
  local ak sk code
  ak=$(kc -n backup get secret minio-backup-user -o 'jsonpath={.data.ACCESS_KEY_ID}' | base64 -d)
  sk=$(kc -n backup get secret minio-backup-user -o 'jsonpath={.data.ACCESS_SECRET_KEY}' | base64 -d)
  code=$(printf 'user = "%s:%s"\n' "$ak" "$sk" | curl -s -o /dev/null -w '%{http_code}' --max-time 10 -K - \
    --aws-sigv4 "aws:amz:us-east-1:s3" "http://192.168.67.28:30900/cnpg-backups?list-type=2" || true)
  check_eq minio.s3.list-bucket.from-host-nodeport "200" "$code"
}

verify_pods_ready() {
  local bad total
  total=$(kc -n data get pods --field-selector=status.phase!=Succeeded -o name | wc -l | tr -d ' ')
  bad=$(kc -n data get pods --field-selector=status.phase!=Succeeded \
    -o 'jsonpath={range .items[*]}{.metadata.name}{"="}{.status.conditions[?(@.type=="Ready")].status}{"\n"}{end}' \
    | grep -v '=True$' || true)
  if [ -z "$bad" ] && [ "$total" -gt 0 ]; then
    pass "data.pods.ready: $total/$total Ready"
  else
    fail "data.pods.ready: not Ready -> $(echo "$bad" | tr '\n' ' ') (total=$total)"
  fi
}

verify_cnpg() {
  local want ready phase primary repl
  want=$(kc -n data get cluster.postgresql.cnpg.io pg-main -o 'jsonpath={.spec.instances}')
  ready=$(kc -n data get cluster.postgresql.cnpg.io pg-main -o 'jsonpath={.status.readyInstances}')
  phase=$(kc -n data get cluster.postgresql.cnpg.io pg-main -o 'jsonpath={.status.phase}')
  primary=$(kc -n data get cluster.postgresql.cnpg.io pg-main -o 'jsonpath={.status.currentPrimary}')
  check_eq cnpg.ready-instances "$want" "${ready:-0}"
  check_eq cnpg.phase "Cluster in healthy state" "$phase"
  if [ -z "$primary" ]; then fail "cnpg.primary: none"; return; fi
  pass "cnpg.primary: $primary"

  repl=$(kc -n data exec "$primary" -c postgres -- psql -U postgres -d postgres -Atc \
    "select count(*) from pg_stat_replication where state='streaming'")
  check_eq cnpg.replication.streaming "$((want - 1))" "$repl"

  if [ "$CLUSTER" = "prod" ]; then
    local sync
    sync=$(kc -n data exec "$primary" -c postgres -- psql -U postgres -d postgres -Atc \
      "select count(*) from pg_stat_replication where sync_state in ('sync','quorum')")
    if [ "${sync:-0}" -ge 1 ]; then pass "cnpg.replication.synchronous: $sync"; else fail "cnpg.replication.synchronous: $sync (expected >=1)"; fi
  fi

  local dbs roles
  dbs=$(kc -n data exec "$primary" -c postgres -- psql -U postgres -d postgres -Atc \
    "select count(*) from pg_database where datname in ('catalog','inventory','orders','ledger','audit')")
  check_eq cnpg.databases 5 "$dbs"
  roles=$(kc -n data exec "$primary" -c postgres -- psql -U postgres -d postgres -Atc \
    "select count(*) from pg_roles where rolname in ('catalog_app','inventory_app','order_app','ledger_app','audit_app') and rolcanlogin")
  check_eq cnpg.roles 5 "$roles"

  local ro
  ro=$(kc -n data get endpoints pg-main-ro -o 'jsonpath={.subsets[*].addresses[*].ip}' | wc -w | tr -d ' ')
  check_eq cnpg.ro-endpoints "$((want - 1))" "$ro"

  if [ "$CLUSTER" = "prod" ]; then
    local arch
    arch=$(kc -n data get cluster.postgresql.cnpg.io pg-main \
      -o 'jsonpath={.status.conditions[?(@.type=="ContinuousArchiving")].status}')
    check_eq cnpg.continuous-archiving True "$arch"
  fi
}

# 아래 redis 점검의 sh -c 는 컨테이너 내부 env(REDIS_PASSWORD)를 쓰므로 단일따옴표가 의도된 것이다.
# shellcheck disable=SC2016
verify_redis() {
  local out master_host master_pod nslaves nsent flags policy
  out=$(kc -n data exec redis-0 -c sentinel -- redis-cli -p 26379 sentinel get-master-addr-by-name mymaster)
  master_host=$(echo "$out" | head -n 1)
  if [ -z "$master_host" ]; then fail "redis.sentinel.master: no answer"; return; fi
  pass "redis.sentinel.master: $master_host"
  master_pod="${master_host%%.*}"

  # sentinel master 상태: key/value 가 줄 단위로 번갈아 출력됨
  out=$(kc -n data exec redis-0 -c sentinel -- redis-cli -p 26379 sentinel master mymaster)
  flags=$(echo "$out" | awk 'p{print;exit} $0=="flags"{p=1}')
  nslaves=$(echo "$out" | awk 'p{print;exit} $0=="num-slaves"{p=1}')
  nsent=$(echo "$out" | awk 'p{print;exit} $0=="num-other-sentinels"{p=1}')
  check_eq redis.sentinel.flags master "$flags"
  check_eq redis.sentinel.known-replicas 2 "$nslaves"
  check_eq redis.sentinel.other-sentinels 2 "$nsent"

  local connected
  connected=$(kc -n data exec "$master_pod" -c redis -- sh -c 'REDISCLI_AUTH="$REDIS_PASSWORD" redis-cli info replication' \
    | tr -d '\r' | awk -F: '$1=="connected_slaves"{print $2}')
  check_eq redis.master.connected-replicas 2 "$connected"

  policy=$(kc -n data exec "$master_pod" -c redis -- sh -c 'REDISCLI_AUTH="$REDIS_PASSWORD" redis-cli config get maxmemory-policy' | tail -n 1 | tr -d '\r')
  check_eq redis.maxmemory-policy noeviction "$policy"

  local rt
  rt=$(kc -n data exec "$master_pod" -c redis -- sh -c \
    'export REDISCLI_AUTH="$REDIS_PASSWORD"; redis-cli set verify:gate1 ok >/dev/null && redis-cli get verify:gate1 && redis-cli del verify:gate1 >/dev/null' | tr -d '\r')
  check_eq redis.write-read ok "$rt"
}

KBIN=/opt/kafka/bin
BOOT=localhost:9092
kafka_exec() { kc -n data exec kafka-main-dual-0 -c kafka -- "$@"; }

verify_kafka() {
  # 계약 §5 의 13개 토픽 전부(메인 5 + retry 3 + dlq 3 + retry 없이 DLQ 직행 2)의 존재 + partitions/RF 를 토픽별로 검사한다.
  local main_topics="order.created order.paid payment.failed inventory.released ledger.posted"
  local aux_topics="order.paid.retry order.paid.dlq payment.failed.retry payment.failed.dlq ledger.posted.retry ledger.posted.dlq order.created.dlq inventory.released.dlq"
  local main_p main_rf aux_p aux_rf
  if [ "$CLUSTER" = "prod" ]; then main_p=12; main_rf=3; aux_p=3; aux_rf=3; else main_p=3; main_rf=1; aux_p=1; aux_rf=1; fi
  local all_desc t line p rf want_p want_rf ok=0 n=0
  all_desc=$(kafka_exec "$KBIN/kafka-topics.sh" --bootstrap-server "$BOOT" --describe)
  for t in $main_topics $aux_topics; do
    n=$((n + 1))
    case " $main_topics " in
      *" $t "*) want_p=$main_p; want_rf=$main_rf ;;
      *)        want_p=$aux_p;  want_rf=$aux_rf ;;
    esac
    line=$(echo "$all_desc" | grep -F "Topic: $t	" | grep -F "PartitionCount" | head -n 1 || true)
    if [ -z "$line" ]; then fail "kafka.topic.$t: missing"; continue; fi
    p=$(echo "$line" | tr '\t' '\n' | awk -F: '$1=="PartitionCount"{gsub(/ /,"",$2);print $2}')
    rf=$(echo "$line" | tr '\t' '\n' | awk -F: '$1=="ReplicationFactor"{gsub(/ /,"",$2);print $2}')
    if [ "$p" = "$want_p" ] && [ "$rf" = "$want_rf" ]; then
      ok=$((ok + 1))
    else
      fail "kafka.topic.$t: partitions/RF expected $want_p/$want_rf got ${p:-?}/${rf:-?}"
    fi
  done
  if [ "$ok" -eq 13 ] && [ "$n" -eq 13 ]; then
    pass "kafka.topics: 13/13 present with expected partitions/RF (main ${main_p}/${main_rf}, retry+dlq ${aux_p}/${aux_rf})"
  else
    fail "kafka.topics: $ok/13 correct"
  fi

  local notready crs
  crs=$(kc -n data get kafkatopic -o 'jsonpath={range .items[*]}{.metadata.name}{"="}{.status.conditions[?(@.type=="Ready")].status}{"\n"}{end}')
  notready=$(echo "$crs" | grep -v '=True$' || true)
  if [ -n "$crs" ] && [ -z "$notready" ]; then pass "kafka.kafkatopic-cr.ready: all Ready"; else fail "kafka.kafkatopic-cr.ready: $(echo "$notready" | tr '\n' ' ')"; fi

  # 라운드트립: 전용 프로브 토픽 ops.verify.probe 에 마커 1건 produce -> "produce 직전 끝 오프셋"부터만 읽어 확인한다 (TS-056).
  # 옛 방식(--from-beginning --timeout-ms 20000)은 토픽에 수천 건이 쌓이면(부하 시험 뒤 5,479건) 20s 안에 마커에 못 닿아 오탐 FAIL 이었다.
  # 이제 읽는 양은 토픽 크기와 무관하다: 파티션별 끝 오프셋 스냅샷 -> produce -> 끝 오프셋이 늘어난 파티션만 그 오프셋부터 소비.
  # (옛 구현은 order.paid 에 비-envelope 마커를 넣어 서비스 컨슈머가 order.paid.dlq 로 보냈다 -> TS-122)
  local PROBE_TOPIC=ops.verify.probe
  local marker out before after p1 o0 o1 found="" cands="" tried=""
  marker="verify-gate1-$(date +%s)-$$"
  before=$(kafka_exec "$KBIN/kafka-get-offsets.sh" --bootstrap-server "$BOOT" --topic "$PROBE_TOPIC" --time -1)
  echo "$marker" | kc -n data exec -i kafka-main-dual-0 -c kafka -- \
    "$KBIN/kafka-console-producer.sh" --bootstrap-server "$BOOT" --topic "$PROBE_TOPIC"
  after=$(kafka_exec "$KBIN/kafka-get-offsets.sh" --bootstrap-server "$BOOT" --topic "$PROBE_TOPIC" --time -1)
  # 끝 오프셋이 늘어난 모든 파티션이 후보 (다른 프로듀서의 동시 기록 대비). 마커가 나올 때까지 후보를 돈다.
  while IFS=: read -r _ p1 o1; do
    o0=$(echo "$before" | awk -F: -v p="$p1" '$2==p{print $3}')
    if [ -n "$o0" ] && [ "$o1" -gt "$o0" ]; then cands="$cands $p1:$o0"; fi
  done <<< "$after"
  for c in $cands; do
    tried="$tried $c"
    out=$(kafka_exec "$KBIN/kafka-console-consumer.sh" --bootstrap-server "$BOOT" --topic "$PROBE_TOPIC" \
      --partition "${c%%:*}" --offset "${c##*:}" --timeout-ms 5000 2>/dev/null || true)
    if echo "$out" | grep -qx "$marker"; then found="$c"; break; fi
  done
  if [ -n "$found" ]; then
    pass "kafka.roundtrip.probe: produced and consumed $marker (partition ${found%%:*} from offset ${found##*:})"
  else
    fail "kafka.roundtrip.probe: marker not consumed (candidates:${cands:- none}, tried:${tried:- none})"
  fi

  local isr
  isr=$(kafka_exec "$KBIN/kafka-topics.sh" --bootstrap-server "$BOOT" --describe --under-replicated-partitions | wc -l | tr -d ' ')
  check_eq kafka.under-replicated-partitions 0 "$isr"
}

# 구역마다 따로 돌린다. 한 구역이 명령 오류로 중간에 멈춰도 FAIL 로 적고 다음 구역을 계속 본다.
run_section() {
  local rc
  set +e
  ( set -e; FAILED=0; "$1"; [ "$FAILED" -eq 0 ] || exit 10 )
  rc=$?
  set -e
  if [ "$rc" -eq 0 ]; then return 0; fi
  FAILED=1
  if [ "$rc" -ne 10 ]; then fail "$2: 명령 오류로 중간에 멈췄다(rc=$rc). 이 구역의 나머지는 점검하지 못했다"; fi
}

if [ "$CLUSTER" = "platform" ]; then
  run_section verify_platform minio.section
else
  run_section verify_pods_ready data.pods.section
  run_section verify_cnpg cnpg.section
  run_section verify_redis redis.section
  run_section verify_kafka kafka.section
fi

if [ "$FAILED" -ne 0 ]; then
  echo "RESULT FAIL ($CLUSTER)"
  exit 1
fi
echo "RESULT PASS ($CLUSTER)"
