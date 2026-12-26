"""Read existing, verified part meshes. Check ground and moving wheel envelopes at integration times."""
from functools import lru_cache
import math,re
import numpy as np
from app.store import ASSEMBLIES,decode,sha,instance_keys
from app.gpu_post import LOCK,budget

@lru_cache(maxsize=32)
def vertices(aid,key,checksum):
    path=ASSEMBLIES/aid/(key+'.stl')
    if not path.is_file() or sha(path)!=checksum:raise ValueError('零件 STL 缺失或版本不符')
    tri=np.memmap(path,mode='r',dtype=[('n','<3f4'),('t','<f4',(3,3)),('flag','<u2')],offset=84)['t']
    return subdivide(tri)

def subdivide(tri):
    if not len(tri) or len(tri)>500000 or not np.isfinite(tri).all():raise ValueError('三角面数据无效或超出预览限制')
    # Bisect long edges of skinny triangles as well as wide faces.
    pts=[tri.reshape(-1,3)]
    for _ in range(18):
        if len(tri)>60000:break
        lengths=((tri-np.roll(tri,-1,axis=1))**2).sum(axis=2)
        i=np.where(lengths.max(axis=1)>.035**2)[0]
        if not len(i):break
        j=lengths[i].argmax(axis=1)
        a,b,c=(tri[i,(j+k)%3] for k in range(3))
        m=(a+b)*.5;pts.append(m)
        tri=np.concatenate((np.stack([a,m,c],1),np.stack([m,b,c],1)))
    x=np.unique(np.vstack(pts),axis=0)
    if len(x)>16000:raise ValueError('零件超出实时净空预算')
    return x.astype(float)

def surfaces(p,body,live=None):
    geometry={'body': np.column_stack((body.T,np.zeros((body.shape[1],2))))}
    missing=[]
    if not p['parts']:return geometry,missing
    aid=p.get('assembly_id')
    if live is None:
        if not aid or not re.fullmatch(r'asm-[a-f0-9]{16}',aid):return geometry,list(p['parts'])
        from app.speed import car_spec
        try:
            check=decode(ASSEMBLIES/aid/'checks.json')
            if check['assembly_id']!=aid or check['source_body']!=car_spec(p['vehicle_id'])[1]['stl_sha256']['body']:
                raise ValueError('源车身不一致')
        except (OSError,KeyError,ValueError):return geometry,list(p['parts'])
    for key in instance_keys(p['parts']):
        try:
            xyz=live[key] if live is not None else vertices(aid,key,check['parts'][key]['stl_sha256'])
            dx=np.zeros(len(xyz));dz=dx.copy()
            w=p['wings'].get(key)
            if w and w['valid_small_deflection']:
                y=xyz[:,1]*1000
                h=np.clip((xyz[:,2]-xyz[:,2].min())/(.001*w['height_mm']+.025),0,1)
                dz=h*np.interp(y,np.linspace(-.5,.5,65)*w['span_mm'],w['z_mm'])*.001
                dx=h*h*(3-h)*.5*np.interp(y,np.array([-.5,.5])*w['spacing_mm'],w['support_x_mm'])*.001
            geometry[key]=np.column_stack((xyz,dx,dz))
        except (OSError,KeyError,ValueError):missing.append(key)
    return geometry,missing

# Columns of state are heave, pitch, roll, four hub displacements, crest x, wing load ratio.
def cpu(x,state,cg,amp,left,wheels,point=False):
    data=[];part=wheels is not None
    xx,yy,zz,dx,dz=x.T
    width=max(1,min(128,120000//len(x)))
    for start in range(0,len(state),width):
        s=state[start:start+width]
        h,p,r=s[:,0:1],s[:,1:2],s[:,2:3]
        scale=s[:,8:9]
        X=xx+p*zz+scale*dx
        Y=yy+r*zz
        Z=zz-h-(xx-cg)*p-yy*r-scale*dz
        if amp:
            q=np.clip((X-s[:,7:8])/.95,-1.,1.)
            ground=Z-amp*.5*(1+np.cos(math.pi*q))*((Y<0) if left else 1)
        else:ground=Z
        out=np.column_stack([ground.min(axis=1),np.full(len(s),np.inf)])
        if point:
            at=int(ground.argmin())
            pos=lambda j:[float(a[0,j]) for a in (X,Y,Z)]
            markers=[pos(at),None];wheel=None
        if part:
            for j,(a,b,c,radius,half) in enumerate(wheels):
                u=np.sqrt((X-a)**2+(Z-c+s[:,3+j:4+j])**2)-radius
                v=abs(Y-b)-half*.5
                signed=np.sqrt(np.maximum(0,u)**2+np.maximum(0,v)**2)+np.minimum(0,np.maximum(u,v))
                nearest=signed.min(axis=1)
                if point and nearest[0]<out[0,1]:
                    markers[1]=pos(int(signed.argmin()));wheel=j
                out[:,1]=np.minimum(out[:,1],nearest)
        if point:return out[0],markers,wheel
        data.append(out)
    return np.concatenate(data)

@lru_cache(maxsize=1)
def kernel():
    import cupy as cp
    return cp.RawKernel(r"""
    extern "C" __global__ void gaps(const double* pts,int n,const double* state,const double* wheel,
               double cg,double amp,int left,int parts,double* values){
        int t=blockIdx.x,k=threadIdx.x;
        const double* s=state+t*9;
        double ground=1.e20,tyre=1.e20;
        for(int j=k;j<n;j+=128){
            const double* a=pts+5*j;
            double x=a[0]+s[1]*a[2]+a[3]*s[8],y=a[1]+s[2]*a[2];
            double z=a[2]-s[0]-(a[0]-cg)*s[1]-a[1]*s[2]-a[4]*s[8];
            double q=(x-s[7])/.95;
            double elevation=amp>0 && (!left||y<0) && fabs(q)<1 ? amp*.5*(1+cos(3.141592653589793*q)):0.;
            ground=fmin(ground,z-elevation);
            if(parts)for(int w=0;w<4;w++){
                const double* wh=wheel+5*w;
                double dx=x-wh[0],dz=z-wh[2]+s[3+w];
                double u=sqrt(dx*dx+dz*dz)-wh[3],v=fabs(y-wh[1])-wh[4]*.5;
                double a1=fmax(u,0.),b1=fmax(v,0.);
                tyre=fmin(tyre,sqrt(a1*a1+b1*b1)+fmin(0.,fmax(u,v)));
            }
        }
        __shared__ double sg[128],st[128];sg[k]=ground;st[k]=tyre;
        __syncthreads();
        for(int i=64;i;i>>=1){
           if(k<i){sg[k]=fmin(sg[k],sg[k+i]);st[k]=fmin(st[k],st[k+i]);}
           __syncthreads();
        }
        if(!k){values[t*2]=sg[0];values[t*2+1]=st[0];}
    }
    ""","gaps")

@lru_cache(maxsize=12)
def upload(token,rows):
    import cupy as cp
    return cp.asarray(np.frombuffer(rows,dtype=np.float64))

def cuda(geometry,state,cg,amp,left,wheels):
    import cupy as cp
    result={}
    with LOCK,cp.cuda.Device(0):
        batch=cp.asarray(np.ascontiguousarray(state))
        tyre=cp.asarray(wheels,dtype=cp.float64)
        for key,points in geometry.items():
            buffer=upload(key,points.tobytes())
            dst=cp.empty((len(state),2),dtype=cp.float64)
            kernel()((len(state),),(128,),(buffer,np.int32(len(points)),batch,tyre,np.float64(cg),
                    np.float64(amp),np.int32(left),np.int32(key!='body'),dst))
            result[key]=cp.asnumpy(dst)
    return result

def evaluate(p,body,state,cg,amp,left,hz,backend,live=None):
    if backend not in ('cpu','cuda','auto'):raise ValueError('不支持的净空引擎')
    geometry,missing=surfaces(p,body,live)
    wheels=p['wheels']
    raw={};why='';engine='cpu';err=0.
    if backend!='cpu':
        try:
            why=budget()
            if not why:
                raw=cuda(geometry,state,cg,amp,left,wheels)
                for key,arr in raw.items():
                    dims=1 if key=='body' else 2
                    # Verify both extrema and every interval's entry/exit at the contact threshold.
                    a=arr[:,:dims]
                    if not np.isfinite(a).all():raise ValueError('非有限间隙')
                    boundaries=np.flatnonzero(np.any((a[1:]<=0)!=(a[:-1]<=0),axis=1))
                    ids=np.unique(np.r_[a.argmin(axis=0),boundaries,boundaries+1,0,len(state)-1])
                    exact=cpu(geometry[key],state[ids],cg,amp,left,wheels if dims==2 else None)[:,:dims]
                    err=max(err,float(np.abs(exact-a[ids]).max())*1000)
                    if err>.5 or ((exact<=0)!=(a[ids]<=0)).any():raise ValueError('净空复核差异，切换 CPU')
                engine='cuda'
        except Exception as e:
            raw={};why='CUDA 复核未通过或不可用 · '+type(e).__name__
    records=[]
    for key,x in geometry.items():
        tyre=wheels if key!='body' else None
        if key not in raw:raw[key]=cpu(x,state,cg,amp,left,tyre)
        for j in range(2 if tyre else 1):
            v=raw[key][:,j];n=int(v.argmin())
            _,markers,w=cpu(x,state[n:n+1],cg,amp,left,tyre,True)
            records.append(dict(key=key,kind='wheel' if j else 'road',wheel=w if j else None,mm=float(v[n])*1000,
                            step=n,time_s=n/hz,point_m=markers[j],contact=bool(v[n]<=0),points=len(x)))
    return dict(backend=engine,reason=why,missing=missing,checks=records,max_crosscheck_mm=err if engine=='cuda' else None,
                step_count=len(state),draft=live is not None,method='车底分格低点 · '+('草稿网格' if live is not None else '改件 STL')+' 离散点 · 动态轮胎圆柱包络'),raw


def draft_response(vid,raw):
    """Packed JSON header followed by one independent Float32 triangle soup per part, never persisted."""
    from app.road_lab import response
    from app.spec import normalize
    import json
    n=int.from_bytes(raw[:4],'little')
    if not 4<=n<=min(65536,len(raw)-4):raise ValueError('草稿头无效')
    try:
        meta=json.loads(raw[4:4+n])
        parts=normalize(meta['parts'])
        sizes=meta['sizes']
        if not isinstance(sizes,dict) or not parts or set(sizes)!=set(parts):raise ValueError('草稿零件与三维预览不一致')
        if any(type(v)!=int or v<=0 or v%9 for v in sizes.values()) or 4+n+4*sum(sizes.values())!=len(raw):
            raise ValueError('草稿几何大小不匹配')
        offset=4+n;live={}
        for name,count in sizes.items():
            tri=np.frombuffer(raw,dtype='<f4',offset=offset,count=count).reshape(-1,3,3)
            if not np.isfinite(tri).all() or abs(tri).max()>100:raise ValueError('草稿坐标异常')
            live[name]=subdivide(tri)
            offset+=4*count
        d=response(vid,parts=parts,kmh=float(meta['speed']),settings=meta['settings'],scenario=meta['scenario'],
                   frames=False,backend=meta['backend'],contact=meta.get('contact','point'),live=live)
        return {k:d[k] for k in ('source','quality','hz','clearance','events','scenario','rig_version','submitted','training_eligible')}
    except (KeyError,TypeError,OverflowError) as e:raise ValueError('草稿参数无效') from e

