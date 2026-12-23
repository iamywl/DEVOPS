# 6. 시험 안내서

> 고친 코드가 맞는지 확인하려는 사람을 위한 글이다. 무엇을 고쳤을 때 어떤 시험을 돌리는지 찾는다.

**아래로 갈수록 느리고 진짜에 가깝다.** 처음 두 단계는 맥에서 언제든 돌려도 된다. 나머지는 클러스터가 필요하고 일부는 데이터를 바꾼다.

```mermaid
flowchart LR
  A["단위 시험<br/>Docker 없이"] --> B["통합 시험<br/>진짜 PG · Redis · Kafka<br/>를 Docker 로"] --> C["smoke.sh<br/>배포한 서비스<br/>전체 흐름"] --> D["verify-invariants.sh<br/>표와 돈이 맞는지"] --> E["부하 · 장애 시험"]
  classDef safe fill:#d5f5e3,stroke:#1e8449,color:#1f2933
  classDef care fill:#fdebd0,stroke:#b9770e,color:#1f2933
  classDef risk fill:#fadbd8,stroke:#c0392b,color:#1f2933
  class A,B safe
  class C,D care
  class E risk
```

## 코드 시험 돌리기

```bash
cd services
J=-Porg.gradle.java.installations.paths=/opt/homebrew/opt/openjdk@21
./gradlew build -x integrationTest $J                              # 단위 시험
./gradlew integrationTest $J                                       # 통합 시험 전체
./gradlew :order-payment-service:integrationTest $J                # 한 서비스만
./gradlew :order-payment-service:integrationTest --tests '*OrderIdempotencyIT' $J --rerun-tasks
```

`--rerun-tasks` 가 없으면 Gradle 이 지난 결과를 그대로 보여 줄 수 있다(TS-037).

## 무엇을 고쳤으면 무엇을 돌리나

| 고친 것 | 돌릴 시험 | 무엇을 확인하나 |
|---|---|---|
| 주문, 결제, 환불, 멱등키 | `OrderIdempotencyIT` | 같은 키 20개 동시 요청에 주문 하나, 100명이 30석을 사면 30명만 성공, 끊긴 주문의 환불. **재고 서비스와 결제는 가짜라** 초과판매 방지는 아래 시험이 본다 |
| 좌석 예약과 확정 | `InventoryConcurrencyIT` | 100명이 40석을 사면 40명만 성공, 만료와 취소에서 좌석이 한 번만 돌아옴 |
| Redis 연결 | `RedisFailoverFollowIT` · `RedisNoReplicasIT` | 주 서버가 바뀌면 따라가는지, 복제본이 없을 때의 답 |
| 장부 | `JournalTest` · `LedgerPostingIT` | 차변과 대변이 같은지, 같은 이벤트 16개에 전표 하나, 고친 장부를 찾아내는지 |
| 이벤트 재시도 | `RetryDlqSupportTest` · `AuditPipelineIT` | 실패가 `.retry` 를 거쳐 `.dlq` 로 가는지 |
| 추적 번호 | `OutboxTraceContinuityIT` · `OutboxRelayJavaagentIT` · `OutboxTraceUnderAgentIT` | Kafka 를 지나도 같은 번호인지. **뒤의 두 개는 환경 변수 `OTEL_AGENT_JAR` 에 에이전트 파일 경로를 줘야 돌고, 없으면 건너뛴다** |
| 입장 토큰 | `AdmissionTokenTest` · `AdmissionTokenFilterTest` · `GatewayBootSmokeIT` | 위조, 만료, 다른 공연의 토큰, 주소 표기를 바꾼 요청을 막는지 |
| 차단기와 동시 요청 한도 | `CircuitBreakerBulkheadTest` | 느린 주문을 장애로 세지 않는지 |
| 조회 캐시 | `CacheStampedeIT` · `L1CacheTest` · `XFetchTest` | 100명이 동시에 물어도 DB 조회는 한 번인지 |
| 대기열 | `QueueRedisIT` | 도착 순서, 다시 들어온 손님의 번호, 파드가 여럿이어도 입장 속도가 같은지 |
| 기동 준비 | `StartupWarmupTest` | 준비가 끝나야 요청을 받는지 |

## 코드가 아닌 것의 시험

| 고친 것 | 명령 | 필요한 것 |
|---|---|---|
| 경보 규칙 | `observability/rules/check.sh` | `promtool`, Python `yaml`. 클러스터는 필요 없다 |
| 매니페스트 | `kubectl kustomize infra/k8s/overlays/prod` | 없음 |
| 에이전트 정의 | `.claude/scripts/check-agents.py` | 없음 |
| 데이터 계층 | `infra/data-ha/scripts/verify.sh dev` | 클러스터 |
| 네트워크 정책 | `secops/policies/tests/netpol-verify.sh dev` | 클러스터. 임시 파드를 만들고 지운다 |
| 백업 | `cd infra/ops && ansible-playbook restore-drill.yml` | prod 클러스터. 임시 DB 를 만들고 지운다 |

## 배포한 뒤

```bash
infra/k8s/scripts/smoke.sh dev
```

**`smoke.sh` 는 `evt-1001/VIP` 의 재고와 판매 수를 초기화한다.** prod 에서는 부하 시험 중이거나 그 데이터를 비교에 쓸 예정이면 돌리지 않는다([조건](../../HOWTOUSE.md)).

`sre/scripts/verify-invariants.sh` 는 시험한 공연 하나를 놓고 서로 다른 DB 의 숫자를 맞춰 본다.

| 묶음 | 확인하는 것 |
|---|---|
| I1 | 팔린 좌석이 처음 재고를 넘지 않는다 |
| I2 · I3 | Redis 의 남은 수가 음수가 아니고, 남은 수 + 판매 + 예약이 처음 재고와 같다 |
| I4 | 재고 DB 의 판매 수, 버킷 합, 확정 예약이 주문과 같다 |
| I5 | 성공한 결제 수가 주문과 같고, 돈만 받은 주문이 없다 |
| I6 | 장부의 전표 수와 금액이 주문과 같다 |
| I7 · I8 | 보내지 못한 이벤트와 읽지 않은 메시지가 없다 |
| I9 · I10 | 실패 메시지(DLQ)가 늘지 않았고, 손님이 받은 201 의 수가 DB 와 같다 |

"시험 중에 늘었는지"를 보는 항목은 **시험 전에** `--capture-baseline` 으로 기준을 저장해 두어야 판정한다.

## 부하와 장애 시험

**혼자서 처음 해 보는 시험이 아니다.** 부하가 prod 워커의 메모리를 바닥내 DB 와 Kafka 일부가 재시작한 적이 있다(TS-143).

- 워커 메모리가 85% 가 되면 [`mem-guard.sh`](../../sre/scripts/mem-guard.sh) 가 부하를 멈춘다. **`loadgen.sh` 로 돌릴 때만 자동으로 붙고 `run-load.sh` 에는 없다.** 이것 없이 시작하지 않는다.
- 이미 통과한 크기보다 크게 올리지 않는다.
- 처리량 시험과 장애 시험을 겹치지 않는다. 재는 동안 이미지를 빌드하지 않는다.
- 비교하려면 앞 실행과 옵션이 같은지 먼저 본다(TS-130).

방법과 지난 결과는 [`sre/README.md`](../../sre/README.md)와 [`sre/reports/README.md`](../../sre/reports/README.md)에 있다.

## 시험이 통과해도 모르는 것

| 확인하지 못하는 것 | 이유 |
|---|---|
| 실제 카드사와의 어긋남 | 결제가 모의 부품이고, 멱등 기록이 프로세스 메모리에 있다 |
| 기본 설정값이 맞는지 | 통합 시험은 예약 시간 등을 짧게 바꿔서 돈다 |
| 더 큰 장비에서의 속도 | 맥 한 대의 CPU 가 먼저 바닥난다 |
| 알림이 사람에게 닿는지 | 외부로 보내지 않는다(사용자 방침) |

## 시험을 새로 쓸 때

1. **고치기 전 코드에서 실패하는 것을 먼저 본다.** 통과만 하는 시험은 아무것도 지키지 않는다.
2. 통과시키려고 기대값을 느슨하게 바꾸지 않는다.
3. 동시에 일어나는 문제는 진짜 PostgreSQL, Redis 로 시험한다. 가짜로 바꾸면 잠금이 사라진다.
