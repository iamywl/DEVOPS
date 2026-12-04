#!/usr/bin/env bash
# Usage: scripts/verify.sh <platform|dev|staging|prod>   (Gate 1 data-layer checks)
# 출력: 'PASS <check-id>: ...' / 'FAIL <check-id>: ...' / 'WARN ...'  (grep 용). FAIL 이 하나라도 있으면 exit 1.
set -euo pipefail
# shellcheck source=_common.sh
. "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/_common.sh"

require_cluster "${1:-}"
need_cmd kubectl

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
  local ip
  ip=$(kc -n backup get svc minio -o 'jsonpath={.status.loadBalancer.ingress[0].ip}')
  check_eq minio.lb.ip 192.168.64.200 "$ip"
  if command -v curl >/dev/null; then
    if curl -fsS --max-time 5 http://192.168.64.200:9000/minio/health/ready >/dev/null; then
      pass "minio.health.from-host: http://192.168.64.200:9000 ready"
    else
      warn "minio.health.from-host: LB IP not reachable from this host (check Cilium L2 announcement / route)"
    fi
  fi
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
  local topics t missing
  topics=$(kafka_exec "$KBIN/kafka-topics.sh" --bootstrap-server "$BOOT" --list)
  missing=""
  for t in order.created order.paid payment.failed inventory.released ledger.posted \
           order.paid.retry order.paid.dlq payment.failed.retry payment.failed.dlq ledger.posted.retry ledger.posted.dlq; do
    if ! echo "$topics" | grep -qx "$t"; then missing="$missing $t"; fi
  done
  if [ -z "$missing" ]; then pass "kafka.topics: 11/11 present (incl. 3 retry + 3 dlq)"; else fail "kafka.topics: missing$missing"; fi

  local want_p want_rf desc
  if [ "$CLUSTER" = "prod" ]; then want_p=12; want_rf=3; else want_p=3; want_rf=1; fi
  desc=$(kafka_exec "$KBIN/kafka-topics.sh" --bootstrap-server "$BOOT" --describe --topic order.paid)
  desc=$(echo "$desc" | head -n 1)
  check_eq kafka.order.paid.partitions "$want_p" "$(echo "$desc" | tr '\t' '\n' | awk -F: '$1=="PartitionCount"{gsub(/ /,"",$2);print $2}')"
  check_eq kafka.order.paid.replication-factor "$want_rf" "$(echo "$desc" | tr '\t' '\n' | awk -F: '$1=="ReplicationFactor"{gsub(/ /,"",$2);print $2}')"

  local notready
  notready=$(kc -n data get kafkatopic -o 'jsonpath={range .items[*]}{.metadata.name}{"="}{.status.conditions[?(@.type=="Ready")].status}{"\n"}{end}' | grep -v '=True$' || true)
  if [ -z "$notready" ]; then pass "kafka.kafkatopic-cr.ready: all Ready"; else fail "kafka.kafkatopic-cr.ready: $(echo "$notready" | tr '\n' ' ')"; fi

  # 라운드트립: order.paid 에 마커 메시지 1건 produce -> from-beginning consume 으로 확인 (소비자 그룹 미사용)
  local marker out rc=0
  marker="verify-gate1-$(date +%s)-$$"
  echo "$marker" | kc -n data exec -i kafka-main-dual-0 -c kafka -- \
    "$KBIN/kafka-console-producer.sh" --bootstrap-server "$BOOT" --topic order.paid
  out=$(kafka_exec "$KBIN/kafka-console-consumer.sh" --bootstrap-server "$BOOT" --topic order.paid \
    --from-beginning --timeout-ms 20000) || rc=$?
  if echo "$out" | grep -qx "$marker"; then
    pass "kafka.roundtrip.order.paid: produced and consumed $marker"
  else
    fail "kafka.roundtrip.order.paid: marker not consumed (consumer rc=$rc)"
  fi

  local isr
  isr=$(kafka_exec "$KBIN/kafka-topics.sh" --bootstrap-server "$BOOT" --describe --under-replicated-partitions | wc -l | tr -d ' ')
  check_eq kafka.under-replicated-partitions 0 "$isr"
}

if [ "$CLUSTER" = "platform" ]; then
  verify_platform
else
  verify_pods_ready
  verify_cnpg
  verify_redis
  verify_kafka
fi

if [ "$FAILED" -ne 0 ]; then
  echo "RESULT FAIL ($CLUSTER)"
  exit 1
fi
echo "RESULT PASS ($CLUSTER)"
