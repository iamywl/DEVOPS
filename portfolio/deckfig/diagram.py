"""Mermaid 원본 → PPT 도형. 방향과 줄바꿈을 바꾼 후보를 여럿 배치해 글자가 가장 크게 나오는 것을 고른다.

가로세로 비율은 바꾸지 않는다. 갈래가 없는 긴 사슬은 여러 줄로 접는다.
"""
import json
import re
import subprocess
import tempfile
from pathlib import Path

from . import metrics as M
from . import shapes as S
from .charts import CHARTS
from .grid import Sequence
from .layouts import LAYOUTS

HERE = Path(__file__).resolve().parent
MAXPT = 16
HDR = re.compile(r"^(\s*(?:flowchart|graph)\s+)(LR|TB|TD)", re.M)
_geo, _own = {}, {}
LOG = []  # (이름, 글자 크기)


def _variants(src):
    m = HDR.search(src)
    if not m:
        return [(src, {})]
    out = []
    for d in (m[2], "TB" if m[2] == "LR" else "LR"):
        s = src[:m.start(2)] + d + src[m.end(2):]
        out += [(s, {"wrap": w, "gap": g}) for w in (150, 200, 280) for g in (1.0, .7)]
    return out


def prepare(figs):
    """{이름: mermaid 글} 을 한 번에 배치한다. 글이 None 이면 charts.py 의 막대그래프다."""
    jobs = []
    for k, src in figs.items():
        if k in _geo or k in _own:
            continue
        if src is None:
            _own[k] = CHARTS[k]
            continue
        if k in LAYOUTS or re.search(r"^\s*sequenceDiagram", src, re.M):
            _own[k] = LAYOUTS.get(k) or Sequence(src)
            continue
        jobs += [dict(id=f"{k}|{i}", src=s, **o) for i, (s, o) in enumerate(_variants(src))]
    if not jobs:
        return
    with tempfile.TemporaryDirectory() as td:
        a, b = Path(td) / "in.json", Path(td) / "out.json"
        a.write_text(json.dumps(jobs))
        subprocess.run(["node", str(HERE / "extract.mjs"), str(a), str(b)], check=True)
        res = json.loads(b.read_text())
    for k, v in res.items():
        if "error" in v:
            raise RuntimeError(f"{k}: {v['error']}")
        _geo.setdefault(k.split("|")[0], []).append(v)


def _hex(c, default=None):
    m = re.match(r"rgba?\(([\d.]+), ?([\d.]+), ?([\d.]+)(?:, ?([\d.]+))?\)", c or "")
    if not m or (m[4] is not None and float(m[4]) == 0):
        return default
    a = float(m[4]) if m[4] else 1
    return "".join(f"{round(float(m[i]) * a + 255 * (1 - a)):02X}" for i in (1, 2, 3))


def _chain(geo):
    """갈래도 묶음도 없는 사슬이면 (마디, 연결) 을 순서대로 돌려준다."""
    it = geo["items"]
    if any(i["t"] in ("cluster", "text") for i in it):
        return None
    nodes, edges = [i for i in it if i["t"] == "node"], [i for i in it if i["t"] == "line"]
    if len(nodes) < 4 or len(edges) != len(nodes) - 1:
        return None

    def near(p):
        return min(range(len(nodes)), key=lambda n: max(nodes[n]["x"] - p[0], 0, p[0] - nodes[n]["x"] - nodes[n]["w"]) + max(nodes[n]["y"] - p[1], 0, p[1] - nodes[n]["y"] - nodes[n]["h"]))
    nxt, prev = {}, {}
    for e in edges:
        a, b = near(e["pts"][0]), near(e["pts"][-1])
        if a in nxt or b in prev or a == b:
            return None
        nxt[a], prev[b] = (b, e), a
    cur = next((n for n in range(len(nodes)) if n not in prev), None)
    order, links = [], []
    while cur is not None:
        order.append(nodes[cur])
        step = nxt.get(cur)
        if not step:
            break
        e = step[1]
        mx, my = [sum(p[i] for p in e["pts"]) / len(e["pts"]) for i in (0, 1)]
        lab = [l for l in it if l["t"] == "label" and abs(l["x"] + l["w"] / 2 - mx) < max(40, l["w"]) and abs(l["y"] + l["h"] / 2 - my) < 40]
        links.append((e, min(lab, key=lambda l: abs(l["x"] + l["w"] / 2 - mx) + abs(l["y"] + l["h"] / 2 - my))["text"] if lab else ""))
        cur = step[0]
    return (order, links) if len(order) == len(nodes) else None


def _chain_plan(ch, w, h):
    """사슬을 r 줄로 접었을 때 가장 큰 글자. (pt, 줄 수, 칸 수, 칸 폭, 칸 높이, 사이)"""
    nodes, links = ch
    best = None
    for rows in range(1, len(nodes) + 1):
        cols = -(-len(nodes) // rows)
        for pt2 in range(2 * MAXPT, 15, -1):
            pt = pt2 / 2
            gap = max([.4] + [max(M.width(t, pt - 1) for t in l.split("\n")) + .2 for _, l in links if l]) if cols > 1 else 0
            gap = min(gap, 2.3)
            bw = (w - gap * (cols - 1)) / cols
            if bw < .9:
                continue
            bw = min(bw, 4.2)
            hs, bad = [], False
            for n in nodes:
                k = .55 if n["k"] == "diamond" else 1
                ln, wide = M.wrap(n["text"], pt, bw * k - .2, True)
                bad |= bool(wide)
                hs.append(len(ln) * pt * M.LINE / 72 / k + .24)
            if bad:
                continue
            bh, vg = max(hs), .45
            if cols > 1:
                need = [M.wrap(l, pt - 1, gap - .1) for _, l in links if l]
                if any(wd for _, wd in need):
                    continue
                bh = max([bh] + [2 * (len(ln) * (pt - 1) * M.LINE / 72 + .08) for ln, _ in need])
            if rows * bh + (rows - 1) * vg <= h:
                if best is None or pt > best[0] + .4:
                    best = (pt, rows, cols, bw, bh, gap, vg)
                break
    return best


def _best(key, w, h):
    g = max(_geo[key], key=lambda v: min(w / v["w"], h / v["h"]))
    first = _geo[key][0]
    # 원래 방향이 거의 같으면(5% 이내) 원래 방향을 지킨다
    if min(w / first["w"], h / first["h"]) >= .95 * min(w / g["w"], h / g["h"]):
        g = first
    s = min(w / g["w"], h / g["h"], MAXPT / 72 / 16)
    return g, s


def plan(key, w, h):
    """상자 (w, h) 안에서 나올 글자 크기."""
    if key in _own:
        return _own[key].size(w, h), None, None, None, None
    g, s = _best(key, w, h)
    ch = _chain(_geo[key][0])
    cp = _chain_plan(ch, w, h) if ch else None
    pt = s * 16 * 72
    return (cp[0], cp, ch, g, s) if cp and cp[0] > pt else (pt, None, ch, g, s)


def height(key, w, h):
    if key in _own:
        return h
    pt, cp, _, g, s = plan(key, w, h)
    return cp[1] * cp[4] + (cp[1] - 1) * cp[6] if cp else g["h"] * s


def draw(slide, key, x, y, w, h, valign="m"):
    """도형을 그려 한 그룹으로 묶는다. 글자 크기를 돌려준다."""
    pt, cp, ch, g, s = plan(key, w, h)
    grp = slide.shapes.add_group_shape()
    grp.name = f"그림 {key}"
    if key in _own:
        _own[key].draw(grp, x, y, w, h)
        LOG.append((key, pt))
        return pt
    if cp:
        _draw_chain(grp, ch, cp, x, y, w, h, valign)
    else:
        _draw_geo(grp, g, s, x + (w - g["w"] * s) / 2, y + ((h - g["h"] * s) / 2 if valign == "m" else 0))
    LOG.append((key, pt))
    return pt


def _node_style(i):
    return dict(fill=_hex(i["fill"], "FFFFFF"), line=_hex(i["stroke"], "566573"), dash=i.get("dash", False))


def _draw_chain(grp, ch, cp, x, y, w, h, valign):
    nodes, links = ch
    pt, rows, cols, bw, bh, gap, vg = cp
    tw, th = cols * bw + (cols - 1) * gap, rows * bh + (rows - 1) * vg
    x0, y0 = x + (w - tw) / 2, y + ((h - th) / 2 if valign == "m" else 0)
    pos = []
    for k, n in enumerate(nodes):
        r, c = divmod(k, cols)
        X, Y = x0 + c * (bw + gap), y0 + r * (bh + vg)
        pos.append((X, Y))
        S.shape(grp, "round" if n["k"] == "rect" else n["k"], X, Y, bw, bh, text=n["text"], pt=pt, bold=True, color=_hex(n["color"], "1C2833"), pad=.08, **_node_style(n))
    for k, (e, lab) in enumerate(links):
        (ax, ay), (bx, by) = pos[k], pos[k + 1]
        st = dict(color=_hex(e["stroke"], "566573"), dash=e["dash"])
        if ay == by:
            S.line(grp, ax + bw, ay + bh / 2, bx, by + bh / 2, end=True, **st)
            if lab:
                n = len(M.wrap(lab, pt - 1, gap - .1)[0])
                S.label(grp, ax + bw + .05, ay + bh / 2 - n * (pt - 1) * M.LINE / 72 - .05, gap - .1, n * (pt - 1) * M.LINE / 72, lab, pt - 1, "566573")
        elif cols == 1:
            S.line(grp, ax + bw / 2, ay + bh, bx + bw / 2, by, end=True, **st)
            if lab:
                S.label(grp, ax + bw / 2 + .1, ay + bh, bw / 2, vg, lab.replace("\n", " "), pt - 1, "566573", align="l")
        else:  # 다음 줄로 꺾어 내린다
            my = ay + bh + vg / 2
            S.line(grp, ax + bw / 2, ay + bh, ax + bw / 2, my, **st)
            S.line(grp, ax + bw / 2, my, bx + bw / 2, my, **st)
            S.line(grp, bx + bw / 2, my, bx + bw / 2, by, end=True, **st)
            if lab:
                lab = lab.replace("\n", " ")
                lw = M.width(lab, pt - 1) + .16
                S.label(grp, x0 + tw / 2 - lw / 2, my - .14, lw, .28, lab, pt - 1, "566573", fill="FFFFFF", wrap=False)


def _draw_geo(grp, g, s, x, y):
    P = lambda p: (x + p[0] * s, y + p[1] * s)
    pt = 16 * s * 72
    items = g["items"]
    texts = [i for i in items if i["t"] == "text"]
    order = {"cluster": 0, "node": 1, "line": 2, "label": 3, "text": 4}
    seq = bool(texts)
    for i in sorted(items, key=lambda i: order[i["t"]] if not seq or i["t"] != "line" else 1.5):
        if i["t"] == "line":
            c = dict(color=_hex(i["stroke"], "566573"), dash=i["dash"], lw=1.5 if pt > 9 else 1)
            ps = [P(p) for p in i["pts"]]
            ps = [p for k, p in enumerate(ps) if k == 0 or abs(p[0] - ps[k - 1][0]) + abs(p[1] - ps[k - 1][1]) > .01]
            keep = [ps[0]] + [b for a, b, d in zip(ps, ps[1:], ps[2:]) if abs((b[0] - a[0]) * (d[1] - a[1]) - (b[1] - a[1]) * (d[0] - a[0])) > .0015] + [ps[-1]] if len(ps) > 1 else ps
            for k, (a, b) in enumerate(zip(keep, keep[1:])):
                S.line(grp, *a, *b, start=i["start"] and k == 0, end=i["end"] and k == len(keep) - 2, **c)
            continue
        X, Y = P((i["x"], i["y"]))
        W, H = i["w"] * s, i["h"] * s
        if i["t"] == "cluster":
            S.shape(grp, "round", X, Y, W, H, **_node_style(i))
            if i["text"]:
                lx, ly = P((i["lb"]["x"], i["lb"]["y"]))
                lw = i["lb"]["w"] * s * 1.2
                S.label(grp, lx - (lw - i["lb"]["w"] * s) / 2, ly, lw, i["lb"]["h"] * s, i["text"], pt, "1C2833", True, wrap=False)
        elif i["t"] == "node":
            if W < .02 or H < .02:
                continue
            inside = [t for t in texts if not t.get("used") and i["x"] - 1 <= t["x"] + t["w"] / 2 <= i["x"] + i["w"] + 1 and i["y"] <= t["y"] + t["h"] / 2 <= i["y"] + i["h"]] if seq and i["h"] < 140 and re.search("actor|note", i.get("cls", "")) else []
            for t in inside:
                t["used"] = True
            text = i["text"] or "\n".join(t["text"] for t in sorted(inside, key=lambda t: t["y"]))
            S.shape(grp, i["k"], X, Y, W, H, text=text, pt=pt, bold=not seq, color=_hex(i.get("color"), "1C2833"), pad=.02, **_node_style(i))
        elif i["t"] == "label":
            S.label(grp, X - .03, Y, W + .06, H, i["text"], pt * .95, "444B52", fill="FFFFFF", wrap=False)
        elif not i.get("used"):
            S.label(grp, X - .05, Y - .01, W + .1, H + .02, i["text"], pt, "1C2833", wrap=False)
    for t in texts:
        t.pop("used", None)
