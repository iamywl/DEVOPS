---
description: Invoke the independent read-only gate-verifier agent to audit Phase Gate (0-6) with real commands.
argument-hint: <phase-number (0-6)>
---

# Verify Gate $ARGUMENTS

읽기 전용 **`gate-verifier`** 서브에이전트를 불러 **Gate $ARGUMENTS** 를 실제 명령 실행으로 독립 검증한다.

## 브리프에 넣을 것

```text
.claude/shared/operating-rules.md 를 먼저 끝까지 읽는다.

검증 대상: Gate $ARGUMENTS
대상 커밋 · 브랜치: <git rev-parse --short HEAD, 브랜치>
클러스터: <켜짐/꺼짐>
원본 위치: <sre/reports/..., docs/evidence/... 중 이번 Gate 에 해당하는 경로>
```

## 넣지 않을 것

- 구현 에이전트의 결론이나 "통과했다" 는 요약. 검증자는 보고가 아니라 실행 결과로 판정한다.
- 기대하는 판정. 가설을 받은 검증자는 그 가설을 확인해 돌려준다.

## 결과 처리

- 검증 표의 `미검증` 항목을 확인한다. 필수 항목이 미검증이면 Gate 는 닫힌 상태다.
- `CONTRACTS.md` 위반이 한 건이라도 실행으로 확인됐으면 FAIL 이다.
- `GATE $ARGUMENTS: PASS` 또는 `GATE $ARGUMENTS: FAIL` 과 검증 표를 그대로 사용자에게 보고한다. 판정을 요약하면서 바꾸지 않는다.
