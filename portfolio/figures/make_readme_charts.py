#!/usr/bin/env python3
"""루트 README 와 12-23 작업 기록에 쓰는 차트 2종. 값은 원본 파일에서 읽거나, 옮겨 적은 경우 출처를 적는다.
실행: /opt/anaconda3/bin/python3 portfolio/figures/make_readme_charts.py  (어디서 실행해도 된다)
"""
import os
import re
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..")
F = "/System/Library/Fonts/Supplemental/AppleGothic.ttf"
if os.path.exists(F):
    font_manager.fontManager.addfont(F)
    plt.rcParams["font.family"] = font_manager.FontProperties(fname=F).get_name()
BLUE, INK, MUTED, GRID = "#2e5c8a", "#1f2933", "#66717d", "#d9dee3"
plt.rcParams.update({"text.color": INK, "axes.labelcolor": MUTED, "xtick.color": MUTED, "ytick.color": INK})


def save(fig, name):
    fig.savefig(os.path.join(HERE, name), dpi=170, facecolor="white", bbox_inches="tight")
    plt.close(fig)


# ---- 1. 쓰기 처리량의 변화. 출처: PROGRESS.md §3 표(12.15, 138.9), §3-8-6(192.7/238.8), sre/reports/02-write-host-cpu/README.md(207.4/206.4)
rows = [("12-04  최초 (500 VU)", [12.15]), ("12-23 새벽  0.2.9 (800 VU)", [138.9]),
        ("12-23 오전  차단기 수정 (800 VU)", [192.7, 238.8]), ("12-23 오후  배포 설정 (800 VU)", [207.4, 206.4])]
fig, ax = plt.subplots(figsize=(8.6, 2.9))
for y, (name, v) in enumerate(rows):
    m = sum(v) / len(v)
    ax.barh(y, m, height=0.46, color=BLUE)
    if len(v) > 1 and max(v) - min(v) > 5:
        ax.plot([min(v), max(v)], [y, y], color=INK, lw=1.5)
        ax.plot(v, [y, y], "|", color=INK, ms=9, mew=1.5)
    ax.text(max(v) + 9, y, " / ".join(f"{x:g}" for x in v), va="center", fontsize=10)
ax.axvline(500, color=MUTED, ls="--", lw=1.2)
ax.text(494, -0.62, "목표 500", ha="right", va="center", fontsize=9, color=MUTED)
ax.set_yticks(range(len(rows)))
ax.set_yticklabels([r[0] for r in rows], fontsize=10)
ax.set_ylim(len(rows) - 0.5, -0.9)
ax.set_xlim(0, 530)
ax.set_xlabel("초당 완료 주문 (TPS). 막대 = 실행 평균, 가로선 = 실행별 범위", fontsize=9)
ax.xaxis.grid(True, color=GRID, lw=0.7)
ax.set_axisbelow(True)
ax.tick_params(length=0)
ax.spines[["top", "right", "bottom"]].set_visible(False)
ax.spines["left"].set_color(GRID)
save(fig, "chart-write-progress.png")

# ---- 2. HPA 확장: 시험별 파드 수 시작 -> 최대. 출처: sre/reports/03-hpa-node-memory/run-*/hpa-summary.txt
ORDER = [("edge-gateway", "게이트웨이"), ("order-payment-service", "주문"), ("inventory-lock-service", "재고"), ("queue-service", "대기열"),
         ("catalog-search-service", "카탈로그"), ("notification-audit-worker", "알림"), ("settlement-ledger-service", "정산")]
fig, axes = plt.subplots(1, 2, figsize=(8.6, 3.3), sharey=True)
for ax, (run, title) in zip(axes, (("110321", "11:03 시험"), ("112247", "11:22 시험"))):
    txt = open(os.path.join(ROOT, "sre/reports/03-hpa-node-memory", f"run-{run}", "hpa-summary.txt")).read()
    d = {m[1]: (int(m[2]), int(m[3])) for m in re.finditer(r"^(\S+) (\d+)->(\d+)", txt, re.M)}
    grew = 0
    for y, (k, _) in enumerate(ORDER):
        a, b = d[k]
        grew += b > a
        if b > a:
            ax.plot([a, b], [y, y], color=BLUE, lw=2)
            ax.plot(b, y, "o", color=BLUE, ms=9)
        ax.plot(a, y, "o", mfc="white", mec=BLUE if b > a else MUTED, mew=1.8, ms=8)
        ax.text(b + 0.4, y, f"{a}→{b}" if b > a else f"{a} 그대로", va="center", fontsize=9.5, color=INK if b > a else MUTED)
    ax.set_title(f"{title}: 7개 중 {grew}개 확장", fontsize=11, loc="left", color=INK)
    ax.set_xlim(1, 10.3)
    ax.set_xticks([2, 4, 6, 8])
    ax.set_xlabel("파드 수 (빈 원 = 시작, 채운 원 = 최대)", fontsize=9)
    ax.xaxis.grid(True, color=GRID, lw=0.7)
    ax.set_axisbelow(True)
    ax.tick_params(length=0)
    ax.spines[["top", "right", "bottom", "left"]].set_visible(False)
axes[0].set_yticks(range(7))
axes[0].set_yticklabels([n for _, n in ORDER], fontsize=10)
axes[0].invert_yaxis()
fig.tight_layout(w_pad=2)
save(fig, "chart-hpa-scale.png")
