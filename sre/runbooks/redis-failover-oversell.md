# 런북: Redis 페일오버 중 재고 초과판매 (한계 2)

> 아래 "적용하지 않음"은 12-04 당시의 기록이다. 그 뒤 PostgreSQL 총좌석 상한을 넣었고(TS-062), 재시험에서 초과판매는 0 이었다(TS-101). [트러블슈팅](../../docs/troubleshooting/README.md)

| 항목 | 내용 |
|---|---|
| 발생 일시 / 실험 | 2026-12-04 17:02:56~17:03:34 KST · E4d · RUN `20261204T170240` (b: `20261204T165710`) |
| 원본 증거 | `sre/reports/e4-redis-kill/d-podfailure-600-oversell/{verify.txt,verify.json,sentinel.tsv,target.txt,applied.yaml,summary.json}`, `b-podfailure-3000/` |
| 연결된 알려진 한계 | `docs/known-limitations.md` 2 (재현), 5 (병행 발생) |
| 영향 | 재고 600 에 PAID 814 = **Oversell 214**, DB sold 826. 중복결제 0, 장부차 0.00. 사용자 체감: 읽기·대기열 73/73 200, 주문은 재시도로 503 0 |

## 1. 한눈에

```mermaid
flowchart LR
    S["증상\nredis+PAID+hold=851 ≠ 600\nPAID 814 > 600"] --> C["원인(관찰)\nmaster pod-failure → Sentinel 승격 2.79s\n승격 후 재고 키가 기대보다 +251 큼\n(경로 미규명: 복제 지연 가설)"]
    C --> F["해결(미적용)\n승격 후 PG 기준 재고 재동기화\n/ WAIT·min-replicas-to-write"]
    F --> P["재발방지\nverify-invariants I1·I3 를 페일오버 후 자동 실행\nSentinel +switch-master 알람"]
```

## 2. 증상

- `verify.txt`: `PAID=814, PAYMENT_FAILED=45, SOLD_OUT=59`; I1 FAIL(814>600), I3 FAIL(851≠600, +251), I4b FAIL(sold 826 > 600).
- 타임라인(호스트 epoch): k6 시작 1796371376967 → T0 1796371389195(+12.2s) → Sentinel master redis-1(1796371391988, T0+2.79s) → k6 종료 1796371414780.

```mermaid
sequenceDiagram
    participant K as k6
    participant I as inventory-lock
    participant R2 as redis-2(master)
    participant R1 as redis-1
    K->>I: reserve x N
    I->>R2: 차감
    Note over R2: T0 pod-failure
    R2--xI: 연결 끊김
    Note over R1: T0+2.79s Sentinel 승격
    I->>R1: 이후 차감 (일부 이전 차감이 없는 값에서 시작)
    K->>I: 600 한도를 넘어 계속 201
```

## 3. 원인

- 확인된 사실: 승격 시점에 맞춰 재고 키가 기대치보다 커졌다(+204 in b, +251 in d). 승격 없는 파드 kill(a)과 페일오버 없는 02 본실행에서는 보존식이 한계 5 건수만큼만 어긋남.
- 추정(미확정): 복제가 비동기라 승격된 레플리카가 마지막 수 초의 차감을 갖지 못함. 레플리카 offset 은 캡처하지 않았다.
- 재현: `sre/reports/e4-redis-kill/d-podfailure-600-oversell/applied.yaml`(pod-failure 45s)을 부하 시작 약 12s 후 적용.

## 4. 해결

- 적용하지 않음. 후보: 확정 시 PG(`sold ≤ total`) 를 권위로 삼는 제약, 승격 후 Redis 재고를 PG 에서 재산정.

## 5. 재발방지

- 페일오버 직후 `verify-invariants.sh` I1/I3 자동 점검, `+switch-master` 알람(TS-052 제안과 동일).
