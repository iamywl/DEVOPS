# infra/data-ha — HA 데이터 · 메시징 계층 (Phase 1)

계약(`docs/platform-contract.md`) 기준으로 `data` 네임스페이스에 **CloudNativePG(PostgreSQL 17) · Redis Sentinel · Kafka(Strimzi KRaft)** 를 선언적으로 구성하고,
platform 클러스터에는 CNPG 오프클러스터 백업 대상 **S3 호환 스토어(SeaweedFS)** 를 둔다.

> **표기 주의**: 이 스토어는 원래 MinIO 였으나 공식 이미지를 받을 수 없어 SeaweedFS 로 교체했다([TS-013](../../docs/troubleshooting/README.md#ts-013--minio-이미지가-전부-401)). 계약 안정성을 위해 **리소스/디렉토리/Secret 이름은 `minio` 그대로**(`minio/`, StatefulSet·Service `minio`, `minio-root`, `minio-backup-user`, `minio-backup-creds`, ObjectStore `minio-store`)이고, 아래 본문에서 `minio` 로 쓰인 이름은 모두 SeaweedFS 를 가리킨다.

> **상태(2026-12-23)**: dev·prod 에 배포해 Gate 1 을 통과했다. PG primary 종료 시 쓰기 중단은 27.0~33.1초(목표 30초, 3회 중 1회 초과, [E3](../../sre/reports/e3-cnpg-kill-0.2.13/README.md)), 백업 복원은 114 / 125초에 운영과 값이 같았다([복원 훈련](../ops/README.md)).

## 1. 토폴로지

```mermaid
flowchart TB
    subgraph PLAT["platform 클러스터 · ns backup"]
        MINIO[("S3 스토어(SeaweedFS, 리소스명 minio)\nNodePort 192.168.67.28:30900\nbucket cnpg-backups")]
    end
    subgraph PROD["prod 클러스터 (워커 3대, 전부 hostname required anti-affinity)"]
        subgraph W1["worker-1"]
            PG1[("pg-main-1\nPRIMARY")]
            R0["redis-0 + sentinel\n(master)"]
            K0["kafka-main-dual-0"]
        end
        subgraph W2["worker-2"]
            PG2[("pg-main-2\nstandby (sync)")]
            R1["redis-1 + sentinel\n(replica)"]
            K1["kafka-main-dual-1"]
        end
        subgraph W3["worker-3"]
            PG3[("pg-main-3\nstandby")]
            R2["redis-2 + sentinel\n(replica)"]
            K2["kafka-main-dual-2"]
        end
        PG1 -- "streaming (any 1 sync)" --> PG2
        PG1 -- streaming --> PG3
        R0 -. replicaof .-> R1
        R0 -. replicaof .-> R2
        K0 <--> K1 <--> K2
    end
    APP["ticketing 서비스"] -- "pg-main-rw:5432" --> PG1
    APP -- "pg-main-ro:5432 (CQRS Read)" --> PG2 & PG3
    APP -- "redis-sentinel:26379 / mymaster" --> R0
    APP -- "kafka-main-kafka-bootstrap:9092" --> K0
    PG1 == "WAL 아카이브 + 일일 베이스백업\n(Barman Cloud Plugin)" ==> MINIO
```

| 엔드포인트 (ns `data`) | 구현 |
|---|---|
| `pg-main-rw:5432` / `pg-main-ro:5432` | CNPG Cluster `pg-main` (ro = standby 전용) |
| `redis-sentinel:26379`, master `mymaster` | StatefulSet `redis` (pod 당 redis + sentinel 컨테이너), `redis-headless` |
| `kafka-main-kafka-bootstrap:9092` | Strimzi `Kafka kafka-main` + `KafkaNodePool dual`(controller+broker) |

## 2. Failover 흐름

```mermaid
sequenceDiagram
    participant S as Sentinel x3
    participant M as redis-0 (master)
    participant R as redis-1/2 (replica)
    participant C as 클라이언트(Redisson)
    M--xS: 5s 무응답 (down-after)
    S->>S: SDOWN → quorum 2 → ODOWN
    S->>R: 리더 선출 후 redis-1 을 master 로 승격
    C->>S: get-master-addr-by-name mymaster
    S-->>C: redis-1.redis-headless... (hostname)
    Note over M: 재기동 시 start-redis.sh 가 sentinel 에 master 를 재질의 →<br/>replicaof redis-1 로 기동 (이중 master 방지)
```

```mermaid
flowchart LR
    P[("PRIMARY 장애")] --> O["CNPG 오퍼레이터가<br/>가장 앞선 standby 승격"]
    O --> RW["pg-main-rw 가 새 primary 로 전환"]
    O --> OLD["구 primary 는 standby 로 재조인(pg_rewind)"]
    O -. "prod 동기복제" .-> Q["failoverQuorum + dataDurability=required<br/>→ RPO 0 지향"]
```

## 3. 백업 흐름 (prod 전용)

```mermaid
flowchart LR
    PG[("pg-main primary/standby")] -->|WAL 아카이브| SC["barman-cloud 사이드카\n(plugin v0.16.0)"]
    SB["ScheduledBackup pg-main-daily\n매일 02:00 UTC, method=plugin"] --> SC
    SC -->|"S3 http://192.168.67.28:30900"| MINIO[("SeaweedFS S3 (minio)\ncnpg-backups")]
    CM["cert-manager"] -. mTLS 인증서 .-> PLUG["plugin-barman-cloud\n(cnpg-system)"] --- SC
```

**백업 방식 결정 (CNPG 1.30)**: in-tree `barmanObjectStore` 는 1.26 부터 deprecated, 1.31 이 마지막 지원이며 1.32 에서 제거된다
(upstream `docs/src/backup.md`, v1.30.2). 따라서 **Barman Cloud Plugin(v0.16.0, Helm chart 0.9.0)** 을 사용한다.
플러그인은 **cert-manager 필수**이고 CNPG 와 같은 `cnpg-system` 에 설치해야 하므로 `operators/install.sh prod` 가 cert-manager(v1.21.3)와 플러그인을 함께 설치한다.
dev/staging 에는 백업을 두지 않는다(리소스 절약).

**저장소가 차면 WAL 보관이 멈춘다.** 볼륨 30개가 다 차 약 4시간 반 동안 멈춘 적이 있어 56개로 늘리고 경보를 추가했다([TS-141](../../docs/troubleshooting/README.md)).

## 4. 디렉토리

```
infra/data-ha/
├── namespaces/            data, ticketing (PSA: enforce=baseline, audit/warn=restricted)
├── operators/
│   ├── install.sh         CNPG 0.29.2 · Strimzi 1.3.1 (watch data) [+ prod: cert-manager, barman plugin]
│   └── values/*.yaml
├── base/{cnpg,redis,kafka}  공통 매니페스트 (기본값 = dev 규모)
├── overlays/{dev,staging,prod}
├── minio/                 platform 클러스터용 S3 스토어 — 이름은 minio, 구현은 SeaweedFS (+ 버킷/사용자 Job)
└── scripts/{create-secrets,deploy,verify}.sh
```

## 5. 설계 요점

| 구성요소 | 핵심 설정 |
|---|---|
| CNPG | PG `ghcr.io/cloudnative-pg/postgresql:17.11`(arm64 포함 확인), `managed.roles` 5개(basic-auth Secret, `cnpg.io/reload` 라벨), `Database` CR 5개, `enablePDB`, prod `synchronous: any 1 / required / failoverQuorum`, prod anti-affinity `required` (dev/staging `preferred`), `monitoring.enablePodMonitor=false` (Alloy 가 수집) |
| Redis | 직접 작성 StatefulSet, `redis:7.4.12`, AOF everysec, `noeviction`, `maxmemory` 오버레이별, uid 999 / readOnlyRootFilesystem / drop ALL, PDB minAvailable 2, hostname announce(`replica-announce-ip`, `resolve-hostnames`, `announce-hostnames`), 설정은 메모리 emptyDir(sentinel 이 재작성) |
| Kafka | Strimzi 1.3.1 / Kafka `4.3.2` (`metadataVersion 4.3-IV0`), KRaft 전용 `kafka.strimzi.io/v1`, listener `plain:9092` + `tls:9093`, `auto.create.topics.enable=false`, 토픽 13개(메인 5 + retry 3 + dlq 3 + DLQ 직행 2)를 `KafkaTopic` CR 로 선언(DLQ 보존 30일, retry 3일, main 7일) |
| MinIO(이름) → 실제 구현 SeaweedFS | `docker.io/chrislusf/seaweedfs:v3.33`(S3 게이트웨이 :9000, identities.json 은 Secret 에서 기동 시 생성, 백업 계정은 `cnpg-backups` 한정), 20Gi `local-path`, S3 API 만 고정 NodePort `30900`. **MinIO 공식 이미지가 레지스트리에서 사라져 교체 (TS-013)** |

### Redis 부트스트랩 규칙

1. 다른 두 pod 의 sentinel 에 `SENTINEL get-master-addr-by-name mymaster` 질의.
2. 응답이 있으면 그 master 가 실제로 `role:master` 가 될 때까지 대기(최대 60s) 후 추종. 끝내 안 되면 실패(재시작) — ordinal 규칙으로 폴백하지 않아 split-brain 을 피한다.
3. 아무도 응답하지 않으면(최초 설치/전체 재시작) ordinal 0 이 master, 나머지는 `redis-0` 의 replica.
4. 전체 pod 를 동시에 잃은 뒤 redis-0 이 가장 오래된 AOF 를 가졌다면 그 상태로 master 가 된다(알려진 한계; 스톡/큐 데이터는 Phase 5 에서 재적재 시나리오 검토).
5. Sentinel 자체 인증(`requirepass`/`sentinel-pass`)은 **미적용**: 계약상 클라이언트는 `redis-auth` 하나만 쓰므로(Redisson `sentinelPassword` 불필요). Phase 3 에서 CiliumNetworkPolicy 로 26379 접근을 제한하고, 필요 시 sentinel 인증을 추가한다.
6. `noeviction`: `maxmemory` 도달 시 쓰기가 OOM 오류로 거절된다(재고/큐 데이터 보호 목적).

## 6. 리소스 예산 (설정된 requests / limits 합계)

> 매니페스트에 선언한 값의 합계이며 실측 사용량이 아니다. 오퍼레이터 파드 포함 여부를 표에 구분했다.

| 환경 | 워커 | PG | Redis(3×2컨테이너) | Kafka | Topic Operator | 데이터 합계 req / lim | 오퍼레이터 추가 | 
|---|---|---|---|---|---|---|---|
| dev | 1 × 4vCPU/10GB | 2 × 512Mi/768Mi | 480Mi/960Mi | 1 × 768Mi/1Gi | 192Mi/384Mi | **CPU 1.0/5.6 · 메모리 2.4Gi/3.8Gi** | CNPG+Strimzi ≈ 384Mi/640Mi |
| staging | 1 × 4vCPU/6GB | 2 × 384Mi/640Mi | 264Mi/528Mi | 1 × 512Mi/768Mi | 128Mi/256Mi | **CPU 0.8/4.5 · 메모리 1.6Gi/2.8Gi** | 동일 ≈ 384Mi/640Mi |
| prod | 3 × 6vCPU/12GB | 3 × 1Gi/3Gi | 1.3Gi/2.5Gi | 3 × 1.5Gi/2Gi | 192Mi/384Mi | **CPU 3.4/16.1 · 메모리 9.0Gi/17.9Gi** (워커 총 36GB 의 ≈25% req) | CNPG+Strimzi+cert-manager+plugin ≈ 0.56Gi/1.1Gi |

- staging 은 노드 RAM 6GB 라 가장 빠듯하다. 데이터 계층 req ≈ 2.0Gi(오퍼레이터 포함) → 앱 7개를 replicas 1 · 낮은 Xmx 로 얹어야 하며, 부족하면 `overlays/staging` 의 PG/Redis/Kafka 패치 값을 줄인다.
- prod 스토리지(local-path): PG 3×(15Gi+5Gi WAL), Kafka 3×15Gi, Redis 3×2Gi ≈ 111Gi / 워커 3대(워커당 약 37Gi, 디스크 80G).
- Kafka 힙: prod 1g(컨테이너 2Gi), dev 384m, staging 256m.

## 7. 실행 순서 (macOS 호스트, kubeconfig 는 `infra/cluster/kubeconfig/<cluster>.yaml`)

```mermaid
flowchart LR
    A["deploy.sh platform\nS3 스토어(minio=SeaweedFS) + 버킷 + 백업 사용자"] --> B["deploy.sh prod"]
    B --> C["verify.sh prod"]
    D["deploy.sh dev / staging"] --> E["verify.sh dev / staging"]
    subgraph deploy.sh
      direction LR
      O["operators/install.sh"] --> SEC["create-secrets.sh"] --> APPLY["kubectl apply -k overlays/<env>"] --> WAIT["wait Ready"]
    end
```

```bash
cd infra/data-ha
scripts/deploy.sh platform        # S3 스토어 minio=SeaweedFS (prod 백업 자격증명의 원본이므로 prod 보다 먼저)
scripts/deploy.sh dev             # 또는 staging / prod
scripts/verify.sh dev             # Gate 1: PASS/FAIL 라인, FAIL 있으면 exit 1
```

사전 검증(클러스터 불필요):

```bash
for o in dev staging prod; do kubectl kustomize overlays/$o >/dev/null; done
kubectl kustomize minio >/dev/null
yamllint . && shellcheck -x -P scripts scripts/*.sh operators/install.sh
```

`verify.sh` 점검 항목: data 파드 전부 Ready / CNPG `readyInstances`·`phase`·`pg_stat_replication`(streaming = instances-1, prod 는 sync≥1)·DB 5개·롤 5개·ro 엔드포인트·(prod) ContinuousArchiving /
Redis sentinel master·replica 2·sentinel 2·`noeviction`·쓰기/읽기 / Kafka 토픽 **13개 전부**(DLQ 직행 2개 포함)의 존재와 토픽별 partitions/RF(prod 메인 12/3 · retry/dlq 3/3, dev 3/1 · 1/1)·KafkaTopic Ready·전용 토픽 `ops.verify.probe` 의 produce→consume 라운드트립·under-replicated 0.
라운드트립은 전용 토픽에 마커 1건을 남기고 그 위치부터만 읽는다. 업무 토픽을 쓰지 않으므로 언제 실행해도 된다(TS-056·122).

## 8. 시크릿

`scripts/create-secrets.sh` 가 `openssl rand -hex` 로 생성하며 **이미 있으면 유지**한다(멱등). 값은 외부 명령 argv·파일·로그에 남기지 않고 stdin 으로만 `kubectl apply` 한다.

| Secret | 위치 |
|---|---|
| `pg-{catalog,inventory,orders,ledger,audit}-app` (basic-auth, username=롤명) | `data` → `ticketing` 동기화 |
| `redis-auth` (`password`) | `data`, `ticketing` |
| `queue-admission-hmac` (`secret`) | `ticketing` |
| `minio-root`, `minio-backup-user` | platform `backup` |
| `minio-backup-creds` (platform 의 `minio-backup-user` 복사) | prod `data` |

## 9. 라벨 · 사이드카 리소스

- `data`/`backup` 워크로드는 계약 라벨 `app.kubernetes.io/part-of: ticketing` 을 단다. 직접 작성한 Redis StatefulSet · SeaweedFS(`minio`) · 네임스페이스 · Secret 은 매니페스트에서, CNPG 파드는 `spec.inheritedMetadata.labels` 로 전파한다.
- **예외 — Strimzi(Kafka) 파드**: 파드의 `app.kubernetes.io/part-of` 는 항상 `strimzi-kafka-main` 이다. `Kafka`/`KafkaNodePool` 의 `metadata.labels` 와 `template.pod.metadata.labels` 로 `app.kubernetes.io/*` 키를 넣어도 오퍼레이터가 버린다(dev 에서 같은 위치에 `zz-test` 라벨을 넣으면 파드에 붙고 `app.kubernetes.io/part-of` 는 안 붙는 것을 실측, [TS-016](../../docs/troubleshooting/README.md)). 계약 라벨을 강제하는 Gatekeeper 제약(Phase 3)은 `data` NS 의 Strimzi 파드를 면제하거나 `ticketing` NS 로 범위를 한정해야 한다.
- prod 의 `plugin-barman-cloud` 사이드카(재시작 가능 init container)는 `ObjectStore.spec.instanceSidecarConfiguration.resources` 로 requests 50m/128Mi · limits 500m/512Mi 를 지정한다(Gate 1 H1).

## 10. 알려진 제약 / 주의

- **MinIO 공식 이미지는 더 이상 받을 수 없다(리소스명은 `minio` 유지, 실체는 SeaweedFS)**: 2026-12-04 실측 `quay.io/minio/{minio,mc}`·`docker.io/minio/minio` 의 모든 태그가 익명 pull 401(저장소 비공개/삭제로 추정, GitHub 저장소는 유지보수 중단). 그래서 `minio/` 디렉토리는 리소스 이름(`minio`, Secret `minio-*`)만 계약 안정성을 위해 유지하고 구현을 SeaweedFS 로 바꿨다(TS-013). 다른 S3 호환 스토어로 바꿀 때는 ObjectStore `endpointURL` 만 맞추면 된다.
- S3 스토어(`minio`)는 LB VIP 가 아니라 platform-w1 고정 NodePort(`192.168.67.28:30900`)로 노출한다(Tart Softnet 이 VIP 를 차단, TS-011). 노드 IP 가 바뀌면 ObjectStore `endpointURL` 도 바꿔야 한다.
- CNPG bootstrap `initdb` 기본 DB `app`/롤 `app` 이 함께 생성된다(미사용). 5개 앱 DB 는 `Database` CR 로 생성된다.
- PSA: `data` 는 enforce=baseline + audit/warn=restricted. 파드 시큐리티컨텍스트를 restricted 요건(non-root, drop ALL, seccomp RuntimeDefault, no privilege escalation)에 맞췄으나 **런타임 미검증**이므로
  기동 후 `kubectl -n data get events | grep -i violate` 가 0건이면 `pod-security.kubernetes.io/enforce: restricted` 로 올린다.
- Redis/Kafka 설정 변경은 ConfigMap 해시 접미사(Redis) / Strimzi 롤링으로 자동 반영된다. Strimzi 롤링 시 prod 는 `min.insync.replicas=2` 로 한 번에 1 브로커만 내려간다.
- 지표는 CNPG PodMonitor 대신 Alloy 가 모은다([`observability/`](../../observability/README.md)). Kafka 브로커 내부 지표(JMX)는 모으지 않는다.

## 11. DB 연결 예산 (TS-060 / TS-070)

**결론**: 롤별 `connectionLimit` = (HPA `maxReplicas` + `maxSurge` 1) × 파드당 Hikari 풀. 한 서버(primary)의 쓰기 합이 `max_connections − superuser_reserved(3) − 운영 여유(streaming_replica·postgres·exporter ≈ 8)` 이하가 되도록 풀을 줄였다. 이전에는 풀 20~30 × 최대 8 파드가 한도 40 의 4~6 배였다(최대 파드에서 `too many connections for role`).

```mermaid
flowchart LR
  P["파드 × (HPA max + surge 1)"] --> H["Hikari maximum-pool-size\n(overlay 가 아니라 base Deployment env)"]
  H --> R["롤 connectionLimit (CNPG managed roles)"]
  R --> M["max_connections 400\n- 예약 3 - 운영 여유 ≈8"]
```

prod 정합표 (`max_connections=400`, TS-121 로 200→300, TS-136 으로 300→400, 한 서버 기준; 읽기 풀은 `pg-main-ro` 의 standby 2대로 가므로 primary 합에 넣지 않음):

| 롤 | 서비스 | HPA max | 풀(쓰기) env | (max+1)×쓰기 풀 = primary 점유 | 읽기 풀 env → standby 점유 | `connectionLimit` (이전→이후) |
|---|---|---|---|---|---|---|
| inventory_app | inventory-lock | 8 | `DB_POOL_MAX=15` (prod overlay 패치; base/dev 는 7), min-idle 2 | 9×15 = 135 | — | 63 → **135** |
| order_app | order-payment | 8 | `DB_POOL_MAX=15` (prod overlay 패치; base/dev 는 6), min-idle 1 | 9×15 = 135 | — | 40 → **135** |
| catalog_app | catalog-search | 8 | `DB_WRITE_POOL_MAX=2` (이전 3) | 9×2 = 18 | `DB_READ_POOL_MAX=6` (이전 20) → 9×6 = 54 | 40 → **54** |
| ledger_app | settlement-ledger | 3 | `DB_POOL_MAX=5` (이전 15) | 4×5 = 20 | `DB_READ_POOL_MAX=3` (이전 8) → 4×3 = 12 | 40 → **20** |
| audit_app | notification-audit | 4 | `DB_POOL_MAX=4` (이전 10) | 5×4 = 20 | — | 40 → **20** |
| **primary 합** | | | | **328** | | 한도 가용 = 400−3−≈8 ≈ **389** (여유 ≈61) |

- 롤 한도는 서버별로 센다. 읽기 풀(catalog 54·ledger 12)은 standby 에서 따로 센다 — 한 롤이 primary 에서 쓰는 수와 standby 에서 읽는 수 중 **큰 쪽**이 `connectionLimit` 이 된다(catalog 54, ledger 20).
- 알려진 한계: 페일오버 직후 읽기 풀이 새 primary 와 같은 서버에 모이는 경우(standby 1 대만 남음)는 catalog 가 연결을 최대 72개까지 요구할 수 있다. 롤 한도 54 에서 먼저 막혀 연결 오류가 날 수 있다(재현하지 않음). 이 경우 `max_connections` 상향(재시작 필요) 또는 PgBouncer 가 정공법이다.
- dev(`max_connections 100`, HPA max 2 → 3 파드): 같은 env 로 쓰기 합 = 21+18+6+15+12 = 72, 롤 한도는 base 의 40 유지(각 롤 ≤ 24).
- 파드가 늘면 이 표를 다시 계산해야 한다: HPA `maxReplicas` 를 올리는 변경은 반드시 위 곱셈과 `connectionLimit` 을 함께 바꾼다.
- 이 크기로 잰 쓰기는 207.4 / 206.4 TPS 이고, 남은 병목은 DB 연결이 아니라 맥 CPU 다([TS-140](../../docs/troubleshooting/README.md)).
- TS-121: prod `max_connections` 200→300, PG 파드 memory limit 2Gi→3Gi, order 풀 6→15(`infra/k8s/overlays/prod/kustomization.yaml` 패치). 근거·실측은 `docs/troubleshooting/README.md` TS-121. `synchronous_commit`/ANY 1 불변.
