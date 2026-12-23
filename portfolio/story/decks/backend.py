#!/usr/bin/env python3
"""백엔드 개발자용 덱. Spring 으로 일하는 사람이 주문 한 건을 클래스 이름으로 따라간다.

    python3 portfolio/story/decks/backend.py [미리보기 PNG 폴더]

공용 장은 slides_lib.py 에 있고, 여기서는 순서와 아래 두 상자의 글만 독자에 맞게 바꾼다.
이 덱에만 있는 장의 클래스·설정·숫자는 각 장의 출처에 적은 파일에서 옮겼다.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import slides_lib as L  # noqa: E402
from deckkit import PROBLEMS, Deck  # noqa: E402
from deckfig.shapes import line  # noqa: E402

OUT = Path(__file__).resolve().parent / "DEVOPS_backend.pptx"
D = Deck("백엔드 개발자용: 주문 한 건을 코드로 따라가기")
# 비유를 개발자의 말로 바꾼다. 문장째 바꾸는 것이 먼저이고, 낱말은 그 뒤다. 이 덱에서 L.show 로 넘기는 글에도 적용된다.
L.use(D, [
    ("노란 편지는 정산 팀이 읽은 것이다. 한 팀은 칸(파티션)을 나눠 맡는다. 칸 수가 한 팀이 동시에 일할 수 있는 최대 인원이다",
     "노란 상자는 정산 그룹이 읽은 곳이다. 한 그룹은 파티션을 나눠 맡으므로,\n파티션 수가 동시에 일하는 컨슈머 수의 상한이다"),
    ("칸 1 의 5번까지 읽음", "파티션 1은 5번, 2는 4번, 3은 3번까지"), ("칸 1 의 3번까지 읽음", "파티션 1은 3번까지 (나머지는 생략)"),
    ("주문이 결제됐다는 편지함", "결제된 주문"), ("사본 3개 중", "복제본 3개 중"), ("반송함 DLQ", ".dlq 토픽"), ("버린다", "건너뛴다"),
    ("확인 답장을 못 받으면 다시 보낸다.\n그래서 같은 편지가 두 번 갈 수 있다", "Kafka 의 확인(ack)을 못 받으면 다시 보낸다.\n그래서 같은 이벤트가 두 번 갈 수 있다"),
    ("로는 모자라 두 번 죽었다", "로는 모자라\n파드 2개가 죽었다"),
    ("편지", "이벤트"), ("칸", "파티션"), ("팀", "그룹")])
box, text, link, arrow, table, flow, icon = D.box, D.text, D.link, D.arrow, D.table, D.flow, D.icon
ORDER = "services/order-payment-service"


def two(here_t, here, trap_t, trap, y=5.5):
    """아래쪽 두 상자. 공용 장의 base() 와 자리와 크기가 같다."""
    for x, t, b, f, c in ((.6, here_t, here, "mint", "teal"), (6.8, trap_t, trap, "sand", "ink")):
        box(x, y, 5.9, 1.4, "", f)
        text(x + .2, y + .1, 5.5, .3, t, 14, c, bold=True)
        text(x + .2, y + .44, 5.5, .9, b, 14)


# ───────────────────────── 시작
D.section("시작")
D.slide("주문 한 건을 코드로 따라가기", dark=True, notes="Spring 으로 서비스를 만들어 본 사람을 위한 덱이다. 쿠버네티스 기초는 다루지 않는다.")
text(.8, 3.15, 11.6, .5, "백엔드 개발자용 · Java 21 · Spring Boot 4.0.10", 24, "gold")
text(.8, 3.95, 11.6, 1.2, "좌석은 Redis, 돈은 결제사, 장부는 Kafka 건너편에 있다. @Transactional 하나로 묶을 수 없다.\n그래도 표가 더 팔리거나 돈만 나가지 않게 하는 방법을 실제 클래스 이름으로 설명한다.", 18)
box(.8, 5.45, 5.4, .95, "", "white")
for i, n in enumerate(["spring-boot", "postgresql", "redis", "apache-kafka", "opentelemetry", "kubernetes"]):
    icon(n, 1.05 + i * .84, 5.68, .5)
text(.8, 6.65, 11.6, .3, "기준: 주문 0.2.15 · 재고 0.2.14 · 게이트웨이 0.2.13. 결제사는 모의 부품(MockPaymentGateway)이다", 12, "pale")

D.slide("주문 한 건이 지나가는 클래스", "손님은 6번까지 기다린다. 7번부터는 응답을 받은 뒤에 일어난다.",
        "services/ 의 edge-gateway, order-payment-service, inventory-lock-service, common, settlement-ledger-service",
        "OrderService.execute 가 순서를 지휘한다. 3~5번은 네트워크 너머의 일이라 주문 DB 의 트랜잭션에 들어가지 않는다. 결제 시작 기록은 4번 직전에 따로 저장한다.")
steps = [("1  입장 토큰 검사", "AdmissionTokenFilter", "edge-gateway", "pale"), ("2  멱등키 점유", "IdempotencyStore.claim", "주문 DB", "mint"),
         ("3  좌석 예약", "reserve()", "ReservationService · Redis", "sand"), ("4  결제", "PaymentGateway.charge", "결제사 (모의)", "rose"),
         ("5  좌석 확정", "confirm()", "ReservationService · DB", "sand"), ("6  한 번에 저장", "OrderService.finish", "주문 DB", "mint"),
         ("7  이벤트 발송", "OutboxRelay.poll", "주문 DB → Kafka", "mint"), ("8  장부 기록", "LedgerPostingService", "Kafka → 정산 DB", "pale")]
prev = None
for i, (a, b, c, f) in enumerate(steps):
    x, y = .6 + (i % 4) * 3.1, 1.95 + (i // 4) * 1.95
    s = box(x, y, 2.8, 1.45, "", f)
    text(x + .12, y + .13, 2.56, .32, a, 16, "ink", bold=True)
    text(x + .12, y + .56, 2.56, .3, b, 14, "teal", bold=True)
    text(x + .12, y + .96, 2.56, .3, c, 14, "gray")
    if prev and i != 4:
        link(prev, 3, s, 1)
    prev = s
arrow(11.3, 3.4, 11.3, 3.65)
D.box(1.99, 3.64, 9.32, .02, "", "gray", shape="rect")
arrow(2.0, 3.65, 2.0, 3.9)
box(.6, 5.65, 5.9, .5, "손님이 기다리는 구간: 1 ~ 6", "ink", "white", 14, True)
box(6.8, 5.65, 5.9, .5, "응답한 뒤: 7 ~ 8", "teal", "white", 14, True)
text(.6, 6.35, 12.1, .6, "초록은 주문 DB, 노랑은 재고 서비스, 분홍은 바깥 회사, 회색은 다른 서비스다. 2~6번을 부르는 곳은 모두 OrderService 하나다.\n실패하면 payment.failed 이벤트가 7번 길로 나가고 PaymentFailedConsumer 가 좌석을 돌려놓는다.", 14, "gray")

# ───────────────────────── 트랜잭션
D.section("트랜잭션")
L.show("saga",
       here="주문 서비스는 @Transactional 대신 TransactionTemplate 으로 finish() 의 저장만 묶는다. 외부 호출을 기다리는 동안 DB 연결을 쥐지 않는다.",
       trap="바깥 호출까지 @Transactional 로 감싸도 결제는 취소되지 않는다. 기다리는 동안 DB 연결만 묶인다.")

D.slide("서버가 여기서 죽으면 무엇이 남나?", "커밋이 끝난 것만 남는다. 그래서 되돌릴 수 없는 일보다 기록을 먼저 커밋한다.",
        "docs/guide/expert/transactions.md §2, OrderService.execute·finish·abandon",
        "시간 순서로 위에서 아래로 읽는다. INITIATED 는 결제를 시작했다는 기록이다. 청구 직전에 죽었는지 직후에 죽었는지는 DB 로 구분할 수 없어서 둘 다 환불 처리한다. 다시 오지 않는 손님의 주문은 완료하지 않고 환불한다. 오류를 보고 다른 키로 이미 다시 샀을 수 있기 때문이다. 60초는 stale-after, 409 는 최대 5초를 기다린 뒤의 REQUEST_IN_PROGRESS 다.")
table(1.9, [2.7, 3.0, 3.4, 3.0], [
    ["죽은 시점", "DB 에 남은 것", "같은 키로 다시 오면", "다시 오지 않으면"],
    ["멱등키 점유 뒤", "키 IN_PROGRESS", "처음부터 다시 실행", "키만 남는다"],
    ["좌석 예약 뒤", "위 + Redis 예약", "같은 예약을 다시 쓴다", "300초 뒤 좌석 회수"],
    ["결제 뒤, 확정 전", "결제 INITIATED", "완료, 매진이면 환불", "15분 뒤 자동 환불"],
    ["확정 뒤, 저장 전", "위 + 좌석 판매됨", "완료 (PAID)", "환불하고 좌석 반환"],
    ["저장 뒤, 응답 전", "모두 저장됨", "저장한 응답을 준다", "문제없다"]], .52,
      colors={(3, 3): "coral", (4, 3): "coral"})
text(.6, 5.1, 12.1, .3, "마지막 줄을 뺀 모든 줄: 죽은 뒤 60초까지는 같은 키로 와도 409 를 받고, 그 뒤의 요청이 넘겨받는다", 14, "gray", bold=True)
two("코드에서 보면", "execute() 는 payments 에 INITIATED 를 넣은 다음에 charge() 를 부른다. 이 기록이 없으면 죽은 뒤에 확인할 주문조차 찾지 못한다.",
    "두 번 청구되지 않나?", "완료하려면 charge() 를 다시 부른다. 결제사가 같은 주문 번호를 한 번만 청구한다는 전제이고, 모의 결제기로만 확인했다.")

D.slide("환불하다가 또 죽으면?", "환불하겠다는 결정을 먼저 저장한다. 상태는 정해진 방향으로만 바뀐다.",
        "OrderService.beginRefund, AbandonedOrderRecovery, V2__payment_refunding.sql, sre/reports/e7-refund-drill/README.md",
        "UPDATE ... WHERE status = 이전상태 의 결과가 1 인 실행만 다음으로 간다. 옛 버전 파드가 환불 중인 결제를 성공으로 덮어쓰는 것은 DB 트리거가 막는다. 결제사가 모의 부품이라 실제 취소는 확인하지 못했다.")
i0 = box(.6, 2.75, 2.6, 1.1, "INITIATED\n결제 시작", "pale", "ink", 16, True)
ok = box(4.6, 1.95, 2.8, .85, "SUCCEEDED", "teal", "white", 16, True)
no = box(4.6, 2.98, 2.8, .65, "FAILED · 카드 거절", "pale", "ink", 14, True)
rf = box(4.6, 3.85, 2.8, .95, "REFUNDING\n환불하기로 결정", "sand", "ink", 14, True)
rd = box(9.7, 3.85, 3.0, .95, "REFUNDED\n+ payment.failed", "teal", "white", 14, True)
link(i0, 3, ok, 1, "teal"); link(i0, 3, no, 1); link(i0, 3, rf, 1, "coral")
link(rf, 3, rd, 1, "coral", "결제사 취소", lw=2.0, pt=14)
box(8.2, 1.95, 4.5, 1.4, "바꾸는 방법 (비교 갱신)\nUPDATE … WHERE status = 이전 상태\n1행이 바뀐 실행만 다음으로 간다", "ink", "white", 14, True)
text(4.6, 4.92, 8.1, .4, "여기서 죽어도 다음 실행이 REFUNDING 을 보고 이어서 끝낸다", 14, "coral", bold=True)
two("AbandonedOrderRecovery", "2분마다 15분 넘게 열린 결제를 찾는다. 모든 파드가 돌지만 멱등키를 점유한 파드만 처리한다. 버려진 주문 5건이 모두 환불됐다.",
    "고치기 전에는", "결제 중에 서버를 죽이자 끊긴 24건 중 14건이 환불되지 않았다(TS-146). 재시도하면 된다는 말은 매진 뒤에는 틀렸다.")

L.show("idempotency",
       here="IdempotencyStore.claim() 의 INSERT … ON CONFLICT DO NOTHING 이 심판이다. 진 쪽은 50ms 마다 확인하고, 5초가 지나면 409 를 받는다.",
       trap="처리 시간이 60초를 넘으면 다음 요청이 넘겨받아 두 실행이 겹칠 수 있다. 주문·예약 ID 를 키에서 계산해 만들어 하나만 저장된다.")

D.slide("클라이언트는 응답 코드를 어떻게 읽나?", "재시도할 때는 같은 키를 쓴다. 새 키로 보내면 새 주문이 된다.",
        "OrderController, OrderService.place·execute, InventoryClient, edge-gateway (FallbackController, AdmissionTokenFilter, application.yml)",
        "409 는 두 가지다. 본문의 code 로 구분한다. 예약이 만료된 뒤 60초 동안 같은 키로 다시 오면 좌석이 남아 있어도 SOLD_OUT 이다. InventoryClient 가 예약의 409 를 모두 매진으로 읽기 때문이다. 429 는 게이트웨이의 주문 경로 제한(기본 초당 20, 순간 40)이나 Nginx 의 제한이다. 저장된 응답을 다시 줄 때는 Idempotent-Replay: true 헤더가 붙는다.")
table(1.9, [1.1, 4.3, 3.5, 3.2], [
    ["HTTP", "뜻", "본문의 code", "클라이언트가 할 일"],
    ["201", "결제와 좌석이 확정됐다", "status: PAID", "끝"],
    ["402", "결제가 안 됐거나 환불했다", "PAYMENT_FAILED", "새 키로 다시 주문"],
    ["409", "매진, 또는 이 키의 예약이 만료됨", "SOLD_OUT", "좌석이 남았으면 새 키로"],
    ["409", "같은 키를 아직 처리하는 중", "REQUEST_IN_PROGRESS", "1초 뒤 같은 키로"],
    ["422", "같은 키인데 내용이 다르다", "IDEMPOTENCY_KEY_REUSED", "클라이언트 버그 수정"],
    ["429", "요청이 너무 잦다", "(없음)", "잠시 뒤 같은 키로"],
    ["503", "재고 서비스에 닿지 못했다", "INVENTORY_UNAVAILABLE", "2초 뒤 같은 키로"],
    ["503", "게이트웨이 차단기가 막았다", "UPSTREAM_UNAVAILABLE", "5초 뒤 같은 키로"]], .385,
      colors={(r, 3): "teal" for r in (4, 6, 7, 8)})
two("코드에서 보면", "기다릴 시간은 Retry-After 헤더로도 준다. 저장된 응답을 다시 줄 때는 Idempotent-Replay: true 가 붙는다.",
    "헷갈리기 쉬운 점", "400 은 Idempotency-Key 가 빠졌거나 본문이 잘못된 것, 403 은 입장 토큰 문제다. 금액이 다르면 422 PRICE_MISMATCH 다.")

# ───────────────────────── 재고
D.section("재고")
L.show("lua",
       here="reserve.lua 가 GET, DECRBY, 예약 저장, 만료 등록을 한 번에 한다. 예약은 300초 뒤 만료되고, ExpirySweeper 가 1초마다 좌석을 되돌린다.",
       trap="Lua 는 끼어들기만 막는다. 레플리카로 복제되기 전에 마스터가 죽으면 기록을 잃는다. 그래서 확정할 때 PostgreSQL 이 다시 센다.")

D.slide("Redis 와 DB 를 함께 바꿀 때 순서는?", "Redis 를 먼저 바꾸고 DB 는 짧게 쓴다. DB 연결을 쥔 채 Redis 를 기다리지 않으려는 순서다.",
        "ReservationService.confirm, lua/confirm.lua, StockBuckets, docs/guide/expert/transactions.md §3.3",
        "예약 하나마다 Redisson 잠금 lock:resv:{id} 를 건다. 전체 잠금이 아니라서 다른 주문은 기다리지 않는다. 예전에는 트랜잭션을 연 채 Redis 를 오가서 연결이 말랐다(TS-060).")
a = box(.6, 2.35, 2.7, 1.3, "예약별 잠금\nlock:resv:{id}\nRedisson", "pale", "ink", 14, True)
b = box(3.9, 2.35, 2.7, 1.3, "confirm.lua\n확정·해제·만료 중\n하나만 이긴다", "sand", "ink", 14, True)
c = box(7.2, 2.35, 2.7, 1.3, "재고 DB 트랜잭션\n판매 기록 +\n버킷의 sold 증가", "mint", "ink", 14, True)
d = box(10.5, 2.35, 2.2, 1.3, "Redis 예약\n10분 뒤 삭제", "pale", "ink", 14, True)
link(a, 3, b, 1); link(b, 3, c, 1); link(c, 3, d, 1, "teal")
icon("redis", 5.0, 1.8, .48); icon("postgresql", 8.3, 1.8, .48)
x = box(7.2, 4.3, 5.5, .85, "자리가 없으면 409 CAPACITY_EXCEEDED\n재고 서비스가 Redis 숫자를 낮추고, 주문 서비스가 환불한다", "rose", "coral", 14, True)
arrow(8.55, 3.65, 8.55, 4.3, "coral")
text(.6, 4.35, 6.2, .8, "최종 심판은 DB 의 CHECK (sold <= capacity) 다.\nRedis 의 숫자가 틀려도 총 좌석보다 더 팔 수 없다", 14, "teal", bold=True)
two("응답을 못 받았을 때", "confirm 이 시간 초과되면 바로 환불하지 않는다. statusOrNull() 로 물어보고, 이미 확정됐으면 주문을 그대로 둔다(TS-053).",
    "남는 빈틈", "Redis 만 바뀌고 DB 저장 전에 죽는 구간이 있다. 그때 그 좌석은 다시 팔릴 수 있고, 늦게 온 재시도는 환불된다.")

L.show("rowlock",
       here="StockBuckets.allocate() 가 FOR UPDATE SKIP LOCKED 로 잠기지 않고 자리가 남은 줄을 고른다. prod 는 128줄이다(INVENTORY_BUCKETS).",
       trap="여러 줄을 잠글 때는 bucket_no 순서로 잠근다. 순서가 제각각이면 서로 기다리는 교착이 생긴다(TS-112).")

# ───────────────────────── 이벤트
D.section("이벤트")
L.show("outbox",
       here="OutboxRelay 가 0.2초마다 최대 100건을 FOR UPDATE SKIP LOCKED 로 꺼낸다. 받는 쪽은 IdempotentConsumer.firstTime() 이 거른다.",
       trap="firstTime() 은 업무 저장과 같은 트랜잭션에서 불러야 한다. 따로 부르면 '처리함'만 남고 장부가 빠질 수 있다.")
for p in ((5.05, 3.5, 5.05, 4.14), (5.05, 4.14, 1.85, 4.14)):  # 공용 장의 점선 화살표를 Kafka 까지 이어 되돌아오는 길로 만든다
    line(D.s, *p, "C8432B", 2, True)
L.show("kafka",
       lead="아니다. 읽어도 그대로 남고, 컨슈머 그룹마다 어디까지 읽었는지(오프셋)를 따로 기록한다.",
       notes="토픽은 이벤트 종류별 기록장, 파티션은 그 기록장을 나눈 줄, 컨슈머 그룹은 함께 나눠 읽는 묶음, 오프셋은 그 묶음의 책갈피다. 순서는 같은 파티션 안에서만 지켜진다. 그룹 이름은 settlement-ledger 와 notification-audit 이다.",
       here="그림은 예시다. prod 의 본 토픽은 파티션이 12개다. 메시지 키가 주문 번호라 한 주문은 늘 같은 파티션으로 간다.",
       trap="전체 순서는 없다. 발송이 한 번 실패하면 같은 파티션의 순서도 바뀔 수 있어, 소비자는 순서를 기대하지 않게 짰다.")

D.slide("메시지 처리에 실패하면 어디로 가나?", "잠깐 다시 해 보고, 안 되면 옆 토픽으로 옮긴다. 한 건 때문에 뒤의 주문이 멈추지 않는다.",
        "services/common (RetryDlqSupport, PlatformKafkaAutoConfiguration), notification-audit-worker/deployment.yaml, infra/data-ha/base/kafka/topics.yaml",
        "PlatformKafkaAutoConfiguration 이 리스너 컨테이너 팩토리 두 개를 만든다. 토픽은 Strimzi 가 미리 만들고, 클라이언트가 자동으로 만들지 못하게 막아 두었다. 보낼 토픽이 없는 경우(설정에서 빠졌거나 .dlq 에서 또 실패)에만 지표 kafka.consumer.dropped 를 올리고 건너뛴다.")
m = box(.6, 2.3, 3.2, 1.7, "order.paid\n\n0.5초 간격으로\n3번 처리해 본다", "mint", "ink", 14, True)
r = box(5.05, 2.3, 3.2, 1.7, "order.paid.retry\n\n5초 기다린 뒤\n2초 간격으로 3번", "sand", "ink", 14, True)
q = box(9.5, 2.3, 3.2, 1.7, "order.paid.dlq\n\n멈춘다.\n사람이 보고 처리한다", "rose", "coral", 14, True)
link(m, 3, r, 1, "coral", "실패", lw=1.0, pt=14); link(r, 3, q, 1, "coral", "실패", lw=1.0, pt=14)
text(.6, 4.25, 12.1, .7, ".retry 가 있는 토픽은 order.paid, payment.failed, ledger.posted 셋이다.\norder.created 와 inventory.released 는 .retry 없이 바로 .dlq 로 간다 (KAFKA_DLQ_ONLY_TOPICS)", 14, "gray", bold=True)
two("리스너를 추가한다면", "본 토픽에는 mainKafkaListenerContainerFactory, .retry 토픽에는 retryKafkaListenerContainerFactory 를 지정한다.",
    "헷갈리기 쉬운 점", ".retry 토픽은 정산과 알림이 함께 읽는다. 한쪽만 실패해도 다른 쪽이 한 번 더 받으므로 중복 제거가 꼭 필요하다.")

# ───────────────────────── 자원
D.section("자원과 보호")
L.show("pool",
       here="prod 의 풀은 15개다(DB_POOL_MAX). 여기에 최대 파드 9개를 곱한 135 가 DB 역할의 connectionLimit 이라, 하나를 바꾸면 나머지도 고친다.",
       trap="풀만 키우면 DB 의 역할 한도에 걸려 새 파드가 연결을 못 얻는다. 막힌 곳이 CPU 라면 풀을 늘려도 빨라지지 않는다.")

D.slide("Tomcat 스레드는 왜 200개가 아니라 48개인가?", "스레드 200개가 연결 15개를 다투면 3초 안에 못 얻은 요청이 실패한다. 줄은 앞에서 세운다.",
        "infra/k8s/overlays/prod/kustomization.yaml, order-payment-service/src/main/resources/application.yml, TS-135",
        "연결 대기 한도는 Hikari 의 connection-timeout 3000ms 다. 결제 뒤에 연결을 못 얻으면 주문이 환불로 끝난다. 그래서 풀의 약 3배인 48로 묶고 나머지는 Tomcat 이 줄 세운다. 막대의 폭은 개수에 비례한다.")
for i, (t, n, col, note) in enumerate([("고치기 전: 스레드 200개", 200, "coral", "185개가 연결을 기다린다"), ("고친 뒤: 스레드 48개", 48, "teal", "33개가 기다린다")]):
    y = 1.95 + i * 1.7
    W = 12.1 * n / 200
    text(.6, y, 7, .35, t, 16, col, bold=True)
    box(.6, y + .45, W, .8, "", "rose" if i == 0 else "mint", shape="rect")
    box(.6, y + .45, 12.1 * 15 / 200, .8, "연결 15", col, "white", 14, True, shape="rect", pad=.02)
    if i == 0:
        text(1.7, y + .7, 6, .35, note + ". 3초가 지나면 오류", 14, col, bold=True)
    else:
        text(1.7, y + .7, 1.7, .35, note, 14, col, bold=True)
        text(3.75, y + .7, 8.9, .35, "넘치는 요청은 Tomcat 앞에서 줄을 선다. 오류가 아니라 대기다", 14, "gray", bold=True)
two("설정한 곳", "주문과 재고의 TOMCAT_MAX_THREADS=48 이다. 기본값은 application.yml 의 200 이고 prod 오버레이가 덮어쓴다.",
    "헷갈리기 쉬운 점", "모든 스레드가 늘 연결을 쥐지는 않는다. 그림은 한꺼번에 몰린 가장 나쁜 경우다. 풀보다 조금 많게 두는 이유이기도 하다.")

L.show("breaker",
       here="게이트웨이의 GatewayConfig 는 최근 30건, 주문의 ResilienceConfig 는 최근 20건을 본다. 게이트웨이는 느린 성공까지 세다 주문을 막았다(TS-135).",
       trap="매진(SoldOutException)은 장애가 아니다. ignoreExceptions 에 넣지 않으면 매진 응답이 몰릴 때 차단기가 열린다.")
L.show("jvm",
       here="prod 의 감사·정산 서비스는 -XX:MaxRAMPercentage=50 이다. 값은 kustomization.yaml 의 JVM_BASE_OPTS 에 있다.",
       trap="JAVA_TOOL_OPTIONS 를 매니페스트에 쓰면 이미지의 값이 통째로 바뀐다. 튜닝 옵션과 에이전트를 함께 적어야 한다.")

# ───────────────────────── 배포와 추적
D.section("배포와 추적")
D.slide("배포 중에 요청을 잃지 않으려면?", "새 파드가 준비된 뒤 옛 파드를 내린다. 내릴 때는 먼저 15초를 기다린다.",
        "infra/k8s/base/order-payment-service/deployment.yaml, infra/k8s/base/edge-gateway/deployment.yaml, platform-common.yml, TS-134",
        "15초 대기와 최대 30초의 정리를 더하면 terminationGracePeriodSeconds 45초다. 막대의 폭은 시간에 비례한다. 수치는 조회 요청으로 잰 것이다.")
X0, K = .6, 12.1 / 45
text(.6, 1.95, 12, .35, "옛 파드가 종료 신호를 받은 뒤 45초", 16, "ink", bold=True)
box(X0, 2.4, 15 * K, 1.0, "preStop: 15초 대기\n계속 요청을 받는다", "mint", "ink", 14, True, shape="rect")
box(X0 + 15 * K, 2.4, 30 * K, 1.0, "server.shutdown: graceful\n받은 요청만 끝낸다 (최대 30초)", "sand", "ink", 14, True, shape="rect")
box(X0, 3.65, 10 * K, .65, "게이트웨이 연결 수명 10초", "ink", "white", 14, True, shape="rect", pad=.03)
text(X0 + 10 * K + .2, 3.8, 8.9, .35, "연결을 10초마다 새로 맺으므로, 대기 15초 안에 새 파드로 옮겨 간다", 14, "teal", bold=True)
for s in (0, 15, 45):
    text(X0 + s * K - (0 if s == 0 else .8 if s == 45 else .4), 4.5, .8, .3, f"{s}초", 14, "gray", "l" if s == 0 else "r" if s == 45 else "c", True)
two("고친 결과 (TS-134)", "prod 를 전부 재시작하는 동안 조회 1,831건 중 실패 0건이다. 고치기 전 dev 에서는 290건 중 28건이 503 이었다.",
    "헷갈리기 쉬운 점", "graceful shutdown 만으로는 부족했다. 연결을 재사용하는 게이트웨이가 닫히는 파드로 계속 보냈기 때문이다.")

D.slide("컬럼과 제약은 어떤 순서로 바꾸나?", "옛 파드와 새 파드가 같은 DB 를 쓴다. V2~V4 는 한 번의 배포에서 새 파드가 뜰 때 이어서 실행된다.",
        f"{ORDER}/src/main/resources/db/migration/V2~V4, docs/guide/expert/dba.md",
        "Flyway 가 새 파드가 뜰 때 실행한다. 여러 번에 나눠 배포한 것이 아니다. 옛 파드의 요청이 트리거에 막히면 그 트랜잭션이 취소되고, 같은 키의 재시도를 새 버전이 받으면 환불을 마친다. NOT VALID 는 새로 쓰는 행만 검사해 배타 잠금 시간을 줄인다. 재고 DB 의 V3 는 옛 테이블과 뷰를 지우는 마지막 단계가 아직 남아 있다.")
v = flow(2.0, 1.75, [("V2\n새 상태를 허용하는 제약\nNOT VALID 로 추가", "mint", "ink"), ("V3\nVALIDATE CONSTRAINT\n기존 행까지 검사", "mint", "ink"),
                     ("V4\n새 컬럼 두 개\nNULL 을 허용", "mint", "ink"), ("새 코드\n주문 0.2.15 가\n새 컬럼에 쓴다", "teal", "white")])
box(.6, 4.1, 5.9, 1.05, "lock_timeout = 3s (V2, V4)\n못 잡으면 실패한다. 뒤의 결제를 줄 세우지 않는다", "pale", "ink", 14, True)
box(6.8, 4.1, 5.9, 1.05, "DB 트리거\n옛 파드가 환불을 덮어쓰면 500, 재시도는 새 버전이 끝낸다", "pale", "ink", 14, True)
two("이 프로젝트에서는", "주문 0.2.15 를 prod 에 배포하는 동안 1초 간격으로 보낸 요청 98건에 실패가 없었다.",
    "헷갈리기 쉬운 점", "되돌리는 스크립트는 없다. 코드를 옛 버전으로 내려도 스키마는 새것이라, 옛 코드도 견뎌야 한다.")

L.show("gitops",
       here="코드를 고치면 이미지 태그를 올리고, git diff infra/k8s 로 의도한 줄만 바뀌었는지 보고, ArgoCD 에서 손으로 Sync 한다.",
       trap="main 에 병합했다고 배포된 것이 아니다. 바뀐 것이 보이지 않으면 떠 있는 이미지 태그부터 확인한다.")
L.show("tracing",
       here="Outbox 행에 traceparent 를 함께 저장하고, 보낼 때 TraceRestore.open() 이 되살린다. 주문 1,000건이 모두 이어졌다(0.2.4, 12-05, 1회).",
       trap="스케줄러 스레드에는 원래 요청의 추적 정보가 없다. 되살리지 않으면 Kafka 뒤가 새 추적으로 끊긴다. prod 는 OTel 에이전트만 쓴다.")

# ───────────────────────── 시작하기
D.section("직접 해 보기")
D.slide("어디서부터 읽을까?", "테스트를 먼저 읽는다. 이름이 곧 지켜야 할 규칙이다.",
        "docs/guide/03-developer.md, services/*/src/test, services/README.md §6",
        "자바 경로의 앞부분은 services/<서비스>/src/main/java/com/devops/ticketing/ 이다. IT 로 끝나는 테스트는 Testcontainers 로 진짜 PostgreSQL, Redis, Kafka 를 띄우므로 Docker 가 필요하다.")
table(1.9, [.9, 3.8, 3.9, 3.5], [
    ["순서", "먼저 읽을 테스트", "그다음 읽을 코드", "알게 되는 것"],
    ["1", "OrderIdempotencyIT", "OrderService", "주문의 모든 끝"],
    ["2", "InventoryConcurrencyIT", "ReservationService, lua/", "초과판매를 막는 법"],
    ["3", "OutboxTraceContinuityIT", "OutboxRelay, TraceRestore", "이벤트와 추적"],
    ["4", "LedgerPostingIT", "LedgerPostingService", "중복 없는 장부"],
    ["5", "CircuitBreakerBulkheadTest", "GatewayConfig", "차단기의 기준"]], .52,
      colors={(r, 1): "teal" for r in range(1, 6)})
two("테스트 이름 예", "동시에 같은 키 20건 → 한 번만 실행. 스레드 100개가 좌석 30개를 다툼 → 정확히 30건 PAID, 초과판매 0.",
    "도구", "단위 테스트는 Docker 없이 돈다. IT 는 Testcontainers 가 진짜 저장소를 띄운다. JDK 21 이 필요하다.")

D.slide("오늘 해 볼 세 가지", "작은 것부터 하나씩. 클러스터 없이 노트북에서 할 수 있다.",
        "services/README.md §6, docs/guide/03-developer.md, docs/open-issues.md 16번",
        "2번은 일부러 규칙을 깨 보는 연습이다. 장부는 두 겹으로 막혀 있다. firstTime() 은 중복을 조용히 넘기고, 빠지면 먼저 order_paid_projection 의 기본키(order_id)가 예외를 내고, journal_entry 의 유일 제약이 그 뒤를 막는다. 이 실험은 직접 돌려 보지 않았고 스키마(V1__ledger_schema.sql)를 읽고 적었다. 확인한 뒤 반드시 되돌린다. 3번은 이미 결제가 시작된 주문의 재시도를 막으면 안 된다는 점이 핵심이다.")
for i, (h, b, cmd, f, c) in enumerate([
        ("1  돌려 본다", "Docker 없이 되는 것부터 시작하고, 그다음 통합 테스트를 돌린다.", "cd services\n./gradlew build -x integrationTest\n./gradlew integrationTest", "mint", "teal"),
        ("2  깨뜨려 본다", "firstTime() 검사를 빼고 LedgerPostingIT 를 돌린다. DB 의 기본키가 예외를 내는지 보고 되돌린다.", "LedgerPostingService\n.handleOrderPaid()", "sand", "ink"),
        ("3  만들어 본다", "판매 중지 스위치. 새 주문만 막고, 이미 결제가 시작된 주문의 재시도는 통과시킨다.", "docs/open-issues.md\n16번", "rose", "coral")]):
    x = .6 + i * 4.13
    box(x, 1.95, 3.84, 3.45, "", f)
    text(x + .2, 2.1, 3.44, .4, h, 18, c, bold=True)
    text(x + .2, 2.65, 3.44, 1.1, b, 14)
    box(x + .2, 4.0, 3.44, 1.2, cmd, "white", "ink", 14, True, align="l")
box(.6, 5.8, 12.1, .95, "", "ink")
text(.85, 5.88, 11.6, .8, "코드를 고칠 때 지킬 것: 주문·결제·Outbox·멱등키는 한 트랜잭션에 저장한다.\nKafka 로 직접 보내지 않는다. 소비자는 같은 메시지를 두 번 받아도 결과가 같아야 한다.", 16, "white", bold=True, anchor="m")

D.save(OUT, sys.argv[1] if len(sys.argv) > 1 else None)
print(f"{OUT.name}: 슬라이드 {D.n}장, 문제 {len(PROBLEMS)}건")
for p in PROBLEMS:
    print("  -", p)
sys.exit(bool(PROBLEMS))
