---
marp: true
theme: default
paginate: true
size: 16:9
footer: "선착순 티켓팅 플랫폼 · 관측(Observability) 포트폴리오 · 기준 2026-12-23 (주문 0.2.13, prod)"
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
## 관측(Observability) 포트폴리오 — 주문 1건을 다섯 신호로 끝까지 따라간다

> 메트릭·로그·트레이스·APM·네트워크 신호를 한 클러스터에 모으고, Kafka 경계에서 끊기던 trace 를 이어 붙였다. 독립 검증이 Tempo OOM 을 찾아 Gate 4 를 한 번 FAIL 시켰고, 고친 뒤 PASS 했다.

![h:46 icon](../../docs/assets/icons/prometheus.png)![h:46 icon](../../docs/assets/icons/grafana.png)![h:46 icon](../../docs/assets/icons/grafana-tempo.png)![h:46 icon](../../docs/assets/icons/grafana-loki.png)![h:46 icon](../../docs/assets/icons/opentelemetry.png)![h:46 icon](../../docs/assets/icons/scouter.png)![h:46 icon](../../docs/assets/icons/cilium.png)![h:46 icon](../../docs/assets/icons/kubernetes.png)

<small>기준일 2026-12-23 · 주문 0.2.13(측정 버전은 슬라이드마다 표기). 수치는 `PROGRESS.md`·`docs/troubleshooting/README.md`·`sre/reports/` 의 실행 출력만 인용. 아이콘 출처: docs/assets/icons/SOURCES.md. Hubble·Alloy 는 텍스트 표기.</small>

---

# 1. 이 프로젝트는 무엇인가 — 관측이 필요했던 이유

> 선착순 티켓팅·주문·결제·정산 플랫폼(서비스 7개)을 맥북 한 대의 Tart VM 9대 위, 직접 만든 Kubernetes 3개에 올렸다. 목표는 관측·DevOps/DevSecOps·SRE·미들웨어 4개 직무를 실측 데이터로 증명하는 것이다.

![h:320](../figures/s-arch.png)

- 주문 1건의 trace 에 서비스 5개와 Kafka 가 잡히므로 "어디서 느려지고 어디서 끊기는가"를 보려면 신호를 한곳에 모아야 한다
- 현재 상태(2026-12-23): 주문 0.2.15 · 재고 0.2.14 · 게이트웨이 0.2.13 · 나머지 0.2.11 · Gate 0~4 PASS · **Gate 5 FAIL**(4회, 목표를 낮추지 않음) · Gate 6 조건부 PASS. Gate = 단계별 완료 검사

<small>**Figure 1** — Tart VM 9대 위 3개 클러스터. 관측 스택은 `platform` 에 한 번만 설치했다. 노드 합계 36 vCPU / 71GB, 호스트 128GB. 출처: CONTRACTS.md §3~4, PROGRESS.md §2.</small>

---

# 2. 내 역할 한 장 — 관측 스택을 만들고, 끊긴 곳을 찾아 고쳤다

> 5-Pillar 스택(Prometheus · Loki · Tempo · Scouter · Hubble)과 Grafana·AlertManager 를 `platform` 에 올렸다. Gate 4 는 12-05 재검증에서 **PASS**(직전 FAIL: Tempo OOM · trace 단절).

| 영역 | 내가 한 일 | 실측 (검증자 재현) |
|---|---|---|
| 수집 | Alloy 로 메트릭·로그, OTel javaagent + Scouter 로 trace·APM | prod `up == 0` 0건, Loki 스트림 prod 96 · dev 6 |
| trace | Kafka 경계 단절(TS-042) 수정, 판정 스크립트 | prod 201 주문 **40/40** 연결, 선착순 주문 부하 **1,000/1,000** |
| 대시보드 | 5종, 쿼리 검증 스크립트 | 쿼리 **107** 실행 · 빈 결과 **0** · 오류 **0** |
| 알림 | 규칙 4파일 + 사고 공백 규칙 11개 | 규칙 **58**(25+16+6+11), health≠ok **0**. 12-23 에 Redis·백업 규칙 3개를 더해 61, 외부 발송은 **없음** |
| 안정성 | Tempo OOM 수정, 자체 감시 규칙 | limit 2Gi, 클러스터 OOMKilled **0**, `delete pod` 후 Ready +73 s |

<small>**Table 1** — 출처: PROGRESS.md §3-3·§3-3-1 (Gate 4 재검증, 2026-12-05), observability/README.md. 알림은 수신자 `null` 이라 AlertManager 도달까지만 실증했다.</small>

---

# 3. 수집 구조 — 두 클러스터의 신호가 platform 한 곳으로 모인다

> 서비스는 `dev`·`prod` 에 있고 관측 백엔드는 `platform` 에 한 번만 설치했다. 클러스터 사이 접점은 고정 NodePort(LoadBalancer VIP 는 Tart softnet 이 막음, TS-011)다.

![h:440](./figures/r-obs-flow.png)

<small>**Figure 2** — 수집 경로. trace_id 는 Loki 라벨이 아니라 structured metadata 로 보내 카디널리티를 막았다. 수집기는 Promtail(2026-03 EOL) 대신 Grafana Alloy. 출처: observability/README.md §1.</small>

---

# 4. 주문 1건을 다섯 신호로 조회 — 3개 연결, 2개는 부분

> 같은 주문을 Tempo·Prometheus·Scouter 는 끝까지 이어 주고, Loki 는 edge 로그 2줄, Hubble 은 시간창·워크로드 상관까지만 준다.

![w:1150](./figures/r-obs-pillars.png)

| 신호 | 12-05 Gate 4 시점 판정 | 한계 |
|---|---|---|
| Tempo | 5서비스 49스팬(Kafka 스팬 11), 한 trace | 약한 부하에서만 검증(최대 57.7 req/s) |
| Prometheus · Scouter | exemplar 로 점프 · XLog(`traceparent` 문자열 매칭) | Scouter 는 trace 연결이 아니라 헤더 문자열 일치 |
| Loki · Hubble | 부분(edge 2줄) · 시간창 상관(L7 0) | Tempo→Loki 점프는 캡처에서 "No logs found" |

<small>**Figure 3 / Table 2** — 출처: portfolio/README.md Figure 7·10, PROGRESS.md §3-3. 색: 초록=연결, 주황=부분.</small>

---

# 5. Kafka 경계에서 trace 가 끊긴 원인은 둘이 아니라 셋이었다

> 증상은 "Kafka 이후가 별도 trace". 원인은 릴레이의 traceparent 미사용(TS-065), Boot 4 ContextStorage 래퍼(TS-111 ①), KafkaTemplate observation(TS-111 ②)이 겹친 것이다.

![w:1150](./figures/r-obs-trace-fix.png)

| 실험 (실제 앱 + 실제 javaagent, 로컬) | `outbox publish` trace | `order.paid publish` trace |
|---|---|---|
| 0.2.2 그대로 | 새 trace | 새 trace |
| 부모 지정만 수정 | 저장된 trace `4bf724c8…` | 새 trace |
| 부모 지정 + `SPRING_KAFKA_TEMPLATE_OBSERVATION_ENABLED=false` | `4bf724c8…` | `4bf724c8…` |

<small>**Figure 4 / Table 3** — 한 원인만 고치고 끝냈다면 "고쳤다"고 보고했을 것이다. 출처: TS-042·065·068·111, docs/evidence/phase4/.</small>

---

# 6. trace 연결률 — 표본 크기와 판정 기준을 함께 적는다

> 12-04 동기 구간만 연결 → 12-05 prod 40/40 → 부하 중 1,000/1,000 → 에이전트 변경 뒤 60건 중 끊김 0.

| 시점 · 앱 | 표본 | 결과 |
|---|---|---|
| 12-04 (0.1.x) | 주문 3건 | 동기 구간만(32~36 스팬, 3서비스) · Kafka 이후 **끊김** |
| 12-05 Gate 4 (0.2.4) | 최근 1h prod 201 trace 40건 | **CONNECTED 40 / BROKEN 0** |
| 12-05 선착순 주문 부하 (0.2.4) | 201 주문 1,000건 | 첫 조회 270 + Tempo NOT_FOUND 730 을 재조회, **1,000 / 1,000 CONNECTED** |
| 12-06 Gate 5 재검증 (0.2.7, 에이전트 변경 후) | 주문 trace 60건 | CONNECTED **54** · NO_PUBLISH **6** · BROKEN **0** |

- `NO_PUBLISH` 는 outbox INSERT·inventory 스팬이 모두 없을 때만 부여한다. 발행 대상인데 Kafka 스팬이 0 이면 BROKEN 으로 남긴다(기준 완화 아님, 코드 검토)
- 한계: 게이트웨이 403 거절 trace 는 스크립트가 BROKEN 으로 표기(비차단, 기존 동작)

<small>**Table 4** — 출처: PROGRESS.md §3-3-1, §3-8-3. 12-06 의 "주문 1,000건 trace 재검증"은 토론이 정했으나 **미수행**.</small>

---

# 7. 대시보드 5종 — 쿼리 107개를 스크립트가 실제로 실행한다

> 화면이 그려진다고 정확한 것은 아니다. `verify-dashboards.py prod` 가 모든 패널 쿼리를 실행해 빈 결과·오류를 센다: 98개(빈 5) → **107개(빈 0 · 오류 0)**.

- 빈 5개의 원인: 오류·503 이 0 이라 분자가 비어 나눗셈이 빈 시리즈 → 쿼리에 `or vector(0)` (부작용: "메트릭 소실"과 "0"이 구분되지 않아 수집 단절은 별도 규칙이 잡음)
- 오른쪽은 비즈니스 대시보드: 대기열·재고 예약·주문 결과·Outbox 미발송·Kafka lag·DLQ·서킷브레이커
- DLQ 적재량 12 는 검증 스크립트가 남긴 마커(원인 TS-122, 전용 토픽 분리)이며 `KafkaDLQNotEmpty` 가 실제로 firing 했다

<small>**Figure 5** — 비즈니스 대시보드 캡처(12-04). 캡처: docs/evidence/phase4/screenshots/dashboard-3-business.png. 쿼리 수: PROGRESS.md §3-3-1 (검증자 `queries=107 empty=0 error=0`), TS-082.</small>

![bg right:46% fit](../../docs/evidence/phase4/screenshots/dashboard-3-business.png)

---

# 8. 알림 — 호스트 슬립 사고를 거의 못 잡았고, 그 공백으로 규칙을 추가했다

> 12-04 덮개 슬립으로 VM 9대가 멈춘 사고에서 알림은 일부만 울렸다(TS-052). 공백 규칙 11개를 추가했지만 **실제 사고로 재현해 검증한 것은 아니다**.

| 구분 | 내용 |
|---|---|
| 울린 것 | `ScrapeTargetDown` · `CollectorSilent` · `PodRestarting` · `OutboxPublishFailures` · `CNPGReplicationLagHigh`(1.5분) |
| 못 잡은 것 | 노드 NotReady · 시계 지연(최대 685 s) · 복제 중단 · Vault 봉인 · Redis 페일오버 |
| 추가한 규칙 (TS-081) | 그룹 `incident.gap` 11개, `promtool` 통과, Prometheus 에서 11개 모두 `health=ok` |
| 검증 | 시험 규칙 1개(임계만 낮춤)가 firing → AlertManager `active`. 나머지 10개는 `inactive` 만 확인 |

<small>**Table 5** — 출처: TS-052, TS-081, docs/evidence/phase4/host-sleep/. 한계: 호스트-VM 시계를 직접 재는 지표가 없어 platform 시계가 어긋나면 보이지 않는다. 수신자 `null` 이라 사람에게 전달되지 않는다.</small>

---

# 9. 관측의 비용 — dev A/B 로 요청당 CPU 를 에이전트별로 분해했다

> 에이전트 둘을 끄면 catalog −40.5% · gateway −25.7%. CPU 가 15% 이상 줄 때만 채택하기로 했고, 이를 넘은 Scouter 제거는 **catalog 뿐**이다(gateway 는 OTel 만 남기면 −9.4%).

![h:200](./figures/r-chart-dev-ab.png)

- prod 적용: gateway·catalog 는 OTel 만(trace 100%), 나머지 5개 서비스는 두 에이전트 유지. **대가**: 이 둘은 prod 에서 Scouter 가 없다
- 에이전트 자체 비용(12-04): 파드 메모리 +100~130 Mi, 기동 +3~4 s, 재시작·OOM 0
- **한계**: gateway 근거가 약하다. prod 개선은 용량·연결 변경과 묶어 적용해 따로 떼어 볼 수 없다

<small>**Figure 6** — dev 파드 1개, 평탄 504 rps 의 비중이며 prod 로 환산하지 않는다. 변형은 1회씩, 기준선 3회의 잡음 0.009 / 0.068 ms. 출처: sre/reports/ts129-dev-ab-20261206/, docs/reports/debates/ts129-round2-decision.md, PROGRESS.md §3-8-3.</small>

---

# 10. Tempo OOM — 완료 보고 뒤에 독립 검증이 찾았다 (TS-045)

> 내가 "관측 완료"라 보고한 직후 Tempo 가 1Gi limit 에서 OOMKilled → CrashLoop. 근본 실수는 설치 직후 `kubectl top` 단발값 421Mi 로 "안정"이라 쓴 것이다.

- 증상: 기동 5~7초 뒤 사망, Grafana Tempo 데이터소스 `no route to host`, exemplar 0
- 원인: WAL 블록을 parquet 로 완성할 때의 일시 메모리(힙 1.09 GB). WAL 폭주는 아님(WAL 61 MB). 입력 스팬 약 117/s 의 60% 가 `OutboxRelay.poll`
- 수정: limit 2Gi · `GOMEMLIMIT` · 소음 스팬 필터 · 자체 감시 알림 6종(고장 중 firing 확인)
- 이후(Gate 4, 12-05): 재시작 0 · OOMKilled 0 · `delete pod` 후 Ready +73 s

<small>**Figure 7** — tempo-0 메모리. 데이터: docs/evidence/phase4/tempo-oom/09-tempo-stability-15min.csv. 06:40 의 69 Mi 두 줄은 CSV 원문이며 원인 미확인. 이후 "안정"은 재시작 0 과 시간 범위를 함께 적는다.</small>

![bg right:48% fit](../figures/chart-tempo-memory.png)

---

# 11. 트러블슈팅 — 관측에서 가장 가르침이 컸던 5건

> 전부 증상 → 원인 → 수정 → 측정 순서로 기록했다(docs/troubleshooting/README.md).

| TS | 증상 → 원인 | 수정 · 전→후 |
|---|---|---|
| 042·111 | Kafka 이후 별도 trace → 원인 셋(슬라이드 5) | 40/40, 1,000/1,000 연결 |
| 045 | Tempo CrashLoop → WAL 완성 시 메모리 | limit 1Gi → 2Gi, 재시작 0 |
| 061 | 로그 한 줄이 통째로 사라짐 → `trace_id` 키 중복 작성 예외 | 키를 한 번만 쓰는 커스터마이저, 5가지 MDC 조합 테스트 통과 |
| 083·120 | 대시보드 5개 적용 직후 Grafana 약 10분 무응답 → CPU limit 500m 포화(추정) | limit 1000m (직전 throttling 비율 0.28~0.40). 재현 비교는 안 함 |
| 082 | 대시보드 빈 쿼리 5 · `hubble_dns` 부재 → 분자 빈 벡터 · L7 DNS 규칙 없음 | 빈 5 → 0, DNS 가시성 정책 추가(허용 범위는 불변) |

<small>**Table 6** — 출처: TS-042·045·061·082·083·111·120. TS-083 의 원인은 CPU 포화로 추정만 했고 limit 상향 뒤 재현 비교는 하지 않았다.</small>

---

# 12. 실패한 것, 증명하지 못한 것 — 관측 범위

> 구현 보고만으로 완료라 쓰지 않았다(TS-045). 아래는 "미확인"이거나 "한계"로 남긴 것이다.

| 구분 | 내용 |
|---|---|
| 내 실수 | TS-138: prod 메트릭 수집기가 OOM 으로 64회 재시작하는데 알림이 아니라 검증자가 찾음(한도 384 → 768Mi). TS-045: 단발 `kubectl top` 으로 안정 보고, `observability` NS 를 최종 회귀 항목에서 뺌 |
| 알림 | 외부 발송 없음(수신자 `null`). 공백 규칙 11개 중 실발화는 시험 1개, 실사고 재현 없음 |
| 신호 | Loki 는 trace→log 점프 "No logs found", Hubble L7 0, Vault 메트릭 미수집 |
| 범위 | 초기 dev 에이전트 미적용(dev-w1 CPU requests 84%, TS-082). Tempo 부하 검증은 최대 57.7 req/s |
| 근거 약함 | gateway 의 Scouter 제외(−9.4%), 조치 후 초당 스팬 수 미측정, 주문 1,000건 trace 재검증 미수행 |

<small>**Table 7** — 출처: TS-045·052·081·082, PROGRESS.md §3-3-1·§3-8-3, observability/README.md. 위 목록에 없는 항목을 측정했다고 주장하지 않는다.</small>

---

# 13. 다음에 할 일

> 내가 정한 원칙은 "측정 후 개발"이다. 관측 쪽 남은 일은 증명 범위를 넓히는 것이다.

- 알림 수신자 연결(Slack 등)과 실제 사고 재현(노드 정지·Vault 봉인·Redis 페일오버)으로 공백 규칙 11개를 검증
- 주문 1,000건 trace 연결 재검증(에이전트 변경 후), Tempo 24시간·부하 중 재기동 안정성
- gateway 의 Scouter 제외가 정당한지 재측정(현재 −9.4% 는 15% 규칙 미달)
- 호스트-VM 시계를 직접 재는 지표, Vault 메트릭 수집 추가
- 대시보드 일괄 적용 시 Grafana 무응답(TS-083)의 원인 확정 — limit 상향 전후 비교

<small>**Table 8** — 출처: PROGRESS.md §3-8-4, TS-081·083, docs/reports/debates/ts129-round2-decision.md.</small>

---

# 14. 어떻게 검증했나 — 구현자와 검증자를 분리했다

> 구현·측정·재검증에 AI 코딩 에이전트를 썼고, 목표·설계 결정·승인은 내가 했다. 완료 여부는 수정 권한이 없는 별도 검증 에이전트의 재실행으로만 Gate 를 통과시켰다. Gate 4 는 FAIL(Tempo OOM) → 수정 → PASS.

| 증거 | 위치 |
|---|---|
| 관측 실측 · 설계 | PROGRESS.md §3-3, observability/README.md |
| 원본 캡처·CSV·스크립트 출력 | docs/evidence/phase4/ (스크린샷 · tempo-oom · host-sleep) |
| 트러블슈팅 전문 | docs/troubleshooting/README.md (TS-042·045·052·061·081~086·111) |

<small>**Figure 8** — Gate 루프. 출처: PROGRESS.md §1, CLAUDE.md §4. 이 덱은 LibreOffice 로 전 쪽을 확인했다(Google Slides·PowerPoint·Keynote 미확인).</small>

![bg right:42% fit](../figures/fig-26.png)
