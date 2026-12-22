> ⚠️ **폐기된 스냅샷 (2026-12-04 체크아웃 기준).** 이 문서는 현재 `main` 과 맞지 않는다. 기록 보존용이며 사실 근거로 쓰지 않는다. 경위: [`../README.md`](../README.md)

# 01. 배경 지식 & 기술 스택

> 대상 독자: 이 저장소를 처음 읽는 주니어 엔지니어, 또는 작성자가 기본기를 이해하고 있는지 확인하려는 면접관.
>
> 읽는 법
> - **Part 1**은 개념별로 "어떤 문제를 푸는가 → 어떻게 동작하는가 → 이 저장소 어디에 있는가" 순서다.
> - **Part 2**는 계층별 기술 표다. 버전은 전부 저장소 파일에서 읽은 값이며 `경로:줄번호`로 근거를 단다. 저장소 어디에도 고정되지 않은 버전은 **미고정**이라고 적는다.
> - 구현 상태 표기: **✅ 코드 존재** = 저장소에 코드/매니페스트가 있다. **⬜ 계획만** = `DEVELOPMENT_PLAN.md`에만 있고 파일이 없다.
> - ✅는 "작성됨"이지 "클러스터에서 검증됨"이 아니다. `PROGRESS.md:12-14` 기준 Phase 0~2는 *코드 작성 완료 · Mac 미실행 / 통합테스트 미실행* 상태이고, `PROGRESS.md:26-34`의 성능·가용성 실측 칸은 전부 *(미측정)* 이다. 이 문서에 나오는 처리량·지연·MTTR 수치는 모두 **목표(미측정)** 이다.

---

## 전체 지도

```mermaid
flowchart LR
    subgraph P1["Part 1 · 배경 지식"]
        A["1. 플래시 세일이 어려운 이유"] --> B["2. 읽기 경로<br/>CQRS · 캐시"]
        A --> C["3. 쓰기 경로<br/>원자성 · 멱등성"]
        C --> D["4. 분산 트랜잭션<br/>Outbox · Saga"]
        D --> E["5. 원장 · 대사"]
        D --> F["6. Kafka"]
        F --> G["7. 고가용성"]
        G --> H["8. Kubernetes · Cilium"]
        H --> I["9. Tart VM"]
        H --> J["10. Zero-Trust (계획)"]
        H --> K["11. 관측성"]
        K --> L["12. SRE"]
    end
    subgraph P2["Part 2 · 기술 스택"]
        S["계층도 + 계층별 표 9개"]
    end
    P1 --> P2
```

---

# Part 1 — 배경 지식

## 1. 플래시 세일(선착순 판매)이 어려운 이유

### 1.1 네 가지 실패 모드

```mermaid
flowchart TB
    T["판매 시작 시각<br/>요청이 한 시점에 몰린다"] --> TH["Thundering herd<br/>대기하던 클라이언트가 동시에 깨어나<br/>같은 자원으로 몰린다"]
    T --> HK["Hot-key 경합<br/>모든 요청이 같은 재고 행/키 하나를 수정한다"]
    HK --> OS["Oversell (초과 판매)<br/>읽기-판단-쓰기 사이에 다른 요청이 끼어든다"]
    T --> DP["중복 결제<br/>타임아웃 후 재시도가 같은 결제를 두 번 만든다"]
```

| 실패 모드 | 왜 생기는가 | 이 저장소의 대응 | 위치 |
|---|---|---|---|
| Thundering herd | 판매 시작·캐시 만료처럼 "동시에 깨어나는 시점"이 있으면 평소 용량으로는 받지 못한다 | 가상 대기열로 입장 속도를 고정, 게이트웨이 rate limit | `services/queue-service/`, `infra/k8s/base/edge-gateway/nginx.conf:33` |
| Hot-key 경합 | 재고 1개 키에 모든 쓰기가 몰리면 DB 행 락이 직렬 대기열이 된다 | 재고 판단·차감을 Redis Lua 한 번으로 처리 | `services/inventory-lock-service/src/main/resources/lua/reserve.lua` |
| Oversell | `재고 조회 → 0보다 큰지 판단 → 차감`이 원자적이지 않으면 두 요청이 같은 마지막 1개를 본다 | 판단과 차감을 한 스크립트 안에 묶어 음수를 불가능하게 함 | 같은 파일 |
| 중복 결제 | 클라이언트는 응답을 못 받으면 성공/실패를 구분할 수 없어 재시도한다 | `Idempotency-Key` + DB 유니크 제약 | `services/order-payment-service/src/main/java/com/devops/ticketing/order/IdempotencyStore.java` |

### 1.2 가상 대기열 / Admission control

**문제**: 뒤쪽 시스템(재고·결제·DB)의 처리 용량은 고정인데 유입은 통제할 수 없다. 용량을 넘는 요청을 그대로 받으면 전체가 느려지고 타임아웃 재시도가 부하를 더 키운다.

**동작**: 요청을 바로 처리하지 않고 순번표를 준다. 서버는 정해진 속도(초당 N명)로만 앞에서부터 "입장" 상태로 바꾸고, 입장한 사용자에게만 서명된 토큰을 발급한다. 주문 API는 유효한 토큰이 있는 요청만 받는다. 이렇게 하면 뒤쪽 시스템이 보는 부하는 유입량이 아니라 입장 속도로 결정된다.

```mermaid
sequenceDiagram
    autonumber
    participant U as 사용자
    participant Q as queue-service
    participant R as Redis ZSET
    participant G as edge-gateway
    participant O as order-payment
    U->>Q: POST /api/queue/{eventId}/enter
    Q->>R: enter.lua — ZADD NX, score = Redis TIME(마이크로초)
    Q-->>U: ticketId, rank
    loop 매 tick
        Q->>R: admit.lua — tick당 한 인스턴스만 ZPOPMIN N
    end
    U->>Q: GET /status?ticketId=
    Q-->>U: admitted=true, admissionToken(HMAC-SHA256)
    U->>G: POST /api/orders + X-Admission-Token
    G->>G: 서명 · 만료 · eventId 바인딩 검증 (실패 시 403)
    G->>O: 통과한 요청만 전달
```

**이 저장소**
- 순번: Redis Sorted Set(`ZSET`)에 도착 시각을 score로 저장한다. 시각은 애플리케이션 서버 시계가 아니라 Redis의 `TIME`을 써서 인스턴스 간 시계 차이를 없앤다. — `services/queue-service/src/main/resources/lua/enter.lua`
- 입장 속도: `admit.lua`가 tick마다 한 인스턴스만 `ZPOPMIN`에 성공하게 해서 replica 수가 늘어도 입장 속도가 변하지 않는다. — `services/queue-service/src/main/resources/lua/admit.lua`, `.../queue/AdmissionScheduler.java`
- 토큰: `base64url(payload).base64url(HMAC-SHA256)` 형식. queue-service가 발급하고 edge-gateway가 검증한다. — `services/common/src/main/java/com/devops/ticketing/common/security/AdmissionToken.java`, `services/edge-gateway/src/main/java/com/devops/ticketing/gateway/AdmissionTokenFilter.java`

---

## 2. 읽기 경로: CQRS · 캐시

### 2.1 CQRS와 Read Replica

**문제**: 조회와 주문은 부하 특성이 다르다. 조회는 양이 많고 약간 오래된 데이터를 허용하지만, 주문은 양이 적어도 정합성이 깨지면 안 된다. 같은 DB 커넥션 풀과 같은 인스턴스를 쓰면 조회 폭주가 주문 트랜잭션을 밀어낸다.

**동작**: CQRS(Command Query Responsibility Segregation)는 상태를 바꾸는 경로(Command)와 읽는 경로(Query)를 분리하는 설계다. 가장 단순한 형태는 쓰기는 primary DB로, 읽기는 복제본(read replica)으로 보내는 것이다. 복제본은 primary의 변경 로그(PostgreSQL은 WAL)를 받아 재생하므로 약간 뒤처질 수 있다(복제 지연). 따라서 읽기 경로는 "방금 쓴 값이 바로 안 보일 수 있다"는 전제에서 설계해야 한다.

**이 저장소**
- 엔드포인트 분리: `pg-main-rw`(primary) / `pg-main-ro`(standby 전용) — `docs/platform-contract.md:62-63`
- 커넥션 풀 분리: 쓰기 풀(Flyway·시딩용)과 읽기 풀(`DB_READ_URL`)을 따로 둔다. — `services/catalog-search-service/src/main/java/com/devops/ticketing/catalog/DataSourceConfig.java`
- 대사 조회도 읽기 풀을 쓴다. — `services/settlement-ledger-service/src/main/java/com/devops/ticketing/ledger/DataSourceConfig.java`
- 이 프로젝트의 CQRS는 "읽기/쓰기 저장소 경로 분리" 수준이다. 이벤트 소싱이나 별도 읽기 모델 프로젝션은 구현하지 않았다.

### 2.2 Cache-Aside

**문제**: 같은 이벤트 상세를 수천 번 읽는데 매번 DB에 가면 DB가 병목이 된다.

**동작**: 애플리케이션이 캐시를 직접 관리한다. ① 캐시를 먼저 읽고 ② 없으면(miss) DB에서 읽어 ③ 캐시에 TTL과 함께 저장한 뒤 응답한다. 캐시가 죽어도 DB로 직접 갈 수 있다는 것이 장점이고, TTL 동안은 오래된 값이 보일 수 있다는 것이 비용이다.

### 2.3 Cache Stampede와 확률적 조기 만료(XFetch)

**문제**: 인기 키의 TTL이 만료되는 순간, 그 키를 읽던 모든 요청이 동시에 miss를 보고 동시에 DB로 간다. 캐시가 막아 주던 부하가 한꺼번에 DB에 떨어진다.

**동작 (두 가지를 함께 쓴다)**
1. **뮤텍스**: miss를 본 요청 중 락을 잡은 하나만 DB를 조회하고, 나머지는 기존 값(stale)을 받거나 채워질 때까지 잠깐 기다린다.
2. **XFetch(확률적 조기 만료)**: 만료를 기다리지 않고, 만료가 가까워질수록 높아지는 확률로 한 요청이 미리 재계산한다. 판정식은 `now − delta × beta × ln(rand) ≥ expiry`이다. `delta`는 값을 다시 만드는 데 걸린 시간, `rand`는 0~1 사이 난수다. `ln(rand)`가 음수이므로 왼쪽은 현재 시각에 양수를 더한 값이 되고, 재계산이 비쌀수록(`delta`가 클수록) 더 일찍 갱신이 시작된다.

```mermaid
flowchart TD
    REQ["GET /api/catalog/events/{id}"] --> HIT{"Redis에 값이 있는가"}
    HIT -->|있음| XF{"XFetch 판정<br/>now − delta·beta·ln(rand) ≥ expiry ?"}
    XF -->|아니오| RET["캐시 값 반환"]
    XF -->|예: 선제 갱신| LOCK
    HIT -->|없음| LOCK{"SET lock:key NX PX<br/>락 획득?"}
    LOCK -->|획득| DB["읽기 풀(pg-main-ro) 조회"] --> SET["값 + 만료시각 + delta 저장<br/>TTL jitter ±10%"] --> RET
    LOCK -->|실패| WAIT["stale 값 반환<br/>또는 채워질 때까지 폴링"] --> RET
```

**이 저장소**
- `services/catalog-search-service/src/main/java/com/devops/ticketing/catalog/cache/XFetch.java`, `.../cache/CacheAside.java`
- 캐시 값에 만료시각·재계산 비용·부정 캐시 여부를 함께 넣는다. 존재하지 않는 ID 조회가 반복될 때 DB를 때리지 않도록 부정 캐시(30초)를 둔다. — `services/catalog-search-service/README.md`
- 단위 테스트 `XFetchTest`, 통합 테스트 `CacheStampedeIT`(콜드 키에 100 스레드 → DB 로드 1회를 기대)가 작성되어 있다. 통합 테스트는 아직 실행하지 않았다(`PROGRESS.md:14`).

---

## 3. 쓰기 경로: 원자성 · 멱등성

### 3.1 Redis의 원자성: 단일 스레드와 Lua

**문제**: `GET stock` → 애플리케이션에서 비교 → `DECRBY stock`을 따로 보내면 그 사이에 다른 클라이언트의 명령이 끼어든다.

**동작**: Redis는 명령 실행을 한 스레드에서 순서대로 처리한다. 그래서 명령 하나는 항상 원자적이다. Lua 스크립트(`EVAL`)는 스크립트 전체가 명령 하나처럼 실행되어, 실행 중에는 다른 클라이언트의 명령이 끼어들지 못한다. 따라서 "재고 확인 + 차감 + 예약 기록 + 만료 등록"을 스크립트 하나에 넣으면 락 없이 원자성을 얻는다.

알아야 할 한계 두 가지:
- Lua 원자성은 "끼어들지 못한다"는 뜻이지 DB 트랜잭션의 롤백이 아니다. 스크립트 중간에 오류가 나도 이미 실행한 쓰기는 되돌려지지 않는다. 그래서 검증을 먼저 하고 쓰기를 뒤에 둔다.
- Redis 복제는 비동기다. master가 쓰기를 승인한 직후 죽으면 승격된 replica에는 그 쓰기가 없을 수 있다. 즉 Lua가 막는 것은 **동시성으로 인한** oversell이고, **failover로 인한 쓰기 유실**은 별개 문제다(7절).

```mermaid
flowchart TD
    R["reserve.lua — 한 번의 원자 실행"] --> R1{"resv:{id}가 이미 있는가"}
    R1 -->|있음| REPLAY["멱등 재생: 다시 차감하지 않는다"]
    R1 -->|없음| R2{"stock:{eventId}:{sku} ≥ qty ?"}
    R2 -->|아니오| NO["거절 → HTTP 409 (음수 불가)"]
    R2 -->|예| R3["DECRBY stock<br/>HSET resv:{id} + TTL<br/>ZADD resv:expiry"]
    R3 --> OK["HTTP 201"]
```

**이 저장소**: `services/inventory-lock-service/src/main/resources/lua/{reserve,confirm,release,sweep}.lua`, `.../inventory/InventoryRedis.java`. 예약 ID를 `orderId|eventId|sku`에서 결정적으로 만들기 때문에 같은 주문의 재시도는 다시 차감하지 않는다.

### 3.2 분산 락(Redisson / Redlock)과 그 한계

**문제**: 두 자원(Redis 상태와 PostgreSQL 행)을 함께 바꿔야 하는 구간은 Lua 하나로 묶을 수 없다. 여러 인스턴스가 같은 예약을 동시에 확정/해제하면 순서가 엉킨다.

**동작**: 분산 락은 공유 저장소에 "이 키는 내가 쓰는 중"이라는 표시를 TTL과 함께 남기는 것이다. Redis에서는 `SET key token NX PX ttl`로 잡고, 해제할 때는 자신이 넣은 token인지 확인한 뒤 지운다. Redisson은 이를 감싼 Java 라이브러리이며, 락 보유자가 살아 있는 동안 TTL을 자동 연장하는 watchdog을 제공한다.

**한계 (정확성 보장을 락에만 맡기면 안 되는 이유)**
- 락에는 TTL이 있다. 보유자가 GC 정지나 네트워크 지연으로 멈춘 사이 TTL이 지나면, 다른 프로세스가 락을 잡고 두 프로세스가 동시에 임계 구역에 있게 된다.
- Redis 복제는 비동기라서 master에서 잡은 락이 failover 후 새 master에는 없을 수 있다.
- Redlock은 여러 독립 Redis 노드의 과반에 락을 잡는 알고리즘인데, 시계와 지연에 대한 가정에 의존하므로 위 문제를 완전히 없애지는 못한다는 비판이 있다. 엄격한 정확성이 필요하면 저장소 쪽에서 오래된 요청을 거절하는 장치(fencing token, 유니크 제약, 조건부 갱신)가 필요하다.

**이 저장소의 선택**

| 경로 | 수단 | 이유 |
|---|---|---|
| `reserve` (핫 패스) | Lua만, 락 없음 | Redis 자원 하나만 바꾸므로 Lua로 충분하고 락 대기가 없다 |
| `confirm` / `release` | 예약 ID 단위 Redisson 락 `lock:resv:{id}` | Redis + PostgreSQL 두 자원을 함께 바꾸는 구간을 직렬화 |
| 락이 깨졌을 때의 안전망 | Lua 안의 `ZREM resv:expiry` 성공 여부 | 상태 전이의 승자가 하나만 나오게 하므로 재고 복원은 한 번만 일어난다 |

근거: `services/README.md` §5, `services/inventory-lock-service/src/main/java/com/devops/ticketing/inventory/ReservationService.java`, `.../RedissonConfig.java`. Redlock(다중 독립 노드)은 쓰지 않고 Sentinel이 관리하는 단일 master에 락을 잡는다.

### 3.3 멱등성 키 (Idempotency Key)

**문제**: 네트워크에서는 "요청이 처리됐는데 응답만 유실"된 경우와 "요청 자체가 도달하지 못한" 경우를 클라이언트가 구분할 수 없다. 재시도는 불가피하고, 재시도가 결제를 두 번 만들면 안 된다.

**동작**: 클라이언트가 요청마다 고유 키를 헤더로 보낸다. 서버는 그 키를 유니크 제약이 걸린 테이블에 먼저 INSERT한다. 성공하면 처음 보는 요청이므로 처리하고 결과를 키와 함께 저장한다. 충돌하면 이미 본 요청이므로 저장된 결과를 그대로 돌려준다. 동시에 들어온 같은 키의 중재는 애플리케이션 코드가 아니라 DB의 유니크 제약이 한다는 점이 핵심이다.

```mermaid
flowchart TD
    A["POST /api/orders<br/>Idempotency-Key: K"] --> B{"INSERT idempotency_keys(K)"}
    B -->|성공: 처음 본 키| C["주문 처리"] --> D["결과 저장, 상태 = COMPLETED"] --> E["응답"]
    B -->|PK 충돌| F{"기존 행의 상태"}
    F -->|"COMPLETED · 본문 해시 동일"| G["저장된 응답 재생"]
    F -->|"본문 해시 다름"| H["422"]
    F -->|"IN_PROGRESS"| I["완료 대기 후 재생<br/>초과 시 409 + Retry-After"]
```

**이 저장소**: `services/order-payment-service/src/main/java/com/devops/ticketing/order/IdempotencyStore.java`, `.../OrderService.java`, 스키마 `services/order-payment-service/src/main/resources/db/migration/V1__orders_schema.sql`. 추가로 `payments.order_id UNIQUE`가 결제 레코드 중복을 DB 수준에서 막는다.

### 3.4 Exactly-once는 없다: at-least-once + 멱등 소비자

**문제**: 메시지를 "정확히 한 번" 전달하고 싶지만, 송신자는 ack를 못 받으면 재전송할 수밖에 없고 수신자는 처리 후 ack 전에 죽을 수 있다.

**동작**
- **at-most-once**: 재전송하지 않는다. 유실될 수 있다.
- **at-least-once**: ack를 받을 때까지 재전송한다. 중복될 수 있다.
- **실질적 exactly-once**: 전달은 at-least-once로 하고, 수신 측이 같은 메시지를 두 번 처리해도 결과가 한 번과 같도록(멱등) 만든다.

멱등 소비자의 구현은 "이벤트 ID를 유니크 제약 테이블에 기록하는 INSERT"와 "비즈니스 변경"을 **같은 DB 트랜잭션**에 넣는 것이다. 이미 처리한 이벤트면 INSERT가 충돌하므로 건너뛴다.

Kafka 프로듀서의 `enable.idempotence=true`는 프로듀서 재전송으로 인한 브로커 내 중복만 막는다. 소비자가 재처리하는 중복은 막지 못하므로 멱등 소비자가 여전히 필요하다.

**이 저장소**: `services/common/src/main/java/com/devops/ticketing/common/idempotency/IdempotentConsumer.java`(`processed_events`), notification-audit-worker의 `audit_log.event_id UNIQUE` + `ON CONFLICT DO NOTHING`. 이벤트 Envelope의 `eventId`가 멱등 기준이다(`docs/platform-contract.md:95`).

---

## 4. 분산 트랜잭션: Outbox · Saga

### 4.1 Dual-write 문제 → Transactional Outbox

**문제**: "DB에 주문을 저장"하고 "Kafka에 이벤트를 발행"하는 두 쓰기는 하나의 트랜잭션으로 묶을 수 없다. DB 커밋 후 발행 전에 죽으면 이벤트가 유실되고, 발행 후 커밋이 실패하면 존재하지 않는 주문의 이벤트가 나간다.

**동작**: 이벤트를 Kafka에 바로 보내지 않고, 주문과 **같은 DB 트랜잭션**으로 `outbox` 테이블에 행으로 저장한다. 별도의 릴레이가 outbox에서 미발행 행을 읽어 Kafka로 보내고, 브로커 ack를 받으면 발행 완료로 표시한다. 릴레이가 ack 후 표시 전에 죽으면 같은 이벤트가 다시 나가므로 전달 보장은 at-least-once이고, 3.4절의 멱등 소비자가 중복을 흡수한다.

```mermaid
flowchart LR
    subgraph TX["단일 로컬 트랜잭션 (PostgreSQL)"]
        O["orders / payments"] --- OB["outbox 행"] --- IK["idempotency_keys = COMPLETED"]
    end
    TX --> POLL["OutboxRelay<br/>SELECT … FOR UPDATE SKIP LOCKED"]
    POLL --> SEND["KafkaTemplate.send<br/>acks=all · idempotence=true · key=orderId"]
    SEND --> ACK{"브로커 ack"}
    ACK -->|성공| MARK["sent_at 기록 + COMMIT"]
    ACK -->|실패| RETRY["표시하지 않음 → 다음 tick에 재시도"]
    MARK --> T{{"order.created · order.paid · payment.failed"}}
    T --> C["소비자: eventId로 멱등 처리"]
```

`FOR UPDATE SKIP LOCKED`는 다른 트랜잭션이 잠근 행을 기다리지 않고 건너뛰는 PostgreSQL 구문이다. 릴레이 인스턴스가 여러 개여도 같은 행을 두 번 집지 않는다.

**이 저장소**: `services/common/src/main/java/com/devops/ticketing/common/outbox/OutboxRepository.java`, `.../outbox/OutboxRelay.java`. 폴링 방식이며 CDC(Debezium 등 WAL 구독)는 쓰지 않는다.

### 4.2 Saga와 보상 트랜잭션

**문제**: 주문 하나가 재고 서비스·결제·주문 DB에 걸쳐 있다. 서비스마다 DB가 따로이므로 전체를 하나의 ACID 트랜잭션으로 묶을 수 없다. 2PC(two-phase commit)는 코디네이터 장애 시 참여자가 락을 쥔 채 멈추는 문제가 있고, Redis와 Kafka는 참여시키기 어렵다.

**동작**: Saga는 긴 트랜잭션을 각 서비스의 로컬 트랜잭션 여러 개로 쪼개고, 중간에 실패하면 이미 끝난 단계를 되돌리는 **보상 트랜잭션**을 실행한다. 보상은 롤백이 아니라 "반대 방향의 새 작업"(재고 +1, 환불)이다. 중간 상태가 잠깐 외부에 보이므로 격리성(I)은 포기한다.

| 방식 | 누가 다음 단계를 결정하는가 | 장점 | 단점 |
|---|---|---|---|
| Orchestration | 중앙 조정자 한 곳이 순서대로 호출 | 흐름이 한 곳에 보인다 | 조정자에 로직이 몰린다 |
| Choreography | 각 서비스가 이벤트를 듣고 스스로 반응 | 결합이 느슨하다 | 전체 흐름을 한눈에 보기 어렵다 |

```mermaid
sequenceDiagram
    autonumber
    participant O as order-payment (조정자)
    participant I as inventory-lock
    participant P as 결제(Mock)
    participant K as Kafka
    O->>I: 재고 예약 (동기 REST)
    I-->>O: 201 reservationId 또는 409 매진
    O->>P: 결제 승인
    alt 결제 성공
        O->>I: 예약 확정
        O->>O: TX: 주문 + 결제 + outbox(order.paid)
    else 결제 실패 또는 확정 실패
        O->>O: TX: 주문 + 결제 + outbox(payment.failed)
        O-->>K: payment.failed
        K->>I: 보상: 재고 해제 (멱등)
        I-->>K: inventory.released
    end
```

**이 저장소**: 두 방식을 섞어 쓴다. 정방향(예약 → 결제 → 확정)은 order-payment-service가 동기 호출로 순서를 조정하는 orchestration이고, 보상(재고 해제)과 후속 처리(원장·알림)는 Kafka 이벤트를 각 서비스가 구독하는 choreography다. — `services/order-payment-service/src/main/java/com/devops/ticketing/order/OrderService.java`, `services/inventory-lock-service/src/main/java/com/devops/ticketing/inventory/PaymentFailedConsumer.java`. 결제는 실제 PG 연동이 아니라 `MockPaymentGateway` 시뮬레이션이다.

---

## 5. 금융 원장

### 5.1 복식부기와 원장 불변식

**문제**: "잔액" 숫자 하나만 갱신하면 그 값이 왜 그렇게 됐는지, 중간에 틀어졌는지 알 수 없다.

**동작**: 복식부기는 모든 거래를 차변(Debit)과 대변(Credit) 두 쪽에 같은 금액으로 기록한다. 그래서 다음 불변식이 항상 성립해야 한다.
- 분개 하나 안에서 `차변 합계 = 대변 합계`
- 원장 행은 수정·삭제하지 않고 추가만 한다(append-only). 정정은 반대 분개를 추가해서 한다.

불변식이 깨진 순간이 곧 버그나 변조의 증거이므로, 애플리케이션 코드가 아니라 DB 제약으로 강제하는 것이 안전하다.

```mermaid
flowchart LR
    E["order.paid 이벤트"] --> J["분개(journal_entry) 1건"]
    J --> D["차변 D 1100 = 총액"]
    J --> C1["대변 C 4000 매출 = 총액 − 수수료"]
    J --> C2["대변 C 4100 수수료"]
    D & C1 & C2 --> CHK{"COMMIT 시점 트리거<br/>SUM(D) = SUM(C) ?"}
    CHK -->|같다| OK["커밋"]
    CHK -->|다르다| NG["DB가 거부"]
```

**이 저장소**: `services/settlement-ledger-service/src/main/java/com/devops/ticketing/ledger/Journal.java`, `.../LedgerPostingService.java`, 스키마 `services/settlement-ledger-service/src/main/resources/db/migration/V1__ledger_schema.sql`(deferred constraint trigger, append-only 트리거).

### 5.2 대사 (Reconciliation)

**문제**: 주문 DB와 원장 DB는 서로 다른 서비스가 비동기로 갱신한다. 이벤트 유실이나 버그가 있으면 두 장부가 어긋난다.

**동작**: 독립적으로 기록된 두 데이터 집합을 주기적으로 대조해 차이를 찾는다. 이 저장소의 대사는 네 가지를 찾는다: 분개 없는 주문, 주문 없는 분개, 금액 불일치, 불균형 분개. 대사는 문제를 막는 장치가 아니라 **탐지하는** 장치다.

**이 저장소**: `services/settlement-ledger-service/src/main/java/com/devops/ticketing/ledger/ReconciliationService.java`, API `GET /api/ledger/reconciliation?date=`(`docs/platform-contract.md:122`). 대사 오차 0원은 목표(미측정)이다.

### 5.3 테이블 파티셔닝

**문제**: 원장은 추가만 되므로 끝없이 커진다. 테이블 하나에 쌓으면 인덱스가 커지고 오래된 데이터 정리가 대량 DELETE가 된다.

**동작**: PostgreSQL 선언적 파티셔닝은 논리 테이블 하나를 물리 테이블 여러 개로 나눈다. Range 파티셔닝은 키 값 범위(여기서는 월)로 나눈다. 조건절에 파티션 키가 있으면 해당 파티션만 읽고(partition pruning), 오래된 달은 파티션 단위로 분리·삭제할 수 있다. 주의점은 들어온 행에 맞는 파티션이 없으면 INSERT가 실패한다는 것이다. 그래서 파티션을 미리 만들어 두는 유지 작업이 필요하다.

**이 저장소**: `ledger_posting`이 `PARTITION BY RANGE (posting_date)` 월별이다. — `services/settlement-ledger-service/src/main/resources/db/migration/V2__initial_partitions.sql`, `.../ledger/PartitionMaintenance.java`

---

## 6. Kafka 기초

**문제**: 서비스 간 호출을 전부 동기 HTTP로 하면 하류 서비스 하나가 느려질 때 상류까지 같이 느려진다. 또 같은 사건(주문 결제됨)을 여러 서비스가 각자 처리해야 한다.

```mermaid
flowchart LR
    P["Producer<br/>key = orderId"] -->|"hash(key) → 파티션 결정"| T
    subgraph T["Topic order.paid"]
        P0["partition 0"]
        P1["partition 1"]
        P2["partition 2"]
    end
    subgraph G1["Consumer Group settlement-ledger"]
        A1["인스턴스 A"]
        A2["인스턴스 B"]
    end
    subgraph G2["Consumer Group notification-audit"]
        B1["인스턴스 C"]
    end
    P0 --> A1
    P1 --> A1
    P2 --> A2
    P0 & P1 & P2 --> B1
```

| 개념 | 설명 | 이 저장소 |
|---|---|---|
| Topic / Partition | 토픽은 추가 전용 로그이고, 파티션은 그 로그를 나눈 단위다. **순서는 파티션 안에서만 보장**된다. 같은 키는 같은 파티션으로 간다 | 메시지 키 = `orderId`(`docs/platform-contract.md:94`) → 한 주문의 이벤트 순서 유지 |
| Consumer Group | 같은 그룹의 소비자들은 파티션을 나눠 갖는다(한 파티션은 그룹 내 한 소비자만). 그룹이 다르면 같은 메시지를 각자 받는다 | `settlement-ledger`, `notification-audit`, `inventory-compensation`(`docs/platform-contract.md:86-88`) |
| Offset | 소비자가 파티션에서 어디까지 읽었는지. 처리 후 커밋해야 at-least-once가 된다 | 자동 커밋 끔(`services/common/src/main/resources/platform-common.yml:27`) |
| Replication / ISR | 파티션마다 리더 1 + 팔로워. ISR은 리더를 따라잡고 있는 복제본 집합 | prod RF 3 |
| `acks=all` + `min.insync.replicas` | `acks=all`은 ISR 전체가 기록해야 성공으로 본다. `min.insync.replicas=2`는 ISR이 2 미만이면 쓰기를 거부한다. 둘을 함께 써야 "브로커 1대가 죽어도 승인된 메시지는 남는다"가 성립한다 | `platform-common.yml:15`, `infra/data-ha/overlays/prod/patch-kafka.yaml:37-38` |
| KRaft | 예전에는 클러스터 메타데이터를 ZooKeeper에 저장했다. KRaft는 Kafka 내부의 Raft 합의(컨트롤러 쿼럼)로 대체해 ZooKeeper 없이 동작한다 | 컨트롤러+브로커 겸용 노드 풀(`infra/data-ha/base/kafka/nodepool.yaml:11-13`) |
| Retry topic / DLQ | 처리 실패한 메시지 때문에 파티션 전체가 막히지 않도록, 실패 메시지를 재시도용 토픽으로 옮기고 그래도 실패하면 DLQ(Dead Letter Queue)에 격리한다 | `<topic>` → `<topic>.retry` → `<topic>.dlq` |

```mermaid
flowchart LR
    M["order.paid"] --> C{"소비자 처리"}
    C -->|성공| DONE["offset 커밋"]
    C -->|"즉시 재시도 N회 실패"| R["order.paid.retry<br/>지연 후 재시도"]
    R -->|성공| DONE
    R -->|실패| D["order.paid.dlq<br/>격리 · 운영자 재처리"]
```

**이 저장소**: 토픽 선언 `infra/data-ha/base/kafka/topics.yaml`(Strimzi `KafkaTopic` CR), 라우팅 `services/common/src/main/java/com/devops/ticketing/common/kafka/RetryDlqSupport.java`. 자동 토픽 생성은 끄고 계약에 있는 토픽만 선언한다(`docs/platform-contract.md:84-92`).

---

## 7. 고가용성(HA) 기초

### 7.1 복제: 동기 vs 비동기

| 방식 | 동작 | 얻는 것 | 잃는 것 |
|---|---|---|---|
| 비동기 | primary가 로컬에 쓰고 바로 응답. 복제는 나중에 | 낮은 쓰기 지연 | primary가 죽으면 아직 복제 안 된 쓰기 유실(RPO > 0) |
| 동기 | 복제본이 받았다고 확인해야 응답 | 승인된 쓰기는 복제본에도 있다(RPO 0 지향) | 쓰기 지연 증가, 동기 복제본이 없으면 쓰기가 멈출 수 있다 |

### 7.2 Failover, 쿼럼, Split-brain

**문제**: primary가 죽으면 복제본 하나를 승격해야 한다. 그런데 "죽었다"와 "네트워크가 끊겨 안 보인다"는 구분하기 어렵다. 잘못 판단해 primary가 둘이 되면(split-brain) 양쪽이 서로 다른 쓰기를 받아 데이터가 갈라진다.

**동작**: 승격 결정을 **과반(쿼럼)** 의 합의로 한다. 노드가 3개면 2개가 동의해야 하므로, 네트워크가 둘로 갈려도 과반을 가진 쪽 하나만 결정할 수 있다. 그래서 감시자·합의 참여자는 홀수(보통 3)로 둔다.

```mermaid
sequenceDiagram
    participant S as Sentinel x3
    participant M as redis-0 (master)
    participant R as redis-1 (replica)
    participant C as 클라이언트
    M--xS: down-after 5초 동안 무응답
    S->>S: 한 Sentinel이 SDOWN(주관적 다운) 판정
    S->>S: quorum 2 동의 → ODOWN(객관적 다운)
    S->>S: Sentinel 과반이 failover 리더 선출
    S->>R: redis-1을 master로 승격
    C->>S: get-master-addr-by-name mymaster
    S-->>C: 새 master 주소
```

**이 저장소**

| 저장소 | HA 방식 | 근거 |
|---|---|---|
| PostgreSQL | CloudNativePG 오퍼레이터가 스트리밍 복제를 구성하고 primary 장애 시 standby를 승격하며 `pg-main-rw` Service를 새 primary로 돌린다. prod는 동기 복제(`any 1`) + `failoverQuorum` | `infra/data-ha/overlays/prod/patch-cnpg.yaml:28-32` |
| Redis | master 1 + replica 2, Pod마다 Sentinel 컨테이너. quorum 2, down-after 5000ms | `infra/data-ha/base/redis/scripts/init.sh:39-42` |
| Kafka | KRaft 컨트롤러 쿼럼 + 파티션 리더 재선출. prod RF 3 / min ISR 2 | `infra/data-ha/overlays/prod/patch-kafka.yaml:37-38` |

Redis는 비동기 복제이므로 failover 시 최근 쓰기(재고 차감, 대기열 진입)가 유실될 수 있다. 이 저장소는 그 한계를 `infra/data-ha/README.md` §5 "Redis 부트스트랩 규칙"에 기록해 두었다.

### 7.3 RPO / RTO / MTTR

| 용어 | 뜻 | 질문 |
|---|---|---|
| RPO (Recovery Point Objective) | 장애 시 허용하는 데이터 유실 범위 | "몇 초 분량까지 잃어도 되는가" |
| RTO (Recovery Time Objective) | 허용하는 복구 소요 시간 | "얼마 안에 돌아와야 하는가" |
| MTTR (Mean Time To Recovery) | 실제 장애들의 평균 복구 시간 | "실제로 얼마나 걸렸는가" |

RPO·RTO는 목표이고 MTTR은 측정값이다. 이 프로젝트의 "CNPG primary failover MTTR < 30s"는 목표(미측정)이다(`PROGRESS.md:31`).

### 7.4 PDB와 HPA

- **PDB (PodDisruptionBudget)**: 노드 드레인 같은 **자발적 중단** 때 동시에 내려가도 되는 Pod 수를 제한한다. 노드 장애 같은 비자발적 중단은 막지 못한다. — `infra/k8s/base/*/pdb.yaml`, `infra/data-ha/base/redis/pdb.yaml`
- **HPA (HorizontalPodAutoscaler)**: 메트릭(여기서는 CPU 사용률)이 목표를 넘으면 replica 수를 늘린다. CPU 사용률은 `requests` 대비 비율이므로 requests가 없으면 동작하지 않고, 메트릭 공급원(metrics-server)이 필요하다. — `infra/k8s/base/*/hpa.yaml`(예: `infra/k8s/base/order-payment-service/hpa.yaml:16`), `infra/cluster/scripts/05-addons.sh`

---

## 8. 이 프로젝트가 쓰는 Kubernetes 기초

```mermaid
flowchart TB
    subgraph HOST["macOS 호스트 (제어)"]
        CLI["tart · ansible-playbook · helm · kubectl"]
    end
    subgraph VM["Tart VM (런타임)"]
        subgraph CP["control-plane 노드"]
            API["kube-apiserver · etcd<br/>scheduler · controller-manager"]
        end
        subgraph WK["worker 노드"]
            KL["kubelet → containerd"]
            CIL["Cilium agent (eBPF)<br/>Pod 네트워크 + Service 로드밸런싱"]
            PODS["워크로드 Pod"]
        end
    end
    CLI -->|"kubeconfig :6443"| API
    API --> KL --> PODS
    CIL --- PODS
```

| 개념 | 푸는 문제 / 동작 | 이 저장소 |
|---|---|---|
| **kubeadm** | 인증서 생성, control-plane 구성요소 기동, 노드 join을 표준 절차로 수행하는 부트스트랩 도구다. 매니지드 서비스가 숨기는 과정을 직접 다룬다 | `infra/cluster/ansible/roles/{control_plane,worker}/`, `infra/cluster/ansible/roles/control_plane/templates/kubeadm-config.yaml.j2` |
| **containerd** | kubelet의 지시를 받아 컨테이너를 실제로 실행하는 런타임(CRI). cgroup 드라이버를 kubelet과 같게(systemd) 맞춰야 한다 | `infra/cluster/ansible/roles/containerd/templates/config.toml.j2` |
| **CNI** | Kubernetes는 Pod 네트워크를 직접 구현하지 않고 플러그인에 맡긴다. CNI가 설치되기 전에는 노드가 `NotReady`다 | `infra/cluster/scripts/04-cilium.sh` |
| **Cilium / eBPF** | eBPF는 커널을 다시 빌드하지 않고 커널 훅에 검증된 프로그램을 올리는 기술이다. Cilium은 이를 이용해 패킷 전달·정책·로드밸런싱을 커널 안에서 처리한다 | `infra/cluster/helm-values/cilium-common.yaml` |
| **kube-proxy replacement** | 기본 kube-proxy는 Service 가상 IP → Pod IP 변환을 iptables 규칙으로 구현한다. Cilium이 같은 일을 eBPF 맵 조회로 대신하므로 kube-proxy를 띄우지 않는다 | `infra/cluster/helm-values/cilium-common.yaml:3` |
| **LB-IPAM + L2 announcement** | 클라우드가 아니면 `type: LoadBalancer`에 외부 IP를 줄 주체가 없다. LB-IPAM이 지정한 풀에서 IP를 할당하고, L2 announcement가 그 IP에 대한 ARP 요청에 노드가 응답하게 해서 같은 L2 구간(Tart NAT)에서 접근 가능하게 한다 | `infra/cluster/helm-values/cilium-common.yaml:13-14`, `infra/cluster/manifests/lb-ippool.yaml.tpl`, `infra/cluster/manifests/l2-announcement-policy.yaml` |
| **Kustomize base/overlay** | 환경마다 YAML을 복사하면 금방 어긋난다. 공통 매니페스트(base)를 두고 환경별 차이만 패치(overlay)로 덧씌운다. 템플릿 언어 없이 YAML 병합으로 동작한다 | `infra/k8s/base/` + `infra/k8s/overlays/{dev,staging,prod}`, `infra/data-ha/base/` + `infra/data-ha/overlays/` |
| **Operator / CRD** | DB·Kafka 같은 상태 저장 시스템은 "Pod를 N개 띄운다"만으로 운영되지 않는다(복제 구성, failover, 롤링 순서). CRD로 "PostgreSQL 클러스터" 같은 새 리소스 타입을 정의하고, 오퍼레이터(컨트롤러)가 선언된 상태와 실제 상태를 계속 맞춘다 | CNPG `Cluster`·`Database`·`ScheduledBackup`, Strimzi `Kafka`·`KafkaNodePool`·`KafkaTopic` — `infra/data-ha/operators/install.sh:52-53` |
| **Pod Security Admission** | 네임스페이스 라벨로 Pod 보안 수준(baseline/restricted)을 강제하는 내장 admission 기능 | `infra/data-ha/namespaces/namespaces.yaml:12-14` |

Redis는 오퍼레이터를 쓰지 않고 StatefulSet과 셸 스크립트로 직접 구성했다(`infra/data-ha/base/redis/`). Sentinel 부트스트랩 순서와 split-brain 방지 로직을 직접 다뤄 보려는 선택이다.

---

## 9. Apple Silicon 가상화와 실행 환경 분리

**문제**: 멀티클러스터(platform/dev/staging/prod)를 노트북 한 대에서 실제 kubeadm 클러스터로 돌리고 싶다. 컨테이너 안에 노드를 흉내 내는 방식(kind 등)은 가볍지만 노드 OS·커널·네트워크가 호스트와 공유되어 kubeadm 부트스트랩, 커널 eBPF, L2 네트워크를 실제처럼 다루기 어렵다.

**동작**: Tart는 Apple의 Virtualization.framework를 사용해 Apple Silicon에서 arm64 VM을 실행하는 CLI다. VM 이미지를 OCI 레지스트리에서 받아 복제(`tart clone`)하고 CPU·메모리·디스크를 설정해 headless로 띄운다. 각 VM은 독립된 리눅스 커널을 가지므로 실제 노드와 같은 방식으로 kubeadm·containerd·Cilium을 올릴 수 있다.

```mermaid
flowchart LR
    subgraph HOST["macOS 호스트 = 제어 평면 도구"]
        T["tart"] 
        A["ansible-playbook"]
        H["helm · kubectl"]
        ST[".state/ (SSH 키, IP 기록)<br/>kubeconfig/"]
    end
    subgraph VMS["Tart VM = 런타임만"]
        N["Ubuntu 24.04 arm64<br/>containerd · kubelet · Cilium · Pod"]
    end
    T -->|"clone / set / run"| VMS
    A -->|"SSH (부트스트랩 때만)"| VMS
    H -->|"API :6443"| VMS
```

**왜 호스트 제어 / VM 런타임으로 나누는가**
- VM은 언제든 지우고 다시 만들 수 있어야 한다. 도구와 상태(kubeconfig, 스크립트)가 VM 안에 있으면 VM을 지울 때 함께 사라진다.
- 실제 운영에서도 노드에 SSH로 들어가 `kubectl`을 치지 않고 외부에서 API로 제어한다. 같은 습관을 로컬에서 유지한다.
- VM 메모리를 워크로드에만 쓴다. VM 크기 합계는 `infra/cluster/clusters.conf:4-14`에 있고 `00-preflight.sh`가 물리 RAM 예산을 넘으면 실패시킨다.

**이 저장소**: `infra/cluster/scripts/00-preflight.sh` ~ `05-addons.sh`, 규칙은 `CLAUDE.md` §2-3. 알려진 약점으로 Tart NAT는 DHCP라 VM IP가 바뀔 수 있고 kubeadm 인증서가 IP에 묶여 있다. 이를 감지하는 드리프트 검사가 `infra/cluster/README.md` "IP 드리프트" 절에 있다.

---

## 10. Zero-Trust (Phase 3 계획 — 코드 없음)

> 이 절의 내용은 `DEVELOPMENT_PLAN.md:181-192`의 계획이다. `secops/` 디렉토리는 아직 없다. 현재 구현된 보안 조치는 10.6에 따로 적는다.

**전제**: "클러스터 안이면 믿는다"를 버린다. 모든 통신은 누가 누구에게 무엇을 하는지 명시적으로 허용된 것만 통과한다.

```mermaid
flowchart LR
    DEV["매니페스트 / 이미지"] --> SCAN["이미지 스캔<br/>알려진 CVE 탐지"]
    SCAN --> ADM["Admission 제어 (Gatekeeper)<br/>정책 위반 리소스 거부"]
    ADM --> RUN["실행 중인 Pod"]
    RUN --> NP["NetworkPolicy<br/>Ingress + Egress 화이트리스트"]
    RUN --> MTLS["mTLS<br/>상호 인증 + 암호화"]
    RUN --> VAULT["Vault 동적 시크릿<br/>수명이 짧은 자격증명"]
```

### 10.1 NetworkPolicy의 Ingress/Egress 대칭

기본적으로 Kubernetes의 Pod는 서로 모두 통신할 수 있다. NetworkPolicy로 허용 목록을 만든다. 흔한 실수는 수신(Ingress)만 열고 송신(Egress)을 잊는 것이다. Egress 정책을 한 번 적용하면 명시하지 않은 송신은 전부 막히므로 **DNS(kube-dns :53)** 가 막혀 서비스 이름을 풀지 못하게 된다. A→B 통신이 되려면 A의 Egress와 B의 Ingress, 그리고 A의 DNS Egress가 모두 열려 있어야 한다. 이 프로젝트는 이를 규칙으로 고정했다(`CLAUDE.md` §2-4).

### 10.2 mTLS

일반 TLS는 클라이언트가 서버만 검증한다. mTLS는 서버도 클라이언트 인증서를 검증하므로 "이 요청이 정말 order-payment-service에서 왔는가"를 네트워크 위치가 아니라 인증서로 확인한다. 서비스 메시(계획: Istio)는 이를 애플리케이션 수정 없이 프록시에서 처리한다. `STRICT` 모드는 평문을 거부하므로, 메시 밖에 있는 헬스체크·DB·레거시 통신이 끊기는지 적용 즉시 확인해야 한다.

### 10.3 OPA Gatekeeper (Admission 제어)

API 서버는 리소스를 저장하기 전에 admission webhook에 물어볼 수 있다. Gatekeeper는 Rego로 쓴 정책(`ConstraintTemplate`)과 적용 대상(`Constraint`)을 받아 위반 리소스를 **생성 시점에 거부**한다. 계획된 제약은 `:latest` 태그 금지, 필수 라벨, 특권 컨테이너 금지다(`DEVELOPMENT_PLAN.md:190`).

### 10.4 Vault 동적 시크릿

고정 DB 비밀번호는 유출되면 교체 전까지 계속 유효하다. Vault의 database secrets engine은 요청이 올 때마다 DB에 임시 계정을 만들어 TTL과 함께 발급하고, 만료되면 계정을 회수한다. 유출 피해가 TTL로 제한되고 누가 어떤 자격증명을 받았는지 추적할 수 있다.

### 10.5 이미지 스캔

컨테이너 이미지는 OS 패키지와 라이브러리를 포함하므로 알려진 취약점(CVE)을 함께 싣고 온다. 스캐너(계획: Trivy)는 이미지 내용물을 취약점 DB와 대조한다. 탐지 도구이지 수정 도구가 아니므로, 베이스 이미지 고정·갱신 절차와 함께 써야 의미가 있다.

### 10.6 지금 구현되어 있는 것

| 조치 | 위치 |
|---|---|
| Non-root 실행 `USER 10001` | `services/Dockerfile.template:60`, `infra/k8s/base/order-payment-service/deployment.yaml:30-31` |
| `readOnlyRootFilesystem`, `allowPrivilegeEscalation: false`, seccomp | `infra/k8s/base/order-payment-service/deployment.yaml:101-108` |
| Pod Security Admission: enforce=baseline, audit/warn=restricted | `infra/data-ha/namespaces/namespaces.yaml:12-14` |
| 에이전트 다운로드 sha256 검증 | `services/Dockerfile.template:12,15,20,23` |
| `:latest` 금지(모든 이미지 태그 고정) | Part 2 표 참조 |
| 시크릿은 스크립트가 런타임에 생성, Git 미포함 | `infra/data-ha/scripts/create-secrets.sh` |
| 입장 토큰 HMAC 검증, Nginx TLS 종료 | `services/edge-gateway/`, `infra/k8s/base/edge-gateway/nginx.conf:54` |

아직 없는 것: NetworkPolicy(기본 허용 상태), mTLS, Kafka 리스너 암호화(현재 PLAIN, `docs/platform-contract.md:65`), Gatekeeper, Vault, 이미지 스캔 실행, 사용자 인증(Keycloak OIDC).

---

## 11. 관측성

### 11.1 세 가지 신호

| 신호 | 답하는 질문 | 특성 |
|---|---|---|
| Metrics | "지금 얼마나 / 추세가 어떤가" | 숫자 시계열. 저렴하고 알림에 적합. 개별 요청은 안 보인다 |
| Logs | "그 시점에 무슨 일이 있었나" | 사건 단위 기록. 상세하지만 양이 많다 |
| Traces | "이 요청 하나가 어디서 시간을 썼나" | 요청이 서비스들을 거친 경로와 구간별 시간(span) |

세 신호는 같은 `trace_id`로 연결될 때 가치가 커진다. 메트릭에서 이상을 발견 → 해당 시간대 trace를 찾고 → 그 trace_id로 로그를 조회한다.

### 11.2 W3C Trace Context와 OpenTelemetry

**문제**: 요청이 여러 서비스를 거치면 각 서비스의 로그는 서로 무관한 줄들로 흩어진다.

**동작**: 첫 서비스가 trace ID를 만들고 호출할 때마다 HTTP 헤더로 넘긴다. W3C 표준 헤더 `traceparent`의 형식은 `버전-traceId(32 hex)-부모 spanId(16 hex)-플래그`다. 각 서비스는 받은 trace ID를 유지한 채 자기 span을 만들고 다음 호출에 다시 실어 보낸다. OpenTelemetry는 이 계측·전파·내보내기(OTLP)를 벤더 중립으로 표준화한 프로젝트이고, Java에서는 `-javaagent`로 붙이면 코드 수정 없이 HTTP·JDBC·Kafka 클라이언트가 자동 계측된다.

비동기 구간이 어렵다. Kafka를 거치면 HTTP 헤더가 없으므로 메시지 헤더나 본문에 trace context를 실어야 한다. Outbox는 한 단계 더 끊긴다. 요청 스레드가 아니라 릴레이가 나중에 발행하기 때문이다.

```mermaid
sequenceDiagram
    participant G as edge-gateway
    participant O as order-payment
    participant DB as outbox 테이블
    participant K as Kafka
    participant L as settlement-ledger
    G->>O: HTTP + traceparent 헤더
    O->>DB: outbox 행 저장 (envelope.traceparent에 요청 시점 값 보관)
    Note over DB,K: 릴레이가 나중에 발행 — 요청 스레드와 다른 시점
    DB-->>K: 이벤트 발행 (envelope에 traceparent 포함)
    K->>L: 소비 → 같은 trace로 이어 붙일 수 있다
```

**이 저장소**
- Envelope에 `traceparent` 필드 — `docs/platform-contract.md:95`, `services/common/src/main/java/com/devops/ticketing/common/trace/Traceparents.java`
- Micrometer Tracing(OTel 브리지) 의존성 — 각 서비스 `build.gradle.kts`(예: `services/order-payment-service/build.gradle.kts:19`)
- OTel Java agent를 이미지에 포함(기본 off) — `services/Dockerfile.template:10`, 활성화 컴포넌트 `infra/k8s/components/apm-agents/kustomization.yaml`
- 로그는 JSON이며 `trace_id`, `span_id` 필드를 포함 — `services/README.md` §7
- 수집 쪽(Collector, Tempo, Loki, Prometheus, Grafana)은 Phase 4 계획이며 파일이 없다. 따라서 "전 구간 trace 연결"은 목표(미측정)이다.

### 11.3 eBPF 플로우 가시성 (Hubble)

애플리케이션 계측은 계측한 코드만 보여 준다. Hubble은 Cilium의 eBPF 데이터패스에서 패킷 흐름을 관찰하므로 애플리케이션 수정 없이 "어떤 Pod가 어떤 Pod에 연결했고 허용/차단(DROPPED)됐는지"를 보여 준다. NetworkPolicy가 무엇을 막았는지 확인하는 데 특히 유용하다. — `infra/cluster/helm-values/cilium-common.yaml:19-40`(Hubble relay·UI·메트릭 활성화 설정)

### 11.4 APM 에이전트 (Scouter XLog)

APM 에이전트는 JVM에 `-javaagent`로 붙어 바이트코드를 계측하고, 요청(트랜잭션)별 응답 시간·SQL·활성 스레드·힙/GC를 수집한다. Scouter의 XLog는 가로축이 종료 시각, 세로축이 응답 시간인 산점도에 요청 하나를 점 하나로 찍는다. 평균에 묻히는 느린 요청 무리나 일정 간격의 지연 같은 패턴이 눈에 보인다. 분산 추적이 "서비스 사이"를 본다면 APM은 "JVM 하나의 안쪽"을 본다.

**이 저장소**: 에이전트를 이미지에 포함 — `services/Dockerfile.template:13`. 로컬 수집 서버(선택 프로파일) — `services/docker-compose.local.yml:97-102`. K8s용 서버 배포는 Phase 4 계획이다.

### 11.5 RED / USE, SLI / SLO / Error budget

| 방법 | 대상 | 지표 |
|---|---|---|
| RED | 요청을 처리하는 서비스 | Rate(요청률), Errors(오류율), Duration(지연 분포) |
| USE | 자원(CPU, 메모리, 커넥션 풀, 디스크) | Utilization(사용률), Saturation(포화·대기열), Errors |

- **SLI**: 측정하는 지표. 예) "성공한 요청 비율", "p95 지연".
- **SLO**: SLI에 대한 목표. 예) "30일간 성공률 99.9%".
- **Error budget**: `1 − SLO`. 허용된 실패량이다. 소진 속도(burn rate)가 빠르면 알림을 보내고, 예산이 남아 있으면 배포 속도를 낸다는 식으로 신뢰성과 변경 속도 사이의 결정을 숫자로 한다.

**이 저장소**: 애플리케이션이 `/actuator/prometheus`로 메트릭을 노출한다(`docs/platform-contract.md:109`). 대시보드·알림 규칙은 Phase 4 계획이다.

---

## 12. SRE: 부하 테스트와 Chaos Engineering (Phase 5 계획 — 코드 없음)

### 12.1 부하 테스트의 모양

```mermaid
flowchart LR
    subgraph SPIKE["Spike"]
        S1["짧은 시간에 급증 → 급감"]
    end
    subgraph SOAK["Soak"]
        S2["중간 부하를 장시간 유지"]
    end
    subgraph STRESS["Stress"]
        S3["한계가 드러날 때까지 단계적 증가"]
    end
    SPIKE --> Q1["오토스케일·대기열·캐시가<br/>급증을 버티는가"]
    SOAK --> Q2["메모리 누수 · 커넥션 누수 ·<br/>GC 악화가 있는가"]
    STRESS --> Q3["어디가 먼저 포화되는가"]
```

모양이 다르면 찾는 결함이 다르다. 플래시 세일은 spike가 본질이고, JVM 힙·커넥션 풀 문제는 soak에서만 드러난다. 처리량만 보지 않고 **정합성 불변식**(판매 수 ≤ 재고, 결제 수 = 주문 수, 원장 차대 일치)을 부하 후에 검증해야 한다. 계획된 시나리오는 `DEVELOPMENT_PLAN.md:211-215`에 있다.

### 12.2 Chaos Engineering

"장애가 나면 복구된다"는 설계상의 주장일 뿐이다. Chaos Engineering은 ① 정상 상태를 지표로 정의하고 ② 가설을 세우고("primary를 죽여도 30초 안에 쓰기가 복구된다") ③ 장애를 의도적으로 주입하고 ④ 지표로 가설을 확인한다. 영향 범위를 제한하고 측정 수단(관측성)이 먼저 있어야 한다. 그래서 이 프로젝트는 Phase 4(관측) 뒤에 Phase 5를 둔다. 계획된 실험은 Pod kill, 네트워크 지연, CNPG primary 강제 종료다(`DEVELOPMENT_PLAN.md:216-219`).

### 12.3 지금 있는 검증 수단

부하 도구는 없지만 동시성 불변식을 검증하는 Testcontainers 통합 테스트가 작성되어 있다(예: `InventoryConcurrencyIT` — 100 스레드 / 재고 40에서 정확히 40건 성공을 기대). 목록은 `services/README.md` §6에 있다. `PROGRESS.md:14` 기준으로 단위 테스트 35/35 통과만 기록되어 있고 **통합 테스트는 미실행**이다.

---

# Part 2 — 기술 스택

## 계층도

실선 테두리 = 코드 존재, 점선 테두리 = 계획만.

```mermaid
flowchart TB
    subgraph L9["SRE 도구"]
        TC["Testcontainers 2.0.5"]
        K6["k6"]:::plan
        CM["Chaos Mesh"]:::plan
    end
    subgraph L8["관측성"]
        MIC["Micrometer + Actuator"]
        OTA["OTel Java agent 2.34.0"]
        SCA["Scouter agent 2.21.3"]
        HUB["Hubble"]
        PROM["Prometheus · Loki · Tempo · Grafana"]:::plan
    end
    subgraph L7["보안"]
        HARD["Non-root · RO rootfs · PSA"]
        HMAC["HMAC 입장 토큰 · TLS 종료"]
        CERT["cert-manager v1.21.3 (prod)"]
        ZT["Vault · Gatekeeper · Istio mTLS<br/>CiliumNetworkPolicy · Keycloak · Trivy"]:::plan
    end
    subgraph L6["패키징 · 배포"]
        GR["Gradle 8.14.3"]
        DK["멀티스테이지 Dockerfile · Compose"]
        KU["Kustomize base/overlay · Helm"]
        GO["ArgoCD · Argo Rollouts · Harbor · CI"]:::plan
    end
    subgraph L5["언어 · 프레임워크"]
        JV["Java 21 · Spring Boot 3.5.16 · Spring Cloud 2025.0.3"]
        NG["Nginx + Spring Cloud Gateway"]
        RS["Redisson 3.52.0 · Resilience4j 2.3.0"]
    end
    subgraph L4["메시징"]
        KF["Kafka 4.3.2 KRaft (Strimzi 1.3.1)"]
    end
    subgraph L3["데이터"]
        PG["PostgreSQL 17.11 (CNPG)"]
        RD["Redis 7.4.12 + Sentinel"]
        MN["MinIO (백업 대상)"]
    end
    subgraph L2["네트워킹"]
        CI["Cilium 1.20.5<br/>kube-proxy 대체 · VXLAN · LB-IPAM · L2"]
    end
    subgraph L1["플랫폼"]
        K8["Kubernetes v1.35.11 (kubeadm) · containerd"]
        AN["Ansible · 셸 스크립트"]
        TA["Tart VM · Ubuntu 24.04 arm64"]
    end
    L9 --> L8 --> L7 --> L6 --> L5 --> L4 --> L3 --> L2 --> L1
    classDef plan stroke-dasharray: 5 5,fill:#f5f5f5,color:#666
```

## 버전 근거에 대한 주의

- `docs/platform-contract.md:38-47`은 계약상의 버전 표이고, 아래 표는 가능한 한 **실제로 그 버전을 사용하는 파일**을 근거로 든다.
- 같은 기술이 로컬(Compose)과 K8s에서 다른 버전으로 고정된 경우가 있다. 숨기지 않고 둘 다 적는다.

| 기술 | K8s 매니페스트 | 로컬 Compose | 비고 |
|---|---|---|---|
| PostgreSQL | 17.11 (`infra/data-ha/base/cnpg/cluster.yaml:14`) | 17.12-alpine (`services/docker-compose.local.yml:21`) | 패치 버전 차이 |
| Kafka | 4.3.2 (`infra/data-ha/base/kafka/kafka.yaml:12`) | 4.4.0 (`services/docker-compose.local.yml:57`) | 마이너 버전 차이 |
| Nginx | 1.28.0-alpine (`infra/k8s/base/edge-gateway/deployment.yaml:119`) | 1.31.7-alpine3.24 (`services/docker-compose.local.yml:105`) | `README.md:34`·`DEVELOPMENT_PLAN.md:30`의 "Nginx 1.24" 표기는 실제 파일과 다르다 |
| Redis | 7.4.12 (`infra/data-ha/base/redis/statefulset.yaml:45`) | 7.4.12-alpine (`services/docker-compose.local.yml:42`) | 일치. 단 로컬은 standalone, K8s는 Sentinel |
| Scouter | agent 2.21.3 (`services/Dockerfile.template:13`) | server 2.17.1 (`services/docker-compose.local.yml:99`) | 에이전트와 서버 버전이 다르다 |

---

## 2.1 언어 · 프레임워크

| 기술 | 고정 버전 (근거) | 역할 | 선택 이유 | 대안과 트레이드오프 | 상태 |
|---|---|---|---|---|---|
| Java (Eclipse Temurin) | 21 — toolchain `services/build.gradle.kts:30`; 이미지 `21.0.13_9` `services/Dockerfile.template:5-6` | 7개 서비스 구현 언어·런타임 | LTS 버전, 국내 미들웨어/백엔드 직무의 주류 | Go: 이미지·메모리가 작지만 Spring 생태계(Actuator, Kafka, 트랜잭션 추상화)와 JVM APM 시연 불가. Kotlin: 간결하지만 직무 연관성은 Java가 직접적 | ✅ |
| Spring Boot | 3.5.16 — `services/gradle/libs.versions.toml:2` | 웹·JDBC·Actuator·설정 자동 구성 | 사실상 표준, Micrometer·graceful shutdown 내장 | Quarkus/Micronaut: 기동이 빠르지만 Scouter 등 기존 APM 자료와의 연결이 약하다 | ✅ |
| Spring Cloud (Gateway) | 2025.0.3 — `services/gradle/libs.versions.toml:4`; 의존성 `services/edge-gateway/build.gradle.kts:7` | L7 라우팅, Redis rate limiter, 서킷브레이커, 입장 토큰 필터 | 필터를 Java로 작성할 수 있어 HMAC 검증을 게이트웨이에 넣기 쉽다 | Nginx만 사용(Lua/njs 필요), Envoy/Kong: 성능·기능은 좋지만 커스텀 로직의 언어가 달라진다 | ✅ |
| Nginx (unprivileged) | K8s 1.28.0-alpine — `infra/k8s/base/edge-gateway/deployment.yaml:119`; 로컬 1.31.7 — `services/docker-compose.local.yml:105` | TLS 종료, IP 기준 rate limit, SCG 앞단 프록시(같은 Pod) | WEB/WAS 2계층 미들웨어 구성을 보여 주기 위함. non-root 이미지 | Ingress Controller/Gateway API: K8s 표준이지만 Nginx 설정을 직접 다루는 미들웨어 역량이 드러나지 않는다. 사이드카 구성이라 Nginx와 SCG를 따로 스케일할 수 없다 | ✅ |
| 내장 서블릿 컨테이너 (Tomcat) | 미고정 — Spring Boot BOM이 관리 (`spring-boot-starter-web`, 예: `services/order-payment-service/build.gradle.kts:7`) | 6개 MVC 서비스의 WAS | Boot 기본값 | edge-gateway만 WebFlux(Netty)다. 나머지를 WebFlux로 하면 JDBC 블로킹 호출과 맞지 않는다 | ✅ |
| Redisson | 3.52.0 — `services/gradle/libs.versions.toml:5` | 예약 ID 단위 분산 락 (inventory-lock) | 락 TTL 자동 연장, Sentinel 지원 | 직접 `SET NX PX` + Lua 해제(catalog 뮤텍스는 이 방식): 의존성이 없지만 연장 로직을 직접 써야 한다. DB 락(`SELECT … FOR UPDATE`): 추가 인프라가 없지만 DB 커넥션을 점유한다 | ✅ |
| Resilience4j | 2.3.0 — `services/gradle/libs.versions.toml:6` | 재고 서비스 호출의 Retry / CircuitBreaker | 라이브러리 수준이라 메시 없이 동작 | 서비스 메시(Istio)의 서킷브레이커: 코드 수정이 없지만 Phase 3 전에는 없다 | ✅ |
| Flyway | 미고정 — Spring Boot BOM 관리 (`services/order-payment-service/build.gradle.kts:15-16`) | DB 스키마 마이그레이션(SQL 파일 버전 관리) | SQL 그대로 쓰므로 파티션·트리거 정의에 적합 | Liquibase: 롤백·다중 포맷 지원이 있지만 설정이 더 무겁다 | ✅ |
| Spring JDBC | 미고정 — BOM 관리 (`spring-boot-starter-jdbc`, 예: `services/order-payment-service/build.gradle.kts:10`) | DB 접근 | `SKIP LOCKED`, `ON CONFLICT` 등 SQL을 직접 제어 | JPA/Hibernate: 생산성이 높지만 이 프로젝트의 핵심인 락·제약 SQL이 가려진다 | ✅ |

## 2.2 데이터

| 기술 | 고정 버전 (근거) | 역할 | 선택 이유 | 대안과 트레이드오프 | 상태 |
|---|---|---|---|---|---|
| PostgreSQL | 17.11 — `infra/data-ha/base/cnpg/cluster.yaml:14` | 주문·재고·원장·감사·카탈로그의 정본 저장소 (DB 5개, `docs/platform-contract.md:71-75`) | 선언적 파티셔닝, deferred constraint trigger, `SKIP LOCKED` | MySQL 8: 널리 쓰이지만 원장 불변식에 쓴 deferred constraint가 없다 | ✅ |
| CloudNativePG | 차트 0.29.2 — `infra/data-ha/scripts/_common.sh:9`; 오퍼레이터 1.30.2 — `docs/platform-contract.md:42` (계약 문서에만 기재) | PostgreSQL 복제 구성·failover·`-rw`/`-ro` Service 관리 | K8s API만으로 동작하는 오퍼레이터, `Database`·`ScheduledBackup` CRD | Patroni/Zalando operator: 성숙하지만 구성요소가 더 많다. 직접 StatefulSet: failover 로직을 직접 구현해야 한다 | ✅ |
| Barman Cloud Plugin | 차트 0.9.0 — `infra/data-ha/scripts/_common.sh:11` | prod WAL 아카이브·베이스 백업 | CNPG의 in-tree 백업 방식이 deprecated라 플러그인으로 전환 (`infra/data-ha/operators/install.sh:31`) | 볼륨 스냅샷 백업: CSI 스냅샷이 필요한데 local-path에는 없다 | ✅ (prod 전용) |
| Redis | 7.4.12 — `infra/data-ha/base/redis/statefulset.yaml:45` | 대기열 ZSET, 재고 카운터, 캐시, rate limit, 락 | 단일 스레드 + Lua 원자성이 재고 차감에 맞다 | Valkey: 호환 포크. Redis Cluster: 수평 확장이 되지만 다중 키 Lua에 해시 슬롯 제약이 생긴다 | ✅ |
| Redis Sentinel | Redis와 같은 이미지 — `infra/data-ha/base/redis/statefulset.yaml:91`; quorum 2 — `infra/data-ha/base/redis/scripts/init.sh:39` | master 감시·자동 failover·클라이언트에 master 주소 제공 | 데이터가 한 노드에 들어가는 규모라 샤딩이 필요 없다 | Redis Cluster(위와 같음). 오퍼레이터 사용: 편하지만 부트스트랩 과정을 직접 다루지 못한다. 비동기 복제라 failover 시 쓰기 유실 가능 | ✅ |
| MinIO | `RELEASE.2025-10-15T17-29-55Z` — `infra/data-ha/minio/statefulset.yaml:32` | CNPG 백업을 받는 S3 호환 저장소 (platform 클러스터) | 로컬에서 S3 API를 쓸 수 있다 | 커뮤니티 에디션 유지보수 중단 상태라 보안 패치가 없다(`infra/data-ha/README.md` §9). 대안 Garage/SeaweedFS | ✅ |
| local-path-provisioner | v0.0.38 — `infra/cluster/scripts/lib.sh:21` | 기본 StorageClass (노드 로컬 디스크) | VM 환경에서 가장 단순 | 볼륨이 노드에 묶인다. 노드를 잃으면 그 노드의 데이터도 잃는다. Longhorn/Rook: 복제되지만 메모리 예산이 크다 | ✅ |

## 2.3 메시징

| 기술 | 고정 버전 (근거) | 역할 | 선택 이유 | 대안과 트레이드오프 | 상태 |
|---|---|---|---|---|---|
| Apache Kafka (KRaft) | 4.3.2 — `infra/data-ha/base/kafka/kafka.yaml:12`; metadataVersion 4.3-IV0 — 같은 파일 `:13` | Outbox 이벤트 버스, Saga 보상, 원장·알림 fan-out | 파티션 키로 주문 단위 순서 보장, consumer group으로 서비스별 독립 소비, 로그 보존으로 재처리 가능 | RabbitMQ Quorum Queue(계획서에 대안으로 언급, `DEVELOPMENT_PLAN.md:158`): 라우팅·지연 큐가 쉽지만 소비 후 메시지가 사라져 재처리·다중 구독 모델이 다르다 | ✅ |
| Strimzi | 차트 1.3.1 — `infra/data-ha/scripts/_common.sh:10` | Kafka 클러스터·노드 풀·토픽을 CRD로 관리 | 토픽을 `KafkaTopic` CR로 Git에 선언, 롤링 재시작 자동화 | 직접 StatefulSet: KRaft 쿼럼 설정·롤링 순서를 직접 관리해야 한다 | ✅ |
| Spring for Apache Kafka | 미고정 — BOM 관리 (`services/order-payment-service/build.gradle.kts:11`) | 프로듀서·리스너, retry/DLQ 라우팅 | Boot 통합, Observation으로 trace 전파 | Kafka Streams: 스트림 처리에는 좋지만 이 용도에는 과하다 | ✅ |
| 프로듀서 설정 | `acks: all` — `services/common/src/main/resources/platform-common.yml:15`; `enable.idempotence: true` — `:19` | 승인된 메시지의 내구성, 재전송 중복 방지 | Outbox의 at-least-once 전제 | `acks=1`: 지연이 낮지만 리더 장애 시 유실 | ✅ |

## 2.4 플랫폼 · Kubernetes

| 기술 | 고정 버전 (근거) | 역할 | 선택 이유 | 대안과 트레이드오프 | 상태 |
|---|---|---|---|---|---|
| Tart | 미고정 (CLI 존재만 검사 — `infra/cluster/scripts/00-preflight.sh:13`) | Apple Silicon에서 arm64 VM 실행 | Virtualization.framework 기반, OCI 이미지로 VM 배포 | kind/k3d: 가볍지만 노드가 컨테이너라 kubeadm·L2·커널 수준 실습이 제한된다. Lima/UTM/Multipass: 가능하지만 스크립트 자동화 경험은 Tart에 축적되어 있다. DHCP라 IP 고정 불가 | ✅ |
| Ubuntu (VM 이미지) | `ghcr.io/cirruslabs/ubuntu:24.04` — `infra/cluster/scripts/lib.sh:17` | 노드 OS | Tart 공식 제공 arm64 이미지 | 이미지에 공개 기본 계정이 있어 부트스트랩 직후 비밀번호 로그인을 끈다(`infra/cluster/README.md`) | ✅ |
| Kubernetes (kubeadm) | v1.35.11, 패키지 1.35.11-1.1 — `infra/cluster/ansible/group_vars/all.yml:6-7` | 4개 클러스터(platform/dev/staging/prod)의 오케스트레이션 | control-plane 구성 과정을 직접 다룬다 | k3s: 설치가 쉽고 가볍지만 구성요소가 묶여 있다. 매니지드(EKS 등): 비용이 들고 로컬에서 돌릴 수 없다. control-plane이 클러스터당 1대라 CP 자체는 HA가 아니다(`infra/cluster/clusters.conf:4-14`) | ✅ |
| containerd | 미고정 (패키지 버전 지정 없음 — `infra/cluster/ansible/roles/containerd/tasks/main.yml`); pause 3.10.1 — `infra/cluster/ansible/group_vars/all.yml:9` | 컨테이너 런타임(CRI) | kubeadm 기본 조합 | CRI-O: 동등한 대안 | ✅ |
| Ansible | 미고정 | VM 내부 구성(패키지, containerd, kubeadm init/join) | 멱등 태스크, 에이전트 불필요 | 셸 스크립트만: 멱등성을 직접 보장해야 한다. cloud-init: 최초 1회만 실행 | ✅ |
| metrics-server | v0.9.1 — `infra/cluster/scripts/lib.sh:22` | HPA·`kubectl top`의 자원 메트릭 공급 | HPA의 전제 조건 | Prometheus Adapter: 커스텀 메트릭 HPA가 가능하지만 Prometheus가 먼저 필요하다 | ✅ |
| Terraform | 미고정 | (계획) 네임스페이스·Quota·RBAC 선언 | — | — | ⬜ |

클러스터 규모: `infra/cluster/clusters.conf:4-14` (core 프로파일 9 VM, full 11 VM).

## 2.5 네트워킹

| 기술 | 고정 버전 (근거) | 역할 | 선택 이유 | 대안과 트레이드오프 | 상태 |
|---|---|---|---|---|---|
| Cilium (CNI) | 1.20.5 — `infra/cluster/scripts/lib.sh:20` | Pod 네트워크, IPAM(cluster-pool) | eBPF 데이터패스, Hubble, L7 정책까지 한 제품 | Calico: 성숙하고 가볍다. Flannel: 가장 단순하지만 NetworkPolicy가 없다. Cilium은 에이전트 메모리를 더 쓴다 | ✅ |
| kube-proxy replacement | `kubeProxyReplacement: true` — `infra/cluster/helm-values/cilium-common.yaml:3` | Service 로드밸런싱을 eBPF로 처리 | iptables 규칙 체인 제거 | kube-proxy(iptables/IPVS): 기본값이라 문제 해결 자료가 많다 | ✅ |
| VXLAN 터널 | `routingMode: tunnel`, `tunnelProtocol: vxlan` — `infra/cluster/helm-values/cilium-common.yaml:4-5` | 노드 간 Pod 트래픽 캡슐화 | 하부 네트워크(Tart NAT)에 라우팅 설정이 필요 없다 | native routing: 캡슐화 오버헤드가 없지만 하부 네트워크가 Pod CIDR을 알아야 한다 | ✅ |
| LB-IPAM + L2 announcement | `l2announcements.enabled: true` — `infra/cluster/helm-values/cilium-common.yaml:13-14`; 정책 `infra/cluster/manifests/l2-announcement-policy.yaml:3-4`; 풀 `infra/cluster/networks.conf:3-6` | `type: LoadBalancer`에 Tart NAT 대역 IP 할당 + ARP 응답 | 별도 구성요소 없이 Cilium만으로 해결 | MetalLB: 같은 기능의 표준 선택지지만 구성요소가 하나 늘어난다. L2 방식은 IP당 한 노드가 트래픽을 받는다 | ✅ |
| CiliumNetworkPolicy (L3/L4/L7) | — | (계획) 서비스 간 양방향 화이트리스트 | — | — | ⬜ |
| Istio | 미고정 | (계획) STRICT mTLS, DestinationRule 서킷브레이커 | — | Cilium 자체 상호 인증 기능과 역할이 겹친다. 사이드카는 Pod당 메모리를 더 쓴다 | ⬜ |

## 2.6 패키징 · 배포

| 기술 | 고정 버전 (근거) | 역할 | 선택 이유 | 대안과 트레이드오프 | 상태 |
|---|---|---|---|---|---|
| Gradle (Kotlin DSL, 멀티모듈) | 8.14.3 — `services/gradle/wrapper/gradle-wrapper.properties:3` | 8개 모듈(7 서비스 + common) 빌드, Version Catalog로 버전 단일 관리 | 모듈 간 의존성·공통 설정 공유 | Maven: 더 단순하고 익숙하지만 멀티모듈 공통 설정이 장황하다 | ✅ |
| 멀티스테이지 Dockerfile | syntax 1.7 — `services/Dockerfile.template:1`; `USER 10001` — `:60` | agents → build → runtime 3단계, 레이어 추출, non-root | 빌드 도구를 런타임 이미지에서 제외, 템플릿 하나로 7개 생성(`services/regen-dockerfiles.sh`) | Jib/Buildpacks: Dockerfile이 없어도 되지만 에이전트 번들링과 sha256 검증 과정을 드러내기 어렵다. JRE 이미지는 distroless보다 크다 | ✅ (docker build 미실행, `PROGRESS.md:14`) |
| Docker Compose | 미고정 (v2 문법 — `services/docker-compose.local.yml:1`) | 로컬 통합 기동(서비스 7 + PG/Redis/Kafka) | 클러스터 없이 전체 흐름 확인 | 로컬은 Redis standalone이라 Sentinel 경로는 검증되지 않는다 | ✅ |
| Kustomize | 미고정 (`kubectl kustomize` 사용) | base + overlays(dev/staging/prod), 선택 컴포넌트(apm-agents) | 템플릿 없이 환경 차이만 패치 | Helm 차트 직접 작성: 배포 단위 버전 관리가 되지만 템플릿 문법이 YAML을 가린다 | ✅ |
| Helm | 미고정 (CLI); 차트 버전은 각 항목에 고정 | 서드파티 설치(Cilium, CNPG, Strimzi, cert-manager) | 업스트림이 차트로 배포 | — | ✅ |
| 이미지 레지스트리 | `registry.local:5000` 기본값 (`docs/platform-contract.md:110`) | 서비스 이미지 저장 | — | Harbor로 전환 계획. 레지스트리 자체를 설치하는 코드는 없다 | ⬜ (Harbor) |
| CI (GitHub Actions / Jenkins) | 미고정 | (계획) Lint → Test → Trivy → Push | — | `infra/cicd/` 없음 | ⬜ |
| ArgoCD / Argo Rollouts | 미고정 | (계획) GitOps 동기화, Canary 자동 롤백 | — | 현재 배포는 `kubectl apply -k` 스크립트 | ⬜ |

## 2.7 보안

| 기술 | 고정 버전 (근거) | 역할 | 선택 이유 | 대안과 트레이드오프 | 상태 |
|---|---|---|---|---|---|
| 컨테이너 하드닝 | — (`infra/k8s/base/order-payment-service/deployment.yaml:30-31,101-108`) | non-root, read-only rootfs, 권한 상승 금지, seccomp | 런타임 탈취 시 피해 범위 축소 | read-only rootfs는 `/tmp` emptyDir가 필요하다 | ✅ |
| Pod Security Admission | K8s 내장 — `infra/data-ha/namespaces/namespaces.yaml:12-14` | 네임스페이스 수준 Pod 보안 기준 | 추가 설치 없음 | enforce는 baseline까지만. restricted 상향은 런타임 검증 후로 미뤘다 | ✅ |
| HMAC 입장 토큰 | — (`services/common/src/main/java/com/devops/ticketing/common/security/AdmissionToken.java`) | 대기열 우회 차단 | 검증에 저장소 조회가 필요 없다 | 대칭 키라 발급자·검증자가 같은 시크릿을 공유한다. JWT(비대칭): 키 분리가 되지만 이 용도에는 과하다. 사용자 인증은 아니다 | ✅ |
| TLS 종료 (Nginx) | TLSv1.2/1.3 — `infra/k8s/base/edge-gateway/nginx.conf:54` | 외부 구간 암호화 | — | 자체 서명 인증서(`infra/k8s/scripts/create-edge-tls.sh`). 클러스터 내부는 평문 | ✅ |
| cert-manager | 차트 v1.21.3 — `infra/data-ha/scripts/_common.sh:12` | Barman 플러그인용 인증서 발급 (prod) | 플러그인의 필수 의존성 | 현재는 이 용도로만 쓴다 | ✅ (prod 전용) |
| K8s Secret + 생성 스크립트 | — (`infra/data-ha/scripts/create-secrets.sh`) | DB·Redis 비밀번호, HMAC 키 | Git에 평문을 두지 않는다 | Secret은 etcd에 base64로 저장되며 고정값이다. Vault로 대체 계획 | ✅ |
| HashiCorp Vault | 미고정 | (계획) 동적 DB 자격증명, Agent Injector | — | — | ⬜ |
| OPA Gatekeeper | 미고정 | (계획) `:latest` 금지·필수 라벨·특권 금지 | — | Kyverno: 정책을 YAML로 쓴다 | ⬜ |
| Trivy / Trivy Operator | 미고정 | (계획) 이미지·파일시스템 CVE 스캔 | — | 게이트 항목으로만 정의됨(`CLAUDE.md` §4), 실행 기록 없음 | ⬜ |
| Keycloak (OIDC) | 미고정 | (계획) 사용자 인증·JWT | — | 현재 API에는 사용자 인증이 없다 | ⬜ |

## 2.8 관측성

| 기술 | 고정 버전 (근거) | 역할 | 선택 이유 | 대안과 트레이드오프 | 상태 |
|---|---|---|---|---|---|
| Spring Actuator + Micrometer (Prometheus registry) | 미고정 — BOM 관리 (`services/order-payment-service/build.gradle.kts:8,18`) | liveness/readiness, `/actuator/prometheus` 메트릭 노출 | Boot 내장 | 노출만 되어 있고 수집하는 Prometheus는 없다 | ✅ |
| Micrometer Tracing (OTel 브리지) | 미고정 — BOM 관리 (`services/order-payment-service/build.gradle.kts:19`) | 로그 MDC에 trace_id 주입, Kafka 헤더 전파 | 에이전트 없이도 trace context 유지 | OTel agent와 동시에 켜면 context가 이중이 되므로 에이전트 사용 시 끈다(`infra/k8s/components/apm-agents/kustomization.yaml:27`) | ✅ |
| OpenTelemetry Java agent | 2.34.0 — `services/Dockerfile.template:10`, sha256 `:12` | 자동 계측(HTTP·JDBC·Kafka), OTLP 내보내기 | 코드 수정 없는 계측 | 기본 off. 수신할 Collector가 없다 | ✅ (이미지 포함) |
| Scouter agent | 2.21.3 — `services/Dockerfile.template:13`, sha256 `:15` | JVM APM (XLog, 활성 서비스, 힙/GC) | 국내 미들웨어 현장에서 쓰이는 오픈소스 APM, 기반 레포의 경험 재사용 | Pinpoint/Elastic APM: 기능은 유사. OTel과 계측이 일부 겹친다 | ✅ (이미지 포함) |
| Scouter server | 2.17.1 — `services/docker-compose.local.yml:99` | 로컬 APM 수집 서버(선택 프로파일) | — | K8s 배포는 없다. 에이전트와 버전이 다르다 | ✅ (로컬만) |
| Hubble | Cilium 1.20.5에 포함 — 활성화 `infra/cluster/helm-values/cilium-common.yaml:19-40` | eBPF 플로우 가시성, 플로우 메트릭 | CNI에 내장 | 설정만 있고 클러스터 미기동 | ✅ (설정) |
| OpenTelemetry Collector | 미고정 | (계획) trace 수집·전달 | — | 엔드포인트 이름만 참조됨(`infra/k8s/components/apm-agents/kustomization.yaml:18`) | ⬜ |
| Prometheus / Alertmanager | 미고정 | (계획) 메트릭 수집·SLO 알림 | — | CNPG PodMonitor도 꺼 둠(`infra/data-ha/base/cnpg/cluster.yaml:103`) | ⬜ |
| Loki | 미고정 | (계획) 로그 수집 | — | — | ⬜ |
| Grafana Tempo | 미고정 | (계획) trace 저장소 | — | — | ⬜ |
| Grafana | 미고정 | (계획) 통합 대시보드 | — | — | ⬜ |

## 2.9 SRE 도구

| 기술 | 고정 버전 (근거) | 역할 | 선택 이유 | 대안과 트레이드오프 | 상태 |
|---|---|---|---|---|---|
| JUnit 5 + Testcontainers | Testcontainers 2.0.5 — `services/gradle/libs.versions.toml:7`; JUnit 미고정(BOM) | 실제 Redis/PostgreSQL/Kafka 컨테이너로 동시성 불변식 검증 | 목(mock)으로는 Lua·유니크 제약·`SKIP LOCKED` 동작을 검증할 수 없다 | Docker가 필요하다. 단위 테스트와 태그로 분리(`services/build.gradle.kts:44-46,56-63`). **통합 테스트 미실행** | ✅ (코드) |
| HPA / PDB | K8s 내장 — `infra/k8s/base/*/hpa.yaml`, `infra/k8s/base/*/pdb.yaml` | 자동 확장, 자발적 중단 시 최소 가용성 | — | CPU 기준 HPA만 있다. 대기열 길이 같은 커스텀 메트릭 기준은 없다 | ✅ |
| 검증 스크립트 | — (`infra/data-ha/scripts/verify.sh`, `infra/cluster/scripts/status.sh`) | 데이터 계층 Gate 1 점검, 클러스터 상태·IP 드리프트 확인 | PASS/FAIL을 명령 출력으로 남긴다 | 미실행 | ✅ (코드) |
| k6 | 미고정 | (계획) read spike / flash-sale 경합 / HPA / soak 시나리오 | — | — | ⬜ |
| Chaos Mesh | 미고정 | (계획) Pod kill, 네트워크 지연, DB primary 종료 | — | — | ⬜ |
| 런북 · 측정 보고서 | — | (계획) `sre/runbooks/`, `sre/reports/` | — | — | ⬜ |

---

## 상태 요약

```mermaid
flowchart LR
    subgraph DONE["코드 존재 (Phase 0~2) — 클러스터 실행·실측 전"]
        D1["infra/cluster<br/>Tart · kubeadm · Cilium"]
        D2["infra/data-ha<br/>CNPG · Redis Sentinel · Kafka · MinIO"]
        D3["services<br/>7개 서비스 + common"]
        D4["infra/k8s<br/>Kustomize base/overlays"]
    end
    subgraph PLAN["계획만 (Phase 3~6) — 디렉토리 없음"]
        P1["secops/<br/>Terraform · Vault · Gatekeeper · Istio · Keycloak · Trivy"]
        P2["infra/cicd/<br/>CI · Harbor · ArgoCD · Rollouts"]
        P3["observability/<br/>Collector · Prometheus · Loki · Tempo · Grafana"]
        P4["sre/ · portfolio/<br/>k6 · Chaos Mesh · 런북"]
    end
    DONE --> PLAN
```

| 구분 | 내용 | 근거 |
|---|---|---|
| 관측된 사실 | 단위 테스트 35/35 통과(Linux), 정적 검증(shellcheck, ansible syntax, helm template, kustomize, kubeconform) 통과 | `PROGRESS.md:12-14` |
| 아직 하지 않은 것 | VM/클러스터 기동, 데이터 계층 배포, Testcontainers 통합 테스트, `docker build`, `trivy` | `PROGRESS.md:12-14` |
| 목표(미측정) | Read 5,000+ RPS · p95 < 50ms, Write 1,000+ TPS, 초과판매 0건, 대사 오차 0원, failover MTTR < 30s | `PROGRESS.md:26-34` |
