# queue-service

Redis ZSET 대기열 + 입장 컨트롤러.

- `POST /api/queue/{eventId}/enter` (`{"userId":"..."}` 선택) → `{ticketId, rank}` — Lua `enter.lua`: `ZADD NX`, score = **Redis `TIME` 마이크로초**(인스턴스 간 공정한 단일 시계; ns는 double 정밀도(2^53)를 넘어 µs로 변경 — 계약 편차)
- `GET /api/queue/{eventId}/status?ticketId=` → `{rank, admitted, admissionToken?}`
- `AdmissionScheduler`: `queue.admission-rate`(초당 N) 만큼 `ZPOPMIN` → `queue:{e}:admitted` SET. `admit.lua`가 tick당 **한 인스턴스만** 승리하므로 replica 수와 무관하게 속도 고정
- 추가 키(계약 외): `queue:active-events`(SET), `queue:{e}:users`(HASH, userId→ticketId), `queue:{e}:admit-tick`
- 토큰: `common`의 `AdmissionToken` (TTL `queue.token-ttl`, 기본 5m). `k8s` 프로파일은 `ADMISSION_HMAC_SECRET` 필수
- 메트릭: `queue_entered_total`, `queue_admitted_total`, `queue_length{event}`
