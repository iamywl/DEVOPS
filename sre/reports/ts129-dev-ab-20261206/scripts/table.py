#!/usr/bin/env python3
import json,re
rows=[]
for v in ['V0a','V0b','V0c','V1','V2','V3','V5','V6']:
    r=json.load(open(f'{v}/result.json')); a=open(f'{v}/loadgen-raw/aggregate.txt').read()
    k6p95=re.search(r'p95\(ms\).*요청수 가중 평균\(근사, 진짜 합산 분포 아님\) ([\d.]+)',a).group(1)
    tot=re.search(r'합계: 요청 (\d+)\s+200\(조회\) (\d+)\s+429 (\d+).*?5xx/503 (\d+) \(([\d.]+)%\)',a)
    rs=open(f'{v}/restarts.txt').read().count('restarts=0')
    rows.append((v,r,k6p95,tot.group(5),rs))
    c,g,n=r['catalog'],r['gateway'],r['nginx']
    print(f"{v}\t{c['cpu_ms_per_req']}\t{g['cpu_ms_per_req']}\t{n['cpu_ms_per_req']}\t{g['rps']}\t{g['p95_ms_server']}\t{k6p95}\t{g['err_pct']}\t{tot.group(5)}\t{c['nr_throttled']}/{c['nr_periods']}\t{g['nr_throttled']}/{g['nr_periods']}\t{n['nr_throttled']}\t{c['cores']}\t{g['cores']}\t{n['cores']}\trestarts_ok={rs}")
