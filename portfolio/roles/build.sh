#!/usr/bin/env bash
# 직무별 덱 4종 재생성: 추가 차트(matplotlib) + Mermaid → PNG(r-*.mmd) + python-pptx → PPTX. PDF 는 만들지 않는다.
# 실행: 저장소 루트에서 portfolio/roles/build.sh   (클러스터 접근 없음)
# 선택: 눈으로 넘침을 확인하려면 CHECK_PDF=1 로 실행하면 임시 디렉터리에 PDF 를 만들고 쪽수만 비교한 뒤 지운다.
set -euo pipefail
cd "$(dirname "$0")"
MMDC=${MMDC:-/opt/homebrew/bin/mmdc}
MARP=${MARP:-/opt/homebrew/bin/marp}
PY=${PY:-python3}
CHARTPY=${CHARTPY:-/opt/anaconda3/bin/python3}   # matplotlib 가 있는 파이썬
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
echo '{"theme":"neutral","flowchart":{"htmlLabels":true}}' > "$TMP/mm.json"
echo '{"args":["--no-sandbox"]}' > "$TMP/pp.json"
"$CHARTPY" figures/make_role_charts.py
for f in figures/r-*.mmd; do
  "$MMDC" -i "$f" -o "${f%.mmd}.png" -b white -s 2 -c "$TMP/mm.json" -p "$TMP/pp.json" -q </dev/null && echo "OK   $f"
done
declare -a NAMES=(observability:Observability devsecops:DevSecOps sre:SRE middleware:Middleware)
for pair in "${NAMES[@]}"; do
  k=${pair%%:*}; N=${pair##*:}
  label=$(grep -m1 '^footer:' "slides-$k.md" | sed -E 's/^footer: "(.*)"$/\1/')
  "$PY" generate_role_ppt.py "slides-$k.md" "DEVOPS_Portfolio_$N.pptx" "$label"
  if [ "${CHECK_PDF:-0}" = 1 ]; then
    "$MARP" --html --allow-local-files --pdf "slides-$k.md" -o "$TMP/$N.pdf" </dev/null
    "$PY" - "$TMP/$N.pdf" "slides-$k.md" <<'PY'
import sys, re, pypdf
n = len(pypdf.PdfReader(sys.argv[1]).pages)
body = re.sub(r"^---\n.*?\n---\n", "", open(sys.argv[2], encoding="utf-8").read(), count=1, flags=re.S)
m = len(re.split(r"\n---\n", "\n" + body))
print(f"  PDF(temp) pages={n} slides={m} ->", "OK" if n == m else "MISMATCH")
PY
  fi
done
