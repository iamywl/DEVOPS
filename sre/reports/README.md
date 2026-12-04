# Phase 5 실측 결과 (축소 실행, 2026-12-04 16:36~17:06 KST)

> 모든 수치는 이 디렉토리의 원본(k6 JSON · 로그 · SQL 출력)에서 인용했다. 못 한 것은 "미실행". 합격선은 완화하지 않았고, 실패는 실패로 적는다.
> 원시 전체본은 `sre/reports/raw/`(gitignore), 이 디렉토리의 하위 폴더는 선별 복사본이다.

## 1. 결론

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
| E3 PG primary 종료 | 1Hz 쓰기 프로브, 3회, PodChaos pod-kill | MTTR_write 20.31 / 23.18 / 20.27 s (평균 21.25) | 목표 30s **충족**(CP 생존 조건) |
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
- **미실행**: 01 읽기 스파이크(캐시 적중률/p95), 03 HPA 연쇄, 04 소크, E1 파드 kill(WAS), E2 카나리 지연, E5 Kafka, E6 Redis 고립, PDB 확인, 대시보드 스크린샷(Prometheus API 결과 JSON 으로 대체: `05-gateway-burst/prom-*.json`).
- E4d 는 `pod-failure` 로 주입했으므로 `pod-kill` 기준 계획서와 다르다.
- 최종 상태: `smoke-final.txt` 38 PASS (`RESULT PASS (prod)`), `verify-final.txt` `kafka.roundtrip.order.paid` 1건 FAIL(3.4 원인), 그 외 PASS.
