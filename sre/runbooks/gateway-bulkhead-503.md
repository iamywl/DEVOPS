# 런북: 버스트에서 게이트웨이가 정상 주문에 503 (G1)

> 아래 "적용하지 않음"은 12-04 당시의 기록이다. 그 뒤 한도를 25 → 100 으로 올리고 혼잡 거절을 장애로 세지 않게 했다(TS-058). 느린 성공을 장애로 세던 문제는 TS-135 에서 고쳤고, 지금 한도는 200 이다. [트러블슈팅](../../docs/troubleshooting/README.md)

| 항목 | 내용 |
|---|---|
| 발생 일시 / 실험 | 2026-12-04 16:39~16:41 KST · 부하 05 · RUN `20261204T163720` (02 `20261204T164243` 에서도 발생) |
| 원본 증거 | `sre/reports/05-gateway-burst/{burst-levels.jsonl,nginx-edge-gateway-*.jsonl,prom-*.json,gateway-cb.tsv}`, `sre/reports/02-flash-sale/summary.json` |
| 연결된 알려진 한계 | `docs/known-limitations.md` G1 (확증) |
| 영향 | 02(500 VU)에서 주문 시도의 72%(4,128/5,737)가 503 `gw_fallback`, 구간 TPS 12.15. 정합성 영향 없음(Oversell/중복/장부차 0) |

## 1. 한눈에

```mermaid
flowchart LR
    S["증상\n동시 60 부터 503\n150 에서 75건"] --> C["원인\n게이트웨이 파드당 orders bulkhead 동시 25 초과\n거절이 CB failed 로 집계 → OPEN(not_permitted)"]
    C --> F["해결(미적용)\nbulkhead/CB 설정 분리·상향\n(이번엔 수정 금지, 기록만)"]
    F --> P["재발방지\n503 gw_fallback 비율 SLO\nbulkhead_available==0 알람"]
```

## 2. 증상

- `burst-levels.jsonl`: 수준 10~40 은 전부 201. 60 → 503 2, 100 → 25, 150 → 75(+inventory 503 12).
- 파드별 nginx 도착이 25 를 넘으면 정확히 25 만 통과하고 나머지는 ≤0.24s 에 503(`nginx-*.jsonl`).

```mermaid
sequenceDiagram
    participant K as k6 (동시 100)
    participant N as nginx(파드)
    participant B as SCG bulkhead(25)
    participant O as order-payment
    K->>N: 38 건 도착 (n99pn)
    N->>B: 38
    B->>O: 25 통과
    B-->>N: 13 BulkheadFull → 503 fallback (≈0.1s)
    O-->>K: 201 x24 + 402 x1
```

## 3. 원인

- 확인: 파드별 도착 − 25 = 503 수(5곳 일치). `calls{kind=failed}` 합이 503(gw) 과 같고(27, 43), 150 수준에서 `not_permitted` 32 가 추가로 거절(`prom-resilience4j_circuitbreaker_*.json`). `gateway-cb.tsv` 에서 150 수준 직후 두 파드 `cb_open=1`.
- 확인 못 한 것: bulkhead 값 25 의 출처 파일(저장소에 설정 코드가 없어 라이브러리 기본값으로 추정 — 미확정).
- 재현: `CONFIRM_LOAD=yes sre/scripts/run-load.sh 05`.

## 4. 해결

- 적용하지 않음(방침: 재현·측정만). 후보: `BulkheadFullException` 을 CB 실패에서 제외(`ignoreExceptions`), bulkhead 상향 또는 비활성, 라우트별 분리.

## 5. 재발방지

- `ord_503_gw_fallback` 비율 알람, `resilience4j_bulkhead_available_concurrent_calls==0` 알람(현재 규칙 없음).
- 회귀: `sre/k6/05-gateway-burst.js` 의 `ord_503_gw_fallback==0` 임계값.
