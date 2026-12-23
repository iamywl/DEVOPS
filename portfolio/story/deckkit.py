"""PPT 도형 도우미. 같은 호출로 PowerPoint 도형과 미리보기 PNG 를 함께 그린다.

글이 상자를 넘으면 PROBLEMS 에 쌓이고 빌드가 실패한다. 미리보기는 실제 PowerPoint 화면이 아니다.
"""
import math
import re
from pathlib import Path

from lxml import etree
from PIL import Image, ImageDraw, ImageFont
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION
from pptx.enum.dml import MSO_LINE, MSO_THEME_COLOR as T
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parents[2]
ICONS = ROOT / "docs/assets/icons"
FONT = "Apple SD Gothic Neo"
FONT_FILE = "/System/Library/Fonts/AppleSDGothicNeo.ttc"
SW, SH, PX = 13.333, 7.5, 100
# 이름: (테마 색, hex). 색을 바꾸려면 테마만 고치면 된다.
COL = {
    "ink": (T.TEXT_1, "17313B"), "white": (T.BACKGROUND_1, "FFFFFF"),
    "gray": (T.TEXT_2, "52656D"), "pale": (T.BACKGROUND_2, "EEF3F4"),
    "teal": (T.ACCENT_1, "12776C"), "coral": (T.ACCENT_2, "C8432B"),
    "gold": (T.ACCENT_3, "E9A820"), "mint": (T.ACCENT_4, "D3ECE7"),
    "rose": (T.ACCENT_5, "FADFD8"), "sand": (T.ACCENT_6, "FCEFCB"),
}
THEME_TAGS = {"dk1": "ink", "lt1": "white", "dk2": "gray", "lt2": "pale", "accent1": "teal",
              "accent2": "coral", "accent3": "gold", "accent4": "mint", "accent5": "rose", "accent6": "sand"}
PROBLEMS = []
_fonts = {}


def pil_font(pt, bold):
    k = (pt, bold)
    if k not in _fonts:
        _fonts[k] = ImageFont.truetype(FONT_FILE, round(pt / 72 * PX * 4), index=6 if bold else 0)
    return _fonts[k]


def width(s, pt, bold):
    return pil_font(pt, bold).getlength(s) / 4 / PX * 1.03  # 3% 여유


def wrap(text, pt, w, bold):
    out = []
    for para in text.split("\n"):
        cur = ""
        for word in para.split(" "):
            t = f"{cur} {word}" if cur else word
            if width(t, pt, bold) <= w:
                cur = t
            else:
                if cur:
                    out.append(cur)
                cur = word
                if width(word, pt, bold) > w:
                    PROBLEMS.append(f"단어가 상자보다 넓다: {word!r} ({pt}pt, {w:.2f}in)")
        out.append(cur)
    return out


class Box:
    def __init__(self, shape, x, y, w, h):
        self.s, self.x, self.y, self.w, self.h = shape, x, y, w, h

    def side(self, n):  # 0 위, 1 왼쪽, 2 아래, 3 오른쪽
        return [(self.x + self.w / 2, self.y), (self.x, self.y + self.h / 2),
                (self.x + self.w / 2, self.y + self.h), (self.x + self.w, self.y + self.h / 2)][n]


class Deck:
    def __init__(self, title):
        self.p = Presentation()
        self.p.slide_width, self.p.slide_height = Inches(SW), Inches(SH)
        self.p.core_properties.title = title
        self.p.core_properties.author = "DEVOPS"
        self._theme()
        self.layout = self.p.slide_layouts[5]  # Title Only
        for lay in list(self.p.slide_layouts):
            if lay is not self.layout and lay.name != self.layout.name:
                self.p.slide_layouts.remove(lay)
        for ph in list(self.p.slide_master.placeholders) + list(self.layout.placeholders):
            if ph.placeholder_format.type == 1 or ph.placeholder_format.idx == 0:
                ph.left, ph.top, ph.width, ph.height = Inches(.6), Inches(.42), Inches(10.6), Inches(.62)
            elif ph.placeholder_format.idx == 1:
                ph.left, ph.top, ph.width, ph.height = Inches(.6), Inches(1.9), Inches(12.1), Inches(4.9)
            else:
                ph._element.getparent().remove(ph._element)
        self.sections, self.sec, self.images, self.n = [], None, [], 0

    def _theme(self):
        part = next(r.target_part for r in self.p.slide_master.part.rels.values() if r.reltype.endswith("/theme"))
        root = etree.fromstring(part.blob)
        a = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
        for tag, name in THEME_TAGS.items():
            el = root.find(f".//{a}clrScheme/{a}{tag}")
            for c in list(el):
                el.remove(c)
            etree.SubElement(el, a + "srgbClr").set("val", COL[name][1])
        for f in ("majorFont", "minorFont"):
            for t in ("latin", "ea"):
                root.find(f".//{a}{f}/{a}{t}").set("typeface", FONT)
        part._blob = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)

    # ---- 슬라이드 ----
    def section(self, name):
        self.sec = name
        self.sections.append((name, []))

    def slide(self, title, lead="", source="", notes="", dark=False):
        self.n += 1
        self.s = self.p.slides.add_slide(self.layout)
        self.sections[-1][1].append(self.s.slide_id)
        self.dark = dark
        self.im = Image.new("RGB", (round(SW * PX), round(SH * PX)), "#" + COL["ink" if dark else "white"][1])
        self.d = ImageDraw.Draw(self.im)
        self.images.append(self.im)
        if dark:
            self.s.background.fill.solid()
            self.s.background.fill.fore_color.theme_color = COL["ink"][0]
        t = self.s.shapes.title
        if dark:
            t.left, t.top, t.width, t.height = Inches(.8), Inches(2.1), Inches(11.6), Inches(1.0)
        self._fill(t.text_frame, title, 40 if dark else 28, True, "white" if dark else "ink", "l", "m")
        self._preview(title, *((.8, 2.1, 11.6, 1.0, 40) if dark else (.6, .42, 10.6, .62, 28)), True,
                      "white" if dark else "ink", "l", "m")
        if not dark:
            self.box(11.45, .5, 1.28, .42, self.sec, "ink", "white", 12, True)
            if lead:
                self.text(.6, 1.1, 12.1, .62, lead, 16, "gray")
            self.text(.6, 7.02, 11.2, .3, ("출처: " + source) if source else "", 10, "gray")
            self.text(12.0, 7.02, .73, .3, str(self.n), 10, "gray", "r")
        if notes:
            self.s.notes_slide.notes_text_frame.text = notes + (f"\n\n출처: {source}" if source else "")

    # ---- 글 ----
    def _fill(self, tf, text, pt, bold, color, align, anchor):
        tf.word_wrap = True
        tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
        tf.vertical_anchor = {"t": MSO_ANCHOR.TOP, "m": MSO_ANCHOR.MIDDLE}[anchor]
        for i, line in enumerate(text.split("\n")):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            p.alignment = {"l": PP_ALIGN.LEFT, "c": PP_ALIGN.CENTER, "r": PP_ALIGN.RIGHT}[align]
            p._p.get_or_add_pPr().set("eaLnBrk", "0")  # 한글 단어 중간에서 줄을 바꾸지 않는다
            for j, seg in enumerate(re.split(r"\*\*", line)):
                if seg:
                    r = p.add_run()
                    r.text = seg
                    r.font.size, r.font.bold = Pt(pt), bold or j % 2 == 1
                    r.font.color.theme_color = COL[color][0]

    def _preview(self, text, x, y, w, h, pt, bold, color, align, anchor):
        plain = text.replace("**", "")
        lines = wrap(plain, pt, w, bold or "**" in text)
        lh = pt / 72 * 1.24
        if lh * len(lines) > h + .02:
            PROBLEMS.append(f"슬라이드 {self.n}: 글이 상자를 넘는다 ({len(lines)}줄 {lh*len(lines):.2f} > {h:.2f}in): {plain[:30]!r}")
        f = ImageFont.truetype(FONT_FILE, round(pt / 72 * PX), index=6 if bold else 0)
        ty = y + (h - lh * len(lines)) / 2 if anchor == "m" else y
        for ln in lines:
            lw = f.getlength(ln) / PX
            tx = {"l": x, "c": x + (w - lw) / 2, "r": x + w - lw}[align]
            self.d.text((tx * PX, ty * PX), ln, font=f, fill="#" + COL[color][1])
            ty += lh

    def _bounds(self, x, y, w, h, what):
        if x < 0 or y < 0 or x + w > SW + .001 or y + h > SH + .001:
            PROBLEMS.append(f"슬라이드 {self.n}: 화면 밖 {what}")

    def text(self, x, y, w, h, text, pt=14, color="ink", align="l", bold=False, anchor="t"):
        if not text:
            return
        self._bounds(x, y, w, h, text[:20])
        if self.dark and color == "ink":
            color = "white"
        tb = self.s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
        self._fill(tb.text_frame, text, pt, bold, color, align, anchor)
        self._preview(text, x, y, w, h, pt, bold, color, align, anchor)

    # ---- 도형 ----
    def box(self, x, y, w, h, text="", fill="pale", color="ink", pt=14, bold=False, line=None, shape="round",
            align="c", anchor="m", pad=.1, dash=False):
        self._bounds(x, y, w, h, text[:20])
        kind = {"round": MSO_SHAPE.ROUNDED_RECTANGLE, "rect": MSO_SHAPE.RECTANGLE, "oval": MSO_SHAPE.OVAL,
                "can": MSO_SHAPE.CAN}[shape]
        s = self.s.shapes.add_shape(kind, Inches(x), Inches(y), Inches(w), Inches(h))
        s.shadow.inherit = False
        r = min(.1, h / 4)
        if shape == "round":
            s.adjustments[0] = r / min(w, h)
        if fill:
            s.fill.solid()
            s.fill.fore_color.theme_color = COL[fill][0]
        else:
            s.fill.background()
        if line:
            s.line.color.theme_color, s.line.width = COL[line][0], Pt(1.5)
            if dash:
                s.line.dash_style = MSO_LINE.DASH
        else:
            s.line.fill.background()
        bb = [x * PX, y * PX, (x + w) * PX, (y + h) * PX]
        kw = dict(fill="#" + COL[fill][1] if fill else None, outline="#" + COL[line][1] if line else None, width=2)
        if shape == "oval":
            self.d.ellipse(bb, **kw)
        else:
            self.d.rounded_rectangle(bb, r * PX if shape == "round" else 0, **kw)
        top = .16 if shape == "can" else 0
        if text:
            self._fill(s.text_frame, text, pt, bold, color, align, anchor)
            tf = s.text_frame
            tf.margin_left = tf.margin_right = Inches(pad)
            tf.margin_top = tf.margin_bottom = Inches(.05)
            self._preview(text, x + pad, y + .05 + top, w - 2 * pad, h - .1 - top, pt, bold, color, align, anchor)
        return Box(s, x, y, w, h)

    def link(self, a, sa, b, sb, color="gray", label="", dash=False, lx=0, ly=-.3, lw=1.6, pt=12):
        c = self.s.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, 0, 0, 0, 0)
        c.begin_connect(a.s, sa)
        c.end_connect(b.s, sb)
        self._arrow(c, a.side(sa), b.side(sb), color, dash, label, lx, ly, lw, pt)

    def arrow(self, x1, y1, x2, y2, color="gray", label="", dash=False, lx=0, ly=-.3, lw=1.6, pt=12):
        c = self.s.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
        self._arrow(c, (x1, y1), (x2, y2), color, dash, label, lx, ly, lw, pt)

    def _arrow(self, c, p, q, color, dash, label, lx, ly, lw, pt):
        c.line.color.theme_color, c.line.width = COL[color][0], Pt(2)
        if dash:
            c.line.dash_style = MSO_LINE.DASH
        ln = c.line._get_or_add_ln()
        etree.SubElement(ln, qn("a:tailEnd")).set("type", "triangle")
        hexc = "#" + COL[color][1]
        P, Q = [v * PX for v in p], [v * PX for v in q]
        L = math.dist(P, Q) or 1
        ux, uy = (Q[0] - P[0]) / L, (Q[1] - P[1]) / L
        k = 0
        while k < L - 8:
            e = min(k + (7 if dash else L), L - 8)
            self.d.line([P[0] + ux * k, P[1] + uy * k, P[0] + ux * e, P[1] + uy * e], fill=hexc, width=3)
            k += 12 if dash else L
        self.d.polygon([(Q[0], Q[1]), (Q[0] - ux * 11 - uy * 6, Q[1] - uy * 11 + ux * 6),
                        (Q[0] - ux * 11 + uy * 6, Q[1] - uy * 11 - ux * 6)], fill=hexc)
        if label:
            self.text((p[0] + q[0]) / 2 - lw / 2 + lx, (p[1] + q[1]) / 2 + ly, lw, .26 * (label.count("\n") + 1),
                      label, pt, color, "c", True)

    def icon(self, name, x, y, size=.5):
        f = ICONS / f"{name}.png"
        im = Image.open(f).convert("RGBA")
        k = size / max(im.size)
        w, h = im.size[0] * k, im.size[1] * k
        x, y = x + (size - w) / 2, y + (size - h) / 2
        pic = self.s.shapes.add_picture(str(f), Inches(x), Inches(y), Inches(w), Inches(h))
        pic._element.nvPicPr.cNvPr.set("descr", name)
        r = im.resize((max(1, round(w * PX)), max(1, round(h * PX))))
        self.im.paste(r, (round(x * PX), round(y * PX)), r)

    def bars(self, x, y, w, h, title, cats, vals, colors, fmt="0.0", vmax=None, target=None):
        """PowerPoint 차트(값 수정 가능). 막대 색은 범주마다 정한다. target 은 (값, 이름)."""
        cd = CategoryChartData()
        cd.categories = cats
        cd.add_series(title, vals)
        ch = self.s.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(x), Inches(y), Inches(w), Inches(h), cd).chart
        ch.has_legend, ch.has_title = False, True
        ch.chart_title.text_frame.text = title
        r = ch.chart_title.text_frame.paragraphs[0].runs[0]
        r.font.size, r.font.bold = Pt(14), True
        ch.font.size, ch.font.name = Pt(12), FONT
        va = ch.value_axis
        va.visible, va.has_major_gridlines, va.minimum_scale = False, False, 0
        vmax = vmax or max(vals) * 1.15
        va.maximum_scale = vmax
        ch.category_axis.format.line.color.theme_color = COL["gray"][0]
        pl = ch.plots[0]
        pl.gap_width, pl.has_data_labels = 60, True
        dl = pl.data_labels
        dl.number_format, dl.number_format_is_linked, dl.position = fmt, False, XL_LABEL_POSITION.OUTSIDE_END
        dl.font.size, dl.font.bold = Pt(14), True
        for i, c in enumerate(colors):
            f = pl.series[0].points[i].format.fill
            f.solid()
            f.fore_color.theme_color = COL[c][0]
        # 미리보기(대략의 위치)
        self._preview(title, x, y + .08, w, .3, 14, True, "ink", "c", "t")
        nl = max(c.count("\n") for c in cats) + 1
        top, bot, bw = y + .5, y + h - .12 - .22 * nl, w / len(vals)
        for i, v in enumerate(vals):
            bx, bh = x + bw * (i + .19), (bot - top) * v / vmax
            self.d.rectangle([bx * PX, (bot - bh) * PX, (bx + bw * .62) * PX, bot * PX], fill="#" + COL[colors[i]][1])
            dec = len(fmt.split(".")[1].split('"')[0]) if "." in fmt else 0
            suffix = "".join(re.findall(r'"([^"]*)"', fmt))
            self._preview(f"{v:.{dec}f}{suffix}", x + bw * i, bot - bh - .27, bw, .27, 14, True, "ink", "c", "t")
            self._preview(cats[i], x + bw * i, bot + .05, bw, .22 * nl, 12, False, "ink", "c", "t")
        self.d.line([x * PX, bot * PX, (x + w) * PX, bot * PX], fill="#52656D", width=2)

    # ---- 자주 쓰는 배치 ----
    def flow(self, y, h, items, x=.6, w=12.1, gap=.45, pt=14):
        """가로로 이어지는 상자들. items = (글, 채움, 글자색)"""
        bw = (w - gap * (len(items) - 1)) / len(items)
        bs = [self.box(x + i * (bw + gap), y, bw, h, t, f, c, pt, True) for i, (t, f, c) in enumerate(items)]
        for a, b in zip(bs, bs[1:]):
            self.link(a, 3, b, 1)
        return bs

    def cards(self, y, h, items, x=.6, w=12.1, gap=.3, pt=14, head=18):
        """제목과 설명이 있는 카드. items = (제목, 설명, 채움, 제목색)"""
        bw = (w - gap * (len(items) - 1)) / len(items)
        for i, (t, b, f, c) in enumerate(items):
            X = x + i * (bw + gap)
            self.box(X, y, bw, h, "", f)
            self.text(X + .2, y + .18, bw - .4, .4, t, head, c, bold=True)
            self.text(X + .2, y + .68, bw - .4, h - .8, b, pt)

    def table(self, y, widths, rows, rh=.52, pt=14, x=.6, colors=None):
        """머리글 한 줄과 본문. colors[(행, 열)] = 글자색"""
        colors = colors or {}
        for r, row in enumerate(rows):
            X = x
            for c, (cell, w) in enumerate(zip(row, widths)):
                fill = "ink" if r == 0 else ("pale" if r % 2 else "white")
                col = "white" if r == 0 else colors.get((r, c), "ink")
                self.box(X, y + r * rh, w, rh, cell, fill, col, pt, r == 0 or c == 0 or (r, c) in colors, shape="rect", align="l", pad=.15)
                X += w

    # ---- 저장 ----
    def save(self, out, preview=None):
        P14 = "http://schemas.microsoft.com/office/powerpoint/2010/main"
        pr = self.p.part._element
        ext_list = pr.find(qn("p:extLst"))
        if ext_list is None:
            ext_list = etree.SubElement(pr, qn("p:extLst"))
        ext = etree.SubElement(ext_list, qn("p:ext"))
        ext.set("uri", "{521415D9-36F7-43E2-AB2F-B90AF26B5E84}")
        sl = etree.SubElement(ext, f"{{{P14}}}sectionLst", nsmap={"p14": P14})
        for i, (name, ids) in enumerate(self.sections):
            sec = etree.SubElement(sl, f"{{{P14}}}section")
            sec.set("name", name)
            sec.set("id", "{%08X-0000-4000-8000-000000000000}" % (i + 1))
            lst = etree.SubElement(sec, f"{{{P14}}}sldIdLst")
            for sid in ids:
                etree.SubElement(lst, f"{{{P14}}}sldId").set("id", str(sid))
        self.p.save(out)
        if preview:
            Path(preview).mkdir(parents=True, exist_ok=True)
            for i, im in enumerate(self.images, 1):
                im.save(Path(preview) / f"s{i:02d}.png")
