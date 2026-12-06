---
marp: true
theme: default
paginate: true
size: 16:9
footer: "선착순 티켓팅 플랫폼 · 4개 직무 포트폴리오 · 기준 2026-12-06 (앱 0.2.6, prod)"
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
## 관측 · DevOps/DevSecOps · SRE · 미들웨어 — 4개 직무 포트폴리오

> 맥북 한 대(Apple M4 Max · 128GB)에 직접 만든 Kubernetes 3개 클러스터와 서비스 7개. 정합성은 통과했고 성능 목표는 미달이다. 그 실패까지 실측으로 기록했다.

![h:46 icon](../docs/assets/icons/kubernetes.png)![h:46 icon](../docs/assets/icons/cilium.png)![h:46 icon](../docs/assets/icons/postgresql.png)![h:46 icon](../docs/assets/icons/redis.png)![h:46 icon](../docs/assets/icons/apache-kafka.png)![h:46 icon](../docs/assets/icons/prometheus.png)![h:46 icon](../docs/assets/icons/grafana.png)![h:46 icon](../docs/assets/icons/grafana-tempo.png)![h:46 icon](../docs/assets/icons/grafana-loki.png)![h:46 icon](../docs/assets/icons/opentelemetry.png)![h:46 icon](../docs/assets/icons/argo.png)![h:46 icon](../docs/assets/icons/vault.png)![h:46 icon](../docs/assets/icons/trivy.png)![h:46 icon](../docs/assets/icons/grafana-k6.png)![h:46 icon](../docs/assets/icons/chaos-mesh.png)

<small>기준일 2026-12-06 02:40 KST · 앱 0.2.6 · 수치는 `PROGRESS.md`·`sre/reports/` 의 실행 출력만 인용. Spring·GitHub 는 상표 정책상 텍스트로 표기. 아이콘 출처: docs/assets/icons/SOURCES.md</small>

---

# 1. 요약 — Gate 0~4 PASS, Gate 5 FAIL (원래 목표 유지)

> 돈·재고 정합성(초과판매 0 · 중복결제 0 · 원장 0.00)은 통과했다. 쓰기 49~87 TPS 와 읽기 p95 1,097 ms 는 목표에 못 미쳐 Gate 5 는 두 번(12-05, 12-06) 독립 검증에서 FAIL 이다.

| Gate | 범위 | 결과 |
|---|---|---|
| 0 | 클러스터 구축 | **PASS** |
| 1 | 데이터·메시징 HA | **PASS** |
| 2 | 서비스 빌드·배포 | **PASS** (12-05 재검증, 직전 FAIL: Trivy CRITICAL 14) |
| 3 | DevSecOps · GitOps | **PASS** |
| 4 | 5-Pillar 관측 | **PASS** (12-05 재검증, 직전 FAIL: Tempo OOM·trace 단절) |
| 5 | 부하 · 카오스 | **FAIL** (12-05, 12-06 재검증도 FAIL) |
| 6 | 포트폴리오 | 진행 중 (이 문서) |

<small>**Table 1** — Gate 결과. 출처: PROGRESS.md §1·§3-8-2, portfolio/README.md Table 2. FAIL 은 기준을 낮추지 않고 그대로 두었다.</small>

---

# 2. 한눈에 보는 결과 — 초록·주황·빨강·회색을 모두 남겼다

> 확인된 것(초록), 부분·주의(주황), Gate 5 실패(빨강), 유효한 측정이 없는 것(회색 점선)을 한 장에 둔다.

![h:420](./figures/fig-01.png)

<small>**Figure 1** — 실측 결과 지도. 출처: PROGRESS.md §1·§3-7·§3-8-2 (portfolio/README.md Figure 1).</small>

---

# 3. 아키텍처 — 3개 클러스터, 서비스 7개, 접점은 고정 NodePort

> 공용 도구(레지스트리·관측·ArgoCD·Vault)는 `platform` 에 한 번만 설치하고, 서비스·데이터는 `dev`·`prod` 에 둔다. LoadBalancer VIP 는 Tart softnet 이 막아(TS-011) 전부 NodePort 로 잇는다.

![h:395](./figures/fig-02.png)

<small>**Figure 2** — Tart VM 9대 위 3개 클러스터. 노드 합계 36 vCPU / 71GB, 호스트 128GB. 출처: CONTRACTS.md §3~4, PROGRESS.md §2. Kubernetes v1.35.11 · Cilium 1.20.5, 노드 9/9 Ready (Gate 0 실측).</small>

---

# 4. 4개 직무 관점 — 직무마다 가장 강한 실측 증거

> 네 직무는 같은 시스템의 네 단면이다. 각 직무의 대표 증거는 뒤 슬라이드에 그림과 함께 둔다.

| 직무 | 가장 강한 실측 증거 | 슬라이드 |
|---|---|---|
| 관측 | prod 201 주문 표본 **40/40 trace 연결** · 대시보드 쿼리 **107 / 빈 결과 0** · 알림 규칙 58 | 5~6 |
| DevOps · DevSecOps | 서비스 이미지 7개 **CRITICAL 0 · HIGH 0** · Gatekeeper 5/5 · 네트워크 정책 18/18 | 7~8 |
| SRE | PG primary 종료 **20.3~23.2 s · 유실 0** · WAS kill 5.6~8.2 s · 카나리 롤백 8.4~14.3 s | 9~10 |
| 미들웨어 | 초과판매 **214 → 0** · 중복결제 0 · 원장 차이 0.00 (Redis 페일오버 포함) | 11~12 |

<small>**Table 2** — 직무별 대표 증거. 출처: portfolio/README.md Table 1 (PROGRESS.md §3-1-1·§3-2·§3-3-1·§3-7). 각 값의 조건·한계는 해당 슬라이드에 적었다.</small>

---

# 5. 관측 — 주문 1건이 서비스 5개를 지나도 trace 가 끊기지 않는다

> Kafka 경계 단절(TS-042)을 고쳐 prod 201 주문 표본 **40/40 연결**, 부하 02 에서 1,000/1,000 연결(앱 0.2.4). Gate 4 PASS.

- 수정 전(12-04): Kafka 이후 별도 trace (OutboxRelay.poll 루트)
- 수정 후(12-05 검증자): CONNECTED 40 / BROKEN 0, 예) 5서비스 49스팬(Kafka 스팬 11)
- 대시보드 쿼리 107개 실행, 오류 0, 빈 결과 0

<small>**Figure 3** — 오른쪽 캡처는 **수정 전 12-04** 동기 구간: POST orders 201, 3 서비스·36 스팬·421.17 ms. Kafka 이후는 이 캡처에 없다. 40/40 은 검증자 스크립트 출력(PROGRESS.md §3-3-1)이다. 한계: 알림 외부 발송 없음(수신자 null).</small>

![bg right:48% fit](../docs/evidence/phase4/screenshots/explore-1-tempo-trace.png)

---

# 6. 관측 — 완료 보고 뒤 Tempo OOM 을 독립 검증이 찾았다 (TS-045)

> 구현 측은 "관측 완료"라 보고했지만 `gate-verifier` 가 Tempo CrashLoop·exemplar 0 으로 Gate 4 를 FAIL 시켰다. limit 1Gi → 2Gi 로 고쳐 재검증 PASS.

- 기동 직후 1,233 Mi 가 1 Gi limit 을 넘음 → 1 Gi 로는 모자람
- 2 Gi 적용 후 관측 구간(06:36~06:46Z) 재시작 0
- 12-05 Gate 4: limit 2 Gi · 클러스터 OOMKilled 0 · `delete pod` 후 Ready +73 s · 이전 trace 조회 200

<small>**Figure 4** — tempo-0 메모리(kubectl top). 데이터: docs/evidence/phase4/tempo-oom/09-tempo-stability-15min.csv. 06:40 의 69 Mi 두 줄은 CSV 원문이며 원인 미확인. Tempo 부하 검증은 약한 부하(최대 57.7 req/s).</small>

![bg right:48% fit](./figures/chart-tempo-memory.png)

---

# 7. DevSecOps — Trivy 게이트가 CRITICAL 14건으로 실제로 빌드를 막았다

> 임계 완화·`.trivyignore` 없이 파이프라인이 스스로 멈췄다(0.1.x). Spring Boot 4.0.10 / Framework 7.0.11 마이그레이션 후 서비스 이미지 7개 CRITICAL 0 · HIGH 0 (Gate 2 PASS, 12-05).

![w:1150](./figures/fig-04.png)

- Gatekeeper 위반 매니페스트 5종 전부 거부, Cilium 정책 허용/차단 18/18 (dev, prod)
- 한계: 사이드카 `nginx-edge` HIGH 26 · exporter HIGH 8 잔존, 0.2.x CI 파이프라인 전체 재실행 기록 **미확인**

<small>**Figure 5** — CI 파이프라인(0.1.x 시점). Trivy 에서 멈추고(빨강) 이후 단계는 클러스터에서 별도 실증했다. 출처: infra/cicd/README.md, PROGRESS.md §3-2.</small>

---

# 8. DevSecOps — 취약점 스캔 3회와 Gate 2 의 FAIL → PASS

> 패치 가능한 라이브러리를 BOM 재정의로 올려 HIGH 는 0 이 됐고, 남은 CRITICAL 2(이미지당)는 Framework 6.2.19 에서 막혔다. 프레임워크 자체를 올려 0 이 됐다.

- 0.1.x: CRITICAL 이미지당 4~8 → 2 (합계 14)
- 0.2.5 (Gate 2 재검증): **CRITICAL 0 · HIGH 0** (서비스 이미지 7개)
- 테스트 150(단위 52 + 통합 98) 실패 0, 동시성 테스트에 assertion 완화·`@Disabled` 0

<small>**Figure 6** — 스캔 3회 변화(0.1.x 기록). 데이터: docs/evidence/phase2/trivy/, TS-007. 0.2.5 값은 PROGRESS.md §3-1-1 의 검증자 재현.</small>

![bg right:50% fit](./figures/chart-trivy.png)

---

# 9. SRE — PG primary 를 3번 죽였고 쓰기는 20~23초 뒤 돌아왔다, 유실 0

> 목표 30 s 대비 쓰기 중단 **20.31 / 23.18 / 20.27 s**(평균 21.25), 동기복제(any 1)에서 201 응답 148건 유실 0. WAS kill(E1)은 5.59 s(유휴) / 8.18 s(부하).

| 회차 | MTTR_write | 승격 감지 |
|---|---|---|
| 1 | 20.31 s | 22.32 s |
| 2 | 23.18 s | 21.88 s |
| 3 | 20.27 s | 22.22 s |

- 한계: 컨트롤 플레인 생존 조건(CP 장애 미실행), 앱 0.1.x 때 측정 — 0.2.x 재측정 필요, 프로브 해상도 1 s
- E1 부하 중 고아 주문 1건 관측(한계 4)

<small>**Figure 7** — MTTR 3회. 데이터: sre/reports/e3-cnpg-kill/. 평균 21.25 s 는 3개 값의 산술평균.</small>

![bg right:42% fit](./figures/chart-e3-mttr.png)

---

# 10. SRE · DevOps — 불량 카나리는 8.4~14.3초 만에 자동 롤백됐다

> 목표 60 s 안에서 0.2.5 재측정 **8.4~14.3 s**(지연 주입 300·450·700 ms, n=5). 이전 0.1.x 는 20.2~21.9 s(6회).

- **한정**: 카나리 Ready 이후 주입만. Ready 이전 경로는 progressDeadline 180 s(최대 약 180 s)로 **미시험**
- 불량 유형이 0.1.x 는 1종(기동은 되나 API 404), 0.2.5 는 지연 주입
- 판정식 불변, 분석 주기만 변경(TS-073)
- 가짜 측정값을 스스로 잡은 사례: 감지 시각이 카나리 Ready 보다 12초 앞섬 → 도구 의심 (TS-034)

<small>**Figure 8** — 롤백 6회(0.1.x, 20~22 s). 데이터: drill-bad-run*-summary.json + 검증자 재실행 1회. 0.2.5 재측정: sre/reports/e2-canary-delay-v2/.</small>

![bg right:46% fit](./figures/chart-rollback.png)

---

# 11. 미들웨어 — 주문 1건이 7개 서비스를 지나도 장부가 맞는다

> Redis Lua 원자 차감 · 멱등 키 · Outbox · 복식부기 원장으로 정합성을 지킨다. 100스레드/재고 40 → **정확히 40 성공**, 동일 키 20 동시 → **주문 1건**, 원장 100건 차이 0.

![h:380](./figures/fig-03.png)

<small>**Figure 9** — 주문 흐름: 동기 구간과 Kafka 이후 비동기 구간(Outbox 릴레이 → order.paid → 원장·감사). 경계가 trace 단절 위치와 같다. 출처: edudoc/04, docs/known-limitations.md. 한계: 위 테스트는 단일 저장소 조건.</small>

---

# 12. 미들웨어 · SRE — Redis 를 죽였을 때 초과판매 214, 코드 수정 후 0

> 0.1.x 에서 Redis master 장애(pod-failure 45 s) 중 재고 600 에 PAID **814** → 초과판매 **214**. 앱 0.2.5 에서 같은 조건 PAID 600/600 ×2 · 초과판매 **0**.

| 조건 | 결과 |
|---|---|
| 0.1.x E4d | PAID 814 / 재고 600 · **초과판매 214** |
| 0.2.5 E4d ×2 | PAID 600/600 · **초과판매 0** · 승격 2.1~2.2 s |
| 0.2.6 partition1 | I3 직후 +12 → hold 만료 후 **0** (clamp ignored=12) |
| 부하 중 (0.2.6 분산 20,000건) | 초과판매 0 · 중복결제 0 · 원장 차이 **0.00** |

<small>**Figure 10** — 초과판매 214 는 0.1.x 이력(검증 대상 코드가 달라졌다). 데이터: sre/reports/e4-redis-kill/d-podfailure-600-oversell/verify.txt, e4-redis-kill-v5·v6/. 주입은 pod-failure 이며 pod-kill 이 아니다.</small>

![bg right:42% fit](./figures/chart-oversell.png)

---

# 13. 읽기 경로 전→후 — 2,000 RPS 에서 503 이 37.28% → 7.04%

> 읽기 한계는 백엔드(catalog 서버측 p95 88~132 ms)가 아니라 edge-gateway(CPU·메모리·bulkhead)였다. 수정 후 503 **7.04%**, dropped **0**, p95 중앙값 2,630.6 → **1,097.1 ms**, 게이트웨이 OOMKilled **0**.

![h:360](./figures/chart-ts124-before-after.png)

<small>**Figure 11** — 2,000 RPS 의 503 비율·파드 p95 중앙값·게이트웨이 OOMKilled(이전 / v1 / v2). 조건: 분산 25파드, 429 0, 조건마다 **1회 실행**. 생성기와 서버가 한 호스트를 나눠 쓴다. 출처: sre/reports/01-read-spike-after-ts124/README.md. **목표 p95 < 50 ms 에는 여전히 미달.**</small>

---

# 14. 읽기 — 중간 값(v1)은 "수정이 적용되지 않은" 측정이었다 (TS-124 → TS-126)

> 설정을 55% 로 바꿨는데 이미지의 `JDK_JAVA_OPTIONS`(75%)가 우선해 실제 힙은 768Mi 였다. v1 이 OOM 을 더 냈다고 "수정이 해롭다"로 결론 내렸다면 틀렸다.

![w:1150](./figures/fig-27.png)

| 실행 | 503 | p95 중앙값 | GW OOM |
|---|---|---|---|
| 기준 (768Mi · 힙 75%) | 37.28% | 2,630.6 ms | 1 |
| v1 (1Gi · 힙 75% 그대로) | 24.18% | 5,863.3 ms | 2 |
| **v2 (1Gi · 힙 564Mi 적용)** | **7.04%** | **1,097.1 ms** | **0** |

<small>**Figure 12 / Table 3** — v2 에서 `MaxHeapSize = 591396864` 를 같은 컨테이너에서 확인. 출처: TS-124 후속 표, TS-126, sre/reports/01-read-spike-after-ts124/. 나머지 6개 서비스는 같은 구조이나 이미지 재빌드가 필요해 미조치(지금은 값이 같아 무해).</small>

---

# 15. 읽기 — 다음 병목은 catalog-search (CPU 요청당 약 1 ms)

> v2 에서 남은 503 7.04% 의 원인은 catalog 계층이다. 캐시 적중률 1.0000 인데도 파드 하나가 초당 약 800 요청에서 CPU 약 1코어를 쓰고, HPA 가 늘린 신규 파드는 약 40초 동안 요청을 거의 받지 못했다.

![w:1150](./figures/s-ts128-catalog.png)

<div class="ph">catalog L1 결과 반영 예정 (TS-128) — 프로세스 내 L1 캐시 전후 수치는 아직 측정 중이며 이 슬라이드에 수치를 적지 않았다. prod 효과는 미측정.</div>

<small>**Figure 13** — TS-128 의 측정 구조. HPA catalog 8/8 · CPU 166%/70%. 기존 파드 간 불균형(788 vs 336 rps)의 원인은 **확인하지 못했다**. 출처: TS-128, v2 snapshots/{server-req,hpa,gateway-cb}.tsv.</small>

---

# 16. 쓰기 경로의 한계 — 49~87 TPS, 병목은 PG 커밋 대기 (TS-125)

> 풀 6→15 후에도 호스트 k6 는 48.5 → **49.3 TPS**(변화 없음), 분산 20파드·재고 20,000 에서 **87.2 TPS**(전량 PAID, 정합성 PASS). 목표 500~1,000 TPS 에는 크게 미달.

![w:1000](./figures/s-ts125-write.png)

- PG CPU 는 최대 1,123m / 2 core 로 여유 — 병목은 CPU 가 아니라 WAL 쓰기 + 동기복제 ACK
- 동기복제는 승인된 구성이라 **유지**(변경 안 함). 해제 대조 실험은 하지 않았다 → 달성 가능성은 결론내지 않는다

<small>**Figure 14** — 쓰기 커밋 직렬화. 단일 실행이며 재시도·bulkhead 503 이 섞인 값. 호스트 k6 의 429 523건은 단일 IP 제한. 이전: 0.1.x 12.15 TPS(bulkhead 25). 출처: TS-125, sre/reports/02-after-pool15/.</small>

---

# 17. 무엇이 왜 실패했나 — Gate 5 FAIL 의 원인을 환경·코드·결정·실수로 나눴다

> 목표를 낮추지 않고 FAIL 로 둔다. 원인 분류는 측정으로 좁힌 범위까지만 적었다.

- 보라: **설정 결정** (동기복제 유지)
- 파랑: **코드·구성** (catalog 요청당 CPU, 신규 파드 워밍업)
- 주황: **환경** (호스트 단일 IP, 생성기·서버 한 호스트)
- 빨강: **작업자 실수** (TS-127)
- 이 환경에서 목표가 **달성 가능한지는 결론내지 않는다** (환경 제약과 코드 한계가 섞여 있다)

<small>**Figure 15** — Gate 5 미달 항목과 원인. 출처: PROGRESS.md §3-8-2, TS-125·127·128.</small>

![bg right:52% fit](./figures/s-gate5-causes.png)

---

# 18. Gate 5 판정표 — 통과한 것과 못 한 것을 같은 표에 둔다

> 통과: 정합성·MTTR·카나리 롤백. 미달: 쓰기·읽기 처리량. 유효 측정 없음: 3,500·5,000 RPS.

| 항목 | 목표 | 실측 | 판정 |
|---|---|---|---|
| 초과판매 · 중복결제 · 원장 | 0 · 0 · 0 | **0 · 0 · 0.00** | <span class="pass">PASS</span> |
| PG primary MTTR / WAS | < 30 s | 20~23 s / 5.6~8.2 s | <span class="pass">PASS</span> |
| 카나리 자동 롤백 | < 60 s | 8.4~14.3 s | <span class="pass">PASS</span> |
| 쓰기 처리량 | 500~1,000 TPS | 49.3 / 87.2 TPS | <span class="fail">FAIL</span> |
| 읽기 2,000 RPS p95 | < 50 ms | 중앙값 1,097 ms · 503 7.04% | <span class="fail">FAIL</span> |
| 읽기 3,500 · 5,000 RPS | 유효 측정 | 없음 (TS-127 무효 · 미실행) | <span class="fail">FAIL</span> |
| HPA 연쇄 확장 | 입증 | 부분 (gateway·queue 31 s, catalog 181 s, 쓰기 서비스 미확장) | <span class="fail">FAIL</span> |

<small>**Table 4** — Gate 5 (12-06 재검증, gate-verifier). 출처: PROGRESS.md §3-8-2. 1,000 RPS 는 503 0.24% 로 통과. 문서-원본 불일치 0건.</small>

---

# 19. 트러블슈팅 · 작업자 실수 — 생성기 메모리를 올렸다가 노드 3대에 OOM (TS-127)

> 3,500 RPS 재측정 중 작업자(메인 세션)가 `--mem-limit 448` 로 44파드를 띄워 워커 노드 SystemOOM 13건, prod-w3 일시 NotReady. **3,500 RPS 결과는 없다.**

![w:1150](./figures/fig-29.png)

- 피해: victim 13건 전부 `k6`, 같은 노드의 게이트웨이·order-payment 파드 1개씩 재시작(exit 143), data NS 재시작 0
- 사후: `verify.sh prod` PASS · `smoke.sh prod` PASS
- 교훈: NS ResourceQuota 안이라고 노드에 여유가 있는 것이 아니다 — 생성기 메모리는 (노드 할당 가능 − 기존 limit 합)으로 상한을 계산한다

<small>**Figure 16** — 실수의 연쇄. 출처: TS-127, sre/reports/01-read-spike-after-ts124/run-3500-INVALID-*.</small>

---

# 20. 트러블슈팅 하이라이트 — 실패 기록은 숨기지 않고 원인까지 좁혔다

> TS-001~128 중 직무별로 가장 가르침이 큰 5건. 전부 docs/troubleshooting/README.md 에 있다.

| TS | 직무 | 무슨 일 | 교훈 |
|---|---|---|---|
| 001 | 미들웨어 | 원장 쓰기가 읽기 풀 autocommit 으로 실행 | Mock 단위 테스트는 못 잡고 실DB 테스트만 잡는다 |
| 034 | DevOps | 롤백 시간이 카나리 Ready 보다 앞섬(가짜 값) | 값이 너무 좋으면 측정 도구부터 의심 |
| 045 | 관측 | 완료 보고 후 Tempo OOM, 검증자가 발견 | 구현자 자체 보고만으로 Gate 를 닫지 않는다 |
| 054 | SRE | Redis 페일오버 중 재고 600 에 814건 판매 | "초과판매 0"은 조건부 사실 |
| 126 | 미들웨어·SRE | 힙 설정이 이미지 env 에 덮어써짐 | 매니페스트가 아니라 실행 중 프로세스의 실효값으로 확인 |

<small>**Table 5** — 선별 사례. 출처: portfolio/README.md §4, docs/troubleshooting/README.md. 12-04 호스트 슬립(TS-046)으로 VM 9대가 약 15분 멈춘 사건도 기록했다(완전 정상화 34분, 유실 없음).</small>

---

# 21. 검증 방법론 — 구현자와 검증자를 분리했고, 검증자가 실제로 Gate 를 막았다

> 구현 에이전트의 완료 보고가 아니라 읽기 전용 `gate-verifier` 의 독립 재실행으로만 Gate 를 통과시킨다. Gate 2·4 는 FAIL → 수정 → PASS, Gate 5 는 목표 유지로 FAIL.

![h:410](./figures/fig-26.png)

<small>**Figure 17** — Gate 루프와 실제로 잡힌 것. 출처: PROGRESS.md §1·§3-8-2, CLAUDE.md §4.</small>

---

# 22. 측정하지 않았거나 확인하지 못한 것

> 비어 있는 곳을 추정으로 채우지 않았다. 아래는 "유효 측정 없음" 또는 "미수행"이다.

| 구분 | 항목 |
|---|---|
| 유효 측정 없음 | 읽기 3,500 RPS (1차 k6 OOM, 2차 노드 OOM) · 5,000 RPS · 게이트웨이 단일 파드 처리량 |
| 미수행 (Phase 3) | Istio mTLS · Keycloak · 서비스의 Vault 실사용 · `data` NS 정책 · ArgoCD 의 GitHub Sync (소스는 클러스터 내부 스냅샷) |
| 미확인 | 백업 restore · 0.2.x CI 전체 재실행 · 알림 외부 발송(수신자 `null`) · 한계 5 의 0.2.x 재측정값 |
| 이 덱 | PPTX 의 PowerPoint·Keynote 렌더링 시각 확인은 하지 못함 |

<small>**Table 6** — 출처: portfolio/README.md Table 11·12. 성능 수치는 대부분 조건마다 1회 실행(분산 미상).</small>

---

# 23. 다음 단계 — 측정이 끝난 뒤에만 개발한다 (사용자 방침)

> 가장 가까운 일은 catalog L1 결과 반영(TS-128)이고, Gate 5 는 원래 목표를 유지한 채 다시 검증받는다.

- **catalog L1 (TS-128)**: 로컬 `--cpus 1` 전후 측정 → prod 재측정 → Gate 5 재검증
- **TS-126 후속**: 나머지 6개 서비스 Dockerfile 의 힙 플래그를 `JAVA_TOOL_OPTIONS` 로 일원화(이미지 재빌드)
- **쓰기(TS-125)**: 동기복제 해제 대조 실험 여부는 사용자 결정 사항 — 현재 구성 유지
- **3,500·5,000 RPS**: 생성기 메모리를 (노드 할당 가능 − 기존 limit 합)으로 산정해 재시도
- **보안·운영**: Istio mTLS · Keycloak · Vault 서비스 연동 · 알림 수신자 · 백업 restore 검증
- **형상**: 브랜치 `platform/phase0-5-build`, PR #1 열림·미병합. 이 덱의 커밋은 사용자 승인 후

<small>**Table 7** — 출처: portfolio/README.md Table 12, TS-124~128, PROGRESS.md §3-8-2.</small>

---

# 부록 — 기반 기술과 아이콘 출처

> 아이콘은 각 프로젝트 공식 배포처의 원본이며 출처·라이선스는 `docs/assets/icons/SOURCES.md` 에 기록했다. 공식 자산이 없거나 상표 정책이 막는 것은 텍스트로 표기했다.

![h:44 icon](../docs/assets/icons/kubernetes.png) Kubernetes ![h:44 icon](../docs/assets/icons/cilium.png) Cilium ![h:44 icon](../docs/assets/icons/helm.png) Helm ![h:44 icon](../docs/assets/icons/ansible.png) Ansible ![h:44 icon](../docs/assets/icons/terraform.png) Terraform

![h:44 icon](../docs/assets/icons/postgresql.png) PostgreSQL ![h:44 icon](../docs/assets/icons/cloudnativepg.png) CloudNativePG ![h:44 icon](../docs/assets/icons/redis.png) Redis ![h:44 icon](../docs/assets/icons/apache-kafka.png) Kafka ![h:44 icon](../docs/assets/icons/strimzi.png) Strimzi

![h:44 icon](../docs/assets/icons/prometheus.png) Prometheus ![h:44 icon](../docs/assets/icons/grafana.png) Grafana ![h:44 icon](../docs/assets/icons/grafana-loki.png) Loki ![h:44 icon](../docs/assets/icons/grafana-tempo.png) Tempo ![h:44 icon](../docs/assets/icons/opentelemetry.png) OpenTelemetry ![h:44 icon](../docs/assets/icons/scouter.png) Scouter

![h:44 icon](../docs/assets/icons/trivy.png) Trivy ![h:44 icon](../docs/assets/icons/open-policy-agent.png) Gatekeeper(OPA) ![h:44 icon](../docs/assets/icons/vault.png) Vault ![h:44 icon](../docs/assets/icons/argo.png) ArgoCD ![h:44 icon](../docs/assets/icons/grafana-k6.png) k6 ![h:44 icon](../docs/assets/icons/chaos-mesh.png) Chaos Mesh

<small>Java 21 · Spring Boot 4.0.10 / Framework 7.0.11 · SeaweedFS · Hubble · Alloy 는 텍스트 표기. 모든 로고는 각 소유자의 상표이며 후원·인증·제휴를 뜻하지 않는다. Redis is a registered trademark of Redis Ltd.</small>
