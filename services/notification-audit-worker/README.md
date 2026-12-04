# notification-audit-worker

- Consumer group `notification-audit`: `order.created`, `order.paid`, `payment.failed`, `inventory.released`, `ledger.posted` (+ `*.retry`). 병렬도 = `KAFKA_LISTENER_CONCURRENCY` × replica (≤ 파티션 수)
- 멱등: `audit_log.event_id UNIQUE` + `ON CONFLICT DO NOTHING`, 감사 행과 알림 기록은 한 TX
- 알림은 **시뮬레이션**(`NotificationSender`, 로그 출력; `notification.simulate.failure-rate`로 실패 주입)
- 실패 경로(계약 토픽명 그대로, 자동 생성 비활성): `order.paid|payment.failed|ledger.posted` → 즉시 재시도 N회 → `<topic>.retry` → 지연 후 재시도 → `<topic>.dlq`
- 계약상 `order.created`, `inventory.released`에는 `.retry/.dlq`가 없어 최종 실패 시 로그 + 메트릭(`kafka_consumer_dropped_total`)으로 건너뜀. `.dlq` 토픽이 프로비저닝되면 `KAFKA_DLQ_ONLY_TOPICS=order.created,inventory.released`로 활성화
