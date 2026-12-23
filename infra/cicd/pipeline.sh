#!/usr/bin/env bash
# Usage: infra/cicd/pipeline.sh [--dry-run] [--skip-tests] [--services "svc1 svc2"] [--tag TAG] [--report-dir DIR]
#
#   CI 파이프라인을 로컬에서 그대로 재현한다 (Jenkins/Harbor 없음 — 새 CI 서버는 설치하지 않는다).
#   .github/workflows/ci.yml 은 같은 단계를 GitHub Actions 로 옮긴 "미실행 초안"이다.
#
#   1 lint   : overlay 렌더(dev/staging/prod) + 정책 검사(:latest 금지, 필수 라벨, runAsNonRoot, resources) + bash -n
#   2 build  : ./gradlew cleanTest build -x integrationTest (컴파일 + 단위 테스트 + bootJar; cleanTest 로 캐시된 결과 재사용을 막는다)
#   3 test   : ./gradlew cleanIntegrationTest integrationTest (Testcontainers: Docker 필요)
#   4 image  : docker build (서비스당 1개, 태그 = ci-<sha7>[-dirty]-<UTC시각> — 기존 0.1.x 태그를 덮어쓰지 않는다, TS-020)
#   5 trivy  : trivy image --severity $TRIVY_SEVERITY --exit-code 1   (임계 초과가 하나라도 있으면 파이프라인 실패)
#   6 push   : infra/cicd/push-images.sh $TAG               (--dry-run 이면 건너뛰고 "무엇을 올릴지"만 출력)
#   7 propose: overlay 의 images.newTag 갱신 "제안" 출력 (파일은 수정하지 않는다 — 커밋은 사람이)
#
#   Fail-closed: 어느 단계든 실패하면 즉시 중단하고 이후 단계(특히 push)는 실행하지 않는다. 임계 완화 옵션은 없다.
#
# 환경 변수: TRIVY_SEVERITY(기본 CRITICAL; 더 엄격하게 HIGH,CRITICAL 가능 — 완화는 의도적으로 문서화하지 않음)
#            JAVA_HOME(기본 /opt/homebrew/opt/openjdk@21), REGISTRY(기본 192.168.67.28:30500)
set -uo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
REGISTRY="${REGISTRY:-192.168.67.28:30500}"
export JAVA_HOME="${JAVA_HOME:-/opt/homebrew/opt/openjdk@21}"
TRIVY_SEVERITY="${TRIVY_SEVERITY:-CRITICAL}"
ALL_SERVICES="edge-gateway queue-service catalog-search-service inventory-lock-service order-payment-service settlement-ledger-service notification-audit-worker"
SERVICES="$ALL_SERVICES"; DRY=0; SKIP_TESTS=0; TAG=""; REPORT_DIR=""
while [ $# -gt 0 ]; do
  case "$1" in
    --dry-run) DRY=1 ;; --skip-tests) SKIP_TESTS=1 ;;
    --services) SERVICES="$2"; shift ;; --tag) TAG="$2"; shift ;; --report-dir) REPORT_DIR="$2"; shift ;;
    -h|--help) sed -n 2,22p "$0"; exit 0 ;;
    *) echo "unknown option: $1" >&2; exit 2 ;;
  esac; shift
done
cd "$REPO_ROOT"
if [ -z "$TAG" ]; then
  sha=$(git rev-parse --short HEAD 2>/dev/null || echo nogit)
  git diff --quiet HEAD 2>/dev/null && [ -z "$(git ls-files --others --exclude-standard -- services infra/k8s | head -1)" ] || sha="$sha-dirty"
  TAG="ci-$sha-$(date -u +%Y%m%d%H%M%S)"
fi
case "$TAG" in latest|"") echo "ERROR: ':latest' 금지" >&2; exit 2 ;; esac
REPORT_DIR="${REPORT_DIR:-$REPO_ROOT/docs/evidence/phase3/cicd/pipeline-$TAG}"
mkdir -p "$REPORT_DIR"

T_ALL=$(date +%s); STAGE_LOG=""
stage() { STAGE="$1"; T0=$(date +%s); echo; echo "================ [$1] $(date '+%F %T') ================"; }
stage_ok() { local d=$(( $(date +%s) - T0 )); STAGE_LOG="$STAGE_LOG\n  PASS  $STAGE (${d}s)"; echo "---- [$STAGE] PASS (${d}s)"; }
fail_stage() { local d=$(( $(date +%s) - T0 )); STAGE_LOG="$STAGE_LOG\n  FAIL  $STAGE (${d}s) $*"; echo "---- [$STAGE] FAIL (${d}s) $*"; summary 1; }
summary() {
  echo; echo "================ SUMMARY (tag=$TAG dry-run=$DRY total=$(( $(date +%s) - T_ALL ))s) ================"
  printf '%b\n' "$STAGE_LOG"
  [ "$1" = 0 ] && echo "RESULT PASS" || echo "RESULT FAIL (stage: $STAGE) — 이후 단계는 실행하지 않았다"
  exit "$1"
}
echo "pipeline start: tag=$TAG services=[$SERVICES] dry-run=$DRY skip-tests=$SKIP_TESTS trivy-severity=$TRIVY_SEVERITY report-dir=$REPORT_DIR"
echo "java: $("$JAVA_HOME/bin/java" -version 2>&1 | head -1)  trivy: $(trivy --version | head -1)  docker: $(docker version --format '{{.Server.Version}}' 2>/dev/null)"

# ---------------------------------------------------------------- 1 lint
stage lint
for o in dev staging prod; do
  kubectl kustomize "infra/k8s/overlays/$o" > "$REPORT_DIR/render-$o.yaml" || fail_stage "kustomize overlay $o 렌더 실패"
done
python3 - "$REPORT_DIR" <<'PY' || fail_stage "정책 검사 실패"
import sys, yaml
bad = []
for o in ("dev", "staging", "prod"):
    docs = [d for d in yaml.safe_load_all(open(f"{sys.argv[1]}/render-{o}.yaml")) if d]
    for d in docs:
        if d["kind"] not in ("Deployment", "Rollout"):
            continue
        if d["kind"] == "Rollout" and "workloadRef" in d["spec"]:
            continue                      # 템플릿은 참조 Deployment 에서 검사된다
        n = f'{o}/{d["kind"]}/{d["metadata"]["name"]}'
        t = d["spec"]["template"]; lab = t["metadata"]["labels"]
        for k in ("app.kubernetes.io/name", "app.kubernetes.io/part-of", "app.kubernetes.io/component"):
            if k not in lab: bad.append(f"{n}: 라벨 {k} 없음")
        if lab.get("app.kubernetes.io/part-of") != "ticketing": bad.append(f"{n}: part-of != ticketing")
        if not t["spec"].get("securityContext", {}).get("runAsNonRoot"): bad.append(f"{n}: runAsNonRoot 아님")
        for c in t["spec"]["containers"]:
            img = c["image"]
            if img.endswith(":latest") or ":" not in img.rsplit("/", 1)[-1]: bad.append(f"{n}: 태그 고정 아님 {img}")
            r = c.get("resources", {})
            if not (r.get("requests") and r.get("limits")): bad.append(f"{n}/{c['name']}: requests/limits 누락")
            if not (c.get("readinessProbe") and c.get("livenessProbe")): bad.append(f"{n}/{c['name']}: 프로브 누락")
print("policy violations:", len(bad))
for b in bad: print("  -", b)
sys.exit(1 if bad else 0)
PY
for f in infra/cicd/*.sh infra/cicd/argocd/*.sh infra/cicd/argo-rollouts/*.sh infra/k8s/scripts/*.sh; do bash -n "$f" || fail_stage "bash -n $f"; done
stage_ok

# ---------------------------------------------------------------- 2 build + unit
stage build
( cd services && ./gradlew cleanTest build -x integrationTest --no-build-cache ) || fail_stage "gradle build"
stage_ok

# ---------------------------------------------------------------- 3 integration
stage test
if [ "$SKIP_TESTS" = 1 ]; then echo "(--skip-tests: 통합 테스트 건너뜀)"; STAGE_LOG="$STAGE_LOG\n  SKIP  test (--skip-tests)"
else ( cd services && ./gradlew cleanIntegrationTest integrationTest --no-build-cache ) || fail_stage "gradle integrationTest"; stage_ok; fi

# ---------------------------------------------------------------- 4 image
stage image
services/build-base.sh || fail_stage "build-base"   # TS-142: 빌드 재료는 로컬 기본 이미지에서만 가져온다
for svc in $SERVICES; do
  echo "== docker build $svc -> $REGISTRY/ticketing/$svc:$TAG"
  ( cd services && docker build -q -f "$svc/Dockerfile" -t "$REGISTRY/ticketing/$svc:$TAG" . ) || fail_stage "docker build $svc"
done
stage_ok

# ---------------------------------------------------------------- 5 trivy
stage trivy
TOTAL_FAIL=0
for svc in $SERVICES; do
  img="$REGISTRY/ticketing/$svc:$TAG"
  trivy image --quiet --scanners vuln --severity "$TRIVY_SEVERITY" --format json --output "$REPORT_DIR/trivy-$svc.json" "$img" || { echo "trivy 실행 오류 ($svc)"; fail_stage "trivy 실행 오류"; }
  n=$(jq '[.Results[]?.Vulnerabilities[]?] | length' "$REPORT_DIR/trivy-$svc.json")
  ids=$(jq -r '[.Results[]?.Vulnerabilities[]? | "\(.VulnerabilityID)(\(.PkgName)\(if .FixedVersion then " fix:"+.FixedVersion else "" end))"] | unique | join(", ")' "$REPORT_DIR/trivy-$svc.json")
  if [ "$n" -gt 0 ]; then echo "FAIL $svc: $TRIVY_SEVERITY ${n}건  $ids"; TOTAL_FAIL=$((TOTAL_FAIL + n)); else echo "PASS $svc: $TRIVY_SEVERITY 0건"; fi
done
[ "$TOTAL_FAIL" -eq 0 ] || fail_stage "Trivy $TRIVY_SEVERITY 합계 ${TOTAL_FAIL}건 > 임계 0 — 게이트 실패 (임계 완화 금지; 리포트: $REPORT_DIR)"
stage_ok

# ---------------------------------------------------------------- 6 push
stage push
if [ "$DRY" = 1 ]; then
  echo "(--dry-run) push 건너뜀. 실행 시: infra/cicd/push-images.sh $TAG $SERVICES"
  STAGE_LOG="$STAGE_LOG\n  SKIP  push (--dry-run)"
else
  infra/cicd/push-images.sh "$TAG" $SERVICES || fail_stage "push-images.sh"; stage_ok
fi

# ---------------------------------------------------------------- 7 propose
stage propose
echo "overlay 이미지 태그 갱신 제안 (파일은 수정하지 않음 — 검토 후 커밋):"
for o in dev staging prod; do echo "  infra/k8s/overlays/$o/kustomization.yaml: images[*].newTag -> $TAG"; done
echo "  예) sed -i '' -E 's/(newTag: ).*/\\1$TAG/' infra/k8s/overlays/prod/kustomization.yaml   # 7개 서비스 모두 같은 태그일 때"
echo "  그 후 ArgoCD 수동 Sync -> prod catalog 는 Argo Rollouts 카나리가 단계 승격/자동 롤백을 수행"
stage_ok
summary 0
