# common

모든 서비스가 공유하는 라이브러리 (`java-library`, Spring Boot 자동 구성).

| 클래스 | 용도 |
|---|---|
| `EventEnvelope`, `Topics` | 계약의 이벤트 Envelope(`eventId, eventType, occurredAt, aggregateId, traceparent, payload`)와 토픽 상수 |
| `AdmissionToken` | 입장 토큰 `base64url(payload).base64url(HMAC-SHA256)`; queue-service가 발급, edge-gateway가 검증 (서명 선검증 → 만료 → eventId 바인딩) |
| `OutboxRepository` / `OutboxRelay` | Transactional Outbox 저장 + `FOR UPDATE SKIP LOCKED` 폴링 릴레이 (`platform.outbox.enabled=true`) |
| `IdempotentConsumer` | `processed_events` 기반 멱등 Consumer 헬퍼 (비즈니스 TX와 동일 트랜잭션에서 호출) |
| `RetryDlqSupport`, `PlatformKafkaAutoConfiguration` | `<topic>` → `<topic>.retry` → `<topic>.dlq` 라우팅 컨테이너 팩토리 (`platform.kafka.retry.enabled=true`) |
| `GlobalExceptionHandler`, `ApiException`, `Ids` | RFC 7807 problem+json 에러, 입력 검증 |
| `Traceparents` | 현재 Span → W3C `traceparent` |
| `platform-common.yml` | 공통 설정(graceful shutdown, Kafka producer/consumer, Actuator, 구조화 로그) — 서비스가 `spring.config.import`로 가져옴 |
