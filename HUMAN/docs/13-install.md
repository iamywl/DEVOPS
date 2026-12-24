# 13. 빈 맥에서 처음부터 설치하기

> 저장소만 받은 상태에서 서비스가 돌 때까지의 순서다. **이미 만들어져 있고 꺼져만 있다면 이 글이 아니라 `resume.yml` 을 쓴다**([`HOWTOUSE.md`](../../HOWTOUSE.md) §2).

**순서가 중요하다.** 뒤의 것이 앞의 것을 필요로 한다. 특히 이미지와 카나리 도구는 prod 서비스보다 먼저 있어야 한다.

```mermaid
flowchart LR
  A["1. 준비물"] --> B["2. 클러스터 3개"] --> C["3. 저장소와<br/>이미지"] --> D["4. 데이터 계층"] --> E["5. 카나리 도구"] --> F["6. 서비스"] --> G["7. 보안 · 관측 ·<br/>GitOps"] --> H["8. 확인"]
  classDef easy fill:#d5f5e3,stroke:#1e8449,color:#1f2933
  classDef care fill:#fdebd0,stroke:#b9770e,color:#1f2933
  class A,B,D easy
  class C,E,F,G care
```

> **먼저 알아 둘 것**: 각 단계는 따로따로 실행해 확인했지만, **빈 맥에서 처음부터 끝까지 한 번에 해 본 적은 없다.** 아래 순서는 스크립트와 매니페스트가 서로 무엇을 필요로 하는지 읽고 맞춘 것이다. "추정"이라고 적은 명령은 실행 기록을 찾지 못했다.

## 1. 준비물

| 필요한 것 | 이유 |
|---|---|
| Apple Silicon 맥, 메모리 128GB | VM 71GB 와 맥이 쓸 24GB. 부족하면 스크립트가 시작 전에 멈춘다 |
| 빈 디스크 | VM 디스크는 합쳐서 최대 580GB 까지 커질 수 있다. 처음부터 다 쓰지는 않는다 |
| 인터넷 | OS 이미지, 쿠버네티스, 차트, 라이브러리를 받는다 |
| `tart` `softnet` `ansible` `kubectl` `helm` `jq` `expect` | 2단계 |
| Docker Desktop, JDK 21, `crane` | 3단계. `crane` 이 `~/go/bin` 에 있으면 `export PATH=$HOME/go/bin:$PATH` |
| `terraform` `trivy` `kubectl-argo-rollouts` `argocd` | 5단계 이후 |

확인한 버전은 `HOWTOUSE.md` §1 에 있다. `softnet` 이 없으면 VM 끼리 통신하지 못한다(TS-009).

새 맥의 zsh 는 명령 뒤의 `# 설명` 을 명령으로 읽는다. 아래 명령을 붙여 넣기 전에 한 번 실행한다.

```bash
setopt interactive_comments
```

## 2. 클러스터 3개

**VM 만 먼저 만들고 주소를 확인한다.** 이 저장소에는 `platform-w1` 의 주소 `192.168.67.28` 이 여러 곳에 적혀 있다. 주소는 맥이 나눠 주므로 다를 수 있고(TS-004), 이미지 저장소 주소는 쿠버네티스를 깔 때 노드마다 들어가서 나중에 바꾸면 일이 커진다.

```bash
infra/cluster/scripts/00-preflight.sh core     # 점검만 한다
infra/cluster/scripts/01-vms-up.sh core        # VM 9대만 만든다
tart ip platform-w1                            # 192.168.67.28 이어야 한다
```

다르면 여기서 멈추고 `infra/cluster/networks.conf` 와 적힌 주소를 모두 바꾼다. 다른 노드의 주소(`.27`~`.33`)도 함께 본다.

```bash
grep -rl '192\.168\.67' infra secops observability sre services
```

```bash
infra/cluster/scripts/up.sh core               # 쿠버네티스 + 네트워크까지. 전체 20~30분
infra/cluster/scripts/status.sh core
```

중간에 실패하면 같은 명령을 다시 실행한다. **정상**: 노드 9개가 모두 `Ready`, `DRIFT` 가 모두 `-`.

이제 접속 정보가 `infra/cluster/kubeconfig/` 와 `infra/cluster/.state/` 에 생겼다. Git 에 올라가지 않고 백업도 없으니 지우지 않는다.

```bash
export K=infra/cluster/kubeconfig
```

## 3. 저장소와 이미지

```bash
kubectl --kubeconfig $K/platform.yaml apply -f infra/cicd/registry/registry.yaml
kubectl --kubeconfig $K/platform.yaml -n registry rollout status deploy/registry
```

**서비스 이미지 7개**. 태그는 `infra/k8s/overlays/` 의 `newTag` 와 같아야 한다. 아래는 2026-12-24 의 값이다.

```bash
(cd services && ./build-base.sh)               # 기본 이미지. 없을 때만 외부에서 받는다
BUILD=1 infra/cicd/push-images.sh 0.2.11 queue-service catalog-search-service settlement-ledger-service notification-audit-worker
BUILD=1 infra/cicd/push-images.sh 0.2.13 edge-gateway
BUILD=1 infra/cicd/push-images.sh 0.2.15 order-payment-service
BUILD=1 infra/cicd/push-images.sh 0.2.14 inventory-lock-service
```

**Nginx 이미지**도 필요하다. 게이트웨이 파드 안에 함께 들어가는데 위 스크립트가 만들지 않는다. 빠뜨리면 게이트웨이가 뜨지 않는다.

```bash
T=192.168.67.28:30500/ticketing/nginx-edge:1.31.7-alpine3.24-b1
docker build -t $T secops/images/nginx-edge
docker save $T -o /tmp/nginx-edge.tar && crane push --insecure /tmp/nginx-edge.tar $T
```

## 4. 데이터 계층

`platform` 을 먼저 한다. prod 의 백업 비밀번호를 거기서 가져온다.

```bash
infra/data-ha/scripts/deploy.sh platform
infra/data-ha/scripts/deploy.sh dev  && infra/data-ha/scripts/verify.sh dev
infra/data-ha/scripts/deploy.sh prod && infra/data-ha/scripts/verify.sh prod
```

비밀번호는 이 스크립트가 무작위로 만들어 클러스터에만 넣는다. **정상**: `RESULT PASS`.

## 5. 카나리 도구

prod 매니페스트에는 `Rollout` 이라는 종류가 들어 있다. 이것을 아는 도구를 먼저 깔지 않으면 6단계가 실패한다. dev 에는 필요 없다.

```bash
helm repo add argo https://argoproj.github.io/argo-helm
helm upgrade --install argo-rollouts argo/argo-rollouts --version 2.43.12 -n argo-rollouts --create-namespace \
  -f infra/cicd/argo-rollouts/values.yaml --kubeconfig $K/prod.yaml
```

## 6. 서비스

```bash
for c in dev prod; do
  KUBECONFIG=$K/$c.yaml infra/k8s/scripts/create-edge-tls.sh
  kubectl --kubeconfig $K/$c.yaml apply -k infra/k8s/overlays/$c
  kubectl --kubeconfig $K/$c.yaml -n ticketing wait --for=condition=Available deploy --all --timeout=10m
done
kubectl argo rollouts status catalog-search-service -n ticketing --kubeconfig $K/prod.yaml
infra/k8s/scripts/smoke.sh dev
infra/k8s/scripts/smoke.sh prod
```

> **주의**: `smoke.sh` 는 `evt-1001/VIP` 의 재고와 판매 수를 100석, 0장으로 되돌린다. 처음 설치할 때는 괜찮지만 **판매 중에는 실행하지 않는다.** 이미 판 좌석이 다시 팔린다. 7단계의 `apply-data.sh` 도 이것을 부른다.

표는 각 서비스가 뜨면서 스스로 만든다. 공연 3개도 함께 들어간다. **재고와 단가는 비어 있다.** `smoke.sh` 가 `evt-1001/VIP` 를 100석으로 등록하므로, 돌리고 나면 그 좌석을 주문해 볼 수 있다. 다른 좌석은 [내부 API](./01-api.md#내부-api)로 등록한다.

**여기까지 하면 서비스가 돈다.** 아래는 지키고 지켜보는 장치다.

## 7. 보안, 관측, GitOps

순서대로 한다. 각 줄의 자세한 설명은 링크한 문서에 있다.

### 보안 ([`secops`](../../secops/README.md) §6)

```bash
terraform -chdir=secops/terraform init && terraform -chdir=secops/terraform plan   # 먼저 읽어 본다
terraform -chdir=secops/terraform apply
trivy image --download-db-only && trivy image --download-java-db-only   # 없으면 다음 줄이 Trivy 에서 멈춘다
(cd secops/ansible && ansible-playbook playbooks/site.yml)
```

네트워크 정책은 **허용을 먼저, 차단을 마지막에** 넣는다. 거꾸로 하면 서비스가 끊긴다. dev 에서 통과한 뒤 prod 에 한다.

```bash
c=dev
kubectl --kubeconfig $K/$c.yaml apply $(ls secops/policies/cilium/[12]*.yaml | sed 's/^/-f /')
kubectl --kubeconfig $K/$c.yaml apply -f secops/policies/cilium/00-default-deny-all.yaml
infra/k8s/scripts/smoke.sh $c
secops/policies/cilium-data/apply-data.sh $c      # 실패하면 스스로 되돌린다
secops/policies/tests/netpol-verify.sh $c
```

위의 첫 `kubectl` 두 줄은 `secops/README.md` 의 적용 순서를 명령으로 옮긴 것이다(추정). Ansible 은 이미 설치된 곳에서 다시 돌리는 것만 확인했다.

### 관측 ([`observability`](../../observability/README.md) §6)

차트 저장소는 스크립트가 더해 주지 않는다. Scouter 이미지도 직접 만든다. 태그는 `scouter-server.yaml` 의 `image` 와 같게 한다.

```bash
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm repo add grafana https://grafana.github.io/helm-charts
helm repo add open-telemetry https://open-telemetry.github.io/opentelemetry-helm-charts
observability/platform/install-platform.sh
S=192.168.67.28:30500/observability/scouter-server:2.21.3-3
docker build -t $S observability/scouter
docker save $S -o /tmp/scouter.tar && crane push --insecure /tmp/scouter.tar $S
kubectl --kubeconfig $K/platform.yaml apply -f observability/scouter/scouter-server.yaml
for c in dev prod; do observability/workload/install-workload.sh $c; done
```

이어서 `observability/README.md` §6 의 정책, 규칙, 대시보드 명령을 실행한다. **`observability/policies/` 를 빠뜨리면** 7단계의 차단 정책이 지표와 추적을 막는다.

### GitOps ([`infra/cicd`](../../infra/cicd/README.md) §2)

```bash
helm upgrade --install argocd argo/argo-cd --version 10.20.4 -n argocd --create-namespace \
  -f infra/cicd/argocd/values.yaml --kubeconfig $K/platform.yaml       # 추정: 기록된 버전과 값 파일로 적었다
infra/cicd/argocd/register-cluster.sh dev
infra/cicd/argocd/register-cluster.sh prod
infra/cicd/argocd/build-snapshot.sh
kubectl --kubeconfig $K/platform.yaml apply -k infra/cicd/argocd/apps/overlays/snapshot
```

앱을 등록한 뒤 **Sync 하기 전에 차이를 본다.** 추적 표시 말고 다른 차이가 있으면 멈춘다.

## 8. 확인

| 확인 | 명령 | 정상 |
|---|---|---|
| 노드 | `infra/cluster/scripts/status.sh core` | 9개 `Ready` |
| 데이터 | `infra/data-ha/scripts/verify.sh prod` | `RESULT PASS` |
| 서비스 | `infra/k8s/scripts/smoke.sh prod` (**판매 전에만.** 재고를 되돌린다) | `RESULT PASS` |
| 정책 | `secops/policies/tests/netpol-verify.sh prod` | 모두 PASS |
| 바깥에서 | `curl -k https://192.168.67.33:30843/api/catalog/events` | 공연 3개 |
| 화면 | `http://192.168.67.28:30300` | Grafana 가 열린다 |

## 막히면

| 증상 | 원인 | 기록 |
|---|---|---|
| 메모리가 부족하다고 멈춘다 | `core` 에 95GB 가 필요하다 | [`infra/cluster`](../../infra/cluster/README.md) |
| 워커가 5분 넘게 합류하지 못한다 | `softnet` 이 없다 | TS-009 |
| 노드가 `NotReady` 다 | 네트워크 설치 전이면 정상이다 | [`infra/cluster`](../../infra/cluster/README.md) |
| 이미지를 못 받는다 | 태그가 다르거나 올리지 않았다 | TS-015 · 020 |
| `no matches for kind "Rollout"` | 5단계를 건너뛰었다 | — |
| `docker push` 가 안 된다 | `crane` 을 쓴다 | TS-015 |
| 정책을 넣자 서비스가 끊겼다 | 허용 정책이 빠졌다 | TS-021 · 094 |
| 파드가 더 뜨지 않는다 | 쿼터에 걸렸다 | TS-136 |

## 되돌리기

`infra/cluster/scripts/stop.sh core` 는 끄기만 한다. `destroy.sh --yes core` 는 **주문 데이터와 백업까지 지우고 되돌릴 수 없다.** 백업이 같은 맥의 VM 안에 있기 때문이다.
