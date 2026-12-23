# 런북: 호스트(MacBook) 슬립으로 전체 클러스터 정지

> 이 문서의 수치는 `docs/evidence/phase4/host-sleep/` 의 원본 출력에서 인용했다. 추정은 "추정" 으로 표기한다.

| 항목 | 내용 |
|---|---|
| 발생 일시 / 실험 | 2026-12-04 15:39:55 KST 슬립 → 15:55:02 wake · 계획된 실험 아님(실제 사고) · RUN_ID 없음 |
| 원본 증거 | `docs/evidence/phase4/host-sleep/` (`pmset-sleep-wake.txt`, `clock-skew-and-makestep.txt`, `pg-rowcounts-*.txt`, `pg-recovery-after.txt`, `redis-switch-master.txt`, `redis-vs-pg.txt`, `alerts-fired.txt`, `smoke-prod-final2.log`, `verify-prod-final.log`) |
| 연결된 알려진 한계 | `docs/known-limitations.md` L2(Redis 페일오버 시 차감 유실 — 이번에는 유실 없음 확인), L3(`min-replicas-to-write` 없음), G3(dev CPU requests), 신규 S1~S3 |
| 영향 | 전 클러스터 약 9분 도달 불가 후 순차 복구. 완전 정상화 약 34분. 데이터: PG·Redis 유실 없음 |

## 1. 한눈에

```mermaid
flowchart LR
    S["덮개 닫힘 → 호스트 슬립\nVM 9대 시계째 동결"] --> C["VM 시계 -685s\nchrony step 안 함 (makestep 1 3)\n노드 NotReady·파드 축출\nVault 봉인 · PG 분기 · Redis 페일오버"]
    C --> F["fix-clock.sh · init-unseal.sh\npg-main-3 재클론 · catalog 파드 재시작"]
    F --> P["host-awake.sh · makestep 1.0 -1\nstatus.sh 시계 경고 · HOWTOUSE §2/§8"]
```

## 2. 증상

- 노드 9/9 호스트 ping 복구: 16:04:02(wake 후 약 9분). dev-w1·prod-w1 NotReady → 파드 축출·재스케줄.
- 증상별: VM 시계 685초 지연 / `verify.sh prod` `cnpg.replication.streaming: expected '2' got '1'` / `smoke.sh prod` 34 PASS·4 FAIL(`catalog.cache.*` 3 + `inventory.stock.after-order`) / `vault-0` `0/1`.

```mermaid
sequenceDiagram
    participant H as 호스트
    participant V as VM/K8s
    participant D as PG·Redis·Vault
    H->>V: 15:39:55 Sleep (동결)
    H->>V: 15:55:02 Wake (시계 -685s)
    V->>D: ~16:03 Sentinel redis-1→redis-2
    H->>V: 16:04:02 노드 9/9, 16:05 makestep
    V->>D: 16:07:15 CNPG pg-main-2→pg-main-1 (TL3)
    H->>D: 16:20 pg-main-3 재클론, 16:26 Vault unseal, 16:21 catalog 재시작
    H->>V: 16:28 smoke prod 38 PASS
```

## 3. 원인

- 확인: 호스트 슬립 중 VM 정지(`pmset-sleep-wake.txt`), VM 시계 -685초(`clock-skew-and-makestep.txt`), chrony `makestep 1 3`(노드 `/etc/chrony/chrony.conf:57`).
- 확인: `pg-main-3` 은 옛 primary 의 TL2 WAL `0/27000000~0/28000000`(체크포인트·SWITCH 뿐)을 갖고 있어 새 TL3 과 prev-link 불일치(`pg_controldata` TL2 vs TL3, `pg_waldump`).
- 확인: 오래된 catalog 파드 2개는 Redis `client list` 에 없고 `redis_error`·`fallback` 만 증가.
- 추정: Vault 봉인은 슬립 중 파드 재시작; `00000004.history` 의 출처 미확정.

## 4. 해결

1. 시계: `infra/cluster/scripts/fix-clock.sh core` (이번엔 `chronyc burst` + `makestep` 수동, 16:05경).
2. PG 레플리카: 행 수 기록 → `kubectl delete pvc -n data pg-main-3 pg-main-3-wal && kubectl delete pod -n data pg-main-3` → 2~3분 뒤 `streaming/quorum` 2개 → `verify.sh prod` PASS.
3. Vault: `secops/vault/scripts/init-unseal.sh` → `demo.sh` PASS(첫 실행 FAIL 후 재실행 PASS, 원인 미확정).
4. Redis: master 확인(Sentinel) → catalog 오래된 파드 삭제 → `smoke.sh prod` 38 PASS. PG `reservation` 30행 = Redis `resv:*` 30키로 유실 없음 확인.
5. 전수 점검: 비정상 파드 0(platform/dev/prod), ArgoCD Synced/Healthy, `netpol-verify.sh prod` 18/18(`final-sweep.txt`).

복구 시간: 노드 9/9 약 9분 · prod 파드 약 15분 · dev 약 20분 · 완전 정상화 약 34분(wake 15:55:02 → 16:29).

## 5. 재발방지

- `infra/cluster/scripts/host-awake.sh`(caffeinate; **덮개 슬립은 `sudo pmset -a disablesleep 1` 을 사용자가 결정해야 막힘**), `fix-clock.sh`, `status.sh` 시계 경고, Ansible `common` `makestep 1.0 -1`(`--tags chrony`, 9대 적용 완료).
- `HOWTOUSE.md` §2·§8 에 깨어난 뒤 절차.
- 당시의 미적용 제안(알림은 뒤에 TS-081·145 로 추가했고, 복구는 `infra/ops/resume.yml` 로 자동화했다): 노드 NotReady·`node_timex_offset_seconds`·복제 streaming 0·Vault sealed·Sentinel switch-master 알림(TS-052), 카탈로그 Lettuce 토폴로지 갱신 설정(S1).
