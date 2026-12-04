#!/usr/bin/env python3
"""대시보드 JSON 의 모든 패널 쿼리를 실제 Prometheus/Loki 에 실행해 결과 시리즈 수를 출력한다 (변수 치환: cluster=prod, service=.*, $__rate_interval=2m).
파싱 오류·존재하지 않는 메트릭(빈 결과)을 눈으로 확인하기 위한 도구. 사용: verify-dashboards.py [cluster]"""
import glob, json, os, sys, urllib.parse, urllib.request, time
CL = sys.argv[1] if len(sys.argv) > 1 else "prod"
PROM, LOKI = "http://192.168.67.28:30909", "http://192.168.67.28:30310"
base = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "grafana", "dashboards")
def sub(e):
    return e.replace("$__rate_interval", "2m").replace("$cluster", CL).replace("$service", ".*").replace("[[service]]", ".*")
tot = empty = err = 0
for f in sorted(glob.glob(base + "/*.json")):
    d = json.load(open(f)); print("==", d["title"])
    for p in d["panels"]:
        for t in p.get("targets", []):
            e = sub(t["expr"]); tot += 1
            try:
                if p["datasource"]["type"] == "loki":
                    u = LOKI + "/loki/api/v1/query_range?" + urllib.parse.urlencode({"query": e, "limit": 5, "start": int((time.time() - 3600) * 1e9), "end": int(time.time() * 1e9)})
                    n = len(json.load(urllib.request.urlopen(u, timeout=30))["data"]["result"])
                else:
                    r = json.load(urllib.request.urlopen(PROM + "/api/v1/query?" + urllib.parse.urlencode({"query": e}), timeout=30))
                    n = len(r["data"]["result"])
                if n == 0: empty += 1
                print(f'  {"EMPTY" if n == 0 else "ok   "} series={n:<3} {p["title"][:60]}')
            except Exception as ex:
                err += 1; print(f'  ERROR {p["title"][:50]} :: {str(ex)[:120]}')
print(f"queries={tot} empty={empty} error={err}")
