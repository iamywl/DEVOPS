# HUMAN — 사람이 보는 발표 자료 모음

이 프로젝트의 PPT 9개를 한곳에 모았다. **처음이면 00 을 본다.** 왜 만들었는지, 배경 지식, 구조, 해결책, 알아낸 것을 그림으로 설명한다. 측정값은 01, 지원 직무별 내용은 02~05 에 있다. Kubernetes, Kafka, Redis 같은 **기술이 낯설면 07 을 먼저 본다.** 깊이 공부하려면 06 을 본다.

```mermaid
flowchart LR
  A["원본<br/>portfolio/ · edudoc/slides/"] -->|"build"| B["PPTX"]
  B -->|"HUMAN/sync.sh"| C["HUMAN/00~07"]
  D["덱을 본 페르소나 3명<br/>HUMAN/reviews/01~03"] -->|"지적 반영"| A
  C --> D
```

## 덱 목록

| 파일 | 누구에게 | 장수 | 원본 | 다시 만들기 |
|---|---|---|---|---|
| [`00-start-here.pptx`](./00-start-here.pptx) | **처음 보는 사람.** 동기 → 배경 지식 → 구조 → 해결책 → 발견 → 한계. 그림은 모두 PowerPoint 에서 고칠 수 있다 | 31 | [`build_story.py`](../portfolio/story/build_story.py) | `python3 portfolio/story/build_story.py` |
| [`01-portfolio-overall.pptx`](./01-portfolio-overall.pptx) | 면접관, 결과와 수치가 필요한 사람 | 30 | [`portfolio/slides.md`](../portfolio/slides.md) | `portfolio/build.sh` |
| [`02-role-observability.pptx`](./02-role-observability.pptx) | 관측 직무 | 15 | [`slides-observability.md`](../portfolio/roles/slides-observability.md) | `portfolio/roles/build.sh` |
| [`03-role-devsecops.pptx`](./03-role-devsecops.pptx) | DevOps·DevSecOps 직무 | 15 | [`slides-devsecops.md`](../portfolio/roles/slides-devsecops.md) | 〃 |
| [`04-role-sre.pptx`](./04-role-sre.pptx) | SRE 직무 | 19 | [`slides-sre.md`](../portfolio/roles/slides-sre.md) | 〃 |
| [`05-role-middleware.pptx`](./05-role-middleware.pptx) | 미들웨어 직무 | 17 | [`slides-middleware.md`](../portfolio/roles/slides-middleware.md) | 〃 |
| [`06-textbook.pptx`](./06-textbook.pptx) | 배우는 사람 | 88 | [`edudoc/`](../edudoc/README.md) | [`edudoc/slides/README.md`](../edudoc/slides/README.md) |
| [`07-tech-background.pptx`](./07-tech-background.pptx) | **기술 이름이 낯선 사람.** 컨테이너, 쿠버네티스, Redis, Kafka, 배포, 보안, 관측을 질문 하나에 그림 하나로 설명한다 | 41 | [`build_stack.py`](../portfolio/story/build_stack.py) | `python3 portfolio/story/build_stack.py` |
| [`agent-definitions-refactor-2026-12-22.pptx`](./agent-definitions-refactor-2026-12-22.pptx) | AI 에이전트 운영에 관심 있는 사람 | 12 | [`build_agent_refactor_deck.js`](./build_agent_refactor_deck.js) | 아래 참고 |

- 00~07 은 복사본이다. 여기서 고치지 말고 원본을 고쳐 다시 만든 뒤 `HUMAN/sync.sh` 를 실행한다. `HUMAN/sync.sh --check` 는 복사본이 원본과 같은지 확인한다.
- 에이전트 개편 덱은 `pptxgenjs` 가 필요하다: `node HUMAN/build_agent_refactor_deck.js`. 이 덱이 설명하는 `.claude/` 변경은 작성 당시 커밋 전 작업본이다.

## 페르소나 검토와 반영

검토는 AI 에이전트가 역할을 맡아 새 세션에서 했고, **실제 사람의 검토가 아니다.** 쓴 에이전트와 읽은 에이전트는 다르다.

```mermaid
flowchart LR
  A["덱 7개<br/>면접관 · SRE · 학부생"] --> R1["01~03"]
  B["쉬운 안내서 1차<br/>9명"] --> R2["04~12"]
  C["전문가 심화 6편<br/>전문가 6명"] --> R3["13~18"]
  D["쉬운 안내서 2차<br/>다른 6명"] --> R4["19~21"]
  E["전체 3차<br/>교열 · 사고 경험 SRE"] --> R5["22~23"]
  classDef r fill:#d5f5e3,stroke:#1e8449,color:#1f2933
  class R1,R2,R3,R4,R5 r
```

### 역할별 안내서 검토 (2026-12-23)

대상은 [`docs/guide/`](../docs/guide/README.md) 다.

| 읽은 사람 | 찾아낸 것 중 큰 것 | 원문 |
|---|---|---|
| 비전공자, 고등학생 | 풀이 없는 말, 사고 이야기가 결론보다 앞섬 | [04](./reviews/04-non-developer.md) · [11](./reviews/11-student-reader.md) |
| 채용 팀장 | 달성과 미달이 섞여 보임, 조건 없는 숫자 | [05](./reviews/05-hiring-manager.md) |
| 새 개발자 | 응답 코드와 실제 코드의 차이 | [06](./reviews/06-new-developer.md) |
| 당직 운영자, 첫 야간 당직자 | 그대로 치면 데이터가 위험한 명령, dev 와 prod 혼동 | [07](./reviews/07-on-call-operator.md) · [19](./reviews/19-first-night-shift.md) |
| 상담 팀장, 신입 상담원 | 환불된 손님에게 "구매 완료"라고 말하게 됨 | [08](./reviews/08-support-lead.md) · [20](./reviews/20-new-agent-and-auditor.md) |
| 회계사, 외부 감사인 | 자동 대조가 잡는다는 과장, 매출 인식 기준 | [09](./reviews/09-accountant.md) · [20](./reviews/20-new-agent-and-auditor.md) |
| 기획자, 공연 기획사, 기술 임원, 60대 관객 | 시험 규모의 오해, "중복 결제 0"의 범위 | [10](./reviews/10-planner.md) · [21](./reviews/21-reader-cto-promoter.md) |
| 기술 편집자 | 위험한 명령의 순서, 긴 표 칸 | [12](./reviews/12-technical-editor.md) |
| DBA | **DB 복구 시간을 짧게 센 것**(TS-144) | [13](./reviews/13-dba.md) |
| 성능 엔지니어 | 반복 횟수로는 CPU 가설을 가를 수 없음 | [14](./reviews/14-performance.md) |
| 보안 아키텍트 | **입장 토큰 검사를 건너뛰는 결함**(TS-147) | [15](./reviews/15-security.md) |
| 플랫폼 리드 | 따라 하면 파드가 줄거나 데이터를 잃는 복구 안내 | [16](./reviews/16-platform.md) |
| 결제 아키텍트 | **재시도해도 돈이 어긋나는 순서**(TS-146) | [17](./reviews/17-payment-architect.md) |
| 관측 리드 | **울릴 수 없는 경보, 한 번 고친 규칙의 남은 결함**(TS-145) | [18](./reviews/18-observability.md) |
| 교열 책임자 | 문서끼리 어긋난 숫자와 판정 22건 | [22](./reviews/22-copy-editor.md) |
| 사고를 겪은 SRE | 주 서버 디스크를 지울 수 있는 복구 명령, 부하가 감시 없이 남는 경로 | [23](./reviews/23-incident-sre.md) |

네 가지 결함은 문서를 쓰고 검토하다 찾았다. 앞의 문서 작성 단계에서 찾은 것도 있어 원문에 처음 발견한 기록이 없을 수 있다. 지적은 원본과 대조해 맞는 것만 반영했다. 고치지 못한 것은 [남은 문제](../docs/open-issues.md)에 있다.

### 기술 배경지식 덱 (2026-12-24)

이 덱은 순서가 반대다. **독자가 먼저 질문하고, 그 질문으로 목차를 만들었다.**

```mermaid
flowchart LR
  Q["네 역할의 질문<br/>입문자 · 백엔드 · 운영자 · 면접관"] --> D["07 덱"] --> R["처음 보는 입문자<br/>+ 사실을 대조하는 엔지니어"] -->|"지적 반영"| D
```

| 단계 | 찾아낸 것 중 큰 것 | 원문 |
|---|---|---|
| 질문 뽑기 (4명) | 컨테이너 설명 없이 파드로 넘어감, 보안·네트워크 설명이 없음 | [24](./reviews/24-stack-background-questions.md) |
| 완성본 검토 (2명) | **p95 예시의 숫자가 설명과 반대**, 경보 수를 잘못 셈, 하지 않은 시험을 한 것처럼 적음 | [25](./reviews/25-stack-background-review.md) |

### 발표 덱 검토

| 검토자 | 본 것 | 원문 |
|---|---|---|
| 채용 면접관 | 5분 안에 이해되는가, 과장이 없는가 | [`01-interviewer.md`](./reviews/01-interviewer.md) (P1~P20) |
| SRE | 수치가 원본과 맞는가 | [`02-sre-accuracy.md`](./reviews/02-sre-accuracy.md) (S1~S20) |
| 컴퓨터공학과 학부생 | 배경 지식 없이 따라갈 수 있는가 | [`03-undergraduate.md`](./reviews/03-undergraduate.md) (U·R 항목) |

원문의 쪽 번호는 **고치기 전** 덱 기준이다.

주요 지적과 고친 방법:

| 지적 | 고친 방법 |
|---|---|
| 첫 장부터 내부 용어(Gate)라 무엇을 만들었는지 모른다 (P8) | 결과 표를 1번으로 옮기고 Gate 뜻을 풀어 썼다 |
| 측정 기준이 다른 값을 "줄였다"고 비교했다 (P2·S1) | 카나리 롤백은 같은 조건 5회만 보여 주고, 이전 값은 비교하지 않는다고 적었다 |
| 덱끼리 사실이 어긋난다 (P3·P4·S6·S7) | 3,500 RPS, `data` 네트워크 정책, CI 재실행 서술을 기록에 맞췄다 |
| 초과판매를 없앤 원인이 틀렸다 (S3) | PostgreSQL 총좌석 상한(0.2.0)이라고 고치고, 214건의 정확한 경로는 미확정으로 적었다 |
| 제목은 "수정 후 0"인데 그림에 없다 (P12·P13) | 롤백·초과판매 차트를 다시 그렸다 |
| 런북 재시도 25초가 최신 실측보다 짧다 (P7) | 런북과 SRE 덱을 40초 이상으로 고쳤다(최신 실측 최대 33.1초, TS-144) |
| 표 글자가 잘리고 작은 그림이 안 읽힌다 (P5·P6·P9) | 구성도를 새로 그리고 생성기의 폭 계산과 글자 크기를 고쳤다 |
| 사람과 AI 의 역할이 안 보인다 (P1) | "구현·측정·재검증에 AI 코딩 에이전트를 썼고, 목표·설계 결정·승인은 내가 했다"를 넣었다. **발표자가 사실인지 확인해야 한다** |

남은 것:

- 쓰기 목표 500~1,000 TPS 의 근거와, 동기복제를 껐을 때의 처리량은 측정값이 없어 답하지 못한다(P17).
- LibreOffice 로 전 쪽을 봤다. PowerPoint·Keynote 에서는 열어 보지 않았다.
- 현재 배포본으로 잰 것은 쓰기 처리량과 환불 실험이다. 읽기·HPA·PG 종료·카나리 롤백은 12-23 낮 버전, Redis·Kafka 장애 수치는 그보다 이전 버전의 값이다.
