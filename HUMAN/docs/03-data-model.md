# 3. 데이터 구조

> 어떤 데이터가 어느 표에 있는지 찾아보는 글이다. DB 를 조회하거나 스키마를 바꿀 때 본다.

**서비스마다 자기 DB 만 쓴다.** PostgreSQL 한 벌 안에 DB 5개가 있고, 서비스는 남의 DB 를 읽지 않는다. 필요한 것은 HTTP 나 이벤트로 받는다.

```mermaid
flowchart LR
  subgraph PG["PostgreSQL pg-main"]
    D1[("orders")] ~~~ D2[("inventory")] ~~~ D3[("ledger")] ~~~ D4[("audit")] ~~~ D5[("catalog")]
  end
  O["주문"] --> D1
  I["재고"] --> D2
  L["정산 장부"] --> D3
  A["알림 · 감사"] --> D4
  C["조회"] --> D5
  I --- R[("Redis")]
  Q["대기열"] --- R
  C --- R
```

## orders — 주문과 결제

```mermaid
erDiagram
  orders ||--o| payments : "order_id"
  idempotency_keys ||--o| orders : "order_id"
  orders {
    uuid id PK "멱등키에서 계산"
    varchar event_id
    varchar sku
    int quantity
    numeric amount
    varchar status "PAID, PAYMENT_FAILED, SOLD_OUT"
    uuid reservation_id
    varchar idempotency_key UK
  }
  payments {
    bigint id PK
    uuid order_id UK "주문당 하나"
    varchar status "INITIATED, SUCCEEDED, FAILED, REFUNDING, REFUNDED"
    text request "끊긴 주문을 되살릴 정보"
  }
  idempotency_keys {
    varchar idempotency_key PK
    char request_hash
    varchar status "IN_PROGRESS, COMPLETED"
    text response_body
    timestamptz locked_at
  }
```

- **결제 행이 주문 행보다 먼저 생긴다.** 결제를 부르기 전에 `INITIATED` 를 저장해, 서버가 죽어도 흔적이 남는다. 그래서 두 표 사이에 외래 키가 없다.
- DB 트리거가 `REFUNDING` 을 `REFUNDED` 가 아닌 상태로 바꾸는 갱신과, `REFUNDED` 를 바꾸는 갱신을 거절한다.
- 완료된 멱등키는 24시간 뒤 지운다. 그 뒤 같은 키가 와도 주문 행을 보고 같은 답을 만든다.

## inventory — 좌석

```mermaid
erDiagram
  inventory_bucket ||--o{ reservation_allocation : "bucket_no"
  reservation ||--o{ reservation_allocation : "reservation_id"
  inventory_bucket {
    varchar event_id PK
    varchar sku PK
    int bucket_no PK
    bigint capacity
    bigint sold "CHECK sold <= capacity"
  }
  reservation {
    uuid id PK "주문과 좌석에서 계산"
    varchar order_id
    int quantity
    varchar status "CONFIRMED, RELEASED, CANCELLED"
  }
  reservation_allocation {
    uuid reservation_id PK
    int bucket_no PK
    int quantity
  }
  item_price {
    varchar event_id PK
    varchar sku PK
    numeric unit_price
  }
```

- **좌석 수를 버킷 여러 줄로 나눠 적는다.** 한 줄이면 모든 확정이 그 줄 앞에서 기다린다. prod 는 새로 등록하는 재고를 최대 128줄로 나눈다.
- `CHECK (sold <= capacity)` 가 초과판매를 막는 마지막 장치다.
- 300초짜리 예약은 여기 없고 Redis 에 있다. DB 에는 확정, 해제, 취소된 것만 남는다.
- `inventory_item` 은 옛 버전을 위한 뷰이고, 실제 옛 표는 `inventory_item_legacy` 다. 새 코드에서 쓰지 않는다.

## ledger — 장부

```mermaid
erDiagram
  account ||--o{ ledger_posting : "account_code"
  journal_entry ||--|{ ledger_posting : "journal_entry_id"
  journal_entry {
    uuid id PK
    uuid event_id UK
    varchar order_id UK "주문당 전표 하나"
    date entry_date
    numeric total_amount
  }
  ledger_posting {
    bigint id PK
    date posting_date PK "월별 파티션"
    varchar account_code FK
    char direction "D 차변, C 대변"
    numeric amount
  }
  account {
    varchar code PK
    varchar name
  }
  order_paid_projection {
    varchar order_id PK
    numeric amount
    date paid_date
  }
  reconciliation_run {
    bigint id PK
    date business_date
    varchar status "MATCHED, MISMATCH"
    int mismatch_count
  }
```

100,000원짜리 표 한 장은 이렇게 적힌다.

| 계정 | 차변 | 대변 |
|---|---|---|
| 1100 결제사에서 받을 돈 | 100,000 | |
| 4000 표 매출 | | 97,000 |
| 4100 수수료 매출(3%) | | 3,000 |

- 커밋하는 순간 DB 가 차변과 대변의 합을 확인하고, 다르면 저장을 거절한다.
- `ledger_posting` 과 `journal_entry` 는 고치거나 지울 수 없다. **환불 전표는 만들지 않는다.** `order.paid` 만 장부에 오고, 환불된 주문은 이 이벤트를 내지 않기 때문이다.

## audit 와 catalog

| DB | 표 | 내용 |
|---|---|---|
| audit | `audit_log` | 이벤트 원문. `event_id` 가 유일해 두 번 받아도 한 줄이다 |
| audit | `notification_log` | 보낸 알림. 실제 발송은 하지 않고 채널이 `SIMULATED` 다 |
| catalog | `event` | 공연. 상태는 `UPCOMING` `ON_SALE` `SOLD_OUT` `CLOSED` |
| catalog | `seat_section` | 좌석 등급, 화면에 보여 줄 가격과 정원 |
| catalog | `product` | 굿즈 |

**가격이 두 곳에 있다.** 화면은 `seat_section.price` 를 보여 주고, 주문은 재고 DB 의 `item_price.unit_price` 로 검사한다. 두 값을 맞춰 주는 작업은 없으므로 가격을 바꿀 때 둘 다 고친다.

## 여러 DB 에 똑같이 있는 표

| 표 | 있는 DB | 하는 일 |
|---|---|---|
| `outbox` | orders, inventory, ledger | 보낼 이벤트. `sent_at` 이 비어 있으면 아직 안 보냈다 |
| `processed_events` | inventory, ledger | 처리한 이벤트 번호 |

두 표는 지우는 작업이 없어 계속 커진다([남은 문제](../../docs/open-issues.md) 14번).

## Redis

| 키 | 내용 | 사라지는 때 |
|---|---|---|
| `stock:<공연>:<좌석>` | 남은 좌석 수 | 만료 없음 |
| `resv:<예약>` | 예약 상태 | 예약 중 360초, 확정하고 DB 에 저장한 뒤 10분 |
| `resv:expiry` | 만료 시각순 예약 목록 | 확정, 해제, 만료 때 뺀다 |
| `queue:<공연>` | 대기 줄 | 입장하면 뺀다 |
| `queue:<공연>:admitted` | 입장한 사람 | 마지막 입장 뒤 6시간 |
| `queue:<공연>:users` | 손님과 대기 번호 | **지우지 않는다**([남은 문제](../../docs/open-issues.md) 20번) |
| `catalog:events` · `catalog:event:<공연>` | 조회 캐시 | 60초 안팎 |

## 스키마를 바꿀 때

```mermaid
flowchart LR
  A["1. 더하기만 한다<br/>새 칸은 NULL 허용"] --> B["2. 새 버전 배포<br/>옛 파드도 함께 돈다"] --> C["3. 옛 버전이<br/>모두 사라진 뒤 정리"]
```

- 파일은 `services/<서비스>/src/main/resources/db/migration/V<번호>__<설명>.sql` 에 새로 만든다. **이미 적용한 파일은 주석도 고치지 않는다.** Flyway 가 내용이 달라졌다고 기동을 막는다.
- 바쁜 표를 바꿀 때는 `SET LOCAL lock_timeout = '3s'` 를 먼저 넣는다. 오래 기다리며 뒤의 결제를 막는 것보다 실패하는 편이 낫다.
- 제약은 `NOT VALID` 로 더하고 다음 파일에서 `VALIDATE` 한다. 주문 서비스의 V2, V3 이 예다.

더 깊은 내용은 [DBA 문서](../../docs/guide/expert/dba.md)와 [`22-deep-data`](../22-deep-data.pptx) 덱에 있다.
