# HOWTOUSE — 이 플랫폼 쓰는 법

> **한 줄 요약**: 이 저장소는 맥북 한 대에 VM 9대·쿠버네티스 3개 클러스터를 만들고 그 위에 티켓팅 서비스 7개를 올린다. **VM 은 만들어져 있고 지금은 꺼져 있다(2026-12-23)**. `cd infra/ops && ansible-playbook resume.yml` 로 켠다. 평소에는 §2(상태 확인·켜고 끄기)와 §3(접속 주소)만 보면 된다. 처음부터 다시 만들 때만 §5 를 따른다.
>
> 모든 명령은 **macOS 호스트의 저장소 루트**에서 실행한다. 실제로 실행해 확인한 명령만 적었고, 확인하지 못한 것은 "미검증"이라고 표시했다. 마지막 갱신은 2026-12-23 이다.

```mermaid
flowchart LR
    A["§1 준비물"] --> B["§2 상태 확인 · 켜고 끄기"]
    B --> C["§3 접속 주소"]
    C --> D["§4 서비스 써 보기 · 검증"]
    B -.->|"처음부터 만들 때만"| E["§5 구축 순서"]
    D --> F["§6 코드를 바꿨을 때"]
    F --> G["§7 문서 지도 · §8 주의사항"]
```

---

## 1. 준비물

| 도구 | 확인된 버전 | 용도 |
|---|---|---|
| Apple Silicon Mac | M4 Max, 128GB (VM 71GB + 호스트 24GB = 95GB 필요) | 호스트 |
| `tart`, `softnet` | 2.31.0, 0.18.0 | VM. **`softnet` 필수**(없으면 VM 끼리 통신 불가, TS-009) |
| `kubectl`, `helm` | v1.32.1, v3.17.0 | 클러스터 조작 |
| `ansible-playbook`, `terraform` | 2.18.14, 1.5.7 | 노드 설정, 쿼터·권한 |
| Docker Desktop | 27.5.1 | 이미지 빌드, 통합 테스트 |
| JDK 21 | `brew install openjdk@21` | 서비스 빌드 (호스트 기본이 21 이 아니면 아래 옵션 필요) |
| `trivy`, `k6`, `jq`, `expect` | 0.71.1, 2.4.0, 1.6 | 스캔, 부하, 스크립트 |
| `crane` | v0.22.1 (`~/go/bin`) | 이미지 푸시 (TS-015) |
| `kubectl-argo-rollouts` | v1.10.2 (`~/.local/bin`) | 카나리 조회 |

kubeconfig 는 클러스터마다 하나: `infra/cluster/kubeconfig/{platform,dev,prod}.yaml` (git 제외). 아래에서는 이렇게 줄여 쓴다.

```bash
export K=infra/cluster/kubeconfig
kubectl --kubeconfig $K/prod.yaml get nodes
```

## 2. 상태 확인 · 켜고 끄기

```bash
infra/cluster/scripts/status.sh core      # VM 실행 여부, IP 변동(drift), 노드 Ready
infra/k8s/scripts/smoke.sh prod           # 서비스 전체 흐름 점검 (40개 항목, 약 1분). 주의: evt-1001/VIP 의 재고와 판매 수를 초기화한다
infra/k8s/scripts/smoke.sh dev
```

| 하고 싶은 일 | 명령 | 비고 |
|---|---|---|
| 전부 끄기 | `infra/cluster/scripts/stop.sh core` | VM 9대 정지. 데이터는 VM 디스크에 남는다 |
| dev 만 끄기 (부하 테스트 전 CPU 확보) | `infra/cluster/scripts/stop.sh dev` | |
| 다시 켜기 | `cd infra/ops && ansible-playbook resume.yml` | 아래 "다시 켠 뒤" 참고 |
| 전부 삭제 | `infra/cluster/scripts/destroy.sh --yes core` | **되돌릴 수 없음.** VM 과 그 안의 데이터가 사라진다 |

**다시 켠 뒤 확인할 것** (전부 껐다가 손으로 켜는 것은 12-22 에 성공했다. `resume.yml` 은 12-23 에 꺼진 상태에서 9분 19초 만에 통과했다)

1. `status.sh core` 에서 `DRIFT` 열이 `-` 인지. VM IP 가 바뀌면 인증서·kubeconfig·NodePort 접점(`192.168.67.28`)이 전부 어긋난다 → `infra/cluster/README.md` 의 "IP drift" 절.
2. Vault 는 재시작하면 **봉인(sealed)** 상태로 뜬다 → `secops/vault/scripts/init-unseal.sh` (키는 `secops/vault/.state/`, git 제외).
3. `infra/data-ha/scripts/verify.sh prod` 로 데이터 계층 확인. `smoke.sh prod` 는 `evt-1001/VIP` 의 재고를 초기화하므로 아래 두 조건을 모두 만족할 때만 돌린다.
   - 그 좌석을 팔고 있지 않다.
   - Redis 주 서버가 바뀌었다면(`RedisMasterChanged`) [좌석 수 확인](./docs/guide/04-operator.md#다-redis)을 마쳤다.

**노트북 덮개를 닫거나 잠들면 클러스터 전체가 멈춘다** (2026-12-04 실제 발생, TS-046). `caffeinate -ims`(= `infra/cluster/scripts/host-awake.sh start`)는 *유휴* 슬립만 막고 **덮개 닫힘 슬립은 막지 못한다.** 방지하려면 `sudo pmset -a disablesleep 1`(되돌리기 `0`, 사용자 결정 — 스크립트는 실행하지 않는다)이거나 전원+외장 디스플레이 클램셸 모드. 깨어난 뒤에는 이 순서로 한다(이번에 노드 복귀 약 9분, 완전 정상화 약 34분 걸렸다).

**자동으로 하기**: VM 켜기부터 아래 점검까지 한 번에 한다([`infra/ops/`](./infra/ops/README.md)).

```bash
cd infra/ops && ansible-playbook resume.yml
```

prod 의 smoke 는 재고를 초기화하므로 기본으로 돌리지 않는다. 위 두 조건을 만족할 때만 `-e smoke_prod=true` 를 붙인다.

손으로 할 때:

```bash
infra/cluster/scripts/01-vms-up.sh core              # 0) VM 이 꺼져 있을 때만
infra/cluster/scripts/status.sh core                 # 1) 노드 ping/Ready + 호스트-VM 시계 차이(2초 초과 시 WARN)
infra/cluster/scripts/fix-clock.sh core              # 2) 시계 교정(chronyc burst + makestep). 이미 0~1초면 불필요
secops/vault/scripts/init-unseal.sh                  # 3) Vault 재봉인 확인/해제
infra/data-ha/scripts/verify.sh prod                 # 4) PG 복제(streaming 2)·Redis·Kafka 점검. 복제 FAIL 이면 docs/guide/04-operator.md 의 "나"
infra/k8s/scripts/smoke.sh prod                      # 5) 위 두 조건을 만족할 때만. 40개 항목. 캐시 항목 FAIL 이면 카탈로그 파드 재시작(TS-051)
```

## 3. 접속 주소

이 Mac 에서는 LoadBalancer IP 를 쓸 수 없어(TS-011) 전부 **노드 IP + 고정 NodePort** 다. 노드 IP 는 `infra/cluster/.state/ips.env` 에 있다.

| 무엇 | 주소 | 로그인 |
|---|---|---|
| 서비스 API (prod) | `https://192.168.67.33:30843` (HTTP 는 `:30880`) | 자체 서명 인증서 → `curl -k` |
| 서비스 API (dev) | `https://192.168.67.31:30843` | 〃 |
| ArgoCD | `https://192.168.67.28:30443` | 사용자 `admin`, 비밀번호는 아래 명령 |
| Vault | `https://192.168.67.28:30820` | CA: `secops/vault/.state/tls/ca.crt`, 토큰: `secops/vault/.state/` |
| 이미지 레지스트리 | `http://192.168.67.28:30500/v2/_catalog` | 없음 (실습용 평문 HTTP) |
| 백업 저장소 (S3) | `http://192.168.67.28:30900` | 접근 키는 platform `backup` NS 의 Secret |
| Grafana (대시보드 5종, Explore 에서 추적·로그 조회) | `http://192.168.67.28:30300` | 사용자 `admin`, 비밀번호: `kubectl --kubeconfig $K/platform.yaml -n monitoring get secret grafana-admin -o jsonpath='{.data.admin-password}' \| base64 -d` |
| Prometheus · Loki (API) | `http://192.168.67.28:30909` · `:30310` | 없음 |
| Tempo · Scouter API | 클러스터 내부 전용 (port-forward) | 방법은 `observability/README.md` |

```bash
# ArgoCD 초기 비밀번호 (화면에만 출력, 어디에도 저장하지 말 것)
kubectl --kubeconfig $K/platform.yaml -n argocd get secret argocd-initial-admin-secret \
  -o jsonpath='{.data.password}' | base64 -d; echo

# 가장 간단한 호출: 공연 목록
curl -k https://192.168.67.33:30843/api/catalog/events
```

## 4. 서비스 써 보기 · 검증 스크립트

주문 한 건의 전체 절차(대기열 입장 → 입장권 → 주문 → 장부 반영)는 손으로 치기엔 길다. **`infra/k8s/scripts/smoke.sh` 가 그 절차를 그대로 실행하므로, 직접 호출해 보고 싶으면 이 스크립트의 `curl` 줄을 따라 하면 된다.**

| 확인하려는 것 | 명령 | 기대 결과 |
|---|---|---|
| 서비스 전체 흐름(시험 주문을 만들고 `evt-1001/VIP` 의 재고와 판매 수를 초기화한다) | `infra/k8s/scripts/smoke.sh prod` | `RESULT PASS`, 40 PASS / 0 FAIL |
| 데이터 계층 (PG 복제·Redis·Kafka 토픽 13개·백업) | `infra/data-ha/scripts/verify.sh prod` | `RESULT PASS` |
| 네트워크 차단 정책 | `secops/policies/tests/netpol-verify.sh prod` | 18 / 18 PASS |
| 정책 위반 거부 (Gatekeeper) | `kubectl --kubeconfig $K/prod.yaml apply --dry-run=server -f secops/policies/tests/` | 위반 파일은 `denied`, `10-compliant` 만 통과 |
| Vault 임시 DB 계정 | `secops/vault/scripts/demo.sh` | 발급 → 접속 → 폐기 후 접속 실패 |
| 카나리 상태 | `kubectl argo rollouts --kubeconfig $K/prod.yaml -n ticketing get rollout catalog-search-service` | `Healthy` |
| 불량 배포 자동 롤백 드릴 | `infra/cicd/argo-rollouts/drill.py` (사용법은 `infra/cicd/README.md`) | 약 20초 뒤 자동 복귀. **prod 에 실제 불량 리비전을 올리므로 끝나고 원복 단계까지 실행할 것** |
| GitOps 동기화 | `kubectl --kubeconfig $K/platform.yaml -n argocd get applications` | `Synced` / `Healthy` |
| 취약점 리포트 | `kubectl --kubeconfig $K/prod.yaml -n ticketing get vulnerabilityreports` | 서비스 이미지 CRITICAL 0 |

로컬 테스트 (클러스터 불필요, Docker 필요):

```bash
cd services
J=-Porg.gradle.java.installations.paths=/opt/homebrew/opt/openjdk@21
./gradlew build $J                 # 컴파일 + 단위 테스트 67건(건너뜀 1)
./gradlew integrationTest $J       # 실제 PostgreSQL·Redis·Kafka 컨테이너로 통합·동시성 테스트 136건(건너뜀 3)
```

## 5. 처음부터 구축하는 순서

> 준비물, 정상 결과, 막혔을 때까지 적은 자세한 안내는 [`HUMAN/docs/13-install.md`](./HUMAN/docs/13-install.md) 에 있다.

```mermaid
flowchart TB
    S0["① 클러스터\ninfra/cluster/scripts/up.sh core"] --> S1["② 레지스트리 + 이미지\nkubectl apply registry.yaml → push-images.sh"]
    S1 --> S2["③ 데이터 계층\ndeploy.sh platform → dev → prod"]
    S2 --> S3["④ 서비스\ncreate-edge-tls.sh → apply -k overlays"]
    S3 --> S4["⑤ 보안·GitOps\nsecops/ · infra/cicd/ README 순서"]
    S4 --> S5["⑥ 관측\nobservability/README.md"]
```

```bash
setopt interactive_comments          # 새 zsh 에서 명령 뒤의 # 설명이 오류가 되지 않게
export PATH=$HOME/go/bin:$PATH       # crane 이 여기에 있을 때
# ① VM 9대 + 쿠버네티스 + Cilium + 애드온 (20~30분, 중간에 실패하면 그대로 다시 실행)
infra/cluster/scripts/up.sh core

# ② 레지스트리와 이미지
kubectl --kubeconfig $K/platform.yaml apply -f infra/cicd/registry/registry.yaml
kubectl --kubeconfig $K/platform.yaml -n registry rollout status deploy/registry
# 태그는 infra/k8s/overlays/*/kustomization.yaml 의 newTag 와 같아야 한다. BUILD=1 이면 빌드까지 한다
BUILD=1 infra/cicd/push-images.sh 0.2.11 queue-service catalog-search-service settlement-ledger-service notification-audit-worker
BUILD=1 infra/cicd/push-images.sh 0.2.13 edge-gateway
BUILD=1 infra/cicd/push-images.sh 0.2.15 order-payment-service
BUILD=1 infra/cicd/push-images.sh 0.2.14 inventory-lock-service
# 게이트웨이 파드에 들어가는 Nginx 이미지는 위 스크립트가 만들지 않는다. 빠지면 게이트웨이가 뜨지 않는다
T=192.168.67.28:30500/ticketing/nginx-edge:1.31.7-alpine3.24-b1
docker build -t $T secops/images/nginx-edge && docker save $T -o /tmp/nginx-edge.tar && crane push --insecure /tmp/nginx-edge.tar $T

# ③ 데이터 계층 (platform 을 먼저: prod 백업 자격증명의 원본)
infra/data-ha/scripts/deploy.sh platform
infra/data-ha/scripts/deploy.sh dev  && infra/data-ha/scripts/verify.sh dev
infra/data-ha/scripts/deploy.sh prod && infra/data-ha/scripts/verify.sh prod

# ④ 서비스. prod 매니페스트에 Rollout 이 있어 Argo Rollouts 를 먼저 설치해야 한다
helm repo add argo https://argoproj.github.io/argo-helm
helm upgrade --install argo-rollouts argo/argo-rollouts --version 2.43.12 -n argo-rollouts --create-namespace \
  -f infra/cicd/argo-rollouts/values.yaml --kubeconfig $K/prod.yaml
for c in dev prod; do
  KUBECONFIG=$K/$c.yaml infra/k8s/scripts/create-edge-tls.sh
  kubectl --kubeconfig $K/$c.yaml apply -k infra/k8s/overlays/$c
  kubectl --kubeconfig $K/$c.yaml -n ticketing wait --for=condition=Available deploy --all --timeout=10m
  infra/k8s/scripts/smoke.sh $c      # evt-1001/VIP 재고와 판매 수를 되돌린다. 판매 중에는 실행 금지
done

# ⑤ 보안 · GitOps  →  secops/README.md, infra/cicd/README.md 의 실행 순서를 따른다
#    (Terraform, Gatekeeper, 네트워크 정책, Trivy Operator, Vault, ArgoCD)
```

- **VM 네트워크 대역은 Mac 마다 다르다.** 이 저장소의 값은 `192.168.67.0/24` 다. `up.sh` 전에 `infra/cluster/scripts/01-vms-up.sh core` 로 VM 만 만들고 `tart ip platform-w1` 이 `192.168.67.28` 인지 본다. 다르면 `infra/cluster/networks.conf` 와 매니페스트의 주소를 먼저 고친다(TS-004).
- ⑤ 의 Ansible 플레이북(`secops/ansible/playbooks/site.yml`)은 "이미 설치된 상태에서 재실행"만 검증했다. 빈 클러스터에 플레이북만으로 설치하는 경로는 **미검증**.
- 이 순서 전체를 빈 Mac 에서 한 번에 다시 돌려 본 적은 없다(각 단계는 따로 실행·검증했다).

## 6. 코드나 설정을 바꿨을 때

| 바꾼 것 | 해야 할 일 |
|---|---|
| `services/` 코드 | `./gradlew build integrationTest` → **새 태그로** `BUILD=1 push-images.sh <새버전> <서비스>` → `infra/k8s/overlays/*` 의 `newTag` 수정. 라이브러리나 JDK 를 바꿨으면 [`services/README.md`](./services/README.md) 의 기본 이미지 절차를 먼저 한다 |
| `infra/k8s/` 매니페스트 | `kubectl apply -k infra/k8s/overlays/<c>` → `smoke.sh <c>` → ArgoCD 스냅샷 갱신: `infra/cicd/argocd/build-snapshot.sh` 후 Sync |
| prod `catalog-search-service` | Deployment 가 아니라 **Rollout** 이다. 파드 템플릿을 바꾸면 카나리(20% → 50% → 100%, 약 90초)로 진행되고 분석에 실패하면 자동으로 되돌아간다 |
| 새 워크로드를 `ticketing` 에 추가 | 라벨 3종(`app.kubernetes.io/name`, `part-of: ticketing`, `component`)·고정 태그·requests/limits 가 없으면 **Gatekeeper 가 거부**한다. 다른 파드와 통신하려면 **CiliumNetworkPolicy 를 추가**해야 한다(기본 차단) |
| 한 번에 전부 점검 | `infra/cicd/pipeline.sh --dry-run` — 빌드, 테스트, 이미지, Trivy 검사까지 하고 푸시는 하지 않는다. CRITICAL 이 1건이라도 있으면 멈춘다. HIGH 까지 막으려면 `TRIVY_SEVERITY=HIGH,CRITICAL` |

## 7. 문서 지도

| 알고 싶은 것 | 문서 |
|---|---|
| **역할별로 무엇부터 읽을지**(장애 대처는 4번) | [`docs/guide/`](./docs/guide/README.md) |
| 지금 어디까지 됐고 수치가 얼마인지 | [`PROGRESS.md`](./PROGRESS.md) |
| 주소·포트·이름의 기준 | [`CONTRACTS.md`](./CONTRACTS.md) → [`docs/platform-contract.md`](./docs/platform-contract.md) |
| 겪은 문제와 해결 | [`docs/troubleshooting/README.md`](./docs/troubleshooting/README.md), [`minor-and-process.md`](./docs/troubleshooting/minor-and-process.md) |
| **남은 문제와 다음 할 일** | [`docs/open-issues.md`](./docs/open-issues.md) |
| 재기동 · 복원 훈련 자동화 | [`infra/ops/`](./infra/ops/README.md) |
| 결제 도중 끊긴 주문을 확인하고 정리하는 법 | [`sre/runbooks/interrupted-orders.md`](./sre/runbooks/interrupted-orders.md) |
| 알려진 한계와 현재 상태 | [`docs/known-limitations.md`](./docs/known-limitations.md) |
| 원리부터 배우기 (학부 4학년 수준) | [`edudoc/README.md`](./edudoc/README.md), 슬라이드 `edudoc/slides/` |
| 영역별 상세 | [`infra/cluster`](./infra/cluster/README.md) · [`infra/data-ha`](./infra/data-ha/README.md) · [`infra/k8s`](./infra/k8s/README.md) · [`infra/cicd`](./infra/cicd/README.md) · [`secops`](./secops/README.md) · [`services`](./services/README.md) |
| 실행 로그 원본 | `docs/evidence/` |

## 8. 주의사항

0. **호스트(MacBook)를 재우지 않는다.** 덮개를 닫으면 VM 9대가 시계째 얼고, 깨어난 뒤 노드 NotReady·파드 축출·Vault 봉인·PG 복제 분기·Redis 페일오버·시계 685초 지연이 한꺼번에 온다(TS-046~052, 런북 `sre/runbooks/2026-12-04-host-sleep.md`). 장시간 작업 전 `infra/cluster/scripts/host-awake.sh start` 와 전원 연결을 확인하고, 깨어났다면 §2 "다시 켠 뒤" 절차를 따른다.
1. **같은 태그로 이미지를 다시 푸시하지 않는다.** 노드가 캐시된 옛 이미지를 계속 쓴다(TS-020, TS-033). 항상 새 태그.
2. **비밀은 저장소에 없다.** SSH 키·IP 는 `infra/cluster/.state/`, kubeconfig 는 `infra/cluster/kubeconfig/`, Vault 키·토큰과 Terraform state 는 `secops/` 아래 gitignore 경로. 이 폴더들을 지우면 클러스터에 접속할 방법이 사라진다. **이 파일들은 백업되어 있지 않다.**
3. **실습 환경이라 타협한 설정**이 있다: 레지스트리 평문 HTTP, dev PostgreSQL NodePort 30532 개방, Gatekeeper 웹훅 fail-open, Vault 키 단일 파일 보관, ArgoCD HTTP 30080 개방. 외부 네트워크에 노출하지 말 것.
4. **기존 `macprod-*` VM 은 다른 프로젝트 것**이다. 이 저장소의 스크립트는 건드리지 않는다.
5. 부하를 걸 때는 호스트 CPU(16코어)를 VM 36 vCPU 와 나눠 쓴다는 점을 기억한다. `stop.sh dev` 로 dev 를 내리면 prod 에 여유가 생긴다.
6. 코드는 GitHub `main` 에 있지만, ArgoCD 는 아직 **클러스터 안의 Git 스냅샷**(`gitsnap`)을 소스로 쓴다. 그래서 `main` 에 병합해도 배포되지 않는다. GitHub 로 바꾸는 절차는 `infra/cicd/README.md` §2.

## 부하·카오스 실험 (Phase 5)

준비된 스크립트는 `sre/` 에 있다. 실행 래퍼는 확인 변수가 없으면 계획만 출력하고 멈춘다.

```bash
sre/scripts/preflight.sh                                  # 사전 점검
# 주의: run-load.sh 에는 메모리 85% 자동 중단이 없다(loadgen.sh 에만 있다). 워커 메모리를 보면서 돌린다
CONFIRM_LOAD=yes sre/scripts/run-load.sh 02               # 부하 (01~05). 결과는 sre/reports/raw/
sre/scripts/verify-invariants.sh --cluster prod --event <eventId> --sku VIP --initial <재고>   # 초과판매·중복결제·원장 대조
CONFIRM_CHAOS=yes sre/scripts/measure-mttr.sh <실험>       # 카오스 + 복구 시간 측정 (사용법은 sre/README.md)
```

- **prod 에 실제로 장애를 일으킨다.** 끝나면 `smoke.sh prod` 와 `verify.sh prod` 로 원상복구를 확인할 것. 2026-12-04 결과와 해석은 [`sre/reports/README.md`](./sre/reports/README.md).
- Chaos Mesh 2.8.9 가 prod `chaos-mesh` NS 에 **설치된 채로 남아 있고**, `ticketing`·`data` NS 에 `chaos-mesh.org/inject=enabled` 어노테이션이 붙어 있다. 지우려면 `helm --kubeconfig $K/prod.yaml -n chaos-mesh uninstall chaos-mesh` 후 두 NS 의 어노테이션 제거.
- 여러 파드로 거는 부하는 `sre/scripts/loadgen.sh` 를 쓴다. 워커 메모리가 85% 에 닿으면 스스로 멈춘다(TS-143).

## 참고: 쓰지 않는 것과 더 볼 곳

- 관측의 상세 사용법(대시보드별 의미, 주문 1건을 추적·로그·지표로 따라가는 스크립트 `observability/scripts/trace-one-order.sh`)은 [`observability/README.md`](./observability/README.md).
- `staging` 클러스터 — `full` 프로필 전용이며 한 번도 띄운 적 없다.
