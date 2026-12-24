"""Read-only transient vehicle response, passive aero estimates and equivalent wing beams."""
from functools import lru_cache
import math
import numpy as np
from pydantic import BaseModel,Field,ConfigDict
from app import fleet,speed
from app.spec import normalize,template_key
from app.store import sql,get,put

ORDER=('fl','fr','rl','rr')
KEYS=('front_down_N','rear_down_N','drag_N')
class Inputs(BaseModel):
    """Illustrative values only. Rates are per wheel at the wheel, N/mm and N s/m."""
    model_config=ConfigDict(extra='forbid',allow_inf_nan=False,strict=True)
    mass_kg:float=Field(1400,ge=500,le=5000)
    front_pct:float=Field(50,ge=25,le=75)
    cg_mm:float=Field(500,ge=150,le=1400)
    unsprung_kg:float=Field(38,ge=10,le=100)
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
    return c

@lru_cache(maxsize=16)
def records(vid,version):
    return fleet.directory(vehicle_ids=[vid])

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
        return put('vehicle_rig',vid,dict(vehicle_id=vid,settings=c.model_dump(),saved=True))
    return get('vehicle_rig',vid,missing=True) or dict(vehicle_id=vid,settings=Inputs().model_dump(),saved=False)

def preview(vid,run_id='',parts=None,kmh=None,settings=None):
    c=params(settings if settings is not None else rig(vid)['settings'])
    name,g=speed.car_spec(vid)
    version=revision(vid)
    rows=records(vid,version)
    pin=next((r for r in rows if r['run_id']==run_id),None)
    if run_id and not pin:raise ValueError('请选择同车型已发布的零偏航算例')
    if kmh is None:kmh=pin['speed_kmh'] if pin else 108
    if not math.isfinite(kmh) or not 0<=kmh<=240:raise ValueError('车速应为 0–240 km/h')
    parts=normalize(parts) if parts is not None else pin['parameters'] if pin else {}
    selected=nearest(rows,parts,kmh,run_id)
    # Match the original solver, recipe, density and geometry even when scaling speed.
    eligible=[b for b in rows if not b['parameters'] and b['source_sha256']==g['source_sha256']]
    if selected:
        eligible=[b for b in eligible if not fleet.incompatibility(dict(b,speed_kmh=selected['speed_kmh']),selected)]
    base=nearest(eligible,{},kmh,run_id)
    if selected and selected['source_sha256']!=g['source_sha256']:raise ValueError('模型与归档标定不一致')
    original=scaled(base,kmh) if base else None
    loads=scaled(selected,kmh) if selected else list(original) if original else None
    kind=('archive' if selected['speed_kmh']==kmh else 'square') if selected else 'estimate' if base else 'unavailable'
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
    wheels=[g['wheels'][k] for k in ORDER]
    return dict(vehicle_id=vid,name=name,source=kind,run_id=selected and selected['run_id'],base_id=base and base['run_id'],
        speed_kmh=kmh,source_kmh=selected and selected['speed_kmh'],base_kmh=base and base['speed_kmh'],
        quality=(selected or base or {}).get('quality'),rating='preview',submitted=False,training_eligible=False,
        values=dict(zip(KEYS,loads)) if loads is not None else None,delta=dict(zip(KEYS,delta)) if delta is not None else None,
        unsupported=partial,wings=wings,wheelbase_m=g['wheelbase_m'],wheels=[[*w['center_m'],w['radius_m'],w['width_m']] for w in wheels],
        body_bounds_m=g['body_bounds_m'],settings=c.model_dump(),
        note='载荷为归档末百步均值、同方案速度平方估算或孤立平板近似。结构为末步分区载荷或平板载荷驱动的等效梁，不作为强度认证。')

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

@lru_cache(maxsize=32)
def part_floor(vid,version,tag):
    """Only face centres from a verified assembly. Do not substitute the stock mesh."""
    from app import gpu_archive
    row=next((r for r in records(vid,version) if r['run_id']==tag),None)
    if not row or not row['parameters']:return None
    meta,w,ids=gpu_archive.read(row,existing=True)
    zones=meta['zones']
    if not set(row['parameters']).issubset(zones):return None
    faces=w[np.isin(ids,[zones.index(k) for k in row['parameters']]),3:6]
    return lowest(faces) if faces.size else None

def response(vid,run_id='',parts=None,kmh=None,settings=None,scenario='brake',frames=True):
    if scenario not in ('steady','brake','launch','bump','left'):raise ValueError('未知行驶工况')
    p=preview(vid,run_id,parts,kmh,settings)
    cfg=params(p['settings'])
    target=p['speed_kmh']/3.6
    # Unsprung masses and body coordinates are perturbations about static gravity equilibrium.
    wb=p['wheelbase_m'];wheels=p['wheels']
    mf=cfg.mass_kg*cfg.front_pct*.01;mr=cfg.mass_kg-mf
    mu=cfg.unsprung_kg;mass=cfg.mass_kg-4*mu
    cg=wb*((mr-2*mu)/mass-.5)
    mid=[w[0]-cg for w in wheels];ys=[w[1] for w in wheels]
    if not 1<=wb<=8 or min(map(abs,ys))<.25:raise ValueError('需校准轴距与轮距')
    pitch_I=mass*(.46*wb)**2
    roll_I=mass*(.68*sum(map(abs,ys))/4)**2
    q=p['values'] or dict.fromkeys(KEYS,0.)
    fa,ra,drag=[q[k] for k in KEYS]
    side=[fa*.5]*2+[ra*.5]*2
    norm=[mf*4.905]*2+[mr*4.905]*2
    k=[cfg.front_rate*1000]*2+[cfg.rear_rate*1000]*2
    damping=[cfg.front_damper]*2+[cfg.rear_damper]*2
    tyre=cfg.tyre_rate*1000;arb=cfg.arb_rate*1000
    peak=min(cfg.acceleration,target*math.pi/6) if scenario in ('brake','launch') else 0.
    direction=-1 if scenario=='brake' else 1
    v0=max(0.,target-peak*6/math.pi) if scenario=='launch' else target
    initial=(v0/target)**2 if target else 0.
    u=[f*initial/tyre for f in side];du=[0.]*4
    travel=[a*initial/b for a,b in zip(side,k)]
    angle=(u[2]+travel[2]-u[0]-travel[0])/wb
    h=u[0]+travel[0]-mid[0]*angle
    tilt=dh=da=dr=0.
    result=[];events=set();smallest=math.inf;worst=0;min_normal=math.inf;max_pitch=0
    body=underside(vid,speed.car_spec(vid)[1]['stl_sha256']['body'])
    kit=None
    if p['run_id']:
        try:kit=part_floor(vid,revision(vid),p['run_id'])
        except (ValueError,KeyError,OSError):pass
    min_part=None
    underside_x,underside_y,underside_z=np.hstack([body,kit]) if kit is not None else body
    active=scenario in ('bump','left') and target>0
    amplitude=cfg.road_mm*.001 if active else 0.
    bump=cfg.bump_mm/1000;droop=cfg.droop_mm/1000
    if not p['values']:events.add('缺少可比气动载荷，仅演示惯性与路面响应')
    dt=1/1600
    for n in range(6*1600+1):
        t=n*dt
        phase=min(1.,max(0.,(t-.75)/3))*math.pi
        accel=direction*peak*math.sin(phase)
        velocity=v0+direction*peak*3/math.pi*(1-math.cos(phase))
        scale=(velocity/target)**2 if target else 0.
        # z positive downward, pitch positive nose up. Longitudinal acceleration is prescribed.
        centre=target*(t-1.25)-wb*.5
        def road(x):
            return amplitude*.5*(1+math.cos((x-centre)*math.pi/.95)) if abs(x-centre)<.95 else 0.
        rf=road(-wb/2);rr=road(wb/2)
        roads=(rf,0.,rr,0.) if scenario=='left' else (rf,rf,rr,rr)
        for i in range(4):travel[i]=h+mid[i]*angle+ys[i]*tilt-u[i]
        heave=(fa+ra)*scale
        moment=(fa*mid[0]+ra*mid[2])*scale+cfg.mass_kg*accel*cfg.cg_mm/1000
        roll=0.
        contact=[]
        for i in range(4):
            x=mid[i];y=ys[i];s=travel[i]
            stop=max(s-bump,0.)+min(s+droop,0.)
            spring=k[i]*s+damping[i]*(dh+x*da+y*dr-du[i])+arb*(s-travel[i^1])+350000*stop
            normal=max(0.,norm[i]+tyre*(u[i]+roads[i]))
            contact.append(normal)
            heave-=spring;moment-=spring*x;roll-=spring*y
            du[i]+=dt*(spring-normal+norm[i])/mu
            if stop:events.add('悬架进入限位块区间')
            if normal==0.:events.add('轮胎出现离地趋势')
        min_normal=min(min_normal,*contact)
        worst=max(worst,*map(abs,travel))
        max_pitch=max(max_pitch,abs(math.degrees(angle)))
        if n%40==0:
            floor=underside_z-h-angle*(underside_x-cg)-tilt*underside_y
            if active:
                delta=np.clip((underside_x-centre)/.95,-1.,1.)
                elevation=amplitude*.5*(1+np.cos(math.pi*delta))
                if scenario=='left':elevation*=underside_y<0
                floor-=elevation
            gap=float(np.min(floor[:body.shape[1]]))*1000
            if kit is not None:
                g=float(np.min(floor[body.shape[1]:]))*1000
                min_part=g if min_part is None else min(g,min_part)
                if g<=0:events.add('改装件分区存在触地风险')
            smallest=min(smallest,gap)
            if gap<=0:events.add('原车底部存在触地风险')
            if frames:result.append(dict(t=t,kmh=velocity*3.6,accel=accel,h_mm=h*1000,pitch_deg=math.degrees(angle),
                roll_deg=math.degrees(tilt),travel_mm=[v*1000 for v in travel],wheel_mm=[v*1000 for v in u],
                normal_N=contact,road_mm=[v*1000 for v in roads],gap_mm=gap,centre_m=centre,
                front_N=fa*scale,rear_N=ra*scale,drag_N=drag*scale))
        dh+=dt*heave/mass;da+=dt*moment/pitch_I;dr+=dt*roll/roll_I
        h+=dt*dh;angle+=dt*da;tilt+=dt*dr
        for i in range(4):u[i]+=dt*du[i]
        if not (abs(h)<.75 and abs(angle)<.6 and abs(tilt)<.6):raise ValueError('姿态超出线性模型范围，请调整输入')
    return dict(**p,scenario=scenario,frames=result,cg_x_m=cg,events=sorted(events),duration_s=6,
        min_body_gap_mm=smallest,min_part_gap_mm=min_part,min_tyre_load_N=min_normal,max_pitch_deg=max_pitch,peak_travel_mm=worst*1000,
        model='七自由度垂向响应 · 轮心等效弹簧阻尼 · 固定气动系数 · 示意参数 · 原车底部预检')

