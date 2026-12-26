"""Read-only preview checks. The server's sealed assembly remains authoritative."""
import threading
import numpy as np
from app import device
LOCK=threading.Lock()

def unpack(raw):
    if len(raw)%4 or not 48<=len(raw)<=32*1024**2:raise ValueError('无效几何大小')
    u=np.frombuffer(raw,dtype='<u4')
    n,k,m=map(int,u[:3])
    if not 1<=m<=16 or not n or n%3 or not k or k%3 or 3+m+n+k>=len(u):raise ValueError('无效网格头')
    sizes=list(map(int,u[3:3+m]))
    if any(not a or a%9 for a in sizes) or 3+m+n+k+sum(sizes)!=len(u):raise ValueError('零件数据不完整')
    pos=u[3+m:3+m+n].view('<f4').reshape(-1,3)
    idx=u[3+m+n:3+m+n+k]
    if idx.max()>=len(pos):raise ValueError('无效顶点索引')
    parts=np.split(u[3+m+n+k:].view('<f4'),np.cumsum(sizes)[:-1])
    if any(not np.isfinite(a).all() or abs(a).max()>100 for a in [pos,*parts]):raise ValueError('无效几何坐标')
    return pos,idx.astype('i4'),[a.reshape(-1,3) for a in parts]

def check(vid,raw,front=0.,rear=0.,backend='auto',zones=''):
    if backend not in ('cuda','auto','cpu') or not all(-100<=s<=100 for s in (front,rear)):raise ValueError('悬架压缩量须在 ±100 mm 内')
    p,i,parts=unpack(raw)
    zones=zones.split(',') if zones else []
    if zones and (len(zones)!=len(parts) or any(x not in ('','deck','roof','front','rear','left','right') for x in zones)):
        raise ValueError('无效的安装区域')
    _,g,_=device.inputs(vid)
    from app.gpu_post import budget
    why=budget() if backend!='cpu' else ''
    with LOCK:
        from app import warp_fit
        d='cpu' if why or backend=='cpu' else 'cuda:0'
        try:details=warp_fit.inspect(p,i,parts,d,zones)
        except Exception as exc:
            if d=='cpu':raise
            d='cpu';why='CUDA 不可用 · '+type(exc).__name__
            details=warp_fit.inspect(p,i,parts,d,zones)
    for xyz,item in zip(parts,details):
        # Rigid small-pitch preview, axle midpoint at x=0. Tyres fixed in road frame.
        moved=xyz.copy()
        moved[:,2]-=(front+rear)*.0005+xyz[:,0]*(rear-front)*.001/g['wheelbase_m']
        item['ground_mm']=float(1000*moved[:,2].min())
        gap=float('inf')
        for tyre in g['wheels'].values():
            x,y,z=(moved-tyre['center_m']).T
            a=np.hypot(x,z)-tyre['radius_m']
            b=abs(y)-tyre['width_m']*.5
            sdf=np.hypot(a.clip(0),b.clip(0))+np.minimum(np.maximum(a,b),0)
            gap=min(gap,float(sdf.min()))
        item['tyre_mm']=1000*gap
    return dict(backend=d,reason=why,parts=details)

