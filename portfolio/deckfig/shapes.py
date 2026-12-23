"""슬라이드나 그룹에 도형을 그리는 작은 도우미. 좌표는 인치, 색은 hex."""
from lxml import etree
from pptx.dml.color import RGBColor
from pptx.enum.dml import MSO_LINE
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt

from .metrics import FONT, SPACING

KIND = {"rect": MSO_SHAPE.RECTANGLE, "round": MSO_SHAPE.ROUNDED_RECTANGLE, "pill": MSO_SHAPE.ROUNDED_RECTANGLE, "can": MSO_SHAPE.CAN,
        "oval": MSO_SHAPE.OVAL, "diamond": MSO_SHAPE.DIAMOND, "hexagon": MSO_SHAPE.HEXAGON}
ALIGN = {"l": PP_ALIGN.LEFT, "c": PP_ALIGN.CENTER, "r": PP_ALIGN.RIGHT}


def rgb(h):
    return RGBColor.from_string(h.lstrip("#").upper())


def fill_text(tf, text, pt, color="1C2833", bold=False, align="c", anchor="m", pad=.04, wrap=True):
    tf.word_wrap = wrap
    tf.margin_left = tf.margin_right = Inches(pad)
    tf.margin_top = tf.margin_bottom = Inches(.02)
    tf.vertical_anchor = {"t": MSO_ANCHOR.TOP, "m": MSO_ANCHOR.MIDDLE, "b": MSO_ANCHOR.BOTTOM}[anchor]
    for i, ln in enumerate(text.split("\n")):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment, p.line_spacing = ALIGN[align], SPACING
        p._p.get_or_add_pPr().set("eaLnBrk", "0")
        r = p.add_run()
        r.text = ln
        style_run(r, pt, color, bold)


def style_run(r, pt, color, bold=False):
    r.font.size, r.font.bold, r.font.name, r.font.color.rgb = Pt(round(pt * 2) / 2), bold, FONT, rgb(color)
    ea = r._r.get_or_add_rPr()
    for tag in ("a:ea", "a:cs"):
        e = ea.find(qn(tag))
        if e is None:
            e = etree.SubElement(ea, qn(tag))
        e.set("typeface", FONT)


def plain(el):
    """테마의 그림자와 기본 효과를 없앤다. 색과 선은 모두 직접 지정한다."""
    st = el.find(qn("p:style"))
    if st is not None:
        el.remove(st)


def shape(g, kind, x, y, w, h, fill=None, line=None, lw=1.25, dash=False, text="", pt=12, color="1C2833", bold=False, align="c", anchor="m", pad=.04, radius=.08):
    s = g.shapes.add_shape(KIND[kind], Inches(x), Inches(y), Inches(w), Inches(h))
    plain(s._element)
    if kind == "round":
        s.adjustments[0] = min(.5, radius / max(.01, min(w, h)))
    elif kind == "pill":
        s.adjustments[0] = .5
    elif kind == "can":
        s.adjustments[0] = min(.25, .14 / h)
    if fill:
        s.fill.solid()
        s.fill.fore_color.rgb = rgb(fill)
    else:
        s.fill.background()
    if line:
        s.line.color.rgb, s.line.width = rgb(line), Pt(lw)
        if dash:
            s.line.dash_style = MSO_LINE.DASH
    else:
        s.line.fill.background()
    if text:
        fill_text(s.text_frame, text, pt, color, bold, align, anchor, pad)
    return s


def label(g, x, y, w, h, text, pt=12, color="1C2833", bold=False, align="c", anchor="m", fill=None, wrap=True):
    t = g.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    if fill:
        t.fill.solid()
        t.fill.fore_color.rgb = rgb(fill)
    fill_text(t.text_frame, text, pt, color, bold, align, anchor, 0, wrap)
    return t


def line(g, x1, y1, x2, y2, color="566573", lw=1.5, dash=False, end=False, start=False):
    c = g.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    plain(c._element)
    c.line.color.rgb, c.line.width = rgb(color), Pt(lw)
    if dash:
        c.line.dash_style = MSO_LINE.DASH
    ln = c.line._get_or_add_ln()
    if start:
        etree.SubElement(ln, qn("a:headEnd")).set("type", "triangle")
    if end:
        etree.SubElement(ln, qn("a:tailEnd")).set("type", "triangle")
    return c
