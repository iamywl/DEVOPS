#!/usr/bin/env python3
"""주문 1건의 trace_id 로 5-Pillar(Tempo/Loki/Prometheus/Hubble/Scouter)를 조회해 응답 원문을 저장하고 요약(summary.json)을 만든다.
호출: trace_pillars.py <out_dir> <trace_id> <order_id> <t_start_epoch> <t_end_epoch> <hubble_flows.jsonl>
환경: GRAFANA_PW (Grafana admin 비밀번호; 프로세스 인자/파일에 남기지 않는다), SCOUTER_API(기본 http://127.0.0.1:36180/scouter/v1)
각 pillar 는 독립적으로 실패할 수 있다 (실패해도 다른 pillar 는 계속). 'linked' 판정 기준은 summary 의 note 에 적는다.
"""
import base64, collections, json, os, sys, time, urllib.parse, urllib.request

out, TID, ORDER, T0, T1, HUBBLE = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), int(sys.argv[5]), sys.argv[6]
GRAFANA = "http://192.168.67.28:30300"; LOKI = "http://192.168.67.28:30310"; PROM = "http://192.168.67.28:30909"
SCOUTER = os.environ.get("SCOUTER_API", "http://127.0.0.1:36180/scouter/v1")
AUTH = "Basic " + base64.b64encode(("admin:" + os.environ.get("GRAFANA_PW", "")).encode()).decode()
summary = {"trace_id": TID, "order_id": ORDER, "window": {"start": T0, "end": T1}}


def http(url, headers=None, timeout=30):
    req = urllib.request.Request(url, headers=headers or {})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode()


def save(name, text):
    with open(os.path.join(out, name), "w") as f:
        f.write(text)


def gf(path):  # Grafana datasource proxy (인증은 헤더로만 전달)
    return http(GRAFANA + path, {"Authorization": AUTH, "Accept": "application/json"})


def spans_of(trace):
    rows = []
    for b in trace.get("batches", []):
        svc = next((a["value"].get("stringValue") for a in b["resource"]["attributes"] if a["key"] == "service.name"), "?")
        for ss in b.get("scopeSpans", []):
            for s in ss["spans"]:
                at = {a["key"]: list(a["value"].values())[0] for a in s.get("attributes", [])}
                rows.append(dict(svc=svc, name=s["name"], id=s["spanId"], parent=s.get("parentSpanId", ""), kind=s.get("kind", ""), attrs=at))
    return rows


# ---------------------------------------------------------------- 1. Tempo
try:
    raw = gf(f"/api/datasources/proxy/uid/tempo/api/traces/{TID}")
    save("tempo-trace.json", raw)
    rows = spans_of(json.loads(raw))
    ids = {r["id"] for r in rows}
    roots = [r for r in rows if not r["parent"] or r["parent"] not in ids]
    summary["tempo"] = {
        "spans": len(rows), "services": dict(collections.Counter(r["svc"] for r in rows)),
        "roots_or_external_parent": [f'{r["svc"]}:{r["name"]}' for r in roots],
        "kafka_spans_in_trace": sum(1 for r in rows if "messaging.system" in r["attrs"]),
    }
except Exception as e:
    summary["tempo"] = {"error": str(e)}
# Kafka 구간: trace_id 로는 안 이어지므로 메시지 키(= orderId) 속성으로 TraceQL 검색 (ID 기반 상관, trace 연결 아님)
try:
    q = urllib.parse.quote('{ span.messaging.kafka.message.key = "%s" }' % ORDER)
    raw = gf(f"/api/datasources/proxy/uid/tempo/api/search?q={q}&start={T0-5}&end={T1+120}&limit=50&spss=20")
    save("tempo-kafka-by-orderid-search.json", raw)
    traces = json.loads(raw).get("traces", [])
    legs = []
    for t in traces:
        tr = json.loads(gf(f"/api/datasources/proxy/uid/tempo/api/traces/{t['traceID']}"))
        rr = spans_of(tr)
        save(f"tempo-kafka-trace-{t['traceID']}.json", json.dumps(tr))
        legs.append({"trace_id": t["traceID"], "same_as_order_trace": t["traceID"] == TID, "root": f'{t.get("rootServiceName")}:{t.get("rootTraceName")}',
                     "spans": len(rr), "services": sorted({r["svc"] for r in rr}),
                     "kafka_spans": [f'{r["svc"]}:{r["name"]}' for r in rr if "messaging.system" in r["attrs"]]})
    summary["tempo_kafka_legs"] = legs
except Exception as e:
    summary["tempo_kafka_legs"] = {"error": str(e)}

# ---------------------------------------------------------------- 2. Loki
def loki(query, name):
    qs = urllib.parse.urlencode({"query": query, "start": (T0 - 60) * 10**9, "end": (T1 + 180) * 10**9, "limit": 1000, "direction": "forward"})
    raw = http(f"{LOKI}/loki/api/v1/query_range?{qs}")
    save(name, raw)
    res = json.loads(raw)["data"]["result"]
    c = collections.Counter()
    for s in res:
        c[s["stream"].get("service", "?")] += len(s["values"])
    return {"lines": sum(c.values()), "services": dict(c)}
try:
    summary["loki_by_trace_id"] = loki('{cluster="prod"} | trace_id="%s"' % TID, "loki-by-trace-id.json")
    summary["loki_by_order_id"] = loki('{cluster="prod", namespace="ticketing"} |= "%s"' % ORDER, "loki-by-order-id.json")
except Exception as e:
    summary["loki_by_trace_id"] = {"error": str(e)}

# ---------------------------------------------------------------- 3. Prometheus (RED + exemplar)
def prom(query, ts):
    raw = http(f"{PROM}/api/v1/query?" + urllib.parse.urlencode({"query": query, "time": ts}))
    return json.loads(raw)["data"]["result"]
try:
    ts = T1 + 150
    qs = {
        "order_post_count_total": 'sum by (service) (http_server_requests_seconds_count{cluster="prod",service="order-payment-service",uri="/api/orders",method="POST"})',
        "inventory_reserve_count_total": 'sum by (service) (http_server_requests_seconds_count{cluster="prod",service="inventory-lock-service",uri="/internal/inventory/reservations"})',
        "gateway_orders_route_count_total": 'sum by (routeId, httpStatusCode) (spring_cloud_gateway_requests_seconds_count{cluster="prod",routeId="orders"})',
        "order_post_p95_seconds_5m": 'histogram_quantile(0.95, sum by (le) (rate(http_server_requests_seconds_bucket{cluster="prod",service="order-payment-service",uri="/api/orders",method="POST"}[5m])))',
        "order_5xx_ratio_5m": 'sum(rate(http_server_requests_seconds_count{cluster="prod",service="order-payment-service",status=~"5.."}[5m])) / sum(rate(http_server_requests_seconds_count{cluster="prod",service="order-payment-service"}[5m]))',
    }
    red = {}
    for k, q in qs.items():
        red[k] = [{"metric": r["metric"], "value": r["value"][1]} for r in prom(q, ts)]
    save("prometheus-red.json", json.dumps({"eval_time": ts, "queries": qs, "results": red}, indent=1))
    summary["prometheus_red"] = {k: (v[0]["value"] if v else None) for k, v in red.items()}
    ex = json.loads(http(f"{PROM}/api/v1/query_exemplars?" + urllib.parse.urlencode(
        {"query": 'traces_spanmetrics_latency_bucket{k8s_cluster_name="prod"}', "start": T0 - 5, "end": T1 + 180})))["data"]
    save("prometheus-exemplars.json", json.dumps(ex))
    hit = [(s["seriesLabels"].get("service"), s["seriesLabels"].get("span_name"), e["labels"].get("traceID")) for s in ex for e in s["exemplars"] if e["labels"].get("traceID") == TID]
    summary["prometheus_exemplar"] = {"series_with_exemplars_in_window": len(ex), "exemplars_matching_trace_id": len(hit), "examples": hit[:5]}
except Exception as e:
    summary["prometheus_red"] = {"error": str(e)}

# ---------------------------------------------------------------- 4. Hubble (trace_id 를 모르므로 시간창·워크로드 상관)
try:
    c = collections.Counter(); syn = collections.Counter(); l7 = 0; tot = 0
    for line in open(HUBBLE):
        try:
            f = json.loads(line).get("flow")
        except Exception:
            continue
        if not f or not f.get("time"):
            continue
        t = time.mktime(time.strptime(f["time"][:19], "%Y-%m-%dT%H:%M:%S")) - time.timezone
        if not (T0 - 1 <= t <= T1 + 3):
            continue
        tot += 1
        s, d = f.get("source", {}), f.get("destination", {})
        def nm(e):  # 앱 라벨(app.kubernetes.io/name) 우선, 없으면 CNPG 클러스터/예약 엔티티/파드명
            labs = e.get("labels") or []
            for pre in ("k8s:app.kubernetes.io/name=", "k8s:cnpg.io/cluster=", "k8s:strimzi.io/cluster="):
                v = next((l.split("=", 1)[1] for l in labs if l.startswith(pre)), None)
                if v:
                    return f'{e.get("namespace", "?")}/{v}'
            res = next((l for l in labs if l.startswith("reserved:")), None)
            return res.replace("reserved:", "reserved/") if res else (f'{e.get("namespace", "?")}/{e.get("pod_name", "?")}' if e.get("pod_name") else "world")
        l4 = f.get("l4", {}); tcp = l4.get("TCP") or {}; port = (tcp or l4.get("UDP") or {}).get("destination_port")
        if f.get("l7"):
            l7 += 1
        if f.get("Type") == "L3_L4" or f.get("l7") or f.get("verdict") == "DROPPED":
            k = (nm(s), nm(d), port, f.get("verdict"), f.get("traffic_direction"))
            c[k] += 1
            if (tcp.get("flags") or {}).get("SYN") and not (tcp.get("flags") or {}).get("ACK"):
                syn[k] += 1
    flows = [{"src": k[0], "dst": k[1], "port": k[2], "verdict": k[3], "dir": k[4], "n": v, "new_connections_syn": syn.get(k, 0)} for k, v in c.most_common(80)]
    save("hubble-flows-summary.json", json.dumps({"window_flows_total": tot, "l7_flows": l7, "flows": flows}, indent=1))
    want = lambda a, b, p: any(x["src"].endswith(a) and x["dst"].endswith(b) and x["port"] == p and x["verdict"] == "FORWARDED" and x["new_connections_syn"] > 0 for x in flows)
    summary["hubble"] = {"flows_in_window": tot, "l7_flows": l7,
                         "edge->order:8080": want("edge-gateway", "order-payment-service", 8080),
                         "order->inventory:8080": want("order-payment-service", "inventory-lock-service", 8080),
                         "order->data:5432": any(x["src"].endswith("order-payment-service") and x["dst"].startswith("data/") and x["port"] == 5432 for x in flows),
                         "dropped": sum(x["n"] for x in flows if x["verdict"] == "DROPPED")}
except Exception as e:
    summary["hubble"] = {"error": str(e)}

# ---------------------------------------------------------------- 5. Scouter (HTTP API; W3C trace_id 는 XLog 프로파일의 traceparent 헤더 기록으로 매칭)
def sc(path, **q):
    return json.loads(http(SCOUTER + path + ("?" + urllib.parse.urlencode(q) if q else ""), timeout=30))
try:
    objs = sc("/object")["result"]
    names = {o["objHash"]: o["objName"] for o in objs}
    day = time.strftime("%Y%m%d", time.gmtime(T0))
    xl = sc(f"/xlog/{day}", startTimeMillis=(T0 - 3) * 1000, endTimeMillis=(T1 + 3) * 1000, objHashes="[" + ",".join(o["objHash"] for o in objs) + "]")["result"]["xlogs"]
    save("scouter-xlog-window.json", json.dumps(xl))
    hits = []
    for x in xl:
        if x.get("profileCount", "0") == "0":
            continue
        p = sc(f"/profile-data/{day}/{x['txid']}")
        if TID in json.dumps(p):
            hdr = [r["mainValue"] for r in p["result"] if "traceparent" in r["mainValue"]]
            hits.append((x, hdr, p))
    svc_keys = ",".join("service:" + h[0]["service"] for h in hits) if hits else ""
    dic = {d["dictKey"]: d["text"] for d in sc(f"/dictionary/{day}", dictKeys="[" + svc_keys + "]")["result"]} if hits else {}
    save("scouter-xlog-hits.json", json.dumps([{"xlog": h[0], "objName": names.get(h[0]["objHash"]), "service_text": dic.get(h[0]["service"]), "traceparent_header_step": h[1]} for h in hits], indent=1))
    save("scouter-profile-hits.json", json.dumps([h[2] for h in hits]))
    summary["scouter"] = {
        "xlogs_in_window": len(xl), "xlogs_with_trace_id_in_profile": len(hits),
        "objects": sorted({names.get(h[0]["objHash"], "?").split("/")[-1] for h in hits}),
        "xlog": [{"obj": names.get(h[0]["objHash"], "?").split("/")[-1], "service": dic.get(h[0]["service"]), "elapsed_ms": h[0]["elapsed"], "gxid": h[0]["gxid"], "txid": h[0]["txid"], "caller": h[0]["caller"]} for h in hits],
    }
except Exception as e:
    summary["scouter"] = {"error": str(e)}

save("summary.json", json.dumps(summary, indent=2, ensure_ascii=False))
print(json.dumps(summary, ensure_ascii=False)[:3000])
