#!/usr/bin/env bash
# portfolio/README.md 의 Mermaid 블록을 figures/fig-NN-*.mmd 로 추출하고 mmdc 로 PNG(흰 배경, -s 2)를 만든다.
# 실행: 저장소 루트에서 portfolio/figures/render.sh
set -euo pipefail
cd "$(dirname "$0")"
MMDC=${MMDC:-/opt/homebrew/bin/mmdc}
rm -f fig-*.mmd fig-*.png
/opt/anaconda3/bin/python3 - <<'PY'
import re
s = open("../README.md", encoding="utf-8").read()
# 각 mermaid 블록 뒤의 첫 "**Figure N**" 캡션 번호를 파일 번호로 쓴다.
for m in re.finditer(r"```mermaid\n(.*?)```\n+\*\*Figure (\d+)\*\*", s, re.S):
    open(f"fig-{int(m.group(2)):02d}.mmd", "w", encoding="utf-8").write(m.group(1))
PY
echo '{"theme":"neutral","flowchart":{"htmlLabels":true}}' > .mmdc-config.json
echo '{"args":["--no-sandbox"]}' > .puppeteer.json
fail=0
for f in fig-*.mmd; do
  if "$MMDC" -i "$f" -o "${f%.mmd}.png" -b white -s 2 -c .mmdc-config.json -p .puppeteer.json -q; then echo "OK   $f"; else echo "FAIL $f"; fail=1; fi
done
rm -f .mmdc-config.json .puppeteer.json
exit $fail
