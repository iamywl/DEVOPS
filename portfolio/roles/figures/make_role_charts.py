#!/usr/bin/env python3
"""직무별 덱용 추가 차트 3종. 값은 전부 PROGRESS.md / TS 기록 / sre/reports 에서 옮겨 적은 것이며 출처를 주석으로 남긴다.
실행: /opt/anaconda3/bin/python3 portfolio/roles/figures/make_role_charts.py  (저장소 루트에서)
색 규칙: 초록=검증됨·목표 충족, 빨강=목표 미달, 주황=주의, 회색 점선=목표선.
"""
import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager

HERE = os.path.dirname(os.path.abspath(__file__))
f = "/System/Library/Fonts/Supplemental/AppleGothic.ttf"
font_manager.fontManager.addfont(f)
plt.rcParams["font.family"] = font_manager.FontProperties(fname=f).get_name()
plt.rcParams["axes.unicode_minus"] = False
G, R, O, GR, B = "#1e8449", "#c0392b", "#b9770e", "#7f8c8d", "#2e5c8a"


def save(fig, name):
    fig.savefig(os.path.join(HERE, name), dpi=200, facecolor="white", bbox_inches="tight")
    plt.close(fig)


# 1. dev A/B: 변형별 요청당 CPU 변화율 (%)
# 출처: sre/reports/ts129-dev-ab-20261206/, portfolio/slides.md 슬라이드 17 (Table 3b). dev 파드 1개, 평탄 504 rps, 변형당 1회.
# 기준선 잡음(두 번 잰 차이): catalog 0.002 ms, gateway 0.040 ms. 채택 규칙 15%.
variants = ["에이전트 둘 다 끔", "OTel 만 (Scouter 제거)", "샘플러 5%", "nginx 로그 끔", "히스토그램 끔"]
cat = [-40.5, -31.9, -3.5, -4.1, -1.9]
gw = [-25.7, -9.4, 4.5, -7.5, -1.2]
fig, ax = plt.subplots(figsize=(9, 3.6))
y = range(len(variants))
h = 0.36
b1 = ax.barh([i - h / 2 for i in y], cat, h, color=B, label="catalog")
b2 = ax.barh([i + h / 2 for i in y], gw, h, color=O, label="gateway (JVM)")
for bars in (b1, b2):
    for r in bars:
        v = r.get_width()
        ax.text(v - 1 if v < 0 else v + 1, r.get_y() + r.get_height() / 2, f"{v:+.1f}%", va="center",
                ha="right" if v < 0 else "left", fontsize=8)
ax.axvline(-15, color=R, ls="--", lw=1)
ax.text(-15, -0.75, "채택 규칙 -15%", color=R, fontsize=8, ha="center")
ax.axvline(0, color=GR, lw=0.8)
ax.set_yticks(list(y)); ax.set_yticklabels(variants, fontsize=9)
ax.invert_yaxis(); ax.set_xlim(-50, 12)
ax.set_xlabel("요청당 CPU 변화 (기준선 대비 %, 음수가 좋음)", fontsize=9)
ax.legend(fontsize=8, loc="lower right", frameon=False)
ax.spines[["top", "right"]].set_visible(False)
fig.suptitle("dev A/B: 에이전트 둘의 몫은 catalog 40.5% · gateway 25.7% (Scouter 제거가 기준을 넘은 것은 catalog 뿐)", fontsize=10, y=1.0)
save(fig, "r-chart-dev-ab.png")

# 2. PG primary kill 쓰기 중단 시간 (초)
# 출처: sre/reports/e3-cnpg-kill/ (0.1.x), sre/reports/e3-cnpg-kill-0.2.7/ (0.2.7). 회차당 1회, 프로브 해상도 1 s.
fig, ax = plt.subplots(figsize=(6.4, 3.4))
old = [23.34, 24.52, 23.951]  # 첫 성공 응답을 받은 시각까지(TS-144)
new = [27.40, 26.96, 29.83]
now = [33.06, 27.66, 26.98]  # 0.2.13, 2026-12-23
w = 0.27
for k, (vals, col, lab) in enumerate([(old, GR, "0.1.x"), (new, B, "0.2.7"), (now, O, "0.2.13 (현재)")]):
    for i, v in enumerate(vals):
        ax.bar(i + (k - 1) * w, v, w * 0.94, color=col, label=lab if i == 0 else None)
        ax.text(i + (k - 1) * w, v + 0.4, f"{v:.1f}", ha="center", fontsize=8)
ax.axhline(30, color=R, ls="--", lw=1)
ax.text(2.45, 30.4, "목표 30 s", color=R, fontsize=8, ha="right")
ax.set_xticks(range(3)); ax.set_xticklabels(["1회", "2회", "3회"])
ax.set_ylim(0, 44); ax.set_ylabel("쓰기 중단 (s)", fontsize=9)
ax.legend(fontsize=9, frameon=False, loc="upper left", ncol=3)
ax.spines[["top", "right"]].set_visible(False)
fig.suptitle("PG primary 종료: 현재 버전은 3회 중 1회가 목표 30 s 를 넘었다", fontsize=10, y=1.0)
save(fig, "r-chart-e3-versions.png")

# 3. 선착순 쓰기 TPS 변화 (목표 500~1,000)
# 출처: PROGRESS.md §3-5 · §3-6 · §3-7 · §3-8 의 mermaid 와 §3-8-6. 버전마다 조건이 다르다(단일 IP 호스트 k6 / 분산 생성기).
steps = ["0.1.x\nbulkhead 25", "0.1.4\n재고 DB 풀", "0.2.0\n행 잠금", "0.2.2\n16 버킷", "0.2.5\n주문 풀 6", "0.2.6 풀 15\n(호스트 k6)", "0.2.6 풀 15\n(분산 20파드)", "0.2.9\n(분산)", "0.2.13 차단기\n(분산, 2회)"]
lo = [12.15, 5.59, 4.9, 30, 48.5, 49.3, 87.2, 138.9, 192.7]
hi = [12.15, 5.59, 7.7, 48, 48.5, 49.3, 87.2, 138.9, 238.8]
labels = ["12.15", "5.59", "4.9~7.7", "30~48", "48.5", "49.3", "87.2", "138.9", "192.7 / 238.8"]
fig, ax = plt.subplots(figsize=(10.5, 3.6))
for i, (a, b, t) in enumerate(zip(lo, hi, labels)):
    ax.bar(i, a, 0.55, color=R if i < 6 else O)
    if b > a:
        ax.bar(i, b - a, 0.55, bottom=a, color=R, alpha=0.45)
    ax.text(i, b + 8, t, ha="center", fontsize=9)
ax.axhline(500, color=GR, ls="--", lw=1)
ax.text(8.4, 512, "목표 500~1,000 TPS", ha="right", color=GR, fontsize=8)
ax.set_ylim(0, 600)
ax.set_xticks(range(len(steps))); ax.set_xticklabels(steps, fontsize=8)
ax.set_ylabel("TPS", fontsize=9)
ax.spines[["top", "right"]].set_visible(False)
fig.suptitle("쓰기 병목은 계층을 옮겨 갔지만 목표에는 닿지 못했다 (버전마다 조건이 달라 직접 비교는 거칠다)", fontsize=10, y=1.0)
save(fig, "r-chart-write-tps.png")
print("ok")
