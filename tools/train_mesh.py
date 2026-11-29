"""Optimize internal polyMesh vertices against face-plane and determinant constraints.
All candidates must pass stock OpenFOAM checkMesh afterwards. No solver criteria modified.
"""
import re,sys,os
from pathlib import Path
import numpy as np
from mesh_audit import read
import torch
torch.set_num_threads(3)
DEV='cuda' if torch.cuda.is_available() else 'cpu'
def selected(src,name):
    path=src/'sets'/name
    if not path.is_file():return np.array([],dtype=np.int32)
    m=re.search(r'\n(\d+)\s*\(([\d\s]+)\)',path.read_text())
    ids=np.fromstring(m[2],sep=' ',dtype='i4')
    if len(ids)!=int(m[1]):raise ValueError(name)
    return ids

def fit(src,fixed=False):
    own=read(src/'owner')[0]; nbr=read(src/'neighbour')[0]
    off,start=read(src/'faces')
    indices=read(src/'faces',off=start)[0];points=read(src/'points',True)[0].reshape((-1,3)).copy()
    boundary=np.unique(indices[off[len(nbr)]:])
    ids=np.union1d(selected(src,'concaveCells'),selected(src,'underdeterminedCells'))
    if not len(ids):return
    lookup=np.full(max(own.max(),nbr.max())+1,-1,'i4')
    lookup[ids]=np.arange(len(ids))
    a=np.where(lookup[own]>=0)[0];b=np.where(lookup[nbr]>=0)[0]
    fi=np.r_[a,b]
    f,inv=np.unique(fi,return_inverse=True);inv=inv.reshape(-1)
    group=lookup[np.r_[own[a],nbr[b]]]
    order=group.argsort()
    n=np.bincount(group);ix=np.r_[0,n.cumsum()]
    cols=np.arange(n.max())
    adj=np.zeros((len(ids),n.max()),dtype=np.int32)
    sign=np.zeros_like(adj,dtype=float)
    mask=cols<n[:,None]
    v=order[(ix[:-1,None]+cols)[mask]]
    adj[mask]=inv[v]
    sign[mask]=np.where(v<len(a),1.,-1.)
    internal=mask&(f[adj]<len(nbr))
    if np.any(internal.sum(1)<3):raise ValueError("underconnected cell")
    size=np.diff(off)[f]
    count=size.sum()
    face=np.repeat(np.arange(len(f)),size)
    first=np.repeat(size.cumsum()-size,size)
    flat=indices[off[f[face]]+np.arange(count)-first]
    end=np.arange(count)+1
    end[size.cumsum()-1]=np.r_[0,size.cumsum()[:-1]]
    move,vv=np.unique(flat,return_inverse=True)
    vv=vv.reshape(-1)
    length=np.linalg.norm(points[flat]-points[flat[end]],axis=1)
    scale=np.full(len(move),1e9);np.minimum.at(scale,vv,length);np.minimum.at(scale,vv[end],length)
    wall=np.isin(move,boundary)
    limit=np.minimum(.006,scale*.22)
    scale[wall]=np.minimum(.25*scale[wall],.007)
    domain=(np.abs(points[move,2])<1e-7)|(np.abs(points[move,1])>5)|(points[move,2]>6)|(np.abs(points[move,0])>10)
    scale[domain&wall]=0
    if fixed:scale[wall]=0
    factor0=np.where(wall,limit,.28*np.maximum(scale,.00001))
    print('cells',len(ids),'faces',len(f),'points',len(move),'maxN',n.max(),'device',DEV,flush=True)
    def fl(x):return torch.as_tensor(x,dtype=torch.float64,device=DEV)
    def integer(x):return torch.as_tensor(x,dtype=torch.long,device=DEV)
    start=fl(points[move]);scale=fl(scale[:,None])
    vv,ee,face,adj=map(integer,[vv,vv[end],face,adj])
    sign=fl(sign);inter=fl(internal)
    ncols=sign.shape[1]
    factor=fl(size[:,None])
    def face_sum(x):
        out=torch.zeros((len(f),x.shape[1]),device=DEV,dtype=x.dtype)
        return out.index_add_(0,face,x)
    cap=fl(factor0[:,None])
    def delta(z):return z*scale/torch.maximum(fl(1.),torch.linalg.vector_norm(z*scale,dim=-1,keepdim=True)/cap)
    def calc(z):
        p=start+delta(z)
        x=p[vv];y=p[ee];mid=(face_sum(x)/factor)[face]
        normals=torch.linalg.cross(x-mid,y-mid)
        areas=torch.linalg.vector_norm(normals,dim=1,keepdim=True)
        s=face_sum(normals)*.5
        center=face_sum((x+y+mid)*areas)/(3*face_sum(areas))
        return center[adj],s[adj]*sign[:,:,None]
    def norm(x):return torch.linalg.vector_norm(x,dim=-1).clamp_min(1e-18)
    def determ(s):
        s=s*inter[:,:,None]
        avg=norm(s).sum(1)/inter.sum(1)
        a=s.transpose(1,2).bmm(s)/avg[:,None,None].square()
        return (a[:,0]*torch.linalg.cross(a[:,1],a[:,2])).sum(1)*.125
    with torch.no_grad():
        c,s=calc(start*0)
        ri,rj=np.where(~np.eye(ncols,dtype=bool))
        pairs=(sign[:,ri]!=0)&(sign[:,rj]!=0)
        r,t=torch.where(pairs)
        i=integer(ri)[t];j=integer(rj)[t]
        gap=c[r,j]-c[r,i]
        prod=((s[r,i]*gap).sum(1)/norm(s[r,i])/norm(gap))
        keep=prod>-.22
        r,i,j=r[keep],i[keep],j[keep]
    z=torch.zeros_like(start,requires_grad=True)
    opt=torch.optim.LBFGS([z],max_iter=35,lr=0.6,tolerance_grad=1.e-11,tolerance_change=1.e-16,
        history_size=10,line_search_fn='strong_wolfe')
    def stats():
        c,s=calc(z)
        gap=c[r,j]-c[r,i];normal=s[r,i]
        d=(normal*gap).sum(1)/norm(normal)/norm(gap)
        det=determ(s)
        return d,det
    def fun():
        opt.zero_grad()
        d,det=stats()
        cost=torch.relu(d+.004).square().sum()+.02*torch.relu(torch.log(.0018/det.clamp_min(1.e-16))).square().sum()+.00002*z.square().sum()
        cost.backward()
        return cost
    for step in range(5):
        with torch.no_grad():
            d,det=stats()
            bad=((d>=-1.e-6).sum()+(det<.001).sum()).item()
            print('iteration',step,'bad',bad,'worst',float(d.max()) if d.numel() else None,'minDet',float(det.min()),'maxMotion',float(norm(z).max()),flush=True)
        if not bad or step==4:break
        opt.step(fun)
    points[move]=(start+delta(z.detach())).cpu().numpy()
    if not np.isfinite(points).all():raise ValueError('nonfinite geometry')
    file=src/'points'
    raw=file.read_bytes();at=re.search(rb'\n\d+\n\(',raw).end()
    tmp=src/'points.tmp'
    tmp.write_bytes(raw[:at]+points.astype('<f8').tobytes()+raw[at+points.nbytes:])
    tmp.replace(file)


def heal(src,dst):
    # Remove trapped edge pockets at the tyre contact/wheel-arch. Retain neighbouring wall identifiers.
    import shutil
    a=read(src/'owner')[0];b=read(src/'neighbour')[0];n=len(b)
    off,pos=read(src/'faces');idx=read(src/'faces',off=pos)[0]
    p=read(src/'points',True)[0].reshape(-1,3)
    nc=max(a.max(),b.max())+1
    bd=(src/'boundary').read_text()
    sizes=[int(i) for i in re.findall(r'nFaces\s+(\d+)',bd)]
    patches=np.repeat(np.arange(len(sizes)),sizes)
    if len(sizes)!=9 or len(patches)!=len(a)-n:raise ValueError('patches')
    bad=np.zeros(nc,bool);bad[selected(src,'underdeterminedCells')]=True
    for problem in ('lowQualityTetFaces','lowWeightFaces','skewFaces','nonOrthoFaces'):
        faces=selected(src,problem)
        bad[a[faces]]=True
        bad[b[faces[faces<n]]]=True
    wall=np.full(nc,-1,dtype='i4')
    np.maximum.at(wall,a[n:],patches)
    for _ in range(60):
        inside=~bad[a[:n]]&~bad[b]
        uses=np.bincount(np.r_[a[:n][inside],b[inside]],minlength=nc)
        more=np.where((uses<3)&~bad)[0]
        if not len(more):break
        bad[more]=True
    if bad.sum()>nc*.002:raise ValueError('excess dead end cells')
    exposed=np.where(bad[a[:n]]^bad[b])[0]
    dead=np.where(bad[a[exposed]],a[exposed],b[exposed])
    if len(dead) and wall[dead].min()<4:raise ValueError('Not a body or wheel boundary')
    external=np.where(~bad[a[n:]])[0]
    w=np.r_[wall[dead],patches[external]]
    ext=np.r_[exposed,n+external][np.argsort(w,kind='stable')]
    lengths=np.bincount(w,minlength=9)
    order=np.r_[np.flatnonzero(inside),ext]
    first=bad[a[order]]
    remap=np.cumsum(~bad)-1
    own=a[order].copy()
    own[first]=b[order[first]]
    own=remap[own];nei=remap[b[inside]]
    nums=np.diff(off)[order]
    ix=np.r_[0,np.cumsum(nums)]
    rows=np.repeat(np.arange(len(order)),nums)
    k=np.arange(ix[-1])-ix[rows]
    flat=idx[off[order[rows]]+np.where(first[rows],nums[rows]-1-k,k)]
    used,lookup=np.unique(flat,return_inverse=True)
    offset=len(nei)
    li=iter(lengths);st=iter(np.r_[offset,offset+np.cumsum(lengths)])
    bd=re.sub(r'(nFaces\s+)(\d+)',lambda m:m[1]+str(next(li)),bd)
    bd=re.sub(r'(startFace\s+)(\d+)',lambda m:m[1]+str(next(st)),bd)
    dst.mkdir(parents=True,exist_ok=False)
    (dst/'boundary').write_text(bd,encoding='ascii',newline='\n')
    for key,arrays in [('points',[p[used]]),('owner',[own]),('neighbour',[nei]),('faces',[ix,lookup.reshape(-1)])]:
        raw=(src/key).read_bytes();header=re.sub(rb'    note\s+.*?;\n',b'',raw[:re.search(rb'\n\d+\n\(',raw).start()])
        with (dst/key).open('wb') as out:
            out.write(header)
            for v in arrays:
                out.write(('\n%d\n('%len(v)).encode()+v.astype('<f8' if key=='points' else '<i4',copy=False).tobytes()+b')')
            out.write(b'\n')
    print('Removed',int(bad.sum()),'of',nc,'isolated wall pockets',flush=True)

if __name__=='__main__':
    base=Path(r'\\wsl.localhost\AeroUbuntu\home\aero\aero-p6')
    if not re.fullmatch('[a-zA-Z0-9_-]{1,60}',sys.argv[1]):raise ValueError('case')
    root=base/sys.argv[1]
    if (root/'processor0').exists() or (root/'log.simpleFoam').exists():raise ValueError('already used')
    if sys.argv[2:]==['heal']:heal(root/'constant/polyMesh',root/'healed')
    else:fit(root/'constant/polyMesh')
