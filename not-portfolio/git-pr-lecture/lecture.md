# Pull Request(PR) 이해하기 — 도해 중심 강의 노트 (최종본)

> **포트폴리오와 무관한 학습 자료다.** `DEVOPS` 프로젝트의 산출물·실측·Gate 검증에 포함되지 않는다.
> 학부 4학년 페르소나 30명의 검토를 거쳐 초안(v1)을 고친 판이다. 검토 원문은 [`reviews/`](./reviews/), 반영 내역은 [`CHANGELOG.md`](./CHANGELOG.md)에 있다.

## 0. 이 문서에 대하여

| 항목 | 내용 |
|---|---|
| 대상 | 학부 4학년. `git add` · `git commit` · `git push` 를 한 번이라도 해 본 사람 (처음이면 §2·§4 를 먼저 천천히 읽는다) |
| 범위 | **GitHub 기준**이다. PR 은 Git 의 기능이 아니라 GitHub 같은 호스팅 서비스의 기능이다. GitLab 은 같은 것을 Merge Request(MR)라고 부른다 (§2 대응표) |
| 다루지 않는 것 | Git 내부 구조, GitHub Actions 작성법, Git LFS |
| 실습 명령 검증 | Git 2.48 에서 실행해 확인했다. GitHub 웹 화면의 버튼 이름은 바뀔 수 있다 |

**시간표 (90분)**

| 시간 | 절 | 방식 |
|---|---|---|
| 10분 | §1~§5 한 문장 요약, 용어, 필요성, 한살이 | 설명 |
| 수업 전 | §6 준비 (설치 · 설정 · 인증 · 연습 저장소) | 각자 |
| 25분 | §7 실습 1 (브랜치 → PR → 머지) | 실습 |
| 15분 | §8 실습 2 (짝 리뷰) | 실습 |
| 10분 | §9 머지 방식 세 가지 | 설명 |
| 15분 | §10 충돌과 실습 3 | 설명 + 실습 |
| 10분 | §11~§13 검사·보호, 머지 뒤, 포크 | 설명 |
| 5분 | §14~§19 정리 | §14 만 짚고 나머지는 읽을거리. §19 는 한 장 요약 |

Git 설치·계정·인증(§6)은 **수업 전에** 끝내 온다. 수업 중에 하면 실습 시간이 모자란다.

## 1. 한 문장 요약

**PR 은 "내 브랜치의 변경을 기준 브랜치(보통 `main`)에 합쳐 달라"는 요청이다. 합치기 전에 변경을 줄 단위로 보여 주고, 사람의 검토와 자동 검사를 거치는 자리다.**

이름의 뜻: "내 변경을 가져가(pull) 달라는 요청(request)". `git pull` 명령과는 다른 것이다.

```mermaid
flowchart LR
  M["main<br/>(공식 버전)"] -->|"1. 브랜치를 만든다"| B["내 컴퓨터의 브랜치"]
  B -->|"2. 커밋하고 푸시한다"| G["GitHub 에 올라간 브랜치"]
  G -->|"3. PR 을 연다"| P["PR<br/>변경 목록 · 검토 · 자동 검사"]
  P -->|"4. 머지한다"| M2["main<br/>(변경이 반영됨)"]
```

**그림 1.** PR 의 한 바퀴. 왼쪽에서 오른쪽으로 읽는다. 1~3 단계에서는 `main` 이 바뀌지 않고, 4 단계(머지)에서만 바뀐다.

## 2. 용어 먼저

본문에서 쓰는 말을 여기서 한 번 정의한다. 이후에는 이 표의 한글 표기를 쓴다.

| 용어 | 영어 | 뜻 |
|---|---|---|
| Git | Git | 내 컴퓨터에서 변경 이력을 관리하는 도구 |
| GitHub | GitHub | Git 저장소를 인터넷에 올려 두고 함께 쓰는 서비스. PR 은 여기의 기능이다 |
| 저장소 | repository | 프로젝트 파일과 그 변경 이력 전체 |
| 클론 | clone | 원격 저장소를 이력까지 통째로 내 컴퓨터에 받는 것 |
| 커밋 | commit | 그 시점의 프로젝트 전체 모습을 저장한 기록. 저마다 고유한 ID(해시, 예: `18dd56f`)가 있다 |
| 스테이징 | staging | 다음 커밋에 넣을 변경을 고르는 단계 (`git add`) |
| 브랜치 | branch | 커밋 하나를 가리키는 이름표. 커밋을 하면 이름표가 새 커밋으로 옮겨 간다. 파일을 복사하는 것이 아니다 |
| `main` | main | 저장소의 기본 브랜치. 팀이 "공식 버전"으로 삼는다 |
| HEAD | HEAD | 지금 내가 작업 중인 브랜치(의 최신 커밋) |
| 원격 | remote | 다른 곳(예: GitHub)에 있는 저장소. 클론하면 `origin` 이라는 이름이 자동으로 붙는다 |
| 푸시 | push | 내 컴퓨터의 커밋을 원격에 올리는 것 |
| 풀 | pull | 원격의 새 커밋을 받아 와 내 브랜치에 합치는 것. **PR 과는 다른 것이다** |
| 머지 | merge | 한 브랜치의 변경을 다른 브랜치에 합치는 것 |
| diff | diff | 두 버전 사이에 달라진 줄 |
| base / compare | base / compare (head) | PR 에서 **합쳐질 곳**(base, 보통 `main`)과 **합칠 브랜치**(compare. 화면에 따라 head 라고도 나온다) |
| 리뷰어 | reviewer | PR 을 검토하는 사람 |
| 초안 PR | draft PR | "아직 검토 준비가 안 됐다"고 표시한 PR |
| 자동 검사 | checks / CI | PR 에 커밋이 올라올 때마다 자동으로 도는 테스트·빌드·코드 스타일 검사(린트). 저장소에 설정해 둔 경우에만 돈다 |
| 브랜치 보호 | branch protection | "PR 없이는 `main` 에 못 올린다" 같은 규칙을 브랜치에 거는 설정 |
| 포크 | fork | 남의 저장소를 내 계정으로 복사한 저장소. 이때 원본 저장소를 upstream 이라고 부른다 |
| 이슈 | issue | 할 일·버그를 적어 두는 GitHub 의 게시글. 번호(`#12`)로 가리킨다 |
| 협업자 | collaborator | 저장소에 푸시할 권한을 받은 사람 |
| squash / rebase | squash / rebase | 머지 방식의 이름. §9 에서 그림으로 설명한다 |
| 배포 | deploy | 머지된 코드를 실제 서비스에 내보내는 것 |

**GitHub ↔ GitLab 대응**

| GitHub | GitLab |
|---|---|
| Pull Request | Merge Request |
| Branch protection | Protected branches |
| GitHub Actions | CI/CD pipelines |
| Draft PR | Draft MR |

## 3. 왜 필요한가

```mermaid
flowchart TD
  subgraph D["A. main 에 직접 푸시"]
    A["푸시"] --> A1["확인 없이 즉시 반영된다"]
    A1 --> A2["문제가 있어도 이미 공식 버전에 들어갔다"]
  end
  subgraph R["B. PR 로 올림"]
    B["PR 열기"] --> B1["변경을 줄 단위로 본다<br/>자동 검사가 돈다"]
    B1 --> B2{"괜찮은가?"}
    B2 -->|"예"| B3["머지 → main 에 반영"]
    B2 -->|"아니오"| B4["브랜치에서 고쳐 다시 푸시<br/>(main 은 그대로)"]
    B4 --> B1
  end
```

**그림 2.** A 상자는 직접 푸시, B 상자는 PR 이다. B 에서는 "아니오"일 때 `main` 을 건드리지 않고 고칠 수 있다.

| 얻는 것 | 설명 |
|---|---|
| 합치기 전 확인 | 무엇이 바뀌는지 줄 단위로 본 뒤에 합친다 |
| 자동 검사의 관문 | 테스트가 깨진 변경을 머지 전에 걸러 낸다 (검사를 설정한 경우) |
| 기록 | 무엇을 왜 바꿨고 누가 확인했는지가 PR 단위로 남는다 |
| 지식 공유 | 리뷰를 하면서 팀원이 서로의 코드를 알게 된다 |
| 묶음 되돌리기 | 머지된 PR 화면의 Revert 버튼이 그 PR 을 되돌리는 새 PR 을 만들어 준다 (§12) |

**혼자 하는 저장소라면?** 리뷰어가 없으니 "검토" 효과는 작다. 직접 푸시도 흔하다. 그래도 PR 을 쓰면 자동 검사를 돌릴 계기, 변경 묶음의 기록, 머지 전에 내 diff 를 한 번 훑어보는 습관이 남는다. 필수는 아니다.

**주의.** PR 을 쓴다고 `main` 이 저절로 보호되지는 않는다. 누군가 직접 푸시하는 것까지 막으려면 브랜치 보호(§11)를 켜야 한다.

## 4. 내 컴퓨터와 GitHub — 커밋은 아직 내 컴퓨터에만 있다

```mermaid
flowchart LR
  subgraph L["내 컴퓨터 (로컬)"]
    W["작업 중인 파일"] -->|"git add"| S["스테이징"]
    S -->|"git commit"| C["내 브랜치의 커밋"]
  end
  C -->|"git push"| R["GitHub 의 같은 이름 브랜치"]
  R -->|"git pull (받아서 합침)"| C
```

**그림 3.** `git commit` 은 내 컴퓨터에만 기록한다. `git push` 를 해야 GitHub 에 올라간다. (SVN 을 써 본 사람에게: SVN 의 commit 은 Git 의 commit + push 에 해당한다.)

알아 둘 것 세 가지:

- 브랜치는 내 컴퓨터와 GitHub 에 **따로** 있다. 내 컴퓨터에서 만든 브랜치는 푸시하기 전까지 GitHub 에 없다.
- 브랜치는 **지금 서 있는 커밋에서** 갈라진다. 그래서 새 브랜치는 최신 `main` 에서 만든다.
- 브랜치를 바꾸면(`git switch`) 폴더 안의 파일이 그 브랜치의 모습으로 바뀐다. 사라진 것이 아니라 다른 브랜치에 있는 것이다.

## 5. PR 의 한살이

PR 에는 **두 가지 축**이 있다. 섞어서 생각하면 헷갈린다.

**축 1 — PR 의 상태 (열림 / 머지됨 / 닫힘)**

```mermaid
stateDiagram-v2
  direction LR
  [*] --> 열림
  열림 --> 머지됨: 머지
  열림 --> 닫힘: 합치지 않고 닫기
  닫힘 --> 열림: 다시 열기
  머지됨 --> [*]
```

**그림 4.** PR 의 상태는 셋뿐이다. "초안(Draft)"은 열림 상태인 PR 에 붙는 표시다. 머지된 PR 은 다시 열 수 없다. 더 고칠 것이 있으면 새 PR 을 연다.

**축 2 — 리뷰 결정 (리뷰어 한 사람이 남기는 것)**

```mermaid
flowchart LR
  R["리뷰어가 Files changed 를 본다"] --> C["Comment<br/>의견만 남김"]
  R --> A["Approve<br/>승인"]
  R --> X["Request changes<br/>수정 요청"]
  X --> F["작성자가 고쳐서 푸시"]
  F --> RR["리뷰 다시 요청<br/>(Re-request review)"]
  RR --> R
```

**그림 5.** 리뷰 결정은 세 가지다. 수정 요청을 받고 고쳐서 푸시해도 "수정 요청" 표시는 그대로 남는다. 리뷰어가 다시 리뷰해야 바뀐다.

두 축은 독립이다. **승인이 없어도 머지 버튼은 눌린다** — 브랜치 보호로 "승인 필수"를 걸어 두지 않았다면. 실습 1 에서 승인 없이 머지되는 이유가 이것이다.

**PR 화면의 탭**

| 탭 | 내용 |
|---|---|
| Conversation | 제목, 설명, 코멘트, 리뷰 결과, 검사 요약, 머지 버튼 |
| Commits | 이 PR 에 든 커밋 목록 |
| Checks | 자동 검사의 상세 결과 (설정이 없으면 비어 있다) |
| Files changed | 줄 단위 diff. 빨강(−)은 빠진 줄, 초록(+)은 더해진 줄. 리뷰는 여기서 한다 |

PR 을 연 뒤 같은 브랜치에 커밋을 더 푸시하면 그 PR 에 자동으로 붙는다. PR 을 새로 열지 않는다.

## 6. 실습 준비 (수업 전에)

| # | 확인 | 방법 |
|---|---|---|
| 1 | Git 설치 | 터미널(Windows 는 Git Bash)에서 `git --version` → 버전이 나오면 된다 |
| 2 | 이름·메일 설정 | `git config --global user.name "홍길동"` · `git config --global user.email "me@example.com"` (안 하면 커밋이 `Author identity unknown` 으로 실패할 수 있다) |
| 3 | GitHub 계정 | github.com 가입 |
| 4 | 인증 | HTTPS 푸시는 계정 비밀번호가 아니라 **토큰**이 필요하다. 가장 쉬운 길은 GitHub CLI 를 깔고 `gh auth login` 을 한 번 실행하는 것이다. GitHub Desktop 을 써도 된다 |
| 5 | 연습 저장소 | GitHub 오른쪽 위 **+** → New repository → 이름 `pr-practice` → **"Add a README file" 에 체크** → Create |

5번에서 README 체크를 빼면 저장소가 비어 있어 `main` 이 생기지 않고 실습이 깨진다.

명령어가 부담스러우면 GitHub Desktop 으로 같은 흐름을 할 수 있다: Current Branch → New Branch → 파일 수정 → Commit → Publish branch → Create Pull Request.

## 7. 실습 1 — 브랜치에서 머지까지 (혼자)

```mermaid
sequenceDiagram
  participant Me as 나 (내 컴퓨터)
  participant GH as GitHub
  GH->>Me: 1. git clone
  Me->>Me: 2. git switch -c docs/add-intro
  Me->>Me: 3. 파일 수정 → git add → git commit
  Me->>GH: 4. git push -u origin docs/add-intro
  Me->>GH: 5. 웹에서 PR 열기
  Me->>GH: 6. Files changed 확인 → Merge
  Me->>Me: 7. git switch main
  GH->>Me: 8. git pull (머지 결과 받기)
```

**그림 6.** 실습 1 에서 주고받는 것. 이 저장소에는 자동 검사도 리뷰어도 없으므로 확인은 내가 한다.

아래에서 `내계정` 은 본인 GitHub 아이디로 바꿔 넣는다. 주소는 저장소 화면의 초록색 **Code** 버튼에서 복사하면 된다.

```bash
# 1) 저장소 받기
git clone https://github.com/내계정/pr-practice.git
cd pr-practice

# 2) 브랜치를 만들고 그 브랜치로 이동  (-c = create. 옛 방식: git checkout -b)
git switch -c docs/add-intro
#   → Switched to a new branch 'docs/add-intro'

# 3) README.md 를 편집기로 열어 맨 아래에 "## 소개" 한 줄을 추가하고 저장한 뒤
git status              # 무엇이 바뀌었는지 확인하는 습관
#   →  modified:   README.md
git add README.md
git commit -m "docs: README 에 소개 절 추가"
#   → [docs/add-intro 18dd56f] docs: README 에 소개 절 추가

# 4) GitHub 에 올리기  (-u = 이 브랜치를 origin 의 같은 이름 브랜치와 짝지음. 처음 한 번만 필요)
git push -u origin docs/add-intro
#   →  * [new branch]      docs/add-intro -> docs/add-intro
```

브랜치 이름 `docs/add-intro` 와 커밋 메시지의 `docs:` 는 "문서 변경"이라는 뜻의 관례다. 폴더가 아니다. 팀마다 규칙이 다르다(§15).

**5) PR 열기 (웹)**

1. 저장소 페이지에 뜬 노란 띠의 **Compare & pull request** 를 누른다. 띠가 없으면 **Pull requests** 탭 → **New pull request**.
2. **base: `main`**, **compare: `docs/add-intro`** 인지 확인한다.
3. 제목과 설명을 쓴다 (§14 의 예시 참고).
4. **Create pull request**.

**6) 확인하고 머지**

1. **Files changed** 탭에서 바뀐 것이 내가 넣은 내용뿐인지 본다.
2. **Conversation** 탭 아래의 **Merge pull request** → **Confirm merge**. (버튼 옆 ▾ 에 머지 방식 세 가지가 있다. §9 에서 다룬다. 지금은 기본값.)
3. **Delete branch** 버튼으로 GitHub 쪽 브랜치를 지운다.

```bash
# 7) 내 컴퓨터 정리
git switch main
git pull                          # 머지된 결과를 받는다 → README 에 "## 소개" 가 보인다
git branch -d docs/add-intro      # 내 컴퓨터의 브랜치 삭제
```

**막혔을 때**

| 메시지 | 원인 | 해결 |
|---|---|---|
| `Author identity unknown` | 이름·메일 미설정 | §6 의 2번 |
| 푸시에서 비밀번호를 묻고 실패 | 토큰이 필요 | §6 의 4번 |
| `fatal: invalid reference: main` | 빈 저장소로 시작함 | README 를 체크해 저장소를 다시 만든다 |
| `has no upstream branch` | `-u` 없이 첫 푸시 | `git push -u origin 브랜치이름` |
| `error: the branch ... is not fully merged` | squash·rebase 로 머지한 브랜치를 `-d` 로 지울 때 나올 수 있다 (§9). 경고만 나오고 지워지기도 한다 | PR 이 머지된 것을 확인했으면 `git branch -D 브랜치이름` |

## 8. 실습 2 — 짝과 서로 리뷰하기

PR 의 핵심은 검토다. 둘씩 짝을 지어 서로의 저장소에서 해 본다.

```mermaid
sequenceDiagram
  participant A as 작성자
  participant GH as GitHub
  participant B as 리뷰어 (짝)
  A->>GH: 짝을 Collaborator 로 초대
  A->>GH: 새 브랜치에서 PR 열기 · Reviewers 에 짝 지정
  B->>GH: Files changed 에서 줄에 코멘트
  B->>GH: Review changes → Request changes
  A->>GH: 고쳐서 같은 브랜치에 푸시 · 코멘트에 답
  A->>GH: Re-request review
  B->>GH: Review changes → Approve
  A->>GH: Merge
```

**그림 7.** 짝 리뷰의 순서. 위에서 아래로 읽는다.

1. **초대**: 저장소 Settings → Collaborators → Add people 에서 짝의 아이디를 넣는다. 짝은 메일의 초대를 수락한다.
2. **작성자**: 최신 `main` 에서 새 브랜치를 만든다(`git switch main` → `git pull` → `git switch -c docs/self-intro`). README **맨 아래에** 자기소개 두세 줄을 넣고, 실습 1 의 3)~5) 처럼 커밋·푸시해 PR 을 연다. 오른쪽 **Reviewers** 에서 짝을 고른다.
3. **리뷰어**: Files changed 에서 줄 번호 옆 **+** 를 눌러 코멘트를 단다(§14 의 좋은 코멘트 조건을 지켜서). 오른쪽 위 **Review changes** → **Request changes** → Submit.
4. **작성자**: 내 컴퓨터에서 고쳐 `git add` → `git commit` → `git push` (이미 `-u` 를 했으므로 `git push` 만). 코멘트에 무엇을 고쳤는지 답하고, Reviewers 옆 🔄 로 다시 리뷰를 요청한다.
5. **리뷰어**: 다시 보고 **Approve**.
6. **작성자**: 머지하고 Delete branch. 내 컴퓨터에서 `git switch main` → `git pull` → `git branch -d docs/self-intro` 로 정리한다. (이 정리를 건너뛰면 실습 3 의 화면이 문서와 달라진다.)

참고: 내 PR 은 내가 승인할 수 없다. 그래서 혼자서는 이 실습을 할 수 없다.

## 9. 머지 방식 세 가지

머지 버튼 옆 ▾ 를 누르면 세 가지가 나온다. 같은 상황(`main` 에 A·B 가 있고, 브랜치에 C·D 를 쌓음)에서 결과가 어떻게 다른지 보자.

**① Create a merge commit — 그대로 두고 합치는 커밋을 하나 더 만든다**

```mermaid
gitGraph
  commit id: "A"
  commit id: "B"
  branch feature
  commit id: "C"
  commit id: "D"
  checkout main
  merge feature id: "M (머지 커밋)"
```

**그림 8.** `main` 에 C, D 와 머지 커밋 M 이 남는다. 브랜치에서 갈라졌다 합쳐진 모양이 이력에 보인다.

**② Squash and merge — 브랜치의 변경을 커밋 하나로 뭉쳐서 올린다**

```mermaid
gitGraph
  commit id: "A"
  commit id: "B"
  commit id: "S (C+D 를 하나로)"
```

**그림 9.** 머지 뒤 `main` 의 모습. 그림 8 의 feature 브랜치(C, D)는 `main` 에 연결되지 않고, 그 변경을 합친 새 커밋 S 하나만 생긴다. C, D 는 PR 페이지에는 남는다.

**③ Rebase and merge — 브랜치의 커밋을 `main` 끝에 하나씩 새로 만들어 붙인다**

```mermaid
gitGraph
  commit id: "A"
  commit id: "B"
  commit id: "C' (C 와 내용 같음, ID 다름)"
  commit id: "D' (D 와 내용 같음, ID 다름)"
```

**그림 10.** 머지 뒤 `main` 의 모습. 그림 8 의 C, D 를 본떠 새 커밋 C′, D′ 를 만들어 B 뒤에 붙인다. 갈라진 흔적 없이 일직선이 되고, 내용은 같지만 ID 가 다르다.

| 방식 | `main` 에 생기는 커밋 | 좋은 점 | 주의 |
|---|---|---|---|
| ① Merge commit | C, D + 머지 커밋 1개 | 작업 과정이 그대로 남는다 | "오타 수정" 같은 자잘한 커밋도 다 들어간다 |
| ② Squash | 새 커밋 1개 | PR 하나 = 커밋 하나. 이력이 짧고, 되돌리기도 커밋 하나만 되돌리면 된다 | 커밋 메시지는 보통 PR 제목이 된다 → 제목을 잘 써야 한다 |
| ③ Rebase | C′, D′ (새 ID) | 일직선 이력, 커밋 단위 보존 | 한 PR 의 커밋이 여러 개로 흩어져 남는다. 어디까지가 한 PR 인지 이력만으로는 보이지 않는다 |

**ID 가 새로 생기면 무엇이 달라지나** (②, ③ 공통): 내 컴퓨터의 브랜치에 있는 C, D 와 `main` 의 새 커밋은 Git 이 보기에 서로 다른 커밋이다. 그래서

- 머지 뒤 `git branch -d` 가 "not fully merged" 라며 거부할 수 있다. PR 이 머지된 것을 확인했으면 `-D` 로 지운다.
- 머지된 브랜치를 계속 쓰면 다음 PR 에서 충돌이 난다. **머지된 브랜치는 지우고, 다음 작업은 최신 `main` 에서 새 브랜치로 시작한다.**

**무엇을 고르나**: 정답은 없고 팀이 하나로 정한다. 처음 정하는 팀에는 **Squash** 를 권한다. 커밋을 자잘하게 해도 `main` 이 깔끔하고 되돌리기가 쉽다. 커밋 하나하나를 의미 있게 다듬는 팀은 ① 이나 ③ 을 쓴다.

참고: 내 컴퓨터의 `git merge` 는 갈라진 적이 없으면 머지 커밋 없이 이름표만 앞으로 옮긴다(fast-forward). GitHub 의 ① 버튼은 항상 머지 커밋을 만든다.

## 10. 충돌

두 브랜치가 **같은 곳**을 서로 다르게 고치면 Git 이 어느 쪽을 택할지 정하지 못한다. 이것이 충돌이다. 대표적인 경우는 같은 파일의 같은 줄이고, 바로 붙어 있는 줄을 각자 고치거나, 한쪽은 고치고 한쪽은 지운 경우에도 생긴다. 이미지 같은 바이너리 파일은 줄 단위로 합칠 수 없어 한쪽을 통째로 골라야 한다.

PR 화면에 **"This branch has conflicts that must be resolved"** 가 뜨면 머지 버튼이 잠긴다. 그때 이 절을 쓴다.

```mermaid
flowchart TD
  A["PR 에 충돌 표시"] --> B["git fetch origin<br/>git merge origin/main"]
  B --> C["CONFLICT 메시지<br/>파일 안에 충돌 표시가 생김"]
  C --> D["파일을 열어 남길 내용으로 고치고<br/>표시 세 줄을 지운다"]
  D --> E["git add 파일<br/>git commit --no-edit<br/>git push"]
  E --> F["PR 의 충돌 표시가 사라짐"]
  C -->|"자신이 없으면"| G["git merge --abort<br/>(머지 시작 전으로 되돌림)"]
```

**그림 11.** 충돌을 푸는 순서. 위에서 아래로 읽는다. 오른쪽 갈래는 포기하고 되돌아가는 길이다.

### 실습 3 — 일부러 충돌을 만들고 풀기

1. **`main` 을 바꾼다 (팀원 역할)**: GitHub 웹에서 `main` 의 README.md 를 열고 연필 아이콘 → 첫 줄 제목을 `# pr-practice (main 에서 수정)` 으로 바꿔 Commit changes.
2. **내 브랜치에서 같은 줄을 다르게 바꾼다**:

```bash
# 주의: 여기서는 git pull 을 하지 않는다. 1번의 변경을 받아 버리면 충돌이 생기지 않는다.
git switch main
git switch -c docs/change-title
# README.md 첫 줄을 "# pr-practice (내 브랜치에서 수정)" 으로 바꾸고 저장
git add README.md
git commit -m "docs: 제목 수정"
git push -u origin docs/change-title
# 웹에서 PR 을 연다 → 충돌 표시가 뜬다
```

3. **푼다**:

```bash
git fetch origin               # GitHub 의 최신 상태를 받아만 온다
git merge origin/main          # main 의 변경을 내 브랜치에 합친다
#   → CONFLICT (content): Merge conflict in README.md
#   → Automatic merge failed; fix conflicts and then commit the result.
git status                     # "You have unmerged paths" 와 포기하는 방법이 나온다
```

README.md 를 열면 이렇게 되어 있다.

```text
<<<<<<< HEAD
# pr-practice (내 브랜치에서 수정)
=======
# pr-practice (main 에서 수정)
>>>>>>> origin/main
```

- `<<<<<<< HEAD` 와 `=======` 사이가 **내 브랜치**의 내용이다.
- `=======` 와 `>>>>>>> origin/main` 사이가 **`main`** 의 내용이다.
- 한쪽을 고르거나, 둘을 섞어 새로 써도 된다. 결정했으면 표시 세 줄(`<<<<<<<`, `=======`, `>>>>>>>`)을 지운다.

```bash
git add README.md
git commit --no-edit           # 준비된 머지 메시지를 그대로 쓴다 (편집기가 열리지 않는다)
git push
```

PR 로 돌아가면 충돌 표시가 사라져 있다. Commits 탭에 "Merge remote-tracking branch 'origin/main' …" 커밋이 하나 늘어난 것이 방금 한 일이다. 이제 PR 을 머지하고, 실습 1 의 7) 처럼 정리한다(`git switch main` → `git pull` → 브랜치 삭제).

충돌 블록이 여러 개이거나 한쪽이 여러 줄일 수도 있다. 읽는 법은 같다. 블록마다 결정하고, 저장하기 전에 파일에서 `<<<<<<<` 를 검색해 남은 표시가 없는지 확인한다. `git merge --abort` 로 포기했다면 PR 의 충돌은 그대로 남아 있으므로 나중에 같은 순서로 다시 한다.

알아 둘 것:

- **`git pull origin main` 한 줄로 하지 않는 이유**: 최근 Git 은 두 브랜치가 갈라져 있으면 `fatal: Need to specify how to reconcile divergent branches` 로 멈춘다. `git pull --no-rebase origin main` 이라고 쓰면 결과는 같다. 다만 충돌 표시의 끝 줄에 `origin/main` 대신 긴 커밋 ID 가 나온다.
- 팀이 rebase 로 가져오기로 정했다면 표시의 위아래가 반대가 된다(`HEAD` 쪽이 `main`). 팀 규칙을 먼저 확인한다.
- 간단한 충돌은 PR 화면의 **Resolve conflicts** 버튼으로 웹에서 풀 수도 있다.
- 충돌을 푼 뒤에는 프로그램이 여전히 도는지 확인한다. 표시만 지우고 내용이 틀리는 일이 잦다.

## 11. 자동 검사와 브랜치 보호

저장소에 검사 설정(GitHub 에서는 `.github/workflows/` 아래의 파일)이 **있으면**, PR 을 열거나 커밋을 푸시할 때마다 테스트·빌드·코드 스타일 검사가 자동으로 돈다. 설정이 없으면 아무것도 돌지 않고 Checks 탭은 비어 있다(실습 저장소가 그렇다).

검사 결과는 기본적으로 **알려 주기만** 한다. 빨간 X 가 떠도 머지 버튼은 눌린다. 머지를 실제로 막으려면 저장소 관리자가 **브랜치 보호**를 건다(Settings → Branches 또는 Rules).

```mermaid
flowchart LR
  P["PR 열림 /<br/>새 커밋 푸시"] --> K["세 가지를 따로 확인한다<br/>① 필수 검사가 모두 통과했는가<br/>② 필요한 수만큼 승인받았는가<br/>③ 충돌이 없는가"]
  K --> Q{"셋 다 '예' 인가"}
  Q -->|"예"| G["머지 가능"]
  Q -->|"하나라도 아니오<br/>(검사가 아직 도는 중 포함)"| B["머지 버튼 잠김"]
  B -->|"고쳐서 푸시 · 리뷰 받기"| K
```

**그림 12.** 보호 규칙을 건 경우의 머지 조건. ①②③ 은 순서 없이 따로 확인된다(검사가 도는 동안 리뷰를 받을 수 있다). 규칙이 없는 저장소에서는 ③ 충돌만 머지를 막는다.

자주 쓰는 규칙:

| 규칙 | 효과 |
|---|---|
| PR 필수 | `main` 에 직접 푸시하면 거부된다. 반드시 PR 을 거친다 |
| 승인 N 명 필수 | 그 수만큼 Approve 가 있어야 머지된다 |
| 필수 검사 지정 | 고른 검사가 통과해야 머지된다 |
| 새 커밋이 오면 승인 무효 | 승인 뒤 몰래 내용을 바꾸는 것을 막는다 |

알아 둘 제약:

- 무료 개인 계정에서는 **공개 저장소**에만 보호 규칙이 적용된다(비공개 저장소는 유료 플랜이 필요하다).
- **저장소 관리자는 규칙을 우회할 수 있는 경우가 많다.** 내 저장소에서는 내가 관리자다. 기존 방식의 브랜치 보호는 "Do not allow bypassing the above settings" 를 켜지 않으면 관리자의 직접 푸시와 머지를 막지 않는다. 그래서 내 연습 저장소에 규칙을 걸고 시험하면 "안 막힌다"고 느낄 수 있다. 기본값은 설정 방식(기존 브랜치 보호 / Rulesets)에 따라 다르므로 화면에서 확인한다.
- 우회까지 막아 둔 혼자 쓰는 저장소에 "승인 1명 필수"를 걸면 스스로 머지를 못 하게 된다(내 PR 은 내가 승인할 수 없다).

## 12. 머지한 뒤에 일어나는 일

머지는 끝이 아니라 다음 단계의 시작이다.

```mermaid
flowchart LR
  M["PR 머지"] --> E["main 에 새 커밋"]
  E --> CI["main 에서 검사·빌드가 다시 돈다<br/>(설정한 경우)"]
  CI --> D["배포 (설정한 경우)"]
  M --> I["연결된 이슈가 자동으로 닫힌다<br/>(설명에 'Closes #12' 를 쓴 경우)"]
  D --> Q{"문제 발생?"}
  Q -->|"예"| RV["머지된 PR 의 Revert 버튼<br/>→ 되돌리는 새 PR 이 생긴다"]
  RV --> M
```

**그림 13.** 머지 뒤의 흐름. 되돌리기도 PR 로 한다.

- 머지 뒤에는 브랜치를 지운다(GitHub 의 Delete branch, 내 컴퓨터의 `git branch -d`).
- 팀원이 머지한 변경을 내 컴퓨터에 받으려면 `git switch main` → `git pull`.
- 머지된 PR 은 다시 열 수 없다. 고칠 것이 있으면 새 브랜치, 새 PR.

## 13. 남의 저장소에 기여하기 — 포크

오픈소스나 권한이 없는 동아리 저장소에는 직접 푸시할 수 없다. 이때는 저장소를 내 계정으로 **포크**하고, 내 포크에 올린 브랜치에서 원본으로 PR 을 보낸다.

```mermaid
sequenceDiagram
  participant U as 원본 저장소 (upstream)
  participant F as 내 포크 (origin)
  participant L as 내 컴퓨터
  U->>F: 1. Fork 버튼 (원본을 내 계정으로 복사)
  F->>L: 2. git clone
  L->>L: 3. 브랜치 만들고 커밋
  L->>F: 4. git push origin 브랜치
  F->>U: 5. PR (내 포크의 브랜치 → 원본의 main)
  U->>L: 6. 원본의 새 변경 받기 (git fetch upstream)
```

**그림 14.** 포크 기반 PR. 위에서 아래로 읽는다. 푸시는 내 포크(`origin`)로, PR 은 원본(`upstream`)으로 간다.

```bash
git clone https://github.com/내계정/프로젝트.git
cd 프로젝트
git remote add upstream https://github.com/원본계정/프로젝트.git   # 원본에 이름을 붙여 둔다
git switch -c fix/typo
# 수정 → git add → git commit
git push -u origin fix/typo
# 웹에서 PR 을 열 때 base repository 가 원본, head repository 가 내 포크인지 확인
```

원본의 최신 변경을 받을 때는 `git fetch upstream` → `git merge upstream/main` 이다(§10 의 `origin` 자리에 `upstream`). PR 을 보내기 전에 그 프로젝트의 CONTRIBUTING 문서를 읽는다.

팀 저장소라면 포크하지 않는다. Collaborator 로 초대받으면 같은 저장소에 브랜치를 바로 푸시할 수 있다(§8).

## 14. 좋은 PR, 좋은 리뷰

**좋은 PR 의 조건**

- 한 가지 목적만 담는다. 리뷰어가 15분 안에 볼 수 있는 크기가 좋다. 크면 쪼갠다.
- 제목은 무엇을 했는지, 설명은 왜 했는지와 어떻게 확인했는지를 쓴다.
- 올리기 전에 내 Files changed 를 먼저 훑어본다.

| | 나쁜 예 | 좋은 예 |
|---|---|---|
| 제목 | `update` | `로그인 실패 시 오류 문구가 안 보이는 문제 수정` |
| 설명 | (비어 있음) | 아래 |

```markdown
## 배경
비밀번호를 틀리면 화면에 아무 변화가 없어 사용자가 원인을 알 수 없었다. (Closes #12)

## 변경
- 로그인 응답이 401 이면 입력창 아래에 오류 문구를 보여 준다
- 문구는 messages.js 한 곳에서 관리한다

## 확인 방법
- 틀린 비밀번호로 로그인 → "아이디 또는 비밀번호가 올바르지 않습니다" 표시
- 단위 테스트 2개 추가 (`npm test` 통과)

## 스크린샷
(변경 전 / 후)
```

**좋은 리뷰 코멘트의 조건**

- 사람이 아니라 코드에 대해 말한다.
- 이유를 붙인다.
- 꼭 고쳐야 하는 것과 취향을 구분해 표시한다.

| 유형 | 나쁜 예 | 좋은 예 |
|---|---|---|
| 버그 지적 | "이건 틀렸어요" | "빈 목록이면 여기서 예외가 납니다. 길이 검사를 먼저 하면 어떨까요?" |
| 취향 | "이름이 별로네요" | "nit: `d` 보다 `days` 가 읽기 쉬울 것 같습니다. 안 바꿔도 됩니다" |
| 질문 | "왜 이렇게 했죠?" | "질문: 여기서 캐시를 쓰지 않은 이유가 있나요? 호출이 잦을 것 같아서요" |
| 칭찬 | (없음) | "이 테스트 덕분에 경계 조건을 이해하기 쉬웠습니다" |

`nit:` 은 "사소함, 안 고쳐도 됨"이라는 뜻으로 흔히 쓰는 표시다.

**작성자의 예절**

- 모든 코멘트에 답한다. 고쳤으면 "반영했습니다", 동의하지 않으면 이유를 쓴다.
- 리뷰가 시작된 뒤에는 이력을 덮어쓰는 강제 푸시(force push)를 피한다. 리뷰어가 어디까지 봤는지 잃는다.
- 준비가 덜 됐으면 초안 PR 로 열어 "아직 보지 않아도 된다"고 알린다.

## 15. 팀 규칙 예시

"팀에서 정한다"는 말이 막연하면 이 표에서 시작한다. 캡스톤 4인 팀을 가정한 예다.

| 항목 | 규칙 예 |
|---|---|
| 브랜치 이름 | `종류/짧은-설명` — `feat/login`, `fix/empty-list`, `docs/readme` |
| 커밋 메시지 | `종류: 한 줄 요약` — `feat: 로그인 화면 추가` |
| PR 크기 | 변경 400줄 이하를 목표로 한다. 넘으면 나눈다 |
| 리뷰 | 1명 승인 필수. 요청받으면 하루 안에 본다 |
| 머지 방식 | Squash and merge |
| 머지하는 사람 | 승인받은 뒤 작성자가 직접 |
| 머지 뒤 | 브랜치 삭제 (저장소 설정의 "Automatically delete head branches") |
| `main` | 직접 푸시 금지 (브랜치 보호: PR 필수) |

## 16. 자주 하는 실수

| 실수 | 결과 | 예방 · 대처 |
|---|---|---|
| `main` 에서 바로 작업 | PR 없이 올리게 된다 | 푸시 전이라면 그 자리에서 `git switch -c 새브랜치` 를 한다. 방금 한 커밋이 새 브랜치에도 들어 있으므로 그 브랜치를 푸시해 PR 을 열 수 있다. 내 컴퓨터의 `main` 에는 그 커밋이 남아 있으니 `git branch -f main origin/main` 으로 `main` 을 GitHub 의 상태로 되돌려 둔다(새 브랜치에 서 있는 상태에서 실행). 안 하면 나중에 `git pull` 이 멈출 수 있다 |
| 비밀번호·API 키를 커밋 | 푸시한 순간 유출된 것으로 봐야 한다. 커밋을 하나 더 얹어 지워도 이력에 남는다 | **키를 즉시 폐기하고 새로 발급한다.** 예방: 올리기 전 diff 확인, `.gitignore`(무시할 파일 목록. 이미 커밋된 파일에는 효과가 없다), GitHub 의 push protection |
| 거대한 PR | 아무도 제대로 못 본다 | 기능 단위로 나눈다 |
| 오래 묵힌 브랜치 | 충돌이 커진다 | 자주 `main` 을 가져온다 (§10) |
| 머지된 브랜치를 계속 사용 | 다음 PR 에 충돌·중복 커밋 | 머지되면 지우고 새 브랜치 |
| 리뷰 코멘트를 무시하고 머지 | 신뢰를 잃는다 | 답하거나 반영한 뒤 머지 |

## 17. 확인 문제

1. PR 을 연 뒤 리뷰어가 수정 요청을 했다. 고친 내용을 PR 에 반영하려면 무엇을 하는가? 새 PR 을 열어야 하는가?
2. 브랜치에 커밋 5개를 쌓고 Squash and merge 를 했다. `main` 에 커밋이 몇 개 생기는가? 그 뒤 `git branch -d` 가 거부됐다면 이유는 무엇인가?
3. 충돌 표시에서 `<<<<<<< HEAD` 와 `=======` 사이는 누구의 내용인가? (§10 의 방법으로 가져온 경우)
4. 자동 검사가 실패했는데 머지 버튼이 눌린다. 왜 그런가? 막으려면 무엇을 해야 하는가?
5. `main` 에 "PR 필수" 규칙이 걸려 있다. `git push origin main` 을 하면 어떻게 되는가?
6. 다음 코멘트를 §14 의 조건에 맞게 고쳐 써라: "변수 이름 왜 이래요?"

<details>
<summary>정답 보기</summary>

1. 같은 브랜치에 커밋을 추가해 푸시한다. PR 에 자동으로 붙는다. 새 PR 은 열지 않는다. 그 뒤 리뷰를 다시 요청한다.
2. 1개. Squash 가 만든 커밋은 내 브랜치의 5개와 ID 가 다른 새 커밋이라, Git 은 내 브랜치가 아직 합쳐지지 않았다고 본다. 머지를 확인했으면 `git branch -D`.
3. 내 브랜치(지금 작업 중인 브랜치).
4. 검사는 기본적으로 결과를 알려 주기만 한다. 브랜치 보호에서 그 검사를 필수로 지정해야 머지가 막힌다.
5. 거부된다. 브랜치를 만들어 PR 로 올려야 한다. 단, 관리자 우회를 막아 두지 않은 저장소에서 관리자는 통과한다(§11).
6. 예: "nit: `tmp2` 가 무엇을 담는지 이름만으로는 알기 어렵습니다. `filteredUsers` 는 어떨까요?"

</details>

## 18. 30초로 답하기

"PR 이 뭔가요?" 라는 질문에:

> "작업 브랜치의 변경을 기준 브랜치에 합쳐 달라는 요청입니다. Git 자체가 아니라 GitHub 같은 호스팅 서비스의 기능이고, GitLab 에서는 Merge Request 라고 합니다. 합치기 전에 변경을 줄 단위로 보여 주고, 리뷰와 자동 검사를 거치게 해서 기준 브랜치를 안전하게 유지하고 변경의 이유를 기록으로 남깁니다."

이어질 수 있는 질문과 찾아볼 곳:

| 질문 | 절 |
|---|---|
| merge, squash, rebase 는 어떻게 다른가요? | §9 |
| 충돌은 왜 생기고 어떻게 푸나요? | §10 |
| 리뷰에서 무엇을 보나요? | §14 |
| 머지했는데 문제가 생기면요? | §12 |

실습에서 만든 PR 의 주소를 남겨 두면 "직접 해 본 것"으로 말할 수 있다.

## 19. 한 장 요약 (치트시트)

```bash
git switch main && git pull              # 최신 main 에서 시작
git switch -c 종류/설명                   # 브랜치 만들기
git status                               # 수시로 확인
git add 파일 && git commit -m "종류: 요약"
git push -u origin 종류/설명              # 처음 한 번만 -u, 이후는 git push
# 웹: PR 열기 → 리뷰 → 머지 → Delete branch
git switch main && git pull              # 머지 결과 받기
git branch -d 종류/설명                   # 거부되면(squash·rebase 머지 뒤) 머지 확인 후 -D

# 충돌이 났을 때
git fetch origin && git merge origin/main
# 파일 고치고 표시 세 줄 삭제
git add 파일 && git commit --no-edit && git push
git merge --abort                        # 포기하고 되돌아가기
```
