"""Independent, versioned active-aero experiments. Never publish to the CFD training catalog."""
from app.store import ROOT,DATA,WSROOT,sha,decode,digest,get,put,once,sql,now,uid,job_update,stopping,END
from app import device_mesh as mesh,convergence,ride,drag
import os,json,math,shutil,subprocess,time,re,traceback,zipfile
from pathlib import Path
from contextlib import contextmanager
import tempfile
from app.store import normalize,run_py,pack
from statistics import fmean
from typing import Literal
from pydantic import BaseModel,Field,ConfigDict

PROFILE='active-screen-v1'
STEPS=240
STATES={'stock':'A 原车','off':'B 停机','extract':'C 主抽吸','curtain':'D 气幕','both':'E 联动'}
from app.ride import Ride
class Setup(BaseModel):
    model_config=ConfigDict(extra='forbid',allow_inf_nan=False,strict=True)
    ride:Ride|None=None
    road_only:bool=False
    parts:dict=Field(default_factory=dict)
    layered:bool=False
    position_pct:float=Field(default=45.,ge=18,le=82)
    length_mm:float=Field(default=960.,ge=650,le=1600)
    width_mm:float=Field(default=840.,ge=500,le=1450)
    gap_mm:float=Field(default=50.,ge=24,le=140)
    fan_pa:float=Field(default=1200.,ge=50,le=3500)
    jet_pa:float=Field(default=1500.,ge=50,le=3500)
    efficiency:float|None=Field(default=None,ge=.1,le=1)
    speed_kmh:float=Field(default=72.,ge=0,le=240)
    resolution:Literal[1,2]=1
    exhaust:Literal['both','left','right']='both'
    curtains:Literal['all','lateral','ends','front','rear']='all'
    state:Literal['stock','off','extract','curtain','both']='both'

def inputs(vid):
    from app.vehicles import lookup,restore,STOCK,FOLDER
    row=lookup(vid)
    folder=ROOT/'work/underbody' if vid==STOCK else FOLDER/vid
    g=decode(folder/'geometry.json') if vid==STOCK else restore(vid)
    path=folder/'body.stl'
    if not path.is_file() or sha(path)!=(g.get('stl_sha256') or {}).get('body'):
        raise ValueError('请检查车身 STL 文件与车型几何签名')
    positive=lambda x:isinstance(x,(float,int)) and math.isfinite(x) and x>0
    def point(x):
        return isinstance(x,(list,tuple)) and len(x)==3 and all(isinstance(v,(float,int)) and math.isfinite(v) for v in x)
    wheels=g.get('wheels') or {}
    if set(wheels)!={'fl','fr','rl','rr'} or not positive(g.get('wheelbase_m')) or not all(
            isinstance(w,dict) and point(w.get('center_m')) and positive(w['center_m'][2]) and
            positive(w.get('width_m')) and positive(w.get('radius_m')) for w in wheels.values()):
        raise ValueError('请先完成四轮和车轴标定，包括轮心、宽度、半径和轴距')
    bounds=g.get('body_bounds_m') or []
    if len(bounds)!=2 or not all(map(point,bounds)) or not all(x<y for x,y in zip(*bounds)) or not positive(g.get('area_m2')):
        raise ValueError('请先补齐车身边界和正投影面积')
    return row['name'],g,path

@contextmanager
def fitted(vid,g,body,p):
    if not p.get('parts'):
        yield g,body
        return
    with tempfile.TemporaryDirectory(prefix='xa-hybrid-') as tmp:
        out=run_py('app.refit',payload=pack(dict(vehicle_id=vid,parts=p['parts'],export=tmp)))
        report=json.loads(out.strip().splitlines()[-1])
        if not report['valid']:raise ValueError(report['error'])
        geom=decode(Path(tmp)/'geometry.json')
        path=Path(tmp)/'body.stl'
        if (report['body']!=g['stl_sha256']['body'] or geom['variant']['parameters']!=p['parts']
            or sha(path)!=geom['stl_sha256']['body']):raise ValueError('联合装配几何签名不符')
        yield geom,path

def group_key(vid,g,p):
    return digest([PROFILE,vid,g['stl_sha256'],g['wheelbase_m'],g['area_m2'],g['wheels'],
        {k:v for k,v in p.items() if k!='state'},STEPS,sha(ROOT/'app/ride.py') if p.get('ride') else '',sha(ROOT/'app/device_mesh.py'),sha(ROOT/'app/device.py'),sha(ROOT/'app/drag.py'),
        [sha(ROOT/('app/'+n+'.py')) for n in ('geometry','fit_geometry','refit','stl_mount','spec')] if p.get('parts') else []])

def history(group):
    with sql() as c:
        rows=c.execute("""select payload from job where payload->>'device_group'=%s
             and state in ('queued','running','leased','completed') order by created_at""",(group,)).fetchall()
    return {j['device']['state']:j for j, in rows}

def preflight(vid,params):
    p=Setup.model_validate(params).model_dump()
    p['parts']=normalize(p['parts'])
    p['layered']=p['layered'] or bool(p['parts'])
    if p.get('ride'):
        p['layered']=True
        return ride_checks(vid,p,[p['speed_kmh']])[0]
    if p['road_only'] or p['speed_kmh']>200:raise ValueError('常规风道范围为 0–200 km/h')
    name,g,body=inputs(vid)
    with fitted(vid,g,body,p) as (actual,stl):
        plan=mesh.layout(actual,stl,p)
        plan['fitted_sha']=actual['stl_sha256']['body']
        if plan['valid']:
            _,cells,_,_,boxes=mesh.grid(actual,stl,p,plan)
            plan.update(boxes=boxes,cells=int((cells==0).sum()))
    group=group_key(vid,g,p)
    return dict(profile=PROFILE,vehicle_id=vid,name=name,params=p,group=group,steps=STEPS,
        geometry_sha=g['stl_sha256']['body'],air_density=1.2,wheelbase_m=g['wheelbase_m'],
        mesh_note=('联合装配分层网格' if p['layered'] else '全车柱状包络')+' · 等效旋转轮 · 单相稳态 SST · 零偏航 · 理想定压升 · 仅作趋势试验',
        slot_width_mm=[p['length_mm']/18,p['width_mm']/16],**plan)

def ride_checks(vid,p,speeds):
    name,g,body=inputs(vid)
    out=[];mesh_counts={}
    if p['road_only'] and p['state']!='stock':raise ValueError('无风道模式不可开启风机')
    with fitted(vid,g,body,p) as (actual,stl):
        plan=mesh.layout(actual,stl,p)
        if not plan['valid']:raise ValueError(' / '.join(plan['issues']))
        probe=ride.probes(actual,stl)
        for v in speeds:
            cfg=dict(p,speed_kmh=v)
            if (p['road_only'] and not 20<=v<=240) or (not p['road_only'] and not 0<=v<=200):
                raise ValueError('车速超出所选计算模式范围')
            try:
                st=ride.pose(cfg['ride'],v,g['wheelbase_m'])
                ride.inspect(actual,probe,plan,st,not p['road_only'])
                k=st['h'],st['s']
                if k not in mesh_counts:
                    _,cells,_,_,boxes=mesh.grid(actual,stl,cfg,plan,st)
                    mesh_counts[k]=int((cells==0).sum()),boxes
            except ValueError as exc:raise ValueError(f'{v:g} km/h · {exc}') from exc
            n,boxes=mesh_counts[k]
            out.append(dict(profile=ride.VERSION,vehicle_id=vid,name=name,params=cfg,group=group_key(vid,g,cfg),
                steps=STEPS,geometry_sha=g['stl_sha256']['body'],air_density=1.2,wheelbase_m=g['wheelbase_m'],
                pose=st,cells=n,boxes=boxes,mesh_note='姿态网格 · 车轮接地 · 道路纵向阻力 · 稳态 SST',**plan))
    return out

def contrasts(results,speed):
    results={s:r for s,r in results.items() if r.get('equilibrium_ok',True)}
    out=[]
    for ref,b,label in [('stock','off','硬件代价'),('off','both','通电变化'),('stock','both','整套变化'),
                        ('extract','both','加入气幕'),('off','extract','单独抽吸'),('off','curtain','单独气幕'),
                        ('curtain','both','加入主抽吸')]:
        if ref not in results or b not in results:continue
        a,c=results[ref],results[b]
        vals={k:c['values'][k]-a['values'][k] for k in convergence.FIELDS}
        delta_e=None if any(r.get('electric_W') is None for r in (a,c)) else c['electric_W']-a['electric_W']
        out.append(dict(reference=ref,candidate=b,label=label,values=vals,drag_power_W=vals['drag_N']*speed/3.6,
            electric_W=delta_e,trends={k:convergence.compare(a,c,k) for k in convergence.FIELDS}))
    if all(k in results for k in ('both','extract','curtain','off')):
        vals={k:sum(results[s]['values'][k]*m for s,m in [('both',1),('extract',-1),('curtain',-1),('off',1)]) for k in convergence.FIELDS}
        out.append(dict(label='耦合 E−C−D+B',values=vals))
    return out

def summary(group,speed):
    found=history(group)
    jobs={s:dict(job_id=j['job_id'],stage=j['stage'],step=j['step']) for s,j in found.items()}
    results={s:get('device_result',j['job_id']) for s,j in found.items() if j['stage']=='completed'}
    return dict(states=STATES,existing=jobs,missing=[s for s in STATES if s not in found],results=results,
        comparisons=contrasts(results,speed),engineering_release=False,training_eligible=False)

def budget(vid,params):
    a=preflight(vid,params)
    with sql() as c:
        refs=[] if a['params']['parts'] else [dict(id=t,name=n) for t,n in c.execute("select id,data->>'title' from record where kind='device_evidence' and data->>'vehicle_id'=%s and data->>'geometry_sha'=%s",(vid,a['geometry_sha']))]
    return {**a,**summary(a['group'],a['params']['speed_kmh']), 'evidence':refs}

def result(jid):
    if jid.startswith('proof-'):return get('device_evidence',jid)
    j=get('job',jid)
    if not j.get('device_group'):raise ValueError('非主动装置任务')
    return dict(job=j,**summary(j['device_group'],j['device']['speed_kmh']))

def submit(vid,params,key,expected=''):
    a=preflight(vid,params)
    if not a['valid']:raise ValueError(' / '.join(a['issues']))
    group=a['group'];p=a['params']
    if expected and expected!=group:raise ValueError('车模或配置已变，重新预检')
    dk=digest([group,p['state']])
    return once(key,['device_submit',dk],lambda c:enqueue(c,a))

def enqueue(c,a,batch=''):
    vid,group,p=a['vehicle_id'],a['group'],a['params']
    dk=digest([group,p['state']])
    if stopping(c):raise ValueError('SERVICE_STOPPING')
    c.execute('select pg_advisory_xact_lock(hashtextextended(%s,0))',(dk,))
    found=c.execute("""select payload from job where dedupe_key=%s and state in
      ('queued','running','leased','completed') limit 1""",(dk,)).fetchone()
    if found and found[0].get('cancel'):raise ValueError('正在取消同工况，请稍后重试')
    if found:return dict(found[0],deduplicated=True)
    jid=uid('fan')
    label='A 无风道' if p.get('parts') and p['state']=='stock' else STATES[p['state']]
    elastic=p.get('ride') and p['ride']['mode']=='elastic'
    title=a['name']+(' · 联合装配 ' if p.get('parts') else ' · 风道 ')+label
    if p.get('ride'):
        st=ride.pose(p['ride'],p['speed_kmh'],a['wheelbase_m'])
        title=a['name']+' · 姿态 '+('无风道' if p['road_only'] else label)+f" · {st['yaw_deg']:+.1f}° · {st['height_mm']:+.0f} mm"
    j=dict(job_id=jid,performance_id=batch,name=title+f" · {p['speed_kmh']:g} km/h",
        mode='solve',backend='cpu',device=p,device_group=group,device_key=dk,profile=ride.VERSION if p.get('ride') else PROFILE,vehicle_id=vid,
        assembly_id=None,revision_id=None,compare_to=None,created=now(),updated=now(),stage='queued',
        run_id=None,step=0,total_steps=STEPS*(ride.MAX_PASSES if elastic else 1),cached=False)
    return put('job',jid,j,c)

def series(path,n,col):
    rows=[]
    for l in path.read_text().splitlines():
        if not l or l.startswith('#'):continue
        raw=l.replace('(',' ').replace(')',' ').split()
        if float(raw[0])!=len(rows)+1:raise ValueError('迭代步缺失 '+path.name)
        rows.append(float(raw[col]))
    if len(rows)!=n or not all(math.isfinite(v) for v in rows):raise ValueError('场量记录无效 '+path.name)
    return rows

def analyse(folder,meta,p,g,solver_log,check_log):
    n=meta['steps'];post=folder/'postProcessing'
    flow=lambda k:series(next((post/('flux_'+k)/'0').glob('*.dat')),n,1)
    fx=series(post/'loads/0/force.dat',n,1);fz=series(post/'loads/0/force.dat',n,3)
    my=series(post/'loads/0/moment.dat',n,2)
    last=min(100,n//2);avg=lambda v:fmean(v[-last:])
    issues=['阶梯几何、理想风机与稳态假设，未实测标定']
    devices={};reaction=moment=power=rx=roll=yaw_m=0.
    st=meta.get('pose')
    for (name,a),(dz,dm,dx,dr,dy) in zip(meta['fans'].items(),ride.loads(meta['fans'],st)):
        q=flow(name+'0')
        reaction+=dz;moment+=dm;rx+=dx;roll+=dr;yaw_m+=dy
        devices[name]=dict(**a,flow_m3s=avg(q),min_flow_m3s=min(q[-last:]),fluid_W=avg(q)*a['pa'],reaction_down_N=dz,reaction_x_N=dx)
        if a['pa'] and min(q[-last:])<=0:
            devices[name]['fluid_W']=None
            issues.append(name+' 有回流，功率不可用')
        power+=avg(q)*a['pa']
    invalid_power=len(issues)>1
    boundaries=['inlet','outlet','far']+(['sideLeft','sideRight'] if st and st['crosswind_ms'] else [])
    flux={k:flow(k) for k in boundaries}
    imbalance=fmean(abs(sum(row)) for row in list(zip(*flux.values()))[-last:])
    ratio=imbalance/max(sum(max(0,-avg(x)) for x in flux.values()),1e-8) if p['speed_kmh'] else None
    if ratio is None:issues.append('静止工况仅列绝对质量不平衡')
    elif ratio>.01:issues.append('质量不平衡超过 1%')
    rows=[];L=g['wheelbase_m']
    for t in range(n):
        d=reaction-fz[t];m=moment+my[t]
        rows.append([t+1,d/2-m/L,d/2+m/L,d,fx[t]+rx,m])
    stable=convergence.evaluate(rows,L,n)
    values={k:fmean(x[i+1] for x in rows[-last:]) for i,k in enumerate(convergence.FIELDS)}
    if not all(math.isfinite(v) for v in values.values()) or abs(values['down_N']-values['front_down_N']-values['rear_down_N'])>1e-6:
        raise ValueError('轴载未闭合')
    if st:
        fy=series(post/'loads/0/force.dat',n,2)
        mx=series(post/'loads/0/moment.dat',n,1);mz=series(post/'loads/0/moment.dat',n,3)
        values.update(ride.axes(values['drag_N'],avg(fy),avg(mx)+roll,avg(mz)+yaw_m,st))
    q=st['q_Pa'] if st else .6*(p['speed_kmh']/3.6)**2
    ref=q*g['area_m2']
    coeffs=drag.coefficients(values['drag_N'],q,g['area_m2'],values.get('drag_wind_N'))
    split=None
    raw=(post/'loads/0/force.dat').read_text()
    if 'pressure_x' in raw or 'viscous_x' in raw:
        pressure,viscous=drag.table(raw,n,['pressure_x','viscous_x'])
        split=drag.components(values['drag_N'],avg(pressure),avg(viscous),q,g['area_m2'],rx)
    residuals=[float(x) for x in re.findall('Solving for p, Initial residual = ([^,]+)',solver_log)]
    if not residuals or not math.isfinite(residuals[-1]):raise ValueError('缺少压力残差证据')
    if residuals[-1]>.001:issues.append('压力初始残差高于 0.001')
    if 'nonManifoldPoints' in check_log:issues.append('车身阶梯网格存在共边点')
    eta=p.get('efficiency')
    return dict(profile=ride.VERSION if st else PROFILE,params=p,pose=st,steps=n,
        flux_m3s={key:avg(x) for key,x in flux.items()},reaction_x_N=rx,
        **coeffs,drag_components=split,area_m2=g['area_m2'],Cy=values['side_N']/ref if ref and st else None,window=[n-last+1,n],values=values,
        pressure_residual=residuals[-1],
        Cl=-values['down_N']/ref if ref else None,fluid_W=None if invalid_power else power,
        electric_W=None if invalid_power else (0. if not power else power/eta if eta else None),
        dynamic_pressure_Pa=q,reaction_down_N=reaction,reaction_pitch_Nm=moment,wall_down_N=-avg(fz),fans=devices,
        cell_count=meta['cell_count'],mass_error_kgs=1.2*imbalance,mass_error_ratio=ratio,
        stability=stable,warnings=issues+stable['issues'],engineering_release=False,training_eligible=False,
        quality='EXPERIMENTAL_ONLY',chart=rows[::max(1,n//120)]+[rows[-1]])

def execute(j):
    """One CPU job under the ordinary exclusive lease; no campaign or publication callback."""
    from app.worker import Cancelled,tail
    from app.publication import upload
    jid=j['job_id'];p=j['device'];vid=j['vehicle_id']
    if not re.fullmatch('fan-[a-f0-9]{14}',jid):raise ValueError('Invalid device job id')
    log=DATA/'jobs'/jid;log.mkdir(exist_ok=True)
    case=WSROOT/jid
    elastic=bool(p.get('ride') and p['ride']['mode']=='elastic')
    cycle=1;work=case
    def check():
        if get('job',jid).get('cancel'):raise Cancelled
    def stage(k,text):
        check();job_update(jid,stage=k,ride_pass=cycle if elastic else 0)
        (log/(k+'.log')).write_text(text+'\n',encoding='utf8')
    def phase(k,program):
        stage(k,program)
        path=log/(k+'.log')
        runner="""source /usr/lib/openfoam/openfoam2412/etc/bashrc
cd /home/aero/aero-runs/$1 || exit 2
test "$WM_PROJECT_VERSION" = v2412 || exit 2
nice -n 12 timeout 7200 "$2" &
pid=$!
while kill -0 "$pid" 2>/dev/null; do
  if test -f cancel; then kill -TERM "$pid"; break; fi
  sleep 1
done
wait "$pid"
"""
        args=['wsl.exe','-d','AeroUbuntu','-u','aero','--exec','/bin/bash','-c',runner,'xa',work.relative_to(WSROOT).as_posix(),program]
        marker=log/'wsl-stage.json'
        with path.open('ab') as f:
            with subprocess.Popen(args,stdout=f,stderr=subprocess.STDOUT,creationflags=0x8000000) as proc:
                marker.write_text(json.dumps({'pid':proc.pid,'stage':k}))
                try:
                    while proc.poll() is None:
                        if get('job',jid).get('cancel'):(work/'cancel').touch()
                        if k=='solving':
                            ticks=re.findall('^Time = ([0-9]+)',tail(path,18000),re.M)
                            if ticks:job_update(jid,step=(cycle-1)*STEPS+int(ticks[-1]))
                        time.sleep(2)
                finally:
                    if proc.poll() is None:(work/'cancel').touch();proc.wait()
                    marker.unlink(missing_ok=True)
        check()
        if proc.returncode:raise ValueError(tail(path,620))
        return path.read_bytes().decode('utf8','replace')
    try:
        name,g,body=inputs(vid)
        if j['device_group']!=group_key(vid,g,p):raise ValueError('装配或求解版本已变化')
        if shutil.disk_usage(WSROOT).free<(8 if elastic else 4)*1024**3:raise ValueError('WSL 磁盘空间不足')
        case.mkdir()
        trace=[];extra=[0.,0.]
        with fitted(vid,g,body,p) as (actual,stl):
            for cycle in range(1,(ride.MAX_PASSES if elastic else 1)+1):
                if elastic:
                    work=case/f'pass-{cycle}';work.mkdir()
                    job_update(jid,step=(cycle-1)*STEPS,ride_pass=cycle)
                stage('meshing','姿态、车轮、底板与流道' if p.get('ride') else '车身投影、通道、喷口、支架与风机面')
                meta=mesh.build(work,p,actual,stl,STEPS,extra) if elastic else mesh.build(work,p,actual,stl,STEPS)
                meta['fitted_sha']=actual['stl_sha256']['body']
                (work/'device.json').write_text(json.dumps(dict(params=p,metadata=meta,wheelbase_m=g['wheelbase_m'],sha=g['stl_sha256']),allow_nan=False),encoding='utf8')
                (log/'meshing.log').write_text('cells: '+str(meta['cell_count'])+'\n'+json.dumps(meta,ensure_ascii=False),encoding='utf8')
                test=phase('mesh_check','checkMesh')
                if 'Mesh OK.' not in test or not re.search(r'Number of regions:\s+1\b',test):raise ValueError('网格或流道连通性检查未通过')
                solve=phase('solving','simpleFoam')
                stage('postprocessing','流量、风机反力、力矩与前后轴载荷')
                r=analyse(work,meta,p,g,solve,test)
                if not elastic:break
                for k in ('mesh_check','meshing','solving'):
                    shutil.copyfile(log/(k+'.log'),log/f'pass-{cycle}-{k}.log')
                extra,error=ride.next_travel(p['ride'],r['values'],extra)
                trace.append(dict(cycle=cycle,pose=meta['pose'],values=r['values'],error_mm=error,
                                  warnings=r['warnings'],pressure_residual=r['pressure_residual']))
                (log/'suspension.log').write_text(json.dumps(trace,ensure_ascii=False,indent=2),encoding='utf8')
                if error<=ride.TOL_MM:break
        if trace:
            r.update(suspension=trace,equilibrium_ok=error<=ride.TOL_MM)
            if not r['equilibrium_ok']:r['warnings'].append('悬架与气动力尚未平衡，不参加曲线比较')
            if any(len(step['warnings'])>1 for step in trace):r['warnings'].append('悬架迭代存在气动质量警告，仅供趋势分析')
        stage('verifying','核对载荷与原始场归档')
        r['slice']=gap_field(work,meta,STEPS)
        r['fitted_sha']=meta['fitted_sha']
        r.update(vehicle_id=vid,job_id=jid,group=j['device_group'],geometry_sha=g['stl_sha256']['body'])
        (log/'report.json').write_text(json.dumps(r,ensure_ascii=False,allow_nan=False),encoding='utf8')
        with zipfile.ZipFile(log/'device.zip','w',zipfile.ZIP_DEFLATED,compresslevel=1) as z:
            for f in case.rglob('*'):
                if f.is_file():z.write(f,f.relative_to(case).as_posix())
        check()
        r['archive_sha256']=sha(log/'device.zip')
        upload(log)
        check()
        put('device_result',jid,r)
        job_update(jid,stage='completed',step=cycle*STEPS,total_steps=cycle*STEPS,quality=r['quality'],device_summary=r['values'])
    except Cancelled:job_update(jid,stage='cancelled')
    except Exception as exc:
        (log/'failure.log').write_text(traceback.format_exc(),encoding='utf8')
        job_update(jid,stage='failed',code='DEVICE_TEST',failed_at=get('job',jid)['stage'],error=str(exc)[-480:])
    finally:
        if case.is_dir() and case.resolve().parent==WSROOT.resolve() and get('job',jid)['stage'] in ('completed','cancelled'):
            shutil.rmtree(case)

def gap_field(folder,meta,step):
    """A single field snapshot; distinct from the force averaging window."""
    np=mesh.np
    f=(folder/str(step)/'p').read_text(encoding='ascii')
    m=re.search(r'internalField\s+nonuniform\s+List<scalar>\s+(\d+)\s*\(',f)
    uniform=re.search(r'internalField\s+uniform\s+([-+0-9.eE]+)\s*;',f)
    if uniform:
        values=np.full(meta['cell_count'],float(uniform[1]))
    elif m and int(m[1])==meta['cell_count']:
        values=np.fromstring(f[m.end():f.index(')',m.end())],sep=' ')
    else:raise ValueError('压力场尺寸或类型无效')
    if len(values)!=meta['cell_count'] or not np.isfinite(values).all():raise ValueError('压力场损坏')
    a=meta['probe']
    return dict(step=step,z_m=a['z_m'],z_range_m=a.get('z_range_m'),pressure_Pa=(1.2*values[np.array(a['ids'])]).round(3).tolist())
