# E4d v6 partition1 — 만료 후 재검증과 응답코드 분석

**결론**: 직후 I3 +12 는 **진행 중 hold 12건이 Redis 에 남아 있던 집계 차이**였다. 재고 카운터(redis)는 처음부터 0 이었다. hold 가 만료된 뒤 I3 = 0 이 됐다(`verify-b-post-expiry-late.txt`, RESULT PASS). 되살아난 재고와 초과판매는 없었다.

```mermaid
flowchart LR
  A["(a) 종료 직후 12:08:54<br/>redis 0 + PAID 600 + hold 12 = 612<br/>I3 +12 FAIL"] -->|"hold TTL 300s 만료<br/>sweeper: PG 에 이미 sold → 복원 안 함"| B["(b') 재개 후 재검증<br/>redis 0 + PAID 600 + hold 0 = 600<br/>I3 0 PASS"]
```

| 시점 | redis 카운터 | PAID | 진행 중 hold | I3 | 결과 |
|---|---|---|---|---|---|
| (a) 종료 직후 (12:08:54 KST) | 0 | 600 | 12 | +12 | FAIL |
| (b') 재개 후 (`verify-b-post-expiry-late.when`) | 0 | 600 | 0 | 0 | PASS |

- **12의 출처**: 전환 시점 재구성 로그 `rebuilt: 412 -> 35 (... lost-confirm holds ignored=12, mode=clamp)` (`inv-logs-a.txt`, 03:07:43Z). PG 에는 확정됐지만 Redis 에는 확정 전이가 기록되지 않은 hold 가 12건 있었다. 재구성은 이 12건을 남은 재고 계산에서 뺐다. 그래서 카운터가 부풀지 않았고 hold 레코드만 남았다.
- **raise 미발동**: 재개 후 남아 있는 이전 컨테이너 로그(`--previous`)에서 이 이벤트의 `rebuilt` 는 위 clamp 1건뿐이었다. raise 는 없었다(`inv-logs-late-previous.txt`). 카운터 0 → 0 이었고, 감소는 hold 만료로만 일어났다.
- **절차상 한계 (숨기지 않음)**: 원래 (b) 는 종료 330초 뒤에 측정한다. 이번에는 실험을 중단해서(12:20) (b)·(c) 가 실행되지 않았다. VM 이 12:30–23:50 정지했다가 재기동한 뒤에 재검증했다. 그래서 정확히 언제 0 이 됐는지는 측정하지 않았다. 정지 전에도 종료 후 약 21분이 지나 TTL 300초를 넘겼다.

## 응답코드 분포 (k6 `summary.json` → `derived`)

| 코드 | 건수 | 의미 |
|---|---|---|
| 201 | 600 | 주문 생성 = PAID 600 |
| 409 sold-out | 60 | 재고 소진 뒤 정상 거절 |
| 402 | 6 | 결제 실패(시뮬레이터 실패율) → PAYMENT_FAILED 6 |
| 503 (gw fallback / inventory unavailable / other) | 0 / 0 / 0 | 네트워크 고립 중에도 클라이언트 5xx 0 |
| 429 · 403 · 네트워크 오류 | 0 · 0 · 0 | |

- 시도 666 = 201 600 + 409 60 + 402 6. 주문 p95 344 ms, p99 928 ms, TPS(창) 48.5.
- k6 exit 99 의 원인은 처리량 임계값 `ord_201 rate>=500` 위반이다(`k6.txt:59`). 실측은 48.5/s 로 Gate 5 쓰기 목표 미달과 같은 사안이다. 장애 영향이 아니다. `verify_exit=1` 은 직후 I3 +12 때문이다.
