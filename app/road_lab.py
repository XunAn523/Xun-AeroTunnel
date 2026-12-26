"""Read-only transient vehicle response, passive aero estimates and equivalent wing beams."""
from functools import lru_cache
import math
import numpy as np
from pydantic import BaseModel,Field,ConfigDict
from app import fleet,speed
from app.spec import normalize,template_key
from app.store import sql,get,put,digest
from app.road_loads import Curve,signature

ORDER=('fl','fr','rl','rr')
KEYS=('front_down_N','rear_down_N','drag_N')
class Inputs(BaseModel):
    """Illustrative values only. Rates are per wheel at the wheel, N/mm and N s/m."""
    model_config=ConfigDict(extra='forbid',allow_inf_nan=False,strict=True)
    mass_kg:float=Field(1400,ge=500,le=5000)
    front_pct:float=Field(50,ge=25,le=75)
    cg_mm:float=Field(500,ge=150,le=1400)
    unsprung_kg:float=Field(38,ge=10,le=100)
    pitch_inertia:float=Field(0,ge=0,le=50000)
    roll_inertia:float=Field(0,ge=0,le=30000)
    front_rate:float=Field(38,ge=5,le=180)
    rear_rate:float=Field(45,ge=5,le=180)
    front_damper:float=Field(2600,ge=200,le=9000)
    rear_damper:float=Field(2900,ge=200,le=9000)
    tyre_rate:float=Field(210,ge=50,le=500)
    arb_rate:float=Field(8,ge=0,le=90)
    bump_mm:float=Field(65,ge=5,le=180)
    droop_mm:float=Field(60,ge=5,le=180)
    road_mm:float=Field(32,ge=0,le=80)
    acceleration:float=Field(4,ge=.1,le=10)
    wing_E_GPa:float=Field(69,ge=1,le=300)
    wing_I_cm4:float=Field(9,ge=.05,le=500)
    wing_c_mm:float=Field(18,ge=1,le=90)
    bracket_E_GPa:float=Field(69,ge=1,le=300)
    bracket_I_cm4:float=Field(3,ge=.05,le=500)
    bracket_area_mm2:float=Field(300,ge=10,le=6000)
    bracket_c_mm:float=Field(12,ge=1,le=80)

def params(d):
    c=Inputs.model_validate(d or {})
    if min(c.front_pct,100-c.front_pct)*c.mass_kg/100<2*c.unsprung_kg+45:
        raise ValueError('非簧载质量过大，请检查前后配重和单轮质量')
    if (0<c.pitch_inertia<50) or (0<c.roll_inertia<25):raise ValueError('转动惯量过小，请填 0 自动估计或填写有效值')
    return c

@lru_cache(maxsize=16)
def records(vid,version):
    rows=fleet.directory(vehicle_ids=[vid])
    # Other, richer condition families (ride, yaw, air sources) need their own dynamic response maps.
    allowed={'archive_sha','key','kmh10','mesh_source','parts','stl','vehicle_name','yaw_deg'}
    with sql() as c:
        conditions=dict(c.execute("""select r.id,r.diagnostics->'condition' from run r join case_catalog k on k.id=r.id
            where r.vehicle_id=%s""",(vid,)).fetchall())
    def passive(r):
        cond=conditions.get(r['run_id']) or {}
        return not (set(cond)-allowed) and cond.get('yaw_deg',0)==0
    return [r for r in rows if passive(r)]

def revision(vid):
    with sql() as c:
        state=c.execute("""select r.id,r.manifest_sha,r.quality from run r join case_catalog k on k.id=r.id
            where r.vehicle_id=%s order by r.id""",(vid,)).fetchall()
    return tuple(state)

def scaled(row,speed_kmh):
    k=(speed_kmh/row['speed_kmh'])**2
    return [row['values'][key]*k for key in KEYS]

def foil(p,kind,q,g):
    # Isolated, uncambered finite plate at freestream. No body or stall correction.
    c=p['chord_mm']/1000
    wing=kind=='rear_wing'
    b=p['span_mm']/1000 if wing else p['extension_mm']/1000
    mult=1 if wing else p['count']*(2 if p['side']=='both' else 1)
    a=math.radians(p['geometric_angle_deg'] if wing else p['angle_deg'])
    area=b*c*mult
    ar=b/c
    if area<=0 or ar<=0:return None
    cl=2*math.pi*a/(1+2/(.8*ar))
    drag=q*area*(.012+cl*cl/(math.pi*.8*ar))
    down=q*area*cl
    lo,hi=g['body_bounds_m']
    if wing:
        x=hi[0]-.35+p.get('offset_mm',0)/1000
        z=hi[2]*.7+p['height_mm']/1000
    else:
        x=lo[0]+.25+(p.get('position_x_mm',-1891)+1891)/1000
        z=p['height_mm']/1000
    moment=x*down+z*drag
    f=down*.5-moment/g['wheelbase_m']
    return [f,down-f,drag]

@lru_cache(maxsize=64)
def wall_bins(vid,version,tag,key,span):
    """Only existing, checksum-verified, last-step CFD faces. No offline extraction."""
    from app import gpu_archive
    row=next(r for r in records(vid,version) if r['run_id']==tag)
    meta,w,ids=gpu_archive.read(row,existing=True)
    if key not in meta['zones']:return None
    wall=w[ids==meta['zones'].index(key)]
    if len(wall)<4:return None
    y=np.clip(wall[:,4]+span/2,0,span)
    return np.minimum((y*80/span).astype(int),79),-wall[:,12]-wall[:,11],wall[:,2]+wall[:,9]

def bending(p,load,drag,c):
    """Uniform EI, two pin supports, free overhangs. Integrate M/EI by singularity functions."""
    span=p['span_mm']/1000
    gap=p['spacing_mm']/1000
    if not 0<gap<span:raise ValueError('支架间距应小于翼展')
    a,b=(span-gap)/2,(span+gap)/2
    y=(np.arange(len(load))+.5)*span/len(load)
    def reactions(force):
        right=float(np.dot(force,y-a)/gap)
        return [float(np.sum(force))-right,right]
    left,right=reactions(load)
    h=p['height_mm']/1000
    ei=c.wing_E_GPa*10*c.wing_I_cm4
    supports=reactions(drag)
    dx=[r*h**3/(3*c.bracket_E_GPa*10*c.bracket_I_cm4) for r in supports]
    comp=[r*h/(c.bracket_E_GPa*1000*c.bracket_area_mm2) for r in (left,right)]
    points=np.r_[y,a,b]
    force=np.r_[load,-left,-right]
    def raw(x,n=3):
        return (np.maximum(np.asarray(x)[...,None]-points,0.)**n*force).sum(axis=-1)
    stations=np.linspace(0,span,65)
    l=comp[0]-raw(a)/(6*ei)
    r=comp[1]-raw(b)/(6*ei)
    dz=raw(stations)/(6*ei)+l+(r-l)*(stations-a)/gap
    stress=np.max(abs(raw(np.r_[stations,a,b],1)))*c.wing_c_mm/(10*c.wing_I_cm4)
    bracket_stress=[abs(x*h)*c.bracket_c_mm/(10*c.bracket_I_cm4)+abs(z)/c.bracket_area_mm2 for x,z in zip(supports,(left,right))]
    return dict(down_N=float(np.sum(load)),drag_N=float(np.sum(drag)),support_N=[left,right],drag_support_N=supports,
        z_mm=(dz*1000).tolist(),support_x_mm=[v*1000 for v in dx],span_mm=p['span_mm'],spacing_mm=p['spacing_mm'],
        height_mm=p['height_mm'],peak_mm=float(np.max(np.abs(dz)))*1000,bending_MPa=float(stress),
        bracket_MPa=bracket_stress,valid_small_deflection=max(np.max(abs(dz))/span,max(map(abs,dx))/max(.01,h))<.05)

def nearest(rows,parts,kmh,pin=''):
    matches=[r for r in rows if r['parameters']==parts]
    return min(matches,key=lambda r:(abs(r['speed_kmh']-kmh),r['run_id']!=pin),default=None)

def rig(vid,settings=None):
    speed.car_spec(vid)
    if settings is not None:
        c=params(settings)
        d=c.model_dump()
        obj=dict(vehicle_id=vid,settings=d,saved=True,version=digest([vid,d])[:16],source='user')
        from app.pgstore import sql as write_transaction
        with write_transaction(True) as conn:
            put('vehicle_rig_revision',vid+'-'+obj['version'],obj,conn)
            return put('vehicle_rig',vid,obj,conn)
    saved=get('vehicle_rig',vid,missing=True)
    d=params(saved['settings'] if saved else {}).model_dump()
    return dict(vehicle_id=vid,settings=d,saved=bool(saved),version=digest([vid,d])[:16],source='user' if saved else 'demo')

def preview(vid,run_id='',parts=None,kmh=None,settings=None):
    c=params(settings if settings is not None else rig(vid)['settings'])
    name,g=speed.car_spec(vid)
    version=revision(vid)
    rows=records(vid,version)
    pin=next((r for r in rows if r['run_id']==run_id),None)
    if run_id and not pin:raise ValueError('请选择同车型已发布的标准姿态、零偏航被动算例')
    if kmh is None:kmh=pin['speed_kmh'] if pin else 108
    if not math.isfinite(kmh) or not 0<=kmh<=240:raise ValueError('车速应为 0–240 km/h')
    parts=normalize(parts) if parts is not None else pin['parameters'] if pin else {}
    candidates=[r for r in rows if r['source_sha256']==g['source_sha256']]
    if pin and pin['source_sha256']!=g['source_sha256']:raise ValueError('归档与当前几何签名不同')
    if pin and pin['parameters']==parts:
        candidates=[r for r in candidates if signature(r)==signature(pin)]
    selected=nearest(candidates,parts,kmh,run_id)
    # Match the original solver, recipe, density and geometry even when scaling speed.
    eligible=[b for b in rows if not b['parameters'] and b['source_sha256']==g['source_sha256']]
    if selected:
        eligible=[b for b in eligible if not fleet.incompatibility(dict(b,speed_kmh=selected['speed_kmh']),selected)]
    base=nearest(eligible,{},kmh,run_id)
    if selected and selected['source_sha256']!=g['source_sha256']:raise ValueError('模型与归档标定不一致')
    curve=Curve(rows,selected)
    baseline=Curve(rows,base)
    original,base_basis,base_sources=baseline.at(kmh)
    loads,kind,sources=curve.at(kmh)
    if not selected and original is not None:kind='estimate';loads=list(original)
    partial=[];wings={}
    q=.5*(selected or base or {}).get('density_kg_m3',1.2)*(kmh/3.6)**2
    for k,p in parts.items():
        typ=template_key(k)
        v=foil(p,typ,q,g) if typ in ('rear_wing','front_canard') else None
        if not selected:
            if v is None:partial.append(k)
            elif loads is not None:loads=[a+b for a,b in zip(loads,v)]
        if typ!='rear_wing' or v is None:continue
        origin='plate'
        down=np.full(80,(v[0]+v[1])/80)
        drag=np.full(80,v[2]/80)
        bins=None
        if selected:
            try:bins=wall_bins(vid,version,selected['run_id'],k,p['span_mm']/1000)
            except (OSError,ValueError,KeyError):pass
        if bins:
            idx,f,d=bins
            factor=(kmh/selected['speed_kmh'])**2
            down=np.bincount(idx,weights=f,minlength=80)*factor
            drag=np.bincount(idx,weights=d,minlength=80)*factor
            origin='wall' if selected['speed_kmh']==kmh else 'wall_square'
        try:wings[k]=dict(source=origin,**bending(p,down,drag,c))
        except ValueError:partial.append(k)
    if partial and not selected:kind='unavailable';loads=None
    delta=[v-w for v,w in zip(loads,original)] if loads is not None and original is not None else None
    if not all(k in g.get('wheels',{}) and all(field in g['wheels'][k] for field in ('center_m','width_m','radius_m')) for k in ORDER):
        raise ValueError('需补齐本车四轮轮心、轮胎宽度和半径标定')
    wheels=[g['wheels'][k] for k in ORDER]
    return dict(vehicle_id=vid,name=name,source=kind,run_id=selected and selected['run_id'],base_id=base and base['run_id'],
        speed_kmh=kmh,source_kmh=selected and selected['speed_kmh'],base_kmh=base and base['speed_kmh'],
        load_group=curve.group,anchors=curve.anchors(),source_ids=list(sources),base_sources=list(base_sources),base_basis=base_basis,
        rig_version=digest([vid,c.model_dump()])[:16],parts=parts,assembly_id=(selected or {}).get('assembly_id'),
        quality=('QUALITY_WARNING' if any(r.get('quality')=='QUALITY_WARNING' for r in [*curve.rows,*baseline.rows]) else (selected or base or {}).get('quality')),rating='preview',submitted=False,training_eligible=False,
        values=dict(zip(KEYS,loads)) if loads is not None else None,delta=dict(zip(KEYS,delta)) if delta is not None else None,
        unsupported=partial,wings=wings,wheelbase_m=g['wheelbase_m'],wheels=[[*w['center_m'],w['radius_m'],w['width_m']] for w in wheels],
        body_bounds_m=g['body_bounds_m'],settings=c.model_dump(),
        note='载荷为归档末百步均值、同配置系数插值、速度平方估算或孤立平板近似。结构为末步分区载荷或平板载荷驱动的等效梁，不作为强度认证。')

@lru_cache(maxsize=16)
def underside(vid,body_sha):
    """Reduce the original body vertices to their lowest point in 50 mm bins."""
    from app.device import inputs
    _,g,path=inputs(vid)
    if body_sha!=g['stl_sha256']['body']:raise ValueError('车身已更新')
    tris=np.memmap(path,dtype=[('n','<3f4'),('t','<f4',(3,3)),('flag','<u2')],mode='r',offset=84)
    a=tris['t'].reshape(-1,3)
    p=a[a[:,2]<np.min(a[:,2])+.45].astype(float)
    return lowest(p)

def lowest(p):
    code=np.floor(p[:,0]*20)*8192+np.floor(p[:,1]*20)
    order=np.lexsort((p[:,2],code))
    ids=order[np.r_[True,np.diff(code[order])!=0]]
    return p[ids].T

def response(vid,run_id='',parts=None,kmh=None,settings=None,scenario='brake',frames=True,
             *,backend='auto',strict=False,contact='point',hz=None,live=None):
    from app.road_motion import integrate
    p=preview(vid,run_id,parts,kmh,settings)
    rows=records(vid,revision(vid))
    row=next((r for r in rows if r['run_id']==p['run_id']),None)
    if p['run_id'] and not row:raise ValueError('归档状态已变化，请刷新')
    body=underside(vid,speed.car_spec(vid)[1]['stl_sha256']['body'])
    curve=Curve(rows,row)
    def run(rate):
        return integrate(dict(p),curve,params(p['settings']),body,scenario,frames,backend,strict,contact,rate,live)
    result=run(hz or 1600)
    if hz is not None:return result
    def zeros(d):return [e for e in d['timeline'] if e['kind']=='zero']
    def evidence(d):
        return dict(hz=d['hz'],minima_N=[w['min_N'] for w in d['corners']],zero= [
            [e['wheel'],e['start_s'],e['end_s']] for e in zeros(d)])
    if any(0<w['min_N']<25 for w in result['corners']) or any(e['duration_ms']<6 for e in zeros(result)):
        history=[evidence(result)]
        for rate in (3200,6400):
            result=run(rate)
            history.append(evidence(result))
        result['refinement']=history
        result['events'].append('接触临界，已加密至 6400 Hz · 零轮载区间数 '+' → '.join(str(len(x['zero'])) for x in history))
    return result


