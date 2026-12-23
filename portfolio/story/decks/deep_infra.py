#!/usr/bin/env python3
"""인프라 심화 덱. 쿠버네티스를 아는 플랫폼·인프라 운영자가 매니페스트와 사고 기록까지 파고들 때 본다.

    python3 portfolio/story/decks/deep_infra.py [미리보기 PNG 폴더]

개념 설명은 infra_operator.py(입문)에 있고 여기서는 되풀이하지 않는다. 발췌한 설정은 출처 줄의 파일에서 옮겼다.
합계는 `kubectl kustomize infra/k8s/overlays/prod` 결과로 계산했다. 원본을 고치면 여기도 고친다.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from deckkit import PROBLEMS, Deck, M  # noqa: E402

OUT = Path(__file__).resolve().parent / "DEVOPS_deep_infra.pptx"
D = Deck("인프라 심화: 설정과 사고 기록까지")
box, text, link, arrow, table, flow, icon = D.box, D.text, D.link, D.arrow, D.table, D.flow, D.icon
PX, PY, PH = .6, 5.62, 1.3


def notes2(a_t, a, b_t, b, fa="mint", fb="sand"):
    """아래쪽 두 상자. 왼쪽은 읽는 법, 오른쪽은 약한 곳이나 모르는 것."""
    for x, t, s, f in ((.6, a_t, a, fa), (6.8, b_t, b, fb)):
        box(x, PY, 5.9, PH, "", f)
        text(x + .2, PY + .09, 5.5, .3, t, 14, "coral" if f == "rose" else "teal" if f == "mint" else "ink", bold=True)
        text(x + .2, PY + .4, 5.5, .84, s, 14)


def code(x, y, w, h, path, body, pt=12):
    """설정 발췌. 줄을 바꾸지 않으므로 칸보다 넓으면 빌드를 실패시킨다."""
    box(x, y, w, h, "", "ink")
    text(x + .18, y + .1, w - .36, .26, path, 12, "gold", bold=True)
    for ln in body.split("\n"):
        if M.width(ln, pt) > w - .36:
            PROBLEMS.append(f"슬라이드 {D.n}: 발췌한 줄이 칸보다 넓다: {ln!r}")
    text(x + .18, y + .42, w - .36, h - .5, body, pt, "white")


def head(x, y, w, t, color="ink"):
    text(x, y, w, .32, t, 16, color, bold=True)


def hbar(x, y, h, scale, parts, pt=14):
    """값에 비례하는 가로 막대. parts = (값, 글, 채움, 글자색)"""
    for v, t, f, c in parts:
        box(x, y, v * scale, h, t, f, c, pt, True, shape="rect", pad=.04)
        x += v * scale
    return x


def story(title, lead, src, cards4, notes=""):
    """사고 기록: 증상 → 헷갈리게 한 것 → 증거 → 고침"""
    D.slide(title, lead, src, notes)
    w, g = 2.75, .367
    bs = []
    for i, ((t, b), f, c) in enumerate(zip(cards4, ("rose", "sand", "pale", "mint"), ("coral", "ink", "ink", "teal"))):
        x = .6 + i * (w + g)
        bs.append(box(x, 1.9, w, 2.05, "", f))
        text(x + .16, 2.0, w - .32, .32, ("증상", "헷갈리게 한 것", "증거", "고친 것")[i], 16, c, bold=True)
        text(x + .16, 2.38, w - .32, 1.5, b if not t else f"**{t}**\n{b}", 14)
    for a, b in zip(bs, bs[1:]):
        link(a, 3, b, 1)


# ───────────────────────── 시작
D.section("시작")
D.slide("인프라 심화: 설정과 사고 기록까지", dark=True, notes="쿠버네티스를 아는 사람용이다. 개념이 처음이면 DEVOPS_infra_operator 를 먼저 본다. 프로젝트의 동기와 결과는 HUMAN/00 에 있다.")
text(.8, 3.3, 11.4, 1.2, "매니페스트, 계산식, 측정값, 틀렸던 판단을 한 장씩 판다.\n개념 설명은 입문 덱 DEVOPS_infra_operator 에 있다.", 20, "white")
text(.8, 6.3, 11.4, .4, "2026-12-24 저장소 기준 · 설정 발췌는 필요한 줄만 고르고 일부는 한 줄로 합쳤다. 붙여 쓰지 말고 출처 파일을 연다", 14, "white")

D.slide("먼저 결론: 파드 장애는 견디고, 맥 장애는 못 견딘다", "고가용성 환경이 아니라 장애를 연습하는 환경이다. 아래 네 가지를 알고 나머지를 읽는다.",
        "docs/guide/expert/platform.md §1·§7, sre/reports/README.md, docs/open-issues.md", "Gate 5 는 처리량, 조회 지연, 7개 동시 확장 목표를 못 채워 FAIL 이다. 목표는 낮추지 않았다.")
for i, (t, b, p, f, c) in enumerate([
        ("견딘다", "PG, Redis, Kafka 파드 하나가 죽어도 자동으로 이어받는다. 응답한 주문의 유실은 관측되지 않았다", "12~17쪽 · 24쪽", "mint", "teal"),
        ("못 견딘다", "맥과 prod 컨트롤 플레인이 하나뿐이고, 공용 서비스는 platform-w1 주소 하나로 쓴다. 백업도 같은 맥에 있다", "31쪽", "rose", "coral"),
        ("가장 먼저 바닥난다", "맥에서는 CPU, prod 워커 안에서는 메모리다. 부하 시험은 워커 메모리 85% 에서 멈춘다", "3쪽 · 11쪽 · 26쪽", "sand", "ink"),
        ("못 채운 목표", "쓰기 500 TPS 에 178~200 TPS, 5xx 1.45~2.05%. Gate 5 는 FAIL 이고, 목표를 낮추지 않았다", "26쪽 · 31쪽", "pale", "ink")]):
    x, y = .6 + (i % 2) * 6.2, 1.95 + (i // 2) * 2.4
    box(x, y, 5.9, 2.15, "", f)
    text(x + .25, y + .18, 5.4, .4, t, 20, c, bold=True)
    text(x + .25, y + .7, 5.4, .85, b, 16)
    text(x + .25, y + 1.7, 5.4, .3, p, 14, "gray", bold=True)

# ───────────────────────── 1 바탕
D.section("1 바탕")
D.slide("VM 9대의 계산: 메모리는 막고, CPU 는 넘긴다", "사전 점검은 메모리 예산을 넘으면 실패하지만, CPU 초과는 출력만 한다.",
        "infra/cluster/clusters.conf, infra/cluster/scripts/00-preflight.sh, CLAUDE.md §1-1", "막대 길이는 값에 비례한다. 메모리 8.6in = 128GB, CPU 8.6in = 36.")
head(.6, 1.9, 5, "메모리 (GB)")
s = 8.6 / 128
text(.6, 2.42, 1.9, .3, "맥 128", 14, bold=True)
hbar(2.6, 2.3, .55, s, [(128, "물리 메모리 128", "pale", "ink")])
text(.6, 2.97, 1.95, .56, "예산 95\n(VM 71 + 예비 24)", 14, bold=True)
hbar(2.6, 2.97, .55, s, [(19, "platform 19", "gold", "ink"), (13, "dev 13", "mint", "ink"), (39, "prod 39", "teal", "white"), (24, "맥 예비 24", "gray", "white")])
head(.6, 3.75, 5, "CPU (코어)")
s = 8.6 / 36
text(.6, 4.22, 1.9, .3, "맥 16", 14, bold=True)
hbar(2.6, 4.1, .55, s, [(16, "물리 코어 16", "pale", "ink")])
text(.6, 4.89, 1.9, .3, "VM 합 36", 14, bold=True)
hbar(2.6, 4.77, .55, s, [(10, "platform 10", "gold", "ink"), (6, "dev 6", "mint", "ink"), (20, "prod 20", "teal", "white")])
text(6.65, 4.22, 4.5, .3, "VM 합은 물리 코어의 2.25배다", 14, "coral", bold=True)
notes2("노드 크기", "컨트롤 플레인 3대는 2 vCPU · 3GB, prod 워커 3대는 6 vCPU · 12GB, platform 워커 2대는 4 · 8, dev 워커는 4 · 10.",
       "여기서 생긴 한계", "쓰기 부하 중 맥의 유휴 CPU 는 0~2% 였다. 그런데 VM 이 보는 steal 은 0% 라서 이 부족이 드러나지 않는다(26쪽).", fb="rose")

D.slide("주소 계획: 겹치지 않는 대역과 고정 NodePort", "클러스터 사이는 파드 IP 로 통하지 않는다. platform-w1 의 고정 포트로만 만난다.",
        "docs/platform-contract.md §1, CONTRACTS.md §4, infra/cluster/networks.conf, HOWTOUSE.md §3", "ArgoCD 의 HTTP 30080 은 차트 기본값으로 열려 있고 계약상 쓰지 않는다. dev PostgreSQL 30532 는 Vault 가 동적 계정을 만드는 통로다.")
table(1.9, [1.35, 1.6, 1.75], [["클러스터", "파드", "Service"], ["platform", "10.10.0.0/16", "10.110.0.0/16"], ["dev", "10.20.0.0/16", "10.120.0.0/16"], ["prod", "10.40.0.0/16", "10.140.0.0/16"]], rh=.42)
text(.6, 3.68, 4.8, .32, "노드 대역은 Tart NAT 192.168.67.0/24", 14, "gray", bold=True)
table(4.1, [1.35, 1.6, 1.75], [["바깥 접점", "HTTPS", "HTTP"], ["dev", ".31:30843", ":30880"], ["prod", ".33:30843", ":30880"]], rh=.42)
head(5.75, 1.9, 6.9, "platform-w1 · 192.168.67.28 에 모인 포트", "teal")
ps = [("30500", "이미지 레지스트리"), ("30900", "S3 백업(SeaweedFS)"), ("30317 · 30318", "OTel gRPC · HTTP"), ("30610", "Scouter TCP + UDP"), ("30909", "Prometheus 수신"), ("30310", "Loki"), ("30300", "Grafana"), ("30443", "ArgoCD HTTPS"), ("30820", "Vault TLS")]
for i, (p, t) in enumerate(ps):
    x, y = 5.75 + (i % 3) * 2.35, 2.35 + (i // 3) * 1.03
    box(x, y, 2.2, .88, f"**{p}**\n{t}", "mint", "ink", 14)
notes2("왜 LoadBalancer 가 아닌가", "Softnet 이 DHCP 로 받지 않은 IP 의 송신을 막는다. Cilium 의 VIP 대역은 설정만 남기고 이 맥에서는 쓰지 않는다(25쪽).",
       "약한 곳", "이 주소는 DHCP 로 받은 값이다. 바뀌면 이미지 받기, WAL 보관, 관측이 함께 끊긴다. status.sh 가 변경을 찾는다.")

D.slide("패킷 하나의 길: 주문 요청이 DB 에 닿기까지", "NodePort 로 들어온 뒤로는 모두 Service 이름이다. 구간마다 정책이 양쪽에서 검사한다.",
        "infra/k8s/base/edge-gateway/service.yaml, secops/policies/cilium/11·13·15, secops/policies/cilium-data/20, infra/cluster/helm-values/cilium-common.yaml", "소스가 노드로 바뀌는 SNAT 가 있어 게이트웨이 정책은 world 뿐 아니라 host 와 remote-node 도 허용한다.")
fs = []
for i, (t, f, c) in enumerate([("클라이언트\n(맥의 k6)", "ink", "white"), ("노드 .33\nNodePort\n30843", "sand", "ink"), ("게이트웨이 파드\nNginx 8443\n→ Spring 8081", "teal", "white"), ("주문 서비스\n8080", "teal", "white"), ("pg-main-rw\n5432", "ink", "white")]):
    fs.append(box(.6 + i * 2.525, 2.1, 2.0, 1.25, t, f, c, 14, True))
for a, b in zip(fs, fs[1:]):
    link(a, 3, b, 1)
for x, w, t in ((3.125, 4.525, "Cilium eBPF 가 kube-proxy 를 대신한다"), (8.175, 4.525, "다른 노드의 파드로는 VXLAN 터널")):
    box(x, 3.5, w, .4, t, "pale", "ink", 14, True)
head(.6, 4.08, 8, "구간마다 두 번 검사한다")
for i, (a, b) in enumerate([("게이트웨이 ← 바깥", "8443 · 8080"), ("게이트웨이 → 주문", "8080 나가기"), ("주문 ← 게이트웨이", "8080 들어오기"), ("주문 → pg-main", "5432 나가기"), ("pg-main ← 주문", "5432 들어오기")]):
    box(.6 + i * 2.46, 4.5, 2.26, .85, f"{a}\n{b}", "mint", "ink", 14)
notes2("막혔을 때 보는 곳", "hubble observe 의 DROPPED 와 정책 이름을 본다. 흐름 기록은 금방 덮인다(약 1분). 재현하면서 봐야 한다(TS-043).",
       "모르는 것", "연결을 재사용하므로 새 파드에 요청이 고르게 간다는 보장이 없다. 주문 경로에는 L7 정책이 없어 Hubble 에 HTTP 경로와 상태가 안 보인다. L7 은 카탈로그의 GET 제한뿐이다.")

D.slide("네트워크 정책: 기본 차단 위에 양방향으로 연다", "빈 규칙은 '그 방향은 아무것도 허용하지 않는다'는 뜻이다. 서비스별 정책이 그 위에 길을 연다.",
        "secops/policies/cilium/00-default-deny-all.yaml, 15-order-payment-service.yaml, cilium-data/dev/40-postgres-vault-nodeport.yaml, secops/README.md §4", "발췌에서 주석과 라벨을 뺐다. 정책 시험은 netpol-verify.sh prod 18/18 통과(2026-12-04 기록, observability/README.md).")
code(.6, 1.9, 3.7, 1.82, "00-default-deny-all.yaml", "spec:\n  endpointSelector: {}\n  ingress:\n    - {}\n  egress:\n    - {}")
code(.6, 3.85, 3.7, 1.6, "15-order-payment… egress 일부", "- toEndpoints:\n    - matchLabels:\n        \"cnpg.io/cluster\": pg-main\n  toPorts:\n    - ports: [{port: \"5432\"}]")
c = box(7.35, 2.65, 2.5, 1.9, "주문 서비스\n파드", "teal", "white", 16, True)
text(4.6, 1.9, 2.4, .32, "들어오기", 16, "ink", bold=True)
text(10.3, 1.9, 2.4, .32, "나가기", 16, "ink", bold=True)
for i, t in enumerate(["게이트웨이\n→ 8080", "노드(프로브)\n→ 8081", "monitoring NS\n→ 8081"]):
    b = box(4.6, 2.3 + i * 1.06, 2.1, .9, t, "sand", "ink", 14, True)
    link(b, 3, c, 1)
for i, t in enumerate(["kube-dns : 53", "PostgreSQL : 5432", "Kafka : 9092", "재고 : 8080", ".28 : 30317·30610"]):
    b = box(10.4, 2.3 + i * .636, 2.3, .52, t, "mint", "ink", 14, True)
    link(c, 3, b, 1)
notes2("새 워크로드를 넣을 때", "정책을 함께 넣지 않으면 DNS 부터 막힌다. 카나리 분석 Job 이 이렇게 막혀 정상 배포까지 실패로 판정됐다(TS-036).",
       "약한 곳", "길만 막는다. 관측으로 나가는 통신은 평문이고 인증이 없다. dev PG 의 30532 는 platform 노드 3대에서만 받고, 그 뒤는 비밀번호뿐이다.")

D.slide("데이터 계층 접근표: 누가 어디에 붙을 수 있나", "포트는 Redis 6379·26379, PostgreSQL 5432, Kafka 9092 다. — 로 적은 조합은 막힌다.",
        "secops/policies/cilium-data/10-redis.yaml, 20-postgres.yaml, 30-kafka.yaml, prod/40-postgres-backup-egress.yaml")
rows = [["접근하는 쪽", "Redis", "PostgreSQL", "Kafka"], ["게이트웨이", "허용", "—", "—"], ["대기열", "허용", "—", "—"], ["카탈로그", "허용", "허용", "—"], ["재고", "허용", "허용", "허용"], ["주문", "—", "허용", "허용"], ["정산 · 알림", "—", "허용", "허용"], ["Alloy(수집기)", "6379 만", "9187 만"  , "허용"]]
table(1.9, [2.0, 2.05, 1.9, 1.5], rows, rh=.44, colors={(r, c): ("teal" if rows[r][c] != "—" else "gray") for r in range(1, 8) for c in range(1, 4)})
head(8.45, 1.9, 4.2, "PostgreSQL 이 나가는 길")
for i, (t, d) in enumerate([("DNS 53", "이름 찾기"), ("pg-main 5432 · 8000", "복제와 상태 확인"), ("API 서버 6443", "승격과 상태 보고"), (".28 : 30900 (prod 만)", "WAL 과 백업 보관")]):
    box(8.45, 2.34 + i * .78, 4.25, .66, f"**{t}**   {d}", "mint", "ink", 14, align="l", pad=.2)
notes2("오퍼레이터의 길도 필요하다", "cnpg-system 은 PG 의 8000 번으로, strimzi-system 은 브로커의 9090·9091·8443 으로 들어온다. 나가는 길은 Redis 가 DNS 와 자기끼리, Kafka 는 여기에 API 서버까지다.",
       "실제로 빠뜨렸던 것", "브로커가 API 서버로 나가는 길이 없었다. 떠 있는 브로커는 멀쩡했고, 다시 뜬 브로커만 죽었다(29쪽).", fb="rose")

# ───────────────────────── 2 자원
D.section("2 자원")
D.slide("배치 규칙: 데이터는 엄격하게, 앱은 느슨하게", "데이터 3종은 노드마다 하나씩만 뜬다. 앱은 되도록 나누되 안 되면 몰려도 뜬다.",
        "infra/data-ha/overlays/prod/, infra/k8s/overlays/prod/kustomization.yaml, docs/guide/expert/platform.md §3.3~3.4", "그림의 주 서버 위치는 예시다. 장애 때마다 바뀐다. 노드 하나를 통째로 끈 시험 기록은 없다.")
for i in range(3):
    x = .6 + i * 2.3
    box(x, 1.9, 2.15, 3.5, "", "pale")
    text(x, 1.98, 2.15, .3, f"prod-w{i+1}", 14, "gray", "c", True)
    for j, (t, a, b2) in enumerate([("PG", "주", "사본"), ("Redis", "주", "사본"), ("Kafka", "브로커", "브로커")]):
        box(x + .15, 2.35 + j * .68, 1.85, .56, f"{t} · {a if i == 0 else b2}" if t != "Kafka" else f"Kafka · {i}", "teal" if (i == 0 and t != "Kafka") else "ink" if t == "Kafka" else "white", "white" if (i == 0 or t == "Kafka") else "ink", 14, True, line=None if (i == 0 or t == "Kafka") else "teal")
    box(x + .15, 4.45, 1.85, .8, "앱 파드들\n(쏠릴 수 있음)", "sand", "ink", 14)
table(1.9, [1.55, 1.65, 1.8], [["대상", "분산 규칙", "PDB 최소 가용"], ["PG · Kafka", "노드당 1 필수", "오퍼레이터 관리"], ["Redis", "노드당 1 필수", "2"], ["정산 · 알림", "되도록 분산", "1"], ["나머지 앱 5", "되도록 분산", "2"]], rh=.46, x=7.7)
code(7.7, 4.35, 5.0, 1.08, "prod overlay · 앱 공통", "maxSkew: 1\nwhenUnsatisfiable: ScheduleAnyway")
notes2("노드 하나를 잃으면(설정에서 추론)", "앱은 다른 노드로 간다. 데이터 3종은 갈 곳이 없어 2/3 로 버틴다. 볼륨도 local-path 라 노드에 묶여 있다.",
       "drain 이 멈출 수 있다", "빈 노드가 없는데 PDB 가 있다. 정비 절차가 저장소에 없다. PDB 는 OOM 이나 프로브 재시작을 막지 못한다.")

D.slide("requests 합계: 쿼터를 다 쓰면 80% 규칙을 넘는다", "워커 3대가 줄 수 있는 메모리는 34.6Gi 다. 앱 쿼터와 데이터 계층만 더해도 85% 다.",
        "infra/k8s/overlays/prod(렌더 결과 합산), secops/terraform/variables.tf, docs/evidence/phase0/top-nodes.txt, CONTRACTS.md §3", "막대 길이는 메모리에 비례한다(7.9in = 34.6Gi). 데이터 9.3Gi 는 platform.md §3.3 의 계산값이다. 데이터 네임스페이스의 쿼터는 14Gi 다. 7개가 모두 최대가 되는 구성은 쿼터가 먼저 막는다.")
s = 7.9 / 34.6
rows = [("줄 수 있는 양", 34.6, "워커 3대 34.6Gi", "pale", "ink", None), ("평소", 14.3, "앱 14.3", "teal", "white", 9.3), ("쿼터를 다 쓰면", 20, "앱 20.0", "teal", "white", 9.3), ("7개 모두 최대", 26.25, "앱 26.3 (쿼터 초과)", "coral", "white", 9.3)]
for i, (n, v, t, f, c, d) in enumerate(rows):
    y = 2.3 + i * .72
    text(.6, y + .12, 1.9, .3, n, 14, bold=True)
    hbar(2.6, y, .54, s, [(v, t, f, c)] + ([(d, f"데이터 {d}", "gold", "ink")] if d else []))
text(10.9, 3.14, 1.8, .3, "23.6Gi · 68%", 14, bold=True)
text(10.9, 3.86, 1.8, .3, "29.3Gi · 85%", 14, "coral", bold=True)
text(10.9, 4.58, 1.8, .3, "35.6Gi · 103%", 14, "coral", bold=True)
x80 = 2.6 + 34.6 * .8 * s
box(x80, 2.2, .03, 2.95, "", "coral", shape="rect")
text(x80 - 1.5, 1.86, 3.0, .3, "80% 규칙 27.7Gi", 14, "coral", "c", True)
text(2.6, 5.17, 9.8, .3, "CPU 는 18코어 중 평소 앱 8.2 + 데이터 3.6, 쿼터 13. 메모리가 먼저 찬다", 14, "gray", bold=True)
notes2("쿼터의 근거", "쓰기 최대 구성(18.4Gi)이 들어가도록 16Gi 에서 20Gi 로 올렸다(TS-136). 위 합계에는 오퍼레이터와 시스템 파드가 빠져 있어 실제 여유는 더 작다.",
       "limits 는 더 크다", "앱 limits 합은 평소 26.7Gi, 쿼터는 40Gi 다. 모두 상한까지 쓰면 노드가 넘친다. PG 도 예약 1Gi 에 상한 3Gi 다.", fb="rose")

D.slide("자동 확장: CPU 만 보고, 빨리 늘고 천천히 준다", "주문과 재고는 처음부터 6개를 띄워 둔다. 부하 중에 뜨는 Java 는 컴파일로 CPU 를 먹기 때문이다.",
        "infra/k8s/base/*/hpa.yaml, infra/k8s/overlays/prod/kustomization.yaml, infra/cicd/argocd/apps/base/app-prod.yaml, docs/guide/expert/platform.md §7", "발췌는 base 와 prod 패치를 합친 렌더 결과다. 쿼터가 있어 7개가 모두 최대가 될 수는 없다. 카탈로그의 HPA 대상은 Deployment 가 아니라 Rollout 이다. ignoreDifferences 는 기본으로 비교에만 쓰이고 Sync 는 값을 다시 쓸 수 있다(일반 지식, 이 저장소에서 확인하지 않음). 고칠 때는 RespectIgnoreDifferences=true 를 켜고 dev 에서 먼저 본다.")
hp = [("게이트웨이", 4, 8, 70), ("카탈로그", 4, 8, 50), ("주문", 6, 8, 70), ("재고", 6, 8, 70), ("대기열", 3, 10, 70), ("알림", 2, 4, 70), ("정산", 2, 3, 70)]
head(.6, 1.9, 6.9, "파드 수: 진한 칸이 최소, 전체가 최대 (CPU 목표 70%)")
for i, (n, a, b, cpu) in enumerate(hp):
    y = 2.32 + i * .44
    text(.6, y + .03, 1.3, .3, n, 14, bold=True)
    for k in range(b):
        box(1.95 + k * .43, y, .37, .34, "", "teal" if k < a else "mint", shape="rect")
    text(6.35, y + .03, 1.2, .3, f"{a} → {b}", 14, "gray", bold=True)
    if cpu != 70:
        text(5.35, y + .03, .95, .3, f"CPU {cpu}%", 14, "coral", bold=True)
code(7.6, 1.9, 5.1, 3.5, "order-payment-service HPA (prod)", "minReplicas: 6\nmaxReplicas: 8\n# metrics: cpu averageUtilization 70\nbehavior:\n  scaleUp:\n    stabilizationWindowSeconds: 0\n    policies:\n    - {type: Percent, value: 100, periodSeconds: 30}\n    - {type: Pods, value: 4, periodSeconds: 15}\n  scaleDown:\n    stabilizationWindowSeconds: 300\n    policies:\n    - {type: Pods, value: 1, periodSeconds: 60}")
notes2("최대를 바꾸면 같이 바꿀 것", "네임스페이스 쿼터와 DB 롤의 connectionLimit = (최대 + 1) × 풀. 하나라도 빠지면 파드가 안 뜨거나 연결이 거절된다.",
       "확인이 필요한 의심", "overlay 의 replicas 는 3, HPA 최소는 6 이다. 막아 줄 RespectIgnoreDifferences 가 없어 Sync 때 3 으로 줄 수 있다(추론). overlay 값만 지우면 base 의 2 가 된다.")

D.slide("노드 메모리 고갈: 확장 시험 중 DB 가 재시작했다", "서비스 5개가 늘어난 상태에 부하 생성기 44개가 같은 노드에 있었다. 요청의 44.6% 가 5xx 였다.",
        "sre/reports/03-hpa-node-memory/ (2026-12-23 11:22 시험), docs/guide/expert/platform.md §4.2, sre/scripts/mem-guard.sh, TS-143", "시간축은 11:23:00 부터 11:27:30 까지 270초이고 가로 길이는 시간에 비례한다. OOM 의 희생 프로세스는 alloy 로 기록돼 있고 PG 와 Kafka 는 프로브 시간 초과로 재시작했다. 재시작 시각은 이벤트의 경과 시간을 역산한 값이다. 301건은 이 시험의 296건과 11:40 시험의 5건이다. DLQ 는 지난 메시지를 지우지 않아 증분 검사가 계속 FAIL 이다.")
k = 11.7 / 270
X = lambda sec: .8 + sec * k  # noqa: E731
box(X(0), 3.2, 11.7, .1, "", "gray", shape="rect")
box(X(118), 3.08, 148 * k, .34, "kubectl top 기록 공백 148초", "gray", "white", 14, True, shape="rect")
for sec, t, f, c, w in ((1, "11:23:01\nw2 77%", "mint", "ink", 1.5), (75, "11:24:15\nw2 85%", "gold", "ink", 1.5), (212, "11:26:32\nw2 SystemOOM", "coral", "white", 1.9)):
    xx = max(.6, X(sec) - w / 2)
    b = box(xx, 1.95, w, .75, t, f, c, 14, True)
    arrow(X(sec) if xx > .6 else 1.0, 2.7, X(sec) if xx > .6 else 1.0, 3.06, "ink")
text(X(75) - 1.2, 3.42, 3.4, .3, "지금은 여기서 스스로 멈춘다", 14, "teal", bold=True)
for i, (t, b, f) in enumerate([("커널이 죽인 것", "alloy(수집기) 하나. DB 를 직접 죽인 기록은 없다", "pale"), ("DB 가 재시작한 이유", "프로브 시간 초과다. PG 1대는 이 시험 전(약 11:16, 추정), PG 2대와 Kafka 1대는 11:26~11:29", "rose"), ("지켜진 것", "초과판매와 중복결제 0. DLQ 19건과 끊긴 주문 301건을 다시 처리해 차이 0. DLQ 검사는 FAIL 로 남았다", "mint")]):
    x = .6 + i * 4.1
    box(x, 3.95, 3.9, 1.45, "", f)
    text(x + .18, 4.05, 3.54, .3, t, 16, "ink", bold=True)
    text(x + .18, 4.42, 3.54, .9, b, 14)
notes2("고친 것", "mem-guard.sh 가 10초마다 워커 메모리를 보고 85% 에서 부하 Job 을 지운다. 3번 연속 못 읽어도 멈춘다. 실제로 한 번 작동했다.",
       "아직 안 고친 것", "PG 와 Kafka 의 requests = limits, kubelet systemReserved 와 축출 기준. 앞의 것은 쿼터를 다시 계산해야 한다.", fb="rose")

# ───────────────────────── 3 데이터
D.section("3 데이터")
D.slide("PostgreSQL: 사본 한 대가 확인해야 성공이다", "standby 2대 중 아무나 1대가 기록을 받았다고 해야 커밋이 끝난다. 둘 다 없으면 쓰기를 멈춘다.",
        "infra/data-ha/overlays/prod/patch-cnpg.yaml, infra/data-ha/base/cnpg/cluster.yaml", "사용자 결정으로 동기 복제를 유지한다. 처리량을 위해 끄지 않는다.")
code(.6, 1.9, 5.2, 3.5, "patch-cnpg.yaml", "instances: 3\npostgresql:\n  parameters:\n    max_connections: \"400\"\n    shared_buffers: 512MB\n  synchronous:\n    method: any\n    number: 1\n    dataDurability: required\n    failoverQuorum: true\naffinity:\n  podAntiAffinityType: required")
p = box(6.3, 2.95, 1.9, 1.3, "primary\npg-main-rw", "teal", "white", 16, True)
s1 = box(10.3, 2.1, 2.4, 1.05, "standby\n먼저 확인", "mint", "ink", 16, True)
s2 = box(10.3, 4.05, 2.4, 1.05, "standby\n늦어도 된다", "pale", "ink", 16, True)
link(p, 3, s1, 1, "teal"); link(p, 3, s2, 1, "gray", dash=True)
text(8.3, 2.1, 1.9, .56, "WAL 전송\n확인을 기다림", 14, "teal", "c", True)
text(8.2, 4.75, 2.0, .3, "비동기로 따라감", 14, "gray", "c", True)
text(6.3, 5.15, 3.9, .3, "읽기는 pg-main-ro 로 standby 에 간다", 14, "gray", bold=True)
notes2("한 대를 잃으면, 두 대를 잃으면", "standby 1대를 잃어도 쓰기는 계속된다. 2대를 잃으면 쓰기가 멈춘다. 일부러 고른 동작이다. failoverQuorum 은 자동 승격도 막을 수 있다.",
       "여기서 생긴 병목", "확정은 커밋이 끝날 때까지 재고 행을 잠근다. 그래서 재고를 16 → 128개 버킷으로 나눴다(TS-135).")

D.slide("PG 장애 전환: 33.1 / 27.7 / 27.0초", "primary 파드를 세 번 강제로 죽였다. 한 번이 목표 30초를 넘었고, 201 을 받은 주문 143건은 모두 남았다.",
        "sre/reports/e3-cnpg-kill-0.2.13/README.md (prod, 주문 0.2.13, 2026-12-23), docs/guide/expert/dba.md §2.2, TS-144", "막대 길이는 초에 비례한다(9.2in = 40초). 중단 시간의 기준은 첫 실패 요청부터 첫 성공 응답까지다. 연한 막대는 rw 엔드포인트가 새 primary 로 바뀐 시점으로, 주입 시각이 기준이라 시작점이 약간 다르다. 정의대로 세면 1회차는 목표를 넘었다. 다만 표본이 3회이고 프로브 간격이 넓어 30초 근처의 차이를 정밀하게 말할 수는 없다. 대량 쓰기 중의 유실은 재지 않았다.")
s = 9.2 / 40
for i, (r, rw, out, first) in enumerate([("1회", 26.29, 33.06, "8.65초"), ("2회", 25.54, 27.66, "0.39초"), ("3회", 25.92, 26.98, "2.67초")]):
    y = 2.3 + i * 1.02
    text(.6, y + .26, .8, .3, r, 16, bold=True)
    box(1.45, y, out * s, .42, f"주문 중단 {out:.1f}초", "coral" if out > 30 else "teal", "white", 14, True, shape="rect")
    box(1.45, y + .45, rw * s, .36, f"주 서버 이름이 바뀔 때까지 {rw:.1f}초", "mint", "ink", 14, shape="rect")
    text(9.85, y + .1, 2.9, .56, f"첫 성공 응답이\n걸린 시간 {first}", 14, "coral" if i == 0 else "gray", bold=True)
box(1.45 + 30 * s, 2.2, .03, 3.05, "", "ink", shape="rect")
text(1.45 + 30 * s - 1, 1.86, 2.0, .3, "목표 30초", 14, "ink", "c", True)
notes2("시간이 가는 곳", "감지는 약 1초, 승격까지가 25~26초다. 그동안 주문은 503 이고 조회는 503 이 한 건이었다. 3대 복귀는 36.4~38.5초다.",
       "모르는 것", "승격 25초 동안 무엇을 기다리는지, 1회차의 8.65초가 왜인지 모른다. 초과 폭 3.1초는 장애 중 프로브 간격(약 4초)보다 작다. 노드 전체 장애는 재지 않았다.")

D.slide("DB 연결 예산: 파드가 늘면 곱셈으로 불어난다", "롤 한도 = (HPA 최대 + 배포 중 1) × 파드당 풀. 합이 primary 한도 안에 들어야 한다.",
        "infra/data-ha/README.md §11, infra/data-ha/overlays/prod/kustomization.yaml, TS-060·070·121·136", "막대 길이는 연결 수에 비례한다(12.1in = 400). 운영 여유 8 은 streaming_replica, postgres, exporter 의 어림값이다.")
table(1.9, [2.1, 2.0, 1.9, 1.9, 2.0, 2.2], [["롤", "HPA 최대 + 1", "쓰기 풀", "primary 점유", "connectionLimit", "읽기 풀(standby)"], ["inventory_app", "9", "15", "135", "135", "—"], ["order_app", "9", "15", "135", "135", "—"], ["catalog_app", "9", "2", "18", "54", "9 × 6 = 54"], ["ledger_app", "4", "5", "20", "20", "4 × 3 = 12"], ["audit_app", "5", "4", "20", "20", "—"]], rh=.4)
s = 12.1 / 400
hbar(.6, 4.55, .6, s, [(135, "재고 135", "teal", "white"), (135, "주문 135", "gold", "ink"), (58, "나머지 58", "mint", "ink"), (11, "", "gray", "white"), (61, "여유 61", "pale", "ink")])
text(.6, 5.2, 12.1, .3, "max_connections 400 · 회색은 예약 3 + 운영 여유 약 8", 14, "gray", bold=True)
notes2("이렇게 늘어 왔다", "200 → 300 → 400. 주문 풀을 6 에서 15 로 키울 때 롤 한도와 서버 한도, PG 메모리 상한(3Gi)을 함께 고쳤다.",
       "약한 곳", "페일오버 직후 읽기 풀이 새 primary 와 같은 서버에 모이면 카탈로그가 72개(54+18)까지 요구해 롤 한도 54 에 걸릴 수 있다. 재현하지는 않았고, PgBouncer 는 없다.")

D.slide("백업과 복원: 임시 DB 로 되살려 운영과 비교한다", "하루 한 번 전체 백업에 WAL 을 이어 붙인다. 복원 훈련은 두 번 모두 운영과 값이 같았다.",
        "infra/data-ha/overlays/prod/scheduled-backup.yaml · backup-objectstore.yaml, infra/ops/restore-drill.yml, infra/ops/README.md", "발췌에서 주석과 라벨을 뺐다. 02:00 은 UTC 라 한국 시간으로 11시다.")
code(.6, 1.9, 4.3, 1.95, "scheduled-backup · objectstore", "schedule: \"0 0 2 * * *\"   # UTC\nmethod: plugin\nretentionPolicy: 14d\ndestinationPath: s3://cnpg-backups/\nendpointURL:\n  http://192.168.67.28:30900")
code(.6, 4.0, 4.3, 1.4, "복원 훈련", "cd infra/ops\nansible-playbook restore-drill.yml\n# 임시 DB 를 남기려면 -e keep=true")
st = [("운영 값 읽기", "주문 수, 결제 금액,\n분개 수, 확정 좌석"), ("WAL 넘기기", "pg_switch_wal 뒤\n보관 완료 대기"), ("임시 DB 복원", "pg-restore-drill\n114초 / 125초"), ("비교", "훈련 시작 때보다\n적으면 실패"), ("지우기", "DB, 디스크,\n정책 순서로")]
bs = []
for i, (t, b) in enumerate(st):
    x, y = 5.3 + (i % 3) * 2.55, 1.9 + (i // 3) * 1.85
    bs.append(box(x, y, 2.3, 1.6, f"**{i+1}. {t}**\n{b}", ["pale", "pale", "teal", "mint", "pale"][i], "white" if i == 2 else "ink", 14))
link(bs[0], 3, bs[1], 1); link(bs[1], 3, bs[2], 1); link(bs[3], 3, bs[4], 1)
box(10.4, 3.75, 2.3, 1.6, "운영 DB 에는\n조회와 WAL 넘기기만\n한다", None, "teal", 14, True, line="teal", dash=True)
notes2("시작하지 않는 조건", "이전 훈련의 임시 DB 가 남아 있거나, 워커 3대가 모두 메모리 85% 이상이면 멈춘다. 정해진 시각에 스스로 돌지 않는다.",
       "약한 곳", "저장소도 같은 맥에 있다. DB 손상에는 답하지만 맥 고장에는 답하지 못한다. dev 에는 백업이 없다.", fb="rose")

D.slide("Redis Sentinel: 옛 주인이 혼자 쓰지 못하게", "Sentinel 3개 중 2개가 동의하면 바꾼다. 고립된 옛 주인은 약 10초 뒤 쓰기를 거절한다.",
        "infra/data-ha/base/redis/scripts/init.sh, prestop.sh, infra/data-ha/overlays/prod/, TS-101·103·123, sre/reports/README.md §6·§7.2·§9.1", "발췌는 init.sh 가 만드는 redis.conf 와 sentinel.conf 에서 골랐다. 앱은 연결을 열 때만 주인을 묻기 때문에 전환을 감지해 연결을 바꾸는 장치를 따로 넣었다. 24.15초는 0.2.2 의 한 회차다. 그 회차는 주입이 부하 끝과 겹쳐 재고 판정에는 쓰지 않았지만 승격 시각은 기록돼 있다(7.2 표).")
code(.6, 1.9, 5.3, 2.75, "init.sh 가 만드는 설정 (prod)", "appendfsync everysec\nmaxmemory 400mb\nmaxmemory-policy noeviction\nmin-replicas-to-write 1\nmin-replicas-max-lag 10\nsentinel monitor mymaster <master> 6379 2\nsentinel down-after-milliseconds mymaster 5000\nsentinel failover-timeout mymaster 30000\nsentinel parallel-syncs mymaster 1")
text(.6, 4.78, 5.3, .56, "Sentinel 은 Redis 와 같은 파드에 있다(파드 3개).\nmaxmemory 에 닿으면 지우지 않고 거절한다", 14, "gray", bold=True)
o = box(6.4, 1.95, 2.7, 1.15, "옛 주인 (고립)\n사본 0대", "rose", "coral", 14, True)
n = box(10.0, 1.95, 2.7, 1.15, "새 주인\n사본 1대 이상", "mint", "teal", 14, True)
arrow(9.1, 2.52, 10.0, 2.52, "coral", dash=True)
s = 6.3 / 15
head(6.4, 3.3, 6.3, "고립된 옛 주인의 시간")
hbar(6.4, 3.7, .6, s, [(10, "아직 쓰기를 받는다 약 10초", "coral", "white"), (5, "NOREPLICAS", "teal", "white")])
text(6.4, 4.38, 6.3, .3, "이 10초의 기록은 되돌아오면 버려진다", 14, "coral", bold=True)
text(6.4, 4.78, 6.3, .56, "승격 실측: 파드를 멈추면 2.1~2.2초(2회), 고립은 7.6초(1회).\n옛 버전에서 24.2초가 한 번 나왔고 원인은 모른다", 14, "gray", bold=True)
notes2("그래서 마지막 판단은 PG 가 한다", "Redis 의 좌석 수가 부풀어도 확정은 PG 의 총 좌석에서 막힌다. 600석 시험에서 판매가 814 에서 600 으로 줄었다.",
       "남은 빈틈", "10초의 유실 창은 남아 있다. 5초 감지보다 빠른 2초 승격은 종료 훅(prestop.sh)이 먼저 요청한 결과로 추정한다. 로그로 확인하지는 않았다.")

D.slide("Kafka: 브로커 3대가 컨트롤러도 겸한다", "ZooKeeper 가 없다. 사본 3개 중 2개에 적혀야 성공이고, 한 대가 죽어도 쓰기가 이어진다.",
        "infra/data-ha/overlays/prod/patch-kafka.yaml · kustomization.yaml, infra/data-ha/base/kafka/kafka.yaml · topics.yaml, sre/reports/README.md §7.3", "브로커 종료 시험은 0.2.2, 60 VU, 2026-12-05 의 유효 실행 1회다.")
code(.6, 1.9, 4.9, 3.5, "patch-kafka.yaml", "# KafkaNodePool dual (브로커 + 컨트롤러)\nreplicas: 3\nresources:\n  requests: {cpu: 500m, memory: 1536Mi}\n  limits: {cpu: \"2\", memory: 2Gi}\njvmOptions: {-Xms: 1g, -Xmx: 1g}\n# Kafka kafka-main\nconfig:\n  default.replication.factor: 3\n  min.insync.replicas: 2\n  transaction.state.log.min.isr: 2\n  unclean.leader.election.enable: false")
for i, (t, a, f, c) in enumerate([("브로커 0", "종료", "rose", "coral"), ("브로커 1", "리더", "teal", "white"), ("브로커 2", "사본", "mint", "ink")]):
    box(5.9 + i * 2.33, 1.9, 2.14, .95, f"{t}\n{a}", f, c, 14, True)
text(5.9, 2.95, 6.8, .3, "예: 0번이 죽어도 1·2번이 남아 최소 2대를 채운다", 14, "gray", bold=True)
head(5.9, 3.42, 6.8, "부하 중에 한 대를 죽인 시험")
for i, (a, b) in enumerate([("4,800 / 4,800", "주문 성공"), ("17.8초", "사본 3대 복구"), ("550건", "밀린 이벤트 최대"), ("71.2초", "밀린 것 해소")]):
    box(5.9 + i * 1.73, 3.85, 1.61, 1.5, f"**{a}**\n{b}", "mint" if i == 0 else "pale", "ink", 14, pad=.05)
notes2("토픽은 선언으로만 만든다", "자동 생성은 껐다. 업무 토픽 13개와 점검용 1개를 KafkaTopic 으로 둔다. 주 토픽은 파티션 12 에 보관 7일, retry 3일, DLQ 30일이다.",
       "약한 곳", "2대를 잃으면 쓰기도 리더 선출도 멈춘다(설정에서 추론). 브로커 내부 지표(JMX)는 모으지 않는다. 9092 는 평문이다.")

# ───────────────────────── 4 배포
D.section("4 배포")
D.slide("코드에서 운영까지: 멈추는 곳이 네 군데다", "각 칸은 통과하거나 멈춘다. 끝까지 자동은 아니다. gitsnap 만들기와 Sync 는 사람이 한다.",
        "infra/cicd/pipeline.sh, infra/cicd/README.md, infra/cicd/argocd/build-snapshot.sh, secops/policies/gatekeeper/, docs/evidence/trivy-current-20261224/", "Trivy 가 막은 CRITICAL 14건은 2026-12-04 기록이다. 지금 배포된 서비스 이미지 7개는 2026-12-24 재스캔에서 CRITICAL 0, HIGH 0 이다(docs/evidence/trivy-current-20261224/scan.txt, 취약점 목록은 12-22 기준). 카나리는 카탈로그만 해당한다.")
fs = flow(2.0, 1.25, [("pipeline.sh\nlint · build\ntest · image", "pale", "ink"), ("Trivy\nCRITICAL 0?", "sand", "ink"), ("레지스트리\n30500", "pale", "ink"), ("gitsnap\n스냅샷", "sand", "ink"), ("ArgoCD\n수동 Sync", "ink", "white"), ("admission\nGatekeeper", "sand", "ink"), ("Rollout\n카나리", "sand", "ink")], gap=.3)
for i, t in ((1, "14건에서\n실제로 멈춤"), (3, "비밀 의심이나\n렌더 실패"), (5, "태그 · 라벨\n특권 위반"), (6, "분석 실패\n자동 중단")):
    b = fs[i]
    r = box(b.x, 3.85, b.w, .85, t, "rose", "coral", 14, True)
    arrow(b.x + b.w / 2, 3.25, b.x + b.w / 2, 3.85, "coral")
text(.6, 4.88, 12.1, .5, "주문, 재고 등 나머지 6개는 카나리가 없다. maxSurge 1 · maxUnavailable 0 으로 하나씩 바꾸고, 나빠져도 스스로 되돌리지 않는다.", 14, "gray", bold=True)
notes2("이미지 태그 규칙", "같은 태그를 다시 올리지 않는다(TS-020). gitsnap 태그는 내용의 해시라 내용이 바뀌면 반드시 바뀐다.",
       "약한 곳", "레지스트리는 한 벌이고 평문 HTTP 다. 죽어도 뜬 파드는 돌지만, 이미지가 없는 노드에서는 새 파드가 뜨지 못한다.")

D.slide("gitsnap: 작업 폴더를 통째로 Git 서버로 만든다", "GitHub 에 올리기 전의 파일을 배포하려고 만들었다. 지금은 이유가 사라졌고 전환만 남았다.",
        "infra/cicd/argocd/build-snapshot.sh, infra/cicd/argocd/apps/base/app-prod.yaml, docs/guide/expert/platform.md §3.1", "발췌는 줄을 나눠 옮겼다. 전환 순서는 infra/cicd/README.md §2 에 있다.")
fs = flow(1.95, 1.0, [("작업 폴더\ninfra/k8s", "pale", "ink"), ("비밀 검사\n렌더 확인", "sand", "ink"), ("커밋 1개짜리\n새 저장소", "pale", "ink"), ("이미지로 포장\nsnap-<해시>", "pale", "ink"), ("ArgoCD 가\n읽는다", "ink", "white")])
code(.6, 3.2, 6.6, 2.2, "build-snapshot.sh · app-prod.yaml", "git ls-files -z --cached --others \\\n    --exclude-standard -- \"${SRC_PATHS[@]}\"   # infra/k8s\nTAG=\"snap-${TREE:0:12}-${SRV}\"\n\nignoreDifferences:\n- {group: apps, kind: Deployment, jsonPointers: [/spec/replicas]}\n- {group: argoproj.io, kind: Rollout, jsonPointers: [/spec/replicas]}")
for i, (t, b) in enumerate([("커밋 안 한 파일도 나간다", "--others 가 추적하지 않는 파일까지 담는다"), ("이력이 남지 않는다", "매번 새 저장소라 이전 리비전이 없다"), ("병합과 배포가 따로다", "main 에 합쳐도 배포되지 않는다")]):
    box(7.5, 3.2 + i * .75, 5.2, .7, "", "rose")
    text(7.68, 3.23 + i * .75, 4.9, .3, t, 14, "coral", bold=True)
    text(7.68, 3.51 + i * .75, 4.9, .3, b, 14)
notes2("Sync 전에 할 일", "git diff infra/k8s 로 의도한 서비스만 바뀌었는지 본다. 자동 Sync 는 껐다. ignoreDifferences 는 비교용이라 Sync 가 replicas 를 덮어쓸 수 있다(10쪽).",
       "되돌리기는 시험하지 않았다", "레지스트리에 남은 이전 snap-* 태그로 gitsnap 을 바꿔 Sync 하는 방법이 후보다. 실제로 해 본 기록은 없다.")

D.slide("카나리 판정: 표본 8개로 한 번이라도 나쁘면 끝", "지연을 넣은 네 번을 모두 되돌렸다. 확실히 깨진 버전을 막는 장치이지 작은 저하는 잡지 못한다.",
        "infra/k8s/components/rollouts-canary/rollout.yaml · analysis-template.yaml, sre/reports/e2-canary-delay-0.2.13/README.md, TS-105", "실측은 부하 없이 1초 간격 프로브로 쟀다. 네 번 모두 20% 단계에서 되돌렸고 50% 단계의 롤백은 정식으로 재지 않았다.")
fs = flow(1.95, .85, [("20%\n카나리 1개", "sand", "ink"), ("30초 대기\n+ 분석 시작", "pale", "ink"), ("50%", "sand", "ink"), ("30초 대기\n분석 계속", "pale", "ink"), ("100%", "teal", "white")], w=7.4, gap=.3)
code(.6, 3.0, 7.4, 2.4, "analysis-template.yaml · rollout.yaml", "interval: 5s\nfailureLimit: 0            # 한 번 실패하면 abort\nrequests: \"8\"              # 동시에 8개, 제한 시간 2초\nmax-error-percent: \"10\"    # 1개만 틀려도 12.5%\nmax-p95-seconds: \"1.0\"     # 8개에서는 최댓값과 같다\nprogressDeadlineSeconds: 180\nmaxSurge: 1, maxUnavailable: 0")
table(1.95, [.8, 1.0, 1.35, 1.25], [["회차", "지연", "판정 근거", "롤백"], ["1", "300ms", "p95 1.14초", "6.40초"], ["2", "300ms", "p95 1.20초", "6.44초"], ["3", "450ms", "p95 1.66초", "9.62초"], ["4", "700ms", "시간 초과", "6.79초"]], rh=.44, x=8.3)
text(8.3, 4.3, 4.4, 1.1, "비율은 파드 수의 비율이다. 메시가 없어 요청의 20% 가 간다는 보장은 없다. 롤백 시간은 지연을 넣은 때부터 잰 값이다.", 14, "gray", bold=True)
notes2("Ready 가 안 되면", "분석은 첫 카나리가 Ready 된 뒤에 시작한다. 뜨지 못하는 버전은 분석이 아니라 180초 기한이 잡는다. 이 경로는 다시 재지 않았다.",
       "되돌린 뒤", "Rollout 은 Degraded 로 남는다. 템플릿을 stable 과 같게 되돌려야 Healthy 가 된다. 300ms 보다 작은 지연은 통과할 수 있다(추정).")

D.slide("들어올 때 거르는 것: Gatekeeper 와 Terraform", "Gatekeeper 는 셋만 본다. 나머지 안전 기준은 다른 장치가 맡거나 사람이 지킨다.",
        "secops/policies/gatekeeper/, secops/terraform/modules/ns-guardrails/main.tf, secops/README.md §5.2, CONTRACTS.md §5", "오류 문구는 secops/README.md 5.2 의 원문을 줄여 옮겼다.")
table(1.9, [2.75, 1.65, 1.65], [["제약", "ticketing", "data"], [":latest · 태그 없음", "거부", "기록만"], ["필수 라벨 3개", "거부", "기록만"], ["privileged", "거부", "기록만"]], rh=.46, colors={(r, 1): "coral" for r in (1, 2, 3)})
code(.6, 3.9, 6.05, 1.5, "거부 메시지 (01-violate-latest-tag.yaml)", "[ticketing-disallow-latest-tag] container <latest-tag>\nimage <registry.k8s.io/pause:latest> uses the\n:latest tag, which is forbidden.")
head(7.0, 1.9, 5.7, "다른 장치가 맡는 것")
for i, (t, b) in enumerate([("ResourceQuota", "ticketing 13 CPU · 20Gi · 파드 60개"), ("LimitRange", "컨테이너 최대 2 CPU · 4Gi, 빠지면 기본값을 넣는다"), ("PodSecurity", "baseline 강제, restricted 는 경고만"), ("RBAC", "viewer 와 deployer. 둘 다 Secret 을 못 읽는다")]):
    box(7.0, 2.34 + i * .78, 5.7, .68, "", "mint")
    text(7.2, 2.37 + i * .78, 5.4, .3, t, 14, "teal", bold=True)
    text(7.2, 2.65 + i * .78, 5.4, .3, b, 14)
notes2("일부러 열어 둔 선택", "webhook 은 fail-open(Ignore)이다. Gatekeeper 가 죽어도 파드가 뜬다. 대신 그동안 정책이 우회된다.",
       "검사하지 않는 것", "runAsNonRoot, requests 유무, 이미지 서명은 Gatekeeper 가 보지 않는다. Vault 동적 계정은 dev 의 catalog DB 시연뿐이다.")

# ───────────────────────── 5 관측
D.section("5 관측")
D.slide("관측 배관: 신호 네 가지가 한 주소로 모인다", "각 클러스터의 Alloy 가 밀어 넣고, 추적은 앱이 직접 보낸다. platform 은 prod 의 권한이 필요 없다.",
        "observability/README.md §1, observability/platform/*-values.yaml, observability/workload/alloy-metrics.alloy, docs/guide/expert/observability.md §2", "Scouter 는 게이트웨이와 카탈로그에서 뺐다(TS-129). dev 는 지표와 로그만 보낸다.")
box(.6, 1.9, 4.6, 3.5, "", "pale"); text(.8, 1.96, 4, .3, "dev / prod", 14, "gray", bold=True)
box(6.4, 1.9, 6.3, 3.5, "", "pale"); text(6.6, 1.96, 5.5, .3, "platform-w1 · 192.168.67.28", 14, "gray", bold=True)
src = [("서비스 · DB · Hubble 지표", "Alloy (30초마다)", ":30909", "Prometheus", "3일 · 6GB"), ("ticketing · data 로그", "Alloy (DaemonSet)", ":30310", "Loki", "72시간"), ("앱의 추적 (prod 만)", "OTel 에이전트", ":30317", "Collector → Tempo", "24시간"), ("앱 5개의 APM (prod 만)", "Scouter 에이전트", ":30610", "Scouter", "3일")]
for i, (a, b, p, t, r) in enumerate(src):
    y = 2.32 + i * .76
    l = box(.8, y, 4.2, .64, f"**{a}**\n{b}", "white", "ink", 14, line="teal", pad=.05)
    q = box(6.6, y, 3.3, .64, t, "teal", "white", 14, True)
    link(l, 3, q, 1, "teal")
    text(5.22, y - .02, 1.16, .3, p, 14, "teal", "c", True)
    box(10.1, y, 2.4, .64, f"보관 {r}", "sand", "ink", 14, True)
notes2("Collector 에서 고른다", "10초 기다렸다가 HTTP 서버, Kafka, 오류가 있는 추적만 남긴다. 헬스 체크와 빈 폴링은 버린다. trace_id 는 Loki 의 라벨이 아니라 메타데이터다.",
       "안 보이는 것", "Nginx 캐시로 답한 요청은 추적과 SLO 에 없다. 네 경로 모두 평문이고 인증이 없다. 노드 지표는 cAdvisor 로 대신한다.")

D.slide("경보 43개가 있지만, 아무에게도 가지 않는다", "규칙 63개 중 20개는 미리 계산하는 기록 규칙이다. 수신자가 null 이라 화면을 봐야 안다.",
        "observability/rules/*.yaml, observability/platform/kps-values.yaml, observability/rules/check.sh, TS-052·145", "막대 높이는 규칙 수에 비례한다. 외부로 보내지 않는 것은 사용자 방침이다. 회색과 그 옆 막대는 같은 slo.yaml 이다. DLQ 경보는 메시지가 하나라도 있으면 계속 울리고, 끊긴 결제에는 경보가 없다(docs/open-issues.md 18번).")
D.bars(.6, 1.85, 6.0, 3.6, "규칙 수 (합계 63)", ["기록 규칙\n(slo.yaml)", "SLO 소모\n(slo.yaml)", "운영", "사고에서\n생긴 것", "관측 도구\n자신"], [20, 5, 16, 16, 6], ["gray", "teal", "teal", "teal", "teal"], "0")
code(6.9, 1.9, 5.8, 1.5, "kps-values.yaml", "route:\n  receiver: \"null\"\n  group_by: [alertname, cluster, service]\nreceivers: [{name: \"null\"}]")
head(6.9, 3.55, 5.8, "울릴 수 없었던 규칙", "coral")
code(6.9, 3.92, 5.8, 1.48, "RedisNoMaster: 대상이 없으면 0 이 아니라 빈 값이다", "옛 식(요지)  count(role=\"master\") == 0\n지금           count by (cluster) (redis_up)\n             unless on (cluster)\n          count by (cluster) (…{role=\"master\"})")
notes2("그래서 붙인 시험", "네 규칙은 어떤 상황에도 울릴 수 없었다. check.sh 가 이제 문법뿐 아니라 '울려야 할 때 울리는지'도 시험한다.",
       "약한 곳", "발화 시험은 고친 규칙에만 있고, 그 규칙도 실제 장애로 울려 보지는 않았다. 12-04 사고에서는 경보 6종이 울렸지만 노드 정지와 시계 지연은 못 잡았다(TS-052).", fb="rose")

# ───────────────────────── 6 장애
D.section("6 장애")
D.slide("장애 주입 결과: 무엇을 죽였고 무엇이 남았나", "대부분 파드 단위다. 노드를 끄거나 디스크를 망가뜨린 시험은 없다.",
        "sre/reports/README.md §6·§7.3·§9.1, e2-canary-delay-0.2.13/, e3-cnpg-kill-0.2.13/, e7-refund-drill/", "시험마다 앱 버전과 부하가 다르다. 서로 비교하는 표가 아니다. E1 과 E6 은 0.2.0, E5 는 0.2.2, E4 는 0.2.5 이다.")
table(1.9, [.75, 2.95, 3.6, 3.2, 1.6], [
    ["", "주입", "사용자가 본 것", "데이터", "반복"],
    ["E1", "주문 파드 종료(부하 중)", "프로브 실패 0, k6 에 503 9건", "끊긴 주문 1건 → 지금은 자동 환불", "1회"],
    ["E2", "카나리에 300~700ms 지연", "프로브 실패 0, 6.4~9.6초에 롤백", "해당 없음", "4회"],
    ["E3", "PG primary 종료", "주문 27.0~33.1초 중단", "응답한 143건 유실 0", "3회"],
    ["E4", "Redis 주 서버 45초 정지", "2.1~2.2초에 승격(종료 훅 추정)", "600석에 600건, 초과판매 0", "2회"],
    ["E5", "Kafka 브로커 종료(부하 중)", "4,800건 모두 성공", "유실 0, 71.2초 뒤 따라잡음", "1회"],
    ["E6", "Redis 주 서버 60초 고립", "프로브 실패 0", "좌석 수 +59, 초과판매는 아님", "1회"],
    ["E7", "주문 파드 SIGKILL 4회", "끊긴 주문 11건", "11건 모두 완료 또는 환불", "1회"]], rh=.44)
notes2("도구", "Chaos Mesh 2.8.9 와 measure-mttr.sh. 매 회차 뒤 verify.sh 로 데이터 계층을 확인한다. pod-kill 은 PDB 를 지키지 않는다.",
       "하지 않은 것", "노드 전원 차단, 컨트롤 플레인 종료, 디스크 가득 참, platform 클러스터 전체 정지. 부하를 더 올리는 시험은 하지 않기로 했다.")

story("사고 1. 외부 IP 는 받았는데 아무도 못 닿는다", "가상 네트워크가 VM 끼리의 통신은 열어 주면서, 새로 만든 IP 는 막고 있었다.",
      "TS-009, TS-011, docs/evidence/phase0/lb-vip-vs-nodeport.txt, CONTRACTS.md §4",
      [("", "EXTERNAL-IP .201 이 할당됐는데 맥과 prod 에서 모두 시간 초과"), ("", "쿠버네티스가 보기에는 정상이다. Service 와 IP 에 오류가 없다"), ("", "ARP 가 incomplete. 같은 Service 의 NodePort 는 노드 3대 모두 200"), ("", "클러스터 사이의 접점을 모두 고정 NodePort 로 바꾸고 계약 문서에 적었다")])
a = box(.6, 4.45, 1.9, .8, "맥 · prod-w1", "ink", "white", 14, True)
b1 = box(4.4, 4.15, 3.6, .56, "VIP 192.168.67.201", "rose", "coral", 14, True)
b2 = box(4.4, 4.88, 3.6, .56, "노드 IP : NodePort 32689", "mint", "teal", 14, True)
link(a, 3, b1, 1, "coral", dash=True); link(a, 3, b2, 1, "teal")
c1 = box(9.3, 4.15, 3.4, .56, "Softnet 이 버린다", "coral", "white", 14, True)
c2 = box(9.3, 4.88, 3.4, .56, "레지스트리 응답 200", "teal", "white", 14, True)
link(b1, 3, c1, 1, "coral", dash=True); link(b2, 3, c2, 1, "teal")
notes2("배운 것", "같은 서비스를 다른 길로 불러 보면 어느 층이 문제인지 갈린다. 여기서는 앱도 Cilium 도 아닌 하이퍼바이저의 네트워크였다.",
       "남은 대가", "노드 IP 에 묶였다. DHCP 주소가 바뀌면 접점도 바뀐다. resume.yml 이 켜기 직후 주소를 확인하고 다르면 멈춘다.")

story("사고 2. 쓰기가 느린데 노드는 한가해 보인다", "VM 안에서는 CPU 가 모자라지 않았다. 모자란 것은 그 밑의 맥이었다.",
      "sre/reports/02-write-host-cpu/README.md (2026-12-23), sre/reports/02-write-refund-fix/README.md, docs/open-issues.md 19번, TS-140",
      [("", "주문이 목표 500 TPS 에 못 미친다. 원래 설정 165.8 / 196.9"), ("", "VM 의 steal 이 늘 0%. 가벼운 컴파일로 바꿔도 185.7 / 190.3 으로 차이가 없었다"), ("", "맥에서 직접 재자 유휴 CPU 의 중앙값이 0~2% 였다"), ("", "고치지 못했다. 최소 파드를 미리 띄워 컴파일 비용만 줄였다. 500 은 이 맥에서 어렵다고 본다(추정)")])
s = 9.0 / 500
for i, (n, v, t, f, c) in enumerate([("목표", 500, "500", "gray", "white"), ("가장 높았던 값", 235.3, "235.3 (옛 재고 0.2.12, 연속 3회째)", "teal", "white"), ("현재 배포본", 200.4, "178.1 / 200.4", "gold", "ink")]):
    text(.6, 4.2 + i * .44, 2.6, .3, n, 14, bold=True)
    box(3.3, 4.15 + i * .44, v * s, .38, t, f, c, 14, True, shape="rect")
notes2("배운 것", "가상 머신의 지표만 보면 놓친다. 부하 시험에는 호스트의 CPU 를 함께 기록한다. 막 뜬 파드로 재면 CPU 의 42% 가 컴파일과 기동이었다.",
       "실패율도 함께 본다", "현재 배포본의 5xx 는 1.45~2.05% 다. 환불 수정 전은 0.09~0.70%, 낮의 옛 버전은 0.37~1.91% 였다. 늘어난 원인을 모른다.")

story("사고 3. 백업이 4시간 반 동안 멈춰 있었다", "부하 시험이 만든 WAL 이 백업 저장소를 채웠다. 경보가 없어 다른 사고를 보다가 찾았다.",
      "TS-141, infra/data-ha/minio/statefulset.yaml, observability/rules/incident-gap-alerts.yaml",
      [("", "다시 뜬 pg-main-1 이 돌아오지 않는다. 정기 백업도 실패"), ("", "저장소 디스크는 45% 만 찼다. 용량 문제로 보이지 않았다"), ("", "저장소 로그의 no free volumes left. 볼륨 30개가 모두 찼다"), ("", "볼륨을 30 → 56개로. 보관 멈춤과 백업 실패를 알리는 경보 2개를 넣었다")])
head(.6, 4.1, 6, "저장소를 채운 것 (전체 약 17GB)")
s = 12.1 / 17
hbar(.6, 4.5, .55, s, [(16.5, "WAL 16.5GB", "coral", "white"), (.5, "", "teal", "white")])
text(.6, 5.12, 12.1, .3, "40개로 늘렸을 때도 밀린 WAL 로 다시 찼다. 노드의 여유 디스크 35GB 안에서 56개로 정했다", 14, "gray", bold=True)
notes2("왜 위험했나", "그동안 새 WAL 은 DB 디스크에만 있었다. 클러스터를 통째로 잃었다면 그 구간은 되살릴 수 없었다. 고친 뒤 복원 훈련으로 확인했다.",
       "남은 대가", "local-path 는 PVC 크기를 강제하지 않는다. 선언은 20Gi 인데 볼륨 상한의 합은 28GB 다. 부하 시험을 오래 하면 다시 찰 수 있다.", fb="rose")

story("사고 4. '정상 3/3' 인데 사본 하나가 멈춰 있었다", "맥이 잠들었다 깨며 주 서버가 바뀌었고, 사본 하나가 옛 갈래에 남았다.",
      "TS-046, TS-047, infra/data-ha/scripts/verify.sh, infra/ops/rebuild-replica.sh",
      [("", "verify.sh 가 복제 중인 사본을 2대가 아니라 1대로 센다"), ("", "오퍼레이터는 '정상, 3/3' 이라고 했다. 약 13분 동안 그랬다"), ("", "pg_controldata 의 타임라인이 2 와 3 으로 갈렸다. 승격 지점을 넘은 WAL 을 이미 받았다"), ("", "그 사본의 디스크와 파드를 지워 다시 복제했다. 2~3분, 유실 없음")])
a = box(.6, 4.45, 2.4, .7, "타임라인 2\n옛 주 서버", "pale", "ink", 14, True)
b1 = box(4.5, 4.13, 3.9, .56, "pg-main-1 · 타임라인 3 으로 승격", "teal", "white", 14, True)
b2 = box(4.5, 4.88, 3.9, .56, "pg-main-3 · 타임라인 2 를 더 받음", "rose", "coral", 14, True)
link(a, 3, b1, 1, "teal"); link(a, 3, b2, 1, "coral")
box(9.3, 4.13, 3.4, 1.31, "이어 붙일 수 없다\n→ 버리고 다시 복제", "sand", "ink", 14, True)
arrow(8.4, 5.16, 9.3, 5.16, "coral")
notes2("배운 것", "오퍼레이터의 상태만 믿지 않는다. pg_stat_replication 을 직접 센다. 이 검사는 verify.sh 와 CNPGReplicaNotStreaming 경보에 들어 있다.",
       "지금의 절차", "rebuild-replica.sh <번호> 가 안전한지 먼저 확인한다. --apply 를 줘야 지운다. 실제 클러스터에서는 아직 써 보지 않았다.")

story("사고 5. 정책을 넣고 나중에 다시 뜬 브로커만 죽는다", "떠 있던 브로커는 멀쩡했다. 빠뜨린 길은 기동할 때만 쓰는 길이었다.",
      "TS-094, sre/reports/README.md §6.5, secops/policies/cilium-data/30-kafka.yaml",
      [("", "kafka-main-dual-1 이 CrashLoop 다. ISR 2/3"), ("", "정책을 넣은 직후에는 문제가 없었다. 나머지 브로커 2대도 정상"), ("", "Hubble 에 브로커 → API 서버 6443 차단 54건. 기동 중 Secret 을 읽지 못했다"), ("", "브로커가 API 서버로 나가는 길을 열고 dev 와 prod 에 적용했다")])
code(.6, 4.1, 5.9, 1.4, "30-kafka.yaml 에 더한 egress", "- toEntities: [kube-apiserver, remote-node]\n  toPorts:\n    - ports:\n        - {port: \"6443\", protocol: TCP}")
for i, (t, f, c) in enumerate([("브로커 0\n계속 실행", "mint", "teal"), ("브로커 1\n재시작 → 실패", "coral", "white"), ("브로커 2\n계속 실행", "mint", "teal")]):
    box(6.8 + i * 2.02, 4.12, 1.86, 1.33, t, f, c, 14, True)
notes2("배운 것", "정책을 바꾸면 떠 있는 파드만 보지 않는다. 하나를 다시 띄워 기동 경로까지 확인한다. 초기화 컨테이너와 Job 도 대상이다.",
       "그동안의 위험", "한 대가 빠져 최소 2대를 겨우 채웠다. 한 대를 더 잃었으면 쓰기가 멈췄다. 그래서 브로커 종료 시험(E5)을 뒤로 미뤘다.")

# ───────────────────────── 7 운영
D.section("7 운영")
D.slide("켜는 순서: 명령 하나, 꺼진 상태에서 9분 19초", "앞 단계가 끝나야 다음으로 간다. 주소가 바뀌었으면 고치지 않고 멈춘다.",
        "infra/ops/resume.yml, docs/evidence/ops-automation-20261223/resume-cold.txt, infra/cluster/scripts/stop.sh, docs/guide/04-operator.md", "9분 19초는 1회 측정이다. 끄기는 워커, 컨트롤 플레인 순이고 drain 은 하지 않는다.")
st = [("VM 켜기", "9대, 잠자기 방지"), ("주소 확인", "다르면 멈춤"), ("시계 맞추기", "최대 10회"), ("노드 Ready", "3 + 2 + 4"), ("Vault 봉인 해제", ""), ("PG 정상 대기", "dev · prod"), ("verify.sh", "dev · prod"), ("smoke.sh", "dev 만")]
bs = []
for i, (t, b) in enumerate(st):
    x, y = .6 + (i % 4) * 2.02, 1.95 + (i // 4) * 1.3
    bs.append(box(x, y, 1.76, 1.05, f"**{i+1}. {t}**" + (f"\n{b}" if b else ""), "rose" if i == 1 else "sand" if i == 2 else "mint" if i > 5 else "pale", "ink", 14, pad=.04))
for i in (0, 1, 2, 4, 5, 6):
    link(bs[i], 3, bs[i + 1], 1)
code(.6, 4.55, 7.82, .88, "실행", "cd infra/ops && ansible-playbook resume.yml        # 끄기: infra/cluster/scripts/stop.sh core")
head(8.8, 1.9, 3.9, "이상해 보여도 정상인 것")
for i, (t, b) in enumerate([("주 서버가 바뀐다", "켠 뒤 몇 분 안의 페일오버"), ("파드가 늘었다 준다", "기동 CPU 를 HPA 가 부하로 본다"), ("점검이 실패했다 통과한다", "데이터 1회, 서비스 5회 재시도"), ("smoke 가 dev 만 돈다", "prod 재고를 초기화하기 때문")]):
    box(8.8, 2.3 + i * .79, 3.9, .7, "", "mint")
    text(8.98, 2.33 + i * .79, 3.6, .3, t, 14, "teal", bold=True)
    text(8.98, 2.62 + i * .79, 3.6, .3, b, 14)
notes2("왜 시계가 먼저인가", "VM 이 얼면 시계도 멈춘다. 잠자기 사고 때 685초 늦었다. chrony 를 makestep 1.0 -1 로 두어 언제든 한 번에 고친다.",
       "하면 안 되는 것", "주소가 바뀌었다고 destroy.sh 를 실행하지 않는다. 주문 데이터가 지워진다. 주소가 바뀐 경우의 복구는 시험하지 않았다.", fb="rose")

D.slide("하나뿐인 것과, 고친다면 이 순서로", "아래 넷은 대신할 것이 없다. 오른쪽은 비용이 낮고 효과가 큰 것부터 적은 제안이다.",
        "docs/guide/expert/platform.md §7, CONTRACTS.md §4, docs/open-issues.md, docs/known-limitations.md", "오른쪽 순서는 platform.md 의 제안이고 아직 하지 않은 일이다. NodePort 는 platform 노드 3대 어디서나 열리지만 계약과 설정이 모두 .28 을 가리킨다. 저장은 local-path 라 데이터가 노드 하나에 묶인다. 레지스트리와 백업의 디스크가 어느 노드에 있는지는 저장소에서 확인하지 못했다.")
table(1.9, [2.05, 2.05, 2.1], [["하나뿐인 것", "멈추는 것", "남는 것"], ["맥", "전부, 백업까지", "없음"], ["prod 컨트롤\n플레인", "배포, 확장,\nPG 자동 승격", "이미 뜬 파드,\nRedis 승격(미시험)"], ["platform-w1\n(계약 주소 .28)", "이미지, WAL 보관,\n관측", "prod 서비스\n(디스크가 찰 때까지)"], ["Vault 키 파일", "봉인 해제", "정적 Secret 을\n쓰는 서비스"]], rh=.7)
for i, (t, b) in enumerate([("PG·Kafka 의 requests = limits", "OOM 순서를 바꾼다. 쿼터 재계산 필요"), ("kubelet 예약과 축출 기준", "지금은 설정이 없다"), ("부하 생성기를 다른 컴퓨터로", "앱만의 한계를 잴 수 있다"), ("ArgoCD 소스를 GitHub 로", "gitsnap 을 지운다"), ("백업을 맥 밖으로", "맥 고장에 답한다")]):
    y = 1.9 + i * .71
    box(7.1, y, .56, .62, str(i + 1), "teal", "white", 16, True)
    box(7.75, y, 4.95, .62, "", "mint")
    text(7.93, y + .03, 4.7, .29, t, 14, "teal", bold=True)
    text(7.93, y + .31, 4.7, .29, b, 14)
notes2("절차가 없는 것", "etcd 스냅샷, 노드 drain, 인증서 갱신 훈련. kubeadm 인증서는 약 1년이다. 갱신 뒤 05-addons.sh 를 다시 돌린다.",
       "아직 독립 검증을 받지 않은 것", "주문 0.2.15, 재고 0.2.14, 게이트웨이 0.2.13. 작업자의 시험만 통과했다. 감사 서비스의 힙 50% 도 장시간 부하에서 보지 못했다.", fb="rose")

D.slide("파일 지도: 어디를 열어 볼까", "바꾸기 전에 계약 문서를 먼저 고친다. 확인 명령은 모두 저장소 맨 위에서 실행한다.",
        "CONTRACTS.md, infra/, secops/, observability/, sre/, docs/guide/04-operator.md", "netpol-verify.sh 는 임시 파드를 만들었다 지운다. verify.sh 는 전용 Kafka 토픽에 표시 1건을 남긴다. smoke.sh 는 시험 주문을 넣고 재고를 초기화하므로 표에 넣지 않았다.")
table(1.9, [1.55, 5.35, 5.2], [["알고 싶은 것", "열 파일", "확인하는 명령"],
    ["VM · 주소", "infra/cluster/clusters.conf · networks.conf", "infra/cluster/scripts/status.sh core"],
    ["데이터", "infra/data-ha/overlays/prod/", "infra/data-ha/scripts/verify.sh prod"],
    ["앱 · 확장", "infra/k8s/overlays/prod/kustomization.yaml", "kubectl kustomize infra/k8s/overlays/prod"],
    ["배포", "infra/cicd/argocd/ · argo-rollouts/", "git diff infra/k8s"],
    ["정책", "secops/policies/ · secops/terraform/", "secops/policies/tests/netpol-verify.sh prod"],
    ["경보", "observability/rules/*.yaml", "observability/rules/check.sh"],
    ["장애 시험", "sre/chaos/ · sre/scripts/measure-mttr.sh", "sre/scripts/mem-guard.sh (loadgen.sh 가 실행)"]], rh=.44)
notes2("런북 5개 (sre/runbooks/)", "cnpg-primary-failover, redis-failover-oversell, gateway-bulkhead-503, interrupted-orders, 2026-12-04-host-sleep.",
       "더 깊이", "docs/guide/expert/ 의 platform, dba, observability, security, performance. 사고 전체는 docs/troubleshooting/ 의 TS 번호로 찾는다.")

D.save(OUT, sys.argv[1] if len(sys.argv) > 1 else None)
print(f"{OUT.name}: 슬라이드 {D.n}장, 문제 {len(PROBLEMS)}건")
for p in PROBLEMS:
    print("  -", p)
sys.exit(1 if PROBLEMS else 0)
