#!/usr/bin/env python3
"""보안 심화 덱. 독자: 이 프로젝트의 방어를 코드와 정책까지 파고드는 보안·DevSecOps 엔지니어.

    python3 portfolio/story/decks/deep_security.py [미리보기 PNG 폴더]

고친 결함은 설계 수준으로만 적는다. 비밀값과 우회 표기는 싣지 않는다.
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from deckkit import PROBLEMS, Deck  # noqa: E402

OUT = HERE / "DEVOPS_deep_security.pptx"
D = Deck("보안 심화: 무엇을 막고 무엇이 열려 있나")
flow, cards, table, box, text, link, arrow, icon, bars = D.flow, D.cards, D.table, D.box, D.text, D.link, D.arrow, D.icon, D.bars
S = D.slide
GUIDE = "docs/guide/expert/security.md"


def head(x, y, w, t, c="ink"):
    text(x, y, w, .34, t, 16, c, bold=True)


def code(x, y, w, h, body, pt=14):
    """저장소에서 옮긴 짧은 발췌. 들여쓰기가 사라지지 않게 줄 앞 공백을 붙임 공백으로 바꾼다."""
    ls = []
    for ln in body.strip("\n").split("\n"):
        n = len(ln) - len(ln.lstrip(" "))
        ls.append("\u00a0" * (n * 2) + ln.lstrip(" "))
    box(x, y, w, h, "\n".join(ls), "pale", "ink", pt, align="l", anchor="m", pad=.2)


def note(x, y, w, h, t, b, fill="sand", c="ink"):
    box(x, y, w, h, "", fill)
    text(x + .2, y + .12, w - .4, .32, t, 14, c, bold=True)
    text(x + .2, y + .48, w - .4, h - .55, b, 14)


# ───────────────────────── 1 전체
D.section("1 전체")
S("보안 심화: 무엇을 막고 무엇이 열려 있나", dark=True, notes="클러스터는 이 덱을 만들 때 꺼져 있었다. 저장소의 코드·정책과 남은 실행 기록으로 썼다.")
text(.8, 3.2, 11.6, .9, "코드, 정책, 스캔 결과로 확인하는 방어와 빈틈", 20, "white")
text(.8, 5.7, 11.6, .7, "독자: 보안 · DevSecOps 엔지니어\n앱 내부는 deep_backend, 클러스터 내부는 deep_infra 덱에 있다", 14, "white")

S("결론: 망은 단단하고, 앱에는 로그인이 없다", "가장 급한 빈틈은 정상 연결로 들어오는 요청이다. 전송 암호화를 더해도 막히지 않는다.", f"{GUIDE} §1·§6, docs/open-issues.md 13번",
  "순위는 문서 작성자의 판단이다. 외부에서 바로 닿는지, 돈과 개인정보에 닿는지를 먼저 봤다.")
cards(1.95, 2.25, [("망 · 단단함", "두 네임스페이스 모두\n양방향 기본 차단\n차단을 Hubble 로 확인", "mint", "teal"),
                   ("배포 · 보통", "취약점 검사와 정책 거부\n서명과 레지스트리 인증은\n없음", "sand", "ink"),
                   ("비밀값 · 보통", "무작위 값을 K8s Secret 에\nVault 는 시연까지만\n자동 교체 없음", "sand", "ink"),
                   ("앱 · 약함", "사용자 로그인 없음\n주문·장부 조회가\n인증 없이 열림", "rose", "coral")])
head(.6, 4.5, 12.1, "먼저 고칠 세 가지")
flow(4.95, 1.25, [("1. 장부 대사 조회\n바깥 경로에서 제거", "coral", "white"), ("2. 사용자 인증\n주문의 소유자 확인", "coral", "white"), ("3. 토큰 검사 우회\n고쳐서 배포함 (0.2.13)", "teal", "white")])
text(.6, 6.4, 12.1, .4, "3번은 주문 서비스의 토큰 재검증과 Nginx 의 비정규 경로 거부가 남았다.", 14, "gray")

S("신뢰 경계 다섯 곳", "요청이 경계를 넘을 때마다 무엇으로 확인하는지 본다. 붉은 선은 평문이거나 확인이 약한 곳이다.", f"{GUIDE} §2·§3.7", "B3 에서 PostgreSQL 과 Redis 는 비밀번호를 쓰고 Kafka 9092 는 인증이 없다. Sentinel 에도 인증이 없다.")
b = [box(x, 2.2, w, 1.35, t, f, c, 14, True) for x, w, t, f, c in [(.6, 1.6, "손님\n로그인 없음", "ink", "white"), (3.4, 2.1, "게이트웨이\nNginx + Spring", "mint", "ink"), (6.7, 2.0, "서비스 6개", "mint", "ink"), (9.9, 2.8, "저장소\nPG · Redis · Kafka", "mint", "ink")]]
for i, (n, c) in enumerate([("B1", "gold"), ("B2", "coral"), ("B3", "coral")]):
    link(b[i], 3, b[i + 1], 1, c)
    text(b[i].x + b[i].w, 2.45, b[i + 1].x - b[i].x - b[i].w, .3, n, 14, "ink", "c", True)
p = box(9.9, 4.35, 2.8, 1.0, "platform\n백업 · 로그 · 이미지", "sand", "ink", 14, True)
o = box(5.0, 4.35, 2.8, 1.0, "운영자 맥\n관리자 자격 · Vault 키", "ink", "white", 14, True)
link(b[3], 2, p, 0, "coral"); text(11.42, 3.8, .6, .3, "B4", 14, "ink", bold=True)
link(o, 3, p, 1, "coral"); text(8.5, 4.5, .7, .3, "B5", 14, "ink", "c", True)
for i, (n, t) in enumerate([("B1", "TLS 1.2/1.3 문과 평문 문이 함께 열림"), ("B2", "평문 HTTP, 서비스 신원 확인 없음"), ("B3", "비밀번호, Kafka 는 인증 없음"), ("B4", "평문 HTTP, 백업 암호화 없음"), ("B5", "파일 하나로 관리자 권한")]):
    X, Y = (.6, 5.65 + i * .42) if i < 3 else (6.8, 5.65 + (i - 3) * .42)
    text(X, Y, 5.9, .34, f"**{n}**  {t}", 14)

S("위협별로 있는 통제와 남은 빈틈", "STRIDE 여섯 갈래로 나눴다. 오른쪽 칸이 실제로 할 일이다.", f"{GUIDE} §2")
table(1.85, [1.7, 4.6, 5.8], [["위협", "있는 통제", "남은 빈틈"],
    ["위장", "입장 토큰 서명, 전달 IP 덮어쓰기", "로그인 없음. userId 는 손님이 적어 보낸 값"],
    ["변조", "서버의 금액 대조, DB 제약 조건", "Kafka 와 레지스트리에 인증이 없고 이미지 서명 없음"],
    ["부인", "감사 기록, 복식 장부, 접근 로그", "로그인이 없어 기록이 사람을 가리키지 못함"],
    ["정보 노출", "네트워크 정책, 관리 포트 분리", "인증 없는 조회 2종, 로그에 남는 ticketId"],
    ["서비스 거부", "두 겹 요청 제한, 차단기, 자원 쿼터", "IP 를 나눈 요청에 약함. Redis 장애 때 한 겹이 열림"],
    ["권한 상승", "비루트, 권한 모두 제거, 입장 통제", "비루트는 매니페스트의 약속일 뿐 강제하지 않음"]], .69, colors={(r, 2): "coral" for r in range(1, 7)})

# ───────────────────────── 2 앞문
D.section("2 앞문")
S("입장 토큰: 서명을 먼저 보고 내용을 읽는다", "대기열이 발급하고 게이트웨이가 검사한다. 유효 시간은 5분이다.", "services/common/.../security/AdmissionToken.java, queue-service application.yml",
  "HMAC-SHA256 을 인코딩된 내용에 건다. 토큰 안에서 알고리즘을 고르지 않으므로 JWT 의 alg 혼동이 없다. 키가 없으면 k8s 프로필은 기동하지 않는다.")
head(.6, 1.9, 5.7, "검사 순서")
ys = [("1. 모양", "점 하나로 나뉜 두 조각인가"), ("2. 서명", "HMAC 이 맞나 (걸리는 시간이 같은 비교)"), ("3. 만료", "5분이 지나지 않았나"), ("4. 공연", "주문 본문의 공연과 같은가")]
for i, (t, d) in enumerate(ys):
    y = 2.4 + i * .82
    box(.6, y, 1.4, .64, t, "teal", "white", 14, True)
    box(2.1, y, 4.2, .64, d, "mint", "ink", 14, align="l", pad=.15)
    if i < 3:
        arrow(1.3, y + .64, 1.3, y + .82, "teal")
box(.6, 5.8, 5.7, .75, "하나라도 틀리면 403. 주문 서비스에 닿지 않는다", "coral", "white", 14, True)
head(6.8, 1.9, 5.9, "AdmissionToken.verify 발췌")
code(6.8, 2.4, 5.9, 2.75, """
// signature first: never parse attacker-controlled
// payload before authenticating it
if (!MessageDigest.isEqual(hmac(secret, payloadB64), givenSig))
    return new Verification(Status.BAD_SIGNATURE, null);
Claims claims = parse(new String(json, UTF_8));
...
if (clock.instant().getEpochSecond() >= claims.exp())
    return new Verification(Status.EXPIRED, claims);
if (!expectedEventId.equals(claims.eventId()))
    return new Verification(Status.EVENT_MISMATCH, claims);
""", 13)
text(6.8, 5.17, 5.9, .28, "중괄호, 널 검사, 긴 이름을 줄였다", 12, "gray")
note(6.8, 5.5, 5.9, 1.05, "좋은 점", "서명이 틀린 내용은 해석하지 않는다. 키는 Secret 에서 받고, 없으면 게이트웨이가 뜨지 않는다.", "mint", "teal")

S("토큰은 '줄을 섰다'만 증명한다", "로그인이 아니다. 담긴 값은 공연, 티켓 번호, 만료 시각뿐이다.", f"{GUIDE} §3.1, docs/known-limitations.md 8, queue-service lua/admit.lua·enter.lua",
  "티켓 번호는 토큰을 받는 자격이다. 상태 조회가 쿼리 문자열로 받으므로 Nginx 접근 로그에 남는다.")
head(.6, 1.9, 4.5, "증명하는 것", "teal")
for i, t in enumerate(["대기열을 통과했다", "이 공연의 입장이다", "발급한 지 5분이 안 됐다"]):
    box(.6, 2.4 + i * .85, 4.5, .68, t, "mint", "ink", 16, True)
head(5.6, 1.9, 7.1, "증명하지 못하는 것", "coral")
table(2.4, [2.4, 4.7], [["빈틈", "결과"], ["누구인가", "이름을 바꿔 여러 번 설 수 있고, 남의 userId 를 대면 그 사람의 자리를 받는다"], ["한 번만 쓰였나", "입장 한 번으로 여러 번 주문할 수 있다"], ["언제 입장했나", "입장이 이어지면 6시간 자격이 계속 늘어난다"], ["로그에 남나", "티켓 번호가 로그에 남아 읽는 사람이 쓸 수 있다"], ["키를 바꿀 수 있나", "키 번호가 없어 바꾸면 모든 토큰이 무효가 된다"]], .63, x=5.6)
note(.6, 5.15, 4.5, 1.45, "그래도 남는 방어", "좌석 상한은 DB 가, 중복 결제는 멱등키가, 금액은 서버가 따로 막는다.", "pale")
text(5.6, 6.3, 7.1, .4, "고칠 방향: 주문 때 티켓 사용을 한 번만 기록하고 다시 쓰면 거절한다", 14, "gray", bold=True)

S("사건 TS-147: 토큰 검사를 건너뛴 주문 요청", "판정하는 곳과 길을 정하는 곳이 같은 경로를 다르게 읽었다.", "docs/troubleshooting/README.md TS-147, docs/evidence/deploy-20261223-night/",
  "실행 순서는 그대로이고 판정 기준만 바뀌었다. 8가지 중 라우트에 맞지 않는 표기 3가지는 고친 뒤에도 404 다. 재현 방법은 싣지 않는다. 주문이 끝까지 완료되는지는 확인하지 않았다. 재고 한도, 멱등키, 요청 제한은 우회 중에도 그대로 적용된다.")
head(.6, 1.9, 6, "고치기 전 (게이트웨이 0.2.12 까지)", "coral")
flow(2.35, 1.05, [("표기를 바꾼\n주문 요청", "pale", "ink"), ("필터: 글자가 달라\n'주문이 아님'", "rose", "coral"), ("라우터: 뜻이 같아\n'주문이 맞음'", "rose", "coral"), ("주문 서비스까지\n도달 (400)", "coral", "white")])
head(.6, 3.7, 6, "고친 뒤 (0.2.13)", "teal")
flow(4.15, 1.05, [("같은 요청", "pale", "ink"), ("라우터: 주문 길로\n정함 (route id)", "mint", "ink"), ("필터: 그 route id 를\n읽어 판정", "mint", "ink"), ("토큰 없음\n403", "teal", "white")])
cards(5.5, 1.35, [("찾은 방법", "검토 에이전트가 로컬에서 재현", "pale", "ink"), ("영향", "줄을 서지 않고 주문을 시도", "pale", "ink"), ("확인", "표기 8가지 중 뚫리던 둘이\n400 → 403 (prod)", "pale", "ink")], head=16)

S("고친 코드: 글자가 아니라 결과로 판정한다", "주문 길로 가는 요청 중 읽기가 아닌 것은 모두 토큰을 요구한다.", "services/edge-gateway/.../AdmissionTokenFilter.java, AdmissionTokenFilterTest.java",
  "단위 시험과 실제 라우트를 거치는 통합 시험이 모두 고치기 전 코드에서 실패하고 고친 뒤 통과했다(TS-147).")
code(.6, 1.95, 7.3, 3.2, """
static boolean guarded(ServerWebExchange exchange) {
    HttpMethod method = exchange.getRequest().getMethod();
    if (method == GET || method == HEAD || method == OPTIONS) return false;
    Route route = exchange.getAttribute(GATEWAY_ROUTE_ATTR);
    if (route != null && ORDERS_ROUTE.equals(route.getId())) return true;
    // 예비 판정: 해석이 끝난 경로 조각으로 비교
    List<String> segments = ... .map(e -> e.valueToMatch()).toList();
    return segments.size() >= 2 && "api".equals(segments.get(0))
            && "orders".equals(segments.get(1));
}
""", 13)
text(.6, 5.2, 7.3, .3, "클래스 이름과 중간 줄을 줄이고 주석을 우리말로 옮겼다", 12, "gray")
head(8.3, 1.9, 4.4, "시험이 고정하는 것")
for i, t in enumerate(["토큰이 없으면 403", "위조한 서명이면 403", "만료됐으면 403", "다른 공연의 토큰이면 403", "표기를 바꿔도 403"]):
    box(8.3, 2.4 + i * .56, 4.4, .46, t, "mint", "ink", 14, True)
note(.6, 5.6, 5.9, 1.3, "원칙", "판정과 라우팅이 같은 해석을 써야 한다. 막을 문자를 하나씩 늘리는 방법은 다음 표기를 놓친다.", "mint", "teal")
note(6.8, 5.6, 5.9, 1.3, "아직 기본 거부가 아니다", "주문 서비스로 가는 길을 다른 이름으로 또 만들면 검사가 빠진다. 주문 서비스는 다시 확인하지 않는다.")

S("요청 제한은 두 겹이고 기준이 다르다", "Nginx 는 IP 로, Spring 게이트웨이는 확인된 티켓이나 IP 로 센다.", "infra/k8s/base/edge-gateway/nginx.conf, edge-gateway application.yml, docs/evidence/gate5-20261223/prod-abuse-0.2.11.txt",
  "Nginx 제한은 파드마다 따로 센다. 서비스별 값은 application.yml 의 기본값이고 매니페스트에 재정의가 없다.")
a = box(.6, 2.0, 3.6, 1.35, "Nginx\nIP 마다 초당 100건\n순간 200건까지", "sand", "ink", 14, True)
c_ = box(4.9, 2.0, 3.6, 1.35, "Spring 게이트웨이\n경로마다 다른 한도\n개수는 Redis 에 저장", "mint", "ink", 14, True)
d_ = box(9.2, 2.0, 3.5, 1.35, "서비스", "teal", "white", 16, True)
link(a, 3, c_, 1); link(c_, 3, d_, 1)
text(.6, 3.45, 7.9, .35, "넘치면 두 곳 모두 429. Nginx 한도는 파드마다 따로 센다", 14, "coral", bold=True)
table(3.95, [1.9, 1.7, 2.0], [["경로", "초당", "순간 최대"], ["조회", "500", "1,000"], ["대기열", "50", "100"], ["주문", "20", "40"], ["장부", "10", "20"]], .47)
head(6.8, 3.95, 5.9, "IP 를 위조한 요청 180건을 한꺼번에")
box(6.8, 4.42, 5.9 * 149 / 180, .62, "통과 149", "teal", "white", 14, True, shape="rect")
box(6.8 + 5.9 * 149 / 180, 4.42, 5.9 * 31 / 180, .62, "429: 31", "coral", "white", 14, True, shape="rect")
text(6.8, 5.12, 5.9, .55, "Nginx 가 전달 IP 를 실제 접속 IP 로 덮어쓴다 (설정)\n시험은 prod 0.2.11 에서 1회, 대조 실행 기록은 없다", 14, "gray")
text(6.8, 5.85, 5.9, .55, "**빈틈**  Redis 가 멈추면 둘째 겹은 제한 없이 통과시킨다\n(로컬에서 확인). 첫째 겹은 남는다", 14)

# ───────────────────────── 3 공급망
D.section("3 공급망")
S("이미지가 운영까지 가는 길의 확인 지점", "취약점은 보지만, 검사한 이미지와 실행되는 이미지가 같은지는 증명하지 못한다.", "infra/cicd/pipeline.sh, infra/cicd/registry/registry.yaml, services/edge-gateway/Dockerfile", "레지스트리는 실습용으로 일부러 평문으로 두었다고 파일 첫머리에 적혀 있다.")
f = flow(2.35, 1.15, [("기본 이미지\n로컬 보관", "mint", "ink"), ("빌드\n네트워크 없음", "mint", "ink"), ("Trivy\nCRITICAL 0?", "mint", "ink"), ("레지스트리\n평문 · 무인증", "rose", "coral"), ("입장 통제\n태그 · 라벨", "mint", "ink"), ("실행\n사용자 10001", "mint", "ink")], gap=.35)
icon("trivy", 5.35, 1.8, .5); icon("open-policy-agent", 9.5, 1.8, .5)
arrow(f[2].x + f[2].w / 2, 3.5, f[2].x + f[2].w / 2, 4.05, "coral"); box(4.55, 4.05, 2.15, .75, "1건이라도 있으면\n올리지 않는다", "coral", "white", 14, True)
arrow(f[3].x + f[3].w / 2, 3.5, f[3].x + f[3].w / 2, 4.05, "coral"); box(6.85, 4.05, 3.1, .75, "같은 태그를 바꿔 올려도\n알아채지 못한다", "rose", "coral", 14, True)
cards(5.15, 1.6, [("하는 것", "빌드 중 내려받기 없음\nCRITICAL 이 있으면 중단", "mint", "teal"), ("하지 않는 것", "이미지 서명, SBOM, 출처 증명\ndigest 로 고정한 배포", "rose", "coral"), ("고치는 순서", "인증과 TLS → digest 고정\n→ 서명 확인 → 허용 레지스트리", "pale", "ink")])

S("서비스 이미지의 심각한 취약점: 최대 8건 → 0건", "이미지 하나에 든 CRITICAL 의 최댓값이다. 기준을 낮추지 않고 프레임워크를 올렸다.", "TS-007, TS-066, PROGRESS.md 3-1-1, docs/evidence/trivy-current-20261224/, image-scan-20261223/",
  "1차는 이미지당 4~8건, 2차와 3차는 2건이다. HIGH 는 7~11 → 5~9 → 0 → 0. 3차의 이미지당 2건이 7개 이미지에서 14건이 되어 파이프라인이 멈췄다. 12-24 재스캔은 CRITICAL 과 HIGH 만 셌다. MEDIUM 91건을 센 12-23 스캔 때 게이트웨이는 0.2.12, 주문은 0.2.13 이었다.")
bars(.6, 1.85, 6.6, 4.1, "이미지당 CRITICAL (최댓값)", ["1차\n원본", "2차\nTomcat 등", "3차\nJackson 등", "현재 배포본\nBoot 4"], [8, 2, 2, 0], ["coral", "gold", "gold", "teal"], "0", 8.5)
head(7.6, 1.9, 5.1, "멈춘 파이프라인을 그대로 두었다")
text(7.6, 2.4, 5.1, 2.3, "**14건에서 중단**  이미지 7개에 2건씩 남았고, 고친 버전은 Spring Framework 7 에만 있었다\n\n**예외 처리 없음**  무시 목록에 넣어 0 으로 만들지 않았다\n\n**Spring Boot 4.0.10 으로 이동**  시험을 통과시킨 뒤 0건 확인", 14)
note(7.6, 4.85, 5.1, 1.95, "스캔의 한계", "현재 배포 태그 7개는 12-24 재스캔에서 CRITICAL 0, HIGH 0 이다. 취약점 목록은 12-22 기준이라 그 뒤 공개분은 없다. MEDIUM 은 이미지마다 91건 남아 있었다(12-23 스캔).")
text(.6, 6.15, 6.6, .6, "HIGH 는 7~11건에서 0건이 됐다", 14, "gray", bold=True)

S("검사하지 않던 이미지에서 더 많이 나왔다", "파이프라인은 우리가 만든 7개만 봤다. 클러스터 안의 스캐너가 나머지를 찾았다.", "TS-027, TS-091, docs/evidence/phase3/secops/trivy-operator-reports.txt, secops/images/nginx-edge/Dockerfile",
  "HIGH 숫자는 집계 방식에 따라 다르다. nginx-edge 는 호스트 Trivy 로 26건, 수정판이 있는 것만 세는 Operator 로 10건이다. 표는 같은 방식끼리 비교한다(Operator, 수정판 있는 것만). curl 교체 뒤 값은 호스트 Trivy 값이다.")
table(1.95, [3.5, 2.6, 2.6, 3.4], [["이미지", "교체 전 CRITICAL", "교체 후 CRITICAL", "하는 일"], ["Nginx (앞문)", "3", "0", "바깥 요청을 처음 받는다"], ["curl (분석용)", "5", "0", "카나리 배포를 시험한다"], ["서비스 7개", "2씩", "0", "예매 기능"]], .58, colors={(1, 1): "coral", (2, 1): "coral", (1, 2): "teal", (2, 2): "teal", (3, 2): "teal"})
head(.6, 4.6, 6, "Nginx 는 한 꾸러미만 올려 직접 만들었다")
code(.6, 5.05, 6.4, 1.4, """
FROM nginxinc/nginx-unprivileged:1.31.7-alpine3.24
USER root
RUN apk upgrade --no-cache brotli-libs && apk info -v brotli-libs
USER 101
""")
note(7.3, 4.6, 5.4, 1.85, "남은 사각지대", "파이프라인의 대상은 지금도 7개다. PostgreSQL, Redis, Kafka 이미지는 두 스캐너 모두 보지 않는다. Nginx 의 HIGH 도 남아 있다.")
text(.6, 6.6, 12.1, .35, "교훈: '우리가 만든 것'이 아니라 '실제로 뜨는 것'을 기준으로 검사 목록을 만든다", 14, "teal", bold=True)

# ───────────────────────── 4 입장 통제
D.section("4 입장 통제")
S("같은 위반도 내는 방법에 따라 막는 곳이 다르다", "거부됐다는 사실만으로는 어느 정책이 일했는지 알 수 없다. 메시지까지 본다.", "TS-024, secops/policies/tests/, docs/evidence/phase3/secops/gatekeeper-admission-tests.log")
head(.6, 1.9, 6, "위반: 특권 컨테이너")
r1 = box(.6, 2.4, 3.1, .95, "파드를 직접 만든다", "pale", "ink", 14, True); r2 = box(.6, 3.75, 3.1, .95, "Deployment 로 만든다", "pale", "ink", 14, True)
g1 = box(4.6, 2.4, 3.6, .95, "Pod Security\n바로 거부", "coral", "white", 14, True); g2 = box(4.6, 3.75, 3.6, .95, "Pod Security\n경고만 한다", "sand", "ink", 14, True)
g3 = box(9.1, 3.75, 3.6, .95, "Gatekeeper\n거부", "coral", "white", 14, True); box(9.1, 2.4, 3.6, .95, "Gatekeeper 까지\n가지 않는다", None, "gray", 14, True, line="gray", dash=True)
link(r1, 3, g1, 1); link(r2, 3, g2, 1); link(g2, 3, g3, 1)
table(5.0, [2.6, 5.3, 4.2], [["층", "막는 것", "적용 범위"], ["Pod Security", "특권, 호스트 경로, 호스트 네트워크", "ticketing · data 의 baseline"], ["Gatekeeper", "latest 태그, 라벨 누락, 특권", "prod ticketing 만 거부, data 는 기록만"]], .58)

S("일부러 낸 위반 네 가지는 모두 거부됐다", "정상 매니페스트 하나는 통과했다. 막기만 하는 정책이 아님을 함께 확인했다.", "secops/README.md §5.2, docs/evidence/phase3/secops/gatekeeper-admission-tests.log (prod, 2026-12-04)",
  "그 뒤 버전에서 같은 범위로 다시 돌린 기록은 찾지 못했다. data 의 위반 12건은 모두 Strimzi 가 만든 Kafka 객체의 라벨 때문이다(TS-016).")
table(1.9, [4.0, 1.5, 6.6], [["낸 것", "결과", "거부한 이유"], ["latest 태그와 태그 없음", "거부", "latest 금지. 태그가 없으면 latest 로 본다"], ["라벨 누락", "거부", "이름·구성 요소 라벨 없음, 소속 라벨 값이 다름"], ["특권 파드", "거부", "Pod Security baseline 위반"], ["특권 Deployment", "거부", "특권 금지 제약"], ["정상 파드", "통과", "Running 을 확인한 뒤 지웠다"]], .53, colors={**{(r, 1): "coral" for r in range(1, 5)}, (5, 1): "teal"})
head(.6, 5.3, 7.9, "당시 떠 있던 것의 위반 수 (주기 감사, 2026-12-04)")
cards(5.72, 1.2, [("ticketing · 0건", "거부 모드", "mint", "teal"), ("data · 12건", "기록 모드. 모두 Kafka 라벨", "sand", "ink")], w=7.967, head=16)
head(8.867, 5.3, 3.8, "정책이 강제하지 않는 것", "coral")
box(8.867, 5.72, 3.833, 1.2, "비루트 실행\n읽기 전용 파일 시스템\n허용한 레지스트리만 쓰기", "rose", "ink", 14)

S("Gatekeeper 가 죽으면 정책은 열린다", "일부러 고른 동작이다. 닫아 두면 재기동 때 파드가 뜨지 못해 복구가 막힌다.", "secops/policies/gatekeeper/values.yaml, constraints/ticketing-enforce.yaml, TS-023·093")
code(.6, 1.95, 5.6, 3.2, """
kind: K8sRequiredLabelsTicketing
spec:
  enforcementAction: deny
  match:
    namespaces: ["ticketing"]
  parameters:
    labels:
      - key: app.kubernetes.io/name
        allowedRegex: ".+"
      - key: app.kubernetes.io/part-of
        allowedRegex: "^ticketing$"
""")
text(.6, 5.2, 5.6, .3, "대상 종류(kinds) 목록과 세 번째 라벨은 줄였다", 12, "gray")
head(6.6, 1.9, 6.1, "웹훅이 응답하지 않으면")
x1 = box(6.6, 2.4, 2.9, 1.0, "열린다 (지금)\nIgnore", "teal", "white", 14, True); x2 = box(6.6, 3.75, 2.9, 1.0, "닫힌다\nFail", "pale", "ink", 14, True)
y1 = box(10.0, 2.4, 2.7, 1.0, "위반이 통과\n60초마다 감사", "sand", "ink", 14, True); y2 = box(10.0, 3.75, 2.7, 1.0, "모든 파드 생성이\n막힌다", "rose", "coral", 14, True)
link(x1, 3, y1, 1); link(x2, 3, y2, 1)
text(6.6, 4.9, 6.1, .6, "Pod Security 는 API 서버 안에 있어 이때도 남는다", 14, "gray", bold=True)
note(.6, 5.6, 5.9, 1.3, "올린 순서", "기록 모드 → 위반 0건 확인 → 거부 모드. 이 순서 덕분에 카나리 배포를 막을 뻔한 오탐을 먼저 찾았다.", "mint", "teal")
note(6.8, 5.6, 5.9, 1.3, "운영이라면", "복제본을 늘리고 시스템 네임스페이스를 뺀 뒤 ticketing 만 닫히는 쪽으로 두는 편이 낫다.")

# ───────────────────────── 5 네트워크
D.section("5 네트워크")
S("먼저 모두 막고, 양쪽에서 함께 연다", "보내는 쪽과 받는 쪽 정책이 둘 다 있어야 통한다. DNS 도 따로 연다.", "secops/policies/cilium/00-default-deny-all.yaml, 14-inventory-lock-service.yaml, 15-order-payment-service.yaml")
head(.6, 1.9, 4, "모두 막는 정책")
code(.6, 2.35, 3.7, 1.95, """
spec:
  endpointSelector: {}
  ingress:
    - {}
  egress:
    - {}
""")
head(4.6, 1.9, 8, "재고 서비스가 받는 길을 여는 정책")
code(4.6, 2.35, 8.1, 1.95, """
ingress:
  - fromEndpoints:
      - matchLabels:
          "app.kubernetes.io/name": order-payment-service
    toPorts:
      - ports:
          - {port: "8080", protocol: TCP}
""")
o1 = box(.6, 4.75, 3.4, .95, "주문 서비스\n나가는 문: 재고 8080", "mint", "ink", 14, True); o2 = box(6.0, 4.75, 3.2, .95, "재고 서비스\n들어오는 문: 주문", "mint", "ink", 14, True)
o3 = box(.6, 5.95, 3.4, .75, "게이트웨이\n재고로 나가는 문 없음", "rose", "coral", 14, True)
link(o1, 3, o2, 1, "teal"); text(4.1, 4.85, 1.8, .3, "통과", 14, "teal", "c", True)
arrow(4.0, 6.32, 5.9, 5.72, "coral", dash=True); text(4.6, 6.3, 1.5, .3, "차단", 14, "coral", "c", True)
box(9.6, 4.75, 3.1, 1.95, "조회 서비스만\nHTTP 방법까지 본다\nGET 이 아니면 403", "sand", "ink", 14, True)

S("누가 누구에게 갈 수 있나", "정책 파일에서 뽑은 허용 표다. 빈칸은 모두 막힌다.", "secops/policies/cilium/11~17·20, secops/policies/cilium-data/10~30, observability/policies/30·32, security.md §3.2·§3.3",
  "모든 서비스는 kube-dns 53 과 관측 수집기 192.168.67.28 의 30317·30318·30610 으로도 나갈 수 있다. 관리 포트 8081·9090·8082 는 노드와 monitoring 에만 연다. 장부의 내부 경로는 공개 API 와 같은 8080 포트이고 정책은 게이트웨이에 포트 전체를 연다(security.md 3.2·3.3).")
cols = ["대기열", "조회", "주문", "장부", "재고", "Redis", "PG", "Kafka"]
ok = {"게이트웨이": "대기열 조회 주문 장부 Redis", "대기열": "Redis", "조회": "Redis PG", "주문": "재고 PG Kafka", "장부": "PG Kafka", "재고": "Redis PG Kafka", "알림 · 감사": "PG Kafka", "카나리 시험": "조회"}
rows = [["보내는 쪽 ↓"] + cols] + [[s] + ["허용" if c in v.split() else "" for c in cols] for s, v in ok.items()]
for r, row in enumerate(rows):
    X = .6
    for c, cell in enumerate(row):
        w = 2.1 if c == 0 else 1.25
        on = cell == "허용"
        box(X, 1.85 + r * .41, w, .41, cell, "ink" if r == 0 else "teal" if on else "pale" if r % 2 else "white", "white" if r == 0 or on else "ink", 14, True, shape="rect", align="l" if c == 0 else "c")
        X += w
note(.6, 5.65, 2.95, 1.33, "모두에게 열린 것", "이름 찾기(DNS)와\n관측 수집기 한 곳", "pale")
note(3.7, 5.65, 2.95, 1.33, "바깥 인터넷", "나가는 길이 없다", "mint", "teal")
note(6.8, 5.65, 5.9, 1.33, "이 표가 지키지 못하는 곳", "platform 에는 정책이 없고 로그 · 지표 · 이미지 저장소가 인증 없이 열려 있다. 장부의 내부 경로는 게이트웨이에 길이 없다는 것만으로 막는다.", "rose", "coral")

S("막힌다는 것을 어떻게 증명했나", "연결 실패만으로는 부족하다. 같은 실행 안에서 차단 기록을 함께 본다.", "docs/evidence/phase3/secops/netpol-verify-prod.log, secops/README.md §4-1·§5.3, TS-025 (prod, 2026-12-04)",
  "18항목은 연결 허용 7, 연결 차단 10, POST 를 403 으로 거절하는 것 1 이다.")
f = flow(1.95, 1.05, [("서비스와 같은 라벨의\n시험 파드", "pale", "ink"), ("허용·차단할 곳에\n연결해 본다", "pale", "ink"), ("Hubble 의\nDROPPED 확인", "mint", "ink"), ("18항목\n모두 통과", "teal", "white")])
table(3.6, [5.2, 2.4], [["시도", "결과"], ["조회 → 바깥 인터넷", "차단"], ["조회 → 주문 서비스 직접", "차단"], ["게이트웨이 → DB", "차단"], ["게이트웨이 → 조회에 POST", "403"], ["다른 네임스페이스 → 조회", "차단"]], .53, colors={(r, 1): "coral" for r in range(1, 6)})
note(8.5, 3.6, 4.2, 1.75, "남은 구멍: Kafka", "Strimzi 가 만든 정책이 9092 를 모든 곳에 연다. 다른 곳에서 이벤트를 위조할 수 있다는 뜻이다. 추론이며 실물은 확인하지 못했다.", "rose", "coral")
note(8.5, 5.5, 4.2, 1.3, "남은 구멍: DNS", "모든 이름을 물을 수 있어, 이를 통한 유출은 기록만 된다.", "rose", "coral")

# ───────────────────────── 6 비밀과 권한
D.section("6 비밀값")
S("비밀값은 K8s Secret 에 있고 Vault 는 시연이다", "'Vault 를 쓴다'고 말하면 과장이다. dev 의 DB 하나로 발급과 폐기를 보였다.", f"infra/data-ha/scripts/create-secrets.sh, secops/vault/scripts/configure.sh, {GUIDE} §3.6")
head(.6, 1.9, 6, "실제로 쓰는 길", "teal")
flow(2.35, .95, [("스크립트가\n무작위로 생성", "mint", "ink"), ("K8s Secret", "mint", "ink"), ("환경 변수", "mint", "ink"), ("서비스 7개", "teal", "white")])
head(1.25, 3.6, 8, "시연만 한 길 (dev, 조회 DB 하나)", "gray")
flow(4.05, .95, [("Vault 가\n1시간 계정 발급", "sand", "ink"), ("SELECT 성공\nINSERT 거부", "sand", "ink"), ("폐기", "sand", "ink"), ("접속 실패\n계정 0개 남음", "sand", "ink")])
icon("vault", .6, 3.5, .5)
table(5.25, [3.2, 8.9], [["남은 빈틈", "내용"], ["교체", "이미 있으면 그대로 쓴다. 자동 교체도, 두 키를 함께 받는 기간도 없다"], ["저장 암호화", "etcd 암호화 설정이 저장소에 없다. Vault 봉인 해제 키는 맥의 파일 하나에 있다"]], .52, colors={(1, 0): "coral", (2, 0): "coral"})

S("배포 권한은 곧 비밀값을 읽을 권한이다", "Secret 을 직접 읽는 권한은 없앴다. 그래도 파드를 띄울 수 있으면 간접으로 읽는다.", "secops/terraform/modules/ns-guardrails/main.tf, infra/cicd/argocd/target-cluster-rbac.yaml",
  "사람을 그룹에 연결하는 설정은 만들지 않았다. Terraform 의 역할은 그룹 이름까지만 정한다. 간접 읽기는 쿠버네티스의 일반 성질이다.")
rows = [["누구", "상태 보기", "앱 배포", "Secret 읽기", "권한 바꾸기", "파드 접속"], ["viewer (사람)", "된다", "안 됨", "안 됨", "안 됨", "안 됨"], ["deployer (사람)", "된다", "된다", "안 됨", "안 됨", "안 됨"], ["ArgoCD", "된다", "된다", "안 됨", "안 됨", "안 됨"]]
table(1.9, [2.6, 1.9, 1.9, 1.9, 1.9, 1.9], rows, .55, colors={(r, c): ("teal" if rows[r][c] == "된다" else "gray") for r in range(1, 4) for c in range(1, 6)})
head(.6, 4.35, 8, "그래도 남는 간접 경로", "coral")
flow(4.8, .95, [("배포 권한", "pale", "ink"), ("Secret 을 연결한\n파드를 띄움", "rose", "coral"), ("파드 안에서\n값을 읽음", "rose", "coral"), ("배포 권한도\n비밀처럼 관리", "teal", "white")])
text(.6, 6.0, 12.1, .85, "**범위**  ArgoCD 는 ticketing 네임스페이스의 앱 자원만 쓴다. 네트워크 정책과 Gatekeeper 는 바꾸지 못한다.\n**남은 것**  실제 사용자를 역할에 연결하지 않았다. 운영자 맥은 관리자 자격을 쓴다.", 14)

S("감사 기록은 '무엇'은 말하고 '누가'는 말하지 못한다", "같은 이벤트가 두 번 와도 한 줄만 남는다. 다만 행위자를 확인한 적이 없다.", "services/notification-audit-worker (AuditConsumer, audit_log), settlement-ledger-service SQL, " + GUIDE + " §2",
  "감사 서비스는 order.created, order.paid, payment.failed, inventory.released, ledger.posted 다섯 토픽을 읽는다. userId 는 손님이 적어 보낸 값이다.")
f = flow(1.95, 1.0, [("주문 · 결제\n재고 · 장부", "pale", "ink"), ("Kafka\n이벤트 5종", "ink", "white"), ("감사 서비스", "mint", "ink"), ("audit_log 표", "teal", "white")])
table(3.35, [3.0, 4.6, 4.5], [["기록", "믿을 수 있는 것", "믿을 수 없는 것"], ["audit_log", "이벤트 번호 하나에 한 줄, 추적 번호", "userId 가 정말 그 사람인지"], ["복식 장부", "차변과 대변의 합이 같음 (DB 가 강제)", "처음부터 도착하지 않은 이벤트"], ["Nginx 접근 로그", "경로, 응답, 걸린 시간", "티켓 번호까지 남는 부작용"], ["쿠버네티스 API", "저장소에 감사 정책 없음", "누가 무엇을 바꿨는지"]], .55, colors={(r, 2): "coral" for r in range(1, 5)})
text(.6, 6.3, 12.1, .6, "기록을 지우거나 고치지 못하게 막는 장치(별도 보관, 서명)도 저장소에서 찾지 못했다", 14, "gray", bold=True)

# ───────────────────────── 7 사건과 할 일
D.section("7 할 일")
S("정책을 켜면서 겪은 사건 네 가지", "절반은 정책이 아니라 확인하는 방법의 문제였다.", "docs/troubleshooting/README.md TS-021·023·025·090")
table(1.85, [2.6, 2.4, 3.8, 3.3], [["증상", "처음 판단 · 겉보기", "증거", "고친 것"],
    ["카나리 분석이 전부 실패", "서비스 7개만 열면 된다", "분석 파드의 DNS 차단 20건 이상", "분석 파드용 정책 추가"],
    ["배포 객체가 라벨 3개 누락", "라벨을 빠뜨렸다", "라벨은 있었다. 템플릿이 없는 방식이라 빈 값을 읽었다", "템플릿이 없으면 검사에서 제외"],
    ["차단 시험이 통과", "정책이 막았다", "강제 종료된 옛 파드의 실패였다", "옛 파드를 지우고 차단 기록도 확인"],
    ["정책을 켜자 점검이 실패", "새 정책이 막았다", "정책을 빼도 똑같이 실패했다", "카나리가 끝난 뒤 다시 적용"]], .82, colors={(r, 1): "coral" for r in range(1, 5)})
box(.6, 6.15, 12.1, .7, "배운 것: 정책 없이 같은 점검을 먼저 돌려 기준을 만들고, 실패의 이유까지 확인한다", "ink", "white", 14, True)

S("남은 위험과 고치는 순서", "바깥에서 바로 닿고 돈이나 개인정보에 닿는 것부터 놓았다.", f"{GUIDE} §6, docs/open-issues.md 13번", "1위의 경로를 smoke.sh 와 verify-invariants.sh 가 쓰고 있어 점검 경로를 먼저 옮겨야 한다. 순위는 문서 작성자의 판단이다. 암호화의 성능 영향은 재지 않았다.")
table(1.85, [.8, 4.1, 4.5, 2.7], [["순위", "위험", "고치는 법", "확인 방법"],
    ["1", "장부 대사가 바깥에 열림", "점검 스크립트를 옮긴 뒤 경로 제거", "바깥에서 404"],
    ["2", "소유자 확인 없는 주문 조회", "로그인, 토큰에서 userId 를 꺼냄", "남의 주문은 404"],
    ["3", "토큰 재검증 없음 (우회는 고침)", "주문 서비스도 확인", "직접 호출도 403"],
    ["4", "레지스트리 변조", "인증, TLS, digest, 서명", "서명 없으면 거부"],
    ["5", "맥에 모인 관리자 자격", "키를 나누고 기한이 짧은 자격", "파일만으로 해제 불가"],
    ["6", "Kafka · Sentinel 무인증", "사용자별 인증서, 9092 제거", "다른 곳에서 차단"],
    ["7", "토큰 재사용, 로그의 티켓 번호", "한 번 쓰면 기록, 로그에서 가림", "두 번째 주문 403"]], .53, colors={(r, 0): "coral" for r in range(1, 4)})
text(.6, 6.2, 12.1, .8, "**2위가 급한 이유**  주문 번호는 멱등키에서 계산되므로 비밀로 볼 수 없다\n**8 · 9위**  정적 비밀값과 평문 구간, 정책이 강제하는 범위 (security.md §6)\n**하지 않은 것**  침투 시험, 봇 차단, 서비스 사이 mTLS, 이미지 서명, 저장 암호화, 실행 중 탐지", 14)

S("직접 파고들 때 여는 파일", "정책을 바꾸기 전에 오른쪽의 시험을 먼저 돌려 기준을 만든다.", "secops/README.md §6·§7")
table(1.85, [2.1, 6.0, 4.0], [["주제", "파일", "확인"],
    ["입장 토큰", "services/common/.../AdmissionToken.java\nservices/edge-gateway/.../AdmissionTokenFilter.java", "AdmissionTokenTest\nAdmissionTokenFilterTest"],
    ["요청 제한", "infra/k8s/base/edge-gateway/nginx.conf", "prod-abuse-0.2.11.txt"],
    ["이미지 검사", "infra/cicd/pipeline.sh, secops/trivy/", "trivy-current-20261224/scan.txt"],
    ["입장 통제", "secops/policies/gatekeeper/", "secops/policies/tests/01~10"],
    ["네트워크", "secops/policies/cilium/, cilium-data/", "netpol-verify.sh dev|prod"],
    ["비밀 · 권한", "secops/vault/, secops/terraform/", "vault/scripts/demo.sh"]], .6)
note(.6, 6.12, 12.1, .8, "이어서 볼 덱", "deep_backend: 주문과 결제의 정합성  ·  deep_infra: 배치, 복구, 관측", "mint", "teal")

D.save(OUT, sys.argv[1] if len(sys.argv) > 1 else None)
print(f"{OUT.name}: 슬라이드 {D.n}장, 문제 {len(PROBLEMS)}건")
for p_ in PROBLEMS:
    print("  -", p_)
sys.exit(1 if PROBLEMS else 0)
