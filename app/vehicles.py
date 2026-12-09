"""Vehicle registry, imports and single-slot road-car simulation jobs (V2 only)."""
from app.tools import op
from app.store import DATA,ROOT,BASE,sql,once,now,uid,get,put,run_py,stopping,job_update
from app.spec import sha,digest,encode,decode,TEMPLATES,template_key
from app.database import J
from app import objects,results as res
from pydantic import BaseModel,ConfigDict,Field,model_validator
from typing import Literal
from pathlib import Path
import re,tempfile,threading,time,shutil,os,json,zipfile,hashlib
from urllib.parse import urlparse

STOCK='cayman-987-2'
GR='gr86-zn8'
FOLDER=DATA/'vehicles'
Axis=Literal['-X','+X','-Y','+Y','-Z','+Z']
class VehicleSpec(BaseModel):
    model_config=ConfigDict(extra='forbid',allow_inf_nan=False,str_strip_whitespace=True)
    name:str=Field(min_length=2,max_length=56)
    front:Axis
    up:Axis
    length_mm:float=Field(ge=3600,le=5100)
    width_mm:float=Field(ge=1480,le=2120)
    height_mm:float=Field(ge=1050,le=1850)
    wheelbase_mm:float=Field(ge=2100,le=3180)
    front_track_mm:float=Field(ge=1250,le=1870)
    rear_track_mm:float=Field(ge=1250,le=1870)
    diameter_mm:float=Field(ge=510,le=815)
    tyre_mm:float=Field(ge=155,le=355)
    rear_diameter_mm:float|None=Field(default=None,ge=510,le=815)
    rear_tyre_mm:float|None=Field(default=None,ge=155,le=355)
    aliases:list[str]|None=Field(default=None,max_length=12)
    clearance_mm:float=Field(ge=75,le=245)
    overhang_mm:float=Field(ge=480,le=1230)
    credit:str=Field(default='',max_length=150)
    source:str=Field(default='',max_length=420)
    @model_validator(mode='after')
    def dimensions(self):
        if self.up[1]==self.front[1]:raise ValueError('车头轴和向上轴应垂直')
        if not 390<self.length_mm-self.wheelbase_mm-self.overhang_mm<1490:raise ValueError('请检查总长、轴距与前悬')
        if self.aliases:
            if any(not re.fullmatch(r'[\w. -]{2,40}',x) or not x.strip(' .-_') for x in self.aliases):raise ValueError('车型别名应为 2–40 位名称或代号')
        if max(self.front_track_mm+self.tyre_mm,self.rear_track_mm+(self.rear_tyre_mm or self.tyre_mm))>self.width_mm+130:raise ValueError('轮距或胎宽过大')
        if re.search(r'[<>\x00-\x1f]',self.name+self.credit+self.source):raise ValueError('名称或出处包含特殊字符')
        if self.source and (urlparse(self.source).scheme!='https' or not urlparse(self.source).hostname):raise ValueError('来源请使用 HTTPS 网址')
        return self

def lookup(vid):
    with sql() as c:
        row=c.execute('select name,spec,geometry,source_artifact from vehicle where id=%s',(vid,)).fetchone()
    if not row:raise ValueError('车型不存在')
    return dict(vehicle_id=vid,name=row[0],spec=row[1],geometry=row[2],artifact_id=row[3])

@op('获取单车原始参数、方向、模型出处和网格几何证据')
def vehicle_get(vehicle_id:str)->dict:
    row=lookup(vehicle_id)
    if vehicle_id==STOCK:row['geometry']=decode(ROOT/'work/underbody/geometry.json')
    from app.garage import profile
    row['profile']=profile(vehicle_id,row['spec'],row['geometry'])
    return row

@op('列出车型、各车基线和独立的已核验算例。载荷正值向下')
def vehicle_list()->dict:
    with sql() as c:
        items={}
        from app.garage import profile
        for vid,name,spec,geometry in c.execute("select id,name,spec,geometry from vehicle order by created_at,id"):
            dossier=profile(vid,spec,geometry or {})
            area=dossier['area_m2']
            items[vid]=dict(vehicle_id=vid,name=name,spec=spec,profile=dossier,area_m2=area,runs=[],baseline_id=None,
                            templates={k:dict(zone=t['zone'],state='unchecked',verified_runs=[]) for k,t in TEMPLATES.items()})
        for vid,tag,aid,m,down in c.execute("""select r.vehicle_id,r.id,r.assembly_id,r.diagnostics,l.down_n from vehicle_load l
              join run r on r.id=l.id order by r.id<>%s,r.verified_at desc""",(BASE,)):
            item=items[vid]
            for k in m.get('variant',{}).get('parameters',{}):
                if template_key(k) in item['templates'] and k in m.get('part_checks',{}):
                    slot=item['templates'][template_key(k)]
                    slot.update(state='verified_history')
                    slot['verified_runs'].append(tag)
            if not aid and not item['baseline_id']:item['baseline_id']=tag
            item['runs'].append(dict(run_id=tag,name=res.label(m) if vid==STOCK else item['name']+' · '+res.label(m),assembly_id=aid,baseline_id=m.get('variant',{}).get('baseline',BASE if vid==STOCK else tag),
                                    parameters=m.get('variant',{}).get('parameters',{}),vehicle_id=vid,steps=1000,down_N=down))
    return {'items':list(items.values())}

def register(vid,aid):
    folder=FOLDER/vid
    g=decode(folder/'geometry.json')
    spec=g['inputs']
    VehicleSpec.model_validate(spec)
    if g['source_sha256']!=objects.info(aid)[0]:raise ValueError('源文件与几何校验不一致')
    for name,h in g['stl_sha256'].items():
        if sha(folder/(name+'.stl'))!=h:raise ValueError('STL 校验失败')
    for f in folder.iterdir():
        if f.is_file() and f.suffix in ('.json','.stl','.png'):objects.register(f,'vehicle_geometry')
    with sql(True) as c:
        c.execute('insert into vehicle(id,name,spec,geometry,source_artifact) values(%s,%s,%s,%s,%s) on conflict do nothing',
                  (vid,spec['name'],J(spec),J(g),aid))
    return lookup(vid)

def bootstrap():
    path=ROOT/'model/Toyota_GR86_ZN8/GR86.glb'
    if sha(path)!='276db7d1eb78ee603fbceb3684f33d7069fd5044d7376170b8a14554749bc07a':raise ValueError('GR86 示例源校验失败')
    if not (FOLDER/GR/'wall.json').exists():
        (FOLDER/GR).mkdir(parents=True,exist_ok=True)
        run_py('app.vehicle_shape',str(path),str(FOLDER/GR),str(ROOT/'docs/v2/gr86-spec.json'),timeout=420)
    return register(GR,objects.register(path,'vehicle_upload'))

import_lock=threading.Lock()
@op('导入已上传的自包含 GLB、OBJ 或 STL。spec 使用毫米，包含车头 front、向上 up、车长宽高、轴距、前后轮距、轮胎直径与宽、离地和前悬。')
def vehicle_import(artifact_id:str,spec:VehicleSpec)->dict:
    spec=spec.model_dump(exclude_none=True)
    h,name,kind,size=objects.info(artifact_id)
    ext=Path(name).suffix.lower()
    if kind!='vehicle_upload' or size>104857600 or ext not in ('.glb','.stl','.obj'):raise ValueError('请上传有效单文件车模')
    vid='car-'+digest([h,spec,'shell-1'])[:18]
    with import_lock:
        with sql() as c:
            for row in c.execute('select v.id,v.spec from vehicle v join artifact a on v.source_artifact=a.id where a.sha=%s',(h,)):
                if row[1]==spec:return lookup(row[0])
        FOLDER.mkdir(exist_ok=True,parents=True)
        with tempfile.TemporaryDirectory(dir=FOLDER) as tmp:
            work=Path(tmp)
            src=work/('vehicle'+ext)
            src.write_bytes(objects.read(artifact_id))
            encode(work/'spec.json',spec)
            out=work/'out'
            out.mkdir()
            run_py('app.vehicle_shape',str(src),str(out),str(work/'spec.json'),timeout=420)
            if not (FOLDER/vid).exists():out.rename(FOLDER/vid)
        return register(vid,artifact_id)

def restore(vid):
    data=lookup(vid)
    if vid==STOCK:raise ValueError('Cayman 使用已归档的原厂基线')
    folder=FOLDER/vid
    g=data['geometry']
    if decode(objects.cache(folder/'geometry.json'))!=g:raise ValueError('车辆参数校验失败')
    for name,h in g['stl_sha256'].items():
        if sha(objects.cache(folder/(name+'.stl')))!=h:raise ValueError('车辆网格校验失败')
    return g

@op('串行提交单车三维风洞求解，已有有效结果时复用。通过 job_get 查询进度。')
def vehicle_solve(vehicle_id:str,idempotency_key:str='',force_recompute:bool=False,followup:dict|None=None)->dict:
    v=lookup(vehicle_id)
    if followup is not None:
        from app.spec import normalize
        cfg=normalize(followup.get('parts'))
        off=followup.get('disabled',[])
        if not isinstance(off,list) or set(off)-cfg.keys() or not cfg.keys()-set(off) or force_recompute:
            raise ValueError('需要有效的原车后续装配计划')
        if any(k.startswith('custom_stl') and k not in off for k in cfg):
            from app.custom import ensure_all
            ensure_all({k:v for k,v in cfg.items() if k not in off})
        followup=dict(parts=cfg,disabled=sorted(set(off)))
    def chain(c,job):
        if followup is None:return job
        if job.get('run_id'):raise ValueError('原车已完成，请刷新后直接提交装配')
        jid=job['job_id']
        old=get('pending_fit',jid,c,True)
        if old and old['config']!=followup:raise ValueError('已有其他后续装配，请先等待原车完成')
        if not old:put('pending_fit',jid,dict(job_id=jid,vehicle_id=vehicle_id,config=followup,state='waiting'),c)
        return dict(job,followup=followup)
    def start(c):
        if stopping(c):raise ValueError('SERVICE_STOPPING')
        c.execute("select id from vehicle where id=%s for update",(vehicle_id,))
        row=c.execute("""select payload from job where vehicle_id=%s and assembly_id is null and not (payload ? 'speed_key') and not (payload ? 'device_key') and state in ('queued','leased','running')""",(vehicle_id,)).fetchone()
        if row:return chain(c,dict(row[0],deduplicated=True))
        row=c.execute("""select r.id from run r join vehicle_load l on l.id=r.id where r.vehicle_id=%s
                          and r.assembly_id is null order by r.verified_at desc limit 1""",(vehicle_id,)).fetchone()
        if row and not force_recompute:
            return chain(c,dict(vehicle_id=vehicle_id,run_id=row[0],cached=True,stage='completed',step=1000,values=res.values(row[0])))
        if vehicle_id==STOCK:raise ValueError('Cayman 原厂基线已冻结，改装方案请使用 run_submit')
        jid=uid('flow')
        job=dict(job_id=jid,vehicle_id=vehicle_id,name=v['name'],stage='queued',created=now(),updated=now(),mode='solve',
                 assembly_id=None,revision_id=None,compare_to=None,step=0,run_id=None,cached=False)
        return chain(c,put('job',jid,job,c))
    return once(idempotency_key,['vehicle',vehicle_id,force_recompute]+([followup] if followup else []),start)

def resume_fit():
    # Only the single worker consumes these dependencies. Replays use the same idempotency key.
    from app.fit_jobs import configuration_apply
    with sql() as c:
        row=c.execute("""select p.data,j.state,j.run_id from record p join job j on j.id=p.id
            where p.kind='pending_fit' and p.data->>'state'='waiting'
              and j.state in ('completed','failed','cancelled','interrupted') order by p.updated limit 1""").fetchone()
    if not row:return False
    plan,state,tag=row
    if state!='completed' or not tag:
        plan.update(state='skipped',error='原车未完成，已停止后续装配')
    else:
        try:
            result=configuration_apply(plan['vehicle_id'],reference=tag,idempotency_key='follow-'+plan['job_id'],**plan['config'])
            plan.update(state='submitted',next_job_id=result.get('job_id'),run_id=result.get('run_id'))
        except ValueError as e:
            if 'SERVICE_STOPPING' in str(e):return False
            plan.update(state='failed',error=str(e)[:256])
    put('pending_fit',plan['job_id'],plan)
    return True

@op('并列对比 2 至 16 台车的已完成算例，按输入顺序以第一台为参照。每台车均独立求解')
def vehicle_compare(run_ids:list[str])->dict:
    from app.fleet import compare
    return compare(run_ids)

def verify_run(tag,full=False,pending=False):
    folder=res.path(tag)
    if not pending:
        with sql() as c:
            speed_row=c.execute("select manifest_sha from run where id=%s and profile_id='road-speed-v1' and id in (select id from case_catalog)",(tag,)).fetchone()
            row=c.execute('select manifest_sha from vehicle_load where id=%s',(tag,)).fetchone()
        if speed_row:
            from app.fleet import verify_speed
            return verify_speed(tag,speed_row[0])
        if not row or sha(objects.cache(folder/'checksums.json'))!=row[0]:raise ValueError('未发布或清单不一致')
    sums=decode(folder/'checksums.json')
    if set(sums)!={'case.zip','geometry.zip','scene.json','summary.json','iterations.csv','underbody.csv'}:raise ValueError('证据不完整')
    for k,h in sums.items():
        if full or k in ('case.zip','summary.json','iterations.csv'):
            res.checked(folder/k if pending else objects.cache(folder/k),h)
    m=decode(folder/'summary.json')
    g=lookup(m['vehicle_id'])['geometry']
    if (m['case']!=tag or m['source_sha256']!=g['source_sha256'] or not m['checkMesh_fv'] or m['step_window']!=[901,1000]
        or m['wheelbase_m']!=g['wheelbase_m'] or m['area_m2']!=g['area_m2'] or m['speed_mps']!=30 or m['dynamic_pressure_Pa']!=540
        or m['yaw_deg']!=0 or m['density_kg_m3']!=1.2 or m['engineering_release']):raise ValueError('工况或模型不一致')
    if 'variant' in m:
        from app.spec import fitted_id,ASSEMBLIES
        v=m['variant']
        aid=fitted_id(m['vehicle_id'],g['stl_sha256']['body'],v['parameters'],v['baseline'])
        if v['assembly_id']!=aid or v['vehicle_id']!=m['vehicle_id']:raise ValueError('STALE_ASSEMBLY')
        if not v['parameters'] or set(v['parameters'])-set(m.get('part_checks',{})):raise ValueError('PART_UNRESOLVED')
        a=get('assembly',aid)
        g=decode(objects.cache(ASSEMBLIES/aid/'geometry.json'))
        if g['variant']!=v or g['stl_sha256']['body']!=a['geometry_hash'] or a['geometry_hash']==v['original_body']:raise ValueError('STALE_GEOMETRY')
    with zipfile.ZipFile(folder/'case.zip') as z:
        if json.loads(z.read('vehicle/geometry.json'))!=g:raise ValueError('GEOMETRY_MISMATCH')
        if full and z.testzip():raise ValueError('CORRUPT_ZIP')
        files={k:hashlib.sha256(z.read('vehicle/'+k)).hexdigest() for k in res.FIXED}
        for k,h in g['stl_sha256'].items():
            if hashlib.sha256(z.read('vehicle/constant/triSurface/'+k+'.stl')).hexdigest()!=h:raise ValueError('STL_MISMATCH')
        for k in ['1000/U','1000/p','constant/polyMesh/faces','postProcessing/loads/0/force.dat']:
            if not z.getinfo('vehicle/'+k).file_size:raise ValueError('MISSING_FIELDS')
    return dict(run_id=tag,manifest=sums['case.zip'],profile=digest(files),cache_key=digest([files,g]),valid=True,engineering_release=False)

def finish(vid,jid,tag):
    from app.publication import publish
    job=get('job',jid)
    from app.store import PY,env
    import subprocess
    with (DATA/'vehicle-runs'/jid/'postprocessing.log').open('wb') as log:
        subprocess.run([PY,'-u','-m','app.vehicle_report',vid,jid,tag,job.get('assembly_id') or ''],cwd=ROOT,
            env=env(),stdout=log,stderr=subprocess.STDOUT,timeout=900,check=True,creationflags=0x8000000)
    if get('job',jid).get('cancel'):
        job_update(jid,stage='cancelled')
        return
    job_update(jid,stage='verifying')
    publish(jid)
    if job.get('assembly_id'):
        job_update(jid,stage='comparing',run_id=jid,step=1000)
        cmp=res.compare(job['compare_to'],jid)
        job_update(jid,stage='completed',run_id=jid,step=1000,comparison_id=cmp['comparison_id'],conclusion=cmp['explanation'])
        return
    job_update(jid,stage='completed',run_id=jid,step=1000)
    from app.knowledge import executor,seed_results
    executor.submit(seed_results,True)

def finish_first():
    jid='flow-gr86-001'
    folder=DATA/'vehicle-runs'/jid
    with sql(True) as c:
        r=c.execute("select extract(epoch from created_at)::float8 from job where id=%s and stage in ('postprocessing','verifying') and state='running'",(jid,)).fetchone()
        if not r:raise ValueError('求解尚未完成')
        put('job',jid,dict(job_id=jid,vehicle_id=GR,mode='solve',name=lookup(GR)['name'],stage='postprocessing',created=r[0],updated=now(),
                            revision_id=None,assembly_id=None,compare_to=None,step=1000,run_id=None,cached=False),c)
    finish(GR,jid,(folder/'case.txt').read_text().strip())
    print(res.values(jid))

def run_job(j):
    from app.vehicle_compute import compute,WSROOT
    from app.worker import tail
    vid,jid=j['vehicle_id'],j['job_id']
    folder=DATA/'vehicle-runs'/jid
    try:
        if shutil.disk_usage(DATA).free<3*1024**3:raise ValueError('磁盘空间不足')
        restore(vid)
        def stage(label):
            if get('job',jid).get('cancel'):raise InterruptedError()
            job_update(jid,stage=label)
        def progress():
            if get('job',jid).get('cancel'):return True
            p=folder/'case.txt'
            if p.exists():
                steps=re.findall(r'^Time = (\d+)',tail(WSROOT/p.read_text().strip()/'log.simpleFoam',15000),re.M)
                if steps and int(steps[-1])!=get('job',jid)['step']:job_update(jid,step=int(steps[-1]))
        if j.get('assembly_id'):
            from app.fit_jobs import verified_assembly_run
            if not j.get('force_recompute'):
                cached=verified_assembly_run(vid,j['assembly_id'],j['baseline'])
                if cached:
                    stage('comparing')
                    cmp=res.compare(j['compare_to'],cached)
                    job_update(jid,stage='completed',run_id=cached,step=1000,cached=True,
                               comparison_id=cmp['comparison_id'],conclusion=cmp['explanation'])
                    return
            from app.store import prepare
            a=prepare(j['revision_id'])
            if a.get('vehicle_id')!=vid or a['assembly_id']!=j['assembly_id']:raise ValueError('STALE_ASSEMBLY')
        tag=compute(j.get('assembly_id') or vid,folder,stage,progress)
        stage('postprocessing')
        finish(vid,jid,tag)
    except InterruptedError:job_update(jid,stage='cancelled')
    except Exception as exc:
        import traceback
        folder.mkdir(parents=True,exist_ok=True)
        (folder/'failure.log').write_text(traceback.format_exc(),encoding='utf8')
        job_update(jid,stage='failed',failed_at=get('job',jid)['stage'],code='VEHICLE_JOB_FAILED',error=str(exc)[-500:])


@op('批量提交 2 到 16 台车型，已有有效结果时复用；其余作业排入同一求解队列')
def vehicle_batch(vehicle_ids:list[str],idempotency_key:str='')->dict:
    if not 2<=len(vehicle_ids)<=16 or len(set(vehicle_ids))!=len(vehicle_ids):raise ValueError('请选择 2 至 16 台不同的车')
    for vid in vehicle_ids:lookup(vid)
    if idempotency_key:
        with sql(True) as c:
            old=c.execute("select request_hash from receipt where namespace='fleet' and idem_key=%s",(idempotency_key,)).fetchone()
            if old and old[0]!=digest(vehicle_ids):raise ValueError('IDEMPOTENCY_CONFLICT')
            c.execute("insert into receipt values('fleet',%s,%s,'{}') on conflict do nothing",(idempotency_key,digest(vehicle_ids)))
    return {'items':[vehicle_solve(vid,'fleet-'+digest([idempotency_key,vid]) if idempotency_key else '') for vid in vehicle_ids]}

def mentioned(items,text):
    def norm(s):return re.sub(r'[\W_]+','',s).lower()
    q=norm(text)
    named=[]
    for car in items:
        aliases=[car['name'],car['vehicle_id'],*(car.get('spec',{}).get('aliases') or [])]
        if car['vehicle_id']==GR:aliases+=['gr86','zn8']
        if car['vehicle_id']==STOCK:aliases+=['cayman','987.2']
        if any(norm(n) and norm(n) in q for n in aliases):named.append(car)
    return named

def resolve_mentions(items,text):
    named=mentioned(items,text)
    for pattern in (r'保时捷|porsche',r'丰田|toyota'):
        if re.search(pattern,text,re.I) and not any(re.search(pattern,c['name'],re.I) or
            (c['vehicle_id']==STOCK if 'porsche' in pattern else c['vehicle_id']==GR) for c in named):
            raise ValueError('品牌不足以确定目标，请选择已登记的具体车型')
    # Specific model numbers must not silently fall back to a selected car or brand.
    for token in re.findall(r'(?i)(?:保时捷|porsche|丰田|toyota)\s*([a-z-]*\d+(?:\.\d+)?)|(?<![a-z0-9/])((?:[a-z]{1,6}-?\d{1,4}[a-z]?|911|718))(?![a-z0-9]|\s*(?:km|mm|°|度|公里))',text,re.I):
        key=''.join(token).lower().replace(' ','').replace('-','')
        if key in {'cp0','p6','p7','p8','p9','p10','p11','p12','p13','p14','p15','co2','v2','3d'} or re.fullmatch(r'(?:cd|cl|cp|[xyz]|kph|kmh|v24)\d+',key):continue
        if not any(key in re.sub(r'[- ]','',' '.join([c['name'],c['vehicle_id'],*(c.get('spec',{}).get('aliases') or [])]).lower()) for c in named):
            raise ValueError('没有唯一匹配的登记车型 '+key+'，请先选择或导入该车型')
    return named

def select_for_edit(chat,text):
    if not re.search('尾翼|前风刃|风刀|扩散器|加装|改装|预览|翼展|攻角|三件|组合',text):return
    targets=resolve_mentions(vehicle_list()['items'],text)
    if len(targets)>1:raise ValueError('请指定一台要装配的车。'+'、'.join(v['name']+' ('+v['vehicle_id']+')' for v in targets))
    if not targets:return
    car=targets[0]
    if not car['baseline_id']:raise ValueError('请先完成该车型的原车计算')
    if car['vehicle_id']!=(chat.get('vehicle_id') or STOCK):
        chat.update(vehicle_id=car['vehicle_id'],run_id=car['baseline_id'],baseline=car['baseline_id'],history=[],jobs=[],active_revision_id='',preview_only=False)
        for k in ('comparison_id','export_url','clarification'):chat.pop(k,None)

def matches_parameters(params,text):
    """Never attribute another wing angle or size to a dimensional question."""
    for name,key in [('翼展','span_mm'),('弦长','chord_mm'),('支架间距|支座间距','spacing_mm'),('安装高度','height_mm')]:
        values=re.findall(r'(?:'+name+r')\s*([0-9]+(?:\.\d+)?)\s*(mm|毫米|cm|厘米|米|m)?',text,re.I)
        if not values:values=re.findall(r'([0-9]+(?:\.\d+)?)\s*(mm|毫米|cm|厘米|米|m)\s*(?:的)?(?:'+name+r')',text,re.I)
        for number,unit in values:
            value=float(number)*{'m':1000,'米':1000,'cm':10,'厘米':10}.get(unit.lower(),1)
            if not any(q.get(key)==value for q in params.values()):return False
    angles=re.findall(r'(?<!偏航)(?<![\d.])([+-]?\d+(?:\.\d+)?)\s*[°度]',text.replace('负','-'))
    if angles:
        actual=[p.get('geometric_angle_deg',p.get('angle_deg')) for p in params.values()]
        if len(actual)!=1 or any(float(a)!=actual[0] for a in angles):return False
    if re.search('无端板|不带端板|没有端板',text) and params.get('rear_wing',{}).get('endplates') is not False:return False
    if re.search('带端板|含端板|有端板',text) and not re.search('不带|没有',text) and not params.get('rear_wing',{}).get('endplates'):return False
    return True

def car_answer(chat,text):
    """Resolve stock/modified questions only against a verified, matching assembly."""
    current=chat.get('run_id','')
    selected=res.imported(current)
    all_cars=bool(re.search('多车|所有车|各车|这两台|两台车|两辆车|两款车',text))
    items=vehicle_list()['items']
    named=resolve_mentions(items,text)
    if not (selected or all_cars or any(v['vehicle_id']!=STOCK for v in named)):return None
    if re.search(r'侧风|偏航[1-9]|(?<!\d)(?!108\s*(?:km|公里)|30\s*m/s)\d+(?:\.\d+)?\s*(?:km/?h|公里每小时|m/s)',text,re.I):
        return '当前仅支持零偏航。请在「车速曲线」选择车型、装配和车速。',[]
    if re.search('原理|文档|定义|资料|手册|为什么|公式|如何计算|怎么计算',text):return None
    if re.search('实车|实测|转弯极限|安全车速',text):return '只有数值试算，无法给出实车测量结果或安全极限。',[]
    if re.search('进度|状态|排队|切换|取消|恢复|撤销|回退|导出|下载|压力图|只看原车|网格|预览|退回|停止|试装|回到原车|只建模|仅建网',text):return None
    if re.search('加装|添加|加一|增加|安装|加个|加尾|加前|加后|装上|改成|改为|拆|去掉|移除|调整|修改|调到|提交|开始|求解|计算|执行|跑一下|算一下|算出',text) and not re.search('多少|吗|如何|哪些|怎样|能否|不执行|不要计算|只问|[？?]',text):return None
    if not re.search('载荷|下压力|升力|风阻|阻力|对比|比较|前轴|后轴|车底|流速|测站|多少|工况|轴距|面积|多车|Cd|Cl|效果|结果|结论|变化',text,re.I):return None
    wanted={k for k,pat in [('rear_wing','尾翼|后翼|单翼|翼展|攻角'),('front_canard','风刃|风刀'),('rear_diffuser','扩散')] if re.search(pat,text)}
    if '三件' in text:wanted={'rear_wing','front_canard','rear_diffuser'}
    car=next((v for v in items if v['vehicle_id']==chat.get('vehicle_id') or any(r['run_id']==current for r in v['runs'])),None)
    target=named[0] if len(named)==1 else car
    if all_cars or len(named)>1:
        if wanted:return '多车对比默认读取各车原车。要比较改装效果，请指定一台车及其装配。',[]
        tags=[v['baseline_id'] for v in (items if all_cars else named)]
    elif not target:return None
    else:
        base=target['baseline_id']
        rows=target['runs']
        rev=chat.get('active_revision_id')
        active=get('revision',rev) if rev and target==car else {}
        run=next((r for r in rows if r['run_id']==current),None)
        if active and active['active']:
            run=next((r for r in rows if r['assembly_id']==active['assembly_id']),None)
        if not wanted and re.search('改装前后|改装车|装配后|改装版',text) and not (active and active['active']) and not (run and run['assembly_id']):
            variants=[r for r in rows if r['assembly_id']]
            if len(variants)!=1:return '请选择要对比的已计算装配，或明确零件名称。',[]
            run=variants[0]
        if wanted and (not run or set(run['parameters'])!=wanted or not matches_parameters(run['parameters'],text)):
            if active and set(active['active'])==wanted and not run:return '该装配尚无核验载荷，请先完成计算。',[]
            variants=[r for r in rows if set(r['parameters'])==wanted and matches_parameters(r['parameters'],text)]
            if len({r['assembly_id'] for r in variants})>1:
                return '有多套同名装配，请在方案对比按编号选择。'+'、'.join(r['run_id'] for r in variants),[]
            run=next(iter(variants),None)
            if not run:return '没有这组零件的已核验结果。可以先预览，或明确提交计算。',[]
        if not run and active and active['active'] and ('原车' not in text or wanted or re.search('对比|比较|变化|改装',text)):return '当前装配尚无核验载荷，不能用原车数据代替。',[]
        different=run and run.get('assembly_id')
        compare=re.search('对比|比较|变化|差多少|前后对照|结论|相对|改装前后|改装效果|尾翼效果|前后差',text)
        if different and compare and re.search('上一版|上一个版本|上一套',text):
            previous=next(iter(reversed(chat.get('history',[]))),None)
            if previous is None:return '本会话还没有上一版。可在装配面板选择同车型的历史参照。',[]
            aid=get('revision',previous)['assembly_id'] if previous else None
            prior=next((r for r in rows if r['assembly_id']==aid),None)
            if not prior:return '上一版尚无已核验的载荷，暂时无法比较。',[]
            tags=[prior['run_id'],run['run_id']]
        elif different and (compare or wanted and '原车' in text):tags=[run.get('baseline_id') or base,run['run_id']]
        elif different and ('原车' not in text or wanted):tags=[run['run_id']]
        elif target!=car and car and compare:tags=[car['baseline_id'],base]
        elif compare and selected and not named and not wanted and '原车' not in text:return '请选择要对比的装配。也可以说“多车对比”来查看各车型原车数据。',[]
        else:tags=[base]
    if None in tags:return '所选车型尚无可比较的原车基线。',[]
    tags=list(dict.fromkeys(tags))
    lines=['108 km/h，零偏航，末 100 步均值。正值向下，负值为减载。']
    refs=[];loads=[]
    for tag in tags:
        m=res.summary(tag);val=res.values(tag);n=res.vehicle_label(m)
        loads.append(val)
        floor=bool(re.search('车底|测站|流速',text))
        refs.append(dict(title=n+' · '+tag,run_id=tag,field='underbody' if floor else 'down_N'))
        if floor:
            x=-1.2 if '前轴' in text else 1.2 if '后轴' in text else 0
            station=min(m['underbody']['stations'],key=lambda s:abs(s['x_m']-x))
            if station.get('available',True):
                lines.append(f"[{len(refs)}] {n}　X={x} m，窗口高 {m['underbody']['height_m']*1000:.0f} mm，平均流速 {station['mean_speed_mps']:.2f} m/s，局部流量 {station['partial_Q_m3s']:.3f} m³/s。")
            else:lines.append(n+' 该测站没有可用采样。')
        else:
            lines.append(f"[{len(refs)}] {n}　总下压力 {val['down_N']:+.2f} N，前轴 {val['front_down_N']:+.2f} N，后轴 {val['rear_down_N']:+.2f} N，阻力 {val['drag_N']:.2f} N，Cd {val['Cd']:.4f}，Cl {val['Cl']:.4f}。参考面积 {m['area_m2']:.5f} m²，轴距 {m['wheelbase_m']*1000:.0f} mm。")
    if len(tags)==2 and not floor:
        from app.diagnostics import read
        lines.append(read(*tags)['diagnostic']['conclusion'])
    if len(tags)==1:lines.append('仅供趋势筛选，未经实车验证。')
    elif len(tags)==2 and res.summary(tags[0]).get('vehicle_id')==res.summary(tags[1]).get('vehicle_id'):
        lines.append('同车型、同工况的整车对比。正值为向下增载，结果仅供趋势筛选。')
    else:lines.append('各车独立试算，几何处理存在差异，结果仅供趋势筛选。')
    return '\n'.join(lines),refs


async def pending_answer(chat,record,client):
    """An unsolved vehicle has no pressure field. Submit only on an explicit instruction."""
    text=record['text'].strip()
    vid=chat['vehicle_id']
    record.update(plan={'action':'vehicle_status'},engine='MCP · 整车')
    if re.fullmatch(r'(?:请|帮我)?(?:开始|提交|启动)?(?:计算|求解|试算|跑一下)(?:这台车|当前车型|整车)?(?:的)?(?:下压力|风洞|风洞仿真|载荷)?[。！! ]*',text):
        args={'vehicle_id':vid,'idempotency_key':'chat-'+digest([chat['conversation_id'],record['id']])}
        t=now()
        async with client() as session:
            out=await session.call_tool('vehicle_solve',args)
        if out.isError:raise ValueError(out.content[0].text[:240])
        j=out.structuredContent
        record['calls'].append(dict(tool='vehicle_solve',parameters=args,result=j,ok=True,seconds=round(now()-t,3)))
        if j.get('job_id') and j['job_id'] not in chat['jobs']:chat['jobs'].append(j['job_id'])
        if j['stage']=='completed':
            chat['run_id']=j['run_id']
            return False
        record['reply']='已加入整车风洞计算队列。任务 '+j['job_id']+'，进度可在任务栏查看。'
    elif chat['jobs']:
        j=get('job',chat['jobs'][-1])
        record['reply']=f"当前任务 {j['job_id']}，阶段 {j['stage']}，进度 {j.get('step',0)} / 1000。完成核验后提供载荷。"
    else:record['reply']='这台车还没有已核验的载荷。输入“计算下压力”可提交独立的 108 km/h 风洞求解。'
    return True
