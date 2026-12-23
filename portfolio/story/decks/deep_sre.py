#!/usr/bin/env python3
"""SRE·관측 심화 덱. 규칙, 측정 방법, 장애 실험의 숫자를 어디까지 믿을 수 있는지 따진다.

    python3 portfolio/story/decks/deep_sre.py [미리보기 PNG 폴더]

숫자와 발췌는 각 장의 출처에 적은 파일에서 옮겼다. 발췌는 줄바꿈만 바꾸고, 줄인 곳은 … 로 적었다.
플랫폼 구성은 deep_infra.py, 코드 안쪽은 deep_backend.py 가 맡는다.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from deckkit import PROBLEMS, Deck  # noqa: E402

OUT = Path(__file__).resolve().parent / "DEVOPS_deep_sre.pptx"
D = Deck("SRE·관측 심화: 이 숫자를 어디까지 믿을 수 있나")
box, text, link, arrow, table, flow, icon, bars = D.box, D.text, D.link, D.arrow, D.table, D.flow, D.icon, D.bars


def two(a_t, a, b_t, b, y=5.5):
    """아래쪽 두 상자. 왼쪽은 읽는 법, 오른쪽은 남은 의심."""
    for x, t, s, f, c in ((.6, a_t, a, "mint", "teal"), (6.8, b_t, b, "sand", "ink")):
        box(x, y, 5.9, 1.4, "", f)
        text(x + .2, y + .1, 5.5, .3, t, 14, c, bold=True)
        text(x + .2, y + .44, 5.5, .9, s, 14)


def code(x, y, w, h, title, body, pt=12):
    """설정이나 식의 발췌."""
    text(x, y, w, .3, title, 14, "teal", bold=True)
    box(x, y + .35, w, h - .35, body, "pale", "ink", pt, line="gray", shape="rect", align="l", pad=.2)


# ───────────────────────── 시작
D.section("시작")
D.slide("이 숫자를 어디까지 믿을 수 있나", dark=True, notes="SRE 나 관측 담당자가 이 프로젝트의 측정과 경보를 뜯어보는 덱이다. SLO, 트레이스, 부하 모델은 안다고 본다.")
text(.8, 3.15, 11.6, .5, "SRE · 관측 심화 · 규칙, 측정, 장애 실험의 원본까지", 24, "gold")
text(.8, 3.95, 11.6, 1.2, "Gate 5(성능과 복구)는 FAIL 이다. 목표를 낮추지 않았다.\n이 덱은 왜 못 미쳤는지, 그 숫자를 어떻게 쟀는지, 잘못 잰 것은 무엇이었는지를 다룬다.", 18)
box(.8, 5.45, 5.4, .95, "", "white")
for i, n in enumerate(["prometheus", "grafana-tempo", "grafana-loki", "opentelemetry", "grafana-k6", "chaos-mesh"]):
    icon(n, 1.05 + i * .84, 5.68, .5)
text(.8, 6.65, 11.6, .3, "2026-12-24 기준. 플랫폼 구성은 DEVOPS_deep_infra, 코드 안쪽은 DEVOPS_deep_backend 에서 다룬다", 12, "pale")

D.slide("먼저 결론: 믿을 것과 믿지 말 것", "모든 시험이 맥 한 대에서 돌았고 대부분 1~3회다. 그 안에서 확실한 것과 추정을 가른다.",
        "docs/guide/expert/observability.md §1·§5, docs/guide/expert/performance.md §1·§4, sre/reports/README.md",
        "이 표가 덱 전체의 요약이다. 가운데 열은 원본이 있는 것이고, 오른쪽 열은 원본으로 말할 수 없는 것이다.")
table(1.9, [2.0, 5.05, 5.05], [
    ["주제", "원본으로 확인한 것", "아직 말할 수 없는 것"],
    ["정합성", "쓰기 시험에서 초과판매 · 중복결제 · 장부 차이 0", "대량 쓰기 중 DB 장애의 유실"],
    ["쓰기", "현재 배포본 178.1 / 200.4 TPS, 목표 500 미달", "맥 CPU 가 유일한 병목인지"],
    ["읽기", "캐시 없이 3,500 RPS 에서 503 이 13.78%", "주소가 다양한 실제 트래픽의 성능"],
    ["복구", "DB 33.1 / 27.7 / 27.0초, 201 응답 143건 유실 0", "사람이 알아채고 대응하는 시간"],
    ["추적", "201 주문 1,000건이 Kafka 를 건너 한 trace", "모든 span 이 빠짐없이 있는지"],
    ["경보", "고친 6개 중 5개 자동 발화 시험, 1개는 손으로", "실제 장애에서 울리는지"]], rh=.64, pt=15)
text(.6, 6.6, 12.1, .32, "복구 시간은 자동 복구 시간이다. 경보가 외부로 가지 않으므로 탐지 시간은 잰 적이 없다.", 14, "coral", bold=True)

# ───────────────────────── 1 경보
D.section("1 SLO·경보")
D.slide("SLI 를 재는 자리가 사용자와 다르다", "캐시가 답한 요청과 Nginx 가 낸 오류는 SLI 에 없다. 지금 SLO 는 캐시를 통과한 요청의 품질이다.",
        "sre/reports/01-read-spike-edge-cache/ (after-5000-a, 2026-12-23), observability/rules/slo.yaml, docs/guide/expert/observability.md §3·§4",
        "802,346건 중 카탈로그까지 온 것은 약 1,785건이다. stub_status 지표에는 상태 코드가 없어 Nginx 의 오류는 로그로만 센다.")
a = box(.6, 2.35, 2.2, 1.3, "k6 5,000 RPS\n802,346건", "ink", "white", 16, True)
b = box(4.1, 2.35, 3.0, 1.3, "Nginx\n1초 캐시 · 429 · 502", "sand", "ink", 16, True)
c = box(8.6, 2.35, 4.1, 1.3, "게이트웨이 → 카탈로그\n약 1,785건", "mint", "ink", 16, True)
link(a, 3, b, 1); link(b, 3, c, 1)
text(4.1, 1.95, 3.0, .32, "로그에만 남는다", 14, "coral", "c", True)
text(8.6, 1.95, 4.1, .32, "SLI 는 여기서 잰다", 14, "teal", "c", True)
code(.6, 3.9, 12.1, 1.4, "observability/rules/slo.yaml · 느린 조회 비율",
     '1 - (sum by (cluster) (rate(http_server_requests_seconds_bucket{service="catalog-search-service",\n        uri=~"/api/catalog/.*", le="0.050331646"}[5m]))\n   / sum by (cluster) (rate(http_server_requests_seconds_bucket{… le="+Inf"}[5m])))', 14)
two("읽는 법", "50ms 에 가장 가까운 버킷이 50.33ms 라 그 값을 쓴다. 캐시가 켜지면 분모가 초당 몇 건이라 느린 요청 몇 개로 비율이 흔들린다.",
    "먼저 고칠 것", "Nginx 로그의 status 와 cache 로 사용자 기준 SLI 를 만든다. 아직 그 규칙은 없다.")

D.slide("소모율 경보: 긴 창과 짧은 창이 함께 넘어야 운다", "긴 창은 잠깐 튄 값을 거르고, 짧은 창은 이미 끝난 사고의 경보를 빨리 끈다.",
        "observability/rules/slo.yaml, observability/platform/kps-values.yaml, DEVELOPMENT_PLAN.md §2",
        "가용성 99.9% 는 계획서에 없는 가정치다. 규칙의 라벨에도 미검증이라고 적혀 있다.")
table(1.9, [2.3, 1.15, 1.85, 1.6], [
    ["SLO", "배수", "창", "실제 임계"],
    ["가용성 99.9%", "14.4", "1h 와 5m", "1.44%"],
    ["가용성 99.9%", "6", "6h 와 30m", "0.6%"],
    ["조회 50ms 95%", "6", "1h 와 5m", "30%"],
    ["조회 50ms 95%", "3", "6h 와 30m", "15%"]], rh=.6, pt=14)
code(7.9, 1.9, 4.8, 3.0, "SLOAvailabilityBurnRateFast",
     "expr: |-\n  (sli:error_ratio:rate1h\n     > (14.4 * (1 - 0.999)))\n  and\n  (sli:error_ratio:rate5m\n     > (14.4 * (1 - 0.999)))\nfor: 2m\nlabels:\n  severity: critical", 14)
two("읽는 법", "임계는 배수 × (1 − 목표)다. 14.4 × 0.1% = 1.44%. 위 줄이 critical, 아래 줄이 warning 이다.",
    "한계 두 가지", "99.9% 는 가정치다. 지표 보관이 3일이고 가장 긴 창이 6시간이라 월간 오류 예산은 계산할 수 없다.")

D.slide("울릴 수 없던 경보 4개", "식은 문법에 맞고 health=ok 였다. 그래도 어떤 상황에서도 참이 될 수 없었다.",
        "docs/troubleshooting/README.md TS-145, observability/rules/incident-gap-alerts.yaml",
        "2026-12-23 에 고쳐 그날 밤 클러스터에 적용했다. 실제 장애로 울려 보지는 않았다.")
code(.6, 1.9, 5.9, 1.55, "옛 식 · RedisNoMaster 와 CNPGNoPrimary 의 꼴", "count by (cluster) (… 주 서버 …) == 0\n\n대상이 없으면 count() 는 0 이 아니라 빈 결과다.", 14)
code(6.8, 1.9, 5.9, 1.55, "지금 식 · RedisNoMaster", 'count by (cluster) (redis_up)\nunless on (cluster)\ncount by (cluster) (redis_instance_info{role="master"})', 14)
arrow(6.52, 2.85, 6.78, 2.85, "teal")
table(3.65, [3.9, 4.9, 3.3], [
    ["규칙", "왜 참이 될 수 없었나", "지금"],
    ["CNPGNoPrimary · RedisNoMaster", "count() 가 빈 결과라 == 0 이 성립하지 않는다", "unless 로 없음을 찾는다"],
    ["PrometheusCollectionGap", "5분보다 오래된 샘플은 조회되지 않는다", "10분에 샘플 14개 미만"],
    ["ClusterClockAhead", "순간 조회는 미래 샘플을 고르지 않는다", "5분 뒤 시점으로 조회"]], rh=.48, pt=14)
box(.6, 5.85, 12.1, .9, "울리지만 놓치던 것도 2개 고쳤다. RemoteClusterMetricsGap 은 끊긴 지 35분쯤 지나면 스스로 꺼졌고,\nCircuitBreakerOpen 은 10초마다 여닫히는 차단기를 놓쳤다.", "sand", "ink", 14, align="l", pad=.2)

D.slide("고친 규칙에 울려야 할 입력과 조용할 입력을 넣는다", "문법 검사는 식이 계산되는지만 본다. 처음 고친 식도 반대 입력에서 다시 틀렸다.",
        "observability/rules/tests/alerts_test.yaml, observability/rules/check.sh, docs/troubleshooting/README.md TS-145",
        "다른 검토자가 4분 공백, 재기동, Redis 와 PostgreSQL 전멸, 노드 제거 입력을 넣어 처음 고친 식의 틈을 찾았다.")
code(.6, 1.9, 6.6, 3.35, "alerts_test.yaml · Redis 가 모두 죽었을 때 (발췌)",
     "- name: PostgreSQL 파드가 모두 사라지고 Redis 가 모두 죽었다\n  interval: 30s\n  input_series:\n    - {series: 'redis_up{cluster=\"prod\",instance=\"redis-0\"}',\n       values: '1x10 0x30'}\n    …\n  promql_expr_test:\n    - {expr: 'count(ALERTS{alertname=\"RedisNoMaster\",\n         alertstate=\"firing\", …})',\n       eval_time: 10m, exp_samples: [{labels: '{}', value: 1}]}", 14)
table(1.98, [3.0, 2.2], [
    ["넣어 본 상태", "기대"],
    ["정상 상태 20분", "조용"],
    ["주 서버가 없다", "울림"],
    ["모두 죽었다", "울림"],
    ["30초 만에 끝난 전환", "조용"],
    ["주 서버가 둘", "울림"],
    ["지표가 끊긴 지 60분", "계속 울림"]], rh=.467, pt=14, x=7.5)
two("배운 것", "울려야 할 입력 하나로는 부족하다. 전멸, 재기동, 노드 제거 같은 반대쪽 입력까지 있어야 식의 빈틈이 드러난다.",
    "남은 빈틈", "고친 6개 중 ClusterClockAhead 의 발화는 로컬 Prometheus 에서 손으로 봤다. 고치지 않은 알림은 문법만 봤다. check.sh 는 아직 CI 에 없다.")

D.slide("경보는 화면까지만 간다", "받는 곳이 null 이다. 그래서 규칙이 늘어도 누군가 화면을 열 때까지 아무도 모른다.",
        "observability/platform/kps-values.yaml, docs/guide/expert/observability.md §5, TS-052·138·139·141",
        "외부로 보내지 않는 것은 실습 환경의 사용자 방침이다. 바꾸려면 받을 곳을 먼저 정해야 한다.")
fs = flow(1.9, .8, [("규칙 평가 30초", "pale", "ink"), ("AlertManager", "pale", "ink"), ("수신자 null", "rose", "coral"), ("사람", "white", "gray")], w=12.1, gap=.6, pt=16)
D.box(fs[3].x, fs[3].y, fs[3].w, fs[3].h, "", None, line="gray", dash=True)
table(2.95, [3.6, 4.4, 4.1], [
    ["사고", "어떻게 알았나", "뒤에 넣은 규칙"],
    ["노트북 잠자기 (TS-052)", "복제 지연 경보만 약 13분 중 1.5분 울림", "노드 · 시계 · 복제 · Vault · Redis"],
    ["지표 수집기 OOM 64회 (TS-138)", "검증자가 파드 상태를 보다 발견", "없음. 한도만 768Mi 로"],
    ["Redis 메모리 포화 (TS-139)", "메모리 경보가 없었다", "RedisMemoryNearLimit 80%"],
    ["백업 중단 약 4시간 반 (TS-141)", "다른 일을 하다 발견", "WalArchiveStuck 외 1개"]], rh=.49, pt=14)
two("그래서 이 숫자는", "복구 시간 27~33초는 자동 복구다. 사람이 개입하는 사고의 복구 시간으로 읽으면 안 된다.",
    "당직을 세운다면", "Watchdog 을 platform 밖에서 받는 것부터 한다. 지금은 관측 전체가 죽어도 신호가 없다. 끊긴 결제 경보도 아직 없다.")

# ───────────────────────── 2 신호
D.section("2 신호 연결")
D.slide("주문 한 건을 다섯 신호로 찾으면 어디서 끊기나", "trace_id 로 찾을 수 있는 것은 Tempo, Loki, 지표 예시(exemplar)다. 나머지는 돌아가야 한다.",
        "observability/README.md §2.2 (주문 d522c67a…, 2026-12-04), docs/guide/expert/observability.md §8",
        "실선은 trace_id 로 찾고, 점선은 다른 키로 찾는다. 노란 실선은 결과가 일부이거나 늦게 나온 것이다. exemplar 는 조회 시점에 따라 0건이었다가 나중에 42건이 맞았다.")
o = box(.6, 3.0, 2.3, 1.2, "trace_id\n주문 1건", "ink", "white", 18, True)
rows = [("Tempo", "한 trace 에 49 span, 서비스 5개", "mint", "teal", False), ("Loki", "3줄뿐. 앱은 정상 요청에 로그를 거의 안 남긴다", "sand", "gold", False),
        ("Prometheus", "30초 뒤 0건, 나중에 42건. 늦게 붙는다", "sand", "gold", False), ("Scouter", "trace_id 를 저장하지 않아 헤더 문자열로 찾는다", "rose", "coral", True),
        ("Hubble", "시각과 워크로드로만 맞춘다. 1분 안에 덮인다", "rose", "coral", True)]
for i, (n, t, f, c, dash) in enumerate(rows):
    y = 1.9 + i * .69
    b = box(4.6, y, 2.0, .57, n, f, "ink", 16, True)
    link(o, 3, b, 1, c, dash=dash)
    text(6.9, y + .13, 5.8, .32, t, 15)
for i, (c, dash, t) in enumerate((("teal", False, "바로 찾는다"), ("gold", False, "일부만, 또는 늦게"), ("coral", True, "다른 키로 찾는다"))):
    arrow(.6, 4.6 + i * .29, 1.1, 4.6 + i * .29, c, dash=dash)
    text(1.25, 4.46 + i * .29, 2.3, .28, t, 14)
two("사고 때 순서", "관측이 살아 있나 → Nginx 로그의 5xx → 어느 서비스인가 → 막힌 자원 → 요청 하나를 Tempo 에서 Loki 로.",
    "하루가 지나면", "추적은 24시간, 로그는 72시간, 지표는 3일 보관한다. 어제 사고는 추적 없이 봐야 한다.")

D.slide("‘연결됐다’를 어떻게 판정했나", "Kafka 를 건너면 trace 가 끊기던 것을 고쳤다. 판정은 셋으로 나누고 기준을 스크립트에 적었다.",
        "observability/scripts/check-kafka-trace-boundary.sh, sre/reports/02-after-0.2.4/run1-500vu-1000/, PROGRESS.md §3-8-2, TS-065·111",
        "NO_PUBLISH 는 나중에 추가한 판정이다. outbox INSERT 가 있는데 Kafka span 이 없으면 여전히 BROKEN 이다.")
flow(1.9, 1.0, [("게이트웨이", "pale", "ink"), ("주문 · 재고", "pale", "ink"), ("Outbox 행에\ntraceparent 저장", "sand", "ink"), ("릴레이가\n되살려 발행", "sand", "ink"), ("정산 · 알림", "mint", "ink")], gap=.4, pt=15)
table(3.15, [2.2, 6.2, 3.7], [
    ["판정", "조건", "종료 코드"],
    ["CONNECTED", "게이트웨이 · 주문 · Kafka · 소비자 span 이 한 trace 에 있다", "0"],
    ["NO_PUBLISH", "발행 대상이 아니다. 거절이나 멱등 재응답", "0"],
    ["BROKEN", "발행했어야 하는데 Kafka 이후가 없다", "1"]], rh=.5, pt=15)
two("결과", "201 주문 1,000건 모두 연결(0.2.4, 1회). 첫 조회는 270건뿐이었고 없던 730건은 다시 조회하자 모두 나왔다. 0.2.7 에서는 60건 중 연결 54, 대상 아님 6.",
    "이 숫자가 뜻하지 않는 것", "span 이 하나도 빠지지 않았다는 뜻은 아니다. 첫 조회에 730건이 없던 이유도 확인하지 않았다.")

D.slide("무엇을 버리고 무엇을 남기나", "수집기가 trace 를 10초 모았다가, 요청이나 이벤트나 오류가 있는 것만 남긴다.",
        "observability/platform/otel-collector-values.yaml, docs/guide/expert/observability.md §3, TS-045",
        "샘플링 전에는 최근 20분 span 79,040개의 약 60% 가 Outbox 폴링이었다. 조치 뒤의 span 양은 재지 못했다.")
code(.6, 1.9, 5.7, 3.4, "otel-collector-values.yaml (발췌)",
     "memory_limiter: {… limit_mib: 420, …}\ntail_sampling:\n  decision_wait: 10s\n  num_traces: 20000\n  policies:\n    - name: keep-http-server\n      … span: 'kind == SPAN_KIND_SERVER'\n    - name: keep-messaging\n      … span: 'attributes[\"messaging.system\"] != nil'\n    - name: keep-errors\n      … status_codes: [ERROR]", 14)
text(6.8, 1.9, 5.9, .3, "앱이 만든 trace", 14, "teal", bold=True)
for i, (t, r, f, c) in enumerate([("주문 · 조회 요청", "남긴다", "mint", "teal"), ("Kafka 발행 · 소비", "남긴다", "mint", "teal"), ("오류", "남긴다", "mint", "teal"),
                                  ("빈 Outbox 폴링 · Redis PING", "버린다", "rose", "coral"), ("헬스 체크 (/actuator)", "버린다", "rose", "coral")]):
    y = 2.25 + i * .625
    a = box(6.8, y, 3.7, .53, t, "pale", "ink", 15, True)
    b = box(11.1, y, 1.6, .53, r, f, c, 15, True)
    link(a, 3, b, 1, c)
two("계산상 한계", "20,000 ÷ 10초 = 초당 새 trace 약 2,000개. 캐시를 끄고 3,500 RPS 를 받으면 넘는다. 그 전에 메모리 제한 420MiB 가 먼저 걸릴 수도 있다(미확인).",
    "모르는 것", "그때 얼마나 버려졌는지 재지 않았다. 수집기의 자체 지표를 긁는 설정이 꺼져 있어 유실을 알 방법이 없다.")

D.slide("dev 에서 에이전트를 끄자 카탈로그 CPU 가 40% 줄었다", "하나씩 꺼 보니 비용은 전송이 아니라 계측이었다. 대부분 Scouter 였다.",
        "sre/reports/ts129-dev-ab-20261206/README.md (dev, 앱 0.2.7, 504 RPS, 파드 1개, 기준선 3회 · 변형 각 1회)",
        "채택 기준은 15% 이상 줄고 잡음 폭을 넘는 것이다. 기준선 V0a·V0b 평균이 카탈로그 0.370, 게이트웨이 1.051 ms 다.")
bars(.6, 1.75, 6.9, 3.6, "카탈로그 요청당 CPU (ms)", ["기준선", "추적\n5% 표본", "히스토그램\n끔", "Scouter\n만 뺌", "둘 다\n끔"], [.370, .357, .363, .252, .220], ["gray", "gray", "gray", "teal", "teal"], "0.000", .42)
table(1.9, [2.35, 1.3, 1.3], [
    ["변형", "카탈로그", "게이트웨이"],
    ["둘 다 끔", "−40.5%", "−25.7%"],
    ["Scouter 만 뺌", "−31.9%", "−9.4%"],
    ["추적 5% 표본", "−3.5%", "+4.5%"],
    ["히스토그램 끔", "−1.9%", "−1.2%"]], rh=.55, pt=14, x=7.75, colors={(1, 1): "teal", (1, 2): "teal", (2, 1): "teal", (2, 2): "coral"})
text(7.75, 4.78, 4.95, .55, "채택 기준: 15% 이상 줄고\n기준선끼리의 차이를 넘을 것", 14, "gray", bold=True)
two("결정", "prod 의 카탈로그와 게이트웨이에서 Scouter 를 뺐다. 표본 비율 낮추기는 효과가 없어 기각하고 100% 로 둔다.",
    "근거가 약한 곳", "파드 1개, 변형마다 1회다. 비중만 말해 주며 prod 의 절대값은 설명하지 못한다. 게이트웨이는 9.4% 로 기준에 못 미치는데도 뺐다.")

D.slide("관측 도구도 메모리로 죽는다", "한 번 잰 값으로 ‘안정’이라 적었다가 틀렸다. 재시작 0 은 지켜본 시간과 함께 적어야 한다.",
        "TS-045·138, docs/evidence/gate5-20261223/alloy-metrics-after.txt, observability/platform/{tempo,kps}-values.yaml, workload/alloy-*.alloy",
        "Tempo 는 설치 직후 421Mi 였지만 WAL 을 블록으로 완성할 때 약 1.2GiB 까지 올랐다. Alloy 의 메모리 증가 원인은 조사하지 않았다.")
for x, n, a, b, why in ((.6, "Tempo (추적 저장)", "한도 1Gi\nOOM 반복", "한도 2Gi\nGOMEMLIMIT 1600MiB", "WAL 을 블록으로 완성할 때 약 1.2GiB"),
                            (6.8, "Alloy (지표 수집)", "한도 384Mi\nOOM 64회", "한도 768Mi\n71분 동안 재시작 0", "늘린 직후 397Mi, 71분째 369Mi. 원인은 모른다")):
    text(x, 1.9, 5.9, .35, n, 16, "ink", bold=True)
    p, q = box(x, 2.4, 2.65, .85, a, "rose", "coral", 15, True), box(x + 3.25, 2.4, 2.65, .85, b, "mint", "ink", 15, True)
    link(p, 3, q, 1)
    text(x, 3.33, 5.9, .32, why, 14, "gray")
table(3.8, [2.3, 2.3, 7.5], [
    ["저장소", "보관", "카디널리티를 막은 방법"],
    ["Prometheus", "3일 또는 6GB", "Kafka 클라이언트 지표는 필요한 이름만 남긴다"],
    ["Loki · Tempo", "72시간 · 24시간", "trace_id 는 라벨이 아니라 메타데이터. span 지표는 30,000개까지"]], rh=.5, pt=14)
two("남은 증가 요인", "pod 라벨 × 히스토그램 버킷. HPA 가 파드를 늘리면 시계열도 함께 는다.",
    "모르는 것", "활성 시계열 수를 기록하지 않았다. 관측 도구는 모두 1개씩이라 하나가 죽으면 그 신호가 비어 버린다.")

# ───────────────────────── 3 측정
D.section("3 측정 방법")
D.slide("부하 생성기: 모델을 시험마다 골랐다", "쓰기는 닫힌 모델, 읽기와 확장은 열린 모델이다. 그래서 두 지연값은 뜻이 다르다.",
        "sre/k6/01-read-spike.js, sre/k6/02-flash-sale-contention.js, sre/scripts/loadgen.sh, mem-guard.sh, docs/guide/expert/performance.md §3",
        "한 곳에서 보내면 Nginx 의 IP 당 100 r/s 제한에 막힌다. 제한을 풀지 않고 파드를 늘려 소스 IP 를 나눴다.")
for x, t, b, f, c in ((.6, "쓰기 (02) · 닫힌 모델", "800 VU 가 응답을 받아야 다음 주문을 낸다.\n서버가 느려지면 부하도 준다.\n그래서 지연은 처리량의 결과다.", "mint", "teal"),
                      (6.8, "읽기 (01) · 확장 (03) · 열린 모델", "정한 도착률로 보낸다.\nVU 상한에 닿으면 요청을 버린다.\n버린 요청은 지연 통계에 없다.", "sand", "ink")):
    box(x, 1.85, 5.9, 1.5, "", f)
    text(x + .2, 1.95, 5.5, .35, t, 16, c, bold=True)
    text(x + .2, 2.37, 5.5, .9, b, 14)
text(.6, 3.5, 12.1, .32, "생성기의 네 가지 장치", 16, "ink", bold=True)
for i, (t, f, c) in enumerate([("파드 20~63개\n소스 IP 를 나눔", "pale", "ink"), ("파드당 80 RPS 넘으면\n실행 거부", "pale", "ink"), ("같은 시각에 시작\nSTART_AT", "pale", "ink"), ("메모리 85% 면\n부하를 지움", "rose", "coral")]):
    box(.6 + i * 3.1, 3.9, 2.8, .85, t, f, c, 15, True)
text(.6, 4.95, 12.1, .32, "01 의 시간표: 예열 30초(100 RPS) → 상승 60초 → 최고 부하 120초 → 하강 15초", 15, "gray", "c", True)
two("닫힌 모델의 셈", "500 TPS 가 나오려면 800 ÷ 500 = 평균 지연 1.6초 이하여야 한다. 가장 높은 묶음의 235.3 TPS 실행도 평균 2.7초라 이 기준을 넘는다.",
    "재지 않은 것", "생성기는 클러스터 안에서 바로 들어간다. NodePort, TLS, 바깥 네트워크의 비용은 숫자에 없다.")

D.slide("버린 실행들: 결과보다 유효성을 먼저 본다", "서버 문제처럼 보였지만 시험이 잘못된 것이었다. 버린 실행도 폴더째 남겼다.",
        "TS-127·130·143·148, sre/reports/README.md §7.2·7.3, 02-write-refund-fix/, sre/reports/01-read-spike-edge-cache/, 03-hpa-node-memory/",
        "TS-130 은 plan 출력의 공통 줄이 비어 있는데 확인하지 않은 실수다. 그 뒤로 기준 실행의 옵션과 대조한다. 자동 중단된 회차는 정합성 점검 3개가 FAIL 이었다. 2개는 자동 환불이 앞선 실험의 주문 5건을 정리한 탓, 1개는 밀린 메시지 1,247건이다.")
table(1.85, [2.7, 5.2, 4.2], [
    ["무엇이 틀렸나", "일어난 일", "지금의 점검"],
    ["옵션을 빠뜨림", "VU 상한 150 → 3,000. 노드 OOM 9건 (TS-130)", "기준 실행의 --set 과 대조"],
    ["생성기 메모리", "44개 × 448Mi 로 노드 OOM 13건 (TS-127)", "쿼터가 아니라 노드 여유로 계산"],
    ["멈춤 기준 없음", "워커 메모리 90%. DB · Kafka 재시작 (TS-143)", "85% 에서 자동 중단"],
    ["시작이 어긋남", "44개 중 6개가 약 229초 늦음", "start_skew_s 가 0~1 인지 확인"],
    ["주입이 늦음", "부하가 끝난 뒤 장애를 넣음 (E4 · E5)", "주문이 50건 넘으면 주입"],
    ["못 보낸 요청", "12-05 의 3,500 RPS 에서 216,540건 버림", "실제 도착률로 다시 읽는다"]], rh=.5, pt=14)
two("자동 중단은 작동했지만 깨끗하지 않았다", "prod-w3 가 85% 에 닿자 생성기를 지웠다. DB 와 Kafka 는 버텼지만 감사 서비스가 OOM 으로 죽어 1,247건이 밀렸다가 처리됐다(TS-148).",
    "아직 사람이 보는 것", "시작 차이는 기록만 하고 자동으로 실패시키지 않는다. 옵션 대조도 손으로 한다.")

D.slide("503 이 0% 로 보인 함정: 6개가 늦게 왔다", "같은 3,500 RPS 설정인데 한 번은 503 이 13.78%, 한 번은 0% 였다. 두 번째는 실제 부하가 작았다.",
        "sre/reports/01-read-spike-edge-cache/ (nocache-3500-a · b, aggregate.json), sre/scripts/loadgen-aggregate.py",
        "aggregate.json 의 전체 평균 RPS 는 2,470 과 2,499 로 거의 같아서 평균만 보면 어긋남이 보이지 않는다.")
for y, n, late in ((2.0, "a", False), (3.55, "b", True)):
    text(.6, y + .02, 2.0, .35, f"nocache-3500-{n}", 15, "ink", bold=True)
    text(.6, y + .4, 2.0, .6, "시작 차이 0초" if not late else "시작 차이 229초", 14, "coral" if late else "teal", bold=True)
    k = 5.4 / 450
    box(2.8, y, 225 * k, .5, "생성기 44개" if not late else "생성기 38개", "teal", "white", 14, True, shape="rect")
    if late:
        box(2.8 + 229 * k, y + .56, 225 * k, .5, "생성기 6개", "gold", "ink", 14, True, shape="rect")
text(2.8, 4.72, 5.6, .32, "0초부터 약 450초까지. 길이는 시간에 비례한다", 12, "gray")
table(2.0, [1.6, 1.15, 1.15], [["", "a", "b"], ["503", "13.78%", "0%"], ["p95", "1,942ms", "290ms"], ["평균 RPS", "2,470", "2,499"], ["본 부하", "3,500", "약 3,020"]], rh=.55, pt=14, x=8.8,
      colors={(1, 1): "coral", (4, 2): "coral"})
two("어떻게 걸렀나", "전체 평균은 a 와 b 가 거의 같다. start_skew_s 를 보고서야 드러났다. b 는 3,500 RPS 결과로 쓰지 않는다.",
    "p95 를 읽을 때", "집계의 p95 는 파드별 p95 의 중앙값이다. 전체 요청을 합친 분포가 아니다. 예열과 상승 구간도 섞여 있다.")

D.slide("같은 설정도 46% 벌어진다", "그래서 두세 번 잰 값의 차이로 개선을 말하지 않는다. 이 맥의 잡음은 수십 TPS 다.",
        "sre/reports/02-write-0.2.13/tps.txt, sre/reports/02-write-host-cpu/, sre/reports/02-write-refund-fix/README.md, performance.md §4·§7",
        "TPS 는 PAID 주문 수를 첫 주문과 마지막 주문의 시각 차로 나눈 값이다. 입장 구간 약 16초가 포함된다.")
bars(.6, 1.75, 7.6, 3.65, "같은 묶음 안의 쓰기 TPS", ["파드 고정\n1회", "파드 고정\n2회", "파드 고정\n3회", "Scouter 끔\nb", "Scouter 끔\nc", "현재\n1회", "현재\n2회"],
     [174.3, 218.8, 235.3, 191.4, 278.6, 178.1, 200.4], ["gray", "gray", "gray", "gold", "gold", "teal", "teal"], "0.0", 320)
for i, (h, t) in enumerate((("순서 효과", "파드를 고정해도 174 → 235 로 올랐다. 뒤에 잰 것이 유리하다."), ("범위가 겹침", "Scouter 를 끈 191.4 / 278.6 은 켠 값과 겹쳐 효과를 말할 수 없다."), ("같은 밤의 비교", "환불 수정 앞뒤의 TPS 는 구분되지 않는다. 5xx 는 0.09~0.70% 에서 1.45~2.05% 로 늘었고 원인을 모른다. 낮의 옛 버전은 0.37~1.91% 였다."))):
    y = 1.85 + i * 1.06
    box(8.5, y, 4.2, 1.42 if i == 2 else .98, "", "pale")
    text(8.65, y + .05, 3.9, .3, h, 14, "teal", bold=True)
    text(8.65, y + .36, 3.9, 1.03 if i == 2 else .6, t, 14)
two("읽기 시험에 쓴 기준", "기준선을 두 번 이상 재서 잡음을 구하고, 그보다 크면서 15% 이상 줄 때만 채택한다.",
    "쓰기에는 못 지켰다", "138.9 는 예열 없이 1회, 192.7 / 238.8 은 예열 뒤 2회이고 여러 설정을 함께 바꿨다. 각각의 몫은 모른다.")

# ───────────────────────── 4 병목
D.section("4 병목 추적")
D.slide("병목은 다섯 곳을 거쳐 좁혀졌다", "한 곳을 풀면 다음 곳이 나왔다. 그중 하나는 틀린 판단이라 나중에 고쳐 적었다.",
        "docs/guide/expert/performance.md §4, TS-100·121·125·135·140, docs/evidence/gate5-20261223/pgbench-prod.txt",
        "PG 커밋 가설은 pgbench 로 정정했다. 다만 pgbench 는 앱 부하가 없을 때 한 줄 INSERT 로 잰 값이라 완전히 끝난 문제는 아니다.")
bs = flow(1.95, 1.45, [("재고 한 행\n모두 같은 행을\n고친다", "mint", "ink"), ("주문 연결 풀 6\n스레드 39개 중\n29개가 연결 대기", "mint", "ink"), ("DB 커밋?\n대기 이벤트가\n많다", "rose", "coral"), ("차단기\n느린 성공을\n장애로 셈", "mint", "ink"), ("맥 CPU\n유휴 0~2%", "sand", "ink")], gap=.4, pt=15)
for b, t, c in zip(bs, ["버킷 16개로 나눔\n5~8 → 30~48 TPS", "풀 6 → 15\n분산하자 87.2 TPS", "pgbench 3,153 커밋/초\n→ 정정", "주문만 10초 기준\n192.7 / 238.8 TPS", "고치지 않음\n추정으로 남김"], ["teal", "teal", "coral", "teal", "ink"]):
    text(b.x - .1, 3.52, b.w + .2, .6, t, 14, c, "c", True)
box(.6, 4.35, 12.1, .85, "‘대기가 보인다’와 ‘그것이 한계다’는 다르다. 의심되는 부품은 따로 떼어 최대치를 재 본다.", "ink", "white", 18, True)
two("차단기를 찾은 단서", "네 실행의 누적 거절이 28,469건인데 차단기가 센 실패 호출은 0건이었다. 실패가 아니라 ‘느린 호출’로 열린 것이다.",
    "DB 가 완전히 무죄는 아니다", "앱 부하 중 커밋당 대기는 약 150ms 로 pgbench 의 38ms 보다 길다. CPU 탓인지 커밋 탓인지 이 자료로는 못 가른다.")

D.slide("맥 CPU 라는 증거와 반론", "VM 안에서는 여유가 있어 보인다. 맥에서 직접 재야 부족이 보인다.",
        "docs/guide/expert/performance.md §4.5, sre/reports/02-write-host-cpu/, TS-140",
        "vCPU 6개면 1초마다 CPU 시간 6초가 기록돼야 한다. 채워진 비율은 /proc/stat 으로 다시 계산한 값이다.")
text(.6, 1.85, 6.6, .32, "VM 이 실제로 받은 CPU 시간의 비율 (쓰기 부하 중)", 14, "ink", bold=True)
for i, (n, lo, hi, c) in enumerate((("prod-w1", 78, 87, "coral"), ("prod-w2", 87, 94, "coral"), ("prod-w3", 80, 90, "coral"), ("platform-w1", 99, 100, "teal"))):
    y, k = 2.3 + i * .68, 4.0 / 100
    text(.6, y + .1, 1.4, .32, n, 14, "ink", bold=True)
    box(2.0, y, 100 * k, .5, "", "pale", shape="rect")
    box(2.0, y, lo * k, .5, f"{lo}~{hi}%", c, "white", 14, True, shape="rect")
    box(2.0 + lo * k, y, (hi - lo) * k, .5, "", "gold", shape="rect")
text(6.1, 2.4, 1.2, .3, "바쁜 VM", 14, "coral", bold=True)
text(6.1, 4.44, 1.2, .3, "한가한 VM", 14, "teal", bold=True)
text(.6, 5.03, 6.6, .3, "노란 부분은 표본마다 달라진 범위. 부하 전에는 모두 97~101%", 12, "gray")
for y, h, t, f, c in ((1.85, "맞다는 쪽", "맥의 유휴 CPU 가 쓰기 11회 중앙값 0~2%.\n바쁜 VM 에서만, 맥이 찼을 때만 시간이 빈다.\nVM 의 steal 은 0% 라 kubectl top 에는 안 보인다.", "mint", "teal"),
                      (3.6, "아니라는 쪽", "CPU 만 바꿔 본 시험이 없다.\n유휴 0~1% 는 126 TPS 때도 235 TPS 때도 같았다.\n연결 풀 사용률(평균 79%)과 커밋 대기도 높았다.", "rose", "coral")):
    box(7.5, y, 5.2, 1.6, "", f)
    text(7.7, y + .1, 4.8, .3, h, 14, c, bold=True)
    text(7.7, y + .46, 4.8, 1.1, t, 14)
two("그래서 이렇게 적는다", "CPU 가 바닥난 것은 사실, 유일한 병목이라는 것은 추정. 주문당 42~63ms 라 500 TPS 에 워커만 21~31코어가 든다(선형 추정).",
    "판정할 시험", "vCPU 를 늘리고 풀과 VU 에 여유가 있는데도 TPS 가 그대로면 이 가설은 틀렸다. 코어가 더 많은 장비가 필요하다.")

# ───────────────────────── 5 장애 실험
D.section("5 장애 실험")
D.slide("장애 실험 7종: 가설과 결과와 횟수", "E4 와 E7 이 돈과 좌석의 결함을 드러냈다. 버전이 제각각이라 모두 현재 배포본의 값은 아니다.",
        "sre/reports/ 의 e1 · e2-canary-delay-0.2.13 · e3-cnpg-kill-0.2.13 · e4 · e5 · e6 · e7, PROGRESS.md §3-8",
        "횟수가 대부분 1~2회다. 화살표는 수정 앞과 뒤다. E1 과 E5 는 현재 배포본에서 다시 재지 않았다.")
table(1.8, [2.3, 2.3, 4.8, 2.7], [
    ["실험", "가설", "결과", "버전 · 횟수"],
    ["E1 주문 파드 종료", "사용자 영향이 작다", "Ready 5.6초 / 부하 중 8.2초. 주문 1건이 고아로", "0.2.0 · 조건마다 1회"],
    ["E2 카나리 지연", "60초 안에 되돌린다", "6.4~9.6초. 부하 중에는 안 쟀다", "카탈로그 0.2.11 · 4회"],
    ["E3 DB 주 서버 종료", "30초 안, 유실 0", "33.1 / 27.7 / 27.0초. 1회 초과, 유실 0", "0.2.13 · 3회"],
    ["E4 Redis 주 서버 정지", "차감이 일부 사라진다", "초과판매 214석 → 0석", "0.1.x 1회 → 0.2.6 2회"],
    ["E5 Kafka 브로커 종료", "쌓였다가 비워진다", "4,800건 유실 0. 최대 550건 쌓이고 71초 뒤 0", "0.2.2 · 유효 1회"],
    ["E6 Redis 고립 60초", "옛 주 서버가 쓴다", "보존식 +59 → 직후 +12, 만료 뒤 0", "0.2.0 → 0.2.6 · 1회씩"],
    ["E7 결제 도중 종료", "환불이 빠진다", "24건 중 14건 미환불 → 11건 중 0건", "0.2.13 → 0.2.15 · 1회씩"]], rh=.5, pt=14)
text(.6, 5.95, 12.1, .32, "E7 은 kubectl delete --force 로는 재현되지 않았다. 컨테이너를 바로 죽이는 container-kill 로 바꿔서 잡았다.", 14, "teal", bold=True)
text(.6, 6.35, 12.1, .32, "모두 컨트롤 플레인이 살아 있는 조건이다. 맥이나 컨트롤 플레인을 죽이는 실험은 하지 않았다.", 14, "coral", bold=True)

D.slide("복구 시간을 최대 8.7초 짧게 셌다", "첫 성공 요청을 ‘보낸’ 때에 시계를 멈췄다. 응답을 받은 때까지 세자 목표를 넘은 회차가 나왔다.",
        "TS-144, sre/scripts/mttr_analyze.py, sre/reports/e3-cnpg-kill-0.2.13/README.md",
        "검토 에이전트가 응답 시간 열이 계산에 쓰이지 않은 것을 찾았다. 원본 9회를 다시 계산했다. 옛 mttr.json 은 그대로 뒀다.")
k = 7.0 / 34
text(.6, 1.85, 7.4, .32, "1회차 · 첫 실패부터의 시간", 14, "ink", bold=True)
box(.6, 2.3, 24.41 * k, .7, "주문 503", "rose", "coral", 15, True, shape="rect")
box(.6 + 24.41 * k, 2.3, 8.65 * k, .7, "응답 대기 8.65초", "gold", "ink", 14, True, shape="rect")
arrow(.6 + 24.41 * k, 3.6, .6 + 24.41 * k, 3.04, "coral")
arrow(.6 + 33.06 * k, 3.6, .6 + 33.06 * k, 3.04, "teal")
text(4.75, 3.65, 1.75, .6, "옛 계산\n24.4초에 멈춤", 14, "coral", "c", True)
text(6.55, 3.65, 1.72, .6, "지금 계산\n33.1초", 14, "teal", "c", True)
text(.6, 4.4, 7.6, .8, "복구 판정: 1초 쉬는 프로브가 5번 이어서 성공.\n장애 중에는 3초 제한에 걸려 실제 간격이 약 4초다.", 14, "gray")
table(1.9, [1.1, 1.35, 1.35], [["회차", "옛 값", "지금"], ["1", "24.4", "33.1"], ["2", "27.3", "27.7"], ["3", "24.3", "27.0"]], rh=.46, pt=14, x=8.9, colors={(1, 2): "coral"})
code(8.9, 3.85, 3.8, 1.5, "mttr_analyze.py 의 계산을 풀어 쓰면", "outage_answered_s =\n  (첫 성공을 보낸 때\n   − 첫 실패를 보낸 때)\n  + 첫 성공의 응답 시간", 14)
two("판정이 바뀌었다", "3회 모두 충족에서 3회 중 1회 초과로 고쳤다. 201 을 받은 주문 143건은 DB 에 모두 있다.",
    "모르는 것", "1회차의 첫 성공 주문이 왜 8.65초 걸렸는지 조사하지 않았다. 부하 없이 쟀다.")

D.slide("정합성은 언제 보느냐에 따라 답이 다르다", "Redis 장애 직후에는 흔히 어긋나 보인다. 맡아 둔 자리가 풀린 뒤에 다시 봐야 진짜 답이 나온다.",
        "sre/reports/README.md §7.2·§8.1·§9.1, TS-101 후속 4, sre/reports/e4-redis-kill-v6/, PROGRESS.md §3-8",
        "보존식 I3: Redis 남은 수 + PAID + 맡아 둔 자리 = 처음 재고. 0.2.4 의 직후 PASS 는 두 오차가 상쇄된 우연이었다. prod 에서는 0.2.5 이후 2회에서 −11 이 재현되지 않았다.")
box(.6, 1.85, 12.1, .65, "보존식 I3:  Redis 에 남은 수 + 팔린 수 + 맡아 둔 자리 = 처음 재고", "ink", "white", 18, True)
table(2.7, [3.0, 2.5, 3.1, 3.5], [
    ["버전 (E4, 재고 600)", "장애 직후", "맡은 자리가 풀린 뒤", "뜻"],
    ["0.2.2 (2회)", "+347 / +346", "재지 않음", "차감이 사라짐. PG 가 초과판매를 막음"],
    ["0.2.4 1회차", "0 (통과로 보임)", "−11", "덜 팔림. 0.2.5 에서 고침"],
    ["0.2.5 (2회)", "+12 / +7", "0 / 0", "확정 신호를 잃은 자리가 만료됨"],
    ["0.2.6 고립", "+12", "0", "같은 이유"]], rh=.5, pt=14, colors={(2, 1): "coral", (2, 2): "coral", (3, 2): "teal", (4, 2): "teal"})
two("그래서 정한 순서", "직후, 약 5분 반 뒤, 감시 주기 두 번 뒤까지 세 번 잰다. 주입도 시각이 아니라 주문 50건을 기준으로 한다.",
    "−11 의 원인과 남은 의문", "감시 작업이 이미 확정된 예약을 한 번 더 뺐다. 코드와 재현 테스트로 확인해 0.2.5 에서 고쳤다. 그 순간의 정확한 값과 환불된 12건이 어떻게 사라졌는지는 가르지 못했다.")

# ───────────────────────── 6 판정
D.section("6 판정")
D.slide("Gate 5 는 FAIL 이다: 목표와 실측", "정합성과 롤백은 충족했다. 쓰기, 읽기 지연, 확장은 못 미쳤고 DB 복구는 한 번 넘었다.",
        "DEVELOPMENT_PLAN.md §2, PROGRESS.md §2·§3-8, sre/reports/02-write-refund-fix/, 01-read-spike-edge-cache/, 03-hpa-node-memory/",
        "목표를 낮추지 않는 것은 사용자의 결정이다. 쓰기는 낮의 이전 버전에서 207.4 / 206.4 TPS 였다. 주문 0.2.15, 재고 0.2.14, 게이트웨이 0.2.13 은 독립 검증을 아직 받지 않았다.")
table(1.85, [2.5, 3.1, 4.9, 1.6], [
    ["항목", "목표", "실측", "판정"],
    ["쓰기", "500 TPS 이상", "178.1 / 200.4 TPS, 5xx 2.05 / 1.45% (원인 모름)", "미달"],
    ["읽기 (캐시 끔)", "2,000 RPS, p95 50ms", "p95 47~189ms. 3,500 RPS 는 503 13.78%", "미달"],
    ["읽기 (엣지 캐시)", "2,000~5,000 RPS", "5,000 RPS, p95 2.8~4.1ms. 99% 이상 Nginx 가 답", "참고"],
    ["연쇄 확장", "서비스 7개가 함께", "한 시험에서 6개와 5개, 노드 메모리 고갈", "미입증"],
    ["DB 복구", "30초 미만", "33.1 / 27.7 / 27.0초, 유실 0", "1회 초과"],
    ["카나리 롤백", "60초 미만", "6.4~9.6초 (4회, 부하 없음)", "충족"],
    ["정합성", "초과판매 · 장부 차이 0", "0 (쓰기 시험의 판정 회차 모두)", "충족"]], rh=.52, pt=14,
      colors={(1, 3): "coral", (2, 3): "coral", (3, 3): "gray", (4, 3): "coral", (5, 3): "coral", (6, 3): "teal", (7, 3): "teal"})
box(.6, 6.2, 12.1, .6, "엣지 캐시의 5,000 RPS 는 서비스 성능이 아니다. 그래서 충족으로 세지 않는다.", "sand", "ink", 16, True)

D.slide("사고 네 건: 처음 짚은 원인은 모두 틀렸다", "증상만 보고 고치면 한 번 더 돌게 된다. 무엇이 가설을 뒤집었는지를 남겼다.",
        "docs/troubleshooting/README.md TS-129·135·140·045, sre/reports/01-read-spike-ts129/README.md",
        "TS-129 의 prod 개선은 네 가지 변경을 함께 적용한 결과라 각각의 몫은 모른다.")
table(1.85, [2.35, 2.75, 3.9, 3.1], [
    ["증상", "틀린 가설", "뒤집은 증거", "고친 것과 결과"],
    ["조회 503 이 그대로\n(TS-129)", "JSON 변환이 CPU 를 쓴다", "prod 응답은 376바이트. 시험은 15KB 로 쟀다", "Scouter 제외 · 최소 4파드\n503 3.56~13.84% → 0~0.02%"],
    ["주문이 10초씩 멈춤\n(TS-135)", "재고 행 잠금, 그다음\n쿼터와 연결 수", "쿼터를 풀어도 109.8 / 120.1.\n차단기 거절만 28,469건", "주문만 10초 기준\n503 27.51% → 약 1%"],
    ["쓰기가 더 안 오름\n(TS-140)", "가벼운 JIT 컴파일이면\n나아진다", "185.7 / 190.3 으로 차이 없음.\n맥 유휴 CPU 0~2%", "되돌림. 병목으로 기록\n하고 고치지 않음"],
    ["Tempo 가 계속 죽음\n(TS-045)", "설치 직후 421Mi 라\n안정적이다", "WAL 을 블록으로 완성할 때\n약 1.2GiB", "한도 2Gi 와 꼬리 샘플링.\n15분 관측에서 재시작 0"]], rh=.7, pt=14)
two("공통점", "네 건 모두 시험 조건이 실제와 달랐거나, 한 시점의 값만 봤거나, 재는 자리가 틀렸다.",
    "막힌 곳을 푼 방법", "TS-129 는 세 관점의 검토자가 서로 반론하게 했다. 결론은 추정뿐이니 하나씩 꺼서 재자는 것이었다.")

D.slide("런북은 실제로 겪은 일만 적었다", "상상한 장애는 넣지 않는다. 대신 아직 비어 있는 곳이 어디인지 함께 적는다.",
        "sre/runbooks/, docs/open-issues.md 6·16·18번, infra/ops/README.md",
        "런북 첫머리의 옛 숫자는 당시 기록이다. 지금 값은 각 런북 맨 위의 안내를 따른다.")
table(1.85, [3.6, 4.2, 4.3], [
    ["런북 (sre/runbooks/)", "언제 여나", "기억할 것"],
    ["cnpg-primary-failover.md", "주문만 503, 조회는 정상", "클라이언트 재시도는 40초 이상으로"],
    ["redis-failover-oversell.md", "Redis 주 서버가 바뀜", "직후 보존식은 어긋나 보인다"],
    ["gateway-bulkhead-503.md", "버스트에서 503", "한도는 25 → 지금 200"],
    ["interrupted-orders.md", "결제가 열린 채 남음", "15분 뒤 자동 환불. 20분 넘으면 본다"],
    ["2026-12-04-host-sleep.md", "맥이 잠들었다 깨어남", "resume.yml 로 켜고 시계를 맞춘다"]], rh=.52, pt=14)
two("비어 있는 곳", "판매를 멈추는 스위치가 없다. 끊긴 결제를 알리는 경보가 없다. 백업이 아예 실행되지 않은 것을 잡는 규칙도 없다.",
    "경보를 받는다면 먼저", "DLQ 경보는 메시지가 하나라도 있으면 계속 울린다. 외부로 보내기 전에 이 규칙부터 고쳐야 한다.", y=5.3)

D.slide("다음에 잰다면 이 순서로", "지금 자료로 답할 수 없는 질문을 싼 것부터 적었다. 부하를 더 올리는 시험은 이 맥에서 하지 않는다.",
        "docs/guide/expert/performance.md §9, docs/guide/expert/observability.md §8, docs/open-issues.md",
        "중단 기준은 워커 메모리 85% 다. 이미 통과한 크기를 넘기지 않는다.")
for i, (h, b, f) in enumerate((("1  규칙을 CI 에", "check.sh 를 CI 에 넣는다.\n발화 시험이 없는 알림부터\n입력을 채운다.", "mint"), ("2  밖에서 받기", "Watchdog 을 platform 밖에서\n받는다. 관측이 통째로\n죽은 것을 안다.", "mint"), ("3  사용자 SLI", "Nginx 로그로 오류와 캐시\n비율을 세어 SLO 의 분모를\n바꾼다.", "mint"),
                               ("4  A-B-B-A", "변경은 하나씩, 순서를\n섞어 5회 이상 잰다.\n잡음 폭을 먼저 구한다.", "sand"), ("5  쓰기 시험 고치기", "입장을 미리 끝내고 최고\n부하를 5분 이상 유지한다.\n도착률을 계단으로 올린다.", "rose"), ("6  다른 장비", "생성기를 떼어 내고\nCPU 만 바꿔 본다. 병목이\n따라 움직이는지 본다.", "rose"))):
    x, y = .6 + (i % 3) * 4.1, 1.85 + (i // 3) * 1.78
    box(x, y, 3.9, 1.6, "", f)
    text(x + .2, y + .12, 3.5, .35, h, 16, "ink", bold=True)
    text(x + .2, y + .55, 3.5, .95, b, 14)
two("이 맥에서 되는 것", "1~4번. dev 와 platform VM 을 끄고 다시 재는 시험도 가능하지만 차이가 잡음 안이라 증거가 약하다.",
    "이 맥에서 안 되는 것", "5번과 6번. 부하를 더 오래, 더 크게 주면 메모리 기준을 넘을 수 있다. 생성기와 서버가 16코어를 나눠 쓰는 것도 그대로다.")

D.slide("원본을 직접 보려면", "모든 숫자는 아래 파일에서 나왔다. 의심되면 여기서부터 다시 계산하면 된다.",
        "저장소 구조. sre/reports/raw/ 는 git 에 올라가지 않아 작업한 맥에만 있다",
        "네 묶음 가운데 경보 규칙의 시험은 클러스터 없이 바로 돌려 볼 수 있다. promtool 이 필요하다.")
for i, (h, b) in enumerate((("규칙과 경보", "observability/rules/slo.yaml\nobservability/rules/incident-gap-alerts.yaml\nobservability/rules/tests/alerts_test.yaml"),
                            ("수집과 추적", "observability/workload/alloy-metrics.alloy\nobservability/platform/otel-collector-values.yaml\nobservability/scripts/check-kafka-trace-boundary.sh"),
                            ("부하와 측정", "sre/k6/01-read-spike.js ~ 05-gateway-burst.js\nsre/scripts/loadgen.sh · loadgen-aggregate.py\nsre/scripts/mttr_analyze.py · verify-invariants.sh"),
                            ("결과와 해설", "sre/reports/<실험>/README.md\ndocs/guide/expert/performance.md · observability.md\ndocs/troubleshooting/README.md"))):
    x, y = .6 + (i % 2) * 6.2, 1.85 + (i // 2) * 1.75
    box(x, y, 5.9, 1.55, "", "pale")
    text(x + .2, y + .12, 5.5, .35, h, 16, "teal", bold=True)
    text(x + .2, y + .52, 5.5, .95, b, 14)
box(.6, 5.4, 12.1, 1.35, "", "ink")
text(.85, 5.52, 11.6, .3, "클러스터 없이 지금 해 볼 수 있는 것", 14, "gold", bold=True)
text(.85, 5.88, 11.6, .8, "observability/rules/check.sh\nsre/scripts/loadgen.sh plan …", 14, "white", bold=True)
text(4.6, 5.88, 7.9, .8, "규칙 문법과 발화 시험을 돌린다\n부하 계획만 출력한다. 클러스터를 바꾸지 않는다", 14, "white")

D.save(OUT, sys.argv[1] if len(sys.argv) > 1 else None)
for p in PROBLEMS:
    print("  -", p)
print(f"{OUT.name}: 슬라이드 {D.n}장, 문제 {len(PROBLEMS)}건")
sys.exit(bool(PROBLEMS))
