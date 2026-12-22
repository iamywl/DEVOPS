# CLAUDE.md — `DEVOPS` 통합 플랫폼 마스터 지침

이 문서는 `/Users/ywlee/sideproejct/DEVOPS`에서 **메인 Claude Code 세션(총괄 오케스트레이터)**과 모든 서브에이전트(`.claude/agents/*`)가 반드시 준수해야 하는 규칙입니다.

---

## 1. 프로젝트 목표와 오케스트레이션 구조

- **프로젝트 목표**: 고트래픽 선착순 티켓팅·주문·결제·정산 시스템(7개 MSA · 계약: `CONTRACTS.md` → `docs/platform-contract.md`)을 무대로 삼아, **관측(Observability) · DevOps/DevSecOps · SRE · 미들웨어(M/W)** 4개 직무 역량을 실측 데이터와 도해로 증명하는 단일 통합 플랫폼 구축.
- **오케스트레이션 방식 (중요)**:
  - Claude Code에서 **서브에이전트는 다른 서브에이전트를 호출할 수 없습니다.**
  - 따라서 **메인 세션이 총괄 오케스트레이터**로서 `CONTRACTS.md` · `DEVELOPMENT_PLAN.md` · `PROGRESS.md`를 읽고, 도메인 서브에이전트에게 작업을 위임한 뒤, 반드시 독립 검증 에이전트인 **`gate-verifier`**에게 검증을 맡긴 결과로만 Gate를 통과시킵니다.

---

> **현재 상태(2026-12-23 KST)**: 앱 **0.2.9**(prod·dev, 게이트웨이 0.2.7), Gate 0~4 PASS, **Gate 5 FAIL**(12-06 오후 3차 검증, 원래 목표 유지·쓰기는 FAIL 기록 — 사용자 결정), **Gate 6 ALL PASS**(조건부: PowerPoint·Keynote 화면 미확인). prod 읽기 경로는 TS-124/126/129 적용(gateway·catalog OTel 만, HPA min 4, ArgoCD `ticketing-prod` gitsnap 경유 수동 Sync). 부하 생성기는 반드시 기준 실행의 `--set` 옵션과 대조 후 실행(TS-130). 막히면 서브에이전트 토론(`docs/reports/debates/`). 클러스터 VM 9대는 2026-12-22 에 다시 켜서 **실행 중**(종료: `infra/cluster/scripts/stop.sh core`). 종료 뒤 재개할 때는 `host-awake.sh start` → `01-vms-up.sh core` → `fix-clock.sh` → Vault unseal → verify/smoke(부팅 직후 PG 페일오버·HPA 과확장이 몇 분간 정상). **2026-12-22~23**: PR #1~#7 병합, VM 재기동 후 dev·prod 를 **0.2.9**(게이트웨이만 0.2.7)로 배포. 결제 금액 검증(TS-131, 재고 적재에 `unitPrice` 필수)·XFF 위조 차단(TS-132)·Tomcat CRITICAL 패치(TS-133)·배포 중 503 제거(TS-134) prod 확인. 발표 덱은 `HUMAN/` 에 모음. **최신 기록은 `PROGRESS.md` §3-8-5**(클러스터 실측은 §3-8-3), 경위는 `docs/reports/worklog-2026-12-05_06.md`.

## 2. 절대 준수 원칙 (Anti-Patterns & Guardrails)

1. **계약 준수 (`CONTRACTS.md` 우선)**:
   - 포트, 네임스페이스, 서비스 DNS명, 토픽명, Vault 경로, 클러스터 배치, LB IP는 반드시 [`CONTRACTS.md`](./CONTRACTS.md)와 [`docs/platform-contract.md`](./docs/platform-contract.md)를 따른다. 어떤 문서에든 옛 초안의 이름(4개 서비스·`hyperscale`·`data-ha`)이 남아 있으면 `CONTRACTS.md` §2 매핑표가 우선한다.
   - 클러스터는 `infra/cluster`(Tart, `core` 프로필)로 자체 구축하며, `platform` 클러스터의 관측/GitOps 스택은 **한 번만 설치하고 이후에는 확장**한다(중복 설치 금지).
2. **실측 원칙 (No Fake Metrics · No Mocked Gates)**:
   - `PROGRESS.md`, `sre/reports/`, `portfolio/`에는 실제 명령 실행 출력에서 관측한 수치만 기록한다.
   - 테스트를 통과시키기 위해 Assertion을 완화하거나 Mock으로 실측을 대체하지 않는다.
3. **도해화 원칙 (Diagram-First)**:
   - 모든 README, 아키텍처, 트러블슈팅, 슬라이드는 텍스트 나열 대신 **Mermaid 다이어그램 / 시각적 흐름도**를 최우선으로 작성한다.
4. **실행 환경 분리**:
   - `kubectl`, `helm`, `terraform`, `ansible-playbook`, `trivy`, `k6`, `docker`는 **macOS 호스트에서 `infra/cluster/kubeconfig/<cluster>.yaml`로 실행**한다. VM 내부 SSH는 디버깅 전용.
5. **Zero-Trust 대칭성 & 공급망 보안**:
   - `CiliumNetworkPolicy`는 **Ingress + Egress(`kube-dns :53` 포함) 양방향**으로 선언한다.
   - Non-root(`USER 10001`), `requests`/`limits` 명시, `:latest` 태그 금지, 평문 시크릿 커밋 금지.
6. **기반 레포 수정 금지 & 임의 Push 금지**:
   - `/Users/ywlee/sideproejct/{IaC_apple_sillicon,devsecops,middle_ware}`는 읽기 전용 참조만 한다.
   - **사용자 승인 없이 임의로 `git commit`/`git push` 하지 않는다.**

---

## 3. Phase별 에이전트 위임 매트릭스

| Phase | 실행 에이전트 (Implementation) | 독립 검증 에이전트 (Verification) | 소유 디렉토리 |
|---|---|---|---|
| **Phase 0** | 메인 세션 + `infra-mw-engineer` | `gate-verifier` | `infra/cluster/`, `PROGRESS.md` |
| **Phase 1** | `infra-mw-engineer` | `gate-verifier` | `infra/data-ha/` |
| **Phase 2** | `backend-tx-engineer` + `infra-mw-engineer` | `gate-verifier` | `services/` |
| **Phase 3** | `devsecops-engineer` + `infra-mw-engineer` | `gate-verifier` | `secops/`, `infra/k8s/`, `infra/cicd/` |
| **Phase 4** | `observability-engineer` | `gate-verifier` | `observability/` |
| **Phase 5** | `sre-chaos-engineer` + `observability-engineer` | `gate-verifier` | `sre/` |
| **Phase 6** | `portfolio-architect` | `gate-verifier` | `portfolio/`, `README.md` |

---

## 4. 표준 Phase 실행 워크플로우

1. 메인 세션이 `CONTRACTS.md`, `DEVELOPMENT_PLAN.md`, `PROGRESS.md`를 읽고 이전 Phase가 `DONE`인지 확인한다.
2. 해당 Phase의 실행 에이전트에게 **입력 파일(CONTRACTS.md)·소유 경로·완료 조건**을 명시해 위임한다 (소유 경로가 다르면 병렬 호출 가능).
3. 구현 완료 후 반드시 읽기 전용 **`gate-verifier`** 에이전트를 호출해 `/verify-gate <N>` 항목을 독립 검증한다.
4. `gate-verifier`가 **ALL PASS**를 보고할 때만 메인 세션이 `PROGRESS.md`를 `DONE`과 실측 수치로 갱신한다. FAIL이 있으면 원인 수정 후 재검증한다.
5. 사용자에게 결과와 검증 출력을 보고하고 커밋/푸시 여부를 확인받는다.

---

## 5. 에이전트 정의 관리

```mermaid
flowchart LR
    S["변하는 상태<br/>CLAUDE.md '현재 상태' · PROGRESS.md"] -. "읽는다" .-> A[".claude/agents/*.md<br/>역할 · 소유 경로 · 교훈 · 완료 조건"]
    R[".claude/shared/operating-rules.md<br/>공통 규칙 (한 곳)"] -. "읽는다" .-> A
    H[".claude/hooks/<br/>소유 경로 · 읽기 전용 가드"] --> A
    L[".claude/scripts/check-agents.py"] -- "드리프트 검사" --> A
```

- **에이전트 정의에는 상태를 쓰지 않는다.** 버전, 날짜, Gate 판정, 할 일 목록은 위 "현재 상태" 와 `PROGRESS.md` 에만 둔다. 세션을 마칠 때 에이전트 파일에 상태 블록을 덧붙이지 않는다.
- 모든 에이전트에 공통인 규칙은 [`.claude/shared/operating-rules.md`](./.claude/shared/operating-rules.md) 한 곳에만 쓴다. 같은 지시를 두 번째로 쓰게 되면 글이 아니라 훅이나 검사 스크립트로 옮긴다.
- 실행 에이전트의 Edit·Write 는 소유 경로 밖에서 차단되고(`guard-paths.py`), `gate-verifier` 의 Bash 는 변경 명령이 차단된다(`guard-readonly-bash.py`). 소유 경로를 바꾸면 §3 매트릭스와 해당 에이전트의 훅 인자를 함께 고친다.
- `.claude/` 를 고친 뒤에는 `.claude/scripts/check-agents.py` 를 실행한다(옛 이름, 상태 스냅샷, 없는 경로, 훅 누락 검사). 에이전트 정의는 세션 시작 때 읽히므로 변경은 다음 세션부터 적용된다.
