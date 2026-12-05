#!/usr/bin/env python3
"""The original Game Boy's build: how near the frame between two pictures is to the truth.

usage: DMG=1 python3 tools/mid-dmg.py OUTDIR [TRACK]   (a run of a ROM built with ASFLAGS="-D PROF")
For every frame between two pictures: the scroll of each ground line on the screen against
the reference renderer's for the car's state one step on (wMidState), held and as slid.
"""
import json, os, pickle, sys
import numpy as np
os.environ['DMG']='1'
sys.path.insert(0,'tools')
from common import BUILD, D_END, D_TOP, chunk_levels, load_tracks
import road, roadgen, ref, gen_data
T=int(sys.argv[2]) if len(sys.argv)>2 else 0
ref.LEVELS = chunk_levels(load_tracks()[T])
pics = pickle.load(open(os.path.join(BUILD, f"road{T}_{roadgen.PIC_MAX}.pkl"),'rb'))[1]
st = json.load(open(sys.argv[1]+'/states.json'))
hold=[];adj=[];n=0
ds=[d for d in range(D_TOP,D_END) if not (d>gen_data.DMG_SPLIT and (d-gen_data.DMG_SPLIT)%2)]
bands={}
for i in range(200,len(st)-1):
    a,b=st[i],st[i+1]
    if a['fhi']!=st[i-1]['fhi'] and b['fhi']==a['fhi']:
        m=b['mid']; _,_,_,lines=ref.expect(dict(s=m[0],a=m[1],theta=m[2]<<8),pics)
        n+=1
        for r,(scy,scx) in enumerate(lines):
            d=ds[r]
            if scy in (gen_data.NONE_SCY[d], gen_data.FULL_SCY[d]): continue
            if a['front'][3*r]==scy and b['front'][3*r]==scy:
                e0=(a['front'][3*r+1]-scx+128)%256-128; e1=(b['front'][3*r+1]-scx+128)%256-128
                hold.append(abs(e0)); adj.append(abs(e1)); bands.setdefault((d-8)//20,[]).append((abs(e0),abs(e1)))
hold=np.array(hold);adj=np.array(adj)
print(n,'in-between frames,',len(hold),'lines')
for k,v in (('held',hold),('slid',adj)): print(k,'median',np.median(v),'mean',v.mean().round(2),'p90',np.percentile(v,90),'p99',np.percentile(v,99))
for k in sorted(bands): print('lines',8+20*k,'on: mean held, slid',np.array(bands[k]).mean(0).round(2))
