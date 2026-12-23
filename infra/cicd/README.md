# infra/cicd — GitOps · 점진 배포(Argo Rollouts) · CI 파이프라인

> **지금(2026-12-23)**: 서비스 이미지 7개는 Trivy **CRITICAL 0 · HIGH 0** 이고, 이미지는 [로컬 기본 이미지](../../services/README.md)로 빌드한다. 카나리 롤백은 최근 6.4~9.6초다([E2](../../sre/reports/e2-canary-delay-0.2.13/README.md)). 코드는 GitHub `main` 에 있지만 ArgoCD 는 아직 클러스터 안의 `gitsnap` 을 본다. 아래는 처음 만든 날의 기록이다.

## 결론 (2026-12-04 실측)

| 항목 | 결과 | 증빙 |
|---|---|---|
| **정상 카나리** (prod `catalog-search-service`, 20% → 50% → 100%) | 2회 승격 성공, **87.4 s / 93.8 s**, 그동안 게이트웨이 `GET /api/catalog/events` 173건 중 비-200 **0건** | `docs/evidence/phase3/cicd/drill-normal-run1-*`, `drill-normal-run2-restore-*` |
| **불량 카나리 자동 롤백** | 5회 모두 자동 abort. 불량 배포 → 분석 실패 **19.4 ~ 20.4 s**, 분석 실패 → 카나리 파드 제거(복귀) **0.8 s**(폴링 해상도 내), 배포 → 복귀 완료 **20.2 ~ 21.5 s** (계획 목표 60 s 이내) | 아래 "롤백 실측" 표 |
| **ArgoCD** (platform, NodePort 30443) | `ticketing-dev`·`ticketing-prod` 모두 **Synced & Healthy** (클러스터 내부 임시 Git 소스 기준), prod 의 Rollout 도 `Healthy` 로 표시. 수동 Sync, 자동 Sync/prune/selfHeal 없음 | `argocd-sync-dev-prod.log`, `argocd-drift-demo.log` |
| **CI 파이프라인** (`pipeline.sh`) | lint·build(단위 35)·test(통합 23)·image(7)는 PASS, **Trivy 에서 CRITICAL 14건으로 FAIL (정상 동작)** → push/propose 는 실행되지 않음 | `pipeline-run2-dry-run-FAILED-trivy.log` |
| 한계 (숨기지 않음) | 트래픽 분할이 **파드 수 비율**(서비스 메시 없음), 분석 지표는 **job 프로브**(Prometheus 는 Phase 4), GitHub 소스 Sync 는 **미수행** | 아래 각 절 |

```mermaid
flowchart LR
    DEV(["개발자"]) -->|"git push (승인 후)"| GH[("GitHub main")]
    SNAP[("임시: 클러스터 내부 gitsnap\n작업 트리 스냅샷")]
    GH -.->|"전환 시 repoURL 만 교체"| ARGO
    SNAP -->|"smart HTTP"| ARGO["ArgoCD (platform)\n수동 Sync"]
    ARGO -->|"SA 토큰, ticketing NS 한정"| DEVC["dev: Deployment"]
    ARGO -->|"SA 토큰, ticketing NS 한정"| RO["prod: Rollout + AnalysisTemplate"]
    RO --> CTRL["argo-rollouts 컨트롤러 (prod)"]
    CTRL -->|"카나리 파드 → job 프로브"| AN{"분석 통과?"}
    AN -->|"예"| PROMO["100% 승격"]
    AN -->|"아니오"| ABORT["abort → 카나리 파드 제거\n(stable 유지)"]
```

**Figure 1** — GitOps 흐름. 점선은 아직 쓰지 않는 경로(GitHub 로는 아직 전환하지 않았다).

## 1. Argo Rollouts 카나리 (prod, `catalog-search-service`)

### 설계

```mermaid
stateDiagram-v2
    [*] --> Healthy: stable = 현재 리비전
    Healthy --> Step0: 파드 템플릿 변경 (새 리비전)
    Step0: step 0 — setWeight 20 (카나리 1 파드)
    Step0 --> Step1: 카나리 파드 Ready
    Step1: step 1 — pause 30s + 백그라운드 분석 시작 (5s 간격 job 프로브)
    Step1 --> Step2: 분석 통과 + 30s 경과
    Step2: step 2 — setWeight 50 (카나리 2 파드)
    Step2 --> Step3: 파드 Ready
    Step3: step 3 — pause 30s (분석 계속)
    Step3 --> Promote: 30s 경과
    Promote: 100% (stable 교체)
    Promote --> Healthy: 새 리비전이 stable
    Step1 --> Aborted: 분석 Failed
    Step2 --> Aborted: 분석 Failed
    Step3 --> Aborted: 분석 Failed
    Step0 --> Aborted: 180s 안에 Ready 안 됨 (progressDeadlineAbort)
    Aborted: Degraded — 카나리 파드 제거, stable 유지
    Aborted --> Healthy: 템플릿을 stable 과 같게 되돌리면
```

**Figure 2** — 카나리 단계와 자동 롤백 상태도. 분석은 `startingStep: 1`(첫 카나리 파드가 Ready 된 뒤)부터 끝까지 반복된다.

| 선택 | 내용 | 근거/한계 |
|---|---|---|
| 전환 방식 | `Rollout.spec.workloadRef` → 기존 Deployment 의 파드 템플릿을 그대로 참조, `scaleDown: onsuccess` | Argo Rollouts 의 "Deployment 에서 Rollout 으로 마이그레이션" 문서의 무중단 절차. 템플릿이 Deployment 에 한 벌만 있어 base 매니페스트를 복제하지 않는다 |
| 무중단 확인 | 전환 14 s 동안 게이트웨이 1초 간격 호출 14건 모두 200 | `migrate-catalog-to-rollout.log`, `migrate-probe-gateway.log` |
| Deployment | prod 에서 `replicas: 0` 으로 Git 에 선언 (템플릿의 "원천"으로만 존재) | 컴포넌트 `infra/k8s/components/rollouts-canary` (prod overlay 에서만 포함) |
| HPA | `scaleTargetRef` 를 `Rollout` 으로 변경 (prod min 4 / max 8) | HPA 가 조절하는 `Rollout.spec.replicas` 는 ArgoCD `ignoreDifferences` |
| PDB | 변경 없음 (라벨 셀렉터라 Deployment/Rollout 파드 모두 보호) | minAvailable 2 |
| 트래픽 분할 | **파드 수 비율**: 3 replica 에서 20% = 카나리 1 파드(+ stable 3, maxSurge 1), 50% = 카나리 2 + stable 2 | 서비스 메시/인그레스 라우팅이 없다. **정밀한 가중치가 아니다**: 기존 `catalog-search-service` Service 는 두 리비전 파드를 모두 선택해 kube-proxy 대체(Cilium) 분배에 따른다. 게이트웨이(SCG)의 커넥션 풀 때문에 새 파드가 받는 비율은 20% 와 다를 수 있다 |
| 분석 지표 | `job` provider: 카나리 전용 Service(`…-canary`)로 `GET /api/catalog/events` 8회 → 비-200 비율 ≤ 10 %, p95 ≤ 1.0 s | Prometheus 는 Phase 4. 교체용 초안 `argo-rollouts/drafts/analysis-prometheus.draft.yaml` (**미검증**) |
| 분석 Job 보안 | `curlimages/curl:8.23.0`, UID 10001, readOnlyRootFilesystem, requests/limits, 필수 라벨 3종 | Gatekeeper(ticketing) 통과. `default-deny` 아래에서는 secops 의 `catalog-canary-probe` CiliumNetworkPolicy 가 필요 (TS-036) |

### 롤백 실측 (불량 카나리 = `SERVER_SERVLET_CONTEXT_PATH=/drill-broken`, 앱 코드 변경 없음)

불량 배포의 성격: 관리 포트(8081)의 readiness 는 정상이라 파드는 **Ready** 가 되지만 API(`:8080/api/catalog/events`)는 404 를 낸다. 즉 "기동은 되는데 기능이 깨진" 배포다. 시각은 호스트 시각(KST), 폴링 간격 약 0.6 초.

| 회차 | 정책 상태 | 불량 배포(T0) | 카나리 Ready | 분석 실패 감지 | 복귀 완료(카나리 파드 제거) | 감지→복귀 | 배포→복귀 | 그동안 게이트웨이 실패/총 요청 |
|---|---|---|---|---|---|---|---|---|
| 1 | default-deny 이전 | 13:09:08.784 | 13:09:20.701 | 13:09:29.518 | 13:09:30.297 | 0.8 s | 21.5 s | 0 / 21 |
| 2 | 〃 | 13:16:09.036 | 13:16:20.436 | 13:16:29.386 | 13:16:30.172 | 0.8 s | 21.1 s | 0 / 21 |
| 3 | 〃 | 13:17:18.224 | 13:17:29.139 | 13:17:38.553 | 13:17:39.358 | 0.8 s | 21.1 s | 0 / 21 |
| 4 | **default-deny + Gatekeeper 적용 후** | 13:20:42.781 | 13:20:53.711 | 13:21:02.155 | 13:21:02.978 | 0.8 s | 20.2 s | 0 / 20 |
| 5 | 〃 | 13:21:56.189 | 13:22:07.756 | 13:22:15.950 | 13:22:16.735 | 0.8 s | 20.5 s | 0 / 20 |

- AnalysisRun 서버측 기록(VM 시각 UTC, 초 단위)과 일치: 회차 1 은 측정 시작 04:09:20Z → 실패 확정 04:09:29Z. 분석 실패 확정은 "카나리 Ready 후 첫 프로브 Job 이 끝나는 시점"이라 Ready 이후 약 9 초.
- **0.8 초가 짧은 이유**: 20% 단계에서는 stable 이 이미 3/3 이라(maxSurge 로 카나리가 추가 파드) abort 시 **되돌릴 것이 카나리 파드 제거뿐**이다. stable 을 새로 띄울 필요가 없다. 반대로 50% 단계에서 실패하면 stable 을 2→3 으로 늘려야 한다: 추가 관측(회차 3b, default-deny 가 막 적용되는 중이라 정식 회차에서 제외) — 분석 실패 13:19:11.4 → stable 3/3 13:19:22.3 (**10.9 s**) → 카나리 제거 13:19:22.9 (11.5 s). 파일: `superseded/drill-bad-run3b-INVALID-*`.
- **게이트웨이 실패 0건을 "카나리 파드가 사용자 요청을 안 받았다"로 읽으면 안 된다.** 불량 파드는 약 9 초(Ready ~ abort) 동안 Service 에 포함돼 있었다. 이 호스트의 관측은 "게이트웨이 경유 1 req/s 가 그 구간에 모두 200" 이라는 것뿐이고, 이유는 미확정(추정: SCG 의 upstream 커넥션 풀이 기존 stable 파드에 고정). 카나리 파드의 요청 수를 직접 확인하려 했으나 컨텍스트 경로 오설정으로 인한 404 는 `http_server_requests_seconds_count` 에 기록되지 않았다(0줄, 회차 5 사전 시험) — Prometheus 분석 초안에 함정으로 기록.
- 재현성: 5회 모두 같은 결과(배포→복귀 20.2 ~ 21.5 s, 편차 1.3 s).
- 실패한 측정 시도(스크립트 버그로 이전 리비전의 AnalysisRun 을 읽어 가짜 "0.2 s" 가 나온 3회)는 `docs/evidence/phase3/cicd/superseded/` 에 `FAILED` 로 보존 (TS-034).

### 정상 카나리

| 회차 | 내용 | T0 | 카나리 Ready | Healthy(승격 완료) | 소요 | 게이트웨이 비-200 / 총 |
|---|---|---|---|---|---|---|
| 1 | 템플릿 어노테이션 추가(무해) | 13:07:21.984 | 13:07:29.039 | 13:08:49.339 | 87.4 s | 0 / 83 |
| 2 | 그 어노테이션 제거(= Git 상태로 복귀) | 13:25:15.203 | 13:25:26.266 | 13:26:49.014 | 93.8 s | 0 / 90 |

단계 타임라인(회차 1): `13:07:22 step0 카나리 1 파드` → `13:07:29 Ready, 분석 Running, pause` → `13:07:58 setWeight 50 (stable 2/3)` → `13:08:09 pause` → `13:08:38 100% 진행` → `13:08:49 Healthy`. 분석 프로브 3회 Successful(p95 0.42 s / 0.006 s / 0.40 s — 첫 호출은 캐시 미스), 마지막 진행 중이던 측정 1건은 승격으로 종료되어 `Inconclusive`(AnalysisRun 최종 phase 도 `Inconclusive` — 승격을 막지 않는다, 정상 동작).

### 사용법

```bash
# 컨트롤러 (prod, helm 차트 2.43.12 / v1.10.2) — 설치는 한 번
helm upgrade --install argo-rollouts argo/argo-rollouts --version 2.43.12 -n argo-rollouts --create-namespace \
  -f infra/cicd/argo-rollouts/values.yaml --kubeconfig infra/cluster/kubeconfig/prod.yaml
# Deployment → Rollout 무중단 전환 (순서가 핵심, 멱등)
infra/cicd/argo-rollouts/migrate-catalog-to-rollout.sh
# 드릴 (게이트웨이 1초 간격 호출 + 1초 폴링 + 증빙 파일 생성)
infra/cicd/argo-rollouts/drill.py normal <tag>      # 무해한 변경 → 정상 카나리
infra/cicd/argo-rollouts/drill.py bad <tag>         # 불량 배포 → 자동 롤백
infra/cicd/argo-rollouts/drill.py unbad <tag>       # 불량 env 제거(재무장)
infra/cicd/argo-rollouts/drill.py restore <tag>     # Git(overlay) 상태로 복귀
kubectl argo rollouts get rollout catalog-search-service -n ticketing -w   # 플러그인 v1.10.2 (~/.local/bin, GitHub 릴리스 체크섬 검증)
```

`kubectl-argo-rollouts` 는 brew 포뮬러가 없어(`brew search` 결과 없음) 릴리스 바이너리(`darwin-arm64`)를 받아 SHA256 을 `argo-rollouts-checksums.txt` 와 대조 후 `~/.local/bin` 에 설치했다.

> **dev 리허설**: 하지 않았다. 컨트롤러는 계약상 prod 전용이고, 대상(`catalog-search-service`)이 읽기 전용이라 prod 에서 직접 드릴했다(게이트웨이 프로브로 영향 감시). 계약 변경 없이 dev 에 설치했다 지우는 절차는 수행하지 않았다.

## 2. ArgoCD (platform, `argocd` NS, NodePort 30443)

| 항목 | 값 |
|---|---|
| 차트 / 앱 버전 | `argo/argo-cd` **10.20.4** / **v3.6.4** (`infra/cicd/argocd/values.yaml`) |
| 끈 컴포넌트 | dex, notifications, applicationset(`replicas: 0` — 이 차트에는 `enabled` 스위치가 없다, TS-030), redis-ha |
| 리소스 | server 50m/128Mi(limit 500m/256Mi), repo-server 50m/128Mi(500m/512Mi), controller 100m/256Mi(1/768Mi), redis 20m/32Mi |
| 접점 | `https://192.168.67.28:30443` (자체 서명 인증서). 차트 기본 HTTP NodePort **30080**(443 으로 리다이렉트)도 열려 있다 — 계약 외 포트 |
| 추적 방식 | `application.resourceTrackingMethod: annotation` (기존 `kubectl apply` 리소스/파드 템플릿에 라벨을 주입하지 않음) |
| 감시 종류 제한 | `resource.inclusions` 로 Service/SA/ConfigMap/Pod/Deployment/ReplicaSet/HPA/PDB/Rollout/AnalysisTemplate/AnalysisRun 만 — **Secret 을 읽지 않는다** (TS-031) |

```mermaid
flowchart TB
    subgraph PLAT["platform"]
        AC["argocd-server / repo-server / controller"]
        GS["gitsnap (lighttpd+git-http-backend, 읽기 전용)"]
        CSEC[("cluster Secret ×2\n토큰은 git 밖")]
    end
    subgraph TGT["dev / prod (ticketing NS 한정)"]
        SA["SA argocd-manager\nRole: 앱 리소스 종류만 쓰기\nview: 읽기 (Secret 제외)"]
    end
    AC --> GS
    AC --- CSEC
    CSEC -->|"bearer token + CA"| SA
```

**Figure 3** — ArgoCD 구성. 대상 클러스터 권한은 `ticketing` 네임스페이스의 앱 리소스 종류로 한정(클러스터 범위 리소스·Secret·NetworkPolicy·Gatekeeper 쓰기 권한 없음).

### 클러스터 등록 · 자격증명

```bash
infra/cicd/argocd/register-cluster.sh dev     # RBAC 적용 → SA 토큰으로 argocd/cluster-dev Secret 생성
infra/cicd/argocd/register-cluster.sh prod
```

토큰·CA 는 스크립트 실행 중 파이프로만 흐르고 파일/출력/git 에 남지 않는다. 초기 admin 비밀번호는 **출력하지 않았다**. 조회(필요할 때만, 사용 후 Secret 삭제 권장):

```bash
kubectl --kubeconfig infra/cluster/kubeconfig/platform.yaml -n argocd get secret argocd-initial-admin-secret -o jsonpath='{.data.password}' | base64 -d
```

### 소스: 클러스터 내부 임시 Git (`gitsnap`)

처음 만들 때 GitHub `main` 은 옛 상태였고 작업이 푸시되지 않았었다. 지금은 푸시돼 있지만 소스는 바꾸지 않았다. `infra/cicd/argocd/build-snapshot.sh` 가 **작업 트리의 `infra/k8s` 스냅샷**을 별도 임시 git 저장소로 만들어 platform 의 읽기 전용 git 서버(`gitsnap`, UID 10001, 이미지 태그 `snap-<트리해시>-<서버정의해시>`)로 올린다.

- 저장소의 HEAD·인덱스·브랜치·오브젝트 DB 는 건드리지 않는다(`git ls-files --cached --others --exclude-standard` 로 파일 목록만 읽고 임시 디렉터리에서 새 저장소 생성). `.gitignore` 가 걸러 주는 kubeconfig·`.state`·키 파일은 포함되지 않으며, 비밀 패턴 검사에 걸리면 중단한다.
- 스냅샷 `main` = 커밋 `c9f5fad` (트리 `45ba418f9630…`). 갱신하려면 스크립트를 다시 실행한다 (새 태그 → 새 파드).

### 실측: Synced & Healthy

```text
$ argocd app list
ticketing-dev   dev    ticketing  Synced  Healthy  Manual  http://gitsnap.argocd.svc.cluster.local:8080/git/repo.git  infra/k8s/overlays/dev   main
ticketing-prod  prod   ticketing  Synced  Healthy  Manual  http://gitsnap.argocd.svc.cluster.local:8080/git/repo.git  infra/k8s/overlays/prod  main
```

- **Sync 전 diff**(`argocd-diff-{dev,prod}-before-sync.txt`): 차이는 **추적 어노테이션(`argocd.argoproj.io/tracking-id`)뿐** — 클러스터 상태가 Git 스냅샷과 같다는 증거. Sync 는 어노테이션만 붙였고 파드는 재시작되지 않았다(Deployment `unchanged`).
- **드리프트 감지**: dev HPA `maxReplicas` 를 2 → 3 으로 수동 변경 → `OutOfSync`, diff 에 `maxReplicas: 3 / 2` 표시(`argocd-drift-demo.log`) → 수동 Sync 로 2 복구. 자동 복구(selfHeal)는 꺼져 있다.
- prod 의 Rollout 은 ArgoCD 내장 Rollout health check 로 `Healthy`. 단, 카나리 진행 중에는 `Progressing`/`Suspended` 로 보인다(미관측, 문서 근거만).
- `ignoreDifferences`: 모든 Deployment `/spec/replicas`, prod Rollout `/spec/replicas` (HPA 가 조절).
- `data-ha`(오퍼레이터/시크릿 순서 문제)는 Application 에서 제외했다. AppProject `ticketing` 이 대상 클러스터/NS/리소스 종류를 제한한다.

### GitHub 로 전환 (아직 하지 않음)

```bash
# 1) GitHub main 의 infra/k8s 가 지금 배포본과 같은지 확인
# 2) repoURL 만 교체: snapshot 오버레이 → github 오버레이
kubectl --kubeconfig infra/cluster/kubeconfig/platform.yaml apply -k infra/cicd/argocd/apps/overlays/github
# 3) 확인: 수동 Sync 전에 diff 가 비어 있어야 한다 (이미지 경로/태그/NodePort 가 푸시된 main 과 일치해야 함)
argocd app diff ticketing-prod && argocd app diff ticketing-dev
# 4) 임시 소스 정리
kubectl --kubeconfig infra/cluster/kubeconfig/platform.yaml -n argocd delete deploy/gitsnap svc/gitsnap
```

주의: (a) GitHub 가 **비공개**면 repo 자격증명(`argocd repo add` / repository Secret)이 필요하다. (b) `AppProject` 의 `sourceRepos` 에 이미 `https://github.com/iamywl/DEVOPS.git` 가 있다. (c) push 된 `main` 에서 `diff` 가 비지 않으면 Sync 하지 말고 원인을 먼저 본다.

## 3. CI 파이프라인

```mermaid
flowchart LR
    L["1 lint\nkustomize 3 overlay 렌더\n:latest·라벨·nonroot·limits·프로브\nbash -n"] --> B["2 build\ncleanTest build\n(단위 35)"]
    B --> T["3 test\ncleanIntegrationTest\n(통합 23, Testcontainers)"]
    T --> I["4 image\ndocker build ×7\ntag ci-sha-UTC"]
    I --> S{"5 trivy\nCRITICAL 0 ?"}
    S -->|"예"| P["6 push\npush-images.sh\n(crane --insecure)"]
    S -->|"아니오 (12-04 에는 14건)"| X(["FAIL — 여기서 중단"])
    P --> R["7 propose\noverlay newTag 갱신 제안\n(커밋은 사람이)"]
    R -.-> ARGO["ArgoCD 수동 Sync → Rollouts 카나리"]
    style X fill:#fadbd8,stroke:#c0392b
```

**Figure 4** — `infra/cicd/pipeline.sh` 단계. Jenkins/Harbor 는 없다(이전 프로젝트 기록: Harbor arm64 이미지 미제공). 새 CI 서버를 설치하지 않았고 로컬에서 그대로 실행된다.

```bash
infra/cicd/pipeline.sh --dry-run          # push 건너뜀 (새 태그를 레지스트리에 만들지 않는다)
infra/cicd/pipeline.sh --skip-tests       # 통합 테스트 생략 (시간 단축용, 증빙으로는 쓰지 말 것)
```

### 실측 (`pipeline-run2-dry-run-FAILED-trivy.log`, 총 31 s — Gradle/Docker 캐시 적중)

| 단계 | 결과 | 소요 | 비고 |
|---|---|---|---|
| lint | PASS | 0 s | 정책 위반 0 |
| build | PASS | 4 s | 단위 테스트 **35 PASSED** (cleanTest 로 재실행) |
| test | PASS | 15 s | 통합 테스트 **23 PASSED** |
| image | PASS | 10 s | 7개, 태그 `ci-f71d95e-dirty-20261204044146` (로컬 전용, 정리함) |
| **trivy** | **FAIL** | 1 s | **CRITICAL 14건 (이미지당 2건)** — `CVE-2026-47884/47890`(spring-webmvc), edge-gateway 는 `CVE-2026-47890/47892`(spring-webflux), 수정 버전 7.0.9 뿐. **임계 완화·예외 처리 없음** |
| push / propose | 실행 안 됨 | — | Fail-closed |

이 FAIL 이 올바른 동작이다: Phase 2 Gate 의 "CRITICAL 0" 은 Spring Boot 4 마이그레이션 전까지 충족할 수 없다([TS-007](../../docs/troubleshooting/README.md)).

`.github/workflows/ci.yml` 은 **미실행 초안**이다(Actions 를 실행할 수 없는 환경). 가정: self-hosted arm64 러너(사설 NodePort 레지스트리 접근), 러너에 docker/kubectl/trivy/crane/jq 설치, push 는 main 에서만, push 잡은 scan 매트릭스와 같은 Docker 데몬을 쓴다. 문법은 YAML 파싱만 확인했다.

## 4. 파일 맵

```
infra/cicd/
├── README.md
├── pipeline.sh · push-images.sh
├── argo-rollouts/   values.yaml · migrate-catalog-to-rollout.sh · drill.py · probe-gateway.sh · drafts/analysis-prometheus.draft.yaml (미검증)
└── argocd/          values.yaml · register-cluster.sh · target-cluster-rbac.yaml · build-snapshot.sh · gitsnap.yaml · gitsnap/{Dockerfile,lighttpd.conf}
                     apps/{base,overlays/snapshot,overlays/github}
infra/k8s/components/rollouts-canary/   rollout.yaml · services.yaml · analysis-template.yaml  (prod overlay 에서만 포함)
.github/workflows/ci.yml                (미실행 초안)
docs/evidence/phase3/cicd/              실행 로그 원본 (실패 포함 `-FAILED`, 측정 오류본은 superseded/)
```

## 5. 알려진 한계

1. **가중치가 정밀하지 않다** — 파드 수 비율. 서비스 메시(Cilium Service Mesh/Istio) 또는 Gateway API 트래픽 라우팅 도입 전에는 "카나리가 정확히 20% 를 받는다"고 말할 수 없다.
2. **분석 지표가 합성 프로브**다 — 카나리 Service 로 8회 GET. 실사용자 트래픽의 오류율/지연이 아니다. Phase 4 에서 Prometheus(게이트웨이 메트릭 포함)로 교체하고 검증해야 한다.
3. **불량 유형 1종만 실증** — "Ready 인데 API 가 404". 기동 실패형(`progressDeadlineAbort` 300 s 안전망)은 설정만 했고 실증하지 않았다. 지연형은 이후 E2 에서 9회 실증했다([결과](../../sre/reports/e2-canary-delay-0.2.13/README.md)). 간헐 오류형은 미실증.
4. **ArgoCD 소스가 임시 스냅샷** — GitHub 소스 Sync 는 미수행. 스냅샷은 이 시점의 작업 트리이며 갱신은 수동.
5. **ArgoCD 의 카나리 진행 중 표시**, **자동 Sync 시 Rollout 과의 상호작용**은 미검증.
6. Rollouts 컨트롤러 replicas 2(리더 선출) — 컨트롤러 장애 시 롤아웃 진행이 멈추는 시나리오는 미검증(Phase 5 후보).
