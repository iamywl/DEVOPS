import sys,re,collections
o=sys.argv[1]; uid={l.split('\t')[0]:l.strip().split('\t')[1:] for l in open(o+'/pods-uid.tsv')}
svc=collections.Counter(); th=collections.Counter(); sysc=collections.Counter()
for n in ('prod-w1','prod-w2','prod-w3'):
    for l in open(o+'/thr-%s.txt'%n):
        if l[0]=='#': print(n,l.strip()); continue
        p,c,u,s=l.rstrip('\n').split('\t'); u,s=float(u),float(s); ns=uid.get(p,['host' if p=='host' else '?','host' if p=='host' else p[:8]])
        name=re.sub(r'(-[0-9a-f]{7,10})?-[a-z0-9]{5}$|-\d+$','',ns[1]); svc[name]+=u+s; sysc[name]+=s; th[(name,c)]+=u+s
print('total %.2f'%sum(svc.values()))
for k,v in svc.most_common(14):
    print('%-28s %.2f cores (sys %.2f)  '%(k,v,sysc[k])+', '.join('%s %.2f'%(c,w) for (a,c),w in th.most_common() if a==k and w>=.03)[:420])
