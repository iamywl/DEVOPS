# 📐 DEVELOPMENT_PLAN — HyperScale 4-Role 통합 플랫폼 마스터 개발 계획

> **진짜 목표**: **"트랜잭션이 많이 일어나는 실서비스(선착순 티켓팅 · 주문/결제/정산)"를 무대**로 삼아, **관측(Observability) · DevOps/DevSecOps · SRE · 미들웨어(M/W)** 4개 직무 역량을 단 하나의 통합 플랫폼에서 **실측 데이터와 도해**로 증명한다.

---

## 1. 프로젝트 미션 & 4-Role 통합 전략

- **주객전도 금지 원칙**: 자바 비즈니스 기능을 무리하게 늘리는 것이 목표가 아니다. **핵심 트랜잭션 병목(대기열 · 재고 경합 · 분산 트랜잭션 · 복식부기 원장 · 비동기 DLQ)**을 가장 밀도 있게 설계한 뒤, 그 위에서 **5-Pillar 관측, DevSecOps 자동화, HA Failover/Chaos MTTR, JVM/DB/Nginx 튜닝**을 실측 검증하는 것이 핵심이다.
- **기반 인프라 재사용**: `IaC_apple_sillicon`의 `platform` 클러스터(Prometheus/Grafana/Loki/Jenkins/ArgoCD/Harbor)는 재설치하지 않고 확장/연동한다(상세 경계: [`CONTRACTS.md`](./CONTRACTS.md)).

---

## 2. 현실적 정량 목표 (Target SLIs / SLOs — Phase 5 실측 기준)

Apple Silicon VM 리소스 예산(`prod` 워커 4 vCPU / 16 GB RAM)을 고려한 **달성 가능하고 검증 가능한 목표치**입니다.

| 영역 | 지표 | 목표치 | 검증 수단 |
|---|---|---|---|
| **Read (CQRS)** | `catalog-search-service` 처리량 · 응답시간 | **2,000 ~ 5,000+ RPS**, p95 **< 50ms**, Cache Hit **> 95%** | `k6` Read Spike + Redis |
| **Write (TX)** | `order-tx-service` 선착순 주문/결제 | **500 ~ 1,000+ TPS** (500+ 동시 VU 경합) | `k6` Flash-Sale Contention |
| **데이터 정합성** | 초과 판매 · 중복 결제 · 원장 대사 오차 | **0건 / 0건 / 0원** | 불변식 SQL 검증 스크립트 |
| **HA & MTTR** | CNPG Primary Kill / WAS Pod Kill 복구 | **MTTR < 30s**, Rollouts 자동 롤백 **< 60s** | `Chaos Mesh` + `Argo Rollouts` |
| **5-Pillar 관측** | 단일 주문 E2E Trace ↔ Log ↔ Metric ↔ eBPF ↔ APM | **100% Trace 연결** (`trace_id` 상관조회) | Tempo · Loki · Prom · Hubble · Scouter |
| **DevSecOps** | Trivy CRITICAL · Gatekeeper 위반 차단 | **0건 / 100% 거부** | `Trivy Operator` + `Gatekeeper` |

---

## 3. 4대 핵심 고트래픽 서비스 & 트랜잭션 흐름

7개로 파편화해 OOM을 유발하는 대신, **핵심 트랜잭션 패턴을 모두 응축한 4개 서비스**로 구성합니다.

| # | 서비스명 | 역할 & 핵심 트랜잭션 패턴 |
|---|---|---|
| **1** | `edge-gateway` | **Nginx 1.24 (SSL Termination · Round Robin · Rate Limit · `/stub_status`) + Gateway** (`Keycloak OIDC JWT`, Queue Token 검증) |
| **2** | `catalog-search-service` | **[Read · CQRS]** 이벤트·좌석 검색, **Redis Cache-Aside** + **Cache Stampede 방어**(분산 뮤텍스) + `cnpg-pg-ro` Read Replica 라우팅 |
| **3** | `order-tx-service` | **[High-Contention Write]** **Redis `ZSET` 대기열** + **Redis Lua Script 원자적 재고 차감** + **`Idempotency-Key` 중복 결제 방지** + **Transactional Outbox** + **Saga 보상 트랜잭션** |
| **4** | `settlement-worker` | **[Async & Financial]** Kafka Consumer Group + **복식부기 정산 원장(차변/대변)** + PostgreSQL **월별 Range 파티셔닝** + **자동 대사(Reconciliation)** + **Retry/DLQ** |

```mermaid
sequenceDiagram
    autonumber
    actor U as User / k6 (500+ VUs)
    participant GW as edge-gateway (Nginx+GW)
    participant S as catalog-search (Read CQRS)
    participant W as order-tx (Queue+Lua+Outbox)
    participant R as Redis Sentinel (ZSET/Lua)
    participant K as Kafka KRaft (+ DLQ)
    participant L as settlement-worker (Ledger)
    participant DB as CloudNativePG (RW / RO)

    U->>GW: 1. 검색 (GET /api/catalog)
    GW->>S: Rate Limit 통과
    S->>R: Cache-Aside 조회 (Miss 시 DB RO + 뮤텍스)
    S-->>U: < 50ms 응답

    U->>GW: 2. 대기열 진입 (POST /api/queue/enter)
    GW->>W: 대기열 등록
    W->>R: ZADD queue + 입장 토큰 발급

    U->>GW: 3. 선착순 주문/결제 (POST /api/orders + Idempotency-Key)
    GW->>W: 입장 토큰 검증 후 실행
    W->>R: Lua Script 원자적 재고 차감 (Oversell=0)
    alt 차감 & 결제 성공
        W->>DB: 단일 TX 내 Order + Outbox 저장 (cnpg-pg-rw)
        W-->>K: Outbox Relay → order.paid 발행
        K->>L: 복식부기 원장 기록 (실패 시 order.paid.dlq)
    else 결제 실패 / 타임아웃 (Saga 보상)
        W-->>K: payment.failed 발행
        K->>W: Redis/DB 재고 보상 원복
    end
```

---

## 4. 목표 디렉토리 구조 (`DEVOPS/`)

```text
DEVOPS/
├── README.md · CONTRACTS.md · DEVELOPMENT_PLAN.md · CLAUDE.md · PROGRESS.md
├── .claude/
│   ├── agents/       # 7개 단일책임 에이전트 (gate-verifier 포함)
│   └── commands/     # /start-phase, /verify-gate, /update-portfolio
├── services/         # [Phase 2] 4개 고트래픽 서비스 + Nginx/Tomcat/Scouter 설정 + docker-compose.local.yml
├── infra/            # [Phase 1, 3] data-ha(CNPG/Redis/Kafka) · k8s(Kustomize) · cicd(Harbor/ArgoCD/Rollouts)
├── secops/           # [Phase 3] terraform · ansible · vault · policies(Gatekeeper/Cilium L7/Istio) · keycloak
├── observability/    # [Phase 4] otel · tempo · prometheus-loki · scouter · grafana
├── sre/              # [Phase 5] k6 · chaos · runbooks · reports
└── portfolio/        # [Phase 6] 4-Role 통합 README · Marp slides.md(DEVOPS_Portfolio.pdf/html) · PPTX
```

---

## 5. 단계별 실행 계획 & 완료 기준 (Phase 0 ~ Phase 6)

### Phase 0 — 기반 환경 점검 & 경계 검증
- **실행**: 메인 세션 + `infra-mw-engineer` → **검증**: `gate-verifier`
- **작업**: `IaC_apple_sillicon` 클러스터(`platform`/`dev`/`staging`/`prod`) 가동 상태·`kubeconfig` 접근 확인, macOS CLI(`tart`, `kubectl`, `helm`, `terraform`, `ansible`, `trivy`, `k6`, `java`, `docker`, `marp`) 점검, `kubectl top nodes` 실측 후 `CONTRACTS.md` 예산표와 대조.
- **Gate 0 통과 기준**: 4개 클러스터 `Ready`, 필수 CLI 확인, `PROGRESS.md` 실측 용량 기록.

### Phase 1 — 고가용성 데이터 & 메시징 계층 (`infra/data-ha/`)
- **실행**: `infra-mw-engineer` → **검증**: `gate-verifier`
- **작업**: `dev`(경량 1노드) 및 `prod`(HA)에 **CloudNativePG**(Primary+Standby, `cnpg-pg-rw`/`ro`), **Redis Sentinel**(Master/Replica+3 Sentinel), **Kafka KRaft**(`order.paid`, `payment.failed`, `order.paid.dlq`, `audit.events` 토픽 생성) 배포.
- **Gate 1 통과 기준**: 모든 Stateful Pod `Ready`, CNPG 복제 lag 정상, Kafka 송수신/DLQ 토픽 확인, 클러스터 RAM 예산 이내.

### Phase 2 — 4대 고트래픽 서비스 & 미들웨어 계층 (`services/`)
- **실행**: `backend-tx-engineer` + `infra-mw-engineer` → **검증**: `gate-verifier`
- **작업**: Java 21 / Spring Boot 3.x + Nginx 1.24 구현 — CQRS(Cache-Aside+RO 분리), Redis `ZSET` 대기열, Lua 원자 재고 차감, `Idempotency-Key` + Outbox + Saga 보상, 복식부기 월별 파티션 원장 + 대사 API, Kafka Consumer + DLQ, G1GC/HikariCP 튜닝, OTel+Scouter `-javaagent` 지원, Non-root(`USER 10001`) Dockerfile + `docker-compose.local.yml`.
- **Gate 2 통과 기준**: `./gradlew test build` 100% PASS, 100스레드 동시성 테스트 `Oversell=0` & `Duplicate=0`, `trivy image` CRITICAL 0건.

### Phase 3 — DevSecOps & GitOps 파이프라인 (`secops/`, `infra/k8s/`, `infra/cicd/`)
- **실행**: `devsecops-engineer` + `infra-mw-engineer` → **검증**: `gate-verifier`
- **작업**: Terraform K8s(`NS`/`Quota`/`LimitRange`/`RBAC`), Ansible(`--tags trivy|gatekeeper|vault`), Vault 동적 DB 시크릿 주입, **양방향 `CiliumNetworkPolicy` (Ingress+Egress+DNS :53)**, Istio `STRICT` mTLS(호환 확인), OPA Gatekeeper(`prod`: `:latest` 금지·필수 라벨·특권 차단), Kustomize `overlays/{dev,staging,prod}`, CI→Harbor→ArgoCD + **Argo Rollouts Canary 자동 롤백**.
- **Gate 3 통과 기준**: `terraform validate` / `kustomize build` 통과, Gatekeeper 위반 YAML 거부 실증, 비인가 Egress 차단 실증, `ArgoCD Synced & Healthy`.

### Phase 4 — 5-Pillar Full-Stack Observability (`observability/`)
- **실행**: `observability-engineer` → **검증**: `gate-verifier`
- **작업**: 기존 `platform` 스택을 재사용하면서 **Grafana Tempo + OTel Collector + Scouter Server** 추가, JSON 로그 `trace_id` ↔ Tempo ↔ Prometheus RED ↔ Hubble eBPF ↔ Scouter XLog 상관조회 연결, SLI/SLO AlertManager 규칙.
- **Gate 4 통과 기준**: 실제 주문 1건의 `trace_id`로 5-Pillar 전체 교차 조회 실측 확인, `isDefault` 충돌 0건.

### Phase 5 — SRE 부하 테스트 · Chaos Engineering · 장애 런북 (`sre/`)
- **실행**: `sre-chaos-engineer` + `observability-engineer` → **검증**: `gate-verifier`
- **작업**: `k6` 4종(`01-read-spike.js`, `02-flash-sale-contention.js`, `03-hpa-cascade.js`, `04-soak-gc.js`) 실행, `Chaos Mesh` 3종(WAS Kill, 300ms 지연→Rollouts 롤백, CNPG Primary Kill→Standby 승격 **MTTR 실측**), 실제 발생 장애 런북 작성.
- **Gate 5 통과 기준**: 실측 수치(`RPS`, `TPS`, `p95`, `Oversell=0`, `LedgerDiff=0`, `MTTR`)가 `sre/reports/` 원본과 함께 `PROGRESS.md`에 기록됨.

### Phase 6 — 4-Role 통합 도해 포트폴리오 (`portfolio/`)
- **실행**: `portfolio-architect` → **검증**: `gate-verifier`
- **작업**: 실측 결과만 반영한 `portfolio/README.md`, Marp `portfolio/slides.md` → `DEVOPS_Portfolio.pdf`/`.html`, `generate_ppt.py` → `DEVOPS_Portfolio.pptx`, 4-Role STAR 자소서 카드 완성.
- **Gate 6 통과 기준**: PDF/PPTX 페이지 오버플로우 0건, 마크다운 링크 오류 0건, `PROGRESS.md` 수치와 100% 일치.
