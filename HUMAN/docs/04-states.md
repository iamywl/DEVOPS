# 4. 상태 설명서

> 주문, 결제, 예약, 멱등키, 대기표가 어떤 상태를 거치는지 모았다. "이 상태는 정상인가?"를 판단할 때 본다.

**정상으로 끝나지 않은 것은 두 가지만 찾으면 된다.** 만든 지 20분이 넘었는데 `INITIATED`·`REFUNDING` 인 결제와, 60초 넘게 `IN_PROGRESS` 인 멱등키다.

```mermaid
flowchart LR
  K["멱등키<br/>IN_PROGRESS"] --> R["예약<br/>RESERVED"] --> P["결제<br/>INITIATED"] --> C["예약<br/>CONFIRMED"] --> F["한 번에 저장<br/>주문 PAID · 결제 SUCCEEDED<br/>멱등키 COMPLETED"]
  classDef ok fill:#d5f5e3,stroke:#1e8449,color:#1f2933
  class F ok
```

## 주문 (`orders.status`)

주문은 **끝난 뒤에만** 저장된다. 그래서 "처리 중" 상태가 없고, 한 번 저장되면 바뀌지 않는다.

| 상태 | 뜻 | HTTP |
|---|---|---|
| `PAID` | 결제와 좌석 확정이 모두 끝남 | 201 |
| `PAYMENT_FAILED` | 결제가 거절됐거나, 결제 뒤 좌석을 확정하지 못해 환불함 | 402 |
| `SOLD_OUT` | 좌석을 잡지 못함 | 409 |

주문 번호로 조회했을 때 404 라면 없는 번호이거나, 아직 처리 중이거나, 도중에 끊긴 것이다.

## 결제 (`payments.status`)

```mermaid
stateDiagram-v2
  [*] --> INITIATED: 결제를 부르기 전에 저장
  INITIATED --> SUCCEEDED: 주문 PAID
  INITIATED --> FAILED: 결제 거절
  INITIATED --> REFUNDING: 환불하기로 결정
  REFUNDING --> REFUNDED: 결제사 취소 완료
  SUCCEEDED --> [*]
  FAILED --> [*]
  REFUNDED --> [*]
```

- `REFUNDING` 을 **먼저 저장하고** 결제사에 취소를 요청한다. 그 사이 죽어도 다음 시도가 환불을 이어서 끝낸다.
- 환불로 들어선 결제는 다시 `SUCCEEDED` 가 될 수 없다. DB 트리거가 막는다.
- `INITIATED` 나 `REFUNDING` 이 15분 넘게 멈춰 있으면 정리 작업(2분마다)이 환불한다. 실패하면 15분 뒤 다시 한다.

## 좌석 예약

```mermaid
stateDiagram-v2
  [*] --> RESERVED: 좌석을 뺀다
  RESERVED --> CONFIRMED: 결제 성공
  RESERVED --> RELEASED: 결제 실패, 좌석 복원
  RESERVED --> EXPIRED: 300초 지남, 좌석 복원
  CONFIRMED --> CANCELLED: 환불, 좌석 복원
  CONFIRMED --> REJECTED: DB 가 상한 초과로 거절
  REJECTED --> [*]: 좌석을 복원하지 않음
```

| 상태 | 어디에 남나 |
|---|---|
| `RESERVED` · `EXPIRED` · `REJECTED` | Redis 에만 |
| `CONFIRMED` · `RELEASED` · `CANCELLED` | Redis 와 PostgreSQL |

- `REJECTED` 의 좌석을 복원하지 않는 이유는, Redis 가 실제보다 많이 세어 생긴 **없는 좌석**이기 때문이다. 복원하면 다음 손님에게 또 팔린다.
- 상태를 조회하면 `CONFIRMING` 이 나올 때가 있다. Redis 는 확정했는데 PostgreSQL 저장이 아직인 순간이다. 주문 서비스는 이때 구매로 보지 않고 환불한다.

## 멱등키 (`idempotency_keys.status`)

```mermaid
stateDiagram-v2
  [*] --> IN_PROGRESS: 첫 요청이 차지
  IN_PROGRESS --> COMPLETED: 결과 저장
  IN_PROGRESS --> IN_PROGRESS: 60초 넘게 멈추면 다음 요청이 넘겨받음
  IN_PROGRESS --> [*]: 결제 전에 실패하면 지움
  COMPLETED --> [*]: 24시간 뒤 지움
```

## 대기표

```mermaid
stateDiagram-v2
  [*] --> 대기: enter, 순번 받음
  대기 --> 입장: 공연마다 초당 50명
  입장 --> 토큰: 상태를 조회할 때마다 발급
  토큰 --> 입장: 5분 뒤 만료
```

토큰은 "줄을 섰다"만 증명하고 누구인지는 증명하지 않는다. 한 토큰으로 여러 번 주문할 수 있다([알려진 한계](../../docs/known-limitations.md) 8번).

## 이벤트 (`outbox.sent_at`)

| 값 | 뜻 |
|---|---|
| 비어 있음 | 아직 못 보냈다. Kafka 가 멈추면 쌓이고, 돌아오면 저절로 나간다 |
| 시각 | 보냈다. 받는 쪽이 처리했다는 뜻은 아니다 |

## 멈춘 것 찾기

아래는 읽기만 하는 조회다. `orders` DB 에서 실행한다.

```sql
-- 만든 지 20분이 넘었는데 끝나지 않은 결제
SELECT order_id, status, failure_reason, created_at, updated_at FROM payments
 WHERE status IN ('INITIATED', 'REFUNDING') AND created_at < now() - interval '20 minutes';

-- 60초 넘게 멈춘 멱등키
SELECT idempotency_key, locked_at FROM idempotency_keys
 WHERE status = 'IN_PROGRESS' AND locked_at < now() - interval '60 seconds';

-- 아직 보내지 못한 이벤트
SELECT count(*), min(created_at) FROM outbox WHERE sent_at IS NULL;
```

결제는 `updated_at` 이 아니라 **`created_at` 으로 찾는다.** 자동 환불이 실패할 때마다 `updated_at` 이 지금 시각으로 바뀌어, 계속 실패하는 결제가 새것처럼 보인다.

prod 에는 초기 시험이 남긴 결제 4건과 멱등키 10개가 있다. 이것은 새 문제가 아니다([남은 문제](../../docs/open-issues.md)). **상태를 손으로 고치지 않는다.** 처리 방법은 [런북](../../sre/runbooks/interrupted-orders.md)에 있다.

## 근거

`OrderService` · `IdempotencyStore` · `AbandonedOrderRecovery` · `ReservationService`, `inventory-lock-service` 와 `queue-service` 의 Lua 스크립트, 각 서비스의 `db/migration/`.
