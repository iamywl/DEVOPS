# DEVOPS — 선착순 티켓팅 플랫폼 (관측 · DevOps/DevSecOps · SRE · 미들웨어)

**한 줄 소개**: 맥북 한 대(Apple M4 Max · 128GB)에 Tart VM 9대·쿠버네티스 3개 클러스터를 직접 만들고, 선착순 티켓팅·주문·결제·정산 서비스 7개를 올려 네 직무의 역량을 **실측과 도해**로 보이는 프로젝트다.

> 클러스터 실측은 2026-12-06(앱 0.2.7) 기준이고, 2026-12-22 에 금액 검증·요청 제한 수정과 배포 중 503 제거를 dev·prod 에 배포했다(0.2.9)([`PROGRESS.md`](./PROGRESS.md) §3-8-5).
>
> 현재(Gate 판정은 2026-12-06 앱 0.2.7 기준, 배포는 0.2.9)는 Gate 0·1·2·3·4 가 **PASS**, **Gate 5 는 독립 검증 3회(12-05, 12-06 오전·오후) 모두 FAIL** 이다(원래 목표 유지). 정합성은 통과했고 처리량 목표가 미달이다. 아래 표의 모든 수치는 [`PROGRESS.md`](./PROGRESS.md) 와 증빙 원문에서 읽은 값이다.

## 현재 상태

| Phase | 내용 | 결과 |
|---|---|---|
| 0 | 클러스터 구축 (VM 9대 · kubeadm · Cilium) | Gate 0 **PASS** |
| 1 | 데이터·메시징 HA (PostgreSQL · Redis Sentinel · Kafka) | Gate 1 **PASS** |
| 2 | 서비스 7개 빌드·테스트·배포 | Gate 2 **PASS**(2026-12-05 재검증) — Spring Boot 4 마이그레이션 후 서비스 이미지 Trivy CRITICAL 0 · HIGH 0(당시). 2026-12-22 재스캔: 0.2.7 CRITICAL 1 → 0.2.9 CRITICAL 0 · HIGH 5. 테스트 단위 61 · 통합 108(합 169, 건너뜀 4), 실패 0(2026-12-22) |
| 3 | DevSecOps · GitOps | Gate 3 **PASS** — 카나리 자동 롤백 0.1.x 20.2~21.9 s → 0.2.5 재측정 8.4~14.3 s(카나리 Ready 이후 주입 한정) |
| 4 | 5-Pillar 관측 | Gate 4 **PASS**(2026-12-05 재검증) — Tempo limit 2Gi 재시작 0, Kafka 경계 trace 40/40 연결, 대시보드 쿼리 107 · 빈 결과 0 · 규칙 58. 알림 외부 발송 없음 |
| 5 | 부하 · 카오스 · MTTR | Gate 5 **FAIL**(12-05, 12-06 오전, 12-06 오후 재검증 모두 FAIL, 원래 목표 기준) — 쓰기 **49~87 TPS**(목표 500~1,000, 동기복제 유지 결정) · 읽기 p95 **81~105 ms**(목표 < 50 ms 미달) · 3,500 RPS 503 7.71%(1회)·5,000 미측정 · HPA 연쇄 부분 입증. **개선**: 2,000 RPS 503 37.28% → **0건**(p95 중앙 2,630.6 → 90.2 ms, TS-129), HPA 03 503 20.80% → 3.36%. **통과**: 초과판매 0 · 중복결제 0 · 원장 0.00, PG 종료 쓰기 중단 24.36 / 24.28 / 27.29 s(0.2.7; 0.1.x 20.31 / 23.18 / 20.27 s), WAS kill 5.6~8.2 s. [`sre/reports/`](./sre/reports/README.md) |
| 6 | 포트폴리오 | 보고서 [`portfolio/README.md`](./portfolio/README.md) · 슬라이드 [`portfolio/slides.md`](./portfolio/slides.md)(30장, PDF·HTML·PPTX) · 발표 덱 모음 [`HUMAN/`](./HUMAN/README.md) — 2026-12-23(앱 0.2.9) 반영. Gate 6 **ALL PASS**(조건부: PowerPoint·Keynote 화면 미확인, LibreOffice 로는 전 쪽 확인) |
| 계획 밖 | 호스트 슬립으로 VM 9대 약 15분 정지 (TS-046, 12-05 08:55 에 1회 더 — 자동 복구) · 작업자 실수 2건: 3,500 RPS 측정 중 노드 OOM(TS-127, 해당 측정 무효), 생성기 `--set` 옵션 누락으로 03 1차 노드 OOM(TS-130, 해당 실행 무효) | 해결 — wake 후 노드 9분 · prod 15분 · dev 20분 · 완전 정상화 34분, 데이터 유실 없음, 수동 조치 4건 |

## 아키텍처

```mermaid
flowchart LR
    U["호스트 / k6"] -->|"NodePort 30843"| P
    subgraph P["prod 클러스터"]
        S["서비스 7개<br/>edge · queue · catalog · inventory<br/>order-payment · ledger · audit"]
        D[("PostgreSQL 3 · Redis Sentinel · Kafka 3")]
        S --> D
    end
    subgraph V["dev 클러스터"]
        DS["서비스 7개 · replicas 1"]
    end
    subgraph PL["platform 클러스터"]
        T["Prometheus · Grafana · Loki · Tempo<br/>레지스트리 · ArgoCD · Vault · 백업 S3"]
    end
    P -. "메트릭 · 로그 · 스팬" .-> T
    V -. "메트릭 · 로그 · 스팬" .-> T
    T -. "이미지 · Sync" .-> P
```

**Figure 1** — 서비스와 데이터는 `dev`·`prod`, 공용 도구는 `platform` 에 한 번만 설치했고 클러스터 사이는 고정 NodePort 로 잇는다(상세: [`portfolio/README.md`](./portfolio/README.md) §2).

## 문서 지도

| 읽고 싶은 것 | 문서 |
|---|---|
| **결과 보고서** (실측 · 캡처 · 트러블슈팅 심층) | [`portfolio/README.md`](./portfolio/README.md) |
| 지금 어디까지 했나 · 전체 실측표 | [`PROGRESS.md`](./PROGRESS.md) |
| 접속 · 켜고 끄기 · 처음부터 구축 | [`HOWTOUSE.md`](./HOWTOUSE.md) |
| 개념부터 배우는 교재 | [`edudoc/`](./edudoc/README.md) |
| 계약(포트 · 네임스페이스 · 토픽) | [`CONTRACTS.md`](./CONTRACTS.md) |
| 트러블슈팅 전체 · 알려진 한계 | [`docs/troubleshooting/`](./docs/troubleshooting/README.md) · [`docs/known-limitations.md`](./docs/known-limitations.md) |
| Phase 5 준비물 · 실측 결과 | [`sre/`](./sre/README.md) · [`sre/reports/`](./sre/reports/README.md) |
