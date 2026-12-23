# 3차 검토 — 데이터 유실을 겪은 SRE

> AI 에이전트가 새 세션에서 당직 안내서와 스크립트를 읽고 가짜 입력으로 시험한 기록이다. 실제 사람의 검토가 아니다. 줄 번호는 고치기 전 기준이다(2026-12-23). 9건 모두 반영했고, 판매 중지 방법은 [남은 문제 16번](../../docs/open-issues.md)으로 남겼다.

확실한 문제 9건이다. 1~5번이 데이터·장애에 직접 영향을 준다. 저장소는 고치지 않았고 VM 도 켜지 않았다.

1. **docs/guide/04-operator.md:112-120** → 삭제 가드가 앞 블록에서 저장한 `$P` 만 본다. 그 사이 주 서버가 바뀌거나 지난 사고의 셸을 다시 쓰면 **지금의 주 서버 PVC 를 지운다**. N 이 정상 `streaming` 복제본인지도 보지 않아, 번호를 잘못 적으면 마지막 동기 복제본이 사라지고 쓰기가 막힌다(prod 는 `dataDurability: required`). 가짜 kubectl 로 P=1(옛 값), N=2 를 넣자 삭제 명령이 그대로 나갔다.
   → 삭제 블록 안에서 `currentPrimary` 를 다시 읽는다. `pg_stat_replication` 에 `pg-main-N` 이 없고 다른 복제본 1대가 `streaming` 일 때만 지운다.
2. **sre/scripts/mem-guard.sh:13-14** → 삭제가 3번 실패하면 감시를 끝낸다(가짜 kubectl 로 확인, rc=3). API 가 멈추는 TS-143 상황에서는 삭제도 실패하기 쉬운데, 부하는 감시 없이 계속된다. 메시지는 `mem-guard.txt` 에만 남고 `loadgen.sh` 는 최대 40분을 기다린다.
   → 지워지거나 stop-file 이 생길 때까지 재시도하고, 실패를 터미널에도 알린다.
3. **sre/scripts/loadgen.sh 의 `kc wait` 뒤 `touch "$STOPFILE"`, `cleanup`** → (코드 분석) wait 가 API 오류로 끝나거나 Ctrl-C 를 눌러도 stop-file 이 생겨 감시가 꺼진다. Job 은 지우지 않으므로 부하가 남는다.
   → Job 의 완료·실패·삭제를 확인한 뒤에만 stop-file 을 만들고, 중단 경로에서는 Job 부터 지운다.
4. **docs/guide/04-operator.md:129, 145-151** → `RedisMasterChanged` 직후 검사하면 정상이어도 `FAIL` 이 날 수 있다. TS-101 후속 4 에서 I3 는 종료 직후 +12/+7 로 FAIL, hold 만료 뒤(+330초) PASS 였다. 판매 중이면 I3·I7(outbox)·I8(lag)도 흔들린다. 지금 문구로는 멀쩡한 판매를 멈추게 된다.
   → I1·I4b·I4h FAIL 은 즉시 넘긴다. 나머지는 주문이 잦아든 뒤 6분 이상 지나 다시 검사한다.
5. **docs/guide/04-operator.md:130, 151** → "판매를 멈추고"라고만 하고 방법이 없다. `HUMAN/` 을 뺀 저장소 md 를 "판매 멈춤·중단·중지·정지"로 찾아도 절차가 없다. 새벽 당직이 주문 파드를 임의로 지우면 결제 도중 끊긴 주문이 생긴다(자동 정리 없음).
   → 확인한 중지·재개 명령을 적는다. 없으면 "직접 멈추지 말고 담당자 호출"로 바꾼다.
6. **HOWTOUSE.md:59, 69, 79 · infra/ops/resume.yml:3-4** → 59줄은 재기동 뒤 `smoke.sh prod` 를 경고 없이 시킨다. 안내서 22줄의 "`RedisMasterChanged` 뒤 좌석 수 확인 전에는 smoke 금지"도 HOWTOUSE 와 resume.yml 에 없다. 재기동 직후는 Redis 주 서버가 바뀌기 쉬운 때다.
   → 세 곳에 두 조건(그 좌석을 팔지 않음, 좌석 수 확인 끝)을 적는다. `infra/cluster/scripts/host-awake.sh` 의 안내문도 `smoke.sh prod` 를 경고 없이 권하고 절 번호가 §8 로 틀렸다(실제 §2).
7. **docs/guide/04-operator.md:199-201** → 예외를 "매진된 다음"으로만 적었다. TS-146 에는 예약 뒤 약 300~360초 사이의 재시도도 좌석이 남아 있는데 환불 없이 `SOLD_OUT` 이 된다고 돼 있다(그 문서도 코드 분석, 미재현). 191줄 "`SOLD_OUT` 은 정상"과 겹쳐 돈 문제를 놓친다.
   → 예외에 이 구간을 넣고, 191줄에 "500·응답 없음 뒤의 `SOLD_OUT` 은 담당자에게"를 덧붙인다.
8. **docs/guide/04-operator.md:35** → "FAIL 줄의 이름을 본다"가 정작 장애 때 안 맞는다. `verify.sh` 는 `set -e` 라 주 서버나 `redis-0` 에 exec 가 실패하면 그 자리에서 끝난다. 가짜 kubectl 시험에서 `PASS cnpg.primary` 다음 오류 한 줄로 끝났고 `RESULT` 도, Redis·Kafka 점검도 없었다.
   → "`RESULT` 줄이 없으면 중간에 멈춘 것이고 뒤 항목은 점검되지 않았다"를 적거나, `verify.sh` 가 exec 실패를 FAIL 로 찍고 계속하게 한다.
9. **observability/rules/alerts.yaml:90-92** → `increase([2m])` 에 `for: 1m` 이라 한 번의 짧은 거절도 critical 로 울린다. promtool 로 카운터가 0→3 으로 한 번만 오르는 입력을 넣자 firing 이 됐다. `for` 가 단발을 거르지 못한다.
   → 의도가 아니면 `for` 를 2분보다 길게 하거나 임계값을 두고, "한 번만 거절" 시험을 넣는다.

작은 어긋남: 04-operator.md:213 은 PostgreSQL 주 서버가 "둘"이어도 경보가 울리는 것처럼 읽히지만, 그 규칙은 Redis 에만 있다.

문제를 찾지 못한 것
- `resume.yml` 의 주소 변경 중단: 같은 구조를 가짜 `status.sh` 로 돌려 안내문까지 나오는 것을 확인했다.
- `incident-gap-alerts.yaml`: 식의 우선순위와 라벨 매칭이 맞고 `check.sh` 는 전부 통과했다. `ClusterClockAhead` 는 식만 읽었다.
- `AdmissionTokenFilter.java`: 코드와 라우트 id 만 대조했다. 단위 테스트는 돌리지 않았다.
- `dlq-replay.py` 와 `verify-invariants.sh` 의 인자, DLQ 30일 보관, 멱등키 24시간은 문서와 맞다.
