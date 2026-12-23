# 📊 PROGRESS — DEVOPS 통합 플랫폼 구축 & 실측 현황판

> ⚠️ **엄격 규칙**: 측정값 칸에는 **`gate-verifier` 검증을 통과한 실제 명령 실행 출력**만 기록합니다. 추정치·가짜 수치·미실행 항목을 완료로 표기하지 않습니다.
> 기준 설계: 7개 MSA + 자체 Tart 클러스터(`core` 프로필 = platform·dev·prod). 계약: [`CONTRACTS.md`](./CONTRACTS.md) → [`docs/platform-contract.md`](./docs/platform-contract.md)

---

## 1. Phase별 진행 체크리스트

| Phase | 단계명 | 실행 | 검증 | 상태 | 비고 |
|---|---|---|---|---|---|
| **Setup** | 계약·개발계획·에이전트 구성 | — | — | ✅ DONE | 2026-12-04 기준 설계를 원격 7서비스 구현으로 확정 |
| **Phase 0** | 클러스터 구축 (Tart VM 9대 · kubeadm · Cilium · 애드온) | 메인 + `infra-mw` | `gate-verifier` | ✅ DONE | **GATE 0: PASS** (2026-12-04). 구축 중 문제 7건 수정(TS-003~006, 009~011). staging 은 `full` 프로필 전용이라 미기동 |
| **Phase 1** | 데이터·메시징 HA (CNPG · Redis Sentinel · Kafka KRaft · 백업 스토어) | `infra-mw` | `gate-verifier` | ✅ DONE | **GATE 1: PASS** (2026-12-04). 문제 4건(TS-012~015). MinIO 이미지 수급 불가로 백업 스토어를 SeaweedFS 로 교체. 후속: 사이드카 requests/limits 누락(H1), `part-of` 라벨(M3) |
| **Phase 2** | 7개 MSA 빌드·테스트·이미지·클러스터 배포 | `backend-tx` + `infra-mw` | `gate-verifier` | ✅ DONE | **GATE 2: PASS** (2026-12-05 재검증, ALL PASS, 앱 0.2.5). 직전 FAIL ③ 해소: Spring Boot 4.0.10 / Framework 7.0.11 마이그레이션으로 서비스 이미지 7개 Trivy **CRITICAL 0 · HIGH 0**, nginx-exporter 사이드카 1.5.1 → 1.5.3 (CRITICAL 1 → 0, TS-095). 테스트 150 (unit 52 + integration 98) 실패 0. 상세 §3-1-1. 문제 5건(TS-016~020) + 개발 단계 TS-061~068·100~112 |
| **Phase 3** | DevSecOps & GitOps (Terraform · Gatekeeper · CiliumNetworkPolicy · Trivy Operator · Vault · Argo Rollouts · ArgoCD · CI) | `devsecops` + `infra-mw` | `gate-verifier` | ✅ DONE | **GATE 3: PASS** (2026-12-04). ArgoCD 는 클러스터 내부 임시 Git 소스 기준(미푸시라 GitHub Sync 미수행). 미수행: Istio mTLS · Keycloak · 서비스의 Vault 실사용 (`data` NS 네트워크 정책은 이후 dev·prod 에 적용됨 — TS-090, `secops/README.md` §4-1). 문제 16건(TS-021~027, 030~038; 028·029 는 결번) |
| **Phase 4** | 5-Pillar Observability (Prometheus·Grafana·AlertManager·Loki·Tempo·OTel Collector·Scouter·Alloy·Hubble) | `observability` | `gate-verifier` | ✅ DONE | **GATE 4: PASS** (2026-12-05 재검증, ALL PASS). 직전 FAIL 사유 해소: ① Tempo OOM(TS-045) → limit 2Gi, restart 0·OOMKilled 0 ② Kafka 경계 trace 단절(TS-042/065/068/111) → 앱 0.2.3 에서 수정, prod 201 주문 표본 40/40 CONNECTED. 대시보드 쿼리 107 · 빈 결과 0 · 오류 0, 규칙 5그룹 58개 lastError 0. 알림 외부 발송 없음(수신자 `null`) |
| **Phase 5** | 부하(k6) · Chaos Mesh · MTTR · 런북 | `sre-chaos` | `gate-verifier` | 🔴 **GATE 5: FAIL** (2026-12-05 독립 검증, **2026-12-06 재검증도 FAIL** — §3-8-2) | **정합성은 통과**: 앱 0.2.5 에서 초과판매·중복결제·원장 차이 0 (검증자 직접 재실행 포함), Redis 장애 초과판매 214 → 0. **목표 미달로 FAIL**(아래 ①~③ 은 12-05 값): ① 쓰기 처리량 **48.5 TPS** vs 목표 500~1,000 ② HPA 연쇄 확장 미입증 ③ 읽기 스파이크 1,222 RPS vs 2,000~5,000 (nginx 속도 제한·단일 발생기). 충족: MTTR(PG 20~23 초 — 보낸 시각 기준의 옛 계산. **주문 0.2.13 은 33.1 / 27.7 / 27.0 초로 3회 중 1회 초과**, TS-144, WAS 5.6~8.2 초), 카나리 자동 롤백 8.4~14.3 초(재측정, Ready 후 주입 한정). 상세 §3-7. **12-06 주간(0.2.7 + TS-129): 읽기 2,000 RPS 503 0건·p95 90 ms, 3,500 RPS 503 7.71%, 03 503 3.36%, PG MTTR 24~27 초 — §3-8-3. 쓰기는 49~87 TPS 그대로** **12-23(0.2.13): 쓰기 192.7 / 238.8 TPS, 읽기 5,000 RPS 503 0건(엣지 캐시), HPA 는 4개 서비스만 확장 — §3-8-6, 독립 검증 FAIL** **12-23 오후: 쓰기 207.4 / 206.4 TPS(병목은 맥 CPU), HPA 6/7·5/7, 독립 검증 FAIL — §3-8-7** **12-23 밤(주문 0.2.15): 쓰기 178.1 / 200.4 TPS, 결제 도중 끊긴 주문 11건 모두 정리(E7) — §3-8-8, 독립 검증 전** |
| **Phase 6** | 포트폴리오 (README · 보고서 · 슬라이드) | `portfolio-architect` | `gate-verifier` | ✅ DONE | **GATE 6: ALL PASS** (2026-12-06, 조건부). PDF 29쪽 넘침 0, 링크 437개 오류 0, 수치 약 55개 문맥 대조 불일치 0, `portfolio/build.sh` 로 재생성. 2026-12-23 에 덱을 고쳐 다시 만들었고(PDF 30쪽) PPTX 는 LibreOffice 렌더로 전 쪽을 봤다. **미확인**: PowerPoint·Keynote 화면. 관찰 2건(슬라이드 3·4 그림 글자 작음, 22쪽 제목 줄바꿈)은 미용 수준 |

---

## 2. Phase 0 클러스터 용량 실측 (Gate 0 검증값, 2026-12-04, 유휴 상태)

| 클러스터 | 노드 구성 (VM 설정) | Allocatable 합계 | `kubectl top nodes` (CPU / 메모리) |
|---|---|---|---|
| `platform` | cp 2C/3G + worker×2 4C/8G | 10 코어 / 약 17.99 Gi | cp 84m·1140Mi(40%) / w1 37m·823Mi(10%) / w2 28m·795Mi(10%) |
| `dev` | cp 2C/3G + worker×1 4C/10G | 6 코어 / 약 12.31 Gi | cp 79m·1015Mi(36%) / w1 35m·628Mi(6%) |
| `prod` | cp 2C/3G + worker×3 6C/12G | 20 코어 / 약 37.37 Gi | cp 72m·941Mi(33%) / w1 31m·616Mi(5%) / w2 21m·535Mi(4%) / w3 30m·586Mi(4%) |

- 9개 노드 전부 `Ready` · Kubernetes v1.35.11 · containerd 2.2.1 · Ubuntu 24.04.5 · Cilium 1.20.5(kube-proxy 대체, DaemonSet desired==ready) · 비정상 파드 0건.
- 호스트: Apple M4 Max 16코어 / 128GB. VM 합계 36 vCPU / 71GB (vCPU 2.25배 초과 할당).
- 증빙: [`docs/evidence/phase0/`](./docs/evidence/phase0/) (`up-run1…6.log`, `top-nodes.txt`, `lb-vip-vs-nodeport.txt`)
- Gate 0 우려(차단 아님): kubectl 클라이언트 v1.32.1 ↔ 서버 v1.35.11(3 minor 차이), `shellcheck` 미설치, cp 노드 메모리 33~40%.

---

## 2-1. Phase 1 데이터 계층 실측 (Gate 1 검증값, 2026-12-04)

| 항목 | dev | prod | platform |
|---|---|---|---|
| `data` NS 파드 | 7 / 7 Ready (전부 dev-w1) | 10 / 10 Ready (PG·Redis·Kafka 가 w1/w2/w3 에 한 벌씩) | 백업 스토어 1, 레지스트리 1 |
| PostgreSQL 복제 | 2 인스턴스, async 스트리밍 1, 지연 0 B | 3 인스턴스, **quorum 동기 2**, 지연 0 B | — |
| Redis | master 1 · replica 2 · sentinel 3 (quorum 2) | 동일 | — |
| Kafka | 브로커 1, 토픽 13개 (3/RF1, 1/RF1) | 브로커 3, 토픽 13개 (12/RF3, 3/RF3), `min.insync.replicas` 2, under-replicated 0 | — |
| 백업 | 해당 없음 | base backup 1건 completed, WAL 아카이브 12건(실패 0) | S3 NodePort 30900 (SeaweedFS v3.33) |
| 워커 메모리 requests / Allocatable | 36% | 30 ~ 32% | 5 ~ 11% |
| 노드 메모리 실사용 (`top nodes`) | cp 1250Mi / w1 1892Mi | cp 1504 / w 1356 · 1639 · 1380 Mi | cp 1197 / w 878 · 833 Mi |
| 레지스트리 | — | — | `ticketing/*` 7개, 태그 `0.1.0`, NodePort 30500 |

- 재시작 0, `OOMKilled`/`CrashLoopBackOff`/`Evicted` 0건. 복구(restore)와 페일오버는 **미검증**(Phase 5).
- Redis `min-replicas-to-write = 0` 확인 → [`docs/known-limitations.md`](./docs/known-limitations.md) 의 한계 그대로.
- 증빙: [`docs/evidence/phase1/`](./docs/evidence/phase1/)

---

## 3. 실측 벤치마크 (Verified Measurements Only)

| 측정 항목 | 목표치 | 실측치 | 측정 일시 | 증빙 |
|---|---|---|---|---|
| 단위 테스트 | 100% 통과 | **35 / 35** | 2026-12-04 | [`docs/evidence/phase2/`](./docs/evidence/phase2/) |
| 통합·동시성 테스트 (Testcontainers) | 100% 통과 | **1차 17 / 23 → 수정 후 23 / 23** | 2026-12-04 | 같은 경로 (`run1-FAILED`, `run2-PASSED`, `run4-final`) |
| 재고 경합 100스레드 / 재고 40 | 초과판매 0 | **정확히 40 성공, 잔여 0** (`InventoryConcurrencyIT`) | 2026-12-04 | 같은 경로 |
| 동일 멱등키 20 동시 요청 | 주문 1건 | **1건** (`OrderIdempotencyIT`) | 2026-12-04 | 같은 경로 |
| 원장 100건 대사 | 차이 0 | **0** (`LedgerPostingIT`) | 2026-12-04 | 같은 경로 |
| Trivy (7개 이미지 `0.1.3`, 이미지당) | CRITICAL 0 | **CRITICAL 4~8 → 2, HIGH 7~11 → 0** (합계 CRITICAL 14) — 잔여는 Spring Framework 6.2.19(수정 버전 7.0.9 뿐). **12-04 에는 기준 미충족** → 12-23 배포 이미지 7개는 **CRITICAL 0 · HIGH 0**([스캔](./docs/evidence/image-scan-20261223/README.md)) | 2026-12-04 | [`docs/evidence/phase2/trivy/`](./docs/evidence/phase2/trivy/) |
| 검색/조회 처리량 (Read) | 2,000~5,000+ RPS, p95 < 50ms | 엣지 캐시 포함 **5,000 RPS 503 0건 · p95 중앙 2.8~4.1 ms**. 캐시를 끄면 2,000 RPS p95 47.1~81.1 ms(첫 실행 189.3 ms), 3,500 RPS 503 13.78% — **서비스 기준 미달** (§3-8-6) | 2026-12-23 | [`sre/reports/01-read-spike-edge-cache/`](./sre/reports/01-read-spike-edge-cache/README.md) |
| Cache Hit Ratio (카탈로그 L1+Redis) | > 95% | **0.9905~0.9911** (§3-8-6) | 2026-12-23 | [`sre/reports/`](./sre/reports/) |
| 선착순 주문/결제 (Write) | 500~1,000+ TPS | 12.15(12-04) → 138.9(0.2.9) → 192.7 / 238.8 → **207.4 / 206.4 TPS**(재고 0.2.12) → 현재 배포본 **178.1 / 200.4** — **미달** (§3-8-8) | 2026-12-23 | [`02-write-host-cpu/`](./sre/reports/02-write-host-cpu/README.md) · [`02-write-refund-fix/`](./sre/reports/02-write-refund-fix/README.md) |
| 클러스터 E2E 초과판매 / 중복결제 / 원장 오차 | 0 / 0 / 0 | 평시 부하 **0 / 0 / 0.00** · **Redis 장애 중 초과판매 214** → 이후 수정, 재측정 0 (TS-062) | 2026-12-04 | [`sre/reports/`](./sre/reports/) |
| CNPG Primary Failover MTTR | < 30s | 23.3 / 24.5 / 24.0 초(12-04) → **33.1 / 27.7 / 27.0 초**(주문 0.2.13, 유실 0). **3회 중 1회 초과**. 응답을 받은 시각 기준으로 다시 계산(TS-144) | 2026-12-23 | [`sre/reports/e3-cnpg-kill-0.2.13/`](./sre/reports/e3-cnpg-kill-0.2.13/README.md) |
| Argo Rollouts Canary 자동 롤백 | < 60s | **20.2 ~ 21.9 초 (6회, 불량 유형 1종 · 20% 단계)** → 12-23 지연 주입 4회 **6.4~9.6초**([E2](./sre/reports/e2-canary-delay-0.2.13/README.md)) | 2026-12-04 | [`docs/evidence/phase3/cicd/`](./docs/evidence/phase3/cicd/) |
| Gatekeeper 위반 차단 | 100% 거부 | **위반 5종 중 5종 거부** — Gatekeeper 4종 · PodSecurity 1종(privileged Pod, TS-024), 정상 1종 통과 (`ticketing` NS 강제) | 2026-12-04 | [`docs/evidence/phase3/secops/`](./docs/evidence/phase3/secops/) |
| 5-Pillar Trace ↔ Log ↔ APM 연동 | 100% | 12-04 는 Kafka 이후 끊김(§3-3). 12-05 수정 뒤 201 주문 표본 1,000/1,000 연결. 게이트웨이와 카탈로그는 12-06 부터 Scouter 를 빼 APM 은 5개 서비스만 | 2026-12-05 | [`docs/evidence/phase4/`](./docs/evidence/phase4/) |

> 위 테스트·Trivy 수치는 Gate 2 검증자가 `clean build integrationTest --rerun-tasks --no-build-cache` 와 Trivy 재실행으로 **독립 재현**했다(2026-12-04).

### 3-1. Phase 2 클러스터 배포 실측 (Gate 2 검증값, 2026-12-04)

| 항목 | dev | prod |
|---|---|---|
| Deployment | 7 / 7 Ready (전부 dev-w1), 재시작 0 | 파드 19개 (3·3·3·3·3·2·2), 워커 3대 균등 분산, 재시작 0 |
| 실행 이미지 | 전부 `0.1.3`, 다이제스트가 레지스트리·dev·prod 에서 일치 | 동일 |
| E2E 스모크 (`infra/k8s/scripts/smoke.sh`) | **38 PASS / 0 FAIL** | **38 PASS / 0 FAIL** |
| 대사 (스모크 시점) | 주문 9건, 차변 = 대변 = 3,960,000, 차이 0 | 주문 4건, 차변 = 대변 = 1,760,000, 차이 0 |
| Kafka 컨슈머 lag | 0 | 0 |
| 노드 사용량 | dev-w1 CPU 222m(5%) · 메모리 4254Mi(43%) | 워커 CPU 3% · 메모리 29 ~ 33% |
| 워커 requests / Allocatable | CPU **82%**(80% 기준 초과) · 메모리 70% | CPU 51 ~ 56% · 메모리 58 ~ 60% |
| 워커 limits / Allocatable | CPU 377% · 메모리 123% | CPU 231 ~ 245% · 메모리 107 ~ 113% |

**클러스터 위 동시 주문 정합성 (dev, 재고 20 / 동시 주문 60건, 정합성 확인용 — 처리량 측정 아님)**

| 관측 | 값 |
|---|---|
| HTTP 응답 | 201 × 20 · 409(매진) × 5 · **503 × 35** |
| 초과판매 | **0** (PAID 20 = 재고 20, 최종 재고 0) |
| PAID 주문 = 결제 = 분개 | 20 = 20 = 20 |
| 분개 차변합 = 대변합 = PAID 금액합 | 4,400,000 = 4,400,000 = 4,400,000 |
| 미발송 outbox | 0 |

- 503 × 35 는 게이트웨이 `orders` 서킷브레이커가 버스트에서 열려 정상 요청을 거절한 것(정합성은 유지, **가용성 결함** — 원인 미확정, [`docs/known-limitations.md`](./docs/known-limitations.md)).
- 증빙: [`docs/evidence/phase2/gate2/`](./docs/evidence/phase2/gate2/), [`docs/evidence/phase2/deploy/`](./docs/evidence/phase2/deploy/)

---

#### 3-1-1. Gate 2 재검증 (2026-12-05 05시 KST, `gate-verifier` ALL PASS, 앱 0.2.5)

| 기준 | 검증자 실측 |
|---|---|
| ① 빌드·테스트 | `--rerun-tasks --no-build-cache` 로 unit **52** + integration **98** = 150, 실패 0 · 오류 0. 에이전트 jar 필요 테스트 4건은 `OTEL_AGENT_JAR` 지정 시 전부 PASS |
| ② 동시성 불변식 | `hundredThreadsAgainstStock40_exactly40Succeed_oversellZero`, `hundredThreadsAgainstStock30_exactly30Paid_oversellZero`, `sameEventDeliveredConcurrentlyPostsExactlyOneJournal`, `hundredOrdersReconcileWithZeroDifference` 등 PASS. assertion 완화·`@Disabled` 0 |
| ③ Trivy (실행 중 digest 9개) | 서비스 7개 **CRITICAL 0 / HIGH 0** · `nginx-edge:1.31.7-alpine3.24-b1` CRITICAL 0 / HIGH 26 · `nginx-prometheus-exporter:1.5.3` CRITICAL 0 / HIGH 8 (Go 의존성) |
| ④ 배포·스모크 | dev 7/7 · prod 19/19 Running·Ready, 재시작 0, 태그 0.2.5, 전 컨테이너 `runAsUser 10001`·requests/limits 명시, `:latest` 0. smoke dev·prod **RESULT PASS** (prod 대사: 주문 37,900 건, 차변 = 대변 = 8,126,026,000, 차이 0) |

```mermaid
flowchart LR
  A["0.1.x<br/>Spring Framework 6.2.19<br/>CRITICAL 2/이미지"] -->|"Boot 4.0.10 · FW 7.0.11"| B["0.2.x<br/>서비스 CRITICAL 0"]
  C["exporter 1.5.1<br/>Go stdlib CVE-2025-68121"] -->|"1.5.3 (go1.26.6)"| D["CRITICAL 0"]
```

### 3-2. Phase 3 보안·GitOps 실측 (Gate 3 검증값, 2026-12-04)

| 항목 | 실측 |
|---|---|
| Terraform | `fmt`·`validate` 통과, apply 24 리소스, 재 plan "No changes" |
| Gatekeeper (prod) | 템플릿 3 · 제약 6. `ticketing`(deny) 위반 **0**, `data`(dryrun) 위반 12 (전부 Strimzi Kafka 라벨, TS-016). 위반 매니페스트 5종 **전부 거부**, 정상 1종 통과 |
| CiliumNetworkPolicy | dev 9 · prod 9, 전부 Ingress + Egress(+ kube-dns :53). 허용/차단 검증 **18 / 18** (dev, prod). 실제 catalog 파드에서 외부 `1.1.1.1:443`·타 서비스 직접 호출 차단, Hubble `Policy denied DROPPED` 관측 |
| Trivy Operator | 서비스 이미지 7종 각 CRITICAL 2 / HIGH 0 (로컬 스캔과 일치). **nginx 사이드카 CRITICAL 3 / HIGH 33, curl 프로브 이미지 CRITICAL 5 / HIGH 16** (TS-027, 미해결) |
| Vault (platform, TLS) | 동적 DB 계정 발급 → SELECT 성공 · INSERT 거부(RO) → revoke 후 접속 실패, TTL 만료 후 접속 실패. 대상 DB 는 `catalog` 1개 |
| **Argo Rollouts 카나리 자동 롤백** | 불량 배포 → 복귀 **20.2 ~ 21.5 초 (5회)** + 검증자 재실행 **21.9 초**. 분석 실패 감지 → 복귀 0.8 ~ 1.6 초. 그동안 게이트웨이 1 req/s 실패 응답 0 |
| 정상 카나리 승격 | 87.4 초 · 93.8 초 (비-200 0건) |
| ArgoCD | `ticketing-dev` · `ticketing-prod` `Synced & Healthy` (소스: 클러스터 내부 gitsnap, 수동 Sync, 대상 클러스터 SA 는 Secret 읽기 불가) |
| CI (`infra/cicd/pipeline.sh`) | 빌드·테스트·이미지 PASS → **Trivy 단계에서 실패(CRITICAL 14)** — 임계 완화 없음, 의도된 동작 |
| 회귀 | `smoke.sh` dev · prod 각 38 PASS |

**롤백 수치의 한계(반드시 함께 읽을 것)**: 불량 유형 1종("기동은 되나 API 404")만 실증, 20% 단계에서 실패해 카나리 파드 제거만으로 복귀(50% 단계 실패 관측 1건은 10.9초, 정식 측정 아님), 트래픽 분할은 파드 수 비율이라 정밀 가중치 아님, 분석은 Prometheus 가 아닌 job 프로브.

**실습 환경 타협(운영이라면 바꿔야 함)**: Gatekeeper 웹훅 `failurePolicy: Ignore`, dev PG NodePort 30532 노출, Vault unseal 키·root 토큰을 한 파일(git 제외)에 보관, ArgoCD HTTP 30080 개방.

- 증빙: [`docs/evidence/phase3/secops/`](./docs/evidence/phase3/secops/), [`docs/evidence/phase3/cicd/`](./docs/evidence/phase3/cicd/) · 문서: [`secops/README.md`](./secops/README.md), [`infra/cicd/README.md`](./infra/cicd/README.md)

---

### 3-3. Phase 4 관측 실측 (2026-12-04, 구현 측 실측 + Gate 4 검증자 독립 재현)

| 항목 | 실측 |
|---|---|
| 수집 범위 (검증자 확인) | prod: 서비스 actuator 19 · edge nginx 3 · CNPG 3 · Redis 3 · Kafka 1 · Hubble 4 · kube-state-metrics 1 / dev: actuator 7 · CNPG 2 · Redis 3 · Kafka 1 · Hubble 2. `up == 0` 0건. Loki 스트림 prod 96 · dev 6 |
| Grafana datasource | 4개, `isDefault: true` **1개** (충돌 0) |
| 대시보드 · 규칙 | 5종(쿼리 98 / 98 실행) · 규칙 39 + 관측 스택 자체 감시 6 = 45, `promtool` 통과 |
| **주문 1건 5-Pillar 교차 조회** (구현 측 3건) | Tempo 동기 구간 **연결** (32 ~ 36 스팬, 3 서비스) · Tempo Kafka 이후 구간 **끊김** · Loki **부분** (2 ~ 5줄) · Prometheus **연결** (exemplar 22 ~ 27) · Hubble **시간창·워크로드 상관만** (L7 0) · Scouter **연결** (XLog 6건, `traceparent` 헤더 문자열 매칭) |
| 같은 조회의 검증자 재현 (Tempo 다운 시점) | Tempo **안 됨** · Loki 부분(2줄) · exemplar 0 · Hubble 290 flow · Scouter 연결(6건) |
| JVM 에이전트 2종 적용 영향 (prod) | 파드 메모리 +100 ~ 130 Mi (최대 459 Mi / limit 768 Mi ~ 1 Gi), 기동 +3 ~ 4 초, 재시작·OOM 0 |
| Tempo OOM (TS-045) | limit 1 Gi 에서 기동 5 ~ 7초 뒤 OOMKilled. 원인: 재기동 시 WAL 블록을 parquet 로 완성하는 임시 메모리(힙 1.09 GB). 수신 스팬 약 117 개/초, 그 60% 가 `OutboxRelay.poll`. 조치 후 피크 약 1.2 GiB → limit 2 Gi |
| 관측 스택 자체 알림 | Tempo 가 죽어 있는 상태에서 규칙을 먼저 넣어 `ObsStackContainerRestarting`·`OOMKilled`·`PodCrashLoop` firing → AlertManager 도달 확인 |
| 실제로 울리고 있는 알림 | `KafkaDLQNotEmpty` (prod `order.paid.dlq` 12건 · dev 16건 — 검증 스크립트 마커 메시지 잔여) |

- (2026-12-04 기록) "100% Trace 연결" 목표는 당시 **미달**. 아래 3-3-1 에서 해소. 증빙: [`docs/evidence/phase4/`](./docs/evidence/phase4/) · 문서: [`observability/README.md`](./observability/README.md)

#### 3-3-1. Gate 4 재검증 (2026-12-05, `gate-verifier` ALL PASS, prod 앱 0.2.4)

```mermaid
flowchart LR
  GW["edge-gateway<br/>POST orders"] --> OP["order-payment<br/>outbox INSERT"]
  OP --> INV["inventory-lock<br/>reserve/confirm"]
  OP -->|"outbox publish (원 trace 복원)"| K[("Kafka<br/>order.created / order.paid")]
  K --> ST["settlement-ledger<br/>process"]
  K --> NA["notification-audit<br/>process"]
```

| 항목 | 검증자 실측 |
|---|---|
| 대시보드 쿼리 | `verify-dashboards.py prod` → `queries=107 empty=0 error=0` |
| 규칙 | promtool 4파일 SUCCESS (25+16+6+11 = **58**), Prometheus 5그룹 health≠ok **0** |
| datasource `isDefault` | Prometheus 1개만 (충돌 0) |
| Kafka 경계 trace | 최근 1h prod `status=201` trace 40건 → **CONNECTED 40 / BROKEN 0**. 예: `d522c67a…` 5서비스 49스팬, Kafka 스팬 11 |
| 부하 중 연결률 (SRE 측정, 검증자 표본 재확인) | 부하 02(0.2.4) 201 주문 **1,000 / 1,000 CONNECTED** — 검증자 무작위 40건 재실행 40/40 |
| 판정 스크립트 기준 | `NO_PUBLISH` 는 outbox INSERT·inventory 스팬이 모두 없을 때만. 발행 대상인데 Kafka 스팬 0 이면 BROKEN 유지(완화 아님, 코드 검토) |
| 관측 스택 안정성 | 클러스터 OOMKilled **0**, tempo-0 restart 0 (메모리 405Mi / limit 2Gi). Tempo delete-pod 재시험: Ready +73s, 이전 trace 조회 200 |
| Grafana | CPU limit 500m → 1000m (직전 11h throttling 비율 0.28~0.40) |
| 한계 | Tempo 부하 검증은 약한 부하(최대 57.7 req/s). Alertmanager 외부 발송 없음. 게이트웨이 403 거절 trace 는 스크립트가 BROKEN 으로 표기(비차단, 기존 동작) |

- 증빙: [`docs/evidence/phase4/`](./docs/evidence/phase4/) · [`sre/reports/02-after-0.2.4/`](./sre/reports/02-after-0.2.4/) · TS-111 ([`docs/troubleshooting/README.md`](./docs/troubleshooting/README.md))

### 3-4. 계획에 없던 실제 장애 — 호스트 슬립 (2026-12-04, TS-046 ~ 052)

노트북 덮개가 닫혀 Mac 이 잠들면서 VM 9대가 통째로 멈췄다. 계획한 카오스 실험이 아니라 **실제로 일어난 전체 장애와 복구**다.

| 시각 (KST) | 사건 |
|---|---|
| 15:39:55 | 덮개 닫힘 → 슬립 시작 (15:46:41 완전 슬립) |
| 15:55:02 | Wake |
| 16:04:02 | 노드 9 / 9 도달 (**wake 후 약 9분**) |
| ~16:05 | VM 시계가 **685초** 뒤처진 것을 발견, 수동 교정 |
| 16:10 / 16:15 | prod / dev 파드 정상 (**약 15분 / 20분**) |
| 16:24 | prod PostgreSQL 복제 정상 (분기된 레플리카 재클론) |
| 16:29 | `smoke.sh prod` 38 PASS — **완전 정상화, wake 후 약 34분** |

| 항목 | 결과 |
|---|---|
| 데이터 유실 | PostgreSQL **없음** (분기 구간 WAL 에 COMMIT 0건, 주문·분개 28 = 28). Redis **없음 확인** (PG 예약 30행 = Redis 예약 키 30개; 슬립 직전 재고 수치와의 직접 비교는 불가) |
| 자동 복구된 것 | 노드 Ready, 파드 재스케줄, Sentinel 페일오버, CNPG 페일오버, dev 의 HPA 과확장 → Kafka Pending → Alloy CrashLoop 연쇄 |
| **수동 조치가 필요했던 것** | VM 시계 교정(chrony 가 step 하지 않음), 분기된 PG 레플리카 재클론, Vault unseal, 새 Redis master 에 재연결하지 못한 카탈로그 파드 2개 재시작 |
| 알림 | 일부만 감지 (타깃 다운·수집기 무응답·파드 재시작·복제 지연 1.5분). **못 잡음**: 노드 NotReady, 시계 지연, 복제 중단, Vault 봉인, Redis 페일오버 |
| 재발 방지 | chrony `makestep 1.0 -1` 9대 적용, `status.sh` 에 호스트-VM 시계 차이 경고, `host-awake.sh`·`fix-clock.sh` 추가. **덮개를 닫으면 여전히 잠든다** (`sudo pmset -a disablesleep 1` 은 사용자 결정) |

- 증빙: [`docs/evidence/phase4/host-sleep/`](./docs/evidence/phase4/host-sleep/) · 런북: [`sre/runbooks/2026-12-04-host-sleep.md`](./sre/runbooks/2026-12-04-host-sleep.md)

---

### 3-5. Phase 5 부하·카오스 실측 (2026-12-04 16:36 ~ 17:06, 앱 0.1.x 축소 실행 — 이력. 현재 값은 §3-7)

**결론**: 평시 부하에서는 초과판매·중복결제·원장 차이가 모두 0 이었지만, **Redis master 장애 중에는 재고 600 에 814 건이 팔렸다(초과판매 214)**. PostgreSQL primary 장애는 쓰기 약 20 초 중단으로 끝나고 커밋된 주문을 잃지 않았다. 처리량은 목표에 크게 못 미쳤고, 원인은 서버 용량이 아니라 **게이트웨이 bulkhead(파드당 동시 25)** 다.

| 실험 | 조건 | 결과 | 판정 |
|---|---|---|---|
| 05 게이트웨이 버스트 | 동시 10 ~ 150 (수준당 1회), 기본 속도 제한 | 503(게이트웨이): 10 ~ 40 → 0, 60 → 2, 100 → 25, 150 → 75. 파드별 도착이 25 를 넘은 구간은 **정확히 25 건만 통과, 초과분이 503** | G1 원인 **확증** (bulkhead 거절이 서킷브레이커 실패로 집계) |
| 02 선착순 경합 | 500 VU, 재고 1,000, 수요 1,500, 기본 속도 제한, 토큰 재사용 | 201 × 985 · 409 × 248 · 402 × 15 · 429 × 352 (+대기열 429) · **503(게이트웨이) × 4,128 = 주문 시도의 72%** · 구간 **12.15 TPS** | 처리량 목표(500 ~ 1,000 TPS) **미달** |
| 02 정합성 | 사후 SQL | 초과판매 **0** · 중복결제 **0** · 원장 차이 **0.00** · "환불됐는데 좌석 팔림" 15 건(1.5%, 한계 5) | 3대 불변식 통과, 한계 5 **재현** |
| E3 PostgreSQL primary 종료 | Chaos Mesh pod-kill, 1Hz 쓰기 프로브, 3회 | 쓰기 중단 **20.31 / 23.18 / 20.27 초** (평균 21.25), 승격 21.9 ~ 22.3 초 | 목표(< 30 초) **충족** (컨트롤 플레인 생존 조건) |
| E3 데이터 | 201 응답 주문 55 + 46 + 47 = 148 건 | 새 primary 에 **전부 존재 (유실 0)**, 레플리카 분기(TS-047) 미재현 | 동기 복제 RPO 0 확인 (소량 쓰기 조건) |
| E4a Redis master 파드 kill | 02 부하 중 | 7 초 만에 재기동, 승격 없음, 유실 없음 | 한계 2 미발현 |
| **E4d Redis master pod-failure 45 초** | 재고 600, 60 VU × 25 | 승격 2.8 초, **PAID 814 > 재고 600 → 초과판매 214 건**, 원장은 정확히 일치 | **한계 2 실제 재현** |
| E4 재연결 | 승격 2 회 | catalog · queue · inventory · order 전부 새 master 로 자동 재연결 | TS-051 미재현 (표본 2) |
| Chaos Mesh 2.8.9 | containerd 2.2.1 + Cilium | 약 3 분 만에 설치, PodChaos 정상 동작 | NetworkChaos 는 미시험 |
| 관측 스택 | 부하 중 | Tempo · OTel Collector 재시작 0 | TS-045 수정 유지 |
| 호스트 | 02 본실행 | idle 평균 45.2%, 최저 14.8%, k6 CPU 최대 282% (dev 클러스터 켠 상태) | 발생기 병목 여부 단정 불가 |

**해석 시 주의**: 표본이 작다(05 수준당 1회, E3 3회, E4 승격 2회). 속도 제한을 기본값으로 둬서 서버 처리 용량 자체는 측정되지 않았다. 02 는 입장 토큰 재사용 조건이라 신규 사용자 기준 TPS 가 아니다. E4 는 승격을 일으키려고 pod-failure 로 주입했다.

**최종 상태**: `smoke.sh prod` 38 PASS. `verify.sh prod` 는 Kafka 라운드트립 1 건 FAIL — 부하로 `order.paid` 가 5,479 건으로 커져 처음부터 읽는 검사가 20 초 안에 끝나지 않음(TS-056, 검증 스크립트 한계, ISR·lag 정상).

- 결과 원본: [`sre/reports/README.md`](./sre/reports/README.md) · 런북: [`sre/runbooks/`](./sre/runbooks/)

---

### 3-6. 게이트웨이 병목 수정과 재측정 (2026-12-04 17:30 ~ 17:50, edge-gateway 0.1.3 → 0.1.4)

**결론**: 게이트웨이의 숨은 동시 제한(라이브러리 기본값 25)과 서킷브레이커 연쇄는 **고쳤다** — 같은 부하에서 게이트웨이 503 이 4,128 → 526, 버스트 시험에서는 전 수준 0. 그러나 선착순 성공은 **985 → 405 로 줄었다**. 앞단이 열리자 병목이 **재고 서비스의 DB 연결 풀(20개)** 로 옮겨갔다. 초과판매·중복결제·원장 차이는 0 으로 유지됐다.

| 항목 (선착순 02, 같은 조건) | 수정 전 | 수정 후 |
|---|---|---|
| 주문 시도 | 5,737 | 9,816 |
| 성공(201) · 구간 TPS | 985 · 12.15 | **405 · 5.59** |
| 503 게이트웨이 | 4,128 | 526 (한도 100 의 정상 거절, 서킷 실패 0) |
| 503 주문 → 재고 불가 | 9 | **7,125** (재고 서비스 Hikari 타임아웃 +1,258, confirm 500 × 1,203) |
| "환불됐는데 좌석 확정 잔존" (한계 5) | 15 | **486** |
| 초과판매 · 중복결제 · 원장 차이 | 0 · 0 · 0.00 | **0 · 0 · 0.00** |
| 호스트 CPU 유휴 최저 | 14.8% | **1.25%** (발생기 영향 배제 불가) |

- 새로 드러난 운영 위험: HPA 가 주문 서비스를 7개까지 늘리자 4번째 이후 파드가 `too many connections for role` 로 기동 실패(DB 롤당 연결 한도, TS-060).
- 단위 테스트 40 + 통합 23 통과(신규 `CircuitBreakerBulkheadTest` 5건). dev · prod 스모크 38 PASS, ArgoCD Synced & Healthy.
- 상세: [`docs/performance/bottleneck-analysis.md`](./docs/performance/bottleneck-analysis.md) §4 · 원본: [`sre/reports/after-gateway-fix/`](./sre/reports/after-gateway-fix/)

---

### 3-7. Phase 5 재측정 (앱 0.2.0 → 0.2.5, 2026-12-05) — Gate 5 독립 검증 결과: **FAIL**

**결론**: 데이터 정합성 목표는 현재 버전(0.2.5)에서 충족했다. Redis master 장애 중 초과판매는 **214 → 0** 이 됐고, 검증자가 prod 에서 직접 돌린 부하에서도 초과판매·중복결제·원장 차이가 0 이다. 카나리 자동 롤백은 분석 주기 변경 후 재측정에서 목표를 충족했다(8.4~14.3 초). 그러나 **쓰기 처리량·읽기 스파이크·HPA 연쇄 목표는 미달**이라 Gate 5 는 FAIL 이다. 부하 발생기가 클러스터와 같은 맥북이라 서버 한계와 발생기 한계를 분리하지 못했다.

```mermaid
flowchart LR
  A["0.1.x<br/>게이트웨이 bulkhead 25<br/>12.15 TPS"] --> B["0.1.4<br/>재고 DB 풀 병목<br/>5.59 TPS"]
  B --> C["0.2.0<br/>재고 행 잠금 직렬화<br/>4.9~7.7 TPS"]
  C --> D["0.2.2 재고 16 버킷<br/>잠금 대기 0<br/>30~48 TPS"]
  D --> E["0.2.5<br/>병목: 주문 DB 풀 6 + 동기 복제 커밋<br/>48.5 TPS (목표 500+)"]
```

| 실험 | 최신 버전 | 검증자 확인 실측 | 판정 |
|---|---|---|---|
| 02 선착순 (500 VU, 재고 1,000) | 0.2.5 | 201 = 1,000 = PAID 1,000 · **48.5 TPS** (20.6 초 창) · p95 2,411 / p99 2,853 ms · 초과판매 0 · 중복결제 0 · 원장 차이 0.00 · PG deadlock 0 | 정합성 PASS · **처리량 FAIL** |
| 02 검증자 직접 재실행 (100 VU, 재고 200) | 0.2.5 | 201 = 200 = PAID 200 · 33.4 TPS · 정합성 전부 PASS | 정합성 PASS |
| 01 읽기 스파이크 | 0.2.0 | 평균 1,222 RPS, 201,750 요청 중 429 가 60% · 목록 p95 19.96 ms | **FAIL** (속도 제한·발생기) |
| 03 HPA 연쇄 | 0.2.2 | catalog 3→5, gateway 3→4 만 확장. 나머지 5개 미확장 (게이트웨이 429 가 뒤쪽 CPU 를 묶음) | **미입증** |
| 04 소크 | 0.2.2 | 30 분 50 RPS, 초과판매·원장 차이 0, 재시작 0. notification-audit 힙 +14~17% | 통과 (단, 30 분) |
| E1 WAS kill | 0.2.0 | Ready 복귀 5.59 초(유휴) / 8.18 초(부하) · 부하 중 고아 주문 1건 (한계 4) | MTTR PASS |
| E2 카나리 지연 주입 | 0.2.5 + 분석 주기 변경(TS-073) | **재측정 후 PASS (검증자 확인)**: 주입→abort 300ms **8.4 / 14.32 / 8.93 초** · 450ms **8.69 초** · 700ms **10.06 초** (n=5, 임계 p95 ≤ 1.0s · 오류율 ≤ 10% · failureLimit 0 · 표본 8 불변). 정상 배포 3회 오탐 0. 이전: 96.6 / 110.0 초, 700ms 미롤백. **한계**: 카나리 Ready 이후 주입에 한정 — Ready 이전 주입(TS-105)은 progressDeadline 180초 abort 경로로 미시험(최대 약 180초). run1 preflight 실패로 무효, run2 복구 롤링 중 카탈로그 프로브 1건 실패 | **PASS (조건부)** |
| E3 PG primary kill | 0.1.x | 쓰기 중단 20.31 / 23.18 / 20.27 초 · 커밋된 148 건 유실 0 | PASS (재측정 필요) |
| E4d Redis master 장애 45 초 | 0.2.5 | PAID 600/600 ×2 · 초과판매 0 · 중복결제 0 · 원장 0.00 · Redis 보존식 hold 만료 후 0 (직후 +12/+7) · Sentinel 승격 2.1~2.2 초 | PASS |
| E5 Kafka broker kill | 0.2.2 | 4,800 발행 = 4,800 소비 · ISR 복구 17.83 초 · outbox 적체 550 → 0 (71 초) | PASS |
| E6 Redis 네트워크 고립 | 0.2.0 | 승격 7.59 초 · Redis 보존식 +59 (한계 3) | 한계 재현 |
| PDB | 0.2.2 | 1차 축출 201, 66 ms 뒤 2차 축출 429 거절 | PASS |
| 런북 | — | 4종 + 템플릿 | PASS |

**미달 원인 (실측 근거)**
- 처리량: 재고 버킷화(TS-100/110)로 재고 DB 잠금 대기는 0 이 됐다. 이제 order-payment 스레드 39 개 중 29 개가 주문 DB 연결 풀(6) 대기이고, 주문 DB 커밋은 동기 복제(SyncRep) 대기다. 풀 확대는 시험하지 않았다(가설).
- E2 (해결): 롤백이 늦은 이유는 분석 주기 대기(interval 10s + 순차 측정)였다. 판정식은 그대로 두고 interval 5s·8요청 동시로 바꿔 8.4~14.3 초가 됐다(TS-073). 근거 [`sre/reports/e2-canary-delay-v2/`](./sre/reports/e2-canary-delay-v2/).
- 01·03: nginx 속도 제한(IP 당 100 r/s)과 단일 IP 발생기 조건이다. 서버 한계는 측정하지 못했다.

이번 재측정에서 고친 결함: Redis 페일오버 후 옛 master 쓰기 유실(TS-101 후속, SentinelSwitchGuard), 만료 sweeper 경쟁, 덜 팔림 이중 계산(후속 4), 재고 버킷 deadlock(TS-112), Kafka trace 단절(TS-111).

- 원본: [`sre/reports/README.md`](./sre/reports/README.md) §6~§9 · [`sre/reports/02-after-0.2.5/`](./sre/reports/02-after-0.2.5/) · [`sre/reports/e4-redis-kill-v5/`](./sre/reports/e4-redis-kill-v5/)

### 3-8. 0.2.6 실측 기록 (2026-12-05 12시 KST) — 이후 재검증 결과는 §3-8-2(12-06 새벽)·§3-8-3(12-06 주간)

> 이 절은 구현 측 실측 기록이다. `gate-verifier` 재검증 전이므로 Phase 5 판정은 위 §1 의 **FAIL 그대로**다.

```mermaid
flowchart LR
  A["0.2.5<br/>쓰기 48.5 TPS"] --> B["DB 한도 200→300<br/>주문 풀 6→15 (TS-121)"]
  B --> C["쓰기 49.3 TPS (단일 IP)<br/>87.2 TPS (분산 20파드)<br/>병목: PG 커밋(WAL+SyncRep)"]
  A --> D["분산 부하 생성기<br/>(파드별 IP, 속도제한 유지)"]
  D --> E["읽기 1,000 RPS 통과<br/>2,000 RPS 503 37.3%<br/>병목: edge-gateway CPU·OOM (TS-124)"]
  D --> F["HPA 연쇄 확인<br/>gateway·queue 31s → catalog 181s"]
  A --> G["0.2.6: Redis 쓰기거부 → 503<br/>min-replicas 1/10 prod 적용 (TS-123)"]
```

| 항목 | 목표(DEVELOPMENT_PLAN §2) | 실측 | 정합성 | 원본 |
|---|---|---|---|---|
| 쓰기, 풀 15, 500VU·재고 1,000 (호스트 k6) | 500~1,000 TPS | 49.3 TPS, p95 2,687 ms | PASS | [`02-after-pool15/run1-500vu-1000`](./sre/reports/02-after-pool15/) |
| 쓰기, 분산 20파드 800VU·재고 20,000 | 500~1,000 TPS | 87.2 TPS(20,000건/229초), 파드별 p95 중앙 4,586 ms, 주문 429 0 | PASS(초과판매 0·중복결제 0·원장 0.00) | [`02-after-pool15/run2-distributed-20pods-stock20000`](./sre/reports/02-after-pool15/) |
| 읽기 스파이크 (분산) | 2,000~5,000 RPS, p95<50ms | 1,000: 503 0.24% / 2,000: 503 37.3% / 3,500: gateway OOM 3 / 5,000: 미실행(중단 기준) | — | [`01-read-spike-distributed/`](./sre/reports/01-read-spike-distributed/) |
| HPA 연쇄 (분산 40파드, 400→3,200 RPS) | 연쇄 확장 | gateway·queue 31s, catalog 181s 확장. 쓰기 서비스는 이 시험에서 미확장(02 run2 에서는 3→8) | PASS | [`03-hpa-distributed/`](./sre/reports/03-hpa-distributed/) |
| 맥 절전 후 정합성 (2026-12-05 08:55~09:14 절전) | 0 | 초과판매·중복결제·원장 0 | PASS | [`post-sleep-integrity-20261205/`](./sre/reports/post-sleep-integrity-20261205/) |
| 0.2.6 prod 배포 | — | 7개 서비스 0.2.6, `verify.sh prod`·`smoke.sh prod` RESULT PASS, Redis `min-replicas-to-write 1 / max-lag 10` 3대 적용 | — | TS-122·TS-123 |
| Redis 장애 재실험 (E4d v6, 0.2.6 + min-replicas) | 초과판매 0 | master kill run1·run2: 초과판매 0, Redis 보존 오차(I3) 직후 +3 / +2 (`verify.txt` 기준. run2 의 직후 별도 점검은 +3) (v5 는 +12 / +7) → hold 만료 후 0. 네트워크 고립(partition1): 초과판매 0, I3 직후 **+12**, 만료 후 재검증은 **실험 중단으로 미실행**. 응답코드 분포 분석 미완 | 초과판매·중복결제·원장 0 (I3 직후 FAIL 판정 그대로) | [`e4-redis-kill-v6/`](./sre/reports/e4-redis-kill-v6/) |

- 새로 발견한 결함: verify 프로브가 DLQ 오염(TS-122, 수정), Redis 쓰기 거부가 500 으로 나감(TS-123, 0.2.6 수정), 게이트웨이 메모리 한계·OOM(TS-124, 12-06 수정: 2,000 RPS 503 37.3%→7.0%, OOM 0 — TS-126 힙 플래그 덮어쓰기 결함 포함), 쓰기 병목은 PG 커밋 경로(TS-125, 동기복제 유지 결정으로 미변경).
- 운영 사건: 2026-12-05 08:55 덮개 닫힘 절전으로 VM 정지 → 09:14 깨어남 후 약 15분 연결 불가 → 자동 복구. 장시간 측정은 전원 연결·덮개 열림 필요.
- 작업 경위 전체: [`docs/reports/worklog-2026-12-04_05.md`](./docs/reports/worklog-2026-12-04_05.md)

#### 3-8-1. 중단 시점 상태와 다음 세션 할 일 (2026-12-05 12:20 KST, 사용자 요청으로 실험 종료)

- 클러스터: 기록 직후 VM 9대 모두 정상 종료(12:30). 종료 직전 상태: prod 69 파드 Running, 앱 0.2.6, Redis master redis-1 (replica 2), PG primary pg-main-2. chaos 잔여물·`loadgen` NS 없음. 옛 canary 분석 Error 파드 1개(`canary-http-probe.9`, 무해) 남음.
- 중단된 작업: E4d v6 partition1 의 만료 후 재검증·응답코드 분석, 포트폴리오 갱신(파일 미수정), Gate 5 재검증.

```mermaid
flowchart TD
  N1["1. E4d v6 partition1 분석 마무리<br/>(I3 +12 가 만료 후 0 인지, 503/500 분포)"] --> N3
  N2["2. 게이트웨이 OOM 수정 (TS-124)<br/>메모리 limit·힙·bulkhead → 1,000~2,000 RPS 재측정"] --> N3
  N3["3. Gate 5 gate-verifier 재검증<br/>원래 목표 대비 FAIL 유지 + 환경 실측 기준 재설정안(사용자 승인 필요)"] --> N4
  N4["4. Phase 6 포트폴리오 갱신 (portfolio-architect)<br/>Table 6 stale: 98/5 → 107/0"] --> N5["5. 커밋·푸시"]
```

- 사용자 결정 대기: Gate 5 목표 재설정 여부(쓰기 500~1,000 TPS·읽기 2,000~5,000 RPS 는 이 환경에서 미달로 실측됨), `ops.verify.probe` 토픽의 CONTRACTS.md 등재.

---

#### 3-8-2. 재개 세션 (2026-12-05 23:50 ~ 12-06 02:40 KST)

| 항목 | 결과 | 근거 |
|---|---|---|
| E4d v6 partition1 만료 후 재검증 | I3 +12 → **0**, RESULT PASS. +12 는 PG 확정·Redis 미확정 hold 12건(clamp `ignored=12`)이 만료 전까지 남아 있던 것. 클라이언트 503 0 | `sre/reports/e4-redis-kill-v6/partition1/analysis-post-expiry.md` |
| TS-124 게이트웨이 수정 (prod, Argo Sync) | limit 1Gi·CPU 2·HPA max 8·힙 55%. 2,000 RPS: 503 **7.04%**, dropped 0, p95 중앙값 1,097 ms, OOM 0 | `sre/reports/01-read-spike-after-ts124/` |
| TS-126 (신규) | 이미지 `JDK_JAVA_OPTIONS` 가 `JAVA_TOOL_OPTIONS` 힙 설정을 덮어씀 — 게이트웨이만 덮어써서 수정, 나머지 6개는 영향 범위로 기록 | TS-126 |
| TS-127 (신규, 작업자 실수) | 3,500 RPS 재측정 중 생성기 메모리 증설 → 워커 노드 SystemOOM 13건, prod-w3 일시 NotReady. 3,500 결과 없음. 사후 verify·smoke PASS | TS-127 |
| 다음 병목 | catalog-search (HPA max 8, CPU 166%/70%, 게이트웨이 catalog bulkhead 가용 0) | v2 `hpa-after.txt`, `gateway-cb.tsv` |
| Gate 5 목표 | 사용자 결정: **원래 목표 유지**(미달은 FAIL 로 기록) | 2026-12-05 세션 |
| 쓰기 처리량 (TS-125) | 사용자 결정(12-06): **PG 동기복제(RPO 0) 유지, 대조 측정 안 함 — 49~87 TPS 를 FAIL 로 기록** | 2026-12-06 세션 |
| 진행 방식 | 사용자 지시(12-06): **남은 실험을 끝까지 자율 진행**(결정이 꼭 필요한 것만 질문). 막히면 **관련 서브에이전트들에게 각자 안을 내게 하고 메인 세션이 서로의 안을 전달해 반론·합의(토론)시킨 뒤** 결론대로 개발한다(서브에이전트끼리는 직접 호출 불가 — CLAUDE.md §1). 토론 결과는 TS 기록에 남긴다 | 2026-12-06 세션 |
| **Gate 5 재검증 (`gate-verifier`, 12-06)** | **FAIL** — 쓰기 49~87 TPS(목표 500+), 읽기 2,000 RPS 503 7.04%·p95 1,097 ms(목표 p95 < 50 ms), 3,500·5,000 유효 측정 없음, HPA 연쇄 부분 입증. PASS: 초과판매 0·중복결제 0·ledger diff 0.00, E4d partition1 I3 만료 후 0, MTTR(PG 20~23 s, WAS 5.6~8.2 s), 카나리 롤백 8.4~14.3 s. 문서와 원본 불일치 0건. 라이브: 게이트웨이 MaxHeapSize 591,396,864, verify·smoke PASS, chaos·loadgen 잔여물 없음 | gate-verifier 보고 |

#### 3-8-3. 12-06 주간 세션 (10:30 ~ 14:20 KST) — 앱 0.2.7, 서브에이전트 토론(TS-129) 후 재측정

**결론**: 읽기 2,000 RPS 는 12-05 와 같은 옵션에서 **503 37.28% → 0건, p95 2,631 → 90 ms** 가 됐다. 3,500 RPS 는 처음으로 유효하게 쟀다(503 7.71%). HPA 03 은 503 20.80% → 3.36% 다. PG kill MTTR 은 0.2.7 에서 24.3~27.3 초다. Gate 5 목표(p95 < 50 ms, 쓰기 500 TPS)는 여전히 미달이다.

| 항목 | 결과 | 근거 |
|---|---|---|
| 0.2.7 배포 | catalog L1 캐시, JVM 플래그 근본 수정(TS-126, 7개 서비스). CI 파이프라인 PASS(Trivy CRITICAL 0 ×7), dev·prod smoke PASS | `docs/evidence/phase5-0.2.7/` |
| L1 캐시 효과 | 로컬(15 KB 응답): p95<50ms 최대 약 2,500→6,000 RPS. **prod(376 B 응답): 효과 없음** — 가설 오류(TS-129) | `sre/reports/catalog-l1-local-20261206/`, `01-read-spike-0.2.7/` |
| 서브에이전트 토론 | backend·observability·infra 2라운드 → dev A/B 로 CPU/요청 분해 결정 | `docs/reports/debates/ts129-*.md` |
| dev A/B | 에이전트 2개 끔: catalog −40.5%, gateway −25.7%. OTel 만: catalog −31.9%. 샘플링 5%·nginx 로그·히스토그램: 효과 없음 | `sre/reports/ts129-dev-ab-20261206/` |
| prod 적용 | gateway·catalog OTel 만(Scouter 제외), HPA min 4+4·scaleUp 가속, catalog requests 500m/목표 50%, SCG 풀 max-life-time 60s | `infra/k8s/overlays/prod/kustomization.yaml` |
| **읽기 2,000 RPS** | 같은 옵션(d): **503 0 / 321,761, dropped 4, p95 90.2 ms, p99 156.3 ms**. VU 기본값 실행 b·c: 503 9건·53건, p95 81.2·104.5 ms | `sre/reports/01-read-spike-ts129/` |
| 읽기 3,500 RPS | 503 43,411 / 563,332 (7.71%), p95 1,048 ms, 게이트웨이 HPA max 8 도달 (1회) | 같은 곳 |
| 잡음 폭 | 같은 설정(0.2.7)에서 파드 나이 3분 vs 약 1시간: 503 13.84% vs 3.56% | `01-read-spike-0.2.7/` |
| HPA 03 | 503 3.36%(12-05: 20.80%), p95 357 ms, 정합성 PASS. 확장: gateway 4→8, queue 3→4. catalog·쓰기 계열은 확장 없음 → **연쇄는 부분 입증** | `sre/reports/03-hpa-ts129/` |
| E3 PG kill MTTR (0.2.7) | 24.36 / 24.28 / 27.29 초, 조회 중단 없음 | `sre/reports/e3-cnpg-kill-0.2.7/` |
| 작업자 실수 TS-130 | 생성기 `--set` 누락 → 03 1차에서 prod-w2 노드 OOM 9건(무효), 12-06 01 실행들의 VU 조건이 기준과 달랐음(d 로 보강). 부수: `IN_PROGRESS` 멱등키 6건 잔류(known-limitations 4 실발생) | TS-130 |
| **Gate 5 재검증 (`gate-verifier`, 12-06 오후)** | **FAIL** — 읽기 p95 81~105 ms(목표 < 50 ms), 3,500 RPS 503 7.71%·5,000 미측정, 쓰기 49~87 TPS, HPA 연쇄 부분. PASS: 정합성(03: 초과판매·중복결제 0, ledger diff 0.00), MTTR 24~27 초, 캐시 적중률 1.0000, 라이브 상태. 문서와 원본 수치 불일치 없음, 지적 2건 반영(TS-126 상태 갱신, gateway Scouter 근거 한계 명시). Gate 4 회귀 없음: 0.2.7·에이전트 변경 후 주문 trace 60건 중 CONNECTED 54 · NO_PUBLISH 6 · BROKEN 0 | gate-verifier 보고 |
| 쓰기 처리량 | 이번 세션에서 재측정하지 않음. 49~87 TPS 로 FAIL 기록 유지(사용자 결정) | §3-8-2 |

#### 3-8-4. 세션 종료 (2026-12-06 14:36 KST, 사용자 요청)

- 클러스터 VM 9대 정상 종료. 종료 직전: prod `verify.sh`·`smoke.sh` RESULT PASS, 앱 0.2.7, PG primary pg-main-2, chaos·loadgen 잔여물 없음.
- 판정: Gate 0~4 PASS, Gate 5 FAIL(3차), Gate 6 ALL PASS(조건부).
- 남은 일(다음에 할 경우): 읽기 p95 < 50 ms(게이트웨이 요청당 CPU — 레이트리미터 Redis 왕복 등 코드 변경 필요), 5,000 RPS 측정, HPA 연쇄(쓰기 계층), `IN_PROGRESS` 멱등키 정리 작업(known-limitations 4), 주문 1,000건 trace 연결 재검증, PPTX 실제 렌더 확인, `ops.verify.probe` CONTRACTS 등재(사용자 결정).

#### 3-8-5. 저장소 점검과 결함 2건 수정 (2026-12-22)

**결론**: 원격 브랜치는 PR #1~#6 으로 모두 병합됐다. 병합된 `main` 을 점검해 결제 금액 미검증(TS-131)과 요청 제한 우회(TS-132)를 고쳤다. **dev·prod 모두 0.2.9(게이트웨이 0.2.7)로 배포해 확인했다.** Gate 판정은 바뀌지 않았고 `gate-verifier` 검증도 받지 않았다.

| 항목 | 결과 | 근거 |
|---|---|---|
| 단위 · 통합 테스트 | 61 · 108건, 실패 0, 건너뜀 4(trace 에이전트 관련) | [`tests.txt`](./docs/evidence/price-xff-20261222/tests.txt) |
| 잘못된 금액 주문 4종 (로컬, 실제 서비스 연결) | 모두 422, 재고·결제 변화 없음. 올바른 금액은 결제 1건 | [`orders.txt`](./docs/evidence/price-xff-20261222/orders.txt) |
| 위조 `X-Forwarded-For` 30회 (로컬, 시험용 제한 1 r/s · burst 5) | 429: 수정 전 0건 → 수정 후 25건 | [`rate-limit.txt`](./docs/evidence/price-xff-20261222/rate-limit.txt) |
| 문서 | `known-limitations.md` 상태 열 추가, TS-053·054·062·063 해결 반영 | [`known-limitations.md`](./docs/known-limitations.md) |
| VM 9대 재기동 | 노드 전부 Ready, `verify.sh` dev·prod PASS. 직후 HPA 과확장은 자동 해소 | 실행 출력 |
| dev 가격 조작 주문 4종 | 0.2.7 전부 `PAID` → 0.2.9 **전부 422**, 재고 변화 없음 | [전](./docs/evidence/price-xff-20261222/dev-before-0.2.7.txt) · [후](./docs/evidence/price-xff-20261222/dev-after-0.2.9.txt) |
| dev 위조 헤더 180건 (운영 제한값) | 429: 0건 → **80건** | 같은 파일 |
| 이미지 재스캔 | 0.2.7 의 6개 서비스에서 CRITICAL 1 → Tomcat 11.0.29 로 올린 0.2.9 는 **CRITICAL 0 · HIGH 5**(OS 패키지, 미수정) | [`trivy-0.2.9.txt`](./docs/evidence/price-xff-20261222/trivy-0.2.9.txt) |
| `smoke.sh dev` (0.2.9) | 1차 **FAIL**(배포 직후 카탈로그 첫 요청 503, TS-134) → 2차 38 PASS | [1차](./docs/evidence/price-xff-20261222/smoke-dev-0.2.9-run1-FAIL.txt) · [2차](./docs/evidence/price-xff-20261222/smoke-dev-0.2.9-run2-PASS.txt) |
| prod 0.2.9 배포 (12-22 23:50~23:52) | 금액 조작 4종 **전부 422**, 위조 헤더 180건 중 429 **15건**, `smoke.sh prod` **38 PASS**, `verify.sh prod` PASS | [공격](./docs/evidence/price-xff-20261222/prod-after-0.2.9.txt) · [smoke](./docs/evidence/price-xff-20261222/smoke-prod-0.2.9-PASS.txt) · [verify](./docs/evidence/price-xff-20261222/verify-prod-0.2.9-PASS.txt) |
| 배포 중 503 (TS-134) | dev 재시작 28/290 → **0/820**, prod 전체 재시작 **0/1,831**. 적용 후 `smoke.sh prod` 38 PASS | [`graceful-drain-20261222/`](./docs/evidence/graceful-drain-20261222/) |
| 발표 덱 7종 | [`HUMAN/`](./HUMAN/README.md) 에 모아 페르소나 3명이 검토, 지적을 반영해 재생성. LibreOffice 로 전 쪽 확인 | [`HUMAN/reviews/`](./HUMAN/reviews/) |

- 0.2.8 은 dev 에만 잠시 올렸다가 CRITICAL 1 때문에 0.2.9 로 대체했다.
- 단가 없이 적재된 상품은 주문이 거절된다. prod 의 상시 상품 `evt-1001/VIP` 는 smoke 가 단가를 넣었고, 부하 시험용 옛 상품은 다시 쓰려면 단가를 적재해야 한다.
- 다음에 할 일: 베이스 이미지 갱신(HIGH 5), 게이트웨이 연결 수명 10초에서 2,000 RPS 재측정, 게이트웨이 bulkhead 재산정(max 8 파드 기준).

#### 3-8-6. Gate 5 재도전과 HIGH 취약점 제거 (2026-12-23, 앱 0.2.13 · 게이트웨이 0.2.12)

**결론**: 쓰기는 138.9 → **192.7 / 238.8 TPS** 로 올랐지만 목표 500 TPS 에 못 미치고, HPA 연쇄도 7개 중 4개만 늘어 미달이다. 읽기는 엣지 캐시를 두고 5,000 RPS 를 실패 없이 처리했지만 대부분 Nginx 가 답한 값이고, 캐시를 끄면 3,500 RPS 에서 13.78% 가 503 이라 서비스 기준으로는 미달이다. HIGH 취약점은 7개 이미지 모두 0 이다. **Gate 5: FAIL**(12-23 독립 검증).

| 항목 | 결과 | 근거 |
|---|---|---|
| 쓰기 (800 VU · 재고 20,000) | 138.9 → 192.7 / 238.8 TPS, 503 27.51% → 0.98% / 0.92%. **목표 미달** | [`02-write-0.2.13/`](./sre/reports/02-write-0.2.13/README.md) |
| 정합성 | 모든 쓰기·HPA 실행에서 초과판매 0 · 중복결제 0 · 원장 차이 0 | 각 폴더 `verify.txt` |
| 읽기, 캐시 없음 (2,000 RPS, 연결 수명 10초) | 503 0건, p95 중앙 128.0 / 85.9 ms | [`01-read-spike-edge-cache/`](./sre/reports/01-read-spike-edge-cache/README.md) |
| 읽기, 현재 버전에서 캐시만 끔 | 2,000 RPS 503 0건, p95 189.3 → 81.1 → 47.1 ms. 3,500 RPS 503 13.78%. **미달** | 같은 폴더 `nocache-*` |
| PG primary 종료 (3회. 위쪽 옛 표의 E3 값은 모두 첫 성공 요청을 **보낸** 시각 기준이라 0.4~8.7초 짧다) | 주문 중단 33.1 / 27.7 / 27.0초, 201 주문 143건 유실 0. **3회 중 1회가 목표 30초 초과**(처음에는 24.41 / 27.27 / 24.31초로 잘못 계산, TS-144) | [`e3-cnpg-kill-0.2.13/`](./sre/reports/e3-cnpg-kill-0.2.13/README.md) |
| 카나리 자동 롤백 (4회) | 6.4~9.6초, 사용자 실패 0. 목표 60초 충족 | [`e2-canary-delay-0.2.13/`](./sre/reports/e2-canary-delay-0.2.13/README.md) |
| 읽기, 1초 엣지 캐시 | 2,000 · 3,500 · 5,000 RPS 모두 503 0건, 5,000 에서 p95 중앙 4.1 / 2.8 ms. **대부분 Nginx 가 응답한 값** | 같은 폴더 |
| HPA 연쇄 | 주문 10% 부하에서 주문·재고 6→8, 게이트웨이 4→5, 알림 2→4. 대기열·카탈로그는 그대로, 정산은 3→2. **미입증** | [`03-hpa-edge-cache/`](./sre/reports/03-hpa-edge-cache/README.md) |
| Trivy HIGH · CRITICAL | 이미지당 HIGH 5 → **0**, CRITICAL 0 | [`pipeline-0.2.11/`](./docs/evidence/gate5-20261223/pipeline-0.2.11/) 외 |
| 테스트 | 단위 62(건너뜀 1) · 통합 110(건너뜀 3), 실패 0 | [`tests.txt`](./docs/evidence/gate5-20261223/tests.txt) |
| prod 배포 중 조회 | 1,143 / 1,143 이 200 | [`rollout-prod-probe.txt`](./docs/evidence/gate5-20261223/rollout-prod-probe.txt) |
| 최종 점검 | `smoke.sh` dev·prod 각 40 PASS, `verify.sh prod` PASS | [`smoke-prod-final.txt`](./docs/evidence/gate5-20261223/smoke-prod-final.txt) · [`verify-prod-final.txt`](./docs/evidence/gate5-20261223/verify-prod-final.txt) |

- 원인과 수정: TS-135(차단기), TS-136(쿼터), TS-137(패키지), TS-138(메트릭 수집기 OOM). TS-125 의 "PG 커밋이 병목" 결론은 정정했다.
- 엣지 캐시의 대가: 조회가 보통 1~2초 늦고 캐시 응답은 trace 와 카탈로그 지표에 남지 않는다([한계 14](./docs/known-limitations.md#l14)).
- 0.2.9 쓰기는 1회만, 쓰기 워밍업 없이 쟀다. 상승분 일부는 워밍업 효과일 수 있다.

#### 3-8-7. 병목 확정, Redis·백업 결함 수정, 로컬 빌드 (2026-12-23 오후, 주문 0.2.13 · 재고 0.2.14)

**결론**: 쓰기 부하 중 **맥 호스트의 CPU** 가 바닥났다. 배포 설정으로 207.4 / 206.4 TPS 이다. CPU 가 유일한 병목이고 이 맥에서 500 TPS 가 어렵다는 것은 추정이다(CPU 만 바꾼 시험 없음). HPA 는 7개 중 6개와 5개가 늘었지만 노드 메모리가 바닥났다. **Gate 5 는 FAIL 그대로다.** 측정 중 드러난 Redis 와 백업 결함은 고쳤다.

| 항목 | 결과 | 근거 |
|---|---|---|
| 쓰기 (자동 확장 켬, 재고 0.2.12) | 207.4 / 206.4 TPS, 5xx 0.37 / 0.80%. **미달** | [`02-write-host-cpu/`](./sre/reports/02-write-host-cpu/README.md) |
| 쓰기 (파드 고정·예열, 이 묶음의 최고값) | 235.3 TPS, 맥 유휴 CPU 1% | 같은 폴더 |
| HPA 연쇄 | 6 / 7, 5 / 7. 노드 `SystemOOM`, 5xx 44.6%. **미입증** | [`03-hpa-node-memory/`](./sre/reports/03-hpa-node-memory/README.md) |
| Redis 포화 (TS-139) | 확정 예약 보관 24시간 → 10분, 늦은 재시도와 DB 실패 보완(재고 0.2.13 · 0.2.14) | 재고 테스트 75개, 실패 0 |
| WAL 백업 중단 (TS-141) | 볼륨 30 → 56, 경보 추가 | [TS-141](./docs/troubleshooting/README.md) |
| 끊긴 주문 복구 | 301건 재시도, 301건 완료. 좌석·장부 차이 0 | [`recovery-retries.jsonl`](./sre/reports/03-hpa-node-memory/recovery-retries.jsonl) |
| 로컬 빌드 (TS-142) | 7개 이미지를 네트워크 없이 빌드 | [TS-142](./docs/troubleshooting/README.md) |
| 최종 점검 | `smoke.sh` dev·prod 각 40 PASS, `verify.sh prod` 21 PASS | [`docs/evidence/gate5-20261223-pm/`](./docs/evidence/gate5-20261223-pm/) |

- 운영 자동화: 재기동, 백업 복원 훈련, 부하 중단, 실패 메시지 재처리([`infra/ops/`](./infra/ops/README.md)). 복원 훈련 2회 114초 / 125초, 운영과 값 일치. 남은 문제는 [`docs/open-issues.md`](./docs/open-issues.md).
- 클러스터 VM 9대 종료(13:10, 디스크 보존). 종료 직전 PG 3/3 정상, WAL 보관 정상.
- 재고 0.2.13 부터 주문마다 DB 조회가 1회, 0.2.14 부터 Redis 호출이 1회 늘었다. 이 버전들의 처리량은 그날 밤에 쟀다(§3-8-8, 178.1 / 200.4 TPS).
- 독립 검증(`gate-verifier`, 12-23 오후): **Gate 5 FAIL**. 정합성은 세 시험 모두 초과판매·중복결제·장부 차이 0. 지적 5건은 반영했다. 0.2.14 와 이미지 빌드는 독립 검증을 받지 않았다.

#### 3-8-8. 환불 수정 배포와 실험 (2026-12-23 밤, 주문 0.2.15 · 재고 0.2.14 · 게이트웨이 0.2.13)

**결론**: 결제 도중 끊긴 주문을 자동으로 환불하는 버전을 dev·prod 에 배포하고, 서버를 죽여 확인했다. 처리량이 낮아졌다고 볼 근거는 없다. 목표 500 TPS 에는 못 미치므로 **Gate 5 는 FAIL 그대로다.**

| 항목 | 결과 | 근거 |
|---|---|---|
| 꺼진 상태에서 켜기 | VM 9대, 9분 19초, 통과 | [`resume-cold.txt`](./docs/evidence/ops-automation-20261223/resume-cold.txt) |
| 끊긴 주문 (옛 0.2.13) | 24건 중 **14건 환불 없음** | [E7](./sre/reports/e7-refund-drill/README.md) |
| 끊긴 주문 (새 0.2.15) | 재시도 6건(완료 2, 환불 4), 방치 5건 자동 환불. **미정리 0** | 같은 보고서 |
| 옛 버전이 남긴 14건 | 재시도로 모두 환불 | [`heal-old-orders.txt`](./sre/reports/e7-refund-drill/heal-old-orders.txt) |
| 쓰기 처리량 | 수정 전 185.4 / 194.4, 후 **178.1 / 200.4 TPS**. **미달** | [`02-write-refund-fix/`](./sre/reports/02-write-refund-fix/README.md) |
| 정합성 | 측정 4회 모두 초과판매·중복결제·장부 차이 0 | 같은 폴더의 `verify.txt` |
| 입장 토큰 우회 (TS-147) | 우회 표기 2가지 400 → 403 | [배포 증빙](./docs/evidence/deploy-20261223-night/) |
| 경보 규칙 (TS-145) | 63개 적용, 평가 오류 0 | [TS-145](./docs/troubleshooting/README.md) |
| 배포 중 끊김 | 1초 간격 요청 98건, 실패 0 | — |
| 최종 점검 | `smoke.sh prod` 40 PASS, `verify.sh prod` 21 PASS | [배포 증빙](./docs/evidence/deploy-20261223-night/) |

- 새로 찾은 문제: 감사 기록 서비스의 메모리 부족([TS-148](./docs/troubleshooting/README.md)). 힙을 낮춰 배포했다.
- 새 버전의 실패 응답은 1.45~2.05% 로 직전 측정(0.09~0.70%)보다 많았다. 원인은 모른다.
- 이 배포는 Gate 독립 검증을 받지 않았다. 자동 환불 코드는 새 세션이 읽고 검토했고, 지적 네 가지를 배포 전에 고쳤다.

## 4. 실측 트러블슈팅 로그 인덱스

전체 기록: [`docs/troubleshooting/README.md`](./docs/troubleshooting/README.md)

| ID | Phase | 제목 | 상태 |
|---|---|---|---|
| TS-001 | 2 | 원장 쓰기가 읽기 풀에서 autocommit 으로 실행 (분개 원자성 붕괴) | 해결 |
| TS-002 | 2 | Kafka 프로듀서 타임아웃 설정 모순 → 전 서비스 발행 불가 | 해결 |
| TS-003 | 0 | Ubuntu 24.04 apt containerd 에 `/etc/containerd` 없음 | 해결 |
| TS-004 | 0 | Tart NAT 대역 불일치 (`192.168.64` → 실측 `192.168.67`) | 해결 |
| TS-005 | 0 | 유실된 Ansible 핸들러 → `ip_forward=0` → kubeadm preflight 실패 | 해결 |
| TS-006 | 0 | vmnet DNS 응답을 systemd-resolved 가 거부 | 우회 (상위 리졸버 고정) |
| TS-007 | 2 | Trivy CRITICAL/HIGH | 해결 (Boot 4.0.10 마이그레이션, 서비스 7개 CRITICAL 0 / HIGH 0) |
| TS-008 | 0 | `registry.local:5000` 실체 없음 | 해결 (platform 레지스트리) |
| TS-009 | 0 | Tart 기본 NAT 의 VM↔VM 차단 → 워커 조인 실패 | 해결 (softnet allow-all) |
| TS-010 | 0 | Cilium CRD 대기 경쟁 조건 | 해결 |
| TS-011 | 0 | Softnet 이 LoadBalancer VIP 차단 | 해결 (고정 NodePort 전환) |
| TS-012 | 1 | containerd 2.x 에서 v2 형식 레지스트리 설정 동작 여부 | 검증 기록 (자동 변환 확인) |
| TS-013 | 1 | MinIO 이미지 전 태그 401 (수급 불가) | 해결 (SeaweedFS 교체) |
| TS-014 | 1 | prod 백업 리소스가 `default` NS 에 생성 → CNPG `BootstrapPending` | 해결 |
| TS-015 | 1 | Docker Desktop 에서 port-forward 경유 `docker push` 타임아웃 | 우회 (`crane push`) |
| TS-016 | 2 | Strimzi 가 Kafka 파드의 `app.kubernetes.io/*` 라벨 덮어쓰기를 막음 | 부분 해결 (Kafka 파드만 예외) |
| TS-017 | 2 | 호스트명이 `redis` 로 시작해 `redis://` 접두사 누락 → 재고 서비스 기동 실패 | 해결 |
| TS-018 | 2 | Redisson 락의 `WAITAOF` 대기로 예약 확정 2~5초 → 주문 간헐 실패 | 해결 (장애 주입 미검증) |
| TS-019 | 2 | 스모크 스크립트 메트릭 라벨 순서 오탐 | 해결 |
| TS-020 | 2 | 같은 태그 재푸시 시 노드 캐시로 구버전 실행 → 태그 0.1.3 으로 상향 | 해결 |
| TS-021 | 3 | `default-deny` 적용 직후 카나리 분석 Job 차단 (TS-036 과 같은 사건) | 해결 |
| TS-022 | 3 | Trivy 스캔 Job 이 매번 DB 를 받아 5분 타임아웃 | 해결 (DB 캐시 PVC) |
| TS-023 | 3 | Gatekeeper 라벨 제약이 템플릿 없는 `Rollout` 을 오탐 | 해결 |
| TS-024 | 3 | privileged Pod 위반을 PodSecurity 가 먼저 거부해 Gatekeeper 증명 불가 | 해결 (Deployment 로 실증) |
| TS-025 | 3 | 네트워크 정책 검증 스크립트 결함 3건 (PASS 인데 무효였던 실행 포함) | 해결 |
| TS-026 | 3 | Vault 데모 스크립트 결함 | 해결 |
| TS-027 | 3 | nginx 사이드카·curl 이미지 CRITICAL | 부분 해결 (nginx-edge CRITICAL 0 / HIGH 26, curl 재스캔 기록 없음) |
| TS-030 | 3 | Rollouts 차트 `podLabels` 가 selector 를 깨뜨림 | 해결 |
| TS-031 | 3 | ArgoCD 최소권한 SA 가 전체 리소스 list 에서 403 | 해결 |
| TS-032 | 3 | ArgoCD 가 dumb-HTTP Git 을 못 읽음 | 해결 (smart HTTP) |
| TS-033 | 3 | 같은 태그로 다른 이미지 재푸시 (태그 정책 위반, 작업자 실수) | 해결 |
| TS-034 | 3 | 측정 스크립트가 이전 리비전 분석을 읽어 가짜 "0.2초 롤백" | 해결 (거짓 실행본 분리 보존) |
| TS-035 | 3 | `kubectl apply -k` 가 patch 로 넣은 어노테이션을 못 지움 | 해결 |
| TS-036 | 3 | 병행 `default-deny` 가 분석 Job 차단 (TS-021 과 같은 사건) | 해결 |
| TS-037 | 3 | `pipeline.sh` unbound variable · Gradle 캐시로 테스트 미재실행 | 해결 |
| TS-038 | 3 | Rollout 전환 후 `smoke.sh` 가 `0/0` 을 Ready 로 오판할 뻔함 | 해결 |
| TS-039 | 4 | Scouter 공식 이미지 없음 → 직접 빌드, JDK 21 에서 JAXB 로 크래시 | 해결 |
| TS-040 | 4 | Hubble 메트릭 설정 변경이 DaemonSet 재시작 없이는 반영 안 됨 | 해결 |
| TS-041 | 4 | 에이전트 적용 후 카나리 지연 관문(p95 1초)을 2회 초과 → 자동 롤백, 3회차 통과 | 관찰 (기준 유지) |
| TS-042 | 4 | 주문 트레이스가 Kafka 경계에서 끊김 (Outbox 릴레이가 새 루트 스팬) | 해결 (TS-065·111, 1,000/1,000 연결) |
| TS-043 | 4 | Hubble 플로우 버퍼가 약 1분 만에 덮어써짐 | 우회 |
| TS-044 | 4 | exemplar 라벨명·`increase()`·중복 record 린트 | 해결 |
| TS-045 | 4 | Tempo OOM CrashLoop — 완료 보고 뒤에 발생, Gate 4 가 발견 | 해결 (2026-12-05 Gate 4 재검증 PASS) |
| TS-046 | — | **호스트(MacBook) 슬립으로 전체 클러스터 정지** (wake 후 34분 만에 정상화) | 해결 (덮개 슬립 방지는 사용자 결정) |
| TS-047 | — | 슬립 후 CNPG 레플리카 타임라인 분기 — 오퍼레이터는 "healthy" 로 표시 | 해결 (재클론) |
| TS-048 | — | chrony 가 685초 지연을 step 하지 않음 (`makestep 1 3`) | 해결 |
| TS-049 | — | dev: 복구 중 HPA 과확장 → CPU 95% → Kafka Pending → Alloy CrashLoop | 자동 해소 (용량 위험 잔존) |
| TS-050 | — | Vault 재봉인 | 해결 (수동 unseal) |
| TS-051 | — | Redis 페일오버 후 카탈로그 파드가 새 master 에 재연결 못 함 | 우회 (재시작), 원인 미확정 |
| TS-052 | — | 알림이 사고의 대부분을 못 잡음 | 해결 — 노드·시계·복제·Vault·Redis 규칙 추가(`incident-gap-alerts.yaml`). 실제 잠자기 사고로는 다시 확인하지 않음 |
| TS-053 | 5 | 부하 중 "결제 성공 → 재고 확정 실패 → 환불, 좌석은 팔림" 자연 발생 (한계 5) | 해결 (TS-063, 재측정 잔존 0) |
| TS-054 | 5 | **Redis 페일오버 중 초과판매 214 건** (한계 2) | 해결 (TS-062, 재측정 초과판매 0) |
| TS-055 | 5 | 게이트웨이 503 의 원인 = 파드당 bulkhead 25 (G1) | 해결 (TS-058) |
| TS-056 | 5 | `verify.sh` Kafka 라운드트립이 부하 후 20 초 타임아웃 | 해결 — 전용 확인 메시지를 정해진 위치에서 읽도록 `verify.sh` 변경 |
| TS-057 | 5 | Redis 파드 kill 은 7 초 만에 재기동해 승격이 일어나지 않음 | 관찰 (실험 설계에 반영) |
| TS-058 | 5 | 게이트웨이 25 의 정체 — 반응형 서킷브레이커가 끌 수 없는 bulkhead 를 끼움 | 해결 (한도 100, 서킷이 bulkhead 거절 무시) |
| TS-059 | 5 | 버스트 시험에서 입장 토큰 5분 만료로 전부 403 | 해결 (시험 분할) |
| TS-060 | 5 | 게이트웨이를 열자 재고 서비스 DB 풀 고갈 · DB 롤 연결 한도 초과 | 해결 — 재고 DB 경합과 연결 한도 조정(TS-110·136) |
| TS-061~138 | — | 전체 기록의 요약표 참고 | [`docs/troubleshooting/README.md`](./docs/troubleshooting/README.md) |
| TS-139 | 5 | 확정 예약이 Redis 를 가득 채워 주문이 무너짐 | 해결 (재고 0.2.14) |
| TS-140 | 5 | 쓰기 병목은 맥 호스트 CPU | 원인 확정, 수정 없음 |
| TS-141 | 5 | 백업 저장소가 차서 WAL 보관이 멈춤 | 해결 |
| TS-142 | 3 | 이미지 빌드의 외부 저장소 의존 | 해결 |
| TS-143 | 5 | HPA 시험이 노드 메모리를 바닥냄 | 복구, 연쇄 확장 미입증 |
| TS-144 | 5 | DB 장애 복구 시간을 0.4~8.7초 짧게 계산 | 9회 재계산. 0.2.13 은 33.1 / 27.7 / 27.0초로 3회 중 1회 목표 초과 |
| TS-145 | 4 | 울릴 수 없는 경보 규칙 | 해결. 클러스터 적용, 규칙 63개 정상 평가 |
| TS-146 | 2 | 결제 도중 끊긴 주문의 재시도가 환불 없이 끝날 수 있음 | 해결. 주문 0.2.15 배포, 자동 환불 추가, prod 실험 11건 모두 정리 |
| TS-147 | 3 | 경로 표기로 입장 토큰 검사를 건너뜀 | 해결. 게이트웨이 0.2.13 배포, 우회 표기 403 확인 |
| TS-148 | 5 | 감사 기록 서비스의 메모리 부족 재시작 | 힙 상한을 낮춰 배포. 장시간 부하 미확인 |
