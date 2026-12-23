# 선착순 티켓팅 플랫폼 — 4개 직무 포트폴리오 보고서

> 대상: 맥북 한 대(Apple M4 Max · 128GB) 위에 직접 만든 쿠버네티스 3개 클러스터와 그 위의 서비스 7개.
> 기준일: **2026-12-06 14:20 KST** (앱 0.2.7, prod). Gate 0·1·2·3·4 는 **PASS**, **Gate 5 는 독립 검증을 두 번(2026-12-05, 12-06 오전) 받았고 둘 다 FAIL 이었으며, 12-06 오후 측정 뒤의 세 번째 재검증(`gate-verifier`)도 FAIL 이다(원래 목표 기준)**. 사용자가 원래 목표를 유지하기로 결정했으므로 미달은 FAIL 로 기록한다. 2026-12-04 의 앱 0.1.x 실행 결과는 "이력"으로 표시해 함께 남겼다.
> **최신 (2026-12-23. 아래 표에서 따로 표시하지 않은 행은 재고 0.2.11 에서 측정, 현재 배포는 주문 0.2.15 · 재고 0.2.14 · 게이트웨이 0.2.13 · 나머지 0.2.11)**: 네 번째 독립 검증도 **Gate 5 FAIL** 이다. 아래 본문의 성능 수치는 12-06 기준이며, 최신 값은 이 표가 우선한다. 근거: [`PROGRESS.md`](../PROGRESS.md) §3-8-6 ~ §3-8-8, 남은 문제: [`docs/open-issues.md`](../docs/open-issues.md).
>
> | 항목 | 12-06 | 12-23 | 목표 | 판정 |
> |---|---|---|---|---|
> | 쓰기 | 49~87 TPS | **192.7 / 238.8 TPS** ([원본](../sre/reports/02-write-0.2.13/README.md)) | 500~1,000 | FAIL |
> | 쓰기 (현재 배포본, 12-23 밤) | — | 178.1 / 200.4 TPS ([원본](../sre/reports/02-write-refund-fix/README.md)) | 500~1,000 | FAIL |
> | 끊긴 주문의 환불 (12-23 밤) | 없음 | 11건 모두 정리 ([원본](../sre/reports/e7-refund-drill/README.md)) | 미정리 0 | PASS |
> | 읽기 2,000 RPS p95 | 90.2 ms | Nginx 캐시 끔 189.3 → 81.1 → 47.1 ms ([원본](../sre/reports/01-read-spike-edge-cache/README.md)) | < 50 ms | FAIL |
> | 읽기 3,500 RPS 503 | 7.71% | Nginx 캐시 끔 13.78% | — | FAIL |
> | HPA 연쇄 | 2개 확장 | 4개 확장 ([원본](../sre/reports/03-hpa-edge-cache/README.md)) | 전체 연쇄 | FAIL |
> | 쓰기 · HPA (12-23 오후, 재고 0.2.12) | — | **207.4 / 206.4 TPS**, 7개 중 6개·5개 확장. 병목은 맥 CPU 와 노드 메모리 ([쓰기](../sre/reports/02-write-host-cpu/README.md) · [HPA](../sre/reports/03-hpa-node-memory/README.md)) | 500 · 7개 | FAIL |
> | 백업 복원 | 기록 없음 | 2회 114 / 125 s, 운영과 값 일치 ([원본](../infra/ops/README.md)) | — | 확인 (독립 검증 전) |
> | 정합성 | 0 / 0 / 0.00 | 0 / 0 / 0.00 | 0 | PASS |
> | PG 종료 시 주문 중단 | 27.4 / 27.0 / 29.8 s | 33.1 / 27.7 / 27.0 s, 유실 0 ([원본](../sre/reports/e3-cnpg-kill-0.2.13/README.md)) | < 30 s | **3회 중 1회 초과** ([재계산](../docs/troubleshooting/README.md), TS-144) |
> | 카나리 롤백 | 8.4~14.3 s | 6.4~9.6 s ([원본](../sre/reports/e2-canary-delay-0.2.13/README.md)) | < 60 s | 충족 (독립 검증 전) |
> | 서비스 이미지 | CRITICAL 0 · HIGH 0 | CRITICAL 0 · HIGH 0 (12-22 에 나온 HIGH 5 제거) | CRITICAL 0 | 충족 |
>
> Nginx 1초 캐시를 켜면 5,000 RPS 까지 503 0건 · p95 2.8~4.1 ms 다. 대부분 Nginx 가 답한 값이라 서비스 성능으로 치지 않았다. **정정**: 본문의 "쓰기 병목은 PG 커밋"(TS-125)은 틀렸다. 게이트웨이 차단기가 느린 성공을 장애로 센 것이 컸고(TS-135), 다음 병목은 맥 CPU 다(TS-140).
>
> **갱신 (2026-12-22~23, 앞선 배포)**: prod·dev 를 앱 **0.2.9**(게이트웨이 0.2.7)로 올렸다. 결제 금액 조작 4종이 모두 거절되고(TS-131), 위조 IP 요청도 제한에 걸리며(TS-132), Tomcat CRITICAL 1 → 0(TS-133), 배포 중 조회 503 은 prod 전체 재시작에서 0/1,831 이다(TS-134). 근거: [`PROGRESS.md`](../PROGRESS.md) §3-8-5.
> 읽는 법: 모든 절은 결론이 먼저다. 수치에는 증빙 링크와 한계 조건을 붙였다. 측정하지 않은 것은 "미측정", 실패는 "FAIL" 이라고 적었다.
> 수치 표기: **측정** = 실행 출력에서 읽은 값 · **목표/설정** = 계획서·매니페스트에 적힌 값(성과 아님) · **예시** = 설명용 가상 값.

---

## 0. 초록 (Abstract)

Tart VM 9대 위에 `platform`·`dev`·`prod` 클러스터 3개를 올리고, 선착순 티켓팅·주문·결제·정산 서비스 7개와 데이터 계층(PostgreSQL 3중화·Redis Sentinel·Kafka 3 브로커), 보안·GitOps 체인, 5-Pillar 관측 스택을 구축했다.
**결론 (2026-12-06 오후, 앱 0.2.7)**: **정합성은 통과했고 성능 목표는 여전히 미달이다. Gate 5 는 12-06 오후 재검증(`gate-verifier`)에서도 원래 목표 기준 FAIL 이다.** 초과판매 0 · 중복결제 0 · 원장 차이 0.00 이다(0.1.x 에서 Redis 페일오버 중 났던 초과판매 214 는 0). 읽기 2,000 RPS 는 12-05 와 같은 옵션에서 **503 37.28% → 0건(0.00%), dropped 17,772 → 4, p95 중앙값 2,630.6 → 90.2 ms** 가 됐고, 3,500 RPS 는 처음으로 유효하게 쟀다(**503 7.71% · p95 1,048 ms**, 1회). 그러나 **읽기 p95 < 50 ms 목표는 여전히 미달**이고 쓰기는 **49~87 TPS**(목표 500~1,000)로 FAIL 이다 — 쓰기는 사용자가 PG 동기복제(RPO 0)를 유지하고 비교 측정을 하지 않기로 해서 이번에도 다시 재지 않았다. HPA 연쇄(03)는 503 **20.80% → 3.36%** 가 됐지만 확장은 gateway 4→8·queue 3→4 뿐이고 catalog·쓰기 서비스는 확장하지 않아 **부분 입증**에 머문다. PG primary kill 의 쓰기 중단은 0.2.7 에서 **27.4 / 27.0 / 29.8 s**(0.1.x: 23.3 / 24.5 / 24.0 s)다.
**가장 최근 작업 (TS-128 → TS-129 → TS-130)**: catalog L1 캐시는 로컬(응답 15 KB)에서 CPU/요청을 약 0.30 → 0.12 ms 로 줄였지만 **prod(응답 376 B)에서는 효과가 없었다** — 응답 크기를 확인하지 않은 메인 세션의 가설 오류였다(503 7.04% → 13.84%). 막힌 지점에서 backend · observability · infra 세 서브에이전트가 2라운드 토론으로 안을 내고 서로 반론한 결과, 추정 대신 **dev A/B 로 요청당 CPU 의 출처를 분해**하기로 했다. 에이전트 둘을 모두 끄면 catalog −40.5% · gateway −25.7% 였고, 샘플러 5% · nginx 로그 끄기 · 히스토그램 끄기는 효과가 없었다(Figure 30). 합의안(gateway·catalog 에서 Scouter 제외, HPA min 4+4·scaleUp 가속, catalog requests 500m·목표 50%, SCG 풀 max-life-time 60s)을 prod 에 적용해 위 결과를 얻었다(Figure 31). **치른 대가**: gateway·catalog 는 prod 에서 Scouter 에이전트가 없다(OTel trace 는 100% 유지, 나머지 5개 서비스는 두 에이전트 그대로). **잡음 폭도 확인했다** — 같은 설정에서 파드 나이 약 3분 vs 약 1시간이 503 13.84% vs 3.56% 였다. TS-126 은 7개 서비스 모두 Dockerfile 템플릿에서 근본 수정했다(dev 에서 매니페스트 힙 플래그 적용 확인).
**작업자 실수도 두 건 기록했다**: TS-127(생성기 메모리 증설 → 노드 SystemOOM 13건, 3,500 RPS 무효)과 TS-130(분산 생성기를 12-05 기준 실행의 `--set` 옵션 없이 실행 → 03 1차에서 prod-w2 노드 OOM 9건으로 무효, 그 사이 01 재측정들을 "같은 조건"이라 적은 표기는 부정확했고 옵션까지 같은 재측정 d 로 바로잡았다). 부수로 `IN_PROGRESS` 멱등키 6건이 남았다(known-limitations 4 의 실발생).
**직전 단계 (TS-124 · TS-126, 12-06 오전)**: 읽기 한계가 백엔드가 아니라 edge-gateway(CPU·메모리·bulkhead)임을 측정으로 찾아 고쳤다. 2,000 RPS 에서 503 이 **37.28% → 24.18%(v1) → 7.04%(v2)**, dropped 17,772 → 0(Figure 27). 중간의 v1 은 이미지의 `JDK_JAVA_OPTIONS` 가 매니페스트의 힙 설정을 덮어써 **수정이 적용되지 않은 채** 측정된 값이고, 이를 찾은 것이 TS-126 이다.
**Gate 2·4 는 FAIL → PASS**: Spring Boot 4.0.10 / Framework 7.0.11 마이그레이션으로 서비스 이미지 7개 Trivy CRITICAL 0 · HIGH 0(Gate 2, 2026-12-05), Kafka 경계 trace 단절 수정과 Tempo limit 2Gi 로 prod 201 주문 표본 40/40 trace 연결 · 대시보드 쿼리 107개 빈 결과 0 · 오류 0(Gate 4, 2026-12-05).
**초기 실행(2026-12-04, 앱 0.1.x)의 발견은 이력으로 남긴다**: Redis master 장애 중 초과판매 214건(재고 600 → PAID 814), PG primary 3회 종료 쓰기 중단 23.3 / 24.5 / 24.0 s(유실 0), 게이트웨이 bulkhead(파드당 25)로 선착순 성공 TPS 12.15.
계획에 없던 사건도 기록했다. 호스트 슬립으로 VM 9대가 2026-12-04 에 약 15분 멈췄고(완전 정상화 34분, 데이터 유실 없음, 수동 조치 4건), 2026-12-05 08:55~09:14 에도 덮개 절전으로 약 15분 연결이 끊겼으나 자동 복구됐고 사후 초과판매·중복결제·원장 0 이었다.

---

> **이력: 후속 (2026-12-04 17:30 ~ 17:50, 앱 0.1.4)**: 0.1.x 수치의 처리량 병목(게이트웨이 동시 제한 25)을 고쳤다. 게이트웨이 503 은 4,128 → 526 으로 줄었지만 선착순 성공은 985 → 405 로 **오히려 줄었다** — 병목이 재고 서비스의 DB 연결 풀로 옮겨갔기 때문이다. 정합성(초과판매·중복결제·원장 차이 0)은 유지됐다. 상세: [`docs/performance/bottleneck-analysis.md`](../docs/performance/bottleneck-analysis.md).

## 1. 한눈에 보는 결과

**결론**: 돈·재고 정합성(초과판매 0 · 중복결제 0 · 원장 0.00)과 WAS 복구 시간은 목표를 충족했다. PG 복구는 0.2.7 에서 충족했지만 최신 0.2.13 은 3회 중 1회가 30 s 를 넘었다. **쓰기 49~87 TPS(목표 500~1,000)와 읽기 p95 90.2 ms(2,000 RPS, 목표 < 50 ms)는 목표에 못 미친다.** 읽기 2,000 RPS 는 gateway 수정(TS-124·126)과 서브에이전트 토론 합의안(TS-129)으로 503 37.28% → **0건** 이 됐다. Gate 5 는 12-06 오후 `gate-verifier` 재검증에서 **원래 목표 기준 FAIL**(실패: 읽기 p95 81~105 ms vs < 50 ms · 3,500 RPS 503 7.71%·5,000 미측정 · 쓰기 49~87 TPS · HPA 연쇄 부분 / 통과: 정합성·PG MTTR 24~27 s·캐시 적중률 1.0000·라이브 상태, 문서-원본 수치 불일치 0건)이다.

아래 Figure 1 이 이를 보여 준다.

```mermaid
flowchart LR
    subgraph OK["실측으로 확인됨"]
        A1["테스트 150 (단위 52 + 통합 98) 실패 0<br/>초과판매 0 · 중복결제 0 · 원장 0.00 (0.2.5)"]
        A2["PG primary 종료 쓰기 중단 27.0~29.8 s (0.2.7)<br/>23.3~24.5 s (0.1.x) · WAS kill 5.6~8.2 s"]
        A3["카나리 자동 롤백 8.4~14.3 s (0.2.5)"]
        A4["Trivy 서비스 이미지 CRITICAL 0 · HIGH 0<br/>정책 위반 5/5 거부 · 네트워크 정책 18/18"]
        A5["Kafka 경계 trace 40/40 연결<br/>대시보드 쿼리 107 · 빈 결과 0"]
        A6["E4d partition1: I3 +12 → 만료 후 0<br/>호스트 슬립 2회 모두 유실 0"]
    end
    subgraph WARN["부분 확인 · 주의"]
        B1["읽기 2,000 RPS: 503 0건 · p95 90.2 ms<br/>(37.28% · 2,630.6 ms 에서 개선, 1회)<br/>3,500 RPS: 503 7.71% (1회)"]
        B2["알림 외부 발송 없음 (수신자 null)"]
        B3["gateway·catalog 는 Scouter 제외 (OTel 만)<br/>같은 설정 503 13.84% vs 3.56% (파드 나이 잡음)"]
    end
    subgraph FAIL["Gate 5 — 독립 검증 3회 모두 FAIL"]
        C1["쓰기 49~87 TPS (목표 500~1,000)"]
        C2["읽기 2,000 RPS p95 중앙 90.2 ms<br/>(목표 p95 < 50 ms 미달)"]
        C3["HPA 연쇄는 부분 입증<br/>(gateway 4→8 · queue 3→4 만 확장)"]
    end
    subgraph NM["유효 측정 없음"]
        D1["읽기 5,000 RPS 미실행<br/>(3,500 은 12-05 무효 → 12-06 1회 유효)"]
        D2["Istio mTLS · Keycloak<br/>서비스의 Vault 실사용"]
    end
    style OK fill:#d5f5e3,stroke:#1e8449
    style WARN fill:#fdebd0,stroke:#b9770e
    style FAIL fill:#fadbd8,stroke:#c0392b
    style NM fill:#f4f6f6,stroke:#7f8c8d,stroke-dasharray: 5 5
```

**Figure 1** — 정확성·보안·관측 체인과 PG·WAS 복구(초록), 부분 확인(주황), Gate 5 실패(빨강)는 숨기지 않았다. 회색 점선은 유효한 측정이 없는 항목이다. 출처: [`PROGRESS.md`](../PROGRESS.md) §1·§3-7·§3-8-2·§3-8-3.

아래 Table 1 에 정리했다.

**Table 1** — 핵심 수치: 목표, 실측, 조건과 한계 (출처: [`PROGRESS.md`](../PROGRESS.md) §3 · §3-7 · §3-8 · §3-8-2). 앱 버전을 명시하지 않은 값은 해당 행의 출처 문서를 따른다

| 항목 | 목표/설정 | 실측 | 조건 · 한계 | 증빙 |
|---|---|---|---|---|
| 단위 테스트 | 100% | **52 / 52** (실패 0 · 오류 0) | 앱 0.2.5, Gate 2 재검증에서 `--rerun-tasks --no-build-cache` 독립 재현. (0.1.x 때는 35/35) | [`PROGRESS.md`](../PROGRESS.md) §3-1-1 |
| 통합·동시성 테스트 | 100% | **98 / 98** (실패 0 · 오류 0) | 앱 0.2.5, Testcontainers, 저장소 1대·프로세스 무사망 조건. (0.1.x 때는 23/23, 1차 17/23 → 수정 후) | [`PROGRESS.md`](../PROGRESS.md) §3-1-1 |
| 재고 경합 | 초과판매 0 | **정확히 40 성공, 잔여 0** | 100스레드 / 재고 40, 저장소가 죽지 않는 조건 | 〃 |
| 클러스터 동시 주문 (dev) | 초과판매 0 | **초과판매 0**, 201×20 · 409×5 · **503×35** | 재고 20 / 주문 60건. 정합성 확인용이며 처리량 아님 | [gate2](../docs/evidence/phase2/gate2/) |
| Trivy (서비스 이미지 7개) | CRITICAL 0 | **CRITICAL 0 · HIGH 0** (0.2.5, Gate 2 재검증) | Spring Boot 4.0.10 / Framework 7.0.11 마이그레이션 후. 이전(0.1.x) CRITICAL 4~8 → 2(합계 14). **사이드카**: `nginx-edge` CRITICAL 0 / HIGH 26, `nginx-prometheus-exporter:1.5.3` CRITICAL 0 / HIGH 8 — HIGH 는 남아 있다 | [`PROGRESS.md`](../PROGRESS.md) §3-1-1 · [trivy(이전)](../docs/evidence/phase2/trivy/) |
| 카나리 자동 롤백 | < 60 s | **8.4 ~ 14.3 s** (0.2.5 재측정, 지연 주입 300·450·700 ms, n=5) | **카나리 Ready 이후 주입에 한정**(Ready 이전은 progressDeadline 180 s 경로로 미시험, 최대 약 180 s). 판정식 불변·분석 주기만 변경(TS-073). 이전 0.1.x: 20.2 ~ 21.9 s(6회, 불량 유형 1종) | [`e2-canary-delay-v2/`](../sre/reports/e2-canary-delay-v2/) · [cicd(이전)](../docs/evidence/phase3/cicd/) |
| Gatekeeper 거부 | 100% | **5종 중 5종** (Gatekeeper 4 · PodSecurity 1) | `ticketing` NS 강제, 웹훅 `failurePolicy: Ignore` | [secops](../docs/evidence/phase3/secops/) |
| 네트워크 정책 허용/차단 | — | **18 / 18** (dev, prod) | 정책 9개씩, Ingress + Egress + kube-dns :53 | 〃 |
| 5-Pillar 트레이스 연결 | 100% | **prod 201 주문 표본 40 / 40 연결**, 부하 02 에서 1,000 / 1,000 연결(0.2.4) | Gate 4 재검증. 앱 0.2.3 에서 Kafka 경계 단절 수정(TS-065·068·111). 이전(0.1.x)은 Kafka 이후 별도 trace(TS-042) | [`PROGRESS.md`](../PROGRESS.md) §3-3-1 |
| Read 처리량 · p95 | 2,000~5,000+ RPS · p95 < 50 ms | **p95 목표 미달**: 1,000 RPS 는 503 0.24% 로 통과. **2,000 RPS(12-05 와 같은 옵션, 0.2.7 + 합의안): 503 0 / 321,761(0.00%) · dropped 4 · p95 중앙값 90.2 ms** (12-05: 503 37.28% · dropped 17,772 · p95 2,630.6 ms). **3,500 RPS: 503 43,411 / 563,332 (7.71%) · p95 1,048.4 ms**(첫 유효 측정). 5,000 RPS 미실행 | 분산 생성기, **조건마다 1회**(3,500 은 44파드, 2,000 은 25파드). 같은 설정에서도 파드 나이 3분 vs 1시간이 503 13.84% vs 3.56% 라 잡음 폭이 크다. 변경 4개를 묶어 적용해 개별 기여는 prod 에서 분리하지 않았다(Figure 31) | [`01-read-spike-ts129/`](../sre/reports/01-read-spike-ts129/README.md) · [`01-read-spike-0.2.7/`](../sre/reports/01-read-spike-0.2.7/README.md) · [`01-read-spike-after-ts124/`](../sre/reports/01-read-spike-after-ts124/README.md) |
| 캐시 적중률 | > 95% | **1.0000** (v2 2,000 RPS 실행: hit_delta 299,089 · miss_delta 7) | 시험 중 catalog 파드가 3 → 8 로 늘어 카운터 비교 신뢰도 낮음(스크립트 WARN). 1회 | [`cache-ratio.txt`](../sre/reports/01-read-spike-after-ts124/run-2000rps-25pods-v2/cache-ratio.txt) |
| 선착순 주문 Write | 500~1,000+ TPS | **49.3 TPS(호스트 k6, 500 VU · 재고 1,000) / 87.2 TPS(분산 20파드, 800 VU · 재고 20,000) — 목표 미달** | 앱 0.2.6·주문 풀 15. 병목은 PG 커밋 경로(WAL 쓰기 + 동기복제 ACK, TS-125 — 동기복제 유지 결정으로 미변경). 단일 실행. 이전: 0.2.5 48.5 TPS, 0.1.x 12.15 TPS(bulkhead 25) | [`02-after-pool15/`](../sre/reports/02-after-pool15/) · [`02-flash-sale/`](../sre/reports/02-flash-sale/)(0.1.x) |
| 부하 중 초과판매 / 중복결제 / 원장 오차 | 0 / 0 / 0 | **0 / 0 / 0.00** (0.2.5 02, 검증자 직접 재실행 100 VU · 재고 200 포함; 0.2.6 분산 20,000건도 동일) | 0.1.x 에서는 Redis 페일오버(E4d)에서만 초과판매 **214**였고 0.2.5 E4d 는 PAID 600/600 ×2 · 초과판매 0. 0.2.6 partition1 은 I3 직후 +12 → hold 만료 후 0 | [`PROGRESS.md`](../PROGRESS.md) §3-7·§3-8-2 · [`analysis-post-expiry.md`](../sre/reports/e4-redis-kill-v6/partition1/analysis-post-expiry.md) |
| CNPG primary 승격 MTTR | < 30 s | **0.2.7: 쓰기 중단 27.4 / 27.0 / 29.8 s** (n=3, 조회·대기열 중단 없음, rw 엔드포인트 전환 T0+25.60~26.00 s). **0.1.x: 23.3 / 24.5 / 24.0 s** (평균 23.9, 승격 21.9~22.3 s). WAS kill(E1, 0.2.0)은 Ready 복귀 5.59 s(유휴) / 8.18 s(부하) | 0.2.7 이 0.1.x 보다 3~4 s 길다 — **이유는 조사하지 않았다**(동기복제 설정·풀 크기 6→15 등 그 사이 바뀐 것이 여럿). 컨트롤 플레인 생존 조건(한계 9), 동기 복제(any 1), 프로브 해상도 1 s. 0.1.x 는 201 응답 148건 유실 0 | [`e3-cnpg-kill-0.2.7/`](../sre/reports/e3-cnpg-kill-0.2.7/README.md) · [`e3-cnpg-kill/`](../sre/reports/e3-cnpg-kill/) (0.1.x) |
| Redis 페일오버 중 초과판매 | 0 | **0.2.5: 0** (PAID 600/600 ×2, 승격 2.1~2.2 s). **이력 0.1.x: 214** (재고 600 → PAID 814) | `pod-failure 45s` 로 주입(pod-kill 아님), 60 VU. 0.2.6 에서 Redis `min-replicas-to-write 1` 적용 후 master kill 2회 초과판매 0 · I3 직후 +3 / +2 → hold 만료 후 0 | [`e4-redis-kill-v5/`](../sre/reports/e4-redis-kill-v5/) · [`e4-redis-kill-v6/`](../sre/reports/e4-redis-kill-v6/) · [`E4d(0.1.x)`](../sre/reports/e4-redis-kill/d-podfailure-600-oversell/) |
| 게이트웨이 503 원인 | (가설 P4) | **확증**: 도착이 25 를 넘은 파드는 정확히 25건만 통과, 초과분 503 (0.1.x) | 수준당 1회, nginx 로그가 남은 구간 60·100·150 에서 검증 | [`05-gateway-burst/`](../sre/reports/05-gateway-burst/) |
| 게이트웨이 수정 전후 (2,000 RPS, 12-06 오전·0.2.6) | 503 감소 | **503 37.28% → 24.18% → 7.04%**, dropped 17,772 → 5,599 → 0, OOMKilled 1 → 2 → 0 | 수정 = limit 1Gi·CPU 2·HPA max 8·힙 55%. 중간(v1)은 TS-126 으로 힙 설정이 적용되지 않은 값. 조건마다 1회(Figure 27). 이후 0.2.7 + 합의안에서 0건(위 Read 행) | [`01-read-spike-after-ts124/`](../sre/reports/01-read-spike-after-ts124/README.md) |
| HPA 연쇄 03 (분산 40파드, 400→3,200 RPS) | 연쇄 확장 입증 | **503 20.80% → 3.36%** (233,827 / 1,123,995 → 37,838 / 1,125,640), p95 중앙값 770.2 → 357.0 ms, 정합성 PASS. 확장: gateway 4→8 · queue 3→4. catalog 4 유지 · 쓰기 서비스 확장 없음 → **연쇄는 부분 입증** | 12-05 와 같은 옵션(`STEPS=400,800,1600,2400,3200 … PRE_VUS=20 MAX_VUS=150`), 1회. 1차 시도(12:56)는 옵션 누락으로 무효(TS-130) | [`03-hpa-ts129/`](../sre/reports/03-hpa-ts129/README.md) |

아래 Table 2 에 정리했다.

**Table 2** — Gate 0~5 결과 (출처: [`PROGRESS.md`](../PROGRESS.md) §1·§3-8-2)

| Gate | 범위 | 결과 | 남은 것 |
|---|---|---|---|
| 0 | 클러스터 구축 | **PASS** | kubectl 클라이언트 v1.32.1 ↔ 서버 v1.35.11 차이, `shellcheck` 미설치 |
| 1 | 데이터·메시징 HA | **PASS** | 이후 확인: 페일오버(Phase 5), 백업 복원 114초 / 125초(12-23) |
| 2 | 서비스 빌드·배포 | **PASS** (2026-12-05 재검증, 앱 0.2.5) — 직전 FAIL(Trivy CRITICAL 14) 해소 | 사이드카 HIGH 잔존(nginx-edge 26 · exporter 8) |
| 3 | DevSecOps · GitOps | **PASS** | Vault 서비스 연동·Istio mTLS·Keycloak 미수행 |
| 4 | 5-Pillar 관측 | **PASS** (2026-12-05 재검증) — 직전 FAIL(Tempo OOM, 트레이스 단절) 해소 | 알림 외부 발송 없음(수신자 `null`), Tempo 부하 검증은 약한 부하(최대 57.7 req/s) |
| 5 | 부하·카오스 | **FAIL** — 12-05, 12-06 오전, **12-06 오후 `gate-verifier` 재검증** 모두 원래 목표 기준 FAIL(원래 목표 유지). 오후 재검증: 문서와 원본 수치 불일치 0건, Gate 4 회귀 없음(0.2.7·에이전트 변경 후 주문 trace 60건 중 CONNECTED 54 · NO_PUBLISH 6 · BROKEN 0) | 쓰기 49~87 TPS vs 500~1,000(**FAIL 유지**, 동기복제 유지 사용자 결정) · 읽기 2,000 RPS 503 0건 · p95 중앙 90.2 ms vs < 50 ms(**미달**) · 3,500 RPS 503 7.71%(1회) · 5,000 미실행 · HPA 연쇄 부분(03: 503 3.36%). PASS: 초과판매 0·중복결제 0·원장 0.00 · E4d partition1 I3 만료 후 0 · MTTR(PG 27.0~33.1 s on 0.2.7, WAS 5.6~8.2 s) · 카나리 롤백. 결과는 [`sre/reports/`](../sre/reports/README.md) |

---

## 2. 시스템 개요

**결론**: 노트북 한 대에 3개 클러스터를 두고, 서비스·데이터는 `dev`·`prod`, 공용 도구(레지스트리·관측·ArgoCD·Vault)는 `platform` 에 한 번만 설치했다. 클러스터 사이는 VIP 가 막혀(TS-011) 전부 고정 NodePort 로 잇는다.

아래 Figure 2 이 이를 보여 준다.

```mermaid
flowchart TB
    CLIENT["호스트 / k6 / 브라우저"] -->|"HTTPS 30843"| EDGE
    subgraph PROD["prod 클러스터 (cp 1 + worker 3)"]
        EDGE["edge-gateway<br/>NGINX 사이드카 + Spring Cloud Gateway"] --> Q["queue-service"]
        EDGE --> CAT["catalog-search-service"]
        EDGE --> ORD["order-payment-service"]
        ORD --> INV["inventory-lock-service"]
        LED["settlement-ledger-service"]
        AUD["notification-audit-worker"]
        subgraph DATA["data NS"]
            PG[("PostgreSQL 3<br/>quorum 동기 2")]
            RD[("Redis 1+2 · Sentinel 3")]
            KF[("Kafka 3 브로커 KRaft")]
        end
        ORD -. "Outbox 릴레이" .-> KF
        KF -. "order.paid 등" .-> LED
        KF -. "order.paid 등" .-> AUD
        CAT --> PG
        INV --> RD
        ORD --> PG
        LED --> PG
    end
    subgraph DEVC["dev 클러스터 (cp 1 + worker 1)"]
        DEVS["동일 서비스 7개 · replicas 1<br/>+ 경량 data"]
    end
    subgraph PLAT["platform 클러스터 (cp 1 + worker 2)"]
        REG["이미지 레지스트리 30500"]
        BAK["S3 백업 스토어 30900"]
        OBS["Prometheus · Grafana 30300 · Loki<br/>Tempo · OTel Collector 30317 · Scouter 30610"]
        GITOPS["ArgoCD 30443 · Vault 30820"]
    end
    PROD -. "메트릭·로그·스팬 (NodePort)" .-> OBS
    DEVC -. "메트릭·로그·스팬 (NodePort)" .-> OBS
    PG -. "WAL · base backup" .-> BAK
    REG -. "이미지 pull" .-> PROD
    GITOPS -. "Sync · 동적 DB 계정" .-> PROD
    style PROD fill:#eaf2f8,stroke:#2e5c8a
    style PLAT fill:#f4f6f6,stroke:#7f8c8d
```

**Figure 2** — 접점은 모두 `platform-w1`(192.168.67.28)의 고정 NodePort 다. 노드 합계는 36 vCPU / 71GB, 호스트는 128GB([`CONTRACTS.md`](../CONTRACTS.md) §3~4, [`PROGRESS.md`](../PROGRESS.md) §2).

**실측 용량 (유휴, Gate 0)**: Kubernetes v1.35.11 · containerd 2.2.1 · Ubuntu 24.04.5 · Cilium 1.20.5(kube-proxy 대체), 노드 9/9 Ready, 비정상 파드 0. Allocatable 은 `platform` 10코어/약 17.99Gi, `dev` 6코어/약 12.31Gi, `prod` 20코어/약 37.37Gi. vCPU 는 2.25배 초과 할당이다. 증빙: [`docs/evidence/phase0/`](../docs/evidence/phase0/).

아래 Table 3 에 정리했다.

**Table 3** — 기술 스택 (아이콘은 [`docs/assets/icons/`](../docs/assets/icons/SOURCES.md)의 공식 자산 원본 그대로, 크기만 지정)

| 계층 | 기술 |
|---|---|
| 가상화 · OS | <img src="../docs/assets/icons/tart.png" height="28" alt="Tart"> Tart · <img src="../docs/assets/icons/ubuntu.png" height="28" alt="Ubuntu"> Ubuntu · <img src="../docs/assets/icons/containerd.png" height="28" alt="containerd"> containerd |
| 클러스터 · 구축 | <img src="../docs/assets/icons/kubernetes.png" height="28" alt="Kubernetes"> Kubernetes · <img src="../docs/assets/icons/cilium.png" height="28" alt="Cilium"> Cilium · <img src="../docs/assets/icons/ansible.png" height="28" alt="Ansible"> Ansible · <img src="../docs/assets/icons/terraform.png" height="28" alt="Terraform"> Terraform · <img src="../docs/assets/icons/helm.png" height="28" alt="Helm"> Helm |
| 데이터 · 메시징 | <img src="../docs/assets/icons/postgresql.png" height="28" alt="PostgreSQL"> PostgreSQL · <img src="../docs/assets/icons/cloudnativepg.png" height="28" alt="CloudNativePG"> CloudNativePG · <img src="../docs/assets/icons/redis.png" height="28" alt="Redis"> Redis · <img src="../docs/assets/icons/apache-kafka.png" height="28" alt="Apache Kafka"> Kafka · <img src="../docs/assets/icons/strimzi.png" height="28" alt="Strimzi"> Strimzi · SeaweedFS(S3 백업 스토어, 공식 아이콘 미확보 → 텍스트) |
| 서비스 · 빌드 | <img src="../docs/assets/icons/eclipse-temurin.png" height="28" alt="Java (Eclipse Temurin)"> Java 21 · Spring Boot 4.0.10 / Framework 7.0.11 (텍스트 라벨; 0.1.x 는 3.5.16) · <img src="../docs/assets/icons/gradle.png" height="28" alt="Gradle"> Gradle · <img src="../docs/assets/icons/testcontainers.png" height="28" alt="Testcontainers"> Testcontainers · <img src="../docs/assets/icons/nginx.png" height="28" alt="NGINX"> NGINX · <img src="../docs/assets/icons/docker.png" height="28" alt="Docker"> Docker |
| 보안 · GitOps | <img src="../docs/assets/icons/trivy.png" height="28" alt="Trivy"> Trivy · <img src="../docs/assets/icons/open-policy-agent.png" height="28" alt="Open Policy Agent"> Gatekeeper(OPA 아이콘 공용) · <img src="../docs/assets/icons/vault.png" height="28" alt="HashiCorp Vault"> Vault · <img src="../docs/assets/icons/argo.png" height="28" alt="Argo"> ArgoCD · Argo Rollouts |
| 관측 | <img src="../docs/assets/icons/prometheus.png" height="28" alt="Prometheus"> Prometheus · <img src="../docs/assets/icons/grafana.png" height="28" alt="Grafana"> Grafana · <img src="../docs/assets/icons/grafana-loki.png" height="28" alt="Grafana Loki"> Loki · <img src="../docs/assets/icons/grafana-tempo.png" height="28" alt="Grafana Tempo"> Tempo · <img src="../docs/assets/icons/opentelemetry.png" height="28" alt="OpenTelemetry"> OpenTelemetry · <img src="../docs/assets/icons/scouter.png" height="28" alt="Scouter APM"> Scouter · Hubble · Alloy(텍스트) |
| 부하 · 카오스 (Phase 5) | <img src="../docs/assets/icons/grafana-k6.png" height="28" alt="Grafana k6"> k6 · <img src="../docs/assets/icons/chaos-mesh.png" height="28" alt="Chaos Mesh"> Chaos Mesh 2.8.9 — k6 는 호스트 또는 클러스터 안 분산 생성기(파드별 IP)로 실행 |

<sub>모든 로고는 각 소유자의 상표이며 사용 사실을 지칭하는 용도로만 쓴다(후원·인증·제휴를 뜻하지 않음). Redis is a registered trademark of Redis Ltd. Any rights therein are reserved to Redis Ltd. Postgres, PostgreSQL and the Slonik Logo are trademarks or registered trademarks of the PostgreSQL Community Association of Canada, and used with their permission. Spring·Spring Boot·GitHub 로고는 상표 정책상 쓰지 않고 텍스트로 표기했다. 출처·라이선스: [`SOURCES.md`](../docs/assets/icons/SOURCES.md).</sub>

---

## 3. 네 가지 직무 관점의 증거

네 직무는 같은 시스템의 네 단면이다. 각 절은 결론 → 그림 → 실측 → 한계 순서다.

### 3.1 미들웨어 · 백엔드 — "주문 한 건"이 7개 서비스를 지나도 장부가 맞는다

**결론**: 재고 차감(Redis Lua)·멱등 키·Outbox·복식부기 원장으로 "초과판매 0 · 중복결제 0 · 장부 차이 0"을 **저장소가 죽지 않는 조건에서** 실측으로 확인했다. 저장소가 교체되는 순간과 서비스 사이의 경계는 코드 대조로 11개 한계를 찾았고, 측정이 끝난 뒤 개발 단계에서 일부를 고쳤다(한계 2·5 → TS-062·063, 한계 11 → Spring Boot 4; 현재 상태는 §6 Table 10).

아래 Figure 3 이 이를 보여 준다.

```mermaid
sequenceDiagram
    participant C as 클라이언트
    participant G as edge-gateway
    participant Q as queue-service
    participant O as order-payment
    participant I as inventory-lock
    participant K as Kafka
    participant L as ledger · audit
    C->>G: 대기열 입장
    G->>Q: 순번 · 입장 토큰 발급
    C->>G: 주문 (토큰 + Idempotency-Key)
    G->>O: 토큰 검증 후 전달
    O->>I: 재고 예약 (Redis Lua 원자 차감)
    O->>O: 결제 호출 (모의 결제기)
    O->>I: 예약 확정
    O->>O: 한 트랜잭션: 주문 + Outbox 행
    O-->>K: Outbox 릴레이 → order.paid
    K-->>L: 원장 분개(차변=대변) · 감사 기록
    Note over O,L: 실패 시 retry 토픽 → DLQ
```

**Figure 3** — 주문의 동기 구간(실선)과 Kafka 이후 비동기 구간(점선)이 나뉜다. 이 경계가 §3.3 의 트레이스 단절 위치와 같다. 흐름은 [`edudoc/04`](../edudoc/04-transaction-patterns.md)·[`known-limitations.md`](../docs/known-limitations.md) 의 코드 인용에 근거했다.

아래 Table 4 에 정리했다.

**Table 4** — 정확성 실측 (앞 6행은 2026-12-04 앱 0.1.x, 마지막 3행은 2026-12-05 앱 0.2.5. 출처: [`PROGRESS.md`](../PROGRESS.md) §3-1·§3-1-1·§3-7)

| 검증 | 결과 | 조건 · 한계 |
|---|---|---|
| 재고 경합 `InventoryConcurrencyIT` | 100스레드 / 재고 40 → **정확히 40 성공, 잔여 0** | 단일 Redis. 페일오버 중 아님 |
| 멱등 `OrderIdempotencyIT` | 동일 키 20 동시 → **주문 1건** | 모의 결제기의 멱등성은 프로세스 메모리 맵(한계 10) |
| 원장 `LedgerPostingIT` | 100건 대사 차이 **0** | 대사는 장부 DB 내부 두 표만 비교(한계 1) |
| E2E 스모크 `smoke.sh` | dev **38 PASS / 0 FAIL**, prod **38 PASS / 0 FAIL** | 이미지 `0.1.3` 다이제스트가 레지스트리·dev·prod 에서 일치 |
| 스모크 시점 대사 | dev 차변 = 대변 = 3,960,000, prod 1,760,000 (차이 0) | 주문 9건 / 4건의 소규모 |
| 클러스터 동시 주문 (dev) | 초과판매 0 · PAID 20 = 결제 20 = 분개 20 · 4,400,000 = 4,400,000 = 4,400,000 · 미발송 outbox 0 | **503 × 35** — 서킷브레이커 가용성 결함(원인은 이후 bulkhead 로 확증, TS-058 수정) |
| 테스트 전체 (0.2.5) | 단위 52 + 통합 98 = **150, 실패 0 · 오류 0** | Gate 2 재검증, `--rerun-tasks --no-build-cache`. 동시성 불변식 테스트에 assertion 완화·`@Disabled` 0 |
| 선착순 02 (0.2.5, 500 VU · 재고 1,000) | 201 = 1,000 = PAID 1,000 · **초과판매 0 · 중복결제 0 · 원장 차이 0.00** · PG deadlock 0 | 48.5 TPS(처리량은 목표 미달, Table 1). 검증자 직접 재실행(100 VU · 재고 200)도 PASS |
| prod 스모크·대사 (0.2.5) | `smoke.sh prod` RESULT PASS, 주문 37,900건 차변 = 대변 = 8,126,026,000, 차이 0 | 누적 부하 후 값이며 부하 종류가 섞여 있다 |

**한계**: 통합 테스트는 모두 단일 저장소 조건이라 한계 2·3·9(저장소 교체)와 4·5(프로세스 사망)를 구조적으로 못 본다([`known-limitations.md`](../docs/known-limitations.md) Figure L.1). 실제로 Phase 5 에서 한계 2(초과판매 214)와 5(15건)가 부하·장애 조건에서 재현됐다(§3.4, 이력 — 0.2.5 에서는 E4d 초과판매가 0 이 됐다).

### 3.2 DevOps · DevSecOps — 보안 게이트가 실제로 빌드를 막았다

**결론**: CI 가 Trivy 단계에서 **CRITICAL 14건으로 스스로 실패**하게 두었고(임계 완화·`.trivyignore` 없음), 정책(Gatekeeper·Cilium)과 점진 배포(Argo Rollouts)는 실제 위반·불량 배포로 시험했다. 2026-12-04(앱 0.1.x)에는 공급망 CRITICAL 이 0 이 아니었으나, **Spring Boot 4 마이그레이션 후 2026-12-05 재검증에서 서비스 이미지 7개 CRITICAL 0 · HIGH 0** 이 됐다(Gate 2 PASS). 아래 Figure 4~6 은 2026-12-04 시점의 기록이다.

아래 Figure 4 이 이를 보여 준다.

```mermaid
flowchart LR
    SRC["소스"] --> LINT["lint"] --> BUILD["build · 단위 35 PASS"] --> TEST["통합 23 PASS"] --> IMG["이미지 7 PASS"]
    IMG --> TRIVY{"Trivy 게이트<br/>CRITICAL 0 ?"}
    TRIVY -->|"CRITICAL 14 → FAIL"| STOP["push · propose 미실행<br/>(의도된 동작)"]
    TRIVY -. "통과 시" .-> ARGO["ArgoCD 수동 Sync"]
    ARGO --> GK["위반 5/5 거부 (GK 4 · PSA 1)<br/>+ Cilium 18/18"]
    GK --> RO["Rollout 카나리 20→50→100%"]
    RO --> AN{"분석 통과?"}
    AN -->|"아니오"| RB["자동 abort 20.2~21.9 s"]
    AN -->|"예"| PROMO["승격 87.4 s · 93.8 s"]
    style TRIVY fill:#fadbd8,stroke:#c0392b
    style STOP fill:#fadbd8,stroke:#c0392b
    style RB fill:#d5f5e3,stroke:#1e8449
    style PROMO fill:#d5f5e3,stroke:#1e8449
    style ARGO stroke-dasharray: 5 5
```

**Figure 4** — 파이프라인은 Trivy 에서 멈춘다(빨강). 그 뒤 단계(점선)는 CI 가 아니라 클러스터에서 별도로 실증했다. 근거: [`infra/cicd/README.md`](../infra/cicd/README.md), `pipeline-run2-dry-run-FAILED-trivy.log`.

![Trivy 3회 스캔 변화](./figures/chart-trivy.png)

**Figure 5** — 패치 가능한 라이브러리를 BOM 재정의로 올려 HIGH 는 0 이 됐지만 CRITICAL 2(이미지당)는 Spring Framework 6.2.19 에서 막혀 남았다. 데이터: [TS-007](../docs/troubleshooting/README.md#ts-007--trivy-critical-공급망), 증빙 [`trivy/`](../docs/evidence/phase2/trivy/).

![카나리 자동 롤백 5회](./figures/chart-rollback.png)

**Figure 6** — 응답 지연(300·450·700 ms)을 넣은 카나리를 5회 모두 8.4~14.3초에 자동으로 중단했다(0.2.5, 목표 60초). 카나리가 Ready 된 뒤 주입한 경우만 쟀다. 데이터: [`e2-canary-delay-v2/`](../sre/reports/e2-canary-delay-v2/). 이력: 0.1.x 에서 "기동은 되나 API 404" 불량은 배포부터 20.2~21.9초(6회)였다. 불량 유형과 측정 시작점이 달라 두 값을 비교해 "줄였다"고 하지 않는다([`PROGRESS.md`](../PROGRESS.md) §3-2).

> **갱신 (2026-12-05, 앱 0.2.5)**: Figure 4 의 Trivy 게이트는 0.2.x 에서 서비스 이미지 CRITICAL 0 · HIGH 0 으로 통과 조건을 만족한다(Gate 2 검증자 실행). 0.2.7 로 파이프라인을 다시 돌린 결과는 dry-run PASS(301 s, push 단계 제외)다([`pipeline.console`](../docs/evidence/phase5-0.2.7/pipeline.console)). 이후 2026-12-22 재스캔에서 새 CRITICAL 1건(Tomcat)이 나와 0.2.9 에서 고쳤다(TS-133). 원본: [`PROGRESS.md`](../PROGRESS.md) §3-1-1·§3-7.

아래 Table 5 에 정리했다.

**Table 5** — 보안·GitOps 실측 (출처: [`PROGRESS.md`](../PROGRESS.md) §3-2)

| 항목 | 실측 | 한계 · 타협 |
|---|---|---|
| Terraform | `fmt`·`validate` 통과, apply 24 리소스, 재 plan "No changes" | — |
| Gatekeeper (prod) | 템플릿 3 · 제약 6. `ticketing`(deny) 위반 0, 위반 매니페스트 5종 전부 거부(Gatekeeper 4 · PodSecurity 1, TS-024) · 정상 1종 통과 | `data`(dryrun) 위반 12 = Strimzi Kafka 라벨(TS-016). 웹훅 `failurePolicy: Ignore` |
| CiliumNetworkPolicy | dev 9 · prod 9 (Ingress + Egress + `kube-dns :53`), 허용/차단 **18 / 18**, 실제 파드에서 외부 `1.1.1.1:443`·타 서비스 직접 호출 차단, Hubble `Policy denied DROPPED` 관측 | `data` NS 정책도 dev·prod 에 적용(TS-090) |
| Trivy Operator | 서비스 이미지 7종 각 CRITICAL 2 / HIGH 0 (로컬 스캔과 일치) | (0.1.x) nginx 사이드카 CRITICAL 3 / HIGH 33, curl 프로브 이미지 CRITICAL 5 / HIGH 16(TS-027). **0.2.5 재검증: nginx-edge CRITICAL 0 / HIGH 26, exporter 1.5.3 CRITICAL 0 / HIGH 8, curl 프로브 이미지는 재스캔 기록 없음** |
| Vault | 동적 DB 계정 → SELECT 성공 · INSERT 거부(RO) → revoke·TTL 만료 후 접속 실패 | 대상은 `catalog` DB 1개. **서비스의 Vault 실사용 미수행.** unseal 키·root 토큰을 한 파일(git 제외)에 보관 |
| 카나리 롤백 | 분석 실패 감지 → 복귀 0.8~1.6 s, 그동안 게이트웨이 1 req/s 실패 응답 0. 정상 승격 87.4 / 93.8 s (비-200 0) | 분할은 파드 수 비율, 분석은 Prometheus 가 아닌 job 프로브 |
| ArgoCD | `ticketing-dev`·`ticketing-prod` Synced & Healthy | 소스는 **클러스터 내부 임시 Git**, GitHub Sync 미수행. 수동 Sync, HTTP 30080 개방 |

**한계**: Istio mTLS·Keycloak 은 수행하지 않았다. 서비스 이미지 CRITICAL 0 은 Spring Boot 4 마이그레이션 후 달성했고(Gate 2), 사이드카 HIGH 는 남아 있다.

### 3.3 관측 — 주문 한 건을 다섯 신호로 따라가 보았고, 어디서 끊기는지 찾았다

**결론**: Gate 4 는 2026-12-05 재검증에서 **PASS** 다. 앱 0.2.3 에서 Kafka 경계 trace 단절(TS-042)을 고쳐 prod 201 주문 표본 **40 / 40 이 끝까지 연결**됐고, 대시보드 쿼리 107개는 빈 결과 0 · 오류 0, 알림 규칙은 58개다. 아래 Figure 7~16 은 **2026-12-04 의 첫 측정(Kafka 이후가 끊긴 상태)** 이며, 실패했던 모습을 남기기 위해 그대로 두었다. 당시에는 동기 구간만 Tempo·Prometheus(exemplar)·Scouter 로 연결됐고, Kafka 이후는 별도 trace, Loki 는 부분, Hubble 은 시간창 상관만 됐다.

아래 Figure 7 이 이를 보여 준다.

```mermaid
flowchart TB
    ORDER(["주문 1건<br/>trace_id 890647c4…"])
    ORDER --> T1["Tempo 동기 구간<br/>32~36 스팬 · 3 서비스"]
    ORDER --> T2["Tempo Kafka 이후<br/>별도 trace (OutboxRelay.poll 루트)"]
    ORDER --> LK["Loki<br/>부분 · 2~5줄"]
    ORDER --> PM["Prometheus<br/>exemplar 22~27"]
    ORDER --> SC["Scouter XLog 6건<br/>traceparent 문자열 매칭"]
    ORDER --> HB["Hubble<br/>시간창 · 워크로드 상관만 (L7 0)"]
    style T1 fill:#d5f5e3,stroke:#1e8449
    style PM fill:#d5f5e3,stroke:#1e8449
    style SC fill:#d5f5e3,stroke:#1e8449
    style T2 fill:#fadbd8,stroke:#c0392b
    style LK fill:#fdebd0,stroke:#b9770e
    style HB fill:#fdebd0,stroke:#b9770e
```

**Figure 7** — 5개 신호 중 3개 연결(초록), 2개 부분(주황), Kafka 이후 trace 는 끊김(빨강). 구현 측 3건의 측정 요약이다([`PROGRESS.md`](../PROGRESS.md) §3-3, [TS-042](../docs/troubleshooting/README.md#ts-042--주문-trace-가-kafka-경계에서-끊김)). Tempo 가 죽어 있던 시점의 **검증자 재현**은 Tempo 안 됨 · Loki 부분(2줄) · exemplar 0 · Hubble 290 flow · Scouter 연결(6건)이었다.

아래 Figure 8 이 이를 보여 준다.

<img src="../docs/evidence/phase4/screenshots/explore-1-tempo-trace.png" width="820" alt="Grafana Explore Tempo 트레이스">

**Figure 8** — 주문 `POST orders`(201)가 edge-gateway → order-payment-service → inventory-lock-service 로 이어지는 단일 trace: 421.17 ms, 3 서비스, 36 스팬. 캡처: [`explore-1-tempo-trace.png`](../docs/evidence/phase4/screenshots/explore-1-tempo-trace.png), 시작 2026-12-04 15:07:42.850.

아래 Figure 9 이 이를 보여 준다.

<img src="../docs/evidence/phase4/screenshots/explore-3-loki-by-trace-id.png" width="820" alt="Grafana Explore Loki trace_id 조회">

**Figure 9** — 같은 `trace_id` 로 Loki 를 조회하면 edge nginx 접근 로그 2줄(`traceparent` 포함)이 나온다. 애플리케이션 로그가 아니라 **edge 의 2줄뿐**이라는 점이 "부분"의 실체다. 캡처: [`explore-3-loki-by-trace-id.png`](../docs/evidence/phase4/screenshots/explore-3-loki-by-trace-id.png).

아래 Figure 10 이 이를 보여 준다.

<img src="../docs/evidence/phase4/screenshots/explore-2-trace-to-logs.png" width="820" alt="Grafana Explore trace to logs 분할 화면">

**Figure 10** — Tempo 스팬에서 Loki 로 건너가는 분할 화면은 `{service_name="order-payment-service"} | trace_id="…"` 쿼리에 **"No logs found"** 를 돌려준다. 트레이스→로그 점프가 이 서비스에서는 동작하지 않았다는 실패 증거로 싣는다(원인은 이 캡처만으로는 확정할 수 없다). 캡처: [`explore-2-trace-to-logs.png`](../docs/evidence/phase4/screenshots/explore-2-trace-to-logs.png).

아래 Figure 11 이 이를 보여 준다.

<img src="../docs/evidence/phase4/screenshots/dashboard-1-red.png" width="760" alt="Grafana RED 대시보드">

**Figure 11** — RED 대시보드(prod, 최근 30분). 요청률·상태코드·p50/p95/p99·Top URI·서비스 그래프, 그리고 "SLO (목표값, 미검증)" 행을 갖는다. "5xx 오류율"·"에러율 1h" 패널은 `No data` 이고(5xx 시계열이 없다는 뜻이며 "오류 0 증명"으로 쓰지 않는다), 하단 Loki 패널에는 `sentinel: redis://… is down` WARN 이 보인다(O4, 기능 영향 미관찰). 캡처: [`dashboard-1-red.png`](../docs/evidence/phase4/screenshots/dashboard-1-red.png).

아래 Figure 12 이 이를 보여 준다.

<img src="../docs/evidence/phase4/screenshots/dashboard-3-business.png" width="760" alt="Grafana 비즈니스 대시보드">

**Figure 12** — 비즈니스 대시보드: 대기열·재고 예약·주문 결과·Outbox 미발송·Kafka lag·DLQ 적재량·서킷브레이커(G1 관찰)·nginx·Redis·PostgreSQL 복제 지연. DLQ 적재량은 12 에 고정돼 있고 이는 검증 스크립트 마커 잔여다(`KafkaDLQNotEmpty` 가 실제로 firing, O1·O5). 이 캡처의 서킷브레이커 패널은 해당 시각에 닫힘(0)이며 G1 재현이 아니다. 캡처: [`dashboard-3-business.png`](../docs/evidence/phase4/screenshots/dashboard-3-business.png).

아래 Figure 13 이 이를 보여 준다.

<img src="../docs/evidence/phase4/screenshots/dashboard-5-network.png" width="760" alt="Grafana Hubble 네트워크 대시보드">

**Figure 13** — Hubble 네트워크 대시보드: 창 안의 flow 는 FORWARDED 약 470 ops/s 대 DROPPED 약 0.03 ops/s(최대 2.05)이고 드롭 사유는 `STALE_OR_UNROUTABLE_IP` 가 주였다. DNS 패널은 L7 가시성이 없어 `No data`(TS-040 의 한계). 캡처: [`dashboard-5-network.png`](../docs/evidence/phase4/screenshots/dashboard-5-network.png).

아래 Figure 14 이 이를 보여 준다.

<img src="../docs/evidence/phase4/screenshots/dashboard-4-cluster.png" width="760" alt="Grafana 클러스터 대시보드">

**Figure 14** — 클러스터 대시보드: prod 워커의 메모리 **limits/Allocatable 이 마지막 값 105~116%(최대 143%)**(오버커밋)이고, prod-w1 의 requests 는 CPU 64%·메모리 67%(마지막 값)로 보인다. 오버커밋은 Gate 2 가 지적한 사실이다. Phase 5 의 02 부하 중에는 파드 재시작·OOM 증가가 없었고 노드 메모리(`kubectl top`) 최대는 prod-w1 55%·w2 49%·w3 52%·cp 78% 였다([`sre/reports/README.md`](../sre/reports/README.md) §3.2, 1회 실행). 캡처: [`dashboard-4-cluster.png`](../docs/evidence/phase4/screenshots/dashboard-4-cluster.png).

아래 Figure 15 이 이를 보여 준다.

<img src="../docs/evidence/phase4/screenshots/dashboard-2-jvm.png" width="760" alt="Grafana JVM 대시보드">

**Figure 15** — JVM 대시보드: 힙·메타스페이스·컨테이너 working set vs limit·GC 일시정지·스레드·HikariCP. 대기(pending) 커넥션은 모든 시리즈에서 0 이었다. 부하 상태의 값이 아니라 유휴에 가까운 30분이다. 캡처: [`dashboard-2-jvm.png`](../docs/evidence/phase4/screenshots/dashboard-2-jvm.png).

![에이전트 메모리](./figures/chart-agents-memory.png)

**Figure 16** — APM 에이전트 2종(OTel + Scouter) 적용 후 파드 메모리는 서비스별 평균 +80~+120 Mi 늘었다. `kubectl top` 단발 값이라 분산은 모른다. 데이터: [`prod-before.txt`](../docs/evidence/phase4/agents/prod-before.txt)(05:52:22Z) · [`prod-after.txt`](../docs/evidence/phase4/agents/prod-after.txt)(05:58:16Z). catalog 는 두 시점에 같은 파드라 비교에서 제외했다.

아래 Table 6 에 정리했다. (이전 판의 "쿼리 98개 · 빈 결과 5" 와 "규칙 45개"는 2026-12-04 값이라 **107 / 빈 0 · 규칙 58** 로 고쳤다.)

**Table 6** — 관측 실측 (출처: [`PROGRESS.md`](../PROGRESS.md) §3-3 · §3-3-1 Gate 4 재검증, 2026-12-05)

| 항목 | 실측 | 한계 |
|---|---|---|
| 수집 | prod: actuator 19 · edge nginx 3 · CNPG 3 · Redis 3 · Kafka 1 · Hubble 4 · kube-state-metrics 1, `up == 0` 0건. Loki 스트림 prod 96 · dev 6 | 검증자 확인 |
| 데이터소스 | 4개, `isDefault: true` 1개 | — |
| 대시보드 쿼리 | **107개 실행, 오류 0, 빈 결과 0** (`verify-dashboards.py prod`, 2026-12-05 검증자) | 이전(2026-12-04): 98개 실행 · 오류 0 · 빈 결과 5(게이트웨이 503 · DNS(L7 필요) · 5xx 오류율 ×2 · 에러율 1h) |
| 알림 규칙 | `promtool` 4파일 SUCCESS (25 + 16 + 6 + 11 = **58**), Prometheus 5그룹 health ≠ ok **0** (검증자) | 이전 45(39 + 자체 감시 6). 자체 감시 알림은 Tempo 가 죽은 상태에서 firing → AlertManager 도달까지 확인(2026-12-04). **외부 발송 없음**(수신자 `null`) |
| Kafka 경계 trace | 최근 1h prod `status=201` trace 40건 → **CONNECTED 40 / BROKEN 0**(예: 5서비스 49스팬, Kafka 스팬 11). 부하 02(0.2.4) 201 주문 1,000 / 1,000 CONNECTED | 검증자 무작위 40건 재실행 40/40. 게이트웨이 403 거절 trace 는 스크립트가 BROKEN 으로 표기(비차단) |
| JVM 에이전트 | 파드 메모리 +100~130 Mi(최대 459 Mi / limit 768 Mi~1 Gi), 기동 +3~4 s, 재시작·OOM 0 | 위 Figure 16 의 edge-gateway 는 +80 (§부록 B) |
| 실제 울리는 알림 (2026-12-04 시점) | `KafkaDLQNotEmpty` (prod `order.paid.dlq` 12건 · dev 16건) | 검증 스크립트 마커 잔여(원인 TS-122, 전용 토픽으로 분리) |
| Tempo | 2026-12-04: limit 1 Gi OOMKilled → 2 Gi + 소음 스팬 필터. **2026-12-05 Gate 4: limit 2 Gi, 클러스터 OOMKilled 0 · `tempo-0` restart 0(메모리 405Mi / 2Gi), `delete pod` 재시험 Ready +73 s · 이전 trace 조회 200** | 구현 측 TS-080: 15분 최대 580Mi, 삭제 후 32 s Ready(측정이 서로 달라 두 값을 모두 적음). Tempo 부하 검증은 약한 부하(최대 57.7 req/s) |

### 3.4 SRE — 정합성은 통과, 처리량 목표는 미달, 그 사이에서 병목이 계속 옮겨 갔다

**결론**: Phase 5 는 독립 검증을 두 번(2026-12-05, 12-06 오전) 받았고 둘 다 FAIL 이었으며, **12-06 오후 측정 뒤의 재검증도 FAIL 이다(원래 목표 기준)**. 사용자가 원래 목표를 유지하기로 했으므로 미달은 그대로 FAIL 로 둔다. **통과**: 초과판매 0 · 중복결제 0 · 원장 차이 0.00, E4d partition1 의 I3 가 hold 만료 후 0, MTTR(PG 0.2.7 27.0~29.8 s · 0.1.x 23~25 s, WAS 5.6~8.2 s), 카나리 롤백 8.4~14.3 s. **미달**: 쓰기 49~87 TPS(목표 500~1,000), 읽기 p95 < 50 ms(2,000 RPS 에서 90.2 ms), 5,000 RPS 미실행, HPA 연쇄는 부분 입증. **개선**: 읽기 2,000 RPS 503 37.28% → 0건, 3,500 RPS 는 첫 유효 측정 503 7.71%. 이 절은 §3.4.0(게이트웨이 수정, 오전) → §3.4.0b(L1 가설 오류와 토론, 오후) → §3.4.0c(HPA·MTTR·3,500) 순이고, 2026-12-04 초기 실행은 §3.4.1 에 이력으로 남겼다. 원본: [`PROGRESS.md`](../PROGRESS.md) §3-7·§3-8·§3-8-2·§3-8-3, [`sre/reports/README.md`](../sre/reports/README.md).

#### 3.4.0 게이트웨이 수정 전후 (TS-124 · TS-126, 2026-12-06 오전, 앱 0.2.6)

분산 생성기(파드별 IP, 429 0)로 읽기 부하를 올리자 1,000 RPS 는 통과(503 0.24%)했고 2,000 RPS 부터 실패했다. 백엔드 catalog 의 서버측 p95 는 88~132 ms 로 멀쩡했고, 게이트웨이 파드가 CPU limit 에 붙고 메모리 limit(768Mi)에서 OOMKilled 되며 서비스별 bulkhead 가 소진돼 `/fallback` 503 이 났다(TS-124). 수정(limit 1Gi · CPU 2 · HPA max 8 · 힙 55%)을 prod 에 배포해 같은 조건으로 재측정했다.

아래 Figure 27 이 이를 보여 준다.

```mermaid
flowchart LR
    A["이전 (limit 768Mi · 힙 75% · CPU 1)<br/>503 37.28% · dropped 17,772<br/>p95 중앙 2,630.6 ms · OOM 1"] -->|"1차 수정 배포<br/>limit 1Gi · 힙 55% 설정"| B["v1 — 힙 55% 가 적용되지 않음<br/>이미지 JDK_JAVA_OPTIONS(75%)가 우선 (TS-126)<br/>503 24.18% · dropped 5,599<br/>p95 중앙 5,863.3 ms · OOM 2"]
    B -->|"TS-126: 게이트웨이만<br/>JDK_JAVA_OPTIONS 덮어쓰기"| C["v2 — 힙 564Mi 실제 적용<br/>503 7.04% · dropped 0<br/>p95 중앙 1,097.1 ms · OOM 0"]
    C --> D["다음 병목: catalog-search<br/>HPA 8/8 · CPU 166% / 70%<br/>게이트웨이의 catalog bulkhead 가용 최소 0"]
    style A fill:#fadbd8,stroke:#c0392b
    style B fill:#fdebd0,stroke:#b9770e
    style C fill:#d5f5e3,stroke:#1e8449
    style D fill:#fdebd0,stroke:#b9770e
```

**Figure 27** — 2,000 RPS 읽기 부하에서 게이트웨이 수정의 전후. 가운데 v1 은 **수정이 의도대로 적용되지 않은 값**이다 — 설정은 55% 였으나 실제 힙은 768Mi(1Gi × 75%)였고 노드 dmesg 에 java anon-rss 1,037,576 kB 로 OOM kill 이 남았다. v2 에서 `MaxHeapSize = 591396864`(564Mi)로 확인했다. 출처: [`01-read-spike-after-ts124/README.md`](../sre/reports/01-read-spike-after-ts124/README.md), [TS-124](../docs/troubleshooting/README.md#ts-124--읽기-한계는-백엔드가-아니라-edge-gateway-2000-rps-에서-503-37-3500-rps-에서-oomkilled) 후속, [TS-126](../docs/troubleshooting/README.md#ts-126--이미지-jdk_java_options-가-매니페스트의-java_tool_options-힙-설정을-덮어씀-7개-서비스-공통).

아래 Figure 27a 가 같은 값을 막대로 보여 준다.

![TS-124/126 전후](./figures/chart-ts124-before-after.png)

**Figure 27a** — 2,000 RPS 의 503 비율(%), 파드 p95 중앙값(ms), 게이트웨이 OOMKilled(건). 데이터: [`01-read-spike-after-ts124/README.md`](../sre/reports/01-read-spike-after-ts124/README.md) 표(기준 = [`run-2000rps-25pods`](../sre/reports/01-read-spike-distributed/), v1 = `run-2000rps-25pods-heap75-effective/`, v2 = `run-2000rps-25pods-v2/`), 값은 `figures/make_charts.py` 에 옮겨 적었다. **조건**: 분산 25파드, PEAK 2,000 RPS, START 100, WARM 30 · RAMP 60 · HOLD 120 s, 429 0, 시작 레플리카 catalog 3 · gateway 3, **조건마다 1회 실행**. 분산이 보이지 않는 단일 값이므로 개선 폭을 일반화하지 않는다. 생성기와 서버가 한 호스트를 나눠 쓰는 환경이다.

아래 Table 7a 에 정리했다.

**Table 7a** — 게이트웨이 수정 내용과 효과 (출처: [TS-124](../docs/troubleshooting/README.md#ts-124--읽기-한계는-백엔드가-아니라-edge-gateway-2000-rps-에서-503-37-3500-rps-에서-oomkilled) 후속 표 · [`01-read-spike-after-ts124/`](../sre/reports/01-read-spike-after-ts124/README.md))

| 항목 | 이전 | 수정 후 |
|---|---|---|
| 메모리 request / limit | 512Mi / 768Mi | 768Mi / 1Gi |
| 힙 설정 | MaxRAMPercentage 75 | 55 (+ `MaxDirectMemorySize=128m`, `ReservedCodeCacheSize=96m`). **실효 `MaxHeapSize = 591,396,864`(TS-126 수정 후 확인)** |
| CPU request / limit | 250m / 1 | 300m / 2 |
| HPA max | 6 | 8 |
| 2,000 RPS 503 · dropped | 113,338 / 303,996 (37.28%) · 17,772 | 22,648 / 321,753 (**7.04%**) · **0** |
| 파드 p95 · p99 중앙값 | 2,630.6 · 3,357.9 ms | 1,097.1 · 1,759.0 ms |
| 게이트웨이 OOMKilled · 파드 메모리 최대 | 1 · 705Mi | **0** · 701Mi |
| 3,500 RPS | 503 13.1% · dropped 216,540(VU 고갈) · OOM 3 (수정 전) | **측정 없음** — 1차 k6 파드 OOM, 2차 노드 OOM(TS-127, §4.9) |

**한계**: 남은 503 7.04% 는 catalog 계층에서 생긴다(HPA 8/8 · CPU 166%/70%). 목표(p95 < 50 ms)에는 약 22배(1,097 / 50) 못 미쳤다. TS-126 은 다른 6개 서비스에도 같은 구조였고(값이 우연히 같아 영향은 없었다), **0.2.7 에서 7개 서비스 모두 Dockerfile 템플릿에서 근본 수정**했다 — `JDK_JAVA_OPTIONS` 에는 egd·attach 플래그만 남기고 힙 플래그는 매니페스트(`JAVA_TOOL_OPTIONS`)가 정한다(dev 에서 적용 확인). 이후 단계는 아래 §3.4.0b 다.

#### 3.4.0b 가설 오류와 서브에이전트 토론 (TS-128 → TS-129, 2026-12-06 오후, 앱 0.2.7)

**결론**: 메인 세션이 세운 가설("catalog 적중 경로의 JSON 변환이 CPU 를 먹는다 → L1 캐시")은 **로컬에서는 맞았고 prod 에서는 틀렸다.** 로컬(응답 15,467 B)에서 L1 은 히트당 CPU 를 약 0.30 → 0.12 ms 로 줄였고 p95 < 50 ms 를 지키는 최대 RPS 를 약 2,500 → 6,000 으로 올렸다. 그러나 prod 목록 응답은 **376 B**(이벤트 3개)뿐이라 줄일 비용이 애초에 작았다. 0.2.7 배포 후 2,000 RPS 의 503 은 7.04% → **13.84%**, catalog CPU/요청은 약 1.2 ms 로 그대로였다(L1 은 정상 동작: hit 277,138 중 L1 269,169 = 97%). 응답 크기를 `curl -w %{size_download}` 한 번으로 확인하지 않은 작업자 실수다. 이 막다른 지점에서 사용자 지시에 따라 **서브에이전트 세 명(backend · observability · infra)이 2라운드 토론**을 했다. 서브에이전트끼리는 서로 호출할 수 없으므로 메인 세션이 각 안을 전달해 반론을 받았다.

아래 Figure 30 이 흐름을 보여 준다.

```mermaid
flowchart LR
  A["가설 (메인 세션)<br/>catalog 적중 경로의 JSON 변환이 CPU<br/>→ L1 캐시 0.2.7"] -->|"prod 응답 376 B<br/>503 7.04% → 13.84%"| B["가설 기각 (TS-129)<br/>요청당 CPU 약 1.2 ms 그대로"]
  B --> R1
  subgraph R1["1라운드: 세 서브에이전트의 독립안 (전부 추정)"]
    C1["backend<br/>javaagent 2개가 약 1 ms (추정)"]
    C2["observability<br/>텔레메트리 15~35% (추정)<br/>CFS 스로틀링 catalog 최대 53%"]
    C3["infra<br/>램프 용량 공백 · 연결 수명<br/>최소 6+6 제안"]
  end
  R1 --> R2["2라운드: 반론 교환<br/>infra 6+6 → 4+4 (노드 메모리 불가)<br/>backend '약 1 ms' → '비중 미측정'<br/>observability '<0.4 ms' → '0.3~0.8 ms 추정'"]
  R2 --> D["결론: 추정을 믿지 않고<br/>dev A/B 로 CPU/요청 분해<br/>채택 = 잡음 초과 + 15% 이상 감소"]
  D --> E["dev 실측<br/>에이전트 둘 다 끔: catalog −40.5% · gateway −25.7%<br/>샘플러 5% · nginx 로그 · 히스토그램: 효과 없음"]
  E --> F["prod 적용 → 2,000 RPS<br/>503 37.28% → 0 요청 (0.00%)"]
  style A fill:#fdebd0,stroke:#b9770e
  style B fill:#fadbd8,stroke:#c0392b
  style D fill:#d6eaf8,stroke:#2e86c1
  style E fill:#d5f5e3,stroke:#1e8449
  style F fill:#d5f5e3,stroke:#1e8449
```

**Figure 30** — L1 가설 기각에서 토론, dev A/B, prod 적용까지의 흐름. 세 서브에이전트의 1라운드 안은 모두 **추정**이었고(비중이 "약 1 ms" 대 "0.4 ms 미만"으로 갈렸다), 2라운드에서 각자 한 줄씩 물러서 "측정으로 정한다"에 합의했다. 게이트웨이 CFS 스로틀링 원인설은 실측 0~9% 로 철회됐고 infra 의 최소 6+6 파드는 노드 메모리에 맞지 않아 4+4 로 줄었다. 출처: [`ts129-evidence.md`](../docs/reports/debates/ts129-evidence.md) · [`ts129-round1.md`](../docs/reports/debates/ts129-round1.md) · [`ts129-round2-decision.md`](../docs/reports/debates/ts129-round2-decision.md) · [`01-read-spike-0.2.7/`](../sre/reports/01-read-spike-0.2.7/README.md) · [TS-129](../docs/troubleshooting/README.md#ts-129--catalog-l1-캐시027는-prod-에서-효과-없음-응답이-376-b-라-가설이-틀렸다--서브에이전트-토론으로-방향-재설정).

아래 Table 7b 에 dev A/B 결과를 정리했다.

**Table 7b** — dev A/B: 요청당 CPU 의 출처 (파드 1개, 평탄 504 rps, 변형마다 새 파드, 기준선 2회로 잡음 폭 측정. 출처: [`ts129-dev-ab-20261206/`](../sre/reports/ts129-dev-ab-20261206/README.md))

| 변형 | catalog ms/req | gateway JVM ms/req | 판정 (15% 이상 감소 **그리고** 잡음 초과) |
|---|---|---|---|
| 기준선 V0a / V0b | 0.371 / 0.369 | 1.031 / 1.071 | 잡음: catalog 0.002 · gateway 0.040 |
| **에이전트 둘 다 끔** (V1) | **0.220 (−40.5%)** | **0.781 (−25.7%)** | catalog·gateway 해당 |
| **OTel 만, Scouter 제거** (V3) | **0.252 (−31.9%)** | 0.952 (−9.4%) | catalog 만 해당 |
| 샘플러 5% (V2) | 0.357 (−3.5%) | 1.098 (+4.5%) | 해당 없음 |
| nginx 접근 로그 끔 (V5) | 0.355 (−4.1%) | 0.972 (−7.5%) | 해당 없음 |
| 히스토그램 끔 (V6) | 0.363 (−1.9%) | 1.038 (−1.2%) | 해당 없음 |
| 레이트리미터 끔 (V4) | 건너뜀 | | 코드 변경 없이는 불가 |

**한계 (검증자 지적 반영)**: ① Scouter 제거의 dev 근거는 **catalog 에만** 15% 규칙을 통과한다(OTel 만 남김 −31.9%). **게이트웨이는 OTel 만 남기면 −9.4% 로 규칙 미달**이고 −25.7% 는 에이전트 둘을 모두 끈 값이다 — 그럼에도 gateway 에서도 Scouter 를 뺀 것은 이 표의 근거를 넘어선 결정이다. ② prod 의 개선은 같이 묶어 적용한 용량·연결 변경(min 4+4, scaleUp, requests·목표, 풀 수명)과 **교란**돼 있어 Scouter 제거만의 효과로 읽으면 안 된다. 이 표는 비중만 말한다. dev 절대값(catalog 0.37 ms)은 prod 실측(약 1.2 ms/req, 게이트웨이 파드 약 3.4 ms/req)보다 훨씬 낮고, 조건이 다르다(파드 1개 · 정상 상태 · 한도의 38% 이하 사용). 기준선 3회, 나머지 변형은 **1회씩**이라 게이트웨이의 5~10% 차이(V3 −9.4%, V5 −7.5%)는 단정할 수 없다. 에이전트 export 가 수신 측까지 닿았는지는 확인하지 않았다.

**prod 에 적용한 것** (토론 결론, [`ts129-round2-decision.md`](../docs/reports/debates/ts129-round2-decision.md)): ① gateway·catalog 에서 **Scouter 에이전트 제외**(OTel 만) ② HPA min 3→4(gateway·catalog), scaleUp 15초마다 최대 4파드 ③ catalog requests 250m → 500m · HPA 목표 70% → 50% ④ SCG 풀 max-life-time 60s · max-idle-time 20s. **치른 대가(trade-off)**: gateway·catalog 는 prod 에서 Scouter XLog 가 없다. OTel trace 는 100% 유지되고 나머지 5개 서비스는 두 에이전트를 그대로 쓴다. 변경 4개를 묶어 적용했으므로 어느 것이 얼마나 기여했는지는 prod 에서 분리하지 않았다.

아래 Figure 31 이 2,000 RPS 503 비율의 경과를 보여 준다.

![2,000 RPS 503 경과](./figures/chart-ts129-503.png)

**Figure 31** — prod 2,000 RPS 읽기 부하의 503 비율(막대)과 파드 p95 중앙값(막대 아래 숫자). 37.28 → 7.04 → 13.84 / 3.56 → 0.00 %. **조건**: 분산 25파드, 조건마다 1회 실행. 앞의 세 값 중 7.04%·13.84%·3.56% 는 `--set` 없이(VU 200/2,000) 실행됐고, 12-05 기준과 합의안 d 는 `--set PRE_VUS=20 MAX_VUS=150` 으로 실행돼 **d 만이 12-05 와 옵션까지 같다**(TS-130). 같은 설정의 13.84% 와 3.56% 는 파드 나이(약 3분 대 약 1시간)가 다르다. 합의안 b·c(VU 기본값)는 503 9건·53건(0.00%·0.02%), p95 81.2·104.5 ms 였고 b·c 의 p95 차이(81 대 105 ms)가 이 조건의 잡음 폭이다. 데이터: [`01-read-spike-ts129/README.md`](../sre/reports/01-read-spike-ts129/README.md) 표, [`01-read-spike-0.2.7/README.md`](../sre/reports/01-read-spike-0.2.7/README.md), [`01-read-spike-after-ts124/README.md`](../sre/reports/01-read-spike-after-ts124/README.md). 값은 `figures/make_charts.py` 에 옮겨 적었다.

아래 Table 7c 에 2,000 RPS 실행들을 정리했다.

**Table 7c** — 2,000 RPS 실행 (prod, 앱 0.2.7, 12-06. 출처: [`01-read-spike-ts129/README.md`](../sre/reports/01-read-spike-ts129/README.md))

| 실행 | 설정 | 503 | p95 / p99 중앙값 (ms) |
|---|---|---|---|
| 0.2.7 a (파드 나이 약 3분) | min 3+3, 에이전트 2개 | 44,539 / 321,751 (13.84%) | 833.1 / 1,979.4 |
| 0.2.7 b (파드 나이 약 1시간) | 같음 | 11,439 / 321,751 (3.56%) | 468.5 / 1,499.0 |
| 합의안 a (워밍업, 판정 제외) | 아래 | 1,987 / 321,750 (0.62%) | 300.3 / 662.7 |
| 합의안 b | 합의안 | 9 / 321,750 (0.00%) | 81.2 / 142.0 |
| 합의안 c | 합의안 | 53 / 321,756 (0.02%) | 104.5 / 207.6 |
| **합의안 d (12-05 와 같은 옵션)** | 합의안 | **0 / 321,761 (0.00%)**, dropped 4 | **90.2 / 156.3** |
| 3,500 RPS (44파드, 1회) | 합의안 | 43,411 / 563,332 (7.71%), dropped 0 | 1,048.4 / 2,396.2 (gateway 4→8 max, catalog 4→7) |

**한계 · 미달**: **p95 < 50 ms 목표에는 여전히 못 미친다**(최선의 d 가 90.2 ms). 3,500 RPS 의 한계는 게이트웨이다(HPA max 8 도달, catalog bulkhead 가용 최소 0, 노드 prod-w2 메모리 84%). 이 환경에서 게이트웨이 max 를 더 올리는 것은 권하지 않는다. 3,500 은 1회라 잡음 폭을 모른다.

#### 3.4.0c HPA 연쇄 · PG kill MTTR · 3,500 RPS (앱 0.2.7, 2026-12-06 오후)

**결론**: HPA 03 의 503 은 **20.80% → 3.36%** 로 줄었지만 "연쇄"(읽기 → 쓰기 계층으로 확장이 번지는 것)는 **여전히 부분만** 보였다. 확장한 것은 gateway(4→8)와 queue(3→4)뿐이다. PG primary kill 의 쓰기 중단은 0.2.7 에서 **27.4 / 27.0 / 29.8 s** 로 0.1.x(23.3 / 24.5 / 24.0 s)보다 길어졌고 이유는 조사하지 않았다.

아래 Table 7d 에 정리했다.

**Table 7d** — 03 HPA 연쇄(12-05 대 12-06)와 E3 MTTR(0.1.x 대 0.2.7). 출처: [`03-hpa-ts129/`](../sre/reports/03-hpa-ts129/README.md) · [`e3-cnpg-kill-0.2.7/`](../sre/reports/e3-cnpg-kill-0.2.7/README.md) · [`e3-cnpg-kill/`](../sre/reports/e3-cnpg-kill/)

| 항목 | 12-05 (0.2.6 이전 설정) / 0.1.x | 12-06 (합의안) / 0.2.7 |
|---|---|---|
| 03 요청 / 503 | 1,123,995 / 233,827 (20.80%) | 1,125,640 / 37,838 (**3.36%**) |
| 03 p95 중앙값 · dropped | 770.2 ms · 2,170 | 357.0 ms · 1,144 |
| 03 gateway · queue · catalog | 3→6 (87 s) · 3→6 (87 s) · 3→8 (237 s) | 4→8 (228 s) · 3→4 (86 s) · 4→4 (확장 없음) |
| 03 inventory · order · settlement · notification | 확장 없음 | 확장 없음 |
| 03 정합성 | PASS | PASS (초과판매 0, 중복결제 0, ledger diff 0.00, 보존 delta 0) |
| E3 쓰기 중단 (3회) | 23.3 / 24.5 / 24.0 s (0.1.x) | **27.4 / 27.0 / 29.8 s** (0.2.7) |
| E3 조회·대기열 | 200 유지 | 중단 없음 |

**한계**: 03 은 쓰기 서비스를 확장시키려면 주문 비율을 올려야 하는데 그러면 PG 커밋 병목(TS-125)에 먼저 걸린다. 쓰기 계열 확장은 12-05 부하 02 분산 실행(inventory·order 3→8)에서 따로 관측됐다. 1차 시도(12:56)는 옵션 누락으로 무효다(TS-130, §4.10). 모든 값은 **1회 실행**이다. E3 는 컨트롤 플레인이 살아 있는 조건·프로브 해상도 1 s 이며 회차 사이 `verify.sh prod` PASS 를 확인하고 주입했다.

#### 3.4.1 초기 실행 (2026-12-04, 앱 0.1.x) — 이력

**결론(이력)**: Phase 5 를 **축소 실행**(2026-12-04 16:36~17:06)해 부하 2종(05 게이트웨이 버스트, 02 선착순)과 카오스 2종(E3 PG primary 종료, E4 Redis master 장애)을 실행했다. 가장 큰 결과는 (1) Redis 페일오버 중 **초과판매 214건 실제 발생**(0.2.5 에서 0), (2) PG 페일오버는 **목표 30초를 충족하고 유실 0**, (3) 게이트웨이 503 의 원인이 **bulkhead 초과분**으로 확증되어 성공 TPS 가 12.15(목표 500 미달)에 그친 것이다. 당시 읽기 스파이크·HPA·소크·E1·E2·E5·E6·PDB 는 실행하지 않았고 이후 0.2.x 에서 실행했다(Table 7). 원본: [`sre/reports/README.md`](../sre/reports/README.md).

아래 Figure 17 이 이를 보여 준다.

```mermaid
flowchart LR
    subgraph LOAD["부하"]
        L5["05 버스트 10~150 동시"] -->|"파드당 25 초과분 = 503"| G1["G1 확증"]
        L2["02 선착순 500 VU / 재고 1,000"] --> T["201 985 · 503 4,128 (72%)<br/>TPS 12.15 · 목표 미달"]
        L2 --> I0["초과판매 0 · 중복결제 0 · 장부차 0"]
        L2 --> F5["환불됐는데 좌석 팔림 15건"]
    end
    subgraph CHAOS["카오스 (Chaos Mesh 2.8.9 PodChaos)"]
        E3["E3 PG primary 종료 x3"] --> M["쓰기 중단 20.3 · 23.2 · 20.3 s<br/>유실 0"]
        E4a["E4a Redis 파드 kill"] --> N["승격 없음 · 초과판매 0"]
        E4d["E4d Redis pod-failure 45 s"] --> O["승격 T0+2.79 s<br/>재고 600 → PAID 814"]
    end
    subgraph NR["미실행"]
        X["01 읽기 · 03 HPA · 04 soak<br/>E1 · E2 · E5 · E6 · PDB"]
    end
    style G1 fill:#d5f5e3,stroke:#1e8449
    style T fill:#fdebd0,stroke:#b9770e
    style I0 fill:#d5f5e3,stroke:#1e8449
    style F5 fill:#fdebd0,stroke:#b9770e
    style M fill:#d5f5e3,stroke:#1e8449
    style O fill:#fadbd8,stroke:#c0392b
    style NR fill:#f4f6f6,stroke:#7f8c8d,stroke-dasharray: 5 5
```

**Figure 17** — Phase 5 초기 실행(0.1.x) 결과 지도. 초록은 합격, 주황은 목표 미달·부분 결함, 빨강은 불변식 위반이다. 점선은 실행하지 않은 것이다.

**게이트웨이 503 (부하 05).** 동시 수 10~40 에서 503 은 0 이고 60 에서 2, 100 에서 25, 150 에서 75(+inventory 503 12)였다. nginx 로그로 확인하면 도착이 25 를 넘은 파드(비-OPEN 5곳)는 **정확히 25건만 통과**하고 초과분이 즉시 503 이다. 구간 60 은 총 60 < 75 인데도 파드별 도착이 13/20/27 로 갈려 27 이 도착한 한 파드에서만 503 2건이 났다 — 기준은 총량이 아니라 **파드별** 동시 25 다. 150 수준에서는 거절이 서킷브레이커 실패로 집계되어(503(gw) 75 = failed 43 + not_permitted 32) 두 파드가 OPEN 됐다. 즉 서킷브레이커는 증폭기이고 트리거는 bulkhead 용량이다. 한계: 수준당 1회.

아래 Figure 17a 가 이를 보여 준다.

![게이트웨이 버스트](./figures/chart-gateway-burst.png)

**Figure 17a** — 동시 수준별 응답. 데이터: [`burst-levels.jsonl`](../sre/reports/05-gateway-burst/burst-levels.jsonl)(RUN `20261204T163720`), 수준당 1회·서로 다른 티켓.

**선착순 (부하 02).** 500 VU 가 약 10초 동안 입장한 뒤 **입장 토큰을 재사용해**(한계 8) VU 당 최대 3건을 주문했다(수요 1,500). 총 5,737 시도 중 201 은 985건 → 주문 구간(81.04 s) TPS **12.15**, 목표 500~1,000 **미달**. 503 게이트웨이 fallback 4,128건(72%)이 지배하고 429 가 352(주문)+3,735(대기열), SOLD_OUT 409 가 248이다. 호스트가 VM 9대와 부하를 같이 돌려 CPU idle 최저가 14.8% 였으므로 **TPS 12 를 서버 한계로 해석하지 않는다**(같은 설정의 서버 용량은 미측정). 정합성은 유지됐다: `oversell=0 duplicate_charge_rows=0 ledger_diff=0.00`, 응답을 못 받은 키 808개도 DB 에 중복 주문이 없었다. 다만 `INVENTORY_CONFIRM_FAILED` 15건이 I3·I4a·I4c·I4d 를 FAIL 시켰다 — 결제는 환불됐는데 재고는 확정된 **한계 5 가 부하에서 자연 발생**한 것이다(05: 7 · 02: 15 · E4a: 14 · E4b: 4 · E4c: 5 · E4d: 12).

**PostgreSQL primary 종료 (E3).** PodChaos pod-kill 을 3회, 1Hz 프로브로 쟀다.

아래 Figure 17b 가 이를 보여 준다.

![E3 MTTR](./figures/chart-e3-mttr.png)

**Figure 17b** — 쓰기 중단은 0.1.x 23.3 / 24.5 / 24.0 s(평균 23.9), 0.2.7 27.4 / 27.0 / 29.8 s(평균 28.1)다. 둘 다 목표 30 s 안이지만(최신 0.2.13 은 33.1 / 27.7 / 27.0 s 로 1회 초과) 0.2.7 이 평균 약 4.1 s 길고 이유는 조사하지 않았다. **조건**: 컨트롤 플레인이 살아 있을 때(한계 9, CP 장애는 미실행)·동기 복제 any 1·버전마다 n=3·프로브 해상도 1 s(쓰기 실패는 3 s 타임아웃)·첫 성공 응답을 받은 시각까지 셈(TS-144). 데이터: [`e3-cnpg-kill/`](../sre/reports/e3-cnpg-kill/), [`e3-cnpg-kill-0.2.7/`](../sre/reports/e3-cnpg-kill-0.2.7/). 같은 구간 읽기·대기열은 200 을 유지했다. **유실 0**(0.1.x): 201 로 응답한 프로브 주문 55+46+47=148건이 새 primary 에 전부 있다(소량 1Hz 쓰기 한정, 대량 쓰기 중 유실은 미측정). 타임라인 분기(TS-047)는 재현되지 않았다.

**Redis master 장애 (E4) — 가장 중요한 결과.**

아래 Figure 17c 가 이를 보여 준다.

![재고 대비 PAID](./figures/chart-oversell.png)

**Figure 17c** — Redis master 를 45초 멈춘 같은 조건에서 0.1.x 는 재고 600 에 PAID 814 로 **214건 초과**, 0.2.5 는 두 번 모두 600/600 으로 **초과 0** 이다. 데이터: [`E4d verify.txt`](../sre/reports/e4-redis-kill/d-podfailure-600-oversell/verify.txt), [`e4-redis-kill-v5/`](../sre/reports/e4-redis-kill-v5/) run1·run2. 정상 부하(02)는 0.1.x 에서도 재고 1,000 에 PAID 985 로 한도를 넘지 않았다.

E4d 는 60 VU x25, 재고 600, master `pod-failure 45s` 를 부하 시작 +12.2 s 에 주입했다. Sentinel 은 T0+2.79 s 에 redis-2 → redis-1 로 승격했고 PAID 814, DB sold 826 > total 600(I4b FAIL), 보존식 I3 +251 이었다. **초과판매된 주문도 원장에는 정확히 대응**했다(중복결제 0, 장부차 0.00) — 돈과 장부는 맞고 재고만 한도를 넘었다. 재고 3,000(E4b) 에서는 +204 가 보였으나 한도를 넘지 않았으니 재고 여유가 적을수록 초과판매로 바뀐다. 비교로 파드를 단순 kill 한 E4a 는 7초 만에 복귀해 승격이 일어나지 않았고 유실이 없었다. **한계·미규명**: 주입이 `pod-failure`(이미지 교체 45 s)이지 실제 노드·프로세스 장애와의 동등성은 가정이며, +204/+251 이 사라진 메커니즘(복제 지연 대 AOF)은 레플리카 offset 을 캡처하지 않아 확정하지 못했다. 표본은 승격 2회(b, d). 재연결(TS-051)은 이번에 재현되지 않았다. 한계 3(고립)은 NetworkChaos 미시험으로 미실행이다.

아래 Table 7 에 정리했다.

**Table 7** — SRE 관점 실측 (2026-12-05~06 기준, 출처: [`PROGRESS.md`](../PROGRESS.md) §3-7 · §3-8 · §3-8-2, [`sre/reports/README.md`](../sre/reports/README.md), 런북: [`sre/runbooks/`](../sre/runbooks/))

| 항목 | 결과 | 판정 · 조건 · 한계 |
|---|---|---|
| 02 선착순 쓰기 | 48.5 TPS(0.2.5) → 49.3(풀 15, 호스트 k6) / **87.2**(분산 20파드·800 VU·재고 20,000) | **FAIL**(목표 500~1,000). 병목: PG 커밋 경로(WAL + 동기복제, TS-125). 정합성은 PASS(초과판매 0 · 중복결제 0 · 원장 0.00) |
| 01 읽기 스파이크 (분산) | 1,000 RPS 503 0.24% · 2,000 RPS 503 37.28% → 7.04%(게이트웨이 수정, 0.2.6) → **0건 · p95 90.2 ms**(0.2.7 + 합의안, 12-05 와 같은 옵션) · 3,500 RPS **503 7.71% · p95 1,048 ms**(12-06 첫 유효, 12-05 건은 TS-127 무효) · 5,000 미실행 | **p95 < 50 ms 미달**, 5,000 미실행. 조건마다 1회 — 같은 설정 503 13.84% vs 3.56%(파드 나이) |
| 03 HPA 연쇄 (분산 40파드, 400→3,200 RPS) | 12-05: 503 20.80%, gateway·queue 31 s·catalog 181 s 에 확장(검증자 기록). **12-06(0.2.7): 503 3.36%**, gateway 4→8 · queue 3→4, catalog·쓰기 서비스 확장 없음(02 run2 에서는 inventory·order 3→8) | **부분 입증**(Gate 5 판정 재검증 중). 이전 0.2.2 단일 IP 실험은 catalog 3→5 · gateway 3→4 만 확장 |
| 04 소크 (30 분, 50 RPS) | 초과판매 0 · 원장 차이 0 · 재시작 0. notification-audit 힙 +14~17% | 통과(30 분 한정, 2 시간 소크 아님) |
| E1 WAS kill | Ready 복귀 5.59 s(유휴) / 8.18 s(부하). 부하 중 고아 주문 1건(한계 4) | MTTR PASS (0.2.0) |
| E2 카나리 지연 주입 | 주입 → abort 8.4 / 14.32 / 8.93 s(300 ms), 8.69 s(450 ms), 10.06 s(700 ms), n=5 | **PASS(조건부)** — Ready 이후 주입 한정, 정상 배포 3회 오탐 0. 이전 96.6 / 110.0 s, 700 ms 미롤백 |
| E3 PG primary 종료 | **0.2.7: 27.4 / 27.0 / 29.8 s**(조회 중단 없음) · 0.1.x: 23.3 / 24.5 / 24.0 s(유실 0) | PASS (목표 < 30 s, 0.2.13 은 3회 중 1회 초과, 0.2.7 에서 평균 4.1 s 길어졌고 이유 미조사) |
| E4d Redis master 장애 45 s | 0.2.5: PAID 600/600 ×2 · **초과판매 0** · 승격 2.1~2.2 s. 0.2.6: 초과판매 0 · I3 직후 +3 / +2 → 만료 후 0. partition1: I3 직후 +12 → **hold 만료 후 0**, 클라이언트 503 0 | PASS. +12 는 PG 확정·Redis 미확정 hold 12건(clamp `ignored=12`). 정확한 소멸 시각은 측정하지 않음 |
| E5 Kafka broker kill | 4,800 발행 = 4,800 소비 · ISR 복구 17.83 s · outbox 적체 550 → 0(71 s) | PASS (0.2.2) |
| E6 Redis 네트워크 고립 | 승격 7.59 s · Redis 보존식 +59(한계 3) | 한계 재현 (0.2.0) |
| PDB | 1차 축출 201, 66 ms 뒤 2차 축출 429 거절 | PASS (0.2.2) |
| 백업 restore | 12-23 에 2회: 114 / 125 s, 운영과 값 일치([원본](../infra/ops/README.md)) | 확인 (독립 검증 전) |
| 런북 | 4종 + 템플릿 | [`gateway-bulkhead-503`](../sre/runbooks/gateway-bulkhead-503.md) · [`cnpg-primary-failover`](../sre/runbooks/cnpg-primary-failover.md) · [`redis-failover-oversell`](../sre/runbooks/redis-failover-oversell.md) · [`2026-12-04-host-sleep`](../sre/runbooks/2026-12-04-host-sleep.md) |

**Chaos Mesh**: 2.8.9 가 이 환경(containerd 2.2.1 + Cilium)에서 PodChaos 로 정상 동작했다(2026-12-04, 약 3분 설치). **최종 상태**: 2026-12-06 TS-127 사건 뒤에도 `verify.sh prod`·`smoke.sh prod` 가 RESULT PASS 였고 chaos·loadgen 잔여물은 없었다(Gate 5 재검증 라이브 확인). 0.1.x 때 FAIL 이던 `verify.sh` Kafka 라운드트립(TS-056)은 오프셋 기반으로 교체해 해소했다(TS-072).

**계획 밖 장애 (호스트 슬립)**: 상세는 §4.6 — 복구 시간 wake 후 노드 9분 · prod 15분 · dev 20분 · 완전 정상화 34분, 데이터 유실 없음. 2026-12-05 08:55~09:14 에 덮개 절전이 한 번 더 있었고 약 15분 연결 불가 후 자동 복구, 사후 초과판매·중복결제·원장 0([`post-sleep-integrity-20261205/`](../sre/reports/post-sleep-integrity-20261205/)).

---

## 4. 트러블슈팅

**결론**: 원문 [`troubleshooting/README.md`](../docs/troubleshooting/README.md) 에는 번호가 붙은 본문 항목이 107개(TS-130 까지, 028·029 결번)이고 번호 없는 문제(준비·절차·검증 지적)는 별도 문서에 있다. 개발 중 발견된 문제의 성격은 다섯 부류다 — Linux 에서만 검증된 코드가 Mac 에서 처음 돌며 드러난 환경 문제(Phase 0·1), 단위 테스트가 못 보는 통합 결함(Phase 2), **측정 도구와 검증 스크립트 자체의 결함**(Phase 3~4), **부하·장애를 걸어야만 나오는 정합성·용량 문제**(Phase 5, TS-053~060), 그리고 **수정이 적용됐다고 믿었으나 적용되지 않은 설정 문제, 틀린 가설, 작업자 자신의 실수**(TS-126·127·129·130). 미해결·부분 해결은 숨기지 않았다(TS-052·053·125 미해결). 이 표는 이전 판의 TS-001~057 에 **상태 갱신**과 후속 일부(TS-058~130 중 발췌)를 더한 것이며 전체 색인은 원문에 있다.

아래 Table 8 에 정리했다.

**Table 8** — 색인 (TS-001~057 전체 + 후속 발췌, 상태는 2026-12-06 기준. 원문: [`troubleshooting/README.md`](../docs/troubleshooting/README.md), 번호 없는 항목: [`minor-and-process.md`](../docs/troubleshooting/minor-and-process.md))

| ID | Phase | 한 줄 | 상태 |
|---|---|---|---|
| [TS-001](../docs/troubleshooting/README.md#ts-001--원장-쓰기가-트랜잭션-밖에서-실행됨) | 2 | 원장 쓰기가 읽기 풀 autocommit 으로 실행돼 분개 원자성 붕괴 | 해결 · **심층 §4.1** |
| TS-002 | 2 | Kafka 프로듀서 타임아웃 설정 모순 → 전 서비스 발행 불가 | 해결 |
| TS-003 | 0 | Ubuntu 24.04 apt containerd 에 `/etc/containerd` 없음 | 해결 |
| TS-004 | 0 | Tart NAT 대역 `192.168.64` → 실측 `192.168.67` | 해결 |
| TS-005 | 0 | 유실된 Ansible 핸들러 → `ip_forward=0` → preflight 실패 | 해결 |
| TS-006 | 0 | vmnet DNS 응답을 systemd-resolved 가 거부 | 우회 |
| TS-007 | 2 | Trivy CRITICAL/HIGH (Figure 5) | **해결**(서비스 이미지 CRITICAL 0 · HIGH 0, Boot 4 마이그레이션, Gate 2 2026-12-05). Figure 5 는 당시 값 |
| TS-008 | 0 | `registry.local:5000` 실체 없음 | 해결 |
| TS-009 | 0 | Tart 기본 NAT 의 VM↔VM 차단 → 워커 조인 실패 | 해결 · **심층 §4.2** |
| TS-010 | 0 | Cilium CRD 대기 경쟁 조건 | 해결 |
| TS-011 | 0 | Softnet 이 LoadBalancer VIP 차단 → 고정 NodePort | 해결 · **심층 §4.2** |
| TS-012 | 0 | containerd 2.x 의 v2 레지스트리 설정 동작 검증 | 검증 기록(문제 없음) |
| TS-013 | 1 | MinIO 이미지 전 태그 401 → SeaweedFS 교체 | 해결 |
| TS-014 | 1 | prod overlay 리소스가 `default` NS 로 → CNPG `BootstrapPending` | 해결 |
| TS-015 | 1 | Docker Desktop 에서 port-forward 경유 push 타임아웃 | 우회 (`crane push`) |
| TS-016 | 1→2 | Strimzi 가 `part-of` 라벨 덮어쓰기를 막음 | 부분 해결 |
| TS-017 | 2 | 호스트명이 `redis` 로 시작해 `redis://` 누락 → 재고 서비스 기동 실패 | 해결 |
| [TS-018](../docs/troubleshooting/README.md#ts-018--redisson-락이-연산마다-15초-블록--재고-확정-지연과-간헐-환불) | 2 | Redisson `WAITAOF` 대기로 확정 2~5초 → 주문 간헐 실패 | 해결(장애 주입 미검증) · **심층 §4.3** |
| TS-019 | 2 | 스모크 메트릭 라벨 순서 오탐 | 해결 |
| TS-020 | 2 | 같은 태그 재푸시 → 노드 캐시 구버전 → 0.1.3 상향 | 해결 |
| TS-021 | 3 | `default-deny` 가 카나리 분석 Job 차단 (TS-036 과 같은 사건) | 해결 |
| TS-022 | 3 | Trivy 스캔 Job 이 매번 DB 를 받아 5분 타임아웃 | 해결 (캐시 PVC) |
| TS-023 | 3 | Gatekeeper 라벨 제약이 `Rollout` 을 오탐 | 해결 |
| TS-024 | 3 | PodSecurity 가 먼저 거부해 Gatekeeper 증명 불가 | 해결 |
| TS-025 | 3 | 네트워크 정책 검증 스크립트 결함 3건 (무효 PASS 포함) | 해결 |
| TS-026 | 3 | Vault 데모 스크립트 결함 | 해결 |
| TS-027 | 3 | nginx 사이드카·curl 이미지 CRITICAL | 사이드카 CRITICAL 0 으로 해소(TS-095, Gate 2). HIGH 26 · 8 잔존, curl 프로브 이미지 재스캔 기록 없음 |
| TS-030 | 3 | Rollouts 차트 `podLabels` 가 selector 를 깨뜨림 | 해결 |
| TS-031 | 3 | ArgoCD 최소권한 SA 가 list 에서 403 | 해결 |
| TS-032 | 3 | ArgoCD 가 dumb-HTTP Git 을 못 읽음 | 해결 |
| TS-033 | 3 | 같은 태그로 다른 이미지 재푸시 (작업자 실수) | 해결 |
| [TS-034](../docs/troubleshooting/README.md#ts-034--롤백-측정이-이전-리비전의-analysisrun-을-읽음-가짜-02-s) | 3 | 측정 스크립트가 이전 분석을 읽어 가짜 "0.2초 롤백" | 해결 · **심층 §4.4** |
| TS-035 | 3 | `apply -k` 가 patch 어노테이션을 못 지움 | 해결 |
| TS-036 | 3 | 병행 `default-deny` 가 분석 Job 차단 | 해결 |
| TS-037 | 3 | `pipeline.sh` unbound variable · Gradle 캐시로 테스트 미재실행 | 해결 |
| TS-038 | 3 | Rollout 전환 후 스모크가 `0/0` 을 Ready 로 오판할 뻔함 | 해결 |
| TS-039 | 4 | Scouter 공식 이미지 없음 → 직접 빌드, JDK 21 JAXB 크래시 | 해결 |
| TS-040 | 4 | Hubble 메트릭 설정이 DaemonSet 재시작 없이는 미반영 | 해결 |
| TS-041 | 4 | 에이전트 적용 후 카나리 p95 게이트 2회 초과 → 3회차 통과 | 관찰(기준 유지) |
| TS-042 | 4 | 주문 트레이스가 Kafka 경계에서 끊김 | **해결**(앱 0.2.3, TS-065·068·111; Gate 4 재검증 40/40 연결) |
| TS-043 | 4 | Hubble 플로우 버퍼가 약 1분 만에 덮임 | 우회 |
| TS-044 | 4 | exemplar 라벨명·`increase()`·중복 record 린트 | 해결 |
| [TS-045](../docs/troubleshooting/README.md#ts-045--tempo-oomkilled-crashloop-그리고-내가-그것을-못-본-이유) | 4 | Tempo OOM CrashLoop — 완료 보고 뒤 발생, 검증이 발견 | **해결**(limit 2Gi, 재시작 0 · OOMKilled 0, Gate 4 재검증 PASS · TS-080) · **심층 §4.5** |
| TS-046 | 4 | 호스트(MacBook) 슬립으로 전체 클러스터 정지 | 해결 — 완전 정상화 34분 · **심층 §4.6** |
| TS-047 | 4 | CNPG 레플리카 pg-main-3 타임라인 분기, 오퍼레이터는 "healthy" 표시 | 해결 (재클론) |
| TS-048 | 4 | chrony 가 685초 지연을 step 하지 않음 (`makestep 1 3`) | 해결 |
| TS-049 | 4 | dev 복구 중 CPU requests 포화 → Kafka Pending → Alloy CrashLoop | 자동 해소 |
| TS-050 | 4 | Vault 가 슬립 후 봉인/무응답 | 해결 |
| TS-051 | 4 | Redis 페일오버 후 카탈로그 일부 파드가 새 master 미추종 | 해결 (파드 재시작) |
| TS-052 | 4 | 알림이 슬립 사고의 핵심 증상을 거의 못 잡음 | **미해결** — 제안만 |
| TS-053 | 5 | 부하에서 환불된 주문의 좌석이 팔린 채 남음(한계 5, 4~15건) | 해결(TS-063) — 재측정 잔존 0 |
| [TS-054](../docs/troubleshooting/README.md#ts-054--redis-페일오버-중-초과판매-214건-한계-2) | 5 | Redis 페일오버 중 재고 600 에 PAID 814, 초과판매 214(한계 2) | 기록 당시 미해결 → **0.2.5 E4d 에서 초과판매 0** · **심층 §4.7** |
| TS-055 | 5 | 게이트웨이 bulkhead(파드당 25)가 503 원인, 02 에서 시도의 72%(G1) | 해결(TS-058). 이후 병목은 재고 DB 풀 → 주문 DB·PG 커밋 → 게이트웨이·catalog 로 이동 |
| TS-056 | 5 | `verify.sh prod` Kafka 라운드트립 20s 타임아웃(부하 후 토픽 증가, 스크립트 한계) | 해결(오프셋 기반 교체, TS-072) |
| TS-057 | 5 | `measure-mttr.sh redis-kill` 승격 없는 파드 복귀에서 180s 대기, pod-kill 로는 승격 안 됨 | 해결 (pod-failure 우회) |
| TS-058 | 5 | 반응형 CircuitBreaker 가 숨은 bulkhead(25)를 강제하고 그 거절을 서킷 실패로 셈 | 해결(한도 100 + 거절 무시) |
| TS-060 | 5 | 게이트웨이를 고치자 02 의 201 이 985 → 405 로 감소(재고 서비스 Hikari 고갈) | 병목 이동. 이후 재고 버킷화(TS-100·110)로 잠금 대기 0 |
| TS-062 · 063 | dev | Redis 페일오버 초과판매의 총 좌석 권위값 부재 · 확정 응답 유실 후 환불됐는데 좌석 팔림 | 코드 수정. 0.2.5 E4d 초과판매 0 (한계 5 재측정 잔존 0) |
| TS-065 · 068 · 111 | dev | Outbox 릴레이·Kafka 스팬이 원 trace 를 복원하지 못함 | 해결 (Gate 4 재검증) |
| TS-066 | dev | Spring Framework 6.2.19 CRITICAL → Boot 4.0.10 / Framework 7.0.11 | 해결 (Gate 2 재검증) |
| TS-073 | infra | E2 카나리 자동 롤백 96.6~110.0 s: 분석 주기·순차 측정 | 해결 — 재측정 8.4~14.3 s (판정식 불변) |
| TS-080 | 4 | Tempo limit 2Gi 재기동 15분 관측 + `delete pod` 시험 | 해결 (TS-045 후속) |
| TS-095 | 2 | Gate 2 재검증 FAIL: nginx-exporter 1.5.1 CRITICAL 1 / HIGH 44 → 공식 1.5.3 | 해결 (CRITICAL 0) |
| TS-121 | infra | prod 쓰기 병목(order Hikari 풀 6): `max_connections` 200→300 · 풀 6→15 | 적용. 쓰기 49.3 TPS 로 사실상 불변(TS-125) |
| TS-122 | infra | verify.sh Kafka 프로브가 `order.paid.dlq` 를 오염 → 전용 토픽 `ops.verify.probe` | 수정 |
| TS-123 | infra | Redis `min-replicas-to-write 1`: 복제본 0 이면 NOREPLICAS, 앱은 500 으로 노출 | 0.2.6 에서 503 으로 수정, prod 적용 |
| TS-124 | infra | 읽기 한계는 edge-gateway: 2,000 RPS 503 37.28%, 3,500 RPS OOMKilled | 수정·재측정 → 503 7.04%, 병목 catalog 로 이동(이후 TS-129 로 0건) · **심층 §3.4.0·§4.8** |
| TS-125 | infra | 쓰기: 풀 6→15 후에도 호스트 49 TPS, 분산 87 TPS. 당시 PG 커밋을 병목으로 봄 | **정정** — 큰 원인은 게이트웨이 차단기(TS-135) |
| TS-126 | infra | 이미지 `JDK_JAVA_OPTIONS` 가 매니페스트 `JAVA_TOOL_OPTIONS` 힙 설정을 덮어씀 | 게이트웨이 임시 조치 후 **0.2.7 에서 7개 서비스 Dockerfile 템플릿 근본 수정**(dev 에서 매니페스트 힙 플래그 적용 확인) · **심층 §4.8** |
| TS-127 | infra | **(작업자 실수)** 3,500 RPS 재측정 중 생성기 메모리 증설 → 워커 노드 SystemOOM 13건, prod-w3 일시 NotReady | 3,500 결과 무효, 사후 verify·smoke PASS · **심층 §4.9** |
| TS-128 | infra | 읽기 다음 병목: catalog 파드당 약 800 rps 에서 CPU 1코어 포화, 신규 파드는 약 40초 무수신 | L1 캐시 구현·로컬 실측(약 2,500 → 6,000 RPS). **prod 에서는 효과 없음 → TS-129** · §3.4.0b |
| TS-129 | infra | catalog L1(0.2.7) prod 효과 없음(응답 376 B, 메인 세션의 가설 오류) → 서브에이전트 토론 → dev A/B | 해결(읽기 2,000 RPS 503 0건 · p95 90.2 ms). **p95 < 50 ms 목표는 미달** · **심층 §3.4.0b** |
| TS-130 | infra | **(작업자 실수)** 생성기 `--set` 옵션 누락 → 03 1차 prod-w2 노드 OOM 9건(무효), 01 재측정의 "같은 조건" 표기 부정확 | 복구, 같은 옵션으로 재측정 완료(01 d, 03 run2). `IN_PROGRESS` 멱등키 6건 잔류 · **심층 §4.10** |
| A-1~A-6 | 준비 | 설계 문서 이원화, Docker·JDK 21·k6 미설치, kubectl 버전 차이, shellcheck 없음 | A-5·A-6 미조치 |
| B-1~B-7 | 절차 | 실패를 성공으로 보고할 뻔함, 실패 증빙 덮어쓰기, 병렬 에이전트 상호 간섭 등 | 규칙 반영 |

### 4.1 TS-001 — 원장 쓰기가 트랜잭션 밖에서 실행됐다 (Phase 2, 해결)

**결론**: `DataSource` 를 둘 두는 순간 Spring Boot 가 기본 `JdbcTemplate` 생성을 조용히 건너뛰어, 쓰기 트랜잭션 안의 SQL 이 읽기 풀에서 autocommit 으로 실행됐다. 복식부기 불변식이 깨질 수 있는 결함이었고, 실제 PostgreSQL 에 붙는 테스트만 이를 잡았다.

**증상 캡처** ([`gradle-integration-run1-FAILED.log`](../docs/evidence/phase2/gradle-integration-run1-FAILED.log) 99·116·303줄 발췌):

```text
LedgerPostingIT > reconciliationDetectsTampering() FAILED
        org.postgresql.util.PSQLException: ERROR: journal 336b4f33-d724-4da6-9641-4837fe2d55a7 is not balanced: debit=0 credit=0 total=50000.00 lines=0
7 tests completed, 5 failed
```

아래 Figure 18 이 이를 보여 준다.

```mermaid
flowchart LR
    A["증상<br/>COMMIT 시점에 검사돼야 할<br/>지연 제약 트리거가<br/>INSERT 직후 발화"] --> B["좁히기<br/>TransactionTemplate 은<br/>쓰기 풀 트랜잭션을 연다<br/>그런데 SQL 은?"]
    B --> C["원인<br/>readJdbcTemplate 빈 직접 정의<br/>→ 자동구성이 JdbcTemplate 생략<br/>→ 무한정자 주입이 전부 읽기 풀"]
    C --> D["해결<br/>@Primary 쓰기용 JdbcTemplate 명시"]
    D --> E["결과<br/>통합 17/23 → 23/23"]
    style A fill:#fadbd8,stroke:#c0392b
    style E fill:#d5f5e3,stroke:#1e8449
```

**Figure 18** — 증상에서 원인까지: 트랜잭션은 쓰기 풀에서 열렸는데 SQL 이 다른 풀의 커넥션에서 실행됐다. **교훈**: Mock 단위 테스트로는 절대 안 잡히고, 실제 DB 에 붙는 테스트만 잡는다. 같은 실행의 `deadlock detected` 1건은 실패한 선행 테스트의 부수 현상으로 *판단*했고 수정 후 재현되지 않았다.

### 4.2 TS-009 → TS-010 → TS-011 — VM 네트워크 연쇄 (Phase 0, 해결)

**결론**: 같은 Mac 의 선행 프로젝트가 문서로만 남겨 둔 제약이 한 번에 연쇄로 드러났다. VM 간 통신을 열자(TS-009) 이번엔 VIP 가 막혔고(TS-011), 크로스 클러스터 접점 전체를 고정 NodePort 로 바꿨다. 중간의 TS-010 은 빠른 클러스터에서만 실패하는 타이밍 버그였다.

**증상 캡처 1** ([`up-run4.log`](../docs/evidence/phase0/up-run4.log), `kubeadm join` 실패 줄의 일부):

```text
dial tcp 192.168.67.27:6443: connect: no route to host
```

**증상 캡처 2** ([`lb-vip-vs-nodeport.txt`](../docs/evidence/phase0/lb-vip-vs-nodeport.txt) 전문):

```text
# 2026-12-04 LB VIP vs NodePort reachability under tart --net-softnet-allow=0.0.0.0/0
host -> http://192.168.67.201:5000/v2/ (Cilium LB-IPAM VIP): curl (28) timeout, arp: 192.168.67.201 incomplete on bridge103
prod-w1 -> http://192.168.67.201:5000/v2/: curl (7) could not connect
host -> http://192.168.67.{27,28,29}:32689/v2/ (NodePort): 200 200 200
prod-w1 -> http://192.168.67.28:32689/v2/ (NodePort, cross-cluster): 200
```

아래 Figure 19 이 이를 보여 준다.

```mermaid
flowchart LR
    S1["TS-009<br/>워커 join 5분 타임아웃<br/>ARP INCOMPLETE"] -->|"원인: 기본 NAT 의 VM 간 격리<br/>해결: softnet allow-all"| S2["TS-010<br/>Cilium CRD NotFound<br/>(helm --wait ≠ CRD 등록)"]
    S2 -->|"폴링 후 wait"| S3["TS-011<br/>LB VIP 도달 불가<br/>같은 서비스 NodePort 는 200"]
    S3 -->|"대조 실험 → 원인: Softnet 이<br/>DHCP 아닌 IP 송신 차단"| S4["계약 변경<br/>고정 NodePort 접점"]
    style S1 fill:#fadbd8,stroke:#c0392b
    style S3 fill:#fadbd8,stroke:#c0392b
    style S4 fill:#d5f5e3,stroke:#1e8449
```

**Figure 19** — 한 번 고치면 다음 제약이 드러나는 연쇄. TS-011 은 같은 서비스의 NodePort 로 대조 실험해 "VIP 만 안 된다"를 확정했다. **교훈**: 설계 문서의 가정(NAT 대역, VIP)은 호스트별로 실측해야 하고, 한 번 성공한 스크립트가 옳다는 보장은 없다(TS-010). 비용: 접점 설계가 바뀌었고 노드 IP(DHCP)가 바뀌면 엔드포인트가 바뀌므로 `status.sh` 에 IP drift 검사를 둬야 했다.

### 4.3 TS-018 — Redisson 락이 연산마다 1~5초 블록했다 (Phase 2, 해결)

**결론**: Redisson 3.52 는 Sentinel 구성에서 락 획득·해제 직후마다 `WAITAOF 1 2 1000` 을 보낸다. Redis 가 `appendfsync everysec` 라 호출이 최대 1초씩 블록돼 재고 확정이 2~5초 걸렸고, 주문 서비스의 타임아웃을 넘으면 결제 환불(HTTP 402)로 이어졌다. **1차 수정은 부족했고**(옵션이 호출 자체를 끄지 않음) 2차로 해결했다.

**증상 캡처** ([`smoke-dev-run2-FAILED.log`](../docs/evidence/phase2/deploy/smoke-dev-run2-FAILED.log) 발췌):

```text
FAIL order.create.status: expected '201' got '402'
FAIL order.create.body-status: expected 'PAID' got 'PAYMENT_FAILED'
FAIL order.replay.status: expected '201' got '402'
FAIL db.payments.succeeded: expected '1' got '0'
FAIL db.ledger.journal_entry-for-order: expected '1' got '0'
```

아래 Figure 20 이 이를 보여 준다.

```mermaid
flowchart TB
    A["증상: 스모크 주문 402<br/>직접 호출 reserve 5~10 ms인데<br/>confirm · release 만 1.7~5.1 s"] --> B["가설: 락 해제/확정 경로 지연"]
    B --> C["Redis MONITOR<br/>EVALSHA → WAITAOF 1 2 1000 → ..."]
    C --> D["1차: setCheckLockSyncedSlaves false<br/>바이트코드 확인 결과 WAITAOF 는 남음<br/>confirm 평균 2.0 s 그대로"]
    D --> E["2차: + setSlavesSyncTimeout 10<br/>confirm 5회 78~188 ms"]
    E --> F["dev 스모크 5/5 · prod 3/3 PASS"]
    style D fill:#fdebd0,stroke:#b9770e
    style F fill:#d5f5e3,stroke:#1e8449
```

**Figure 20** — 가설 → `MONITOR` 로 원인 확정 → 1차 수정 실패 → 2차 수정. **트레이드오프(미검증)**: 락이 "복제본 2대의 AOF fsync 확인 뒤" 성립한다는 보장이 사라진다. 이 락은 멱등한 Lua + PG 경로를 직렬화할 뿐이라 영향이 작다고 *판단*했으나 장애 주입으로 검증하지 않았다. Phase 5 E4 는 `WAITAOF` 제거와 무관하게 페일오버 후 재고 보존식이 어긋나고 초과판매가 난다는 것을 보였으나(§4.7), 이 락 경로 자체의 영향은 분리해 시험하지 않았다. 같은 수정 중에 한계 2(Redis 비동기 복제)는 그대로다.

### 4.4 TS-034 — 가짜 측정값을 스스로 잡았다 (Phase 3, 해결)

**결론**: 롤백 측정 스크립트가 "가장 최근 AnalysisRun"의 상태를 읽었는데, 새 리비전의 분석은 카나리 파드가 Ready 가 된 뒤에야 생긴다. 그 전에는 직전 불량 리비전의 `Failed` 가 보여 **"배포 0.2초 만에 롤백 완료"** 라는 거짓 수치가 3번 기록됐다. 값이 너무 좋아서 측정 도구를 의심했고, 거짓 실행본은 삭제하지 않고 `superseded/` 에 보존했다.

**증상 캡처** ([`superseded/drill-bad-run2-FAILED-stale-analysisrun-summary.json`](../docs/evidence/phase3/cicd/superseded/drill-bad-run2-FAILED-stale-analysisrun-summary.json) 일부):

```text
 "first_canary_ready": "13:12:37.195",
 "analysis_failed_observed": "13:12:25.186",
 "recovered_canary_gone": "13:12:25.186",
 "sec_deploy_to_detect": 0.2,
 "sec_deploy_to_recovered": 0.2
```

아래 Figure 21 이 이를 보여 준다.

```mermaid
flowchart LR
    A["가짜 값: 감지 시각 13:12:25<br/>이 카나리 Ready 시각 13:12:37 보다 12초 앞선다"] --> B["모순 발견<br/>실패가 준비보다 먼저?"]
    B --> C["원인: 이전 리비전의<br/>Failed AnalysisRun 을 읽음<br/>(같은 불량 템플릿 → 같은 해시)"]
    C --> D["수정: 드릴 시작 시점의 최대 revision 기록<br/>그보다 큰 revision 만 인정"]
    D --> E["유효 5회: 20.2~21.5 s<br/>정상 실행본과 거짓 실행본 분리 보존"]
    style A fill:#fadbd8,stroke:#c0392b
    style E fill:#d5f5e3,stroke:#1e8449
```

**Figure 21** — 증거의 논리적 모순(실패 감지 시각이 카나리 준비 시각보다 앞섬)이 가짜 값의 신호였다. **교훈**: 실측값이 너무 좋으면 측정 도구부터 의심한다. 수정 뒤 성공값 20.2~21.9 s 는 Figure 6 이다. 같은 부류로 TS-025(PASS 인데 무효였던 실행), TS-038(`0/0` Ready)을 구현 측이 스스로 잡았다.

### 4.5 TS-045 — 완료 보고 뒤에 Tempo 가 OOM 으로 죽었고, 독립 검증이 발견했다 (Phase 4, 해결 — 재검증 PASS)

> **갱신 (2026-12-05)**: 아래는 2026-12-04 의 발견·조치 기록이다. 이후 limit 2 Gi 에서 클러스터 OOMKilled 0 · `tempo-0` restart 0(메모리 405Mi / 2Gi), `delete pod` 재시험 Ready +73 s · 이전 trace 조회 200 으로 Gate 4 가 PASS 했다([`PROGRESS.md`](../PROGRESS.md) §3-3-1). 아래 "재검증 전"·"미측정" 표현은 그 시점의 사실이다.

**결론**: 구현 측 완료 보고의 "Tempo 421Mi / limit 1Gi"는 설치 직후 한 시점의 `kubectl top` 이었다. 그 뒤 에이전트가 붙은 파드 19개가 스팬을 지속 공급해 WAL 이 쌓였고, 재기동 시 WAL 블록을 parquet 로 완성하는 임시 메모리가 1Gi 를 넘어 OOMKilled → CrashLoop 에 빠졌다. 단발 수치로 "안정"이라 말한 것이 근본 실수였고, 이것이 Gate 4 FAIL 의 한 원인이다.

**증상 캡처** ([`02-describe.txt`](../docs/evidence/phase4/tempo-oom/02-describe.txt) · [`03-logs-previous.txt`](../docs/evidence/phase4/tempo-oom/03-logs-previous.txt)):

```text
      Reason:       CrashLoopBackOff
      Reason:       OOMKilled
      Exit Code:    137
level=info ts=2026-12-04T06:30:35.52087098Z caller=app.go:213 msg="Tempo started"
level=info ts=2026-12-04T06:30:40.533456546Z caller=flush.go:267 msg="completing block" tenant=single-tenant block=f65df255-7057-44fc-9253-282ce52e3bbf
```

아래 Figure 22 이 이를 보여 준다.

```mermaid
flowchart TB
    A["Gate 4 검증: Tempo CrashLoop<br/>exemplar 0, datasource no route"] --> B["WAL 폭주? → 아님<br/>WAL 61 MB · 블록 360 KB"]
    B --> C["힙 프로파일: parquet-go 버퍼 상위<br/>= 블록 완성 시 일시 메모리"]
    C --> D["입력 스팬 약 117/s<br/>60% 가 OutboxRelay.poll"]
    D --> E["조치: limit 2Gi · GOMEMLIMIT · 소음 스팬 필터<br/>자체 감시 알림 6종(고장 중 firing 확인)"]
    E --> F["약 11분 재시작 0<br/>이후 클러스터 정지로 재검증 미수행"]
    style A fill:#fadbd8,stroke:#c0392b
    style F fill:#fdebd0,stroke:#b9770e
```

**Figure 22** — 좁혀 간 과정: 디스크 문제를 배제하고 힙 프로파일로 블록 완성 메모리를 지목했다. 조치 효과 중 **스팬률 감소는 미측정**이다.

아래 Figure 23 이 이를 보여 준다.

![Tempo 메모리](./figures/chart-tempo-memory.png)

**Figure 23** — 조치 후 관측 구간(06:36~06:46Z, 재시작 0): 기동 직후 1,233 Mi 가 1 Gi limit 을 넘으므로 1 Gi 로는 모자랐고 2 Gi 가 필요하다는 실측이다. 06:40 의 69 Mi 두 줄은 CSV 원문 값 그대로이며 원인은 확인하지 못했다. 데이터: [`09-tempo-stability-15min.csv`](../docs/evidence/phase4/tempo-oom/09-tempo-stability-15min.csv).

**교훈**: 시점 하나의 `top` 으로 "안정"을 말하지 않는다 — 안정 표기는 재시작 0 과 시간 범위를 함께 적는다. 관측 스택도 감시 대상이므로 자체 알림을 먼저 넣고 고장에 firing 되는 것을 확인한 뒤 고쳤다. 남은 위험: 2 Gi 가 platform 워커(8Gi)에 얹히는 총량 재확인, `tail_sampling` 이 카탈로그 읽기를 전부 남겨 부하 시 스팬 수가 클 수 있음. Phase 5 의 부하·장애 전 구간(약 70분)에서 `tempo-0` 재시작은 0 이었으나(최종 age 73m) **스팬률은 측정하지 않았고** `delete pod` 재시작 검증과 주문 1건 재조회도 하지 않았다.

### 4.6 TS-046 — 노트북 덮개가 닫혀 클러스터 전체가 멈췄다 (해결, 완전 정상화 34분)

**결론**: 15:39:55 에 Mac 이 클램셸 슬립에 들어가 VM 9대가 약 15분 멈췄다. 깨어난 뒤 **노드 9/9 까지 약 9분 · prod 파드 약 15분 · dev 약 20분 · 완전 정상화 약 34분**(wake 15:55:02 → 16:29), **데이터 유실은 없었다**(PG `reservation` 30행 = Redis `resv:*` 30키). 수동 조치 4건이 필요했고(시계 교정 `fix-clock.sh`, Vault `init-unseal.sh`, `pg-main-3` 재클론, 카탈로그 오래된 파드 재시작), **알림은 이 사고의 핵심 증상을 대부분 놓쳤다**(TS-052, 제안만 있고 미적용). 최종 `smoke.sh prod` 38 PASS · `netpol-verify` 18/18. 런북: [`2026-12-04-host-sleep.md`](../sre/runbooks/2026-12-04-host-sleep.md).

**증상 캡처 1** ([`pmset-sleep-wake.txt`](../docs/evidence/phase4/host-sleep/pmset-sleep-wake.txt) 첫 줄과 마지막 줄):

```text
2026-12-04 15:39:55 +0900 Sleep               	Entering Sleep state due to 'Clamshell Sleep':TCPKeepAlive=active Using AC (Charge:100%) 3 secs    
2026-12-04 15:55:02 +0900 Wake                	Wake from Deep Idle [CDNVA] : due to smc.70070000 lid SMC.OutboxNotEmpty/UserActivity Assertion Using AC (Charge:100%)           
```

**증상 캡처 2** ([`clock-skew-and-makestep.txt`](../docs/evidence/phase4/host-sleep/clock-skew-and-makestep.txt) 일부, 교정 후 마지막 줄 포함):

```text
platform-cp skew_before=-686s skew_after=-686s
prod-cp skew_before=-685s skew_after=0s
all nodes within 2s
```

**증상 캡처 3** (복구 직후 prod: [`verify-prod-after-wake.log`](../docs/evidence/phase4/host-sleep/verify-prod-after-wake.log) · [`smoke-prod-after-wake.log`](../docs/evidence/phase4/host-sleep/smoke-prod-after-wake.log) 발췌):

```text
FAIL cnpg.replication.streaming: expected '2' got '1'
FAIL catalog.cache.key-populated-after-miss: expected '1' got '0'
FAIL inventory.stock.after-order: expected '98' got ''
RESULT FAIL (prod)
```

dev 는 같은 시점에 `verify` · `smoke` 모두 `RESULT PASS (dev)` 였다. 복구 후 prod 는 [`smoke-prod-final2.log`](../docs/evidence/phase4/host-sleep/smoke-prod-final2.log) 38 PASS 로 확인했다.

아래 Figure 24 가 이를 보여 준다.

```mermaid
flowchart LR
    T0["15:39:55 클램셸 슬립<br/>VM 9대 정지"] --> T1["15:55:02 Wake<br/>약 15분 정지"]
    T1 --> T2["16:04 노드 9/9 (wake 후 9분)<br/>VM 시계 -685 s"]
    T2 --> T3["16:05 수동 시계 교정<br/>'all nodes within 2s'"]
    T3 --> T4["prod: PG 분기 · Redis 페일오버<br/>Vault 봉인 · 파드 CrashLoop"]
    T4 --> T5["16:20 pg-main-3 재클론 · 16:21 catalog 재시작<br/>16:26 Vault unseal (prod 약 15분 + 수동)"]
    T5 --> T6["16:28~29 smoke prod 38 PASS<br/>완전 정상화 34분 · 유실 0"]
    T3 --> D1["dev: 20분 안에 정상"]
    style T0 fill:#fadbd8,stroke:#c0392b
    style T4 fill:#fdebd0,stroke:#b9770e
    style T6 fill:#d5f5e3,stroke:#1e8449
    style D1 fill:#d5f5e3,stroke:#1e8449
```

**Figure 24** — 정지 → 복귀 → 시계 교정 → 수동 복구 4건 → 정상화. Redis 는 Sentinel 이 redis-1 → redis-2 로 승격(약 16:03)했지만 이 사고에서는 재고 유실이 없었다. Phase 5 의 E4d 에서 같은 종류의 페일오버가 초과판매를 냈으므로(§4.7) "유실 없음"은 이 사건의 부하 조건에서 확인된 값이다. `pg-main-3` 은 옛 TL2 WAL 이 새 TL3 과 어긋나(`Refusing to restore future timeline history file`) 재클론했다(TS-047, 재클론 전 행 수 orders 27 · outbox 54 · journal_entry 27 · ledger_posting 81 · reservation 27, [`pg-rowcounts-before.txt`](../docs/evidence/phase4/host-sleep/pg-rowcounts-before.txt)).

**교훈**: 호스트 전원 정책이 곧 클러스터 가용성이다. 계획된 카오스 실험 전 슬립 방지(`host-awake.sh`; 덮개 슬립은 `sudo pmset -a disablesleep 1` 을 사용자가 결정해야 막힌다)가 전제이고, 시계 step(`makestep 1.0 -1`, 9대 적용)·`status.sh` 시계 경고·`HOWTOUSE.md` 절차를 재발방지로 넣었다. 노드 NotReady·복제 중단·Vault 봉인 알림은 이후 추가했다(`incident-gap-alerts.yaml`). 실제 잠자기 사고로는 다시 확인하지 않았다.

### 4.7 TS-054 — Redis 페일오버 중 재고 600 에 주문 814건이 팔렸다 (Phase 5, 기록 당시 미해결 → 0.2.5 에서 0)

**결론**: 한계 2("페일오버 시 응답한 재고 차감이 사라질 수 있다")를 코드 대조로 *예상*했고, 부하 중 master 를 불능으로 만들자 **초과판매 214건**으로 실제 재현됐다. 동시성 테스트(23/23)·평시 부하(초과판매 0)로는 보이지 않던 것이다. 수정은 하지 않았다(개발 단계 이월).

**증상 캡처** ([`e4-redis-kill/d-podfailure-600-oversell/verify.txt`](../sre/reports/e4-redis-kill/d-podfailure-600-oversell/verify.txt) 발췌):

```text
orders by status: PAID=814, PAYMENT_FAILED=45, SOLD_OUT=59
oversell=214 duplicate_charge_rows=0 ledger_diff=0.00
```

아래 Figure 25 가 이를 보여 준다.

```mermaid
flowchart LR
    A["가설: 비동기 복제라<br/>승격 시 최근 차감이 사라진다"] --> B["a: 파드 kill<br/>7초 만에 복귀 · 승격 없음<br/>초과판매 0"]
    B --> C["pod-failure 45s 로 변경<br/>(TS-057)"]
    C --> D["b: 재고 3,000<br/>승격 T0+2.69 s · I3 +204<br/>한도 미초과"]
    D --> E["d: 재고 600<br/>승격 T0+2.79 s<br/>PAID 814 > 600"]
    E --> F["원장은 일치 (장부차 0)<br/>메커니즘은 미규명"]
    style B fill:#d5f5e3,stroke:#1e8449
    style E fill:#fadbd8,stroke:#c0392b
    style F fill:#fdebd0,stroke:#b9770e
```

**Figure 25** — 재현까지의 좁히기. 단순 파드 kill 로는 승격이 안 나 대조군이 됐고, 승격이 나는 `pod-failure` 에서 재고 여유가 줄수록 +204 가 초과판매 214 로 바뀌었다. **교훈**: "초과판매 0"은 조건부 사실이다 — 저장소가 교체되는 순간을 시험하기 전에는 Table 4 의 0 을 일반화하면 안 된다. 한계: 승격 2회, 주입 방식 `pod-failure`, +204/+251 이 사라진 경로(복제 지연 대 AOF)는 레플리카 offset 미캡처로 확정하지 못했다.

### 4.8 TS-126 — 수정을 배포했는데 효과가 없었다: 이미지의 환경 변수가 매니페스트의 힙 설정을 덮어썼다 (Phase 5 후속, 0.2.7 에서 7개 서비스 근본 수정)

**결론**: TS-124 의 1차 수정(메모리 limit 1Gi + 힙 55%)을 prod 에 배포하고 2,000 RPS 를 재측정하자 503 은 24.18% 로 줄었지만 게이트웨이가 **오히려 2번** OOMKilled 됐다. 원인은 서비스 이미지의 `ENV JDK_JAVA_OPTIONS="... -XX:MaxRAMPercentage=75.0 ..."` 가 매니페스트의 `JAVA_TOOL_OPTIONS`(55%)를 덮어쓴 것이었다 — JVM 은 `JAVA_TOOL_OPTIONS` 를 먼저 읽고 `java` 런처가 `JDK_JAVA_OPTIONS` 를 명령행 인자로 붙이므로 같은 플래그는 뒤의 것이 이긴다. 설정이 55% 라고 "적용됐다"고 믿은 채 측정한 값이 v1 이다. 같은 컨테이너에서 `java -XX:+PrintFlagsFinal` 로 실효 값을 확인해서야 알았다.

**증상 캡처** ([TS-126](../docs/troubleshooting/README.md#ts-126--이미지-jdk_java_options-가-매니페스트의-java_tool_options-힙-설정을-덮어씀-7개-서비스-공통) 증거 표, [`oom-dmesg.txt`](../sre/reports/01-read-spike-after-ts124/run-2000rps-25pods-heap75-effective/oom-dmesg.txt) 발췌):

```text
[Sat Dec  5 16:18:39 2026] prod-w1 Memory cgroup out of memory: Killed process 98663 (java) total-vm:5460596kB, anon-rss:1037576kB, file-rss:34656kB UID:10001
[Sat Dec  5 16:18:51 2026] prod-w2 Memory cgroup out of memory: Killed process 126848 (java) total-vm:5456492kB, anon-rss:1039052kB, file-rss:31036kB UID:10001
수정 전 PrintFlagsFinal: MaxHeapSize = 805306368 {ergonomic}   (JAVA_TOOL_OPTIONS 에는 MaxRAMPercentage=55 가 들어 있음)
수정 후 PrintFlagsFinal: MaxHeapSize = 591396864 (564Mi)
```

아래 Figure 28 이 이를 보여 준다.

```mermaid
flowchart LR
    A["가설: limit 768Mi 에 힙 75% 가 근접<br/>→ limit 1Gi · 힙 55% 로 비힙 여유 확대"] --> B["배포 후 재측정 (v1)<br/>503 24.18% · OOM 2<br/>실제로는 힙 768Mi 그대로"]
    B --> C["의문: 힙을 줄였는데 왜 또 OOM?<br/>java -XX:+PrintFlagsFinal 로 실효 값 확인"]
    C --> D["원인: 이미지 JDK_JAVA_OPTIONS(75%)가<br/>JAVA_TOOL_OPTIONS(55%)보다 우선"]
    D --> E["조치: 게이트웨이만 JDK_JAVA_OPTIONS 덮어쓰기<br/>MaxHeapSize 591,396,864 → v2: 503 7.04% · OOM 0"]
    D --> F["미조치: 나머지 6개 서비스도 같은 구조<br/>(지금은 값이 같아 영향 없음)"]
    style B fill:#fdebd0,stroke:#b9770e
    style E fill:#d5f5e3,stroke:#1e8449
    style F fill:#fdebd0,stroke:#b9770e
```

**Figure 28** — 수정이 효과가 없을 때 "설정이 적용됐는가"부터 의심한 좁히기. **교훈**: 매니페스트의 값이 아니라 **실행 중인 프로세스의 실효 값**으로 확인한다. v1 이 OOM 을 더 냈기 때문에 "수정이 해롭다"는 잘못된 결론으로 갈 수 있었다 — 그 값은 수정이 적용되지 않은 상태(limit 만 커지고 힙은 768Mi 그대로)의 값이다. **한계**: 각 조건 1회 실행. **후속(0.2.7)**: 이미지 재빌드가 필요해 미뤘던 근본 수정을 했다 — `services/Dockerfile.template` 의 `JDK_JAVA_OPTIONS` 에서 힙 플래그를 빼고 `-Djava.security.egd`·`-Djdk.attach.allowAttachSelf` 만 남겼다(7개 서비스 공통). dev 에서 매니페스트의 힙 플래그가 실제로 적용되는 것을 확인했다(메인 세션 보고·PROGRESS §3-8-3). prod 의 게이트웨이 `JDK_JAVA_OPTIONS` 덮어쓰기도 이 근본 수정으로 불필요해졌는지는 이 문서 작성 시 확인하지 않았다.

### 4.9 TS-127 — (작업자 실수) 생성기 메모리를 올렸다가 워커 노드 3대에 OOM 이 났다 (Phase 5 후속, 3,500 RPS 결과 없음)

**결론**: 이것은 시스템 결함이 아니라 **메인 세션(작업자)의 실수**다. 3,500 RPS 재측정의 1차 시도에서 k6 파드 2개가 limit 256Mi 에서 OOMKilled 돼 Job 이 `BackoffLimitExceeded` 로 끝나자(무효), 2차에 `--mem-limit 448` 로 44파드를 띄웠다. 네임스페이스 ResourceQuota(20Gi) 안에는 들어갔지만 워커 노드 메모리 limit 합이 이미 156~165% 로 초과 할당된 상태라 노드 단위 SystemOOM 13건이 났고 prod-w3 가 잠시 NotReady 가 됐다. 게이트웨이·order-payment 파드 1개씩이 재시작됐다(exit 143). **3,500 RPS 결과는 없고, 두 실행 모두 무효로 표기해 남겼다.** 사후 `verify.sh prod`·`smoke.sh prod` 는 RESULT PASS, data NS 재시작 0 이다.

**증상 캡처** ([`node-events.txt`](../sre/reports/01-read-spike-after-ts124/run-3500-INVALID-node-oom/node-events.txt) 발췌):

```text
default   37m   Warning   SystemOOM      node/prod-w1   System OOM encountered, victim process: k6, pid: 158853
default   37m   Warning   SystemOOM      node/prod-w3   System OOM encountered, victim process: k6, pid: 162616
default   37m   Normal    NodeNotReady   node/prod-w3   Node prod-w3 status is now: NodeNotReady
default   36m   Normal    NodeReady      node/prod-w3   Node prod-w3 status is now: NodeReady
```

아래 Figure 29 가 이를 보여 준다.

```mermaid
flowchart LR
    A["1차: k6 파드 limit 256Mi<br/>2개 OOMKilled → Job BackoffLimitExceeded (무효)"] --> B["2차(실수): 44파드 × limit 448Mi<br/>합 19.25Gi — NS quota 20Gi 이내"]
    B --> C["노드 limit 합 이미 156~165%<br/>quota 는 노드 여유가 아님"]
    C --> D["SystemOOM 13건 (w1 5 · w2 4 · w3 4, victim 전부 k6)<br/>prod-w3 NotReady → NodeReady"]
    D --> E["집계 요청 0 · 게이트웨이·주문 파드 1개씩 재시작<br/>3,500 RPS 결과 없음"]
    style B fill:#fadbd8,stroke:#c0392b
    style E fill:#fdebd0,stroke:#b9770e
```

**Figure 29** — 실수의 연쇄. 노드 이벤트 13건의 victim 이 전부 `k6` 라는 점이 피해가 생성기에 집중됐음을 보여 주지만, 같은 노드의 서비스 파드 재시작 2건은 부수 피해다. **교훈**: ResourceQuota 안에 들어간다고 노드에 여유가 있는 것은 아니다 — 생성기 메모리는 "노드 할당 가능 메모리 − 기존 limit 합" 으로 상한을 계산하거나 파드 수를 줄여야 한다. 3,500 RPS 는 한 호스트가 생성기와 서버의 메모리를 나눠 쓰는 이 환경에서 재지 못했다. 원본: [`run-3500-INVALID-generator-oom.console`](../sre/reports/01-read-spike-after-ts124/run-3500-INVALID-generator-oom.console), [`run-3500-INVALID-node-oom/`](../sre/reports/01-read-spike-after-ts124/run-3500-INVALID-node-oom/).

### 4.10 TS-130 — (작업자 실수) 12-05 기준 실행의 `--set` 옵션 없이 생성기를 돌렸다 (Phase 5 후속, 03 1차 무효)

**결론**: 이것도 시스템 결함이 아니라 **메인 세션(작업자)의 실수**다. 12-06 의 모든 `loadgen.sh run` 을 `--div` 만 주고 실행했는데, 12-05 기준 실행은 `--set PRE_VUS=20 MAX_VUS=150`(01), `STEP_S=120 COOL_S=300 MIX_ORDER_PCT=1 MIX_QUEUE_PCT=2 POOL=20`(03)을 함께 줬다. 옵션이 빠지면 k6 스크립트 기본값이 적용된다(01 은 VU 200/2,000, 03 은 VU 300/3,000 · 주문 10% · STEP 90초). 03 1차(12:56)에서 prod-w2 에 SystemOOM 9건(k6 8 · alloy 1)이 나 **무효**가 됐다. 노드 NotReady 는 없었고 data NS 재시작도 없었으며 사후 `verify.sh`·`smoke.sh` 는 PASS 였다.

아래 Figure 32 가 이를 보여 준다.

```mermaid
flowchart LR
  A["--set 누락"] --> B["01: 파드당 VU 200 사전할당 / 상한 2,000<br/>(기준: 20 / 150)"]
  A --> C["03: VU 300 / 3,000 · 주문 10% · POOL 100<br/>(기준: 20 / 150 · 1% · 20)"]
  B --> D["서버가 느려지면 VU 가 쌓여 k6 메모리 급증<br/>→ TS-127 의 k6 OOM (가능성 높음, 재현 확인 안 함)"]
  C --> E["12:58 prod-w2 SystemOOM 9건 (k6 8 · alloy 1)<br/>Job 실패 · 집계 0 · 2400초 대기"]
  style A fill:#fadbd8,stroke:#c0392b
  style E fill:#fdebd0,stroke:#b9770e
```

**Figure 32** — 옵션 누락의 연쇄. 정합성은 초과판매 0 · 중복결제 0 · ledger diff 0.00 이었으나 **I5f FAIL — `IN_PROGRESS` 로 남은 멱등키 6건**(40분 뒤에도 그대로)이 있었다. 요청이 중간에 끊기면 남는 known-limitations 4(정리 작업 없음)가 실제로 발생한 사례다. **정직한 정정**: 01 재측정들(TS-124 v1·v2, 0.2.7, TS-129 a·b·c, 3,500)을 "같은 조건"이라 적은 표기는 부정확했다. 시간 구성은 같고 VU 상한만 달랐다(기준 실행은 VU 150 에서 막혀 초과분을 `dropped_iterations` 로 버렸고 12-06 실행은 서버에 그대로 보냈다). 12-06 쪽이 더 가혹했으므로 개선 폭이 부풀려졌을 가능성은 낮지만, 옵션까지 같은 재측정(d)으로 보강했다(503 0건 · p95 90.2 ms). TS-127 의 k6 OOM 도 같은 기본값 때문일 가능성이 높다(재현은 확인하지 않았다). **교훈**: 실행 전 `loadgen.sh plan` 의 `공통:` 줄(이번에는 비어 있었다)을 기준 실행의 `manifest.json` `per_pod_env` 와 대조하고, Job 실패 감시(15초 주기)를 붙인다. 출처: [TS-130](../docs/troubleshooting/README.md#ts-130--작업자-실수-분산-생성기를-12-05-기준-실행의---set-옵션-없이-돌림-03-에서-prod-w2-노드-oom-9건-재발-01-재측정들의-같은-조건-표기는-부정확) · [`03-hpa-ts129/run1-INVALID-default-vus/`](../sre/reports/03-hpa-ts129/run1-INVALID-default-vus/).

---

## 5. 검증 방법론 — 구현자와 검증자를 분리한 Gate

**결론**: 구현 에이전트가 "완료"라고 보고해도 독립 검증 에이전트(`gate-verifier`)가 같은 명령을 다시 실행해 **ALL PASS 일 때만** Gate 를 통과시켰다. 그 결과 구현 측이 보지 못한 결함이 Gate 2·3·4 에서 실제로 나왔고, Gate 2·4 는 FAIL 로 한 번 남았다가 수정 후 **재검증으로 PASS** 했다. Gate 5 는 두 번 검증해 두 번 FAIL 이다.

아래 Figure 26 이 이를 보여 준다.

```mermaid
flowchart LR
    IMPL["구현 에이전트<br/>코드 · 인프라 · 증빙"] -->|"완료 보고"| GV{"gate-verifier<br/>독립 재실행 · 읽기 전용"}
    GV -->|"ALL PASS"| DONE["메인 세션이<br/>PROGRESS.md 를 DONE 으로 갱신"]
    GV -->|"FAIL 있음"| FIX["원인 수정 후 재검증<br/>또는 사용자 방침으로 이월"]
    FIX --> GV
    G2["Gate 2: 서킷브레이커 503 · Trivy 14<br/>→ 재검증 PASS (12-05)"] -.-> GV
    G3["Gate 3: 계약 누락 · fail-open"] -.-> GV
    G4["Gate 4: Tempo OOM · 트레이스 단절<br/>→ 재검증 PASS (12-05)"] -.-> GV
    G5["Gate 5: 12-05 FAIL → 12-06 재검증도 FAIL<br/>(원래 목표 유지)"] -.-> GV
    style G2 fill:#d5f5e3,stroke:#1e8449
    style G4 fill:#d5f5e3,stroke:#1e8449
    style G5 fill:#fadbd8,stroke:#c0392b
    style G3 fill:#fdebd0,stroke:#b9770e
    style DONE fill:#d5f5e3,stroke:#1e8449
```

**Figure 26** — Gate 체계의 루프와 실제 검증이 잡은 것. FAIL 은 기준을 낮추지 않고 원인을 수정한 뒤 재검증했다. Gate 5 는 사용자가 목표를 유지하기로 해서 미달이 FAIL 로 남았다. 출처: [`PROGRESS.md`](../PROGRESS.md) §1·§3-8-2.

아래 Table 9 에 정리했다.

**Table 9** — Gate 가 실제로 잡은 것과 비용 (출처: [`PROGRESS.md`](../PROGRESS.md) §1, [`minor-and-process.md`](../docs/troubleshooting/minor-and-process.md) §C)

| Gate | 검증이 잡은 것 | 처리 | 확인된 비용 |
|---|---|---|---|
| 0 | kubectl 버전 차이, `shellcheck` 없음, cp 메모리 33~40% | 미조치 | — |
| 1 | 백업 사이드카 requests/limits 누락, `part-of` 라벨 불일치, 토픽 수 11 → 실제 13, 계약의 MinIO 표기 | 해결 (Kafka 파드 라벨만 예외, TS-016) | 후속 재검증 때 `verify.sh` 가 운영 토픽에 마커를 남겨 DLQ 건수를 부풀림(O5) |
| 2 | **서킷브레이커가 정상 주문 35/60 을 503 으로 거절**, **Trivy CRITICAL 14**, dev 워커 CPU requests 82% → 재검증에서 exporter 사이드카 CRITICAL 1(TS-095) | 1차 FAIL → 수정 후 **2026-12-05 재검증 PASS**(앱 0.2.5, 서비스 이미지 CRITICAL 0 · HIGH 0) | 검증자가 `clean build integrationTest --rerun-tasks --no-build-cache` 와 Trivy 를 두 번 전부 재실행 |
| 3 | 계약 문서에 포트 30532·30080 누락, Gatekeeper 웹훅 fail-open, nginx·curl 이미지 CRITICAL | 문서는 해결, 나머지 미해결 | 병렬 작업 간섭으로 카나리 분석이 약 7분 차단(B-5) |
| 4 | **구현 완료 보고 뒤의 Tempo OOM CrashLoop**, 주문 트레이스의 Kafka 단절 | 1차 FAIL → **2026-12-05 재검증 PASS**(trace 40/40 연결, 쿼리 107 · 빈 결과 0) | 2026-12-04 조치 후 약 11분 관측 뒤 클러스터 정지로 재검증이 하루 이상 늦어짐 |
| 5 | 구현 측이 PASS 로 볼 수 있었던 정합성 수치를 검증자가 직접 재실행했고(02 100 VU · 재고 200: 201 = 200 = PAID 200 · 정합성 PASS), **쓰기·읽기·HPA 목표 미달**을 FAIL 로 판정. 12-06 재검증에서 문서와 원본 불일치 0건 | **12-05 FAIL, 12-06 재검증도 FAIL**. 목표는 낮추지 않음 | 12-06 라이브 확인: 게이트웨이 `MaxHeapSize` 591,396,864, `verify`·`smoke` PASS, chaos·loadgen 잔여물 없음 |

**비용(시간)**: Gate 별 소요 시간은 **기록하지 않았다 — 미측정**. 위 열은 문서에 남은 비용 사실만 적었다. Phase 0~4 의 첫 검증 기록은 2026-12-04, Gate 2·4 재검증은 2026-12-05, Gate 5 검증은 2026-12-05·06 이다([`PROGRESS.md`](../PROGRESS.md) 의 일자). 또한 구현 측이 스스로 잡은 것(TS-025·033·034·038)과 검증이 잡은 것(Tempo OOM, 서킷브레이커 503, 계약 누락)은 성격이 다르다 — 전자는 "측정 도구의 결함", 후자는 "구현자가 보지 않은 시점·경로의 결함"이었다.

---

## 6. 알려진 한계와 다음 단계

**결론**: 통합 테스트가 통과한 코드에도 저장소 교체 순간과 서비스 경계에서 초과판매·중복결제·장부 오차를 깨뜨릴 수 있는 구멍 11개가 있다. 코드 대조로 찾았고 Phase 5 에서 **한계 2(초과판매 214)와 5(15건)를 실험으로 재현**했다. 이후 개발 단계에서 한계 2 는 0.2.5 부터 E4d 초과판매 0 이 됐고, 한계 11 은 Boot 4 로 해소했다. 한계 3(E6 보존식 +59)·4(부하 중 고아 주문 1건)는 0.2.0 실험에서 재현됐다. 사용자 방침(측정 후 개발)에 따라 측정을 끝낸 뒤 고친 것이다.

아래 Table 10 에 정리했다.

**Table 10** — 알려진 한계 요약 (원문 [`known-limitations.md`](../docs/known-limitations.md), 심각도는 작성자 판단이며 측정값이 아님)

| # | 한 줄 | 깨질 수 있는 약속 | 심각도 | Phase 5 재현 |
|---|---|---|---|---|
| 1 | 대사가 장부 DB 안의 두 표만 비교해 유실 이벤트를 못 찾는다 | 장부 오차 0 | 높음 | 부분 (교차 대사 I6) |
| 2 | Redis 페일오버 시 응답한 재고 차감이 사라질 수 있다 | 초과판매 0 | 높음 | **재현됨** — 초과판매 214 (0.1.x E4d, §4.7). **0.2.5 E4d 는 0** |
| 3 | `min-replicas-to-write` 없음 → 고립된 옛 master 가 쓰기 수락 | 초과판매 0 | 중간 | **재현됨** — E6(0.2.0) 보존식 +59. 0.2.6 에서 `min-replicas-to-write 1` 적용(TS-123), partition1 초과판매 0 · I3 만료 후 0 |
| 4 | 결제·확정 후 저장 전 사망 주문을 정리하는 장치 없음 | 중복결제 0 | 높음 | E1(0.2.0): 부하 중 고아 주문 **1건** 관측. **12-23 수정**(주문 0.2.15, 15분 뒤 자동 환불) |
| 5 | 확정 응답 유실 시 환불됐지만 좌석은 팔린 상태 | 재고 정합성 | 중간 | **재현됨** — 0.1.x 부하에서 자연 발생 4~15건/실행 (02: 15건, 1.5%). TS-063 코드 수정 후 재측정 I4d **0**(E4d 2회 · 02 3회, `sre/reports/README.md` §6) |
| 6 | 서로 다른 토픽 사이의 순서 미보장 | 수신 측 가정 | 낮음~중간 | E5(0.2.2) 실행: 4,800 발행 = 4,800 소비. 순서 관련 값은 기록 없음 |
| 7 | DLQ 경로 3개 토픽뿐, 설정 누락 시 조용히 버림 | 감사 완전성 | 낮음~중간 | — |
| 8 | 입장 토큰 1회용 아님 · 6시간 유지 · `userId` 미인증 | 대기열 공정성 | 중간 | 부하 02 가 토큰 재사용에 의존(수요 1,500 = 500 x 3) |
| 9 | 컨트롤 플레인 1대 → 죽은 동안 PG 자동 승격 불가 | MTTR 목표 | 중간 | E3 는 CP 생존 조건에서만 측정, CP 장애는 미실행 |
| 10 | 모의 결제기의 멱등성이 프로세스 메모리 맵, 환불은 빈 함수 | 중복결제 0 | 높음(운영 전 필수) | — |
| 11 | Spring Framework 6.2.19 CRITICAL 2건(이미지당) | CRITICAL 0 | 높음 | — **해소**: Boot 4.0.10 / Framework 7.0.11, 서비스 이미지 CRITICAL 0 (Gate 2) |

배포 스모크에서 관찰한 O1~O5(재시도·DLQ 토픽이 그룹 간 공유돼 실패가 복제됨 등)와 Gate 2 의 G1(서킷브레이커)·G3(워커 오버커밋)은 같은 문서에 있다. G1 은 Phase 5 에서 원인이 확증됐다(파드당 bulkhead 25 초과분, Table 1).

아래 Table 11 에 정리했다.

**Table 11** — 유효한 측정이 없거나 미수행인 것 (2026-12-06 기준)

| 구분 | 항목 |
|---|---|
| 유효 측정 없음 · 미실행 | 읽기 **5,000 RPS**(미실행) · 게이트웨이 단일 파드 처리량 · 1,000~2,000 RPS 사이의 한계 RPS · 읽기 p95 < 50 ms 달성 여부. 3,500 RPS 는 12-05 두 시도가 무효(TS-127)였고 12-06 에 **1회**만 유효하게 쟀다(503 7.71%) · 토론이 정한 "주문 1,000건 trace 연결 재검증"은 이 문서에서 확인하지 못했다(Gate 5 재검증의 회귀 확인은 최근 주문 trace **60건**: CONNECTED 54 · NO_PUBLISH 6 · BROKEN 0) |
| 부분 입증 | HPA 연쇄 확장(12-06 분산 40파드: gateway 4→8 · queue 3→4, catalog 4 유지, 쓰기 서비스 미확장) |
| 미수행 (Phase 3) | Istio mTLS · Keycloak · 서비스의 Vault 실사용 · ArgoCD 의 GitHub Sync(소스는 클러스터 내부 스냅샷) |
| 미확인 | 알림 외부 발송(수신자 `null`) · curl 프로브 이미지 재스캔 |
| 이전 판에서 "미실행" 이었으나 이후 실행 | 읽기 스파이크(01) · HPA(03) · 소크(04) · E1 · E2 · E5 · E6 · PDB · 캐시 적중률 — Table 7 |

아래 Table 12 에 정리했다.

**Table 12** — 이월했거나 남은 것 (2026-12-06 기준)

| 항목 | 상태 | 근거 |
|---|---|---|
| Spring Boot 4 마이그레이션 · 트레이스 Kafka 전파 · 서킷브레이커 · bulkhead | **완료**(Gate 2·4 재검증, TS-058·065·066·068·111) | Table 2 |
| 쓰기 처리량 192.7 / 238.8 TPS (12-23) | **미해결** — 차단기는 고쳤고(TS-135) 다음 병목은 맥 CPU 로 확정(TS-140, 이후 207.4 / 206.4 TPS). 동기복제는 유지 | Table 7 |
| 읽기 병목 | 2,000 RPS 503 0건 · p95 90.2 ms 까지 개선(Figure 31). **p95 < 50 ms 미달**, 3,500 RPS 한계는 게이트웨이(HPA max 8, 노드 메모리 84%) | §3.4.0b |
| TS-126 영향 범위 | **해결** — 7개 서비스 Dockerfile 템플릿 근본 수정(0.2.7, dev 에서 확인) | §4.8 |
| 관측 범위 | gateway·catalog 는 prod 에서 Scouter 없음(OTel 100%) — 읽기 성능을 위해 치른 대가 | §3.4.0b |
| `IN_PROGRESS` 멱등키 | 6건 잔류(TS-130) — 한계 4 의 실발생. 12-23 에 끊긴 주문의 자동 환불을 배포했다 | §4.10 |
| nginx 사이드카·exporter HIGH | CRITICAL 0 이나 HIGH 26 · 8 잔존 | Table 1 |
| 한계 1·6·7·8·9·10 | 수정 기록 없음(Table 10) | `known-limitations.md` |
| 슬립·고장 알림 | 노드·복제·Vault·Redis 전환 규칙을 추가했다(TS-052). 외부 발송은 사용자 방침으로 하지 않는다 | Table 6 |
| Gate 5 | **FAIL (12-06 오후 재검증)** — 원래 목표 유지, 12-23 재검증도 FAIL: 쓰기 192.7 / 238.8 TPS. 쓰기 500 TPS 는 이 맥에서 나오기 어렵다고 본다(추정, TS-140). 읽기도 미달, HPA 는 노드 메모리에 막혀 7개 중 최대 6개(TS-143) | §3-8-2·§3-8-3 |

---

## 7. 재현 방법

**결론**: 클러스터 VM 은 지금 꺼져 있고(2026-12-23) `infra/ops` 의 `resume.yml` 로 켠다. 켠 뒤에는 상태 확인(`status.sh`·`smoke.sh`)과 접속 주소만 보면 되고, 처음부터 재구축하는 순서·코드 변경 후 절차는 [`HOWTOUSE.md`](../HOWTOUSE.md) 에 있다. 전체 정지 후 손으로 켜는 것은 12-22 에 성공했고, `resume.yml` 도 12-23 에 꺼진 상태에서 9분 19초 만에 성공했다. 호스트가 슬립하지 않도록 한 뒤 실행해야 한다(§4.6). Phase 5 재실행은 [`sre/README.md`](../sre/README.md)·[`sre/scripts/run-load.sh`](../sre/scripts/run-load.sh) 를 따른다.

| 목적 | 시작 문서 |
|---|---|
| 상태 확인 · 켜고 끄기 · 접속 주소 | [`HOWTOUSE.md`](../HOWTOUSE.md) §2~§3 |
| 처음부터 구축 | [`HOWTOUSE.md`](../HOWTOUSE.md) §5, [`infra/cluster/README.md`](../infra/cluster/README.md) |
| 서비스 코드 · 테스트 | [`services/README.md`](../services/README.md) |
| 개념을 먼저 이해 | [`edudoc/README.md`](../edudoc/README.md) |

### 7.1 슬라이드 덱 다시 만들기

**결론**: 덱의 원본은 [`slides.md`](./slides.md) 한 개이고, HTML·PDF·PPTX 는 모두 여기서 만든다. 클러스터는 필요 없다. 수치를 바꾸려면 `slides.md` 만 고친 뒤 `portfolio/build.sh` 를 실행한다.

```mermaid
flowchart LR
    S["slides.md (Marp)"] --> H["DEVOPS_Portfolio.html"]
    S --> P["DEVOPS_Portfolio.pdf"]
    S --> G["generate_ppt.py (python-pptx)"] --> X["DEVOPS_Portfolio.pptx"]
    M["figures/s-*.mmd"] -->|"mmdc"| I["figures/s-*.png"] --> S
    F["figures/fig-*.png · chart-*.png"] --> S
```

| 단계 | 명령 (저장소 루트에서) |
|---|---|
| 전체 | `portfolio/build.sh` |
| HTML | `marp --html --allow-local-files portfolio/slides.md -o portfolio/DEVOPS_Portfolio.html </dev/null` |
| PDF | `marp --html --allow-local-files --pdf portfolio/slides.md -o portfolio/DEVOPS_Portfolio.pdf </dev/null` |
| PPTX | `python3 portfolio/generate_ppt.py` (`slides.md` 를 파싱해 같은 내용으로 생성) |
| 슬라이드 전용 그림 | `figures/s-*.mmd` → `mmdc -b white -s 2` (기존 `fig-*` 는 `figures/render.sh`) |

- 로컬 이미지가 있으므로 `--allow-local-files` 가 필요하다. HTML 은 이미지를 상대 경로로 참조하므로 `portfolio/` 안에서 열어야 한다.
- `marp` 는 stdin 이 열려 있으면 멈춘 일이 있어 `</dev/null` 로 실행한다(이 세션에서 2분 넘게 응답 없음을 겪었다).
- 쪽수 확인: `python3 -c "import pypdf;print(len(pypdf.PdfReader('portfolio/DEVOPS_Portfolio.pdf').pages))"` — 이 값이 `slides.md` 슬라이드 수(30)와 같아야 한다(macOS `mdls` 는 이 파일에서 `(null)` 을 돌려줬다).
- `python-pptx` 는 이 호스트의 기본 `python3`(anaconda, 1.0.2)에 이미 설치돼 있어 venv 를 만들지 않았다. 없으면 `python3 -m venv portfolio/.venv && portfolio/.venv/bin/pip install python-pptx pillow` 후 `PY=portfolio/.venv/bin/python portfolio/build.sh` (`.venv/` 는 커밋하지 않는다).
- 슬라이드 13~17 과 부록 A·B 가 읽기 경로(TS-124~129)를 다룬다. 이전의 "catalog L1 결과 반영 예정" 자리표시는 실측으로 교체했다. 새 그림은 `figures/s-ts129-debate.mmd`(build.sh 가 PNG 로 변환)와 `figures/chart-ts129-503.png`(`make_charts.py`)다.
- **PPTX 의 그림은 PNG 가 아니라 PPT 도형이다**(2026-12-24). `deckfig/` 가 `.mmd` 원본과 차트 값을 읽어 슬라이드 안에 상자와 화살표로 만든다. PNG 는 HTML·PDF 에만 쓴다. 차트 값이 matplotlib 스크립트와 같은지는 `cd portfolio && python3 -m deckfig.charts` 로 확인한다.
- **확인 범위**: 목표는 Google Slides 이고 글꼴은 Noto Sans KR 이다. LibreOffice(Docker)로 렌더해 전 쪽을 봤다(2026-12-24). 실제 Google Slides 에서는 아직 열어 보지 않았다. HTML·PDF 는 이번에 다시 만들지 않았다.

### 7.2 직무별 덱 4종 (PPTX) 다시 만들기

**결론**: 관측 · DevOps/DevSecOps · SRE · 미들웨어 각각, 처음 보는 면접관에게 "이 프로젝트에서 무엇을 했는가"를 직무 관점으로 설명하는 독립 덱을 `portfolio/roles/` 에 두었다. 제출물은 **PPTX 4개**이며 그림은 모두 PPT 도형이고(실측 대시보드 캡처 1장 제외) PDF 는 남기지 않는다. 통합 덱(`slides.md`)은 그대로다.

| 직무 | 원본 (Marp) | 산출물 | 슬라이드 |
|---|---|---|---|
| 관측 | [`roles/slides-observability.md`](./roles/slides-observability.md) | `roles/DEVOPS_Portfolio_Observability.pptx` | 15 |
| DevOps · DevSecOps | [`roles/slides-devsecops.md`](./roles/slides-devsecops.md) | `roles/DEVOPS_Portfolio_DevSecOps.pptx` | 15 |
| SRE | [`roles/slides-sre.md`](./roles/slides-sre.md) | `roles/DEVOPS_Portfolio_SRE.pptx` | 19 |
| 미들웨어 | [`roles/slides-middleware.md`](./roles/slides-middleware.md) | `roles/DEVOPS_Portfolio_Middleware.pptx` | 17 |

| 단계 | 명령 (저장소 루트에서) |
|---|---|
| 4개 전체 재생성 | `portfolio/roles/build.sh` (추가 차트 → Mermaid → PPTX 순) |
| 넘침 눈 확인(선택) | `CHECK_PDF=1 portfolio/roles/build.sh` — 임시 디렉터리에 PDF 를 만들어 쪽수만 비교하고 지운다 |
| PPTX 정적 검사 | `python3 portfolio/roles/check_pptx.py portfolio/roles/slides-sre.md portfolio/roles/DEVOPS_Portfolio_SRE.pptx [--png 디렉터리]` |

- 직무 전용 그림: `roles/figures/r-*.mmd`(mmdc) 와 `roles/figures/make_role_charts.py`(matplotlib 3종). 나머지는 `portfolio/figures/` 를 재사용한다. 새 아이콘은 추가하지 않았다.
- `roles/generate_role_ppt.py` 는 `generate_ppt.py` 의 파서를 재사용하고, 글꼴 폭으로 줄 수를 추정해 표·목록 높이를 계산한다.
- **확인 범위**: §7.1 과 같다. 조판은 `python3 portfolio/deckfig/check.py <파일.pptx>` 로도 검사한다. 발표용 모음과 검토 기록은 [`HUMAN/`](../HUMAN/README.md) 에 있다.

---

## 부록 A. 문서 지도

아래 Table 13 에 정리했다.

**Table 13** — 이 보고서가 인용하는 문서

| 영역 | 문서 |
|---|---|
| 상태·계약 | [`PROGRESS.md`](../PROGRESS.md) · [`CONTRACTS.md`](../CONTRACTS.md) · [`docs/platform-contract.md`](../docs/platform-contract.md) |
| 구축 | [`infra/cluster/`](../infra/cluster/README.md) · [`infra/data-ha/`](../infra/data-ha/README.md) · [`infra/k8s/`](../infra/k8s/README.md) · [`infra/cicd/`](../infra/cicd/README.md) |
| 보안 · 관측 · 서비스 | [`secops/`](../secops/README.md) · [`observability/`](../observability/README.md) · [`services/`](../services/README.md) |
| SRE | [`sre/`](../sre/README.md) · 실측 [`sre/reports/`](../sre/reports/README.md) · 런북 [`sre/runbooks/`](../sre/runbooks/) |
| 문제 · 한계 | [`troubleshooting/`](../docs/troubleshooting/README.md) · [`minor-and-process.md`](../docs/troubleshooting/minor-and-process.md) · [`known-limitations.md`](../docs/known-limitations.md) |
| 교재 · 사용법 | [`edudoc/`](../edudoc/README.md) · [`edudoc/REVIEW.md`](../edudoc/REVIEW.md) · [`HOWTOUSE.md`](../HOWTOUSE.md) |
| 증빙 원문 | [`docs/evidence/`](../docs/evidence/) phase0~4 · [`sre/reports/`](../sre/reports/) (Phase 5) |
| 이 보고서 | [`figures/`](./figures/) · [`PHASE5-PLACEHOLDERS.md`](./PHASE5-PLACEHOLDERS.md)(채움 이력) |

## 부록 B. 문서 간 수치 차이 (발견한 대로)

아래 Table 14 에 정리했다.

**Table 14** — 같은 사실을 다르게 적은 곳. 이 보고서는 증빙 원문 쪽을 따랐다.

| 항목 | 한쪽 | 다른 쪽 | 보고서의 선택 |
|---|---|---|---|
| 에이전트 적용 후 파드 메모리 증가 | `PROGRESS.md`: +100~130 Mi | 증빙 `prod-before/after.txt` 의 edge-gateway 평균 +80 | 두 값을 모두 적음(Figure 16) |
| 롤백 분석 실패 감지 시간 | `infra/cicd/README.md`: 19.4~20.4 s | `drill-bad-run1-summary.json`: 20.7 s | 배포→복귀 합계(20.2~21.9)만 인용 |
| Phase 1 이 만든 토픽 수 | `CONTRACTS.md` 매핑표: 11개 | Gate 1 실측·`PROGRESS.md`: 13개 | 13 |
| TS-045 상태 | `PROGRESS.md`: "해결 (재검증 전)" | 트러블슈팅 요약표: "부분 해결" | "부분 해결(재검증 전)" |
| `HOWTOUSE.md` Grafana 접속 | "Phase 4 설치 중 — 아직 접속 불가" | Phase 4 대시보드 캡처 존재 | 캡처를 따름(문서가 낡음) |
| TS-046 복구 수치 | 이전 판: "복구 진행 중" | 본문 완성: 9분·15분·20분·34분 | **해소** — 확정 수치(§4.6) |
| 한계 2·3·5·9 "재현 안 됨" | 이전 판: 코드 대조뿐 | `known-limitations.md` 의 "실험 결과(2026-12-04)" 줄 | **해소** — 2·5 재현, 3 미실행, 9 CP 생존 조건 한정 |
| Table 6 쿼리 수 · 알림 규칙 | 이전 판: 98개 실행 · 빈 결과 5 · 규칙 45 (2026-12-04) | Gate 4 재검증(2026-12-05): **107개 · 빈 결과 0 · 규칙 58** | **해소** — 최신 값으로 교체, 이전 값은 Table 6 에 병기 |
| `docs/troubleshooting/README.md` 색인의 TS-007·027·042·045 상태 | 색인: 부분 해결·미해결(2026-12-04 시점 문구) | `PROGRESS.md` Gate 2·4 재검증 PASS | `PROGRESS.md` 를 따름(색인이 낡음) |
| 보고서 Phase 5 자리표시 | 이전 판: Phase 5 자리표시 16개 | 이 판: 전부 채움 또는 "미실행" | **해소**([`PHASE5-PLACEHOLDERS.md`](./PHASE5-PLACEHOLDERS.md)) |
