"""막대그래프를 PPT 도형으로 그린다. 바닥은 늘 0 이고 막대 길이는 값에 정확히 비례한다.

값과 출처는 figures/make_charts.py 와 roles/figures/make_role_charts.py(HTML·PDF 용 그림)의 것을 옮겼다.
한쪽을 고치면 다른 쪽도 고친다. `python3 -m deckfig.charts`(portfolio/ 에서)가 두 곳의 값을 대조한다.
"""
from . import metrics as M
from . import shapes as S

G, R, O, GR, B = "1E8449", "C0392B", "B9770E", "5D6D7E", "2E5C8A"
INK, SUB = "1C2833", "444B52"


def _th(n, pt):
    return n * pt * M.LINE / 72


class Bars:
    """세로 막대. panels = [dict(title, cats, series=[(이름, 색 또는 색 목록, 값, 글 목록)], stacked, vmax, target=(값, 글), low=아래 범위)]"""

    def __init__(self, title, panels, note="", legend=()):
        self.title, self.panels, self.note, self.legend = title, panels, note, legend

    def _parts(self, w, h, pt):
        head = _th(len(M.wrap(self.title, pt, w * .93, True)[0]), pt) + .08
        leg = _th(1, pt) + .1 if self.legend else 0
        foot = _th(len(M.wrap(self.note, pt, w)[0]), pt) + .06 if self.note else 0
        gap = .4
        pw = (w - gap * (len(self.panels) - 1)) / len(self.panels)
        ph = h - head - leg - foot
        return head, leg, foot, gap, pw, ph

    def _panel(self, p, pw, ph, pt):
        """(제목 높이, 범주 높이, 오른쪽 여백, 칸 폭, 그림 높이, 맞는가)"""
        gut = max(M.width(t, pt, True) for t in p["target"][1].split("\n")) + .12 if p.get("target") else 0
        slot = (pw - gut) / len(p["cats"])
        ls = [M.wrap(c, pt, slot - .06) for c in p["cats"]]
        ch = _th(max(len(x[0]) for x in ls), pt) + .08
        th = _th(1, pt) + .06 if p.get("title") else 0
        n = 1 if p.get("stacked") else len(p["series"])
        bw = slot * (.62 if n == 1 else .84) / n
        ok = not any(x[1] for x in ls)
        for s in p["series"]:
            for t in s[3]:
                ok &= M.width(t, pt, True) <= (slot if n == 1 else bw) - .02
        body = ph - th - ch - _th(1, pt) - .06
        return th, ch, gut, slot, body, ok and body >= 1.25

    def size(self, w, h, maxpt=14):
        for p2 in range(2 * min(maxpt, 14), 21, -1):
            pt = p2 / 2
            *_, pw, ph = self._parts(w, h, pt)
            if all(self._panel(p, pw, ph, pt)[-1] for p in self.panels):
                return pt
        return 5.5

    def draw(self, g, x, y, w, h, maxpt=14):
        pt = self.size(w, h, maxpt)
        head, leg, foot, gap, pw, ph = self._parts(w, h, pt)
        S.label(g, x, y, w, head - .08, self.title, pt, INK, True)
        if self.legend:
            tw = sum(M.width(t, pt) + .55 for t, _ in self.legend)
            lx, ly = x + (w - tw) / 2, y + head
            for t, c in self.legend:
                S.shape(g, "rect", lx, ly + _th(1, pt) / 2 - .08, .16, .16, c)
                S.label(g, lx + .23, ly, M.width(t, pt) + .06, _th(1, pt), t, pt, INK, align="l", wrap=False)
                lx += M.width(t, pt) + .55
        for i, p in enumerate(self.panels):
            self._draw_panel(g, p, x + i * (pw + gap), y + head + leg, pw, ph, pt)
        if foot:
            S.label(g, x, y + h - foot + .06, w, foot - .06, self.note, pt, SUB)

    def _draw_panel(self, g, p, x, y, pw, ph, pt):
        th, ch, gut, slot, body, _ = self._panel(p, pw, ph, pt)
        if th:
            S.label(g, x, y, pw - gut, th - .06, p["title"], pt, INK, True)
        ser, stacked, lab = p["series"], p.get("stacked"), _th(1, pt)
        top = max(sum(v) for v in zip(*(s[2] for s in ser))) if stacked else max(max(s[2]) for s in ser)
        vmax = p.get("vmax") or max(top, p["target"][0] if p.get("target") else 0) * 1.02
        assert vmax >= top
        bot = y + ph - ch
        H = lambda v: body * v / vmax
        n = 1 if stacked else len(ser)
        bw = slot * (.62 if n == 1 else .84) / n
        texts = []
        for i in range(len(p["cats"])):
            cx, acc = x + slot * (i + .5), 0
            for k, (_, col, vals, labs) in enumerate(ser):
                c, v = col[i] if isinstance(col, (list, tuple)) else col, vals[i]
                bx = cx - n * bw / 2 + (0 if stacked else k * bw)
                bb = bw * (.94 if n > 1 else 1)
                low = p.get("low")
                if low and low[i] < v:
                    S.shape(g, "rect", bx, bot - H(v), bb, H(v) - H(low[i]), "E6B0AA")
                    S.shape(g, "rect", bx, bot - H(low[i]), bb, H(low[i]), c)
                elif v:
                    S.shape(g, "rect", bx, bot - H(acc + v), bb, H(v), c)
                if stacked:
                    if v and v == sum(s[2][i] for s in ser) and H(v) < lab + .02:  # 조각이 하나뿐인 낮은 막대는 위에 적는다
                        texts.append((bx, bot - H(v) - lab - .02, bb, labs[i], INK))
                    elif v and H(v) >= lab + .02:
                        texts.append((bx, bot - H(acc) - H(v) / 2 - lab / 2, bb, labs[i], "FFFFFF"))
                    elif v:   # 얇은 조각의 값은 막대 옆에 적는다
                        S.label(g, bx + bb + .03, bot - H(acc) - H(v) / 2 - lab / 2, (slot - bw) / 2 + .1, lab, labs[i], pt, c, True, "l", wrap=False)
                    acc += v
                elif p.get("target") and H(v) > lab + .15 and M.width(labs[i], pt, True) <= bb - .02:
                    texts.append((bx, bot - H(v) + .06, bb, labs[i], "FFFFFF"))
                else:
                    wl = slot if n == 1 else bw
                    texts.append((cx - slot / 2 if n == 1 else bx - (bw - bb) / 2, bot - H(v) - lab - .03, wl, labs[i], INK))
            S.label(g, x + slot * i + .03, bot + .06, slot - .06, ch - .06, p["cats"][i], pt, INK, anchor="t")
        S.shape(g, "rect", x, bot, pw - gut, .02, GR)
        for v, t, c in [p["target"]] + p.get("more", []) if p.get("target") else []:
            S.line(g, x, bot - H(v), x + pw - gut, bot - H(v), c, 1.5, True)
            nl = t.count("\n") + 1
            S.label(g, x + pw - gut + .08, bot - H(v) - _th(nl, pt) / 2, gut - .08, _th(nl, pt), t, pt, c, True, "l", wrap=False)
        for bx, by, bb, t, c in texts:
            S.label(g, bx, by, bb, lab, t, pt, c, True, wrap=False)


class HBars:
    """0 을 기준으로 왼쪽(감소)과 오른쪽(증가)으로 뻗는 가로 막대."""

    def __init__(self, title, cats, series, lo, hi, target, note=""):
        self.title, self.cats, self.series, self.lo, self.hi, self.target, self.note = title, cats, series, lo, hi, target, note

    def size(self, w, h, maxpt=14):
        for p2 in range(2 * min(maxpt, 14), 21, -1):
            pt = p2 / 2
            hh = _th(len(M.wrap(self.title, pt, w, True)[0]) + 2, pt) + .3
            foot = M.width(self.note, pt) + sum(M.width(s[0], pt) + .55 for s in self.series) + .4
            if (h - hh) / len(self.cats) >= 2 * _th(1, pt) + .02 and w >= max(5, foot):
                return pt
        return 5.5

    def draw(self, g, x, y, w, h, maxpt=14):
        pt = self.size(w, h, maxpt)
        lab = _th(1, pt)
        n = len(M.wrap(self.title, pt, w, True)[0])
        S.label(g, x, y, w, _th(n, pt), self.title, pt, INK, True)
        ly = y + h - lab  # 범례는 맨 아래 오른쪽, 축 설명은 맨 아래 왼쪽
        lx = x + w - sum(M.width(s[0], pt) + .55 for s in self.series) + .3
        for t, c, _ in self.series:
            S.shape(g, "rect", lx, ly + lab / 2 - .08, .16, .16, c)
            S.label(g, lx + .23, ly, M.width(t, pt) + .06, lab, t, pt, INK, align="l", wrap=False)
            lx += M.width(t, pt) + .55
        lw = max(M.width(c, pt) for c in self.cats) + .15
        top, bot = y + _th(n, pt) + lab + .16, y + h - lab - .1
        k = (w - lw) / (self.hi - self.lo)
        X = lambda v: x + lw + (v - self.lo) * k
        rh = (bot - top) / len(self.cats)
        bh = min(.36, (rh - .02) / len(self.series))
        for i, c in enumerate(self.cats):
            cy = top + rh * (i + .5)
            if i % 2 == 0:
                S.shape(g, "rect", x, top + rh * i, w, rh, "F4F6F7")
            S.label(g, x + .06, cy - lab / 2, lw - .06, lab, c, pt, INK, align="l", wrap=False)
            for j, (_, col, vals) in enumerate(self.series):
                v, by = vals[i], cy + (j - len(self.series) / 2) * bh
                S.shape(g, "rect", min(X(0), X(v)), by + .01, abs(v) * k, bh - .02, col)
                t = f"{v:+.1f}%".replace("-", "−")
                tw = M.width(t, pt, True) + .04
                S.label(g, X(v) - tw - .05 if v < 0 else X(v) + .05, by + bh / 2 - lab / 2, tw, lab, t, pt, INK, True, "r" if v < 0 else "l", wrap=False)
        S.shape(g, "rect", X(0) - .01, top, .02, bot - top, GR)
        v, t = self.target
        S.line(g, X(v), top, X(v), bot, R, 1.5, True)
        tw = M.width(t, pt, True) + .06
        S.label(g, X(v) - tw / 2, top - lab - .02, tw, lab, t, pt, R, True, wrap=False)
        S.label(g, x + .06, y + h - lab, M.width(self.note, pt) + .1, lab, self.note, pt, SUB, align="l", wrap=False)


def _s(vals, fmt="{}"):
    return [fmt.format(v) for v in vals]


_tempo = [("06:36:22", 1233), ("06:36:52", 1235), ("06:37:22", 1236), ("06:37:52", 1236), ("06:38:22", 813), ("06:38:52", 813), ("06:39:23", 812), ("06:39:53", 812),
          ("06:40:23", 69), ("06:41:47", 69), ("06:42:17", 696), ("06:45:02", 696), ("06:45:32", 696), ("06:46:02", 696), ("06:46:32", 363)]
_old, _new, _now = [23.34, 24.52, 23.951], [27.40, 26.96, 29.83], [33.06, 27.66, 26.98]
_lv = [10, 20, 25, 26, 30, 40, 60, 100, 150]
_c201, _c402, _c503g, _c503i = [10, 20, 25, 26, 30, 40, 58, 68, 63], [0, 0, 0, 0, 0, 0, 0, 7, 0], [0, 0, 0, 0, 0, 0, 2, 25, 75], [0, 0, 0, 0, 0, 0, 0, 0, 12]
_ts124 = ["이전\n768Mi\n힙 75%", "v1 · 1Gi\n힙 75%\n(미적용)", "v2 · 1Gi\n힙 55%\n(적용)"]
_pct, _p95 = [37.28, 7.04, 13.84, 3.56, 0.00], [2630.6, 1097.1, 833.1, 468.5, 90.2]
_wlo, _whi = [12.15, 5.59, 4.9, 30, 48.5, 49.3, 87.2, 138.9, 192.7], [12.15, 5.59, 7.7, 48, 48.5, 49.3, 87.2, 138.9, 238.8]
_leg3 = [("0.1.x", GR), ("0.2.7", B), ("0.2.13", O)]

CHARTS = {
    "chart-trivy": Bars("Trivy 스캔 3회: HIGH 는 0 이 됐지만 CRITICAL 2 는 남았다", [
        dict(title="CRITICAL (이미지당) · 목표 0", cats=["1차", "2차", "3차"], series=[("", R, [8, 2, 2], ["4~8", "2", "2"])], vmax=12),
        dict(title="HIGH (이미지당)", cats=["1차", "2차", "3차"], series=[("", O, [11, 9, 0], ["7~11", "5~9", "0"])], vmax=12)], "막대 높이는 범위의 가장 큰 값"),
    "chart-rollback": Bars("지연을 넣은 카나리의 자동 롤백 5회: 8.4~14.3초", [
        dict(cats=["300 ms", "300 ms\n(+3초)", "300 ms\n(+8초)", "450 ms", "700 ms"], series=[("", G, [8.4, 14.3, 8.9, 8.7, 10.1], _s([8.4, 14.3, 8.9, 8.7, 10.1]))], vmax=64, target=(60, "목표\n60초", GR))],
        "넣은 지연 (괄호: 카나리 Ready 뒤 주입 시점) · 값은 주입부터 배포 중단까지 초"),
    "chart-tempo-memory": Bars("Tempo 조치 후: 기동 직후 약 1.2 GiB 로, 이전 limit 1 Gi 를 넘는다", [
        dict(cats=[p[0][3:] for p in _tempo], series=[("", B, [p[1] for p in _tempo], _s([p[1] for p in _tempo], "{:,}"))], vmax=2150,
             target=(1024, "이전 limit\n1 Gi", R), more=[(2048, "조치 후\n2 Gi", G)])], "tempo-0 메모리(Mi, kubectl top) · 06시 UTC 의 분:초 · 관측한 약 11분 동안 재시작 0"),
    "chart-gateway-burst": Bars("503 은 동시 주문 60 부터 나타난다 (파드 3개, 파드당 bulkhead 25)", [
        dict(cats=_s(_lv), stacked=True, series=[("201", G, _c201, _s(_c201)), ("402 (환불)", O, _c402, _s(_c402)), ("503 게이트웨이", R, _c503g, _s(_c503g)), ("503 재고", GR, _c503i, _s(_c503i))], vmax=155)],
        "1 VU 가 동시에 보낸 주문 수 (수준당 1회) · 막대는 응답 수", [("201 성공", G), ("402 환불", O), ("503 게이트웨이", R), ("503 재고", GR)]),
    "chart-oversell": Bars("Redis master 45초 중단 중 결제 완료 주문", [
        dict(cats=["수정 전\n(0.1.x)", "수정 후\n(0.2.5 1회)", "수정 후\n(0.2.5 2회)"], series=[("", [R, G, G], [814, 600, 600], ["814", "600", "600"])], vmax=880, target=(600, "재고\n600", GR))]),
    "chart-ts124-before-after": Bars("읽기 2,000 RPS: 게이트웨이 수정 전과 후", [
        dict(title="503 비율 (%)", cats=_ts124, series=[("", [R, O, G], [37.28, 24.18, 7.04], ["37.28", "24.18", "7.04"])]),
        dict(title="파드 p95 중앙값 (ms)", cats=_ts124, series=[("", [R, O, G], [2630.6, 5863.3, 1097.1], ["2,630.6", "5,863.3", "1,097.1"])]),
        dict(title="게이트웨이 OOMKilled (건)", cats=_ts124, series=[("", [R, O, G], [1, 2, 0], ["1", "2", "0"])])]),
    "chart-ts129-503": Bars("prod 2,000 RPS 읽기 부하의 503 비율 (막대 아래는 파드 p95 중앙값)", [
        dict(cats=[f"{a}\np95 {p:,.1f} ms" for a, p in zip(["12-05 기준\n768Mi · 힙 75%", "게이트웨이 수정\n0.2.6 v2", "0.2.7\n파드 나이 약 3분", "0.2.7\n파드 나이 약 1시간", "조정 후 0.2.7\n12-05 와 같은 옵션"], _p95)],
             series=[("", [R, O, O, O, G], _pct, _s(_pct, "{:.2f}%"))])]),
    "r-chart-e3-versions": Bars("PG primary 종료 뒤 쓰기 중단 시간(초): 현재 버전은 3회 중 1회가 30초를 넘었다", [
        dict(cats=["1회", "2회", "3회"], series=[("", c, v, _s(v, "{:.1f}")) for (_, c), v in zip(_leg3, (_old, _new, _now))], vmax=36, target=(30, "목표\n30초", R))], "", _leg3),
    "r-chart-write-tps": Bars("쓰기 병목은 계층을 옮겨 갔지만 목표에는 닿지 못했다 (버전마다 조건이 달라 직접 비교는 거칠다)", [
        dict(cats=["0.1.x\nbulkhead\n25", "0.1.4\n재고 DB 풀", "0.2.0\n행 잠금", "0.2.2\n16 버킷", "0.2.5\n주문 풀 6", "0.2.6\n풀 15\n호스트 k6", "0.2.6\n풀 15\n분산 20파드", "0.2.9\n분산", "0.2.13\n차단기\n분산 2회"],
             series=[("", [R] * 6 + [O] * 3, _whi, ["12.15", "5.59", "4.9~7.7", "30~48", "48.5", "49.3", "87.2", "138.9", "193 / 239"])], low=_wlo, vmax=540, target=(500, "목표 500\n~1,000", GR))], "단위 TPS · 옅은 부분은 두 측정값의 사이"),
    "r-chart-dev-ab": HBars("dev A/B: 에이전트 둘의 몫은 catalog 40.5% · gateway 25.7%", ["에이전트 둘 다 끔", "OTel 만 (Scouter 제거)", "샘플러 5%", "nginx 로그 끔", "히스토그램 끔"],
                            [("catalog", B, [-40.5, -31.9, -3.5, -4.1, -1.9]), ("gateway (JVM)", O, [-25.7, -9.4, 4.5, -7.5, -1.2])], -50, 12, (-15, "채택 규칙 −15%"), "요청당 CPU 변화 (기준선 대비 %, 음수가 좋음)"),
}


def _compare():
    """HTML·PDF 용 스크립트에 적힌 숫자 목록이 여기에도 있는지 본다."""
    import ast
    from pathlib import Path
    root, bad, n = Path(__file__).resolve().parents[1], [], 0
    mine = set()
    for c in CHARTS.values():
        for vals in [s[2] for p in getattr(c, "panels", []) for s in p["series"]] + [p["low"] for p in getattr(c, "panels", []) if "low" in p] + [s[2] for s in getattr(c, "series", [])]:
            mine.add(tuple(float(v) for v in vals))
    mine |= {tuple(_p95), tuple(map(float, _lv))}
    skip = {"mttr", "c"}  # chart-e3-mttr 는 덱에서 쓰지 않는다
    for f in ("figures/make_charts.py", "roles/figures/make_role_charts.py"):
        for a in ast.walk(ast.parse((root / f).read_text(encoding="utf-8"))):
            if isinstance(a, ast.Assign):
                try:
                    v = ast.literal_eval(a.value)
                except ValueError:
                    continue
                name = getattr(a.targets[0], "id", "")
                if name == "pts":
                    v = [p[1] for p in v]
                if name in ("crit", "high"):
                    v = [p[1] for p in v]
                if isinstance(v, list) and len(v) > 2 and all(isinstance(q, (int, float)) for q in v) and name not in skip:
                    n += 1
                    if tuple(float(q) for q in v) not in mine:
                        bad.append((f, name, v))
    print(f"값 목록 {n}개 대조, 다름 {len(bad)}개", *bad, sep="\n  ")
    return not bad


if __name__ == "__main__":
    raise SystemExit(0 if _compare() else 1)
