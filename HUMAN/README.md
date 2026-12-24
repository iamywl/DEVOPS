# HUMAN — 사람이 보는 자료 모음

> **글로 읽으려면 [`docs/`](./docs/README.md)** — API, 이벤트, 데이터, 상태, 설정, 시험, 설계 결정, 증상별 찾기, FAQ, 서비스 상세, 경보 사전, 저장소 장애, 설치, 남은 일까지 14편과 프로젝트의 모든 문서 목록이 있다. **발표 자료(PPT)는 아래에 있다.**

**읽는 사람과 목적에 맞는 덱 하나만 고르면 된다.** 덱마다 버전(v1, v2 …)이 따로 올라가고, 이 폴더의 파일은 언제나 최신본이다. 버전과 바뀐 점은 [VERSIONS.md](./VERSIONS.md) 에 있다.

```mermaid
flowchart LR
  Q{"누구인가?"}
  Q -->|"시간이 5분"| S["10 요약"]
  Q -->|"처음 본다"| A["00 소개"] --> G["11 입문자"]
  Q -->|"지원 직무로 평가"| R["01 전체<br/>02~05 직무별"]
  Q -->|"개발자"| B["12 백엔드"] --> DB["20 백엔드 심화<br/>22 데이터 심화"]
  Q -->|"인프라 운영자"| O["13 운영자"] --> DO["21 인프라 심화<br/>23 SRE 심화<br/>24 보안 심화"]
  Q -->|"면접을 준비한다"| I["14 면접"]
  classDef deep fill:#d6eaf8,stroke:#2e86c1,color:#1f2933
  class DB,DO deep
```

## 덱 목록

### 처음 보거나 시간이 없는 사람

| 덱 | 누구에게 · 무엇을 위해 | 만드는 파일 |
|---|---|---|
| [`10-summary-5min`](./10-summary-5min.pptx) | 비전공자, 채용 담당. 5분 안에 무엇을 했고 무엇을 못 했는지 | [`summary.py`](../portfolio/story/decks/summary.py) |
| [`00-start-here`](./00-start-here.pptx) | 처음 보는 사람. 동기 → 배경 → 구조 → 해결책 → 발견 → 한계 | [`build_story.py`](../portfolio/story/build_story.py) |
| [`11-beginner`](./11-beginner.pptx) | 서버를 써 본 적 없는 입문자. 비유로 낱말부터 | [`beginner.py`](../portfolio/story/decks/beginner.py) |
| [`07-tech-background`](./07-tech-background.pptx) | 기술 이름이 낯선 사람. 33개 질문을 찾아보는 사전 | [`build_stack.py`](../portfolio/story/build_stack.py) |
| [`06-textbook`](./06-textbook.pptx) | 처음부터 공부하는 사람 | [`edudoc/slides/`](../edudoc/slides/README.md) |

### 일하는 사람: 먼저 입문, 파고들 때 심화

| 덱 | 누구에게 · 무엇을 위해 | 만드는 파일 |
|---|---|---|
| [`12-backend`](./12-backend.pptx) | 백엔드 개발자. 주문 한 건을 클래스 이름으로 따라간다 | [`backend.py`](../portfolio/story/decks/backend.py) |
| [`13-infra-operator`](./13-infra-operator.pptx) | VMware·L4·방화벽을 아는 운영자. 아는 장비에서 새 기술로 | [`infra_operator.py`](../portfolio/story/decks/infra_operator.py) |
| [`20-deep-backend`](./20-deep-backend.pptx) | 코드를 파고들 개발자. 죽는 지점, 경합, 디버깅 기록 | [`deep_backend.py`](../portfolio/story/decks/deep_backend.py) |
| [`21-deep-infra`](./21-deep-infra.pptx) | 설정을 파고들 플랫폼 운영자. 자원 계산, 패킷 경로, 사고 기록 | [`deep_infra.py`](../portfolio/story/decks/deep_infra.py) |
| [`22-deep-data`](./22-deep-data.pptx) | DBA. 제약, 잠금, WAL, 백업, Redis·Kafka 설정 | [`deep_data.py`](../portfolio/story/decks/deep_data.py) |
| [`23-deep-sre`](./23-deep-sre.pptx) | SRE·관측. SLO, 측정이 맞는지, 장애 실험, 판정 | [`deep_sre.py`](../portfolio/story/decks/deep_sre.py) |
| [`24-deep-security`](./24-deep-security.pptx) | 보안·DevSecOps. 위협 표, 공급망, 정책, 남은 구멍 | [`deep_security.py`](../portfolio/story/decks/deep_security.py) |

### 평가받거나 평가하는 사람

| 덱 | 누구에게 · 무엇을 위해 | 만드는 파일 |
|---|---|---|
| [`14-interview`](./14-interview.pptx) | 면접을 준비하는 본인. 질문 → 30초 답 → 근거 → 이어지는 질문 | [`interview.py`](../portfolio/story/decks/interview.py) |
| [`01-portfolio-overall`](./01-portfolio-overall.pptx) | 면접관. 결과와 수치 전체 | [`slides.md`](../portfolio/slides.md) |
| [`02`](./02-role-observability.pptx) · [`03`](./03-role-devsecops.pptx) · [`04`](./04-role-sre.pptx) · [`05`](./05-role-middleware.pptx) | 관측 · DevSecOps · SRE · 미들웨어 직무의 면접관 | [`roles/`](../portfolio/roles/) |
| [`agent-definitions-refactor`](./agent-definitions-refactor-2026-12-22.pptx) | AI 에이전트 운영에 관심 있는 사람 | [`build_agent_refactor_deck.js`](./build_agent_refactor_deck.js) (`pptxgenjs` 필요) |

## Google Slides 에서 열기

1. Google Drive 에 `.pptx` 를 올린다.
2. 파일을 오른쪽 클릭해 **연결 앱 → Google Slides** 로 연다.
3. 고쳐서 쓰려면 **파일 → Google Slides 로 저장**을 누른다.

- 글꼴은 Google Slides 에 들어 있는 Noto Sans KR 이라 따로 설치하지 않는다(에이전트 개편 덱만 예외).
- 그림은 상자, 화살표, 표라서 Slides 안에서 바로 고칠 수 있다. 그림 파일은 공식 아이콘, 실측 대시보드 화면 1장, 그리고 06 교재의 그림뿐이다.
- **실제 Google Slides 에서는 아직 열어 보지 않았다.** LibreOffice 로 그려서 확인했다.

## 고치고 새 버전 올리기

```mermaid
flowchart LR
  A["만드는 파일을 고친다"] --> B["PPTX 를 만든다"] --> C["조판 검사<br/>deckfig/check.py"] --> D["화면으로 본다<br/>deckfig/render.sh"] --> E["HUMAN/release.py new"]
  E --> F["최신본<br/>HUMAN/"] & G["이전 판 보관<br/>HUMAN/versions/"]
```

```bash
python3 portfolio/story/decks/backend.py
python3 portfolio/deckfig/check.py portfolio/story/decks/DEVOPS_backend.pptx
HUMAN/release.py new 12-backend "응답 코드 표에 429 추가"    # v2 로 올라간다
HUMAN/release.py check                                      # 최신본, 버전, 원본이 같은지
```

이 폴더의 `.pptx` 는 직접 고치지 않는다. 다음 버전을 올릴 때 덮어쓴다.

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

### 독자별 덱과 심화 덱 (2026-12-24)

덱을 쓴 에이전트와 **다른 모델(Fable)** 이 새 세션에서 그 독자가 되어 읽고, 코드와 기록을 대조했다.

| 읽은 역할 | 찾아낸 것 중 큰 것 | 원문 |
|---|---|---|
| 신입생, 채용 담당자 | 같은 비유가 세 가지를 가리킴, 재시도로 환불된 14건이 자동 환불처럼 읽힘 | [26](./reviews/26-beginner-summary.md) |
| VMware 10년차 운영자 | **백업 시각이 9시간 틀림**, 배포 전 확인 명령이 새 파일을 보여 주지 않음 | [27](./reviews/27-infra-operator.md) |
| 3년차 개발자, 면접관 | 버려지는 토픽 설명이 배포 설정과 다름, "143건 유실 0" 중 위험했던 것은 49건 | [28](./reviews/28-backend-interview.md) |
| 플랫폼 엔지니어, 보안 검토자 | 이미 막은 포트를 열려 있다고 적음, 연결 한도에 걸리는 조건이 원문과 다름 | [29](./reviews/29-deep-infra-security.md) |
| DBA, SRE | 다른 두 사고를 한 줄로 이음, 두 덱이 같은 사고를 반대로 말함 | [30](./reviews/30-deep-data-sre.md) |
| 시니어 백엔드 개발자 | DB 상한이 막았다는 근거가 그 실행에는 없었음, **재고 서비스의 드문 약점 2건**([남은 문제](../docs/open-issues.md) 21·22번) | [31](./reviews/31-deep-backend.md) |

### 참고 문서 (2026-12-24)

[`docs/`](./docs/README.md) 의 1~4번은 다른 모델(Fable)이, 5~9번은 다른 세션이 코드와 기록에 대조했다. 가장 큰 지적은 **"멈춘 결제 찾기" 조회가 자동 환불에 계속 실패하는 결제를 놓치는 것**이었고, 같은 방식으로 경과 시간을 보여 주던 [런북](../sre/runbooks/interrupted-orders.md)도 함께 고쳤다.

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
- 현재 배포본으로 잰 것은 쓰기 처리량과 환불 실험이다. 읽기·HPA·PG 종료·카나리 롤백은 12-23 낮 버전, Redis·Kafka 장애 수치는 그보다 이전 버전의 값이다.
