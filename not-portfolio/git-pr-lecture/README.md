# Git PR 강의자료 — 포트폴리오와 무관

> **`DEVOPS` 포트폴리오의 산출물이 아니다.** 프로젝트 작업 중에 따로 요청받아 만든 학습 자료다.

| 파일 | 내용 |
|---|---|
| [`lecture.md`](./lecture.md) | **최종본.** Pull Request 를 도해 14개와 실습 3개로 설명하는 90분 강의 노트 |
| [`CHANGELOG.md`](./CHANGELOG.md) | 검토에서 나온 지적과 반영 내역, 반영하지 않은 것과 이유, 한계 |
| [`personas.md`](./personas.md) | 검토 페르소나 30명 (학부 4학년, 3개 조) |
| [`reviews/`](./reviews/) | 조별 검토 원문 (초안 v1 대상) |
| [`drafts/lecture-v1.md`](./drafts/lecture-v1.md) | 검토받은 초안 |

```mermaid
flowchart LR
  D["초안 v1"] --> P["페르소나 30명 검토<br/>(A 초보 · B 개인 사용 · C 협업 경험)"]
  P --> F["지적 정리<br/>CHANGELOG"]
  F --> L["최종본 lecture.md"]
```

그림은 Mermaid 로 썼다. GitHub 에서 바로 보이고, 로컬에서는 Mermaid 를 지원하는 Markdown 뷰어(VS Code 등)로 본다.
