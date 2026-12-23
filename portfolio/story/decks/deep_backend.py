#!/usr/bin/env python3
"""깊이 파 볼 백엔드 개발자용 덱. 실제 코드·SQL·Lua 를 펼쳐 놓고 어디서 깨지는지 본다.

    python3 portfolio/story/decks/deep_backend.py [미리보기 PNG 폴더]

개념 설명은 backend.py 에 있다. 여기의 발췌는 code() 가 원본 파일과 대조한다. 코드가 바뀌어 발췌가 낡으면 빌드가 실패한다.
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from deckkit import COL, PROBLEMS, ROOT, Deck  # noqa: E402

OUT = Path(__file__).resolve().parent / "DEVOPS_deep_backend.pptx"
D = Deck("백엔드 깊이 보기: 어디서 깨지고 무엇이 막나")
box, text, link, arrow, table, flow, icon = D.box, D.text, D.link, D.arrow, D.table, D.flow, D.icon

SV = "services/"
_J = "/src/main/java/com/devops/ticketing/"
ORD, INV = SV + "order-payment-service" + _J + "order/", SV + "inventory-lock-service" + _J + "inventory/"
LED, GW, COM = SV + "settlement-ledger-service" + _J + "ledger/", SV + "edge-gateway" + _J + "gateway/", SV + "common" + _J + "common/"
LUA = SV + "inventory-lock-service/src/main/resources/lua/"
MONO = "Roboto Mono"
_slide = D.slide


def slide(title, lead="", source="", notes="", dark=False):
    """출처의 자바 패키지 경로는 … 로 줄인다. 모듈과 파일 이름은 남는다."""
    short = re.sub(r"/src/main/(java/com/devops/ticketing|resources)/", "/…/", source).replace("/src/test/java/com/devops/ticketing/", "/…test…/")
    _slide(title, lead, short, notes, dark)


D.slide = slide


def _norm(s):
    return re.sub(r'["+\s]', "", s)


def code(x, y, w, h, path, src, pt=12):
    """코드 발췌. 줄마다 원본에 있는지 확인한다(공백과 문자열 이어 붙이기는 무시). ** 로 감싼 줄은 굵게, … 는 줄임, ¦ 는 원본에서 떨어져 있지만 실행 때 바로 이어지는 자리(화면에는 안 나온다)."""
    src = src.strip("\n")
    have = _norm((ROOT / path).read_text())
    for ln in src.replace("**", "").split("\n"):
        for part in re.split("[…¦]", ln):
            if part.strip() and _norm(part) not in have:
                PROBLEMS.append(f"슬라이드 {D.n}: 원본에 없는 발췌 {path}: {part.strip()!r}")
        if len(ln) * .6 * pt / 72 > w - .36:
            PROBLEMS.append(f"슬라이드 {D.n}: 코드가 넓다 {len(ln)}자: {ln!r}")
    b = box(x, y, w, h, src.replace("¦", ""), "pale", "ink", pt, align="l", pad=.18)
    for p in b.s.text_frame.paragraphs:
        for r in p.runs:
            r.font.name = MONO
            if r.font.bold:
                r.font.color.theme_color = COL["coral"][0]
    text(x, y - .31, w, .28, path.split("/")[-1], 12, "gray", bold=True)
    return b


def two(a_t, a, b_t, b, y=5.5, h=1.4):
    for x, t, s, f, c in ((.6, a_t, a, "mint", "teal"), (6.8, b_t, b, "sand", "ink")):
        box(x, y, 5.9, h, "", f)
        text(x + .2, y + .1, 5.5, .3, t, 14, c, bold=True)
        text(x + .2, y + .44, 5.5, h - .5, s, 14)


def hline(x1, x2, y, c="gray"):
    box(min(x1, x2), y - .01, abs(x2 - x1), .02, "", c, shape="rect")


# ───────────────────────── 시작
D.section("시작")
D.slide("어디서 깨지고 무엇이 막나", dark=True, notes="개념은 backend 덱에서 먼저 읽는다. 이 덱은 코드를 고치거나 비판하려는 사람을 위한 것이다.")
text(.8, 3.15, 11.6, .5, "백엔드 깊이 보기 · 실제 코드, SQL, Lua 와 실패 기록", 24, "gold")
text(.8, 3.95, 11.6, 1.2, "정상 경로는 짧게 지나간다. 서버가 죽고, 두 실행이 겹치고, 저장소가 바뀌는 순간을 본다.\n고친 것과 아직 열려 있는 것을 함께 적었다.", 18)
for i, n in enumerate(("spring-boot", "postgresql", "redis", "apache-kafka", "opentelemetry", "kubernetes")):
    box(.8 + i * .95, 5.2, .75, .75, "", "white"); icon(n, .93 + i * .95, 5.33, .49)
text(.8, 6.3, 11.6, .6, "기준: 주문 0.2.15 · 재고 0.2.14 · 게이트웨이 0.2.13 · 나머지 0.2.11. 결제사는 모의 부품이다.\n개념부터 보려면 같은 폴더의 DEVOPS_backend.pptx", 12, "pale")

D.slide("무엇을 파 볼 것인가", "질문마다 답이 있는 파일이 다르다. 궁금한 줄부터 봐도 된다.", "이 덱의 각 장에 적은 파일")
MAP_AT = D.s, D.im, D.d, D.n   # 쪽 번호를 알게 된 뒤 채운다

# ───────────────────────── 주문
D.section("주문")
D.slide("주문 한 건은 다섯 번에 나뉘어 저장된다", "한 트랜잭션이 아니고, 중간에 다른 서비스와 결제사를 세 번 부른다. 각 저장 뒤에 죽었을 때를 따로 따져야 한다.",
        ORD + "OrderService.java, IdempotencyStore.java, infra/data-ha/overlays/prod/patch-cnpg.yaml",
        "T1 만 비동기 커밋이다. WAL 은 순서대로 복제되므로 T3 의 동기 커밋이 확인되면 T1 도 복제된 것이다. T1 과 T3 사이에 페일오버가 나면 점유가 사라질 수 있지만 아직 청구 전이다.")
steps = [("T1 키 점유", "주문 DB\n비동기 커밋", "sand", "ink"), ("T2 예약", "재고 서비스\nRedis Lua", "pale", "ink"), ("T3 결제 시작", "주문 DB\n동기 커밋", "mint", "ink"),
         ("청구", "결제사", "coral", "white"), ("T4 확정", "Redis 다음\n재고 DB", "pale", "ink"), ("T5 최종 저장", "주문 DB\n동기 커밋", "mint", "ink")]
prev = None
for i, (a, b, f, c) in enumerate(steps):
    s = box(.6 + i * 2.06, 1.95, 1.8, 1.25, f"**{a}**\n{b}", f, c, 14)
    if prev:
        link(prev, 3, s, 1)
    prev = s
code(.6, 3.75, 7.5, 1.45, ORD + "IdempotencyStore.java", """
**WITH s AS MATERIALIZED (**
**  SELECT set_config('synchronous_commit', 'off', true))**
INSERT INTO idempotency_keys(idempotency_key, request_hash, status)
SELECT ?, ?, 'IN_PROGRESS' FROM s ON CONFLICT DO NOTHING
""")
box(8.4, 3.75, 4.3, 1.45, "**세 번째 인자 true 가 핵심이다**\n이 트랜잭션에서만 꺼진다.\n풀의 연결에 설정이 남지 않는다", "white", "ink", 14, line="teal", align="l", pad=.18)
two("왜 T1 만 기다리지 않나", "손님에게 답한 내용이 아니다. prod 는 동기 복제(any 1, required)이고 WAL 은 순서대로 복제되니 T3 확인이 T1 도 보장한다. 코드와 WAL 순서로 추론했고 페일오버 시험은 없다.",
    "남는 구멍", "T1 과 T3 사이에 DB 가 바뀌면 점유가 사라진다. 청구 전이라 돈은 안전하고, T5 가 키 행을 다시 만든다. T2 는 Redis 쓰기라 비동기 복제이고, 페일오버에 사라질 수 있다.", 5.35, 1.55)

D.slide("결제 상태는 조건이 맞을 때만 바뀐다", "모든 이동이 비교 갱신이다. 갱신된 행이 0 이면 다른 실행이 먼저 끝낸 것이다.",
        ORD + "OrderService.java (beginRefund, finish), db/migration/V2__payment_refunding.sql",
        "0.2.13 까지는 조건 없이 갱신했다. 그래서 환불한 주문이 PAID 로 바뀌는 순서가 있었다(TS-146). V2 의 트리거는 롤링 배포 중 옛 버전이 환불을 덮어쓰는 것을 막는다.")
a = box(.6, 2.75, 2.1, .85, "INITIATED\n결제 시작", "sand", "ink", 14, True)
b1 = box(4.0, 1.9, 2.2, .75, "SUCCEEDED", "teal", "white", 14, True)
b2 = box(4.0, 2.8, 2.2, .75, "FAILED", "pale", "ink", 14, True)
b3 = box(4.0, 3.7, 2.2, .75, "REFUNDING", "rose", "coral", 14, True)
b4 = box(4.0, 4.75, 2.2, .6, "REFUNDED", "mint", "ink", 14, True)
link(a, 3, b1, 1, "teal"); link(a, 3, b2, 1); link(a, 3, b3, 1, "coral"); link(b3, 2, b4, 0, "coral")
text(.6, 3.85, 3.0, .85, "환불 결정을 저장한 뒤\n결제사를 부른다", 14, "coral", bold=True)
code(6.8, 2.1, 5.9, 1.95, ORD + "OrderService.java", """
UPDATE payments
**SET status = 'REFUNDING',**
  failure_reason = COALESCE(failure_reason, ?), …
  updated_at = now()
WHERE order_id = ?
**  AND status IN ('INITIATED', 'REFUNDING')**
""")
text(6.8, 4.2, 5.9, 1.1, "**결과가 1행** 환불을 시작했거나 이어서 한다\n**결과가 0행** 열린 결제가 없다. 결제사를 부르지 않는다\nPAID 로 끝난 주문은 여기서 걸러진다", 14)
two("옛 버전과 섞여 돌 때", "DB 트리거가 REFUNDING 은 REFUNDED 로만 가게 하고, REFUNDED 는 바꾸지 못하게 한다. 옛 파드는 500 을 내고, 새 파드의 재시도가 환불을 끝낸다.",
    "결제사에 기대는 부분", "REFUNDING 뒤에 죽으면 취소를 다시 부른다. 같은 주문의 취소가 두 번 가도 괜찮다는 전제는 실제 결제사로 확인하지 못했다.")

D.slide("일곱 지점에서 죽여 보면", "4번과 5번이 위험하다. 돈은 나갔는데 주문 행이 없다.",
        "docs/guide/expert/transactions.md §2, " + ORD + "OrderService.java", "복구는 두 갈래다. 손님이 같은 키로 재시도하거나, 재시도가 없으면 AbandonedOrderRecovery 가 15분 뒤 환불한다. 1번은 정리되지 않는 키가 남는다.")
table(1.85, [2.7, 2.9, 3.5, 3.0], [
    ["죽은 지점", "남는 것", "같은 키로 재시도", "재시도가 없으면"],
    ["1  키 점유 뒤", "IN_PROGRESS 키", "60초 뒤 처음부터", "키가 계속 남는다"],
    ["2  예약 뒤", "키 + 예약", "같은 예약을 다시 쓴다", "300초 뒤 좌석 회수"],
    ["3  결제 시작 뒤", "키 + 예약 + INITIATED", "2번과 같이 진행", "15분 뒤 환불 처리"],
    ["4  청구 뒤", "3번과 DB 가 똑같다", "PAID, 매진이면 환불", "15분 뒤 환불"],
    ["5  확정 뒤", "청구됨 + 좌석 팔림", "PAID 로 끝난다", "환불하고 좌석 반환"],
    ["6  REFUNDING 뒤", "환불했는지 모른다", "환불을 이어서 한다", "15분 뒤 이어서 한다"],
    ["7  최종 저장 뒤", "모두 저장됨", "저장한 응답을 준다", "문제없다"]], .5,
      colors={(4, 1): "coral", (5, 1): "coral", (1, 3): "coral"})
box(.6, 6.05, 12.1, .75, "3번과 4번은 DB 만 봐서는 구분되지 않는다. 그래서 청구 여부를 묻지 않고 주문 번호로 취소를 부른다", "ink", "white", 14, True)

D.slide("확정 도중 재고 서비스가 죽으면", "Redis 는 팔렸다고 하고 DB 는 모른다. 이 틈을 CONFIRMING 이라고 답한다.",
        INV + "ReservationService.java (confirm, status, compensate), " + LUA + "rebuild.lua",
        "DB 에 없는 판매를 확정이라 답하면 좌석 없는 주문이 남는다. 그래서 모르면 돈을 돌려준다. Redis 를 먼저 바꾸는 이유는 DB 연결과 행 잠금을 쥔 채 Redis 를 기다리지 않기 위해서다(TS-064). 해시는 DB 저장이 끝난 뒤에만 10분으로 줄인다. 그 전에는 유일한 증거라 24시간 둔다.")
f = flow(1.9, 1.0, [("confirm.lua\nRedis = CONFIRMED", "sand", "ink"), ("여기서 죽는다", "coral", "white"), ("재고 DB 저장\nreservation + 버킷", "pale", "ink"), ("해시 수명\n24시간 → 10분", "pale", "ink")], w=12.1)
code(.6, 3.5, 7.3, 1.45, INV + "ReservationService.java", """
if ("CONFIRMED".equals(st)) {
    …
**    if (!confirmedInPg(reservationId)) return "CONFIRMING";**
}
return st;
""")
text(8.2, 3.2, 4.5, .35, "주문 서비스가 다시 물었을 때", 14, "ink", bold=True)
box(8.2, 3.6, 2.15, 1.35, "CONFIRMED\n주문을 지킨다", "teal", "white", 14, True)
box(10.55, 3.6, 2.15, 1.35, "CONFIRMING\n과 그 밖의 답\n환불한다", "rose", "coral", 14, True)
for i, (t, b, fl, c) in enumerate([("주문 서비스가 살아 있으면", "3회까지 다시 부르고, 그래도 모르면 환불한다. 보상 이벤트가 좌석을 바로 돌려준다", "mint", "teal"),
                                   ("주문 서비스도 죽었으면", "보상이 오지 않는다. 감시 작업이 약 30~60초 뒤(계산) 빈 좌석으로 센다", "sand", "ink"),
                                   ("그 뒤에 재시도하면", "좌석이 남았으면 확정된다. 그 사이 매진됐으면 DB 상한에 걸려 환불된다", "sand", "ink")]):
    X = .6 + i * 4.1
    box(X, 5.3, 3.9, 1.5, "", fl)
    text(X + .2, 5.4, 3.5, .3, t, 14, c, bold=True)
    text(X + .2, 5.76, 3.5, 1.0, b, 14)

D.slide("손님이 돌아오지 않는 주문", "파드마다 2분에 한 번 찾는다. 구매를 끝내지 않고 환불한다.",
        ORD + "AbandonedOrderRecovery.java, OrderService.java (abandon), application.yml, docs/guide/expert/transactions.md §3.2",
        "모든 파드가 같은 50건을 고르고 키 선점으로 갈린다. 15분은 인계 기준 60초와 예약 300초보다 충분히 길게 잡은 값이다. 구매를 끝내지 않는 이유: 손님은 오래전에 오류를 봤고 다른 키로 이미 샀을 수 있다. 상태 인덱스를 두면 모든 주문에 쓰기가 늘어서 두지 않았다.")
code(.6, 2.15, 6.3, 1.65, ORD + "AbandonedOrderRecovery.java", """
SELECT id, idempotency_key, request FROM payments
WHERE status IN ('INITIATED', 'REFUNDING')
  AND idempotency_key IS NOT NULL
**  AND updated_at < now() - (? * interval '1 second')**
ORDER BY updated_at LIMIT ?
""")
st = [("키를 선점한다", "sand", "ink"), ("REFUNDING 저장", "rose", "coral"), ("결제사 취소", "rose", "coral"), ("주문 실패 저장\n+ payment.failed", "mint", "ink")]
prev = None
for i, (t, fl, c) in enumerate(st):
    s = box(7.4 + (i % 2) * 2.8, 2.15 + (i // 2) * .95, 2.5, .7, t, fl, c, 14, True)
    if i in (1, 3):
        link(prev, 3, s, 1)
    prev = s
hline(8.65, 11.45, 2.975); D.box(11.44, 2.85, .02, .13, "", "gray", shape="rect"); arrow(8.65, 2.97, 8.65, 3.1)
table(4.0, [3.4, 8.7], [["선점 결과", "하는 일"], ["BUSY", "손님의 재시도나 다른 파드가 처리 중이다. 건드리지 않는다"],
                      ["MISMATCH", "같은 키가 다른 본문으로 다시 쓰였다. 자동 환불하지 않고 사람에게 남긴다"]], .42)
two("언제 다시 하나", "2분마다 가장 오래된 50건을 본다. 실패했거나 BUSY 였던 건은 다시 15분 뒤에 본다. 300건이 한꺼번에 쌓이면 7차례, 약 14분 걸린다(계산).",
    "비용과 빈틈", "표 전체를 읽는다. 부하 없이 결제 약 74만 건에서 약 20 ms 였다. V4 이전 행은 키가 없어 못 찾는다. 실패를 알리는 경보도 없다.")

D.slide("진짜로 죽여 보니: 24건 중 14건이 환불되지 않았다", "옛 버전에서 결함을 재현하고, 새 버전에서 같은 방법으로 다시 죽였다.",
        "sre/reports/e7-refund-drill/README.md, TS-146",
        "Chaos Mesh 의 container-kill 로 주문 파드 4개를 4회 SIGKILL 했다. 예약이 풀릴 때까지 6분 기다린 뒤 매진시키고 재시도했다. 버전마다 1회라 끊긴 건수끼리 비교하지 않는다.")
for y, name, parts, col in ((2.35, "옛 버전 0.2.13 · 결제 도중 끊긴 주문 24건", [(10, "PAID 10", "teal", "white"), (14, "SOLD_OUT · 환불 없음 14", "coral", "white")], "coral"),
                            (4.0, "새 버전 0.2.15 · 끊긴 주문 11건", [(2, "PAID 2", "teal", "white"), (4, "환불 4", "gold", "ink"), (5, "자동 환불 5", "mint", "ink")], "teal")):
    text(.6, y - .42, 12.1, .36, name, 16, col, bold=True)
    x = .6
    for n, t, fl, c in parts:
        w = n * 12.1 / 24
        box(x, y, w, .85, t, fl, c, 14, True, shape="rect")
        x += w
text(6.4, 4.15, 6.3, .6, "막대 길이는 건수에 비례한다.\n남긴 14건도 새 버전에서 재시도하자 모두 환불됐다", 14, "gray")
two("원인", "예약이 풀리고 매진된 뒤의 재시도는 409 로 끝났고, 앞 실행이 청구했을 가능성을 보지 않았다. 이제 매진 경로도 beginRefund 를 먼저 부른다.",
    "이 실험이 말하지 않는 것", "버전마다 1회다. 환불은 주문 DB 의 기록으로 확인했다. 부하가 걸린 상태의 자동 환불은 보지 못했다.")

# ───────────────────────── 멱등키
D.section("멱등키")
D.slide("키 하나에 요청 스무 개가 오면", "기본키가 심판이다. INSERT 에 성공한 하나만 실행하고 나머지는 결과를 기다린다.",
        ORD + "IdempotencyStore.java, application.yml, OrderIdempotencyIT.java",
        "COMPLETED 인데 201 이 아니면 재생하기 전에 열린 결제가 있는지 한 번 더 본다. 옛 버전이 남긴 돈을 여기서 회수한다.")
n0 = box(.6, 2.6, 1.7, .85, "키 없음", "pale", "ink", 14, True)
n1 = box(3.6, 2.6, 2.1, .85, "IN_PROGRESS", "sand", "ink", 14, True)
n2 = box(7.6, 1.95, 2.1, .85, "COMPLETED", "teal", "white", 14, True)
n3 = box(7.6, 3.4, 2.1, .85, "인계 가능", "rose", "coral", 14, True)
link(n0, 3, n1, 1); link(n1, 3, n2, 1, "teal"); link(n1, 3, n3, 1, "coral")
text(2.3, 2.62, 1.3, .3, "INSERT", 12, "gray", "c", True)
text(5.55, 1.95, 1.95, .3, "T5 와 함께", 12, "teal", "c", True)
text(5.2, 3.62, 2.2, .5, "60초 멈춤, 또는\n결제 시작 뒤 예외", 12, "coral", "c", True)
hline(1.45, 4.65, 3.75)
box(4.64, 3.45, .02, .31, "", "gray", shape="rect")
arrow(1.45, 3.76, 1.45, 3.45)
text(1.5, 3.82, 3.1, .3, "결제 시작 전 예외: 키를 지운다", 12, "gray", "c", True)
text(9.95, 1.95, 2.75, .9, "저장한 응답을 준다\n24시간 뒤 지운다. 그 뒤엔\n주문 행으로 같은 답", 14, anchor="m")
text(9.95, 3.4, 2.75, .9, "비교 갱신에 이긴\n하나만 이어받는다", 14, anchor="m")
table(4.45, [3.6, 2.2, 6.3], [["claim() 의 답", "HTTP", "뜻"], ["IN_PROGRESS", "409", "50 ms 마다 다시 보고 5초가 지나면 돌려보낸다. Retry-After 1초"],
                       ["MISMATCH", "422", "같은 키에 본문 해시가 다르다"]], .42)
two("시험이 확인하는 것", "같은 키 20개를 동시에 보내 결제 호출이 정확히 1회인지 본다(OrderIdempotencyIT).",
    "확인하지 못한 것", "1회는 주문 서비스가 부른 횟수다. 파드가 바뀐 뒤 실제 결제사가 한 번만 청구하는지는 증거가 없다.", 5.85, 1.1)

D.slide("60초 뒤 깨어난 실행과 겹치면", "펜싱 토큰이 없다. 대신 번호가 같아서 늦은 쪽의 저장이 통째로 취소된다.",
        ORD + "OrderService.java (finish, superseded), IdempotencyStore.java",
        "takenOverExecutionCannotRefundAPaidOrder, takenOverExecutionCannotMarkARefundingOrderPaid, confirmedSeatOfTheLosingExecutionIsGivenBack 가 이 순서를 시험한다. 실제 결제사가 붙으면 60초를 결제 시간 제한과 함께 다시 정해야 한다.")
text(.6, 2.0, 1.2, .5, "실행 A", 16, "coral", bold=True, anchor="m"); text(.6, 2.85, 1.2, .5, "실행 B", 16, "teal", bold=True, anchor="m")
hline(1.8, 12.7, 2.25, "coral"); hline(1.8, 12.7, 3.1, "teal")
for x, y, w, t, fl, c in ((1.9, 2.0, 1.6, "키 점유", "rose", "coral"), (3.7, 2.0, 4.4, "60초 넘게 멈춤", "coral", "white"), (8.3, 2.0, 2.1, "깨어남 · 확정", "rose", "coral"), (10.6, 2.0, 2.1, "저장 0행", "coral", "white"),
                          (5.4, 2.85, 1.5, "인계", "mint", "ink"), (7.1, 2.85, 1.0, "확정", "mint", "ink"), (8.3, 2.85, 2.1, "저장 · PAID", "teal", "white")):
    box(x, y, w, .5, t, fl, c, 14, True)
code(.6, 3.9, 7.6, 1.15, ORD + "OrderService.java", """
**int inserted = jdbc.update("INSERT INTO orders(…) VALUES … **
**  … ON CONFLICT (id) DO NOTHING",**
…
if (inserted == 0) throw new SupersededException();
""")
text(8.5, 3.65, 4.2, .35, "같은 주문이면 늘 같은 번호", 14, "ink", bold=True)
text(8.5, 4.05, 4.2, 1.2, "주문 = 키에서\n예약 = 주문 · 공연 · 좌석에서\n이벤트 = 토픽과 주문에서", 14)
two("늦은 쪽이 하는 일", "예외가 트랜잭션을 되돌린다. 그 뒤 먼저 저장된 결과를 읽어 그대로 답한다. 이벤트도 두 번 나가지 않는다.",
    "막지 못하는 것", "discard() 는 소유자를 보지 않아 A 가 B 의 키를 지울 수 있다. B 가 환불을 끝낸 뒤 깨어난 A 의 청구 호출도 막지 않는다. 결제사가 같은 주문 번호의 재청구를 거절한다는 전제에 기댄다(미검증).", 5.2, 1.65)

# ───────────────────────── 재고
D.section("재고")
D.slide("Redis 에는 네 가지 키가 있다", "카운터와 예약이 따로 있고, 시한 목록이 둘을 잇는다.",
        LUA + "reserve.lua, " + INV + "InventoryRedis.java, application.yml",
        "확정된 해시는 DB 저장 전까지 24시간, 저장 뒤 10분 남는다. 목록의 항목이 id|stockKey|qty 라서 예약 해시가 사라져도 좌석을 돌려줄 수 있다.")
table(1.9, [2.9, 1.4, 3.9, 3.9], [["키", "종류", "담는 것", "수명"],
                               ["stock:<공연>:<좌석>", "문자열", "남은 좌석 수. 틀릴 수 있다", "없음"],
                               ["resv:<예약>", "해시", "상태, 수량, 주문, 만료 시각", "예약 중 360초, 확정 뒤 10분"],
                               ["resv:expiry", "정렬 집합", "점수는 만료 시각. 살아 있는 예약만", "확정 · 해제 · 만료 때 뺀다"],
                               ["lock:resv:<예약>", "잠금", "확정과 해제를 예약마다 한 줄로", "Redisson 이 연장"]], .48)
code(.6, 4.85, 12.1, .75, LUA + "reserve.lua", """
**local member = ARGV[4] .. '|' .. KEYS[1] .. '|' .. ARGV[1]**
redis.call('ZADD', KEYS[3], string.format('%d', expiresAt), member)
""", 13)
two("항목에 다 적는 이유", "예약 번호, 카운터 이름, 수량이 들어 있다. 해시가 사라져도 만료 회수가 된다.",
    "Redis 를 여러 샤드로 나누면", "한 스크립트가 쓰는 키는 같은 슬롯에 있어야 한다. 지금 키 이름으로는 안 되니 설계를 바꿔야 한다.", 5.75, 1.15)

D.slide("예약: 확인, 차감, 등록을 한 번에", "잠금이 없다. 스크립트가 도는 동안 다른 명령이 끼어들지 못한다.",
        LUA + "reserve.lua, " + INV + "ReservationService.java (reserve)",
        "만료 시각을 정하는 것과 확정 때의 검사는 Redis 의 TIME 이다. 만료 회수는 파드 시계로 대상을 고르므로(InventoryRedis.dueHolds), 파드 시계가 앞서면 그만큼 일찍 회수된다. 초과판매는 아니고 그 주문이 환불된다. Lua 를 부르기 전에 PostgreSQL 에서 이미 확정된 예약인지 먼저 본다(TS-139).")
code(.6, 2.15, 7.5, 3.1, LUA + "reserve.lua", """
if redis.call('EXISTS', KEYS[2]) == 1 then
  …
  if st == 'RESERVED' or st == 'CONFIRMED' then return {2, exp} end
  return {-2, exp}
end
local cur = redis.call('GET', KEYS[1])
if not cur then return {-1, 0} end
**if tonumber(cur) < qty then return {0, 0} end**
**redis.call('DECRBY', KEYS[1], qty)**
local t = redis.call('TIME')
…
return {1, expiresAt}
""")
table(1.95, [1.0, 1.9, 1.4], [["답", "뜻", "HTTP"], ["1", "예약함", "201"], ["2", "이미 있음", "200"], ["0", "부족", "409"], ["-1", "적재 안 됨", "404"], ["-2", "이미 풀림", "409"]], .55, x=8.4)
two("2 가 중요한 이유", "예약 번호가 주문에서 나온다. 응답을 못 받고 다시 불러도 좌석이 한 번만 빠진다. 그래서 주문 서비스가 마음 놓고 3회까지 시도한다.",
    "같은 409, 다른 뜻", "-2 도 409 라 주문 서비스는 매진으로 읽는다. 300~360초 사이의 재시도는 좌석이 남아도 409 로 끝나고, 결제가 열려 있었으면 환불한다. 이 키는 그 뒤에도 409 를 준다.", 5.35, 1.55)

D.slide("확정, 해제, 만료가 동시에 오면", "목록에서 항목을 빼는 데 성공한 하나만 이긴다.",
        LUA + "confirm.lua, release.lua, sweep.lua, settle.lua", "confirmRacingReleaseHasExactlyOneWinnerAndStockStaysConsistent 가 확정과 해제를 겨루게 한다. Redisson 잠금은 이 관문이 아니라 Redis 와 PostgreSQL 기록을 한 쌍으로 묶기 위한 것이다.")
z = box(4.3, 2.55, 2.5, 1.2, "ZREM\n결과가 1 인가?", "ink", "white", 16, True)
for i, t in enumerate(("confirm.lua", "release.lua", "sweep.lua")):
    s = box(.6, 1.95 + i * .85, 2.4, .7, t, "pale", "ink", 14, True)
    link(s, 3, z, 1)
box(8.2, 1.95, 4.5, .7, "1  이겼다. 확정하거나 좌석을 돌려준다", "teal", "white", 14, True)
box(8.2, 3.65, 4.5, .7, "0  이미 누가 끝냈다. 아무것도 안 한다", "pale", "ink", 14, True)
arrow(6.8, 3.15, 8.2, 2.3, "teal"); arrow(6.8, 3.15, 8.2, 4.0)
code(.6, 4.85, 12.1, .95, LUA + "confirm.lua", """
**if redis.call('ZREM', KEYS[2], redis.call('HGET', KEYS[1], 'member')) == 1 then**
  redis.call('HSET', KEYS[1], 'status', 'CONFIRMED')
  redis.call('EXPIRE', KEYS[1], tonumber(ARGV[1]))
""")
box(.6, 6.0, 12.1, .85, "만료 회수는 DB 를 먼저 본다. 이미 팔린 예약은 settle.lua 로 정리하고 좌석을 돌려주지 않는다.\nDB 조회가 실패하면 그 차례를 건너뛴다. 확인 없이 돌려주는 쪽이 더 위험하다", "sand", "ink", 14)

D.slide("버킷 고르기는 세 단계다", "앞 단계는 기다리지 않고, 뒤로 갈수록 정확하지만 느리다.",
        INV + "StockBuckets.java, V3__stock_buckets.sql, docs/guide/expert/transactions.md §5",
        "거절의 이름은 CAPACITY_EXCEEDED 이고 주문 서비스가 환불한다. 버킷 수는 코드 기본값 16, prod 128 이다. 128 은 다른 변경과 함께 넣어 단독 효과를 모른다. 버킷 용량의 합이 총좌석이고 버킷마다 CHECK (sold <= capacity) 가 있다.")
for i, (t, b, fl) in enumerate([("1  안 잠긴 버킷 하나", "SKIP LOCKED 로 건너뛴다.\n아무도 기다리지 않는다", "mint"), ("2  한 줄만 기다린다", "잠금 없이 고른 뒤 조건부 UPDATE.\n최대 3번 다시 고른다", "sand"), ("3  전부 번호순으로 잠근다", "여러 버킷에 나눠야 할 때만.\n합이 모자라면 거절한다", "rose")]):
    X = .6 + i * 4.1
    box(X, 1.85, 3.9, 1.25, "", fl); text(X + .2, 1.95, 3.5, .35, t, 16, "ink", bold=True); text(X + .2, 2.38, 3.5, .65, b, 14)
    if i:
        arrow(X - .2, 2.47, X, 2.47)
code(.6, 3.6, 6.9, 1.7, INV + "StockBuckets.java", """
WITH pick AS MATERIALIZED (
  SELECT bucket_no FROM inventory_bucket WHERE … AND
  capacity - sold >= ? ORDER BY (bucket_no + ?) % ?
**  LIMIT 1 FOR UPDATE¦ SKIP LOCKED**
) UPDATE inventory_bucket b SET sold = b.sold + ?, …
FROM pick WHERE … RETURNING b.bucket_no
""")
text(7.8, 3.3, 4.9, .35, "시작 버킷은 무작위로 돌린다", 14, "ink", bold=True)
for i in range(8):
    fl, c = (("coral", "white") if i in (2, 3) else ("teal", "white") if i == 4 else ("pale", "ink"))
    box(7.8 + i * .62, 3.75, .56, .65, str(i), fl, c, 14, True)
text(7.8, 4.5, 4.9, .8, "2번에서 시작한 경우: 2와 3이 잠겨 있으면\n건너뛰고 4번에서 뺀다 (예시)", 14, "gray")
two("초과판매를 막는 마지막 줄", "자리 있는 버킷이 없으면 확정을 거절한다. 실제로 0.2.0 에서 28건과 29건을 거절했다. 코드를 거치지 않은 갱신은 CHECK (sold <= capacity) 가 막는다.",
    "조심할 것", "재고를 다시 적재하면 버킷을 지우고 sold 를 0 으로 만든다. 판매 중에 하면 이 보장이 깨진다.")

D.slide("Redis 카운터가 틀리면 어떻게 고치나", "내리는 것은 언제든 한다. 올리는 것은 같은 답을 두 번 봐야 한다.",
        LUA + "rebuild.lua, " + INV + "ReservationService.java (raiseStockIfStable), StockWatchdog.java",
        "watchdog 은 prod 에서 켜져 있고 30초마다 돈다. raise 는 prod 에서 아직 발동한 적이 없어 실제 효과의 증거가 없다. PostgreSQL 의 버킷 상한이 최종 방어다.")
xs = [.6, 3.85, 7.1, 10.35]
for x, (t, b, fl, c) in zip(xs, [("목표값", "카운터가 가져야 할 수", "ink", "white"), ("총좌석", "DB 버킷 용량의 합", "mint", "ink"), ("팔린 좌석", "DB sold 의 합", "mint", "ink"), ("산 예약", "DB 에서 확정된 것 제외", "sand", "ink")]):
    box(x, 1.9, 2.35 if x < 10 else 2.35, 1.05, f"**{t}**\n{b}", fl, c, 14)
for x, t in zip((2.95, 6.2, 9.45), "=−−"):
    text(x, 1.9, .9, 1.05, t, 28, "ink", "c", True, "m")
code(.6, 3.5, 6.9, 1.75, LUA + "rebuild.lua", """
if mode == 'raise' then
  if cur and tonumber(cur) < target
**    and tonumber(ARGV[4]) == target then**
    redis.call('SET', KEYS[1], tostring(target))
  …
elseif mode == 'force' or not cur or tonumber(cur) > target then
""")
box(7.8, 3.2, 4.9, .95, "**너무 높다** 없는 좌석을 팔려 한다.\n바로 내린다(clamp)", "rose", "ink", 14, align="l", pad=.18)
box(7.8, 4.3, 4.9, .95, "**너무 낮다** 남은 좌석을 못 판다.\n30초 간격으로 목표가 두 번 같을 때만 올린다", "sand", "ink", 14, align="l", pad=.18)
two("읽는 순서도 정해져 있다", "예약 목록, DB 의 확정 여부, 총계 순서다. 사이에 확정이 끼면 카운터가 낮게만 틀린다.",
    "두 번 일치가 보장하는 범위", "30초 안에 끝나는 확정만 걸러낸다. 멈춘 확정이나, 두 시점에 하나씩 엇갈린 확정은 못 거른다. 그때는 DB 상한이 받는다.")

D.slide("11석이 남았는데 매진이라고 답했다", "이미 팔린 예약을 산 예약으로 한 번 더 뺐다. 덜 파는 쪽의 결함이다.",
        "TS-101 후속 4, " + LUA + "rebuild.lua",
        "0.2.4 의 Redis 중단 시험 1회차. PAID 589, 카운터 0. 그 시점의 산 예약 수는 로그에 남지 않아 11 은 추정이다. 이중 계산은 코드와 재현 시험(5석 중 3석의 확정 표시를 잃게 하자 산 예약이 3으로 셌다)으로 확인했다. 환불된 12건은 RESERVATION_NOT_FOUND 였다.")
for y, name, live, target, c in ((1.9, "0.2.4\n(추정)", ("11", "표시를 잃은 예약"), ("0", "매진이라 답한다"), "coral"), (3.15, "0.2.5", ("0", "DB 에 물어 제외"), ("11", "팔 수 있다"), "teal")):
    text(.6, y, 1.2, 1.05, name, 16, c, bold=True, anchor="m")
    for i, (v, t, fl, tc) in enumerate((("600", "총좌석", "pale", "ink"), ("589", "팔린 좌석", "pale", "ink"), (*live, "rose" if c == "coral" else "mint", "ink"), (*target, c, "white"))):
        box(1.9 + i * 2.8, y, 2.4, 1.05, f"**{v}**\n{t}", fl, tc, 16)
        if i:
            text(1.5 + i * 2.8, y, .4, 1.05, "−−="[i - 1], 24, "ink", "c", True, "m")
text(.6, 4.4, 12.1, .3, "왜 0 에서 올라오지 못했나", 14, "ink", bold=True)
flow(4.75, .7, [("감시 작업이 0 으로 내림", "pale", "ink"), ("만료 회수가 11건을 정리", "pale", "ink"), ("계산하면 11", "pale", "ink"), ("그때는 내리기만 했다", "rose", "coral")])
two("확인한 것", "이미 확정된 예약을 한 번 더 뺀 결함이다. 코드와 재현 시험으로 확인했고, 0.2.5 에서 고치며 올리는 길도 만들었다.",
    "확정하지 못한 것", "그 순간의 정확한 값과, 환불된 12건이 어떻게 사라졌는지는 모른다. Redis 의 기록이 이미 만료된 뒤였다.", 5.6, 1.3)

# ───────────────────────── 이벤트
D.section("이벤트")
D.slide("릴레이: 잠그고, 보내고, 표시한다", "보낸 뒤 표시하기 전에 죽으면 다시 보낸다. 그래서 최소 한 번이다.",
        COM + "outbox/OutboxRelay.java, application.yml, docs/guide/expert/dba.md §3.4",
        "sent_at 표시도 비동기 커밋이다. 잃으면 묶음을 다시 보내고 소비자가 eventId 로 거른다. 첫 실패에서 멈추지만 뒤의 메시지는 이미 Kafka 에 들어갔을 수 있어 순서를 보장하지 않는다.")
flow(1.9, .85, [("100건을 잠그고 읽음", "sand", "ink"), ("한꺼번에 보냄", "pale", "ink"), ("응답을 차례로 확인", "pale", "ink"), ("성공한 앞부분만 표시", "mint", "ink"), ("커밋", "teal", "white")], gap=.35)
box(.6, 2.85, 12.1, .36, "DB 트랜잭션이 열려 있는 구간 (Kafka 응답 대기 포함, 건당 최대 10초)", "rose", "coral", 14, True)
code(.6, 3.7, 6.6, 1.55, COM + "outbox/OutboxRelay.java", """
SELECT id, event_id, topic, … FROM outbox
WHERE sent_at IS NULL ORDER BY id LIMIT ?
**FOR UPDATE SKIP LOCKED**
…
UPDATE outbox SET sent_at = now() FROM s WHERE id = ANY (?)
""")
for i, (t, fl, c) in enumerate([("1  성공", "mint", "ink"), ("2  성공", "mint", "ink"), ("3  실패", "coral", "white"), ("4  도착함", "sand", "ink"), ("5  도착함", "sand", "ink")]):
    box(7.5 + i * 1.05, 3.7, 1.0, .75, t.replace("  ", "\n"), fl, c, 14, True)
text(7.5, 4.55, 5.2, .7, "1, 2만 표시한다. 3~5는 다음 차례에 다시 보낸다.\n4, 5는 두 번 도착하고 3보다 먼저 와 있다", 14)
two("왜 파드마다 돌려도 되나", "SKIP LOCKED 라 서로 다른 묶음을 가져간다. 0.2초마다 돌고, 100건이 꽉 차면 쉬지 않고 이어서 돈다.",
    "비용과 미완성", "Kafka 가 느리면 행 잠금이 그만큼 길어진다. 보낸 행을 지우는 작업이 없어 outbox 표는 계속 커진다.")

D.slide("실패한 이벤트에게 주어진 시간은 약 10초", "그보다 긴 DB 장애는 DLQ 로 간다. 사람이 다시 넣어야 한다.",
        COM + "kafka/PlatformKafkaAutoConfiguration.java, RetryDlqSupport.java, docs/known-limitations.md O1",
        "10초는 코드 기본값으로 계산한 값이고 처리 시간은 뺐다. 형식이 틀린 메시지(IllegalArgumentException)는 재시도하지 않고 바로 옮긴다.")
segs = [(1, "3회", "mint", "ink", "0.5초 간격"), (5, ".retry 로 옮기고 5초 기다림", "sand", "ink", "메시지 시각 기준"), (4, "다시 3회", "gold", "ink", "2초 간격")]
x = .6
for n, t, fl, c, b in segs:
    w = n * 1.0
    box(x, 2.3, w, .8, t, fl, c, 14, True, shape="rect")
    text(x, 3.15, max(w, 1.6), .32, b, 12, "gray")
    x += w
box(x, 2.3, 2.1, .8, ".dlq", "coral", "white", 16, True, shape="rect")
text(.6, 1.9, 1.0, .35, "약 1초", 14, "ink", "c", True); text(1.6, 1.9, 5.0, .35, "약 5초", 14, "ink", "c", True); text(6.6, 1.9, 4.0, .35, "약 4초", 14, "ink", "c", True)
text(.6, 3.65, 12.1, .35, "두 그룹이 같은 .retry 를 읽어 실패가 불어난다 (prod 에서 잘못된 메시지 3건을 넣었을 때)", 14, "ink", bold=True)
for i, (n, t, fl, c) in enumerate([(3, "order.paid  3건", "pale", "ink"), (6, ".retry  6건", "sand", "ink"), (12, ".dlq  12건", "rose", "coral")]):
    yy = 4.08 + i * .42
    box(.6, yy, n * .55, .36, "", fl, shape="rect"); text(.75 + n * .55, yy, 3.0, .36, t, 14, c, bold=True, anchor="m")
text(9.3, 4.2, 3.4, 1.0, "DLQ 건수로 장애 크기를\n말하면 4배로 부풀려진다", 14, "coral", bold=True)
two("모든 토픽이 같지는 않다", "order.paid, payment.failed, ledger.posted 만 .retry 를 거친다. 나머지 둘은 환경 변수가 있어야 DLQ 로 간다.",
    "기본값이 안전하지 않다", "KAFKA_DLQ_ONLY_TOPICS 가 빠지면 order.created 와 inventory.released 의 실패를 로그와 숫자만 남기고 버린다.")

D.slide("같은 이벤트를 두 번 받아도 한 번만", "방법이 서비스마다 다르다. 공통점은 확인과 결과가 함께 커밋된다는 것이다.",
        COM + "idempotency/IdempotentConsumer.java, LedgerPostingService.java, AuditService.java, PaymentFailedConsumer.java",
        "동시에 온 중복은 기본키에서 앞 트랜잭션이 끝날 때까지 기다린다. 앞이 취소되면 뒤가 처리한다.")
table(1.9, [2.0, 3.6, 3.4, 3.1], [["서비스", "처음인지 보는 곳", "함께 커밋하는 것", "밖에 남는 것"],
                              ["정산", "processed_events 기본키", "분개, 줄, 투영, Outbox", "없음"],
                              ["감사", "audit_log 의 event_id", "감사 기록, 알림 기록", "알림 발송(모의)"],
                              ["재고 보상", "processed_events 기본키", "좌석 취소, Outbox", "Redis 카운터"]], .5, colors={(3, 3): "coral", (2, 3): "coral"})
code(.6, 4.35, 7.4, .95, COM + "idempotency/IdempotentConsumer.java", """
INSERT INTO processed_events(event_id, consumer, processed_at)
**VALUES (?, ?, now()) ON CONFLICT DO NOTHING**
== 1
""")
text(8.3, 4.2, 4.4, 1.1, "**1** 처음이다. 같은 트랜잭션에서 일한다\n**0** 이미 했다. 무시하고 넘어간다\n**예외** 둘 다 취소되고 다시 온다", 14)
two("Redis 는 롤백되지 않는다", "보상이 도중에 실패하면 DB 만 되돌아간다. 다시 실행해도 ZREM 과 상태 검사 덕분에 카운터는 한 번만 는다.",
    "단, 기록이 남아 있을 때만", "확정 해시는 10분이면 사라진다. 그 뒤 재처리가 도중에 실패하고 또 돌면 카운터가 두 번 늘 수 있다. 감시 작업이 다시 낮춘다.")

D.slide("장부가 스스로 지키는 것과 못 지키는 것", "차변과 대변은 커밋 순간에 DB 가 다시 센다. 오지 않은 이벤트는 알지 못한다.",
        SV + "settlement-ledger-service/src/main/resources/db/migration/V1__ledger_schema.sql, Journal.java, ReconciliationService.java, known-limitations 1",
        "매출을 금액 빼기 수수료로 구해 반올림 오차가 없다. 2026-12-23 에 장부에서 한 건이 빠졌는데 자체 대사는 일치라고 답했다. 주문 DB 와 대조하는 verify-invariants.sh 만 찾아냈다.")
text(.6, 1.85, 5.9, .35, "100,000원 주문의 분개 (수수료 3%)", 14, "ink", bold=True)
box(.6, 2.3, 2.8, 1.5, "차변 1100\n받을 돈\n100,000", "teal", "white", 14, True, shape="rect")
box(3.6, 2.3, 2.9, 1.05, "대변 4000 매출\n97,000", "mint", "ink", 14, True, shape="rect")
box(3.6, 3.35, 2.9, .45, "대변 4100 수수료 3,000", "gold", "ink", 14, True, shape="rect")
text(.6, 3.9, 5.9, .7, "매출은 금액에서 수수료를 빼서 구한다.\n칸의 높이는 금액에 비례하지 않는다", 14, "gray")
code(6.8, 2.2, 5.9, 2.35, SV + "settlement-ledger-service/src/main/resources/db/migration/V1__ledger_schema.sql", """
IF n < 2 OR d <> c
  OR d <> NEW.total_amount THEN
  RAISE EXCEPTION …
END IF;
…
CREATE CONSTRAINT TRIGGER trg_journal_balanced
**  AFTER INSERT ON journal_entry**
**  DEFERRABLE INITIALLY DEFERRED**
""")
table(4.75, [3.2, 8.9], [["막는다", "불균형 분개의 커밋 · 줄의 수정과 삭제 · 같은 주문의 두 번째 분개"]], .5)
two("트리거의 빈틈", "journal_entry 에 넣을 때만 센다. 이미 있는 분개에 줄을 더 넣으면 통과한다(재현함). 고치지 않았다.",
    "대사의 빈틈", "비교하는 두 표가 같은 이벤트에서 나온다. 이벤트가 유실되면 양쪽 다 비어 일치라고 답한다. 12-23 에 실제로 그랬다.")

D.slide("Kafka 를 건너도 같은 추적 번호로", "원인이 둘이라 하나만 고치면 여전히 끊겼다.",
        "TS-065 · 068 · 111, " + COM + "trace/TraceRestore.java, kafka/AgentKafkaTracingAutoConfiguration.java",
        "릴레이는 스케줄러 스레드에서 돌아 현재 스팬이 없다. outbox 행의 traceparent 를 되살려 그 안에서 보낸다. 표의 실험은 실제 앱 jar 와 javaagent 로 로컬에서 했고, 그 뒤 0.2.3 prod 의 Tempo 에서도 이어진 것을 확인했다.")
flow(1.9, .95, [("주문 요청\ntraceparent 를 행에 저장", "mint", "ink"), ("릴레이 스레드\n현재 스팬이 없다", "sand", "ink"), ("TraceRestore\n저장한 부모를 되살림", "mint", "ink"), ("Kafka 헤더\n원래 추적 번호", "teal", "white")])
table(3.1, [5.7, 3.2, 3.2], [["실험 (에이전트 부착)", "outbox publish", "order.paid publish"], ["고치기 전", "새 번호", "새 번호"],
                           ["부모 지정만 고침", "4bf724c8", "새 번호"], ["KafkaTemplate 관측도 끔", "4bf724c8", "4bf724c8"]], .45,
      colors={(1, 1): "coral", (1, 2): "coral", (2, 2): "coral", (2, 1): "teal", (3, 1): "teal", (3, 2): "teal"})
two("원인 1: 부모를 건네도 무시됐다", "Boot 4 가 OTel 의 저장소를 감싸면서, 명시한 부모가 에이전트에 닿지 않았다. 저장한 스팬을 현재 스팬으로 만들어 풀었다.",
    "원인 2: 관측 둘이 겹쳤다", "Spring 의 Kafka 관측이 에이전트가 읽는 문맥을 바꿔 놓았다. 에이전트가 붙으면 코드가 Spring 쪽을 끈다.", 5.1, 1.35)
text(.6, 6.55, 12.1, .35, "조용히 실패하는 기능이라, 기동할 때 어떤 길을 쓰는지 로그 한 줄을 남긴다", 14, "gray", bold=True)

# ───────────────────────── 입구와 자원
D.section("입구 · 자원")
D.slide("글자로 비교하면 뚫린다", "필터와 라우터가 같은 주소를 다르게 읽었다.",
        "TS-147, " + GW + "AdmissionTokenFilter.java", "주문이 끝까지 되는지는 확인하지 않았다. 재고 한도, 멱등키, 요청 제한은 그대로 적용된다. 토큰은 1회용이 아니고 로그인도 아니다(known-limitations 8).")
flow(2.1, 1.3, [("/api/orders;x=1\n토큰 없음", "pale", "ink"), ("라우터가 먼저 고른다\n;x=1 은 무시, 주문 라우트", "sand", "ink"), ("옛 필터는 글자를 비교\n주문이 아니니 통과", "rose", "coral"), ("주문 서비스에 도착\n토큰 검사 없이", "coral", "white")])
code(.6, 4.25, 12.1, 1.05, GW + "AdmissionTokenFilter.java", """
if (method == HttpMethod.GET || method == HttpMethod.HEAD || method == HttpMethod.OPTIONS) return false;
Route route = exchange.getAttribute(ServerWebExchangeUtils.GATEWAY_ROUTE_ATTR);
**if (route != null && ORDERS_ROUTE.equals(route.getId())) return true;**
""")
two("고친 기준", "라우터가 고른 결과로 판단한다. 주문 라우트에서 읽기가 아니면 모두 토큰을 요구한다. 배포 뒤 두 표기 모두 403 이다.",
    "검사 순서", "서명을 먼저 확인하고 내용은 그다음에 읽는다. 비교는 MessageDigest.isEqual 로 한다. 토큰은 본문의 eventId 와도 맞아야 한다.")

D.slide("성공한 주문이 차단기를 열었다", "실패 0건, 거절 28,469건. 3초가 넘은 성공을 고장으로 셌다.",
        "TS-135, " + GW + "GatewayConfig.java, docs/evidence/gate5-20261223/breaker-not-permitted.txt",
        "네 실행을 합친 값이다. 처음에는 재고 행 잠금, 다음에는 쿼터와 연결 수를 의심했다. 쿼터를 풀고 재자 109.8 / 120.1 TPS 로 오히려 낮았다. 192.7 / 238.8 은 스레드, HTTP 클라이언트, 비동기 커밋 등과 함께 바꾼 결과라 차단기만의 효과가 아니다.")
flow(1.9, .85, [("주문이 몰린다", "pale", "ink"), ("201 이지만 3초 초과", "sand", "ink"), ("느린 호출 80% 이상", "sand", "ink"), ("10초간 전부 503", "coral", "white"), ("한꺼번에 재시도", "rose", "coral")], gap=.35)
code(.6, 3.3, 7.4, 1.35, GW + "GatewayConfig.java", """
.slidingWindowSize(30)
.minimumNumberOfCalls(15)
**.slowCallDurationThreshold("orders".equals(id)**
**    ? Duration.ofSeconds(10) : Duration.ofSeconds(3))**
.slowCallRateThreshold(80)
""")
D.bars(8.4, 2.85, 4.3, 2.5, "초당 주문 수 (TPS)", ["고치기 전", "고친 뒤 1회", "고친 뒤 2회"], [138.9, 192.7, 238.8], ["coral", "teal", "teal"], "0.0", 260)
text(.6, 4.8, 7.4, .55, "동시 처리 한도(bulkhead)에 걸린 거절은 세지 않는다. 우리 쪽 사정이지 상대가 아프다는 증거가 아니다", 14, "gray")
two("가설 두 번이 틀렸다", "재고 행 잠금, 그다음 연결 수를 의심했다. 거절 횟수와 실패 횟수를 나란히 놓고서야 보였다.",
    "그래도 목표는 못 채웠다", "목표 500 TPS 에 미달이다. 다음 벽은 맥의 CPU 였다(유휴 0~2%, TS-140). 막대는 여러 수정을 함께 넣은 결과다.")

D.slide("동시 요청은 어디서 줄을 서나", "뒤로 갈수록 자리가 좁다. 좁은 곳을 넘친 요청은 앞에서 기다리거나 거절된다.",
        "infra/k8s/overlays/prod/kustomization.yaml, " + SV + "order-payment-service/src/main/resources/application.yml, docs/guide/expert/dba.md §2.4",
        "예약과 확정은 호출마다 읽기 2초로 최대 3회, 상태 조회는 2초, DB 연결 대기는 회당 최대 3초다. 최대 파드로 계산한 값이다. GatewayConfig 의 주석은 Tomcat 200 x 3파드 기준의 옛 계산이고, prod 는 bulkhead 200, Tomcat 48 로 덮어쓴다. 최대 파드 상태를 실제로 부하로 확인하지는 않았다.")
for i, (t, n, w, fl, d) in enumerate([("게이트웨이 동시 처리", "200 × 8파드 = 1,600", 12.1, "pale", ""), ("주문과 재고의 Tomcat 스레드", "각 48 × 8파드 = 384", 12.1 * 384 / 1600, "sand", "넘치면 연결이 기다린다"),
                                   ("주문과 재고의 DB 연결", "각 15 × 8파드 = 120", 12.1 * 120 / 1600, "teal", "3초 안에 못 얻으면 실패")]):
    yy = 1.85 + i * .7
    box(.6, yy, w, .58, "", fl, shape="rect")
    tx = .8 if i == 0 else .75 + w
    text(tx, yy, 11.5 - (tx - .6), .58, f"**{t}**  {n}" + (f"  ·  {d}" if d else ""), 14, "ink", anchor="m")
text(.6, 3.95, 12.1, .3, "막대 길이는 처리 수에 비례한다. 재고는 파드마다 Redis 연결 64개, 예약 잠금 대기 2초가 더 있다", 14, "gray")
table(4.35, [3.1, 3.0, 3.0, 3.0], [["시간 제한", "재고 호출", "주문 라우트", "게이트웨이 HTTP"], ["값", "2초 × 최대 3회", "20초", "25초"]], .42)
two("연결 예산", "서비스 롤의 한도는 배포 중 1파드를 더해 15 × 9 = 135 다. 다섯 서비스의 쓰기 풀을 합치면 328 이고, 서버 한도는 400 이다.",
    "안쪽이 늘 먼저 끝나지는 않는다", "예약, 확정, 상태 조회에 DB 연결 대기까지 겹치면 20초를 넘을 수 있다(계산). 게이트웨이가 끊어도 주문은 계속 실행되고, 그동안의 재시도는 409 REQUEST_IN_PROGRESS 를 받는다.", 5.35, 1.55)

D.slide("힙을 줄여서 살렸다", "컨테이너 한도는 힙이 아니라 프로세스 전체에 걸린다.",
        "TS-124 · 126 · 148, infra/k8s/overlays/prod/kustomization.yaml, infra/k8s/base/kustomization.yaml, " + SV + "Dockerfile.template",
        "감사 서비스는 죽기 직전 컨테이너 763Mi, 힙 확보량 450~462Mi 였다. 배포 뒤 힙 상한 384Mi 는 확인했지만 부하를 길게 이어 준 상태의 메모리는 아직 보지 못했다.")
K = 9.0 / 1024
for i, (t, lim, heap, note) in enumerate([("감사 · 고치기 전", 768, 576, "OOMKilled 2회"), ("감사 · 장부 · 지금", 768, 384, "힙 50%"), ("게이트웨이", 1024, 563, "힙 55%"), ("주문 · 재고", 1024, 768, "힙 75%")]):
    yy = 1.9 + i * .72
    text(.6, yy, 2.4, .56, t, 14, "coral" if i == 0 else "ink", bold=True, anchor="m")
    box(3.1, yy, heap * K, .56, f"힙 {heap}Mi", "coral" if i == 0 else "teal", "white", 14, True, shape="rect")
    box(3.1 + heap * K, yy, (lim - heap) * K, .56, f"나머지 {lim - heap}Mi", "sand", "ink", 14, True, shape="rect")
    if lim == 768:
        text(3.25 + lim * K, yy, 2.3, .56, note, 14, "coral" if i == 0 else "gray", bold=True, anchor="m")
text(.6, 4.8, 12.1, .6, "막대 길이는 메모리에 비례한다. 감사 서비스의 나머지는 실제로 약 300Mi 를 썼다.\n게이트웨이는 직접 버퍼 128m 와 코드 캐시 96m 에도 상한을 두었다", 14, "gray")
two("설정이 조용히 무시된 적이 있다", "이미지의 JDK_JAVA_OPTIONS 는 JAVA_TOOL_OPTIONS 뒤에 붙는다. 이미지의 75% 가 매니페스트의 55% 를 이겼다.",
    "아직 불안한 줄", "주문과 재고는 힙이 끝까지 차면 나머지가 256Mi 뿐이다. 최고 625Mi 까지 봤고 죽은 기록은 찾지 못했다. 여유가 증명된 것은 아니다.")

# ───────────────────────── 디버깅 기록
D.section("디버깅 기록")


def case(title, lead, src, symptom, wrong, evidence, fix, notes=""):
    """증상 → 틀린 가설 → 증거 → 수정. 네 칸의 자리와 색이 모든 이야기에서 같다."""
    D.slide(title, lead, src, notes)
    prev = None
    for i, (t, b, fl, c) in enumerate((("증상", symptom, "rose", "coral"), ("먼저 의심한 것", wrong, "pale", "gray"), ("증거", evidence, "sand", "ink"), ("고친 것", fix, "mint", "teal"))):
        s = box(.6 + i * 3.1, 1.85, 2.8, 1.5, "", fl)
        text(.75 + i * 3.1, 1.95, 2.5, .35, t, 16, c, bold=True)
        text(.75 + i * 3.1, 2.33, 2.5, .98, b, 14)
        if prev:
            link(prev, 3, s, 1)
        prev = s


case("기록 1. 좌석 344개가 되살아났다", "Redis 의 쓰기 담당(master)이 바뀌었는데 서비스는 옛 담당에게 계속 썼다.",
     "TS-101, " + INV + "SentinelSwitchGuard.java, RedisFailoverFollowIT.java",
     "Redis 를 멈추는 시험 뒤 카운터가 0 이 아니라 344 다. 판매는 600 으로 정확하다", "카운터를 고치는 감시 작업이 꺼져 있어서라고 봤다", "승격은 1.7초인데 연결은 안 끊겼다. 살아남은 확정 256 + 344 = 600", "0.1초마다 master 를 묻고, 바뀌면 옛 master의 연결을 끊는다",
     "Lettuce 는 연결을 열 때만 Sentinel 에게 묻는다. ReadFrom.UPSTREAM 도 시험했지만 4,564 ms 라 쓰지 않았다. 표는 로컬 컨테이너 재현이다. 뒤에 min-replicas-to-write 를 더해 옛 master이 약 10초 뒤 스스로 쓰기를 거절한다(TS-123).")
D.bars(.6, 3.5, 5.9, 3.4, "승격 뒤 옛 master 에게 간 예약 (건, 로컬 재현)", ["그대로", "Lettuce 설정", "연결 끊기"], [326, 143, 7], ["coral", "gold", "teal"], "0", 340)
box(6.8, 3.6, 5.9, 1.75, "**DB 상한이 막았나? 이 실행은 증거가 아니다**\n상한에 걸린 요청이 0건이었다. 부하가 600건에서 끝났다. 상한이 막은 증거는 0.2.0 의 거절 28건과 29건이다. 상한이 없던 0.1.x 는 814석을 팔았다(214석 초과)", "mint", "ink", 14, align="l", pad=.2)
box(6.8, 5.5, 5.9, 1.35, "**남은 바닥**\n두 번 확인하는 약 0.2초 동안의 쓰기는 여전히 사라질 수 있다. 비동기 복제라 0 으로 만들지 못했다", "sand", "ink", 14, align="l", pad=.2)

case("기록 2. 서로를 기다린 확정 두 개", "LIMIT 1 이라고 한 줄만 잠그는 것이 아니었다.",
     "TS-112, " + INV + "StockBuckets.java (waitForOne), InventoryConcurrencyIT.java",
     "동시 확정 시험이 가끔 실패한다. deadlock detected (40P01)", "잠금을 쥐지 않고 하나만 기다리니 교착은 없다고 문서에 적어 두었다", "같은 시험을 40번 돌리자 6번 실패했다. 재검사에서 탈락한 행의 잠금이 남아 있었다", "잠금 없이 고르고, UPDATE 한 문장으로 한 줄만 기다린다. 40번 중 0번",
     "실행 계획에서 LockRows 가 Limit 아래에 있다. 시험은 PostgreSQL 의 교착 횟수가 늘지 않았는지를 직접 본다. 재시도가 원인을 가리지 못하게 하려는 것이다.")
code(.6, 4.0, 7.0, 1.5, INV + "StockBuckets.java", """
UPDATE inventory_bucket SET sold = sold + ?, updated_at = now()
WHERE event_id = ? AND sku = ? AND bucket_no = ?
**  AND capacity - sold >= ?**
RETURNING bucket_no
""")
text(7.9, 3.65, 4.8, .35, "고치기 전의 순환", 14, "ink", bold=True)
p1 = box(7.9, 4.05, 1.9, .75, "확정 A", "pale", "ink", 14, True); p2 = box(10.8, 4.05, 1.9, .75, "4번 버킷", "sand", "ink", 14, True)
p3 = box(7.9, 5.3, 1.9, .75, "6번 버킷", "sand", "ink", 14, True); p4 = box(10.8, 5.3, 1.9, .75, "확정 B", "pale", "ink", 14, True)
link(p2, 1, p1, 3, "teal"); link(p1, 2, p3, 0, "coral"); link(p3, 3, p4, 1, "teal"); link(p4, 0, p2, 2, "coral")
text(7.9, 6.2, 4.8, .6, "초록: 버킷을 쥔 쪽으로\n빨강: 기다리는 버킷으로", 14, "gray", "c")
text(.6, 5.75, 7.0, .9, "**남은 것** 1단계의 SKIP LOCKED 도 탈락한 행을 쥘 수 있어 이론상 순환이 남는다. 그래서 40P01 은 3회까지 시도한다(재시도 2회)", 14)

case("기록 3. 1 ms 틈에서 좌석이 하나 늘었다", "가끔 실패하는 테스트를 다시 돌리지 않고 파 보니 진짜 버그였다.",
     "TS-101 후속 2, " + INV + "ExpirySweeper.java, InventoryConcurrencyIT.java",
     "테스트가 한 번 실패했다. expected 4 but was 5", "적어 둔 틀린 가설은 없다. 다시 돌려 통과하면 넘기기 쉬운 실패였다", "틱의 모든 시점에 예약을 끼워 넣어 300번 돌리자 10번, 11번 실패했다", "만료 목록을 한 번만 읽고, DB 에 물어본 것만 돌려준다. 300번 중 0번",
     "팔린 예약의 확정 표시가 페일오버로 사라지면 새 master에는 만료 대기 중인 예약으로 보인다. DB 확인 없이 돌려주면 팔린 좌석을 또 판다.")
text(.6, 3.65, 5.9, .35, "고치기 전: Redis 를 두 번 읽었다", 14, "coral", bold=True)
flow(4.05, .95, [("만료 읽기", "pale", "ink"), ("DB 확인", "pale", "ink"), ("만료된 것 전부 복원", "coral", "white")], x=.6, w=5.9, gap=.3)
text(.6, 5.15, 5.9, .65, "둘째와 셋째 사이에 새로 만료된 예약은\n확인을 건너뛴다", 14)
text(6.8, 3.65, 5.9, .35, "고친 뒤: 한 번 읽은 목록만 쓴다", 14, "teal", bold=True)
flow(4.05, .95, [("만료 읽기", "pale", "ink"), ("DB 확인", "pale", "ink"), ("확인한 것만 복원", "teal", "white")], x=6.8, w=5.9, gap=.3)
text(6.8, 5.15, 5.9, .65, "나중에 나타난 예약은 1초 뒤 다음 차례가 본다.\n스크립트도 넘겨받은 항목만 돌려준다", 14)
box(.6, 6.05, 12.1, .75, "드물게 실패하는 테스트는 확률을 높이는 테스트로 바꿔서 원인을 찾았다. 단언은 바꾸지 않았다", "ink", "white", 14, True)

case("기록 4. 주문이 갑자기 0 에 가까워졌다", "DB 도 Redis 도 살아 있었다. 메모리가 꽉 차 쓰기만 거절했다.",
     "TS-139, " + INV + "ReservationService.java, application.yml",
     "초당 270~345건이던 쓰기가 멎고 주문 4,808건이 환불됐다", "로그에는 Redisson 의 해독 오류뿐이라 원인이 드러나지 않았다", "Redis 의 errorstat_OOM. 확정 예약을 24시간 두어 약 47만 건에서 400 MB 가 찼다", "보관을 10분으로. 만료 뒤에는 PostgreSQL 을 본다. 메모리 경보도 추가",
     "5회 연속 시험 뒤 29.7MB 였다. DLQ 92건을 다시 넣자 좌석 불일치가 57 에서 0 이 됐다. 처리량은 기록된 시험의 값이고 현재 배포본의 값이 아니다.")
text(.6, 3.65, 12.1, .35, "고친 코드에서 결함이 두 번 더 나왔다", 16, "ink", bold=True)
for i, (v, t, b, fl, c) in enumerate([("0.2.12", "보관 10분", "남은 결함: 10분 뒤 같은 주문이 재시도하면 좌석을 하나 더 뺀다", "rose", "coral"), ("0.2.13", "예약 전에 DB 를 본다", "남은 결함: DB 저장이 실패하면 유일한 증거가 10분 뒤 사라진다", "sand", "ink"), ("0.2.14", "DB 저장 뒤에만 10분", "해결: 그 전에는 24시간 둔다. 두 경우 모두 테스트가 있다", "mint", "teal")]):
    X = .6 + i * 4.1
    box(X, 4.1, 3.9, 1.65, "", fl); text(X + .2, 4.22, 3.5, .35, f"{v}  {t}", 16, c, bold=True); text(X + .2, 4.68, 3.5, .95, b, 14)
    if i:
        arrow(X - .2, 4.92, X, 4.92)
box(.6, 5.95, 12.1, .8, "수명을 줄이는 변경은 그 데이터에 기대던 코드를 모두 찾는 일이다. 둘째 결함은 병합 전에, 셋째는 독립 검증에서 나왔다", "ink", "white", 14, True)

case("기록 5. 캐시를 넣었는데 그대로였다", "내 노트북의 응답은 15 KB, 운영의 응답은 376 B 였다.",
     "TS-129, docs/reports/debates/ts129-round2-decision.md, sre/reports/ts129-dev-ab-20261206/",
     "503 이 7.04% 에서 13.84% 로 늘었다. 요청당 CPU 는 약 1.2 ms 그대로다", "JSON 변환이 비싸다고 보고 파드 안에 캐시를 넣었다. 적중률은 97% 였다", "운영 응답은 376 B 라 변환할 것이 거의 없다. 측정 조건이 달랐다", "하나씩 끄며 비교해 추적 에이전트 비용을 찾았다. 카탈로그는 OTel 만 남겼다",
     "기준은 잡음을 넘고 15% 이상 줄 것이었다. 카탈로그는 OTel 만 남기면 31.9% 줄었고, 게이트웨이는 9.4% 로 기준에 못 미쳤다. prod 의 개선은 용량과 연결 변경과 섞여 있다.")
D.bars(.6, 3.5, 7.0, 3.4, "카탈로그의 요청당 CPU 감소 (%, dev 비교 시험)", ["에이전트\n모두 끔", "OTel 만\n남김", "표본 5%\n로 낮춤"], [40.5, 31.9, 3.5], ["teal", "teal", "gold"], '0.0"%"', 44)
ax = [b for b in D.s.shapes if b.height < 20000 and b.width > 6000000][-1].top / 914400   # 그래프의 바닥선
hline(.6, 7.6, ax - (ax - 4.32) * 15 / 44, "coral")
text(5.4, ax - (ax - 4.32) * 15 / 44 - .3, 2.2, .28, "채택 기준 15%", 14, "coral", "r", True)
box(7.9, 3.65, 4.8, 1.45, "**배운 것**\n가설을 세우면 운영의 입력 크기부터 재 본다", "mint", "ink", 14, align="l", pad=.2)
box(7.9, 5.3, 4.8, 1.5, "**과장하지 않기**\n게이트웨이에서는 Scouter 만 뺀 효과가 기준에 못 미쳤다. 그래도 함께 뺐다", "sand", "ink", 14, align="l", pad=.2)

# ───────────────────────── 시험과 한계
D.section("시험 · 한계")
D.slide("죽는 순간을 어떻게 시험하나", "Exception 이 아니라 Error 를 던진다. 모든 catch 를 지나쳐 파드가 죽은 것과 같은 상태가 남는다.",
        SV + "order-payment-service/src/test/java/com/devops/ticketing/order/OrderIdempotencyIT.java, docs/evidence/tx-gaps-20261223/, sre/scripts/verify-invariants.sh",
        "실제 PostgreSQL 컨테이너를 쓰고 재고 서비스와 결제기는 스텁이다. 시간은 기다리지 않고 DB 의 시각을 옛날로 바꾼다. TS-146 의 새 시험 10개 중 9개가 옛 코드에서 실패했다.")
code(.6, 2.15, 7.6, 1.85, SV + "order-payment-service/src/test/java/com/devops/ticketing/order/OrderIdempotencyIT.java", """
**static class Crash extends Error {}**
…
afterCharge = () -> { throw new Crash(); };
…
jdbc.update("UPDATE idempotency_keys
  SET locked_at = now() - interval '61 seconds'");
""")
text(8.5, 1.85, 4.2, .35, "네 겹으로 본다", 14, "ink", bold=True)
for i, (t, b, fl) in enumerate([("단위", "분개 계산, 토큰, 라우팅", "pale"), ("컨테이너", "실제 PG · Redis · Kafka", "mint"), ("불변식", "저장소끼리 대조", "sand"), ("장애 주입", "클러스터에서 강제 종료", "rose")]):
    box(8.5, 2.25 + i * .46, 1.4, .42, t, fl, "ink", 14, True); text(10.05, 2.25 + i * .46, 2.65, .42, b, 14, anchor="m")
table(4.2, [5.1, 7.0], [["시험하지 않은 것", "왜 문제인가"], ["서비스 여러 개를 잇는 자동 시험", "주문과 재고 사이의 약속은 스텁과 클러스터 시험에 기댄다"],
                      ["동시 커밋 중의 DB 강제 종료", "유실 0 은 한 번에 1건씩 보낸 시험의 결과다"], ["실제 결제사의 시간 초과와 취소", "모의 결제기는 결과를 메모리에 둔다"], ["최대 파드에서 DB 페일오버", "롤 연결 한도를 넘을 수 있다고 추정만 했다"]], .4)
box(.6, 6.35, 12.1, .45, "이름부터 읽는다: chargedThenCrashed_holdGoneAndSoldOut_theRetryRefunds = 상황과 기대", "ink", "white", 14, True)

D.slide("아직 열려 있는 빈틈", "코드를 읽거나 재현해서 찾았고, 아직 고치지 않았다. 기여한다면 여기부터.",
        "docs/guide/expert/transactions.md §6, docs/known-limitations.md, docs/guide/expert/dba.md §6, docs/open-issues.md",
        "끝의 두 줄은 open-issues 21번과 22번이다. 둘 다 초과판매 방향은 아니고 그 손님이 환불된다. 주석도 낡는다: GatewayConfig 의 계산 주석은 Tomcat 200 기준이지만 prod 는 48 이다. 첫 줄은 재고 쪽만 재현했다. 주문 서비스가 이 상태로 확정을 부르는 순서가 실제로 생기는지는 확인하지 못했다.")
table(1.85, [4.5, 4.6, 3.0], [["빈틈", "고치는 방향", "확인"],
                             ["풀린 예약을 확정해도 200 을 준다", "충돌한 행의 상태를 본다", "재고 쪽만 재현"],
                             ["같은 예약 번호에 수량을 바꿔도 옛 예약", "Lua 와 DB 양쪽에서 수량을 비교", "재현"],
                             ["기존 분개에 줄을 더해도 통과", "줄을 넣을 때도 합계를 센다", "재현"],
                             ["대사가 빠진 이벤트를 못 본다", "주문 DB 의 주문 번호와 대조", "12-23 실제 발생"],
                             ["discard() 가 소유자를 보지 않는다", "점유에 소유자 토큰을 둔다", "코드 분석"],
                             ["outbox 와 processed_events 가 커진다", "보관 기간을 정해 묶음 삭제", "정리 코드 없음"],
                             ["DB 의 문장 · 잠금 시간 제한이 없다", "롤마다 정하고 노드 단절로 시험", "설정 없음"],
                             ["재시도 토픽을 두 그룹이 함께 읽는다", "그룹마다 .retry 를 나눈다", "실측"],
                             ["만료 회수가 파드 시계를 따른다", "sweep.lua 에서 Redis 시각과 다시 비교", "코드 분석, 재현 안 함"],
                             ["엇갈린 확정 둘에 카운터를 잘못 올린다", "진행 중인 확정을 세어 뺀다", "코드 분석, 재현 안 함"]], .45)

D.slide("읽는 순서와 파일 지도", "한 번에 하나씩, 위에서 아래로. 테스트를 옆에 띄워 두면 빠르다.",
        "services/ (줄 수는 2026-12-24 기준)")
table(1.85, [.6, 5.2, 1.0, 5.3], [["", "파일", "줄", "여기서 볼 것"],
                                ["1", "order/OrderService.java", "437", "execute, finish, abandon, existing"],
                                ["2", "order/IdempotencyStore.java", "95", "claim 의 INSERT 와 비교 갱신"],
                                ["3", "inventory/ReservationService.java", "394", "confirm 의 Redis → DB 순서, compensate"],
                                ["4", "resources/lua/*.lua (7개)", "131", "reserve, confirm, rebuild 순서로"],
                                ["5", "inventory/StockBuckets.java", "142", "allocate 의 세 단계"],
                                ["6", "common/outbox/OutboxRelay.java", "139", "relayBatch 의 잠금과 표시"],
                                ["7", "ledger/V1__ledger_schema.sql", "150", "지연 트리거와 추가 전용 트리거"],
                                ["8", "gateway/GatewayConfig.java", "81", "차단기, 시간 제한, 동시 처리"]], .43)
box(.6, 5.9, 5.9, .95, "**돌려 보기** (services/ 에서, Docker 필요)\n./gradlew :order-payment-service:integrationTest", "mint", "ink", 14, align="l", pad=.2)
box(6.8, 5.9, 5.9, .95, "**더 읽기** docs/guide/expert/transactions.md\n실패 기록은 docs/troubleshooting/README.md", "sand", "ink", 14, align="l", pad=.2)
END = D.n

# 2쪽: 질문과 쪽 번호
titles = {}
for n, sl in enumerate(D.p.slides, 1):
    titles[sl.shapes.title.text_frame.text] = n


def at(word):
    hit = [n for t, n in titles.items() if word in t]
    assert len(hit) == 1, (word, hit)
    return str(hit[0])


D.s, D.im, D.d, D.n = MAP_AT
D.dark = False
table(1.85, [5.6, 5.5, 1.0], [["질문", "먼저 열 파일", "쪽"],
                            ["돈만 나가고 주문이 없는 순간은?", "OrderService.execute · abandon", at("일곱 지점")],
                            ["두 실행이 겹치면 누가 이기나?", "OrderService.finish, IdempotencyStore.claim", at("60초 뒤")],
                            ["Redis 가 틀려도 초과판매가 없는 이유는?", "StockBuckets, V3__stock_buckets.sql", at("버킷 고르기")],
                            ["이벤트가 두 번 가거나 사라지는 곳은?", "OutboxRelay, RetryDlqSupport", at("릴레이")],
                            ["장부가 맞다는 말을 어디까지 믿나?", "V1__ledger_schema.sql, ReconciliationService", at("장부가")],
                            ["느려진 원인을 어떻게 찾았나?", "GatewayConfig, TS-135", at("차단기를")],
                            ["틀린 가설은 무엇이었나?", "트러블슈팅 기록 5건", at("기록 1")],
                            ["아직 고치지 않은 것은?", "expert/transactions.md §6", at("빈틈")]], .52)
D.n = END

D.save(OUT, sys.argv[1] if len(sys.argv) > 1 else None)
print(f"{OUT.name}: 슬라이드 {END}장, 문제 {len(PROBLEMS)}건")
for p in PROBLEMS:
    print("  -", p)
sys.exit(1 if PROBLEMS else 0)
