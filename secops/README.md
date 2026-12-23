# secops — 보안·정책 레이어 (Phase 3 DevSecOps)

> **결론**: `dev`·`prod` 의 `ticketing`/`data` 에 **Terraform 가드레일**(Quota·LimitRange·최소권한 RBAC), prod 에 **OPA Gatekeeper 3종 정책**, `ticketing` 에 **CiliumNetworkPolicy(Ingress+Egress 대칭, `catalog` 는 L7 GET 한정)**, dev·prod 에 **Trivy Operator**, platform 에 **Vault(TLS, file 스토리지) + dev PG 동적 자격증명**을 실제로 적용하고 실증했다. 적용 전·중·후 `infra/k8s/scripts/smoke.sh` 는 dev·prod 모두 **38 PASS / exit 0** 을 유지했다.
> **지금(2026-12-23)**: 이 문서의 이미지 수치는 12-04 값이다. 현재 서비스 이미지 7개는 **CRITICAL 0 · HIGH 0** 이고, 점검은 dev·prod 각 40 PASS 다.
> **미수행(숨기지 않음)**: Istio STRICT mTLS, Keycloak OIDC, 서비스 파드의 Vault 동적 시크릿 실사용(Agent 주입) — 사유는 [§8](#8-미수행-범위와-이유).
> 모든 수치는 이번 세션의 명령 실행 출력이며 원본은 [`docs/evidence/phase3/secops/`](../docs/evidence/phase3/secops/) 에 있다(실패 실행은 `-FAILED`/`-INVALID`). 만난 문제는 [TS-021~027](../docs/troubleshooting/README.md#phase-3--보안정책-secops).

## 1. 항목별 결과

| # | 항목 | 상태 | 핵심 실측 | 증빙 |
|---|---|---|---|---|
| 1 | Terraform (dev·prod × ticketing·data) | **완료** | `fmt -check`·`validate` OK, `plan` 24 add → `apply` 24 added, 재 `plan` "No changes", 적용 후 smoke 38/38 (dev·prod) | `terraform-plan.log`, `terraform-apply.log`, `smoke-*-after-terraform.log` |
| 2 | Gatekeeper (prod) | **완료** | 템플릿 3 + 제약 6(ticketing=`deny`, data=`dryrun`). 위반 매니페스트 4종 거부, 정상 1종 통과, ticketing 위반 **0**, data audit 위반 **12**(전부 Strimzi 파드의 라벨, TS-016) | `gatekeeper-admission-tests.log`, `gatekeeper-audit.log` |
| 3 | CiliumNetworkPolicy (dev→prod) | **완료** | 정책 9개(서비스 7 + default-deny + 분석 Job), 검증 18/18 PASS (dev·prod 각각), Hubble `DROPPED` 관찰, smoke 38/38 | `netpol-verify-{dev,prod}.log`, `smoke-*-final.log` |
| 4 | Trivy Operator (dev·prod) | **완료** | `VulnerabilityReport` 생성, 서비스 이미지 7종 CRITICAL 2 / HIGH 0 = 로컬 Trivy(TS-007)와 일치 | `trivy-operator-reports.txt` |
| 5 | Vault (platform) | **완료(범위 내)** | `database/creds/ticketing-ro` 발급 → 실제 PG SELECT 성공 → `lease revoke` 후 접속 실패, TTL 만료 후 접속 실패 | `vault-demo.log` |
| 6 | Ansible `--tags gatekeeper\|trivy\|vault` | **완료** | `--syntax-check` OK, 수렴 상태 재실행 `changed=0`, 값 변경 시 `changed=1` 후 재실행 `changed=0` | `ansible-*.log` |
| 7 | Istio / Keycloak / 앱의 Vault 사용 | **미수행** | — | [§8](#8-미수행-범위와-이유) |

## 2. 정책 계층 (무엇이 어디서 막는가)

```mermaid
flowchart TB
    subgraph BUILD["빌드·배포 이전 (공급망)"]
        TF["Terraform\nQuota · LimitRange · RBAC"]
        TV["Trivy Operator\nVulnerabilityReport (dev·prod)"]
    end
    subgraph ADMIT["API 서버 admission (prod)"]
        PSA["PodSecurity (NS 라벨)\nticketing: enforce=baseline"]
        GK["OPA Gatekeeper\n① :latest/태그 없음 금지\n② 라벨 3종 필수\n③ privileged 금지\nticketing=deny · data=dryrun(audit)"]
        QT["ResourceQuota / LimitRange\n(Terraform)"]
    end
    subgraph RUN["런타임 (dev·prod)"]
        CNP["CiliumNetworkPolicy\ndefault-deny-all + 서비스별 Ingress/Egress\ncatalog: L7 GET 만"]
        HUB["Hubble\nDROPPED verdict 관측"]
    end
    subgraph SECRET["시크릿"]
        V["Vault (platform, TLS)\nDB 동적 자격증명 TTL 1h"]
    end
    TF --> QT
    PSA --> GK --> QT
    CNP --> HUB
    V -.->|다음 단계: Agent 주입| RUN
    TV -.->|스캔 결과| BUILD
```

**Figure 1** — 방어선 4층. privileged 는 PSA 와 Gatekeeper 가 이중으로 막는다(Pod 직접 생성은 PSA 가 먼저, Deployment 등 컨트롤러 경유는 Gatekeeper — [TS-024](../docs/troubleshooting/README.md#ts-024--privileged-위반을-podsecurity-가-먼저-거부해-gatekeeper-증명이-안-됨)). 점선은 아직 연결되지 않은 경로.

## 3. 네트워크 허용 관계 (`ticketing`, dev·prod 동일)

```mermaid
flowchart LR
    EXT(["외부\nNodePort 30843/30880"]) -->|8443/8080| EDGE
    subgraph T["namespace ticketing — default-deny-all"]
        EDGE["edge-gateway"]
        Q["queue-service"]
        C["catalog-search-service"]
        O["order-payment-service"]
        L["settlement-ledger-service"]
        I["inventory-lock-service"]
        N["notification-audit-worker"]
        P["catalog-canary-probe\n(Argo 분석 Job, prod)"]
    end
    EDGE -->|8080| Q
    EDGE -->|"8080 · L7 GET 만"| C
    EDGE -->|8080| O
    EDGE -->|8080| L
    O -->|8080| I
    P -->|"8080 · L7 GET 만"| C
    subgraph D["namespace data (CNP 는 §4-1)"]
        R[("Redis 6379/26379")]
        PG[("PG pg-main 5432")]
        K{{"Kafka 9092"}}
    end
    EDGE --> R
    Q --> R
    C --> R
    C --> PG
    I --> R
    I --> PG
    I --> K
    O --> PG
    O --> K
    L --> PG
    L --> K
    N --> PG
    N --> K
    DNS["kube-dns :53 UDP/TCP\n(모든 서비스 Egress)"]
    T -.-> DNS
```

**Figure 2** — 화살표 = 허용된 호출(Ingress 쪽 정책과 Egress 쪽 정책이 **쌍으로** 존재). 그림에 없는 경로는 모두 차단. 근거는 각 서비스 `deployment.yaml` 의 env(`*_URI`, `DB_URL`, `REDIS_SENTINEL_NODES`, `KAFKA_BOOTSTRAP_SERVERS`)와 계약 §6.

### 대칭 규칙

| 서비스 | Ingress 허용 | Egress 허용 (모두 + `kube-dns :53 UDP/TCP`) |
|---|---|---|
| edge-gateway | 외부(`world`/`host`/`remote-node`) 8443·8080, 관리 9090·8082 | Redis, queue/catalog/order/ledger `:8080` |
| queue-service | edge `:8080` | Redis |
| catalog-search-service | edge `:8080`(GET), 분석 Job `:8080`(GET) | Redis, PG 5432 |
| inventory-lock-service | order `:8080` | Redis, PG, Kafka |
| order-payment-service | edge `:8080` | PG, Kafka, inventory `:8080` |
| settlement-ledger-service | edge `:8080` | PG, Kafka |
| notification-audit-worker | (앱 포트 없음) | PG, Kafka |
| catalog-canary-probe (Job) | 없음(명시적 전면 차단) | catalog `:8080` |

### 메트릭·프로브 포트의 Ingress 범위 (Phase 4 연계)

모든 서비스의 관리 포트(서비스 `8081`, edge `9090`·`8082`)는 **포트를 한정**하고 소스를 두 부류로만 연다.

1. `host` + `remote-node` 엔티티 — kubelet 프로브와 API 서버 pod-proxy(`smoke.sh` 가 `/actuator/prometheus` 를 읽는 경로). Cilium 은 로컬 호스트→파드 트래픽을 기본 허용하므로 `host` 는 프로브용 명시이고, `remote-node` 는 다른 노드(컨트롤 플레인)에서 오는 pod-proxy 용이다.
2. 네임스페이스 `monitoring` 의 파드 — Phase 4 에서 dev/prod 안에 둘 스크레이퍼(Prometheus agent 등)를 가정. **platform 의 Prometheus 는 다른 클러스터라 파드 IP 로 직접 스크레이프할 수 없으므로**, 각 클러스터 안의 스크레이퍼가 `remote-write`(`192.168.67.28:30909`)하는 구조를 전제했다.

Phase 4 가 다른 NS 이름(예: `observability`)을 쓰면 `11~17` 파일의 `monitoring` 한 줄만 바꾼다. **이후 허용함**: `observability/policies/30-*.yaml` 이 OTel·Scouter Egress 를 연다. 아래는 그 전의 기록이다. 서비스→OTel Collector(`192.168.67.28:30317/30318`), Scouter(`:30610`) Egress — APM 에이전트가 꺼져 있어 지금은 불필요하며, 켤 때 서비스별 Egress 에 `toCIDR: 192.168.67.28/32` + 해당 포트를 추가해야 한다(안 하면 대칭 위반이 아니라 "허용 누락"으로 트레이스가 조용히 사라진다).

## 4. Vault 동적 시크릿 흐름

```mermaid
sequenceDiagram
    autonumber
    participant Op as 운영자 (macOS 호스트)
    participant V as Vault (platform, NS vault)
    participant NP as dev-w1:30532 (PG NodePort)
    participant PG as dev PG pg-main (data)
    participant App as 앱/클라이언트
    Op->>V: configure.sh (TLS 30820, root 토큰은 .state 에만)
    V->>NP: vault_admin 으로 접속 (sslmode=require)
    NP->>PG: primary 파드로 전달 (externalTrafficPolicy Local)
    V->>PG: ALTER ROLE vault_admin PASSWORD (rotate-root → Vault 만 앎)
    App->>V: vault read database/creds/ticketing-ro (토큰 정책 ticketing-db-ro)
    V->>PG: CREATE ROLE "v-token-…" … VALID UNTIL +1h IN ROLE vault_ro
    V-->>App: username / password / lease_id (TTL 3600s)
    App->>PG: 발급 계정으로 접속 (SELECT 성공 / INSERT 거부)
    Op->>V: vault lease revoke (또는 TTL 만료)
    V->>PG: pg_terminate_backend + DROP ROLE
    App-xPG: 접속 실패 (password authentication failed)
```

**Figure 3** — 이번 범위는 "발급→접속→폐기" 까지. 서비스 파드가 Vault 에서 직접 받는 단계(Agent 주입)는 §8.

### 설계 결정 (근거)

| 결정 | 이유 | 대안·한계 |
|---|---|---|
| 저장소 `file` + PVC 2Gi, 단일 인스턴스, dev 모드 아님 | 요구사항(dev 모드 금지). 재기동해도 데이터 유지(수동 unseal 필요) | HA/raft 는 platform 워커 2대·단일 노드 구성에 과함 |
| 리스너 TLS (OpenSSL 자체 CA, `scripts/gen-tls.sh`) | NodePort 로 평문 자격증명이 노드 사이를 지나지 않게 | 인증서 1년, `FORCE=1` 로 재발급. 호스트는 `--cacert .state/tls/ca.crt` |
| NodePort 는 **별도 Service `vault-nodeport`(8200 만)** | 차트의 `service.type: NodePort` 는 클러스터 포트 8201 까지 임의 NodePort 로 노출했다(실측: `8200:30820, 8201:31980`) → ClusterIP 로 되돌리고 8200 만 30820 으로 노출 | — |
| dev PG 노출: `pg-main-vault-nodeport`(NodePort **30532**, primary 한정, `externalTrafficPolicy: Local`) | TS-011 로 LB VIP 불가 → NodePort 외 방법 없음(포트포워드는 상시 경로가 못 됨). replica/ro 는 노출하지 않음 | 아래 "잔여 위험" |
| 연결 DB 는 `catalog` 하나, 역할 `ticketing-rw/ro` | PG 권한은 DB 단위라 역할 1개 = DB 1개. 계약의 역할명 2개를 지키려고 파일럿 DB 를 `catalog` 로 선택(읽기·쓰기 모두 쓰는 DB) | 나머지 4개 DB(inventory/orders/ledger/audit)는 연결·역할을 DB 별로 추가해야 함 — 미수행 |
| 그룹 롤 `vault_ro/vault_rw` + `vault_admin`(CREATEROLE, **NOT SUPERUSER**) | 동적 계정이 테이블 소유자가 아니어도 권한을 상속하도록. 슈퍼유저 자격증명을 Vault 에 두지 않음 | `pg_signal_backend` 부여(폐기 시 세션 종료용) |
| 생성 시 `VALID UNTIL` | Vault 가 죽어도 PG 가 TTL 이후 로그인을 막는 2중 방어 | — |
| init 키 3/임계 2, 저장은 `.state/vault-init.json`(0600, gitignore) | 요구사항(git 밖). **랩 타협**: 조각을 한 파일에 둠 → Shamir 의 이점 없음 | 운영은 조각 분산 보관 또는 KMS auto-unseal |
| root 토큰 유지 | 설정 스크립트가 사용 | 운영은 설정 후 폐기하고 `generate-root` 로 필요 시 재발급 |

**CiliumNetworkPolicy 와의 관계**: Vault→PG 는 클러스터 밖(다른 클러스터) 경로지만 **dev `data` NS 에 CNP 가 생기면서 이 포트도 정책 대상이 되었다**([§4-1](#4-1-data-ns-ciliumnetworkpolicy-ts-090)). 접속 소스는 Vault 파드가 도는 platform 노드의 SNAT IP(192.168.67.27~29)로 `fromCIDR` 한정했고, 정책 적용 후에도 `database/creds/ticketing-ro` 발급이 성공함을 확인했다(Vault→PG 경로 유지). 같은 서브넷의 임의 호스트(Mac, 192.168.67.1)에서 `dev-w1:30532` 는 이제 `Policy denied DROPPED`(Hubble)로 타임아웃한다 — 기존 "서브넷 누구나 접속" 잔여 위험은 해소.

## 4-1. `data` NS CiliumNetworkPolicy (TS-090)

**결론**: `data` NS(PG·Redis·Kafka)에 default-deny + 컴포넌트별 Ingress/Egress 대칭 허용을 dev·prod 에 적용했다. 적용 후 `verify.sh prod` PASS(21 PASS), `smoke.sh prod` 38 PASS, `smoke.sh dev` 38 PASS, **Hubble `data` NS DROPPED 0건**(prod 5분 관찰 + 15분 조회). 정책은 추측이 아니라 **적용 전 Hubble 관찰**에서 뽑았다([TS-092](../docs/troubleshooting/README.md#ts-092--hubble-링-버퍼가-45초라-1차-관찰이-불완전했다)).

```mermaid
flowchart LR
    subgraph T["ticketing"]
      EG[edge-gateway]; QS[queue]; CS[catalog]; IL[inventory]; OP[order-payment]; SL[settlement]; NA[notification]
    end
    subgraph D["data (default-deny + allow)"]
      R[(Redis+Sentinel<br/>6379/26379)]; P[(CNPG pg-main<br/>5432/8000/9187)]; K[(Kafka<br/>9090/9091/9092)]; EO[entity-operator]
    end
    EG & QS & CS & IL --> R
    CS & IL & OP & SL & NA --> P
    IL & OP & SL & NA --> K
    R <-->|복제·센티널| R
    P <-->|스트리밍 복제 5432, instance mgr 8000| P
    K <-->|KRaft 9090·복제 9091·9092| K
    CNPG[cnpg-system operator] -->|8000| P
    STR[strimzi operator] -->|9090/9091/8443| K
    EO -->|9091| K
    AL[monitoring alloy] -->|6379| R
    AL -->|9187| P
    AL -->|9092| K
    P -->|prod: 192.168.67.28:30900 /32| MINIO[(platform MinIO 백업)]
    VAULT[platform Vault 노드 .27-.29] -.->|dev: 30532 -> 5432| P
```

| 파일 (`secops/policies/cilium-data/`) | 대상 | Ingress | Egress |
|---|---|---|---|
| `00-default-deny-data.yaml` | data 전체 | 전면 차단 | 전면 차단 |
| `10-redis.yaml` | Redis/Sentinel | ticketing 4개 서비스, redis 피어(6379/26379), alloy(6379) | kube-dns:53 + redis 피어 |
| `20-postgres.yaml` | `cnpg.io/cluster=pg-main` | ticketing 5개 서비스(5432), pg 피어(5432/8000), cnpg-system(8000), host/remote-node(8000 프로브), alloy(9187) | kube-dns:53, pg 피어, kube-apiserver:6443 |
| `30-kafka.yaml` | Kafka 브로커 | ticketing 4개 서비스·alloy(9092), 브로커·entity-op·strimzi(9090/9091/9092), strimzi(8443) | kube-dns:53 + 브로커 피어 |
| `31-kafka-entity-operator.yaml` | Entity Operator | host(8080 프로브) | kube-dns:53, kafka:9091, kube-apiserver:6443 |
| `prod/40-postgres-backup-egress.yaml` | pg (prod) | — | `192.168.67.28/32:30900` (MinIO 백업) |
| `dev/40-postgres-vault-nodeport.yaml` | pg (dev) | `192.168.67.27-29/32 -> 5432` (Vault) | — |

- **페일오버 경로(정책 상 근거, 실제 시험은 하지 않음)**: Redis — 파드 간 6379/26379 양방향 + kube-dns(센티널 호스트명 해석, 30분 1110건) + 클라이언트 4종이 6379/26379 모두 허용(새 마스터로 재접속). CNPG — 파드 간 5432(스트리밍 복제)·8000(instance manager)·오퍼레이터→8000(승격/상태)·pg→apiserver:6443·`cnpg.io/cluster` 라벨이 같은 init/join Job 포함, WAL 아카이브 egress 는 모든 pg 파드. Kafka — 브로커 간 9090/9091/9092 양방향.
- **적용 순서와 롤백**: allow 정책 → 클러스터별 extra → 마지막에 default-deny. `apply-data.sh <dev|prod>` 가 적용 후 `verify.sh`·`smoke.sh` 를 돌려 실패 시 자동 삭제한다(`--rollback` 수동). dev 먼저 적용해 통과 후 prod.
- **음성 검증**: prod 에서 `default` NS 의 임의 파드 → `redis-headless:6379` 는 BLOCKED, Hubble `data/redis-0:6379 ... INGRESS DENIED ... Policy denied DROPPED`. dev 에서 Mac(192.168.67.1) → `192.168.67.31:30532` 타임아웃 + `data/pg-main-1:5432 ... DROPPED`.
- **한계**: (1) Strimzi 가 만든 K8s NetworkPolicy 가 9092/9093 을 전 소스에 허용한다 — Cilium 은 둘을 합집합으로 적용하므로 Kafka 9092 는 이 CNP 로 좁혀지지 않는다. (2) 오퍼레이터→pg 는 관찰된 8000 만 허용(5432 미허용) — 카오스 실험에서 막히면 정책 보강 대상. (3) Chaos Mesh 는 `data` NS 에서 네트워크 주입 대상 파드의 netns 를 호스트에서 조작하므로 이 정책과 별개로 동작한다고 **판단**하나 실험으로 확인하지 않았다.
- 증빙: [`docs/evidence/phase3/secops-data-netpol/`](../docs/evidence/phase3/secops-data-netpol/)

### 4-2. 실습 타협 재검토 (TS-093)

| 항목 | 판단 | 근거 |
|---|---|---|
| dev PG NodePort 30532 | **유지(필요) + 소스 한정** | Vault 가 platform 클러스터에 있어 dev PG 에 닿는 경로는 크로스 클러스터 NodePort 뿐(TS-011). 대신 위 CNP 로 platform 노드 3개의 /32 만 허용 |
| Gatekeeper `failurePolicy: Ignore` | **변경하지 않음(요청)** — 근거: 실측 웹훅 `validation.gatekeeper.sh` fp=Ignore, timeout=3s, `gatekeeper-system` NS 제외 | `Fail` 이면 Gatekeeper 파드(controller 2개)가 내려간 순간(클러스터 재기동·노드 장애) 모든 NS 의 파드 생성이 막혀 복구 자체가 막히는 순환이 생긴다. 이 환경은 맥북 슬립/재기동이 잦아(TS-046) 위험이 크다. 대가: Gatekeeper 장애 중에는 정책이 우회된다 — audit(주기 감사)가 사후 탐지. 별도 웹훅 `check-ignore-label` 은 이미 `Fail` |
| Vault unseal 키·root 토큰 단일 파일 | 유지 | 실습 타협(§4 표). 변경은 KMS/분산 보관 필요 |
| ArgoCD HTTP 30080 | 유지 | 이번 범위 밖 |

## 5. 실증 결과 (실측)

### 5.1 Terraform — 쿼터 산정

| 대상 | 현재 사용(실측) | 설정값 | 산정 근거 |
|---|---|---|---|
| prod `ticketing` requests CPU / 메모리 | 4850m / 9408Mi | **13 / 20Gi** (이전 10 / 16Gi, TS-136) | 쓰기 최대 구성(주문 8 · 재고 8 · 감사 4 · 정산 3 · 게이트웨이 4 · catalog 4 · queue 4 = 10.0 CPU / 18.4Gi)이 들어가야 한다. HPA max 전체 합계(15.2 CPU / 26.3Gi)는 노드 용량(워커 3×6 CPU, 3×11.5Gi)의 80% 룰로 어차피 도달 불가 → 노드 80% 에서 `data`·시스템 몫을 뺀 현실적 상한(≈2× 현재) |
| prod `ticketing` limits CPU / 메모리 | 20500m / 18048Mi | 56 / 40Gi (이전 40 / 28Gi, TS-136) | 같은 구성 34Gi + 롤링 업데이트 surge 여유. 이전 값에서는 게이트웨이가 8파드가 되면 주문·재고 파드가 하나도 늘지 못했다 |
| prod `data` requests CPU / 메모리 | 3575m / 9552Mi | 6 / 14Gi | Kafka·PG 스케일/롤링 여유 |
| prod `data` limits / pods / storage | 17600m·16800Mi / 10 / 111Gi | 24·24Gi / 40 / **200Gi** | storage 는 150Gi→200Gi 로 1회 상향(현재 111Gi = 74% 라 여유 부족) |
| dev `ticketing` requests | 1750m / 3392Mi | 3 / 6Gi | HPA max 2 |
| dev `data` requests / storage | 1010m / 2464Mi / 22Gi | 2 / 5Gi / 60Gi | — |

- `LimitRange`: 컨테이너 `default` 500m/512Mi, `defaultRequest` 50m/64Mi, `max` 2 CPU/4Gi — 명시 안 한 오퍼레이터 Job 이 Quota 에 거부되는 것을 막는 안전망(현재 모든 파드는 requests/limits 를 명시해 영향 없음).
- RBAC: 네임스페이스마다 `*-viewer`(pods/svc/deploy/HPA/CNP 읽기, **secrets·exec·port-forward 없음**)와 `*-deployer`(앱 리소스 CRUD, **secrets·RBAC 리소스 없음**). 바인딩은 그룹 `devops:<ns>-viewers|deployers` 로만 — 실제 사용자 매핑은 만들지 않았다.
- 기존 NS 는 `data` source 로 참조만 한다(`destroy` 가 NS 를 지우지 않음). state(`terraform.tfstate`)·`.terraform/` 은 `secops/.gitignore` 로 제외, 잠금 파일은 커밋(provider `kubernetes 2.38.0`).

### 5.2 Gatekeeper — admission 거부 원문 (prod, `ticketing`)

```text
$ kubectl apply -f secops/policies/tests/01-violate-latest-tag.yaml
Error from server (Forbidden): … admission webhook "validation.gatekeeper.sh" denied the request:
[ticketing-disallow-latest-tag] container <latest-tag> image <registry.k8s.io/pause:latest> uses the :latest tag, which is forbidden. Pin an explicit version tag or digest.
[ticketing-disallow-latest-tag] container <no-tag> image <registry.k8s.io/pause> has no tag (implicit :latest). Pin an explicit version tag or digest.

$ kubectl apply -f secops/policies/tests/02-violate-missing-labels.yaml
Error from server (Forbidden): … denied the request:
[ticketing-required-labels] Pod <gk-test-labels> is missing required label <app.kubernetes.io/component>
[ticketing-required-labels] Pod <gk-test-labels> is missing required label <app.kubernetes.io/name>
[ticketing-required-labels] Pod <gk-test-labels> label <app.kubernetes.io/part-of=other-project> does not match required value regex <^ticketing$>

$ kubectl apply -f secops/policies/tests/03b-violate-deployment-privileged.yaml
Error from server (Forbidden): … denied the request:
[ticketing-disallow-privileged] container <pause> is privileged (securityContext.privileged=true), which is forbidden

$ kubectl apply -f secops/policies/tests/10-compliant.yaml
pod/gk-test-ok created          # 정상 매니페스트 통과 (Running 확인 후 삭제)
```

| 제약 | 대상 NS | 동작 | 위반(audit) |
|---|---|---|---|
| `*-disallow-latest-tag` | ticketing / data | deny / dryrun | 0 / 0 |
| `*-required-labels` | ticketing / data | deny / dryrun | **0** / **12** |
| `*-disallow-privileged` | ticketing / data | deny / dryrun | 0 / 0 |

- `data` 12건은 전부 Kafka(`kafka-main-dual-0..2`, `kafka-main-entity-operator` 의 Pod·ReplicaSet·Deployment)의 `part-of=strimzi-kafka-main` 불일치 + `component` 누락 — [TS-016](../docs/troubleshooting/README.md#ts-016--strimzi-가-appkubernetesiopart-of-를-덮어쓰지-못하게-함-gate-1-m3-후속) 과 일치. **dryrun 인 `data` NS 에 위반 Pod 를 직접 apply 하면 거부되지 않고 audit 에 잡히는 것**도 확인했다(`gatekeeper-audit.log`).
- **Pod 로 낸 privileged 는 PSA(baseline)가 먼저 거부**한다(`03-violate-privileged.yaml`) → Gatekeeper 증명은 Deployment 로(`03b`).
- 웹훅은 `failurePolicy: Ignore`(fail-open): Gatekeeper 장애 시 정책이 우회되는 대신 클러스터 전체 파드 생성이 막히지 않는다. **트레이드오프로 선택**, Phase 5 장애 주입에서 영향 확인 필요.
- "dev 먼저" 는 dev 에 Gatekeeper 가 없어(계약상 prod 전용) 대신 **dryrun → 위반 0 확인 → deny** 순서를 썼다(이 과정에서 [TS-023](../docs/troubleshooting/README.md#ts-023--gatekeeper-라벨-제약이-템플릿-없는-rollout-을-오탐) 오탐을 사전에 잡음).

### 5.3 CiliumNetworkPolicy — 허용/차단/Hubble (`netpol-verify.sh`)

검증은 서비스와 **같은 라벨**(→ 같은 정책)을 가진 임시 파드를 쓰되 Readiness 를 영원히 실패시켜 Service 엔드포인트에 들어가지 않게 했다. 종료 시 파드는 삭제된다(잔여 0 확인).

| 구분 | 경로 | 결과 (dev = prod) |
|---|---|---|
| 허용 | catalog→kube-dns 조회, →Redis 26379, →PG ro/rw 5432 | 열림 |
| 허용 | edge→catalog `GET /api/catalog/events` | 200 |
| 차단(Egress) | catalog→**`1.1.1.1:443`** | 차단 — Hubble `… <> 1.1.1.1:443 (world) Policy denied DROPPED` |
| 차단(Egress) | catalog→`order-payment-service:8080` 직접 호출 | 차단 — Hubble `… <> ticketing/order-payment-service-…:8080 … DROPPED` |
| 차단(Egress) | catalog→Kafka 9092, catalog→edge(역방향), edge→inventory, edge→PG | 차단 (각각 DROPPED) |
| 차단(Egress) | 허용 정책 없는 파드→kube-dns / 외부 | 차단 — `…<> kube-system/coredns-…:53 Policy denied DROPPED (UDP)` |
| 차단(Ingress) | `default` NS 파드→catalog `:8080`, `:8081` | 차단 — `default/np-outside … <> ticketing/catalog-search-service-…:8080 policy-verdict:none INGRESS DENIED` |
| **L7** | edge→catalog `POST` | **HTTP 403** — Hubble `… http-request DROPPED (HTTP/1.1 POST http://catalog-search-service:8080/api/catalog/events)` |

```text
Dec  4 04:17:42.973: ticketing/np-catalog:41129 (ID:147098) <> 1.1.1.1:443 (world) policy-verdict:none EGRESS DENIED (TCP Flags: SYN)
Dec  4 04:17:42.973: ticketing/np-catalog:41129 (ID:147098) <> 1.1.1.1:443 (world) Policy denied DROPPED (TCP Flags: SYN)
```

- `rc≠0` 만으로는 "정책이 막았다" 가 증명되지 않으므로 **같은 실행 안에서 Hubble DROPPED 를 함께 출력**한다([TS-025](../docs/troubleshooting/README.md#ts-025--netpol-verifysh-의-검증-결함-3건)). hubble CLI 는 설치하지 않고 cilium-agent 파드 안의 `hubble observe --server <hubble-relay>:80` 을 썼다.
- 적용 순서: dev(서비스 정책 → `default-deny-all`) → smoke → prod 동일. prod 에서 **분석 Job 파드를 막아버린 사건**은 [TS-021](../docs/troubleshooting/README.md#ts-021--default-deny-가-같은-ns-의-분석-job-파드를-막음)(정책 `20-argo-rollouts-analysis.yaml` 로 해결).
- 전/후 비교: 정책 적용 전·후 smoke 모두 38 PASS. 정책으로 깨진 서비스 경로는 prod 분석 Job 외에 없었다.

### 5.4 Trivy Operator — `VulnerabilityReport` 집계 (`ticketing`, 2026-12-04)

| 이미지 | CRITICAL | HIGH | dev | prod | 비고 |
|---|---|---|---|---|---|
| `ticketing/{queue,catalog-search,inventory-lock,order-payment,settlement-ledger,notification-audit-worker}` `:0.1.3` | 2 | 0 | ✔ | ✔ | Spring Framework 6.2.19 (`CVE-2026-47884`, `-47890`) = TS-007 |
| `ticketing/edge-gateway:0.1.3` | 2 | 0 | ✔ | ✔ | `CVE-2026-47890`, `-47892` (spring-webflux) |
| `nginxinc/nginx-unprivileged:1.28.0-alpine` (edge 사이드카) | **3** | **33** | ✔ | ✔ | **Phase 2 로컬 스캔이 보지 않은 이미지** — [TS-027](../docs/troubleshooting/README.md#ts-027--trivy-operator-가-phase-2-가-보지-않은-이미지의-critical-을-찾음) |
| `curlimages/curl:8.11.1` (Argo 분석 Job) | **5** | **16** | — | ✔ | 〃 |

- **TS-027 후속 ([TS-091](../docs/troubleshooting/README.md#ts-091--ts-027-nginx-사이드카curl-분석-이미지-교체))**: nginx 사이드카 `1.28.0-alpine`(C3/H33) → 자체 빌드 `nginx-edge:1.31.7-alpine3.24-b1`(Trivy Operator 실측 **C0/H10**, dev 적용). curl `8.11.1`(C5/H16) → `8.23.0`(호스트 Trivy C0/H39, 매니페스트 수정만 — prod 미적용).
- 서비스 이미지 7종의 **이미지당 CRITICAL 2 / HIGH 0** 은 로컬 `trivy image`(Phase 2) 결과와 일치한다.
- 설치: 차트 `aqua/trivy-operator 0.38.1`(앱 0.36.1, 스캐너 `aquasec/trivy 0.76.1`), 스캔 대상 NS `ticketing` 한정, 스캔 Job 직렬(`scanJobsConcurrentLimit: 1`). `trivy.nonSslRegistries`/`insecureRegistries` 에 `192.168.67.28:30500` 을 지정해 HTTP 레지스트리를 읽는다(실제 `TRIVY_INSECURE`/`TRIVY_NON_SSL=true` 가 Job 환경에 주입된 것을 확인).
- 끈 기능(자원 절약, **미수행**): SBOM, ConfigAudit, RBAC/Infra 평가, ClusterCompliance. 켜 둔 것: 취약점 + 노출된 시크릿.
- DB 캐시 PVC 가 필요했던 이유 — [TS-022](../docs/troubleshooting/README.md#ts-022--trivy-스캔이-java-db-다운로드-때문에-타임아웃).

### 5.5 Vault — 발급·접속·폐기 (원문은 `vault-demo.log`)

| 단계 | 결과 |
|---|---|
| 제한 토큰(정책 `ticketing-db-ro`)으로 `vault read database/creds/ticketing-ro` | 발급: `lease_duration=3600s`, `renewable=true` (비밀번호는 로그에 안 남김) |
| 호스트→`https://192.168.67.28:30820`(자체 CA 검증) | `lookup-self` HTTP 200 / RO 토큰으로 `ticketing-rw` 발급 시도 **HTTP 403** |
| 발급된 RO 계정으로 dev PG 접속 | `SELECT … from event` 성공(3행), `INSERT` → `permission denied for table event` |
| `ticketing-rw` 권한 | `can_insert=t, can_select=t, can_truncate=f` |
| `vault lease revoke` 후 | `FATAL: password authentication failed for user "v-token-…"`, PG 롤 잔존 **0** |
| TTL 20s 임시 역할, 50초 대기 | 만료 전 접속 성공 → 만료 후 `password authentication failed`, 롤 잔존 0 |

멱등: `configure.sh` 2회차는 "연결 정보만 갱신, 비밀번호 유지"로 수렴(`vault-configure-run2-idempotent.log`).

### 5.6 Ansible

```mermaid
flowchart LR
    S["site.yml"] -->|--tags gatekeeper| G["gatekeeper.yml\nNS+LimitRange → helm → 템플릿 → CRD 대기 → 제약"]
    S -->|--tags trivy| T["trivy.yml\nNS+PVC → 캐시 시딩 → helm (dev·prod)"]
    S -->|--tags vault| V["vault.yml\nTLS → helm → NodePort → init/unseal → configure"]
```

- 모두 macOS 호스트 `connection: local` 에서 `helm`/`kubectl` 호출. 멱등 규칙: helm 은 "릴리스 상태·차트 버전·적용된 values 가 모두 같으면 아무것도 안 함"(`helm upgrade` 는 변경이 없어도 revision 을 만들므로 '항상 upgrade' 금지), kubectl 은 `apply` 출력의 `created|configured` 로 changed 판정. 상태 적용을 핸들러에 맡기지 않는다(TS-005 교훈).
- 실측: 수렴 상태 `site.yml` → `ok=39 changed=0 failed=0`. Gatekeeper `auditInterval` 60→90 변경 후 `--tags gatekeeper` → `changed=1`(helm upgrade), 재실행 `changed=0`, 원복 후 `changed=1`, 전체 재실행 `changed=0` (`ansible-gatekeeper-drift-test.log`).
- **한계**: 설치 경로를 "빈 클러스터에서 Ansible 만으로" 검증한 것은 아니다. 최초 설치는 각 스크립트/명령을 수동으로 순서대로 실행해 증빙을 남겼고, Ansible 은 그 결과 상태에 대해 멱등·드리프트 교정을 검증했다.

### 5.7 자원 (설치 후, `kubectl describe node` / `top`)

| 노드 | requests CPU | requests 메모리 | `top` CPU / 메모리 |
|---|---|---|---|
| prod-w1 / w2 / w3 | 58% / 52% / 55% | 62% / 60% / 63% | 3% / 3% / 7% · 33% / 35% / 33% |
| dev-w1 | **83%** | 72% | 5% · 50% |
| platform-w1 / w2 | 10% / 14% | 11% / 14% | 1% · 13% / 12% |

- 시작 전 대비: prod 워커 CPU 51~56%→52~58%, 메모리 58~60%→60~63%(Gatekeeper 3파드 256Mi×3·Trivy 오퍼레이터 포함, 병렬 작업의 Argo Rollouts 도 섞여 있어 이 작업만의 증가분은 아님). **모두 80% 미만.**
- **`dev-w1` 은 작업 시작 전부터 CPU requests 82% 로 80% 룰을 넘어 있었다**(Gate 2 이전 상태). 이 작업의 증가분은 Trivy 오퍼레이터 50m 뿐(→83%). 서비스 requests 를 줄이거나 dev 노드를 키우는 것은 범위 밖이라 하지 않았다.
- 보안 컴포넌트 실사용: Gatekeeper audit 64m/83Mi, controller 5m/~71Mi ×2, Trivy operator 1~2m/30Mi, Vault 10m/33Mi.

## 6. 실행 방법

```bash
# Terraform
terraform -chdir=secops/terraform init && terraform -chdir=secops/terraform plan && terraform -chdir=secops/terraform apply
# Ansible (macOS 호스트, 로컬)
cd secops/ansible && ansible-playbook playbooks/site.yml --tags gatekeeper   # | trivy | vault | (태그 없음=전부)
# 실증
secops/policies/tests/netpol-verify.sh dev|prod
secops/vault/scripts/demo.sh
```

Vault 재기동 후에는 sealed 상태가 된다 — `secops/vault/scripts/init-unseal.sh`(멱등)로 unseal.

## 7. 디렉토리

```
secops/
├── terraform/              kubernetes provider(dev,prod alias) + modules/ns-guardrails (Quota/LimitRange/Role/RoleBinding)
├── ansible/                playbooks/{gatekeeper,trivy,vault,site}.yml, tasks/helm_{repo,release}.yml (멱등 helm)
├── policies/
│   ├── gatekeeper/         namespace.yaml, values.yaml, templates/(3), constraints/(ticketing-enforce, data-dryrun)
│   ├── cilium/             00-default-deny-all, 11~17 서비스별, 20 argo 분석 Job
│   └── tests/              01~03b·04 위반 매니페스트, 10 정상, netpol-verify.sh
├── trivy/                  values.yaml, namespace.yaml, cache-pvc.yaml, seed-cache.sh
└── vault/                  values.yaml, nodeport.yaml, dev-pg-nodeport.yaml, scripts/{gen-tls,init-unseal,configure,demo}.sh, .state/(gitignore)
```

## 8. 미수행 범위와 이유

| 항목 | 상태 | 이유 |
|---|---|---|
| Istio `PeerAuthentication STRICT` | **미수행** | 기반 스택에 Istio 가 설치돼 있지 않다(CONTRACTS.md §2). 사이드카 도입은 파드마다 메모리·CPU 를 추가하는데 prod 워커 requests 가 이미 메모리 60%대라 여유가 작다(오버헤드 수치는 **미측정**). Actuator 프로브/PG 연결과의 STRICT 충돌 사전 검증도 설치 전에는 불가. 대신 L4/L7 격리는 Cilium 으로 수행 |
| Keycloak OIDC / Realm | **미수행** | 기반 스택 없음 + 서비스에 OIDC 검증 코드가 없다(edge 는 HMAC 입장 토큰만 검증) → 앱 변경이 필요한 개발 단계 항목. IdP 메모리(≈1GB 급, 추정)도 부담 |
| 서비스 파드의 Vault 동적 시크릿 사용(Agent Sidecar Injector) | **미수행 — 다음 단계** | 앱이 `/vault/secrets/*` 파일에서 DB 자격증명을 읽도록 바꿔야 하고(현재는 K8s Secret `pg-*-app`), Vault 의 Kubernetes auth(platform 의 Vault 가 dev/prod API 서버의 TokenReview 를 호출해야 하므로 크로스 클러스터 설계 필요) 가 선행이다. `injector.enabled=false` 로 설치 |
| inventory/orders/ledger/audit DB 의 동적 자격증명 | 미수행 | 현재 `catalog` DB 한 개만 연결(§4) |
| `data` NS CiliumNetworkPolicy | **수행(dev·prod)** | §4-1. 남은 한계: Strimzi 가 만든 K8s NetworkPolicy 와 합집합(9092/9093 은 전 소스 허용 — Strimzi 기본), 페일오버 실험은 아직 안 함 |
| OpenSSL 자체 CA 의 인증서 자동 갱신 | 부분 | Vault 리스너용 발급만(`gen-tls.sh`, 만료 30일 이내면 재발급 — 주기 실행은 미구성) |
| Gatekeeper `dev`, staging | 미수행 | 계약상 prod 전용 |

## 9. 계약·PROGRESS 에 반영할 제안 (이 작업이 수정하지 않음)

- `CONTRACTS.md` §4: Vault 는 TLS(자체 CA, 호스트 검증용 `secops/vault/.state/tls/ca.crt` 는 git 밖) — 접속 시 `https://192.168.67.28:30820`. dev PG 의 크로스 클러스터 접점 **NodePort 30532**(`data/pg-main-vault-nodeport`)을 §4 표에 추가 검토.
- `CONTRACTS.md` §5: "필수 라벨 `part-of: ticketing`" 은 Gatekeeper 에서 정규식 `^ticketing$` 로 강제된다 — Kafka 는 `data` NS dryrun 으로 면제(TS-016).
- 분석 Job 라벨 `app.kubernetes.io/name: catalog-canary-probe` 는 CNP 계약이 되었다(변경 시 `secops/policies/cilium/20-*.yaml`·`13-*.yaml` 동기화).
- Phase 2 Gate 의 Trivy 기준은 이미지 7종 외에 **nginx 사이드카·curl 분석 이미지**도 대상이 되어야 한다(TS-027).
