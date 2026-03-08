"""Independent face-plane diagnostics for v2412 DPInt32 binary polyMesh.
Reports how much of the extended concavity set has nearly coplanar subfaces.
Never changes OpenFOAM's verdict.
"""
import numpy as np
from pathlib import Path
import re

def read(path,real=False,off=0):
    raw=path.read_bytes()
    if b'LSB;label=32;scalar=64' not in raw[:1024]:
        raise ValueError("Unexpected arch")
    pat=re.compile(rb'\n(\d+)\n\(')
    m=pat.search(raw,off)
    a=np.frombuffer(raw,dtype='<f8' if real else '<i4',count=int(m[1])*(3 if real else 1),offset=m.end())
    return a,m.end()+a.nbytes

def inspect(case):
    src=Path(case)/'constant/polyMesh'
    sel=src/'sets/concaveCells'
    if not sel.exists():return {}
    ids=np.fromstring(sel.read_text().split('\n(\n')[1].split('\n)')[0],sep=' ',dtype='i4')
    owners=read(src/'owner')[0]; nbr=read(src/'neighbour')[0]
    offset,p=read(src/'faces')
    index=read(src/'faces',off=p)[0]
    pts=read(src/'points',True)[0].reshape((-1,3))
    if offset[-1]!=len(index) or len(offset)-1!=len(owners):raise ValueError("Face data size")
    table=np.full(max(owners.max(),nbr.max())+1,-1,dtype=np.int32)
    table[ids]=np.arange(len(ids))
    fo=np.where(table[owners]>=0)[0]; fn=np.where(table[nbr]>=0)[0]
    faces=np.r_[fo,fn]
    sign=np.where(np.arange(len(faces))<len(fo),1,-1)
    ci=table[np.r_[owners[fo],nbr[fn]]]
    fc=np.zeros((len(faces),3)); sn=np.zeros_like(fc)
    sizes=offset[faces+1]-offset[faces]
    for n in np.unique(sizes):
        sel=sizes==n
        t=pts[index[offset[faces[sel],None]+np.arange(n)]]
        c=t.mean(axis=1,keepdims=True)
        u=np.roll(t,-1,axis=1)
        norm=np.cross(t-c,u-c)
        areas=np.linalg.norm(norm,axis=2)
        fc[sel]=np.sum((t+u+c)*areas[:,:,None],axis=1)/(3*areas.sum(axis=1)[:,None])
        sn[sel]=norm.sum(axis=1)
    sn*=sign[:,None]/np.linalg.norm(sn,axis=1)[:,None]
    order=ci.argsort()
    starts=np.r_[0,np.bincount(ci).cumsum()]
    worst=np.full(len(ids),-1.)
    centroids=np.zeros((len(ids),3))
    for n in np.unique(np.diff(starts)):
        mask=np.diff(starts)==n
        idx=order[starts[:-1][mask,None]+np.arange(n)]
        p=fc[idx]
        centroids[mask]=p.mean(axis=1)
        v=p[:,None,:,:]-p[:,:,None,:]
        ratio=(v*sn[idx][:,:,None,:]).sum(axis=3)/np.maximum(np.linalg.norm(v,axis=3),1e-20)
        worst[mask]=np.max(ratio-np.eye(n)[None,:,:],axis=(1,2))
    return dict(flagged=len(ids),near_coplanar=int((np.abs(worst)<=1.e-6).sum()),
                positive_above_1e_6=int((worst>1.e-6).sum()),peak_cosine=float(worst.max()),
                worst_center_xyz_m=centroids[worst.argmax()].tolist())

if __name__=='__main__':
    import sys
    print(inspect(sys.argv[1]))
