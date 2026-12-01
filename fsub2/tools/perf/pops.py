# single-picture pops: a frame unlike both the one before and the one after, which are like each other
import numpy as np, sys
from PIL import Image
S='gl/'
names=['NEO CITY','BLUE DEEP','GOLD WIND','OLD PORT']
out=[]
for t in range(4):
    a=np.frombuffer(open(S+f't{t}.raw','rb').read(),dtype=np.uint8).reshape(-1,144,160,4)[:,:,:,0]
    g=a[:,48:128]                                   # the ground
    # pictures: runs of identical ground
    chg=[0]+[i for i in range(1,len(g)) if (g[i]!=g[i-1]).any()]
    pics=[g[i] for i in chg]
    d=lambda x,y:int((x!=y).sum())
    sc=[]
    for k in range(1,len(pics)-1):
        ab,bc,ac=d(pics[k-1],pics[k]),d(pics[k],pics[k+1]),d(pics[k-1],pics[k+1])
        sc.append((min(ab,bc)-ac,k,ab,bc,ac))
    sc.sort(reverse=True)
    print(names[t],'pictures',len(pics),'worst pops (excess px, picture, d(prev), d(next), d(prev,next)):',sc[:6])
    np.save(S+f'chg{t}.npy',np.array(chg))
    out.append((t,sc[:4],chg,a))
rows=[]
for t,top,chg,a in out:
    for s_,k,*_ in top[:3]:
        fr=[a[chg[j]] for j in (k-1,k,k+1)]
        rows.append(np.hstack(fr))
Image.fromarray(np.vstack(rows)).resize((480*2,144*len(rows)*2),Image.NEAREST).save(S+'pops.png')
