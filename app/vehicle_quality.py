"""Constrained optimization of a small number of internal vertices with fixed boundary."""
from app.check_mesh import *
from numba import njit
from scipy.optimize import minimize
import shutil

@njit(cache=True)
def triple(a,b,c,d):
    x,y,z=a[0]-d[0],a[1]-d[1],a[2]-d[2]
    i,j,k=b[0]-d[0],b[1]-d[1],b[2]-d[2]
    l,m,n=c[0]-d[0],c[1]-d[1],c[2]-d[2]
    return x*(j*n-k*m)+y*(k*l-i*n)+z*(i*m-j*l)

@njit(cache=True)
def measure(p,off,ids,own,nbr,count,limit):
    faces=len(own)
    fc=np.zeros((faces,3))
    normal=np.zeros((faces,3))
    total=np.zeros(count)
    ref=np.zeros((count,3))
    for i in range(faces):
        h=off[i+1]-off[i]
        mid=np.zeros(3)
        for j in range(off[i],off[i+1]):mid+=p[ids[j]]
        mid/=h
        weight=0.
        for j in range(off[i],off[i+1]):
            a=p[ids[j]]
            b=p[ids[j+1 if j+1<off[i+1] else off[i]]]
            ar=np.cross(a-mid,b-mid)
            w=np.sqrt(ar@ar)
            normal[i]+=ar
            fc[i]+=w*(a+b+mid)
            weight+=w
        fc[i]/=(3*weight)
        for c in (own[i],nbr[i]):
            if c>=0:
                ref[c]+=fc[i];total[c]+=1
    for c in range(count):ref[c]/=total[c]
    centres=np.zeros((count,3))
    vol=np.zeros(count)
    for i in range(faces):
        for c in (own[i],nbr[i]):
            if c>=0:
                v=normal[i]@(fc[i]-ref[c])*(1. if c==own[i] else -1.)
                centres[c]+=v*(.75*fc[i]+.25*ref[c])
                vol[c]+=v
    for c in range(count):centres[c]/=vol[c]
    results=np.zeros((limit,6))
    for i in range(limit):
        a=centres[own[i]]
        b=centres[nbr[i]]
        vec=b-a
        dot=normal[i]@vec
        w=normal[i]@(fc[i]-a)/dot
        results[i,0]=np.arccos(min(1.,max(-1.,dot/np.sqrt((vec@vec)*(normal[i]@normal[i])))))*180/np.pi
        results[i,1]=min(w,1-w)
        results[i,2]=vol[own[i]]
        results[i,3]=vol[nbr[i]]
        s=off[i];h=off[i+1]-s
        best=-1.
        minfan=1.
        for q in range(h):
            u=p[ids[s+q]]
            v=p[ids[s+(q+1)%h]]
            prev=p[ids[s+(q+h-1)%h]]
            e1=u-prev
            e2=v-u
            if np.cross(e1,e2)@normal[i]<0:
                results[i,5]=max(results[i,5],.20-e1@e2/np.sqrt((e1@e1)*(e2@e2)))
            minfan=min(minfan,triple(u,v,fc[i],a),-triple(u,v,fc[i],b))
            lowest=1.
            for k in range(1,h-1):
                v=p[ids[s+(q+k)%h]]
                w=p[ids[s+(q+k+1)%h]]
                lowest=min(lowest,triple(u,v,w,a),-triple(u,v,w,b))
            best=max(best,lowest)
        results[i,4]=min(best,minfan)*1.e9
    return results

def adjust(poly,dst,bad):
    a=read(poly/'owner')[0];b=read(poly/'neighbour')[0];n=len(b)
    o,p=read(poly/'faces');ix=read(poly/'faces',off=p)[0];pts=read(poly/'points',True)[0].reshape((-1,3)).copy()
    wall=np.unique(ix[o[n]:])
    b=np.r_[b,np.full(len(a)-n,-1,'i4')]
    for j in bad:
        mov=np.setdiff1d(ix[o[j]:o[j+1]],wall)
        if not len(mov) or j>=n:raise ValueError('Only movable internal vertices')
        if len(mov)>=2:
            local=np.flatnonzero((a==a[j])|(b==a[j])|(a==b[j])|(b==b[j]))
            mov=np.setdiff1d(np.concatenate([ix[o[i]:o[i+1]] for i in local]),wall)
        involved=np.unique(np.searchsorted(o,np.flatnonzero(np.isin(ix,mov)),side='right')-1)
        centers=np.union1d(a[involved],b[involved])
        centers=centers[centers>=0]
        sample=np.flatnonzero((np.isin(a,centers)|np.isin(b,centers))&(b>=0))
        cells=np.union1d(a[sample],b[sample])
        focus=np.r_[sample,np.setdiff1d(np.flatnonzero(np.isin(a,cells)|np.isin(b,cells)),sample)]
        own=np.full(max(a.max(),b.max())+2,-1,'i4')
        own[cells]=np.arange(len(cells))
        h=np.r_[0,np.cumsum(o[focus+1]-o[focus])]
        ids=np.concatenate([ix[o[t]:o[t+1]] for t in focus])
        vertices,ids=np.unique(ids,return_inverse=True)
        pos=pts[vertices].copy()
        r=np.searchsorted(vertices,mov)
        org=pos[r].copy()
        args=(h,ids.ravel(),own[a[focus]],own[b[focus]],len(cells),len(sample))
        before=measure(pos,*args)
        print(j,'max before',before[:,0].max(),'target',before[sample==j,0],flush=True)
        def objective(dx):
            pos[r]=org+dx.reshape((-1,3))*.001
            z=measure(pos,*args)
            return 120*np.sum(z[:,5]**2)+np.sum(np.minimum(0,z[:,4]-.30)**2)+np.sum(np.maximum(0,z[:,0]-57.75)**2)+np.sum(np.minimum(0,z[:,1]-.051)**2)*1e5+.001*(dx@dx)
        sol=minimize(objective,np.zeros(3*len(mov)),method='L-BFGS-B',bounds=[(-1.75,1.75)]*(3*len(mov)),options={'maxiter':75,'ftol':1e-9})
        objective(sol.x)
        after=measure(pos,*args)
        print('max after',after[:,0].max(),'tet',after[:,4].min(),'orig',before[:,4].min(),sol.x,flush=True)
        if after[:,0].max()>58:raise ValueError('Non-orthogonality exceeds 58 degrees')
        pts[mov]=pos[r]
    dst.mkdir()
    for name in ('faces','owner','neighbour','boundary'):shutil.copyfile(poly/name,dst/name)
    raw=(poly/'points').read_bytes()
    offset=re.search(rb'\n\d+\n\(',raw).end()
    (dst/'points').write_bytes(raw[:offset]+pts.astype('<f8').tobytes()+raw[offset+pts.nbytes:])

def tune(loc):
    active=loc/'constant/polyMesh'
    poly=active
    text=(poly/'sets/meshQualityFaces').read_text()
    bad=np.fromstring(re.search(r'\n\d+\s*\(([\d\s]+)\)',text)[1],sep=' ',dtype='i4')
    if len(bad)>25:raise ValueError('Too many low-quality faces')
    dst=loc/'optimized'
    adjust(poly,dst,bad)
    backup=loc/'before_optimization'
    active.rename(backup)
    try:dst.rename(active)
    except BaseException:backup.rename(active);raise

