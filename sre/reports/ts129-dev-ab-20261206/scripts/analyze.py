#!/usr/bin/env python3
import sys, re, json, os
def cpu(f):
    d={}
    for l in open(f):
        k,v=l.split(); d[k]=int(v)
    return d
def reqs(f):
    cnt=0.0; bad=0.0; b={}
    for l in open(f):
        if l.startswith('http_server_requests_seconds_count') and 'uri="/actuator' not in l and 'actuator' not in l:
            v=float(l.rsplit(' ',1)[1]); cnt+=v
            m=re.search(r'status="(\d+)"',l)
            if m and int(m.group(1))>=400: bad+=v
        elif l.startswith('http_server_requests_seconds_bucket') and 'actuator' not in l:
            m=re.search(r'le="([^"]+)"',l)
            if m: b[m.group(1)]=b.get(m.group(1),0)+float(l.rsplit(' ',1)[1])
    return cnt,bad,b
def p95(b0,b1):
    if not b1: return None
    items=sorted(((float('inf') if k=='+Inf' else float(k)),b1[k]-b0.get(k,0)) for k in b1)
    tot=items[-1][1]
    if tot<=0: return None
    tgt=0.95*tot; pc=0; pl=0
    for le,c in items:
        if c>=tgt:
            if le==float('inf'): return pl*1000
            return (pl+(le-pl)*((tgt-pc)/(c-pc) if c>pc else 1))*1000
        pl,pc=le,c
def run(d):
    B=d+'/before'; A=d+'/after'; r={}
    t=lambda s:[float(x) for x in open(s+'/epoch.txt').read().split()]
    dt=(t(A)[0]+t(A)[1])/2-(t(B)[0]+t(B)[1])/2
    r['window_s']=round(dt,1)
    for name,cf,mf in (('catalog','cpu-catalog.txt','metrics-catalog.txt'),('gateway','cpu-gateway-jvm.txt','metrics-gateway.txt')):
        c0,c1=cpu(B+'/'+cf),cpu(A+'/'+cf); n0,bad0,b0=reqs(B+'/'+mf); n1,bad1,b1=reqs(A+'/'+mf)
        dn=n1-n0; du=c1['usage_usec']-c0['usage_usec']
        r[name]={'cpu_ms_per_req':round(du/1000/dn,3) if dn>0 else None,'cores':round(du/1e6/dt,3),'rps':round(dn/dt,1),'reqs':dn,
                 'err_pct':round(100*(bad1-bad0)/dn,2) if dn>0 else None,'p95_ms_server':(round(p95(b0,b1),1) if p95(b0,b1) is not None else None),
                 'nr_throttled':c1['nr_throttled']-c0['nr_throttled'],'nr_periods':c1['nr_periods']-c0['nr_periods'],'throttled_ms':(c1['throttled_usec']-c0['throttled_usec'])//1000,
                 'user_ms_per_req':round((c1['user_usec']-c0['user_usec'])/1000/dn,3) if dn>0 else None,'sys_ms_per_req':round((c1['system_usec']-c0['system_usec'])/1000/dn,3) if dn>0 else None}
        if name=='gateway':
            g0,g1=cpu(B+'/cpu-nginx.txt'),cpu(A+'/cpu-nginx.txt'); du=g1['usage_usec']-g0['usage_usec']
            r['nginx']={'cpu_ms_per_req':round(du/1000/dn,3) if dn>0 else None,'cores':round(du/1e6/dt,3),'nr_throttled':g1['nr_throttled']-g0['nr_throttled'],'nr_periods':g1['nr_periods']-g0['nr_periods']}
    json.dump(r,open(d+'/result.json','w'),indent=1); print(json.dumps(r))
run(sys.argv[1].rstrip('/'))
