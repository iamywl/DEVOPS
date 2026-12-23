# sre/ — 부하 · 카오스 · 복구 시간 · 정합성

> **12-23 밤 추가**: 결제 도중 서버를 죽이는 실험에서 옛 버전은 24건 중 14건을 환불하지 않았고, 주문 0.2.15 는 11건을 모두 정리했다([E7](reports/e7-refund-drill/README.md)). 현재 배포본의 쓰기는 178.1 / 200.4 TPS, 수정 전과 차이가 보이지 않는다([보고서](reports/02-write-refund-fix/README.md)).
>
> **12-23 오후 추가**: 쓰기 207.4 / 206.4 TPS, 병목은 맥 CPU([보고서](reports/02-write-host-cpu/README.md)) · HPA 6개·5개 확장 뒤 노드 메모리 고갈([보고서](reports/03-hpa-node-memory/README.md)).
>
> **2026-12-23 오전 (Gate 5 판정 버전)**: 쓰기 192.7 / 238.8 TPS([02](reports/02-write-0.2.13/README.md)) · 읽기는 Nginx 캐시 끔 2,000 RPS p95 47~189 ms, 3,500 RPS 503 13.78%([01](reports/01-read-spike-edge-cache/README.md)) · HPA 7개 중 4개 확장([03](reports/03-hpa-edge-cache/README.md)) · PG 종료 주문 중단 27.0~33.1초([E3](reports/e3-cnpg-kill-0.2.13/README.md)) · 카나리 롤백 6.4~9.6초([E2](reports/e2-canary-delay-0.2.13/README.md)). **Gate 5 FAIL.** 아래 본문은 **12-04 실행 전에 쓴 계획서**다. 표의 "미실행"은 그날 기준이고, 이후 01·03·04·E1·E2·E5·E6 도 실행했다([전체 결과](reports/README.md)).

> **상태: 2026-12-04 16:36~17:06 KST 에 축소 실행함** — 05, 02, E3(3회), E4(변형 포함)만 실행, 나머지는 "미실행". 결과와 해석은 [`reports/README.md`](./reports/README.md), 아래 5.5 표는 그 요약이다. (이하 본문의 "추정/설정" 표기는 준비 당시 것이며 실측이 아니다.)
> 표기 규칙: **목표**(DEVELOPMENT_PLAN §2, 미검증) · **설정**(매니페스트/코드에 적힌 값) · **추정**(실행 전 예상, 측정 아님) · **측정**(실행 출력에서 인용).

## 1. 이 Phase 가 증명/반증하려는 것

```mermaid
flowchart TB
    Q["질문: 통합 테스트 23건이 통과한 코드가\n부하와 장애 아래에서도 '초과판매 0 · 중복결제 0 · 장부 오차 0'을 지키는가?"]
    Q --> A["A. 용량\n조회 RPS/p95/캐시 적중률 (목표 2,000~5,000+ RPS · p95 50ms · 적중 95%)\n주문 TPS (목표 500~1,000+, 500+ 동시 VU)"]
    Q --> B["B. 정합성\n부하 직후 DB·Redis·원장에서 직접 확인\n(응답이 아니라 저장소의 상태)"]
    Q --> C["C. 복구\nPod Kill · 카나리 롤백 · CNPG 승격\n(목표 MTTR 30s · 롤백 60s 미만)"]
    Q --> D["D. 알려진 한계의 재현/반증\ndocs/known-limitations.md 의 G1~G10, O1\n(사용자 방침: 고치지 말고 재현·측정만)"]
    A --> R["결과는 sre/reports/ 원본 + 런북(실제 발생한 것만)"]
    B --> R
    C --> R
    D --> R
```

**Figure 1** — 측정 → 판정 → 기록 흐름. A·C 는 목표값과 비교하고, B·D 는 "깨졌는가/안 깨졌는가"만 판정한다. 목표 미달은 기준을 낮추지 않고 원인을 분석해 그대로 보고한다.

## 2. 실험 매트릭스 (무엇이 무엇을 검증하나)

```mermaid
flowchart LR
    subgraph K6["k6 (호스트)"]
      T1["01 read-spike"]
      T2["02 flash-sale"]
      T3["03 hpa-cascade"]
      T4["04 soak-gc"]
      T5["05 gateway-burst"]
    end
    subgraph CH["Chaos Mesh (prod)"]
      E1["E1 was-kill\norder-payment 파드"]
      E2["E2 canary-delay\n700ms(+300ms 대조)"]
      E3["E3 cnpg-kill\nprimary"]
      E4["E4 redis-kill\nmaster"]
      E5["E5 kafka-kill\n브로커"]
      E6["E6 redis-partition\nmaster 고립"]
    end
    subgraph LIM["known-limitations"]
      G1["G1 CB가 정상 주문 503"]
      L2["2 Redis 페일오버 차감 유실"]
      L3["3 고립된 옛 master 쓰기"]
      L4["4 고아 INITIATED/IN_PROGRESS"]
      L5["5 환불됐는데 좌석 팔림"]
      L6["6 토픽 간 순서"]
      L8["8 토큰 재사용"]
      L9["9 CP 1대"]
      O1["O1 retry/dlq 그룹 복제"]
    end
    T5 --> G1
    T2 --> G1
    T2 --> L8
    E1 --> L4
    E1 --> L5
    E4 --> L2
    E6 --> L3
    E5 --> L6
    E5 --> O1
    E3 -.->|"CP 가 살아있는 조건의 값"| L9
    T1 -.-> P1["사전분석 P1: 게이트웨이 속도 제한이 상한"]
    T3 -.-> P1
```

**Figure 2** — 점선은 "그 한계/조건 아래에서 읽어야 하는 결과". 한계 1·7·10·11 은 부하/장애 실험으로 드러나는 성격이 아니라(코드 대조·정적 분석) 이번 Phase 의 직접 대상이 아니다. 단 한계 1 은 `verify-invariants.sh` 의 I6(주문 DB ↔ 원장 직접 대조)가 "교차 대사" 역할을 해서 부하 후에 부분적으로 확인한다.

## 3. 디렉토리

| 경로 | 내용 |
|---|---|
| `k6/lib/{config,metrics,flow,pool,summary}.js` | 환경변수 설정 · 상태코드별 카운터 · 대기열→토큰→주문 흐름(smoke.sh 와 동일 절차) · 티켓 풀 · JSON 요약 |
| `k6/01-read-spike.js` … `04-soak-gc.js`, `05-gateway-burst.js` | 부하 시나리오 4종 + G1 재현용 1종 |
| `scripts/run-load.sh` | 래퍼: 사전 조건 → 재고 적재 → k6 → 원시 결과 저장 → 사후 정합성 (`CONFIRM_LOAD=yes` 없으면 계획만 출력) |
| `scripts/verify-invariants.sh` | 정합성 검증(읽기 전용, PASS/FAIL, 실패 시 exit 1) |
| `scripts/collect-snapshot.sh` · `host-sampler.sh` · `cache-ratio.sh` | 측정 중 관측(HPA/PDB/재시작/서킷브레이커/JVM/Hikari/호스트 CPU/캐시 적중률) |
| `scripts/preflight.sh` | 사전 조건(노드·워크로드·데이터 계층·게이트웨이·속도 제한·호스트 CPU·dev 가동 여부) |
| `scripts/measure-mttr.sh` · `mttr_analyze.py` | 실험별 주입 + MTTR 계측 + 분석 (`CONFIRM_CHAOS=yes` 없으면 계획만 출력) |
| `scripts/loadgen.sh` · `loadgen-aggregate.py` | 클러스터 안 여러 파드에서 부하를 만들고 결과를 합친다. 메모리 감시를 함께 켠다 |
| `scripts/mem-guard.sh` | 워커 메모리가 85% 에 닿으면 부하를 지운다 |
| `scripts/refund-drill.py` | 결제 도중 주문 파드를 강제로 죽이고 환불을 확인한다(prod 전용, 약 18분, [E7](reports/e7-refund-drill/README.md)) |
| `scripts/pdb-check.sh` | Eviction 으로 PDB 가 실제로 막는지 확인 |
| `chaos/` | Chaos Mesh values · NS · 실험 매니페스트 01~06 · `validate-offline.sh` |
| `k8s/loadtest-overlay/` | (선택, 승인 필요) 게이트웨이 속도 제한을 시험용으로 푸는 Kustomize 오버레이 |
| `runbooks/` | 런북 5편([결제 도중 끊긴 주문](runbooks/interrupted-orders.md), DB·Redis 페일오버, 게이트웨이 503, 맥 잠자기)과 템플릿 |
| `reports/raw/<RUN_ID>-<test>/` | 원시 결과(**`.gitignore` 대상** — 사전 분석 P9) |

## 4. 측정 방법

### 4.1 k6 시나리오 요약

| 스크립트 | 시나리오 | 핵심 측정 | 목표(미검증)로 건 thresholds |
|---|---|---|---|
| `01-read-spike.js` | `ramping-arrival-rate`: 워밍 30s@100 → 60s 램프 → PEAK_RPS(설정 2,000) 120s 유지 → 하강. 조회 80% 목록 + 20% 상세 | RPS, p95/p99, 상태코드(200/429/503/기타), `dropped_iterations`, 캐시 적중률(서비스 메트릭 전/후 차이) | `p(95)<50ms`, `rate>=2000` |
| `02-flash-sale-contention.js` | `per-vu-iterations` 500 VU 가 t=0 에 동시에 대기열 입장 → 토큰 → 주문. 재고 1,000, 수요 500×3=1,500. 응답 없는 요청은 **같은 Idempotency-Key** 로 재시도 | 201/409(SOLD_OUT·IN_PROGRESS)/403/429/**503(게이트웨이 fallback / 주문서비스 / 기타를 분리)**, 대기열 대기시간, 주문 지연, 구간 TPS | `ord_201 rate>=500`; 가설 판정: `ord_503_gw_fallback==0`, `ord_429==0` |
| `03-hpa-cascade.js` | 단계적 RPS(설정 200→500→1000→1500→2000, 단계 90s) 혼합: 조회 85% · 대기열 5% · 주문 10%(티켓 풀 토큰 재사용) | HPA 연쇄(스냅샷 TSV), PDB `disruptionsAllowed`, 재시작/OOM | `dropped_iterations==0`, 429/503 `==0`(판정용) |
| `04-soak-gc.js` | `constant-arrival-rate` SOAK_RPS(설정 50) × SOAK_DURATION(기본 5m, 실제는 `--set SOAK_DURATION=2h`) | JVM heap·G1 pause·Hikari active/pending (`--jvm` 스냅샷 30s 간격) | 안정성 안전망만(에러율<1%, 카탈로그 p99<500ms) — **계획서에 soak 수치 목표가 없어 임의로 만든 기준임을 파일에 명시** |
| `05-gateway-burst.js` | 1 VU 가 동시성 수준(10,20,25,26,30,40,60,100,150)별로 서로 다른 티켓 N개로 `http.batch` 동시 주문, 수준 사이 20s 냉각 | 수준별 상태코드 분포(BURSTLEVEL 줄 → `burst-levels.jsonl`), CB/bulkhead 스냅샷 | G1 반증: `ord_503_gw_fallback==0` |

모든 스크립트: HTTP 상태코드별 카운터(`<prefix>_<status>`), `queue_wait_ms`, `order_latency_ms`, `handleSummary` 로 `SUMMARY_PATH` 에 JSON(임계값 판정 · 파생 지표 · 전체 메트릭) 출력. 환경변수로 `BASE_URL`·`TLS_VERIFY`·`EVENT_ID`·`SKU`·`VUS`·시간 지정(각 파일 머리말에 목록).

### 4.2 정합성 불변식 (`verify-invariants.sh`) — 흐름

```mermaid
flowchart LR
    K6["k6 가 본 값\n201 수, 응답 미확인 키 목록"] -.-> V
    subgraph SRC["권위 있는 원천"]
      ORD[("orders DB\nPAID 주문 · 수량 · 금액")]
    end
    subgraph CHK["대조 대상 (저장소를 직접 읽음)"]
      RED[("Redis\nstock 키 + hold(resv:expiry)")]
      INV[("inventory DB\nsold · CONFIRMED 예약")]
      PAY[("payments\nSUCCEEDED · INITIATED · 고아")]
      LED[("ledger DB\n분개 · 차변/대변 · 투영")]
      AUD[("audit DB\norder.paid 건수")]
      KAF[("Kafka\nlag · DLQ 증분 · outbox 미발송")]
    end
    ORD --> V{"verify-invariants.sh\nPASS / FAIL"}
    RED --> V
    INV --> V
    PAY --> V
    LED --> V
    AUD --> V
    KAF --> V
    V --> OUT["Oversell · Duplicate Charge · Ledger Diff\n+ Redis 보존식 차이(유실 개수)"]
```

**Figure 3** — 검증은 읽기 전용이며 정착(outbox 미발송 0 · lag 0)을 최대 180초 기다린 뒤 수행한다.

| ID | 판정 | 의미 / 연결 |
|---|---|---|
| I1 | PAID 수량 합 ≤ 초기 재고 | **초과판매** |
| I2 | Redis 잔여 재고 ≥ 0 | |
| I3 | Redis 잔여 + PAID + 진행중 hold = 초기 재고 | 차이 > 0 이면 "응답했던 차감이 사라짐"(한계 2·3 의 직접 측정). 차이 < 0 이면 미판매 |
| I4a~e | 재고 DB `sold` = PAID 수량, `sold ≤ total`, CONFIRMED 예약 수량 = PAID, 확정됐지만 PAID 아님(한계 5), PAID 인데 확정 없음 | |
| I5a~f | 결제 SUCCEEDED = PAID, PAID 아닌 주문의 SUCCEEDED 결제, 주문당 결제 2행 이상(**중복 청구 기록**), INITIATED 잔존, 시험 중 늘어난 고아 결제·IN_PROGRESS 멱등키(한계 4) | |
| I6a~f | 분개 수 = PAID 수, 투영 수, 차변합 = 대변합 = PAID 금액합(**Ledger Diff**), 감사 로그 수 | 대사 API(INFO)는 장부 내부 두 표만 비교(한계 1) → I6 이 더 강한 증거 |
| I7·I8·I9 | outbox 미발송 0, 컨슈머 lag 0, DLQ 증분 0(기준선 대비; 장애 시험은 `--allow-dlq`) | DLQ 건수는 그룹 수만큼 부풀어 보임(O1) |
| I10 | 클라이언트 201 수 vs DB PAID | DB < 클라이언트 = **응답한 성공이 사라짐**(FAIL), DB > 클라이언트 = 서버는 처리했는데 응답을 못 받음(INFO) |

### 4.3 MTTR 계측 정의 (측정 시계는 전부 이 호스트의 epoch ms)

```mermaid
sequenceDiagram
    autonumber
    participant H as 호스트 (measure-mttr.sh)
    participant P as 프로브 3종 (1Hz, 게이트웨이 경유)
    participant S as 상태 프로브 (0.5~3s)
    participant K as 클러스터
    H->>P: 시작 (조회 200 · 주문 201 · 대기열 입장 200)
    H->>S: 시작 (실험별 상태)
    Note over H,K: 정상 구간 BASELINE_S(기본 20s) — 이 구간의 비정상 프로브 수를 먼저 기록
    H->>H: T0 = 주입 직전 epoch
    H->>K: kubectl apply (Chaos Mesh CR)
    K-->>P: 첫 실패 = T_firstfail
    K-->>S: 상태 전이 시각들 (승격/교체/롤백)
    P-->>H: 연속 N(기본 5)회 성공 시작 = T_recovered
    Note over H: 사용자 체감 중단 outage_s = T_recovered - T_firstfail<br/>구간 지연 = 각 이벤트 시각 - T0
    H->>K: CR 삭제(원상복구) → SETTLE_S 추가 관측 → mttr_analyze.py
```

**Figure 4** — 해상도는 폴링 간격(게이트웨이 1s, CNPG 0.5s, Kafka ~5~6s)과 호출 지연만큼이다. 보고할 때 이 해상도를 함께 적는다. Kubernetes 객체 시각(`deletionTimestamp`, 이벤트)은 초 단위라 교차검증용으로만 쓴다.

| 실험 | 장애 시작(T0) | "복구 완료" 로 보는 것 | 공식 MTTR |
|---|---|---|---|
| E1 was-kill | apply 직전 | Deployment `readyReplicas == replicas` 로 복귀 | 주문 쓰기 프로브의 `outage_s` (없으면 "영향 없음") + deploy 복구 시각 |
| E2 canary-delay | 지연 주입(apply) 직전 | `Rollout.status.abort == true`(또는 AnalysisRun Failed) 후 카나리 파드 0개 + stable Ready == replicas | 주입 → 롤백 완료 초 (목표 60s 미만, 미검증). 카나리 배포 시작 → 완료도 병기 |
| E3 cnpg-kill | apply 직전 | `currentPrimary` 변경 · `pg-main-rw` EndpointSlice 가 새 primary · phase healthy & ready 3/3 | **주문 쓰기 프로브 `outage_s`** (사용자 체감) + 위 3개 구간 (목표 30s 미만, 미검증) |
| E4 redis-kill | apply 직전 | sentinel `get-master-addr-by-name` 이 다른 파드 · 3 파드 Ready | 대기열 입장 프로브 `outage_s` + **유실 개수(I3)** |
| E5 kafka-kill | apply 직전 | under-replicated 0 · outbox 미발송 0 · lag 0 | 구간별 시각 + 정합성 I6~I9 |
| E6 redis-partition | apply 직전 | duration(60s) 해제 후 재동기화 | 센티널 승격 시각 + **유실 개수(I3)** |

## 5. 실행 계획표

### 5.1 순서와 이유

```mermaid
flowchart TB
    G["0. Gate 4 PASS (observability 설치 끝) + 사용자 승인"] --> PRE["1. 준비: dev 정지(결정 D2) · 호스트 정리 · preflight"]
    PRE --> T5["2. 05 gateway-burst (G1 먼저 — 02 의 503 해석에 필요)"]
    T5 --> T2["3. 02 flash-sale (오버레이 없이, 정상 상태 기준선)"]
    T2 --> OV{"결정 D1:\n속도 제한 해제 오버레이?"}
    OV -->|"예: 적용"| T1["4. 01 read-spike (+ 03 hpa-cascade)"]
    OV -->|"아니오"| T1b["4'. 01/03 을 as-is 로 (429 가 결과)"]
    T1 --> REV["오버레이 원복"]
    T1b --> T4
    REV --> T4["5. 04 soak (기본 5분 스모크; 장시간은 D4)"]
    T4 --> CM["6. Chaos Mesh 설치"]
    CM --> E3["7. E3 cnpg-kill"]
    E3 --> E1["8. E1 was-kill (+02 부하) · pdb-check"]
    E1 --> E2["9. E2 canary-delay 700ms, 대조 300ms"]
    E2 --> E4["10. E4 redis-kill (+02 부하)"]
    E4 --> E5["11. E5 kafka-kill (+02 부하)"]
    E5 --> E6["12. E6 redis-partition (가장 위험 — 마지막)"]
    E6 --> RB["13. 런북 · PROGRESS.md · gate-verifier"]
```

**Figure 5** — 부하 시험을 먼저 하는 이유: Chaos Mesh 가 없는 깨끗한 상태의 기준선이 필요하고, G1 이 02 의 503 을 설명하는 열쇠이기 때문. 파괴력이 큰 실험(E6)은 맨 뒤.

### 5.2 실험별 계획 (소요는 **추정** — 측정 아님. 각 실험은 직전 실험이 복구된 상태에서 시작)

| # | 실험 | 가설 (known-limitations 연결) | 사전 조건 | 소요(추정) | 중단 기준 | 원상복구 | 결과 파일 |
|---|---|---|---|---|---|---|---|
| 2 | `run-load.sh 05` | **G1**: 파드당 동시 25 초과 시 bulkhead→CB 실패→OPEN→503. 503 이 (게이트웨이 파드 3 × 25) 부근부터 시작하고 수준이 오를수록 늘면 확증, 수준과 무관하면 반증/원인 미확정 | preflight PASS, 재고 100,000 적재(래퍼) | 10분 | 노드 NotReady, 게이트웨이 재시작 증가 | 없음(재고 이벤트는 run 전용) | `05-*/burst-levels.jsonl` |
| 3 | `run-load.sh 02` (500 VU, 재고 1,000) | 정합성은 유지(초과판매 0·중복 0·오차 0), 단 G1 때문에 일부 정상 주문이 503, 입장 속도 50/s 가 TPS 를 제한, 429 다수(P1) | 위 + 호스트 idle ≥ 40% | 10분 | k6 `dropped_iterations>0` 이고 호스트 idle<20% → 발생기 병목, 결과 폐기 | 없음 | `02-*/summary.json verify.txt` |
| 4 | `run-load.sh 01` (+D1) | 오버레이 없으면 게이트웨이 한도(P1)로 429 지배; 있으면 캐시 적중>95% 에서 서비스/Redis/게이트웨이 CPU 가 상한 | D1 결정, (적용 시) 오버레이 | 10분(+오버레이 적용/원복 각 3~5분) | 워커 메모리 >90%, OOMKilled | 오버레이 원복(`apply -k infra/k8s/overlays/prod`) | `01-*/summary.json cache-ratio.txt` |
| 4b | `run-load.sh 03` | HPA(CPU 70%)가 edge→catalog/queue→order/inventory 순으로 확장, 상한 8/10/6, PDB 로 최소 가용 유지, **확장 시 워커 메모리 limits 오버커밋(G3)으로 OOM 위험** | D1(오버레이 없으면 429 로 CPU 가 안 오름) | 25분(스케일다운 관찰 포함) | OOMKilled, Pending 파드 지속 | 부하 종료 후 HPA 가 스스로 축소(안정화 300s) | `03-*/snapshots/hpa.tsv pdb.tsv` |
| 5 | `run-load.sh 04` | 짧은 기본(5분)은 스모크. 장시간(D4)에서 heap 우상향·GC pause 증가·Hikari pending>0 여부 | 재고 100,000 | 5분 (장시간 별도) | 위와 동일 | 없음 | `04-*/snapshots/jvm.tsv` |
| 7 | E3 `measure-mttr.sh cnpg-kill` | 동기복제라 RPO 0, MTTR_write 가 목표 30s 미만인가(미검증). CP 가 살아있는 조건(한계 9) | Chaos Mesh, 프로브 | 5분 × 3회(사이 5분 안정화) | 승격 180s 내 미완료 → 중단 후 수동 조사(자동 복구 시도 금지) | CR 삭제(자동). 구 primary 는 오퍼레이터가 재조인 | `mttr-cnpg-kill/mttr.json` |
| 8 | E1 `run-load.sh 02 --chaos was-kill` | 파드 3중 1 종료는 사용자 영향 제한적. **진행 중 주문이 결제 후 저장 전에 죽으면 INITIATED/IN_PROGRESS 고아(G4)**, 확정 응답 유실 시 환불+좌석 판매(G5) | 02 를 길게(`--set THINK_MS=1500 --set BUYS_PER_VU=20`), `--chaos-at 15` | 5분 | 위와 동일 | CR 삭제 | `02-*/chaos-was-kill/`, `verify.txt` I4d·I5d·I5e·I5f |
| 8b | `pdb-check.sh order-payment-service` | Eviction 은 PDB 가 막음(2번째 429), pod-kill 은 막지 못함 | — | 3분 | — | 교체 파드 Ready 대기 | 스크립트 출력 |
| 9 | E2 `measure-mttr.sh canary-delay` (700ms), `canary-delay-300` (대조) | 700ms: 분석 p95 > 1s → 자동 롤백(목표 60s 미만). 300ms: **롤백 안 일어남(추정)** — 실제로는 파드 수 비율 분할이라 결과가 다를 수 있음 | Rollout Healthy, 카나리 Service | 5분 × 2 | 롤백도 승격도 아닌 상태로 5분 이상 | `drill.py restore`(스크립트가 수행) | `mttr-canary-delay*/` |
| 10 | E4 `run-load.sh 02 --chaos redis-kill` | **G2**: 응답한 차감 일부 유실 → I3 차이 > 0, 심하면 I1 FAIL. 단 5초 내 파드가 되돌아오면 failover 없이 재시작(AOF everysec 손실만) — 어느 쪽인지 state-redis 로 구분 | 위와 동일 | 5분 | 데이터 NS 컨테이너 OOMKilled | CR 삭제, sentinel 이 정리 | `02-*/verify.txt`(I3), `state-redis.tsv` |
| 11 | E5 `run-load.sh 02 --chaos kafka-kill` | 브로커 1개 손실은 ISR 2 로 지속, outbox 가 쌓였다 비워지고 유실 없음. DLQ 증분은 O1 때문에 부풀 수 있음 | 위와 동일 | 6분 | ISR<2 가 180s 이상 | CR 삭제, Strimzi 가 복구 | `state-kafka.tsv state-outbox.tsv`, I6~I9 |
| 12 | E6 `measure-mttr.sh redis-partition` (+02 부하) | **G3**: `min-replicas-to-write 0`(**읽기 전용 조회로 확인됨**) 이라 고립된 옛 master 가 쓰기를 받고 분리 해제 후 유실 | iptables/ipset 동작 확인(미확인) | 5분 | 분리가 duration 후에도 안 풀림 → CR 삭제 후 `redis-cli role` 확인 | CR 삭제(자동) | I3, state-redis.tsv |

### 5.3 총 소요 추정 (측정 아님)

준비·정리·사전 점검 제외, 위 표의 합 ≈ 3~4시간(오버레이 적용/원복 2회·E3 3회 반복 포함, 04 는 5분 기준). 04 를 2시간 soak 로 늘리면 +2시간. 각 단계 사이 결과 확인·정착 대기 시간은 별도.

### 5.4 중단 기준 (공통)

- 노드 `NotReady` 60초 이상, 또는 `kubectl top nodes` 워커 메모리 > 90%
- `data` NS 컨테이너가 의도하지 않은 OOMKilled / 재시작 증가(실험 대상 제외)
- k6 `dropped_iterations > 0` 이면서 호스트 idle < 20% → **부하 발생기 병목 — 결과 무효**(원인 분석 후 재실행, 기준을 낮추지 않음)
- 복구 조건 `TIMEOUT_S` 초과 → 자동 복구를 시도하지 말고 중단, 상태를 그대로 보존해 사용자에게 보고
- 어떤 실험이든 클러스터 변경 명령은 `CONFIRM_LOAD=yes` / `CONFIRM_CHAOS=yes` 없이는 실행되지 않는다(계획만 출력).

### 5.5 결과 기록 칸 (축소 실행분만 채움 — 원본 `sre/reports/` 의 하위 폴더)

**부하**

| 시험 | RUN_ID | 설정(VU/RPS) | RPS | TPS(구간) | p95 | p99 | 201 | 409 | 403 | 429 | 503(gw) | 503(svc) | 캐시 적중 | k6 CPU | 호스트 idle | thresholds |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 01 | 미실행 |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |
| 02 | 20261204T164243 | 500 VU, 재고 1,000 | (시도 70.8/s) | 12.15 | 1,486.7ms(전 시도) | 2,830.5ms | 985 | 248 | 0 | 352 (+queue 3,735) | 4,128 | 9 | 해당 없음 | 최대 282% | 평균 45.2% / 최저 14.8% | 3개 위반(429·201 rate·503 gw) |
| 03 | 미실행 |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |
| 04 | 미실행 |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |
| 05 | 20261204T163720 | 동시 10~150 (9수준) | - | - | - | - | 합 340 | 0 | 0 | 0 | 102 (수준 60:2, 100:25, 150:75) | 12 | - | - | 호스트 idle 58.9%(시작) | `ord_503_gw_fallback==0` 위반 |

**정합성 (02 및 장애 병행 실행)**

| RUN_ID | 초기 재고 | PAID 수량 | Oversell | Duplicate Charge | Ledger Diff | Redis 보존식 차이(I3) | 고아 결제 증분 | outbox 미발송 | lag | DLQ 증분 | verify 결과 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 20261204T163720 (05) | 100,000 | 340 | 0 | 0 | 0.00 | −7 (한계 5) | 0 | 0 | 0 | 0 | FAIL(I3·I4a·c·d) |
| 20261204T164243 (02) | 1,000 | 985 | 0 | 0 | 0.00 | −15 (한계 5) | 0 | 0 | 0 | 0 | FAIL(I3·I4a·c·d) |
| 20261204T165118 (E4a 파드 kill) | 5,000 | 1,538 | 0 | 0 | 0.00 | −14 (한계 5) | 0 | 0 | 0 | 0 | FAIL(동상) |
| 20261204T165710 (E4b pod-failure) | 3,000 | 900 | 0 | 0 | 0.00 | **+204** | 0 | 0 | 0 | 0 | FAIL(I3·I4a/c/d) |
| 20261204T170240 (E4d pod-failure) | 600 | 814 | **214** | 0 | 0.00 | **+251** | 0 | 0 | 0 | 0 | FAIL(I1·I3·I4a~d) |

**HPA 연쇄 (03)**

| 서비스 | min/max | 최대 desired | 처음 확장 시각(단계 시작 대비) | 최대 도달 시각 | PDB disruptionsAllowed 최저 | 재시작/OOM |
|---|---|---|---|---|---|---|
| edge-gateway | 3/6 | 6 (02 실행 중, 03 은 미실행) |  |  |  | 재시작 0 |
| queue-service | 3/10 |  |  |  |  |  |
| catalog-search-service | 3/8 |  |  |  |  |  |
| inventory-lock-service | 3/8 |  |  |  |  |  |
| order-payment-service | 3/8 |  |  |  |  |  |

**Chaos / MTTR**

| 실험 | RUN | T0 | 첫 실패(T0 후 s) | 사용자 체감 outage_s | 구간 지연(s) | 5xx/실패 프로브 수 | 목표 대비 | 정합성 verify | 비고 |
|---|---|---|---|---|---|---|---|---|---|
| E1 was-kill | 미실행 |  |  |  | deploy 복구: |  |  |  |  |
| E2 canary 700ms | 미실행 |  |  |  | 롤백 감지: / 완료: |  | 60s |  |  |
| E2b canary 300ms | 미실행 |  |  |  | 롤백 여부: |  |  |  |  |
| E3 cnpg-kill (3회) | 164509 / 164751 / 164933 | 각 회차 apply 직전 | 1.32 / 0.15 / 0.44 | **23.3 / 24.5 / 24.0** | promote=rw: 22.32 / 21.88 / 22.22, healthy: 42.96 / 33.14 / 33.33 | 5 / 4 / 5 | 30s 이내 충족 | 201 응답 148건 PG 존재(유실 0), 복제 streaming | CP 생존 조건 |
| E4 redis-kill | a: 165118 / b: 165710 / d: 170240 | 각 회차 | a 0.85(주문 프로브) | a: 52.63(G1 503 과 혼재) | a: 승격 없음 / b: 2.69 / d: 2.79 | a 27 | - | I3: a −14 / b +204 / d +251 (oversell 214) | d 는 pod-failure 45s, c(170004)는 타이밍 무효 |
| E5 kafka-kill | 미실행 |  |  |  | ISR: / outbox: |  |  |  |  |
| E6 redis-partition | 미실행(D7) |  |  |  | master 변경: |  |  | I3 차이: |  |

## 6. 부하 발생기가 병목이 되는 문제 — 계획과 절차

호스트는 16코어(12P+4E)이고 VM vCPU 합은 36(2.25배 초과 할당)이다. **k6 는 같은 호스트에서 VM 과 CPU 를 나눠 쓴다.**

```mermaid
flowchart LR
    subgraph HOST["호스트 16코어"]
      K["k6 (VU 수 x 요청률)"]
      VMS["Tart VM 9대 중 가동 중인 것\nvCPU 합 36 (dev 2 노드 포함)"]
      OTHER["macOS / 브라우저 / 기타"]
    end
    K -->|"NodePort 30880"| GW["prod edge-gateway"]
    K -. "경쟁" .- VMS
    OTHER -. "경쟁" .- VMS
```

| 절차 | 방법 | 판정 |
|---|---|---|
| 1. 사전 | `preflight.sh`: 호스트 idle ≥ 40%(`--min-idle`), `ulimit -n`, dev 클러스터 가동 여부 표시 | idle 부족 시 FAIL |
| 2. dev 정지(결정 D2) | 시험 중 `tart stop dev-cp dev-w1` (계약 문서도 권고), 끝나면 `tart run` 복구 — 사용자 승인 필요 | dev 가 켜져 있으면 vCPU 경쟁 |
| 3. 시험 중 | `host-sampler.sh` 5초 간격: 호스트 user/sys/idle, k6 CPU·RSS, VM 프로세스 CPU 합, load1 → `host.tsv` | k6 CPU 가 코어 수 대비 과도하거나 idle<20% 면 발생기 병목 의심 |
| 4. 교차 검증 | k6 가 센 요청 수(`http_reqs`) vs 서버 측 요청 수(`snapshots/server-req.tsv` 의 증가분) | 서로 다르면 발생기/네트워크에서 유실 |
| 5. 사후 | `dropped_iterations`(arrival-rate 시나리오에서 요청률을 못 따라간 횟수) | > 0 이면 결과 무효 판정 후 VU/RPS 를 낮춰 재측정(기준을 낮추는 것이 아니라 **발생기 한계 이하에서의 측정**으로 구분해 기록) |
| 6. 부하 모델 | 처리량 시험은 HTTP(30880)로 TLS CPU 를 뺀다. HTTPS(30843)는 별도 1회 스폿 체크 | 두 값을 구분해 기록 |

## 7. Chaos Mesh

### 7.1 선택한 버전과 호환성 확인

| 항목 | 결과 | 근거 |
|---|---|---|
| 차트 / 앱 버전 | **2.8.9 / v2.8.9** (이미지 `ghcr.io/chaos-mesh/{chaos-mesh,chaos-daemon}:v2.8.9`, `latest` 금지) | `charts.chaos-mesh.org/index.yaml` 최신(2026-11-28 생성). 나온 지 1주라 문제 시 2.8.8 로 하향(같은 2.8 계열) |
| Kubernetes 1.35 | **공식 문서상 지원**: Supported Releases 표에서 2.8 = 지원 중, K8s 1.35 / 1.36 / 1.37 | `chaos-mesh.org/supported-releases/` (2026-12-04 조회) |
| containerd | **공식 문서상 지원**: `chaosDaemon.runtime=containerd`, `socketPath=/run/containerd/containerd.sock` 설치 옵션 안내. **containerd 2.2.1 과의 조합은 문서에 명시 없음 → 미확인, 실행 시 검증**(`chaos-daemon` 로그와 첫 PodChaos 결과) | helm 설치 문서 · values.yaml |
| Cilium (kube-proxy 대체, eBPF) | **미확인 — 실행 시 검증.** 공식 문서에 Cilium 언급이 없다. PodChaos 는 K8s API 삭제라 CNI 와 무관, NetworkChaos 는 파드 netns 의 tc netem/iptables+ipset 이라 CNI 중립으로 보이나 이 조합에서 확인된 바 없음 | 문서 검색 결과 |
| netem 커널 모듈 | 문서가 `NET_SCH_NETEM` 필요를 명시. Ubuntu 24.04 커널 7.0 에서 `sch_netem` 로드 가능 여부는 **미확인 — 실행 시 `kubectl get podnetworkchaos -A`/daemon 로그로 검증** | NetworkChaos 문서 |
| partition(E6) | iptables+ipset 경로: 이미지의 iptables 백엔드와 커널 모듈(ip_set, xt_set) 일치 **미확인** | 위와 같음 |
| arm64 | 컨트롤러·데몬 이미지 모두 `linux/arm64` 매니페스트 있음(`docker manifest inspect` 로 확인) | 실측(읽기) |
| 오프라인 검증 | `chaos/validate-offline.sh`: `helm lint` 통과, `helm template` 렌더 이미지 2종 모두 고정 태그·limits/requests 존재, 매니페스트 7개가 차트 CRD 스키마(openAPIV3) 검증 통과. `kubectl apply --dry-run=client` 는 CRD 미설치로 `no matches for kind` (예상된 결과) | 이번 준비에서 실행 |

### 7.2 설치 (실행 단계, 승인 후) — 한 번만

```bash
export KUBECONFIG=infra/cluster/kubeconfig/prod.yaml
kubectl apply -f sre/chaos/namespace.yaml                       # PSS privileged 라벨
helm upgrade --install chaos-mesh chaos-mesh --repo https://charts.chaos-mesh.org --version 2.8.9 \
  -n chaos-mesh -f sre/chaos/values.yaml                        # CRD 포함(차트 crds/)
kubectl annotate ns ticketing data chaos-mesh.org/inject=enabled   # enableFilterNamespace=true 라서 필요: 폭발 반경을 두 NS 로 제한
kubectl -n chaos-mesh get pods -o wide                          # controller 1 + daemon 노드 수(cp 제외 여부는 아래 7.3)
```

### 7.3 정책·정책 엔진과의 충돌 사전 분석

| 대상 | 분석 | 결론 |
|---|---|---|
| PodSecurity | chaos-daemon 은 `privileged`+`hostPID`+hostPath(containerd 소켓). 공식 FAQ: NS 가 baseline/restricted 면 파드 생성 거부 | `chaos-mesh` NS 에 `pod-security.kubernetes.io/enforce=privileged` 라벨(`namespace.yaml`). 다른 NS 에는 영향 없음 |
| Gatekeeper | 제약 3종이 `ticketing` 만 enforce(`data` 는 dryrun). `chaos-mesh` NS 는 대상 아님 → 데몬 privileged 가 차단되지 않음. 실험 CR 은 파드를 새로 만들지 않는다(PodChaos 는 삭제, NetworkChaos 는 tc/iptables) | 충돌 없음. 단 Gatekeeper 웹훅 `failurePolicy: Ignore` 때문에, 실험이 `gatekeeper-system` 파드를 건드리면 정책이 조용히 우회될 수 있다 — **실험 대상은 ticketing/data 로 한정**(`enableFilterNamespace`) |
| CiliumNetworkPolicy | `default-deny-all` 은 `ticketing` NS 한정(클러스터 전역 정책 없음 — `kubectl get ciliumclusterwidenetworkpolicy` 결과 없음). `chaos-mesh` NS 에는 정책이 없어 API 서버→웹훅(10250), 컨트롤러→데몬(31767 gRPC) 이 막히지 않음 | 충돌 없음(읽기 전용 조회로 확인). NetworkChaos 의 지연/분리는 정책이 아니라 파드 netns 내부 조작이라 CNP 와 독립적으로 적용되나, **Cilium 의 eBPF 경로와의 상호작용은 미확인** |
| 웹훅 | 차트 웹훅은 `chaos-mesh.org` CR 에만 걸린다(파드 생성 경로 미개입). `FailurePolicy: Fail` 은 컨트롤러가 죽으면 실험 적용이 거부될 뿐 | 유지 |
| 자원 | 컨트롤러 1(req 50m/128Mi, lim 500m/512Mi) + 데몬(DaemonSet, req 50m/64Mi, lim 500m/256Mi) × 워커 수. 워커 메모리 limits 는 이미 107~113% 오버커밋(G3) | requests 가 작아 스케줄링엔 영향이 적지만 limits 합은 늘어난다 — 설치 후 `kubectl top nodes` 로 확인 |
| 데몬 스케줄 | chart 기본 toleration 이 비어 있고 prod-cp 에 `node-role.kubernetes.io/control-plane:NoSchedule` taint 가 있음(읽기 확인)이라 컨트롤 플레인 노드에는 안 뜬다 — 워커 3대만 | 대상 파드가 모두 워커에 있으므로 문제 없음(실행 시 DaemonSet 수 확인) |

### 7.4 CNPG 실험의 한계 조건

한계 9(컨트롤 플레인 1대): E3 의 MTTR 은 CP 가 살아있을 때의 값이다. CP VM 을 같이 멈추는 실험은 계획에 넣지 않았다(호스트 `tart stop` 이 필요하고 클러스터 전체에 영향 — 결정 D6).

## 8. 사전 분석에서 발견 (읽기 전용 조사 결과 — 실행 전 결정 필요)

> 아래는 코드·매니페스트·라이브 설정을 **읽기만** 해서 알게 된 사실과, 거기서 세운 가설이다. 가설은 실험 전까지 "미검증"이다.

| # | 발견 | 근거(확인 방법) | 영향 / 대응 |
|---|---|---|---|
| **P1** | **게이트웨이 속도 제한이 처리량 목표보다 훨씬 낮은 상한을 만든다.** Nginx `limit_req` = **클라이언트 IP 당 100 r/s, burst 200**; SCG: catalog 500/1,000(IP 키), queue 50/100(IP 키), orders 20/40(**티켓 키**), ledger 10/20 rps/burst | 라이브 ConfigMap 읽기: `rate=100r/s`, `burst=200` (preflight 출력); `edge-gateway` env 에 `RATE_*` 없음 → `application.yml` 기본값 | 단일 호스트 k6 는 Nginx 에서 IP 1개로 보이므로(NodePort 로 들어온 소스 IP 가 노드 IP 로 바뀌는지는 **미확인** — 실행 시 nginx 액세스 로그의 `remote_addr` 확인) 목표 2,000~5,000 RPS · 500~1,000 TPS 는 **기본 설정으로는 도달할 수 없다.** 결정 D1 |
| **P2** | **X-Forwarded-For 신뢰 모순.** SCG 는 `trust-forwarded-for: true`(주석: "Nginx overwrites X-Forwarded-For")로 XFF 첫 값을 IP 로 쓰지만, `nginx.conf` 는 `$proxy_add_x_forwarded_for`(클라이언트가 보낸 값 **뒤에 덧붙임**)다 | `GatewayConfig.clientKeyResolver`, `infra/k8s/base/edge-gateway/nginx.conf` 의 `proxy_set_header X-Forwarded-For` | 클라이언트가 XFF 를 위조하면 SCG 의 IP 기준 제한(catalog/queue)을 우회할 수 있다(Nginx 제한은 `$binary_remote_addr` 라 영향 없음). `XFF_SPREAD=1` 로 실험 가능하나 **보안 결함 후보**로 별도 보고. **2026-12-22 재현·수정, dev·prod 배포 확인** — [한계 13](../docs/known-limitations.md#l13). 적용 후 `XFF_SPREAD` 는 효과 없음 |
| **P3** | **대기열 입장 속도(기본 50명/초/이벤트)가 신규 사용자 기준 TPS 상한**이다. 500 VU 는 약 10초, 1,000 VU 는 약 20초에 걸쳐서만 입장된다. 입장 토큰은 5분간 재사용 가능(한계 8) | `AdmissionScheduler`, `application.yml(queue.admission-rate: 50)` | 02 는 "입장 후 VU 당 여러 건 주문(BUYS_PER_VU)" 으로 수요를 만든다 — 토큰 재사용 의존을 보고서에 명시. 목표 TPS 와 비교할 때 "신규 입장 기준 TPS"와 "입장 후 주문 TPS" 를 구분 |
| **P4** | **G1 의 유력 원인 가설: 게이트웨이 라우트별 세마포어 bulkhead(동시 25).** 읽기 전용 메트릭 조회에서 `resilience4j_bulkhead_max_allowed_concurrent_calls{name="orders"} = 25`, 저장소에는 bulkhead 설정이 없다(라이브러리 기본값 추정). 가득 차면 `BulkheadFullException`(≈0ms)이 CB 실패로 집계되어 failure rate 50% 초과 → OPEN(10초) → 전부 fallback 503 | `/actuator/prometheus` 의 resilience4j 메트릭(직접 조회), `GatewayConfig.circuitBreakerDefaults`; Gate 2 관측("failed 15, 합계 0.6ms")과 부합 | 05 가 동시성 수준별로 확증/반증. **고치지 않는다**(방침). 확정되면 02/03 의 503 은 서비스 한계가 아니라 게이트웨이 설정 한계 |
| **P5** | **옛 정의의 "300ms 지연"은 카나리 롤백을 못 일으킬 수 있다.** 분석 프로브는 p95(8개 표본 = 최댓값) ≤ 1.0s. netem 은 카나리 송신 패킷에 지연을 걸어 curl 시간이 약 (2+k)×D(k=Redis 왕복 수) → 300ms 면 0.6~0.9s(추정) | `analysis-template.yaml` 읽기 + 추론 | 700ms 를 기본, 300ms 를 대조군으로 둘 다 실행(02/02b). 또 분석 첫 프로브가 카나리 Ready 직후라 **지연을 Ready 이전에 걸어야** 한다 — `measure-mttr.sh` 가 카나리 파드가 Running 이 되는 즉시 주입 |
| **P6** | **Chaos Mesh 설치 부수 요건**: NS PSS=privileged 라벨, `enableFilterNamespace=true` 이므로 대상 NS 어노테이션 필요, 컨트롤러 기본 replicas 3 → 1 로 축소, 대시보드/DNS 서버/번들 Prometheus 비활성 | `values.yaml` 렌더 검증, 공식 FAQ | 7.2~7.3 |
| **P7** | **호스트 경쟁(위 6절).** 준비 중 1회 조회(측정이 아니라 현황 확인): 호스트 idle 66~76%, Virtualization 프로세스 CPU 합 약 190~280%(코어 1개=100%), load1 4~6, Chrome 등 다른 프로세스가 상위 CPU | `host-sampler.sh`/`preflight.sh` 읽기 전용 실행 출력 | 시험 전 브라우저 등 정리, dev 정지(D2). 이 값은 시각마다 변하므로 결과 해석에는 시험 중 `host.tsv` 를 쓴다 |
| **P8** | **문서 불일치**: ① 에이전트 정의의 "HPA 2→4" ↔ prod 실제 min 3 / max 6~10(서비스별). ② DEVELOPMENT_PLAN §2 의 `order-tx-service`·"prod 워커 4 vCPU/16GB" ↔ 현재 7개 MSA·prod 워커 6 vCPU/12GB. ③ HPA 대상 CPU requests 가 250m(70% = 175m)로 작아 소량의 부하에도 확장 | `hpa.yaml`, `CONTRACTS.md`, `kubectl get nodes` | 목표 표(§2)의 "Write: `order-tx-service`" 는 `order-payment-service`+`inventory-lock-service` 경로로 해석. 목표값 자체는 그대로 둔다 |
| **P9** | **`.gitignore` 가 `sre/reports/raw/` 와 `*.log` 를 무시**한다. 원시 결과가 커밋되지 않는다 | `.gitignore` 32행(`*.log`), 37행(`sre/reports/raw/`) | 래퍼는 로그를 `.txt`/`.jsonl`/`.json`/`.tsv` 로 저장(`*.log` 회피). 원시 보존 방식 결정 필요(D5) — 이번 작업에서는 `.gitignore` 를 수정하지 않았다(범위 밖) |
| **P10** | **smoke 이벤트(`evt-1001`) 는 검증 대상으로 부적합**: `smoke.sh` 가 매번 재고를 100 으로 리셋(PG `sold_quantity` 도 0 으로)하지만 주문 행은 누적된다. 실제로 읽기 전용 `verify-invariants.sh` 를 `evt-1001` 에 돌렸을 때 I3·I4a 가 FAIL 로 나왔다(시스템 결함이 아니라 리셋 설계) | 준비 중 검증 실행 출력(읽기 전용) | 모든 시험은 RUN 전용 `evt-k6-<RUN_ID>` 사용(래퍼가 생성) |
| **P11** | **Kafka CLI 는 브로커 컨테이너 안에서 JVM 으로 실행**된다(smoke 와 같은 방식). 컨테이너 limit 2Gi 안에서 CLI 를 반복 실행(E5 의 상태 프로브: 호출 2회 + 2초 휴식 반복)하면 브로커에 메모리 압박을 줄 수 있다 | `smoke.sh`, `verify.sh` 패턴 | E5 는 죽일 브로커가 아닌 다른 브로커에서 관측. 압박 징후(OOMKilled) 시 간격을 늘린다 |
| **P12** | **Redis 단일 master 가 공유 병목일 가능성(가설)**: 게이트웨이 RequestRateLimiter(Lua), 카탈로그 캐시, 대기열, 재고가 모두 같은 master 를 쓴다 | 매니페스트/코드 읽기 | 01/03 에서 Redis CPU 를 함께 본다(`top-pods.tsv`). 미검증 |
| **P13** | **E4 는 failover 가 안 일어날 수도 있다**: Redis 파드가 `down-after-milliseconds`(5s) 안에 되살아나면 센티널은 승격하지 않고, 손실은 AOF `everysec`(최대 약 1초) 구간뿐이다 | `init.sh` 설정값 | `state-redis.tsv` 로 "승격 vs 재시작"을 구분해 보고. 승격을 보장하려면 E6(분리) 사용 |
| **P14** | 라이브 확인: `min-replicas-to-write = 0`, `maxmemory = 400MB`(사용 약 3.8MB), Redis master 는 `redis-1`(조회 시점) | `redis-cli config get` (읽기) | G3 의 전제가 현재 클러스터에서 성립함 확인 |
| **P15** | `ticketing` 에 과거 카나리 분석 파드(`*.canary-http-probe.*`)가 `Error` 상태로 남아 있다 | `kubectl get pods` | `pods.tsv` 에 `Failed` 로 찍히는 잡음 — 재시작 카운트 판정에는 영향 없음 |

### 결정이 필요한 것 (실행 전 메인 세션/사용자)

| # | 결정 | 선택지 | 내 권고 |
|---|---|---|---|
| **D1** | 속도 제한 처리 | (a) 기본 설정 그대로 측정 — 429 가 결과, 서비스 한계는 못 잼 (b) `k8s/loadtest-overlay` 적용(오버레이는 Nginx 한도와 SCG catalog/queue 한도만 상향, 주문 티켓당 한도는 유지) — prod 게이트웨이 변경이라 승인 필요, 시험 후 원복 (c) 호스트에 IP 별칭 추가 + `k6 --local-ips` (호스트 네트워크 변경, 사용자 sudo) | **(a)를 먼저 모두 실행해 "공개 상한"을 기록한 뒤, 01·03 만 (b)로 재실행.** 두 결과를 나란히 보고 |
| **D2** | dev 클러스터 정지 | 시험 중 `tart stop dev-cp dev-w1` 후 복구 | 정지 권고(계약 문서도 권고). 승인 필요 |
| **D3** | 정합성/가용성 합격선 | 02 의 503(G1) 때문에 `ord_503_gw_fallback==0` 이 실패할 가능성이 높다 | 임계값을 완화하지 않고, 실패하면 "G1 재현"으로 보고 |
| **D4** | 04 soak 길이 | 5분(스모크) / 30분 / 2시간 | 사용자가 시간 예산을 정함. 길수록 heap/GC 추세가 의미 있음 |
| **D5** | 원시 결과 보존 | `.gitignore` 의 `sre/reports/raw/` 유지(커밋 안 됨) vs 선별 복사본을 `sre/reports/<run>/` 로 커밋 | 후자(요약 JSON + verify.txt + mttr.json). `.gitignore` 수정은 이 에이전트 범위 밖 |
| **D6** | CP VM 장애(한계 9) 실험 | 포함 안 함(기본) / 별도 승인 하에 `tart stop prod-cp` 로 | 기본은 제외 |
| **D7** | E6(분리)·E5 의 위험 수용 | iptables/ipset·netem 동작 미확인 | 설치 직후 무해한 PodChaos 로 동작 확인 → NetworkChaos 는 카나리(02)가 먼저 성공하면 진행 |

## 9. 실행 방법 (승인 후)

```bash
# 0) 계획만 보기 (안전 — 아무것도 바꾸지 않음)
sre/scripts/run-load.sh 02 --vus 500 --stock 1000
sre/scripts/measure-mttr.sh cnpg-kill --plan
sre/scripts/preflight.sh                      # 읽기 전용 사전 점검

# 1) 부하 (CONFIRM_LOAD=yes 필요)
CONFIRM_LOAD=yes sre/scripts/run-load.sh 05
CONFIRM_LOAD=yes sre/scripts/run-load.sh 02 --vus 500 --stock 1000
CONFIRM_LOAD=yes sre/scripts/run-load.sh 01 --set PEAK_RPS=2000
CONFIRM_LOAD=yes sre/scripts/run-load.sh 03
CONFIRM_LOAD=yes sre/scripts/run-load.sh 04 --set SOAK_DURATION=5m

# 2) 장애 (Chaos Mesh 설치 후, CONFIRM_CHAOS=yes 필요)
CONFIRM_CHAOS=yes sre/scripts/measure-mttr.sh cnpg-kill
CONFIRM_LOAD=yes CONFIRM_CHAOS=yes sre/scripts/run-load.sh 02 --vus 300 --stock 5000 \
    --set BUYS_PER_VU=20 --set THINK_MS=1500 --chaos redis-kill --chaos-at 15   # 부하와 장애를 동시에

# 3) 정합성만 따로 (읽기 전용)
sre/scripts/verify-invariants.sh --event evt-k6-<RUN_ID> --sku VIP --initial 1000 --baseline sre/reports/raw/<run>/baseline.kv
```

## 10. 이번 준비에서 실제로 검증한 것 / 하지 않은 것

| 구분 | 내용 |
|---|---|
| 실행함(클러스터 변경 없음) | `k6 inspect` 5개 스크립트 옵션 파싱 OK. 로컬 모의 서버(저장소 밖, 클러스터와 무관)에 대해 5개 스크립트의 로직·handleSummary JSON 출력 확인 — 이 결과는 어떤 수치로도 기록하지 않음. `bash -n` 전 스크립트. `verify-invariants.sh` 를 **읽기 전용으로 prod 에 실행**(기준선 캡처 + `evt-1001` 검증: 스크립트 동작 확인용, P10). `collect-snapshot.sh`·`preflight.sh`·`cache-ratio.sh`·`host-sampler.sh`·상태 프로브 5종(deploy/rollout/cnpg/redis/outbox)을 읽기 전용으로 1회 실행해 출력 형식 확인. `mttr_analyze.py` 는 합성 입력으로 로직만 확인(측정값 아님). `kubectl kustomize` 로 오버레이 빌드 → prod 오버레이와의 차이가 의도한 변경뿐임을 확인. `chaos/validate-offline.sh` PASS |
| 하지 않음 | 부하 발생, 파드 종료, 재고 적재, 주문 생성, `apply`/`delete`/`patch`/`scale`, helm install, Chaos Mesh 설치. 즉 **측정값은 하나도 없다.** `measure-mttr.sh` 의 주입/복구 경로, `run-load.sh` 의 실제 실행 경로, `pdb-check.sh` 의 Eviction 은 실행 전이라 **실행 시 처음 검증된다**(드라이런·`bash -n` 만 통과) |

## 11. 런북 규칙

`runbooks/` 에는 틀(`TEMPLATE.md`)과 2026-12-04 축소 실행에서 실제 발생한 3건(`gateway-bulkhead-503.md`, `redis-failover-oversell.md`, `cnpg-primary-failover.md`)이 있다. **실험에서 실제로 발생한 장애·병목만** `증상 → 원인 → 해결 → 재발방지` + Mermaid 로 쓰고, 모든 수치는 `reports/` 원본 경로와 함께 인용한다. 목표 미달은 기준을 낮추지 않고 원인 분석 또는 정직한 실측 보고로 처리한다.

## 12. prod 분산 생성기 실측 (2026-12-05) — 쓰기 풀 확대 후 02, 읽기 01, HPA 연쇄 03

**결론 먼저.** (1) 쓰기: DB 풀을 6→15 로 늘린 뒤에도 **같은 시나리오(호스트 k6, 500 VU, 재고 1,000)는 TPS 49.3 으로 변화 없음**(이전 48.5). 병목이 DB 풀이 아니라 호스트 단일 IP 100 r/s 제한(주문 429 523건)이었기 때문이다. 분산 생성기로 제한을 피하자 **87.2 TPS**(20,000건 전량 PAID)까지 올랐고, 이때 병목은 order-payment Hikari 대기(pending 최대 133)와 PG 커밋 경로(`IPC/SyncRep`·`LWLock/WALWrite` 대기)였다. 정합성은 전 구간 PASS. (2) 읽기: **게이트웨이가 병목** — 1,000 RPS 는 통과(5xx 0.24%), 2,000 RPS 부터 게이트웨이 bulkhead 소진 503 이 37%, 3,500 에서는 게이트웨이 파드 3개 OOMKilled. 백엔드(catalog)의 서버측 p95 는 88~132ms 로 안정. (3) HPA: 연쇄 확장은 **게이트웨이·대기열이 먼저(t=31s), 카탈로그가 150초 뒤(t=181s)**, 재고·주문 서비스는 끝내 확장되지 않았다(CPU 최대 51%).

```mermaid
flowchart LR
  L["분산 생성기\n파드 IP 별 소스"] --> GW["edge-gateway\nCPU limit 1 core · 메모리 768Mi\nHPA 3..6"]
  GW -->|"조회 97%"| CAT["catalog-search\n서버 p95 88~132ms"]
  GW -->|"주문"| OP["order-payment\nHikari 15/파드"]
  OP --> PG[("pg-main-2\n동기복제 ANY 1\nSyncRep·WALWrite 대기")]
  GW -. "2,000 RPS+: bulkhead 소진 → 503 fallback\n3,500 RPS: OOMKilled" .-> X(("읽기 한계"))
  PG -. "87 TPS 부근: 커밋 대기" .-> Y(("쓰기 한계"))
```

**Figure 12-1** — 이번 실측에서 식별한 두 병목 위치.

### 12.1 02 쓰기 (원본: `sre/reports/02-after-pool15/`)

| 실행 | 조건 | TPS(주문 구간 201/s) | 주문 p95 / p99 (클라이언트, 재시도 포함 1회 호출) | 201 | 주문 429 | 주문 503(gw) / 503(재고) | 정합성 |
|---|---|---|---|---|---|---|---|
| 이전 `02-after-0.2.5` (풀 6) | 호스트 k6, 500 VU, 재고 1,000 | 48.5 | 2,411 / 2,853 ms | 1,000 | 518 | 73 / 0 | PASS |
| run1 (풀 15) | 동일 | **49.3** | 2,687 / 3,408 ms | 1,000 | 523 | 53 / 0 | PASS |
| run2 (풀 15) | 분산 20 파드 x 40 VU = 800 VU, 재고 20,000, VU 당 30건 | **87.2** (20,000 / 229 s) | 파드별 p95 4,457~4,901 ms (중앙 4,586), p99 중앙 6,772 ms | 20,000 | **0** | **16,977** / 2,645 (기타 503 128, 402 454, 409 매진 537, 409 진행중 54) | PASS |

- run1 은 이전과 사실상 같다(49.3 vs 48.5, p95 는 오히려 +276ms). Hikari timeout 0, `too many connections` 0. 즉 **풀 6→15 는 이 시나리오의 처리량을 바꾸지 못했다** — 이 시나리오의 시도율이 초당 90 건(attempts_per_s_window 90.3)으로 호스트 IP 당 100 r/s 제한과 겹치고 주문 429 가 523건 나왔다. 풀 크기가 아니라 이 제한이 걸림돌이었다고 **추정**하며, 대조는 제한을 피한 run2 로만 했다(같은 조건에서 풀 6 대 15 를 직접 비교한 분산 실행은 없다).
- run2 서버측 관측(15초 간격 표본, `snapshots/jvm.tsv`, `pgactivity.txt` 3초 표본):

| 지표 | 값 |
|---|---|
| order-payment Hikari | active 최대 70, **pending 최대 133**, 합산 풀 최대 90(파드 6개 x 15) |
| inventory-lock Hikari | active 최대 32, pending 최대 82 |
| `pg_stat_activity` order_app | 연결 최대 90, active 중앙 18 / 최대 82, `IPC/SyncRep` 대기 최대 46, `LWLock/WALWrite` 대기 최대 71, idle in transaction 최대 29 |
| PG(pg-main-2) | CPU 최대 1,123m (limit 2 core), 메모리 최대 897Mi (limit 3Gi) → **CPU·메모리는 포화 아님** |
| 게이트웨이 | orders 서킷 open 2/41 표본, bulkhead 가용 0 까지 하락 → 503 fallback 16,977 (클라이언트는 같은 멱등키로 재시도) |
| HPA | order-payment 3→8, inventory 3→8, edge-gateway 3→6 (시작 75s 에 desired 상승) |
| 재시작 | 신규 없음 |

- **새 병목 판정(근거: 대기 이벤트·Hikari)**: PG 가 CPU 가 아니라 **커밋(WAL fsync + 동기복제 ACK) 대기**로 직렬화되고, 앱 쪽은 Hikari pending 이 쌓인다. 게이트웨이 orders bulkhead 가 소진되면서 클라이언트에 503 이 16,977건 나갔다 — 즉 "처리량 한계"는 DB 풀 크기 하나가 아니라 **게이트웨이 bulkhead - 앱 풀 - PG 커밋** 체인 전체다. 동기복제를 끄면 어떻게 되는지는 **측정하지 않았다**(승인된 구성 유지).
- 정합성(`verify.txt`, 이벤트 `evt-lg-20261205T102341`): PAID=20,000 · PAYMENT_FAILED=454 · SOLD_OUT=537, `oversell=0 duplicate_charge_rows=0 ledger_diff=0.00 redis_conservation_delta=0`, I9(DLQ 증분)는 실행 직전 기준선으로 판정해 PASS. 클라이언트 201 합(20,000) = DB PAID(20,000). 정산 대사 API 도 `difference 0`.
- 주의 — 합산 오류 정정: 파드별 `order_latency_p95_ms`·`queue_wait_*` 를 단순 합하면 의미 없는 값(예: 92,217)이 나온다. 위 표는 파드별 값의 min/중앙/max 를 쓴다. 대기열 입장 대기는 파드 중앙값 p50 5.4s / p95 9.8s.
- TPS 87.2 는 "이 구성에서 이 시나리오로 관측한 값"이지 한계의 상한이 아니다(재시도·bulkhead 503 이 섞여 있고, 800 VU 로 고정). 수준을 나눈 재측정은 하지 않았다(표본 1회).

### 12.2 01 읽기 (원본: `sre/reports/01-read-spike-distributed/`)

계획(README `sre/k8s/loadgen`): 파드당 ≤80 rps, 램프 60s + 유지 120s. 목표 RPS 는 **유지 구간 목표**이고 표의 "전체 평균 RPS"는 워밍업·램프 포함이라 목표보다 낮다.

| 목표 RPS | 파드 | 요청 합 | 200 | 429 | 503 | dropped_iterations | 전체 평균 RPS | 클라 p95 (파드별 min~max) | 서버 catalog p95 | 게이트웨이 | 생성기 CPU (파드 평균 합 / 최대) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1,000 | 13 | 164,065 | 163,662 | 0 | 390 (0.24%) | 619 | 712 | 474~510 ms | 88.2 ms | 3→6 (HPA desired 상승 t=119s), OOM 0 | 566m / 94m |
| 2,000 | 25 | 303,996 | 186,774 | 0 | **113,338 (37.3%)** | 17,772 | 1,350 | 2,588~2,671 ms | 132.1 ms | 3→6, bulkhead(catalog) 0, **OOMKilled 1** | 1,190m / 119m |
| 3,500 | 44 | 346,792 | 141,983 | 0 | 45,278 (13.1%) + 기타 31 | **216,540** | 1,501 | 9,464~10,128 ms | 88.8 ms | 3→6, **OOMKilled 3** | 1,419m / 85m |
| 5,000 | - | **미실행** | | | | | | | | | |

- **429 는 0**: 소스 IP 분산으로 nginx(IP 당 100 r/s)·SCG(catalog 500 rps/IP) 제한에 걸리지 않았다(이전 호스트 단일 IP 실측은 429 가 121,880건/201,750).
- **병목 = edge-gateway**: 게이트웨이 파드 CPU 최대 ~1,000~1,266m (limit 1 core, 스로틀 구간), 메모리 표본 최대 705Mi(limit 768Mi)에서 OOMKilled(2,000: 1파드, 3,500: 3파드, 03: 2파드 — `lastState.reason=OOMKilled`, exit 137). 게이트웨이 서버측 구간 분포: 2,000 RPS 에서 `/fallback/{service}` 503 76,836건. 백엔드 catalog 는 CPU 최대 ~955m 에서도 서버 p95 88~132ms 로 정상 → **병목은 백엔드가 아니라 게이트웨이**(CPU 1 core x HPA 최대 6, 메모리 768Mi, 서비스별 bulkhead).
- 3,500 의 dropped_iterations 216,540 은 생성기 한계가 아니라 **응답 지연으로 VU(파드당 최대 150)가 고갈**된 결과다(생성기 CPU 파드 최대 85m, 300m limit 의 29%). 따라서 실제로 가해진 부하는 목표 3,500 이 아니라 전체 평균 1,501 RPS 수준이다.
- 캐시 적중률(서비스 메트릭 diff): 1,000 → 0.9999, 2,000 → 1.0000, 3,500 → 0.9999 (파드 구성이 시험 중 바뀌어 신뢰도 한계 — HPA 확장 파드 포함).
- **5,000 RPS 는 실행하지 않았다**: 3,500 에서 게이트웨이 OOMKilled 가 3파드로 번졌고(`4.7` 중단 기준: 재시작/OOM 연속), 2,000 이미 백엔드가 아닌 게이트웨이 한계가 확인되어 더 올려도 같은 지점의 반복이라 판단. 목표 2,000~5,000 RPS 는 **이 구성에서 미달**이며 달성 가능 RPS 는 이번 시험에서 "1,000 은 통과, 2,000 은 실패" 구간으로만 좁혀졌다(그 사이 값은 측정하지 않음).
- 생성기 간섭: 노드 3대에 균등 배치(2,000: w1 8 / w2 9 / w3 8 파드). 파드당 CPU 평균 44~48m(limit 300m) 이고 생성기 합은 노드 CPU 의 약 10% 이내(노드 전체 최대 4,2xx m 중 생성기 평균 372~437m/노드)였다. 다만 게이트웨이 CPU 합(최대 ~6,000m) 대비 생성기 합 1,190m 는 약 20% 라 `loadgen/README` 4.6 의 10% 기준을 넘는다 → **간섭 주석**: 앱과 같은 노드를 쓰므로(전용 노드 없음) 실제 한계는 이보다 약간 높을 수 있다. `kubectl top` 은 15초 표본이라 짧은 피크는 놓친다.

### 12.3 03 HPA 연쇄 (원본: `sre/reports/03-hpa-distributed/run-40pods-400-3200`)

설정: 40 파드, STEPS=400,800,1600,2400,3200(합계 RPS, 단계 120s), 주문 1%·대기열 2%·조회 97%, 냉각 300s, 재고 100,000 적재. 총 927.5s.

| 서비스 (min/max) | 처음 desired>min (k6 본 시험 시작 기준) | 단계 | 최대 replicas | 비고 |
|---|---|---|---|---|
| edge-gateway (3/6) | **31 s** | 1 (400 RPS) | 6 | 이후 내내 6 |
| queue-service (3/10) | **31 s** | 1 (400 RPS) | 6 | 단계 3 에서 5, 4 에서 4, 5 에서 3 으로 복귀 (CPU 127%→18%) |
| catalog-search-service (3/8) | **181 s** | 2 (800 RPS) | 8 | 단계 5 시점 8 |
| inventory-lock (3/8) | 확장 없음 | - | 3 | CPU 최대 51% |
| order-payment (3/8) | 확장 없음 | - | 3 | CPU 최대 46% |
| settlement-ledger / notification-audit | 확장 없음 | - | 2 / 2 | |

(시각은 파드 `LOADGEN_END` 에서 역산한 k6 시작 + 15초 스냅샷 해상도라 ±15초 오차.)

```mermaid
flowchart LR
  A["t=31s 단계1 400 RPS\nedge-gateway · queue-service desired 상승"] --> B["t=181s 단계2 800 RPS\ncatalog-search desired 상승"]
  B --> C["단계3~5\ncatalog 8(max), gateway 6(max)"]
  C -. "확장 안 됨" .-> D["inventory-lock · order-payment\n(CPU 51% / 46%)"]
```

**Figure 12-3** — 연쇄는 있었으나 "gateway·queue → catalog" 의 2단계였고 쓰기 쪽(재고·주문)은 주문 비율을 1% 로 낮췄기 때문에 트리거되지 않았다(이 시험으로는 쓰기 서비스의 HPA 확장을 입증하지 못했다 — 02 run2 에서는 order-payment·inventory 가 3→8 로 확장).

- 합산: 요청 1,123,995, 200 848,695, **503 233,827 (20.8%)**, 429 0, dropped_iterations 2,170, 주문 201 6,108(전량 PAID), 대기열 입장 200 23,044. 서버측 게이트웨이 구간: `/fallback/{service}` 503 232,798, 201(주문) p95 1,259ms, catalog 서비스 p95 86.2ms, 대기열 enter p95 68ms, order-payment `/api/orders` p95 942ms.
- 단계별 처리 RPS(게이트웨이 서버 카운터 15초 표본 차분, 근사): 410 / 911 / 1,615 / 2,236 / 3,028 — 즉 생성기는 계획 RPS 를 게이트웨이까지 전달했다. 같은 시점 catalog 서비스가 처리한 RPS 는 394 / 885 / 1,272 / 2,371 / 1,625 로 단계 3, 5 에서 목표보다 낮다 → 게이트웨이 단에서 걸러짐(503 fallback).
- 게이트웨이 OOMKilled 2파드(restart 1 씩), 메모리 최대 705Mi. 생성기 CPU 파드 평균 26m, 최대 71m.
- 정합성: `oversell=0 duplicate_charge_rows=0 ledger_diff=0.00` RESULT PASS(PAID 6,108).
- PDB: `pdb.tsv` 전 PDB 7개의 `disruptionsAllowed` 최저값 1 (0 으로 떨어진 적 없음). 게이트웨이 OOM 재시작은 PDB 대상 자발적 중단이 아니라 컨테이너 재시작이다.

### 12.4 무효 처리·한계

- 무효 처리한 실행: 없음. 절전: 측정 구간(10:08~11:39 KST) `pmset -g log` Sleep 항목 0건.
- 호스트 run1 은 사전 점검에서 dev 클러스터 가동(vCPU 경쟁)이 WARN 이었다(이전 실측과 같은 조건이라 비교는 유지, 정지는 사용자 승인 사항이라 하지 않았다).
- 표본: 수준당 1회. 01 의 "전체 평균 RPS"는 램프 포함이라 유지 구간 RPS 가 아니다. 01 서버측 p95 는 히스토그램 버킷 선형 보간 근사다(`scripts/hist-p95.py`).
- 03 edge-gateway 서버 히스토그램은 파드 OOM 재시작으로 카운터가 리셋되어 3,500·03 의 일부 구간이 과소 집계일 수 있다(2,000 도 같은 경고).
- 시험 후: `loadgen.sh clean --cluster prod --all` 로 NS `loadgen`·ticketing 의 추가 CNP `edge-gateway-from-loadgen` 삭제 확인. Chaos Mesh 등 기존 상태는 건드리지 않았다.
