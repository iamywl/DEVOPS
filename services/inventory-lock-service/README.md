# inventory-lock-service (Write)

- `POST /internal/inventory/reservations` → 201 `{reservationId, expiresAt}` / 409 재고 부족 / 404 재고 미적재 / 422 금액 불일치·단가 없음(`amount` 를 보낸 경우, 예약 전에 검사). `reservationId`는 `orderId|eventId|sku`의 결정적 UUID라 재시도해도 이중 차감 없음
- `POST .../reservations/{id}/confirm`, `DELETE .../reservations/{id}`, `POST /internal/inventory/stock`(적재/리셋, `unitPrice` 로 단가 지정), `GET /internal/inventory/stock/{eventId}/{sku}`
- Lua 4종 (`src/main/resources/lua`): `reserve`(점검+DECRBY+HASH+TTL+만료 ZSET), `confirm`, `release`, `sweep` — 모든 상태 전이는 `ZREM resv:expiry` 성공이 게이트라 승자가 하나
- 만료 회수: `ExpirySweeper`(1s) → `sweep.lua`; ZSET member가 `id|stockKey|qty`를 담아 해시가 사라져도 복원 가능. 해시 TTL은 hold + 60s grace(계약 300s hold에 grace 추가)
- 확정된 예약의 해시는 10분만 남는다. 그 뒤 같은 주문이 다시 오면 예약 전에 PostgreSQL 의 확정 기록을 보고 기존 좌석을 돌려준다(TS-139)
- Redisson 락 `lock:resv:{id}`: confirm/release의 *Redis + PostgreSQL* 2자원 구간 직렬화 (설계 근거는 `ReservationService` Javadoc, [../README.md](../README.md) §5)
- 확정 시 PG `inventory`: `reservation`, `inventory_item.sold_quantity`
- Saga: `payment.failed`(group `inventory-compensation`) → 멱등 release → outbox `inventory.released`
