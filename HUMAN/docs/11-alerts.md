# 11. 경보와 지표 사전

> 경보 이름을 보고 **뜻과 첫 행동**을 찾는 글이다. 규칙 파일 네 개(`observability/rules/`)의 경보 규칙 43개(이름은 42개)를 모두 실었다.

**경보는 아무에게도 오지 않는다.** 화면을 봐야 안다. [경보 목록](http://192.168.67.28:30909/alerts)과 [Grafana](http://192.168.67.28:30300)를 연다. VM 이 켜져 있을 때만 열린다.

```mermaid
flowchart LR
  A["경보가 보인다"] --> B{"cluster 가<br/>prod 인가"}
  B -->|"dev"| C["급하지 않다<br/>아침에 본다"]
  B -->|"prod · platform"| D{"심각도"}
  D -->|"critical"| E["지금 본다"]
  D -->|"warning"| F["손님 영향이<br/>있는지 본다"]
  D -->|"info · none"| G["알아만 둔다"]
  classDef red fill:#fadbd8,stroke:#c0392b,color:#1f2933
  class E red
```

여러 개가 함께 울리면 **노드 → DB·Redis·Kafka → 서비스** 순으로 본다. 앞의 것이 뒤의 것을 울린다. 명령은 [운영자 안내서](../../docs/guide/04-operator.md)에 있다.

## 늘 울리는 것

| 경보 | 이유 |
|---|---|
| `Watchdog` | 경보 장치가 살아 있다는 표시. **꺼지면 문제다** |
| `KafkaDLQNotEmpty` | 옛 실패 메시지가 남아 있다. 새것이 늘었는지만 본다 |

## 바로 볼 것 (critical)

### 서버와 클러스터

| 경보 | 울리는 조건 | 먼저 할 일 |
|---|---|---|
| `NodeNotReady` | 노드가 2분 넘게 준비 안 됨 | `infra/cluster/scripts/status.sh core` 로 VM 과 시계를 본다 |
| `RemoteClusterMetricsGap` | prod 지표가 2분 넘게 없음(dev 는 warning) | 서비스가 죽었다는 뜻은 아니다. 노드부터 본다 |
| `CollectorSilent` | prod 서비스 지표가 10분 동안 없음 | 수집기(`monitoring` 의 Alloy)를 본다 |
| `VaultSealedOrNotReady` | Vault 가 1분 넘게 준비 안 됨 | `secops/vault/scripts/init-unseal.sh`. 서비스는 Vault 없이도 돈다 |

### 데이터

| 경보 | 울리는 조건 | 먼저 할 일 |
|---|---|---|
| `CNPGNoPrimary` | 쓰기를 받는 DB 가 1분 넘게 없음 | 저절로 바뀌는 시간은 지났다. `prod-cp` VM 이 살아 있는지 본다 |
| `CNPGReplicaNotStreaming` | 복제본이 2분 넘게 못 따라감 | 켠 지 10분이 안 됐으면 기다린다. **`PostgresWalArchiveStuck` 이 함께 울리면 복제본을 지우지 않고 백업 저장소부터 고친다. dev 에서는 복제본 절차를 쓰지 않는다.** 그 밖에는 안내서의 절차를 확인부터 한다 |
| `PostgresWalArchiveStuck` | 백업 못 한 기록이 5개 넘게 10분 | 백업 저장소가 찼는지 본다([12번 문서](./12-kafka-and-storage.md)). 찼으면 **백업과 WAL 을 지우지 말고 바로 담당자를 부른다** |
| `RedisNoMaster` | 주 서버가 1분 넘게 없음 | Sentinel 이 새 주 서버를 뽑았는지 본다 |
| `RedisMultipleMasters` | 주 서버가 둘 이상 | **담당자를 부른다.** 재시작하지 않는다 |
| `RedisMemoryNearLimit` | 메모리 80% 넘음 | 부하 시험이 돌고 있으면 멈춘다. `FLUSHALL` 은 금지다 |

### 손님이 느끼는 것

| 경보 | 울리는 조건 | 먼저 할 일 |
|---|---|---|
| `CircuitBreakerOpen` | 차단기가 3분째 요청을 거절 | 경보에 적힌 차단기의 뒤쪽 서비스를 본다 |
| `SLOAvailabilityBurnRateFast` | 1시간과 5분 오류율이 모두 1.44% 넘음 | 경보의 `service` 를 보고, `http_server_requests_seconds_count` 를 `status` 별로 나눠 본다. 게이트웨이 지표는 `httpStatusCode` 다 |
| `SLOCatalogLatencyBurnRateFast` | 50ms 넘는 조회가 30% 넘음 | 조회 파드의 CPU 와 캐시 적중률을 본다 |

### 관측 도구 자신

| 경보 | 울리는 조건 | 먼저 할 일 |
|---|---|---|
| `ObsStackContainerOOMKilled` | 관측 도구가 메모리 부족으로 죽음 | 어느 도구인지 보고 한도를 확인한다 |
| `ObsStackPodCrashLoop` | 재시작을 되풀이하거나 이미지를 못 받음 | 로그를 본다 |
| `ObsStackPodNotReady` | 3분 넘게 준비 안 됨 | 〃 |
| `ObsStackTargetDown` | 지표를 3분 넘게 못 읽음 | 〃 |

이 네 개가 울리면 손님은 괜찮아도 **다른 경보를 믿을 수 없다.**

## 살펴볼 것 (warning)

### 서비스

| 경보 | 울리는 조건 | 뜻과 첫 행동 |
|---|---|---|
| `PodRestarting` | 15분 안에 재시작 | 마지막 종료 이유가 `OOMKilled` 인지 본다 |
| `PodNotReady` | 도는데 5분 넘게 준비 안 됨 | DB 나 Redis 에 못 붙는 경우가 많다 |
| `JVMHeapAbove80Percent` | 힙 80% 넘게 10분 | 힙 비율과 메모리 한도를 함께 본다(TS-126 · 148) |
| `HikariPoolPending` | DB 연결을 기다리는 요청이 2분 | 느린 쿼리나 DB 장애. 풀부터 늘리지 않는다(TS-060) |
| `CatalogP95Above50ms` | 조회 p95 50ms 넘게 10분 | 목표 미달 상태라 부하가 있으면 울린다 |
| `SLOAvailabilityBurnRateSlow` | 6시간과 30분 오류율이 모두 0.6% 넘음 | 조금씩 오래 실패하고 있다 |
| `SLOCatalogLatencyBurnRateSlow` | 느린 조회가 15% 넘음 | 〃 |
| `ScrapeTargetDown` | 지표를 5분 넘게 못 읽음 | 그 대상이 살아 있는지 본다 |
| `HubbleDropsPolicyDenied` | 정책이 막은 통신이 초당 1건 넘게 5분 | 새 통신 길을 정책에 빠뜨렸을 수 있다 |

### 이벤트

| 경보 | 울리는 조건 | 뜻과 첫 행동 |
|---|---|---|
| `OutboxBacklog` | 못 보낸 이벤트 50개 넘게 3분 | Kafka 를 본다. 이벤트는 DB 에 남아 있다 |
| `OutboxPublishFailures` | 발송 실패가 2분 | 〃 |
| `KafkaConsumerLagHigh` | 안 읽은 메시지 1,000개 넘게 5분 | 읽는 서비스가 죽었거나 느리다 |
| `KafkaDLQNotEmpty` | 실패 메시지가 하나라도 있음 | `dlq-replay.py` 로 새것이 있는지 본다 |

### 데이터

| 경보 | 울리는 조건 | 뜻과 첫 행동 |
|---|---|---|
| `RedisMasterChanged` | 15분 안에 주 서버가 바뀜 | 좌석 수를 확인한다. **그 전에 `smoke.sh` 를 돌리지 않는다** |
| `ExpiredReservationSettledConfirmed` | 만료된 예약이 이미 팔린 것이었음 | 위 경보의 흔적일 때가 많다. 좌석은 돌려놓지 않았으므로 정상 처리다 |
| `CNPGReplicationLagHigh` | 복제가 30초 넘게 5분 | 조회가 옛 값을 보여 줄 수 있다 |
| `PostgresBaseBackupFailed` | 전체 백업이 실패하고 30분째 성공 없음 | 백업 저장소를 본다. 찼으면 지우지 말고 담당자를 부른다 |

### 시계와 수집

| 경보 | 울리는 조건 | 뜻과 첫 행동 |
|---|---|---|
| `ClusterClockSkewSuspected` | 지표가 2분 넘게 늦음 | 시계가 늦거나 수집이 밀렸다. `fix-clock.sh` |
| `ClusterClockAhead` | 시계가 30초 넘게 앞섬 | dev 와 prod 가 함께 울리면 platform 의 시계가 늦은 것이다 |
| `PrometheusCollectionGap` | 10분 동안 수집이 듬성듬성함 | 맥이 잠들었을 수 있다 |
| `PrometheusRuleEvalMissed` | 규칙 계산을 건너뜀 | Prometheus 가 바쁘다 |
| `ObsStackContainerRestarting` | 관측 도구가 재시작 | 이유를 본다 |
| `ObsStackMemoryNearLimit` | 관측 도구 메모리 85% 넘게 5분 | 곧 죽을 수 있다 |

### 알아만 두는 것 (info)

`InventoryConfirmCapacityRejectSurge` 는 DB 가 상한 넘는 판매를 5분에 20건 넘게 막았다는 뜻이다. 막는 장치가 일하고 있지만, 그만큼 **결제한 뒤 환불되는 손님**이 있다. Redis 의 좌석 수가 부풀어 있는지 본다.

## 울리지 않는 것

**경보가 없다고 정상은 아니다.** 규칙이 없는 것들이다.

| 놓치는 일 | 대신 보는 것 |
|---|---|
| 끊긴 결제의 자동 환불이 실패 | `orders_abandoned_total`, [런북](../../sre/runbooks/interrupted-orders.md) |
| 장부 대조가 어긋남 | `ledger_reconciliation_mismatches`. 새벽 3시 30분에만 바뀌고 파드가 다시 뜨면 0이 되므로, **0이라고 정상은 아니다.** 사라진 이벤트는 여기에도 안 잡힌다 |
| 서버 디스크가 참 | [12번 문서](./12-kafka-and-storage.md)의 명령 |
| 맥의 CPU 가 바닥남 | 맥에서 직접 본다. VM 지표에는 없다(TS-140) |

일부 경보는 조건을 시험 자료로만 확인했고 **실제 장애로 울려 보지 않았다**(TS-145).

## 업무 지표 사전

Prometheus 에서 쓰는 이름이다. `_total` 은 계속 늘어나는 수라 `rate()` 나 `increase()` 로 본다.

| 지표 | 뜻 | 볼 때 |
|---|---|---|
| `orders_placed_total{result}` | 주문의 끝: `paid` `sold_out` `payment_failed` `replay` 등 | 무엇이 늘었는지 가장 먼저 |
| `orders_refund_started_total{reason}` | 환불을 시작한 이유 | 402 가 늘 때 |
| `orders_abandoned_total{result}` | 끊긴 주문 정리 결과 | `error`, `mismatch` 가 있으면 사람이 본다 |
| `orders_confirm_uncertain_total{resolved}` | 좌석 확정의 답을 못 받은 건 | 재고 서비스가 느릴 때 |
| `inventory_reserve_total{result}` | 좌석 예약 결과. `1` 성공, `2` 같은 예약의 재요청, `0` 자리 부족, `-1` 재고 미등록, `-2` 이미 풀렸거나 만료, `price_mismatch` `price_not_set` 금액 거절, `confirmed_replay` 이미 확정 | 매진과 미등록을 가를 때 |
| `inventory_confirm_refused_total{reason}` | 확정 거절: `expired` `not_found` `not_active` | 〃 |
| `inventory_confirm_rejected_total` | DB 가 상한 초과로 거절 | Redis 의 수가 틀렸을 때 |
| `inventory_expired_restored_total` | 만료돼 돌아온 좌석 | 결제가 중간에 끊길 때 |
| `queue_length` · `queue_admitted_total` | 줄 길이, 들어간 사람 | 판매 시작 직후 |
| `outbox_pending` | 아직 못 보낸 이벤트 | Kafka 가 이상할 때 |
| `ledger_journal_posted_total` | 적은 전표 | 주문 수와 비교 |
| `kafka_consumer_dropped_total` | **버린 메시지** | 0이 아니면 설정이 빠졌다 |
| `catalog_cache_total{result}` | 캐시 적중 | 조회가 느릴 때 |

바로 써 볼 식:

```promql
sum by (result) (rate(orders_placed_total{cluster="prod"}[5m]))
max by (service) (outbox_pending{cluster="prod"})
sum by (result) (increase(orders_abandoned_total{cluster="prod"}[1h]))
```

## 대시보드

| 대시보드 | 이럴 때 |
|---|---|
| Ticketing / 서비스 RED | 요청 수, 오류율, 지연. **처음 여는 화면** |
| Ticketing / 비즈니스 · 미들웨어 | 대기열, 재고, 주문, 장부, Kafka |
| Ticketing / JVM · HikariCP | 메모리와 DB 연결 |
| Ticketing / 클러스터 · 노드 · HPA | 파드 수와 노드 자원 |
| Ticketing / 네트워크 (Hubble eBPF) | 막힌 통신 |

## 경보를 고칠 때

1. `observability/rules/` 의 파일을 고친다.
2. `tests/alerts_test.yaml` 에 **울려야 하는 경우와 울리지 않아야 하는 경우**를 넣는다.
3. `observability/rules/check.sh` 를 돌린다.
4. 이 문서의 표를 고친다.
