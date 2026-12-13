"""Rank orthogonal orientations by proportions and four-wheel contact evidence."""
import json
import sys
from pathlib import Path
import numpy as np
from app.vehicle_shape import read,orient

def rank(vertices,opt):
    pts=vertices[::max(1,len(vertices)//250000)]
    bounds=np.ptp(vertices,axis=0)
    if min(bounds)<=0:raise ValueError('无法识别退化模型')
    axes=[s+a for a in 'XYZ' for s in '-+']
    result=[]
    l,w,h=[opt[k+'_mm'] for k in ['length','width','height']]
    wb=opt['wheelbase_mm']
    for front in axes:
        for up in axes:
            if up[1]==front[1]:continue
            v=orient(pts,up,front)
            span=np.ptp(v,axis=0)
            if min(span)<=0:continue
            scale=l/span[0]
            dims=span*scale
            score=abs(dims[1]/w-1)+abs(dims[2]/h-1)
            x,y,z=((v-v.min(0))*scale).T
            y-=dims[1]/2
            contacts=[]
            for axle,track in [(opt['overhang_mm'],opt['front_track_mm']),(opt['overhang_mm']+wb,opt['rear_track_mm'])]:
                for side in (-1,1):
                    band=(abs(x-axle)<150)&(abs(y-side*track/2)<130)
                    level=float(z[band].min()) if band.any() else None
                    contacts.append(None if level is None else round(level,1))
                    score+=min(1,level/150) if level is not None else 1
                    near=(abs(x-axle)<360)&(abs(y-side*track/2)<145)&(z<65)
                    if near.any():
                        center=(x[near].min()+x[near].max())/2
                        score+=abs(float(center)-axle)/340
            result.append(dict(front=front,up=up,score=round(float(score),4),contacts=contacts,
                               dimensions_mm=dims.round(1).tolist(),scale_mm=round(float(scale),7)))
    result.sort(key=lambda r:r['score'])
    if not result:raise ValueError('没有有效的朝向')
    return dict(choices=result[:4],ambiguous=len(result)>1 and result[1]['score']-result[0]['score']<.12)

if __name__=='__main__':
    v,_=read(Path(sys.argv[1]))
    print(json.dumps(rank(v,json.load(sys.stdin)),allow_nan=False))
