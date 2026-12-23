# 1차 검토 — 당직 운영자

> AI 에이전트가 이 역할을 맡아 새 세션에서 읽고 쓴 의견이다. 실제 사람의 검토가 아니다. 대상은 고치기 전의 `docs/guide/04-operator.md` (2026-12-23)이고, 줄 번호도 그때 기준이다.

대상: `docs/guide/04-operator.md` ("문서"). 읽기만 했고 클러스터에서 실행한 명령은 없다. 문서의 스크립트 경로와 경보 이름 6개, TS 번호 4개는 모두 실제로 있다. `$K`=`infra/cluster/kubeconfig`.

## 1. 틀리거나 위험한 안내 (급한 순)
1. **smoke 가 읽기 점검처럼 소개됨**: 10행 `smoke.sh prod # 3) 주문 전체 흐름` → prod 의 `evt-1001/VIP` 재고를 100 으로 덮고(smoke.sh:120-121) 좌석 버킷을 지워 `sold` 를 0 으로 만든다(StockBuckets.java:128-133). 실제 주문도 1건 만든다. 코드 주석은 "do not call while holds are outstanding"(InventoryController.java:74). `resume.yml` 도 dev·prod 에 smoke 를 돌린다(63-70). → "**주의: prod 에 시험 주문을 만들고 evt-1001/VIP 재고를 100 으로 초기화한다. 이 좌석을 파는 중이거나 `RedisMasterChanged` 로 좌석 수를 확인하기 전이면 실행하지 않는다.**"
2. **IP 드리프트 링크가 삭제로 이어짐**: 36행 → 연결된 절의 복구법이 `destroy.sh --yes <cluster>` 다(infra/cluster/README.md:118, 122-123). 데이터가 사라진다(HOWTOUSE.md:53). → "`stop.sh core` → `01-vms-up.sh core` → `status.sh core` 로 다시 확인. 그래도 `DRIFT` 면 멈추고 담당자를 부른다. **`destroy.sh` 는 실행하지 않는다.**"
3. **꺼진 VM 이 정상처럼 보임**: 36행은 `DRIFT` 만 보라고 한다 → VM 이 꺼지면 `RUNNING=no`, `DRIFT=-` 이고 종료 코드도 0 이다(status.sh:12-18, 47). NotReady 노드도 종료 코드에 반영되지 않는다(43-44). → "정상 = `RUNNING` 이 모두 `yes`, `DRIFT` 가 모두 `-`, 시계 차이 2초 이내, 노드 9개 `Ready`."
4. **폴더가 바뀜**: 32·51행 `cd infra/ops && ansible-playbook …` → 셸이 `infra/ops` 에 남아 다음의 `infra/...` 명령이 전부 실패한다(3행 "맨 위 폴더에서 실행"과 충돌). → `(cd infra/ops && ansible-playbook resume.yml)`
5. **TS-047 명령을 그대로 치면 위험**: 49행 → 명령(troubleshooting TS-047 "해결")에 `pg-main-3` 이 박혀 있고 kubeconfig 가 없다. 지금 고장 난 것이 다른 번호면 멀쩡한 복제본을, 최악에는 주 서버를 지운다. PVC 를 먼저 지우므로 파드가 쓰는 동안 명령이 멈춰 있을 수 있다(쿠버네티스 일반 동작에서 추론, 실행 안 함). → 아래 2-(가) 명령으로 교체.
6. **재기동·재처리의 검증 범위가 빠짐**: "켜기, 시계, Vault, 점검을 한 번에 한다" → `resume.yml` 은 꺼진 상태에서 실행한 적이 없고(infra/ops/README.md:3), `dlq-replay.py --apply` 도 실행한 적이 없다(같은 README 표). → 두 명령 옆에 "아직 실제로 써 보지 않음" 표시.
7. **409 = 매진만 있음**: 84행 → 409 `REQUEST_IN_PROGRESS`(OrderService.java:88)는 처리 중이라는 뜻이다. 402 결제 실패(OrderService.java:153)도 표에 없다. → 두 줄 추가: "409 `REQUEST_IN_PROGRESS`: 1초쯤 뒤 같은 키로 다시 보낸다", "402: 결제 실패로 끝난 주문".

맞는 것: 24~27초(PROGRESS.md:71, 412), DLQ 30일(topics.yaml:105 등), 재처리해도 경보 유지(alerts.yaml:70). 단, 48행이 연결한 런북에는 옛 값 약 20초가 적혀 있다.

## 2. 상황 셋
**(가) 맥이 30분 잠듦 → 첫 명령은 바로 찾음. 실패한 뒤가 없음.** "몇 분"도 짧다. 약 15분 잠든 실제 사고에서 완전 정상화는 34분 걸렸다(TS-046). `sre/runbooks/2026-12-04-host-sleep.md` 링크도 없다. 그때 `resume.yml` 이 못 고치는 일이 두 가지 있었다. PG 는 "healthy" 로 보여 대기 단계를 통과하고 verify 에서 멈춘다. 넣을 것:
- verify 의 `cnpg.replication.streaming` FAIL: 먼저 주 서버와 고장 난 복제본을 확인
  `kubectl --kubeconfig $K/prod.yaml -n data get cluster.postgresql.cnpg.io pg-main -o jsonpath='{.status.currentPrimary}'`
  `kubectl --kubeconfig $K/prod.yaml -n data exec <주 서버> -c postgres -- psql -U postgres -Atc "select application_name,state from pg_stat_replication"`
  목록에 없고 **주 서버가 아닌** `pg-main-N` 만: `kubectl --kubeconfig $K/prod.yaml -n data delete pvc pg-main-N pg-main-N-wal --wait=false`, 이어서 같은 옵션으로 `delete pod pg-main-N`. (`--wait=false` 는 내 제안)
- smoke 의 `catalog.cache.*` FAIL: (다).

**(나) `RedisMemoryNearLimit` → 첫 명령 없음.** TS-139 에도 명령이 없다. 넣을 것(prod 기준. 경보의 `cluster` 가 dev 면 바꾼다):
- 부하 시험 확인: `kubectl --kubeconfig $K/prod.yaml -n loadgen get jobs` → 돌고 있으면 `sre/scripts/loadgen.sh clean --cluster prod` (loadgen.sh:75-77, `loadgen` 의 Job 전부 삭제)
- 사용량: `kubectl --kubeconfig $K/prod.yaml -n data exec redis-0 -c redis -- sh -c 'REDISCLI_AUTH="$REDIS_PASSWORD" redis-cli info memory' | grep -E 'used_memory_human|maxmemory_human'` (파드는 경보의 `instance` 에 맞춘다. prod 상한 400MB)
- "확정 기록은 10분 뒤 지워지므로 부하를 멈추면 줄어든다(TS-139). **`FLUSHALL` 금지**: 재고와 예약이 들어 있다."

**(다) smoke `catalog.cache` FAIL → 못 찾음.** 흐름도는 "마"로 보내는데 거기에는 HTTP 코드 표뿐이다. 답은 "다"의 "조회 캐시만 계속 실패" 줄에 있고 이름이 다르며 명령도 없다. 넣을 것:
- `catalog.cache.key-populated-after-miss`, `miss/hit-counter-delta` FAIL → prod 는 Deployment 가 아니라 Rollout 이다(rollout.yaml:2):
  prod `kubectl argo rollouts --kubeconfig $K/prod.yaml -n ticketing restart catalog-search-service`
  dev `kubectl --kubeconfig $K/dev.yaml -n ticketing rollout restart deploy/catalog-search-service`
  (TS-051 때는 옛 파드를 `delete pod` 로 지웠다. 위 재시작 명령은 이 저장소에서 실행한 기록을 찾지 못했다.)

## 3. 막힌 곳
1. 경보를 어디서 보는지 없음. 외부로 발송되지 않는다(kps-values.yaml:15-21, 수신자 null) → 맨 위에 "울린 경보: `http://192.168.67.28:30909/alerts`, Grafana: `http://192.168.67.28:30300`".
2. kubectl 접속 방법 없음. 이 맥은 current-context 가 비어 있다 → "`export K=infra/cluster/kubeconfig` 후 `kubectl --kubeconfig $K/prod.yaml …`".
3. 18행 `cnpg → 나 · redis → 다 · kafka → 라` → `data.pods.ready` 가 빠졌다(verify.sh:47). "`data.pods.ready` → 뒤에 나온 파드 이름으로 나·다·라를 고른다. **FAIL 도 RESULT 도 없이 끝나면** 마지막 PASS 다음 항목이 원인이다(`set -e` 로 중단)."
4. 20행 "서비스 문제 → 마" → "FAIL 이름으로 고른다: `deploy.ready` → `-n ticketing get pods`, `catalog.cache.*` → 다, `outbox.*`·`kafka.*` → 라".
5. 50행 "저장소 로그에서" → 어느 저장소인지 모름. `kubectl --kubeconfig $K/platform.yaml -n backup logs statefulset/minio --tail=500 | grep 'no free volumes left'` (이름은 minio, 실제는 SeaweedFS). "나오면 볼륨 수를 늘려야 한다: `infra/data-ha/minio/statefulset.yaml:51` `-volume.max=56`".
6. 57행 "좌석 수를 확인한다" → 런북에도 바로 칠 명령이 없다. `sre/scripts/verify-invariants.sh --cluster prod --event <공연> --sku <좌석> --initial <처음 재고>` (읽기 전용). "smoke 보다 먼저 실행한다."

## 4. 빠진 경보 (모두 critical)
| 경보 | 첫 조치 |
|---|---|
| `VaultSealedOrNotReady` | `secops/vault/scripts/init-unseal.sh` (규칙 설명과 같음, 이미 풀려 있으면 그대로 둔다) |
| `NodeNotReady` | `infra/cluster/scripts/status.sh core` → VM 이 꺼졌거나 시계가 어긋났으면 "가" |
| `CNPGNoPrimary` | `kubectl --kubeconfig $K/prod.yaml -n data get cluster.postgresql.cnpg.io,pods` → 30초 안에 안 바뀌면 컨트롤 플레인 `prod-cp` 부터 확인(죽어 있으면 자동 승격 안 됨, 런북 §5) |
| `RedisNoMaster` | `kubectl --kubeconfig $K/prod.yaml -n data exec redis-0 -c sentinel -- redis-cli -p 26379 sentinel get-master-addr-by-name mymaster` |
| `CircuitBreakerOpen` | 경보의 `service`·`name` 확인 → `kubectl --kubeconfig $K/prod.yaml -n ticketing get pods`. 주문 폭주라면 `sre/runbooks/gateway-bulkhead-503.md` |

`RemoteClusterMetricsGap`·`CollectorSilent` 도 critical 이다. 한 줄이면 된다: "지표가 끊긴 것이다. `status.sh core` 부터."
