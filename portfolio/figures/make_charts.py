#!/usr/bin/env python3
"""portfolio 보고서용 수치 차트 4종. 데이터는 전부 증빙 파일에서 옮겨 적은 값이며 출처를 주석으로 남긴다.
실행: /opt/anaconda3/bin/python3 portfolio/figures/make_charts.py  (저장소 루트에서)
색 규칙(교재 범례와 동일): 초록=검증됨, 빨강=실패/미충족, 주황=주의, 회색 점선=기준선·미측정.
"""
import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager

HERE = os.path.dirname(os.path.abspath(__file__))
for f in ("/System/Library/Fonts/Supplemental/AppleGothic.ttf",):
    if os.path.exists(f):
        font_manager.fontManager.addfont(f)
        plt.rcParams["font.family"] = font_manager.FontProperties(fname=f).get_name()
plt.rcParams["axes.unicode_minus"] = False
G, R, O, GR, B = "#1e8449", "#c0392b", "#b9770e", "#7f8c8d", "#2e5c8a"


def save(fig, name):
    fig.savefig(os.path.join(HERE, name), dpi=200, facecolor="white", bbox_inches="tight")
    plt.close(fig)


# ---- 1. Trivy 3회 (이미지당 범위) ------------------------------------------
# 출처: docs/troubleshooting/README.md TS-007 표 / docs/evidence/phase2/trivy-run1-before, trivy-run2-partial, trivy
scans = ["1차 (원본)", "2차 (Tomcat·Netty·BC 패치)", "3차 (Jackson·pgjdbc·snappy·lz4 패치)"]
crit = [(4, 8), (2, 2), (2, 2)]
high = [(7, 11), (5, 9), (0, 0)]
fig, ax = plt.subplots(1, 2, figsize=(9, 3.2), sharey=False)
for a, data, title, col, goal in ((ax[0], crit, "CRITICAL (이미지당)", R, 0), (ax[1], high, "HIGH (이미지당)", O, None)):
    for i, (lo, hi) in enumerate(data):
        a.bar(i, hi if hi else 0.12, width=0.5, color=col if hi else G, alpha=0.85)
        if lo != hi:
            a.bar(i, lo, width=0.5, color="white", alpha=0.0)
        lab = f"{lo}~{hi}" if lo != hi else f"{hi}"
        a.text(i, (hi if hi else 0.12) + 0.2, lab, ha="center", fontsize=10)
    a.set_xticks(range(3)); a.set_xticklabels(["1차", "2차", "3차"])
    a.set_title(title, fontsize=10); a.set_ylim(0, 13)
    a.spines[["top", "right"]].set_visible(False)
ax[0].axhline(0, color=GR, ls="--", lw=1)
ax[0].text(-0.45, 0.35, "목표 0", ha="left", color=GR, fontsize=8)
fig.suptitle("Trivy 스캔 3회: HIGH 는 0 이 됐지만 CRITICAL 2 는 남았다 (막대 높이 = 범위 상한)", fontsize=10, y=1.04)
save(fig, "chart-trivy.png")

# ---- 2. 카나리 자동 롤백 6회 ------------------------------------------------
# 출처: docs/evidence/phase3/cicd/drill-bad-run{1,2a,3,4,5}-summary.json 의 sec_deploy_to_recovered,
#       6번째(21.9 s)는 PROGRESS.md §3-2 의 "검증자 재실행" 값.
runs = ["1", "2", "3", "4", "5", "검증자"]
vals = [21.5, 21.1, 21.1, 20.2, 20.5, 21.9]
fig, ax = plt.subplots(figsize=(7, 3.2))
ax.bar(runs, vals, color=[G] * 6, width=0.55)
for i, v in enumerate(vals):
    ax.text(i, v + 1, f"{v}", ha="center", fontsize=9)
ax.axhline(60, color=GR, ls="--", lw=1)
ax.text(5.4, 61.5, "목표 < 60 s (계획값)", ha="right", color=GR, fontsize=8)
ax.set_ylim(0, 70); ax.set_ylabel("배포 → 복귀 완료 (초)")
ax.set_title("불량 카나리 자동 롤백 6회: 20.2~21.9 s (불량 유형 1종 · 20% 단계 한정)", fontsize=10)
ax.spines[["top", "right"]].set_visible(False)
save(fig, "chart-rollback.png")

# ---- 3. 에이전트(OTel+Scouter) 적용 전후 파드 메모리 -------------------------
# 출처: docs/evidence/phase4/agents/prod-before.txt (05:52:22Z), prod-after.txt (05:58:16Z) 의 `kubectl top pods` 단발 값(Mi).
# catalog-search-service 는 두 파일에서 파드 이름이 같아(미적용) 비교에서 제외.
before = {"edge-gateway": [309, 301, 298], "inventory-lock": [354, 337, 340], "notification-audit": [264, 253],
          "order-payment": [253, 256, 261], "queue": [258, 254, 305], "settlement-ledger": [272, 265]}
after = {"edge-gateway": [378, 355, 415], "inventory-lock": [459, 456, 459], "notification-audit": [377, 350],
         "order-payment": [375, 350, 382], "queue": [369, 375, 379], "settlement-ledger": [391, 387]}
names = list(before)
mb = [sum(before[n]) / len(before[n]) for n in names]
ma = [sum(after[n]) / len(after[n]) for n in names]
fig, ax = plt.subplots(figsize=(8, 3.4))
x = range(len(names))
ax.bar([i - 0.2 for i in x], mb, 0.4, label="적용 전", color=GR)
ax.bar([i + 0.2 for i in x], ma, 0.4, label="적용 후", color=O)
for i in x:
    ax.text(i + 0.2, ma[i] + 6, f"+{ma[i]-mb[i]:.0f}", ha="center", fontsize=9)
ax.set_xticks(list(x)); ax.set_xticklabels(names, fontsize=8)
ax.set_ylabel("파드 평균 메모리 (Mi)"); ax.legend(frameon=False, fontsize=8)
ax.set_title("JVM 에이전트 2종 적용 후 파드 메모리 (prod, kubectl top 단발 값의 서비스별 평균)", fontsize=10)
ax.spines[["top", "right"]].set_visible(False)
save(fig, "chart-agents-memory.png")

# ---- 4. Tempo 메모리 (OOM 수정 후 관측) ---------------------------------------
# 출처: docs/evidence/phase4/tempo-oom/09-tempo-stability-15min.csv (06:35:52Z~06:46:32Z, restarts 전 행 0).
pts = [("06:36:22", 1233), ("06:36:52", 1235), ("06:37:22", 1236), ("06:37:52", 1236), ("06:38:22", 813),
       ("06:38:52", 813), ("06:39:23", 812), ("06:39:53", 812), ("06:40:23", 69), ("06:41:47", 69),
       ("06:42:17", 696), ("06:45:02", 696), ("06:45:32", 696), ("06:46:02", 696), ("06:46:32", 363)]
fig, ax = plt.subplots(figsize=(8, 3.3))
ax.plot(range(len(pts)), [p[1] for p in pts], marker="o", color=B)
ax.axhline(1024, color=R, ls="--", lw=1); ax.text(len(pts) - 1, 1045, "이전 limit 1 Gi (이 값에서 OOMKilled)", ha="right", color=R, fontsize=8)
ax.axhline(2048, color=G, ls="--", lw=1); ax.text(len(pts) - 1, 2070, "조치 후 limit 2 Gi", ha="right", color=G, fontsize=8)
ax.set_xticks(range(len(pts))); ax.set_xticklabels([p[0][3:] for p in pts], rotation=60, fontsize=7)
ax.set_ylim(0, 2300); ax.set_ylabel("tempo-0 메모리 (Mi, kubectl top)")
ax.set_xlabel("UTC 시각 (분:초)  ·  전 구간 재시작 0, 약 11분 관측")
ax.set_title("Tempo 조치 후: 기동 직후 피크 약 1.2 GiB 가 1 Gi limit 을 넘는다는 것을 확인", fontsize=10)
ax.spines[["top", "right"]].set_visible(False)
save(fig, "chart-tempo-memory.png")

# ---- 5. 게이트웨이 버스트: 동시 수준별 응답 (Phase 5, 부하 05) ----------------
# 출처: sre/reports/05-gateway-burst/burst-levels.jsonl 를 옮긴 sre/reports/README.md 3.1 표 (RUN 20261204T163720, 수준당 1회).
lv = [10, 20, 25, 26, 30, 40, 60, 100, 150]
c201 = [10, 20, 25, 26, 30, 40, 58, 68, 63]
c402 = [0, 0, 0, 0, 0, 0, 0, 7, 0]
c503g = [0, 0, 0, 0, 0, 0, 2, 25, 75]
c503i = [0, 0, 0, 0, 0, 0, 0, 0, 12]
fig, ax = plt.subplots(figsize=(8, 3.6))
xs = range(len(lv)); bot = [0] * len(lv)
for vals, lab, col in [(c201, "201", G), (c402, "402 (환불)", O), (c503g, "503 게이트웨이 fallback", R), (c503i, "503 inventory", GR)]:
    ax.bar(xs, vals, 0.6, bottom=bot, label=lab, color=col)
    bot = [b + v for b, v in zip(bot, vals)]
ax.set_xticks(list(xs)); ax.set_xticklabels(lv)
ax.set_xlabel("1 VU 가 동시에 보낸 주문 수 (수준당 1회, 서로 다른 티켓)"); ax.set_ylabel("응답 수")
ax.legend(frameon=False, fontsize=8, loc="upper left")
ax.set_title("게이트웨이 버스트: 503 은 동시 수 60 부터 나타난다 (파드 3개, 파드당 bulkhead 25)", fontsize=10)
ax.spines[["top", "right"]].set_visible(False)
save(fig, "chart-gateway-burst.png")

# ---- 6. E3 PostgreSQL primary 종료 회차별 쓰기 중단 시간 -----------------------
# 출처: sre/reports/e3-cnpg-kill/<run>/mttr.json 을 옮긴 sre/reports/README.md 3.4 표 (MTTR_write, 1Hz 프로브).
runs = ["1회\npg-main-1 종료", "2회\npg-main-2 종료", "3회\npg-main-1 종료"]
mttr = [20.31, 23.18, 20.27]
fig, ax = plt.subplots(figsize=(6.5, 3.4))
ax.bar(runs, mttr, 0.5, color=B)
for i, v in enumerate(mttr):
    ax.text(i, v + 0.5, f"{v:.2f} s", ha="center", fontsize=9)
ax.axhline(30, color=R, ls="--", lw=1); ax.text(2.4, 30.6, "목표 30 s", ha="right", color=R, fontsize=8)
ax.set_ylim(0, 36); ax.set_ylabel("쓰기 중단 시간 (s)")
ax.set_title("E3: primary 종료 후 쓰기 복구 (n=3, 컨트롤 플레인 생존 조건)", fontsize=10)
ax.spines[["top", "right"]].set_visible(False)
save(fig, "chart-e3-mttr.png")

# ---- 7. 판매 한도 대비 PAID 주문 수 (정합성) ------------------------------------
# 출처: sre/reports/02-flash-sale/verify.txt (재고 1,000 -> PAID 985), sre/reports/e4-redis-kill/d-podfailure-600-oversell/verify.txt (재고 600 -> PAID 814).
labels = ["02 선착순\n(Redis 정상)", "E4d 페일오버 중\n(pod-failure 45 s)"]
stock = [1000, 600]; paid = [985, 814]
fig, ax = plt.subplots(figsize=(6.5, 3.4))
x = range(2)
ax.bar([i - 0.2 for i in x], stock, 0.4, label="재고(판매 한도)", color=GR)
ax.bar([i + 0.2 for i in x], paid, 0.4, label="PAID 주문", color=[G, R])
for i in x:
    ax.text(i - 0.2, stock[i] + 15, str(stock[i]), ha="center", fontsize=9)
    ax.text(i + 0.2, paid[i] + 15, str(paid[i]), ha="center", fontsize=9)
ax.text(1, 930, "초과판매 214", ha="center", color=R, fontsize=10, fontweight="bold")
ax.set_xticks(list(x)); ax.set_xticklabels(labels); ax.set_ylim(0, 1150); ax.set_ylabel("건수")
ax.legend(frameon=False, fontsize=8, loc="upper right")
ax.set_title("재고 대비 PAID: 정상 시 985 <= 1,000, Redis 페일오버 중 814 > 600", fontsize=10)
ax.spines[["top", "right"]].set_visible(False)
save(fig, "chart-oversell.png")
print("ok")


# ---- 8. TS-124 / TS-126: 읽기 2,000 RPS 게이트웨이 수정 전후 -------------------
# 출처: sre/reports/01-read-spike-after-ts124/README.md 표 (기준 = 01-read-spike-distributed/run-2000rps-25pods, v1, v2)
#       docs/troubleshooting/README.md TS-124 후속 표. 조건마다 1회 실행.
labels = ["이전\n768Mi\n힙 75%", "v1\n1Gi\n힙 75%\n(55% 미적용)", "v2\n1Gi\n힙 55%\n(적용)"]
pct503 = [37.28, 24.18, 7.04]
p95 = [2630.6, 5863.3, 1097.1]
oom = [1, 2, 0]
cols = [R, O, G]
fig, ax = plt.subplots(1, 3, figsize=(11, 3.4))
for a, vals, title, fmt in ((ax[0], pct503, "503 비율 (%)", "{:.2f}"),
                            (ax[1], p95, "파드 p95 중앙값 (ms)", "{:,.1f}"),
                            (ax[2], oom, "게이트웨이 OOMKilled (건)", "{:d}")):
    a.bar(range(3), vals, color=cols, alpha=0.85, width=0.55)
    for i, v in enumerate(vals):
        a.text(i, v + max(vals) * 0.02, fmt.format(v), ha="center", fontsize=9)
    a.set_xticks(range(3)); a.set_xticklabels(labels, fontsize=7.5)
    a.set_title(title, fontsize=10); a.set_ylim(0, max(vals) * 1.18)
save(fig, "chart-ts124-before-after.png")


# ---- 9. 2,000 RPS 503 비율의 경과 (TS-124 → TS-129) ---------------------------
# 출처: sre/reports/01-read-spike-ts129/README.md (xychart·표), 01-read-spike-0.2.7/README.md, 01-read-spike-after-ts124/README.md.
#       p95 는 같은 표의 "파드 p95 중앙값". 조건마다 1회 실행. 앞 3개 값은 --set 없이(VU 200/2,000) 실행됐고
#       12-05 기준·합의안 d 는 --set PRE_VUS=20 MAX_VUS=150 (TS-130).
labels = ["12-05 기준\n(768Mi · 힙 75%)", "게이트웨이 수정\n(0.2.6 v2)", "0.2.7\n파드 나이 약 3분", "0.2.7\n파드 나이 약 1시간", "합의안 d\n(0.2.7 · 12-05 와\n같은 옵션)"]
pct = [37.28, 7.04, 13.84, 3.56, 0.00]
p95v = [2630.6, 1097.1, 833.1, 468.5, 90.2]
cols = [R, O, O, O, G]
fig, ax = plt.subplots(figsize=(9.2, 3.8))
ax.bar(range(5), pct, color=cols, alpha=0.85, width=0.55)
for i, (v, p) in enumerate(zip(pct, p95v)):
    ax.text(i, v + 1.0, "{:.2f}%".format(v), ha="center", fontsize=10, fontweight="bold")
labels = [l + "\np95 {:,.1f} ms".format(p) for l, p in zip(labels, p95v)]
ax.set_xticks(range(5)); ax.set_xticklabels(labels, fontsize=8)
ax.set_ylim(0, 44); ax.set_ylabel("503 비율 (%)")
ax.set_title("prod 2,000 RPS 읽기 부하: 503 비율 (막대 아래 = 파드 p95 중앙값)", fontsize=10)
save(fig, "chart-ts129-503.png")
