---
description: Start and orchestrate a specific Phase (0-6) from DEVELOPMENT_PLAN.md, then require independent gate-verifier sign-off.
argument-hint: <phase-number (0-6)>
---

# Start Phase $ARGUMENTS

메인 세션(총괄 오케스트레이터)이 **Phase $ARGUMENTS** 를 다음 순서로 진행한다.

```mermaid
flowchart LR
    A["1. 사전 확인"] --> B["2. 브리프 작성 · 위임"]
    B --> C["3. 결과 직접 확인"]
    C --> D["4. gate-verifier"]
    D -->|"FAIL"| B
    D -->|"PASS"| E["5. 기록 · 승인 요청"]
```

## 1. 사전 확인

- `git fetch` 후 체크아웃이 원격보다 뒤처지지 않았는지 확인한다.
- `.claude/scripts/check-agents.py` 가 통과하는지 확인한다.
- `CONTRACTS.md`, `DEVELOPMENT_PLAN.md`, `PROGRESS.md` 를 읽는다. Phase $ARGUMENTS > 0 이면 직전 Phase 가 `PROGRESS.md` 에서 `DONE` 인지 확인하고, 아니면 중단하고 보고한다.

## 2. 브리프 작성 · 위임

`CLAUDE.md` §3 위임 매트릭스의 실행 에이전트에게 위임한다. 소유 경로가 다르면 병렬로 부른다. 브리프는 아래 형식을 지킨다. 맥락은 본문에 붙여 넣지 않고 파일 경로로 가리킨다.

```text
.claude/shared/operating-rules.md 를 먼저 끝까지 읽는다.

목표: <한 문장. 무엇이 어떤 상태가 되어야 하는가>
범위: <소유 경로 안에서 건드릴 곳> / 범위 밖: <하지 않을 것>
읽을 파일: <CONTRACTS.md 의 절, 관련 README, 이전 보고서 경로>
이미 확인한 것 · 배제한 것: <다시 조사하지 않아도 되는 사실>
완료 조건: <실측으로 확인할 항목과 기준값>
TS 번호: <할당한 번호 범위, 없으면 "보고서에 초안">
클러스터: <켜짐/꺼짐, 부하·카오스 실행 허용 여부>
```

- 후속 수정, 재시도, 다음 항목은 **새 에이전트**에게 맡긴다. 원래 브리프, 이후 지시, 이전 보고서를 함께 준다.
- 같은 문제에 세 번 실패했거나 에이전트가 `BLOCKED` 를 보고하면 서브에이전트 토론을 열고 `docs/reports/debates/` 에 기록한다.

## 3. 결과 직접 확인

- 에이전트의 보고서만 믿지 않는다. `git diff` 로 변경을 직접 읽고, 소유 경로 밖 변경이 없는지 확인한다.
- 보고서의 `미확인` 항목과 "다른 소유자에게 요청" 을 처리하거나 다음 브리프로 넘긴다.

## 4. 독립 검증

- `gate-verifier` 를 불러 `/verify-gate $ARGUMENTS` 항목을 검증한다. 구현 에이전트의 결론을 브리프에 넣지 않는다. 검증 대상과 원본 경로만 준다.
- **검증자를 실행하지 못했으면 Gate 는 닫힌 채로 둔다.** 메인 세션의 검토, 통과한 테스트, CI 는 독립 판정을 대신하지 못한다.
- `GATE $ARGUMENTS: PASS` 전에는 `PROGRESS.md` 를 `DONE` 으로 바꾸지 않는다. FAIL 이면 사유를 2단계 브리프로 돌려보낸다.

## 5. 기록 · 승인 요청

- `PROGRESS.md` 에 실제 관측된 수치와 원본 경로만 기록한다. FAIL 은 FAIL 로 기록한다.
- `CLAUDE.md` "현재 상태" 를 갱신한다. 에이전트 정의 파일에는 상태를 쓰지 않는다.
- 사용자에게 결론과 검증 근거를 보고하고 커밋·푸시 승인을 묻는다.
