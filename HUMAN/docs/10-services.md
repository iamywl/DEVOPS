# 10. 서비스별 상세 설명

> 코드를 처음 여는 개발자를 위한 글이다. 서비스마다 **하는 일, 처리 순서, 중요한 클래스, 고장 났을 때의 행동**을 적었다. 실제 코드에서 옮겼다.

**돈과 좌석은 주문과 재고 서비스에서 정해진다.** 처음이라면 이 둘부터 읽는다. 나머지는 앞에서 막거나(게이트웨이, 대기열), 보여 주거나(조회), 뒤에서 기록한다(장부, 감사).

```mermaid
flowchart LR
  G["게이트웨이<br/>검사하고 넘긴다"] --> Q["대기열<br/>줄을 세운다"]
  G --> C["조회<br/>공연을 보여 준다"]
  G --> O["주문<br/>결제까지 책임진다"] -->|"HTTP"| I["재고<br/>좌석을 센다"]
  O -->|"Kafka"| L["장부<br/>전표를 적는다"]
  O -->|"Kafka"| A["감사<br/>모두 기록한다"]
  O -->|"결제 실패"| I
  classDef core fill:#d5f5e3,stroke:#1e8449,color:#1f2933
  class O,I core
```

| 서비스 | 자바 코드(줄) | 저장소 | 읽는 데 필요한 배경 |
|---|---|---|---|
| 주문 | 1,008 | PostgreSQL `orders` | 트랜잭션, 멱등성 |
| 재고 | 1,325 | Redis, PostgreSQL `inventory` | Lua 스크립트, 행 잠금 |
| 조회 | 593 | Redis, PostgreSQL `catalog` | 캐시 |
| 장부 | 451 | PostgreSQL `ledger` | 복식부기 |
| 게이트웨이 | 254 | Redis(요청 수) | Spring Cloud Gateway |
| 대기열 | 246 | Redis | 정렬된 집합 |
| 감사 | 128 | PostgreSQL `audit` | Kafka 소비자 |
| 공통 코드 | 1,151 | 각 서비스의 DB | Outbox |

파일은 `services/<서비스>/src/main/java/com/devops/ticketing/` 아래에 있다.

---

## 주문 — `order-payment-service`

**한 번의 주문 요청을 끝까지 책임진다.** 좌석을 잡고, 결제하고, 좌석을 확정하고, 결과를 한 트랜잭션으로 저장한다.

```mermaid
sequenceDiagram
  participant C as 손님
  participant O as OrderService
  participant D as orders DB
  participant I as 재고
  participant P as 모의 결제
  C->>O: 주문 + 멱등키
  O->>D: ① 멱등키 차지
  O->>I: ② 좌석 예약 (금액도 검사)
  O->>D: ③ 결제 INITIATED 저장
  O->>P: ④ 결제
  O->>I: ⑤ 좌석 확정
  O->>D: ⑥ 주문 + 결제 + 이벤트 + 멱등키 결과를 한 번에
  O-->>C: 201 PAID
```

| 이 사이에 서버가 죽으면 | 남는 것 | 정리되는 방법 |
|---|---|---|
| ①~② | 멱등키만 | 60초 뒤 재시도가 넘겨받는다 |
| ②~③ | 멱등키, 좌석 예약 | 예약은 300초 뒤 저절로 풀린다 |
| ③~⑥ | 결제가 `INITIATED` | 재시도하면 완료되거나 환불된다. 재시도가 없으면 마지막 시도에서 15분이 지난 뒤 자동 환불(2분마다 찾는다) |
| ⑥ 뒤, 응답 전 | 모두 저장됨 | 재시도하면 같은 결과를 준다 |

| 클래스 | 하는 일 |
|---|---|
| `OrderService` | 위 순서 전체. `place()` 가 입구, `execute()` 가 본문, `finish()` 가 ⑥이다 |
| `IdempotencyStore` | 같은 키의 요청 중 하나만 실행시킨다. DB 의 기본 키가 심판이다 |
| `InventoryClient` | 재고 호출. 응답을 매진, 금액 오류, 예약 상실, 일시 장애로 나눈다 |
| `ResilienceConfig` | 재고 호출을 최대 3번까지 시도(0.1초 간격)하는 규칙과 차단기 |
| `AbandonedOrderRecovery` | 2분마다 15분 넘게 멈춘 결제를 찾아 환불한다 |
| `MockPaymentGateway` | 가짜 결제사. 기록이 메모리에만 있다 |

**고칠 때 지킬 것**

- 결제 상태는 **조건을 걸고** 바꾼다(`WHERE status = …`). 바뀐 행이 0이면 다른 실행이 먼저 끝낸 것이다.
- 환불하기로 했으면 `REFUNDING` 을 저장한 뒤에 결제사를 부른다.
- 좌석 확정의 답을 못 받으면 바로 환불하지 않고 상태를 물어본다. `CONFIRMED` 면 구매를 유지한다.
- 금액이 틀린 요청은 아무것도 잡지 않은 상태라 멱등키를 지운다. 손님이 금액을 고쳐 같은 키를 쓸 수 있다.

## 재고 — `inventory-lock-service`

**좌석을 두 번 센다.** Redis 에서 빠르게 빼고, PostgreSQL 에서 최종으로 확정한다. 둘이 다르면 PostgreSQL 이 맞다.

```mermaid
flowchart LR
  A["예약 요청"] --> B["금액 검사<br/>ItemPrices"] --> C["reserve.lua<br/>Redis 에서 빼고<br/>300초 예약"]
  C --> D["확정 요청"] --> E["confirm.lua<br/>상태를 확정으로"] --> F{"버킷에<br/>자리가 있나"}
  F -->|"있다"| G["확정 저장"]
  F -->|"없다"| H["거절<br/>좌석을 돌려놓지 않음"]
  C -.->|"300초 지남"| S["ExpirySweeper<br/>좌석을 돌려놓음"]
  classDef ok fill:#d5f5e3,stroke:#1e8449,color:#1f2933
  classDef no fill:#fadbd8,stroke:#c0392b,color:#1f2933
  class G ok
  class H no
```

| 클래스 | 하는 일 |
|---|---|
| `ReservationService` | 예약, 확정, 해제, 취소. 확정과 해제는 예약마다 Redis 잠금을 건다 |
| `InventoryRedis` 와 `resources/lua/` | Redis 에서 확인과 차감을 한 덩어리로 실행한다 |
| `StockBuckets` | PostgreSQL 의 좌석 버킷. 비어 있는 줄 → 한 줄만 기다리기 → 여러 줄에 나눠 담기 순으로 시도한다 |
| `ItemPrices` | 단가. 파드마다 5초 기억한다 |
| `ExpirySweeper` | 1초마다 만료된 예약을 거둔다. **DB 에 이미 팔린 것으로 있으면 돌려놓지 않는다** |
| `SentinelSwitchGuard` | 0.1초마다 Redis 주 서버를 확인하고, 바뀌면 옛 서버와의 연결을 끊는다 |
| `StockWatchdog` | **prod 에서만 켜져 있다.** 30초마다, 그리고 Redis 주 서버가 바뀐 직후에 Redis 의 수를 DB 와 맞춘다. 주로 내리고, 올리는 것은 두 번 연속 확인한 뒤에만 한다 |
| `PaymentFailedConsumer` | 결제 실패 이벤트를 받아 좌석을 돌려놓는다 |

**고칠 때 지킬 것**

- DB 트랜잭션을 연 채 Redis 를 부르지 않는다. 연결을 쥔 채 기다리면 전체가 느려진다(TS-064).
- 버킷 여러 줄을 잠글 때는 번호 순서대로 잠근다. 순서가 섞이면 교착이 생긴다(TS-112).
- 예약 번호는 주문, 공연, 좌석에서 계산한다. 그래서 재시도해도 좌석을 하나만 잡는다.
- 재고를 다시 등록하면 버킷을 지우고 판매 수를 0으로 되돌린다. 파는 중에 하면 안 된다.

## 게이트웨이 — `edge-gateway`

**요청을 가장 먼저 받아 거를 것을 거른다.** 업무 규칙은 없다. 같은 파드 안에서 Nginx 가 앞에 선다.

```mermaid
flowchart LR
  N["Nginx<br/>TLS · IP 제한<br/>조회 1초 캐시"] --> T["입장 토큰 검사<br/>주문만"] --> R["요청 수 제한"] --> B["차단기 ·<br/>동시 요청 한도"] --> S["서비스"]
  T -->|"나쁨"| X["403"]
  R -->|"넘음"| Y["429"]
  B -->|"막힘"| Z["503"]
```

| 클래스 | 하는 일 |
|---|---|
| `AdmissionTokenFilter` | 주문 라우트로 가는 쓰기 요청의 서명, 만료, 공연 번호를 검사한다. 손님이 보낸 `X-Ticket-Id` 는 지우고 검사한 값으로 바꾼다 |
| `GatewayConfig` | 요청을 세는 기준, 차단기, 동시 요청 한도 |
| `FallbackController` | 뒤쪽을 부르지 못했을 때의 503 |
| `application.yml` | 어느 주소를 어느 서비스로 보낼지 |

**고칠 때 지킬 것**: 새 경로를 열면 인증이 필요한지 먼저 정한다. 지금은 주문 쓰기만 검사하고 나머지는 열려 있다. 동시 요청 한도에 걸린 것은 뒤쪽의 고장이 아니므로 차단기에 세지 않는다(TS-058).

## 대기열 — `queue-service`

**도착한 순서대로 줄을 세우고 공연마다 1초에 50명씩 들여보낸다.**

```mermaid
flowchart LR
  A["enter.lua<br/>도착 시각으로 줄에 넣기"] --> B["admit.lua<br/>1초마다 앞에서 50명"] --> C["입장 명단"] --> D["상태를 물으면<br/>토큰 발급"]
```

| 클래스 | 하는 일 |
|---|---|
| `QueueRepository` 와 `lua/` | 줄 서기, 순번, 입장 |
| `AdmissionScheduler` | 1초마다 입장시킨다. 파드가 여러 개여도 Lua 가 **한 파드만** 일하게 한다 |
| `QueueService` | 입장한 사람에게 토큰을 만들어 준다 |

- 시각은 Redis 의 시계를 쓴다. 파드마다 시계가 달라도 순서가 섞이지 않는다.
- `userId` 를 보내면 다시 들어와도 같은 번호를 받는다. 다만 누구인지 확인하지 않아 `userId` 를 바꾸면 또 설 수 있다.
- 매진돼도 줄은 계속 움직인다. 재고를 보지 않기 때문이다.

## 조회 — `catalog-search-service`

**DB 를 되도록 부르지 않는다.** 파드 안의 캐시, Redis, DB 순으로 찾는다.

```mermaid
flowchart LR
  R["조회"] --> L{"파드 안<br/>1초"} -->|"없음"| D{"Redis<br/>약 60초"} -->|"없음"| K["한 명만<br/>DB 조회"] --> P[("DB 복제본")]
  L -->|"있음"| O["응답"]
  D -->|"있음"| O
```

| 클래스 | 하는 일 |
|---|---|
| `CacheAside` | 위 순서 전체. 동시에 여러 요청이 와도 한 명만 DB 에 가고 나머지는 기다린다 |
| `XFetch` | 캐시가 끝나기 직전에 한 요청이 미리 새로 채운다 |
| `L1Cache` | 파드 안의 캐시. 항목 2,048개, 32 MiB 까지 |

- Redis 가 죽으면 DB 에서 바로 읽는다. 한꺼번에 몰리지 않게 동시 수를 제한하고, 넘으면 503 `CACHE_BUSY` 다.
- **가격을 DB 에서 바꿔도 화면에는 1분 남짓 늦게 보인다.** 주문은 재고 서비스의 단가로 검사하므로 그동안 422 가 날 수 있다.
- prod 에서는 새 버전이 카나리(일부 파드 먼저)로 나간다. 이 서비스만 그렇다.

## 장부 — `settlement-ledger-service`

**`order.paid` 를 받아 전표 하나를 적는다.** 차변 하나(받을 돈)와 대변 둘(표 매출 97%, 수수료 3%)이다.

| 클래스 | 하는 일 |
|---|---|
| `LedgerConsumer` | Kafka 에서 받는다 |
| `Journal` | 금액을 나눈다. 수수료를 먼저 반올림하고 **나머지를 매출로** 두어 합이 늘 맞는다 |
| `LedgerPostingService` | 처리 기록, 전표, `ledger.posted` 이벤트를 한 트랜잭션으로 저장한다 |
| `ReconciliationService` | 매일 새벽 3시 30분에 어제 치를 대조한다 |
| `PartitionMaintenance` | 매일 02시 5분에 앞으로 12개월 치 월별 표를 만들어 둔다 |

**대조가 잡지 못하는 것이 있다.** 장부 서비스가 받은 이벤트와 전표만 비교하므로, `order.paid` 자체가 오지 않으면 양쪽 다 없어서 "일치"로 나온다([알려진 한계](../../docs/known-limitations.md) 1번). 시험에서는 `verify-invariants.sh` 가 주문 DB 와 직접 비교한다.

## 감사 — `notification-audit-worker`

**모든 이벤트를 원문 그대로 남기고, 손님에게 보낼 알림을 기록한다.** 실제로 보내지는 않는다.

| 클래스 | 하는 일 |
|---|---|
| `AuditConsumer` | 본 토픽 5개와 재시도 토픽 3개를 읽는다 |
| `AuditService` | 이벤트 번호가 처음일 때만 저장한다. 저장과 알림 기록은 함께 성공하거나 함께 실패한다 |
| `NotificationSender` | 알림을 흉내 낸다. 시험할 때 일부러 실패시킬 수 있다 |

실제 문자를 붙이면 이 구조를 바꿔야 한다. 문자는 되돌릴 수 없으므로 저장 트랜잭션 안에서 보내면 안 된다.

## 공통 코드 — `common`

| 묶음 | 하는 일 |
|---|---|
| `outbox/` | 이벤트를 DB 에 저장하고 0.2초마다 Kafka 로 보낸다 |
| `idempotency/` | 이미 처리한 이벤트를 거른다. 같은 재료로 늘 같은 번호를 만든다 |
| `kafka/` | 재시도와 DLQ, 추적 번호 전달 |
| `security/AdmissionToken` | 입장 토큰을 만들고 검사한다. 대기열과 게이트웨이가 함께 쓴다 |
| `web/` | 오류를 같은 모양의 응답으로 바꾼다 |
| `trace/` | Outbox 를 지나도 추적 번호를 잇는다 |
| `warmup/` | 준비 완료 전에 스스로 요청을 보내 데운다 |

**여기를 고치면 서비스 7개를 모두 다시 빌드하고 시험한다.**

## 더 보기

호출 형식은 [API](./01-api.md), 이벤트는 [이벤트](./02-events.md), 표는 [데이터 구조](./03-data-model.md), 상태 변화는 [상태](./04-states.md)에 있다.
