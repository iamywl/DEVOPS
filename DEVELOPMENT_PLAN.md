# 📐 DEVELOPMENT_PLAN — HyperScale Flash-Sale · Ticketing · Ledger Cloud-Native Platform

> **목표**: Apple Silicon 멀티클러스터 Kubernetes(`IaC_apple_sillicon`) + DevSecOps 파이프라인(`devsecops`) + WEB/WAS 미들웨어/APM(`Middleware_Hello`) 자산을 기반으로, **초고트래픽 트랜잭션 MSA 플랫폼**을 구축하고 **관측 · DevOps · SRE · 미들웨어** 4대 직무를 단일 통합 프로젝트로 증명한다.

---

## 1. 비즈니스 도메인 & 목표 규모 (High-Transaction Targets)

단순 CRUD나 데모 앱(`httpbin`) 대신 **실제 대규모 트래픽 스파이크·동시성 경합·분산 트랜잭션·금융 원장 정합성**이 동시에 발생하는 **"선착순 티켓팅 · 타임세일 커머스 주문/결제/정산 플랫폼"**을 구현한다.

### 🎯 정량적 목표 지표 (Target SLIs / SLOs — Phase 5에서 실측 검증)

| 지표 | 목표치 | 검증 수단 |
|---|---|---|
| **검색/조회 처리량 (Read CQRS)** | **5,000+ RPS**, p95 **< 50ms**, Cache Hit Ratio **> 95%** | `k6` Read Spike + Redis/Prometheus |
| **대기열·주문·결제 (Write TX)** | **1,000+ TPS** (500+ 동시 VU 경합) | `k6` Flash-Sale Contention Test |
| **데이터 정합성 (Consistency)** | **초과 판매(Overselling) 0건**, **중복 결제 0건**, 원장 대사 오차 **0원** | DB/원장 불변식 SQL 검증 스크립트 |
| **고가용성 & 장애 복구 (MTTR)** | DB Primary 강제 종료 / WAS Pod Kill 시 **MTTR < 30s** | `Chaos Mesh` + `CloudNativePG` 실측 |
| **분산 추적 커버리지** | Gateway → Queue → Inventory → Order → Kafka → Ledger **100% Trace 연결** | `OpenTelemetry` + `Grafana Tempo` |
| **공급망 & 정책 보안** | Trivy `CRITICAL` **0건**, OPA Gatekeeper 위반 배포 **100% 차단** | `Trivy Operator` + `Gatekeeper` |

---

## 2. 7대 고트래픽 마이크로서비스 & 트랜잭션 흐름

### 🏛 서비스 구성 (Spring Boot 3.x / Java 21 + Nginx / Tomcat)

| # | 서비스명 | 패턴 / 책임 | 핵심 기술 & 동시성 전략 |
|---|---|---|---|
| **1** | `edge-gateway` | SSL Termination · L7 Routing · Rate Limit · 인증 | **Nginx 1.24 + Spring Cloud Gateway**, OpenSSL 자체 CA, Keycloak OIDC JWT 검증, Redis Token Bucket Rate Limiter, Circuit Breaker |
| **2** | `queue-service` | **실시간 가상 대기열 엔진** | **Redis `ZSET`** 기반 순번 대기열, 초당 입장 허용률(Admission Rate) 동적 제어, HMAC 서명 입장 토큰 발급 |
| **3** | `catalog-search-service` | **[Read · CQRS]** 이벤트·좌석·상품 검색/상세 | **Redis Cache-Aside** + **Probabilistic Early Expiration / Mutex(Cache Stampede 방어)** + PostgreSQL Read Replica 분리 |
| **4** | `inventory-lock-service` | **[High-Contention Write]** 좌석/재고 선점 & 차감 | **Redis Lua Script 원자적 재고 차감** + **Redisson 분산 락** + TTL 기반 미결제 재고 자동 회수 |
| **5** | `order-payment-service` | **[Distributed TX]** 주문 생성 · 결제 승인 · 보상 | **Idempotency-Key**(중복 결제 방지), **Transactional Outbox Pattern**, **Saga 패턴**(결제 실패 시 재고 보상 이벤트 발행) |
| **6** | `settlement-ledger-service` | **[Financial Ledger]** 복식부기 정산 원장 & 대사 | **Double-Entry Bookkeeping(차변/대변)**, PostgreSQL **월별 Range 파티셔닝**, 야간/주기적 **주문-결제-원장 자동 대사(Reconciliation)** |
| **7** | `notification-audit-worker` | **[Async Event]** 알림 발송 · 감사 로그 적재 | **Kafka KRaft Consumer Group** (파티션 병렬 처리), 실패 시 **Retry Topic → Dead Letter Queue(DLQ)** 격리 & 재처리 |

### 🔄 핵심 트랜잭션 시퀀스 도해 (Flash-Sale Checkout + Saga + Outbox)

```mermaid
sequenceDiagram
    autonumber
    actor U as User / k6 (500+ VUs)
    participant GW as edge-gateway (Nginx + SCG)
    participant Q as queue-service (Redis ZSET)
    participant S as catalog-search (Read CQRS)
    participant I as inventory-lock (Lua + Redisson)
    participant O as order-payment (Outbox + Saga)
    participant K as Kafka KRaft (+ DLQ)
    participant L as settlement-ledger (DB Partition)

    U->>GW: 1. 이벤트 검색 (GET /api/catalog)
    GW->>S: Rate Limit 통과 후 Read 라우팅
    S-->>U: Redis Cache-Aside 응답 (<50ms)

    U->>GW: 2. 대기열 진입 (POST /api/queue/enter)
    GW->>Q: Redis ZADD + 순번 폴링
    Q-->>U: 입장 토큰(JWT/HMAC) 발급

    U->>GW: 3. 선착순 주문/결제 (POST /api/orders + Idempotency-Key)
    GW->>I: 입장 토큰 검증 후 재고 선점 요청
    I->>I: Redis Lua Script 원자적 재고 차감 (Oversell=0)
    I->>O: 주문 생성 & 결제 요청
    alt 결제 성공
        O->>O: DB 트랜잭션 내 Order + Outbox 동시 기록
        O-->>K: Outbox Relay → order.paid 이벤트 발행
        K->>L: 복식부기 원장(차변/대변) 기록
        K->>U: notification-audit-worker 알림/감사 완료
    else 결제 실패 / 타임아웃 (Saga 보상)
        O-->>K: payment.failed 보상 이벤트 발행
        K->>I: Redis/DB 재고 원복 (Compensating TX)
    end
```

---

## 3. 목표 디렉토리 구조 (`DEVOPS/`)

```text
DEVOPS/
├── README.md                          # 통합 진입점 & 4-Role 포트폴리오 내비게이션
├── DEVELOPMENT_PLAN.md                # 본 마스터 개발 계획서 (Phase 0~6)
├── CLAUDE.md                          # Claude Code 마스터 지침 & 검증 게이트
├── PROGRESS.md                        # Phase별 진행 현황 & 실측 수치 보드
├── .claude/
│   ├── agents/                        # 전담 서브에이전트 6종
│   │   ├── architect-orchestrator.md
│   │   ├── msa-backend-engineer.md
│   │   ├── infra-devops-engineer.md
│   │   ├── devsecops-engineer.md
│   │   ├── observability-engineer.md
│   │   └── sre-chaos-portfolio-engineer.md
│   └── commands/                      # 슬래시 커맨드 3종
│       ├── start-phase.md
│       ├── verify-gate.md
│       └── update-portfolio.md
│
├── services/                          # [Phase 2] 7대 Spring Boot MSA + Nginx/Tomcat
│   ├── edge-gateway/
│   ├── queue-service/
│   ├── catalog-search-service/
│   ├── inventory-lock-service/
│   ├── order-payment-service/
│   ├── settlement-ledger-service/
│   ├── notification-audit-worker/
│   └── docker-compose.local.yml       # 로컬 통합 검증 + Scouter APM 연동
│
├── infra/                             # [Phase 1, 3] Data HA · Kustomize · CI/CD
│   ├── data-ha/                       # CloudNativePG, Redis Sentinel, Kafka KRaft, MinIO
│   ├── k8s/                           # Kustomize base + overlays/{dev,staging,prod}
│   └── cicd/                          # GitHub Actions / Jenkinsfile, Harbor, ArgoCD, Argo Rollouts
│
├── secops/                            # [Phase 3] DevSecOps 통합 보안 레이어
│   ├── terraform/                     # K8s 멀티프로바이더(NS/Quota/RBAC/NetPol)
│   ├── ansible/                       # Playbooks (--tags trivy|gatekeeper|vault|falco)
│   ├── vault/                         # Dynamic DB Secrets & Agent Injector
│   ├── policies/                      # OPA Gatekeeper Constraints & Cilium L7 Zero-Trust
│   └── keycloak/                      # OIDC Realm + OpenSSL 자체 CA 스크립트
│
├── observability/                     # [Phase 4] 5-Pillar 풀스택 관측성
│   ├── otel/                          # OpenTelemetry Collector + Java Agent 설정
│   ├── tempo/                         # Grafana Tempo 분산 추적 저장소
│   ├── prometheus-loki/               # ServiceMonitor, PrometheusRule(SLI/SLO), Loki
│   ├── scouter/                       # Scouter Server/Agent(-javaagent) XLog/GC 연동
│   └── grafana/                       # 통합 대시보드 JSON (RED/USE · Business · APM)
│
├── sre/                               # [Phase 5] 부하 · Chaos · 장애 대응 런북
│   ├── k6/                            # 대기열·스파이크·정합성·Soak 테스트 스크립트
│   ├── chaos/                         # Chaos Mesh Experiments (PodKill, NetworkDelay, DBFailover)
│   ├── runbooks/                      # 장애 대응 Runbook & MTTR 실측 보고서
│   └── reports/                       # 실제 k6 / Chaos 측정 아카이브
│
└── portfolio/                         # [Phase 6] 직무 통합 포트폴리오 최종 산출물
    ├── README.md                      # 4-Role Lens 통합 기술 문서 (Mermaid 도해)
    ├── slides.md                      # Marp 도해 중심 슬라이드
    └── generate_ppt.py                # 편집용 PPTX 빌더
```

---

## 4. 단계별 실행 계획 & 완료 기준 (Phase 0 ~ Phase 6)

### Phase 0 — 기반 환경 점검 & 경계 검증 (`IaC_apple_sillicon` 연동)
- **담당**: `architect-orchestrator`, `infra-devops-engineer`
- **작업 내용**:
  1. `/Users/ywlee/sideproejct/IaC_apple_sillicon`의 클러스터(`platform`, `dev`, `staging`, `prod`) 가동 상태 및 `kubeconfig/` 접근 검증.
  2. macOS 호스트 필수 CLI(`tart`, `kubectl`, `helm`, `terraform`, `ansible`, `trivy`, `k6`, `java`, `docker`, `marp`) 버전 점검.
  3. 각 클러스터 리소스 여유량(`kubectl top nodes`, CPU/RAM) 측정 후 서비스 배치 용량 계획(Capacity Plan) 확정.
- **완료 기준 (Gate 0)**: `PROGRESS.md`에 클러스터·도구·용량 실측 표 기록 완료.

---

### Phase 1 — 고가용성 데이터 & 메시징 계층 (`infra/data-ha/`)
- **담당**: `infra-devops-engineer`
- **작업 내용**:
  1. **CloudNativePG**: `dev`/`prod`에 Primary + Standby PostgreSQL 클러스터 배포 (Read Replica 분리, 자동 Failover 활성화).
  2. **Redis Sentinel**: 대기열(`ZSET`) · 캐시 · Lua 재고 락용 Redis Master/Replica + Sentinel 3노드 구성.
  3. **Kafka KRaft (또는 RabbitMQ Quorum)**: Outbox/Saga/알림/정산 이벤트용 멀티 파티션 브로커 + **DLQ 토픽** 선언.
  4. **MinIO / Harbor**: 백업(Velero/CNPG) 및 내부 이미지 레지스트리 연동 확인.
- **완료 기준 (Gate 1)**: 모든 Stateful Pod `Ready`, CNPG Primary/Replica 복제 정상, Kafka 토픽(원본+DLQ) 생성·송수신 테스트 통과.

---

### Phase 2 — 7대 고트래픽 MSA & 미들웨어 계층 (`services/`)
- **담당**: `msa-backend-engineer`, `infra-devops-engineer`
- **작업 내용**:
  1. **멀티모듈 Gradle/Maven(Java 21 + Spring Boot 3.x)** 구조로 7개 마이크로서비스 구현.
  2. **동시성 & 정합성 핵심 구현**:
     - `queue-service`: Redis `ZSET` 대기열 등록/순번 조회/입장 토큰 발급.
     - `catalog-search-service`: Read 전용 DB 라우팅 + Redis Cache-Aside + 분산 뮤텍스 Stampede 방어.
     - `inventory-lock-service`: **Redis Lua Script**로 음수 재고 원천 차단 + **Redisson** 락.
     - `order-payment-service`: `Idempotency-Key` 유니크 제약 + **Transactional Outbox** + **Saga 보상**.
     - `settlement-ledger-service`: 차변/대변 복식부기 원장 + 월별 파티션 테이블 + 대사 배치 API.
     - `notification-audit-worker`: 멱등 Consumer + Retry + DLQ 적재.
  3. **미들웨어/보안 패키징**: `edge-gateway`(Nginx SSL Termination + Spring Cloud Gateway), `Middleware_Hello` 방식 **Tomcat/Spring 이중화 + Scouter `-javaagent` + OTel Agent** 탑재, Non-root(`USER 10001`) 멀티스테이지 Dockerfile 작성.
  4. `docker-compose.local.yml`로 로컬 1차 기동 및 단위/통합 테스트(Testcontainers 포함) 통과.
- **완료 기준 (Gate 2)**: 7개 서비스 빌드 100% 성공, 단위/동시성 테스트(100스레드 동시 주문 시 초과판매 0건) 통과, `trivy image` CRITICAL 0건.

---

### Phase 3 — DevSecOps & GitOps 파이프라인 (`secops/`, `infra/k8s/`, `infra/cicd/`)
- **담당**: `devsecops-engineer`, `infra-devops-engineer`
- **작업 내용**:
  1. **Terraform (`secops/terraform/`)**: `dev`/`staging`/`prod` 멀티프로바이더로 네임스페이스, `ResourceQuota`, `LimitRange`, `RBAC`, 기본 `NetworkPolicy` 선언.
  2. **Ansible (`secops/ansible/`)**: `--tags trivy|gatekeeper|vault` 플레이북 작성 (macOS 호스트에서 `kubeconfig`로 원격 API 실행).
  3. **HashiCorp Vault**: Dynamic PostgreSQL Credentials + Vault Agent Sidecar Injector로 앱에 평문 DB 비밀번호 하드코딩 제거.
  4. **Zero-Trust & 정책 강제**:
     - `CiliumNetworkPolicy` **양방향(Ingress + Egress + DNS :53) 화이트리스트** 전 서비스 적용.
     - `Istio PeerAuthentication STRICT` (mTLS) + `DestinationRule` 서킷브레이커.
     - `OPA Gatekeeper` 3대 제약(`:latest` 금지, 필수 라벨, 특권 컨테이너 금지) `prod` 적용.
  5. **Kustomize & Argo Rollouts**: `infra/k8s/overlays/{dev,staging,prod}` (replicas 1/2/3 차등) + `Jenkins/GitHub Actions → Trivy → Harbor → ArgoCD` + **Argo Rollouts Canary 자동 롤백** 구성.
- **완료 기준 (Gate 3)**: Gatekeeper 위반 YAML 거부 실증, Cilium 비인가 Egress 차단 실증, Vault 동적 시크릿 주입 확인, `dev`/`prod` ArgoCD `Synced & Healthy`.

---

### Phase 4 — 5-Pillar Full-Stack Observability (`observability/`)
- **담당**: `observability-engineer`
- **작업 내용**:
  1. **OpenTelemetry Collector + Grafana Tempo**: 7개 MSA 전 구간 Trace ID 전파 및 Kafka 비동기 Span 연결.
  2. **Prometheus + Loki**: Micrometer/Actuator 메트릭 + JSON 구조화 로그(`trace_id` 필드 포함 → Grafana Logs-to-Traces 점프).
  3. **Hubble eBPF**: 서비스 간 L7 HTTP 메서드/상태코드 및 `DROPPED` 패킷 관측.
  4. **Scouter APM**: WAS 레벨 `-javaagent` XLog, Active Service, JVM Heap/G1GC 실시간 수집.
  5. **통합 Grafana 대시보드 & AlertManager**: RED(Rate/Errors/Duration) + 비즈니스 KPI(초당 주문수·대기열 길이·원장 불일치=0) + SLI/SLO Burn-rate 알림 규칙.
- **완료 기준 (Gate 4)**: 단일 주문 요청에 대해 Grafana에서 **Trace(Tempo) ↔ Log(Loki) ↔ Metric(Prom) ↔ eBPF(Hubble) ↔ XLog(Scouter)** 5-Pillar 교차 조회 실측 스크린샷/데이터 확보.

---

### Phase 5 — SRE 부하 테스트 · Chaos Engineering · 장애 대응 (`sre/`)
- **담당**: `sre-chaos-portfolio-engineer`, `observability-engineer`
- **작업 내용**:
  1. **k6 고트래픽 시나리오 4종 (`sre/k6/`)**:
     - `01-read-spike.js`: 검색 5,000+ RPS 목표 캐시 히트율·p95/p99 측정.
     - `02-flash-sale-contention.js`: 한정 재고(예: 1,000개)에 500+ VU 동시 진입 → 초과판매 0건·중복결제 0건 검증.
     - `03-hpa-cascade.js`: HPA 연쇄 확장 + PDB 최소 가용성 검증.
     - `04-soak-gc.js`: 장시간 부하 시 Scouter/Prometheus JVM Heap 및 HikariCP 안정성 검증.
  2. **Chaos Mesh 실험 3종 (`sre/chaos/`)**:
     - WAS Pod 강제 Kill → Nginx/Gateway 무중단 페일오버 & 5xx 비율 측정.
     - 네트워크 지연(300ms) 주입 → Istio Circuit Breaker & Argo Rollouts 자동 롤백 발동 검증.
     - **CloudNativePG Primary 강제 종료** → Standby 승격 **MTTR 실측**.
  3. **장애 런북 & 트러블슈팅 리포트 (`sre/runbooks/`)**: 실측 중 실제 발생한 장애/병목을 `증상 → 원인 → 해결 → 재발방지`로 문서화.
- **완료 기준 (Gate 5)**: 모든 실측 수치(`RPS`, `TPS`, `p95`, `Oversell=0`, `MTTR`)가 `PROGRESS.md`와 `sre/reports/`에 검증된 커맨드 출력과 함께 기록됨.

---

### Phase 6 — 직무 통합 포트폴리오 패키징 (`portfolio/`)
- **담당**: `sre-chaos-portfolio-engineer`, `architect-orchestrator`
- **작업 내용**:
  1. Phase 0~5의 **실측 수치·아키텍처 도해·실제 트러블슈팅 사례만** 사용하여 `portfolio/README.md`, `portfolio/slides.md`(Marp → PDF/HTML), `portfolio/generate_ppt.py`(PPTX) 작성.
  2. **4대 직무별(Observability / DevOps·DevSecOps / SRE / Middleware) STAR 자소서 카드 & 면접 Q&A** 완성.
  3. 최상위 `README.md`와 전 문서 링크 교차 검증(Broken Link 0건) 및 GitHub `main` 최종 배포.
- **완료 기준 (Gate 6)**: 링크 검증 0 오류, Marp PDF/HTML/PPTX 페이지 오버플로우 0건, 모든 수치가 `PROGRESS.md` 실측치와 100% 일치.
