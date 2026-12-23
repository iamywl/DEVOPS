---
marp: true
theme: default
paginate: true
size: 16:9
footer: "선착순 티켓팅 플랫폼 · 미들웨어(M/W) 포트폴리오 · 기준 2026-12-23 (주문 0.2.13, prod)"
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
## 미들웨어(M/W) 포트폴리오 — DB · Redis · Kafka · 게이트웨이를 장애 속에서 검증했다

> PostgreSQL 동기복제, Redis Sentinel, Kafka KRaft 위에서 주문 1건이 여러 서비스와 Kafka 를 지나도 장부가 맞게 했다. 장애를 일으켜 보니 초과판매 214건이 나왔고, 고친 뒤 0건이 됐다. 쓰기 처리량은 192.7 / 238.8 TPS 로 목표 500 에 미달이다.

![h:46 icon](../../docs/assets/icons/postgresql.png)![h:46 icon](../../docs/assets/icons/cloudnativepg.png)![h:46 icon](../../docs/assets/icons/redis.png)![h:46 icon](../../docs/assets/icons/apache-kafka.png)![h:46 icon](../../docs/assets/icons/strimzi.png)![h:46 icon](../../docs/assets/icons/nginx.png)![h:46 icon](../../docs/assets/icons/kubernetes.png)![h:46 icon](../../docs/assets/icons/grafana-k6.png)

<small>기준일 2026-12-23 · 주문 0.2.13(측정 버전은 슬라이드마다 표기). 수치는 `PROGRESS.md`·`docs/troubleshooting/README.md`·`sre/reports/` 의 실행 출력만 인용. 아이콘 출처: docs/assets/icons/SOURCES.md. Spring Cloud Gateway 는 텍스트 표기.</small>

---

# 1. 이 프로젝트는 무엇인가 — 미들웨어가 정합성을 책임지는 구조

> 선착순 티켓팅·주문·결제·정산 플랫폼(서비스 7개)을 맥북 한 대의 Tart VM 9대 위, 직접 만든 Kubernetes 3개에 올렸다. 목표는 관측·DevOps/DevSecOps·SRE·미들웨어 4개 직무를 실측 데이터로 증명하는 것이다.

![h:320](../figures/s-arch.png)

- 데이터·메시징(PG · Redis · Kafka)은 `data` NS, 서비스는 `ticketing` NS. 서비스 앞단은 nginx + Spring Cloud Gateway
- 현재 상태(2026-12-23): 주문 0.2.13 · 재고 0.2.14 · 게이트웨이 0.2.12 · 나머지 0.2.11 · Gate 0~4 PASS · **Gate 5 FAIL**(4회, 목표를 낮추지 않음) · Gate 6 조건부 PASS. Gate = 단계별 완료 검사

<small>**Figure 1** — 3개 클러스터. 노드 합계 36 vCPU / 71GB. 출처: CONTRACTS.md §3~4, PROGRESS.md §2.</small>

---

# 2. 내 역할 한 장 — 데이터 계층 HA, 게이트웨이, 연결 예산, 정합성

> 데이터·메시징 HA(Gate 1 PASS)를 만들고, 부하에서 드러난 병목을 계층별로 추적해 고쳤다. 정합성은 통과, 쓰기 처리량은 미달이다. 구현·측정·재검증에 AI 코딩 에이전트를 썼고, 목표·설계 결정·승인은 내가 했다.

| 영역 | 내가 한 일 | 실측 |
|---|---|---|
| 데이터 HA | CNPG · Redis Sentinel · Kafka KRaft | PG 3대 동기복제 지연 0 B, Kafka 브로커 3 · min ISR 2, E3 PG kill **27.0~33.1 s** |
| 게이트웨이 | bulkhead·서킷브레이커·메모리·힙 튜닝 | 게이트웨이 503 4,128 → 526(버스트 전 수준 0), 2,000 RPS 503 37.28% → **0** |
| 연결 예산 | 풀 × 최대 파드 vs 롤 한도 vs max_connections | primary 합 175 ≤ 가용 약 189 → 풀 15 로 256 → 재고 한도 135, `max_connections` 400(TS-136) |
| 정합성 | Redis 원자 차감·멱등·Outbox·복식부기, 페일오버 방어 | 초과판매 **214 → 0**, 중복결제 0, 원장 **0.00** |
| 캐시 | catalog cache-aside + L1 | 캐시 적중률 1.0000(검증자), L1 은 prod 에서 효과 없음(TS-129) |

<small>**Table 1** — 출처: PROGRESS.md §2-1·§3-5~§3-8, TS-058·070·121·124. 쓰기 처리량 192.7 / 238.8 TPS 는 목표 500~1,000 미달(FAIL).</small>

---

# 3. 데이터·메시징 HA 토폴로지 — 노드 하나가 죽어도 한 벌이 남게 배치

> prod 워커 3대에 PostgreSQL·Redis·Kafka 를 한 벌씩 required anti-affinity 로 나눴다. 백업은 platform 의 S3 호환 스토어(SeaweedFS)로 보낸다.

![h:235](./figures/r-mw-ha.png)

| 항목 (Gate 1, prod) | 실측 |
|---|---|
| PostgreSQL | 3 인스턴스, quorum 동기 복제, 지연 0 B · base backup 1건 completed · WAL 아카이브 12건(실패 0) |
| Redis · Kafka | master 1 · replica 2 · sentinel 3(quorum 2) · 브로커 3, `min.insync.replicas` 2, under-replicated 0 |

<small>**Figure 2 / Table 2** — MinIO 이미지 수급 불가(TS-013)로 백업 스토어를 SeaweedFS 로 교체(리소스 이름은 `minio` 유지). 복원은 12-23 에 2회 실행해 114초 / 125초, 운영과 값 일치(infra/ops). 출처: infra/data-ha/README.md, PROGRESS.md §2-1.</small>

---

# 4. 주문 1건이 여러 서비스와 Kafka 를 지나도 장부가 맞는다

> Redis Lua 원자 차감 · 멱등 키 · Outbox · 복식부기 원장으로 정합성을 지킨다. 100스레드/재고 40 → **정확히 40 성공**, 동일 키 20 동시 → **주문 1건**, 원장 100건 차이 0.

![h:340](../figures/fig-03.png)

<small>**Figure 3** — 동기 구간과 Kafka 이후 비동기 구간(Outbox 릴레이 → order.paid → 원장·감사). 출처: edudoc/04, docs/known-limitations.md, PROGRESS.md §3. 한계: 위 테스트는 단일 저장소 조건이며 대사는 유실된 이벤트를 찾지 못한다(한계 1).</small>

---

# 5. 장부가 맞아도 금액이 틀릴 수 있었다 — 서버가 단가를 확인하게 했다 (TS-131)

> 결제 금액을 클라이언트가 정하고 있었다. 22만 원 좌석이 0.01원에 결제됐고, 초과판매·원장 검사는 모두 통과했다. 재고 서비스가 예약 전에 "단가 × 수량"을 확인하게 고쳤다.

| 주문 (dev 0.2.7 → dev·prod 0.2.9) | 고치기 전 | 고친 뒤 |
|---|---|---|
| 1장 22만 원 좌석에 0.01원 | 결제 완료 | 422 거절 |
| 2장에 1장 값 | 결제 완료 | 422 거절 |
| 통화를 VND 로 변경 | 결제 완료 | 422 거절 |
| 단가가 없는 상품 | 결제 완료 | 422 거절 |
| 올바른 금액 | 결제 완료 | 결제 완료 |

- 단가를 재고 서비스에 둔 이유: 주문이 반드시 지나는 동기 구간이고, 예약 전에 막으면 되돌릴 것이 없다
- 거절하면 멱등 키를 풀어 고객이 바른 금액으로 다시 주문할 수 있다. 거절된 주문은 재고를 바꾸지 않았다

<small>**Table 2a** — 출처: TS-131, docs/evidence/price-xff-20261222/ (dev-before-0.2.7, dev-after-0.2.9, prod-after-0.2.9). 한계: 단가 변경은 파드별 캐시 때문에 최대 5초 늦게 반영된다.</small>

---

# 6. Redis 페일오버 — 초과판매 214 가 0 이 되기까지의 방어선

> 초과판매를 0 으로 만든 것은 PostgreSQL 의 총좌석 상한(0.2.0)이다. 이후 수정은 Redis 재고 숫자의 어긋남과 옛 master 의 유실 창을 줄였다. 214건의 정확한 유실 경로는 미확정이다.

![w:1150](./figures/r-mw-redis-chain.png)

| 단계 | 실측 |
|---|---|
| 수정 전 (0.1.x) | PAID 814 / 재고 600 · 초과판매 **214** |
| PG 총좌석 상한 (0.2.0, 2회) | PAID 599 / 600 · 초과판매 **0** |
| 승격 감지 가드 (0.2.4) | Redis 재고 숫자의 어긋남 344/340 → **0**. 단 1회는 예약 만료 뒤 −11 |
| 재측정 (0.2.5, 2회) | PAID 600/600 · 초과판매 **0** · 승격 2.1~2.2 s |
| 네트워크 고립 (0.2.6) | 직후 +12 → 예약 만료 뒤 **0** |

<small>**Figure 4 / Table 3** — 출처: TS-054·062·101(후속 1~4)·123, PROGRESS.md §3-7·§3-8. 승격 시간은 1.87 s 와 24.15 s 로 갈린 적이 있고 원인은 미규명(TS-108).</small>

---

# 7. 게이트웨이 — 숨은 동시 제한 25 가 서킷브레이커를 열었다 (TS-055 · 058)

> 버스트에서 파드당 정확히 25건만 통과하고 초과분이 503 이었다. 라이브러리가 끌 수 없는 bulkhead(기본 동시 25)를 끼워 넣고 있었다. 한도를 100 으로 올리고 서킷이 bulkhead 거절을 무시하게 했다.

- 한도 100 = 주문 Tomcat 200 × 3 파드 ÷ 게이트웨이 최대 6 파드(당시). 지금은 최대 8 이라 최악 800 > 600, **재산정 필요**
- 같은 부하에서 게이트웨이 503 **4,128 → 526**, 버스트 전 수준 **0**
- **그러나** 선착순 성공은 985 → **405** 로 줄었다. 앞단이 열리자 병목이 재고 서비스 DB 풀(20)로 이동(TS-060)
- 부수 효과: "환불됐는데 좌석 확정 잔존" 15 → 486건(한계 5, 이후 TS-063 에서 두 겹으로 방어)

<small>**Figure 5** — 게이트웨이 버스트 503(수준당 1회). 데이터: sre/reports/05-gateway-burst/, after-gateway-fix/. 출처: TS-055·058·060·063, PROGRESS.md §3-5·§3-6. 호스트 CPU 유휴 최저 1.25% 라 생성기 영향 배제 불가.</small>

![bg right:46% fit](../figures/chart-gateway-burst.png)

---

# 8. 게이트웨이 메모리·힙 — 2,000 RPS 503 37.28% → 7.04% (TS-124 · 126)

> 게이트웨이의 CPU·메모리·동시 처리 한도가 먼저 찼다. 첫 수정은 이미지 환경변수가 덮어써 적용되지 않았다. 고친 뒤 병목은 catalog 로 옮겨 갔다.

![w:1150](../figures/fig-27.png)

| 실행 | 503 | p95 중앙값 | GW OOM |
|---|---|---|---|
| 기준 (768Mi · 힙 75%) | 37.28% | 2,630.6 ms | 1 |
| v1 (1Gi · 힙 75% 그대로) | 24.18% | 5,863.3 ms | 2 |
| **v2 (1Gi · 힙 564Mi 적용)** | **7.04%** | **1,097.1 ms** | **0** |

<small>**Figure 6 / Table 4** — 같은 컨테이너에서 `MaxHeapSize = 591396864` 확인. 0.2.7 에서 7개 서비스를 Dockerfile 템플릿에서 근본 수정. VU 상한이 다르다(기준 20/150, v1·v2 200/2,000, TS-130). 이후 에이전트·용량·연결 설정을 묶어 바꿔 503 0, p95 90.2 ms(개별 기여는 분리 못 함). 출처: TS-124·126, sre/reports/01-read-spike-after-ts124/.</small>

---

# 9. 연결 예산 — 풀만 키우면 "too many connections" 가 재발한다 (TS-060 · 070 · 121)

> 게이트웨이를 열자 HPA 가 주문 서비스를 늘렸고 4번째 파드부터 DB 롤 연결 한도 초과로 기동 실패했다. 풀 · 롤 한도 · 서버 한도 · 메모리를 한 번에 다시 계산했다.

![w:1150](./figures/r-mw-conn.png)

| 항목 | 이전 | 이후 |
|---|---|---|
| 롤 `connectionLimit` (TS-070) | 전부 40, 풀 기본값 × HPA max 가 한도의 4~6배 | `(maxReplicas+1) × 풀`, primary 쓰기 합 175 ≤ 가용 약 189 |
| 주문 풀 · 롤 한도 (TS-121) | 6 · 54 | 15 · 135 (= 9 × 15) |
| primary 합 · `max_connections` | 175 · 200 | 256 · 300, PG limit 2Gi → 3Gi |

<small>**Figure 7 / Table 5** — prod 만 변경, base(dev 공유)는 풀 6 유지. 출처: TS-060·070·121, infra/data-ha/README.md.</small>

---

# 10. 쓰기 경로 — 게이트웨이 차단기가 성공한 주문까지 막고 있었다 (TS-100 · 110 · 135)

> 차단기가 **느리지만 성공한 주문**을 장애로 세어 10초씩 전부 막았다. 주문만 10초 기준으로 바꾸고 관련 설정을 함께 고쳐 138.9 → **192.7 / 238.8 TPS**. 목표 500 은 미달이다.

![h:270](./figures/r-chart-write-tps.png)

- 재고 버킷: 한 행 UPDATE 직렬화를 여러 행으로 분산, `SKIP LOCKED`, 총량은 PG 의 CHECK 가 최종 권위
- 멱등키 선점과 Outbox 발송 표시만 복제를 기다리지 않게 했다. 주문·결제의 **동기복제(RPO 0)는 유지**했다
- 이전에 "PG 커밋이 병목"이라 한 결론(TS-125)은 정정했다. 다음 병목은 맥 CPU 다(TS-140)

<small>**Figure 8** — 버전·생성기 조건이 달라 직접 비교는 거칠다. 0.2.9 는 워밍업 없이 1회, 0.2.13 은 워밍업 뒤 2회. 출처: TS-100·110·135, sre/reports/02-write-0.2.13/.</small>

---

# 11. catalog 캐시 — 스탬피드 방어는 유효, L1 은 prod 에서 효과 없었다 (TS-128 · 129)

> cache-aside 에 XFetch · 뮤텍스 · 네거티브 캐시 · fallback 세마포어를 두었고 적중률은 1.0000(검증자)이다. 프로세스 내 L1(TTL 1 s ±20%)은 로컬에서 먹혔지만 prod 응답이 376 B 라 효과가 없었다.

| | 로컬 하네스 (`--cpus 1`) | prod (0.2.7) |
|---|---|---|
| 목록 응답 | 15,467 B | **376 B** |
| 히트당 CPU | 약 0.30 → 0.12 ms | 약 1.2 ms/요청, 변화 없음 |
| p95 < 50 ms 최대 RPS | 약 2,500 → 6,000 | 미달. 2회: 503 13.84% · 3.56%, p95 833 · 469 ms |
| L1 동작 | — | hit 277,138 중 L1 269,169 (97%) — 정상 |

- 로컬 수치는 prod 로 환산하지 않는다. 503 은 실행마다 크게 달라 판정에 쓰지 않았고, 요청당 CPU 가 그대로라 효과 없음으로 봤다. dev A/B 에서 관측 에이전트 둘의 몫은 catalog 40.5%, gateway 25.7%

<small>**Table 6** — 출처: TS-128·129, sre/reports/catalog-l1-local-20261206/, 01-read-spike-0.2.7/. `CacheStampedeIT` 2 → 6, 단위 5 → 12, 실패 0. 로컬은 단일 호스트 Docker·부분 반복.</small>

---

# 12. Redisson 락이 연산마다 1~5초 블록했다 (TS-018)

> 스모크 주문이 간헐적으로 402 로 환불됐다. 직접 호출 `reserve` 는 5~10 ms 인데 `confirm`·`release` 만 1.7~5.1 s. Redis `MONITOR` 로 락 직후 `WAITAOF 1 2 1000` 을 찾았다.

- 1차 수정(`checkLockSyncedSlaves=false`)은 바이트코드 확인 결과 `WAITAOF` 가 남아 효과 없음(confirm 평균 2.0 s 그대로)
- 2차(`setSlavesSyncTimeout 10` 추가): confirm 5회 **78~188 ms**, dev 스모크 5/5
- 교훈: 설정 이름이 의도를 말해 주지 않는다 — 실제 명령을 관측해서 확인

<small>**Figure 9** — TS-018 추적 흐름. 출처: TS-018, portfolio/figures/fig-20.png. 장애 주입 중 재검증은 하지 않았다("장애 주입 미검증").</small>

![bg right:36% fit](../figures/fig-20.png)

---

# 13. 트러블슈팅 — 미들웨어에서 가장 가르침이 컸던 6건

> 전부 증상 → 원인 → 수정 → 측정 순서로 기록했다.

| TS | 증상 → 원인 | 수정 · 전→후 |
|---|---|---|
| 001 | 원장 분개 불균형 → 읽기 풀 `JdbcTemplate` 이 주입되어 autocommit | 쓰기용 `@Primary` 명시 → 통합 17/23 → **23/23** |
| 058 | 게이트웨이 503 → 끌 수 없는 bulkhead 25 | 한도 100 + 서킷이 거절 무시 → 503 4,128 → 526 |
| 100·110 | 쓰기 TPS 정체 → 같은 재고 행 UPDATE 직렬화 | 16 버킷 → 잠금 대기 0, 4.9~7.7 → 30~48 TPS |
| 123 | Redis `min-replicas` 거절이 500 으로 노출 | 0.2.6 에서 503 으로, prod min-replicas 1/10 적용 |
| 131 | 클라이언트가 보낸 금액을 그대로 결제 → 서버에 단가가 없었음 | 단가 × 수량 검증(슬라이드 5) → 조작 4종 모두 422 |
| 126 | 힙 수정 무효 → 이미지 ENV 가 덮어씀 | 7개 서비스 템플릿 근본 수정(0.2.7), 실효값으로 확인 |

<small>**Table 7** — 출처: TS-001·058·100·110·123·126, portfolio/figures/fig-18.png. TS-001 은 Mock 단위 테스트가 못 잡고 실DB 통합 테스트가 잡았다.</small>

---

# 14. 실패한 것, 증명하지 못한 것 — 미들웨어 범위

> 정합성은 통과했지만 처리량은 목표를 한참 밑돌고, 아래 한계가 남아 있다.

| 구분 | 내용 |
|---|---|
| 목표 미달 | 쓰기 192.7 / 238.8 TPS (목표 500~1,000, FAIL). 다음 병목은 맥 CPU(TS-140) |
| 내 실수 | TS-125: 병목을 PG 커밋으로 잘못 짚음(TS-135 로 정정). TS-129: 응답 크기를 확인하지 않은 L1 가설. TS-126: 이미지 ENV 가 힙 설정을 덮어쓴 것을 v1 측정 뒤에야 확인 |
| 알려진 한계 | 대사는 유실 이벤트를 못 찾음(1) · 고립된 옛 master 의 유실 창 약 10초(3, min-replicas 로 완화) · 고아 `IN_PROGRESS` 정리 없음(4) · 컨트롤 플레인 1대(9) |
| 근거 한정 | 승격 시간 1.87 s / 24.15 s 편차 원인 미규명 · E5 는 broker 1대 kill 만 |

<small>**Table 8** — 출처: docs/known-limitations.md 요약표, PROGRESS.md §3-7·§3-8-3, TS-108·125·126·129. 이 덱의 어떤 수치도 목표 달성을 주장하지 않는다.</small>

---

# 15. 다음에 할 일

> 내가 정한 원칙은 "측정 후 개발"이다. 미들웨어 쪽은 확인된 쓰기 병목과 남은 한계를 줄인다.

- 쓰기(TS-140): 맥 CPU 가 병목으로 확인됐다. 주문당 CPU 를 줄이거나 서버를 늘린다
- 게이트웨이: 요청당 CPU(3.4 ms 는 조정 전 값)와 동시 처리 한도를 다시 잰다. Nginx 캐시를 끄면 3,500 RPS 에서 503 13.78%
- `IN_PROGRESS` 멱등키 정리 작업(한계 4), 이벤트 유실을 찾는 대사(한계 1)
- 백업 복원 훈련의 정기 실행, 컨트롤 플레인 이중화 시의 PG 승격 시험(한계 9)
- Sentinel 승격 시간 편차(TS-108)와 0.1.x 보다 쓰기 중단이 평균 약 4 s 늘어난 원인 조사

<small>**Table 9** — 출처: PROGRESS.md §3-8-4, docs/known-limitations.md, TS-108·135.</small>

---

# 16. 어떻게 검증했나 — 구현자와 검증자를 분리했다

> 구현·측정·재검증에 AI 코딩 에이전트를 썼고, 목표·설계 결정·승인은 내가 했다. 완료 여부는 수정 권한이 없는 별도 검증 에이전트의 재실행으로만 Gate 를 판정했다. 동시성 테스트는 assertion 완화·`@Disabled` 0.

| 증거 | 위치 |
|---|---|
| 데이터 HA 검증 | infra/data-ha/README.md, docs/evidence/phase1/ |
| 부하·장애 원본 | sre/reports/ (e3-cnpg-kill-0.2.13, 02-write-0.2.13, e4-redis-kill-v5·v6, e5-kafka-kill, 01-read-spike-ts129 등) |
| 트러블슈팅 · 한계 | docs/troubleshooting/README.md, docs/known-limitations.md |

<small>**Figure 10** — Gate 루프. 출처: PROGRESS.md §1·§3-1-1, CLAUDE.md §4. 이 덱은 LibreOffice 로 전 쪽을 확인했다(PowerPoint·Keynote 미확인).</small>

![bg right:42% fit](../figures/fig-26.png)
