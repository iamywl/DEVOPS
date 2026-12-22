#!/usr/bin/env python3
"""직무별 Marp 원본(slides-*.md)을 PPTX 로 바꾼다. 같은 원본에서 PDF·HTML·PPTX 를 만든다.

portfolio/generate_ppt.py 의 파서(parse_slides)를 그대로 쓰고, 배치는 글자 수 측정 기반으로 다시 짰다.
  - Apple SD Gothic Neo 실제 글꼴 폭으로 줄 수를 추정해 표·목록의 높이를 계산하고,
    남는 높이를 그림에 준다. 안 들어가면 글자 크기를 한 단계씩 줄인다(최소 10pt).
  - 최소 크기로도 넘치면 경고를 출력하고 비정상 종료 코드를 돌려준다.
사용: python3 generate_role_ppt.py slides-sre.md DEVOPS_Portfolio_SRE.pptx "푸터 문구"
"""
import sys
from pathlib import Path

from PIL import Image, ImageFont
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Emu, Inches, Pt

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from generate_ppt import parse_slides  # noqa: E402  (기존 파서 재사용)

FONT = "Apple SD Gothic Neo"
FONT_FILE = "/System/Library/Fonts/AppleSDGothicNeo.ttc"
BLUE = RGBColor(0x2E, 0x5C, 0x8A)
DARK = RGBColor(0x1C, 0x28, 0x33)
GRAY = RGBColor(0x56, 0x65, 0x73)
LIGHT = RGBColor(0xEA, 0xF2, 0xF8)
RED = RGBColor(0xC0, 0x39, 0x2B)
GREEN = RGBColor(0x1E, 0x84, 0x49)
W, H = 13.333, 7.5
MARGIN = 0.5
CW = W - 2 * MARGIN  # 콘텐츠 폭
LINE = 1.4  # 줄 간격 배수(보수적, check_pptx.py 와 같은 값)
SC = 4  # 측정 해상도 배율
_fonts = {}
WARN = []


def _font(size, bold):
    key = (round(size * SC), bold)
    if key not in _fonts:
        _fonts[key] = ImageFont.truetype(FONT_FILE, key[0], index=6 if bold else 0)
    return _fonts[key]


def count_lines(text, size, width_in, bold=False):
    """공백 단위 탐욕 줄바꿈으로 줄 수를 센다(한글 어절 단위 = PowerPoint 기본과 같은 가정)."""
    f = _font(size, bold)
    maxw = width_in * 72 * SC
    total = 0
    for para in text.split("\n"):
        words = para.split(" ")
        cur = ""
        n = 1
        for w in words:
            cand = w if not cur else cur + " " + w
            if f.getlength(cand) <= maxw:
                cur = cand
                continue
            if cur:
                n += 1
            cur = w
            while f.getlength(cur) > maxw:  # 한 어절이 한 줄보다 길면 글자 단위로 자른다
                k = len(cur)
                while k > 1 and f.getlength(cur[:k]) > maxw:
                    k -= 1
                cur = cur[k:]
                n += 1
        total += n
    return total


def text_h(text, size, width_in, bold=False, pad=0.08):
    return count_lines(text, size, (width_in - 0.2) * 0.88, bold) * size * LINE / 72 + pad


def add_text(slide, x, y, w, h, text, size=14, bold=False, color=DARK, fill=None,
             align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP):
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
    r.font.name = FONT
    r.font.color.rgb = color
    return tb


# ---- 높이 계산 ---------------------------------------------------------------
def bullets_h(items, size, width_in):
    return sum(text_h("• " + it, size, width_in, pad=0.0) + 4 / 72 for it in items) + 0.1


def col_widths(rows, width_in, size=12):
    nc = max(len(r) for r in rows)
    lens = [max((len(rows[r][c]) if c < len(rows[r]) else 0) for r in range(len(rows))) for c in range(nc)]
    lens = [min(max(l, 6), 44) for l in lens]
    tot = sum(lens)
    cws = [width_in * l / tot for l in lens]
    # 가장 긴 어절이 칸 안에서 쪼개지지 않게 최소 폭을 준다(예: "100·110"). 모자란 폭은 넓은 칸에서 뺀다.
    need = []
    for c in range(nc):
        toks = [(t, ri == 0) for ri, r in enumerate(rows) if c < len(r) for t in r[c].split(" ")]
        w = max((_font(size, b).getlength(t) / SC / 72 for t, b in toks), default=0) / 0.82 + 0.22
        need.append(min(w, width_in * 0.25))
    lack = sum(max(0, n - w) for n, w in zip(need, cws))
    spare = sum(max(0, w - n) for n, w in zip(need, cws))
    if lack and spare > lack:
        cws = [n if w < n else w - (w - n) * lack / spare for n, w in zip(need, cws)]
    return cws


def table_heights(rows, size, width_in):
    cws = col_widths(rows, width_in, size)
    hs = []
    for ri, r in enumerate(rows):
        mx = 1
        for c, cw in enumerate(cws):
            txt = r[c] if c < len(r) else ""
            mx = max(mx, count_lines(txt, size, (cw - 0.1 - 0.12) * 0.82, bold=(ri == 0)))  # 글꼴 대체 여유 18%
        hs.append(mx * size * LINE / 72 + 0.09)
    return cws, hs


def add_table(slide, x, y, width_in, rows, size):
    cws, hs = table_heights(rows, size, width_in)
    nr, nc = len(rows), len(cws)
    shp = slide.shapes.add_table(nr, nc, Inches(x), Inches(y), Inches(width_in), Inches(sum(hs)))
    tbl = shp.table
    for c in range(nc):
        tbl.columns[c].width = Emu(int(Inches(cws[c])))
    for r in range(nr):
        tbl.rows[r].height = Emu(int(Inches(hs[r])))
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
            cell.fill.solid()
            if r == 0:
                run.font.bold = True
                run.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
                cell.fill.fore_color.rgb = BLUE
            else:
                run.font.color.rgb = DARK
                if txt.startswith("FAIL"):
                    run.font.color.rgb = RED
                    run.font.bold = True
                if txt.startswith("PASS"):
                    run.font.color.rgb = GREEN
                    run.font.bold = True
                cell.fill.fore_color.rgb = RGBColor(0xFF, 0xFF, 0xFF) if r % 2 else RGBColor(0xF4, 0xF6, 0xF6)
    return sum(hs)


def add_bullets(slide, x, y, w, h, items, size):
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


def img_size(rel, base):
    f = (base / rel).resolve()
    if not f.exists():
        return None
    with Image.open(f) as im:
        return im.size


def add_picture_fit(slide, base, rel, x, y, w, h):
    f = (base / rel).resolve()
    sz = img_size(rel, base)
    if sz is None:
        print(f"MISSING IMAGE: {rel}", file=sys.stderr)
        return 0.0
    s = min(w / sz[0], h / sz[1])
    pw, ph = sz[0] * s, sz[1] * s
    slide.shapes.add_picture(str(f), Inches(x + (w - pw) / 2), Inches(y + (h - ph) / 2), Inches(pw), Inches(ph))
    return ph


def build(src: Path, out: Path, footer: str):
    base = src.parent
    slides = parse_slides(src.read_text(encoding="utf-8"))
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(W), Inches(H)
    blank = prs.slide_layouts[6]
    missing = 0
    for idx, sl in enumerate(slides):
        s = prs.slides.add_slide(blank)
        tag = f"slide {idx + 1}"
        is_title = idx == 0
        # 제목 (최대 2줄, 크기 단계 축소)
        tsz = 40 if is_title else 28
        while not is_title and count_lines(sl["title"], tsz, (CW - 0.2) * 0.86, True) > 2 and tsz > 22:
            tsz -= 2
        th = max(0.8, count_lines(sl["title"], tsz, (CW - 0.2) * 0.86, True) * tsz * LINE / 72 + 0.12)
        add_text(s, MARGIN, 0.25, CW, th, sl["title"], size=tsz, bold=True, anchor=MSO_ANCHOR.MIDDLE)
        y = 0.25 + th + 0.04
        bar = s.shapes.add_shape(1, Inches(MARGIN + 0.1), Inches(y), Inches(CW - 0.2), Inches(0.04))
        bar.fill.solid()
        bar.fill.fore_color.rgb = BLUE
        bar.line.fill.background()
        y += 0.14
        if sl["sub"]:
            sh = text_h(sl["sub"], 20, CW, True)
            add_text(s, MARGIN, y, CW, sh, sl["sub"], size=20, bold=True, color=BLUE)
            y += sh + 0.05
        if sl["lead"]:
            lsz = 16 if len(sl["lead"]) < 150 else 15
            lh = text_h(sl["lead"], lsz, CW, True, pad=0.16)
            add_text(s, MARGIN, y, CW, lh, sl["lead"], size=lsz, bold=True, color=RGBColor(0x1B, 0x26, 0x31),
                     fill=LIGHT, anchor=MSO_ANCHOR.MIDDLE)
            y += lh + 0.1
        # 캡션(하단 고정)
        cap_h = text_h(sl["caption"], 10, CW) if sl["caption"] else 0.0
        bottom = H - 0.6 - cap_h
        # 아이콘 행
        for row, label in sl["icons"]:
            n = len(row)
            ic = min(0.55, (CW - 0.12 * n) / n)
            x0 = MARGIN + 0.1
            for p in row:
                if not add_picture_fit(s, base, p, x0, y, ic, ic):
                    missing += 1
                x0 += ic + 0.12
            y += ic + 0.1
            if label:
                add_text(s, MARGIN, y, CW, 0.3, label, size=11, color=GRAY)
                y += 0.34
        for para in sl["paras"]:
            ph = text_h(para, 12, CW)
            add_text(s, MARGIN, y, CW, ph, para, size=12, color=GRAY)
            y += ph + 0.04
        area = bottom - y

        if sl["split"]:
            colw = CW * 0.47
            tsize, bsize = 14, 17
            while True:
                th_ = (sum(table_heights(sl["table"], tsize, colw)[1]) + 0.1) if sl["table"] else 0.0
                bh_ = bullets_h(sl["bullets"], bsize, colw) if sl["bullets"] else 0.0
                if th_ + bh_ <= area or (tsize <= 10 and bsize <= 11):
                    break
                tsize = max(10, tsize - 1)
                bsize = max(11, bsize - 1)
            if th_ + bh_ > area:
                WARN.append(f"{src.name} {tag}: 왼쪽 열 넘침 추정 {th_ + bh_:.2f} > {area:.2f} in")
            if sl["split"] and not add_picture_fit(s, base, sl["split"], MARGIN + colw + 0.25, y,
                                                   CW - colw - 0.25, area):
                missing += 1
            cy = y
            if sl["table"]:
                cy += add_table(s, MARGIN, cy, colw, sl["table"], tsize) + 0.1
            if sl["bullets"]:
                add_bullets(s, MARGIN, cy, colw, bh_, sl["bullets"], bsize)
        else:
            # 그림이 없으면 크게 시작해 들어갈 때까지 줄인다(빈 화면 방지)
            tsize, bsize = (13, 15) if sl["images"] else (18, 19)
            sizes = [img_size(p, base) for p in sl["images"]]
            if any(z is None for z in sizes):
                for p, z in zip(sl["images"], sizes):
                    if z is None:
                        print(f"MISSING IMAGE: {p}", file=sys.stderr)
                        missing += 1
                sl["images"] = [p for p, z in zip(sl["images"], sizes) if z is not None]
                sizes = [z for z in sizes if z is not None]
            nat = [min(CW * z[1] / z[0], 99) for z in sizes]  # 전폭일 때 자연 높이
            while True:
                th_ = (sum(table_heights(sl["table"], tsize, CW)[1]) + 0.1) if sl["table"] else 0.0
                bh_ = bullets_h(sl["bullets"], bsize, CW) if sl["bullets"] else 0.0
                ph_ = 0.0
                gaps = 0.1 * len(sl["images"])
                img_room = area - th_ - bh_ - gaps
                want = sum(nat)
                need_min = min(want, 1.8 * len(nat)) if nat else 0.0
                if not nat:
                    if th_ + bh_ <= area:
                        break
                elif img_room >= need_min:
                    break
                if tsize <= 10 and bsize <= 11:
                    break
                tsize = max(10, tsize - 1)
                bsize = max(11, bsize - 1)
            if nat and img_room < 1.2:
                WARN.append(f"{src.name} {tag}: 그림 높이 부족 {img_room:.2f} in")
            if not nat and th_ + bh_ > area:
                WARN.append(f"{src.name} {tag}: 본문 넘침 추정 {th_ + bh_:.2f} > {area:.2f} in")
            cy = y
            if nat:
                scale = min(1.0, max(img_room, 0.5) / want)
                for p, z, nh in zip(sl["images"], sizes, nat):
                    hh = nh * scale
                    got = add_picture_fit(s, base, p, MARGIN, cy, CW, hh)
                    cy += got + 0.1
            if sl["table"]:
                cy += add_table(s, MARGIN, cy, CW, sl["table"], tsize) + 0.1
            if sl["bullets"]:
                add_bullets(s, MARGIN, cy, CW, bh_, sl["bullets"], bsize)
        if cap_h:
            add_text(s, MARGIN, H - 0.5 - cap_h, CW, cap_h, sl["caption"], size=10, color=GRAY)
        add_text(s, MARGIN, H - 0.4, CW, 0.3, f"{footer}   {idx + 1}/{len(slides)}", size=9,
                 color=RGBColor(0x7F, 0x8C, 0x8D))
        if sl["caption"]:
            s.notes_slide.notes_text_frame.text = sl["caption"]
    prs.save(out)
    print(f"wrote {out.name} ({len(slides)} slides, missing images: {missing})")
    return missing


if __name__ == "__main__":
    if len(sys.argv) < 4:
        sys.exit(__doc__)
    miss = build(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), sys.argv[3])
    for w in WARN:
        print("WARN", w, file=sys.stderr)
    sys.exit(1 if (miss or WARN) else 0)
