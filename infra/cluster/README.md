# infra/cluster — Apple Silicon 멀티클러스터 프로비저닝

Tart VM(Ubuntu 24.04 arm64) → kubeadm(v1.35.11) → Cilium 1.20.5(kube-proxy replacement) → local-path / metrics-server 까지를
**macOS 호스트에서** 선언적·멱등적으로 구축한다. 값의 기준은 [`docs/platform-contract.md`](../../docs/platform-contract.md)이며,
이 디렉토리는 외부 레포 없이 **자체 완결**(self-contained)이다.

> 실행 환경 분리: `tart`, `ansible-playbook`, `kubectl`, `helm`은 모두 macOS 호스트에서 실행한다.
> VM 안에는 containerd/kubelet/Cilium과 Pod만 존재하며, SSH는 Ansible과 디버깅에만 쓴다.

## 토폴로지

```mermaid
flowchart TB
    subgraph HOST["macOS Host (M4 Max 128GB) - tart / ansible / helm / kubectl"]
        SCRIPTS["infra/cluster/scripts/*.sh"]
        STATE[".state/ (ssh key, ips.env, logs)"]
        KC["kubeconfig/&lt;cluster&gt;.yaml"]
    end
    subgraph NAT["Tart NAT 192.168.67.0/24 (vmnet shared)"]
        subgraph P["platform (id 1) pod 10.10/16 · LB .200-209"]
            pcp["platform-cp"] --- pw["platform-w1..2"]
        end
        subgraph D["dev (id 2) pod 10.20/16 · LB .210-219"]
            dcp["dev-cp"] --- dw["dev-w1"]
        end
        subgraph PR["prod (id 4) pod 10.40/16 · LB .230-249"]
            prcp["prod-cp"] --- prw["prod-w1..3"]
        end
        subgraph S["staging (id 3, profile=full) pod 10.30/16 · LB .220-229"]
            scp["staging-cp"] --- sw["staging-w1"]
        end
    end
    SCRIPTS -- "tart / ssh / ansible" --> NAT
    SCRIPTS --> STATE
    SCRIPTS -- "kubectl / helm :6443" --> KC --> NAT
```

## 실행 순서

```mermaid
sequenceDiagram
    autonumber
    participant U as 사용자(macOS)
    participant T as tart
    participant A as ansible
    participant K as kubectl/helm
    U->>U: 00-preflight.sh (Darwin arm64, CLI, RAM 예산)
    U->>T: 01-vms-up.sh (clone/set/run --no-graphics, tart ip --wait)
    U->>T: 02-ssh-bootstrap.sh (전용 키 설치 expect+ssh-copy-id, ips.env, hosts.ini)
    U->>A: 03-k8s-bootstrap.sh (common → containerd → kube_packages → kubeadm init/join)
    A-->>U: kubeconfig/&lt;cluster&gt;.yaml (context=클러스터명)
    U->>K: 04-cilium.sh (helm Cilium + LB-IPAM pool + L2 policy)
    U->>K: 05-addons.sh (local-path, metrics-server + CSR 승인)
```

한 번에 실행: `scripts/up.sh [core|full]` (기본 `core`).

## 용량표 (계약 §1 기준, `clusters.conf` / `networks.conf`)

| Cluster | 노드 | vCPU | RAM | Disk | profile |
|---|---|---|---|---|---|
| platform | cp + w×2 | 2 / 4 | 3G / 8G | 40G / 80G | core |
| dev | cp + w×1 | 2 / 4 | 3G / 10G | 40G / 60G | core |
| prod | cp + w×3 | 2 / 6 | 3G / 12G | 40G / 80G | core |
| staging | cp + w×1 | 2 / 4 | 3G / 6G | 40G / 60G | full 만 |
| **core 합계** | 9 VM | 36 | **71G** | | 71 + 호스트 예비 24 = 95G <= 128G |
| **full 합계** | 11 VM | 42 | **80G** | | 80 + 24 = 104G <= 128G |

`00-preflight.sh`는 `sysctl -n hw.memsize`로 물리 RAM을 읽고 `VM RAM 합 + HOST_RESERVE_GB(24) > 물리 RAM`이면 실패한다.
`full`도 24GB 여유가 남지만, CPU 오버커밋(42 vCPU / 16코어) 때문에 부하 테스트 중에는 staging을 정지하는 것을 권장한다.

## 스크립트

| 스크립트 | 역할 |
|---|---|
| `00-preflight.sh [sel]` | OS/CLI/RAM 점검, 용량표 출력 |
| `01-vms-up.sh [sel]` | `tart clone`(없을 때만) → `tart set`(디스크는 증가만) → 백그라운드 headless 실행 → `tart ip --wait` |
| `02-ssh-bootstrap.sh [sel] [--accept-drift]` | 전용 ed25519 키(`.state/id_ed25519`) 설치, `ips.env`/`hosts.ini` 생성 |
| `03-k8s-bootstrap.sh [cluster\|all]` | Ansible `site.yml --limit <cluster>` 후 kubeconfig 회수 |
| `04-cilium.sh [cluster\|all]` | Cilium + `CiliumLoadBalancerIPPool`(`cilium.io/v2`) + `CiliumL2AnnouncementPolicy`(`cilium.io/v2alpha1`) |
| `05-addons.sh [cluster\|all]` | local-path(default SC) + metrics-server |
| `up.sh` / `status.sh` / `stop.sh` / `destroy.sh --yes` | 일괄 실행 / 상태·드리프트 / 정지 / 삭제 |

`sel` = `core` \| `full` \| `<cluster명>`. 모든 스크립트는 멱등이며 에러를 숨기지 않는다(`set -euo pipefail`, bash 3.2 호환).

### SSH 부트스트랩의 기본 자격증명

`ghcr.io/cirruslabs/ubuntu:24.04` 이미지는 **공개된 기본 계정 `admin` / `admin`** 을 가진다. `02`가 이 계정으로 한 번만 로그인해
전용 공개키를 설치하고, Ansible `common` 역할이 곧바로 `PasswordAuthentication no`
(`/etc/ssh/sshd_config.d/00-k8s-hardening.conf`)를 적용한다. 다른 비밀번호를 쓰는 이미지는 `SSH_BOOTSTRAP_PASSWORD`로 덮어쓴다.
개인 SSH 키는 사용하지 않으며, 생성된 키/IP/로그는 `.state/`(gitignore)에만 존재한다.

### metrics-server TLS 방식

`--kubelet-insecure-tls`를 **쓰지 않고** `serverTLSBootstrap: true` + CSR 승인 방식을 택했다.
kubelet이 `kubernetes.io/kubelet-serving` CSR을 올리면 `05-addons.sh`가 `system:node:*` 요청자의 Pending CSR을 승인한다
(랩 환경 절충: SAN 검증 없이 요청자 접두사만 확인). 노드를 추가하거나 인증서 갱신(약 1년) 후에는 `05-addons.sh`를 재실행한다.

### 버전/CRD 검증 메모 (2026-12-03 조회)

- Kubernetes: `dl.k8s.io/release/stable-1.35.txt` = `v1.35.11`, apt 패키지 `1.35.11-1.1` (kubelet/kubeadm/kubectl `apt-mark hold`).
- pause 이미지 `registry.k8s.io/pause:3.10.1` = kubeadm v1.35.11 기본값.
- Cilium v1.20.5 소스 확인: `CiliumLoadBalancerIPPool`은 `cilium.io/v2`(storage version), `CiliumL2AnnouncementPolicy`는 `v2alpha1`에만 등록.
- local-path 헬퍼 Pod의 태그 없는 `busybox`(= `:latest`)는 `busybox:1.37.0`으로 치환해 적용한다.

## IP 드리프트 (중요)

kubeadm 인증서(apiserver SAN)와 kubeconfig, kubelet `--node-ip`는 **VM IP에 묶여 있다**. Tart의 기본 네트워크(macOS vmnet shared NAT)는
DHCP로 IP를 주며 임대(lease)는 MAC 기준으로 유지되지만(`/var/db/dhcpd_leases`), 오래 정지했거나 호스트 재부팅/네트워크 변경 시 바뀔 수 있다.
고정 IP를 강제할 수단은 Tart에 없다.

```mermaid
flowchart LR
    A["02: tart ip → .state/ips.env 기록"] --> B{"03/04/status/02 재실행"}
    B -- "현재 IP == 기록" --> OK["정상"]
    B -- "다름" --> W["!!! IP DRIFT 경고 + 03/04 중단"]
    W --> R1["완화: 같은 순서로 VM 재기동 후 재확인"]
    W --> R2["복구: destroy.sh --yes &lt;cluster&gt; → 01 → 02 → 03 → 04 → 05"]
```

완화책: (1) VM을 정지/재기동할 때 `01-vms-up.sh`의 파일 순서(cp → worker)를 유지하고 오래 방치하지 않는다.
(2) 재기동 후 반드시 `scripts/status.sh`로 `DRIFT` 열을 확인한다. (3) 드리프트가 났으면 먼저 `stop.sh` 후 `01-vms-up.sh` 로 다시 켜 본다. **`destroy.sh` 는 주문 데이터와 백업까지 지우므로 데이터가 필요 없을 때만 쓴다.** 그때는 재구축이 가장 확실하다
(`destroy.sh --yes <cluster>` 후 01→05). 데이터 보존이 필요하면 IP가 원복될 때까지 VM을 유지한다.
(4) LB-IPAM 풀(`192.168.67.200-249`)은 DHCP 범위와 겹치지 않도록 확인한다(겹치면 `/etc/bootpd.plist` 계열 설정에서 범위를 조정하는 것이 필요하며, 이 레포에서는 검증하지 않았다).

## 트러블슈팅

| 증상 | 원인 / 조치 |
|---|---|
| `RAM budget exceeded` | 프로파일 축소(`core`), 또는 단일 클러스터 `00-preflight.sh prod` |
| `tart ip` 타임아웃 | `.state/logs/<node>.log` 확인, `tart list`로 상태 확인 |
| 노드 `NotReady` | 정상: 04(Cilium) 전까지 CNI 없음 |
| `kubeadm init` 중간 실패 후 재실행 시 건너뜀 | `/etc/kubernetes/admin.conf`가 이미 있으면 skip. 해당 VM에서 `sudo kubeadm reset -f` 후 재실행 |
| `kubectl top` 실패 | 05의 CSR 승인 대기. `kubectl get csr` 확인 후 05 재실행 |
| 메모리 압박/스왑 급증(호스트) | **prod 부하 테스트 전 dev 정지**: `scripts/stop.sh dev` (복구: `01-vms-up.sh dev` → `status.sh`). 필요 시 platform도 정지 |
| LB IP가 외부에서 응답 없음 | `kubectl get ciliuml2announcementpolicies`, L2 policy `interfaces` 정규식이 VM NIC 이름과 맞는지 확인 |

## 디렉토리

```
infra/cluster/
├── clusters.conf        노드 표 (name cluster role vcpu mem_gb disk_gb profile)
├── networks.conf        클러스터별 id / CIDR / LB 풀
├── scripts/             lib.sh, 00~05, up/status/stop/destroy
├── ansible/             ansible.cfg, site.yml, group_vars, roles/{common,containerd,kube_packages,control_plane,worker}
├── helm-values/         cilium-common.yaml
├── manifests/           lb-ippool.yaml.tpl, l2-announcement-policy.yaml
├── .state/              (gitignore) ssh key, ips.env, logs
└── kubeconfig/          (gitignore) <cluster>.yaml
```
