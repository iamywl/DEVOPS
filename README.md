# DEVOPS — 선착순 티켓팅 플랫폼 (관측 · DevOps/DevSecOps · SRE · 미들웨어)

**한 줄 소개**: 맥북 한 대(Apple M4 Max · 128GB)에 Tart VM 9대·쿠버네티스 3개 클러스터를 직접 만들고, 선착순 티켓팅·주문·결제·정산 서비스 7개를 올려 네 직무의 역량을 **실측과 도해**로 보이는 프로젝트다.

**지금 상태 (2026-12-23)**: 7단계 중 6단계가 통과했고 **Gate 5(부하 목표)는 FAIL** 이다. 돈과 좌석은 맞았지만 처리량이 목표에 못 미친다. 운영 버전은 주문 0.2.15 · 재고 0.2.14 · 게이트웨이 0.2.13 · 나머지 0.2.11 이다. 클러스터 VM 은 꺼 두었고 디스크는 남아 있다([켜는 법](./HOWTOUSE.md)).

```mermaid
flowchart LR
  G0["0 클러스터<br/>PASS"] --> G1["1 데이터 HA<br/>PASS"] --> G2["2 서비스 7개<br/>PASS"] --> G3["3 DevSecOps<br/>PASS"] --> G4["4 관측<br/>PASS"] --> G5["5 부하·장애<br/>FAIL"] --> G6["6 포트폴리오<br/>조건부 PASS"]
  classDef ok fill:#d5f5e3,stroke:#1e8449,color:#1f2933
  classDef no fill:#fadbd8,stroke:#c0392b,color:#1f2933
  class G0,G1,G2,G3,G4,G6 ok
  class G5 no
```

**Figure 1** — 단계별 완료 검사(Gate). Gate 6 의 조건은 발표 화면을 실제 프로그램에서 확인하지 못한 것이다. 지금 목표는 Google Slides 이고 아직 열어 보지 않았다. 근거: [`PROGRESS.md`](./PROGRESS.md).

## 무엇을 확인했나

| 질문 | 결과 | 목표 | 판정 |
|---|---|---|---|
| 좌석을 더 팔거나 두 번 결제했나 | 초과판매 0 · 중복결제 0 · 장부 차이 0원 | 0 | PASS |
| DB 주 서버가 죽으면 얼마나 멈추나 | 27.0~33.1초(3회 중 1회 초과) | 30초 미만 | 부분 |
| 불량 배포를 스스로 되돌리나 | 6.4~9.6초 | 60초 미만 | PASS |
| 이미지에 심각한 취약점이 있나 (서비스 7개) | CRITICAL 0 · HIGH 0 | 0 | PASS |
| 주문을 초당 몇 건 처리하나 | 현재 배포본 178.1 / 200.4 TPS (낮 측정 207.4 / 206.4) | 500 이상 | **FAIL** |
| 조회가 빠른가 (Nginx 캐시 끔, 2,000 RPS) | p95 47~189 ms | 50 ms 미만 | **FAIL** |
| 서비스 7개가 함께 늘어나나 | 한 시험에서 최대 6개 | 7개 | **FAIL** |

과부하 시험 중에는 끊긴 주문 301건이 남았고, 같은 요청을 재시도해 좌석과 장부를 맞췄다. 그 뒤 자동 환불을 만들어 배포했다. 서버를 일부러 죽여 끊긴 주문 11건이 모두 환불되거나 완료되는 것을 확인했다([실험](./sre/reports/e7-refund-drill/README.md)). 환불 수정으로 처리량이 낮아졌다고 볼 근거는 없다(전 185.4 / 194.4, 후 178.1 / 200.4 TPS, [비교](./sre/reports/02-write-refund-fix/README.md)). 복구·롤백·조회는 12-23 오전 버전의 값이다.

### 쓰기: 12 → 207 TPS, 남은 벽은 맥의 CPU

![쓰기 처리량 변화: 12.15, 138.9, 192.7과 238.8, 207.4와 206.4 TPS. 목표는 500](./portfolio/figures/chart-write-progress.png)

**Figure 2** — 정상 주문을 장애로 세던 차단기를 고쳐 크게 올랐다. 그다음 벽은 맥의 CPU 다. 부하 중 유휴가 0~2% 였다. 이 맥에서 500 이 어렵다는 것은 추정이고, CPU 만 바꿔 본 시험은 없다. 최초 측정은 부하 조건이 다르다. 근거: [쓰기](./sre/reports/02-write-0.2.13/README.md) · [CPU](./sre/reports/02-write-host-cpu/README.md).

### 자동 확장: 6개까지 늘고 메모리가 바닥났다

![두 시험의 서비스별 파드 수 변화. 11:03 시험은 6개, 11:22 시험은 5개가 늘었다](./portfolio/figures/chart-hpa-scale.png)

**Figure 3** — 두 시험에서 늘어난 서비스가 다르다. 11:22 시험에서 서버 메모리가 부족해져 DB 와 Kafka 일부가 재시작했고, 부하를 더 올리지 않기로 했다. 근거: [보고서](./sre/reports/03-hpa-node-memory/README.md).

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

**Figure 4** — 서비스와 데이터는 `dev`·`prod`, 공용 도구는 `platform` 에 한 번만 설치했고 클러스터 사이는 고정 NodePort 로 잇는다(상세: [`portfolio/README.md`](./portfolio/README.md) §2).

## 주문 한 건이 지나는 길

```mermaid
sequenceDiagram
  participant U as 사용자
  participant G as 게이트웨이
  participant O as 주문·결제
  participant I as 재고
  participant K as Kafka
  participant L as 정산
  U->>G: 주문 (입장 토큰 + 멱등키)
  G->>O: 토큰 확인 후 전달
  O->>I: 좌석 잡기
  I-->>O: 예약
  O->>O: 결제 (모의)
  O->>I: 좌석 확정
  O->>O: 주문과 이벤트를 한 트랜잭션에 저장
  O-->>U: 201
  O->>K: 주문 완료 이벤트
  K->>L: 장부 기록 (중복 제거)
```

**Figure 5** — 끝난 주문을 같은 멱등키로 다시 보내면 지난 결과를 돌려준다. 확정에 실패하면 환불하고, 정원 초과가 아니면 좌석을 돌려놓는다. 결제 뒤 끊긴 주문은 재시도하면 완료되거나 환불되고, 재시도하지 않으면 15분 뒤 자동으로 환불된다([TS-146](./docs/troubleshooting/README.md)).

## 이미지가 배포되는 길

```mermaid
flowchart LR
  E["외부 저장소"] -->|"버전을 바꿀 때만"| B["로컬 기본 이미지 2개"]
  B --> C["서비스 7개 빌드<br/>컴파일은 네트워크 없이"] --> T{"Trivy<br/>CRITICAL 0?"}
  T -->|"예"| R["로컬 레지스트리"] --> A["ArgoCD<br/>수동 Sync"] --> P["dev · prod"]
  T -->|"아니오"| X["중단"]
  style X fill:#fadbd8,stroke:#c0392b
```

**Figure 6** — 빌드 재료는 로컬에 둔다([TS-142](./docs/troubleshooting/README.md)). 사용법: [`services/README.md`](./services/README.md).

## 문서 지도

```mermaid
flowchart TB
  R["README"] --> G["<b>처음이다</b><br/>docs/guide/ 역할별 안내"]
  R --> A["결과가 궁금하다"] & B["직접 돌려 본다"] & C["배우고 싶다"]
  A --> A1["portfolio/ 보고서"] & A2["HUMAN/ 독자별 덱 · 참고 문서"] & A3["PROGRESS.md 전체 실측"]
  B --> B1["HOWTOUSE.md"] & B2["CONTRACTS.md"]
  C --> C1["edudoc/ 교재"] & C2["docs/troubleshooting/"]
```

| 읽고 싶은 것 | 문서 |
|---|---|
| **처음 읽는 사람**: 역할별 쉬운 글 7편, 전문가용 심화 6편 | [`docs/guide/`](./docs/guide/README.md) |
| **결과 보고서** (실측 · 캡처 · 트러블슈팅 심층) | [`portfolio/README.md`](./portfolio/README.md) |
| 지금 어디까지 했나 · 전체 실측표 | [`PROGRESS.md`](./PROGRESS.md) |
| 접속 · 켜고 끄기 · 처음부터 구축 | [`HOWTOUSE.md`](./HOWTOUSE.md) |
| 개념부터 배우는 교재 | [`edudoc/`](./edudoc/README.md) |
| 계약(포트 · 네임스페이스 · 토픽) | [`CONTRACTS.md`](./CONTRACTS.md) |
| 트러블슈팅 전체 · 알려진 한계 | [`docs/troubleshooting/`](./docs/troubleshooting/README.md) · [`docs/known-limitations.md`](./docs/known-limitations.md) |
| Phase 5 준비물 · 실측 결과 | [`sre/`](./sre/README.md) · [`sre/reports/`](./sre/reports/README.md) |
| **처음 보는 사람용 PPT** (동기 · 배경 지식 · 구조 · 해결책 · 발견) | [`HUMAN/00-start-here.pptx`](./HUMAN/00-start-here.pptx) |
| **기술 배경지식 PPT** (컨테이너 · 쿠버네티스 · Redis · Kafka · 배포 · 보안 · 관측) | [`HUMAN/07-tech-background.pptx`](./HUMAN/07-tech-background.pptx) |
| **참고 문서 14편과 모든 문서 목록** (API · 이벤트 · 데이터 · 상태 · 설정 · 시험 · 설계 결정 · 증상별 찾기 · FAQ · 서비스 상세 · 경보 사전 · 저장소 장애 · 설치 · 남은 일) | [`HUMAN/docs/`](./HUMAN/docs/README.md) |
| **독자별 PPT** (5분 요약 · 입문자 · 백엔드 · 운영자 · 면접 · 심화 5종 · 직무별) | [`HUMAN/`](./HUMAN/README.md) · [버전 기록](./HUMAN/VERSIONS.md) |
| **남은 문제와 다음 할 일** | [`docs/open-issues.md`](./docs/open-issues.md) |
| 재기동 · 백업 복원 훈련 자동화 | [`infra/ops/`](./infra/ops/README.md) |
| 가장 최근 작업 기록 | [`docs/reports/worklog-2026-12-23.md`](./docs/reports/worklog-2026-12-23.md) |
