#!/usr/bin/env python3
"""Marp 원본(slides*.md)을 PPTX 로 바꾼다. 같은 원본에서 PDF·HTML·PPTX 를 만든다.

portfolio/generate_ppt.py 의 파서(parse_slides)를 쓰고, 배치는 Noto Sans KR 의 실제 글자 폭으로 계산한다.
  - 그림: Mermaid 와 막대그래프는 PPT 도형으로 그린다(portfolio/deckfig). 화면 캡처와 아이콘만 그림 파일이다.
  - 크기: 표 12pt, 목록 14pt, 그림 속 글 11.5pt(그래프 11pt)보다 작게 줄이지 않는다.
    한 장에 안 들어가면 그림 장과 글 장으로 나누고 오른쪽 위에 1/2, 2/2 를 적는다.
  - 나눠도 안 들어가면 경고를 출력하고 비정상 종료 코드를 돌려준다.
사용: python3 generate_role_ppt.py slides-sre.md DEVOPS_Portfolio_SRE.pptx "푸터 문구"
"""
import re
import sys
from pathlib import Path

from lxml import etree
from PIL import Image
from pptx import Presentation
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Emu, Inches, Pt

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from deckfig import diagram as D  # noqa: E402
from deckfig import metrics as M  # noqa: E402
from deckfig import shapes as S  # noqa: E402
from deckfig.charts import CHARTS  # noqa: E402
from deckfig.layouts import LAYOUTS  # noqa: E402
from generate_ppt import parse_slides  # noqa: E402

BLUE, DARK, GRAY, LIGHT, RED, GREEN = "2E5C8A", "1C2833", "52606D", "EAF2F8", "C0392B", "1E8449"
W, H, X0 = 13.333, 7.5, .6
CW = W - 2 * X0
TMIN, BMIN, GAP = 12, 14, .2
WARN = []
MARK = re.compile("[\x02\x03]")


def clean(t):
    return MARK.sub("", t)


def lh(pt):
    return pt * M.LINE / 72


def lines(t, pt, w, bold=False):
    """줄 수. 다른 프로그램에서 글이 조금 넓어져도 견디게 폭의 4% 를 남긴다."""
    ls, wide = M.wrap(clean(t), pt, w * .96, bold)
    return len(ls), bool(wide)


def runs(p, text, pt, color, bold=False):
    """\\x02 와 \\x03 사이는 굵게."""
    p.line_spacing = M.SPACING
    p._p.get_or_add_pPr().set("eaLnBrk", "0")
    for i, part in enumerate(re.split("([\x02\x03])", text)):
        if part == "\x02":
            on = True
        elif part == "\x03":
            on = False
        elif part:
            r = p.add_run()
            r.text = part
            S.style_run(r, pt, color, bold or (i > 0 and on))


def add_text(slide, x, y, w, h, text, pt, color=DARK, bold=False, fill=None, anchor="t", pad=0, align="l"):
    if fill:
        S.shape(slide, "round", x, y, w, h, fill)
    t = slide.shapes.add_textbox(Inches(x + pad), Inches(y), Inches(w - 2 * pad), Inches(h))
    tf = t.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = {"t": MSO_ANCHOR.TOP, "m": MSO_ANCHOR.MIDDLE}[anchor]
    tf.paragraphs[0].alignment = S.ALIGN[align]
    runs(tf.paragraphs[0], text, pt, color, bold)
    return t


# ---- 목록 --------------------------------------------------------------------
IND, BGAP = .24, 7


def bullets_h(items, pt, w, gap=BGAP):
    return sum(lines(t, pt, w - IND, "\x02" in t)[0] * lh(pt) for t in items) + (len(items) - 1) * gap / 72 + .04


def cols2(items, pt, w):
    """목록을 두 단으로 나눴을 때 (왼쪽 개수, 높이). 순서는 위에서 아래, 왼쪽에서 오른쪽."""
    cw = (w - .4) / 2
    return min(((k, max(bullets_h(items[:k], pt, cw), bullets_h(items[k:], pt, cw))) for k in range(1, len(items))), key=lambda v: v[1])


def add_bullets(slide, x, y, w, items, pt, gap=BGAP):
    t = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(bullets_h(items, pt, w, gap)))
    tf = t.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    for n, it in enumerate(items):
        p = tf.paragraphs[0] if n == 0 else tf.add_paragraph()
        if n < len(items) - 1:
            p.space_after = Pt(gap)
        runs(p, it, pt, DARK)
        pr = p._p.get_or_add_pPr()
        pr.set("marL", str(int(Inches(IND))))
        pr.set("indent", str(-int(Inches(IND))))
        c = etree.SubElement(pr, qn("a:buClr"))
        etree.SubElement(c, qn("a:srgbClr")).set("val", BLUE)
        etree.SubElement(pr, qn("a:buFont")).set("typeface", "Arial")
        etree.SubElement(pr, qn("a:buChar")).set("char", "•")


# ---- 표 ----------------------------------------------------------------------
PX, PY = .1, .055


def col_widths(rows, w, pt):
    """칸마다 가장 긴 어절은 보장하고, 남는 폭은 글이 긴 칸에 준다."""
    nc = max(map(len, rows))
    cell = lambda r, c: clean(rows[r][c]) if c < len(rows[r]) else ""
    pad = 2 * PX + .06
    need = [max(M.width(t, pt, True) for r in range(len(rows)) for t in cell(r, c).split(" ")) * 1.02 + pad for c in range(nc)]
    nat = [max(M.width(cell(r, c), pt, True) for r in range(len(rows))) * 1.02 + pad for c in range(nc)]
    if sum(nat) <= w:
        return [n + (w - sum(nat)) * n / sum(nat) for n in nat]
    lo, hi = 0, max(nat)
    for _ in range(40):  # 상한 c 를 찾아 min(자연 폭, c) 의 합을 전체 폭에 맞춘다
        c = (lo + hi) / 2
        lo, hi = (c, hi) if sum(max(q, min(n, c)) for n, q in zip(nat, need)) < w else (lo, c)
    ws = [max(q, min(n, lo)) for n, q in zip(nat, need)]
    return [v * w / sum(ws) for v in ws]


def table_plan(rows, pt, w):
    """(칸 폭, 줄 높이, 어절이 칸보다 넓은가)"""
    cws, hs, bad = col_widths(rows, w, pt), [], False
    for ri, r in enumerate(rows):
        n = 1
        for c, cw in enumerate(cws):
            k, wide = lines(r[c] if c < len(r) else "", pt, cw - 2 * PX, ri == 0 or c == 0 or bool(re.match("\x02?(PASS|FAIL)|.*\x02", r[c] if c < len(r) else "")))
            n, bad = max(n, k), bad or wide
        hs.append(n * lh(pt) + 2 * PY)
    return cws, hs, bad


def add_table(slide, x, y, w, rows, pt, extra=0.0):
    cws, hs, _ = table_plan(rows, pt, w)
    hs = [v + extra for v in hs]
    fr = slide.shapes.add_table(len(rows), len(cws), Inches(x), Inches(y), Inches(w), Inches(sum(hs)))
    tb = fr.table
    for c, cw in enumerate(cws):
        tb.columns[c].width = Emu(int(Inches(cw)))
    for r, rh in enumerate(hs):
        tb.rows[r].height = Emu(int(Inches(rh)))
        for c in range(len(cws)):
            cell, txt = tb.cell(r, c), rows[r][c] if c < len(rows[r]) else ""
            cell.margin_left = cell.margin_right = Inches(PX)
            cell.margin_top = cell.margin_bottom = Inches(PY - .02)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            cell.text_frame.word_wrap = True
            t = clean(txt)
            col = "FFFFFF" if r == 0 else RED if t.startswith("FAIL") else GREEN if t.startswith("PASS") else DARK
            runs(cell.text_frame.paragraphs[0], txt, pt, col, r == 0 or c == 0 or col in (RED, GREEN))
            cell.fill.solid()
            cell.fill.fore_color.rgb = S.rgb(BLUE if r == 0 else "FFFFFF" if r % 2 else "F1F5F8")
    return sum(hs)


# ---- 그림 --------------------------------------------------------------------
class Fig:
    """도형으로 그릴 그림이거나(key), 화면 캡처(file)."""

    def __init__(self, base, rel):
        f = (base / rel).resolve()
        self.file, self.key, self.stem = None, None, f.stem
        if f.with_suffix(".mmd").exists():
            self.key = f.stem
            self.src = f.with_suffix(".mmd").read_text(encoding="utf-8")
        elif f.stem in CHARTS:
            self.key, self.src = f.stem, None
        else:
            self.file = f
            with Image.open(f) as im:
                self.wh = im.size

    @property
    def floor(self):
        return 11 if self.key in CHARTS else 11.5

    def pt(self, w, h):
        if self.file:  # 캡처: 높이에 막혀 더 키울 수 없거나 폭이 5.5in 이상
            return 16 if w >= 5.5 or h * self.wh[0] / self.wh[1] <= w else 0
        return D.plan(self.key, w, h)[0]

    def draw(self, slide, x, y, w, h):
        if self.file:
            k = min(w / self.wh[0], h / self.wh[1])
            pw, ph = self.wh[0] * k, self.wh[1] * k
            p = slide.shapes.add_picture(str(self.file), Inches(x + (w - pw) / 2), Inches(y + (h - ph) / 2), Inches(pw), Inches(ph))
            p._element.nvPicPr.cNvPr.set("descr", f"실제 화면 캡처: {self.stem}")
        else:
            h = min(h, w * .5 if self.key in CHARTS else h)
            D.draw(slide, self.key, x, y, w, h)


# ---- 장 ----------------------------------------------------------------------
class Deck:
    def __init__(self, footer):
        self.p = Presentation()
        self.p.slide_width, self.p.slide_height = Inches(W), Inches(H)
        self.footer, self.pages = footer, []

    def page(self, sl, part=0, parts=1, lead=True):
        """머리말과 꼬리말을 그리고 (장, 본문 위, 본문 아래)를 돌려준다."""
        s = self.p.slides.add_slide(self.p.slide_layouts[5])
        s._element.cSld.set("name", f"md{sl['no']}-{part + 1}/{parts}")
        t, tw = s.shapes.title, CW - (.9 if parts > 1 else 0)
        pt = 24
        while lines(sl["title"], pt, tw, True)[0] > 2:
            pt -= 1
        n = lines(sl["title"], pt, tw, True)[0]
        th = n * lh(pt) + .04
        t.left, t.top, t.width, t.height = Inches(X0), Inches(.4), Inches(tw), Inches(th)
        tf = t.text_frame
        tf.word_wrap, tf.auto_size, tf.vertical_anchor = True, MSO_AUTO_SIZE.NONE, MSO_ANCHOR.TOP
        tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
        tf.paragraphs[0].alignment = PP_ALIGN.LEFT
        tl = M.wrap(clean(sl["title"]), pt, tw * .96, True)[0]
        for i, part in enumerate(tl):  # 두 줄이면 어절 사이에서 끊는다("TS-126" 이 갈라지지 않게)
            if i:
                tf.paragraphs[0].add_line_break()
            runs(tf.paragraphs[0], part, pt, BLUE, True)
        if parts > 1:
            S.shape(s, "pill", W - X0 - .7, .44, .7, .34, BLUE, text=f"{part + 1}/{parts}", pt=12, color="FFFFFF", bold=True)
        y = .4 + th + .12
        if lead and sl["lead"]:
            n = lines(sl["lead"], 16, CW - .4, True)[0]
            h = n * lh(16) + .2
            add_text(s, X0, y, CW, h, clean(sl["lead"]), 16, bold=True, fill=LIGHT, anchor="m", pad=.2)
            y += h
        bot = H - .5
        if sl["caption"]:
            h = lines(sl["caption"], 11, CW, "\x02" in sl["caption"])[0] * lh(11)
            bot -= h
            add_text(s, X0, bot, CW, h, sl["caption"], 11, GRAY)
            s.notes_slide.notes_text_frame.text = clean(sl["caption"])
        self.pages.append(s)
        return s, y + GAP, bot - GAP

    def cover(self, sl, base):
        s = self.p.slides.add_slide(self.p.slide_layouts[5])
        s._element.cSld.set("name", f"md{sl['no']}-1/1")
        t = s.shapes.title
        t.left, t.top, t.width, t.height = Inches(X0), Inches(1.0), Inches(CW), Inches(lh(40) + .04)
        t.text_frame.margin_left = t.text_frame.margin_top = t.text_frame.margin_bottom = 0
        t.text_frame.vertical_anchor, t.text_frame.auto_size = MSO_ANCHOR.TOP, MSO_AUTO_SIZE.NONE
        t.text_frame.paragraphs[0].alignment = PP_ALIGN.LEFT
        runs(t.text_frame.paragraphs[0], clean(sl["title"]), 40, BLUE, True)
        y = 1.95
        h = lines(sl["sub"], 22, CW, True)[0] * lh(22)
        add_text(s, X0, y, CW, h, clean(sl["sub"]), 22, bold=True)
        y += h + .35
        h = lines(sl["lead"], 18, CW - .5, True)[0] * lh(18) + .4
        add_text(s, X0, y, CW, h, clean(sl["lead"]), 18, bold=True, fill=LIGHT, anchor="m", pad=.25)
        y += h + .4
        self.icons(s, sl, base, y, H - 1.4)
        h = lines(sl["caption"], 12, CW)[0] * lh(12)
        add_text(s, X0, H - .6 - h, CW, h, sl["caption"], 12, GRAY)
        s.notes_slide.notes_text_frame.text = clean(sl["caption"])
        self.pages.append(s)

    def icons(self, s, sl, base, y, bot):
        named = any(n for row in sl["icons"] for _, n in row)
        cols = max(len(r) for r in sl["icons"])
        rh = min(1.15, (bot - y) / len(sl["icons"])) if named else .8
        step = CW / cols if named else min(.8, CW / cols)
        for r, row in enumerate(sl["icons"]):
            for c, (p, name) in enumerate(row):
                f = (base / p).resolve()
                with Image.open(f) as im:
                    iw, ih = im.size
                z = .56
                k = z / max(iw, ih)
                cx = X0 + step * (c + .5) if named else X0 + z / 2 + step * c
                pic = s.shapes.add_picture(str(f), Inches(cx - iw * k / 2), Inches(y + r * rh + (z - ih * k) / 2), Inches(iw * k), Inches(ih * k))
                pic._element.nvPicPr.cNvPr.set("descr", f"{name or f.stem} 아이콘")
                if name:
                    add_text(s, cx - step / 2, y + r * rh + z + .06, step, lh(13) + .02, name, 13, align="c")
        return y + rh * len(sl["icons"])

    def footers(self):
        n = len(self.pages)
        for i, s in enumerate(self.pages, 1):
            add_text(s, X0, H - .36, CW - 1.2, .22, self.footer, 10, "6B7780")
            add_text(s, W - X0 - 1, H - .36, 1, .22, f"{i} / {n}", 10, "6B7780", align="r")


def body(sl, w, room, tmax=16, bmax=18):
    """표와 목록이 (w, room) 에 들어가는 가장 큰 글자. (표 pt, 목록 pt, 표 높이, 목록 높이) 또는 None"""
    t, b = tmax, bmax
    while True:
        th = bh = 0
        ok = True
        if sl["table"]:
            _, hs, wide = table_plan(sl["table"], t, w)
            th, ok = sum(hs), not wide
        if sl["bullets"]:
            bh = bullets_h(sl["bullets"], b, w)
        gap = GAP if th and bh else 0
        if ok and th + bh + gap <= room:
            return t, b, th, bh
        if t <= TMIN and b <= BMIN:
            return None
        t, b = max(TMIN, t - .5), max(BMIN, b - .5)


def put_body(s, sl, x, y, w, bot, plan):
    t, b, th, bh = plan
    room = bot - y - th - bh - (GAP if th and bh else 0)
    if sl["table"]:
        ex = min(.16, max(0, room) / len(sl["table"]))
        y += add_table(s, x, y, w, sl["table"], t, ex) + GAP
    if sl["bullets"]:
        n = len(sl["bullets"])
        gap = BGAP if sl["table"] or n < 2 or w < CW else min(20, BGAP + room * 72 / (n - 1))  # 목록만 있는 장은 줄 사이를 넓힌다
        add_bullets(s, x, y, w, sl["bullets"], b, gap)


def build(src: Path, out: Path, footer: str):
    base = src.parent
    slides = [dict(sl, no=i) for i, sl in enumerate(parse_slides(src.read_text(encoding="utf-8")), 1)]
    missing, figs = 0, {}
    for sl in slides:
        sl["fig"] = None
        for rel in filter(None, [sl["split"]] + sl["images"]):
            if not (base / rel).resolve().exists():
                print(f"MISSING IMAGE: {rel}", file=sys.stderr)
                missing += 1
                continue
            sl["fig"] = Fig(base, rel)
            if sl["fig"].key:
                figs[sl["fig"].key] = sl["fig"].src
        if len(sl["images"]) + bool(sl["split"]) > 1 or sl["paras"] or sl["ph"]:
            WARN.append(f"{src.name} slide {sl['no']}: 배치를 지원하지 않는 내용")
    D.prepare(figs)
    d = Deck(footer)
    probe = Deck(footer)  # 머리말 높이를 재는 데만 쓴다
    for sl in slides:
        tag = f"{src.name} slide {sl['no']}"
        if sl["no"] == 1:
            d.cover(sl, base)
            continue
        _, y, bot = probe.page(sl)
        fig, has = sl["fig"], bool(sl["table"] or sl["bullets"])
        if sl["icons"]:
            s, y, bot = d.page(sl)
            d.icons(s, sl, base, y + .1, bot)
        elif not fig:
            plan = body(sl, CW, bot - y)
            if not plan:
                WARN.append(f"{tag}: 본문이 최소 크기로도 넘친다")
                plan = (TMIN, BMIN, sum(table_plan(sl["table"], TMIN, CW)[1]) if sl["table"] else 0, bullets_h(sl["bullets"], BMIN, CW) if sl["bullets"] else 0)
            s, y, bot = d.page(sl)
            put_body(s, sl, X0, y, CW, bot, plan)
        elif not has:
            if fig.pt(CW, bot - y) < fig.floor:
                WARN.append(f"{tag}: 그림 글자 {fig.pt(CW, bot - y)}pt")
            s, y, bot = d.page(sl)
            fig.draw(s, X0, y, CW, bot - y)
        else:
            done = False
            if sl["split"] and fig.key not in LAYOUTS:  # 손으로 배치한 그림은 가로로 넓어 위아래로 놓는다
                for frac in (.38, .42, .46, .5):  # 왼쪽 글, 오른쪽 그림
                    lw = CW * frac
                    plan = body(sl, lw, bot - y, 14, 16)
                    if plan and fig.pt(CW - lw - .4, bot - y) >= (13 if fig.key and fig.key not in CHARTS else 11.5 if fig.key else 0):
                        s, y, bot = d.page(sl)
                        put_body(s, sl, X0, y, lw, bot, plan)
                        fig.draw(s, X0 + lw + .4, y, CW - lw - .4, bot - y)
                        done = True
                        break
            if not done:  # 위 그림, 아래 글
                for two, more, tm, bm in [(t, m, *z) for m in (.5, 0) for t in (False, True) for z in ((14, 16), (13, 15), (12, 14))]:
                    if two and len(sl["bullets"]) < 3:
                        continue
                    th = sum(table_plan(sl["table"], tm, CW)[1]) if sl["table"] else 0
                    bh = bullets_h(sl["bullets"], bm, CW) if sl["bullets"] else 0
                    if two:
                        k, bh = cols2(sl["bullets"], bm, CW)
                    used = th + bh + (GAP if th and bh else 0)
                    fh = bot - y - used - GAP
                    if fh > 1.2 and fig.pt(CW, fh) >= fig.floor + (more if fig.key else 0):
                        s, y, bot = d.page(sl)
                        fig.draw(s, X0, y, CW, fh)
                        yb = y + fh + GAP
                        if two:
                            if th:
                                yb += add_table(s, X0, yb, CW, sl["table"], tm) + GAP
                            cw = (CW - .4) / 2
                            add_bullets(s, X0, yb, cw, sl["bullets"][:k], bm)
                            add_bullets(s, X0 + cw + .4, yb, cw, sl["bullets"][k:], bm)
                        else:
                            put_body(s, sl, X0, yb, CW, bot, (tm, bm, th, bh))
                        done = True
                        break
            if not done:  # 두 장으로 나눈다
                s, y, bot = d.page(sl, 0, 2)
                if fig.key and fig.pt(CW, bot - y) < fig.floor:
                    WARN.append(f"{tag}: 그림 글자 {fig.pt(CW, bot - y)}pt")
                fig.draw(s, X0, y, CW, bot - y)
                s, y, bot = d.page(sl, 1, 2, lead=False)
                plan = body(sl, CW, bot - y, 18, 20)
                if not plan:
                    WARN.append(f"{tag}: 나눈 뒤에도 본문이 넘친다")
                    continue
                put_body(s, sl, X0, y + .1, CW, bot, plan)
    d.footers()
    d.p.core_properties.title = clean(f"{slides[0]['title']} · {slides[0]['sub']}")
    d.p.save(out)
    print(f"wrote {out.name} ({len(slides)} md → {len(d.pages)} slides, 도형 그림 {len(figs)}종, missing images: {missing})")
    return missing


if __name__ == "__main__":
    if len(sys.argv) < 4:
        sys.exit(__doc__)
    miss = build(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), sys.argv[3])
    for w in WARN:
        print("WARN", w, file=sys.stderr)
    sys.exit(1 if (miss or WARN) else 0)
