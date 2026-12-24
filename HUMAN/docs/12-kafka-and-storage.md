# 12. Kafka 장애와 저장 공간 부족

> 당직자와 운영자를 위한 글이다. **겪은 일과 겪지 않은 일을 나눠 적었다.** "설정으로 판단"은 실제로 시험하지 않았다는 뜻이다.

**Kafka 가 멈춰도 주문은 받는다.** 이벤트가 DB 에 쌓였다가 나중에 나간다. **디스크가 차면 주문이 멈춘다.** 그래서 저장 공간이 더 급하다.

```mermaid
flowchart LR
  K["Kafka 멈춤"] --> K1["주문은 계속<br/>이벤트는 DB 에 쌓임"] --> K2["장부 · 좌석 복원 ·<br/>감사가 늦어짐"]
  D["DB 디스크 참"] --> D1["DB 가 멈춤"] --> D2["주문 중단"]
  R["Redis 메모리 참"] --> R1["예약과 확정 거절"] --> R2["주문 실패 · 환불"]
  classDef warn fill:#fdebd0,stroke:#b9770e,color:#1f2933
  classDef bad fill:#fadbd8,stroke:#c0392b,color:#1f2933
  class K1,K2 warn
  class D1,D2,R1,R2 bad
```

아래 명령은 저장소 맨 위 폴더에서 실행하고, 모두 **읽기만 한다.**

```bash
export K=infra/cluster/kubeconfig
kf() { kubectl --kubeconfig $K/prod.yaml -n data exec kafka-main-dual-0 -c kafka -- "$@"; }
```

`kafka-main-dual-0` 이 죽었으면 번호를 1이나 2로 바꾼다. 다만 `verify.sh` 와 `dlq-replay.py` 는 0번에 고정돼 있어 0번이 살아난 뒤에 쓴다. 명령 뒤의 `#` 설명에서 오류가 나면 `setopt interactive_comments` 를 먼저 실행한다.

---

## 1부. Kafka

### 몇 대가 죽었나

prod 는 3대가 같은 데이터를 나눠 갖고, 쓰기는 **2대 이상**이 받아야 성공한다.

| 살아 있는 수 | 보내기 | 읽기 | 근거 |
|---|---|---|---|
| 3 | 된다 | 된다 | 평소 |
| 2 | 된다 | 된다 | 시험했다: 주문 4,800건 유실 0, 회복 약 18초(12-05 버전, 1회) |
| 1 | 안 된다 | 확인하지 않았다 | 설정으로 판단(`min.insync.replicas: 2`) |
| 0 | 안 된다 | 안 된다 | 설정으로 판단 |

dev 는 1대뿐이라 죽으면 바로 멈춘다.

### 확인 순서

```bash
kubectl --kubeconfig $K/prod.yaml -n data get pods -l strimzi.io/cluster=kafka-main -o wide
kf /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:9092 --describe --under-replicated-partitions
kf /opt/kafka/bin/kafka-consumer-groups.sh --bootstrap-server localhost:9092 --describe --all-groups
```

둘째 명령은 **아무것도 나오지 않는 것이 정상**이다. 셋째 명령에서는 `LAG` 을 본다. 0에 가까우면 정상이다.

```mermaid
flowchart TB
  A{"브로커 3대가<br/>Ready 인가"}
  A -->|"아니오"| B{"왜 안 뜨나"}
  B -->|"Pending"| B1["노드에 자리가 없다<br/>TS-049"]
  B -->|"재시작 반복"| B2["로그에서 연결 시간 초과를 본다<br/>네트워크 정책 TS-094"]
  B -->|"OOMKilled"| B3["노드 메모리와 부하 시험을 본다<br/>TS-143"]
  A -->|"예"| C{"LAG 이<br/>쌓이나"}
  C -->|"그렇다"| C1["읽는 서비스의<br/>파드와 로그"]
  C -->|"아니다"| D["outbox_pending 이<br/>줄어드는지 본다"]
```

### 증상별

| 증상 | 뜻 | 할 일 |
|---|---|---|
| 브로커 한 대가 재시작 | 저절로 회복한다 | 지켜본다. 시험에서는 밀린 이벤트가 550개까지 쌓였고, 주문이 계속 들어오는 중에 71초 뒤 0으로 돌아왔다 |
| 재시작한 브로커**만** 안 뜬다 | 뜰 때만 필요한 통신이 막혔다 | [`30-kafka.yaml`](../../secops/policies/cilium-data/30-kafka.yaml) 에 `kube-apiserver` 로 나가는 길이 있는지 본다 |
| 한 그룹의 `LAG` 만 늘어난다 | Kafka 가 아니라 그 서비스의 문제다 | 로그와 DB 연결을 본다 |
| 특정 메시지에서 멈춘 듯하다 | 재시도 중이다. 실패하면 DLQ 로 옮기고 넘어간다 | DLQ 를 본다 |
| 메시지를 보내는데 토픽이 없다고 한다 | 자동으로 생기지 않는다 | `topics.yaml` 에 선언한다 |

### 하지 말 것

- **남은 브로커를 재시작하지 않는다.** 2대일 때 하나를 더 끄면 쓰기가 멈춘다.
- 브로커의 볼륨(PVC)을 지우지 않는다.
- 소비자의 읽은 위치를 손으로 옮기지 않는다. 앞으로 옮기면 장부가 빠진다. 뒤로 옮기는 것은 중복을 걸러 주므로 덜 위험하지만 담당자와 함께 한다.
- `outbox` 표를 비우지 않는다. 아직 못 보낸 이벤트가 들어 있다.

### 다 나았는지 보기

1. 둘째 명령의 출력이 비어 있다.
2. `outbox_pending` 이 0 근처다.
3. 모든 그룹의 `LAG` 이 0 근처다.
4. DLQ 에 **새로** 들어온 것이 없다(`infra/ops/dlq-replay.py prod --since <장애 시작 시각>`).
5. `infra/data-ha/scripts/verify.sh prod` 가 `PASS` 다. 확인용 메시지를 전용 토픽에 하나 쓴다.

---

## 2부. 저장 공간

### 무엇이 어디에 얼마나 있나

| 저장소 | 선언한 크기(prod) | 차면 | 저절로 줄어드나 |
|---|---|---|---|
| PostgreSQL 데이터 | 15Gi × 3 | 주문이 멈춘다 | **아니오.** `outbox` 와 `processed_events`, 감사 기록이 계속 는다 |
| PostgreSQL WAL(변경 기록) | 5Gi × 3 | 〃 | 백업이 되면 준다. 백업이 막히면 쌓인다 |
| Kafka | 15Gi × 3 | 브로커가 멈춘다 | 예. 본 토픽 7일, DLQ 30일 |
| Redis | 메모리 400MB | 예약과 확정이 거절된다 | 확정 기록은 10분 뒤. 대기열 손님 명단은 줄지 않는다 |
| 백업 저장소 | 20Gi(볼륨 상한 28GB) | 백업이 멈춘다 | 14일 지난 백업부터 |

**선언한 크기는 실제로 막아 주지 않는다.** `local-path` 는 노드의 디스크를 그대로 쓴다. 그래서 한 저장소가 커지면 **같은 노드의 다른 것까지** 함께 막힌다. prod 워커의 디스크는 각 80GB 다.

### 확인

```bash
# 노드별 남은 공간. local-path 라서 볼륨이 아니라 노드 디스크의 값이 나온다
for i in 1 2 3; do kubectl --kubeconfig $K/prod.yaml -n data exec pg-main-$i -c postgres -- df -h /var/lib/postgresql/data; done

# 어느 DB 가 큰가 (주 서버가 아니어도 된다)
kubectl --kubeconfig $K/prod.yaml -n data exec pg-main-1 -c postgres -- psql -U postgres -c \
  "select datname, pg_size_pretty(pg_database_size(datname)) from pg_database order by pg_database_size(datname) desc"

# 백업 저장소가 찼는가
kubectl --kubeconfig $K/platform.yaml -n backup logs statefulset/minio --since=1h | grep "no free volumes"
```

**노드 디스크를 보는 경보는 없다**([남은 문제](../../docs/open-issues.md) 24번). 부하 시험을 오래 한 뒤에는 직접 확인한다. 노드의 디스크가 거의 차면 쿠버네티스가 파드를 내쫓기 시작한다(일반 동작이고 여기서 겪지는 않았다).

### 겪은 일 1: 백업 저장소가 찼다 (TS-141)

```mermaid
flowchart LR
  A["부하 시험을 20번 넘게"] --> B["변경 기록 16.5GB"] --> C["볼륨 30개가 다 참"] --> D["백업 4시간 반 중단"] --> E["볼륨 56개로<br/>백업 재개"]
  classDef bad fill:#fadbd8,stroke:#c0392b,color:#1f2933
  classDef ok fill:#d5f5e3,stroke:#1e8449,color:#1f2933
  class D bad
  class E ok
```

- 디스크는 45% 만 차 있어서 용량 문제로 보이지 않았다. 저장소 로그의 `no free volumes left` 로 알았다.
- **그동안의 변경 기록은 DB 디스크에만 있었다.** 그때 클러스터를 잃었다면 복구할 수 없었다.
- 지금은 못 보낸 WAL 이 5개를 넘은 채 10분이 지나면 `PostgresWalArchiveStuck` 이 울린다.
- 볼륨을 또 늘리는 것은 노드의 남은 디스크를 먼저 보고 정한다.

### 겪은 일 2: Redis 메모리가 찼다 (TS-139)

확정 기록을 24시간 두었더니 약 47만 건에서 400MB 가 찼다. 쓰기가 거절돼 주문 4,808건이 환불됐다. 지금은 10분만 둔다. `RedisMemoryNearLimit` 이 80% 에서 울린다.

### 급할 때와 지울 수 있는 것

| 지워도 되나 | 대상 | 이유 |
|---|---|---|
| **안 된다** | WAL 파일, `outbox` 의 안 보낸 줄, Redis 의 `stock:` `resv:` | 데이터를 잃거나 좌석이 어긋난다 |
| **안 된다** | 장부의 전표 | DB 가 막아 두었고, 지우면 장부가 아니다 |
| 담당자와 함께 | `sent_at` 이 있는 오래된 `outbox` 줄 | 이미 보냈다. 지우는 도구는 아직 없다 |
| 담당자와 함께 | 오래된 `processed_events` | **메시지가 남아 있을 수 있는 기간(본 토픽 7일 + 재시도 3일 + DLQ 30일 = 40일)보다 짧게 지우면** 다시 보낸 메시지가 두 번 처리될 수 있다 |
| 된다 | `loadgen` 의 Job | 시험 도구다. `sre/scripts/loadgen.sh clean --cluster prod`. **돌고 있는 시험도 함께 지운다** |

PostgreSQL 은 줄을 지워도 디스크를 바로 돌려주지 않는다. 급한 불을 끄는 방법이 아니라 미리 하는 정리다.

## 이 문서가 다루지 못한 것

- 브로커 2대 이상이 함께 죽는 일, 노드 디스크가 실제로 가득 차는 일은 **일으켜 보지 않았다.**
- 원본: [Kafka 시험](../../sre/reports/README.md) §7.3, [TS-094 · 139 · 141](../../docs/troubleshooting/README.md), [`infra/data-ha`](../../infra/data-ha/README.md)
