#!/usr/bin/env bash
# sre/scripts 공통 함수 (source 해서 쓴다). bash 3.2(macOS) 호환. 필요 도구: kubectl curl jq python3(시각/분석) k6
# 이 파일은 정의만 한다 — source 하는 것만으로는 클러스터에 아무것도 하지 않는다.
set -uo pipefail

SRE_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
REPO_ROOT="$(cd "$SRE_ROOT/.." && pwd)"
CLUSTER="${CLUSTER:-prod}"
KUBECONFIG_FILE="${KUBECONFIG_FILE:-$REPO_ROOT/infra/cluster/kubeconfig/$CLUSTER.yaml}"
IPS_ENV="$REPO_ROOT/infra/cluster/.state/ips.env"

kc() { kubectl --kubeconfig "$KUBECONFIG_FILE" "$@"; }
log() { printf '%s %s\n' "$(date '+%H:%M:%S')" "$*" >&2; }
die() { printf 'ERROR: %s\n' "$*" >&2; exit 2; }
need() { for c in "$@"; do command -v "$c" >/dev/null || die "$c required"; done; }

# epoch milliseconds (macOS date 는 %N 미지원)
now_ms() { python3 -c 'import time;print(int(time.time()*1000))'; }
iso_now() { date '+%Y%m%dT%H%M%S'; }

node_ip() { # <role: w1|w2|w3>  -> ips.env 의 <cluster>-<role>
  grep "^${CLUSTER}-${1:-w1}=" "$IPS_ENV" | cut -d= -f2
}
default_base_url() { echo "http://$(node_ip w1):30880"; }

# 위험 동작 가드: 이 변수가 yes 가 아니면 상태를 바꾸는 단계는 실행하지 않고 "계획만" 출력한다.
confirm_load()  { [ "${CONFIRM_LOAD:-}"  = "yes" ]; }
confirm_chaos() { [ "${CONFIRM_CHAOS:-}" = "yes" ]; }

# ---- 데이터 계층 접근 (smoke.sh 와 같은 방식: 비밀번호가 argv/출력에 나오지 않는다) ----
pg_primary() { kc -n data get cluster.postgresql.cnpg.io pg-main -o 'jsonpath={.status.currentPrimary}'; }
psql_db() { # <db> <sql>   (primary 의 postgres 소켓 접속 — 비밀번호 불필요)
  kc -n data exec "$(pg_primary)" -c postgres -- psql -U postgres -d "$1" -Atq -v ON_ERROR_STOP=1 -c "$2" 2>/dev/null
}
psql_db_stdin() { # <db>  (SQL 을 stdin 으로)
  kc -n data exec -i "$(pg_primary)" -c postgres -- psql -U postgres -d "$1" -Atq -v ON_ERROR_STOP=1 -f - 2>/dev/null
}
redis_master_pod() { # sentinel 에게 현재 master 를 묻는다(어느 pod 든 응답하는 첫 번째)
  local p r
  for p in redis-0 redis-1 redis-2; do
    r=$(kc -n data exec "$p" -c sentinel --request-timeout=5s -- redis-cli -p 26379 sentinel get-master-addr-by-name mymaster 2>/dev/null | head -n 1 | cut -d. -f1)
    [ -n "$r" ] && { echo "$r"; return 0; }
  done
  return 1
}
# shellcheck disable=SC2016  # $REDIS_PASSWORD 는 컨테이너 안에서 확장되어야 한다
redis_cli() { kc -n data exec "$(redis_master_pod)" -c redis -- sh -c 'REDISCLI_AUTH="$REDIS_PASSWORD" redis-cli "$@"' sh "$@" 2>/dev/null | tr -d '\r'; }
KAFKA_BIN=/opt/kafka/bin
KAFKA_EXEC_POD="${KAFKA_EXEC_POD:-kafka-main-dual-0}"
kafka_x() { kc -n data exec "$KAFKA_EXEC_POD" -c kafka -- "$@" 2>/dev/null; }

# 서비스 파드의 :8081(관리) / edge-gateway :9090 메트릭을 API 서버 pod proxy 로 읽는다(포트포워드 불필요, 읽기 전용)
pod_metrics() { # <pod> <port>
  kc get --raw "/api/v1/namespaces/ticketing/pods/$1:$2/proxy/actuator/prometheus" 2>/dev/null
}
app_pods() { kc -n ticketing get pods -l "app.kubernetes.io/name=$1" -o 'jsonpath={.items[*].metadata.name}'; }
mgmt_port() { [ "$1" = "edge-gateway" ] && echo 9090 || echo 8081; }
metric_sum() { # <app> <metric-ERE>  파드 전체 합
  local sum=0 pod v port; port=$(mgmt_port "$1")
  for pod in $(app_pods "$1"); do
    v=$(pod_metrics "$pod" "$port" | grep -E "$2" | awk '{s+=$NF} END{printf "%.0f", s}')
    sum=$((sum + ${v:-0}))
  done
  echo "$sum"
}

PF_PIDS=""
PF_PORT=""
port_forward() { # <svc> <remote-port> -> PF_PORT (ticketing NS). 호출 측이 cleanup 에서 pf_stop 호출.
  PF_PORT=$((20000 + RANDOM % 20000))
  kc -n ticketing port-forward "svc/$1" "$PF_PORT:$2" >/dev/null 2>&1 &
  PF_PIDS="$PF_PIDS $!"
  local i=0
  while [ "$i" -lt 20 ]; do curl -s -o /dev/null --max-time 2 "http://127.0.0.1:$PF_PORT/" && return 0; sleep 1; i=$((i + 1)); done
  return 0
}
pf_stop() { for p in $PF_PIDS; do kill "$p" 2>/dev/null; done; PF_PIDS=""; }

# 재고 적재(내부 API, 게이트웨이 비노출) — 상태를 바꾸므로 confirm_load 일 때만 호출할 것
load_stock() { # <eventId> <sku> <quantity> [unitPrice] — 주문 금액이 단가 x 수량과 다르면 422 (기본값 = k6 AMOUNT 기본값)
  port_forward inventory-lock-service 8080
  local code avail
  code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 20 -X POST -H 'Content-Type: application/json' \
    -d "{\"eventId\":\"$1\",\"sku\":\"$2\",\"quantity\":$3,\"unitPrice\":${4:-${AMOUNT:-220000.00}}}" "http://127.0.0.1:$PF_PORT/internal/inventory/stock")
  avail=$(curl -s --max-time 10 "http://127.0.0.1:$PF_PORT/internal/inventory/stock/$1/$2" | jq -r '.available')
  pf_stop
  echo "stock-load status=$code available=$avail"
  [ "$code" = "200" ] && [ "$avail" = "$3" ]
}

# ---- 상태 기반 주입 트리거 (TS-107): 시간(초) 대신 "재고 확정 건수 증가분" 이 N 에 닿으면 반환한다(읽기 전용 메트릭 조회).
# 확정 건수 = inventory_confirm_total 파드 합. 반환 0=도달, 1=timeout(부하가 진행되지 않음 → 호출 측이 INVALID 처리).
confirm_count() { metric_sum inventory-lock-service '^inventory_confirm_total'; }
wait_confirmed_orders() { # <N> <timeout_s> [baseline]
  local n="$1" to="$2" base="${3:-}" t0 cur; t0=$(date +%s)
  [ -n "$base" ] || base=$(confirm_count)
  while [ $(( $(date +%s) - t0 )) -lt "$to" ]; do
    cur=$(confirm_count)
    if [ $((cur - base)) -ge "$n" ]; then log "상태 트리거: 확정 주문 +$((cur - base)) 건 관측(기준 $base -> $cur)"; return 0; fi
    sleep 1
  done
  log "상태 트리거 timeout: ${to}s 안에 확정 주문 +$n 건에 닿지 못함"; return 1
}
