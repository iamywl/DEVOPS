---
description: Start and orchestrate a specific Phase (0-6) from DEVELOPMENT_PLAN.md, then require independent gate-verifier sign-off.
argument-hint: <phase-number (0-6)>
---

# Start Phase $ARGUMENTS

메인 세션(총괄 오케스트레이터)은 다음 순서대로 **Phase $ARGUMENTS**를 진행하십시오:

1. **사전 확인**:
   - `CONTRACTS.md`, `DEVELOPMENT_PLAN.md`, `PROGRESS.md`를 읽는다.
   - Phase $ARGUMENTS > 0 인 경우, 직전 Phase(N-1)가 `PROGRESS.md`에서 `DONE`인지 확인한다. (미완료면 즉시 중단하고 보고)
2. **도메인 서브에이전트 위임**:
   - `CLAUDE.md`의 위임 매트릭스에 따라 해당 Phase의 실행 서브에이전트(`.claude/agents/`)에게 `CONTRACTS.md` 준수를 명시해 작업을 위임한다.
   - 소유 디렉토리가 다른 경우 병렬 호출할 수 있다. (서브에이전트 간 재귀 호출은 불가하므로 메인 세션이 조율한다.)
3. **독립 검증 (`gate-verifier`) 필수 실행**:
   - 구현이 완료되면 반드시 읽기 전용 **`gate-verifier`** 에이전트를 호출해 `/verify-gate $ARGUMENTS` 항목을 독립 검증한다.
   - `GATE $ARGUMENTS: PASS`를 받기 전에는 절대 `PROGRESS.md`를 `DONE`으로 바꾸지 않는다.
4. **기록 및 승인 요청**:
   - `PASS` 후 `PROGRESS.md`에 실제 관측된 수치와 증빙 파일 경로만 기록한다.
   - 사용자에게 요약 및 검증 근거를 보고하고, 커밋/푸시 승인 여부를 묻는다 (임의 push 금지).
