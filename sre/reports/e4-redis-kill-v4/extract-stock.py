import sys,re
ev,t0=sys.argv[1],int(sys.argv[2]); prev=None
for l in open(sys.argv[3]):
    p=l.rstrip('\n').split('\t')
    if len(p)<3: continue
    m=re.search(re.escape('stock:'+ev+':VIP=')+r'(-?\d+)',p[2]); v=m.group(1) if m else 'NA'
    k=(p[1],v)
    if k!=prev: print(f"T0{(int(p[0])-t0)/1000:+.1f}s master={p[1]} stock={v}"); prev=k
