# 2. 이벤트 설명서

> 서비스끼리 Kafka 로 무엇을 주고받는지 찾아보는 글이다. 소비자를 새로 만들거나 실패 메시지를 다룰 때 본다.

**주문이 끝나면 이벤트가 나가고, 장부·재고·감사 서비스가 각자 받아 처리한다.** 이벤트는 두 번 올 수 있으므로 받는 쪽이 `eventId` 로 거른다.

```mermaid
flowchart LR
  O["주문 서비스"] --> OC{{"order.created"}} & OP{{"order.paid"}} & PF{{"payment.failed"}}
  OP --> L["정산 장부"] --> LP{{"ledger.posted"}}
  PF --> I["재고<br/>좌석 되돌리기"] --> IR{{"inventory.released"}}
  OC & OP & PF & LP & IR --> A["알림 · 감사 기록"]
  classDef topic fill:#fdebd0,stroke:#b9770e,color:#1f2933
  class OC,OP,PF,LP,IR topic
```

## 어떤 주문이 어떤 이벤트를 내나

| 주문의 끝 | 나가는 이벤트 |
|---|---|
| `PAID` | `order.created`, `order.paid` |
| `PAYMENT_FAILED` | `order.created`, `payment.failed` |
| `SOLD_OUT` | 없음. 앞선 시도에서 결제가 열려 있었다면 환불하고 `payment.failed` 를 낸다 |

## 봉투

모든 이벤트는 같은 겉모양을 쓴다. 메시지 키는 주문 번호라, 한 토픽 안에서 같은 주문의 이벤트는 같은 파티션에 모인다.

```json
{
  "eventId": "UUID. 중복을 거르는 기준",
  "eventType": "OrderPaid",
  "occurredAt": "2026-12-24T01:23:45Z",
  "aggregateId": "주문 번호",
  "traceparent": "추적 번호(W3C)",
  "payload": {}
}
```

## 토픽별 내용

| 토픽 | `eventType` | `payload` | 받는 서비스(그룹) |
|---|---|---|---|
| `order.created` | `OrderCreated` | `orderId` `eventId` `sku` `quantity` `amount` `currency` `userId` `reservationId` | 감사(`notification-audit`) |
| `order.paid` | `OrderPaid` | 위와 같고 `paymentRef` `paidAt` 추가 | 장부(`settlement-ledger`), 감사 |
| `payment.failed` | `PaymentFailed` | `order.created` 와 같고 `reason` 추가 | 재고(`inventory-compensation`), 감사 |
| `inventory.released` | `InventoryReleased` | `orderId` `reservationId` `outcome` `reason` | 감사 |
| `ledger.posted` | `LedgerPosted` | `orderId` `journalEntryId` `amount` `currency` `entryDate` `debitTotal` `creditTotal` | 감사 |

**이름이 같은 두 `eventId` 를 조심한다.** 봉투의 `eventId` 는 이벤트 번호(UUID)이고, `payload` 의 `eventId` 는 공연 번호(`evt-1001`)다.

`inventory.released` 의 `outcome`:

| 값 | 뜻 |
|---|---|
| `RESTORED` | 예약 중이던 좌석을 돌려놨다 |
| `CONFIRMATION_CANCELLED` | 확정된 판매를 취소하고 좌석을 돌려놨다 |
| `NOOP` | 이미 풀려 있어 할 일이 없었다 |
| `UNKNOWN` | 예약 기록을 찾지 못했다 |

## 보내기: 왜 바로 Kafka 로 보내지 않나

주문을 저장한 직후 서버가 죽으면 이벤트만 사라진다. 그래서 주문과 이벤트를 **한 트랜잭션으로 DB 에 저장**하고, 릴레이가 0.2초마다 최대 100건씩 꺼내 보낸다.

```mermaid
flowchart LR
  T["한 트랜잭션<br/>주문 + 이벤트"] --> B[("outbox 표")] --> R["릴레이<br/>0.2초마다"] --> K{{"Kafka"}}
  R -->|"보낸 뒤 표시 전에 죽으면"| D["다시 보낸다<br/>= 두 번 도착"]
  classDef warn fill:#fdebd0,stroke:#b9770e,color:#1f2933
  class D warn
```

주문의 이벤트 번호는 토픽과 주문 번호에서, 장부의 것은 받은 `order.paid` 의 번호에서 계산하므로 같은 일을 다시 해도 번호가 같다. `inventory.released` 만 새 번호를 만든다. 대신 재고 서비스가 `payment.failed` 를 한 번만 처리한다.

## 받기: 실패하면 어디로 가나

```mermaid
flowchart LR
  M["본 토픽<br/>3번 시도<br/>0.5초 간격"] -->|"실패"| R[".retry<br/>5초 뒤 3번<br/>2초 간격"] -->|"실패"| D[".dlq<br/>30일 보관"] --> H["사람이 확인하고<br/>다시 보낸다"]
  M -->|"retry 가 없는 토픽"| D
  classDef bad fill:#fadbd8,stroke:#c0392b,color:#1f2933
  class D bad
```

| 토픽 | `.retry` | `.dlq` |
|---|---|---|
| `order.paid` · `payment.failed` · `ledger.posted` | 있음 | 있음 |
| `order.created` · `inventory.released` | 없음 | 있음. 배포 설정 `KAFKA_DLQ_ONLY_TOPICS` 가 켠다 |

- 형식이 깨진 메시지는 그 자리에서 다시 시도하지 않고 바로 다음 토픽으로 넘긴다.
- **`.retry` 토픽은 그룹끼리 나눠 쓴다.** 장부만 실패해도 감사 서비스가 같은 메시지를 다시 읽는다. 그래서 DLQ 건수는 실제 실패보다 많을 수 있다([알려진 한계](../../docs/known-limitations.md) O1).
- 실패 메시지는 [`infra/ops/dlq-replay.py`](../../infra/ops/README.md) 로 목록을 본다. `--apply` 를 주면 다시 보내는데, **실제로 보내기는 아직 실행해 보지 않았다.**

## 토픽 설정

| 종류 | prod 파티션 / 복제본 | dev | 보관 |
|---|---|---|---|
| 본 토픽 5개 | 12 / 3 | 3 / 1 | 7일 |
| `.retry` 3개 | 3 / 3 | 1 / 1 | 3일 |
| `.dlq` 5개 | 3 / 3 | 1 / 1 | 30일 |

토픽은 자동으로 생기지 않는다. [`topics.yaml`](../../infra/data-ha/base/kafka/topics.yaml)에 선언해야 한다.

## 소비자를 새로 만들 때

1. 업무 저장과 `IdempotentConsumer.firstTime(eventId)` 를 **같은 트랜잭션**에 넣는다. 그 서비스의 DB 에 `processed_events` 표가 있어야 한다.
2. 본 토픽은 `mainKafkaListenerContainerFactory`, `.retry` 는 `retryKafkaListenerContainerFactory` 로 받는다. 둘 다 `platform.kafka.retry.enabled=true` 일 때만 생긴다.
3. `order.created` 나 `inventory.released` 를 받으면 `platform.kafka.retry.dlq-only-topics` 에 그 토픽을 넣는다. 빠뜨리면 **실패한 메시지가 로그만 남기고 버려진다.** 지금은 감사 서비스에만 있다.
4. 모르는 필드가 와도 실패하지 않게 읽는다.
5. 서로 다른 토픽의 도착 순서에 기대지 않는다([알려진 한계](../../docs/known-limitations.md) 6번).
6. 네트워크 정책에 Kafka 로 나가는 길이 있는지 본다. 기본은 차단이다.

## 근거

`EventEnvelope` · `Topics` · `OutboxRelay` · `RetryDlqSupport` · `PlatformKafkaAutoConfiguration` · `OrderService` · `PaymentFailedConsumer` · `LedgerPostingService` · `AuditConsumer`. 계약은 [`platform-contract.md`](../../docs/platform-contract.md) §5 다.
