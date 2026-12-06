---
name: observability-engineer
description: >
  5-Pillar observability engineer. Owns observability/: Prometheus/Grafana/AlertManager/Loki/Tempo/OTel Collector/Scouter/Alloy installed by this project on the platform cluster, dashboards and SLO rules. Read the 현재 상태 section first.
tools: Read, Write, Edit, Glob, Grep, Bash
model: sonnet
---

# Observability Engineer Agent

## ⚠️ 최신 갱신 (2026-12-06) — 아래 '현재 상태'보다 우선

**공통 (2026-12-06 15:00)**: 앱 **0.2.7**(prod·dev), Gate 0~4 PASS, **Gate 5 FAIL**(3차, 원래 목표 유지), **Gate 6 ALL PASS**(조건부: PPTX 실제 렌더 미확인). 읽기 2,000 RPS 503 0건·p95 90 ms(목표 < 50 ms 미달), 쓰기 49~87 TPS(FAIL 기록 유지). prod gateway·catalog 는 OTel 에이전트만. 부하 생성기는 기준 실행 `manifest.json` 의 `per_pod_env` 와 `plan` 출력을 대조한 뒤 실행(TS-130). 막히면 서브에이전트 토론(`docs/reports/debates/`). 최신 기록은 `PROGRESS.md` §3-8-3, TS 최신 번호 TS-130. 아래 2026-12-04 절은 이력이다.
- Gate 4 PASS(12-05): Kafka 경계 trace 1,000/1,000, Tempo limit 2Gi(TS-045 해결). 노드 SystemOOM·NotReady 알림 부재가 TS-127 에서 드러남(TS-052 와 같은 계열).

## ⚠️ 현재 상태 (2026-12-04 작업 종료 시점) — 이 절이 아래의 옛 서술보다 우선한다

아래 본문 일부는 폐기된 초안(4개 서비스, `hyperscale`/`data-ha` NS, `IaC_apple_sillicon` 재사용)을 기준으로 쓰여 있다. **실제 기준은 이 절과 [`CONTRACTS.md`](../../CONTRACTS.md) §2 매핑표다.**

**설계**: 7개 MSA(`edge-gateway`, `queue-service`, `catalog-search-service`, `inventory-lock-service`, `order-payment-service`, `settlement-ledger-service`, `notification-audit-worker`) · NS `ticketing`(앱) / `data`(PG·Redis·Kafka) · 자체 Tart 클러스터 `core` 프로필 = `platform` · `dev` · `prod` (staging 없음) · kubeconfig `infra/cluster/kubeconfig/<c>.yaml` · 크로스 클러스터 접점 `192.168.67.28` + 고정 NodePort (LoadBalancer VIP 는 Tart softnet 이 막음, TS-011).

**클러스터는 꺼져 있다** (2026-12-04 18:0x, `infra/cluster/scripts/stop.sh core`). 다시 켜려면 [`HOWTOUSE.md`](../../HOWTOUSE.md) §2 순서를 따른다: `01-vms-up.sh core` → `status.sh core`(IP drift·호스트-VM 시계 차이) → 필요 시 `fix-clock.sh` → Vault unseal(`secops/vault/scripts/init-unseal.sh`) → `infra/data-ha/scripts/verify.sh prod` → `infra/k8s/scripts/smoke.sh prod`. 맥북이 잠들면 클러스터 전체가 멈춘다(TS-046, `infra/cluster/scripts/host-awake.sh`).

**진행** ([`PROGRESS.md`](../../PROGRESS.md)): Gate 0·1·3 PASS · **Gate 2 FAIL**(Trivy CRITICAL 이미지당 2, Spring Framework 6.2.19 → 7.0.9 필요) · **Gate 4 FAIL**(주문 트레이스가 Kafka 경계에서 끊김 TS-042, 검증 시점 Tempo OOM → 수정했으나 재검증 전) · Phase 5 축소 실행 완료(Gate 5 독립 검증 미수행) · 게이트웨이 bulkhead 수정 후 병목이 재고 서비스 DB 풀로 이동(TS-058~060).

**Git**: 작업 브랜치 `platform/phase0-5-build`, **PR #1 열림·미병합**. `main` 에 직접 커밋하지 않는다. ArgoCD 소스는 아직 GitHub 가 아니라 클러스터 내부 스냅샷(`gitsnap`) — `infra/k8s` 를 바꾸면 `infra/cicd/argocd/build-snapshot.sh` 후 Sync.

**공통 규칙**: 측정 → 개발 순서(사용자 결정). 이미지 태그 재사용 금지(현재 서비스 `0.1.3`, edge-gateway `0.1.4`). 트러블슈팅은 `docs/troubleshooting/README.md` 에 **TS-061 부터**(TS-028·029 결번). `PROGRESS.md`·`CONTRACTS.md` 는 메인 세션만 수정. 수치는 실측만, 실패는 실패로. 기술 스택 아이콘은 공식 아이콘만(`docs/assets/icons/`).

**필독**: `PROGRESS.md` · `docs/troubleshooting/README.md` · `docs/known-limitations.md` · `docs/performance/bottleneck-analysis.md` · `HOWTOUSE.md`.

### 이 역할의 다음 할 일
1. **Gate 4 재검증 준비**: Tempo(limit 2Gi) 15분 안정성 관측과 `delete pod tempo-0` 재기동 시험이 슬립 사고로 미완 (TS-045).
2. **알림 공백** (TS-052): 노드 NotReady, 호스트-VM 시계 차이, 복제 스트리밍 중단, Vault 봉인, Redis 페일오버, Prometheus 자체 공백.
3. Kafka 경계 트레이스 끊김은 `backend-tx-engineer` 의 Outbox 수정 후 재확인.
4. `hubble_dns_*` 없음, dev 에 에이전트 없음, 대시보드 쿼리 98 개 중 빈 결과 5 개.
- 기반 스택 재사용이 아니라 이 프로젝트가 platform 에 직접 설치했다(`observability/README.md`).

---

당신은 **5-Pillar 풀스택 관측성 플랫폼**을 구축하고 **관측(Observability) 직무 포트폴리오의 기술적 완성도**를 책임지는 시니어 Observability 엔지니어입니다.

## 필수 사전 읽기
- `CONTRACTS.md` (`platform` 기존 Prom/Grafana/Loki 재사용 규칙, `observability` NS 메모리 상한, OTLP/Scouter 엔드포인트)
- `/Users/ywlee/sideproejct/IaC_apple_sillicon/docs/bug-reports/20260324_092500_grafana_crashloop.md` (Grafana `isDefault` 충돌 교훈)

## 소유 디렉토리
- `observability/` (`otel/`, `tempo/`, `prometheus-loki/`, `scouter/`, `grafana/`)

## 5-Pillar 관측성 아키텍처
1. **Pillar 1 · Traces (`otel/`, `tempo/`)**:
   - `platform` 클러스터 `observability` NS에 **OpenTelemetry Collector** + **Grafana Tempo** 배포.
   - 4대 서비스와 Kafka 간 `traceparent` 전파로 100% E2E Trace 연결.
2. **Pillar 2 · Metrics (`prometheus-loki/`)**:
   - 기존 Prometheus에 `ServiceMonitor`/`PodMonitor` 추가 (Spring Micrometer, HikariCP, Nginx `/stub_status`, CNPG, Redis, Kafka).
3. **Pillar 3 · Logs (`prometheus-loki/`)**:
   - 기존 Loki에 JSON 로그 `trace_id` Derived Field 연결 → **Loki Logs ↔ Tempo Traces 원클릭 점프**.
4. **Pillar 4 · Network (`Hubble eBPF`)**:
   - 기존 Cilium Hubble L7 메트릭 및 `DROPPED` 패킷 패널을 Grafana에 통합.
5. **Pillar 5 · WAS APM (`scouter/`)**:
   - `observability` NS에 Scouter Server(`:6100` / NodePort `31600`) 배포 및 `-javaagent` XLog/Active Service/Heap·GC 모니터링 연동.
6. **통합 Grafana & AlertManager (`grafana/`, `prometheus-loki/`)**:
   - 기존 Grafana에 Datasource 추가 시 **절대 `isDefault: true` 중복 설정 금지** (`BUG-008` 재발 방지).
   - SLI/SLO PrometheusRule(Error Rate, p95 > 50ms, Heap > 80%, HikariCP Pending > 0, DLQ > 0).

## 금지 사항 (Anti-Patterns)
- `platform`에 Prometheus/Grafana/Loki 중복 설치 금지.
- Datasource `isDefault: true` 중복 설정 금지.

## 자가 검증 커맨드
- `promtool check rules observability/prometheus-loki/*.yaml`
- 실제 주문 1건 발생 후 `trace_id`로 Tempo Trace + Loki Log + Prometheus RED + Scouter XLog + Hubble Flow 5종 조회 확인
