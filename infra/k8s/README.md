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
| HPA min / max | 2 / 서비스별 | 1 / 2 | 2 / 서비스별 | replicas와 동일 min / 서비스별 max |
| PDB minAvailable | 1 | 0 (단일 replica 드레인 허용) | 1 | 3 replica 서비스 2, 그 외 1 |
| topologySpread + podAntiAffinity | 없음 | 없음 | 없음 | hostname 기준 spread(ScheduleAnyway) + preferred anti-affinity |
| `JVM_BASE_OPTS` | `MaxRAMPercentage=75 G1GC` | `70`, `TieredStopAtLevel=1` | base | + `ExitOnOutOfMemoryError`, `HeapDumpOnOutOfMemoryError` |
| 이미지 | `registry.local:5000/ticketing/<svc>` | `images:` 로 `0.1.0` 고정 (Harbor 전환 시 `newName` 변경) | 동일 | 동일 |

HPA max: queue 10, catalog/inventory/order 8, edge 6, notification 4, ledger 3. 리소스(JVM 서비스): requests 200-250m CPU / 384-512Mi, limits 1 CPU / 768Mi-1Gi.

## 보안/운영 기본값

- Pod/컨테이너: `runAsNonRoot`, UID/GID 10001, `readOnlyRootFilesystem`, `drop: [ALL]`, seccomp `RuntimeDefault`, `/tmp` emptyDir, SA 토큰 자동 마운트 off.
- 프로브: 모든 컨테이너에 startup/liveness/readiness (`:8081/actuator/health/{liveness,readiness}`, edge SCG는 `:9090`, nginx는 `:8082/healthz`).
- Prometheus 스크레이프 어노테이션: 서비스 `:8081`, edge `:9090` `/actuator/prometheus`.
- `edge-gateway-mgmt` (ClusterIP): SCG actuator 9090 / nginx `stub_status` 8082 — LoadBalancer로는 노출하지 않음.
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

APM 에이전트: 이미지에 에이전트 jar가 포함된 뒤 overlay의 `#components:` 주석을 해제합니다. OTLP `http://otel-collector.observability.svc:4317`, Scouter `scouter-server.observability.svc`, `OTEL_SERVICE_NAME`은 `app.kubernetes.io/name` 라벨에서 주입됩니다.
