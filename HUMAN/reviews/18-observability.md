# 2차 검토 — 관측 플랫폼 리드

> AI 에이전트가 이 역할을 맡아 새 세션에서 읽고 쓴 의견이다. 실제 사람의 검토가 아니다. 대상은 고치기 전의 `docs/guide/expert/observability.md 와 경보 규칙` (2026-12-23)이고, 줄 번호도 그때 기준이다.

**판정**: 고친 6개 규칙 중 `PrometheusCollectionGap` 은 만들어진 계기인 TS-052 의 공백에서도 여전히 울리지 않는다. Redis·PG 가 전부 죽으면 경보가 0건이다. `check.sh` 는 통과했다. 아래 "시험"은 임시 폴더에서 promtool 3.16 으로 합성 입력을 돌린 결과이고, 저장소와 VM 은 건드리지 않았다.

## 1. 규칙 (중요한 순서)

1. **incident-gap-alerts.yaml:124-125 `PrometheusCollectionGap`** → 문제 세 가지.
   - **재기동 공백은 못 잡는다.** 기동 900초 뒤에야 평가되는데, 그때 10분 창에는 재기동 뒤 샘플만 있다. 20분 공백 뒤 기동한 입력에서 한 번도 안 울렸다(시험). 주석 :120 "슬립·재기동" 은 틀렸다. 저장소 시험은 `process_start` 를 0 으로 고정해 이 문제가 안 보인다.
   - **TS-052 의 실제 공백(15:59:51~16:03:51, 4분)에도 안 울린다.** 샘플이 최소 13개라 `< 10` 이 아니다(시험).
   - **노드 추가·제거 때 잘못 울린다.** 새 kubelet 시계열이 생긴 지 2분, 없어진 지 7분 시점에 발화했다(시험). `min()` 이 시계열별 개수를 보기 때문이다.
   - → `max(count_over_time(...))` 로 바꾸고 임계를 14~16 으로 올린다. 900초 조건은 빼고 재기동은 별도 규칙(`changes(process_start_time_seconds[15m]) > 0` 등)으로 나눈다. 4분 공백, 재기동, 노드 증감 시험을 추가한다.
2. **:80 `RedisNoMaster`, :52-53 `CNPGNoPrimary`** → **전멸하면 조용하다.** `unless` 왼쪽도 비기 때문이다. prod Redis 가 모두 `redis_up=0` 이고 PG 파드가 모두 사라진 입력에서 Watchdog 외 경보가 0건이었다(시험). `ScrapeTargetDown`(alerts.yaml:116)에 redis·kafka 가 없고, Redis exporter 는 Alloy 안에 있어 `up` 은 1 이다. PG 는 파드가 Running 이 아니면 수집 대상에서 빠진다.
   - → Redis 왼쪽을 `count by (cluster) (redis_up)` 으로 바꾼다(전멸 입력에서 식이 prod 를 돌려줌, 시험). PG 는 클러스터별 `absent(cnpg_pg_replication_in_recovery{cluster="prod"})` 를 추가한다. Kafka 와 KSM 부재도 같은 공백이다. KSM 이 사라지면 노드·파드·시계 규칙이 함께 조용해진다.
3. **:113 `RemoteClusterMetricsGap`** → **dev 만 일부러 끄면 critical 이 끝없이 울린다**(3시간 뒤에도 발화, 시험). 옛 식은 스스로 꺼졌으므로 새로 생긴 부작용이다. platform 이 먼저 뜨는 재기동 때도 2분 뒤 울릴 수 있다(추론). prod 단절 때는 `CollectorSilent` 와 critical 이 중복된다.
   - → dev 는 warning 으로 나누고, 계획 정지용 silence 절차를 런북에 넣는다. AlertManager 는 저장소가 없어(kps-values.yaml:12) 재기동하면 silence 가 사라진다는 점도 적는다.
4. **alerts.yaml:89 `CircuitBreakerOpen`** → 주석의 "10초 여닫기" 를 여전히 놓칠 수 있다. 30초 수집에서 열림이 세 번에 한 번만 잡히면(1 0 0 반복) 15분 동안 안 울렸다(시험). 저장소 시험은 두 번에 한 번(1 0 1 0) 잡히는 유리한 입력이다.
   - → 놓치지 않는 카운터로 바꾼다: `sum by (cluster,service,name) (increase(resilience4j_circuitbreaker_not_permitted_calls_total[2m])) > 0`. 1 0 0 과 같은 주기의 입력에서 값이 계속 양수였다(시험). 요청이 없으면 0 이라는 한계는 적는다.
5. **Redis master 가 둘인 상태(분리 뇌)** → 규칙이 없다. master 2대 입력에서 경보 0건(시험). → `count by (cluster) (redis_instance_info{role="master"}) > 1` 을 추가한다. 페일오버 중 잠깐 겹칠 수 있으니 `for` 를 둔다.
6. **:34 `ClusterClockAhead`** → 5분 넘게 앞서도 표시값은 약 300초에서 멈춘다. 10분 넘게 앞서면 remote-write 가 샘플을 거절해 이 규칙 대신 `RemoteClusterMetricsGap` 이 울릴 것이다. platform 시계가 늦어도 dev·prod 가 "앞섬" 으로 나온다. (셋 다 일반 지식·추론, 시험 안 함) → 설명에 "최대 5분까지만 표시, 둘 다 울리면 platform 시계부터 확인" 을 넣는다.
7. **tests/alerts_test.yaml** → 알림 41개 중 6개만 다루고, 정상 시험은 20분 한 시점뿐이다. `count(ALERTS)` 만 봐서 레이블·심각도가 틀려도 통과한다. → `alert_rule_test` 의 `exp_labels` 로 바꾸고 전환 구간 시험을 넣는다.

## 2. observability.md 의 틀린 서술

- **:66 "이 검사는 문법만 본다"** → :92 와 충돌한다. `check.sh` 는 이제 발화 시험도 돌린다. → "문법과 6개 알림의 합성 입력을 본다. `ClusterClockAhead` 는 조용한지만 본다."
- **:92 "정상 입력에서는 울리지 않는 것까지 확인"** → 정상 상태만 맞고 노드 증감·계획 정지에서는 울린다. → 1번·3번을 한계로 적는다.
- **:99-100 "수집 공백" 식** → 반영된 규칙과 다르다. 900초 조건이 빠져 있고, 그 조건이 재기동을 놓치는 원인이다.
- **:89-90 "켜져도 믿기 어려운 규칙이 둘 더 있다"** → 배포본 이야기인지 저장소 이야기인지 알 수 없다. 저장소는 이미 바뀌었다. → "배포된 옛 식" 이라고 적고 새 식의 한계(3·4번)를 덧붙인다.
- **:107 "1개는 추론"** → :85 와 TS-145 는 로컬 Prometheus 로 확인했다고 한다. → 문구를 지운다.
- **:108 "그 지표를 나르는 것이 죽은 Alloy 자신이다"** → 못 울린다는 근거로 약하다. 1분 끊겼다 돌아오며 재시작 수가 오른 입력에서 `PodRestarting` 은 울렸다(시험). → "살아 있는 시간이 1분 남짓보다 길면 울렸을 가능성이 크고, 수신자가 `null` 이라 못 봤을 수 있다."
- **:144 "모두 1개이고 저장은 노드에 묶인 `local-path`"** → AlertManager 는 `storage: {}`(kps-values.yaml:12)이고 Collector 설정에도 영속 볼륨이 없다. → `local-path` 는 Prometheus·Loki·Tempo·Scouter 로 한정한다.
- **:33 "나가는 통신은 … 30317·30318·30610 만 연다"** → 이 정책은 `ticketing` 앱 파드에만 적용된다(policies/30-…yaml:10-18). Alloy 는 30909·30310 으로 보낸다(alloy-metrics.alloy:10, alloy-logs.alloy:109). → "앱 파드에서 나가는" 으로 한정하고 Alloy 쪽 정책 유무를 적는다.

## 3. 전문가가 바로 물을 것

- **PG 페일오버 때 `CNPGNoPrimary` 가 울리나?** 실측 중단이 27.0~33.1초(PROGRESS.md:71)라 `for: 1m` 에서는 정상 페일오버에 조용할 것이다. 의도라면 적어야 한다.
- **:164 오류율이 빈 결과면 0% 인가, 수집 실패인가?** 5xx 가 한 번도 없던 서비스는 분자가 없어 시계열이 안 생긴다(slo.yaml:19-23). 요청량 `sli:http_requests:rate5m` 을 함께 보라고 써야 한다.
- **규칙 적용 뒤 무엇을 확인하고 어떻게 되돌리나?** §8 에 적용 명령, `health=ok` 확인, 관찰 시간, 되돌리는 법이 없다.
- **:198 Alloy WAL 이 256Mi 를 넘으면?** `emptyDir` 상한을 넘으면 파드가 퇴거돼 버퍼째 잃는다(일반 지식). 몇 분을 버티는지 계산이 없다.
- **Collector 한계는 trace 수인가 메모리인가?** :60 은 `num_traces` 만 계산했다. `memory_limiter` 420MiB(otel-collector-values.yaml:46)가 먼저 걸릴 수 있다.

## 4. 읽기 어려운 문장

- **:7, §4 전체** → "배포된 규칙" 과 "저장소의 규칙" 이 섞여 있다. 표에 "배포본(옛 식) / 저장소(새 식) / 남은 한계" 열을 두면 풀린다.
- **:80-85 줄 번호** → 고치기 전 파일 기준이라 지금 열면 다른 줄이고, 그 안내는 표 뒤(:92)에 있다. → 규칙 이름만 쓰거나 커밋 `2a9200d` 를 표 앞에 적는다.
- **:112 "health=ok 는 …"** → 어디의 값인지 설명이 없다. → "Prometheus 규칙 화면의 `health=ok`".

**확인하지 못한 것**: VM 이 꺼져 있어 실제 레이블·시계열과 PromQL·LogQL·TraceQL 질의는 실행하지 않았다.
