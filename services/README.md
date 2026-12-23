# Ticketing Services (Phase 2)

초대규모 선착순 티켓팅 · 주문 · 결제 · 정산 MSA 7개 서비스. 인터페이스(포트/API/Redis 키/Kafka 토픽/DB)는 [`docs/platform-contract.md`](../docs/platform-contract.md)가 단일 진실 원천입니다.

- 스택: Java 21 · Spring Boot 4.0.10 · Gradle 8.14.3 멀티모듈(Version Catalog `gradle/libs.versions.toml`)
- 공통 라이브러리: [`common`](common) (이벤트 Envelope, 입장 토큰, Outbox/Relay, 멱등 Consumer, Retry/DLQ 라우팅, 에러 처리)

## 1. 모듈 그래프

```mermaid
flowchart LR
    subgraph EDGE["Edge"]
        NGINX["Nginx\nTLS 8443 / HTTP 8080"] --> GW["edge-gateway\nSCG :8081 · mgmt :9090"]
    end
    GW -->|/api/queue| Q["queue-service"]
    GW -->|/api/catalog| C["catalog-search-service\n(CQRS Read)"]
    GW -->|/api/orders| O["order-payment-service\n(Write)"]
    GW -->|/api/ledger| L["settlement-ledger-service"]
    O -->|"REST reserve/confirm\n(Resilience4j)"| I["inventory-lock-service\n(Write)"]

    Q --- R[("Redis\nZSET queue")]
    GW --- R
    C --- R
    I --- R
    C -->|read pool| PGRO[("PG RO\ncatalog")]
    C -.->|write pool: Flyway| PGRW[("PG RW")]
    I --- PGI[("PG inventory")]
    O --- PGO[("PG orders\n+ outbox")]
    L --- PGL[("PG ledger\npartitioned")]
    N["notification-audit-worker"] --- PGA[("PG audit")]

    O ==>|"outbox relay\norder.created / order.paid / payment.failed"| K{{Kafka}}
    K ==>|payment.failed| I
    I ==>|inventory.released| K
    K ==>|order.paid| L
    L ==>|ledger.posted| K
    K ==>|"all topics\n(+ .retry / .dlq)"| N

    COMMON["common\n(envelope · token · outbox · retry/dlq)"] -.-> GW & Q & I & O & L & N & C
```

| 모듈 | 역할 | 포트 (서비스/관리) |
|---|---|---|
| [`edge-gateway`](edge-gateway) | SCG: 라우팅, Redis RateLimiter, 입장 토큰 사전 검증, CircuitBreaker | 8081 / 9090 |
| [`queue-service`](queue-service) | Redis ZSET 대기열, 입장 컨트롤러, HMAC 토큰 발급 | 8080 / 8081 |
| [`catalog-search-service`](catalog-search-service) | Read 전용: Cache-Aside + XFetch + 뮤텍스, Read Replica 풀 | 8080 / 8081 |
| [`inventory-lock-service`](inventory-lock-service) | Lua 원자 차감, Redisson 락, TTL 만료 회수, 보상 Consumer | 8080 / 8081 |
| [`order-payment-service`](order-payment-service) | Idempotency-Key, Outbox, Saga, (시뮬레이션) 결제 | 8080 / 8081 |
| [`settlement-ledger-service`](settlement-ledger-service) | 복식부기 원장, 월별 파티션, 대사 | 8080 / 8081 |
| [`notification-audit-worker`](notification-audit-worker) | 멱등 감사 로그, 알림(시뮬레이션), retry → DLQ | 8080 / 8081 |

## 2. 주문 Saga

```mermaid
sequenceDiagram
    autonumber
    participant U as Client
    participant G as edge-gateway
    participant O as order-payment
    participant I as inventory-lock
    participant P as Mock Payment
    participant DB as orders DB (TX)
    participant K as Kafka
    U->>G: POST /api/orders (Idempotency-Key, X-Admission-Token)
    G->>G: HMAC + exp + eventId 바인딩 검증 (실패 403)
    G->>O: forward (+X-Ticket-Id)
    O->>DB: INSERT idempotency_keys (PK 충돌 = 중복/동시 요청)
    O->>I: POST reservations (orderId 기반 결정적 ID, 멱등)
    I-->>O: 201 reservationId / 409 매진
    O->>P: charge(orderId)  [SIMULATION]
    alt 결제 성공
        O->>I: POST reservations/{id}/confirm
        O->>DB: TX{ order + payment + outbox(order.created, order.paid) + key=COMPLETED }
        O-->>U: 201
    else 결제 실패 / confirm 실패
        O->>DB: TX{ order + payment + outbox(order.created, payment.failed) + key=COMPLETED }
        O-->>U: 402
        DB-->>K: outbox relay: payment.failed
        K->>I: payment.failed (group inventory-compensation)
        I->>I: release (Lua, 멱등) + outbox(inventory.released)
    end
    DB-->>K: outbox relay: order.paid -> settlement-ledger / notification-audit
```

멱등 규칙: 같은 키 + 같은 본문 → 저장된 응답 재생(`Idempotent-Replay: true`) · 같은 키 + 다른 본문 → **422** · 동시 같은 키 → 1건만 실행, 나머지는 완료까지 대기 후 재생(5s 초과 시 409 + `Retry-After`) · 일시 장애(재고 서비스 다운) → 키 해제 후 503, 같은 키로 재시도 가능.

## 3. Transactional Outbox 릴레이

```mermaid
flowchart LR
    subgraph TX["단일 로컬 트랜잭션"]
        A["orders / payments"] --- B["outbox rows\n(event_id = 결정적 UUID)"] --- C["idempotency_keys = COMPLETED"]
    end
    TX --> POLL
    subgraph RELAY["OutboxRelay (@Scheduled 200ms, 모든 replica)"]
        POLL["SELECT ... WHERE sent_at IS NULL\nORDER BY id LIMIT 100\nFOR UPDATE SKIP LOCKED"] --> SEND["KafkaTemplate.send\nacks=all · idempotence=true\nkey=orderId"]
        SEND --> ACK{"브로커 ack\n(순서대로 대기)"}
        ACK -->|성공 prefix| MARK["UPDATE sent_at = now()\n+ COMMIT"]
        ACK -->|첫 실패| STOP["나머지 미표시 → 다음 tick 재시도\n(실패가 끼면 순서는 보장하지 않음)"]
    end
    MARK --> TOPIC{{"order.created / order.paid / payment.failed"}}
    TOPIC --> DEDUP["Consumer: eventId 멱등\n(processed_events / audit_log UNIQUE)"]
```

`SKIP LOCKED`로 여러 인스턴스가 서로 다른 배치를 병렬 처리합니다. ack 후 COMMIT 전 크래시 시 재전송(at-least-once)되며, Consumer 멱등성이 중복을 흡수합니다.

## 4. 대기열 입장 흐름

```mermaid
flowchart TD
    E["POST /api/queue/{e}/enter"] --> LUA1["Lua enter.lua\nZADD NX score=Redis TIME(µs)\nSADD queue:active-events"]
    LUA1 --> RANK["{ticketId, rank}"]
    TICK["AdmissionScheduler (매 interval)\n활성 이벤트마다"] --> LUA2["Lua admit.lua\nSET admit-tick NX PX → 1 인스턴스만 승리\nZPOPMIN N → SADD admitted"]
    LUA2 --> ADM[("queue:{e}:admitted")]
    S["GET /status?ticketId="] --> CHK{"admitted?"}
    CHK -->|예| TOK["AdmissionToken.issue\nbase64url({eventId,ticketId,exp}).HMAC-SHA256"]
    CHK -->|아니오| POS["ZRANK+1 = 대기 순번"]
    TOK --> ORD["POST /api/orders\nX-Admission-Token"] --> GWV["edge-gateway: 서명·만료·eventId 검증\n→ 403 또는 통과"]
```

## 5. Redis 키 & Lua 흐름 (재고)

```mermaid
flowchart TD
    PG{"PostgreSQL 에<br/>확정 기록이 있나?"} -->|"있다"| OLD["기존 좌석을 돌려준다"]
    PG -->|"없다"| R["reserve.lua (원자)"]
    R --> R1{"resv:{id} 존재?"}
    R1 -->|"RESERVED/CONFIRMED"| REPLAY["code 2 (멱등 재생)"]
    R1 -->|아니오| R2{"stock:{e}:{sku} >= qty ?"}
    R2 -->|아니오| NO["code 0 → 409 (음수 불가)"]
    R2 -->|예| R3["DECRBY stock\nHSET resv:{id} (TTL = hold + grace)\nZADD resv:expiry score=expiresAt member='id|stockKey|qty'"]
    R3 --> OK["code 1 → 201"]

    CONF["confirm.lua"] -->|"ZREM member == 1 (보유자)"| CONFIRMED["status=CONFIRMED"]
    REL["release.lua / sweep.lua"] -->|"ZREM member == 1"| RESTORE["INCRBY stock (정확히 1회)"]
    CONFIRMED -. "ZREM 승자는 하나" .- RESTORE
```

확정된 예약은 PostgreSQL 저장이 끝난 뒤 Redis 에 10분만 남긴다. 그래서 예약 전에 PostgreSQL 을 먼저 본다(재고 0.2.14, [TS-139](../docs/troubleshooting/README.md)).

**Lua vs Redisson 락** — `reserve`(핫 패스)는 락 없이 Lua 한 번으로 점검+차감+만료 등록을 원자 처리해 Redis 처리량으로 스케일하고 재고가 음수가 될 수 없습니다. `confirm`/`release`는 *Redis 상태 + PostgreSQL 기록* 두 자원을 함께 바꾸므로 Lua만으로는 묶을 수 없어, **예약 ID 단위** Redisson 락(`lock:resv:{id}`)으로 다중 인스턴스 간(결제 confirm · Saga 보상 · 재시도) 직렬화합니다. 전역 락이 아니므로 서로 다른 주문은 서로 막지 않습니다. 만료 회수(`sweep.lua`)는 `ZREM` 게이트라 여러 인스턴스가 동시에 돌아도 정확히 한 번만 복원합니다.

## 6. 빌드 · 테스트

```bash
# JDK 21 필요 (macOS: brew install --cask temurin@21)
cd services
./gradlew build -x integrationTest      # 컴파일 + 단위 테스트 + bootJar (Docker 불필요)
./gradlew integrationTest               # @Tag("integration") Testcontainers (Redis/Postgres/Kafka) - Docker 필요

# 이미지 (build context = services/)
./build-base.sh                         # 로컬 기본 이미지 준비 (없을 때만 외부에서 받는다, TS-142)
docker build -f order-payment-service/Dockerfile -t 192.168.67.28:30500/ticketing/order-payment-service:<새 태그> .
./regen-dockerfiles.sh                  # Dockerfile.template -> 7개 Dockerfile 재생성

# 로컬 통합 기동
cp .env.example .env
./edge-gateway/nginx/gen-local-cert.sh  # 자체 서명 인증서 (gitignored)
docker compose -f docker-compose.local.yml up --build
curl -k https://localhost:8443/api/catalog/events
```

통합(동시성) 테스트가 검증하는 불변식:

| 서비스 | 테스트 | 검증 |
|---|---|---|
| inventory-lock | `InventoryConcurrencyIT` | 100 스레드 / 재고 40 → 정확히 40 성공, 잔여 0, confirm 후 PG sold=40, confirm↔release 경합 후 `stock + sold = 초기`, 만료 회수 1회, 중복 `payment.failed` 1회 복원 |
| order-payment | `OrderIdempotencyIT` | 동일 키 20 동시 → 주문/결제 1건, 100 스레드 / 재고 30 → PAID 30 · SOLD_OUT 70 · 결제 30, 같은 키 다른 본문 422, 결제 실패 outbox, 재고 장애 503 후 재시도 |
| settlement-ledger | `LedgerPostingIT` | 동일 eventId 16 동시 → 분개 1건, 100건 대사 차이 0, 불균형 분개 DB 거부, append-only, 파티션 자동 생성, 변조 탐지 |
| catalog | `CacheStampedeIT` | 콜드 키 100 스레드 → DB 로드 1회, 부정 캐시 |
| queue | `QueueRedisIT` | 도착 순서 순번, 재진입 동일 티켓, 입장 N명 + 토큰 검증, tick당 1 인스턴스 |
| notification | `AuditPipelineIT` | 중복 이벤트 1회 감사, `order.paid` → `.retry` → `.dlq` |

## 7. 관측성 · 설정

- **끊긴 주문의 자동 환불**(주문 0.2.15): 결제 도중 서버가 죽은 주문은 재시도하면 완료되거나 환불되고, 재시도가 없으면 `AbandonedOrderRecovery` 가 15분 뒤 `ORDER_ABANDONED` 로 환불한다. 설정은 `ORDER_RECOVERY_ENABLED`(기본 `true`)와 `ORDER_RECOVERY_AFTER`(기본 `15m`), 지표는 `orders_abandoned_total{result}` 다. DB 는 V2~V4 마이그레이션이 필요하다. 확인 방법: [런북](../sre/runbooks/interrupted-orders.md)

- Actuator: 관리 포트(기본 8081, gateway 9090)에서 `/actuator/health/liveness`, `/actuator/health/readiness`, `/actuator/prometheus`. HikariCP 메트릭(`hikaricp_*`, 풀 이름 `*-write`/`*-read`) 자동 노출.
- 로그: JSON(logstash 포맷) + `trace_id`, `span_id`, `service`. Micrometer Tracing(OTel 브리지)가 MDC를 채우고 Kafka `traceparent` 헤더를 전파(`spring.kafka.template/listener.observation-enabled`). Outbox 행에는 요청 시점 `traceparent`가 envelope에 저장됩니다.
- **OTel javaagent 사용 시** `MANAGEMENT_TRACING_ENABLED=false`로 브리지를 꺼 trace context를 에이전트 하나로 통일하세요(에이전트도 MDC에 `trace_id`/`span_id`를 주입하므로 로그 필드명은 동일).
- JVM: 튜닝 기본값은 이미지의 `JAVA_TOOL_OPTIONS`(`-XX:+UseG1GC -XX:MaxRAMPercentage=75.0 -XX:+HeapDumpOnOutOfMemoryError ...`)에 있고, 매니페스트가 `JAVA_TOOL_OPTIONS` 를 지정하면 **통째로 대체**된다(튜닝 플래그와 에이전트를 함께 적을 것). `JDK_JAVA_OPTIONS` 에는 조정 대상이 아닌 플래그(egd·attach)만 둔다 — 런처가 이것을 `JAVA_TOOL_OPTIONS` 뒤에 붙여 우선하기 때문이다(TS-126, 0.2.7 부터). 에이전트 경로: `/opt/agents/opentelemetry-javaagent.jar`, `/opt/agents/scouter/agent.java/scouter.agent.jar`.
- 프로파일: 기본(= 로컬, Redis standalone `REDIS_HOST/PORT`) / `k8s`(Redis Sentinel `REDIS_SENTINEL_NODES`+`REDIS_SENTINEL_MASTER`, 시크릿 기본값 제거). K8s 매니페스트는 `SPRING_PROFILES_ACTIVE=k8s`를 설정해야 합니다.
