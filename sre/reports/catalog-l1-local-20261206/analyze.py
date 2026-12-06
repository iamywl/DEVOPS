#!/usr/bin/env python3
"""Builds results.md/results.csv from raw/*: per step achieved RPS, p95/p99, error %, CPU (cgroup + docker stats)."""
import json, glob, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__))
RAW = sys.argv[1] if len(sys.argv) > 1 else "raw"
STEPS = sorted({os.path.basename(p).split(".")[0] for p in glob.glob(f"{HERE}/{RAW}/*/*.k6.json")}, key=lambda x: (x.split("-")[0], int(x.split("-")[1])))
rows = []
def cache(path):
    d = {}
    if os.path.exists(path):
        for l in open(path):
            m = re.match(r'catalog_cache_(l1_)?total\{result="(\w+)"\} ([\d.]+)', l.strip())
            if m: d[("l1" if m[1] else "") + m[2]] = float(m[3])
    return d
for agents in ("on", "off"):
    for label in ("before", "after"):
        base = f"{HERE}/{RAW}/{label}-agents-{agents}"
        for step in STEPS:
            kj = f"{base}/{step}.k6.json"
            if not os.path.exists(kj): continue
            m = json.load(open(kj))["metrics"]
            dur = m["http_req_duration{phase:step}"]
            reqs = m["http_reqs{phase:step}"]
            fails = m["http_req_failed{phase:step}"]
            dropped = m.get("dropped_iterations{phase:step}", {}).get("count", 0)
            cg = open(f"{base}/{step}.cgroup-cpu.txt").read()
            us = int(re.search(r"cpu_usec_delta=(\d+)", cg)[1]); wall = float(re.search(r"wall_s=([\d.]+)", cg)[1])
            cores = us / 1e6 / wall
            stats = [float(l.split("%")[0]) for l in open(f"{base}/{step}.docker-stats.txt") if "%" in l]
            b, a = cache(f"{base}/{step}.cache-before.txt"), cache(f"{base}/{step}.cache-after.txt")
            dlt = {k: a.get(k, 0) - b.get(k, 0) for k in set(a) | set(b)}
            rps = reqs["count"] / 30.0   # step phase is DUR=30 s (k6 "rate" would divide by the whole 40 s run)
            rows.append(dict(agents=agents, label=label, step=step, rps=rps, p95=dur["p(95)"], p99=dur["p(99)"],
                             avg=dur["avg"], err=fails["value"] * 100,
                             dropped=dropped, cores=cores, stats_avg=sum(stats) / len(stats) if stats else float("nan"),
                             cpu_ms_per_req=cores / rps * 1000 if rps else float("nan"),
                             redis_err=dlt.get("redis_error", 0), fallback=dlt.get("fallback", 0), miss=dlt.get("miss", 0),
                             hit=dlt.get("hit", 0), l1=dlt.get("l1hit", 0)))
hdr = "agents,version,step,target_rps,achieved_rps,dropped_iters,p95_ms,p99_ms,avg_ms,err_pct,cpu_cores_cgroup,cpu_pct_docker_stats_avg,cpu_ms_per_req,cache_hit,cache_l1_subset,cache_miss,redis_err,fallback"
csv = [hdr]
for r in rows:
    tgt = int(r["step"].split("-")[1])
    csv.append(",".join(map(str, [r["agents"], r["label"], r["step"], tgt, f'{r["rps"]:.1f}', int(r["dropped"]), f'{r["p95"]:.2f}', f'{r["p99"]:.2f}', f'{r["avg"]:.2f}',
        f'{r["err"]:.3f}', f'{r["cores"]:.3f}', f'{r["stats_avg"]:.1f}', f'{r["cpu_ms_per_req"]:.3f}', int(r["hit"]), int(r["l1"]), int(r["miss"]), int(r["redis_err"]), int(r["fallback"])])))
open(f"{HERE}/results-{RAW}.csv", "w").write("\n".join(csv) + "\n")
out = []
for agents in ("on", "off"):
    out.append(f"\n### javaagents = {agents}\n")
    out.append("| step | version | achieved RPS | dropped | p95 ms | p99 ms | err % | CPU cores (cgroup) | docker stats CPU % (avg) | CPU ms/req | L1 share of hits |")
    out.append("|---|---|--:|--:|--:|--:|--:|--:|--:|--:|--:|")
    for step in STEPS:
        for label in ("before", "after"):
            for r in rows:
                if r["agents"] == agents and r["step"] == step and r["label"] == label:
                    share = f'{r["l1"] / r["hit"] * 100:.0f}%' if r["hit"] else "-"
                    out.append(f'| {step} | {label} | {r["rps"]:.0f} | {int(r["dropped"])} | {r["p95"]:.2f} | {r["p99"]:.2f} | {r["err"]:.2f} | {r["cores"]:.2f} | {r["stats_avg"]:.0f} | {r["cpu_ms_per_req"]:.2f} | {share} |')
open(f"{HERE}/results-{RAW}.md", "w").write("\n".join(out) + "\n")
print("\n".join(out))
