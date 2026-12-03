---
description: Sync verified measurements, Mermaid diagrams, and real troubleshooting logs from PROGRESS.md and sre/ into portfolio/ and rebuild Marp PDF/HTML/PPTX.
---

# Update Portfolio from Verified Results

다음 규칙에 따라 `portfolio/` 산출물을 최신화하십시오:

1. **실측 데이터만 반영**: `PROGRESS.md`, `sre/reports/`, `sre/runbooks/`에서 **실측 완료된 수치와 트러블슈팅만** 추출한다. 미측정 항목은 `(미측정)`으로 두거나 제외한다.
2. **도해화 우선 (Diagram-First)**: `portfolio/README.md`와 `portfolio/slides.md`의 아키텍처, 트랜잭션 흐름(CQRS/Lua/Outbox/Saga), 5-Pillar 관측, 장애 복구 과정을 Mermaid 및 시각 블록 도해로 표현한다.
3. **4-Role Lens 유지**: Observability · DevOps/DevSecOps · SRE · Middleware 4대 직무별 어필 포인트와 STAR 카드를 최신 수치로 동기화한다.
4. **빌드 & 검증**:
   - `marp --html portfolio/slides.md -o portfolio/IaC_Apple_Silicon_Portfolio.html`
   - `marp --html --pdf portfolio/slides.md -o portfolio/IaC_Apple_Silicon_Portfolio.pdf`
   - `python3 portfolio/generate_ppt.py` (존재 시)
   - PDF 페이지 수 == `slides.md` 슬라이드 수 일치 확인, 마크다운 링크 전수 검증(오류 0건).
5. 완료 후 변경 내역과 검증 결과를 보고하고 커밋/푸시 여부를 사용자에게 확인받는다.
