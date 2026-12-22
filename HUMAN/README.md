# HUMAN — 사람이 보는 발표 자료 모음

이 프로젝트의 PPT 7개를 한곳에 모았다. **처음이면 01 을 보고, 지원 직무에 맞는 02~05 중 하나를 고른다.** 공부가 목적이면 06 을 본다.

```mermaid
flowchart LR
  A["원본<br/>portfolio/ · edudoc/slides/"] -->|"build"| B["PPTX"]
  B -->|"HUMAN/sync.sh"| C["HUMAN/01~06"]
  D["페르소나 3명 검토<br/>HUMAN/reviews/"] -->|"지적 반영"| A
  C --> D
```

## 덱 목록

| 파일 | 누구에게 | 장수 | 원본 | 다시 만들기 |
|---|---|---|---|---|
| [`01-portfolio-overall.pptx`](./01-portfolio-overall.pptx) | 처음 보는 사람, 면접관 | 30 | [`portfolio/slides.md`](../portfolio/slides.md) | `portfolio/build.sh` |
| [`02-role-observability.pptx`](./02-role-observability.pptx) | 관측 직무 | 15 | [`slides-observability.md`](../portfolio/roles/slides-observability.md) | `portfolio/roles/build.sh` |
| [`03-role-devsecops.pptx`](./03-role-devsecops.pptx) | DevOps·DevSecOps 직무 | 15 | [`slides-devsecops.md`](../portfolio/roles/slides-devsecops.md) | 〃 |
| [`04-role-sre.pptx`](./04-role-sre.pptx) | SRE 직무 | 19 | [`slides-sre.md`](../portfolio/roles/slides-sre.md) | 〃 |
| [`05-role-middleware.pptx`](./05-role-middleware.pptx) | 미들웨어 직무 | 17 | [`slides-middleware.md`](../portfolio/roles/slides-middleware.md) | 〃 |
| [`06-textbook.pptx`](./06-textbook.pptx) | 배우는 사람 | 88 | [`edudoc/`](../edudoc/README.md) | [`edudoc/slides/README.md`](../edudoc/slides/README.md) |
| [`agent-definitions-refactor-2026-12-22.pptx`](./agent-definitions-refactor-2026-12-22.pptx) | AI 에이전트 운영에 관심 있는 사람 | 12 | [`build_agent_refactor_deck.js`](./build_agent_refactor_deck.js) | 아래 참고 |

- 01~06 은 복사본이다. 여기서 고치지 말고 원본을 고쳐 다시 만든 뒤 `HUMAN/sync.sh` 를 실행한다. `HUMAN/sync.sh --check` 는 복사본이 원본과 같은지 확인한다.
- 에이전트 개편 덱은 `pptxgenjs` 가 필요하다: `node HUMAN/build_agent_refactor_deck.js`. 이 덱이 설명하는 `.claude/` 변경은 작성 당시 커밋 전 작업본이다.

## 페르소나 검토와 반영

| 검토자 | 본 것 | 원문 |
|---|---|---|
| 채용 면접관 | 5분 안에 이해되는가, 과장이 없는가 | [`01-interviewer.md`](./reviews/01-interviewer.md) (P1~P20) |
| SRE | 수치가 원본과 맞는가 | [`02-sre-accuracy.md`](./reviews/02-sre-accuracy.md) (S1~S20) |
| 컴퓨터공학과 학부생 | 배경 지식 없이 따라갈 수 있는가 | [`03-undergraduate.md`](./reviews/03-undergraduate.md) (U·R 항목) |

검토는 AI 에이전트가 역할을 맡아 했고, 실제 사람의 검토가 아니다. 원문의 쪽 번호는 **고치기 전** 덱 기준이다.

주요 지적과 고친 방법:

| 지적 | 고친 방법 |
|---|---|
| 첫 장부터 내부 용어(Gate)라 무엇을 만들었는지 모른다 (P8) | 결과 표를 1번으로 옮기고 Gate 뜻을 풀어 썼다 |
| 측정 기준이 다른 값을 "줄였다"고 비교했다 (P2·S1) | 카나리 롤백은 같은 조건 5회만 보여 주고, 이전 값은 비교하지 않는다고 적었다 |
| 덱끼리 사실이 어긋난다 (P3·P4·S6·S7) | 3,500 RPS, `data` 네트워크 정책, CI 재실행 서술을 기록에 맞췄다 |
| 초과판매를 없앤 원인이 틀렸다 (S3) | PostgreSQL 총좌석 상한(0.2.0)이라고 고치고, 214건의 정확한 경로는 미확정으로 적었다 |
| 제목은 "수정 후 0"인데 그림에 없다 (P12·P13) | 롤백·초과판매 차트를 다시 그렸다 |
| 런북 재시도 25초가 최신 실측 27.29초보다 짧다 (P7) | 런북과 덱을 30초 이상으로 고쳤다 |
| 표 글자가 잘리고 작은 그림이 안 읽힌다 (P5·P6·P9) | 구성도를 새로 그리고 생성기의 폭 계산과 글자 크기를 고쳤다 |
| 사람과 AI 의 역할이 안 보인다 (P1) | "구현·측정·재검증에 AI 코딩 에이전트를 썼고, 목표·설계 결정·승인은 내가 했다"를 넣었다. **발표자가 사실인지 확인해야 한다** |

남은 것:

- 쓰기 목표 500~1,000 TPS 의 근거와, 동기복제를 껐을 때의 처리량은 측정값이 없어 답하지 못한다(P17).
- LibreOffice 로 전 쪽을 봤다. PowerPoint·Keynote 에서는 열어 보지 않았다.
- 쓰기·읽기·HPA·PG 종료·카나리 롤백은 2026-12-23 현재 버전으로 다시 쟀다. Redis·Kafka 장애 수치는 이전 버전의 값이다.
