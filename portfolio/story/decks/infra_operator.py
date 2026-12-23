#!/usr/bin/env python3
"""인프라 운영자용 덱. VMware, L4, 방화벽, Data Guard·RMAN, Zabbix, 변경관리는 알지만 쿠버네티스는 처음인 사람.

    python3 portfolio/story/decks/infra_operator.py [미리보기 PNG 폴더]

아는 장비를 새 기술에 대응시키고, 그 대응이 깨지는 곳을 먼저 보인다. 파일 이름이 operator.py 가 아닌 것은
파이썬 표준 모듈 operator 를 가리기 때문이다.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import slides_lib as L  # noqa: E402
from deckkit import PROBLEMS, Deck  # noqa: E402

OUT = Path(__file__).resolve().parent / "DEVOPS_infra_operator.pptx"
D = Deck("인프라 운영자를 위한 쿠버네티스 인수인계")
L.use(D, [("· 주인", "· 주(primary)"), ("주인이", "주 서버가"), ("주인을", "주 서버를"), ("주인은", "주 서버는"), ("주인으로", "주 서버로"), ("주인", "주 서버"), ("docker run: 지금 하나 실행해", "수동 설치: 지금 한 번 실행한다"),
          ("떠 있어야 해", "떠 있어야 한다"), ("맥북 · 진짜 컴퓨터 1대", "맥북 · 물리 호스트 1대 (ESXi 격)"),
          ("VM · 가짜 컴퓨터 9대 (쿠버네티스는 이것을 노드라고 부른다)", "VM 9대 · 게스트 (쿠버네티스에서는 노드라고 부른다)"),
          ("파드 하나", "파드 하나 (vSphere 의 Reservation 과 Limit)")])
box, text, link, arrow, table = D.box, D.text, D.link, D.arrow, D.table
GENERAL = "VMware, Oracle, 쿠버네티스의 일반 동작을 설명한 부분은 일반 지식이며 이 저장소에서 시험한 것이 아니다."
KNOW, BREAK = "아는 것으로 바꾸면", "운영자가 조심할 점"


def show(key, **kw):
    L.show(key, here_t=kw.pop("here_t", KNOW), trap_t=kw.pop("trap_t", BREAK), **kw)


# ───────────────────────── 시작
D.section("시작")
D.slide("VM 운영자를 위한 인수인계", dark=True, notes="쿠버네티스를 모르는 인프라 운영자가 처음 받는 자료다. 프로젝트의 동기와 결과는 HUMAN/00 에 있다.")
text(.8, 3.2, 11.6, .5, "VMware, L4, 방화벽, Data Guard, Zabbix 를 아는 사람이 쿠버네티스 티켓 판매 시스템을 넘겨받을 때", 18, "mint")
text(.8, 5.9, 11.6, .4, "아는 장비로 먼저 이해하고, 그 비유가 깨지는 곳을 표시했다", 16, "white")

D.slide("먼저 결론: 장비는 사라지고, 할 일은 남는다", "L4, 방화벽, 이중화 관리 장비가 소프트웨어로 바뀌었다. 점검, 변경, 백업, 장애 대응은 그대로 사람의 일이다.",
        "docs/guide/expert/platform.md §1·§7, docs/guide/04-operator.md, infra/ops/README.md", "마지막 줄은 이 환경의 한계다. 연습용이며 고가용성 환경이 아니다.")
D.cards(1.95, 2.55, [
    ("저절로 되는 것", "죽은 프로그램을 다시 띄우기\nDB 주 서버 바꾸기\n바쁠 때 개수 늘리기\n느린 카탈로그 새 버전 되돌리기\n끊긴 결제를 15분 뒤 환불하기", "mint", "teal"),
    ("사람이 하는 것", "경보 화면 보기\n운영 배포 누르기\n복원 훈련 돌리기\n맥을 켜고 끄기\n맥 덮개를 열어 두기", "sand", "ink"),
    ("아직 없는 것", "경보 문자나 메일\n판매를 멈추는 스위치\n서버 정비(drain) 절차\n맥 밖의 백업\n덮개를 닫아도 안 자는 설정", "rose", "coral")], pt=16)
text(.6, 4.8, 12.1, .35, "이 덱의 순서", 16, "ink", bold=True)
D.flow(5.25, .75, [("서버", "pale", "ink"), ("네트워크", "pale", "ink"), ("데이터·백업", "pale", "ink"), ("변경·배포", "pale", "ink"), ("감시·장애", "pale", "ink"), ("첫날 점검", "teal", "white")], gap=.35, pt=16)
text(.6, 6.3, 12.1, .4, "모두 맥 한 대 위의 VM 이다. 파드 하나, DB 한 대의 고장은 견디지만 맥이 멈추면 전부 멈춘다", 16, "coral", bold=True)

D.slide("대응표 1: 서버와 네트워크", "왼쪽을 알면 가운데를 이해할 수 있다. 사고는 오른쪽에서 난다.",
        "docs/guide/expert/platform.md §2·§3, CONTRACTS.md §4, secops/README.md §3, TS-011", "왼쪽 열은 일반적인 장비 지식이고, 가운데와 오른쪽 열은 이 저장소의 구성이다. VM 하나만 스냅샷으로 되돌리면 DB 사본과 etcd 가 어긋난다는 것은 일반 지식이며 여기서 시험하지 않았다. " + GENERAL)
table(1.9, [2.7, 3.7, 5.7], [
    ["아는 것", "여기서는", "대응이 깨지는 곳"],
    ["VMware ESXi", "Tart (맥 위의 가상화)", "맥 한 대뿐이다. 옮겨 갈 다른 호스트가 없다"],
    ["VM 한 대", "노드. 그 안에 파드가 여럿", "파드는 고쳐 쓰지 않는다. 지우고 새로 만든다"],
    ["vMotion", "없음", "옮기지 않고 다른 노드에 새로 띄운다. 주소가 바뀐다"],
    ["vSphere HA", "Deployment", "프로그램 단위로 다시 띄운다. 같은 버그면 또 죽는다"],
    ["DRS (부하 분산)", "스케줄러", "처음 놓을 때만 고른다. 한쪽에 쏠려도 다시 옮기지 않는다"],
    ["L4 스위치, VIP", "Service 와 NodePort", "가상 IP 는 이 맥에서 막힌다. 서버 IP 와 고정 포트를 쓴다"],
    ["방화벽 장비", "CiliumNetworkPolicy", "IP 가 아니라 이름표로 연다. 양쪽을 모두 열어야 한다"],
    ["스냅샷, 재부팅", "Git 되돌리기, 백업 복원", "VM 하나만 되돌리지 않는다. 켜고 끄기는 정해진 스크립트로"]], .54, 14)

D.slide("대응표 2: 데이터와 운영", "개념은 거의 같다. 누가 판단하고 어디에 남는지가 다르다.",
        "infra/data-ha/README.md §3, docs/guide/expert/platform.md §3, observability/README.md §1, infra/cicd/README.md §2", "Data Guard 와 RMAN 비유는 역할을 설명하기 위한 것이다. 제품 기능이 같다는 뜻이 아니다. Data Guard 의 자동 전환도 Observer 가 살아 있어야 한다. " + GENERAL)
table(1.9, [2.7, 3.7, 5.7], [
    ["아는 것", "여기서는", "대응이 깨지는 곳"],
    ["Data Guard", "CloudNativePG 사본 2대", "Observer 격인 cp 가 1대다. 배포와 확장도 함께 맡는다"],
    ["역할 기반 서비스", "pg-main-rw", "TAF 같은 이어받기가 없다. 끊긴 요청은 다시 보내야 한다"],
    ["RMAN, 아카이브", "Barman, WAL 보관", "보관이 밀리면 DB 디스크가 찬다. 이것은 Oracle 과 같다"],
    ["공유 스토리지", "없음. 노드마다 자기 디스크", "노드를 잃으면 그 사본은 다시 만들어야 한다"],
    ["Zabbix", "Prometheus, Grafana", "문자나 메일이 오지 않는다. 화면을 직접 봐야 한다"],
    ["변경 요청서", "Git 변경 내용 + ArgoCD", "결재 기능이 아니다. Sync 를 누르는 사람이 확인한다"],
    ["서버 작업 절차서", "Ansible, 스크립트", "맥에서 실행한다. 서버 SSH 접속은 원인 조사에만 쓴다"]], .59, 14)

# ───────────────────────── 1 서버
D.section("1 서버")
show("pod", title="VM 안에 또 무엇이 있나?", lead="VM 은 그대로 있다. 그 안에 프로그램을 포장한 컨테이너가 돌고, 파드는 컨테이너를 묶는 단위다.",
     here="Tart 가 하이퍼바이저이고, VM 이 노드다. VM 9대를 dev(연습), prod(운영), platform(관리) 세 클러스터로 나눴다.",
     trap="파드에 들어가 고친 것은 파드가 새로 뜨면 사라진다. 고칠 것은 Git 의 설정 파일이다.")
show("declarative", title="작업 지시서가 아니라 목표를 적는다", lead="'3대를 띄워라'가 아니라 '항상 3대여야 한다'고 적는다. 쿠버네티스가 계속 맞춘다.",
     here="vSphere HA 가 VM 을 다시 켜듯 파드를 다시 띄운다. 다만 쉬지 않고 비교하고, 개수까지 맞춘다.",
     trap="파드를 지워도 곧 새로 뜬다. 멈추려고 지우는 것은 소용없다. 주문 파드를 지우면 결제 도중 끊긴 주문만 생긴다.")
arrow(11.1, 4.2, 11.1, 4.73)  # 공용 그림의 화살촉이 아래 띠에 가려 다시 긋는다
show("requests", title="메모리 예약과 상한: 초과 할당은 여기도 있다", here_t="실제로 난 사고",
     here="예약을 모두 지켰는데도 부하 시험에서 노드 메모리가 바닥나 DB 와 Kafka 가 재시작했다(TS-143). 지금은 85%에서 시험을 멈춘다.",
     trap="벌루닝도 스왑도 없다(노드 설정에서 swap 을 껐다). 상한을 넘은 프로그램은 죽고, 노드가 바닥나면 다른 것도 죽는다.",
     notes="requests 는 vSphere 의 Reservation, limits 는 Limit 에 해당한다. swap 을 끄는 곳은 infra/cluster/ansible/roles/common/tasks/main.yml 이다. " + GENERAL)

D.slide("서버 9대와, 하나뿐인 것 네 가지", "막대 높이는 VM 메모리에 비례한다. 빨간 것은 하나뿐이라 고장 나면 대신할 것이 없다.",
        "infra/cluster/clusters.conf, docs/guide/expert/platform.md §2·§7, HOWTOUSE.md §8, docs/known-limitations.md 9절", "cp(컨트롤 플레인)는 vCenter 의 일과 HA 판단을 함께 한다. cp 가 죽으면 죽은 노드의 파드를 다른 노드에 띄우지 못하고, 죽은 파드가 Service 대상에서 빠지지도 않는다. etcd 스냅샷 절차는 저장소에 없다. cp 를 끄는 시험은 하지 않았다. " + GENERAL)
box(.6, 1.9, 7.3, 4.55, "", None, line="coral")
text(.8, 1.98, 6.9, .35, "맥 1대 · CPU 16코어 · 메모리 128 GB (VM 합계 71 GB)", 14, "coral", bold=True)
base_y, k = 5.35, .2
for X, name, nodes in ((.8, "platform\n관리", [("cp", 3, 1), ("w1", 8, 1), ("w2", 8, 0)]), (3.2, "dev\n연습", [("cp", 3, 0), ("w1", 10, 0)]),
                       (4.85, "prod\n운영", [("cp", 3, 1), ("w1", 12, 0), ("w2", 12, 0), ("w3", 12, 0)])):
    for i, (n, gb, one) in enumerate(nodes):
        box(X + i * .74, base_y - gb * k, .68, gb * k, f"{n}\n{gb}" if gb > 3 else f"{n} {gb}", "coral" if one and (name[0] != "p" or n != "cp" or name.startswith("prod")) else "teal", "white", 14, True, shape="rect", pad=.02)
    text(X, base_y + .1, len(nodes) * .74 - .06, .75, name, 14, "ink", "c", True)
text(.8, 2.4, 3, .3, "숫자는 메모리(GB)", 14, "gray")
y = 1.9
for t, b, h in (("맥", "전부 멈춘다. 백업도 이 안에 있다", .8),
                ("prod cp (vCenter + HA 판단)", "배포, 확장, DB 전환, 다른 서버에 다시 띄우기가 멈춘다. 이미 뜬 파드는 돈다. etcd 백업 절차가 없어 디스크를 잃으면 되살릴 방법이 없다", 1.6),
                ("platform w1 의 IP", "이미지 받기, 백업 보관, 관측이 멈춘다. 판매는 이어진다", .95),
                ("열쇠 파일 (접속 파일, Vault 키)", "사본이 없다. 지우면 접속할 방법이 없다", .9)):
    box(8.2, y, 4.5, h, "", "rose"); text(8.4, y + .08, 4.1, .32, t, 16, "coral", bold=True); text(8.4, y + .42, 4.1, h - .45, b, 14)
    y += h + .1
text(.6, 6.58, 12.1, .35, "판매가 이어져도 백업 보관이 오래 멈추면 DB 디스크가 찬다", 14, "ink", bold=True)

# ───────────────────────── 2 네트워크
D.section("2 네트워크")
show("l4", title="L4 스위치와 VIP 는 어디 있나?",
     here="Service 가 VIP 와 풀 설정이고, readiness 검사가 헬스 체크다. 검사에 실패한 파드는 풀에서 빠진다.",
     trap="가상 IP 가 막혀 서버 IP 로 접속한다(TS-011). 판매 API 는 다른 prod 서버 IP 로도 열린다. platform 의 .28 은 주소로 박혀 있어 대신할 수 없다.",
     notes="NodePort 는 모든 노드에서 열린다. 다만 레지스트리, 백업, 관측은 다른 클러스터가 192.168.67.28 로 고정해 쓴다(CONTRACTS.md §4). 사람이 다른 IP 로 화면을 열 수는 있어도 이미지 받기와 백업 보관은 돌아오지 않는다.")
show("firewall", title="방화벽 정책은 어디서 여나?",
     here="기본은 모두 차단이고 서비스마다 정책 파일이 하나씩 있다. 막힌 것은 Hubble 로 그 순간에만 보인다. 약 1분 뒤 덮이니 재현하면서 본다(TS-043).",
     trap="새 프로그램은 정책을 함께 넣지 않으면 막힌다. DNS 를 빠뜨리면 이름을 못 찾아 '연결 안 됨'으로 보인다.",
     notes="점검 스크립트: secops/policies/tests/netpol-verify.sh prod (18 / 18 PASS, HOWTOUSE.md §4). IP 가 아니라 이름표(라벨)로 상대를 정한다.")

D.slide("접속 주소: 어디로 들어가나", "모두 서버 IP 와 고정 포트다. 관리 화면은 platform w1 한 곳에 모여 있다.",
        "HOWTOUSE.md §3, CONTRACTS.md §4", "비밀번호는 문서에 적지 않는다. 확인하는 명령은 HOWTOUSE.md §3 에 있다. IP 는 DHCP 로 받은 값이라 바뀔 수 있다.")
table(1.9, [2.9, 4.3, 4.9], [
    ["무엇", "주소", "언제 여나"],
    ["울린 경보 목록", "http://192.168.67.28:30909/alerts", "출근하면 가장 먼저"],
    ["Grafana", "http://192.168.67.28:30300", "언제부터 나빠졌는지 볼 때"],
    ["ArgoCD", "https://192.168.67.28:30443", "배포할 때, 설정이 달라졌는지 볼 때"],
    ["Vault", "https://192.168.67.28:30820", "비밀 보관. 켜면 봉인 상태이고 resume.yml 이 푼다"],
    ["판매 API (prod)", "https://192.168.67.33:30843", "손님이 들어오는 문"],
    ["판매 API (dev)", "https://192.168.67.31:30843", "먼저 올려 보는 곳"],
    ["클러스터 조작", "infra/cluster/kubeconfig/<이름>.yaml", "맥에서 kubectl 에 붙이는 접속 파일"]], .51, 14)
box(.6, 6.15, 12.1, .72, "비밀번호를 확인하는 명령은 HOWTOUSE.md §3 에 있다\nIP 가 바뀌면 인증서와 접속 파일이 모두 어긋난다. status.sh 의 DRIFT 열이 '-' 인지 본다", "sand", "ink", 14, True)

D.slide("상태를 보는 명령 다섯 줄", "vSphere Client 대신 맥의 터미널에서 본다. 다섯 줄 모두 보기만 하고 아무것도 바꾸지 않는다.",
        "HOWTOUSE.md §1, docs/guide/04-operator.md, sre/scripts/mem-guard.sh", "describe 는 쿠버네티스의 일반 명령이고 저장소 문서에 예시가 없다. 나머지는 저장소의 문서나 스크립트가 쓰는 형태다. " + GENERAL)
box(.6, 1.9, 12.1, .95, "먼저 저장소 맨 위 폴더에서: export K=infra/cluster/kubeconfig\n모든 줄 앞에 붙인다: kubectl --kubeconfig $K/prod.yaml", "ink", "white", 16, True)
table(3.05, [4.9, 3.4, 3.8], [
    ["뒤에 붙일 말", "vSphere 로 치면", "무엇을 보나"],
    ["get nodes", "호스트 목록", "모두 Ready 인지"],
    ["top nodes", "호스트의 메모리 그래프", "워커가 85% 에 가까운지"],
    ["get pods -A", "VM 목록과 전원 상태", "Running 이 아닌 것, 재시작 횟수"],
    ["-n ticketing describe pod <이름>", "VM 의 이벤트 탭", "왜 안 뜨는지. 맨 아래 Events"],
    ["-n ticketing logs <이름> --since=1h", "게스트 안의 로그 파일", "프로그램이 남긴 말"]], .52, 14)
box(.6, 6.35, 12.1, .5, "delete, scale, apply 는 바꾸는 명령이다. 절차에 적힌 것만 실행한다", "rose", "coral", 14, True)

# ───────────────────────── 3 데이터
D.section("3 데이터")
show("storage", title="공유 스토리지 없이 이중화를 어떻게 하나?", lead="서버마다 자기 디스크에 사본을 둔다. 주 서버가 죽으면 사본 하나를 새 주 서버로 올린다.",
     here="RAC 처럼 디스크를 함께 쓰지 않는다. Data Guard 처럼 사본을 따로 두고, 오퍼레이터라는 프로그램이 전환한다.",
     trap="사본 3벌에 운영 서버도 3대라 빈자리가 없다. 서버 하나를 잃으면 돌아올 때까지 2벌로 버틴다. 서버를 끄는 시험은 기록이 없다.")
show("failover", title="DB 주 서버가 죽으면 무엇을 하나?", lead="보통은 기다린다. 전환은 자동이고, 접속 이름 pg-main-rw 도 그대로다. 1분이 지나도 안 되면 움직인다.",
     here="Data Guard 의 자동 전환에 가깝다. 사본 1대가 디스크에 적어야 '성공'이라 답한다. 시험에서 답한 주문 143건은 모두 남았다.",
     trap="1분 넘게 503 이면 prod cp 를 본다. 사본 2대가 모두 죽으면 주문이 멈춘다. 설계대로이니(최대 보호 모드 격) 손으로 풀지 않는다.",
     notes="전환은 cp 가 살아 있어야 된다. 중단 시간은 33.1 / 27.7 / 27.0초로 목표 30초를 3회 중 1회 넘었다. 동기 복제 설정은 any 1, dataDurability: required 이고 사본이 모두 사라지면 쓰기를 막는 것이 의도다(patch-cnpg.yaml). 사본 2대를 모두 끄는 시험은 기록이 없다. " + GENERAL)
show("sentinel", title="Redis 는 왜 보초가 셋인가?", lead="주 서버가 죽었는지 다수결로 정하기 위해서다. 셋 중 둘이 동의하면 사본 하나가 주 서버가 된다.", here_t="경보가 울리면",
     here="'주 서버가 둘'(RedisMultipleMasters)이면 바로 담당자를 부른다. Redis 를 지우거나 재시작하지 않는다.",
     trap="Redis 는 버려도 되는 캐시가 아니다. 좌석 예약과 대기 줄이 들어 있다. 비우는 명령 FLUSHALL 은 금지다.")
show("backup", title="백업은 RMAN 과 무엇이 같은가?", lead="같은 생각이다. 매일 오전 11시(한국 시각)에 전체를 뜨고, 변경 기록(WAL)을 계속 보관해 이어 붙인다.",
     here="전체 백업은 RMAN, WAL 은 아카이브 로그다. 14일 보관한다. 복원 훈련은 restore-drill.yml 이고 114초와 125초가 걸렸다.",
     trap="저장소가 차서 보관이 약 4시간 반 멈췄는데 경보가 없었다(TS-141). 지금은 경보가 있다. 백업도 같은 맥 안에 있다.",
     notes="예약은 0 0 2 * * * (infra/data-ha/overlays/prod/scheduled-backup.yaml), 보관 기간은 14d (backup-objectstore.yaml). 시간대는 UTC 라서 한국 시각 오전 11시다(같은 파일 1행, infra/data-ha/README.md §3). 복원은 임시 DB 로 하며 운영 DB 를 덮어쓰지 않는다.")

# ───────────────────────── 4 변경
D.section("4 변경")
show("gitops", title="변경은 어떻게 반영하나?", lead="설정 파일을 고치면 ArgoCD 가 '다르다'고 보여 준다. 사람이 Sync 를 눌러야 실제로 바뀐다.",
     here="변경 요청서가 Git 의 변경 내용이고, 작업 실행이 Sync 버튼이다. 급히 손으로 고친 것도 '다르다'로 드러난다.",
     trap="ArgoCD 는 GitHub 가 아니라 맥의 작업 폴더 사본을 본다. 커밋하지 않은 파일도, 새로 만든 파일도 배포된다. git status 로 새 파일부터 본다.")

D.slide("운영 변경 절차: 다섯 단계와 되돌리기", "dev 에서 먼저 확인하고, prod 는 바뀐 줄을 눈으로 본 뒤에 누른다.",
        "infra/cicd/README.md §2, infra/cicd/argocd/build-snapshot.sh, docs/guide/expert/platform.md §3.1, HOWTOUSE.md §4", "데이터 계층(PostgreSQL, Redis, Kafka)은 ArgoCD 밖에 있고 infra/data-ha/scripts/deploy.sh 로 배포한다. 이전 스냅샷으로 되돌리는 방법은 시험하지 않았다. 2단계의 전체 명령은 git status --short infra/k8s 와 git diff HEAD infra/k8s 다. git diff 만 쓰면 새 파일과 이미 stage 한 변경이 보이지 않는다. verify.sh 는 DB, Redis, Kafka 만 본다.")
fs = D.flow(2.0, 1.35, [("1. 버전을\n바꾼다", "pale", "ink"), ("2. 바뀐 줄을\n확인한다", "sand", "ink"), ("3. 사본을\n만든다", "pale", "ink"), ("4. 차이를 보고\nSync 한다", "teal", "white"), ("5. 점검한다", "mint", "ink")], gap=.4, pt=16)
for f, t in zip(fs, ["overlays 폴더의\n이미지 버전", "git status, git diff HEAD\n새 파일도 배포된다", "build-snapshot.sh\n비밀번호가 있으면 중단", "ticketing-dev 먼저\n그다음 ticketing-prod", "Synced, Healthy\n이미지 버전, 경보 목록"]):
    text(f.x - .18, 3.5, f.w + .36, .65, t, 14, "gray", "c")
for i, (t, b, f, c) in enumerate([
        ("되돌리기", "버전을 이전 값으로 적고 같은 다섯 단계를 다시 밟는다. ArgoCD 이력으로 되돌리기는 어렵다", "sand", "ink"),
        ("같은 버전 금지", "같은 버전 이름으로 이미지를 다시 올리지 않는다. 서버에 남은 옛 이미지가 계속 돈다", "rose", "coral"),
        ("ArgoCD 밖", "DB, Redis, Kafka 와 방화벽 정책은 이 절차에 없다. 따로 스크립트와 명령으로 적용한다", "pale", "ink")]):
    X = .6 + i * 4.13
    box(X, 4.6, 3.84, 1.65, "", f); text(X + .2, 4.75, 3.44, .35, t, 16, c, bold=True); text(X + .2, 5.2, 3.44, 1.05, b, 14)
text(.6, 6.5, 12.1, .35, "verify.sh 는 DB·Redis·Kafka 만 본다. smoke.sh prod 는 시험 좌석(evt-1001/VIP)을 팔지 않을 때만 돌린다", 14, "coral", bold=True)

show("canary", title="나쁜 버전이 나가면 누가 되돌리나?", lead="카탈로그(조회) 서비스만 자동이다. 새 버전을 조금 내보내 시험하고, 나쁘면 스스로 되돌린다.",
     here_t="실제로 재 보니", here="지연을 넣은 뒤 6.4~9.6초 만에 새 버전을 치웠다(4회, 부하 없음). 되돌린 뒤에는 버전 설정도 이전 값으로 고쳐야 한다.",
     trap="주문, 재고 등 나머지 6개는 자동으로 되돌리지 않는다. 배포한 사람이 지켜보고 직접 되돌린다.")

# ───────────────────────── 5 감시
D.section("5 감시")
show("metrics", title="Zabbix 는 어디로 갔나?", lead="Alloy 가 에이전트, Prometheus 가 수집 서버와 DB, Grafana 가 화면이다. 관측은 platform 에 모은다.",
     here="트리거는 규칙 파일이다. 63개 중 경보는 43개, 나머지 20개는 계산용이다. 지표는 3일만 보관한다.",
     trap="경보를 밖으로 보내지 않는다(사용자 방침). 화면을 안 보면 놓친다. 로그는 Loki 에 72시간, 추적은 Tempo 에 24시간 남는다.")

D.slide("경보가 울리면 처음 할 일", "먼저 경보에 적힌 cluster 를 본다. dev 인지 prod 인지에 따라 급한 정도가 다르다.",
        "docs/guide/04-operator.md, observability/rules/", "이 표는 04-operator.md 의 요약이다. 명령은 그 문서에서 복사한다. PostgreSQL 이나 Redis 의 주 서버가 없다는 경보는 실제 장애로 울려 보지 않았다.")
table(1.9, [3.9, 2.9, 5.3], [
    ["경보 이름", "뜻", "처음 할 일"],
    ["NodeNotReady", "서버(VM)가 응답 없음", "status.sh core 로 VM 과 시계를 본다"],
    ["CNPGNoPrimary", "DB 주 서버 없음", "prod-cp VM 이 살아 있는지 본다"],
    ["PostgresWalArchiveStuck", "WAL 보관이 밀림", "백업 저장소가 찼는지 본다. 미루지 않는다"],
    ["RedisMultipleMasters", "Redis 주 서버가 둘", "바로 담당자를 부른다. 건드리지 않는다"],
    ["RedisMemoryNearLimit", "Redis 가 거의 참", "부하 시험이 돌면 멈춘다. FLUSHALL 금지"],
    ["KafkaDLQNotEmpty", "처리 못 한 메시지", "dlq-replay.py 로 새 실패가 있는지 본다"],
    ["CollectorSilent", "지표가 끊김", "서비스 고장과는 다르다. status.sh 부터"]], .54, 14)
text(.6, 6.45, 12.1, .4, "경보가 없어도 의심되면 verify.sh prod 로 직접 확인한다", 16, "coral", bold=True)

D.slide("일부러 고장 내 본 결과", "전환 훈련처럼 하나씩 끊고, 손님이 느낀 것과 데이터를 함께 확인했다.",
        "sre/reports/README.md §6·§7.3, e3-cnpg-kill-0.2.13/, e7-refund-drill/, TS-062·101",
        "실험마다 앱 버전과 부하 조건이 다르다. 서로 빠르기를 비교하는 표가 아니다. 주문 파드 0.2.0, Kafka 0.2.2, DB 0.2.13, 결제 도중 0.2.15. Redis 는 파드를 45초 멈추게 한 시험이다.")
table(1.9, [3.3, 4.1, 4.7], [
    ["끊은 것", "손님이 느낀 것", "데이터"],
    ["주문 파드 1개", "시험 주문 실패 0, 부하 쪽 503 9건", "처리 중이던 주문 1건이 끊겼다"],
    ["DB 주 서버", "주문 27.0~33.1초 중단 (3회)", "성공이라 답한 143건 유실 0"],
    ["Kafka 서버 1대", "주문 4,800건 실패 0", "밀린 소식은 71.2초 뒤 모두 발송"],
    ["Redis 주 서버 45초", "이어졌다. 첫 시험의 45건은 결제 실패", "처음에는 214장 초과판매. 고친 뒤 0"],
    ["결제 도중 주문 서버", "응답이 끊긴다", "11건 모두 정리 (재시도 6, 자동 환불 5)"]], .6, 14)
box(.6, 5.75, 12.1, .95, "아직 해 보지 않은 것\n서버(VM) 하나 끄기 · prod 관리 서버(cp) 끄기 · VM 주소가 바뀐 상태에서 켜기", "rose", "coral", 16, True)

D.slide("사고 기록: 메모리가 바닥난 4분", "부하 시험 중 운영 서버 w2 가 가득 찼다. 막는 장치가 없던 때의 기록이다. 가로 길이는 실제 시간에 비례한다.",
        "docs/guide/expert/platform.md §4.2, sre/reports/03-hpa-node-memory/, sre/reports/02-write-refund-fix/, TS-143",
        "2026-12-23 두 번째 시험의 기록이다. PG 가운데 1대는 이 시험이 시작되기 전에 이미 재시작한 것으로 추정한다. 커널이 직접 죽인 것은 수집기 alloy 다.")
x0, sc = .6, 12.1 / 265
at = lambda sec: x0 + sec * sc
for a, b, f, t, c in ((0, 74, "mint", "77% → 85%", "ink"), (74, 117, "sand", "85% 넘음", "ink"), (117, 265, "coral", "상태 조회 멈춤 (kubectl top 기록 없음)", "white")):
    box(at(a), 2.85, (b - a) * sc, .8, t, f, c, 14, True, shape="rect", pad=.03)
for s, t in ((0, "11:23:01"), (74, "11:24:15"), (117, "11:24:58"), (265, "11:27:26")):
    text(at(s) - (0 if s == 0 else 1.1 if s == 265 else .55), 3.72, 1.1, .3, t, 14, "gray", "l" if s == 0 else "r" if s == 265 else "c", True)
arrow(at(74), 2.3, at(74), 2.82, "teal"); text(at(74) - 2.2, 1.95, 4.4, .32, "지금은 여기서 시험을 멈춘다", 14, "teal", "c", True)
arrow(at(211), 2.3, at(211), 2.82, "coral"); text(at(211) - 2.3, 1.95, 4.6, .32, "11:26:32 커널이 수집기를 강제 종료", 14, "coral", "c", True)
D.cards(4.4, 1.95, [
    ("피해", "DB 3대(1대는 시험 직전으로 추정)와 Kafka 1대가 재시작했다. 11시 백업도 실패했다. 초과판매·중복결제 0", "rose", "coral"),
    ("원인", "예약은 지켰지만 상한의 합이 서버보다 컸다. 부하 생성기 44개 중 30개가 w2 에 몰렸다", "sand", "ink"),
    ("지금은", "mem-guard.sh 가 85%에서 부하를 끊는다. 그날 밤 실제로 한 번 끊었고 DB 는 재시작하지 않았다", "mint", "teal")], pt=14, head=16)

# ───────────────────────── 6 첫날
D.section("6 첫날")
D.slide("첫날 점검: 위에서부터 차례로", "저장소 맨 위 폴더에서 실행한다. 1~4번은 업무 데이터를 바꾸지 않는다. 5번은 prod 에 임시 DB 를 만들었다 지운다.",
        "docs/guide/04-operator.md, HOWTOUSE.md §2, infra/ops/README.md", "smoke.sh prod 는 시험 주문을 넣고 evt-1001/VIP 의 재고를 100, 판매 수를 0 으로 되돌린다. 그래서 첫날 목록에 넣지 않았다. status.sh 는 VM 이 꺼져 있어도 종료 코드가 0 이므로 화면을 읽어야 한다. verify.sh 는 Kafka 에 시험 메시지를 남기므로 완전한 읽기 전용은 아니다. 복원 훈련은 운영 DB 에서 WAL 파일을 한 번 넘기고, 워커가 모두 85% 이상일 때만 스스로 멈춘다. 돌리기 전에 top nodes 로 여유를 본다. 복원된 값이 훈련 시작 때보다 적으면 실패로 끝난다.")
for i, (t, c, ok, f) in enumerate([
        ("서버와 시계", "infra/cluster/scripts/status.sh core", "노드 9개 Ready, DRIFT '-'\n시계 차이 2초 이내", "pale"),
        ("DB · Redis · Kafka", "infra/data-ha/scripts/verify.sh prod", "RESULT PASS", "pale"),
        ("울린 경보", "http://192.168.67.28:30909/alerts", "Watchdog 은 늘 울린다\nDLQ 경보는 옛 메시지일 수 있다", "pale"),
        ("배포 상태", "ArgoCD 화면의 ticketing-prod", "Synced, Healthy", "pale"),
        ("백업이 되살아나나", "(cd infra/ops && ansible-playbook restore-drill.yml)", "약 2분. WAL·백업 경보가 없고\n워커 메모리에 여유가 있을 때만", "sand")]):
    y = 1.9 + i * .76
    box(.6, y, 12.1, .68, "", f); box(.7, y + .09, .5, .5, str(i + 1), "ink", "white", 16, True, shape="oval", pad=0)
    text(1.4, y + .06, 2.1, .58, t, 14, "ink", bold=True, anchor="m"); text(3.5, y + .06, 5.3, .58, c, 14, "teal", bold=True, anchor="m"); text(8.9, y + .06, 3.7, .58, ok, 14, "ink", anchor="m")
box(.6, 5.85, 5.9, .95, "VM 이 꺼져 있으면 이것부터 (9분 19초)\n(cd infra/ops && ansible-playbook resume.yml)", "teal", "white", 14, True)
box(6.8, 5.85, 5.9, .95, "smoke.sh prod 는 첫날에 돌리지 않는다\n시험 좌석의 재고와 판매 수를 초기화한다", "rose", "coral", 14, True)

D.slide("막히면 펼칠 문서와, 하면 안 되는 것", "증상별 순서는 04-operator.md 하나에 모여 있다. 나머지는 거기서 갈라진다.",
        "docs/guide/04-operator.md, sre/runbooks/, docs/open-issues.md", "하면 안 되는 것은 모두 데이터를 잃거나 어긋나게 하는 행동이다. 이유는 04-operator.md 와 HOWTOUSE.md §8 에 있다. 맥이 약 15분 잠들었던 사고는 완전 정상화까지 34분 걸렸다(sre/runbooks/2026-12-04-host-sleep.md). DB, Redis, 503 런북은 2026-12-04 의 기록에서 시작했으므로 맨 위의 정정부터 읽는다. 담당자 연락처는 04-operator.md 에도 비어 있다.")
table(1.9, [3.0, 4.6], [
    ["상황", "문서"],
    ["무엇이 문제인지 모름", "docs/guide/04-operator.md"],
    ["DB 주 서버가 바뀜", "sre/runbooks/cnpg-primary-failover.md"],
    ["Redis 주 서버가 바뀜", "sre/runbooks/redis-failover-oversell.md"],
    ["결제하다 끊긴 주문", "sre/runbooks/interrupted-orders.md"],
    ["주문이 몰려 503", "sre/runbooks/gateway-bulkhead-503.md"],
    ["맥이 잠들었다 깸", "resume.yml 먼저 (04-operator.md 의 '가')"],
    ["아직 못 고친 것", "docs/open-issues.md"]], .54, 14)
box(8.5, 1.9, 4.2, 4.32, "", "rose"); text(8.7, 2.02, 3.8, .35, "하지 않는다", 16, "coral", bold=True)
text(8.7, 2.5, 3.8, 3.8, "맥 덮개 닫기, 전원 뽑기\n→ VM 9대가 시계째 멈춘다\n\ndestroy.sh 실행\n→ 주문 데이터가 지워진다\n\nDB 값을 손으로 고치기\n→ 좌석과 장부가 어긋난다\n\n주문 파드를 한꺼번에 지우기\n→ 끊긴 결제가 생긴다\n\nWAL 이나 백업 지우기\n→ 되살릴 수 없게 된다", 14)
box(.6, 6.4, 12.1, .45, "확실하지 않으면 지우지 말고 담당자를 부른다 · 연락처: (비어 있음. 인계 때 받아 적는다)", "ink", "white", 14, True)

D.save(OUT, sys.argv[1] if len(sys.argv) > 1 else None)
print(f"{OUT.name}: 슬라이드 {D.n}장, 문제 {len(PROBLEMS)}건")
for p in PROBLEMS:
    print("  -", p)
sys.exit(1 if PROBLEMS else 0)
