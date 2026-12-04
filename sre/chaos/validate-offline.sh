#!/usr/bin/env bash
# 클러스터에 접속하지 않는 오프라인 검증 (CRD 가 아직 설치되지 않았으므로 서버 dry-run 불가):
#   1) helm 차트(2.8.9)를 임시 디렉토리로 받아 values.yaml 로 `helm lint` + `helm template` (렌더 결과의 이미지 태그 고정/limits 확인)
#   2) 실험 매니페스트의 플레이스홀더를 더미 값으로 치환 -> 차트 CRD 의 openAPIV3Schema 로 jsonschema 검증
#   3) `kubectl apply --dry-run=client` 결과를 그대로 출력(CRD 없음 -> "no matches for kind" 가 예상 결과)
# 필요: helm kubectl python3(+pyyaml, jsonschema). 네트워크: charts.chaos-mesh.org 에서 차트 1회 다운로드(읽기).
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VER="${CHAOS_MESH_VERSION:-2.8.9}"
W="$(mktemp -d)"; trap 'rm -rf "$W"' EXIT
FAILED=0
helm pull chaos-mesh --repo https://charts.chaos-mesh.org --version "$VER" --untar --untardir "$W" >/dev/null || { echo "FAIL chart download"; exit 1; }
echo "== helm lint"; helm lint "$W/chaos-mesh" -f "$HERE/values.yaml" -n chaos-mesh | tail -3
helm template chaos-mesh "$W/chaos-mesh" -n chaos-mesh -f "$HERE/values.yaml" > "$W/rendered.yaml" || { echo "FAIL helm template"; exit 1; }
echo "== 렌더된 이미지"; grep -E '^\s+image:' "$W/rendered.yaml" | sort -u
if grep -E '^\s+image:.*(:latest|[^:]+$)' "$W/rendered.yaml" | grep -vE ':[vV]?[0-9]' | grep -q .; then echo "FAIL 태그 없는/latest 이미지 존재"; FAILED=1; else echo "PASS 모든 이미지에 고정 태그"; fi
echo "== 렌더된 컨테이너 resources(limits 존재 여부)"
python3 -I - "$W/rendered.yaml" <<'PY'
import sys, yaml
bad = 0
for d in yaml.safe_load_all(open(sys.argv[1])):
    if not d or d.get("kind") not in ("Deployment", "DaemonSet"): continue
    spec = d["spec"]["template"]["spec"]
    for c in spec["containers"]:
        r = c.get("resources", {})
        ok = bool(r.get("limits")) and bool(r.get("requests"))
        print(("PASS" if ok else "FAIL"), d["kind"], d["metadata"]["name"], c["name"], r)
        bad += 0 if ok else 1
    print("INFO ", d["metadata"]["name"], "hostPID=", spec.get("hostPID"), "privileged=", [c.get("securityContext", {}).get("privileged") for c in spec["containers"]])
sys.exit(1 if bad else 0)
PY
[ $? -eq 0 ] || FAILED=1

echo "== 실험 매니페스트: 플레이스홀더 치환 + CRD 스키마 검증"
mkdir -p "$W/rendered-exp"
for f in "$HERE"/0*.yaml; do
  sed -e 's/__CANARY_POD__/catalog-search-service-abc123-xyz/' -e 's/__PRIMARY_POD__/pg-main-1/' -e 's/__REDIS_MASTER_POD__/redis-0/' \
      -e 's/__REDIS_OTHER_PODS__/redis-1, redis-2/' -e 's/__KAFKA_POD__/kafka-main-dual-0/' "$f" > "$W/rendered-exp/$(basename "$f")"
done
python3 -I - "$W/chaos-mesh/crds" "$W/rendered-exp" <<'PY' || FAILED=1
import sys, glob, os, yaml
import jsonschema
crds = {}
for f in glob.glob(sys.argv[1] + "/*.yaml"):
    d = yaml.safe_load(open(f))
    crds[d["spec"]["names"]["kind"]] = d["spec"]["versions"][0]["schema"]["openAPIV3Schema"]
rc = 0
for f in sorted(glob.glob(sys.argv[2] + "/*.yaml")):
    for doc in yaml.safe_load_all(open(f)):
        k = doc["kind"]
        try:
            jsonschema.validate(doc, crds[k])
            print("PASS", os.path.basename(f), k, doc["metadata"]["name"])
        except Exception as e:
            print("FAIL", os.path.basename(f), k, str(e).splitlines()[0]); rc = 1
sys.exit(rc)
PY
echo "== kubectl apply --dry-run=client (읽기 전용: prod API 의 discovery 만 사용. CRD 미설치 -> 'no matches for kind' 가 예상된 결과)"
KC="$HERE/../../infra/cluster/kubeconfig/prod.yaml"
if [ -f "$KC" ]; then
  KUBECONFIG="$KC" kubectl apply --dry-run=client --validate=false -f "$HERE/namespace.yaml" 2>&1 | head -2
  KUBECONFIG="$KC" kubectl apply --dry-run=client --validate=false -f "$W/rendered-exp/01-pod-kill-was.yaml" 2>&1 | head -2
else
  echo "(prod kubeconfig 없음 — 생략)"
fi
[ "$FAILED" = 0 ] && echo "RESULT PASS (offline)" || { echo "RESULT FAIL (offline)"; exit 1; }
