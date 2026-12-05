#!/usr/bin/env python3
"""loadgen.sh 가 수거한 파드별 k6 로그(pod-logs/*.log)에서 K6SUMMARY_JSON 을 읽어 합산한다.

합산 규칙(정직하게):
  * Counter(요청 수·상태코드별 수·dropped_iterations)는 파드 합.
  * 지연 백분위수(p95/p99)는 파드끼리 더할 수 없다. 파드별 값의 min/중앙값/max 와 "요청 수 가중 평균(근사)" 만 보고한다.
    전체 분포의 진짜 p95 가 필요하면 서버측(Prometheus 히스토그램) 값을 쓴다.
  * RPS = 합산 요청 수 / 가장 긴 파드의 test_run_duration (전 파드가 같은 시각에 시작하므로 근사; LOADGEN_START 의 시작 시각 편차를 같이 출력).
  * 생성기 CPU 는 snapshots/top-pods.tsv 의 loadgen 행(kubectl top = metrics-server, 해상도 ~15s)에서 파드별 평균/최대를 낸다.
사용: loadgen-aggregate.py --dir <run dir> [--cpu-limit-m 500]
"""
import argparse, glob, json, os, re, statistics, sys


def load(dirp):
    pods = {}
    for f in sorted(glob.glob(os.path.join(dirp, 'pod-logs', '*.log'))):
        name = os.path.basename(f)[:-4]
        info = {'log': f, 'summary': None, 'start': None, 'end': None}
        for line in open(f, errors='replace'):
            if line.startswith('K6SUMMARY_JSON '):
                try:
                    info['summary'] = json.loads(line[len('K6SUMMARY_JSON '):])
                except ValueError:
                    pass
            elif line.startswith('LOADGEN_START'):
                info['start'] = dict(kv.split('=', 1) for kv in line.split()[1:] if '=' in kv)
            elif line.startswith('LOADGEN_END'):
                info['end'] = dict(kv.split('=', 1) for kv in line.split()[1:] if '=' in kv)
        pods[name] = info
    return pods


def mval(s, name, stat):
    m = s['metrics'].get(name)
    if not m:
        return None
    return m['values'].get(stat)


def cpu_by_pod(dirp):
    """top-pods.tsv: epoch ns pod cpu(m) mem(Mi) -> {pod: [cpu...]}"""
    out = {}
    p = os.path.join(dirp, 'snapshots', 'top-pods.tsv')
    if not os.path.exists(p):
        return out, {}
    mem = {}
    for line in open(p):
        a = line.rstrip('\n').split('\t')
        if len(a) >= 5 and a[1] == 'loadgen':
            try:
                out.setdefault(a[2], []).append(int(a[3]))
                mem.setdefault(a[2], []).append(int(a[4]))
            except ValueError:
                pass
    return out, mem


def node_cpu(dirp):
    p = os.path.join(dirp, 'snapshots', 'top-nodes.tsv')
    res = {}
    if os.path.exists(p):
        for line in open(p):
            a = line.rstrip('\n').split('\t')
            if len(a) >= 4:
                try:
                    res.setdefault(a[1], []).append((int(a[2]), int(a[3])))
                except ValueError:
                    pass
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dir', required=True)
    ap.add_argument('--cpu-limit-m', type=int, default=500)
    a = ap.parse_args()

    pods = load(a.dir)
    pods_tsv = {}
    pt = os.path.join(a.dir, 'pods.tsv')
    if os.path.exists(pt):
        for line in open(pt):
            f = line.rstrip('\n').split('\t')
            if len(f) >= 5:
                pods_tsv[f[1]] = {'idx': f[0], 'ip': f[2], 'node': f[3], 'phase': f[4]}
    cpu, mem = cpu_by_pod(a.dir)

    rows = []
    for name, info in pods.items():
        s = info['summary']
        t = pods_tsv.get(name, {})
        row = {'pod': name, 'idx': t.get('idx'), 'ip': t.get('ip') or (info['start'] or {}).get('ip'), 'node': t.get('node'),
               'phase': t.get('phase'), 'has_summary': s is not None,
               'start_epoch': int((info['start'] or {}).get('actual_epoch', 0)) or None,
               'k6_exit': (info['end'] or {}).get('k6_exit')}
        if s:
            c = lambda n: int(mval(s, n, 'count') or 0)
            row.update({
                'reqs': c('http_reqs'),
                'dur_s': (s['meta'].get('test_run_duration_ms') or 0) / 1000.0,
                'c200': c('catalog_200'),
                'c429': c('catalog_429') + c('ord_429') + c('queue_enter_429') + c('queue_status_429'),
                'c503': c('catalog_503') + c('ord_503_gw_fallback') + c('ord_503_inventory_unavailable') + c('ord_503_other'),
                'cother': c('catalog_other') + c('catalog_neterr'),
                'dropped': c('dropped_iterations'),
                'ord201': c('ord_201'), 'ord409': c('ord_409_soldout'), 'queue200': c('queue_enter_200'),
                'p95': mval(s, 'http_req_duration', 'p(95)'),
                'p99': mval(s, 'http_req_duration', 'p(99)'),
                'p95_list': mval(s, 'http_req_duration{name:catalog_list}', 'p(95)'),
                'p99_list': mval(s, 'http_req_duration{name:catalog_list}', 'p(99)'),
                'meta_pod_ip': s['meta'].get('pod_ip'),
            })
            row['rps'] = row['reqs'] / row['dur_s'] if row['dur_s'] else None
            row['r429_pct'] = 100.0 * row['c429'] / row['reqs'] if row['reqs'] else None
        cp = cpu.get(name)
        if cp:
            row['cpu_avg_m'] = sum(cp) / len(cp)
            row['cpu_max_m'] = max(cp)
            row['cpu_samples'] = len(cp)
            row['mem_max_mi'] = max(mem.get(name, [0]))
        rows.append(row)
    rows.sort(key=lambda r: (int(r['idx']) if (r.get('idx') or '').isdigit() else 9999, r['pod']))

    ok = [r for r in rows if r['has_summary']]
    tot = {k: sum(r.get(k, 0) for r in ok) for k in ('reqs', 'c200', 'c429', 'c503', 'cother', 'dropped', 'ord201', 'ord409', 'queue200')}
    maxdur = max((r['dur_s'] for r in ok), default=0)
    starts = [r['start_epoch'] for r in rows if r.get('start_epoch')]
    ips = sorted({r['ip'] for r in rows if r.get('ip')})
    agg = {
        'pods_total': len(rows), 'pods_with_summary': len(ok), 'distinct_pod_ips': len(ips),
        'totals': tot, 'max_pod_duration_s': maxdur,
        'aggregate_rps_whole_test': (tot['reqs'] / maxdur) if maxdur else None,
        'status_429_pct': (100.0 * tot['c429'] / tot['reqs']) if tot['reqs'] else None,
        'status_5xx_pct': (100.0 * tot['c503'] / tot['reqs']) if tot['reqs'] else None,
        'start_skew_s': (max(starts) - min(starts)) if starts else None,
        'p95_ms_per_pod': {},
    }
    for key in ('p95', 'p95_list', 'p99', 'p99_list'):
        vals = [(r[key], r['reqs']) for r in ok if r.get(key) is not None]
        if vals:
            v = [x for x, _ in vals]
            w = sum(n for _, n in vals)
            agg['p95_ms_per_pod'][key] = {'min': min(v), 'median': statistics.median(v), 'max': max(v),
                                          'req_weighted_mean_approx': sum(x * n for x, n in vals) / w if w else None}
    cp_all = [r for r in rows if 'cpu_avg_m' in r]
    if cp_all:
        agg['generator_cpu'] = {
            'pods_sampled': len(cp_all),
            'avg_m_per_pod_mean': sum(r['cpu_avg_m'] for r in cp_all) / len(cp_all),
            'max_m_any_pod': max(r['cpu_max_m'] for r in cp_all),
            'sum_of_pod_avg_m': sum(r['cpu_avg_m'] for r in cp_all),
            'pods_at_cpu_limit': sum(1 for r in cp_all if r['cpu_max_m'] >= 0.9 * a.cpu_limit_m),
            'note': 'kubectl top(metrics-server) 표본. 짧은 시험은 표본이 적다(cpu_samples). 파드 CPU limit 의 90% 이상이면 생성기가 병목일 수 있다.',
        }
    # 노드별: 생성기 합(평균 mCPU) vs 노드 전체 사용(최대 mCPU) — "생성기가 워커 자원을 얼마나 먹었나"
    by_node = {}
    for r in cp_all:
        by_node.setdefault(r.get('node'), []).append(r['cpu_avg_m'])
    nodes = node_cpu(a.dir)
    agg['per_node'] = {n: {'loadgen_pods': len(v), 'loadgen_cpu_avg_sum_m': sum(v),
                           'node_cpu_max_m': max((x[0] for x in nodes.get(n, [])), default=None),
                           'node_cpu_pct_max': max((x[1] for x in nodes.get(n, [])), default=None)} for n, v in by_node.items() if n}
    agg['source_ips'] = ips
    json.dump({'aggregate': agg, 'pods': rows}, open(os.path.join(a.dir, 'aggregate.json'), 'w'), indent=2, ensure_ascii=False)

    # ---- 텍스트
    print('== loadgen aggregate  (%s)' % a.dir)
    print('파드 %d (summary 수거 %d), 서로 다른 소스 IP %d, 시작 시각 편차 %ss' % (agg['pods_total'], agg['pods_with_summary'], agg['distinct_pod_ips'], agg['start_skew_s']))
    print('합계: 요청 %d  200(조회) %d  429 %d (%.2f%%)  5xx/503 %d (%.2f%%)  기타/neterr %d  dropped_iterations %d' % (
        tot['reqs'], tot['c200'], tot['c429'], agg['status_429_pct'] or 0, tot['c503'], agg['status_5xx_pct'] or 0, tot['cother'], tot['dropped']))
    if tot['ord201'] or tot['queue200']:
        print('주문 201 %d  주문 409(매진) %d  대기열 입장 200 %d' % (tot['ord201'], tot['ord409'], tot['queue200']))
    if agg['aggregate_rps_whole_test']:
        print('합산 RPS(시험 전체 평균, 램프·다운 포함) %.1f  (가장 긴 파드 %.1fs 기준)' % (agg['aggregate_rps_whole_test'], maxdur))
    for k, v in agg['p95_ms_per_pod'].items():
        print('%s(ms) 파드별 min/median/max = %.1f / %.1f / %.1f ; 요청수 가중 평균(근사, 진짜 합산 분포 아님) %.1f' % (k, v['min'], v['median'], v['max'], v['req_weighted_mean_approx'] or 0))
    if 'generator_cpu' in agg:
        g = agg['generator_cpu']
        print('생성기 CPU: 표본 파드 %d, 파드 평균의 평균 %.0fm, 파드 평균 합 %.0fm, 어느 파드든 최대 %dm, CPU limit 90%% 이상 파드 %d' % (
            g['pods_sampled'], g['avg_m_per_pod_mean'], g['sum_of_pod_avg_m'], g['max_m_any_pod'], g['pods_at_cpu_limit']))
    for n, v in agg['per_node'].items():
        print('  노드 %s: 생성기 파드 %d, 생성기 평균 mCPU 합 %.0f, 노드 전체 최대 %s m (%s%%)' % (n, v['loadgen_pods'], v['loadgen_cpu_avg_sum_m'], v['node_cpu_max_m'], v['node_cpu_pct_max']))
    print()
    print('idx\tpod\tip\tnode\treqs\trps\t429\t429%\t5xx\tp95_ms\tp95_list_ms\tdropped\tcpu_avg_m\tcpu_max_m\tk6_exit')
    f = lambda x, fmt='%.1f': (fmt % x) if isinstance(x, (int, float)) else '-'
    for r in rows:
        print('\t'.join(str(x) for x in [r.get('idx'), r['pod'][-12:], r.get('ip'), r.get('node'), r.get('reqs', '-'), f(r.get('rps')), r.get('c429', '-'),
                                          f(r.get('r429_pct'), '%.2f'), r.get('c503', '-'), f(r.get('p95')), f(r.get('p95_list')), r.get('dropped', '-'),
                                          f(r.get('cpu_avg_m'), '%.0f'), r.get('cpu_max_m', '-'), r.get('k6_exit')]))
    if len(ok) != len(rows):
        print('\nWARN: summary 가 없는 파드 %d 개 — 로그 끝부분을 확인(OOMKilled/스케줄 실패/스크립트 오류)' % (len(rows) - len(ok)))
        sys.exit(1)


if __name__ == '__main__':
    main()
