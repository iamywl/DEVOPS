# 처리량 병목 분석 — 주문이 초당 12건에서 멈춘 이유

> **결론**: 주문 처리량을 막은 것은 서버 용량이 아니라 **게이트웨이의 동시 호출 제한(파드당 25)** 이다. 이 제한에 걸린 거절이 서킷브레이커의 "실패"로 집계되면서 회로까지 열려 피해가 커졌다. 선착순 시험에서 주문 시도의 **72%(4,128건)** 가 주문 서비스에 닿기도 전에 503 으로 거절됐고, 그동안 prod 워커 CPU 는 5% 안팎이었다.
>
> 기록일 2026-12-04. 근거는 Phase 5 실측([`sre/reports/README.md`](../../sre/reports/README.md)) 이며, 해결 작업과 재측정 결과는 §4 에 적었다. **요약: 25 의 정체와 서킷브레이커 연쇄는 고쳤고(수정 후 게이트웨이 서킷 실패 0, not_permitted 0) 같은 부하에서 게이트웨이 503 이 4,128 → 526 으로 줄었다. 그러나 선착순 성공 건수는 늘지 않고 985 → 405 로 줄었다. 병목이 한 칸 뒤(inventory-lock-service 의 DB 커넥션 풀)로 옮겨갔기 때문이다.**

## 1. 요청이 막히는 지점

```mermaid
flowchart LR
    U(["사용자 / k6"]) --> N["Nginx 속도 제한\nIP 당 초당 100건"]
    N --> Q["대기열 입장\n초당 50명"]
    Q --> B["게이트웨이\n동시 호출 제한 25 / 파드"]
    B -->|"25 이내"| O["주문 서비스"]
    B -->|"초과분 즉시 거절"| X["503\n+ 서킷브레이커 실패로 집계"]
    X -.->|"실패 누적 → 회로 OPEN"| B
    style B fill:#fadbd8,stroke:#c0392b
    style X fill:#fadbd8,stroke:#c0392b
```

**Figure 1** — 네 겹의 관문 중 실제로 요청 대부분을 버린 것은 세 번째(빨강)다. 거절이 다시 서킷브레이커를 열어 뒤따르는 정상 요청까지 막는 되먹임 고리가 있다.

**Table 1** — 병목 목록 (측정 기준: 2026-12-04 Phase 5 축소 실행)

| 순위 | 병목 | 근거 | 영향 |
|---|---|---|---|
| 1 | **게이트웨이 동시 호출 제한 (파드당 25)** | 파드에 25건 넘게 몰린 구간에서 **정확히 25건만 통과**하고 나머지는 0.24초 안에 503. 도착 수 − 25 = 503 수가 6 / 6 구간에서 일치 ([05-gateway-burst](../../sre/reports/05-gateway-burst/)) | 선착순 02 에서 주문 시도의 **72% (4,128건)** 거절 |
| 2 | 서킷브레이커 연쇄 | 서킷브레이커 실패 수 + `not_permitted` = 503 수 (동시 150 수준에서 43 + 32 = 75) | 1번의 피해를 키움 |
| 3 | 속도 제한 | Nginx IP 당 초당 100건 (burst 200), 주문은 티켓당 초당 20건 | 429 × 352 |
| 4 | 대기열 입장 속도 (초당 50명) | 설정값 | 신규 사용자 기준 처리량의 상한 |

## 2. 서버는 병목이 아니었다

| 지표 (선착순 02 실행 중) | 값 |
|---|---|
| prod 워커 CPU | 5% 안팎 |
| prod 워커 메모리 | 최대 55% |
| 파드 재시작 · OOM | 0 |
| HPA | edge-gateway 만 3 → 6 확장 |

서비스가 일을 못 해서 느린 것이 아니라, 앞단 설정이 요청을 들여보내지 않았다.

## 3. 아직 모르는 것

앞단 제한을 풀었을 때의 실제 처리량과 그다음 병목은 측정하지 않았다. 후보(추정):

- Redis 주 서버 1대에 재고 · 대기열 · 캐시가 몰려 있음
- 결제 확정 경로의 Redisson 락
- 부하 발생기(k6)가 VM 과 같은 맥북 CPU 를 나눠 씀 (시험 중 호스트 유휴율 최저 14.8%)

## 4. 해결과 재측정

> **결론**: (1) 25 는 우리 설정이 아니라 **Spring Cloud CircuitBreaker 의 반응형(Reactive) 구현이 라우트마다 무조건 끼우는 Resilience4j 세마포어 bulkhead 의 기본값**이었고, 끌 수 없어 한도를 100 으로 키웠다. (2) 그 거절(`BulkheadFullException`)은 서킷브레이커 실패로 세어졌는데, 이제 무시 대상이다. (3) 05 버스트에서 **게이트웨이 503 이 수준 150 까지 0 건**이 됐다. (4) 그러나 02 선착순은 **좋아지지 않고 나빠졌다**(201 985 → 405). 앞단을 열자 뒤의 `inventory-lock-service` 가 DB 커넥션 풀(20개, 대기 3초) 고갈로 500 을 쏟아냈고, 주문 서비스의 서킷이 열렸다. (5) 정합성 중 **초과판매 0 · 중복결제 0 · 원장 차이 0 은 유지**됐다. 이미 있던 결함(한계 5: 결제 환불 뒤 좌석 확정 잔존)은 압력이 커지자 7 → 486 건으로 커졌다.

### 4.1 원인 코드 지점

```mermaid
flowchart LR
    A["application.yml\nCircuitBreaker 필터\n(name: orders, ...)"] --> B["ReactiveResilience4JCircuitBreaker.run()\nspring-cloud-circuitbreaker-resilience4j 3.3.3"]
    B --> C["ReactiveResilience4jBulkheadProvider.decorateMono()\n설정 없으면 BulkheadConfig.DEFAULT\nmaxConcurrentCalls = 25, maxWait = 0"]
    C --> D["CircuitBreakerOperator\nBulkheadFullException 도 '실패'"]
    style C fill:#fadbd8,stroke:#c0392b
```

**Figure 2** — 25 가 생기는 경로. 라이브러리 바이트코드에서 확인한 사실이다(`ReactiveResilience4JAutoConfiguration$Resilience4jBulkheadConfiguration` 은 `enableSemaphoreDefaultBulkhead=false` 를 **무시**하고 "ReactiveResilience4jBulkheadProvider only supports SemaphoreBulkhead" 경고만 남긴다). 즉 반응형에서는 bulkhead 를 끌 수 없다.

- **25**: `BulkheadConfig` 기본값. 코드에 설정이 없어서 그대로 적용. 수정 전 `/actuator/prometheus` 의 `resilience4j_bulkhead_max_allowed_concurrent_calls` 도 25 였다(수정 후 100 으로 확인).
- **거절이 실패로 세어지는 이유**: bulkhead 가 서킷브레이커 연산자의 **안쪽**에 감싸여 있어 `BulkheadFullException` 이 서킷브레이커 입장에서는 호출이 던진 예외다. 기본 설정은 모든 예외를 실패로 센다.
- **409·429 등은 처음부터 실패가 아니었다**: SCG `CircuitBreaker` 필터는 `statusCodes`(`BAD_GATEWAY`, `GATEWAY_TIMEOUT`)에 해당하는 응답만 예외로 바꾼다. 409/402/422/429 는 정상 응답으로 통과한다. 테스트로 고정했다(아래).

### 4.2 수정 내용

| 파일 | 변경 |
|---|---|
| `services/edge-gateway/.../GatewayConfig.java` | `bulkheadDefaults` 빈 추가(라우트별 `maxConcurrentCalls`, `maxWait` 0). 서킷브레이커 설정에 `ignoreExceptions(BulkheadFullException)` |
| `services/edge-gateway/src/main/resources/application.yml` | `gateway.bulkhead.max-concurrent-calls: ${GATEWAY_BULKHEAD_MAX_CONCURRENT:100}` |
| `services/edge-gateway/build.gradle.kts` | `resilience4j-bulkhead` 컴파일 의존성(런타임에는 이미 있었음) |
| `services/edge-gateway/src/test/.../CircuitBreakerBulkheadTest.java` | 신규 5건 |
| `infra/k8s/overlays/{dev,prod}/kustomization.yaml` | edge-gateway `newTag` 0.1.3 → 0.1.4 |

- **한도 100 의 근거**: 주문 서비스 Tomcat 200 스레드/파드 × 3 파드 = 600 동시 요청. 게이트웨이 HPA 최대 6 파드 → 600 / 6 = **파드당 100**. 다운스트림 보호는 유지된다(한도 초과 시 여전히 즉시 거절). 더 좁은 제한은 Hikari(주문 30/파드, 재고 20/파드)지만 그것은 각 서비스 안에서 대기열로 작동한다.
- **서킷브레이커 판정**: 실패 = 502/504 응답, 타임아웃, 연결 실패. 성공 = 2xx + 4xx 업무 응답. 무시 = bulkhead 거절. **한계**: 500/503 응답은 이전과 마찬가지로 실패로 세지 않는다(`statusCodes` 를 늘리면 폴백 본문으로 바뀌어 응답 계약이 변하므로 이번 범위에서 제외).
- **속도 제한(Nginx 100 r/s, 티켓당 20 r/s)과 입장 속도(50/s)는 바꾸지 않았다.**
- **단위 테스트** (`CircuitBreakerBulkheadTest`, 실제 Spring Cloud 팩토리 + 게이트웨이 필터 + 운영 설정 사용): bulkhead 가 가득 찬 뒤 200번 거절돼도 서킷 CLOSED·실패 0·not_permitted 0 / 409·402·422·429·201 각 40번 → CLOSED·실패 0 / 502 20번 → OPEN / 연결 실패 → OPEN / 설정한 한도가 적용됨. 전체: 단위 40 + 통합 23 통과(`./gradlew build integrationTest`). 실행 중 한 번 내 단언 실수(슬라이딩 윈도우 30 이라 성공 수 상한이 30)를 고쳤고, 완화가 아니라 윈도우 크기를 반영한 것이다.
- **배포**: 이미지 `edge-gateway:0.1.4` (digest `sha256:a919f975…`), dev `kubectl apply -k` → `smoke.sh dev` 38 PASS, prod 는 `build-snapshot.sh` → ArgoCD Sync(prod·dev) → `smoke.sh prod` 38 PASS, 두 앱 Synced & Healthy.

### 4.3 재측정 결과

측정: prod, 같은 스크립트·같은 속도 제한. 원본 `sre/reports/after-gateway-fix/`.

**Table 2** — 05 게이트웨이 버스트, 수준별 주문 결과 (수준당 2회, 수정 전은 1회; 수정 전 원본 `sre/reports/05-gateway-burst/`)

| 동시 수 | 수정 전 (201 / 402 / 503 gw / 503 재고) | 수정 후 1회차 | 수정 후 2회차 |
|---|---|---|---|
| 10 | 10 / 0 / 0 / 0 | 10 / 0 / 0 / 0 | 10 / 0 / 0 / 0 |
| 20 | 20 / 0 / 0 / 0 | 20 / 0 / 0 / 0 | 20 / 0 / 0 / 0 |
| 25 | 25 / 0 / 0 / 0 | 25 / 0 / 0 / 0 | 25 / 0 / 0 / 0 |
| 26 | 26 / 0 / 0 / 0 | 26 / 0 / 0 / 0 | 26 / 0 / 0 / 0 |
| 30 | 30 / 0 / 0 / 0 | 30 / 0 / 0 / 0 | 30 / 0 / 0 / 0 |
| 40 | 40 / 0 / 0 / 0 | 40 / 0 / 0 / 0 | 40 / 0 / 0 / 0 |
| 60 | 58 / 0 / **2** / 0 | 60 / 0 / 0 / 0 | 60 / 0 / 0 / 0 |
| 100 | 68 / 7 / **25** / 0 | 55 / 45 / 0 / 0 | 66 / 26 / 0 / 8 |
| 150 | 63 / 0 / **75** / 12 | 44 / 94 / 0 / 12 | 62 / 78 / 0 / 10 |

- 게이트웨이 거절(503 gw)은 **전 수준 0**. 수정 후 서킷 `orders`: failed 0, not_permitted 0 (두 실행 모두, `prometheus/05b_*.json`). bulkhead 최소 가용 69~100 / 100 (가득 차지 않음).
- 수준 100·150 은 **별도 실행**이다. 첫 실행(수준 10~150 × 2회, 7분)에서 100·150 이 전부 403 이었는데, 대기열 토큰 TTL 5분이 `setup()` 에서 만든 토큰의 수명을 넘겨서 생긴 시험 도구 문제다(TS-059). 그래서 같은 환경으로 100·150 만 다시 실행했다.
- 새로 나타난 것: **402 가 늘었다**(수준 150 에서 94·78 건). 전부 이전에도 있던 `INVENTORY_CONFIRM_FAILED` 경로이며, 수준 100 에서 7 건이던 것이 앞단이 열리면서 커졌다.

**Table 3** — 02 선착순 (500 VU, 재고 1,000, 수요 1,500, 기본 속도 제한). 수정 전 `sre/reports/02-flash-sale/`, 수정 후 `sre/reports/after-gateway-fix/02/`

| 항목 | 수정 전 (0.1.3) | 수정 후 (0.1.4) |
|---|---|---|
| 주문 시도 | 5,737 | 9,816 |
| 201 | **985** | **405** |
| 구간 TPS (같은 정의: 201 수 / 첫 시도~마지막 응답) | 12.15 | 5.59 |
| 409 SOLD_OUT | 248 | 0 (재고가 끝까지 안 팔림) |
| 402 | 15 | 1,388 |
| 429 (주문) | 352 | 372 |
| 503 게이트웨이 fallback | **4,128** | **526** |
| 503 주문→재고 불가 | 9 | **7,125** |
| 주문 지연 p50 / p95 / p99 (전 시도, 즉시 거절 포함) | 4.0 / 1,487 / 2,831 ms | 130 / 2,630 / 4,487 ms |
| 201 만의 지연 분포 | 기록 안 됨 | 기록 안 됨 |
| 호스트 CPU 유휴 | 평균 45.2% · 최저 14.8% | 평균 14.9% · 최저 1.25% (11개 중 8개가 20% 미만) |
| 노드 CPU 최대 / 메모리 최대 (kubectl top) | — / w1 55% w2 49% w3 52% | CPU w1 49 w2 45 w3 58% / 메모리 w1 54 w2 59 w3 62%, cp 73% |
| HPA | edge-gateway 3→6 | edge 6, inventory 4, order 5~7 (상한 8 미만) |

- 수정 후에도 남은 503 gw 526 은 **bulkhead 100 에 닿은 파드**의 정상 거절이다(한 파드가 최소 가용 1 까지 감). 서킷브레이커에는 `ignored` 670 으로 집계되고 `failed` 0, `not_permitted` 0.
- 수정 전 503 gw 4,128 건은 사라졌지만 요청이 줄어든 게 아니라 **더 멀리까지 도달**해 실패했다(시도 5,737 → 9,816).

### 4.4 정합성

**Table 4** — 사후 `verify-invariants.sh`

| 불변식 | 05 (10~60, 2회) | 05 (100·150, 2회) | 02 선착순 |
|---|---|---|---|
| 초과판매 | 0 | 0 | **0** |
| 중복결제 행 | 0 | 0 | **0** |
| 원장 차이(차변합 − PAID 금액합) | 0.00 | 0.00 | **0.00** |
| 전체 판정 | PASS | FAIL (I3, I4a/c/d) | FAIL (I3, I4a/c/d) |

- FAIL 은 **수정 전에도 있던 같은 항목**(수정 전 05: −7, 02: −15)이고 한계 5(결제 환불 뒤에도 재고 확정이 남아 "팔리지 않은 채 사라진 좌석")다. 수정 후 크기: 05(100·150) −191, 02 **−486**(예약 CONFIRMED 891 vs PAID 405). 핵심 불변식 세 가지는 유지됐지만, **앞단을 열면 이 결함이 처리량 시험에서 대량으로 드러난다**는 점이 이번의 가장 중요한 결과다. 이번 범위에서 고치지 않았다.

### 4.5 다음 병목

```mermaid
flowchart LR
    GW["게이트웨이\nbulkhead 100, 서킷 정상\n(수정 완료)"] --> ORD["order-payment\nHikari 대기 0, CPU 여유"]
    ORD --> INV["inventory-lock-service confirm\nHikari 풀 20, 대기 최대 74\n3초 대기 후 500 × 1,203"]
    INV -.->|"500 → 실패 1,873"| CB["주문 서비스의 inventory 서킷 OPEN\nnot_permitted 11,117 → 503 9,263"]
    style INV fill:#fadbd8,stroke:#c0392b
    style CB fill:#fadbd8,stroke:#c0392b
```

**Figure 3** — 병목이 한 칸 뒤로 옮겨간 모습(02, 구간 85초). 빨강이 새 병목과 그 연쇄.

| 후보 | 판정 | 근거 (Prometheus `http://192.168.67.28:30909`, 저장: `after-gateway-fix/prometheus/`) |
|---|---|---|
| **재고 서비스의 DB 커넥션 풀** | **주범** | confirm 요청 2,224 건 중 500 이 1,203 건·503 이 50 건. `hikaricp_connections_timeout_total{pool=inventory-write}` +1,258(주문 풀은 0). 풀 20 · `connection-timeout` 3 s 에 대기 최대 74(파드별 74/71/8). confirm p99 7.6 s. 풀이 막힌 이유로 `inventory_item` 단일 행 UPDATE 의 행 잠금 경합이 코드상 의심되지만 **직접 확인하지는 못했다**(재고 서비스의 ERROR 로그가 `trace_id has already been written` 로깅 오류에 묻힘) |
| 주문 서비스 | 증폭기 | 자체 inventory 서킷이 실패 1,873 후 OPEN, `not_permitted` 11,117, 503 9,263. 주문 서비스 Hikari 대기 0, 활성 5~12/30 |
| **DB 역할당 연결 수 한도** | 새로 발견한 제약 | 02 직후 HPA 가 주문 서비스를 3 → 7, 재고 서비스를 3 → 4 로 늘렸는데 **4번째 이후 파드가 기동 실패**(CrashLoopBackOff, `FATAL: too many connections for role`). 파드당 풀(주문 30, 재고 20) × 파드 수가 DB 역할의 연결 한도를 넘었다. 스케일아웃으로는 재고 풀 고갈을 풀 수 없다는 뜻 |
| 429 속도 제한 | 아님(여전한 상한) | 주문 429 가 372 로 수정 전(352)과 비슷. 이 정책이 단독 병목이 되려면 재고 쪽이 먼저 풀려야 한다 |
| Redis | 아님 | 파드 CPU 최대 0.05 코어 |
| 호스트(k6) | **배제 못함** | 호스트 유휴 평균 14.9% · 최저 1.25%, 11개 중 8개가 20% 미만. k6 프로세스 자체 CPU 는 낮고(최대 36) VM 합계 CPU 가 1,100~1,340% 라 병목은 VM 쪽이나, 이 값이 서버 측 지연을 키웠을 수 있다 |
| 게이트웨이 | 해소 | 서킷 failed 0 / not_permitted 0, bulkhead 최소 가용 1(한 파드만 한도 도달) |

### 4.6 남은 한계

- 수정 후 02 의 TPS 5.59 는 "수정 후 시스템의 성능"이 아니라 **재고 서비스가 포화된 상태의 값**이다. 게이트웨이 한도를 25 로 되돌리면 재고 쪽이 덜 포화되어 숫자가 더 좋아질 수도 있다(미측정). 그래서 "100 이 최적"이라고 주장하지 않는다.
- 각 시험은 02 1회, 05 수준당 2회. 호스트가 포화(유휴 1~15%)라 변동이 크다.
- 500/503 응답을 서킷 실패로 세지 않는 점, `INVENTORY_CONFIRM_FAILED` 후 재고 확정이 남는 결함(한계 5), 재고 확정의 단일 행 경합(추정)은 모두 이번에 고치지 않았다. 다음 작업은 재고 확정 경로(풀 크기·행 경합·재시도 정책)와 한계 5 의 보상이다.
