---
marp: true
theme: default
paginate: true
size: 16:9
footer: "선착순 티켓팅 플랫폼 · SRE 포트폴리오 · 기준 2026-12-23 (주문 0.2.13, prod)"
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

> 돈·재고 정합성(초과판매 0 · 중복결제 0 · 원장 0.00)은 통과했고, 처리량·p95 목표는 미달이다. Gate 5 는 독립 검증 4회 모두 FAIL 이며 목표를 낮추지 않았다. 작업자 실수까지 기록했다.

![h:46 icon](../../docs/assets/icons/grafana-k6.png)![h:46 icon](../../docs/assets/icons/chaos-mesh.png)![h:46 icon](../../docs/assets/icons/kubernetes.png)![h:46 icon](../../docs/assets/icons/postgresql.png)![h:46 icon](../../docs/assets/icons/redis.png)![h:46 icon](../../docs/assets/icons/apache-kafka.png)![h:46 icon](../../docs/assets/icons/argo.png)![h:46 icon](../../docs/assets/icons/grafana.png)

<small>기준일 2026-12-23 · 주문 0.2.13(측정 버전은 슬라이드마다 표기). 수치는 `PROGRESS.md`·`sre/reports/`·`docs/troubleshooting/README.md` 의 실행 출력만 인용. 아이콘 출처: docs/assets/icons/SOURCES.md.</small>

---

# 1. 이 프로젝트는 무엇인가 — 선착순 트래픽을 받는 7개 서비스

> 선착순 티켓팅·주문·결제·정산 플랫폼(서비스 7개)을 맥북 한 대의 Tart VM 9대 위, 직접 만든 Kubernetes 3개에 올렸다. 목표는 관측·DevOps/DevSecOps·SRE·미들웨어 4개 직무를 실측 데이터로 증명하는 것이다.

![h:320](../figures/s-arch.png)

- 부하 생성기와 서버가 같은 호스트를 나눠 쓴다 → 서버 한계와 생성기 한계를 완전히 분리하지 못한다(TS-104)
- 현재 상태(2026-12-23): 주문 0.2.15 · 재고 0.2.14 · 게이트웨이 0.2.13 · 나머지 0.2.11 · Gate 0~4 PASS · **Gate 5 FAIL**(4회, 목표를 낮추지 않음) · Gate 6 조건부 PASS. Gate = 단계별 완료 검사

<small>**Figure 1** — 3개 클러스터. 노드 합계 36 vCPU / 71GB. 출처: CONTRACTS.md §3~4, PROGRESS.md §2.</small>

---

# 2. 내 역할 한 장 — 부하·카오스·정합성·런북, 그리고 Gate 5 FAIL

> k6 분산 생성기, Chaos Mesh 2.8.9 실험 6종, 정합성 불변식 검증, 런북 4종을 만들었다. 결과는 "정합성 PASS, DB 복구 일부 초과, 처리량 FAIL"이다. 구현·측정·재검증에 AI 코딩 에이전트를 썼고, 목표·설계 결정·승인은 내가 했다.

| 영역 | 내가 한 일 | 실측 |
|---|---|---|
| 정합성 | 부하·장애 중 불변식 SQL 검증 | 초과판매 **214 → 0**, 중복결제 **0**, 원장 차이 **0.00** |
| 복구 | Chaos Mesh E1~E6, PDB, 소크 | DB 종료 시 쓰기 중단 **27.0~33.1 s**, 카나리 롤백 **6.4~9.6 s**, 배포 중 503 dev **28/290 → 0/820**, prod **0/1,831** |
| 읽기 | 분산 생성기, 게이트웨이·catalog 병목 추적 | 2,000 RPS 503 **37.28% → 0**, p95 2,630.6 → **47~189 ms**(캐시 끔, 미달) |
| 쓰기 | 병목 추적(풀·잠금·차단기) | 12 → **192.7 / 238.8 TPS**(목표 500~1,000, FAIL) |
| 운영 | 런북 4종 + 템플릿 | 독립 검증 4회 모두 FAIL — 기준을 낮추지 않음 |

<small>**Table 1** — 출처: PROGRESS.md §1·§3-7·§3-8-3, sre/README.md, sre/runbooks/. Nginx 캐시를 켜면 5,000 RPS 까지 503 0건이지만 서비스 성능이 아니어서 판정에 쓰지 않았다.</small>

---

# 3. 실험 지도 — 복구 실험은 대부분 PASS, 한계 재현도 기록했다

> 장애 6종 + PDB + 소크. 같은 장애를 버전마다 다시 돌려 "고쳤는지"를 확인했다.

| 실험 | 버전 | 실측 | 판정 |
|---|---|---|---|
| E1 WAS kill | 0.2.0 | Ready 5.59 s(유휴) / 8.18 s(부하), 고아 주문 1건 | PASS |
| E2 카나리 지연 주입 | 0.2.5 | 롤백 8.4~14.3 s (n=5) | PASS (조건부) |
| E3 PG primary kill | 0.1.x → 0.2.7 | 23.3 / 24.5 / 24.0 s → 27.4 / 27.0 / 29.8 s | PASS |
| E4 Redis master 45초 중단 | 0.2.5 | PAID 600/600 ×2 · 초과판매 0 · 승격 2.1~2.2 s | PASS |
| E5 Kafka broker kill | 0.2.2 | 4,800 발행 = 4,800 소비 · ISR 복구 17.83 s · outbox 550 → 0 (71 s) | PASS |
| E6 Redis 네트워크 고립 | 0.2.0 | 승격 7.59 s · Redis 보존식 +59 | 한계 재현 |
| PDB · 소크 | 0.2.2 | 축출 201 → 66 ms 뒤 429 거절 · 30분 50 RPS 재시작 0 | PASS (30분) |

<small>**Table 2** — 출처: PROGRESS.md §3-7, sre/reports/. 표본은 실험당 1~5회. E4 는 승격을 일으키려고 pod-failure 로 주입했다(pod-kill 아님, TS-057).</small>

---

# 4. 정합성 — Redis 를 죽였을 때 초과판매 214, 수정 후 0

> 0.1.x 에서 Redis master 장애(pod-failure 45 s) 중 재고 600 에 PAID **814** → 초과판매 **214**. 앱 0.2.5 에서 같은 조건 PAID 600/600 ×2 · 초과판매 **0**.

- 0.2.6 분산 부하 20,000건: 초과판매 0 · 중복결제 0 · 원장 차이 **0.00**. 맥 절전 후 정합성도 0(`post-sleep-integrity-20261205`)
- **무엇이 고쳤나**: PostgreSQL 에 총좌석 상한을 둔 0.2.0 에서 이미 0 이 됐다(TS-062). 이후 수정은 Redis 재고 숫자의 어긋남과 옛 master 의 유실 창을 줄였다. 214건의 정확한 경로는 미확정
- 네트워크 고립 시험(0.2.6): Redis 재고 숫자가 12 어긋났다가 예약 만료 뒤 **0**. 직후 값은 FAIL 판정 그대로 둠
- 한계: 214 는 0.1.x 이력(검증 대상 코드가 달라짐)

<small>**Figure 2** — 초과판매 변화. 데이터: sre/reports/e4-redis-kill/d-podfailure-600-oversell/verify.txt, e4-redis-kill-v5·v6/. 출처: PROGRESS.md §3-7·§3-8, TS-054·101.</small>

![bg right:42% fit](../figures/chart-oversell.png)

---

# 5. PG primary 를 죽이면 쓰기는 27~33초 뒤 돌아온다 (0.1.x 는 23~25 s)

> 목표 30 s 대비 쓰기 중단 0.2.7 **27.4 / 27.0 / 29.8 s**, 0.1.x **23.3 / 24.5 / 24.0 s**. 0.2.7 이 평균 약 4.1 s 길고(23.9 → 28.1 s) **이유는 조사하지 않았다**. 최신 0.2.13 은 33.1 / 27.7 / 27.0 s 로 1회가 목표를 넘었다. 커밋된 201 응답 148건 유실 0(0.1.x).

![h:300](./figures/r-chart-e3-versions.png)

- 한계: 컨트롤 플레인 생존 조건(CP 장애는 미실행, known-limitations 9), 첫 성공 응답까지 잰 값(TS-144), 회차당 1회
- 런북의 쓰기 재시도 시간은 0.1.x 기준 25 s 였다. 최신 최대 33.1 s 를 덮도록 **40 s 이상**으로 고쳤다

<small>**Figure 3** — 값은 sre/reports/e3-cnpg-kill/ (0.1.x), e3-cnpg-kill-0.2.7/, e3-cnpg-kill-0.2.13/. 0.2.7 조회 중단은 없었다.</small>

---

# 6. 카나리 자동 롤백 — 느려진 버전을 8.4~14.3초 만에 되돌렸다

> 지연 300·450·700 ms 를 넣은 새 버전을 5번 모두 목표 60 s 안에 중단했다. 첫 측정(96.6 / 110.0 s)은 파드 기동 약 51 s 를 포함해 직접 비교하지 않는다.

- 바꾼 것(TS-073): 분석 주기 10 → 5 s, 8요청 동시, curl 타임아웃 3 → 2 s, 주입 시점을 카나리 Ready 뒤로. 임계(p95 ≤ 1.0 s · 오류율 ≤ 10%)는 그대로
- TS-105: 700 ms 주입은 readiness(3 s)가 먼저 카나리를 막아 분석이 해제 후 정상 파드를 보고 **승격**(274.4 s)했다
- **한정**: 카나리 Ready 이후 주입만. Ready 이전 경로(progressDeadline 180 s)는 미시험

<small>**Figure 4** — 지연 주입 후 abort 까지(0.2.5, n=5). 데이터: sre/reports/e2-canary-delay-v2/. 정상 배포 3회 오탐 0.</small>

![bg right:46% fit](../figures/chart-rollback.png)

---

# 7. 읽기 1단계 — 먼저 막힌 곳은 게이트웨이였다 (TS-124 · 126)

> 2,000 RPS 503 **37.28% → 7.04%**, p95 중앙값 2,630.6 → 1,097.1 ms, 게이트웨이 OOMKilled 0. 중간 값 v1 은 "수정이 적용되지 않은" 측정이었다.

![h:300](../figures/chart-ts124-before-after.png)

- 게이트웨이가 CPU·메모리 한도(768Mi)에 붙고 동시 처리 한도(bulkhead)를 다 썼다. 고친 뒤 병목은 catalog(파드 8개 상한, CPU 166%/70%)로 옮겨 갔다
- v1(1Gi · 힙 설정 55%)이 OOM 을 더 낸 것은 이미지 `JDK_JAVA_OPTIONS`(75%)가 우선해서였다(TS-126). "수정이 해롭다"고 결론 냈다면 틀렸다

<small>**Figure 5** — VU 상한이 다르다(기준 20/150, v1·v2 200/2,000, TS-130). 뒤쪽이 더 가혹한 조건이다. 조건마다 1회. 출처: sre/reports/01-read-spike-after-ts124/. 이 단계에서도 목표 p95 < 50 ms 미달.</small>

---

# 8. 읽기 2단계 — L1 캐시는 prod 에서 효과가 없었다 (TS-129)

> 로컬(응답 15,467 B)에서는 히트당 CPU 0.30 → 0.12 ms 였지만 prod 목록 응답은 **376 B** 라 요청당 CPU 가 줄지 않았다. 응답 크기를 먼저 확인하지 않은 내 실수다.

![h:310](../figures/s-ts129-debate.png)

- 다음 수를 정하려고 분야별 AI 에이전트 셋(백엔드·관측·인프라)에게 안을 내고 서로 반박하게 했다. 추정이 엇갈려 "dev 에서 재자"로 정리했다
- 철회된 주장: gateway CFS 스로틀링 원인설(실측 0~9%)

<small>**Figure 6** — 토론 흐름. 출처: docs/reports/debates/ts129-{evidence,round1,round2-decision}.md, TS-128·129. 교훈: 측정 전 `curl -w %{size_download}` 한 번.</small>

---

# 9. 읽기 3단계 — dev A/B 로 요청당 CPU 를 분해했다

> 에이전트 둘을 끄면 catalog −40.5% · gateway −25.7%. CPU 가 15% 이상 줄 때만 채택하기로 했고, 이를 넘은 Scouter 제거는 catalog 뿐이다. 그 외 변형(샘플러 5% · nginx 로그 · 히스토그램)은 잡음 수준이다.

![h:215](./figures/r-chart-dev-ab.png)

- prod 적용: gateway·catalog OTel 만, HPA min 4+4, catalog requests 500m·목표 50%, 게이트웨이 연결 수명 60s(12-22 부터 10s)
- **한계**: prod 개선은 묶음 적용이라 교란됨, 변형 1회씩, gateway 의 Scouter 제외 근거는 약함. dev 의 비중을 prod 로 환산하지 않는다

<small>**Figure 7** — dev 파드 1개, 평탄 504 rps. 출처: sre/reports/ts129-dev-ab-20261206/, docs/reports/debates/ts129-round2-decision.md.</small>

---

# 10. 읽기·HPA 개선(12-06) — 503 은 0 까지, p95 90 ms 는 목표 미달

> 처음과 같은 옵션으로 다시 잰 2,000 RPS 는 **503 0 / 321,761, dropped 4, p95 중앙값 90.2 ms**. 3,500 RPS 첫 유효 측정은 503 7.71%·p95 1,048 ms(1회). 단계 증가 부하에서는 503 20.80% → 3.36%.

![h:250](../figures/chart-ts129-503.png)

| 단계 증가 부하 (400→3,200 RPS) | 12-05 | 12-06 |
|---|---|---|
| 요청 / 503 | 1,123,995 / 233,827 (20.80%) | 1,125,640 / 37,838 (**3.36%**) |
| 확장 | gateway 3→6 · queue 3→6 · catalog 3→8 | gateway 4→8 · queue 3→4 · catalog 4 유지 |

<small>**Figure 8 / Table 3** — 조건마다 1회. 같은 설정의 13.84% 와 3.56% 는 파드 나이(약 3분 대 약 1시간)만 다르다(잡음). 첫 값과 마지막 값만 같은 옵션(VU 20/150)이고 가운데 세 값은 200/2,000 이다(TS-130). 출처: sre/reports/01-read-spike-ts129/, 01-read-spike-0.2.7/, 03-hpa-ts129/.</small>

---

# 11. 쓰기 경로 — 차단기 등을 고쳐 139 → 193 / 239 TPS, 목표는 미달 (TS-135)

> 게이트웨이 차단기가 **느리지만 성공한 주문**을 장애로 세어 10초씩 모든 주문을 막았다. 기준을 주문만 10초로 바꾸고 관련 설정을 함께 고치자 503 이 27.51% → **0.98 / 0.92%** 가 됐다.

![h:280](./figures/r-chart-write-tps.png)

- 병목을 두 번 잘못 짚었다. 이전의 "DB 커밋이 병목"(TS-125)도 정정했다
- HPA 가 8개를 요청해도 쿼터에 막혀 3개에 머물던 것도 풀었다(TS-136)
- 다음 병목은 맥 CPU 다(TS-140). 동기복제(RPO 0)는 유지했다

<small>**Figure 9** — 버전·생성기 조건이 달라 직접 비교는 거칠다. 0.2.9 는 워밍업 없이 1회, 0.2.13 은 워밍업 뒤 2회이며 여러 설정을 함께 바꿨다. 출처: TS-135·136, sre/reports/02-write-0.2.13/.</small>

---

# 12. Gate 5 판정표 — 통과한 것과 못 한 것, 그리고 원인 분류

> 12-23 독립 검증 판정: **FAIL**. 정합성은 통과, 쓰기·읽기·확장 입증은 미달. 판정 뒤에 다시 잰 롤백은 충족, DB 복구는 3회 중 1회 초과다.

| 항목 | 목표 | 실측 | 판정 | 원인 분류 |
|---|---|---|---|---|
| 초과판매 · 중복결제 · 원장 | 0 · 0 · 0 | 0 · 0 · 0.00 | PASS | — |
| PG MTTR / 카나리 | < 30 s / < 60 s | 27.0~33.1 s / 6.4~9.6 s | PG 3회 중 1회 초과 / 카나리 PASS | 연결 끊김 뒤 첫 주문이 8.6 s 걸린 원인 조사 |
| 쓰기 처리량 | 500~1,000 TPS | 192.7 / 238.8 TPS | FAIL | 코드·구성(차단기는 고침, 다음 병목은 맥 CPU, TS-140) |
| 읽기 2,000 RPS p95 (캐시 끔) | < 50 ms | 47~189 ms | FAIL | 코드·구성(요청당 CPU) · 환경(생성기 동거) |
| 읽기 3,500 · 5,000 (캐시 끔) | < 50 ms | 503 13.78% / 미측정 | FAIL | 코드·구성 · 환경 |
| HPA 연쇄 | 입증 | 7개 중 4개만 확장(주문·재고 6→8, 게이트웨이 4→5, 알림 2→4) | FAIL | 카탈로그·대기열에 부하가 적게 도달 |

<small>**Table 4** — 현재 버전 측정(12-23). 복구·롤백 재측정은 아직 독립 검증을 받지 않았다. 쓰기 500 TPS 는 이 맥에서 나오기 어렵다고 본다(추정, TS-140). 출처: PROGRESS.md §3-8-6.</small>

---

# 13. 배포할 때마다 조회가 실패하던 것을 없앴다 (TS-134)

> 배포하면서 1초마다 조회해 보니 prod 에서 120건 중 5건이 503 이었다. dev 에서 재현해 원인을 좁히고 설정 두 개로 없앴다.

| dev 에서 카탈로그를 2회 재시작하며 조회 | 503 / 전체 |
|---|---|
| 수정 전 | **28 / 290** |
| 파드 종료를 10초 늦춤 | 13 / 534 |
| 종료 15초 지연 + 게이트웨이 연결 수명 10초 | **0 / 813** |
| 7개 서비스에 적용하고 게이트웨이까지 함께 재시작 | **0 / 820** |

- 원인(추정): 게이트웨이가 이미 종료된 파드로 이어진 연결을 계속 썼다. 종료만 늦춰서는 부족했고, 연결 수명을 그보다 짧게 해야 했다
- prod: 적용 뒤 카탈로그·게이트웨이를 전부 재시작하며 조회한 **1,831건이 모두 200**. 적용 전 배포에서는 120건 중 5건이 503
- 대가: 연결을 더 자주 새로 맺는다. 이 설정에서 다시 잰 2,000 RPS p95 는 128.0 / 85.9 ms 였다(이전 90.2 ms)

<small>**Table 4a** — 초당 약 15건 조회, 조건마다 1회. 출처: TS-134, docs/evidence/graceful-drain-20261222/. 패킷으로 확인한 것은 아니다.</small>

---

# 14. 트러블슈팅 — SRE 관점에서 가장 가르침이 컸던 5건

> 증상 → 원인 → 수정 → 측정 순서로 남겼다.

| TS | 증상 → 원인 | 수정 · 전→후 |
|---|---|---|
| 054 → 101 | Redis 페일오버 중 PAID 814/600 → Redis 비동기 복제 유실로 추정(정확한 경로 미확정) | PG 총좌석 상한(0.2.0) → 초과판매 214 → 0. 이후 수정은 Redis 숫자 어긋남·유실 창을 줄임 |
| 124·126 | 2,000 RPS 503 37.28% → 게이트웨이 CPU·OOM, 이미지 ENV 가 힙 설정 덮어씀 | limit 1Gi · 힙 564Mi 실적용 → 7.04%, OOM 0 |
| 129 | L1 캐시 무효 → prod 응답 376 B(내 가설 오류) | 토론 → dev A/B → OTel 만·용량 → 503 0 · p95 90.2 ms |
| 107 | 시스템이 빨라져 주입 시점이 부하 종료 뒤로 밀림 → 무효 실행 | 주입 시각을 부하 구간 안으로 옮겨 재실행(E4d `--at 5`) |
| 108 | Sentinel 승격이 같은 조건에서 1.87 s 와 24.15 s | **원인 미규명**, 기록만 |

<small>**Table 5** — 출처: TS-054·101·107·108·124·126·129. 처리량이 바뀌면 시나리오의 시간 상수도 재검증한다.</small>

---

# 15. 작업자 실수와 실제 사고 — TS-127 · TS-130 · 호스트 슬립

> 3,500 RPS 재측정 중 `--mem-limit 448` 로 44파드를 띄워 워커 노드 SystemOOM 13건, prod-w3 일시 NotReady. **이 실행은 무효다**(이후 1회 유효 측정: 503 7.71%).

![h:150](../figures/fig-29.png)

- TS-127: victim 13건 전부 `k6`, 게이트웨이·order-payment 파드 1개씩 재시작, data NS 0. 교훈: NS quota 는 노드 여유가 아니다
- TS-130: 기준 실행의 `--set` 옵션 없이 실행 → 03 1차에서 prod-w2 노드 OOM 9건(무효). 01 재측정들을 "같은 조건"이라 적은 표기도 부정확(VU 상한 200/2,000 대 20/150) → 옵션까지 같게 다시 재서 바로잡음
- 12-04 덮개 슬립: VM 9대 약 15분 정지, 완전 정상화 34분, 데이터 유실 PG·Redis 없음. 수동 조치 필요(시계 교정·분기 레플리카 재클론·Vault unseal)

<small>**Figure 10** — TS-127 의 연쇄. 출처: TS-046·127·130, sre/reports/01-read-spike-after-ts124/run-3500-INVALID-*, sre/reports/03-hpa-ts129/run1-INVALID-default-vus/, sre/runbooks/2026-12-04-host-sleep.md.</small>

---

# 16. 실패한 것, 증명하지 못한 것 — SRE 범위

> 비어 있는 곳을 추정으로 채우지 않았다.

| 구분 | 내용 |
|---|---|
| 유효 측정 없음 | 캐시를 끈 5,000 RPS · 주소가 다양한 실제 조회 · 게이트웨이 단일 파드 처리량 |
| 목표 미달 | 쓰기 192.7 / 238.8 TPS(목표 500~1,000) · 읽기 p95 47~189 ms(캐시 끔) · HPA 연쇄 부분 |
| 근거 한정 | 대부분 조건마다 1회 실행(분산 미상), 생성기·서버 한 호스트, PG MTTR 은 컨트롤 플레인 생존 조건 |
| 미조사 | 0.2.7 이후 쓰기 중단이 0.1.x 보다 평균 약 4 s 긴 이유 · PG 종료 중 조회 503 1건 · Sentinel 승격 24.15 s(TS-108) |
| 알려진 한계 | 결제 전에 끊긴 `IN_PROGRESS` 키는 남음(결제된 것은 12-23 부터 자동 환불) · 입장 토큰 1회용 아님 · 모의 결제기 멱등성은 프로세스 메모리 |

<small>**Table 6** — 출처: PROGRESS.md §3-8-3·§3-8-4, docs/known-limitations.md. 알림은 호스트 슬립 사고 일부만 감지(TS-052).</small>

---

# 17. 다음에 할 일

> 내가 정한 원칙은 "측정 후 개발"이다. 원래 목표를 유지한 채 남은 병목을 먼저 측정한다.

- **읽기**: 캐시를 끈 3,500 RPS 에서 503 13.78% — 요청당 CPU 부터 줄인다
- **측정 조건**: 실행 전 `loadgen.sh plan` 의 `공통:` 줄을 기준 실행 `manifest.json` 과 대조(TS-130)
- **쓰기(TS-140)**: 맥 CPU 가 병목으로 확인됐다. 주문당 CPU 를 줄이거나 서버를 늘린다. 동기복제는 유지
- HPA 연쇄(쓰기 계층) 입증, 주문 1,000건 trace 재검증
- 0.1.x 보다 쓰기 중단이 평균 약 4 s 늘어난 원인 조사

<small>**Table 7** — 출처: PROGRESS.md §3-8-6, TS-130·135.</small>

---

# 18. 어떻게 검증했나 — 구현자와 검증자를 분리했다

> 구현·측정·재검증에 AI 코딩 에이전트를 썼고, 목표·설계 결정·승인은 내가 했다. 완료 여부는 수정 권한이 없는 별도 검증 에이전트의 재실행으로만 Gate 를 판정했다. Gate 5 는 4번 모두 FAIL 이었고 기준을 낮추지 않았다.

| 증거 | 위치 |
|---|---|
| 실험 원본(`raw/`, summary, verify.txt) | sre/reports/ (실험별 디렉터리, 무효 실행은 `INVALID` 로 보존) |
| 런북 | sre/runbooks/ (4종 + 템플릿) |
| 토론 · 경위 | docs/reports/debates/ts129-*.md, docs/reports/worklog-*.md |

<small>**Figure 11** — Gate 루프. 출처: PROGRESS.md §1·§3-8-3, CLAUDE.md §4. 이 덱은 LibreOffice 로 전 쪽을 확인했다(Google Slides·PowerPoint·Keynote 미확인).</small>

![bg right:42% fit](../figures/fig-26.png)
