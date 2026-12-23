#!/usr/bin/env python3
"""기술 배경지식 덱. 목차는 페르소나 4명(비전공 입문자, 백엔드 개발자, 인프라 운영자, 기술 면접관)의 질문에서 뽑았다.

    python3 portfolio/story/build_stack.py [미리보기 PNG 폴더]

질문 원본: HUMAN/reviews/24-stack-background-questions.md
장의 구조: 질문(제목) → 답 → 그림 → 이 프로젝트에서는 → 헷갈리기 쉬운 점
"""
import sys
from pathlib import Path

from deckkit import PROBLEMS, Deck

OUT = Path(__file__).resolve().parent / "DEVOPS_Stack_Background.pptx"
D = Deck("이 프로젝트를 이해하는 기술 배경지식")
flow, cards, table, box, text, link, arrow, icon = D.flow, D.cards, D.table, D.box, D.text, D.link, D.arrow, D.icon
B, W, O, M, C = "입문자", "백엔드 개발자", "인프라 운영자", "면접관", " · "


PAGE = {}


def at(word):
    """제목에 word 가 든 장의 번호. 장을 넣고 빼도 뒤의 안내 번호가 어긋나지 않게 한다."""
    hit = [n for t, n in PAGE.items() if word in t]
    assert len(hit) == 1, (word, hit)
    return hit[0]


def q(title, lead, who, src, notes=""):
    D.slide(title, lead, src, f"이 질문을 한 페르소나: {who}\n\n{notes}")
    PAGE[title] = D.n
    text(9.2, 1.55, 3.53, .28, "질문: " + ("네 명 모두" if who.count(C) == 3 else who), 12, "teal", "r", True)


def base(here, trap, y=5.5):
    for X, t, b, f, c in ((.6, "이 프로젝트에서는", here, "mint", "teal"), (6.8, "헷갈리기 쉬운 점", trap, "sand", "ink")):
        box(X, y, 5.9, 1.4, "", f)
        text(X + .2, y + .1, 5.5, .3, t, 14, c, bold=True)
        text(X + .2, y + .44, 5.5, .9, b, 14)


# ───────────────────────── 시작
D.section("시작")
D.slide("이 프로젝트를 이해하는 기술 배경지식", dark=True, notes="이 덱은 기술을 설명한다. 프로젝트의 동기와 결과는 HUMAN/00 에 있다.")
text(.8, 3.15, 11.6, .5, "처음 보는 사람이 막히는 질문에서 시작한다", 24, "gold")
text(.8, 3.95, 11.6, .8, "네 가지 역할의 독자가 자료를 읽고 던진 질문을 모아 순서를 정했다.\n모든 장은 질문, 답, 그림, 이 프로젝트에서 쓰는 방법, 헷갈리는 점으로 이어진다.", 18)
box(.8, 5.35, 9.8, .95, "", "white")
for i, n in enumerate(["kubernetes", "cilium", "postgresql", "redis", "apache-kafka", "nginx", "argo", "trivy", "vault", "terraform", "ansible", "prometheus", "grafana", "opentelemetry", "grafana-k6"]):
    icon(n, 1.0 + i * .64, 5.6, .45)
text(.8, 6.65, 11.6, .3, "2026-12-24 · 독자 역할은 AI 에이전트가 맡았다. 실제 사람의 질문은 아니다", 12, "pale")

D.slide("누가 어디를 보면 되나", "전부 볼 필요는 없다. 자기와 가까운 줄만 따라가면 된다.", "HUMAN/reviews/24-stack-background-questions.md", "네 역할의 질문에서 겹친 것이 가장 앞에 온다.")
table(1.95, [2.5, 4.6, 5.0], [
    ["나는", "가장 먼저 막힌 질문", "추천하는 순서"],
    ["비전공 입문자", "파드가 컨테이너인가? VM 안에 또 들어가나?", "1 바탕 → 2 서비스 첫 장 → 3 저장소 → 6 시험"],
    ["백엔드 개발자", "캐시인 Redis 에 왜 재고를 두나?", "3 저장소 → 2 서비스 → 4 배포"],
    ["인프라 운영자", "누가 명령을 실행하고, 고장 나면 누가 바꾸나?", "1 바탕 → 4 배포와 보안 → 5 관측"],
    ["면접을 준비하는 사람", "늘리면 빨라지나? 정말 20%만 가나?", "7 정리 → 틀린 장만 다시 보기"]], .72)
box(.6, 5.95, 12.1, .75, "꼭 지킬 순서: 컨테이너 → 파드   ·   트랜잭션 → 사가   ·   Kafka → Outbox   ·   복제 → 주인 교체", "ink", "white", 16, True)
text(.6, 5.6, 12.1, .3, "TS-143 처럼 적힌 것은 이 프로젝트가 겪은 문제의 번호다. docs/troubleshooting/ 에서 찾을 수 있다", 12, "gray")

D.slide("기술 지도: 무엇이 어디에 있나", "손님의 주문이 지나가는 길이 가운데 두 줄이고, 나머지는 그 길을 받치고 지키고 지켜본다.", "CONTRACTS.md, docs/platform-contract.md §2, docs/assets/icons/SOURCES.md", "이 장을 기준으로 뒤의 장이 어느 층을 설명하는지 짚어 준다.")
for i, (t, d, f, its) in enumerate([
        ("시험한다", "일부러 몰고 고장 낸다", "pale", [("grafana-k6", "k6"), ("chaos-mesh", "Chaos Mesh"), ("testcontainers", "Testcontainers")]),
        ("지켜본다", "숫자 · 추적 · 로그", "pale", [("prometheus", "Prometheus"), ("grafana", "Grafana"), ("grafana-tempo", "Tempo"), ("grafana-loki", "Loki"), ("opentelemetry", "OpenTelemetry")]),
        ("주문을 처리한다", "서비스 7개", "mint", [("nginx", "Nginx"), ("spring-boot", "Spring Boot"), ("eclipse-temurin", "Java 21")]),
        ("기억한다", "저장소", "mint", [("postgresql", "PostgreSQL"), ("redis", "Redis"), ("apache-kafka", "Kafka")]),
        ("올리고 지킨다", "배포와 보안", "pale", [("argo", "Argo"), ("trivy", "Trivy"), ("open-policy-agent", "Gatekeeper"), ("vault", "Vault"), ("terraform", "Terraform"), ("ansible", "Ansible")]),
        ("받친다", "컴퓨터와 네트워크", "pale", [("tart", "Tart"), ("ubuntu", "Ubuntu"), ("containerd", "containerd"), ("kubernetes", "Kubernetes"), ("cilium", "Cilium")])]):
    y = 1.85 + i * .85
    box(.6, y, 12.1, .77, "", f)
    text(.8, y + .08, 2.3, .33, t, 16, "teal" if f == "mint" else "ink", bold=True)
    text(.8, y + .42, 2.3, .28, d, 12, "gray")
    for j, (ic, n) in enumerate(its):
        icon(ic, 3.2 + j * 1.58, y + .06, .4)
        text(2.75 + j * 1.58, y + .48, 1.3, .24, n, 11, "ink", "c")

# ───────────────────────── 1 바탕
D.section("1 바탕")
q("파드가 컨테이너인가? VM 안에 또 VM 인가?", "VM 은 가짜 컴퓨터이고, 컨테이너는 포장된 프로그램이다. 파드는 컨테이너를 담는 최소 단위다.", B + C + O, "docs/platform-contract.md §1, docs/guide/expert/platform.md §3.3", "바깥에서 안으로 확대하며 설명한다. 컨테이너에는 운영체제 전체가 들어 있지 않다는 점이 핵심이다.")
box(.6, 1.95, 12.1, 3.35, "", "pale"); text(.8, 2.02, 6, .35, "맥북 · 진짜 컴퓨터 1대", 16, "ink", bold=True)
box(1.9, 2.45, 10.6, 2.7, "", "sand"); icon("tart", 2.05, 2.52, .4); text(2.6, 2.55, 8, .35, "VM · 가짜 컴퓨터 9대 (쿠버네티스는 이것을 노드라고 부른다)", 16, "ink", bold=True)
box(3.3, 3.0, 9.0, 2.0, "", "mint"); icon("kubernetes", 3.42, 3.06, .4); text(3.95, 3.1, 8, .35, "파드 · 함께 뜨고 함께 죽는 묶음 (예: 게이트웨이)", 16, "teal", bold=True)
for i, (t, s) in enumerate([("Nginx", "앞문"), ("Spring 게이트웨이", "토큰 검사"), ("Nginx 지표 수집", "보조")]):
    box(3.6 + i * 2.85, 3.65, 2.65, 1.1, f"컨테이너\n{t}\n{s}", "white", "ink", 14, True, "teal")
base("VM 9대를 세 묶음(클러스터)으로 나눴다. dev 는 연습용, prod 는 운영 환경, platform 은 관측과 관리용이다.", "컨테이너는 VM 이 아니다. 운영체제의 핵심인 커널을 함께 쓴다. 그래서 가볍지만 VM 만큼 떨어져 있지는 않다.")

q("쿠버네티스는 누가 명령을 실행하나?", "사람은 '이런 상태여야 한다'를 적어 둔다. 쿠버네티스가 계속 비교하며 맞춘다.", B + C + O, "infra/k8s/base/, infra/k8s/README.md", "docker run 은 한 번 실행하는 명령이고, 쿠버네티스의 YAML 은 계속 지켜야 할 약속이다.")
a = box(.6, 2.6, 3.2, 1.6, "원하는 상태 (예시)\n주문 파드 3개\nYAML 이라는 설정 파일", "sand", "ink", 16, True)
b = box(5.05, 2.6, 3.2, 1.6, "비교한다\n3개여야 하는데\n지금 2개", "ink", "white", 16, True)
c = box(9.5, 2.6, 3.2, 1.6, "맞춘다\n1개를 더 띄운다", "mint", "ink", 16, True)
link(a, 3, b, 1); link(b, 3, c, 1)
arrow(11.1, 4.2, 11.1, 4.85, "gray"); box(5.05, 4.75, 7.65, .5, "끝나지 않고 계속 되풀이한다", "pale", "ink", 14, True); arrow(6.65, 4.75, 6.65, 4.22, "gray")
text(.6, 4.4, 4.2, .8, "docker run: 지금 하나 실행해\nYAML: 항상 3개가 떠 있어야 해", 14, "gray", bold=True)
base("서비스 7개의 YAML 은 공통본(base) 하나에 dev·prod 의 차이만 덧붙인다. 이 도구가 Kustomize 다.", "코드의 버그는 고쳐 주지 않는다. 죽은 것을 다시 띄울 뿐이라, 같은 이유로 또 죽을 수 있다.")

q("jar 파일은 어떻게 손님을 만나나?", "이미지로 포장해 파드로 띄우고, 바뀌지 않는 이름인 Service 로 찾아간다.", W + C + B, "infra/k8s/base/order-payment-service/", "파드는 죽을 때마다 주소가 바뀐다. 그래서 주소가 아니라 이름으로 부른다.")
fs = flow(1.95, 1.05, [("jar\n빌드 결과", "pale", "ink"), ("이미지\n실행 환경까지 포장", "pale", "ink"), ("Deployment\n파드 수를 지킴", "sand", "ink")], w=6.7, gap=.5)
s = box(.6, 4.15, 3.3, 1.0, "Service 이름\norder-payment-service", "ink", "white", 14, True)
ps = [box(9.3, 1.95 + i * 1.15, 3.4, .95, t, f, c, 14, True) for i, (t, f, c) in enumerate([("파드 · 10.40.1.7", "teal", "white"), ("파드 · 죽음", "rose", "coral"), ("파드 · 10.40.2.9", "teal", "white")])]
box(9.18, 1.83, 3.64, 3.49, "", None, line="gray", dash=True); link(fs[2], 3, ps[0], 1)
arrow(3.9, 4.65, 9.28, 4.75, "teal"); arrow(3.9, 4.5, 9.28, 2.62, "teal"); text(4.3, 4.85, 4.5, .35, "살아 있는 파드에만 나눠 보낸다", 14, "teal", bold=True)
text(.6, 3.6, 4.5, .4, "다른 서비스는 이 이름만 안다", 14, "gray", bold=True)
base("서비스끼리는 이름으로 부른다. DB 도 pg-main-rw 라는 이름으로 불러서, 주 서버가 바뀌어도 설정을 고치지 않는다.", "그림의 IP 는 예시다. 파드의 IP 는 다시 뜰 때마다 바뀌므로 어디에도 적어 두지 않는다.")

q("requests 와 limits: 예약인가, 상한인가?", "requests 는 자리를 잡을 때 쓰는 예약이고, limits 는 넘지 못하는 상한이다.", O + C + M, "docs/guide/expert/platform.md §4.2·§8, TS-143", "막대는 개념을 보이는 예시다. TS-143 에서 커널이 먼저 죽인 것은 수집기였고, DB 와 Kafka 는 상태 확인이 시간을 넘겨 재시작됐다.")
text(.6, 1.95, 5.7, .35, "파드 하나", 16, "ink", bold=True)
box(.6, 2.45, 5.7, .8, "", "pale", line="ink"); box(.6, 2.45, 2.4, .8, "예약 requests", "teal", "white", 14, True); text(3.2, 2.7, 3.0, .35, "여유분 · 바쁠 때만 쓴다", 14)
arrow(6.3, 3.85, 6.3, 3.3, "coral"); text(3.3, 3.9, 3.0, .35, "상한 limits", 14, "coral", "r", True)
text(7.0, 1.95, 5.7, .35, "서버 하나에 파드 넷", 16, "ink", bold=True)
box(7.0, 2.45, 4.4, .8, "", None, line="ink")
for i in range(4): box(7.05 + i * 1.08, 2.5, 1.03, .7, f"예약 {i+1}", "teal", "white", 14, True)
for i in range(4): box(7.05 + i * 1.42, 3.5, 1.37, .7, f"상한 {i+1}", "rose", "coral", 14, True)
text(7.0, 4.35, 5.7, .8, "예약의 합은 서버에 들어간다.\n상한의 합은 서버를 넘는다. 모두 바빠지면 터진다", 14, "coral", bold=True)
base("예약을 모두 지켰는데도 부하 시험에서 서버 메모리가 바닥나 DB 와 Kafka 가 재시작했다(TS-143). 지금은 85%에서 시험을 멈춘다.", "CPU 는 상한에 닿으면 느려지지만, 메모리는 상한을 넘으면 프로그램이 죽는다.")

q("파드를 늘리면 빨라지나?", "나눠 쓸 CPU 가 남아 있을 때만 빨라진다. 아니면 같은 피자를 더 잘게 자를 뿐이다.", B + C + W + C + M, "infra/k8s/base/*/hpa.yaml, sre/reports/02-write-host-cpu/, 03-hpa-node-memory/", "HPA 는 CPU 사용률만 보고 개수를 정한다. 메모리, DB 연결 수, 맥의 CPU 는 보지 않는다.")
text(.6, 1.95, 5.8, .35, "개수를 지키는 두 가지 검사", 16, "ink", bold=True)
for i, (t, r1, f) in enumerate([("살아 있나 (liveness)\n검사 실패", "다시 시작한다", "rose"), ("준비됐나 (readiness)\n검사 실패", "손님을 보내지 않는다", "sand")]):
    p = box(.6, 2.45 + i * 1.35, 2.6, 1.05, t, f, "ink", 14, True); r2 = box(3.7, 2.45 + i * 1.35, 2.6, 1.05, r1, "pale", "ink", 16, True); link(p, 3, r2, 1)
text(7.0, 1.95, 5.7, .35, "HPA(개수 자동 조절): 바쁘면 늘린다", 16, "ink", bold=True)
box(7.0, 2.45, 5.7, 1.05, "", None, line="ink")
for i in range(3): box(7.08 + i * 1.87, 2.53, 1.8, .89, "파드", "teal", "white", 14, True)
box(7.0, 3.8, 5.7, 1.05, "", None, line="ink")
for i in range(6): box(7.08 + i * .935, 3.88, .87, .89, "파드", "gold", "ink", 14, True)
text(7.0, 4.95, 5.7, .35, "상자의 크기(맥의 CPU)는 그대로다", 14, "coral", "c", True)
base("맥의 CPU 16코어를 모두가 나눠 쓴다. 주문 부하 중 남은 CPU 가 0~2%여서 늘려도 처리량이 따라 늘지 않았다.", "HPA 는 파드를 다른 서버로 옮기는 기능이 아니다. 새로 만들 뿐이다. 늘어난 만큼 메모리와 DB 연결도 더 쓴다.")

q("손님을 나눠 보내는 장비(L4 스위치)는 어디 있나?", "장비가 없다. 서버마다 들어 있는 Cilium 이 규칙대로 나눠 보낸다.", O + C + B, "CONTRACTS.md §4, infra/cluster/README.md, TS-011", "Cilium 은 eBPF 로 커널 안에서 패킷을 처리한다. 이 맥에서는 가상 IP 방식이 막혀 고정 포트를 쓴다.")
u = box(.6, 3.0, 1.7, 1.2, "바깥의\n손님", "ink", "white", 16, True)
n = box(3.1, 3.0, 2.3, 1.2, "서버의 문\nNodePort 30843", "sand", "ink", 14, True)
v = box(6.2, 3.0, 2.3, 1.2, "Service\n이름표", "pale", "ink", 16, True)
icon("cilium", 7.05, 2.4, .5)
link(u, 3, n, 1); link(n, 3, v, 1)
for i, t in enumerate(["서버 1 의 파드", "서버 2 의 파드", "서버 3 의 파드"]):
    link(v, 3, box(9.6, 2.0 + i * 1.15, 3.1, .9, t, "teal", "white", 14, True), 1)
text(3.1, 4.5, 5.4, .7, "NodePort: 모든 서버에 같은 번호의 문을 연다.\n번호는 30000번대에서 고른다", 14, "gray")
base("바깥 접속은 모두 NodePort 로 들어온다. 가상 IP(LoadBalancer)는 맥의 가상 네트워크가 막아서 쓰지 못했다(TS-011).", "연결을 계속 재사용하면 새 파드에 고르게 가지 않는다. 나누는 일은 연결을 맺을 때만 일어나기 때문이다.")

q("방화벽 장비 없이 어디서 막나?", "모두 막아 두고 필요한 길만 연다. 보내는 쪽과 받는 쪽을 둘 다 열어야 통한다.", O + C + M, "secops/policies/cilium/, secops/README.md §3, docs/guide/expert/security.md §3.3", "IP 가 아니라 이름표(라벨)로 상대를 정한다. 파드의 IP 가 계속 바뀌기 때문이다.")
o = box(.8, 2.5, 3.0, 1.3, "주문 서비스\n나가는 문: 재고 허용", "mint", "ink", 14, True)
i1 = box(8.9, 2.0, 3.8, 1.0, "재고 서비스\n들어오는 문: 주문 허용", "mint", "ink", 14, True)
i2 = box(8.9, 3.3, 3.8, 1.0, "정산 서비스\n들어오는 문: 주문 허용 안 함", "rose", "ink", 14, True)
dn = box(.8, 4.35, 3.0, .85, "DNS 도 열어야 이름을 찾는다", "sand", "ink", 14, True)
link(o, 3, i1, 1, "teal", "통과", lw=1, pt=14); link(o, 3, i2, 1, "coral", "막힘", True, ly=.1, lw=1, pt=14); link(o, 2, dn, 0)
box(4.6, 4.45, 8.1, .65, "기본값: 아무도 들어오지도 나가지도 못한다", "ink", "white", 16, True)
base("서비스마다 정책이 하나씩 있다. 카탈로그는 조회(GET)만 받는다. 막힌 기록은 Cilium 의 관찰 도구 Hubble 로 본다.", "길을 막는 것이지 내용을 암호화하거나 신원을 확인하는 것이 아니다. 통신 암호화 도구(Istio 의 mTLS)는 쓰지 않았다.")

q("서버가 죽으면 데이터는 어디로 옮기나?", "옮기지 않는다. 처음부터 다른 서버에 사본을 두고, 하나를 새 주인으로 올린다.", O + C + W, "docs/guide/expert/platform.md §3.4, infra/data-ha/README.md, docs/known-limitations.md 9절", "오퍼레이터는 저장소 운영자의 일을 프로그램으로 만든 것이다. 정해진 시각이 아니라 계속 살핀다.")
text(.6, 1.92, 5.7, .35, "공유 저장 장치 (이 프로젝트는 쓰지 않음)", 14, "gray", bold=True)
z = box(2.3, 4.2, 2.3, .85, "공유 디스크", "pale", "ink", 14, True)
for i in range(3): link(box(.6 + i * 2.0, 2.5, 1.7, .9, f"서버 {i+1}", "pale", "ink", 14, True), 2, z, 0)
text(7.0, 1.92, 5.7, .35, "서버마다 자기 디스크, 사본 세 벌", 14, "teal", bold=True)
for i, (t, f, c) in enumerate([("주인", "teal", "white"), ("사본", "mint", "ink"), ("사본", "mint", "ink")]):
    box(7.0 + i * 2.0, 2.5, 1.7, .9, f"서버 {i+1}\n{t}", f, c, 14, True); box(7.0 + i * 2.0, 3.5, 1.7, .5, "디스크", "pale", "ink", 14)
box(7.0, 4.3, 5.7, .75, "주인을 바꾸는 심판\nPostgreSQL: 오퍼레이터 · Redis: Sentinel · Kafka: 스스로", "ink", "white", 14, True)
base("오퍼레이터는 관리자 일을 대신하는 프로그램이다. PostgreSQL 은 CloudNativePG, Kafka 설치와 설정은 Strimzi 가 맡는다.", "사본이 세 벌이어도 모두 맥 한 대 위에 있다. 맥이 멈추면 함께 멈춘다. 진짜 고가용성은 아니다.")

# ───────────────────────── 2 서비스
D.section("2 서비스")
q("왜 프로그램 하나로 만들지 않고 7개로 나눴나?", "바쁜 부분만 늘리고 고장을 가두기 위해서다. 대신 돈과 좌석을 한 번에 취소할 수 없게 된다.", B, "edudoc/01-big-picture.md §1.2, docs/guide/expert/transactions.md §1", "나누면 좋은 점만 있는 것이 아니다. 뒤에 나오는 사가, Outbox, 추적은 모두 나눴기 때문에 필요해진 기술이다.")
text(.6, 1.95, 5.7, .35, "하나로 만들면", 16, "ink", bold=True)
box(.6, 2.4, 5.7, 1.6, "", "pale", line="ink")
for i, t in enumerate(["조회", "대기열", "주문", "재고", "정산", "알림"]): box(.75 + (i % 3) * 1.83, 2.52 + (i // 3) * .72, 1.74, .64, t, "white", "ink", 14)
text(.6, 4.15, 5.7, 1.1, "좋다: 한 번에 저장하고 한 번에 취소한다\n나쁘다: 조회만 몰려도 전체를 늘려야 한다", 14)
text(7.0, 1.95, 5.7, .35, "나누면 (앞의 게이트웨이까지 7개)", 16, "teal", bold=True)
for i, t in enumerate(["조회 x4", "대기열", "주문 x6", "재고 x6", "정산", "알림"]): box(7.0 + (i % 3) * 1.95, 2.4 + (i // 3) * .85, 1.8, .72, t, "teal" if "x" in t else "mint", "white" if "x" in t else "ink", 14, True)
text(7.0, 4.15, 5.7, 1.1, "좋다: 바쁜 것만 늘리고, 알림이 죽어도 주문은 된다\n나쁘다: 저장소가 나뉘어 되돌리기가 어렵다", 14)
base("숫자는 prod 의 최소 파드 수다. 주문과 재고는 미리 6개를 띄워 데워 둔다.", "나눈다고 빨라지는 것은 아니다. 서비스 사이를 오가는 통신이 새로 생긴다.")

q("Java 프로그램이 메모리 상한에 걸려 죽는 이유", "Java 는 힙 말고도 메모리를 쓴다. 힙을 크게 잡으면 나머지가 상한을 넘긴다.", W + C + M, "TS-148, TS-124, infra/k8s/overlays/prod/kustomization.yaml", "MaxRAMPercentage 는 컨테이너 상한 가운데 힙이 차지할 비율이다. 막대 폭은 최대 허용치의 비율이다. 죽을 때 힙은 450~462MB, 힙 밖이 약 300MB 였다(TS-148). 힙이 다 차기 전에도 죽는다.")
for i, (t, h, f, note, col) in enumerate([("고치기 전 · 75%", 576, "coral", "남는 192 MB 로는 모자라 두 번 죽었다", "coral"), ("고친 뒤 · 50%", 384, "teal", "나머지가 쓸 384 MB 를 남겼다", "teal")]):
    y = 1.95 + i * 1.65
    text(.6, y, 5, .35, t, 16, col, bold=True)
    w = 9.0 * h / 768
    box(.6, y + .4, w, .75, f"힙(객체를 담는 곳) 최대 {h} MB", f, "white", 14, True, shape="rect")
    box(.6 + w, y + .4, 9.0 - w, .75, "나머지", "sand", "ink", 14, True, shape="rect")
    text(9.8, y + .45, 2.9, .75, note, 14, col, bold=True)
arrow(9.6, 5.35, 9.6, 4.85, "ink"); text(6.3, 5.0, 3.2, .35, "컨테이너 상한 768 MB", 14, "ink", "r", True)
base("감사 기록 서비스가 실제로 이렇게 죽었다(TS-148). 힙이 가득 차지 않아도 나머지(스레드, 코드, 측정 도구)가 커지면 죽는다.", "'Java 메모리 부족 오류'와 다르다. 이것은 리눅스가 밖에서 강제로 끝낸 것이라 프로그램 로그가 남지 않을 수 있다.", 5.55)

q("앞문이 왜 두 개인가: Nginx 와 게이트웨이", "Nginx 는 빠르게 거르고, Spring 게이트웨이는 내용을 보고 판단한다.", W + C + B, "infra/k8s/base/edge-gateway/nginx.conf, services/edge-gateway, services/queue-service", "입장 토큰은 대기열 서비스가 서명한 표다. 게이트웨이는 서명만 확인하므로 대기열에 다시 물어보지 않는다.")
u = box(.6, 2.75, 1.5, 1.3, "손님", "ink", "white", 16, True)
n = box(2.9, 2.2, 3.3, 2.4, "Nginx\n암호화 풀기 (HTTPS)\n너무 잦은 요청 거절\n같은 조회는 1초 캐시", "sand", "ink", 14, True)
g = box(7.0, 2.2, 3.3, 2.4, "Spring 게이트웨이\n입장 토큰 서명 확인\n서비스로 길 안내\n차단기와 동시 제한", "mint", "ink", 14, True)
s = box(11.1, 2.75, 1.6, 1.3, "서비스", "teal", "white", 16, True)
link(u, 3, n, 1); link(n, 3, g, 1); link(g, 3, s, 1)
icon("nginx", 4.3, 1.75, .45)
text(2.9, 4.75, 3.3, .5, "넘치면 429 (너무 많음)", 14, "coral", "c", True); text(7.0, 4.75, 3.3, .5, "토큰이 없으면 403 (금지)", 14, "coral", "c", True)
base("Nginx 의 1초 캐시를 켜면 초당 5,000건 조회도 받는다. 99% 이상은 Nginx 가 답한 것이라 서비스의 성능으로 세지 않는다.", "입장 토큰은 로그인이 아니다. 줄을 섰다는 것만 증명하고, 그 사람이 누구인지는 모른다.")

q("차단기는 try-catch 와 뭐가 다른가?", "실패가 쌓이면 아예 부르지 않는다. 고장 난 상대를 기다리다 함께 쓰러지는 것을 막는다.", W + C + B + C + M, "services/edge-gateway (GatewayConfig), services/order-payment-service (ResilienceConfig), TS-135", "차단기는 비율로 끊고, 벌크헤드는 동시에 부르는 수를 제한한다. 둘 다 Resilience4j 라이브러리로 만들었다.")
a = box(.6, 2.6, 3.0, 1.3, "닫힘\n평소처럼 부른다", "mint", "ink", 16, True)
b = box(5.1, 2.6, 3.0, 1.3, "열림\n10초 동안 바로 거절", "coral", "white", 16, True)
c = box(9.7, 2.6, 3.0, 1.3, "반쯤 열림\n몇 건만 시험해 본다", "sand", "ink", 16, True)
link(a, 3, b, 1, "coral", "실패나 느림이\n쌓이면", ly=-.75, lw=1.5, pt=14); link(b, 3, c, 1, "gray", "시간이\n지나면", ly=-.75, lw=1.5, pt=14)
arrow(11.2, 3.9, 11.2, 4.5); box(2.1, 4.5, 9.4, .6, "시험이 성공하면 닫힘으로                    실패하면 다시 열림으로", "pale", "ink", 14, True); arrow(2.3, 4.5, 2.3, 3.93); arrow(6.6, 4.5, 6.6, 3.93, "coral")
base("3초 넘은 주문을 '느린 고장'으로 세는 바람에 성공한 주문까지 막았다(TS-135). 주문만 기준을 10초로 올려 고쳤다.", "붙이기만 하면 안전해지는 부품이 아니다. 기준을 잘못 잡으면 차단기가 장애를 만든다.")

q("DB 연결은 많을수록 좋은가?", "아니다. 파드마다 연결을 쥐고 있어서, 파드가 늘면 곱하기로 불어난다. 한도 안인지 미리 계산한다.", W + C + M, "docs/guide/expert/dba.md §2.4, infra/data-ha/overlays/prod/", "연결을 미리 만들어 돌려쓰는 것이 커넥션 풀이다. 이 프로젝트는 HikariCP 를 쓴다. 배포 중에는 파드가 하나 더 떠서 +1 을 한다. 회색 칸은 예약과 운영용 약 11개다. DB 주인이 바뀔 때 읽기 연결이 몰리면 역할별 한도에 먼저 걸릴 수 있다. 시험하지 않았다.")
for i, (t, s, f) in enumerate([("파드당 연결", "15개", "pale"), ("가장 많을 때 파드", "8 + 배포 중 1", "pale"), ("주문 서비스 몫", "135개", "sand")]):
    X = .6 + i * 4.3
    box(X, 2.1, 3.5, 1.4, "", f); text(X + .1, 2.25, 3.3, .35, t, 14, "gray", "c", True); text(X + .1, 2.7, 3.3, .6, s, 24, "ink", "c", True)
    if i < 2: text(X + 3.5, 2.5, .8, .6, "×" if i == 0 else "=", 28, "ink", "c", True)
text(.6, 3.8, 6, .35, "DB 가 받을 수 있는 연결 400개 (회색은 운영용 11개)", 14, "ink", bold=True)
xx = .6
for t, v, f, c in [("재고 135", 135, "teal", "white"), ("주문 135", 135, "gold", "ink"), ("나머지 58", 58, "mint", "ink"), ("운영 11", 11, "gray", "white"), ("여유 61", 61, "pale", "ink")]:
    w = 12.1 * v / 400; box(xx, 4.2, w, .85, t if v > 20 else "", f, c, 14, True, shape="rect", pad=.03); xx += w
base("연결을 돌려쓰는 묶음을 커넥션 풀이라 한다. 가장 많이 늘어도 328개라, 연결을 모아 주는 PgBouncer 는 따로 두지 않았다.", "연결을 늘려도 막힌 곳이 다른 데면 빨라지지 않는다. 기다리는 자리만 옮겨 간다.")

# ───────────────────────── 3 저장소
D.section("3 저장소")
q("저장소가 왜 세 종류나 필요한가?", "빠른 것, 안전한 것, 전해 주는 것이 서로 다르기 때문이다.", B + C + W, "edudoc/03-data-layer.md §3.1, infra/data-ha/README.md", "하나로 다 할 수 없는 이유를 물으면 이 표로 답한다.")
for i, n in enumerate(["postgresql", "redis", "apache-kafka"]): icon(n, 3.1 + i * 3.25, 1.88, .55)
table(2.5, [2.35, 3.25, 3.25, 3.25], [
    ["", "PostgreSQL", "Redis", "Kafka"],
    ["비유", "금고 속 장부", "계산대 옆 메모판", "우체국"],
    ["저장하는 곳", "디스크", "메모리 (디스크에도 기록)", "디스크"],
    ["여기서 맡은 일", "주문, 돈, 최종 좌석 수", "줄 서기, 좌석 빨리 세기", "장부와 알림에 소식 전하기"],
    ["잘하는 것", "틀리지 않고 한 번에 저장", "아주 빠르게 세기", "받는 쪽이 죽어도 쌓아 두기"],
    ["비유가 깨지는 곳", "사본이 있고 주인이 바뀐다", "사본이 늦어 틀릴 수 있다", "읽어도 편지가 남는다"]], .48)
base("좌석은 Redis 로 빨리 세고 PostgreSQL 로 확정한다. 둘의 숫자가 다르면 PostgreSQL 이 맞다.", "Redis 를 '날아가도 되는 캐시'로 보면 안 된다. 여기서는 예약과 줄이 들어 있어서, 멈추면 주문도 멈춘다.", 5.5)

q("@Transactional 이면 다 취소되는 것 아닌가?", "그 DB 안의 일만 취소된다. 울타리 밖은 되돌리는 일을 따로 하며, 이 방식을 사가라고 한다.", B + C + W, "docs/guide/expert/transactions.md §2, services/order-payment-service", "울타리 밖의 일은 되돌리는 동작을 따로 해야 한다. 이것이 사가다. 이 프로젝트의 사가는 주문 서비스가 순서를 지휘하는 방식이다.")
box(.6, 2.0, 5.3, 3.2, "", "mint", line="teal", dash=True); text(.8, 2.08, 4.9, .35, "주문 DB 의 트랜잭션 울타리", 16, "teal", bold=True); icon("postgresql", 5.3, 2.08, .45)
for i, t in enumerate(["주문 저장", "결제 상태 저장", "보낼 편지 저장 (Outbox)"]): box(.9, 2.6 + i * .84, 4.7, .7, t, "white", "ink", 14, True)
text(6.6, 2.05, 6.1, .35, "울타리 밖: 저절로 취소되지 않는다", 16, "coral", bold=True)
for i, (t, r1) in enumerate([("결제사가 돈을 받음", "환불을 부른다"), ("재고 서비스가 좌석을 잡음", "반환 이벤트를 보낸다")]):
    p = box(6.6, 2.6 + i * 1.3, 2.9, 1.0, t, "rose", "ink", 14, True); r2 = box(10.2, 2.6 + i * 1.3, 2.5, 1.0, r1, "sand", "ink", 14, True); link(p, 3, r2, 1, "coral")
base("결제 뒤 저장 전에 죽는 것이 가장 위험하다. 그래서 결제를 시작한다고 먼저 적고, 15분 넘게 열린 결제는 환불한다.", "되돌리기도 실패할 수 있고, 되돌리기 전의 중간 상태가 잠깐 보인다. 트랜잭션의 완전한 대체품이 아니다.")

q("구매 버튼을 두 번 누르면 돈이 두 번 나가나?", "같은 번호표(멱등키)를 달고 오면 한 번만 처리하고, 두 번째에는 처음 답을 다시 준다.", W + C + B, "docs/guide/expert/transactions.md §3.1, services/order-payment-service (IdempotencyStore)", "멱등은 여러 번 해도 결과가 같다는 뜻이다. DB 의 기본키는 같은 값을 두 번 넣을 수 없으므로, 먼저 넣은 요청 하나만 이긴다.")
a = box(.6, 2.0, 2.9, 1.0, "첫 번째 누름\n번호표 A-17", "pale", "ink", 14, True); b = box(.6, 3.9, 2.9, 1.0, "응답이 늦어 다시 누름\n번호표 A-17", "pale", "ink", 14, True)
k = box(4.9, 2.75, 2.8, 1.4, "DB 에 번호표를 적는다\n같은 번호는\n한 번만 들어간다", "ink", "white", 14, True)
c = box(9.1, 2.0, 3.6, 1.0, "먼저 적은 쪽\n결제하고 답을 저장한다", "teal", "white", 14, True); e = box(9.1, 3.9, 3.6, 1.0, "늦은 쪽\n기다렸다가 저장된 답을 받는다", "sand", "ink", 14, True)
link(a, 3, k, 1); link(b, 3, k, 1); link(k, 3, c, 1, "teal"); link(k, 3, e, 1)
base("주문 요청에는 멱등키를 붙인다. 처음 요청이 5초 넘게 안 끝나면 두 번째에는 '처리 중(409)'이라고 답한다.", "버튼을 누를 때마다 번호표를 새로 만들면 막지 못한다. 다시 시도할 때 같은 번호를 써야 한다.")

q("한 줄을 여럿이 고치면 왜 느려지나?", "DB 는 고치는 줄을 잠근다. 좌석 수가 한 줄이면 모두가 그 줄 앞에서 기다린다.", M + C + W, "docs/guide/expert/dba.md §3.1, TS-100·110", "버킷은 좌석 수를 여러 줄로 나눈 것이다. SKIP LOCKED 는 잠긴 줄을 기다리지 않고 건너뛰라는 뜻이다. 그림의 숫자는 예시다.")
text(.6, 1.95, 5.7, .35, "한 줄에 모두 적으면", 16, "coral", bold=True)
r1 = box(4.0, 2.9, 2.3, 1.3, "좌석 1,000\n잠김", "coral", "white", 16, True)
for i in range(4): box(.6 + i * .82, 3.15, .72, .8, f"주문\n{4-i}", "pale", "ink", 12, True)
arrow(3.8, 3.55, 4.0, 3.55, "coral"); text(.6, 4.35, 5.7, .4, "앞 주문이 끝날 때까지 줄을 선다", 14, "gray")
text(7.0, 1.95, 5.7, .35, "여러 줄(버킷)로 나누면", 16, "teal", bold=True)
for i in range(4):
    p = box(7.0, 2.4 + i * .68, 1.7, .58, f"주문 {i+1}", "pale", "ink", 14, True); r2 = box(10.0, 2.4 + i * .68, 2.7, .58, "좌석 250", "mint", "ink", 14, True); link(p, 3, r2, 1, "teal")
base("Redis 가 먼저 세고, 확정은 PostgreSQL 에 적는다. prod 는 이 확정용 좌석 수를 128줄로 나눴고, 줄마다 상한이 있다.", "나누는 것은 공짜가 아니다. 한 줄에 표가 모자라면 여러 줄을 함께 잠가야 한다.")

q("DB 가 죽으면 접속 주소는 누가 바꾸나?", "아무도 바꾸지 않는다. pg-main-rw 라는 이름은 그대로이고, 가리키는 서버가 바뀐다.", W + C + O + C + B, "infra/data-ha/overlays/prod/patch-cnpg.yaml, sre/reports/e3-cnpg-kill-0.2.13/", "동기 복제는 사본 한 대가 받아 적었다고 확인한 뒤에 성공이라고 답하는 것이다. 사본이 하나도 없으면 쓰기를 멈춘다.")
n = box(.6, 3.0, 2.6, 1.2, "이름은 그대로\npg-main-rw", "ink", "white", 16, True)
a = box(4.6, 2.0, 2.6, 1.0, "서버 1 · 주인\n죽음", "rose", "coral", 14, True); b = box(4.6, 4.1, 2.6, 1.0, "서버 2 · 사본\n→ 새 주인", "teal", "white", 14, True)
link(n, 3, a, 1, "coral", dash=True); link(n, 3, b, 1, "teal"); icon("postgresql", 5.65, 3.3, .5)
text(7.9, 1.95, 4.8, .35, "그동안 주문은 27~33초 멈춘다", 16, "ink", bold=True)
for i, (t, f, c) in enumerate([("죽은 것을 알아챈다", "sand", "ink"), ("사본을 주인으로 올린다", "sand", "ink"), ("이름이 새 주인을 가리킨다", "sand", "ink"), ("서비스가 다시 연결한다", "mint", "ink")]): box(7.9, 2.45 + i * .68, 4.8, .58, f"{i+1}. {t}", f, c, 14, True, align="l", pad=.2)
base("사본 한 대가 디스크에 적었다고 확인해야 '성공'이라고 답한다. 그래서 주인이 죽어도 답한 주문이 남는다.", "복제는 무중단이 아니다. 백업도 아니다. 잘못 지운 것은 사본에서도 바로 지워진다.")

q("백업은 VM 스냅샷인가?", "아니다. 하루 한 번 전체를 뜨고, 그 뒤의 변경 기록을 계속 보관해 이어 붙인다.", O, "infra/ops/README.md, infra/data-ha/README.md §3, docs/guide/expert/platform.md §7", "변경 기록이 WAL 이다. Oracle 의 RMAN 과 아카이브 로그를 안다면 같은 생각이다. 저장 위치는 S3 호환 저장소인 SeaweedFS 다.")
b0 = box(.6, 2.3, 2.5, 1.2, "전체 백업\n하루 한 번", "teal", "white", 16, True)
prev = b0
for i in range(4):
    w = box(3.6 + i * 1.75, 2.45, 1.35, .9, f"변경 기록\n{i+1}", "sand", "ink", 14, True); link(prev, 3, w, 1); prev = w
x = box(10.9, 2.3, 1.8, 1.2, "사고!", "coral", "white", 18, True); link(prev, 3, x, 1, "coral")
box(.6, 4.0, 9.9, .95, "복원 = 전체 백업을 풀고 변경 기록을 순서대로 다시 적용한다", "ink", "white", 16, True)
base("임시 DB 로 두 번 되살려 114초와 125초가 걸렸고, 운영 DB 와 값이 같았다. 이 훈련도 명령 하나로 돌린다.", "백업도 같은 맥 안에 있다. 맥을 잃어버리면 백업도 함께 잃는다. 되살려 보지 않은 백업은 없는 것과 같다.")

q("왜 캐시인 Redis 로 좌석을 세나?", "서버가 여러 대라 Java 의 synchronized 로는 못 막는다. Redis 는 한 줄로 서서 하나씩 처리한다.", W + C + B + C + M, "services/inventory-lock-service/src/main/resources/lua/reserve.lua, edudoc/04-transaction-patterns.md §4.2", "Lua 스크립트는 Redis 안에서 끝까지 한 번에 실행된다. 확인하고 빼는 사이에 다른 명령이 끼어들 수 없다.")
text(.6, 1.95, 5.7, .35, "서버마다 자물쇠가 따로라면", 16, "coral", bold=True)
z = box(2.3, 4.3, 2.3, .85, "좌석 1개", "ink", "white", 14, True)
for i in range(3): link(box(.6 + i * 2.0, 2.45, 1.7, 1.1, f"서버 {i+1}\n자물쇠 {i+1}", "rose", "ink", 14, True), 2, z, 0, "coral")
text(7.0, 1.95, 5.7, .35, "Redis 앞에 한 줄로 서면", 16, "teal", bold=True)
for i in range(3): box(7.0 + i * .95, 2.9, .85, .9, f"요청\n{3-i}", "pale", "ink", 14, True)
r = box(10.4, 2.45, 2.3, 1.8, "Redis · Lua\n남았나 확인\n있으면 뺀다", "mint", "ink", 14, True); arrow(9.8, 3.35, 10.4, 3.35, "teal"); icon("redis", 11.3, 1.9, .5)
text(7.0, 4.5, 5.7, .7, "확인과 빼기가 한 동작이라\n다른 요청이 사이에 끼지 못한다", 14, "teal", bold=True)
base("좌석을 5분 동안 맡아 두는 예약, 줄 서기(순서가 있는 집합 ZSET)도 Redis 에 있다. 가득 차면 지우지 않고 거절한다.", "Lua 는 '끼어들기'만 막는다. 사본에 베끼기 전에 죽으면 기록을 잃으므로, PostgreSQL 이 한 번 더 확인한다.")

q("Redis 3대는 데이터를 나눠 갖나?", "아니다. 셋 다 같은 내용이다. 보초 2명이 동의하면 사본 하나가 주인이 된다.", W + C + O + C + M, "infra/data-ha/README.md §2, infra/data-ha/redis-min-replicas.md", "데이터를 나눠 갖는 방식은 Redis Cluster 이고 여기서는 쓰지 않는다. 세 대인 이유는 과반수를 정하기 위해서다. 두 대면 한 대가 죽었을 때 과반을 만들 수 없다.")
for i, (t, f, c, s) in enumerate([("주인", "rose", "coral", "응답 없음"), ("사본", "mint", "ink", "새 주인이 된다"), ("사본", "mint", "ink", "계속 사본")]):
    X = .6 + i * 2.75; box(X, 3.95, 2.45, 1.2, f"Redis {i+1} · {t}\n{s}", f, c, 14, True)
    v = box(X + .25, 2.1, 1.95, .95, f"보초 {i+1}\n" + ("판단 못 함" if i == 0 else "죽었다!"), "pale" if i == 0 else "ink", "ink" if i == 0 else "white", 14, True)
    if i: arrow(X + 1.2, 3.05, 1.9 + i * .2, 3.93, "coral", dash=True)
box(9.1, 2.1, 3.6, 1.3, "3명 중 2명이 동의\n= 과반수, 교체한다", "teal", "white", 16, True)
box(9.1, 3.85, 3.6, 1.3, "보초가 둘뿐이면\n하나만 죽어도 과반을 못 만든다", "sand", "ink", 14, True)
base("주인이 혼자 고립되면 약 10초 뒤부터 쓰기를 거절하게 했다(min-replicas). 잃을 수 있는 양을 줄이는 장치다.", "투표는 새 주인을 두 곳에서 뽑는 것만 막는다. 고립된 옛 주인은 약 10초 쓰기를 더 받을 수 있고, 그 기록은 사라진다.")

q("Kafka 는 읽으면 없어지는 큐가 아닌가?", "아니다. 읽어도 그대로 남고, 읽는 팀마다 책갈피를 따로 꽂는다.", W + C + B, "infra/data-ha/overlays/prod/, edudoc/03-data-layer.md §3.4", "토픽은 편지함, 파티션은 편지함의 칸, 컨슈머 그룹은 읽는 팀, 오프셋은 책갈피다. 순서는 같은 칸 안에서만 지켜진다.")
text(.6, 1.95, 7, .35, "토픽 order.paid (주문이 결제됐다는 편지함)", 16, "ink", bold=True); icon("apache-kafka", 7.6, 1.85, .55)
for r in range(3):
    text(.6, 2.6 + r * .68, .8, .35, f"칸 {r+1}", 14, "gray", bold=True)
    for k in range(6): box(1.4 + k * 1.1, 2.45 + r * .68, 1.02, .58, "3 · 알림" if (r, k) == (0, 2) else "5 · 정산" if (r, k) == (0, 4) else str(k + 1), "sand" if k < 5 - r else "pale", "ink", 14)
for i, (t, s, f, c) in enumerate([("정산 팀", "칸 1 의 5번까지 읽음", "teal", "white"), ("알림 팀", "칸 1 의 3번까지 읽음", "mint", "ink")]):
    box(8.7, 2.45 + i * 1.15, 4.0, 1.0, f"{t}\n{s}", f, c, 14, True)
text(.6, 4.65, 12.1, .6, "노란 편지는 정산 팀이 읽은 것이다. 한 팀은 칸(파티션)을 나눠 맡는다. 칸 수가 한 팀이 동시에 일할 수 있는 최대 인원이다", 14, "gray", bold=True)
base("주문 편지함은 칸이 12개이고 7일 동안 보관한다. 정산과 알림이 같은 편지를 각자 읽는다.", "전체 순서는 보장되지 않는다. 같은 칸 안에서만 순서가 있고, 이 프로젝트의 발송기도 순서를 약속하지 않는다.")

q("Outbox 와 Kafka 면 정확히 한 번 전달되나?", "아니다. 최소 한 번이다. 두 번 온 편지는 받는 쪽이 걸러서 결과만 한 번으로 만든다.", W + C + M, "services/common (OutboxRelay), docs/guide/expert/transactions.md §3.5, infra/data-ha/overlays/prod/patch-kafka.yaml", "멱등키와 이벤트 번호는 다르다. 앞은 손님의 재시도를, 뒤는 Kafka 의 중복을 막는다.")
a = box(.6, 2.3, 2.5, 1.2, "Outbox\n주문과 함께 저장한\n편지를 꺼내 보낸다", "pale", "ink", 14, True); k = box(3.9, 2.3, 2.3, 1.2, "Kafka\n사본 3개 중\n2개 이상 저장", "ink", "white", 14, True)
f1 = box(7.0, 2.3, 2.6, 1.2, "처음 보는\n편지인가?", "sand", "ink", 16, True); y1 = box(10.4, 1.95, 2.3, .85, "장부에 적는다", "teal", "white", 14, True); n1 = box(10.4, 3.1, 2.3, .85, "버린다", "pale", "ink", 14, True)
link(a, 3, k, 1); link(k, 3, f1, 1); link(f1, 3, y1, 1, "teal"); link(f1, 3, n1, 1)
fl = box(7.0, 4.25, 2.6, .85, "처리가 계속 실패", "rose", "coral", 14, True); dq = box(10.4, 4.25, 2.3, .85, "반송함 DLQ", "rose", "coral", 14, True); link(f1, 2, fl, 0, "coral"); link(fl, 3, dq, 1, "coral")
arrow(1.85, 4.15, 1.85, 3.53, "coral", dash=True); text(.6, 4.2, 5.6, .7, "확인 답장을 못 받으면 다시 보낸다.\n그래서 같은 편지가 두 번 갈 수 있다", 14, "coral", bold=True)
base("받은 편지 번호를 장부와 한 트랜잭션에 적는다. Kafka 서버(브로커) 3대 중 1대가 죽어도 계속 받는다.", "저장하고 바로 Kafka 로 보내면 되지 않느냐고 묻는다. 그 사이에 죽으면 편지가 사라진다. Outbox 는 그 틈을 막는다.")

# ───────────────────────── 4 배포와 보안
D.section("4 배포·보안")
q("이 많은 것을 무엇으로 설치하나?", "도구마다 맡은 층이 다르다. 그림은 설치 순서가 아니라 역할의 층이다.", O, "infra/cluster/README.md, secops/README.md, infra/k8s/README.md", "Terraform 과 Ansible 을 함께 쓰는 이유를 따로 기록한 문서는 없다. 여기서는 실제로 맡은 일만 설명한다.")
for i, (ic, t, d, e, f) in enumerate([
        ("kubernetes", "Kustomize", "서비스 7개의 YAML. 공통본에 환경별 차이만 덧붙인다", "주문 파드: dev 는 적게, prod 는 6개부터", "mint"),
        ("helm", "Helm", "남이 만든 프로그램 묶음을 설정만 바꿔 설치한다", "Prometheus, Cilium, Vault", "pale"),
        ("terraform", "Terraform", "울타리를 친다. 자원 한도와 권한", "구역(네임스페이스)별 CPU·메모리", "pale"),
        ("ansible", "Ansible", "서버에 들어가 차례대로 설정한다", "쿠버네티스 설치, 전체 켜기, 복원 훈련", "pale"),
        ("tart", "Tart", "맥 위에 가상 컴퓨터를 만든다", "Ubuntu VM 9대", "sand")]):
    y = 1.9 + i * .69
    box(.6, y, 12.1, .61, "", f); icon(ic, .75, y + .09, .45)
    text(1.4, y + .17, 1.6, .33, t, 16, "ink", bold=True); text(3.0, y + .19, 5.4, .33, d, 14); text(8.5, y + .19, 4.1, .33, e, 14, "gray")
base("모두 '여러 번 실행해도 결과가 같게' 만들었다. 꺼진 VM 9대를 명령 하나로 켜고 점검하는 데 9분 19초가 걸렸다.", "Ansible 은 실행할 때만 맞춘다. 쿠버네티스는 계속 맞춘다. 같은 '자동화'라도 지키는 방식이 다르다.")

q("이미지는 어떻게 만들고 어디에 두나?", "코드를 시험하고, 이미지로 포장한다. 서비스 이미지 7개는 취약점 검사를 통과해야 보관소에 올린다.", W + C + O, "infra/cicd/pipeline.sh, infra/cicd/README.md, services/README.md §6", "GitHub Actions 는 초안만 있고 실행한 적이 없다. 실제로는 맥에서 pipeline.sh 를 돌린다.")
fs = flow(2.3, 1.3, [("코드 시험", "pale", "ink"), ("이미지 만들기\nDocker", "pale", "ink"), ("취약점 검사\nTrivy", "sand", "ink"), ("보관소에 올림\n레지스트리", "mint", "ink"), ("배포 파일의\n버전을 바꿈", "teal", "white")], gap=.5)
icon("docker", fs[1].x + .75, 1.78, .48); icon("trivy", fs[2].x + .75, 1.78, .48)
x = box(fs[2].x - .3, 4.2, 2.6, .9, "심각한 취약점이\n있으면 여기서 멈춤", "rose", "coral", 14, True); link(fs[2], 2, x, 0, "coral")
text(.6, 4.35, 4.5, .7, "이미지에는 jar 와 Java 가 함께 들어 있어\n어느 서버에서나 똑같이 돈다", 14, "gray")
base("처음에는 심각한 취약점 14건으로 멈췄고, 기준을 낮추지 않고 라이브러리를 올려 0건으로 만들었다.", "0건은 영원하지 않다. 12월 6일에 없던 취약점이 22일에 1건 나왔다. 코드가 아니라 취약점 목록이 늘었다(TS-133).")

q("git push 를 하면 바로 배포되나?", "이 프로젝트에서는 아니다. ArgoCD 가 차이를 보여 주고, 사람이 Sync 를 눌러야 바뀐다.", O + C + W + C + M, "infra/cicd/README.md §2, docs/guide/expert/platform.md §3.1", "GitOps 는 Git 에 적힌 것을 배포의 기준으로 삼는 방식이다. 자동 Sync 를 끈 것은 사용자 방침이다.")
g = box(.6, 2.2, 2.6, 1.0, "GitHub main", "pale", "gray", 14, True, "gray", dash=True); s = box(.6, 3.9, 2.6, 1.1, "맥의 작업 폴더를 복사한\nGit 저장소 gitsnap", "sand", "ink", 14, True)
a = box(4.6, 2.9, 3.2, 1.4, "ArgoCD\n적힌 것과 실제를\n비교해 보여 준다", "ink", "white", 16, True); icon("argo", 5.95, 2.3, .5)
k = box(10.1, 2.9, 2.6, 1.4, "클러스터의\n실제 상태", "teal", "white", 16, True)
link(g, 3, a, 1, "gray", "아직 연결 안 함", True, ly=-.55, lx=.2, lw=1.5); link(s, 3, a, 1, "teal", "지금 보는 곳", ly=.45, lx=.1, lw=1.4)
link(a, 3, k, 1, "coral", "사람이 누르면\n맞춘다 (Sync)", ly=-.7, lw=2.0, pt=14)
base("main 에 병합해도 배포되지 않는다. 배포는 버전을 바꾸고, 바뀐 줄을 확인하고, prod 를 손으로 Sync 하는 순서다.", "누가 클러스터를 직접 고치면 ArgoCD 가 '다르다'고 알려 주기만 한다. 저절로 되돌리지는 않는다.")

q("카나리 20%면 손님의 20%만 새 버전을 보나?", "카나리는 새 버전을 일부에만 먼저 내는 방식이다. 요청이 아니라 파드 수로 나눠서 정확히 20%는 아니다.", O + C + M + C + W, "infra/k8s/components/rollouts-canary/, sre/reports/e2-canary-delay-0.2.13/, TS-073", "Argo Rollouts 가 맡는다. 판정은 손님의 요청이 아니라 5초마다 보내는 시험 요청 8개로 한다.")
for r, (t, n, tot) in enumerate([("1단계 20%", 1, 5), ("2단계 50%", 2, 4), ("끝 100%", 4, 4)]):
    y = 1.95 + r * 1.08; text(.6, y + .25, 1.7, .35, t, 16, "ink", bold=True)
    for i in range(tot): box(2.3 + i * 1.05, y, .97, .82, "새것" if i >= tot - n else "옛것", "gold" if i >= tot - n else "teal", "ink" if i >= tot - n else "white", 14, True)
j = box(8.0, 2.2, 4.7, 1.0, "5초마다 시험 요청 8개\n느리거나 실패하면?", "ink", "white", 16, True)
z = box(8.0, 3.95, 4.7, 1.0, "새것을 치우고\n옛것만 남긴다", "rose", "coral", 16, True); link(j, 2, z, 0, "coral")
base("카탈로그 서비스에만 쓴다. 지연을 넣은 뒤 6.4~9.6초, 배포부터는 22~26초 만에 되돌렸다(4회, 부하 없음).", "파드가 4개라 새것 하나를 더 띄워 5개 중 1개로 20%를 만든다. 정확히 20%로 나누려면 서비스 메시 같은 도구가 더 필요하다.")

q("위험한 것은 어디서 걸러지나?", "네 곳에서 거른다. 만들 때, 올릴 때, 통신할 때, 비밀번호를 쓸 때.", O + C + M, "secops/README.md §2·§4·§5, docs/guide/expert/security.md", "Gatekeeper 는 쿠버네티스가 새 물건을 만들기 직전에 규칙을 검사한다. 이미 떠 있는 것을 고치는 백신이 아니다.")
for i, (ic, t, a, b) in enumerate([("trivy", "만들 때 · Trivy", "이미지 속 부품을 공개된\n취약점 목록과 대조한다", "심각하면 배포 중단"), ("open-policy-agent", "올릴 때 · Gatekeeper", "이름표, 버전 표기,\n특권 컨테이너를 검사한다", "어기면 생성 거부"),
                                 ("cilium", "통신할 때 · Cilium", "허락한 상대끼리만\n말하게 한다", "나머지는 차단"), ("vault", "비밀번호 · Vault", "잠깐만 쓰는 DB 계정을\n발급하고 없앤다", "시험만 해 봤다")]):
    X = .6 + i * 3.1; box(X, 1.95, 2.8, 3.3, "", "pale" if i < 3 else "sand"); icon(ic, X + 1.1, 2.1, .6)
    text(X + .1, 2.85, 2.6, .35, t, 14, "teal" if i < 3 else "ink", "c", True); text(X + .15, 3.35, 2.5, .8, a, 14, "ink", "c"); text(X + .1, 4.6, 2.6, .35, b, 14, "coral" if i < 3 else "gray", "c", True)
base("Gatekeeper 는 prod 의 서비스 영역에서만 거부한다. 서비스의 비밀번호는 아직 Vault 가 아니라 쿠버네티스의 비밀 보관함 Secret 에 있다.", "Gatekeeper 가 고장 나면 막지 않고 통과시킨다. 클러스터를 다시 켤 때 아무것도 못 만드는 일을 피하려는 선택이다(TS-093).")

# ───────────────────────── 5 관측
D.section("5 관측")
q("서버가 아픈지 숫자로 어떻게 아나?", "각 프로그램이 자기 숫자를 내걸고, 수집기가 주기적으로 읽어 모은다.", O + C + B, "observability/README.md §1", "수집기는 Grafana Alloy 다. Promtail 은 지원이 끝나 고르지 않았다. 수집기를 하나로 줄이려는 이유도 있었다.")
for i, t in enumerate(["서비스 7개", "DB · Redis · Kafka", "Nginx · 네트워크"]):
    p = box(.6, 1.95 + i * 1.08, 2.7, .88, t, "pale", "ink", 14, True)
    if i == 0: al = box(4.2, 2.6, 2.0, 1.55, "Alloy\n읽어 모은다", "sand", "ink", 16, True)
    link(p, 3, al, 1)
pr = box(7.1, 2.6, 2.3, 1.55, "Prometheus\n시간별로 저장", "ink", "white", 16, True); icon("prometheus", 7.95, 2.0, .5); link(al, 3, pr, 1)
gf = box(10.3, 1.95, 2.4, 1.2, "Grafana\n그래프로 본다", "mint", "ink", 14, True); am = box(10.3, 3.75, 2.4, 1.2, "AlertManager\n경보를 모은다", "rose", "ink", 14, True); link(pr, 3, gf, 1); link(pr, 3, am, 1, "coral")
base("규칙 63개(경보 43, 계산용 20)가 돈다. 외부로 보내지 않는 것이 방침이라 화면을 봐야 안다. 숫자는 3일 동안 보관한다.", "지표는 '몇 건이 느렸다'까지만 알려 준다. 어떤 주문이 왜 느렸는지는 추적과 로그를 봐야 한다.")

q("서비스 7개의 로그를 어떻게 한 주문으로 잇나?", "주문이 들어올 때 번호(trace_id)를 붙이고, 가는 곳마다 그 번호를 넘긴다.", B + C + W + C + O + C + M, "docs/guide/expert/observability.md §3, observability/README.md §2, TS-111", "OpenTelemetry 에이전트가 코드 수정 없이 시간을 잰다. 막대의 길이는 설명을 위한 예시이고 측정값이 아니다.")
for i, (t, x, w, f, c) in enumerate([("게이트웨이", 0, 7.4, "ink", "white"), ("주문 서비스", .4, 6.6, "teal", "white"), ("재고 서비스", 1.0, 1.6, "gold", "ink"), ("결제 저장", 3.0, 2.2, "gold", "ink"), ("정산 (Kafka 뒤)", 7.7, 1.6, "mint", "ink"), ("알림 (Kafka 뒤)", 7.9, 1.2, "mint", "ink")]):
    y = 1.98 + i * .5; text(.6, y + .06, 2.3, .33, t, 14, "ink", bold=True); box(3.0 + x, y, w, .42, "", f)
box(3.0, 5.0, 9.4, .4, "모두 같은 번호 trace_id = 4bf9…", "pale", "ink", 14, True)
arrow(10.55, 1.95, 10.55, 3.9, "coral", dash=True); text(10.75, 2.6, 1.95, .8, "손님은 여기서\n답을 받는다", 14, "coral", bold=True)
base("Kafka 를 건널 때 번호가 끊겼었다. 편지(Outbox)에 번호를 함께 저장해 이었고, 부하 시험의 주문 1,000건이 모두 이어졌다.", "Nginx 캐시가 바로 답한 요청에는 추적이 없다. 프로그램까지 가지 않았기 때문이다.")

q("관측 도구가 왜 이렇게 많은가?", "보는 것이 서로 다르다. 숫자로 알아채고, 추적으로 찾고, 로그로 이유를 읽는다.", O + C + M, "observability/README.md §1·§2, docs/guide/expert/observability.md", "Scouter 를 계속 쓰는 근거는 약하다고 문서에도 적혀 있다. 요청당 CPU 를 더 쓰기 때문에 게이트웨이와 카탈로그에서는 뺐다.")
for i, ic in enumerate(["prometheus", "grafana-tempo", "grafana-loki", "cilium", "scouter"]): icon(ic, .65, 2.5 + i * .55, .42)
table(1.92, [2.3, 3.5, 3.9, 1.8], [
    ["도구", "보는 것", "답하는 질문", "보관"],
    ["Prometheus", "숫자", "언제부터 얼마나 나빠졌나", "3일"],
    ["Tempo", "주문 한 건의 길", "어느 서비스에서 늦었나", "24시간"],
    ["Loki", "로그", "그때 무슨 말을 남겼나", "72시간"],
    ["Hubble", "네트워크 흐름", "누가 누구를 불렀고 막혔나", "잠깐"],
    ["Scouter", "Java 내부", "어떤 메서드가 느린가", "3일"]], .55, x=1.2)
base("Hubble 을 뺀 나머지는 platform 클러스터에 모은다. prod 가 무너져도 그 기록은 볼 수 있다. 단, 같은 맥 위다.", "공짜가 아니다. 측정 프로그램 둘이 카탈로그 요청당 CPU 의 40.5%를 썼다(dev). 그래서 게이트웨이와 카탈로그에서 Scouter 를 뺐다.")

# ───────────────────────── 6 시험
D.section("6 시험")
q("평균은 왜 안 쓰나? p95 는 무엇인가?", "평균은 아주 느린 몇 명을 숨긴다. p95 는 100명을 줄 세웠을 때 95번째 사람의 시간이다.", B, "edudoc/05-testing-and-measurement.md §5.6, sre/README.md §4", "TPS 는 끝낸 주문 수, RPS 는 받은 요청 수다. 점 그림은 개념을 보이는 예시다.")
for i in range(100): box(.6 + (i % 20) * .355, 2.0 + (i // 20) * .44, .29, .29, "", "teal" if i < 94 else "coral", shape="oval")
text(.6, 4.3, 7.0, .35, "빠른 순서로 100명. 95번째 사람이 빨간 쪽에 있다", 14, "ink", bold=True)
box(8.2, 2.0, 4.5, 1.35, "", "pale"); text(8.4, 2.1, 4.1, .35, "평균만 보면", 14, "gray", bold=True); text(8.4, 2.5, 4.1, .75, "94명은 0.1초, 6명은 10초\n평균은 약 0.7초. 괜찮아 보인다", 14)
box(8.2, 3.6, 4.5, 1.35, "", "rose"); text(8.4, 3.7, 4.1, .35, "p95 를 보면", 14, "coral", bold=True); text(8.4, 4.1, 4.1, .75, "95번째 사람의 시간은 10초\n느린 손님이 있다는 것이 드러난다", 14)
base("k6 가 가상 손님(VU) 800명을 만들어 동시에 주문한다. 주문 처리량(TPS)과 p95, 실패율(503, 지금은 못 받음)을 함께 본다.", "캐시를 켜고 잰 값과 끄고 잰 값은 다른 시험이다. 숫자를 볼 때는 조건을 먼저 확인한다.")

q("일부러 고장 내는 이유와 방법", "평소 시험이 통과해도 고장 났을 때 맞는지는 모른다. 그래서 진짜로 고장 낸다.", M + C + B, "sre/chaos/, docs/guide/expert/transactions.md §4, sre/reports/e7-refund-drill/, edudoc/05 §5.2", "Testcontainers 는 시험할 때마다 진짜 DB, Redis, Kafka 를 일회용으로 띄운다. 가짜로 흉내 내지 않는다.")
for i, (ic, t, a, b) in enumerate([("testcontainers", "코드를 고칠 때마다", "Testcontainers", "진짜 DB·Redis·Kafka 를\n잠깐 띄워 동시에 때려 본다"), ("grafana-k6", "올린 뒤에", "k6", "가상 손님을 몰아\n어디까지 버티는지 본다"), ("chaos-mesh", "부하 중에", "Chaos Mesh", "DB, Redis, Kafka, 서비스의\n파드를 죽이거나 느리게 한다")]):
    X = .6 + i * 4.13; b0 = box(X, 1.95, 3.84, 2.55, "", ["pale", "sand", "rose"][i]); icon(ic, X + .2, 2.1, .6); text(X + .95, 2.12, 2.8, .3, t, 14, "gray", bold=True); text(X + .95, 2.42, 2.8, .4, a, 18, "ink", bold=True); text(X + .2, 3.1, 3.44, .9, b, 16)
box(.6, 4.72, 12.1, .52, "끝나면 항상 센다: 좌석이 더 팔렸나 · 돈을 두 번 받았나 · 장부가 맞나", "ink", "white", 14, True)
base("첫 버전에서 Redis 를 45초 멈추니 600석에 814장이 팔렸다. PostgreSQL 에 좌석 상한을 둔 뒤 같은 시험에서 초과는 0장이다.", "'강제로 삭제'해도 프로그램이 정상 종료할 수 있다. 정말로 죽이려면 Chaos Mesh 로 바로 끊어야 했다.")

# ───────────────────────── 7 정리
D.section("7 정리")
D.slide("왜 다른 것이 아니라 이것인가", "이유를 적어 둔 선택과 적어 두지 않은 선택을 나눴다. 없는 이유를 지어내지 않는다.", "TS-011·013·073·093·110·121, observability/README.md §1, secops/README.md §8, edudoc/03·04", "아래쪽 줄을 물으면 '비교 기록을 남기지 않았다'고 먼저 답하고, 일반적인 차이를 말한다.")
table(1.9, [3.0, 3.0, 6.1], [
    ["고른 것", "비교한 것", "기록된 이유"],
    ["NodePort", "LoadBalancer 가상 IP", "맥의 가상 네트워크가 가상 IP 를 막았다"],
    ["SeaweedFS", "MinIO", "MinIO 공식 이미지를 받을 수 없었다"],
    ["Alloy", "Promtail, 수집기 여러 개", "Promtail 은 지원 종료, Alloy 하나로 줄일 수 있다"],
    ["동기 복제 유지", "끄고 빠르게", "끄면 성공이라고 답한 주문을 잃을 수 있다"],
    ["Redis 로 재고 세기", "DB 행 잠금", "행 잠금은 기다리는 동안 DB 연결을 쥐고 있다"],
    ["서비스 메시 없음", "Istio", "메모리 여유가 작다"]], .5)
box(.6, 5.6, 12.1, 1.2, "", "sand")
text(.8, 5.68, 11.7, .35, "비교한 기록이 없는 것", 14, "ink", bold=True)
text(.8, 6.04, 11.7, .7, "Kafka 와 RabbitMQ · PostgreSQL 과 MySQL · Cilium 과 Calico · ArgoCD 와 Flux · Gatekeeper 와 Kyverno · Tempo 와 Jaeger\n폐기한 옛 문서에 비교표가 일부 있지만 근거로 쓰지 않는다", 14)

D.slide("있다고 말하면 안 되는 것", "이름은 나오지만 쓰지 않거나, 일부만 쓰는 기술이다.", "secops/README.md §8, docs/guide/expert/security.md §3.6, infra/cicd/README.md", "면접에서 과장하면 바로 드러나는 부분이다. 먼저 말하는 편이 낫다.")
table(1.95, [2.9, 2.2, 7.0], [
    ["기술", "실제 상태", "정확히 말하면"],
    ["Vault", "시험만", "dev DB 의 임시 계정 발급과 폐기만 해 봤다. 서비스는 쓰지 않는다"],
    ["Scouter", "일부", "prod 의 서비스 5개만. 게이트웨이와 카탈로그는 제외"],
    ["카나리", "일부", "카탈로그 서비스에만 적용"],
    ["GitHub Actions", "실행 안 함", "초안만 있다. 실제로는 맥에서 pipeline.sh 를 돌린다"],
    ["Istio · mTLS", "없음", "서비스 사이의 통신은 암호화하지 않는다"],
    ["Keycloak · 로그인", "없음", "입장 토큰은 줄을 섰다는 증명이지 신원 확인이 아니다"],
    ["실제 결제", "없음", "진짜 결제사 대신 흉내 내는 부품을 썼다. '중복결제 0'은 주문 DB 의 기록 기준이다"]], .6,
    colors={(r, 1): c for r, c in zip(range(1, 8), ["ink", "ink", "ink", "coral", "coral", "coral", "coral"])})

D.slide("흔한 오해 여덟 가지", "왼쪽처럼 생각했다면 해당 장을 다시 본다.", "이 덱의 각 장", "청중에게 왼쪽만 먼저 보여 주고 맞는지 물어봐도 좋다.")
table(1.92, [5.3, 5.6, 1.2], [
    ["오해", "실제", "장"],
    ["컨테이너는 작은 VM 이다", "커널을 함께 쓰는 포장된 프로그램이다", str(at("VM 안에"))],
    ["파드를 늘리면 빨라진다", "CPU 가 남아 있을 때만 그렇다", str(at("파드를 늘리면"))],
    ["차단기를 붙이면 안전하다", "기준이 틀리면 정상 주문을 막는다", str(at("차단기"))],
    ["Redis 는 캐시라 날아가도 된다", "여기서는 예약과 줄이 들어 있다", str(at("세 종류"))],
    ["복제했으니 백업도 됐다", "잘못 지운 것도 바로 복제된다", str(at("접속 주소"))],
    ["Kafka 는 한 번만, 순서대로 온다", "최소 한 번이고, 순서는 칸 안에서만", f"{at('없어지는 큐')}·{at('정확히 한 번')}"],
    ["Git 에 합치면 배포된다", "여기서는 사람이 Sync 해야 한다", str(at("git push"))],
    ["카나리 20%는 정확히 20%다", "파드 수로 나눈 대략의 값이다", str(at("카나리"))]], .54)

D.slide("스스로 답해 보기", "한두 문장으로 답할 수 있으면 이 프로젝트의 배경을 이해한 것이다. 괄호는 답이 있는 장이다.", "페르소나 '기술 면접관'의 질문", "답은 각 장의 본문과 '헷갈리기 쉬운 점'에 있다.")
Q = [f"requests 를 지켰는데 왜 서버 메모리가 터졌나? ({at('requests')})", f"연결 풀을 키우면 빨라지나? ({at('DB 연결')})", f"울타리 밖의 결제는 어떻게 되돌리나? ({at('@Transactional')})", f"좌석 수를 왜 128줄로 나눴나? ({at('한 줄을')})", f"동기 복제인데 왜 멈추는 시간이 있나? ({at('접속 주소')})",
     f"Lua 가 막는 것과 못 막는 것은? ({at('좌석을 세나')})", f"Redis 보초는 왜 셋인가? ({at('Redis 3대')})", f"두 번 온 편지는 누가 거르나? ({at('정확히 한 번')})", f"Gatekeeper 가 고장 나면? ({at('위험한 것')})", f"추적 번호는 Kafka 를 어떻게 건너나? ({at('한 주문으로')})"]
for i, t in enumerate(Q): box(.6 + (i % 2) * 6.2, 1.95 + (i // 2) * .95, 5.9, .78, t, "mint" if i % 2 == 0 else "sand", "ink", 16, True, align="l", pad=.25)

D.slide("더 깊이 보려면", dark=True, notes="이 덱 다음에 볼 자료다.")
for i, (t, b) in enumerate([("프로젝트 이야기", "HUMAN/00"), ("저장소와 거래를 자세히", "HUMAN/06 · edudoc/"), ("측정 결과", "HUMAN/01"), ("분야별 전문가 문서", "docs/guide/expert/"), ("용어집", "edudoc/07-glossary.md"), ("겪은 문제", "docs/troubleshooting/")]):
    box(.8 + (i % 3) * 3.95, 3.4 + (i // 3) * 1.35, 3.65, 1.1, f"{t}\n{b}", "white", "ink", 16, True)

D.save(OUT, sys.argv[1] if len(sys.argv) > 1 else None)
print(f"{OUT.name}: 슬라이드 {D.n}장, 문제 {len(PROBLEMS)}건")
for p in PROBLEMS:
    print(" -", p)
sys.exit(1 if PROBLEMS else 0)
