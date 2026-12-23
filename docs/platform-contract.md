# 📜 Platform Interface Contract (Single Source of Truth)

> Phase 0~2 구현 전에 고정한 **인터페이스 계약**입니다. `infra/`, `services/`, 이후 `secops/`·`observability/`는 모두 이 값을 따릅니다.
> 값을 바꾸려면 이 문서를 먼저 수정하고 영향받는 디렉토리를 함께 갱신합니다.

---

## 1. 하드웨어 기준 & 용량 계획 (Apple M4 Max · 16 Core(12P+4E) · 128 GB)

```mermaid
flowchart LR
    subgraph HOST["macOS Host · M4 Max 128GB"]
        RES["Host Reserve ≈ 24GB\nmacOS · Docker Desktop(build) · k6 · Grafana UI"]
        subgraph CORE["profile=core (기본) · 71GB"]
            P["platform\ncp 2C/3G + w×2 4C/8G\n= 19GB"]
            D["dev\ncp 2C/3G + w×1 4C/10G\n= 13GB"]
            PR["prod\ncp 2C/3G + w×3 6C/12G\n= 39GB"]
        end
        S["staging (profile=full 추가)\ncp 2C/3G + w×1 4C/6G\n= 9GB"]
    end
```

| Cluster | ID | Node | vCPU | RAM | Disk | Pod CIDR | Service CIDR | LB-IPAM Pool (Tart NAT 192.168.67.0/24) — 풀만 유지, 이 호스트에서는 미사용 (TS-011) |
|---|---|---|---|---|---|---|---|---|
| `platform` | 1 | `platform-cp`, `platform-w1..2` | 2 / 4 | 3G / 8G | 40G / 80G | `10.10.0.0/16` | `10.110.0.0/16` | `192.168.67.200-209` |
| `dev` | 2 | `dev-cp`, `dev-w1` | 2 / 4 | 3G / 10G | 40G / 60G | `10.20.0.0/16` | `10.120.0.0/16` | `192.168.67.210-219` |
| `staging` | 3 | `staging-cp`, `staging-w1` | 2 / 4 | 3G / 6G | 40G / 60G | `10.30.0.0/16` | `10.130.0.0/16` | `192.168.67.220-229` |
| `prod` | 4 | `prod-cp`, `prod-w1..3` | 2 / 6 | 3G / 12G | 40G / 80G | `10.40.0.0/16` | `10.140.0.0/16` | `192.168.67.230-249` |

- vCPU 합계(core) 36 · (full) 42 / 물리 16코어 → 약 2.3×~2.6× 오버커밋. 부하 테스트 시에는 `dev`를 정지(`tart stop`)해 prod에 CPU를 몰아준다.
- 2026-12-04 축소: 매니페스트 requests 합산(prod ≈18Gi, dev ≈5.5Gi, 미실측) 기준으로 VM을 94GB → 71GB로 줄임. 실제 크기는 Mac 기동 후 `kubectl top nodes` 실측으로 재조정한다.
- 모든 노드: Ubuntu 24.04 arm64 (`ghcr.io/cirruslabs/ubuntu:24.04`), containerd(SystemdCgroup), kubeadm, **Cilium(kube-proxy replacement, Hubble on)**.
- **Tart NAT 대역은 호스트마다 다르다**: 이 Mac 에서는 `bridge103 = 192.168.67.1/24` 로 실측(2026-12-04)되어 LB-IPAM 풀을 `192.168.67.x` 로 확정했다. 다른 호스트에서는 `ifconfig | grep 192.168` 로 확인 후 `infra/cluster/networks.conf` 를 맞춘다.
- **LB-IPAM 풀과 L2 정책은 "Softnet 이 없는 환경용"으로 유지**한다. 이 호스트는 `tart run --net-softnet-allow=0.0.0.0/0`(VM↔VM 통신에 필요)을 쓰고, Softnet 이 VIP 송신을 막아 LB IP 가 도달 불가이므로 크로스 클러스터 접점은 platform-w1 고정 NodePort 를 쓴다(`CONTRACTS.md` §4, TS-011).
- 기본 StorageClass: **`local-path`**.
- kubeconfig: `infra/cluster/kubeconfig/<cluster>.yaml` (Git 제외).

## 2. 버전 고정 (2026-12 기준 조회값)

| 구성요소 | 버전 |
|---|---|
| Kubernetes | 1.35.x (`pkgs.k8s.io` v1.35 repo) |
| Cilium | 1.20.5 |
| CloudNativePG operator / chart | 1.30.2 / 0.29.2 |
| Strimzi (KRaft only, `kafka.strimzi.io/v1`) | 1.3.1 |
| Redis | 7.4.x (official `redis` image, Sentinel) |
| local-path-provisioner / metrics-server | v0.0.38 / v0.9.1 |
| Java / Spring Boot / Spring Cloud | 21 / 4.0.10 / 2025.1.5 (`services/gradle/libs.versions.toml`) |
| Redisson / OTel Java agent / Scouter agent | 3.52.0 / 2.34.0 / 2.21.3 |

## 3. 네임스페이스

| NS | 클러스터 | 용도 |
|---|---|---|
| `data` | dev, staging, prod | CNPG Cluster, Redis Sentinel, Kafka |
| `ticketing` | dev, staging, prod | 7개 MSA |
| `cnpg-system`, `strimzi-system` | dev, staging, prod | 오퍼레이터 |
| `backup` | platform | S3 호환 백업 스토어 — SeaweedFS (MinIO 이미지 수급 불가로 교체, TS-013; 리소스명은 `minio` 유지) |

## 4. 데이터 계층 엔드포인트 (namespace `data`)

| 구성요소 | 엔드포인트 | 비고 |
|---|---|---|
| PostgreSQL RW | `pg-main-rw.data.svc:5432` | CNPG Cluster `pg-main` (prod 3 / staging 2 / dev 2 instances) |
| PostgreSQL RO (CQRS Read) | `pg-main-ro.data.svc:5432` | Standby 전용 |
| Redis Sentinel | `redis-sentinel.data.svc:26379`, master name **`mymaster`** | StatefulSet `redis` 3 pods (redis + sentinel container) |
| Kafka bootstrap | `kafka-main-kafka-bootstrap.data.svc:9092` (PLAIN, Phase 3에서 TLS) | Strimzi `Kafka` `kafka-main`, KRaft dual-role node pool |

### 데이터베이스 & 롤 (CNPG `Database` + managed roles)

| DB | Owner role | Secret (`data` ns, `kubernetes.io/basic-auth`) | 사용 서비스 |
|---|---|---|---|
| `catalog` | `catalog_app` | `pg-catalog-app` | catalog-search-service |
| `inventory` | `inventory_app` | `pg-inventory-app` | inventory-lock-service |
| `orders` | `order_app` | `pg-orders-app` | order-payment-service |
| `ledger` | `ledger_app` | `pg-ledger-app` | settlement-ledger-service |
| `audit` | `audit_app` | `pg-audit-app` | notification-audit-worker |

- 앱 네임스페이스(`ticketing`)에는 동일 이름 Secret을 복제(`infra/data-ha/scripts/create-secrets.sh`)하며 키는 `username`, `password`.
- Redis 비밀번호: Secret `redis-auth` 키 `password` (`data`, `ticketing` 모두).
- 대기열 입장 토큰 HMAC: Secret `queue-admission-hmac` 키 `secret` (`ticketing`).
- **평문 시크릿은 Git에 커밋하지 않는다** — 스크립트가 `openssl rand`로 생성(멱등: 존재 시 유지). Phase 3에서 Vault로 대체.

## 5. Kafka 토픽

| 토픽 | Producer | Consumer(Group) | prod partitions/RF | dev |
|---|---|---|---|---|
| `order.created` | order-payment (Outbox) | notification-audit-worker (`notification-audit`) | 12 / 3 | 3 / 1 |
| `order.paid` | order-payment (Outbox) | settlement-ledger (`settlement-ledger`), notification-audit-worker | 12 / 3 | 3 / 1 |
| `payment.failed` | order-payment (Outbox) | inventory-lock (`inventory-compensation`), notification-audit-worker | 12 / 3 | 3 / 1 |
| `inventory.released` | inventory-lock | notification-audit-worker | 12 / 3 | 3 / 1 |
| `ledger.posted` | settlement-ledger | notification-audit-worker | 12 / 3 | 3 / 1 |
| `<topic>.retry`, `<topic>.dlq` (`order.paid`, `payment.failed`, `ledger.posted`) | consumer 실패 경로 | 운영자 재처리 | 3 / 3 | 1 / 1 |
| `order.created.dlq`, `inventory.released.dlq` (retry 없이 DLQ 직행, `KAFKA_DLQ_ONLY_TOPICS`) | notification-audit-worker | 운영자 재처리 | 3 / 3 | 1 / 1 |

- prod: `min.insync.replicas=2`, producer `acks=all`, `enable.idempotence=true`. 메시지 키 = `orderId`.
- 이벤트 Envelope(JSON): `{ "eventId": UUID, "eventType": str, "occurredAt": ISO-8601, "aggregateId": orderId, "traceparent": W3C, "payload": {...} }`. Consumer는 `eventId` 기준 멱등 처리.

## 6. 서비스 (namespace `ticketing`)

| 서비스 | 컨테이너 포트 | 관리 포트(Actuator/Prometheus) | 의존성 |
|---|---|---|---|
| `edge-gateway` | Nginx **8443**(TLS) / **8080**(HTTP) → SCG **8081** (동일 Pod, sidecar 구성) | 9090 (SCG actuator) | Redis(rate limit), `queue-admission-hmac` |
| `queue-service` | 8080 | 8081 | Redis |
| `catalog-search-service` | 8080 | 8081 | Redis, PG RO(`catalog`) + PG RW(시딩/관리) |
| `inventory-lock-service` | 8080 | 8081 | Redis, PG RW(`inventory`), Kafka |
| `order-payment-service` | 8080 | 8081 | PG RW(`orders`), Kafka, inventory-lock-service |
| `settlement-ledger-service` | 8080 | 8081 | PG RW/RO(`ledger`), Kafka |
| `notification-audit-worker` | 8080 | 8081 | PG RW(`audit`), Kafka |

- 프로브: `GET :8081/actuator/health/liveness`, `GET :8081/actuator/health/readiness`; 메트릭: `:8081/actuator/prometheus`.
- 이미지: `192.168.67.28:30500/ticketing/<service>:<태그>` (platform 레지스트리 고정 NodePort, `CONTRACTS.md` §4; Dockerfile 주석의 빌드 예시는 `${REGISTRY:-192.168.67.28:30500}`. 푸시는 `infra/cicd/push-images.sh`(TS-015). `infra/k8s/base` 의 `registry.local:5000` 은 kustomize `images:` 치환용 자리표시자. Harbor 전환은 하지 않았다. 현재 태그는 `infra/k8s/overlays/{dev,prod}` 가 정한다), `USER 10001`, `readOnlyRootFilesystem: true` + `/tmp` emptyDir.
- JVM 에이전트: 이미지에 `/opt/agents/opentelemetry-javaagent.jar`, `/opt/agents/scouter/agent.java/scouter.agent.jar` 포함, `JAVA_TOOL_OPTIONS`로 on/off.

### 외부 API (edge-gateway 경유)

| Method & Path | 라우팅 대상 | 설명 |
|---|---|---|
| `GET /api/catalog/events`, `GET /api/catalog/events/{eventId}` | catalog-search-service | Cache-Aside 조회 |
| `POST /api/queue/{eventId}/enter` → `{ticketId, rank}` | queue-service | ZSET 등록 |
| `GET /api/queue/{eventId}/status?ticketId=` → `{rank, admitted, admissionToken?}` | queue-service | 입장 시 HMAC 토큰 발급 |
| `POST /api/orders` (헤더 `Idempotency-Key`, `X-Admission-Token`) | order-payment-service | 게이트웨이가 토큰 서명/만료 선검증. `amount` 는 단가 × 수량(KRW)과 같아야 함(아니면 422) |
| `GET /api/orders/{orderId}` | order-payment-service | |
| `GET /api/ledger/reconciliation?date=YYYY-MM-DD` | settlement-ledger-service | 대사 결과 |

### 내부 API

| Method & Path | 서비스 |
|---|---|
| `POST /internal/inventory/reservations` `{eventId, sku, quantity, orderId, amount, currency}` → `{reservationId, expiresAt}` (재고 부족 시 409, 금액이 단가 × 수량과 다르면 422 `PRICE_MISMATCH`, 단가가 없으면 422 `PRICE_NOT_SET`) | inventory-lock-service |
| `POST /internal/inventory/reservations/{id}/confirm`, `DELETE /internal/inventory/reservations/{id}` | inventory-lock-service |
| `POST /internal/inventory/stock` `{eventId, sku, quantity, unitPrice?}` (재고 적재/리셋, 부하 테스트 준비용) | inventory-lock-service |
| `POST /internal/ledger/reconcile?date=` | settlement-ledger-service |

### Redis 키 규약

| 키 | 타입 | 소유 |
|---|---|---|
| `queue:{eventId}` | ZSET(score=Redis `TIME` µs — ns는 double 정밀도 초과) | queue-service |
| `queue:{eventId}:admitted` | SET/카운터 | queue-service |
| `stock:{eventId}:{sku}` | STRING(int) | inventory-lock-service (Lua `DECRBY` 가드) |
| `resv:{reservationId}` | HASH + TTL(기본 300s) | inventory-lock-service |
| `catalog:event:{eventId}` | STRING(JSON) + TTL | catalog-search-service |
| `ratelimit:*` | SCG RequestRateLimiter | edge-gateway |
