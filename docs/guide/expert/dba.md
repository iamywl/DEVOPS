# PostgreSQL DBA 를 위한 심화 문서

**결론**

- PostgreSQL 17.11 3대를 CloudNativePG(CNPG)로 돌리고, 커밋은 standby 1대의 WAL 기록을 기다린다(`ANY 1`). primary 강제 종료 3회에서 201 을 받은 주문 143건은 모두 남았다. 이 중 종료 전에 커밋돼 유실될 수 있었던 것은 49건이고, 동시 커밋 중의 종료는 시험하지 않았다.
- 쓰기 중단은 27.0~33.1초이고, 3회 중 1회가 목표 30초를 넘었다. 처음 기록한 24.3~27.3초는 성공한 요청을 **보낸** 시각까지만 센 값이었다(§4.1, TS-144).
- 한 행에 몰리던 재고 확정은 버킷으로 나눴다(코드 기본값 16, prod 128). 전체 백업과 WAL 로 복원한 값은 2회 모두 운영과 같았다. 비교한 것은 집계 4개다.
- 먼저 고칠 것은 **끝없이 커지는 표, DB 타임아웃 부재, 백업 저장소 용량, 장부 트리거의 빈틈**이다(§6). 재시도해도 돈이 어긋나던 결함(TS-146)은 주문 0.2.15 로 고쳤다.
- 복제본 3대의 디스크는 모두 같은 맥 안에 있다. 맥이나 SSD 를 잃으면 동기 복제도 소용없다.

버전과 Gate 상태는 [`PROGRESS.md`](../../../PROGRESS.md) 를 본다. 이 문서는 2026-12-23 의 코드와 원본 기록을 읽고 썼다. 클러스터가 꺼져 있어 실행 중인 DB 는 조회하지 않았다.

## 1. 구조
```mermaid
flowchart TB
  APP["서비스 5개<br/>HikariCP"] -->|"pg-main-rw"| P["primary"]
  APP -->|"pg-main-ro<br/>카탈로그 조회 · 대사 조회"| S["standby 2대"]
  P -->|"스트리밍 복제<br/>ANY 1 이 커밋을 확인"| S
  P -->|"WAL 보관 (gzip)"| B["백업 저장소<br/>platform 클러스터"]
  S -->|"전체 백업, 매일 02:00 UTC"| B
```

DB 5개(catalog, inventory, orders, ledger, audit)가 한 인스턴스를 함께 쓴다([`databases.yaml`](../../../infra/data-ha/base/cnpg/databases.yaml)). 그래서 WAL, `max_connections`, 장애 범위도 공유한다. 전체 백업은 standby 를 우선한다(`scheduled-backup.yaml:1`).

| 항목 | prod 값 | 위치 |
|---|---|---|
| 인스턴스, 배치 | 3대, 노드마다 1대 강제 | [`patch-cnpg.yaml`](../../../infra/data-ha/overlays/prod/patch-cnpg.yaml)`:6,36` |
| 동기 복제 | `any` 1, `dataDurability: required`, `failoverQuorum: true` | 같은 파일 `:28-32` |
| 자원 | 메모리 3Gi, `shared_buffers` 512MB, 데이터 15Gi, WAL 5Gi | 같은 파일 `:7-21` |

## 2. 가용성 설계
### 2.1 동기 복제가 보장하는 것
`synchronous_commit` 은 기본값 `on` 이다. 아래는 PostgreSQL 과 CNPG 의 일반 동작이며 이 저장소에서 따로 시험하지 않았다.

- `on` 은 standby 의 **디스크 기록(flush)** 까지 기다리고 재생(apply)은 기다리지 않는다. 따라서 `-ro` 조회는 방금 커밋한 값을 못 볼 수 있다.
- `required` 는 standby 가 0대면 쓰기를 멈춘다. 가용성보다 유실 방지를 택한 것이다.
- `failoverQuorum` 은 동기 확인을 받은 standby 가 승격 후보에 있다고 확신할 때만 승격한다. 3대에서 primary 와 standby 1대를 함께 잃으면 남은 1대가 최신인지 알 수 없어 **자동 승격이 멈춘다**. 이 경우의 시험 기록은 찾지 못했다.

### 2.2 페일오버 순서
```mermaid
sequenceDiagram
  participant C as 주문 프로브
  participant O as CNPG
  participant A as pg-main-1
  participant B as pg-main-2
  Note over A: T0 강제 종료 (유예 0초)
  C->>A: 0.85초부터 주문 실패 (503)
  O->>O: 1.35초 Failing over
  C->>B: 25.26초에 주문 전송 (응답 대기)
  O->>B: 26.29초 승격과 rw 전환 관측
  B-->>C: 33.91초에 201 도착
  A->>B: 38.54초 standby 로 복귀, 3/3 정상
```

위 시각은 0.2.13 의 1회차다([`mttr.json`](../../../sre/reports/e3-cnpg-kill-0.2.13/run1/mttr.json), [`probe-gw-order.tsv`](../../../sre/reports/e3-cnpg-kill-0.2.13/run1/probe-gw-order.tsv)). 장애 감지는 약 1초인데 `Failing over` 에 약 25초 머문다. 그 안에서 무엇을 기다렸는지는 **확인하지 못했다**. CNPG 는 승격 전에 standby 들의 WAL receiver 가 멈추기를 기다리므로(추론) 여기부터 본다. 실험 폴더에 오퍼레이터와 PG 로그가 없다. 시간을 줄이려면 이 로그부터 남겨야 한다.

### 2.3 "정상" 표시를 믿을 수 없었던 일 (TS-047)
CNPG 가 `healthy, 3/3` 이라고 한 약 13분 동안 `pg-main-3` 은 복제하지 못했다. 승격 지점(`0/27000000`)을 **지난** 옛 타임라인의 WAL 을 이미 받았기 때문이다. `pg_waldump` 로 갈라진 구간에 COMMIT 이 없음을 확인한 뒤 PVC 를 지우고 다시 복제했다([TS-047](../../troubleshooting/README.md)). 상태 점검은 오퍼레이터 표시가 아니라 `pg_stat_replication` 의 행 수로 해야 한다. [`verify.sh`](../../../infra/data-ha/scripts/verify.sh)`:63` 이 그렇게 한다.

### 2.4 연결 예산
롤 한도 = (HPA 최대 + 배포 중 추가 1) × 파드당 풀이다. PgBouncer 는 없다.

| 롤 | 최대 파드 | 쓰기 풀 → primary | 읽기 풀 → standby | 롤 한도 |
|---|---|---|---|---|
| inventory | 8+1 | 15 → 135 | — | 135 |
| order | 8+1 | 15 → 135 | — | 135 |
| catalog | 8+1 | 2 → 18 | 6 → 54 | 54 |
| ledger | 3+1 | 5 → 20 | 3 → 12 | 20 |
| audit | 4+1 | 4 → 20 | — | 20 |
| **합** | | **328** | 66 | **364** |

근거는 [`overlays/prod/kustomization.yaml`](../../../infra/data-ha/overlays/prod/kustomization.yaml)`:23-33` 과 각 서비스의 `hpa.yaml`, `deployment.yaml` 이고, 주문·재고의 풀 15 는 [prod overlay](../../../infra/k8s/overlays/prod/kustomization.yaml)`:232-237, 309` 에 있다. `max_connections` 400 에서 예약 3과 운영용 약 8을 빼면 389 이므로, 롤 한도가 모두 차도(364) 서버 한도는 넘지 않는다. **남은 틈(추정)**: 승격은 기존 읽기 연결을 끊지 않는다. standby 가 primary 가 되면 읽기와 쓰기가 한 서버에 몰린다. 읽기가 standby 2대에 고르게 있었다면 ledger 가 6 + 20 = 26 으로 한도 20 을 먼저 넘는다. 읽기가 모두 그 서버에 있었다면 catalog 도 54 + 18 = 72 로 한도 54 를 넘는다. 한도를 쓰기 + 읽기로 올리면 합이 394 라 389 를 넘으므로 `max_connections` 도 함께 고쳐야 한다. 이때 먼저 나는 오류는 `max_connections` 초과가 아니라 `too many connections for role` 이다. 최대 파드 상태의 페일오버는 시험하지 않았다.

## 3. 스키마와 트랜잭션 설계
### 3.1 재고: 핫 로우를 버킷으로
확정 트랜잭션은 재고 행의 잠금을 **복제 확인이 끝날 때까지** 쥔다. 한 행이면 커밋이 직렬화된다. 0.2.0 에서는 표본마다 `Lock:transactionid` 대기가 6~27건이었고 재고 1,000개를 다 팔지 못했다(TS-100).

```mermaid
flowchart TB
  Q["확정 q장"] --> F{"잠기지 않은 버킷에<br/>q장이 있나?"}
  F -->|"예: SKIP LOCKED"| U["그 버킷 1행 갱신"]
  F -->|"아니오"| G{"한 버킷에<br/>q장이 들어가나?"}
  G -->|"예"| W["후보를 잠금 없이 조회<br/>조건부 UPDATE 로 1행만 대기"]
  G -->|"아니오, 합은 충분"| M["모든 버킷을 번호순으로 잠그고<br/>나눠서 차감"]
  G -->|"합이 부족"| X["거절"]
```

- **상한**: 버킷마다 `CHECK (sold <= capacity)` 가 있고 capacity 의 합이 총좌석이다([`V3`](../../../services/inventory-lock-service/src/main/resources/db/migration/V3__stock_buckets.sql)`:13-22`). 버킷을 거치는 확정은 한도를 넘지 못한다. 다만 예약 합계와 `sold` 가 같다는 것은 DB 가 강제하지 않는다. V3 이전 데이터는 capacity 를 `GREATEST(total, sold)` 로 옮겨 합이 총좌석보다 클 수 있다. 취소는 `reservation_allocation` 에 적힌 버킷으로 돌려준다.
- **대기 경로**: 처음에는 `ORDER BY … LIMIT 1 FOR UPDATE` 로 기다렸다. 격리 수준은 PostgreSQL 기본값인 READ COMMITTED 다(바꾼 설정을 찾지 못했다). 이 문장은 재검사에서 탈락한 행의 잠금도 계속 쥐어 교착이 났다(반복 시험 40회 중 6회). 잠금 없는 조회와 1행 UPDATE 로 바꾼 뒤 0회다([`StockBuckets.java`](../../../services/inventory-lock-service/src/main/java/com/devops/ticketing/inventory/StockBuckets.java)`:79-87`, TS-112). 이론상 순환은 남아 있어 최대 3회 시도한다.
- **16 의 근거는 약하다.** 동시 확정 수보다 적당히 크게 잡은 기본값이고 최적이라는 측정은 없다(TS-110). prod 는 `INVENTORY_BUCKETS=128` 이며([`kustomization.yaml`](../../../infra/k8s/overlays/prod/kustomization.yaml)`:296-310`), 다른 변경과 함께 적용해 단독 효과를 모른다.
- **상한 추정**: 상한은 버킷 수 ÷ 잠금 시간이다. §4.2 의 커밋 지연 38ms 만 넣으면 16개는 초당 약 420건, 128개는 약 3,400건이다. 문장 왕복 시간은 뺐으므로 실제는 더 낮다.
- **재적재 주의**: 재고를 다시 적재하면 버킷을 지우고 `sold=0` 으로 만든다(`StockBuckets.java:128-134`). 판매 중에는 쓰면 안 된다.

### 3.2 무중단 스키마 변경
```mermaid
flowchart LR
  A["1. EXCLUSIVE 잠금<br/>쓰기만 차단"] --> B["2. 버킷 생성<br/>값 복사"] --> C["3. 옛 테이블<br/>이름 변경"] --> D["4. 같은 이름의 뷰<br/>UPDATE 트리거"] --> E["5. 수축<br/>아직 안 함"]
  style E fill:#fdebd0,stroke:#b9770e
```

옛 파드가 `inventory_item.sold_quantity` 를 UPDATE 하면 `INSTEAD OF` 트리거가 버킷에 나눠 넣고, 한도를 넘으면 `check_violation` 을 낸다(`V3:48-92`). DBA 가 볼 점은 세 가지다.

1. **UPDATE 만 호환된다.** INSERT·DELETE 트리거가 없다. 초기 버전의 확정은 `INSERT … ON CONFLICT` 였으므로 거기서 바로 올리면 실패한다. `INSTEAD OF` 트리거가 있는 뷰는 이 문장을 지원하지 않으므로 트리거를 더해도 풀리지 않는다(일반 지식). 직전 버전만 전제한 설계다.
2. **`lock_timeout` 이 없다.** 이름 변경은 `ACCESS EXCLUSIVE` 잠금이 필요하다. 긴 조회가 있으면 마이그레이션이 기다리고 뒤따르는 조회도 막힌다.
3. **수축이 빠졌다.** V3 주석은 V4 에서 옛 테이블을 지운다고 했지만 실제 V4 는 가격표다. `inventory_item_legacy`, 뷰, 트리거가 남아 있다.

주문 DB 의 V2~V4(주문 0.2.15)는 옛 파드와 함께 돌 수 있게 나눴다. V2 는 새 상태의 제약을 `NOT VALID` 로 걸고 V3 에서 검증하며(`lock_timeout` 3초), 트리거로 옛 버전이 확정된 환불을 되돌리지 못하게 한다. V4 는 결제 행에 멱등키와 주문 내용을 남긴다. prod 배포 중 1초 간격 요청 98건에 실패는 없었다.

### 3.3 멱등키 선점만 비동기 커밋
```mermaid
sequenceDiagram
  participant S as 주문 서비스
  participant P as primary WAL
  participant R as standby
  participant G as 결제
  S->>P: ① 키 선점 (비동기, 바로 반환)
  S->>P: ② 결제 의도 INITIATED (동기)
  P->>R: ①과 ②의 WAL 을 순서대로 전송
  R-->>S: ② 기록 확인 = ①도 기록됨
  S->>G: ③ 결제 호출
  S->>P: ④ 주문 + Outbox + 키 완료 (동기)
```

선점은 고객에게 답한 내용이 아니므로 복제를 기다릴 필요가 없다. WAL 은 순서가 있어 ②의 확인이 ①까지 보장한다. 결제 의도가 이미 있는 재시도도 주문 0.2.15 부터는 결제 행을 동기 커밋으로 갱신한 뒤(`OrderService.touchOpenPayment`) 결제를 부르므로 같은 보장이 유지된다(코드로 추론). ①과 ② 사이에 페일오버가 나면 선점은 사라질 수 있지만 아직 결제 전이고, ④가 upsert 로 행을 다시 만든다([`IdempotencyStore.java`](../../../services/order-payment-service/src/main/java/com/devops/ticketing/order/IdempotencyStore.java)`:37-66`). `set_config(…, true)` 는 그 트랜잭션에만 적용되며, 풀 연결에 남지 않는지 통합 테스트로 확인한다([`OrderIdempotencyIT.java`](../../../services/order-payment-service/src/test/java/com/devops/ticketing/order/OrderIdempotencyIT.java)`:233-241`).

**이 논리가 덮지 못하는 경우(코드로 추론, 미재현)**

1. 첫 실행이 60초 넘게 멈추면 다른 요청이 키를 넘겨받는다(`:52-57`). 페일오버가 없어도 두 실행이 겹친다.
2. 선점이 페일오버로 사라진 뒤 재시도가 같은 키를 잡아도 겹친다.
3. 결제를 시작하기 전에는 `discard()` 가 소유자를 확인하지 않아, 실패한 첫 실행이 두 번째의 선점을 지울 수 있다. 결제가 시작된 뒤에는 `release()` 가 키를 남긴다.

이때 주문과 결제 행은 유니크 제약으로 1건이지만, **결제사 호출이 두 번 나가지 않는다는 보장은 결제사의 멱등성**에 달려 있다. 현재 결제기는 모의 부품이다([한계 10](../../known-limitations.md#l10)). 선점 행에 소유자 토큰을 두면 `release()` 문제는 막는다.

### 3.4 Outbox
- 업무 변경과 같은 트랜잭션에 이벤트를 넣는다. 릴레이는 200ms 마다 `sent_at IS NULL … ORDER BY id LIMIT 100 FOR UPDATE SKIP LOCKED` 로 읽는다. 파드가 여럿이면 다른 묶음을 동시에 보내므로 전역 순서는 없다([`OutboxRelay.java`](../../../services/common/src/main/java/com/devops/ticketing/common/outbox/OutboxRelay.java)`:72-137`).
- 부분 인덱스 `(id) WHERE sent_at IS NULL` 은 미발송 행만 담아, 표가 커져도 폴링 비용은 적체량을 따른다. vacuum 이 밀리면 이미 보낸 행의 죽은 항목도 지나가야 한다. 발송 표시는 비동기 커밋이다. 잃으면 다시 보내고 소비자가 `eventId` 로 거른다.
- **정리 작업이 없다.** 저장소에서 `outbox` 와 `processed_events` 를 지우는 코드나 작업을 찾지 못했다. 완료되지 않은 `IN_PROGRESS` 키도 남는다. 주기적으로 지우는 것은 완료된 멱등키(24시간)뿐이다. 결제된 주문 1건은 orders DB 에 Outbox 2행을 남긴다.
- **HOT 갱신이 안 된다(PostgreSQL 일반 동작).** `sent_at` 이 부분 인덱스의 조건에 있어, 발송 표시마다 PK 와 `event_id` 인덱스에도 새 항목이 생긴다.
- **Kafka 응답을 기다리는 동안 트랜잭션이 열려 있다.** 발송 제한은 10초다. Kafka 가 느리면 행 잠금과 vacuum 기준점이 그만큼 붙잡힌다.

### 3.5 장부
`ledger_posting` 은 `posting_date` 로 월별 파티션을 나눈다. V2 가 지난달부터 12개월 뒤까지 만들고, 앱이 기동 때와 매일 앞날의 파티션을 채운다. 없는 달의 이벤트가 오면 게시 트랜잭션 **밖에서** 먼저 만든다(`LedgerPostingService.java:68,103-108`).

| 장치 | 막는 것 | 막지 못하는 것 |
|---|---|---|
| 지연 제약 트리거([`V1`](../../../services/settlement-ledger-service/src/main/resources/db/migration/V1__ledger_schema.sql)`:63-88`) | 차변 ≠ 대변인 분개의 COMMIT | **이미 있는 분개에 행을 더 넣는 것.** 트리거가 `journal_entry` INSERT 에만 있다. 날짜가 다른 행을 함께 넣어도 통과한다. 합계를 분개 날짜의 행만으로 센다(`:76`) |
| 추가 전용 트리거(`:91-105`) | UPDATE, DELETE | TRUNCATE(통합 테스트도 이걸로 표를 비운다, `LedgerPostingIT.java:58`), 파티션 분리. 앱 롤이 소유자라 트리거를 끌 수도 있다 |
| 유니크(`event_id`, `order_id`) | 같은 주문의 이중 분개 | 유실된 이벤트([한계 1](../../known-limitations.md#l1)) |

지연 트리거를 쓴 이유는 분개를 먼저 넣고 차변·대변을 차례로 넣어 중간에는 늘 불균형이기 때문이다. 불균형 커밋 거부와 수정·삭제 거부는 통합 테스트가 있다(`LedgerPostingIT.java:110-132`). 파티션을 분리하거나 보관하는 절차는 없고, `journal_entry` 는 파티션이 아니라 계속 커진다. `CREATE TABLE … PARTITION OF` 는 부모에 `ACCESS EXCLUSIVE` 잠금을 걸므로, 새 달은 미리 만들어 두는 편이 안전하다.

## 4. 실측값
### 4.1 primary 강제 종료 (prod, 주문 0.2.13, 2026-12-23, 3회)
| 회차 | 승격 관측 | 기록된 쓰기 중단 | 첫 성공 **응답**까지 | 3/3 정상 | 201 / DB PAID |
|---|---|---|---|---|---|
| 1 | 26.29초 | 24.41초 | **33.06초** | 38.54초 | 46 / 46 |
| 2 | 25.54초 | 27.27초 | 27.66초 | 36.88초 | 48 / 48 |
| 3 | 25.26초 | 24.31초 | 26.98초 | 36.35초 | 49 / 49 |

- 세 번째 열은 [`mttr_analyze.py`](../../../sre/scripts/mttr_analyze.py) 의 `outage_s`(첫 성공 요청을 **보낸** 때까지, 옛 값)이고 네 번째 열은 `outage_answered_s`(응답을 받은 때까지)다. 1회차의 첫 성공 요청은 8.65초 걸렸고 원인은 조사하지 않았다.
- **경보**: primary 가 없어도 울리지 않던 규칙을 고쳐 2026-12-23 밤에 적용했다. 실제 장애로 울려 보지는 않았다([TS-145](../../troubleshooting/README.md)).
- 프로브는 응답을 받은 뒤 1초 쉰다. 실패 응답이 약 3초 걸려 장애 중 실제 간격은 약 **4초**(시간 초과 때 약 11초)다. 초 단위 비교에는 거칠다. 한 번에 1건씩 보낸 시험이라, 대량 쓰기 중의 유실은 재지 않았다. 컨트롤 플레인이 살아 있는 조건이다([한계 9](../../known-limitations.md#l9)). 원본: [`e3-cnpg-kill-0.2.13/`](../../../sre/reports/e3-cnpg-kill-0.2.13/README.md).

### 4.2 커밋 비용 (prod PG 의 임시 DB, `pgbench` 15초씩, 2026-12-23)
| 조건 | 연결 | 평균 지연 | TPS |
|---|---|---|---|
| 동기 복제 | 1 | 16.1 ms | 62 |
| 동기 복제 | 60 | 36.8 ms | 1,628 |
| 동기 복제 (2회) | 120 | 38.1 / 35.7 ms | 3,153 / 3,362 |
| `local` (복제 안 기다림) | 60 | 25.1 ms | 2,394 |
| `off` | 60 | 1.1 ms | 55,726 |

원본에는 연결 20개(41.5 ms, 482 TPS)도 있다. 60개보다 느린 이유는 모른다. 연결 60개에서 지연의 큰 몫은 복제가 아니라 디스크 동기화다. 노드 3대가 맥의 디스크 하나를 나눠 쓴 값이다. WAL 동기화는 초당 약 80회였고, 연결이 늘면 여러 커밋이 한 번에 묶여 TPS 가 오른다. 한 문장짜리 INSERT 시험이므로 주문 처리량으로 읽으면 안 된다([원본](../../evidence/gate5-20261223/pgbench-prod.txt)). TS-125 는 대기 이벤트만 보고 "PG 커밋이 병목"이라 했다가 이 측정으로 정정했다. 이후 확인한 쓰기 병목은 맥 호스트 CPU 다(TS-140).

### 4.3 백업과 복원
- **보관 중단([TS-141](../../troubleshooting/README.md))**: 부하 시험의 WAL 로 SeaweedFS 볼륨 30개가 모두 차, 디스크는 45% 만 찼는데도 약 4시간 반 동안 보관이 실패했다. 옛 primary 도 밀린 WAL 을 내보내지 못해 복귀하지 못했다. 볼륨을 56개로 늘려 풀었다. 보관이 막히면 WAL 이 DB 노드에 쌓이고 디스크가 차면 primary 가 멈춘다. local-path 는 PVC 크기를 강제하지 않아 WAL 5Gi 는 실제 상한이 아니다. 지속 시간과 용량은 TS-141 의 서술이며 원본 로그는 저장소에서 찾지 못했다. 백업 실패와 이후 성공은 [상태 출력](../../evidence/gate5-20261223-pm/backup-status.txt)에 있고, 성공한 백업은 약 15분 걸렸다.
- **경보**: 미보관 WAL 5개 초과가 10분, 전체 백업 실패 뒤 성공 없이 30분([`incident-gap-alerts.yaml`](../../../observability/rules/incident-gap-alerts.yaml) 의 `PostgresWalArchiveStuck`, `PostgresBaseBackupFailed`). 실제로 울리는지 시험한 기록은 찾지 못했다.

| 복원 훈련 (2026-12-23) | 시간 | 주문 | 결제 완료 금액 | 분개 | 확정 좌석 |
|---|---|---|---|---|---|
| [1회](../../evidence/ops-automation-20261223/restore-drill.txt) | 114초 | 699,625 | 145,699,676,000 | 664,424 | 665,253 |
| [2회](../../evidence/ops-automation-20261223/restore-drill-2.txt) | 125초 | 699,626 | 145,700,116,000 | 664,425 | 665,255 |

복원 값은 두 번 모두 운영과 같았다. 이 시간은 **임시 DB 1대가 정상이 될 때까지**이고, standby 추가와 앱 전환은 빠져 있다. 최신 시점까지 되살린 것이며 특정 시점 복구(PITR)는 시험하지 않았다. DB 크기와 하루 WAL 양은 기록이 없어, 데이터가 커질 때의 시간은 말할 수 없다. 훈련은 시작 전에 WAL 을 강제로 넘기므로(`restore-drill.yml:36-48`) 갑작스러운 전체 손실의 RPO 를 보여 주지 않는다.

## 5. 버린 대안
| 대안 | 버린 이유 | 기록 |
|---|---|---|
| 동기 복제 전체 해제 | 빨라질 수 있어도 커밋된 주문을 잃을 수 있다 | TS-121 |
| 주문 풀 20 | 9 × 20 = 180 이면 전체 합이 당시 한도 300 을 넘는다. 15 로 정했다 | TS-121 |
| 버킷을 `FOR UPDATE` 로 대기 | 교착 발생 | TS-112 |
| CNPG 내장 백업 설정 | 1.26 부터 폐기 예정이라 플러그인을 택했다 | [`data-ha`](../../../infra/data-ha/README.md) §3 |
| `commit_delay` 8ms | 연결 120개에서 3,153 → 5,068 TPS 였지만 넣지 않았다. **이유를 적은 기록이 없다** | [pgbench](../../evidence/gate5-20261223/pgbench-prod.txt) |

## 6. 한계와 고치는 순서
| 순서 | 문제 | 제안 |
|---|---|---|
| 1 | **열린 결제를 찾는 작업이 `payments` 전체를 읽는다.** 재시도하지 않는 주문을 환불하려고 파드마다 2분에 한 번 상태로 찾는데 인덱스가 없다(주문 0.2.15). 약 74만 건에서 1회 약 20ms 였고(부하 없음) 표가 커지면 늘어난다 | 지금은 쓰기 비용을 아끼려고 두지 않았다. 스캔 시간을 지켜보다 부담이 되면 오래된 결제를 옮기거나 한 파드만 찾게 한다. 자세히는 [분산 트랜잭션](./transactions.md) §3.2 |
| 2 | Outbox 와 `processed_events` 가 끝없이 커진다 | 발송 후 며칠 지난 행을 작은 묶음으로 삭제. 양이 많으면 일별 파티션 |
| 3 | 서버의 `statement_timeout`·`lock_timeout`·`idle_in_transaction_session_timeout`, JDBC 의 `socketTimeout` 설정을 찾지 못했다. 노드가 응답 없이 사라지면 연결이 오래 매달릴 수 있다(추정) | 롤별 타임아웃과 JDBC 소켓 타임아웃을 넣고 **노드 단절**로 시험 |
| 4 | 백업 볼륨 상한 28GB 가 선언한 PVC 20Gi 보다 크고, 저장소가 같은 맥에 있다. 맥을 잃으면 DB 와 백업을 함께 잃는다 | 보관 14일에 필요한 용량 계산, 다른 장비로 복사 |
| 5 | 장부에 나중에 끼워 넣은 행을 막지 못한다 | 분개의 모든 줄을 합산하는 지연 제약 트리거, 날짜 일치를 강제하는 복합 외래 키, 파티션마다 TRUNCATE 트리거. 소유자 롤과 앱 롤을 나누려면 앱이 하는 파티션 생성을 먼저 별도 작업으로 옮긴다 |
| 6 | 수축 마이그레이션이 남았다 | 옛 파드가 없음을 확인하고 새 버전 번호로 뷰·트리거·옛 테이블 제거 |
| 7 | 페일오버 25초의 내역을 모른다 | 오퍼레이터·PG 로그를 남기고 다시 측정 |

## 7. DBA 가 물을 질문
1. **`ANY 1` 이면 RPO 0 인가?** primary 1대만 잃는 경우 동기 커밋은 그렇게 설계됐고, 3회 시험에서 유실이 없었다. 비동기로 둔 선점과 발송 표시는 예외다. 3대를 모두 잃으면 마지막으로 보관된 WAL 까지만 복구된다. 한가할 때의 간격은 `archive_timeout` 이 정하는데 매니페스트에 없다. CNPG 기본값(5분으로 알고 있으나 확인하지 못함)을 따른다.
2. **왜 PgBouncer 가 없나?** 지금은 최대 요구 328 이 한도 안에 들어간다. 파드나 풀을 더 늘리면 필요하다. 트랜잭션 풀링으로 바꿀 때도 `set_config(…, true)` 는 트랜잭션 안에서 끝나 문제가 없다. 준비된 문장 설정은 따로 확인해야 한다.
3. **`SKIP LOCKED` 면 자리가 있는데 매진이라 답하지 않나?** 잠긴 버킷만 남으면 합계를 다시 보고 1행을 기다린다. 그래도 안 되면 모든 버킷을 잠그고 정확히 센다.
4. **파티션이 조회에 도움이 되나?** 대사는 `posting_date` 하루치라 한 파티션만 읽는다. `order_id` 만으로 찾으면 모든 파티션의 인덱스를 본다. 주된 이득은 오래된 달을 떼어 내기 쉬운 것인데 그 절차는 아직 없다.
5. **vacuum 은 괜찮은가?** 확인하지 못했다. 표별 autovacuum 설정이 없고 bloat 측정 기록도 찾지 못했다. 버킷 표는 갱신이 잦지만 갱신 열에 인덱스가 없어 HOT 이 가능하다. 먼저 볼 것은 `outbox` 와 `idempotency_keys` 다.
