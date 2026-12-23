# infra/ops — 운영 작업 자동화

**결론**: 손으로 하던 운영 작업 다섯 가지를 코드로 옮겼다(2026-12-23). 메시지를 실제로 다시 보내는 `dlq-replay.py --apply` 와 복제본을 실제로 지우는 `rebuild-replica.sh --apply` 는 아직 써 보지 않았다. `resume.yml` 은 VM 9대가 모두 꺼진 상태에서도 **9분 19초** 만에 끝났다.

```mermaid
flowchart LR
  A["맥이 잠들었거나<br/>VM 을 껐다"] --> R["resume.yml"] --> R1["VM · 시계 · Vault<br/>DB 대기 · 점검"]
  B["백업이 정말<br/>되살아나나?"] --> D["restore-drill.yml"] --> D1["임시 DB 로 복원<br/>운영과 비교 후 삭제"]
  C["DLQ 에<br/>메시지가 쌓였다"] --> Q["dlq-replay.py"] --> Q1["목록 확인<br/>--apply 로 재처리"]
  P["DB 복제본이<br/>못 돌아온다"] --> B2["rebuild-replica.sh"] --> P1["안전한지 확인<br/>--apply 로 다시 만듦"]
  L["부하 시험"] --> G["mem-guard.sh"] --> G1["워커 메모리 85% 면<br/>시험 중단"]
```

## 사용법

```bash
cd infra/ops
ansible-playbook resume.yml                          # 켜기와 점검. prod smoke 는 재고를 초기화해 빼 둔다(-e smoke_prod=true 로 포함)
ansible-playbook restore-drill.yml                   # 백업 복원 훈련 (약 2분)
./dlq-replay.py prod --since 2026-12-23T11:00        # 목록만. 보내려면 --apply
./rebuild-replica.sh 2                               # prod DB 복제본 pg-main-2 를 확인만. 다시 만들려면 --apply
```

`mem-guard.sh` 는 `sre/scripts/loadgen.sh` 가 알아서 실행한다. 기준은 `MEM_ABORT_PCT` 로 바꾼다. 중단된 시험의 수치는 결과로 쓰지 않는다.

## 실행 결과

| 도구 | 결과 | 원본 |
|---|---|---|
| `restore-drill.yml` | 2회, **114초 / 125초** 만에 복원. 주문 약 70만 건, 결제 금액, 분개, 확정 좌석이 두 번 모두 운영과 같음. 2회차에는 임시 자원이 남지 않는 것도 확인 | [1회](../../docs/evidence/ops-automation-20261223/restore-drill.txt) · [2회](../../docs/evidence/ops-automation-20261223/restore-drill-2.txt) |
| `resume.yml` | 꺼진 상태에서 1회 통과, **9분 19초**. 점검은 서비스가 뜨는 동안 실패했다가 다시 시도해 통과했다(데이터 1회, 서비스 5회. 한도 5회를 다 써서 10회로 늘렸다). 켜진 상태에서도 통과 | [꺼진 상태](../../docs/evidence/ops-automation-20261223/resume-cold.txt) · [켜진 상태](../../docs/evidence/ops-automation-20261223/resume.txt) |
| `dlq-replay.py` | 목록 확인만 실행. 손으로 재처리했던 19건과 건수가 같음. `--apply` 는 실행하지 않음 | — |
| `mem-guard.sh` | **실제 부하 시험을 한 번 멈췄다**(2026-12-23 밤, `prod-w3` 85%, DB·Kafka 재시작 없음). dev 의 시험용 Job 을 기준 5% 로 지우는 것도 확인. 메모리를 3번 연속 못 읽어도 중단하고, Job 을 지울 때까지 다시 시도하는 것은 가짜 `kubectl` 로 확인 | [기록](../../sre/reports/02-write-refund-fix/after-warmup-aborted/mem-guard.txt) |
| `rebuild-replica.sh` | 고장 난 prod DB 복제본을 다시 만든다. 기본은 확인만 하고 `--apply` 를 줘야 지운다. 주 서버, 정상 복제본, 전환 중, 보관 고장, 읽기 실패에서 지우지 않는 것을 가짜 `kubectl` 로 확인. 실제 클러스터에서는 쓰지 않음 | — |

## 안전장치

- **복원 훈련**: 운영 DB 에는 조회와 WAL 파일 넘기기만 한다. 임시 DB 는 백업 저장소를 읽기만 하고, 실패해도 지워진다. 워커 메모리가 모두 85% 이상이면 시작하지 않는다.
- **재처리**: `--apply` 가 없으면 보내지 않는다. 같은 `eventId` 는 한 번만 보낸다.
- **자동 실행 없음**: 정해진 시각에 스스로 돌지 않는다. 맥 한 대의 메모리가 빠듯해 사람이 실행한다.
