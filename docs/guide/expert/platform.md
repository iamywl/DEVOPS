# 심화 — 쿠버네티스 플랫폼

> 대상: 플랫폼 엔지니어. 2026-12-23 의 저장소와 측정 원본을 읽고 썼다. 이 문서를 위해 새로 잰 값은 없다. 배포 버전과 Gate 판정은 [`PROGRESS.md`](../../../PROGRESS.md) 를 본다.

## 1. 결론

- 맥 한 대에 VM 9대, 클러스터 3개를 올렸다. **파드·노드 장애를 연습하는 환경이지 고가용성 환경이 아니다.** 맥, 클러스터마다 하나뿐인 컨트롤 플레인, `platform-w1` 주소가 단일 장애 지점이다.
- 가장 큰 위험은 **prod 워커 메모리**다. 쿼터를 다 쓰면 데이터 계층과 합친 requests 가 워커 할당 가능량의 약 85% 이고, DB 를 먼저 살릴 메모리 예약(requests=limits)과 kubelet 예약 설정이 없다. 이 쿼터로는 서비스 7개를 모두 최대로 늘릴 수 없다. 하나씩 느는 것은 쿼터 안이지만 시험에서는 노드 메모리가 먼저 찼다.
- 카나리는 지연을 넣은 4회를 모두 자동으로 되돌렸다. 다만 대상은 조회 서비스 하나이고, 판정은 합성 요청 8개다. 실사용자 트래픽으로 판정하지 않는다.
- `resume.yml` 은 VM 이 모두 꺼진 상태에서도 9분 19초 만에 통과했다(2026-12-23, 1회).

## 2. 구조

```mermaid
flowchart TB
  MAC["맥 1대: 16코어 · 128GB<br/>VM 합계 36 vCPU · 71GB"]
  MAC --> P["platform 19GB<br/>cp 1 + 워커 2"]
  MAC --> D["dev 13GB<br/>cp 1 + 워커 1"]
  MAC --> R["prod 39GB<br/>cp 1 + 워커 3"]
  P --> P1["레지스트리 · ArgoCD<br/>Vault · 관측 · 백업"]
  D --> D1["경량 데이터 계층<br/>+ 서비스 7개"]
  R --> R1["PG 3 · Redis 3 · Kafka 3<br/>+ 서비스 7개"]
```

| 노드 | vCPU / RAM / 디스크 | 대수 |
|---|---|---|
| 컨트롤 플레인(클러스터마다) | 2 / 3GB / 40GB | 3 |
| platform 워커 | 4 / 8GB / 80GB | 2 |
| dev 워커 | 4 / 10GB / 60GB | 1 |
| prod 워커 | 6 / 12GB / 80GB | 3 |

- 출처는 [`clusters.conf`](../../../infra/cluster/clusters.conf)`:4-12`. staging 은 `full` 프로필에만 있다.
- **메모리는 막고 CPU 는 막지 않는다.** `00-preflight.sh:27-39` 는 VM RAM 71GB + 맥 예비 24GB 가 물리 RAM 을 넘으면 실패한다. CPU 는 2.25배 초과 할당을 출력만 한다. 실제 쓰기 한계는 이 CPU 에서 났다([TS-140](../../troubleshooting/README.md), [원본](../../../sre/reports/02-write-host-cpu/README.md)). VM 안의 steal 은 0% 라 노드 지표로는 보이지 않는다.
- **클러스터 사이는 고정 NodePort 로 잇는다.** 이 맥에서는 Softnet 이 LoadBalancer VIP 를 막는다(TS-011). 그래서 레지스트리, 백업, Vault, 관측이 모두 `192.168.67.28`(platform-w1) 을 본다([`CONTRACTS.md`](../../../CONTRACTS.md)`:49-69`). 이 주소는 DHCP 로 받은 값이다.

## 3. 핵심 설계와 근거

### 3.1 매니페스트와 배포 경로

```mermaid
flowchart LR
  A["작업 트리<br/>infra/k8s"] --> B["build-snapshot.sh<br/>비밀 검사 · 렌더 확인"]
  B --> C["gitsnap 이미지<br/>platform 의 Git 서버"]
  C --> D["ArgoCD<br/>수동 Sync"]
  D --> E["dev: Deployment<br/>prod: + Rollout 1개"]
```

- **Kustomize**: base 하나에 dev·staging·prod overlay 를 둔다. 카나리, APM, Nginx exporter 는 component 로 분리해 prod 에만 붙인다([prod overlay](../../../infra/k8s/overlays/prod/kustomization.yaml)`:6-9`). 약한 곳은 배열 위치로 고치는 패치다. `:236` 은 `env/7` 을 바꾸므로 base 의 환경 변수 순서가 바뀌면 **다른 변수를 덮어쓴다**. overlay 안의 패치 순서만 바꿔도 깨진다. 같은 파일 `:298-311` 처럼 이름으로 병합하는 방식으로 통일해야 한다.
- **수동 Sync**: 자동 Sync, prune, selfHeal 을 모두 끈 것은 사용자 방침이다([`app-prod.yaml`](../../../infra/cicd/argocd/apps/base/app-prod.yaml)`:19`). 드리프트는 보이지만 사람이 고칠 때까지 남는다.
- **gitsnap 을 쓰는 이유**: 처음에는 커밋과 푸시 승인 전이라 GitHub `main` 이 옛 상태였다([`build-snapshot.sh`](../../../infra/cicd/argocd/build-snapshot.sh)`:3-4`). 지금은 푸시돼 있으므로 **이유는 사라졌고 전환만 남았다**. 치르는 비용은 세 가지다.
  - 커밋하지 않은 파일과 추적하지 않는 파일도 배포된다(`:23` 의 `--others`).
  - 실행할 때마다 커밋 1개짜리 새 저장소를 만든다(`:31-32`). 이전 리비전이 저장소에 없으므로 ArgoCD 의 이력으로 되돌리기 어렵다(코드에서 추론, 시험하지 않음). 스냅샷 이미지 태그가 내용의 해시라, 레지스트리에 남은 이전 `snap-*` 태그로 gitsnap 을 바꿔 Sync 하는 방법이 후보다(시험하지 않음).
  - `main` 에 병합해도 배포되지 않는다. 배포본과 Git 이 같은지는 사람이 확인한다.
- **권한**: 대상 클러스터의 ServiceAccount 는 `ticketing` 의 앱 리소스만 쓰고 Secret 은 읽지 못한다([`target-cluster-rbac.yaml`](../../../infra/cicd/argocd/target-cluster-rbac.yaml)`:38-53`). 데이터 계층은 ArgoCD 밖에서 스크립트로 배포한다.
- **레지스트리**: `registry:2.8.3` 한 벌, 평문 HTTP, local-path 20Gi 다([`registry.yaml`](../../../infra/cicd/registry/registry.yaml)). 앱은 `IfNotPresent` 라 레지스트리가 죽어도 이미 뜬 파드는 돈다. 이미지가 없는 노드에서는 새 파드가 뜨지 못한다.
- **로컬 기본 이미지**: JDK, OS 패키지, 에이전트, Gradle 라이브러리를 이미지 2개에 담았다. 서비스 빌드는 `RUN --network=none` 과 `--offline` 이다([Dockerfile](../../../services/order-payment-service/Dockerfile)`:13`). 보안 패치가 저절로 들어오지 않으므로 Trivy 가 막으면 `base-image.tag` 를 올린다. `gitsnap` 과 `nginx-edge` 는 아직 외부에서 받는다(TS-142).

### 3.2 카나리

```mermaid
flowchart TB
  S["새 파드 1개 Ready<br/>가중치 20%"] --> A{"5초 간격 분석<br/>동시 요청 8개"}
  A -->|"30초 경과<br/>그동안 실패 없음"| H["가중치 50%"] --> F["30초 뒤 100%"]
  A -->|"1회라도 실패"| X["중단<br/>카나리 파드 제거"]
  H -.->|"분석 계속"| A
  X --> G["Rollout 은 Degraded<br/>템플릿을 되돌려야 Healthy"]
```

- **판정은 겉보기보다 엄격하다.** 오류율 기준은 10% 지만 표본이 8개라 1건(12.5%)만 틀려도 실패한다. p95 도 8개에서는 **최댓값**이다. `failureLimit: 0` 이라 한 번 실패하면 끝난다([`analysis-template.yaml`](../../../infra/k8s/components/rollouts-canary/analysis-template.yaml)`:15-22`). 오류는 정수로 나눈다.
- **트래픽 비율은 파드 수 비율이다.** 메시가 없다. 최소 4파드에서 20% 단계는 안정 4 + 카나리 1 이고 실측 상태 기록도 같다. 게이트웨이가 연결을 재사용하므로 요청 비율이 20% 라는 보장은 없다.
- **50% 단계의 롤백은 정식으로 재지 않았다.** 4회 모두 20% 단계에서 되돌렸다. 50% 에서는 안정 파드를 다시 늘려야 해 더 걸릴 수 있다.
- **분석을 step 1 에서 시작하는 이유**: Ready 파드가 없으면 카나리 Service 에 엔드포인트가 없어 항상 실패한다([`rollout.yaml`](../../../infra/k8s/components/rollouts-canary/rollout.yaml)`:27`).
- **Ready 가 안 되면**: **Ready 가 못 되는 버전은 분석이 아니라 180초 기한(`:12-13`)이 잡는다**. 초기 700ms 시험은 Ready 가 막혔다가 지연이 풀린 뒤 승격으로 끝났다(TS-105). 이 경로는 다시 재지 않았다.
- **범위**: 주문·재고 등 나머지 6개는 일반 RollingUpdate 다. 쓰기 경로에는 자동 롤백이 없다.

### 3.3 확장과 자원

| 서비스(prod) | HPA 최소/최대 | CPU 목표 | PDB 최소 가용 | 파드당 requests |
|---|---|---|---|---|
| 게이트웨이(컨테이너 3개) | 4 / 8 | 70% | 2 | 410m · 848Mi |
| 카탈로그(Rollout) | 4 / 8 | 50% | 2 | 500m · 512Mi |
| 주문 · 재고 | 6 / 8 | 70% | 2 | 250m · 512Mi |
| 대기열 | 3 / 10 | 70% | 2 | 250m · 512Mi |
| 알림 | 2 / 4 | 70% | 1 | 200m · 384Mi |
| 정산 | 2 / 3 | 70% | 1 | 200m · 384Mi |

아래는 `kubectl kustomize` 결과를 더한 계산값이다. 워커 3대의 할당 가능량은 18 CPU · 34.6Gi 다([Phase 0 실측](../../evidence/phase0/top-nodes.txt)).

| requests 합 | CPU | 메모리 | 뜻 |
|---|---|---|---|
| 앱, HPA 최소 | 8.2 | 14.3Gi | 평소 |
| 앱, HPA 최대 | 15.2 | 26.3Gi | **쿼터를 넘으므로 7개가 모두 최대가 될 수 없다** |
| 앱 쿼터 | 13 | 20Gi | [`variables.tf`](../../../secops/terraform/variables.tf)`:42-43` |
| 데이터 계층 | 3.6 | 9.3Gi | PG 백업 사이드카 포함, 오퍼레이터 제외 |

- **쿼터와 80% 규칙이 맞지 않는다.** 쿼터 20 + 데이터 9.3 = 29.3Gi 는 할당 가능량의 85% 다. [`CONTRACTS.md`](../../../CONTRACTS.md)`:47` 은 80% 이하를 요구한다. 시스템 파드를 빼고도 넘는다.
- **HPA 는 CPU 만 본다.** 최소 6파드는 부하 중 뜨는 JVM 의 컴파일 비용을 피하려는 값이다(prod overlay `:201`, `:227`). 대신 상시 메모리를 쓴다. HPA 최대값을 바꾸면 쿼터와 DB 연결 한도((최대+1)×풀)를 함께 계산해야 한다(TS-136).
- **스프레드는 부드러운 조건이다.** `maxSkew: 1` 이지만 `ScheduleAnyway` 이고 anti-affinity 도 `preferred` 다. 워커가 3대뿐이라 엄격하게 하면 노드 하나를 잃었을 때 파드가 Pending 이 된다. 대가로 쏠림이 남고, 되돌릴 descheduler 는 저장소에 없다. 부하 생성기 44개는 **30 / 7 / 7** 로 쏠렸는데, 앱과 달리 게이트웨이와 카탈로그가 있는 노드를 피하는 규칙이 한 노드로 몰았을 가능성이 있다([집계](../../../sre/reports/03-hpa-node-memory/run-112247/aggregate.txt)).
- **PDB 는 자발적 중단만 막는다**(일반 지식). 노드 OOM 과 liveness 재시작에는 효과가 없다.

### 3.4 상태 저장 워크로드

| 구성 | 배치(prod) | 쓰기 보장 | 노드 1대를 잃으면 |
|---|---|---|---|
| CNPG 3대 | 노드 단위 `required` | standby 1대 확인 필수(`any 1`, `required`) | 승격 후 계속. 2대를 잃으면 쓰기 정지. `failoverQuorum: true` 라 자동 승격도 막힐 수 있다 |
| Redis 3 + Sentinel 3 | 노드 단위 `required`, 같은 파드 | 복제본 1대 이상일 때만 쓰기, AOF 1초 | 정족수 2 로 승격. 비동기 복제라 유실 가능 |
| Strimzi Kafka 3 | 노드 단위 `required`, 브로커+컨트롤러 겸용 | RF 3, 최소 ISR 2 | 쓰기 계속. 2대를 잃으면 쓰기가 멈추고, 컨트롤러 과반수도 잃어 리더 선출까지 멈춘다 |

근거: [`patch-cnpg.yaml`](../../../infra/data-ha/overlays/prod/patch-cnpg.yaml)`:27-36`, [`patch-kafka.yaml`](../../../infra/data-ha/overlays/prod/patch-kafka.yaml)`:32-39`, [prod overlay](../../../infra/data-ha/overlays/prod/kustomization.yaml)`:34-65`, [Redis 설정](../../../infra/data-ha/base/redis/kustomization.yaml)`:20-23`. 마지막 열은 설정에서 추론했다. 노드 자체를 끄는 시험 기록은 찾지 못했다.

- 엄격한 anti-affinity 에 워커가 정확히 3대라 **예비 자리가 없다.** 볼륨도 local-path 라 노드에 묶인다. 노드가 돌아오거나 볼륨을 새로 만들 때까지 2/3 로 버틴다.
- 세 시스템이 같은 워커 3대를 나눠 쓴다. 한 노드의 메모리 압박이 PG, Kafka, Redis 를 함께 흔든다. TS-143 에서 실제로 그랬다.

## 4. 실측값

### 4.1 카나리 롤백 (prod, 카탈로그 0.2.11, 2026-12-23, 4회)

| 회차 | 넣은 지연 | 프로브 판정 | 주입 → 롤백 | 배포 → 롤백(계산) |
|---|---|---|---|---|
| 1 | 300ms | p95 1.136초 | 6.40초 | 22.4초 |
| 2 | 300ms | p95 1.202초 | 6.44초 | 22.3초 |
| 3 | 450ms | p95 1.655초 | 9.62초 | 25.7초 |
| 4 | 700ms | 8/8 시간 초과 | 6.79초 | 23.1초 |

원본: [`e2-canary-delay-0.2.13/`](../../../sre/reports/e2-canary-delay-0.2.13/README.md)(폴더 이름은 주문 버전이다). 마지막 열은 `target.txt` 의 배포 시각부터 더했다. 상태 수집 간격이 약 1.2초라 그만큼 오차가 있다. 사용자 프로브 실패는 0건이지만 **부하 없이 약 1초 간격으로 잰 값**이고 조회는 Nginx 캐시를 거친다. 오탐은 0.2.5 정상 배포 3회, 측정 27회에서 0건이다([§7.4b](../../../sre/reports/README.md)).

### 4.2 노드 메모리 고갈 (TS-143, prod, 2026-12-23, 2회)

```mermaid
flowchart TB
  A["11:23:01 부하 전<br/>w2 77%"] --> B["11:24:15 w2 85%<br/>지금의 중단 기준"]
  B --> C["11:24:58~11:27:26<br/>kubectl top 기록 공백"]
  C --> D["11:26:32 prod-w2 SystemOOM<br/>희생: alloy(수집기)"]
  C --> E["PG 3대가 차례로 재시작<br/>Kafka 1대 재시작<br/>일일 백업 실패"]
```

- 두 시험에서 서비스 7개 중 6개, 5개가 늘었다. 두 번째 시험은 요청 769,466건 중 5xx 가 44.6% 였다. 초과판매와 중복결제는 0 이다([원본](../../../sre/reports/03-hpa-node-memory/README.md)).
- **OOM 이 DB 를 직접 죽인 기록은 없다.** 커널이 고른 것은 `alloy` 이고, PG 와 Kafka 는 프로브 시간 초과로 kubelet 이 재시작했다([이벤트](../../../sre/reports/03-hpa-node-memory/run-112247/events-data.txt)). 이벤트의 경과 시간을 HPA 기록과 맞춰 역산하면 PG 첫 종료는 약 11:16~11:17 로, 두 번째 시험이 시작되기 **전**이다(추정). 나머지 PG 2대와 Kafka 는 약 11:26~11:29 다. 메모리 한도만 올려서는 막지 못할 수 있다.
- **쿼터를 되돌린 것만으로는 막지 못한다.** 첫 시험은 20Gi 로 시작했고, 20Gi 에서 거절되던 때에 이미 워커가 88~89% 까지 찼다. 그 뒤 22Gi 로 올렸다가 지금은 20Gi 다. 쿼터가 기록한 최대 사용량은 21.6Gi 다. 첫 시험에는 `Insufficient memory` 로 배치하지 못한 파드도 있었다.
- **`mem-guard.sh` 를 이 기록에 대입하면** 11:24:15 에 멈췄을 것이다. OOM 보다 137초 빠르다(사후 계산). 12-23 밤에는 실제 부하를 85% 에서 멈췄다([기록](../../../sre/reports/02-write-refund-fix/README.md)). 2026-12-23 에 메모리를 3번 연속 읽지 못해도 멈추도록 고쳤다(가짜 `kubectl` 로 확인).

### 4.3 그 밖의 값

| 항목 | 값 | 조건 |
|---|---|---|
| PG primary 종료 후 주문 중단 | 33.1 / 27.7 / 27.0초(첫 성공 응답까지, 목표 30초를 1회 초과) | prod, 주문 0.2.13, 3회, 1초 프로브([E3](../../../sre/reports/e3-cnpg-kill-0.2.13/README.md)) |
| 백업 복원 | 114 / 125초 | 임시 DB, 2회([기록](../../../infra/ops/README.md)) |
| `resume.yml` 로 전체 켜기 | 9분 19초 | VM 9대가 모두 꺼진 상태, 1회([기록](../../../infra/ops/README.md)) |
| 맥 잠자기 뒤 완전 정상화 | 약 34분, 시계 685초 지연 | 2026-12-04, 1회, 수동 조치 포함(TS-046) |
| `resume.yml` | 9단계 통과, 변경 0 | **이미 켜진 상태**, 1회([출력](../../evidence/ops-automation-20261223/resume.txt)) |

## 5. 껐다 켜기와 시계

```mermaid
flowchart TB
  A["VM 9대 켜기"] --> B["시계 맞추기<br/>최대 10회"] --> C["노드 Ready<br/>3 + 2 + 4"]
  C --> D["Vault 봉인 해제"] --> E["PG 정상 대기"] --> F["verify.sh(dev·prod)<br/>smoke.sh(dev 만)"]
  A -.->|"IP 가 바뀌면"| X["주소 확인 단계에서<br/>멈춘다"]
```

- **시계를 먼저 맞추는 이유**: VM 이 얼면 시계도 멈춘다. chrony 기본값 `makestep 1 3` 은 기동 직후 3회만 즉시 고친다. 지금은 `makestep 1.0 -1` 로 언제든 고친다([common 롤](../../../infra/cluster/ansible/roles/common/tasks/main.yml)`:102-111`). 시계가 뒤로 갈 수 있어 운영 서버에 그대로 옮길 설정은 아니다.
- **IP 가 바뀌면 멈춘다.** 인증서와 kubeconfig 가 IP 에 묶여 있어 그대로는 살아나지 않는다. [`resume.yml`](../../../infra/ops/resume.yml) 에 주소 확인 단계를 2026-12-23 에 넣었다(꺼진 상태에서 켤 때 통과. 주소가 바뀐 경우는 시험하지 않음). 복구는 껐다 켜기 → 주소 다시 확인 순서다([IP drift](../../../infra/cluster/README.md)). 재구축(`destroy.sh`)은 주문 데이터와 백업을 버려도 될 때만 한다.
- **PG 재클론은 자동이 아니다.** TS-047 에서는 오퍼레이터가 정상이라고 한 상태로 standby 하나가 복제를 못 했다. `resume.yml` 은 `verify.sh` 단계에서 실패로 알리지만 고치지는 않는다.
- **끄기는 거칠다.** [`stop.sh`](../../../infra/cluster/scripts/stop.sh) 는 drain 없이 워커, 컨트롤 플레인 순으로 끈다. 12-04 기록에서 9대가 약 2초 만에 꺼졌다. 데이터 계층이 정상 종료를 마쳤는지는 확인하지 못했다.
- 손으로 켜는 절차는 12-22 에 성공했다([`PROGRESS.md`](../../../PROGRESS.md) §3-8). 플레이북은 12-23 밤 꺼진 상태에서 9분 19초에 통과했다([결과](../../../infra/ops/README.md)).

## 6. 버린 대안

| 대안 | 버린 이유 | 기록 |
|---|---|---|
| LoadBalancer VIP(Cilium L2) | Softnet 이 막아 도달 불가 | TS-011 |
| 정적 HTTP 로 Git 제공 | ArgoCD 의 go-git 이 지원하지 않음 | TS-032 |
| `docker push` | Docker Desktop 의 데몬이 VM 안에 있음 → `crane` | TS-015 |
| Prometheus 로 카나리 판정 | 수집 주기 때문에 느리고 카나리 표본이 적음 | TS-073 |
| MinIO | 공식 이미지 401 → SeaweedFS, 리소스 이름은 `minio` 유지 | TS-013 |

## 7. 한계와 고치는 순서

| 단일 장애 지점 | 멈추는 것 | 남는 것 |
|---|---|---|
| 맥 | 전부. **백업도 같은 맥에 있다** | 없음 |
| prod 컨트롤 플레인 | 배포, 확장, PG 자동 승격 | 이미 뜬 파드, Redis Sentinel 승격(시험 기록 없음) |
| platform-w1 의 IP | 이미지 받기, WAL 보관, 관측 | prod 서비스. 단, 보관하지 못한 WAL 이 DB 노드 디스크를 채우기 전까지 |
| Vault 키 파일 1개 | 봉인 해제 | 정적 Secret 을 쓰는 서비스 |

고치는 순서다. 비용이 낮고 효과가 큰 것부터 적었다.

1. **PG 와 Kafka 의 메모리를 requests=limits 로 올리고 liveness 여유를 늘린다.** 커널 OOM 의 희생 순서는 requests 가 정하고, TS-143 에서 PG 를 재시작시킨 것은 liveness 시간 초과다. 쿼터를 다시 계산해야 한다.
2. **kubelet 에 `systemReserved` 와 축출 기준을 준다.** 명시한 설정이 없어 축출은 기본값(남은 메모리 100Mi)에서야 시작된다(일반 지식). PriorityClass 는 축출과 선점 순서를 정하는 보조 수단이다. `infra`·`secops` 에 이 설정들이 없고 [kubeadm 설정](../../../infra/cluster/ansible/roles/control_plane/templates/kubeadm-config.yaml.j2)`:34-39` 도 비어 있다. PG 는 requests 1Gi, limits 3Gi 라 압박 때 보호가 약하다.
3. **부하 생성기를 다른 컴퓨터로 옮긴다.** 그 전에는 확장 시험이 앱과 생성기의 메모리를 함께 잰다. 앱 쿼터도 80% 규칙에 맞춘다(시스템 파드까지 빼면 17Gi 이하, 계산값).
4. **ArgoCD 소스를 GitHub 로 바꾸고 gitsnap 을 지운다.** 순서는 [`infra/cicd/README.md`](../../../infra/cicd/README.md) §2 에 있다. diff 가 비어 있는지 먼저 본다.
5. **백업을 맥 밖으로 복제한다.** 지금의 복원 훈련은 DB 손상에는 답하지만 맥 고장에는 답하지 못한다.

확인이 필요한 의심도 하나 있다. overlay 의 `replicas` 는 주문·재고 3 인데 HPA 최소는 6 이다(`:13-14`, `:201`, `:227`). 게이트웨이와 카탈로그도 3 과 4 로 다르다. `ignoreDifferences` 는 기본적으로 비교에만 쓰이고 Sync 때는 값을 다시 쓸 수 있다(일반 지식). 그러면 Sync 순간 파드가 3개로 줄었다가 늘어난다. 이 저장소에서 확인하지 못했다. 고치려면 `RespectIgnoreDifferences=true` 를 켜고 dev 에서 먼저 확인한다. **overlay 의 `replicas` 만 지우면 안 된다.** base 의 값 2 가 적용돼 더 줄어든다.

### 인수인계 메모

| 항목 | 알아 둘 것 |
|---|---|
| Cilium 1.20.5 | kube-proxy 를 대신하고 VXLAN 을 쓴다. `ticketing`·`data` 는 기본 차단이라 **새 워크로드는 정책을 함께 넣지 않으면 막힌다**(TS-036) |
| 인증서 | kubeadm 인증서는 약 1년이다. 갱신 뒤 [`05-addons.sh`](../../../infra/cluster/README.md) 를 다시 돌린다 |
| etcd | 컨트롤 플레인이 하나인데 스냅샷 절차를 저장소에서 찾지 못했다. 만들어야 한다 |
| 노드 정비 | drain 절차가 없다. PG·Redis·Kafka 는 옮겨 갈 노드가 없고 PDB 가 있어 drain 이 멈출 수 있다 |
| 접속 | kubeconfig 는 `infra/cluster/kubeconfig/<클러스터>.yaml`, 화면 주소는 [`HOWTOUSE.md`](../../../HOWTOUSE.md) §3 |

## 8. 전문가가 물을 질문

1. **컨트롤 플레인이 하나인데 HA 라고 부를 수 있나?** 없다. 데이터 계층의 파드·프로세스 장애만 견딘다. etcd 를 3대로 늘려도 같은 맥이라 얻는 것이 적다.
2. **왜 selfHeal 을 켜지 않나?** 사용자 방침이다. 기술적으로도 gitsnap 이 커밋 안 된 작업 트리를 담을 수 있어, 소스를 GitHub 로 바꾸기 전에 켜면 잘못된 스냅샷이 자동으로 퍼진다.
3. **8개 요청으로 카나리를 판정해도 되나?** 확실히 깨진 버전을 빨리 막는 용도다. 1% 오류나 작은 성능 저하는 못 잡는다. 300ms 지연의 p95 가 1.14~1.20초로 기준 바로 위였으니 더 작은 지연은 통과할 수 있다(추정).
4. **requests 를 지켰는데 왜 노드가 OOM 이 났나?** limits 가 requests 보다 크고 합계가 노드를 넘는다. 12-04 에 이미 메모리 limits 합이 노드의 116~118% 였다([기록](../../evidence/phase3/cicd/node-requests-after-phase3-cicd.txt)). 여기에 생성기 44개가 더해졌다.
5. **노드 하나를 영구히 잃으면?** 앱은 다시 배치된다. PG·Redis·Kafka 는 갈 노드가 없어 2/3 로 남고, 그 상태에서 하나를 더 잃으면 PG 와 Kafka 의 쓰기가 멈출 수 있다. 시험하지 않았다.
