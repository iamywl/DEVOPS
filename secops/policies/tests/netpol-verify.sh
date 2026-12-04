#!/usr/bin/env bash
# Usage: secops/policies/tests/netpol-verify.sh <dev|prod>
#   CiliumNetworkPolicy 실증: 임시 디버그 파드(서비스와 같은 라벨 -> 같은 정책 적용, 단 Readiness 를 영원히 실패시켜 Service 엔드포인트에서 제외)
#   로 '허용 경로는 열리고, 허용 안 된 Egress/Ingress 는 차단'되는지 확인한 뒤 Hubble DROPPED verdict 를 출력한다.
#   종료 시(성공/실패 모두) 디버그 파드를 삭제한다. 실패 항목이 있으면 exit 1.   bash 3.2 호환.
set -uo pipefail
CLUSTER="${1:-}"
case "$CLUSTER" in dev|prod) ;; *) echo "usage: $0 <dev|prod>" >&2; exit 2 ;; esac
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
export KUBECONFIG="${KUBECONFIG_FILE:-$REPO_ROOT/infra/cluster/kubeconfig/$CLUSTER.yaml}"
IMG="busybox:1.37.0"
FAILED=0
cleanup() {
  kubectl -n ticketing delete pod np-catalog np-edge np-unlabeled --ignore-not-found --wait=false --grace-period=1 >/dev/null
  kubectl -n default delete pod np-outside --ignore-not-found --wait=false --grace-period=1 >/dev/null
}
trap cleanup EXIT

mkpod() { # <ns> <name> <app-label> <component>
  cat <<YAML | kubectl apply -f - >/dev/null
apiVersion: v1
kind: Pod
metadata:
  name: $2
  namespace: $1
  labels:
    app.kubernetes.io/name: $3
    app.kubernetes.io/part-of: ticketing
    app.kubernetes.io/component: $4
spec:
  automountServiceAccountToken: false
  securityContext: {runAsNonRoot: true, runAsUser: 10001, seccompProfile: {type: RuntimeDefault}}
  containers:
    - name: t
      image: $IMG
      command: ["sleep", "3600"]
      securityContext: {allowPrivilegeEscalation: false, readOnlyRootFilesystem: true, capabilities: {drop: [ALL]}}
      resources: {requests: {cpu: 10m, memory: 16Mi}, limits: {cpu: 100m, memory: 64Mi}}
      # 영원히 NotReady -> 같은 라벨의 Service 로 실트래픽이 들어오지 않는다
      readinessProbe: {exec: {command: ["/bin/false"]}, periodSeconds: 3600}
YAML
}
t() { # <pod> <ns> <ALLOW|BLOCK> <desc> <sh-cmd>
  local pod="$1" ns="$2" want="$3" desc="$4" cmd="$5" rc
  kubectl -n "$ns" exec "$pod" -c t -- sh -c "$cmd" >/dev/null 2>&1; rc=$?
  if [ "$want" = ALLOW ] && [ "$rc" -eq 0 ]; then echo "PASS [$pod] ALLOW $desc"
  elif [ "$want" = BLOCK ] && [ "$rc" -ne 0 ]; then echo "PASS [$pod] BLOCK $desc (rc=$rc)"
  else echo "FAIL [$pod] expected $want but rc=$rc : $desc"; FAILED=1; fi
}

# 이전 실행의 잔여 파드(Terminating 포함)가 완전히 사라진 뒤 시작 — 잔여 파드가 결과를 오염시킨 실패(run2) 방지
cleanup
kubectl -n ticketing wait --for=delete pod/np-catalog pod/np-edge pod/np-unlabeled --timeout=90s >/dev/null 2>&1
kubectl -n default wait --for=delete pod/np-outside --timeout=90s >/dev/null 2>&1
echo "== netpol-verify $CLUSTER ($(date -u +%FT%TZ))"
mkpod ticketing np-catalog catalog-search-service backend
mkpod ticketing np-edge edge-gateway gateway
mkpod ticketing np-unlabeled netpol-probe test
# 정책이 없는 default NS 의 파드 (Gatekeeper/CNP 대상 아님) — Ingress 차단 확인용
kubectl -n default apply -f - >/dev/null <<YAML
apiVersion: v1
kind: Pod
metadata: {name: np-outside, namespace: default}
spec:
  automountServiceAccountToken: false
  securityContext: {runAsNonRoot: true, runAsUser: 10001, seccompProfile: {type: RuntimeDefault}}
  containers:
    - name: t
      image: $IMG
      command: ["sleep", "3600"]
      securityContext: {allowPrivilegeEscalation: false, readOnlyRootFilesystem: true, capabilities: {drop: [ALL]}}
      resources: {requests: {cpu: 10m, memory: 16Mi}, limits: {cpu: 100m, memory: 64Mi}}
YAML
# 파드는 일부러 NotReady 이므로 'Ready' 가 아니라 컨테이너 running 을 기다린다
for p in np-catalog np-edge np-unlabeled; do
  until [ -n "$(kubectl -n ticketing get pod $p -o jsonpath='{.status.containerStatuses[0].state.running.startedAt}' 2>/dev/null)" ]; do sleep 2; done
done
kubectl -n default wait --for=condition=Ready pod/np-outside --timeout=120s >/dev/null

CATALOG_IP=$(kubectl -n ticketing get pods -l app.kubernetes.io/name=catalog-search-service,app.kubernetes.io/component=backend --field-selector=status.phase=Running -o json | jq -r '[.items[]|select(.metadata.name!="np-catalog")][0].status.podIP')
echo "catalog pod IP (real) = $CATALOG_IP"

echo "--- (b) 허용된 경로"
t np-catalog ticketing ALLOW "catalog -> kube-dns 53 (nslookup redis-sentinel.data.svc.cluster.local)" "nslookup redis-sentinel.data.svc.cluster.local"
t np-catalog ticketing ALLOW "catalog -> Redis Sentinel 26379" "nc -z -w 3 redis-sentinel.data.svc 26379"
t np-catalog ticketing ALLOW "catalog -> PG pg-main-ro 5432" "nc -z -w 3 pg-main-ro.data.svc 5432"
t np-catalog ticketing ALLOW "catalog -> PG pg-main-rw 5432" "nc -z -w 3 pg-main-rw.data.svc 5432"
t np-edge ticketing ALLOW "edge -> catalog-search-service:8080 HTTP GET /api/catalog/events" "wget -q -T 5 -O /dev/null http://catalog-search-service:8080/api/catalog/events"
t np-edge ticketing ALLOW "[L7] edge -> catalog GET /api/catalog/events -> 200" "wget -S -T 5 -O /dev/null http://catalog-search-service:8080/api/catalog/events 2>&1 | grep -q 'HTTP/1.1 200'"
t np-edge ticketing ALLOW "edge -> Redis 26379" "nc -z -w 3 redis-sentinel.data.svc 26379"

echo "--- (a) 허용 안 된 Egress / Ingress"
t np-catalog ticketing BLOCK "catalog -> 외부 1.1.1.1:443" "nc -z -w 3 1.1.1.1 443"
t np-catalog ticketing BLOCK "catalog -> order-payment-service:8080 (직접 호출)" "wget -q -T 4 -O /dev/null http://order-payment-service:8080/"
t np-catalog ticketing BLOCK "catalog -> Kafka 9092 (catalog 는 Kafka 불필요)" "nc -z -w 3 kafka-main-kafka-bootstrap.data.svc 9092"
t np-catalog ticketing BLOCK "catalog -> edge-gateway:8080 (역방향)" "wget -q -T 4 -O /dev/null http://edge-gateway:8080/"
t np-edge ticketing ALLOW "[L7] edge -> catalog POST -> HTTP 403 (Cilium Envoy 가 응답: GET 만 허용)" "wget -S -T 5 -O /dev/null --post-data='{}' http://catalog-search-service:8080/api/catalog/events 2>&1 | grep -q 'HTTP/1.1 403'"
t np-edge ticketing BLOCK "edge -> inventory-lock-service:8080 (edge 는 inventory 직접 호출 금지)" "wget -q -T 4 -O /dev/null http://inventory-lock-service:8080/"
t np-edge ticketing BLOCK "edge -> PG 5432 (edge 는 DB 접근 금지)" "nc -z -w 3 pg-main-rw.data.svc 5432"
t np-unlabeled ticketing BLOCK "라벨 없는(default-deny 만 적용) 파드 -> kube-dns 조회" "nslookup -timeout=3 kubernetes.default.svc.cluster.local"
t np-unlabeled ticketing BLOCK "라벨 없는 파드 -> 외부 1.1.1.1:443" "nc -z -w 3 1.1.1.1 443"
t np-outside default BLOCK "[Ingress] default NS 파드 -> catalog 파드 $CATALOG_IP:8080" "wget -q -T 4 -O /dev/null http://$CATALOG_IP:8080/actuator/health"
t np-outside default BLOCK "[Ingress] default NS 파드 -> catalog 파드 관리포트 $CATALOG_IP:8081" "wget -q -T 4 -O /dev/null http://$CATALOG_IP:8081/actuator/health/liveness"

echo
echo "--- (c) Hubble DROPPED verdict (hubble-relay 경유, 최근 3분, ticketing 관련)"
RIP=$(kubectl -n kube-system get svc hubble-relay -o jsonpath='{.spec.clusterIP}')
AG=$(kubectl -n kube-system get pods -l k8s-app=cilium -o jsonpath='{.items[0].metadata.name}')
hub() { kubectl -n kube-system exec "$AG" -c cilium-agent -- hubble observe --server "$RIP:80" --verdict DROPPED --since 5m "$@" 2>&1; }
echo "[Egress DROP] np-catalog -> 1.1.1.1:443, order-payment, Kafka, edge"
hub --from-pod ticketing/np-catalog | grep -E "Policy denied" | awk '{ $1=$2=$3=""; print }' | sort | uniq -c | sort -rn | head -8
echo "[Egress DROP] np-edge -> inventory-lock, PG"
hub --from-pod ticketing/np-edge | grep -E "Policy denied" | awk '{ $1=$2=$3=""; print }' | sort | uniq -c | sort -rn | head -6
echo "[Egress DROP] np-unlabeled (default-deny only) -> kube-dns / 1.1.1.1"
hub --from-pod ticketing/np-unlabeled | grep -E "Policy denied" | awk '{ $1=$2=$3=""; print }' | sort | uniq -c | sort -rn | head -6
echo "[Ingress DROP] default/np-outside -> catalog pod (catalog 의 Ingress 정책이 차단)"
hub --from-pod default/np-outside | grep -E "Policy denied|INGRESS DENIED" | head -6
echo "[L7] Hubble http 플로우: np-edge -> catalog (GET 200 / POST 403)"
kubectl -n kube-system exec "$AG" -c cilium-agent -- hubble observe --server "$RIP:80" --since 5m --protocol http --from-pod ticketing/np-edge 2>&1 | grep -E "http-request|http-response" | grep -E "GET|POST|403|200" | head -6
echo "[원본 flow 예시 — 시각 포함]"
hub --from-pod ticketing/np-catalog --last 4
echo
if [ "$FAILED" -ne 0 ]; then echo "RESULT FAIL ($CLUSTER)"; exit 1; fi
echo "RESULT PASS ($CLUSTER)"
