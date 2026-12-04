# settlement-ledger-service

- `order.paid`(group `settlement-ledger`) → **한 TX**: `processed_events`(멱등) + 프로젝션 + `journal_entry` + `ledger_posting` + outbox(`ledger.posted`)
- 복식부기: `D 1100` = `C 4000`(매출) + `C 4100`(수수료, `ledger.fee-rate`). 수수료는 반올림하고 매출 = 총액 − 수수료라 항상 정확히 균형. DB는 **COMMIT 시점 deferred constraint trigger**로 `SUM(D)=SUM(C)=total` 강제, 원장은 append-only 트리거
- `ledger_posting`: `PARTITION BY RANGE (posting_date)` 월별. Flyway V2가 -1..+12개월 생성, `ensure_ledger_partition()` 함수(멱등, advisory lock) + `PartitionMaintenance`(일 1회) + 과거 월 이벤트 도착 시 자동 생성
- 대사: `GET /api/ledger/reconciliation?date=` (읽기 풀 `DB_READ_URL`), `POST /internal/ledger/reconcile?date=` (쓰기 풀, `reconciliation_run` 기록), 매일 03:30 배치. 탐지: `ORDER_WITHOUT_JOURNAL`, `JOURNAL_WITHOUT_ORDER`, `AMOUNT_MISMATCH`, `UNBALANCED_ENTRY`; 게이지 `ledger_reconciliation_mismatches`
