#!/usr/bin/env python3
"""edudoc 발표 덱 생성기 (재실행 가능).

    /opt/anaconda3/bin/python3 edudoc/slides/build_deck.py            # 그림은 있으면 재사용
    /opt/anaconda3/bin/python3 edudoc/slides/build_deck.py --rerender # 그림 전부 다시 렌더

입력(읽기 전용): edudoc/*.md, edudoc/REVIEW.md, docs/known-limitations.md, 측정 원본(EVIDENCE),
                 docs/assets/icons/*.png
출력: edudoc/slides/{figures/*.png, DEVOPS_edudoc.pptx, README.md}

오버플로 검사: 텍스트 상자·표·그림 배치를 만들 때마다 추정 높이를 계산해 상자를 넘으면
BuildError 로 빌드를 중단한다. 저장 후에는 pptx 를 다시 열어 모든 도형이 슬라이드 안에
있는지, 그림 종횡비가 원본과 같은지 재검사한다.
"""
import io
import json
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

# 그림 속 16px 글자는 렌더 배율 3 에서 48px 이다. 48px 이 7.5pt(= 7.5/72 in) 이상이 되는 최소 배율.
# 이 계산은 mmdc 가 그림을 줄이지 않을 때만 맞다. 그래서 render_figures 가 넓은 폭(-w)을 준다.
FIG_FONT_PX = 48
MIN_FIG_PT = 7.5
MAX_FIG_PT = 17.0             # 작은 그림을 지나치게 부풀리지 않는다
MIN_IN_PER_PX = MIN_FIG_PT / 72 / FIG_FONT_PX
MMDC_WIDTH = 6000             # 가장 넓은 그림보다 넓은 화면 폭(px)
CAP_PT = 11                   # 그림 설명 글자 크기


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


def require(path, needles):
    src = read(os.path.join(ROOT, path))
    for n in needles:
        if n not in src:
            raise BuildError(f"{path} 에서 '{n}' 를 찾지 못함 - 인용하려던 수치가 원본에 없다")


# 인용할 실측값이 측정 원본에 실제로 있는지 빌드 때마다 확인한다.
# PROGRESS.md 같은 요약 문서는 문구가 자주 바뀌므로 원본 증빙 파일만 본다.
EVIDENCE = {
    "docs/evidence/gate5-20261223/tests.txt": ["[62, 1, 0, 0]", "[110, 3, 0, 0]"],
    "docs/evidence/price-xff-20261222/trivy-0.2.9.txt": ["0.2.9 order-payment-service CRITICAL=0 HIGH=5", "CVE-2026-118028"],
    "docs/evidence/price-xff-20261222/dev-before-0.2.7.txt": ['"amount":0.01', "200=180 429=0"],
    "docs/evidence/price-xff-20261222/dev-after-0.2.9.txt": ["PRICE_MISMATCH", "200=100 429=80"],
    "docs/evidence/price-xff-20261222/prod-after-0.2.9.txt": ["PRICE_MISMATCH", "200=165 429=15"],
    "docs/evidence/gate5-20261223/smoke-prod-after-drills.txt": ["RESULT PASS (prod)"],
    "sre/reports/02-write-0.2.13/README.md": ["192.7 / 238.8"],
    "sre/reports/01-read-spike-edge-cache/README.md": ["13.78%", "189.3 ms", "47.1 ms"],
    "sre/reports/e2-canary-delay-0.2.13/README.md": ["6.4~9.6초"],
    "sre/reports/e3-cnpg-kill-0.2.13/README.md": ["33.1 / 27.7 / 27.0초"],
}
for _p, _n in EVIDENCE.items():
    require(_p, _n)


def tsv_counts(path):
    """배포 중 응답 기록(tsv)에서 (503 수, 전체 수)를 직접 센다."""
    rows = [ln.split() for ln in read(os.path.join(ROOT, path)).splitlines() if ln.strip()]
    return sum(1 for r in rows if r[1] == "503"), len(rows)


DRAIN_BEFORE = tsv_counts("docs/evidence/graceful-drain-20261222/dev-before.tsv")
DRAIN_AFTER = tsv_counts("docs/evidence/graceful-drain-20261222/dev-final-gitops-both.tsv")
DRAIN_PROD = tsv_counts("docs/evidence/graceful-drain-20261222/prod-after-fix-restart.tsv")
if DRAIN_BEFORE != (28, 290) or DRAIN_AFTER != (0, 820) or DRAIN_PROD != (0, 1831):
    raise BuildError(f"배포 중 503 기록이 교재와 다름: {DRAIN_BEFORE}, {DRAIN_AFTER}, {DRAIN_PROD}")

FIG_RE = re.compile(r"```mermaid\n(.*?)```\s*\n+\*\*Figure ([A-Z\d.]+[a-z]?)\*\*( \(§[\d.]+\))? — (.*?)\n", re.S)
FIGS = {}  # num -> dict(src, cap, file)
for fn in ["README.md", "01-big-picture.md", "02-infrastructure.md", "03-data-layer.md",
           "04-transaction-patterns.md", "05-testing-and-measurement.md",
           "06-troubleshooting-cases.md", "REVIEW.md"]:
    for m in FIG_RE.finditer(read(os.path.join(EDU, fn))):
        FIGS[m.group(2)] = dict(src=m.group(1), tag=(m.group(3) or "").strip(), cap=strip_md(m.group(4)), md=fn)
for m in FIG_RE.finditer(read(os.path.join(ROOT, "docs", "known-limitations.md"))):
    FIGS[m.group(2)] = dict(src=m.group(1), tag="", cap=strip_md(m.group(4)), md="../docs/known-limitations.md")


# 글자 크기(16px)는 그대로 두고 상자 사이의 빈 공간만 줄인다.
MERMAID_CONFIG = {
    "sequence": {"actorFontSize": 16, "noteFontSize": 16, "messageFontSize": 16, "actorMargin": 24, "width": 130,
                 "height": 44, "boxMargin": 6, "noteMargin": 8, "messageMargin": 24, "diagramMarginX": 6,
                 "diagramMarginY": 16, "mirrorActors": False},
    "flowchart": {"wrappingWidth": 320, "subGraphTitleMargin": {"top": 4, "bottom": 10}, "nodeSpacing": 24, "rankSpacing": 34, "diagramPadding": 6},
    "state": {"nodeSpacing": 30, "rankSpacing": 36},
}


def render_figures(force):
    os.makedirs(FIG, exist_ok=True)
    todo = []
    for num, f in FIGS.items():
        f["file"] = os.path.join(FIG, "fig" + num.replace(".", "_") + ".png")
        if force or not os.path.exists(f["file"]):
            todo.append(num)
    if force:   # 이름이 바뀐 옛 그림을 남기지 않는다
        keep = {os.path.basename(f["file"]) for f in FIGS.values()}
        for old in os.listdir(FIG):
            if old.endswith(".png") and old not in keep:
                os.remove(os.path.join(FIG, old))
    with tempfile.TemporaryDirectory() as td:
        cfg = os.path.join(td, "mermaid.json")
        with open(cfg, "w", encoding="utf-8") as fh:
            json.dump(MERMAID_CONFIG, fh)
        for num in todo:
            f = FIGS[num]
            mmd = os.path.join(td, num + ".mmd")
            with open(mmd, "w", encoding="utf-8") as fh:
                fh.write(f["src"])
            r = subprocess.run([MMDC, "-i", mmd, "-o", f["file"], "-b", "white", "-s", "3",
                                "-w", str(MMDC_WIDTH), "-c", cfg],
                               capture_output=True, text=True)
            if r.returncode != 0 or not os.path.exists(f["file"]):
                raise BuildError(f"mmdc 렌더 실패 Figure {num}: {r.stderr[-300:]}")
    for f in FIGS.values():
        with Image.open(f["file"]) as im:
            f["px"] = im.size
            # 화면 폭에 딱 맞게 나왔다면 mmdc 가 그림을 줄인 것이고, 글자 크기 검사를 믿을 수 없다.
            if im.size[0] >= (MMDC_WIDTH - 20) * 3:
                raise BuildError(f"{f['file']}: 그림이 화면 폭({MMDC_WIDTH}px)에 맞춰 줄었다. MMDC_WIDTH 를 키운다")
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
              line=1.28, what="table", col_color=None, pady=0.035, dry=False):
    """네이티브 표. col_w 는 비율 리스트. 행 높이는 추정값으로 고정한다."""
    tot = float(sum(col_w))
    cws = [w * c / tot for c in col_w]
    padx = 0.07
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
    if dry:
        return total_h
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


def fit_table(slide, x, y, w, col_w, rows, max_h, min_size, max_size=16.0, max_pady=0.13, **kw):
    """상자에 들어가는 가장 큰 글자 크기를 고르고, 남는 높이는 행 여백으로 나눈다."""
    size = max_size
    while size > min_size and add_table(slide, x, y, w, col_w, rows, size=size, dry=True, **kw) > max_h:
        size -= 0.5
    h0 = add_table(slide, x, y, w, col_w, rows, size=size, dry=True, **kw)
    pady = min(max_pady, 0.035 + max(0.0, max_h - h0) / (2 * len(rows)))
    return add_table(slide, x, y, w, col_w, rows, size=size, max_h=max_h, pady=pady, **kw)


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


def add_caption(slide, nums, size=CAP_PT):
    caps = caption_for(nums)
    h = est_height(caps, size, CW - 0.08, 1.3, 2, False) + 0.1
    top = FOOT_Y - 0.06 - h
    add_text(slide, MX, top, CW, h, caps, size=size, color=GRAY, line=1.3, space_after=2, what="caption")
    return top


def fig_scale(num, box_w, box_h):
    pw, ph = FIGS[num]["px"]
    return min(box_w / pw, box_h / ph, MAX_FIG_PT / 72 / FIG_FONT_PX)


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
    cap_h = est_height(caption_for(nums), CAP_PT, CW - 0.08, 1.3, 2, False) + 0.1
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
            th = est_height(bullets, 14, CW - 0.1, 1.3, 4, True) + 0.1 if bullets else 0
            return fig_scale(n, CW, body_h - th - 0.12)
        # 세로 2개
        th = est_height(bullets, 14, CW - 0.1, 1.3, 4, True) + 0.1 if bullets else 0
        sum_h = sum(FIGS[n]["px"][1] for n in nums)
        max_w = max(FIGS[n]["px"][0] for n in nums)
        avail = body_h - th - 0.12 - 0.15 * (len(nums) - 1)
        return min(CW / max_w, avail / sum_h, MAX_FIG_PT / 72 / FIG_FONT_PX)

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
            EXCLUDED.append((n, f"세로가 길어 16:9 에 맞추면 그림 속 글자가 {sc / MIN_IN_PER_PX * MIN_FIG_PT:.1f}pt 로 줄어 읽을 수 없음"))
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
            fit_table(s, tx, BODY_TOP, tw, side["cols"], side["rows"], body_h, side.get("size", 10.5), max_size=14.0,
                      what="side-table", bold_first_col=side.get("bold1", False))
        else:
            add_text(s, tx, BODY_TOP + 0.1, tw, body_h - 0.2, bullets, size=16, bullet=True, space_after=9,
                     anchor=MSO_ANCHOR.MIDDLE, what="side-text")
        scl_min = scl
    else:
        th = est_height(bullets, 14, CW - 0.1, 1.3, 4, True) + 0.1 if bullets else 0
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
            add_text(s, MX, body_bot - th, CW, th, bullets, size=14, bullet=True, space_after=4, what="below-text")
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
                bold1=False, caption=None, widths=None, tail=0.0):
    cols = widths or auto_widths(header, rows)
    rows = [header] + rows
    s = new_slide(chapter)
    title(s, ttl)
    cap_h = (est_height([caption], CAP_PT, CW - 0.08, 1.3, 2, False) + 0.1) if caption else 0
    bot = FOOT_Y - 0.06 - tail - (cap_h + 0.1 if caption else 0.0)
    th = (est_height(bullets, 14, CW - 0.1, 1.3, 4, True) + 0.15) if bullets else 0
    max_h = bot - BODY_TOP - th - 0.05
    h = fit_table(s, MX, BODY_TOP + 0.05, CW, cols, rows, max_h, size, max_size=max(16.0, size), what="table",
                  col_color=col_color, bold_first_col=bold1)
    if bullets:
        add_text(s, MX, BODY_TOP + 0.05 + h + 0.12, CW, th, bullets, size=14, bullet=True, space_after=4, what="table-text")
    if caption:
        add_text(s, MX, FOOT_Y - 0.06 - cap_h, CW, cap_h, [caption], size=CAP_PT, color=GRAY, space_after=2, what="caption")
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


def case_slide(chapter, num, ttl, tsid, status, rows, note, fig):
    """사례 슬라이드: 그림 + 증상/원인/해결/교훈 표.
    표를 오른쪽에 둘 때와 아래에 둘 때 중 그림 글자가 더 큰 배치를 고른다.
    둘 다 기준 미달이면 그림 한 쪽, 표 한 쪽으로 나눈다."""
    cap_h = est_height(caption_for([fig]), CAP_PT, CW - 0.08, 1.3, 2, False) + 0.1
    body_bot = FOOT_Y - 0.06 - cap_h - 0.12
    body_h = body_bot - BODY_TOP
    stxt = f"{tsid} · 상태: {status}"
    rws = [["단계", "내용"]] + rows
    s = new_slide(chapter)
    title(s, ttl)
    wide_h = add_table(s, MX, 0, CW, [0.8, 11.0], rws, size=12, dry=True, bold_first_col=True)
    fig_below_h = body_h - 0.42 - wide_h - 0.15
    side_sc = fig_scale(fig, 7.4, body_h)
    below_sc = fig_scale(fig, CW, fig_below_h) if fig_below_h > 0.5 else 0
    USED_FIGS.add(fig)
    LOG.append((len(prs.slides), state["chapter"], ttl, "Figure " + fig))
    if max(side_sc, below_sc) < MIN_IN_PER_PX * 8.5 / MIN_FIG_PT:
        place_fig(s, fig, MX, BODY_TOP + 0.42, CW, body_h - 0.42)
        if fig_scale(fig, CW, body_h - 0.42) < MIN_IN_PER_PX:
            raise BuildError(f"Figure {fig} 글자 {MIN_FIG_PT}pt 미만")
        add_text(s, MX, BODY_TOP, CW, 0.4, stxt, size=13, bold=True, color=ACCENT, what="status")
        add_caption(s, [fig])
        footer(s)
        notes(s, note)
        slide_table(chapter, f"사례 {num} 정리: 증상에서 교훈까지", ["단계", "내용"], rows, size=12, bold1=True,
                    widths=[1.0, 11.0], label=f"표 (사례 {num})", note=note)
        return s
    if side_sc >= below_sc:
        place_fig(s, fig, MX, BODY_TOP, 7.4, body_h)
        tx, tw = MX + 7.6, CW - 7.6
        sh_ = est_height([stxt], 13, tw - 0.08, 1.32, 5, False, True) + 0.08
        add_text(s, tx, BODY_TOP, tw, sh_, stxt, size=13, bold=True, color=ACCENT, what="status")
        fit_table(s, tx, BODY_TOP + sh_ + 0.04, tw, [0.8, 4.0], rws, body_h - sh_ - 0.06, 10.5, max_size=14.0,
                  what="case-table", bold_first_col=True)
    else:
        add_text(s, MX, BODY_TOP, CW, 0.4, stxt, size=13, bold=True, color=ACCENT, what="status")
        place_fig(s, fig, MX, BODY_TOP + 0.42, CW, fig_below_h)
        fit_table(s, MX, body_bot - wide_h, CW, [0.8, 11.0], rws, wide_h, 12, max_size=12.0,
                  what="case-table-wide", bold_first_col=True)
    add_caption(s, [fig])
    footer(s)
    notes(s, note)
    return s


# ============================================================================
# 슬라이드 본문
# ============================================================================
def build():
    # ------------------------------------------------------------------ 표지
    s = new_slide("표지")
    add_text(s, 1.0, 1.9, CW - 1.0, 0.5, "edudoc 발표 덱 · 학부 4학년을 위한 해설서", size=16, bold=True, color=ACCENT, what="cover-sub")
    add_text(s, 1.0, 2.5, CW - 1.0, 2.2, "선착순 티켓팅 플랫폼:\n동시에 몰려도 틀리지 않게 만들고, 측정으로 확인하기",
             size=34, bold=True, line=1.35, what="cover-title")
    add_text(s, 1.0, 4.9, CW - 1.5, 1.2,
             ["7개 MSA · 자체 Tart 클러스터(VM 9대) · 트랜잭션 패턴 6가지 · 테스트와 측정 · 교재에서 다루는 트러블슈팅 11건",
              "기준일 2026-12-23 (최초 집필 2026-12-04) · 원본: edudoc/README.md, 01~07장, REVIEW.md"],
             size=14, color=GRAY, space_after=6, what="cover-info")
    footer(s, show=False)
    notes(s, "원본: edudoc/README.md. 이 덱은 edudoc 의 결론 문장과 Figure 를 그대로 재사용했다. 수치의 원본은 docs/evidence/ 와 sre/reports/ 다. 트러블슈팅 원본 기록은 TS-138 까지 있고 이 덱은 처음 11건만 다룬다.")
    LOG.append((len(prs.slides), "표지", "표지", "-"))

    # ------------------------------------------------------------------ 전체 결론
    slide_table(
        "전체 결론", "일곱 단계 중 다섯은 합격, 산출물은 조건부 합격, 부하·장애 실험은 처리량이 모자라 불합격이다",
        ["단계 (Phase)", "무엇을 했나", "합격 검사 (Gate)", "핵심 근거"],
        [["0 클러스터 구축", "맥북 한 대에 서버(VM) 9대", "PASS", "9개 노드 Ready"],
         ["1 데이터 계층", "PostgreSQL·Redis·Kafka 를 3벌씩", "PASS", "서로 다른 서버에 배치"],
         ["2 서비스 7개", "만들고, 테스트하고, 올리기", "PASS", "테스트 실패 0"],
         ["3 보안·배포 자동화", "규칙을 어긴 설정 거절, 자동 배포", "PASS", "위반 5종 모두 거부"],
         ["4 관측", "지표·로그·추적 모으기", "PASS", "주문 한 건을 끝까지 추적"],
         ["5 부하·장애 실험", "몰아 보고, 일부러 고장 내기", "**FAIL**", "정확성 달성, 복구 일부 초과, 처리량 미달"],
         ["6 산출물", "보고서와 발표 자료", "조건부 PASS", "검사 당시 PPTX 화면 미확인"]],
        size=13, bold1=True, widths=[2.1, 3.4, 1.7, 3.2],
        bullets=["**Gate** = 단계마다 두는 합격 검사. 만든 쪽이 아닌 검증자가 명령을 직접 다시 돌려 판정한다."],
        note="PROGRESS.md §1 (Phase 표). Gate 판정일: 0·1·3 은 2026-12-04, 2·4 는 12-05 재검증, 5 는 12-05, 12-06, 12-23 모두 FAIL, 6 은 12-06.",
        label="표 (Gate 0~6)")

    slide_table(
        "전체 결론", "한 장도 더 팔지 않게 만들었고 장애에서도 확인했지만, 처리량은 목표에 못 미쳤다",
        ["구분", "내용"],
        [["만든 것", "7개 서비스(MSA)와 맥북 위 자체 클러스터. 요청이 지나는 길목마다 사고 하나를 막는 기법을 둔다"],
         ["정확성: 달성", "부하와 장애 실험에서 초과판매 0 · 중복결제 0 · 장부 차이 0. 최초에는 Redis 장애 때 214장이 더 팔렸고, 고친 뒤 0"],
         ["복구: 일부 초과", "PostgreSQL 의 주 서버 역할을 죽이면 27~33초 만에 쓰기가 돌아왔다 (목표 30초, 3회 중 1회 초과)"],
         ["처리량: 미달", "쓰기는 초당 193~239건 (목표 500건 이상). 읽기는 초당 2,000건에서 실패 0 이지만 응답이 47~189ms (목표 50ms 미만)"],
         ["남은 것", "한계 14건 중 수정 5 · 완화 1 · 미수정 7 · 수용 1. 서버(VM) 한 대가 통째로 죽는 장애는 미검증"]],
        size=14, bold1=True,
        note="edudoc/README.md, edudoc/05-testing-and-measurement.md §5.6, docs/known-limitations.md 요약표. 읽기 응답은 앞단 Nginx 캐시를 끄고 잰 p95(100건 중 95번째) 값이다. 측정 원본: sre/reports/.",
        label="표 (전체 결론)")

    # ------------------------------------------------------------------ 상태표
    slide_table(
        "전체 결론", "만들고 올리고 고장 내 보는 것까지 모두 실행했고, 남은 숙제는 처리량이다",
        ["영역", "상태 (2026-12-23)", "근거"],
        [["단위 테스트", "62건, 실패 0, 건너뜀 1 (최초 35/35)", "docs/evidence/gate5-20261223/tests.txt"],
         ["통합 테스트 (진짜 PostgreSQL·Redis·Kafka)", "110건, 실패 0, 건너뜀 3 (최초 17/23 → 23/23)", "같은 파일"],
         ["이미지 취약점 (이미지 7개)", "CRITICAL 0 · HIGH 0", "docs/evidence/gate5-20261223/"],
         ["클러스터 (VM 9대)와 저장소 3벌", "Gate 0·1 PASS", "docs/evidence/phase0/, phase1/"],
         ["서비스 7개를 이어 붙인 전체 흐름", "dev·prod 스모크 테스트 통과", "smoke-prod-after-drills.txt"],
         ["장애 중 초과판매", "최초 214 → 수정 후 0", "sre/reports/README.md §3.5·§6"],
         ["PostgreSQL 복구 시간", "27~33초, 3회 중 1회 목표 초과", "sre/reports/e3-cnpg-kill-0.2.13/"],
         ["처리량", "미달 (Gate 5 FAIL)", "sre/reports/README.md"]],
        size=12, widths=[3.4, 3.7, 3.6],
        note="edudoc/README.md '현재 어디까지 실제로 검증됐나'. 주문 0.2.13, 재고 0.2.14, 게이트웨이 0.2.12, 나머지 0.2.11.",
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
        [["측정값", "단위 62건·통합 110건 실패 0, 이미지당 CRITICAL 0", "근거 파일 링크(docs/evidence/…)가 붙어 있다"],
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
               ["주황 칸", "수정 조치, 주의, 목표 미달"], ["파랑 칸", "중립 강조(주인공 구성 요소)"],
               ["회색 점선 칸", "아직 하지 않은 것(미측정·미검증)"], ["실선 화살표", "답을 기다리는 호출(동기) 또는 처리 순서"],
               ["굵은 화살표", "기다리지 않는 전달(비동기, Kafka)"], ["점선 화살표", "복제, 또는 조건부로만 일어나는 일"]],
              size=13, max_h=body_h - 0.46, what="legend", pady=0.08)
    add_text(s, MX + 5.9, BODY_TOP, 6.4, 0.38, "이 책의 별칭", size=12, bold=True, color=ACCENT, what="alias-h")
    add_table(s, MX + 5.9, BODY_TOP + 0.4, 6.43, [1, 1.8, 1, 1.8],
              [["별칭", "정식 용어", "별칭", "정식 용어"],
               ["편지", "이벤트(Kafka 메시지)", "번호표", "대기열 티켓"], ["편지함", "토픽", "입장권", "입장 토큰"],
               ["책갈피", "오프셋", "반송함", "DLQ"], ["발송기", "프로듀서", "배달부", "Outbox 릴레이"],
               ["조각", "DB 파티션", "장부", "원장(ledger)"], ["보초", "Sentinel", "두뇌", "컨트롤 플레인"],
               ["관제탑", "platform 클러스터", "대역", "Mock/Stub"]],
              size=13, max_h=body_h - 0.46, what="alias", pady=0.08)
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
    slide_figure(C1, "먼저 줄을 서서 입장권을 받아야 주문을 넣을 수 있고, 게이트웨이가 입장권을 검사한다",
                 ["1.3a"], bullets=["입장권이 없으면 주문 서비스까지 가지 못한다.", "4,512번은 설명용 예시, 5분은 설정 기본값이다."],
                 note="edudoc/01-big-picture.md §1.3 (Figure 1.3a)")
    slide_figure(C1, "사용자가 실제로 기다리는 구간은 주문 단계뿐이고, 뒷정리는 응답을 보낸 뒤 편지로 처리한다",
                 ["1.3b"], bullets=["주문 응답이 빠른 대신, 주문 직후 잠깐은 장부에 기록이 없다.",
                                   "재고 서비스는 자리를 잡기 전에 금액이 단가 × 수량과 같은지도 확인한다."],
                 note="edudoc/01-big-picture.md §1.3")
    slide_table(C1, "네 직무를 모두 구현했고, 이 책은 그중 앞의 둘을 자세히 다룬다",
                ["직무", "이 프로젝트에서 보여 줄 것", "이 책의 장", "현재 상태 (2026-12-23)"],
                [["미들웨어·백엔드", "7개 서비스, 트랜잭션 패턴", "01, 03, 04, 05", "dev·prod 배포. Gate 1·2 PASS"],
                 ["DevOps / DevSecOps", "VM·쿠버네티스 자동 구축, 취약점 스캔, 정책 차단", "02, 05(스캔), 06", "완료. 위반 5종 모두 거부. Gate 0·3 PASS"],
                 ["관측(Observability)", "주문 한 건을 끝까지 따라가기", "장 없음 (observability/)", "완료. Gate 4 PASS"],
                 ["SRE", "부하 테스트, 일부러 고장 내기, 복구 시간 측정", "05 (결과 요약)", "실험 완료. 처리량 미달로 Gate 5 FAIL"]],
                size=13, bold1=True, label="표 1.2",
                caption="Table 1.2 — 네 역량과 이 책의 범위. 최초(12-04)에는 앞의 둘만 만들어진 상태였다.",
                note="edudoc/01-big-picture.md §1.4 (Table 1.2)")

    # ================================================================== 02
    C2 = "02 인프라"
    slide_divider(C2, "02 인프라 — 노트북 한 대에 서버 9대 만들기",
                  "맥북 한 대에 VM 9대와 쿠버네티스 클러스터 3개를 스크립트로 만들었고, 9개 노드가 전부 Ready 로 독립 검증(Gate 0)을 통과했다.",
                  "이 장의 그림: Figure 2.0 ~ 2.6 · 거기까지 가는 동안 막힌 일은 06장", "edudoc/02-infrastructure.md (장 머리 '이 장의 결론')")
    slide_figure(C2, "낱말 다섯 개: 노드는 서버, 파드는 프로그램, Service 는 바뀌지 않는 이름이다",
                 ["2.0"], bullets=["**노드** = 서버 한 대(여기서는 VM). **워커** = 파드가 도는 노드. **컨트롤 플레인** = 어디에 띄울지 정하는 노드(별칭 '두뇌').",
                                  "**파드** = 컨테이너를 담아 띄우는 가장 작은 단위. 죽고 새로 뜰 때마다 주소가 바뀐다.",
                                  "**Service** = 파드가 바뀌어도 그대로인 이름. 그래서 파드가 아니라 이름을 부른다."],
                 note="edudoc/02-infrastructure.md §2.0 (Figure 2.0)")
    slide_figure(C2, "실제 컴퓨터·VM·쿠버네티스·내 프로그램의 4층이고, VM 은 서버 여러 대를 흉내 내고 컨테이너는 프로그램 하나를 포장한다",
                 ["2.1"], bullets=["위층은 아래층이 '여러 대의 서버'인 줄 안다.", "OS 수업의 가상화가 2층, 프로세스 격리가 4층(컨테이너)이다."],
                 note="edudoc/02-infrastructure.md §2.1")
    slide_figure(C2, "쿠버네티스에는 실행 명령이 아니라 '이런 상태여야 한다'를 적어 제출하고, 차이가 없어질 때까지 계속 고친다",
                 ["2.2"], bullets=["조정 루프(reconcile loop): 원하는 상태와 실제 상태의 차이를 메우기를 끝없이 반복한다."],
                 note="edudoc/02-infrastructure.md §2.2")
    slide_figure(C2, "감시는 관제탑, 실험은 연습장, 측정은 본 무대로 클러스터를 나눠야 본 무대가 무너져도 원인을 볼 수 있다",
                 ["2.3"], bullets=["VM 9대 · 36 vCPU · 71GB (설정값과 Gate 0 실측이 일치).", "cp 는 컨트롤 플레인, worker 는 프로그램이 도는 곳."],
                 note="edudoc/02-infrastructure.md §2.3")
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
                 ["유휴 상태 메모리 사용률", "워커 4~10%, 컨트롤 플레인 33~40%", "측정값 (유휴 상태)"],
                 ["외부용 고정 IP 도달", "불가 → NodePort 는 가능", "측정값 (사례 11)"],
                 ["독립 검증", "Gate 0 PASS (2026-12-04)", "기록"],
                 ["컨트롤 플레인을 죽였을 때의 실제 동작", "미검증 (일반 동작 서술일 뿐)", "미검증"]],
                size=12, bold1=True, label="표 (2.6 확인된 것)", col_color={2: GRAY},
                note="edudoc/02-infrastructure.md §2.6. 구축 중 막힌 횟수: 교재는 8건(사례 3·4·5·6·8·9·10·11), PROGRESS.md 의 Phase 0 행은 7건(TS-008 제외)으로 센다.")

    # ================================================================== 03
    C3 = "03 데이터 계층"
    slide_divider(C3, "03 데이터 계층 — 한 대가 죽어도 데이터는 남게 하려면",
                  "저장소 3종을 3벌씩 서로 다른 서버에 두었다. 주를 죽여 보니 PostgreSQL 은 27~33초 만에 쓰기가 돌아왔고 유실은 없었다.",
                  "Gate 1 PASS · 파드 장애는 실험함 · 서버(VM)와 컨트롤 플레인 장애는 미검증", "edudoc/03-data-layer.md (장 머리 '이 장의 결론'·'상태')")
    slide_table(C3, "빠른 것은 덜 안전하고 안전한 것은 덜 빠르므로, 일의 성격에 맞춰 저장소 세 가지를 나눠 쓴다",
                ["저장소", "맡는 일", "고른 이유", "장애 순간에 잃을 수 있는 것", "죽여 본 결과"],
                [["PostgreSQL", "주문, 결제, 회계 장부", "트랜잭션(ACID). 돈은 여기에", "'완료'라고 답한 것은 잃지 않게 설정(동기 복제). 대신 쓰기가 멈출 수 있다", "응답한 148건 중 유실 0"],
                 ["Redis", "재고 숫자, 대기 줄, 조회 캐시", "메모리라 매우 빠름", "직전의 쓰기 (복제 비동기). 고립되면 최대 약 10초", "최초 204·251건 유실, 수정 후 초과판매 0"],
                 ["Kafka", "서비스 사이의 편지(이벤트)", "받는 쪽이 죽어 있어도 보관", "최소 2벌에 기록된 뒤에야 '받았다'고 답하도록 설정", "4,800건 발행 = 4,800건 소비"]],
                size=12, bold1=True, label="표 3.1", widths=[1.9, 2.1, 2.1, 3.9, 2.8],
                caption="Table 3.1 — 세 저장소의 역할과 약점. 넷째 열은 설정에서 읽은 설계 의도, 맨 오른쪽은 장애 실험 결과다. 근거: sre/reports/README.md §3.4·§3.5·§6·§7.3",
                note="edudoc/03-data-layer.md §3.1 (Table 3.1)")
    slide_figure(C3, "PostgreSQL 은 쓰기를 주 한 곳에서만 받고, 대기 한 대 이상이 받았다고 확인해야 커밋을 완료로 답한다",
                 ["3.1"], bullets=["서비스는 이름 두 개(-rw, -ro)만 알면 되고 어느 서버가 주인지 몰라도 된다.", "prod 설계. 점선은 복제다."],
                 note="edudoc/03-data-layer.md §3.2 (Figure 3.1)")
    slide_figure(C3, "주가 죽으면 승격은 사람이 아니라 오퍼레이터가 하고, 세 번 모두 30초 안에 쓰기가 돌아왔다",
                 ["3.2"], bullets=["앱 0.2.7 에서 27.4 / 27.0 / 29.8초, 최초(12-04)에는 23.3 / 24.5 / 24.0초.",
                                  "**MTTR** = 고장부터 복구까지 걸린 평균 시간. 컨트롤 플레인이 살아 있을 때의 값이다."],
                 note="edudoc/03-data-layer.md §3.2 '주가 죽으면' (Figure 3.2)")
    slide_figure(C3, "Redis 는 보초 3명 중 2명 이상이 동의해야 승격하지만, 장애 순간의 마지막 쓰기를 잃을 수 있다",
                 ["3.3"], bullets=["쿼럼 2 는 설정값이다.", "PostgreSQL 과 달리 복제가 비동기라 직전 쓰기가 사라질 수 있다."],
                 note="edudoc/03-data-layer.md §3.3 (Figure 3.3)")

    slide_figure(C3, "과반수 규칙은 보초 한 명의 착각으로 주가 둘이 되는 사고(스플릿 브레인)를 막는다",
                 ["3.4"], bullets=["홀수(3, 5…)로 두는 이유다.",
                                  "그래도 고립된 옛 주는 잠깐 쓰기를 받는다. min-replicas-to-write 1 을 적용해 줄였지만 약 10초는 남는다 (한계 3)."],
                 note="edudoc/03-data-layer.md §3.3 (Figure 3.4). 설정: infra/data-ha/base/redis/kustomization.yaml")
    slide_table(C3, "Redis 주를 죽이자 214장이 더 팔렸고, PostgreSQL 에 좌석 상한을 둔 뒤 같은 실험에서 0 이 됐다",
                ["", "최초 (12-04)", "수정 후"],
                [["실험", "재고 600장, Redis 주를 45초 정지", "같은 조건"],
                 ["판매된 표", "814장", "599장 · 600장 (2회)"],
                 ["초과판매", "**214장**", "**0장**"],
                 ["왜", "'성공'이라고 답한 차감이 새 주에 없어 재고가 되살아남", "총 좌석을 넘는 확정을 PostgreSQL 이 거절하고 환불"]],
                size=13, bold1=True, label="표 (Redis 장애 전후)", widths=[1.2, 4.4, 4.4],
                bullets=["Redis 가 쓰기를 잃는 성질 자체는 남아 있다. 넘친 손님은 결제까지 갔다가 환불받는다."],
                note="edudoc/04-transaction-patterns.md §4.2 (Table 4.2), sre/reports/README.md §3.5·§6, docs/known-limitations.md #2")
    slide_figure(C3, "Kafka 는 편지를 읽어도 지우지 않고 보관하며, 읽는 팀마다 책갈피(오프셋)를 따로 기억한다",
                 ["3.5"], bullets=["받는 쪽이 죽어 있어도 편지는 기다린다.", "보관 기간은 설정값 7일이다."],
                 note="edudoc/03-data-layer.md §3.4 (Figure 3.5)")
    slide_figure(C3, "순서가 보장되는 범위는 같은 편지함의 같은 칸 하나 안뿐이고, 다른 편지함끼리는 보장이 없다",
                 ["3.6"], bullets=["같은 키(주문 번호)의 편지는 같은 칸에 들어가 그 주문 안에서는 순서가 지켜진다."],
                 note="edudoc/03-data-layer.md §3.4 '편지함의 속' (Figure 3.6)")
    slide_figure(C3, "계속 실패하는 편지는 몇 번 재시도한 뒤 반송함(DLQ)으로 옮겨, 뒤의 편지가 막히지 않게 한다",
                 ["3.7"], bullets=["이 경로는 통합 테스트(AuditPipelineIT)로 실제 확인했다.", "그 과정에서 설정 버그가 드러났다 → 06장 사례 2."],
                 note="edudoc/03-data-layer.md §3.4 '처리에 계속 실패하는 편지' (Figure 3.7)")
    slide_figure(C3, "같은 종류의 복제본은 서로 다른 서버에 있고, 파드가 죽는 장애만 확인했다. 서버가 죽는 장애는 미검증이다",
                 ["3.8"], bullets=["서버 한 대가 꺼져도 2벌이 남도록 한 배치다. 실제로 꺼 보지는 않았다.", "dev 는 워커가 1대라 이 규칙이 적용되지 않는다."],
                 note="edudoc/03-data-layer.md §3.5 (Figure 3.8)")
    slide_table(C3, "파드를 죽이는 장애는 저장소 3종 모두 확인했고, 서버와 컨트롤 플레인 장애가 남았다",
                ["무엇을 확인했나", "결과", "근거"],
                [["3벌이 서로 다른 서버에 있는가", "예 (Gate 1 PASS)", "docs/evidence/phase1/"],
                 ["PostgreSQL 주를 죽이면 몇 초 만에 쓰기가 돌아오나", "33.1 / 27.7 / 27.0초", "sre/reports/e3-cnpg-kill-0.2.13/"],
                 ["그때 '완료'라고 답한 주문이 사라지나", "148건 중 0건 (가벼운 쓰기)", "sre/reports/README.md §3.4"],
                 ["Redis 주를 죽이면 초과판매가 나나", "최초 214 → 수정 후 0", "sre/reports/README.md §3.5·§6"],
                 ["Kafka 서버 역할 하나를 죽이면 편지를 잃나", "0건. 복제 복구 17.83초", "sre/reports/README.md §7.3"],
                 ["계속 실패하는 편지가 반송함으로 가나", "통합 테스트 통과", "AuditPipelineIT"],
                 ["서버(VM) 한 대 · 컨트롤 플레인 장애", "미검증", "알려진 한계 9"]],
                size=12, label="표 (3.7 확인된 것)", col_color={1: ACCENT}, widths=[4.6, 3.0, 3.2],
                note="edudoc/03-data-layer.md §3.7")

    # ================================================================== 04
    C4 = "04 트랜잭션 패턴"
    slide_divider(C4, "04 트랜잭션 패턴 — 동시에 몰려도 틀리지 않는 6가지 기법",
                  "초과판매·중복결제·장부 오차는 마법이 아니라, 요청이 지나는 길목마다 사고 하나를 막는 기법 하나를 두어 막는다.",
                  "원리 셋: 원자성 · 멱등성 · 보상/회수/대사 · 이 장의 그림: Figure 4.1 ~ 4.17", "edudoc/04-transaction-patterns.md (장 머리 '이 장의 결론')")
    slide_figure(C4, "주문 요청은 여섯 개의 방어선을 차례로 지나고, 조회 요청은 별도의 길(캐시)로 간다",
                 ["4.1"], bullets=["양 조절 → 중복 차단 → 금액 확인·재고 차감 → 실패 보상 → 편지 보장 → 장부 검산.",
                                  "상자 번호는 절 번호라 요청이 지나는 순서와 조금 다르다."],
                 note="edudoc/04-transaction-patterns.md §4.0 (Figure 4.1)")
    slide_figure(C4, "대기열은 새로 들어오는 사람의 속도를 일정하게 만든다",
                 ["4.2"], bullets=["줄 서기(enter.lua)와 들여보내기(admit.lua)는 각각 Redis 안에서 한 덩어리로 실행된다.",
                                  "50명씩·5분은 설정 기본값이다."],
                 note="edudoc/04-transaction-patterns.md §4.1 (Figure 4.2)")
    slide_figure(C4, "입장권은 게이트웨이가 대기열 서비스에 묻지 않고 같은 비밀 키로 서명을 다시 계산해 혼자 진위를 판단한다",
                 ["4.3a"], bullets=["**HMAC** = 비밀 키를 섞어 만드는 서명. 키를 모르면 지어낼 수 없다."],
                 note="edudoc/04-transaction-patterns.md §4.1 (Figure 4.3a)")
    slide_figure(C4, "내용을 고치거나, 늦게 오거나, 다른 공연의 입장권을 내면 모두 403 으로 거부된다",
                 ["4.3b"], bullets=["한계: 입장권은 1회용이 아니고, 사용자 식별(userId)은 아직 미인증이다."],
                 note="edudoc/04-transaction-patterns.md §4.1 '입장권은 왜 위조할 수 없는가' (Figure 4.3b). 알려진 한계 8.")

    slide_figure(C4, "재고를 확인하는 명령과 줄이는 명령을 따로 보내면, 표 1장이 두 사람에게 팔린다",
                 ["4.4a"], bullets=["둘 다 '1장 남았다'는 답을 받은 뒤에 줄인다.", "OS 수업의 경쟁 상태(race condition)와 같다."],
                 note="edudoc/04-transaction-patterns.md §4.2 (Figure 4.4a)")
    slide_figure(C4, "확인·차감·예약을 Lua 스크립트 한 번에 넣으면 다른 요청이 끼어들 틈이 없다",
                 ["4.4b"], bullets=["**Lua 스크립트** = Redis 안에서 통째로 실행되는 작은 프로그램.",
                                   "성립 조건: Redis 가 '성공'이라고 답한 쓰기를 잃지 않아야 한다."],
                 note="edudoc/04-transaction-patterns.md §4.2 (Figure 4.4b). 알려진 한계 2")
    slide_figure(C4, "재고는 두 곳에 적는다. Redis 는 빠른 임시 차감, PostgreSQL 은 확정 기록과 최종 상한이다",
                 ["4.17"], bullets=["Redis 가 잊어버려 재고가 부풀어도, PostgreSQL 이 총 좌석을 넘는 확정을 거절한다.",
                                   "rebuildStock 은 PostgreSQL 기록으로 Redis 재고를 다시 계산한다."],
                 note="edudoc/04-transaction-patterns.md §4.2 (Figure 4.17, Table 4.2). 제약: V3__stock_buckets.sql 의 CHECK (sold <= capacity)")
    slide_table(C4, "금액도 서버가 확인한다. 고치기 전에는 0.01원으로 표를 살 수 있었다",
                ["조작한 주문 (단가 220,000원)", "수정 전 (0.2.7, dev)", "수정 후 (0.2.9, dev·prod)"],
                [["1장에 0.01원", "결제 완료", "422 거절"],
                 ["2장에 1장 값", "결제 완료", "422 거절"],
                 ["통화를 VND 로 바꿈", "결제 완료", "422 거절"],
                 ["단가가 등록되지 않은 상품", "결제 완료", "422 거절"]],
                size=13, bold1=True, label="표 4.3", widths=[4, 3, 3.4],
                bullets=["재고 서비스가 자리를 잡기 전에 금액 = 단가 × 수량인지 본다. 거절된 요청은 재고를 바꾸지 않았다.",
                         "대사로는 못 찾는 결함이었다. 주문·결제·장부가 똑같이 틀린 금액을 적기 때문이다."],
                note="edudoc/04-transaction-patterns.md §4.2 (Table 4.3), docs/known-limitations.md #12, docs/evidence/price-xff-20261222/")
    slide_figure(C4, "예약은 확정·해제·만료 셋 중 정확히 하나로만 끝나고, 그 하나만 보장하는 장치가 ZREM 관문이다",
                 ["4.5"], bullets=["**ZREM** = 정렬된 집합에서 항목을 지우는 Redis 명령. 실제로 지운 쪽만 1을 받는다.",
                                  "ZREM 이 1을 돌려준 쪽만 재고를 바꾸므로 재고가 두 번 복원되지 않는다.",
                                  "측정: 예약 30건에 확정·해제 동시 실행 시 남은 재고 + 판매 수량 = 30 (통합 테스트)."],
                 note="edudoc/04-transaction-patterns.md §4.2 '예약은 잠깐 잡아 두기다' (Figure 4.5), §5.3 InventoryConcurrencyIT")
    slide_figure(C4, "같은 멱등 키의 첫 요청을 가려내는 심판은 애플리케이션이 아니라 DB 의 기본 키 제약이다",
                 ["4.6"], bullets=["고유 번호를 기본 키로 하는 표에 먼저 INSERT 한다. 100개가 동시에 와도 성공은 하나뿐이다."],
                 note="edudoc/04-transaction-patterns.md §4.3 (Figure 4.6)")
    slide_figure(C4, "뒤늦게 온 같은 키의 요청은 세 갈래 중 하나로 끝나고 어느 갈래도 결제를 다시 실행하지 않는다",
                 ["4.7"], bullets=["측정: 같은 멱등 키 20 스레드 동시 주문 → 주문 1건 (OrderIdempotencyIT)."],
                 note="edudoc/04-transaction-patterns.md §4.3 (Figure 4.7)")
    slide_figure(C4, "두 곳에 따로 쓰면 그 사이에서 죽었을 때 한쪽만 남는다. 그래서 편지를 주문과 같은 DB 에 함께 저장한다",
                 ["4.8a", "4.8b"], bullets=["**Outbox** = 보낼 편지를 모아 두는 DB 표. 주문과 한 트랜잭션으로 저장한다."],
                 note="edudoc/04-transaction-patterns.md §4.4 (Figure 4.8a, 4.8b)")
    slide_figure(C4, "릴레이가 편지를 적어도 한 번 배달하고, 두 번 온 편지는 받는 쪽이 걸러 낸다",
                 ["4.9"], bullets=["**FOR UPDATE SKIP LOCKED** = 다른 작업자가 잠근 줄은 기다리지 않고 건너뛰어 가져오라는 SQL.",
                                  "Kafka 서버 역할 하나를 죽여도 4,800건 발행 = 4,800건 소비였다."],
                 note="edudoc/04-transaction-patterns.md §4.4 (Figure 4.9), sre/reports/README.md §7.3")
    slide_figure(C4, "결제가 성공하면 예약을 확정하고 주문을 저장한다. 되돌릴 것이 없다",
                 ["4.10a"], bullets=["결제는 실제 결제사가 아니라 시뮬레이션이다."],
                 note="edudoc/04-transaction-patterns.md §4.5 (Figure 4.10a)")
    slide_figure(C4, "결제가 실패하면 '결제 실패함' 편지가 재고 서비스로 가서 잡아 둔 재고를 풀어 준다",
                 ["4.10b"], bullets=["**Saga** = 단계마다 따로 확정하고, 실패하면 이미 한 일을 취소하는 방식. 취소하는 동작이 보상이다.",
                                    "**2PC** = 모두가 준비될 때까지 잠그고 기다렸다가 함께 확정하는 방식. Saga 는 기다리지 않는 대신 **격리성**(중간 상태가 안 보임)을 포기한다.",
                                    "응답이 유실돼 이미 확정된 예약도 이제는 보상이 취소한다 (한계 5, 수정)."],
                 note="edudoc/04-transaction-patterns.md §4.5 (Figure 4.10b)")
    slide_figure(C4, "복식부기 원장은 차변과 대변의 합이 1원이라도 다르면 DB 가 커밋을 거부한다",
                 ["4.11"], bullets=["주문 1건 = 분개 1건 + 전표 3줄. 한 번 적은 줄은 고치거나 지울 수 없다.",
                                   "금액은 설명용 예시, 수수료율 3% 는 설정 기본값이다."],
                 note="edudoc/04-transaction-patterns.md §4.6 (Figure 4.11)")
    slide_figure(C4, "장부는 달마다 조각으로 나눠, 날짜 조건이 있는 질의가 그 달 조각만 읽게 한다",
                 ["4.12"], bullets=["처음 보는 달의 전표가 들어오면 그 달 조각을 자동으로 만든다."],
                 note="edudoc/04-transaction-patterns.md §4.6 (Figure 4.12)")
    slide_figure(C4, "매일 두 기록을 맞춰 보지만(대사), 아예 도착하지 않은 편지는 찾지 못한다",
                 ["4.13"], bullets=["대사가 비교하는 두 기록은 같은 편지에서 같은 트랜잭션으로 만들어진다 (알려진 한계 1, 미수정)."],
                 note="edudoc/04-transaction-patterns.md §4.6 (Figure 4.13). 알려진 한계 1.")
    slide_figure(C4, "캐시가 비는 순간 뮤텍스로 한 명만 DB 에 보내면 100 요청이 전부 DB 로 몰리는 스탬피드를 막는다",
                 ["4.14"], bullets=["Redis 의 SET NX(없을 때만 설정)로 상호 배제를 구현한다."],
                 note="edudoc/04-transaction-patterns.md §4.7 (Figure 4.14)")
    slide_figure(C4, "XFetch 는 만료 전에 요청 하나가 확률적으로 미리 갱신해 인기 항목이 캐시 없음 상태를 겪지 않게 한다",
                 ["4.15"], bullets=["**XFetch** = 만료가 가까울수록 높은 확률로 미리 갱신하는 기법.",
                                   "측정: 캐시에 없는 키를 100 스레드가 동시에 조회해도 DB 읽기 1회 (CacheStampedeIT)."],
                 note="edudoc/04-transaction-patterns.md §4.7 'XFetch' (Figure 4.15), §5.3 CacheStampedeIT")
    slide_figure(C4, "기법들은 '한 동작으로 만들기'와 '두 번 해도 같게 만들기'의 반복이고, 나머지는 어긋난 것을 되돌리는 안전망이다",
                 ["4.16"], bullets=["그래도 각 기법에는 성립 조건이 있고, 조건이 깨지는 곳이 알려진 한계다."],
                 note="edudoc/04-transaction-patterns.md §4.8 (Figure 4.16)")
    slide_table(C4, "면접에서 30초: 각 기법은 막는 사고 하나와 스스로 인정하는 한계 하나로 말한다",
                ["기법", "막는 사고", "스스로 인정하는 한계"],
                [["4.1 대기열 + 입장권", "순간 폭주로 뒤쪽 서비스가 쓰러짐", "입장권이 1회용이 아니고 userId 가 미인증"],
                 ["4.2 금액 확인", "0.01원으로 표를 삼", "화면의 가격과 단가 표를 따로 관리함"],
                 ["4.2 Lua 원자 차감", "표 1장을 2명에게 팖", "Redis 주 교체 때 직전 쓰기 유실. PostgreSQL 상한이 초과판매를 막음"],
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
                  "기법이 맞다는 근거는 설명이 아니라 실행 기록이다. 정확성은 목표를 달성했고, 복구는 일부 넘었고, 처리량은 미달했다.",
                  "단위 62건 · 통합 110건 실패 0 · CRITICAL 0 / HIGH 0 · 복구 27~33초 · 쓰기 193~239 TPS (Gate 5 FAIL)",
                  "edudoc/05-testing-and-measurement.md (장 머리 '이 장의 결론')")
    slide_figure(C5, "증거는 세 층으로 쌓인다. 아래 두 층은 통과했고, 맨 위 층은 복구 일부 초과, 처리량 미달이다",
                 ["5.1"], bullets=["아래층의 통과는 위층의 질문에 답해 주지 않는다.", "초록은 통과, 주황은 실행했지만 일부가 목표에 못 미친 것이다."],
                 note="edudoc/05-testing-and-measurement.md §5.1 (Figure 5.1)")
    slide_figure(C5, "동시성·설정 버그는 진짜 DB 와 Redis 에 붙여야만 드러나서, 통합 테스트는 일회용 진짜 컨테이너를 쓴다",
                 ["5.2"], bullets=["단위 테스트가 잡는 것: 계산 실수, 경계값, 분기 누락.",
                                  "통합 테스트가 잡는 것: 동시 실행, SQL·제약·트리거, 설정 오류. 둘 다 성능은 말해 주지 않는다."],
                 note="edudoc/05-testing-and-measurement.md §5.2 (Figure 5.2)")
    slide_figure(C5, "테스트마다 진짜 저장소를 일회용으로 띄워 버리므로, 진짜 제약을 검사하면서도 테스트끼리 데이터가 섞이지 않는다",
                 ["5.3"], bullets=["Testcontainers: 마이그레이션(표와 제약을 만드는 SQL)을 실행한 뒤 끝나면 통째로 버린다."],
                 note="edudoc/05-testing-and-measurement.md §5.2 'Testcontainers 는 어떻게 동작하는가' (Figure 5.3)")
    slide_figure(C5, "동시성 테스트는 전원을 출발선에 세웠다가 한꺼번에 풀어 경쟁을 일부러 만들고, 결과값이 아니라 불변식을 검사한다",
                 ["5.4"], bullets=["실행 순서는 매번 다르므로 '어떤 순서든 끝났을 때 성립해야 하는 등식'을 단언한다.",
                                  "그림은 재고 테스트(스레드 100개)의 예이고 테스트마다 스레드 수가 다르다."],
                 note="edudoc/05-testing-and-measurement.md §5.3 (Figure 5.4)")
    slide_table(C5, "측정된 불변식은 재고 정확히 40 성공, 멱등 키 20 동시 요청 1건, 원장 100건 대사 차이 0 이다",
                ["테스트 (진짜 컨테이너)", "상황", "측정 결과"],
                [["단위 테스트", "2026-12-23 실행", "62건, 실패 0 (건너뜀 1)"],
                 ["통합 테스트", "2026-12-23 실행", "110건, 실패 0 (건너뜀 3)"],
                 ["InventoryConcurrencyIT", "100 스레드가 재고 40 을 예약", "정확히 40 성공, 잔여 0"],
                 ["OrderIdempotencyIT", "동일 멱등 키 20 동시 요청", "주문 1건"],
                 ["LedgerPostingIT", "원장 100건 기록 후 대사", "차이 0"]],
                size=12.5, bold1=True, label="표 (5장 실측)",
                caption="출처: docs/evidence/price-xff-20261222/tests.txt, 교재 §5.3. 통과는 수학적 증명이 아니라 '이번 실행들에서 불변식이 깨지지 않았다'는 증거다.",
                bullets=["**불변식** = 어떤 순서로 실행되든 끝났을 때 반드시 성립해야 하는 등식."],
                note="edudoc/05-testing-and-measurement.md §5.3 (테스트별 불변식), §5.4. 최초(12-04)에는 단위 35건, 통합 23건이었다.")
    slide_figure(C5, "최초(12-04) 통합 테스트는 17/23 이었고, 제품 코드의 버그 2개를 고치고 단언은 그대로 둔 채 두 번째 실행에서 23/23 이 됐다",
                 ["5.5"], bullets=["버그 1: 분개와 전표가 한 트랜잭션이라는 전제가 깨짐 → 06장 사례 1.",
                                  "버그 2: 모든 Kafka 발송이 불가능했음 → 06장 사례 2.",
                                  "단위 테스트 35건은 그때도 전부 통과했다. 진짜 저장소에 붙여야만 보이는 버그였다."],
                 note="edudoc/05-testing-and-measurement.md §5.4 (Figure 5.5). 증빙: gradle-integration-run1-FAILED.log → run2-PASSED.log")
    slide_figure(C5, "Trivy 는 코드를 분석하지 않고 어떤 버전이 들어 있는지를 공개된 취약점 목록과 대조한다",
                 ["5.6"], bullets=["내가 쓰지 않은 라이브러리와 OS 패키지의 문제까지 찾는다.",
                                  "**CVE** = 공개된 취약점마다 붙는 번호. **CRITICAL·HIGH** = 심각도 1·2등급."],
                 note="edudoc/05-testing-and-measurement.md §5.5 (Figure 5.6)")
    slide_figure(C5, "취약점을 0 으로 만들어도 유지되지 않는다. 이미지는 그대로인데 16일 뒤 CRITICAL 이 새로 나왔다",
                 ["5.7"], bullets=["최초(12-04)에 남은 2건은 숨기지 않고 적어 두었고, 이튿날 Spring Boot 4 로 올려 없앴다.",
                                  "12-22 에 같은 이미지(0.2.7)를 다시 스캔하자 6개 서비스에서 1건씩 나왔다. 취약점 목록이 늘어난 것이다.",
                                  "12-23 에 기반 이미지를 갱신해 지금은 CRITICAL 0 · HIGH 0 이다."],
                 note="edudoc/05-testing-and-measurement.md §5.5 (Figure 5.7). TS-007, TS-066, TS-133")
    slide_table(C5, "측정 결과를 읽기 전에: 낱말 다섯 개",
                ["낱말", "뜻", "예"],
                [["RPS", "초당 요청 수. 주로 읽기에 쓴다", "2,000 RPS = 1초에 조회 2,000번"],
                 ["TPS", "초당 끝까지 처리한 주문 수(쓰기)", "200 TPS = 1초에 주문 200건 완료"],
                 ["p95", "요청 100개를 빠른 순으로 세웠을 때 95번째의 응답 시간", "p95 90ms = 100개 중 95개가 90ms 안에 끝남"],
                 ["MTTR", "고장부터 복구까지 걸린 평균 시간", "PostgreSQL 주 교체 27~33초"],
                 ["503", "'지금은 처리할 수 없다'는 서버의 응답", "503 이 늘면 한계를 넘은 것"]],
                size=14, bold1=True, label="표 (측정 용어)", widths=[1.0, 5.0, 4.6],
                note="edudoc/05-testing-and-measurement.md §5.6, edudoc/07-glossary.md 7.5")
    slide_figure(C5, "클러스터에서 재 보니 정확성은 달성, 복구는 일부 초과, 처리량과 응답 시간은 미달이었다",
                 ["5.8"], bullets=["목표를 낮춰 통과시키지 않았다. 그래서 Gate 5 는 FAIL 이다."],
                 note="edudoc/05-testing-and-measurement.md §5.6 (Figure 5.8), sre/reports/README.md")
    slide_table(C5, "목표·실측·판정: 쓰기는 목표의 절반 이하이고, 읽기도 서비스 자체로는 못 미쳤다",
                ["항목", "목표", "실측", "판정"],
                [["초과판매 / 중복결제 / 장부 차이", "0 / 0 / 0원", "0 / 0 / 0.00원", "달성"],
                 ["PostgreSQL 주 교체 시 쓰기 중단", "30초 미만", "33.1 / 27.7 / 27.0초", "1회 초과"],
                 ["나쁜 배포를 자동으로 되돌리기", "60초 미만", "6.4 ~ 9.6초", "달성"],
                 ["캐시 적중률", "95% 초과", "99% 이상", "달성"],
                 ["쓰기 처리량", "500 ~ 1,000 TPS", "192.7 / 238.8 TPS", "**미달**"],
                 ["읽기 2,000 RPS (앞단 캐시 끔)", "p95 50ms 미만", "p95 47~189ms, 503 0건", "**미달**"],
                 ["읽기 3,500 RPS (앞단 캐시 끔)", "p95 50ms 미만", "p95 1,942ms, 503 13.78%", "**미달**"],
                 ["파드가 연달아 늘어나기 (HPA)", "전 구간", "7개 중 4개만 늘어남", "일부만"]],
                size=12, bold1=True, label="표 (목표·실측·판정)", widths=[3.6, 2.4, 3.6, 1.1],
                bullets=["쓰기를 막던 큰 원인은 게이트웨이 차단기였다. 느리지만 성공한 주문을 고장으로 세어 10초씩 전부 막았다. 고친 뒤 139 → 193~239 TPS."],
                note="edudoc/05-testing-and-measurement.md §5.6 표. 원본: sre/reports/ (02-write-0.2.13, 01-read-spike-edge-cache, 03-hpa-edge-cache, e2-canary-delay-0.2.13, e3-cnpg-kill-0.2.13). 앞단 캐시를 켜면 5,000 RPS 도 503 0건이지만 대부분 Nginx 가 답한 값이라 달성으로 치지 않았다.")
    slide_table(C5, "배포하는 동안 섞이던 503 이 dev 와 prod 에서 0건이 됐다",
                ["", "수정 전 (dev)", "수정 후 (dev)", "수정 후 (prod)"],
                [["재시작 중 조회", f"{DRAIN_BEFORE[1]}건", f"{DRAIN_AFTER[1]}건", f"{DRAIN_PROD[1]:,}건"],
                 ["그중 503", f"**{DRAIN_BEFORE[0]}건**", f"**{DRAIN_AFTER[0]}건**", f"**{DRAIN_PROD[0]}건**"],
                 ["파드 종료 직전 (preStop)", "설정 없음", "15초 기다림", "15초 기다림"],
                 ["게이트웨이 연결 수명", "설정 없음", "10초", "10초"]],
                size=13, bold1=True, label="표 (배포 중 503)", widths=[3, 2.6, 2.6, 2.6],
                bullets=["종료되는 파드로 게이트웨이가 옛 연결을 계속 쓴 것이 원인으로 보인다."],
                note="edudoc/05-testing-and-measurement.md §5.6, TS-134, docs/evidence/graceful-drain-20261222/ (건수는 빌드 때 tsv 를 직접 센다)")

    # ================================================================== 06
    C6 = "06 트러블슈팅"
    slide_divider(C6, "06 트러블슈팅 사례 — 실제로 터진 11가지",
                  "돌려 보지 않은 코드는 아직 동작하는 코드가 아니며, 11건 모두 처음 실제로 실행했을 때 한 겹씩 드러났다.",
                  "상태: 해결 10 · 우회 1 (사례 6, 원인 미확인) · 원본 기록은 TS-138 까지 있고 여기서는 처음 11건만 다룬다",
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
    case_slide(C6, 3, "설정 디렉터리가 없어 구축이 멈췄고, 더 나쁜 것은 실패가 성공으로 보인 점이다 (사례 3)", "TS-003", "해결",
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
    case_slide(C6, 7, "최신 Spring Boot 인데도 취약점이 나왔고, 결국 Spring Boot 4 로 옮겨 CRITICAL 0 을 만들었다 (사례 7)", "TS-007", "해결",
               [["증상", "7개 이미지 전부 CRITICAL 4~8 / HIGH 7~11 (Tomcat, Netty, BouncyCastle, Spring 자체)"],
                ["원인", "BOM(함께 쓰면 잘 맞는 라이브러리 버전 목록)이 만들어진 뒤 발견된 취약점은 목록에 없다. 최신 Spring Boot 가 모든 라이브러리가 최신이라는 뜻은 아니다"],
                ["해결", "라이브러리 7종 버전을 덮어씀 → CRITICAL 2. 남은 2건은 Spring Boot 4.0.10 으로 옮겨 0"],
                ["교훈", "같은 이미지도 시간이 지나면 CRITICAL 이 된다(12-22 에 1건 새로 나와 수정). 테스트가 있어야 업그레이드한다"]],
               "edudoc/06-troubleshooting-cases.md §6.7 (사례 7, TS-007). 증빙: docs/evidence/phase2/trivy-run1-before → trivy-run2-partial → trivy", "6.7")
    case_slide(C6, 8, "설정이 가리키는 registry.local:5000 에는 DNS 도 서비스도 없었고, 레지스트리를 띄워 빈칸을 채웠다 (사례 8)", "TS-008",
               "해결",
               [["증상", "오류가 아니라 설계 공백: 설정이 참조하는 주소에 DNS 도 응답 서비스도 없음"],
                ["원인", "이미지 주소 기본값만 적고 '지금 어디에 두는가'가 정해지지 않은 채 남음"],
                ["해결", "레지스트리를 platform 클러스터에 띄우고 주소를 노드 IP + 고정 포트(30500)로 확정. 이미지 7개를 올렸고 dev·prod 가 내려받아 돌고 있다"],
                ["교훈", "문서에 적힌 모든 주소에는 주인이 있어야 한다. '나중에'는 목록으로 남긴다"]],
               "edudoc/06-troubleshooting-cases.md §6.8 (사례 8, TS-008).", "6.8")
    case_slide(C6, 9, "VM 공유 네트워크가 VM 끼리의 통신을 막아 워커가 두뇌에 합류하지 못했다 (사례 9)", "TS-009", "해결 (남은 위험은 사례 11 로 현실이 됨)",
               [["증상", "kubeadm join 5분 뒤 실패: dial tcp 192.168.67.27:6443: no route to host"],
                ["원인", "VM 도구의 기본 네트워크가 VM 끼리를 격리. ARP('이 IP 의 주인은 누구?'라고 묻는 절차)에 답이 오지 않았다. 같은 맥북의 다른 프로젝트 스크립트에 이미 옵션이 있었다"],
                ["해결", "VM 간 통신 허용 네트워크 옵션을 기본값으로. 워커에서 ping 과 6443 접속 성공 (up-run4 → up-run5)"],
                ["교훈", "증상이 나타난 층과 원인이 있는 층은 다르다. 해결이 새 위험을 만들 수 있다"]],
               "edudoc/06-troubleshooting-cases.md §6.9 (사례 9, TS-009). 증빙: up-run4.log, up-run5.log", "6.9")
    case_slide(C6, 10, "설치 명령이 끝난 것과 준비가 끝난 것은 다르며, 아직 없는 CRD 를 기다리다 즉시 실패했다 (사례 10)", "TS-010", "해결",
               [["증상", "dev 에서 customresourcedefinitions \"ciliumloadbalancerippools.cilium.io\" not found (platform 은 통과)"],
                ["원인", "CRD 는 쿠버네티스에 새 자원 종류를 등록하는 정의. 설치 도구는 파드까지만 기다린다. kubectl wait 는 대상이 없으면 기다리지 않고 즉시 오류"],
                ["해결", "CRD 가 존재할 때까지 5초 간격(최대 300초) 확인한 뒤 기다리기 (04-cilium.sh)"],
                ["교훈", "'끝났다'는 무엇이 끝났는지를 물어야 한다. 타이밍에 기댄 코드는 환경이 빨라지면 깨진다"]],
               "edudoc/06-troubleshooting-cases.md §6.10 (사례 10, TS-010). 증빙: up-run5.log → up-run6.log (9개 노드 Ready)", "6.10")
    case_slide(C6, 11, "외부용 고정 IP 는 배정만 되고 닿지 않았지만, 같은 서비스를 노드 IP + NodePort 로 부르면 닿았다 (사례 11)", "TS-011", "해결 (NodePort 로 전환)",
               [["증상", "EXTERNAL-IP 192.168.67.201 은 정상 표시인데 맥북에서 시간 초과, ARP 표에는 incomplete"],
                ["원인", "가상 IP 는 노드가 ARP 로 대신 대답해야 하는데, 사례 9 의 네트워크 방식이 자기 것이 아닌 주소의 패킷을 걸러 냄"],
                ["해결", "클러스터 사이 접점을 '노드 IP + 고정 포트'(저장소 30500 등)로 전환"],
                ["교훈", "'배정됐다'와 '닿는다'는 다르다. 고친 것이 다음 문제를 만든다"]],
               "edudoc/06-troubleshooting-cases.md §6.11 (사례 11, TS-011). 증빙: docs/evidence/phase0/lb-vip-vs-nodeport.txt", "6.11")

    slide_figure(C6, "원인은 세 갈래이고 찾는 방법도 세 가지이며, 11건 모두 읽어서가 아니라 실행해서 찾았다",
                 ["6.12"], bullets=["사고는 달라도 대응은 반복된다."],
                 note="edudoc/06-troubleshooting-cases.md §6.12 (Figure 6.12)")

    # ================================================================== 알려진 한계
    CL = "알려진 한계"
    slide_figure(CL, "테스트는 정해진 조건 안에서만 통과한다. 조건 밖의 한계는 코드를 대조해 찾았다",
                 ["L.1"], bullets=["한계는 최초(12-04)에 11건을 찾았고 12-22 에 2건, 12-23 에 1건을 더했다.",
                                  "한계 2·4·5 는 그 뒤 부하·장애 실험에서 실제로 일어났다."],
                 note="docs/known-limitations.md (한 줄 결론, Figure L.1)")
    slide_table(CL, "한계 14건 중 5건은 고쳤고 1건은 줄였으며 7건은 남았고 1건은 감수했다",
                ["#", "한 줄 요약", "깨질 수 있는 약속", "심각도(판단)", "상태 (12-23)"],
                [["1", "대사가 장부 안의 두 표만 비교해 유실된 편지를 못 찾는다", "장부 오차 0", "높음", "미수정"],
                 ["2", "Redis 주 교체 때 응답한 재고 차감이 사라질 수 있다", "초과판매 0", "높음", "**수정** (PG 좌석 상한)"],
                 ["3", "고립된 옛 주가 쓰기를 받는다", "초과판매 0", "중간", "**완화** (약 10초 남음)"],
                 ["4", "결제 후 저장 전에 죽은 주문을 정리하는 장치가 없다", "중복결제 0, 주문 누락", "높음", "미수정 (실제 발생)"],
                 ["5", "확정 응답이 유실되면 환불됐지만 좌석은 팔린 상태로 남는다", "재고 정합성", "중간", "**수정**"],
                 ["6", "서로 다른 토픽 사이의 순서는 보장되지 않는다", "수신 측 가정", "낮음~중간", "미수정"],
                 ["7", "반송함은 3개 토픽뿐, 나머지는 설정이 빠지면 버린다", "감사 기록 완전성", "낮음~중간", "미수정 (K8s 설정으로 보완)"],
                 ["8", "입장권이 1회용이 아니고 userId 는 미인증", "대기열 공정성", "중간", "미수정"],
                 ["9", "컨트롤 플레인이 1대라 죽은 동안 PG 자동 승격이 안 된다", "복구 시간 목표", "중간", "미수정"],
                 ["10", "결제기가 모의 부품이고 환불은 빈 함수", "중복결제 0 (검증 불가)", "높음", "미수정 (모의 부품)"],
                 ["11", "Spring Framework 6.2.19 의 CRITICAL 2건", "CRITICAL 0", "높음", "**수정** (Boot 4)"],
                 ["12", "결제 금액을 클라이언트가 정했다", "결제 금액 정확성", "높음", "**수정** (0.2.9)"],
                 ["13", "X-Forwarded-For 를 지어내 요청 제한을 피할 수 있었다", "요청 제한", "중간", "**수정** (0.2.9)"],
                 ["14", "앞단 캐시 때문에 조회가 보통 1~2초 늦고 추적에 남지 않는다", "조회 최신성, 관측", "낮음~중간", "수용"]],
                size=10.5, label="표 (알려진 한계 14건)", widths=[0.4, 5.2, 2.0, 1.3, 2.4],
                note="docs/known-limitations.md 요약표. 심각도는 작성자의 판단이며 측정값이 아니다. 13번 실측(위조 180건 중 429): dev 0건 → 80건, prod 는 수정 후 15건(게이트웨이 파드 4개로 한도가 나뉨).")

    # ================================================================== 페르소나 검토
    CR = "페르소나 검토"
    slide_figure(CR, "12-04 검토 당시: 세 페르소나가 지적 61건을 냈고 53건을 반영, 8건을 부분 반영했으며 미반영은 0건이다",
                 ["R.1"],
                 side=dict(cols=[1.7, 0.7, 0.7, 0.7, 0.95], size=10, bold1=True,
                           rows=[["페르소나", "지적", "반영", "부분", "미반영"],
                                 ["학부 4학년", "20", "19", "1", "0"],
                                 ["교육·기술문서 교수", "20", "14", "6", "0"],
                                 ["SRE 10년차", "21", "20", "1", "0"],
                                 ["합계", "61", "53", "8", "0"]]),
                 note="edudoc/REVIEW.md §2 (숫자로 본 결과), Figure R.1. 당시 11건이던 한계는 지금 14건이고 5건을 고쳤다. 가장 큰 변화는 문체가 아니라 내용의 정정(결론 문장 자체가 바뀜).")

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
    s = slide_table(CE, "다음에 풀 것: 처리량, 서버 장애, 그리고 남은 한계 7건",
                    ["항목", "목표", "지금", "다음에 할 일"],
                    [["쓰기 처리량", "500 ~ 1,000 TPS", "193 ~ 239 TPS (미달)", "CPU 부족이 다음 병목인지 측정으로 확정"],
                     ["읽기 응답 시간", "p95 50ms 미만", "2,000 RPS 에서 47~189ms (미달)", "게이트웨이와 카탈로그의 요청당 CPU 줄이기"],
                     ["서버(VM)·컨트롤 플레인 장애", "정확성 유지", "미검증", "VM 을 실제로 꺼 보고 같은 불변식 검사"],
                     ["결제 직후 죽은 주문 (한계 4)", "주문 누락 0", "미수정, 실제 발생", "끝나지 않은 주문을 찾아 정리하는 작업"],
                     ["이미지 취약점", "HIGH 0 유지", "HIGH 0 (달성)", "정기 재스캔 자동화"]],
                    size=12.5, bold1=True, label="표 (다음에 풀 것)", widths=[2.6, 1.9, 2.8, 4.2],
                    bullets=["'다음에 할 일'은 계획이지 결과가 아니다. 용어는 edudoc/07-glossary.md 에서 찾는다."],
                    note="edudoc/05-testing-and-measurement.md §5.6, docs/known-limitations.md. 다음에 할 일 열은 이 덱 작성자의 제안이다.", tail=0.5)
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
    A("| `figures/*.png` | 교재 Mermaid 블록을 `mmdc -b white -s 3 -w 6000` 으로 렌더한 그림 |")
    A("| `DEVOPS_edudoc.pptx` | 16:9(13.333×7.5in) 덱 |\n")
    A("## 빌드 방법\n")
    A("```bash")
    A("# 사전 조건: python-pptx 1.0.2 + Pillow, mmdc(/opt/homebrew/bin/mmdc)")
    A("/opt/anaconda3/bin/python3 edudoc/slides/build_deck.py             # 그림이 있으면 재사용")
    A("/opt/anaconda3/bin/python3 edudoc/slides/build_deck.py --rerender  # 그림 전부 다시 렌더")
    A("```\n")
    A("빌드는 (1) 인용할 수치가 측정 원본(`EVIDENCE` 에 적은 증빙 파일)에 실제로 있는지, (2) 텍스트 상자·표·그림이 슬라이드 안에 들어가는지, "
      "(3) 그림 속 글자가 7.5pt 이상인지, (4) 저장 후 재검사(경계, 그림 종횡비, 글꼴, 발표자 노트)를 통과해야 끝난다. 하나라도 어기면 `BuildError` 로 실패한다. "
      "`PROGRESS.md` 같은 요약 문서의 문구에는 의존하지 않는다.\n")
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
    A("그림 속 16px 글자가 7.5pt(`in/px >= 0.00217`)보다 작아지는 그림은 배치하지 않는다. "
      "`mmdc` 는 화면보다 넓은 그림을 몰래 줄이므로, 폭을 6000px 로 주고 그림이 폭에 꽉 차면 빌드를 멈춘다. 작던 그림은 교재에서 나누거나 방향을 바꿨다.\n")
    A("| 그림 | 이유 |\n|---|---|")
    if not EXCLUDED:
        A("| 없음 | 모든 그림이 기준을 통과했다 |")
    for n, why in EXCLUDED:
        A(f"| Figure {n} | {why} |")
    A("")
    A("07장(용어집)의 Figure 7.1 은 용어집이라 슬라이드 대상에서 뺐다. `edudoc/` 밖에서 가져온 그림은 Figure L.1(`docs/known-limitations.md`) 한 개뿐이다. 같은 문서의 Figure L.2·L.3 은 렌더만 하고 쓰지 않았다.\n")
    A("## 아이콘\n")
    A("`docs/assets/icons/` 의 공식 PNG 만 사용했다. 색·비율 변형, 자르기, 회전 없음(종횡비를 원본 그대로 계산해 배치하고 저장 후 재검사). 출처·고지는 `docs/assets/icons/SOURCES.md`.\n")
    for n, used in ICONS_USED:
        A(f"- 슬라이드 {n} (기술 스택): " + ", ".join(f"`{u}.png`" for u in used))
    A("- 상표 고지 한 줄: 기술 스택 슬라이드와 마지막 슬라이드(Redis 고지 문구 포함)")
    A("- **Spring Boot 는 텍스트 라벨**: SOURCES.md 에 \"Use of any Spring Marks logo is reserved solely for use by Broadcom\" 이라 적혀 있어 로고를 넣지 않았다. "
      "Apache Kafka(ASF 서면 승인 요구)·PostgreSQL(변형·타 로고와 병치 금지)·Docker(여백 규정)는 SOURCES.md 가 제약을 적어 둔 항목이다. 이 덱에서는 식별 목적으로 넣었으므로 공개 배포 전 소유자 판단이 필요하다.\n")
    A("## 시각 검증\n")
    A("**LibreOffice 로 확인, PowerPoint·Google Slides 미확인.**\n")
    A("- 2026-12-23 에 이 덱을 LibreOffice 로 PDF 와 PNG 로 변환해 전 쪽을 눈으로 확인했다(글자 넘침, 겹침, 잘림).")
    A("- 그 환경에서는 글꼴이 Noto 계열로 대체될 수 있다. PowerPoint 와 Google Slides 에서는 글줄바꿈이 한두 줄 달라질 수 있으니 처음 열 때 훑어보기를 권한다.\n")
    A("## 알려진 호환성 주의점\n")
    A("- **글꼴**: 한글 `Noto Sans KR`, 코드 `Roboto Mono` 를 모든 run 에 latin/east-asian/complex-script 로 지정했다. 둘 다 Google Slides 기본 제공 글꼴이다. "
      "pptx 에 글꼴을 내장하지 않았으므로 PowerPoint 에서 열면 시스템에 없을 때 대체 글꼴로 보인다.")
    A("- 줄 간격은 고정 pt(`spcPts`)로 지정했다. Slides 가 글꼴 고유 줄 높이를 쓰면 몇 줄이 약간 더 높아질 수 있다.")
    A("- 표는 네이티브 표이며 표 스타일 ID 를 쓰지 않고 셀마다 채우기·테두리를 직접 지정했다. 행 높이는 추정값이라 Slides 가 글줄 수에 맞춰 늘릴 수 있다.")
    A("- 불릿은 `buChar` 단락 속성이다. 그림은 PNG, 그림자·그룹·SmartArt·애니메이션·내장 글꼴은 쓰지 않았다. 제목 아래 강조 선과 장 구분의 선은 얇은 채움 텍스트 상자다.")
    A("- Mermaid 그림 속 글자는 이미지라 글꼴 대체의 영향을 받지 않는다. 대신 Slides 안에서 편집할 수 없다.")
    A("- 발표자 노트에 교재의 해당 절 경로를 적었다. Slides 변환 시 노트가 유지되는지는 변환 후 확인이 필요하다.\n")
    A("## 세는 방법이 다른 숫자\n")
    A("| 항목 | 교재(edudoc) | 다른 문서 | 덱의 처리 |\n|---|---|---|---|")
    A("| 구축 중 막힌 횟수 | 02장 2.6: 8건(사례 3·4·5·6·8·9·10·11) | PROGRESS.md Phase 0 비고: 7건(TS-008 제외) | 표는 교재 값을 쓰고 노트에 차이를 적음 |")
    A("| 테스트 건수 | 최초(12-04) 35 + 23, 지금(12-23) 62 + 110 | 같음 | 최초 값에는 '최초'라고 적음 |")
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
