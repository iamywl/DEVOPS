#!/usr/bin/env python3
"""edudoc 발표 덱 생성기 (재실행 가능).

    /opt/anaconda3/bin/python3 edudoc/slides/build_deck.py            # 그림은 있으면 재사용
    /opt/anaconda3/bin/python3 edudoc/slides/build_deck.py --rerender # 그림 전부 다시 렌더

입력(읽기 전용): edudoc/*.md, edudoc/REVIEW.md, docs/known-limitations.md, PROGRESS.md,
                 docs/assets/icons/*.png
출력: edudoc/slides/{figures/*.png, DEVOPS_edudoc.pptx, README.md}

오버플로 검사: 텍스트 상자·표·그림 배치를 만들 때마다 추정 높이를 계산해 상자를 넘으면
BuildError 로 빌드를 중단한다. 저장 후에는 pptx 를 다시 열어 모든 도형이 슬라이드 안에
있는지, 그림 종횡비가 원본과 같은지 재검사한다.
"""
import io
import os
import re
import subprocess
import sys
import tempfile

from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Emu, Inches, Pt

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
EDU = os.path.join(ROOT, "edudoc")
OUT = os.path.join(EDU, "slides")
FIG = os.path.join(OUT, "figures")
ICONS = os.path.join(ROOT, "docs", "assets", "icons")
MMDC = "/opt/homebrew/bin/mmdc"

FONT = "Noto Sans KR"
MONO = "Roboto Mono"
SW, SH = 13.333, 7.5
MX = 0.5                      # 좌우 여백
CW = SW - 2 * MX              # 콘텐츠 폭 12.333
BODY_TOP = 1.40
FOOT_Y = 7.05

DARK = RGBColor(0x33, 0x33, 0x33)
GRAY = RGBColor(0x6B, 0x72, 0x7B)
ACCENT = RGBColor(0x1F, 0x4E, 0x8C)
HEAD_FILL = RGBColor(0xEE, 0xF1, 0xF5)
BORDER = RGBColor(0xC4, 0xCA, 0xD2)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)

MIN_IN_PER_PX = 0.00208       # 그림 속 16px 글자가 7.5pt 이상으로 보이는 최소 배율(렌더 배율 3 기준)


class BuildError(Exception):
    pass


PROBLEMS = []


def problem(msg):
    """오버플로 등은 모아서 한꺼번에 보고하고, 마지막에 빌드를 실패시킨다."""
    PROBLEMS.append(msg)


# ----------------------------------------------------------------------------
# 텍스트 크기 추정 (Noto Sans KR 기준, 보수적)
# ----------------------------------------------------------------------------
def char_w(ch, bold=False):
    o = ord(ch)
    if o >= 0x1100:
        w = 1.0
    elif ch == " ":
        w = 0.30
    elif ch.isdigit():
        w = 0.62
    elif ch in ".,:;!|'`":
        w = 0.35
    elif ch in "()[]{}/-–—·→←≥≤":
        w = 0.55
    elif ch.isupper():
        w = 0.72
    else:
        w = 0.60
    return w * (1.06 if bold else 1.0)


def text_w(s, size_pt, bold=False):
    return sum(char_w(c, bold) for c in s) * size_pt / 72.0 * 1.04


def count_lines(text, size_pt, width_in, bold=False):
    """공백 단위 줄바꿈을 흉내 내 줄 수를 센다(긴 낱말은 글자 단위로 쪼갬)."""
    total = 0
    for para in text.split("\n"):
        if para == "":
            total += 1
            continue
        lines, cur = 1, 0.0
        for tok in re.findall(r"\S+|\s+", para):
            w = text_w(tok, size_pt, bold)
            if tok.isspace():
                cur += w
                continue
            if cur + w <= width_in:
                cur += w
                continue
            if w <= width_in:
                lines += 1
                cur = w
                continue
            # 낱말 하나가 한 줄보다 길다
            for ch in tok:
                cw = text_w(ch, size_pt, bold)
                if cur + cw > width_in:
                    lines += 1
                    cur = 0.0
                cur += cw
        total += lines
    return total


def strip_md(s):
    s = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", s)
    s = s.replace("**", "").replace("`", "")
    return s.strip()


# ----------------------------------------------------------------------------
# 입력 읽기
# ----------------------------------------------------------------------------
def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


PROGRESS = read(os.path.join(ROOT, "PROGRESS.md"))


def require(src, needles, label):
    for n in needles:
        if n not in src:
            raise BuildError(f"{label} 에서 '{n}' 를 찾지 못함 - 인용하려던 수치가 원본에 없다")


# 인용할 실측값이 PROGRESS.md 에 실제로 있는지 빌드 때마다 확인
require(PROGRESS, ["35 / 35", "17 / 23 → 수정 후 23 / 23", "CRITICAL 4~8 → 2", "HIGH 7~11 → 0",
                   "GATE 0: PASS", "36 vCPU / 71GB", "9개 노드 전부 `Ready`", "Kubernetes v1.35.11",
                   "정확히 40 성공, 잔여 0", "**1건**", "원장 100건 대사", "Spring Framework 6.2.19"], "PROGRESS.md")


def progress_phase1():
    for ln in PROGRESS.splitlines():
        if ln.startswith("| **Phase 1**"):
            cells = [c.strip() for c in ln.strip("|").split("|")]
            state = re.sub(r"[^\w\s·()/~-]", "", cells[4], flags=re.UNICODE).strip()
            return state, cells[5]
    raise BuildError("PROGRESS.md 에서 Phase 1 행을 찾지 못함")


PHASE1_STATE, PHASE1_NOTE = progress_phase1()


def progress_unmeasured():
    """PROGRESS §3 에서 '(미측정)' 인 행 -> {항목: 목표치}"""
    rows = {}
    for ln in PROGRESS.splitlines():
        if ln.startswith("|") and "*(미측정)*" in ln:
            c = [x.strip() for x in ln.strip("|").split("|")]
            rows[c[0]] = c[1]
    return rows


UNMEASURED = progress_unmeasured()

FIG_RE = re.compile(r"```mermaid\n(.*?)```\s*\n+\*\*Figure ([A-Z\d.]+)\*\*( \(§[\d.]+\))? — (.*?)\n", re.S)
FIGS = {}  # num -> dict(src, cap, file)
for fn in ["README.md", "01-big-picture.md", "02-infrastructure.md", "03-data-layer.md",
           "04-transaction-patterns.md", "05-testing-and-measurement.md",
           "06-troubleshooting-cases.md", "REVIEW.md"]:
    for m in FIG_RE.finditer(read(os.path.join(EDU, fn))):
        FIGS[m.group(2)] = dict(src=m.group(1), tag=(m.group(3) or "").strip(), cap=strip_md(m.group(4)), md=fn)
for m in FIG_RE.finditer(read(os.path.join(ROOT, "docs", "known-limitations.md"))):
    FIGS[m.group(2)] = dict(src=m.group(1), tag="", cap=strip_md(m.group(4)), md="../docs/known-limitations.md")


def render_figures(force):
    os.makedirs(FIG, exist_ok=True)
    todo = []
    for num, f in FIGS.items():
        f["file"] = os.path.join(FIG, "fig" + num.replace(".", "_") + ".png")
        if force or not os.path.exists(f["file"]):
            todo.append(num)
    with tempfile.TemporaryDirectory() as td:
        for num in todo:
            f = FIGS[num]
            mmd = os.path.join(td, num + ".mmd")
            with open(mmd, "w", encoding="utf-8") as fh:
                fh.write(f["src"])
            r = subprocess.run([MMDC, "-i", mmd, "-o", f["file"], "-b", "white", "-s", "3"],
                               capture_output=True, text=True)
            if r.returncode != 0 or not os.path.exists(f["file"]):
                raise BuildError(f"mmdc 렌더 실패 Figure {num}: {r.stderr[-300:]}")
    for f in FIGS.values():
        with Image.open(f["file"]) as im:
            f["px"] = im.size
    return len(todo)


# ----------------------------------------------------------------------------
# pptx 도우미
# ----------------------------------------------------------------------------
prs = Presentation()
prs.slide_width = Inches(SW)
prs.slide_height = Inches(SH)
BLANK = prs.slide_layouts[6]
LOG = []            # (slide_no, chapter, title, figure_label)
EXCLUDED = []       # (fig_num, reason)
USED_FIGS = set()
ICONS_USED = []     # (slide_no, [names])
state = dict(chapter="")


def set_font(run, size, bold=False, color=DARK, mono=False):
    f = run.font
    f.size = Pt(size)
    f.bold = bold
    f.color.rgb = color
    name = MONO if mono else FONT
    f.name = name
    rpr = run._r.get_or_add_rPr()
    latin = rpr.find("{http://schemas.openxmlformats.org/drawingml/2006/main}latin")
    ns = "http://schemas.openxmlformats.org/drawingml/2006/main"
    for tag in ("ea", "cs"):
        el = rpr.makeelement("{%s}%s" % (ns, tag), {"typeface": name})
        latin.addnext(el)
        latin = el


def parse_runs(text):
    """**강조** 를 (text, bold) 조각으로 나눈다."""
    out = []
    for i, part in enumerate(text.split("**")):
        if part:
            out.append((part, i % 2 == 1))
    return out or [("", False)]


def fill_paragraph(p, text, size, color, bold, line, bullet, space_after, align):
    A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
    p.alignment = align
    p.line_spacing = Pt(size * line)
    p.space_after = Pt(space_after)
    p.space_before = Pt(0)
    for seg, b in parse_runs(text):
        r = p.add_run()
        r.text = seg
        mono = seg.startswith("`") and seg.endswith("`")
        set_font(r, size, bold or b, ACCENT if (b and not bold) else color)
    ppr = p._p.get_or_add_pPr()
    if bullet:
        ppr.set("marL", str(int(Inches(0.22))))
        ppr.set("indent", str(-int(Inches(0.22))))
        bu = ppr.makeelement(A + "buChar", {"char": "•"})
        ppr.append(bu)
    else:
        ppr.append(ppr.makeelement(A + "buNone", {}))


def est_height(paras, size, width_in, line, space_after, bullet, bold=False):
    inner = width_in - (0.22 if bullet else 0.0)
    h = 0.0
    for t in paras:
        plain = t.replace("**", "")
        n = count_lines(plain, size, inner, bold)
        h += n * size * line / 72.0 + space_after / 72.0
    return h


def add_text(slide, x, y, w, h, paras, size=14, color=DARK, bold=False, align=PP_ALIGN.LEFT,
             anchor=MSO_ANCHOR.TOP, bullet=False, line=1.32, space_after=5, what="text"):
    if isinstance(paras, str):
        paras = [paras]
    inset = 0.04
    need = est_height(paras, size, w - 2 * inset, line, space_after, bullet, bold) + 2 * inset
    if need > h + 1e-6:
        problem(f"[슬라이드 {len(prs.slides)}] {what} 오버플로: 필요 {need:.2f}in > 상자 {h:.2f}in :: {paras[0][:40]}")
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = Inches(inset)
    tf.margin_top = tf.margin_bottom = Inches(inset)
    tf.vertical_anchor = anchor
    tf.auto_size = None
    for i, t in enumerate(paras):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        fill_paragraph(p, t, size, color, bold, line, bullet, space_after, align)
    return tb, need


def cell_border(cell, color="C4CAD2", w=6350):
    tcPr = cell._tc.get_or_add_tcPr()
    A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
    for i, side in enumerate(("lnL", "lnR", "lnT", "lnB")):
        ln = tcPr.makeelement(A + side, {"w": str(w), "cap": "flat", "cmpd": "sng", "algn": "ctr"})
        sf = ln.makeelement(A + "solidFill", {})
        sf.append(sf.makeelement(A + "srgbClr", {"val": color}))
        ln.append(sf)
        ln.append(ln.makeelement(A + "prstDash", {"val": "solid"}))
        tcPr.insert(i, ln)


def add_table(slide, x, y, w, col_w, rows, size=11, max_h=None, header=True, bold_first_col=False,
              line=1.28, what="table", col_color=None):
    """네이티브 표. col_w 는 비율 리스트. 행 높이는 추정값으로 고정한다."""
    tot = float(sum(col_w))
    cws = [w * c / tot for c in col_w]
    padx, pady = 0.07, 0.035
    heights = []
    for ri, row in enumerate(rows):
        hh = 0.0
        for ci, t in enumerate(row):
            b = (header and ri == 0) or (bold_first_col and ci == 0)
            plain = t.replace("**", "")
            n = count_lines(plain, size, cws[ci] - 2 * padx - 0.02, b)
            hh = max(hh, n * size * line / 72.0)
        heights.append(hh + 2 * pady + 0.02)
    total_h = sum(heights)
    if max_h is not None and total_h > max_h + 1e-6:
        problem(f"[슬라이드 {len(prs.slides)}] {what} 오버플로: 필요 {total_h:.2f}in > {max_h:.2f}in")
    gs = slide.shapes.add_table(len(rows), len(col_w), Inches(x), Inches(y), Inches(w), Inches(total_h))
    tbl = gs.table
    tblPr = tbl._tbl.tblPr
    for ch in list(tblPr):
        tblPr.remove(ch)
    for a in ("firstRow", "bandRow", "firstCol", "lastRow", "lastCol", "bandCol"):
        tblPr.set(a, "0")
    for i, cw_ in enumerate(cws):
        tbl.columns[i].width = Inches(cw_)
    for ri, row in enumerate(rows):
        tbl.rows[ri].height = Inches(heights[ri])
        for ci, t in enumerate(row):
            c = tbl.cell(ri, ci)
            c.margin_left = c.margin_right = Inches(padx)
            c.margin_top = c.margin_bottom = Inches(pady)
            c.vertical_anchor = MSO_ANCHOR.MIDDLE
            is_head = header and ri == 0
            c.fill.solid()
            c.fill.fore_color.rgb = HEAD_FILL if is_head else WHITE
            tf = c.text_frame
            tf.word_wrap = True
            parts = t.split("\n")
            for pi, part in enumerate(parts):
                p = tf.paragraphs[0] if pi == 0 else tf.add_paragraph()
                colr = DARK
                if col_color and ci in col_color and not is_head:
                    colr = col_color[ci]
                fill_paragraph(p, part, size, colr, is_head or (bold_first_col and ci == 0), line, False, 0, PP_ALIGN.LEFT)
            cell_border(c)
    return total_h


def new_slide(chapter=None):
    s = prs.slides.add_slide(BLANK)
    if chapter is not None:
        state["chapter"] = chapter
    return s


def footer(slide, show=True):
    n = len(prs.slides)
    if show:
        add_text(slide, MX, FOOT_Y, 6.0, 0.36, state["chapter"], size=9, color=GRAY, what="footer-left")
    add_text(slide, SW - MX - 1.2, FOOT_Y, 1.2, 0.36, str(n), size=9, color=GRAY, align=PP_ALIGN.RIGHT, what="footer-right")


def title(slide, text, size=22):
    n = count_lines(text, size, CW - 0.1, True)
    if n > 2:
        problem(f"[슬라이드 {len(prs.slides)}] 제목이 2줄을 넘음({n}줄): {text}")
    add_text(slide, MX, 0.28, CW, 0.9, text, size=size, bold=True, color=DARK, anchor=MSO_ANCHOR.MIDDLE,
             line=1.25, space_after=0, what="title")
    bar = slide.shapes.add_textbox(Inches(MX + 0.04), Inches(1.22), Inches(1.0), Inches(0.04))
    bar.fill.solid()
    bar.fill.fore_color.rgb = ACCENT
    bar.line.fill.background()


def notes(slide, text):
    slide.notes_slide.notes_text_frame.text = text


def caption_for(nums):
    out = []
    for n in nums:
        f = FIGS[n]
        out.append(f"Figure {n}{(' ' + f['tag']) if f['tag'] else ''} — {f['cap']}")
    return out


def add_caption(slide, nums, size=9):
    caps = caption_for(nums)
    h = est_height(caps, size, CW - 0.08, 1.3, 2, False) + 0.1
    top = FOOT_Y - 0.06 - h
    add_text(slide, MX, top, CW, h, caps, size=size, color=GRAY, line=1.3, space_after=2, what="caption")
    return top


def fig_scale(num, box_w, box_h):
    pw, ph = FIGS[num]["px"]
    return min(box_w / pw, box_h / ph)


def place_fig(slide, num, bx, by, bw, bh, valign="mid"):
    pw, ph = FIGS[num]["px"]
    s = fig_scale(num, bw, bh)
    w, h = pw * s, ph * s
    x = bx + (bw - w) / 2
    y = by + (bh - h) / 2 if valign == "mid" else by
    pic = slide.shapes.add_picture(FIGS[num]["file"], Inches(x), Inches(y), Inches(w), Inches(h))
    return pic, s


# ----------------------------------------------------------------------------
# 슬라이드 종류
# ----------------------------------------------------------------------------
def figure_feasible(num, box_w, box_h):
    return fig_scale(num, box_w, box_h) >= MIN_IN_PER_PX


def slide_figure(chapter, ttl, nums, bullets=None, side=None, note="", fallback=None, force_side=False):
    """그림 중심 슬라이드. nums: 그림 번호 리스트(1개 또는 세로로 쌓을 2개).
    bullets: 3줄 이내 글. side: 오른쪽 열에 표를 둘 때 dict(cols,rows,size).
    fallback: 그림이 너무 길어 글자가 7.5pt 미만이 될 때 쓸 대체 슬라이드 함수."""
    cap_h = est_height(caption_for(nums), 9, CW - 0.08, 1.3, 2, False) + 0.1
    body_bot = FOOT_Y - 0.06 - cap_h - 0.12
    body_h = body_bot - BODY_TOP
    bullets = bullets or []
    if len(bullets) > 3:
        raise BuildError(f"[{ttl}] 본문 글은 3줄(항목) 이내여야 한다")

    # 배치 후보 계산
    def scale_for(layout):
        if len(nums) == 1:
            n = nums[0]
            if layout == "side":
                return fig_scale(n, 8.0, body_h)
            th = est_height(bullets, 13, CW - 0.1, 1.3, 4, True) + 0.1 if bullets else 0
            return fig_scale(n, CW, body_h - th - 0.12)
        # 세로 2개
        th = est_height(bullets, 13, CW - 0.1, 1.3, 4, True) + 0.1 if bullets else 0
        sum_h = sum(FIGS[n]["px"][1] for n in nums)
        max_w = max(FIGS[n]["px"][0] for n in nums)
        avail = body_h - th - 0.12 - 0.15 * (len(nums) - 1)
        return min(CW / max_w, avail / sum_h)

    if side or force_side:
        layout = "side"
    elif len(nums) > 1 or not bullets:
        layout = "below"
    else:
        layout = "side" if scale_for("side") > scale_for("below") * 1.02 else "below"
    sc = scale_for(layout)
    if sc < MIN_IN_PER_PX:
        # 그림 제외 -> 대체 슬라이드
        for n in nums:
            EXCLUDED.append((n, f"세로가 길어 16:9 에 맞추면 그림 속 글자가 {sc / MIN_IN_PER_PX * 7.5:.1f}pt 로 줄어 읽을 수 없음"))
        if fallback is None:
            raise BuildError(f"Figure {nums} 는 배치 불가인데 대체 슬라이드가 없다")
        return fallback()

    s = new_slide(chapter)
    USED_FIGS.update(nums)
    title(s, ttl)
    if layout == "side":
        n = nums[0]
        pic, scl = place_fig(s, n, MX, BODY_TOP, 8.0, body_h)
        tx, tw = MX + 8.25, CW - 8.25
        if side:
            add_table(s, tx, BODY_TOP, tw, side["cols"], side["rows"], size=side.get("size", 10.5),
                      max_h=body_h, what="side-table", bold_first_col=side.get("bold1", False))
        else:
            add_text(s, tx, BODY_TOP + 0.1, tw, body_h - 0.2, bullets, size=14, bullet=True, space_after=9,
                     anchor=MSO_ANCHOR.MIDDLE, what="side-text")
        scl_min = scl
    else:
        th = est_height(bullets, 13, CW - 0.1, 1.3, 4, True) + 0.1 if bullets else 0
        fig_h = body_h - th - 0.12
        if len(nums) == 1:
            pic, scl_min = place_fig(s, nums[0], MX, BODY_TOP, CW, fig_h)
        else:
            sc2 = scale_for("below")
            scl_min = sc2
            total = sum(FIGS[n]["px"][1] * sc2 for n in nums) + 0.15 * (len(nums) - 1)
            y = BODY_TOP + (fig_h - total) / 2
            for n in nums:
                pw, ph = FIGS[n]["px"]
                w, h = pw * sc2, ph * sc2
                s.shapes.add_picture(FIGS[n]["file"], Inches((SW - w) / 2), Inches(y), Inches(w), Inches(h))
                y += h + 0.15
        if bullets:
            add_text(s, MX, body_bot - th, CW, th, bullets, size=13, bullet=True, space_after=4, what="below-text")
    add_caption(s, nums)
    footer(s)
    notes(s, note)
    LOG.append((len(prs.slides), state["chapter"], ttl, "Figure " + " + ".join(nums)))
    if scl_min < MIN_IN_PER_PX:
        raise BuildError(f"Figure {nums} 글자 7.5pt 미만")
    return s


def auto_widths(header, rows):
    ws = []
    for ci in range(len(header)):
        cells = [header[ci]] + [r[ci] for r in rows]
        mean = sum(len(c) for c in cells) / len(cells)
        mx = max(len(c) for c in cells)
        ws.append(max(5.0, min(48.0, 0.5 * mean + 0.5 * min(mx, 60))))
    return ws


def slide_table(chapter, ttl, header, rows, size=12, note="", bullets=None, label="표", col_color=None,
                bold1=False, caption=None, widths=None):
    cols = widths or auto_widths(header, rows)
    rows = [header] + rows
    s = new_slide(chapter)
    title(s, ttl)
    cap_h = (est_height([caption], 9, CW - 0.08, 1.3, 2, False) + 0.1) if caption else 0
    bot = FOOT_Y - 0.06 - (cap_h + 0.1 if caption else 0.0)
    th = (est_height(bullets, 13, CW - 0.1, 1.3, 4, True) + 0.15) if bullets else 0
    max_h = bot - BODY_TOP - th - 0.05
    h = add_table(s, MX, BODY_TOP + 0.05, CW, cols, rows, size=size, max_h=max_h, what="table",
                  col_color=col_color, bold_first_col=bold1)
    if bullets:
        add_text(s, MX, BODY_TOP + 0.05 + h + 0.12, CW, th, bullets, size=13, bullet=True, space_after=4, what="table-text")
    if caption:
        add_text(s, MX, FOOT_Y - 0.06 - cap_h, CW, cap_h, [caption], size=9, color=GRAY, space_after=2, what="caption")
    footer(s)
    notes(s, note)
    LOG.append((len(prs.slides), state["chapter"], ttl, label))
    return s


def slide_divider(chapter, label, sentence, figs, note):
    s = new_slide(chapter)
    add_text(s, 1.0, 1.7, CW - 1.0, 0.5, label, size=18, bold=True, color=ACCENT, what="div-label")
    bar = s.shapes.add_textbox(Inches(1.04), Inches(2.3), Inches(1.4), Inches(0.05))
    bar.fill.solid()
    bar.fill.fore_color.rgb = ACCENT
    bar.line.fill.background()
    add_text(s, 1.0, 2.6, CW - 1.5, 2.8, sentence, size=30, bold=True, line=1.35, what="div-sentence")
    add_text(s, 1.0, 5.6, CW - 1.5, 0.4, figs, size=12, color=GRAY, what="div-figs")
    footer(s)
    notes(s, note)
    LOG.append((len(prs.slides), chapter, sentence, "장 구분"))
    return s


def case_slide(chapter, num, ttl, tsid, status, rows, note, fig, caption_fig=None):
    """사례 슬라이드: 그림(왼쪽) + 증상/원인/해결/교훈 표(오른쪽).
    그림이 너무 길면 표가 전폭인 슬라이드로 대체한다."""
    caps = caption_for([fig])
    cap_h = est_height(caps, 9, CW - 0.08, 1.3, 2, False) + 0.1
    body_bot = FOOT_Y - 0.06 - cap_h - 0.12
    body_h = body_bot - BODY_TOP
    feasible = figure_feasible(fig, 7.4, body_h)
    s = new_slide(chapter)
    title(s, ttl)
    rws = [["단계", "내용"]] + rows
    if feasible:
        pic, sc = place_fig(s, fig, MX, BODY_TOP, 7.4, body_h)
        tx, tw = MX + 7.6, CW - 7.6
        stxt = f"{tsid} · 상태: {status}"
        sh_ = est_height([stxt], 12, tw - 0.08, 1.32, 5, False, True) + 0.08
        add_text(s, tx, BODY_TOP, tw, sh_, stxt, size=12, bold=True, color=ACCENT, what="status")
        add_table(s, tx, BODY_TOP + sh_ + 0.04, tw, [0.8, 4.0], rws, size=10.5, max_h=body_h - sh_ - 0.06, what="case-table",
                  bold_first_col=True)
        USED_FIGS.add(fig)
        add_caption(s, [fig])
        LOG.append((len(prs.slides) , state["chapter"], ttl, "Figure " + fig))
        # 번호는 아래에서 보정
    else:
        EXCLUDED.append((fig, f"세로가 길어(원본 {FIGS[fig]['px'][0]}x{FIGS[fig]['px'][1]}px) 16:9 에서 글자가 7.5pt 미만 -> 같은 내용을 표로 대체"))
        add_text(s, MX, BODY_TOP, CW, 0.4, f"{tsid} · 상태: {status} · Figure {fig} 는 세로가 너무 길어 이 슬라이드에서 제외(교재 참조)",
                 size=12, bold=True, color=ACCENT, what="status")
        add_table(s, MX, BODY_TOP + 0.42, CW, [1.0, 11.0], rws, size=16, max_h=body_h - 0.45, what="case-table-wide",
                  bold_first_col=True)
        LOG.append((len(prs.slides), state["chapter"], ttl, f"표 (Figure {fig} 제외)"))
    footer(s)
    notes(s, note)
    return s


# ============================================================================
# 슬라이드 본문
# ============================================================================
def build():
    P1 = f"{PHASE1_STATE}"

    # ------------------------------------------------------------------ 표지
    s = new_slide("표지")
    add_text(s, 1.0, 1.9, CW - 1.0, 0.5, "edudoc 발표 덱 · 학부 4학년을 위한 해설서", size=16, bold=True, color=ACCENT, what="cover-sub")
    add_text(s, 1.0, 2.5, CW - 1.0, 2.2, "선착순 티켓팅 플랫폼:\n동시에 몰려도 틀리지 않게 만들고, 측정으로 확인하기",
             size=34, bold=True, line=1.35, what="cover-title")
    add_text(s, 1.0, 4.9, CW - 1.5, 1.2,
             ["7개 MSA · 자체 Tart 클러스터(VM 9대) · 트랜잭션 패턴 6가지 · 테스트와 측정 · 트러블슈팅 11건",
              "기준일 2026-12-04 · 원본: edudoc/README.md, 01~07장, REVIEW.md"],
             size=14, color=GRAY, space_after=6, what="cover-info")
    footer(s, show=False)
    notes(s, "원본: edudoc/README.md. 이 덱은 edudoc 의 결론 문장과 Figure 를 그대로 재사용했고, 수치는 PROGRESS.md 와 대조해 인용했다.")
    LOG.append((len(prs.slides), "표지", "표지", "-"))

    # ------------------------------------------------------------------ 전체 결론
    slide_table(
        "전체 결론", "한 장도 더 팔지 않는 시스템을 설계했고, 확인된 것은 서비스 하나의 정확성과 클러스터 구축까지다",
        ["구분", "내용"],
        [["설계한 것", "7개 서비스(MSA) + 맥북 위 자체 Tart 클러스터. 요청이 지나는 길목마다 사고 하나를 막는 기법 하나(6가지)를 둔다"],
         ["측정으로 확인된 것", "단위 테스트 35/35 · 통합 테스트 1차 17/23 → 수정 후 23/23 · Trivy CRITICAL 4~8 → 2, HIGH 7~11 → 0 · "
                          "VM 9대 / 36 vCPU / 71GB, 9개 노드 Ready, Gate 0 PASS"],
         ["아직 미측정", "처리량(RPS/TPS) · 복구 시간(MTTR) · 장애 중 초과판매 0 유지. 클러스터 위 전체 흐름도 미검증"],
         ["발견했으나 미해결", "코드 대조로 찾은 설계상 한계 11건은 발견만 했고 수정하지 않았다"]],
        size=17, bold1=True,
        note="edudoc/README.md (결론 인용문, '현재 어디까지 실제로 검증됐나'). 수치 근거: PROGRESS.md §2, §3.",
        label="표 (전체 결론)")

    # ------------------------------------------------------------------ 상태표
    slide_table(
        "전체 결론", "검증이 끝난 것은 단위·통합 테스트와 클러스터 구축이고, 나머지는 진행 중이거나 미검증이다",
        ["영역", "상태 (2026-12-04)", "근거"],
        [["7개 서비스 빌드 + 단위 테스트 35건", "통과 (35/35)", "docs/evidence/phase2/"],
         ["동시성 통합 테스트 23건 (진짜 PostgreSQL·Redis·Kafka 컨테이너)", "통과 (1차 17/23 → 수정 후 23/23)", "docs/evidence/phase2/"],
         ["컨테이너 이미지 7개 + 취약점 스캔", "부분 (HIGH 0건, CRITICAL 2건 잔여)", "docs/evidence/phase2/trivy/"],
         ["쿠버네티스 클러스터 3개 (VM 9대)", "통과 (9개 노드 Ready, Gate 0 PASS)", "docs/evidence/phase0/, PROGRESS.md"],
         ["데이터 계층 (PostgreSQL·Redis·Kafka 3벌, 자동 승격)", f"Phase 1 {P1} · 승격 동작 미검증", "PROGRESS.md (Phase 1 행)"],
         ["7개 서비스를 클러스터에 올린 전체 흐름", "미검증", "-"],
         ["초당 처리 건수(RPS/TPS) · 복구 시간(MTTR)", "미측정", "-"],
         ["장애 중 초과판매 0 유지", "미측정 (설계상 한계 있음)", "docs/known-limitations.md"]],
        size=12,
        note="edudoc/README.md '현재 어디까지 실제로 검증됐나'. Phase 1 상태는 빌드 시점의 PROGRESS.md 표기를 따른다.",
        label="표 (검증 상태)", col_color={1: ACCENT})

    # ------------------------------------------------------------------ 읽는 법: 순서 + 숫자 3종
    s = slide_figure(
        "전체 결론", "앞 장이 뒤 장의 선수 지식이고, 숫자는 측정값·설정 기본값·설명용 예시로 구분해 읽는다",
        ["0.1"], bullets=["시간이 없으면 01 → 04 → 06 만 읽어도 뼈대는 잡힌다."],
        note="edudoc/README.md '읽는 순서', '이 문서를 읽는 법'", force_side=False)
    # 같은 슬라이드 아래에 표를 올리지 않고(그림 1개가 주인공) 숫자 3종은 다음 장에서 다룬다.

    slide_table(
        "전체 결론", "측정값만 결과로 읽고, 설정 기본값과 설명용 예시는 성능 수치로 오해하지 않는다",
        ["종류", "예", "알아보는 법"],
        [["측정값", "단위 테스트 35/35, 통합 테스트 23/23, CRITICAL 2", "근거 파일 링크(docs/evidence/…)가 붙어 있다"],
         ["설정 기본값", "1초에 50명 입장, 입장권 5분, 예약 300초", "'기본값'·'설정'이라고 적혀 있다. 성능 수치가 아니다"],
         ["설명용 예시", "137명 초과판매, 22만 원 두 번 결제, 100,000원 주문", "사고 장면을 그리기 위한 가상의 숫자다"]],
        size=13, bold1=True,
        note="edudoc/README.md '숫자는 세 종류다'",
        label="표 (숫자 3종)",
        bullets=["근거 링크가 없는 숫자는 측정값이 아니다. 측정하지 않은 것은 '미측정'이라고 적고 추정치를 쓰지 않는다."])

    # ------------------------------------------------------------------ 범례 + 별칭
    s = new_slide("전체 결론")
    title(s, "그림의 색과 선은 정해진 뜻이 있고, 비유어는 별칭 표로 정식 용어와 이어진다")
    body_h = FOOT_Y - 0.1 - BODY_TOP
    add_text(s, MX, BODY_TOP, 5.6, 0.38, "그림 범례", size=12, bold=True, color=ACCENT, what="legend-h")
    add_table(s, MX, BODY_TOP + 0.4, 5.6, [1.5, 3.5],
              [["표시", "뜻"], ["초록 칸", "정상 결과, 실행해서 확인된 것"], ["빨강 칸", "사고·실패"],
               ["주황 칸", "수정 조치, 주의, 부분 해결"], ["파랑 칸", "중립 강조(주인공 구성 요소)"],
               ["회색 점선 칸", "아직 하지 않은 것(미측정·미검증)"], ["실선 화살표", "답을 기다리는 호출(동기) 또는 처리 순서"],
               ["굵은 화살표", "기다리지 않는 전달(비동기, Kafka)"], ["점선 화살표", "복제, 또는 조건부로만 일어나는 일"]],
              size=11, max_h=body_h - 0.46, what="legend")
    add_text(s, MX + 5.9, BODY_TOP, 6.4, 0.38, "이 책의 별칭", size=12, bold=True, color=ACCENT, what="alias-h")
    add_table(s, MX + 5.9, BODY_TOP + 0.4, 6.43, [1, 1.8, 1, 1.8],
              [["별칭", "정식 용어", "별칭", "정식 용어"],
               ["편지", "이벤트(Kafka 메시지)", "번호표", "대기열 티켓"], ["편지함", "토픽", "입장권", "입장 토큰"],
               ["책갈피", "오프셋", "반송함", "DLQ"], ["발송기", "프로듀서", "배달부", "Outbox 릴레이"],
               ["조각", "DB 파티션", "장부", "원장(ledger)"], ["보초", "Sentinel", "두뇌", "컨트롤 플레인"],
               ["관제탑", "platform 클러스터", "대역", "Mock/Stub"]],
              size=11, max_h=body_h - 0.46, what="alias")
    footer(s)
    notes(s, "edudoc/README.md '그림 범례', '이 책의 별칭'")
    LOG.append((len(prs.slides), state["chapter"], "그림의 색과 선은 정해진 뜻이 있고, 비유어는 별칭 표로 정식 용어와 이어진다", "표 2개 (범례·별칭)"))

    # ================================================================== 01
    C1 = "01 큰 그림"
    slide_divider(C1, "01 큰 그림 — 무엇을, 왜 만드는가",
                  "티켓팅은 읽기는 많고 쓰기는 한순간에 몰리고 틀리면 안 되는 문제여서, 7개 서비스로 쪼개고 급하지 않은 일은 편지(이벤트)로 잇는다.",
                  "이 장의 그림: Figure 1.1 ~ 1.3 · 표 1.2", "edudoc/01-big-picture.md (장 머리 '이 장의 결론')")
    slide_figure(C1, "재고를 읽고·판단하고·쓰는 세 단계 사이에 다른 요청이 끼면 표 100장이 100장보다 많이 팔린다",
                 ["1.1"], bullets=["이 책 전체가 이 틈을 막는 이야기다.", "1만 명·137명은 설명용 예시다."],
                 note="edudoc/01-big-picture.md §1.1")
    slide_figure(C1, "서비스 7개는 성격이 달라 떼어 놓았고, 기다리는 일은 직접 호출하고 뒷일은 Kafka 편지로 흘린다",
                 ["1.2"], bullets=["실선: 사용자가 답을 기다리는 호출. 굵은 선: Kafka 를 거쳐 나중에 처리.",
                                  "하나로 합치면 알림이 느려질 때 결제도 느려진다."],
                 note="edudoc/01-big-picture.md §1.2")
    slide_figure(C1, "사용자가 실제로 기다리는 구간은 주문 단계뿐이고, 뒷정리는 응답을 보낸 뒤 편지로 처리한다",
                 ["1.3"], bullets=["주문 응답이 빠른 대신, 주문 직후 잠깐은 장부에 기록이 없다.",
                                  "4,512번은 설명용 예시, 5분은 설정 기본값이다."],
                 note="edudoc/01-big-picture.md §1.3")
    slide_table(C1, "지금까지 실제로 만든 것은 네 직무 중 앞의 둘(미들웨어·DevOps)뿐이다",
                ["직무", "이 프로젝트에서 보여 줄 것", "이 책의 장", "현재 상태"],
                [["미들웨어·백엔드", "7개 서비스, 트랜잭션 패턴", "01, 03, 04, 05", "구현·테스트 완료, 클러스터 배포 전"],
                 ["DevOps / DevSecOps", "VM·쿠버네티스 자동 구축, 취약점 스캔, 정책 차단", "02, 05(스캔), 06", "구축·스캔 완료, 정책 차단 미착수"],
                 ["관측(Observability)", "주문 한 건을 끝까지 따라가기", "이 판에서는 다루지 않음", "미착수"],
                 ["SRE", "부하 테스트, 일부러 고장 내기, 복구 시간 측정", "이 판에서는 다루지 않음", "미착수"]],
                size=13, bold1=True, label="표 1.2",
                caption="Table 1.2 — 네 역량과 이 책의 범위. 뒤의 둘은 목표이지 결과가 아니다.",
                note="edudoc/01-big-picture.md §1.4 (Table 1.2)")

    # ================================================================== 02
    C2 = "02 인프라"
    slide_divider(C2, "02 인프라 — 노트북 한 대에 서버 9대 만들기",
                  "맥북 한 대에 VM 9대와 쿠버네티스 클러스터 3개를 스크립트로 만들었고, 9개 노드가 전부 Ready 로 독립 검증(Gate 0)을 통과했다.",
                  "이 장의 그림: Figure 2.1 ~ 2.6 · 거기까지 가는 동안 막힌 일은 06장", "edudoc/02-infrastructure.md (장 머리 '이 장의 결론'), PROGRESS.md §2")
    slide_figure(C2, "실제 컴퓨터·VM·쿠버네티스·내 프로그램의 4층이고, VM 은 서버 여러 대를 흉내 내고 컨테이너는 프로그램 하나를 포장한다",
                 ["2.1"], bullets=["위층은 아래층이 '여러 대의 서버'인 줄 안다.", "OS 수업의 가상화가 2층, 프로세스 격리가 4층(컨테이너)이다."],
                 note="edudoc/02-infrastructure.md §2.1")
    slide_figure(C2, "쿠버네티스에는 실행 명령이 아니라 '이런 상태여야 한다'를 적어 제출하고, 차이가 없어질 때까지 계속 고친다",
                 ["2.2"], bullets=["조정 루프(reconcile loop): 원하는 상태와 실제 상태의 차이를 메우기를 끝없이 반복한다."],
                 note="edudoc/02-infrastructure.md §2.2")
    slide_figure(C2, "감시는 관제탑, 실험은 연습장, 측정은 본 무대로 클러스터를 나눠야 본 무대가 무너져도 원인을 볼 수 있다",
                 ["2.3"], bullets=["VM 9대 · 36 vCPU · 71GB (설정값과 Gate 0 실측이 일치).", "cp 는 컨트롤 플레인, worker 는 프로그램이 도는 곳."],
                 note="edudoc/02-infrastructure.md §2.3, PROGRESS.md §2")
    slide_figure(C2, "6단계 구축 스크립트는 어디서 실패해도 다시 돌려 이어 갈 수 있어야 하므로 모든 단계가 멱등해야 한다",
                 ["2.4", "2.5"], bullets=["사람 손이 닿는 단계가 없다. 같은 일을 두 번 했을 때 결과가 달라지면 재실행이 위험하다.",
                                          "단, 멱등성이 '실패 후 재실행'까지 보장하지는 않았다 → 06장 사례 5."],
                 note="edudoc/02-infrastructure.md §2.4 (Figure 2.4, 2.5)")
    slide_figure(C2, "서비스끼리는 고정된 Service 이름으로, 클러스터 바깥에서는 노드 IP 와 고정 포트(NodePort)로 찾는다",
                 ["2.6"], bullets=["파드의 IP 는 수시로 바뀐다.", "Service 는 주인을 판단하지 않고 라벨이 붙은 파드로 보내기만 한다."],
                 note="edudoc/02-infrastructure.md §2.5 (Figure 2.6)")
    slide_table(C2, "구축 결과는 9개 노드 전부 Ready 이고 Gate 0 을 통과했지만, 컨트롤 플레인 장애 동작은 미검증이다",
                ["항목", "값", "종류"],
                [["VM 수 / vCPU 합 / 메모리 합", "9대 / 36 / 71GB", "설정값 = 실측 일치"],
                 ["물리 코어 대비 vCPU", "36 / 16 = 2.25배 (초과 할당)", "계산"],
                 ["노드 상태", "9개 전부 Ready, 쿠버네티스 v1.35.11", "측정값"],
                 ["유휴 상태 메모리 사용률", "워커 4~10%, 컨트롤 플레인 33~40%", "측정값 (PROGRESS.md §2)"],
                 ["외부용 고정 IP 도달", "불가 → NodePort 는 가능", "측정값 (사례 11)"],
                 ["독립 검증", "Gate 0 PASS (2026-12-04)", "기록"],
                 ["컨트롤 플레인을 죽였을 때의 실제 동작", "미검증 (일반 동작 서술일 뿐)", "미검증"]],
                size=12, bold1=True, label="표 (2.6 확인된 것)", col_color={2: GRAY},
                note="edudoc/02-infrastructure.md §2.6. 구축 중 막힌 횟수: 교재는 8건(사례 3·4·5·6·8·9·10·11), PROGRESS.md 는 7건(TS-008 제외)으로 센다.")

    # ================================================================== 03
    C3 = "03 데이터 계층"
    slide_divider(C3, "03 데이터 계층 — 한 대가 죽어도 데이터는 남게 하려면",
                  "저장소 3종을 각각 3벌씩 서로 다른 서버에 두고 주가 죽으면 자동 승격되도록 설계했지만, 승격 동작은 아직 검증하지 않았다.",
                  f"이 장은 설계 설명 · Phase 1 상태(PROGRESS.md): {P1}", "edudoc/03-data-layer.md (장 머리 '이 장의 결론'·'상태')")
    slide_table(C3, "빠른 것은 덜 안전하고 안전한 것은 덜 빠르므로, 일의 성격에 맞춰 저장소 세 가지를 나눠 쓴다",
                ["저장소", "맡는 일", "고른 이유", "장애 순간에 잃을 수 있는 것 (prod 설계)"],
                [["PostgreSQL", "주문, 결제, 회계 장부", "트랜잭션(ACID). 돈은 여기에", "'완료'라고 답한 것은 잃지 않게 설정(동기 복제). 대신 쓰기가 멈출 수 있다"],
                 ["Redis", "재고 숫자, 대기 줄, 조회 캐시", "메모리라 매우 빠름", "마지막 약 1초의 쓰기 (복제 비동기, 디스크 기록 1초 간격)"],
                 ["Kafka", "서비스 사이의 편지(이벤트)", "받는 쪽이 죽어 있어도 보관", "최소 2벌에 기록된 뒤에야 '받았다'고 답하도록 설정"]],
                size=12, bold1=True, label="표 3.1",
                caption="Table 3.1 — 세 저장소의 역할과 약점. 맨 오른쪽 열은 설정 파일에서 읽은 설계 의도이며 장애 실험으로 확인한 값이 아니다.",
                note="edudoc/03-data-layer.md §3.1 (Table 3.1)")
    slide_figure(C3, "PostgreSQL 은 쓰기를 주 한 곳에서만 받고, 대기 한 대 이상이 받았다고 확인해야 커밋을 완료로 답한다",
                 ["3.1"], bullets=["서비스는 이름 두 개(-rw, -ro)만 알면 되고 어느 서버가 주인지 몰라도 된다.", "prod 설계. 점선은 복제다."],
                 note="edudoc/03-data-layer.md §3.2 (Figure 3.1)")
    slide_figure(C3, "주가 죽으면 승격은 사람이 아니라 오퍼레이터가 하고, 30초 안 전환이라는 목표는 아직 측정하지 않았다",
                 ["3.2"], bullets=["30초는 목표이며 MTTR 은 미측정이다."],
                 note="edudoc/03-data-layer.md §3.2 '주가 죽으면' (Figure 3.2)")
    slide_figure(C3, "Redis 는 보초 3명 중 2명 이상이 동의해야 승격하지만, 장애 순간의 마지막 쓰기를 잃을 수 있다",
                 ["3.3"], bullets=["쿼럼 2 는 설정값이다.", "PostgreSQL 과 달리 복제가 비동기라 직전 쓰기가 사라질 수 있다."],
                 note="edudoc/03-data-layer.md §3.3 (Figure 3.3)")

    def fb34():
        slide_table(C3, "과반수 규칙은 보초 한 명의 착각으로 주가 둘이 되는 사고(스플릿 브레인)를 막는다",
                    ["상황", "보초 1명의 판단만 믿으면", "2명 이상 동의가 필요하면"],
                    [["같은 상황", "보초 A 와 주 사이의 네트워크만 끊김(주는 멀쩡)", "같은 상황"],
                     ["판단", "A 혼자 '주가 죽었다' → 다른 서버를 승격", "A: '죽었다' / B·C: '살아 있는데?'"],
                     ["결과", "멀쩡한 주 + 새 주 = 주가 둘, 재고가 양쪽에서 따로 차감", "동의 1명뿐 → 승격하지 않음, 주는 그대로 하나"]],
                    size=13, bold1=True, label="표 (Figure 3.4 대체)",
                    caption="Figure 3.4 (원본은 세로가 너무 길어 이 슬라이드에서 제외) — 한 명의 착각으로 주가 둘이 되는 사고를 과반수 규칙이 막는다. 홀수(3, 5…)로 두는 이유다.",
                    bullets=["단, 고립된 옛 주는 잠깐 쓰기를 받을 수 있다: min-replicas-to-write 는 이 프로젝트에 설정돼 있지 않다 (알려진 한계 3)."],
                    note="edudoc/03-data-layer.md §3.3 '왜 한 명의 판단을 믿지 않는가' (Figure 3.4 대체 표). 알려진 한계: docs/known-limitations.md #3")
    slide_figure(C3, "승격이 없어도 한 명의 판단을 믿지 않는 이유가 있다", ["3.4"], fallback=fb34)
    slide_figure(C3, "Kafka 는 편지를 읽어도 지우지 않고 보관하며, 읽는 팀마다 책갈피(오프셋)를 따로 기억한다",
                 ["3.5"], bullets=["받는 쪽이 죽어 있어도 편지는 기다린다.", "보관 기간은 설정값 7일이다."],
                 note="edudoc/03-data-layer.md §3.4 (Figure 3.5)")
    slide_figure(C3, "순서가 보장되는 범위는 같은 편지함의 같은 칸 하나 안뿐이고, 다른 편지함끼리는 보장이 없다",
                 ["3.6"], bullets=["같은 키(주문 번호)의 편지는 같은 칸에 들어가 그 주문 안에서는 순서가 지켜진다."],
                 note="edudoc/03-data-layer.md §3.4 '편지함의 속' (Figure 3.6)")
    slide_figure(C3, "계속 실패하는 편지는 몇 번 재시도한 뒤 반송함(DLQ)으로 옮겨, 뒤의 편지가 막히지 않게 한다",
                 ["3.7"], bullets=["이 경로는 통합 테스트(AuditPipelineIT)로 실제 확인했다.", "그 과정에서 설정 버그가 드러났다 → 06장 사례 2."],
                 note="edudoc/03-data-layer.md §3.4 '처리에 계속 실패하는 편지' (Figure 3.7)")
    slide_figure(C3, "같은 종류의 복제본을 서로 다른 서버에 두도록 설계했지만, 서버 한 대가 죽을 때의 동작은 미검증이다",
                 ["3.8"], bullets=["서버 한 대가 죽어도 각 저장소가 2벌 남도록 한 설계다(미검증).", "dev 는 워커가 1대라 이 규칙이 적용되지 않는다."],
                 note="edudoc/03-data-layer.md §3.5 (Figure 3.8)")
    slide_table(C3, "실행으로 확인된 것은 재시도→반송함과 중복 수신 처리뿐이고, 승격과 유실 규모는 미측정이다",
                ["항목", "상태", "근거"],
                [["재시도 → 반송함 경로 (Figure 3.7)", "통합 테스트 통과", "gradle-integration-run2-PASSED.log"],
                 ["같은 편지를 두 번 받아도 한 번만 처리", "통합 테스트 통과", "AuditPipelineIT, LedgerPostingIT"],
                 ["설정 파일의 값 (쿼럼 2, 동기 복제, 최소 2벌, 보관 7일, 배치 규칙)", "파일에서 확인", "infra/data-ha/"],
                 ["클러스터에 3벌로 실제 배치됨", f"Phase 1 {P1} (PROGRESS.md)", "-"],
                 ["주를 죽였을 때 자동 승격되는가, 몇 초 걸리는가", "미측정", "-"],
                 ["승격 순간 Redis 가 실제로 무엇을 잃는가", "미측정", "-"]],
                size=12, label="표 (3.7 확인된 것)", col_color={1: ACCENT},
                note="edudoc/03-data-layer.md §3.7. Phase 1 상태는 빌드 시점 PROGRESS.md 표기.")

    # ================================================================== 04
    C4 = "04 트랜잭션 패턴"
    slide_divider(C4, "04 트랜잭션 패턴 — 동시에 몰려도 틀리지 않는 6가지 기법",
                  "초과판매·중복결제·장부 오차는 마법이 아니라, 요청이 지나는 길목마다 사고 하나를 막는 기법 하나를 두어 막는다.",
                  "원리 셋: 원자성 · 멱등성 · 보상/회수/대사 · 이 장의 그림: Figure 4.1 ~ 4.16", "edudoc/04-transaction-patterns.md (장 머리 '이 장의 결론')")
    slide_figure(C4, "주문 요청은 여섯 개의 방어선을 차례로 지나고, 조회 요청은 별도의 길(캐시)로 간다",
                 ["4.1"], bullets=["양 조절 → 중복 차단 → 재고 차감 → 실패 보상 → 편지 보장 → 장부 검산.",
                                  "상자 번호는 절 번호라 요청이 지나는 순서와 조금 다르다."],
                 note="edudoc/04-transaction-patterns.md §4.0 (Figure 4.1)")
    slide_figure(C4, "대기열은 새로 들어오는 사람의 속도를 일정하게 만든다",
                 ["4.2"], bullets=["줄 서기(enter.lua)와 들여보내기(admit.lua)는 각각 Redis 안에서 한 덩어리로 실행된다.",
                                  "50명씩·5분은 설정 기본값이다."],
                 note="edudoc/04-transaction-patterns.md §4.1 (Figure 4.2)")
    slide_figure(C4, "입장권은 게이트웨이가 대기열 서비스에 묻지 않고 같은 비밀 키로 서명을 다시 계산해 혼자 진위를 판단한다",
                 ["4.3"], bullets=["한계: 입장권은 1회용이 아니고, 사용자 식별(userId)은 아직 미인증이다."],
                 note="edudoc/04-transaction-patterns.md §4.1 '입장권은 왜 위조할 수 없는가' (Figure 4.3). 알려진 한계 8.")

    def fb44():
        slide_table(C4, "확인·차감·예약을 Lua 스크립트 한 번에 넣으면 다른 요청이 끼어들 틈이 없다",
                    ["방식", "일어나는 일", "결과"],
                    [["나쁜 방식: 명령을 따로 보냄", "A, B 가 GET 재고 → 둘 다 1 → 둘 다 DECR", "재고 = -1, 표 1장에 구매자 2명"],
                     ["좋은 방식: reserve.lua 한 번", "스크립트 실행 중에는 다른 명령이 끼어들지 못함", "A 는 1(예약 성공), B 는 0(재고 부족)"],
                     ["성립 조건", "Redis 가 응답한 쓰기를 잃지 않는 동안에만", "페일오버 때 마지막 약 1초의 차감이 사라질 수 있다 (알려진 한계 2)"]],
                    size=13, bold1=True, label="표 (Figure 4.4 대체)",
                    caption="Figure 4.4 (§4.2, 원본은 세로가 너무 길어 이 슬라이드에서 제외) — 명령을 따로 보내면 표 1장에 구매자가 2명 생기고, 스크립트 한 번으로 보내면 1명만 성공한다. OS 수업의 임계 구역을 '통째로 한 번에 실행'으로 구현한 것이다.",
                    note="edudoc/04-transaction-patterns.md §4.2 (Figure 4.4 대체 표). 알려진 한계 2: docs/known-limitations.md")
    slide_figure(C4, "확인·차감·예약 기록을 Lua 스크립트 한 번에 넣으면 끼어들 틈이 없다", ["4.4"], fallback=fb44)
    slide_figure(C4, "예약은 확정·해제·만료 셋 중 정확히 하나로만 끝나고, 그 하나만 보장하는 장치가 ZREM 관문이다",
                 ["4.5"], bullets=["ZREM 이 1을 돌려준 쪽만 재고를 바꾸므로 재고가 두 번 복원되지 않는다.",
                                  "측정: 예약 30건에 확정·해제 동시 실행 시 남은 재고 + 판매 수량 = 30 (통합 테스트)."],
                 note="edudoc/04-transaction-patterns.md §4.2 '예약은 잠깐 잡아 두기다' (Figure 4.5), §5.3 InventoryConcurrencyIT")
    slide_figure(C4, "같은 멱등 키의 첫 요청을 가려내는 심판은 애플리케이션이 아니라 DB 의 기본 키 제약이다",
                 ["4.6"], bullets=["고유 번호를 기본 키로 하는 표에 먼저 INSERT 한다. 100개가 동시에 와도 성공은 하나뿐이다."],
                 note="edudoc/04-transaction-patterns.md §4.3 (Figure 4.6)")
    slide_figure(C4, "뒤늦게 온 같은 키의 요청은 세 갈래 중 하나로 끝나고 어느 갈래도 결제를 다시 실행하지 않는다",
                 ["4.7"], bullets=["측정: 같은 멱등 키 20 스레드 동시 주문 → 주문 1건 (OrderIdempotencyIT)."],
                 note="edudoc/04-transaction-patterns.md §4.3 (Figure 4.7), PROGRESS.md §3")
    slide_figure(C4, "편지를 주문과 같은 DB 트랜잭션에 저장하고 릴레이가 적어도 한 번 배달하며, 중복은 받는 쪽이 걸러 낸다",
                 ["4.8", "4.9"], bullets=["두 곳에 따로 쓰면 그 사이에서 죽었을 때 한쪽만 남는다. 순서를 바꿔도 반대 사고가 난다."],
                 note="edudoc/04-transaction-patterns.md §4.4 (Figure 4.8, 4.9)")
    slide_figure(C4, "결제가 실패하면 '결제 실패함' 편지가 재고 서비스로 가서 잡아 둔 재고를 풀어 주는 보상으로 되돌린다",
                 ["4.10"], bullets=["각 단계를 따로 확정하고 실패하면 이미 한 일을 취소한다(Saga). 결제는 시뮬레이션이다.",
                                   "2PC 와 달리 잠금을 쥔 채 기다리지 않는 대신 격리성을 포기한다."],
                 note="edudoc/04-transaction-patterns.md §4.5 (Figure 4.10)")
    slide_figure(C4, "복식부기 원장은 차변과 대변의 합이 1원이라도 다르면 DB 가 커밋을 거부한다",
                 ["4.11"], bullets=["주문 1건 = 분개 1건 + 전표 3줄. 한 번 적은 줄은 고치거나 지울 수 없다.",
                                   "금액은 설명용 예시, 수수료율 3% 는 설정 기본값이다."],
                 note="edudoc/04-transaction-patterns.md §4.6 (Figure 4.11)")
    slide_figure(C4, "장부는 달마다 조각으로 나누고 매일 대사하지만, 대사는 도착하지 않은 편지를 찾지 못한다",
                 ["4.12", "4.13"], bullets=["대사가 비교하는 두 기록은 같은 편지에서 같은 트랜잭션으로 만들어진다 (알려진 한계 1)."],
                 note="edudoc/04-transaction-patterns.md §4.6 (Figure 4.12, 4.13). 알려진 한계 1.")
    slide_figure(C4, "캐시가 비는 순간 뮤텍스로 한 명만 DB 에 보내면 100 요청이 전부 DB 로 몰리는 스탬피드를 막는다",
                 ["4.14"], bullets=["Redis 의 SET NX(없을 때만 설정)로 상호 배제를 구현한다."],
                 note="edudoc/04-transaction-patterns.md §4.7 (Figure 4.14)")
    slide_figure(C4, "XFetch 는 만료 전에 요청 하나가 확률적으로 미리 갱신해 인기 항목이 캐시 없음 상태를 겪지 않게 한다",
                 ["4.15"], bullets=["측정: 캐시에 없는 키를 100 스레드가 동시에 조회해도 DB 읽기 1회 (CacheStampedeIT)."],
                 note="edudoc/04-transaction-patterns.md §4.7 'XFetch' (Figure 4.15), §5.3 CacheStampedeIT")
    slide_figure(C4, "기법들은 '한 동작으로 만들기'와 '두 번 해도 같게 만들기'의 반복이고, 나머지는 어긋난 것을 되돌리는 안전망이다",
                 ["4.16"], bullets=["그래도 각 기법에는 성립 조건이 있고, 조건이 깨지는 곳이 알려진 한계다."],
                 note="edudoc/04-transaction-patterns.md §4.8 (Figure 4.16)")
    slide_table(C4, "면접에서 30초: 각 기법은 막는 사고 하나와 스스로 인정하는 한계 하나로 말한다",
                ["기법", "막는 사고", "스스로 인정하는 한계"],
                [["4.1 대기열 + 입장권", "순간 폭주로 뒤쪽 서비스가 쓰러짐", "입장권이 1회용이 아니고 userId 가 미인증"],
                 ["4.2 Lua 원자 차감", "표 1장을 2명에게 팖", "Redis 페일오버 때 마지막 쓰기 유실, 재고 재구성 절차 없음"],
                 ["4.3 멱등 키", "재전송으로 결제가 두 번 됨", "결제 호출이 최종 트랜잭션보다 먼저라 결제사 멱등성에도 기댐"],
                 ["4.4 Outbox", "주문은 저장됐는데 편지가 안 감", "적어도 한 번 전달이라 중복은 받는 쪽이 걸러야 함"],
                 ["4.5 Saga", "결제 실패했는데 재고가 묶여 있음", "격리성 포기: 중간 상태가 잠깐 보임"],
                 ["4.6 복식부기 원장 + 대사", "장부 금액이 실제와 다름", "대사는 장부 내부만 보고 교차 대사는 없음"],
                 ["4.7 Cache-Aside", "캐시가 비는 순간 DB 로 요청이 쏟아짐", "TTL 만큼 오래된 값을 허용 (재고는 캐시하지 않음)"]],
                size=11.5, bold1=True, label="표 (면접 30초 요약)",
                note="edudoc/04-transaction-patterns.md 머리 Table 4.1 과 각 절 '면접에서 30초로 말하기'. 한계는 docs/known-limitations.md.")

    # ================================================================== 05
    C5 = "05 테스트와 측정"
    slide_divider(C5, "05 테스트와 측정 — '된다'가 아니라 '측정했다'로 말하기",
                  "기법이 맞다는 근거는 설명이 아니라 실행 기록이고, 확인된 범위는 서비스 하나가 저장소가 죽지 않는 동안 동시 요청에 정확하다는 데까지다.",
                  "단위 35/35 · 통합 17/23 → 23/23 · Trivy HIGH 0 / CRITICAL 2 · RPS/TPS/MTTR 미측정",
                  "edudoc/05-testing-and-measurement.md (장 머리 '이 장의 결론'), PROGRESS.md §3")
    slide_figure(C5, "증거는 세 층으로 쌓이고, 단위·통합 두 층은 통과했으며 맨 위 층(클러스터 위 부하·장애 실험)은 하지 않았다",
                 ["5.1"], bullets=["아래층의 통과는 위층의 질문에 답해 주지 않는다.", "초록은 실행해서 통과한 것, 회색 점선은 아직 하지 않은 것이다."],
                 note="edudoc/05-testing-and-measurement.md §5.1 (Figure 5.1)")

    def fb52():
        slide_table(C5, "동시성·설정 버그는 진짜 DB 와 Redis 에 붙여야만 드러나서, 통합 테스트는 일회용 진짜 컨테이너를 쓴다",
                    ["", "단위 테스트 (35건)", "통합 테스트 (23건)"],
                    [["필요한 것", "JDK 만", "JDK + Docker"],
                     ["잡는 버그", "계산 실수, 경계값, 분기 누락", "경쟁 상태, SQL·제약·트리거 동작, 설정 오류"],
                     ["못 잡는 버그", "왼쪽 칸 전부", "여러 서버에 걸친 장애, 성능"]],
                    size=13, bold1=True, label="표 (Figure 5.2 대체)",
                    caption="Figure 5.2 (원본은 세로가 너무 길어 이 슬라이드에서 제외) — 단위 테스트는 외부 시스템 없이 계산만 보고, 통합 테스트는 진짜 DB·Redis·Kafka 에 붙여 본다. 뒤쪽만이 제약·잠금·설정 오류를 드러낸다.",
                    note="edudoc/05-testing-and-measurement.md §5.2 (Figure 5.2 대체 표)")
    slide_figure(C5, "동시성·설정 버그는 진짜 저장소에 붙여야만 드러난다", ["5.2"], fallback=fb52)
    slide_figure(C5, "테스트마다 진짜 저장소를 일회용으로 띄워 버리므로, 진짜 제약을 검사하면서도 테스트끼리 데이터가 섞이지 않는다",
                 ["5.3"], bullets=["Testcontainers: 마이그레이션(표와 제약을 만드는 SQL)을 실행한 뒤 끝나면 통째로 버린다."],
                 note="edudoc/05-testing-and-measurement.md §5.2 'Testcontainers 는 어떻게 동작하는가' (Figure 5.3)")
    slide_figure(C5, "동시성 테스트는 전원을 출발선에 세웠다가 한꺼번에 풀어 경쟁을 일부러 만들고, 결과값이 아니라 불변식을 검사한다",
                 ["5.4"], bullets=["실행 순서는 매번 다르므로 '어떤 순서든 끝났을 때 성립해야 하는 등식'을 단언한다.",
                                  "그림은 재고 테스트(스레드 100개)의 예이고 테스트마다 스레드 수가 다르다."],
                 note="edudoc/05-testing-and-measurement.md §5.3 (Figure 5.4)")
    slide_table(C5, "측정된 불변식은 재고 정확히 40 성공, 멱등 키 20 동시 요청 1건, 원장 100건 대사 차이 0 이다",
                ["테스트 (진짜 컨테이너)", "상황", "측정 결과"],
                [["단위 테스트", "7개 서비스 빌드", "35 / 35 통과"],
                 ["통합 테스트", "1차 실행 → 버그 2개 수정 후", "17 / 23 → 23 / 23"],
                 ["InventoryConcurrencyIT", "100 스레드가 재고 40 을 예약", "정확히 40 성공, 잔여 0"],
                 ["OrderIdempotencyIT", "동일 멱등 키 20 동시 요청", "주문 1건"],
                 ["LedgerPostingIT", "원장 100건 기록 후 대사", "차이 0"],
                 ["Trivy (7개 이미지, 이미지당)", "버전 덮어쓰기 전 → 후", "CRITICAL 4~8 → 2, HIGH 7~11 → 0"]],
                size=12.5, bold1=True, label="표 (5장 실측)",
                caption="출처: PROGRESS.md §3 · docs/evidence/phase2/ — Gate 2 독립 검증은 아직 받지 않았다. 통과는 수학적 증명이 아니라 '이번 실행들에서 불변식이 깨지지 않았다'는 증거다.",
                note="edudoc/05-testing-and-measurement.md §5.3 (테스트별 불변식), §5.4, §5.5. PROGRESS.md §3 대조.")
    slide_figure(C5, "첫 실행은 17/23 이었고, 제품 코드의 버그 2개를 고치고 단언은 그대로 둔 채 두 번째 실행에서 23/23 이 됐다",
                 ["5.5"], side=dict(cols=[1.2, 2.2, 2.2], size=10.5, bold1=True,
                                   rows=[["", "버그 1", "버그 2"],
                                         ["깨진 것", "분개·전표는 한 트랜잭션이라는 전제", "모든 Kafka 발송"],
                                         ["잡은 테스트", "LedgerPostingIT", "AuditPipelineIT"],
                                         ["자세히", "06장 사례 1", "06장 사례 2"]]),
                 note="edudoc/05-testing-and-measurement.md §5.4 (Figure 5.5). 증빙: gradle-integration-run1-FAILED.log → run2-PASSED.log")
    slide_figure(C5, "Trivy 는 코드를 분석하지 않고 어떤 버전이 들어 있는지를 공개된 취약점 목록과 대조한다",
                 ["5.6"], bullets=["내가 쓰지 않은 라이브러리와 OS 패키지의 문제까지 찾는다.",
                                  "버전을 올릴 때마다 단위 35 + 통합 23 을 다시 돌려 통과를 확인했다."],
                 note="edudoc/05-testing-and-measurement.md §5.5 (Figure 5.6)")
    slide_figure(C5, "고칠 수 없는 취약점 앞에서 숫자만 0 으로 만들지 않고 그대로 기록했다 (CRITICAL 2건 잔여)",
                 ["5.7"], side=dict(cols=[0.8, 1.9, 1.0, 1.0], size=10, bold1=True,
                                   rows=[["스캔", "바꾼 것", "CRIT.", "HIGH"],
                                         ["1차", "원본 그대로", "4~8", "7~11"],
                                         ["2차", "Tomcat·Netty·BouncyCastle", "2", "5~9"],
                                         ["3차", "Jackson·PG 드라이버·snappy·lz4", "2", "0"]]),
                 note="edudoc/05-testing-and-measurement.md §5.5 '세 번의 스캔', '남은 2건' (Figure 5.7). 잔여: Spring Framework 6.2.19 (수정 버전 7.0.9 뿐), PROGRESS.md §3")
    slide_figure(C5, "지금 가진 증거는 서비스 하나의 정확성까지이고, 성능·복원력·전체 경로에 관한 숫자는 하나도 없다",
                 ["5.8"], bullets=["RPS/TPS, MTTR, 클러스터 위 전체 흐름, 장애 중 정확성은 모두 미측정이다."],
                 note="edudoc/05-testing-and-measurement.md §5.6 (Figure 5.8)")

    # ================================================================== 06
    C6 = "06 트러블슈팅"
    slide_divider(C6, "06 트러블슈팅 사례 — 실제로 터진 11가지",
                  "돌려 보지 않은 코드는 아직 동작하는 코드가 아니며, 11건 모두 처음 실제로 실행했을 때 한 겹씩 드러났다.",
                  "상태: 해결 8 · 우회 1(사례 6) · 부분 해결 1(사례 7) · 확인 진행 중 1(사례 8)",
                  "edudoc/06-troubleshooting-cases.md (장 머리 '이 장의 결론'), docs/troubleshooting/README.md")
    slide_figure(C6, "문제는 애플리케이션 버그, 인프라 구축 중 한 겹씩 드러난 문제, 설계 문서와 현실의 차이 세 무리로 나뉜다",
                 ["6.0"], bullets=["인프라 다섯 건은 스크립트를 다시 돌릴 때마다 앞 문제가 가리던 다음 문제가 나온 것이다 (up-run1 ~ up-run6).",
                                  "다음 장부터 사례마다 증상 → 원인 → 해결 → 교훈 순서로 본다."],
                 note="edudoc/06-troubleshooting-cases.md §6.0 (Figure 6.0)")

    case_slide(C6, 1, "장부 쓰기가 읽기 전용 연결 풀에서 실행되어, 트랜잭션 밖에서 문장마다 커밋됐다 (사례 1)", "TS-001", "해결",
               [["증상", "LedgerPostingIT 7건 중 5건 실패. 오류: journal … is not balanced … lines=0"],
                ["원인", "읽기용 readJdbcTemplate 를 직접 정의하자 Spring Boot 자동 구성이 기본(쓰기용) 템플릿 생성을 조용히 건너뜀"],
                ["해결", "쓰기용 JdbcTemplate 을 @Primary 로 명시 선언 (DataSourceConfig.java)"],
                ["교훈", "오류 메시지의 숫자(lines=0)를 읽는다. '자동으로 해 준다'는 언제 안 해 주는지를 모르면 조용히 빠진다"]],
               "edudoc/06-troubleshooting-cases.md §6.1 (사례 1, TS-001). 증빙: gradle-integration-run1-FAILED.log → run2-PASSED.log", "6.1")
    case_slide(C6, 2, "공통 설정의 숫자 두 개가 Kafka 규칙을 어겨 모든 서비스의 발송기 생성이 실패했다 (사례 2)", "TS-002", "해결",
               [["증상", "AuditPipelineIT 반송함 테스트 실패(60초 대기해도 편지 없음). 'Failed to construct kafka producer' 반복 (59회는 당시 관찰값, 원본 리포트가 덮어써져 근거 추적 불가)"],
                ["원인", "delivery.timeout.ms ≥ linger.ms + request.timeout.ms 규칙을 기본값이 깨뜨려 발송기 생성 자체가 실패. 다른 22건은 릴레이를 꺼 두어 드러나지 않음"],
                ["해결", "request.timeout.ms: 10000 추가 (platform-common.yml)"],
                ["교훈", "설정도 코드다. 컴파일러가 검사해 주지 않으므로 실행해 봐야만 틀린 줄 안다"]],
               "edudoc/06-troubleshooting-cases.md §6.2 (사례 2, TS-002)", "6.2")
    case_slide(C6, 3, "설정 디렉터리가 없어 구축이 멈췄고, 더 큰 문제는 실패했는데 성공으로 보였다는 점이다 (사례 3)", "TS-003", "해결",
               [["증상", "Destination directory /etc/containerd does not exist (VM 3대 모두)"],
                ["원인", "'패키지를 설치하면 설정 디렉터리가 생긴다'는 암묵적 가정. Ubuntu 24.04 apt containerd 는 만들지 않음"],
                ["해결", "설정 파일을 쓰기 전에 디렉터리 생성 작업 추가"],
                ["교훈", "필요한 전제를 스스로 선언한다. 실패했는데 성공으로 보이는 것이 실패보다 나쁘다"]],
               "edudoc/06-troubleshooting-cases.md §6.3 (사례 3, TS-003). 증빙: docs/evidence/phase0/up-run1-FAILED.log", "6.3")
    case_slide(C6, 4, "문서는 VM 네트워크가 192.168.64 라고 가정했지만 이 맥북에서는 192.168.67 이었다 (사례 4)", "TS-004", "해결",
               [["증상", "VM IP 가 192.168.67.27~35 로 할당. 맥북 ifconfig: bridge103 inet 192.168.67.1"],
                ["원인", "macOS VM 공유 네트워크 대역은 고정이 아니다. 문서를 쓴 Linux 환경에서는 확인할 수 없는 값이었다"],
                ["해결", "설정과 설계 문서의 192.168.64.x 를 67.x 로 일괄 변경, '호스트마다 확인' 주의 추가"],
                ["교훈", "환경에 따라 달라지는 값은 상수로 박지 않는다. 중간 결과를 가정과 대조한다"]],
               "edudoc/06-troubleshooting-cases.md §6.4 (사례 4, TS-004)", "6.4")
    case_slide(C6, 5, "'다시 돌리면 된다'가 깨졌다: 실패한 1차 실행이 예약만 해 둔 작업이 2차 실행에서 사라졌다 (사례 5)", "TS-005", "해결",
               [["증상", "kubeadm init 사전 점검 실패: /proc/sys/net/ipv4/ip_forward contents are not set to 1"],
                ["원인", "Ansible 핸들러는 '변경을 감지한 실행' 안에서만 기억된다. 1차가 중간에 죽자 2차는 변경을 감지하지 못함 (SSH 비밀번호 차단도 미적용)"],
                ["해결", "공통 역할에서 핸들러를 없애고 매번 실행되는 일반 작업으로 변경"],
                ["교훈", "멱등성은 '어디서 실패했든 다시 돌리면 올바른 상태로 수렴'까지 요구해야 한다"]],
               "edudoc/06-troubleshooting-cases.md §6.5 (사례 5, TS-005). 증빙: up-run2.log", "6.5")
    case_slide(C6, 6, "VM 안의 DNS 실패는 상위 DNS 고정으로 우회했고, 패킷 수준의 원인은 확인하지 못했다 (사례 6)", "TS-006", "우회 (원인 미확인)",
               [["증상", "Temporary failure in name resolution (pkgs.k8s.io, CNAME 으로 이어지는 이름)"],
                ["원인", "VM 네트워크가 중계한 DNS 응답을 systemd-resolved 가 거부. 왜 거부하는지는 미확인"],
                ["해결", "(우회) 구축 스크립트 맨 앞에서 VM 의 상위 DNS 를 1.1.1.1, 8.8.8.8 로 고정"],
                ["교훈", "되는 경우와 안 되는 경우를 나란히 놓는다. 모르는 것은 모른다고 적는다 (DNSSEC 가설은 꺼 보니 아니었다)"]],
               "edudoc/06-troubleshooting-cases.md §6.6 (사례 6, TS-006). 증빙: up-run3.log", "6.6")
    case_slide(C6, 7, "최신 Spring Boot 인데도 취약점이 나왔고, 버전을 덮어써 CRITICAL 2 / HIGH 0 까지 줄였지만 2건은 못 고쳤다 (사례 7)", "TS-007", "부분 해결",
               [["증상", "7개 이미지 전부 CRITICAL 4~8 / HIGH 7~11 (Tomcat, Netty, BouncyCastle, Spring 자체)"],
                ["원인", "BOM 이 만들어진 뒤 발견된 취약점은 목록에 없다. 최신 Spring Boot 가 모든 라이브러리가 최신이라는 뜻은 아니다"],
                ["해결", "라이브러리 7종 버전을 덮어씀 → CRITICAL 2 / HIGH 0, 단위 35 + 통합 23 재통과. 잔여 2건은 Spring Framework 6.2.19 (수정 버전 7.0.9 뿐)"],
                ["교훈", "스캔은 계속 한다. 테스트가 있어야 업그레이드한다. 고칠 수 없는 것은 없다고 적는다"]],
               "edudoc/06-troubleshooting-cases.md §6.7 (사례 7, TS-007). 증빙: docs/evidence/phase2/trivy-run1-before → trivy-run2-partial → trivy", "6.7")
    case_slide(C6, 8, "설정이 가리키는 registry.local:5000 에는 DNS 도 서비스도 없었고, 레지스트리를 띄워 빈칸을 채웠다 (사례 8)", "TS-008",
               "교재: 확인 진행 중 (PROGRESS.md 는 해결로 표기)",
               [["증상", "오류가 아니라 설계 공백: 설정이 참조하는 주소에 DNS 도 응답 서비스도 없음"],
                ["원인", "이미지 주소 기본값만 적고 '지금 어디에 두는가'가 정해지지 않은 채 남음"],
                ["해결", "레지스트리를 platform 클러스터에 띄우고 주소를 노드 IP + 고정 포트(30500)로 확정. 떠 있음·HTTP 200 은 확인, 이미지 올리기·내려받기는 교재 작성 시점에 진행 중"],
                ["교훈", "문서에 적힌 모든 주소에는 주인이 있어야 한다. '나중에'는 목록으로 남긴다"]],
               "edudoc/06-troubleshooting-cases.md §6.8 (사례 8, TS-008). 상태 불일치: 교재 '확인 진행 중' vs PROGRESS.md·docs/troubleshooting/README.md '해결(platform 레지스트리)'", "6.8")
    case_slide(C6, 9, "VM 공유 네트워크가 VM 끼리의 통신을 막아 워커가 두뇌에 합류하지 못했다 (사례 9)", "TS-009", "해결 (남은 위험은 사례 11 로 현실이 됨)",
               [["증상", "kubeadm join 5분 뒤 실패: dial tcp 192.168.67.27:6443: no route to host"],
                ["원인", "VM 도구의 기본 공유 네트워크가 링크 계층에서 VM 끼리를 격리. 같은 맥북의 다른 프로젝트 스크립트에 이미 옵션이 있었다"],
                ["해결", "VM 간 통신 허용 네트워크 옵션을 기본값으로. 워커에서 ping 과 6443 접속 성공 (up-run4 → up-run5)"],
                ["교훈", "증상이 나타난 층과 원인이 있는 층은 다르다. 해결이 새 위험을 만들 수 있다"]],
               "edudoc/06-troubleshooting-cases.md §6.9 (사례 9, TS-009). 증빙: up-run4.log, up-run5.log", "6.9")
    case_slide(C6, 10, "설치 명령이 끝난 것과 준비가 끝난 것은 다르며, 아직 없는 CRD 를 기다리다 즉시 실패했다 (사례 10)", "TS-010", "해결",
               [["증상", "dev 에서 customresourcedefinitions \"ciliumloadbalancerippools.cilium.io\" not found (platform 은 통과)"],
                ["원인", "설치 도구의 기다림은 파드까지. kubectl wait 는 대상이 없으면 기다리지 않고 즉시 오류"],
                ["해결", "CRD 가 존재할 때까지 5초 간격(최대 300초) 확인한 뒤 기다리기 (04-cilium.sh)"],
                ["교훈", "'끝났다'는 무엇이 끝났는지를 물어야 한다. 타이밍에 기댄 코드는 환경이 빨라지면 깨진다"]],
               "edudoc/06-troubleshooting-cases.md §6.10 (사례 10, TS-010). 증빙: up-run5.log → up-run6.log (9개 노드 Ready)", "6.10")
    case_slide(C6, 11, "외부용 고정 IP 는 배정만 되고 닿지 않았지만, 같은 서비스를 노드 IP + NodePort 로 부르면 닿았다 (사례 11)", "TS-011", "해결 (NodePort 로 전환)",
               [["증상", "EXTERNAL-IP 192.168.67.201 은 정상 표시인데 맥북에서 시간 초과, ARP 표에는 incomplete"],
                ["원인", "가상 IP 는 노드가 ARP 로 대신 대답해야 하는데, 사례 9 의 네트워크 방식이 자기 것이 아닌 주소의 패킷을 걸러 냄"],
                ["해결", "클러스터 사이 접점을 '노드 IP + 고정 포트'(저장소 30500 등)로 전환"],
                ["교훈", "'배정됐다'와 '닿는다'는 다르다. 고친 것이 다음 문제를 만든다"]],
               "edudoc/06-troubleshooting-cases.md §6.11 (사례 11, TS-011). 증빙: docs/evidence/phase0/lb-vip-vs-nodeport.txt", "6.11")

    def fb612():
        slide_table(C6, "원인은 세 갈래이고 찾는 방법도 세 가지이며, 11건 모두 읽어서가 아니라 실행해서 찾았다",
                    ["", "내용", "사례"],
                    [["원인의 세 갈래", "암묵적 가정('있겠지 / 같겠지 / 됐겠지') · 조용히 빠지는 기본 동작('알아서 해 주겠지') · 남이 만든 부품", "3·4·8·9·10·11 / 1·2·5 / 6·7"],
                     ["좁혀 가는 방법", "메시지를 글자 그대로 읽기 · 되는 경우와 안 되는 경우 대조 · 가정과 중간 결과 대조", "1·2·3 / 6·9·10·11 / 4·8"],
                     ["고친 뒤의 습관", "실패 기록을 지우지 않고 보관 · 모르는 것과 남은 것을 그대로 적기 · 같은 실패가 다시 숨지 못하게 하기", "2·6·7·8·9 / 3·5"]],
                    size=13, bold1=True, label="표 (Figure 6.12 대체)",
                    caption="Figure 6.12 (원본은 세로가 너무 길어 이 슬라이드에서 제외) — 열한 사례는 원인 세 갈래 → 찾는 방법 세 가지 → 고친 뒤의 습관 세 가지로 묶인다. 사고는 달라도 대응은 반복된다.",
                    note="edudoc/06-troubleshooting-cases.md §6.12 (Figure 6.12 대체 표)")
    slide_figure(C6, "열한 사례는 원인 세 갈래로 묶이고 사고는 달라도 대응은 반복된다", ["6.12"], fallback=fb612)

    # ================================================================== 알려진 한계
    CL = "알려진 한계"
    slide_figure(CL, "통합 테스트 23건 바깥에서 코드 대조로 찾은 설계 한계는 발견만 했고 아직 고치지 않았다",
                 ["L.1"], bullets=["테스트는 '저장소 1대, 죽지 않음, 서비스 1개씩'이라는 조건 안에서만 통과했다.",
                                  "한계 11건은 코드 줄을 읽어 확인했을 뿐 재현 실험은 하지 않았다."],
                 note="docs/known-limitations.md (한 줄 결론, Figure L.1)")
    slide_table(CL, "한계 11건은 전부 미수정이며, 심각도는 작성자의 판단이지 측정값이 아니다",
                ["#", "한 줄 요약", "깨질 수 있는 약속", "심각도(판단)"],
                [["1", "대사가 장부 DB 안의 두 표만 비교해 유실된 이벤트를 못 찾는다", "장부 오차 0", "높음"],
                 ["2", "Redis 페일오버 시 응답한 재고 차감이 사라질 수 있고 재구성 절차가 없다", "초과판매 0", "높음"],
                 ["3", "min-replicas-to-write 가 없어 고립된 옛 주가 쓰기를 받는다", "초과판매 0", "중간"],
                 ["4", "결제·확정 후 저장 전에 죽은 주문을 정리하는 장치가 없다", "중복결제 0, 주문 누락", "높음"],
                 ["5", "확정 응답이 유실되면 환불됐지만 좌석은 팔린 상태로 남는다", "재고 정합성", "중간"],
                 ["6", "서로 다른 토픽 사이의 이벤트 순서는 보장되지 않는다", "수신 측 가정", "낮음~중간"],
                 ["7", "재시도→DLQ 경로는 3개 토픽뿐, 나머지 2개는 설정이 빠지면 조용히 버린다", "감사 기록 완전성", "낮음~중간"],
                 ["8", "입장 토큰은 1회용이 아니고 입장 자격이 6시간 유지, userId 미인증", "대기열 공정성", "중간"],
                 ["9", "컨트롤 플레인이 클러스터당 1대라 죽은 동안 PG 자동 승격이 안 된다", "복구 시간 목표", "중간"],
                 ["10", "모의 결제기의 멱등성 근거가 프로세스 메모리 맵, 환불은 빈 함수", "중복결제 0 (검증 불가)", "높음(운영 전 필수)"],
                 ["11", "Spring Framework 6.2.19 의 CRITICAL CVE 가 이미지당 2건 남아 있다", "CRITICAL 0", "높음"]],
                size=10.5, label="표 (알려진 한계 11건)", col_color={3: GRAY},
                note="docs/known-limitations.md 요약표. 전부 2026-12-04 edudoc 검토(SRE 페르소나)가 코드와 대조해 찾았고 수정하지 않았다.")

    # ================================================================== 페르소나 검토
    CR = "페르소나 검토"
    slide_figure(CR, "세 페르소나가 지적 61건을 냈고 53건을 반영, 8건을 부분 반영했으며 미반영은 0건이다",
                 ["R.1"],
                 side=dict(cols=[2.0, 0.7, 0.7, 0.7, 0.7], size=10, bold1=True,
                           rows=[["페르소나", "지적", "반영", "부분", "미반영"],
                                 ["학부 4학년", "20", "19", "1", "0"],
                                 ["교육·기술문서 교수", "20", "14", "6", "0"],
                                 ["SRE 10년차", "21", "20", "1", "0"],
                                 ["합계", "61", "53", "8", "0"]]),
                 note="edudoc/REVIEW.md §2 (숫자로 본 결과), Figure R.1. 가장 큰 변화는 문체가 아니라 내용의 정정(결론 문장 자체가 바뀜).")

    # ================================================================== 기술 스택 (공식 아이콘)
    s = new_slide("기술 스택")
    title(s, "이 플랫폼은 장비·컨테이너·데이터·애플리케이션·검증 다섯 계층의 오픈소스 부품으로 이루어진다")
    layers = [
        ("장비·가상화", [("tart", "Tart"), ("ubuntu", "Ubuntu")]),
        ("컨테이너·클러스터", [("docker", "Docker"), ("containerd", "containerd"), ("kubernetes", "Kubernetes"),
                          ("cilium", "Cilium"), ("ansible", "Ansible")]),
        ("데이터·메시징", [("postgresql", "PostgreSQL"), ("cloudnativepg", "CloudNativePG"), ("redis", "Redis"),
                        ("apache-kafka", "Apache Kafka")]),
        ("애플리케이션", [("eclipse-temurin", "Java (Eclipse Temurin)"), ("gradle", "Gradle"), (None, "Spring Boot")]),
        ("검증·보안", [("testcontainers", "Testcontainers"), ("trivy", "Trivy")]),
    ]
    row_h, top = 0.82, BODY_TOP + 0.02
    used = []
    ICON = 0.5
    for li, (lname, items) in enumerate(layers):
        y = top + li * row_h
        add_text(s, MX, y + 0.13, 2.0, 0.4, lname, size=13, bold=True, color=ACCENT, what="layer")
        ln = s.shapes.add_textbox(Inches(MX), Inches(y + row_h - 0.06), Inches(CW), Inches(0.01))
        ln.fill.solid()
        ln.fill.fore_color.rgb = BORDER
        ln.line.fill.background()
        for ii, (key, label) in enumerate(items):
            cx = MX + 2.4 + ii * 1.95
            if key:
                path = os.path.join(ICONS, key + ".png")
                with Image.open(path) as im:
                    iw, ih = im.size
                sc = ICON / max(iw, ih)
                w, h = iw * sc, ih * sc
                s.shapes.add_picture(path, Inches(cx + (0.6 - w) / 2), Inches(y + (0.55 - h) / 2 + 0.03), Inches(w), Inches(h))
                used.append(key)
                add_text(s, cx + 0.7, y + 0.04, 1.2, 0.76, label, size=10.5, what="icon-label")
            else:
                add_text(s, cx, y + 0.1, 1.9, 0.58, label + " (텍스트 표기)", size=10.5, color=GRAY, what="icon-label")
    nt = "각 로고는 해당 소유자의 상표이며 식별 목적으로만 사용 · 출처: docs/assets/icons/SOURCES.md"
    nt2 = "Redis is a registered trademark of Redis Ltd. Any rights therein are reserved to Redis Ltd. · Spring Boot 로고는 사용 범위가 Broadcom 으로 제한되어 텍스트로 표기"
    add_text(s, MX, 6.0, CW, 0.75, [nt, nt2], size=9, color=GRAY, space_after=2, what="trademark")
    footer(s)
    notes(s, "아이콘은 docs/assets/icons/*.png 원본 그대로(종횡비 유지, 재채색·자르기·회전 없음). 출처와 상표 고지: docs/assets/icons/SOURCES.md. "
             "교재(edudoc)에서 다루는 기술만 계층별로 배치했다.")
    LOG.append((len(prs.slides), "기술 스택", "이 플랫폼은 장비·컨테이너·데이터·애플리케이션·검증 다섯 계층의 오픈소스 부품으로 이루어진다", "공식 아이콘 " + str(len(used)) + "개"))
    ICONS_USED.append((len(prs.slides), used))

    # ================================================================== 마무리
    CE = "마무리"
    want = ["검색/조회 처리량 (Read)", "Cache Hit Ratio", "선착순 주문/결제 (Write)",
            "클러스터 E2E 초과판매 / 중복결제 / 원장 오차", "CNPG Primary Failover MTTR"]
    rows = []
    for w_ in want:
        if w_ not in UNMEASURED:
            raise BuildError(f"PROGRESS.md §3 에서 미측정 행 '{w_}' 를 찾지 못함 (측정이 끝났다면 이 슬라이드를 갱신해야 한다)")
        rows.append([w_, UNMEASURED[w_], "미측정"])
    rows.append(["Redis 주 교체 중 초과판매 0 유지 (알려진 한계 2·3)", "0 (설계 목표)", "미측정"])
    s = slide_table(CE, "다음에 측정할 것은 처리량·복구 시간·장애 중 정확성이며, 지금은 모두 미측정이다",
                    ["측정 항목", "목표치 (PROGRESS.md)", "현재"],
                    rows, size=12.5, bold1=True, label="표 (다음에 측정할 것)", col_color={2: GRAY},
                    bullets=["목표치는 결과가 아니다. 측정하기 전까지 이 칸에 추정치를 쓰지 않는다. 용어는 edudoc/07-glossary.md 에서 찾는다."],
                    note="edudoc/05-testing-and-measurement.md §5.6, PROGRESS.md §3 (미측정 행). 관측·정책 차단·카나리 롤백은 edudoc 범위 밖이라 생략.")
    add_text(s, MX, FOOT_Y - 0.5, CW - 1.5, 0.45,
             "각 로고는 해당 소유자의 상표이며 식별 목적으로만 사용 · 출처: docs/assets/icons/SOURCES.md · Redis is a registered trademark of Redis Ltd. Any rights therein are reserved to Redis Ltd.",
             size=8, color=GRAY, what="last-trademark")


# ----------------------------------------------------------------------------
def verify(path):
    """저장된 pptx 를 다시 열어 경계·종횡비·글꼴을 재검사한다."""
    p = Presentation(path)
    errs = []
    W, H = p.slide_width, p.slide_height
    for i, sl in enumerate(p.slides, 1):
        for sh in sl.shapes:
            if sh.left < 0 or sh.top < 0 or sh.left + sh.width > W + 10 or sh.top + sh.height > H + 10:
                errs.append(f"슬라이드 {i}: 도형이 경계 밖 {sh.shape_type} {sh.name}")
            if sh.shape_type == 13:  # picture
                with Image.open(io.BytesIO(sh.image.blob)) as im:
                    r0 = im.size[0] / im.size[1]
                r1 = sh.width / sh.height
                if abs(r0 - r1) / r0 > 0.01:
                    errs.append(f"슬라이드 {i}: 그림 종횡비 변형 {r0:.3f} vs {r1:.3f}")
                if sh.crop_left or sh.crop_right or sh.crop_top or sh.crop_bottom or sh.rotation:
                    errs.append(f"슬라이드 {i}: 그림에 자르기/회전")
            if sh.has_text_frame:
                for para in sh.text_frame.paragraphs:
                    for r in para.runs:
                        if r.font.name not in (FONT, MONO):
                            errs.append(f"슬라이드 {i}: 허용되지 않은 글꼴 {r.font.name}")
        if not sl.has_notes_slide or not sl.notes_slide.notes_text_frame.text.strip():
            errs.append(f"슬라이드 {i}: 발표자 노트 없음")
    return errs


def write_readme(n_slides, n_rendered, n_figs_total):
    placed = set(USED_FIGS)
    lines = []
    A = lines.append
    A("# edudoc 발표 덱 (Google Slides 호환 .pptx)\n")
    A("> 이 폴더는 `edudoc/`(README + 01~07장 + REVIEW)를 16:9 발표 덱으로 만든 산출물이다. "
      "슬라이드 제목은 주제어가 아니라 **결론 문장**이고, 본문은 교재의 Mermaid 그림 1개가 주인공이다. 이 README 의 구성표는 `build_deck.py` 가 만든다.\n")
    A("## 파일\n")
    A("| 파일 | 설명 |\n|---|---|")
    A("| `build_deck.py` | 재실행 가능한 생성 스크립트 (python-pptx) |")
    A("| `figures/*.png` | 교재 Mermaid 블록을 `mmdc -b white -s 3` 으로 렌더한 그림 |")
    A("| `DEVOPS_edudoc.pptx` | 16:9(13.333×7.5in) 덱 |\n")
    A("## 빌드 방법\n")
    A("```bash")
    A("# 사전 조건: python-pptx 1.0.2 + Pillow, mmdc(/opt/homebrew/bin/mmdc)")
    A("/opt/anaconda3/bin/python3 edudoc/slides/build_deck.py             # 그림이 있으면 재사용")
    A("/opt/anaconda3/bin/python3 edudoc/slides/build_deck.py --rerender  # 그림 전부 다시 렌더")
    A("```\n")
    A("빌드는 (1) `PROGRESS.md` 에 인용할 수치가 실제로 있는지, (2) 텍스트 상자·표·그림이 슬라이드 안에 들어가는지, "
      "(3) 저장 후 재검사(경계, 그림 종횡비, 글꼴, 발표자 노트)를 통과해야 끝난다. 하나라도 어기면 `BuildError` 로 실패한다. "
      "Phase 1 상태와 '다음에 측정할 것' 표는 빌드 시점의 `PROGRESS.md` 에서 읽어 온다(측정이 끝나 미측정 행이 사라지면 빌드가 실패해 갱신을 강제한다).\n")
    A("## Google Slides 로 여는 법\n")
    A("1. 이 `DEVOPS_edudoc.pptx` 를 Google Drive 에 업로드한다.")
    A("2. 파일을 우클릭 → **연결 앱 → Google 프레젠테이션** (또는 파일을 열고 상단 **Google Slides 로 열기**).")
    A("3. 변환이 끝나면 새 Slides 문서가 생긴다. 필요하면 **파일 → Google Slides 로 저장**.\n")
    A("## 슬라이드 구성표\n")
    A(f"총 **{n_slides}장**. Figure 번호가 붙은 Mermaid 블록 {n_figs_total}개를 모두 `figures/` 에 렌더했고(이번 실행에서 새로 렌더한 것 {n_rendered}개), 덱에서 사용한 그림은 {len(placed)}개, 제외한 그림은 {len(EXCLUDED)}개다.\n")
    A("| # | 장 | 제목(결론 문장) | 주인공 |\n|---|---|---|---|")
    for n, ch, t, lab in LOG:
        A(f"| {n} | {ch} | {t.replace('|', '/')} | {lab} |")
    A("")
    A("## 제외한 그림\n")
    A("세로가 길어 16:9 슬라이드에 맞추면 그림 속 글자가 7.5pt 아래로 줄어드는 그림은 넣지 않고, 같은 슬라이드를 교재 표·핵심 문장으로 대체했다 "
      "(그림 속 16px 글자 기준 `in/px >= 0.00208` 을 통과해야 배치). 원본 Mermaid 는 고치지 않았다.\n")
    A("| 그림 | 이유 |\n|---|---|")
    for n, why in EXCLUDED:
        A(f"| Figure {n} | {why} |")
    A("")
    A("07장(용어집)의 Mermaid 블록 1개는 Figure 번호가 없고 용어집이라 슬라이드 대상에서 뺐다. `edudoc/` 밖에서 가져온 그림은 Figure L.1(`docs/known-limitations.md`) 한 개뿐이다.\n")
    A("## 아이콘\n")
    A("`docs/assets/icons/` 의 공식 PNG 만 사용했다. 색·비율 변형, 자르기, 회전 없음(종횡비를 원본 그대로 계산해 배치하고 저장 후 재검사). 출처·고지는 `docs/assets/icons/SOURCES.md`.\n")
    for n, used in ICONS_USED:
        A(f"- 슬라이드 {n} (기술 스택): " + ", ".join(f"`{u}.png`" for u in used))
    A("- 상표 고지 한 줄: 기술 스택 슬라이드와 마지막 슬라이드(Redis 고지 문구 포함)")
    A("- **Spring Boot 는 텍스트 라벨**: SOURCES.md 에 \"Use of any Spring Marks logo is reserved solely for use by Broadcom\" 이라 적혀 있어 로고를 넣지 않았다. "
      "Apache Kafka(ASF 서면 승인 요구)·PostgreSQL(변형·타 로고와 병치 금지)·Docker(여백 규정)는 SOURCES.md 가 제약을 적어 둔 항목이다. 이 덱에서는 식별 목적으로 넣었으므로 공개 배포 전 소유자 판단이 필요하다.\n")
    A("## 시각 검증\n")
    A("- `soffice`(LibreOffice)·Keynote 등 pptx 렌더러가 이 환경에 없고 새 패키지를 설치하지 않는 조건이라 **실제 Slides/PowerPoint 렌더로는 확인하지 못했다.**")
    A("- 대신 스크립트의 추정 높이 검사(오버플로 0건)와, 저장된 pptx 를 PIL 로 다시 그려 본 **자체 미리보기**(도형 위치·글줄바꿈을 흉내 낸 것, 실제 렌더 아님)로 일부 슬라이드를 눈으로 확인했다.")
    A("- 따라서 Google Slides 변환 후 글줄바꿈이 한두 줄 달라질 수 있다. 업로드 직후 몇 장을 눈으로 훑어 보기를 권한다.\n")
    A("## 알려진 호환성 주의점\n")
    A("- **글꼴**: 한글 `Noto Sans KR`, 코드 `Roboto Mono` 를 모든 run 에 latin/east-asian/complex-script 로 지정했다. 둘 다 Google Slides 기본 제공 글꼴이다. "
      "pptx 에 글꼴을 내장하지 않았으므로 PowerPoint 에서 열면 시스템에 없을 때 대체 글꼴로 보인다.")
    A("- 줄 간격은 고정 pt(`spcPts`)로 지정했다. Slides 가 글꼴 고유 줄 높이를 쓰면 몇 줄이 약간 더 높아질 수 있다.")
    A("- 표는 네이티브 표이며 표 스타일 ID 를 쓰지 않고 셀마다 채우기·테두리를 직접 지정했다. 행 높이는 추정값이라 Slides 가 글줄 수에 맞춰 늘릴 수 있다.")
    A("- 불릿은 `buChar` 단락 속성이다. 그림은 PNG, 그림자·그룹·SmartArt·애니메이션·내장 글꼴은 쓰지 않았다. 제목 아래 강조 선과 장 구분의 선은 얇은 채움 텍스트 상자다.")
    A("- Mermaid 그림 속 글자는 이미지라 글꼴 대체의 영향을 받지 않는다. 대신 Slides 안에서 편집할 수 없다.")
    A("- 발표자 노트에 교재의 해당 절 경로를 적었다. Slides 변환 시 노트가 유지되는지는 변환 후 확인이 필요하다.\n")
    A("## 교재·PROGRESS 와 덱 사이에서 발견한 불일치\n")
    A("| 항목 | 교재(edudoc) | PROGRESS.md / 다른 문서 | 덱의 처리 |\n|---|---|---|---|")
    A("| 구축 중 막힌 횟수 | 02장 2.6: 8건(사례 3·4·5·6·8·9·10·11) | Phase 0 비고: 7건(TS-003~006, 009~011, TS-008 제외) | 02장 표는 교재 값을 쓰고 노트에 차이를 적음 |")
    A("| 사례 8(TS-008) 상태 | 6장: '확인 진행 중' | PROGRESS §4·docs/troubleshooting/README.md: '해결' | 사례 8 슬라이드에 둘 다 표기 |")
    A("| 06장 상태 집계 | 해결 8·우회 1·부분 1·확인 진행 중 1 | TS-008 이 해결이면 해결 9 | 교재 집계를 표시하고 위 불일치를 병기 |")
    A("| Figure 개수 | REVIEW.md: 개정 후 57개(Mermaid 57블록) | 01~06장·README 54+1, 07장 등 포함 여부는 이 덱에서 추가로 세지 않음 | 덱은 01~06·README·REVIEW·known-limitations 의 Figure 번호가 붙은 블록만 사용 |")
    A("")
    with open(os.path.join(OUT, "README.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


def main():
    force = "--rerender" in sys.argv
    n_rendered = render_figures(force)
    build()
    if PROBLEMS:
        raise BuildError("오버플로/레이아웃 문제 %d건:\n" % len(PROBLEMS) + "\n".join(PROBLEMS))
    path = os.path.join(OUT, "DEVOPS_edudoc.pptx")
    prs.save(path)
    errs = verify(path)
    if errs:
        raise BuildError("저장 후 검사 실패:\n" + "\n".join(errs))
    write_readme(len(prs.slides), n_rendered, len(FIGS))
    print(f"OK: {len(prs.slides)} slides, figures rendered/available={len(FIGS)}, excluded={len(EXCLUDED)} -> {path}")
    for n, why in EXCLUDED:
        print("  excluded Figure", n, "-", why)


if __name__ == "__main__":
    main()
