"""가로 100 짜리 바탕에 상자를 줄 맞춰 놓는 배치. 갈래가 많은 그림과 순서 그림에 쓴다.

글자 크기는 모든 상자에서 같고, 상자 안에 들어가는 가장 큰 값을 쓴다.
"""
import re

from . import metrics as M
from . import shapes as S

STYLE = {  # (채움, 테두리)
    "": ("F1F4F6", "8A97A3"), "ok": ("D5F5E3", "1E8449"), "bad": ("FADBD8", "C0392B"), "warn": ("FDEBD0", "B9770E"),
    "info": ("D6EAF8", "2E86C1"), "dark": ("2E5C8A", "2E5C8A"), "off": ("FFFFFF", "9AA5AE")}


class Grid:
    def __init__(self, h, nodes, edges, groups=()):
        """h: 바탕 높이(폭 100 기준). nodes: {이름: (x, y, w, h, 글, 모양, 도형)}. edges: (시작, 끝, 글, 옵션)"""
        self.h, self.nodes, self.edges, self.groups = h, nodes, edges, groups

    def size(self, w, h, maxpt=16):
        """줄이 적어 둔 곳에서만 바뀌는 가장 큰 글자. 그것이 11.5pt 보다 작으면 칸 안에서 줄을 더 바꾼다."""
        pt = self._size(w, h, maxpt, True)
        return pt if pt >= 11.5 else self._size(w, h, maxpt, False)

    def _size(self, w, h, maxpt, keep):
        kx, ky = w / 100, h / self.h
        for p2 in range(2 * maxpt, 11, -1):
            pt, ok = p2 / 2, True
            for n in self.nodes.values():
                k = (n[6] if len(n) > 6 else "round")
                fx = .62 if k == "diamond" else 1
                ln, wide = M.wrap(n[4], pt, (n[2] * kx * fx - .12) * (.96 if keep else 1), True)
                need = len(ln) * pt * M.LINE / 72 + (.2 if k == "can" else .06)
                if wide or keep and len(ln) > n[4].count("\n") + 1 or need > n[3] * ky * fx:
                    ok = False
                    break
            for e in self.edges:  # 연결선의 글이 빈 틈보다 넓으면 글자를 줄인다
                if ok and len(e) > 2 and e[2] and (e[3] if len(e) > 3 else {}).get("fit"):
                    ok = max(M.width(t, max(pt - 1, 11)) for t in e[2].split("\n")) <= e[3]["fit"] * kx
            if ok:
                return pt
        return 5.5

    def anchor(self, ref):
        name, _, side = ref.partition(":")
        side, _, off = side.partition("@")
        x, y, w, h = self.nodes[name][:4]
        t = float(off) if off else .5
        return {"l": (x, y + h * t), "r": (x + w, y + h * t), "t": (x + w * t, y), "b": (x + w * t, y + h)}[side or "r"]

    def draw(self, g, x, y, w, h, maxpt=16):
        kx, ky, pt = w / 100, h / self.h, self.size(w, h, maxpt)
        X, Y = lambda v: x + v * kx, lambda v: y + v * ky
        for gx, gy, gw, gh, text, st in self.groups:
            f, l = {"": ("FBFCFD", "AAB4BD"), "blue": ("EAF2F8", "2E5C8A"), "green": ("EAFAF1", "1E8449"), "gray": ("F4F6F6", "7F8C8D")}[st]
            S.shape(g, "round", X(gx), Y(gy), gw * kx, gh * ky, f, l)
            th = pt * M.LINE / 72 + .04
            low = text.startswith("_")  # "_" 로 시작하면 이름을 아래쪽에 적는다(위로 선이 지날 때)
            S.label(g, X(gx) + .12, Y(gy + gh) - th - .05 if low else Y(gy) + .05, gw * kx - .24, th, text.lstrip("_"), pt, "34495E", True, "l")
        for e in self.edges:
            a, b, text, o = e[0], e[1], e[2] if len(e) > 2 else "", e[3] if len(e) > 3 else {}
            p, q = self.anchor(a), self.anchor(b if ":" in b else b + ":l")
            sa, sb = (a.partition(":")[2] or "r")[0], (b.partition(":")[2] or "l")[0]
            if o.get("via"):
                pts = [p] + list(o["via"]) + [q]
            elif (abs(p[0] - q[0]) < .3 and sa in "tb" and sa != sb) or (abs(p[1] - q[1]) < .3 and sa in "lr" and sa != sb):
                pts = [p, q]
            elif sa in "lr" and sb in "lr":
                m = o.get("mid", (p[0] + q[0]) / 2)
                pts = [p, (m, p[1]), (m, q[1]), q]
            elif sa in "tb" and sb in "tb":
                m = o.get("mid", (p[1] + q[1]) / 2)
                pts = [p, (p[0], m), (q[0], m), q]
            else:
                pts = [p, (q[0], p[1]) if sa in "lr" else (p[0], q[1]), q]
            col = o.get("color", "566573")
            for k, (u, v) in enumerate(zip(pts, pts[1:])):
                S.line(g, X(u[0]), Y(u[1]), X(v[0]), Y(v[1]), col, 1.75, o.get("dash", False), end=k == len(pts) - 2)
            if text:
                lp = max(pt - 1, min(pt, 11))
                n, tw = text.count("\n") + 1, max(M.width(t, lp) for t in text.split("\n")) + .08
                th = n * lp * M.LINE / 72
                if "at" in o:
                    cx, cy = X(o["at"][0]), Y(o["at"][1])
                else:
                    u, v = max(zip(pts, pts[1:]), key=lambda s: abs(s[0][0] - s[1][0]) * kx + abs(s[0][1] - s[1][1]) * ky)
                    cx, cy = (X(u[0]) + X(v[0])) / 2, (Y(u[1]) + Y(v[1])) / 2
                    if abs(u[1] - v[1]) < .3:
                        cy -= th / 2 + .04   # 가로선은 위에
                    else:
                        cx += tw / 2 + .06   # 세로선은 오른쪽에
                S.label(g, cx - tw / 2, cy - th / 2, tw, th, text, lp, col if col != "566573" else "444B52", wrap=False)
        for n in self.nodes.values():
            nx, ny, nw, nh, text = n[:5]
            f, l = STYLE[n[5] if len(n) > 5 else ""]
            k = n[6] if len(n) > 6 else "round"
            S.shape(g, k, X(nx), Y(ny), nw * kx, nh * ky, f, l, 1.5, n[5:6] == ("off",), text, pt, "FFFFFF" if n[5:6] == ("dark",) else "1C2833", True, pad=.05)
        return pt


class Sequence:
    """순서 그림. 왼쪽에 번호와 설명, 오른쪽에 참여자 사이의 화살표."""

    def __init__(self, src):
        self.who, self.rows = [], []
        names = {}
        for raw in src.split("\n"):
            s = re.sub(r"<br\s*/?>", " ", raw.strip())
            m = re.match(r"(?:participant|actor)\s+(\S+)(?:\s+as\s+(.+))?$", s)
            if m:
                self._add(names, m[1], m[2])
                continue
            m = re.match(r"([^\s\-+>]+?)\s*(-->>|->>|-->|->|-x|--x|-\)|--\))\s*([+-]?)([^\s:]+)\s*:\s*(.*)$", s)
            if m:
                a, b = self._add(names, m[1]), self._add(names, m[4])
                self.rows.append(("msg", a, b, m[5], m[2].startswith("--"), "x" in m[2]))
                continue
            m = re.match(r"Note\s+(?:over|right of|left of)\s+([^:]+):\s*(.*)$", s, re.I)
            if m:
                self.rows.append(("note", m[2]))
                continue
            m = re.match(r"(alt|else|opt|loop|par|and|critical|option|break)\b\s*(.*)$", s)
            if m:
                self.rows.append(("part", {"alt": "경우", "else": "아니면", "opt": "선택", "loop": "반복", "par": "동시에", "and": "동시에"}.get(m[1], m[1]) + (": " + m[2] if m[2] else "")))

    def _add(self, names, k, text=None):
        if k not in names:
            names[k] = len(self.who)
            self.who.append(text or k)
        return names[k]

    @staticmethod
    def _head(n, pt, cw):
        """칸보다 긴 이름은 붙임표 뒤에서 줄을 바꾼다."""
        return n if M.width(n, pt, True) <= cw - .12 else n.replace("-", "-\n")

    def _fit(self, w, h, maxpt):
        lw, hh, hs = w * .36, 0, [0] * len(self.rows)
        cw = (w - lw) / len(self.who)
        for p2 in range(2 * min(maxpt, 14), 11, -1):
            pt = p2 / 2
            cw = (w - lw) / len(self.who)
            heads = [M.wrap(self._head(n, pt, cw), pt, cw - .12, True) for n in self.who]
            if any(x[1] for x in heads):
                continue
            hh = max(len(x[0]) for x in heads) * pt * M.LINE / 72 + .12
            hs = []
            for r in self.rows:
                full = r[0] != "msg"
                n = len(M.wrap(r[3] if not full else r[1], pt, (w if full else lw - .42) - .2)[0])
                hs.append(n * pt * M.LINE / 72 + (.1 if not full else .08))
            if hh + sum(hs) <= h:
                return pt, lw, cw, hh, hs
        return 5.5, lw, cw, hh, hs

    def size(self, w, h, maxpt=16):
        return self._fit(w, h, maxpt)[0]

    def draw(self, g, x, y, w, h, maxpt=16):
        pt, lw, cw, hh, hs = self._fit(w, h, maxpt)
        extra = min(.12, max(0, h - hh - sum(hs)) / max(1, len(hs)))
        hs = [v + extra for v in hs]
        cx = [x + lw + cw * (i + .5) for i in range(len(self.who))]
        yy = y + hh + .04
        n = 0
        for k, (r, rh) in enumerate(zip(self.rows, hs)):
            if r[0] == "msg":
                n += 1
                if n % 2:
                    S.shape(g, "rect", x, yy, w, rh, "F4F7F9")
                S.label(g, x + .05, yy, .32, rh, str(n), pt, "2E5C8A", True, "r")
                S.label(g, x + .47, yy, lw - .52, rh, r[3], pt, "1C2833", align="l")
            else:
                S.shape(g, "rect", x, yy, w, rh, "FDF2E0" if r[0] == "note" else "E3EBF2", text=r[1], pt=pt, bold=r[0] == "part", align="l", pad=.12)
            yy += rh
        for i, c in enumerate(cx):
            top = y + hh
            yb = y + hh + .04
            for r, rh in zip(self.rows, hs):  # 메시지 줄에만 세로 점선을 긋는다
                if r[0] == "msg":
                    if top is None:
                        top = yb
                elif top is not None:
                    if yb - top > .05:
                        S.line(g, c, top, c, yb, "B8C2CB", 1, True)
                    top = None
                yb += rh
            if top is not None:
                S.line(g, c, top, c, yb, "B8C2CB", 1, True)
            S.shape(g, "round", c - cw / 2 + .04, y, cw - .08, hh, "2E5C8A", text=self._head(self.who[i], pt, cw), pt=pt, color="FFFFFF", bold=True, pad=.02)
        yy = y + hh + .04
        for r, rh in zip(self.rows, hs):
            if r[0] == "msg":
                a, b, m = cx[r[1]], cx[r[2]], yy + rh / 2
                col = "C0392B" if r[5] else "1C2833"
                if r[1] == r[2]:
                    S.shape(g, "oval", a - .07, m - .07, .14, .14, col)
                else:
                    S.line(g, a, m, b, m, col, 1.75, r[4], end=True)
            yy += rh
        return pt
