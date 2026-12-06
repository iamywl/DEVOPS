#!/usr/bin/env python3
"""portfolio/slides.md (Marp) 를 파싱해 DEVOPS_Portfolio.pptx 를 만든다.

같은 원본(slides.md)에서 PDF/HTML/PPTX 를 모두 만들어 내용이 갈라지지 않게 한다.
지원하는 slides.md 문법(이 덱에서 쓰는 것만):
  - 슬라이드 구분 `---`, 첫 프런트매터 무시
  - `# 제목`, `## 부제`, `> 결론(첫머리 요약)`
  - `![h:NNN](path)` 인라인 이미지, `![bg right:NN% fit](path)` 오른쪽 분할 이미지
  - 한 줄에 아이콘 여러 개(`alt~="icon"`) 는 아이콘 행으로 배치
  - 마크다운 표, `- ` 목록, `<small>캡션</small>`, `<div class="ph">자리표시</div>`
실행: python3 portfolio/generate_ppt.py   (python-pptx 필요)
"""
import re
import sys
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Emu, Inches, Pt

HERE = Path(__file__).resolve().parent
SRC = HERE / "slides.md"
OUT = HERE / "DEVOPS_Portfolio.pptx"
FONT = "Apple SD Gothic Neo"
BLUE = RGBColor(0x2E, 0x5C, 0x8A)
DARK = RGBColor(0x1C, 0x28, 0x33)
GRAY = RGBColor(0x56, 0x65, 0x73)
LIGHT = RGBColor(0xEA, 0xF2, 0xF8)
AMBER = RGBColor(0xFD, 0xEB, 0xD0)
RED = RGBColor(0xC0, 0x39, 0x2B)
GREEN = RGBColor(0x1E, 0x84, 0x49)
W, H = 13.333, 7.5  # inch (16:9)
MARGIN = 0.5

IMG_RE = re.compile(r"!\[([^\]]*)\]\(([^)]+)\)")


def strip_inline(t: str) -> str:
    """마크다운/HTML 인라인 표식을 걷어 낸다."""
    t = re.sub(r"<span[^>]*>|</span>|<small>|</small>", "", t)
    t = re.sub(r"\*\*(.+?)\*\*", r"\1", t)
    t = re.sub(r"`([^`]+)`", r"\1", t)
    return t.strip()


def parse_slides(text: str):
    # 프런트매터 제거
    m = re.match(r"^---\n.*?\n---\n", text, re.S)
    body = text[m.end():] if m else text
    chunks = re.split(r"\n---\n", "\n" + body)
    slides = []
    for ch in chunks:
        ch = re.sub(r"<!--.*?-->", "", ch, flags=re.S)
        lines = [l.rstrip() for l in ch.strip("\n").split("\n")]
        if not any(l.strip() for l in lines):
            continue
        sl = {"title": "", "sub": "", "lead": "", "images": [], "split": None,
              "icons": [], "table": [], "bullets": [], "caption": "", "ph": "", "paras": []}
        i = 0
        while i < len(lines):
            l = lines[i]
            if l.startswith("# "):
                sl["title"] = strip_inline(l[2:])
            elif l.startswith("## "):
                sl["sub"] = strip_inline(l[3:])
            elif l.startswith("> "):
                sl["lead"] = strip_inline(l[2:])
            elif l.startswith("|"):
                rows = []
                while i < len(lines) and lines[i].startswith("|"):
                    cells = [strip_inline(c) for c in lines[i].strip().strip("|").split("|")]
                    if not all(re.fullmatch(r":?-{2,}:?", c.strip()) for c in cells):
                        rows.append(cells)
                    i += 1
                sl["table"] = rows
                continue
            elif l.startswith("- "):
                sl["bullets"].append(strip_inline(l[2:]))
            elif l.startswith("<small>"):
                buf = l
                while "</small>" not in buf and i + 1 < len(lines):
                    i += 1
                    buf += " " + lines[i]
                sl["caption"] = strip_inline(buf)
            elif l.startswith('<div class="ph">'):
                sl["ph"] = strip_inline(re.sub(r"</?div[^>]*>", "", l))
            elif IMG_RE.search(l):
                imgs = IMG_RE.findall(l)
                if all("icon" in a for a, _ in imgs):
                    # 아이콘 행(+ 같은 줄의 라벨은 무시하지 않고 문단으로 보존)
                    sl["icons"].append(([p for _, p in imgs], strip_inline(IMG_RE.sub("", l))))
                else:
                    for a, p in imgs:
                        if a.startswith("bg"):
                            sl["split"] = p
                        else:
                            sl["images"].append(p)
            elif l.strip():
                sl["paras"].append(strip_inline(l))
            i += 1
        slides.append(sl)
    return slides


def add_text(slide, x, y, w, h, text, size=14, bold=False, color=DARK, fill=None,
             align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP, italic=False):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    tf.margin_left = tf.margin_right = Inches(0.1)
    tf.margin_top = tf.margin_bottom = Inches(0.04)
    if fill is not None:
        tb.fill.solid()
        tb.fill.fore_color.rgb = fill
    p = tf.paragraphs[0]
    p.alignment = align
    r = p.add_run()
    r.text = text
    r.font.size = Pt(size)
    r.font.bold = bold
    r.font.italic = italic
    r.font.name = FONT
    r.font.color.rgb = color
    return tb


def add_bullets(slide, x, y, w, h, items, size=14):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    for n, it in enumerate(items):
        p = tf.paragraphs[0] if n == 0 else tf.add_paragraph()
        p.space_after = Pt(4)
        r = p.add_run()
        r.text = "• " + it
        r.font.size = Pt(size)
        r.font.name = FONT
        r.font.color.rgb = DARK
    return tb


def add_table(slide, x, y, w, rows, size=11, max_h=3.6):
    nr, nc = len(rows), max(len(r) for r in rows)
    row_h = min(0.42, max_h / nr)
    shp = slide.shapes.add_table(nr, nc, Inches(x), Inches(y), Inches(w), Inches(row_h * nr))
    tbl = shp.table
    # 열 폭: 글자 수 비례(최소 보장)
    lens = [max(len(rows[r][c]) if c < len(rows[r]) else 0 for r in range(nr)) for c in range(nc)]
    lens = [min(max(l, 6), 60) for l in lens]
    tot = sum(lens)
    for c in range(nc):
        tbl.columns[c].width = Emu(int(Inches(w) * lens[c] / tot))
    for r in range(nr):
        for c in range(nc):
            cell = tbl.cell(r, c)
            cell.margin_left = cell.margin_right = Inches(0.05)
            cell.margin_top = cell.margin_bottom = Inches(0.02)
            txt = rows[r][c] if c < len(rows[r]) else ""
            tf = cell.text_frame
            tf.word_wrap = True
            run = tf.paragraphs[0].add_run()
            run.text = txt
            run.font.size = Pt(size)
            run.font.name = FONT
            if r == 0:
                run.font.bold = True
                run.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
                cell.fill.solid()
                cell.fill.fore_color.rgb = BLUE
            else:
                run.font.color.rgb = DARK
                if txt in ("FAIL",):
                    run.font.color.rgb = RED
                    run.font.bold = True
                if txt in ("PASS",):
                    run.font.color.rgb = GREEN
                    run.font.bold = True
                cell.fill.solid()
                cell.fill.fore_color.rgb = RGBColor(0xFF, 0xFF, 0xFF) if r % 2 else RGBColor(0xF4, 0xF6, 0xF6)
    return row_h * nr


def add_picture_fit(slide, path, x, y, w, h):
    """w×h 상자 안에 비율 유지로 맞춰 가운데 정렬. 없으면 (False, 0, 0)."""
    from PIL import Image
    f = (SRC.parent / path).resolve()
    if not f.exists():
        print(f"MISSING IMAGE: {path}", file=sys.stderr)
        return False
    with Image.open(f) as im:
        iw, ih = im.size
    s = min(w / iw, h / ih)
    pw, ph = iw * s, ih * s
    slide.shapes.add_picture(str(f), Inches(x + (w - pw) / 2), Inches(y + (h - ph) / 2),
                             Inches(pw), Inches(ph))
    return True


def build():
    slides = parse_slides(SRC.read_text(encoding="utf-8"))
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(W), Inches(H)
    blank = prs.slide_layouts[6]
    missing = 0
    for idx, sl in enumerate(slides):
        s = prs.slides.add_slide(blank)
        is_title = idx == 0
        # 제목
        add_text(s, MARGIN, 0.3, W - 2 * MARGIN, 0.9 if not is_title else 1.2, sl["title"],
                 size=30 if not is_title else 40, bold=True, color=DARK, anchor=MSO_ANCHOR.MIDDLE)
        bar = s.shapes.add_shape(1, Inches(MARGIN + 0.1), Inches(1.2 if not is_title else 1.55),
                                 Inches(W - 2 * MARGIN - 0.2), Inches(0.04))
        bar.fill.solid(); bar.fill.fore_color.rgb = BLUE; bar.line.fill.background()
        y = 1.35 if not is_title else 1.75
        if sl["sub"]:
            add_text(s, MARGIN, y, W - 2 * MARGIN, 0.5, sl["sub"], size=20, color=BLUE, bold=True)
            y += 0.6
        if sl["lead"]:
            lh = 0.95 if len(sl["lead"]) > 90 else 0.65
            add_text(s, MARGIN, y, W - 2 * MARGIN, lh, sl["lead"], size=16, bold=True,
                     color=RGBColor(0x1B, 0x26, 0x31), fill=LIGHT, anchor=MSO_ANCHOR.MIDDLE)
            y += lh + 0.1
        cap_h = 0.75 if sl["caption"] else 0.0
        bottom = H - 0.45 - cap_h  # 푸터·캡션 영역 제외
        # 아이콘 행
        for row, label in sl["icons"]:
            n = len(row)
            ic = 0.55
            gap = 0.12
            x0 = MARGIN + 0.1
            if n > 8:  # 한 줄이 넘치면 폭에 맞춰 축소
                ic = min(0.55, (W - 2 * MARGIN - gap * n) / n)
            for p in row:
                if not add_picture_fit(s, p, x0, y, ic, ic):
                    missing += 1
                x0 += ic + gap
            y += ic + 0.05
            if label:
                add_text(s, MARGIN, y, W - 2 * MARGIN, 0.3, label, size=11, color=GRAY)
                y += 0.32
            y += 0.07
        for para in sl["paras"]:
            add_text(s, MARGIN, y, W - 2 * MARGIN, 0.4, para, size=12, color=GRAY)
            y += 0.4
        avail_h = bottom - y
        # 본문: 분할(오른쪽 이미지) vs 전폭
        if sl["split"]:
            col_w = (W - 2 * MARGIN) * 0.46
            if not add_picture_fit(s, sl["split"], MARGIN + col_w + 0.2, y,
                                   (W - 2 * MARGIN) - col_w - 0.2, avail_h + cap_h - 0.1):
                missing += 1
            cy = y
            if sl["table"]:
                cy += add_table(s, MARGIN, cy, col_w, sl["table"], size=11, max_h=min(avail_h, 3.0)) + 0.1
            if sl["bullets"]:
                add_bullets(s, MARGIN, cy, col_w, bottom - cy + cap_h, sl["bullets"], size=13)
            if sl["caption"]:
                add_text(s, MARGIN, H - 0.45 - cap_h, col_w, cap_h, sl["caption"], size=10, color=GRAY)
        else:
            cy = y
            for pth in sl["images"]:
                img_h = avail_h - (0.0 if not (sl["table"] or sl["bullets"]) else min(2.2, avail_h * 0.5))
                img_h = max(1.2, img_h) if (sl["table"] or sl["bullets"]) else avail_h
                # 낮고 긴 그림은 높이를 줄여 아래 내용에 자리를 남긴다
                from PIL import Image
                with Image.open((SRC.parent / pth).resolve()) as im:
                    ar = im.size[0] / im.size[1]
                want_h = min(img_h, (W - 2 * MARGIN) / ar)
                if not add_picture_fit(s, pth, MARGIN, cy, W - 2 * MARGIN, want_h):
                    missing += 1
                cy += want_h + 0.1
            if sl["table"]:
                nrows = len(sl["table"])
                tsize = 12 if nrows <= 6 else 11
                cy += add_table(s, MARGIN, cy, W - 2 * MARGIN, sl["table"], size=tsize,
                                max_h=max(1.0, bottom - cy - (0.9 if sl["bullets"] else 0))) + 0.1
            if sl["bullets"]:
                add_bullets(s, MARGIN, cy, W - 2 * MARGIN, max(0.6, bottom - cy), sl["bullets"], size=13)
                cy += 0.35 * len(sl["bullets"])
            if sl["ph"]:
                add_text(s, MARGIN, max(cy, bottom - 0.9), W - 2 * MARGIN, 0.8, "[자리표시] " + sl["ph"],
                         size=15, bold=True, fill=AMBER, color=RGBColor(0x7e, 0x50, 0x09),
                         anchor=MSO_ANCHOR.MIDDLE)
            if sl["caption"]:
                add_text(s, MARGIN, H - 0.45 - cap_h, W - 2 * MARGIN, cap_h, sl["caption"], size=10, color=GRAY)
        if sl["ph"] and sl["split"]:
            add_text(s, MARGIN, bottom - 0.8, W - 2 * MARGIN, 0.8, "[자리표시] " + sl["ph"], size=15,
                     bold=True, fill=AMBER, color=RGBColor(0x7e, 0x50, 0x09), anchor=MSO_ANCHOR.MIDDLE)
        # 푸터(쪽번호)
        add_text(s, MARGIN, H - 0.4, W - 2 * MARGIN, 0.3,
                 f"선착순 티켓팅 플랫폼 · 4개 직무 포트폴리오 · 기준 2026-12-06 (앱 0.2.6, prod)   {idx + 1}/{len(slides)}",
                 size=9, color=RGBColor(0x7F, 0x8C, 0x8D))
        # 발표자 노트: 캡션 전체를 출처로 보존
        if sl["caption"]:
            s.notes_slide.notes_text_frame.text = sl["caption"]
    prs.save(OUT)
    print(f"wrote {OUT} ({len(slides)} slides, missing images: {missing})")
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(build())
