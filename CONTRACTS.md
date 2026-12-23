# 📜 CONTRACTS.md — 계약 진입점 (Single Source of Truth Index)

> ⚠️ **모든 에이전트(`.claude/agents/*`)는 작업 전에 이 문서와 [`docs/platform-contract.md`](./docs/platform-contract.md)를 먼저 읽는다.**
> 2026-12-04 사용자 결정: **원격 구현(7개 MSA + 자체 Tart 클러스터 `infra/cluster`, `core` 프로필)** 을 기준 설계로 채택했다.
> 이전 초안(4개 서비스 · `IaC_apple_sillicon` 클러스터 재사용 · `hyperscale`/`data-ha` NS)은 **폐기**되었다.
> 에이전트 정의 파일에 옛 이름이 남아 있으면 **아래 §2 매핑표가 우선**한다.

---

## 1. 계약 계층

```mermaid
flowchart LR
    C["CONTRACTS.md\n(진입점 · 이름 매핑 · Phase 3~6 확장 계약)"] --> P["docs/platform-contract.md\n(Phase 0~2 고정값: 노드·CIDR·NS·포트·토픽·API·Redis 키)"]
    P --> I["infra/cluster · infra/data-ha · infra/k8s"]
    P --> S["services/ (7 MSA + common)"]
    C --> X["secops/ · observability/ · sre/ · portfolio/"]
```

- **Phase 0~2 값(노드 스펙, CIDR, 네임스페이스, 서비스 포트, DB/롤, Kafka 토픽, API, Redis 키)** → [`docs/platform-contract.md`](./docs/platform-contract.md) 가 유일한 기준.
- **Phase 3~6 확장 값(플랫폼 크로스 클러스터 NodePort 접점, 관측/보안 NS, 라벨, 보안 기준)** → 본 문서 §3~§5.
- 값 변경은 메인 세션(사용자 승인)을 거쳐 문서를 먼저 고친 뒤 코드를 맞춘다.

## 2. 옛 초안 → 현재 구현 이름 매핑

| 옛 초안 (폐기) | 현재 (기준) |
|---|---|
| 4개 서비스 (`edge-gateway`, `catalog-search-service`, `order-tx-service`, `settlement-worker`) | **7개**: `edge-gateway`, `queue-service`, `catalog-search-service`, `inventory-lock-service`, `order-payment-service`, `settlement-ledger-service`, `notification-audit-worker` |
| NS `hyperscale` / `data-ha` | NS **`ticketing`** / **`data`** |
| `cnpg-pg-rw` / `cnpg-pg-ro` (`data-ha`) | **`pg-main-rw.data.svc:5432`** / **`pg-main-ro.data.svc:5432`** |
| `redis-ha:26379` | **`redis-sentinel.data.svc:26379`** (master `mymaster`) |
| `kafka-ha:9092` | **`kafka-main-kafka-bootstrap.data.svc:9092`** |
| 토픽 `order.paid`, `payment.failed`, `order.paid.dlq`, `audit.events` | 계약 §5의 13개 토픽 (`order.created`, `order.paid`, `payment.failed`, `inventory.released`, `ledger.posted` + `.retry`/`.dlq`) |
| 서비스 포트 `8080~8083` | 서비스 `8080` / 관리(Actuator) `8081` (edge: Nginx `8443`/`8080` → SCG `8081`, 관리 `9090`) |
| kubeconfig `IaC_apple_sillicon/kubeconfig/*.yaml` | **`infra/cluster/kubeconfig/<cluster>.yaml`** (Git 제외) |
| `platform` 기존 Prometheus/Grafana/Loki/Jenkins/ArgoCD/Harbor **재사용** | 기반 스택이 **없다**. `platform` 클러스터에 본 프로젝트가 **신규 1회 설치**한다(중복 설치 금지 원칙은 "한 번만 설치"로 유지). |
| 라벨 `app.kubernetes.io/part-of: hyperscale` | `app.kubernetes.io/part-of: ticketing` |

## 3. 클러스터 배치 (profile `core` = platform + dev + prod, `staging` 은 `full` 에서만)

| 클러스터 | 노드 (vCPU/RAM) | 설치 대상 |
|---|---|---|
| **`platform`** | cp 2C/3G + w×2 4C/8G | `backup`(S3 백업 스토어: SeaweedFS — MinIO 이미지 수급 불가로 교체, TS-013) · `registry`(이미지 레지스트리) · `monitoring`(kube-prometheus-stack: Prometheus·Grafana·AlertManager, Loki) · `observability`(Tempo · OTel Collector · Scouter Server) · `argocd` · `vault` |
| **`dev`** | cp 2C/3G + w×1 4C/10G | `data`(경량) · `ticketing`(replicas 1) · `trivy-system` |
| **`prod`** | cp 2C/3G + w×3 6C/12G | `data`(HA) · `ticketing` · `gatekeeper-system` · `trivy-system` · `argo-rollouts` · `chaos-mesh` |

메모리 `limits` 예산은 `kubectl top nodes` 실측(`PROGRESS.md` §2)을 기준으로 하며, 노드 Allocatable 의 80% 를 넘는 `requests` 합계를 만들지 않는다.

## 4. `platform` 크로스 클러스터 접점 — 고정 NodePort (`192.168.67.28` = platform-w1)

> 2026-12-04 변경: 기존 "LB-IPAM 고정 VIP(`192.168.67.200~208`)" 방식은 폐기. 이 호스트의 Tart Softnet 이 DHCP 로 받지 않은 IP(VIP)를 차단해 호스트·타 클러스터에서 도달 불가였고, NodePort 는 도달 가능함을 실측했다
> ([TS-011](./docs/troubleshooting/README.md#ts-011--loadbalancer-vip-가-닿지-않음-ts-009-의-예고된-후속), [`lb-vip-vs-nodeport.txt`](./docs/evidence/phase0/lb-vip-vs-nodeport.txt)).
> Cilium LB-IPAM 풀/L2 정책은 Softnet 이 없는 환경용으로 유지하되 **이 호스트에서는 사용하지 않는다.**
> NodePort 는 모든 platform 노드에서 열리므로 `.27/.28/.29` 어느 쪽으로도 접근되지만, 계약상 접점은 `192.168.67.28`(platform-w1)로 고정한다. 노드 IP(DHCP)가 바뀌면 `status.sh` 의 IP drift 검사가 감지한다.

다른 클러스터의 워크로드와 호스트(k6 등)는 아래 **고정 NodePort** 로 platform 서비스에 접근한다.

| 서비스 | NodePort | 접점 |
|---|---|---|
| 이미지 레지스트리 (`registry`) — 이미지 경로 `192.168.67.28:30500/ticketing/<svc>:<ver>` | 30500 | `192.168.67.28:30500` |
| S3 백업 스토어 (`backup` · SeaweedFS, 리소스명 `minio`) | 30900 | `192.168.67.28:30900` |
| OTel Collector (`observability`) gRPC / HTTP | 30317 / 30318 | `192.168.67.28:30317` / `:30318` |
| Scouter Server (`observability`) TCP+UDP | 30610 | `192.168.67.28:30610` |
| Grafana (`monitoring`) | 30300 | `192.168.67.28:30300` |
| Prometheus (`monitoring`, remote-write receiver) | 30909 | `192.168.67.28:30909` |
| Loki (`monitoring`) | 30310 | `192.168.67.28:30310` |
| ArgoCD server (`argocd`) HTTPS | 30443 | `192.168.67.28:30443` |
| ArgoCD server (`argocd`) HTTP — 차트 기본값으로 열려 있음. **계약상 사용 금지**(닫는 것이 권고, Gate 3 지적) | 30080 | `192.168.67.28:30080` |
| Vault (`vault`) — **TLS**(자체 CA, CA 는 git 밖 `secops/vault/.state/tls/ca.crt`) | 30820 | `https://192.168.67.28:30820` |

- edge-gateway(`ticketing`, dev/prod) 외부 접점: NodePort **HTTPS 30843 / HTTP 30880** (ArgoCD 30443 과 혼동 방지; 클러스터가 달라 충돌은 없음).
- **dev PostgreSQL → Vault 접점**: dev `data/pg-main-vault-nodeport` NodePort **30532**(`dev-w1:30532`, primary 한정). platform 의 Vault 가 dev PG 에 동적 계정을 만들기 위한 통로다. 네트워크 정책이 소스를 platform 노드 3대(`192.168.67.27~29`)로 한정한다(`secops/policies/cilium-data/dev/40-postgres-vault-nodeport.yaml`). 그 뒤의 방어는 scram 인증·TLS 다(`secops/README.md` §4).
- 노드 containerd 는 `192.168.67.28:30500` 을 plain HTTP 로 pull 한다(`/etc/containerd/certs.d/192.168.67.28:30500/hosts.toml`, Ansible `platform_registry`).

- Vault 경로: `database/creds/ticketing-rw`, `database/creds/ticketing-ro`(현재 `catalog` DB 에만 구성), `secret/data/ticketing/jwt`(미구성).
- 카나리 분석 Job 라벨 `app.kubernetes.io/name: catalog-canary-probe` 는 Cilium 정책(`20-argo-rollouts-analysis`)이 참조하는 계약이다.
- Grafana Datasource 는 `isDefault: true` 를 Prometheus 하나에만 둔다(중복 금지).

## 5. 보안 · 라벨 기준 (Gatekeeper 가 검사하는 것은 필수 라벨 · 이미지 태그 · privileged 뿐이다)

- 필수 라벨: `app.kubernetes.io/name`, `app.kubernetes.io/part-of: ticketing`, `app.kubernetes.io/component`.
- `runAsNonRoot: true`, UID `10001`(앱), `readOnlyRootFilesystem`, `drop: [ALL]`, `requests`/`limits` 필수, `:latest` 금지.
- `CiliumNetworkPolicy` 는 Ingress + Egress(`kube-dns :53` 포함) 양방향 선언.
- 평문 시크릿 커밋 금지(`infra/cluster/.state/`, `kubeconfig/` 는 `.gitignore`).
