---
description: Invoke portfolio-architect to sync verified results into portfolio/ and rebuild DEVOPS_Portfolio PDF/HTML/PPTX.
---

# Update Portfolio from Verified Results

**`portfolio-architect`** 를 불러 `portfolio/` 산출물을 갱신한 뒤 **`gate-verifier`** 로 Gate 6 을 검증한다.

```mermaid
flowchart LR
    F["git fetch · PROGRESS.md 재확인"] --> P["portfolio-architect<br/>원본 수정 → build.sh"]
    P --> D["메인 세션: diff 확인"]
    D --> G["gate-verifier (Gate 6)"]
    G --> U["사용자 보고"]
```

## 규칙

1. **시작 전에 원격과 `PROGRESS.md` 를 다시 읽는다.** 묵은 체크아웃으로 쓴 덱이 `main` 에 들어갔던 일이 있다(`docs/discussion/2026-12-22-stale-docs/README.md`).
2. **검증된 수치만 옮긴다.** 출처는 `PROGRESS.md` 이고, 원본은 `sre/reports/` · `docs/evidence/` 다. FAIL 은 FAIL 로, 미측정은 미측정으로 쓴다.
3. **도해 우선.** 아키텍처, 트랜잭션 흐름, 관측 상관관계, 복구 과정은 Mermaid 로 그린다.
4. **산출물은 빌드로 만든다.** `portfolio/build.sh`(통합 덱)와 `portfolio/roles/build.sh`(직무별 덱)로 재생성하고, 생성물을 손으로 고치지 않는다.
5. **검증**: PDF 쪽수 == 슬라이드 수, 링크·앵커 오류 0, 수치와 문맥이 `PROGRESS.md` 와 일치. PPTX 를 실제로 열어 보지 않았으면 그 항목은 미검증으로 보고한다.
