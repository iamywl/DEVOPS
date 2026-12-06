#!/usr/bin/env bash
# 슬라이드 덱 재생성: Mermaid → PNG(s-*.mmd), Marp → HTML/PDF, python-pptx → PPTX.
# 실행: 저장소 루트에서 portfolio/build.sh   (클러스터 접근 없음)
# 주의: marp 는 stdin 을 열어 두면 멈추는 경우가 있어 </dev/null 로 실행한다.
set -euo pipefail
cd "$(dirname "$0")"
MARP=${MARP:-/opt/homebrew/bin/marp}
MMDC=${MMDC:-/opt/homebrew/bin/mmdc}
PY=${PY:-python3}
TMP=$(mktemp -d)
echo '{"theme":"neutral","flowchart":{"htmlLabels":true}}' > "$TMP/mm.json"
echo '{"args":["--no-sandbox"]}' > "$TMP/pp.json"
for f in figures/s-*.mmd; do
  "$MMDC" -i "$f" -o "${f%.mmd}.png" -b white -s 2 -c "$TMP/mm.json" -p "$TMP/pp.json" -q </dev/null && echo "OK   $f"
done
rm -rf "$TMP"
"$MARP" --html --allow-local-files slides.md -o DEVOPS_Portfolio.html </dev/null
"$MARP" --html --allow-local-files --pdf slides.md -o DEVOPS_Portfolio.pdf </dev/null
"$PY" generate_ppt.py
"$PY" - <<'PY'
import pypdf, re
n = len(pypdf.PdfReader("DEVOPS_Portfolio.pdf").pages)
body = re.sub(r"^---\n.*?\n---\n", "", open("slides.md", encoding="utf-8").read(), count=1, flags=re.S)
m = len(re.split(r"\n---\n", "\n" + body))
print(f"PDF pages={n} slides.md slides={m} ->", "OK" if n == m else "MISMATCH")
PY
