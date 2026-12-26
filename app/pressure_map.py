"""Project B onto nearby, similarly oriented triangles of A. No CFD or field extrapolation."""
import numpy as np
import trimesh,json,sys,base64
from scipy.spatial import cKDTree
MAX_M=.015
COS=.80

def surface(w):
    def arr(k,d):return np.frombuffer(base64.b64decode(w[k],validate=True),dtype=d)
    x=arr('x','<i2').reshape(-1,3)/10000.
    t=arr('i','<u4').reshape(-1,3)
    cp=arr('cp','<f4')
    if len(cp)!=len(x) or t.max()>=len(x) or not np.isfinite(cp).all():raise ValueError('壁面数据不完整')
    tri=x[t]
    n=np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0])
    a=np.linalg.norm(n,axis=1)*.5
    normals=np.zeros_like(x)
    for k in range(3):np.add.at(normals,t[:,k],n)
    normals/=np.maximum(1e-15,np.linalg.norm(normals,axis=1,keepdims=True))
    return x,t,cp,tri,a,normals

def project(a,b,q,export=None):
    x,t,p,tri,area,n=surface(a)
    y,u,r,other,weight,m=surface(b)
    idx=np.flatnonzero(area>1e-12)
    tree=cKDTree(tri[idx].mean(axis=1))
    d=np.full(len(y),np.inf)
    beyond=np.zeros(len(y),dtype=bool);misaligned=beyond.copy()
    diff=np.full(len(y),np.nan,dtype='<f4')
    if export:
        index=np.full((len(y),3),-1,dtype='<i4')
        factors=np.zeros((len(y),3),dtype='<f8')
    # Identical meshes need no search. Match by geometry, never by vertex count alone.
    if np.array_equal(x,y) and np.array_equal(t,u):
        d[:]=0;diff[:]=r-p
        if export:index[:]=np.arange(len(y))[:,None];factors[:,0]=1
    else:
        k=min(8,len(idx))
        faces=trimesh.triangles.normals(tri[idx])[0]
        for i in range(0,len(y),4096):
            pts=y[i:i+4096]
            ids=tree.query(pts,k=k)[1].reshape(-1,k)
            chosen=tri[idx[ids.ravel()]]
            close=trimesh.triangles.closest_point(chosen,np.repeat(pts,k,axis=0)).reshape(-1,k,3)
            dist=np.linalg.norm(close-pts[:,None],axis=2)
            dist[np.einsum('ijk,ik->ij',faces[ids],m[i:i+len(pts)])<COS]=np.inf
            nearest_d=dist.min(axis=1)
            misaligned[i:i+len(pts)]=~np.isfinite(nearest_d)
            beyond[i:i+len(pts)]=np.isfinite(nearest_d)&(nearest_d>MAX_M)
            ok=np.flatnonzero(nearest_d<=MAX_M)
            if not len(ok):continue
            nearest=dist[ok].argmin(axis=1)
            ref=idx[ids[ok,nearest]]
            bary=trimesh.triangles.points_to_barycentric(tri[ref],close[ok,nearest])
            if export:
                index[i+ok]=t[ref]
                factors[i+ok]=bary
            d[i+ok]=dist[ok,nearest]
            diff[i+ok]=r[i+ok]-np.einsum('ij,ij->i',p[t[ref]],bary)
    if export:np.savez(export,index=index,weights=factors,reference=p,candidate=r)
    centers=other.mean(axis=1)
    zone=(centers[:,0]-y[:,0].min())/np.ptp(y[:,0])
    val=diff[u].mean(axis=1)
    matched=np.isfinite(val)&(weight>0)
    def stats(mask):
        ok=matched&mask
        total=weight[mask].sum();kept=weight[ok].sum()
        mean=float(np.average(val[ok],weights=weight[ok])) if kept else None
        off_angle=mask&(weight>0)&misaligned[u].any(axis=1)
        off_dist=mask&(weight>0)&~off_angle&beyond[u].any(axis=1)
        return dict(unmatched_m2=float(total-kept),normal_excluded_m2=float(weight[off_angle].sum()),
                    distance_excluded_m2=float(weight[off_dist].sum()),area_m2=float(total),matched_m2=float(kept),coverage=float(kept/total) if total else 0.,
                    mean_dcp=mean,mean_dp_Pa=mean*q if kept else None,
                    mean_abs_dcp=float(np.average(abs(val[ok]),weights=weight[ok])) if kept else None)
    regions={k:stats(mask) for k,mask in [('整车',zone>=0),('前段',zone<1/3),('中段',(zone>=1/3)&(zone<2/3)),
        ('后段',zone>=2/3),('近地表面',centers[:,2]<.30)]}
    return dict(regions=regions,vertices=len(y),matched_vertices=int(np.isfinite(diff).sum()),
        median_distance_mm=float(np.median(d[np.isfinite(diff)])*1000) if np.isfinite(d).any() else None,
        distance_limit_mm=MAX_M*1000,normal_cosine=COS,field=base64.b64encode(diff.tobytes()).decode())

if __name__=='__main__':
    with open(sys.argv[1],encoding='utf8') as f:args=json.load(f)
    print(json.dumps(project(**args,export=sys.argv[1]+'.npz' if '--plan' in sys.argv else None),allow_nan=False))
