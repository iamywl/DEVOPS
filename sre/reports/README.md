# Phase 5 실측 결과

> **12-23 밤 추가**: 결제 도중 서버를 죽이는 실험에서 옛 버전은 24건 중 14건을 환불하지 않았고, 주문 0.2.15 는 11건을 모두 정리했다([E7](e7-refund-drill/README.md)). 현재 배포본의 쓰기는 178.1 / 200.4 TPS, 수정 전과 차이가 보이지 않는다([보고서](02-write-refund-fix/README.md)).
>
> **12-23 오후 추가**: 쓰기 207.4 / 206.4 TPS, 병목은 맥 CPU([보고서](02-write-host-cpu/README.md)) · HPA 6개·5개 확장 뒤 노드 메모리 고갈([보고서](03-hpa-node-memory/README.md)).
>
> **2026-12-23 오전 (Gate 5 판정 버전)**: 쓰기 192.7 / 238.8 TPS([02](02-write-0.2.13/README.md)) · 읽기는 Nginx 캐시 끔 2,000 RPS p95 47~189 ms, 3,500 RPS 503 13.78%([01](01-read-spike-edge-cache/README.md)) · HPA 7개 중 4개 확장([03](03-hpa-edge-cache/README.md)) · PG 종료 주문 중단 27.0~33.1초([E3](e3-cnpg-kill-0.2.13/README.md)) · 카나리 롤백 6.4~9.6초([E2](e2-canary-delay-0.2.13/README.md)). **Gate 5 FAIL.** 아래는 이전 측정의 기록이다.

> 모든 수치는 이 디렉토리의 원본(k6 JSON · 로그 · SQL 출력)에서 인용했다. 못 한 것은 "미실행". 합격선은 완화하지 않았고, 실패는 실패로 적는다.
> 원시 전체본은 `sre/reports/raw/`(gitignore), 이 디렉토리의 하위 폴더는 선별 복사본이다.

## 1. 결론 (2026-12-04 첫 축소 실행)

```mermaid
flowchart LR
    A["부하 05\n게이트웨이 버스트"] -->|"G1 확증"| G1["503 = 파드당 동시 25 초과분\n(nginx 도착수 - 25 = 503 수, 6/6 구간 일치)"]
    B["부하 02\n500 VU / 재고 1,000"] -->|"정합성 유지"| OK["초과판매 0 · 중복결제 0 · 장부차 0"]
    B -->|"단 처리량은 G1 이 지배"| TPS["201 985건 / 81s = 12.2 TPS\n503(gw) 4,128건 = 시도의 72%"]
    C["E3 PG primary 종료 x3"] --> M["쓰기 중단 20.3 / 23.2 / 20.3 s\n승격 22.3 / 21.9 / 22.2 s\n201 응답 주문 148건 유실 0"]
    D["E4 Redis master 종료"] -->|"파드 재시작(승격 없음)"| D1["유실 없음 (한계 2 미발현)"]
    D -->|"pod-failure 45s(승격 발생)"| D2["재고 600 에 PAID 814 = 초과판매 214\n(한계 2 실제 재현)"]
    B --> L5["INVENTORY_CONFIRM_FAILED 가 부하에서 자연 발생\n(한계 5 재현: 7 / 15 / 14 / 12건)"]
```

**Figure 1** — 핵심 결과. 가장 중요한 것: **Redis 페일오버 중 초과판매가 실제로 발생했다(214건)**. 반대로 PG 페일오버는 커밋된 주문을 잃지 않았다.

## 2. 핵심 수치

| 실험 | 조건 | 결과 | 판정 |
|---|---|---|---|
| 05 게이트웨이 버스트 | 동시 10~150 건(수준별 1회), 서로 다른 티켓, 재고 100,000 | 503(gw): 수준 10~40 에서 0, 60→2, 100→25, 150→75 (+inventory 503 12). 도착이 25 를 넘은 파드(비-OPEN 5곳)는 전부 정확히 25건만 통과하고 초과분이 503, 25 이하인 파드는 503 0 | **G1 / 가설 P4 확증** (단 원인은 bulkhead 용량 초과, CB OPEN 은 증폭) |
| 02 선착순 | 500 VU, 재고 1,000, 수요 500x3, 속도 제한 기본값 | 201 985 · 409(SOLD_OUT) 248 · 402 15 · 429 352(주문)+queue 429 · 503(gw) 4,128 · 503(inventory) 9 · 구간 TPS 12.15 | 목표(201 rate>=500) **미달**, 정합성은 유지 |
| 02 정합성 | 위와 동일, 사후 SQL | Oversell 0 · Duplicate Charge 0 · Ledger Diff 0.00 · I3 −15(한계 5) | 3대 불변식 **통과**, I3/I4a/c/d **FAIL**(한계 5) |
| E3 PG primary 종료 | 1Hz 쓰기 프로브, 3회, PodChaos pod-kill | MTTR_write 23.3 / 24.5 / 24.0 s (평균 23.9) | 목표 30s **충족**(CP 생존 조건) |
| E3 유실 | 201 응답 주문 55+46+47 = 148건 | PG 에 모두 존재, 누락 0 | 동기복제 RPO 0 **확인** |
| E4a Redis 파드 kill | 02 부하 중 master 파드 삭제 | Sentinel 승격 없음(파드 7초 만에 Ready), 유실 없음(I3 −14 = I4d 14 로 설명됨) | 한계 2 **미발현**(P13 경우) |
| E4d Redis pod-failure 45s | 재고 600, 60 VU x25, T0 = 부하 시작 +12s | 승격 T0+2.8s, **PAID 814 > 재고 600 → Oversell 214**, DB sold 826 | **한계 2 재현(초과판매 실제 발생)** |

## 3. 실험별

### 3.1 부하 05 — 게이트웨이 버스트 (G1)

- **가설(P4)**: 게이트웨이 라우트별 세마포어 bulkhead(동시 25)가 가득 차면 `BulkheadFullException` 이 서킷브레이커 실패로 집계되어 503 이 난다.
- **방법**: `CONFIRM_LOAD=yes sre/scripts/run-load.sh 05` (기본 속도 제한, RUN `20261204T163720`). 1 VU 가 `http.batch` 로 수준별 N 건 동시 주문, 수준 사이 20s 냉각. 게이트웨이 파드 3개(HPA 변동 없음). 원본: `05-gateway-burst/`.
- **결과 (수준별 상태코드, `burst-levels.jsonl`)**

| 동시 수 | 201 | 402 | 503(gw fallback) | 503(inventory) | wall ms |
|---|---|---|---|---|---|
| 10 | 10 | | | | 598 |
| 20 | 20 | | | | 1180 |
| 25 | 25 | | | | 1316 |
| 26 | 26 | | | | 1255 |
| 30 | 30 | | | | 1414 |
| 40 | 40 | | | | 1799 |
| 60 | 58 | | 2 | | 2808 |
| 100 | 68 | 7 | 25 | | 3274 |
| 150 | 63 | | 75 | 12 | 2621 |

- **파드별 nginx 로그(`nginx-edge-gateway-*.jsonl`, UTC) — 결정적 증거**: 구간 내 도착수와 결과

| 구간 | 파드 | 도착 | 503 | 통과(201+402) | 도착 − 25 |
|---|---|---|---|---|---|
| 60 | n99pn | 27 | 2 | 25 | 2 |
| 100 | bcqs7 | 29 | 4 | 25 | 4 |
| 100 | n99pn | 38 | 13 | 25 | 13 |
| 100 | rrj87 | 33 | 8 | 25 | 8 |
| 150 | bcqs7 | 38 | 13 | 25 | 13 |
| 150 | n99pn / rrj87 | 56 / 56 | 33 / 41 | 23 / 15 | 서킷 OPEN 으로 추가 거절 |

  파드에 도착한 요청 중 **정확히 25건만 통과**하고 나머지는 즉시(최대 request_time 0.239s) 503. 구간 60 에서 파드별 도착이 13/20/27 로 갈려 **25 를 넘긴 한 파드에서만** 503 2건이 났다 — 총 동시 수 60 은 3x25=75 보다 작은데도 503 이 났으므로 "총 동시 수 > 75" 가 아니라 "**파드별** 동시 수 > 25" 가 기준이다(분배가 불균등).
- **서킷브레이커 (`prom-*.json`, Prometheus 5s 간격)**: 파드별 `calls{kind="failed"}` 합 = 구간 60·100 에서 27 = 같은 구간 503(gw) 2+25. 구간 150 에서 failed +43, `not_permitted` +32(n99pn 16, rrj87 16) → 503(gw) 75 = 43 + 32 와 정확히 일치. 즉 **bulkhead 거절이 CB 실패로 집계**되고(failed), 누적되면 CB 가 열려(`not_permitted`) 이후 요청까지 거절한다. 150 수준에서 두 파드의 `cb_open=1` 을 `gateway-cb.tsv` 가 보여준다.
- **판정**: P4 **확증**. 다만 CB 자체가 첫 원인이 아니라 bulkhead 용량(25)이 트리거이고 CB 는 증폭기다. 수준 10~40 에서 503 0 은 도착이 파드당 25 아래였기 때문(도착 분포는 nginx 로그가 남은 구간 60/100/150 에서만 검증했고, 10~40 은 503 0 이라는 결과만 있다).
- **부수 관찰**: 수준 100 에서 402 7건 → 사후 DB 에서 7건 모두 `INVENTORY_CONFIRM_FAILED`, 재고 확정은 됐는데 결제는 환불(한계 5, 3.3 참조). `verify-invariants` I3/I4a/c/d FAIL(차이 −7), 초과판매·중복결제·장부차는 0.
- **한계**: 수준당 반복 1회. 임계값 `ord_503_gw_fallback==0` 위반(k6 exit 99).

### 3.2 부하 02 — 선착순 경합

- **방법**: `CONFIRM_LOAD=yes sre/scripts/run-load.sh 02 --vus 500 --stock 1000` (RUN `20261204T164243`), 속도 제한 기본값, loadtest-overlay 미적용. 원본: `02-flash-sale/`.
- **P3 명시**: 이 수치는 "신규 사용자 기준 TPS"가 아니다. 500명이 입장(50명/초 → 약 10초)한 뒤 **입장 토큰을 재사용해** VU 당 최대 3건 주문한 값(수요 1,500). 입장 토큰 재사용은 한계 8.
- **TPS 구간 정의**: `order_window` = 첫 주문 시도~마지막 주문 응답 81.04s 동안의 201 수 / 구간 길이.

| 항목 | 값 |
|---|---|
| 총 실행 시간 | 82.3 s (k6 `test_run_duration_ms`) |
| 주문 시도 | 5,737 (구간 평균 70.8 시도/s) |
| 201 | 985 → **구간 TPS 12.15** (목표 500~1,000 **미달**) |
| 409 SOLD_OUT / 409 IN_PROGRESS | 248 / 0 |
| 402 (INVENTORY_CONFIRM_FAILED) | 15 |
| 429 (주문) | 352 |
| 429 (대기열: enter / status) | 1,691 / 2,044 |
| 503 게이트웨이 fallback | **4,128** (시도의 72%) |
| 503 주문서비스(inventory 불가) / 기타 | 9 / 0 |
| 대기열 대기 | p50 3,993 ms · p95 11,041 ms · max 15,184 ms (500명 전원 입장) |
| 주문 지연(전 시도, 503 즉시 거절 포함) | p95 1,486.7 ms · p99 2,830.5 ms · (201 만의 분포는 기록하지 않음) |
| 호스트 CPU idle | 평균 45.2% · 최저 14.8% (12개 표본/7s 간격) · k6 CPU 최대 282% |
| HPA | edge-gateway 3→6, 다른 서비스 확장 없음 |
| 파드 재시작 / OOM | 증가 없음 |
| 노드 메모리(kubectl top) 최대 | prod-w1 55% · w2 49% · w3 52% · cp 78% |
| thresholds | `ord_429==0` FAIL · `ord_201 rate>=500` FAIL · `ord_503_gw_fallback==0` FAIL |

- **정합성 (`02-flash-sale/verify.txt`)**: `oversell=0 duplicate_charge_rows=0 ledger_diff=0.00` — I1·I2·I5a~f·I6a~f·I7~I10 PASS, I10 클라이언트 201(985) = DB PAID(985). 응답 못 받은 키 808개를 DB 로 분류: PAID 580 · PAYMENT_FAILED 4 · SOLD_OUT 224(응답 유실이 있어도 주문이 중복 생성되지 않음). **FAIL**: I3(−15), I4a(sold 1000 vs PAID 985), I4c, I4d(15) — 전부 `INVENTORY_CONFIRM_FAILED` 15건이 설명(3.3).
- **발생기 병목 판정**: 기준은 `dropped_iterations>0 && idle<20%`. 02 는 per-vu 실행기라 dropped_iterations 가 정의되지 않고, idle 최저 14.8% 표본이 1개 있다 → **발생기 영향이 없다고 단정할 수 없다**. 다만 503 의 원인은 3.1 의 서버측 bulkhead 로 설명되고 k6 neterr 0 이므로 TPS 12 가 발생기 한계라는 증거는 없다.
- **판정**: 정합성 가설(불변식 3종) 확증. 처리량 목표 미달은 G1(게이트웨이 503 72%)이 지배 — 같은 설정에서 서버 용량 자체는 측정되지 않았다(미측정).
- **한계**: 1회 실행. 속도 제한 기본값 그대로(D1).

### 3.3 한계 5 가 부하에서 자연 발생

모든 02 계열 실행에서 `PAYMENT_FAILED/INVENTORY_CONFIRM_FAILED` 가 나왔고, 그 수만큼 정확히 I4d(확정됐지만 PAID 아님)가 나왔다: 05: 7 · 02(500VU): 15 · E4a: 14 · E4b: 4 · E4c: 5 · E4d: 12. 환불은 됐는데 좌석(재고)은 팔린 상태로 남는다(한계 5 "응답 유실" 경로가 **부하(게이트웨이/재고 서비스 지연)에서 재현**). 주문 DB 쿼리: `PAYMENT_FAILED|INVENTORY_CONFIRM_FAILED|7`(05).

### 3.4 카오스 E3 — PostgreSQL primary 종료 (MTTR)

- **방법**: Chaos Mesh 2.8.9 PodChaos(pod-kill, grace 0) 를 `sre/scripts/measure-mttr.sh cnpg-kill` 로 3회. 1Hz 게이트웨이 프로브(카탈로그 조회 · 대기열 입장 · 주문 쓰기). 원본: `e3-cnpg-kill/<run>/` (`mttr.json`, `probe-*.tsv`, `state-cnpg.tsv`, `lostcheck.txt`, `timelines.txt`).
- **MTTR 정의(호스트 epoch ms)**: MTTR_write = T0 이후 첫 쓰기 프로브 실패 ~ 연속 5회 성공 시작(`outage_s`). T0 = apply 직전. 프로브 해상도 1s(쓰기 프로브 실패는 3s 타임아웃이라 실제 간격 ~4s).

> **2026-12-23 정정**: 아래 쓰기 중단은 첫 성공 요청을 보낸 때까지만 센 값이다. 응답을 받은 때까지 세면 23.3 / 24.5 / 24.0초다(TS-144).

| 회차 | 대상 → 새 primary | 첫 실패(T0+s) | **MTTR_write(s)** | currentPrimary 변경 / rw 엔드포인트(T0+s) | healthy 복귀(T0+s) | 실패 프로브 | 읽기·대기열 |
|---|---|---|---|---|---|---|---|
| 1 | pg-main-1 → pg-main-2 | 1.32 | **20.31** | 22.32 / 22.32 | 42.96 | 5 (503) | 200 x70 / x71 |
| 2 | pg-main-2 → pg-main-1 | 0.15 | **23.18** | 21.88 / 21.88 | 33.14 | 4 (503 3, 000 1) | 200 x61 / x61 |
| 3 | pg-main-1 → pg-main-2 | 0.44 | **20.27** | 22.22 / 22.22 | 33.33 | 5 (503) | 200 x61 / x61 |

- 쓰기 복구(recovered_ms)가 상태 폴러의 `currentPrimary` 변경 감지(T0+21.9~22.3s)보다 먼저 보이는 회차가 있다 — 폴링 0.5s·프로브 시작 시각 해상도 때문이며, 두 값은 ±1~2s 로 해석한다.
- **유실 여부**: 실험 중 201 로 응답받은 프로브 주문의 멱등키를 새 primary 의 `orders` 에서 조회(`lostcheck.txt`): 55/55, 46/46, 47/47 존재(`status='PAID'`), **누락 0**. 동기복제(any 1)에서 RPO 0 확인. (재고 이벤트 프로브 전용, 소량 1Hz 부하만 — 대량 쓰기 중 유실은 측정하지 않았다.)
- **타임라인 분기(TS-047) 재현 여부**: 재현되지 않음. 매 회차 후 두 레플리카 모두 `pg_stat_replication` 에서 `streaming/quorum`, 클러스터 healthy 3/3(`timelines.txt`). 최종 timeline: pg-main-2 = 6(primary).
- **판정**: 가설(MTTR < 30s, RPO 0) **확증** — 단 컨트롤 플레인이 살아있는 조건(한계 9). 쓰기 중단 ~20s 는 승격(22s)이 지배하고 앱 재시도/게이트웨이는 503 으로 응답(읽기는 영향 없음). 목표 30s 에 대한 여유는 약 7~10s.
- `infra/data-ha/scripts/verify.sh prod`: E3 직후와 최종 모두 `kafka.roundtrip.order.paid` 1건만 FAIL, 나머지 PASS(복제·동기·Redis·Kafka ISR). 원인은 이 검사가 `order.paid` 토픽 전체를 `--from-beginning` 20s 안에 읽어야 마커에 닿는데, 부하 시험으로 토픽이 5,479건으로 커져 20s 안에 1,418건만 읽고 타임아웃(`e3-cnpg-kill/20261204T164509-mttr-cnpg-kill/verify-data-ha.txt`)한 것 — **검증 스크립트의 확장성 한계**이지 Kafka 장애가 아니다(under-replicated 0, 컨슈머 lag 0). 인프라 스크립트이므로 수정하지 않았다.

### 3.5 카오스 E4 — Redis master 종료 (한계 2·3)

- 한계 3(고립)은 NetworkChaos 제외(D7)라 미실행.

| 실행 | 주입 | 부하 | Sentinel 승격 | 결과 |
|---|---|---|---|---|
| a `a-podkill-load` | PodChaos pod-kill (redis-2) | 02, 300 VU, 재고 5,000, T0 = k6 시작 +53s | **없음** (redis-2 파드가 T0 07:52:28Z 재생성, 07:52:35Z Ready = 7초) | I3 −14, I4d 14 → 순수 한계 5. 초과판매 0 |
| b `b-podfailure-3000` | PodChaos pod-failure 45s (redis-2) | 02, 60 VU x15, 재고 3,000 (수요 900) | redis-2 → redis-1, **T0+2.69s** | PAID 900, I3 **+204**(되살아난 재고), 초과판매 없음(재고 충분) |
| c `c-podfailure-late-600` | 위와 동일(재고 600) | **무효**: 주입(T0)이 k6 종료 후(17:00:50) | redis-1 → redis-2 | 부하와 겹치지 않아 평가에서 제외(정합성 PAID 595 ≤ 600) |
| d `d-podfailure-600-oversell` | pod-failure 45s (redis-2) | 02, 60 VU x25, **재고 600**, T0 = 시작 +12.2s | redis-2 → redis-1, **T0+2.79s** | **PAID 814 > 600 → Oversell 214**, DB sold 826 > total 600(I4b FAIL), I3 **+251** |

- **d 의 정합성 상세(`d-podfailure-600-oversell/verify.txt`)**: `orders by status: PAID=814, PAYMENT_FAILED=45, SOLD_OUT=59`; Redis 잔여 0 + PAID 814 + hold 37 = 851 ≠ 600; `oversell=214 duplicate_charge_rows=0 ledger_diff=0.00`. 즉 **초과판매된 주문도 원장에는 정확히 대응**(장부차 0, 중복결제 0) — 돈과 장부는 맞지만 재고가 600 한도를 넘어 팔렸다. 응답 한 201 수 = DB PAID 수(I10 PASS, 814).
- **쓰기 불가 구간**: 승격까지 2.7~2.8s(1s 폴링 해상도). 같은 구간 카탈로그 조회·대기열 입장 프로브는 d: 73/73 모두 200(`probe.tsv`). 주문은 k6 가 전부 재시도해 d 에서 503 0·neterr 0(`summary.json`), 단 402 45건.
- **재연결**: 서비스 4종(catalog·queue·inventory·order) 로그에 `Reconnected to redis-1...` 확인(`Reconnecting, last destination was redis-2...` 직후), catalog·queue 프로브 200 유지. **TS-051(카탈로그 새 master 미재연결)은 이번에 재현되지 않았다**. 복구에 수동 조치 불필요(파드 재시작 없음). 단 inventory 로그에 sentinel 의 `slave ... is down/up` 반복.
- **메커니즘은 미규명**: 승격 후 +204/+251 차감이 사라진 정확한 경로(복제 지연 대 AOF)는 레플리카 offset 을 캡처하지 않아 확정하지 못했다. 관찰된 사실은 "승격 직후 재고 키 값이 주문 수로 기대되는 값보다 크다"뿐이다. 비교군: 승격 없는 a 와 02 본실행(재고 1,000/500 VU)에서는 보존식이 한계 5 건수만큼만 어긋났다.
- **P13 구분**: a(파드 7초 복귀, 승격 없음) vs b/d(pod-failure 로 수 초 이상 불능, Sentinel 승격 2.7s). Sentinel 의 down-after 가 매우 짧아 pod-kill 만으로는 승격 여부가 파드 복귀 속도에 달려 있다.
- **판정**: 한계 2 **확증(초과판매 실제 발생)**. 단 재고 여유가 큰 b 에서는 +204 가 보이지만 판매 한도를 넘지는 않았다 — 영향은 재고 여유가 적을수록 초과판매로 바뀐다.
- **주의**: 승격 주입이 `pod-failure`(컨테이너 이미지 교체, 45s)이지 `pod-kill` 이 아니다(`d-.../applied.yaml`). 실제 노드/프로세스 장애와의 동등성은 가정이다. 계획서 E4 매니페스트(04)와 다르다는 점을 명시.

### 3.6 Chaos Mesh 설치

- 10분 타임박스 안에 성공(약 3분, 이미지 pull 대부분). `helm upgrade --install chaos-mesh --version 2.8.9 -f sre/chaos/values.yaml`, `chaos-mesh` NS privileged 라벨, `ticketing/data` 에 `chaos-mesh.org/inject=enabled`. 컨트롤러 1 + 데몬 3 모두 1/1(`chaos-mesh-setup/pods.txt`). containerd 2.2.1 · Cilium 조합에서 **PodChaos 는 정상 동작**(무해 테스트 + E3x3 + E4 4회). NetworkChaos 는 시도하지 않아 **그 조합은 여전히 미확인**.
- 첫 무해 테스트가 `no pod is selected` 로 실패한 이유는 내가 쓴 라벨(`app=`)이 틀려서 — 이 저장소의 파드 라벨은 `app.kubernetes.io/name`.
- `measure-mttr.sh redis-kill` 은 Sentinel 승격이 안 일어나면 180s 를 대기한 뒤 `recovery_condition_met=no` 로 끝난다(a 에서 발생, 정의상 의도).

### 3.7 관측 스택 · 호스트

- 부하·장애 전 구간에서 Tempo(`tempo-0`) · OTel Collector 재시작 0 (최종 시점 age 73m/76m, RESTARTS 0). `platform` NS 에서 비정상 파드 없음.
- 호스트: 02 본실행 idle 평균 45.2%/최저 14.8%, k6 CPU 최대 282%. `preflight` 시점 idle 58~72%. dev 클러스터는 가동 상태로 둠(D2).
- ticketing 재시작 누계 12 로 시험 전후 동일(기준선 12, `catalog-9t972`·`ledger-hfgkl` 6회는 이전 슬립 사고분).

## 4. 사전 관찰: 유휴 상태에서도 503

실행 직전 점검에서 유휴 게이트웨이가 `GET /api/catalog/events` 에 **503 을 1회** 반환했다(`200 503 200`, 이후 12회 연속 200). 원인은 조사하지 않았다(미확정). 직전(TS-051 이후) 카탈로그 파드가 재시작된 직후였던 점만 관찰했다.

## 5. 해석상의 한계

- **표본 수**: 05 는 수준당 1회, 02 본실행 1회, E3 3회, E4 의미 있는 승격 2회(b,d)·무승격 1회.
- **속도 제한(D1)** 기본값 그대로: 429 가 존재(352+3,735)하나 G1 의 503(4,128)이 더 큼. 서버 용량 상한은 이 실험으로 알 수 없다.
- **발생기**: 호스트가 VM 9대와 부하를 같이 돌려 idle 최저 14.8%. 02 처리량을 서버 한계로 해석하지 말 것.
- **미실행(→ 0.2.2 재측정 §7 에서 E5·E2·03·04·PDB 는 실행함)**: 01 읽기 스파이크(캐시 적중률/p95), 03 HPA 연쇄, 04 소크, E1 파드 kill(WAS), E2 카나리 지연, E5 Kafka, E6 Redis 고립, PDB 확인, 대시보드 스크린샷(Prometheus API 결과 JSON 으로 대체: `05-gateway-burst/prom-*.json`).
- E4d 는 `pod-failure` 로 주입했으므로 `pod-kill` 기준 계획서와 다르다.
- 최종 상태: `smoke-final.txt` 38 PASS (`RESULT PASS (prod)`), `verify-final.txt` `kafka.roundtrip.order.paid` 1건 FAIL(3.4 원인), 그 외 PASS.

## 6. 개발 단계 재측정 (2026-12-05 00:1x ~ 00:45 KST, prod, 이미지 6종 0.2.0 / catalog 0.1.3)

> 같은 스크립트·같은 조건(E4d: 재고 600·60 VU x25·THINK 800ms·T0=시작+12s·pod-failure 45s, 02: 500 VU·재고 1,000)으로 재실행. 재고는 서비스 API(`POST /internal/inventory/stock`)로 적재. 사전 점검의 알려진 FAIL(아래 6.5)을 `--allow-preflight-fail` 로 안고 진행했다(preflight.txt 에 FAIL 이 그대로 남아 있다).

| 항목 | 이전 | 이번 |
|---|---|---|
| E4d PAID (재고 600) | 814 (초과판매 214) | **599 / 600** (초과판매 0, 2회) |
| E4d DB sold ≤ total | 826 > 600 (FAIL) | 599 ≤ 600 / 600 ≤ 600 (PASS) |
| E4d I4d (환불됐는데 좌석 잔존) | 12 | **0 / 0** |
| 02 201 수 · 구간 TPS | 405 · 5.59 (수정 전 985 · 12.15) | **503 · 7.70 / 341 · 4.90 / 357 · 5.07** |
| 02 I4d | 486 | **0 / 0 / 0** |
| 02 Hikari 타임아웃 | +1,258 | **+660 / +1,035** (풀 7 로 축소) |
| 02 503(inventory 불가) | 7,125 | 5,290 / 7,841 / 7,631 |

- 근거 디렉토리: `e4-redis-kill-v2/`, `02-after-be-fix/`, `01-read-spike-after-be-fix/`, `e1-was-kill/`, `e6-redis-partition/`, `finding-kafka-cnp-apiserver/`, `final-state-20261205/`.
- **E4d**: Sentinel 승격 T0+1.85s / +1.78s(폴링 0.3s). `inventory_confirm_rejected_total{reason="capacity"}` run1 합 32·run2 합 34(누적 66−32), `confirmation_cancelled` run1 19·run2 10, `stock_rebuilt{mode=clamp}` run1 4·run2 6 — PG 권위값이 부풀려진 Redis 카운터의 초과분을 실제로 막았다. 주문 실패 사유(`db-breakdown-run1-run2.txt`): CAPACITY_EXCEEDED 28/29, CONFIRM_FAILED 7/4, RESERVATION_EXPIRED 17/15. 여전히 FAIL 인 것은 I3 보존식(+2/+4: hold 항목이 남음, 원인 미규명)뿐이며 판매 한도·중복결제·장부차에는 영향 없음.
- **02**: 정합성(초과판매·중복결제·장부차 0, I3 PASS, I4d 0)은 통과. 처리량은 개선되지 않았다(수정 전 985 → 후 405 → 이번 503/341/357). 원인은 풀이 아니라 **핫 로우 직렬화**: run2·3 의 `pg_stat_activity`(3s 표본)에서 inventory_app 연결이 `active/Lock:transactionid`로 표본당 6~27개(합 367~374/20표본), `IPC/SyncRep` 도 나타남. run3 스레드 덤프(`02-after-be-fix/run3-.../threaddump-1.log`): http 스레드 112개 중 93개가 `ReservationService.java:101`(`tx.execute` = Hikari 연결 대기), 9개가 `withLock`, 7개만 SQL 실행 중. Hikari 로그 `total=7, active=7, idle=0, waiting=24`. 즉 같은 `inventory_item` 행 UPDATE 가 동기복제 커밋(SyncRep)을 기다리는 동안 잠금을 쥐어 줄을 서고 풀 7 이 고갈된다.
- `pg too many connections`: 0건(pg-main-1~3 로그 `pg-toomany-count.txt`). HPA 로 주문 7~8 파드까지 늘었으나 기동 실패 없음.
- **01 읽기**: 목표 미달(rate>=2000 FAIL, catalog_429 FAIL). 총 201,750 요청 중 200 79,869 · 429 121,880 · 503 0. 캐시 적중률 0.9999(hit 79,854 / miss 9, 단 시험 중 HPA 로 파드 구성이 바뀌어 신뢰도 낮음). list p95 19.96ms·p99 43.76ms(429 포함 전체). 호스트 CPU idle 최저 0.72%(k6 54.5%) — 발생기 한계 가능성이 크다.
- **E1 WAS kill(order-payment pod-kill)**: 무부하 1회: 프로브 전부 성공(카탈로그 200x36·주문 201x33·대기열 200x36), deploy ready 1.28s 에 떨어져 5.59s 에 복구. 부하 중(60 VU x80, 재고 5000) 1회: 프로브 전부 성공, ready 1.69s→8.18s, k6: 201 1,178 · 503(gw) 4 · 503(inventory) 5 · 402 5 · 409 IN_PROGRESS 8 · neterr 0. **실행 중이던 주문 1건이 고아로 남음**: I5e(주문 행 없는 결제 1)·I5f(IN_PROGRESS 멱등키 1)·I4a/c/d(확정 1) FAIL — 한계 4(정리 장치 없음)의 재현. 초과판매·중복결제·장부차는 0.
- **E6 Redis 고립(NetworkChaos partition, 60s)**: Chaos Mesh NetworkChaos 가 containerd 2.2.1+Cilium 에서 **동작함**(Sentinel 승격 T0+7.59s, redis-1→redis-2). 게이트웨이 프로브 전부 성공(카탈로그 200x102·주문 201x90·대기열 200x102). 프로브 이벤트 사후 검증(`verify-probe-event.txt`): PAID 108, DB sold 108 ≤ 100000, **Redis 보존식 차이 +59**(차감 59건이 새 master 에 없음) — 한계 3 재현, 한도에 닿지 않는 이벤트라 초과판매는 아님. 고립 중 옛 master 의 쓰기 구간과 59건의 관계는 규명하지 못했다.
- **미실행**: E5(Kafka) — 브로커 1개가 이미 내려가 있어(6.5) 두 번째를 죽이면 min.insync.replicas=2 가 깨진다. E2·03·04 는 지시에 따라 제외.

### 6.5 새로 발견한 문제

1. **Kafka 브로커 1(kafka-main-dual-1)이 기동하지 못한다** — 새 `data` NS CiliumNetworkPolicy `kafka` 에 kube-apiserver(192.168.67.32:6443) egress 가 없어 Strimzi `KubernetesSecretConfigProvider` 가 `kafka-main-trustbundle` 조회에서 timeout. Hubble: `data/kafka-main-dual-1 <> 192.168.67.32:6443 (kube-apiserver) policy-verdict:none EGRESS DENIED` 54건(`finding-kafka-cnp-apiserver/hubble-dropped.txt`), 다른 data 파드 드롭 없음. 결과: ISR 2/3·under-replicated 134, `verify.sh prod` 2건 FAIL(data.pods.ready, under-replicated). 브로커 0·2 는 재기동 없이 살아 있어 주문 흐름은 통과했지만(min ISR 2 에 여유 0) 재시작되는 순간 같은 이유로 못 올라온다. 정책은 수정하지 않았다.
2. `smoke.sh prod`: deploy.ready FAIL 은 catalog Rollout Degraded(5/5)뿐(`final-state-20261205/smoke.txt`).

## 7. 0.2.2 재측정 (2026-12-05 01:21 ~ 02:50 KST, prod, 7개 서비스 전부 0.2.2)

> 같은 스크립트·조건(02: 500 VU·재고 1,000, E4d: 재고 600·60 VU·THINK 800ms·pod-failure 45s)으로 재실행. 사전 점검은 PASS(`RESULT PASS (preflight)`, 호스트 idle 70.9%). 변경점: 카탈로그 기동 워밍업, 재고 버킷화(16개, SKIP LOCKED), 거절 사유 분리, Kafka CNP 수정. **부하 발생기는 이번에도 맥북**(VM 9대와 공용) — 아래 표의 "호스트 idle 최저"를 매 실험 병기한다.

### 7.1 결론 (이전 0.2.0 → 이번 0.2.2)

```mermaid
flowchart LR
  A["0.2.0: 같은 inventory_item 행 UPDATE 직렬화<br/>Lock:transactionid 표본당 6~27 · 풀 7 고갈"] -->|버킷화 16개| B["0.2.2: 재고 DB 대기 0<br/>(Lock:transactionid 0건 · inventory Hikari 타임아웃 0)"]
  B --> C["새 병목: order-payment orders-write 풀(6)<br/>스레드 덤프 http 39개 중 29개 getConnection 대기<br/>order_app 커밋 IPC/SyncRep · LWLock/WALWrite"]
```

| 항목 | 0.2.0 (3회) | 0.2.2 (3회) |
|---|---|---|
| 02 201 수 / 재고 1,000 | 503 / 341 / 357 | **1000 / 1000 / 1000** (매진) |
| 02 구간 TPS (201/주문 구간 초) | 7.70 / 4.90 / 5.07 | **36.1 (27.7s) / 30.3 (33.0s) / 48.2 (20.7s)** |
| 02 주문 지연 p95 / p99 (ms) | run3: 2,773 / 4,505 | 5,093 / 6,246 · 4,789 / 6,090 · **2,222 / 2,640** |
| 02 503 inventory 불가 | 5,290 / 7,841 / 7,631 | **0 / 0 / 0** |
| 02 402(결제 거절) | run3 1,621 | **0 / 0 / 0** |
| 02 503 gateway fallback | – | 410 / 121 / 5 |
| 02 429 | – | 149 / 0 / 695 |
| 02 I1~I10 · I4d · I4f~h(버킷) | I4d 0 / I3 PASS | **전부 PASS** (oversell 0, 중복결제 0, ledger diff 0, I4d 0, Σcapacity=1000, Σsold=1000, 16개 버킷) |
| 02 Hikari 타임아웃 | +660 / +1,035 (inventory 풀 7) | inventory-write **0 / 0 / 0**, orders-write +23 / +2 / 0 |
| 02 pg_stat_activity Lock:transactionid | 표본당 6~27 (합 367~374/20표본) | **0건** |
| 02 pg_stat_activity inventory_app SyncRep | 있음 | 17 / 6 / 14 (표본 합), LWLock/WALWrite 6 / 4 / 2 |
| 02 pg_stat_activity order_app SyncRep + WALWrite | – | 29+31 / 54+34 / 34+19 (표본 합, 20~25표본) |
| 호스트 idle 최저 (02 3회) | 0.72~14.8% (§5·§6, 시험별) | 0.30% / 0.0% / 0.36% |

- 근거: `02-after-0.2.2/run1-500vu-1000/`, `run2-500vu-1000-threaddump/`, `run3-500vu-1000-threaddump-order/` (k6.txt · summary.json · verify.txt · pgactivity.txt · metrics-before/after.txt · host.tsv · hpa-*.txt).
- **주의 (비교의 약점)**: run1 은 파드 3개·기동 4분 뒤(콜드 JIT, p95 5.1s·gw 503 410)이고, run2 는 직전 run1 의 HPA 확장(inventory 6·order 6·gateway 6)이 남은 채 시작했다. run3 만 HPA 스케일다운(약 7분 대기) 후 파드 3개로 시작했다. 세 번의 구성이 달라 표본 3개를 평균내지 않았다. 처리량은 **재고가 1,000 에서 매진되는 순간 시험이 끝나므로** 이전(매진 못 하고 실패) 수치와 동일 의미가 아니다 — "얼마 걸려서 1,000 을 다 팔았나"로 읽어야 한다(27.7 / 33.0 / 20.7초).
- **스레드 덤프 (각 1회, 부하 시작 +8~10초)**:
  - run2 inventory 파드 `26f9t`: http-nio-8080 27개 중 17개 유휴, 3개 `StockBuckets.pick`(DB 소켓 읽기), 3개 `confirm` DB, Redisson 대기 몇 개 — **Hikari getConnection 대기 0**.
  - run3 order-payment 파드 `ljpm9`: http-nio-8080 39개 중 **29개가 `HikariPool.getConnection`(ConcurrentBag.borrow)** 에서 대기 — `OrderService.execute:110` 12, `IdempotencyStore.claim:32` 11, `OrderService.finish:164` 6 …; Mock 결제 `sleep` 1개. 풀 크기 `hikaricp_connections_max` = 6.
- 병목 이동 해석: 재고 행 잠금은 사라졌고 대기는 주문 DB 쪽 커밋(동기복제 SyncRep/WALWrite)과 6개짜리 연결 풀로 옮겨갔다. 풀 크기를 키우는 튜닝은 **하지 않았다**(측정만). 표본 1회씩이라 "풀이 원인"은 가설이다.
- `pg too many connections`: 0건(`pg-toomany-count.txt`), 앱 연결 오류 로그 0.
- 관찰: 02 의 `reconciliation API` 가 매 실행(01:21, 01:50)에서 `orderCount 6543` 으로 동일 — 주문이 늘어도 값이 안 변함. 원인 미확인(캐시/UTC 일자 집계 추정, 미검증).

### 7.2 E4d (Redis master `pod-failure` 45s, 재고 600, 60 VU)

| 항목 | 0.2.0 (v2, 주입 T0+12s) | 0.2.2 주입 T0+12s (`run*-d-600`) | 0.2.2 주입 T0+5s (`run*-d-600-at5`) |
|---|---|---|---|
| 판정 | 유효 | **무효**: 주문 구간이 12.9~13.4초로 끝나 주입이 부하 종료 직전에 겹침 | 유효 |
| PAID / 재고 600 | 599 / 600 | 600 / 600 (2회) | **600 / 600 (2회)** |
| 201 · SOLD_OUT 409 | – | 600 · 60 | 600 · 60 |
| 초과판매 · 중복결제 · 장부차 · I4d | 0 · 0 · 0 · 0 | 0 · 0 · 0 · 0 | **0 · 0 · 0 · 0** |
| Sentinel 승격 (T0 이후) | 1.85 / 1.78 s | 1.87 s (run1, redis-2→redis-1) / **24.15 s (run2, redis-1→redis-2)** — 같은 조건에서 13배 차이, 원인 미규명(`sentinel.tsv`) | 1.81 s (redis-2→redis-0) / 1.90 s (redis-0→redis-2) |
| I3 보존식 | +2 / +4 | 0 / 0 (PASS) | **+347 / +346 (FAIL)** — Redis 잔량 344/340 + PAID 600 + hold 3/6 |
| 거절 사유(`RESERVATION_*`, `inventory_confirm_refused_total`) | CAPACITY 28/29 등 | 시리즈 없음 | **시리즈 없음** — 거절 자체가 0건(주문 상태는 PAID·SOLD_OUT 뿐) |
| `inventory_expired_settled_confirmed_total` | – | 0 | 0 |

- 근거: `e4-redis-kill-v3/run{1,2}-d-600/`, `run{1,2}-d-600-at5/` (result.txt · verify.txt · sentinel.tsv · metrics-*.txt · k6.txt · host.tsv).
- **해석**: 판매 한도는 지켜졌다(PAID=600=재고). 그러나 Redis 카운터는 페일오버로 **차감이 대량으로 사라져(+346~347) 부풀려졌고**, 이후 PG 쪽 버킷이 막아 초과판매는 없었다. 이전(+2/+4)보다 훨씬 큰 이유는 규명하지 못했다(주입 시점이 더 일렀다는 점 외 미확정). 프로덕션 설정에 `inventory.watchdog.enabled` 가 없어(자가치유 꺼짐) 부풀려진 값이 그대로 남는다 — 이벤트 종료 후 `GET stock:evt-k6-20261205T014224:VIP` = 344 로 확인. 같은 이벤트를 재판매하면 Redis 는 통과시키고 PG 가 막는 불필요한 왕복이 생길 것(추정, 미실행).
- 호스트 idle 최저는 `host.tsv` 참조(E4d 4회 동일 스크립트).

### 7.3 E5 Kafka 브로커 kill (ISR 3/3 상태에서 `kafka-main-dual-0` pod-kill)

| 항목 | 실행 1(무효) | 실행 2(유효, 60 VU x 80, 재고 5,000, `MAX_ATTEMPTS=200`) |
|---|---|---|
| 주입 시각 | k6 종료(+25s) 이후 | k6 시작 +23s (T0), 주문 진행 중 |
| 사용자 체감(게이트웨이 프로브 1Hz) | 실패 0 | **카탈로그 200x97 · 주문 201x77 · 대기열 200x97, 실패 0** |
| k6 | 201 1,200 | **201 4,800 / 4,800, 409·402·429·503·neterr 0** |
| under-replicated 최초 관측 / ISR 복구 | 7.63 s / 16.49 s | **2.91 s / 17.83 s** (3s 폴링) |
| outbox 미발송 peak / 0 복귀 | 2 / – | **550 / 71.2 s** |
| 유실 · 중복 소비 · 장부 | PASS | **I6a~f 4,800 = 4,800 = PAID, 차변=대변=PAID 금액=1,056,000,000.00, ledger diff 0, I7 0, I8 lag 0, I9 DLQ 0, I10 일치** |
| 사후 | – | 브로커 복구, preflight PASS(`kafka: under-replicated partitions 0`) |

- 근거: `e5-kafka-kill/run1-injected-after-load-end/`, `run2-injected-under-load/` (chaos-kafka-kill/mttr.json · state-kafka.tsv · state-outbox.tsv · verify.txt).
- 실행 1 이 무효인 이유: 02 의 `MAX_ATTEMPTS` 기본 20 때문에 60 VU x 20 = 1,200 건에서 25초에 끝났고, `measure-mttr.sh` 가 주입 전 20초 정상 구간을 두므로 주입이 부하 종료 후에 있었다.
- 발행 지연: 브로커 kill 구간에서 outbox 가 550 건까지 쌓였다가 71초 뒤 0 으로 돌아왔다(부하가 계속 쌓는 중의 값이라 "복구 시간" 이 아니라 "다시 따라잡은 시각"이다). 이벤트별 발행 지연 분포는 측정하지 않았다.

### 7.4 E2 카나리 지연 주입 (Argo Rollouts 자동 롤백)

| 지연 | 결과 | 롤백 감지 / 완료 (주입 후) | 사용자 체감 | Rollout 최종 |
|---|---|---|---|---|
| 700ms | **롤백 없음 — 승격(promoted) 274.4s** | 해당 없음 | 카탈로그 200x385·000x6·503x2 (+219s 부근 4.0초, 승격 구간) | Healthy (자동) |
| 450ms (`DELAY_MS=450`) | **자동 롤백** | **94.3 s / 110.0 s** | 카탈로그 200x138, 실패 0 | Degraded(abort) → **수동 복구 후 Healthy** |
| 300ms (02b 대조군) | **자동 롤백** | **79.9 s / 96.6 s** | 카탈로그 200x126, 실패 0 | Degraded(abort) → **수동 복구 후 Healthy** |

- 근거: `e2-canary-delay/run1-700ms/`, `run2-450ms/`, `run3-300ms/` (state-rollout.tsv · mttr.json · analysisruns.yaml · events-after.txt · `analysis-probe-pod-logs-all.txt`).
- **700ms 가 롤백을 만들지 못한 이유(실측)**: 주입(T0)이 카나리 파드 Running 직후라, 지연이 걸린 채 기동한 파드가 **readiness 프로브 타임아웃**(이벤트 `Readiness probe failed: ... context deadline exceeded`, 프로브 timeout 3s)으로 Ready 가 되지 못했다. Ready 는 Chaos 가 해제(duration 180s)된 직후인 +183.6s. 분석(AnalysisRun)은 Ready 이후에야 시작돼 지연 없는 파드를 검사했고 5회 모두 통과(p95 0.010~0.197s), 그대로 승격됐다. 이 경우 "Argo 분석이 느린 카나리를 잡았다"가 아니라 "느린 카나리는 아예 트래픽을 받지 않았다"가 맞다.
- 450/300ms 에서는 파드가 Ready 가 되었고(+57.7s / +51.2s) 분석 프로브 1회가 실패했다 — 실패 사유는 **p95 > 1.0s 가 아니라 curl 3초 타임아웃**(450ms: `requests=8 non200=3 error_percent=37 p95_seconds=3.000`, 300ms: `non200=2 error_percent=25 p95_seconds=3.000`). 사전 문서의 "300ms 는 롤백이 안 일어난다(추정)" 는 **반증**됐다.
- 목표 "자동 롤백 < 60s(주입 기준)" 는 **미달**: 450ms 110.0 s, 300ms 96.6 s. 감지→완료(abort 후 카나리 정리)만 보면 15.7 s / 16.7 s. 주입 시점을 파드 Ready 이후로 늦춘 시험은 하지 않았다.
- **복구 절차의 결함**: 롤백(abort)된 Rollout 은 `Degraded` 이고 `drill.py restore` 가 "Rollout 이 Healthy 가 아님" 으로 거부한다. `measure-mttr.sh` 는 그 거부를 그냥 기록하고 끝나므로 Rollout 이 Degraded 로 남았다. 수동으로 `kubectl patch deployment catalog-search-service --type=json -p '[{"op":"remove","path":"/spec/template/metadata/annotations/drill.ticketing~1revision"}]'` → 8초 뒤 `Healthy`(`run2-450ms/manual-restore.txt`, `run3-300ms/manual-restore.txt`). 최종 상태: Rollout Healthy 3/3.
- 호스트 부하 발생기는 이 실험에서 쓰이지 않았다(프로브 curl 만).

### 7.4b E2 카나리 지연 재측정 v2 (2026-12-05 05:09 ~ 05:26 KST, prod, 앱 0.2.5, TS-073 분석 변경 반영: interval 5s · 8요청 동시 · curl -m 2 · progressDeadline 180)

**결론**: 정상 배포 3회는 오탐 0건(측정 27회 전부 통과)이었고, 지연 주입은 **5회 모두 자동 롤백**됐다(주입 후 abort 8.4~14.3s, 이전 96.6/110.0s·700ms 미롤백). 단, 주입 시점이 "카나리 Ready 후"로 바뀐 비교이며(아래 한계), 목표 "<60s"는 이 조건에서 충족.

| 구분 | 지연 | 주입 시점 | 분석 실패 측정(파드 `elapsed_s` / p95) | 감지(주입→측정 종료) | abort(Degraded) | 카탈로그 프로브 실패(주입 구간) | 복구(`rollout-restore.sh`) |
|---|---|---|---|---|---|---|---|
| 이전 run3 | 300ms | 파드 Running 직후 | curl 3s 타임아웃 | 79.9s | 96.6s(완료) | 0 | 수동 |
| 이전 run2 | 450ms | 파드 Running 직후 | curl 3s 타임아웃 | 94.3s | 110.0s(완료) | 0 | 수동 |
| 이전 run1 | 700ms | 파드 Running 직후 | (readiness 가 파드를 막음) | - | **롤백 없음, 승격 274.4s** | 6x000+2x503 | - |
| v2 run2 | 300ms | Ready 즉시 | 1s / p95 1.156s | 8.0s | 8.4s | 0 | 106s(아래) rc=0 |
| v2 run5 | 300ms | Ready+3s | 1s / p95 1.106s | 13.1s | 14.3s | 0 | 2s rc=0 |
| v2 run6 | 300ms | Ready+8s | 2s / p95 1.104s | 8.2s | 8.9s | 0 | 2s rc=0 |
| v2 run3 | 450ms | Ready 즉시 | 2s / p95 1.813s | 8.5s | 8.7s | 0 | 2s rc=0 |
| v2 run4 | 700ms | Ready 즉시 | 2s / 8/8 타임아웃(error 100%) | 8.6s | 10.1s | 0 | 2s rc=0 |
| v2 run1 | 300ms | - | **무효**: preflight 에서 게이트웨이 503 1회로 중단(주입 없음, 보존) | | | | |

- 정상 배포(`e2-canary-delay-v2/normal-deploys/normal{1,2,3}`): 각 트리거→Healthy **106s**, 분석 측정 9/9/10회, 파드 `elapsed_s` 0~1s, p95 최대 0.31s, abort·failed 0. 측정 주기 9~11s(interval 5s + Argo 측정 4~6s). AnalysisRun 최종 phase 는 Successful 1 / Inconclusive 2(`Metric Terminated` = 승격 완료 시 진행 중 측정을 Argo 가 종료한 것; Rollout 은 Healthy·abort=false, 이전부터 같은 현상: 본 작업 전 AR 2건도 Inconclusive). 정상 배포 중 사용자 프로브는 수집하지 않았다.
- **"30~37s 불일치" 규명(부분)**: 새 프로브는 파드 안 소요(`elapsed_s`)가 0~2s 인데 Argo 가 기록한 측정(startedAt→finishedAt)은 정상 6s(4~6s), 실패 9s(run2~4)/6s(run5·6). 즉 **측정 1회의 대부분이 job 파드 소요가 아니라 Argo/Job 컨트롤러 오버헤드 약 4~7s** 다. 이전 30~37s 는 순차 8요청(3s 타임아웃)에 이 오버헤드가 더해진 값이고, 이전 프로브에 `elapsed_s` 가 없어 오래된 ~7~10s 잔차는 여전히 확인 불가. 실패 9s vs 6s 차이(run2~4 vs 5·6)의 원인은 미확인.
- **설계 예상(최악 36s·평균 30s)은 실측이 더 짧다**(최대 14.3s, n=5): 실제 측정 주기가 11s 로 예상(5+7)보다 짧고 abort→카나리 제거가 예상 16.7s 가 아니라 아래와 같다. run5(Ready+3s)는 첫 측정이 주입 직전에 통과해 한 주기를 더 기다린 사례(감지 13.1s)로 위상상 최악에 가깝다.
- 롤백 구간: `rollback_completed` 는 스크립트 정의상 "카나리 파드 0 (Terminating 제외) + stable 3/3" 이라 abort 와 같은 시각이다. 파드 실제 소멸은 run4 에서 1s 폴링(`pods-watch-run3-4.tsv`)으로 TERM 시작 T0+약 9s → 소멸 T0+약 13.6s(약 4~5s; 이전 15.5s 와 다름 — 이전 스크립트가 Terminating 을 세었는지는 미확인). run5·6 은 이 폴링이 없다.
- **복구 스크립트 첫 실전(TS-106)**: Degraded/abort 경로 6/6 `restore_rc=0`. run2 는 106s 걸렸는데 stable 이 직전 정상 배포의 어노테이션(normal3)이라 어노테이션 제거가 **새 리비전의 정상 카나리 전체(106s)** 가 됐기 때문(결함 아님, 기대 동작). 그 뒤 stable 이 어노테이션 없는 템플릿이라 run3~6 은 2s. run2 복구 중 카탈로그 프로브 000 1건(+137.9s, 승격 구간).
- 근거: `e2-canary-delay-v2/{run1-300ms,run2-300ms,run3-450ms,run4-700ms,run5-300ms-post3s,run6-300ms-post8s,normal-deploys}`, `run*.log`, `pods-watch-run3-4.tsv`, 종료 상태 `verify-final.txt`·`smoke-final.txt`(둘 다 PASS).
- **한계**: (1) 주입이 Ready 직후라 첫 분석 측정과 겹쳤다(run2~4: AR 생성이 T0-0.4~1.0s) — 후반 위상은 run5·6 두 번뿐. (2) 지연 크기별 n=1(450·700ms)·300ms n=3. (3) **TS-105 경로(지연이 파드 기동 자체를 막아 progressDeadline 180s 로 abort)는 이번에 시험하지 않았다**(`--inject-when canary-running` 미실행). (4) 이전 값과는 주입 기준(Running vs Ready)이 달라 동일 조건 비교가 아니다 — 이전 값에서 약 51s 는 파드 기동이다. (5) 게이트웨이 프로브는 각 실행에서 주입 전 구간 이상 1건 경고가 떴으나 프로브 tsv 에는 비정상 행이 없다(부분 기록 줄 경합 추정, 미확인). (6) 사용자 체감 0 은 카나리가 트래픽 일부(1/4)만 받고 프로브가 1Hz 라서이며 부하 중 시험은 아니다.

### 7.5 부하 03 (HPA 연쇄, `STEPS=100,300,600,1000` 단계당 90s, COOL 60s, 약 7.3분)

| 서비스 | min→max | 관측 최대 파드 | desired>min 최초 시각(k6 시작 +s) |
|---|---|---|---|
| catalog-search-service | 3→8 | **5** | +157 |
| edge-gateway | 3→6 | **4** | +176 |
| inventory-lock · order-payment · queue · settlement · notification | – | 3 · 3 · 3 · 2 · 2 (**확장 없음**) | – |

- k6: 총 182,999 요청, catalog 200 81,955 · **429 73,038** · 503 0, 주문 201 8,347 · 429 8,621, 대기열 200 4,983 · 429 4,254, dropped_iterations 0. 임계값 `catalog_429 == 0`, `ord_429 == 0` **FAIL**(속도 제한이 지배), 503 임계값은 PASS.
- PDB(`pdb.tsv`, 189행): 모든 PDB 의 관측 최소 currentHealthy 가 replicas 이하로 떨어지지 않았고(catalog·gateway·inventory·order·queue 3, settlement·notification 2) disruptionsAllowed 최소값은 1 — 확장·축소 중에도 PDB 가 위반되지 않았다. ticketing 앱 파드 재시작 증가 없음. "2→4 연쇄" 는 prod 값(min 3)과 달리 **일부 서비스만 확장**됐다 — 게이트웨이 단계에서 429 로 걸러져 뒤쪽 서비스 CPU 가 70% 에 못 닿았다(`hpa.tsv`). HPA 가 뒤쪽 서비스까지 연쇄 확장되는지는 **이 실험으로 검증하지 못했다**(속도 제한을 풀지 않았다).
- 호스트 idle 최저 4.85%. 근거: `03-hpa-0.2.2/raw/` (k6.txt · summary.json · snapshots/hpa.tsv · pdb.tsv · jvm.tsv).

### 7.6 부하 04 (소크 30분, 50 RPS 혼합: 조회 85%·입장 5%·주문 10%)

- k6: 90,733 요청, catalog 200 76,500 · 429 0, 주문 201 8,982, 503 0, `http_req_failed < 1%`·catalog p99 < 500ms **PASS**(p99 8.47 ms), dropped_iterations 0, **k6_exit=0**. 사후 정합성: PAID 8,982, `oversell=0 duplicate_charge_rows=0 ledger_diff=0.00 redis_conservation_delta=0`, verify_exit=0. 호스트 idle 최저 46.7%(이번 중 유일하게 발생기 여유가 있었던 시험).
- JVM(30초 간격 `jvm.tsv`, 22개 파드, 1,824초): 힙 사용량 시작 20% 구간 대비 끝 20% 구간 — 대부분 ±10MB 이내(예: catalog 112→104, order 132→136, inventory 134→140). **notification-audit-worker 만 157→183 / 155→176 MB(+17%, +14%)** 로 증가, 최대 219MB — 30분 범위에서 누수라고 단정할 수 없고 더 긴 시험이 필요하다. GC 일시정지 합: 파드당 0.06~0.40초/1,824초. HikariCP 최대 active 2(풀 4~8), pending 0, 재시작 0.
- 근거: `04-soak-0.2.2/raw/`. 30분은 "2시간 소크" 가 아니다.

### 7.7 PDB 확인

`pdb-check.sh order-payment-service`: minAvailable 2 / healthy 3 / disruptionsAllowed 1 → Eviction #1 **201 성공**, 66ms 뒤 Eviction #2 **429 TooManyRequests "would violate the pod's disruption budget"**, 직후 disruptionsAllowed 0·currentHealthy 2. 교체 파드 Ready 후 정상 복귀(`reports/pdb-0.2.2/`). 7개 PDB 목록은 `pdb-list.txt`. (Eviction API 는 PDB 를 지키지만 Chaos Mesh `pod-kill` 은 지키지 않는다는 구분은 E1/E3/E5 에서 이미 확인.)

### 7.8 사후 상태

`final-state-0.2.2-verify.txt`: `RESULT PASS (prod)`(kafka under-replicated 0), `final-state-0.2.2-smoke.txt`: `RESULT PASS (prod)`(39 PASS). `kubectl get podchaos,networkchaos -A`: 없음. catalog Rollout Healthy. ticketing 재시작 0.

### 7.9 아직 안 한 것 / 한계

- 부하 01(읽기 스파이크) 재측정, E1(WAS kill)·E6 재실행은 이번 범위가 아니었다.
- 02 는 구성이 다른 3회(콜드/HPA 잔존/정상)라 통계적 비교가 아니다. 부하 발생기는 맥북(호스트 idle 최저 0.0~0.4%)이라 02 의 지연·429 값에 발생기 포화가 섞였을 수 있다.
- E2 는 주입 시점이 "파드 기동 직후"에 고정돼 있다(스크립트 설계). Ready 이후 주입(분석 경로만 시험)은 미실행.
- E4d I3 +346 의 원인, 02 `reconciliation` 값 고정 원인은 미규명.

## 8. 0.2.4 재측정 (2026-12-05 03:2x ~ 04:05 KST, prod, 7개 서비스 전부 0.2.4)

> 변경: inventory-lock-service `SentinelSwitchGuard`(Sentinel 전환 감지 → 옛 master `CLIENT KILL TYPE normal`) + `ExpirySweeper` 경쟁 수정 + prod `INVENTORY_WATCHDOG_ENABLED=true`(카운터 내리기만). 시작 상태: 7개 워크로드 Ready, 재시작 0, HPA 전부 min, chaos 리소스 0.

### 8.1 E4d 재측정 ×2 (재고 600 · 60 VU · Redis master pod-failure 45s, 상태 기반 트리거 `--after-orders 50`)

| | 0.2.2 (T0+5s, 2회) | **0.2.4 run1** | **0.2.4 run2** |
|---|---|---|---|
| injection validity | (시간 기반) VALID | **VALID** (k6 +3.1s, 종료 11.7s 전) | **VALID** (k6 +4.1s, 종료 11.4s 전) |
| 트리거 | +5s | 확정 주문 +63건 | 확정 주문 +94건 |
| Sentinel 승격(T0 기준, 0.3s 폴링) | +1.78~1.85s | **+2.27s** (redis-2→0) | **+2.28s** (redis-0→2) |
| `inventory_redis_master_switch_total` 증가(전환 시점 존재 파드) | – | +3 (3개 파드 각 +1) | +6 (6개 파드 각 +1) |
| 가드 로그 "Redis master switched" | – | 3줄 (T0+1.96s 18:24:35.1) | 6줄 |
| PAID / 600 | 600 · 600 | **589** | **600** |
| 초과판매 · 중복결제 · ledger diff · I4d | 0 · 0 · 0 · 0 | **0 · 0 · 0.00 · 0** | **0 · 0 · 0.00 · 0** |
| I3 잔차 | **+347 / +346** | 0 (verify 시점, hold 11 포함) → **−11 (hold 만료 후)** | **0** (만료 후에도 0) |
| Redis 잔량: 이벤트 종료 직후(T0+11.8s) → T0+77s(watchdog 30s 주기 2회 이후) | 344 / 340 | 0 → 0 | 0 → 0 |
| 클라이언트: 201 / 402 / 5xx(게이트웨이 프로브) | – | 589 / **12** / 0 | 600 / **3** / 0 |
| k6 threshold | – | 99(위반: `ord_402` 계열) | 99 |

- **가드 효과**: 0.2.2 에서 부풀어 있던 Redis 카운터(+347/+346)가 사라졌다. 이벤트 종료 시점(T0+11.8s)의 카운터가 이미 0 이었고 77초 뒤에도 0 → watchdog 이 줄일 값이 없었다(`redis-stock-samples.tsv`, 1초 표본). 즉 잔차가 "watchdog 이 나중에 보정해서" 0 이 된 것이 아니라 **보정 이전부터 0**이다. 다만 watchdog 이 켜져 있었으므로 `stock_rebuilt{mode=clamp}` 가 run1 +3 · run2 +9 증가했다 — 그것이 전환 즉시 실행(이벤트 구동)인지 30초 주기인지는 지표만으로 분리하지 못했다(**한계**). 가드 단독(watchdog off) 비교 실험은 하지 않았다.
- **새로 드러난 문제 (run1)**: verify 시점 I3 PASS 는 우연한 상쇄였다. 12건 `PAYMENT_FAILED/RESERVATION_NOT_FOUND`(전액 REFUNDED) 중 11건의 Redis 차감이 새지 않고 남아 카운터가 0 으로 닫혔고, 한편 PAID 로 팔린 11건의 hold 가 Redis 에 "진행중"으로 남아(확정 전이가 Redis 페일오버에서 유실) 식에서 상쇄됐다. 5분 뒤 `ExpirySweeper` 가 이 11건을 `already sold in PostgreSQL ... settled as CONFIRMED, seat not restored` 로 정리(로그 11줄, 11건 모두 PG `CONFIRMED`·주문 `PAID` 확인, `expiry-sweeper-logs.txt`)하자 식이 **redis(0)+PAID(589)+hold(0)=589 ≠ 600, 잔차 −11**. 방향은 "덜 팔림"(초과판매가 아님, fail-safe): PG 에 11석이 남았는데 Redis 카운터가 0 이라 매진으로 응답. 원인(11건의 reserve 가 PG 행 없이 Redis 에만 남은 경로)은 **미규명** — 백엔드 소관으로 보고.
- run2 는 같은 구성에서 PAID 600·잔차 0. 두 번의 결과가 다르므로(589/−11 vs 600/0) 0.2.4 가 I3 를 항상 0 으로 만든다고 말할 수 없다. 표본 2.
- 부하가 15초 안에 끝난다(재고가 매진되는 순간). 승격이 T0+2.3s 이고 판매의 남은 약 70~80%(run1 478→0, run2 484→0)가 승격 뒤에 일어났다.
- 부수: HPA 가 부하 종료 직후 inventory·order 를 3→6 으로 확장(k6 종료 뒤 파드 기동). run1 의 전환 지표는 확장 전 파드 3개만 +1.
- 근거: `e4-redis-kill-v4/run1/`, `run2/` (validity.txt · sentinel.tsv · redis-stock-samples.tsv · guard-logs.txt · guard-metrics-after.txt · verify.txt · verify-post-watchdog.txt · verify-post-hold-expiry.txt), `expiry-sweeper-logs.txt`, `extract-stock.py`. 보조 스크립트 `sre/scripts/e4d-redis-sampler.sh`(1초 간격 Redis `stock:*` 표본).

### 8.2 부하 02 (500 VU · 재고 1,000 · 파드 3개 시작, HPA min)

| | 0.2.2 run3 | **0.2.4** |
|---|---|---|
| 주문 지연 p95 / p99 (ms) | 2,222 / 2,640 | **2,320 / 2,872** |
| TPS (주문 창) | 48.2 | **49.4** (창 20.2s) |
| 주문 시도 / 201 / 409 soldout | 1,938 / 1,000 / 238 | 1,888 / 1,000 / 248 |
| 429 / 게이트웨이 fallback 503 | 695 / 5 | 593 / **47** |
| 초과판매 · 중복결제 · ledger diff | 0 · 0 · 0.00 | 0 · 0 · 0.00 |
| I3 / I4d / I10 | PASS / 0 / PASS | PASS / 0 / PASS (201 1,000 = PAID 1,000) |
| k6 | exit 99 | exit 99 (`ord_201`, `ord_429`, `ord_503_gw_fallback` 임계값, 기준 미완화) |
| 호스트 idle 최저 | – | 7.12% (발생기 포화 가능) |

- 정합성은 전부 PASS(사후 재검증 `verify-post.txt`: I3 PASS). 지연·TPS 는 0.2.2 와 **통계적으로 구분되지 않는다**(표본 1 대 1, p95 +4%, p99 +9%). 개선이라고 쓸 수 없다. 게이트웨이 fallback 503 은 5→47 로 늘었다(원인 미조사, 표본 1).
- `verify-post.txt` 의 I9 FAIL(DLQ +4)은 02 가 아니라 이후 실행한 `verify.sh` 의 Kafka 왕복 시험 메시지(`verify-gate1-1796409900-…`, DLQ 타임스탬프 03:45)다 — 시험 중 verify(`verify.txt`)는 I9 PASS.
- 시작 시 파드: HPA min(3·3·3·2·3·3·2) 확인 후 시작(사전 스냅샷 명령이 셸 인용 오류로 실패해 `NOTE-snapshots.txt` 에 기록, 사후 스냅샷만 있음).

### 8.3 Kafka trace 연결률 (부하 02 구간, Tempo)

| 측정 | 결과 |
|---|---|
| `{ name=~"outbox publish.*" }` trace 수 | **1,000** (스팬 3,000 = order.created·order.paid·ledger.posted ×1,000) |
| 그중 현재 order-payment ReplicaSet(`7ff4895655-*`) 파드 | 1,000 trace (스팬 2,000) |
| 게이트웨이 `POST orders` 서버 trace | 1,248 = 201 1,000 + 409 248 (429 는 게이트웨이 앞에서 차단) |
| 201 주문 trace 와 outbox 발행 trace 교집합 | **1,000 / 1,000** |
| `{ name="OutboxRelay.poll" } >> { name=~".* publish" }` | **0** — `OutboxRelay.poll` 스팬 자체가 이 구간 Tempo 에 **0건**(`tempo-poll-only.json`). 발행 스팬의 부모 id 는 trace 안에 없는 스팬을 가리킨다. 따라서 이 쿼리는 이 구성에서 계측 대상이 못 된다 |
| `check-kafka-trace-boundary.sh` (201 주문 1,000건 전수) | **CONNECTED 1,000 / 1,000** (edge-gateway·order-payment·inventory·settlement·notification 5개 서비스, 예: 48fd9754… kafka 스팬 11개) |

- 첫 패스(P2 병렬)에서 730건이 `NOT_FOUND`(Tempo trace 조회 일시 실패 — 같은 시각 `verify.sh`·`smoke.sh` 실행과 겹침, Tempo 재시작 0)로 나왔다. 같은 ID 730건을 직렬로 재조회해 전부 CONNECTED. 최초 결과는 `kafka-boundary-201.txt`, 재시도는 `kafka-boundary-201-retry.txt` 로 보존. 병렬 8 로 처음 돌린 출력은 줄이 섞여 `…-parallel8-garbled-INVALID.txt` 로 무효 표시.
- 검증 실패 주문(409)은 Kafka 발행이 없으므로 판정 대상에서 제외(201 trace 만).
- 근거: `02-after-0.2.4/run1-500vu-1000/` (tempo-*.json · trace-ids-201-orders.txt · kafka-boundary-201*.txt).

### 8.4 종료 상태 (04:0x KST)

`e4-redis-kill-v4/final-verify.txt`: `RESULT PASS (prod)`(kafka under-replicated 0), `final-smoke.txt`: `RESULT PASS (prod)`. `kubectl get podchaos,networkchaos,stresschaos -A`: No resources. ticketing 앱 파드 19개 재시작 합 0, catalog Rollout Healthy 3/3, HPA 전부 min 복귀.

### 8.5 한계

- E4d 표본 2(결과가 갈림). 가드 단독 효과 분리 불가(watchdog 켜진 상태). 부하 02 표본 1. 부하 발생기 맥북(idle 최저 7.12%).
- run1 의 −11 원인(RESERVATION_NOT_FOUND 11건) 미규명.

## 9. 0.2.5 재측정 (2026-12-05 04:3x ~ 05:0x KST, prod, 7개 서비스 전부 0.2.5)

> 변경(inventory-lock-service 만): TS-101 후속 4(`rebuild.lua` 가 PG CONFIRMED hold 를 live 에서 제외 + watchdog `raise` 모드) · TS-112(버킷 대기 경로 데드락 수정 + confirm 트랜잭션 재시도 최대 3). 시작 상태: 7개 워크로드 Ready, 재시작 0, HPA min, chaos 0.

### 9.1 E4d ×2 (재고 600 · 60 VU · Redis master pod-failure 45s, 상태 트리거 `--after-orders 50`) — 둘 다 VALID

| | 0.2.4 run1 | 0.2.4 run2 | **0.2.5 run1** | **0.2.5 run2** |
|---|---|---|---|---|
| injection validity | VALID | VALID | **VALID** (k6 +3.2s, 종료 13.2s 전) | **VALID** (k6 +3.1s, 종료 11.4s 전) |
| Sentinel 승격 (T0 기준) | +2.27s | +2.28s | **+2.19s** (redis-2→0) | **+2.12s** (redis-0→1) |
| PAID / 600 | 589 | 600 | **600** | **600** |
| 초과판매 · 중복결제 · ledger diff · I4d | 0·0·0.00·0 | 0·0·0.00·0 | **0·0·0.00·0** | **0·0·0.00·0** |
| I3 (a) 종료 직후 | PASS(hold 11 상쇄) | PASS | **FAIL +12** (redis 0 + PAID 600 + hold 12) | **FAIL +7** (0+600+hold 7) |
| I3 (b) hold 만료·sweeper 뒤(종료 +330s) | **FAIL −11** | PASS | **PASS 0** | **PASS 0** |
| I3 (c) 그 뒤 +95s(watchdog 2주기 이상) | – | – | **PASS 0** | **PASS 0** |
| 주문 402(PAYMENT_FAILED, 전액 환불) | 12 | 3 | **14** | **7** |
| 덜 팔림 (PAID < 600) | 11석 | 없음 | **없음** | **없음** |
| `stock_rebuilt{mode=raise}` 증가 | – | – | **0** | **0** |
| `stock_rebuilt{mode=clamp}` 증가 | +3 | +9 | +1 | +1 |
| `master_switch` 증가(파드별) | +1 ×3 | +1 ×6 | +1 ×3 (기존 3개 파드 각 +1; 사후 HPA 신규 3개 파드 0) | +1 ×3 |
| `inventory_confirm_deadlock_retry_total` | – | – | 시리즈 없음(0) | 시리즈 없음(0) |
| PG `deadlocks` (inventory·orders·ledger) 전→후(c) | – | – | 0→0 ×3 | 0→0 ×3 |

- **I3 (a) 의 FAIL 은 0.2.4 와 달리 "hold 가 만료 전이라 Redis 에 남은 것"이 직접 드러난 것**이다. 0.2.4 run2 의 (a) PASS 는 상쇄였을 수 있다. (a) 의 양수 잔차 = 확정 전이를 유실해 ZSET 에 남아 있는 hold 수(run1 12, run2 7; clamp 로그의 `lost-confirm holds ignored=12`, `=7` 와 일치). 5분 뒤 `ExpirySweeper` 가 각각 12·7 건을 `already sold in PostgreSQL ... settled as CONFIRMED, seat not restored` 로 정리(`inv-logs-b.txt`)하고 (b) 에서 잔차 0. 이 구간(만료 전)에 I3 를 판정 기준으로 삼으면 항상 FAIL 로 보인다 — 판정 시점 정의가 필요하다(보고 사항).
- **덜 팔림(−11)이 재현되지 않았다.** 0.2.4 run1 의 −11 조건(유실 hold 가 live 로 이중 계산돼 카운터가 0 으로 눌림)이 이번 두 회에서는 발생하지 않았다: clamp 가 로그에 `lost-confirm holds ignored=12`(run1) / `=7`(run2) 를 남기며 **유실 hold 를 target 계산에서 제외**했고(`507 -> 472 ... sold=128`, `464 -> 411 ... sold=185`), 최종 PAID 600. 단, 이는 "수정이 −11 을 없앤다" 는 증거로는 **부족**하다: 0.2.4 에서도 run2 는 −11 이 없었다(표본 2 중 1). 수정 후 2회 모두 0 이라는 사실만 확정.
- **`raise` 경로는 이번 실행에서 작동하지 않았다**(증가 0, 로그 "raised" 0줄 — 모든 `inv-logs-*.txt`). 덜 팔림이 없었으니 raise 가 필요하지 않았고, 따라서 "raise 가 PG 여유석까지 정확히 복구하는가", "복구된 좌석이 실제로 팔리는가" 는 **prod 에서 검증하지 못했다**(추가 소량 주문 시험 불필요·미수행). 참고: run1 시작 전 `raise=1` 이 이미 한 파드(…fdbjv)에 있었다(내가 만들지 않은 이전 시점 값, 이번 실행 중 증가 아님).
- **관찰(결함 후보, 확정 아님)**: 가드가 전환을 감지하는 시각이 파드마다 다르다. run1: 파드 1개 T0+2.07s(승격 +2.19s 와 사실상 동시), 나머지 2개 **T0+8.5s**(19:31:13). run2: 2개 T0+2.0~2.1s 에 감지, 1개 **T0+8.7s**(19:41:47). 감지 전에는 그 파드가 옛 master 소켓에 쓸 수 있는 구간이다(0.2.4 에서는 3개 파드가 모두 T0+1.96s 에 감지). 이번 결과는 초과판매 0 이었으나 원인(폴링 주기/연결 실패 재시도)은 미조사 — 백엔드 소관으로 보고.
- 클라이언트: 201 600 · 402 14 / 7 · 409 soldout 60 · 5xx(프로브) 0 · 게이트웨이 fallback 503 0. k6 임계값 `ord_201 rate>=500` 위반(exit 99, 기준 미완화).
- 근거: `e4-redis-kill-v5/run1/`, `run2/` (validity.txt · sentinel.tsv · redis-stock-samples.tsv · redis-stock-timeline.txt · verify-a-immediate.txt · verify-b-post-expiry.txt · verify-c-post-raise.txt · inv-metrics-{before,a,b,c}.txt · inv-logs-{a,b,c}.txt · pg-deadlocks.txt · stages.txt). 실행 래퍼 `sre/scripts/e4d-v5.sh`(e4d-run.sh + 3시점 verify + 메트릭/로그/PG deadlocks 수집).

### 9.2 부하 02 (500 VU · 재고 1,000 · HPA min 에서 시작) — 1회

| | 0.2.4 | **0.2.5** |
|---|---|---|
| 주문 지연 p95 / p99 (ms) | 2,320 / 2,872 | **2,411 / 2,853** |
| TPS (주문 창) | 49.4 (20.2s) | **48.5** (20.6s) |
| 주문 시도 / 201 / 409 soldout | 1,888 / 1,000 / 248 | 1,856 / 1,000 / 265 |
| 429 / 게이트웨이 fallback 503 | 593 / 47 | **518 / 73** |
| 초과판매 · 중복결제 · ledger diff | 0·0·0.00 | **0·0·0.00** |
| I3 / I4d / I10 | PASS / 0 / PASS | **PASS / 0 / PASS** (201 1,000 = PAID 1,000) |
| `inventory_confirm_deadlock_retry_total` | – | **시리즈 없음(증가 0)** — 6개 inventory 파드(HPA 3→6) 전부 |
| prod PG `pg_stat_database.deadlocks` inventory / orders / ledger | – | **0 / 0 / 0** (후), 전 값은 직전 E4d run2 (c) 스냅샷 0/0/0 로 대체 — 아래 한계 |
| PG/앱 "too many connections·Connection is not available" 로그 | – | 0 (PG 3 + inventory 6 + order 6 파드) |
| Hikari 재고 풀 acquire max (파드별, s) | – | 0.001 ~ 0.033 (order 풀 최대 1.19) |
| k6 | exit 99 | exit 99 (`ord_201`, `ord_429`, `ord_503_gw_fallback` 임계값, 기준 미완화) |
| 호스트 idle 최저 | 7.12% | **4.88%** (발생기 포화 가능) |
| 시작 HPA | min | min (3·3·3·2·3·3·2), 종료 직후 inventory 6 · order 6 · edge 5 |

- 정합성은 전부 PASS. 지연·TPS 는 0.2.4·0.2.2 와 구분되지 않는다(p95 +4%, p99 −1%, TPS −2%; 표본 1, 발생기 CPU 여유 최저 4.88%). **TS-112 수정이 처리량에 영향이 있다고도 없다고도 말할 수 없다.** 429/게이트웨이 fallback 의 소폭 변동(593→518, 47→73)도 표본 1 의 잡음 범위인지 판단할 근거가 없다.
- 데드락: 이번 실행에서 PG 데드락 0, 재시도 카운터 시리즈 미생성(=한 번도 재시도하지 않음). **0.2.4 에서 데드락이 있었는지는 측정한 적이 없어서(전 값 없음) TS-112 수정의 효과 대비 증거가 아니다.** 이 시험은 "수정 후 이 부하에서 데드락이 안 났다" 만 말한다.
- 근거: `02-after-0.2.5/run1-500vu-1000/` (k6.txt · summary.json · verify.txt · metrics-{before,after}.txt · inv-metrics-after.txt · pg-deadlocks.txt · hpa-before.txt · hpa-after.txt · host.tsv · pgactivity.txt · NOTE-snapshots.txt).
- **무효 표시**: 사전 스냅샷 3개(`inv-metrics-before.txt`, `pg-deadlocks.txt` 의 before, `pods-before.txt`)는 내 셸 오류(zsh 에서 bash 전용 lib.sh source)로 비었다. `NOTE-snapshots.txt` 에 대체 근거를 기록(부하 자체는 정상 실행, `metrics-before.txt` 는 정상).

### 9.3 종료 상태

`e4-redis-kill-v5/final-verify.txt`: `RESULT PASS (prod)`, `final-smoke.txt`: `RESULT PASS (prod)`. `kubectl get podchaos,networkchaos,stresschaos -A`: No resources. 부하 02 종료 약 8분 뒤 HPA 전부 min(3·3·3·2·3·3·2) 복귀(inventory 6→3, order 6→3, edge 5→3). 재시작 수는 아래 종료 확인 줄.

### 9.4 한계

- E4d 표본 2 — 둘 다 PAID 600·최종 I3 0 이지만 0.2.4 도 run2 는 같은 결과였다. raise 경로(핵심 변경)는 **발동하지 않아** prod 에서 검증하지 못함. 덜 팔림 조건을 의도적으로 만드는 방법은 이번 지침 범위 밖(서비스·인프라 수정/상태 조작 금지).
- 부하 02 표본 1, 발생기 맥북(idle 최저 4.88%). deadlocks "전" 값은 간접(직전 E4d (c) 스냅샷).
- 가드 감지 지연(T0+8.5~8.7s, 3개 중 1~2개 파드)은 관찰만, 원인 미조사.

종료 확인(05:00 KST): ticketing 앱 파드 19개 재시작 합 0, catalog Rollout Healthy. data NS 재시작은 누적값(redis-0 26 · redis-2 44 …)이며 이번 실행 중 증가는 E4d 가 pod-failure 로 불능화한 redis-2(run1, "27분 전") · redis-0(run2, "17분 전") 에서만 확인 — 주입 대상이므로 예상된 증가.
