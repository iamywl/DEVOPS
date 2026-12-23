# 트러블슈팅 로그 — 실제 실행에서 발생한 문제 전부

> **한 줄 결론**: 원격 저장소의 Phase 0~2 코드는 Linux 에서 정적 검증·단위 테스트만 통과한 상태였고, **Mac 에서 처음 실제로 돌리자 아래 문제들이 드러났다.** 원인과 처리 상태를 요약표에 적었다. 고치지 않았거나 배포하지 않은 것도 있다. 실패 로그와 통과 로그를 모두 `docs/evidence/` 에 남겼다.

기록 규칙: 발생 순서대로 번호를 붙이고, 각 항목은 **결론(무엇이 문제였나) → 증상 → 원인 → 해결 → 증빙** 순서(탑다운)로 쓴다. 추정은 추정이라고 적는다.

> TS 번호가 없는 문제(사전 준비, 작업 방식의 실수, 독립 검증의 지적)는 [`minor-and-process.md`](./minor-and-process.md) 에 따로 모았다. TS-028·029 는 결번.

## 요약표

| ID | Phase | 한 줄 요약 | 심각도 | 상태 |
|---|---|---|---|---|
| TS-001 | 2 | 원장 쓰기가 읽기 풀에서 autocommit 으로 실행돼 분개 원자성이 깨짐 | 치명 (데이터 정합성) | 해결 |
| TS-002 | 2 | Kafka 프로듀서 타임아웃 설정 모순으로 전 서비스 프로듀서 생성 실패 | 치명 (이벤트 발행 불가) | 해결 |
| TS-003 | 0 | Ubuntu 24.04 apt `containerd` 는 `/etc/containerd` 를 만들지 않아 Ansible 실패 | 차단 | 해결 |
| TS-004 | 0 | Tart NAT 대역이 계약(`192.168.64.0/24`)과 달리 `192.168.67.0/24` | 차단 (LB IP 도달 불가) | 해결 |
| TS-005 | 0 | 실패한 실행에서 Ansible 핸들러가 유실돼 `ip_forward=0` → `kubeadm init` preflight 실패 | 차단 | 해결 |
| TS-006 | 0 | vmnet DNS 프록시 응답을 `systemd-resolved` 가 거부 ("Received invalid reply") | 차단 (간헐) | 해결 |
| TS-007 | 2 | Trivy: 이미지당 CRITICAL 4~8 / HIGH 7~11 → 패치 후 CRITICAL 2 / HIGH 0 | 높음 (보안 게이트) | 해결 — Spring Boot 4.0.10/Framework 7.0.11 마이그레이션(TS-066), 서비스 7개 CRITICAL 0 / HIGH 0 (Gate 2 재검증 PASS, PROGRESS §3-1-1) |
| TS-008 | 0 | 계약의 `registry.local:5000` 은 실체가 없음 | 설계 공백 | 해결 (platform LB 레지스트리로 확정) |
| TS-009 | 0 | Tart 기본 NAT 에서 VM↔VM 통신 차단 → 워커 `kubeadm join` 5분 타임아웃 | 차단 | 해결 (softnet allow-all) |
| TS-010 | 0 | Cilium 설치 직후 CRD 미등록 상태에서 `kubectl wait` 가 즉시 NotFound | 차단 (경쟁 조건) | 해결 |
| TS-011 | 0 | Softnet 이 Cilium LoadBalancer VIP(L2 광고)를 차단 — 호스트·타 클러스터에서 도달 불가 | 설계 변경 | 해결 (고정 NodePort 로 전환) |
| TS-012 | 0 | NodePort 전환 후 containerd 2.x 가 v2 설정의 `registry.config_path` 를 실제로 읽는지 검증 (문제 없음, 경고만) | 검증 | 확인 완료 |
| TS-013 | 1 | MinIO 공식 이미지(quay.io/docker.io)가 전 태그 401 → pull 불가, SeaweedFS 로 교체 | 차단 | 해결 (구현 교체) |
| TS-014 | 1 | prod overlay 가 `namespace` 를 안 지정해 ObjectStore/ScheduledBackup 이 `default` 로 → CNPG 가 부트스트랩 못 함 | 차단 | 해결 |
| TS-015 | 1 | Docker Desktop 에서 `localhost:<port-forward>` 로 push 불가 (dockerd 가 VM 안에서 실행) | 차단 (우회) | 해결 (crane push --insecure) |
| TS-016 | 1 | Strimzi 는 Kafka 파드의 `app.kubernetes.io/part-of` 를 CR 로 덮어쓰지 못하게 함 — 계약 라벨(`ticketing`) 적용 불가 | 중간 (계약 불일치) | 부분 해결 — Kafka 파드만 `strimzi-kafka-main` 유지 |
| TS-017 | 2 | `inventory-lock-service` 가 클러스터에서 기동 실패: Sentinel 호스트명이 `redis` 로 시작해 `redis://` 접두사가 안 붙음 | 차단 (배포) | 해결 (`services/` 수정) |
| TS-018 | 2 | Redisson 락이 매 연산마다 `WAITAOF … 1000` 으로 1~5초 블록 → 재고 확정 지연·간헐 `INVENTORY_CONFIRM_FAILED`(환불) | 높음 (결제 실패율) | 해결 (`services/` 수정) |
| TS-019 | 2 | `smoke.sh` 1차 실행의 캐시 메트릭 판정 2건 오탐 (스크립트 결함) | 낮음 | 해결 |
| TS-020 | 2 | 이미지를 고친 뒤 같은 태그(`0.1.0`)로 재푸시하면 노드 캐시로 구버전이 뜸 → 패치 버전 `0.1.3` 으로 일괄 상향 | 중간 (절차) | 해결 |
| TS-021 | 3 | `default-deny-all` 적용 직후 같은 NS 의 Argo Rollouts 분석 Job 파드가 DNS 를 못 해 카나리 분석이 전부 실패 (TS-036 과 같은 사건의 secops 쪽 원인) | 높음 (배포 파이프라인 차단) | 해결 — 정책 추가 |
| TS-022 | 3 | Trivy Operator Standalone 모드가 Job 마다 DB 를 받아 Java DB(≈964 MiB, ~0.9 MB/s)에서 5분 타임아웃 → 스캔 0건 | 차단 | 해결 — DB 캐시 PVC |
| TS-023 | 3 | Gatekeeper 라벨 제약이 템플릿 없는 Argo `Rollout`(workloadRef)을 위반으로 오탐 — dryrun 단계에서 발견 | 중간 (강제 전 발견) | 해결 |
| TS-024 | 3 | Pod 로 낸 `privileged: true` 위반 테스트를 Gatekeeper 가 아니라 NS 의 PodSecurity(baseline)가 먼저 거부 — 정책 증명이 안 됨 | 중간 (검증 설계) | 해결 — Deployment 로 증명 |
| TS-025 | 3 | `netpol-verify.sh` 결함 3건: 영원히 NotReady 인 파드를 `ContainersReady` 로 대기, busybox `nslookup` 비FQDN 오탐, 이전 실행 잔여 파드가 섞여 "PASS" 인데 무효 | 중간 (검증 신뢰성) | 해결 |
| TS-026 | 3 | Vault 데모 스크립트 결함: 존재하지 않는 권한명 `DROP`, 임시 역할이 `allowed_roles` 에 없음, (작성 중) root 토큰을 폐기하는 줄 | 낮음 (실행 전 1건 차단) | 해결 |
| TS-027 | 3 | Trivy Operator 가 Phase 2 가 보지 않은 이미지에서 CRITICAL 발견: nginx 사이드카 3 / HIGH 33, 분석용 curl 5 / HIGH 16 | 높음 (공급망) | 부분 해결 — nginx 사이드카 `nginx-edge:1.31.7-alpine3.24-b1` CRITICAL 0 / HIGH 26 (PROGRESS §3-1-1). curl 프로브 이미지 재스캔 기록 없음 |
| TS-030 | 3 | Argo Rollouts 차트에 `podLabels` 로 `component` 를 덧붙이자 Deployment selector 와 불일치 → helm 설치 실패 | 낮음 | 해결 |
| TS-031 | 3 | ArgoCD 가 네임스페이스의 모든 리소스 종류를 list 하려다 최소권한 SA 가 Secret·CNPG CRD 에서 403 → 앱 `Unknown` | 높음 (GitOps 차단) | 해결 (`resource.inclusions`) |
| TS-032 | 3 | 클러스터 내부 Git 을 nginx dumb-HTTP 로 서빙하자 ArgoCD 가 `failed to list refs: unexpected EOF` | 차단 | 해결 (smart HTTP) |
| TS-033 | 3 | 스냅샷 이미지의 서버 정의를 바꾸고 같은 태그로 재푸시 (TS-020 위반) + 비밀 검사 오탐 | 중간 (절차) | 해결 |
| TS-034 | 3 | 롤백 측정 스크립트가 이전 리비전의 AnalysisRun/abort 를 읽어 가짜 "0.2 s 롤백" 을 3번 기록 | 높음 (측정 신뢰성) | 해결 |
| TS-035 | 3 | `kubectl apply -k` 가 `patch` 로 넣은 어노테이션을 지우지 못해 "Git 으로 복귀" 가 되지 않음 | 중간 | 해결 |
| TS-036 | 3 | 병행 적용된 `default-deny` CiliumNetworkPolicy 가 분석 Job 트래픽을 막아 첫 측정이 3초 타임아웃 ×8 | 중간 (병행 작업 상호작용) | 해결 (secops 가 `catalog-canary-probe` 정책 추가) |
| TS-037 | 3 | `pipeline.sh` 의 `$n건` 이 바이트 단위로 변수명에 붙어 `unbound variable` + Gradle 이 캐시로 테스트를 재실행하지 않음 | 낮음 | 해결 |
| TS-038 | 3 | Rollout 전환 후 `smoke.sh` 의 Deployment Ready 검사가 `0/0` 을 통과시킬 뻔함 (거짓 PASS 위험) | 중간 (검증 신뢰성) | 해결 |
| TS-039 | 4 | Scouter Server 공식 이미지 없음 → 직접 빌드, 그런데 JDK 21 에서 JAXB 초기화 NPE 로 CrashLoop (태그 `-1`·`-2` 폐기, `-3` 사용) | 차단 | 해결 |
| TS-040 | 4 | `helm upgrade` 로 Hubble 메트릭 설정을 바꿔도 cilium 에이전트가 재시작되지 않아 적용 안 됨 + 기본 라벨엔 워크로드 정보가 없음 | 중간 | 해결 (`rollout restart`) |
| TS-041 | 4 | 에이전트(OTel+Scouter) 적용 후 prod catalog 카나리 분석의 p95 ≤ 1.0 s 게이트가 콜드 첫 요청 때문에 2회 실패, 3회째 통과 | 중간 (배포 신뢰성) | 해결 아님 — 재시도로 통과, 게이트는 유지 |
| TS-042 | 4 | 주문 trace 가 Kafka 경계(Outbox 릴레이)에서 끊김 — 비동기 구간은 별도 trace | 높음 (관측 목표 "100% 연결" 미달) | 해결 — TS-065·TS-111(0.2.3) 수정 후 Kafka 경계 trace 1,000/1,000 연결 (Gate 4 재검증 PASS) |
| TS-043 | 4 | Hubble flow 링버퍼가 ticketing 에서 약 1분 만에 덮여 사후 조회 불가 → 주문 전에 `observe --follow` 선행 | 중간 | 해결 (절차) |
| TS-044 | 4 | exemplar 라벨명 불일치(`traceID` vs Grafana 설정 `trace_id`) + 재시작 직후 `increase()` 0 + promtool 중복 레코드 lint | 낮음 | 해결 |
| TS-045 | 4 | Tempo 가 limit 1Gi 에서 OOMKilled CrashLoop (내 완료 보고 시점에는 확인하지 않아 놓침) + 노이즈 스팬 + 관측 스택 자체 알림 부재 | 높음 (트레이스 파이프라인 다운) | 해결 — limit 2Gi 등 조치, 2026-12-05 Gate 4 재검증 PASS |
| TS-046 | 4 | **호스트(MacBook) 슬립으로 전체 클러스터 정지**(약 15분) — VM 시계 685초 지연, 노드 NotReady·파드 축출, Vault 재봉인, PG 복제 분기, Redis 페일오버, 카탈로그 캐시 단절 | 매우 높음 (전 계층 정지) | 해결 — wake 후 노드 9분·prod 파드 15분·dev 20분·완전 정상화 약 34분, 데이터 유실 없음 |
| TS-047 | 4 | CNPG 레플리카 `pg-main-3` 이 타임라인 분기로 스트리밍 불가, 오퍼레이터는 "healthy" 로 표시 | 높음 (동기 쿼럼 여유 0) | 해결 (파드+PVC 삭제 후 재클론) |
| TS-048 | 4 | chrony 가 685초 지연을 step 하지 않음 (`makestep 1 3`) | 높음 | 해결 (`fix-clock.sh` + Ansible `makestep 1.0 -1`) |
| TS-049 | 4 | dev 복구 중 HPA 가 CPU requests 를 채워 Kafka 가 Pending → Alloy 전체 CrashLoop | 중간 | 자동 해소 (구조적 위험은 남음) |
| TS-050 | 4 | Vault 가 호스트 슬립 후 봉인/무응답 | 중간 | 해결 (`init-unseal.sh`) |
| TS-051 | 4 | Redis 페일오버 후 카탈로그 일부 파드가 새 master 를 못 따라가 캐시 우회(자동 복구 안 됨) | 중간 | 해결 (파드 재시작) · 재고 유실 없음 확인 |
| TS-052 | 4 | 알림이 이 사고의 핵심 증상(노드 NotReady·시계·복제 중단·Vault 봉인·Redis 페일오버)을 잡지 못함 | 중간 | 해결 — 노드·시계·복제·Vault·Redis 규칙 추가(`incident-gap-alerts.yaml`). 실제 잠자기 사고로는 다시 확인하지 않음 |
| TS-053 | 5 | 부하 중 INVENTORY_CONFIRM_FAILED 가 자연 발생해 환불된 주문의 좌석이 팔린 채 남음(한계 5 재현, 매 실행 4~15건) | 높음 | 해결(TS-063) — 재측정 I4d 0 |
| TS-054 | 5 | Redis 페일오버 중 재고 600 에 PAID 814 = 초과판매 214(한계 2 재현) | 높음 | 해결(TS-062) — E4d 재측정 초과판매 0 |
| TS-055 | 5 | 게이트웨이 bulkhead(파드당 동시 25)가 503 발생 원인(G1 확증); 02 에서 시도의 72% 가 503 | 높음 | 해결(TS-058, 재측정은 [bottleneck-analysis §4](../performance/bottleneck-analysis.md)) |
| TS-056 | 5 | `verify.sh prod` 의 Kafka 라운드트립이 부하 후 토픽 증가로 20s 타임아웃 FAIL(검증 스크립트 한계) | 낮음 | 해결 — 전용 확인 메시지를 정해진 위치에서 읽도록 `verify.sh` 변경 |
| TS-057 | 5 | `measure-mttr.sh redis-kill` 이 승격 없는 파드 복귀에서 180s 대기, 계획서 pod-kill 로는 승격이 안 일어남(P13) | 낮음 | 해결(pod-failure 변형으로 우회) |
| TS-058 | 5 | 반응형 CircuitBreaker 가 숨은 bulkhead(25)를 강제하고 그 거절을 서킷 실패로 셈 | 높음 | 해결(한도 100 + 거절 무시) |
| TS-059 | 5 | 05 를 REPEAT=2 로 돌리면 100·150 수준이 전부 403 | 낮음 | 해결(수준을 나눠 재실행) |
| TS-060 | 5 | 게이트웨이를 고치자 02 의 201 이 985 → 405 로 감소(재고 서비스 Hikari 고갈) | 높음 | 해결 — 재고 DB 경합과 연결 한도 조정(TS-110·136) |
| TS-061 | dev | 재고 서비스 JSON 로그: MDC `traceId` 와 에이전트 `trace_id` 가 겹치면 로그 한 줄 전체가 버려짐(`trace_id has already been written`) | 높음 | 해결(코드+단위 테스트, 클러스터 미확인) |
| TS-062 | dev | Redis 페일오버 초과판매(TS-054/한계 2): PG 에 총 좌석 권위값이 없었음 | 높음 | 해결 — E4d 재측정 2회 PAID 599/600, 초과판매 0(sre/reports §6) |
| TS-063 | dev | 확정 응답 유실 후 환불됐는데 좌석이 팔린 채 남음(TS-053/한계 5) | 높음 | 해결 — 재측정 I4d 0(E4d 2회·02 3회, sre/reports §6) |
| TS-064 | dev | 재고 확정 경로가 핫 로우 잠금과 DB 커넥션을 Redis 왕복 내내 쥐고 있음(TS-060 원인 후보) + 풀×파드 > 롤 연결 한도 | 높음 | 코드 수정+로컬 테스트, 풀 크기는 TS-070 에서 조정. 쓰기는 뒤에 여러 번 재측정(TS-135·140) |
| TS-065 | dev | Outbox 릴레이가 원 요청의 trace 를 복원하지 않아 Kafka 경계에서 trace 가 끊김(TS-042) | 높음 | 코드 수정+실 Kafka 통합 테스트. 뒤에 prod 40/40 · 부하 중 1,000/1,000 연결 확인(TS-111) |
| TS-066 | dev | Spring Framework 6.2.19 CRITICAL 2건 → Spring Boot 4.0.10 / Framework 7.0.11 마이그레이션 | 높음 | 해결. 이후 스캔에서 서비스 이미지 7개 CRITICAL 0 · HIGH 0 |
| TS-070 | infra | DB 롤 연결 한도(40) < Σ(풀×최대 파드)(재고 160·주문 240) — 풀 env·롤 한도 정합 (TS-060 의 인프라 몫) | 높음 | 해결(적용·실측; 부하 재측정 전) |
| TS-121 | infra | prod 쓰기 병목(order Hikari 풀 6): `max_connections` 200→300 · 풀 6→15 로 연결 예산 재정합 | 높음 | 적용·재측정 완료 — 풀 15 에서도 49.3 TPS(호스트)/87.2 TPS(분산), 다음 병목 PG 커밋(TS-125) |
| TS-122 | infra | verify.sh Kafka 왕복 프로브가 `order.paid` 에 비-envelope 마커를 넣어 `order.paid.dlq` 를 오염 | 중간 | dev 적용·실측 (prod 미적용) |
| TS-123 | infra | Redis `min-replicas-to-write 1` 매니페스트화 · dev 실측: 복제본 0 이면 NOREPLICAS, 앱은 500 으로 노출 | 높음 | dev 실측 후 prod 적용(min-replicas 1/10, 앱 0.2.6 에서 503 으로 매핑 — worklog §8) |
| TS-124 | 5 | 읽기 한계는 edge-gateway: 2,000 RPS 503 37%·OOMKilled | 높음 | 해결(12-06 prod 적용·재측정: 503 37.28%→7.04%, OOM 0) |
| TS-125 | 5 | 쓰기 병목을 PG 커밋 대기로 판단(WALWrite·SyncRep), 49/87 TPS | 높음 | **정정(12-23)** — PG 는 동기복제 상태로 초당 3,150 커밋을 처리했다. 다른 원인 후보와 개선은 TS-135·136 |
| TS-126 | 5 | 이미지 `JDK_JAVA_OPTIONS` 가 `JAVA_TOOL_OPTIONS` 힙 설정을 덮어씀(7개 서비스 공통) | 높음 | 해결 — 0.2.7 에서 7개 서비스 근본 수정(튜닝 플래그를 `JAVA_TOOL_OPTIONS` 로 이동), dev·prod 실효 값 확인 |
| TS-127 | 5 | (작업자 실수) 생성기 메모리 증설로 prod 워커 노드 OOM 13건·prod-w3 일시 NotReady | 높음 | 복구(verify·smoke PASS), 3,500 RPS 결과 없음 |
| TS-128 | 5 | 읽기 다음 병목: catalog 파드당 약 800 rps 에서 CPU 1코어 포화, 신규 파드는 약 40초 동안 트래픽 거의 없음 | 높음 | L1 캐시 구현·로컬 실측(약 2,500→6,000 RPS). prod 에서는 효과 없음 → TS-129 |
| TS-129 | 5 | catalog L1(0.2.7) prod 효과 없음(응답 376 B, 가설 오류) → 서브에이전트 토론으로 CPU/요청 분해 실험 결정 | 높음 | 해결(읽기 2,000 RPS): dev A/B → Scouter 제외·min 4+4·풀 수명 60s 적용, 503 0건·p95 90 ms. p95 < 50 ms 목표는 미달 |
| TS-130 | 5 | (작업자 실수) 생성기 `--set` 옵션 누락 — 03 에서 prod-w2 노드 OOM 9건 재발, 01 재측정의 '같은 조건' 표기 부정확 | 높음 | 복구, 같은 옵션으로 재측정 완료(01 d, 03 run2) |
| TS-131 | 2 | 결제 금액을 클라이언트가 정함 — 0.01원으로도 주문 가능 | 높음 | 해결 — dev·prod 0.2.9 확인 |
| TS-132 | 3 | K8s Nginx 가 `X-Forwarded-For` 를 덧붙여 IP 기준 요청 제한 우회 가능 | 중간 | 해결 — dev(429 0 → 80/180)·prod(15/180) 확인 |
| TS-133 | 3 | 12-06 에 CRITICAL 0 이던 이미지가 재스캔에서 CRITICAL 1 (Tomcat CVE-2026-118028) | 높음 | 해결 — 0.2.9 를 dev·prod 에 배포(HIGH 5 잔여) |
| TS-134 | 3 | 배포·재시작할 때마다 일부 조회가 503 | 높음 | 해결 — dev 28/290 → 0/820, prod 재시작 중 0/1,831 |
| TS-135 | 5 | 쓰기가 10초씩 멈춤 — 게이트웨이 차단기가 느리지만 성공한 주문을 장애로 셈 | 높음 | 완화 — 138.9 → 192.7 / 238.8 TPS, 503 27.51% → 1% 미만. 목표 500 TPS 는 미달 |
| TS-136 | 5 | HPA 가 8개를 요청해도 네임스페이스 쿼터에 막혀 3개에 머묾 | 높음 | 해결 — 쿼터·DB 연결 한도 상향 |
| TS-137 | 3 | 새 베이스 이미지에서도 `login`·`passwd` HIGH 가 남음 (CVE-2026-150246) | 중간 | 해결 — 7개 이미지 HIGH·CRITICAL 0 |
| TS-138 | 4 | prod 메트릭 수집기가 메모리 부족으로 계속 재시작 | 높음 | 완화 — 한도 384Mi → 768Mi 후 정상. 메모리 증가 원인은 미조사 |
| TS-139 | 5 | 확정 예약을 Redis 에 24시간 보관해 메모리가 가득 차고 주문이 무너짐 | 높음 | 해결 — 보관 10분, DB 로 재확인, 80% 경보 |
| TS-140 | 5 | 쓰기 병목의 정체: 맥 호스트 CPU 고갈 (VM 지표에는 안 보임) | 중간 | CPU 고갈 확인. 유일한 병목이고 500 TPS 가 어렵다는 것은 추정. 수정 없음 |
| TS-141 | 5 | 백업 저장소가 가득 차 WAL 보관이 4시간 넘게 멈췄는데 알림이 없었음 | 높음 | 해결 — 볼륨 30 → 56, 경보 추가. WAL 이 계속 늘면 다시 찰 수 있음 |
| TS-142 | 3 | 이미지 빌드가 매번 외부 저장소에 의존 | 중간 | 해결 — 로컬 기본 이미지, 네트워크 없이 7개 빌드 확인 |
| TS-143 | 5 | HPA 시험 부하가 노드 메모리를 바닥내 DB·Kafka 재시작 | 높음 | 원인 확정·복구 — 연쇄 확장은 미입증, 부하 상향 중단 |
| TS-144 | 5 | DB 장애 복구 시간을 0.4~8.7초 짧게 계산했다 | 높음 (목표 판정) | 해결 — 9회 재계산. 현재 버전은 3회 중 1회가 목표 30초 초과 |
| TS-145 | 4 | 울릴 수 없는 경보 규칙이 있었다 | 높음 (장애 미탐지) | 해결 — 발화 시험 추가, 클러스터 적용. 규칙 63개 모두 정상 평가 |
| TS-146 | 2 | 결제 도중 끊긴 주문을 재시도해도 돈이 어긋날 수 있다 | 높음 (정합성) | 해결 — 주문 0.2.15 배포, prod 에서 서버를 죽여 확인. 자동 환불 추가 |
| TS-147 | 3 | 경로 표기를 바꾸면 입장 토큰 검사를 건너뛴다 | 높음 (보안) | 해결 — 게이트웨이 0.2.13 배포, 우회 표기 403 확인 |
| TS-148 | 5 | 감사 기록 서비스가 부하를 이어서 받으면 메모리 부족으로 죽는다 | 중간 | 수정 배포 — 힙 75% → 50%. 장시간 부하로는 아직 확인하지 않음 |
| TS-071 | infra | dev-w1 CPU requests 84% → 72% (dev overlay 서비스 requests 250m→150m) | 낮음 | 해결 |
| TS-072 | infra | `verify.sh` Kafka 라운드트립을 오프셋 기반으로 교체(TS-056 해소) · prod 환경변수 변경이 catalog 카나리 p95 관문에서 1회 자동 중단(재시도로 통과) | 낮음 | 해결 |
| TS-073 | infra | E2 카나리 자동 롤백 96.6~110.0s(목표 60s): 분석 측정 1회가 길고(실패 시 30~37s) 간격 10s — 임계값 불변·측정 병렬화·interval 5s·progressDeadline 180s | 높음 | 수정(렌더·로컬 스크립트 시험; 뒤에 클러스터에서 8.4~14.3초, 12-23 은 6.4~9.6초) |
| TS-080 | 4 | Tempo(limit 2Gi) 재기동 후 15분 관측 + `delete pod` 시험 (TS-045 후속) | 중간 | 해결 — 15분 최대 580Mi, 삭제 후 32 초 Ready·기존 trace 보존·수집기 재시도로 신규 trace 도달 |
| TS-081 | 4 | 알림 공백 메움(TS-052): 노드 NotReady·시계·복제 중단·Vault 봉인·Redis 페일오버·수집 공백 11개 규칙 | 중간 | 해결(규칙 11개 로드·1개 실발화 확인) — 호스트-VM 시계는 직접 측정 불가(한계) |
| TS-082 | 4 | 대시보드 빈 쿼리 5개·`hubble_dns_*` 부재·dev 에이전트 부재 정리 | 낮음 | prod 빈 쿼리 0 · DNS 가시성 정책으로 해결 · dev 에이전트는 CPU 요청 85% 로 미적용(한계) |
| TS-083 | 4 | 대시보드 ConfigMap 5개를 한 번에 갱신하자 Grafana(CPU limit 500m)가 약 10분간 응답 불능(readiness 2/3) | 중간 | 자연 회복 — 한 번에 하나씩 적용 또는 CPU limit 상향 필요 |

---

### 요약표에 없던 항목

아래 항목은 본문에만 있던 것이다. 심각도와 상태는 각 본문에 있다.

| ID | 내용 |
|---|---|
| TS-067 | Ready 직후 첫 요청이 느려 카나리가 abort 됨: 기동 시 자기 워밍업 (common `platform.warmup`) |
| TS-068 | Kafka 스팬이 주문 trace 에 붙지 않음: javaagent 가 Micrometer(Boot SDK) 스팬을 보지 못함 |
| TS-084 | 대시보드를 하나씩 적용해도 Grafana 가 매번 약 1분 응답 불능 (TS-083 재현) |
| TS-085 | 0.2.2 정합성·워밍업 메트릭: 패널·경보 추가와 "첫 이벤트 전에는 시리즈가 없음" 한계 |
| TS-086 | Gate 4 "부하 중 안정성": Tempo 15분 관측 (재기동 시험 제외) |
| TS-090 | `data` NS 에 default-deny 를 얹는 첫 시도가 스모크 실패로 자동 롤백됨 (원인은 정책이 아님) |
| TS-091 | TS-027: nginx 사이드카·curl 분석 이미지 교체 |
| TS-092 | Hubble 링 버퍼가 45초라 1차 관찰이 불완전했다 |
| TS-093 | 실습 타협 재검토: dev PG NodePort 와 Gatekeeper failurePolicy |
| TS-094 | data NS CNP 에 Kafka → kube-apiserver egress 누락: 재시작한 브로커만 CrashLoop |
| TS-095 | Gate 2 재검증 FAIL: prod nginx-exporter 사이드카(`1.5.1`) CRITICAL 1 / HIGH 44 → 공식 `1.5.3` 으로 교체 |
| TS-100 | 02 선착순 처리량이 오르지 않음: 같은 재고 행 UPDATE 직렬화 → 재고 버킷화(0.2.1)로 해소, 병목은 주문 DB 풀로 이동 |
| TS-101 | E4d: Redis 페일오버 중 초과판매·환불 좌석 잔존 → 0 으로 수정, 그러나 I3(Redis 보존식) 잔차는 재발·확대 |
| TS-102 | E1: 부하 중 order-payment kill 시 실행 중 주문 1건이 고아로 남음 (known-limitations 4) |
| TS-103 | E6: Redis 고립 중 옛 master 쓰기 구간의 차감이 새 master 에서 +59 사라짐 (known-limitations 3) |
| TS-104 | 부하 발생기가 맥북이라 지연·처리량 해석이 오염될 수 있음 |
| TS-105 | E2: 700ms 지연이 롤백이 아니라 승격으로 끝남 — readiness 프로브가 먼저 카나리를 막았다 |
| TS-106 | E2 롤백 뒤 Rollout 이 Degraded 로 남고 복구 스크립트가 거부함 |
| TS-107 | 시스템이 빨라지자 E4d·E5 의 "주입 시점" 이 부하 종료 뒤로 밀려 무효 실행이 생김 |
| TS-108 | Sentinel 승격 시간이 같은 조건에서 1.87s 와 24.15s 로 갈림 |
| TS-109 | HPA 연쇄 확장 검증 불충분: 게이트웨이 429 가 뒤쪽 서비스 CPU 를 70% 아래로 묶음 |
| TS-110 | 재고 버킷 설계: 왜 16 버킷 · `SKIP LOCKED` · 호환 view/trigger |
| TS-111 | TS-068 수정 후에도 Kafka 발행 스팬이 주문 트레이스에 안 붙음: 원인 2개 (Boot 4 ContextStorage 래퍼 + KafkaTemplate observation) |
| TS-112 | 재고 버킷 대기 경로 데드락(40P01): `FOR UPDATE ... ORDER BY rotation LIMIT 1` 이 행을 여러 개 잠근다 |
| TS-120 | Grafana CPU 500m 한도 고착(throttling 28~40%) 과 "미적용" 대시보드가 이미 반영돼 있던 일 |

## TS-001 — 원장 쓰기가 트랜잭션 밖에서 실행됨

**결론**: `settlement-ledger-service` 에서 주입되던 `JdbcTemplate` 이 **읽기 전용 풀**의 것이었다. 분개(`journal_entry`)와 전표(`ledger_posting`)가 한 트랜잭션에 묶이지 않고 문장마다 autocommit 됐다. 복식부기의 핵심 불변식이 운영에서 깨질 수 있는 결함이다.

- **증상**: `LedgerPostingIT` 7건 중 5건 실패.
  `ERROR: journal … is not balanced: debit=0 credit=0 total=50000.00 lines=0` — COMMIT 시점에 검사돼야 할 지연(DEFERRED) 제약 트리거가 `INSERT journal_entry` 직후에 발화. 추가로 `ensure_ledger_partition` 에서 `deadlock detected` 1건.
- **원인**: `DataSourceConfig` 가 `readJdbcTemplate` 빈을 직접 정의 → Spring Boot `JdbcTemplateAutoConfiguration` 은 `@ConditionalOnMissingBean(JdbcOperations)` 라서 **기본 `JdbcTemplate` 생성을 건너뜀** → 한정자 없는 `JdbcTemplate` 주입 지점이 전부 읽기 풀 템플릿으로 연결. `TransactionTemplate` 은 `@Primary` 쓰기 DataSource 의 트랜잭션을 열지만 SQL 은 다른 풀의 커넥션에서 실행되므로 트랜잭션과 무관.
  deadlock 은 실패한 선행 테스트의 스레드들이 autocommit 으로 계속 INSERT 하는 동안 파티션 DDL(부모 테이블 `ACCESS EXCLUSIVE`)이 겹친 부수 현상으로 판단(수정 후 재현 안 됨).
- **해결**: 쓰기용 `@Primary JdbcTemplate` 을 명시적으로 선언. [`services/settlement-ledger-service/.../DataSourceConfig.java`](../../services/settlement-ledger-service/src/main/java/com/devops/ticketing/ledger/DataSourceConfig.java)
- **교훈**: DataSource 를 2개 이상 두면 Boot 자동구성이 조용히 빠진다. 단위 테스트(Mock)로는 절대 안 잡히고 **실제 PostgreSQL 에 붙는 테스트만** 잡는다.
- **증빙**: [`run1-FAILED`](../evidence/phase2/gradle-integration-run1-FAILED.log) → [`run2-PASSED`](../evidence/phase2/gradle-integration-run2-PASSED.log)

## TS-002 — 모든 서비스의 Kafka 프로듀서가 생성되지 않음

**결론**: 공통 설정 한 줄 때문에 Outbox 릴레이·DLQ 라우팅을 포함한 **모든 Kafka 발행이 불가능**한 상태였다.

- **증상**: `AuditPipelineIT.failingNotificationIsRetriedThenLandsInDlq` 실패(60초 대기 후 DLQ 레코드 없음). 테스트 리포트(`build/test-results/integrationTest/*.xml` 의 system-out)에 `Failed to construct kafka producer` 와 그 원인 `ConfigException: delivery.timeout.ms should be equal to or larger than linger.ms + request.timeout.ms` 가 반복 기록됨(당시 `grep -c` 로 59회 관찰). **이 XML 은 이후 통과한 실행이 덮어써서 원본이 남아 있지 않다** — 보관된 Gradle 콘솔 로그에는 단언 실패만 있다. 실패한 실행의 리포트 디렉토리를 통째로 보관하지 않은 것이 증빙 절차의 결함이었다.
- **원인**: `platform-common.yml` 에 `delivery.timeout.ms: 30000`, `linger.ms: 5` 만 있고 `request.timeout.ms` 는 기본값 30000. Kafka 클라이언트는 `delivery.timeout.ms ≥ linger.ms + request.timeout.ms` 를 강제하므로 `ConfigException`.
  다른 통합 테스트는 `platform.outbox.relay.enabled=false` 로 릴레이를 꺼서 프로듀서를 만들 일이 없었기 때문에 통과했다.
- **해결**: `request.timeout.ms: 10000` 추가. [`services/common/src/main/resources/platform-common.yml`](../../services/common/src/main/resources/platform-common.yml)
- **증빙**: 위와 동일 로그(1차 17/23 → 2차 23/23).

## TS-003 — `/etc/containerd` 디렉토리 없음

**결론**: Ansible `containerd` 롤이 설정 파일을 쓸 디렉토리가 없어 3개 노드 모두 실패.

- **증상**: `Destination directory /etc/containerd does not exist` (`platform-cp`, `platform-w1`, `platform-w2`).
- **원인**: Ubuntu 24.04 의 apt `containerd` 패키지는 `/etc/containerd` 를 생성하지 않는다(설정 없이 기본값으로 기동).
- **해결**: 템플릿 태스크 앞에 디렉토리 생성 태스크 추가. [`infra/cluster/ansible/roles/containerd/tasks/main.yml`](../../infra/cluster/ansible/roles/containerd/tasks/main.yml)
- **부수 발견**: `up.sh` 를 감싼 내 래퍼가 종료코드 0 을 돌려줘 "성공"으로 보였다. 이후 실행은 종료코드를 그대로 전파하고 로그 끝에 `PIPELINE_EXIT=` 를 남긴다.
- **증빙**: [`up-run1-FAILED.log`](../evidence/phase0/up-run1-FAILED.log)

## TS-004 — Tart NAT 대역 불일치

**결론**: 계약은 `192.168.64.0/24` 를 가정했지만 이 Mac 의 Tart NAT 는 `192.168.67.0/24` 였다. 그대로 두면 Cilium LB-IPAM 이 다른 서브넷의 IP 를 광고해 LoadBalancer 가 호스트·타 클러스터에서 도달 불가.

- **증상**: VM IP 가 `192.168.67.27~35` 로 할당. `ifconfig` → `bridge103 inet 192.168.67.1 netmask 0xffffff00`.
- **원인**: vmnet shared 네트워크의 대역은 호스트 상태(기존 VM/다른 가상화 도구)에 따라 달라진다. 문서 작성 환경(Linux)에서는 확인할 수 없던 값.
- **해결**: `networks.conf`·MinIO LB IP·백업 엔드포인트·계약 문서의 `192.168.64.x` 를 `192.168.67.x` 로 일괄 변경하고, 계약에 "호스트마다 실측 필요" 주의를 추가.
- **증빙**: [`infra/cluster/networks.conf`](../../infra/cluster/networks.conf), [`docs/platform-contract.md`](../platform-contract.md) §1

## TS-005 — 유실된 Ansible 핸들러 → `kubeadm init` preflight 실패

**결론**: 한 번 실패한 플레이북을 재실행했더니, 1차에서 알림만 받고 실행되지 못한 핸들러가 영영 실행되지 않았다.

- **증상**: `[ERROR FileContent--proc-sys-net-ipv4-ip_forward]: /proc/sys/net/ipv4/ip_forward contents are not set to 1`
- **원인**: `99-k8s.conf` 작성 태스크가 `notify: Reload sysctl` 로 핸들러에 위임 → 1차 실행(TS-003)에서 플레이가 중단돼 핸들러 미실행 → 2차 실행에서는 파일이 이미 같으므로 `changed=false`, 핸들러 미알림 → `sysctl --system` 이 한 번도 실행되지 않음. 같은 이유로 SSH 비밀번호 로그인 차단(`Restart ssh`)도 적용되지 않은 상태였다.
- **해결**: 핸들러를 없애고 `sysctl --system`, `ssh reload` 를 **매 실행 시 도는 명시적·멱등 태스크**로 변경. [`infra/cluster/ansible/roles/common/tasks/main.yml`](../../infra/cluster/ansible/roles/common/tasks/main.yml)
- **교훈**: "실패 후 재실행해도 수렴"이 요구사항이면 상태 적용을 핸들러에 맡기지 않는다.
- **증빙**: [`up-run2.log`](../evidence/phase0/up-run2.log)

## TS-006 — VM 안에서 DNS 간헐 실패

**결론**: Tart NAT 게이트웨이의 DNS 프록시가 돌려준 응답을 `systemd-resolved` 가 거부해 apt 키 다운로드가 실패했다.

- **증상**: `Temporary failure in name resolution` (`pkgs.k8s.io` → `prod-cdn.packages.k8s.io` CNAME 체인). VM 에서 `resolvectl query prod-cdn.packages.k8s.io` → `resolve call failed: Received invalid reply`. 같은 VM 에서 `dig @192.168.67.1` 은 정상, 호스트 `dig` 도 정상.
- **원인**: 호스트 DNS 가 Tailscale MagicDNS(`100.100.100.100`) 등 다중 리졸버 구성이고, vmnet DNS 프록시 경유 응답이 `systemd-resolved` 의 검증을 통과하지 못함. `DNSSEC=no` 만으로는 해결되지 않았다(실험으로 확인). 정확한 패킷 수준 원인은 미확인.
- **해결**: `common` 롤 맨 앞에서 resolved drop-in 으로 상위 리졸버를 `1.1.1.1 8.8.8.8`(`Domains=~.`)로 고정. 변수 `node_dns_servers`.
- **증빙**: [`up-run3.log`](../evidence/phase0/up-run3.log)

## TS-007 — Trivy CRITICAL (공급망)

**결론**: 최신이라고 고정했던 Spring Boot 3.5.16 BOM 에도 CRITICAL 이 있었다. 패치가 있는 3종은 올렸고, Spring Framework 6.2 계열은 수정 버전이 7.0.9 뿐이라 별도 판단이 필요하다(아래 "잔여").

- **증상**: 7개 이미지 전부 CRITICAL 4~8건 / HIGH 7~11건.
  `tomcat-embed-core 10.1.55`(5건), `netty-handler 4.1.135.Final`(1건), `bcprov-jdk18on 1.80.2`(1건), `spring-webmvc`/`spring-webflux 6.2.19`(2~3건).
- **해결**: 루트 `build.gradle.kts` 에서 BOM 버전 재정의 — Tomcat `10.1.62`, Netty `4.1.141.Final`, BouncyCastle `1.87`, Jackson `2.21.7`, pgjdbc `42.7.12`, snappy-java `1.1.10.9`, lz4-java `1.11.4`. 재정의 후 단위 35 + 통합 23 테스트 재통과 확인.

| 스캔 | CRITICAL (이미지당) | HIGH (이미지당) | 증빙 |
|---|---|---|---|
| 1차 (원본) | 4 ~ 8 | 7 ~ 11 | [`trivy-run1-before/`](../evidence/phase2/trivy-run1-before/) |
| 2차 (Tomcat·Netty·BC 패치) | 2 | 5 ~ 9 | [`trivy-run2-partial/`](../evidence/phase2/trivy-run2-partial/) |
| 3차 (Jackson·pgjdbc·snappy·lz4 패치) | **2** | **0** | [`trivy/`](../evidence/phase2/trivy/) |

- **잔여 (미해결, 숨기지 않음)**: `CVE-2026-47884`(spring-webmvc), `CVE-2026-47890`(webmvc/webflux), `CVE-2026-47892`(spring-webflux, edge-gateway). Trivy DB 기준 수정 버전은 **Spring Framework 7.0.9 뿐**이고 6.2 계열 최신(6.2.19, Maven Central 2026-12-04 조회)에는 수정이 없다. 따라서 "CRITICAL 0" 게이트는 **Spring Boot 4.x(Framework 7) 마이그레이션 전까지 충족 불가**. 임의로 `.trivyignore` 처리해 0 으로 만들지 않았다.
- **테스트 증빙**: [`gradle-all-run4-final-PASSED.log`](../evidence/phase2/gradle-all-run4-final-PASSED.log)

## TS-008 — 레지스트리 주소 공백

**결론**: 매니페스트가 참조하는 `registry.local:5000` 은 DNS 도 서비스도 없었다. platform 클러스터 LoadBalancer(`192.168.67.201:5000`)에 레지스트리를 두기로 확정하고, 노드 containerd 가 이 주소를 HTTP 로 풀 수 있도록 `certs.d/hosts.toml` 을 Ansible 로 배포했다.

## TS-009 — VM 끼리 통신이 안 됨 (워커 조인 실패)

**결론**: 이 Mac 의 Tart 기본 공유 NAT 는 호스트↔VM 은 통과시키지만 **VM↔VM 을 막고 있었다.** 컨트롤 플레인은 떴는데 워커가 API 서버에 닿지 못해 조인이 실패했다.

- **증상**: `kubeadm join` 이 5분 뒤 실패 — `dial tcp 192.168.67.27:6443: connect: no route to host`. 워커에서 `ping 192.168.67.27` 100% 손실, `ip neigh` 에 `192.168.67.27 … INCOMPLETE`(ARP 미해결). 같은 시각 호스트에서 `nc -zv 192.168.67.27 6443` 은 성공.
- **원인**: L2(ARP) 수준에서 VM 간 격리. 같은 Mac 의 기존 프로젝트(`INFRA`, `IaC_apple_sillicon`)가 이미 `tart run --net-softnet-allow=0.0.0.0/0` 을 쓰고 있었다 — 같은 제약을 먼저 겪은 흔적이다. Linux 에서 작성된 스크립트는 이 옵션 없이 `tart run --no-graphics` 만 사용.
- **해결**: `lib.sh` 에 `TART_NET_ARGS`(기본 `--net-softnet-allow=0.0.0.0/0`)를 두고 `01-vms-up.sh` 가 이를 전달. VM 재기동 후 IP 변동 없음(drift 검사 통과), 워커→컨트롤 플레인 ping·6443 접속 성공.
- **남은 위험**: 기존 프로젝트 기록에 따르면 Softnet 은 DHCP 로 받지 않은 IP(VIP)의 송신을 막을 수 있다. Cilium LB-IPAM + L2 광고로 쓰는 `192.168.67.200~249` 가 실제로 도달 가능한지는 **클러스터 기동 후 실측으로 확인**해야 한다(안 되면 NodePort 로 전환).
- **증빙**: [`up-run4.log`](../evidence/phase0/up-run4.log) (실패) → [`up-run5.log`](../evidence/phase0/up-run5.log)

## TS-010 — Cilium CRD 대기의 경쟁 조건

**결론**: "헬름 설치가 끝났다"와 "오퍼레이터가 CRD 를 등록했다"는 같은 시점이 아니다. 빠른 클러스터에서만 실패하는 타이밍 버그였다.

- **증상**: `platform` 은 통과, `dev` 에서 `Error from server (NotFound): customresourcedefinitions.apiextensions.k8s.io "ciliumloadbalancerippools.cilium.io" not found`.
- **원인**: `helm --wait` 는 파드 Ready 까지만 기다린다. LB-IPAM/L2 CRD 는 cilium-operator 가 기동 후 등록하는데, `kubectl wait --for=condition=Established crd/…` 는 **대상이 아직 없으면 기다리지 않고 즉시 실패**한다. `platform`(이미지 풀이 느렸음)에서는 우연히 순서가 맞았다.
- **해결**: `wait` 앞에 "CRD 가 존재할 때까지 5초 간격 폴링(최대 300초)"을 추가. [`infra/cluster/scripts/04-cilium.sh`](../../infra/cluster/scripts/04-cilium.sh)
- **교훈**: 한 번 성공했다고 스크립트가 옳은 것이 아니다. 타이밍에 기대는 코드는 환경이 빨라지면 깨진다.
- **증빙**: [`up-run5.log`](../evidence/phase0/up-run5.log) (실패) → [`up-run6.log`](../evidence/phase0/up-run6.log)

## TS-011 — LoadBalancer VIP 가 닿지 않음 (TS-009 의 예고된 후속)

**결론**: VM 간 통신을 살리려고 켠 Softnet 이, 이번에는 **DHCP 로 받지 않은 IP(가상 IP)의 트래픽을 막았다.** Cilium LB-IPAM + L2 광고로 만든 `192.168.67.201` 은 어디서도 닿지 않았고, 같은 서비스의 NodePort 는 정상이었다. 크로스 클러스터 접점을 전부 **고정 NodePort** 로 바꿨다.

- **증상**: 레지스트리 Service 에 `EXTERNAL-IP 192.168.67.201` 이 정상 할당됐지만 호스트 `curl` 은 타임아웃, `arp -an` 은 `192.168.67.201 (incomplete)`. prod 워커에서도 접속 실패.
- **대조 실험**: 같은 Service 의 NodePort(`:32689`)로는 호스트→platform 3개 노드 모두 `200`, prod-w1→platform-w1 도 `200`.
- **원인**: Softnet 은 게스트가 자기 MAC·DHCP 할당 IP 가 아닌 주소로 보내는 패킷(VIP 의 ARP 응답 포함)을 걸러낸다. 같은 Mac 의 기존 `INFRA` 프로젝트 버그로그(Bug #03)에 문서로만 예측돼 있던 제약을 이번에 실측으로 확인했다.
- **해결**: 계약 §4 의 "LB IP 할당"을 "platform-w1 노드 IP + 고정 NodePort" 로 변경. Cilium LB-IPAM 풀과 L2 정책은 남겨 두되(Softnet 없는 환경에서는 동작) 이 호스트에서는 사용하지 않는다.
- **트레이드오프**: 노드 IP(DHCP)가 바뀌면 엔드포인트가 바뀐다 → `status.sh` 의 IP drift 검사가 이를 감지한다.
- **증빙**: [`lb-vip-vs-nodeport.txt`](../evidence/phase0/lb-vip-vs-nodeport.txt)

## TS-012 — containerd 2.x 가 `version = 2` 설정의 레지스트리 경로를 읽는가

**결론**: 읽는다. 노드의 containerd 는 2.2.1 인데 Ansible 템플릿은 1.x 스키마(`version = 2`, `plugins."io.containerd.grpc.v1.cri".registry.config_path`)다. 2.x 는 로드 시 이를 v3 로 **자동 변환**하고(경고 1줄), `certs.d/<host>/hosts.toml` 의 HTTP 허용도 실제 pull 로 확인했다. 코드 결함은 아니므로 템플릿 스키마는 유지하고 주석만 정정했다. 이 항목은 "추정에 기대지 않고 노드 출력으로 검증"한 기록이다.

- **증상(우려)**: 계약 변경(LB VIP → `192.168.67.28:30500`) 후 노드가 레지스트리를 HTTP 로 풀하려면 `config_path` 가 먹어야 하는데, 템플릿의 스키마가 containerd 버전과 달라 무시될 수 있었다.
- **검증**: ① `containerd config dump` → `version = 3`, `[plugins.'io.containerd.cri.v1.images'.registry] config_path = '/etc/containerd/certs.d'`, `SystemdCgroup = true`, `sandbox = 'registry.k8s.io/pause:3.10.1'` 로 변환됨. 같은 노드의 `containerd config default` 는 v3 이며 기본 `config_path` 가 `/etc/containerd/certs.d:/etc/docker/certs.d` 로 다른 값이므로 우리 값이 실제로 반영된 것이다. ② journal: `Configuration migrated from version 2, use "containerd config migrate" to avoid migration`. ③ prod-w2 에 `imagePullPolicy: Always` 파드를 `nodeName` 고정으로 띄워 `192.168.67.28:30500/ticketing/queue-service:0.1.0` 을 pull → `Pulled ... in 4.138s`, Running.
- **부수 발견**: (a) `03-k8s-bootstrap.sh all` 재실행은 **멱등**했다 — 변경은 `certs.d` 디렉토리·`hosts.toml`·containerd 재시작 3건뿐, kubeadm 단계 변경 0건, 노드 전부 Ready 유지. (b) Service 를 NodePort 로 바꾼 직후 첫 `curl` 이 `000`(연결 실패)였고 수 초 뒤 3개 노드 모두 `200` — Cilium 이 NodePort 를 반영하는 지연으로 **추정**(원인 미확정). (c) 이전 VIP 주소의 `certs.d/192.168.67.201:5000` 가 남아 있어 Ansible 에 삭제 태스크를 추가했다.
- **남은 위험**: v2→v3 자동 변환은 containerd 가 이후 제거할 수 있다. 노드가 2.x 로 고정되면 템플릿을 v3 로 바꾸는 편이 안전하나, 1.7 노드와의 호환이 깨지므로 지금은 유지.
- **증빙**: [`containerd-v2-check.txt`](../evidence/phase1/containerd-v2-check.txt), [`bootstrap-rerun-registry-nodeport.log`](../evidence/phase1/bootstrap-rerun-registry-nodeport.log), [`prod-node-pull.txt`](../evidence/phase1/prod-node-pull.txt)

## TS-013 — MinIO 이미지가 전부 401

**결론**: `data-ha/minio` 가 쓰던 `quay.io/minio/minio:RELEASE.2025-10-15T17-29-55Z` 와 `quay.io/minio/mc:…` 는 어떤 태그도 익명으로 받을 수 없었다. 버전 태그를 고칠 문제가 아니라 **이미지 자체가 접근 불가**여서, S3 호환 스토어를 SeaweedFS(`docker.io/chrislusf/seaweedfs:v3.33`)로 교체했다. 리소스/Secret 이름(`minio`, `minio-root`, `minio-backup-user`)과 계약 값(NodePort 30900)은 유지.

- **증상**: `minio-0`, `minio-init` 이 `ImagePullBackOff` — `unexpected status from HEAD request to https://quay.io/v2/minio/minio/manifests/RELEASE.2025-10-15T17-29-55Z: 401 UNAUTHORIZED`. 호스트에서 `crane manifest`/`crane ls` 로 `quay.io/minio/minio`, `quay.io/minio/mc`, `docker.io/minio/minio`, `:latest` 전부 `UNAUTHORIZED` (`ls` 도 불가).
- **원인**: 저장소가 비공개로 전환되었거나 삭제된 것으로 **추정**(README 에 이미 "MinIO 커뮤니티 에디션은 유지보수 중단" 기록이 있었다). 정확한 사유는 확인하지 못했다.
- **해결**: SeaweedFS `weed server -s3 -s3.port=9000` 단일 파드. 기동 시 Secret 값으로 `identities.json` 을 생성(admin + `cnpg-backup` 은 `cnpg-backups` 버킷에 Read/Write/List 한정). 버킷 생성 Job 은 `mc` 대신 `curlimages/curl:8.23.0` 의 SigV4(`--aws-sigv4`)로 `PUT /cnpg-backups` 후 백업 계정으로 목록 조회까지 확인. `verify.sh platform` 은 호스트에서 NodePort 로 백업 계정 SigV4 목록 조회가 `200` 인지 검사(기존의 "도달 못 하면 WARN" 을 FAIL 로 강화).
- **실증**: prod CNPG 가 이 스토어에 WAL 아카이빙(`ContinuousArchiving True`)과 base backup(`pg-main-daily-… completed`)을 실제로 올렸다 — `pg-main/base/20261204T022810/data.tar.gz`, `pg-main/wals/…` 오브젝트 확인.
- **트레이드오프/미검증**: SeaweedFS 는 파일 기반 S3 게이트웨이라 MinIO 와 시맨틱이 완전히 같지 않다(IAM 정책 없음, 버킷 수명주기 제한). 복구(restore) 시나리오는 아직 실행하지 않았다(Phase 5 후보). 사용자 승인이 필요한 설계 변경이다.
- **증빙**: [`deploy-platform-run1-FAILED.log`](../evidence/phase1/deploy-platform-run1-FAILED.log) → [`deploy-platform-run2.log`](../evidence/phase1/deploy-platform-run2.log), [`verify-platform.log`](../evidence/phase1/verify-platform.log), [`minio-backup-objects.txt`](../evidence/phase1/minio-backup-objects.txt)

## TS-014 — overlay 가 추가한 리소스가 `default` 네임스페이스로

**결론**: `base/kustomization.yaml` 의 `namespace: data` 는 **base 가 포함한 리소스에만** 적용된다. prod overlay 가 직접 추가한 `ObjectStore`(`backup-objectstore.yaml`)와 `ScheduledBackup` 은 `default` 에 생성됐고, 플러그인 WAL 아카이버가 `data` 에서 ObjectStore 를 못 찾아 CNPG `Cluster` 가 **`BootstrapPending` 에서 영원히 멈췄다.** 정적 `kubectl kustomize` 검증으로는 보이지 않는 결함.

- **증상**: `deploy.sh prod` 의 마지막 wait 에서 10분 가까이 진행 없음. `Cluster pg-main` 의 `Initialized=False BootstrapPending`, 파드 `pg-main-*` 없음. cnpg 오퍼레이터 로그에 `Pre-reconcile hook stopped the reconciliation loop` 가 1초 간격 반복, 같은 로그에 `ScheduledBackup … "namespace":"default"`. Redis·Kafka 는 정상 기동.
- **원인**: 위와 같음. `kubectl get objectstores,scheduledbackups -A` → 둘 다 `default`.
- **해결**: `overlays/prod/kustomization.yaml` 에 `namespace: data` 추가. `default` 에 생긴 ObjectStore/ScheduledBackup/Backup 은 삭제 후 재배포 → `pg-main-1` initdb → 복제본 2대 합류, 첫 base backup `completed`.
- **교훈**: overlay 가 base 밖 리소스를 추가하면 overlay 에도 namespace 를 지정한다. staging overlay 는 해당 리소스가 없어 영향 없음(확인함).
- **증빙**: [`deploy-prod-run1-FAILED.log`](../evidence/phase1/deploy-prod-run1-FAILED.log) → [`deploy-prod-run2.log`](../evidence/phase1/deploy-prod-run2.log), [`verify-prod-run1.log`](../evidence/phase1/verify-prod-run1.log)

## TS-015 — Docker Desktop 에서 `localhost` 포트포워드로 push 가 안 됨

**결론**: `kubectl port-forward` 로 레지스트리를 `localhost:15000` 에 붙이고 `docker push` 하는 우회는 **동작하지 않았다.** Docker Desktop 의 dockerd 는 Linux VM 안에서 돌기 때문에 `localhost` 가 호스트가 아니라 VM 자신이다(`127.0.0.0/8` 는 insecure 로 허용돼 있어도 소용없음). `crane push --insecure` 로 `docker save` tar 를 NodePort 에 직접 올려 해결했고 `daemon.json` 은 건드리지 않았다.

- **증상**: `docker push localhost:15000/ticketing/<svc>:0.1.0` → `failed to do request: Head "https://localhost:15000/v2/…": dial tcp [::1]:15000: i/o timeout`. 7개 모두 동일, 한 건당 3분 이상 대기 후 실패.
- **원인**: dockerd 와 호스트의 네트워크 네임스페이스가 다름(**추정**, 같은 포트에 호스트에서 `curl` 은 성공 — 호스트→port-forward 경로는 정상). `docker info` 의 Insecure Registries 에는 `127.0.0.0/8` 가 있었다.
- **해결**: `go install github.com/google/go-containerregistry/cmd/crane@latest`(v0.22.1, 스크래치 디렉토리 설치) → `docker save <img> -o x.tar` → `crane push --insecure x.tar 192.168.67.28:30500/ticketing/<svc>:0.1.0`. `curl /v2/_catalog` 에 7개 저장소, prod 워커에서 pull 확인(TS-012).
- **참고**: 로컬 이미지는 `192.168.67.201:5000/…` 로 태그돼 있었고(옛 VIP 경로), 재태그 없이 tar 로 보내면서 목적지 이름만 새 경로를 썼다. 로컬 Docker 의 옛 태그는 그대로 남아 있다.
- **증빙**: [`image-push.log`](../evidence/phase1/image-push.log)

## TS-016 — Strimzi 가 `app.kubernetes.io/part-of` 를 덮어쓰지 못하게 함 (Gate 1 M3 후속)

**결론**: 계약 라벨 `part-of: ticketing` 을 Redis · CNPG · SeaweedFS · 레지스트리 · 네임스페이스 · Secret 에는 적용했지만, **Strimzi 가 만드는 Kafka 파드(브로커 3 + entity-operator)는 `part-of: strimzi-kafka-main` 으로 남는다.** `Kafka`/`KafkaNodePool` 의 `metadata.labels` 와 `template.pod.metadata.labels` 어느 쪽으로 넣어도 오퍼레이터가 `app.kubernetes.io/*` 키를 파드에 반영하지 않는다. 불가 사유를 기록하고 CR 자체의 라벨만 `ticketing` 으로 맞췄다.

- **증상**: prod 에서 `KafkaNodePool.spec.template.pod.metadata.labels` 에 `part-of: ticketing`, `component: kafka` 를 넣고 apply → 파드가 롤링되지 않았고 `StrimziPodSet kafka-main-dual` 의 `metadata.generation` 이 1 에 머묾, 파드 라벨은 `part-of=strimzi-kafka-main` 그대로(entity-operator Deployment 도 동일).
- **대조 실험 (dev)**: `Kafka.spec.entityOperator.template.pod.metadata.labels` 에 임의 키 `zz-test: "1"` 을 넣으면 Deployment 파드 템플릿에 **붙는다**(관찰: `…,"zz-test":"1"}`); 같은 위치의 `app.kubernetes.io/part-of: ticketing` 은 붙지 않았다. 즉 템플릿 라벨 기능은 동작하고 `app.kubernetes.io/*` 도메인만 걸러진다. 대조 후 `zz-test` 는 제거했다.
- **원인**: Strimzi 오퍼레이터가 자체 관리 라벨(`app.kubernetes.io/{name,instance,managed-by,part-of}`)을 사용자 값보다 우선한다고 **추정**(소스를 읽지는 않았고 위 두 실험의 결과만 확정). 오퍼레이터 환경변수에 `STRIMZI_LABELS_EXCLUSION_PATTERN` 은 설정돼 있지 않았다.
- **해결/남은 일**: ① 오퍼레이터가 만들지 않는 리소스는 전부 `ticketing` 으로 맞췄다. CNPG 파드는 `Cluster.spec.inheritedMetadata.labels` 로 적용돼 `pg-main-1..3` 이 `ticketing` (prod/dev 확인). ② Kafka 파드는 불가. **Phase 3 의 Gatekeeper 라벨 제약은 `data` NS 의 Strimzi 파드를 면제하거나 범위를 `ticketing` NS 로 한정해야 한다**(사용자 결정 필요). 대안으로 Strimzi 에 파드를 다른 방식으로 라벨링시키는 방법(예: 별도 라벨 `app.kubernetes.io/…` 가 아닌 `ticketing.io/part-of`)이 있으나 계약 문구를 바꾸는 일이라 하지 않았다.
- **같이 처리한 항목**: StatefulSet `redis`/`minio` 는 selector 가 아닌 라벨만 바꿔 롤링 재시작(selector 불변성 문제 없음). `minio-init` Job 파드와 `registry` 네임스페이스에 누락돼 있던 라벨도 추가. 네임스페이스 `data`/`ticketing` 의 `ticketing-platform` 도 `ticketing` 으로.
- **증빙**: [`gate1-followup-h1-m3-prod.txt`](../evidence/phase2/deploy/gate1-followup-h1-m3-prod.txt), [`gate1-followup-m3-dev.txt`](../evidence/phase2/deploy/gate1-followup-m3-dev.txt), [`gate1-followup-m3-platform.txt`](../evidence/phase2/deploy/gate1-followup-m3-platform.txt)

## TS-017 — `inventory-lock-service` 가 Sentinel 접속 설정에서 기동 실패

**결론**: Testcontainers(단일 Redis)로는 절대 안 보이는 결함이다. 쿠버네티스 프로파일은 `REDIS_SENTINEL_NODES=redis-sentinel.data.svc:26379` 를 쓰는데, 코드가 "이미 스킴이 있는지"를 `n.startsWith("redis")` 로 판정해 **호스트명 `redis-sentinel…` 의 앞 5글자에 속아** `redis://` 를 붙이지 않았다. 7개 서비스 중 이 서비스만 Redisson 을 직접 구성하므로 이 서비스만 기동하지 못했다.

- **증상**: dev 에서 `inventory-lock-service` 가 `0/1 Running` 으로 멈춤, `Startup probe failed: connection refused`(8081). 로그: `Factory method 'redisson' threw exception with message: Redis url should start with redis:// or rediss:// (for SSL connection)` → `Application run failed`.
- **부수 관찰**: `Application run failed` 이후에도 **JVM 프로세스가 죽지 않는다**(로컬 재현: 30초 뒤에도 컨테이너 `running`). 그래서 파드가 `CrashLoopBackOff` 가 아니라 `Running 0/1` 이고, startup probe(5초 × 36 = 3분)가 죽일 때까지 머문다(`restarts 1` 관찰). 원인은 OTel `BatchSpanProcessor` 등 비-데몬 스레드로 **추정**. `known-limitations.md` 에 기록.
- **해결**: `n.contains("://") ? n : "redis://" + n`. [`RedissonConfig.java`](../../services/inventory-lock-service/src/main/java/com/devops/ticketing/inventory/RedissonConfig.java). `./gradlew build integrationTest --rerun-tasks` 로 단위 35 + 통합 23 재통과(58 PASSED).
- **교훈**: 접두사 검사는 `startsWith(scheme)` 이 아니라 `contains("://")`. 단일 서버용 통합 테스트만으로는 Sentinel 경로(`application-k8s.yml`)가 한 줄도 검증되지 않는다.
- **증빙**: [`TS-017-reproduce-inventory-0.1.0-FAILED.log`](../evidence/phase2/deploy/TS-017-reproduce-inventory-0.1.0-FAILED.log)(0.1.0 이미지를 로컬에서 같은 env 로 재현 — 당시 파드 로그 원본은 파드 교체로 유실), [`TS-017-jvm-stays-alive-after-startup-failure.txt`](../evidence/phase2/deploy/TS-017-jvm-stays-alive-after-startup-failure.txt), [`dev-apply-run1.log`](../evidence/phase2/deploy/dev-apply-run1.log)

## TS-018 — Redisson 락이 연산마다 1~5초 블록 → 재고 확정 지연과 간헐 환불

**결론**: Sentinel(복제본 2)에서 Redisson 3.52 는 **락 획득·해제 직후마다 `WAITAOF 1 2 1000`** 을 보낸다. 우리 Redis 는 `appendfsync everysec` 라 이 호출이 최대 1초씩 블록돼 `confirm`/`release` 가 2~5초 걸렸다. 주문 서비스의 재고 호출 타임아웃(실측 상한 약 2초로 추정, 설정값은 확인하지 않음)을 넘기면 재시도·503 이 되고, 끝내 실패하면 주문은 `INVENTORY_CONFIRM_FAILED` 로 **환불 처리(HTTP 402 `PAYMENT_FAILED`)** 된다 — 정상 경로에서 결제 실패가 간헐적으로 난다.

- **증상**: dev 스모크 2회차(이미지 0.1.1)에서 주문이 402(`failure_reason=INVENTORY_CONFIRM_FAILED`); 1차 시도 수정(0.1.2) 후 3~5회차 중 4회차에 또 실패. 인벤토리 메트릭 — 0.1.1 파드: `confirm` 이 `503` 2건 + `409` 1건 + `200` 2건(주문 서비스 쪽 실패 호출의 최대 소요 2.003 s); 0.1.2 파드: `confirm` `200` 6건, 합 12.12 s(평균 약 2.0 s, 예약은 3건뿐이라 나머지는 주문 서비스 재시도로 **추정**). 직접 호출 시 `reserve` 5~10 ms, `stock` 4 ms 인데 `confirm`/`release` 만 1.7~5.1 s. 
- **원인 확정(Redis `MONITOR`)**: 마스터에서 `EVALSHA lock…` → `WAITAOF "1" "2" "1000"` → (약 0.7 s 후) `HGETALL resv:…` → 해제 `EVALSHA` → `WAITAOF "1" "2" "1000"` 이 관찰됨.
- **1차 시도(부족)**: `Config.setCheckLockSyncedSlaves(false)` — 바이트코드 확인 결과 이 옵션은 "동기화된 슬레이브 0 이면 예외" 만 끄고 **WAITAOF 호출 자체는 남는다**. 재배포 후에도 `MONITOR` 에 `WAITAOF … 1000` 이 그대로 보였고 `confirm` 평균 2.0 s 로 변화 없었음.
- **해결**: `setCheckLockSyncedSlaves(false)` + `setSlavesSyncTimeout(10)`. 같은 이미지로 `confirm` 5회 = 78~188 ms. 이후 dev 스모크 5/5 PASS, prod 3/3 PASS.
- **트레이드오프**: 락이 "복제본 2대의 AOF fsync 까지 확인된 뒤" 성립한다는 보장이 사라진다. 이 락은 한 예약의 `confirm`/`release` 동시 실행만 직렬화하고 둘 다 Lua + PG 로 멱등이라 영향이 작다고 판단했으나 **장애 주입으로 검증하지 않았다**. 어차피 재고 자체가 비동기 복제라(`known-limitations.md` #2) 락만 강화해 봐야 의미가 작다.
- **증빙**: [`smoke-dev-run2-FAILED.log`](../evidence/phase2/deploy/smoke-dev-run2-FAILED.log), [`smoke-dev-run4-0.1.2-FAILED.log`](../evidence/phase2/deploy/smoke-dev-run4-0.1.2-FAILED.log) → [`smoke-dev-0.1.3-run1..5.log`](../evidence/phase2/deploy/), [`smoke-prod-run1..3.log`](../evidence/phase2/deploy/)

## TS-019 — `smoke.sh` 캐시 메트릭 판정 오탐

**결론**: 스크립트 결함. 1차 실행에서 `catalog.cache.miss-counter-delta`, `hit-counter-delta` 2건만 실패하고 나머지 45건은 PASS 였다. Micrometer 가 라벨을 알파벳 순(`application="…",result="miss"`)으로 내보내는데 스크립트가 `catalog_cache_total{result="miss"` 로 시작하는 줄을 찾았다.

- **해결**: 라벨 순서에 의존하지 않는 ERE(`^catalog_cache_total\{.*result="miss"`). 이후 모든 실행에서 delta ≥ 1 PASS.
- **증빙**: [`smoke-dev-run1-FAILED.log`](../evidence/phase2/deploy/smoke-dev-run1-FAILED.log)

## TS-020 — 같은 이미지 태그 재푸시 문제 → 패치 버전 일괄 상향 (0.1.0 → 0.1.3)

**결론**: 서비스를 고칠 때마다 같은 `0.1.0` 으로 덮어쓰면 `imagePullPolicy: IfNotPresent` 인 노드가 캐시된 구버전을 계속 쓴다(dev 노드는 이미 깨진 `inventory-lock-service:0.1.0` 을 캐시). 그래서 **불변 태그 정책**으로 갔다. 고친 서비스는 1개지만 계약을 "7개 서비스 한 버전"으로 유지하려고 전부 상향했다(변경 없는 6개는 JAR 내용은 같고 버전 메타데이터·라벨만 다름).

| 태그 | 상태 | 비고 |
|---|---|---|
| `0.1.0` | 레지스트리에 7개 잔존 | TS-017 결함 포함. 사용 안 함 |
| `0.1.1` | `inventory-lock-service` 1개 | `redis://` 만 고친 중간 산출물. 사용 안 함 |
| `0.1.2` | 7개 | TS-018 의 1차 시도(`checkLockSyncedSlaves=false` 만) 포함. 사용 안 함 |
| `0.1.3-rc1` | `inventory-lock-service` 1개 | 수정 검증용 임시. 사용 안 함 |
| **`0.1.3`** | **7개 (현행)** | overlay · base 자리표시자 · 계약 문서 · `push-images.sh` 기본값 · `build.gradle.kts` · Dockerfile 라벨 모두 0.1.3 |

- **정리 안 한 것**: 이전 태그를 레지스트리에서 지우지 않았다(삭제 가능 여부는 확인하지 않음). 디스크를 조금 쓰므로 필요하면 사용자 결정으로 정리.
- **증빙**: [`push-images-0.1.3.log`](../evidence/phase2/deploy/push-images-0.1.3.log)(다이제스트 7개), [`gradle-build-integration-final-rerun-0.1.3.log`](../evidence/phase2/deploy/gradle-build-integration-final-rerun-0.1.3.log)

---

## Phase 3 — 보안·정책 (secops)

## TS-021 — default-deny 가 같은 NS 의 분석 Job 파드를 막음

**결론**: prod `ticketing` 에 `default-deny-all` 과 7개 서비스 정책을 적용하자, **서비스가 아닌 파드**(Argo Rollouts 가 분석 때마다 만드는 `catalog-canary-probe` Job)가 DNS(`kube-dns :53`)조차 못 해 카나리 분석이 계속 실패했다. 정책을 쓰기 전에 "이 NS 에 서비스 말고 어떤 파드가 뜨는가"를 조사하지 않은 것이 원인이다. 병렬 작업자가 같은 증상을 [TS-036](#ts-036--병행-적용된-default-deny-가-분석-job-을-막음) 으로 기록했다(이쪽은 정책 작성자 시점).

- **증상**: `smoke.sh prod` 가 `deploy.ready: not Ready -> catalog-search-service(rollout 4/3 Paused)` 로 FAIL(37 PASS / 1 FAIL). `kubectl -n ticketing get pods` 에 `…canary-http-probe.1-*  0/1 Error` 6개, 로그 `host=catalog-search-service-canary.ticketing.svc:8080 requests=8 non200=8 error_percent=100`.
- **원인 확정**: `hubble observe --verdict DROPPED -n ticketing` 에서 `ticketing/<uid>.canary-http-probe.1-x9qgw (ID:286641) <> kube-system/coredns-…:53 policy-verdict:none EGRESS DENIED (UDP)` 20건 이상. 이 파드는 라벨 `app.kubernetes.io/name=catalog-canary-probe` 로 `default-deny-all` 만 걸리고 허용 정책이 없었다.
- **해결**: [`20-argo-rollouts-analysis.yaml`](../../secops/policies/cilium/20-argo-rollouts-analysis.yaml) — 이 파드는 클라이언트 전용이라 Ingress 는 빈 규칙(전면 차단), Egress 는 `kube-dns :53` + `catalog-search-service :8080` 만. `13-catalog-search-service.yaml` 의 Ingress 에 `catalog-canary-probe → :8080`(L7 GET 한정) 추가. 적용 후 prod `smoke.sh` 38 PASS.
- **교훈**: default-deny 전에 `kubectl get pods -A` 가 아니라 **"이 NS 에서 Job/CronJob/오퍼레이터가 만드는 파드"** 를 먼저 열거한다. 라벨 `catalog-canary-probe` 는 `infra/cicd` 와의 암묵 계약이므로 라벨이 바뀌면 정책도 바뀌어야 한다.
- **증빙**: [`TS-021-argo-analysis-blocked-FAILED.log`](../evidence/phase3/secops/TS-021-argo-analysis-blocked-FAILED.log), [`smoke-prod-after-cnp-run1-FAILED.log`](../evidence/phase3/secops/smoke-prod-after-cnp-run1-FAILED.log) → [`smoke-prod-after-cnp-L7.log`](../evidence/phase3/secops/smoke-prod-after-cnp-L7.log)

## TS-022 — Trivy 스캔이 Java DB 다운로드 때문에 타임아웃

**결론**: Trivy Operator 기본값(Standalone)은 **스캔 Job 마다** 취약점 DB(142 MiB)와 Java DB(≈964 MiB)를 새로 받는다. 이 호스트에서는 `mirror.gcr.io` 다운로드가 약 0.9 MB/s 라 Java DB 한 번에 15분 이상 → 스캔 기본 타임아웃 5분을 넘겨 `VulnerabilityReport` 가 0건이었다. DB 캐시를 PVC 로 영속하고 Job 의 `/tmp/trivy/.cache` 에 마운트해 해결했다.

- **증상**: 설치 후 7분 동안 `kubectl -n ticketing get vulnerabilityreports` 비어 있음. operator 로그 `level=error … Scan job container … status.reason=Error`, 스캔 로그 말미 `FATAL … walk error: context deadline exceeded`, 그 앞에 `963.84 MiB / 963.84 MiB … 900.62 KiB/s`.
- **배제한 원인**: 네트워크 단절 아님 — 같은 노드의 파드에서 `curl` 로 Cloudflare 30 MB 를 2.1 MB/s, `mirror.gcr.io` 의 DB 블롭 50 MB 를 1.2 MB/s 로 받음(느릴 뿐).
- **해결**: ① `secops/trivy/cache-pvc.yaml`(8Gi, local-path) + 차트 `trivyOperator.scanJobCustomVolumes/…Mount` 로 `/tmp/trivy/.cache` 마운트(init·main 컨테이너 모두 적용되는 것을 Job 스펙으로 확인). ② 최초 1회는 호스트 Trivy 캐시(`~/Library/Caches/trivy/{db,java-db}`, 3.3 GiB, 같은 날 공식 DB)를 `seed-cache.sh` 로 복사(35초) — 이후 갱신은 오퍼레이터 init 컨테이너가 `NextUpdate` 기준으로 수행. ③ `trivy.timeout` 20m. 적용 후 dev 에서 스캔 시작 ~100초 만에 첫 리포트.
- **트레이드오프**: prod 는 PVC 가 `prod-w2` 에 고정(local-path)되어 스캔 Job 이 그 노드에서만 돈다. 호스트 캐시 시딩은 이 Mac 의 느린 네트워크 우회이며, 다른 환경에서는 시딩 없이 첫 스캔이 DB 를 받게 둬도 된다(`seed-cache.sh` 는 호스트 캐시가 없으면 오류로 중단).
- **증빙**: [`TS-022-trivy-scan-timeout-FAILED.log`](../evidence/phase3/secops/TS-022-trivy-scan-timeout-FAILED.log)(발췌 — 원본 로그는 파드 재시작으로 유실), [`trivy-dev-install.log`](../evidence/phase3/secops/trivy-dev-install.log), [`trivy-operator-reports.txt`](../evidence/phase3/secops/trivy-operator-reports.txt)

## TS-023 — Gatekeeper 라벨 제약이 템플릿 없는 Rollout 을 오탐

**결론**: 라벨 제약을 `ticketing` 에 **dryrun 으로 먼저** 걸었더니 audit 가 `Rollout catalog-search-service` 의 필수 라벨 3종 누락 3건을 보고했다. 실제로는 Rollout 메타데이터에 라벨 3종이 모두 있고, 템플릿(`spec.template`)이 없는 `workloadRef` 방식이라 "템플릿 라벨"을 읽는 내 Rego 가 빈 값을 본 것이다. 곧바로 `deny` 였다면 병렬 작업의 카나리 배포를 막았을 오탐이다.

- **해결**: 파드 템플릿이 없는 객체는 템플릿 라벨 검사에서 제외(`has_subject`). 실제 파드는 Pod 단계 admission 에서 같은 제약으로 검사되므로 우회가 아니다. 템플릿이 **있는데** 라벨이 없는 Deployment 는 계속 위반으로 잡힌다. 수정 후 audit `ticketing-required-labels` violations=0, 이후 `deny` 로 전환.
- **교훈**: 강제 정책은 dryrun → 위반 0 확인 → deny 순서로 올린다(`dev` 에 Gatekeeper 가 없어 "dev 먼저" 대신 이 순서를 썼다).
- **증빙**: [`TS-023-gatekeeper-rollout-workloadref-FAILED.log`](../evidence/phase3/secops/TS-023-gatekeeper-rollout-workloadref-FAILED.log), [`gatekeeper-audit.log`](../evidence/phase3/secops/gatekeeper-audit.log)

## TS-024 — privileged 위반을 PodSecurity 가 먼저 거부해 Gatekeeper 증명이 안 됨

**결론**: 위반 매니페스트 3번(privileged Pod)을 apply 하자 거부 메시지가 `violates PodSecurity "baseline:latest"` 였다 — `ticketing` NS 에 `pod-security.kubernetes.io/enforce=baseline` 이 이미 있어 **Gatekeeper 까지 가지 못했다.** 거부는 났지만 "Gatekeeper 정책이 동작한다"는 증거가 아니다. 같은 위반을 **Deployment** 로 내면(PSA 는 워크로드 컨트롤러를 enforce 하지 않고 warn 만) Gatekeeper 가 `[ticketing-disallow-privileged] container <pause> is privileged …` 로 거부한다.

- **의미**: privileged 는 PSA(baseline) + Gatekeeper 가 **이중**으로 막는다. Pod 직접 생성은 PSA 가 먼저, 컨트롤러 경유는 Gatekeeper 가 먼저 잡는다. 테스트 파일 `03-violate-privileged.yaml`(Pod, PSA 거부)과 `03b-violate-deployment-privileged.yaml`(Deployment, Gatekeeper 거부)를 둘 다 보관.
- **증빙**: [`gatekeeper-admission-tests.log`](../evidence/phase3/secops/gatekeeper-admission-tests.log)

## TS-025 — `netpol-verify.sh` 의 검증 결함 3건

**결론**: 정책은 맞았고 검증 스크립트가 틀렸다. ① 서비스로 트래픽이 가지 않도록 일부러 Readiness 를 영원히 실패시킨 디버그 파드를 `kubectl wait --for=condition=ContainersReady` 로 기다려 120초를 헛되이 소모(도구 타임아웃) → 컨테이너 `running` 을 폴링. ② busybox `nslookup redis-sentinel.data.svc` 가 비FQDN 이라 `rc=1`(실제 DNS 는 정상 — 같은 파드의 `nc` 이름 해석은 성공) → FQDN `….svc.cluster.local` 사용. ③ **무효 PASS**: 이전 실행의 `Terminating` 파드가 남은 채 재실행되어 `np-catalog rc=137`(SIGKILL) 이 "BLOCK PASS" 로 집계되고 `np-edge`/`np-unlabeled` 의 DROPPED 로그가 비었다. 결과가 PASS 여도 무효 → 실행 시작 시 잔여 파드가 사라질 때까지 `kubectl wait --for=delete` 하도록 수정.

- **교훈**: "차단됨" 테스트는 rc≠0 만으로는 부족하다(다른 이유로도 실패한다). Hubble DROPPED 를 **같은 실행 안에서** 함께 확인해야 원인이 정책임을 말할 수 있다.
- **증빙**: [`netpol-verify-dev-run1-FAILED.log`](../evidence/phase3/secops/netpol-verify-dev-run1-FAILED.log) → [`netpol-verify-dev-run2-INVALID-leftover-pods.log`](../evidence/phase3/secops/netpol-verify-dev-run2-INVALID-leftover-pods.log) → [`netpol-verify-dev.log`](../evidence/phase3/secops/netpol-verify-dev.log) · [`netpol-verify-prod.log`](../evidence/phase3/secops/netpol-verify-prod.log); L7 첫 실행의 `DELETE` 검증 줄(busybox `nc` 수동 HTTP)은 신뢰할 수 없어 제거 → [`netpol-verify-dev-L7-run1-FAILED.log`](../evidence/phase3/secops/netpol-verify-dev-L7-run1-FAILED.log)

## TS-026 — Vault 데모 스크립트 결함

**결론**: 1차 실행에서 두 항목이 실패했다. ① `has_table_privilege(…,'DROP')` — PG 에 `DROP` 권한 종류가 없다(`unrecognized privilege type`) → `TRUNCATE` 로 교체. ② TTL 만료 실증용 임시 역할 `ticketing-ro-ttl-demo` 가 연결의 `allowed_roles` 에 없어 `is not an allowed role`(500) → 데모 중에만 `allowed_roles` 에 추가하고 끝나면 원복(비밀번호는 건드리지 않는 부분 갱신). 부수적으로 `vault status` 의 stderr 를 stdout 에 섞어 `jq` 가 `parse error` 를 냈다(동작에는 영향 없었으나 가려진 오류가 될 수 있어 `2>&1` 제거).

- **작성 중 차단한 사고**: 데모 스크립트 말미에 정리용으로 `vault token revoke -self` 를 **root 토큰으로** 실행하는 줄을 넣었다가 실행 전 리뷰에서 발견해 삭제했다(root 토큰이 폐기되면 Vault 를 다시 `operator generate-root` 로 복구해야 한다). 제한 토큰 폐기는 해당 토큰으로 따로 수행.
- **증빙**: [`vault-demo-run1-FAILED.log`](../evidence/phase3/secops/vault-demo-run1-FAILED.log) → [`vault-demo.log`](../evidence/phase3/secops/vault-demo.log), [`vault-init-unseal-run1-warnings.log`](../evidence/phase3/secops/vault-init-unseal-run1-warnings.log)

## TS-027 — Trivy Operator 가 Phase 2 가 보지 않은 이미지의 CRITICAL 을 찾음

**결론**: Phase 2 의 로컬 Trivy 는 **서비스 이미지 7개만** 봤다. 오퍼레이터는 `ticketing` 의 모든 파드 이미지를 스캔해 두 가지를 추가로 찾았다 — (a) `edge-gateway` 의 Nginx 사이드카 `nginxinc/nginx-unprivileged:1.28.0-alpine`: **CRITICAL 3 / HIGH 33**(`libcrypto3`/`libssl3` 3.3.5-r0 → CVE-2026-31789, `brotli-libs` 1.1.0-r2 → CVE-2026-111497), (b) Argo Rollouts 분석 Job 의 `curlimages/curl:8.11.1`: **CRITICAL 5 / HIGH 16**(같은 두 CVE). 서비스 이미지 7개는 CRITICAL 2 / HIGH 0 으로 Phase 2 `TS-007` 과 정확히 일치한다.

- **상태**: **미해결**(사용자 방침 "측정을 끝낸 뒤 개발"). 고치려면 nginx 베이스를 패치된 알파인 계열 태그로, curl 을 최신 태그로 올린다(수정 버전: openssl 3.3.7-r0, brotli 1.1.1-r0 — Trivy 가 보고한 fixedVersion). 새 태그의 존재 여부는 아직 확인하지 않았다.
- **증빙**: [`trivy-operator-reports.txt`](../evidence/phase3/secops/trivy-operator-reports.txt)

---

## Phase 3 — GitOps · 점진 배포 · CI (infra/cicd)

## TS-030 — Argo Rollouts 차트의 `podLabels` 가 selector 를 깨뜨림

**결론**: 컨트롤러 파드에 계약 라벨을 달려고 `controller.podLabels` 에 `app.kubernetes.io/component` 까지 넣었더니 차트가 같은 키를 selector 에 쓰고 있어 Deployment 생성이 거부됐다. `part-of` 만 남겨 해결.

- **증상**: `Deployment.apps "argo-rollouts" is invalid: spec.template.metadata.labels: ... selector does not match template labels` → helm release `failed`(리비전 1).
- **해결**: `component` 제거 후 같은 이름으로 `helm upgrade --install` (실패 리비전을 덮어써 복구). 필수 라벨 강제는 `ticketing` NS 만이라 `argo-rollouts` NS 에는 영향 없음.
- **증빙**: [`rollouts-install-run1-FAILED.log`](../evidence/phase3/cicd/rollouts-install-run1-FAILED.log), [`rollouts-install-run2.log`](../evidence/phase3/cicd/rollouts-install-run2.log)

## TS-031 — ArgoCD 최소권한 SA 가 클러스터 캐시 동기화에서 403

**결론**: 대상 클러스터 SA 를 `ticketing` NS 의 앱 리소스 종류로만 제한했더니, ArgoCD 가 클러스터 캐시를 만들려고 네임스페이스의 **모든 종류**(Secret, `FailoverQuorum.postgresql.cnpg.io` …)를 list 하다 403 이 나 두 Application 이 `Unknown` 이 됐다. 권한을 넓히는 대신 ArgoCD 가 **보는 종류**를 `argocd-cm` 의 `resource.inclusions` 로 줄였다(Secret 은 읽지 않는다).

- **증상**: `Failed to load live state ... failed to load initial state of resource Secret: ... secrets is forbidden` (prod), `FailoverQuorum.postgresql.cnpg.io ... forbidden` (dev).
- **시행착오**: 처음 `resource.inclusions` 에 `clusters` 필드 없이 넣었을 때는 오류가 그대로였고, 각 항목에 `clusters: ["*"]` 를 추가하고 controller/server/repo-server 를 재시작한 뒤 "Cluster successfully synced" 가 나왔다. (필드 누락이 원인이었는지 재시작이 원인이었는지는 분리 검증하지 않았다 — 둘 다 적용.)
- **증빙**: 설정 `infra/cicd/argocd/values.yaml` (`configs.cm`), 결과 [`argocd-sync-dev-prod.log`](../evidence/phase3/cicd/argocd-sync-dev-prod.log)

## TS-032 — nginx dumb-HTTP Git 을 ArgoCD 가 읽지 못함

**결론**: 클러스터 내부 임시 Git 을 "bare repo + `git update-server-info` + nginx 정적 서빙"(dumb HTTP)으로 만들었더니 ArgoCD 가 `failed to list refs: unexpected EOF`. ArgoCD 의 ref 조회(go-git)는 smart HTTP 만 쓴다. lighttpd + `git-http-backend`(CGI)로 교체.

- **함정들**: Alpine 에서 `git-http-backend` 는 `git` 이 아니라 `git-daemon` 패키지에 있다. busybox 에는 `httpd` 애플릿이 없다(`httpd: applet not found`). 로컬 `docker run --read-only` 로 `git ls-remote`/`clone` 이 되는 것을 확인한 뒤 클러스터에 올렸다.
- **증빙**: [`gitsnap-build-run2-nginx-dumb-http-FAILED-in-argocd.log`](../evidence/phase3/cicd/gitsnap-build-run2-nginx-dumb-http-FAILED-in-argocd.log) → [`gitsnap-build-run4.log`](../evidence/phase3/cicd/gitsnap-build-run4.log), 소스 `infra/cicd/argocd/gitsnap/`

## TS-033 — 스냅샷 이미지를 같은 태그로 재푸시 (TS-020 위반) + 비밀 검사 오탐

**결론**: 스냅샷 이미지 태그를 "트리 해시"만으로 만들었는데 서버 정의(Dockerfile)를 nginx → lighttpd 로 바꾼 뒤에도 트리가 같아 **같은 태그(`snap-45ba418f9630`)로 내용이 다른 이미지를 푸시**했다. TS-020 에서 금지한 패턴이다. 태그에 서버 정의 해시를 포함시켜(`snap-<트리>-<서버6자>`) 재발을 막았다.

- **영향**: 레지스트리에 같은 태그의 옛 다이제스트가 덮어써졌고(레지스트리는 mutable), 노드 캐시가 구버전을 쓸 수 있었으나 파드가 새 노드 캐시 없이 시작해 실제 오동작은 관찰하지 못했다. 이후 올바른 새 태그(`snap-45ba418f9630-<해시>`)로 재배포했다.
- **별건(오탐)**: 스냅샷 비밀 검사 정규식이 `secretName: edge-gateway-tls`(참조일 뿐)를 비밀로 오탐해 첫 실행이 중단 → `secretName|secretKeyRef|secretRef` 줄을 제외. 증빙: [`gitsnap-build-run1-FAILED-secretName-false-positive.log`](../evidence/phase3/cicd/gitsnap-build-run1-FAILED-secretName-false-positive.log)

## TS-034 — 롤백 측정이 이전 리비전의 AnalysisRun 을 읽음 (가짜 0.2 s)

**결론**: 드릴 스크립트가 "가장 최근 AnalysisRun 의 phase" 로 실패를 감지했는데, 새 리비전의 AnalysisRun 은 카나리 파드가 Ready 가 된 뒤에야 생긴다. 그 전에는 직전 불량 리비전의 `Failed` AnalysisRun(같은 파드 템플릿 해시라 이름 접두사까지 동일)이 보여 **배포 0.2 초 만에 "롤백 완료"** 라는 거짓 수치가 3번 나왔다. 드릴 시작 시점의 최대 AnalysisRun revision 을 기록하고 그보다 큰 revision 만 보도록 고쳤다(이름 접두사만으로는 부족 — 같은 불량 템플릿을 반복 배포하면 해시가 같다).

- **교훈**: 실측값이 "너무 좋으면" 먼저 측정 도구를 의심한다. 거짓 실행본은 삭제하지 않고 [`superseded/`](../evidence/phase3/cicd/superseded/) 에 `FAILED-stale-analysisrun*` 로 보존.
- 유효 회차: 5회(회차 1 은 수정 전 스크립트지만 첫 Failed 가 실제 새 AnalysisRun 이라 값이 맞음 — 서버측 AnalysisRun 타임스탬프로 교차 확인).

## TS-035 — `kubectl apply -k` 로 "Git 상태 복귀" 가 되지 않음

**결론**: 드릴이 `kubectl patch` 로 파드 템플릿에 넣은 어노테이션은 `last-applied-configuration` 에 없어서, 이후 `kubectl apply -k` 가 그것을 **지우지 않았다**. Rollout 이 안 움직여 "복귀" 가 되지 않은 채 대기했다. `restore` 모드가 먼저 어노테이션을 명시적으로 제거한 뒤 apply 하도록 수정. GitOps(ArgoCD 3-way diff)에서도 같은 이유로 **수동 patch 로 추가된 필드는 diff 에 안 잡힐 수 있다** — 드리프트 시험은 Git 에 선언된 필드(HPA `maxReplicas`)로 했다.

## TS-036 — 병행 적용된 default-deny 가 분석 Job 을 막음

**결론**: 롤백 드릴 중간에 `secops` 가 `ticketing` NS 에 `default-deny-all` CiliumNetworkPolicy 를 적용하자, 분석 Job(`catalog-canary-probe`) → 카나리 파드 호출이 막혀 요청 8건이 모두 3 s 타임아웃(Job 37 s)이 됐다. 그 회차(3b)는 "정책 적용 중"이라 정식 표에서 제외했다. secops 가 `catalog-canary-probe` 정책(Job egress → catalog:8080, catalog ingress ← probe)을 추가한 뒤 회차 4, 5 는 정책 적용 상태에서 정상 측정됐다.

- **교훈**: 정책이 걸린 NS 에서 AnalysisRun Job 은 일반 워크로드와 같은 취급이다 — 라벨(`app.kubernetes.io/name: catalog-canary-probe`)을 계약으로 삼아 정책을 만들어야 한다. 정책이 막으면 분석은 "실패"로 판정되어 **정상 카나리도 abort** 된다(fail-closed, 의도된 방향이지만 원인 파악이 늦어질 수 있음).
- **증빙**: [`superseded/drill-bad-run3b-INVALID-concurrent-default-deny-*`](../evidence/phase3/cicd/superseded/), 회차 4·5 `drill-bad-run{4,5}-*`

## TS-037 — `pipeline.sh` 두 가지 결함

**결론**: (1) `echo "... $n건"` 에서 bash 가 `$n` 뒤의 한글 첫 바이트를 변수명으로 읽어 `unbound variable` 로 중단 → `${n}건`. (2) 첫 실행의 build/test 단계가 Gradle `UP-TO-DATE` 로 **테스트를 실제로 재실행하지 않았다** → `cleanTest`/`cleanIntegrationTest` 를 앞에 붙여 매번 실행(단위 35 · 통합 23 PASSED 를 로그에서 직접 센다).

- **증빙**: [`pipeline-run1-FAILED-script-bug-unbound-variable.log`](../evidence/phase3/cicd/pipeline-run1-FAILED-script-bug-unbound-variable.log) → [`pipeline-run2-dry-run-FAILED-trivy.log`](../evidence/phase3/cicd/pipeline-run2-dry-run-FAILED-trivy.log) (Trivy 에서 실패하는 것이 정상)

## TS-038 — Rollout 전환이 스모크의 Ready 검사를 속일 뻔함

**결론**: `smoke.sh` 는 `spec.replicas` 와 `readyReplicas` 가 같으면 Ready 로 본다. prod `catalog-search-service` Deployment 는 이제 `replicas: 0` 이라 `0 == 0` 으로 **항상 통과**한다(파드가 하나도 없어도). 검사를 지우지 않고, Rollout 이 존재하면 Rollout 의 `availableReplicas == spec.replicas`, `phase == Healthy`, `replicas != 0` 만 인정하도록 분기를 추가했다.

- **증빙**: [`smoke-prod-after-rollout-migration.log`](../evidence/phase3/cicd/smoke-prod-after-rollout-migration.log), 최종 [`smoke-prod-final.log`](../evidence/phase3/cicd/smoke-prod-final.log) · [`smoke-dev-final.log`](../evidence/phase3/cicd/smoke-dev-final.log)

## TS-039 — Scouter Server: 공식 이미지 없음, 직접 빌드 후 JDK 21 에서 CrashLoop

**결론**: arm64 용 공식 Scouter Server 이미지를 확인하지 못해(`docker manifest inspect scouterapm/scouter-server:{latest,2.21.3,2.20.0}` → `no such manifest`) 서비스 Dockerfile 과 같은 릴리스 `scouter-all-2.21.3.tar.gz`(같은 sha256)로 non-root(10001) 이미지를 직접 빌드했다. 첫 두 빌드는 JDK 21 에서 기동하지 못했다.

- **증상**: `scouter-server-0` CrashLoopBackOff. 로그: `NullPointerException: ... "com.sun.xml.bind.v2.runtime.reflect.opt.Injector.defineClass" is null` → `scouter.server.Logger$` 초기화 실패.
- **원인**: 서버가 번들한 구형 JAXB RI 가 `sun.misc.Unsafe.defineClass`(JDK 11+ 에서 제거)를 최적화 경로로 쓰다가 실패. 서버 JAR 은 JDK 8 시절 코드이고 베이스 이미지가 JRE 21 이다.
- **해결**: JVM 옵션 `-Dcom.sun.xml.bind.v2.bytecode.ClassTailor.noOptimize=true`. 태그 `2.21.3-1` 은 옵션 없는 이미지, `-2` 는 sed 실패(BSD sed `-i` 인자 누락)로 같은 내용이 올라간 태그라서 **TS-020/033 원칙(같은 태그 재푸시 금지)에 따라 새 태그 `2.21.3-3`** 으로 올렸다. `-1`/`-2` 는 레지스트리에 남아 있으나 쓰지 않는다.
- **증빙**: [`observability/scouter/Dockerfile`](../../observability/scouter/Dockerfile), [`scouter-server.yaml`](../../observability/scouter/scouter-server.yaml), `docs/evidence/phase4/trace-*/scouter-*.json`(서버가 XLog 를 받음)

## TS-040 — Hubble 메트릭 설정 변경이 에이전트에 적용되지 않음

**결론**: `cilium-common.yaml` 의 `hubble.metrics.enabled` 에 `labelsContext` 를 넣고 `04-cilium.sh` 를 실행하면 ConfigMap `cilium-config`(`hubble-metrics`)는 바뀌지만 **cilium DaemonSet 은 재시작되지 않는다**(파드 AGE 4h6m 유지, 새 라벨 시계열 0건). `kubectl rollout restart ds/cilium` 이 필요했다.

- **원인**: 차트가 해당 ConfigMap 해시를 파드 템플릿에 넣지 않는다(실측). 기본 설정(`dns drop tcp flow icmp http`)은 라벨이 노드 단위 `type/verdict` 뿐이라 서비스별 플로우·드롭을 구분할 수 없다.
- **영향 기록**: prod 4노드 롤링 재시작 약 50 초(`prod-rollout-restart.log`), 재시작 직후 `smoke.sh prod` 38 PASS. dev·platform 에도 같은 파일을 적용(파일과 라이브 값 일치 유지).
- **한계**: `destination_workload` 는 Hubble 이 값을 못 채우는 구간이 있어 시계열에 빠진다(빈 라벨은 생략). `hubble_dns_*` 는 DNS L7 규칙이 없어 **생성되지 않는다**.
- **증빙**: [`docs/evidence/phase4/cilium/`](../evidence/phase4/cilium/)

## TS-041 — 카나리 분석 게이트(p95 ≤ 1.0 s)가 에이전트의 콜드 첫 요청에 실패

**결론**: prod overlay 에 에이전트를 켜자 catalog 카나리 AnalysisRun 이 1차 `p95_seconds=1.299485`, 재시도 1회차 `1.049573` 으로 **FAIL p95**, 2회차(`24.2`)는 `0.008559` 로 통과해 Rollout 이 Healthy 가 됐다. 게이트(`max-p95-seconds: 1.0`)는 **수정하지 않았다**.

- **원인(추정 — 분해 측정은 하지 않음)**: 프로브 8건 중 첫 요청이 콜드 JVM + 에이전트 계측 클래스 로딩으로 느리고, p95(8건 중 최댓값)가 그 한 건이다. 에이전트 적용 전에는 같은 게이트를 통과했다.
- **의미**: 에이전트를 켠 파드는 기동 직후 첫 요청이 느려 카나리 게이트가 플래키하다. 해결책 후보(사용자 결정): 게이트 임계 재검토, 카나리 프로브 앞에 워밍업 요청, 에이전트 계측 범위 축소.
- **증빙**: [`canary-analysis-run24-FAILED.log`](../evidence/phase4/argocd/canary-analysis-run24-FAILED.log), [`canary-analysis-run24.1-FAILED.log`](../evidence/phase4/argocd/canary-analysis-run24.1-FAILED.log), [`catalog-canary-after-agents.txt`](../evidence/phase4/argocd/catalog-canary-after-agents.txt)

## TS-042 — 주문 trace 가 Kafka 경계에서 끊김

**결론**: 주문 3건 모두 Tempo 의 단일 trace 에는 `edge-gateway → order-payment → inventory-lock`(동기, 32~36 스팬·3 서비스, Postgres/Redis 스팬 포함)만 들어 있다. Kafka 를 건넌 구간은 **별도 trace** 다(`OutboxRelay.poll` 루트). 따라서 "E2E 100% 연결"은 달성되지 않았다.

- **증상**: 같은 `trace_id` 로 조회한 trace 의 `kafka_spans_in_trace = 0`. TraceQL `{ span.messaging.kafka.message.key = "<orderId>" }` 로는 릴레이 trace 2개(order-payment 릴레이 21~22 스팬: 발행 + settlement/notification 소비, ledger 릴레이 6 스팬: `ledger.posted` 발행 + notification 소비)가 나온다.
- **원인**: Outbox 행에는 요청 시점 `traceparent` 가 저장돼 있다(`00-<trace_id>-…`, DB 로 확인). 그러나 릴레이는 스케줄러 스레드에서 `OutboxRelay.poll` 새 루트 스팬을 만들고, OTel 카프카 계측은 **현재 컨텍스트**를 레코드 헤더에 주입하므로 envelope 의 traceparent 는 헤더로 쓰이지 않는다. 소비자는 헤더를 읽어 릴레이 trace 에 합류한다.
- **상관 방법(ID 기반, trace 연결 아님)**: 메시지 키(= orderId) 속성. 코드는 수정하지 않았다(`services/` 금지) — 개선안은 릴레이가 envelope traceparent 를 부모 컨텍스트로 복원하거나 span link 를 추가하는 것.
- **증빙**: `docs/evidence/phase4/trace-<id>/tempo-kafka-by-orderid-search.json`, `tempo-kafka-trace-*.json`, `summary.json`

## TS-043 — Hubble flow 링버퍼가 1분 만에 덮임

**결론**: 주문 후 `hubble observe --since 12m` 를 호출하자 가장 오래된 flow 가 47 초 전이었다(ticketing 의 probe/스크레이프 트래픽 때문에 노드당 링버퍼가 빠르게 순환). 사후 조회로는 주문 시점 flow 를 못 얻어, `trace-one-order.sh` 가 주문 **전에** `hubble observe --follow` 를 띄우고 주문 후 25 초까지 수집한다.

- **관측**: 1건당 1,190~1,320 flow 를 수집. 주문 구간에서 `edge→order:8080`(신규 SYN) 은 3건 중 2건에서만 보였다(첫 건은 keep-alive 연결 재사용으로 신규 연결 없음 — 추정). L7 flow 는 0 (ticketing 에 L7 정책/가시성이 없어 traceparent 헤더를 볼 수 없음).
- **NodePort 분류 확인**: 에이전트가 platform 으로 나가는 트래픽은 목적지 라벨 `cidr:192.168.67.28/32` + `reserved:world`, 포트 30317/30610, verdict FORWARDED(정책 `observability-egress-platform` 적용 후).

## TS-044 — 작은 결함 3건

**결론**: (1) Tempo metrics-generator 의 exemplar 라벨은 `traceID` 인데 Grafana 데이터소스 `exemplarTraceIdDestinations` 를 `trace_id` 로 줘서 exemplar 에서 trace 로 못 감 → `traceID` 로 수정. (2) 신규 시계열의 첫 샘플부터 `increase()` 는 0 이라 주문 직후 RED 의 `increase` 는 0 으로 나온다 → 증빙은 누적값(`..._count_total`)을 함께 기록. (3) `promtool check rules` 가 같은 `record` 이름 4건을 중복으로 거부(앱 서비스/게이트웨이 에러율을 따로 정의) → `or` 로 한 규칙에 합침.

- **증빙**: `observability/rules/check.sh` 출력(25 + 14 rules SUCCESS), `trace-*/prometheus-red.json`, `prometheus-exemplars.json`

## TS-045 — Tempo OOMKilled CrashLoop, 그리고 내가 그것을 못 본 이유

**결론**: 완료 보고 직후 `tempo-0` 이 limit 1Gi 에서 OOMKilled → CrashLoopBackOff(재시작 6회+)에 빠졌고, 그 동안 Grafana 의 Tempo datasource 는 `no route to host`, exemplar 는 0건이었다. **내 보고의 "Tempo 421Mi / limit 1Gi"는 설치 직후 한 시점의 `kubectl top` 이었고, 그 뒤 재시작·메모리 추이·파드 상태를 다시 확인하지 않았다.** 마지막 점검(`kubectl get pods`)도 `monitoring`/`ticketing` 위주였고 `observability` NS 의 Tempo 상태·재시작 횟수는 최종 회귀 항목에 넣지 않았다. 주문 3건의 Tempo 조회는 Tempo 가 떠 있던 구간(06:0x~06:2x UTC)의 것이라 유효하지만, 그 뒤 상태를 보증하지 않았다.

- **증상**: `tempo-0` `0/1 CrashLoopBackOff`, `lastState.terminated.reason=OOMKilled`(exit 137), 기동 약 5~7 초 뒤 사망. 로그 마지막 줄은 `Tempo started` 직후 `flush.go msg="completing block"`(`03-logs-previous.txt`).
- **원인(근거)**:
  1. 디스크는 작았다: WAL 61 MB, 블록 360 KB, generator 4.8 MB(`07-pvc-usage-before.txt`) — WAL 폭주가 아니다.
  2. 힙 프로파일(수정 후 재기동 직후 `heap_alloc` 1.09 GB, 프로파일 `inuse` 605 MB, `12-heap-top.txt`): 상위가 전부 `parquet-go` 버퍼(`bufferPool.newBuffer` 229 MB, `newRowGroupRows` 157 MB, `newRepeatedColumnBuffer` 62 MB). 즉 **WAL 블록을 parquet 블록으로 완성(completing block)할 때의 일시적 메모리**가 지배적이고, 재기동 시 이전 WAL 블록 2~3개를 한꺼번에 완성하며 1Gi 를 넘는다. `GOMEMLIMIT` 미설정이라 Go GC 가 limit 앞에서 회수하지 않았고, `ingester` 블록 설정은 기본값(큰 블록)이었다.
  3. 설치 직후 421Mi 였던 이유: 그때는 WAL 이 비어 있었다. 이후 에이전트가 붙은 prod 19 파드가 스팬을 지속 공급(아래)해 WAL 이 쌓였고, 완성 시점 메모리가 limit 을 넘었다.
  4. 입력 스팬: 조치 전 OTel Collector 수신 **약 117 spans/s**(60초 증가분 7,048, `04-span-rate-before.txt`; 누적 수신 277k). Tempo span-metrics 기준 최근 20분 79,040 스팬 중 **`OutboxRelay.poll` + `SELECT *.outbox` 가 약 60%**(inventory/order 각 ~9.3k×2, ledger ~6.2k×2), Redis `SENTINEL`/`PING`(~10k), 스케줄러(`ExpirySweeper.sweep`, `AdmissionScheduler.tick`), 액추에이터 헬스/프로메테우스 서버 스팬(파드당 ~340/20분)(`05-span-mix-before.txt`). Tempo 다운 동안 Collector 재시도 큐(용량 1000, 245→275 증가, send_failed 2,343)가 쌓여 재기동 직후 몰려 들어온 것도 원인 후보(미분리).
- **해결(적용)**:
  - Tempo: limit 2Gi / requests 768Mi, `GOMEMLIMIT=1600MiB`, ballast 제거(0), `ingester` `trace_idle_period 10s · max_block_duration 5m · max_block_bytes 20MB · flush_check_period 10s`, `metrics_generator max_active_series 30000`. 재기동 후 메모리: 기동 직후 1.23 GiB → 813 Mi → 이후 696 Mi → 363 Mi 로 하강(`09-tempo-stability-15min.csv`, 06:46:32 까지 **약 11분 재시작 0**). 기동 직후 피크가 약 1.2 GiB 였으므로 **1Gi 로는 모자랐고 2Gi 가 필요**하다는 실측이다.
  - 소음 제거(OTel Collector): `filter/actuator`(`GET /actuator*` 서버 스팬 제거) + `tail_sampling`(HTTP 서버 스팬이 있는 트레이스 = **주문 등 요청 트레이스 100% 유지**, 메시징(Kafka) 스팬이 있는 트레이스 = 릴레이 발행/소비 유지, 에러 트레이스만 유지; 나머지 = 빈 폴링·Redis 배경 스팬·스케줄러는 폐기). Collector limit 384→512Mi. **조치 후 초당 스팬 수는 측정하지 못했다**(클러스터 정지, 아래) — 효과는 미검증.
  - 사이드카: `prometheusConfigReloader.resources`(config-reloader/init-config-reloader), `grafana.sidecar.resources`(grafana-sc-dashboard/datasources) 지정. 전체 컨테이너 requests/limits 표(`13-resources-all-containers.txt`)에서 누락 0.
  - 알림 `observability/rules/platform-stack-alerts.yaml`: `ObsStackContainerRestarting`, `ObsStackContainerOOMKilled`, `ObsStackPodCrashLoop`, `ObsStackPodNotReady`, `ObsStackTargetDown`, `ObsStackMemoryNearLimit`(`promtool` 6 rules SUCCESS). **고치기 전에 규칙을 먼저 넣어 현재 CrashLoop 에 firing 되는 것을 확인**: `ObsStackContainerRestarting`/`ObsStackContainerOOMKilled` 06:33:30Z, `ObsStackPodCrashLoop` 06:34:30Z firing, AlertManager 도달(`08-alerts-firing-during-crashloop.txt`). platform 의 kube-state-metrics 는 수집되고 있었다(`kube_pod_container_status_last_terminated_reason` 값 확인).
  - WAL 을 버리지 않았다 → 트레이스 유실 없음(수정 중 Tempo 를 잠시 0 replicas 로 내린 약 3분과, 장애 중 Collector 큐 백로그(Collector 재배포로 폐기)의 스팬은 유실).
- **미수행(클러스터 정지로)**: 15분 연속 관측 완료(약 11분 관측), `kubectl delete pod tempo-0` 수동 재시작 검증, 주문 1건 재조회(Tempo 스팬 수·exemplar·datasource health), 조치 후 스팬 레이트 측정, `smoke.sh`/`netpol-verify.sh`/ArgoCD 회귀. 06:46:32Z 이후 platform/dev/prod 전 노드가 호스트에서 도달 불가(`15-OUTAGE-NOTE.txt`) — 내가 VM 을 멈춘 것이 아니며 원인은 미확정, 승인 없이 재기동하지 않았다.
- **남은 위험**: (1) 2Gi 가 platform 워커(8Gi)에 얹히는 총량 재확인 필요(requests 기준 워커 ~29→약 35%), (2) tail_sampling 의 "HTTP 서버 스팬 보존" 정책이 카탈로그 읽기 트래픽도 전부 남겨 부하 시 스팬 수가 여전히 클 수 있음(Phase 5 부하에서 재측정), (3) 완료 보고 이전에도 `kubectl top` 단발 수치로 "안정"을 말한 것이 근본 실수 — 이후 모든 "안정" 표기는 재시작 0 과 시간 범위를 같이 적는다.
- **증빙**: [`docs/evidence/phase4/tempo-oom/`](../evidence/phase4/tempo-oom/)

## TS-046 — 호스트(MacBook) 슬립으로 전체 클러스터 정지

**결론**: 2026-12-04 15:39:55 KST 노트북 덮개를 닫자 호스트가 잠들었고(`Clamshell Sleep`), Tart VM 9대 프로세스는 살아 있었지만 **전부 함께 얼었다**. 15:55:02 에 깨어난 뒤 노드가 호스트에서 다시 도달되기까지 약 9분, prod 파드 정상까지 약 15분, dev 정상까지 약 20분, **수동 조치를 포함한 완전 정상화는 약 34분**(wake → 16:29 `smoke.sh prod` 38 PASS)이었다. 데이터 유실은 PG·Redis 모두 확인되지 않았다(근거 아래). `caffeinate -ims` 는 덮개 닫힘 슬립을 막지 못한다.

```mermaid
flowchart LR
    L["덮개 닫힘\n15:39:55 Sleep"] --> F["VM 9대 동결\n(시계도 정지)"]
    F --> W["Wake 15:55:02"]
    W --> N["노드 9/9 ping\n16:04:02"]
    N --> C["chrony 수동 step\n~16:05 (-685s)"]
    N --> E["dev-w1/prod-w1 NotReady\n파드 축출·재스케줄"]
    E --> P["CNPG 페일오버 16:07\nSentinel 페일오버 ~16:03"]
    C --> R["prod 정상 16:10\ndev 정상 16:15"]
    P --> R
    R --> M["수동 조치 16:19~16:29\nPG 재클론·카탈로그 재시작·Vault unseal"]
```

### 타임라인 (KST, 2026-12-04)

| 시각 | 사건 | 출처 |
|---|---|---|
| 15:39:55 | 덮개 닫힘 — `Clamshell Sleep`. 이후 DarkWake/Maintenance Sleep 반복(15:39:58~15:46:41) | `pmset-sleep-wake.txt` |
| 15:46:41 | 완전 슬립(501초) | 같은 파일 |
| 15:55:02 | **Wake** (덮개/UserActivity) | 같은 파일 |
| ~16:03 | Redis Sentinel `+switch-master` redis-1 → redis-2 (VM 시계로 06:52:00Z; 시계 지연 685초 보정 시 **약 16:03**, 추정) | `redis-switch-master.txt` |
| 16:04:02 | 노드 9/9 호스트에서 ping 복구 (dev-w1·prod-w1 은 그 전까지 NotReady → 파드 축출) | 메인 세션 관측 |
| ~16:05 | VM 시계 지연 685초 확인, `chronyc burst`+`makestep` 으로 9대 교정 | `clock-skew-and-makestep.txt` |
| 16:07:15 | CNPG: pg-main-2(옛 primary)가 비정상 → `FailingOver` → **pg-main-1 승격, 타임라인 3**(전환점 `0/27000000`) | 이벤트, pg-main-1 로그 |
| 16:10 | prod 비정상 파드 0 | 메인 세션 |
| 16:15 | dev 비정상 파드 0 (HPA 축소 후 자동 해소) | 메인 세션 |
| 16:16 | `verify.sh dev` PASS, `smoke.sh dev` 38 PASS. **prod: verify FAIL(복제 1/2), smoke 34/38** | `*-after-wake.log` |
| 16:20:00 | prod PG 행 수 기록 → `pg-main-3` 파드+PVC 삭제(재클론) | `pg-rowcounts-before.txt` |
| 16:24 | `pg-main-2`·`pg-main-3` 모두 `streaming/quorum`, replay LSN 동일 `0/2C005090` | `pg-recovery-after.txt` |
| ~16:21 | 카탈로그 파드 2개(옛 파드) 삭제 → 새 파드가 새 Redis master 에 연결 | 아래 TS-051 |
| ~16:26 | Vault unseal, `demo.sh` PASS | `vault-unseal.txt`, `vault-demo-full.txt` |
| 16:27 | `verify.sh prod` PASS | `verify-prod-final.log` |
| 16:28 | `smoke.sh prod` 38 PASS, `netpol-verify.sh prod` 18/18 | `smoke-prod-final2.log`, `netpol-prod-final.log` |
| 16:29 | 전수 점검 완료(platform/dev/prod 비정상 파드 0, ArgoCD Synced/Healthy, CNPG dev·prod healthy) | `final-sweep.txt` |

복구 시간: wake → 노드 9/9 약 9분(16:04:02) · wake → prod 파드 정상 약 15분(16:10) · wake → dev 정상 약 20분(16:15) · wake → 완전 정상화 약 34분(16:29).

### 피해 목록

| 구분 | 내용 |
|---|---|
| 자동 복구됨 | 노드 Ready 복귀, 파드 축출·재스케줄, CNPG primary 페일오버(pg-main-2→pg-main-1), Redis Sentinel 페일오버(redis-1→redis-2), dev HPA 축소 후 Kafka·Alloy 정상화, Tempo 재기동 |
| 수동 조치 필요 | VM 시계 step(TS-048), `pg-main-3` 재클론(TS-047), Vault unseal(TS-050), 카탈로그 파드 2개 재시작(TS-051) |
| 데이터 영향 | **PG: 유실 없음** — 분기 구간 WAL 에 사용자 데이터 레코드 0건(`SWITCH`·체크포인트뿐), 복구 전후 `orders`=28·`journal_entry`=28 동일, 슬립 구간(06:40~07:10Z) 신규 주문 0, 최신 `created_at` 07:21:39Z(smoke). **Redis: 유실 없음 확인** — 슬립 전 생성된 예약 26건 포함 PG `reservation` 30행과 Redis `resv:*` 30키가 정확히 일치(대칭차 0). 재고는 smoke 가 100 으로 재적재하므로 슬립 전 재고 수치와의 직접 비교는 불가(확인 불가 항목) |

### 원인
호스트 슬립 = 모든 VM 의 vCPU·시계 정지. 깨어나면 (1) VM 시계가 실제보다 뒤처지고(685초), (2) 쿠블릿/하트비트가 한꺼번에 타임아웃해 노드가 NotReady 로 판정되고, (3) 데이터 계층이 각자 리더 판정을 다시 한다. 호스트가 덮개 닫힘 슬립에서 막을 수 있는 수단은 `sudo pmset -a disablesleep 1`(사용자 결정 필요) 뿐이다.

### 해결 / 재발 방지
- `infra/cluster/scripts/host-awake.sh`(caffeinate + 덮개 슬립 한계 안내), `fix-clock.sh`(시계 교정), `status.sh`(호스트-VM 시계 차이 표시, 2초 초과 경고), Ansible `common` 롤 `makestep 1.0 -1`.
- `HOWTOUSE.md` §2·§8 에 깨어난 뒤 절차 추가. 런북: [`sre/runbooks/2026-12-04-host-sleep.md`](../../sre/runbooks/2026-12-04-host-sleep.md).
- 관찰된 앱 결함: [`docs/known-limitations.md`](../known-limitations.md) 끝 "호스트 슬립 사고에서 관찰".

### 증빙
[`docs/evidence/phase4/host-sleep/`](../evidence/phase4/host-sleep/)

## TS-047 — CNPG 레플리카 pg-main-3 타임라인 분기

**결론**: 오퍼레이터는 "Cluster in healthy state, ready 3/3" 이라 했지만 `pg-main-3` 은 약 13분간 스트리밍하지 못했고(`pg_stat_replication` 에 pg-main-2 만, `verify.sh` FAIL), 동기 쿼럼(`ANY 1`)의 여유가 사실상 0 이었다. 파드+PVC 삭제 후 재클론으로 해결, 유실 없음.
- **증상**: `verify.sh prod` `cnpg.replication.streaming: expected '2' got '1'`. pg-main-3 로그 `Refusing to restore future timeline history file … fileTimeline 4, clusterTimeline 3`, `record with incorrect prev-link 0/2700DF00 at 0/28000028`, `waiting for WAL to become available at 0/28000018` 반복.
- **원인(확인)**: 옛 primary(pg-main-2) 가 타임라인 2 에서 `0/27000000` 이후 `0/28000000` 까지(체크포인트·`RUNNING_XACTS`·`SWITCH`) 레플리카 pg-main-3 에게 보낸 뒤, pg-main-1 이 `0/27000000` 에서 타임라인 3 으로 승격(07:07:16Z, `END_OF_RECOVERY tli 3; prev tli 2`)했다. pg-main-3 의 `pg_controldata`: 체크포인트 TimeLineID 2, `0/27000080`; pg-main-1: TimeLineID 3, `0/290000B8`. pg-main-3 은 승격 지점을 넘은 WAL 을 이미 갖고 있어 타임라인 3 의 `0/28000028` 과 prev-link 가 맞지 않았다. `pg_waldump` 로 분기 구간(`0/27000000~`)을 읽으면 `CHECKPOINT/RUNNING_XACTS/SWITCH` 뿐이고 COMMIT/INSERT/UPDATE 는 0건 → 데이터 없음. 아카이브의 `00000004.history`("미래 타임라인")는 `clusterTimeline 3` 보다 높다고 거부됨 — 그 출처(옛 pg-main-2 파드의 재기동 중 승격 시도로 추정)는 **미확정**.
- **해결**(번호는 그날의 것이다. 복사하지 말고 [운영 안내서 "나"](../guide/04-operator.md)의 절차로 한다): `kubectl delete pvc -n data pg-main-3 pg-main-3-wal; kubectl delete pod -n data pg-main-3` → 오퍼레이터가 `pg-main-3-join` Job 으로 `pg_basebackup` 재클론(약 2~3분). 16:24 `pg-main-2`·`pg-main-3` 모두 `streaming/quorum`, `verify.sh prod` PASS.
- **데이터 확인**: 복구 전후 `orders` 28, `journal_entry` 28, 최신 `created_at` 07:21:39Z(smoke); 복구 직전 대비 `idempotency_keys`·`ledger_posting` 등 동일(`pg-rowcounts-before/after.txt`). 위 분기 구간에 사용자 트랜잭션이 없었으므로 동기 복제로 커밋된 데이터는 새 primary 에 온전.
- **남은 위험**: 오퍼레이터 status 가 이 상태를 감지하지 못한다 → 알림은 `CNPGReplicationLagHigh` 가 16:18 에야 발화(TS-052). `kubectl cnpg` 플러그인이 없어 위 절차를 수동 수행해야 한다.
- **증빙**: `pg-rowcounts-before.txt`, `pg-rowcounts-after.txt`, `pg-recovery-after.txt`, `verify-prod-after-wake.log`, `verify-prod-final.log`

## TS-048 — chrony 가 685초 지연을 step 하지 않음

**결론**: 깨어난 뒤 VM 9대 중 8대의 시계가 685초 느렸는데 chrony 는 스스로 맞추지 않았다. 노드 설정이 Ubuntu 기본 `makestep 1 3`(`/etc/chrony/chrony.conf:57`) — **chronyd 기동 후 처음 3번의 갱신에서만** 1초 초과 오차를 step 한다. 그 뒤에는 slew(점진 보정)만 하므로 685초 지연은 수 시간이 걸린다(chrony 문서: "negative limit disables the limit").
- **해결**: 즉시 — `fix-clock.sh`(`chronyc burst 4/4` + `chronyc makestep`; 이번 실행 `fix-clock-run.txt`). 영구 — Ansible `common` 롤에 `lineinfile makestep 1.0 -1` + 변경 시 chrony 재시작(태그 `chrony`). **`03-k8s-bootstrap.sh` 재실행 없이** `ansible-playbook -i inventory/hosts.ini site.yml --tags chrony` 로 9대 적용(`ansible-chrony-tag.txt`: 9대 `failed=0`, 각 `changed=2`).
- **타당성**: 시계를 언제든 step 하면 시계가 뒤로 가는 순간이 생길 수 있어 일반 서버엔 권고되지 않지만, 호스트 슬립이 반복되는 랩 VM 에서는 지연을 방치하는 비용(인증서·토큰·Raft·알림 시각 어긋남)이 더 크다. 운영 환경에는 그대로 옮기지 않는다.
- **시계 지연의 부수 영향**: Prometheus/Sentinel 등의 타임스탬프가 사고 구간에서 최대 685초 어긋난다 — 이 문서의 VM 시계 기반 시각은 "추정" 으로 표기했다.

## TS-049 — dev 복구 중 CPU requests 포화 → Kafka Pending → Alloy CrashLoop

**결론**: (메인 세션 관측) 복구 중 HPA 가 dev 서비스 4개를 2 replica 로 늘려 dev-w1 CPU requests 가 95% 가 되자 Kafka 파드가 `Insufficient cpu` 로 Pending, Alloy(metrics) 가 Kafka exporter 초기화 실패로 CrashLoop 했고, HPA 가 줄어든 뒤(16:15) 자동 해소됐다. 이미 알려진 G3(dev CPU requests 82%)의 실제 발현이다. **미수정**: 구조적 위험(워커 1대, Alloy 가 Kafka 의존) 그대로 — 제안: 데이터 계층 파드에 `PriorityClass` 부여, dev HPA `maxReplicas` 제한, Alloy 의 Kafka exporter 를 별도 설정으로 분리. 본 건은 내가 직접 재현·측정하지 않았다.

## TS-050 — Vault 가 슬립 후 봉인/무응답

**결론**: platform `vault-0` 이 `0/1 Running`, `https://192.168.67.28:30820/v1/sys/health` 무응답 → `secops/vault/scripts/init-unseal.sh` 로 unseal(`vault status: sealed=false`, 파드 1/1). 이후 `demo.sh` — **첫 실행은 `RESULT FAIL`(원인 줄을 캡처하지 못함, `vault-demo.txt` 는 tail 15줄), 두 번째 실행 `RESULT PASS`**(`vault-demo-full.txt`). 첫 실패 원인은 **미확정**(unseal 직후 PG 동적 롤 생성 타이밍으로 추정). 호스트에서 `curl` health 는 unseal 후에도 코드 000(응답 없음)이었다 — NodePort 접점 별도 확인 필요(미조사). 재봉인 자동 복구 없음(KMS auto-unseal 없는 랩 구성, known 한계).

## TS-051 — Redis 페일오버 후 카탈로그 일부 파드가 새 master 를 못 따라감

**결론**: Sentinel `+switch-master`(redis-1 → redis-2) 후에도 오래된 카탈로그 파드 2개(`6d8sc`, `skh68`)는 Redis 연결이 없고 요청마다 `catalog_cache_total{result="redis_error"}`·`fallback` 이 증가했다(DB 로 우회해 200 은 유지). 그 결과 `smoke.sh prod` 의 `catalog.cache.key-populated-after-miss`·`miss/hit-counter-delta` 3건이 FAIL(스모크의 `redis_master_pod` 는 Sentinel 에서 master 를 찾으므로 스크립트 결함이 아니다). 재시작 이후 생성된 파드 `9t972` 는 redis-2 에 연결돼 있었다(`client list`). **자동 복구 안 됨**으로 기록하고, 두 파드 삭제(롤링)로 정상화 → `smoke.sh prod` 38 PASS. `inventory.stock.after-order` FAIL 은 재실행에서 통과해 일시적(복구 직후 재고 서비스 준비 전 호출로 추정, 미확정).
- **Redis 데이터 영향(known-limitations L2 와 직접 관련)**: 이번 승격은 Sentinel 로그상 사고 구간에 1회(`+switch-master` 06:52:00Z, VM 시계; 그 전 02:46:35Z 의 redis-0→redis-1 은 별개). 슬립 전 마지막 주문 06:28:35Z 이후 슬립 전까지 약 11분간 쓰기 없음 → 비동기 복제 유실 창(마지막 약 1초) 안에 쓰기가 없었다고 판단. 근거: PG `reservation` 30행 = Redis `resv:*` 30키(대칭차 0, 슬립 전 26건 포함), 현재 재고 98 + sold 2 = 100. `sre/scripts/verify-invariants.sh prod --initial 100` 은 `oversell=0 duplicate_charge_rows=0 ledger_diff=0.00` 이나 `I4a`(PAID 56 vs sold 2)·`redis_conservation_delta=54` 로 FAIL — 이는 smoke 가 인벤토리를 매번 100 으로 재적재하는 반면 orders 는 누적(28건)되기 때문이며(`verify-invariants-prod.txt`), 사고로 인한 손실이 아님을 위 reservation 대조로 확인. `min-replicas-to-write=0`(L3)은 그대로.
- **증빙**: `redis-switch-master.txt`, `redis-vs-pg.txt`, `verify-invariants-prod.txt`, `smoke-prod-rerun1.log`, `smoke-prod-final2.log`

## TS-052 — 알림이 이 사고를 거의 못 잡음

**결론**: Prometheus `ALERTS{alertstate="firing"}`(15:30~16:26, `alerts-fired.txt`) 기준, 이 사고 중 발화: `ScrapeTargetDown`(monitoring, VM 시계 15:49~15:56), `CollectorSilent`(critical, ticketing-actuator, 16:03~16:06), `PodRestarting`(ticketing ×4, 16:11~16:24), `OutboxPublishFailures`(16:09~16:15), `CNPGReplicationLagHigh`(pg-main-3, 16:18~16:19), `SLOCatalogLatencyBurnRateFast`(critical, 16:24~16:26 — 캐시 단절 우회와 시기 일치, 인과는 미확정). `ObsStack*` 은 15:33~15:45 에 Tempo OOM(TS-045) 때문에 발화했을 뿐 슬립과 무관하다. `KafkaDLQNotEmpty`·`Watchdog` 은 사고 이전부터.
- **못 잡은 것**: 노드 NotReady/도달 불가(규칙 없음), VM 시계 지연, PG 레플리카 스트리밍 중단(약 13분 중 1.5분만, lag 기반), Vault 봉인, Redis 페일오버, Prometheus 자신의 정지 구간(15:59:51~16:03:51 데이터 공백). 시계 지연이 시각 정확도를 해쳐 사고 구간 알림 시각은 최대 685초 어긋날 수 있다.
- **이후**: 아래 제안을 `observability/rules/incident-gap-alerts.yaml` 로 추가했다. 실제 잠자기 사고로 울리는지는 다시 확인하지 않았다.
- **당시 제안**: `KubeNodeNotReady`, `node_timex_offset_seconds` 절대값 > 1, `cnpg_pg_replication_streaming` 0, Vault `vault_core_unsealed==0`, Sentinel `+switch-master` 카운터 규칙.

## TS-053 — 부하에서 INVENTORY_CONFIRM_FAILED 가 자연 발생 (한계 5)

**결론**: 02 계열 모든 실행에서 결제 성공 뒤 재고 확정 호출이 실패해(`failure_reason=INVENTORY_CONFIRM_FAILED`) 환불되는 주문이 4~15건 생겼고, 그 수만큼 확정된 예약이 `PAID` 가 아닌 채 남았다(`verify-invariants` I4d). 한계 5 의 "응답 유실" 경로가 부하에서 실제로 재현된 것이다.
- **증상**: 05 7건, 02(500VU) 15건, E4a 14건, E4b 4건, E4c 5건, E4d 12건. 주문 DB: `PAYMENT_FAILED|INVENTORY_CONFIRM_FAILED|7`(05). I3 보존식이 정확히 그 수만큼 음(−7/−15/−14)이 된다.
- **원인(확인 범위)**: `OrderService.execute` 가 확정 `UnavailableException` 을 환불 경로로 처리하고 보상(`release.lua`)은 확정된 예약을 못 되돌림. 확정 호출이 왜 실패했는지(타임아웃인지 응답 유실인지)는 로그가 남아 있지 않아 미확인.
- **해결**: 미적용(`services/` 수정 금지). **증빙**: `sre/reports/02-flash-sale/verify.txt`, `sre/reports/05-gateway-burst/verify.txt`, `sre/reports/e4-redis-kill/*/verify.txt`.

## TS-054 — Redis 페일오버 중 초과판매 214건 (한계 2)

**결론**: 재고 600 / 60 VU x25 / 부하 시작 +12s 에 master 에 `pod-failure 45s` 주입 → Sentinel 승격 T0+2.79s, 이후 PAID 814, DB sold 826. 재고 3,000(수요 900) 실행에서도 승격 후 Redis 재고 키가 +204 크다.
- **원인(확인 범위)**: 관찰된 것은 "승격 직후 재고가 기대보다 크다"까지. 비동기 복제 지연이라는 가설은 레플리카 offset 을 캡처하지 않아 미확정.
- **원장 영향**: 중복결제 0, 장부차 0.00 — 초과판매 주문도 장부와 일치.
- **해결**: 미적용. **증빙**: `sre/reports/e4-redis-kill/d-podfailure-600-oversell/`, `sre/runbooks/redis-failover-oversell.md`.

## TS-055 — 게이트웨이 bulkhead 가 503 의 원인 (G1 확증)

**결론**: 파드별 도착이 25 를 넘으면 정확히 25 건만 통과, 나머지는 ≤0.24s 에 503. 거절이 서킷브레이커 `failed` 로 집계되어 150 수준에서 OPEN(`not_permitted` 32). 02 에서 503(gw) 4,128/5,737.
- **증빙**: `sre/reports/05-gateway-burst/`, `sre/runbooks/gateway-bulkhead-503.md`.
- **상태**: 해결 — TS-058 로 수정, 재측정 결과는 [`docs/performance/bottleneck-analysis.md` §4](../performance/bottleneck-analysis.md), 원본 `sre/reports/after-gateway-fix/`.

## TS-056 — `verify.sh prod` Kafka 라운드트립 실패

**결론**: 부하 시험 뒤 `order.paid` 가 5,479건으로 커지자 `--from-beginning --timeout-ms 20000` 소비자가 20s 안에 마커에 닿지 못해(1,418건 처리 후 TimeoutException) `kafka.roundtrip.order.paid` FAIL. 같은 실행의 ISR·lag 검사는 PASS 라 Kafka 장애가 아니라 검증 방식의 한계. 당시에는 수정하지 않았고, 이후 `verify.sh` 가 전용 확인 메시지를 정해진 위치에서 읽도록 바꿔 해결했다. 증빙: `sre/reports/verify-final.txt`, `sre/reports/e3-cnpg-kill/20261204T164509-mttr-cnpg-kill/verify-data-ha.txt`.

## TS-057 — Redis master 파드 kill 은 승격 없이 7초 만에 복귀

**결론**: PodChaos pod-kill 로 master 를 삭제하면 StatefulSet 이 7초(07:52:28Z→07:52:35Z) 안에 되살려 Sentinel 승격이 일어나지 않았고, `measure-mttr.sh` 는 `recovery_condition_met=no` 로 180s 를 기다렸다. 승격을 보려고 `pod-failure 45s` 로 바꿔 실행(b/d). 스크립트 결함이 아니라 승격 조건(P13) 때문. 증빙: `sre/reports/e4-redis-kill/a-podkill-load/chaos-redis-kill/`.

## TS-058 — 25 는 반응형 CircuitBreaker 가 숨겨 넣은 bulkhead 였다

**결론**: `spring-cloud-circuitbreaker-resilience4j` 3.3.3 의 반응형 구현은 `enableSemaphoreDefaultBulkhead=false` 를 **무시**하고 모든 라우트에 `BulkheadConfig` 기본값(동시 25, 대기 0)을 끼운다. 이 bulkhead 가 서킷브레이커 연산자 안쪽에 있어 `BulkheadFullException` 이 실패로 집계됐다. 끌 수 없으므로 `Customizer<ReactiveResilience4jBulkheadProvider>` 로 한도를 100(주문 Tomcat 200 × 3 파드 ÷ 게이트웨이 최대 6 파드)으로 올리고, 서킷브레이커에 `ignoreExceptions(BulkheadFullException)` 을 걸었다. 새 의존성 `resilience4j-bulkhead` 는 컴파일 시점에 필요했다(런타임에는 이미 있었음). 검증: 단위 5건, 재측정 시 서킷 `failed` 0 · `not_permitted` 0. 증빙: [`bottleneck-analysis` §4.1~4.3](../performance/bottleneck-analysis.md), `sre/reports/after-gateway-fix/`.

## TS-059 — 05 에서 수준 100·150 이 전부 403

**결론**: `REPEAT=2` 로 10~150 을 한 번에 돌리자 7분이 걸려, `setup()` 이 미리 받아 둔 입장 토큰(TTL 5분, `QUEUE_TOKEN_TTL`)이 만료돼 뒤쪽 수준이 `AdmissionTokenFilter` 에서 403 이 됐다. 서버 결함이 아니라 시험 도구의 가정 문제. 100·150 만 `BURST_LEVELS=100,150 REPEAT=2` 로 재실행했다(`after-gateway-fix/05/run-b-levels-100-150/`). 스크립트는 수정하지 않았다.

## TS-060 — 게이트웨이를 고치자 선착순 성공이 줄었다

**결론**: 02 에서 201 985 → 405, 구간 TPS 12.15 → 5.59. 게이트웨이 503 은 4,128 → 526 으로 줄었지만 요청이 더 멀리 가서 `inventory-lock-service` 의 confirm 이 Hikari 풀(20, 대기 3s) 고갈로 500 을 1,203건 냈고(`hikaricp_connections_timeout_total` +1,258, 대기 최대 74), 주문 서비스의 inventory 서킷이 열려 503 9,263 건. 환불된 주문의 재고 확정 잔존(한계 5)도 15 → 486 으로 커졌다. 초과판매·중복결제·원장 차이는 0. 풀이 막힌 직접 원인(행 잠금 경합 추정)은 재고 서비스 ERROR 로그가 `trace_id has already been written` 로 묻혀 **확인하지 못했다**. 당시에는 수정하지 않았고, 이후 TS-110·136 에서 다뤘다. 증빙: [`bottleneck-analysis` §4.5](../performance/bottleneck-analysis.md).
- **추가 관찰**: 02 직후 HPA 가 주문 서비스를 7 개까지 늘리자 4번째 이후 파드가 `FATAL: too many connections for role` 로 기동에 실패(CrashLoopBackOff), 부하가 끝나 HPA 가 줄일 때까지 `smoke.sh prod` 의 `deploy.ready` 가 FAIL. 스케일아웃만으로는 DB 풀 문제를 풀 수 없다. 수정하지 않았다.

## TS-061 — 로그 한 줄이 통째로 사라진다: `The name 'trace_id' has already been written`

**결론**: JSON 로그 설정이 Micrometer 의 MDC 키 `traceId` 를 `trace_id` 로 **이름 변경**해 두었는데, OTel 자바에이전트도 같은 이름의 MDC 키 `trace_id` 를 넣는다. 둘이 한 이벤트에 함께 있으면 Spring Boot 의 JSON 작성기가 `IllegalStateException` 을 던지고 logback 은 **그 로그 한 줄 전체를 버린다**. 재고 서비스의 ERROR 로그가 이것 때문에 비어 TS-060 의 원인을 로그로 확인하지 못했다.
- **재현(로컬, 실제 설정)**: MDC 에 `traceId`+`trace_id` 를 동시에 넣고 `log.info` → 로그 대신 `ERROR in ch.qos.logback.core.ConsoleAppender[CONSOLE] - Appender [CONSOLE] failed to append ... The name 'trace_id' has already been written`. 한쪽 키만 있으면 정상 출력.
- **해결**: `platform-common.yml` 에서 4개 MDC 키(`traceId`,`spanId`,`trace_id`,`span_id`)를 일반 MDC 출력에서 제외하고, `TraceIdMembersCustomizer` 가 `trace_id`/`span_id` 를 **한 번만**(에이전트 값 우선) 쓴다. 처음엔 같은 이름으로 추가했더니 `exclude` 가 추가한 멤버도 지워서(로그에서 trace_id 소실), 내부 이름 `tid`/`sid` 로 추가 후 `rename` 으로 최종 이름을 주는 방식으로 바꿨다.
- **검증**: `StructuredLogTraceIdTest`(실제 `platform-common.yml` 로 SpringApplication 기동, 5가지 MDC 조합 — 한쪽만/둘 다/예외 스택/없음 — 모두 한 줄씩 출력, `has already been written` 없음, 에이전트 값 우선).
- **미확인**: 클러스터의 두 키가 왜 동시에 들어오는지(`MANAGEMENT_TRACING_ENABLED=false` 인데도)는 확인하지 못했다. 이 수정은 원인과 무관하게 중복 자체를 없앤다. 파일: `services/common/src/main/resources/platform-common.yml`, `services/common/.../logging/TraceIdMembersCustomizer.java`.

## TS-062 — Redis 페일오버 초과판매에 대한 최종 방어선과 복구 절차 (TS-054 / 한계 2)

> **후속**: 클러스터 재시험을 마쳤다. 600석에 PAID 600, 초과판매 0([TS-101](#ts-101--e4d-redis-페일오버-중-초과판매환불-좌석-잔존--0-으로-수정-그러나-i3redis-보존식-잔차는-재발확대)). 아래 "미측정" 문구는 수정 당시의 기록이다.

**결론**: 초과판매를 "Redis 가 틀리지 않는다"에 맡기지 않고, **PostgreSQL 의 총 좌석 수를 권위값**으로 두어 확정 시점에 `sold + qty <= total` 로 막는다. 초과분은 확정이 `409 CAPACITY_EXCEEDED` 로 실패하고 주문 서비스의 기존 환불·보상 경로(TS-063)로 간다. Redis 카운터는 `total − sold − 살아있는 예약` 으로 재구성한다. 클러스터 재측정(`sre/chaos/04`)은 아직이다 — 아래는 로컬 결과.
- **변경**: `V2__capacity_guard_and_cancel.sql`(`CHECK (sold_quantity <= total_quantity) NOT VALID` — 기존 행은 소급 검사 안 함), 확정을 조건부 UPDATE(`WHERE sold_quantity + ? <= total_quantity`)로, 재고 적재(`POST /internal/inventory/stock`)는 PG 총 좌석+Redis 를 함께 기록, `POST /internal/inventory/stock/{event}/{sku}/rebuild?force=`(기본 `false`=clamp: 부풀려진 카운터만 **내리고** 절대 올리지 않음, `true`=정확히 설정, Lua `rebuild.lua` 가 ZSET 의 살아있는 예약 합을 원자적으로 계산), 선택 스케줄러 `StockWatchdog`(`inventory.watchdog.enabled`, 기본 꺼짐; clamp 만), 거절 시 카운터를 되돌리지 않고(좌석은 실제로 매진) clamp.
- **검증(로컬 Testcontainers, Redis+PG)**: 총 10석·Redis 를 30 으로 부풀린 뒤 30 스레드가 예약+확정 → **확정 정확히 10, 거절 20, DB sold 10, CONFIRMED 행 10, 거절된 보류는 PG 행 없음, 카운터 0**. 직접 SQL 로 `sold > total` 갱신은 제약 위반. PG 에 행이 없는 재고(Redis 만 적재)는 확정 거절. rebuild: 총 20·확정 3·보류 2 → 15, clamp 는 올리지 않고 force 는 정확히 설정.
- **한계(솔직히)**: ① Redis 가 *낮아지는* 방향(복원 증가분 유실)은 clamp 가 못 고친다 — force 가 필요하고 트래픽이 조용할 때 해야 한다(PG 읽기와 Lua 사이 확정이 끼면 카운터가 한 번 더 깎여 **낮게**만 틀린다). ② 초과 예약을 받은 고객은 결제까지 갔다가 환불된다(경험 악화) — 초과판매는 막지만 "예약 단계 거절"은 아니다. ③ 이미 `sold > total` 인 옛 행(실험 잔재)은 NOT VALID 라 통과하지만 그 행을 갱신하면 제약에 걸린다: 이벤트 재적재(`/stock`)로 해소. ④ 클러스터에서 실제 페일오버로 0건이 되는지는 **미측정**.

## TS-063 — 확정이 불확실하게 끝난 뒤 환불되면 좌석이 팔린 채 남는다 (TS-053 / 한계 5)

**결론**: 두 겹으로 막았다. ① 주문 서비스가 확정 호출이 `UnavailableException`(타임아웃·5xx·서킷 열림)으로 끝나면 **환불 전에 예약 상태를 조회**해 `CONFIRMED` 면 주문을 `PAID` 로 유지한다(환불 안 함). ② 환불이 일어났다면 `payment.failed` 보상이 이제 **이미 확정된 예약도 취소**한다(PG `CONFIRMED→CANCELLED`, `sold` 감소, Redis 재고 복원, 멱등).
- **원인 재확인**: `release.lua` 는 `ZREM` 이 성공할 때만 되돌리는데 확정된 예약은 이미 ZSET 에서 빠져 있어 보상이 아무것도 안 했다.
- **변경**: `cancel.lua`, `ReservationService.compensate()`(=release + 확정 취소; 명시적 `release()`/`DELETE` 는 **확정 판매를 절대 되돌리지 않는 기존 의미를 유지**), `GET /internal/inventory/reservations/{id}`, `InventoryClient.statusOrNull`, 결제 상태 `REFUNDED`(환불한 경우; 카드 거절은 `FAILED` 유지), 실패 사유 `INVENTORY_CAPACITY_EXCEEDED` 분리. PG 는 확정 전에 Redis 가 `CONFIRMED` 로만 바뀌고 PG 기록 전에 죽은 경우도 보상이 PG 행을 `CANCELLED` 로 채워 일치시킨다.
- **검증(로컬)**: 재고 IT — 확정 후 동시 보상 6회 → 취소 1·NOOP 5, 재고 복원 1회, PG sold 0, 이후 확정 시도 실패 / `payment.failed` 8회 재전달 폭풍 / 명시적 release 는 확정을 되돌리지 않음. 주문 IT(스텁 재고 서버) — 확정 500 이지만 상태 `CONFIRMED` → 201 `PAID`·환불 0·`SUCCEEDED`; 확정 500·상태 `RESERVED` → 402·환불 1·결제 `REFUNDED`; 409 `CAPACITY_EXCEEDED` → 사유 분리·`REFUNDED`.
- **남은 위험**: 확정이 느려 읽기 타임아웃(2s)으로 "불확실"인데 상태 조회 시점엔 아직 `RESERVED` 면 환불되고, 늦게 도착한 확정은 보상(`payment.failed`)이 취소한다 — 최종 일관되지만 그 사이 잠깐 `sold` 가 늘었다 줄 수 있다. 클러스터 재측정 전.

## TS-064 — 재고 확정 경로의 핫 로우 잠금·커넥션 점유와 DB 롤 연결 한도 (TS-060)

**결론(코드 분석, 클러스터 미측정)**: 직전 `confirm` 은 `TransactionTemplate` 안에서 (1) Redis 해시 읽기 (2) 예약 INSERT (3) **`inventory_item` 같은 행 UPSERT**(핫 로우, 행 잠금 획득) (4) Redis Lua 확정을 순서대로 수행했다. 행 잠금과 풀 커넥션을 **Redis 왕복 2회 이상 동안** 쥔 채 같은 이벤트의 모든 확정이 그 한 행에 줄을 섰다 → 풀 20 이 잠금 대기 스레드로 차고 3초 뒤 `Connection is not available`(500). 이것은 이슈 본문의 "행 잠금 경합 추정"과 일치하는 **코드상 근거**이지 실측 확인은 아니다(TS-061 때문에 로그를 못 봤다).
- **변경**: Redis 확정(원자 관문)을 **먼저**, DB 커넥션을 쥐지 않은 채 수행 → 그 뒤 PG 트랜잭션은 문장 2개(예약 INSERT, 핫 로우 조건부 UPDATE)로 **핫 로우 잠금이 마지막 문장~커밋까지만**. 실패 시 Redis 상태가 `CONFIRMED` 로 남아도 재시도가 코드 2(이미 확정)로 PG 단계만 다시 수행(멱등).
- **핫 로우 자체는 남는다**: 같은 이벤트·SKU 의 확정 직렬화는 총량 제한을 정확히 지키는 대가다. 줄이려면 SKU 를 구역/블록으로 쪼개거나(재고 샤딩) 판매량을 예약 행의 집계로 바꿔야 한다 — 이번엔 하지 않았다.
- **풀 크기 × 최대 파드 수 vs DB 롤 연결 한도(보고만; 수정은 infra)**: `infra/data-ha/base/cnpg/cluster.yaml` 의 롤 `connectionLimit: 40`(서비스 롤마다). HPA 최대: 재고 8, 주문 8, (카탈로그 8, 원장 3, 알림 4). 코드 기본 풀: 재고 20(`minimum-idle` 5), 주문 30(5), `DB_POOL_MAX` 환경변수로 덮지 않음(infra/k8s 에 설정 없음). **재고 8×20=160, 주문 8×30=240 ≫ 40.** 최대 파드에서 40 을 넘지 않으려면 파드당 풀 ≤ 5(= 40/8)이고, 기동 시 Flyway 연결·릴레이 1개 여유를 두면 4(8×4=32, 여유 8). 관찰된 "7개째 근처 파드 기동 실패"는 `minimum-idle` 5 × 7 = 35 + Flyway/릴레이로 40 을 넘은 것과 산술적으로 부합한다(미검증 추정). 권장: `DB_POOL_MAX=4`·`DB_POOL_MIN_IDLE=1`(재고·주문), 또는 롤 한도를 `파드수×풀` 이상으로 상향 + `max_connections`(prod 200) 총량 점검, 또는 PgBouncer. 이번 수정으로 확정의 커넥션 점유 시간이 크게 줄어 작은 풀에서도 버틸 가능성이 높지만 **측정하지 않았다**.
- **검증(로컬)**: 기존 100스레드 확정·확정 vs 해제 경합 테스트 통과(단언 완화 없음), 신규 부하 가드는 없음(성능 수치는 클러스터 재측정 필요).

## TS-065 — Outbox 릴레이가 원 요청 trace 를 잃는다 (TS-042)

**결론**: 릴레이 스레드엔 현재 span 이 없어 Kafka 계측이 **새 trace** 를 헤더에 주입했다. 이제 릴레이는 각 outbox 행의 `traceparent` 를 부모로 복원한 PRODUCER span 안에서 `kafka.send` 하므로 계측이 **원래 trace id** 를 헤더에 넣는다(`TraceRestore`). 운영은 OTel 자바에이전트(`MANAGEMENT_TRACING_ENABLED=false`, Micrometer 트레이서 없음)라서 OTel API 경로를 따로 두었고, 트레이싱이 아예 없을 때는 `traceparent` 헤더를 직접 붙인다.
- **검증(로컬, 실 Kafka+PG)**: `OutboxTraceContinuityIT` — 요청 span 에서 outbox 행을 쓰고, span 없는 스레드에서 `relayBatch()` → Kafka 레코드의 `traceparent` trace id 가 **원래 id 와 같음**. 복원을 끄면(대조 실험) `expected c4b0c36c… but was 1948ebad…` 로 실패해 테스트가 실제로 그 결함을 잡음을 확인. `TraceRestoreTest`: 파싱·잘못된 값·OTel API 경로(전역 no-op 환경에서도 trace id 유지).
- **미검증**: 자바에이전트 경로는 에이전트 없이 API 만으로 단위 검증했다(에이전트가 API 호출을 가로채 부모를 반영하는 것은 클러스터에서 Tempo 로 확인해야 함). 소비자 쪽은 에이전트/리스너 관측이 헤더를 읽어 같은 trace 에 합류한다고 가정(TS-042 증빙과 일치하는 설계) — 재측정 필요.

## TS-066 — Spring Boot 4.0.10 / Spring Framework 7.0.11 로 올림 (Gate 2 CRITICAL)

**결론**: Boot 3.5.16 → **4.0.10**(Framework **7.0.11**, Tomcat 11.0.27, Netty 4.2.20, Spring Cloud 2025.1.5). 7개 서비스 `bootJar` 의 의존 jar 를 `trivy rootfs`(로컬 캐시 DB, `--skip-db-update`)로 훑어 **CRITICAL·HIGH 0건**. 이미지 단위 스캔(Gate 2 의 실제 방식)과 DB 최신성은 메인 세션이 확인해야 한다. 단위 45 + 통합 37 통과.
- **고친 것**: Boot 4 모듈화로 패키지·스타터 이동 — `org.springframework.boot.{jdbc,kafka,data.redis}.autoconfigure.*`, `spring-boot-starter-{webmvc,kafka,flyway,restclient}`, 트레이싱 `spring-boot-micrometer-tracing-opentelemetry`, Jackson 2 `ObjectMapper` 를 주입하는 4개 서비스에 `spring-boot-jackson2`(Boot 4 기본은 Jackson 3). Spring 7 에서 `HttpHeaders` 가 `Map` 이 아니라 테스트의 `containsKey` → `containsHeader`. 보안 핀(tomcat/netty/jackson/postgresql)은 제거(BOM 이 더 새 버전을 관리). `RestClient` 응답을 Jackson 2 `JsonNode` 로 받으면 Jackson 3 변환기가 못 읽어(상태 조회가 null → 환불로 오판) 레코드로 바꿨다 — 마이그레이션 중 통합 테스트가 잡은 실제 회귀.
- **추가한 가드 테스트**: `ActuatorAndApiSmokeIT`(실 HTTP 두 포트 — probes·Prometheus 지표·JSON 모양·400), `GatewayBootSmokeIT`(게이트웨이 컨텍스트가 Redis 속도 제한·서킷브레이커를 거쳐 프록시, 지표 노출).
- **미검증(위험)**: 컨테이너 이미지로 실제 기동한 것은 아니다. Jackson 3 로 직렬화되는 REST 응답의 모양(Instant 등)은 재고 서비스 스모크로만 확인. Spring Boot 4 + OTel 자바에이전트 조합, `application-k8s.yml` 의 속성(`management.*`, `spring.cloud.gateway.server.webflux.*`)이 모두 유효한지는 클러스터 배포 스모크에서 확인해야 한다. Redisson 3.52 는 Boot 4 스타터 없이 직접 구성이라 영향 없음(통합 테스트 통과).

## TS-070 — DB 롤 연결 한도와 Hikari 풀 × 최대 파드 정합 (TS-060 인프라 몫)

**결론**: prod 에서 풀(env 미설정, 코드 기본값)과 HPA 최대 파드를 곱하면 롤 한도 `connectionLimit 40` 을 4~6 배 넘었다. 풀을 `DB_POOL_MAX` 등 환경변수로 줄이고(base Deployment env) 롤 한도를 `(maxReplicas+1)×풀` 로 prod overlay 에서 재설정해 **primary 쓰기 합 175 ≤ 가용 ≈189** 로 맞췄다. 부하 재측정(처리량)은 **아직**이다.

적용 전 실측(2026-12-04, prod, `psql` on pg-main-2 / `kubectl get hpa`):

| 항목 | 값 |
|---|---|
| `max_connections` / `superuser_reserved_connections` | 200 / 3 |
| 5개 앱 롤 `rolconnlimit` | 전부 40 |
| 배포 env 의 `*POOL*` | 없음 → 코드 기본: 재고 20(min-idle 5)·주문 30(5)·catalog 쓰기 3/읽기 20·ledger 15/8·audit 10 |
| HPA max (재고·주문·catalog·ledger·audit) | 8·8·8·3·4 |
| 최악 합 | 재고 8×20=160 · 주문 8×30=240 (한도 40 의 4·6 배) |
| 평상시 연결(min 파드) | inventory 15 · order 15 · catalog 3 · ledger 6 · audit 4 |

적용 후:

| 항목 | 값 |
|---|---|
| 풀 env | 재고 7(min-idle 2) · 주문 6(1) · catalog 쓰기 2/읽기 6 · ledger 5/3 · audit 4 |
| `rolconnlimit` (psql) | catalog 54 · inventory 63 · order 54 · ledger 20 · audit 20 |
| 평상시 연결(psql, pg_stat_activity) | inventory 9 · order 6 · catalog 6 · ledger 8 · audit 6 |
| primary 합(최대 파드+surge) | 63+54+18+20+20 = **175** (가용 200−3−≈8 ≈189) |

- **근거와 표**: [`infra/data-ha/README.md` §11](../../infra/data-ha/README.md). 산식은 롤 한도 = (HPA max + maxSurge 1) × 쓰기 풀(읽기 풀은 standby 에서 따로 셈 — 큰 쪽이 한도).
- **변경 파일**: `infra/k8s/base/{inventory-lock,order-payment,catalog-search,settlement-ledger,notification-audit}-*/deployment.yaml`(env 추가), `infra/data-ha/overlays/prod/kustomization.yaml`(롤 한도 JSON6902 패치). CNPG `managed.roles` 는 병합되지 않는 배열이라 인덱스 패치를 썼다. 롤 한도 변경은 재시작 없이 반영됨(`kubectl diff` 로 변경이 `connectionLimit` 5줄뿐임을 확인 후 적용).
- **한계**: 풀 축소가 처리량에 미치는 영향은 **미측정**(TS-064 의 확정 경로 커넥션 점유 단축이 배포돼야 성립). 페일오버로 standby 가 1 대만 남으면 catalog 읽기+쓰기가 한 서버에 몰려 합이 한도에 근접(§11). 근본 해법은 PgBouncer.

## TS-071 — dev-w1 CPU requests 84% 의 80% 미만 조정

**결론**: dev-w1(allocatable 4000m) 의 CPU requests 합이 3385m(84%) 였고 `edge-gateway`·`queue`·`order`·`inventory`·`catalog` 컨테이너 requests 를 250m→150m 으로 낮춰 **2885m(72%)** 로 내렸다(`kubectl describe node dev-w1`). limits 는 그대로. HPA(70% of requests)는 그만큼 일찍 반응하지만 dev 는 max 2 라 영향이 작다. 변경: `infra/k8s/overlays/dev/kustomization.yaml`(prod 렌더에는 150m 0건).

## TS-072 — Kafka 라운드트립 검증 방식 교체 (TS-056) · catalog 카나리 p95 관문

**TS-056 원인과 해결**: 마커를 찾으려 `--from-beginning` 으로 토픽 전체를 읽었기에 시간이 토픽 크기에 비례했다(부하 뒤 5,479건에서 20s 초과). 이제 produce 직전 파티션별 끝 오프셋(`kafka-get-offsets.sh --time -1`)을 저장 → produce → 끝 오프셋이 늘어난 파티션만 그 오프셋부터 소비(후보가 여럿이면 차례로). 읽는 양이 토픽 크기와 무관하다. 파일: `infra/data-ha/scripts/verify.sh`. 검증: prod 에서 PASS ("partition 7 from offset 530", 전체 13초). **미검증**: 과거 실패를 재현하는 대조 실험은 하지 않았다(현재 토픽이 작음) — 설계상 시간이 토픽 크기에 의존하지 않는다는 점에 근거.

**관찰**: 위 env 변경을 prod 에 Sync 하자 catalog 는 Rollout 이라 카나리가 시작됐고 분석(`canary-http-probe`)이 1회 `p95_seconds=1.253 > 1` 로 FAIL → 자동 중단(Degraded). TS-041 과 같은 패턴(신규 파드 콜드 JIT). `kubectl argo rollouts retry` 후 `catalog-search-service-85788bd47b-25.1` Successful, 앱 Healthy. 기준은 완화하지 않았다.

## TS-073 — E2 카나리 자동 롤백 지연: 감지 속도를 올리되 임계값은 그대로

**결론**: 롤백 96.6s(300ms)·110.0s(450ms) 중 **절반 이상은 분석이 아니라 카나리 파드 기동**(주입을 Running 직후에 해 Ready 까지 +51s)이었고, 분석 쪽은 "측정 1회가 길고(실패 시 30~37s) 간격이 10s" 인 구조였다. 임계값(p95 ≤ 1.0s, 비-200 ≤ 10%, `failureLimit: 0`, 표본 8)은 **그대로** 두고 측정 1회 소요와 간격만 줄였다. 클러스터 재측정은 아직 없다 — 아래 예상치는 **계산**이다.

**실측 타임라인 (run3, 300ms, T0 = 주입, `state-rollout.tsv` · `analysisruns.yaml`)**

```mermaid
gantt
  dateFormat  X
  axisFormat  %ss
  title 변경 전 run3 (주입 기준 초)
  section Rollout
  카나리 트리거~주입 (T0 -2.0)       :done, 0, 2
  파드 기동~Ready (Paused 도달)       :active, 2, 53
  section 분석 (AnalysisRun 17:05:30~17:06:00)
  첫 측정 job 1회 (30s, 8회 순차)     :crit, 53, 83
  section 롤백
  abort 판정 -> Degraded (+81.1)      :82, 83
  카나리 파드 종료·scale down (15.5s) :83, 98
```

| 구간 | 실측 | 비고 |
|---|---|---|
| 트리거 → 주입 | 2.0s | 스크립트가 파드 Running 즉시 주입(TS-105) |
| 주입 → 카나리 Ready(Paused) | 51.2s | JVM 기동 + readiness 주기 10s. 분석은 이 뒤에 시작(`startingStep: 1`) |
| 첫 측정 시작 → 실패 판정 | 29.7s (17:05:30→17:06:00) | 아래 분해 |
| abort → 롤백 완료 | 16.7s | Degraded 1.2s + 카나리 파드 종료 15.5s (`terminationGracePeriodSeconds: 45`) |

측정 1회(실패 시 30~37s, 정상 시 약 9s — 정상 5회 측정이 16:16:43→52 로 9s, 주기 19s = 9+10) 분해:
- curl 3s 타임아웃 × 실패 2~3회 = 6~9s, 요청 사이 `sleep 0.5` × 7 ≈ 3.5s, job 기동·정리 약 5s(정상 측정의 9s 에서 4s 순차 호출 제외) → 계산상 15~18s. **관측 29.7~37s 와 약 12~19s 차이는 자료로 설명되지 않는다**(job 파드 타임스탬프가 남지 않음). 그래서 프로브가 `elapsed_s` 를 출력하도록 했다 — 재측정 때 스크립트 시간과 Argo 측정 시간의 차이로 오버헤드를 분리한다.
- 지연이 300ms 인데 curl 이 3s 에 걸린 이유(netem `direction: to` 가 파드 전체 egress 에 걸려 소켓 큐가 쌓이는 것으로 추정)도 **추정**이다.

**변경 (`infra/k8s/components/rollouts-canary/`)**

| 항목 | 전 | 후 | 근거 |
|---|---|---|---|
| p95 / 오류율 / `failureLimit` / 표본 수 | 1.0s / 10% / 0 / 8 | **동일** | 요구사항: 완화 금지. N=8 에서 p95 = 최댓값이라 판정 강도 동일 |
| 요청 방식 | 순차, 0.5s 간격 | 8개 **동시** | 측정 시간 (N-1)×0.5s + 타임아웃×실패 수 → 최대 타임아웃 1회 |
| curl `-m` | 3s | 2s | p95 기준 1.0s 의 2배: 1~2s 지연은 p95 가, 2s 초과는 오류율이 잡음 → 더 엄격하면 엄격했지 약해지지 않음 |
| `interval` | 10s | 5s | 측정 사이 대기 절반 |
| `progressDeadlineSeconds` | 300 | 180 | startupProbe 예산(5s×36=180s)과 일치. 정상 Ready 는 약 50s 라 정상 배포는 영향 없음 |
| `startingStep` | 1 | 1(유지) | 0 으로 내리면 Ready 파드가 없는 카나리 Service 를 측정해 **모든 배포가 오탐 abort** |
| provider | job | job(유지) | 아래 검토 |

**provider 검토**: `web` 은 HTTP 1회와 JSON 값만 평가해 지연 분포(p95)를 못 얻고 컨트롤러가 직접 호출한다. `prometheus` 는 스크레이프(15~30s)+rate 창 때문에 job 보다 느리고 카나리가 트래픽 라우팅 없이 파드 수 비율(1/4)만 받아 표본이 적다. job 이 이 구조에서 가장 빠르고 판정 근거가 직접적이다.

**예상 감지 시간** (주입을 `canary-ready` 로 한 뒤 기준; 측정 1회 = job 기동 약 5s + 최대 2s):

```mermaid
gantt
  dateFormat  X
  axisFormat  %ss
  title 변경 후 예상 (주입 기준, 최악)
  section 분석
  진행 중이던 정상 측정 완료 (<=7)   :0, 7
  interval                            :7, 12
  실패 측정 (5+2)                     :crit, 12, 19
  section 롤백
  abort -> 카나리 종료 (16.7 실측)    :19, 36
```

- 최악 약 19s 감지 + 16.7s 롤백 ≈ **36s**, 평균 약 13s + 16.7 ≈ 30s (< 60s). 변경 전 같은 가정의 최악은 9+10+30=49s 감지 + 16.7 ≈ 66s 였다. 롤백 구간 16.7s 는 파드 종료 시간이라 손대지 않았다.
- **검증**: `kubectl kustomize infra/k8s/overlays/{dev,prod}` 성공, prod 에 interval 5s·progressDeadline 180 반영. 프로브 스크립트를 호스트에서 로컬 HTTP 서버 지연 0/0.3/1.3/2.5s 로 시험 → `OK`/`OK`/`FAIL p95`(1.31s)/`FAIL error rate`(8/8, p95=2.000), 소요 0~2s. `kubectl argo rollouts lint` 는 workloadRef 라벨 불일치(`app.kubernetes.io/name`)로 오류를 내는데 이번 변경과 무관한 렌더 산출물 기준 사항이다.
- **위험**: 동시 8요청이 콜드 JIT 에 더 불리한지는 클러스터에서 미검증(TS-067 워밍업이 있음). 정상 배포 3회 연속 통과를 재측정 항목으로 둔다.
- **TS-105(700ms)**: 파드가 Ready 가 못 되면 분석이 시작되지 않는 구조 자체는 유지된다. `progressDeadlineAbort: true` 는 이미 있었고 deadline 만 180s 로 줄였다. 지연이 그보다 먼저 풀리면(예: 180s 주입) 지연 없는 파드가 Ready 가 되어 통과하는 것이 정상 동작이다.

**재측정 결과 (2026-12-05 05:1x, prod 0.2.5, `sre/reports/e2-canary-delay-v2/`, [README §7.4b](../../sre/reports/README.md))**: 정상 배포 3회 오탐 0(측정 27회 전부 통과, 106s/회). 지연 주입 5회 모두 자동 롤백: abort 8.4s(300ms) · 8.9s(300ms, Ready+8s) · 14.3s(300ms, Ready+3s) · 8.7s(450ms) · 10.1s(700ms). 설계 예상(최악 36s)보다 짧았다(주기 11s). 파드 안 소요 `elapsed_s` 0~2s 인데 Argo 측정은 4~9s — 오버헤드 약 4~7s 가 측정 시간의 대부분. 이전 30~37s 잔차 중 ~7~10s 는 이전 프로브에 `elapsed_s` 가 없어 규명 불가. 한계: 주입이 Ready 후(TS-105 우회), 450·700ms n=1.

## TS-080 — Tempo 재기동 후 안정성(TS-045 후속)

**결론**: limit 2Gi 에서 15분(14:37~14:53 UTC, 30초 간격 32 샘플) **최대 580Mi, 재시작 횟수 불변**(OOM 없음). `kubectl delete pod tempo-0` 후 **32초(14:55:29 → 14:56:11) 만에 Ready**, 삭제 전 trace(`9b12445c…`, 응답 42,708 B)는 삭제 후에도 동일 크기로 조회됨(PVC 보존). 삭제 중 수집기가 `Exporting failed. Will retry` 로 재시도해, 삭제 직후 보낸 주문의 trace 가 **약 40초 뒤** 조회됨(첫 조회 시점엔 0 B → 14:56:56 에 61,676 B → 이후 42,705 B).

- **메모리 추이**(`docs/evidence/phase4/tempo/tempo-memory-15min.csv`): 271Mi(14:39) → 286 → 278 → 290 → 184(14:47) → 438(14:49) → **579Mi(14:51)** → 398Mi(14:53). 1Gi 에서 OOM 이던 WAL 완성 피크가 2Gi 안에서 흡수됨(피크 약 29%).
- **관찰**: 재기동 시 `failed to replay block. removing.`(WAL meta json 없음) 경고 — 강제 삭제 순간 쓰고 있던 블록 1개가 버려진다. 삭제 전 15초 이내 trace 는 유실될 수 있다(미실측: 유실 건수).
- **트레이스 크기 변화**(61,676 → 42,705 B)는 같은 trace 를 조기 조회/완성 후 조회한 차이로 추정(원인 미검증).
- **미수행**: 24시간 안정성, 부하 중 재기동.

## TS-081 — 알림 공백 메움 (TS-052 후속)

**결론**: `observability/rules/incident-gap-alerts.yaml`(PrometheusRule `incident-gap-alerts`, 그룹 `incident.gap` 11개)을 로드했고 `promtool` 통과, Prometheus API 에서 11개 모두 `health=ok`. 한 규칙을 **실데이터 기반으로 임계만 낮춰 실제 발화**시켜 AlertManager 도달을 확인했다.

| 규칙 | 잡는 사고 | 사용 지표 / 방식 |
|---|---|---|
| NodeNotReady | 노드 NotReady | `kube_node_status_condition{Ready,true}==0` 2m |
| ClusterClockSkewSuspected / ClusterClockAhead | 호스트-VM 시계 차이(**간접**) | dev/prod 샘플 타임스탬프(VM 시계) 대 Prometheus 시각, 지연 >120s / 미래 >30s |
| CNPGReplicaNotStreaming / CNPGNoPrimary | 복제 스트리밍 중단 | `in_recovery==1 and wal_receiver_up==0` (primary 는 receiver 0 이 정상이라 in_recovery 로 한정), primary 0개 |
| VaultSealedOrNotReady | Vault 봉인 | Vault 메트릭 미수집 → `vault-0` readinessProbe(`vault status`, 봉인 시 exit 2) → `kube_pod_status_ready` |
| RedisMasterChanged / RedisNoMaster | Redis 페일오버 | `redis_instance_info{role="master"}` 가 15분 전에 없던 instance 에 생김 / master 0 |
| RemoteClusterMetricsGap | Alloy remote-write 단절 | 30분 전엔 있던 클러스터의 `up` 이 사라짐 |
| PrometheusCollectionGap | Prometheus 슬립/정지 후 수집 공백 | 최근 10분 안 kubelet 샘플 간격 >5분 (사후 알림) |
| PrometheusRuleEvalMissed | 규칙 평가 누락 | `prometheus_rule_group_iterations_missed_total` |

- **실발화 증거**: 임시 규칙(`ClusterClockSkewSuspectedFIRETEST`, 임계 5s)이 Prometheus `/api/v1/alerts` 에 dev `27.8`·prod `13.2` 로 `firing`, AlertManager `/api/v2/alerts` 에 `active`(startsAt 14:41:53Z) — **시험 규칙은 삭제함**. 정상 지연이 20~35s 임도 함께 확인(그래서 실규칙 임계는 120s).
- **실발화 못 한 규칙**: 나머지 10개는 로드·평가 정상·`inactive`(현재 정상)만 확인했다. Vault 봉인·Redis 페일오버·노드 정지는 서비스 영향이 커서 일부러 일으키지 않았다. **조건식 자체는 실사고 재현으로 검증되지 않음.**
- **한계 1**: 호스트-VM 시계를 직접 재는 지표가 없다(node-exporter 미사용). 위 규칙은 platform VM 대비 상대 차이만 본다 — platform 자신의 시계가 어긋나면 보이지 않는다.
- **한계 2**: AlertManager 수신자가 `null` 이라 사람에게 전달되지 않는다. Prometheus 자신이 죽은 경우는 Watchdog 부재를 외부에서 봐야 한다.
- **한계 3**: `CNPGReplicaNotStreaming` 은 값이 현재 모두 정상이라 false-positive 여부만 확인(`inactive`).
- 사전 존재 지표 점검 중 발견: Vault 는 Prometheus 에 전혀 수집되지 않는다(`up{job=~".*vault.*"}` 0 시리즈) — secops 소유, 미조치.

## TS-082 — 빈 쿼리 5개 · hubble_dns · dev 에이전트

**결론**: `verify-dashboards.py prod` 98 쿼리 중 **빈 결과 5 → 0**, 오류 0. `hubble_dns_queries_total` 이 dev·prod 양쪽에서 나오기 시작. dev 에이전트는 못 넣었다.

- **빈 쿼리 5개 원인**: 오류·503 이 0 인 정상 상태에서 분자가 비어 벡터 나눗셈 결과가 빈 시리즈. 수정: 해당 5개 쿼리에 `or vector(0)`(`observability/grafana/gen_dashboards.py` → 대시보드 재생성·ConfigMap 적용). 빈 결과 = "데이터 없음"이 아니라 "0" 을 보이게 한 것이므로, **메트릭이 사라진 경우와 구분이 안 되는 부작용**이 있다(Scouter/Prometheus 수집 단절은 `RemoteClusterMetricsGap` 이 따로 잡는다).
- **hubble_dns 부재 원인**: cilium 에 `dns:query` 메트릭은 켜져 있었지만, DNS 질의가 L7 프록시를 거치지 않아 Hubble 이 파싱하지 않았다(L7 DNS 규칙 없음). 수정: `observability/policies/32-ticketing-dns-visibility.yaml`(kube-dns :53 에 `rules.dns: matchPattern "*"`; 허용 범위는 늘리지 않음)을 dev·prod `ticketing` 에 적용. 결과: dev 합계 180, prod inventory-lock-service 0.29 q/s 등. 적용 직후 `smoke.sh dev` PASS. **prod 스모크는 FAIL 이었으나 원인은 이 정책이 아니다** — 그 시점 다른 작업으로 catalog Rollout 이 새 리비전 시도 후 카나리 p95(1.25s > 1.0s) 게이트로 중단돼 `deploy.ready` 가 Degraded(TS-041 과 같은 콜드 첫 요청 패턴). 정책 적용 전후 DNS 해석 실패 로그는 확인하지 않았다(미검증).
- **dev 에이전트 부재**: dev-w1 CPU requests 84%(3385m/4000m) 로 OTel+Scouter 에이전트 initContainer/사이드 오버헤드를 더할 여유가 없다. `infra/k8s` 오버레이(비소유)를 바꿔야 하므로 적용하지 않았다. dev 의 span-metrics·trace 기반 대시보드 패널(dev 빈 쿼리 14개)은 이 때문에 빈다. 알려진 한계로 유지.

## TS-083 — Grafana 대시보드 일괄 갱신 후 약 10분 응답 불능

**결론**: `kubectl apply -k observability/grafana`(ConfigMap 5개 동시 갱신) 직후 Grafana 가 약 10분간 `api/health` 000(타임아웃), 파드 `2/3`(readiness 실패)였다가 자연 회복. 원인 후보는 grafana 컨테이너 CPU limit 500m 포화(`top` 으로 501m) — 사이드카가 5개 대시보드를 reload 하는 동안 `failed to save dashboard … context canceled`, `http: Handler timeout` 이 반복됐다. **원인은 CPU 포화로 추정, limit 상향 후 재현 비교는 하지 않았다.**
- **영향**: 이 동안 Grafana 프록시 경유 조회(Tempo/Loki, `trace_pillars.py`·`check-kafka-trace-boundary.sh`)가 모두 실패 — Grafana 에 의존하지 않는 Prometheus/Tempo 직접 조회는 정상.
- **운영 절차**: Grafana 가 방금 재기동된 직후(이 시점도 클러스터 재기동 직후 30분)에는 대시보드를 한 번에 하나씩 적용하거나, `kps-values.yaml` 의 grafana CPU limit 을 올린다(미적용 — helm upgrade 는 다음 설치 시).

---

## Phase 3 후속 — `data` NS 정책 · TS-027 해소 (secops, 2026-12-05)

## TS-090 — `data` NS 에 default-deny 를 얹는 첫 시도가 스모크 실패로 자동 롤백됨 (원인은 정책이 아님)

**결론**: `apply-data.sh prod` 가 `verify.sh prod` PASS 후 `smoke.sh prod` 에서 `deploy.ready: not Ready -> catalog-search-service(rollout 4/3 Paused)` 로 FAIL → 스크립트가 **정책 전체를 자동 삭제**했다. 정책을 뺀 상태의 스모크도 똑같이 **37 PASS / 같은 1 FAIL** 이어서, 원인은 다른 에이전트가 진행 중인 catalog 카나리 롤아웃(분석 `catalog-search-service-85788bd47b-25` p95 실패 → 재시도)이다. 롤아웃이 `Healthy` 가 된 뒤 정책을 다시 적용해 **verify PASS · smoke 38 PASS · `data` DROPPED 0**.

- **2차 시도 중 1회 더 실패**: 스모크가 `catalog.list.first.status 503` 등 7건 FAIL(`smoke-prod-after-run1-FAILED-concurrent-rollout.log`). Hubble DROPPED 는 `ticketing/edge-gateway -> 10.40.0.38:8080 (world)` EGRESS DENIED — **`data` 가 아니라 이미 사라진 catalog 파드 IP** 로 가던 트래픽(롤아웃 교체 중). 롤아웃 완료 후 재실행으로 PASS. 즉 "정책이 data 로의 흐름을 막았다" 는 증거는 없다.
- **교훈**: 스모크 FAIL 을 곧바로 정책 탓으로 보지 말고 **같은 스모크를 정책 없이** 돌려 기준선을 만든다(`smoke-prod-baseline-no-datapolicy.log`). 동시 작업(카나리·HPA)이 있으면 롤아웃이 `Healthy` 인지부터 본다.
- **증빙**: [`apply-prod.log`](../evidence/phase3/secops-data-netpol/apply-prod.log), [`smoke-prod-baseline-no-datapolicy.log`](../evidence/phase3/secops-data-netpol/smoke-prod-baseline-no-datapolicy.log), [`smoke-prod-after-run1-FAILED-concurrent-rollout.log`](../evidence/phase3/secops-data-netpol/smoke-prod-after-run1-FAILED-concurrent-rollout.log) → [`smoke-prod-after.log`](../evidence/phase3/secops-data-netpol/smoke-prod-after.log), [`verify-prod-after.log`](../evidence/phase3/secops-data-netpol/verify-prod-after.log), [`hubble-dropped-prod-after.txt`](../evidence/phase3/secops-data-netpol/hubble-dropped-prod-after.txt)

## TS-091 — TS-027: nginx 사이드카·curl 분석 이미지 교체

**결론**: curl `8.11.1`(CRITICAL 5) → `curlimages/curl:8.23.0`(**CRITICAL 0**, 이미 `infra/data-ha/minio` 가 쓰던 태그). nginx 는 공식 이미지로는 0 이 안 돼 **한 패키지만 올린 파생 이미지**를 만들었다 — Trivy Operator 실측 **CRITICAL 3/HIGH 33 → CRITICAL 0/HIGH 10**(dev 클러스터, 같은 스캐너).

| 이미지 | CRITICAL / HIGH (호스트 Trivy, 같은 DB) | 비고 |
|---|---|---|
| `nginx-unprivileged:1.28.0-alpine` | 3 / 66 | 기존 |
| `nginx-unprivileged:1.30.6-alpine3.24` (stable) | 5 | nginx 1.30.6-r1 자체 CRITICAL 4(수정 1.30.7-r0) + brotli — 탈락 |
| `nginx-unprivileged:1.31.7-alpine3.24` (mainline) | 1 / 26 | 남은 1건 `brotli-libs 1.2.0-r1` `CVE-2026-111497`(수정 1.2.1-r0 가 Alpine 에 있으나 이미지 미재빌드) |
| **`nginx-edge:1.31.7-alpine3.24-b1`** (`apk upgrade brotli-libs`) | **0 / 26** | Trivy Operator(dev): **0 / 10**(fixed 만 집계) |
| `curl:8.11.1` → `8.23.0` | 5 / 35 → **0 / 39** | |

- **빌드·배포**: [`secops/images/nginx-edge/Dockerfile`](../../secops/images/nginx-edge/Dockerfile) → `docker build` → `docker save` → `crane push --insecure 192.168.67.28:30500/ticketing/nginx-edge:1.31.7-alpine3.24-b1`(digest `sha256:720b0822…22d8`, arm64 단일 매니페스트). 태그 재사용 없음.
- **실패 1건**: 처음 `registry.local:5000/…` 로 썼더니 노드에서 `lookup registry.local … no such host` 로 `ErrImagePull`(기존 서비스 이미지는 overlay 의 `images:` 가 `192.168.67.28:30500` 로 치환해 줌). overlay(타 에이전트 소유)를 건드리지 않으려고 **베이스에 레지스트리 주소를 직접** 적었다. 구 파드는 Ready 로 남아 서비스 영향 없음(롤링 업데이트가 신규 파드 실패 시 멈춤).
- **상태**: 매니페스트 수정(`infra/k8s/base/edge-gateway/deployment.yaml` 이미지 1줄, `infra/k8s/components/rollouts-canary/analysis-template.yaml` 이미지 1줄) 완료. **dev 적용·검증 완료**(rollout 성공, `smoke.sh dev` 38 PASS). **prod 에는 적용하지 못했다** — `kubectl set image` 가 권한 분류기에 의해 거부되어(prod edge-gateway 롤링 변경) 사용자 승인 전까지 보류. prod 의 `curl` 분석 이미지는 AnalysisTemplate 이 반영돼야 바뀐다.
- **한계**: 파생 이미지는 베이스가 갱신되면 다시 만들어야 한다(자동화 없음). nginx 1.31.x 는 mainline 이다(prod 첫 적용 시 `nginx -t` 와 헬스체크는 dev 에서 통과함).
- **증빙**: [`trivy-candidates.txt`](../evidence/phase3/secops-data-netpol/trivy-candidates.txt), [`trivy-operator-dev-nginx-after.txt`](../evidence/phase3/secops-data-netpol/trivy-operator-dev-nginx-after.txt), [`nginx-edge-digest.txt`](../evidence/phase3/secops-data-netpol/nginx-edge-digest.txt), [`smoke-dev-after-nginx.log`](../evidence/phase3/secops-data-netpol/smoke-dev-after-nginx.log)

## TS-092 — Hubble 링 버퍼가 45초라 1차 관찰이 불완전했다

**결론**: `hubble observe --since 30m` 로 "30분치" 를 봤다고 생각했지만 `Current/Max Flows: 16,380/16,380`, `Flows/s: 358` — **버퍼가 약 45초치**였다. 이 1차 결과에는 cnpg-system 오퍼레이터 → pg:8000, MinIO(30900) egress 가 **빠져 있었다**(이벤트성 흐름). 그대로 정책을 쓰면 백업 아카이빙과 오퍼레이터 경로가 막혔을 것이다.

- **조치**: `hubble observe --follow -o json` 을 파일로 **10분 이상 캡처**(prod 40k 흐름, dev 4분)한 뒤 SYN·목적지 포트 기준으로 집계. 이후 cnpg-system→pg:8000(24건), pg→`192.168.67.28:30900`(5건) 이 관찰돼 정책에 반영.
- **교훈**: 정책 근거 관찰은 `--since` 가 아니라 **이벤트 주기(오퍼레이터 reconcile, 백업)를 덮는 길이의 follow 캡처**로 한다. 그래도 "관찰되지 않은 흐름" 은 정책이 없다는 뜻이 아니다 — 스케줄 백업·페일오버 시 새로 생기는 init/join Job 은 라벨 기반(`cnpg.io/cluster`)으로 허용했다.
- **증빙**: [`hubble-flows-prod-before.txt`](../evidence/phase3/secops-data-netpol/hubble-flows-prod-before.txt), [`hubble-flows-dev-before.txt`](../evidence/phase3/secops-data-netpol/hubble-flows-dev-before.txt), [`hubble-flows-prod-after.txt`](../evidence/phase3/secops-data-netpol/hubble-flows-prod-after.txt)

## TS-093 — 실습 타협 재검토: dev PG NodePort 와 Gatekeeper failurePolicy

**결론**: dev PG NodePort 30532 는 **필요**(Vault 가 다른 클러스터) → 닫는 대신 `fromCIDR`(platform 노드 /32 3개)로 소스를 한정했고, 정책 후에도 Vault `database/creds/ticketing-ro` 발급 성공, Mac 에서의 접속은 DROPPED. Gatekeeper `failurePolicy: Ignore` 는 **요청대로 변경하지 않고** 근거만 기록(`secops/README.md` §4-2): `Fail` 이면 Gatekeeper 가 내려간 동안 모든 NS 의 파드 생성이 막혀 복구가 순환한다.

- **확인한 소스 IP 가정**: 이전 README 는 "Vault 노드 IP 로 추정(미확인)" 이었다. 이번엔 정책 적용 후 Vault 발급이 성공함으로 확인(소스가 192.168.67.27~29 중 하나), 반대로 Mac(192.168.67.1) 은 `policy-verdict:none INGRESS DENIED` 로 확인.
- **증빙**: [`hubble-dropped-dev-hostprobe.txt`](../evidence/phase3/secops-data-netpol/hubble-dropped-dev-hostprobe.txt), [`apply-dev.log`](../evidence/phase3/secops-data-netpol/apply-dev.log)

## TS-067 — Ready 직후 첫 요청이 느려 카나리가 abort 됨: 기동 시 자기 워밍업 (common `platform.warmup`)

**결론**: catalog-search-service 가 readiness 를 UP 으로 알리기 *전에* 루프백으로 자기 자신을 호출해 JIT·커넥션 풀·캐시를 데운다. 분석 임계치(p95 ≤ 1.0s)와 시작 지연은 건드리지 않았다(실사용자 지연을 숨기므로).

```mermaid
flowchart LR
  A[컨텍스트 기동 / 웹서버 listen] --> B[ApplicationReadyEvent 리스너: StartupWarmup]
  B -->|127.0.0.1:server.port 로 GET N회, 동시 4| C{N회 완료 or maxDuration}
  C --> D[리스너 종료]
  D --> E[Boot 가 ACCEPTING_TRAFFIC 발행]
  E --> F[/actuator/health/readiness UP -> Service 엔드포인트 편입/]
  A -.기동~D 구간 readiness.-> G[REFUSING_TRAFFIC = OUT_OF_SERVICE]
```

- **증상(실측, Tempo/Argo 분석)**: 0.2.0 카나리 3회 연속 abort, p95 1.253 / 1.307 / 1.041 s (non200 0). 0.1.3 에서도 1회(TS-041 콜드 JIT). 즉 Ready 직후 첫 요청이 느림.
- **원인**: Boot 는 ApplicationReadyEvent 리스너가 *모두 반환한 뒤* ACCEPTING_TRAFFIC 을 발행하므로, 리스너 안에서 동기로 워밍업하면 그 동안 readiness 는 OUT_OF_SERVICE 이고 웹서버는 이미 루프백 요청을 받는다. `readinessProbe` 는 이미 `/actuator/health/readiness`(8081) 라 **매니페스트 변경 불필요**. startupProbe 는 liveness(36×5s) 라 워밍업이 최대 20초여도 영향 없음.
- **안전장치**: `platform.warmup.max-duration`(기본 20s) 지나면 실패해도 Ready 로 전환(기동 불가 방지). 예외는 삼킨다. 로그 `startup warm-up finished: ok= failed= took_ms=` 와 게이지 `platform_warmup_duration_seconds`, `platform_warmup_requests_ok/failed`.
- **설정**: `platform.warmup.enabled`(common 기본 false; catalog 만 `WARMUP_ENABLED` 기본 true), `requests`(30), `concurrency`(4), `max-duration`(20s), `request-timeout`(3s), `paths`. 다른 서비스는 `platform.warmup.enabled=true` + `paths` 만 지정하면 된다(이번에는 catalog 만 활성화).
- **테스트**: `StartupWarmupTest` 3건 — 워밍업 요청 진행 중 `REFUSING_TRAFFIC`, 종료 후 `ACCEPTING_TRAFFIC`, 전부 500 이어도 ACCEPTING, 응답 지연 시 maxDuration 으로 종료.
- **한계**: 워밍업 후 실제 p95 개선은 **미측정**(새 이미지 카나리 재실행 필요). 상세 경로(`/{eventId}`)는 이벤트 ID 를 몰라 목록 경로만 호출.

## TS-068 — Kafka 스팬이 주문 trace 에 붙지 않음: javaagent 가 Micrometer(Boot SDK) 스팬을 보지 못함

**결론**: 재현했다. OTel javaagent(2.34.0, 이미지와 동일 jar)가 붙은 JVM 에서 `TraceRestore` 가 Micrometer 트레이서로 만든 부모 스팬은 에이전트의 `Context.current()` 에 반영되지 않아, 에이전트가 Kafka 헤더에 넣는 traceparent 가 복원된 trace 가 아니었다(결과적으로 `OutboxRelay.poll` 스케줄러 스팬 아래로 붙음).

| 경로 (agent 부착) | 에이전트가 주입하는 traceparent |
|---|---|
| 복원 없음 | `null` |
| OTel API 경로(`tracer=null`) | `00-4bf92f35…4736-<새 span>-01` (원본 trace id 유지) |
| Micrometer 경로(Boot SDK 기반 `OtelTracer`) — **기존 동작** | `null` (복원 무시) |

- **원인**: 운영은 `MANAGEMENT_TRACING_ENABLED=false` 인데도 Tracer 빈이 존재(outbox 행에 traceparent 가 저장되고 있음 = 실측). `OutboxRelay` 는 `tracer != null` 이면 Micrometer 경로만 썼고, 그 스팬은 앱 클래스패스의 자체 OTel SDK 것이라 에이전트가 브리지하는 컨텍스트로 전파되지 않았다. 가설이던 "opentelemetry-api 가 런타임에 없음"은 아니다(micrometer-tracing-bridge-otel 이 이미 끌어옴).
- **수정**: 에이전트 부착 여부를 부트스트랩 로더에서 `io.opentelemetry.javaagent.bootstrap.AgentInitializer` 로 탐지해, 부착되어 있으면 tracer 유무와 무관하게 OTel API 경로를 먼저 쓴다. 미부착이면 기존 Micrometer 경로(`OutboxTraceContinuityIT` 유지).
- **테스트**: `TraceRestoreJavaagentTest` — 실제 jar 로 `-javaagent` 자식 JVM 을 띄워 주입 traceparent 의 trace id 를 단언. `OTEL_AGENT_JAR` 미설정이면 skip(가짜 통과 아님): `OTEL_AGENT_JAR=/path/opentelemetry-javaagent.jar ./gradlew :common:test`.
- **미검증**: 클러스터 Tempo 에서 Kafka 스팬이 HTTP trace 아래에 붙는지(새 이미지 배포 후 `observability/scripts/check-kafka-trace-boundary.sh`).

## TS-094 — data NS CNP 에 Kafka → kube-apiserver egress 누락: 재시작한 브로커만 CrashLoop

**결론**: `kafka` CNP(`30-kafka.yaml`)에 kube-apiserver:6443 egress 가 없어, 정책 적용 뒤 **재시작된** `kafka-main-dual-1` 이 기동 중 Strimzi `KubernetesSecretConfigProvider` 의 Secret(`kafka-main-trustbundle`) 조회 타임아웃으로 CrashLoopBackOff(ISR 2/3, under-replicated 134, `verify.sh prod` FAIL 2건, min.insync=2 라 여유 0). sre 가 `Hubble data/kafka-main-dual-1 <> kube-apiserver:6443 EGRESS DENIED` 54건으로 확정(`sre/reports/finding-kafka-cnp-apiserver/`). **내 정책 결함이다.**

- **관찰이 놓친 이유**: TS-092 의 캡처(10분)는 이미 **떠 있는** 브로커만 봤다. apiserver 접근은 브로커 **기동 시점에만** 일어난다(Secret/ConfigMap 조회, init) — 실행 중에는 호출이 없어 흐름에 안 잡혔다. pg 와 entity-operator 는 상시 apiserver 를 호출해 6443 이 관찰됐지만 Kafka 브로커는 안 보였다. 게다가 `kubectl apply` 직후 스모크·verify 가 PASS 한 것도 "기존 파드는 기동 경로를 타지 않는다" 때문이라 회귀를 못 잡았다.
- **수정**: `30-kafka.yaml` egress 에 `toEntities: [kube-apiserver, remote-node]` `6443/TCP` 추가, prod·dev 적용. 브로커만 필요하다(entity-operator·pg 는 이미 있음). Redis 는 `automountServiceAccountToken: false`, init 은 ConfigMap 볼륨 복사뿐이라 apiserver 접근이 없어 추가하지 않았다.
- **결과(prod)**: 백오프 종료 후 `kafka-main-dual-1` Ready(RESTARTS 9), `verify.sh prod` **RESULT PASS**(`kafka.under-replicated-partitions: 0`), Hubble `data` NS DROPPED 0. `smoke.sh prod` 는 catalog Rollout Degraded 에서 FAIL(deploy.ready + catalog 503 6건) — Hubble DROPPED 는 `edge-gateway -> 10.40.1.168:8080 (world)` 즉 사라진 파드 IP 로 가는 ticketing 쪽 트래픽으로 data 정책과 무관(TS-090 과 같은 양상, 메인 세션 처리 중).
- **재기동 경로 검증(dev)**: 브로커 1개(dev 는 1개) 재시작 → 22초 만에 Ready, Hubble 에 `data/kafka-main-dual-0 -> kube-apiserver:6443 FORWARDED`, data DROPPED 0. prod 에서는 여유 0 이라 브로커를 일부러 재시작하지 않았다.
- **교훈**: 정책 근거 관찰에는 **"파드 재시작 경로"** 가 반드시 들어가야 한다 — 먼저 dev 에서 구성요소별로 파드를 1개씩 재시작하며 캡처하고, 그 뒤에 prod 에 적용한다. 같은 이유로 **Redis·CNPG 재기동 경로는 아직 dev 에서도 검증하지 않았다**(미수행, 아래 참고).
- **증빙**: [`verify-prod-after-kafka-fix.log`](../evidence/phase3/secops-data-netpol/verify-prod-after-kafka-fix.log), [`smoke-prod-after-kafka-fix.log`](../evidence/phase3/secops-data-netpol/smoke-prod-after-kafka-fix.log), [`hubble-dropped-dev-broker-restart.txt`](../evidence/phase3/secops-data-netpol/hubble-dropped-dev-broker-restart.txt)

---

## Phase 4 후속 — 정합성 패널·경보, Tempo 부하 중 관측 (observability, 2026-12-05)

## TS-084 — 대시보드를 하나씩 적용해도 Grafana 가 매번 약 1분 응답 불능 (TS-083 재현)

**결론**: TS-083 의 운영 절차("한 번에 하나씩")를 지켰는데도 ConfigMap 1개를 적용할 때마다 Grafana 가 `api/health` 000 · 파드 `2/3` 이 됐다. 회복은 **약 40~90초**(TS-083 의 10분보다 짧음). 원인은 같은 것으로 추정(grafana 컨테이너 CPU limit 500m 포화 — `top` 501m 관측), **limit 상향 후 비교는 하지 않았다.**

| 시각(UTC) | 동작 | health | grafana CPU |
|---|---|---|---|
| 16:23 | `dashboard-tk-business` apply | 000 → (~40s 후) 200 | 501m |
| 16:26 | `dashboard-tk-jvm` apply | 000(16:26:56) → 200(16:27:36) | 501m |

- 사이드카 로그: `/api/admin/provisioning/dashboards/reload` 가 `Read timed out (10s)` 로 재시도 반복 → 이후 성공. 재기동은 하지 않았고 자연 회복.
- **영향**: 두 번의 짧은 공백 동안 Grafana 프록시 경유 조회만 실패(Prometheus 직접 조회·부하 측정에는 영향 없음). 최종적으로 `tk-business`(29패널, 정합성 행 포함)·`tk-jvm`(17패널, 워밍업 행 포함) 이 API 로 확인됨.
- **미해결**: 근본 해결은 `kps-values.yaml` grafana CPU limit 상향(미적용, 다음 helm upgrade 때). 대시보드 갱신은 부하 측정 구간 밖에서 하는 편이 안전하다.
- **절차 메모**: `kubectl kustomize observability/grafana` 출력을 ConfigMap 별로 쪼개 `apply --server-side` 로 하나씩 적용했다.

## TS-085 — 0.2.2 정합성·워밍업 메트릭: 패널·경보 추가와 "첫 이벤트 전에는 시리즈가 없음" 한계

**결론**: 서비스 코드 기준으로 알려진 메트릭 중 **실제 Prometheus 에 노출된 것만** 패널화했다. 대시보드 107개 쿼리 중 빈 결과 0 · 오류 0(`verify-dashboards.py prod`).

| 메트릭 | 실제 노출 이름·라벨 | 패널/경보 |
|---|---|---|
| `inventory_confirm_rejected_total` | `{reason="capacity"}` 확인 | tk-business "재고 확정 거절 사유", 경보 `InventoryConfirmCapacityRejectSurge`(info, 5분 >20 — 임계 **가정**) |
| `inventory_confirm_refused_total{reason}` | **아직 시리즈 없음**(이벤트 미발생) | 같은 패널(`or vector(0)` 으로 0 선) |
| `inventory_stock_rebuilt_total` | `{mode="clamp"}` 확인 | "재구축 / 만료 후 확정 / 확정 불확실" |
| `inventory_expired_settled_confirmed_total` | 라벨 없음 | 같은 패널 + 경보 `ExpiredReservationSettledConfirmed`(warning, 10분 >0) |
| `orders_hold_lost_total{reason}` | **아직 시리즈 없음** | "주문 hold 상실 사유"(`or vector(0)`) |
| `platform_warmup_duration_seconds` / `platform_warmup_requests_ok` / `_failed` | **`_total` 접미사 없는 게이지**, 파드별 | tk-jvm "워밍업" 행 |

- **한계 1**: 카운터는 첫 이벤트 전에 시리즈가 없어 `or vector(0)` 로 0 선을 그린다 — "0건 발생" 과 "메트릭 미노출" 을 이 패널만으로는 구분할 수 없다(`desc` 에 명시). 이벤트가 생기면 실제 reason 라벨이 나타나야 하며 **그 시점의 라벨 값은 미검증**이다.
- **한계 2**: `platform_warmup_duration_seconds` 는 일부 파드에서 `NaN`(워밍업 미완료/비활성) — 패널은 그대로 보여 준다.
- **한계 3**: 주문 `failure_reason`(RESERVATION_* 등)·payments `REFUNDED` 는 **Prometheus 메트릭으로 노출되지 않아**(DB 상태값) 패널·경보를 만들지 않았다. `orders_placed_total` 의 result 라벨은 현재 `paid`/`replay`/`idempotency_mismatch` 만 확인.
- **경보 한계**: `increase()` 는 새로 생긴 카운터 시리즈의 첫 증가분을 놓칠 수 있다. 두 규칙은 `promtool check rules` SUCCESS 후 `kubectl apply` 했고 Prometheus `/api/v1/rules` 에서 health ok · inactive 로 로드됨을 확인(발화 시험은 하지 않았다).
- 코드: [`gen_dashboards.py`](../../observability/grafana/gen_dashboards.py), [`alerts.yaml`](../../observability/rules/alerts.yaml)

## TS-086 — Gate 4 "부하 중 안정성": Tempo 15분 관측 (재기동 시험 제외)

**결론**: prod 부하·카오스 측정이 진행되는 15분(31샘플) 동안 Tempo 메모리 **min 100Mi · max 940Mi(limit 2Gi 의 46%)**, **restartCount 0 · OOMKilled 없음 · ready 유지**. 다만 같은 시간 edge-gateway 요청률은 **min 0.7 · max 57.7 req/s** 로 강한 지속 부하가 아니었고, TS-045 의 OOM 조건을 재현하지는 못했다.

- 궤적: 168~243Mi 기준선 → 16:26~16:27 에 401→572→940Mi 상승 → 940Mi 1.5분 유지 → 16:29:51 213Mi 급락 → 100Mi. 급락 원인(flush/GC)은 **확인하지 않았다**.
- `delete pod tempo-0` 재기동 시험은 사용자 지시로 부하 중에는 하지 않았다(미수행).
- 증빙: [`tempo-memory-under-load-15min.csv`](../evidence/phase4/tempo/tempo-memory-under-load-15min.csv), [`.summary.txt`](../evidence/phase4/tempo/tempo-memory-under-load-15min.summary.txt)

## TS-111 — TS-068 수정 후에도 Kafka 발행 스팬이 주문 트레이스에 안 붙음: 원인 2개 (Boot 4 ContextStorage 래퍼 + KafkaTemplate observation)

**결론**: 0.2.2 에서도 `order.paid publish` 가 trace `f836ad51…`(루트 `OutboxRelay.poll`)에 있었던 이유는 **서로 독립인 두 원인**이다. 둘 다 고치자 같은 시나리오에서 발행 스팬이 저장된 trace `4bf724c8…` 로 들어갔다(실제 앱 jar + 실제 javaagent 2.34.0 + scouter 동시 부착 + Docker PG/Kafka).

```mermaid
flowchart LR
  P["poll() on scheduling-1<br/>(agent span OutboxRelay.poll)"] --> R["TraceRestore.open"]
  R -->|"원인 1: setParent(Context.root()+remote)<br/>Boot 4 ContextStorage 래퍼 → 브리지가 부모 무시<br/>'outbox publish' 가 새 trace"| X1["x"]
  R -->|"수정: remote span 을 current 로 만들고 암묵 부모"| S["outbox publish (trace 4bf724c8)"]
  S --> T["KafkaTemplate.send"]
  T -->|"원인 2: template.observation-enabled=true<br/>Micrometer observation 이 에이전트가 읽는 컨텍스트를 대체<br/>'order.paid publish' 가 또 새 trace"| X2["x"]
  T -->|"수정: 에이전트 부착 시 template observation off"| K["order.paid publish (trace 4bf724c8)"]
```

| 실험 (실제 order-payment 앱, 에이전트 부착) | 'outbox publish' trace | 'order.paid publish' trace |
|---|---|---|
| 0.2.2 그대로 | `0a027655…`(새 trace) | `f09f1f50…`(새 trace) |
| 부모 지정만 수정 | `4bf724c8…` | `0a9e27e2…`(새 trace) |
| 부모 지정 수정 + `SPRING_KAFKA_TEMPLATE_OBSERVATION_ENABLED=false` | `4bf724c8…` | `4bf724c8…` |
| 최종 수정 (template observation 을 코드가 끔), scouter 포함 | `4bf724c8…` | `4bf724c8…` |

- **진단 포인트**: Tempo 에 `outbox publish*` 스팬이 한 번도 없었다 → `TraceRestore` 가 만든 스팬이 아예 내보내진 적이 없음. 탐지(`AgentInitializer`)는 true 였고(로컬 확인) 앱 안에서 `Context.root()` 기반 부모만 무시됨. 디버그로 `ContextStorage.get()` 이 `OpenTelemetryEventPublisherBeansApplicationListener$Wrapper$Storage`(Boot 4 가 감쌈) 임을 확인.
- Boot 4 는 `MANAGEMENT_TRACING_ENABLED=false` 여도 Micrometer Tracer 빈이 남는다(기동 로그 `micrometerTracerBean=true`).
- 코드: [`TraceRestore.java`](../../services/common/src/main/java/com/devops/ticketing/common/trace/TraceRestore.java), [`AgentKafkaTracingAutoConfiguration.java`](../../services/common/src/main/java/com/devops/ticketing/common/kafka/AgentKafkaTracingAutoConfiguration.java). 기동 시 로그 한 줄 `outbox trace restore: path=… javaagent=… micrometerTracerBean=…` 추가.
- 재현 테스트: [`OutboxTraceUnderAgentIT`](../../services/order-payment-service/src/test/java/com/devops/ticketing/order/OutboxTraceUnderAgentIT.java)(실제 `OrderApplication` 을 javaagent 와 함께 자식 JVM 으로 실행, `OTEL_AGENT_JAR` 없으면 skip). 자동구성 import 한 줄을 빼면 이 테스트가 FAILED 로 바뀌는 것을 확인했다.
- **한계**: 클러스터에서의 재검증(새 이미지 배포 후 Tempo)은 **아직 하지 않았다**. 소비자 측(`listener.observation-enabled`)은 건드리지 않았다(운영에서 process 스팬이 발행 스팬의 자식으로 이미 연결됨).

> **TS-100~104 는 `sre/reports/README.md` §6(0.2.0 재측정)의 발견을 정식 기록한 것이고, 0.2.2 재측정(§7) 결과를 "그 뒤" 로 덧붙였다. TS-105~109 는 0.2.2 재측정에서 새로 나온 건이다.** (SRE 에이전트 작성. 사전 보고서 §8 의 원문은 이 세션에 없어 §6 본문과 이번 실측으로 재구성했다.)

### 후속 (2026-12-05): "0.2.3 prod 에서도 BROKEN" 은 오진 — 본 트레이스가 0.2.2 파드의 것이었다

**결론**: 0.2.3 prod 의 Kafka trace 는 끊기지 않는다. 메인 세션이 본 trace `40531954…` 는 **이미 사라진 0.2.2 ReplicaSet(`order-payment-service-7cd5885485`) 파드**의 것이고, 0.2.3 파드(`77b8d6b74b`)가 만든 trace `0b9f352e…`(저장 traceparent 예시 `00-0b9f352e…-e7c9ecafe2308815-01` 와 동일) 에는 `outbox publish *` 스팬이 있다. 코드 변경은 없었다.

```mermaid
flowchart TB
  subgraph old["trace 40531954… (0.2.2, RS 7cd5885485 파드 ljpm9) = 이전 BROKEN"]
    A1["OutboxRelay.poll (root)"] --> A2["order.created publish"]
    A1 --> A3["order.paid publish"]
  end
  subgraph new["trace 0b9f352e… (0.2.3, RS 77b8d6b74b 파드 lmtf2) = 정상"]
    B0["edge-gateway POST orders"] --> B1["order-payment POST /api/orders"]
    B1 -. "outbox.traceparent 저장 (e7c9ecaf…)" .-> B2["outbox publish order.created (platform-outbox-relay)"]
    B2 --> B3["order.created publish (kafka-clients)"] --> B4["notification order.created process"]
    B1 -. "traceparent" .-> B5["outbox publish order.paid"] --> B6["order.paid publish"]
    B6 --> B7["settlement order.paid process"] --> B8["outbox publish ledger.posted"] --> B9["ledger.posted process (notification)"]
  end
```

| 확인 | 실측 |
|---|---|
| prod 이미지 로컬 재현(0.2.3 이미지 그대로, 에이전트 2개 + prod JAVA_TOOL_OPTIONS, `@Scheduled` OutboxRelay, 실제 Flyway 스키마, Kafka 4.4/PG 17 컨테이너) | outbox 행 `traceparent=00-0b9f352e…` 삽입 → `outbox publish order.paid`(tracer `platform-outbox-relay`) 와 `order.paid publish`(kafka-clients-0.11) 둘 다 traceId `0b9f352e45b7f7bfcafe49d285b3251f`. Scouter 부착·`/app/lib` 레이아웃·`MANAGEMENT_TRACING_ENABLED=false` 에서도 동일 |
| Tempo TraceQL, 최근 24h, `OutboxRelay.poll > *publish` 이면서 파드가 0.2.3 RS | 0 건 |
| 같은 쿼리, 파드가 0.2.2 RS | 200 건(검색 limit 에 걸림) |
| 0.2.3 파드의 `outbox publish *` 스팬 | 존재(trace `0b9f352e…` 의 order.created / order.paid / ledger.posted) |
| `OutboxRelayJavaagentIT`(실제 javaagent 2.34.0 아래 @Scheduled 릴레이, Testcontainers) | 2 tests, 0 failures (tracer bean 있음/없음) |

**교훈**: 트레이스 검증은 (1) trace 의 `k8s.pod.name` 이 지금 배포된 ReplicaSet 인지 먼저 확인하고, (2) 서비스별로 "저장된 traceparent 의 traceId 로 조회" 해야 한다. 배포 직후 Tempo 에는 이전 버전 trace 가 섞여 있다. 남은 한계: 0.2.3 파드 기준 표본이 주문 3건(그중 outbox 까지 간 것 1건)뿐이라 부하 하에서의 비율은 미측정 — 부하 후 `{ name=~"outbox publish.*" }` 대 `{ name="OutboxRelay.poll" } > { name=~".* publish" }` 건수를 다시 세야 한다.

## TS-100 — 02 선착순 처리량이 오르지 않음: 같은 재고 행 UPDATE 직렬화 → 재고 버킷화(0.2.1)로 해소, 병목은 주문 DB 풀로 이동

**결론**: 0.2.0 에서 풀 7·핫 로우 직렬화 때문에 500 VU 가 재고 1,000 을 못 팔았다(201 503/341/357, TPS 5~8). 0.2.1 버킷화(16개, SKIP LOCKED) 뒤 **1000/1000/1000 매진, 구간 TPS 36.1 / 30.3 / 48.2, 503(inventory) 0, 402 0, Lock:transactionid 0건**. 새 병목은 order-payment 의 `orders-write` 풀(6)과 주문 DB 커밋 대기다.

```mermaid
flowchart LR
  A["0.2.0: inventory_item 한 행 UPDATE<br/>SyncRep 동안 잠금 보유"] -->|표본당 6~27 Lock:transactionid| B["Hikari 7 고갈<br/>http 112 중 93 스레드 대기"]
  B -->|버킷 16 · SKIP LOCKED| C["0.2.2: 재고 대기 0"]
  C --> D["order http 39 중 29 스레드 getConnection 대기<br/>order_app SyncRep/WALWrite"]
```

| 지표 | 0.2.0 (3회) | 0.2.2 (3회) |
|---|---|---|
| 201 / 1,000 | 503 · 341 · 357 | 1000 · 1000 · 1000 |
| 구간 TPS | 7.70 · 4.90 · 5.07 | 36.1 · 30.3 · 48.2 |
| 503 inventory | 5,290 · 7,841 · 7,631 | 0 · 0 · 0 |
| inventory-write Hikari 타임아웃 | +660 · +1,035 | 0 · 0 · 0 |
| 스레드 덤프 | inventory: 93/112 `tx.execute` 대기 | order-payment: 29/39 `HikariPool.getConnection` 대기(풀 max 6) |

- **한계**: 3회 구성이 달라(콜드 3파드 / HPA 잔존 / 정상 3파드) 평균 내지 않았다. 매진 시 시험이 끝나므로 TPS 는 "1,000 을 파는 데 걸린 시간"의 역수다. 풀 확대는 시도하지 않았다(측정만) — "풀이 원인" 은 가설.
- **증빙**: `sre/reports/02-after-0.2.2/` · [`README §7.1`](../../sre/reports/README.md)

## TS-101 — E4d: Redis 페일오버 중 초과판매·환불 좌석 잔존 → 0 으로 수정, 그러나 I3(Redis 보존식) 잔차는 재발·확대

**결론**: 판매 한도는 지켜진다(PAID 600 = 재고 600, 초과판매·중복결제·장부차·I4d 모두 0, 4회). 하지만 Redis 카운터는 페일오버에서 차감이 사라져 **+346/+347** 부풀려진 채 남는다(0.2.0 에서는 +2/+4). 원인은 규명하지 못했고, 프로덕션에서 `inventory.watchdog.enabled` 가 꺼져 있어 자가치유가 없다(이벤트 종료 후 `stock:…` = 344 확인).

| | 0.2.0 이전 | 0.2.0 | 0.2.2 (주입 T0+5s, 2회) |
|---|---|---|---|
| PAID / 600 | 814 | 599 | **600 · 600** |
| I4d | 12 | 0 | 0 |
| I3 잔차 | – | +2 / +4 | **+347 / +346** |
| 거절 사유 카운터 | – | `capacity` 합 32/34 등 | 시리즈 없음(거절 0건) |

- 설명(추정): PG 버킷이 권위가 되어 Redis 값이 틀려도 한도는 지켜지지만, Redis 는 "사전 필터" 로서 의미를 잃는다. 확인한 것은 결과(344)까지다.
- 주입 T0+12s 2회는 무효(TS-107).
- **증빙**: `sre/reports/e4-redis-kill-v3/` · [`README §7.2`](../../sre/reports/README.md)

### TS-101 후속 — I3 잔차 +346/+347 의 원인: 옛 master 가 살아 있는 동안 서비스가 계속 거기에 썼다

**결론**: 서비스(Lettuce)는 Sentinel 에게 master 를 **연결을 열 때 한 번** 물어보고 연결이 끊어질 때까지 유지한다. Sentinel 이 새 master 를 발표(T0+1.7s)해도 옛 master(redis-2)는 파드가 종료되는 ~11s 동안 `role:master` 로 살아 있었고, 서비스는 그 동안의 **차감 344건과 그 hold 를 옛 master 에 확정 응답했다**. 옛 master 가 replica 로 합류하며 전부 버려졌다. 초과판매가 없었던 것은 PG 버킷 한도 덕이다. (watchdog 문제가 아니다: 버려진 것은 카운터가 아니라 쓰기 자체다.)

```mermaid
sequenceDiagram
  participant App as inventory 서비스(Lettuce 풀)
  participant R2 as redis-2 (옛 master, 종료 중)
  participant R0 as redis-0 (새 master)
  participant S as Sentinel
  Note over App,R2: T0 ~ T0+1.7s: 256건 차감, 카운터 344 (복제됨)
  S->>R0: 승격 (T0+1.7s, +switch-master)
  Note over App,R2: 연결은 안 끊김 → 계속 redis-2 로 씀
  App->>R2: reserve/confirm 344건 (T0+1.7s ~ 종료 시점 T0+7.9s)
  Note over R2: ~T0+13s 파드 종료 · 이 쓰기는 R0 로 복제된 적 없음
  R2-->>R0: 재기동 후 replica 로 합류 → Full resync → 344건 소멸
  Note over R0: 카운터 344 · 확정 hash 256개 (기대 0 / 600)
```

**증거**
- Sentinel 로그(prod redis-1, UTC): 16:42:47.12 `+switch-master redis-2 → redis-0`, **`+convert-to-slave redis-2` 없음**, 16:43:03.19 `+sdown slave redis-2`(5s 전부터 불응 = ~16:42:58), 16:43:31 `-sdown`. k6 종료 16:42:53.46 — 즉 **부하 전체가 옛 master 가 아직 master 인 구간 안에 끝났다**.
- 현재 Redis 상태: run1 `evt-k6-20261205T014224` 카운터 344 + 살아남은 확정 hash **256개**(=600−344), run2 `evt-k6-20261205T014425` 카운터 340 + hash **260개**. 숫자 관계가 "페일오버 전 차감만 남고 이후 344/340건이 통째로 사라짐" 과 일치(분리된 lineage).
- 지표: 두 실행 모두 reserve 성공 델타 600, confirm 델타 600(=PAID), 해제·거절 0 → 카운터를 되살리는 앱 경로(INCRBY)는 쓰이지 않았다.
- 재현(Testcontainers, 실제 Redis 7.4.12 master+replica+Sentinel, 옛 master 는 살려 둠, `RedisFailoverFollowIT`): Sentinel 발표 후 새 master 에 첫 쓰기까지 **10,234 ms · 옛 master 에 확정된 reserve 326건**. 0.2.0 의 +2/+4 가 작았던 것은 주입 시점이 달라 그 창에 든 쓰기가 적었기 때문(추정).

| 조치 | 새 master 첫 쓰기 | 옛 master 에 간 쓰기 |
|---|---|---|
| 없음(0.2.2) | 10,234 ms | 326 |
| `ReadFrom.UPSTREAM`(Lettuce master/replica 모드) | 4,564 ms | 143 — Lettuce 의 Sentinel 이벤트 갱신이 느림, 채택 안 함 |
| **`SentinelSwitchGuard`** | **264 ms** | **7** |

**수정**: `SentinelSwitchGuard` — Sentinel 을 100ms 로 폴링(`SENTINEL MASTER`), 주소가 두 번 연속 다르게 보이면 **옛 master 의 일반 클라이언트 연결을 `CLIENT KILL TYPE normal`** 로 끊는다(Sentinel 이 demote 때 하는 것과 같은 명령, 복제 연결은 영향 없음). Lettuce·Redisson 이 재연결하며 Sentinel 에서 새 master 를 다시 얻는다. 전환 이벤트는 `StockWatchdog`(켜진 경우)가 받아 카운터를 바로 다시 깎는다.

**남은 한계**: 폴링 주기 + 2회 확인 동안(≈200ms) 옛 master 에 간 쓰기는 여전히 버려진다(위 7건) — 비동기 복제의 바닥. 근본 방어는 redis 설정 `min-replicas-to-write 1` + `min-replicas-max-lag 2`(옛 master 가 replica 를 잃으면 스스로 쓰기를 거부)이며 `infra/data-ha` 소유라 **`infra-mw-engineer` 에게 권고**. 운영 배포 후 E4d 재측정에서 I3 잔차가 실제로 줄었는지는 **아직 측정하지 않았다**(이 후속은 테스트 컨테이너 실측뿐).

**watchdog(`inventory.watchdog.enabled`) 운영 활성화 권고: 예.** 이유: 카운터가 부풀면(위 7건 같은 잔여, 또는 hold 가 사라진 경우) clamp 는 **낮추기만** 하므로 초과판매를 만들 수 없고(PG 한도가 최종 방어), 30s 주기 + 전환 이벤트 즉시 실행으로 I3 를 복구한다. 단 이는 잔차 복구이고 위 원인 수정을 대체하지 않는다.

### TS-101 후속 2 — `holdWhoseConfirmTransitionWasLost…` 간헐 실패("expected 4 but was 5")의 원인: 실제 경쟁 조건

**결론**: 테스트 결함이 아니라 `ExpirySweeper` 의 실제 버그다. 한 틱이 (1) 만료 hold 읽기 → (2) PG 가 "팔렸다"고 하는 것을 settle → (3) **별도 Redis 호출로 만료 hold 전부 복원** 순서였는데, (1)과 (3) 사이에 새로 보이게 된 hold(페일오버 재생, 마감 도래)는 PG 확인 없이 복원돼 **팔린 좌석이 카운터에 +1** 로 돌아왔다. 창이 틱당 ~1ms 라 단일 실행에서는 드물게(1회 관찰) 실패한다.
- 재현: 틱의 모든 위상을 표본 추출하는 `lostConfirmHoldAppearingAtAnyPhaseOfTheSweepTickIsSettledNeverRestored`(300회, 마감 지난 lost-confirm hold 를 0~200ms 무작위 시점에 삽입) — **수정 전 10/300, 11/300 실패(2회 실행)**, 수정 후 0/300.
- 수정: 한 스냅샷이 두 단계를 모두 구동한다. `sweep.lua` 는 이제 호출자가 넘긴 member 만 복원(ZREM 게이트 유지), 스냅샷 뒤에 나타난 hold 는 다음 틱에 PG 확인을 거친다. PG 조회 실패 시 그 틱은 건너뛴다(확인 없이 복원하지 않음).
- 원 테스트 반복 12회 실행: 12/12 통과(Assertion 변경 없음).

### TS-101 후속 3 — 0.2.4 prod 실측: 가드가 I3 +346/+347 을 없앴지만, run1 은 hold 만료 뒤 −11

**결론**: `SentinelSwitchGuard` 적용 후(0.2.4, 상태 기반 트리거, 2회 모두 VALID) 이벤트 종료 시점의 Redis 카운터가 0 이다(0.2.2: 344/340). 초과판매·중복결제·ledger diff·I4d 는 0. 그러나 **run1 은 hold 만료(5분) 뒤 I3 잔차 −11**(redis 0 + PAID 589 = 589 ≠ 600), run2 는 0. 표본 2 에서 결과가 갈려 "항상 0" 이라고 쓸 수 없다.

| | 0.2.2 (2회) | 0.2.4 run1 | 0.2.4 run2 |
|---|---|---|---|
| Sentinel 승격 | +1.8s | +2.27s | +2.28s |
| `inventory_redis_master_switch_total` | – | +3 | +6 |
| PAID/600 | 600 · 600 | 589 | 600 |
| I3 잔차 | +347 · +346 | 0 → **−11**(만료 후) | 0 → 0 |
| Redis 잔량 T0+11.8s → T0+77s | 344 / 340 | 0 → 0 | 0 → 0 |

- watchdog 보정 전·후 구분: 카운터가 종료 직후부터 0 이고 77초 뒤(30s 주기 2회 이후)에도 0 이므로 보정이 만든 값이 아니다. 단 watchdog 이 켜져 있어 가드 단독 효과는 분리하지 못했다(`stock_rebuilt{mode=clamp}` run1 +3·run2 +9).
- run1 −11: verify 시점 I3 PASS 는 상쇄였다(hold 11 = 이미 PAID 인 11건의 확정 전이 유실분 + Redis 에서 새어 나간 차감 11). `ExpirySweeper` 가 18:29:33 에 11건을 `already sold in PostgreSQL ... seat not restored` 로 정리(PG `CONFIRMED` 11 · 주문 `PAID` 11 확인) → 식이 589. 주문 12건 `PAYMENT_FAILED/RESERVATION_NOT_FOUND`(전액 REFUNDED). 11석이 PG 에 남았는데 Redis 0 이라 매진 응답 — 덜 팔리는 방향(fail-safe). **원인 미규명**(reserve 가 PG 행 없이 Redis 에만 남는 경로로 추정, 검증 안 함).
- **증빙**: `sre/reports/e4-redis-kill-v4/` · [`README §8.1`](../../sre/reports/README.md)

### TS-101 후속 4 — run1 의 −11: 원인은 watchdog 의 `live` 이중 계산(확정), 12건 중 유실 경로는 일부만 확정

**결론**: 덜 팔린 11석은 "PG 에 CONFIRMED 인 11건이 증발"한 것이 아니다(그 11건은 PAID 589 안에 있다). **PG 에 남은 11석(600−589)을 Redis 카운터가 0 으로 기억했다.** 카운터를 0 으로 눌러 둔 것은 `rebuild.lua` 가 확정 전이를 유실한 hold 를 "진행 중 hold" 로 한 번 더 뺀 것(11 = 이중 계산)이고, 한 번 낮아진 카운터를 올리는 경로가 없어서 sweeper 가 hold 를 정리한 뒤에도 0 으로 남았다. 오버셀 방향이 아니라 fail-safe 방향.

```mermaid
flowchart TD
  A["failover: 확정 전이 11건이 옛 master 에서 유실<br/>(새 master: hold=RESERVED, ZSET 멤버 존재 / PG: CONFIRMED)"] --> B["watchdog clamp: target = total - sold - live<br/>600 - 589 - 11 = 0   (sold 에 이미 든 11을 live 로 또 뺌)"]
  B --> C["카운터 0 · 실제 PG 여유 11석"]
  C --> D["5분 뒤 ExpirySweeper: 11건 settle(CONFIRMED, 좌석 복구 안 함 - 정상)"]
  D --> E["clamp 는 낮추기만: 0 -> 11 이 계산돼도 올리지 않음<br/>(30초마다 'rebuilt: 0 -> 11' 만 로그)"]
  E --> F["미판매 11석 · 이후 요청 INSUFFICIENT/SOLD_OUT"]
```

**증거 (prod 읽기 전용 조회)**
- PG `inventory`: 이벤트 `evt-k6-20261205T032413` 버킷 Σcapacity 600 · Σsold 589(16개), reservation = CONFIRMED 589 + CANCELLED 1. 로그의 11개 hold id 를 직접 조회: **11건 모두 `CONFIRMED`, 연결된 주문 11건 모두 `PAID`** (보고서의 "PG CONFIRMED·주문 PAID" 서술은 맞다. 모순이 아니라, 그 11건은 이미 589 에 포함돼 있었다).
- `orders`: PAID 589 · PAYMENT_FAILED/RESERVATION_NOT_FOUND 12 · SOLD_OUT 60.
- inventory 파드 로그(3개 파드 모두), hold 정리 직후부터 30초마다: `stock counter … rebuilt: 0 -> 11 (total=600, sold=589, live holds=0)`. PG 는 "11석 남음" 을 계속 말하고 있었고 Redis 는 0, clamp 는 올리지 않는다.
- hold 정리 전 clamp 의 `live` 값 자체(11 포함 여부)는 그 시점 로그가 `previous==target` 이라 남지 않아 **직접 확인하지 못했다**. 이중 계산은 코드와 재현 테스트로 확정(아래), 해당 시점 값은 추정.
- 재현 테스트(수정 전): 5석 판매 중 3건의 확정 전이를 유실시킨 뒤 `rebuildStock` → `live` **3**(기대 0), 카운터가 15 → 12 로 내려감.

**확정한 것 / 못한 것**
- 확정: (1) 이중 계산 결함, (2) 낮아진 카운터를 올리는 경로 부재, (3) 11건 hold 는 판매 완료 상태(좌석 증발 아님).
- 미확정: 12건 `RESERVATION_NOT_FOUND` 중 어느 것이 "reserve 쓰기 유실"이고 어느 것이 "confirm 전 hash 유실"인지(Redis 키는 이미 만료·종료). PG 에 reservation 행이 없는 reserve 가 11건이었는지 12건이었는지 분해하지 못했다. 12 − 11 = 1 은 CANCELLED 1건과 관계가 있을 수 있으나 확인하지 못했다.

**수정** (`services/inventory-lock-service`)
1. `rebuild.lua`: PG 가 CONFIRMED 로 아는 hold id 목록(ARGV[5..])을 받아 `live` 에서 제외. Java 는 ZSET → PG(CONFIRMED 조회) → 총량/판매량 순서로 읽는다(순서 반대면 카운터가 높아지는 방향의 오차가 생기므로 낮아지는 쪽 오차만 허용).
2. 신규 `raise` 모드(`ReservationService.raiseStockIfStable`, watchdog 주기 패스): **같은 target(total−sold−live)이 두 번 연속(30s 간격) 관측되고, Lua 가 target 과 첫 관측값의 일치를 다시 확인할 때만** 카운터를 target 까지 올린다(target 초과 불가). 부하 중 target 이 계속 움직이면 올리지 않는다. 최후 방어는 PG 버킷 CHECK.
3. clamp 로그가 "올리지 않은 0→11" 을 30초마다 찍던 것을 제거(낮춘 경우·force 만 기록).

**테스트(실제 Testcontainers: Redis 7.4.12 + PG 17)**: 신규 4건 — 이중 계산 방지(수정 전 실패 확인: `expected 0 but was 3`), 두 번 관측 후에만 상승(11까지, 초과 없음), target 이 움직이면 보류, 60 스레드 경쟁 중 상승해도 sold ≤ 30·카운터 ∈ [0, 30−확정]. 기존 포함 `InventoryConcurrencyIT` 28 + `ActuatorAndApiSmokeIT` + `RedisFailoverFollowIT` 전체 통과.

**한계**: 상승 경로의 잔여 창 — 확정이 Redis 단계를 넘은 뒤 PG 커밋 전(풀 대기 최대 수 초)에 두 번의 같은 target 이 겹칠 확률은 30s 간격 조건으로 사실상 배제하지만 0 이라고 증명하지는 못했다. 그 경우도 PG 버킷이 초과 확정을 거절(CAPACITY_EXCEEDED, 오버셀 없음)한다. 이미지 빌드·prod 재측정(E4d)은 하지 않았다: **수정이 run1 같은 −11 을 없앤다는 prod 증거는 아직 없다.**

**0.2.5 prod 실측 (2026-12-05 04:3x~04:5x KST, E4d ×2, 둘 다 VALID)** — 상세 `sre/reports/README.md` §9.1, 근거 `sre/reports/e4-redis-kill-v5/run{1,2}/`

| | run1 | run2 |
|---|---|---|
| PAID / 600 · 초과판매 · 중복결제 · ledger diff · I4d | 600 · 0 · 0 · 0.00 · 0 | 600 · 0 · 0 · 0.00 · 0 |
| I3 (a) 종료 직후 / (b) hold 만료·sweeper 뒤(+330s) / (c) 그 뒤 +95s | FAIL +12 / **PASS 0** / PASS 0 | FAIL +7 / **PASS 0** / PASS 0 |
| clamp 로그 | `507 -> 472 (sold=128, live holds=0, lost-confirm holds ignored=12)` | `464 -> 411 (sold=185, live holds=4, ignored=7)` |
| `stock_rebuilt{mode=raise}` 증가 / 로그 "raised" | 0 / 0줄 | 0 / 0줄 |

- 확인된 것: 수정된 `rebuild.lua` 는 확정 전이를 유실한 hold(12·7건)를 live 에서 제외해(`ignored=`) 카운터를 이중으로 낮추지 않았고, 두 회 모두 덜 팔림이 없었다(0.2.4 run1 의 589/−11 은 재현되지 않음). (a) 의 양수 잔차는 만료 전 ZSET 에 남은 유실 hold 수와 정확히 같고 sweeper 가 정리한 뒤 0.
- **확인하지 못한 것**: raise 경로는 발동하지 않았다 → "덜 팔림을 PG 여유석까지 복구하고 그 좌석이 팔린다" 는 prod 증거 없음. 0.2.4 도 run2 는 −11 이 없었으므로 2회 무결함이 수정의 효과를 증명하지 않는다.
- 관찰: Redis 전환 감지 시각이 파드마다 달랐다(3개 중 1~2개가 T0+8.5s, 나머지 T0+2.0s). 초과판매 0 이었으나 감지 전 구간은 옛 master 쓰기 가능 — 원인 미조사.

## TS-102 — E1: 부하 중 order-payment kill 시 실행 중 주문 1건이 고아로 남음 (known-limitations 4)

**결론**: 0.2.0 재측정에서 재현했고(주문 행 없는 결제 1 · IN_PROGRESS 멱등키 1 · 확정 1), 정리 장치가 없다는 설계 한계다. 초과판매·중복결제·장부차는 0. **0.2.2 에서는 E1 을 재실행하지 않았다 — 해결되었다는 증거 없음.** 관련 이미지 변경(`status()` 가 PG 미기록이면 CONFIRMING 반환)이 사용자 응답은 바꿀 수 있으나 고아 행 정리는 아니다(추정).
- **증빙**: `sre/reports/e1-was-kill/` · `README §6`

## TS-103 — E6: Redis 고립 중 옛 master 쓰기 구간의 차감이 새 master 에서 +59 사라짐 (known-limitations 3)

**결론**: NetworkChaos partition 은 containerd 2.2.1+Cilium 에서 동작했고(승격 T0+7.59s), 프로브 이벤트 사후 보존식 차이 **+59** 가 남았다. 한도에 닿지 않는 이벤트라 초과판매는 아니다. 고립 중 쓰기와 59건의 관계는 규명 못 함. 0.2.2 재실행 없음.
- **증빙**: `sre/reports/e6-redis-partition/` · `README §6`

## TS-104 — 부하 발생기가 맥북이라 지연·처리량 해석이 오염될 수 있음

**결론**: 02 3회 모두 호스트 CPU idle 최저가 **0.30% / 0.0% / 0.36%**(k6 10~17%, VM 9대와 공용), 03 은 4.85%, 소크 04(50 RPS)만 46.7%. 02 의 p95/p99·429 에 발생기 포화가 섞여 있을 수 있어 "서버 한계" 로 해석하지 않는다. 해결책은 **별도 머신에서 k6 실행**(미수행).
- **증빙**: 각 실행의 `host.tsv`

## TS-105 — E2: 700ms 지연이 롤백이 아니라 승격으로 끝남 — readiness 프로브가 먼저 카나리를 막았다

**결론**: 카나리 파드 기동 직후 700ms 를 주입하면 파드가 **readiness 타임아웃(3s)** 으로 Ready 가 안 되고, 분석(AnalysisRun)은 Ready 이후에 시작되므로 지연이 해제된 뒤(+183.6s)의 정상 파드를 검사해 **통과·승격**했다(274.4s). 사전 문서의 "700ms → p95>1s 롤백" 가설은 **반증**, "300ms 는 롤백 안 됨" 가설도 반증(300ms 롤백 96.6s, 450ms 110.0s).

```mermaid
flowchart TD
  T["T0 지연 주입 (카나리 Running 직후)"] --> R{"readiness 3s 안에 응답?"}
  R -->|700ms: 아니오| N["Ready 안 됨 → 트래픽·분석 없음<br/>chaos 만료(+180s) 후 Ready → 분석 통과 → 승격"]
  R -->|450/300ms: 예| A["분석 프로브: 8회 중 2~3회 curl 3s 타임아웃<br/>error_percent 25~37 → Failed → abort"]
```

- 분석 실패 사유는 p95>1.0s 가 아니라 **curl 3초 타임아웃에 의한 non200**(`p95_seconds=3.000`) — 임계값 튜닝 대상이 아니라 오류율 규칙이 잡은 것이다.
- 목표 롤백 60초(주입 기준)는 **미달**(110.0s / 96.6s). 감지→완료 15.7s / 16.7s.
- **증빙**: `sre/reports/e2-canary-delay/` · [`README §7.4`](../../sre/reports/README.md)

**수정 (스크립트, 미실행)**: `measure-mttr.sh` 의 canary-delay 계열에 `--inject-when canary-ready|canary-running` 추가, **기본 `canary-ready`** (카나리 파드 `Ready=True` 확인 뒤 주입, 대기 상한 120s). `canary-running` 은 옛 동작. 주입 정책은 `target.txt` 의 `inject_when=` 로 남는다. 다음 라운드에서 700ms 가 정말 롤백되는지 재측정한다(결과는 아직 없음).

```mermaid
flowchart LR
  T[트리거 patch] --> P[카나리 파드 생성] --> RDY{Ready=True?}
  RDY -->|아니오| P
  RDY -->|예, 기본| I[지연 주입] --> AN[분석 프로브가 지연을 겪음]
```
- 검증: `--plan` 출력의 `주입시점 canary-ready`, Ready 게이트 jq 필터를 Ready=False/True 파드 2개 샘플로 시험 → `ready_gate=yes -> b`(Ready 파드만), `no -> a`(Running 즉시).

**재측정 (v2, 05:1x)**: `canary-ready` 주입으로 700ms 도 **롤백됨**(주입 후 10.1s, 분석 8/8 curl 2s 타임아웃, `run4-700ms`). 승격으로 끝나지 않았다. 다만 이는 readiness 경로를 우회한 시험이고, **지연이 기동 자체를 막는 경우(`canary-running`, progressDeadline 180s abort)는 이번에 재시험하지 않았다.**

## TS-106 — E2 롤백 뒤 Rollout 이 Degraded 로 남고 복구 스크립트가 거부함

**결론**: 자동 롤백(abort)된 Rollout 은 `Degraded` 이고 `drill.py restore` 가 "Healthy 가 아님" 으로 종료한다. `measure-mttr.sh` 는 그 거부를 기록만 해 **실험 후 Rollout 이 Degraded 로 남았다**. 수동으로 Deployment 템플릿의 `drill.ticketing/revision` 어노테이션을 제거하면 8초 만에 Healthy. (스크립트 수정은 이번에 하지 않음 — `drill.py` 는 sre 소유 아님.)
- 같은 결함: `measure-mttr.sh` 의 `kc argo rollouts ...` 는 플러그인 앞에 `--kubeconfig` 를 둬 실패 → `kubectl argo rollouts get ... --kubeconfig` 로 고쳤다. 지연 크기를 `DELAY_MS` 로 덮어쓸 수 있게 했다.
- **증빙**: `sre/reports/e2-canary-delay/run{2-450ms,3-300ms}/manual-restore.txt`

**수정**: `sre/scripts/rollout-restore.sh` 신설(drill.py 는 sre 소유가 아니라 그대로 두고 앞단에서 분기). `measure-mttr.sh` 가 이것을 호출한다. 실행 시 상태와 계획을 로그로 출력한다.

```mermaid
flowchart TD
  S[rollout 상태 조회] --> H{Healthy 이고 abort 아님?}
  H -->|예| D["drill.py restore (기존 경로)"]
  H -->|아니오: Degraded/abort| P["템플릿의 drill.ticketing/revision 제거 patch<br/>(수동 절차와 동일)"] --> W[Healthy 될 때까지 대기 180s] --> OK[완료 로그 / 실패 시 종료코드 1]
```
- 검증(읽기 전용): 현재 Healthy 에서 `--dry-run` → `계획: drill.py restore (Healthy 경로)`. kubectl 스텁으로 Degraded+abort+어노테이션 있음을 흉내내 `--dry-run` → `계획: 어노테이션 제거 patch 후 Healthy 대기 (abort/Degraded 경로)`. 실제 patch·Healthy 대기 경로는 클러스터에서 실행하지 않았다(다음 E2 에서 확인).

**첫 실전 (v2, 05:1x)**: `rollout-restore.sh` Degraded/abort 경로 **6/6 성공**(`restore_rc=0`, 6회 모두 Healthy 복귀). 소요 2s 5회, 1회 106s — 직전 정상 배포의 어노테이션이 stable 이라 제거 자체가 새 리비전의 정상 카나리가 된 경우(기대 동작). 실험 종료 시 Rollout Healthy.

## TS-107 — 시스템이 빨라지자 E4d·E5 의 "주입 시점" 이 부하 종료 뒤로 밀려 무효 실행이 생김

**결론**: 0.2.2 에서 60 VU 주문 구간이 12~13초로 줄어(0.2.0 은 수십 초) E4d `--at 12`(T0+12s) 는 부하 종료 직전에 주입돼 I3 잔차가 0 으로 나왔고(유효하지 않음), E5 는 `MAX_ATTEMPTS=20` 기본값 때문에 60x20=1,200건·25초에 끝나고 `measure-mttr.sh` 의 20초 정상 구간 뒤에 주입돼 부하 종료 후였다. **주입 시각을 부하 구간 안으로 옮겨 재실행**(E4d `--at 5`, E5 `MAX_ATTEMPTS=200` + `--chaos-at 0`)했다. 교훈: 처리량이 바뀌면 시나리오의 시간 상수도 재검증한다.
- **증빙**: `sre/reports/e4-redis-kill-v3/run*-d-600/` vs `*-at5/`, `e5-kafka-kill/run1-injected-after-load-end/` vs `run2-injected-under-load/`

**수정 (스크립트, 미실행)**: ① 주입을 **상태 기반**으로 — `e4d-run.sh` 기본 `--after-orders 50`(inventory_confirm_total 증가분), `run-load.sh --chaos-after-orders N`(기본 시간 기반 `--chaos-at` 은 유지). 트리거 timeout 이면 주입하지 않고 INVALID. ② 사전 검사: e4d 는 `VUS*BUYS < 2 x after-orders` 면 시작 전 중단. ③ **사후 자동 판정** `sre/scripts/injection-validity.py` — T0 가 k6 종료 뒤이거나 남은 부하 < 5s 면 `INVALID`(종료코드 3), `validity.txt`·`result.txt` 에 기록.

```mermaid
flowchart LR
  K[k6 시작] --> C{확정 주문 +N 건?}
  C -->|예| I[주입 T0]
  C -->|timeout| X[주입 안 함 → INVALID]
  I --> E[k6 종료] --> V{T0 가 부하 구간 안 & 남은 부하 ≥5s?}
  V -->|예| OK[VALID]
  V -->|아니오| BAD[INVALID]
```
- 검증(기존 실측 manifest 에 소급 적용, 사람 판정과 일치): E4d `run1-d-600` T0=k6+12.1s·남은 1.6s → **INVALID**, `run1-d-600-at5` +5.1s·8.0s → VALID, `run2-d-600` INVALID, `run2-d-600-at5` VALID; E5 `run1-injected-after-load-end` 종료 5.9s 뒤 → **INVALID**, `run2-injected-under-load` +22.8s·70.2s → VALID.

## TS-108 — Sentinel 승격 시간이 같은 조건에서 1.87s 와 24.15s 로 갈림

**결론**: E4d(`pod-failure` 45s) 승격 시각은 at5 2회 1.81/1.90s, T0+12s 2회 중 run1 1.87s·**run2 24.15s**(redis-1→redis-2). 원인 미규명(sentinel 폴링 지연이 아니라 `sentinel.tsv` 가 0.3s 간격으로 옛 master 를 계속 보고함 — 관측 범위까지). 24초 동안 쓰기가 막혔는지는 그 실행이 부하 종료 후라 측정 못 함.
- **증빙**: `sre/reports/e4-redis-kill-v3/run2-d-600/sentinel.tsv`

## TS-109 — HPA 연쇄 확장 검증 불충분: 게이트웨이 429 가 뒤쪽 서비스 CPU 를 70% 아래로 묶음

**결론**: 03(100→1000 RPS, 7.3분)에서 catalog 3→5, gateway 3→4 만 확장, inventory·order·queue·settlement·notification 은 확장 없음. 429 가 catalog 73,038 · 주문 8,621. 속도 제한(Nginx 100 r/s/IP·SCG RATE_*)을 풀지 않아 "연쇄" 는 **검증하지 못했다**. PDB 는 확장·축소 중 위반 없음(최소 disruptionsAllowed 1), 별도 Eviction 시험에서 첫 요청 201 · 두 번째 429(PDB 거절) 확인.
- **증빙**: `sre/reports/03-hpa-0.2.2/raw/snapshots/{hpa,pdb}.tsv`, `sre/reports/pdb-0.2.2/`

## TS-120 — Grafana CPU 500m 한도 고착(throttling 28~40%) 과 "미적용" 대시보드가 이미 반영돼 있던 일

**결론**: Grafana `grafana` 컨테이너 CPU limit 을 500m → 1000m 으로 올렸다(helm upgrade, 기존 릴리스 revision 확장). tk-red/tk-network 는 ConfigMap 이 이미 파일과 동일해 `apply` 가 무변경이었다.

```mermaid
flowchart LR
  A[11h 측정\nCPU max 0.500 = limit\nthrottled 기간 28~40%] --> B[limit 1000m\nhelm upgrade kube-prometheus-stack]
  B --> C[파드 재생성 3/3 Ready]
  C --> D[Grafana 는 persistence=false\n재생성 때 사이드카가 CM 에서 전부 재로드]
  D --> E[dashboard version=1 유지\n패널 수는 파일과 일치]
```

- **측정**(Prometheus, 11h): grafana 컨테이너 CPU 평균 0.146 core · p95 0.310 · **최대 0.500(=limit)**, `cfs_throttled_periods/periods` 1h 0.362 · 6h 0.404 · 11h 0.276. 메모리 working set 최대 340Mi / limit 384Mi(88%) — 이번엔 건드리지 않음(다음 후보).
- **대시보드**: Grafana DB 가 비영속이라 파드가 재생성되면 모든 대시보드가 version 1 로 다시 만들어진다. 따라서 "버전 증가"는 갱신 지표가 될 수 없고, 판정은 ConfigMap==파일 diff 와 패널 수(tk-red 15, tk-network 14)로 했다.
- **교훈**: 비영속 Grafana 에서는 대시보드 갱신 확인을 API version 이 아니라 CM-파일 diff 로 한다. 증빙: `docs/evidence/phase4/tempo/tempo-delete-pod-retest.*` (Tempo 재시험은 같은 날 수행).

## TS-110 — 재고 버킷 설계: 왜 16 버킷 · `SKIP LOCKED` · 호환 view/trigger

**결론**: 단일 `inventory_item` 행 UPDATE 직렬화(`Lock:transactionid`, 실측은 [TS-100](#ts-100--02-선착순-처리량이-오르지-않음-같은-재고-행-update-직렬화--재고-버킷화021로-해소-병목은-주문-db-풀로-이동))를 없애기 위해 재고를 K 개 행으로 쪼갰다. 총량 보장은 "버킷마다 자기 몫을 CHECK 로 지킨다 → Σcapacity = total 이 곧 하드 캡" 이라 PG 가 여전히 최종 권위다.

```mermaid
flowchart LR
  subgraph before["이전: 1행"]
    A1[confirm A] --> H[(inventory_item<br/>sold += q)]
    A2[confirm B] --> H
    A3[confirm C] --> H
  end
  subgraph after["이후: K=16 버킷"]
    B1[confirm A] --> K0[(bucket 0)]
    B2[confirm B] --> K1[(bucket 7)]
    B3[confirm C] --> K2[(bucket 12)]
  end
  before -. "행 잠금 대기 → 버킷 분산" .-> after
```

| 결정 | 이유 |
|---|---|
| **16 버킷** (`min(16, max(1, 재고))`) | 확정 동시도(서비스 파드 × 풀 ≈ 수십)보다 버킷이 많으면 충돌이 드물고, 더 늘려도 이득이 줄며 "남은 좌석이 버킷에 흩어져 큰 수량이 쪼개지는" 비용만 커진다. 재고가 16 미만이면 버킷 수 = 재고(빈 버킷 방지). 이 값은 **튜닝 전 기본값**이며 16 이 최적이라는 측정은 없다(`INVENTORY_BUCKETS` 로 조정). |
| **조건부 UPDATE + `FOR UPDATE SKIP LOCKED`** | 확정은 "남은 자리가 있는 버킷 중 지금 잠기지 않은 것" 을 집는다. 잠긴 버킷을 기다리지 않으므로 대기가 줄고(1단계), 자리 있는 버킷이 전부 잠겨 있으면 락을 쥐지 않은 채 하나를 기다리며(2단계, 데드락 없음), 수량이 한 버킷보다 크면 여러 버킷에 나눠 가져오고(3단계), 모든 버킷이 차면 거절(`CAPACITY_EXCEEDED`). 한도는 `CHECK (sold <= capacity)` 가 마지막 방어선. |
| **`reservation_allocation`** | 어느 버킷에서 몇 석을 가져왔는지 기록 → 취소(환불)는 **같은 버킷에 정확히 돌려준다**(수량이 버킷 하나보다 크면 여러 버킷에 분할). |
| **옛 테이블 → `inventory_item_legacy`, 같은 이름의 view + `INSTEAD OF UPDATE` trigger** | 롤링 배포 중 0.2.0 파드는 아직 `UPDATE inventory_item SET sold_quantity = sold_quantity + q` 를 보낸다. view 가 읽기를 유지하고 trigger 가 그 UPDATE 를 버킷으로 분배(한도 초과면 `check_violation`)하므로 신·구 혼재에서도 같은 좌석을 두 번 팔 수 없다. 복사 동안 `LOCK TABLE ... EXCLUSIVE` 로 쓰기를 막아 옛 UPDATE 가 유실되지 않게 했다. |
| expand/contract | 구 파드가 사라진 뒤 `V4` 에서 legacy 와 view·trigger 를 제거(아직 안 함). |

**검증(통합 테스트, 실제 PostgreSQL)**: 버킷 합 = total, 다수 스레드 동시 확정에서 Σsold = total 정확히, 일부 버킷이 가득 차면 다른 버킷으로 넘침 + 초과분 거절, 큰 수량 분할·취소 시 같은 버킷 복귀, 구 파드식 UPDATE 도 버킷으로 라우팅되고 한도 유지. 처리량 이득(`Lock:transactionid` 해소 전·후)은 실제 클러스터 측정이며 TS-100 을 본다 — 이 항목은 **설계 근거**이고 수치를 새로 주장하지 않는다.
- **한계**: 합계 조회(`inventory_item` view)는 `GROUP BY` 라 버킷 수만큼 읽는다(조회 빈도가 낮아 허용). 버킷 수를 바꾸는 재분배 도구는 없다(이벤트 생성 시점 고정).



## TS-112 — 재고 버킷 대기 경로 데드락(40P01): `FOR UPDATE ... ORDER BY rotation LIMIT 1` 이 행을 여러 개 잠근다

**결론**: TS-110 의 2단계("락을 쥐지 않은 채 하나를 기다리므로 데드락 없음")는 **틀린 서술**이었다. `ORDER BY (bucket_no + rot) % K LIMIT 1 FOR UPDATE` 는 PostgreSQL 에서 `LockRows` 가 `Limit` 아래에 있어, 정렬 순서대로 행을 **잠근 뒤** 재검사(`capacity - sold >= ?`)에서 탈락한 행의 잠금을 **계속 쥔 채** 다음 행으로 넘어간다. 호출자마다 `rot` 가 달라 잠금 순서가 엇갈리면 순환 대기가 생긴다. 근본 수정: 대기 경로를 "잠금 없는 후보 조회 + 단일 행 조건부 UPDATE" 로 바꿔 한 문장이 한 행만 기다리게 했다.

```mermaid
sequenceDiagram
  participant A as 확정 A (rot=3)
  participant B as 확정 B (rot=5)
  participant R as inventory_bucket
  Note over A,B: 남은 자리가 있는 버킷이 거의 없는 경합 상태
  A->>R: FOR UPDATE bucket 4 (획득)
  B->>R: FOR UPDATE bucket 6 (획득)
  A->>R: bucket 4 재검사 탈락 (잠금은 유지) -> bucket 6 대기
  B->>R: bucket 6 재검사 탈락 (잠금은 유지) -> bucket 4 대기
  R-->>B: ERROR 40P01 deadlock detected
  Note over A,B: 수정 후: 후보는 잠금 없이 SELECT, UPDATE ... WHERE bucket_no=? AND capacity-sold>=? 로 한 행만 대기
```

| 항목 | 실측 |
|---|---|
| 증상 | `InventoryConcurrencyIT.inflatedRedisCounterAfterFailover_...` 가 강제 재실행에서 1건 실패, `ERROR: deadlock detected ... while locking tuple in relation "inventory_bucket"` (SQL = 2단계 pick) |
| 재현 (수정 전) | 같은 시나리오(재고 10, 30 스레드 동시 확정) 40회 반복: **6/40 실패** (`rep-before.log`) |
| 재현 (수정 후) | 같은 40회 반복 + 매 회 `pg_stat_database.deadlocks` 증가 0 단언: **0/40 실패**, 3회 더 반복해도 각 41/41 통과 |
| 전체 | `./gradlew build integrationTest --rerun-tasks --no-build-cache`: 150 tests, 0 failures, BUILD SUCCESSFUL |
| prod 영향 확인(읽기 전용) | inventory-lock-service 파드 3개 로그 "deadlock/40P01" 0건; `pg-main-1/2/3` PG 로그 "deadlock detected" 0건; `pg_stat_database.deadlocks` 전 DB(inventory 포함) 0. 단 파드는 55~60분 전 기동분이라 이전 부하 구간의 증거는 아님 |

**변경**: `StockBuckets.allocate` 2단계를 `waitForOne`(잠금 없는 후보 SELECT → 단일 행 조건부 UPDATE, 재검사 실패면 다음 시도)로 교체, 1단계 `SKIP LOCKED` 는 유지. 안전망으로 `ReservationService.confirm` 의 DB 트랜잭션을 40P01/락 실패에 한해 최대 3회 재시도(`inventory.confirm.deadlock_retry` 카운터). 재시도는 근본 수정과 함께일 때만 의미가 있으며, 테스트는 PG 가 데드락을 **감지하지 않았음**을 직접 단언해 재시도가 원인을 가리지 못하게 했다.

- **한계**: 1단계 `SKIP LOCKED` 도 재검사 탈락 행의 잠금을 쥘 수 있다(대기하지 않으므로 단독으로는 데드락 불가). 이 잠금을 쥔 채 2·3단계에서 대기하면 이론상 순환이 남아 있어 재시도가 마지막 방어선이다. 40회 반복에서는 발생하지 않았으나 발생 확률 0 을 증명한 것은 아니다.

**0.2.5 prod 실측 (부하 02, 500 VU · 재고 1,000, 1회)** — 상세 `sre/reports/README.md` §9.2, 근거 `sre/reports/02-after-0.2.5/run1-500vu-1000/`

- `inventory_confirm_deadlock_retry_total`: 6개 inventory 파드(HPA 3→6) 모두 **시리즈 없음(증가 0, 재시도 0회)**. prod PG `pg_stat_database.deadlocks` inventory/orders/ledger = 0/0/0(부하 후). E4d ×2 후(각 단계) 도 0.
- 정합성 PASS(oversell 0 · duplicate 0 · ledger diff 0.00, I3 PASS, I10 201 1,000 = PAID 1,000). p95/p99 2,411/2,853ms · TPS 48.5 (0.2.4: 2,320/2,872 · 49.4) — 구분되지 않음.
- 한계: 0.2.4 에서 데드락이 났는지 측정한 적이 없어 "수정 전 대비 감소" 는 말할 수 없다. 부하 후 "deadlocks 전" 값은 직전 E4d 스냅샷(0)으로 대체(사전 스냅샷 명령 실패, `NOTE-snapshots.txt`). 표본 1.

## TS-095 — Gate 2 재검증 FAIL: prod nginx-exporter 사이드카(`1.5.1`) CRITICAL 1 / HIGH 44 → 공식 `1.5.3` 으로 교체

**결론**: `nginx/nginx-prometheus-exporter:1.5.1` 은 Go 1.25.3 stdlib(`CVE-2025-68121`, crypto/tls)을 품고 있어 Gate 2 의 유일한 FAIL 이었다. 직접 재빌드할 필요 없이 **공식 `1.5.3`(2026-08-14 릴리스, go1.26.6)** 이 이미 CRITICAL 0 이라 태그만 올렸다. 매니페스트만 변경, **prod 에는 적용하지 않았다**(SRE 실측 진행 중).

```mermaid
flowchart LR
  A["1.5.1 (2025-10, go1.25.3)\nC 1 / H 44"] -->|"레지스트리 조회"| B{"공식 상위 태그"}
  B -->|"1.5.4 (2026-12-04, 하루 전)"| X["2주 기준 미달 - 제외"]
  B -->|"1.5.3 (2026-08-14, go1.26.6)"| C["C 0 / H 8 - 채택"]
  C --> D["nginx_up 1 (로컬 stub_status)"]
  C --> E["prod 렌더에 1.5.3 확인 (미적용)"]
```

| 항목 | 실측 |
|---|---|
| 1.5.1 (linux/arm64, 호스트 Trivy) | Total 45 (CRITICAL 1, HIGH 44) |
| **1.5.3 (linux/arm64)** | **Total 8 (CRITICAL 0, HIGH 8)** — 전부 Go stdlib `CVE-2026-111943`류(수정 1.26.10/1.27.3), 상위 공식 빌드 대기 |
| 1.5.4 | 2026-12-04 릴리스(조회 시점 하루 전) — 2주 규칙으로 제외, 스캔 결과 요약 줄 미출력(미평가) |
| 1.5.3 digest | `sha256:85666e7fde7e253f1c6d978f9a961245df4c9cdb7677e1866d9bb28e8f9ee41d` |
| 호환성 | 인자 `--nginx.scrape-uri`, `--web.listen-address` 그대로 유효. 로컬 docker 로 nginx `stub_status` 에 붙여 `-u 10001 --read-only --cap-drop ALL` 로 실행: `nginx_up 1`, `nginx_connections_active 1`, `goversion="go1.26.6"` |
| 렌더 | `kubectl kustomize infra/k8s/overlays/prod` 에 `image: nginx/nginx-prometheus-exporter:1.5.3` |
| Gatekeeper | `:latest` 금지·필수 라벨·privileged 금지 3종뿐 — 레지스트리 허용목록 없음, `1.5.3` 은 모두 통과(정책 변경 불필요) |

- **재빌드(`secops/images/` 파생)를 안 한 이유**: 공식 태그가 CRITICAL 0 이라 파생 이미지는 유지 비용만 늘린다(TS-091 의 nginx-edge 는 공식에 수정판이 없어서 만들었다).
- **한계**: HIGH 8 은 남는다. dev 클러스터 임시 사이드카 검증은 생략(로컬 검증만). prod 반영은 edge-gateway 롤링이 필요하므로 SRE 실측 종료 후 메인 세션이 적용해야 한다. `observability/README.md` 56행은 아직 `1.5.1` 로 적혀 있다(타 에이전트 소유, 미수정).

## TS-121 — prod 쓰기 병목(Hikari 풀 6)을 풀면서 연결 예산을 다시 맞추다: `max_connections` 200 → 300, order 풀 6 → 15

**결론**: 풀만 키우면 TS-060/070 의 `too many connections` 가 재발한다. 그래서 풀 · 롤 한도 · 서버 한도 · 메모리를 한 번에 재계산했다. prod 만 바꿨고 base(dev 공유)는 풀 6 유지. **처리량 효과는 아직 측정하지 않았다**(부하 재측정은 별도).

```mermaid
flowchart LR
  A["병목: order 풀 6 x 파드 + 동기 복제 커밋 대기\n48.5 TPS / p95 2.4s"] --> B["풀 6 -> 15 (prod overlay 패치)"]
  B --> C["order_app connectionLimit 54 -> 135 = 9 x 15"]
  C --> D["primary 합 175 -> 256\n= 63+135+18+20+20"]
  D --> E["max_connections 200 -> 300\n256 + 예약 3 + 운영 ~8 = 267"]
  E --> F["메모리: PG limit 2Gi -> 3Gi (재시작 1회로 합침)"]
  G["synchronous_commit / ANY 1 동기 복제"] -.->|"변경 없음"| E
```

| 항목 | 이전 | 이후 | 근거 |
|---|---|---|---|
| `max_connections` | 200 | **300** | 필요 합 267 이라 300 으로 충분. 400 은 2~3Gi 한도에서 불필요한 위험 |
| order `DB_POOL_MAX` | 6 | **15** (prod 만) | 20 이면 9x20=180 → 합 301+11 > 300. 15 로 합 267, 여유 33 |
| order_app `connectionLimit` | 54 | **135** | (HPA max 8 + surge 1) x 15 |
| PG 파드 memory limit | 2Gi | **3Gi** (requests 1Gi 유지) | 아래 메모리 계산 |
| `synchronous_commit` / `synchronous` | on / ANY 1 | 변경 없음 | 데이터 안전성 유지 결정 |

메모리 계산: 적용 전 실측 pg-main-1..3 사용량 145/124/106Mi(연결 33개), 노드 prod-w1/w2/w3 메모리 52/33/56%(allocatable 약 11.5Gi). 최악 267 연결 x 약 4~6MB(유휴 백엔드 **추정치, 실측 아님**) = 1.1~1.6Gi + shared_buffers 512MB ≈ 1.6~2.1Gi → 2Gi 한도에 근접하므로 한도를 3Gi 로 올렸다. 노드 여유(워커당 약 4.5Gi 이상)로 수용 가능.

적용 실측:
- `kubectl diff -k infra/data-ha/overlays/prod` 는 위 3개 값만 변경으로 표시. 적용 후 CNPG 롤링: pg-main-3 → pg-main-2 → 스위치오버(pg-main-2 가 primary) → pg-main-1, 약 8분 후 `Cluster in healthy state`.
- `SHOW max_connections` = 300, `rolconnlimit` audit 20 / catalog 54 / inventory 63 / ledger 20 / **order 135**, `pg_stat_replication` 2대 `quorum`(ANY 1 의 정상 표기), `synchronous_commit` on, 파드 limits memory 3Gi.
- 앱: ArgoCD gitsnap 동기화 후 order-payment 3 파드 전부 `DB_POOL_MAX=15`, 7개 Deployment rollout 성공. 현재 order_app 연결 6(유휴).
- `infra/data-ha/scripts/verify.sh prod` RESULT PASS, `infra/k8s/scripts/smoke.sh prod` RESULT PASS.

남은 위험: 풀 15 x 최대 9 파드 = 135 가 찰 정도의 부하에서는 PG CPU(requests 500m)·동기 복제 지연이 새 병목이 될 수 있다(미측정). HPA max 를 바꾸면 정합표를 다시 계산해야 한다.

## TS-122 — verify.sh 의 Kafka 왕복 프로브가 DLQ 를 오염시켰다: 전용 토픽 `ops.verify.probe` 로 분리

**결론**: 프로브가 서비스 컨슈머가 구독하는 `order.paid` 에 평문 마커(`verify-gate1-<ts>-<pid>`)를 넣어, 컨슈머가 `malformed event envelope: Unrecognized token 'verify'` 로 `order.paid.dlq` 에 보냈다(sre 정합성 검사에서 DLQ +8 = 주문이 아니라 verify.sh 실행 횟수). 이제 프로브는 어떤 서비스도 구독하지 않는 `ops.verify.probe` 만 쓴다.

```mermaid
flowchart LR
  subgraph 이전
    V1["verify.sh"] -->|"평문 마커"| T1["order.paid"] --> C1["order/ledger 컨슈머"] -->|"envelope 파싱 실패"| D1["order.paid.dlq 증가"]
  end
  subgraph 이후
    V2["verify.sh"] -->|"평문 마커"| T2["ops.verify.probe\n(구독자 없음, 보존 1h)"]
  end
```

변경:
- `infra/data-ha/base/kafka/topics.yaml`: KafkaTopic `ops.verify.probe` (1 파티션, 보존 `retention.ms=3600000`, 라벨 `tier=probe`). 계약 §5 의 13개 토픽에는 포함되지 않는다(운영 프로브용 14번째, `verify.sh` 의 13/13 검사는 그대로).
- `infra/data-ha/overlays/prod/kustomization.yaml`: `tier=probe` 는 replicas 3 만 패치(브로커 1대 장애에도 프로브 통과, 파티션은 1 유지).
- `infra/data-ha/scripts/verify.sh`: 라운드트립 토픽을 `ops.verify.probe` 로, 체크 id 를 `kafka.roundtrip.probe` 로 변경.
- CiliumNetworkPolicy·ACL 영향: 없음. `kafka.yaml` 에 authorization/KafkaUser 가 없고(userOperator 미사용), 프로브는 브로커 파드 안에서 `localhost:9092` 로 실행되므로 네트워크 경로를 타지 않는다. `auto.create.topics.enable=false` 라 KafkaTopic CR 이 반드시 필요했다.

dev 실측 (`kubectl apply -k infra/data-ha/overlays/dev`, 변경은 신규 토픽뿐 — `kubectl diff` 로 사전 확인):
```
BEFORE  order.paid.dlq:0:24  payment.failed.dlq:0:0  ledger.posted.dlq:0:0  order.created.dlq:0:0  inventory.released.dlq:0:0
PASS kafka.topics: 13/13 present ...
PASS kafka.roundtrip.probe: produced and consumed verify-gate1-1796432951-6959 (partition 0 from offset 0)
PASS kafka.under-replicated-partitions: 0
RESULT PASS (dev)
AFTER   (5개 DLQ 끝 오프셋 동일 -> diff 0, DLQ 증분 0)
```
남은 일: prod 는 부하 측정이 끝난 뒤 `kubectl apply -k infra/data-ha/overlays/prod`(신규 KafkaTopic 1개만 추가) 후에만 새 verify.sh 가 동작한다. 그 전의 옛 verify.sh 는 DLQ 를 계속 오염시킨다. 이미 쌓인 prod DLQ 의 프로브 메시지는 그대로 남아 있다(보존 30일, 주문 유래 메시지와 `Unrecognized token 'verify'` 로 구분 가능).

## TS-123 — Redis `min-replicas-to-write 1` 매니페스트화와 dev 실측: 거절은 동작하고, 앱은 그것을 500 으로 노출한다

**결론**: `min-replicas-to-write 1` / `min-replicas-max-lag 10` 을 `redis-tuning` ConfigMap → init.sh → `redis.conf` 로 넣었다(롤링으로 적용, 런타임 `CONFIG SET` 아님). dev 에서 복제본 2개를 동시에 죽이면 마스터가 `NOREPLICAS` 로 쓰기를 거절함을 실측했다. 다만 inventory-lock-service 는 이를 **503 이 아니라 500 INTERNAL_ERROR** 로 낸다(코드 수정은 하지 않고 보고만). prod 적용은 하지 않았다.

```mermaid
flowchart LR
  A["복제본 0 접속"] --> B["master: SET / 쓰기 Lua -> -NOREPLICAS"]
  B --> C["Lettuce RedisCommandExecutionException"]
  C --> D["Spring RedisSystemException (비-Transient)"]
  D --> E["GlobalExceptionHandler.unexpected -> 500 INTERNAL_ERROR + log.error"]
  E --> F["order-payment InventoryClient: 5xx 재시도·서킷 대상(미실측)"]
```

변경: `infra/data-ha/base/redis/{kustomization.yaml,statefulset.yaml,scripts/init.sh}` (base 에 둬서 dev/staging/prod 모두 복제본 3 구성이라 동일 적용; init.sh 기본값은 0 = 옛 동작), 값은 `redis-tuning` 의 `min-replicas-to-write=1`, `min-replicas-max-lag=10`(제안 문서의 5 가 아니라 요청대로 10). prod 절차는 `infra/data-ha/redis-min-replicas.md` 하단.

dev 실측:
```
rollout: redis 2 -> 1 -> 0 순서 롤링 완료, 마스터 redis-1
CONFIG GET (redis-0/1/2 모두): min-replicas-to-write 1 / min-replicas-max-lag 10
복제본 2개 force delete 중 마스터 쓰기 폴링 (1초 간격 SET):
  10:12:10 OK connected_slaves:2
  10:12:11 OK connected_slaves:1
  10:12:11~15 NOREPLICAS Not enough good replicas to write.  (connected_slaves 0, 이후 1)
복구 후: connected_slaves:2, verify.sh dev RESULT PASS
```
앱 경로(inventory `POST /internal/inventory/reservations`, 재고 로드 후 같은 방식으로 복제본 kill): 14건 전부 `HTTP 500 {"code":"INTERNAL_ERROR"}`, 로그 `RedisSystemException: Error in execution`(`unhandled error`).
관찰: 재고가 없는 키(`STOCK_NOT_LOADED`)는 Lua 가 쓰기 전에 반환해 정상 404 로 돌아간다 — Redis 는 스크립트가 쓰기 명령을 실제 호출할 때 거절한다.
주의: 복제본을 `--force` 로 동시에 지우면 연결이 즉시 0 이 되어 거절이 바로 시작된다(ACK 지연 10초 대기 없음). 실제 고립(네트워크 분리)에서는 최대 max-lag 10초 동안 쓰기가 받아들여진 뒤 거절이 시작된다(미측정).

### 후속 (0.2.6): NOREPLICAS/READONLY 를 503 DEPENDENCY_UNAVAILABLE 로 매핑

**결론**: 공통 `GlobalExceptionHandler.unexpected` 가 예외 cause 체인 메시지에서 `NOREPLICAS`/`READONLY`/`MASTERDOWN`/`LOADING` 을 찾으면 **503 `DEPENDENCY_UNAVAILABLE` + WARN 한 줄**(스택 없음)로 답한다. Lua 경로(reserve)와 Redisson 락 경로(confirm/release)가 모두 같은 핸들러를 지난다. 코드: `services/common/.../web/GlobalExceptionHandler.java`. 주문 서비스는 코드 수정이 필요 없었다(아래).

```mermaid
flowchart LR
  A["Redis -NOREPLICAS / -READONLY"] --> B["Lettuce/Redisson 예외 (RedisSystemException 등으로 감싸짐)"]
  B --> C["unexpected(): cause 체인에 마커 있음?"]
  C -->|yes| D["503 DEPENDENCY_UNAVAILABLE + log.warn 1줄"]
  C -->|no| E["500 INTERNAL_ERROR + log.error(스택)"]
  D --> F["order-payment InventoryClient: UnavailableException -> 재시도 3회 · 서킷 · 멱등키 해제 후 503"]
```

- 테스트(먼저 작성해 수정 전 실패 확인): `RedisNoReplicasIT`(inventory, 실제 Redis 7.4 + PostgreSQL, 데이터를 쓴 뒤 `CONFIG SET min-replicas-to-write 1` 로 복제본 0 상태를 만들어 실제 `-NOREPLICAS` 응답 사용) — 수정 전 `reserve` 가 `500 INTERNAL_ERROR`, 수정 후 reserve/confirm/release(DELETE) 모두 503, 해제 후 같은 호출 성공. `RedisWriteRefusalTest`(오탐 방지 포함). `OrderIdempotencyIT` 2건 추가(reserve 503 -> 결제·주문 행 없음·키 재사용 가능 / confirm 503 -> 환불 1회·`payment.failed` 1건·PAID 아님·같은 키 재요청은 replay). 기존 IT 가 서킷 브레이커 상태를 공유해 연쇄 실패하는 것을 발견해 `@BeforeEach` 에서 `inventoryBreaker.reset()` 추가(단언 변경 없음).
- 주문 서비스 분석: inventory 의 503 은 `InventoryClient` 에서 `UnavailableException`(2xx/404/409 외 전부) -> reserve 는 재시도 3회(100ms) 후 `503 INVENTORY_UNAVAILABLE` + `Retry-After: 2` 이고 멱등 키를 해제해 같은 키로 재시도 가능. 결제는 reserve 성공 뒤에만 일어나므로 reserve 503 에서는 청구가 없다. confirm 503 은 NOREPLICAS 가 Lua 실행 전에 거절하므로 미적용이 보장되고, `statusOrNull`(읽기는 허용됨)이 RESERVED 를 주어 환불 + `payment.failed` 로 처리된다. 서킷은 10호출 이상·실패율 50% 에서 열려 10초간 즉시 503.
- 빌드: `./gradlew build integrationTest --rerun-tasks --no-build-cache` BUILD SUCCESSFUL, 실패 0(단위 54 · 통합 101 — `build/test-results` XML 합계).
- 이미지 0.2.6(7개) Trivy CRITICAL 0. dev overlay 만 0.2.6(prod 는 0.2.5 그대로).
- dev 실측(0.2.6): 복제본 2개 force delete 직후 reserve 3건 `503 DEPENDENCY_UNAVAILABLE`, confirm `503`(읽기 `GET` 은 200 RESERVED), 로그 `redis refused` 13 줄 · `unhandled error` 0. 복제본이 금방 복귀하므로 지속 구간은 마스터에 `CONFIG SET min-replicas-to-write 5`(복제본 2 < 5)로 만들었다: release/confirm(락 경로)/reserve 모두 503, 주문 API 는 같은 Idempotency-Key 로 2회 모두 `503 INVENTORY_UNAVAILABLE`+`Retry-After: 2`. 값을 1 로 되돌린 뒤 같은 키 주문 201, 보류 confirm 200. 깨끗한 이벤트(재고 10): 정상 3 + 장애 중 3(503) + 복구 후 같은 키 재시도 3 = PAID 6, `verify-invariants.sh --cluster dev` **PASS**(oversell 0, 중복결제 0, ledger diff 0.00, 보존 delta 0). 3개 복제본 `min-replicas-to-write` 1 로 복원 확인.
- 실수 기록: 첫 시도에서 `delete pod -l app=redis` 로 마스터까지 3개를 모두 지웠다(복제본만 지우려던 의도와 다름, dev). StatefulSet 이 복구했고 재시험했다. 또 스크립트로 직접 확정한 보류 예약(주문 없음) 때문에 그 이벤트의 verify 가 FAIL(I3/I4a/c/d/g)했다 — 시험 설계 산물이며 주문 경로만 쓴 이벤트는 PASS.
- 남은 위험: (1) 실제 네트워크 고립에서는 max-lag 10초 동안 쓰기가 수락된 뒤 거절이 시작된다(미측정). (2) 승격 직후 새 마스터의 수 초 `NOREPLICAS` 동안 503 이 나온다 — 클라이언트가 `Retry-After` 를 따라야 한다. (3) queue-service·catalog-search-service 도 같은 공통 핸들러를 쓰지만 이 경로의 IT 는 inventory 만 있다. (4) 대사/ Kafka 소비자(PaymentFailedConsumer)가 NOREPLICAS 중 release 에서 실패하면 재시도·DLQ 경로를 탄다(미측정).

## TS-124 — 읽기 한계는 백엔드가 아니라 edge-gateway: 2,000 RPS 에서 503 37%, 3,500 RPS 에서 OOMKilled

**결론**: 분산 생성기(파드 IP 분산, 429 0)로 조회 부하를 올리자 **1,000 RPS 는 통과(503 0.24%)하고 2,000 RPS 부터 실패**했다. 백엔드 catalog 의 서버측 p95 는 88~132ms 로 멀쩡했고, 게이트웨이 파드가 CPU limit(1 core)에 붙고 메모리 limit(768Mi)에서 OOMKilled 되며 서비스별 bulkhead 가 소진되어 `/fallback` 503 이 났다. **수정은 하지 않았다**(측정 단계; 제안만 기록).

```mermaid
flowchart LR
  G["부하 증가 (파드 IP 분산)"] --> H["edge-gateway CPU ~1.0 core/파드 (limit 1)"]
  H --> I["catalog bulkhead 가용 0"]
  I --> J["/fallback 503  (2,000 RPS: 113,338건)"]
  H --> K["메모리 705Mi 표본 · limit 768Mi"]
  K --> L["OOMKilled exit 137 (2,000: 1파드, 3,500: 3파드, 03: 2파드)"]
  M["HPA 3→6, desired 상승이 램프 후 60~90초"] --> H
```

증상(실측, `sre/reports/01-read-spike-distributed/`, `sre/reports/03-hpa-distributed/`):

| 목표 | 503 | dropped | 클라 p95 | 게이트웨이 OOMKilled |
|---|---|---|---|---|
| 1,000 | 390 / 164,065 (0.24%) | 619 | 474~510ms | 0 |
| 2,000 | 113,338 / 303,996 (37.3%) | 17,772 | 2.6s | 1 |
| 3,500 | 45,278 / 346,792 (13.1%), dropped 216,540(VU 고갈) | 216,540 | 9.5~10.1s | 3 |
| 03 최대 3,200 | 233,827 / 1,123,995 (20.8%) | 2,170 | 0.72~0.80s | 2 |

원인(근거): `top-pods.tsv` 게이트웨이 CPU 최대 858~1,266m(limit 1000m)·메모리 최대 705Mi(limit 768Mi), `gateway-cb.tsv` catalog bulkhead 가용 최소 0, `pods.tsv`/`kubectl describe` `lastState.terminated.reason=OOMKilled`. 백엔드: catalog CPU 최대 ~955m 이어도 서버 p95 88~132ms. HPA 는 목표 CPU 70%(requests 250m 기준)를 넘은 뒤 확장하고 확장된 파드가 Ready 가 되기까지 시간이 걸려, 램프 구간에 이미 bulkhead 가 찼다.

제안(미적용, 별도 승인·재측정 필요): 게이트웨이 메모리 limit·HPA max 상향, bulkhead 한도와 JVM 힙 설정 점검, 게이트웨이 scaleUp 정책 조정. 적용 후 같은 조건으로 재측정해야 효과를 말할 수 있다.

미해결/미측정: 1,000~2,000 사이의 한계 RPS, 5,000 RPS(OOM 연속으로 중단), 게이트웨이 단일 파드 처리량.

**후속 (2026-12-05 23:5x, 수정안 준비 — 클러스터 미적용)**: `infra/k8s/overlays/prod/kustomization.yaml` 에 게이트웨이 전용 패치를 추가했다. 공유 `app-jvm` 은 바꾸지 않았다.

| 항목 | 이전 | 수정안 | 근거 |
|---|---|---|---|
| 메모리 request / limit | 512Mi / 768Mi | 768Mi / 1Gi | 표본 최대 705Mi 가 limit 에 근접 |
| 힙 | MaxRAMPercentage=75 → 약 576Mi | 55 → 약 563Mi | 힙은 거의 유지하고 비힙 여유를 약 192Mi → 약 461Mi 로 늘림 (agent 2개 메타스페이스·Netty direct·스레드) |
| direct / code cache | 상한 없음 | MaxDirectMemorySize=128m, ReservedCodeCacheSize=96m | 비힙이 cgroup 한도를 넘지 않도록 상한 |
| CPU request / limit | 250m / 1 | 300m / 2 | 파드 CPU 858~1,266m 가 limit 1 에 붙음 |
| HPA max | 6 | 8 | |

검증: `kubectl kustomize` prod·dev 렌더 OK, prod `--dry-run=server` 에서 Gatekeeper 거부 없음. prod 는 ArgoCD `ticketing-prod` 가 Git 에서 동기화하므로, 반영하려면 커밋·푸시(또는 수동 apply)가 필요하다. **효과는 아직 측정하지 않았다.**

**후속 (2026-12-06 01:1x~01:35, 적용·재측정)** — 커밋 `422727e`·`TS-126` 수정 커밋을 푸시하고 gitsnap 스냅샷을 거쳐 ArgoCD `ticketing-prod` 에서 edge-gateway 만 수동 Sync 했다. 같은 조건(분산 25파드, PEAK 2,000, START 100, WARM 30/RAMP 60/HOLD 120, 시작 레플리카 catalog 3·gateway 3)으로 측정했다.

| 2,000 RPS | 503 | dropped | 파드 p95 중앙값 | 파드 p99 중앙값 | 게이트웨이 OOMKilled | 게이트웨이 파드 메모리 최대 |
|---|---|---|---|---|---|---|
| 이전 (limit 768Mi, 힙 75%) | 113,338 / 303,996 (37.28%) | 17,772 | 2,630.6 ms | 3,357.9 ms | 1 | 705Mi |
| v1: limit 1Gi, **힙 75% 그대로** (TS-126) | 76,445 / 316,155 (24.18%) | 5,599 | 5,863.3 ms | 13,810.4 ms | **2** (dmesg, java anon-rss 약 1,037MB) | 1,090Mi |
| **v2: limit 1Gi, 힙 55% 실제 적용** | **22,648 / 321,753 (7.04%)** | **0** | **1,097.1 ms** | **1,759.0 ms** | **0** | 701Mi |

```mermaid
flowchart LR
  A["이전<br/>503 37.3% · OOM 1"] --> B["v1 limit 1Gi<br/>힙 768Mi(75%)가 그대로<br/>503 24.2% · OOM 2 · p95 5.9s"]
  B -->|"TS-126: JDK_JAVA_OPTIONS 덮어쓰기"| C["v2 힙 564Mi<br/>503 7.0% · OOM 0 · p95 1.1s"]
  C --> D["다음 병목: catalog<br/>HPA max 8 도달 · CPU 166%/70%<br/>catalog bulkhead 가용 최소 0"]
```

- v2 에서 남은 503 은 게이트웨이의 catalog bulkhead 소진(`gateway-cb.tsv` 가용 최소 0) 때문이다. 시험 종료 시 catalog HPA 가 8/8(max), CPU 166%/70% 였다. 게이트웨이 CPU 는 파드 최대 1,663m(limit 2)다. 병목이 catalog 계층으로 옮겨 갔다.
- 원본: `sre/reports/01-read-spike-after-ts124/run-2000rps-25pods-heap75-effective/`(v1, `oom-dmesg.txt` 포함), `run-2000rps-25pods-v2/`, 콘솔 `run-2000*.console`. 각 조건 1회 실행.

## TS-125 — 02 쓰기: 풀 6→15 후에도 호스트 k6 는 49 TPS, 분산 생성기로는 87 TPS 이고 새 병목은 PG 커밋 대기

> **정정(2026-12-23)**: 아래의 "PG 커밋이 병목"이라는 결론은 틀렸다. 같은 PG 에 동기복제를 켠 채 `pgbench` 연결 120개로 재면 초당 3,150 커밋(평균 38 ms)이 나왔다([출력](../evidence/gate5-20261223/pgbench-prod.txt)). 운영 설정은 바꾸지 않았고 임시 DB 에서 쟀다. 대기 이벤트가 보인다는 것만으로 한계라고 판단한 것이 잘못이었다. 이어진 분석은 TS-135.

**결론**: 같은 시나리오(호스트 k6 · 500 VU · 재고 1,000)의 TPS 는 풀 6 일 때 48.5, 풀 15 일 때 **49.3 로 변화 없음**(주문 429 523건 = 호스트 단일 IP 제한). 분산 20 파드·800 VU·재고 20,000 에서는 **87.2 TPS(20,000 전량 PAID)**, 정합성 PASS. 이때 order-payment Hikari pending 최대 133, PG `IPC/SyncRep` 대기 최대 46 · `LWLock/WALWrite` 대기 최대 71, PG CPU 는 최대 1,123m/2 core 로 여유.

```mermaid
flowchart LR
  A["order-payment (Hikari 15/파드, 활성 최대 70)"] -->|"INSERT/UPDATE + COMMIT"| B["pg-main-2"]
  B --> C["WAL 쓰기 대기 LWLock/WALWrite"]
  B --> D["동기복제 ACK 대기 IPC/SyncRep (ANY 1)"]
  C & D --> E["커밋 직렬화 → 87 TPS 부근"]
  E --> F["Hikari pending 133 → 게이트웨이 orders bulkhead 소진 → 503 16,977"]
```

세부는 `sre/README.md` 12.1. 한계: 단일 실행, 재시도·bulkhead 503 이 섞인 값이고 동기복제 해제 대조는 하지 않았다(승인된 구성 유지). I9 는 실행 직전 기준선으로 판정(verify.sh 를 측정 중 실행하지 않음 — TS-122). 원본: `sre/reports/02-after-pool15/`.


## TS-126 — 이미지 `JDK_JAVA_OPTIONS` 가 매니페스트의 `JAVA_TOOL_OPTIONS` 힙 설정을 덮어씀 (7개 서비스 공통)

**결론**: `services/*/Dockerfile`(템플릿 `services/Dockerfile.template:57`)은 `ENV JDK_JAVA_OPTIONS="... -XX:MaxRAMPercentage=75.0 ..."` 를 둔다. JVM 은 `JAVA_TOOL_OPTIONS` 를 먼저 읽고, `java` 런처가 `JDK_JAVA_OPTIONS` 를 명령행 인자로 붙인다. 그래서 같은 플래그는 **`JDK_JAVA_OPTIONS` 가 이긴다**. 매니페스트(`app-jvm` 의 `JVM_BASE_OPTS` → `JAVA_TOOL_OPTIONS`)에서 힙 비율을 바꿔도 적용되지 않는다. TS-124 1차 수정(limit 1Gi + 55%)에서 실제 힙이 768Mi 가 됐고 게이트웨이가 다시 OOMKilled 됐다.

```mermaid
sequenceDiagram
  participant K as Pod env
  participant L as java 런처
  participant J as JVM
  K->>J: JAVA_TOOL_OPTIONS (MaxRAMPercentage=55) — 먼저 파싱
  K->>L: JDK_JAVA_OPTIONS (이미지 ENV, MaxRAMPercentage=75.0)
  L->>J: 명령행 인자로 추가 — 나중에 파싱되어 우선
  Note over J: MaxHeapSize = 805,306,368 (1Gi × 75%)
```

| 증거 | 값 |
|---|---|
| 같은 컨테이너에서 `java -XX:+PrintFlagsFinal -version` (수정 전) | `MaxHeapSize = 805306368 {ergonomic}`, `MaxDirectMemorySize = 134217728 {environment}` |
| PID 1 | `java -jar /app/app.jar` (`JAVA_TOOL_OPTIONS` 에는 55 가 들어 있음) |
| 노드 dmesg (prod-w1·w2, 16:18:39/51 UTC) | `Memory cgroup out of memory: Killed process (java) anon-rss:1037576kB` 외 1건 |
| 수정 후 (`JDK_JAVA_OPTIONS` 를 매니페스트에서 같은 이름으로 덮어씀) | `MaxHeapSize = 591396864` (564Mi), `MaxDirectMemorySize = 134217728 {command line}`, `ReservedCodeCacheSize = 100663296 {command line}` |

- 조치: prod 오버레이에서 **edge-gateway 만** `JDK_JAVA_OPTIONS` 를 덮어썼다(이미지의 egd·attach 플래그는 유지). 효과는 TS-124 후속 표의 v2 행에 있다.
- **영향 범위 (미조치)**: 나머지 6개 서비스도 같은 구조라서 `app-jvm` 의 `MaxRAMPercentage=75` 는 원래부터 이미지 값과 같았다. 지금까지는 결과가 같았지만, 앞으로 `app-jvm` 의 힙 플래그를 바꾸면 효과가 없다. 근본 수정(Dockerfile 에서 힙 플래그 제거 또는 `JAVA_TOOL_OPTIONS` 로 일원화)은 이미지를 다시 빌드해야 해서 하지 않았다.

**후속 (2026-12-06, 0.2.7 근본 수정)**: `services/Dockerfile.template` 에서 튜닝 플래그(G1·MaxRAMPercentage·HeapDump·ExitOnOOM)를 `JAVA_TOOL_OPTIONS` 기본값으로 옮겼다. `JDK_JAVA_OPTIONS` 에는 egd·attach 만 남겼다. 7개 서비스를 0.2.7 로 다시 빌드했다. 확인: dev catalog 파드에서 `MaxRAMPercentage = 70 {environment}`·`TieredStopAtLevel = 1`(dev 오버레이 값이 처음으로 실제 적용됨), prod 게이트웨이는 덮어쓰기 없이 `MaxHeapSize = 591396864`. 게이트웨이의 `JDK_JAVA_OPTIONS` 덮어쓰기 패치는 제거했다. 위 '영향 범위 (미조치)' 는 0.2.6 시점 기록이다.

## TS-127 — (작업자 실수) 3,500 RPS 재측정에서 생성기 메모리 limit 을 올려 prod 워커 3대에 노드 OOM, prod-w3 일시 NotReady

**결론**: TS-124 수정 뒤 3,500 RPS 를 다시 재려고 했다. 1차 시도는 k6 파드 2개가 limit 256Mi 에서 OOMKilled 되어 Job 이 BackoffLimitExceeded 로 끝났다(무효). 2차 시도에서 메인 세션이 `--mem-limit 448` 로 44파드를 띄웠다. 워커 노드 메모리 limit 합이 이미 150% 이상 초과 할당된 상태였고, 그 위에 생성기를 더 얹어 **노드 단위 SystemOOM** 이 났다. prod-w3 는 잠시 NotReady 가 됐고, 게이트웨이·order-payment 파드 1개씩이 재시작됐다(exit 143). **3,500 RPS 결과는 없다.**

```mermaid
flowchart LR
  A["k6 44파드 × limit 448Mi<br/>(합 19.25Gi, NS quota 20Gi 이내)"] --> B["워커 메모리 limit 합 이미 156~165%"]
  B --> C["노드 SystemOOM 13건 (victim 전부 k6)"]
  C --> D["prod-w3 NodeNotReady → TaintManagerEviction"]
  D --> E["Job BackoffLimitExceeded · 집계 요청 0<br/>게이트웨이·주문 파드 1개씩 재시작"]
```

| 항목 | 관측 |
|---|---|
| 노드 이벤트 | SystemOOM 13건(w1 5·w2 4·w3 4, victim 13건 모두 `k6`), `prod-w3 NodeNotReady` → `NodeReady` (`node-events.txt`) |
| 생성기 | Job `k6-20261206t015735` BackoffLimitExceeded. 스크립트는 `kubectl wait` 2400s 타임아웃까지 대기. 집계 요청 0 |
| 부수 피해 | `edge-gateway-...-9f5vl`, `order-payment-service-...-kjjz9` (둘 다 prod-w3) graceful shutdown 후 재시작, exit 143. data NS 재시작 0 |
| 사후 | `verify.sh prod` RESULT PASS, `smoke.sh prod` RESULT PASS |

- 교훈: NS ResourceQuota 안에 들어간다고 노드에 여유가 있는 것은 아니다. 생성기 메모리를 늘리려면 파드 수를 줄이거나, 노드 할당 가능 메모리에서 기존 limit 합을 뺀 값으로 상한을 계산해야 한다. 3,500 RPS 는 이 환경(한 호스트에서 생성기와 서버가 메모리를 나눠 씀)에서 생성기 자원이 모자라 재지 않았다.
- 원본: `sre/reports/01-read-spike-after-ts124/run-3500-INVALID-generator-oom.console`(1차), `run-3500.console`·`run-3500-INVALID-node-oom/`(2차).

## TS-128 — 읽기 다음 병목: catalog 파드당 약 800 rps 에서 CPU 1코어 포화, 신규 파드는 약 40초 동안 트래픽을 거의 못 받음

**결론**: TS-124/126 수정 뒤 2,000 RPS(v2)에서 남은 503 7.04% 의 원인은 catalog-search 계층이다. 캐시 적중률이 1.0 인데도 **파드 하나가 초당 약 800 요청에서 CPU 약 1코어**를 쓴다. 요청당 약 1ms 의 CPU 다. 또 HPA 가 늘린 파드는 생성 후 약 40초 동안 거의 요청을 받지 못했다. 원본 파드 3개 사이의 부하도 고르지 않았다.

```mermaid
flowchart LR
  A["2,000 RPS"] --> B["gateway catalog bulkhead"]
  B --> C["catalog 파드 3개<br/>최대 788 / 336 / 504 rps<br/>CPU 최대 797m (limit 1)"]
  C -->|"CPU 166%/70%"| D["HPA 3→8"]
  D --> E["신규 파드: 생성 후 약 40초 동안 0~17 rps<br/>(JVM 기동 + 워밍업 + 에이전트 2개)"]
  C --> F["bulkhead 가용 0 → /fallback 503"]
```

구간별 파드 요청률(rps, `server-req.tsv` 의 `http_server_requests_seconds_count` 차분, 시험 시작 기준):

| 경과 | 2gswb | 5qr8w | 7lx99 | 6hpw9 (신규) | g9rfw (신규) | tznmx (신규) |
|---|---|---|---|---|---|---|
| 121 s | 547 | 406 | 416 | — | — | — |
| 140 s | 788 | 336 | 504 | 생성 | 생성 | 생성 |
| 161 s | 792 | 296 | 452 | 0 | 0 | 0 |
| 181 s | 803 | 502 | 541 | 1 | 1 | 17 |
| 200 s | 634 | 632 | 437 | 62 | 65 | 165 |
| 239 s | 331 | 400 | 357 | 236 | 179 | 338 |

- 적중 경로 (`CacheAside.get` → `CatalogController`): Redis GET → `readTree`(엔트리 전체) → `readValue`(List 역직렬화) → Spring 이 응답을 다시 직렬화. 적중 요청마다 네트워크 왕복 1회와 JSON 변환 3회가 일어난다. 여기에 javaagent 2개(OTel·Scouter)의 요청당 계측 비용이 더해진다.
- 기존 파드 간 불균형(788 vs 336)의 원인은 **확인하지 않았다**. 게이트웨이 → catalog ClusterIP 연결이 keep-alive 로 고정되는 것은 가설이다.
- 조치(진행 중, 클러스터 정지 상태): 프로세스 내 L1 캐시를 두고 직렬화된 응답 바이트를 그대로 반환해 요청당 CPU 를 줄인다. 로컬 Docker `--cpus 1` 에서 전후 비교로 실측한다. prod 효과는 미측정이다.
- 원본: `sre/reports/01-read-spike-after-ts124/run-2000rps-25pods-v2/snapshots/{server-req,top-pods,hpa,gateway-cb}.tsv`.

**후속 (2026-12-06, 코드 수정 + 로컬 실측)**: `catalog-search-service` 에 프로세스 내 L1 캐시(`L1Cache`, TTL 1초 ±20%, 2,048 엔트리·32MiB 상한)를 넣었다. 적중 시 직렬화된 JSON 바이트를 그대로 반환한다. Redis 엔트리는 스트리밍 파서로 한 번만 읽고 `v` 를 원문 그대로 잘라 쓴다. XFetch·뮤텍스·네거티브 캐시·fallback 세마포어는 그대로다. 신선도는 기존 Redis TTL 60초에 최대 약 1.2초가 더해진다.

| 로컬 `--cpus 1`, 에이전트 2개 부착, 목록 API (15,467 B, 이벤트 100개) | 수정 전 | 수정 후 |
|---|---|---|
| 요청당 CPU | 0.29~0.33 ms | 0.11~0.12 ms |
| 3,000 RPS p95 | 239 ms | 1.0 ms |
| 4,000 RPS 제공 시 달성 RPS / p95 | 3,051~3,393 / 1,339~1,895 ms | 4,000 / 1.3 ms |
| p95 < 50 ms 최대 RPS (측정 격자 기준) | 약 2,500 | 약 6,000 (8,000 에서 78 ms) |
| 상세 API 1,000 RPS (539 B) | CPU 0.23~0.27 | 0.22~0.29 (차이 없음) |

- 테스트: 단위 5 → 12, 통합(`CacheStampedeIT`) 2 → 6, 실패 0. 응답 본문은 목록·상세·404 모두 전후 바이트 동일(`cmp`). 다만 응답이 chunked 에서 `Content-Length` 로 바뀌었고, Redis 적중 경로의 가격 표기가 `220000.0` 에서 미스 경로와 같은 `220000.00` 으로 통일됐다.
- 메트릭: `catalog_cache_total{result="hit"}` 는 "DB 없이 응답" 의미를 유지한다(L1 포함). L1 몫은 별도 `catalog_cache_l1_total{result="hit"}` 이다.
- 한계: 로컬 Docker 단일 호스트, 2회 부분 반복, 에이전트의 export 비용 제외. 로컬 수정 전 값(0.30 ms)이 prod 관측(약 1 ms)보다 작아서 **prod 에서 얼마나 줄지는 배포 후 재측정해야 안다.**
- 원본: `sre/reports/catalog-l1-local-20261206/` (README, `raw/`, `raw-run2/`).

## TS-129 — catalog L1 캐시(0.2.7)는 prod 에서 효과 없음: 응답이 376 B 라 가설이 틀렸다 → 서브에이전트 토론으로 방향 재설정

**결론**: 0.2.7 을 prod 에 배포하고 2,000 RPS 를 다시 쟀다. 503 은 13.84%(직전 7.04%)였고 catalog CPU/요청은 약 1.2 ms 로 그대로였다. L1 은 정상 동작했지만(적중의 97%), prod 목록 응답이 **376 B** 라 TS-128 의 "JSON 변환 비용" 가설은 prod 에 해당하지 않았다. 메인 세션의 가설 오류다. 로컬 벤치는 15 KB 응답으로 쟀고 prod 응답 크기를 확인하지 않았다.

막힌 지점이라 사용자 지시대로 **서브에이전트 토론**을 열었다. backend·observability·infra 가 각자 안을 내고(1라운드), 서로의 안에 반론했다(2라운드).

```mermaid
flowchart TD
  E["공유 증거<br/>ts129-evidence.md"] --> B["backend: 에이전트 2개가 고정 ~1 ms<br/>+ 레이트리미터 Redis 왕복 · nginx 로그"]
  E --> O["observability: 텔레메트리는 15~35%<br/>지배적 아님 (추정)"]
  E --> I["infra: 램프 시작 용량 3+3 부족<br/>+ 연결 고정으로 새 파드에 트래픽 없음"]
  B & O & I --> R2["2라운드: 서로 인정·수정<br/>(스로틀링 실측 gw 0~9%, catalog 최대 53%)"]
  R2 --> D["결론: 추정뿐이므로 dev A/B 로 CPU/요청 분해<br/>→ 잡음 폭 넘는 것만 prod 적용<br/>용량은 min 4+4 + 풀 max-life-time 60s"]
```

| 쟁점 | 1라운드 | 2라운드 결과 |
|---|---|---|
| 에이전트 비용 비중 | backend "약 1 ms" vs observability "< 0.4 ms" | 둘 다 추정임을 인정 → A/B 로 결정 |
| 게이트웨이 CFS 스로틀링 | infra 2순위 원인 | 실측 0~9% → 철회 |
| 용량 대책 | infra min 6+6 | 노드 메모리에 안 맞음 → min 4+4, scaleUp 가속, catalog requests 500m·목표 50% |
| 경로별 샘플링 | observability 제안 | javaagent env 만으로 불가 → 전역 5%, 주문 trace 검증은 100% 에서 재실행 |

- 기록: `docs/reports/debates/ts129-{evidence,round1,round2-decision}.md`. 측정: `sre/reports/01-read-spike-0.2.7/`.
- dev A/B 결과(`sre/reports/ts129-dev-ab-20261206/`): 에이전트 2개를 끄면 CPU/요청이 catalog −40.5%·gateway −25.7%, OTel 만 남기면 catalog −31.9%. 샘플링 5%(−3.5%/+4.5%), nginx 로그 끄기(−4~8%), 히스토그램 끄기(−1~2%)는 기준(15%) 미달. 기준선 3회의 잡음은 catalog 0.009·gateway 0.068 ms/req.
- prod 적용 후(`sre/reports/01-read-spike-ts129/`): 2,000 RPS 503 0~53건(0.00~0.02%), p95 81~105 ms. 12-05 와 옵션까지 같은 실행은 503 0건·p95 90.2 ms. 3,500 RPS 는 503 7.71%.
- **근거의 한계 (gate-verifier 지적)**: Scouter 제외의 dev 근거는 catalog 에서만 기준을 넘는다(OTel 만: −31.9%). 게이트웨이는 OTel 만 남겼을 때 −9.4% 로 기준(15%) 미달이다. −25.7% 는 두 에이전트를 모두 껐을 때 값이다. 즉 게이트웨이에서 Scouter 를 뺀 효과는 dev 에서 입증되지 않았고, prod 개선은 함께 적용한 용량·연결 변경과 섞여 있다.
- 토론이 기각한 것: 게이트웨이 CFS 스로틀링 원인설(실측 0~9%), 샘플링 비율 낮추기(효과 없음 — 비용은 export 가 아니라 계측 자체), 최소 6+6 파드(메모리 부족).
- 남은 것: p95 < 50 ms 목표 미달. 묶어서 적용한 4개 변경의 개별 기여는 prod 에서 분리하지 않았다. gateway·catalog 는 Scouter XLog 가 없다.

## TS-130 — (작업자 실수) 분산 생성기를 12-05 기준 실행의 `--set` 옵션 없이 돌림: 03 에서 prod-w2 노드 OOM 9건 재발, 01 재측정들의 "같은 조건" 표기는 부정확

**결론**: 메인 세션이 12-06 의 모든 `loadgen.sh run` 을 `--div` 만 주고 실행했다. 12-05 기준 실행은 `--set PRE_VUS=20 MAX_VUS=150`(01), 그리고 `STEP_S=120 COOL_S=300 MIX_ORDER_PCT=1 MIX_QUEUE_PCT=2 POOL=20`(03)을 함께 줬다. 옵션이 빠지면 k6 스크립트 기본값이 적용된다. 01 은 VU 200/2,000, 03 은 VU 300/3,000·주문 10%·STEP 90초다.

```mermaid
flowchart LR
  A["--set 누락"] --> B["01: 파드당 VU 200 사전할당 / 상한 2,000<br/>(기준: 20 / 150)"]
  A --> C["03: VU 300 / 3,000 · 주문 10% · POOL 100<br/>(기준: 20 / 150 · 1% · 20)"]
  B --> D["서버가 느려지면 VU 가 쌓여 k6 메모리 급증<br/>→ TS-127 의 k6 OOM (가능성 높음, 재현 확인 안 함)"]
  C --> E["12:58 prod-w2 SystemOOM 9건 (k6 8 · alloy 1)<br/>Job 실패 · 집계 0 · 2400초 대기"]
```

| 영향 | 내용 |
|---|---|
| 03 1차 (12:56) | **무효**. prod-w2 SystemOOM 9건, alloy-metrics OOMKilled 1회. 노드 NotReady 없음, data NS 재시작 없음. 사후 `verify.sh`·`smoke.sh` PASS |
| 정합성 | 초과판매 0·중복결제 0·ledger diff 0.00. 다만 **I5f FAIL — `IN_PROGRESS` 로 남은 멱등키 6건**(40분 뒤에도 그대로). 요청이 중간에 끊기면 남는 known-limitations 4(정리 작업 없음)가 실제로 발생한 사례다 |
| 01 재측정 (TS-124 v1·v2, 0.2.7, TS-129 a·b·c, 3,500) | 시간 구성(WARM 30·RAMP 60·HOLD 120)은 기본값이 같아 부하 곡선은 동일하다. VU 상한만 다르다. 기준 실행은 VU 150 에서 막혀 초과분을 `dropped_iterations` 로 버렸고(12-05: 17,772), 12-06 실행은 버리지 않고 서버에 그대로 보냈다. 12-06 쪽이 더 가혹한 조건이라 개선 폭이 부풀려지지는 않았다. 그래도 "같은 조건"이라는 표기는 틀렸다 → 같은 옵션으로 1회 재측정해 보강한다 |
| TS-127 재해석 | 3,500 RPS 에서 k6 가 256Mi 를 넘긴 것은 VU 200/2,000 기본값 때문일 가능성이 높다. 12-06 12:43 의 3,500 RPS 는 서버가 빨라져 같은 기본값으로도 통과했다 |

- 놓친 지점: `loadgen.sh plan` 출력의 `공통:` 줄이 비어 있었는데 확인하지 않고 실행했다. TS-127 뒤에도 "생성기 메모리 = VU 수" 라는 연결을 따져 보지 않았다.
- 재발 방지: 실행 전 `plan` 의 `공통:` 줄을 기준 실행의 `manifest.json` `per_pod_env` 와 대조한다. Job 실패 감시(15초 주기)를 붙여 실패 시 즉시 중단한다(2400초 대기 제거).
- 원본: `sre/reports/03-hpa-ts129/run1-INVALID-default-vus/`.

## TS-131 — 결제 금액을 클라이언트가 정한다

**결론**: 주문 서비스가 요청의 `amount` 를 검증 없이 결제했다. 예약 요청에 금액을 실어 재고 서비스가 단가 × 수량과 비교하게 고쳤다. 잘못된 금액 4종이 모두 422 로 거절됐고 재고·결제는 변하지 않았다.

- **원인**: 가격이 카탈로그 DB 에만 있고 쓰기 경로 어디에서도 참조하지 않았다. 주문·결제·원장이 같은 틀린 값을 쓰므로 대사로도 드러나지 않는다.
- **수정**: `item_price` 테이블과 `ItemPrices`(재고), `PriceRejectedException`(주문). 설계와 배포 주의점은 [한계 12](../known-limitations.md#l12).
- **검증 중 겪은 일**: 검증 환경에서 주문이 계속 404 였다. 컨테이너를 다시 만들며 주문·재고의 IP 가 바뀌었는데 게이트웨이가 이전 주소로 계속 보낸 것이었고, 게이트웨이 재시작으로 해소됐다. 코드 결함은 아니다. 또 첫 테스트 실행은 JDK 21 경로를 빠뜨려 5초 만에 실패했는데 명령에 붙인 `|| true` 가 실패를 가렸다.
- **증빙**: [`docs/evidence/price-xff-20261222/`](../evidence/price-xff-20261222/orders.txt)

## TS-132 — `X-Forwarded-For` 위조로 IP 기준 요청 제한을 우회할 수 있다

**결론**: 게이트웨이는 헤더의 첫 값을 제한 키로 쓰는데 K8s Nginx 는 클라이언트 값 뒤에 덧붙였다. `$remote_addr` 로 덮어쓰게 고쳤다. 위조 요청 30건 중 429 가 0건에서 25건이 됐다(시험용 제한 1 r/s · burst 5).

- **원인**: 로컬 Nginx 설정만 덮어쓰기였고 K8s 설정과 달랐다. 2026-12-04 사전 분석 P2(`sre/README.md`)에서 후보로 적었지만 고치지 않았다.
- **영향**: k6 `XFF_SPREAD` 는 더 이상 효과가 없다. 상세: [한계 13](../known-limitations.md#l13).
- **증빙**: [`rate-limit.txt`](../evidence/price-xff-20261222/rate-limit.txt)

## TS-133 — 고정된 이미지도 시간이 지나면 CRITICAL 이 된다 (CVE-2026-118028)

**결론**: prod 배포 전 스캔에서 CRITICAL 1건이 나왔다. 이번 변경 때문이 아니라 prod 에서 도는 0.2.7 의 6개 서비스에도 있었다(게이트웨이는 해당 없음). Tomcat 을 11.0.27 → 11.0.29 로 올려 0.2.9 에서 0건이 됐다.

- **원인**: 12-06 스캔에는 없던 항목이 이후 취약점 DB 에 들어왔다. Spring Boot 4.0.10 이 관리하는 Tomcat 이 11.0.27 이라 `services/build.gradle.kts` 에서 버전을 직접 지정했다. 실제 악용 가능성은 분석하지 않았다.
- **남은 것**: HIGH 5(glibc·shadow, OS 패키지)는 베이스 이미지 갱신이 필요하다.
- **증빙**: [`trivy-0.2.9.txt`](../evidence/price-xff-20261222/trivy-0.2.9.txt)

## TS-134 — 배포·재시작할 때마다 일부 조회가 503

**결론**: 종료되는 파드로 이어진 게이트웨이 연결이 남아 배포 때마다 조회가 실패했다. 파드 종료를 15초 늦추고(`preStop`) 게이트웨이 연결 수명을 10초로 줄이자 dev 에서 28/290 → **0/820**, prod 전체 재시작 중 **0/1,831** 이 됐다.

```mermaid
flowchart LR
  A["배포: 옛 파드 종료"] --> B["게이트웨이가 옛 파드로<br/>이어진 연결을 재사용"]
  B --> C["즉시 또는 5초 뒤 503"]
  D["preStop 15초<br/>옛 파드가 계속 응답"] --> E["그 사이 연결 수명 10초가<br/>먼저 끝나 새 파드로 이동"]
  E --> F["503 없음"]
  style C fill:#fadbd8,stroke:#c0392b
  style F fill:#d5f5e3,stroke:#1e8449
```

| 조건 (카탈로그 2회 재시작, 초당 약 15건 조회) | 503 / 전체 |
|---|---|
| dev 수정 전 | 28 / 290 |
| dev `preStop` 10초만 | 13 / 534 |
| dev `preStop` 15초 + 연결 수명 10초 | 0 / 813 |
| dev 7개 서비스 적용, 게이트웨이까지 함께 재시작 | 0 / 820 |
| prod 0.2.9 배포 중(수정 전, 1초 간격) | 5 / 120 |
| prod 수정 후 카탈로그·게이트웨이 전체 재시작 | **0 / 1,831** |

- **발견**: dev 0.2.9 배포 직후 스모크가 카탈로그 503 으로 FAIL 했고, prod 배포 중 조회에서도 파드 종료 시각과 503 이 겹쳤다.
- **수정**: `infra/k8s/base/*/deployment.yaml` 에 `preStop.sleep 15`, 게이트웨이에 연결 수명 10초·유휴 5초. prod overlay 의 60초·20초(TS-129)는 이 값으로 대체했다.
- **남은 것**: 원인은 설정별 결과로 좁힌 것이며 패킷으로 확인하지 않았다. 연결 수명을 줄인 뒤 2,000 RPS 응답 시간은 다시 재지 않았다. 주문(POST) 경로는 같은 방법으로 재지 않았다.
- **증빙**: [`graceful-drain-20261222/`](../evidence/graceful-drain-20261222/)

## TS-135 — 쓰기가 10초씩 멈춘다: 게이트웨이 차단기가 느린 성공을 장애로 셌다

**결론**: 주문이 몰리면 정상 처리에도 3초가 넘게 걸린다. 게이트웨이 차단기는 이를 장애로 세고 10초 동안 모든 주문을 503 으로 막았다. 기준을 주문만 10초로 바꾸자 멈춤이 사라졌다. 다른 수정까지 합쳐 138.9 → **192.7 / 238.8 TPS** 가 됐지만 목표 500 TPS 에는 **미달**이다.

```mermaid
flowchart LR
  A["주문 급증"] --> B["성공하지만 3초 초과"]
  B --> C["차단기가 장애로 집계"]
  C --> D["10초간 전부 503"]
  D --> E["재시도가 한꺼번에 몰림"] --> B
  B -. "수정: 주문은 10초 기준" .-> F["멈춤 없음<br/>503 약 1%"]
  style D fill:#fadbd8,stroke:#c0392b
  style F fill:#d5f5e3,stroke:#1e8449
```

- **증거**: step1·step2 네 실행을 합쳐 차단기의 실패 호출은 0건인데 거절은 28,469건이었다([지표](../evidence/gate5-20261223/breaker-not-permitted.txt)).

| 함께 고친 것 | 이유 |
|---|---|
| 주문·재고 Tomcat 스레드 48, HPA 최소 6파드 | 파드당 동시 작업을 줄이고 급증 전에 파드를 준비 |
| 재고 호출용 HTTP 클라이언트를 가상 스레드·HTTP/1.1 로 | 80초에 스레드 3,125개가 새로 생겼다. 호출마다 만드는 구조로 추정했고, 수정 뒤 스레드 수는 다시 세지 않았다 |
| 멱등키 선점과 Outbox 발송 표시는 복제를 기다리지 않음 | 선점은 뒤따르는 결제 의도 커밋(동기)이 함께 보장하고, 발송 표시는 잃으면 다시 보낸다 |
| 게이트웨이 동시 처리 200, 재고 버킷 128 | 대기 자리 부족과 같은 행 경합 완화 |

- **잘못 짚은 것 두 번**: 처음에는 재고 행 잠금, 다음에는 쿼터와 연결 수를 병목으로 봤다. 쿼터를 풀고 재자 오히려 109.8 / 120.1 TPS 였다.
- **남은 한계**: 당시에는 다음 병목을 확정하지 못했고, 뒤에 맥 호스트 CPU 로 확정했다([TS-140](#ts-140--쓰기-병목은-맥-호스트의-cpu-다)). 프로파일링을 켠 실행에서 JFR 이 본 노드 CPU 는 대부분 97~99% 였다([요약](../evidence/gate5-20261223/jfr-summary.txt)). 그러나 같은 실행의 `kubectl top` 은 워커 최대 81%, 가장 빨랐던 실행은 최대 76~78% 라 두 지표가 어긋난다. OTel 과 Scouter 가 표본의 상당 부분에 나왔지만, Scouter 를 뺀 비교(191.4 / 278.6)는 켠 상태와 범위가 겹쳐 효과를 판단하지 못했다. 그래서 유지했다.
- **읽기 쪽 변경**: Nginx 에 1초 캐시를 두어 5,000 RPS 를 실패 없이 처리했다. 대가는 [한계 14](../known-limitations.md#l14).
- **증빙**: [`02-write-0.2.13/`](../../sre/reports/02-write-0.2.13/README.md) · [`01-read-spike-edge-cache/`](../../sre/reports/01-read-spike-edge-cache/README.md)

## TS-136 — HPA 가 늘리려 해도 쿼터에 막힌다

**결론**: 부하 중 HPA 는 주문·재고를 8개로 늘리라고 했지만 네임스페이스 쿼터가 막아 3개에 머물렀다. 쿼터와 DB 연결 한도를 함께 올려 8개까지 늘어나는 것을 확인했다.

| 항목 | 이전 | 이후 |
|---|---|---|
| prod `ticketing` requests (CPU / 메모리) | 10 / 16Gi | 13 / 20Gi |
| prod `ticketing` limits (CPU / 메모리) | 40 / 28Gi | 56 / 40Gi |
| 재고 DB 연결 한도 | 63 | 135 |
| PG `max_connections` | 300 | 400 |

- **발견**: 이벤트에 `exceeded quota` 가 반복됐다([원본](../../sre/reports/02-write-0.2.13/before-0.2.9/quota-events.txt)). 이전 HPA 측정이 부분 확장에 그친 이유 중 하나였을 가능성이 높다.
- **재발 방지**: HPA 최대값을 바꿀 때 쿼터와 DB 연결 예산을 같이 계산한다.
- **주의**: 쿼터를 푸는 것만으로 TPS 는 오르지 않았다(TS-135).

## TS-137 — 베이스 이미지를 올려도 HIGH 가 남는다

**결론**: 베이스 이미지를 `eclipse-temurin:21.0.13.1_2` 로 올리자 glibc 취약점(CVE-2026-136270)은 사라졌지만 `login`·`passwd`(CVE-2026-150246)가 이미지마다 2건씩 남아 파이프라인이 0.2.10 을 막았다. 두 패키지만 빌드 때 갱신해 0.2.11 부터 7개 이미지 모두 **HIGH 0 · CRITICAL 0** 이다.

- **대가**: 빌드 시점의 OS 저장소에 따라 패키지 버전이 달라질 수 있어 완전히 같은 이미지를 다시 만드는 것은 보장되지 않는다. 베이스 이미지에 수정본이 들어오면 이 줄을 지운다.
- **증빙**: [실패한 0.2.10](../evidence/gate5-20261223/pipeline-0.2.10-FAIL/) · [0.2.11](../evidence/gate5-20261223/pipeline-0.2.11/)

---

## TS-138 — prod 메트릭 수집기가 OOM 으로 계속 재시작한다

**결론**: prod 의 `alloy-metrics` 가 메모리 한도 384Mi 를 넘겨 OOMKilled 로 64회 재시작했다. 한도를 768Mi 로 올리자 안정됐다. 재시작하는 동안 **prod 메트릭 일부가 비었을 수 있다.**

```mermaid
flowchart LR
  A["alloy-metrics<br/>한도 384Mi"] --> B["OOMKilled<br/>CrashLoopBackOff 64회"] --> C["prod 메트릭 공백 가능"]
  A -->|"768Mi"| D["Running, 재시작 0"]
```

- **발견**: Gate 5 재검증 중 `gate-verifier` 가 파드 상태에서 찾았다. 알림으로 안 것이 아니다.
- **원인**: 직접 원인은 메모리 한도 초과다. 부하 시험으로 늘어난 수집량 때문으로 추정하지만 확인하지 않았다.
- **수정**: `observability/workload/alloy-metrics-values.yaml` 의 한도를 768Mi 로 올려 prod 와 dev 에 적용했다. 적용 직후 prod 사용량은 397Mi 로 옛 한도보다 컸다.
- **영향**: 부하·장애 시험의 TPS, RPS, 복구 시간은 k6 와 프로브 원본에서 계산해 이 공백과 무관하다.
- **증빙**: [`alloy-metrics-after.txt`](../evidence/gate5-20261223/alloy-metrics-after.txt)

---

## TS-139 — 확정 예약이 Redis 를 가득 채워 주문이 무너진다

**결론**: 재고 서비스가 확정된 예약을 Redis 에 24시간 보관했다. 약 47만 건에서 상한 400MB 가 찼고, 쓰기가 거절되며 주문 4,808건이 환불됐다. 보관을 **10분**으로 줄이고(재고 0.2.12, 보완 0.2.13 · 0.2.14) 메모리 경보를 추가했다. 초과판매와 중복결제는 없었다.

```mermaid
flowchart LR
  A["확정 1건 = 약 0.8KB<br/>24시간 보관"] --> B["약 47만 건<br/>400MB 도달"]
  B --> C["noeviction<br/>쓰기 거절 85,055회"]
  C --> D["확정 실패 → 환불 4,808건"]
  C --> E["보상 처리도 실패 → DLQ 92건<br/>좌석 57개가 팔린 채 남음"]
  B -. "보관 10분" .-> F["5회 연속 시험 뒤 29.7MB"]
  style C fill:#fadbd8,stroke:#c0392b
  style F fill:#d5f5e3,stroke:#1e8449
```

- **발견**: 하루에 쓰기 시험을 20회 넘게 돌리던 중 초당 270~345건에서 갑자기 0 에 가까워졌다. DB 와 Redis 프로세스는 정상이었다. 재고 로그에는 Redisson 의 디코딩 오류만 남아 원인이 드러나지 않았고, Redis 의 `errorstat_OOM` 으로 확인했다.
- **왜 심각한가**: 목표인 500 TPS 라면 약 15분이면 가득 찬다(추정: 400MB ÷ 0.8KB ÷ 500).
- **수정**: `INVENTORY_CONFIRMED_RETENTION` 기본값 10분. 기록이 만료된 뒤 확정 요청이 다시 오면 PostgreSQL 을 보고 성공으로 답한다. 보상 취소는 원래 DB 로 처리된다. 이 순서를 재현하는 통합 테스트를 추가했다.
- **복구**: 오늘 부하 시험 이벤트의 확정 기록만 만료시켜 397MB → 13.9MB 로 비우고, DLQ 의 92건을 재시도 토픽으로 다시 넣었다. 좌석 불일치가 57 → 0, 보존 차이가 -59 → 0 이 됐다. 멱등 처리라 다시 넣어도 안전하다.
- **재발 감지**: `RedisMemoryNearLimit` (80% 초과 1분). 전에는 Redis 메모리 경보가 없었다.
- **첫 수정의 결함(병합 전에 발견)**: 보관을 10분으로 줄이자, 그 뒤 같은 주문이 재시도되면 좌석을 하나 더 빼거나 이미 산 주문에 "매진"으로 답할 수 있었다. 재고 **0.2.13** 은 예약 전에 PostgreSQL 에서 확정 여부를 먼저 본다. 이 테스트는 수정 전 코드에서 실패하고 수정 뒤 통과한다. 주문마다 기본키 조회가 1회 늘었고, 이후 버전의 처리량은 12-23 밤에 178.1 / 200.4 TPS 로 쟀다([비교](../../sre/reports/02-write-refund-fix/README.md)).
- **독립 검증이 찾은 남은 구멍**: Redis 확정 뒤 PostgreSQL 저장이 실패하면 Redis 기록이 유일한 증거인데, 그것도 10분 뒤 사라졌다. 재고 **0.2.14** 는 DB 저장이 끝난 뒤에만 보관을 10분으로 줄이고, 그 전에는 24시간 둔다. DB 실패를 재현한 테스트를 추가했다(재고 테스트 75개, 실패 0).
- **증빙**: [`fixed-before-2-redis-full/`](../../sre/reports/02-write-host-cpu/fixed-before-2-redis-full/) (`verify.txt` 는 직후, `verify-after-replay.txt` 는 복구 뒤)

## TS-140 — 쓰기 병목은 맥 호스트의 CPU 다

**결론**: TS-135 에서 확정하지 못한 다음 병목은 **맥 전체의 CPU 고갈**이다. 쓰기 부하 중 맥의 유휴 CPU 는 중앙값 0~2% 였다. 배포 설정으로 207.4 / 206.4 TPS, 파드를 고정하고 예열한 값이 이 묶음에서 최고 235.3 TPS 다. **이 맥에서 현재 구성으로 500 TPS 는 나오지 않는다.**

```mermaid
flowchart LR
  A["VM 9대 vCPU 합 36개"] --> B["맥 물리 코어 16개"]
  B --> C["유휴 0~2%"]
  D["VM 안에서 본 steal 0%"] -. "부족이 안 보임" .-> C
  style C fill:#fadbd8,stroke:#c0392b
```

- **두 지표가 어긋난 이유**: `kubectl top` 은 VM 이 받은 CPU 만 센다. 맥에서 직접 재야 부족이 보인다.
- **컴파일 비용**: 막 뜬 파드로 재면 prod 워커 CPU 의 42% 가 Java 컴파일과 기동에 들어갔다. 예열 뒤에는 2% 다. 부하 중 자동 확장은 이 비용을 다시 만든다.
- **틀린 가설**: 가벼운 컴파일(`TieredStopAtLevel=1`)로 바꾸면 나아질 것으로 봤지만 185.7 / 190.3 TPS 로 차이가 없어 되돌렸다.
- **넘으려면**: 물리 노드를 늘리거나, 주문 한 건의 CPU 를 절반 이하로 줄여야 한다. 둘 다 이번에 하지 않았다.
- **증빙**: [`02-write-host-cpu/`](../../sre/reports/02-write-host-cpu/README.md)

## TS-141 — 백업 저장소가 차서 WAL 보관이 멈췄다

**결론**: 백업 저장소(SeaweedFS)의 볼륨 30개가 다 차 07:22 부터 WAL 보관이 실패했다. 볼륨을 56개로 늘리자 다시 저장된다. **약 4시간 반 동안 알림이 없었다.** 그동안 새 WAL 은 DB 디스크에만 있었으므로, 클러스터 전체를 잃었다면 그 구간은 복구할 수 없었다.

```mermaid
flowchart LR
  A["부하 시험이 만든 WAL<br/>16.5GB / 전체 17GB"] --> B["볼륨 30개 소진"] --> C["업로드 500<br/>보관 실패"]
  C --> D["정기 백업 실패"]
  C --> E["옛 primary 가 밀린 WAL 을<br/>내보내지 못해 복귀 못 함"]
  B -. "볼륨 56개" .-> F["보관 재개 · 3대 정상"]
  style C fill:#fadbd8,stroke:#c0392b
  style F fill:#d5f5e3,stroke:#1e8449
```

- **발견**: TS-143 으로 재시작된 `pg-main-1` 이 돌아오지 않아 찾았다. 디스크는 45% 만 차 있어 용량 문제로 보이지 않았고, 저장소 로그의 `no free volumes left` 로 확정했다.
- **수정**: 처음에는 40개로 늘렸지만 밀린 WAL 과 새 백업에 다시 찼다. 노드 여유 디스크(35GB) 안에서 56개로 정했다. 보관 기간 14일은 그대로다.
- **재발 감지**: `PostgresWalArchiveStuck` (미보관 WAL 5개 초과 10분), `PostgresBaseBackupFailed` (전체 백업 실패 뒤 30분 동안 성공 없음).
- **확인**: 볼륨을 늘린 뒤 받은 전체 백업이 완료됐다([상태](../evidence/gate5-20261223-pm/backup-status.txt)). 이어서 이 백업을 임시 DB 로 복원해 114초 만에 운영과 같은 값을 얻었다([복원 훈련](../../infra/ops/README.md)).
- **작업 실수**: 매니페스트에 네임스페이스가 없어 같은 이름의 StatefulSet 을 `argocd` 에 잘못 만들었다가 바로 지웠다. 파일에 `namespace: backup` 을 넣었다.
- **남은 한계**: PVC 는 20Gi 로 선언돼 있지만 local-path 는 이를 강제하지 않고, 볼륨 상한 합계는 28GB 다. 부하 시험을 오래 하면 다시 찰 수 있다.

## TS-142 — 이미지 빌드에 외부 저장소가 필요했다

**결론**: 기본 이미지, OS 패키지, 에이전트, Gradle 배포판과 Java 라이브러리를 로컬 기본 이미지 2개에 담았다. 이제 서비스 7개는 **네트워크를 끈 컴파일 단계**로 빌드된다. 7개를 함께 빌드하는 데 86초가 걸렸다.

```mermaid
flowchart LR
  N["외부 저장소"] -->|"버전을 바꿀 때만"| B["build-base · runtime-base"]
  B --> R["로컬 레지스트리"] --> S["서비스 7개 빌드<br/>--network=none · --offline"]
```

- **사용법**: `services/build-base.sh` 는 로컬 Docker, 로컬 레지스트리 순으로 찾고, 둘 다 없을 때만 새로 만든다. 라이브러리나 JDK 를 바꾸면 `services/base-image.tag` 를 올리고 `build-base.sh` 와 `regen-dockerfiles.sh` 를 차례로 실행한다. 레지스트리 주소를 바꾸려면 `--build-arg BASE_REPO=...` 도 줘야 한다. `pipeline.sh` 와 `push-images.sh` 가 먼저 부른다.
- **같은 결과인지**: 재고 이미지를 기존 방식과 비교해 실행 설정, 에이전트 해시, 패키지 버전, `/app` 파일 목록이 같았다. HIGH·CRITICAL 은 0 이다.
- **얻는 것**: TS-137 에서 적은 "빌드 시점에 따라 패키지가 달라진다"는 문제가 기본 이미지 태그를 고정하는 동안에는 없다. 대신 **보안 패치도 자동으로 들어오지 않으므로** Trivy 가 막으면 태그를 올려야 한다.
- **검증 범위**: 7개 빌드와 비교는 작업자가 실행했다. 독립 검증은 빌드 권한이 없어 설정만 확인했다. 재고 0.2.14 빌드 로그: [`image-build-inventory-0.2.14.txt`](../evidence/gate5-20261223-pm/image-build-inventory-0.2.14.txt).
- **범위 밖**: `nginx-edge`, `gitsnap`, Scouter 이미지와 테스트용 컨테이너, Trivy 취약점 DB 는 그대로 외부에서 받는다.

## TS-143 — 확장 시험이 노드 메모리를 바닥냈다

**결론**: HPA 연쇄를 입증하려고 부하를 올리자 워커 메모리가 최대 90% 까지 찼고 prod-w2 에서 `SystemOOM` 이 났다. PostgreSQL 과 Kafka 일부가 재시작했고 요청의 44.6% 가 5xx 였다. 늘어난 서비스는 6개와 5개로, **7개 동시 확장은 입증하지 못했다.**

- **원인**: 앱 파드가 최대치 가까이 늘어난 상태에서 생성기 파드 44개가 같은 노드에 있었다. 메모리 쿼터를 22Gi 로 올린 것도 압박을 키웠을 수 있어 20Gi 로 되돌렸다.
- **데이터**: 초과판매와 중복결제는 0 이었다. 주문 도중 끊긴 301건은 같은 멱등키로 재시도해 모두 완료했고, 좌석과 장부 차이가 0 이 됐다([한계 4](../known-limitations.md#l4)).
- **작업 실수**: 멈추는 기준 없이 부하를 올렸다. 다음부터는 워커 메모리 85% 를 중단 기준으로 먼저 정한다.
- **증빙**: [`03-hpa-node-memory/`](../../sre/reports/03-hpa-node-memory/README.md)

## TS-144 — DB 장애 복구 시간을 짧게 계산했다

**결론**: 주문 중단 시간을 첫 성공 요청을 **보낸** 때까지만 셌다. 그 요청의 응답을 받은 때까지 다시 세면 현재 버전은 24.41 / 27.27 / 24.31초가 아니라 **33.1 / 27.7 / 27.0초**다. **3회 중 1회가 목표 30초를 넘는다.**

```mermaid
flowchart LR
  A["첫 실패"] --> B["첫 성공 요청을<br/>보냄: 24.4초"] --> C["응답을 받음<br/>33.1초"]
  B -. "옛 계산은<br/>여기서 멈춤" .-> D["목표 충족으로<br/>잘못 판정"]
  style C fill:#d5f5e3,stroke:#1e8449,color:#1f2933
  style D fill:#fadbd8,stroke:#c0392b,color:#1f2933
```

| 버전 | 처음 적은 값 (초) | 다시 계산한 값 (초) |
|---|---|---|
| 0.1.x (12-04) | 20.31 / 23.18 / 20.27 | 23.34 / 24.52 / 23.95 |
| 0.2.7 (12-06) | 24.36 / 24.28 / 27.29 | 27.40 / 26.96 / 29.83 |
| 0.2.13 (12-23) | 24.41 / 27.27 / 24.31 | **33.06** / 27.66 / 26.98 |

- **발견**: DBA 역할의 검토 에이전트가 프로브 원본(`probe-gw-order.tsv`)의 응답 시간 열이 계산에 쓰이지 않은 것을 찾았다. 원본 9회로 다시 계산해 확인했다.
- **수정**: `sre/scripts/mttr_analyze.py` 에 `outage_answered_s` 를 넣고 보고에는 이 값을 쓴다. 문서와 덱의 값도 고쳤다. 옛 `mttr.json` 은 그대로 둔다.
- **모르는 것**: 0.2.13 1회차의 첫 성공 주문이 왜 8.65초 걸렸는지는 조사하지 않았다.

## TS-145 — 울릴 수 없는 경보 규칙

**결론**: PostgreSQL 주 서버 없음, Redis 주 서버 없음, 수집 공백, 시계 앞섬을 알리는 규칙 네 개는 **어떤 상황에서도 울릴 수 없었다.** 두 개는 울리다 꺼지거나 놓쳤다. 여섯 개를 고치고 "울려야 할 때 울리는지" 시험을 붙였다. **2026-12-23 밤에 클러스터에 적용했다.**

```mermaid
flowchart LR
  A["주 서버가 없다"] --> B["count 의 결과가<br/>0 이 아니라 빈 값"] --> C["== 0 비교가<br/>성립하지 않음"] --> D["경보가<br/>울리지 않음"]
  E["unless 로<br/>없음을 찾는다"] --> F["경보가 울림"]
  style D fill:#fadbd8,stroke:#c0392b,color:#1f2933
  style F fill:#d5f5e3,stroke:#1e8449,color:#1f2933
```

| 규칙 | 왜 문제였나 |
|---|---|
| `CNPGNoPrimary`, `RedisNoMaster` | 대상이 없으면 `count()` 는 빈 결과라 0 과 비교되지 않는다 |
| `PrometheusCollectionGap` | 5분보다 오래된 샘플은 조회되지 않아 나이가 300초를 넘을 수 없다 |
| `ClusterClockAhead` | 순간 조회는 미래의 샘플을 돌려주지 않는다 |
| `RemoteClusterMetricsGap` | 30분 전과 비교해, 끊긴 지 35분쯤 지나면 끊긴 채로 꺼진다 |
| `CircuitBreakerOpen` | 10초마다 여닫는 차단기는 1분 동안 계속 열려 있지 않다(TS-135) |

- **왜 놓쳤나**: `promtool check rules` 는 문법만 본다. 사고를 막으려고 만든 규칙(TS-052)인데 발화는 시험하지 않았다.
- **수정**: `observability/rules/tests/alerts_test.yaml` 을 만들고 `check.sh` 가 함께 돌린다. 같은 시험에서 옛 규칙은 실패하고 새 규칙은 통과한다. `ClusterClockAhead` 는 `promtool` 로 시험할 수 없어 로컬 Prometheus 에 1분 앞선 샘플을 넣어 확인했다.
- **처음 고친 식도 부족했다.** 다른 검토자가 반대 입력을 넣자 4분 공백, 재기동, Redis 와 PostgreSQL 전멸에서 조용했고, 노드를 뺄 때는 잘못 울렸다. 다시 고치고 그 입력을 모두 시험에 넣었다. Redis 주 서버가 둘인 상태의 규칙(`RedisMultipleMasters`)도 더했다.
- **적용 결과**: 규칙이 61개에서 63개가 됐고 평가 오류는 0 이다. 고친 규칙은 정상 상태에서 조용했다. 실제 장애로 울려 보지는 않았다.

## TS-146 — 재시도해도 돈이 어긋나는 경우

**결론**: 결제 직후 서버가 죽고 그 사이 매진되면, 같은 키로 재시도해도 환불 없이 `SOLD_OUT` 으로 끝났다. 환불한 주문이 `PAID` 로 바뀌는 순서도 있었다. **고쳐서 주문 0.2.15 로 배포했고, prod 에서 서버를 죽여 확인했다**([E7](../../sre/reports/e7-refund-drill/README.md)). 재시도하지 않은 주문도 자동으로 환불한다.

```mermaid
flowchart LR
  A["표를 줄 수 없음<br/>매진 · 확정 실패"] --> B["REFUNDING 저장"] --> C["결제사에<br/>주문 번호로 취소"] --> D["REFUNDED 저장<br/>+ payment.failed"] --> E["좌석을<br/>돌려놓음"]
  B -.->|"여기서 죽으면"| R["재시도가<br/>환불을 이어 함"] -.-> C
  style D fill:#d5f5e3,stroke:#1e8449,color:#1f2933
```

| 상황 | 고치기 전 | 고친 뒤 |
|---|---|---|
| 결제 뒤 죽음 → 매진 → 재시도 | 409, 결제 `INITIATED`, 환불 0 | 409, 결제 `REFUNDED` |
| 예약 뒤 약 300~360초 사이에 재시도 | 좌석이 남아 있어도 위와 같음(코드 분석) | 위와 같이 환불 |
| 환불 뒤 죽음 → 재시도 | 환불한 주문이 `PAID` | 402, `REFUNDED` |
| 결제 뒤 죽음 → 가격 변경 → 재시도 | 422, 환불 0 | 402, `REFUNDED` |
| 끝난 주문의 키를 24시간 뒤 다시 사용 | 다시 결제를 시도 | 지난 결과를 준다. 내용이 다르면 422 |
| 늦게 깨어난 실행이 이미 `PAID` 인 주문을 환불 | 가능 | 환불하지 않고 `PAID` 를 돌려준다 |

- **고친 방법**: 결제 상태를 조건부로만 바꾼다(`INITIATED` → `SUCCEEDED`·`FAILED`·`REFUNDING` → `REFUNDED`). 결제를 시작한 뒤에는 멱등키를 지우지 않아 다른 내용의 요청이 끼어들 수 없다. DB 트리거가 옛 버전이 환불 중인 결제를 성공으로 덮어쓰는 것도 막는다.
- **시험**: 새 시험 10개 중 9개가 옛 코드에서 실패하고 고친 코드에서 통과했다. 나머지 1개는 원래 맞던 순서다. 첫 수정 당시 주문 통합 시험 28개, 실패 0.
- **첫 수정의 결함**: 새 세션의 검토자가 "돈은 환불했지만 확정된 좌석이 영구히 묶이는" 순서를 재현했다. 환불을 마칠 때 `payment.failed` 를 같은 트랜잭션에 넣어 고쳤다. 고치기 전에 `SOLD_OUT` 으로 끝난 주문도 재시도하면 환불되게 했다.
- **자동 환불**: 결제를 시작할 때 멱등키와 주문 내용을 함께 저장하고(V4), 15분 넘게 열린 결제를 찾아 환불한다. 새 세션의 검토에서 나온 네 가지를 배포 전에 고쳤다. 옛 버전이 만든 행은 재시도 때 키를 채우고, 재시도 중인 고객을 "떠난 고객"으로 보지 않고, 환불이 느려도 이벤트 발송이 막히지 않게 하고, 키가 다른 주문에 쓰였으면 경고한다.
- **prod 확인**: 옛 버전에서 24건 중 14건이 환불 없이 끝나는 것을 재현했다. 새 버전에서는 재시도 6건(완료 2, 환불 4)과 방치 5건(자동 환불)이 모두 정리됐고, 옛 버전이 남긴 14건도 재시도로 환불됐다.
- **남은 것**: 결제가 모의 부품이라 실제 결제사의 취소는 확인하지 못했다. 주문 없이 남은 옛 결제 4건은 키가 없어 자동으로 정리되지 않는다(시험 데이터).
- **실제 피해**: 확인된 것은 없다. 12-23 오전에 끊긴 301건은 좌석이 남아 있어 모두 정상 완료됐다.
- **증빙**: [고치기 전 재현과 고친 뒤 결과](../evidence/tx-gaps-20261223/README.md)

## TS-148 — 감사 기록 서비스의 메모리 부족

**결론**: 부하 시험을 네 번 이어서 하자 `notification-audit-worker` 파드 2개가 메모리 한도(768Mi)에 닿아 죽었다. 자바 힙을 한도의 75% 까지 허용해 힙 밖의 몫이 모자랐다. 힙을 50% 로 낮춰 prod 에 배포했다. **기록 유실은 없었다.**

```mermaid
flowchart LR
  L["한도 768Mi"] --> H["힙 최대 576Mi<br/>75%"] & N["힙 밖 약 300Mi"] --> O["합계가 한도 초과<br/>OOMKilled"]
  L --> H2["힙 최대 384Mi<br/>50%"] --> K["합계 약 690Mi<br/>한도 안"]
  style O fill:#fadbd8,stroke:#c0392b,color:#1f2933
  style K fill:#d5f5e3,stroke:#1e8449,color:#1f2933
```

- **증상**: 정합성 점검의 `I8`(밀린 메시지)이 1,247건으로 FAIL. 파드 2개가 23:35:36 과 23:35:56 에 `OOMKilled` 됐다. 재시작 뒤 밀린 메시지는 0 이 됐고, 감사 기록 수는 `PAID` 주문 수와 같았다.
- **원인**: 죽기 직전 컨테이너 메모리는 763Mi, 힙 확보량은 450~462Mi 였다. 힙 밖이 약 300Mi 라 힙이 상한까지 가지 않아도 한도를 넘는다. 게이트웨이의 TS-124 와 같은 구조다.
- **수정**: 한도가 같은 768Mi 인 감사 기록과 장부 서비스만 `MaxRAMPercentage=50` 으로 낮췄다(`infra/k8s/overlays/prod`). 살아 있는 데이터는 최대 252Mi 라 384Mi 로 충분하다고 판단했다. 배포 뒤 힙 상한이 384Mi 인 것을 확인했다.
- **확인하지 못한 것**: 부하를 여러 번 이어서 준 상태의 메모리. 다른 서비스는 한도가 1Gi 이고 최고 625Mi 였다.

## TS-147 — 입장 토큰 검사를 건너뛰는 경로 표기

**결론**: 게이트웨이 필터는 주문 경로를 문자열로 비교했고, 라우터와 주문 서비스는 경로 파라미터를 무시했다. 그래서 표기를 바꾼 주문 요청이 토큰 검사 없이 주문 서비스까지 갔다. 필터를 라우팅 결과로 판정하게 고쳤고, **게이트웨이 0.2.13 을 dev·prod 에 배포해 막힌 것을 확인했다**(2026-12-23).

```mermaid
flowchart LR
  R["표기를 바꾼<br/>주문 요청"] --> F["필터: 글자가 달라<br/>주문이 아니라고 봄"] --> O["라우터: 주문으로<br/>보고 전달"]
  N["고친 필터"] --> M["라우트와 해석된<br/>경로로 판정"] --> X["403"]
  style O fill:#fadbd8,stroke:#c0392b,color:#1f2933
  style X fill:#d5f5e3,stroke:#1e8449,color:#1f2933
```

- **발견**: 보안 역할의 검토 에이전트가 로컬에서 Nginx, 게이트웨이, 주문 앱을 띄워 토큰 없이 주문 서비스의 응답(멱등키 없음 400)을 받았다. 주문이 끝까지 되는지는 확인하지 않았다.
- **영향**: 줄을 서지 않고 주문을 시도할 수 있다. 재고 한도, 멱등키, 요청 제한은 그대로 적용된다.
- **수정**: `AdmissionTokenFilter.guarded()`. 주문 라우트에서 읽기가 아닌 요청은 모두 토큰을 요구한다.
- **확인**: 표기 6가지를 넣은 단위 시험과, 실제 라우트를 거치는 통합 시험이 모두 고치기 전 코드에서 실패하고 고친 뒤 통과했다. 통합 시험은 주문 서비스 자리에 요청이 하나도 닿지 않는 것을 본다.
- **클러스터 확인**: 표기 8가지로 토큰 없는 주문을 보냈다. 0.2.12 에서는 `/api/orders;x=1` 과 `/api;x=1/orders` 가 주문 서비스까지 갔고(400), 0.2.13 에서는 둘 다 403 이다. 나머지는 두 버전 모두 403 이나 404 다. [배포 전](../evidence/deploy-20261223-night/token-bypass-before.txt) · [배포 후](../evidence/deploy-20261223-night/token-bypass-after.txt)
