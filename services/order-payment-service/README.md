# order-payment-service (Write)

`POST /api/orders` (`Idempotency-Key` 필수) / `GET /api/orders/{orderId}`

- **멱등성**: `idempotency_keys` PK가 중재자. 요청 해시(정규화: 필드 순서·숫자 표기 무관) 불일치 → 422, 완료 → 응답 재생, 진행 중 → 완료 대기/409, 크래시한 IN_PROGRESS(60s)는 인계. `orderId`는 키에서 파생된 결정적 UUID
- **금액 검증**: `amount` 는 재고 서비스의 단가 × 수량(KRW)과 같아야 한다. 다르면 예약·결제 없이 422 `PRICE_MISMATCH`, 단가가 없으면 422 `PRICE_NOT_SET`. 키는 해제되어 금액을 고쳐 다시 쓸 수 있다
- **Outbox**: 주문 + 결제 + outbox(`order.created`, `order.paid`/`payment.failed`) + 키 완료를 **단일 로컬 TX**로 기록, `OutboxRelay`가 발행 (이벤트 ID도 결정적 UUID → 중복 실행도 같은 이벤트)
- **Saga**: 재고 예약(RestClient: 타임아웃 + Resilience4j Retry/CircuitBreaker) → 결제 → 확정; 결제/확정 실패 → `payment.failed` → inventory 보상. 확정 실패 시 환불 후 실패 처리
- **결제는 시뮬레이션** (`MockPaymentGateway`): `payment.mock.failure-rate`, `latency-ms`, `jitter-ms`. 실제 PG 연동 아님
- `payments.order_id UNIQUE` + 결제 의도 선기록으로 이중 결제 레코드 불가
