---
marp: true
theme: default
paginate: true
size: 16:9
footer: "선착순 티켓팅 플랫폼 · DevOps · DevSecOps 포트폴리오 · 기준 2026-12-23 (주문 0.2.13, prod)"
style: |
  section { font-family: "Apple SD Gothic Neo", "Noto Sans KR", "Helvetica Neue", sans-serif; font-size: 23px; padding: 36px 52px 48px 52px; color: #1c2833; }
  section h1 { font-size: 33px; margin: 0 0 10px 0; color: #17202a; border-bottom: 3px solid #2e5c8a; padding-bottom: 6px; }
  section h2 { font-size: 26px; }
  section blockquote { font-size: 23px; font-weight: 700; border-left: 6px solid #2e5c8a; background: #eaf2f8; margin: 0 0 12px 0; padding: 8px 14px; color: #1b2631; }
  section table { font-size: 19px; border-collapse: collapse; margin: 4px 0; }
  section th { background: #2e5c8a; color: #fff; padding: 3px 8px; }
  section td { padding: 3px 8px; border-bottom: 1px solid #d5d8dc; }
  section ul { margin: 4px 0; padding-left: 24px; } section li { margin: 2px 0; }
  section small { display: block; font-size: 15px; color: #566573; margin-top: 6px; line-height: 1.35; }
  section .ph { border: 3px dashed #b9770e; background: #fdebd0; padding: 8px 14px; font-weight: 700; font-size: 23px; margin: 8px 0; }
  section .fail { color: #c0392b; font-weight: 700; } section .pass { color: #1e8449; font-weight: 700; }
  section img[alt~="icon"] { vertical-align: middle; margin: 0 6px; }
  section.lead { text-align: left; }
  section.lead h1 { font-size: 44px; border: none; }
  footer { font-size: 13px; color: #7f8c8d; }
---

<!-- _class: lead -->
<!-- _paginate: false -->

# 선착순 티켓팅 플랫폼
## DevOps · DevSecOps 포트폴리오 — 클러스터부터 배포 게이트까지 직접 만들고 막아 봤다

> 맥북 한 대 위에 Kubernetes 3개를 코드로 올리고, Trivy·Gatekeeper·네트워크 정책이 실제로 배포를 막는 것을 실측했다. 파이프라인이 CRITICAL 14건에서 스스로 멈췄고, 고친 뒤 0건이 됐다. 16일 뒤 재스캔에서 다시 나온 1건도 패치했다.

![h:46 icon](../../docs/assets/icons/kubernetes.png)![h:46 icon](../../docs/assets/icons/cilium.png)![h:46 icon](../../docs/assets/icons/helm.png)![h:46 icon](../../docs/assets/icons/ansible.png)![h:46 icon](../../docs/assets/icons/terraform.png)![h:46 icon](../../docs/assets/icons/trivy.png)![h:46 icon](../../docs/assets/icons/open-policy-agent.png)![h:46 icon](../../docs/assets/icons/vault.png)![h:46 icon](../../docs/assets/icons/argo.png)

<small>기준일 2026-12-23 · 주문 0.2.13(측정 버전은 슬라이드마다 표기). 수치는 `PROGRESS.md`·`docs/troubleshooting/README.md`·`secops/`·`infra/cicd/` 의 실행 출력만 인용. 아이콘 출처: docs/assets/icons/SOURCES.md. Spring·GitHub 는 텍스트 표기.</small>

---

# 1. 이 프로젝트는 무엇인가 — 배포 대상은 서비스 7개와 클러스터 3개

> 선착순 티켓팅·주문·결제·정산 플랫폼(서비스 7개)을 맥북 한 대의 Tart VM 9대 위, 직접 만든 Kubernetes 3개에 올렸다. 목표는 관측·DevOps/DevSecOps·SRE·미들웨어 4개 직무를 실측 데이터로 증명하는 것이다.

![h:320](../figures/s-arch.png)

- 공용 도구(레지스트리·ArgoCD·Vault)는 `platform` 에 한 번만 설치하고 서비스·데이터는 `dev`·`prod` 에 둔다. 모든 `kubectl`·`helm`·`terraform`·`trivy` 는 macOS 호스트에서 실행
- 현재 상태(2026-12-23): 주문 0.2.15 · 재고 0.2.14 · 게이트웨이 0.2.13 · 나머지 0.2.11 · Gate 0~4 PASS · **Gate 5 FAIL**(4회, 목표를 낮추지 않음) · Gate 6 조건부 PASS. Gate = 단계별 완료 검사

<small>**Figure 1** — 3개 클러스터와 고정 NodePort 접점. 노드 합계 36 vCPU / 71GB. 출처: CONTRACTS.md §3~4, PROGRESS.md §2.</small>

---

# 2. 내 역할 한 장 — 만들고, 막고, 되돌리는 경로 전체

> 클러스터 IaC · CI/공급망 · admission·네트워크 정책 · 시크릿 · GitOps/카나리까지 소유했다. 구현·측정·재검증에 AI 코딩 에이전트를 썼고, 목표·설계 결정·승인은 내가 했다.

| 영역 | 내가 한 일 | 실측 |
|---|---|---|
| IaC | VM · kubeadm · Cilium 을 코드로 선언 | 노드 **9/9 Ready**, Terraform apply 24 → 재 plan "No changes" |
| CI·공급망 | `pipeline.sh`, Trivy fail-closed, 불변 이미지 태그 | CRITICAL **14** 로 중단 → **0**. 지금은 7개 이미지 CRITICAL 0 · HIGH 0 |
| 정책 | Gatekeeper · CiliumNetworkPolicy(양방향) · PodSecurity | 위반 매니페스트 5종 **전부 거부**(Gatekeeper 4 · PodSecurity 1), 정상 1종 통과, 허용/차단 **18/18** |
| 시크릿 | Vault 동적 DB 자격증명 | 발급 → SELECT 성공 · INSERT 거부 → revoke 후 접속 실패 |
| GitOps·배포 | ArgoCD · Argo Rollouts 카나리 | 불량 배포 자동 롤백 **6.4~9.6 s**. 0.2.13 까지 dev·prod 배포 |

<small>**Table 1** — 출처: PROGRESS.md §1·§3-1-1·§3-2·§3-7, secops/README.md, infra/cicd/README.md. 롤백 수치는 카나리 Ready 이후 주입에 한정한다.</small>

---

# 3. 클러스터를 코드로 — 스크립트 한 줄로 9대, 막힌 곳은 TS 로 남겼다

> `up.sh core` 한 명령이 VM → SSH → kubeadm → Cilium → 애드온을 순서대로 수행한다. 구축 중 막힌 7건(TS-003~006, 009~011)을 모두 고쳤다.

![w:1150](../figures/fig-19.png)

| 단계 | 결과 (Gate 0 검증자 실측, 12-04) |
|---|---|
| 노드 | 9개 전부 Ready · Kubernetes v1.35.11 · containerd 2.2.1 · Cilium 1.20.5(kube-proxy 대체) |
| Terraform | `fmt`·`validate` 통과, apply 24 리소스, 재 plan "No changes", 적용 후 smoke 38 PASS |
| 한계 | kubectl 클라이언트 v1.32.1 ↔ 서버 v1.35.11 (3 minor 차이), 호스트 슬립 시 클러스터 전체 정지(TS-046) |

<small>**Figure 2 / Table 2** — TS-009(VM 간 통신 차단) → TS-010(Cilium CRD 경쟁) → TS-011(Softnet 이 LB VIP 차단) → 고정 NodePort 로 계약 변경. 출처: PROGRESS.md §2·§3-2, TS-003~011, infra/cluster/README.md.</small>

---

# 4. CI 파이프라인 — Trivy 에서 실제로 멈췄고, 임계는 낮추지 않았다

> lint → build → test → image → Trivy → push → propose. 0.1.x 에서는 CRITICAL 14건으로 Trivy 단계에서 중단됐고, 0.2.7 dry-run 은 push 를 뺀 전 단계 PASS(총 301 s)다.

![w:1150](../figures/fig-04.png)

| 0.2.7 dry-run (12-06) | lint | build | test | image | Trivy | push |
|---|---|---|---|---|---|---|
| 소요 | 1 s | 21 s | 158 s | 54 s | 67 s | 건너뜀(--dry-run) |

- Trivy 임계는 CRITICAL, 서비스 이미지 7개 모두 **CRITICAL 0건**. `.trivyignore`·임계 완화 없음. 총 301 s, `RESULT PASS`

<small>**Figure 3 / Table 3** — 출처: infra/cicd/README.md, docs/evidence/phase5-0.2.7/pipeline.console. TS-037: 첫 실행이 Gradle UP-TO-DATE 로 테스트를 재실행하지 않아 `cleanTest` 를 앞에 붙였다.</small>

---

# 5. 공급망 — CRITICAL 14 → 0, 16일 뒤 다시 1, 다시 0

> 패치 가능한 라이브러리를 BOM 재정의로 올려 HIGH 는 0 이 됐고, 남은 CRITICAL 2(이미지당)는 Spring Framework 6.2.19 에서 막혔다. Boot 4.0.10 / Framework 7.0.11 로 올려 0 이 됐다(Gate 2 PASS, 12-05).

- 0.1.x: 이미지당 CRITICAL 4~8 → 2, HIGH 7~11 → 0 (합계 CRITICAL 14)
- 0.2.5: 서비스 이미지 7개 **CRITICAL 0 · HIGH 0**
- **12-22 재스캔**: 같은 0.2.7 이미지 6개에서 CRITICAL 1(Tomcat, CVE-2026-118028) → Tomcat 11.0.29 로 고정한 0.2.9 는 **0**. 테스트 169건 실패 0 · 건너뜀 4
- 사이드카: nginx-exporter 1.5.1(CRITICAL 1 / HIGH 44) → 공식 1.5.3(**0 / 8**, TS-095). nginx 는 파생 이미지 `nginx-edge`(**0 / 26**)로 교체(TS-091)
- **12-23**: 베이스 이미지와 `login`·`passwd` 갱신 → 서비스 이미지 HIGH 5 → **0**. 0.2.10 은 HIGH 2 가 남아 파이프라인이 막았다(TS-137)
- 남은 것: `nginx-edge` HIGH 26 · exporter HIGH 8(12-06 스캔)
- 교훈: 이미지는 그대로여도 취약점 DB 가 바뀐다 → 배포할 때만이 아니라 주기적으로 스캔해야 한다

<small>**Figure 4** — 스캔 3회 변화(0.1.x 기록). 데이터: docs/evidence/phase2/trivy/, TS-007·091·095. 0.2.5 값은 PROGRESS.md §3-1-1 의 검증자 재현.</small>

![bg right:50% fit](../figures/chart-trivy.png)

---

# 6. 정책 계층 — 무엇이 어디서 막는가

> 빌드 단계(Trivy) → admission(Gatekeeper) → 런타임(CiliumNetworkPolicy)으로 겹쳐 막는다. 네트워크 정책은 Ingress 와 Egress(kube-dns :53 포함)를 **양방향**으로 선언했다.

![h:250](./figures/r-dso-layers.png)

| 항목 | 실측 (Gate 3, 12-04) |
|---|---|
| Gatekeeper (prod) | 템플릿 3 · 제약 6. `ticketing`(deny) 위반 **0**, `data`(dryrun) 위반 12 (전부 Strimzi 라벨, TS-016) |
| CiliumNetworkPolicy | dev 9 · prod 9. 허용/차단 **18/18**. catalog 파드의 외부·타 서비스 직접 호출 차단 확인 |

<small>**Figure 5 / Table 4** — 출처: secops/README.md §2, PROGRESS.md §3-2, TS-016·025. data NS 정책은 Phase 3 후속(TS-090·094)에서 dev·prod 에 적용.</small>

---

# 7. 시크릿과 실습 타협 — 동적 자격증명은 증명했고, 타협은 목록으로 남겼다

> Vault 가 발급한 DB 계정은 SELECT 만 되고 INSERT 는 거부되며, revoke·TTL 만료 후 접속이 실패했다. 대상은 `catalog` DB 1개뿐이다.

| 항목 | 상태 |
|---|---|
| Vault 동적 크리덴셜 (TLS) | `database/creds/ticketing-ro` → SELECT 성공 · INSERT 거부(RO) → `lease revoke` 후 · TTL 만료 후 접속 실패 |
| 서비스의 Vault 실사용 | **미수행** — Agent 주입에 앱 변경과 크로스 클러스터 Kubernetes auth 설계가 선행 필요 |
| Gatekeeper `failurePolicy: Ignore` | 유지. `Fail` 이면 Gatekeeper 가 내려간 동안 모든 NS 의 파드 생성이 막혀 복구가 순환(TS-093) |
| dev PG NodePort 30532 | 필요(Vault 가 다른 클러스터) → `fromCIDR`(platform 노드 /32 3개)로 한정, Mac 접속은 DROPPED |
| Vault unseal 키 · ArgoCD | 키·root 토큰을 한 파일(git 제외)에 보관, ArgoCD HTTP 30080 개방 — 운영이라면 바꿔야 함 |

<small>**Table 5** — 출처: secops/README.md §1·§8, PROGRESS.md §3-2, TS-093. 12-04 슬립 후 Vault 재봉인은 수동 unseal(TS-050).</small>

---

# 8. GitOps — ArgoCD 는 동작했지만 소스는 GitHub 가 아니다

> `ticketing-dev`·`ticketing-prod` 가 Synced & Healthy 다. 다만 소스는 클러스터 내부 스냅샷(gitsnap), Sync 는 수동이다. GitHub Sync 는 이번에 하지 않았다.

![h:230](./figures/r-dso-gitops.png)

- 대상 클러스터 ServiceAccount 는 Secret 을 읽지 못한다(최소권한, TS-031 에서 403 을 고침). 자동 Sync·prune·selfHeal 없음
- `infra/k8s` 를 바꾸면 `build-snapshot.sh` 로 스냅샷을 다시 만들고 Sync 한다. 이미지 태그는 재사용하지 않는다(TS-020, 0.1.3 → … → 0.2.9)
- prod `catalog-search-service` 만 Rollout 이다. 정상 카나리 승격 **87.4 s / 93.8 s**, 그동안 `GET /api/catalog/events` 173건 중 비-200 0건

<small>**Figure 6** — GitOps 흐름. 출처: infra/cicd/README.md, PROGRESS.md §3-2. 트래픽 분할은 파드 수 비율이라 정밀 가중치가 아니다(서비스 메시 없음).</small>

---

# 9. 카나리 자동 롤백 — 두 가지 불량 모두 목표 60초 안에 되돌렸다

> 응답 지연 불량은 주입 후 **8.4~14.3 s**(5회), API 404 불량은 배포 후 **20.2~21.9 s**(6회)에 되돌렸다. 시작점이 달라 둘을 비교해 "줄였다"고 하지 않는다.

- 지연 불량의 첫 측정은 96.6 · 110.0 s 였고(약 51 s 는 파드 기동) 700 ms 는 롤백되지 않았다(TS-105)
- 임계값은 그대로 두고 분석 주기 10 → 5 s, 8요청 동시, curl 타임아웃 3 → 2 s 로 바꿨다. 주입 시점도 카나리 Ready 뒤로 옮겼다
- **한정**: 카나리 Ready 이후 주입만. Ready 이전 경로는 progressDeadline 180 s(최대 약 180 s)로 **미시험**

<small>**Figure 7** — 지연 주입 후 abort 까지(0.2.5, n=5). 데이터: sre/reports/e2-canary-delay-v2/. 404 불량: docs/evidence/phase3/cicd/ 의 drill-bad-run*-summary.json + 검증자 1회. 임계: p95 ≤ 1.0 s · 오류율 ≤ 10% · failureLimit 0.</small>

![bg right:46% fit](../figures/chart-rollback.png)

---

# 10. 이미지 한 줄이 배포 설정을 덮어썼다 — "고쳤는데 효과가 없다" (TS-126)

> 매니페스트의 힙 55% 가 이미지의 `JDK_JAVA_OPTIONS`(75%)에 덮여 실제 힙은 768Mi 였다. 0.2.7 에서 7개 서비스를 Dockerfile 템플릿에서 근본 수정했다.

![w:1150](../figures/fig-27.png)

| 실행 | 503 | p95 중앙값 | GW OOM |
|---|---|---|---|
| 기준 (768Mi · 힙 75%) | 37.28% | 2,630.6 ms | 1 |
| v1 (1Gi · 힙 75% 그대로) | 24.18% | 5,863.3 ms | 2 |
| **v2 (1Gi · 힙 564Mi 적용)** | **7.04%** | **1,097.1 ms** | **0** |

<small>**Figure 8 / Table 6** — VU 상한이 다르다(기준 20/150, v1·v2 200/2,000, TS-130). v2 에서 `MaxHeapSize = 591396864` 를 같은 컨테이너에서 확인. 0.2.7 에서 dev catalog `MaxRAMPercentage = 70 {environment}` 가 처음 실제 적용됨. 교훈: 매니페스트가 아니라 실행 중 프로세스의 실효값으로 확인. 출처: TS-124·126.</small>

---

# 11. 트러블슈팅 — DevOps 관점에서 가장 가르침이 컸던 5건

> 측정 도구와 검증 스크립트가 틀린 사례가 대부분이다. 값이 너무 좋거나 PASS 가 너무 쉬우면 도구부터 의심했다.

| TS | 증상 → 원인 | 수정 · 전→후 |
|---|---|---|
| 034 | 롤백 "0.2 s" → 이전 리비전의 Failed AnalysisRun 을 읽음 | 시작 시점 최대 revision 이후만 인정. 유효 5회 20.2~21.5 s, 가짜 실행본은 `superseded/` 에 보존 |
| 025 | 네트워크 정책 검증 PASS → 이전 실행의 Terminating 파드가 남아 무효 | 시작 시 잔여 파드 삭제 대기 + 같은 실행 안에서 Hubble DROPPED 확인 |
| 020·033 | 같은 태그 재푸시 → 노드 캐시가 구버전 실행(작업자 실수 포함) | 불변 태그 정책(0.1.0 → 0.1.3), 스냅샷 태그에 서버 정의 해시 포함 |
| 090·092 | data NS 정책 적용 직후 스모크 FAIL → 원인은 정책이 아니라 동시 카나리, Hubble 버퍼 약 45초 | 정책 없는 기준선 스모크, 10분 이상 follow 캡처 후 재적용 → verify PASS · smoke 38 PASS · DROPPED 0 |
| 105 | 700 ms 지연 주입 → 롤백이 아니라 승격(274.4 s) | readiness 가 먼저 막는 경로 발견, 분석 주기 변경(TS-073) |

<small>**Table 7** — 출처: TS-020·025·033·034·073·090·092·105. 거짓·무효 실행본은 삭제하지 않고 `FAILED-*` · `INVALID-*` 이름으로 보존했다.</small>

---

# 12. 실패한 것, 증명하지 못한 것 — DevOps · DevSecOps 범위

> 보안·배포에서 하지 않았거나 타협한 것을 목록으로 남겼다.

| 구분 | 내용 |
|---|---|
| 미수행 | Istio STRICT mTLS · Keycloak OIDC · 서비스 파드의 Vault 실사용 · `catalog` 외 DB 4개의 동적 자격증명 · ArgoCD 의 GitHub Sync |
| 잔존 취약점 | `nginx-edge` HIGH 26 · exporter HIGH 8. 정기 재스캔 자동화 없음 |
| 운영 실수 | TS-126: 이미지 ENV 가 매니페스트 설정을 덮어쓴 것을 v1 측정 뒤에야 확인. TS-033: 같은 태그 재푸시(정책 위반) |
| 근거 한정 | 롤백 6.4~9.6 s 는 Ready 이후 주입 한정(n=4), 트래픽 분할은 파드 수 비율, Gatekeeper `failurePolicy: Ignore` |

<small>**Table 8** — 출처: secops/README.md §8, PROGRESS.md §1·§3-2·§3-7, TS-033·126. 파생 nginx 이미지는 베이스 갱신 시 수동 재빌드가 필요하다(자동화 없음).</small>

---

# 13. 다음에 할 일

> 내가 정한 원칙은 "측정 후 개발"이다. 보안·배포 쪽 남은 일은 운영 수준으로 올리는 것이다.

- ArgoCD 소스를 GitHub 로 전환하고 자동 Sync 여부 결정
- 서비스 파드에 Vault Agent 주입(Kubernetes auth 크로스 클러스터 설계) · 나머지 DB 의 동적 자격증명
- Ready 이전 주입 경로(progressDeadline 180 s)의 롤백 시간 측정
- 파생 nginx 이미지 자동 재빌드, 남은 HIGH 정리, Vault unseal 키 보관 방식 개선
- 백업 복원 훈련의 정기 실행(12-23 에 손으로 2회 실행, 114초 / 125초, 값 일치)

<small>**Table 9** — 출처: PROGRESS.md §1·§2-1·§3-8-4, secops/README.md §8.</small>

---

# 14. 어떻게 검증했나 — 구현자와 검증자를 분리했다

> 구현·측정·재검증에 AI 코딩 에이전트를 썼고, 목표·설계 결정·승인은 내가 했다. 완료 여부는 수정 권한이 없는 별도 검증 에이전트의 재실행으로만 Gate 를 통과시켰다. Gate 2 는 FAIL(Trivy 14) → 수정 → PASS.

| 증거 | 위치 |
|---|---|
| 정책·시크릿 실행 로그 | docs/evidence/phase3/secops/ · secops-data-netpol/ |
| 파이프라인·카나리 드릴 | docs/evidence/phase3/cicd/ · phase5-0.2.7/ · sre/reports/e2-canary-delay-v2/ |
| 설계 문서 · 트러블슈팅 | secops/README.md, infra/cicd/README.md, docs/troubleshooting/README.md |

<small>**Figure 9** — Gate 루프. 출처: PROGRESS.md §1, CLAUDE.md §4. 이 덱은 LibreOffice 로 전 쪽을 확인했다(Google Slides·PowerPoint·Keynote 미확인).</small>

![bg right:42% fit](../figures/fig-26.png)
