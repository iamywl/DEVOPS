# 선착순 티켓팅 플랫폼 — 4개 직무 포트폴리오 보고서

> 대상: 맥북 한 대(Apple M4 Max · 128GB) 위에 직접 만든 쿠버네티스 3개 클러스터와 그 위의 서비스 7개.
> 기준일: 2026-12-04 (Phase 0~4 실행·검증 완료분 + **Phase 5 축소 실행 결과**). Phase 5 는 계획의 일부만 실행했고 **Gate 5 독립 검증은 수행하지 않았다.**
> 읽는 법: 모든 절은 결론이 먼저다. 수치에는 증빙 링크와 한계 조건을 붙였다. 측정하지 않은 것은 "미측정", 실패는 "FAIL" 이라고 적었다.
> 수치 표기: **측정** = 실행 출력에서 읽은 값 · **목표/설정** = 계획서·매니페스트에 적힌 값(성과 아님) · **예시** = 설명용 가상 값.

---

## 0. 초록 (Abstract)

Tart VM 9대 위에 `platform`·`dev`·`prod` 클러스터 3개를 올리고, 선착순 티켓팅·주문·결제·정산 서비스 7개와 데이터 계층(PostgreSQL 3중화·Redis Sentinel·Kafka 3 브로커), 보안·GitOps 체인, 5-Pillar 관측 스택을 구축했다.
**Phase 5 에서 가장 중요한 발견**: Redis master 를 부하 중에 불능으로 만들자 Sentinel 이 2.8초 만에 승격했지만 **재고 600 에 PAID 주문 814건, 초과판매 214건이 실제로 발생했다**(한계 2 를 실험으로 재현; 동시성 테스트·평시 부하에서는 0 이었다). 반대로 PostgreSQL primary 를 3회 종료했을 때 쓰기 중단은 20.31 / 23.18 / 20.27 초(목표 30초 충족)였고 201 로 응답한 주문 148건은 하나도 유실되지 않았다. 게이트웨이 503 의 원인은 파드당 동시 25(bulkhead) 초과분으로 확증됐고, 이 때문에 선착순 부하에서 주문 시도의 72%(4,128건)가 503 이며 성공 TPS 는 12.15(목표 500 미달)였다.
**정합성**: 5개 부하 실행 모두 중복결제 0 · 원장 차이 0.00. 초과판매는 Redis 페일오버 실험에서만 나왔다. 결제 후 재고 확정이 실패해 "환불됐는데 좌석은 팔린" 주문(한계 5)은 부하에서 자연 발생했다(02 에서 15건, 1.5%).
**그 밖의 측정**: 단위 35/35 · 통합·동시성 23/23, 불량 카나리 자동 롤백 20.2~21.9초(6회), 금지 매니페스트 5종 5종 거부, 네트워크 정책 허용/차단 18/18, 최종 `smoke.sh prod` 38 PASS.
**실패로 남은 것**: **Gate 2 FAIL**(Trivy CRITICAL 이미지당 2건, 총 14건)과 **Gate 4 FAIL**(Tempo OOM CrashLoop, Kafka 경계 트레이스 단절). 최종 `verify.sh prod` 는 Kafka 라운드트립 1건이 FAIL 이다(부하로 커진 토픽을 20초 안에 못 읽는 검증 스크립트 한계, TS-056). **Gate 5 독립 검증은 수행하지 않았다.**
**미실행(축소 실행, 스크립트는 준비됨)**: 읽기 스파이크(RPS·p95·캐시 적중률)·HPA 연쇄·소크, 카오스 E1(WAS 파드 kill)·E2(카나리 지연)·E5(Kafka)·E6(Redis 고립)·PDB·NetworkChaos. 이들의 수치는 없다.
계획에 없던 사건도 기록했다. 노트북 덮개가 닫혀 VM 9대가 약 15분 멈췄고, wake 후 노드 9분 · prod 15분 · dev 20분 · 완전 정상화 34분이 걸렸으며 데이터 유실은 없었다(수동 조치 4건, 알림은 대부분 놓침).

---

> **후속 (2026-12-04 17:30 ~ 17:50)**: 아래 수치의 처리량 병목(게이트웨이 동시 제한 25)을 고쳤다. 게이트웨이 503 은 4,128 → 526 으로 줄었지만 선착순 성공은 985 → 405 로 **오히려 줄었다** — 병목이 재고 서비스의 DB 연결 풀로 옮겨갔기 때문이다. 정합성(초과판매·중복결제·원장 차이 0)은 유지됐다. 상세: [`docs/performance/bottleneck-analysis.md`](../docs/performance/bottleneck-analysis.md).

## 1. 한눈에 보는 결과

**결론**: 평시와 PostgreSQL 장애에서는 돈·재고 정합성이 유지됐지만, **Redis 페일오버에서는 초과판매 214건이 실제로 났고** 처리량은 게이트웨이 bulkhead 에 막혀 목표(500 TPS)의 2.4% 수준(12.15)이었다. Gate 2·4 는 FAIL 이고 Gate 5 는 독립 검증을 하지 않았다.

아래 Figure 1 이 이를 보여 준다.

```mermaid
flowchart LR
    subgraph OK["실측으로 확인됨"]
        A1["정합성 테스트 23/23 · 부하 5회<br/>중복결제 0 · 장부 차이 0"]
        A2["PG primary 종료 3회<br/>쓰기 중단 20.3~23.2 s · 유실 0"]
        A3["카나리 자동 롤백 20.2~21.9 s"]
        A4["금지 매니페스트 5/5 거부<br/>네트워크 정책 18/18"]
        A5["대시보드 5종 · 알림 규칙 45"]
        A6["호스트 슬립 복구 34분 · 유실 0"]
    end
    subgraph WARN["부분 확인 · 주의"]
        B1["트레이스 연결<br/>동기 구간만, Kafka 이후 끊김"]
        B2["성공 TPS 12.15 (목표 500 미달)<br/>503 이 시도의 72%"]
        B3["환불됐는데 좌석 팔림<br/>부하에서 15건 (한계 5)"]
    end
    subgraph FAIL["실패"]
        C1["Gate 2: Trivy CRITICAL 14"]
        C2["Gate 4: Tempo OOM · 트레이스 단절"]
        C3["Redis 페일오버 중 초과판매 214"]
    end
    subgraph NM["미실행 (축소 실행)"]
        D1["읽기 RPS · p95 · 캐시 적중률"]
        D2["E1 · E2 · E5 · E6 · HPA · soak · Gate 5"]
    end
    style OK fill:#d5f5e3,stroke:#1e8449
    style WARN fill:#fdebd0,stroke:#b9770e
    style FAIL fill:#fadbd8,stroke:#c0392b
    style NM fill:#f4f6f6,stroke:#7f8c8d,stroke-dasharray: 5 5
```

**Figure 1** — 정확성·보안·관측 체인과 PG 페일오버(초록), 목표 미달·부분 확인(주황), 실패 3건(빨강: Gate 2·4, Redis 페일오버 초과판매)은 숨기지 않았다. 회색 점선은 실행하지 않은 항목이다.

아래 Table 1 에 정리했다.

**Table 1** — 핵심 수치: 목표, 실측, 조건과 한계 (출처: [`PROGRESS.md`](../PROGRESS.md) §3)

| 항목 | 목표/설정 | 실측 | 조건 · 한계 | 증빙 |
|---|---|---|---|---|
| 단위 테스트 | 100% | **35 / 35** | 검증자가 `--rerun-tasks --no-build-cache` 로 독립 재현 | [phase2](../docs/evidence/phase2/) |
| 통합·동시성 테스트 | 100% | **23 / 23** (1차 17/23 → 수정 후) | Testcontainers, 저장소 1대·프로세스 무사망 조건 | [phase2](../docs/evidence/phase2/) |
| 재고 경합 | 초과판매 0 | **정확히 40 성공, 잔여 0** | 100스레드 / 재고 40, 저장소가 죽지 않는 조건 | 〃 |
| 클러스터 동시 주문 (dev) | 초과판매 0 | **초과판매 0**, 201×20 · 409×5 · **503×35** | 재고 20 / 주문 60건. 정합성 확인용이며 처리량 아님 | [gate2](../docs/evidence/phase2/gate2/) |
| Trivy (이미지 7개) | CRITICAL 0 | **CRITICAL 4~8 → 2, HIGH 7~11 → 0** (합계 CRITICAL 14) | **기준 미충족.** 수정 버전은 Spring Framework 7.0.9 뿐 | [trivy](../docs/evidence/phase2/trivy/) |
| 카나리 자동 롤백 | < 60 s | **20.2 ~ 21.9 s** (6회) | 불량 유형 1종 · 20% 단계 · 파드 수 비율 분할 · job 프로브 분석 | [cicd](../docs/evidence/phase3/cicd/) |
| Gatekeeper 거부 | 100% | **5종 중 5종** | `ticketing` NS 강제, 웹훅 `failurePolicy: Ignore` | [secops](../docs/evidence/phase3/secops/) |
| 네트워크 정책 허용/차단 | — | **18 / 18** (dev, prod) | 정책 9개씩, Ingress + Egress + kube-dns :53 | 〃 |
| 5-Pillar 트레이스 연결 | 100% | **미달** (동기 구간만) | Kafka 이후 별도 trace (TS-042) | [phase4](../docs/evidence/phase4/) |
| Read 처리량 · p95 | 2,000~5,000+ RPS · < 50 ms | **미실행**(k6 `01-read-spike` 준비됨: [`sre/k6/`](../sre/k6/01-read-spike.js)) | 02 의 주문 지연 p95 1,486.7 ms 는 503 즉시 거절 포함 전체 시도 값으로 읽기 지연이 아님 | — |
| 캐시 적중률 | > 95% | **미실행**(`cache-ratio.sh`) | 스모크의 miss→hit 전환만 확인됨 | — |
| 선착순 주문 Write | 500~1,000+ TPS | **12.15 TPS — 목표 미달** (201 985건 / 81.04 s) | 500 VU, 재고 1,000, 수요 1,500, 속도 제한 기본값, **입장 토큰 재사용**(한계 8), 1회 실행. 503(게이트웨이) 4,128건 = 시도 5,737 의 72%. 서버 처리 한계가 아니라 bulkhead·속도 제한이 지배 | [`02-flash-sale/`](../sre/reports/02-flash-sale/) |
| 부하 중 초과판매 / 중복결제 / 원장 오차 | 0 / 0 / 0 | **0 / 0 / 0.00** (02, 5개 부하 실행 모두 중복결제 0·원장차 0) | 초과판매는 Redis 페일오버 실험(E4d)에서만 **214**. I3·I4 는 환불 후 좌석 팔림(한계 5)으로 FAIL | [`verify.txt`](../sre/reports/02-flash-sale/verify.txt) · [`E4d`](../sre/reports/e4-redis-kill/d-podfailure-600-oversell/verify.txt) |
| CNPG primary 승격 MTTR | < 30 s | **쓰기 중단 20.31 / 23.18 / 20.27 s** (n=3, 평균 21.25), 승격 21.9~22.3 s | 컨트롤 플레인 생존 조건(한계 9), 동기 복제(any 1), 1Hz 프로브. 201 응답 148건 유실 0 | [`e3-cnpg-kill/`](../sre/reports/e3-cnpg-kill/) |
| Redis 페일오버 중 초과판매 | 0 | **초과판매 214** (재고 600 → PAID 814) | `pod-failure 45s` 로 주입(pod-kill 아님), 60 VU x25, 승격 T0+2.79 s, 1회. 재고 3,000 실행은 보존식 +204 이나 한도 미초과 | [`E4d`](../sre/reports/e4-redis-kill/d-podfailure-600-oversell/) |
| 게이트웨이 503 원인 | (가설 P4) | **확증**: 도착이 25 를 넘은 파드는 정확히 25건만 통과, 초과분 503 | 수준당 1회, nginx 로그가 남은 구간 60·100·150 에서 검증 | [`05-gateway-burst/`](../sre/reports/05-gateway-burst/) |

아래 Table 2 에 정리했다.

**Table 2** — Gate 0~5 결과 (출처: [`PROGRESS.md`](../PROGRESS.md) §1)

| Gate | 범위 | 결과 | 남은 것 |
|---|---|---|---|
| 0 | 클러스터 구축 | **PASS** | kubectl 클라이언트 v1.32.1 ↔ 서버 v1.35.11 차이, `shellcheck` 미설치 |
| 1 | 데이터·메시징 HA | **PASS** | 복구(restore)·페일오버 미검증 |
| 2 | 서비스 빌드·배포 | **FAIL** (기준 ③ Trivy CRITICAL 0 미충족) | 개발 단계(Spring Boot 4)로 이월 |
| 3 | DevSecOps · GitOps | **PASS** | Vault 서비스 연동·Istio mTLS·Keycloak·`data` NS 정책 미수행 |
| 4 | 5-Pillar 관측 | **FAIL** (Tempo OOM, 트레이스 단절) | OOM 조치는 적용했으나 **재검증 전** |
| 5 | 부하·카오스 | **축소 실행 완료, 독립 검증(`/verify-gate 5`) 미수행** — 구현 측 `smoke.sh prod` 38 PASS, `verify.sh prod` 1건 FAIL(TS-056) | 미실행 항목은 Table 11, 결과는 [`sre/reports/`](../sre/reports/README.md) |

---

## 2. 시스템 개요

**결론**: 노트북 한 대에 3개 클러스터를 두고, 서비스·데이터는 `dev`·`prod`, 공용 도구(레지스트리·관측·ArgoCD·Vault)는 `platform` 에 한 번만 설치했다. 클러스터 사이는 VIP 가 막혀(TS-011) 전부 고정 NodePort 로 잇는다.

아래 Figure 2 이 이를 보여 준다.

```mermaid
flowchart TB
    CLIENT["호스트 / k6 / 브라우저"] -->|"HTTPS 30843"| EDGE
    subgraph PROD["prod 클러스터 (cp 1 + worker 3)"]
        EDGE["edge-gateway<br/>NGINX 사이드카 + Spring Cloud Gateway"] --> Q["queue-service"]
        EDGE --> CAT["catalog-search-service"]
        EDGE --> ORD["order-payment-service"]
        ORD --> INV["inventory-lock-service"]
        LED["settlement-ledger-service"]
        AUD["notification-audit-worker"]
        subgraph DATA["data NS"]
            PG[("PostgreSQL 3<br/>quorum 동기 2")]
            RD[("Redis 1+2 · Sentinel 3")]
            KF[("Kafka 3 브로커 KRaft")]
        end
        ORD -. "Outbox 릴레이" .-> KF
        KF -. "order.paid 등" .-> LED
        KF -. "order.paid 등" .-> AUD
        CAT --> PG
        INV --> RD
        ORD --> PG
        LED --> PG
    end
    subgraph DEVC["dev 클러스터 (cp 1 + worker 1)"]
        DEVS["동일 서비스 7개 · replicas 1<br/>+ 경량 data"]
    end
    subgraph PLAT["platform 클러스터 (cp 1 + worker 2)"]
        REG["이미지 레지스트리 30500"]
        BAK["S3 백업 스토어 30900"]
        OBS["Prometheus · Grafana 30300 · Loki<br/>Tempo · OTel Collector 30317 · Scouter 30610"]
        GITOPS["ArgoCD 30443 · Vault 30820"]
    end
    PROD -. "메트릭·로그·스팬 (NodePort)" .-> OBS
    DEVC -. "메트릭·로그·스팬 (NodePort)" .-> OBS
    PG -. "WAL · base backup" .-> BAK
    REG -. "이미지 pull" .-> PROD
    GITOPS -. "Sync · 동적 DB 계정" .-> PROD
    style PROD fill:#eaf2f8,stroke:#2e5c8a
    style PLAT fill:#f4f6f6,stroke:#7f8c8d
```

**Figure 2** — 접점은 모두 `platform-w1`(192.168.67.28)의 고정 NodePort 다. 노드 합계는 36 vCPU / 71GB, 호스트는 128GB([`CONTRACTS.md`](../CONTRACTS.md) §3~4, [`PROGRESS.md`](../PROGRESS.md) §2).

**실측 용량 (유휴, Gate 0)**: Kubernetes v1.35.11 · containerd 2.2.1 · Ubuntu 24.04.5 · Cilium 1.20.5(kube-proxy 대체), 노드 9/9 Ready, 비정상 파드 0. Allocatable 은 `platform` 10코어/약 17.99Gi, `dev` 6코어/약 12.31Gi, `prod` 20코어/약 37.37Gi. vCPU 는 2.25배 초과 할당이다. 증빙: [`docs/evidence/phase0/`](../docs/evidence/phase0/).

아래 Table 3 에 정리했다.

**Table 3** — 기술 스택 (아이콘은 [`docs/assets/icons/`](../docs/assets/icons/SOURCES.md)의 공식 자산 원본 그대로, 크기만 지정)

| 계층 | 기술 |
|---|---|
| 가상화 · OS | <img src="../docs/assets/icons/tart.png" height="28" alt="Tart"> Tart · <img src="../docs/assets/icons/ubuntu.png" height="28" alt="Ubuntu"> Ubuntu · <img src="../docs/assets/icons/containerd.png" height="28" alt="containerd"> containerd |
| 클러스터 · 구축 | <img src="../docs/assets/icons/kubernetes.png" height="28" alt="Kubernetes"> Kubernetes · <img src="../docs/assets/icons/cilium.png" height="28" alt="Cilium"> Cilium · <img src="../docs/assets/icons/ansible.png" height="28" alt="Ansible"> Ansible · <img src="../docs/assets/icons/terraform.png" height="28" alt="Terraform"> Terraform · <img src="../docs/assets/icons/helm.png" height="28" alt="Helm"> Helm |
| 데이터 · 메시징 | <img src="../docs/assets/icons/postgresql.png" height="28" alt="PostgreSQL"> PostgreSQL · <img src="../docs/assets/icons/cloudnativepg.png" height="28" alt="CloudNativePG"> CloudNativePG · <img src="../docs/assets/icons/redis.png" height="28" alt="Redis"> Redis · <img src="../docs/assets/icons/apache-kafka.png" height="28" alt="Apache Kafka"> Kafka · <img src="../docs/assets/icons/strimzi.png" height="28" alt="Strimzi"> Strimzi · SeaweedFS(S3 백업 스토어, 공식 아이콘 미확보 → 텍스트) |
| 서비스 · 빌드 | <img src="../docs/assets/icons/eclipse-temurin.png" height="28" alt="Java (Eclipse Temurin)"> Java 21 · Spring Boot 3.5.16 (텍스트 라벨) · <img src="../docs/assets/icons/gradle.png" height="28" alt="Gradle"> Gradle · <img src="../docs/assets/icons/testcontainers.png" height="28" alt="Testcontainers"> Testcontainers · <img src="../docs/assets/icons/nginx.png" height="28" alt="NGINX"> NGINX · <img src="../docs/assets/icons/docker.png" height="28" alt="Docker"> Docker |
| 보안 · GitOps | <img src="../docs/assets/icons/trivy.png" height="28" alt="Trivy"> Trivy · <img src="../docs/assets/icons/open-policy-agent.png" height="28" alt="Open Policy Agent"> Gatekeeper(OPA 아이콘 공용) · <img src="../docs/assets/icons/vault.png" height="28" alt="HashiCorp Vault"> Vault · <img src="../docs/assets/icons/argo.png" height="28" alt="Argo"> ArgoCD · Argo Rollouts |
| 관측 | <img src="../docs/assets/icons/prometheus.png" height="28" alt="Prometheus"> Prometheus · <img src="../docs/assets/icons/grafana.png" height="28" alt="Grafana"> Grafana · <img src="../docs/assets/icons/grafana-loki.png" height="28" alt="Grafana Loki"> Loki · <img src="../docs/assets/icons/grafana-tempo.png" height="28" alt="Grafana Tempo"> Tempo · <img src="../docs/assets/icons/opentelemetry.png" height="28" alt="OpenTelemetry"> OpenTelemetry · <img src="../docs/assets/icons/scouter.png" height="28" alt="Scouter APM"> Scouter · Hubble · Alloy(텍스트) |
| 부하 · 카오스 (Phase 5, 축소 실행) | <img src="../docs/assets/icons/grafana-k6.png" height="28" alt="Grafana k6"> k6 · <img src="../docs/assets/icons/chaos-mesh.png" height="28" alt="Chaos Mesh"> Chaos Mesh 2.8.9(PodChaos 사용, NetworkChaos 미시험) — k6 는 호스트에서 실행 |

<sub>모든 로고는 각 소유자의 상표이며 사용 사실을 지칭하는 용도로만 쓴다(후원·인증·제휴를 뜻하지 않음). Redis is a registered trademark of Redis Ltd. Any rights therein are reserved to Redis Ltd. Postgres, PostgreSQL and the Slonik Logo are trademarks or registered trademarks of the PostgreSQL Community Association of Canada, and used with their permission. Spring·Spring Boot·GitHub 로고는 상표 정책상 쓰지 않고 텍스트로 표기했다. 출처·라이선스: [`SOURCES.md`](../docs/assets/icons/SOURCES.md).</sub>

---

## 3. 네 가지 직무 관점의 증거

네 직무는 같은 시스템의 네 단면이다. 각 절은 결론 → 그림 → 실측 → 한계 순서다.

### 3.1 미들웨어 · 백엔드 — "주문 한 건"이 7개 서비스를 지나도 장부가 맞는다

**결론**: 재고 차감(Redis Lua)·멱등 키·Outbox·복식부기 원장으로 "초과판매 0 · 중복결제 0 · 장부 차이 0"을 **저장소가 죽지 않는 조건에서** 실측으로 확인했다. 저장소가 교체되는 순간과 서비스 사이의 경계는 코드 대조로 11개 한계를 찾았고 고치지 않았다(§6).

아래 Figure 3 이 이를 보여 준다.

```mermaid
sequenceDiagram
    participant C as 클라이언트
    participant G as edge-gateway
    participant Q as queue-service
    participant O as order-payment
    participant I as inventory-lock
    participant K as Kafka
    participant L as ledger · audit
    C->>G: 대기열 입장
    G->>Q: 순번 · 입장 토큰 발급
    C->>G: 주문 (토큰 + Idempotency-Key)
    G->>O: 토큰 검증 후 전달
    O->>I: 재고 예약 (Redis Lua 원자 차감)
    O->>O: 결제 호출 (모의 결제기)
    O->>I: 예약 확정
    O->>O: 한 트랜잭션: 주문 + Outbox 행
    O-->>K: Outbox 릴레이 → order.paid
    K-->>L: 원장 분개(차변=대변) · 감사 기록
    Note over O,L: 실패 시 retry 토픽 → DLQ
```

**Figure 3** — 주문의 동기 구간(실선)과 Kafka 이후 비동기 구간(점선)이 나뉜다. 이 경계가 §3.3 의 트레이스 단절 위치와 같다. 흐름은 [`edudoc/04`](../edudoc/04-transaction-patterns.md)·[`known-limitations.md`](../docs/known-limitations.md) 의 코드 인용에 근거했다.

아래 Table 4 에 정리했다.

**Table 4** — 정확성 실측 (전부 2026-12-04, 출처: [`PROGRESS.md`](../PROGRESS.md) §3·§3-1)

| 검증 | 결과 | 조건 · 한계 |
|---|---|---|
| 재고 경합 `InventoryConcurrencyIT` | 100스레드 / 재고 40 → **정확히 40 성공, 잔여 0** | 단일 Redis. 페일오버 중 아님 |
| 멱등 `OrderIdempotencyIT` | 동일 키 20 동시 → **주문 1건** | 모의 결제기의 멱등성은 프로세스 메모리 맵(한계 10) |
| 원장 `LedgerPostingIT` | 100건 대사 차이 **0** | 대사는 장부 DB 내부 두 표만 비교(한계 1) |
| E2E 스모크 `smoke.sh` | dev **38 PASS / 0 FAIL**, prod **38 PASS / 0 FAIL** | 이미지 `0.1.3` 다이제스트가 레지스트리·dev·prod 에서 일치 |
| 스모크 시점 대사 | dev 차변 = 대변 = 3,960,000, prod 1,760,000 (차이 0) | 주문 9건 / 4건의 소규모 |
| 클러스터 동시 주문 (dev) | 초과판매 0 · PAID 20 = 결제 20 = 분개 20 · 4,400,000 = 4,400,000 = 4,400,000 · 미발송 outbox 0 | **503 × 35** — 서킷브레이커 가용성 결함, 원인 미확정 |

**한계**: 통합 테스트는 모두 단일 저장소 조건이라 한계 2·3·9(저장소 교체)와 4·5(프로세스 사망)를 구조적으로 못 본다([`known-limitations.md`](../docs/known-limitations.md) Figure L.1). 실제로 Phase 5 에서 한계 2(초과판매 214)와 5(15건)가 부하·장애 조건에서 재현됐다(§3.4, Table 4 의 0 은 그 조건이 아닐 때의 값).

### 3.2 DevOps · DevSecOps — 보안 게이트가 실제로 빌드를 막았다

**결론**: CI 가 Trivy 단계에서 **CRITICAL 14건으로 스스로 실패**하게 두었고(임계 완화·`.trivyignore` 없음), 정책(Gatekeeper·Cilium)과 점진 배포(Argo Rollouts)는 실제 위반·불량 배포로 시험했다. 반대로 공급망 CRITICAL 은 아직 0 이 아니다.

아래 Figure 4 이 이를 보여 준다.

```mermaid
flowchart LR
    SRC["소스"] --> LINT["lint"] --> BUILD["build · 단위 35 PASS"] --> TEST["통합 23 PASS"] --> IMG["이미지 7 PASS"]
    IMG --> TRIVY{"Trivy 게이트<br/>CRITICAL 0 ?"}
    TRIVY -->|"CRITICAL 14 → FAIL"| STOP["push · propose 미실행<br/>(의도된 동작)"]
    TRIVY -. "통과 시" .-> ARGO["ArgoCD 수동 Sync"]
    ARGO --> GK["Gatekeeper 5/5 거부<br/>+ Cilium 18/18"]
    GK --> RO["Rollout 카나리 20→50→100%"]
    RO --> AN{"분석 통과?"}
    AN -->|"아니오"| RB["자동 abort 20.2~21.9 s"]
    AN -->|"예"| PROMO["승격 87.4 s · 93.8 s"]
    style TRIVY fill:#fadbd8,stroke:#c0392b
    style STOP fill:#fadbd8,stroke:#c0392b
    style RB fill:#d5f5e3,stroke:#1e8449
    style PROMO fill:#d5f5e3,stroke:#1e8449
    style ARGO stroke-dasharray: 5 5
```

**Figure 4** — 파이프라인은 Trivy 에서 멈춘다(빨강). 그 뒤 단계(점선)는 CI 가 아니라 클러스터에서 별도로 실증했다. 근거: [`infra/cicd/README.md`](../infra/cicd/README.md), `pipeline-run2-dry-run-FAILED-trivy.log`.

![Trivy 3회 스캔 변화](./figures/chart-trivy.png)

**Figure 5** — 패치 가능한 라이브러리를 BOM 재정의로 올려 HIGH 는 0 이 됐지만 CRITICAL 2(이미지당)는 Spring Framework 6.2.19 에서 막혀 남았다. 데이터: [TS-007](../docs/troubleshooting/README.md#ts-007--trivy-critical-공급망), 증빙 [`trivy/`](../docs/evidence/phase2/trivy/).

![카나리 롤백 6회](./figures/chart-rollback.png)

**Figure 6** — 롤백은 6회 모두 20~22초에 끝났다. 계획 목표(60초) 안이지만 **불량 유형 1종("기동은 되나 API 404")·20% 단계**에서만 측정했다. 데이터: `drill-bad-run{1,2a,3,4,5}-summary.json` 5회 + 검증자 재실행 1회([`PROGRESS.md`](../PROGRESS.md) §3-2).

아래 Table 5 에 정리했다.

**Table 5** — 보안·GitOps 실측 (출처: [`PROGRESS.md`](../PROGRESS.md) §3-2)

| 항목 | 실측 | 한계 · 타협 |
|---|---|---|
| Terraform | `fmt`·`validate` 통과, apply 24 리소스, 재 plan "No changes" | — |
| Gatekeeper (prod) | 템플릿 3 · 제약 6. `ticketing`(deny) 위반 0, 위반 매니페스트 5종 전부 거부 · 정상 1종 통과 | `data`(dryrun) 위반 12 = Strimzi Kafka 라벨(TS-016). 웹훅 `failurePolicy: Ignore` |
| CiliumNetworkPolicy | dev 9 · prod 9 (Ingress + Egress + `kube-dns :53`), 허용/차단 **18 / 18**, 실제 파드에서 외부 `1.1.1.1:443`·타 서비스 직접 호출 차단, Hubble `Policy denied DROPPED` 관측 | `data` NS 정책은 미수행 |
| Trivy Operator | 서비스 이미지 7종 각 CRITICAL 2 / HIGH 0 (로컬 스캔과 일치) | **nginx 사이드카 CRITICAL 3 / HIGH 33, curl 프로브 이미지 CRITICAL 5 / HIGH 16 — 미해결**(TS-027) |
| Vault | 동적 DB 계정 → SELECT 성공 · INSERT 거부(RO) → revoke·TTL 만료 후 접속 실패 | 대상은 `catalog` DB 1개. **서비스의 Vault 실사용 미수행.** unseal 키·root 토큰을 한 파일(git 제외)에 보관 |
| 카나리 롤백 | 분석 실패 감지 → 복귀 0.8~1.6 s, 그동안 게이트웨이 1 req/s 실패 응답 0. 정상 승격 87.4 / 93.8 s (비-200 0) | 분할은 파드 수 비율, 분석은 Prometheus 가 아닌 job 프로브 |
| ArgoCD | `ticketing-dev`·`ticketing-prod` Synced & Healthy | 소스는 **클러스터 내부 임시 Git**, GitHub Sync 미수행(미푸시). 수동 Sync, HTTP 30080 개방 |

**한계**: Istio mTLS·Keycloak 은 수행하지 않았다. CRITICAL 0 은 Spring Boot 4 마이그레이션 전까지 달성 불가다.

### 3.3 관측 — 주문 한 건을 다섯 신호로 따라가 보았고, 어디서 끊기는지 찾았다

**결론**: 수집(`up == 0` 0건)·대시보드 5종·알림 규칙 45개는 동작하지만 "트레이스 100% 연결" 목표는 **미달**이다. 동기 구간은 Tempo·Prometheus(exemplar)·Scouter 로 연결되고, Kafka 이후는 별도 trace 이며, Loki 는 부분, Hubble 은 시간창 상관만 된다.

아래 Figure 7 이 이를 보여 준다.

```mermaid
flowchart TB
    ORDER(["주문 1건<br/>trace_id 890647c4…"])
    ORDER --> T1["Tempo 동기 구간<br/>32~36 스팬 · 3 서비스"]
    ORDER --> T2["Tempo Kafka 이후<br/>별도 trace (OutboxRelay.poll 루트)"]
    ORDER --> LK["Loki<br/>부분 · 2~5줄"]
    ORDER --> PM["Prometheus<br/>exemplar 22~27"]
    ORDER --> SC["Scouter XLog 6건<br/>traceparent 문자열 매칭"]
    ORDER --> HB["Hubble<br/>시간창 · 워크로드 상관만 (L7 0)"]
    style T1 fill:#d5f5e3,stroke:#1e8449
    style PM fill:#d5f5e3,stroke:#1e8449
    style SC fill:#d5f5e3,stroke:#1e8449
    style T2 fill:#fadbd8,stroke:#c0392b
    style LK fill:#fdebd0,stroke:#b9770e
    style HB fill:#fdebd0,stroke:#b9770e
```

**Figure 7** — 5개 신호 중 3개 연결(초록), 2개 부분(주황), Kafka 이후 trace 는 끊김(빨강). 구현 측 3건의 측정 요약이다([`PROGRESS.md`](../PROGRESS.md) §3-3, [TS-042](../docs/troubleshooting/README.md#ts-042--주문-trace-가-kafka-경계에서-끊김)). Tempo 가 죽어 있던 시점의 **검증자 재현**은 Tempo 안 됨 · Loki 부분(2줄) · exemplar 0 · Hubble 290 flow · Scouter 연결(6건)이었다.

아래 Figure 8 이 이를 보여 준다.

<img src="../docs/evidence/phase4/screenshots/explore-1-tempo-trace.png" width="820" alt="Grafana Explore Tempo 트레이스">

**Figure 8** — 주문 `POST orders`(201)가 edge-gateway → order-payment-service → inventory-lock-service 로 이어지는 단일 trace: 421.17 ms, 3 서비스, 36 스팬. 캡처: [`explore-1-tempo-trace.png`](../docs/evidence/phase4/screenshots/explore-1-tempo-trace.png), 시작 2026-12-04 15:07:42.850.

아래 Figure 9 이 이를 보여 준다.

<img src="../docs/evidence/phase4/screenshots/explore-3-loki-by-trace-id.png" width="820" alt="Grafana Explore Loki trace_id 조회">

**Figure 9** — 같은 `trace_id` 로 Loki 를 조회하면 edge nginx 접근 로그 2줄(`traceparent` 포함)이 나온다. 애플리케이션 로그가 아니라 **edge 의 2줄뿐**이라는 점이 "부분"의 실체다. 캡처: [`explore-3-loki-by-trace-id.png`](../docs/evidence/phase4/screenshots/explore-3-loki-by-trace-id.png).

아래 Figure 10 이 이를 보여 준다.

<img src="../docs/evidence/phase4/screenshots/explore-2-trace-to-logs.png" width="820" alt="Grafana Explore trace to logs 분할 화면">

**Figure 10** — Tempo 스팬에서 Loki 로 건너가는 분할 화면은 `{service_name="order-payment-service"} | trace_id="…"` 쿼리에 **"No logs found"** 를 돌려준다. 트레이스→로그 점프가 이 서비스에서는 동작하지 않았다는 실패 증거로 싣는다(원인은 이 캡처만으로는 확정할 수 없다). 캡처: [`explore-2-trace-to-logs.png`](../docs/evidence/phase4/screenshots/explore-2-trace-to-logs.png).

아래 Figure 11 이 이를 보여 준다.

<img src="../docs/evidence/phase4/screenshots/dashboard-1-red.png" width="760" alt="Grafana RED 대시보드">

**Figure 11** — RED 대시보드(prod, 최근 30분). 요청률·상태코드·p50/p95/p99·Top URI·서비스 그래프, 그리고 "SLO (목표값, 미검증)" 행을 갖는다. "5xx 오류율"·"에러율 1h" 패널은 `No data` 이고(5xx 시계열이 없다는 뜻이며 "오류 0 증명"으로 쓰지 않는다), 하단 Loki 패널에는 `sentinel: redis://… is down` WARN 이 보인다(O4, 기능 영향 미관찰). 캡처: [`dashboard-1-red.png`](../docs/evidence/phase4/screenshots/dashboard-1-red.png).

아래 Figure 12 이 이를 보여 준다.

<img src="../docs/evidence/phase4/screenshots/dashboard-3-business.png" width="760" alt="Grafana 비즈니스 대시보드">

**Figure 12** — 비즈니스 대시보드: 대기열·재고 예약·주문 결과·Outbox 미발송·Kafka lag·DLQ 적재량·서킷브레이커(G1 관찰)·nginx·Redis·PostgreSQL 복제 지연. DLQ 적재량은 12 에 고정돼 있고 이는 검증 스크립트 마커 잔여다(`KafkaDLQNotEmpty` 가 실제로 firing, O1·O5). 이 캡처의 서킷브레이커 패널은 해당 시각에 닫힘(0)이며 G1 재현이 아니다. 캡처: [`dashboard-3-business.png`](../docs/evidence/phase4/screenshots/dashboard-3-business.png).

아래 Figure 13 이 이를 보여 준다.

<img src="../docs/evidence/phase4/screenshots/dashboard-5-network.png" width="760" alt="Grafana Hubble 네트워크 대시보드">

**Figure 13** — Hubble 네트워크 대시보드: 창 안의 flow 는 FORWARDED 약 470 ops/s 대 DROPPED 약 0.03 ops/s(최대 2.05)이고 드롭 사유는 `STALE_OR_UNROUTABLE_IP` 가 주였다. DNS 패널은 L7 가시성이 없어 `No data`(TS-040 의 한계). 캡처: [`dashboard-5-network.png`](../docs/evidence/phase4/screenshots/dashboard-5-network.png).

아래 Figure 14 이 이를 보여 준다.

<img src="../docs/evidence/phase4/screenshots/dashboard-4-cluster.png" width="760" alt="Grafana 클러스터 대시보드">

**Figure 14** — 클러스터 대시보드: prod 워커의 메모리 **limits/Allocatable 이 마지막 값 105~116%(최대 143%)**(오버커밋)이고, prod-w1 의 requests 는 CPU 64%·메모리 67%(마지막 값)로 보인다. 오버커밋은 Gate 2 가 지적한 사실이다. Phase 5 의 02 부하 중에는 파드 재시작·OOM 증가가 없었고 노드 메모리(`kubectl top`) 최대는 prod-w1 55%·w2 49%·w3 52%·cp 78% 였다([`sre/reports/README.md`](../sre/reports/README.md) §3.2, 1회 실행). 캡처: [`dashboard-4-cluster.png`](../docs/evidence/phase4/screenshots/dashboard-4-cluster.png).

아래 Figure 15 이 이를 보여 준다.

<img src="../docs/evidence/phase4/screenshots/dashboard-2-jvm.png" width="760" alt="Grafana JVM 대시보드">

**Figure 15** — JVM 대시보드: 힙·메타스페이스·컨테이너 working set vs limit·GC 일시정지·스레드·HikariCP. 대기(pending) 커넥션은 모든 시리즈에서 0 이었다. 부하 상태의 값이 아니라 유휴에 가까운 30분이다. 캡처: [`dashboard-2-jvm.png`](../docs/evidence/phase4/screenshots/dashboard-2-jvm.png).

![에이전트 메모리](./figures/chart-agents-memory.png)

**Figure 16** — APM 에이전트 2종(OTel + Scouter) 적용 후 파드 메모리는 서비스별 평균 +80~+120 Mi 늘었다. `kubectl top` 단발 값이라 분산은 모른다. 데이터: [`prod-before.txt`](../docs/evidence/phase4/agents/prod-before.txt)(05:52:22Z) · [`prod-after.txt`](../docs/evidence/phase4/agents/prod-after.txt)(05:58:16Z). catalog 는 두 시점에 같은 파드라 비교에서 제외했다.

아래 Table 6 에 정리했다.

**Table 6** — 관측 실측 (출처: [`PROGRESS.md`](../PROGRESS.md) §3-3, [`dashboards-query-check.txt`](../docs/evidence/phase4/dashboards-query-check.txt))

| 항목 | 실측 | 한계 |
|---|---|---|
| 수집 | prod: actuator 19 · edge nginx 3 · CNPG 3 · Redis 3 · Kafka 1 · Hubble 4 · kube-state-metrics 1, `up == 0` 0건. Loki 스트림 prod 96 · dev 6 | 검증자 확인 |
| 데이터소스 | 4개, `isDefault: true` 1개 | — |
| 대시보드 쿼리 | **98개 실행, 오류 0, 빈 결과 5** | 빈 5개: 게이트웨이 503 · DNS(L7 필요) · 5xx 오류율 ×2 · 에러율 1h — 해당 신호가 없었거나 가시성이 없음 |
| 알림 규칙 | 39 + 관측 스택 자체 감시 6 = **45**, `promtool` 통과 | 자체 감시 알림은 Tempo 가 죽은 상태에서 firing → AlertManager 도달까지 확인 |
| JVM 에이전트 | 파드 메모리 +100~130 Mi(최대 459 Mi / limit 768 Mi~1 Gi), 기동 +3~4 s, 재시작·OOM 0 | 위 Figure 16 의 edge-gateway 는 +80 (§부록 B) |
| 실제 울리는 알림 | `KafkaDLQNotEmpty` (prod `order.paid.dlq` 12건 · dev 16건) | 검증 스크립트 마커 잔여 |
| Tempo | limit 1 Gi OOMKilled → 2 Gi + 소음 스팬 필터 | Phase 5 부하·장애 전 구간에서 `tempo-0`·OTel Collector 재시작 0(최종 age 73m/76m). **스팬률·`delete pod` 재시작 검증·주문 1건 재조회는 미수행** |

### 3.4 SRE — 부하와 장애를 걸자 정합성 구멍 하나가 숫자로 드러났다

**결론**: Phase 5 를 **축소 실행**(2026-12-04 16:36~17:06)해 부하 2종(05 게이트웨이 버스트, 02 선착순)과 카오스 2종(E3 PG primary 종료, E4 Redis master 장애)을 실행했다. 가장 큰 결과는 (1) Redis 페일오버 중 **초과판매 214건 실제 발생**, (2) PG 페일오버는 **목표 30초를 충족하고 유실 0**, (3) 게이트웨이 503 의 원인이 **bulkhead 초과분**으로 확증되어 성공 TPS 가 12.15(목표 500 미달)에 그친 것이다. 읽기 스파이크·HPA·소크·E1·E2·E5·E6·PDB 는 실행하지 않았다(Table 7). 원본: [`sre/reports/README.md`](../sre/reports/README.md).

아래 Figure 17 이 이를 보여 준다.

```mermaid
flowchart LR
    subgraph LOAD["부하"]
        L5["05 버스트 10~150 동시"] -->|"파드당 25 초과분 = 503"| G1["G1 확증"]
        L2["02 선착순 500 VU / 재고 1,000"] --> T["201 985 · 503 4,128 (72%)<br/>TPS 12.15 · 목표 미달"]
        L2 --> I0["초과판매 0 · 중복결제 0 · 장부차 0"]
        L2 --> F5["환불됐는데 좌석 팔림 15건"]
    end
    subgraph CHAOS["카오스 (Chaos Mesh 2.8.9 PodChaos)"]
        E3["E3 PG primary 종료 x3"] --> M["쓰기 중단 20.3 · 23.2 · 20.3 s<br/>유실 0"]
        E4a["E4a Redis 파드 kill"] --> N["승격 없음 · 초과판매 0"]
        E4d["E4d Redis pod-failure 45 s"] --> O["승격 T0+2.79 s<br/>재고 600 → PAID 814"]
    end
    subgraph NR["미실행"]
        X["01 읽기 · 03 HPA · 04 soak<br/>E1 · E2 · E5 · E6 · PDB"]
    end
    style G1 fill:#d5f5e3,stroke:#1e8449
    style T fill:#fdebd0,stroke:#b9770e
    style I0 fill:#d5f5e3,stroke:#1e8449
    style F5 fill:#fdebd0,stroke:#b9770e
    style M fill:#d5f5e3,stroke:#1e8449
    style O fill:#fadbd8,stroke:#c0392b
    style NR fill:#f4f6f6,stroke:#7f8c8d,stroke-dasharray: 5 5
```

**Figure 17** — Phase 5 결과 지도. 초록은 합격, 주황은 목표 미달·부분 결함, 빨강은 불변식 위반이다. 점선은 실행하지 않은 것이다.

**게이트웨이 503 (부하 05).** 동시 수 10~40 에서 503 은 0 이고 60 에서 2, 100 에서 25, 150 에서 75(+inventory 503 12)였다. nginx 로그로 확인하면 도착이 25 를 넘은 파드(비-OPEN 5곳)는 **정확히 25건만 통과**하고 초과분이 즉시 503 이다. 구간 60 은 총 60 < 75 인데도 파드별 도착이 13/20/27 로 갈려 27 이 도착한 한 파드에서만 503 2건이 났다 — 기준은 총량이 아니라 **파드별** 동시 25 다. 150 수준에서는 거절이 서킷브레이커 실패로 집계되어(503(gw) 75 = failed 43 + not_permitted 32) 두 파드가 OPEN 됐다. 즉 서킷브레이커는 증폭기이고 트리거는 bulkhead 용량이다. 한계: 수준당 1회.

아래 Figure 17a 가 이를 보여 준다.

![게이트웨이 버스트](./figures/chart-gateway-burst.png)

**Figure 17a** — 동시 수준별 응답. 데이터: [`burst-levels.jsonl`](../sre/reports/05-gateway-burst/burst-levels.jsonl)(RUN `20261204T163720`), 수준당 1회·서로 다른 티켓.

**선착순 (부하 02).** 500 VU 가 약 10초 동안 입장한 뒤 **입장 토큰을 재사용해**(한계 8) VU 당 최대 3건을 주문했다(수요 1,500). 총 5,737 시도 중 201 은 985건 → 주문 구간(81.04 s) TPS **12.15**, 목표 500~1,000 **미달**. 503 게이트웨이 fallback 4,128건(72%)이 지배하고 429 가 352(주문)+3,735(대기열), SOLD_OUT 409 가 248이다. 호스트가 VM 9대와 부하를 같이 돌려 CPU idle 최저가 14.8% 였으므로 **TPS 12 를 서버 한계로 해석하지 않는다**(같은 설정의 서버 용량은 미측정). 정합성은 유지됐다: `oversell=0 duplicate_charge_rows=0 ledger_diff=0.00`, 응답을 못 받은 키 808개도 DB 에 중복 주문이 없었다. 다만 `INVENTORY_CONFIRM_FAILED` 15건이 I3·I4a·I4c·I4d 를 FAIL 시켰다 — 결제는 환불됐는데 재고는 확정된 **한계 5 가 부하에서 자연 발생**한 것이다(05: 7 · 02: 15 · E4a: 14 · E4b: 4 · E4c: 5 · E4d: 12).

**PostgreSQL primary 종료 (E3).** PodChaos pod-kill 을 3회, 1Hz 프로브로 쟀다.

아래 Figure 17b 가 이를 보여 준다.

![E3 MTTR](./figures/chart-e3-mttr.png)

**Figure 17b** — 쓰기 중단 20.31 / 23.18 / 20.27 s(평균 21.25), 승격(`currentPrimary` 변경) 21.9~22.3 s. 목표 30 s 에 7~10 s 여유. **조건**: 컨트롤 플레인이 살아 있을 때(한계 9, CP 장애는 미실행)·동기 복제 any 1·n=3·프로브 해상도 1 s(쓰기 실패는 3 s 타임아웃). 데이터: [`e3-cnpg-kill/*/mttr.json`](../sre/reports/e3-cnpg-kill/). 같은 구간 읽기·대기열은 200 을 유지했다. **유실 0**: 201 로 응답한 프로브 주문 55+46+47=148건이 새 primary 에 전부 있다(소량 1Hz 쓰기 한정, 대량 쓰기 중 유실은 미측정). 타임라인 분기(TS-047)는 재현되지 않았다.

**Redis master 장애 (E4) — 가장 중요한 결과.**

아래 Figure 17c 가 이를 보여 준다.

![재고 대비 PAID](./figures/chart-oversell.png)

**Figure 17c** — 정상 부하(02)는 재고 1,000 에 PAID 985 로 한도를 넘지 않지만, 페일오버 중(E4d)에는 재고 600 에 PAID 814 로 **214건 초과**다. 데이터: [`02-flash-sale/verify.txt`](../sre/reports/02-flash-sale/verify.txt), [`E4d verify.txt`](../sre/reports/e4-redis-kill/d-podfailure-600-oversell/verify.txt).

E4d 는 60 VU x25, 재고 600, master `pod-failure 45s` 를 부하 시작 +12.2 s 에 주입했다. Sentinel 은 T0+2.79 s 에 redis-2 → redis-1 로 승격했고 PAID 814, DB sold 826 > total 600(I4b FAIL), 보존식 I3 +251 이었다. **초과판매된 주문도 원장에는 정확히 대응**했다(중복결제 0, 장부차 0.00) — 돈과 장부는 맞고 재고만 한도를 넘었다. 재고 3,000(E4b) 에서는 +204 가 보였으나 한도를 넘지 않았으니 재고 여유가 적을수록 초과판매로 바뀐다. 비교로 파드를 단순 kill 한 E4a 는 7초 만에 복귀해 승격이 일어나지 않았고 유실이 없었다. **한계·미규명**: 주입이 `pod-failure`(이미지 교체 45 s)이지 실제 노드·프로세스 장애와의 동등성은 가정이며, +204/+251 이 사라진 메커니즘(복제 지연 대 AOF)은 레플리카 offset 을 캡처하지 않아 확정하지 못했다. 표본은 승격 2회(b, d). 재연결(TS-051)은 이번에 재현되지 않았다. 한계 3(고립)은 NetworkChaos 미시험으로 미실행이다.

아래 Table 7 에 정리했다.

**Table 7** — SRE 관점 실측과 미실행 (출처: [`sre/reports/README.md`](../sre/reports/README.md), 런북: [`sre/runbooks/`](../sre/runbooks/))

| 항목 | 결과 | 조건 · 한계 |
|---|---|---|
| 카나리 롤백 | 20.2~21.9 s (6회) | 불량 유형 1종·20% 단계(Figure 6). E2 지연 주입(700/300 ms)은 **미실행** |
| 동시 주문 503 재현·원인 (05) | 503 확증: 파드당 25 초과분, CB 는 증폭기 | 수준당 1회, `ord_503_gw_fallback==0` 임계 위반(k6 exit 99) |
| 선착순 정합성 (02) | 초과판매 0·중복결제 0·장부차 0.00, 한계 5 가 15건 | 1회, 속도 제한 기본값 |
| CNPG primary 승격 (E3) | 20.31 / 23.18 / 20.27 s, 유실 0 | n=3, CP 생존, 동기 복제 |
| Redis master 장애 (E4) | 승격 시 **초과판매 214**(E4d), 파드 kill 은 승격 없음(E4a) | `pod-failure` 주입, 승격 2회 |
| Redis 고립 (E6, 한계 3) | **미실행** | NetworkChaos 제외(Chaos Mesh 2.8.9 는 PodChaos 만 시험) |
| Pod Kill WAS (E1) · 노드 장애 MTTR | **미실행**(`sre/chaos/`) | 고아 `INITIATED` 증분(한계 4) 미측정 |
| Kafka 브로커 장애 (E5) | **미실행** | lag·DLQ·순서(한계 6) 미측정 |
| 읽기 스파이크 · 캐시 적중률 · HPA 연쇄 · soak · PDB | **미실행**(`sre/k6/01·03·04`) | 축소 실행 |
| 백업 restore | **미실행** | SeaweedFS 시맨틱 차이도 미확인 |
| 런북 | **4건**: [`gateway-bulkhead-503`](../sre/runbooks/gateway-bulkhead-503.md) · [`cnpg-primary-failover`](../sre/runbooks/cnpg-primary-failover.md) · [`redis-failover-oversell`](../sre/runbooks/redis-failover-oversell.md) · [`2026-12-04-host-sleep`](../sre/runbooks/2026-12-04-host-sleep.md) | 실제 발생·재현한 장애만 기록 |

**Chaos Mesh**: 2.8.9 가 이 환경(containerd 2.2.1 + Cilium)에서 PodChaos 로 정상 동작했다(약 3분 설치, 무해 테스트 + E3 x3 + E4 4회). NetworkChaos 는 시도하지 않아 미확인이다. **최종 상태**: `smoke.sh prod` 38 PASS([`smoke-final.txt`](../sre/reports/smoke-final.txt)), `verify.sh prod` 는 `kafka.roundtrip.order.paid` 1건만 FAIL — 부하로 커진 토픽(5,479건)을 20초 안에 못 읽는 **검증 스크립트의 확장성 한계**이고 under-replicated 0·lag 0 이다(TS-056, [`verify-final.txt`](../sre/reports/verify-final.txt)). 이 Phase 5 는 구현 측 보고이며 **독립 검증(`/verify-gate 5`)을 거치지 않았다.**

**계획 밖 장애 (호스트 슬립)**: 상세는 §4.6 — 복구 시간 wake 후 노드 9분 · prod 15분 · dev 20분 · 완전 정상화 34분, 데이터 유실 없음.

---

## 4. 트러블슈팅

**결론**: 번호가 붙은 문제 55건(TS-001~057, 028·029 결번)과 번호 없는 문제(준비·절차·검증 지적) 전부를 기록했다. 개발 중 발견된 문제의 성격은 네 부류다 — Linux 에서만 검증된 코드가 Mac 에서 처음 돌며 드러난 환경 문제(Phase 0·1), 단위 테스트가 못 보는 통합 결함(Phase 2), 그리고 **측정 도구와 검증 스크립트 자체의 결함**(Phase 3~4), 그리고 **부하·장애를 걸어야만 나오는 정합성·용량 문제**(Phase 5, TS-053~056). 미해결·부분 해결은 숨기지 않았다(TS-027·042 미해결, TS-007 부분, TS-045 재검증 전, TS-052~056 기록만).

아래 Table 8 에 정리했다.

**Table 8** — 전체 색인 (원문: [`troubleshooting/README.md`](../docs/troubleshooting/README.md), 번호 없는 항목: [`minor-and-process.md`](../docs/troubleshooting/minor-and-process.md))

| ID | Phase | 한 줄 | 상태 |
|---|---|---|---|
| [TS-001](../docs/troubleshooting/README.md#ts-001--원장-쓰기가-트랜잭션-밖에서-실행됨) | 2 | 원장 쓰기가 읽기 풀 autocommit 으로 실행돼 분개 원자성 붕괴 | 해결 · **심층 §4.1** |
| TS-002 | 2 | Kafka 프로듀서 타임아웃 설정 모순 → 전 서비스 발행 불가 | 해결 |
| TS-003 | 0 | Ubuntu 24.04 apt containerd 에 `/etc/containerd` 없음 | 해결 |
| TS-004 | 0 | Tart NAT 대역 `192.168.64` → 실측 `192.168.67` | 해결 |
| TS-005 | 0 | 유실된 Ansible 핸들러 → `ip_forward=0` → preflight 실패 | 해결 |
| TS-006 | 0 | vmnet DNS 응답을 systemd-resolved 가 거부 | 우회 |
| TS-007 | 2 | Trivy CRITICAL/HIGH (Figure 5) | **부분 해결** — 잔여 2건 |
| TS-008 | 0 | `registry.local:5000` 실체 없음 | 해결 |
| TS-009 | 0 | Tart 기본 NAT 의 VM↔VM 차단 → 워커 조인 실패 | 해결 · **심층 §4.2** |
| TS-010 | 0 | Cilium CRD 대기 경쟁 조건 | 해결 |
| TS-011 | 0 | Softnet 이 LoadBalancer VIP 차단 → 고정 NodePort | 해결 · **심층 §4.2** |
| TS-012 | 0 | containerd 2.x 의 v2 레지스트리 설정 동작 검증 | 검증 기록(문제 없음) |
| TS-013 | 1 | MinIO 이미지 전 태그 401 → SeaweedFS 교체 | 해결 |
| TS-014 | 1 | prod overlay 리소스가 `default` NS 로 → CNPG `BootstrapPending` | 해결 |
| TS-015 | 1 | Docker Desktop 에서 port-forward 경유 push 타임아웃 | 우회 (`crane push`) |
| TS-016 | 1→2 | Strimzi 가 `part-of` 라벨 덮어쓰기를 막음 | 부분 해결 |
| TS-017 | 2 | 호스트명이 `redis` 로 시작해 `redis://` 누락 → 재고 서비스 기동 실패 | 해결 |
| [TS-018](../docs/troubleshooting/README.md#ts-018--redisson-락이-연산마다-15초-블록--재고-확정-지연과-간헐-환불) | 2 | Redisson `WAITAOF` 대기로 확정 2~5초 → 주문 간헐 실패 | 해결(장애 주입 미검증) · **심층 §4.3** |
| TS-019 | 2 | 스모크 메트릭 라벨 순서 오탐 | 해결 |
| TS-020 | 2 | 같은 태그 재푸시 → 노드 캐시 구버전 → 0.1.3 상향 | 해결 |
| TS-021 | 3 | `default-deny` 가 카나리 분석 Job 차단 (TS-036 과 같은 사건) | 해결 |
| TS-022 | 3 | Trivy 스캔 Job 이 매번 DB 를 받아 5분 타임아웃 | 해결 (캐시 PVC) |
| TS-023 | 3 | Gatekeeper 라벨 제약이 `Rollout` 을 오탐 | 해결 |
| TS-024 | 3 | PodSecurity 가 먼저 거부해 Gatekeeper 증명 불가 | 해결 |
| TS-025 | 3 | 네트워크 정책 검증 스크립트 결함 3건 (무효 PASS 포함) | 해결 |
| TS-026 | 3 | Vault 데모 스크립트 결함 | 해결 |
| TS-027 | 3 | nginx 사이드카·curl 이미지 CRITICAL | **미해결** |
| TS-030 | 3 | Rollouts 차트 `podLabels` 가 selector 를 깨뜨림 | 해결 |
| TS-031 | 3 | ArgoCD 최소권한 SA 가 list 에서 403 | 해결 |
| TS-032 | 3 | ArgoCD 가 dumb-HTTP Git 을 못 읽음 | 해결 |
| TS-033 | 3 | 같은 태그로 다른 이미지 재푸시 (작업자 실수) | 해결 |
| [TS-034](../docs/troubleshooting/README.md#ts-034--롤백-측정이-이전-리비전의-analysisrun-을-읽음-가짜-02-s) | 3 | 측정 스크립트가 이전 분석을 읽어 가짜 "0.2초 롤백" | 해결 · **심층 §4.4** |
| TS-035 | 3 | `apply -k` 가 patch 어노테이션을 못 지움 | 해결 |
| TS-036 | 3 | 병행 `default-deny` 가 분석 Job 차단 | 해결 |
| TS-037 | 3 | `pipeline.sh` unbound variable · Gradle 캐시로 테스트 미재실행 | 해결 |
| TS-038 | 3 | Rollout 전환 후 스모크가 `0/0` 을 Ready 로 오판할 뻔함 | 해결 |
| TS-039 | 4 | Scouter 공식 이미지 없음 → 직접 빌드, JDK 21 JAXB 크래시 | 해결 |
| TS-040 | 4 | Hubble 메트릭 설정이 DaemonSet 재시작 없이는 미반영 | 해결 |
| TS-041 | 4 | 에이전트 적용 후 카나리 p95 게이트 2회 초과 → 3회차 통과 | 관찰(기준 유지) |
| TS-042 | 4 | 주문 트레이스가 Kafka 경계에서 끊김 | **미해결**(개발 단계) |
| TS-043 | 4 | Hubble 플로우 버퍼가 약 1분 만에 덮임 | 우회 |
| TS-044 | 4 | exemplar 라벨명·`increase()`·중복 record 린트 | 해결 |
| [TS-045](../docs/troubleshooting/README.md#ts-045--tempo-oomkilled-crashloop-그리고-내가-그것을-못-본-이유) | 4 | Tempo OOM CrashLoop — 완료 보고 뒤 발생, 검증이 발견 | 부분 해결(재검증 전) · **심층 §4.5** |
| TS-046 | 4 | 호스트(MacBook) 슬립으로 전체 클러스터 정지 | 해결 — 완전 정상화 34분 · **심층 §4.6** |
| TS-047 | 4 | CNPG 레플리카 pg-main-3 타임라인 분기, 오퍼레이터는 "healthy" 표시 | 해결 (재클론) |
| TS-048 | 4 | chrony 가 685초 지연을 step 하지 않음 (`makestep 1 3`) | 해결 |
| TS-049 | 4 | dev 복구 중 CPU requests 포화 → Kafka Pending → Alloy CrashLoop | 자동 해소 |
| TS-050 | 4 | Vault 가 슬립 후 봉인/무응답 | 해결 |
| TS-051 | 4 | Redis 페일오버 후 카탈로그 일부 파드가 새 master 미추종 | 해결 (파드 재시작) |
| TS-052 | 4 | 알림이 슬립 사고의 핵심 증상을 거의 못 잡음 | **미해결** — 제안만 |
| TS-053 | 5 | 부하에서 환불된 주문의 좌석이 팔린 채 남음(한계 5, 4~15건) | **미해결** — 기록만 |
| [TS-054](../docs/troubleshooting/README.md#ts-054--redis-페일오버-중-초과판매-214건-한계-2) | 5 | Redis 페일오버 중 재고 600 에 PAID 814, 초과판매 214(한계 2) | **미해결** · **심층 §4.7** |
| TS-055 | 5 | 게이트웨이 bulkhead(파드당 25)가 503 원인, 02 에서 시도의 72%(G1) | **미해결** — 기록만 |
| TS-056 | 5 | `verify.sh prod` Kafka 라운드트립 20s 타임아웃(부하 후 토픽 증가, 스크립트 한계) | 미해결 — 기록만 |
| TS-057 | 5 | `measure-mttr.sh redis-kill` 승격 없는 파드 복귀에서 180s 대기, pod-kill 로는 승격 안 됨 | 해결 (pod-failure 우회) |
| A-1~A-6 | 준비 | 설계 문서 이원화, Docker·JDK 21·k6 미설치, kubectl 버전 차이, shellcheck 없음 | A-5·A-6 미조치 |
| B-1~B-7 | 절차 | 실패를 성공으로 보고할 뻔함, 실패 증빙 덮어쓰기, 병렬 에이전트 상호 간섭 등 | 규칙 반영 |

### 4.1 TS-001 — 원장 쓰기가 트랜잭션 밖에서 실행됐다 (Phase 2, 해결)

**결론**: `DataSource` 를 둘 두는 순간 Spring Boot 가 기본 `JdbcTemplate` 생성을 조용히 건너뛰어, 쓰기 트랜잭션 안의 SQL 이 읽기 풀에서 autocommit 으로 실행됐다. 복식부기 불변식이 깨질 수 있는 결함이었고, 실제 PostgreSQL 에 붙는 테스트만 이를 잡았다.

**증상 캡처** ([`gradle-integration-run1-FAILED.log`](../docs/evidence/phase2/gradle-integration-run1-FAILED.log) 99·116·303줄 발췌):

```text
LedgerPostingIT > reconciliationDetectsTampering() FAILED
        org.postgresql.util.PSQLException: ERROR: journal 336b4f33-d724-4da6-9641-4837fe2d55a7 is not balanced: debit=0 credit=0 total=50000.00 lines=0
7 tests completed, 5 failed
```

아래 Figure 18 이 이를 보여 준다.

```mermaid
flowchart LR
    A["증상<br/>COMMIT 시점에 검사돼야 할<br/>지연 제약 트리거가<br/>INSERT 직후 발화"] --> B["좁히기<br/>TransactionTemplate 은<br/>쓰기 풀 트랜잭션을 연다<br/>그런데 SQL 은?"]
    B --> C["원인<br/>readJdbcTemplate 빈 직접 정의<br/>→ 자동구성이 JdbcTemplate 생략<br/>→ 무한정자 주입이 전부 읽기 풀"]
    C --> D["해결<br/>@Primary 쓰기용 JdbcTemplate 명시"]
    D --> E["결과<br/>통합 17/23 → 23/23"]
    style A fill:#fadbd8,stroke:#c0392b
    style E fill:#d5f5e3,stroke:#1e8449
```

**Figure 18** — 증상에서 원인까지: 트랜잭션은 쓰기 풀에서 열렸는데 SQL 이 다른 풀의 커넥션에서 실행됐다. **교훈**: Mock 단위 테스트로는 절대 안 잡히고, 실제 DB 에 붙는 테스트만 잡는다. 같은 실행의 `deadlock detected` 1건은 실패한 선행 테스트의 부수 현상으로 *판단*했고 수정 후 재현되지 않았다.

### 4.2 TS-009 → TS-010 → TS-011 — VM 네트워크 연쇄 (Phase 0, 해결)

**결론**: 같은 Mac 의 선행 프로젝트가 문서로만 남겨 둔 제약이 한 번에 연쇄로 드러났다. VM 간 통신을 열자(TS-009) 이번엔 VIP 가 막혔고(TS-011), 크로스 클러스터 접점 전체를 고정 NodePort 로 바꿨다. 중간의 TS-010 은 빠른 클러스터에서만 실패하는 타이밍 버그였다.

**증상 캡처 1** ([`up-run4.log`](../docs/evidence/phase0/up-run4.log), `kubeadm join` 실패 줄의 일부):

```text
dial tcp 192.168.67.27:6443: connect: no route to host
```

**증상 캡처 2** ([`lb-vip-vs-nodeport.txt`](../docs/evidence/phase0/lb-vip-vs-nodeport.txt) 전문):

```text
# 2026-12-04 LB VIP vs NodePort reachability under tart --net-softnet-allow=0.0.0.0/0
host -> http://192.168.67.201:5000/v2/ (Cilium LB-IPAM VIP): curl (28) timeout, arp: 192.168.67.201 incomplete on bridge103
prod-w1 -> http://192.168.67.201:5000/v2/: curl (7) could not connect
host -> http://192.168.67.{27,28,29}:32689/v2/ (NodePort): 200 200 200
prod-w1 -> http://192.168.67.28:32689/v2/ (NodePort, cross-cluster): 200
```

아래 Figure 19 이 이를 보여 준다.

```mermaid
flowchart LR
    S1["TS-009<br/>워커 join 5분 타임아웃<br/>ARP INCOMPLETE"] -->|"원인: 기본 NAT 의 VM 간 격리<br/>해결: softnet allow-all"| S2["TS-010<br/>Cilium CRD NotFound<br/>(helm --wait ≠ CRD 등록)"]
    S2 -->|"폴링 후 wait"| S3["TS-011<br/>LB VIP 도달 불가<br/>같은 서비스 NodePort 는 200"]
    S3 -->|"대조 실험 → 원인: Softnet 이<br/>DHCP 아닌 IP 송신 차단"| S4["계약 변경<br/>고정 NodePort 접점"]
    style S1 fill:#fadbd8,stroke:#c0392b
    style S3 fill:#fadbd8,stroke:#c0392b
    style S4 fill:#d5f5e3,stroke:#1e8449
```

**Figure 19** — 한 번 고치면 다음 제약이 드러나는 연쇄. TS-011 은 같은 서비스의 NodePort 로 대조 실험해 "VIP 만 안 된다"를 확정했다. **교훈**: 설계 문서의 가정(NAT 대역, VIP)은 호스트별로 실측해야 하고, 한 번 성공한 스크립트가 옳다는 보장은 없다(TS-010). 비용: 접점 설계가 바뀌었고 노드 IP(DHCP)가 바뀌면 엔드포인트가 바뀌므로 `status.sh` 에 IP drift 검사를 둬야 했다.

### 4.3 TS-018 — Redisson 락이 연산마다 1~5초 블록했다 (Phase 2, 해결)

**결론**: Redisson 3.52 는 Sentinel 구성에서 락 획득·해제 직후마다 `WAITAOF 1 2 1000` 을 보낸다. Redis 가 `appendfsync everysec` 라 호출이 최대 1초씩 블록돼 재고 확정이 2~5초 걸렸고, 주문 서비스의 타임아웃을 넘으면 결제 환불(HTTP 402)로 이어졌다. **1차 수정은 부족했고**(옵션이 호출 자체를 끄지 않음) 2차로 해결했다.

**증상 캡처** ([`smoke-dev-run2-FAILED.log`](../docs/evidence/phase2/deploy/smoke-dev-run2-FAILED.log) 발췌):

```text
FAIL order.create.status: expected '201' got '402'
FAIL order.create.body-status: expected 'PAID' got 'PAYMENT_FAILED'
FAIL order.replay.status: expected '201' got '402'
FAIL db.payments.succeeded: expected '1' got '0'
FAIL db.ledger.journal_entry-for-order: expected '1' got '0'
```

아래 Figure 20 이 이를 보여 준다.

```mermaid
flowchart TB
    A["증상: 스모크 주문 402<br/>직접 호출 reserve 5~10 ms인데<br/>confirm · release 만 1.7~5.1 s"] --> B["가설: 락 해제/확정 경로 지연"]
    B --> C["Redis MONITOR<br/>EVALSHA → WAITAOF 1 2 1000 → ..."]
    C --> D["1차: setCheckLockSyncedSlaves false<br/>바이트코드 확인 결과 WAITAOF 는 남음<br/>confirm 평균 2.0 s 그대로"]
    D --> E["2차: + setSlavesSyncTimeout 10<br/>confirm 5회 78~188 ms"]
    E --> F["dev 스모크 5/5 · prod 3/3 PASS"]
    style D fill:#fdebd0,stroke:#b9770e
    style F fill:#d5f5e3,stroke:#1e8449
```

**Figure 20** — 가설 → `MONITOR` 로 원인 확정 → 1차 수정 실패 → 2차 수정. **트레이드오프(미검증)**: 락이 "복제본 2대의 AOF fsync 확인 뒤" 성립한다는 보장이 사라진다. 이 락은 멱등한 Lua + PG 경로를 직렬화할 뿐이라 영향이 작다고 *판단*했으나 장애 주입으로 검증하지 않았다. Phase 5 E4 는 `WAITAOF` 제거와 무관하게 페일오버 후 재고 보존식이 어긋나고 초과판매가 난다는 것을 보였으나(§4.7), 이 락 경로 자체의 영향은 분리해 시험하지 않았다. 같은 수정 중에 한계 2(Redis 비동기 복제)는 그대로다.

### 4.4 TS-034 — 가짜 측정값을 스스로 잡았다 (Phase 3, 해결)

**결론**: 롤백 측정 스크립트가 "가장 최근 AnalysisRun"의 상태를 읽었는데, 새 리비전의 분석은 카나리 파드가 Ready 가 된 뒤에야 생긴다. 그 전에는 직전 불량 리비전의 `Failed` 가 보여 **"배포 0.2초 만에 롤백 완료"** 라는 거짓 수치가 3번 기록됐다. 값이 너무 좋아서 측정 도구를 의심했고, 거짓 실행본은 삭제하지 않고 `superseded/` 에 보존했다.

**증상 캡처** ([`superseded/drill-bad-run2-FAILED-stale-analysisrun-summary.json`](../docs/evidence/phase3/cicd/superseded/drill-bad-run2-FAILED-stale-analysisrun-summary.json) 일부):

```text
 "first_canary_ready": "13:12:37.195",
 "analysis_failed_observed": "13:12:25.186",
 "recovered_canary_gone": "13:12:25.186",
 "sec_deploy_to_detect": 0.2,
 "sec_deploy_to_recovered": 0.2
```

아래 Figure 21 이 이를 보여 준다.

```mermaid
flowchart LR
    A["가짜 값: 감지 시각 13:12:25<br/>이 카나리 Ready 시각 13:12:37 보다 12초 앞선다"] --> B["모순 발견<br/>실패가 준비보다 먼저?"]
    B --> C["원인: 이전 리비전의<br/>Failed AnalysisRun 을 읽음<br/>(같은 불량 템플릿 → 같은 해시)"]
    C --> D["수정: 드릴 시작 시점의 최대 revision 기록<br/>그보다 큰 revision 만 인정"]
    D --> E["유효 5회: 20.2~21.5 s<br/>정상 실행본과 거짓 실행본 분리 보존"]
    style A fill:#fadbd8,stroke:#c0392b
    style E fill:#d5f5e3,stroke:#1e8449
```

**Figure 21** — 증거의 논리적 모순(실패 감지 시각이 카나리 준비 시각보다 앞섬)이 가짜 값의 신호였다. **교훈**: 실측값이 너무 좋으면 측정 도구부터 의심한다. 수정 뒤 성공값 20.2~21.9 s 는 Figure 6 이다. 같은 부류로 TS-025(PASS 인데 무효였던 실행), TS-038(`0/0` Ready)을 구현 측이 스스로 잡았다.

### 4.5 TS-045 — 완료 보고 뒤에 Tempo 가 OOM 으로 죽었고, 독립 검증이 발견했다 (Phase 4, 재검증 전)

**결론**: 구현 측 완료 보고의 "Tempo 421Mi / limit 1Gi"는 설치 직후 한 시점의 `kubectl top` 이었다. 그 뒤 에이전트가 붙은 파드 19개가 스팬을 지속 공급해 WAL 이 쌓였고, 재기동 시 WAL 블록을 parquet 로 완성하는 임시 메모리가 1Gi 를 넘어 OOMKilled → CrashLoop 에 빠졌다. 단발 수치로 "안정"이라 말한 것이 근본 실수였고, 이것이 Gate 4 FAIL 의 한 원인이다.

**증상 캡처** ([`02-describe.txt`](../docs/evidence/phase4/tempo-oom/02-describe.txt) · [`03-logs-previous.txt`](../docs/evidence/phase4/tempo-oom/03-logs-previous.txt)):

```text
      Reason:       CrashLoopBackOff
      Reason:       OOMKilled
      Exit Code:    137
level=info ts=2026-12-04T06:30:35.52087098Z caller=app.go:213 msg="Tempo started"
level=info ts=2026-12-04T06:30:40.533456546Z caller=flush.go:267 msg="completing block" tenant=single-tenant block=f65df255-7057-44fc-9253-282ce52e3bbf
```

아래 Figure 22 이 이를 보여 준다.

```mermaid
flowchart TB
    A["Gate 4 검증: Tempo CrashLoop<br/>exemplar 0, datasource no route"] --> B["WAL 폭주? → 아님<br/>WAL 61 MB · 블록 360 KB"]
    B --> C["힙 프로파일: parquet-go 버퍼 상위<br/>= 블록 완성 시 일시 메모리"]
    C --> D["입력 스팬 약 117/s<br/>60% 가 OutboxRelay.poll"]
    D --> E["조치: limit 2Gi · GOMEMLIMIT · 소음 스팬 필터<br/>자체 감시 알림 6종(고장 중 firing 확인)"]
    E --> F["약 11분 재시작 0<br/>이후 클러스터 정지로 재검증 미수행"]
    style A fill:#fadbd8,stroke:#c0392b
    style F fill:#fdebd0,stroke:#b9770e
```

**Figure 22** — 좁혀 간 과정: 디스크 문제를 배제하고 힙 프로파일로 블록 완성 메모리를 지목했다. 조치 효과 중 **스팬률 감소는 미측정**이다.

아래 Figure 23 이 이를 보여 준다.

![Tempo 메모리](./figures/chart-tempo-memory.png)

**Figure 23** — 조치 후 관측 구간(06:36~06:46Z, 재시작 0): 기동 직후 1,233 Mi 가 1 Gi limit 을 넘으므로 1 Gi 로는 모자랐고 2 Gi 가 필요하다는 실측이다. 06:40 의 69 Mi 두 줄은 CSV 원문 값 그대로이며 원인은 확인하지 못했다. 데이터: [`09-tempo-stability-15min.csv`](../docs/evidence/phase4/tempo-oom/09-tempo-stability-15min.csv).

**교훈**: 시점 하나의 `top` 으로 "안정"을 말하지 않는다 — 안정 표기는 재시작 0 과 시간 범위를 함께 적는다. 관측 스택도 감시 대상이므로 자체 알림을 먼저 넣고 고장에 firing 되는 것을 확인한 뒤 고쳤다. 남은 위험: 2 Gi 가 platform 워커(8Gi)에 얹히는 총량 재확인, `tail_sampling` 이 카탈로그 읽기를 전부 남겨 부하 시 스팬 수가 클 수 있음. Phase 5 의 부하·장애 전 구간(약 70분)에서 `tempo-0` 재시작은 0 이었으나(최종 age 73m) **스팬률은 측정하지 않았고** `delete pod` 재시작 검증과 주문 1건 재조회도 하지 않았다.

### 4.6 TS-046 — 노트북 덮개가 닫혀 클러스터 전체가 멈췄다 (해결, 완전 정상화 34분)

**결론**: 15:39:55 에 Mac 이 클램셸 슬립에 들어가 VM 9대가 약 15분 멈췄다. 깨어난 뒤 **노드 9/9 까지 약 9분 · prod 파드 약 15분 · dev 약 20분 · 완전 정상화 약 34분**(wake 15:55:02 → 16:29), **데이터 유실은 없었다**(PG `reservation` 30행 = Redis `resv:*` 30키). 수동 조치 4건이 필요했고(시계 교정 `fix-clock.sh`, Vault `init-unseal.sh`, `pg-main-3` 재클론, 카탈로그 오래된 파드 재시작), **알림은 이 사고의 핵심 증상을 대부분 놓쳤다**(TS-052, 제안만 있고 미적용). 최종 `smoke.sh prod` 38 PASS · `netpol-verify` 18/18. 런북: [`2026-12-04-host-sleep.md`](../sre/runbooks/2026-12-04-host-sleep.md).

**증상 캡처 1** ([`pmset-sleep-wake.txt`](../docs/evidence/phase4/host-sleep/pmset-sleep-wake.txt) 첫 줄과 마지막 줄):

```text
2026-12-04 15:39:55 +0900 Sleep               	Entering Sleep state due to 'Clamshell Sleep':TCPKeepAlive=active Using AC (Charge:100%) 3 secs    
2026-12-04 15:55:02 +0900 Wake                	Wake from Deep Idle [CDNVA] : due to smc.70070000 lid SMC.OutboxNotEmpty/UserActivity Assertion Using AC (Charge:100%)           
```

**증상 캡처 2** ([`clock-skew-and-makestep.txt`](../docs/evidence/phase4/host-sleep/clock-skew-and-makestep.txt) 일부, 교정 후 마지막 줄 포함):

```text
platform-cp skew_before=-686s skew_after=-686s
prod-cp skew_before=-685s skew_after=0s
all nodes within 2s
```

**증상 캡처 3** (복구 직후 prod: [`verify-prod-after-wake.log`](../docs/evidence/phase4/host-sleep/verify-prod-after-wake.log) · [`smoke-prod-after-wake.log`](../docs/evidence/phase4/host-sleep/smoke-prod-after-wake.log) 발췌):

```text
FAIL cnpg.replication.streaming: expected '2' got '1'
FAIL catalog.cache.key-populated-after-miss: expected '1' got '0'
FAIL inventory.stock.after-order: expected '98' got ''
RESULT FAIL (prod)
```

dev 는 같은 시점에 `verify` · `smoke` 모두 `RESULT PASS (dev)` 였다. 복구 후 prod 는 [`smoke-prod-final2.log`](../docs/evidence/phase4/host-sleep/smoke-prod-final2.log) 38 PASS 로 확인했다.

아래 Figure 24 가 이를 보여 준다.

```mermaid
flowchart LR
    T0["15:39:55 클램셸 슬립<br/>VM 9대 정지"] --> T1["15:55:02 Wake<br/>약 15분 정지"]
    T1 --> T2["16:04 노드 9/9 (wake 후 9분)<br/>VM 시계 -685 s"]
    T2 --> T3["16:05 수동 시계 교정<br/>'all nodes within 2s'"]
    T3 --> T4["prod: PG 분기 · Redis 페일오버<br/>Vault 봉인 · 파드 CrashLoop"]
    T4 --> T5["16:20 pg-main-3 재클론 · 16:21 catalog 재시작<br/>16:26 Vault unseal (prod 약 15분 + 수동)"]
    T5 --> T6["16:28~29 smoke prod 38 PASS<br/>완전 정상화 34분 · 유실 0"]
    T3 --> D1["dev: 20분 안에 정상"]
    style T0 fill:#fadbd8,stroke:#c0392b
    style T4 fill:#fdebd0,stroke:#b9770e
    style T6 fill:#d5f5e3,stroke:#1e8449
    style D1 fill:#d5f5e3,stroke:#1e8449
```

**Figure 24** — 정지 → 복귀 → 시계 교정 → 수동 복구 4건 → 정상화. Redis 는 Sentinel 이 redis-1 → redis-2 로 승격(약 16:03)했지만 이 사고에서는 재고 유실이 없었다. Phase 5 의 E4d 에서 같은 종류의 페일오버가 초과판매를 냈으므로(§4.7) "유실 없음"은 이 사건의 부하 조건에서 확인된 값이다. `pg-main-3` 은 옛 TL2 WAL 이 새 TL3 과 어긋나(`Refusing to restore future timeline history file`) 재클론했다(TS-047, 재클론 전 행 수 orders 27 · outbox 54 · journal_entry 27 · ledger_posting 81 · reservation 27, [`pg-rowcounts-before.txt`](../docs/evidence/phase4/host-sleep/pg-rowcounts-before.txt)).

**교훈**: 호스트 전원 정책이 곧 클러스터 가용성이다. 계획된 카오스 실험 전 슬립 방지(`host-awake.sh`; 덮개 슬립은 `sudo pmset -a disablesleep 1` 을 사용자가 결정해야 막힌다)가 전제이고, 시계 step(`makestep 1.0 -1`, 9대 적용)·`status.sh` 시계 경고·`HOWTOUSE.md` 절차를 재발방지로 넣었다. 노드 NotReady·복제 중단·Vault 봉인 알림은 **미적용**이다.

### 4.7 TS-054 — Redis 페일오버 중 재고 600 에 주문 814건이 팔렸다 (Phase 5, 미해결)

**결론**: 한계 2("페일오버 시 응답한 재고 차감이 사라질 수 있다")를 코드 대조로 *예상*했고, 부하 중 master 를 불능으로 만들자 **초과판매 214건**으로 실제 재현됐다. 동시성 테스트(23/23)·평시 부하(초과판매 0)로는 보이지 않던 것이다. 수정은 하지 않았다(개발 단계 이월).

**증상 캡처** ([`e4-redis-kill/d-podfailure-600-oversell/verify.txt`](../sre/reports/e4-redis-kill/d-podfailure-600-oversell/verify.txt) 발췌):

```text
orders by status: PAID=814, PAYMENT_FAILED=45, SOLD_OUT=59
oversell=214 duplicate_charge_rows=0 ledger_diff=0.00
```

아래 Figure 25 가 이를 보여 준다.

```mermaid
flowchart LR
    A["가설: 비동기 복제라<br/>승격 시 최근 차감이 사라진다"] --> B["a: 파드 kill<br/>7초 만에 복귀 · 승격 없음<br/>초과판매 0"]
    B --> C["pod-failure 45s 로 변경<br/>(TS-057)"]
    C --> D["b: 재고 3,000<br/>승격 T0+2.69 s · I3 +204<br/>한도 미초과"]
    D --> E["d: 재고 600<br/>승격 T0+2.79 s<br/>PAID 814 > 600"]
    E --> F["원장은 일치 (장부차 0)<br/>메커니즘은 미규명"]
    style B fill:#d5f5e3,stroke:#1e8449
    style E fill:#fadbd8,stroke:#c0392b
    style F fill:#fdebd0,stroke:#b9770e
```

**Figure 25** — 재현까지의 좁히기. 단순 파드 kill 로는 승격이 안 나 대조군이 됐고, 승격이 나는 `pod-failure` 에서 재고 여유가 줄수록 +204 가 초과판매 214 로 바뀌었다. **교훈**: "초과판매 0"은 조건부 사실이다 — 저장소가 교체되는 순간을 시험하기 전에는 Table 4 의 0 을 일반화하면 안 된다. 한계: 승격 2회, 주입 방식 `pod-failure`, +204/+251 이 사라진 경로(복제 지연 대 AOF)는 레플리카 offset 미캡처로 확정하지 못했다.

---

## 5. 검증 방법론 — 구현자와 검증자를 분리한 Gate

**결론**: 구현 에이전트가 "완료"라고 보고해도 독립 검증 에이전트(`gate-verifier`)가 같은 명령을 다시 실행해 **ALL PASS 일 때만** Gate 를 통과시켰다. 그 결과 구현 측이 보지 못한 결함이 Gate 2·3·4 에서 실제로 나왔고, Gate 2·4 는 FAIL 로 남았다.

아래 Figure 26 이 이를 보여 준다.

```mermaid
flowchart LR
    IMPL["구현 에이전트<br/>코드 · 인프라 · 증빙"] -->|"완료 보고"| GV{"gate-verifier<br/>독립 재실행 · 읽기 전용"}
    GV -->|"ALL PASS"| DONE["메인 세션이<br/>PROGRESS.md 를 DONE 으로 갱신"]
    GV -->|"FAIL 있음"| FIX["원인 수정 후 재검증<br/>또는 사용자 방침으로 이월"]
    FIX --> GV
    G2["Gate 2: 서킷브레이커 503 · Trivy 14"] -.-> GV
    G3["Gate 3: 계약 누락 · fail-open"] -.-> GV
    G4["Gate 4: Tempo OOM · 트레이스 단절"] -.-> GV
    G5["Gate 5: 독립 검증 미수행"] -.-> GV
    style G2 fill:#fadbd8,stroke:#c0392b
    style G4 fill:#fadbd8,stroke:#c0392b
    style G5 fill:#f4f6f6,stroke:#7f8c8d,stroke-dasharray: 5 5
    style G3 fill:#fdebd0,stroke:#b9770e
    style DONE fill:#d5f5e3,stroke:#1e8449
```

**Figure 26** — Gate 체계의 루프와 실제 검증이 잡은 것. FAIL 은 기준을 낮추지 않고 원인을 수정하거나 사용자 방침으로 개발 단계로 이월했다.

아래 Table 9 에 정리했다.

**Table 9** — Gate 가 실제로 잡은 것과 비용 (출처: [`PROGRESS.md`](../PROGRESS.md) §1, [`minor-and-process.md`](../docs/troubleshooting/minor-and-process.md) §C)

| Gate | 검증이 잡은 것 | 처리 | 확인된 비용 |
|---|---|---|---|
| 0 | kubectl 버전 차이, `shellcheck` 없음, cp 메모리 33~40% | 미조치 | — |
| 1 | 백업 사이드카 requests/limits 누락, `part-of` 라벨 불일치, 토픽 수 11 → 실제 13, 계약의 MinIO 표기 | 해결 (Kafka 파드 라벨만 예외, TS-016) | 후속 재검증 때 `verify.sh` 가 운영 토픽에 마커를 남겨 DLQ 건수를 부풀림(O5) |
| 2 | **서킷브레이커가 정상 주문 35/60 을 503 으로 거절**, **Trivy CRITICAL 14**, dev 워커 CPU requests 82% | **FAIL, 미해결·이월** | 검증자가 `clean build integrationTest --rerun-tasks --no-build-cache` 와 Trivy 를 전부 재실행 |
| 3 | 계약 문서에 포트 30532·30080 누락, Gatekeeper 웹훅 fail-open, nginx·curl 이미지 CRITICAL | 문서는 해결, 나머지 미해결 | 병렬 작업 간섭으로 카나리 분석이 약 7분 차단(B-5) |
| 4 | **구현 완료 보고 뒤의 Tempo OOM CrashLoop**, 주문 트레이스의 Kafka 단절 | **FAIL**, OOM 조치 적용·재검증 전 | 조치 후 약 11분 관측 뒤 클러스터 정지로 재검증 미수행 |
| 5 | **검증 자체를 수행하지 않음** — Phase 5 결과는 구현 측 보고(`smoke.sh prod` 38 PASS, `verify.sh prod` 1건 FAIL) | 독립 재실행 전까지 PASS 로 표기하지 않음 | — |

**비용(시간)**: Gate 별 소요 시간은 **기록하지 않았다 — 미측정**. 위 열은 문서에 남은 비용 사실만 적었다. 모든 Phase 0~4 의 기록은 2026-12-04 하루 안에 있다([`PROGRESS.md`](../PROGRESS.md) 의 일자). 또한 구현 측이 스스로 잡은 것(TS-025·033·034·038)과 검증이 잡은 것(Tempo OOM, 서킷브레이커 503, 계약 누락)은 성격이 다르다 — 전자는 "측정 도구의 결함", 후자는 "구현자가 보지 않은 시점·경로의 결함"이었다.

---

## 6. 알려진 한계와 다음 단계

**결론**: 통합 테스트가 통과한 코드에도 저장소 교체 순간과 서비스 경계에서 초과판매·중복결제·장부 오차를 깨뜨릴 수 있는 구멍 11개가 있다. 코드 대조로 찾았고 Phase 5 에서 **한계 2(초과판매 214)와 5(15건)를 실험으로 재현**했다. 한계 3·4·6 은 해당 실험을 하지 않아 미재현이다. 사용자 방침에 따라 측정을 끝낸 뒤 개발 단계에서 고친다.

아래 Table 10 에 정리했다.

**Table 10** — 알려진 한계 요약 (원문 [`known-limitations.md`](../docs/known-limitations.md), 심각도는 작성자 판단이며 측정값이 아님)

| # | 한 줄 | 깨질 수 있는 약속 | 심각도 | Phase 5 재현 |
|---|---|---|---|---|
| 1 | 대사가 장부 DB 안의 두 표만 비교해 유실 이벤트를 못 찾는다 | 장부 오차 0 | 높음 | 부분 (교차 대사 I6) |
| 2 | Redis 페일오버 시 응답한 재고 차감이 사라질 수 있다 | 초과판매 0 | 높음 | **재현됨** — 초과판매 214 (E4d, §4.7) |
| 3 | `min-replicas-to-write` 없음 → 고립된 옛 master 가 쓰기 수락 | 초과판매 0 | 중간 | 미실행 (NetworkChaos 미시험) |
| 4 | 결제·확정 후 저장 전 사망 주문을 정리하는 장치 없음 | 중복결제 0 | 높음 | 미실행 (E1 WAS 파드 kill) |
| 5 | 확정 응답 유실 시 환불됐지만 좌석은 팔린 상태 | 재고 정합성 | 중간 | **재현됨** — 부하에서 자연 발생 4~15건/실행 (02: 15건, 1.5%) |
| 6 | 서로 다른 토픽 사이의 순서 미보장 | 수신 측 가정 | 낮음~중간 | 미실행 (E5 Kafka) |
| 7 | DLQ 경로 3개 토픽뿐, 설정 누락 시 조용히 버림 | 감사 완전성 | 낮음~중간 | — |
| 8 | 입장 토큰 1회용 아님 · 6시간 유지 · `userId` 미인증 | 대기열 공정성 | 중간 | 부하 02 가 토큰 재사용에 의존(수요 1,500 = 500 x 3) |
| 9 | 컨트롤 플레인 1대 → 죽은 동안 PG 자동 승격 불가 | MTTR 목표 | 중간 | E3 는 CP 생존 조건에서만 측정, CP 장애는 미실행 |
| 10 | 모의 결제기의 멱등성이 프로세스 메모리 맵, 환불은 빈 함수 | 중복결제 0 | 높음(운영 전 필수) | — |
| 11 | Spring Framework 6.2.19 CRITICAL 2건(이미지당) | CRITICAL 0 | 높음 | — |

배포 스모크에서 관찰한 O1~O5(재시도·DLQ 토픽이 그룹 간 공유돼 실패가 복제됨 등)와 Gate 2 의 G1(서킷브레이커)·G3(워커 오버커밋)은 같은 문서에 있다. G1 은 Phase 5 에서 원인이 확증됐다(파드당 bulkhead 25 초과분, Table 1).

아래 Table 11 에 정리했다.

**Table 11** — 미측정·미수행 목록

| 구분 | 항목 |
|---|---|
| 미실행 (Phase 5 축소 실행, 스크립트 준비됨) | Read RPS·p95·캐시 적중률(`sre/k6/01-read-spike.js`, `cache-ratio.sh`) · HPA 연쇄(`03`)·soak(`04`) · 카오스 E1 WAS 파드 kill · E2 카나리 지연 · E5 Kafka 브로커 · E6 Redis 고립 · PDB · NetworkChaos · 백업 restore · 대시보드 스크린샷(Prometheus API JSON 으로 대체) |
| 미수행 (검증) | **Gate 5 독립 검증(`/verify-gate 5`)** |
| 미수행 (Phase 3) | Istio mTLS · Keycloak · 서비스의 Vault 실사용 · `data` NS 네트워크 정책 · ArgoCD 의 GitHub Sync(미푸시) |
| 재검증 전 | Tempo 조치(`kubectl delete pod tempo-0` 재시작 검증, 주문 1건 재조회, 부하 시 스팬률, 회귀 스위트) |

아래 Table 12 에 정리했다.

**Table 12** — 개발 단계로 이월한 것

| 이월 항목 | 이유 |
|---|---|
| Spring Boot 4(Framework 7) 마이그레이션 | CRITICAL 0 을 만족하는 유일한 경로 (TS-007, 한계 11) |
| 트레이스 Kafka 전파 | `services/` 수정 필요 — 릴레이가 envelope 의 traceparent 를 부모로 복원하거나 span link 추가 (TS-042) |
| 게이트웨이 서킷브레이커 | 원인 미확정, 정상 409 를 실패로 세는지 등 확인 필요 (G1) |
| nginx 사이드카·curl 이미지 CRITICAL | 사용자 방침(측정 후 개발), 새 태그 존재 여부 미확인 (TS-027) |
| 한계 1~10 의 수정 | 발견만 했고 수정하지 않음 — 특히 한계 2(초과판매 214)·5(환불 후 좌석 팔림) 재현 완료 |
| 게이트웨이 bulkhead·속도 제한 재조정 | 성공 TPS 12.15 의 지배 요인(Table 1). 조정 후 서버 용량 재측정 필요 |
| 검증 스크립트 `verify.sh` Kafka 라운드트립 | 부하 후 토픽 증가로 20 s 타임아웃(TS-056) |
| 슬립·고장 알림 | 노드 NotReady·복제 중단·Vault 봉인·Sentinel 전환 알림 미적용(TS-052) |

---

## 7. 재현 방법

**결론**: 평소에는 이미 떠 있는 클러스터의 상태 확인(`status.sh`·`smoke.sh`)과 접속 주소만 보면 되고, 처음부터 재구축하는 순서·코드 변경 후 절차는 [`HOWTOUSE.md`](../HOWTOUSE.md) 에 있다. 확인하지 못한 경로(전체 정지 후 재기동)는 거기에 "미검증"으로 표시돼 있다. 호스트가 슬립하지 않도록 한 뒤 실행해야 한다(§4.6). Phase 5 재실행은 [`sre/README.md`](../sre/README.md)·[`sre/scripts/run-load.sh`](../sre/scripts/run-load.sh) 를 따른다.

| 목적 | 시작 문서 |
|---|---|
| 상태 확인 · 켜고 끄기 · 접속 주소 | [`HOWTOUSE.md`](../HOWTOUSE.md) §2~§3 |
| 처음부터 구축 | [`HOWTOUSE.md`](../HOWTOUSE.md) §5, [`infra/cluster/README.md`](../infra/cluster/README.md) |
| 서비스 코드 · 테스트 | [`services/README.md`](../services/README.md) |
| 개념을 먼저 이해 | [`edudoc/README.md`](../edudoc/README.md) |

---

## 부록 A. 문서 지도

아래 Table 13 에 정리했다.

**Table 13** — 이 보고서가 인용하는 문서

| 영역 | 문서 |
|---|---|
| 상태·계약 | [`PROGRESS.md`](../PROGRESS.md) · [`CONTRACTS.md`](../CONTRACTS.md) · [`docs/platform-contract.md`](../docs/platform-contract.md) |
| 구축 | [`infra/cluster/`](../infra/cluster/README.md) · [`infra/data-ha/`](../infra/data-ha/README.md) · [`infra/k8s/`](../infra/k8s/README.md) · [`infra/cicd/`](../infra/cicd/README.md) |
| 보안 · 관측 · 서비스 | [`secops/`](../secops/README.md) · [`observability/`](../observability/README.md) · [`services/`](../services/README.md) |
| SRE | [`sre/`](../sre/README.md) · 실측 [`sre/reports/`](../sre/reports/README.md) · 런북 [`sre/runbooks/`](../sre/runbooks/) |
| 문제 · 한계 | [`troubleshooting/`](../docs/troubleshooting/README.md) · [`minor-and-process.md`](../docs/troubleshooting/minor-and-process.md) · [`known-limitations.md`](../docs/known-limitations.md) |
| 교재 · 사용법 | [`edudoc/`](../edudoc/README.md) · [`edudoc/REVIEW.md`](../edudoc/REVIEW.md) · [`HOWTOUSE.md`](../HOWTOUSE.md) |
| 증빙 원문 | [`docs/evidence/`](../docs/evidence/) phase0~4 · [`sre/reports/`](../sre/reports/) (Phase 5) |
| 이 보고서 | [`figures/`](./figures/) · [`PHASE5-PLACEHOLDERS.md`](./PHASE5-PLACEHOLDERS.md)(채움 이력) |

## 부록 B. 문서 간 수치 차이 (발견한 대로)

아래 Table 14 에 정리했다.

**Table 14** — 같은 사실을 다르게 적은 곳. 이 보고서는 증빙 원문 쪽을 따랐다.

| 항목 | 한쪽 | 다른 쪽 | 보고서의 선택 |
|---|---|---|---|
| 에이전트 적용 후 파드 메모리 증가 | `PROGRESS.md`: +100~130 Mi | 증빙 `prod-before/after.txt` 의 edge-gateway 평균 +80 | 두 값을 모두 적음(Figure 16) |
| 롤백 분석 실패 감지 시간 | `infra/cicd/README.md`: 19.4~20.4 s | `drill-bad-run1-summary.json`: 20.7 s | 배포→복귀 합계(20.2~21.9)만 인용 |
| Phase 1 이 만든 토픽 수 | `CONTRACTS.md` 매핑표: 11개 | Gate 1 실측·`PROGRESS.md`: 13개 | 13 |
| TS-045 상태 | `PROGRESS.md`: "해결 (재검증 전)" | 트러블슈팅 요약표: "부분 해결" | "부분 해결(재검증 전)" |
| `HOWTOUSE.md` Grafana 접속 | "Phase 4 설치 중 — 아직 접속 불가" | Phase 4 대시보드 캡처 존재 | 캡처를 따름(문서가 낡음) |
| TS-046 복구 수치 | 이전 판: "복구 진행 중" | 본문 완성: 9분·15분·20분·34분 | **해소** — 확정 수치(§4.6) |
| 한계 2·3·5·9 "재현 안 됨" | 이전 판: 코드 대조뿐 | `known-limitations.md` 의 "실험 결과(2026-12-04)" 줄 | **해소** — 2·5 재현, 3 미실행, 9 CP 생존 조건 한정 |
| 보고서 Phase 5 자리표시 | 이전 판: Phase 5 자리표시 16개 | 이 판: 전부 채움 또는 "미실행" | **해소**([`PHASE5-PLACEHOLDERS.md`](./PHASE5-PLACEHOLDERS.md)) |
