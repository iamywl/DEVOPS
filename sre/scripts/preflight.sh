#!/usr/bin/env bash
# 시험 전 사전 조건 점검 (읽기 전용). FAIL 이 있으면 exit 1 — run-load.sh / measure-mttr.sh 가 먼저 호출한다.
#   preflight.sh [--cluster prod] [--min-idle 40] [--skip-host] [--force]
# 점검: ① 클러스터/노드 ② 7개 워크로드 Ready ③ Rollout Healthy ④ 데이터 계층(CNPG·Redis·Kafka) 건강 ⑤ 게이트웨이 도달
#       ⑥ 속도 제한 설정(Nginx limit_req · SCG RATE_*) 표시 — 부하 상한이 여기서 정해진다 ⑦ 호스트 CPU 여유 · dev 클러스터 가동 여부 · k6 한도
# shellcheck source=lib.sh
. "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
MIN_IDLE=40; SKIP_HOST=0; FORCE=0
while [ $# -gt 0 ]; do
  case "$1" in
    --cluster) CLUSTER="$2"; KUBECONFIG_FILE="$REPO_ROOT/infra/cluster/kubeconfig/$CLUSTER.yaml"; shift 2 ;;
    --min-idle) MIN_IDLE="$2"; shift 2 ;;
    --skip-host) SKIP_HOST=1; shift ;;
    --force) FORCE=1; shift ;;
    -h|--help) sed -n 2,7p "$0"; exit 0 ;;
    *) die "unknown option $1" ;;
  esac
done
need kubectl jq curl k6
[ -f "$KUBECONFIG_FILE" ] || die "kubeconfig $KUBECONFIG_FILE not found"
FAILED=0
pass() { printf 'PASS %s\n' "$*"; }
fail() { printf 'FAIL %s\n' "$*"; FAILED=1; }
warn() { printf 'WARN %s\n' "$*"; }
info() { printf 'INFO %s\n' "$*"; }

# ① 노드
NOT_READY=$(kc get nodes --no-headers 2>/dev/null | awk '$2 != "Ready" {print $1}' | tr '\n' ' ')
NNODES=$(kc get nodes --no-headers 2>/dev/null | wc -l | tr -d ' ')
if [ -z "$NOT_READY" ] && [ "$NNODES" -gt 0 ]; then pass "nodes: $NNODES 대 모두 Ready"; else fail "nodes: NotReady 또는 조회 실패 -> $NOT_READY"; fi

# ② 워크로드 (Deployment 또는 Rollout)
BAD=""
for d in edge-gateway queue-service catalog-search-service inventory-lock-service order-payment-service settlement-ledger-service notification-audit-worker; do
  if kc -n ticketing get rollout "$d" >/dev/null 2>&1; then
    want=$(kc -n ticketing get rollout "$d" -o 'jsonpath={.spec.replicas}'); ready=$(kc -n ticketing get rollout "$d" -o 'jsonpath={.status.availableReplicas}')
    phase=$(kc -n ticketing get rollout "$d" -o 'jsonpath={.status.phase}')
    [ "${ready:-0}" = "$want" ] && [ "$phase" = "Healthy" ] || BAD="$BAD $d(rollout ${ready:-0}/$want $phase)"
  else
    want=$(kc -n ticketing get deploy "$d" -o 'jsonpath={.spec.replicas}'); ready=$(kc -n ticketing get deploy "$d" -o 'jsonpath={.status.readyReplicas}')
    [ "${ready:-0}" = "$want" ] && [ -n "$want" ] || BAD="$BAD $d(${ready:-0}/${want:-?})"
  fi
done
[ -z "$BAD" ] && pass "ticketing: 7개 워크로드 Ready" || fail "ticketing: Ready 아님 ->$BAD"
RESTARTS=$(kc -n ticketing get pods -o json | jq -r '[.items[] | select(.status.phase=="Running") | .status.containerStatuses[]?.restartCount] | add // 0')
info "ticketing 파드 재시작 누계(시험 전 기준선): $RESTARTS"

# ④ 데이터 계층
PH=$(kc -n data get cluster.postgresql.cnpg.io pg-main -o 'jsonpath={.status.phase} ready={.status.readyInstances}/{.spec.instances} primary={.status.currentPrimary}')
case "$PH" in "Cluster in healthy state ready="*) pass "cnpg: $PH" ;; *) fail "cnpg: $PH" ;; esac
RM=$(redis_master_pod); REP=$(kc -n data exec "$RM" -c redis -- sh -c 'REDISCLI_AUTH="$REDIS_PASSWORD" redis-cli info replication' 2>/dev/null | tr -d '\r' | grep '^connected_slaves' | cut -d: -f2)
[ "${REP:-0}" = "2" ] && pass "redis: master=$RM connected_slaves=2" || fail "redis: master=${RM:-?} connected_slaves=${REP:-?}"
URP=$(kafka_x "$KAFKA_BIN/kafka-topics.sh" --bootstrap-server localhost:9092 --describe --under-replicated-partitions | grep -c Topic || true)
[ "$URP" = "0" ] && pass "kafka: under-replicated partitions 0" || fail "kafka: under-replicated partitions $URP"

# ⑤ 게이트웨이
BASE="${BASE_URL:-$(default_base_url)}"
CODE=$(curl -ks -o /dev/null -w '%{http_code}' --max-time 10 "$BASE/api/catalog/events")
[ "$CODE" = "200" ] && pass "gateway $BASE GET /api/catalog/events = 200" || fail "gateway $BASE -> $CODE"

# ⑥ 속도 제한 설정 (부하 상한이 여기서 결정된다)
NG=$(kc -n ticketing get configmap -o json 2>/dev/null | jq -r '.items[] | select(.metadata.name | startswith("edge-gateway-nginx")) | .data["nginx.conf"]' | grep -E 'limit_req_zone|limit_req zone' | sed 's/^ *//' | sort -u | tr '\n' ';')
info "nginx 속도 제한: ${NG:-조회 실패}"
RATEENV=$(kc -n ticketing get deploy edge-gateway -o json | jq -r '[.spec.template.spec.containers[0].env[]? | select(.name|startswith("RATE_")) | "\(.name)=\(.value)"] | join(" ")')
info "SCG RATE_* env: ${RATEENV:-(없음 -> 코드 기본값: catalog 500/1000, queue 50/100, orders 20/40, ledger 10/20 rps/burst)}"
case "$NG" in *"rate=100r/s"*) warn "Nginx 가 클라이언트 IP 당 100 r/s(burst 200) 로 제한 중 -> 단일 호스트 k6 의 처리량 시험은 429 가 지배한다(sre/README 사전 분석 P1). 의도한 것인지 확인." ;; esac

# ⑦ 호스트
if [ "$SKIP_HOST" = 0 ]; then
  NCPU=$(sysctl -n hw.ncpu); LOAD=$(sysctl -n vm.loadavg | awk '{print $2}')
  IDLE=$(top -l 2 -n 0 -s 1 2>/dev/null | grep 'CPU usage' | tail -1 | sed 's/[^0-9. ]//g' | awk '{print $3}')
  VMCPU=$(ps -axo pcpu,comm | awk '/Virtualization.VirtualMachine/ {s+=$1} END{printf "%.0f", s}')
  info "호스트: ${NCPU}코어, load1=$LOAD, CPU idle=${IDLE}%, VM 프로세스 CPU 합=${VMCPU}%(코어 1개=100%)"
  if awk -v i="${IDLE:-0}" -v m="$MIN_IDLE" 'BEGIN{exit !(i+0 >= m+0)}'; then pass "호스트 CPU idle ${IDLE}% >= ${MIN_IDLE}% (부하 발생기 여유)"; else
    if [ "$FORCE" = 1 ]; then warn "호스트 CPU idle ${IDLE}% < ${MIN_IDLE}% (--force 로 진행)"; else fail "호스트 CPU idle ${IDLE}% < ${MIN_IDLE}% — 다른 프로세스를 정리하거나 dev 클러스터를 멈춘 뒤 재시도(또는 --force)"; fi; fi
  ps -axr -o pcpu=,comm= 2>/dev/null | head -5 | sed 's/^ */INFO cpu-top: /'
  DEVUP=$(KUBECONFIG="$REPO_ROOT/infra/cluster/kubeconfig/dev.yaml" kubectl get nodes --request-timeout=5s --no-headers 2>/dev/null | wc -l | tr -d ' ')
  [ "$DEVUP" -gt 0 ] && warn "dev 클러스터가 가동 중(노드 $DEVUP 대) — vCPU 를 나눠 쓴다. 정지: tart stop dev-cp dev-w1 (시험 후 tart run 으로 복구, 사용자 승인 필요)" || info "dev 클러스터 정지 상태(또는 조회 불가)"
  ULIM=$(ulimit -n); [ "$ULIM" -ge 10240 ] && pass "ulimit -n=$ULIM" || warn "ulimit -n=$ULIM < 10240 -> VU 가 많으면 'too many open files' (ulimit -n 65536 후 실행)"
fi
info "k6: $(k6 version | head -1)"
echo
if [ "$FAILED" -ne 0 ]; then echo "RESULT FAIL (preflight)"; exit 1; fi
echo "RESULT PASS (preflight)"
