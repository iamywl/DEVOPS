---
description: Invoke the independent read-only gate-verifier agent to audit Phase Gate (0-6) with real commands.
argument-hint: <phase-number (0-6)>
---

# Verify Gate $ARGUMENTS

읽기 전용 **`gate-verifier`** 서브에이전트(`.claude/agents/gate-verifier.md`)를 호출하여 **Phase $ARGUMENTS**의 완료 기준(Gate $ARGUMENTS)을 실제 명령 실행으로 독립 검증하십시오.

## 검증 지침
- 구현 에이전트의 자체 보고를 그대로 믿지 말고, `gate-verifier`가 직접 빌드/테스트/IaC 검증/보안 스캔/실측 출력/링크 검증을 수행한다.
- `CONTRACTS.md` 위반(포트 불일치, `platform` 스택 중복 설치, 클러스터 RAM 초과, `:latest` 태그, Egress 누락)이 1건이라도 발견되면 즉시 **FAIL** 처리한다.
- 결과를 `GATE $ARGUMENTS: PASS` 또는 `GATE $ARGUMENTS: FAIL` 표로 사용자에게 보고한다.
