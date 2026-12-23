# 1. API 사용 설명서

> 이 시스템을 호출하는 화면이나 스크립트를 만들 사람을 위한 글이다. 코드에서 옮겼다(주문 0.2.15, 게이트웨이 0.2.13 기준).

**표 한 장을 사려면 네 번 호출한다.** 줄을 서고, 차례를 확인하고, 주문하고, 결과를 조회한다.

```mermaid
sequenceDiagram
  participant C as 손님 화면
  participant G as 게이트웨이
  participant Q as 대기열
  participant O as 주문
  C->>G: POST /api/queue/evt-1001/enter
  G->>Q: 줄 세우기
  Q-->>C: ticketId, rank
  loop 입장할 때까지
    C->>G: GET /api/queue/evt-1001/status
    Q-->>C: rank, admitted
  end
  Q-->>C: admissionToken (5분 유효)
  C->>G: POST /api/orders (토큰 + 멱등키)
  G->>G: 토큰 검사
  G->>O: 전달
  O-->>C: 201 PAID
  C->>G: GET /api/orders/{orderId}
```

## 외부 API

prod 주소는 `https://192.168.67.33:30843` 이다. 자체 서명 인증서라 `curl -k` 로 부른다. **VM 이 켜져 있어야 한다**([켜는 법](../../HOWTOUSE.md)).

| 호출 | 하는 일 | 성공 | 인증 |
|---|---|---|---|
| `GET /api/catalog/events` | 공연 목록 | 200 | 없음 |
| `GET /api/catalog/events/{eventId}` | 공연 상세, 좌석 등급, 상품 | 200 | 없음 |
| `POST /api/queue/{eventId}/enter` | 줄 서기 | 200 | 없음 |
| `GET /api/queue/{eventId}/status?ticketId=` | 순번 확인, 입장 토큰 받기 | 200 | 없음 |
| `POST /api/orders` | 주문과 결제 | 201 | 입장 토큰 |
| `GET /api/orders/{orderId}` | 주문 조회 | 200 | **없음** |
| `GET /api/ledger/reconciliation?date=YYYY-MM-DD` | 하루치 장부 대조 | 200 | **없음** |

아래 두 조회에 인증이 없는 것은 알려진 문제다([남은 문제](../../docs/open-issues.md) 13번).

**본문을 보낼 때는 `Content-Type: application/json` 을 붙인다.** `curl -d` 는 이 헤더를 저절로 붙이지 않는다.

### 줄 서기

```http
POST /api/queue/evt-1001/enter
Content-Type: application/json

{"userId": "user-1"}
```

- 본문은 없어도 된다. `userId` 를 보내면 다시 들어와도 같은 번호를 받는다.
- 응답은 `{"ticketId": "…", "rank": 12}` 이다. `rank` 는 1부터 세고, 0 이면 이미 입장했다.
- 공연마다 1초에 50명씩 들어간다. 입장하면 상태 조회가 `admissionToken` 을 함께 준다. 토큰은 5분 뒤 만료되고, 입장 자격이 남아 있는 동안 상태를 다시 조회하면 새 토큰을 받는다.

### 주문하기

```http
POST /api/orders
Content-Type: application/json
X-Admission-Token: <상태 조회에서 받은 토큰>
Idempotency-Key: 7b0c0f0e-order-1

{"eventId": "evt-1001", "sku": "VIP", "quantity": 1, "amount": 220000, "currency": "KRW", "userId": "user-1"}
```

| 필드 | 규칙 |
|---|---|
| `eventId` · `sku` · `userId` | 영문, 숫자, `_`, `-` 로 1~64자 |
| `quantity` | 1~10 |
| `amount` | 필수. **단가 × 수량과 정확히 같아야 한다.** 다르면 422. 빼고 보내면 500 이 난다([남은 문제](../../docs/open-issues.md) 23번) |
| `currency` | 필드를 빼면 `KRW`. 다른 통화는 422, 빈 문자열이나 소문자는 400 |
| `Idempotency-Key` | 필수. 공백이 없는 출력 가능 ASCII 1~128자 |

성공하면 201 과 함께 이렇게 온다. **`orderId` 를 저장해 둔다.** 목록을 조회하는 API 가 없다.

```json
{"orderId": "…", "status": "PAID", "eventId": "evt-1001", "sku": "VIP", "quantity": 1, "amount": 220000}
```

**멱등키는 "구매 시도" 하나에 하나다.** 응답을 못 받아 다시 보낼 때는 같은 키를 쓰고, 새로 살 때는 새 키를 만든다. 같은 키로 다시 보내면 저장해 둔 결과가 오고 응답 헤더에 `Idempotent-Replay: true` 가 붙는다.

### 주문 조회

`GET /api/orders/{orderId}` 는 `orderId` `eventId` `sku` `quantity` `amount` `currency` `userId` `status` `failureReason` `createdAt` 을 준다. 없는 번호는 404 `ORDER_NOT_FOUND`, UUID 가 아니면 400 이다. 모르는 대기 번호로 상태를 조회하면 404 `TICKET_NOT_FOUND` 다.

## 응답 코드를 받으면 이렇게 한다

```mermaid
flowchart TB
  R{"주문 응답"}
  R -->|"201"| A["끝. 구매 완료"]
  R -->|"402"| B["끝. 표 없음<br/>청구됐다면 환불 처리"]
  R -->|"409 SOLD_OUT"| C["끝. 매진"]
  R -->|"409 REQUEST_IN_PROGRESS<br/>503 · 응답 없음"| D["같은 멱등키로<br/>잠시 뒤 다시"]
  R -->|"403"| E["상태를 다시 조회해<br/>새 토큰을 받는다"]
  R -->|"422"| F["본문을 고친다"]
  R -->|"429"| G["천천히 다시"]
  classDef ok fill:#d5f5e3,stroke:#1e8449,color:#1f2933
  classDef stop fill:#fadbd8,stroke:#c0392b,color:#1f2933
  classDef retry fill:#fdebd0,stroke:#b9770e,color:#1f2933
  class A ok
  class B,C stop
  class D,E,F,G retry
```

| HTTP | `code` | 뜻 | 다시 보내도 되나 |
|---|---|---|---|
| 400 | `IDEMPOTENCY_KEY_REQUIRED` | 멱등키가 없거나 형식이 틀림 | 키를 넣어서 |
| 402 | `PAYMENT_FAILED` | 결제 거절, 또는 결제 뒤 좌석을 확정하지 못해 환불. `reason` 에 이유가 있다 | 같은 키는 같은 답을 준다 |
| 403 | `ADMISSION_TOKEN_MISSING` · `ADMISSION_EXPIRED` · `ADMISSION_BAD_SIGNATURE` · `ADMISSION_MALFORMED` · `ADMISSION_EVENT_MISMATCH` · `ADMISSION_EVENT_BINDING` | 입장 토큰이 없음, 만료, 위조, 형식 오류, 다른 공연의 토큰, 본문에서 `eventId` 를 읽지 못함 | 새 토큰으로 |
| 409 | `SOLD_OUT` | 원하는 수량만큼 좌석이 없음 | 같은 키는 같은 답을 준다 |
| 409 | `REQUEST_IN_PROGRESS` | 같은 키의 앞 요청이 5초 넘게 처리 중. `Retry-After: 1` | 같은 키로 |
| 422 | `IDEMPOTENCY_KEY_REUSED` | 같은 키를 다른 본문에 썼다 | 새 키로 |
| 422 | `PRICE_MISMATCH` · `PRICE_NOT_SET` | 금액이 다름 · 단가가 등록되지 않음 | 금액을 고치면 같은 키를 쓸 수 있다 |
| 429 | (본문은 정해져 있지 않다) | 요청이 너무 잦음 | 잠시 뒤 |
| 503 | `INVENTORY_UNAVAILABLE` | 재고 서비스 장애. `Retry-After: 2` | 같은 키로 |
| 503 | `UPSTREAM_UNAVAILABLE` | 게이트웨이가 뒤쪽 서비스를 부르지 못함. `Retry-After: 5` | 같은 키로 |
| 503 | `DEPENDENCY_UNAVAILABLE` | DB 나 Redis 가 잠시 안 됨 | 같은 키로 |
| 500 | `INTERNAL_ERROR` | 예상하지 못한 오류 | 본문이 맞는지 본 뒤 같은 키로 |

`402` 의 `reason`:

| `reason` | 뜻 |
|---|---|
| `CARD_DECLINED_SIMULATED` | 모의 결제기가 거절했다. 돈은 나가지 않았다 |
| `INVENTORY_CAPACITY_EXCEEDED` | PostgreSQL 이 좌석 상한을 넘는 판매를 거절했다. 환불한다 |
| `RESERVATION_EXPIRED` · `RESERVATION_NOT_FOUND` · `RESERVATION_NOT_ACTIVE` | 좌석 예약이 만료됐거나 사라졌거나 이미 풀렸다. 환불한다 |
| `INVENTORY_CONFIRM_FAILED` | 좌석 확정의 성공을 확인하지 못했다. 환불한다 |
| `SOLD_OUT` · `PRICE_MISMATCH` · `PRICE_NOT_SET` | 앞선 시도가 결제한 뒤 끊겼고, 다시 보니 좌석이 없거나 가격이 바뀌었다. 환불한다 |
| `ORDER_ABANDONED` | 결제 도중 끊긴 뒤 손님이 돌아오지 않았다. 15분 뒤 자동 환불한다 |

**오류 본문의 모양은 세 가지다.**

| 응답 | 본문 |
|---|---|
| 주문의 409 · 422 · 503 `INVENTORY_UNAVAILABLE`, 게이트웨이의 403 · 503 | `code`, `message`. `SOLD_OUT` 은 `orderId` 도 있다 |
| 402 | `orderId`, `status`, `code`, `reason`. **`message` 가 없다** |
| 400 · 404 · 500 · `DEPENDENCY_UNAVAILABLE` | RFC 7807 형식(`type`, `title`, `status`, `detail`, `code`) |

필드 검증에서 걸린 400 에는 `code` 가 없을 수 있으므로 HTTP 상태를 먼저 본다.

## 요청 제한

```mermaid
flowchart LR
  A["요청"] --> N["Nginx<br/>IP 마다 초당 100<br/>순간 200 · 파드별"] --> S["게이트웨이<br/>경로마다 다름<br/>모든 파드가 합산"] --> B["서비스"]
```

| 경로 | 초당 | 순간 최대 | 세는 기준 |
|---|---|---|---|
| 조회 | 500 | 1,000 | IP |
| 대기열 | 50 | 100 | IP |
| 주문 | 20 | 40 | 주문은 입장 티켓, 조회는 IP |
| 장부 | 10 | 20 | IP |

## 내부 API

게이트웨이가 `/internal/` 로 가는 길을 열지 않아 바깥에서는 부를 수 없다.

| 호출 | 하는 일 |
|---|---|
| `POST /internal/inventory/reservations` | 좌석 예약. 새 예약 201, 이미 있던 예약 200, 부족 409, 재고 미등록 404, 금액 오류 422 |
| `POST /internal/inventory/reservations/{id}/confirm` | 확정 |
| `DELETE /internal/inventory/reservations/{id}` | 예약 해제. 확정된 좌석은 풀지 않는다 |
| `GET /internal/inventory/reservations/{id}` | 예약 상태 |
| `POST /internal/inventory/stock` | 재고와 단가 등록. 본문은 `eventId` `sku` `quantity` `unitPrice`. **판매 수를 초기화하므로 팔고 있는 공연에 쓰지 않는다** |
| `GET /internal/inventory/stock/{eventId}/{sku}` | Redis 에 남은 수 |
| `POST /internal/inventory/stock/{eventId}/{sku}/rebuild` | Redis 의 수를 DB 기준으로 다시 계산. 기본은 내리기만 한다 |
| `POST /internal/ledger/reconcile?date=` | 장부 대조를 실행하고 결과를 저장 |

**새 공연은 재고와 단가를 등록해야 주문할 수 있다.** 단가가 없으면 422 `PRICE_NOT_SET`, 재고가 없으면 503 `INVENTORY_UNAVAILABLE` 이 온다. 이 503 은 다시 보내도 풀리지 않는다.

## 근거

`OrderController` · `OrderService` · `OrderRequest` · `QueueController` · `CatalogController` · `InventoryController` · `LedgerController` · `AdmissionTokenFilter` · `FallbackController` · `GlobalExceptionHandler`, `edge-gateway` 의 `application.yml`, [`nginx.conf`](../../infra/k8s/base/edge-gateway/nginx.conf). 계약은 [`platform-contract.md`](../../docs/platform-contract.md) §6 이다.
