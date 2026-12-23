# observability — Phase 4: 5-Pillar 관측 (2026-12-04 실측 · 2026-12-05 정정)

> **알림은 외부로 나가지 않는다.** AlertManager 수신자는 `null` 하나뿐이라 Slack·메일·PagerDuty 발송이 없다. 규칙이 firing 되는 것과 AlertManager API 에 도달하는 것까지만 실증했다(§5). 이 한계는 §7 에도 있다.

## 결론 (실측 먼저)

| 항목 | 결과 |
|---|---|
| platform 스택 | `monitoring`: kube-prometheus-stack 94.4.2(Prometheus·Grafana·AlertManager·KSM), Loki 7.7.0 / `observability`: Tempo 1.24.4(차트 deprecated 경고), OTel Collector 0.184.1(contrib 0.166.0), Scouter Server 2.21.3(직접 빌드 `2.21.3-3`) 전부 Running |
| Grafana datasource | Prometheus(`isDefault: true` **유일**)·Loki·Tempo + 차트가 만든 Alertmanager(false). health 3종 OK (`docs/evidence/phase4/grafana/datasources.txt`) |
| dev·prod → platform | 메트릭(Alloy → remote-write 30909), 로그(Alloy DaemonSet → Loki 30310), 트레이스(OTel javaagent → 30317), Scouter(TCP/UDP 30610), Hubble 메트릭 모두 platform 에서 조회됨. **prod 는 에이전트 적용, dev 는 메트릭·로그만**(dev-w1 CPU requests 83% → 85%) |
| 주문 1건 5-Pillar 교차 조회 | 2026-12-04 초기 3건은 Kafka 구간이 별도 trace 로 끊겼다(TS-042). **0.2.3 이후 수정으로 해소**: 신규 주문 `d522c67a…` 가 edge→order→inventory→Kafka→settlement·notification 까지 **한 trace(49 스팬, 5개 서비스)**, SRE 부하 02(0.2.4) 201 주문 **1,000/1,000 CONNECTED**(첫 조회 270 + Tempo NOT_FOUND 730 을 재조회해 730 모두 CONNECTED, BROKEN 0 — §2.1). 나머지 4축은 §2.2 표 |
| 대시보드·규칙 | 대시보드 5종(**107개 쿼리 전부 실행, 빈 결과 0 · 오류 0**, 2026-12-04 19:1x UTC 재측정), PrometheusRule CR 4개 · **5 그룹 63 룰**(slo 25 = recording 20 + burn-rate 5 · ops 16 · 스택 자체 6 · 장애 공백 16), `promtool` 통과, Watchdog 이 AlertManager 에 도달 |
| 회귀 | `smoke.sh prod` 38 PASS · `smoke.sh dev` 38 PASS · `netpol-verify.sh prod` 18/18 · ArgoCD `ticketing-prod`/`dev` Synced & Healthy |

## 1. 데이터 흐름

```mermaid
flowchart LR
  subgraph PROD["prod / dev 클러스터"]
    SVC["ticketing 7 서비스\nOTel javaagent\nScouter agent (게이트웨이·카탈로그 제외)\nJSON 로그 trace_id"]
    NG["edge nginx\n+ nginx-exporter 사이드카 (prod)"]
    DATA["data NS\nCNPG :9187 · Redis · Kafka"]
    CIL["Cilium / Hubble :9965"]
    AM["Alloy metrics (Deployment)\nAlloy logs (DaemonSet, k8s API 스트리밍)"]
    SVC -->|"/actuator/prometheus"| AM
    NG --> AM
    DATA -->|"CNPG pod · redis/kafka exporter(Alloy 내장)"| AM
    CIL --> AM
  end
  subgraph PLAT["platform 클러스터 (접점 192.168.67.28)"]
    PROM[("Prometheus :30909\nremote-write receiver")]
    LOKI[("Loki :30310")]
    OTEL["OTel Collector :30317/30318"] --> TEMPO[("Tempo")]
    SCO[("Scouter Server TCP+UDP :30610")]
    TEMPO -->|"span-metrics · service-graph\n(exemplar traceID)"| PROM
    GRAF["Grafana :30300"]
    PROM --> GRAF
    LOKI --> GRAF
    TEMPO --> GRAF
    PROM --> ALERT["AlertManager (수신자 null)"]
  end
  AM -->|"remote-write, cluster 라벨"| PROM
  AM -->|"push (trace_id = structured metadata)"| LOKI
  SVC -->|"OTLP gRPC"| OTEL
  SVC -->|"UDP/TCP"| SCO
```

**Figure 1** — 크로스 클러스터 수집 경로. prod `ticketing` 의 Egress 는 `observability/policies/30-*.yaml` 이 `192.168.67.28/32` 의 30317/30318/30610 만 허용한다(Hubble 분류: `cidr:192.168.67.28/32` + `reserved:world`, FORWARDED).

### 설계 선택과 근거

- **수집기 = Grafana Alloy.** Prometheus agent 모드는 Redis/Kafka exporter 를 따로 배포해야 하고 로그 수집기도 별도다. Alloy 는 k8s 디스커버리 + 내장 `redis`/`kafka` exporter + 로그 수집을 한 바이너리로 해결한다. **Promtail 은 2026-03 EOL** 이라 선택하지 않았다.
- **로그는 hostPath/root 없이** `loki.source.kubernetes`(k8s API 스트리밍) DaemonSet 으로 수집한다(PodSecurity baseline 유지, UID 10001, readOnlyRootFilesystem). node-exporter 도 hostPath/hostNetwork 때문에 쓰지 않고 cAdvisor `id="/"` + kube-state-metrics 로 노드 사용률·requests 비율을 낸다.
- **trace_id 는 라벨이 아니라 structured metadata**(카디널리티). 라벨은 `cluster, namespace, pod, container, node, service, level`.
- nginx 는 `/stub_status` 가 Prometheus 형식이 아니라 **파드별 사이드카 `nginx-prometheus-exporter:1.5.3`** (2026-12-05 1.5.1 → 1.5.3, Go stdlib CRITICAL CVE-2025-68121 제거, TS-095)(`infra/k8s/components/nginx-exporter`, 새 컴포넌트)를 붙였다. Service 를 통해 긁으면 라운드로빈이라 3 파드 중 1개만 보인다.
- Kafka 는 Strimzi `metricsConfig` 가 없어(`infra/data-ha` 비소유) Alloy 내장 kafka exporter(토픽 오프셋·컨슈머 그룹)와 앱 보고 `records_lag` 를 함께 쓴다. Redis 는 Alloy redis exporter 3 인스턴스(비밀번호는 `monitoring/redis-auth-exporter` Secret, Git 없음).
- Hubble 라벨: `cilium-common.yaml` 의 `labelsContext` 로 `source/destination_namespace·workload` 추가. **적용에 `rollout restart ds/cilium` 필요**(TS-040). prod 4노드 롤링 약 50 초, 직후 스모크 PASS.
- 메모리·보존(근거): platform 워커 8 GiB ×2. Prometheus retention 3d / 6GB · limit 2Gi(설치 직후 355Mi), Loki 72h · limit 768Mi(110Mi), Tempo 24h · **limit 2Gi**(설치 직후 421Mi 였으나 WAL 완성 시 피크 약 1.2GiB 로 1Gi 에서 OOMKilled — TS-045; 이후 696→363Mi 로 하강, 11분 관측), Scouter 보존 3d · limit 640Mi(234Mi), Grafana limit 384Mi. 노드 requests: platform-w1 CPU 10→21% · 메모리 11→27%, w2 14→23% · 14→29%.

## 2. 주문 1건 5-Pillar 교차 조회 (Gate 4)

절차: `observability/scripts/trace-one-order.sh N` — 클라이언트가 W3C `traceparent` 를 만들어 주문 요청에 실어 보내 **주문이 처음부터 알려진 trace_id** 를 갖는다(게이트웨이 OTel 에이전트가 이어받음). 응답 원문과 요약은 `docs/evidence/phase4/trace-<trace_id>/` (`summary.json`, `tempo-trace.json`, `loki-by-trace-id.json`, `prometheus-red.json`, `hubble-flows-*.json(l)`, `scouter-*.json`).

### 2.1 Kafka 경계: 수정 전후

```mermaid
flowchart LR
  subgraph BEFORE["수정 전 (0.2.2 이하, 2026-12-04 초기 3건)"]
    B1["trace A: edge → order → inventory<br/>(32~36 스팬)"]
    B2["trace B: OutboxRelay.poll(새 루트)<br/>→ publish + consume 6~22 스팬"]
    B1 -. "끊김" .- B2
  end
  subgraph AFTER["수정 후 (0.2.3+/0.2.4)"]
    A1["edge POST orders"] --> A2["order POST /api/orders"] --> A3["INSERT outbox(traceparent 저장)"]
    A3 --> A4["outbox publish order.created / order.paid"] --> A5["order.* publish (kafka)"]
    A5 --> A6["settlement · notification process"] --> A7["outbox publish ledger.posted → notification"]
  end
  BEFORE ==>|"TS-111 : ContextStorage 래퍼 + KafkaTemplate observation 두 원인 수정"| AFTER
```

**Figure 2a** — 한 trace 가 Kafka 를 건너는 구간의 전후. 원인·재현·수정은 [TS-111](../docs/troubleshooting/README.md)(및 그 후속: 0.2.3 prod 에서 "여전히 BROKEN" 으로 본 것은 0.2.2 파드의 trace 였다), 이전 단절의 기록은 TS-042/TS-065.

| 시점 | 대상 | 결과 | 증빙 |
|---|---|---|---|
| 수정 전 | 주문 3건(`890647c4…`, `904e39b2…`, `a8d0e4fd…`) | Kafka 구간 별도 trace 2개씩 | `docs/evidence/phase4/trace-*/summary.json` |
| 수정 후, SRE 부하 02 (0.2.4, 500 VU) | 201 주문 1,000건 | **CONNECTED 1,000 · BROKEN 0** (첫 패스 270 CONNECTED + 730 NOT_FOUND → 같은 ID 재조회 730 CONNECTED, 합집합 1,000 ID) | `sre/reports/02-after-0.2.4/run1-500vu-1000/kafka-boundary-201.txt`, `…-201-retry.txt` |
| 수정 후, 신규 주문 (이번 재측정, 2026-12-04 19:1x UTC) | `d522c67a6caab4436e3d41bfa45bfa17` | CONNECTED — 5개 서비스 49 스팬, kafka 스팬 11(check 스크립트 기준; `summary.json` 은 `kafka_spans_in_trace` 7) | `docs/evidence/phase4/trace-d522c67a6caab4436e3d41bfa45bfa17/summary.json` |

NOT_FOUND 730 은 부하 직후 Tempo 조회 시점 문제로, 단절이 아니다(재조회에서 전부 존재; 정확한 내부 원인은 확인하지 않았다). 이 1,000 건은 Kafka 경계 판정(trace 단위)이며 "모든 스팬이 빠짐없이 있다"는 뜻은 아니다.

### 2.2 5축 교차 조회 결과

초기 3건(수정 전, Tempo Kafka 열은 당시 결과)과 수정 후 신규 1건:

| trace_id (앞 12자) | Tempo (동기 trace) | Tempo Kafka 구간 | Loki (trace_id 로) | Prometheus RED / exemplar | Hubble | Scouter XLog |
|---|---|---|---|---|---|---|
| `890647c4706f` | **연결** 36 스팬·3 서비스 | 수정 전: **끊김**(별도 trace 2개, 6+21) | **부분** 2줄·1 서비스(edge nginx 만) | RED 연결, exemplar 27건 일치 | **부분** 1,317 flow; order→inventory·→data 보임, edge→order 신규 연결 없음 | **연결** 6 XLog(edge·order·inventory) |
| `904e39b20934` | **연결** 35·3 | 수정 전: **끊김**(6+22) | **부분** 5줄·2 서비스 | RED·exemplar 27 | **연결** 1,296 flow (edge→order→inventory, →data) | **연결** 6 |
| `a8d0e4fde35d` | **연결** 32·3 | 수정 전: **끊김**(6+21) | **부분** 5줄·2 서비스 | RED·exemplar 22 | **연결** 1,192 flow | **연결** 6 |
| `d522c67a6caa` (수정 후) | **연결** 49 스팬·5 서비스(Kafka 구간 포함) | **연결**(같은 trace_id) | **부분** 3줄·2 서비스(edge 2, notification 1) | RED 연결, **조회 시점 exemplar 0건 → 나중 재조회 42건 일치**(아래) | **연결** 1,288 flow (edge→order:8080, order→inventory:8080, order→data:5432), L7 24 | **연결** 트레이스ID 포함 프로파일 4건(inventory·order) |

판정 기준과 사실:

- **Tempo**: 수정 후 `trace_id` 한 개에 edge-gateway → order-payment → inventory-lock → (Kafka) → settlement-ledger / notification-audit 스팬이 이어진다(Figure 2a). 수정 전에는 Outbox 릴레이가 `OutboxRelay.poll` 새 루트를 만들어 Kafka 구간이 별도 trace 였다(TS-042; 당시 임시 상관은 `{ span.messaging.kafka.message.key = "<orderId>" }` 로 orderId 기반만 가능). 판정 스크립트 `observability/scripts/check-kafka-trace-boundary.sh` 는 **판정 3종**: CONNECTED / BROKEN / **NO_PUBLISH**(2026-12-05 추가). NO_PUBLISH 는 trace 에 order-payment 의 `INSERT … outbox` 스팬도 inventory-lock 스팬도 없는 경우(4xx 거절, 멱등 재응답 replay 등 Kafka 발행 대상이 아님)로, 이전 기준은 이를 BROKEN 으로 오표시했다. **기준을 느슨하게 한 것이 아니다**: outbox INSERT 가 있는데 Kafka 스팬이 없거나, inventory 스팬만 있고 outbox INSERT 가 없으면 여전히 BROKEN 이다(§2.3).
- **Loki**: `{cluster="prod"} | trace_id="…"` 로 조회. 서비스 앱은 요청당 INFO 로그를 거의 남기지 않아(DispatcherServlet 초기화 등만) 줄 수가 작다. edge nginx 접근로그는 클라이언트 traceparent 에서 `trace_id` 를 추출해 항상 2줄(POST·GET). orderId 텍스트 검색은 2줄(edge + notification-audit). Grafana Explore 에서 Tempo trace → "Logs for this trace" 로 Loki 분할 화면 이동은 확인(`screenshots/explore-2-trace-to-logs.png`, 해당 trace 에는 order-payment 로그가 없어 "No logs found" — 이동 자체의 증빙).
- **Prometheus**: 서비스별 RED 누적값·p95 와, Tempo span-metrics 시계열(`traces_spanmetrics_latency_bucket`)의 **exemplar(traceID)가 주문의 trace_id 와 일치하는 경우**가 있다. **일치는 조건부다**: (1) 초기 3건은 22~27건 일치였으나, 신규 `d522c67a…` 는 `trace-one-order.sh` 가 주문 후 약 30초 시점에 조회했을 때 **0건**(`summary.json`)이었고, 이후 같은 trace_id 로 다시 조회하자 **55 시리즈 중 42건 일치**(`prometheus-exemplars-late.json`). span-metrics 생성 + Prometheus 수집 지연 뒤에야 나타나므로 조회 시점에 의존한다(지연 길이는 정밀 측정하지 않음). (2) exemplar 는 시리즈당 최근 값만 남아 부하가 높으면 특정 주문이 매칭되지 않을 수 있다(추정). 앱 Micrometer `http_server_requests_seconds_bucket` 에도 exemplar(`trace_id` 라벨, `traceID` 와 키 이름이 다름)가 있음을 이번에 확인했다 — 이전의 "앱 메트릭에는 exemplar 없음" 서술은 현재 맞지 않는다. 신규 시계열이라 `increase()` 는 0 이 나와 누적값을 함께 기록(TS-044).
- **Hubble**: trace_id 를 모르므로 **시간창(주문 시각 −1s ~ +3s)·워크로드 기준 상관**이다. flow 링버퍼가 1분 안에 덮여 주문 전 `observe --follow` 를 띄워 수집(TS-043). **L7 flow 0** — ticketing 에 L7 정책이 없어 traceparent 헤더는 볼 수 없다.
- **Scouter**: W3C trace_id 를 저장하지 않는다. 대신 에이전트 옵션 `profile_http_header_enabled=true`, `profile_http_header_keys=traceparent` 로 **수신 요청의 traceparent 헤더가 XLog 프로파일에 기록**되어, 프로파일에서 trace_id 문자열로 XLog 를 찾는다(주문당 6 XLog: edge 2, order 2, inventory 2). Scouter 의 `gxid` 는 order↔inventory 는 이어지지만 edge↔order 는 달라(edge 가 Scouter 헤더를 전파하지 않음) trace_id 문자열이 유일한 연결 고리다. 조회는 서버 HTTP API(`/scouter/v1/xlog/{date}`, `/profile-data/{date}/{txid}`, `/dictionary`)를 `kubectl port-forward` 로 호출.

```mermaid
flowchart TB
  T["trace_id (클라이언트 traceparent)"]
  T --> TP["Tempo: Kafka 구간까지 한 trace (49 스팬, 연결)"]
  T --> LK["Loki: structured metadata trace_id (부분)"]
  T --> EX["Prometheus: spanmetrics exemplar traceID (연결)"]
  T -. "profile 의 traceparent 헤더 문자열" .-> SC["Scouter XLog (연결)"]
  O["orderId"] -. "(수정 전 임시 상관) Kafka message key" .-> KF["Tempo: 수정 전 별도 릴레이 trace"]
  O -. "텍스트 검색" .-> LK2["Loki: notification 로그"]
  TW["시간창 + 워크로드"] -. "상관(ID 아님)" .-> HB["Hubble flows"]
```

**Figure 2** — 상관 관계도(수정 후). 실선 = 같은 trace_id 로 직접 조회, 점선 = 다른 키·시간 상관.

### 2.3 Kafka 경계 판정 스크립트 검증 (2026-12-04 재측정)

```text
$ check-kafka-trace-boundary.sh 452cfc6cdab409d901de4eb12bb94343     # 422 거절 주문
452cfc6c…  NO_PUBLISH services= {'edge-gateway': 2, 'order-payment-service': 3} kafka_spans= 0 outbox_insert= False inventory_span= False   rc=0
$ check-kafka-trace-boundary.sh 48fd9754f447c5b406483fd5a763f836     # SRE 부하 trace
48fd9754…  CONNECTED (5 services) kafka_spans= 11 outbox_insert= True inventory_span= True   rc=0
$ check-kafka-trace-boundary.sh d522c67a6caab4436e3d41bfa45bfa17     # 신규 주문
d522c67a…  CONNECTED (5 services, 49 spans) kafka_spans= 11 outbox_insert= True inventory_span= True   rc=0
가짜 trace(로컬 http 서버, 클러스터 아님): outbox INSERT 있고 kafka 없음 → BROKEN rc=1 · inventory 만 있고 outbox INSERT 없음 → BROKEN rc=1 · 둘 다 없음 → NO_PUBLISH rc=0
```

## 3. 에이전트 적용 전후 (prod, `kubectl top`/로그 실측)

| 서비스 | 메모리 전 → 후 (Mi, 파드 1개 기준) | 기동 `Started … in` 전 → 후 |
|---|---|---|
| edge-gateway | 298–309 → 355–415 | 4.996 s → 8.234 s |
| queue-service | 254–305 → 369–379 | 3.947 → 6.84 |
| inventory-lock | 337–354 → 456–459 | 6.521 → 9.683 |
| order-payment | 253–261 → 350–382 | 4.951 → 8.28 |
| settlement-ledger | 265–272 → 387–391 | 4.945 → 8.558 |
| notification-audit | 253–264 → 350–377 | 4.902 → 8.105 |
| catalog | 256–285 → (카나리 통과 후 재측정 안 함) | 4.682 → (미측정) |

- 증가량 약 +100~+130 Mi, 기동 +3~+4 s. limits(768Mi~1Gi) 대비 최대 459Mi, **재시작·OOM 0건**. startupProbe 여유(5s×36=180s)는 충분. overlay 의 메모리 값은 **조정하지 않았다**.
- prod 워커 requests(전 → 후): w1 CPU 58→65% · 메모리 62→68%, w2 52→47% · 60→57%, w3 55→56% · 63→63% (모두 < 80%). dev-w1 은 CPU 83→85%(이미 80% 초과 상태에서 수집기 추가 +85m, 에이전트는 미적용).
- 증빙: `docs/evidence/phase4/agents/prod-{before,after}.txt`, `install/*-{before,after}.txt`.

## 4. 대시보드 (프로비저닝: `grafana/`, ConfigMap 라벨 `grafana_dashboard=1`)

| uid | 내용 | 캡처 |
|---|---|---|
| `tk-red` | 서비스 RED(요청률·5xx·p50/p95/p99·exemplar·서비스 그래프·SLO·WARN/ERROR 로그) | `screenshots/dashboard-1-red.png` |
| `tk-jvm` | 힙·GC·스레드·CPU·컨테이너 메모리 vs limit·HikariCP | `dashboard-2-jvm.png` |
| `tk-business` | 대기열·재고 결과·주문·Outbox·Kafka lag/DLQ·**서킷브레이커 state/not_permitted(G1)**·nginx·Redis·PostgreSQL | `dashboard-3-business.png` |
| `tk-cluster` | 노드 CPU/메모리·**requests/allocatable(80% 규칙)**·limits 오버커밋·파드·HPA | `dashboard-4-cluster.png` |
| `tk-network` | Hubble flows·drops(reason/workload)·TCP/RST·ICMP·DNS·HTTP(L7) | `dashboard-5-network.png` |

- 모든 쿼리를 실제 Prometheus/Loki 에 실행(`python3 -I scripts/verify-dashboards.py prod`, `docs/evidence/phase4/dashboards-query-check.txt`, 2026-12-04 19:1x UTC 재생성): **`queries=107 empty=0 error=0`**. 초기 측정(98개 중 빈 결과 5건: 5xx 오류율 ×2·SLO 에러율·게이트웨이 503·DNS `hubble_dns_*`) 이후 쿼리가 늘고, 부하·오류가 발생했으며, DNS 가시성 정책(`policies/32-ticketing-dns-visibility.yaml`)이 적용돼 현재는 빈 결과가 없다(각 항목이 바뀐 시점은 개별 확인하지 않음). "빈 결과 0" 은 시리즈가 존재한다는 뜻이며 값이 의미 있다는 보장은 아니다.
- 캡처는 호스트 Chrome 헤드리스 + `playwright-core`(저장소 밖 설치 `npm i playwright-core@1.49`)로 `scripts/capture-screenshots.js` 실행. kiosk 모드·Basic 헤더라 화면에 자격증명 없음. Explore 의 Loki→Tempo 파생 필드 클릭 캡처(`explore-4`)는 클릭 selector 실패로 **미수행**(`explore-3` 에 필드 목록·로그만).
- 메트릭 이름은 서비스 `/actuator/prometheus` 와 Prometheus `label/__name__/values` 로 확인했다. 재고 `result` 라벨 의미는 `ReservationService`/`reserve.lua` 에서 확인(1 성공, 2 멱등, 0 매진, -1 미적재, -2 비활성).

## 5. 알림 흐름 · SLO 규칙 (`rules/`, `promtool` 통과: `rules/check.sh`)

```mermaid
flowchart LR
  R["Prometheus 규칙 평가 30s\n5 그룹 63 룰 (recording 20 + 알림 43)"] -->|firing| AMG["AlertManager\n수신자 null (외부 발송 없음)"]
  W["Watchdog (항상 firing)"] --> R
  D["KafkaDLQNotEmpty (실제 firing)"] --> R
```

- 규칙 수는 `observability/rules/check.sh`(promtool): slo 25 + alerts 16 + platform-stack 6 + incident-gap 14 = 61 이었고, 2026-12-23 에 incident-gap 을 고쳐 16, 합계 **63** 을 적용했다(TS-145, 평가 오류 0). 아래 그룹별 수는 61개일 때의 값이다. 클러스터 `PrometheusRule` 4개 CR, Prometheus `/api/v1/rules` 5 그룹(`slo.sli.recording` 20, `slo.burnrate.alerts` 5, `ops.alerts` 16, `observability.stack` 6, `incident.gap` 14)과 일치.
- **recording**: `sli:http_requests/errors/error_ratio:rate{5m,30m,1h,6h}`, `sli:catalog_slow_ratio:rate*`(le=0.050331646 = 50ms 에 가장 가까운 상위 버킷), `sli:http_latency_p95/p99_seconds:rate5m`.
- **burn-rate 알림(multi-window)**: 가용성 14.4×(1h&5m, critical)·6×(6h&30m, warning), catalog 지연 6×·3×. 목표값은 모두 **"목표값(미검증)"** — catalog p95 < 50ms 는 `DEVELOPMENT_PLAN.md` §2, **가용성 99.9% 와 그 외 임계(outbox>50, lag>1000, 복제 지연>30s)는 계획서에 없는 가정치**.
- **운영 알림**: PodRestarting, PodNotReady, OutboxBacklog/PublishFailures, KafkaConsumerLagHigh, KafkaDLQNotEmpty, CNPGReplicationLagHigh, CircuitBreakerOpen, HikariPoolPending, JVMHeapAbove80Percent, ScrapeTargetDown, CollectorSilent, HubbleDropsPolicyDenied, Watchdog.
- 실증: AlertManager API 에 `Watchdog`(테스트 알림)와 `KafkaDLQNotEmpty`(prod `order.paid.dlq` 12건, dev 16건 — 메시지 타임스탬프 03:15 UTC, **이 Phase 이전부터 있던 DLQ**)가 `receivers=['null']` 로 도달(`docs/evidence/phase4/alerts/`; 모든 Phase 4 증빙은 `docs/evidence/phase4/` 아래 — Tempo 는 `tempo/`·`tempo-oom/`).

## 6. 설치·운영 명령

```bash
observability/platform/install-platform.sh          # helm 설치 (platform)
kubectl --kubeconfig infra/cluster/kubeconfig/platform.yaml apply -f observability/scouter/scouter-server.yaml
observability/workload/install-workload.sh prod     # dev|prod 수집기
kubectl --kubeconfig infra/cluster/kubeconfig/prod.yaml apply -f observability/policies/
kubectl --kubeconfig infra/cluster/kubeconfig/platform.yaml apply -f observability/rules/slo.yaml -f observability/rules/alerts.yaml -f observability/rules/platform-stack-alerts.yaml -f observability/rules/incident-gap-alerts.yaml
kubectl --kubeconfig infra/cluster/kubeconfig/platform.yaml apply --server-side -k observability/grafana
observability/rules/check.sh                        # promtool: 문법 + tests/ 의 발화 시험
observability/scripts/trace-one-order.sh 3          # 5-Pillar 교차 조회 (증빙 생성)
# Grafana admin 비밀번호 (Secret 에만 존재):
kubectl --kubeconfig infra/cluster/kubeconfig/platform.yaml -n monitoring get secret grafana-admin -o jsonpath='{.data.admin-password}' | base64 -d
```

`infra/k8s`(apm-agents·nginx-exporter 컴포넌트, prod overlay)를 바꾼 뒤에는 `infra/cicd/argocd/build-snapshot.sh` → `argocd app sync ticketing-prod --prune`. 파드 템플릿이 바뀌어 catalog 는 카나리로 진행된다(TS-041).

설치 도구: `hubble` CLI 1.20.4, `prometheus`(promtool) — brew. `playwright-core` 는 저장소 밖.

## 7. 한계 (숨기지 않음)

- **Tempo OOM 사건(TS-045)과 후속 검증(2026-12-04)**: 1Gi 에서 OOMKilled CrashLoop → limit 2Gi·GOMEMLIMIT 등 조치. 정지 사고(15:46 KST~)로 미수행이던 후속을 이후 수행했다.

```mermaid
flowchart LR
  A["15분 부하 중 관측<br/>31샘플 · max 940Mi / 2Gi(46%)<br/>restart 0 · OOM 0"] --> B["delete pod tempo-0<br/>Ready +73s · 새 파드→Ready 42s"]
  B --> C["이전 trace 3건 조회 HTTP 200<br/>(PVC 보존)"]
  C --> D["ingest 재개: 재시작 후 3분간 신규 trace 14건 (메인 세션 확인)<br/>+ 신규 주문 d522c67a… 저장·조회됨 (이번 재측정)"]
```

  증빙: `docs/evidence/phase4/tempo/tempo-memory-under-load-15min.{csv,summary.txt}`, `tempo-delete-pod-retest.{log,startup.log,summary.txt}`. `tempo-oom/15-OUTAGE-NOTE.txt` 의 "전 노드 도달 불가" 는 그 시각의 사고 기록이고 이후 복구됐다. 재측정 시점 `tempo-0` restart 0, 메모리 518Mi. **한계**: 15분 관측 중 부하가 약했다 — 같은 시간대 edge-gateway 최대 **57.7 req/s**(min 0.7, sre-chaos 측정과 겹쳐 가변) — 이므로 TS-045 의 OOM 조건(트레이스 폭주)을 재현한 것이 아니다. 940Mi→213Mi 급락 원인은 확인하지 못했다. delete-pod 시험 로그 자체에는 "Ready 이후 신규 trace 0건(무트래픽)" 이 적혀 있고, ingest 재개는 메인 세션의 별도 관측(3분간 14건)과 이번 신규 주문 trace 로 확인했다.

- Kafka 구간 trace 단절(TS-042)은 **해소**(Figure 2a). 남은 한계: Loki 로그 줄 수 적음, Hubble L7 헤더 미관측(DNS 가시성은 이후 추가), Hubble flow 사후 조회 불가(TS-043).
- **Scouter 는 W3C trace_id 를 저장하지 않음** — 프로파일에 기록된 헤더 문자열로만 매칭, edge↔order gxid 단절. Scouter 에이전트는 이미지에 포함된 `agent.java`(JDK 8+)를 썼다(`agent.java21plus` 는 이미지에 없음). 계측 누락 여부는 XLog 가 order/inventory/edge 에서 수집되는 것까지만 확인.
- **dev 는 에이전트 미적용**(CPU requests), staging 미배포. **Redis·Kafka 서버 자체 메트릭**은 Alloy exporter 기준(Strimzi JMX 메트릭 없음). Kafka 브로커 내부 지표 미수집.
- Tempo 차트는 deprecated(단일 바이너리 차트) 경고. Prometheus 단일 파드·영속 PVC(local-path), AlertManager 영속 없음, 외부 발송 없음.
- 카나리 게이트가 에이전트 콜드 첫 요청에 플래키(TS-041). dev-w1 에서 06:21 UTC 경 kubelet 연결 거부가 한 번 있어 metrics-server 가 노드를 못 읽고 HPA 가 `<unknown>`, ArgoCD `ticketing-dev` 가 잠시 Degraded 였다가 약 2분 내 자동 복구(원인 미확정 — dev-w1 CPU 85%·사용 1.2코어 부하와의 관련은 추정).
- 로그 수집은 ticketing/data 만(그 외 NS 제외). Loki 보존 72h.

## 개발 단계 추가분 (2026-12-04, TS-080~083)

```mermaid
flowchart LR
  A["rules/incident-gap-alerts.yaml<br/>16개 규칙 (TS-081·139·141·145)"] --> P[(Prometheus)] --> AM[AlertManager]
  B["policies/32-ticketing-dns-visibility.yaml"] --> H["hubble_dns_queries_total (TS-082)"]
  C["scripts/check-kafka-trace-boundary.sh"] --> T[(Tempo)]
  D["docs/evidence/phase4/tempo/<br/>memory-15min · delete-pod-retest"] --> E["Tempo 안정성 (TS-080)"]
```

- Kafka 경계 trace 재확인(TS-042/065 → 수정 TS-111): `GRAFANA_PW=... observability/scripts/check-kafka-trace-boundary.sh [trace_id]` — 2026-12-04 19:1x UTC 신규 주문 `d522c67a6caab4436e3d41bfa45bfa17` **CONNECTED**(5개 서비스 49 스팬), 부하 trace `48fd9754…` CONNECTED, 422 거절 `452cfc6c…` **NO_PUBLISH**. 판정 3종과 기준 변경은 §2.2·§2.3 및 스크립트 머리 주석.
- `rules/check.sh` 는 이제 4개 규칙 파일을 모두 `promtool` 로 검사한다.
