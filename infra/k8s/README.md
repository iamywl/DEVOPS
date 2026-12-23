# infra/k8s — 애플리케이션 Kustomize 매니페스트

`ticketing` 네임스페이스의 7개 MSA를 base + overlay(dev/staging/prod)로 배포합니다. 서비스명/포트/시크릿 이름은 `docs/platform-contract.md`를 따릅니다.
`ticketing` Namespace와 모든 Secret(`pg-*-app`, `redis-auth`, `queue-admission-hmac`)은 `infra/data-ha`가 생성하며, `edge-gateway-tls`만 `scripts/create-edge-tls.sh`로 생성합니다.

## 서비스 토폴로지

```mermaid
flowchart LR
    C([Client]) -->|8443 TLS / 8080| LB[Service LB edge-gateway]
    subgraph POD["Pod edge-gateway"]
        N[nginx :8443/:8080\n:8082 stub_status] -->|127.0.0.1:8081| SCG[SCG :8081\nactuator :9090]
    end
    LB --> N
    SCG --> Q[queue-service]
    SCG --> CAT[catalog-search-service]
    SCG --> ORD[order-payment-service]
    SCG --> LED[settlement-ledger-service]
    ORD -->|HTTP /internal| INV[inventory-lock-service]
    subgraph DATA["namespace data"]
        PGRW[(pg-main-rw)]
        PGRO[(pg-main-ro)]
        RS[(redis-sentinel :26379)]
        K{{kafka-main :9092}}
    end
    Q --> RS
    CAT --> RS
    CAT --> PGRO
    INV --> RS
    INV --> PGRW
    ORD --> PGRW
    LED --> PGRO
    ORD -. outbox .-> K
    INV -. events .-> K
    LED -. events .-> K
    K -.-> NOT[notification-audit-worker]
    NOT --> PGRW
    SCG --> RS
```

## 디렉토리

```
infra/k8s/
├── base/<service>/        serviceaccount, deployment, service, hpa, pdb (+ edge-gateway nginx.conf)
├── base/kustomization.yaml namespace=ticketing, ConfigMap app-jvm (JVM 플래그)
├── components/apm-agents/  (옵션) OTel + Scouter 에이전트 활성화
├── overlays/{dev,staging,prod}
└── scripts/create-edge-tls.sh
```

## Overlay 차이

| 항목 | base | dev | staging | prod |
|---|---|---|---|---|
| replicas | 2 | 1 | 2 | edge/queue/catalog/inventory/order = 3, ledger/notification = 2 |
| HPA min / max | 2 / 서비스별 | 1 / 2 | 2 / 서비스별 | 주문·재고 6 / 8, 게이트웨이·카탈로그 4 / 8, 대기열 3 / 10, 알림 2 / 4, 정산 2 / 3 |
| PDB minAvailable | 1 | 0 (단일 replica 드레인 허용) | 1 | 3 replica 서비스 2, 그 외 1 |
| topologySpread + podAntiAffinity | 없음 | 없음 | 없음 | hostname 기준 spread(ScheduleAnyway) + preferred anti-affinity |
| `JVM_BASE_OPTS` | `MaxRAMPercentage=75 G1GC` | `70`, `TieredStopAtLevel=1` | base | 기본 75. 게이트웨이 55(TS-124), 감사·정산 50(TS-148). + `ExitOnOutOfMemoryError`, `HeapDumpOnOutOfMemoryError` |
| 이미지 | `registry.local:5000/ticketing/<svc>` (자리표시자) | `images:` 로 `192.168.67.28:30500/ticketing/<svc>:<태그>` 고정. 지금은 주문 0.2.15 · 재고 0.2.14 · 게이트웨이 0.2.13 · 나머지 0.2.11 | 동일 | 동일 |

리소스(prod, JVM 서비스): requests 200~500m CPU / 384~768Mi, limits 1 CPU(게이트웨이 2) / 768Mi~1Gi. 파드를 켜면 HPA 가 최소값까지 바로 늘린다.

## 보안/운영 기본값

- Pod/컨테이너: `runAsNonRoot`, UID/GID 10001, `readOnlyRootFilesystem`, `drop: [ALL]`, seccomp `RuntimeDefault`, `/tmp` emptyDir, SA 토큰 자동 마운트 off.
- 프로브: 모든 컨테이너에 startup/liveness/readiness (`:8081/actuator/health/{liveness,readiness}`, edge SCG는 `:9090`, nginx는 `:8082/healthz`).
- Prometheus 스크레이프 어노테이션: 서비스 `:8081`, edge `:9090` `/actuator/prometheus`.
- `edge-gateway-mgmt` (ClusterIP): SCG actuator 9090 / nginx `stub_status` 8082 — NodePort 로 노출하지 않음 (edge 외부 접점은 `edge-gateway` Service 의 NodePort 30843/30880).
- JVM 옵션: Deployment에서 `JAVA_TOOL_OPTIONS = $(JVM_BASE_OPTS) $(JVM_AGENT_OPTS) -Dobj_name=$(OBJ_NAME)` 로 조합. ConfigMap `app-jvm`은 해시 접미사가 붙어 변경 시 롤링 재시작됩니다.

## 사용법

```bash
# 렌더링 검증
kubectl kustomize infra/k8s/overlays/prod

# edge TLS 시크릿(자체서명 CA, 멱등; FORCE=1 로 교체) 생성 후 배포
export KUBECONFIG=infra/cluster/kubeconfig/dev.yaml
infra/k8s/scripts/create-edge-tls.sh
kubectl apply -k infra/k8s/overlays/dev
```

APM 에이전트(Phase 4): prod overlay 가 `components/apm-agents` 를 포함한다. OTLP `http://192.168.67.28:30317`, Scouter `192.168.67.28:30610`(TCP/UDP 동일 NodePort, `net_collector_udp_port`/`net_collector_tcp_port`), `MANAGEMENT_TRACING_ENABLED=false`, `OTEL_RESOURCE_ATTRIBUTES` 에 `k8s.cluster.name`/`deployment.environment`(overlay 의 `CLUSTER_NAME`). dev 는 CPU requests 때문에 미적용. `components/nginx-exporter` 는 edge-gateway 에 nginx-prometheus-exporter 사이드카를 추가한다. 상세·실측: [`../../observability/README.md`](../../observability/README.md).

## 배포 · 검증 (Phase 2, 2026-12-04 실측)

```mermaid
flowchart LR
    B["services/ 빌드\n(./gradlew build integrationTest)"] --> D["docker build\n192.168.67.28:30500/ticketing/svc:0.1.3"]
    D --> P["infra/cicd/push-images.sh\n(docker save + crane push --insecure)"]
    P --> R[("platform registry\nNodePort 30500")]
    T["scripts/create-edge-tls.sh"] --> A["kubectl apply -k overlays/dev|prod"]
    R --> A
    A --> S["scripts/smoke.sh dev|prod\nNodePort 30843/30880 로 E2E"]
```

```bash
# 1) 이미지 (이미 빌드된 로컬 이미지를 올린다. BUILD=1 이면 빌드도 수행, crane 없으면 AUTO_INSTALL=1 로 go install)
infra/cicd/push-images.sh <버전> <서비스>       # 버전은 overlay 의 newTag 와 같게
# 2) 배포
export KUBECONFIG=infra/cluster/kubeconfig/dev.yaml     # prod 도 동일 절차
infra/k8s/scripts/create-edge-tls.sh && kubectl apply -k infra/k8s/overlays/dev
# 3) E2E 스모크 (PASS/FAIL 라인 출력, FAIL 이 있으면 exit 1)
infra/k8s/scripts/smoke.sh dev
```

`smoke.sh` 단계: 7 Deployment Ready → 카탈로그 조회(Redis 키 삭제 후 **miss → 키 생성 → hit**, 파드 `/actuator/prometheus` 의 `catalog_cache_total{result}` 증가로 확인) → 내부 재고 API 가 게이트웨이로 노출되지 않음(404) 확인 후 `kubectl port-forward` 로 재고 적재 → 대기열 입장·토큰 발급 → 토큰 없음/위조 403 → 주문 201 → 같은 키 재전송 시 `Idempotent-Replay: true` → 같은 키 다른 본문 422 → `GET /api/orders/{id}` → **Outbox `sent_at` 채움(2/2) · 원장 `journal_entry` · 대사 API(`consistent: true`) · `audit_log`** → Kafka 컨슈머 그룹 lag 0. 재고는 매번 100 으로 리셋하고 userId/키는 실행마다 새로 만든다(재실행 가능).

### 실측 결과 (2026-12-04, 앱 0.1.3)

최근 점검(2026-12-23)은 dev·prod 각 40 PASS 다([원본](../../docs/evidence/gate5-20261223-pm/)).

| 항목 | dev | prod |
|---|---|---|
| Deployment Ready | 7/7 (replicas 1) | 7/7 (3·3·3·3·3·2·2 = 19 파드) |
| 스모크 (0.1.3) | 5/5 PASS | 3/3 PASS |
| 파드 분산 | 워커 1대 | 3 replica 서비스는 워커 3대에 1개씩, 2 replica 서비스(ledger/notification)는 서로 다른 워커 2대 |
| HPA | 7개 모두 `cpu: x%/70%` 로 metrics 읽음 (min 1 / max 2) | 7개 모두 metrics 읽음 (min 3·3·3·2·3·3·2 / max 8·6·8·4·8·10·3; 순서 catalog·edge·inventory·notification·order·queue·ledger) |
| PDB | minAvailable 0 | 3 replica 서비스 2, ledger/notification 1 — ALLOWED DISRUPTIONS 모두 1 |
| 노드 requests / Allocatable | dev-w1: `docs/evidence/phase2/deploy/dev-state-top.txt` | w1 CPU 56% · 메모리 60%, w2 51% · 59%, w3 51% · 58% (모두 < 80%) |
| 노드 사용량 (`kubectl top`) | — | w1 5% CPU · 30% 메모리, w2 17% · 33%, w3 5% · 28% |
| 파드 메모리 사용 (JVM 7종) | 약 200~320Mi | 약 220~325Mi (requests 384~512Mi, limits 768Mi~1Gi) |

- 노드 requests 에는 `data` 계층(PG·Redis·Kafka)이 포함된다. **limits 합계는 Allocatable 의 107~113%** 로 오버커밋이다(requests 기준 80% 규칙은 지켰다). 동시에 모든 파드가 limit 까지 쓰면 OOM 이 날 수 있으므로 Phase 5 부하 시험에서 `kubectl top` 으로 재확인한다.
- 증빙: `docs/evidence/phase2/deploy/` — `prod-state.txt`, `prod-top.txt`, `prod-node-requests.txt`, `smoke-*.log`.
- 이미지 자리표시자 `registry.local:5000/ticketing/<svc>` 는 `base/` 의 `images:` 치환용 이름일 뿐 실체가 없다(overlay 가 `192.168.67.28:30500` 으로 바꾼다).


## prod 카나리 (Argo Rollouts) — `components/rollouts-canary`

prod overlay 만 `components/rollouts-canary` 를 포함한다. `catalog-search-service` 는 `Rollout`(`workloadRef` → 같은 이름의 Deployment 템플릿)이 파드를 만들고, Deployment 는 `replicas: 0` 으로 템플릿 원천 역할만 한다. HPA 의 대상은 Rollout. dev/staging 은 영향 없음. 전제: `argo-rollouts` 컨트롤러·CRD 가 먼저 설치되어 있어야 한다. 전환 절차·실측·한계는 [`../cicd/README.md`](../cicd/README.md). `scripts/smoke.sh` 는 Rollout 이 있으면 Rollout 의 Healthy/availableReplicas 로 Ready 를 판정한다.
