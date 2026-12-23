"""Float64 load integration, independent of the case solver. All units SI."""
from functools import lru_cache
from time import perf_counter
import threading
import numpy as np
from app import regions,region_loads,gpu_archive

KEYS=('pressure_N','viscous_N','pressure_down_N','viscous_down_N','pitch_Nm',
      'drag_pitch_Nm','area_m2','reverse_m2','eligible_m2')
LOCK=threading.RLock()

def cpu(w,ids,q,n):
    area=np.linalg.norm(w[:,6:9],axis=1)
    _,flag=regions.shear(w,area,q)
    loads=region_loads.face_loads(w)
    cols=[w[:,2],w[:,9],*(loads[k] for k in KEYS[2:6]),area,area*(flag==3),area*(flag>0)]
    return np.stack([np.bincount(ids,weights=x,minlength=n) for x in cols],axis=1)

@lru_cache(maxsize=1)
def kernel():
    import cupy as cp
    return cp.RawKernel(r"""
    extern "C" __global__ void integrate(const double* wall, const int* zone,
        double* out, const int count, const double q){
      int i=blockDim.x*blockIdx.x+threadIdx.x;
      if(i>=count)return;
      const double* w=wall+13*i;
      const double x=w[6],y=w[7],z=w[8],a=sqrt(x*x+y*y+z*z);
      const double nx=x/a,proj=sqrt(fmax(0.,1.-nx*nx));
      const double normal=(x*w[9]+y*w[10]+z*w[11])/(a*a);
      const double tau=(w[9]/a-normal*nx)/fmax(proj,1e-9);
      const bool ok=proj>=.5 && w[0]==0;
      const double mp=w[5]*(w[2]+w[9]);
      const double v[]={w[2],w[9],-w[12],-w[11],mp-w[3]*(w[12]+w[11]),
                        mp,a,ok&&tau<-.0001*q?a:0.,ok?a:0.};
      #pragma unroll
      for(int k=0;k<9;k++)atomicAdd(out+9*zone[i]+k,v[k]);
    }
    ""","integrate",options=('--std=c++17',))

def cuda(w,ids,q,n):
    import cupy as cp
    if (w.dtype!=np.float64 or ids.dtype!=np.int32 or ids.ndim!=1 or not len(ids) or
        w.shape!=(len(ids),13) or ids.min()<0 or ids.max()>=n):
        raise ValueError('无效的壁面或分区输入')
    with LOCK,cp.cuda.Device(0):
        x=cp.asarray(np.ascontiguousarray(w))
        k=cp.asarray(np.ascontiguousarray(ids))
        out=cp.zeros((n,len(KEYS)),dtype=cp.float64)
        kernel()(((len(ids)+255)//256,),(256,),(x,k,out,np.int32(len(ids)),np.float64(q)))
        return out.get()

def values(row,r):
    d=dict(zip(KEYS,map(float,row)))
    drag=d['pressure_N']+d['viscous_N']
    down=d['pressure_down_N']+d['viscous_down_N']
    front,rear=region_loads.axle(down,d['pitch_Nm'],r['wheelbase_m'])
    ref=r['dynamic_pressure_Pa']*r['area_m2']
    return dict(**d,drag_N=drag,down_N=down,front_down_N=front,rear_down_N=rear,Cd=drag/ref,Cl=-down/ref)

def budget():
    from app.compute import sample
    try:m=sample()
    except Exception:return '无法读取本机负载'
    g=m.get('gpu') or {}
    if not g or not g.get('total') or g.get('used') is None:return '无法确认可用显存'
    if g['total']-g['used']<2048 or (g.get('percent') or 0)>=92:return '显卡繁忙或显存余量不足'
    if (m.get('task') or {}).get('backend','cpu')!='cpu':return 'GPU 正在求解'
    return ''

def integrate(r,w,ids,n,backend='auto'):
    if backend not in ('auto','cpu','cuda'):raise ValueError('不支持的后处理引擎')
    args=w,np.asarray(ids,dtype='i4'),r['dynamic_pressure_Pa'],n
    why='' if backend=='cpu' else budget()
    t=perf_counter()
    check=cpu(*args)
    cpu_ms=(perf_counter()-t)*1000
    gpu_ms=error=None
    route='cpu'
    if backend!='cpu' and not why:
        try:
            t=perf_counter()
            gpu=cuda(*args)
            gpu_ms=(perf_counter()-t)*1000
            error=float(np.max(np.abs(gpu-check)))
            if not np.isfinite(gpu).all() or error>1e-7:raise ArithmeticError('区域载荷未通过双精度核对')
            if backend=='cuda' or gpu_ms<.95*cpu_ms:route='cuda'
            else:why='此次 CUDA 含传输用时未节省 5%'
        except Exception as e:
            why='CUDA 未采用 · '+type(e).__name__
            if error is not None and not np.isfinite(error):error=None
    data=gpu if route=='cuda' else check
    return data,dict(backend=route,reason=why,cpu_ms=cpu_ms,cuda_ms=gpu_ms,max_abs_delta=error)

def calculate(r,backend='auto'):
    meta,w,ids=gpu_archive.read(r)
    data,stats=integrate(r,w,ids,len(meta['zones']),backend)
    totals=values(data.sum(axis=0),r)
    # Independent published last-step forces and moment. Do not compare against averages.
    from app.store import sql
    with sql() as c:
        ref=c.execute('select drag_n,-lift_n,pitch_nm,front_n,rear_n,cd,cl from load_step where run_id=%s and step=%s',(r['run_id'],r['steps'])).fetchone()
    diff=np.abs(np.array([totals[k] for k in ('drag_N','down_N','pitch_Nm','front_down_N','rear_down_N','Cd','Cl')])-np.asarray(ref,float))
    if not np.isfinite(diff).all() or max(diff[:5])>1e-4 or max(diff[5:])>1e-7:raise ValueError('末步载荷与数据库不一致')
    rows=[dict(key=k,name=regions.NAMES.get(k,regions.PARTS.get(k.split('__')[0],k)),**values(a,r)) for k,a in zip(meta['zones'],data)]
    return dict(run_id=r['run_id'],name=r['name'],speed=r['speed_kmh'],step=r['steps'],**stats,faces=len(w),totals=totals,regions=rows,
                closure_N=float(max(diff[[0,1,3,4]])),closure_Nm=float(diff[2]),quality=r['quality'])

def batch(tags,backend='auto'):
    if not isinstance(tags,list) or not 1<=len(tags)<=32 or any(not isinstance(x,str) for x in tags):raise ValueError('请选择 1–32 个算例')
    rows={r['run_id']:r for r in gpu_archive.fleet.directory(run_ids=tags)}
    if any(k not in rows for k in tags):raise ValueError('只支持已发布算例')
    return [calculate(rows[tag],backend) for tag in dict.fromkeys(tags)]
