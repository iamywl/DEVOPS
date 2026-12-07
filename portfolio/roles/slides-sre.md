---
marp: true
theme: default
paginate: true
size: 16:9
footer: "선착순 티켓팅 플랫폼 · SRE 포트폴리오 · 기준 2026-12-06 (앱 0.2.7, prod)"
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
## SRE 포트폴리오 — 부하와 장애를 일부러 일으켜 정합성·복구·한계를 쟀다

> 돈·재고 정합성(초과판매 0 · 중복결제 0 · 원장 0.00)은 통과했고, 처리량·p95 목표는 미달이다. Gate 5 는 독립 검증 3회 모두 FAIL 이며 목표를 낮추지 않았다. 작업자 실수까지 기록했다.

![h:46 icon](../../docs/assets/icons/grafana-k6.png)![h:46 icon](../../docs/assets/icons/chaos-mesh.png)![h:46 icon](../../docs/assets/icons/kubernetes.png)![h:46 icon](../../docs/assets/icons/postgresql.png)![h:46 icon](../../docs/assets/icons/redis.png)![h:46 icon](../../docs/assets/icons/apache-kafka.png)![h:46 icon](../../docs/assets/icons/argo.png)![h:46 icon](../../docs/assets/icons/grafana.png)

<small>기준일 2026-12-06 · 앱 0.2.7. 수치는 `PROGRESS.md`·`sre/reports/`·`docs/troubleshooting/README.md` 의 실행 출력만 인용. 아이콘 출처: docs/assets/icons/SOURCES.md.</small>

---

# 1. 이 프로젝트는 무엇인가 — 선착순 트래픽을 받는 7개 서비스

> 선착순 티켓팅·주문·결제·정산 플랫폼(서비스 7개)을 맥북 한 대의 Tart VM 9대 위, 직접 만든 Kubernetes 3개에 올렸다. 목표는 관측·DevOps/DevSecOps·SRE·미들웨어 4개 직무를 실측 데이터로 증명하는 것이다.

![h:320](../figures/fig-02.png)

- 부하 생성기와 서버가 같은 호스트를 나눠 쓴다 → 서버 한계와 생성기 한계를 완전히 분리하지 못한다(TS-104)
- 현재 상태: 앱 0.2.7 · Gate 0~4 PASS · **Gate 5 FAIL**(3회, 원래 목표 유지) · Gate 6 ALL PASS(조건부) · PR #1 병합(merge commit 67e1cd9)

<small>**Figure 1** — 3개 클러스터. 노드 합계 36 vCPU / 71GB. 출처: CONTRACTS.md §3~4, PROGRESS.md §2.</small>

---

# 2. 내 역할 한 장 — 부하·카오스·정합성·런북, 그리고 Gate 5 FAIL

> k6 분산 생성기, Chaos Mesh 2.8.9 실험 6종, 정합성 불변식 검증, 런북 4종을 만들었다. 결과는 "정합성·복구 PASS, 처리량 FAIL"이다.

| 영역 | 내가 한 일 | 실측 |
|---|---|---|
| 정합성 | 부하·장애 중 불변식 SQL 검증 | 초과판매 **214 → 0**, 중복결제 **0**, 원장 차이 **0.00** |
| 복구 | Chaos Mesh E1~E6, PDB, 소크 | PG kill **24.3~27.3 s**(0.2.7), WAS kill 5.6~8.2 s, 카나리 롤백 **8.4~14.3 s** |
| 읽기 | 분산 생성기, 게이트웨이·catalog 병목 추적 | 2,000 RPS 503 **37.28% → 0**, p95 2,630.6 → **90.2 ms**(목표 < 50 ms 미달) |
| 쓰기 | 병목 추적(풀·잠금·커밋) | **49~87 TPS**(목표 500~1,000, FAIL) |
| 운영 | 런북 4종 + 템플릿, 서브에이전트 토론 | 토론 1회(TS-129), 독립 검증 3회 모두 FAIL |

<small>**Table 1** — 출처: PROGRESS.md §1·§3-7·§3-8-3, sre/README.md, sre/runbooks/. 3,500 RPS 는 1회 유효(503 7.71%), 5,000 RPS 는 미측정.</small>

---

# 3. 실험 지도 — 복구 실험은 대부분 PASS, 한계 재현도 기록했다

> 장애 6종 + PDB + 소크. 같은 장애를 버전마다 다시 돌려 "고쳤는지"를 확인했다.

| 실험 | 버전 | 실측 | 판정 |
|---|---|---|---|
| E1 WAS kill | 0.2.0 | Ready 5.59 s(유휴) / 8.18 s(부하), 고아 주문 1건 | PASS |
| E2 카나리 지연 주입 | 0.2.5 | 롤백 8.4~14.3 s (n=5) | PASS (조건부) |
| E3 PG primary kill | 0.1.x → 0.2.7 | 20.31 / 23.18 / 20.27 s → 24.36 / 24.28 / 27.29 s | PASS |
| E4d Redis 장애 45 s | 0.2.5 | PAID 600/600 ×2 · 초과판매 0 · 승격 2.1~2.2 s | PASS |
| E5 Kafka broker kill | 0.2.2 | 4,800 발행 = 4,800 소비 · ISR 복구 17.83 s · outbox 550 → 0 (71 s) | PASS |
| E6 Redis 네트워크 고립 | 0.2.0 | 승격 7.59 s · Redis 보존식 +59 | 한계 재현 |
| PDB · 소크 | 0.2.2 | 축출 201 → 66 ms 뒤 429 거절 · 30분 50 RPS 재시작 0 | PASS (30분) |

<small>**Table 2** — 출처: PROGRESS.md §3-7, sre/reports/. 표본은 실험당 1~5회. E4 는 승격을 일으키려고 pod-failure 로 주입했다(pod-kill 아님, TS-057).</small>

---

# 4. 정합성 — Redis 를 죽였을 때 초과판매 214, 수정 후 0

> 0.1.x 에서 Redis master 장애(pod-failure 45 s) 중 재고 600 에 PAID **814** → 초과판매 **214**. 앱 0.2.5 에서 같은 조건 PAID 600/600 ×2 · 초과판매 **0**.

- 0.2.6 분산 부하 20,000건: 초과판매 0 · 중복결제 0 · 원장 차이 **0.00**. 맥 절전 후 정합성도 0(`post-sleep-integrity-20261205`)
- E4d v6 partition1: Redis 보존식 직후 +12 → hold 만료 후 **0**(clamp ignored=12). 직후 값은 FAIL 판정 그대로 둠
- 0.2.4 run1 은 hold 만료 뒤 −11 이 나와 "항상 0"이라 쓰지 않았다(원인: watchdog `live` 이중 계산, TS-101 후속 4)
- 한계: 214 는 0.1.x 이력(검증 대상 코드가 달라짐)

<small>**Figure 2** — 초과판매 변화. 데이터: sre/reports/e4-redis-kill/d-podfailure-600-oversell/verify.txt, e4-redis-kill-v5·v6/. 출처: PROGRESS.md §3-7·§3-8, TS-054·101.</small>

![bg right:42% fit](../figures/chart-oversell.png)

---

# 5. PG primary 를 죽이면 쓰기는 24~27초 뒤 돌아온다 (0.1.x 는 20~23 s)

> 목표 30 s 대비 쓰기 중단 0.2.7 **24.36 / 24.28 / 27.29 s**, 0.1.x **20.31 / 23.18 / 20.27 s**. 0.2.7 이 3~4 s 길고 **이유는 조사하지 않았다**. 커밋된 201 응답 148건 유실 0(0.1.x).

![h:300](./figures/r-chart-e3-versions.png)

- 한계: 컨트롤 플레인 생존 조건(CP 장애는 미실행, known-limitations 9), 프로브 해상도 1 s, 회차당 1회
- 런북 `sre/runbooks/cnpg-primary-failover.md` 에 타임라인·재발 방지(쓰기 재시도 윈도우 ≥ 25 s)를 남겼다

<small>**Figure 3** — 값은 sre/reports/e3-cnpg-kill/ (0.1.x), e3-cnpg-kill-0.2.7/ (0.2.7). 0.2.7 조회 중단은 없었다.</small>

---

# 6. 카나리 자동 롤백 — 지연 주입 8.4~14.3 s (분석 주기를 바꿔서)

> 목표 60 s 안에서 0.2.5 재측정 **8.4~14.3 s**(300·450·700 ms, n=5). 최초 측정은 96.6 / 110.0 s 였고 700 ms 는 롤백이 안 됐다. 판정식은 그대로, 분석 주기만 바꿨다(TS-073).

- 원인: 분석 interval 10 s + 순차 측정 → interval 5 s · 8요청 동시. 임계(p95 ≤ 1.0 s · 오류율 ≤ 10% · failureLimit 0)는 불변
- TS-105: 700 ms 주입은 readiness(3 s)가 먼저 카나리를 막아 분석이 해제 후 정상 파드를 보고 **승격**(274.4 s)했다
- **한정**: 카나리 Ready 이후 주입만. Ready 이전 경로(progressDeadline 180 s)는 미시험

<small>**Figure 4** — 롤백 6회(0.1.x, 20~22 s). 0.2.5 재측정: sre/reports/e2-canary-delay-v2/. 정상 배포 3회 오탐 0.</small>

![bg right:46% fit](../figures/chart-rollback.png)

---

# 7. 읽기 1단계 — 병목은 백엔드가 아니라 edge-gateway 였다 (TS-124 · 126)

> 2,000 RPS 503 **37.28% → 7.04%**, dropped 0, p95 중앙값 2,630.6 → 1,097.1 ms, 게이트웨이 OOMKilled 0. 중간 값 v1 은 "수정이 적용되지 않은" 측정이었다.

![h:300](../figures/chart-ts124-before-after.png)

- 백엔드 catalog 서버측 p95 는 88~132 ms 로 멀쩡했다. 게이트웨이가 CPU limit·메모리 limit(768Mi)에 붙고 bulkhead 가 소진
- v1(1Gi · 힙 설정 55%)이 OOM 을 더 낸 것은 이미지 `JDK_JAVA_OPTIONS`(75%)가 우선해서였다(TS-126). "수정이 해롭다"고 결론 냈다면 틀렸다

<small>**Figure 5** — 조건: 분산 25파드, 429 0, 조건마다 1회. 출처: sre/reports/01-read-spike-after-ts124/. 이 단계에서도 목표 p95 < 50 ms 미달.</small>

---

# 8. 읽기 2단계 — L1 캐시는 prod 에서 안 먹혔다: 내 가설 오류 (TS-129)

> 로컬(응답 15,467 B)에서는 히트당 CPU 0.30 → 0.12 ms 였지만 prod 목록 응답은 **376 B** 라 효과가 없었다. 503 7.04% → **13.84%**. 응답 크기를 확인하지 않은 작업자 실수다.

![h:310](../figures/s-ts129-debate.png)

- 막혀서 backend·observability·infra 서브에이전트 2라운드 토론을 열었고 "추정 말고 dev 에서 재자"로 합의. 서브에이전트끼리 직접 호출이 안 돼 메인 세션이 안을 전달했다
- 철회된 주장: gateway CFS 스로틀링 원인설(실측 0~9%)

<small>**Figure 6** — 토론 흐름. 출처: docs/reports/debates/ts129-{evidence,round1,round2-decision}.md, TS-128·129. 교훈: 측정 전 `curl -w %{size_download}` 한 번.</small>

---

# 9. 읽기 3단계 — dev A/B 로 요청당 CPU 를 분해했다

> 에이전트 둘을 끄면 catalog −40.5% · gateway −25.7%. 15% 규칙을 통과한 Scouter 제거 근거는 catalog 뿐이다. 그 외 변형(샘플러 5% · nginx 로그 · 히스토그램)은 잡음 수준이다.

![h:215](./figures/r-chart-dev-ab.png)

- prod 적용: gateway·catalog OTel 만, HPA min 4+4, catalog requests 500m·목표 50%, SCG 풀 max-life-time 60s
- **한계**: prod 개선은 묶음 적용이라 교란됨, 변형 1회씩, gateway 의 Scouter 제외 근거는 약함(검증자 지적)

<small>**Figure 7** — dev 파드 1개, 평탄 504 rps. 출처: sre/reports/ts129-dev-ab-20261206/, docs/reports/debates/ts129-round2-decision.md.</small>

---

# 10. 읽기·HPA 결과 — 503 은 0 까지, p95 90 ms 는 목표 미달

> 같은 옵션에서 2,000 RPS **503 0 / 321,761, dropped 4, p95 중앙값 90.2 ms**. 3,500 RPS 첫 유효 측정은 503 7.71%·p95 1,048 ms(1회). HPA 03 은 503 20.80% → 3.36%.

![h:250](../figures/chart-ts129-503.png)

| HPA 03 (400→3,200 RPS) | 12-05 | 12-06 |
|---|---|---|
| 요청 / 503 | 1,123,995 / 233,827 (20.80%) | 1,125,640 / 37,838 (**3.36%**) |
| 확장 | gateway 3→6 · queue 3→6 · catalog 3→8 | gateway 4→8 · queue 3→4 · catalog 4 유지 |

<small>**Figure 8 / Table 3** — 조건마다 1회. 같은 설정의 13.84% 와 3.56% 는 파드 나이(약 3분 대 약 1시간)만 다르다(잡음). 앞 세 값은 `--set` 없이 실행(TS-130). 출처: sre/reports/01-read-spike-ts129/, 01-read-spike-0.2.7/, 03-hpa-ts129/.</small>

---

# 11. 쓰기 경로 — 병목이 층을 옮겨 갔고 49~87 TPS 에서 멈췄다 (TS-125)

> 풀 6→15 후에도 호스트 k6 는 48.5 → **49.3 TPS**, 분산 20파드·재고 20,000 에서 **87.2 TPS**(전량 PAID, 정합성 PASS). 목표 500~1,000 TPS 미달.

![h:300](./figures/r-chart-write-tps.png)

- PG CPU 는 최대 1,123m / 2 core 로 여유 — 병목은 WAL 쓰기 + 동기복제 ACK(`IPC/SyncRep` 대기 최대 46, `LWLock/WALWrite` 최대 71)
- 동기복제(RPO 0)는 승인된 구성이라 **유지**. 해제 대조 실험은 하지 않았다 → 달성 가능성은 결론내지 않는다

<small>**Figure 9** — 버전·생성기 조건이 달라 직접 비교는 거칠다. 단일 실행. 출처: PROGRESS.md §3-5~§3-8, TS-100·110·125, sre/reports/02-after-pool15/. 이번 세션에 쓰기는 재측정하지 않았다.</small>

---

# 12. Gate 5 판정표 — 통과한 것과 못 한 것, 그리고 원인 분류

> 12-06 오후 `gate-verifier` 재검증 판정: **FAIL**. 정합성·MTTR·카나리는 통과, 쓰기·읽기 p95·확장 입증은 미달.

| 항목 | 목표 | 실측 | 판정 | 원인 분류 |
|---|---|---|---|---|
| 초과판매 · 중복결제 · 원장 | 0 · 0 · 0 | 0 · 0 · 0.00 | PASS | — |
| PG MTTR / 카나리 | < 30 s / < 60 s | 24.3~27.3 s / 8.4~14.3 s | PASS | — |
| 쓰기 처리량 | 500~1,000 TPS | 49.3 / 87.2 TPS | FAIL | 설정 결정(동기복제 유지) · 코드·구성 |
| 읽기 2,000 RPS p95 | < 50 ms | 81~105 ms (d 90.2) | FAIL | 코드·구성(요청당 CPU) · 환경(생성기 동거) |
| 읽기 3,500 · 5,000 | 유효 측정 | 7.71%(1회) / 미측정 | FAIL | 환경 · 작업자 실수(TS-127·130) |
| HPA 연쇄 | 입증 | 부분(쓰기 계층 미확장) | FAIL | 코드·구성 |

<small>**Table 4** — 출처: PROGRESS.md §3-8-3, 01-read-spike-ts129/, 03-hpa-ts129/. 문서-원본 불일치 0건. Gate 4 회귀 없음(주문 trace 60건: CONNECTED 54 · NO_PUBLISH 6 · BROKEN 0). 이 환경에서 목표가 달성 가능한지는 결론내지 않는다.</small>

---

# 13. 트러블슈팅 — SRE 관점에서 가장 가르침이 컸던 5건

> 전부 symptom → cause → fix → 측정으로 남겼다.

| TS | 증상 → 원인 | 수정 · 전→후 |
|---|---|---|
| 054 → 101 | Redis 페일오버 중 PAID 814/600 → 옛 master 에 확정 응답, 비동기 복제 | PG 총좌석을 최종 권위로, SentinelSwitchGuard, min-replicas → 초과판매 214 → 0 |
| 124·126 | 2,000 RPS 503 37.28% → 게이트웨이 CPU·OOM, 이미지 ENV 가 힙 설정 덮어씀 | limit 1Gi · 힙 564Mi 실적용 → 7.04%, OOM 0 |
| 129 | L1 캐시 무효 → prod 응답 376 B(내 가설 오류) | 토론 → dev A/B → OTel 만·용량 → 503 0 · p95 90.2 ms |
| 107 | 시스템이 빨라져 주입 시점이 부하 종료 뒤로 밀림 → 무효 실행 | 주입 시각을 부하 구간 안으로 옮겨 재실행(E4d `--at 5`) |
| 108 | Sentinel 승격이 같은 조건에서 1.87 s 와 24.15 s | **원인 미규명**, 기록만 |

<small>**Table 5** — 출처: TS-054·101·107·108·124·126·129. 처리량이 바뀌면 시나리오의 시간 상수도 재검증한다.</small>

---

# 14. 작업자 실수와 실제 사고 — TS-127 · TS-130 · 호스트 슬립

> 3,500 RPS 재측정 중 `--mem-limit 448` 로 44파드를 띄워 워커 노드 SystemOOM 13건, prod-w3 일시 NotReady. **3,500 RPS 결과는 없다.**

![h:150](../figures/fig-29.png)

- TS-127: victim 13건 전부 `k6`, 게이트웨이·order-payment 파드 1개씩 재시작, data NS 0. 교훈: NS quota 는 노드 여유가 아니다
- TS-130: 기준 실행의 `--set` 옵션 없이 실행 → 03 1차에서 prod-w2 노드 OOM 9건(무효). 01 재측정들을 "같은 조건"이라 적은 표기도 부정확(VU 상한 200/2,000 대 20/150) → 옵션까지 같은 재측정 d 로 바로잡음. 부수: `IN_PROGRESS` 멱등키 6건 잔류
- 12-04 덮개 슬립: VM 9대 약 15분 정지, 완전 정상화 34분, 데이터 유실 PG·Redis 없음. 수동 조치 필요(시계 교정·분기 레플리카 재클론·Vault unseal)

<small>**Figure 10** — TS-127 의 연쇄. 출처: TS-046·127·130, sre/reports/01-read-spike-after-ts124/run-3500-INVALID-*, sre/reports/03-hpa-ts129/run1-INVALID-default-vus/, sre/runbooks/2026-12-04-host-sleep.md.</small>

---

# 15. 실패한 것, 증명하지 못한 것 — SRE 범위

> 비어 있는 곳을 추정으로 채우지 않았다.

| 구분 | 내용 |
|---|---|
| 유효 측정 없음 | 5,000 RPS(미실행) · 3,500 RPS 는 1회(7.71%) · 게이트웨이 단일 파드 처리량 · p95 < 50 ms 달성 여부 |
| 목표 미달 | 쓰기 49~87 TPS(목표 500~1,000) · 읽기 p95 81~105 ms · HPA 연쇄 부분 |
| 근거 한정 | 대부분 조건마다 1회 실행(분산 미상), 생성기·서버 한 호스트, PG MTTR 은 컨트롤 플레인 생존 조건 |
| 미조사 | 0.2.7 PG MTTR 이 3~4 s 긴 이유 · Sentinel 승격 24.15 s(TS-108) |
| 알려진 한계 | 고아 `IN_PROGRESS` 정리 작업 없음(한계 4 실발생) · 입장 토큰 1회용 아님 · 모의 결제기 멱등성은 프로세스 메모리 |

<small>**Table 6** — 출처: PROGRESS.md §3-8-3·§3-8-4, docs/known-limitations.md. 알림은 호스트 슬립 사고 일부만 감지(TS-052).</small>

---

# 16. 다음에 할 일

> 사용자 방침은 "측정 후 개발"이다. 원래 목표를 유지한 채 남은 병목을 먼저 측정한다.

- **읽기 p95 < 50 ms**: 게이트웨이(요청당 CPU 약 3.4 ms, HPA max 8 · 노드 메모리 84%)가 3,500 RPS 의 한계 — 측정 후 결정
- **3,500 반복 · 5,000 RPS**: 실행 전 `loadgen.sh plan` 의 `공통:` 줄을 기준 실행 `manifest.json` 과 대조(TS-130)
- **쓰기(TS-125)**: 동기복제 해제 대조 실험 여부는 사용자 결정 — 현재 구성 유지
- HPA 연쇄(쓰기 계층) 입증, `IN_PROGRESS` 멱등키 정리 작업, 주문 1,000건 trace 재검증
- 0.2.7 PG MTTR 3~4 s 증가의 원인 조사

<small>**Table 7** — 출처: PROGRESS.md §3-8-4, TS-125·130.</small>

---

# 17. 어떻게 검증했나 — 구현자와 검증자를 분리했다

> 구현 측 보고가 아니라 읽기 전용 `gate-verifier` 의 독립 재실행으로만 Gate 를 판정했다. Gate 5 는 3번 모두 FAIL 이었고 기준을 낮추지 않았다.

| 증거 | 위치 |
|---|---|
| 실험 원본(`raw/`, summary, verify.txt) | sre/reports/ (실험별 디렉터리, 무효 실행은 `INVALID` 로 보존) |
| 런북 | sre/runbooks/ (4종 + 템플릿) |
| 토론 · 경위 | docs/reports/debates/ts129-*.md, docs/reports/worklog-*.md |

<small>**Figure 11** — Gate 루프. 출처: PROGRESS.md §1·§3-8-3, CLAUDE.md §4. 이 덱의 PPTX 는 PowerPoint·Keynote 로 열어 보지 못했다(정적 검사 + 배치 시뮬레이션만).</small>

![bg right:42% fit](../figures/fig-26.png)
