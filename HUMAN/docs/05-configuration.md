# 5. 설정값 찾아보기

> 시간, 개수, 한도를 바꾸려는 사람을 위한 글이다. 기본값은 코드에서, 배포값은 `kubectl kustomize infra/k8s/overlays/{dev,prod}` 로 만든 결과에서 옮겼다(2026-12-24).

**값은 세 곳에 있고, 오른쪽이 이긴다.** 바꾸기 전에 지금 어느 값이 쓰이는지부터 확인한다.

```mermaid
flowchart LR
  A["코드의 기본값<br/>application.yml"] --> B["공통 배포값<br/>infra/k8s/base"] --> C["환경별 배포값<br/>overlays/dev · prod"] --> D["실제로 쓰는 값"]
  classDef win fill:#d5f5e3,stroke:#1e8449,color:#1f2933
  class D win
```

## 함께 바꿔야 하는 값

하나만 바꾸면 사고가 나는 묶음이다. **숫자를 고치기 전에 여기부터 본다.**

```mermaid
flowchart TB
  P["서비스의 DB 풀"] --> S["풀 × 최대 파드 수<br/>(배포 중 1개 더)"] --> R["DB 계정의 연결 한도"] --> M["PostgreSQL<br/>max_connections<br/>prod 400 · dev 100"]
  H["HPA 최대 파드 수"] --> S
  H --> Q["네임스페이스 쿼터"]
```

| 바꾸는 값 | 함께 볼 값 | 어기면 |
|---|---|---|
| DB 풀, HPA 최대 | DB 계정 연결 한도, `max_connections` | 연결이 거절된다(TS-060 · 070 · 121) |
| HPA 최대, 파드 자원 | 네임스페이스 쿼터 | 파드가 더 생기지 않는다(TS-136) |
| `ORDER_RECOVERY_AFTER` 15분 | 좌석 예약 300초, 멱등키 60초 | 이보다 짧으면 아직 처리 중인 주문을 환불할 수 있다 |
| 좌석 예약 300초 | 주문이 걸리는 시간, 멱등키 60초 | 결제 중에 예약이 풀려 환불된다 |
| 게이트웨이 주문 타임아웃 20초 | Nginx 와 재고 호출의 타임아웃 | 처리 중인 주문을 먼저 끊는다 |
| 파드 메모리 한도 | JVM 힙 비율, `MaxDirectMemorySize` | 메모리 부족으로 죽는다(TS-124 · 126 · 148) |

## 서비스별 환경 변수

"—" 는 배포에서 따로 정하지 않아 기본값을 쓴다는 뜻이다.

### 주문

| 변수 | 기본 | dev | prod | 뜻 |
|---|---|---|---|---|
| `DB_POOL_MAX` | 30 | 6 | **15** | DB 연결 수 |
| `TOMCAT_MAX_THREADS` | 200 | — | **48** | 동시에 처리하는 요청 |
| `ORDER_RECOVERY_ENABLED` | true | — | — | 끊긴 주문 자동 환불 |
| `ORDER_RECOVERY_AFTER` | 15m | — | — | 끊겼다고 보는 시간 |
| `PAYMENT_MOCK_LATENCY_MS` · `_JITTER_MS` | 50 · 20 | — | — | 모의 결제가 걸리는 시간 |
| `PAYMENT_MOCK_FAILURE_RATE` | 0.0 | — | — | 모의 결제 거절 비율 |

환경 변수로 빼지 않은 값(`application.yml`, `ResilienceConfig.java`): 재고 호출 타임아웃 2초, 재시도 3번, 차단기는 최근 20번 중 절반 실패면 10초 차단, 멱등키 대기 5초, 넘겨받기 60초, 보관 24시간.

### 재고

| 변수 | 기본 | dev | prod | 뜻 |
|---|---|---|---|---|
| `DB_POOL_MAX` | 20 | 7 | **15** | DB 연결 수 |
| `TOMCAT_MAX_THREADS` | 200 | — | **48** | 동시에 처리하는 요청 |
| `INVENTORY_BUCKETS` | 16 | — | **128** | 좌석 수를 나눠 적는 줄 수. **재고를 등록할 때** 정해지고 이미 등록한 재고는 바뀌지 않는다 |
| `INVENTORY_RESERVATION_TTL` | 300s | — | — | 결제를 기다리는 시간 |
| `INVENTORY_CONFIRMED_RETENTION` | 10m | — | — | 확정 기록을 Redis 에 두는 시간. 늘리면 Redis 가 찬다(TS-139) |
| `INVENTORY_SWEEP_INTERVAL_MS` | 1000 | — | — | 만료된 예약을 거두는 주기 |
| `INVENTORY_WATCHDOG_ENABLED` | false | — | **true** | DB 기준보다 많아진 Redis 좌석 수를 내린다. 줄어든 수는 두 번 연속 확인한 뒤 올린다 |

### 게이트웨이

| 변수 | 기본 | dev | prod | 뜻 |
|---|---|---|---|---|
| `RATE_CATALOG_RPS` · `_BURST` | 500 · 1000 | — | — | 조회 제한 |
| `RATE_QUEUE_RPS` · `_BURST` | 50 · 100 | — | — | 대기열 제한 |
| `RATE_ORDER_RPS` · `_BURST` | 20 · 40 | — | — | 주문 제한 |
| `RATE_LEDGER_RPS` · `_BURST` | 10 · 20 | — | — | 장부 제한 |
| `GATEWAY_BULKHEAD_MAX_CONCURRENT` | 100 | — | **200** | 뒤쪽 서비스 하나에 동시에 보내는 요청 |
| `GATEWAY_TRUST_FORWARDED_FOR` | true | — | — | Nginx 가 적어 준 손님 IP 를 믿을지 |
| `ADMISSION_HMAC_SECRET` | 로컬 전용 값 | Secret | Secret | 입장 토큰 서명 키. 대기열과 같은 값이어야 한다 |

주문은 입장 티켓마다, 나머지는 IP 마다 센다. 그 앞에서 Nginx 가 IP 마다 초당 100건(순간 200건)으로 한 번 더 막고, 이 값은 `nginx.conf` 에 있다.

차단기의 값은 `GatewayConfig.java` 에 있다. 최근 30번 중 절반이 실패하거나 80%가 느리면 10초 막는다. "느리다"의 기준은 3초이고 **주문만 10초**다(TS-135).

### 나머지

| 서비스 | 변수 | 기본 | dev | prod | 뜻 |
|---|---|---|---|---|---|
| 대기열 | `QUEUE_ADMISSION_RATE` | 50 | — | — | 공연마다 1초에 입장시키는 사람. 주기를 바꿔도 초당 인원은 같다 |
| 대기열 | `QUEUE_ADMISSION_INTERVAL_MS` | 1000 | — | — | 입장 주기 |
| 대기열 | `QUEUE_TOKEN_TTL` | 5m | — | — | 입장 토큰 유효 시간 |
| 조회 | `CATALOG_CACHE_TTL` | 60s | — | — | Redis 캐시 |
| 조회 | `CATALOG_L1_TTL` | 1s | — | — | 파드 안의 캐시 |
| 조회 | `DB_READ_POOL_MAX` · `DB_WRITE_POOL_MAX` | 20 · 3 | 6 · 2 | 6 · 2 | DB 연결 수 |
| 장부 | `LEDGER_FEE_RATE` | 0.03 | — | — | 수수료 비율. 이미 적은 전표는 바뀌지 않는다 |
| 장부 | `LEDGER_BUSINESS_ZONE` | Asia/Seoul | — | — | 하루를 나누는 시간대 |
| 장부 | `DB_POOL_MAX` · `DB_READ_POOL_MAX` | 15 · 8 | 5 · 3 | 5 · 3 | DB 연결 수 |
| 감사 | `KAFKA_DLQ_ONLY_TOPICS` | 비움 | 두 토픽 | 두 토픽 | 재시도 없이 DLQ 로 보낼 토픽([이벤트](./02-events.md)) |
| 감사 | `DB_POOL_MAX` | 10 | 4 | 4 | DB 연결 수 |

## prod 의 파드 수와 자원

| 서비스 | 파드(최소~최대) | 요청 CPU / 메모리 | 한도 CPU / 메모리 | 힙 비율 |
|---|---|---|---|---|
| 게이트웨이 | 4~8 | 300m / 768Mi | 2 / 1Gi | 55% |
| 조회 | 4~8 (CPU 50% 기준) | 500m / 512Mi | 1 / 1Gi | 75% |
| 주문 | 6~8 | 250m / 512Mi | 1 / 1Gi | 75% |
| 재고 | 6~8 | 250m / 512Mi | 1 / 1Gi | 75% |
| 대기열 | 3~10 | 250m / 512Mi | 1 / 1Gi | 75% |
| 장부 | 2~3 | 200m / 384Mi | 1 / 768Mi | 50% |
| 감사 | 2~4 | 200m / 384Mi | 1 / 768Mi | 50% |

- 조회를 뺀 서비스는 CPU 70% 를 넘으면 파드를 늘린다. dev 는 모두 1~2개다.
- 게이트웨이 파드에는 Nginx 와 지표 수집용 컨테이너가 함께 들어 있고, 표에는 넣지 않았다.
- **최대까지 한꺼번에 늘리는 시험은 하지 않는다.** 워커 메모리가 먼저 바닥난다(TS-143).

## 바꾸는 순서

```mermaid
flowchart LR
  A["1. 파일을 고친다"] --> B["2. 렌더링해서<br/>전후를 비교"] --> C["3. dev 에 적용<br/>smoke.sh dev"] --> D["4. prod 는<br/>ArgoCD 로 Sync"] --> E["5. 파드에서<br/>실제 값 확인"]
```

```bash
kubectl kustomize infra/k8s/overlays/prod > /tmp/before.yaml   # 고치기 전에
kubectl kustomize infra/k8s/overlays/prod | diff /tmp/before.yaml -
git status --short infra/k8s && git diff infra/k8s             # 새 파일까지 확인
```

`git diff` 는 새로 만든 파일을 보여 주지 않으므로 `git status` 를 함께 본다. 배포 절차는 [`HOWTOUSE.md`](../../HOWTOUSE.md) §6 에 있다.

## 이미지 태그

| 서비스 | dev · prod |
|---|---|
| 주문 | 0.2.15 |
| 재고 | 0.2.14 |
| 게이트웨이 | 0.2.13 |
| 조회, 대기열, 장부, 감사 | 0.2.11 |

**같은 태그로 다시 올리지 않는다.** 노드에 남은 옛 이미지가 그대로 뜬다(TS-020).
