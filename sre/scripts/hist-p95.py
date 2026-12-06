#!/usr/bin/env python3
"""서버측 http_server_requests_seconds 히스토그램 전/후 스냅샷으로 구간 분포 p50/p95/p99 를 계산한다(읽기 전용).
  hist-p95.py snap <app> <outfile> [--cluster prod]    파드별 버킷 누적값 저장 (API 서버 pod proxy, 포트: edge-gateway 9090 / 그 외 8081)
  hist-p95.py diff <before> <after>                     (uri,status 그룹별) 구간 건수와 버킷 선형보간 백분위. 시험 중 새로 생긴 파드는 before 에 없으면 0 으로 본다.
버킷 보간 근사다(정확한 값 아님). actuator URI 는 제외."""
import json, subprocess, sys, re, os, collections
REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
def kc(cluster, *a):
    return subprocess.run(['kubectl', '--kubeconfig', f'{REPO}/infra/cluster/kubeconfig/{cluster}.yaml', *a], capture_output=True, text=True, timeout=60).stdout
def snap(app, out, cluster='prod'):
    port = 9090 if app == 'edge-gateway' else 8081
    pods = kc(cluster, '-n', 'ticketing', 'get', 'pods', '-l', f'app.kubernetes.io/name={app}', '-o', 'jsonpath={.items[*].metadata.name}').split()
    data = {}
    for p in pods:
        txt = kc(cluster, 'get', '--raw', f'/api/v1/namespaces/ticketing/pods/{p}:{port}/proxy/actuator/prometheus')
        d = collections.defaultdict(float)
        for l in txt.splitlines():
            if not l.startswith('http_server_requests_seconds_bucket') or 'actuator' in l: continue
            m = re.search(r'status="(\d+)".*?uri="([^"]*)".*?le="([^"]*)"\}\s+(\S+)', l) or None
            if not m:
                continue
            st, uri, le, v = m.groups()
            d[f'{uri}|{st}|{le}'] += float(v)
        data[p] = d
    json.dump(data, open(out, 'w'))
def pct(buckets, q):
    # buckets: sorted [(le, cum)]
    tot = buckets[-1][1]
    if tot <= 0: return None
    tgt = q * tot; prev_le, prev_c = 0.0, 0.0
    for le, c in buckets:
        if c >= tgt:
            if le == float('inf'): return prev_le
            if c == prev_c: return le
            return prev_le + (le - prev_le) * (tgt - prev_c) / (c - prev_c)
        prev_le, prev_c = le, c
    return prev_le
def diff(b, a):
    B = json.load(open(b)); A = json.load(open(a))
    agg = collections.defaultdict(float)
    for p, d in A.items():
        for k, v in d.items():
            agg[k] += v - B.get(p, {}).get(k, 0.0)
    groups = collections.defaultdict(list)
    for k, v in agg.items():
        uri, st, le = k.split('|'); groups[(uri, st)].append((float('inf') if le == '+Inf' else float(le), v))
    print('uri\tstatus\tcount\tp50_ms\tp95_ms\tp99_ms')
    for (uri, st), bl in sorted(groups.items()):
        bl.sort(); n = bl[-1][1]
        if n <= 0: continue
        f = lambda q: ('%.1f' % (pct(bl, q) * 1000))
        print(f'{uri}\t{st}\t{n:.0f}\t{f(.5)}\t{f(.95)}\t{f(.99)}')
if __name__ == '__main__':
    c = sys.argv[1]
    if c == 'snap':
        cl = sys.argv[sys.argv.index('--cluster') + 1] if '--cluster' in sys.argv else 'prod'
        snap(sys.argv[2], sys.argv[3], cl)
    elif c == 'diff': diff(sys.argv[2], sys.argv[3])
