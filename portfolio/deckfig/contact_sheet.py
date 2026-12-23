import sys,glob
from PIL import Image
d,out,cols=sys.argv[1],sys.argv[2],int(sys.argv[3]); pick=[int(x) for x in sys.argv[4].split(',')] if len(sys.argv)>4 else None
f=sorted(glob.glob(d+'/p-*.png')); f=[f[i-1] for i in pick] if pick else f
W=1920//cols; H=W*9//16; per=cols*4
for k in range(0,len(f),per):
    b=f[k:k+per]; o=Image.new('RGB',(W*cols+8*(cols-1),(H+8)*-(-len(b)//cols)),'black')
    for i,x in enumerate(b): o.paste(Image.open(x).convert('RGB').resize((W,H)),((i%cols)*(W+8),(i//cols)*(H+8)))
    o.save(f'{out}{k//per}.png')
print(-(-len(f)//per))
