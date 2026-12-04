# DEVOPS — 선착순 티켓팅 플랫폼 (관측 · DevOps/DevSecOps · SRE · 미들웨어)

**한 줄 소개**: 맥북 한 대(Apple M4 Max · 128GB)에 Tart VM 9대·쿠버네티스 3개 클러스터를 직접 만들고, 선착순 티켓팅·주문·결제·정산 서비스 7개를 올려 네 직무의 역량을 **실측과 도해**로 보이는 프로젝트다.

> 현재는 Phase 0~4 를 실행·검증했고 **Gate 2·Gate 4 는 FAIL** 이다. Phase 5(부하·카오스)는 **축소 실행**했고 Gate 5 독립 검증은 수행하지 않았다. 아래 표의 모든 수치는 [`PROGRESS.md`](./PROGRESS.md) 와 증빙 원문에서 읽은 값이다.

## 현재 상태

| Phase | 내용 | 결과 |
|---|---|---|
| 0 | 클러스터 구축 (VM 9대 · kubeadm · Cilium) | Gate 0 **PASS** |
| 1 | 데이터·메시징 HA (PostgreSQL · Redis Sentinel · Kafka) | Gate 1 **PASS** |
| 2 | 서비스 7개 빌드·테스트·배포 | Gate 2 **FAIL** — Trivy CRITICAL 이미지당 2건(Spring Framework 6.2, 개발 단계로 이월). 테스트 단위 35/35 · 통합 23/23 |
| 3 | DevSecOps · GitOps | Gate 3 **PASS** — 카나리 자동 롤백 20.2~21.9 s(불량 유형 1종 한정) |
| 4 | 5-Pillar 관측 | Gate 4 **FAIL** — Tempo OOM(조치 후 재검증 전) · 트레이스가 Kafka 경계에서 끊김 |
| 5 | 부하 · 카오스 · MTTR | **축소 실행 완료, Gate 5 독립 검증 미수행** — PG primary 종료 3회 쓰기 중단 20.31 / 23.18 / 20.27 s(유실 0) · **Redis 페일오버 중 초과판매 214건 재현**(재고 600 → PAID 814) · 선착순 성공 TPS 12.15(목표 미달, 503 이 72%). 읽기 RPS·HPA·soak·E1/E2/E5/E6 은 미실행. [`sre/reports/`](./sre/reports/README.md) |
| 6 | 포트폴리오 | 보고서 [`portfolio/README.md`](./portfolio/README.md) — Phase 5 결과 반영 완료 |
| 계획 밖 | 호스트 슬립으로 VM 9대 약 15분 정지 (TS-046) | 해결 — wake 후 노드 9분 · prod 15분 · dev 20분 · 완전 정상화 34분, 데이터 유실 없음, 수동 조치 4건 |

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
