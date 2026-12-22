# Pull Request(PR) 이해하기 — 도해 중심 강의 노트 (초안 v1)

> 포트폴리오와 무관한 학습 자료다. 대상: 학부 4학년. 분량: 90분(설명 50분 + 실습 30분 + 정리 10분).

## 0. 한 문장 요약

**PR 은 "내 브랜치의 변경을 `main` 에 합쳐 달라"는 요청이며, 합치기 전에 변경을 보여 주고 검토·검사하는 자리다.**

```mermaid
flowchart LR
  M["main<br/>(공식 버전)"] -->|"1. 갈라져 나옴"| B["브랜치<br/>(작업 공간)"]
  B -->|"2. 커밋 · 푸시"| G["GitHub 의 브랜치"]
  G -->|"3. PR 열기"| P["PR<br/>변경 목록 · 검토 · 자동 검사"]
  P -->|"4. 머지"| M2["main<br/>(변경 반영됨)"]
```

**그림 0.** PR 의 한 바퀴. 4번 전까지는 `main` 이 바뀌지 않는다.

## 1. 학습 목표

이 강의를 마치면 다음을 할 수 있다.

1. 브랜치, 커밋, 푸시, PR, 머지가 각각 무엇이고 어떤 순서로 일어나는지 그림으로 설명한다.
2. 저장소에서 브랜치를 만들고 PR 을 열어 머지하기까지 직접 해 본다.
3. 머지 방식 세 가지(merge commit, squash, rebase)의 차이를 말한다.
4. 충돌이 왜 생기고 어떻게 푸는지 설명한다.
5. 좋은 PR 과 좋은 리뷰 코멘트의 조건을 예시와 함께 든다.

## 2. 왜 필요한가 — `main` 에 바로 올리면 생기는 일

```mermaid
flowchart TD
  A["main 에 직접 푸시"] --> A1["확인 없이 즉시 반영"]
  A1 --> A2["버그가 있으면 모두의 공식 버전이 깨진다"]
  B["PR 로 올림"] --> B1["변경 내용을 먼저 본다"]
  B1 --> B2{"괜찮은가?"}
  B2 -->|"예"| B3["머지 → main 반영"]
  B2 -->|"아니오"| B4["브랜치에서 고쳐 다시 푸시<br/>(main 은 그대로)"]
  B4 --> B1
```

**그림 1.** 직접 푸시와 PR 의 차이.

PR 이 주는 것은 세 가지다.

| 얻는 것 | 설명 |
|---|---|
| 안전 | `main` 은 확인을 거친 변경만 받는다 |
| 기록 | 무엇을 왜 바꿨는지, 누가 확인했는지가 PR 단위로 남는다 |
| 되돌리기 | 문제가 생기면 PR 하나를 통째로 되돌릴 수 있다 |

## 3. 먼저 알아야 할 네 가지

| 용어 | 뜻 | 비유 |
|---|---|---|
| 커밋(commit) | 변경을 저장한 한 지점 | 게임의 세이브 포인트 |
| 브랜치(branch) | 커밋들이 이어지는 한 갈래 | 원본을 복사해 만든 내 작업본 |
| 원격(remote) | GitHub 에 있는 저장소 | 공유 드라이브 |
| 푸시(push) | 내 컴퓨터의 커밋을 원격에 올리는 것 | 공유 드라이브에 업로드 |

```mermaid
flowchart LR
  subgraph L["내 컴퓨터 (로컬)"]
    W["작업 중인 파일"] -->|"git add"| S["스테이징"]
    S -->|"git commit"| C["로컬 커밋"]
  end
  C -->|"git push"| R["GitHub (원격)"]
  R -->|"git pull"| C
```

**그림 2.** 파일이 커밋이 되고 원격에 올라가는 경로.

## 4. PR 의 한살이

```mermaid
stateDiagram-v2
  [*] --> Draft: 초안으로 열기 (선택)
  [*] --> Open: PR 열기
  Draft --> Open: 검토 준비 완료
  Open --> ChangesRequested: 리뷰어가 수정 요청
  ChangesRequested --> Open: 고쳐서 다시 푸시
  Open --> Approved: 승인
  Approved --> Merged: 머지
  Open --> Closed: 합치지 않고 닫음
  Merged --> [*]
  Closed --> [*]
```

**그림 3.** PR 상태의 흐름.

PR 화면에서 보는 것은 다음과 같다.

- **제목과 설명**: 무엇을 왜 바꿨는가
- **Commits**: 이 PR 에 들어 있는 커밋 목록
- **Files changed**: 줄 단위로 무엇이 더해지고 빠졌는지(diff)
- **Checks**: 자동 검사(테스트, 린트 등) 결과
- **Reviews**: 리뷰어의 코멘트와 승인 여부

PR 을 연 뒤 같은 브랜치에 커밋을 더 푸시하면 PR 에 자동으로 추가된다. PR 을 새로 열 필요가 없다.

## 5. 실습 — 처음부터 머지까지 (30분)

준비물: GitHub 계정, Git 이 설치된 컴퓨터, 본인 소유의 연습용 저장소 하나.

```mermaid
sequenceDiagram
  participant Me as 나 (로컬)
  participant GH as GitHub
  Me->>GH: git clone
  Me->>Me: git switch -c docs/add-intro
  Me->>Me: 파일 수정 → git add → git commit
  Me->>GH: git push -u origin docs/add-intro
  Me->>GH: PR 열기 (웹)
  GH-->>Me: 검사 결과 · 리뷰
  Me->>GH: 머지 버튼
  Me->>Me: git switch main → git pull
```

**그림 4.** 실습에서 주고받는 것.

```bash
# 1) 저장소 받기
git clone https://github.com/<내계정>/<저장소>.git
cd <저장소>

# 2) 브랜치 만들고 이동
git switch -c docs/add-intro

# 3) 파일을 고친 뒤 커밋
echo "## 소개" >> README.md
git add README.md
git commit -m "docs: README 에 소개 절 추가"

# 4) 원격에 올리기
git push -u origin docs/add-intro

# 5) GitHub 웹에서 "Compare & pull request" 버튼 → 제목·설명 작성 → Create pull request
# 6) Files changed 탭에서 변경 확인 → Merge pull request

# 7) 머지 후 로컬 정리
git switch main
git pull
git branch -d docs/add-intro
```

## 6. 머지 방식 세 가지

```mermaid
gitGraph
  commit id: "A"
  commit id: "B"
  branch feature
  commit id: "C"
  commit id: "D"
  checkout main
  merge feature id: "merge commit"
```

**그림 5.** Merge commit — 브랜치의 커밋을 그대로 두고 합치는 커밋을 하나 더 만든다.

| 방식 | `main` 에 남는 것 | 좋은 점 | 주의 |
|---|---|---|---|
| Merge commit | 브랜치의 커밋 전부 + 머지 커밋 1개 | 이력이 그대로 보존됨 | 자잘한 커밋이 많으면 이력이 길어짐 |
| Squash and merge | 커밋 1개 (브랜치의 변경을 하나로 합침) | `main` 이력이 깔끔함 | 브랜치 안의 세부 이력은 사라짐 |
| Rebase and merge | 브랜치의 커밋을 `main` 끝에 다시 붙임 | 일직선 이력 | 커밋 ID 가 바뀜 |

팀에서 하나를 정해 두고 쓰는 것이 보통이다.

## 7. 충돌(conflict)

두 브랜치가 **같은 파일의 같은 줄**을 다르게 고치면 Git 이 어느 쪽을 택할지 정하지 못한다. 이것이 충돌이다.

```mermaid
flowchart LR
  B["공통 조상<br/>제목: 안녕"] --> M["main<br/>제목: 안녕하세요"]
  B --> F["내 브랜치<br/>제목: 반갑습니다"]
  M --> X{"같은 줄을<br/>다르게 고침"}
  F --> X
  X --> C["충돌: 사람이 결정"]
```

**그림 6.** 충돌이 생기는 조건.

```bash
git switch docs/add-intro
git pull origin main        # main 의 최신 변경을 내 브랜치로 가져온다 → 충돌 표시
# 파일을 열면 아래처럼 표시된다
# <<<<<<< HEAD
# 제목: 반갑습니다
# =======
# 제목: 안녕하세요
# >>>>>>> main
# 남길 내용으로 고치고 표시 줄을 지운 뒤
git add README.md
git commit
git push
```

## 8. 자동 검사와 브랜치 보호

PR 을 열면 저장소에 설정된 자동 검사(CI)가 돈다. 테스트, 코드 스타일 검사, 빌드 등이다. 저장소 관리자는 "검사가 통과하고 1명 이상 승인해야 머지 가능" 같은 규칙을 `main` 에 걸 수 있다. 이것을 브랜치 보호라고 한다.

```mermaid
flowchart LR
  P["PR 열림 / 새 커밋 푸시"] --> CI["자동 검사 실행"]
  CI -->|"실패"| F["머지 버튼 잠김"]
  CI -->|"통과"| R{"승인 수 충족?"}
  R -->|"예"| OK["머지 가능"]
  R -->|"아니오"| W["리뷰 대기"]
```

**그림 7.** 검사와 승인이 머지를 막는 방식.

## 9. 좋은 PR, 좋은 리뷰

좋은 PR 의 조건:

- 한 가지 목적만 담는다. 작을수록 검토가 빠르다.
- 제목은 무엇을 했는지, 설명은 왜 했는지와 어떻게 확인했는지를 적는다.
- 스스로 Files changed 를 먼저 훑어본다.

좋은 리뷰 코멘트의 조건:

- 사람이 아니라 코드에 대해 말한다.
- 이유를 붙인다. "이건 틀렸어요" 대신 "빈 목록이면 여기서 예외가 납니다. 길이 검사를 먼저 하면 어떨까요?"
- 꼭 고쳐야 하는 것과 취향을 구분한다.

## 10. 자주 하는 실수

| 실수 | 결과 | 예방 |
|---|---|---|
| `main` 에서 바로 작업 | PR 을 열 브랜치가 없음 | 작업 전 `git switch -c` |
| 비밀번호·키를 커밋 | 이력에 영구히 남음 | `.gitignore`, 올리기 전 diff 확인 |
| 거대한 PR | 아무도 제대로 못 봄 | 기능 단위로 쪼갬 |
| 오래 묵힌 브랜치 | 충돌이 커짐 | 자주 `main` 을 가져옴 |

## 11. 확인 문제

1. PR 을 연 뒤 같은 브랜치에 커밋을 푸시하면 어떻게 되는가?
2. Squash and merge 를 하면 `main` 에 커밋이 몇 개 생기는가?
3. 충돌은 어떤 조건에서 생기는가?
4. 브랜치 보호가 켜진 `main` 에 직접 푸시하면 어떻게 되는가?

## 12. 용어집

| 용어 | 뜻 |
|---|---|
| diff | 두 버전 사이에 달라진 줄 |
| 리뷰어 | PR 을 검토하는 사람 |
| CI | 변경마다 자동으로 도는 검사 |
| fork | 남의 저장소를 내 계정으로 복사한 것 |
| upstream | fork 의 원본 저장소 |
