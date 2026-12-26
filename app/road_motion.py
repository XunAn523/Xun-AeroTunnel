"""7 DOF body/road response. Separate integration, discrete contacts and display timelines."""
import math
import numpy as np
from app.road_loads import KEYS
from app.road_clearance import evaluate

ORDER=('fl','fr','rl','rr')

def intervals(mask):
    x=np.diff(np.r_[False,mask,False].astype(np.int8))
    return zip(np.flatnonzero(x==1).tolist(),np.flatnonzero(x==-1).tolist())

def integrate(p,curve,cfg,body,scenario,frames,backend,strict,contact,hz,live=None):
    if hz not in (1600,3200,6400,12800) or scenario not in ('steady','brake','launch','bump','left'):raise ValueError('未知行驶工况或步长')
    if contact not in ('point','envelope'):raise ValueError('未知轮胎模式')
    target=p['speed_kmh']/3.6
    wb=p['wheelbase_m'];wheels=p['wheels']
    mf=cfg.mass_kg*cfg.front_pct*.01;mr=cfg.mass_kg-mf
    mu=cfg.unsprung_kg;mass=cfg.mass_kg-4*mu
    cg=wb*((mr-2*mu)/mass-.5)
    mid=[w[0]-cg for w in wheels];ys=[w[1] for w in wheels]
    if not 1<=wb<=8 or len(wheels)!=4 or min(map(abs,ys))<.25 or any(w[3]<=0 or w[4]<=0 for w in wheels):
        raise ValueError('需校准轴距、轮位和轮胎尺寸')
    pitch_I=cfg.pitch_inertia or mass*(.46*wb)**2
    roll_I=cfg.roll_inertia or mass*(.68*sum(map(abs,ys))/4)**2
    norm=[mf*4.905]*2+[mr*4.905]*2
    k=[cfg.front_rate*1000]*2+[cfg.rear_rate*1000]*2
    damping=[cfg.front_damper]*2+[cfg.rear_damper]*2
    tyre=cfg.tyre_rate*1000;arb=cfg.arb_rate*1000
    peak=min(cfg.acceleration,target*math.pi/6) if scenario in ('brake','launch') else 0.
    direction=-1 if scenario=='brake' else 1
    minimum=max(0.,target-peak*6/math.pi)
    v0=minimum if scenario=='launch' else target
    # Strict mode never switches external forces on/off halfway through a manoeuvre.
    missing=p['values'] is None or strict and (not curve.speeds or
        (target and (minimum*3.6<curve.speeds[0]-1e-8 or target*3.6>curve.speeds[-1]+1e-8)))
    if missing:p.update(values=None,source='unavailable',delta=None)
    def loads(velocity):
        if missing:return (0.,0.,0.),'unavailable',()
        if curve.rows:return curve.at(velocity*3.6)
        scale=(velocity/target)**2 if target else 0.
        return tuple(p['values'][key]*scale for key in KEYS),'estimate',tuple(p['base_sources'])
    (fa,ra,_),_,_=loads(v0)
    side=[fa*.5]*2+[ra*.5]*2
    u=[f/tyre for f in side];du=[0.]*4
    travel=[a/b for a,b in zip(side,k)]
    angle=(u[2]+travel[2]-u[0]-travel[0])/wb
    h=u[0]+travel[0]-mid[0]*angle
    tilt=dh=da=dr=0.
    active=scenario in ('bump','left') and target>0
    amplitude=cfg.road_mm*.001 if active else 0.
    bump=cfg.bump_mm/1000;droop=cfg.droop_mm/1000
    warnings=set()
    if missing:warnings.add('未覆盖完整车速，已关闭气动力，仅演示惯性和路面响应')
    if contact=='envelope':warnings.add('滚圆包络为几何近似，未经轮胎标定')
    steps=6*hz+1;dt=1/hz;distance=0.
    trace=np.empty((steps,27),float)
    phase_table={}
    sections=[]
    # Contact patch follows the envelope of a rolling circle. Road geometry does not change.
    offsets=[]
    for w in wheels:
        radius=w[3];a=min(radius,.25)
        offsets.append([(j*a/16,math.sqrt(max(0,radius**2-(j*a/16)**2))-radius) for j in range(-16,17)])
    for n in range(steps):
        t=n*dt
        phase=min(1.,max(0.,(t-.75)/3))*math.pi
        accel=direction*peak*math.sin(phase)
        velocity=max(0.,v0+direction*peak*3/math.pi*(1-math.cos(phase)))
        scale=(velocity/target)**2 if target else 0.
        (fa,ra,drag),basis,src=loads(velocity)
        idx=phase_table.setdefault((basis,src),len(phase_table))
        if not sections or sections[-1]['index']!=idx:
            sections.append(dict(index=idx,start=n,basis=basis,source_ids=src))
        centre=target*(t-1.25)-wb*.5
        def road(x):
            return amplitude*.5*(1+math.cos((x-centre)*math.pi/.95)) if abs(x-centre)<.95 else 0.
        roads=[0.]*4
        for i in range(4):
            travel[i]=h+mid[i]*angle+ys[i]*tilt-u[i]
            if amplitude and (scenario!='left' or ys[i]<0):
                x=wheels[i][0]
                roads[i]=max(road(x+d)+z for d,z in offsets[i]) if contact=='envelope' and abs(x-centre)<1.21 else road(x)
        heave=fa+ra
        moment=fa*mid[0]+ra*mid[2]+cfg.mass_kg*accel*cfg.cg_mm/1000
        roll=0.;normal=[]
        for i in range(4):
            x=mid[i];y=ys[i];s=travel[i]
            stop=max(s-bump,0.)+min(s+droop,0.)
            spring=k[i]*s+damping[i]*(dh+x*da+y*dr-du[i])+arb*(s-travel[i^1])+350000*stop
            load=max(0.,norm[i]+tyre*(u[i]+roads[i]))
            normal.append(load)
            heave-=spring;moment-=spring*x;roll-=spring*y
            du[i]+=dt*(spring-load+norm[i])/mu
        trace[n]=(h,angle,tilt,*u,centre,0. if missing else scale,velocity*3.6,accel,*travel,*normal,fa,ra,drag,distance,*roads)
        distance+=velocity*dt
        dh+=dt*heave/mass;da+=dt*moment/pitch_I;dr+=dt*roll/roll_I
        h+=dt*dh;angle+=dt*da;tilt+=dt*dr
        for i in range(4):u[i]+=dt*du[i]
        if not (abs(h)<.75 and abs(angle)<.6 and abs(tilt)<.6):raise ValueError('姿态超出线性模型范围，请调整输入')
    if not np.isfinite(trace).all():raise ValueError('动态响应无效')
    clear,gaps=evaluate(p,body,trace[:,:9],cg,amplitude,scenario=='left',hz,backend,live)
    events=[];pins={x['start'] for x in sections}
    for col in (1,2,19,20,21):
        pins.update([int(trace[:,col].argmin()),int(trace[:,col].argmax())])
    def event(kind,a,b,wheel=None,key=None):
        pins.update((a,min(b,steps-1)))
        events.append(dict(kind=kind,wheel=wheel,key=key,start_step=a,end_step=b,
          start_s=a/hz,end_s=min(6,b/hz),duration_ms=(min(steps-1,b)-a)*1000/hz))
    corner=[]
    for i in range(4):
        load=trace[:,15+i];travel=trace[:,11+i]
        pins.update([int(load.argmin()),int(load.argmax()),int(travel.argmin()),int(travel.argmax())])
        corner.append(dict(wheel=ORDER[i],min_time_s=int(load.argmin())/hz,static_N=norm[i],min_N=float(load.min()),max_N=float(load.max()),
            max_compression_mm=float(max(0,travel.max())*1000),max_extension_mm=float(max(0,-travel.min())*1000),
            compression_use_pct=float(max(0,travel.max())*100/bump),extension_use_pct=float(max(0,-travel.min())*100/droop)))
        for label,mask in (('zero',load<=0),('bump',travel>bump),('droop',travel<-droop)):
            for a,b in intervals(mask):
                event(label,a,b,i)
                warnings.add('轮胎出现离地趋势' if label=='zero' else '悬架进入限位块区间')
    for item in clear['checks']:
        pins.add(item['step'])
        if item['contact']:
            key=item['key'];kind=item['kind']
            warnings.add(('原车底部' if key=='body' else key)+('存在触地风险' if kind=='road' else '存在轮胎干涉风险'))
            for a,b in intervals(gaps[key][:,int(kind=='wheel')]<=0):event(kind,a,b,item['wheel'],key)
    if clear['missing']:warnings.add('缺少已校验的零件几何 · '+', '.join(clear['missing']))
    events.sort(key=lambda x:x['start_step'])
    def frame(n):
        row=trace[n];velocity=float(row[9]);_,basis,src=loads(velocity/3.6)
        return dict(t=n/hz,step=n,kmh=velocity,accel=float(row[10]),h_mm=float(row[0]*1000),
             pitch_deg=math.degrees(row[1]),roll_deg=math.degrees(row[2]),travel_mm=(row[11:15]*1000).tolist(),
             load_pct=(row[15:19]*100/norm).tolist(),use_pct=(100*row[11:15]/np.where(row[11:15]>=0,bump,droop)).tolist(),
             wheel_mm=(row[3:7]*1000).tolist(),normal_N=row[15:19].tolist(),road_mm=(row[23:]*1000).tolist(),
             gap_mm=float(gaps['body'][n,0]*1000),centre_m=float(row[7]),distance_m=float(row[22]),
             front_N=None if missing else float(row[19]),rear_N=None if missing else float(row[20]),
             drag_N=None if missing else float(row[21]),basis=basis,source_ids=src,
             wing_mm={k:w['peak_mm']*float(row[8]) for k,w in p['wings'].items() if w['valid_small_deflection'] and not missing},
             part_mm={key:[float(q*1000) for q in x[n]] for key,x in gaps.items() if key!='body'})
    stride=hz//40
    return dict(**p,scenario=scenario,frames=[frame(n) for n in range(0,steps,stride)] if frames else [],
        keyframes={n:frame(n) for n in sorted(pins) if n%stride} if frames else {},clearance=clear,contact=contact,
        timeline=events,load_sections=sections,corners=corner,hz=hz,strict=strict,cg_x_m=cg,events=sorted(warnings),duration_s=6,
        inertia_kgm2=[pitch_I,roll_I],axle_rates_N_mm=[2*cfg.front_rate,2*cfg.rear_rate],
        min_body_gap_mm=float(gaps['body'][:,0].min()*1000),min_part_gap_mm=min((float(x[:,0].min()*1000)
            for key,x in gaps.items() if key!='body'),default=None),min_tyre_load_N=float(trace[:,15:19].min()),
        max_pitch_deg=math.degrees(abs(trace[:,1]).max()),peak_travel_mm=float(abs(trace[:,11:15]).max()*1000),
        model='七自由度垂向响应 · 同配置载荷 · 逐步净空预检 · 姿态未反馈 CFD')

