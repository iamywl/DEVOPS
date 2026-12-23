---
marp: true
theme: default
paginate: true
size: 16:9
footer: "선착순 티켓팅 플랫폼 · 4개 직무 포트폴리오 · 기준 2026-12-23 (주문 0.2.13, prod)"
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

<small>기준일 2026-12-23 · 주문 0.2.13 · 재고 0.2.14 · 게이트웨이 0.2.12 · 나머지 0.2.11(측정 버전은 슬라이드마다 표기) · 수치는 `PROGRESS.md`·`sre/reports/` 의 실행 출력만 인용. Spring·GitHub 는 상표 정책상 텍스트로 표기. 아이콘 출처: docs/assets/icons/SOURCES.md</small>

---

# 1. 요약 — 정합성은 지켰고 처리량 목표는 못 채웠다

> 선착순 티켓팅·주문·결제·정산 시스템을 직접 만들고, 부하와 장애를 일부러 일으켜 쟀다. 돈과 재고는 맞았고, 처리량과 응답 시간은 목표에 못 미쳤다.

| 무엇을 쟀나 | 처음 | 지금 | 목표 | 판정 |
|---|---|---|---|---|
| Redis 장애 중 초과판매 (재고 600) | 214건 | **0건** | 0 | PASS |
| DB primary 종료 시 주문 중단 | 23.3~24.5 s | 27.0~33.1 s | < 30 s | 3회 중 1회 초과 |
| 읽기 2,000 RPS 의 오류(503) | 37.28% | **0건** | — | 개선 |
| 읽기 2,000 RPS 의 p95 (Nginx 캐시 끔) | 2,631 ms | **47~189 ms** | < 50 ms | FAIL |
| 쓰기 처리량 | 12 TPS | **193 / 239 TPS** | 500~1,000 | FAIL |

<small>**Table 1** — 처음은 12-04~05(읽기 12-05), 지금은 12-23 의 측정(초과판매는 12-06)이며 버전과 부하 조건은 뒤 슬라이드에 적었다. p95 = 요청 100건 중 95건이 이 시간 안에 끝남. 출처: PROGRESS.md §3-7·§3-8-6.</small>

---

# 2. 단계별 완료 검사 — 7단계 중 5단계 통과, 부하·카오스는 FAIL 로 남겼다

> Gate 는 단계마다 두는 완료 검사다. 만든 쪽이 아니라 수정 권한이 없는 검증 에이전트가 명령을 다시 실행해 판정한다. 목표를 낮춰 통과시키지 않았다.

| Gate | 범위 | 결과 |
|---|---|---|
| 0 | 클러스터 구축 | PASS |
| 1 | 데이터·메시징 이중화 | PASS |
| 2 | 서비스 빌드·배포 | PASS (첫 판정 FAIL: 이미지 취약점 CRITICAL 14) |
| 3 | DevSecOps · GitOps | PASS |
| 4 | 관측 | PASS (첫 판정 FAIL: Tempo 메모리 부족 · trace 단절) |
| 5 | 부하 · 카오스 | FAIL (독립 검증 4회. 쓰기·읽기·확장 미달) |
| 6 | 포트폴리오 | 조건부 PASS (PowerPoint 화면 확인이 남음) |

<small>**Table 1a** — 출처: PROGRESS.md §1·§3-8-2·§3-8-3.</small>

---

# 3. 아키텍처 — 3개 클러스터, 서비스 7개, 접점은 고정 NodePort

> 공용 도구(레지스트리·관측·ArgoCD·Vault)는 `platform` 에 한 번만 설치하고, 서비스·데이터는 `dev`·`prod` 에 둔다. LoadBalancer VIP 는 Tart softnet 이 막아(TS-011) 전부 NodePort 로 잇는다.

![h:395](./figures/s-arch.png)

<small>**Figure 2** — Tart VM 9대 위 3개 클러스터. 노드 합계 36 vCPU / 71GB, 호스트 128GB. 출처: CONTRACTS.md §3~4, PROGRESS.md §2. Kubernetes v1.35.11 · Cilium 1.20.5, 노드 9/9 Ready (Gate 0 실측).</small>

---

# 4. 4개 직무 관점 — 직무마다 가장 강한 실측 증거

> 네 직무는 같은 시스템의 네 단면이다. 구현·측정·재검증에 AI 코딩 에이전트를 썼고, 목표·설계 결정·승인은 내가 했다.

| 직무 | 가장 강한 실측 증거 | 슬라이드 |
|---|---|---|
| 관측 | prod 201 주문 표본 **40/40 trace 연결** · 대시보드 쿼리 **107 / 빈 결과 0** · 알림 규칙 61 | 5~6 |
| DevOps · DevSecOps | 이미지 CRITICAL **14 → 0**(재스캔에서 다시 나온 1건도 패치) · 정책 위반 5/5 거부 · 네트워크 정책 18/18 | 7~8 |
| SRE | PG primary 종료 시 쓰기 중단 **27.0~33.1 s**(목표 30 s, 3회 중 1회 초과) · 카나리 자동 롤백 8.4~14.3 s · 배포 중 503 제거 | 9~10 |
| 미들웨어 | 초과판매 **214 → 0** · 중복결제 0 · 원장 차이 0.00 (Redis 페일오버 포함) | 11~12 |

<small>**Table 2** — 직무별 대표 증거. 출처: portfolio/README.md Table 1 (PROGRESS.md §3-1-1·§3-2·§3-3-1·§3-7). 각 값의 조건·한계는 해당 슬라이드에 적었다.</small>

---

# 5. 관측 — Kafka 에서 끊기던 trace 를 이어 주문 1건을 끝까지 본다

> Kafka 경계 단절(TS-042)을 고쳐 prod 201 주문 표본 **40/40 연결**, 선착순 주문 부하에서 1,000/1,000 연결(앱 0.2.4). Gate 4 PASS.

![w:1150](./roles/figures/r-obs-trace-fix.png)

- 수정 전(12-04): Kafka 이후 별도 trace (OutboxRelay.poll 루트)
- 수정 후(12-05 검증자): CONNECTED 40 / BROKEN 0, 예) 5서비스 49스팬(Kafka 스팬 11)
- 대시보드 쿼리 107개 실행, 오류 0, 빈 결과 0

<small>**Figure 3** — 끊긴 원인과 수정. trace 에 잡히는 서비스는 5개(gateway·order·inventory·settlement·notification)다. 40/40 은 검증자 스크립트 출력(PROGRESS.md §3-3-1). 한계: 알림 외부 발송 없음(수신자 null).</small>

---

# 6. 관측 — 완료 보고 뒤 Tempo OOM 을 독립 검증이 찾았다 (TS-045)

> 구현 측은 "관측 완료"라 보고했지만 독립 검증(읽기 전용 검증 에이전트)이 Tempo CrashLoop·exemplar 0 으로 Gate 4 를 FAIL 시켰다. limit 1Gi → 2Gi 로 고쳐 재검증 PASS.

- 기동 직후 1,233 Mi 가 1 Gi limit 을 넘음 → 1 Gi 로는 모자람
- 2 Gi 적용 후 관측 구간(06:36~06:46Z) 재시작 0
- 12-05 Gate 4: limit 2 Gi · 클러스터 OOMKilled 0 · `delete pod` 후 Ready +73 s · 이전 trace 조회 200

<small>**Figure 4** — tempo-0 메모리(kubectl top). 데이터: docs/evidence/phase4/tempo-oom/09-tempo-stability-15min.csv. 06:40 의 69 Mi 두 줄은 CSV 원문이며 원인 미확인. Tempo 부하 검증은 약한 부하(최대 57.7 req/s).</small>

![bg right:48% fit](./figures/chart-tempo-memory.png)

---

# 7. DevSecOps — Trivy 게이트가 CRITICAL 14건으로 실제로 빌드를 막았다

> 임계 완화·`.trivyignore` 없이 파이프라인이 스스로 멈췄다(0.1.x). Spring Boot 4.0.10 / Framework 7.0.11 마이그레이션 후 서비스 이미지 7개 CRITICAL 0 · HIGH 0 (12-05).

![w:1150](./figures/fig-04.png)

- 위반 매니페스트 5종 전부 거부(Gatekeeper 4 · PodSecurity 1), Cilium 정책 허용/차단 18/18 (dev, prod)
- 0.2.7 dry-run: push 를 뺀 전 단계 PASS(301 s). 한계: 사이드카 `nginx-edge` HIGH 26 · exporter HIGH 8 잔존(12-06 스캔)

<small>**Figure 5** — CI 파이프라인(0.1.x 시점). Trivy 에서 멈추고(빨강) 이후 단계는 클러스터에서 별도 실증했다. 출처: infra/cicd/README.md, PROGRESS.md §3-2.</small>

---

# 8. DevSecOps — CRITICAL 14 → 0, 그리고 16일 뒤 다시 1

> 패치 가능한 라이브러리를 BOM 재정의로 올려 HIGH 는 0 이 됐고, 남은 CRITICAL 2(이미지당)는 Framework 6.2.19 에서 막혔다. 프레임워크 자체를 올려 0 이 됐다.

- 0.1.x: CRITICAL 이미지당 4~8 → 2 (합계 14)
- 0.2.5: **CRITICAL 0 · HIGH 0** (서비스 이미지 7개)
- 12-22 재스캔: 같은 0.2.7 이미지 6개에서 **CRITICAL 1**(Tomcat, CVE-2026-118028) → Tomcat 11.0.29 로 올린 0.2.9 는 CRITICAL 0 · HIGH 5(OS 패키지)
- 12-23: 베이스 이미지와 `login`·`passwd` 갱신 → 7개 이미지 **CRITICAL 0 · HIGH 0**(TS-137)
- 테스트 단위 62 · 통합 110: 실패 0, 건너뜀 4

<small>**Figure 6** — 스캔 3회 변화(0.1.x 기록). 데이터: docs/evidence/phase2/trivy/, TS-007. 0.2.5 값은 PROGRESS.md §3-1-1, 재스캔은 TS-133 과 docs/evidence/price-xff-20261222/trivy-0.2.9.txt.</small>

![bg right:50% fit](./figures/chart-trivy.png)

---

# 9. SRE — PG primary 를 죽이면 쓰기는 27~33초 뒤 돌아온다

> 목표는 30 s 다. 0.2.7 은 3회 모두 안이었고, 최신 0.2.13 은 3회 중 1회가 33.1 s 로 넘었다. 0.2.7 은 0.1.x 보다 평균 약 4.1 s 길어졌고(23.9 → 28.1 s, 각 3회) **이유는 조사하지 않았다**. 성공 응답을 받은 주문 148건의 유실은 0 이다(0.1.x).

- 한계: 컨트롤 플레인 생존 조건(CP 장애 미실행), 첫 성공 응답까지 잰 값(TS-144)
- 서비스 파드 종료(0.2.0, 각 1회)는 Ready 복귀 5.59 s(유휴) · 8.18 s(부하), 그동안 1초 간격 프로브 실패 0
- 부하 중에는 "처리 중"으로 남은 주문 1건이 나왔다(한계 4. 12-23 에 자동 환불을 배포)

<small>**Figure 7** — 데이터: sre/reports/e3-cnpg-kill/ (0.1.x), sre/reports/e3-cnpg-kill-0.2.7/, e3-cnpg-kill-0.2.13/. 0.2.7 에서 조회 중단은 없었다.</small>

![bg right:50% fit](./roles/figures/r-chart-e3-versions.png)

---

# 10. SRE · DevOps — 느려진 카나리를 8.4~14.3초 만에 되돌렸다

> 응답 지연(300·450·700 ms)을 넣은 새 버전을 5번 모두 자동으로 중단했다. 12-23 재측정 4번은 6.4~9.6초였다. 목표는 60 s 다.

- **한정**: 카나리 Ready 이후 주입만. Ready 이전 경로는 progressDeadline 180 s(최대 약 180 s)로 **미시험**
- 임계값은 그대로 두고 분석 주기·동시 호출·curl 타임아웃을 줄였다(TS-073)
- 이전 측정(API 404 불량 20.2~21.9 s, 지연 불량 96.6·110.0 s)은 **측정 시작점이 달라**(파드 기동 시간 포함) 단축으로 비교하지 않는다
- 가짜 값을 잡은 사례: 감지 시각이 카나리 Ready 보다 12초 앞섬 → 도구를 의심했다(TS-034)

<small>**Figure 8** — 지연 주입 후 abort 까지(0.2.5, n=5). 데이터: sre/reports/e2-canary-delay-v2/, sre/reports/README.md §7.4.</small>

![bg right:46% fit](./figures/chart-rollback.png)

---

# 11. 미들웨어 — 주문 1건이 여러 서비스와 Kafka 를 지나도 장부가 맞는다

> Redis Lua 원자 차감 · 멱등 키 · Outbox · 복식부기 원장으로 정합성을 지킨다. 100스레드/재고 40 → **정확히 40 성공**, 동일 키 20 동시 → **주문 1건**, 원장 100건 차이 0.

![h:380](./figures/fig-03.png)

<small>**Figure 9** — 주문 흐름: 동기 구간과 Kafka 이후 비동기 구간(Outbox 릴레이 → order.paid → 원장·감사). 경계가 trace 단절 위치와 같다. 출처: edudoc/04, docs/known-limitations.md. 한계: 위 테스트는 단일 저장소 조건.</small>

---

# 12. 미들웨어 · SRE — Redis 를 죽였을 때 초과판매 214, 코드 수정 후 0

> 0.1.x 에서 Redis master 장애(pod-failure 45 s) 중 재고 600 에 PAID **814** → 초과판매 **214**. 앱 0.2.5 에서 같은 조건 PAID 600/600 ×2 · 초과판매 **0**.

| 조건 | 결과 |
|---|---|
| 수정 전 (0.1.x) | PAID 814 / 재고 600 · **초과판매 214** |
| 수정 후 (0.2.5, 2회) | PAID 600/600 · **초과판매 0** · 승격 2.1~2.2 s |
| 네트워크 고립 (0.2.6) | Redis 재고 숫자가 12 어긋났다가 예약 만료 뒤 **0** |
| 부하 중 (0.2.6 분산 20,000건) | 초과판매 0 · 중복결제 0 · 원장 차이 **0.00** |

<small>**Figure 10** — 초과판매를 0 으로 만든 수정은 PostgreSQL 의 총좌석 상한(TS-062, 0.2.0)이다. 214건이 생긴 정확한 경로는 미확정. 데이터: sre/reports/e4-redis-kill/d-podfailure-600-oversell/verify.txt, e4-redis-kill-v5·v6/. 주입은 pod-failure 이며 pod-kill 이 아니다.</small>

![bg right:42% fit](./figures/chart-oversell.png)

---

# 13. 읽기 개선 과정(12-06) — 503 은 37.28% → 0건, p95 90 ms 는 목표 미달

> 2,000 RPS 를 처음과 같은 옵션으로 다시 재서 **503 0 / 321,761건, 보내지 못한 요청 17,772 → 4, p95 중앙값 2,631 → 90.2 ms**. 3,500 RPS 첫 유효 측정은 503 7.71% · p95 1,048 ms(1회). 목표 p95 < 50 ms 에는 못 미쳤다. 12-23 결과는 슬라이드 18.

![h:330](./figures/chart-ts129-503.png)

<small>**Figure 13b** — 37.28 → 7.04 → 13.84 / 3.56 → 0.00 %. 조건마다 1회. 같은 설정의 13.84% 와 3.56% 는 파드 나이(약 3분 대 약 1시간)만 다르다(잡음). 첫 값과 마지막 값만 같은 옵션(VU 20/150)이고 가운데 세 값은 200/2,000 이다(TS-130). 같은 구성의 다른 두 실행: 503 9건·53건, p95 81.2·104.5 ms. 출처: sre/reports/01-read-spike-ts129/, 01-read-spike-0.2.7/.</small>

---

# 14. 읽기 1단계 — 먼저 막힌 곳은 게이트웨이였다 (503 37.28% → 7.04%)

> 게이트웨이의 CPU·메모리·동시 처리 한도가 먼저 찼다. 고친 뒤 p95 중앙값은 2,630.6 → **1,097.1 ms**, 메모리 부족 종료는 **0** 이다. 그다음 병목은 catalog(파드 8개 상한, CPU 166%/70%)로 옮겨 갔다.

![h:360](./figures/chart-ts124-before-after.png)

<small>**Figure 11** — 2,000 RPS 의 503 비율·파드 p95 중앙값·게이트웨이 OOMKilled(이전 / v1 / v2). 부하 생성기의 VU 상한이 다르다(기준 20/150, v1·v2 200/2,000, TS-130). 뒤쪽이 더 가혹한 조건이라 개선이 부풀려지지는 않았다. 조건마다 1회, 생성기와 서버가 한 호스트를 나눠 쓴다. 출처: sre/reports/01-read-spike-after-ts124/README.md. **목표 p95 < 50 ms 에는 이 단계에서도 미달.**</small>

---

# 15. 읽기 2단계 — 로컬에서 통한 L1 캐시가 prod 에서는 효과가 없었다 (TS-129)

> 로컬(응답 15,467 B)에서 히트당 CPU 0.30 → 0.12 ms 였지만, prod 목록 응답은 **376 B** 라 줄일 비용이 작았다. 응답 크기를 먼저 확인하지 않은 실수다.

| | 로컬 하네스 (`--cpus 1`) | prod (0.2.7) |
|---|---|---|
| 목록 응답 | 15,467 B (이벤트 100건) | **376 B** (이벤트 3건) |
| 히트당 CPU | 약 0.30 → 0.12 ms (−60%) | 약 1.2 ms/요청, 변화 없음 |
| p95 < 50 ms 최대 RPS | 약 2,500 → 6,000 (격자 기준) | 미달. 2,000 RPS 2회: 503 13.84% · 3.56%, p95 833 · 469 ms |
| L1 동작 | — | hit 277,138 중 L1 269,169 (97%) — 정상 |

- 로컬 수치는 prod 로 환산하지 않는다(게이트웨이·TLS·에이전트 export 가 로컬에 없음). 교훈: 측정 전 `curl -w %{size_download}` 한 번.
- 503 은 실행마다 크게 달라 L1 효과를 판정할 수 없고, "효과 없음"의 근거는 요청당 CPU 가 그대로라는 점이다.

<small>**Table 3a** — 출처: sre/reports/catalog-l1-local-20261206/, sre/reports/01-read-spike-0.2.7/, TS-128·129. 로컬은 단일 호스트 Docker·단일 실행, prod 0.2.7 은 2회.</small>

---

# 16. 읽기 3단계 — 요청당 CPU 에서 관측 에이전트의 몫을 쟀다 (dev A/B)

> 관측 에이전트 둘의 몫은 catalog 40.5%, gateway 25.7% 다. CPU 가 15% 이상 줄 때만 채택하기로 했는데, Scouter 제거가 이 기준을 넘은 것은 catalog 뿐이다.

| 변형 | catalog ms/req | gateway JVM ms/req |
|---|---|---|
| 기준선 (2회) | 0.371 / 0.369 | 1.031 / 1.071 |
| 에이전트 둘 다 끔 | **0.220 (−40.5%)** | **0.781 (−25.7%)** |
| OTel 만 (Scouter 제거) | **0.252 (−31.9%)** | 0.952 (−9.4%, 규칙 미달) |
| 샘플러 5% · nginx 로그 끔 · 히스토그램 끔 | −3.5% · −4.1% · −1.9% | +4.5% · −7.5% · −1.2% |

- prod 적용: gateway·catalog OTel 만, HPA min 4+4, catalog requests 500m·목표 50%, 게이트웨이 연결 수명 60s(12-22 부터 10s)
- **대가**: 두 서비스는 prod 에서 Scouter 없음(OTel trace 100%, 나머지 5개는 두 에이전트)
- **한계**: prod 개선은 묶음 적용한 용량·연결 변경과 교란됨. 변형은 1회씩

<small>**Table 3b** — dev 파드 1개, 평탄 504 rps 의 비중이며 prod 로 환산하지 않는다. 기준선 3회의 잡음은 0.009 / 0.068 ms. 출처: sre/reports/ts129-dev-ab-20261206/, docs/reports/debates/ts129-round2-decision.md.</small>

---

# 17. 자동 확장 — 503 20.80% → 3.36%, 연쇄 확장은 일부만 보였다

> 확장한 것은 gateway(4→8)와 queue(3→4)뿐이다. catalog 는 4파드로 버텼고 쓰기 서비스는 이 시험에서 확장하지 않았다(주문 비율이 1%). 별도 선착순 주문 부하에서는 재고·주문 서비스가 3→8 로 늘었다.

| | 12-05 | 12-06 (조정 후) |
|---|---|---|
| 요청 / 503 | 1,123,995 / 233,827 (20.80%) | 1,125,640 / 37,838 (**3.36%**) |
| p95 중앙값 · dropped | 770.2 ms · 2,170 | 357.0 ms · 1,144 |
| gateway · queue · catalog | 3→6 · 3→6 · 3→8 | 4→8 · 3→4 · 4 유지 |
| 정합성 | PASS | PASS (초과판매 0 · 중복결제 0 · ledger diff 0.00) |

<small>**Table 3c** — 같은 옵션(STEPS 400→3,200, PRE_VUS 20, MAX_VUS 150)·1회. 1차 시도는 `--set` 누락으로 노드 OOM 9건, 무효(TS-130). 출처: sre/reports/03-hpa-ts129/.</small>

---

# 18. 12-23 재도전 — 쓰기는 139 → 193 / 239 TPS, 목표 500 은 여전히 미달

> 게이트웨이 차단기가 **느리지만 성공한 주문**을 장애로 세어 10초씩 모든 주문을 막고 있었다. 기준을 주문만 3초 → 10초로 고쳤다(TS-135).

| 무엇 | 조건 | 결과 | 목표 |
|---|---|---|---|
| 쓰기 (800 VU) | 수정 전 0.2.9 | 138.9 TPS · 503 27.51% | 500 TPS |
| 쓰기 (800 VU) | 수정 후 0.2.13, 2회 | **192.7 / 238.8 TPS** · 503 0.98 / 0.92% | 500 TPS |
| 쓰기 (800 VU) | 현재 배포본 0.2.15, 2회 | 178.1 / 200.4 TPS · 503 2.05 / 1.45% | 500 TPS |
| 읽기 2,000 RPS | Nginx 캐시 끔, 3회 | p95 189 → 81 → 47 ms | < 50 ms |
| 읽기 3,500 RPS | Nginx 캐시 끔 | **503 13.78%** | < 50 ms |
| 읽기 5,000 RPS | Nginx 1초 캐시 켬 | 503 0건 · p95 2.8~4.1 ms | 판정 제외 |

- 캐시를 켠 값은 대부분 Nginx 가 답한 것이다. 카탈로그 서비스의 성능으로 주장하지 않는다
- 앞서 "DB 커밋이 병목"이라 한 결론은 틀렸다. 다음 병목은 **맥 호스트 CPU** 다(부하 중 유휴 0~2%, 이후 207.4 / 206.4 TPS, TS-140)

<small>**Table 3d** — 수정 전은 1회(워밍업 없음), 수정 후는 워밍업 뒤 2회라 상승분 일부는 워밍업 효과일 수 있다. 여러 설정을 함께 바꿨다. 출처: sre/reports/02-write-0.2.13/, 01-read-spike-edge-cache/.</small>

---

# 19. 무엇이 왜 실패했나 — Gate 5 FAIL 의 원인을 환경·코드·결정·실수로 나눴다

> 목표를 낮추지 않고 FAIL 로 둔다. 원인 분류는 측정으로 좁힌 범위까지만 적었다.

- 파랑: **코드·구성** (차단기 기준은 고침, 다음 쓰기 병목은 맥 CPU)
- HPA 는 이후 6개·5개까지 늘었지만 노드 메모리가 바닥났다(TS-143)
- 주황: **환경** (호스트 단일 IP, 생성기·서버 한 호스트)
- 빨강: **작업자 실수** (TS-127 · TS-130)
- 쓰기 500 TPS 는 **이 맥에서 나오기 어렵다(추정)**. 읽기도 목표 미달이고, HPA 는 노드 메모리에 막혀 7개 중 최대 6개다(TS-143)

<small>**Figure 15** — Gate 5 미달 항목과 원인. 출처: PROGRESS.md §3-8-6, TS-127·130·135·136·140·143.</small>

![bg right:52% fit](./figures/s-gate5-causes.png)

---

# 20. Gate 5 판정표 — 통과한 것과 못 한 것을 같은 표에 둔다

> 12-23 독립 검증 판정: **FAIL**. 통과: 정합성·캐시 적중률. 미달: 쓰기·읽기·확장. 판정 뒤에 다시 잰 롤백은 충족, DB 복구는 3회 중 1회 초과다.

| 항목 | 목표 | 실측 | 판정 |
|---|---|---|---|
| 초과판매 · 중복결제 · 원장 | 0 · 0 · 0 | **0 · 0 · 0.00** | <span class="pass">PASS</span> |
| PG primary 종료 시 주문 중단 | < 30 s | 27.0~33.1 s | 3회 중 1회 초과 |
| 카나리 자동 롤백 | < 60 s | 6.4~9.6 s | <span class="pass">PASS</span> |
| 쓰기 처리량 | 500~1,000 TPS | 192.7 / 238.8 TPS | <span class="fail">FAIL</span> |
| 읽기 2,000 RPS p95 (캐시 끔) | < 50 ms | 47~189 ms · 503 0건 | <span class="fail">FAIL</span> |
| 읽기 3,500 · 5,000 RPS (캐시 끔) | < 50 ms | 3,500: 503 13.78% / 5,000: 미측정 | <span class="fail">FAIL</span> |
| HPA 연쇄 확장 | 입증 | 부분: 7개 중 4개만 확장(주문·재고 6→8, 게이트웨이 4→5, 알림 2→4) | <span class="fail">FAIL</span> |

<small>**Table 4** — 현재 버전 측정(12-23). Nginx 캐시를 켜면 5,000 RPS 까지 503 0건 · p95 2.8~4.1 ms 지만 서비스 성능이 아니어서 판정에 쓰지 않았다. 복구·롤백 재측정은 아직 독립 검증을 받지 않았다. 출처: PROGRESS.md §3-8-6.</small>

---

# 21. 운영 실수 두 건 — 부하 생성기 설정이 노드 메모리를 고갈시켰다

> 3,500 RPS 재측정 중 생성기 44파드를 메모리 448Mi 로 띄워 워커 노드 메모리 부족 13건, prod-w3 일시 NotReady. **이 실행은 무효다**(이후 1회 유효 측정: 503 7.71%).

![h:150](./figures/fig-29.png)

- TS-127: victim 13건 전부 `k6`, 게이트웨이·order-payment 파드 1개씩 재시작, data NS 0. 사후 verify·smoke PASS
- 교훈: NS quota 안이라고 노드에 여유가 있는 것이 아니다 — 생성기 메모리는 (노드 할당 가능 − 기존 limit 합)으로 상한 계산

- **TS-130 (12-06 오후)**: 분산 생성기를 12-05 기준 실행의 `--set` 옵션 없이 실행 → 03 1차에서 prod-w2 노드 OOM 9건(무효). 앞서 01 재측정들을 "같은 조건"이라 적은 표기는 부정확했고(VU 상한 200/2,000 대 20/150), 옵션까지 같게 다시 재서 바로잡았다

<small>**Figure 16** — TS-127 의 연쇄. 출처: TS-127, TS-130, sre/reports/01-read-spike-after-ts124/run-3500-INVALID-*, sre/reports/03-hpa-ts129/run1-INVALID-default-vus/.</small>

---

# 22. 배포 전 점검 — 테스트가 다 통과해도 남아 있던 결함 세 가지

> 12-22 점검에서 찾아 고치고, dev 와 prod 에 배포해 같은 공격과 같은 배포를 다시 해 봤다.

| 결함 | 고치기 전 | 고친 뒤 |
|---|---|---|
| 결제 금액을 클라이언트가 정했다 | 22만 원 좌석이 0.01원에 결제됨 (dev) | 조작 4종 모두 거절(422), 재고 변화 없음 (dev·prod) |
| IP 를 위조하면 요청 제한을 피했다 | 위조 180건 중 차단 0 (dev) | 차단 80건 (dev) · 15건 (prod, 파드 4개로 한도가 나뉨) |
| 배포할 때마다 일부 조회가 실패했다 | 재시작 중 503 28 / 290 (dev) | 0 / 820 (dev) · 0 / 1,831 (prod) |

- 초과판매·원장 검사는 모두 통과하고 있었다. 금액이 틀려도 **틀린 금액끼리는 맞아떨어지기 때문**이다
- 503 은 종료되는 파드로 가던 게이트웨이 연결 때문으로 보인다. 파드 종료를 15초 늦추고 연결 수명을 10초로 줄이자 사라졌다

<small>**Table 5a** — 출처: TS-131·132·134, docs/evidence/price-xff-20261222/, docs/evidence/graceful-drain-20261222/. dev 재시작 측정은 카탈로그·게이트웨이를 2회씩, 초당 약 15건 조회.</small>

---

# 23. 트러블슈팅 하이라이트 — 실패 기록은 숨기지 않고 원인까지 좁혔다

> TS-001~138 중 직무별로 가장 가르침이 큰 7건. 전부 docs/troubleshooting/README.md 에 있다.

| TS | 직무 | 무슨 일 | 교훈 |
|---|---|---|---|
| 001 | 미들웨어 | 원장 쓰기가 읽기 풀 autocommit 으로 실행 | Mock 단위 테스트는 못 잡고 실DB 테스트만 잡는다 |
| 034 | DevOps | 롤백 시간이 카나리 Ready 보다 앞섬(가짜 값) | 값이 너무 좋으면 측정 도구부터 의심 |
| 045 | 관측 | 완료 보고 후 Tempo OOM, 검증자가 발견 | 구현자 자체 보고만으로 Gate 를 닫지 않는다 |
| 054 | SRE | Redis 페일오버 중 재고 600 에 814건 판매 | "초과판매 0"은 조건부 사실 |
| 131 | 미들웨어 | 클라이언트가 보낸 금액을 그대로 결제 | 정합성 검사가 맞아도 입력값이 틀리면 틀린 장부가 맞아떨어진다 |
| 126 | 미들웨어·SRE | 힙 설정이 이미지 env 에 덮어써짐 (0.2.7 에서 7개 서비스 근본 수정) | 매니페스트가 아니라 실행 중 프로세스의 실효값으로 확인 |
| 129 | 관측·SRE | L1 캐시가 prod(376 B 응답)에서 무효, 가설 오류 | 최적화 전 prod 실제 값부터 재고, 막히면 추정 대신 A/B |

<small>**Table 5** — 선별 사례. 출처: portfolio/README.md §4, docs/troubleshooting/README.md. 12-04 호스트 슬립(TS-046)으로 VM 9대가 약 15분 멈춘 사건도 기록했다(완전 정상화 34분, 유실 없음).</small>

---

# 24. 검증 방법론 — 구현자와 검증자를 분리했고, 검증자가 실제로 Gate 를 막았다

> 만든 쪽의 완료 보고가 아니라, 수정 권한이 없는 검증 에이전트의 재실행으로만 단계를 통과시킨다. Gate 2·4 는 FAIL → 수정 → PASS, Gate 5 는 목표 유지로 FAIL.

![h:410](./figures/fig-26.png)

<small>**Figure 17** — Gate 루프와 실제로 잡힌 것. 출처: PROGRESS.md §1·§3-8-2, CLAUDE.md §4.</small>

---

# 25. 측정하지 않았거나 확인하지 못한 것

> 비어 있는 곳을 추정으로 채우지 않았다. 아래는 "유효 측정 없음" 또는 "미수행"이다.

| 구분 | 항목 |
|---|---|
| 유효 측정 없음 | 캐시를 끈 읽기 5,000 RPS · 주소가 다양한 실제 조회 트래픽 · 게이트웨이 단일 파드 처리량 |
| 미수행 (Phase 3) | Istio mTLS · Keycloak · 서비스의 Vault 실사용 · ArgoCD 의 GitHub Sync (소스는 클러스터 내부 스냅샷) |
| 미확인 | prod 에서 Scouter 제거만의 개별 효과(묶음 적용, 교란) · 토론이 정한 주문 1,000건 trace 재검증 · Redis·Kafka 장애의 0.2.13 재측정 |
| 이 덱 | PPTX 는 Google Slides 에서 쓰도록 만들었고 LibreOffice 로 전 쪽을 확인했다. Google Slides·PowerPoint·Keynote 화면은 미확인 |

<small>**Table 6** — 출처: portfolio/README.md Table 11·12. 성능 수치는 대부분 조건마다 1회 실행(분산 미상).</small>

---

# 26. 다음 단계 — 측정이 끝난 뒤에만 고친다

> 원래 목표를 유지한 채 확인된 병목부터 줄인다. 내가 정한 원칙이다.

- **읽기**: 캐시를 끈 3,500 RPS 에서 503 13.78% — 게이트웨이와 카탈로그의 요청당 CPU 부터 줄인다
- **관측 범위**: gateway·catalog 의 Scouter 제외가 gateway 에서는 dev 근거(−9.4%)가 약하다 — 재확인 필요
- **쓰기(TS-140)**: 맥 CPU 가 병목으로 확인됐다. 주문당 CPU 를 줄이거나 서버를 늘린다. 동기복제는 유지
- **측정 조건**: 실행 전 `loadgen.sh plan` 의 `공통:` 줄을 기준 실행과 대조(TS-130)
- **보안·운영**: Istio mTLS · Keycloak · Vault 서비스 연동 · 백업 복원 훈련의 정기 실행
- **보안**: 서비스 이미지 HIGH 는 0 이 됐다. 이미지 정기 재스캔을 자동화

<small>**Table 7** — 출처: portfolio/README.md Table 12, TS-124~138, PROGRESS.md §3-8-3~§3-8-6.</small>

---

# 부록 A. 읽기 — 중간 값(v1)은 "수정이 적용되지 않은" 측정이었다 (TS-124 → TS-126)

> 설정을 55% 로 바꿨는데 이미지의 `JDK_JAVA_OPTIONS`(75%)가 우선해 실제 힙은 768Mi 였다. v1 이 OOM 을 더 냈다고 "수정이 해롭다"로 결론 내렸다면 틀렸다.

![w:1150](./figures/fig-27.png)

| 실행 | 503 | p95 중앙값 | GW OOM |
|---|---|---|---|
| 기준 (768Mi · 힙 75%) | 37.28% | 2,630.6 ms | 1 |
| v1 (1Gi · 힙 75% 그대로) | 24.18% | 5,863.3 ms | 2 |
| **v2 (1Gi · 힙 564Mi 적용)** | **7.04%** | **1,097.1 ms** | **0** |

<small>**Figure 12 / Table 3** — v2 에서 `MaxHeapSize = 591396864` 를 같은 컨테이너에서 확인. 출처: TS-124 후속 표, TS-126, sre/reports/01-read-spike-after-ts124/. 나머지 6개 서비스도 같은 구조였고 0.2.7 에서 **7개 서비스 모두 Dockerfile 템플릿에서 근본 수정**했다(dev 에서 매니페스트 힙 플래그 적용 확인).</small>

---

# 부록 B. 추정이 엇갈려 dev A/B 로 측정하기로 했다

> backend · observability · infra 의 1라운드 안은 전부 추정이었다(에이전트 비중 "약 1 ms" 대 "0.4 ms 미만"). 반론 뒤 각자 물러서 dev A/B 로 CPU/요청을 분해하기로 합의했다.

![h:400](./figures/s-ts129-debate.png)

<small>**Figure 13a** — 토론 흐름. 서브에이전트끼리는 직접 호출할 수 없어 작업을 총괄한 AI 세션이 안을 전달했다. gateway CFS 스로틀링 원인설은 실측 0~9% 로 철회, infra 최소 6+6 은 노드 메모리 부족으로 4+4 로 축소. 출처: docs/reports/debates/ts129-{evidence,round1,round2-decision}.md.</small>

---

# 부록 — 기반 기술과 아이콘 출처

> 아이콘은 각 프로젝트 공식 배포처의 원본이며 출처·라이선스는 `docs/assets/icons/SOURCES.md` 에 기록했다. 공식 자산이 없거나 상표 정책이 막는 것은 텍스트로 표기했다.

![h:44 icon](../docs/assets/icons/kubernetes.png) Kubernetes ![h:44 icon](../docs/assets/icons/cilium.png) Cilium ![h:44 icon](../docs/assets/icons/helm.png) Helm ![h:44 icon](../docs/assets/icons/ansible.png) Ansible ![h:44 icon](../docs/assets/icons/terraform.png) Terraform

![h:44 icon](../docs/assets/icons/postgresql.png) PostgreSQL ![h:44 icon](../docs/assets/icons/cloudnativepg.png) CloudNativePG ![h:44 icon](../docs/assets/icons/redis.png) Redis ![h:44 icon](../docs/assets/icons/apache-kafka.png) Kafka ![h:44 icon](../docs/assets/icons/strimzi.png) Strimzi

![h:44 icon](../docs/assets/icons/prometheus.png) Prometheus ![h:44 icon](../docs/assets/icons/grafana.png) Grafana ![h:44 icon](../docs/assets/icons/grafana-loki.png) Loki ![h:44 icon](../docs/assets/icons/grafana-tempo.png) Tempo ![h:44 icon](../docs/assets/icons/opentelemetry.png) OpenTelemetry ![h:44 icon](../docs/assets/icons/scouter.png) Scouter

![h:44 icon](../docs/assets/icons/trivy.png) Trivy ![h:44 icon](../docs/assets/icons/open-policy-agent.png) Gatekeeper(OPA) ![h:44 icon](../docs/assets/icons/vault.png) Vault ![h:44 icon](../docs/assets/icons/argo.png) ArgoCD ![h:44 icon](../docs/assets/icons/grafana-k6.png) k6 ![h:44 icon](../docs/assets/icons/chaos-mesh.png) Chaos Mesh

<small>Java 21 · Spring Boot 4.0.10 / Framework 7.0.11 · SeaweedFS · Hubble · Alloy 는 텍스트 표기. 모든 로고는 각 소유자의 상표이며 후원·인증·제휴를 뜻하지 않는다. Redis is a registered trademark of Redis Ltd.</small>
