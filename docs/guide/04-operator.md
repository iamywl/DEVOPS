# 4. 증상별 대처

> 운영을 맡은 사람을 위한 글이다. 모든 명령은 저장소 맨 위 폴더에서 실행한다. 명령은 스크립트와 설정을 읽고 확인했으며, "써 보지 않음"이라고 적은 것은 실제로 돌려 본 적이 없다.

**무엇이 문제인지 모르겠으면 아래 순서로 본다.** 앞에서 실패한 것이 원인일 때가 많다. 경보는 밖으로 보내지 않으므로 [울린 경보 목록](http://192.168.67.28:30909/alerts)이나 [Grafana](http://192.168.67.28:30300)에서 직접 본다. 두 화면이 안 열리면 전부 멈춘 것일 수 있으니 1)부터 본다.

> **경보의 `cluster` 를 먼저 본다.** 아래 명령은 대부분 prod 용이다. dev 경보면 `prod` 를 `dev` 로 바꾸되, "복제본 다시 만들기"는 dev 에서 하지 않는다.
>
> 이 글의 **담당자**는 이 저장소의 주인이다. 당직을 넘길 때 연락 방법을 여기에 적어 둔다.

1) VM 과 노드, 시계. 2) PostgreSQL, Redis, Kafka(업무 데이터는 바꾸지 않는다).

```bash
export K=infra/cluster/kubeconfig
infra/cluster/scripts/status.sh core
infra/data-ha/scripts/verify.sh prod
```

둘 다 정상이면 3) 주문 전체 흐름을 본다. **이 점검은 읽기만 하지 않는다.**

- 하는 일: 시험 주문 1건을 넣고, `evt-1001/VIP` 의 재고를 100 으로, 판매 수를 0 으로 되돌린다.
- 하면 안 될 때: 그 좌석을 파는 중일 때. 이미 판 좌석이 다시 팔릴 수 있다. `RedisMasterChanged` 뒤 좌석 수를 확인하기 전에도 하지 않는다.

```bash
infra/k8s/scripts/smoke.sh prod
```

1)의 정상은 `RUNNING` 이 모두 `yes`, `DRIFT` 가 모두 `-`, 시계 차이 2초 이내, 노드 9개 `Ready` 다. VM 이 꺼져 있어도 종료 코드는 0 이므로 화면을 읽어야 한다.

```mermaid
flowchart TB
  A["이상하다"] --> B{"1) status 가<br/>정상인가?"}
  B -->|"아니오"| B1["맥이 잠들었거나 VM 이 꺼짐<br/>→ 가"]
  B -->|"예"| C{"2) verify 가<br/>PASS 인가?"}
  C -->|"아니오"| C1["FAIL 줄의 이름을 본다<br/>cnpg → 나 · redis → 다<br/>kafka → 라<br/>data.pods → 파드 이름으로 고른다<br/>section → 점검이 중간에 멈춤"]
  C -->|"예"| D{"3) smoke 가<br/>PASS 인가?"}
  D -->|"아니오"| D1["catalog.cache → 다<br/>outbox, kafka → 라<br/>나머지 → 마"]
  D -->|"예"| E["지금은 정상<br/>Grafana 에서 지난 기록을 본다"]
  classDef act fill:#fdebd0,stroke:#b9770e,color:#1f2933
  class B1,C1,D1 act
  style E fill:#d5f5e3,stroke:#1e8449,color:#1f2933
```

## 가. 전부 응답이 없다

맥 덮개를 닫았거나 VM 을 끈 경우다. 켜기, 시계, Vault, 점검을 한 번에 한다.

```bash
(cd infra/ops && ansible-playbook resume.yml)
```

prod 는 `verify.sh` 까지만 하고 smoke 는 돌리지 않는다. smoke 가 `evt-1001/VIP` 의 재고를 초기화하기 때문이다. 그 좌석을 팔고 있지 않은 것이 **확실할 때만** 맨 위의 smoke 를 따로 돌린다. 모르면 하지 않고 담당자에게 넘긴다.

VM 9대가 모두 꺼진 상태에서 한 번 실행해 **9분 19초** 만에 끝났다(2026-12-23). 점검 단계는 서비스가 뜨는 동안 몇 번 실패하고 스스로 다시 시도한다. 막히면 [`HOWTOUSE.md`](../../HOWTOUSE.md) §2 의 수동 순서로 한다.

- 맥이 약 15분 잠들었던 사고에서는 완전히 정상이 되기까지 34분이 걸렸다. [그때의 기록](../../sre/runbooks/2026-12-04-host-sleep.md)
- `verify.sh` 가 `cnpg.replication.streaming` 에서 실패하면 자동화도 거기서 멈춘다. 10분 뒤 `verify.sh dev`, `verify.sh prod` 를 따로 본다. dev 만 실패하면 지우지 말고 아침에 넘긴다. prod 가 그래도 실패할 때만 "나"의 복제본 다시 만들기로 간다.
- 켠 직후 몇 분은 DB 주 서버가 바뀌거나 파드가 늘었다 줄 수 있다. 정상이다.
- `status.sh` 의 `CURRENT_IP` 가 `?` 면 아직 주소를 못 읽은 것이다. 1~2분 뒤 다시 본다.
- `CURRENT_IP` 에 다른 주소가 찍히고 `DRIFT` 가 `-` 가 아니면 VM 주소가 바뀐 것이다. `stop.sh core` → `01-vms-up.sh core` → `status.sh core` 로 다시 확인한다(모두 `infra/cluster/scripts/`). `-` 로 돌아오면 `resume.yml` 로 마무리한다. 그래도 `DRIFT` 면 멈추고 담당자를 부른다. **`destroy.sh` 는 실행하지 않는다. 주문 데이터가 지워진다.**

## 나. PostgreSQL

```mermaid
flowchart LR
  A["주 서버가 죽음"] --> B["다른 서버가<br/>자동으로 이어받음"] --> C["약 27~33초 뒤<br/>주문 재개"]
  D["백업이 밀림"] --> E["저장소가 찼는지 확인"] --> F["복원 훈련으로<br/>백업 확인"]
```

| 증상, 경보 | 먼저 할 일 |
|---|---|
| 주문이 30초쯤 503 | 1분까지 기다린다. 자동으로 바뀐다. [런북](../../sre/runbooks/cnpg-primary-failover.md) |
| `CNPGReplicaNotStreaming` | 아래 "복제본 다시 만들기" |
| `CNPGNoPrimary` | `kubectl --kubeconfig $K/prod.yaml -n data get cluster.postgresql.cnpg.io,pods`. 이 경보가 울렸다면 자동 전환 시간은 이미 지났다. 바로 `prod-cp` VM 이 살아 있는지 본다. 이 VM 이 죽으면 자동으로 이어받지 못한다 |
| `PostgresWalArchiveStuck`, `PostgresBaseBackupFailed` | 아래 "백업 저장소가 찼는지 보기" [TS-141](../troubleshooting/README.md#ts-141--백업-저장소가-차서-wal-보관이-멈췄다) |
| 백업이 쓸 만한지 모르겠다 | `(cd infra/ops && ansible-playbook restore-drill.yml)`. 약 2분 |

### 백업 저장소가 찼는지 보기

```bash
kubectl --kubeconfig $K/platform.yaml -n backup logs statefulset/minio --since=1h | grep "no free volumes"
```

- **줄이 나오면** 저장소가 찬 것이다. 백업이나 WAL 을 지우지 말고 **바로 담당자를 부른다.** 볼륨 수는 이미 한 번 늘렸고 디스크 여유가 작다(TS-141).
- **줄이 없으면** `infra/data-ha/scripts/verify.sh platform` 을 본다. `FAIL` 이면 저장소가 죽은 것이다. `PASS` 인데 경보가 계속되면 담당자를 부른다.

미루면 안 된다. 보관하지 못한 기록이 DB 노드의 디스크에 쌓이고, 디스크가 차면 DB 가 멈춘다.

저장소를 고친 뒤에는 `PostgresWalArchiveStuck` 이 꺼지고 `verify.sh prod` 의 `cnpg.continuous-archiving` 이 `PASS` 인지 본다. 복제본은 대개 스스로 돌아온다. 10분 뒤에도 돌아오지 않을 때만 아래로 간다.

### 복제본 다시 만들기

**하면 안 되는 때가 있다.**

- `PostgresWalArchiveStuck` 이 함께 울리면 지우지 않는다. 위의 저장소 절부터 끝낸다. 보관되지 않은 기록을 잃을 수 있다.
- 켠 지 10분이 안 됐으면 기다린다.
- dev 는 PostgreSQL 이 2대뿐이라 이 절차를 쓰지 않는다.

먼저 고장 난 번호를 찾는다. `verify.sh prod` 의 `data.pods.ready` 나 아래 목록에서 `Ready` 가 아닌 `pg-main-번호` 다.

```bash
kubectl --kubeconfig $K/prod.yaml -n data get pods -l cnpg.io/cluster=pg-main
```

그 번호로 **확인부터** 한다. 이 명령은 아무것도 지우지 않는다.

```bash
infra/ops/rebuild-replica.sh 번호
```

`확인됨` 이 나오면 같은 명령 끝에 `--apply` 를 붙인다. 지우기 직전에 상태를 다시 읽고, 다음 중 하나라도 해당하면 `멈춤` 을 찍고 지우지 않는다.

- 그 번호가 지금의 주 서버이거나, 주 서버가 바뀌는 중이다
- 그 번호가 주 서버에 정상으로 붙어 있다
- 정상인 다른 복제본이 없다
- 백업 보관이 고장 나 있거나, 상태를 읽지 못했다

`멈춤` 이 나오면 손으로 지우지 말고 담당자를 부른다.

이 순서로 한 번 복구한 기록이 [TS-047](../troubleshooting/README.md#ts-047--cnpg-레플리카-pg-main-3-타임라인-분기)에 있다. **그 기록의 명령은 복사하지 않는다.** 그날의 번호가 적혀 있다. 스크립트는 가짜 명령으로 조건만 시험했고 실제 클러스터에서는 써 보지 않았다.

## 다. Redis

| 증상, 경보 | 먼저 할 일 |
|---|---|
| `RedisMemoryNearLimit` | 100% 가 되면 주문이 실패한다. 부하 시험이 돌고 있으면 멈춘다(표 아래). [TS-139](../troubleshooting/README.md#ts-139--확정-예약이-redis-를-가득-채워-주문이-무너진다) |
| `RedisMasterChanged` | smoke 보다 먼저 좌석 수를 확인한다(읽기만): 표 아래 명령. [런북](../../sre/runbooks/redis-failover-oversell.md) |
| `RedisMultipleMasters` | 주 서버가 둘이라 재고가 따로 바뀌고 있을 수 있다. **바로 담당자를 부른다.** Redis 를 지우거나 재시작하지 않는다 |
| `RedisNoMaster` | `kubectl --kubeconfig $K/prod.yaml -n data exec redis-0 -c sentinel -- redis-cli -p 26379 sentinel get-master-addr-by-name mymaster` 로 주 서버가 뽑혔는지 본다 |
| smoke 의 `catalog.cache.*` 실패, 조회 캐시만 계속 실패 | 카탈로그의 옛 파드를 하나씩 지운다. `kubectl --kubeconfig $K/prod.yaml -n ticketing get pods` 로 이름을 보고 `delete pod <이름>`. 새 파드가 `Ready` 가 된 뒤 다음 것을 지운다. [TS-051](../troubleshooting/README.md#ts-051--redis-페일오버-후-카탈로그-일부-파드가-새-master-를-못-따라감) |

**부하 시험 멈추기**

```bash
kubectl --kubeconfig $K/prod.yaml -n loadgen get jobs
sre/scripts/loadgen.sh clean --cluster prod
```

첫 줄에서 `COMPLETIONS` 가 덜 찬 것이 있으면 도는 중이다. 둘째 줄은 `loadgen` 의 Job 을 모두 지운다.

확정 기록은 10분 뒤 지워지므로 메모리는 저절로 줄어든다. **`FLUSHALL` 은 금지다.** 재고와 예약이 들어 있다.

**좌석 수 확인**(최대 3분, 읽기만). 공연, 좌석, 처음 재고를 바꿔 넣는다.

```bash
sre/scripts/verify-invariants.sh --cluster prod --event evt-2001 --sku VIP --initial 600
```

| 결과 | 할 일 |
|---|---|
| `I1`, `I4b`, `I4h` 가 `FAIL` | 정원보다 많이 팔렸을 수 있다. **바로 담당자를 부른다** |
| 그 밖의 항목만 `FAIL` | 주문이 도는 중이거나 주 서버가 막 바뀌었으면 잠깐 어긋날 수 있다. 주문이 잦아든 뒤 **6분 이상** 지나 다시 돌린다. 또 `FAIL` 이면 담당자를 부른다 |

**판매를 직접 멈추지 않는다.** 정해진 중지 방법이 아직 없다. 주문 파드를 지우거나 0개로 줄이면 결제 도중 끊긴 주문이 생긴다([남은 문제 16번](../open-issues.md)).

단, smoke 가 쓰는 `evt-1001/VIP` 는 재고만 초기화되고 주문은 쌓이므로 사고가 없어도 `FAIL` 이 난다.

## 라. Kafka 와 실패 메시지

`KafkaDLQNotEmpty` 는 처리하지 못한 메시지가 있다는 뜻이다.

```mermaid
flowchart LR
  A["DLQ 경보"] --> B["새 실패가<br/>있나?"]
  B -->|"없다"| C["그대로 둔다<br/>30일 뒤 사라짐"]
  B -->|"있다"| D["원인을 찾아<br/>고친다"] --> F["--apply 로<br/>재처리"]
```

**1. 새 실패가 있는지 본다.** 목록만 보고 아무것도 바꾸지 않는다. 시각은 이미 처리한 것 다음부터다.

```bash
infra/ops/dlq-replay.py prod --since 2026-12-23T14:00
infra/ops/dlq-replay.py dev --since 2026-12-05T00:00
```

모든 줄이 `대상 0`, `형식 오류 0` 이면 옛 메시지뿐이니 그대로 둔다. prod 의 2026-12-23 분은 재처리했고, dev 의 24건은 12-04 초기 시험 것이라 재처리할 수 없다([기록](../open-issues.md)).

**2. 하나라도 있으면 원인을 본다.** 돌려놓지 못한 좌석이나 빠진 장부일 수 있다. 무시하면 30일 뒤 원본이 사라진다.

```bash
for s in settlement-ledger-service notification-audit-worker inventory-lock-service; do
  kubectl --kubeconfig $K/prod.yaml -n ticketing logs -l app.kubernetes.io/name=$s --since=24h --tail=-1 | grep "after failure"
done
```

**3. 원인을 고친 뒤 다시 처리한다.** 1번 명령에 `--apply` 를 붙인다. 이 옵션은 아직 써 보지 않았으니 담당자와 함께 한다.

다시 처리해도 경보는 꺼지지 않는다. DLQ 에 원본이 남기 때문이다.

## 마. 서비스

| 사용자가 받은 응답 | 뜻 | 할 일 |
|---|---|---|
| 403 | 입장 토큰이 없거나 만료 | 대기열을 다시 통과한다 |
| 402 | 결제 실패로 끝난 주문 | 다시 사려면 새 키로 주문한다 |
| 409 `SOLD_OUT` | 매진 | 처음 받은 응답이면 정상이다. **500 이나 응답 없음 뒤에 받았으면 담당자에게 넘긴다** |
| 409 `REQUEST_IN_PROGRESS` | 같은 주문을 아직 처리 중 | 잠시 뒤 같은 키로 다시 보낸다 |
| 422 (금액) | 금액이 좌석 가격과 다름 | 금액을 고쳐 같은 키로 다시 보낸다 |
| 422 (다른 주문) | 같은 키로 다른 내용을 보냄 | 새 키를 쓴다 |
| 429 | 요청이 너무 잦음 | 잠시 뒤 다시 보낸다 |
| 500, 응답 없음 | 결과를 모르는 상태 | **같은 멱등키로** 다시 보낸다 |
| 503 | 재고·DB 장애 또는 차단기 작동 | **같은 멱등키로** 다시 보낸다 |

**새 키로 보내면 새 주문이 된다.** 끝난 주문을 같은 키로 다시 보내면 지난 결과를 준다(매진과 결제 실패도 마찬가지다). 결제 도중 끊긴 주문은 같은 키로 재시도하면 이어서 완료되거나 환불된다. **재시도하지 않으면 15분 뒤에 자동으로 환불된다**(이유 `ORDER_ABANDONED`).

> **자동 환불에서 빠지는 것**: 주문 0.2.13 이하가 만든 결제 기록에는 멱등키가 없어 자동으로 찾지 못한다. 손님이 같은 키로 재시도하면 그때 환불된다. 로그에 `refund it by hand` 가 나오면 담당자에게 넘긴다. 확인하는 명령은 [런북](../../sre/runbooks/interrupted-orders.md)에 있다.

## 바. 그 밖의 심각한 경보

| 경보 | 먼저 할 일 |
|---|---|
| `VaultSealedOrNotReady` | `secops/vault/scripts/init-unseal.sh`. 이미 풀려 있으면 아무것도 바꾸지 않는다 |
| `NodeNotReady` | `infra/cluster/scripts/status.sh core`. VM 이 꺼졌거나 시계가 어긋났으면 "가"로 간다 |
| `CircuitBreakerOpen` | 경보에 적힌 서비스의 파드를 본다. 주문이 몰린 것이라면 [런북](../../sre/runbooks/gateway-bulkhead-503.md) |
| `RemoteClusterMetricsGap`, `CollectorSilent` | 지표가 끊긴 것이다. 서비스가 죽었다는 뜻은 아니다. `infra/cluster/scripts/status.sh core` 부터 본다 |
| `SLOAvailabilityBurnRateFast`, `SLOCatalogLatencyBurnRateFast` | 오류나 느린 조회가 빠르게 늘고 있다. 맨 위 1)과 2)부터 본다 |

이 밖에 관측 도구 자신의 경보(`ObsStack…`)가 있다. PostgreSQL 이나 Redis 의 주 서버가 없다는 경보와 Redis 주 서버가 둘이라는 경보는 2026-12-23 밤에 고친 규칙을 적용했다([TS-145](../troubleshooting/README.md)). **실제 장애로 울려 보지는 않았으므로** 의심되면 경보가 없어도 2) `verify.sh` 로 확인한다.

## 하면 안 되는 것

```mermaid
flowchart LR
  A["DB 를 손으로 고치기"] --> X["좌석과 장부가<br/>어긋난다"]
  B["노드 메모리 85% 넘게<br/>부하 걸기"] --> Y["DB 와 Kafka 가<br/>재시작한다"]
  C["같은 태그로<br/>이미지 다시 올리기"] --> Z["옛 이미지가<br/>계속 돈다"]
  classDef bad fill:#fadbd8,stroke:#c0392b,color:#1f2933
  class X,Y,Z bad
```

접속 주소와 비밀번호 확인 방법은 [`HOWTOUSE.md`](../../HOWTOUSE.md) §3 에 있다.
