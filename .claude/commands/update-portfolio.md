---
description: Invoke portfolio-architect to sync verified results into portfolio/ and rebuild DEVOPS_Portfolio PDF/HTML/PPTX.
---

# Update Portfolio from Verified Results

**`portfolio-architect`** 서브에이전트(`.claude/agents/portfolio-architect.md`)를 호출하여 `portfolio/` 산출물을 갱신한 뒤, **`gate-verifier`**로 최종 검증하십시오.

## 필수 규칙
1. **실측 데이터만 사용**: `PROGRESS.md`, `sre/reports/`, `sre/runbooks/`에 기록된 검증 수치와 실제 트러블슈팅만 반영한다.
2. **도해화 우선 (Diagram-First)**: Mermaid 및 시각적 블록 다이어그램으로 아키텍처, CQRS/Lua/Outbox/Saga, 5-Pillar 관측, Chaos MTTR을 표현한다.
3. **출력 파일명**:
   - `portfolio/README.md`
   - `portfolio/slides.md` → `portfolio/DEVOPS_Portfolio.html` & `portfolio/DEVOPS_Portfolio.pdf`
   - `portfolio/generate_ppt.py` → `portfolio/DEVOPS_Portfolio.pptx`
4. **검증**: PDF 페이지 수 == `slides.md` 슬라이드 수(오버플로우 0건), 모든 마크다운 링크 오류 0건 확인 후 사용자에게 보고한다.
