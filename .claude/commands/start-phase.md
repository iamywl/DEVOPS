---
description: Start and orchestrate a specific Phase (0-6) from DEVELOPMENT_PLAN.md using specialized subagents.
argument-hint: <phase-number (0-6)>
---

# Start Phase $ARGUMENTS

다음 절차에 따라 **Phase $ARGUMENTS**를 실행하십시오:

1. **`CLAUDE.md`, `DEVELOPMENT_PLAN.md`, `PROGRESS.md` 읽기**:
   - 이전 Phase의 Gate가 완료(`DONE`) 상태인지 먼저 확인한다 (Phase 0 제외).
   - Phase $ARGUMENTS의 담당 에이전트, 작업 목록, 완료 기준(Gate $ARGUMENTS)을 파악한다.
2. **작업 분배 및 실행**:
   - `CLAUDE.md`의 에이전트 위임 매트릭스에 따라 해당 서브에이전트(`.claude/agents/*.md`)의 책임과 제약사항을 준수하며 구현을 진행한다.
   - 소유 디렉토리가 다른 작업은 병렬 서브에이전트로 진행하되, 인터페이스(포트, 서비스명, 시크릿 키, 토픽명)를 먼저 고정한다.
3. **검증 게이트 실행**:
   - 구현이 끝나면 `/verify-gate $ARGUMENTS` 기준의 모든 검증 명령을 실제 실행하고 출력을 확인한다.
4. **`PROGRESS.md` 갱신 & 보고**:
   - 실제로 관측된 출력 결과만 `PROGRESS.md`에 기록한다.
   - 사용자에게 요약 보고 후 **커밋/푸시 승인**을 요청한다 (임의 push 금지).
