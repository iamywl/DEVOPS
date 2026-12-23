#!/usr/bin/env python3
"""덱의 조판을 검사한다. 사용: check.py <파일.pptx>...   문제가 있으면 종료 코드 1

- 글자 크기: 본문 11pt 이상(출처·쪽 번호 같은 9~10.5pt 는 맨 아래 띠에서만)
- 글꼴: Noto Sans KR 만. 글: 상자를 넘지 않고, 다른 글과 겹치지 않는다. 화면 밖으로 나가지 않는다
- 정렬: 같은 줄에 있는 상자의 위·왼쪽이 아주 조금(0.01~0.04in) 어긋나지 않는다
- 그림 파일: 아이콘(1in 이하)과 실측 캡처 외에는 쓰지 않고, 가로세로 비율을 바꾸지 않는다
"""
import re
import sys
from pathlib import Path

from pptx import Presentation
from pptx.oxml.ns import qn

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from deckfig import metrics as M  # noqa: E402

E = 914400


def walk(shapes, sx=1, sy=1, ox=0, oy=0):
    for s in shapes:
        if s.shape_type == 6:
            x = s._element.grpSpPr.find(qn("a:xfrm"))
            o, e, co, ce = (x.find(qn(f"a:{t}")) for t in ("off", "ext", "chOff", "chExt"))
            kx, ky = int(e.get("cx")) / max(1, int(ce.get("cx"))), int(e.get("cy")) / max(1, int(ce.get("cy")))
            yield from walk(s.shapes, sx * kx, sy * ky, ox + sx * (int(o.get("x")) - int(co.get("x")) * kx), oy + sy * (int(o.get("y")) - int(co.get("y")) * ky))
        else:
            yield s, (ox + sx * s.left) / E, (oy + sy * s.top) / E, sx * s.width / E, sy * s.height / E


def check(path):
    P, bad, small = Presentation(path), [], 99
    W, H = P.slide_width / E, P.slide_height / E
    for n, sl in enumerate(P.slides, 1):
        texts, boxes = [], []
        for s, x, y, w, h in walk(sl.shapes):
            if x < -.01 or y < -.01 or x + w > W + .01 or y + h > H + .01:
                bad.append(f"{n}쪽 화면 밖: {s.name}")
            if s.shape_type == 13:
                iw, ih = s.image.size
                if abs(w / h / (iw / ih) - 1) > .02 and not (s.crop_left or s.crop_right or s.crop_top or s.crop_bottom):
                    bad.append(f"{n}쪽 그림 비율이 바뀜: {s.name}")
                if max(w, h) > 1.05 and "캡처" not in (s._element.nvPicPr.cNvPr.get("descr") or ""):
                    bad.append(f"{n}쪽 붙여 넣은 그림 파일: {s.name}")
                continue
            if s.has_chart if hasattr(s, "has_chart") else False:
                bad.append(f"{n}쪽 차트 개체: 도형으로 그린다")
            if getattr(s, "has_table", False) and s.has_table:
                for r in s.table.rows:
                    for c in r.cells:
                        for p in c.text_frame.paragraphs:
                            for q in p.runs:
                                if q.font.size and q.font.size.pt < 11:
                                    bad.append(f"{n}쪽 표 글자 {q.font.size.pt}pt: {q.text[:20]!r}")
                continue
            if not s.has_text_frame:
                continue
            tf = s.text_frame
            if s._element.tag == qn("p:sp") and not s.is_placeholder and w > .3 and h > .25 and s._element.spPr.find(qn("a:solidFill")) is not None and "Rounded" in s.name:  # 막대는 값 때문에 높이가 다르다
                boxes.append((x, y, w, h))
            if not tf.text.strip():
                continue
            rs = [r for p in tf.paragraphs for r in p.runs]
            pt = max((r.font.size.pt for r in rs if r.font.size), default=14)
            lo = min((r.font.size.pt for r in rs if r.font.size), default=14)
            if y < H - .95:
                small = min(small, lo)
                if lo < 11:
                    bad.append(f"{n}쪽 글자 {lo}pt: {tf.text[:24]!r}")
            for r in rs:
                if r.font.name not in (None, M.FONT, "Roboto Mono"):
                    bad.append(f"{n}쪽 글꼴 {r.font.name}")
            ml, mr = [(v or 0) / E for v in (tf.margin_left, tf.margin_right)]
            bold = any(r.font.bold for r in rs)
            body = "\n".join("".join(r.text for r in p.runs) for p in tf.paragraphs)
            ln, wide = M.wrap(body, pt, w - ml - mr + .02, bold) if tf.word_wrap else (body.split("\n"), [])
            th = len(ln) * pt * M.LINE / 72
            if wide:
                bad.append(f"{n}쪽 낱말이 칸보다 넓다: {wide[0]!r}")
            if th > h + .06:
                bad.append(f"{n}쪽 글이 칸을 넘는다 {th:.2f}>{h:.2f}in: {body[:24]!r}")
            anchor = tf._txBody.bodyPr.get("anchor", "t")
            ty = y + (h - th) / 2 if anchor == "ctr" else y + (h - th if anchor == "b" else 0)
            tw = max(M.width(t, pt, bold) for t in ln) / 1.03
            al = next((p.alignment for p in tf.paragraphs if p.alignment is not None), None)
            tx = x + ml + {2: (w - ml - mr - tw) / 2, 3: w - ml - mr - tw}.get(int(al) if al else 1, 0)
            texts.append((tx, ty, tw, th, body[:18]))
        for i, a in enumerate(texts):
            for b in texts[i + 1:]:
                ix, iy = min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0]), min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1])
                if ix > .05 and iy > .07:
                    bad.append(f"{n}쪽 글이 겹친다: {a[4]!r} / {b[4]!r}")
        for i, a in enumerate(boxes):
            for b in boxes[i + 1:]:
                for k, t in ((0, "왼쪽"), (1, "위")):
                    if .008 < abs(a[k] - b[k]) < .04 and abs(a[2 + k] - b[2 + k]) < .05:
                        bad.append(f"{n}쪽 {t} 맞춤이 {abs(a[k]-b[k]):.3f}in 어긋남 ({a[0]:.2f},{a[1]:.2f})/({b[0]:.2f},{b[1]:.2f})")
    print(f"{Path(path).name}: {len(P.slides)}쪽, 본문 최소 {small}pt, 문제 {len(bad)}건")
    for b in dict.fromkeys(bad):
        print("  -", b)
    return not bad


if __name__ == "__main__":
    sys.exit(0 if all([check(p) for p in sys.argv[1:]]) else 1)
