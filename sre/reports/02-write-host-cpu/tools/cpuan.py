import sys,glob,re,statistics as st
from datetime import datetime
d,t0,t1=sys.argv[1],int(sys.argv[2]),int(sys.argv[3])
h=[l.split() for l in open(d+'/host.txt')]
h=[(int(x[0]),*map(int,x[1:4])) for x in h if len(x)>=4 and all(v.isdigit() for v in x[1:4])]
w=[x for x in h if t0<=x[0]<=t1]
print('host samples',len(w),'user/sys/idle median',[st.median(x[i] for x in w) for i in (1,2,3)],'idle min/max',min(x[3] for x in w),max(x[3] for x in w))
ps=open(d+'/ps.txt').read().split('## ')[1:]
p=[(int(b.split()[0]),*map(int,re.findall(r'=(-?\d+)',b))) for b in ps if '=' in b]
p=[x for x in p if t0<=x[0]<=t1]
print('ps %% of one core: vm median %s other median %s'%(st.median(x[1] for x in p),st.median(x[2] for x in p)))
tot=0
for f in sorted(glob.glob(d+'/vm-*.txt')):
    r=[]
    for l in open(f):
        a=l.split()
        if len(a)>11 and a[1]=='cpu' and t0<=int(a[0])<=t1: r.append((int(a[0]),list(map(int,a[2:10])),float(a[12])))
    if len(r)<2: print(f,'no data');continue
    D=[y-x for x,y in zip(r[0][1],r[-1][1])];T=sum(D);dt=r[-1][0]-r[0][0]
    busy=(T-D[3]-D[4])/100/dt; tot+=busy
    print('%-14s n=%d busy cores %.2f idle%% %.1f iowait%% %.1f steal%% %.1f softirq%% %.1f load1 med %.1f'%(f.split('vm-')[1][:-4],len(r),busy,100*D[3]/T,100*D[4]/T,100*D[7]/T,100*D[6]/T,st.median(x[2] for x in r)))
print('sum of guest busy cores %.2f'%tot)
