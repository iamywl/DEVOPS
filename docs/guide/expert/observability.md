# 관측 심화 — 수집, 추적, 알림을 어디까지 믿을 수 있나

## 1. 결론

- **추적은 Kafka 를 건너 이어진다.** Outbox 행에 `traceparent` 를 저장하고 릴레이가 되살린다. 201 주문 1,000건이 모두 한 trace 로 연결됐다(0.2.4, 부하 1회, 2026-12-05).
- **읽기는 대부분 추적에 남지 않는다.** 5,000 RPS 시험의 802,346건 중 카탈로그까지 온 것은 약 1,785건이다([원본](../../../sre/reports/01-read-spike-edge-cache/README.md), `after-5000-a`, 카탈로그 0.2.11, 2026-12-23). 나머지는 Nginx 캐시가 답했다. 현재 SLO 는 사용자가 겪는 품질이 아니라 캐시를 통과한 요청의 품질을 잰다.
- **알림 규칙 4개는 울릴 수 없었다.** `CNPGNoPrimary`, `RedisNoMaster`, `PrometheusCollectionGap`, `ClusterClockAhead` 다. 2026-12-23 에 고치고 발화 시험을 붙여 그날 밤 클러스터에 적용했다([TS-145](../../troubleshooting/README.md)). 실제 장애로 울려 보지는 않았다. §4 의 표는 **옛 식**과 **지금 식**을 나눠 적는다.
- **알림은 사람에게 가지 않는다.** 수신자가 `null` 이다. 규칙을 늘려도 누군가 화면을 보지 않으면 탐지 시간은 줄지 않는다.
- 먼저 고칠 것은 도구가 아니라 **외부 알림과 Nginx 단의 SLI** 다. 현재 버전과 Gate 판정은 [`PROGRESS.md`](../../../PROGRESS.md)에 있다.

## 2. 수집 경로와 클러스터 경계

```mermaid
flowchart LR
  MW["PG · Redis · Kafka<br/>Nginx · Hubble"] --> AL["Alloy<br/>(각 클러스터)"]
  APP["앱 7개"] --> AL
  AL -->|"지표"| PR[("Prometheus<br/>:30909")]
  AL -->|"로그"| LO[("Loki<br/>:30310")]
  APP -->|"trace, prod 만"| OT["OTel Collector<br/>:30317"] --> TE[("Tempo")]
  APP -->|"prod 5개 서비스"| SC[("Scouter<br/>:30610")]
  TE -->|"span-metrics"| PR
```

포트가 적힌 것과 Tempo 는 platform 클러스터에 있다. 화살표가 포트로 들어가는 곳이 클러스터 경계다.

| 신호 | 경계를 넘는 방식 | 설계 근거와 약점 | 위치 |
|---|---|---|---|
| 지표 | Alloy 가 30초마다 긁어 밀어 넣음. `cluster` 라벨을 붙임 | platform 이 워크로드 클러스터 API 권한을 갖지 않아도 된다. Alloy 파드 1개가 앱·DB·KSM·Hubble 을 모두 나른다 | `observability/workload/alloy-metrics.alloy:8-22` |
| 로그 | DaemonSet 이 k8s API 로 읽어 push | hostPath 와 root 가 필요 없다. 대상은 `ticketing`·`data` 뿐이다 | `alloy-logs.alloy:7-16` |
| 트레이스 | 앱의 OTel 에이전트가 직접 전송 | 클러스터 안에 중간 수집기가 없다. 경계가 끊기면 앱 프로세스의 버퍼가 전부다 | `infra/k8s/components/apm-agents/kustomization.yaml:27-32` |
| APM | Scouter 에이전트가 TCP·UDP 전송 | 게이트웨이와 카탈로그는 제외(§7) | `infra/k8s/overlays/prod/kustomization.yaml:66-69,171-173` |

- 앱 파드에서 나가는 통신은 `192.168.67.28/32` 의 30317·30318·30610 만 연다(`observability/policies/30-…yaml:19-27`). 네 경로 모두 **평문이고 인증이 없다**. URL 이 `http://` 이고 Loki 는 `auth_enabled: false` 다(`platform/loki-values.yaml:4`). 같은 네트워크에서 지표와 로그를 써 넣을 수 있다.
- dev 는 지표와 로그만 보낸다. 추적 기반 패널은 dev 에서 빈다([TS-082](../../troubleshooting/README.md)).

## 3. 추적: Kafka 를 건너는 문맥과 샘플링

릴레이는 요청이 끝난 뒤 스케줄러 스레드에서 돈다. 그대로 두면 `OutboxRelay.poll` 이 새 trace 의 뿌리가 된다. 그래서 문맥을 DB 에 저장한다.

```mermaid
sequenceDiagram
  주문->>Outbox: 주문과 같은 트랜잭션으로<br/>traceparent 저장
  릴레이->>Outbox: SKIP LOCKED 로 읽기 (200ms 주기)
  릴레이->>릴레이: 저장된 span 을<br/>current 로 복원
  릴레이->>Kafka: 에이전트가 헤더에<br/>같은 trace_id 주입
  Kafka->>소비자: 에이전트가 헤더를 읽어<br/>이어 감 (정산, 알림)
```

| 판단 | 이유 | 위치 |
|---|---|---|
| 에이전트가 있으면 Micrometer 가 아니라 OTel API 로 복원 | 앱이 가진 SDK 의 span 은 에이전트 문맥에 닿지 않는다(TS-068) | `services/common/…/trace/TraceRestore.java:44-50` |
| 부모를 명시하지 않고 `makeCurrent()` 로 넘김 | Boot 4 가 `ContextStorage` 를 감싸 명시한 부모가 무시됐다(TS-111) | 같은 파일 `:113-120` |
| 에이전트가 있으면 `KafkaTemplate` 관측을 끔 | 둘이 같은 문맥을 덮어써 발행 span 이 새 trace 가 됐다(TS-111) | `…/kafka/AgentKafkaTracingAutoConfiguration.java:31-32` |
| 복원 실패는 발행을 막지 않고 경고 1회만 남김 | 추적 때문에 결제 이벤트가 멈추면 안 된다. 대신 실패가 이어져도 조용하다 | `TraceRestore.java:51-56` |

**샘플링은 두 곳에서 정해진다.**

- **앱**: 샘플러를 지정하지 않았다. 에이전트 기본값은 `parentbased_always_on` 이다(일반 지식). Nginx 가 클라이언트의 `traceparent` 를 그대로 넘기므로(`infra/k8s/base/edge-gateway/nginx.conf:85,102`) **외부 요청이 플래그 `00` 을 보내면 그 요청은 기록되지 않을 수 있다**(추정, 시험하지 않음).
- **Collector**: 꼬리 샘플링으로 HTTP 서버 span, Kafka span, 오류 중 하나라도 있는 trace 만 남긴다. 빈 폴링과 Redis PING 은 버린다(`observability/platform/otel-collector-values.yaml:49-75`).
- **용량**: `num_traces 20000`, `decision_wait 10s` 라 초당 새 trace 약 2,000개가 계산상 한계다. 캐시를 끄고 3,500 RPS 를 받으면 넘는다. 이때 버려진 양은 재지 않았다. trace 수보다 `memory_limiter` 420MiB 가 먼저 걸릴 수도 있다(확인하지 못함). Collector 를 늘리려면 trace_id 기준 분배가 먼저 필요하다(일반 지식).

**추적에 남지 않는 요청**은 셋이다. Nginx 캐시 적중은 JVM 까지 가지 않아 Nginx 로그의 `cache` 로만 보인다(`nginx.conf:29,64-91`). Nginx 가 직접 낸 429·502·504 도 로그의 `status` 뿐이며, `stub_status` 지표에는 상태 코드가 없다. `GET /actuator*` 는 Collector 가 버린다.

## 4. SLO 와 알림 규칙

배포된 규칙은 63개(기록 20 + 알림 43)다. `rules/check.sh` 는 문법을 보고, 고친 알림들이 합성 입력에서 울리고 조용한지도 시험한다. 나머지 알림에는 발화 시험이 없다.

| SLO | 빠른 소모 | 느린 소모 | 실제 임계 |
|---|---|---|---|
| 가용성 99.9% (가정치) | 14.4배, 1h 와 5m | 6배, 6h 와 30m | 오류율 1.44% / 0.6% |
| 카탈로그 50ms 이내 95% | 6배, 1h 와 5m | 3배, 6h 와 30m | 느린 비율 30% / 15% |

위치는 `observability/rules/slo.yaml:69-118` 이다. 해석할 때 주의할 점은 둘이다.

1. **SLI 를 앱 안에서 잰다**(`slo.yaml:17-27`). Nginx 가 만든 오류와 캐시 응답은 분자에도 분모에도 없다. 캐시가 켜지면 앱이 받는 조회가 초당 몇 건이라 느린 요청 몇 개로 비율이 흔들린다.
2. **월간 오류 예산은 계산할 수 없다.** 지표 보관이 3일이고(`platform/kps-values.yaml:51-52`) 가장 긴 창이 6시간이다.

### 울릴 수 없거나 믿기 어려웠던 규칙

| 규칙 | 옛 식의 문제 | 지금 식 | 남은 한계 |
|---|---|---|---|
| `CNPGNoPrimary` | primary 가 없으면 `count()` 가 0 이 아니라 빈 결과다 | `unless` 로 없음을 찾고, 파드가 모두 사라진 경우는 `absent` 로 잡는다 | `absent` 는 prod 만. 정상 페일오버(27~33초)에는 일부러 울리지 않는다 |
| `RedisNoMaster` | 같은 이유 | `unless`. Redis 가 모두 죽어도 울린다 | 수집기(Alloy)가 죽으면 조용하다. 그때는 `RemoteClusterMetricsGap` 이 울린다 |
| `PrometheusCollectionGap` | 순간 조회는 5분보다 오래된 샘플을 돌려주지 않는다 | 10분 동안 샘플이 14개 미만(정상 20개) | 약 3분보다 짧은 공백은 놓친다 |
| `ClusterClockAhead` | 순간 조회는 미래 샘플을 고르지 않는다 | 5분 뒤 시점으로 조회 | 5분까지만 표시한다. platform 시계가 늦어도 울린다 |
| `RemoteClusterMetricsGap` | 30분 전과 비교해, 끊긴 지 35분쯤 지나면 끊긴 채로 꺼졌다 | `absent`. prod 는 critical, dev 는 warning | dev 를 일부러 꺼도 울린다 |
| `CircuitBreakerOpen` | 1분 지속을 요구해 10초마다 여닫히면 놓친다([TS-135](../../troubleshooting/README.md)) | 거절한 요청 수가 3분 동안 계속 느는지 본다 | 요청이 없으면 열려 있어도 조용하다. 한 번 짧게 열린 것은 거른다 |

Redis 주 서버가 둘이 된 상태를 잡는 `RedisMultipleMasters` 도 새로 넣었다. `ClusterClockAhead` 는 `promtool` 이 미래 샘플을 넣지 못해 로컬 Prometheus 에 1분 앞선 샘플을 넣어 확인했다. 나머지는 `check.sh` 의 시험에 있다.

**한 번 고친 규칙도 다시 틀렸다.** 처음 고친 식은 4분 공백, 재기동, Redis 전멸에서 여전히 조용했고, 노드를 뺄 때는 잘못 울렸다. 다른 검토자가 반대 입력을 넣어 찾았다. 울려야 할 입력 하나로는 부족하다.

```promql
# Redis master 없음. 왼쪽을 redis_up == 1 로 거르면 모두 죽었을 때 조용해진다
count by (cluster) (redis_up) unless on (cluster) count by (cluster) (redis_instance_info{role="master"})
# 수집 공백: 10분 동안 20개쯤 있어야 할 샘플이 14개 미만
max by (cluster) (count_over_time(up{cluster="platform",job="kubelet"}[10m])) < 14
```

**적용할 때**: 네 규칙 파일을 `kubectl apply` 한 뒤 Prometheus 규칙 화면에서 `health=ok` 를 확인하고, 15분 동안 정상 상태에서 조용한지 본다. 되돌릴 때는 이전 커밋의 파일을 다시 적용한다.

## 5. 알림이 놓친 사고

| 사고 | 놓친 것 | 뒤에 추가한 규칙 | 남은 의심 |
|---|---|---|---|
| [TS-052](../../troubleshooting/README.md) 노트북 잠자기 (12-04) | 노드 NotReady, 시계, 복제 중단, Vault 봉인, Redis 페일오버. 복제 지연 알림은 약 13분 중단 중 1.5분만 울림 | `incident-gap-alerts.yaml` 11개(TS-081) | 당시 11개 중 §4 의 4개는 울릴 수 없었고, 12-23 밤에 고쳐 적용했다. 실제로 울려 본 것은 임계를 낮춘 시계 지연 규칙 1개뿐이다 |
| TS-138 Alloy OOM 64회 (12-23 발견) | 검증자가 파드 상태를 보다 찾음 | 없음. 한도만 384 → 768Mi | `PodRestarting` 이 `monitoring` 을 포함한다. 재시작 사이에 1분 넘게 살아 있었다면 울렸을 가능성이 크고, 수신자가 `null` 이라 못 봤을 수 있다. 울렸는지는 확인하지 못함 |
| TS-139 Redis 포화 (12-23) | 메모리 경보 없음 | `RedisMemoryNearLimit` 80%, 1분 | 실발화 기록 없음 |
| TS-141 백업 중단 (12-23) | WAL 보관이 약 4시간 반 실패 | `PostgresWalArchiveStuck` 5개 초과 10분, `PostgresBaseBackupFailed` 실패 뒤 30분 | 두 규칙이 실제로 울리는지 시험한 기록은 없다. 저장소 용량 자체와 "백업이 아예 실행되지 않음" 은 여전히 규칙이 없다 |

**교훈은 두 가지다.** Prometheus 규칙 화면의 `health=ok` 는 식이 평가된다는 뜻이지 사고를 잡는다는 뜻이 아니다. 규칙마다 발화하는 입력과 발화하지 않는 입력을 테스트로 남겨야 한다. 그리고 수집기를 감시하는 지표는 그 수집기를 거치지 않아야 한다.

**외부로 보내지 않는 결정**은 실습 환경의 사용자 방침이다(`platform/kps-values.yaml:12-21`). 영향은 이렇다.

- 탐지 시간은 규칙의 `for` 가 아니라 사람이 화면을 여는 시각이 정한다. TS-141 과 TS-138 은 다른 일을 하다 찾았다. `Watchdog` 이 멈춰도 알아챌 외부 수신자가 없다. platform 이 통째로 죽으면 신호가 없다.
- 오탐을 줄일 압력이 없다. `KafkaDLQNotEmpty` 는 옛 시험 메시지로 계속 울렸다([`alerts-fired.txt`](../../evidence/phase4/host-sleep/alerts-fired.txt)).
- [MTTR 실측값](../../../PROGRESS.md)은 자동 복구 시간이다. 사람이 알아채고 대응하는 시간으로 읽으면 안 된다.

## 6. 카디널리티와 보관

| 저장소 | 보관 | 카디널리티 통제 |
|---|---|---|
| Prometheus | 3일 또는 6GB | Kafka 클라이언트와 cAdvisor 지표는 필요한 이름만 남김(`alloy-metrics.alloy:24-48,259-267`) |
| Loki | 72시간 | `trace_id`·`span_id` 는 라벨이 아니라 structured metadata(`alloy-logs.alloy:93-104`) |
| Tempo · Scouter | 24시간 · 3일 | Tempo span-metrics 활성 시계열 상한 30,000(`tempo-values.yaml:24-41`) |

- 추적의 보관이 가장 짧다. 하루 지난 사고는 지표와 로그만으로 봐야 한다. 남은 증가 요인은 `pod` 라벨과 HTTP 히스토그램 버킷의 곱이다. HPA 가 파드를 늘리면 함께 는다. **활성 시계열 수는 기록이 없어 확인하지 못함.** Alloy OOM 도 수집량 증가로 추정만 했다.

## 7. 관측의 비용과 단일 장애

요청당 CPU 는 dev 에서 쟀다. 앱 0.2.7, 504 RPS, 파드 1개, 2026-12-06, 기준선 3회, 변형은 각 1회다([원본](../../../sre/reports/ts129-dev-ab-20261206/README.md)).

| 변형 | 카탈로그 | 게이트웨이 | 판정 (15% 이상이면 채택) |
|---|---|---|---|
| 에이전트 둘 다 끔 | −40.5% | −25.7% | 비용의 상한 |
| **Scouter 만 뺌** | **−31.9%** | −9.4% | 카탈로그만 충족 |
| 추적 5% 샘플링 | −3.5% | +4.5% | 기각. 비용은 전송이 아니라 계측이다 |
| 히스토그램 끔 | −1.9% | −1.2% | 기각 |

- prod 는 게이트웨이와 카탈로그에서 Scouter 를 뺐다. **게이트웨이 쪽은 dev 근거가 기준에 못 미친다.** 두 서비스는 XLog 를 잃었다. 두 에이전트를 붙이면 파드당 메모리가 약 100~130Mi, 기동이 3~4초 늘었다([측정](../../../observability/README.md), 2026-12-04, 파드 1개 기준).
- Tempo 는 1Gi 에서 OOM 이 반복돼 2Gi 로 올렸다(TS-045). 당시 최근 20분 span 의 약 60% 가 Outbox 폴링이었다. 꼬리 샘플링을 넣은 뒤의 span 양은 재지 않았다.

**단일 장애 지점**: Prometheus, AlertManager, Loki, Tempo, Collector, Scouter 가 모두 1개다. Prometheus·Loki·Tempo·Scouter 의 저장은 노드에 묶인 `local-path` 이고, AlertManager 는 저장소가 없어 재기동하면 silence 가 사라진다. 진입 주소도 platform-w1 하나다. Collector 의 자체 지표는 열려 있지만 `serviceMonitor` 가 꺼져 있다(`otel-collector-values.yaml:95-96`). 저장소에서 Loki·Tempo·Collector 의 수집 설정을 찾지 못했다. `ObsStackTargetDown` 이 이들을 실제로 보는지, span 유실을 알 수 있는지는 확인하지 못함.

**버린 대안**(기록이 있는 것): Prometheus agent 모드는 exporter 와 로그 수집기를 따로 둬야 해서, Promtail 은 2026-03 지원 종료라서 쓰지 않았다. node-exporter 는 hostPath·hostNetwork 가 필요해 뺐고, 대가로 VM 시계 지표를 잃었다.

## 8. 사고 때 질의 순서

```mermaid
flowchart TB
  A["1. 관측이 살아 있나"] --> B["2. 사용자가 보는 실패<br/>Nginx 로그"]
  B --> C["3. 어느 서비스인가<br/>오류율 · p95"]
  C --> D["4. 막힌 자원<br/>차단기 · 풀 · Redis · WAL"]
  D --> E["5. 요청 하나 따라가기<br/>Tempo → Loki"]
```

지표 이름은 규칙과 대시보드에 있는 것만 썼다. VM 이 꺼져 있어 **아래 질의를 클러스터에서 실행하지는 않았다.**

```promql
# 1. 클러스터별 살아 있는 대상 수. 줄이 없으면 이후 값은 믿지 않는다
count by (cluster, job) (up == 1)
# 2-1. 끊긴 결제를 자동으로 정리한 결과. mismatch 는 사람이 봐야 한다(경보 없음)
sum by (result) (increase(orders_abandoned_total{cluster="prod"}[30m]))
# 3. 오류율과 지연. 오류율이 빈 결과면 0% 일 수도, 수집 실패일 수도 있어 요청량을 함께 본다
sli:http_requests:rate5m{cluster="prod"}
sli:error_ratio:rate5m{cluster="prod"}
sli:http_latency_p95_seconds:rate5m{cluster="prod"}
# 4. 차단기 거절, DB 풀 대기, Redis 메모리, 밀린 WAL, 미발송 이벤트
sum by (service, name) (rate(resilience4j_circuitbreaker_not_permitted_calls_total{cluster="prod"}[5m]))
max by (service, pool) (hikaricp_connections_pending{cluster="prod"})
max by (instance) (redis_memory_used_bytes{cluster="prod"} / (redis_memory_max_bytes{cluster="prod"} > 0))
max by (pod) (cnpg_collector_pg_wal_archive_status{cluster="prod",value="ready"})
max by (service) (outbox_pending{cluster="prod"})   # -1 은 정상이 아니라 DB 조회 실패다
```

```logql
# 2. 사용자가 받은 5xx, 그리고 캐시 상태별 비율
sum by (status) (rate({cluster="prod", container="nginx"} | json | status >= 500 [1m]))
sum by (cache) (rate({cluster="prod", container="nginx"} | json | uri =~ "/api/catalog/.*" [1m]))
# 5. 한 요청의 로그
{cluster="prod"} | trace_id = "<trace_id>"
```

- TraceQL: 최근 주문은 `{ resource.service.name="edge-gateway" && span.http.route=~".*orders.*" && kind=server }`, 주문 번호로는 `{ span.messaging.kafka.message.key = "<orderId>" }`.
- `outbox_pending` 은 조회가 실패하면 -1 이다(`OutboxRelay.java:63-70`). `OutboxBacklog > 50` 은 DB 가 죽었을 때 조용하다.
- 앱은 정상 요청에 로그를 거의 남기지 않는다. 신규 주문 1건에서 `trace_id` 로 찾은 로그는 3줄이었다. Hubble 흐름은 1분 안에 덮여(TS-043) 사후 조회가 안 된다.

### 한계를 고치는 순서

1. `observability/rules/check.sh` 를 CI 에 넣는다. 비용이 가장 작다.
2. `Watchdog` 을 platform 밖에서 받는다. 지금은 전체 정지를 알 방법이 없다.
3. Nginx 로그나 상태 코드 지표로 사용자 기준 SLI 를 만든다.
4. 백업의 나이와 저장소 여유, Collector 의 유실 span 을 수집하고 규칙을 추가한다.

## 9. 전문가가 물을 질문

1. **1,000건 연결은 모든 span 이 있다는 뜻인가?** 아니다. 서비스와 Kafka span 이 한 trace 에 있는지만 봤다. 첫 조회는 270건 연결, 730건 없음이었고, 없던 730건은 재조회에서 모두 연결됐다. 첫 조회에 없던 이유는 확인하지 않았다([첫 조회](../../../sre/reports/02-after-0.2.4/run1-500vu-1000/kafka-boundary-201.txt) · [재조회](../../../sre/reports/02-after-0.2.4/run1-500vu-1000/kafka-boundary-201-retry.txt)).
2. **왜 span link 대신 부모-자식인가?** 주문 하나를 한 화면에서 따라가려는 목적에 맞다. 대신 릴레이가 밀리면 trace 가 길어진다. 두 방식을 비교한 기록은 없다.
3. **캐시 적중도 추적해야 하나?** 전부는 아니다. 적중은 로그로 세고 SLI 에 넣으면 충분하다. 지금은 세는 규칙이 없다.
4. **remote-write 가 끊기면 지표를 잃나?** Alloy 의 저장 경로는 256Mi `emptyDir` 다(`alloy-common-values.yaml:21-23`). 컨테이너 재시작은 견디지만 파드가 바뀌면 잃는다. 256Mi 를 넘으면 파드가 퇴거돼 버퍼도 함께 잃는다(일반 지식). 몇 분을 버티는지는 계산하지 않았다. 재전송이 얼마나 메우는지는 시험하지 않았다.
5. **Scouter 를 계속 둘 이유가 있나?** 근거가 약하다. `trace_id` 를 저장하지 않아 헤더 문자열로 찾아야 하고, 가장 바쁜 두 서비스에서는 이미 뺐다. 나머지에서 XLog 로만 푼 사고가 있는지 확인한 뒤 정하는 것이 맞다.
