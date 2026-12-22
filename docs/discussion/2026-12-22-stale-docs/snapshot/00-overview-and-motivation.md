> ⚠️ **폐기된 스냅샷 (2026-12-04 체크아웃 기준).** 이 문서는 현재 `main` 과 맞지 않는다. 기록 보존용이며 사실 근거로 쓰지 않는다. 경위: [`../README.md`](../README.md)

# 00. 프로젝트 개요 · 동기 · 현재 상태

> 이 문서는 `README.md`, `DEVELOPMENT_PLAN.md`, `PROGRESS.md`, `CLAUDE.md`, `docs/platform-contract.md`를 근거로 작성했습니다.
> 성능·가용성 수치는 **실측된 것이 없으므로 모두 "목표(미측정)"** 로 표기합니다.

---

## 1. 한 문장 요약

선착순 티켓팅 · 주문 · 결제 · 정산을 처리하는 7개 마이크로서비스를 Apple Silicon 위의 멀티클러스터 Kubernetes에 올리고, 그 하나의 플랫폼으로 **관측 · DevOps/DevSecOps · SRE · 미들웨어** 네 직무 역량을 증명하려는 프로젝트입니다.

## 2. 왜 만들었나 (동기)

```mermaid
flowchart LR
    A["IaC_apple_sillicon<br/>Tart VM · 멀티클러스터 K8s · Cilium"]
    B["devsecops<br/>Terraform · Ansible · Vault · Gatekeeper"]
    C["Middleware_Hello<br/>Nginx · Tomcat · Scouter · Keycloak"]
    P["문제 1<br/>역량이 레포 세 개로 흩어져<br/>'전체를 엮을 수 있는가'가 안 보임"]
    Q["문제 2<br/>httpbin 같은 데모 앱에서는<br/>경합 · 분산 TX · 원장 정합성 문제가 발생하지 않음"]
    D["DEVOPS<br/>실제로 어려운 도메인 하나 위에 통합"]
    A --> P
    B --> P
    C --> P
    P --> D
    Q --> D
```

| 동기 | 설명 | 근거 |
|---|---|---|
| **흩어진 자산의 통합** | 인프라, 보안, 미들웨어를 따로 보여 주던 세 레포를 하나의 플랫폼으로 합쳐 계층 간 연결을 보여 준다. | `README.md` "기반 레포지토리" |
| **진짜 문제가 생기는 도메인** | 단순 CRUD나 데모 앱 대신 트래픽 스파이크 · 동시성 경합 · 분산 트랜잭션 · 금융 원장 정합성이 동시에 발생하는 도메인을 고른다. | `DEVELOPMENT_PLAN.md` §1 |
| **4-Role 포트폴리오** | 같은 플랫폼을 지원 직무에 따라 다른 렌즈로 보여 준다. | `README.md` "4-Role Lens" |
| **가짜 수치 없는 증명** | 실제 명령 출력에서 관측한 값만 기록한다는 규칙을 저장소 차원에서 강제한다. | `CLAUDE.md` §2-1 |

## 3. 풀려는 문제와 방어 수단

```mermaid
flowchart TB
    subgraph PROBLEM["선착순 판매에서 동시에 터지는 것"]
        P1["순간 트래픽 폭주"]
        P2["초과 판매 (Oversell)"]
        P3["중복 결제"]
        P4["주문-결제-원장 불일치"]
        P5["부분 실패 (결제 실패 후 재고 미복구)"]
    end
    subgraph DEFENCE["이 프로젝트의 방어 수단"]
        D1["가상 대기열 (Redis ZSET) + Cache-Aside"]
        D2["Redis Lua 원자적 재고 차감"]
        D3["Idempotency-Key"]
        D4["복식부기 원장 + 자동 대사"]
        D5["Transactional Outbox + Saga 보상"]
    end
    P1 --> D1
    P2 --> D2
    P3 --> D3
    P4 --> D4
    P5 --> D5
```

각 수단의 동작 원리는 [`02-service-mechanisms.md`](./02-service-mechanisms.md)에서 코드 근거와 함께 설명합니다.

## 4. 목표 지표 (전부 미측정)

| 지표 | 목표 | 실측 | 검증 예정 |
|---|---|---|---|
| 조회 처리량 (Read CQRS) | 5,000+ RPS, p95 < 50ms, Cache Hit > 95% | 미측정 | Phase 5 `k6` |
| 주문/결제 처리량 (Write) | 1,000+ TPS (500+ VU 경합) | 미측정 | Phase 5 `k6` |
| 정합성 | 초과 판매 0건, 중복 결제 0건, 원장 대사 오차 0원 | 미측정 | Phase 5 불변식 SQL |
| 장애 복구 | DB Primary 종료 / Pod Kill 시 MTTR < 30s | 미측정 | Phase 5 Chaos Mesh |
| 분산 추적 | Gateway → Ledger 100% Trace 연결 | 미측정 | Phase 4 |
| 공급망 보안 | Trivy CRITICAL 0건, Gatekeeper 위반 100% 차단 | 미측정 | Phase 3 |

출처: `DEVELOPMENT_PLAN.md` §1, `PROGRESS.md` §2.

## 5. 현재 상태

```mermaid
flowchart LR
    S["Setup<br/>✅ 완료"] --> P0["Phase 0<br/>클러스터 부트스트랩<br/>🟡 코드만"]
    P0 --> P1["Phase 1<br/>데이터 HA<br/>🟡 코드만"]
    P1 --> P2["Phase 2<br/>7 MSA<br/>🟡 코드 + 단위테스트"]
    P2 --> P3["Phase 3<br/>DevSecOps · GitOps<br/>⬜ 미착수"]
    P3 --> P4["Phase 4<br/>관측<br/>⬜ 미착수"]
    P4 --> P5["Phase 5<br/>부하 · Chaos<br/>⬜ 미착수"]
    P5 --> P6["Phase 6<br/>포트폴리오<br/>⬜ 미착수"]
```

| 구분 | 확인된 사실 | 확인되지 않은 것 |
|---|---|---|
| Phase 0 `infra/cluster/` | shellcheck · ansible syntax-check · helm template 통과 | VM 기동, kubeadm 실행 |
| Phase 1 `infra/data-ha/` | kustomize build · kubeconform(CRD 스키마 포함) 통과 | 클러스터 배포, 복제/페일오버 |
| Phase 2 `services/`, `infra/k8s/` | `./gradlew build` 단위 테스트 **35/35 통과** (Linux) | Testcontainers 통합 테스트, docker build, trivy |
| Phase 3~6 | — | `secops/`, `observability/`, `sre/`, `portfolio/` 디렉토리 자체가 아직 없음 |

출처: `PROGRESS.md` §1. 커밋 이력은 2026-12-03 계획 수립, 2026-12-04 Phase 0~2 구현 및 VM 사이징 축소(94GB → 71GB) 세 건입니다.

> README 상단의 "현재 단계: Phase 0 준비 완료" 문구는 `PROGRESS.md`보다 뒤처져 있습니다. 실제 진행은 위 표가 기준입니다.

## 6. 개발 하네스 (Claude Code 멀티 에이전트)

```mermaid
flowchart TB
    U["사용자"] -->|"/start-phase N"| ARC["architect-orchestrator<br/>루트 문서 · Gate 승인"]
    ARC --> MSA["msa-backend-engineer<br/>services/"]
    ARC --> INF["infra-devops-engineer<br/>infra/"]
    ARC --> SEC["devsecops-engineer<br/>secops/"]
    ARC --> OBS["observability-engineer<br/>observability/"]
    ARC --> SRE["sre-chaos-portfolio-engineer<br/>sre/ · portfolio/"]
    MSA & INF & SEC & OBS & SRE -->|"/verify-gate N"| G{"Gate N 통과?"}
    G -->|"실제 명령 출력으로 PASS"| PR["PROGRESS.md 갱신"]
    G -->|"FAIL"| ARC
    PR -->|"사용자 승인 후"| GIT["commit / push"]
```

| 장치 | 내용 | 왜 필요한가 |
|---|---|---|
| **소유권 분리** | 디렉토리마다 전담 에이전트 한 명 | 병렬 작업이 서로의 파일을 덮어쓰지 않게 한다 |
| **인터페이스 계약** | `docs/platform-contract.md`에 포트 · 서비스명 · 시크릿 키 · 토픽명을 먼저 고정 | 병렬로 만든 산출물이 서로 맞물리게 한다 |
| **실측 원칙** | 명령 출력에서 관측한 값만 기록 | 포트폴리오 수치의 신뢰성 |
| **게이트** | Gate 0~6 통과 전 다음 Phase 금지 | 미검증 상태가 뒤 단계로 누적되는 것을 막는다 |
| **push 통제** | 사용자 승인 없이 `git push` 금지 | 되돌리기 어려운 외부 반영을 사람이 결정 |

출처: `CLAUDE.md` §2~§4, `.claude/agents/*.md`, `.claude/commands/*.md`.

## 7. 문서 지도

| 문서 | 내용 |
|---|---|
| [`00-overview-and-motivation.md`](./00-overview-and-motivation.md) | 이 문서 |
| [`01-background-and-tech-stack.md`](./01-background-and-tech-stack.md) | 배경 지식과 기술 스택(버전 · 선택 이유 · 대안) |
| [`02-service-mechanisms.md`](./02-service-mechanisms.md) | 7개 서비스의 동작 메커니즘 |
| [`03-infra-mechanisms.md`](./03-infra-mechanisms.md) | 클러스터 · 데이터 HA · 워크로드 계층의 동작 메커니즘 |
| [`04-vulnerabilities-and-limits.md`](./04-vulnerabilities-and-limits.md) | 취약점 · 한계 · 리스크와 권장 조치 |
| [`platform-contract.md`](../../../platform-contract.md) | 인터페이스 계약 (기존 문서) |
