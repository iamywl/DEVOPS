# 🚀 DEVOPS — HyperScale Flash-Sale & Ticketing Cloud-Native Platform

> **"하나의 대규모 고트래픽 트랜잭션 플랫폼으로 관측(Observability) · DevOps/DevSecOps · SRE · 미들웨어(M/W) 역량을 통합 증명합니다."**

이 저장소는 기존 3개의 기반 프로젝트([`IaC_apple_sillicon`](https://github.com/iamywl/IaC_apple_sillicon), [`devsecops`](https://github.com/iamywl/devsecops), [`Middleware_Hello`](https://github.com/iamywl/Middleware_Hello))를 하나로 결합해, **초대규모 선착순 티켓팅 · 커머스 주문 · 결제 · 정산 MSA**를 멀티클러스터 Kubernetes 위에 실제로 구축·운영·관측·장애복구하는 **통합 플래그십 프로젝트 & 직무 통합 포트폴리오**입니다.

> 📌 **현재 단계**: **Phase 0 준비 완료 — 마스터 개발계획(`DEVELOPMENT_PLAN.md`) 및 Claude Code 멀티 에이전트 오케스트레이션 구성 완료**

---

## 🧭 직무별 포트폴리오 탐색 (4-Role Lens)

같은 플랫폼 위에서 지원하는 직무에 따라 강조하는 계층만 선택해 확인할 수 있습니다.

| 지원 직무 | 핵심 강조 영역 | 핵심 기술 & 검증 목표 | 바로가기 |
|---|---|---|---|
| **① 관측 (Observability)** | `observability/` | **5-Pillar 풀스택 관측**: Metrics(Prometheus) · Logs(Loki) · Traces(**OpenTelemetry/Tempo**) · eBPF(**Hubble**) · WAS APM(**Scouter XLog/GC**) | [개발계획 Phase 4](./DEVELOPMENT_PLAN.md#phase-4--5-pillar-full-stack-observability-observability) |
| **② DevOps / DevSecOps** | `infra/` + `secops/` | Tart·Terraform·Ansible·Kustomize(`dev/stg/prod`) + `Lint→Test→Trivy→Harbor→ArgoCD/Rollouts` + **Vault·Gatekeeper·Cilium L7·Istio mTLS** | [개발계획 Phase 3](./DEVELOPMENT_PLAN.md#phase-3--devsecops--gitops-파이프라인-secops-infrak8s-infracicd) |
| **③ SRE (신뢰성 공학)** | `sre/` + `infra/data-ha/` | k6 대용량 동시성/정합성 부하(Read 5,000+ RPS · Write 1,000+ TPS · 초과판매 0건) · **CloudNativePG/Redis/Kafka HA** · **Chaos Mesh MTTR < 30s** | [개발계획 Phase 5](./DEVELOPMENT_PLAN.md#phase-5--sre-부하-테스트--chaos-engineering--장애-대응-sre) |
| **④ 미들웨어 (M/W) & 백엔드** | `services/` | Nginx SSL/RR + **Spring Boot 3.x / Tomcat 10 이중화** · **CQRS(검색 Read ↔ 주문 Write 분리)** · Redis Lua/Redisson · **Outbox/Saga** · 복식부기 정산 원장 | [개발계획 Phase 2](./DEVELOPMENT_PLAN.md#phase-2--7대-고트래픽-msa--미들웨어-계층-services) |

---

## 🏗 통합 전체 아키텍처 도해 (Target Architecture)

```mermaid
flowchart TB
    subgraph CLIENT["Traffic & Load Generation"]
        USR["실사용자 / 브라우저"]
        K6["k6 High-Concurrency Suite\n(500+ VU · 대기열 · 스파이크 · 정합성)"]
    end

    subgraph EDGE["Edge & Security Gateway (Keycloak OIDC · OpenSSL CA)"]
        NGX["Nginx 1.24 / Edge Gateway\nSSL Termination · Rate Limit · Queue Token 검증"]
    end

    subgraph MSA["7 High-Transaction Microservices (dev / staging / prod K8s · CQRS 분리)"]
        direction TB
        subgraph READ_PATH["Read Path (목표 5,000+ RPS · p95 < 50ms)"]
            QUE["1. queue-service\nRedis ZSET 대기열 엔진"]
            CAT["2. catalog-search-service\nCache-Aside · Stampede 방어 · Read Replica"]
        end
        subgraph WRITE_PATH["Write / Distributed TX Path (목표 1,000+ TPS · 초과판매 0건)"]
            INV["3. inventory-lock-service\nRedis Lua 원자 차감 · Redisson 분산 락"]
            ORD["4. order-payment-service\nOutbox Pattern · Saga 보상 · Idempotency-Key"]
            LED["5. settlement-ledger-service\n복식부기 정산 원장 · 월별 파티셔닝 · 자동 대사"]
            WRK["6. notification-audit-worker\nKafka Consumer Group · DLQ 재처리"]
        end
    end

    subgraph DATA["Data & Messaging HA Layer (infra/data-ha/)"]
        CNPG[("CloudNativePG\nPrimary ⇄ Standby HA")]
        RED[("Redis Sentinel\nMaster ⇄ Replica")]
        KFK[("Kafka KRaft / RabbitMQ Quorum\nAsync Event Bus + DLQ")]
    end

    subgraph OBS["5-Pillar Observability (platform 클러스터)"]
        P5["Prometheus(Metrics) · Loki(Logs) · OTel+Tempo(Traces)\nHubble(eBPF L7) · Scouter(-javaagent XLog/GC)"]
    end

    subgraph SEC["DevSecOps & GitOps (secops/ · infra/cicd/)"]
        GIT["Terraform · Ansible · Vault 동적시크릿 · Trivy Op\nOPA Gatekeeper · Cilium L7 · Istio STRICT mTLS · Argo Rollouts"]
    end

    USR --> NGX
    K6 --> NGX
    NGX --> QUE & CAT & INV
    INV --> ORD --> KFK --> WRK & LED
    CAT -.-> RED & CNPG
    INV <--> RED
    ORD & LED <--> CNPG
    MSA -.->|"Traces/Metrics/Logs/XLog"| OBS
    SEC -.->|"정책·배포·시크릿"| MSA
```

---

## 📂 문서 & 에이전트 탐색

| 파일 / 디렉토리 | 역할 | 바로가기 |
|---|---|---|
| **마스터 개발 계획서** | 7개 고트래픽 MSA, HA 데이터 계층, DevSecOps, 5-Pillar 관측, Chaos/SRE, 포트폴리오까지 Phase 0~6 상세 설계 & DoD | [`DEVELOPMENT_PLAN.md`](./DEVELOPMENT_PLAN.md) |
| **Claude Code 마스터 지침** | 실측 원칙, 도해화 원칙, 실행환경 분리, Zero-Trust 대칭성, 검증 게이트, 에이전트 위임 규칙 | [`CLAUDE.md`](./CLAUDE.md) |
| **진행 현황 & 실측 기록판** | Phase 0~6 체크리스트 및 실측 KPI 테이블 (측정 전 추정치 입력 금지) | [`PROGRESS.md`](./PROGRESS.md) |
| **전담 서브에이전트 6종** | Architect · MSA Backend · Infra/DevOps · DevSecOps · Observability · SRE/Chaos/Portfolio | [`.claude/agents/`](./.claude/agents/) |
| **슬래시 커맨드 3종** | `/start-phase`, `/verify-gate`, `/update-portfolio` | [`.claude/commands/`](./.claude/commands/) |

---

## 🔗 기반 레포지토리 (Upstream Foundations)

1. **[`iamywl/IaC_apple_sillicon`](https://github.com/iamywl/IaC_apple_sillicon)** — Tart VM 14대 · 6 K8s 클러스터 17단계 IaC · Cilium/Istio · SRE 대시보드 · CNCF 5종 791 실측 캡처
2. **[`iamywl/devsecops`](https://github.com/iamywl/devsecops)** — Terraform(K8s) · Ansible(`--tags`) · HashiCorp Vault · Trivy Operator · OPA Gatekeeper · Kustomize
3. **[`iamywl/Middleware_Hello`](https://github.com/iamywl/Middleware_Hello)** — Nginx SSL/RR · Tomcat 10 이중화 · MySQL 8 · Scouter APM · Keycloak OIDC · 26/26 PASS

---

## 🤖 Claude Code 실행 가이드

이 디렉토리에서 Claude Code를 실행한 뒤, Phase 순서대로 위임하여 구현과 실측을 진행합니다.

```bash
cd /Users/ywlee/sideproejct/DEVOPS
claude
```

- **Phase 시작**: `/start-phase 0` (또는 `1` ~ `6`)
- **검증 게이트 실행**: `/verify-gate 1`
- **실측 수치/트러블슈팅 포트폴리오 반영**: `/update-portfolio`
