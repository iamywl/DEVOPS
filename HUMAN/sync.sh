#!/usr/bin/env bash
# 원본 위치에서 만든 발표 덱을 HUMAN/ 으로 복사한다. 덱을 다시 만든 뒤 실행한다.
#   HUMAN/sync.sh          복사
#   HUMAN/sync.sh --check  복사본이 원본과 같은지만 확인(다르면 종료 코드 1)
set -euo pipefail
cd "$(dirname "$0")/.."
MAP=(
  "portfolio/story/DEVOPS_Story.pptx|00-start-here.pptx"
  "portfolio/DEVOPS_Portfolio.pptx|01-portfolio-overall.pptx"
  "portfolio/roles/DEVOPS_Portfolio_Observability.pptx|02-role-observability.pptx"
  "portfolio/roles/DEVOPS_Portfolio_DevSecOps.pptx|03-role-devsecops.pptx"
  "portfolio/roles/DEVOPS_Portfolio_SRE.pptx|04-role-sre.pptx"
  "portfolio/roles/DEVOPS_Portfolio_Middleware.pptx|05-role-middleware.pptx"
  "edudoc/slides/DEVOPS_edudoc.pptx|06-textbook.pptx"
  "portfolio/story/DEVOPS_Stack_Background.pptx|07-tech-background.pptx"
)
rc=0
for m in "${MAP[@]}"; do
  src=${m%%|*}; dst=HUMAN/${m##*|}
  if [ "${1:-}" = "--check" ]; then
    if cmp -s "$src" "$dst"; then echo "OK    $dst"; else echo "DIFF  $dst <- $src"; rc=1; fi
  else
    cp "$src" "$dst"; echo "COPY  $dst"
  fi
done
exit $rc
