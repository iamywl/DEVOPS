> ⚠️ **폐기된 스냅샷 (2026-12-04 체크아웃 기준).** 이 문서는 현재 `main` 과 맞지 않는다. 기록 보존용이며 사실 근거로 쓰지 않는다. 경위: [`../README.md`](../README.md)

# 🛡 04 — 취약점 · 한계 · 리스크 (Vulnerabilities, Limits & Risks)

> **성격**: 저장소 소유자 관점의 방어적 자체 점검(Self-Review) 문서입니다. 수정·배포 없이 **코드를 읽어서 확인한 사실만** 기록했습니다.
> **기준 시점**: 2026-12-22, 커밋 `f71d95e`.
> **전제**: Phase 0~2는 **코드만 존재**(클러스터 미실행, `./gradlew build` 단위 테스트 35/35만 통과 — `PROGRESS.md:12-14`), Phase 3~6 산출물(`secops/`, `observability/`, `sre/`, `portfolio/`, `infra/cicd/`, `.github/`)은 **디렉토리 자체가 없음**.
> 따라서 아래 항목은 전부 **정적 분석(코드 리딩) 결과**이며, 런타임 재현·실측은 하지 않았습니다. 수치(성능·MTTR 등)는 하나도 만들어 넣지 않았습니다.

**분류 기준**

| 태그 | 의미 |
|---|---|
| **① 결함** | 현재 코드에 실재하는 확정 결함 (Phase 3+가 와도 자동으로 해결되지 않음) |
| **② 이연** | 계획서가 Phase 3+로 미뤄 둔 알려진 공백 (지금은 무방비) |
| **③ 환경** | 단일 Mac · Tart VM 랩 환경의 본질적 한계 |

---

## 1. 리스크 지도 (Overview)

```mermaid
flowchart TB
    subgraph A["A. 애플리케이션 보안"]
        A01["A-01 Critical<br/>결제 금액을 클라이언트가 결정"]
        A02["A-02 High<br/>사용자 인증·인가 없음"]
        A03["A-03 High<br/>입장 토큰 재사용 → 무제한 주문"]
        A06["A-06 High<br/>/internal/* 무인증"]
        A04["A-04 Medium<br/>X-Forwarded-For 위조 → Rate Limit 우회"]
    end
    subgraph B["B. 정합성 · 일관성"]
        B01["B-01 High<br/>Redis 페일오버 시 초과판매 가능 + DB 백스톱 없음"]
        B04["B-04 High<br/>대사가 자기 자신만 검증 + DLQ 재처리 없음"]
        B02["B-02 Medium<br/>confirm 모호 실패 → 재고 누수"]
        B03["B-03 Medium<br/>결제 후 크래시 구간 복구 없음"]
    end
    subgraph C["C. 인프라 · 플랫폼"]
        C01["C-01 High<br/>NetworkPolicy 전무"]
        C02["C-02 High<br/>Kafka 평문 · 무인증"]
        C06["C-06 High<br/>단일 Mac SPOF · local-path"]
        C05["C-05 Medium<br/>Sentinel 무인증"]
    end
    subgraph D["D. 공급망"]
        D02["D-02 Medium<br/>Gradle 의존성 검증 없음"]
        D03["D-03 Medium<br/>CI · 스캔 미존재"]
    end
    subgraph E["E. 프로세스 · 정직성"]
        E02["E-02 High<br/>통합 테스트 6종 미실행"]
        E01["E-01 Medium<br/>KPI 9종 전부 미측정"]
        E03["E-03 Medium<br/>계획 ↔ 코드 드리프트"]
    end

    EXT(["외부 공격자 / 봇"]) --> A01 & A02 & A03 & A04
    INT(["클러스터 내부 침해 Pod"]) --> A06 & C01 & C02 & C05
    FAIL(["장애 · 페일오버"]) --> B01 & B02 & B03 & C06
    A06 -.->|"재고 리셋"| B01
    C02 -.->|"위조 order.paid"| B04
    E02 -.->|"검증 안 된 채 신뢰"| B01
```

```mermaid
quadrantChart
    title "영향 x 발생 가능성 (정성 평가, 측정값 아님)"
    x-axis "발생 가능성 낮음" --> "발생 가능성 높음"
    y-axis "영향 작음" --> "영향 큼"
    quadrant-1 "즉시 조치"
    quadrant-2 "장애 대비 설계 보강"
    quadrant-3 "백로그"
    quadrant-4 "저비용 정리"
    "A-01": [0.90, 0.95]
    "A-03": [0.85, 0.80]
    "A-02": [0.80, 0.75]
    "B-04": [0.60, 0.78]
    "E-02": [0.95, 0.70]
    "C-01": [0.55, 0.85]
    "C-02": [0.50, 0.82]
    "A-06": [0.50, 0.88]
    "B-01": [0.30, 0.92]
    "C-06": [0.25, 0.90]
    "B-02": [0.30, 0.55]
    "B-03": [0.30, 0.60]
    "A-04": [0.75, 0.45]
    "D-02": [0.20, 0.50]
    "E-04": [0.95, 0.10]
```

---

## 2. 요약 표

심각도 합계: **Critical 1 · High 9 · Medium 16 · Low 13 (총 39건)**

| ID | 영역 | 제목 | 심각도 | 분류 | 근거 (`path:line`) | 현재 상태 | 권장 조치 | 해결 예정 |
|---|---|---|---|---|---|---|---|---|
| A-01 | 앱 보안 | 결제 금액을 클라이언트 입력 그대로 신뢰 | **Critical** | ① | `services/order-payment-service/src/main/java/com/devops/ticketing/order/OrderRequest.java:16`, `OrderService.java:112` | 가격 조회·검증 없음 | 서버가 카탈로그 가격으로 금액 산정 | 계획 없음 |
| A-02 | 앱 보안 | 사용자 인증·인가 부재 (userId 자기신고, 주문 조회 IDOR, 대기열 티켓 탈취) | **High** | ② | `OrderRequest.java:18`, `OrderController.java:45-51`, `services/queue-service/src/main/resources/lua/enter.lua:6-9` | Spring Security 의존성 자체가 없음 | Keycloak OIDC JWT 검증 + 소유자 검사 | Phase 3 (`secops/keycloak/`) |
| A-03 | 앱 보안 | 입장 토큰이 1회용이 아니고 사용자에 묶이지 않음 → 티켓 1장으로 무제한 주문 | **High** | ① | `services/edge-gateway/src/main/java/com/devops/ticketing/gateway/AdmissionTokenFilter.java:76-83`, `QueueService.java:31-32`, `AdmissionScheduler.java:39` | `X-Ticket-Id`를 소비하는 코드 없음 | 토큰 소진(1회용) + 티켓당 구매 한도 | 계획 없음 |
| A-04 | 앱 보안 | K8s Nginx가 XFF를 **append** → Rate Limit 키 위조 | Medium | ① | `infra/k8s/base/edge-gateway/nginx.conf:66,90`, `GatewayConfig.java:24-26`, `services/edge-gateway/src/main/resources/application.yml:98` | compose용 conf만 안전 | `$remote_addr`로 덮어쓰기 | 계획 없음 |
| A-05 | 앱 보안 | 정산 대사 API가 인증 없이 외부 라우팅 | Medium | ① | `services/edge-gateway/src/main/resources/application.yml:68-71`, `LedgerController.java:19-22` | 누구나 일자별 매출 합계 조회 | 라우트 제거 또는 관리자 권한 요구 | Phase 3 (Keycloak) 일부 |
| A-06 | 앱 보안 | `/internal/*` 및 백엔드 직접 호출 무인증 (재고 리셋 등) | **High** | ② | `InventoryController.java:69-78`, `LedgerController.java:25-28`, `infra/k8s/base/inventory-lock-service/service.yaml` | 게이트웨이 미라우팅이 유일한 방어 | NetworkPolicy + mTLS + 서비스 간 인가 | Phase 3 |
| A-07 | 앱 보안 | Idempotency-Key 전역 스코프 + 결정적 orderId | Low | ① | `services/order-payment-service/src/main/resources/db/migration/V1__orders_schema.sql:30`, `OrderService.java:67-69`, `Hashes.java:21-23` | 사용자별 분리 없음 | 키를 (사용자, 키)로 스코프 | 계획 없음 |
| A-08 | 앱 보안 | Mock 결제: Pod별 인메모리 상태 · 무한 증가 Map · 환불 no-op | Medium | ① | `MockPaymentGateway.java:23,35,45-47` | 시뮬레이션임을 코드에 명시 | 상태 외부화/TTL, 실 PG 연동 시 재설계 | 계획 없음 |
| A-09 | 앱 보안 | HMAC 키 관리: 로컬 기본값 내장, 게이트웨이 측 길이 검증 없음, 로테이션 불가 | Low | ① | `services/edge-gateway/src/main/resources/application.yml:101`, `services/queue-service/src/main/resources/application.yml:33`, `GatewayProperties.java:6-8` | k8s 프로파일은 fail-fast | 기본값 제거, `kid` 기반 이중 키 | Phase 3 (Vault) 일부 |
| A-10 | 앱 보안 | 무인증 요청으로 Redis 키 공간 증식 (TTL 없는 HASH, 음성 캐시) + `noeviction` | Medium | ① | `enter.lua:11`, `CacheAside.java:134`, `infra/data-ha/base/redis/scripts/init.sh:22` | 단일 Redis를 전 용도 공유 | eventId 실존 검증, TTL, 용도별 Redis 분리 | 계획 없음 |
| B-01 | 정합성 | Redis 페일오버 시 확정 기록 유실 → 초과판매 가능, DB에 백스톱 제약 없음 | **High** | ① | `infra/data-ha/base/redis/scripts/init.sh:11-29`, `services/inventory-lock-service/src/main/resources/db/migration/V1__inventory_schema.sql:5-6`, `ReservationService.java:86-88` | 비동기 복제 + `appendfsync everysec` | PG에 `sold ≤ total` 제약, `min-replicas-to-write`, 재기동 시 PG→Redis 재구성 | Phase 5 Chaos에서 드러날 수 있으나 수정 계획 없음 |
| B-02 | 정합성 | confirm 모호 실패 시 환불은 되는데 재고는 복구 안 됨 (좌석 누수) | Medium | ① | `OrderService.java:116-125`, `services/inventory-lock-service/src/main/resources/lua/release.lua:5-10` | CONFIRMED는 해제 불가 | 확정 취소(reversal) 경로 추가 | 계획 없음 |
| B-03 | 정합성 | 결제 승인 후 크래시/예외 구간에 복구 잡 없음 | Medium | ① | `OrderService.java:110-112,141-144` | 클라이언트 재시도에만 의존 | `INITIATED` 결제 스위퍼 + 환불 | 계획 없음 |
| B-04 | 정합성 | 대사가 같은 트랜잭션에서 쓴 두 테이블끼리만 비교 + DLQ 재처리 수단 없음 | **High** | ① | `ReconciliationService.java:33-45`, `LedgerPostingService.java:72-78` | 주문 DB·결제 기록과 미대조 | orders/payments 원천과 교차 대사, DLQ 리플레이어 | 계획 없음 (계획서는 "주문-결제-원장 대사"라고 기술) |
| B-05 | 정합성 | 재고 적재 API가 PG↔Redis 비원자적이며 판매 수량을 0으로 리셋 | Low | ① | `InventoryController.java:73-76` | 주석으로 경고만 | 진행 중 홀드 존재 시 거부 | 계획 없음 |
| B-06 | 정합성 | Outbox: 발행 완료 행·`processed_events` 미정리, Kafka 대기 중 DB 트랜잭션 유지 | Low | ① | `OutboxRelay.java:68,79-113` | 정리 로직 없음(`DELETE` 부재) | 보존 기간 지난 행 삭제 잡 | 계획 없음 |
| B-07 | 정합성 | 야간 대사 스케줄러가 레플리카마다 실행 → 중복 실행 기록 | Low | ① | `ReconciliationService.java:82`, `V1__ledger_schema.sql:126-138` | 락·유니크 제약 없음 | advisory lock 또는 `business_date` 유니크 | 계획 없음 |
| B-08 | 정합성 | Lua가 `KEYS`에 선언하지 않은 키 접근 → Redis Cluster 전환 불가 | Low | ① | `release.lua:6`, `sweep.lua:12-14` | Sentinel 구성에서는 동작 | 해시태그 설계 후 전환 | 계획 없음 |
| B-09 | 정합성 | 원장: 통화 구분 없는 합산, 앱 롤이 DB owner라 append-only 트리거 제거 가능 | Low | ① | `ReconciliationService.java:90-96`, `infra/data-ha/base/cnpg/databases.yaml` (`owner: ledger_app`) | 통화는 클라이언트 입력 | 통화별 집계, 마이그레이션 롤 분리 | Phase 3 (Vault 동적 롤) 일부 |
| C-01 | 인프라 | NetworkPolicy / CiliumNetworkPolicy 전무 | **High** | ② | `infra/` 전체에 해당 리소스 없음 (`grep` 0건) | 모든 Pod ↔ 모든 Pod 통신 가능 | 양방향 화이트리스트 | Phase 3 |
| C-02 | 인프라 | Kafka PLAINTEXT 리스너 + 인증/ACL 없음 | **High** | ② | `infra/data-ha/base/kafka/kafka.yaml:15-18`, `infra/k8s/base/order-payment-service/deployment.yaml:79` | 아무 Pod나 이벤트 위조 가능 | TLS 리스너 + KafkaUser ACL | Phase 3 (`docs/platform-contract.md:65`) |
| C-03 | 인프라 | 서비스 간 mTLS·전송 암호화 없음 | Medium | ② | `infra/k8s/base/edge-gateway/deployment.yaml:80-87`, `infra/cluster/helm-values/cilium-common.yaml` (encryption 설정 없음) | 평문 HTTP/VXLAN | Istio STRICT 또는 Cilium WireGuard | Phase 3 |
| C-04 | 인프라 | 시크릿: 평문 K8s Secret, 네임스페이스 간 복제, etcd 암호화 미설정, Redis 비밀번호 전 서비스 공유 | Medium | ② | `infra/data-ha/scripts/create-secrets.sh:64-79`, `infra/cluster/ansible/roles/control_plane/templates/kubeadm-config.yaml.j2:17-32`, `infra/k8s/base/edge-gateway/deployment.yaml:70-74` | Git에는 미커밋(양호) | Vault 동적 시크릿, Redis ACL 분리 | Phase 3 |
| C-05 | 인프라 | Redis Sentinel 무인증(`protected-mode no`) + Redis TLS 없음 | Medium | ① | `infra/data-ha/base/redis/scripts/init.sh:31-44` | `requirepass` 없는 Sentinel 26379 | Sentinel `requirepass`, TLS | Phase 3 NetPol로 일부 완화 |
| C-06 | 인프라 | 단일 Mac = 단일 장애점, local-path 스토리지, 백업도 같은 호스트 | **High** | ③ | `infra/data-ha/base/cnpg/cluster.yaml:22,25`, `infra/data-ha/base/redis/statefulset.yaml:189`, `infra/data-ha/overlays/prod/backup-objectstore.yaml:13` | 노드 디스크 유실 = 해당 복제본 유실 | 한계로 명시, 오프호스트 백업 | 해결 불가(환경) |
| C-07 | 인프라 | vCPU 2.3×~2.6× 오버커밋 + 부하 발생기 동거 | Medium | ③ | `docs/platform-contract.md:30` | 미실측 | 측정 시 조건 명시, 결과 일반화 금지 | Phase 5에서 조건 기록 |
| C-08 | 인프라 | 이미지 레지스트리 `registry.local:5000` 미정의 + 변경 가능 태그 + `IfNotPresent` | Medium | ① | `infra/k8s/base/order-payment-service/deployment.yaml:38-39`, `infra/k8s/base/edge-gateway/deployment.yaml:119` | 레지스트리 배포·containerd 설정 없음 | Harbor + 다이제스트 고정 | Phase 3 (`docs/platform-contract.md:110`) |
| C-09 | 인프라 | Edge: 자체서명 TLS, 평문 8080을 LB에 노출(리다이렉트·HSTS 없음), 스크립트 에러 은닉 | Medium | ① | `infra/k8s/scripts/create-edge-tls.sh:18,33-39`, `infra/k8s/base/edge-gateway/service.yaml:15`, `infra/k8s/base/edge-gateway/nginx.conf:79` | — | 8080은 301 전용, HSTS, cert-manager | Phase 3 (OpenSSL CA) 일부 |
| C-10 | 인프라 | 부트스트랩: 기본 계정 `admin/admin`, 호스트 키 검증 해제, `curl \| kubectl apply`, 가변 VM 이미지 태그, cluster-admin kubeconfig | Low | ①/③ | `infra/cluster/scripts/02-ssh-bootstrap.sh:24,36`, `infra/cluster/scripts/lib.sh:17,147`, `infra/cluster/ansible/ansible.cfg:4`, `infra/cluster/scripts/05-addons.sh:51-53,59`, `infra/cluster/scripts/03-k8s-bootstrap.sh:26` | NAT 랩 전제 | 매니페스트 체크섬, 계정 비밀번호 변경 | 계획 없음 |
| C-11 | 인프라 | PSA `baseline`만 강제, HPA와 Kustomize `replicas` 동시 관리 | Low | ① | `infra/data-ha/namespaces/namespaces.yaml:12,22`, `infra/k8s/overlays/prod/kustomization.yaml:9-16` | 주석에 상향 계획 | `restricted` 상향, `replicas` 제거 | Phase 3 (Gatekeeper) 일부 |
| D-01 | 공급망 | 베이스/사이드카 이미지가 다이제스트 아닌 태그 고정 | Low | ① | `services/catalog-search-service/Dockerfile:5-6`, `infra/k8s/base/edge-gateway/deployment.yaml:119`, `infra/data-ha/base/redis/statefulset.yaml:45` | `:latest`는 없음(규칙 준수) | `@sha256` 고정 | Phase 3 (Trivy/Gatekeeper) 일부 |
| D-02 | 공급망 | Gradle 의존성 검증·락 없음, Wrapper 배포본 체크섬 없음, wrapper JAR 커밋 | Medium | ① | `services/gradle/wrapper/gradle-wrapper.properties:3`, `services/gradle/verification-metadata.xml` 부재, `.gitignore`(`!gradle-wrapper.jar`) | Maven Central 신뢰 | `distributionSha256Sum`, `--write-verification-metadata` | 계획 없음 |
| D-03 | 공급망 | CI·이미지 스캔·서명 파이프라인 미존재 | Medium | ② | `.github/`, `infra/cicd/` 부재, `PROGRESS.md:14` | trivy·docker build 미실행 | Lint→Test→Trivy→서명 | Phase 3 |
| D-04 | 공급망 | 로컬(compose) ↔ K8s 버전 불일치, 문서 표기 불일치 | Low | ① | `services/docker-compose.local.yml:21,57,99,105` vs `infra/k8s/base/edge-gateway/deployment.yaml:119`, `infra/data-ha/base/kafka/kafka.yaml:12`, `README.md:34` | — | 버전 단일 소스화 | 계획 없음 |
| E-01 | 프로세스 | 목표 KPI 9종 전부 미측정 | Medium | ② | `PROGRESS.md:26-34` | 정직하게 `(미측정)` 표기 | Phase 5 실측 전 수치 인용 금지 | Phase 5 |
| E-02 | 프로세스 | Testcontainers 통합 테스트 6종 미실행 (초과판매 0건 게이트 포함) | **High** | ② | `PROGRESS.md:14`, `services/build.gradle.kts:44-46`, `InventoryConcurrencyIT.java:31` | Gate 2 미통과 | `./gradlew integrationTest` 실행·기록 | Phase 2 Gate |
| E-03 | 프로세스 | 계획 ↔ 코드 드리프트 (Keycloak JWT, Harbor, 호출 순서) | Medium | ① | `DEVELOPMENT_PLAN.md:30,61-63,159`, `README.md:33` | 미구현 항목이 현재형으로 서술 | 구현/미구현 표기 분리 | Phase 3에서 일부 구현 |
| E-04 | 프로세스 | README 상태 줄이 PROGRESS와 불일치 | Low | ① | `README.md:7` vs `PROGRESS.md:12-14` | "Phase 0 준비 완료"로 정체 | 상태 줄 갱신 | Phase 6 |
| E-05 | 프로세스 | 문서가 macOS 절대경로를 가정 (현재 체크아웃은 Linux) | Low | ① | `README.md:103`, `CLAUDE.md:3,12-14`, `DEVELOPMENT_PLAN.md:146` | 기반 레포 3종이 이 호스트에 없음 | 상대경로/환경변수화 | 계획 없음 |

---

## 3. 상세 — A. 애플리케이션 보안

```mermaid
sequenceDiagram
    autonumber
    actor X as 공격자 (무인증)
    participant GW as edge-gateway
    participant Q as queue-service
    participant O as order-payment
    participant I as inventory-lock
    X->>GW: POST /api/queue/E1/enter (userId 임의)
    GW->>Q: 통과 (인증 없음)
    Q-->>X: ticketId
    X->>GW: GET /status?ticketId (폴링할 때마다 새 5분 토큰)
    Q-->>X: admissionToken
    loop 재고 소진까지 (토큰 재사용, A-03)
        X->>GW: POST /api/orders - quantity 10, amount 0.01 (A-01)
        GW->>O: 서명·만료·eventId만 검증
        O->>I: 예약 → mock 결제(0.01) → 확정
        O-->>X: 201 PAID
    end
```

### A-01 · 결제 금액을 클라이언트가 결정 — Critical · ① 결함
- **시나리오**: `POST /api/orders` 본문에 `amount: 0.01`을 넣으면 그 금액으로 결제·확정되어 `PAID` 좌석을 받는다.
- **원인**: `OrderRequest.java:16`이 `amount`를 요청 필드로 받고(`@DecimalMin("0.01")`만 검증), `OrderService.java:112`가 `gateway.charge(orderId, req.amount())`로 그대로 청구한다. 가격은 카탈로그 DB에 있지만(`services/catalog-search-service/src/main/resources/db/migration/V1__catalog_schema.sql:15,24`) 주문 서비스는 조회하지 않는다. `currency`도 클라이언트 입력(`OrderRequest.java:17`).
- **영향**: 매출 무결성 붕괴. 이 금액이 `order.paid`로 원장에 그대로 기장된다(`LedgerPostingService.java:62,66`) — 원장은 "균형"이지만 값이 틀리다.
- **보정**: 결제 게이트웨이가 Mock이라 실제 금전 피해는 없다. 그래도 "주문이 임의 가격으로 PAID 확정"되는 것은 핵심 기능의 무결성 결함이므로 Critical로 둔다.
- **권장**: 서버가 `(eventId, sku)` 단가 × 수량으로 금액을 계산하고, 클라이언트 금액은 불일치 검출용으로만 사용.

### A-02 · 사용자 인증·인가 부재 — High · ② 이연
- **시나리오**: (a) `userId`를 아무 값으로 주문. (b) `GET /api/orders/{orderId}`로 타인 주문(userId·금액) 조회. (c) 대기열에 타인의 `userId`로 `enter` → 그 사람의 `ticketId`를 반환받아 입장 토큰을 대신 수령.
- **원인**: 전체 서비스에 Spring Security/OAuth2 의존성이 없다(`grep` 0건). `userId`는 본문 문자열(`OrderRequest.java:18`, `QueueController.java:16,32`), 주문 조회는 소유자 검사 없음(`OrderController.java:45-51`), `enter.lua:6-9`는 `userId`가 같으면 기존 티켓을 돌려준다. CORS 설정도 없다(브라우저 클라이언트가 생기면 필요).
- **영향**: 신원 사칭, 주문 정보 열람, 대기열 순번 탈취.
- **권장/계획**: 계획서는 게이트웨이의 "Keycloak OIDC JWT 검증"을 명시(`DEVELOPMENT_PLAN.md:30`)하고 Phase 3 `secops/keycloak/`에서 다룬다. 게이트웨이 검증에 더해 **백엔드에서 `sub` 기반 소유자 검사**가 필요하다.

### A-03 · 입장 토큰 재사용 → 티켓 1장으로 무제한 주문 — High · ① 결함
- **시나리오**: 한 번 입장한 티켓으로 재고가 소진될 때까지 주문을 반복한다(주문당 최대 10매, `OrderRequest.java:15`).
- **원인**:
  - 토큰은 서명·만료·`eventId` 바인딩만 검증된다(`AdmissionTokenFilter.java:76-77`). 사용 이력(jti/소진)이 없다.
  - 검증된 `ticketId`는 `X-Ticket-Id` 헤더로 전달되지만(`AdmissionTokenFilter.java:78-81`) **주문 서비스에 이를 읽는 코드가 없다**.
  - `status`를 폴링할 때마다 새 5분 토큰이 발급되고(`QueueService.java:31-32`), admitted SET의 TTL은 6시간이며 입장이 있을 때마다 연장된다(`AdmissionScheduler.java:39`, `admit.lua:14`).
  - 유일한 제동은 티켓 기준 Rate Limit 20 rps / burst 40(`application.yml:60-61`, `GatewayConfig.java:21-22`).
- **영향**: 대기열의 공정성 목적 무력화, 봇 1개가 재고 독점.
- **권장**: 주문 성공 시 티켓 소진(admitted SET에서 제거), 티켓·사용자당 구매 수량 상한, 토큰에 `userId` 바인딩.

### A-04 · X-Forwarded-For 위조로 Rate Limit 우회 — Medium · ① 결함
- **원인**: K8s용 Nginx 설정은 `proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for`(**append**, `infra/k8s/base/edge-gateway/nginx.conf:66,90`)인데, SCG는 XFF의 **첫 번째** 값을 키로 쓴다(`GatewayConfig.java:24-26`). 기본값 `trust-forwarded-for: true`의 주석은 "Nginx가 덮어쓰기 때문"이라고 적혀 있으나(`application.yml:98`) 그 전제는 compose용 설정(`services/edge-gateway/nginx/nginx.conf:45`)에만 맞다.
- **영향**: 요청마다 XFF를 바꾸면 SCG의 경로별 제한(대기열 50 rps 등)이 무력화된다. Nginx 자체 `limit_req`(실제 접속 IP 기준 100 r/s, `nginx.conf:33,61`)는 남는다.
- **추가 확인 필요(미검증)**: Service에 `externalTrafficPolicy` 지정이 없어(`infra/k8s/base/edge-gateway/service.yaml`) LB 경유 시 소스 IP가 SNAT되면 모든 사용자가 한 버킷을 공유할 수 있다. 클러스터에서 확인해야 한다.
- **권장**: K8s conf도 `$remote_addr`로 덮어쓰기. 두 nginx.conf를 단일 소스로 통합.

### A-05 · 정산 대사 API 무인증 공개 — Medium · ① 결함
- **원인**: 게이트웨이가 `/api/ledger/**`를 그대로 라우팅(`application.yml:68-71`)하고 컨트롤러에 권한 검사가 없다(`LedgerController.java:19-22`).
- **영향**: 누구나 일자별 주문 건수·매출 합계·불일치 주문 ID를 조회.
- **권장**: 외부 라우트에서 제거하거나 관리자 역할 요구.

### A-06 · 내부 API·백엔드 직접 호출 무인증 — High · ② 이연
- **시나리오**: 클러스터 내부의 임의 Pod가 `POST inventory-lock-service:8080/internal/inventory/stock`으로 재고를 리셋(판매 수량 0, 수량 최대 1억 — `InventoryController.java:30,69-78`)하거나, `order-payment-service:8080/api/orders`를 직접 호출해 입장 토큰 검증을 건너뛴다(주문 서비스는 토큰을 검사하지 않음).
- **원인**: 내부 API의 보호는 "게이트웨이가 `/internal`을 라우팅하지 않는다"(`application.yml:19-83`에 해당 경로 없음 — 이 점은 양호)뿐이다. Service는 ClusterIP로 클러스터 전체에 열려 있고 NetworkPolicy가 없다(C-01).
- **영향**: 내부 침해 1건이 곧 초과판매·정합성 붕괴로 이어진다.
- **권장/계획**: Phase 3의 Cilium 화이트리스트 + mTLS. 부하 테스트용 `stock` 엔드포인트는 프로파일로 분리.

### A-07 · Idempotency-Key 전역 스코프 — Low · ① 결함
- **원인**: PK가 키 단독(`V1__orders_schema.sql:30`)이고 `orderId = UUIDv3("order|" + key)`(`OrderService.java:67-69`, MD5 기반 `Hashes.java:21-23`).
- **영향**: 다른 사용자가 같은 키+같은 본문을 보내면 타인의 저장된 응답을 재생받고, 예측 가능한 키를 쓰는 클라이언트의 `orderId`는 계산 가능하다(A-02의 IDOR과 결합).
- **권장**: 인증 도입 후 `(subject, key)`로 스코프.

### A-08 · Mock 결제 게이트웨이의 한계 — Medium · ① 결함
- **원인**: 멱등 상태가 Pod 로컬 `ConcurrentHashMap`(`MockPaymentGateway.java:23,35`)이고 **삭제 로직이 없다**. `refund()`는 빈 메서드(`:45-47`).
- **영향**: (a) 주문마다 엔트리가 쌓여 장시간 부하(soak)에서 힙이 단조 증가한다. (b) 레플리카가 2개 이상이면 재시도가 다른 Pod에 도달했을 때 결제 결과가 다시 추첨된다 — `PaymentGateway` 계약("orderId당 멱등", `PaymentGateway.java:9`)이 다중 레플리카에서 깨진다. (c) 환불 경로는 실제로 검증된 적이 없다.
- **권장**: Soak 테스트 전 TTL 캐시로 교체. 포트폴리오에는 "결제는 시뮬레이션"임을 명시(코드 주석은 이미 명시 — 양호).

### A-09 · HMAC 키 관리 — Low · ① 결함
- **원인**: 로컬 기본 시크릿이 설정 파일에 들어 있다(`edge-gateway/.../application.yml:101`, `queue-service/.../application.yml:33`). `k8s` 프로파일 없이 띄우면 공개된 키로 토큰 위조가 가능하다. 발급 측은 길이 32 이상을 강제(`QueueProperties.java:15`)하지만 검증 측은 검증이 없다(`GatewayProperties.java:6-8`). 키 식별자(`kid`)가 없어 무중단 로테이션이 불가능하고, 대칭키라 검증자(게이트웨이)도 토큰을 만들 수 있다.
- **권장**: 기본값 제거(로컬은 `.env`로만), 이중 키 검증, 장기적으로 비대칭 서명.

### A-10 · 무인증 요청으로 Redis 키 공간 증식 — Medium · ① 결함
- **원인**: `enter`는 `eventId` 실존 여부를 확인하지 않고(`QueueController.java:31`), `queue:{e}:users` HASH에 TTL이 없다(`enter.lua:11`). 카탈로그는 존재하지 않는 `eventId`도 30초간 음성 캐시한다(`CacheAside.java:134`, `catalog-search-service/.../application.yml:52`). Redis는 `maxmemory-policy noeviction`(`init.sh:22`)이고 대기열·캐시·재고·락·Rate Limit이 한 인스턴스를 공유한다.
- **영향**: 메모리가 차면 쓰기가 실패한다. 재고 예약은 실패-닫힘(fail-closed)이라 초과판매는 아니지만 판매가 멈춘다.
- **권장**: eventId 화이트리스트(카탈로그 조회), 모든 키에 TTL, 재고용 Redis 분리.

---

## 4. 상세 — B. 정합성 · 일관성

```mermaid
flowchart LR
    subgraph REDIS["Redis (재고의 유일한 진실)"]
        STK["stock:{e}:{sku}"]
        RSV["resv:{id} + resv:expiry"]
    end
    subgraph PG["PostgreSQL"]
        INV["inventory_item<br/>(sold ≤ total 제약 없음)"]
        ORD["orders / payments"]
        LED["projection + journal + posting<br/>(같은 TX)"]
    end
    R1["reserve (Lua)"] --> STK & RSV
    C1["confirm"] -->|"1 PG INSERT"| INV
    C1 -->|"2 Redis CONFIRMED"| RSV
    C1 -.->|"3 PG COMMIT 실패 시 불일치 (B-02)"| INV
    FO(["Redis 페일오버<br/>비동기 복제 유실"]) -.->|"CONFIRMED 유실 → sweep이 재고 복원 (B-01)"| STK
    ORD -->|"outbox → order.paid"| LED
    LED -->|"대사: projection ↔ posting 만 비교 (B-04)"| LED
    ORD -.->|"대조 안 함"| LED
```

### B-01 · Redis 페일오버 시 초과판매 가능 + DB 백스톱 부재 — High · ① 결함
- **시나리오**: A의 confirm(Redis `CONFIRMED` + `ZREM`)이 마스터에서 승인된 직후 마스터가 죽고, 그 쓰기가 복제되지 않은 레플리카가 승격된다. 새 마스터에서는 A의 홀드가 여전히 `RESERVED`로 `resv:expiry`에 남아 있어 만료 시 `sweep.lua:12`가 재고를 복원하고, B가 그 좌석을 산다. A는 이미 PG에 `PAID`/`CONFIRMED`다.
- **원인**:
  - Redis 설정에 `min-replicas-to-write`/`WAIT`가 없고 `appendfsync everysec`이다(`init.sh:11-29`). 복제는 비동기다.
  - 가용 재고의 유일한 원천이 Redis 키이며 PG에서 재구성하는 코드가 없다.
  - PG에 `sold_quantity ≤ total_quantity` 제약이 없고(`V1__inventory_schema.sql:5-6`은 `>= 0`만), confirm의 UPSERT는 무조건 가산한다(`ReservationService.java:86-88`). **DB가 초과판매를 거부하지 못한다.**
- **양호한 부분**: 예약(`RESERVED`) 단계의 유실은 안전하다 — 해시가 사라지면 confirm이 404 → 환불로 귀결된다(`ReservationService.java:76`, `OrderService.java:118-119`).
- **부수 영향**: 같은 Redis에 있는 대기열 순번·admitted 집합도 페일오버 시 유실될 수 있다.
- **영향**: "초과판매 0건" 목표는 Redis 무장애 조건에서만 성립한다. 발생 확률은 낮지만(복제 지연 구간 한정) 영향이 크다.
- **권장**: PG에 CHECK 제약 추가 + confirm을 조건부 UPDATE로, `min-replicas-to-write 1`, 기동/승격 시 `total - sold - 활성 홀드`로 Redis 재고 재계산. Phase 5 Chaos에 Redis 마스터 Kill 시나리오 추가(현재 계획은 CNPG·WAS·네트워크 지연만, `DEVELOPMENT_PLAN.md:217-219`).

### B-02 · confirm 모호 실패 → 재고 누수 — Medium · ① 결함
- **시나리오**: confirm이 서버에서는 성공했지만 응답이 3회 모두 유실/타임아웃(read timeout 2s, 재시도 3회 — `application.yml:43`, `ResilienceConfig.java:40`)되면 주문은 `INVENTORY_CONFIRM_FAILED`로 환불·실패 처리된다(`OrderService.java:120-125`). 이어서 `payment.failed` 보상이 실행되지만 `release.lua:5-10`은 `ZREM`이 성공해야만 재고를 되돌리므로 `CONFIRMED` 홀드에는 아무 일도 하지 않는다(`NOOP`).
- **원인(2)**: confirm은 "PG INSERT → Redis 전이 → PG COMMIT" 순서(`ReservationService.java:74-97`)라 Redis 전이 후 COMMIT이 실패하면 Redis=CONFIRMED, PG=기록 없음으로 갈라진다(재시도가 오면 수렴).
- **영향**: 초과판매의 반대 — 팔리지 않았는데 재고에서 빠진 좌석(언더셀)과 PG/Redis 불일치.
- **권장**: 보상 이벤트 처리 시 `CONFIRMED` 상태를 되돌리는 reversal 스크립트 추가, PG↔Redis 주기 대사.

### B-03 · 결제 승인 후 크래시 구간 — Medium · ① 결함
- **시나리오**: `charge` 성공 후 `finish` 전에 Pod가 죽으면 `payments`는 `INITIATED`로 남고 주문 행은 없다. 예약은 TTL로 풀린다. 최종 트랜잭션에서 예외가 나는 경우(`OrderService.java:141-144`)도 키만 해제하고 환불하지 않는다 — 이때는 재고가 이미 CONFIRMED다.
- **원인**: `INITIATED` 결제를 찾아 정리하는 잡이 없다(해당 상태를 참조하는 코드는 `OrderService.java:110` 한 곳). 복구는 클라이언트가 **같은 키로 재시도**할 때만 일어난다(stale 60초 후 인수, `IdempotencyStore.java:46-50`). 스키마의 `REFUNDED` 상태(`V1__orders_schema.sql:22`)는 어디서도 기록되지 않고, 환불된 건도 `FAILED`로 저장된다(`OrderService.java:159-160`).
- **영향**: 실 PG 연동 시 "돈은 나갔는데 주문 없음". 현재는 Mock이라 금전 영향 없음.
- **권장**: 미완료 결제 스위퍼(조회 → 환불/완결), `REFUNDED` 상태 기록.

### B-04 · 대사가 자기 자신만 검증 — High · ① 결함
- **원인**: 대사는 `order_paid_projection`과 `ledger_posting`을 비교한다(`ReconciliationService.java:33-45`). 그런데 두 테이블은 **같은 이벤트로부터 같은 트랜잭션에서** 기록된다(`LedgerPostingService.java:69-79`). 주문 DB(`orders`/`payments`)나 결제사 기록과는 대조하지 않는다.
- **시나리오**: `order.paid`가 재시도 끝에 `order.paid.dlq`로 가면(`RetryDlqSupport.java:29-38`) 원장에는 projection도 분개도 없다 → 대사는 "일치"를 보고한다. DLQ를 소비·재처리하는 코드나 도구는 저장소에 없다(계약서는 "운영자 재처리"로만 기술, `docs/platform-contract.md:91`). C-02의 위조 이벤트도 projection과 분개를 동시에 만들므로 대사에 걸리지 않는다.
- **영향**: KPI "원장 대사 오차 0원"이 Phase 5에서 0으로 측정되더라도, 그 값은 "원장 내부 일관성"만 증명한다. 계획서의 "주문-결제-원장 자동 대사"(`DEVELOPMENT_PLAN.md:35`)와 의미가 다르다.
- **양호한 부분**: 분개 균형은 DB의 지연 제약 트리거가 COMMIT 시점에 재검증한다(`V1__ledger_schema.sql:63-88`).
- **권장**: 주문 서비스의 `PAID` 집계(읽기 API 또는 별도 이벤트 스트림)와 교차 대사, DLQ 적재량 알림 + 리플레이 도구.

### B-05 ~ B-09 (Low)
| ID | 증상 → 원인 → 권장 |
|---|---|
| **B-05** | 재고 적재가 PG UPSERT 후 Redis `SET`으로 비원자적이고 `sold_quantity = 0`으로 리셋한다(`InventoryController.java:73-76`). 진행 중 홀드가 있으면 수량이 어긋난다. → 활성 홀드 존재 시 거부. |
| **B-06** | Outbox `sent_at` 행과 `processed_events`를 지우는 코드가 없어 무한 증가한다. 릴레이는 Kafka ack를 기다리는 동안 DB 트랜잭션·행 락을 유지한다(`OutboxRelay.java:68,98-108`). `SKIP LOCKED`(`:82`)로 다중 레플리카가 서로 다른 배치를 병행 발행하므로 배치 간 순서는 보장되지 않는다 — 현재는 (토픽, 주문)당 이벤트가 1건이라 무해하지만 이벤트 종류가 늘면 문제가 된다. → 보존 기간 삭제 잡, 순서 요구 발생 시 단일 릴레이. |
| **B-07** | `@Scheduled` 야간 대사가 모든 레플리카에서 실행되어(`ReconciliationService.java:82`) `reconciliation_run`에 같은 날짜가 여러 번 기록된다(유니크 제약 없음, `V1__ledger_schema.sql:126-138`). 결과는 같으므로 무해하나 지저분하다. → advisory lock. |
| **B-08** | `release.lua:6`과 `sweep.lua:12-14`가 `KEYS`로 선언되지 않은 키를 건드린다. Sentinel(단일 샤드)에서는 동작하지만 Redis Cluster로 확장할 수 없다. |
| **B-09** | 대사 합계가 통화를 구분하지 않는다(`ReconciliationService.java:90-96`) — 통화는 클라이언트 입력(A-01). 앱 롤이 DB owner(`databases.yaml`)이고 Flyway도 같은 계정으로 실행되므로 append-only 트리거(`V1__ledger_schema.sql:99-105`)를 앱 계정이 제거할 수 있다. `TRUNCATE`는 트리거 대상이 아니다. → 마이그레이션 롤과 런타임 롤 분리. |

---

## 5. 상세 — C. 인프라 · 플랫폼

```mermaid
flowchart TB
    subgraph MAC["macOS 호스트 1대 (C-06 SPOF, C-07 CPU 오버커밋)"]
        subgraph PROD["prod 클러스터 (Tart VM)"]
            subgraph NS_T["ns: ticketing — NetworkPolicy 없음 (C-01)"]
                EG["edge-gateway<br/>LB :8443 TLS(자체서명) / :8080 평문 (C-09)"]
                SVC["6개 백엔드 (HTTP 평문, C-03)"]
            end
            subgraph NS_D["ns: data"]
                KFK["Kafka :9092 PLAINTEXT 무인증 (C-02)"]
                RDS["Redis 공유 비밀번호 / Sentinel 무인증 (C-04, C-05)"]
                PGS["CNPG — local-path PV"]
            end
            EG --> SVC --> KFK & RDS & PGS
        end
        subgraph PLAT["platform 클러스터 (같은 Mac)"]
            MINIO["MinIO :9000 HTTP — CNPG 백업"]
        end
        PGS -->|"백업 (평문 HTTP)"| MINIO
    end
    ANY(["ticketing/data 의 임의 Pod"]) -.->|"제한 없음"| KFK & RDS & SVC
```

### C-01 · NetworkPolicy 전무 — High · ② 이연
- **근거**: `infra/` 아래에 `NetworkPolicy`/`CiliumNetworkPolicy` 리소스가 하나도 없다. Cilium은 설치되지만 정책이 없으면 전부 허용이다.
- **영향**: A-06, C-02, C-05가 모두 "클러스터 안에 발만 들이면" 실행 가능해진다.
- **계획**: Phase 3 — 양방향(Ingress+Egress+DNS) 화이트리스트(`DEVELOPMENT_PLAN.md:188`, `CLAUDE.md` 원칙 4).

### C-02 · Kafka 평문·무인증 — High · ② 이연
- **근거**: `kafka.yaml:15-18`의 `plain` 리스너(`tls: false`), `authorization` 블록 없음, 모든 서비스가 9092를 사용(`.../deployment.yaml:79`). User Operator도 미배포(`kafka.yaml:43`).
- **시나리오**: 임의 Pod가 `order.paid`를 위조 발행 → 원장이 페이로드의 금액을 그대로 분개(`LedgerPostingService.java:57-66`). `payment.failed`를 위조하면 아직 `RESERVED`인 타인의 홀드가 해제된다(`PaymentFailedConsumer.java:57-65`).
- **계획**: Phase 3에서 TLS 전환이 계약서에 명시(`docs/platform-contract.md:65`). TLS뿐 아니라 **토픽별 ACL**이 있어야 위조가 막힌다.

### C-03 · mTLS·전송 암호화 없음 — Medium · ② 이연
- 서비스 간 호출이 `http://`(`edge-gateway/deployment.yaml:80-87`, `order-payment-service/deployment.yaml:81`), Cilium 값에 WireGuard/IPsec 설정 없음. JDBC URL에 `sslmode` 미지정(`deployment.yaml:67`) — 서버 인증서 검증을 하지 않는다. Phase 3 Istio STRICT 예정.

### C-04 · 시크릿 취급 — Medium · ② 이연
- 평문 K8s Secret을 `data`→`ticketing`으로 복제(`create-secrets.sh:64-79`)하고 환경변수로 주입한다. kubeadm 설정에 etcd 암호화(EncryptionConfiguration)가 없다(`kubeadm-config.yaml.j2:17-32`). Redis 비밀번호 하나를 인터넷 노출 컴포넌트인 edge-gateway를 포함한 전 서비스가 공유한다(`edge-gateway/deployment.yaml:70-74`) — 게이트웨이가 침해되면 재고 키에 쓰기가 가능하다.
- **양호**: 값은 `openssl rand`로 생성되고 Git에 없다. 스크립트가 argv/로그에 값을 남기지 않도록 작성됨(`create-secrets.sh:4`).
- **계획**: Phase 3 Vault 동적 시크릿. Redis는 ACL 사용자 분리를 별도로 권장.

### C-05 · Sentinel 무인증 — Medium · ① 결함
- **근거**: 생성되는 `sentinel.conf`에 `requirepass`가 없고 `protected-mode no`(`init.sh:31-44`). 앱도 Sentinel 비밀번호를 비워 둔다(`application-k8s.yml:7`).
- **시나리오**: 임의 Pod가 26379에 `SENTINEL FAILOVER mymaster`를 보내 페일오버를 유발(→ B-01 창 확대)하거나 모니터 대상을 바꿀 수 있다.
- **권장**: Sentinel `requirepass` + 클라이언트 `sentinel.password` 설정. Phase 3 NetworkPolicy가 완화책이지만 근본 수정은 아니다.

### C-06 · 단일 Mac SPOF · local-path · 동일 호스트 백업 — High · ③ 환경
- **근거**: 모든 영속 볼륨이 `local-path`(`cluster.yaml:22,25`, `redis/statefulset.yaml:189`, `patch-kafka.yaml:12`) — PV가 노드(VM) 디스크에 묶인다. 4개 클러스터의 모든 VM이 Mac 1대에 있다(`docs/platform-contract.md:8-28`). CNPG 백업 대상 MinIO는 같은 Mac의 platform 클러스터이며 평문 HTTP(`backup-objectstore.yaml:13`, `minio/services.yaml:27`). 백업은 prod 오버레이에만 있고 Redis·Kafka는 백업이 없다.
- **의미**: "HA"는 **VM/Pod 수준 장애**에 대해서만 성립한다. 호스트 전원·디스크 장애는 전체 손실이다. Phase 5에서 MTTR을 실측하더라도 그것은 "같은 호스트 위 VM 간 페일오버" 값이다.
- **양호**: prod CNPG는 동기 복제 quorum(`patch-cnpg.yaml:28-32`)과 required anti-affinity(`:36`)를 선언.
- **권장**: 포트폴리오에 한계를 명시. 백업을 Mac 외부로 복제.

### C-07 · CPU 오버커밋 — Medium · ③ 환경
- 계약서가 스스로 2.3×~2.6× 오버커밋을 명시(`docs/platform-contract.md:30`). k6·Docker Desktop도 같은 호스트에서 돈다(`:13`). VM 크기는 매니페스트 requests 합산 **추정**으로 정했고 미실측이라고 적혀 있다(`:31`). → 5,000 RPS / 1,000 TPS 목표의 달성 여부와 무관하게, 측정치는 이 조건의 값으로만 해석해야 한다.

### C-08 · 이미지 레지스트리 미정의 — Medium · ① 결함
- 모든 Deployment가 `registry.local:5000/ticketing/*:0.1.0`을 참조(`deployment.yaml:38`)하지만 저장소에 레지스트리 배포, DNS/hosts, containerd 레지스트리 설정이 없다(`infra/cluster/ansible/roles/containerd/` 내 관련 설정 0건). **현재 매니페스트만으로는 이미지 풀이 성립하지 않는다.** 계획서 Phase 1의 "MinIO / Harbor"(`DEVELOPMENT_PLAN.md:159`) 중 Harbor는 구현되지 않았다.
- `0.1.0`은 변경 가능한 태그이고 `imagePullPolicy: IfNotPresent`(`:39`)라 재빌드해도 노드 캐시의 옛 이미지가 계속 쓰일 수 있다.

### C-09 · Edge TLS — Medium · ① 결함
- 자체서명 CA를 매 실행 생성하고 CA 키는 폐기(`create-edge-tls.sh:23-24,33-39`) — 클라이언트는 `ca.crt`를 수동 신뢰해야 한다(랩 환경에선 수용 가능).
- LoadBalancer가 평문 8080도 노출(`service.yaml:15`)하고 Nginx 8080 서버 블록은 리다이렉트 없이 전체 API를 프록시한다(`nginx.conf:79-99`). K8s용 conf에는 HSTS 헤더가 없다(compose용에는 있음).
- `create-edge-tls.sh:18`의 `>/dev/null 2>&1`은 kubectl 오류(API 장애 등)를 "시크릿 없음"으로 오인하게 한다 — `CLAUDE.md` 원칙 6(에러 은닉 금지) 위반.

### C-10 · 부트스트랩 스크립트 — Low · ①/③
- 공개 기본 계정 `admin/admin`으로 키를 설치(`02-ssh-bootstrap.sh:24`). 이후 SSH 비밀번호 로그인은 차단하지만(`roles/common/tasks/main.yml:77-84` — 양호) **계정 비밀번호 자체는 바꾸지 않는다**.
- 호스트 키 검증 해제(`02-ssh-bootstrap.sh:36`, `lib.sh:147`, `ansible.cfg:4`).
- `curl … | kubectl apply`로 local-path·metrics-server 설치(`05-addons.sh:51-53,59`) — 버전 태그 URL이지만 체크섬 검증 없음.
- VM 베이스 이미지가 가변 태그 `ghcr.io/cirruslabs/ubuntu:24.04`(`lib.sh:17`).
- cluster-admin `admin.conf`를 호스트로 복사(`03-k8s-bootstrap.sh:26-27`, 0600 + gitignore — 양호).
- Tart NAT(192.168.64.0/24) 안이라는 전제에서 Low.

### C-11 · PSA·HPA — Low · ①
- 네임스페이스가 PSA `enforce: baseline`(`namespaces.yaml:12,22`). 워크로드는 restricted 수준으로 작성되어 있으나 강제되지 않는다(주석에 "런타임 미검증 후 상향" 계획).
- prod 오버레이가 `replicas:`(`overlays/prod/kustomization.yaml:9-16`)와 HPA를 동시에 지정 — `kubectl apply` 때마다 HPA가 조정한 레플리카 수가 초기화된다. Kafka 컨슈머 워커도 CPU 기준 HPA만 있다(랙 기준 아님).

---

## 6. 상세 — D. 공급망

| ID | 내용 |
|---|---|
| **D-01** Low · ① | 베이스 이미지가 태그 고정(`Dockerfile:5-6` `eclipse-temurin:21.0.13_9-*`), 사이드카 `nginxinc/nginx-unprivileged:1.28.0-alpine`, `redis:7.4.12`, CNPG `postgresql:17.11` 모두 다이제스트 없음. `CLAUDE.md`의 "버전 또는 다이제스트" 규칙은 충족하지만 태그는 재지정될 수 있다. |
| **D-02** Medium · ① | `gradle-wrapper.properties:3`에 `distributionSha256Sum`이 없다. `gradle/verification-metadata.xml`과 의존성 락파일이 없어 전이 의존성이 검증·고정되지 않는다(Spring BOM이 버전은 관리). 바이너리 `gradle-wrapper.jar`가 커밋되어 있다(관례이나 검증 태스크 없음). `.gitignore`가 `.terraform.lock.hcl`을 제외해 Phase 3에서 프로바이더 고정이 유실될 수 있다. |
| **D-03** Medium · ② | `.github/`, `infra/cicd/`가 없다. `docker build`, `trivy fs/image`가 한 번도 실행되지 않았다(`PROGRESS.md:14`). "Trivy CRITICAL 0건"은 목표일 뿐 현재 상태가 아니다. 이미지 서명/SBOM 계획은 계획서에 없다. |
| **D-04** Low · ① | 로컬과 K8s의 버전이 다르다: Nginx 1.31.7(`docker-compose.local.yml:105`) vs 1.28.0(`edge-gateway/deployment.yaml:119`) vs 문서 "1.24"(`README.md:34`); Kafka 4.4.0(`:57`) vs 4.3.2(`kafka.yaml:12`); PostgreSQL 17.12(`:21`) vs 17.11(`cluster.yaml:14`); Scouter 서버 2.17.1(`:99`) vs 에이전트 2.21.3(`Dockerfile:13`). 버전 카탈로그(`libs.versions.toml`)의 최신성은 오프라인 점검이라 **검증하지 못했다**. |

---

## 7. 상세 — E. 프로세스 · 정직성 공백

```mermaid
flowchart LR
    P["계획서·README의 서술<br/>(Keycloak JWT · 5,000 RPS · Oversell 0 · MTTR 30s 미만)"]
    C["실제 코드<br/>(Phase 0~2, 인증 없음)"]
    T["검증<br/>(단위 35/35 만)"]
    M["실측<br/>(0건)"]
    P -->|"E-03 드리프트"| C -->|"E-02 통합 테스트 미실행"| T -->|"E-01 KPI 미측정"| M
```

- **E-01 · KPI 9종 미측정 (Medium · ②)** — `PROGRESS.md:26-34` 전 행이 `(미측정)`. 문서가 이를 숨기지 않는다는 점은 양호하다. 다만 `README.md:19,39,43`의 수치는 "목표"임을 항상 병기해야 한다.
- **E-02 · 통합 테스트 미실행 (High · ②)** — `@Tag("integration")` 테스트 6종(`CacheStampedeIT`, `InventoryConcurrencyIT`, `OrderIdempotencyIT`, `QueueRedisIT`, `AuditPipelineIT`, `LedgerPostingIT`)이 기본 `test` 태스크에서 제외(`services/build.gradle.kts:44-46`)되어 실행된 적이 없다(`PROGRESS.md:14`). Gate 2의 핵심 조건 "100스레드 동시 주문 초과판매 0건"(`DEVELOPMENT_PLAN.md:177`)이 미검증이다. 이 문서의 B 영역 "양호" 판정도 전부 코드 리딩 기반이다.
- **E-03 · 계획 ↔ 코드 드리프트 (Medium · ①)** — (a) 게이트웨이 "Keycloak OIDC JWT 검증"(`DEVELOPMENT_PLAN.md:30`, `README.md:33`)은 미구현. (b) Phase 1의 Harbor(`:159`) 미구현(C-08). (c) 시퀀스 도해는 GW→Inventory→Order(`:61-63`)인데 코드는 Order가 Inventory를 호출한다(`OrderService.java:103`). (d) 계획의 "주문-결제-원장 대사"와 실제 대사 범위 차이(B-04).
- **E-04 · README 상태 줄 정체 (Low · ①)** — `README.md:7`은 "Phase 0 준비 완료"이나 `PROGRESS.md:12-14`는 Phase 0~2 코드 작성 완료.
- **E-05 · macOS 절대경로 가정 (Low · ①)** — `README.md:103`, `CLAUDE.md:3,12-14`, `DEVELOPMENT_PLAN.md:146`이 `/Users/ywlee/sideproejct/...`를 가리킨다. 현재 체크아웃은 `/home/ywlee/DEVOPS`(Linux)이고 기반 레포 3종은 이 호스트에 없다. Tart는 macOS 전용이라 Phase 0~1은 이 호스트에서 실행할 수 없다.

---

## 8. 확인 결과 양호 (문제일 것으로 예상했으나 잘 처리된 항목)

| 영역 | 항목 | 근거 |
|---|---|---|
| 토큰 | 서명을 먼저 검증한 뒤 페이로드 파싱, 상수 시간 비교, 만료·eventId 바인딩 | `AdmissionToken.java:67,72-75` |
| 토큰 | 클라이언트가 보낸 `X-Ticket-Id`는 항상 제거 | `AdmissionTokenFilter.java:61,79` |
| 토큰 | `k8s` 프로파일은 시크릿 누락 시 기동 실패(fail-fast) | `edge-gateway/.../application-k8s.yml:11`, `queue-service/.../application-k8s.yml:10` |
| 라우팅 | 게이트웨이는 `/internal/**`를 라우팅하지 않음 | `edge-gateway/.../application.yml:19-83` |
| 입력 검증 | 식별자 정규식, Bean Validation, 요청 본문 크기 제한 | `Ids.java:8`, `OrderRequest.java:13-18`, `nginx.conf`(`client_max_body_size`) |
| 오류 노출 | 스택트레이스 미노출(일반 500), health 상세 비공개, Actuator는 별도 포트·LB 미노출 | `GlobalExceptionHandler.java:42-46`, `platform-common.yml:45,50`, `edge-gateway/service.yaml:17-32` |
| 재고 | 예약은 Lua 단일 스크립트로 원자적, 음수 재고 불가 | `reserve.lua:14-17` |
| 재고 | confirm/release/sweep이 `ZREM` 단일 승자 방식 → 이중 복원 없음 | `confirm.lua:11`, `release.lua:5`, `sweep.lua:9` |
| 재고 | 예약 TTL 만료 후 결제 완료 시 confirm 거부 → 환불 | `confirm.lua:9`, `OrderService.java:118-124` |
| 주문 | Idempotency-Key PK 선점, 본문 해시 불일치 시 422, `payments.order_id` UNIQUE | `IdempotencyStore.java:32-42`, `V1__orders_schema.sql:20,30` |
| 이벤트 | 주문+결제+Outbox+키 완료가 단일 트랜잭션, 결정적 eventId | `OrderService.java:153-183,198` |
| 이벤트 | 컨슈머 멱등(`processed_events`)이 비즈니스 쓰기와 같은 트랜잭션 | `IdempotentConsumer.java:23-28`, `LedgerPostingService.java:69-70` |
| 이벤트 | 프로듀서 `acks=all` + idempotence, 클라이언트 토픽 자동 생성 금지 | `platform-common.yml:15,19,31` |
| 원장 | 분개 균형을 DB 지연 제약 트리거로 재검증, UPDATE/DELETE 차단 | `V1__ledger_schema.sql:63-105` |
| 원장 | 파티션 부재 시 기장 직전 on-demand 생성(advisory lock) → 파티션 누락 장애 없음 | `LedgerPostingService.java:68,103-108`, `V1__ledger_schema.sql:44-60` |
| 스케줄러 | 입장 틱은 `SET NX PX`로 레플리카 중 1개만 수행, 스위퍼는 다중 실행 안전 | `admit.lua:5`, `ExpirySweeper.java:11-14` |
| K8s | non-root 10001, `readOnlyRootFilesystem`, `drop: [ALL]`, seccomp, SA 토큰 미마운트, requests/limits, `:latest` 없음 | `order-payment-service/deployment.yaml:27-35,97-109` |
| K8s | PDB ↔ 레플리카 수 정합(교착 없음) | `base/*/pdb.yaml:9`, `overlays/prod/kustomization.yaml` |
| 데이터 | prod CNPG 동기 복제 quorum, superuser 접근 비활성 | `patch-cnpg.yaml:28-32`, `cluster.yaml:19` |
| 데이터 | prod Kafka RF 3 / min ISR 2 / unclean election 금지 | `patch-kafka.yaml:34-39` |
| 시크릿 | 평문 시크릿 Git 미커밋, 랜덤 생성, compose 포트는 127.0.0.1 바인딩 | `create-secrets.sh:22-31`, `.gitignore`, `docker-compose.local.yml:34,45` |
| 공급망 | OTel/Scouter 에이전트 다운로드에 sha256 검증 | `Dockerfile:12,15,20,23` |
| 부트스트랩 | 전용 ed25519 키, SSH 비밀번호 인증 차단, K8s 패키지 버전 고정·hold, metrics-server에 insecure TLS 미사용 | `02-ssh-bootstrap.sh:28`, `roles/common/tasks/main.yml:77-84`, `roles/kube_packages/tasks/main.yml:21-39`, `kubeadm-config.yaml.j2:39` |
| 정직성 | 미측정 항목을 `(미측정)`으로 표기, Mock/시뮬레이션을 코드에 명시 | `PROGRESS.md:26-34`, `MockPaymentGateway.java:12`, `NotificationSender.java:10` |

---

## 9. 권장 처리 순서

```mermaid
flowchart LR
    S1["1단계 · Phase 2 Gate 전<br/>A-01 서버 가격 산정<br/>A-03 토큰 소진<br/>A-04 XFF 덮어쓰기<br/>E-02 통합 테스트 실행"]
    S2["2단계 · 정합성 보강<br/>B-01 PG CHECK + Redis 내구성<br/>B-02 확정 취소 경로<br/>B-03 결제 스위퍼<br/>B-04 교차 대사 + DLQ 리플레이"]
    S3["3단계 · Phase 3 (계획됨)<br/>A-02 Keycloak<br/>C-01 NetPol · C-02 Kafka TLS/ACL<br/>C-03 mTLS · C-04 Vault<br/>C-08 Harbor · D-03 CI/Trivy"]
    S4["4단계 · 문서화<br/>C-06 · C-07 환경 한계 명시<br/>E-03 · E-04 · E-05 문서 정합"]
    S1 --> S2 --> S3 --> S4
```

- 1·2단계 항목은 **Phase 3 계획에 포함되어 있지 않다.** 계획서(`DEVELOPMENT_PLAN.md`)에 반영하지 않으면 Phase 3이 끝나도 남는다.
- Phase 5 Chaos 실험에 **Redis 마스터 Kill**과 **Kafka 브로커 Kill** 시나리오를 추가해야 B-01/B-04를 실측으로 확인할 수 있다.

---

## 10. 이 점검의 한계

- 정적 리뷰만 수행했다. 빌드·배포·침투 테스트·부하 테스트는 하지 않았다.
- 프레임워크 기본 동작에 의존하는 항목(예: LB 경유 시 소스 IP 보존 여부, Redis 장애 시 SCG Rate Limiter 동작)은 "추가 확인 필요"로만 남겼다.
- 외부 버전의 최신성·CVE 여부는 네트워크 조회 없이 판단할 수 없어 다루지 않았다(D-04).
- 테스트 코드와 `infra/data-ha/minio`, Strimzi 토픽 정의, staging 오버레이는 요약 수준으로만 확인했다.
