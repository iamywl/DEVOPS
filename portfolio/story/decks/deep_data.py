#!/usr/bin/env python3
"""데이터 심화 덱. DBA 와 데이터 엔지니어가 스키마, 잠금, 복제, 백업, 큐를 파고들 때 읽는다.

    python3 portfolio/story/decks/deep_data.py [미리보기 PNG 폴더]

앱 코드는 deep_backend.py, 플랫폼은 deep_infra.py 가 맡는다. 근거의 큰 줄기는 docs/guide/expert/dba.md 이다.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from deckkit import PROBLEMS, Deck  # noqa: E402

OUT = Path(__file__).resolve().parent / "DEVOPS_deep_data.pptx"
D = Deck("데이터 심화: 스키마에서 복구까지")
flow, table, box, text, link, arrow, icon = D.flow, D.table, D.box, D.text, D.link, D.arrow, D.icon
MIG = "db/migration"


def code(x, y, w, h, title, src, pt=12):
    """실제 파일에서 옮긴 짧은 발췌."""
    text(x, y, w, .3, title, 14, "teal", bold=True)
    box(x, y + .36, w, h - .36, src, "pale", "ink", pt, align="l", anchor="t", pad=.15)


def note(x, y, w, h, title, body, fill="mint", col="teal"):
    box(x, y, w, h, "", fill)
    text(x + .2, y + .12, w - .4, .3, title, 14, col, bold=True)
    text(x + .2, y + .47, w - .4, h - .55, body, 14)


def story(title, lead, src, steps, notes="", second="틀린 가설"):
    """사고 하나: 증상 → 틀린 가설(또는 헷갈린 단서) → 증거 → 고침"""
    D.slide(title, lead, src, notes)
    names = (("증상", "rose", "coral"), (second, "sand", "ink"), ("증거", "pale", "ink"), ("고침", "mint", "teal"))
    for i, ((n, f, c), b) in enumerate(zip(names, steps)):
        X = .6 + i * 3.1
        box(X, 1.95, 2.8, 2.3, "", f)
        text(X + .18, 2.07, 2.44, .34, n, 16, c, bold=True)
        text(X + .18, 2.5, 2.44, 1.7, b, 14)
        if i:
            arrow(X - .3, 3.1, X, 3.1)


# ───────────────────────── 시작
D.section("시작")
D.slide("데이터 심화: 스키마에서 복구까지", dark=True, notes="앱 코드 흐름은 '백엔드 심화' 덱, 클러스터와 배포는 '인프라 심화' 덱에 있다.")
text(.8, 3.25, 11.6, .9, "PostgreSQL · Redis · Kafka 가 돈과 좌석을 어떻게 지키고, 어디서 아직 새는가", 20, "white")
text(.8, 6.3, 11.6, .6, "독자: DBA, 데이터 엔지니어   ·   앱 코드는 '백엔드 심화', 플랫폼은 '인프라 심화' 덱\n코드·설정·실험 기록에서만 옮겼다. 실행 중인 DB 는 조회하지 않았다", 14, "white")

D.slide("먼저 결론", "확정된 좌석과 돈은 DB 제약이 지킨다. 커지는 표와 시간 제한이 가장 먼저 고칠 일이다.",
        "docs/guide/expert/dba.md, sre/reports/e3-cnpg-kill-0.2.13/, infra/ops/README.md", "143건은 한 번에 1건씩 보낸 프로브라 대량 쓰기 중의 유실을 뜻하지 않는다.")
for i, (n, t, b) in enumerate([("0건", "성공 응답한 주문의 유실", "primary 강제 종료 3회, 부하 없음\n201 응답 143건이 모두 남음"), ("27~33초", "그동안 주문이 멈춤", "33.1 / 27.7 / 27.0초\n3회 중 1회가 목표 30초 초과"), ("114 · 125초", "백업에서 되살림", "임시 DB 1대까지의 시간\n집계 4개가 운영과 같음")]):
    X = .6 + i * 4.13
    box(X, 1.9, 3.84, 2.3, "", "mint")
    text(X + .2, 2.02, 3.44, .62, n, 30, "teal", "c", True)
    text(X + .2, 2.72, 3.44, .34, t, 16, "ink", "c", True)
    text(X + .2, 3.2, 3.44, .8, b, 14, "ink", "c")
text(.6, 4.5, 12.1, .35, "아직 새는 곳", 16, "coral", bold=True)
for i, (t, b) in enumerate([("끝없이 커지는 표", "outbox 와 processed_events 를 지우는 작업이 없다"), ("시간 제한 없음", "statement · lock · socket 제한 설정을 찾지 못했다"), ("장부 트리거의 빈틈", "이미 있는 분개에 줄을 더하면\n검사하지 않는다"), ("모두 한 맥 안", "맥을 잃으면 DB 와 백업을\n함께 잃는다")]):
    X = .6 + i * 3.1
    box(X, 4.95, 2.8, 1.7, "", "rose")
    text(X + .15, 5.08, 2.5, .34, t, 16, "coral", bold=True)
    text(X + .15, 5.52, 2.5, 1.0, b, 14)

# ───────────────────────── 1 스키마
D.section("1 스키마")
D.slide("DB 5개가 한 인스턴스를 나눠 쓴다", "서비스는 자기 DB 만 쓴다. 대신 WAL, 연결 수, 장애는 다섯이 함께 겪는다.",
        "infra/data-ha/base/cnpg/databases.yaml, services/*/src/main/resources/" + MIG + "/", "서비스가 서로의 DB 를 직접 읽지 않으므로 외래 키도 DB 안에서만 있다.")
icon("postgresql", 12.2, 1.25, .5)
table(1.95, [1.4, 1.8, 6.7, 2.2], [
    ["DB", "소유 롤", "주요 표", "쓰는 서비스"],
    ["orders", "order_app", "orders · payments · idempotency_keys · outbox", "주문 · 결제"],
    ["inventory", "inventory_app", "inventory_bucket · reservation · reservation_allocation\nitem_price · processed_events · outbox", "재고"],
    ["ledger", "ledger_app", "journal_entry · ledger_posting(월별) · order_paid_projection\nprocessed_events · reconciliation_run · outbox", "정산 장부"],
    ["audit", "audit_app", "audit_log · notification_log", "알림 · 감사"],
    ["catalog", "catalog_app", "event · seat_section · product", "카탈로그"]], .66)
note(.6, 6.02, 12.1, .85, "앱 롤이 표의 소유자다", "마이그레이션과 앱이 같은 롤을 쓴다. 그래서 앱 롤로 트리거를 끌 수 있고, 권한으로는 막지 못한다.", "sand", "ink")

D.slide("불변식을 무엇이 지키나", "앱이 실수해도 DB 가 거절하도록 제약을 걸었다. 오른쪽 열은 제약이 막지 못하는 것이다.",
        "orders V1·V2, inventory V3, ledger V1 (services/*/src/main/resources/" + MIG + "/), docs/guide/expert/dba.md §3")
table(1.85, [2.4, 5.2, 4.5], [
    ["지킬 것", "제약", "막지 못하는 것"],
    ["좌석보다 많이\n팔지 않는다", "CHECK (sold <= capacity)   버킷마다", "예약 합계와 sold 가 같은지"],
    ["같은 키는\n한 번만 실행", "idempotency_keys PRIMARY KEY\norders.idempotency_key UNIQUE", "60초 넘게 멈춘 첫 실행과\n넘겨받은 실행이 겹치는 것"],
    ["주문당 결제\n기록 1건", "payments.order_id UNIQUE", "결제사를 두 번 부르는 것"],
    ["환불을\n되돌리지 않는다", "BEFORE UPDATE 트리거\nREFUNDING → REFUNDED 만 허용", "상태 열을 쓰지 않는 변경"],
    ["차변 = 대변", "커밋 때 검사하는 지연 제약 트리거", "나중에 더 넣은 줄"],
    ["같은 이벤트는\n한 번만 반영", "PRIMARY KEY (event_id, consumer)\njournal_entry.event_id · order_id UNIQUE", "도착하지 않은 이벤트"]], .7)

# ───────────────────────── 2 잠금
D.section("2 잠금")
D.slide("한 행에 몰린 재고를 버킷으로 나눴다", "확정은 복제 확인이 끝날 때까지 행을 잠근다. 행이 하나면 커밋이 한 줄로 선다.",
        "inventory V3__stock_buckets.sql, infra/k8s/overlays/prod/kustomization.yaml, TS-100·110", "표의 값은 버킷 16개일 때 잰 것이다. 128개만 따로 잰 값은 없다.")
code(.6, 1.85, 6.2, 2.95, "V3 의 버킷 표 (발췌)", "CREATE TABLE inventory_bucket (\n    event_id VARCHAR(64) NOT NULL,\n    sku VARCHAR(64) NOT NULL,\n    bucket_no INTEGER NOT NULL CHECK (bucket_no >= 0),\n    capacity BIGINT NOT NULL CHECK (capacity >= 0),\n    sold BIGINT NOT NULL DEFAULT 0 CHECK (sold >= 0),\n    …\n    PRIMARY KEY (event_id, sku, bucket_no),\n    CONSTRAINT chk_bucket_sold_le_capacity\n        CHECK (sold <= capacity));", 13)
text(7.1, 1.85, 5.6, .3, "좌석 1,000개를 16칸으로 (코드 기본값)", 14, "teal", bold=True)
for i in range(16):
    full = i in (2, 5, 11)
    box(7.1 + i % 4 * 1.42, 2.21 + i // 4 * .62, 1.34, .54, f"{i}번 · {63 if i < 8 else 62}", "teal" if full else "mint", "white" if full else "ink", 14, True)
text(7.1, 4.69, 5.6, .3, "진한 칸: 지금 다른 확정이 잠근 버킷 (예시)", 14, "gray")
table(5.05, [3.9, 2.7, 2.7, 2.8], [["500 VU 로 1,000석 팔기 (3회)", "팔린 수", "구간 TPS", "잠금 대기"], ["한 행 (앱 0.2.0)", "503 · 341 · 357", "7.7 · 4.9 · 5.1", "표본당 6~27건"], ["버킷 16개 (앱 0.2.2)", "1,000 · 1,000 · 1,000", "36.1 · 30.3 · 48.2", "0건"]], .46)
text(.6, 6.54, 12.1, .3, "prod 는 지금 128개다. 다른 변경과 함께 넣어 단독 효과는 모른다. 버킷 수는 재고를 적재할 때 정해진다.", 14, "gray")

D.slide("확정은 세 단계로 자리를 찾는다", "대부분 첫 단계에서 끝난다. 기다리는 길에서는 한 문장이 한 행만 기다린다.",
        "services/inventory-lock-service/.../StockBuckets.java:36-94", "rot 는 호출마다 다른 시작 위치다. 3단계는 한 버킷에 수량이 들어가지 않을 때 쓴다.")
a = box(.6, 1.9, 3.7, 1.35, "1. 잠기지 않은 버킷을 집는다\nSKIP LOCKED\n기다리지 않는다", "mint", "ink", 14, True)
b = box(4.8, 1.9, 3.7, 1.35, "2. 후보 하나를 기다린다\n잠금 없이 고르고\n조건부 UPDATE 1행", "sand", "ink", 14, True)
c = box(9.0, 1.9, 3.7, 1.35, "3. 모두 번호순으로 잠근다\n여러 버킷에 나눠 뺀다\n모자라면 거절", "rose", "ink", 14, True)
link(a, 3, b, 1); link(b, 3, c, 1)
code(.6, 3.5, 5.9, 3.3, "1단계 문장 (줄바꿈만 바꿈)", "WITH pick AS MATERIALIZED (\n  SELECT bucket_no FROM inventory_bucket\n  WHERE event_id = ? AND sku = ?\n    AND capacity - sold >= ?\n  ORDER BY (bucket_no + ?) % ? LIMIT 1\n  FOR UPDATE SKIP LOCKED)\nUPDATE inventory_bucket b\n  SET sold = b.sold + ?, updated_at = now()\n  FROM pick WHERE b.event_id = ? AND b.sku = ?\n    AND b.bucket_no = pick.bucket_no\n  RETURNING b.bucket_no", 14)
code(6.8, 3.5, 5.9, 1.75, "2단계 문장", "UPDATE inventory_bucket\n  SET sold = sold + ?, updated_at = now()\n  WHERE event_id = ? AND sku = ? AND bucket_no = ?\n    AND capacity - sold >= ?\n  RETURNING bucket_no", 14)
note(6.8, 5.42, 5.9, 1.38, "처리량의 천장 (추정)", "버킷 수 ÷ 잠금 시간. 커밋 38 ms 만 넣으면 16개는 초당 약 420건, 128개는 약 3,400건이다. 왕복 시간을 빼서 실제는 더 낮다.")

D.slide("한 행만 고르는 문장이 여러 행을 잠갔다", "LIMIT 1 이어도, 재검사에서 떨어진 행의 잠금은 트랜잭션이 끝날 때까지 남는다.",
        "docs/troubleshooting/README.md TS-112, StockBuckets.java:72-87", "PostgreSQL 의 LockRows 가 Limit 아래에 있어 생긴 일이다. 40회 반복에서 0회라는 것이지 확률 0 을 증명한 것은 아니다.")
text(.6, 1.85, 5.9, .3, "고치기 전: FOR UPDATE 로 기다림", 14, "coral", bold=True)
A = box(.6, 2.35, 1.8, .9, "확정 A", "ink", "white", 14, True); B = box(.6, 4.05, 1.8, .9, "확정 B", "ink", "white", 14, True)
r4 = box(4.4, 2.35, 2.1, .9, "버킷 4\nA 가 쥠", "rose", "coral", 14, True); r6 = box(4.4, 4.05, 2.1, .9, "버킷 6\nB 가 쥠", "rose", "coral", 14, True)
arrow(2.4, 2.65, 4.4, 2.65, "gray"); arrow(2.4, 4.65, 4.4, 4.65, "gray")
arrow(2.4, 3.0, 4.4, 4.2, "coral", dash=True); arrow(2.4, 4.3, 4.4, 3.05, "coral", dash=True)
text(.6, 5.1, 5.9, .3, "실선: 쥔 잠금   점선: 기다리는 잠금 → 순환", 14, "gray")
text(6.9, 1.85, 5.8, .3, "고친 뒤: 잠금 없이 고르고 1행만 기다림", 14, "teal", bold=True)
A2 = box(6.9, 2.35, 1.8, .9, "확정 A", "ink", "white", 14, True); B2 = box(6.9, 4.05, 1.8, .9, "확정 B", "ink", "white", 14, True)
q4 = box(10.6, 2.35, 2.1, .9, "버킷 4", "mint", "ink", 14, True); q6 = box(10.6, 4.05, 2.1, .9, "버킷 6", "mint", "ink", 14, True)
link(A2, 3, q4, 1, "teal"); link(B2, 3, q6, 1, "teal")
text(6.9, 5.1, 5.8, .3, "다른 행을 쥔 채 기다리지 않는다", 14, "gray")
note(.6, 5.6, 5.9, 1.3, "반복 시험 (좌석 10개, 스레드 30개)", "고치기 전 40회 중 6회 교착, 고친 뒤 40회 중 0회. 교착 감지 횟수도 0 인지 함께 단언한다.")
note(6.8, 5.6, 5.9, 1.3, "남은 순환", "1단계가 놓친 행의 잠금이 남은 채 2·3단계로 가면 이론상 순환이 있다. 그래서 40P01 은 최대 3회 시도한다.", "sand", "ink")

D.slide("격리 수준과 잠금 순서", "격리 수준은 기본값인 READ COMMITTED 로 본다. 바꾼 설정을 찾지 못했다. 정합성은 조건부 갱신으로 얻는다.",
        "StockBuckets.java, IdempotencyStore.java:36-59, OutboxRelay.java:90-137, ledger V1, IdempotentConsumer.java")
table(1.85, [2.5, 5.0, 4.6], [
    ["경로", "쓰는 방법", "기다리는 곳"],
    ["좌석 확정", "SKIP LOCKED → 조건부 UPDATE → 번호순 잠금", "2단계 1행, 3단계 모든 버킷"],
    ["좌석 취소", "기록된 버킷을 번호순으로 갱신", "그 버킷의 행"],
    ["멱등키 선점", "INSERT … ON CONFLICT DO NOTHING", "같은 키의 미커밋 행"],
    ["멱등키 인계", "UPDATE … WHERE locked_at < now() − 60초", "그 키의 행"],
    ["결제 상태", "UPDATE … WHERE status IN (…)", "그 주문의 결제 행"],
    ["이벤트 발송", "FOR UPDATE SKIP LOCKED, 100행씩", "기다리지 않음"],
    ["이벤트 중복 제거", "processed_events 에 INSERT", "같은 이벤트의 미커밋 행"],
    ["장부 파티션 생성", "pg_advisory_xact_lock", "같은 생성 작업"]], .46)
note(.6, 6.09, 12.1, .8, "READ COMMITTED 라서", "행 잠금을 얻은 뒤 WHERE 를 최신 값으로 다시 검사한다. 그래서 '남은 자리' 조건을 UPDATE 안에 둔다.")

# ───────────────────────── 3 쓰기 경로
D.section("3 쓰기 경로")
D.slide("주문 한 건의 커밋: 무엇이 복제를 기다리나", "고객에게 답할 내용은 기다리고, 잃어도 다시 만들 수 있는 것은 기다리지 않는다.",
        "IdempotencyStore.java:37-41·79-81, OrderService.java, OutboxRelay.java:125-133, docs/guide/expert/dba.md §3.3", "순서 보장은 WAL 이 한 줄이라는 PostgreSQL 의 일반 동작에 기대며 이 저장소에서 따로 시험하지 않았다.")
st = [("① 키 선점", "비동기", "sand", "ink"), ("② 결제 시작 기록\nINITIATED", "동기", "teal", "white"), ("③ 결제사 호출", "DB 밖", "pale", "ink"), ("④ 주문 + Outbox\n+ 키 완료", "동기", "teal", "white"), ("⑤ 발송 표시\nsent_at", "비동기", "sand", "ink")]
bs = []
for i, (t, m, f, c) in enumerate(st):
    X = .6 + i * 2.5
    text(X, 1.85, 2.1, .3, m, 14, "teal" if m == "동기" else "gray", "c", True)
    bs.append(box(X, 2.2, 2.1, 1.05, t, f, c, 14, True))
for p, q in zip(bs, bs[1:]):
    link(p, 3, q, 1)
code(.6, 3.55, 6.3, 1.75, "① 이 문장만 비동기 커밋 (발췌)", "WITH s AS MATERIALIZED (\n  SELECT set_config('synchronous_commit', 'off', true))\nINSERT INTO idempotency_keys(idempotency_key, request_hash, status)\n  SELECT ?, ?, 'IN_PROGRESS' FROM s\n  ON CONFLICT DO NOTHING")
note(7.2, 3.55, 5.5, 1.75, "왜 ① 을 기다리지 않아도 되나", "WAL 은 한 줄이다. ② 의 복제 확인은 그보다 앞선 ① 도 기록됐다는 뜻이다. ② 가 끝나기 전에는 결제사를 부르지 않는다.")
note(.6, 5.5, 3.7, 1.4, "⑤ 를 잃으면", "같은 이벤트를 다시 보낸다. 받는 쪽이 eventId 로 거른다.")
note(4.6, 5.5, 8.1, 1.4, "두 실행이 겹칠 수 있는 세 경우 (코드로 추론, 미재현)", "가. 첫 실행이 60초 넘게 멈춤   나. 페일오버로 선점이 사라진 뒤 재시도\n다. 결제 전에 실패한 첫 실행이 discard 로 남의 선점을 지움\n이중 청구를 막는 것은 결제사의 멱등성이다. 지금은 모의 결제다.", "rose", "coral")

D.slide("Outbox: 표를 큐로 쓸 때의 비용", "업무 변경과 이벤트를 한 트랜잭션에 넣는다. 대신 DB 가 큐의 부담을 진다.",
        "orders V1__orders_schema.sql, OutboxRelay.java:76-137, docs/guide/expert/dba.md §3.4", "HOT 과 vacuum 설명은 PostgreSQL 의 일반 동작이다. bloat 를 잰 기록은 없다.")
flow(1.85, .95, [("업무 변경 + 이벤트\n한 트랜잭션", "teal", "white"), ("200 ms 마다\n100행 읽기", "pale", "ink"), ("Kafka 응답 대기\n최대 10초", "sand", "ink"), ("sent_at 표시\n비동기 커밋", "pale", "ink")])
code(.6, 3.05, 6.0, 2.15, "읽는 문장과 부분 인덱스", "SELECT id, event_id, topic, aggregate_id, payload, traceparent\n  FROM outbox WHERE sent_at IS NULL\n  ORDER BY id LIMIT ? FOR UPDATE SKIP LOCKED\n\nCREATE INDEX idx_outbox_unsent\n  ON outbox (id) WHERE sent_at IS NULL;")
note(6.9, 3.05, 5.8, 2.15, "좋은 점", "인덱스에 미발송 행만 있어 읽는 비용은 표 크기가 아니라 밀린 양을 따른다.\n파드 여러 대가 서로 다른 묶음을 가져간다. 대신 전체 순서는 없다.")
for i, (t, b) in enumerate([("HOT 갱신이 안 된다", "sent_at 이 인덱스 조건이라 표시할 때마다 다른 인덱스에도 새 항목이 생긴다"), ("트랜잭션이 길어진다", "Kafka 가 느리면 행 잠금과 vacuum 기준점이 그만큼 붙잡힌다"), ("지우는 작업이 없다", "결제된 주문 1건이 orders DB 에 2행을 남기고 계속 쌓인다")]):
    note(.6 + i * 4.13, 5.4, 3.84, 1.5, t, b, "rose", "coral")

D.slide("장부: 커밋 순간에 차변과 대변을 맞춘다", "줄을 하나씩 넣는 동안은 늘 맞지 않는다. 그래서 검사를 커밋 때로 미룬다.",
        "services/settlement-ledger-service/.../V1__ledger_schema.sql:63-105, LedgerPostingService.java:68-96", "차변·대변의 수수료 비율 3% 는 application.yml 의 LEDGER_FEE_RATE 기본값이다.")
code(.6, 1.85, 6.1, 3.0, "검사 함수와 트리거 (발췌)", "SELECT COALESCE(SUM(amount) FILTER (WHERE direction = 'D'), 0),\n    COALESCE(SUM(amount) FILTER (WHERE direction = 'C'), 0), COUNT(*)\n  INTO d, c, n FROM ledger_posting\n  WHERE journal_entry_id = NEW.id AND posting_date = NEW.entry_date;\nIF n < 2 OR d <> c OR d <> NEW.total_amount THEN\n    RAISE EXCEPTION 'journal % is not balanced: …'\n\nCREATE CONSTRAINT TRIGGER trg_journal_balanced\n    AFTER INSERT ON journal_entry\n    DEFERRABLE INITIALLY DEFERRED\n    FOR EACH ROW EXECUTE FUNCTION assert_journal_balanced();")
text(7.0, 1.85, 5.7, .3, "표 100,000원 한 장의 분개 (예시, 수수료 3%)", 14, "teal", bold=True)
text(7.0, 2.25, 1.3, .3, "차변", 14, "ink", bold=True); text(7.0, 3.2, 1.3, .3, "대변", 14, "ink", bold=True)
box(7.8, 2.21, 4.9, .7, "1100 받을 돈 100,000", "ink", "white", 14, True, shape="rect")
box(7.8, 3.16, 4.9 * .97, .7, "4000 표 매출 97,000", "teal", "white", 14, True, shape="rect"); box(7.8 + 4.9 * .97, 3.16, 4.9 * .03, .7, "", "gold", shape="rect")
box(7.8, 3.99, .18, .18, "", "gold", shape="rect")
text(8.08, 3.93, 4.6, .3, "노란 부분: 4100 수수료 3,000", 14, "ink", bold=True)
text(7.0, 4.35, 5.7, .5, "분개·줄·중복 제거·다음 이벤트가 한 트랜잭션이다", 14, "gray")
table(5.05, [3.0, 4.2, 4.9], [["장치", "막는 것", "막지 못하는 것"], ["지연 제약 트리거", "맞지 않는 새 분개의 커밋", "기존 분개에 줄 추가, 날짜가 다른 줄"], ["추가 전용 트리거", "UPDATE, DELETE", "TRUNCATE, 파티션 분리, 소유자의 해제"], ["월별 파티션", "posting_date 로 한 달만 읽는다", "오래된 달을 떼는 절차가 없다"]], .46)

D.slide("운영 중에 스키마를 바꾼 두 방법", "옛 파드와 새 파드가 함께 도는 몇 분을 견디게 만들었다.",
        "inventory V3__stock_buckets.sql, orders V2~V4, docs/guide/expert/dba.md §3.2")
text(.6, 1.85, 12.1, .3, "재고 V3: 표를 버킷으로 바꾸고 옛 이름은 뷰로 남긴다", 16, "teal", bold=True)
flow(2.25, .95, [("EXCLUSIVE 잠금\n쓰기만 막음", "sand", "ink"), ("버킷 만들고\n값 복사", "pale", "ink"), ("옛 표 이름을\n_legacy 로", "pale", "ink"), ("같은 이름의 뷰\n+ UPDATE 트리거", "mint", "ink"), ("뷰·옛 표 제거\n아직 안 함", "rose", "coral")], gap=.4)
text(.6, 3.45, 5.9, .3, "주문 V2~V4: 제약을 나눠서 건다", 16, "teal", bold=True)
code(.6, 3.8, 6.3, 2.1, "V2 와 V3 (발췌)", "SET LOCAL lock_timeout = '3s';\nALTER TABLE payments ADD CONSTRAINT payments_status_check\n    CHECK (status IN ('INITIATED', 'SUCCEEDED', 'FAILED',\n        'REFUNDING', 'REFUNDED')) NOT VALID;\n-- V3\nALTER TABLE payments VALIDATE CONSTRAINT payments_status_check;")
note(7.2, 3.8, 5.5, 2.1, "왜 둘로 나누나", "NOT VALID 는 기존 행을 읽지 않아 센 잠금이 짧다. 검증은 약한 잠금으로 따로 한다.\n3초 안에 잠금을 못 얻으면 실패시킨다. 뒤의 결제가 줄 서지 않게 하려는 것이다.")
note(.6, 6.02, 12.1, .92, "재고 V3 의 빈틈", "lock_timeout 이 없어 긴 조회가 있으면 뒤가 막힌다. 뷰는 UPDATE 만 받으므로 직전 버전과만 함께 돌 수 있다.", "rose", "coral")

# ───────────────────────── 4 PostgreSQL
D.section("4 PG 운영")
D.slide("연결 예산: 곱셈을 먼저 한다", "롤 한도 = (최대 파드 + 배포 중 1) × 파드당 풀. PgBouncer 는 쓰지 않는다.",
        "infra/data-ha/README.md §11, infra/data-ha/overlays/prod/kustomization.yaml, docs/guide/expert/dba.md §2.4, TS-060·070·136", "읽기 풀은 standby 로 간다. 페일오버 뒤 한도를 넘는 경우는 계산이며 재현하지 않았다.")
table(1.85, [2.3, 2.0, 2.2, 2.4, 1.6, 1.6], [["롤", "최대 파드 + 1", "쓰기 풀", "primary 연결", "읽기 풀", "롤 한도"], ["inventory", "9", "15", "135", "–", "135"], ["order", "9", "15", "135", "–", "135"], ["catalog", "9", "2", "18", "6 → 54", "54"], ["ledger", "4", "5", "20", "3 → 12", "20"], ["audit", "5", "4", "20", "–", "20"]], .4)
text(.6, 4.33, 12.1, .3, "primary 의 max_connections 400 (막대는 실제 비율)", 14, "ink", bold=True)
X = .6
for t, n, f, c in (("재고 135", 135, "teal", "white"), ("주문 135", 135, "gold", "ink"), ("나머지 58", 58, "mint", "ink"), ("", 11, "gray", "white"), ("여유 61", 61, "pale", "ink")):
    w = 12.1 * n / 400
    box(X, 4.67, w, .5, t, f, c, 14, True, shape="rect"); X += w
text(.6, 5.19, 12.1, .3, "회색: 관리자 예약 3 + 운영용 약 8", 14, "gray", "r")
note(.6, 5.55, 4.0, 1.38, "파드만 늘리면", "한도를 맞추기 전에는 4번째 파드부터 too many connections for role 로 실패했다.", "sand", "ink")
note(4.9, 5.55, 7.8, 1.38, "페일오버 뒤의 틈 (추정)", "읽기가 고르게 있었다면 ledger 가 26개로 한도 20 을, 한 서버에 몰렸다면 catalog 도 72개로 54 를 넘는다. 한도를 올리면 합이 394 라 가용 389 를 넘으므로 max_connections 도 고쳐야 한다.", "rose", "coral")

D.slide("동기 복제의 값은 얼마인가", "한 연결에는 비싸고, 여러 연결이 몰리면 커밋이 묶여 싸진다.",
        "infra/data-ha/overlays/prod/patch-cnpg.yaml:28-32, docs/evidence/gate5-20261223/pgbench-prod.txt", "prod PG 의 임시 DB 에서 pgbench 15초씩, 한 문장 INSERT. 주문 처리량으로 읽으면 안 된다. off 는 55,726 TPS 라 그래프에 넣지 않았다. 연결 20개가 60개보다 느린 이유는 모른다.")
code(.6, 1.85, 4.6, 1.55, "prod 설정", "synchronous:\n  method: any\n  number: 1\n  dataDurability: required\n  failoverQuorum: true")
for i, (k, v) in enumerate([("any 1", "2대 중 먼저 온 1대의\nWAL 디스크 기록을 기다린다"), ("required", "2대가 모두 없으면\n쓰기를 멈춘다"), ("failoverQuorum", "최신인지 확신할 수 없으면\n자동 승격하지 않는다")]):
    box(.6, 3.52 + i * .71, 1.8, .63, k, "ink", "white", 14, True, pad=.04); box(2.45, 3.52 + i * .71, 2.75, .63, v, "pale", "ink", 14)
D.bars(5.5, 1.85, 7.2, 2.75, "초당 커밋 수 (연결 수별)", ["동기\n1개", "동기\n20개", "동기\n60개", "동기\n120개", "local\n60개"], [62, 482, 1628, 3153, 2394], ["teal", "teal", "teal", "teal", "gold"], "0", 3400)
table(4.72, [1.8, 1.08, 1.08, 1.08, 1.08, 1.08], [["평균 지연", "1", "20", "60", "120", "local"], ["ms", "16.1", "41.5", "36.8", "38.1", "25.1"]], .42, x=5.5)
note(.6, 5.72, 12.1, 1.22, "읽는 법", "연결 60개에서 복제 몫은 약 12 ms 다. WAL 동기화는 연결 수가 늘어도 초당 62~80회라 묶음 커밋이 TPS 를 올린다. commit_delay 8 ms 는 연결 120개에서 5,068 TPS 였지만 쓰지 않았고, 이유를 적은 기록이 없다.")

D.slide("primary 를 죽이면 무엇이 남나", "장애는 약 1초에 알아챘지만 승격까지 약 25초가 걸렸다. 그 안의 내역은 모른다.",
        "sre/reports/e3-cnpg-kill-0.2.13/ (prod, 주문 0.2.13, 부하 없음), docs/guide/expert/dba.md §2.2·4.1", "막대는 1회차의 시각이며 40초를 전체 폭으로 그렸다. 주문 중단 33.1초는 첫 실패(0.85초)부터 첫 응답(33.91초)까지다. 8.65초는 요청을 보낸 뒤의 대기다.")
text(.6, 1.82, 12.1, .3, "1회차 시간표 (0~40초, 실제 비율)", 14, "ink", bold=True)
u = 12.1 / 40
for a0, b0, t, f, c in ((0, 1.35, "", "coral", "white"), (1.35, 26.29, "Failing over · 무엇을 기다렸는지 확인하지 못함", "rose", "coral"), (26.29, 38.54, "새 primary · 옛 노드 복귀 중", "mint", "ink"), (38.54, 40, "", "teal", "white")):
    box(.6 + a0 * u, 2.15, (b0 - a0) * u, .5, t, f, c, 14, True, shape="rect")
text(.6 + 1.35 * u, 2.68, 1.8, .3, "1.35초 감지", 14, "gray")
text(.6 + 26.29 * u - 1.8, 2.68, 1.8, .3, "26.29초 승격", 14, "gray", "r")
text(.6 + 38.54 * u - 1.8, 2.68, 1.8, .3, "38.54초 3/3 정상", 14, "gray", "r")
text(.6, 3.09, 25.26 * u - .15, .3, "첫 성공 주문은 승격 직전에 보냈고 응답에 8.65초가 걸렸다 (원인 미조사)", 14, "ink", "r", True)
box(.6 + 25.26 * u, 3.05, 8.65 * u, .38, "25.26 → 33.91초", "gold", "ink", 14, True, shape="rect")
table(3.6, [1.3, 2.5, 2.3, 2.3, 3.7], [["회차", "주문 중단 (응답까지)", "3/3 정상", "목표 30초", "201 응답 / DB 의 PAID"], ["1", "33.1초", "38.5초", "초과", "46 / 46"], ["2", "27.7초", "36.9초", "이내", "48 / 48"], ["3", "27.0초", "36.4초", "이내", "49 / 49"]], .4, colors={(1, 3): "coral", (2, 3): "teal", (3, 3): "teal"})
note(.6, 5.38, 3.84, 1.52, "잃지 않는 것", "동기 커밋한 주문. 종료 전에 커밋돼 실제로 시험된 것은 143건 중 49건이다.")
note(4.73, 5.38, 3.84, 1.52, "잃을 수 있는 것", "비동기로 커밋한 멱등키 선점과 발송 표시. 둘 다 다시 만들어진다.", "sand", "ink")
note(8.86, 5.38, 3.84, 1.52, "시험하지 않은 것", "대량 쓰기 중의 종료, 노드 단절, primary 와 standby 를 함께 잃는 경우.", "rose", "coral")

D.slide("백업은 되살려 본 만큼만 믿는다", "매일 전체 백업에 WAL 을 이어 붙인다. 임시 DB 로 되살려 운영과 비교하고 지운다.",
        "infra/data-ha/overlays/prod/scheduled-backup.yaml · backup-objectstore.yaml, infra/ops/restore-drill.yml, docs/evidence/ops-automation-20261223/, TS-141", "2회차의 운영 값도 복원 값과 같았다. 두 회 사이에 시험 주문이 늘었다.")
flow(1.85, .95, [("전체 백업\n매일 02:00 UTC", "teal", "white"), ("WAL 보관\ngzip · 14일", "pale", "ink"), ("WAL 강제 전환\n보관 확인", "pale", "ink"), ("임시 DB 로\n복원", "sand", "ink"), ("집계 4개 비교\n지우기", "mint", "ink")], gap=.4)
table(3.05, [3.7, 2.8, 2.8, 2.8], [["복원 훈련 (12-23)", "운영 (1회)", "복원 (1회)", "복원 (2회)"], ["걸린 시간", "–", "114초", "125초"], ["주문 수", "699,625", "699,625", "699,626"], ["결제 완료 금액 (원)", "145,699,676,000", "145,699,676,000", "145,700,116,000"], ["분개 수", "664,424", "664,424", "664,425"], ["확정 좌석", "665,253", "665,253", "665,255"]], .39)
note(.6, 5.53, 4.6, 1.4, "이 시간에 없는 것", "standby 추가와 앱 전환. DB 크기 기록이 없어 커졌을 때의 시간도 말할 수 없다.", "sand", "ink")
note(5.5, 5.53, 7.2, 1.4, "3대를 모두 잃으면", "마지막으로 보관된 WAL 까지다. archive_timeout 설정이 없어 기본값을 따르고(값 미확인), TS-141 때 그 구간은 약 4시간 반이었다. 특정 시점 복구(PITR)는 시험하지 않았다.", "rose", "coral")

# ───────────────────────── 5 Redis·Kafka
D.section("5 캐시·큐")
D.slide("Redis 에는 무엇이 어떤 이름으로 있나", "좌석 수는 빠른 앞단 계수기다. 최종 숫자는 PostgreSQL 이 갖는다.",
        "inventory-lock-service lua/*.lua · InventoryRedis.java, queue-service lua/enter.lua · admit.lua, catalog-search CacheAside, docs/open-issues.md 20번", "resv 해시의 수명은 예약 300초 + 여유 60초다. queue:{e}:users 를 지우는 코드는 queue-service 의 Java 와 Lua 에서 찾지 못했다. 확정 해시는 PG 저장이 끝나기 전에는 24시간 남는다.")
icon("redis", 12.15, 1.2, .5)
table(1.85, [3.3, 1.5, 4.0, 3.3], [
    ["키", "종류", "내용", "사라지는 때"],
    ["stock:{공연}:{좌석}", "문자열", "남은 좌석 수", "만료 없음"],
    ["resv:{예약}", "HASH", "상태 · 수량 · 만료 시각", "예약 6분, 확정 뒤 10분"],
    ["resv:expiry", "ZSET", "살아 있는 예약. 점수 = 만료 시각", "확정·취소·정리 때"],
    ["queue:{공연}", "ZSET", "대기 순번. 점수 = Redis 시각", "입장할 때"],
    ["queue:{공연}:users", "HASH", "사용자 → 대기표", "지우는 코드를 못 찾음"],
    ["queue:{공연}:admitted", "SET", "입장한 대기표", "만료 시간 있음"],
    ["catalog:event:{공연}", "문자열", "조회 캐시", "60초 (±10%)"]], .44, colors={(5, 3): "coral"})
code(.6, 5.5, 6.6, 1.42, "예약의 원자성 (reserve.lua 발췌)", "if tonumber(cur) < qty then return {0, 0} end\nredis.call('DECRBY', KEYS[1], qty)\nredis.call('ZADD', KEYS[3], string.format('%d', expiresAt), member)")
note(7.5, 5.5, 5.2, 1.42, "멤버가 스스로를 설명한다", "멤버는 '예약|재고 키|수량' 이다. 해시가 사라져도 좌석을 돌려놓을 수 있다.")

D.slide("Redis 가 잃을 수 있는 양", "복제는 비동기다. 잃는 시간을 줄이되, 잃어도 초과판매가 없게 만들었다.",
        "infra/data-ha/base/redis/scripts/init.sh · kustomization.yaml, overlays/prod/kustomization.yaml, redis-min-replicas.md, TS-101·123")
text(.6, 4.2, 4.6, .3, "max-lag 검토 권장은 5초, 오탐을 피하려 10초", 14, "gray")
code(.6, 1.85, 4.6, 2.28, "prod 의 redis.conf (값을 채운 발췌)", "appendonly yes\nappendfsync everysec\nsave \"\"\nmaxmemory 400mb\nmaxmemory-policy noeviction\nmin-replicas-to-write 1\nmin-replicas-max-lag 10", 14)
table(1.85, [2.3, 5.0], [["설정", "뜻과 대가"], ["everysec", "프로세스가 죽으면 약 1초의 기록을 잃을 수 있다"], ["noeviction", "가득 차면 지우지 않고 쓰기를 거절한다"], ["to-write 1", "사본이 없으면 쓰기를 거절한다"], ["max-lag 10", "고립된 옛 주인의 쓰기를 약 10초로 묶는다"]], .53, x=5.4)
text(.6, 4.62, 12.1, .3, "틀어졌을 때 되돌리는 식", 14, "teal", bold=True)
for i, (t, f, c) in enumerate([("총 좌석\nPostgreSQL", "teal", "white"), ("팔린 수\nPostgreSQL", "teal", "white"), ("살아 있는 예약\nresv:expiry", "sand", "ink"), ("Redis 남은 수", "ink", "white")]):
    box(.6 + i * 3.16, 4.97, 2.62, .7, t, f, c, 14, True)
    if i < 3:
        text(3.22 + i * 3.16, 5.1, .54, .45, "−−="[i], 22, "ink", "c", True)
note(.6, 5.8, 5.9, 1.12, "감시 작업 (30초마다)", "높으면 바로 내린다. 낮으면 같은 답이 두 번 이어질 때만 올린다.")
note(6.8, 5.8, 5.9, 1.12, "확인하지 못한 것", "올리는 길은 prod 실험 2회에서 쓰이지 않았다. 테스트 컨테이너에서만 확인했다.", "sand", "ink")

D.slide("Kafka 토픽: 나누는 수와 남기는 시간", "본 토픽은 7일, 재시도는 3일, 반송함은 30일 보관한다. 토픽은 자동으로 만들지 않는다.",
        "infra/data-ha/base/kafka/topics.yaml, overlays/prod/kustomization.yaml · patch-kafka.yaml, services/common platform-common.yml", "브로커 3대. 키는 주문 번호 같은 aggregate_id 다. 파드 최대값은 HPA 의 maxReplicas 다.")
icon("apache-kafka", 12.0, 1.12, .6)
table(1.85, [5.3, 1.7, 1.7, 1.7, 1.7], [["토픽 (prod)", "파티션", "복제본", "보관", "최소 동기화"], ["order.created · order.paid · payment.failed\ninventory.released · ledger.posted", "12", "3", "7일", "2"], ["*.retry   3개", "3", "3", "3일", "2"], ["*.dlq   5개", "3", "3", "30일", "2"]], .61)
text(.6, 4.45, 12.1, .3, "파티션 12개를 나눠 읽는 스레드 (파드 최대일 때, 파드당 3개)", 14, "ink", bold=True)
for i, (g, n, t) in enumerate([("정산 장부", 9, "파드 3"), ("알림 · 감사", 12, "파드 4"), ("재고 보상", 24, "파드 8")]):
    y = 4.82 + i * .39
    text(.6, y + .05, 2.6, .3, f"{g} · {t}", 14)
    box(3.2, y, min(n, 12) * .36, .34, f"{min(n, 12)}", "teal", "white", 14, True, shape="rect")
    if n > 12:
        box(3.2 + 12 * .36, y, (n - 12) * .36, .34, "12개는 할 일이 없다 (계산)", "rose", "coral", 14, True, shape="rect")
note(.6, 6.08, 5.9, .86, "보내는 쪽", "acks=all, 멱등 프로듀서. 2대가 저장해야 성공이다.")
note(6.8, 6.08, 5.9, .86, "7일이 지나면", "받지 못한 이벤트는 사라지고 대사도 모른다(한계 1).", "rose", "coral")

# ───────────────────────── 6 사고
D.section("6 사고")
story("사고 1. 600석에 814장이 팔렸다", "Redis 주인이 바뀌면서 차감 기록이 사라졌다. DB 에는 총 좌석이라는 기준이 없었다.",
      "docs/troubleshooting/README.md TS-062·101, sre/reports/e4-redis-kill*/", ["Redis 를 45초 멈추자\n좌석 600개에\nPAID 814건.\n초과판매 214", "Redis 숫자만 지키면\n된다고 보고\nPG 에 총 좌석 상한을\n두지 않았다", "0.2.2 재실험에서\n카운터가 +346, +347.\n교체 뒤에도 옛 주인에\n계속 쓰고 있었다", "PG 가 sold <= capacity\n로 최종 거절.\n주인이 바뀌면\n옛 연결을 끊는다"],
      "첫 수정(상한)은 0.2.0, 연결을 끊는 SentinelSwitchGuard 는 0.2.4, 이중 계산 수정은 0.2.5 다. 카운터 잔차의 원인은 0.2.2 실험에서 밝혔다. 그래프에 없는 0.2.0 은 599, 0.2.2 는 600 · 600 이다.", "틀린 전제")
D.bars(.6, 4.45, 6.4, 2.45, "결제 완료 수 (좌석 600개, 일부 버전)", ["수정 전\n0.1.x", "0.2.4\n1회", "0.2.4\n2회", "0.2.5\n1회", "0.2.5\n2회"], [814, 589, 600, 600, 600], ["coral", "gold", "teal", "teal", "teal"], "0", 850)
note(7.3, 4.5, 5.4, 2.4, "고친 뒤에 나온 두 번째 결함", "0.2.4 의 1회차는 11석이 덜 팔렸다. 감시 작업이 이미 확정된 예약을 한 번 더 뺐다. 코드와 재현 테스트로 확인해 0.2.5 에서 고쳤다.\n그 시점의 정확한 값과, 환불된 12건이 어떻게 유실됐는지는 가르지 못했다. 0.2.5 는 2회 모두 600석이 팔렸다.", "sand", "ink")

story("사고 2. Redis 가 가득 차 주문이 무너졌다", "확정한 예약을 24시간 들고 있었다. 약 47만 건에서 상한 400 MB 에 닿았다.",
      "docs/troubleshooting/README.md TS-139, sre/reports/02-write-host-cpu/fixed-before-2-redis-full/", ["초당 270~345건이\n갑자기 0 에 가까워짐.\n환불 4,808건", "로그에는 디코딩\n오류만 보였다.\nDB 와 Redis\n프로세스는 정상", "errorstat_OOM.\n쓰기 거절 85,055회.\n확정 1건이 약 0.8 KB", "보관을 24시간에서\n10분으로.\n메모리 80% 경보"],
      "수정은 재고 0.2.12, 보완은 0.2.13 과 0.2.14 다. 500 TPS 일 때 약 15분이면 찬다는 것은 추정이다.", "헷갈린 단서")
D.bars(.6, 4.45, 5.0, 2.45, "Redis 사용량 (MB, 상한 400)", ["가득 찬 때", "10분 보관\n5회 연속 시험 뒤"], [397, 29.7], ["coral", "teal"], "0.0", 420)
note(5.9, 4.5, 6.8, 1.15, "보관을 줄이자 생긴 구멍", "10분 뒤의 재시도가 좌석을 또 뺄 수 있었다. 예약 전에 PG 를 먼저 본다.", "sand", "ink")
note(5.9, 5.75, 6.8, 1.15, "한 번 더", "PG 저장이 실패하면 Redis 가 유일한 증거다. 저장이 끝난 뒤에만 10분으로 줄인다.", "sand", "ink")

story("사고 3. 커밋이 느리다고 잘못 짚었다", "대기 이벤트가 보인다고 그것이 한계는 아니다. 부품만 따로 재서 정정했지만 답이 다 나온 것은 아니다.",
      "docs/troubleshooting/README.md TS-125·135·140, docs/guide/expert/performance.md §4.3·4.4", ["12-05: 87.2 TPS.\nSyncRep 대기 최대 46,\nWALWrite 최대 71.\n12-23 기준 실행은\n138.9 TPS", "PG 커밋이 병목이다.\n대기 이벤트만 보고\n내린 TS-125 의\n첫 결론", "같은 PG 를 따로 재니\n초당 3,153 커밋.\n주문에 필요한\n커밋 수보다 많다", "가설을 정정했다.\n12-23 에 주문을 막던\n것은 게이트웨이\n차단기(TS-135).\n기준을 10초로"],
      "138.9 → 192.7 / 238.8 은 차단기와 다른 수정을 합친 값이다. 목표 500 TPS 는 미달이고 현재 배포본은 178.1 / 200.4 다.")
for i, (t, v, f, c) in enumerate([("12-23 수정 전", 138.9, "coral", "white"), ("차단기 등 수정 1회", 192.7, "teal", "white"), ("차단기 등 수정 2회", 238.8, "teal", "white"), ("목표", 500, "gray", "white")]):
    y = 4.34 + i * .38
    text(.6, y + .02, 3.6, .3, t, 14)
    box(4.2, y, 8.5 * v / 500, .36, f"{v:g} TPS", f, c, 14, True, shape="rect")
note(.6, 5.88, 12.1, 1.07, "배운 것: 대기 이벤트는 어디서 기다리는지만 말한다", "pgbench 는 부하 없이 한 줄을 넣은 값이다. 앱 부하 중 커밋당 대기는 약 150 ms(계산)로 pgbench 38 ms 의 약 4배라, DB 가 완전히 무관하다고도 할 수 없다.")

D.slide("사고 4·5. '정상' 표시를 믿지 않게 된 일", "오퍼레이터의 초록불과 디스크 사용률은 둘 다 문제를 숨겼다.",
        "docs/troubleshooting/README.md TS-047·141, infra/data-ha/scripts/verify.sh, observability/rules/incident-gap-alerts.yaml", "TS-141 의 지속 시간과 용량은 문서의 서술이며 원본 로그는 저장소에서 찾지 못했다.")
for X, t in ((.6, "4. 3/3 정상인데 복제가 끊겨 있었다"), (6.8, "5. 디스크 45% 인데 백업이 멈췄다")):
    text(X, 1.85, 5.9, .34, t, 16, "coral", bold=True)
L4 = [("증상", "약 13분간 pg-main-3 이 복제하지 못함", "rose"), ("보인 것", "오퍼레이터: healthy, ready 3/3", "sand"), ("증거", "승격 지점 0/27000000 을 지난 옛 타임라인의\nWAL 을 이미 받았다. 그 구간에 COMMIT 은 0건", "pale"), ("고침", "PVC 를 지우고 다시 복제.\n점검은 pg_stat_replication 의 행 수로 한다", "mint")]
L5 = [("증상", "약 4시간 반 WAL 보관 실패, 알림 없음", "rose"), ("보인 것", "디스크 사용률 45%", "sand"), ("증거", "저장소 로그 no free volumes left.\n부하 시험의 WAL 이 볼륨 30개를 다 썼다", "pale"), ("고침", "볼륨 30 → 56개. 미보관 WAL 5개 초과가\n10분이면 경보", "mint")]
for X, L in ((.6, L4), (6.8, L5)):
    y = 2.3
    for k, b, f in L:
        h = .85 if "\n" in b else .6
        box(X, y, 1.2, h, k, "ink", "white", 14, True); box(X + 1.28, y, 4.62, h, b, f, "ink", 14, align="l", pad=.15)
        y += h + .1
note(.6, 5.75, 12.1, 1.15, "남은 위험", "백업 볼륨 상한 28 GB 는 선언한 PVC 20Gi 보다 크고, local-path 는 PVC 크기를 강제하지 않는다. 부하를 오래 주면 다시 찰 수 있다. 새 경보가 실제 장애로 울린 적은 아직 없다.", "sand", "ink")

# ───────────────────────── 7 점검
D.section("7 점검")
D.slide("시험이 끝나면 DB 에 직접 묻는다", "부하 도구의 성공 수를 믿지 않고, 저장소끼리 맞춰 본다. 읽기만 한다.",
        "sre/scripts/verify-invariants.sh")
code(.6, 1.85, 6.2, 2.85, "점검 SQL (변수 자리만 정리)", "-- I5c 결제 행이 2개 이상인 주문\nselect count(*) from (select order_id from payments\n  group by order_id having count(*) > 1) x\n\n-- I4f·I4h 버킷 합계와 한도를 넘은 버킷\nselect count(*), coalesce(sum(capacity),0),\n  coalesce(sum(sold),0),\n  count(*) filter (where sold > capacity)\nfrom inventory_bucket where event_id = … and sku = …")
text(7.1, 1.85, 5.6, .3, "PAID 주문을 기준으로 맞춘다", 14, "teal", bold=True)
c0 = box(8.7, 2.95, 2.4, .8, "orders\nPAID", "ink", "white", 14, True)
for i, (x, y, t) in enumerate([(7.1, 2.21, "재고 sold"), (11.1, 2.21, "결제 성공"), (7.1, 4.05, "장부 차·대변"), (11.1, 4.05, "감사 로그")]):
    b = box(x, y, 1.6, .6, t, "mint", "ink", 14, True)
    arrow(8.7 if x < 9 else 11.1, 3.15 if y < 3 else 3.55, x + .8, y + .6 if y < 3 else y, "teal")
table(4.9, [1.5, 6.2, 4.4], [["번호", "묻는 것", "실패의 뜻"], ["I1 · I4", "PAID 수량 = 팔린 수 = 확정 예약, 버킷 합 = 총 좌석", "초과판매, 묶인 좌석"], ["I3", "Redis 남은 수 + PAID + 살아 있는 예약 = 처음 재고", "Redis 가 기록을 잃음"], ["I5 · I6", "결제 성공 = PAID = 분개 수, 차변 = 대변 = 금액", "중복 결제, 장부 누락"], ["I7 · I8", "미발송 0, 컨슈머 밀림 0 (최대 180초 기다림)", "이벤트가 멈춤"]], .4)

D.slide("커지기만 하는 표", "지우는 작업은 완료된 멱등키 하나뿐이다. DB 크기를 잰 기록이 없어 언제 문제가 될지 모른다.",
        "services/*/src/main (DELETE 문 검색), IdempotencyStore.java:90-94, docs/open-issues.md 14번, docs/guide/expert/transactions.md §3.2", "결제 약 74만 건에서 20 ms 는 부하가 없고 캐시에 있을 때의 값이다.")
table(1.85, [3.6, 3.7, 4.8], [
    ["표", "지금의 정리", "할 일"],
    ["idempotency_keys 완료", "24시간 뒤, 매시 17분에 삭제", "–"],
    ["idempotency_keys 진행 중", "없음", "결제 없이 멈춘 키 삭제"],
    ["outbox (3개 DB)", "없음", "7일 넘게 남기고 묶음 삭제 (재발송 근거)"],
    ["processed_events (2개 DB)", "없음", "30일 넘게 남기고 삭제"],
    ["ledger_posting", "월별 파티션, 떼는 절차 없음", "보관 기간과 분리 절차"],
    ["journal_entry", "파티션 아님", "법정 보관 기간부터 확인"],
    ["audit_log", "없음", "보관 기간 결정"],
    ["payments", "없음", "아래 전체 읽기와 함께 판단"]], .42, colors={(1, 1): "teal"})
note(.6, 5.8, 5.9, 1.12, "payments 는 2분마다 전체를 읽는다", "열린 결제를 찾는 작업에 인덱스가 없다. 약 74만 건에서 1회 약 20 ms 였다.", "sand", "ink")
note(6.8, 5.8, 5.9, 1.12, "processed_events 를 먼저 지우면", "반송함을 다시 넣으면 같은 이벤트가 또 반영될 수 있다. 반송함 보관 30일이 하한이다(추론).", "rose", "coral")

D.slide("한계와 고칠 순서", "위에서부터 고친다. 추정과 확인하지 못한 것은 그대로 적었다.",
        "docs/guide/expert/dba.md §6, docs/known-limitations.md, docs/open-issues.md 14·20번")
table(1.85, [.6, 4.5, 7.0], [
    ["", "문제", "제안"],
    ["1", "outbox · processed_events 가 끝없이 커진다", "보관 기간을 정하고 작은 묶음으로 삭제"],
    ["2", "DB 와 JDBC 의 시간 제한 설정을 못 찾았다", "statement · lock · idle · socket 제한을 넣고 노드 단절로 시험"],
    ["3", "백업이 같은 맥에 있고 볼륨이 다시 찰 수 있다", "14일 분량 계산, 다른 장비로 복사"],
    ["4", "이미 있는 분개에 줄을 더할 수 있다", "줄 쪽에도 지연 트리거, 날짜를 묶는 외래 키"],
    ["5", "대사가 유실된 이벤트를 찾지 못한다", "주문 DB 의 일별 합계와 장부를 대조"],
    ["6", "V3 의 옛 표 · 뷰 · 트리거가 남아 있다", "옛 파드가 없음을 확인하고 새 버전으로 제거"],
    ["7", "승격까지 25초의 내역을 모른다", "오퍼레이터와 PG 로그를 남기고 다시 측정"],
    ["8", "queue:{공연}:users 가 지워지지 않는다", "공연이 끝나면 만료. noeviction 이라 쌓이면 위험"]], .47)
box(.6, 6.28, 12.1, .55, "확인하지 못한 것: vacuum 과 bloat, 하루 WAL 양, 최대 파드에서의 페일오버", "sand", "ink", 14, True)

D.slide("어디를 열어 보면 되나", "이 순서로 읽으면 표에서 사고 기록까지 이어진다.", "각 파일")
table(1.85, [2.9, 9.2], [
    ["알고 싶은 것", "파일"],
    ["표와 제약", "services/<서비스>/src/main/resources/db/migration/V*.sql"],
    ["좌석 잠금", "services/inventory-lock-service/…/inventory/StockBuckets.java"],
    ["멱등키 · 발송", "…/order/IdempotencyStore.java   ·   services/common/…/outbox/OutboxRelay.java"],
    ["Redis 스크립트", "services/inventory-lock-service/src/main/resources/lua/   ·   services/queue-service/…/lua/"],
    ["PG 설정", "infra/data-ha/base/cnpg/cluster.yaml   ·   overlays/prod/patch-cnpg.yaml"],
    ["Redis · Kafka 설정", "infra/data-ha/base/redis/scripts/init.sh   ·   base/kafka/topics.yaml"],
    ["점검과 복원", "sre/scripts/verify-invariants.sh   ·   infra/ops/restore-drill.yml"],
    ["다시 복제하기", "infra/ops/rebuild-replica.sh   ·   docs/guide/04-operator.md"],
    ["더 깊은 설명", "docs/guide/expert/dba.md   ·   docs/guide/expert/transactions.md"]], .46)
text(.6, 6.6, 12.1, .3, "앱 코드의 흐름은 '백엔드 심화', 클러스터와 배포는 '인프라 심화' 덱에서 이어진다.", 14, "gray")

D.save(OUT, sys.argv[1] if len(sys.argv) > 1 else None)
print(f"{OUT.name}: 슬라이드 {D.n}장, 문제 {len(PROBLEMS)}건")
for p in PROBLEMS:
    print("  -", p)
sys.exit(1 if PROBLEMS else 0)
