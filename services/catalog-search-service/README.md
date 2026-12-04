# catalog-search-service (CQRS Read)

- `GET /api/catalog/events`, `GET /api/catalog/events/{eventId}`
- **분리된 풀**: 쓰기 풀(`DB_URL`, Flyway/시드 전용, 소형) / 읽기 풀(`DB_READ_URL` → `pg-main-ro`, 모든 조회). Hikari 풀 이름 `catalog-write` / `catalog-read`
- **Cache-Aside** (`catalog:event:{id}`, 목록 `catalog:events`): 값 = `{v, e(만료), d(재계산 비용), n(부정 캐시)}`
  - **XFetch**: `now - delta*beta*ln(rand) >= expiry`이면 만료 *전에* 한 요청이 선제 갱신 (`XFetch`, 단위 테스트)
  - **Redis 뮤텍스** (`SET lock:<key> token NX PX`, Lua compare-and-delete 해제): 미스/선제 갱신 시 락 보유자만 DB 조회, 나머지는 stale 반환 또는 채워질 때까지 폴링
  - TTL jitter ±10%, 부정 캐시 30s, Redis 장애 시 DB 직접 조회(동시성 제한 세마포어로 DB 보호)
- Flyway: `V1` 스키마(event, seat_section, product), `V2` 시드 데이터
