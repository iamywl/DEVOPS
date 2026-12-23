#!/usr/bin/env bash
# 클러스터 내부 분산 k6 부하 발생기 (NS loadgen). 호스트 1대 k6 는 nginx IP 당 100 r/s 제한(+ SCG catalog 키=IP 500 rps)에
# 막히므로, "부하 생성 파드를 여러 개" 띄워 소스 IP(=파드 IP)를 분산한다. 제한값은 건드리지 않는다(사용자 결정).
#
#   loadgen.sh plan  --test 01|03|... --pods N [옵션]        계획만 출력 (클러스터 변경 없음)
#   CONFIRM_LOAD=yes loadgen.sh run --test ... --pods N [옵션]   실제 실행
#   loadgen.sh ips   --cluster dev                          게이트웨이가 보는 소스 IP 확인(읽기 전용, nginx 접근 로그 + SCG 레이트리밋 키)
#   loadgen.sh clean --cluster dev [--all]                  Job/ConfigMap 삭제 (--all: NS·정책·ticketing 쪽 허용 규칙까지)
#
# 옵션:
#   --cluster dev|prod (기본 prod; prod 는 CONFIRM_LOAD=yes + CONFIRM_PROD=yes 둘 다 필요)
#   --test 01|03           실행할 기존 k6 스크립트 (sre/k6/01-read-spike.js, 03-hpa-cascade.js). 파일명을 직접 주려면 --script X.js
#   --pods N               Job parallelism = completions = N (파드 1개 = 소스 IP 1개)
#   --div KEY=VAL          전체 목표 VAL 을 N 으로 나눈 올림값을 파드별 환경변수 KEY 로 준다. VAL 이 "a,b,c" 면 원소별로 나눈다.
#                          예) --div PEAK_RPS=2000 --div START_RPS=100      (01)   /   --div STEPS=200,500,1000,1500,2000   (03)
#   --set KEY=VAL          파드 공통 환경변수 (나누지 않음). 예) --set HOLD_S=120 --set POOL=20
#   --max-rps-per-pod R    파드 1개가 낼 RPS 상한(기본 80). nginx 제한(IP 당 100 r/s, 게이트웨이 레플리카마다 따로)보다 낮게 잡는 안전 여유.
#                          --div 로 나눈 PEAK_RPS/STEPS 중 하나라도 이를 넘으면 거부한다. 넘는 것을 일부러 보려면 --allow-over.
#   --allow-over           상한 검사 생략(제한이 파드별로 걸리는지 보는 드라이런 용)
#   --stock N              (03) 실행 전 이벤트 재고 적재(기본 0=안 함). 적재 후 verify-invariants 로 정합성도 확인
#   --lead S               파드 시작 동기화 여유(기본 45초; 이미지 pull·스케줄 시간 포함)
#   --node NAME            생성기 파드를 이 노드에 고정(기본: edge-gateway/catalog-search 파드가 없는 노드를 "선호"할 뿐 강제 아님)
#   --cpu-limit M          파드 CPU limit(m) 기본 300, --cpu-request M 기본 50, --mem-limit Mi 기본 256 (dev 드라이런 실측: 파드당 CPU 평균 5~21m·최대 86m, 메모리 최대 33Mi; 300 rps/파드 까지)
#   --no-collect           관측 수집(collect-snapshot) 생략
#
# 산출: sre/reports/raw/<RUN_ID>-loadgen-<test>/   pod-logs/ pods.tsv per-pod.tsv aggregate.json aggregate.txt snapshots/ manifest.json
# shellcheck source=lib.sh
. "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

MODE="${1:-}"; shift || true
case "$MODE" in plan|run|ips|clean) ;; *) sed -n 2,34p "$0"; exit 2 ;; esac
LG_NS=loadgen
LG_IMAGE="${LG_IMAGE:-192.168.67.28:30500/loadgen/k6:1.5.0}"
TEST=""; SCRIPT=""; PODS=0; DIVS=""; SETS=""; MAXRPS=80; ALLOW_OVER=0; STOCK=0; LEAD=45; NODE=""; CPU_LIM=300; CPU_REQ=50; MEM_LIM=256; COLLECT=1; ALL=0
while [ $# -gt 0 ]; do
  case "$1" in
    --cluster) CLUSTER="$2"; KUBECONFIG_FILE="$REPO_ROOT/infra/cluster/kubeconfig/$CLUSTER.yaml"; shift 2 ;;
    --test) TEST="$2"; shift 2 ;;
    --script) SCRIPT="$2"; shift 2 ;;
    --pods) PODS="$2"; shift 2 ;;
    --div) DIVS="$DIVS $2"; shift 2 ;;
    --set) SETS="$SETS $2"; shift 2 ;;
    --max-rps-per-pod) MAXRPS="$2"; shift 2 ;;
    --allow-over) ALLOW_OVER=1; shift ;;
    --stock) STOCK="$2"; shift 2 ;;
    --lead) LEAD="$2"; shift 2 ;;
    --node) NODE="$2"; shift 2 ;;
    --cpu-limit) CPU_LIM="$2"; shift 2 ;;
    --cpu-request) CPU_REQ="$2"; shift 2 ;;
    --mem-limit) MEM_LIM="$2"; shift 2 ;;
    --no-collect) COLLECT=0; shift ;;
    --all) ALL=1; shift ;;
    *) die "unknown option $1" ;;
  esac
done
need kubectl jq python3
[ -f "$KUBECONFIG_FILE" ] || die "kubeconfig $KUBECONFIG_FILE not found"
K6DIR="$SRE_ROOT/k6"; MANI="$SRE_ROOT/k8s/loadgen"

# ------------------------------------------------------------------ ips: 소스 IP 가 파드 IP 로 보이는지 (읽기 전용)
if [ "$MODE" = ips ]; then
  echo "== 현재 loadgen 파드 IP"; kc -n "$LG_NS" get pods -o wide --no-headers 2>/dev/null | awk '{print $1,$6,$7}'
  echo "== edge-gateway nginx 접근 로그의 remote_addr 분포 (최근 2000줄/파드)"
  for p in $(kc -n ticketing get pods -l app.kubernetes.io/name=edge-gateway -o 'jsonpath={.items[*].metadata.name}'); do
    echo "-- $p"
    kc -n ticketing logs "$p" -c nginx --tail=2000 2>/dev/null | grep -a '"remote_addr"' | jq -r 'select(.user_agent|test("k6")) | .remote_addr + " " + (.status|tostring)' 2>/dev/null | sort | uniq -c | sort -rn | head -40
  done
  echo "== SCG 레이트리밋 키 (Redis ratelimit:ip:*) — 키가 파드 IP 인지"
  rp=$(redis_master_pod 2>/dev/null)
  [ -n "${rp:-}" ] && kc -n data exec "$rp" -c redis -- sh -c 'REDISCLI_AUTH="$REDIS_PASSWORD" redis-cli --scan --pattern "*ratelimit:ip:*"' 2>/dev/null | sed -n 1,60p
  exit 0
fi

# ------------------------------------------------------------------ clean
if [ "$MODE" = clean ]; then
  kc -n "$LG_NS" delete job --all --ignore-not-found 2>&1
  kc -n "$LG_NS" delete cm k6-scripts --ignore-not-found 2>&1
  if [ "$ALL" = 1 ]; then
    kc delete -f "$MANI/networkpolicy-edge-gateway-ingress.yaml" --ignore-not-found 2>&1
    kc delete ns "$LG_NS" --ignore-not-found 2>&1
  fi
  exit 0
fi

# ------------------------------------------------------------------ plan / run
case "$TEST" in 01) SCRIPT="${SCRIPT:-01-read-spike.js}" ;; 03) SCRIPT="${SCRIPT:-03-hpa-cascade.js}" ;; esac
[ -n "$SCRIPT" ] && [ -f "$K6DIR/$SCRIPT" ] || die "--test 01|03 또는 --script <sre/k6 안의 파일> 필요"
case "$PODS" in ''|*[!0-9]*|0) die "--pods N (양의 정수) 필요" ;; esac
[ "$PODS" -le 80 ] || die "--pods 는 ResourceQuota(80) 이하"

ceil_div() { awk -v a="$1" -v n="$2" 'BEGIN{printf "%d", (a + n - 1) / n}'; }
PERPOD_ENV=""; MAX_SEEN=0; SUMMARY_LINES=""
for kv in $DIVS; do
  k="${kv%%=*}"; v="${kv#*=}"; out=""; IFS=',' read -r -a arr <<< "$v"
  for x in "${arr[@]}"; do
    case "$x" in ''|*[!0-9]*) die "--div $kv: 정수만" ;; esac
    d=$(ceil_div "$x" "$PODS"); out="${out:+$out,}$d"
    case "$k" in PEAK_RPS|STEPS) [ "$d" -gt "$MAX_SEEN" ] && MAX_SEEN=$d ;; esac
  done
  PERPOD_ENV="$PERPOD_ENV $k=$out"; SUMMARY_LINES="$SUMMARY_LINES\n    $k: 전체 $v -> 파드당 $out (파드 $PODS 개 합계 최대 $(awk -v o="${out##*,}" -v n="$PODS" 'BEGIN{print o*n}'))"
done
for kv in $SETS; do PERPOD_ENV="$PERPOD_ENV $kv"; done
if [ "$MAX_SEEN" -gt "$MAXRPS" ] && [ "$ALLOW_OVER" != 1 ]; then
  die "파드당 최대 RPS ${MAX_SEEN} > 상한 ${MAXRPS}: --pods 를 늘리거나(최소 $(ceil_div $((MAX_SEEN * PODS)) "$MAXRPS")), 의도적이면 --allow-over"
fi

RUN_BASE="$(iso_now)"; RUN_ID="$RUN_BASE"; EVENT="evt-lg-$RUN_BASE"
DIR="$SRE_ROOT/reports/raw/$RUN_BASE-loadgen-${TEST:-custom}"
BASE_URL_IN="http://edge-gateway.ticketing.svc.cluster.local:8080"
cat <<PLAN
== loadgen plan
  cluster    $CLUSTER      image $LG_IMAGE
  script     $SCRIPT       pods $PODS (Indexed Job, 파드마다 소스 IP 1개)   RUN_BASE $RUN_BASE
  대상       $BASE_URL_IN  (ClusterIP 직접 — NodePort SNAT 을 거치지 않아 소스 IP 가 파드 IP 로 보존된다; 검증은 'loadgen.sh ips')
  파드당 환경변수:$(printf '%b' "$SUMMARY_LINES")
    공통: $SETS
  파드당 상한 ${MAXRPS} RPS$([ "$ALLOW_OVER" = 1 ] && echo ' (--allow-over: 상한 검사 생략)')  최대 파드당 RPS(계획) ${MAX_SEEN}
  파드 리소스 requests cpu ${CPU_REQ}m mem 64Mi / limits cpu ${CPU_LIM}m mem ${MEM_LIM}Mi   배치 ${NODE:-"edge-gateway/catalog-search 파드가 없는 노드 선호(강제 아님)"}
  재고 적재  ${STOCK} (03 만 의미)    시작 동기화 +${LEAD}s
  산출       $DIR
  단계       apply -k sre/k8s/loadgen -> ConfigMap -> [재고] -> collect-snapshot(+loadgen top) -> Job -> 로그 수거 -> aggregate
PLAN
if [ "${CONFIRM_LOAD:-}" != "yes" ]; then echo "(CONFIRM_LOAD=yes 가 아니므로 계획만 출력 — 클러스터 변경 없음)"; exit 0; fi
if [ "$CLUSTER" = prod ] && [ "${CONFIRM_PROD:-}" != "yes" ]; then die "prod 실행은 CONFIRM_PROD=yes 도 필요(사용자 승인 후)"; fi

mkdir -p "$DIR/pod-logs" "$DIR/snapshots"
BG_PIDS=""; STOPFILE="$DIR/.stop"; rm -f "$STOPFILE"
JOB_ACTIVE=0; GUARD_PID=""
del_job() { kc --request-timeout=15s -n "$LG_NS" delete job "$JOBNAME" --ignore-not-found --wait=false; }
# 부하가 남은 채 끝나면(Ctrl-C, 오류) Job 부터 지운다. 지우지 못하면 메모리 감시는 켜 둔다.
cleanup() {
  if [ "$JOB_ACTIVE" = 1 ]; then
    for _ in 1 2 3; do del_job && { JOB_ACTIVE=0; break; }; sleep 3; done
  fi
  if [ "$JOB_ACTIVE" = 1 ]; then
    echo "경고: 부하 Job($JOBNAME)을 지우지 못했다. 감시(PID $GUARD_PID)는 계속 돈다. 지우기: loadgen.sh clean --cluster $CLUSTER" >&2
  else touch "$STOPFILE"; fi
  for p in $BG_PIDS; do [ "$JOB_ACTIVE" = 1 ] && [ "$p" = "$GUARD_PID" ] && continue; kill "$p" 2>/dev/null; done
  pf_stop 2>/dev/null
}
trap cleanup EXIT

# ---- 1. 인프라 (NS/정책/쿼터) + 스크립트 ConfigMap
kc apply -k "$MANI" > "$DIR/apply-infra.txt" 2>&1 || { cat "$DIR/apply-infra.txt"; die "apply -k 실패"; }
cat "$DIR/apply-infra.txt"
kc -n "$LG_NS" delete cm k6-scripts --ignore-not-found >/dev/null
CMARGS=(--from-file="entry.sh=$MANI/entrypoint.sh")
ITEMS="          - {key: entry.sh, path: entry.sh, mode: 365}"   # 0555
for f in "$K6DIR"/*.js "$K6DIR"/lib/*.js; do
  rel="${f#$K6DIR/}"; key="${rel//\//__}"
  CMARGS+=(--from-file="$key=$f")
  ITEMS="$ITEMS
          - {key: $key, path: $rel}"
done
kc -n "$LG_NS" create cm k6-scripts "${CMARGS[@]}" >/dev/null
kc -n "$LG_NS" label cm k6-scripts app.kubernetes.io/name=k6-scripts app.kubernetes.io/part-of=ticketing app.kubernetes.io/component=load-generator >/dev/null

# ---- 2. 이벤트 재고 (03 용)
if [ "$STOCK" -gt 0 ]; then
  log "load stock $EVENT/VIP = $STOCK"
  load_stock "$EVENT" VIP "$STOCK" > "$DIR/stock-load.txt"; cat "$DIR/stock-load.txt"; grep -q "status=200" "$DIR/stock-load.txt" || die "재고 적재 실패"
  "$SRE_ROOT/scripts/verify-invariants.sh" --cluster "$CLUSTER" --capture-baseline "$DIR/baseline.kv" >/dev/null
  PERPOD_ENV="$PERPOD_ENV EVENT_ID=$EVENT SKU=VIP STOCK=$STOCK"
fi

# ---- 3. Job 매니페스트 (generate)
START_AT=$(( $(date +%s) + LEAD ))
ENVYAML=""
for kv in $PERPOD_ENV; do k="${kv%%=*}"; v="${kv#*=}"; ENVYAML="$ENVYAML
        - {name: $k, value: \"$v\"}"; done
NODESEL=""; [ -n "$NODE" ] && NODESEL="      nodeSelector: {kubernetes.io/hostname: $NODE}"
JOBNAME="k6-$(printf %s "$RUN_BASE" | tr 'A-Z' 'a-z')"
cat > "$DIR/job.yaml" <<EOF
apiVersion: batch/v1
kind: Job
metadata:
  name: $JOBNAME
  namespace: $LG_NS
  labels: {app.kubernetes.io/name: loadgen-k6, app.kubernetes.io/part-of: ticketing, app.kubernetes.io/component: load-generator}
spec:
  completionMode: Indexed
  completions: $PODS
  parallelism: $PODS
  backoffLimit: 0
  ttlSecondsAfterFinished: 3600
  template:
    metadata:
      labels: {app.kubernetes.io/name: loadgen-k6, app.kubernetes.io/part-of: ticketing, app.kubernetes.io/component: load-generator}
    spec:
      restartPolicy: Never
      automountServiceAccountToken: false
      enableServiceLinks: false
$NODESEL
      securityContext: {runAsNonRoot: true, runAsUser: 10001, runAsGroup: 10001, fsGroup: 10001, seccompProfile: {type: RuntimeDefault}}
      affinity:
        podAntiAffinity:
          preferredDuringSchedulingIgnoredDuringExecution:
          - weight: 100
            podAffinityTerm:
              topologyKey: kubernetes.io/hostname
              namespaceSelector: {matchLabels: {kubernetes.io/metadata.name: ticketing}}
              labelSelector: {matchExpressions: [{key: app.kubernetes.io/name, operator: In, values: [edge-gateway, catalog-search-service]}]}
      topologySpreadConstraints:
      - {maxSkew: 1, topologyKey: kubernetes.io/hostname, whenUnsatisfiable: ScheduleAnyway, labelSelector: {matchLabels: {app.kubernetes.io/name: loadgen-k6}}}
      containers:
      - name: k6
        image: $LG_IMAGE
        imagePullPolicy: IfNotPresent
        command: ["/bin/sh", "/scripts/entry.sh"]
        env:
        - {name: BASE_URL, value: "$BASE_URL_IN"}
        - {name: K6_SCRIPT, value: "$SCRIPT"}
        - {name: RUN_BASE, value: "$RUN_BASE"}
        - {name: START_AT, value: "$START_AT"}
        - {name: POD_NAME, valueFrom: {fieldRef: {fieldPath: metadata.name}}}
        - {name: POD_IP, valueFrom: {fieldRef: {fieldPath: status.podIP}}}
        - {name: NODE_NAME, valueFrom: {fieldRef: {fieldPath: spec.nodeName}}}$ENVYAML
        resources:
          requests: {cpu: ${CPU_REQ}m, memory: 64Mi}
          limits: {cpu: ${CPU_LIM}m, memory: ${MEM_LIM}Mi}
        securityContext: {allowPrivilegeEscalation: false, readOnlyRootFilesystem: true, runAsNonRoot: true, capabilities: {drop: [ALL]}}
        volumeMounts:
        - {name: scripts, mountPath: /scripts, readOnly: true}
        - {name: tmp, mountPath: /tmp}
      volumes:
      - name: scripts
        configMap:
          name: k6-scripts
          defaultMode: 292
          items:
$ITEMS
      - {name: tmp, emptyDir: {sizeLimit: 64Mi}}
EOF
kc apply --dry-run=server -f "$DIR/job.yaml" > "$DIR/job-dryrun.txt" 2>&1 || { cat "$DIR/job-dryrun.txt"; die "Job 서버 dry-run 실패(정책/스키마)"; }

# ---- 4. 관측 수집 + 사전 상태
kc -n ticketing get hpa -o wide > "$DIR/hpa-before.txt" 2>&1
kc top nodes > "$DIR/top-nodes-before.txt" 2>&1
if [ "$COLLECT" = 1 ]; then
  "$SRE_ROOT/scripts/collect-snapshot.sh" --cluster "$CLUSTER" --out "$DIR/snapshots" --interval 15 ${COLLECT_JVM:+--jvm} --stop-file "$STOPFILE" >/dev/null 2>&1 &
  BG_PIDS="$BG_PIDS $!"
fi
# PG_SAMPLE=1: pg_stat_activity(롤·상태·대기 이벤트) + 동기복제 상태 3초 표본 (02 같은 쓰기 시험용)
if [ -n "${PG_SAMPLE:-}" ]; then "$SRE_ROOT/scripts/pg-sampler.sh" --cluster "$CLUSTER" --out "$DIR/pgactivity.txt" --stop-file "$STOPFILE" >/dev/null 2>&1 & BG_PIDS="$BG_PIDS $!"; fi
[ "$TEST" = "01" ] && "$SRE_ROOT/scripts/cache-ratio.sh" snap "$DIR/cache-before.txt" >/dev/null 2>&1
# HIST_APPS="catalog-search-service edge-gateway": 서버측 http_server_requests 히스토그램 전/후 스냅샷 -> 구간 서버측 p50/p95/p99 (hist-p95.py)
for a in ${HIST_APPS:-}; do python3 -I "$SRE_ROOT/scripts/hist-p95.py" snap "$a" "$DIR/hist-$a-before.json" --cluster "$CLUSTER"; done

# ---- 5. 실행
T0=$(now_ms); log "job $JOBNAME apply (START_AT=$START_AT, +${LEAD}s)"
JOB_ACTIVE=1
kc apply -f "$DIR/job.yaml" > "$DIR/job-apply.txt" 2>&1 || die "Job apply 실패"
# TS-143: 워커 메모리가 MEM_ABORT_PCT(기본 85) 이상이면 Job 을 지워 시험을 멈춘다
"$SRE_ROOT/scripts/mem-guard.sh" "$CLUSTER" "$LG_NS" "$JOBNAME" "${MEM_ABORT_PCT:-85}" "$STOPFILE" > "$DIR/mem-guard.txt" 2>&1 & GUARD_PID=$!; BG_PIDS="$BG_PIDS $GUARD_PID"
# 예상 길이 + 여유만큼 기다린다 (최대 40분). API 오류로 wait 가 끝나도 Job 이 끝난 것으로 보지 않는다.
DEADLINE=$(( $(date +%s) + ${JOB_WAIT_MAX:-2400} )); SEEN=0
while :; do
  kc -n "$LG_NS" wait --for=condition=complete "job/$JOBNAME" --timeout=30s > "$DIR/job-wait.txt" 2>&1; WRC=$?
  if [ "$WRC" = 0 ]; then JOB_ACTIVE=0; break; fi
  ST="$(kc --request-timeout=15s -n "$LG_NS" get job "$JOBNAME" -o 'jsonpath={.status.conditions[?(@.type=="Failed")].status}' 2>&1)"
  case "$ST" in *NotFound*|True) JOB_ACTIVE=0; break ;; esac
  N="$(grep -c ABORT "$DIR/mem-guard.txt")"; [ "$N" -gt "$SEEN" ] && { grep ABORT "$DIR/mem-guard.txt" | tail -1 >&2; SEEN=$N; }
  if [ "$(date +%s)" -ge "$DEADLINE" ]; then
    echo "ABORT: 시간 안에 끝나지 않아 Job 을 지운다" | tee -a "$DIR/job-wait.txt" >&2; ABORTED=1
    del_job && JOB_ACTIVE=0; break
  fi
  sleep 2
done
cat "$DIR/job-wait.txt"
T1=$(now_ms)
sleep 5; [ "$JOB_ACTIVE" = 0 ] && touch "$STOPFILE"
if grep -q ABORT "$DIR/mem-guard.txt"; then cat "$DIR/mem-guard.txt"; ABORTED=1; fi

# ---- 6. 수거
kc -n "$LG_NS" get pods -l "job-name=$JOBNAME" -o wide > "$DIR/pods-wide.txt" 2>&1
kc -n "$LG_NS" get pods -l "job-name=$JOBNAME" -o json | jq -r '.items[] | [.metadata.annotations["batch.kubernetes.io/job-completion-index"], .metadata.name, .status.podIP, .spec.nodeName, .status.phase] | @tsv' | sort -n > "$DIR/pods.tsv"
for p in $(kc -n "$LG_NS" get pods -l "job-name=$JOBNAME" -o 'jsonpath={.items[*].metadata.name}'); do kc -n "$LG_NS" logs "$p" > "$DIR/pod-logs/$p.log" 2>&1; done
kc -n "$LG_NS" get events --sort-by=.lastTimestamp > "$DIR/events-loadgen.txt" 2>&1
kc -n ticketing get hpa -o wide > "$DIR/hpa-after.txt" 2>&1
for a in ${HIST_APPS:-}; do python3 -I "$SRE_ROOT/scripts/hist-p95.py" snap "$a" "$DIR/hist-$a-after.json" --cluster "$CLUSTER" && python3 -I "$SRE_ROOT/scripts/hist-p95.py" diff "$DIR/hist-$a-before.json" "$DIR/hist-$a-after.json" > "$DIR/hist-$a.tsv"; done
[ "$TEST" = "01" ] && { "$SRE_ROOT/scripts/cache-ratio.sh" snap "$DIR/cache-after.txt" >/dev/null 2>&1; "$SRE_ROOT/scripts/cache-ratio.sh" diff "$DIR/cache-before.txt" "$DIR/cache-after.txt" > "$DIR/cache-ratio.txt" 2>&1; }
python3 -I "$SRE_ROOT/scripts/loadgen-aggregate.py" --dir "$DIR" --cpu-limit-m "$CPU_LIM" | tee "$DIR/aggregate.txt"
jq -n --arg run "$RUN_BASE" --arg test "${TEST:-custom}" --arg script "$SCRIPT" --arg cluster "$CLUSTER" --argjson pods "$PODS" --arg env "$PERPOD_ENV" --arg img "$LG_IMAGE" \
  --argjson t0 "$T0" --argjson t1 "$T1" --argjson start_at "$START_AT" --argjson wait_rc "$WRC" --argjson stock "$STOCK" --arg event "$EVENT" \
  '{run_id:$run,test:$test,script:$script,cluster:$cluster,pods:$pods,per_pod_env:$env,image:$img,apply_ms:$t0,done_ms:$t1,start_at_epoch:$start_at,job_wait_rc:$wait_rc,stock:$stock,event:$event}' > "$DIR/manifest.json"
if [ "$STOCK" -gt 0 ]; then
  "$SRE_ROOT/scripts/verify-invariants.sh" --cluster "$CLUSTER" --event "$EVENT" --sku VIP --initial "$STOCK" --baseline "$DIR/baseline.kv" --json-out "$DIR/verify.json" > "$DIR/verify.txt" 2>&1; tail -5 "$DIR/verify.txt"
fi
log "done: $DIR (Job 은 ttl 1h 후 자동 삭제; 즉시 정리: loadgen.sh clean --cluster $CLUSTER)"
[ "${ABORTED:-0}" = 1 ] && die "메모리 기준 또는 시간 제한으로 시험을 중단했다. 이 실행의 수치는 결과로 쓰지 않는다($DIR/mem-guard.txt, job-wait.txt)"
exit 0
