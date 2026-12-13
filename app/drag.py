"""Whole-vehicle drag. Positive X points downstream. Archive checks are read-only."""
import io, math, re, zipfile
from functools import lru_cache
import numpy as np

def coefficients(drag_N,q,area,wind_drag_N=None):
    """Use a fixed stock frontal reference. Cd retains the project's X convention."""
    wind=drag_N if wind_drag_N is None else wind_drag_N
    if not all(map(math.isfinite,(drag_N,q,area,wind))) or area<=0 or q<0:
        raise ValueError('阻力、动压或参考面积无效')
    return dict(Cd=drag_N/(q*area) if q else None, CdA=drag_N/q if q else None,
                Cd_wind=wind/(q*area) if q else None, CdA_wind=wind/q if q else None)

def components(force,pressure,viscous,q,area,reaction=0.):
    if not math.isclose(force,pressure+viscous+reaction,rel_tol=2e-6,abs_tol=1e-5):
        raise ValueError('压力、黏性及反力分量未闭合')
    return dict(pressure_N=pressure,viscous_N=viscous,reaction_N=reaction,
                Cd_pressure=pressure/(q*area) if q else None,
                Cd_viscous=viscous/(q*area) if q else None,
                Cd_reaction=reaction/(q*area) if q else None)

def table(text,n,cols):
    header=next((s[1:].split() for s in text.splitlines() if s.startswith('# Time')),[])
    if not all(header.count(k)==1 for k in ['Time',*cols]):raise ValueError('OpenFOAM 输出字段缺失或重复')
    a=np.loadtxt(io.StringIO(text),usecols=[header.index(k) for k in ['Time',*cols]],ndmin=2)
    if len(a)!=n or not np.isfinite(a).all() or not np.array_equal(a[:,0],np.arange(1,n+1)):
        raise ValueError('OpenFOAM 迭代记录不完整')
    return a[:,1:].T

@lru_cache(maxsize=64)
def archive(path,sha,stamp,size,n,area,speed,rho):
    from app import objects
    if objects.checksum(path)!=sha:raise ValueError('算例归档 SHA-256 校验失败')
    with zipfile.ZipFile(path) as z:
        suf='postProcessing/loads/0/force.dat'
        paths=[p for p in z.namelist() if p.endswith(suf)]
        if len(paths)!=1:raise ValueError('整车受力记录不唯一')
        base=paths[0][:-len(suf)]
        def read(key):
            if z.getinfo(base+key).file_size>16*1024**2:raise ValueError('受力证据大小异常')
            return z.read(base+key).decode()
        control=read('system/controlDict')
        for block in ('car','loads'):
            part=re.search(r'\b'+block+r'\s*\{([^{}]+)\}',control)
            patch=re.search(r'\bpatches\s*\(([^)]+)\)',part[1]) if part else None
            den=re.search(r'\brhoInf\s+([0-9eE.+-]+)\s*;',part[1]) if part else None
            if not patch or set(patch[1].split())!={'body','fl','fr','rl','rr'}:
                raise ValueError('整车壁面范围不符')
            if not den or not math.isclose(float(den[1]),rho):raise ValueError('参考密度与归档不符')
        text=read('postProcessing/car/0/coefficient.dat')
        def meta(key):
            m=re.search(r'^#\s*'+key+r'\s*:\s*(.+)$',text,re.M)
            if not m:raise ValueError('缺少系数参考条件 '+key)
            return m[1].strip()
        if (not math.isclose(float(meta('Aref')),area,rel_tol=1e-8)
            or not math.isclose(float(meta('magUInf')),speed,rel_tol=1e-8)
            or list(map(float,meta('dragDir').strip('()').split()))!=[1.,0.,0.]):
            raise ValueError('OpenFOAM 参考面积、速度或方向不符')
        cd,=table(text,n,['Cd'])
        total,pressure,viscous=table(read(suf),n,['total_x','pressure_x','viscous_x'])
    return cd,total,pressure,viscous

def check_series(arr,db,q,area):
    cd,total,pressure,viscous=arr
    if q<=0 or area<=0 or db.shape!=(len(cd),3) or not np.isfinite(db).all() or not np.array_equal(db[:,0],np.arange(1,len(cd)+1)):
        raise ValueError('载荷数据库记录不完整')
    diff=lambda x,y:float(np.max(np.abs(x-y)))
    errs=dict(component_N=diff(total,pressure+viscous),coefficient=diff(cd,total/(q*area)),
              stored_Cd=diff(db[:,1],cd),stored_N=diff(db[:,2],total))
    if not all(math.isfinite(e) and e<=(1e-5 if k.endswith('_N') else 1e-7) for k,e in errs.items()):
        raise ValueError('阻力分量、原始系数或数据库记录不一致')
    return errs

def analyse(r):
    from app import results,objects
    from app.store import sql
    tag=r['run_id']
    with sql() as c:
        row=c.execute("""select a.sha,r.diagnostics->'variant_projected_area_m2',r.diagnostics#>'{loads_pass,Cd}'
                         from run r join run_file f on f.run_id=r.id join artifact a on a.id=f.artifact_id
                         where r.id=%s and f.role='case.zip'""",(tag,)).fetchone()
        db=np.asarray(c.execute('select step,cd,drag_n from load_step where run_id=%s order by step',(tag,)).fetchall(),float)
    if not row:raise ValueError('缺少已发布的算例归档')
    sha,projected,passed=row
    path=results.path(tag)/'case.zip'
    if not path.is_file():path=objects.cache(path)
    stat=path.stat()
    first,n=r['step_window']
    area,speed,rho=r['area_m2'],r['speed_mps'],r['density_kg_m3']
    q=.5*rho*speed**2
    raw=archive(path,sha,stat.st_mtime_ns,stat.st_size,n,area,speed,rho)
    errors=check_series(raw,db,q,area)
    cd,force,pr,vs=raw
    mean=lambda x:float(x[first-1:n].mean())
    drag=mean(force)
    v=dict(drag_N=drag,power_W=drag*speed,**coefficients(drag,q,area),**components(drag,mean(pr),mean(vs),q,area))
    if abs(v['Cd']-r['values']['Cd'])>1e-7:raise ValueError('目录窗口与原始记录不符')
    width=n-first+1
    drift=mean(cd)-float(cd[first-1-width:first-1].mean()) if first>width else None
    return dict(run_id=tag,vehicle_id=r['vehicle_id'],name=r['name'],speed_kmh=r['speed_kmh'],yaw_deg=r['yaw_deg'],
        area_m2=area,projected_m2=projected if r['parameters'] else area,
        speed_ms=speed,density_kg_m3=rho,q_Pa=q,values=v,step_window=[first,n],verified_steps=n,
        cd_sd=float(cd[first-1:n].std(ddof=1)),cd_drift=drift,cd_window_pass=passed,quality=r['quality'],
        sha256=sha,max_errors=errors,patches=['body','fl','fr','rl','rr'])

def report(run_id,reference=''):
    from app import fleet
    by={r['run_id']:r for r in fleet.directory(run_ids=[run_id,reference] if reference else [run_id])}
    if run_id not in by or reference and reference not in by:raise ValueError('请选择已发布的风洞算例')
    b=analyse(by[run_id])
    a=delta=None
    if reference and reference!=run_id:
        from app.diagnostics import reason
        why=reason(by[reference],by[run_id])
        if why:raise ValueError(why)
        a=analyse(by[reference])
        delta={k:v-a['values'][k] for k,v in b['values'].items()}
    return dict(candidate=b,reference=a,delta=delta,engineering_release=False,submitted=False)
