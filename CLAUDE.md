# CLAUDE.md — `DEVOPS` 통합 플랫폼 마스터 지침

이 문서는 `/Users/ywlee/sideproejct/DEVOPS` 저장소에서 Claude Code 및 모든 서브에이전트(`.claude/agents/*`)가 반드시 따라야 하는 아키텍처 원칙, 작업 규칙, 에이전트 위임 체계, 검증 게이트를 정의합니다.

---

## 1. 프로젝트 미션 & 목표

1. **단일 통합 플랫폼**: Apple Silicon 멀티클러스터 Kubernetes 기반 위에 **초대규모 선착순 티켓팅 · 커머스 주문 · 결제 · 정산 MSA(7개 서비스)**와 **HA 데이터 계층 · DevSecOps · 5-Pillar 관측성 · Chaos/SRE**를 통합 구축한다.
2. **4-Role 직무 포트폴리오**: 이 하나의 플랫폼으로 **관측(Observability) · DevOps/DevSecOps · SRE · 미들웨어(M/W)** 4대 직무를 모두 설득력 있게 증명한다.
3. **기반 레포지토리 (읽기 전용 참조 — 함부로 수정 금지)**:
   - 인프라/K8s/SRE 대시보드: `/Users/ywlee/sideproejct/IaC_apple_sillicon`
   - DevSecOps 레이어 패턴: `/Users/ywlee/sideproejct/devsecops`
   - Linux WEB/WAS/Scouter APM 패턴: `/Users/ywlee/sideproejct/middle_ware`

---

## 2. 절대 준수 엔지니어링 원칙 (Non-Negotiable Rules)

1. **실측 원칙 (No Fake Metrics)**:
   - `PROGRESS.md`, `sre/reports/`, `portfolio/`에 기록하는 모든 성능·가용성·보안 수치는 **반드시 실제 명령/테스트 실행 출력에서 관측한 값만** 사용한다.
   - 미실행·미측정 항목을 임의로 채우거나 추정치로 완료 처리하지 않는다.
2. **도해화 원칙 (Diagram-First)**:
   - 모든 README, 아키텍처 문서, 트러블슈팅 리포트, 슬라이드(`portfolio/slides.md`)는 텍스트 나열 대신 **Mermaid 다이어그램 / 시각적 블록 흐름도**를 최우선으로 사용한다.
3. **실행 환경 분리 (macOS 호스트 제어 vs Tart VM 런타임)**:
   - `tart`, `terraform`, `ansible-playbook`, `kubectl`, `helm`, `trivy`, `k6`, `docker` CLI는 **macOS 호스트에서 kubeconfig/원격 API로 실행**한다.
   - Tart VM 내부에는 K8s/containerd/Cilium 런타임과 워크로드 Pod만 실행하며, VM SSH는 디버깅 시에만 사용한다.
4. **Zero-Trust 양방향 대칭 설계**:
   - `CiliumNetworkPolicy` 작성 시 수신(**Ingress**)만 열지 말고 송신(**Egress**, 특히 `kube-dns :53` + 다운스트림 포트)을 반드시 대칭으로 허용한다.
   - `Istio PeerAuthentication STRICT` 적용 시 헬스체크/DB/레거시 통신과의 mTLS 충돌 여부를 즉시 검증한다.
5. **보안 및 공급망 위생**:
   - 컨테이너 이미지는 Non-root(`USER 10001`), Read-only rootfs 가능 여부 점검, 리소스 `requests`/`limits` 필수 명시, `:latest` 태그 금지(버전 또는 `@sha256` 다이제스트 고정).
   - 평문 시크릿/토큰/패스워드를 Git에 절대 커밋하지 않는다 (Vault / Sealed Secrets / `.env` 제외).
6. **멱등성 및 에러 표면화**:
   - 모든 설치/운영 스크립트는 `2>/dev/null`로 에러를 숨기지 않고, 실패 후 재실행해도 안전하게 수렴(Idempotent)하도록 작성한다.
7. **단계별 게이트 & 커밋 통제**:
   - 한 번에 한 Phase만 진행하며, `DEVELOPMENT_PLAN.md`의 **Gate(0~6)**를 모두 통과하고 `PROGRESS.md`를 갱신하기 전에는 다음 Phase로 넘어가지 않는다.
   - **사용자 승인 없이 임의로 `git push` 하지 않는다** (단, 사용자가 명시적으로 커밋/푸시를 지시한 경우는 예외).

---

## 3. 에이전트 위임 매트릭스 (Multi-Agent Orchestration)

작업을 시작하기 전 반드시 `DEVELOPMENT_PLAN.md`와 `PROGRESS.md`를 읽고, 아래 소유권에 따라 `.claude/agents/`의 전담 서브에이전트에게 작업을 분배한다.

| 에이전트 | 파일 | 소유 디렉토리 | 담당 Phase |
|---|---|---|---|
| **Architect Orchestrator** | `.claude/agents/architect-orchestrator.md` | 루트 문서(`DEVELOPMENT_PLAN.md`, `PROGRESS.md`, `CLAUDE.md`) | 전체 조율 · Phase 0, 6 |
| **MSA Backend Engineer** | `.claude/agents/msa-backend-engineer.md` | `services/` | Phase 2 |
| **Infra & DevOps Engineer** | `.claude/agents/infra-devops-engineer.md` | `infra/` (`data-ha/`, `k8s/`, `cicd/`) | Phase 0, 1, 2(Dockerfile/MW), 3(GitOps) |
| **DevSecOps Engineer** | `.claude/agents/devsecops-engineer.md` | `secops/` (`terraform/`, `ansible/`, `vault/`, `policies/`, `keycloak/`) | Phase 3 |
| **Observability Engineer** | `.claude/agents/observability-engineer.md` | `observability/` (`otel/`, `tempo/`, `prometheus-loki/`, `scouter/`, `grafana/`) | Phase 4, 5(메트릭 검증) |
| **SRE · Chaos · Portfolio Engineer** | `.claude/agents/sre-chaos-portfolio-engineer.md` | `sre/`, `portfolio/` | Phase 5, 6 |

---

## 4. 표준 검증 게이트 체크리스트 (Gate Verification)

각 Phase 종료 시 `/verify-gate <phase>` 또는 아래 점검을 반드시 수행한다:
- **코드/빌드**: `./gradlew test build` (또는 Maven) 100% 통과, `docker build` 성공
- **K8s/IaC 문법**: `kubectl apply --dry-run=client`, `kustomize build`, `terraform validate`, `ansible-playbook --syntax-check`
- **보안**: `trivy fs` / `trivy image` CRITICAL 0건, Gatekeeper 위반 리소스 차단 확인, 평문 시크릿 스캔 0건
- **정합성/관측**: 동시성 주문 테스트 `Oversell = 0`, Tempo Trace ↔ Loki Log ↔ Scouter XLog 연결 확인
- **문서**: `PROGRESS.md` 실측값 갱신 및 마크다운 링크 검증 오류 0건
