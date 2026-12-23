# Redis `min-replicas-to-write` / `min-replicas-max-lag` 검토 (한계 2·3)

> **적용됨**: `min-replicas-to-write 1`, `min-replicas-max-lag 10` 이 매니페스트에 있다(TS-123)이고 prod 에도 적용됐다. 앱은 `NOREPLICAS` 를 500 이 아니라 503 으로 답하도록 고쳤다(`GlobalExceptionHandler`). **아래는 모두 적용 전의 검토 기록이다.** "현재", "미적용", "권장 5"는 그때의 말이다.

**결론**: 적용을 권장한다. 값은 `min-replicas-to-write 1`, `min-replicas-max-lag 5`. 다만 **쓰기 가용성을 일부 내주는 변경**이라 적용 전에 앱의 `NOREPLICAS` 오류 처리와 Redis 장애 주입 실험(`sre/chaos/04`·`05`)을 다시 돌려야 한다. 이 문서는 설정을 바꾸지 않았다(2026-12-04 prod 실측: `min-replicas-to-write=0`, `min-replicas-max-lag=10`, `infra/data-ha/base/redis/scripts/init.sh` 에 해당 설정 없음).

## 무엇을 막고 무엇을 못 막는가

```mermaid
flowchart LR
  subgraph A["설정 없음 (현재)"]
    A1["옛 주가 네트워크에서 고립"] --> A2["복제본 0개 접속인데도 쓰기 수락·성공 응답"]
    A2 --> A3["복구 시 그 쓰기는 버려짐 (한계 3)\n유실 창 = 고립 지속 시간 전체"]
  end
  subgraph B["to-write=1, max-lag=5"]
    B1["옛 주가 고립"] --> B2["최근 5초 내 ACK 한 복제본이 0 → NOREPLICAS 로 쓰기 거절"]
    B2 --> B3["유실 창 ≤ max-lag (≈5s)"]
  end
  C["정상 페일오버 중 비동기 복제 지연 (한계 2)"] -.->|"이 설정은 못 막음\n(복제본이 살아 있고 ACK 도 정상인 구간의 지연)"| D["PG 총 좌석 권위값 + sold<=total (TS-062) 이 최종 방어선"]
```

| | 효과 |
|---|---|
| 한계 3 (고립된 옛 주) | **유실 창을 "무한" → "max-lag 초"로 제한.** 완전 제거는 아님 |
| 한계 2 (페일오버 직전 비동기 유실) | **거의 못 막는다.** 복제본이 연결돼 있고 ACK 가 정상이면 마지막 몇 ms 의 쓰기는 여전히 유실 가능. 동기 보장이 필요하면 `WAIT 1 <ms>` (지연 증가) |

## 장단점

| | 장점 | 단점 |
|---|---|---|
| `to-write=1` | 복제본이 하나도 없는 주가 단독으로 성공 응답을 내지 못한다 | 복제본이 **모두** 죽거나 끊기면 쓰기가 멈춘다(CP 선택). 현재 토폴로지는 복제본 2 라 한 대 장애는 무영향 |
| `max-lag 5` | 고립 감지가 Sentinel `down-after-milliseconds 5000` 과 같은 시간 규모 → 승격이 시작될 즈음 옛 주도 쓰기를 멈춘다 | 너무 작으면(≤2) GC·fsync·`everysec` AOF 지연에 오탐으로 쓰기 거절. 복제 ACK 는 1초 주기라 1~2 는 위험 |
| 승격 직후 | — | 새 주는 복제본이 재접속하기 전 잠깐 `NOREPLICAS` 를 낸다(수 초). 앱이 이를 5xx 로 노출하면 페일오버 MTTR 이 늘어 보일 수 있다 |

## 권장값과 근거

- `min-replicas-to-write 1` — 복제본 2 중 1 개 ACK 면 충분. 2 로 올리면 복제본 한 대 점검에도 쓰기가 멈춘다.
- `min-replicas-max-lag 5` — Sentinel `down-after-milliseconds 5000` 이하로 맞추는 것이 요점. 3~5 범위, 오탐이 보이면 5 로 유지.
- 적용 위치: `init.sh` 가 만드는 `redis.conf` 에 두 줄 추가(StatefulSet 설정 ConfigMap 해시 접미사로 롤링). 런타임 `CONFIG SET` 은 재기동 시 사라지므로 쓰지 않는다. 롤링은 복제본 → 주 순으로 되므로 한 번에 한 파드만 내려가고 `to-write=1` 로도 쓰기가 유지된다.

## 적용 전 확인 항목

1. `inventory-lock-service` · `queue-service` · `catalog-search-service` 가 `NOREPLICAS` 응답을 재시도/서킷 처리하는지(현재 미확인).
2. 복제본 1 대 kill 시 쓰기 지속, 복제본 2 대 격리 시 쓰기 거절이 실제로 나오는지(`sre/chaos` 의 redis 실험 + 마지막에 PG 대비 초과판매 0 검사).
3. 기존 대시보드·알림에 `redis_connected_slaves` 와 거절 카운트(`errorstats` 의 `NOREPLICAS`) 를 추가.


---

## 적용 상태와 prod 적용 절차 (2026-12-05 당시 기록. 이후 prod 에 적용)

- 매니페스트: `base/redis` 가 `redis-tuning` 의 `min-replicas-to-write=1`, `min-replicas-max-lag=10` 을 init.sh 로 `redis.conf` 에 쓴다. 값은 요청에 따라 max-lag **10**(위 권장 5 보다 오탐에 안전, 대신 유실 창 ≈10s). 기록: `docs/troubleshooting/README.md` TS-123.
- dev 실측 완료: CONFIG GET 1/10, 복제본 2개 중단 시 `NOREPLICAS`, 복구 후 verify PASS.
- **앱 위험(당시. 지금은 503 으로 고침)**: inventory-lock-service 는 NOREPLICAS(`RedisSystemException`)를 503 이 아니라 **500 INTERNAL_ERROR** 로 낸다 → 복제본 전부 이탈/마스터 승격 직후 수 초 동안 500. 서킷·재시도가 5xx 를 어떻게 취급하는지는 미측정. 권장: `GlobalExceptionHandler` 에서 `RedisSystemException`(메시지 `NOREPLICAS`) 을 503 `DEPENDENCY_UNAVAILABLE` 로 매핑.

```bash
export KUBECONFIG=/Users/ywlee/sideproejct/DEVOPS/infra/cluster/kubeconfig/prod.yaml
cd /Users/ywlee/sideproejct/DEVOPS/infra/data-ha
# 0) 사전: 부하 시험 종료 확인, 상태 기록
kubectl -n data get pods -l app.kubernetes.io/name=redis -o wide
# 1) diff: 새 ConfigMap 2개 + StatefulSet env/체크섬 변경(+ ops.verify.probe KafkaTopic, TS-122)만 보여야 한다
kubectl diff -k overlays/prod | grep -E '^[+-]' | grep -vE '^(\+\+\+|---)'
# 2) 적용 (StatefulSet RollingUpdate: redis-2 -> 1 -> 0 순서로 한 파드씩; 마스터 파드가 내려갈 때 prestop 이 sentinel failover 를 먼저 요청)
kubectl apply -k overlays/prod
kubectl -n data rollout status sts/redis --timeout=600s
# 3) 확인 (3개 파드 모두 1 / 10, 복제본 2 연결)
for p in redis-0 redis-1 redis-2; do kubectl -n data exec $p -c redis -- sh -c 'REDISCLI_AUTH="$REDIS_PASSWORD" redis-cli config get min-replicas-to-write; REDISCLI_AUTH="$REDIS_PASSWORD" redis-cli config get min-replicas-max-lag'; done
./scripts/verify.sh prod
```
- 롤링 여부: 롤링(파드 순차). 한 번에 한 노드만 내려가므로 복제본 ≥1 이 유지되어 쓰기가 계속된다. 다만 마스터 교체 순간 수 초의 쓰기 실패/재접속은 기존 페일오버와 같다 → 트래픽이 낮을 때 적용.
- 적용 후 점검: 앱 5xx/`INTERNAL_ERROR` 로그와 `redis_connected_slaves` 를 5분 관찰, `sre/chaos` 의 redis 실험 재실행 + PG 대비 초과판매 0 검사.
- 롤백: `base/redis/kustomization.yaml` 의 두 literal 을 `min-replicas-to-write=0` 으로(또는 줄 제거: init.sh 기본값 0) 되돌리고 같은 `kubectl apply -k overlays/prod` 로 다시 롤링. 즉시 해제는 런타임 `redis-cli config set min-replicas-to-write 0` 을 **마스터에** 한 번 실행(재기동 시 사라지므로 임시 조치, 이후 매니페스트도 되돌릴 것).
