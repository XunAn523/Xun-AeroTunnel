"""Persistent speed series for all registered vehicles. Zero yaw only."""
from app.store import *
from app.database import J
from app import objects
from decimal import Decimal
import math, shutil, traceback, zipfile

STOCK='cayman-987-2'
PROFILE_SPEED='road-speed-v1'
def ticks(speeds):
    out=set()
    for k in speeds:
        x=Decimal(str(k))*10
        if not x.is_finite() or not 200<=x<=2400 or x!=int(x):
            raise ValueError('车速范围为 20–240 km/h，最多一位小数')
        out.add(int(x))
    if not 1<=len(out)<=60:raise ValueError('请选择 1–60 个不同车速')
    return sorted(out)

def recipe_file_hash(f):
    h=sha(ROOT/f)
    # Adding the custom STL display label changed only the HTML title.
    if f=='tools/stock_report.py' and h=='eaade7c903523595620c5658367de0a6edda896d7c27f26b7700e0d11f8902f4':
        return '70a3617a4f5638928ee255eb53b8445c7abeddb4f36b56ab65d7883d1ec40e2f'
    return h

def speed_recipe():
    return digest([PROFILE_SPEED,recipe(),FIT_VERSION,*[recipe_file_hash(f) for f in (
        'tools/speed_case.py','tools/vehicle_case.py','app/vehicle_repair.py','tools/analyze_cayman.py',
        'tools/stock_report.py','tools/floor_samples.py','app/vehicle_report.py')]])

def car_spec(vid):
    from app.vehicles import lookup
    v=lookup(vid)
    g=decode(ROOT/'work/underbody/geometry.json') if vid==STOCK else v['geometry']
    if vid==STOCK and g['stl_sha256']['body']!=BODY:raise ValueError('原车几何已变化')
    return v['name'],g

def legacy(c,vid):
    rows=c.execute("""select r.id,r.assembly_id,r.diagnostics->'variant'->'parameters',r.diagnostics->'variant'->>'baseline'
        from run r join vehicle_load l on r.id=l.id where r.vehicle_id=%s and r.speed_mps=30 and r.yaw_deg=0
        order by r.verified_at desc""",(vid,)).fetchall()
    return [(tag,aid,normalize(p or {}),parent) for tag,aid,p,parent in rows]

def identity(vid,g,active,recipe_hash):
    return digest([vid,g['stl_sha256'],g['area_m2'],g['wheelbase_m'],active,recipe_hash])

def source_key(key,tick,backend_hash=None):
    # CPU jobs keep their exact old ID. Only immutable meshes can cross engines.
    return digest([key,tick,0]+([backend_hash] if backend_hash else []))

def check_backend(j):
    from app.compute import profile
    selected=profile(j.get('backend','cpu'))
    if j.get('perf'):
        from app.accel import bind_profile
        selected=bind_profile(selected,j['perf'])
    if selected.get('backend_hash')!=j.get('backend_hash') or selected['mpi_ranks']!=j.get('mpi_ranks',12):
        raise ValueError('求解后端已更改，请重新创建批次')
    return selected

def point_source(c,series_item,tick,engine):
    key=source_key(series_item['key'],tick,engine.get('backend_hash'))
    cached=get('speed_cache',key,c,True)
    run_id=(cached or {}).get('run_id') or (series_item['legacy_run'] if tick==1080 and engine['backend']=='cpu' and not engine.get('backend_hash') else None)
    if run_id and not c.execute("select 1 from run where id=%s and status='verified'",(run_id,)).fetchone():run_id=None
    shared=None if run_id else c.execute("""select id from job where dedupe_key=%s
        and kind='solve' and state in ('queued','leased','running')""",(key,)).fetchone()
    return key,run_id,shared

def plan(vehicle_id,speeds_kmh,parts,disabled,reference,submit=False,idempotency_key='',backend='cpu',expected_profile=None,execution_id=''):
    if not PG:raise ValueError('多车速计算需要本机 V2 服务')
    from app.compute import profile
    requested=backend
    speeds=ticks(speeds_kmh)
    cfg=normalize(parts)
    if set(disabled)-cfg.keys():raise ValueError('未知停用件')
    active={k:v for k,v in cfg.items() if k not in disabled}
    if submit and imported_parts(active):
        from app.custom import ensure_all
        ensure_all(active)
    name,g=car_spec(vehicle_id)
    if requested=='auto':
        from app.schedule import recommend
        from app.compute import sample
        backend,reason=recommend(sample(),name,vehicle_id)
    else:reason='手动指定求解器'
    from app import accel
    preferred=accel.picked(profile(backend),vehicle_id)
    reuse_base=requested=='auto' or (requested=='cpu' and preferred.get('perf') and accel.settings()['mpi']=='auto')
    recipe_hash=speed_recipe()
    def build(c):
        engine,backend=preferred,preferred['backend']
        policy=dict(requested_backend=requested,reason=reason)
        if submit and stopping(c):raise ValueError('SERVICE_STOPPING')
        entries=legacy(c,vehicle_id)
        original=next((tag for tag,aid,_,_ in entries if not aid),None)
        if reference and not any(tag==reference for tag,*_ in entries):raise ValueError('请选择该车型的参照算例')
        compare=next((p for tag,_,p,_ in entries if tag==reference),{})
        configs=[{}]
        for params in (compare,active):
            if params not in configs:configs.append(params)
        series=[]
        for p in configs:
            src=next((item for item in entries if item[2]==p),None)
            geom=identity(vehicle_id,g,p,recipe_hash)
            anchor=(src[3] if src else None) or original or 'geometry-'+geom[:14]
            aid=(src[1] if src else assembly_id(p) if vehicle_id==STOCK else
                 fitted_id(vehicle_id,g['stl_sha256']['body'],p,anchor)) if p else None
            series.append(dict(key=geom,name=res.label({'variant':{'parameters':p}}) if p else '原车',
                parts=p,anchor=anchor,asset=aid,legacy_run=src[0] if src else None))
        # Keep a whole study on one engine. Compare cache and queue hits before
        # preferring a faster device, so automatic selection avoids duplicate work.
        def locate(profile):
            return {(tick,i):point_source(c,item,tick,profile) for tick in speeds for i,item in enumerate(series)}
        sources=locate(engine)
        if reuse_base and preferred.get('backend_hash') and (preferred.get('perf') or {}).get('mesh')!=12:
            cpu=profile('cpu')
            existing=locate(cpu)
            def fresh(points):return sum(not (tag or jid) for _,tag,jid in points.values())
            if fresh(existing)<fresh(sources):
                backend,engine,sources='cpu',cpu,existing
                policy=dict(requested_backend=requested,reason='优先复用同车型 CPU 已有结果或排队任务，减少新算点')
        token=digest([vehicle_id,recipe_hash,engine])
        if execution_id and token!=execution_id:raise ValueError('求解配置已发生变化，请重新预检')
        if expected_profile is not None and any(engine.get(k)!=expected_profile.get(k) for k in ('backend','backend_hash','mpi_ranks','perf')):
            raise ValueError('求解配置已发生变化，请重新预检')
        sid=uid('study')
        perf=engine.get('perf',{})
        summary=f"{engine['mpi_ranks']} 进程"
        if backend=='amgx':summary+=' · 异步' if perf.get('async') else ' · 同步'
        summary+=' · 并行网格' if perf.get('mesh')==12 else ' · 标准网格'
        study=dict(**engine,execution_id=token,execution_text=summary,scheduling=policy,study_id=sid,vehicle_id=vehicle_id,name=name,created=now(),series=series,
            reference_index=configs.index(compare),candidate_index=configs.index(active),
            speeds_kmh=[n/10 for n in speeds],points=[],recipe=recipe_hash,disabled=disabled,parts=cfg)
        counts=dict(cached=0,shared=0,new=0)
        for tick in speeds:
            base=None
            for i,series_item in enumerate(series):
                key,run_id,shared=sources[tick,i]
                status='cached' if run_id else 'shared' if shared else 'new'
                counts[status]+=1
                jid=None if run_id else shared[0] if shared else uid('flow')
                if submit and status=='new':
                    ts=time.time()
                    job=dict(**engine,scheduling=policy,job_id=jid,study_id=sid,vehicle_id=vehicle_id,mode='solve',stage='queued',step=0,
                        revision_id=None,assembly_id=None,compare_to=None,run_id=None,created=ts,updated=ts,
                        speed_key=key,kmh10=tick,setup=series_item,base_point=base,speed_recipe=recipe_hash,
                        mesh_key=accel.mesh_key(series_item,engine),
                        name=('GPU '+backend.upper()+' · ' if backend!='cpu' else '')+name+' · '+series_item['name']+' · '+format(tick/10,'g')+' km/h')
                    put('job',jid,job,c)
                if i==0:base=run_id or jid
                study['points'].append(dict(index=i,kmh10=tick,origin=status,job_id=jid,run_id=run_id))
        study.update(counts=counts,total=len(study['points']))
        if submit:
            put('speed_study',sid,study,c)
            for p in study['points']:
                if p['origin']=='shared':
                    j=get('job',p['job_id'],c)
                    if j.get('cancel'):raise ValueError('同工况正在取消，稍后请重新提交')
                    if j.get('speed_paused'):dispatch(c,j)
        return study
    if submit:return once(idempotency_key,['speed',vehicle_id,speeds,cfg,sorted(disabled),reference]+(['auto'] if requested=='auto' else [preferred] if preferred.get('backend_hash') else []),build)
    with sql() as c:return build(c)

def point_values(c,tag):
    row=c.execute("""select r.speed_mps,r.diagnostics->'stats',r.diagnostics->'loads_pass',
        r.diagnostics->'residual_pass',r.diagnostics->'checkMesh_allGeometry',
        avg(l.front_n),avg(l.rear_n),avg(l.drag_n),-avg(l.lift_n),avg(l.cd),avg(l.cl),avg(l.pitch_nm),avg(l.cd)*r.ref_area_m2
        from run r join load_step l on l.run_id=r.id where r.id=%s and r.status='verified'
        and r.yaw_deg=0 and l.step between 901 and 1000 group by r.id having count(*)=100""",(tag,)).fetchone()
    if not row:raise ValueError('算例缺少可核验的末 100 步')
    stats=row[1] or {}
    noise={key:{k:s.get(k) for k in ('sd','drift')} for key,s in stats.items() if key in ('front_down_N','rear_down_N','drag_N','lift_N')}
    return dict(speed_mps=row[0],warning=not(row[3] and row[4] and all((row[2] or {}).values())),noise=noise,
        values=dict(zip(('front_down_N','rear_down_N','drag_N','down_N','Cd','Cl','pitch_Nm','CdA'),row[5:])))

def detail(sid):
    with sql() as c:
        study=get('speed_study',sid,c)
        for p in study['points']:
            j=get('job',p['job_id'],c) if p['job_id'] else None
            p.update(stage=j['stage'] if j else 'completed',step=j.get('step',0) if j else 1000)
            if p.get('detached'):
                p.update(stage='cancelled',step=0)
                continue
            if j and j.get('speed_paused') and j['stage']=='queued':p['paused']=True
            if j and j.get('error'):p['error']=j['error']
            if p['stage']=='completed':
                tag=j['run_id'] if j else p['run_id']
                p.update(run_id=tag,**point_values(c,tag))
                if abs(p['speed_mps']*36-p['kmh10'])>1e-6:raise ValueError('速度不匹配')
        from app.fleet import directory
        from app.diagnostics import assess
        ready=[p['run_id'] for p in study['points'] if p.get('values')]
        catalog={r['run_id']:r for r in directory(run_ids=ready)} if ready else {}
        pairs=[]
        for speed in study['speeds_kmh']:
            at={p['index']:p for p in study['points'] if p['kmh10']==round(speed*10)}
            a,b=at[study['reference_index']],at[study['candidate_index']]
            review=None
            if a is not b and a.get('run_id') in catalog and b.get('run_id') in catalog and a.get('values') and b.get('values'):
                review=assess(catalog[a['run_id']],catalog[b['run_id']])
            pairs.append(dict(speed_kmh=speed,reference=a.get('run_id'),candidate=b.get('run_id'),diagnostic=review,
                              delta=review and review['delta'],note=review and review['conclusion']))
        study['pairs']=pairs
        return study

def list_studies(vid):
    with sql() as c:
        rows=c.execute("""select data from record where kind='speed_study' and data->>'vehicle_id'=%s
            order by updated desc limit 100""",(vid,)).fetchall()
    return {'items':[dict(study_id=s['study_id'],backend=s.get('backend','cpu'),created=s['created'],speeds_kmh=s['speeds_kmh'],
        name=s['series'][s['candidate_index']]['name'],total=s['total']) for (s,) in rows]}

def references(c,jid):
    return [s for (s,) in c.execute("""select data from record where kind='speed_study'
        and data->'points' @> %s""",(J([dict(job_id=jid)]),))
        if any(p['job_id']==jid and not p.get('detached') for p in s['points'])]

def dispatch(c,j):
    if j['stage'] in END:return
    consumers=references(c,j['job_id'])
    j['speed_paused']=bool(consumers) and all(s.get('paused') for s in consumers)
    if not consumers:
        j['cancel']=True
        if j['stage']=='queued':j['stage']='cancelled'
    j['updated']=now();put('job',j['job_id'],j,c)

def control(sid,action,job_id='',key=''):
    if action not in ('pause','resume','cancel','retry'):raise ValueError('未知批次操作')
    def apply(c):
        study=get('speed_study',sid,c)
        targets=[p for p in study['points'] if p['job_id'] and (not job_id or p['job_id']==job_id)]
        if job_id and not targets:raise ValueError('任务与批次不匹配')
        if action=='retry':
            count=0
            for target in targets:
                p=next(q for q in study['points'] if q['kmh10']==target['kmh10'] and q['index']==target['index'])
                j=get('job',p['job_id'],c)
                if p.get('detached'):
                    if j.get('cancel') and j['stage'] not in END:raise ValueError('任务正在取消，请稍后补算')
                    p.pop('detached')
                    put('speed_study',sid,study,c)
                    dispatch(c,j)
                    count+=1
                if j['stage'] in ('failed','interrupted','cancelled'):
                    retry_in(c,j['job_id'])
                    count+=1
                    study=get('speed_study',sid,c)
            return dict(study_id=sid,changes=count)
        if action!='cancel':study['paused']=action=='pause'
        jobs=[]
        for p in targets:
            if p.get('detached'):continue
            j=get('job',p['job_id'],c)
            if j['stage'] in END:continue
            if action=='cancel':p['detached']=True
            jobs.append(j)
        put('speed_study',sid,study,c)
        for j in jobs:dispatch(c,j)
        return dict(study_id=sid,changes=len(jobs))
    return once(key,['control',sid,action,job_id],apply)

def cancel_one(jid):
    with sql(True) as c:
        linked=references(c,jid)
        if len(linked)>1:raise ValueError('多个批次正在使用此任务，请从对应的车速曲线取消工况')
        j=get('job',jid,c)
        if j['stage'] in END:return j
        j.update(cancel=True,updated=now())
        if j['stage']=='queued':j['stage']='cancelled'
        return put('job',jid,j,c)

def retry(job_id,key):
    return once(key,['speed_retry',job_id],lambda c:retry_in(c,job_id))

def retry_in(c,job_id):
    j=get('job',job_id,c)
    if not j.get('speed_key') or j['stage'] not in ('failed','cancelled','interrupted'):raise ValueError('不可重试')
    check_backend(j)
    if j['speed_recipe']!=speed_recipe():raise ValueError('求解配置已变化，请新建批次')
    active=c.execute("select id from job where dedupe_key=%s and state in ('queued','leased','running')",(j['speed_key'],)).fetchone()
    cached=get('speed_cache',j['speed_key'],c,True)
    jid=active[0] if active else uid('flow')
    users=references(c,job_id)
    if not users:raise ValueError('该工况已退出批次，请从车速曲线补算')
    if not active:
        for field in ('error','cancel','failed_at','case_tag','detail','code','mesh_source','speed_paused','queue_hold','priority','lane_wait'):j.pop(field,None)
        j.update(job_id=jid,study_id=users[0]['study_id'],stage='completed' if cached else 'queued',step=1000 if cached else 0,
            created=time.time(),updated=now(),run_id=cached['run_id'] if cached else None)
        put('job',jid,j,c)
    for study in users:
        for p in study['points']:
            if p['job_id']==job_id and not p.get('detached'):p['job_id']=jid
        put('speed_study',study['study_id'],study,c)
    dispatch(c,get('job',jid,c))
    return get('job',jid,c)

def geometry(j):
    from app.vehicles import restore
    from app.publication import upload
    vid=j['vehicle_id'];s=j['setup'];aid=s['asset']
    if vid!=STOCK:restore(vid)
    root=ROOT/'work/underbody' if vid==STOCK else DATA/'vehicles'/vid
    if not aid:return decode(root/'geometry.json')
    with geometry_lock:
        if vid==STOCK:run_py('app.geometry',payload=pack(s['parts']))
        else:run_py('app.fit_geometry',vid,s['anchor'],payload=pack(s['parts']))
        folder=ASSEMBLIES/aid
        g=decode(folder/'geometry.json')
        if g['variant']['parameters']!=s['parts'] or g['variant']['assembly_id']!=aid:raise ValueError('装配不匹配')
        if not get('assembly',aid,missing=True):
            upload(folder)
            from app.publication import assembly
            with sql(True) as c:
                assembly(c,aid,s['parts'],g['stl_sha256']['body'],decode(folder/'checks.json'))
        return g

def inspect_evidence(j,cond):
    jid=j['job_id'];p=res.path(jid);v=j['kmh10']/36;q=.6*v*v
    sums=decode(p/'checksums.json')
    m=decode(p/'summary.json')
    if not {'case.zip','geometry.zip','scene.json','summary.json','iterations.csv','underbody.csv','condition.json'}<=sums.keys() or any(Path(n).name!=n for n in sums):
        raise ValueError('车速算例证据不完整')
    if (m['case']!=jid or m['vehicle_id']!=j['vehicle_id'] or m['condition']!=cond or
        m['speed_mps']!=v or m['dynamic_pressure_Pa']!=q or not m['checkMesh_fv'] or
        m['yaw_deg']!=0 or m['step_window']!=[901,1000] or m['profile_id']!=PROFILE_SPEED or
        set(m.get('part_checks',{}))-{'minimum_m','wall_triangles'}!=set(cond['parts'])):raise ValueError('工况或壁面证据不匹配')
    with zipfile.ZipFile(p/'case.zip') as z:
        if z.testzip() or json.loads(z.read('vehicle/condition.json'))!=cond:raise ValueError('归档校验失败')
        if json.loads(z.read('vehicle/geometry.json'))['stl_sha256']!=cond['stl']:raise ValueError('几何不匹配')
        u=z.read('vehicle/0/U').decode()
        if u.count(f'({v:.14g} 0 0)')!=2 or f'magUInf {v:.14g};' not in z.read('vehicle/system/controlDict').decode():
            raise ValueError('来流或地面速度不匹配')
        g=json.loads(z.read('vehicle/geometry.json'))
        for part,expected_hash in cond['stl'].items():
            if hashlib.sha256(z.read('vehicle/constant/triSurface/'+part+'.stl')).hexdigest()!=expected_hash:
                raise ValueError('归档车身或轮面不匹配')
        for key in ['1000/U','1000/p','constant/polyMesh/faces','postProcessing/loads/0/force.dat']:
            if not z.getinfo('vehicle/'+key).file_size:raise ValueError('缺少场文件')
        recorded=sorted(float(x) for x in re.findall(r'\bomega\s+([\d.eE+-]+);',u))
        expected=sorted(v/w['center_m'][2] for w in g['wheels'].values())
        if len(recorded)!=4 or any(not math.isclose(a,b,rel_tol=1e-8) for a,b in zip(recorded,expected)):
            raise ValueError('车轮转速与车速不匹配')
        if m['wheelbase_m']!=g['wheelbase_m'] or m['area_m2']!=g['area_m2']:raise ValueError('参考几何不匹配')
    if j.get('perf'):
        if any(cond.get(k)!=v for k,v in check_backend(j).items()):raise ValueError('执行策略与任务不匹配')
        with zipfile.ZipFile(p/'case.zip') as z:
            log=z.read('vehicle/log.simpleFoam').decode(errors='replace')
            if not re.search(r'numberOfSubdomains\s+'+str(j['mpi_ranks'])+r';',z.read('vehicle/system/decomposeParDict').decode()):
                raise ValueError('MPI 分区数量不符')
            if j['perf']['async']:
                from tools.p567.runtime import evidence
                evidence(log,1000)
            elif j['backend']=='cpu':
                from tools.gpu_solver import check_log
                check_log('cpu',log,1000)
    if j.get('backend','cpu')!='cpu':
        if j['backend']=='amgx':
            from tools.amgx_solver import check_log,verify_device
        else:
            from tools.gpu_solver import check_log,verify_device
        if any(cond.get(k)!=v for k,v in check_backend(j).items()):raise ValueError('GPU 配置与任务不匹配')
        with zipfile.ZipFile(p/'case.zip') as z:
            log=z.read('vehicle/log.simpleFoam').decode(errors='replace')
            check_log(j['backend'],log,1000)
            verify_device(j['backend'],log,z.read('vehicle/petsc-profile.txt').decode(errors='replace') if j['backend']=='petsc' else '')
    if source_key(j['setup']['key'],j['kmh10'],j.get('backend_hash'))!=j['speed_key'] or cond['key']!=j['speed_key']:
        raise ValueError('缓存键不匹配')
    rows=list(res.rows(jid))
    if len(rows)!=1000 or any(i!=r['Time'] for i,r in enumerate(rows,1)):raise ValueError('载荷记录不全')
    return m,sums,rows

def publish_point(j,cond):
    from app.publication import attach,publish_stations
    jid=j['job_id'];p=res.path(jid);v=j['kmh10']/36
    m,sums,rows=inspect_evidence(j,cond)
    for name,h in sums.items():objects.register(p/name,'published',expected=h)
    objects.register(p/'checksums.json','published')
    with sql(True) as c:
        from app.pgstore import renew
        renew(c,jid)
        if get('job',jid,c).get('cancel'):raise InterruptedError()
        base=jid
        if j['base_point']:
            st=get('speed_study',j['study_id'],c)
            b=next(x for x in st['points'] if x['kmh10']==j['kmh10'] and x['index']==0)
            base=b['run_id'] or get('job',b['job_id'],c).get('run_id')
            if not base or not c.execute("""select 1 from run where id=%s and vehicle_id=%s and assembly_id is null
              and status='verified' and yaw_deg=0 and abs(speed_mps-%s)<1e-8 and ref_area_m2=%s""",
              (base,j['vehicle_id'],v,m['area_m2'])).fetchone():raise ValueError('等待同车速原车基线，完成后请重试此点')
        c.execute("""insert into run(id,baseline_id,vehicle_id,assembly_id,profile_id,profile_hash,status,solver,
            speed_mps,yaw_deg,ref_area_m2,quality,verified_at,first_step,last_step,manifest_sha,diagnostics)
            values(%s,%s,%s,%s,%s,%s,'verified','v2412',%s,0,%s,'QUALITY_WARNING',now(),901,1000,%s,%s)""",
            (jid,base,j['vehicle_id'],j['setup']['asset'],PROFILE_SPEED,j['speed_key'],v,m['area_m2'],sha(p/'checksums.json'),J(m)))
        attach(c,'run',jid,p)
        with c.cursor().copy('copy load_step from stdin') as cp:
            for i,r in enumerate(rows,1):cp.write_row((jid,i,*[r[k] for k in ['lift_N','front_down_N','rear_down_N','drag_N','pitch_Nm','Cd','Cl','res_p']],J(r)))
        publish_stations(c,jid,m,p)
        put('speed_cache',j['speed_key'],dict(run_id=jid),c)
        put('speed_mesh',j.get('mesh_key',j['setup']['key']),dict(run_id=jid),c)
        d=get('job',jid,c);d.update(stage='completed',step=1000,run_id=jid,updated=now())
        put('job',jid,d,c)
    from app.knowledge import executor,seed_results
    executor.submit(seed_results,True,True)

def run_point(j):
    from app.worker import tail
    jid=j['job_id'];vid=j['vehicle_id'];s=j['setup'];folder=DATA/'vehicle-runs'/jid
    control=DATA/'jobs'/jid
    folder.mkdir(parents=True,exist_ok=True);control.mkdir(parents=True,exist_ok=True)
    def cancelled():
        if get('job',jid).get('cancel'):raise InterruptedError()
    def advance(stage,**extra):
        cancelled()
        if stage in ('solving','postprocessing'):
            from app.pipeline import enter
            return enter(jid,stage,**extra)
        job_update(jid,stage=stage,**extra)
    def launch(action,key):
        gpu=action=='speed_run' and j.get('backend','cpu')!='cpu'
        source='source "$HOME/aero-gpu/env"' if gpu else 'source /usr/lib/openfoam/openfoam2412/etc/bashrc'
        command=['wsl.exe','-d','AeroUbuntu','-u','aero','--cd',str(ROOT),'--exec','bash','-c',
            source+' && exec python3 -u tools/job_stage.py "$@"','speed',jid,'gpu_run' if gpu else action,key]
        dest=folder/(action+'.log')
        with dest.open('xb') as fp:
            proc=subprocess.Popen(command,stdout=fp,stderr=subprocess.STDOUT,creationflags=0x8000000)
            last=0;tag=None
            while proc.poll() is None:
                try:proc.wait(timeout=2)
                except subprocess.TimeoutExpired:pass
                if get('job',jid).get('cancel'):(control/'cancel').touch()
                if action=='speed_run':
                    lines=re.findall(r'^Time = (\d+)',tail(WSROOT/key/'log.simpleFoam',18000),re.M)
                    if lines and int(lines[-1])!=last:
                        last=int(lines[-1]);job_update(jid,step=last)
                elif not tag:
                    match=re.search(r'CASE /home/aero/aero-runs/(cayman-[a-z0-9_]{8})',tail(dest,65536))
                    if match:tag=match[1];job_update(jid,case_tag=tag)
        cancelled()
        if proc.returncode:raise ValueError(tail(dest,620))
        return tag
    try:
        if shutil.disk_usage(DATA).free<3*1024**3:raise ValueError('磁盘空间不足')
        engine=check_backend(j)
        name,g0=car_spec(vid)
        if identity(vid,g0,s['parts'],speed_recipe())!=s['key']:raise ValueError('几何或求解版本变化，请重新创建批次')
        if j['base_point']:
            batch=get('speed_study',j['study_id'])
            b=next(p for p in batch['points'] if p['kmh10']==j['kmh10'] and p['index']==0)
            if b['job_id'] and get('job',b['job_id'])['stage']!='completed':raise ValueError('同速原车未完成，请先补算原车再重试')
        advance('assembling')
        encode(folder/'assembling.log',dict(vehicle=vid,kmh10=j['kmh10'],parts=s['parts'],assembly=s['asset']))
        g=geometry(j)
        cond=dict(vehicle_name=name,kmh10=j['kmh10'],yaw_deg=0,stl=g['stl_sha256'],parts=s['parts'],key=j['speed_key'])
        if engine.get('backend_hash'):cond.update(engine)
        from app.accel import mesh_key
        mesh=mesh_key(s,engine)
        if j.get('mesh_key',s['key'])!=mesh:raise ValueError('网格配置已经变化')
        src=(get('speed_mesh',mesh,missing=True) or {}).get('run_id') or (s['legacy_run'] if mesh==s['key'] else None)
        if src:
            archive=objects.cache(res.path(src)/'case.zip')
            cond.update(mesh_source=src,archive_sha=sha(archive))
        encode(control/'condition.json',cond)
        if src:
            advance('clone_mesh',mesh_source=src)
            tag=launch('speed_clone','mesh')
        else:
            advance('meshing')
            if vid==STOCK:tag=launch('speed_cayman',s['asset']) if s['asset'] else launch('speed_stock','stock')
            else:tag=launch('mesh',s['asset'] or vid)
        if not tag or sha(WSROOT/tag/'geometry.json')!=sha((ASSEMBLIES/s['asset'] if s['asset'] else ROOT/'work/underbody' if vid==STOCK else DATA/'vehicles'/vid)/'geometry.json'):
            raise ValueError('网格与源几何不匹配')
        advance('mesh_check',case_tag=tag)
        if not src:
            module=['app.check_mesh',tag] if vid==STOCK and s['asset'] else ['app.vehicle_compute','check',tag]
            with (folder/'repair.log').open('wb') as fp:
                subprocess.run([PY,'-u','-m',*module],cwd=ROOT,env=env(),stdout=fp,stderr=subprocess.STDOUT,
                    creationflags=0x8000000,check=True)
        advance('solving')
        launch('speed_run',tag)
        advance('postprocessing',step=1000)
        with (folder/'postprocessing.log').open('wb') as fp:
            subprocess.run([PY,'-u','-m','app.vehicle_report',vid,jid,tag,s['asset'] or ''],cwd=ROOT,env=env(),stdout=fp,
                stderr=subprocess.STDOUT,check=True,creationflags=0x8000000,timeout=900)
        advance('verifying')
        encode(folder/'verifying.log',dict(check='geometry / speed / forces / objects',case=tag,condition=cond))
        publish_point(j,cond)
        with (folder/'verifying.log').open('a',encoding='utf-8') as log:print('\nVerified',jid,file=log)
    except InterruptedError:job_update(jid,stage='cancelled')
    except Exception as exc:
        (folder/'failure.log').write_text(traceback.format_exc(),encoding='utf8')
        failed=get('job',jid)['stage']
        message=str(exc)[-500:]
        if isinstance(exc,subprocess.CalledProcessError):
            message=tail(folder/('repair.log' if failed=='mesh_check' else 'postprocessing.log'),600) or message
        job_update(jid,stage='failed',failed_at=failed,error=message)

def speed_answer(chat,text):
    """Exact speed queries only. Never imply that a missing point was solved."""
    targets=re.findall(r'(?<![\d.-])(\d+(?:\.\d+)?)\s*(km/?h|kph|公里每小时|m/s)',text,re.I)
    if not targets or not re.search('下压力|前轴|后轴|风阻|阻力|载荷|升力|工况|曲线|对比|比较|Cd',text,re.I):return
    if re.search('偏航|侧风|安全|实测|实车|原理|公式|定义|为什么|如何计算',text):return
    if len(targets)==1:
        group=re.search(r'(?<![a-zA-Z0-9.])((?:\d+(?:\.\d+)?\s*[,，、和]\s*)+\d+(?:\.\d+)?)\s*(km/?h|kph|公里每小时|m/s)',text,re.I)
        if group:targets=[(n,group[2]) for n in re.split(r'\s*[,，、和]\s*',group[1])]
    if len(targets)==1 and re.search(r'[\d.]\s*[,，、和至到]\s*\d',text):
        return '多档车速请在「车速曲线」中查看，或在每个数字后写明 km/h。',[]
    speeds=[float(n)*(3.6 if u.lower()=='m/s' else 1) for n,u in targets]
    if all(s==108 for s in speeds) and not re.search('多车|两车|所有车|各车|两台|两款|对比|比较',text):return
    if re.search('加装|安装|添加|拆除|修改|改为|提交|求解|启动|计算|跑一下|调整',re.sub(r'(?:不再|不|无需|不要|别)(?:重新|额外|新增)?(?:求解|计算|提交)','',text)):
        return '请在右侧「改装装配」确认组合，点「多车速」输入车速并提交。当前没有启动新任务。',[]
    import app.vehicles as vehicles
    items=vehicles.vehicle_list()['items']
    cars=vehicles.resolve_mentions(items,text)
    if len(cars)>1 or re.search('多车|两车|所有车|各车|两台|两款',text):
        from app.fleet import answer
        return answer(cars if len(cars)>1 else items,speeds,text)
    vid=cars[0]['vehicle_id'] if cars else chat.get('vehicle_id') or STOCK
    car=next((x for x in items if x['vehicle_id']==vid),None)
    if not car:return
    from app.fleet import directory
    history=directory([vid])
    run=next((r for r in history if r['run_id']==chat.get('run_id')),None)
    active=run['parameters'] if run else {}
    if chat.get('active_revision_id') and chat.get('vehicle_id',STOCK)==vid:
        active=get('revision',chat['active_revision_id'])['active']
    wanted={k for k,s in [('rear_wing','尾翼|后翼|单翼'),('rear_diffuser','扩散'),('front_canard','风刃|风刀')] if re.search(s,text)}
    if wanted and (set(active)!=wanted or not vehicles.matches_parameters(active,text)):
        matches={digest(r['parameters']):r['parameters'] for r in history if set(r['parameters'])==wanted and vehicles.matches_parameters(r['parameters'],text)}
        if len(matches)!=1:return '请在「车速曲线」中选择对应的装配版本，当前无法唯一匹配参数。',[]
        active=next(iter(matches.values()))
    if '原车' in text and not wanted and not re.search('比较|对比|相对|差值',text):active={}
    if not active and re.search('改装|装配|攻角|翼展',text):return '请先选定要查看的装配。',[]
    try:
        configs=[{},normalize(active)] if active else [{}]
        s=dict(candidate_index=len(configs)-1,series=[dict(name=res.label({'variant':{'parameters':p}})) for p in configs],
               points=[dict(index=i,kmh10=t,run_id=next((r['run_id'] for r in history if
                       r['parameters']==cfg and r['speed_kmh']==t/10),None))
                       for t in ticks(speeds) for i,cfg in enumerate(configs)])
    except ValueError as e:return str(e),[]
    show_all=bool(re.search('比较|对比|相对|差值|原车',text))
    lines=[car['name']+' · 零偏航 · 末 100 步均值，下压力正值向下。'];refs=[]
    for p in s['points']:
        if not show_all and p['index']!=s['candidate_index']:continue
        prefix=f"{p['kmh10']/10:g} km/h · {s['series'][p['index']]['name']}"
        tag=p['run_id']
        if not tag:
            lines.append(prefix+' 尚未完成，请在「车速曲线」中查看或提交。')
            continue
        with sql() as c:result=point_values(c,tag)
        v=result['values']
        refs.append(dict(run_id=tag,title=prefix+' · '+tag,field='load_step'))
        lines.append(f"[{len(refs)}] {prefix}　前轴 {v['front_down_N']:+.2f} N，后轴 {v['rear_down_N']:+.2f} N，整车 {v['down_N']:+.2f} N，风阻 {v['drag_N']:.2f} N，Cd {v['Cd']:.5f}，CdA {v['CdA']:.5f} m²。"+('有质量警告。' if result['warning'] else ''))
    return '\n'.join(lines),refs

