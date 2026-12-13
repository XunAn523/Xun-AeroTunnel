"""Signed local contributions to vehicle loads at the fixed ground-plane axle midpoint."""
import math,re,zipfile,gzip
import numpy as np
from app import drag
from app.store import sql

MIN_DRAG_N=1.
ADDITIVE=('down_N','pressure_down_N','viscous_down_N','pitch_Nm','front_down_N','rear_down_N',
          'Cl','down_coeff','drag_W','drag_pitch_Nm','height_transfer_N')
TOTAL=(*ADDITIVE,'pressure_N','viscous_N','drag_N','Cd')

def axle(down,pitch,wb):
    return down*.5-pitch/wb,down*.5+pitch/wb

def share(front,rear):
    return 100*front/(front+rear) if min(front,rear)>=0 and front+rear>=1 else None

def measures(down,drag_N):
    return down/drag_N if drag_N>=MIN_DRAG_N else None

def face_loads(w):
    # Fluid-on-body traction, x downstream and z upward. Keep the moment of drag.
    dp=-w[:,12]
    dv=-w[:,11]
    fx=w[:,2]+w[:,9]
    drag_pitch=w[:,5]*fx
    mp=w[:,5]*w[:,2]+w[:,3]*dp
    mv=w[:,5]*w[:,9]+w[:,3]*dv
    return dict(pressure_down_N=dp,viscous_down_N=dv,pitch_pressure_Nm=mp,pitch_viscous_Nm=mv,
                pitch_Nm=mp+mv,drag_pitch_Nm=drag_pitch,down_N=dp+dv)

def integrals(loads,wb,ref,speed,drag_N,mask=slice(None)):
    d={k:float(v[mask].sum()) for k,v in loads.items() if not k.startswith('pitch_') or k=='pitch_Nm'}
    down=d['down_N'];front,rear=axle(down,d['pitch_Nm'],wb)
    return dict(**d,front_down_N=front,rear_down_N=rear,Cl=-down/ref,down_coeff=down/ref,
                height_transfer_N=d['drag_pitch_Nm']/wb,drag_W=drag_N*speed,efficiency=measures(down,drag_N))

def verify(path,r,g,loads,rows):
    wb=r['wheelbase_m']
    if not math.isfinite(wb) or wb<=0 or abs(g['wheelbase_m']-wb)>.00001:raise ValueError('轴距证据不一致')
    for ax,x in [('f',-wb/2),('r',wb/2)]:
        if any(abs(g['wheels'][ax+k]['center_m'][0]-x)>.005 for k in 'lr'):
            raise ValueError('车轴未按中点标定')
    with zipfile.ZipFile(path) as z:
        def record(kind,axis):
            paths=[n for n in z.namelist() if n.endswith('postProcessing/loads/0/'+kind+'.dat')]
            if len(paths)!=1 or z.getinfo(paths[0]).file_size>16*1024**2:raise ValueError('末步载荷记录不完整')
            text=z.read(paths[0]).decode()
            center=re.search(r'^#\s*CofR\s*:\s*\(([^)]+)\)',text,re.M)
            if not center or list(map(float,center[1].split()))!=[0.,0.,0.]:raise ValueError('力矩参考点与车轴基准不一致')
            return drag.table(text,r['steps'],[s+'_'+axis for s in ('total','pressure','viscous')])[:,-1]
        vertical=-record('force','z')
        pitch=record('moment','y')
    with sql() as c:
        db=c.execute('select -lift_n,pitch_nm,front_n,rear_n,cl from load_step where run_id=%s and step=%s',
                     (r['run_id'],r['steps'])).fetchone()
    if not db or not all(map(math.isfinite,db)):raise ValueError('缺少末步轴载证据')
    errs={}
    for names,raw in [(('down_N','pressure_down_N','viscous_down_N'),vertical),
                      (('pitch_Nm','pitch_pressure_Nm','pitch_viscous_Nm'),pitch)]:
        for k,val in zip(names,raw):errs[k]=float(abs(loads[k].sum()-val))
    for k,target in zip(('down_N','pitch_Nm','front_down_N','rear_down_N','Cl'),db):
        errs['db_'+k]=abs(sum(s[k] for s in rows)-target)
    if any(not math.isfinite(x) or x>(1e-7 if k=='db_Cl' else 1e-4) for k,x in errs.items()):
        raise ValueError('分区下压力、力矩或前后轴贡献未闭合 '+str(errs))
    return errs

def local_field(w,loads,area):
    # Three scalar fields at each rendered triangle. No coordinates duplicated.
    vals=np.column_stack([loads[k]/area for k in ('pressure_down_N','viscous_down_N','pitch_Nm')])
    buf=np.repeat(vals.astype('<f4'),w[:,1].astype(int),axis=0)
    return gzip.compress(buf.tobytes(),compresslevel=3,mtime=0)

def tradeoff(down,drag_N):
    # Text follows displayed precision. The separate 1 N guard only gates ratios.
    def direction(x):
        return 1 if x>=.005 else -1 if x<=-.005 else 0
    return {1:'增载',0:'载荷持平',-1:'减载'}[direction(down)]+{1:'增阻',0:'阻力持平',-1:'减阻'}[direction(drag_N)]

def difference(a,b,keys=TOTAL):
    d={k:(b or {}).get(k,0)-(a or {}).get(k,0) for k in keys}
    return dict(**d,incremental_efficiency=measures(d['down_N'],d['drag_N']),
                tradeoff=tradeoff(d['down_N'],d['drag_N']),
                front_gain_pct=share(d['front_down_N'],d['rear_down_N']))

def compare(a,b,rows):
    if not a:return None
    d=difference(a,b)
    valid=a['balance_pct'] is not None and b['balance_pct'] is not None
    d['balance_effect_pp']=b['balance_pct']-a['balance_pct'] if valid else None
    for row in rows:
        v=row['delta']
        # Exact finite change in front share. Uses a common denominator for every zone.
        v['balance_effect_pp']=(100*v['front_down_N']-a['balance_pct']*v['down_N'])/b['down_N'] if valid else None
    for k in (*TOTAL,'balance_effect_pp'):
        if d[k] is None:continue
        if not math.isclose(math.fsum(s['delta'][k] for s in rows),d[k],abs_tol=2e-4 if k!='drag_W' else .02):
            raise ValueError('分区增量未闭合 '+k)
    return d
