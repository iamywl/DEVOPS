# 트러블슈팅 로그 — 실제 실행에서 발생한 문제 전부

> **한 줄 결론**: 원격 저장소의 Phase 0~2 코드는 Linux 에서 정적 검증·단위 테스트만 통과한 상태였고, **Mac 에서 처음 실제로 돌리자 아래 문제들이 드러났다.** 전부 원인을 확정하고 코드로 고쳤으며, 실패 로그와 통과 로그를 모두 `docs/evidence/` 에 남겼다.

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
| TS-007 | 2 | Trivy: 이미지당 CRITICAL 4~8 / HIGH 7~11 → 패치 후 CRITICAL 2 / HIGH 0 | 높음 (보안 게이트) | 부분 해결 — Spring Framework 6.2 잔여 2건 |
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
| TS-027 | 3 | Trivy Operator 가 Phase 2 가 보지 않은 이미지에서 CRITICAL 발견: nginx 사이드카 3 / HIGH 33, 분석용 curl 5 / HIGH 16 | 높음 (공급망) | 미해결 — 측정만 (사용자 방침) |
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
| TS-042 | 4 | 주문 trace 가 Kafka 경계(Outbox 릴레이)에서 끊김 — 비동기 구간은 별도 trace | 높음 (관측 목표 "100% 연결" 미달) | 미해결 — 코드 수정 금지, 한계로 기록 |
| TS-043 | 4 | Hubble flow 링버퍼가 ticketing 에서 약 1분 만에 덮여 사후 조회 불가 → 주문 전에 `observe --follow` 선행 | 중간 | 해결 (절차) |
| TS-044 | 4 | exemplar 라벨명 불일치(`traceID` vs Grafana 설정 `trace_id`) + 재시작 직후 `increase()` 0 + promtool 중복 레코드 lint | 낮음 | 해결 |
| TS-045 | 4 | Tempo 가 limit 1Gi 에서 OOMKilled CrashLoop (내 완료 보고 시점에는 확인하지 않아 놓침) + 노이즈 스팬 + 관측 스택 자체 알림 부재 | 높음 (트레이스 파이프라인 다운) | 부분 해결 — 조치 적용·약 10분 관측, 나머지 검증은 클러스터 정지로 미수행 |
| TS-046 | 4 | **호스트(MacBook) 슬립으로 전체 클러스터 정지**(약 15분) — VM 시계 685초 지연, 노드 NotReady·파드 축출, Vault 재봉인, PG 복제 분기, Redis 페일오버, 카탈로그 캐시 단절 | 매우 높음 (전 계층 정지) | 해결 — wake 후 노드 9분·prod 파드 15분·dev 20분·완전 정상화 약 34분, 데이터 유실 없음 |
| TS-047 | 4 | CNPG 레플리카 `pg-main-3` 이 타임라인 분기로 스트리밍 불가, 오퍼레이터는 "healthy" 로 표시 | 높음 (동기 쿼럼 여유 0) | 해결 (파드+PVC 삭제 후 재클론) |
| TS-048 | 4 | chrony 가 685초 지연을 step 하지 않음 (`makestep 1 3`) | 높음 | 해결 (`fix-clock.sh` + Ansible `makestep 1.0 -1`) |
| TS-049 | 4 | dev 복구 중 HPA 가 CPU requests 를 채워 Kafka 가 Pending → Alloy 전체 CrashLoop | 중간 | 자동 해소 (구조적 위험은 남음) |
| TS-050 | 4 | Vault 가 호스트 슬립 후 봉인/무응답 | 중간 | 해결 (`init-unseal.sh`) |
| TS-051 | 4 | Redis 페일오버 후 카탈로그 일부 파드가 새 master 를 못 따라가 캐시 우회(자동 복구 안 됨) | 중간 | 해결 (파드 재시작) · 재고 유실 없음 확인 |
| TS-052 | 4 | 알림이 이 사고의 핵심 증상(노드 NotReady·시계·복제 중단·Vault 봉인·Redis 페일오버)을 잡지 못함 | 중간 | 미해결 — 제안만 |
| TS-053 | 5 | 부하 중 INVENTORY_CONFIRM_FAILED 가 자연 발생해 환불된 주문의 좌석이 팔린 채 남음(한계 5 재현, 매 실행 4~15건) | 높음 | 미해결 — 기록만 |
| TS-054 | 5 | Redis 페일오버 중 재고 600 에 PAID 814 = 초과판매 214(한계 2 재현) | 높음 | 미해결 — 기록만 |
| TS-055 | 5 | 게이트웨이 bulkhead(파드당 동시 25)가 503 발생 원인(G1 확증); 02 에서 시도의 72% 가 503 | 높음 | 해결(TS-058, 재측정은 [bottleneck-analysis §4](../performance/bottleneck-analysis.md)) |
| TS-056 | 5 | `verify.sh prod` 의 Kafka 라운드트립이 부하 후 토픽 증가로 20s 타임아웃 FAIL(검증 스크립트 한계) | 낮음 | 미해결 — 기록만 |
| TS-057 | 5 | `measure-mttr.sh redis-kill` 이 승격 없는 파드 복귀에서 180s 대기, 계획서 pod-kill 로는 승격이 안 일어남(P13) | 낮음 | 해결(pod-failure 변형으로 우회) |
| TS-058 | 5 | 반응형 CircuitBreaker 가 숨은 bulkhead(25)를 강제하고 그 거절을 서킷 실패로 셈 | 높음 | 해결(한도 100 + 거절 무시) |
| TS-059 | 5 | 05 를 REPEAT=2 로 돌리면 100·150 수준이 전부 403 | 낮음 | 해결(수준을 나눠 재실행) |
| TS-060 | 5 | 게이트웨이를 고치자 02 의 201 이 985 → 405 로 감소(재고 서비스 Hikari 고갈) | 높음 | 미해결 — 기록만 |

---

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
- **해결**: `kubectl delete pvc -n data pg-main-3 pg-main-3-wal; kubectl delete pod -n data pg-main-3` → 오퍼레이터가 `pg-main-3-join` Job 으로 `pg_basebackup` 재클론(약 2~3분). 16:24 `pg-main-2`·`pg-main-3` 모두 `streaming/quorum`, `verify.sh prod` PASS.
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
- **제안(미적용)**: `KubeNodeNotReady`, `node_timex_offset_seconds` 절대값 > 1, `cnpg_pg_replication_streaming` 0, Vault `vault_core_unsealed==0`, Sentinel `+switch-master` 카운터 규칙.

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

**결론**: 부하 시험 뒤 `order.paid` 가 5,479건으로 커지자 `--from-beginning --timeout-ms 20000` 소비자가 20s 안에 마커에 닿지 못해(1,418건 처리 후 TimeoutException) `kafka.roundtrip.order.paid` FAIL. 같은 실행의 ISR·lag 검사는 PASS 라 Kafka 장애가 아니라 검증 방식의 한계. 인프라 스크립트라 수정하지 않았다. 증빙: `sre/reports/verify-final.txt`, `sre/reports/e3-cnpg-kill/20261204T164509-mttr-cnpg-kill/verify-data-ha.txt`.

## TS-057 — Redis master 파드 kill 은 승격 없이 7초 만에 복귀

**결론**: PodChaos pod-kill 로 master 를 삭제하면 StatefulSet 이 7초(07:52:28Z→07:52:35Z) 안에 되살려 Sentinel 승격이 일어나지 않았고, `measure-mttr.sh` 는 `recovery_condition_met=no` 로 180s 를 기다렸다. 승격을 보려고 `pod-failure 45s` 로 바꿔 실행(b/d). 스크립트 결함이 아니라 승격 조건(P13) 때문. 증빙: `sre/reports/e4-redis-kill/a-podkill-load/chaos-redis-kill/`.

## TS-058 — 25 는 반응형 CircuitBreaker 가 숨겨 넣은 bulkhead 였다

**결론**: `spring-cloud-circuitbreaker-resilience4j` 3.3.3 의 반응형 구현은 `enableSemaphoreDefaultBulkhead=false` 를 **무시**하고 모든 라우트에 `BulkheadConfig` 기본값(동시 25, 대기 0)을 끼운다. 이 bulkhead 가 서킷브레이커 연산자 안쪽에 있어 `BulkheadFullException` 이 실패로 집계됐다. 끌 수 없으므로 `Customizer<ReactiveResilience4jBulkheadProvider>` 로 한도를 100(주문 Tomcat 200 × 3 파드 ÷ 게이트웨이 최대 6 파드)으로 올리고, 서킷브레이커에 `ignoreExceptions(BulkheadFullException)` 을 걸었다. 새 의존성 `resilience4j-bulkhead` 는 컴파일 시점에 필요했다(런타임에는 이미 있었음). 검증: 단위 5건, 재측정 시 서킷 `failed` 0 · `not_permitted` 0. 증빙: [`bottleneck-analysis` §4.1~4.3](../performance/bottleneck-analysis.md), `sre/reports/after-gateway-fix/`.

## TS-059 — 05 에서 수준 100·150 이 전부 403

**결론**: `REPEAT=2` 로 10~150 을 한 번에 돌리자 7분이 걸려, `setup()` 이 미리 받아 둔 입장 토큰(TTL 5분, `QUEUE_TOKEN_TTL`)이 만료돼 뒤쪽 수준이 `AdmissionTokenFilter` 에서 403 이 됐다. 서버 결함이 아니라 시험 도구의 가정 문제. 100·150 만 `BURST_LEVELS=100,150 REPEAT=2` 로 재실행했다(`after-gateway-fix/05/run-b-levels-100-150/`). 스크립트는 수정하지 않았다.

## TS-060 — 게이트웨이를 고치자 선착순 성공이 줄었다

**결론**: 02 에서 201 985 → 405, 구간 TPS 12.15 → 5.59. 게이트웨이 503 은 4,128 → 526 으로 줄었지만 요청이 더 멀리 가서 `inventory-lock-service` 의 confirm 이 Hikari 풀(20, 대기 3s) 고갈로 500 을 1,203건 냈고(`hikaricp_connections_timeout_total` +1,258, 대기 최대 74), 주문 서비스의 inventory 서킷이 열려 503 9,263 건. 환불된 주문의 재고 확정 잔존(한계 5)도 15 → 486 으로 커졌다. 초과판매·중복결제·원장 차이는 0. 풀이 막힌 직접 원인(행 잠금 경합 추정)은 재고 서비스 ERROR 로그가 `trace_id has already been written` 로 묻혀 **확인하지 못했다**. 이번 범위 밖이라 수정하지 않음. 증빙: [`bottleneck-analysis` §4.5](../performance/bottleneck-analysis.md).
- **추가 관찰**: 02 직후 HPA 가 주문 서비스를 7 개까지 늘리자 4번째 이후 파드가 `FATAL: too many connections for role` 로 기동에 실패(CrashLoopBackOff), 부하가 끝나 HPA 가 줄일 때까지 `smoke.sh prod` 의 `deploy.ready` 가 FAIL. 스케일아웃만으로는 DB 풀 문제를 풀 수 없다. 수정하지 않았다.
