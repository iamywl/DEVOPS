> ⚠️ **폐기된 스냅샷 (2026-12-04 체크아웃 기준).** 이 문서는 현재 `main` 과 맞지 않는다. 기록 보존용이며 사실 근거로 쓰지 않는다. 경위: [`../README.md`](../README.md)

# 서비스 동작 메커니즘

이 문서는 `services/`의 **실제 코드**가 무엇을 하는지 설명한다. 계획(`DEVELOPMENT_PLAN.md`)이나 계약(`docs/platform-contract.md`)과 다른 점은 `계획과 다름`으로 표시한다.

> **검증 상태**: `./gradlew build` 단위테스트 35/35 통과(Linux)만 실측이다(`PROGRESS.md:14`). Testcontainers 통합테스트, `docker build`, `trivy`, 모든 성능 수치는 **미실행·미측정**이다. 이 문서의 동작 설명과 약점은 코드를 읽고 분석한 것이며 실행으로 재현하지 않았다.

## 0. 읽는 법

인용 `파일명:줄`의 실제 위치는 아래 표와 같다. `SVC` = `services`, `J` = `src/main/java/com/devops/ticketing`, `R` = `src/main/resources`. 확장자를 생략한 접두는 `.java` 파일이다.

| 인용 접두 | 위치 |
|---|---|
| `AdmissionToken`, `OutboxRelay`, `OutboxRepository`, `RetryDlqSupport`, `PlatformKafkaAutoConfiguration`, `EventEnvelope`, `IdempotentConsumer`, `Traceparents` | `SVC/common/J/common/{security,outbox,kafka,event,idempotency,trace}/` |
| `platform-common.yml` | `SVC/common/R/` |
| `AdmissionTokenFilter`, `GatewayConfig`, `gateway/application.yml` | `SVC/edge-gateway/` (`J/gateway/`, `R/`) |
| `compose-nginx.conf` / `k8s-nginx.conf` | `SVC/edge-gateway/nginx/nginx.conf` / `infra/k8s/base/edge-gateway/nginx.conf` |
| `Queue*`, `AdmissionScheduler`, `enter.lua`, `admit.lua`, `queue/application.yml` | `SVC/queue-service/` (`J/queue/`, `R/`, `R/lua/`) |
| `CacheAside`, `XFetch`, `Catalog*`, `catalog/DataSourceConfig`, `catalog/application.yml` | `SVC/catalog-search-service/` (`J/catalog/`, `J/catalog/cache/`) |
| `ReservationService`, `InventoryRedis`, `ExpirySweeper`, `PaymentFailedConsumer`, `InventoryController`, `*.lua`(재고) | `SVC/inventory-lock-service/` (`J/inventory/`, `R/lua/`) |
| `OrderService`, `IdempotencyStore`, `InventoryClient`, `ResilienceConfig`, `MockPaymentGateway`, `OrderRequest`, `order/*` | `SVC/order-payment-service/` (`J/order/`, `R/`) |
| `Journal`, `LedgerPostingService`, `ReconciliationService`, `PartitionMaintenance`, `ledger/V1.sql` | `SVC/settlement-ledger-service/` (`J/ledger/`, `R/db/migration/V1__ledger_schema.sql`) |
| `AuditConsumer`, `AuditService`, `NotificationSender` | `SVC/notification-audit-worker/J/audit/` |

---

## 1. 전체 요청 흐름

```mermaid
sequenceDiagram
    autonumber
    actor U as 사용자
    participant GW as edge-gateway (Nginx + SCG)
    participant C as catalog-search
    participant Q as queue
    participant O as order-payment
    participant I as inventory-lock
    participant K as Kafka
    participant L as settlement-ledger
    participant A as notification-audit

    U->>GW: GET /api/catalog/events/{id}
    GW->>C: 라우팅
    C-->>U: Redis 캐시 또는 Read DB
    U->>GW: POST /api/queue/{e}/enter
    GW->>Q: 라우팅
    Q-->>U: ticketId, rank
    loop admitted 가 될 때까지 폴링
        U->>GW: GET /api/queue/{e}/status?ticketId=
        GW->>Q: 라우팅
        Q-->>U: rank 또는 admissionToken
    end
    U->>GW: POST /api/orders (Idempotency-Key, X-Admission-Token)
    GW->>GW: HMAC, 만료, eventId 검증
    GW->>O: 통과 (X-Ticket-Id 추가)
    O->>O: 멱등 키 선점
    O->>I: reserve (REST)
    I-->>O: reservationId (또는 409)
    O->>O: 모의 결제
    O->>I: confirm (결제 성공 시)
    O->>O: 단일 TX: order + payment + outbox + 멱등 완료
    O-->>U: 201 / 402 / 409
    O--)K: outbox relay: order.created + order.paid 또는 payment.failed
    alt order.paid
        K--)L: 복식부기 기록
        L--)K: ledger.posted (outbox)
    else payment.failed
        K--)I: 예약 해제 (보상)
        I--)K: inventory.released (outbox)
    end
    K--)A: 5개 토픽 감사 기록, 알림(시뮬레이션)
```

핵심: 사용자 요청 경로는 REST 동기 호출이고(order → inventory), 그 뒤의 원장·알림·보상은 Kafka 비동기다.

`계획과 다름`
- 계획 도해는 Gateway가 재고를 선점한 뒤 주문을 만든다. 실제로는 order-payment가 inventory를 호출한다(`OrderService.java:103`).
- 계획의 Keycloak OIDC JWT 인증은 게이트웨이에 없다. 검사하는 것은 대기열 입장 토큰뿐이다(`AdmissionTokenFilter.java:59`). 입장 토큰도 JWT가 아닌 자체 HMAC 형식이다(`AdmissionToken.java:15`).

---

## 2. edge-gateway

```mermaid
flowchart LR
    U[Client] --> N["Nginx<br/>8443 TLS / 8080"]
    N --> F["AdmissionTokenFilter<br/>order=-100"]
    F -->|"POST /api/orders 검증 실패"| X[403]
    F --> R["RequestRateLimiter<br/>Redis token bucket"]
    R -->|초과| T[429]
    R --> CB["CircuitBreaker + TimeLimiter"]
    CB -->|"예외, timeout, 502/504, open"| FB["/fallback/{service}<br/>503 + Retry-After 5"]
    CB --> S[백엔드 서비스]
```

### 2.1 Nginx

TLS를 종료하고 SCG(8081)로 넘긴다(`compose-nginx.conf:79`). compose와 k8s의 설정 파일이 **서로 다르다**.

| 항목 | compose | k8s |
|---|---|---|
| `X-Forwarded-For` | `$remote_addr`로 덮어쓴다(`compose-nginx.conf:45`) | `$proxy_add_x_forwarded_for`로 덧붙인다(`k8s-nginx.conf:66`) |
| Nginx 자체 rate limit | 없음 | IP당 100r/s, burst 200(`k8s-nginx.conf:33`) |

### 2.2 입장 토큰 검증

토큰 형식은 `base64url(payload) + "." + base64url(HMAC-SHA256(secret, base64url(payload)))`, payload는 `eventId, ticketId, exp`다(`AdmissionToken.java:15`).

```mermaid
flowchart TD
    A{"POST 이고 path 가<br/>/api/orders 또는 /api/orders/ ?"} -->|아니오| P["X-Ticket-Id 헤더 제거 후 통과"]
    A -->|예| B{X-Admission-Token 있음?}
    B -->|없음| E[403]
    B --> C["요청 본문 캐시 후 eventId 추출"]
    C -->|없음 / JSON 오류| E
    C --> D["점 1개 형식 확인 → base64 decode"]
    D --> S{"서명 일치?<br/>MessageDigest.isEqual"}
    S -->|아니오| E
    S --> X{"만료 전 그리고<br/>eventId 일치?"}
    X -->|아니오| E
    X -->|예| F["X-Ticket-Id = ticketId 덮어쓰기"]
```

- 서명을 먼저 검증하고 그 다음에 payload를 파싱한다. 비교는 constant-time이다(`AdmissionToken.java:66`).
- 보호 대상 판정은 경로 문자열 정확 일치다(`AdmissionTokenFilter.java:59`).
- `X-Ticket-Id`는 게이트웨이가 만들지만 order-payment는 읽지 않는다(`OrderController.java:32`).
- 토큰 검증은 게이트웨이에만 있다. order-payment에 직접 접근하면 토큰 없이 주문할 수 있다.

### 2.3 Rate limit, Circuit breaker

키는 입장 토큰이 검증된 요청이면 `ratelimit:ticket:{ticketId}`, 아니면 `ratelimit:ip:{XFF 첫 값}`이다(`GatewayConfig.java:19`).

| route | replenishRate / burst | TimeLimiter |
|---|---|---|
| catalog | 500 / 1000 | 5s |
| queue | 50 / 100 | 5s |
| orders | 20 / 40 | 20s |
| ledger | 10 / 20 | 5s |

근거: `gateway/application.yml:20-78` 이하 route 정의, `GatewayConfig.java:49`. 이 값들은 설정값이며 처리량 실측이 아니다.

Circuit breaker: 최근 30회 중 최소 15회 이상에서 실패율 50% 또는 3초 초과 호출 80%면 10초간 open, half-open에서 5회 시험한다(`GatewayConfig.java:40-47`). 상태 코드로 실패 처리하는 것은 502, 504뿐이라 백엔드의 500, 503은 실패로 세지 않는다(`gateway/application.yml:35`). fallback은 503과 `Retry-After: 5`를 돌려준다(`FallbackController.java:15`).

---

## 3. queue-service

Redis 키:

| 키 | 타입 | 내용 |
|---|---|---|
| `queue:{e}` | ZSET | score = Redis `TIME` 마이크로초, member = ticketId |
| `queue:{e}:users` | HASH | userId → ticketId (TTL 없음) |
| `queue:{e}:admitted` | SET | 입장 허용된 ticketId |
| `queue:{e}:admit-tick` | STRING | 이번 tick 선점 표시 |
| `queue:active-events` | SET | 대기자가 있는 eventId |

```mermaid
sequenceDiagram
    autonumber
    actor U as 사용자
    participant Q as queue-service
    participant R as Redis
    participant S as AdmissionScheduler (모든 replica)

    U->>Q: POST enter (userId 선택)
    Q->>R: enter.lua
    Note over R: userId 있으면 기존 ticketId 재사용<br/>이미 admitted 면 rank 0<br/>아니면 ZADD NX, SADD active-events
    R-->>U: ticketId, rank
    loop 1000ms 마다
        S->>R: admit.lua
        Note over R: SET admit-tick NX PX 900 성공한 인스턴스만<br/>ZPOPMIN N → SADD admitted
    end
    U->>Q: GET status?ticketId=
    Q->>R: SISMEMBER admitted
    alt admitted
        Q-->>U: admissionToken (TTL 5분, 호출마다 새로 발급)
    else 대기 중
        Q->>R: ZRANK
        Q-->>U: rank (모르는 ticket 이면 404)
    end
```

단계별 설명:

1. **enter**: 순번 기준 시각을 애플리케이션이 아닌 Redis `TIME`으로 만들어 인스턴스 간 시계 차이를 없앤다(`enter.lua:19`). `ZADD NX`라 같은 ticket의 순번은 바뀌지 않는다(`enter.lua:21`).
2. **tick**: 초당 입장 수는 `QUEUE_ADMISSION_RATE`(기본 50)이고 tick당 `rate × interval`명이다(`QueueProperties.java:18`, `queue/application.yml:29`).
3. **replica 경합**: `SET NX PX`를 잡은 한 곳만 입장시킨다(`admit.lua:5`). PX는 interval의 90%다(`QueueRepository.java:70`). 따라서 여러 replica의 tick이 어긋나 있으면 최대 약 1/0.9배(약 11%)까지 설정값보다 빨라질 수 있다(코드 분석).
4. **토큰**: admitted 상태에서 status를 부를 때마다 발급한다(`QueueService.java:32`). admitted SET의 TTL 6시간은 입장이 발생할 때마다 갱신된다(`admit.lua:14`, `AdmissionScheduler.java:39`).

`계획과 다름`: 계획의 "입장 허용률 동적 제어"는 없다. 설정값을 바꾸려면 재기동해야 한다(`queue/application.yml:29`).

---

## 4. catalog-search-service

### 4.1 읽기/쓰기 DataSource 분리

```mermaid
flowchart LR
    CR[CatalogRepository] -->|readJdbc| RP["catalog-read 풀 (max 20, read-only)"] --> RO[("pg-main-ro")]
    FW[Flyway / 시드] --> WP["catalog-write 풀 (max 3)"] --> RW[("pg-main-rw")]
```

"CQRS"는 여기서 **DataSource 분리**를 뜻한다. 조회는 전부 read 풀로 간다(`CatalogRepository.java:15`, `catalog/DataSourceConfig.java:14`, `catalog/application.yml:40`). compose에서는 두 풀이 같은 DB를 가리키고, k8s에서는 `pg-main-rw`/`pg-main-ro`로 나뉜다.

### 4.2 Cache-Aside + XFetch + mutex

```mermaid
flowchart TD
    G["get(key)"] --> R{Redis 읽기}
    R -->|Redis 예외| BL["Semaphore 10 안에서 DB 직접 조회<br/>초과분은 503 CACHE_BUSY"]
    R -->|hit| X{XFetch: 미리 갱신?}
    X -->|아니오| H[캐시 값 반환]
    X -->|예| L1{lock 획득?}
    L1 -->|아니오| ST[기존 값 반환]
    L1 -->|예| RF["DB 조회 → 저장"]
    R -->|miss| L2{"SET lock:key NX PX 5s"}
    L2 -->|성공| DC["다시 읽기 → 없으면 DB 조회 → 저장"]
    L2 -->|실패| W["20ms 간격, 최대 1s 캐시 폴링"]
    W -->|채워짐| H
    W -->|timeout| BL
```

- **XFetch**: `now - delta × beta × ln(rand) >= expiry`이면 만료 전에 갱신한다(`XFetch.java:21`). `delta`는 직전 DB 조회 시간이다. 만료가 가까울수록, 조회가 비쌀수록 누군가 먼저 갱신할 확률이 커진다. 모두가 동시에 miss를 맞는 상황(cache stampede)을 피하는 장치다.
- **저장 형식**: `{e: 논리 만료시각, d: 조회 ms, n: null 여부, v: 값}`. TTL은 60s ± 10% jitter, 없는 데이터는 30s 동안 negative cache(`CacheAside.java:130`, `catalog/application.yml:51`).
- **unlock**: 자신이 넣은 token일 때만 `DEL`하는 Lua다(`CacheAside.java:36`).
- **무효화 없음**: 갱신은 TTL 만료뿐이다. DB를 바꿔도 최대 TTL 동안 옛 값이 보인다.
- early refresh 중 DB 조회가 실패하면 기존 값이 있어도 예외가 전파된다(`CacheAside.java:84`).

`계획과 다름`: 계약에 없는 목록 캐시 키 `catalog:events`도 쓴다(`CatalogController.java:33`). 카탈로그의 `capacity`는 inventory 재고와 연결되어 있지 않다. 재고는 `/internal/inventory/stock`으로 따로 적재해야 한다(`InventoryController.java:69`).

---

## 5. inventory-lock-service

### 5.1 Lua가 원자적인 이유

Redis는 명령을 단일 스레드로 실행하고, Lua script 하나가 도는 동안 다른 명령이 끼어들지 못한다. "재고 확인 → 차감"을 두 번의 왕복으로 하면 둘 다 같은 잔여 수량을 읽고 둘 다 차감할 수 있다. script 안에서 하면 그 틈이 없다. 단, 원자성은 **Redis 내부**에만 해당하고 PostgreSQL까지 묶지 못하며, 장애 시 rollback도 없다.

### 5.2 키와 상태

| 키 | 타입 | 내용 |
|---|---|---|
| `stock:{e}:{sku}` | STRING(int) | 남은 재고 |
| `resv:{id}` | HASH, TTL 360s (확정 후 24h) | status, qty, expiresAt, member, stockKey |
| `resv:expiry` | ZSET | member=`id\|stockKey\|qty`, score=만료 ms (계약에 없는 키) |
| `lock:resv:{id}` | Redisson lock | confirm/release 직렬화 |

```mermaid
stateDiagram-v2
    [*] --> RESERVED : reserve.lua (DECRBY)
    RESERVED --> CONFIRMED : confirm.lua (ZREM 성공)
    RESERVED --> RELEASED : release.lua (ZREM 성공, INCRBY)
    RESERVED --> EXPIRED : sweep.lua (ZREM 성공, INCRBY)
    CONFIRMED --> [*]
    RELEASED --> [*]
    EXPIRED --> [*]
```

세 전이는 모두 `ZREM`이 1을 돌려준 호출자만 수행한다. 그래서 confirm, release, sweep이 동시에 와도 승자는 하나이고 재고는 두 번 복구되지 않는다(`confirm.lua:11`, `release.lua:5`, `sweep.lua:9`).

### 5.3 reserve

```mermaid
flowchart TD
    A["id = UUIDv3(orderId, eventId, sku)"] --> B{resv:id 존재?}
    B -->|"RESERVED / CONFIRMED"| C["code 2: 멱등 재생 (200)"]
    B -->|"RELEASED / EXPIRED"| D["code -2: 409"]
    B -->|없음| E{stock 키 있음?}
    E -->|없음| F["code -1: 404"]
    E --> G{"stock >= qty ?"}
    G -->|아니오| H["code 0: 409 INSUFFICIENT_STOCK"]
    G -->|예| I["DECRBY + HSET + EXPIRE + ZADD<br/>code 1: 201"]
```

근거: `reserve.lua:7-26`, `ReservationService.java:55`. 예약 ID에 quantity는 들어가지 않는다.

### 5.4 Redisson은 어디에 쓰는가

`reserve`에는 **쓰지 않는다**. confirm과 release만 `lock:resv:{id}`를 잡는다(`ReservationService.java:117`). 이 둘은 Redis 상태와 PostgreSQL 행을 함께 바꾸는데 Lua가 PostgreSQL까지 감쌀 수 없기 때문이다. lock은 예약 단위라 다른 주문을 막지 않는다. 대기 최대 2s, lease는 watchdog이 연장한다.

`계획과 다름`: 계획은 "Lua + Redisson 분산 락"으로 재고를 차감한다고 읽히지만, 차감 경로는 Lua 단독이다(`ReservationService.java:17`).

```mermaid
sequenceDiagram
    participant S as ReservationService
    participant R as Redis
    participant DB as inventory DB
    S->>R: lock:resv:id
    S->>DB: BEGIN, INSERT reservation CONFIRMED, sold_quantity 증가
    S->>R: confirm.lua
    alt 1 또는 2
        S->>DB: COMMIT
    else 거절
        S->>DB: ROLLBACK (409)
    end
    S->>R: unlock
```

근거: `ReservationService.java:73`. Redis가 CONFIRMED로 바뀐 뒤 DB COMMIT이 실패하면 두 저장소가 어긋난다. 같은 confirm을 재시도하면 code 2로 DB가 채워진다.

### 5.5 TTL 회수와 보상

- **ExpirySweeper**: 1초마다(이전 실행 종료 기준) 만료된 member를 최대 200개씩 회수한다(`ExpirySweeper.java:29`, `sweep.lua:6`). 예약 TTL 기본 300s. member 자체에 stockKey와 qty가 있어 HASH가 먼저 사라져도 복구할 수 있다.
- **보상 consumer**: `payment.failed`를 받아 한 DB TX 안에서 `processed_events` 기록 → release → `inventory.released` outbox 저장을 한다(`PaymentFailedConsumer.java:55`). release 결과가 NOOP이어도 이벤트는 발행한다(`outcome` 필드).

---

## 6. order-payment-service

### 6.1 Idempotency-Key

```mermaid
flowchart TD
    A["INSERT idempotency_keys IN_PROGRESS<br/>ON CONFLICT DO NOTHING"] -->|1행| ACQ[ACQUIRED: 실행]
    A -->|0행| B{request_hash 같음?}
    B -->|다름| M[422]
    B -->|같음| C{status}
    C -->|COMPLETED| RP["저장된 응답 재생<br/>Idempotent-Replay: true"]
    C -->|IN_PROGRESS| D{"locked_at 이 60s 이상 지남?"}
    D -->|"예 (CAS UPDATE 성공)"| ACQ
    D -->|아니오| W["50ms 폴링, 최대 5s → 409 + Retry-After 1"]
```

- PRIMARY KEY가 동시 요청의 심판이다(`IdempotencyStore.java:31`, `order/V1.sql:30`).
- hash는 `eventId|sku|quantity|amount|currency|userId`의 SHA-256이라 JSON 공백·필드 순서, `10`과 `10.00` 차이는 무시한다(`OrderRequest.java:29`).
- `orderId = UUIDv3("order|" + key)`. 같은 키로 다시 실행해도 같은 orderId가 나와 예약·결제가 중복되지 않는다(`OrderService.java:67`).
- 일시 오류(503, 예기치 못한 예외)면 키를 삭제해 재시도를 허용한다(`OrderService.java:138`). 완료된 키는 24h 후 매시 정리한다(`IdempotencyStore.java:72`).

### 6.2 실행 순서와 주문 상태

```mermaid
flowchart TD
    A[reserve] -->|409| SO["SOLD_OUT 저장, 409"]
    A -->|"장애"| U["키 삭제, 503"]
    A --> P["payments INITIATED (autocommit)"]
    P --> C[charge: 모의 결제]
    C -->|거절| F["PAYMENT_FAILED, 402"]
    C -->|승인| CF[inventory.confirm]
    CF -->|"404/409 또는 장애"| RF["refund 후 PAYMENT_FAILED, 402"]
    CF -->|성공| OK["PAID, 201"]
    F --> TX["finish(): 단일 TX"]
    RF --> TX
    OK --> TX
    SO --> TX
```

```mermaid
stateDiagram-v2
    state "payments" as P {
        [*] --> INITIATED
        INITIATED --> SUCCEEDED
        INITIATED --> FAILED
    }
    state "orders (finish 에서 한 번만 INSERT)" as O {
        [*] --> PAID
        [*] --> PAYMENT_FAILED
        [*] --> SOLD_OUT
    }
```

orders에는 PENDING 같은 중간 상태가 없다(`order/V1.sql:9`). 스키마에 있는 `REFUNDED`는 코드에서 쓰지 않고 refund 경로도 `FAILED`로 기록한다(`order/V1.sql:22`, `OrderService.java:160`). 근거: `OrderService.java:98`.

### 6.3 Transactional Outbox

DB 저장과 Kafka 발행은 하나의 트랜잭션이 될 수 없다. 그래서 이벤트를 **같은 DB의 outbox 테이블에 함께 COMMIT**하고, relay가 나중에 발행한다.

```mermaid
sequenceDiagram
    participant O as OrderService
    participant DB as orders DB
    participant R as OutboxRelay (200ms)
    participant K as Kafka
    O->>DB: TX: orders + payments + outbox 2행 + 키 COMPLETED
    R->>DB: SELECT sent_at IS NULL ORDER BY id LIMIT 100 FOR UPDATE SKIP LOCKED
    R->>K: send (key=orderId, acks=all, idempotence)
    K-->>R: ack (순서대로 대기, 건당 최대 10s)
    R->>DB: ack 받은 앞부분만 sent_at = now(), COMMIT
```

- 발행은 **at-least-once**다. ack 후 COMMIT 전에 죽으면 다시 보낸다. consumer가 `eventId`로 거른다(`OutboxRelay.java:21`).
- eventId는 `UUIDv3(topic|orderId)`로 결정적이다(`OrderService.java:197`). outbox의 UNIQUE가 중복 저장을 막는다.
- 첫 실패에서 멈춰 배치 안의 순서를 지킨다(`OutboxRelay.java:106`). 여러 replica가 `SKIP LOCKED`로 다른 배치를 동시에 보내므로 배치 **사이**의 순서는 보장되지 않는다(코드 분석).
- `sent_at`이 찍힌 행을 지우는 코드는 없다.
- 같은 relay를 inventory, ledger도 `platform.outbox.enabled=true`로 쓴다(`OutboxAutoConfiguration.java:22`).

### 6.4 Saga와 Resilience4j

중앙 coordinator 없이 order-payment가 순서를 진행하고, 보상은 이벤트로 한다. 직접 `DELETE /reservations` 를 호출하지 않는다.

```mermaid
flowchart LR
    F["결제 거절 / confirm 실패"] --> E["outbox: payment.failed"] --> K{{Kafka}} --> I["inventory: release<br/>(RESERVED 일 때만 복구)"] --> R["inventory.released"]
```

| 설정 | 값 | 근거 |
|---|---|---|
| connect / read timeout | 500ms / 2s | `order/application.yml:42` |
| Retry | 최대 3회, 100ms 간격 | `ResilienceConfig.java:40` |
| CircuitBreaker | count 20, 최소 10, 실패율 50%, open 10s | `ResilienceConfig.java:26` |
| breaker 제외 | SoldOut, HoldLost | `ResilienceConfig.java:31` |

Retry가 바깥, CircuitBreaker가 안쪽이라 시도 한 번마다 breaker에 기록된다(`InventoryClient.java:72`). reserve의 404(재고 미적재)는 장애로 분류되어 재시도 후 503이 된다(`InventoryClient.java:57`).

### 6.5 MockPaymentGateway

**실제 PG 연동이 없다.** 설정 확률로 거절하고 기본 지연 50ms + jitter 20ms, orderId별 결과를 **JVM 메모리**에 저장해 멱등을 흉내낸다(`MockPaymentGateway.java:23`). 재기동하거나 다른 replica로 가면 기록이 없다. `refund`는 아무 일도 하지 않는다(`MockPaymentGateway.java:45`).

---

## 7. settlement-ledger-service

### 7.1 복식부기

한 거래를 차변(D)과 대변(C)에 같은 합계로 기록한다. 수수료율 기본 3%.

```mermaid
flowchart LR
    A["order.paid 금액 A"] --> D["D 1100 PG 미수금 A"]
    A --> C1["C 4000 티켓 매출 A - fee"]
    A --> C2["C 4100 수수료 매출 fee = round(A×r, 2, HALF_UP)"]
```

매출을 `A - fee`로 계산하므로 반올림이 있어도 차변=대변이 정확히 맞는다(`Journal.java:27`).

### 7.2 기록 트랜잭션과 불변식

```mermaid
sequenceDiagram
    participant K as Kafka
    participant L as LedgerPostingService
    participant DB as ledger DB
    K->>L: order.paid
    L->>DB: ensure_ledger_partition(date) (TX 밖)
    L->>DB: BEGIN, processed_events INSERT (중복이면 종료)
    L->>DB: order_paid_projection, journal_entry, ledger_posting 3행, outbox(ledger.posted)
    L->>DB: COMMIT (deferred trigger 가 균형 검사)
```

| 불변식 | 강제 위치 |
|---|---|
| D = C = total, 2행 이상 | 애플리케이션(`Journal.java:54`) + COMMIT 시 DB trigger(`ledger/V1.sql:85`) |
| 주문당 journal 1개 | `order_id UNIQUE`(`ledger/V1.sql:18`) |
| 이벤트 1회 처리 | `processed_events` PK + `event_id UNIQUE`(`LedgerPostingService.java:70`) |
| 수정·삭제 금지 | `BEFORE UPDATE OR DELETE` trigger(`ledger/V1.sql:99`) |

한계: 균형 검사는 `journal_entry` INSERT 때만 돈다. 이미 COMMIT된 journal에 posting을 **추가 INSERT**하면 DB가 막지 않는다(`ledger/V1.sql:86`). row trigger는 `TRUNCATE`도 막지 않는다(코드 분석).

`entry_date`는 `paidAt`을 `Asia/Seoul`로 바꾼 날짜다(`LedgerPostingService.java:65`).

### 7.3 월별 Range 파티셔닝

```mermaid
flowchart TD
    P["ledger_posting<br/>PARTITION BY RANGE(posting_date)"] --> M1[ledger_posting_202612]
    P --> M2[ledger_posting_202701]
    P --> M3[...]
    V2["Flyway V2: 전월 ~ +12개월"] --> P
    PM["PartitionMaintenance<br/>기동 시 + 매일 02:05, +12개월"] --> P
    CS["기록 직전 ensurePartition"] --> P
```

`ensure_ledger_partition()`은 `to_regclass` 확인 → advisory lock → 재확인 → 생성 순서라 동시에 불러도 안전하다(`ledger/V1.sql:44`, `PartitionMaintenance.java:26`). 오래된 파티션을 분리·보관하는 코드는 없다. PostgreSQL은 파티션 키를 PK에 포함해야 해서 PK가 `(id, posting_date)`다.

### 7.4 대사(Reconciliation)

```mermaid
flowchart LR
    PR[("order_paid_projection")] --> F["FULL OUTER JOIN<br/>(날짜 기준)"]
    LP[("ledger_posting")] --> F
    F --> T["ORDER_WITHOUT_JOURNAL<br/>JOURNAL_WITHOUT_ORDER<br/>AMOUNT_MISMATCH<br/>UNBALANCED_ENTRY"]
    T --> API["GET /api/ledger/reconciliation → read replica"]
    T --> BATCH["POST /internal/... 와 03:30 배치 → primary, reconciliation_run 저장"]
```

근거: `ReconciliationService.java:33`, `ReconciliationService.java:83`. 배치는 분산 lock이 없어 replica마다 실행 기록이 생긴다.

`계획과 다름`: 계획은 "주문-결제-원장" 대사다. 실제는 ledger DB 안의 projection과 posting만 비교한다. 둘은 **같은 consumer가 같은 TX에서** 쓰므로(`LedgerPostingService.java:72`), `order.paid`가 유실되거나 DLQ에 쌓여도 대사는 `consistent=true`를 낼 수 있다.

---

## 8. notification-audit-worker 와 공통 Kafka

### 8.1 이벤트 envelope

```json
{"eventId":"UUID","eventType":"OrderPaid","occurredAt":"ISO-8601",
 "aggregateId":"orderId","traceparent":"00-...","payload":{}}
```

근거: `EventEnvelope.java:16`. `eventId`, `eventType`이 없거나 JSON이 깨지면 `IllegalArgumentException`이다(`EventEnvelope.java:47`).

### 8.2 멱등 consumer

```mermaid
flowchart TD
    M[메시지] --> T["@Transactional 시작"]
    T --> I{"INSERT audit_log<br/>ON CONFLICT(event_id) DO NOTHING"}
    I -->|0행| DUP[중복: 종료]
    I -->|1행| N{"order.paid / payment.failed ?"}
    N -->|예| S["알림 전송(시뮬레이션) + notification_log"]
    N -->|아니오| C[COMMIT]
    S --> C
    S -->|전송 예외| RB["전체 ROLLBACK → 재시도"]
```

근거: `AuditService.java:34`. 감사 worker는 `audit_log.event_id UNIQUE`를, inventory/ledger는 `processed_events(event_id, consumer)`를 쓴다(`IdempotentConsumer.java:23`). 알림 전송이 COMMIT 전에 일어나므로 COMMIT이 실패하면 실제 연동 시 중복 발송이 가능하다. 지금 전송은 로그 한 줄이다(`NotificationSender.java:10`).

### 8.3 Retry → DLQ

```mermaid
flowchart LR
    M["order.paid / payment.failed / ledger.posted"] -->|"3회 시도, 500ms"| RT["*.retry"]
    RT -->|"5s 지연 후 3회 시도, 2s"| D["*.dlq"]
    O["order.created / inventory.released<br/>(dlq-only 설정 시)"] -->|3회 실패| D2["*.dlq"]
    X["대상 토픽 없음"] --> DR["로그 + kafka.consumer.dropped 증가 후 건너뜀"]
```

- 라우팅 규칙: `RetryDlqSupport.java:29`. 횟수·간격 기본값: `PlatformKafkaAutoConfiguration.java:40`.
- 형식 오류(`IllegalArgumentException`)는 제자리 재시도 없이 바로 다음 토픽으로 간다. main 토픽이면 DLQ가 아니라 `.retry`를 먼저 거친다(`RetryDlqSupport.java:59`).
- retry 지연은 consumer 스레드의 `Thread.sleep`이다(최대 30s)(`PlatformKafkaAutoConfiguration.java:71`).
- `KAFKA_DLQ_ONLY_TOPICS`는 compose와 k8s에서 설정한다. 비어 있으면 두 토픽의 실패 건은 버려진다(`docker-compose.local.yml:280`).
- DLQ를 재처리하는 도구는 없다.

### 8.4 traceparent 전파

```mermaid
flowchart LR
    REQ["주문 요청 span"] -->|"Traceparents.current()"| OB["outbox.traceparent / envelope"]
    OB -->|"헤더 x-origin-traceparent (읽는 코드 없음)"| K{{Kafka}}
    POLL["relay 의 scheduled span"] -->|"표준 traceparent 헤더(observation)"| K
    K --> CS["consumer span: relay 쪽에 연결"]
    OB -.->|"trace_id 컬럼으로만 사용"| AL[(audit_log)]
```

근거: `Traceparents.java:10`, `OutboxRelay.java:93`, `platform-common.yml:35`, `AuditService.java:39`.

`계획과 다름`: "Gateway → ... → Ledger 100% Trace 연결" 목표(미측정)는 현재 코드로는 outbox 구간에서 끊길 가능성이 높다. 또 tracing을 끄고 javaagent만 붙이는 구성에서는 envelope의 traceparent가 비어 있을 수 있다(`platform-common.yml:63`). 둘 다 실행 확인 전이다.

---

## 9. 테스트 목록

단위테스트 35개는 통과가 기록돼 있다. **IT(Testcontainers) 23개는 작성만 되었고 실행 기록이 없다.** 아래 "증명하려는 것"은 테스트의 의도이며, IT는 아직 증명되지 않았다.

| 모듈 | 테스트 (개수) | 종류 | 증명하려는 것 |
|---|---|---|---|
| common | `AdmissionTokenTest`(5), `RetryDlqSupportTest`(3) | 단위 | 위조·만료·event 불일치 거절, retry/DLQ 라우팅, envelope 왕복 |
| edge-gateway | `AdmissionTokenFilterTest`(8) | 단위 | 403 조건, 위조된 X-Ticket-Id 제거 |
| queue | `QueuePropertiesTest`(1) | 단위 | tick당 입장 수 계산 |
| queue | `QueueRedisIT`(2) | IT (Redis) | 도착 순서, 재진입 동일 ticket, tick 중복 방지, 토큰 검증 |
| catalog | `XFetchTest`(5) | 단위 | 조기 갱신 확률의 방향성 |
| catalog | `CacheStampedeIT`(2) | IT (Redis) | 100 스레드 cold miss에 DB 1회, negative cache |
| inventory | `InventoryConcurrencyIT`(5) | IT (Redis+PG) | 100 스레드/재고 40 초과판매 0, 멱등 예약, confirm·release 경합, TTL 1회 회수, 중복 보상 |
| order | `OrderRequestTest`(4), `MockPaymentGatewayTest`(2) | 단위 | hash 정규화, 결정적 orderId, 모의 결제 멱등 |
| order | `OrderIdempotencyIT`(5) | IT (PG + **stub inventory**) | 같은 키 동시 20건 1회 실행, 422, 100 스레드/재고 30, 실패 outbox, 503 후 재시도 |
| ledger | `JournalTest`(5) | 단위 | 임의 금액 차변=대변 |
| ledger | `LedgerPostingIT`(7) | IT (PG) | 중복 이벤트 1회, 100건 대사 오차 0, 불균형 거절, append-only, 파티션 생성 |
| audit | `NotificationSenderTest`(2) | 단위 | 실패율 0/1 동작 |
| audit | `AuditPipelineIT`(2) | IT (Kafka+PG) | 중복 감사 1건, retry → DLQ 와 rollback |

없는 것: 서비스 7개를 함께 띄우는 end-to-end 테스트, outbox relay를 실제 Kafka로 검증하는 테스트(IT들은 relay를 끈다), 부하 테스트.

---

## 10. 코드 분석으로 발견한 약점 (재현 테스트 전)

| 심각도 | 문제 | 결과 | 근거 |
|---|---|---|---|
| 높음 | 주문 `amount`를 클라이언트가 정하고 카탈로그 가격과 대조하지 않는다 | 임의의 낮은 금액으로 결제 가능 | `OrderRequest.java:16` |
| 높음 | confirm이 서버에 적용됐는데 응답 3회 실패(또는 breaker open)하면 환불 + `payment.failed`. 보상은 CONFIRMED를 NOOP 처리 | 재고 영구 손실, inventory `sold_quantity`에 환불 건 포함 | `OrderService.java:121`, `release.lua:10` |
| 높음 | 결제 후 `finish` 전에 죽고, 재시도 때 예약이 만료면 409를 SoldOut으로 처리 | 환불 없이 `SOLD_OUT`, payments는 `INITIATED`로 남음. 복구 배치 없음 | `OrderService.java:104` |
| 높음 | 게이트웨이 필터는 경로 문자열 일치, 라우트는 PathPattern. `/api/orders;x=1` 같은 matrix 파라미터가 필터를 건너뛸 수 있다(**가설, 미검증**) | 입장 토큰 우회 | `AdmissionTokenFilter.java:59`, `gateway/application.yml:55` |
| 높음 | 토큰이 1회용이 아니고 userId에 묶이지 않으며 status 호출마다 재발급 | 한 번 입장으로 반복 주문 | `QueueService.java:32` |
| 높음 | `userId`가 인증되지 않아 남의 userId로 enter하면 그 ticketId를 받는다. userId 생략 시 ticket 무제한 발급 | 순번 탈취, 대기열 오염 | `enter.lua:7` |
| 중간 | k8s Nginx가 XFF를 덧붙이고 게이트웨이는 첫 값을 신뢰 | 헤더 위조로 게이트웨이의 IP rate limit 우회 (Nginx의 IP당 100r/s는 남음) | `k8s-nginx.conf:66`, `GatewayConfig.java:26` |
| 중간 | `amount`에 `@NotNull` 없음 | 누락 시 NPE → 500 | `OrderRequest.java:16`, `OrderRequest.java:30` |
| 중간 | 예약 ID에 quantity가 없다. 503 후 같은 키로 수량을 바꿔 재시도하면 옛 hold를 재사용 | 확정 수량과 주문 수량 불일치 | `ReservationService.java:55`, `reserve.lua:11` |
| 중간 | 스케줄러 pool 설정이 없어(Spring 기본 1 스레드) outbox relay가 Kafka 장애로 막히면 같은 JVM의 sweeper도 지연 | 만료 재고 회수 지연 | `OutboxRelay.java:64`, `ExpirySweeper.java:29` |
| 중간 | Redis가 비동기 복제 + AOF everysec, `min-replicas-to-write` 없음 | failover 때 차감이 유실되면 초과판매 가능, PG로부터 재고를 재구성하는 코드도 없음 | `infra/data-ha/base/redis/scripts/init.sh:16` |
| 중간 | `/internal/*`, `GET /api/orders/{id}`, `/api/ledger/*`에 인증 없음. 재고 리셋은 hold가 있어도 실행됨 | 정보 노출, 리셋 후 release가 재고를 부풀림 | `InventoryController.java:69`, `OrderController.java:45` |
| 중간 | 대사가 주문 DB와 비교하지 않음 | 이벤트 유실을 못 잡음 | `ReconciliationService.java:33` |
| 낮음 | outbox, processed_events 정리 없음 | 테이블 무한 증가, `outbox.pending` count 비용 증가 | `OutboxRelay.java:54` |

참고: order-payment의 `/internal` 호출과 서비스 간 통신은 평문 HTTP다. 네트워크 정책과 mTLS는 Phase 3 범위이며 아직 없다(`PROGRESS.md:15`).
