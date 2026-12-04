# observability — Phase 4: 5-Pillar 관측 (2026-12-04 실측)

## 결론 (실측 먼저)

| 항목 | 결과 |
|---|---|
| platform 스택 | `monitoring`: kube-prometheus-stack 94.4.2(Prometheus·Grafana·AlertManager·KSM), Loki 7.7.0 / `observability`: Tempo 1.24.4(차트 deprecated 경고), OTel Collector 0.184.1(contrib 0.166.0), Scouter Server 2.21.3(직접 빌드 `2.21.3-3`) 전부 Running |
| Grafana datasource | Prometheus(`isDefault: true` **유일**)·Loki·Tempo + 차트가 만든 Alertmanager(false). health 3종 OK (`docs/evidence/phase4/grafana/datasources.txt`) |
| dev·prod → platform | 메트릭(Alloy → remote-write 30909), 로그(Alloy DaemonSet → Loki 30310), 트레이스(OTel javaagent → 30317), Scouter(TCP/UDP 30610), Hubble 메트릭 모두 platform 에서 조회됨. **prod 는 에이전트 적용, dev 는 메트릭·로그만**(dev-w1 CPU requests 83% → 85%) |
| 주문 1건 5-Pillar 교차 조회 | 3건 반복. **Tempo 는 "부분"(동기 구간만 한 trace, Kafka 구간은 별도 trace)**, 나머지는 연결됨/부분 — 아래 표. "100% 연결"은 **달성하지 못했다** |
| 대시보드·규칙 | 대시보드 5종(98개 쿼리 전부 실행, 빈 결과 5건은 데이터 없음 — 아래), PrometheusRule 3 그룹(recording 20 + 알림 19), `promtool` 통과, Watchdog 이 AlertManager 에 도달 |
| 회귀 | `smoke.sh prod` 38 PASS · `smoke.sh dev` 38 PASS · `netpol-verify.sh prod` 18/18 · ArgoCD `ticketing-prod`/`dev` Synced & Healthy |

## 1. 데이터 흐름

```mermaid
flowchart LR
  subgraph PROD["prod / dev 클러스터"]
    SVC["ticketing 7 서비스\nOTel javaagent + Scouter agent (prod)\nJSON 로그 trace_id"]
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
- nginx 는 `/stub_status` 가 Prometheus 형식이 아니라 **파드별 사이드카 `nginx-prometheus-exporter:1.5.1`**(`infra/k8s/components/nginx-exporter`, 새 컴포넌트)를 붙였다. Service 를 통해 긁으면 라운드로빈이라 3 파드 중 1개만 보인다.
- Kafka 는 Strimzi `metricsConfig` 가 없어(`infra/data-ha` 비소유) Alloy 내장 kafka exporter(토픽 오프셋·컨슈머 그룹)와 앱 보고 `records_lag` 를 함께 쓴다. Redis 는 Alloy redis exporter 3 인스턴스(비밀번호는 `monitoring/redis-auth-exporter` Secret, Git 없음).
- Hubble 라벨: `cilium-common.yaml` 의 `labelsContext` 로 `source/destination_namespace·workload` 추가. **적용에 `rollout restart ds/cilium` 필요**(TS-040). prod 4노드 롤링 약 50 초, 직후 스모크 PASS.
- 메모리·보존(근거): platform 워커 8 GiB ×2. Prometheus retention 3d / 6GB · limit 2Gi(설치 직후 355Mi), Loki 72h · limit 768Mi(110Mi), Tempo 24h · **limit 2Gi**(설치 직후 421Mi 였으나 WAL 완성 시 피크 약 1.2GiB 로 1Gi 에서 OOMKilled — TS-045; 이후 696→363Mi 로 하강, 11분 관측), Scouter 보존 3d · limit 640Mi(234Mi), Grafana limit 384Mi. 노드 requests: platform-w1 CPU 10→21% · 메모리 11→27%, w2 14→23% · 14→29%.

## 2. 주문 1건 5-Pillar 교차 조회 (Gate 4)

절차: `observability/scripts/trace-one-order.sh 3` — 클라이언트가 W3C `traceparent` 를 만들어 주문 요청에 실어 보내 **주문이 처음부터 알려진 trace_id** 를 갖는다(게이트웨이 OTel 에이전트가 이어받음). 응답 원문과 요약은 `docs/evidence/phase4/trace-<trace_id>/` (`summary.json`, `tempo-trace.json`, `loki-by-trace-id.json`, `prometheus-red.json`, `hubble-flows-*.json(l)`, `scouter-*.json`).

| trace_id (앞 12자) | Tempo (동기 trace) | Tempo Kafka 구간 | Loki (trace_id 로) | Prometheus RED / exemplar | Hubble | Scouter XLog |
|---|---|---|---|---|---|---|
| `890647c4706f` | **연결** 36 스팬·3 서비스 | **안 됨**(별도 trace 2개, 6+21 스팬) | **부분** 2줄·1 서비스(edge nginx 만) | RED 연결, exemplar 27건 일치 | **부분** 1,317 flow; order→inventory·→data 보임, edge→order 신규 연결 없음 | **연결** 6 XLog(edge·order·inventory) |
| `904e39b20934` | **연결** 35·3 | **안 됨**(6+22) | **부분** 5줄·2 서비스 | RED·exemplar 27 | **연결** 1,296 flow (edge→order→inventory, →data) | **연결** 6 |
| `a8d0e4fde35d` | **연결** 32·3 | **안 됨**(6+21) | **부분** 5줄·2 서비스 | RED·exemplar 22 | **연결** 1,192 flow | **연결** 6 |

판정 기준과 사실:

- **Tempo**: `trace_id` 한 개에 edge-gateway → order-payment → inventory-lock 과 Postgres/Redis 스팬이 이어진다. **Kafka 를 건넌 settlement-ledger / notification-audit 스팬은 그 trace 에 없다** — Outbox 릴레이가 `OutboxRelay.poll` 새 루트를 만들고 OTel 이 현재 컨텍스트를 헤더에 넣기 때문(envelope `traceparent` 는 DB 에 있으나 헤더로 쓰이지 않음, TS-042). 메시지 키 속성으로 **orderId 기반** 상관은 된다(`{ span.messaging.kafka.message.key = "<orderId>" }` → 릴레이 trace 2개: order-payment 릴레이는 발행 + settlement/notification 소비, ledger 릴레이는 `ledger.posted` 발행 + notification 소비). 이것은 trace 연결이 아니다.
- **Loki**: `{cluster="prod"} | trace_id="…"` 로 조회. 서비스 앱은 요청당 INFO 로그를 거의 남기지 않아(DispatcherServlet 초기화 등만) 줄 수가 작다. edge nginx 접근로그는 클라이언트 traceparent 에서 `trace_id` 를 추출해 항상 2줄(POST·GET). orderId 텍스트 검색은 2줄(edge + notification-audit). Grafana Explore 에서 Tempo trace → "Logs for this trace" 로 Loki 분할 화면 이동은 확인(`screenshots/explore-2-trace-to-logs.png`, 해당 trace 에는 order-payment 로그가 없어 "No logs found" — 이동 자체의 증빙).
- **Prometheus**: 서비스별 RED 누적값·p95 와, Tempo span-metrics 시계열의 **exemplar(traceID)가 주문의 trace_id 와 일치**(22~27건). 앱 자체 Micrometer 메트릭에는 exemplar 가 없다(Micrometer 브리지를 끄고 OTel 에이전트를 쓰므로). 신규 시계열이라 `increase()` 는 0 이 나와 누적값을 함께 기록(TS-044).
- **Hubble**: trace_id 를 모르므로 **시간창(주문 시각 −1s ~ +3s)·워크로드 기준 상관**이다. flow 링버퍼가 1분 안에 덮여 주문 전 `observe --follow` 를 띄워 수집(TS-043). **L7 flow 0** — ticketing 에 L7 정책이 없어 traceparent 헤더는 볼 수 없다.
- **Scouter**: W3C trace_id 를 저장하지 않는다. 대신 에이전트 옵션 `profile_http_header_enabled=true`, `profile_http_header_keys=traceparent` 로 **수신 요청의 traceparent 헤더가 XLog 프로파일에 기록**되어, 프로파일에서 trace_id 문자열로 XLog 를 찾는다(주문당 6 XLog: edge 2, order 2, inventory 2). Scouter 의 `gxid` 는 order↔inventory 는 이어지지만 edge↔order 는 달라(edge 가 Scouter 헤더를 전파하지 않음) trace_id 문자열이 유일한 연결 고리다. 조회는 서버 HTTP API(`/scouter/v1/xlog/{date}`, `/profile-data/{date}/{txid}`, `/dictionary`)를 `kubectl port-forward` 로 호출.

```mermaid
flowchart TB
  T["trace_id (클라이언트 traceparent)"]
  T --> TP["Tempo: 동기 trace 36 스팬 (연결)"]
  T --> LK["Loki: structured metadata trace_id (부분)"]
  T --> EX["Prometheus: spanmetrics exemplar traceID (연결)"]
  T -. "profile 의 traceparent 헤더 문자열" .-> SC["Scouter XLog (연결)"]
  O["orderId"] -. "Kafka message key" .-> KF["Tempo: 릴레이 trace (별도 trace_id)"]
  O -. "텍스트 검색" .-> LK2["Loki: notification 로그"]
  TW["시간창 + 워크로드"] -. "상관(ID 아님)" .-> HB["Hubble flows"]
```

**Figure 2** — 상관 관계도. 실선 = 같은 trace_id 로 직접 조회, 점선 = 다른 키·시간 상관.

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

- 모든 쿼리를 실제 Prometheus/Loki 에 실행(`scripts/verify-dashboards.py`, `docs/evidence/phase4/dashboards-query-check.txt`): 98개 중 빈 결과 5건 — 5xx 오류율 ×2·SLO 에러율(오류 0건), 게이트웨이 503(0건), **DNS 쿼리(`hubble_dns_*` 미생성 — DNS L7 규칙 없음)**.
- 캡처는 호스트 Chrome 헤드리스 + `playwright-core`(저장소 밖 설치 `npm i playwright-core@1.49`)로 `scripts/capture-screenshots.js` 실행. kiosk 모드·Basic 헤더라 화면에 자격증명 없음. Explore 의 Loki→Tempo 파생 필드 클릭 캡처(`explore-4`)는 클릭 selector 실패로 **미수행**(`explore-3` 에 필드 목록·로그만).
- 메트릭 이름은 서비스 `/actuator/prometheus` 와 Prometheus `label/__name__/values` 로 확인했다. 재고 `result` 라벨 의미는 `ReservationService`/`reserve.lua` 에서 확인(1 성공, 2 멱등, 0 매진, -1 미적재, -2 비활성).

## 5. 알림 흐름 · SLO 규칙 (`rules/`, `promtool` 통과: `rules/check.sh`)

```mermaid
flowchart LR
  R["Prometheus 규칙 평가 30s\nrecording 20 + 알림 19"] -->|firing| AMG["AlertManager\n수신자 null (외부 발송 없음)"]
  W["Watchdog (항상 firing)"] --> R
  D["KafkaDLQNotEmpty (실제 firing)"] --> R
```

- **recording**: `sli:http_requests/errors/error_ratio:rate{5m,30m,1h,6h}`, `sli:catalog_slow_ratio:rate*`(le=0.050331646 = 50ms 에 가장 가까운 상위 버킷), `sli:http_latency_p95/p99_seconds:rate5m`.
- **burn-rate 알림(multi-window)**: 가용성 14.4×(1h&5m, critical)·6×(6h&30m, warning), catalog 지연 6×·3×. 목표값은 모두 **"목표값(미검증)"** — catalog p95 < 50ms 는 `DEVELOPMENT_PLAN.md` §2, **가용성 99.9% 와 그 외 임계(outbox>50, lag>1000, 복제 지연>30s)는 계획서에 없는 가정치**.
- **운영 알림**: PodRestarting, PodNotReady, OutboxBacklog/PublishFailures, KafkaConsumerLagHigh, KafkaDLQNotEmpty, CNPGReplicationLagHigh, CircuitBreakerOpen, HikariPoolPending, JVMHeapAbove80Percent, ScrapeTargetDown, CollectorSilent, HubbleDropsPolicyDenied, Watchdog.
- 실증: AlertManager API 에 `Watchdog`(테스트 알림)와 `KafkaDLQNotEmpty`(prod `order.paid.dlq` 12건, dev 16건 — 메시지 타임스탬프 03:15 UTC, **이 Phase 이전부터 있던 DLQ**)가 `receivers=['null']` 로 도달(`docs/evidence/phase4/alerts/`).

## 6. 설치·운영 명령

```bash
observability/platform/install-platform.sh          # helm 설치 (platform)
kubectl --kubeconfig infra/cluster/kubeconfig/platform.yaml apply -f observability/scouter/scouter-server.yaml
observability/workload/install-workload.sh prod     # dev|prod 수집기
kubectl --kubeconfig infra/cluster/kubeconfig/prod.yaml apply -f observability/policies/
kubectl --kubeconfig infra/cluster/kubeconfig/platform.yaml apply -f observability/rules/slo.yaml -f observability/rules/alerts.yaml
kubectl --kubeconfig infra/cluster/kubeconfig/platform.yaml apply --server-side -k observability/grafana
observability/rules/check.sh                        # promtool
observability/scripts/trace-one-order.sh 3          # 5-Pillar 교차 조회 (증빙 생성)
# Grafana admin 비밀번호 (Secret 에만 존재):
kubectl --kubeconfig infra/cluster/kubeconfig/platform.yaml -n monitoring get secret grafana-admin -o jsonpath='{.data.admin-password}' | base64 -d
```

`infra/k8s`(apm-agents·nginx-exporter 컴포넌트, prod overlay)를 바꾼 뒤에는 `infra/cicd/argocd/build-snapshot.sh` → `argocd app sync ticketing-prod --prune`. 파드 템플릿이 바뀌어 catalog 는 카나리로 진행된다(TS-041).

설치 도구: `hubble` CLI 1.20.4, `prometheus`(promtool) — brew. `playwright-core` 는 저장소 밖.

## 7. 한계 (숨기지 않음)

- **Tempo OOM 사건(TS-045)**: 완료 보고 뒤 Tempo 가 OOMKilled CrashLoop 에 빠졌다(보고 시점에는 단발 `kubectl top` 만 보고 재시작·추이를 확인하지 않았다). 원인(WAL→parquet 블록 완성 시 parquet-go 버퍼 + GOMEMLIMIT 없음 + 배경 스팬 ~117 spans/s)과 조치(2Gi·GOMEMLIMIT·블록 설정·Collector filter/tail_sampling·스택 자체 알림 6종)를 적용했고 약 11분 재시작 0 을 관측했다. **그 뒤 15분 완주·수동 재시작·주문 재조회·조치 후 스팬 레이트·회귀는 클러스터 전 노드 도달 불가(15:46 KST~)로 미수행** — 위 "주문 3건" 결과는 Tempo 가 정상이던 시점의 것이다.

- **Kafka 구간 trace 단절**(TS-042), Loki 로그 줄 수 적음, Hubble L7·DNS 가시성 없음(헤더·DNS 쿼리 미관측), Hubble flow 사후 조회 불가(TS-043).
- **Scouter 는 W3C trace_id 를 저장하지 않음** — 프로파일에 기록된 헤더 문자열로만 매칭, edge↔order gxid 단절. Scouter 에이전트는 이미지에 포함된 `agent.java`(JDK 8+)를 썼다(`agent.java21plus` 는 이미지에 없음). 계측 누락 여부는 XLog 가 order/inventory/edge 에서 수집되는 것까지만 확인.
- **dev 는 에이전트 미적용**(CPU requests), staging 미배포. **Redis·Kafka 서버 자체 메트릭**은 Alloy exporter 기준(Strimzi JMX 메트릭 없음). Kafka 브로커 내부 지표 미수집.
- Tempo 차트는 deprecated(단일 바이너리 차트) 경고. Prometheus 단일 파드·영속 PVC(local-path), AlertManager 영속 없음, 외부 발송 없음.
- 카나리 게이트가 에이전트 콜드 첫 요청에 플래키(TS-041). dev-w1 에서 06:21 UTC 경 kubelet 연결 거부가 한 번 있어 metrics-server 가 노드를 못 읽고 HPA 가 `<unknown>`, ArgoCD `ticketing-dev` 가 잠시 Degraded 였다가 약 2분 내 자동 복구(원인 미확정 — dev-w1 CPU 85%·사용 1.2코어 부하와의 관련은 추정).
- 로그 수집은 ticketing/data 만(그 외 NS 제외). Loki 보존 72h.
