# 📐 DEVELOPMENT_PLAN — 4-Role 통합 플랫폼 마스터 개발 계획

> **이 문서의 역할**: §2 의 정량 목표와 §5 의 Gate 통과 기준이 `gate-verifier` 의 판정 기준이다. 목표 수치는 초안 그대로이며 낮추지 않았다. 이름·포트·배치는 [`CONTRACTS.md`](./CONTRACTS.md) 가 기준이고, 진행 결과는 [`PROGRESS.md`](./PROGRESS.md) 에 있다. 2026-12-22 에 폐기된 초안의 이름(4개 서비스, 기반 클러스터 재사용, `staging` 기동)을 현재 설계에 맞게 고쳤다.

> **진짜 목표**: **"트랜잭션이 많이 일어나는 실서비스(선착순 티켓팅 · 주문/결제/정산)"를 무대**로 삼아, **관측(Observability) · DevOps/DevSecOps · SRE · 미들웨어(M/W)** 4개 직무 역량을 단 하나의 통합 플랫폼에서 **실측 데이터와 도해**로 증명한다.

---

## 1. 프로젝트 미션 & 4-Role 통합 전략

- **주객전도 금지 원칙**: 자바 비즈니스 기능을 무리하게 늘리는 것이 목표가 아니다. **핵심 트랜잭션 병목(대기열 · 재고 경합 · 분산 트랜잭션 · 복식부기 원장 · 비동기 DLQ)**을 가장 밀도 있게 설계한 뒤, 그 위에서 **5-Pillar 관측, DevSecOps 자동화, HA Failover/Chaos MTTR, JVM/DB/Nginx 튜닝**을 실측 검증하는 것이 핵심이다.
- **자체 구축 · 한 번만 설치**: 클러스터는 `infra/cluster`(Tart, `core` 프로필 = `platform` · `dev` · `prod`)로 직접 구축한다. `platform` 의 관측·GitOps 스택(Prometheus/Grafana/Loki/Tempo/ArgoCD/레지스트리)은 이 프로젝트가 한 번만 설치하고 이후에는 확장한다(상세 경계: [`CONTRACTS.md`](./CONTRACTS.md)).

---

## 2. 현실적 정량 목표 (Target SLIs / SLOs — Phase 5 실측 기준)

Apple Silicon VM 리소스 예산(`prod` 워커 3대 × 6 vCPU / 12 GB RAM, `CONTRACTS.md` §3)을 고려한 **달성 가능하고 검증 가능한 목표치**입니다.

| 영역 | 지표 | 목표치 | 검증 수단 |
|---|---|---|---|
| **Read (CQRS)** | `catalog-search-service` 처리량 · 응답시간 | **2,000 ~ 5,000+ RPS**, p95 **< 50ms**, Cache Hit **> 95%** | `k6` Read Spike + Redis |
| **Write (TX)** | `order-payment-service` 선착순 주문/결제 | **500 ~ 1,000+ TPS** (500+ 동시 VU 경합) | `k6` Flash-Sale Contention |
| **데이터 정합성** | 초과 판매 · 중복 결제 · 원장 대사 오차 | **0건 / 0건 / 0원** | 불변식 SQL 검증 스크립트 |
| **HA & MTTR** | CNPG Primary Kill / WAS Pod Kill 복구 | **MTTR < 30s**, Rollouts 자동 롤백 **< 60s** | `Chaos Mesh` + `Argo Rollouts` |
| **5-Pillar 관측** | 단일 주문 E2E Trace ↔ Log ↔ Metric ↔ eBPF ↔ APM | **100% Trace 연결** (`trace_id` 상관조회) | Tempo · Loki · Prom · Hubble · Scouter |
| **DevSecOps** | Trivy CRITICAL · Gatekeeper 위반 차단 | **0건 / 100% 거부** | `Trivy Operator` + `Gatekeeper` |

---

## 3. 핵심 서비스 & 트랜잭션 흐름

초안은 4개 서비스였으나 2026-12-04 사용자 결정으로 **7개 MSA** 를 기준 설계로 채택했다(`CONTRACTS.md` §2). 서비스별 설계와 Saga · Outbox · Lua 흐름의 상세 그림은 [`services/README.md`](./services/README.md) 에 있다.

| # | 서비스명 | 역할 & 핵심 트랜잭션 패턴 |
|---|---|---|
| **1** | `edge-gateway` | Nginx(SSL 종료 · 속도 제한) + Spring Cloud Gateway(입장 토큰 검증 · bulkhead) |
| **2** | `queue-service` | Redis `ZSET` 대기열 + 입장 토큰 발급 |
| **3** | `catalog-search-service` | **[Read]** 이벤트·좌석 조회, Redis 캐시, 읽기 전용 복제본(`pg-main-ro`) |
| **4** | `inventory-lock-service` | **[High-Contention]** Redis Lua 원자적 재고 차감 · 확정 · 해제 |
| **5** | `order-payment-service` | **[Write]** `Idempotency-Key` + Transactional Outbox + Saga 보상 |
| **6** | `settlement-ledger-service` | **[Async & Financial]** 복식부기 원장 + 대사 + Retry/DLQ |
| **7** | `notification-audit-worker` | 알림 · 감사 이벤트 소비 |

```mermaid
flowchart LR
    U["User / k6"] --> GW["edge-gateway"]
    GW --> Q["queue-service<br/>ZSET 대기열 · 입장 토큰"]
    GW --> C["catalog-search-service<br/>캐시 · pg-main-ro"]
    GW --> O["order-payment-service<br/>멱등키 · Outbox · Saga"]
    O --> I["inventory-lock-service<br/>Lua 원자 재고"]
    O -- "Kafka: order.paid" --> S["settlement-ledger-service<br/>복식부기 원장"]
    O -- "Kafka: payment.failed" --> I
    O -- "Kafka" --> N["notification-audit-worker"]
```

---

## 4. 목표 디렉토리 구조 (`DEVOPS/`)

```text
DEVOPS/
├── README.md · CONTRACTS.md · DEVELOPMENT_PLAN.md · CLAUDE.md · PROGRESS.md
├── .claude/
│   ├── agents/       # 7개 단일책임 에이전트 (gate-verifier 포함)
│   ├── commands/     # /start-phase, /verify-gate, /update-portfolio
│   ├── shared/       # 공통 운영 규칙
│   ├── hooks/        # 소유 경로 · 읽기 전용 가드
│   └── scripts/      # 에이전트 정의 드리프트 검사
├── services/         # [Phase 2] 7개 MSA + common + Nginx 설정 + docker-compose.local.yml
├── infra/            # [Phase 0, 1, 3] cluster(Tart) · data-ha(CNPG/Redis/Kafka) · k8s(Kustomize) · cicd(레지스트리/ArgoCD/Rollouts)
├── secops/           # [Phase 3] terraform · ansible · vault · policies(Gatekeeper/Cilium) · trivy
├── observability/    # [Phase 4] platform · workload · grafana · rules · scouter · scripts
├── sre/              # [Phase 5] k6 · chaos · runbooks · reports
└── portfolio/        # [Phase 6] 4-Role 통합 README · Marp slides.md(DEVOPS_Portfolio.pdf/html) · PPTX
```

---

## 5. 단계별 실행 계획 & 완료 기준 (Phase 0 ~ Phase 6)

### Phase 0 — 클러스터 구축 & 용량 실측
- **실행**: 메인 세션 + `infra-mw-engineer` → **검증**: `gate-verifier`
- **작업**: `infra/cluster` 로 `core` 프로필 클러스터(`platform`/`dev`/`prod`) 구축·`kubeconfig` 접근 확인(`staging` 은 `full` 프로필 전용), macOS CLI(`tart`, `kubectl`, `helm`, `terraform`, `ansible`, `trivy`, `k6`, `java`, `docker`, `marp`) 점검, `kubectl top nodes` 실측 후 `CONTRACTS.md` 예산표와 대조.
- **Gate 0 통과 기준**: `core` 프로필 3개 클러스터 `Ready`, 필수 CLI 확인, `PROGRESS.md` 실측 용량 기록.

### Phase 1 — 고가용성 데이터 & 메시징 계층 (`infra/data-ha/`)
- **실행**: `infra-mw-engineer` → **검증**: `gate-verifier`
- **작업**: `dev`(경량 1노드) 및 `prod`(HA)에 **CloudNativePG**(Primary+Standby, `pg-main-rw`/`pg-main-ro`), **Redis Sentinel**(Master/Replica+3 Sentinel), **Kafka KRaft**(`docs/platform-contract.md` §5 의 13개 토픽) 배포. NS 는 `data`.
- **Gate 1 통과 기준**: 모든 Stateful Pod `Ready`, CNPG 복제 lag 정상, Kafka 송수신/DLQ 토픽 확인, 클러스터 RAM 예산 이내.

### Phase 2 — 7개 MSA & 미들웨어 계층 (`services/`)
- **실행**: `backend-tx-engineer` + `infra-mw-engineer` → **검증**: `gate-verifier`
- **작업**: Java 21 / Spring Boot + Nginx 구현 — CQRS(Cache-Aside+RO 분리), Redis `ZSET` 대기열, Lua 원자 재고 차감, `Idempotency-Key` + Outbox + Saga 보상, 복식부기 월별 파티션 원장 + 대사 API, Kafka Consumer + DLQ, G1GC/HikariCP 튜닝, OTel+Scouter `-javaagent` 지원, Non-root(`USER 10001`) Dockerfile + `docker-compose.local.yml`.
- **Gate 2 통과 기준**: `./gradlew test build` 100% PASS, 100스레드 동시성 테스트 `Oversell=0` & `Duplicate=0`, `trivy image` CRITICAL 0건.

### Phase 3 — DevSecOps & GitOps 파이프라인 (`secops/`, `infra/k8s/`, `infra/cicd/`)
- **실행**: `devsecops-engineer` + `infra-mw-engineer` → **검증**: `gate-verifier`
- **작업**: Terraform K8s(`NS`/`Quota`/`LimitRange`/`RBAC`), Ansible(`--tags trivy|gatekeeper|vault`), Vault 동적 DB 시크릿 주입, **양방향 `CiliumNetworkPolicy` (Ingress+Egress+DNS :53)**, Istio `STRICT` mTLS(호환 확인), OPA Gatekeeper(`prod`: `:latest` 금지·필수 라벨·특권 차단), Kustomize `overlays/`(dev · prod 기동, staging 은 렌더만), CI→레지스트리→ArgoCD + **Argo Rollouts Canary 자동 롤백**.
- **Gate 3 통과 기준**: `terraform validate` / `kubectl kustomize` 렌더 통과, Gatekeeper 위반 YAML 거부 실증, 비인가 Egress 차단 실증, `ArgoCD Synced & Healthy`.

### Phase 4 — 5-Pillar Full-Stack Observability (`observability/`)
- **실행**: `observability-engineer` → **검증**: `gate-verifier`
- **작업**: `platform` 에 Prometheus·Grafana·Loki 와 **Grafana Tempo + OTel Collector + Scouter Server** 를 한 번 설치, JSON 로그 `trace_id` ↔ Tempo ↔ Prometheus RED ↔ Hubble eBPF ↔ Scouter XLog 상관조회 연결, SLI/SLO AlertManager 규칙.
- **Gate 4 통과 기준**: 실제 주문 1건의 `trace_id`로 5-Pillar 전체 교차 조회 실측 확인, `isDefault` 충돌 0건.

### Phase 5 — SRE 부하 테스트 · Chaos Engineering · 장애 런북 (`sre/`)
- **실행**: `sre-chaos-engineer` + `observability-engineer` → **검증**: `gate-verifier`
- **작업**: `k6` 4종(`01-read-spike.js`, `02-flash-sale-contention.js`, `03-hpa-cascade.js`, `04-soak-gc.js`) 실행, `Chaos Mesh` 3종(WAS Kill, 300ms 지연→Rollouts 롤백, CNPG Primary Kill→Standby 승격 **MTTR 실측**), 실제 발생 장애 런북 작성.
- **Gate 5 통과 기준**: 실측 수치(`RPS`, `TPS`, `p95`, `Oversell=0`, `LedgerDiff=0`, `MTTR`)가 `sre/reports/` 원본과 함께 `PROGRESS.md`에 기록됨.

### Phase 6 — 4-Role 통합 도해 포트폴리오 (`portfolio/`)
- **실행**: `portfolio-architect` → **검증**: `gate-verifier`
- **작업**: 실측 결과만 반영한 `portfolio/README.md`, Marp `portfolio/slides.md` → `DEVOPS_Portfolio.pdf`/`.html`, `generate_ppt.py` → `DEVOPS_Portfolio.pptx`, 4-Role STAR 자소서 카드 완성.
- **Gate 6 통과 기준**: PDF/PPTX 페이지 오버플로우 0건, 마크다운 링크 오류 0건, `PROGRESS.md` 수치와 100% 일치.
