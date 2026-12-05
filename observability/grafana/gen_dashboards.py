#!/usr/bin/env python3
"""Grafana 대시보드 5종(JSON)을 생성한다. 실행: python3 -I observability/grafana/gen_dashboards.py
패널 쿼리의 메트릭 이름은 실제 노출 이름을 확인한 것만 쓴다 (curl .../actuator/prometheus 및 platform Prometheus label/__name__ values).
결과물: observability/grafana/dashboards/*.json  (kustomization.yaml 의 configMapGenerator 가 ConfigMap 으로 프로비저닝)"""
import json, os

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dashboards")
PROM = {"type": "prometheus", "uid": "prometheus"}
LOKI = {"type": "loki", "uid": "loki"}
RI = "$__rate_interval"


class D:
    def __init__(self, uid, title, tags, desc, extra_vars=()):
        self.uid, self.title, self.tags, self.desc = uid, title, tags, desc
        self.panels, self.y, self.id = [], 0, 1
        self.vars = [
            {"name": "cluster", "type": "query", "datasource": PROM, "query": {"query": 'label_values(up{job="ticketing-actuator"}, cluster)', "refId": "c"},
             "refresh": 2, "current": {"text": "prod", "value": "prod"}, "includeAll": False, "multi": False, "label": "cluster"},
        ] + list(extra_vars)

    def row(self, title):
        self.panels.append({"type": "row", "title": title, "collapsed": False, "id": self._id(), "gridPos": {"h": 1, "w": 24, "x": 0, "y": self.y}, "panels": []})
        self.y += 1

    def _id(self):
        self.id += 1
        return self.id

    def panel(self, kind, title, targets, x, w, h=8, unit=None, desc=None, ds=PROM, stack=False, extra=None, thresholds=None, min_=None, max_=None, exemplar=False):
        tg = []
        for i, t in enumerate(targets):
            expr, legend = t if isinstance(t, tuple) else (t, None)
            d = {"refId": chr(65 + i), "expr": expr, "datasource": ds}
            if legend is not None:
                d["legendFormat"] = legend
            if kind == "table":
                d.update({"format": "table", "instant": True})
            if exemplar:
                d["exemplar"] = True
            tg.append(d)
        defaults = {"custom": {}}
        if unit:
            defaults["unit"] = unit
        if min_ is not None:
            defaults["min"] = min_
        if max_ is not None:
            defaults["max"] = max_
        if thresholds:
            defaults["thresholds"] = {"mode": "absolute", "steps": thresholds}
        if stack and kind == "timeseries":
            defaults["custom"] = {"stacking": {"mode": "normal"}, "fillOpacity": 30}
        p = {"id": self._id(), "type": kind, "title": title, "datasource": ds, "targets": tg, "gridPos": {"h": h, "w": w, "x": x, "y": self.y},
             "fieldConfig": {"defaults": defaults, "overrides": []}, "options": {}}
        if desc:
            p["description"] = desc
        if kind == "timeseries":
            p["options"] = {"legend": {"displayMode": "table", "placement": "bottom", "calcs": ["lastNotNull", "max"]}, "tooltip": {"mode": "multi"}}
        if kind == "logs":
            p["options"] = {"showTime": True, "wrapLogMessage": True, "sortOrder": "Descending", "enableLogDetails": True}
        if extra:
            p.update(extra)
        self.panels.append(p)
        return p

    def line(self):  # 다음 줄로
        self.y += 8

    def save(self):
        j = {"uid": self.uid, "title": self.title, "tags": self.tags, "description": self.desc, "schemaVersion": 39, "version": 1, "editable": True,
             "timezone": "browser", "refresh": "30s", "time": {"from": "now-30m", "to": "now"}, "graphTooltip": 1,
             "templating": {"list": self.vars}, "annotations": {"list": []}, "panels": self.panels, "links": []}
        os.makedirs(OUT, exist_ok=True)
        with open(os.path.join(OUT, self.uid + ".json"), "w") as f:
            json.dump(j, f, indent=1, ensure_ascii=False)


def svc_var(metric):
    return {"name": "service", "type": "query", "datasource": PROM, "query": {"query": f'label_values({metric}{{cluster="$cluster"}}, service)', "refId": "s"},
            "refresh": 2, "includeAll": True, "multi": True, "current": {"text": "All", "value": "$__all"}, "allValue": ".*", "label": "service"}


C = 'cluster="$cluster"'
SV = 'service=~"$service"'
HTTP = f'http_server_requests_seconds_count{{{C},{SV},uri!~"/actuator.*"}}'
HB = f'http_server_requests_seconds_bucket{{{C},{SV},uri!~"/actuator.*"}}'
GREEN_RED = [{"color": "green", "value": None}, {"color": "red", "value": 0.8}]

# ====================================================================== 1. 서비스 RED
d = D("tk-red", "Ticketing / 서비스 RED", ["ticketing", "red"], "서비스별 요청률(Rate)·오류율(Errors)·지연(Duration). 원천: Spring Micrometer http_server_requests_*, edge 는 spring_cloud_gateway_requests_*. 지연 p95 패널의 점(exemplar)을 누르면 Tempo trace 로 이동.", [svc_var("http_server_requests_seconds_count")])
d.row("Rate")
d.panel("timeseries", "요청률 (서비스별, req/s)", [(f'sum by (service) (rate({HTTP}[{RI}]))', "{{service}}"), (f'sum by (service) (rate(spring_cloud_gateway_requests_seconds_count{{{C}}}[{RI}]))', "{{service}} (SCG)")], 0, 12, unit="reqps")
d.panel("timeseries", "상태코드별 요청률 (stack)", [(f'sum by (status) (rate({HTTP}[{RI}]))', "{{status}}")], 12, 12, unit="reqps", stack=True)
d.line(); d.row("Errors")
d.panel("timeseries", "5xx 오류율", [(f'(sum by (service) (rate(http_server_requests_seconds_count{{{C},{SV},uri!~"/actuator.*",status=~"5.."}}[{RI}])) / sum by (service) (rate({HTTP}[{RI}]))) or vector(0)', "{{service}}"),
                                  (f'(sum by (service) (rate(spring_cloud_gateway_requests_seconds_count{{{C},httpStatusCode=~"5.."}}[{RI}])) / sum by (service) (rate(spring_cloud_gateway_requests_seconds_count{{{C}}}[{RI}]))) or vector(0)', "{{service}} (SCG)")], 0, 12, unit="percentunit", min_=0)
d.panel("timeseries", "게이트웨이 route·상태별 요청률", [(f'sum by (routeId, httpStatusCode) (rate(spring_cloud_gateway_requests_seconds_count{{{C}}}[{RI}]))', "{{routeId}} {{httpStatusCode}}")], 12, 12, unit="reqps", desc="orders route 의 503 = 서킷브레이커 OPEN (known-limitations G1)")
d.line(); d.row("Duration")
d.panel("timeseries", "지연 p50 / p95 / p99", [
    (f'histogram_quantile(0.50, sum by (le, service) (rate({HB}[{RI}])))', "p50 {{service}}"),
    (f'histogram_quantile(0.95, sum by (le, service) (rate({HB}[{RI}])))', "p95 {{service}}"),
    (f'histogram_quantile(0.99, sum by (le, service) (rate({HB}[{RI}])))', "p99 {{service}}")], 0, 12, unit="s", min_=0)
d.panel("timeseries", "서버 스팬 p95 (Tempo span-metrics, exemplar → trace)", [
    (f'histogram_quantile(0.95, sum by (le, service) (rate(traces_spanmetrics_latency_bucket{{k8s_cluster_name="$cluster",span_kind="SPAN_KIND_SERVER",service=~"$service"}}[{RI}])))', "{{service}}")], 12, 12, unit="s", exemplar=True,
        desc="Tempo metrics-generator 가 만든 시계열(exemplar 라벨 traceID). 점 클릭 → Tempo.")
d.line()
d.panel("table", "Top URI (최근 5분 요청률)", [f'topk(15, sum by (service, method, uri) (rate({HTTP}[5m])))'], 0, 12, unit="reqps",
        extra={"transformations": [{"id": "organize", "options": {"excludeByName": {"Time": True}}}]})
d.panel("timeseries", "서비스 그래프 호출률 (Tempo)", [(f'sum by (client, server) (rate(traces_service_graph_request_total[{RI}]))', "{{client}} → {{server}}")], 12, 12, unit="reqps")
d.line(); d.row("SLO (목표값, 미검증)")
d.panel("timeseries", "에러율 1h (SLO 99.9% → 0.1% 초과 시 소모)", [('sli:error_ratio:rate1h{%s} or vector(0)' % C, "{{service}}")], 0, 12, unit="percentunit", min_=0)
d.panel("timeseries", "catalog 느린 요청 비율 1h (p95<50ms 목표 → 5% 초과 시 소모)", [('sli:catalog_slow_ratio:rate1h{%s}' % C, "catalog")], 12, 12, unit="percentunit", min_=0)
d.line()
d.panel("logs", "WARN/ERROR 로그 (Loki)", [(f'{{cluster="$cluster", service=~"$service", level=~"ERROR|WARN"}}', "")], 0, 24, h=9, ds=LOKI)
d.save()

# ====================================================================== 2. JVM
d = D("tk-jvm", "Ticketing / JVM · HikariCP", ["ticketing", "jvm"], "힙·GC·스레드·CPU·HikariCP 풀. 원천: Micrometer jvm_*, hikaricp_*. 컨테이너 메모리는 cAdvisor.", [svc_var("jvm_memory_used_bytes")])
S = f'{C},{SV}'
d.row("Heap / Memory")
d.panel("timeseries", "힙 사용량 (pod)", [(f'sum by (pod) (jvm_memory_used_bytes{{{S},area="heap"}})', "{{pod}}")], 0, 8, unit="bytes")
d.panel("timeseries", "힙 사용률 (used/max)", [(f'sum by (pod) (jvm_memory_used_bytes{{{S},area="heap"}}) / sum by (pod) (jvm_memory_max_bytes{{{S},area="heap"}})', "{{pod}}")], 8, 8, unit="percentunit", min_=0, max_=1, desc="알림 JVMHeapAbove80Percent 기준 0.8")
d.panel("timeseries", "Metaspace / non-heap", [(f'sum by (pod) (jvm_memory_used_bytes{{{S},id="Metaspace"}})', "metaspace {{pod}}"), (f'sum by (pod) (jvm_memory_used_bytes{{{S},area="nonheap"}})', "nonheap {{pod}}")], 16, 8, unit="bytes")
d.line()
d.panel("timeseries", "컨테이너 메모리 working set vs limit (cAdvisor)", [(f'max by (pod) (container_memory_working_set_bytes{{{C},namespace="ticketing",container=~"$service"}})', "ws {{pod}}"),
        (f'max by (pod) (kube_pod_container_resource_limits{{{C},namespace="ticketing",resource="memory",container=~"$service"}})', "limit {{pod}}")], 0, 12, unit="bytes", desc="에이전트(OTel+Scouter) 적용 후 OOM 여유 확인용")
d.panel("timeseries", "CPU 사용률 (process / system)", [(f'process_cpu_usage{{{S}}}', "process {{pod}}"), (f'system_cpu_usage{{{S}}}', "system {{pod}}")], 12, 12, unit="percentunit", min_=0)
d.line(); d.row("GC / Threads")
d.panel("timeseries", "GC 일시정지 시간 비율 (s/s)", [(f'sum by (service) (rate(jvm_gc_pause_seconds_sum{{{S}}}[{RI}]))', "{{service}}")], 0, 8, unit="s")
d.panel("timeseries", "GC 횟수 / 할당률", [(f'sum by (service) (rate(jvm_gc_pause_seconds_count{{{S}}}[{RI}]))', "gc/s {{service}}"), (f'sum by (service) (rate(jvm_gc_memory_allocated_bytes_total{{{S}}}[{RI}]))', "alloc B/s {{service}}")], 8, 8)
d.panel("timeseries", "스레드 (live / daemon / peak)", [(f'sum by (service) (jvm_threads_live_threads{{{S}}})', "live {{service}}"), (f'sum by (service) (jvm_threads_daemon_threads{{{S}}})', "daemon {{service}}"), (f'max by (service) (jvm_threads_peak_threads{{{S}}})', "peak {{service}}")], 16, 8)
d.line(); d.row("HikariCP")
d.panel("timeseries", "풀 active / idle / max", [(f'sum by (service, pool) (hikaricp_connections_active{{{S}}})', "active {{service}}/{{pool}}"), (f'sum by (service, pool) (hikaricp_connections_idle{{{S}}})', "idle {{service}}/{{pool}}"), (f'max by (service, pool) (hikaricp_connections_max{{{S}}})', "max {{service}}/{{pool}}")], 0, 8)
d.panel("timeseries", "대기(pending) / 타임아웃", [(f'sum by (service, pool) (hikaricp_connections_pending{{{S}}})', "pending {{service}}/{{pool}}"), (f'sum by (service, pool) (increase(hikaricp_connections_timeout_total{{{S}}}[{RI}]))', "timeout {{service}}/{{pool}}")], 8, 8, desc="pending>0 이 2분 지속되면 HikariPoolPending 알림")
d.panel("timeseries", "커넥션 획득 평균 지연", [(f'sum by (service, pool) (rate(hikaricp_connections_acquire_seconds_sum{{{S}}}[{RI}])) / sum by (service, pool) (rate(hikaricp_connections_acquire_seconds_count{{{S}}}[{RI}]))', "{{service}}/{{pool}}")], 16, 8, unit="s")
d.line(); d.row("워밍업 (platform-common)")
d.panel("timeseries", "워밍업 소요 시간 (pod별, s)", [(f'max by (pod) (platform_warmup_duration_seconds{{{S}}})', "{{pod}}")], 0, 8, unit="s", desc="기동 직후 자기 호출로 JIT/커넥션 풀을 데우는 시간. 값이 NaN 이면 해당 파드는 워밍업을 아직 끝내지 않았다(또는 비활성).")
d.panel("timeseries", "워밍업 요청 성공 / 실패", [(f'sum by (service) (platform_warmup_requests_ok{{{S}}})', "ok {{service}}"), (f'sum by (service) (platform_warmup_requests_failed{{{S}}}) or label_replace(vector(0), "service", "-", "", "")', "failed {{service}}")], 8, 8, desc="게이지(파드당 마지막 워밍업 결과의 합). failed > 0 이면 워밍업 중 일부 요청이 실패한 것.")
d.save()

# ====================================================================== 3. 비즈니스 / 미들웨어
d = D("tk-business", "Ticketing / 비즈니스 · 미들웨어", ["ticketing", "business", "middleware"], "대기열·재고·주문·Outbox·Kafka·서킷브레이커(G1 관찰)·nginx·Redis·PostgreSQL.")
d.row("대기열 / 재고 / 주문")
d.panel("timeseries", "대기열 길이 (event)", [(f'sum by (event) (queue_length{{{C}}})', "{{event}}")], 0, 8)
d.panel("timeseries", "입장률 (entered / admitted, /s)", [(f'sum(rate(queue_entered_total{{{C}}}[{RI}]))', "entered"), (f'sum(rate(queue_admitted_total{{{C}}}[{RI}]))', "admitted")], 8, 8, unit="reqps")
d.panel("timeseries", "재고 예약 결과 (/s)", [(f'sum by (result) (rate(inventory_reserve_total{{{C}}}[{RI}]))', "result={{result}}")], 16, 8, unit="reqps",
        desc="result: 1=예약 성공, 2=멱등 재시도, 0=재고 부족(매진), -1=재고 미적재, -2=이미 해제/만료 (inventory-lock-service ReservationService/reserve.lua)")
d.line()
d.panel("timeseries", "주문 결과 (/s)", [(f'sum by (result) (rate(orders_placed_total{{{C}}}[{RI}]))', "{{result}}")], 0, 8, unit="reqps")
d.panel("timeseries", "재고 확정 / 만료 복구 (/s)", [(f'sum(rate(inventory_confirm_total{{{C}}}[{RI}]))', "confirm"), (f'sum(rate(inventory_expired_restored_total{{{C}}}[{RI}]))', "expired restored")], 8, 8, unit="reqps")
d.panel("timeseries", "catalog 캐시 hit 비율", [(f'sum(rate(catalog_cache_total{{{C},result="hit"}}[{RI}])) / sum(rate(catalog_cache_total{{{C}}}[{RI}]))', "hit ratio")], 16, 8, unit="percentunit", min_=0, max_=1, desc="목표 > 95% (미검증)")
d.line(); d.row("Outbox / Kafka / 원장")
d.panel("timeseries", "Outbox 미발송 (outbox_pending)", [(f'max by (service) (outbox_pending{{{C}}})', "{{service}}")], 0, 8, desc="OutboxBacklog 알림 > 50")
d.panel("timeseries", "Outbox 발행 / 실패 (/s)", [(f'sum by (service) (rate(outbox_published_total{{{C}}}[{RI}]))', "published {{service}}"), (f'sum by (service) (rate(outbox_publish_failures_total{{{C}}}[{RI}]))', "failures {{service}}")], 8, 8, unit="reqps")
d.panel("timeseries", "원장 분개 / 대사 불일치 / 감사 기록", [(f'sum(rate(ledger_journal_posted_total{{{C}}}[{RI}]))', "journal/s"), (f'max(ledger_reconciliation_mismatches{{{C}}})', "mismatches"), (f'sum by (topic) (rate(audit_recorded_total{{{C}}}[{RI}]))', "audit {{topic}}/s")], 16, 8)
d.line()
d.panel("timeseries", "Kafka 컨슈머 lag (앱 보고, records_lag 합)", [(f'sum by (service, topic) (kafka_consumer_fetch_manager_records_lag{{{C}}})', "{{service}} {{topic}}")], 0, 8)
d.panel("timeseries", "Kafka 컨슈머 그룹 lag (kafka exporter, uncommitted offsets)", [(f'sum by (consumergroup, topic) (kafka_consumergroup_uncommitted_offsets{{{C}}})', "{{consumergroup}} {{topic}}")], 8, 8)
d.panel("timeseries", "DLQ 적재량 (current-oldest offset)", [(f'sum by (topic) (kafka_topic_partition_current_offset{{{C},topic=~".*\\\\.dlq"}} - kafka_topic_partition_oldest_offset{{{C},topic=~".*\\\\.dlq"}})', "{{topic}}")], 16, 8, desc="KafkaDLQNotEmpty 알림. 현재 order.paid.dlq 에 Phase 2 시기(03:1x UTC)부터 남은 메시지가 있다.")
d.line(); d.row("게이트웨이 서킷브레이커 (G1 관찰)")
d.panel("timeseries", "서킷브레이커 OPEN 여부 (1=open)", [(f'max by (service, name) (resilience4j_circuitbreaker_state{{{C},state="open"}})', "{{service}}/{{name}}")], 0, 8, min_=0, max_=1)
d.panel("timeseries", "not_permitted 호출 (/s)", [(f'sum by (service, name) (rate(resilience4j_circuitbreaker_not_permitted_calls_total{{{C}}}[{RI}]))', "{{service}}/{{name}}")], 8, 8, unit="reqps", desc="OPEN 중 거부된 호출 (버스트에서 orders 서킷이 열리는 G1 의 직접 지표)")
d.panel("timeseries", "실패율 (%) / 게이트웨이 503 (/s)", [(f'max by (service, name) (resilience4j_circuitbreaker_failure_rate{{{C}}})', "failure% {{service}}/{{name}}"), (f'sum by (routeId) (rate(spring_cloud_gateway_requests_seconds_count{{{C},httpStatusCode="503"}}[{RI}])) or vector(0)', "503/s {{routeId}}")], 16, 8)
d.line(); d.row("정합성 · 거절 사유 (0.2.x)")
d.panel("timeseries", "재고 확정 거절 사유 (/s)", [(f'sum by (reason) (rate(inventory_confirm_rejected_total{{{C}}}[{RI}])) or label_replace(vector(0), "reason", "capacity", "", "")', "rejected {{reason}}"), (f'sum by (reason) (rate(inventory_confirm_refused_total{{{C}}}[{RI}])) or label_replace(vector(0), "reason", "none", "", "")', "refused {{reason}}")], 0, 8, unit="reqps",
        desc="rejected{reason=capacity}: 확정 시 용량 초과(정보성). refused{reason=not_found|not_active|expired}: 예약이 없거나 활성이 아니어서 거부. 카운터는 첫 이벤트 전에는 시리즈가 없어 0 선(or vector(0))을 대신 그린다.")
d.panel("timeseries", "재구축 / 만료 후 확정 / 확정 불확실 (구간 증가량)", [(f'sum by (mode) (increase(inventory_stock_rebuilt_total{{{C}}}[{RI}])) or label_replace(vector(0), "mode", "none", "", "")', "stock rebuilt {{mode}}"), (f'sum(increase(inventory_expired_settled_confirmed_total{{{C}}}[{RI}])) or vector(0)', "expired→settled confirmed"), (f'sum(increase(orders_confirm_uncertain_total{{{C}}}[{RI}])) or vector(0)', "confirm uncertain")], 8, 8,
        desc="expired_settled_confirmed 증가 = 만료 처리된 예약이 뒤늦게 확정된 흔적(페일오버·지연 흔적). 0 이 정상이며 ExpiredReservationSettledConfirmed 경보가 걸려 있다.")
d.panel("timeseries", "주문 hold 상실 사유 (구간 증가량)", [(f'sum by (reason) (increase(orders_hold_lost_total{{{C}}}[{RI}])) or label_replace(vector(0), "reason", "none", "", "")', "{{reason}}")], 16, 8,
        desc="orders_hold_lost_total{reason}: 주문이 재고 hold 를 잃은 경우(RESERVATION_NOT_FOUND/NOT_ACTIVE/EXPIRED, INVENTORY_CAPACITY_EXCEEDED 에 대응). 이벤트 발생 전에는 시리즈 없음.")
d.line(); d.row("nginx (edge 사이드카) / Redis / PostgreSQL")
d.panel("timeseries", "nginx 연결 (active / reading / writing / waiting)", [(f'sum(nginx_connections_active{{{C}}})', "active"), (f'sum(nginx_connections_reading{{{C}}})', "reading"), (f'sum(nginx_connections_writing{{{C}}})', "writing"), (f'sum(nginx_connections_waiting{{{C}}})', "waiting")], 0, 8)
d.panel("timeseries", "nginx 요청률 / 수락-처리 차이", [(f'sum by (pod) (rate(nginx_http_requests_total{{{C}}}[{RI}]))', "req/s {{pod}}"), (f'sum(rate(nginx_connections_accepted{{{C}}}[{RI}])) - sum(rate(nginx_connections_handled{{{C}}}[{RI}]))', "accepted-handled (드롭)")], 8, 8, unit="reqps")
d.panel("timeseries", "Redis ops/s · 클라이언트 · 메모리", [(f'sum by (instance) (rate(redis_commands_processed_total{{{C}}}[{RI}]))', "ops/s {{instance}}"), (f'sum(redis_connected_clients{{{C}}})', "clients"), (f'sum by (instance) (redis_memory_used_bytes{{{C}}})', "mem {{instance}}")], 16, 8)
d.line()
d.panel("timeseries", "PostgreSQL 복제 지연 (s)", [(f'max by (pod) (cnpg_pg_replication_lag{{{C}}})', "{{pod}}")], 0, 8, unit="s")
d.panel("timeseries", "PostgreSQL 백엔드 (state별)", [(f'sum by (state) (cnpg_backends_total{{{C}}})', "{{state}}")], 8, 8)
d.panel("timeseries", "PostgreSQL 커밋 / 롤백 (/s)", [(f'sum(rate(cnpg_pg_stat_database_xact_commit{{{C}}}[{RI}]))', "commit"), (f'sum(rate(cnpg_pg_stat_database_xact_rollback{{{C}}}[{RI}]))', "rollback")], 16, 8)
d.save()

# ====================================================================== 4. 클러스터 / 노드 / HPA
d = D("tk-cluster", "Ticketing / 클러스터 · 노드 · HPA", ["ticketing", "cluster"], "노드 사용률(cAdvisor)·requests 비율(kube-state-metrics, 80% 규칙)·파드 상태·HPA. node-exporter 는 쓰지 않는다(hostPath 회피).")
d.row("노드")
d.panel("timeseries", "노드 CPU 사용 (cores)", [(f'sum by (node) (rate(container_cpu_usage_seconds_total{{{C},id="/"}}[{RI}]))', "{{node}}")], 0, 8)
d.panel("timeseries", "노드 메모리 working set", [(f'sum by (node) (container_memory_working_set_bytes{{{C},id="/"}})', "{{node}}")], 8, 8, unit="bytes")
d.panel("timeseries", "노드 네트워크 (rx/tx B/s)", [(f'sum by (node) (rate(container_network_receive_bytes_total{{{C},id="/"}}[{RI}]))', "rx {{node}}"), (f'sum by (node) (rate(container_network_transmit_bytes_total{{{C},id="/"}}[{RI}]))', "tx {{node}}")], 16, 8, unit="Bps")
d.line()
d.panel("timeseries", "노드 CPU requests / allocatable", [(f'sum by (node) (kube_pod_container_resource_requests{{{C},resource="cpu"}}) / sum by (node) (kube_node_status_allocatable{{{C},resource="cpu"}})', "{{node}}")], 0, 8, unit="percentunit", min_=0, max_=1, thresholds=GREEN_RED, desc="계약: Allocatable 의 80% 초과 금지")
d.panel("timeseries", "노드 메모리 requests / allocatable", [(f'sum by (node) (kube_pod_container_resource_requests{{{C},resource="memory"}}) / sum by (node) (kube_node_status_allocatable{{{C},resource="memory"}})', "{{node}}")], 8, 8, unit="percentunit", min_=0, max_=1, thresholds=GREEN_RED)
d.panel("timeseries", "노드 메모리 limits / allocatable (오버커밋)", [(f'sum by (node) (kube_pod_container_resource_limits{{{C},resource="memory"}}) / sum by (node) (kube_node_status_allocatable{{{C},resource="memory"}})', "{{node}}")], 16, 8, unit="percentunit", desc="100% 초과 = 오버커밋 (prod 107~137%, Phase 5 부하에서 재확인)")
d.line(); d.row("파드")
d.panel("timeseries", "ticketing 파드 CPU (cores)", [(f'sum by (pod) (rate(container_cpu_usage_seconds_total{{{C},namespace="ticketing",container!=""}}[{RI}]))', "{{pod}}")], 0, 8)
d.panel("timeseries", "ticketing 파드 메모리 working set", [(f'sum by (pod) (container_memory_working_set_bytes{{{C},namespace="ticketing",container!=""}})', "{{pod}}")], 8, 8, unit="bytes")
d.panel("timeseries", "컨테이너 재시작 (1h 증가분)", [(f'sum by (namespace, pod) (increase(kube_pod_container_status_restarts_total{{{C},namespace=~"ticketing|data"}}[1h]))', "{{namespace}}/{{pod}}")], 16, 8)
d.line()
d.panel("timeseries", "파드 phase (ticketing/data)", [(f'sum by (namespace, phase) (kube_pod_status_phase{{{C},namespace=~"ticketing|data"}} == 1)', "{{namespace}} {{phase}}")], 0, 8)
d.panel("timeseries", "Deployment 가용 / 불가용 replicas (ticketing)", [(f'sum by (deployment) (kube_deployment_status_replicas_available{{{C},namespace="ticketing"}})', "avail {{deployment}}"), (f'sum by (deployment) (kube_deployment_status_replicas_unavailable{{{C},namespace="ticketing"}})', "unavail {{deployment}}")], 8, 16)
d.line(); d.row("HPA")
d.panel("timeseries", "HPA 현재 / 목표 replicas", [(f'max by (horizontalpodautoscaler) (kube_horizontalpodautoscaler_status_current_replicas{{{C}}})', "current {{horizontalpodautoscaler}}"), (f'max by (horizontalpodautoscaler) (kube_horizontalpodautoscaler_status_desired_replicas{{{C}}})', "desired {{horizontalpodautoscaler}}")], 0, 12)
d.panel("table", "HPA min / max", [(f'max by (horizontalpodautoscaler) (kube_horizontalpodautoscaler_spec_min_replicas{{{C}}})', ""), (f'max by (horizontalpodautoscaler) (kube_horizontalpodautoscaler_spec_max_replicas{{{C}}})', "")], 12, 12,
        extra={"transformations": [{"id": "merge", "options": {}}, {"id": "organize", "options": {"excludeByName": {"Time": True}, "renameByName": {"Value #A": "min", "Value #B": "max"}}}]})
d.save()

# ====================================================================== 5. 네트워크 (Hubble)
d = D("tk-network", "Ticketing / 네트워크 (Hubble eBPF)", ["ticketing", "network", "hubble"], "Cilium Hubble 메트릭: flows·drops·TCP·ICMP·(L7)HTTP/DNS. DNS 는 policies/32 로 활성화, HTTP 는 L7 가시성 정책이 있는 구간에서만 값이 생긴다. 라벨은 cilium-common.yaml 의 labelsContext.")
d.row("Flows")
d.panel("timeseries", "Flow 처리율 (verdict별)", [(f'sum by (verdict) (rate(hubble_flows_processed_total{{{C}}}[{RI}]))', "{{verdict}}")], 0, 8, unit="ops")
d.panel("timeseries", "ticketing 발신 Flow (workload → 대상 NS, egress, FORWARDED)", [(f'sum by (source_workload, destination_namespace) (rate(hubble_flows_processed_total{{{C},source_namespace="ticketing",traffic_direction="egress",verdict="FORWARDED"}}[{RI}]))', "{{source_workload}} → {{destination_namespace}}")], 8, 16, unit="ops")
d.line(); d.row("Drops")
d.panel("timeseries", "Drop (reason별, /s)", [(f'sum by (reason) (rate(hubble_drop_total{{{C}}}[{RI}]))', "{{reason}}")], 0, 8, unit="ops", desc="POLICY_DENIED = Cilium 정책이 막은 통신 (default-deny 아래 새 통신 경로 누락이면 TS-021/036 유형)")
d.panel("timeseries", "Drop (source workload → destination, /s)", [(f'sum by (source_namespace, source_workload, destination_namespace, reason) (rate(hubble_drop_total{{{C}}}[{RI}]))', "{{source_namespace}}/{{source_workload}} → {{destination_namespace}} {{reason}}")], 8, 8, unit="ops")
d.panel("table", "Drop 누적 (상위)", [f'topk(15, sum by (reason, protocol, source_namespace, source_workload, destination_namespace) (hubble_drop_total{{{C}}}))'], 16, 8,
        extra={"transformations": [{"id": "organize", "options": {"excludeByName": {"Time": True}}}]})
d.line(); d.row("TCP / ICMP / DNS / HTTP")
d.panel("timeseries", "TCP 플래그 (SYN / RST / FIN, /s)", [(f'sum by (flag) (rate(hubble_tcp_flags_total{{{C},flag=~"SYN|RST|FIN"}}[{RI}]))', "{{flag}}")], 0, 8, unit="ops")
d.panel("timeseries", "TCP RST (source workload)", [(f'sum by (source_namespace, source_workload) (rate(hubble_tcp_flags_total{{{C},flag="RST"}}[{RI}]))', "{{source_namespace}}/{{source_workload}}")], 8, 8, unit="ops")
d.panel("timeseries", "ICMP / 유실 이벤트", [(f'sum by (type) (rate(hubble_icmp_total{{{C}}}[{RI}]))', "icmp {{type}}"), (f'sum by (source) (rate(hubble_lost_events_total{{{C}}}[{RI}]))', "lost {{source}}")], 16, 8, unit="ops")
d.line()
d.panel("timeseries", "DNS 쿼리 (L7 DNS 가시성 필요)", [(f'sum by (source_namespace, source_workload) (rate(hubble_dns_queries_total{{{C}}}[{RI}]))', "{{source_namespace}}/{{source_workload}}")], 0, 8, unit="ops",
        desc="observability/policies/32-ticketing-dns-visibility.yaml(kube-dns :53 L7 DNS 규칙)이 적용된 클러스터에서만 값이 있다.")
d.panel("timeseries", "HTTP 요청 (L7 가시성 구간)", [(f'sum by (source_namespace, source_workload, destination_namespace, method) (rate(hubble_http_requests_total{{{C}}}[{RI}]))', "{{source_namespace}}/{{source_workload}} → {{destination_namespace}} {{method}}")], 8, 8, unit="reqps")
d.panel("timeseries", "HTTP p95 지연 (L7 구간)", [(f'histogram_quantile(0.95, sum by (le, source_workload, destination_namespace) (rate(hubble_http_request_duration_seconds_bucket{{{C}}}[{RI}])))', "{{source_workload}} → {{destination_namespace}}")], 16, 8, unit="s")
d.save()
print("dashboards ->", OUT, sorted(os.listdir(OUT)))
