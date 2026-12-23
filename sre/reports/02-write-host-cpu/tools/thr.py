import os,time,sys,re,collections
def snap():
    r={}
    for p in os.listdir('/proc'):
        if not p.isdigit(): continue
        try:
            cg=open('/proc/%s/cgroup'%p).read(); m=re.search(r'pod([0-9a-f_]{36})',cg); pod=m.group(1).replace('_','-') if m else 'host'
            for t in os.listdir('/proc/%s/task'%p):
                s=open('/proc/%s/task/%s/stat'%(p,t)).read(); c=s[s.index('(')+1:s.rindex(')')]; f=s[s.rindex(')')+2:].split()
                r[(p,t)]=(pod,c,int(f[11]),int(f[12]))
        except (OSError,ValueError): pass
    return r
d=int(sys.argv[1]); st0=open('/proc/stat').read(); a=snap(); t0=time.time(); time.sleep(d); b=snap(); dt=time.time()-t0; st1=open('/proc/stat').read()
c=collections.defaultdict(lambda:[0,0])
for k,v in b.items():
    o=a.get(k,(0,0,0,0)); g=(v[0],re.sub(r'\d+','N',v[1])); c[g][0]+=v[2]-o[2]; c[g][1]+=v[3]-o[3]
f=lambda s,n:int(re.search(r'^%s (\d+)'%n,s,re.M).group(1))
x,y=[list(map(int,s.split('\n')[0].split()[1:9])) for s in (st0,st1)]
print('#stat','cores user %.2f sys %.2f irq+soft %.2f'%tuple(v/100/dt for v in (y[0]-x[0],y[2]-x[2],y[5]+y[6]-x[5]-x[6])),'ctxt/s %d'%((f(st1,'ctxt')-f(st0,'ctxt'))/dt))
for g,v in c.items():
    if sum(v)/100/dt>=.004: print('%s\t%s\t%.4f\t%.4f'%(g[0],g[1],v[0]/100/dt,v[1]/100/dt))
