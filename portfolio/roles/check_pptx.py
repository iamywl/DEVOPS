#!/usr/bin/env python3
"""PPTX 정적 검사 + 배치 시뮬레이션 (실제 렌더러가 아니다).

생성기와 별개로 .pptx 를 다시 읽어 다음을 확인한다.
  1) Marp 원본의 모든 장이 순서대로 있음(한 장을 둘로 나눈 것은 장 이름 md<번호>-<쪽>/<전체> 로 센다)
  2) 화면(13.333 x 7.5 in) 밖으로 나간 도형 0
  3) 그림이 파일에 실제로 들어 있음(빈 blob 0)
  4) 글상자·표 셀의 줄 수를 Noto Sans KR 의 실제 줄 높이로 다시 추정해 상자/슬라이드 하단 초과 여부
  5) 본문 도형끼리의 세로 겹침(표·그림·글상자)
  6) 옵션: 슬라이드를 PNG 로 간이 그려 눈으로 확인(--png DIR)
사용: python3 check_pptx.py slides-sre.md DEVOPS_Portfolio_SRE.pptx [--png DIR]
"""
import io
import re
import sys
from pathlib import Path

from PIL import Image, ImageDraw
from pptx import Presentation
from pptx.util import Emu

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from deckfig import metrics as M  # noqa: E402

SW, SH = 13.333, 7.5
LINE = M.LINE
SC = 4


def font(size, bold=False):
    return M.pil(round(size * SC), bold)


def wrap(text, size, width_in, bold=False):
    f = font(size, bold)
    maxw = width_in * 72 * SC
    lines = []
    for para in text.split("\n"):
        cur = ""
        for w in para.split(" "):
            cand = w if not cur else cur + " " + w
            if f.getlength(cand) <= maxw:
                cur = cand
                continue
            if cur:
                lines.append(cur)
            cur = w
            while f.getlength(cur) > maxw:
                k = len(cur)
                while k > 1 and f.getlength(cur[:k]) > maxw:
                    k -= 1
                lines.append(cur[:k])
                cur = cur[k:]
        lines.append(cur)
    return lines


def inch(v):
    return Emu(v).inches


def md_slide_count(p):
    body = re.sub(r"^---\n.*?\n---\n", "", Path(p).read_text(encoding="utf-8"), count=1, flags=re.S)
    return len([c for c in re.split(r"\n---\n", "\n" + body) if c.strip()])


def main():
    md, pptx = sys.argv[1], sys.argv[2]
    png = sys.argv[sys.argv.index("--png") + 1] if "--png" in sys.argv else None
    prs = Presentation(pptx)
    problems = []
    n_md = md_slide_count(md)
    got = [(s._element.cSld.get("name") or "")[2:] for s in prs.slides]
    want = [f"{n}-{p}/{t}" for n in range(1, n_md + 1) for t in [next((g.split("/")[1] for g in got if g.startswith(f"{n}-")), "1")] for p in range(1, int(t) + 1)]
    if got != want:
        problems.append(f"원본의 장과 다르다 pptx={got} md={n_md}")
    for si, s in enumerate(prs.slides, 1):
        canvas = Image.new("RGB", (int(SW * 100), int(SH * 100)), "white") if png else None
        d = ImageDraw.Draw(canvas) if png else None
        body_boxes = []
        for sh in s.shapes:
            x, y, w, h = inch(sh.left), inch(sh.top), inch(sh.width), inch(sh.height)
            if x < -0.01 or y < -0.01 or x + w > SW + 0.01 or y + h > SH + 0.01:
                problems.append(f"slide {si}: 화면 밖 도형 {sh.shape_type} ({x:.2f},{y:.2f},{w:.2f},{h:.2f})")
            kind = None
            if sh.shape_type == 13:  # picture
                kind = "pic"
                if len(sh.image.blob) == 0:
                    problems.append(f"slide {si}: 빈 이미지")
                if canvas:
                    im = Image.open(io.BytesIO(sh.image.blob)).convert("RGB").resize((max(1, int(w * 100)), max(1, int(h * 100))))
                    canvas.paste(im, (int(x * 100), int(y * 100)))
            elif sh.has_text_frame and sh.text_frame.text.strip():
                kind = "text"
                tf = sh.text_frame
                total = 0.0
                cy = y + 0.04
                for p in tf.paragraphs:
                    if not p.runs:
                        continue
                    r = p.runs[0]
                    size = r.font.size.pt if r.font.size else 14
                    txt = "".join(rr.text for rr in p.runs)
                    lines = wrap(txt, size, w - inch(tf.margin_left) - inch(tf.margin_right), bool(r.font.bold))
                    ph = len(lines) * size * LINE / 72 + (p.space_after.pt / 72 if p.space_after else 0)
                    if canvas:
                        for ln in lines:
                            d.text((int((x + 0.1) * 100), int(cy * 100)), ln, font=M.pil(max(6, int(size * 100 / 72)), bool(r.font.bold)), fill=(28, 40, 51))
                            cy += size * LINE / 72
                    total += ph
                is_footer = y > SH - 0.45
                if total > h + 0.05 and not is_footer:
                    problems.append(f"slide {si}: 글상자 넘침 추정 {total:.2f} > {h:.2f} in: {tf.text[:30]!r}")
                if y + total > SH - 0.35 and not is_footer:
                    problems.append(f"slide {si}: 글 하단이 푸터 영역 침범 추정 y+h={y + total:.2f}: {tf.text[:30]!r}")
                if not is_footer:
                    body_boxes.append((y, y + max(total, 0.1), tf.text[:20], x, x + w))
                if canvas and sh.fill.type == 1:
                    pass
            elif sh.has_table if hasattr(sh, "has_table") else False:
                kind = "table"
                tbl = sh.table
                total = 0.0
                cy = y
                for ri, row in enumerate(tbl.rows):
                    rh = 0
                    cx = x
                    for ci, cell in enumerate(row.cells):
                        cw = inch(tbl.columns[ci].width)
                        run = cell.text_frame.paragraphs[0].runs
                        size = run[0].font.size.pt if run and run[0].font.size else 11
                        lines = wrap(cell.text_frame.text, size, cw - inch(cell.margin_left) - inch(cell.margin_right), ri == 0)
                        rh = max(rh, len(lines) * size * LINE / 72 + inch(cell.margin_top) + inch(cell.margin_bottom))
                        if canvas:
                            d.rectangle([int(cx * 100), int(cy * 100), int((cx + cw) * 100), int((cy + max(rh, 0.2)) * 100)], outline=(180, 180, 180), fill=(46, 92, 138) if ri == 0 else None)
                            yy = cy + 0.03
                            for ln in lines:
                                d.text((int((cx + 0.06) * 100), int(yy * 100)), ln, font=M.pil(max(6, int(size * 100 / 72))), fill=(255, 255, 255) if ri == 0 else (28, 40, 51))
                                yy += size * LINE / 72
                        cx += cw
                    total += rh
                    cy += rh
                if y + total > SH - 0.45:
                    problems.append(f"slide {si}: 표 하단 추정 {y + total:.2f} in 가 푸터/슬라이드를 침범")
                body_boxes.append((y, y + total, "table", x, x + w))
            if kind == "pic":
                body_boxes.append((y, y + h, "pic", x, x + w))
        # 세로 겹침(가로로도 겹치는 경우만)
        for i in range(len(body_boxes)):
            for j in range(i + 1, len(body_boxes)):
                a, b = body_boxes[i], body_boxes[j]
                xo = min(a[4], b[4]) - max(a[3], b[3])
                yo = min(a[1], b[1]) - max(a[0], b[0])
                if xo > 0.3 and yo > 0.12 and a[2] != b[2]:
                    problems.append(f"slide {si}: 겹침 {a[2]!r} ↔ {b[2]!r} ({yo:.2f} in)")
        if png:
            Path(png).mkdir(parents=True, exist_ok=True)
            canvas.save(Path(png) / f"{Path(pptx).stem}-{si:02d}.png")
    print(f"{Path(pptx).name}: slides={len(prs.slides)} (md {n_md}) problems={len(problems)}")
    for p in problems:
        print("  -", p)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
