# 3. 개발자의 첫날

> 새로 온 백엔드 개발자를 위한 글이다. 클러스터 없이 내 맥에서 시작한다.

**주문 하나가 지나는 길부터 읽으면 나머지 코드를 이해하기 쉽다.** 그 길은 `order-payment-service` 의 `OrderService.place()` 에서 시작한다.

## 코드 지도

```mermaid
flowchart LR
  U["클라이언트"] --> G["edge-gateway<br/>AdmissionTokenFilter"]
  G --> O["order-payment<br/>OrderService"]
  O -->|"HTTP"| I["inventory-lock<br/>ReservationService"]
  O -->|"주문 + 이벤트 저장"| DB[("PostgreSQL")]
  DB -->|"OutboxRelay"| K{{"Kafka"}}
  K --> L["settlement-ledger<br/>LedgerConsumer"]
  K --> N["notification-audit<br/>AuditConsumer"]
  K -->|"결제 실패"| P["inventory-lock<br/>PaymentFailedConsumer"]
  I --- R[("Redis<br/>Lua")]
```

나머지 둘은 `queue-service`(대기열)와 `catalog-search-service`(조회)다. 공통 코드는 `services/common` 에 있다.

## 주문은 어떤 상태로 끝나나

```mermaid
flowchart TB
  S["주문 요청"] --> T{"입장 토큰이<br/>맞나?"}
  T -->|"아니오"| E403["403"]
  T -->|"예"| K{"같은 멱등키가<br/>있었나?"}
  K -->|"끝난 주문"| RE["저장된 응답을 다시 준다<br/>매진, 결제 실패도 같다"]
  K -->|"본문이 다름"| E422["422"]
  K -->|"처음"| V{"좌석을<br/>잡았나?"}
  V -->|"매진"| E409["409 SOLD_OUT"]
  V -->|"금액이 다름"| E422
  V -->|"재고, DB 장애"| E503["503<br/>같은 키로 재시도"]
  V -->|"예"| P{"결제와 좌석 확정이<br/>됐나?"}
  P -->|"예"| OK["201 PAID"]
  P -->|"아니오"| E402["402 PAYMENT_FAILED<br/>결제됐다면 환불"]
  style OK fill:#d5f5e3,stroke:#1e8449,color:#1f2933
```

- **입장 토큰**: `queue-service` 가 주고, 클라이언트가 `X-Admission-Token` 헤더로 보낸다. 게이트웨이에서만 검사한다.
- **멱등키**: 클라이언트가 `Idempotency-Key` 헤더로 보내는 고유 번호다. 없으면 400 이다.
- 같은 키의 요청이 아직 처리 중이면 최대 5초 기다리고, 그래도 안 끝나면 409 `REQUEST_IN_PROGRESS` 를 준다. 60초 넘게 멈춘 요청은 다음 요청이 넘겨받는다.
- 좌석은 **예약(300초) → 결제 → 확정** 순서다. 확정 전에 예약이 만료되면 환불하고 402 를 준다.
- 402 뒤의 좌석 복원은 `payment.failed` 이벤트를 받아 조금 뒤에 한다. DB 가 정원 초과로 거절한 좌석은 원래 없는 좌석이므로 돌려놓지 않는다.

## 꼭 지켜야 하는 규칙

```mermaid
flowchart LR
  A["주문 저장"] --- B["결제 상태"] --- C["보낼 이벤트"] --- D["멱등키 완료"]
  X["한 트랜잭션"] --> A
  X --> D
```

1. **결제까지 간 주문은 네 가지를 한 트랜잭션에 저장한다**(`OrderService.finish()`). 하나라도 빠지면 주문과 장부가 어긋난다. 매진이면 주문과 멱등키만 저장한다. "결제 시작" 기록은 결제 전에 따로 먼저 저장한다.
2. **Kafka 로 직접 보내지 않는다.** 보낼 이벤트를 주문과 같은 트랜잭션으로 `outbox` 표에 저장하면 `OutboxRelay` 가 읽어 보낸다.
3. **소비자는 같은 메시지를 두 번 받아도 결과가 같아야 한다.** `IdempotentConsumer.firstTime()` 을 업무 저장과 같은 트랜잭션에서 부른다. 감사 기록만은 `event_id` 유일 제약으로 막는다.
4. **좌석 수는 Redis 에서 빠르게 세고, PostgreSQL 이 최종으로 막는다.** Redis 에서는 확인과 차감을 Lua 스크립트 하나로 묶어, 중간에 다른 요청이 끼어들지 못한다.

## 무엇을 고치려면 어디를 보나

| 고칠 것 | 볼 곳 |
|---|---|
| 주문과 결제 순서 | `order/OrderService.java` |
| 같은 요청 두 번 처리 | `order/IdempotencyStore.java` |
| 좌석 잡기, 확정, 취소 | `inventory/ReservationService.java` 와 `resources/lua/` |
| 만료된 예약 회수 | `inventory/ExpirySweeper.java` |
| 끊긴 주문의 자동 환불 | `order/AbandonedOrderRecovery.java`, `OrderService.abandon()` |
| 장부 기록과 대사 | `ledger/LedgerPostingService.java`, `ReconciliationService.java` |
| 이벤트 발송, 재시도, DLQ | `common/outbox/`, `common/kafka/RetryDlqSupport.java` |
| 입장 토큰 검사 | `gateway/AdmissionTokenFilter.java` |
| 요청 제한 수치, 경로별 차단기 연결 | `edge-gateway` 의 `resources/application.yml`. 앞단 Nginx 의 제한은 `infra/k8s/base/edge-gateway/nginx.conf` |
| 차단기 임계값 | 게이트웨이는 `gateway/GatewayConfig.java`, 주문→재고 호출은 `order/ResilienceConfig.java` |
| 시간·개수 같은 설정값 | 각 서비스의 `resources/application.yml`, 환경별 값은 `infra/k8s/overlays/` |
| DB 표 | 각 서비스의 `resources/db/migration/` |

자바 경로의 앞부분은 `services/<서비스>/src/main/java/com/devops/ticketing/` 이고, `resources/` 는 `services/<서비스>/src/main/resources/` 다. 대사는 두 기록을 맞춰 보는 일, DLQ 는 재시도해도 실패한 메시지를 모으는 토픽이다. 다른 말은 [용어집](../../edudoc/07-glossary.md)에 있다.

### 예: 좌석 예약 시간 300초를 바꾸려면

```mermaid
flowchart LR
  A["application.yml<br/>reservation-ttl"] --> B["InventoryProperties"] --> C["ReservationService"] --> D["reserve.lua"]
```

1. `inventory-lock-service` 의 `application.yml` 에서 `reservation-ttl` 을 고친다. 기본값을 바꾸면 dev 와 prod 가 함께 바뀐다. 한쪽만 바꾸려면 그 오버레이에 환경 변수 `INVENTORY_RESERVATION_TTL` 을 넣는다.
2. 이미 잡힌 예약은 옛 만료 시각을 지킨다.
3. `InventoryConcurrencyIT` 는 3초로 덮어써서 돌므로 기본값이 맞는지는 확인해 주지 않는다.
4. 같은 값이 적힌 `docs/platform-contract.md` 와 서비스 README 도 고친다.

## 첫 실행

```mermaid
flowchart LR
  A["단위 테스트<br/>Docker 불필요"] --> B["통합 테스트<br/>Docker 필요"] --> C["7개 서비스를<br/>로컬에서 실행"] --> D["클러스터에<br/>배포"]
```

```bash
cd services
J=-Porg.gradle.java.installations.paths=/opt/homebrew/opt/openjdk@21
./gradlew build -x integrationTest $J                        # 컴파일과 단위 테스트
./gradlew :inventory-lock-service:integrationTest $J         # 재고 서비스 통합 테스트 전체(Docker)
```

서비스를 모두 띄우는 방법은 [`services/README.md`](../../services/README.md) §6, 배포는 [`HOWTOUSE.md`](../../HOWTOUSE.md) §6 에 있다.

## 좋은 첫 과제

- **첫 과제**: 설정값 하나를 바꾸고 그 값을 확인하는 테스트를 더해 본다. 코드, 테스트, 문서를 한 번씩 거친다.
- **익숙해진 뒤**: [판매 중지 스위치](../open-issues.md)(16번)를 만들어 본다. 게이트웨이에서 새 주문만 막고, 이미 결제가 시작된 주문의 재시도는 통과시켜야 한다. 끊긴 주문을 자동으로 환불하는 `AbandonedOrderRecovery` 와 `OrderIdempotencyIT` 를 먼저 읽으면 이유를 알 수 있다.
- 더 깊은 설계는 [분산 트랜잭션 심화](./expert/transactions.md)에 있다.
