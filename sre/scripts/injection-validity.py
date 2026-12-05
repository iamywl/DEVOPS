#!/usr/bin/env python3
"""주입 시각(T0)이 부하(주문) 구간 안이었는지 판정한다 (TS-107). 무효 실행을 자동으로 INVALID 로 표시.

  injection-validity.py --t0 <epoch_ms> --manifest <manifest.json> [--min-remaining-s 5] [--out validity.txt]
  종료코드: 0 VALID · 1 INVALID(주입이 k6 종료 이후이거나 남은 부하 < min-remaining-s) · 2 입력 오류
부하 구간 끝 = manifest.k6_end_ms (k6 프로세스 종료 시각; 주문 마지막 시도 ≤ 이 값이므로 이 값 이후 주입은 확실히 무효).
"""
import argparse, json, sys

ap = argparse.ArgumentParser()
ap.add_argument("--t0", type=int, required=True)
ap.add_argument("--manifest", required=True)
ap.add_argument("--min-remaining-s", type=float, default=5.0)
ap.add_argument("--out")
a = ap.parse_args()
try:
    m = json.load(open(a.manifest))
    start, end = int(m["k6_start_ms"]), int(m["k6_end_ms"])
except Exception as e:
    print(f"입력 오류: {e}", file=sys.stderr); sys.exit(2)
into, remain = (a.t0 - start) / 1000, (end - a.t0) / 1000
if a.t0 > end:
    v, why = "INVALID", f"주입(T0)이 k6 종료보다 {-remain:.1f}s 늦음 — 부하 중 장애가 아니다"
elif remain < a.min_remaining_s:
    v, why = "INVALID", f"주입 뒤 남은 부하 {remain:.1f}s < {a.min_remaining_s}s — 영향 관측 구간 부족"
else:
    v, why = "VALID", f"주입은 k6 시작 +{into:.1f}s, 종료 {remain:.1f}s 전"
line = f"injection_validity={v}  t0_into_load_s={into:.1f}  load_remaining_s={remain:.1f}  ({why})"
print(line)
if a.out:
    open(a.out, "w").write(line + "\n")
sys.exit(0 if v == "VALID" else 1)
