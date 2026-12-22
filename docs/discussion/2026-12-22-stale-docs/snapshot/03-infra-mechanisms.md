> ⚠️ **폐기된 스냅샷 (2026-12-04 체크아웃 기준).** 이 문서는 현재 `main` 과 맞지 않는다. 기록 보존용이며 사실 근거로 쓰지 않는다. 경위: [`../README.md`](../README.md)

# 03. 인프라 동작 메커니즘

> **먼저 알아둘 것**: 이 저장소의 VM, 클러스터, 컨테이너는 아직 한 번도 기동되지 않았습니다(`PROGRESS.md:12-14`). 아래의 "동작"은 모두 **스크립트와 매니페스트를 읽고 정리한 설계상의 동작**입니다. 크기와 용량 수치는 전부 **계획값(미실측)**입니다. 확인한 문제점은 [6장](#6-파일과-계약의-차이-확인한-약점)에 모았습니다.

---

## 1. 실행 경계와 클러스터 토폴로지

명령은 macOS 호스트에서 실행하고, VM 안에는 containerd, kubelet, Cilium, Pod만 둡니다. SSH는 Ansible과 디버깅에만 씁니다(`infra/cluster/README.md:7-8`).

```mermaid
flowchart TB
    subgraph HOST["macOS 호스트 (M4 Max 128GB)"]
        CLI["tart / ansible / helm / kubectl"]
        ST[".state/ : ssh 키, ips.env, logs"]
        KC["kubeconfig/*.yaml"]
    end
    subgraph NAT["Tart NAT 192.168.64.0/24"]
        P["platform (id 1)<br/>cp 1 + worker 2<br/>MinIO"]
        D["dev (id 2)<br/>cp 1 + worker 1"]
        PR["prod (id 4)<br/>cp 1 + worker 3"]
        S["staging (id 3, full 전용)<br/>cp 1 + worker 1"]
    end
    CLI -->|"tart, SSH"| NAT
    CLI --> ST
    CLI -->|":6443"| KC --> NAT
    PR -->|"백업 S3 :9000"| P
```

### 1.1 크기 (계획값, 미실측)

출처는 `infra/cluster/clusters.conf:4-14`입니다.

| 클러스터 | control plane | worker | RAM 합 | profile |
|---|---|---|---|---|
| platform | 2 vCPU / 3G / 40G | 2 × (4 vCPU / 8G / 80G) | 19G | core |
| dev | 2 vCPU / 3G / 40G | 1 × (4 vCPU / 10G / 60G) | 13G | core |
| prod | 2 vCPU / 3G / 40G | 3 × (6 vCPU / 12G / 80G) | 39G | core |
| staging | 2 vCPU / 3G / 40G | 1 × (4 vCPU / 6G / 60G) | 9G | full |

- `core`는 VM 9대, 36 vCPU, 71G입니다. `full`은 staging을 더해 11대, 42 vCPU, 80G입니다(`infra/cluster/README.md:66-67`).
- 사전 점검은 `VM RAM 합 + 24GB(호스트 예비) > 물리 RAM`이면 중단합니다(`infra/cluster/scripts/00-preflight.sh:27-40`, `lib.sh:19`). 디스크 여유는 출력만 하고 막지 않습니다(`00-preflight.sh:33-36`).

### 1.2 네트워크

출처는 `infra/cluster/networks.conf:3-6`입니다.

| 클러스터 | Pod CIDR | Service CIDR | LoadBalancer IP 풀 |
|---|---|---|---|
| platform | 10.10.0.0/16 | 10.110.0.0/16 | 192.168.64.200-209 |
| dev | 10.20.0.0/16 | 10.120.0.0/16 | 192.168.64.210-219 |
| staging | 10.30.0.0/16 | 10.130.0.0/16 | 192.168.64.220-229 |
| prod | 10.40.0.0/16 | 10.140.0.0/16 | 192.168.64.230-249 |

---

## 2. 부트스트랩 파이프라인

`scripts/up.sh [core|full]`이 00부터 05까지 실행하고 `status.sh`로 끝냅니다(`infra/cluster/scripts/up.sh:9-15`).

```mermaid
flowchart LR
    A["00 preflight<br/>OS, CLI, RAM"] --> B["01 vms-up<br/>clone, set, run"]
    B --> C["02 ssh-bootstrap<br/>키, IP, inventory"]
    C --> D["03 k8s-bootstrap<br/>Ansible, kubeconfig"]
    D --> E["04 cilium<br/>CNI, LB, L2"]
    E --> F["05 addons<br/>local-path, metrics"]
```

### 2.1 스크립트별 동작

| 스크립트 | 하는 일 | 다시 실행하면 |
|---|---|---|
| `00-preflight.sh` | Darwin arm64, CLI, RAM 예산 확인 (`:10-40`) | 읽기 전용 |
| `01-vms-up.sh` | VM이 없으면 `tart clone`, 정지 상태면 CPU와 메모리 설정(디스크는 늘리기만), headless 실행, IP를 최대 180초 대기 (`:16-37`) | 실행 중인 VM의 크기는 바꾸지 않음 |
| `02-ssh-bootstrap.sh` | 전용 ed25519 키 생성, `expect` + `ssh-copy-id`로 설치(최대 10회), IP 기록, `hosts.ini` 생성 (`:26-116`) | 키 로그인이 되면 설치 생략 (`:59-60`) |
| `03-k8s-bootstrap.sh` | IP 드리프트 확인, `ansible-playbook --limit <cluster>`, `admin.conf`를 회수해 context 이름 변경 (`:13-34`) | kubeadm init/join은 조건부 생략 |
| `04-cilium.sh` | `helm upgrade --install`, CRD 대기, IP 풀과 L2 정책 적용, 노드 Ready 대기 (`:21-43`) | upgrade와 apply라 수렴 |
| `05-addons.sh` | local-path를 기본 StorageClass로, metrics-server 설치, kubelet serving CSR 승인 (`:50-63`) | apply와 patch라 수렴 |

보조 스크립트는 `status.sh`(VM 상태와 IP 드리프트), `stop.sh`(worker 먼저 정지, `:12-20`), `destroy.sh --yes`(VM 삭제, `:18-22`)입니다.

### 2.2 Ansible 역할

순서는 `infra/cluster/ansible/site.yml:3-21`입니다.

```mermaid
flowchart LR
    subgraph ALL["모든 노드"]
        C["common"] --> CT["containerd"] --> KP["kube_packages"]
    end
    KP --> CP["control_plane<br/>kubeadm init"]
    CP --> W["worker<br/>kubeadm join"]
```

| 역할 | 내용 |
|---|---|
| `common` | hostname, 기본 패키지, swap 끄기, `overlay`/`br_netfilter`, sysctl, chrony, SSH 비밀번호 로그인 차단 (`roles/common/tasks/main.yml:7-86`) |
| `containerd` | `SystemdCgroup = true`, pause 이미지 고정 후 핸들러를 즉시 flush (`roles/containerd/tasks/main.yml:8-22`, `templates/config.toml.j2:4-11`) |
| `kube_packages` | v1.35 apt 저장소, `1.35.11-1.1` 고정 설치와 hold (`roles/kube_packages/tasks/main.yml:8-39`, `group_vars/all.yml:5-7`) |
| `control_plane` | kubeadm 설정 렌더링, `admin.conf`가 없을 때만 init, `/livez` 대기 (`roles/control_plane/tasks/main.yml:2-28`) |
| `worker` | `kubelet.conf`가 없을 때만 token 생성과 join (`roles/worker/tasks/main.yml:2-31`) |

### 2.3 kubeadm init과 join

```mermaid
sequenceDiagram
    participant A as Ansible(호스트)
    participant CP as control plane
    participant W as worker
    A->>CP: kubeadm-config.yaml 렌더링
    A->>CP: kubeadm init (admin.conf 없을 때)
    A->>CP: kubeadm token create --ttl 30m
    CP-->>A: token, CA cert hash
    A->>W: JoinConfiguration (mode 0600)
    A->>W: kubeadm join
    A->>W: join 설정 파일 삭제
```

- kube-proxy 단계는 건너뜁니다(`templates/kubeadm-config.yaml.j2:14-15`).
- `controlPlaneEndpoint`, 인증서 SAN, `node-ip`가 VM의 현재 IP에 묶입니다(`:10-12`, `:21`, `:26-32`).
- `serverTLSBootstrap: true`라서 kubelet serving 인증서는 CSR 승인이 필요합니다(`:37-39`). 05 스크립트가 `system:node:*`가 요청한 Pending CSR을 승인합니다(`05-addons.sh:22-41`).
- control plane은 클러스터마다 1대입니다(`clusters.conf:4-14`).

### 2.4 멱등성과 에러 처리

- 진입 스크립트는 `set -euo pipefail`을 쓰고, `lib.sh`의 `die`/`warn`이 stderr로 알립니다(`lib.sh:24-33`). 파일 머리에 "stderr를 숨기지 않는다"고 적혀 있고 macOS bash 3.2와 호환되게 작성했습니다(`lib.sh:2-3`).
- IP는 `.state/ips.env`에 임시 파일 + `mv`로 기록합니다(`lib.sh:102-107`).
- **IP 드리프트**: 기록한 IP와 현재 IP가 다르면 03과 04가 중단합니다(`lib.sh:126-141`, `03-k8s-bootstrap.sh:15`). 02는 kubeconfig가 있으면 `--accept-drift` 없이는 중단합니다(`02-ssh-bootstrap.sh:52-57`).
- 한계: `kubeadm init`이 중간에 실패했는데 `admin.conf`가 이미 있으면 재실행 때 건너뜁니다. 해당 VM에서 `kubeadm reset`이 필요합니다(`infra/cluster/README.md:133`).

### 2.5 Cilium: kube-proxy 대체, Hubble, LB-IPAM, L2

```mermaid
flowchart LR
    C["호스트 클라이언트"] -->|"1. ARP: LB IP는 누구?"| N["worker 1대<br/>(L2 announce)"]
    N -->|"2. eBPF 서비스 처리"| POD["대상 Pod"]
    POOL["CiliumLoadBalancerIPPool"] -.->|"IP 할당"| SVC["Service type LoadBalancer"]
    POL["CiliumL2AnnouncementPolicy"] -.->|"어느 노드/NIC가 응답"| N
    AG["Cilium agent"] -.-> HUB["Hubble relay/UI"]
```

| 기능 | 설정 |
|---|---|
| kube-proxy 대체 | `kubeProxyReplacement: true`, API 주소는 `--set k8sServiceHost=<cp ip>` (`helm-values/cilium-common.yaml:3`, `04-cilium.sh:26-27`) |
| Pod 네트워크 | VXLAN 터널, cluster-pool IPAM, 노드당 /24 (`cilium-common.yaml:4-10`) |
| 클러스터 식별 | `cluster.name`/`cluster.id` 지정 (`04-cilium.sh:24-25`). ClusterMesh 연결 설정은 없음 |
| Hubble | relay, UI, `dns/drop/tcp/flow/icmp/http` 메트릭 (`cilium-common.yaml:19-40`) |
| LB-IPAM | 클러스터별 풀을 템플릿 치환해 적용 (`manifests/lb-ippool.yaml.tpl:3-10`, `04-cilium.sh:35-39`) |
| L2 announcement | control plane이 아닌 노드가 `enp/ens/eth` NIC에서 응답 (`manifests/l2-announcement-policy.yaml:8-15`) |

---

## 3. 데이터 계층 HA

배포 순서는 platform(MinIO) 다음에 dev/staging/prod입니다. 각 환경은 오퍼레이터, 시크릿, `apply -k`, 대기의 4단계입니다(`infra/data-ha/scripts/deploy.sh:13-41`).

```mermaid
flowchart LR
    O["operators/install.sh<br/>CNPG, Strimzi<br/>(prod: cert-manager, barman)"] --> S["create-secrets.sh"] --> K["kubectl apply -k<br/>overlays/env"] --> W["wait Ready"] --> V["verify.sh"]
```

### 3.1 환경별 차이

| 항목 | dev (base) | staging | prod |
|---|---|---|---|
| PostgreSQL 인스턴스 | 2 | 2 | 3 |
| 복제 | 비동기 | 비동기 | 동기 `any 1` |
| Redis + Sentinel | 3 Pod | 3 Pod | 3 Pod, anti-affinity 필수 |
| Redis `maxmemory` | 96mb | 48mb | 400mb |
| Kafka broker | 1 | 1 | 3 |
| 토픽 partitions/RF (main) | 3/1 | 3/1 | 12/3 |
| 백업 | 없음 | 없음 | 설계상 있음(현재 결함, 3.2) |

근거: `base/cnpg/cluster.yaml:13`, `overlays/prod/patch-cnpg.yaml:6,28-32`, `base/redis/kustomization.yaml:17-19`, `overlays/staging/kustomization.yaml:10-14`, `overlays/prod/kustomization.yaml:12-73`, `base/kafka/nodepool.yaml:10` (경로는 `infra/data-ha/` 기준).

### 3.2 CloudNativePG

```mermaid
flowchart LR
    APP["서비스"] -->|"pg-main-rw"| P[("primary")]
    APP -->|"pg-main-ro (읽기)"| S1[("standby 1")]
    APP -->|"pg-main-ro"| S2[("standby 2")]
    P -->|"streaming, sync any 1"| S1
    P -->|"streaming"| S2
    OP["CNPG operator"] -. "primary 장애 시 standby 승격,<br/>rw 대상 전환" .-> P
```

- 앱 롤 5개는 `managed.roles`, DB 5개는 `Database` CR로 선언합니다. 비밀번호는 `pg-*-app` Secret에서 읽고 롤당 `connectionLimit: 40`입니다(`base/cnpg/cluster.yaml:58-99`, `base/cnpg/databases.yaml:3-81`).
- `enableSuperuserAccess: false`, 업데이트는 switchover 방식입니다(`cluster.yaml:16-19`).
- prod 동기 복제는 `dataDurability: required`, `failoverQuorum: true`입니다. standby 2대가 모두 없으면 **쓰기가 멈춥니다**. 의도한 선택입니다(`overlays/prod/patch-cnpg.yaml:27-32`).
- prod anti-affinity는 `required`, dev/staging은 `preferred`입니다(`cluster.yaml:52-55`, `patch-cnpg.yaml:33-36`).

**백업 경로(prod)**: Barman Cloud Plugin이 WAL과 매일 02:00 UTC 베이스 백업을 MinIO로 보내고 14일 보존하는 설계입니다(`patch-cnpg.yaml:38-42`, `scheduled-backup.yaml:9-16`, `backup-objectstore.yaml:10-20`).

```mermaid
flowchart LR
    C["Cluster pg-main<br/>ns: data"] -->|"barmanObjectName: minio-store"| X["ObjectStore / ScheduledBackup<br/>ns: 지정 없음"]
    X -.->|"렌더링 결과대로 apply하면<br/>현재 context의 기본 ns"| BAD["data에서 찾지 못함"]
    X --> M[("MinIO<br/>192.168.64.200:9000")]
```

> **결함**: `overlays/prod`의 `ObjectStore`와 `ScheduledBackup`에는 `namespace`가 없습니다. `namespace: data`는 `base/kustomization.yaml:3`에만 있어 overlay에서 추가한 리소스에 적용되지 않습니다(`overlays/prod/kustomization.yaml:4-7`). `kubectl kustomize infra/data-ha/overlays/prod` 출력에서 두 리소스의 namespace가 비어 있는 것을 확인했습니다. 이대로면 prod 백업과 WAL 아카이빙이 동작하지 않을 것으로 판단합니다(클러스터 미검증).

MinIO는 platform의 단일 replica이며 `local-path` 20Gi를 씁니다(`minio/statefulset.yaml:12,95-103`). 전용 사용자 `cnpg-backup`은 `cnpg-backups` 버킷 권한만 가집니다(`minio/bucket-job.yaml:36-48`).

### 3.3 Redis Sentinel

직접 작성한 StatefulSet입니다. Pod 하나에 `redis`와 `sentinel` 컨테이너가 있습니다(`base/redis/statefulset.yaml:89-174`).

**누가 master인지 정하는 규칙** (`base/redis/scripts/lib.sh:38-71`)

```mermaid
flowchart TD
    A["initContainer 또는 redis 시작"] --> B{"다른 Pod의 sentinel이<br/>master를 알려주는가"}
    B -->|"예, 그 master가 나"| M["master로 기동"]
    B -->|"예, 다른 노드"| C{"role:master 응답?"}
    C -->|"예"| R["replica로 추종"]
    C -->|"아니오"| W["3초 후 재시도, 최대 20회"]
    W --> C
    W -->|"20회 초과"| F["실패, 컨테이너 재시작"]
    B -->|"아무도 응답 없음"| D{"ordinal 0?"}
    D -->|"예"| M
    D -->|"아니오"| R0["redis-0 추종"]
```

- `init.sh`가 매번 `redis.conf`와 `sentinel.conf`를 메모리 emptyDir에 만듭니다(`scripts/init.sh:8-45`, `statefulset.yaml:180-183`).
- `start-redis.sh`는 컨테이너가 재시작할 때마다 다시 판정합니다. 복귀한 옛 master가 replica로 붙게 하려는 것입니다(`start-redis.sh:8-14`).
- AOF `everysec`, `noeviction`입니다(`init.sh:16-22`). 메모리가 차면 쓰기가 거절됩니다.

**Failover**

```mermaid
sequenceDiagram
    participant S as Sentinel 3대
    participant M as master
    participant R as replica
    participant C as 클라이언트
    M--xS: 5초 무응답 (down-after)
    S->>S: SDOWN, quorum 2로 ODOWN
    S->>R: 새 master 승격
    C->>S: master 주소 조회
    S-->>C: 새 master FQDN
    Note over M: 재기동 시 위 규칙에 따라 replica
```

설정값은 `quorum 2`, `down-after 5000ms`, `failover-timeout 30000ms`, `parallel-syncs 1`입니다(`init.sh:39-43`).

**프로브, preStop, PDB**

| 항목 | 내용 |
|---|---|
| redis 프로브 | `PING`이 `PONG`인지. startup은 5초 × 60회 (`statefulset.yaml:106-123`, `probe-redis.sh:3`) |
| sentinel 프로브 | 26379 `PING` (`statefulset.yaml:146-162`) |
| preStop | 자신이 master면 로컬 sentinel에 `failover` 요청 후 최대 15초 대기 (`prestop.sh:4-15`), 유예 40초 (`statefulset.yaml:25`) |
| PDB | `minAvailable: 2` (`pdb.yaml:8`) |

> **주의(정적 분석, 미검증)**: preStop은 `redis` 컨테이너에만 있습니다(`statefulset.yaml:102-105`). Kubernetes는 Pod 종료 때 컨테이너들을 함께 종료하므로, preStop이 없는 `sentinel`은 곧바로 SIGTERM을 받습니다. 로컬 sentinel로 보내는 `failover` 요청(`prestop.sh:7`)이 실패할 수 있습니다.

### 3.4 Kafka KRaft (Strimzi)

```mermaid
flowchart LR
    KT["KafkaTopic CR 13개"] --> TO["Topic Operator"] --> K
    subgraph K["kafka-main (NodePool dual: controller + broker)"]
        B0["dual-0"]
        B1["dual-1 (prod)"]
        B2["dual-2 (prod)"]
    end
    P["producer<br/>acks=all, idempotence"] --> K --> C["consumer group"]
    C -->|"실패"| RT["topic.retry"] -->|"재실패"| DL["topic.dlq"]
```

- Kafka 4.3.2, listener `plain:9092`와 `tls:9093`, 자동 토픽 생성 꺼짐입니다(`base/kafka/kafka.yaml:12-31`).
- prod는 `default.replication.factor 3`, `min.insync.replicas 2`, `unclean.leader.election.enable false`입니다(`overlays/prod/patch-kafka.yaml:33-39`). producer 쪽 `acks: all`, idempotence는 `services/common/src/main/resources/platform-common.yml:15-19`에 있습니다.
- dev/staging은 broker 1대, RF 1, min.insync 1이라 **broker HA가 없습니다**(`kafka.yaml:25-29`).
- 토픽은 main 5개, retry 3개, dlq 5개로 **13개**입니다(`base/kafka/topics.yaml:4-197`). 보존 기간은 main 7일, retry 3일, dlq 30일입니다. prod는 retry/dlq를 3/3으로 패치합니다(`overlays/prod/kustomization.yaml:54-73`).

### 3.5 시크릿 생성

```mermaid
flowchart LR
    G["create-secrets.sh"] --> E{"Secret 있음?"}
    E -->|"예"| KEEP["기존 값 유지"]
    E -->|"아니오"| NEW["openssl rand -hex"]
    KEEP --> AP["kubectl apply -f - (stdin)"]
    NEW --> AP
    AP --> D["ns data"]
    AP --> T["ns ticketing"]
    PF["platform: minio-backup-user"] -->|"prod만 복사"| D
```

- 멱등이며 값을 argv, 파일, 로그에 남기지 않고 stdin으로 넘깁니다(`scripts/create-secrets.sh:22-47,64-95`).
- client-side `kubectl apply`는 적용한 내용을 `last-applied-configuration` annotation에 남깁니다. `stringData`의 평문이 annotation에 남을 수 있습니다(`create-secrets.sh:37-45`).

---

## 4. 워크로드 계층

`infra/k8s/base`에 서비스 7개가 있고, 서비스마다 ServiceAccount, Deployment, Service, HPA, PDB를 둡니다(`infra/k8s/base/kustomization.yaml:4-12`).

### 4.1 공통 기본값

| 항목 | 값 (예: `infra/k8s/base/queue-service/deployment.yaml`) |
|---|---|
| 롤링 업데이트 | `maxSurge 1`, `maxUnavailable 0` (`:12-14`) |
| Pod 보안 | non-root 10001, seccomp `RuntimeDefault`, SA 토큰 마운트 안 함 (`:27-35`) |
| 컨테이너 보안 | 권한 상승 금지, read-only rootfs, `drop: [ALL]` (`:98-107`) |
| 쓰기 영역 | `/tmp` emptyDir 256Mi (`:108-112`) |
| 프로브 | startup 5초 × 36회, liveness/readiness 10초 (`:80-94`) |
| 리소스 | 요청 250m/512Mi, 제한 1 CPU/1Gi (`:95-97`). ledger, notification은 200m/384Mi, 1 CPU/768Mi |
| 종료 유예 | 45초 (`:28`). 앱은 graceful shutdown 30초 (`platform-common.yml:4-9`) |

### 4.2 HPA, PDB, 분산 배치

```mermaid
flowchart LR
    MS["metrics-server"] -->|"CPU 사용률"| HPA["HPA 목표 70%"]
    HPA -->|"확장: 30초마다 최대 100%<br/>축소: 300초 안정화, 60초당 1개"| DEP["Deployment"]
    PDB["PDB minAvailable"] -.->|"drain 같은 자발적 중단 제한"| DEP
```

HPA는 CPU 지표 하나만 씁니다(`base/order-payment-service/hpa.yaml:10-25`).

| 항목 | base | dev | staging | prod |
|---|---|---|---|---|
| replicas | 2 | 1 | 2 | edge/queue/catalog/inventory/order 3, ledger/notification 2 |
| HPA min / max | 2 / 서비스별 | 1 / 2 | 2 / 서비스별 | replicas와 같은 min / 서비스별 |
| PDB minAvailable | 1 | 0 | 1 | 3 replica 서비스 2, 나머지 1 |
| topologySpread, anti-affinity | 없음 | 없음 | 없음 | hostname 기준, 둘 다 강제 아님 |

HPA max는 queue 10, catalog/inventory/order 8, edge 6, notification 4, ledger 3입니다(`infra/k8s/README.md:63`). overlay 근거: `overlays/dev/kustomization.yaml:9-44`, `overlays/staging/kustomization.yaml:9-35`, `overlays/prod/kustomization.yaml:9-199`.

prod 앱의 requests 합(매니페스트 계산값, 미실측)은 HPA min에서 4.85 CPU / 약 9.2Gi, max에서 12 CPU / 23Gi입니다. 여기에 데이터 계층 3.4 CPU / 9.0Gi(`infra/data-ha/README.md:130`)가 더해집니다. worker 3대의 명목 용량은 18 vCPU / 36G이고 시스템 Pod와 예약분은 빠져 있지 않습니다. max까지 확장하면 Pending이 날 수 있습니다.

### 4.3 이미지 태그

- base는 `registry.local:5000/ticketing/<서비스>:0.1.0`이고 overlay의 `images:`가 `0.1.0`으로 다시 고정합니다(`overlays/prod/kustomization.yaml:17-31`). digest 고정은 아닙니다.
- nginx는 `nginxinc/nginx-unprivileged:1.28.0-alpine`입니다(`base/edge-gateway/deployment.yaml:119`).
- **`registry.local:5000` 레지스트리를 만들거나 containerd에 등록하는 코드는 `infra/`에 없습니다.** containerd 설정에는 sandbox 이미지와 cgroup만 있습니다(`roles/containerd/templates/config.toml.j2:2-11`). 지금 상태로 배포하면 앱 이미지를 받지 못할 것입니다.

### 4.4 APM 에이전트 토글

```mermaid
flowchart LR
    B["base ConfigMap app-jvm<br/>JVM_AGENT_OPTS=-Dagents.enabled=false"] --> J["JAVA_TOOL_OPTIONS"]
    COMP["components/apm-agents<br/>(overlay에서 주석 해제)"] -->|"merge: -javaagent OTel + Scouter"| J
    COMP -->|"patch: OTEL_* 환경변수"| J
    J --> JVM["JVM"]
```

- 기본은 꺼짐이고 세 overlay 모두 component가 주석 상태입니다(`base/kustomization.yaml:14-18`, `overlays/prod/kustomization.yaml:6-8`).
- 켜면 OTLP는 `otel-collector.observability.svc:4317`, Scouter는 `scouter-server.observability.svc`로 보내고 Micrometer tracing은 끕니다(`components/apm-agents/kustomization.yaml:5-27`). 두 수신 서버의 매니페스트는 아직 없습니다(Phase 4).
- component는 `-Dscouter.config=/tmp/scouter.conf`를 지정하는데(`:9`), 이 파일을 만드는 설정은 component와 Dockerfile에서 찾지 못했습니다.

**JVM 옵션 우선순위 문제**: 이미지가 `JDK_JAVA_OPTIONS`에 `MaxRAMPercentage=75.0`을 넣고 있습니다(`services/edge-gateway/Dockerfile:57`, 다른 서비스도 같음). 이 값이 overlay의 `JAVA_TOOL_OPTIONS`보다 우선합니다. 작성 환경의 `java`에서 `JAVA_TOOL_OPTIONS=70`, `JDK_JAVA_OPTIONS=75`를 함께 주면 최종값이 75였습니다. 따라서 dev의 `MaxRAMPercentage=70`(`overlays/dev/kustomization.yaml:36`)은 적용되지 않을 것입니다.

### 4.5 edge-gateway: Nginx + SCG 사이드카

```mermaid
flowchart LR
    C(["클라이언트"]) --> LB["Service LoadBalancer<br/>8443, 8080"]
    subgraph POD["Pod edge-gateway"]
        N["nginx<br/>TLS 종료, IP당 100r/s"] -->|"127.0.0.1:8081"| G["Spring Cloud Gateway<br/>토큰 검증, Redis rate limit,<br/>circuit breaker"]
        N2["nginx :8082<br/>healthz, stub_status"]
    end
    LB --> N
    G --> SVC["queue / catalog / order / ledger"]
    MG["ClusterIP edge-gateway-mgmt<br/>9090, 8082"] -.-> POD
```

- Nginx는 `limit_req 100r/s, burst 200`, 초과 시 429입니다(`base/edge-gateway/nginx.conf:33-34,61`). TLS 1.2/1.3입니다(`:47-56`).
- SCG는 `POST /api/orders`에서 HMAC 입장 토큰을 검증합니다(`services/edge-gateway/src/main/java/com/devops/ticketing/gateway/AdmissionTokenFilter.java:55-86`). 라우트별 Redis rate limit과 circuit breaker는 `services/edge-gateway/src/main/resources/application.yml:19-83`에 있습니다.
- `upstream scg`에 `max_fails=3 fail_timeout=10s`를 선언했지만 `proxy_pass`는 `127.0.0.1:8081`을 직접 가리킵니다. 이 upstream 설정은 **쓰이지 않습니다**(`nginx.conf:36-39,74,98`).

**TLS 시크릿 스크립트** (`infra/k8s/scripts/create-edge-tls.sh`)

```mermaid
flowchart LR
    A{"edge-gateway-tls 존재?<br/>FORCE=1 아님"} -->|"예"| K["유지"]
    A -->|"아니오"| CA["임시 디렉터리에서<br/>자체 CA, 서버 인증서"] --> S["Secret 적용"] --> R["임시 파일 삭제 (CA 키 포함)"]
```

SAN에는 localhost, 127.0.0.1, 서비스 DNS 이름만 있고 LoadBalancer IP는 없습니다. `EXTRA_SANS`는 `DNS:` 접두사만 붙여 IP SAN을 추가할 수 없습니다(`:21-31`).

---

## 5. 검증한 것과 실행한 적 없는 것

| 대상 | 정적 검증 | 실제 실행 |
|---|---|---|
| `infra/cluster` | shellcheck, ansible syntax, helm template 통과 (`PROGRESS.md:12`) | VM, kubeadm, Cilium 모두 **안 함** |
| `infra/data-ha` | kustomize, kubeconform(CRD 스키마 포함) 통과 (`PROGRESS.md:13`) | 배포, `verify.sh`, failover, 백업 **안 함** |
| `infra/k8s` | 아래 재실행 참고. `PROGRESS.md`에는 별도 기록 없음 | 배포 **안 함** |
| `services` | Gradle 단위 테스트 35/35 (`PROGRESS.md:14`) | Testcontainers, docker build, trivy **안 함** |

이 문서를 쓰면서 Linux에서 다시 확인한 것은 다음과 같습니다.

- `kubectl kustomize`(Kustomize v5.5.0): data-ha dev/staging/prod, minio, k8s dev/staging/prod 렌더링 성공. 성공이 namespace 같은 의미 오류까지 보장하지는 않습니다(3.2).
- `shellcheck`: cluster, data-ha, k8s의 bash 스크립트 통과.

---

## 6. 파일과 계약의 차이, 확인한 약점

### 6.1 문서와 파일이 다른 곳

| 문서 | 실제 파일 |
|---|---|
| 기반 클러스터는 `IaC_apple_sillicon` 참조 (`DEVELOPMENT_PLAN.md:144-146`, 에이전트 지침의 `clusters.json`) | `infra/cluster`가 자체 완결이며 `clusters.conf`를 사용 (`infra/cluster/README.md:5`) |
| Nginx 1.24 (`DEVELOPMENT_PLAN.md:30`) | 1.28.0 (`base/edge-gateway/deployment.yaml:119`) |
| edge에서 Keycloak JWT 검증 (`DEVELOPMENT_PLAN.md:30`) | HMAC 입장 토큰 검증만 구현. Keycloak은 Phase 3 |
| 토픽 11개 (`infra/data-ha/README.md:110,165`) | 13개. `verify.sh`는 `order.created.dlq`, `inventory.released.dlq`를 확인하지 않음 (`scripts/verify.sh:134-138`) |
| `trust-forwarded-for`는 Nginx가 XFF를 덮어쓰기 때문에 안전 (`application.yml:98`) | k8s Nginx는 덧붙임 (`base/edge-gateway/nginx.conf:66,90`) |
| Nginx 설정 하나 | `services/edge-gateway/nginx/nginx.conf`(compose용)와 k8s용이 서로 다름. XFF 처리, stub_status 경로, body 크기 제한 등 |
| prod overlay replicas 3+ (에이전트 지침) | ledger, notification은 2 (`overlays/prod/kustomization.yaml:15-16`) |

### 6.2 운영, 신뢰성, 보안 약점

모두 코드를 읽고 찾은 것이며 런타임에서 재현하지 않았습니다.

| # | 심각도 | 약점 | 근거 |
|---|---|---|---|
| 1 | 높음 | prod `ObjectStore`, `ScheduledBackup`의 namespace 누락으로 백업 불가 예상 | `infra/data-ha/overlays/prod/kustomization.yaml:4-7` |
| 2 | 높음 | 클라이언트가 보낸 `X-Forwarded-For` 첫 값이 SCG rate limit 키가 됨. IP 기준 제한 우회 가능 | `base/edge-gateway/nginx.conf:66,90`, `GatewayConfig.java:24-26` |
| 3 | 높음 | DB 커넥션 풀이 롤 한도 40을 넘음. order 30×Pod 수, inventory 20×Pod 수. prod min replicas의 primary 쓰기 풀 최대 합은 209로 `max_connections 200`도 초과 | `services/*/src/main/resources/application.yml` hikari 설정, `base/cnpg/cluster.yaml:64`, `patch-cnpg.yaml:20` |
| 4 | 높음 | 이미지 레지스트리 구성 없음 | `roles/containerd/templates/config.toml.j2:2-11` |
| 5 | 높음 | Redis 복제는 비동기이고 `min-replicas-to-write`가 없음. failover나 분리 상황에서 재고 차감이 사라져 초과 판매가 날 수 있음. 전체 재시작 때 redis-0의 AOF가 오래됐으면 그 상태가 기준이 됨 | `base/redis/scripts/init.sh:11-29`, `infra/data-ha/README.md:118` |
| 6 | 중간 | NetworkPolicy가 없음. Sentinel 무인증, Kafka 평문 무인증이라 클러스터 안의 Pod가 접근 가능. MinIO는 HTTP | `init.sh:32-34`, `base/kafka/kafka.yaml:15-18`, `backup-objectstore.yaml:13` |
| 7 | 중간 | control plane 1대, 저장소는 노드 로컬 `local-path`. 노드나 디스크를 잃으면 해당 Pod는 다른 노드로 옮겨갈 수 없음 | `clusters.conf:4-14`, `base/cnpg/cluster.yaml:21-26` |
| 8 | 중간 | 이미지의 `JDK_JAVA_OPTIONS`가 overlay JVM 설정을 덮음 | `services/edge-gateway/Dockerfile:57` |
| 9 | 중간 | 앱 Pod에 preStop 지연이 없어 롤링 중 종료되는 Pod로 요청이 갈 수 있음 | `base/queue-service/deployment.yaml:28-112` |
| 10 | 중간 | Redis preStop failover가 sentinel 동시 종료와 경합 | `base/redis/statefulset.yaml:102-105` |
| 11 | 중간 | 평문 8080이 LoadBalancer에 노출되고 HTTPS 리다이렉트 없음. 인증서에 LB IP SAN 없음 | `base/edge-gateway/service.yaml:13-15`, `create-edge-tls.sh:27` |
| 12 | 중간 | 단일 부하 발생기는 IP 하나라서 Nginx Pod당 100r/s에 걸림. 5,000 RPS 목표 측정 전에 조정 필요. LB 경로에서 원본 IP가 보존되지 않으면 사용자들이 한 키를 공유할 수 있음(추정) | `base/edge-gateway/nginx.conf:33,61` |
| 13 | 낮음 | 쓰이지 않는 `upstream scg` | `nginx.conf:36-39` |
| 14 | 낮음 | 원격 매니페스트를 체크섬 없이 적용, CSR은 요청자 접두사만 보고 승인 | `05-addons.sh:18-19,25-31,51-59` |
| 15 | 낮음 | 이미지 기본 계정 `admin/admin`은 SSH 비밀번호 로그인만 차단되고 계정 비밀번호는 그대로. 호스트 키 검증 꺼짐 | `roles/common/tasks/main.yml:77-86`, `lib.sh:146-148` |
| 16 | 낮음 | Secret 평문이 apply annotation에 남을 수 있음 | `scripts/create-secrets.sh:37-45` |
| 17 | 낮음 | MinIO 커뮤니티판은 유지보수 중단(README 기재) | `infra/data-ha/README.md:182` |
