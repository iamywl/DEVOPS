# loadgen — 클러스터 내부 분산 k6 부하 발생기 (실행 계획)

> 상태: dev 4 파드 드라이런 후, **2026-12-05 prod 에서 01(1,000/2,000/3,500 RPS)·02(20 파드)·03(40 파드)를 실행했다 — 결과는 `sre/README.md` 12절·`sre/reports/{01-read-spike-distributed,02-after-pool15,03-hpa-distributed}`. 이후 `loadgen.sh clean --cluster prod --all` 로 NS·추가 CNP 원복.** 아래 "계획/추정" 표기는 실행 전 문서다(01 5,000 RPS 는 중단 기준에 따라 미실행). 아래 "실측" 표기는 `sre/reports/loadgen-dev-dryrun-20261205/` 의 출력에서 가져온 값이고, "설정/계획/추정" 표기는 측정이 아니다.

## 1. 왜 / 무엇

호스트 k6 1대는 소스 IP 가 하나라 게이트웨이의 **nginx `limit_req` (IP 당 100 r/s, burst 200)** 와 **SCG catalog 레이트리밋(키=IP, 500 rps / burst 1000)** 에 먼저 막힌다(01 실측: 201,750 요청 중 429 가 121,880, `sre/reports/01-read-spike-after-be-fix`). 사용자 결정에 따라 제한은 **끄지도 예외 처리하지도 않고**, 부하 생성 파드를 여러 개 띄워 소스 IP(=파드 IP)를 분산한다.

```mermaid
flowchart LR
    H["macOS 호스트\nloadgen.sh (kubectl)"] -->|"Job 생성 · 로그 수거 · 집계"| J
    subgraph NSL["NS loadgen (PSA restricted · ResourceQuota · CNP deny-all + 허용 2개)"]
      J["Indexed Job k6\nparallelism=N\n파드당 목표 = 전체/N"]
      P1["k6 파드 0\nIP a"]:::g
      P2["k6 파드 1\nIP b"]:::g
      PN["k6 파드 N-1\nIP z"]:::g
      J --- P1 & P2 & PN
    end
    subgraph NST["NS ticketing"]
      SVC["Service edge-gateway :8080 (ClusterIP)"]
      G1["edge-gateway 파드 (nginx limit_req 100r/s/IP/레플리카 + SCG 500rps/IP)"]
      SVC --> G1
    end
    P1 & P2 & PN -->|"소스 IP = 파드 IP 그대로"| SVC
    classDef g fill:#eef,stroke:#446
```

**Figure 1** — 파드마다 소스 IP 가 달라 제한이 파드별로 적용된다(검증: 아래 3절). 대상은 NodePort 가 아니라 ClusterIP `edge-gateway.ticketing.svc:8080` 이다 — NodePort 경유는 SNAT 되어 전부 노드 IP 로 보일 수 있기 때문(미검증 가정이라 ClusterIP 로 우회한 것이며, 실측으로 확인한 것은 ClusterIP 경로의 IP 보존뿐).

## 2. 파일

| 파일 | 역할 |
|---|---|
| `sre/k8s/loadgen/namespace.yaml` | NS `loadgen` (PSA restricted, `part-of=ticketing`) |
| `sre/k8s/loadgen/resourcequota.yaml` | 파드 80 · requests 5 CPU/6Gi · limits 24 CPU/20Gi 상한(안전장치) |
| `sre/k8s/loadgen/networkpolicy.yaml` | loadgen NS Ingress+Egress deny-all, k6 파드는 **kube-dns:53(UDP/TCP) 과 edge-gateway:8080 만** 송신 허용, 수신 없음 |
| `sre/k8s/loadgen/networkpolicy-edge-gateway-ingress.yaml` | **NS ticketing 에 추가되는** 수신 허용(additive): loadgen k6 → edge-gateway:8080 만. 기존 정책은 수정하지 않는다. 시험 후 삭제 |
| `sre/k8s/loadgen/entrypoint.sh` | 파드 진입점: `START_AT`(epoch) 까지 대기 → 모든 파드가 같은 시각 시작, `RUN_ID=<run>-<index>` 로 티켓·멱등키 충돌 방지, k6 exit 99(임계값 위반)는 Job 성공으로 처리 |
| `sre/scripts/loadgen.sh` | `plan` / `run` / `ips` / `clean`. Job 매니페스트 생성(서버 dry-run 후 apply), 관측 수집, 로그 수거 |
| `sre/scripts/loadgen-aggregate.py` | 파드별 `K6SUMMARY_JSON` 합산(Counter 합, 백분위는 파드별 min/median/max + 가중평균 근사), 생성기 CPU·노드별 비교 |
| `sre/scripts/collect-snapshot.sh` (수정) | `top-pods.tsv` 에 NS `loadgen` 추가 → 생성기 CPU/메모리 |
| `sre/k6/lib/summary.js` (수정) | `SUMMARY_STDOUT=1` 이면 요약 JSON 을 stdout 한 줄로 출력, meta 에 pod/ip/node 추가. 호스트 실행은 영향 없음 |
| 이미지 | `192.168.67.28:30500/loadgen/k6:1.5.0` (= `grafana/k6:1.5.0` linux/arm64 를 `crane push`; `:latest` 아님, USER 10001 로 실행, rootfs 읽기 전용, caps drop ALL) |

기존 `01-read-spike.js` / `03-hpa-cascade.js` 는 **수정 없이** 그대로 쓴다. 파드 수로 나눈 값을 환경변수(`PEAK_RPS`, `START_RPS`, `STEPS`)로 줄 뿐이다.

주의 2가지(숨기지 않는다):
- 각 파드의 k6 threshold(`http_reqs rate>=2000`, `p(95)<50`)는 **파드 단위**로 평가된다. 분산 실행에서 `rate>=2000` 은 의미가 없어 항상 FAIL(exit 99)이다 — 기준을 낮추지 않고, 판정은 **합산 RPS · 서버측 지표**로 한다. 보고서에 이렇게 적는다.
- p95/p99 는 파드끼리 합산 불가. 합산 분포의 진짜 p95 는 서비스 측 히스토그램(Prometheus)으로 본다.

## 3. dev 드라이런 실측 (4 파드, 노드 dev-w1 1대뿐이라 노드 분리는 검증 불가)

| 실행 | 파드당 목표 | 합산 요청 | 합산 RPS(전체 평균, 램프 포함) | 429 | p95 파드별 min/med/max(ms) | 생성기 CPU(파드 평균/최대, m) | 서로 다른 소스 IP |
|---|---|---|---|---|---|---|---|
| run1 `PEAK_RPS=240` | 60 (한도 아래) | 9,701 | 175.5 | **0 (0.00%)** | 6.7 / 7.2 / 8.0 | 5~9 / 13~28 | 4 |
| run2 `PEAK_RPS=1200 --allow-over` | 300 (한도 초과) | 45,701 | 825.8 | **11,529 (25.23%)** (파드별 25.16~25.29%, 4파드 균등) | 84.4 / 88.9 / 90.6 | 14~21 / 73~86 | 4 |
| run3 `03 STEPS=40,80 --stock 5000` | 10→20 | 4,258 | 51.5 | 0 | 149.9 / 153.9 / 159.6 | 4~6 / 8~11 | 4 |

- **소스 IP**: edge-gateway nginx 접근 로그의 `remote_addr` 가 4개 파드 IP 와 정확히 일치(`run1/ips-check.txt`, `run2/nginx-status-by-ip.txt`). SCG 의 Redis 레이트리밋 키도 `request_rate_limiter.{catalog.ratelimit:ip:<파드 IP>}` 로 **파드별 4개**(`run2/scg-ratelimit-keys.txt`). X-Forwarded-For 신뢰 설정(`GATEWAY_TRUST_FORWARDED_FOR`)은 건드리지 않았다 — nginx 가 XFF 를 덮어쓰므로 SCG 키도 파드 IP 가 된다.
- **제한은 파드별**: run1(파드당 60 rps)은 합 240 rps 인데도 429 0 → 단일 IP 100 r/s 제한이 합산에 걸리지 않음. run2 는 파드마다 비슷한 비율로 429 → 각 파드가 자기 몫의 제한에 걸림. (dev 게이트웨이 레플리카가 2개였고 nginx 존은 레플리카별이라, 파드 하나가 받아낼 수 있는 양은 `100 r/s × 레플리카 수` 근처다. 정확한 상한은 측정하지 않았다.)
- **생성기 비용**: 300 rps/파드에서도 CPU 최대 86m, 메모리 최대 33Mi (`top` 표본 5~6개 — 해상도 ~15s, 짧은 시험이라 표본이 적다). 그래서 기본값을 requests 50m/64Mi, limits 300m/256Mi 로 잡았다.
- run3(03 + 재고 적재)도 동작: 주문 201 389건, `verify-invariants` RESULT PASS(초과판매 0, 원장 오차 0.00).
- 시작 시각 편차: 파드 로그의 `actual_epoch` 최대-최소 = 0s(초 단위 해상도).
- 한계: dev 는 노드 1대라 "생성기를 앱 파드와 다른 노드에" 는 검증하지 못했고(`kubectl top` 노드 CPU 는 앱+생성기 합), 단일 파드 상한도 측정 안 했다.
- prod 서버 dry-run(`sre/reports/loadgen-dev-dryrun-20261205/prod-gatekeeper-dryrun.txt`): Job 이 Gatekeeper `ticketing-*` 3개 규칙을 통과(NS ticketing 로 치환해 평가), 같은 Job 의 `:latest` 변형은 거부됨. loadgen NS 자체는 Gatekeeper `match.namespaces` 대상이 아니다 — 대상으로 넣으려면 secops 쪽 constraint 수정이 필요(미수행).

## 4. prod 실행 계획 (미실행 — 사용자 승인 필요)

### 4.1 사전 조건

1. `infra-mw-engineer` 의 PG `max_connections`/풀 변경과 롤링 재시작이 끝나 `infra/data-ha/scripts/verify.sh prod`, `infra/k8s/scripts/smoke.sh prod` 가 PASS 이고, 파드 재시작이 멈춘 상태.
2. `kubectl apply -k sre/k8s/loadgen` 가 NS ticketing 에 `edge-gateway-from-loadgen` CNP 를 추가한다(prod 정책 변경 → 승인 항목). 시험 후 `loadgen.sh clean --cluster prod --all`.
3. 이미지가 레지스트리에 있음(이미 push 됨). `CONFIRM_LOAD=yes CONFIRM_PROD=yes` 둘 다 필요.
4. 맥북 절전 방지(TS-046 `host-awake.sh`). 시험 중 호스트는 `kubectl` 수집만 하므로 호스트 CPU 가 더 이상 병목이 아니다.
5. **자원 한계(설계 제약)**: prod 워커 3대가 앱·데이터·관측을 모두 갖고 있어 **노드 분리는 불가**(전용 노드 없음, edge-gateway/catalog-search 가 3 워커에 모두 분산). 생성기는 앱 파드가 없는 노드를 "선호"할 뿐이다. 따라서 생성기 CPU 는 측정 왜곡의 상한 추정치로 같이 보고한다(5.1). `--node` 로 고정할 수는 있으나 그 노드의 앱 파드와 경쟁한다.

### 4.2 파드 수 산정 (파드당 80 RPS 상한 = nginx 100 r/s 보다 낮게 둔 여유, 설정값)

| 목표 RPS | 파드 수 N | 생성기 CPU 합(추정: dev 실측 60 rps/파드 평균 5~9m, 300 rps/파드 14~21m 에서 외삽) | requests 합 |
|---|---|---|---|
| 2,000 | 25 | 추정 150~400m | 1.25 CPU / 1.6 Gi |
| 3,500 | 44 | 추정 260~700m | 2.2 CPU / 2.8 Gi |
| 5,000 | 63 | 추정 380~1,000m | 3.2 CPU / 4.0 Gi |

(추정은 측정이 아니다 — prod 실행에서 실측으로 대체한다. prod 워커 allocatable 은 6 CPU×3. 현재 w1 requests 62%라 스케줄은 되지만 여유가 크지 않다.)

### 4.3 시나리오 A — 읽기 스파이크 (01), 목표 2,000~5,000 RPS

3회로 나눠 실행한다(한 번에 5,000 으로 가면 어느 구간에서 무너졌는지 모른다). 회차 사이 **HPA 가 minReplicas 3 으로 돌아올 때까지 ≥ 6분** (scaleDown stabilization 300s)을 두고, 회차 시작 시점의 replicas 를 기록한다.

```
CONFIRM_LOAD=yes CONFIRM_PROD=yes sre/scripts/loadgen.sh run --cluster prod --test 01 --pods 25 \
  --div START_RPS=100 --div PEAK_RPS=2000 --set WARM_S=30 --set RAMP_S=60 --set HOLD_S=120 --set PRE_VUS=20 --set MAX_VUS=150
# 같은 형태로 --pods 44 / PEAK_RPS=3500,  --pods 63 / PEAK_RPS=5000
```

### 4.4 시나리오 B — HPA 연쇄 (03)

주문 TPS 는 재고 서비스 DB 풀이 지배한다(최근 prod 02 실측 `tps_window` 48.5/s, `sre/reports/02-after-0.2.5`). 03 기본 혼합(주문 10%)이면 3,200 RPS 에서 주문이 320/s 라 이를 넘어 HPA 가 아닌 DB 포화를 재게 된다 → **주문 1%, 대기열 2%** 로 두어 조회·게이트웨이·대기열 쪽 CPU 연쇄를 보고, 주문 경로는 별도(02)로 측정한다.

```
CONFIRM_LOAD=yes CONFIRM_PROD=yes sre/scripts/loadgen.sh run --cluster prod --test 03 --pods 40 --stock 100000 \
  --div STEPS=400,800,1600,2400,3200 --set STEP_S=120 --set COOL_S=300 --set MIX_ORDER_PCT=1 --set MIX_QUEUE_PCT=2 --set POOL=20 \
  --set PRE_VUS=20 --set MAX_VUS=150
```
파드당 10→80 rps(합 400→3,200), 단계 120초 = 램프 20초 + 유지 100초(HPA 지표 15s·scaleUp 30s 주기에 충분한 관측 창), 냉각 300초.
POOL=20 × 40 파드 = 티켓 800장 입장 대기(queue admission 설정값 기준 수십 초~수 분; `setupTimeout` 300s 안에 끝나지 않으면 `POOL` 을 줄인다 — 첫 실행에서 setup 시간을 기록).

### 4.5 관측 지표 (자동 수집: `snapshots/` 15초 간격 + k6 요약)

| 지표 | 출처 | 판정 |
|---|---|---|
| 서비스별 HPA current/desired/min/max, CPU% | `snapshots/hpa.tsv` (edge-gateway 3..6, queue 3..10, catalog 3..8, inventory 3..8, order-payment 3..8) | 단계별 "처음 desired > min" 시각 − 단계 시작 시각 |
| 파드/노드 CPU·메모리 | `snapshots/top-pods.tsv`, `top-nodes.tsv` (ticketing, data, **loadgen** 포함) | 서비스 CPU 가 70% 근처에서 desired 가 오르는지 |
| p95/p99 | 서버측: Prometheus `http_server_requests` 히스토그램(Grafana). 클라이언트: 파드별 p95 min/med/max(aggregate.txt) | 목표 p95 < 50ms(조회). 합산 분포 p95 는 서버측 값을 쓴다 |
| 429 / 5xx 비율 | aggregate.txt(합계·파드별), `snapshots/server-req.tsv`, `gateway-cb.tsv`(CB open · bulkhead) | 429>0 이면 어느 층인지(nginx/SCG) 접근 로그·Redis 키로 분리 |
| dropped_iterations | aggregate.txt | >0 이면 **생성기 한계** — 결과 해석 전에 먼저 본다 |
| PDB 가용성 | `snapshots/pdb.tsv`, `pods.tsv` (재시작/OOM) | disruptionsAllowed 가 0 으로 떨어지는지, 재시작 0 인지 |
| 정합성 (03 은 `--stock` 지정 시) | `verify.txt` | 초과판매 0 · 중복결제 0 · 원장 오차 0 |

### 4.6 생성기가 측정을 왜곡하는 정도를 정량화하는 방법

1. `snapshots/top-pods.tsv` 의 loadgen 행 → 파드별 평균/최대 mCPU, 합계(aggregate.json `generator_cpu`).
2. `per_node`: 노드별 "생성기 평균 mCPU 합" 대 "노드 전체 최대 mCPU·%" → 노드 CPU 중 생성기 몫.
3. 앱 파드 CPU 대비 생성기 합 비율(예: edge-gateway 파드 CPU 합 vs 생성기 합)을 보고서에 같이 적는다. 생성기가 앱 CPU 의 10% 를 넘으면 해당 결과에 "생성기 간섭" 주석.
4. 필요 시 대조 실험: 같은 목표를 `--node` 로 특정 노드에 몰아 앱 지연이 달라지는지 비교(선택).
5. `kubectl top` 은 ~15s 해상도 표본이므로 짧은 스파이크는 놓친다 — "측정 한계"로 명시.

### 4.7 중단 기준 / 안전

- `loadgen.sh clean --cluster prod` 가 Job 을 즉시 삭제(= 부하 중단). 시험 중 `kubectl -n ticketing get pods` 에서 재시작/OOM·CB open 이 연속되면 중단한다.
- ResourceQuota 가 생성기 규모(파드 80, requests 5 CPU)를 상한한다.
- 시험 직후 `verify.sh prod` · `smoke.sh prod`, 시험 후 `clean --all` 로 ticketing 의 추가 정책 제거.
