#!/usr/bin/env bash
# Usage: secops/trivy/seed-cache.sh <dev|prod>
# Trivy DB 캐시 PVC(trivy-cache)가 비어 있으면 호스트의 ~/Library/Caches/trivy/{db,java-db} 를 복사한다 (TS-022: 파드 안 다운로드는 Java DB 만 15분+).
# 호스트 캐시도 공식 DB(`trivy` 가 내려받은 것)이며, 오퍼레이터의 init 컨테이너가 NextUpdate 가 지나면 알아서 갱신한다.
# 멱등: PVC 에 db/metadata.json 과 java-db/metadata.json 이 있으면 'SKIP', 복사했으면 'SEEDED' 를 출력.
set -uo pipefail
C="${1:-}"; case "$C" in dev|prod) ;; *) echo "usage: $0 <dev|prod>" >&2; exit 2 ;; esac
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
K() { kubectl --kubeconfig "$REPO_ROOT/infra/cluster/kubeconfig/$C.yaml" -n trivy-system "$@"; }
SRC="${TRIVY_HOST_CACHE:-$HOME/Library/Caches/trivy}"
cleanup() { K delete pod trivy-cache-seed --ignore-not-found --grace-period=1 --wait=true >/dev/null; }
trap cleanup EXIT
K delete pod trivy-cache-seed --ignore-not-found --grace-period=1 --wait=true >/dev/null
# 오퍼레이터가 스캔 Job 으로 PVC 를 쓰는 중이어도 RWO 는 같은 노드면 공유된다(local-path 는 노드 고정).
K apply -f - >/dev/null <<YAML
apiVersion: v1
kind: Pod
metadata:
  name: trivy-cache-seed
  namespace: trivy-system
  labels: {app.kubernetes.io/name: trivy-cache-seed, app.kubernetes.io/part-of: ticketing, app.kubernetes.io/component: security-scan}
spec:
  automountServiceAccountToken: false
  restartPolicy: Never
  securityContext: {runAsNonRoot: true, runAsUser: 10001, fsGroup: 10001, seccompProfile: {type: RuntimeDefault}}
  containers:
    - name: seed
      image: busybox:1.37.0
      command: ["sleep", "1800"]
      securityContext: {allowPrivilegeEscalation: false, readOnlyRootFilesystem: true, capabilities: {drop: [ALL]}}
      resources: {requests: {cpu: 10m, memory: 16Mi}, limits: {cpu: 200m, memory: 64Mi}}
      volumeMounts: [{name: cache, mountPath: /cache}]
  volumes: [{name: cache, persistentVolumeClaim: {claimName: trivy-cache}}]
YAML
K wait --for=condition=Ready pod/trivy-cache-seed --timeout=180s >/dev/null || { echo "ERROR: seed pod not ready" >&2; exit 1; }
if K exec trivy-cache-seed -- sh -c 'test -f /cache/db/metadata.json && test -f /cache/java-db/metadata.json'; then echo "SKIP ($C): 캐시 이미 존재"; exit 0; fi
[ -f "$SRC/db/metadata.json" ] && [ -f "$SRC/java-db/metadata.json" ] || { echo "ERROR: 호스트 캐시($SRC)에 db/java-db 없음 — 'trivy image --download-db-only && trivy image --download-java-db-only' 먼저" >&2; exit 1; }
COPYFILE_DISABLE=1 tar -C "$SRC" -cf - db java-db | K exec -i trivy-cache-seed -- tar -xf - -C /cache || { echo "ERROR: 복사 실패" >&2; exit 1; }
echo "SEEDED ($C): $(K exec trivy-cache-seed -- du -sh /cache | cut -f1)"
