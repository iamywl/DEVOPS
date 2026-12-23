#!/usr/bin/env bash
# PPTX 를 LibreOffice 로 그려 쪽마다 PNG 로 만든다. 사용: render.sh <파일.pptx> <출력 폴더> [dpi]
# 덱과 같은 Noto Sans KR 을 넣어 구글 슬라이드와 비슷한 줄바꿈으로 본다. 구글 슬라이드의 화면 자체는 아니다.
set -euo pipefail
IMG=${LO_IMAGE:-scratch-lo:1}
F=$(cd "$(dirname "$1")" && pwd)/$(basename "$1"); mkdir -p "$2"; O=$(cd "$2" && pwd)
D=$(cd "$(dirname "$0")" && pwd)
docker run --rm --network none -v "$F:/in/deck.pptx:ro" -v "$O:/out" -v "$D/fonts:/usr/share/fonts/deck:ro" --entrypoint sh "$IMG" -c \
  "cd /tmp && fc-cache -f >/dev/null 2>&1; soffice --headless --convert-to pdf /in/deck.pptx >/dev/null 2>&1 && pdftoppm -r ${3:-72} -png deck.pdf /out/p"
ls "$O" | grep -c '^p-'
