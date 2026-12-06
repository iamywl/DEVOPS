# catalog-search-service (CQRS Read)

- `GET /api/catalog/events`, `GET /api/catalog/events/{eventId}`
- **분리된 풀**: 쓰기 풀(`DB_URL`, Flyway/시드 전용, 소형) / 읽기 풀(`DB_READ_URL` → `pg-main-ro`, 모든 조회). Hikari 풀 이름 `catalog-write` / `catalog-read`
- **Cache-Aside** (`catalog:event:{id}`, 목록 `catalog:events`): 값 = `{v, e(만료), d(재계산 비용), n(부정 캐시)}`
  - **XFetch**: `now - delta*beta*ln(rand) >= expiry`이면 만료 *전에* 한 요청이 선제 갱신 (`XFetch`, 단위 테스트)
  - **Redis 뮤텍스** (`SET lock:<key> token NX PX`, Lua compare-and-delete 해제): 미스/선제 갱신 시 락 보유자만 DB 조회, 나머지는 stale 반환 또는 채워질 때까지 폴링
  - TTL jitter ±10%, 부정 캐시 30s, Redis 장애 시 DB 직접 조회(동시성 제한 세마포어로 DB 보호)
- Flyway: `V1` 스키마(event, seat_section, product), `V2` 시드 데이터

## L1 (in-process) 캐시 — 캐시 히트 요청당 CPU 절감

```mermaid
flowchart LR
  R[GET /api/catalog/events...] --> L1{L1 hit?<br/>JSON bytes, TTL 1s ±20%}
  L1 -- yes --> OUT[200 application/json<br/>bytes as-is]
  L1 -- no --> L2{Redis hit?}
  L2 -- yes --> SL[envelope 1회 스트리밍 파싱<br/>"v" 를 raw JSON 으로 슬라이스] --> PUT[L1 put] --> OUT
  L2 -- no --> LOCK[뮤텍스 + DB + XFetch<br/>기존 그대로] --> W[Redis write + L1 put] --> OUT
```

- **무엇**: `L1Cache` = 키 → (직렬화된 JSON `byte[]` 또는 부정 항목, 만료 시각). 컨트롤러는 `ResponseEntity<byte[]>`(`application/json`)를 그대로 돌려준다. L1 히트 = 해시 조회 1회: Redis 왕복·`readTree`·`readValue`·응답 재직렬화가 모두 없다. 응답 JSON 형태/상태코드(부정 항목 → 404 `EVENT_NOT_FOUND`)는 불변.
- **Redis 히트 시**: 엔벨로프(`{e,d,n,v}`, 기존과 동일한 와이어 포맷 -> 롤링 배포 중 신/구 파드가 키를 공유)를 한 번만 스트리밍 파싱하고 `v` 구간을 문자열 오프셋으로 잘라 그대로 L1 에 넣는다(트리 생성·databind 없음).
- **스탬피드 방어는 그대로**: XFetch 선제 갱신, `lock:<key>` 뮤텍스, 부정 캐시(30s), 폴백 세마포어는 L1 이 *미스*일 때만 지나가는 기존 경로다. L1 은 방어를 우회하지 않고 앞단에서 Redis 읽기만 줄인다.
- **경계(bound)**: 항목 수 `catalog.cache.l1-max-entries`(2048), 본문 바이트 합 `l1-max-bytes`(32 MiB). 가득 차면 만료 항목을 먼저 쓸어내고, 그래도 자리가 없으면 새 키는 L1 에 넣지 않는다(해당 키는 계속 Redis 로 서빙; 핫패스에서 축출 소동 없음).
- **신선도(staleness) — 명시**: L1 은 기존 Redis TTL(60s ±10%, XFetch 선제 갱신 포함) **위에 최대 `l1-ttl`(기본 1s, 항목별 ±20% 지터 -> 최대 1.2s)만큼 오래된 값**을 더 보여 줄 수 있다. 즉 DB 변경이 응답에 반영되기까지 최악 ≈ (Redis TTL) + (L1 TTL). 파드마다 L1 이 독립이라 같은 순간 파드 간 최대 1.2s 차이가 날 수 있다. `CATALOG_L1_TTL=0s` 로 끄면 이전 동작과 동일.
- **메트릭 의미**: `catalog_cache_total{result="hit"}` 은 여전히 "DB 를 건드리지 않고 서빙"(L1 또는 Redis) -> 대시보드·`smoke.sh`·`sre/scripts/cache-ratio.sh` 의 적중률 정의가 변하지 않는다. L1 몫은 **별도** 카운터 `catalog_cache_l1_total{result="hit"}`(`catalog_cache_total` 에 포함되지 않아 이중 집계 없음), 게이지 `catalog_cache_l1_entries`, `catalog_cache_l1_bytes`.
- **JSON 표기 차이(무해)**: 예전 Redis 히트 경로는 숫자를 double 로 읽었다가 다시 써서 `220000.00` 이 `220000.0` 으로 나오는 경우가 있었다. 이제 로더가 쓴 문자열 그대로이므로 미스/히트 모두 `220000.00`(수치 동일).
