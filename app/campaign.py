"""Training-only campaign. The foreground queue always wins at sample boundaries."""
import csv,io,shutil,zipfile,traceback,random,sys
from app.store import *
from app import speed,objects
P6=WSROOT.parent/'aero-p6'
KIND='training_campaign'
ACTIVE='active'
KEY='training_case'
PROFILE6='p6-v2412-screen-2'
STEPS=1800
def profile():
    names=['tools/'+x for x in ('train_cfd.py','train_mesh.py','train_quality.py','train_worker.py','speed_case.py','build_warm.py')]
    names+=['tools/train_profile/'+k for k in ('blockMeshDict','snappyHexMeshDict','meshQualityDict')]
    return digest([PROFILE6,recipe(),STEPS,sha(P6/'filter3/warmSimpleFoam'),*[sha(ROOT/name) for name in names]])

def sampling(kind='rear_wing',count=4,seed=86):
    """A controlled angle sweep or a deterministic Latin hypercube per part family."""
    if type(count)!=int or not 1<=count<=16 or type(seed)!=int:raise ValueError('采样数 1–16，种子需为整数')
    rng=random.Random(seed)
    if kind=='rear_wing':
        for n in range(count):
            yield normalize({'rear_wing':{'geometric_angle_deg':round(-4+(n+.5)*20/count,2)}})
        return
    if kind not in ('wing_lhs','front_canard','rear_diffuser','combined'):raise ValueError('未知采样类型')
    keys=['rear_wing','front_canard','rear_diffuser'] if kind=='combined' else ['rear_wing' if kind=='wing_lhs' else kind]
    rows=[{} for _ in range(count)]
    axes={k:t['axes'] for k,t in TEMPLATES.items()}
    for part in keys:
        for field in axes[part]:
            _,lo,hi=TEMPLATES[part]['fields'][field]
            strata=list(range(count));rng.shuffle(strata)
            for row,i in zip(rows,strata):
                row.setdefault(part,{})[field]=round(lo+(hi-lo)*(i+rng.random())/count,2)
    for row in rows:yield normalize(row)

def boxes(g):
    regions=[]
    variant=g.get('variant',{})
    for part,m in variant.get('mounts',{}).items():
        p=variant['parameters'][part]
        mesh=TEMPLATES[part]['mesh']
        if mesh=='stl':
            lo,hi=m['bounds_m']
            regions.append(([a-.05 for a in lo],[a+.05 for a in hi],5))
        if mesh=='wing':
            x,y,z=m['quarter_chord_m'];w=m['span_m']/2+.055
            regions.append(([x-.14,y-w,z-.125],[x+.32,y+w,z+.13],5))
            for a,b,h in m['anchors']:regions.append(([a-.07,b-.055,h-.04],[a+.09,b+.055,z],5))
        if mesh=='canards':
            for x,y,z in m['test_points']:regions.append(([x-.17,y-.155,z-.074],[x+.17,y+.155,z+.074],6))
        if mesh=='diffuser':
            x,t=m['ramp_x'];w=p['width_mm']/2000+.055
            regions.append(([x-.07,-w,.075],[t+.06,w,m['exit_m']+.07],5))
    return regions

def audit(m):
    issues=[k for k in ('checkMesh_fv','checkMesh_allGeometry','residual_pass') if not m.get(k)]
    if not all(m.get('loads_pass',{}).get(k) for k in ('Cd','Cl','Cl(f)','Cl(r)')):issues.append('loads')
    return dict(reasons=issues,flagged=m.get('face_plane_diagnostic',{}).get('flagged'),
                residuals=m.get('median_residuals'),loads=m.get('loads_pass'),
                old_N=[m['stats'][k]['mean'] for k in ('drag_N','front_down_N','rear_down_N')])

def create(vehicles=None,kind='rear_wing',count=4,seed=86,speeds=None,include_history=True,*,preview=False,plan_id=''):
    if not PG:raise ValueError('需要本地 PG 服务')
    if type(include_history)!=bool:raise ValueError('开关参数错误')
    ticks=speed.ticks([108] if speeds is None else speeds)
    samples=list(sampling(kind,count,seed))
    signature=profile()
    with sql(not preview) as c:
        last=get(KIND,ACTIVE,c,True)
        if last and (last['state'] in ('running','paused') or any(i['stage'] in ('preparing','meshing','solving','checking') for i in last['items']) and not last.get('error')):raise ValueError('当前批次未结束')
        names=dict(c.execute('select id,name from vehicle order by id').fetchall())
        if not isinstance(vehicles,list) or not vehicles or not set(vehicles)<=names.keys() or len(set(vehicles))!=len(vehicles):raise ValueError('请明确选择车型，不能重复或留空')
        rows=c.execute("""select r.id,r.vehicle_id,r.assembly_id,r.speed_mps,r.diagnostics
            from run r where r.status='verified' and r.yaw_deg=0 and r.vehicle_id=any(%s)
            order by (r.speed_mps=30) desc,(r.assembly_id is null) desc,r.vehicle_id,r.id""",(vehicles,)).fetchall()
        bodies={vid:(decode(ROOT/'work/underbody/geometry.json') if vid==speed.STOCK else car)['stl_sha256'] for vid,car in c.execute('select id,geometry from vehicle where id=any(%s)',(vehicles,))}
        entries={}
        def add(vid,p,t,src=None,asset=None,original=None):
            key=digest([signature,vid,bodies[vid],p,t])
            if key in entries:return
            entries[key]=dict(sample=key,vehicle_id=vid,name=names[vid],body=bodies[vid],parts=p,kmh10=t,
                source=src,asset=asset,original=original,stage='pending',tag=uid('q6'))
        for src,vid,aid,v,m in rows:
            if include_history and 'custom_stl' not in m.get('variant',{}).get('parameters',{}):add(vid,normalize(m.get('variant',{}).get('parameters',{})),round(v*36),src,aid,audit(m))
        for t in ticks:
            for p in [{},normalize(WING),*samples]:
                for vid in vehicles:add(vid,p,t)
        if len(entries)>250:raise ValueError('单批最多 250 个工况，请分批提交')
        from app.surrogate import eligible
        previous={r['sample']:r for r in all_of(KEY,c) if eligible(r,signature)}
        for key,e in list(entries.items()):
            if key in previous and previous[key].get('evidence'):entries[key]=dict(previous[key],reused=True,source=e['source'],original=e['original'])
        frozen=digest([vehicles,kind,count,seed,ticks,include_history,sorted((k,e.get('source'),e.get('evidence')) for k,e in entries.items())])
        reused=sum(bool(i.get('reused')) for i in entries.values())
        if preview:
            return dict(plan_id=frozen,vehicles=vehicles,names=[names[v] for v in vehicles],kind=kind,
                        speeds_kmh=sorted({e['kmh10']/10 for e in entries.values()}),include_history=include_history,
                        size=len(entries),new=len(entries)-reused,reused=reused,auto_replenish=False)
        if not plan_id or frozen!=plan_id:raise ValueError('计划已更改，请重新预检并确认')
        campaign=dict(scope_locked=True,no_replenish=True,plan_id=frozen,id=uid('train'),created=now(),profile=signature,state='running',kind=kind,seed=seed,
                      speeds=ticks,items=sorted(entries.values(),key=lambda i:(not i['source'],len(i['parts']),i['kmh10']!=1080)),count=count,vehicles=vehicles)
        if last:put(KIND,last['id'],last,c)
        put(KIND,ACTIVE,campaign,c)
        return dict(id=campaign['id'],size=len(entries),reused=sum(bool(i.get('reused')) for i in entries.values()))

def geometry(item):
    vid=item['vehicle_id'];aid=item['asset'];p=item['parts']
    parent=ROOT/'work/underbody' if vid==speed.STOCK else DATA/'vehicles'/vid
    if vid!=speed.STOCK:
        from app.vehicles import restore
        restore(vid)
    g=decode(parent/'geometry.json')
    if g['stl_sha256']!=item['body']:raise ValueError('原车几何已更改')
    if p:
        with sql() as c:base=next((tag for tag,asset,_,_ in speed.legacy(c,vid) if not asset),'geometry-'+digest(g['stl_sha256'])[:14])
        aid=aid or (assembly_id(p) if vid==speed.STOCK else fitted_id(vid,g['stl_sha256']['body'],p,base))
        parent=ASSEMBLIES/aid
        if not (parent/'geometry.json').is_file():speed.geometry(dict(vehicle_id=vid,setup=dict(asset=aid,parts=p,anchor=base)))
        g=decode(parent/'geometry.json')
        if g['variant']['parameters']!=p or g['variant']['assembly_id']!=aid or g['variant']['original_body']!=item['body']['body']:
            raise ValueError('组合几何不匹配')
    elif aid:raise ValueError('未找到装配参数')
    return parent.relative_to(ROOT).as_posix(),g

TERMINAL=('accepted','rejected')
def busy(c):
    return bool(c.execute("""select 1 from job where kind in ('mesh','solve')
        and state in ('queued','leased','running') limit 1""").fetchone()) or stopping(c)

def control(action):
    with sql(True) as c:
        b=get(KIND,ACTIVE,c)
        if action not in ('pause','resume','cancel') or b['state'] not in ('running','paused'):raise ValueError('没有可操作的批次')
        if action=='resume' and b['profile']!=profile():raise ValueError('计算版本变化，请重新创建批次')
        b['state']={'pause':'paused','resume':'running','cancel':'cancelled'}[action]
        put(KIND,ACTIVE,b,c)
        return b['state']

def save(b,item,state,**changes):
    with sql(True) as c:
        cur=get(KIND,ACTIVE,c)
        if cur['id']!=b['id']:raise RuntimeError('stale batch')
        item.update(changes,stage=state,updated=now())
        cur['items']=[item if i['tag']==item['tag'] else i for i in cur['items']]
        put(KIND,ACTIVE,cur,c)
        if state in TERMINAL:put(KEY,item['tag'],item,c)

def call(path,action):
    cmd=[PY,'-u','tools/train_quality.py',path.name] if action=='audit' else [PY,'-u','tools/train_worker.py',path.name,action]
    if action=='repair':cmd=[PY,'-u','tools/train_wall.py',path.name]
    with (path/'pipeline.log').open('ab') as log:
        code=subprocess.call(cmd,cwd=ROOT,env=env(),stdin=subprocess.DEVNULL,stdout=log,stderr=log,creationflags=0x8000000|0x4000)
    if code:raise ValueError(tail(path/'pipeline.log',800).strip()[-480:])

def tail(path,n=1700):
    if not path.is_file():return ''
    with path.open('rb') as f:
        f.seek(max(0,path.stat().st_size-n))
        return f.read().decode('utf8','replace').replace('\x00','')

def archive(path):
    file=io.BytesIO()
    with zipfile.ZipFile(file,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=3) as z:
        for pattern in ('*.json','iterations.csv','log.*','pipeline.log','system/*','constant/*Properties','0/*','postProcessing/*/0/*.dat'):
            for p in path.glob(pattern):
                if p.is_file():z.write(p,p.relative_to(path).as_posix())
    return objects.register(file.getvalue(),'training',name=path.name+'.zip',key='local-data/v2/training/'+path.name+'.zip')

def prepare(b,item,path):
    if shutil.disk_usage(P6).free<6*1024**3:raise RuntimeError('WSL 磁盘空间不足')
    directory,g=geometry(item)
    if item.get('source'):
        with sql() as c:
            m=c.execute("select diagnostics from run where id=%s and status='verified'",(item['source'],)).fetchone()[0]
        if m['source_sha256']!=g['source_sha256'] or abs(g['area_m2']-m['area_m2'])>1e-6:raise ValueError('原算例几何不一致')
    key=digest([b['profile'],g['stl_sha256'],boxes(g)])
    cache=None
    for r in all_of(KEY):
        if r.get('mesh')==key and r.get('mesh_ok') and (P6/r['tag']/'constant/polyMesh/points').exists():
            cache=r['tag'];break
    item.update(mesh=key,cache=cache,assembly=g.get('variant',{}).get('assembly_id'),profile=b['profile'])
    cond=dict(tag=item['tag'],geometry=directory,stl=g['stl_sha256'],parts=item['parts'],mesh_version=key,
              boxes=boxes(g),kmh10=item['kmh10'],yaw_deg=0,ranks=12,scheme='upwind',turbulence='kEpsilon',
              relax=.58,p_relax=.25,steps=item.get('steps',STEPS),cache=cache,solver_sha=sha(P6/'filter3/warmSimpleFoam'))
    encode(path/'condition.json',cond)

def check_report(item,path):
    m=decode(path/'quality.json')
    if m['case']!=item['tag'] or m['engineering_release'] or m['scope']!='numerical_screening':raise ValueError('invalid QA')
    if decode(path/'condition.json')['steps']!=item.get('steps',STEPS):raise ValueError('step count mismatch')
    item['quality']=m
    if m['eligible'] and m['checks'] and all(m['checks'].values()):
        x=m['stats']
        item['label']={k:x[k]['mean'] for k in ('Cd','Cl(f)','Cl(r)','drag_N','front_down_N','rear_down_N')}
        if item.get('original'):
            item['change_N']=[item['label'][k]-v for k,v in zip(('drag_N','front_down_N','rear_down_N'),item['original']['old_N'])]
        return 'accepted'
    return 'rejected'

def can_repair(path,reason):
    if 'Not a body or wheel boundary' not in reason and 'MESH_CHECK_FAILED' not in reason:return False
    return any((path/'constant/polyMesh/sets'/name).exists() for name in
               ['lowQualityTetFaces','lowWeightFaces','lowVolRatioFaces','skewFaces','nonOrthoFaces'])

def extension(i):
    # One fixed continuation when the fields and the mesh are valid, but convergence is incomplete.
    if i['stage']!='rejected' or not i.get('evidence') or i.get('steps')!=2800 or i.get('restart'):return
    q=i.get('quality',{})
    if not q.get('reasons') or set(q['reasons'])-{'residual_pass','loads'} or q['max_filter_fraction']!=0:return
    for field,v in q['median_residuals'].items():
        if v>=(5.e-4 if field=='p' else 5.e-5):return
    keep=('sample','vehicle_id','name','body','parts','kmh10','source','asset','original','extra_speed','replacement_for','mesh','assembly','profile')
    attempts=i.get('attempts',[])+[dict(tag=i['tag'],issues=q['reasons'],evidence=i['evidence'],steps=i['steps'],median_residuals=q['median_residuals'])]
    return dict({k:i[k] for k in keep if k in i},tag=uid('q6'),stage='restart_ready',steps=3020,
                mesh_ok=True,restart=i['tag'],attempts=attempts,extension_sha=sha(ROOT/'tools/train_extend.py'))

def restart_case(item,path):
    path.mkdir(exist_ok=False)
    parent=decode(P6/item['restart']/'condition.json')
    parent.update(steps=item['steps'],restart=item['restart'],tag=item['tag'])
    encode(path/'condition.json',parent)
    if sha(ROOT/'tools/train_extend.py')!=item['extension_sha']:raise ValueError('续算版本变化')
    cmd=['wsl.exe','-d','AeroUbuntu','-u','aero','--cd',str(ROOT),'--exec','bash','-c',
        'source /usr/lib/openfoam/openfoam2412/etc/bashrc && exec nice -n 10 python3 -u tools/train_extend.py "$@"','extend',item['tag']]
    with (path/'pipeline.log').open('ab') as log:
        rc=subprocess.call(cmd,cwd=ROOT,stdin=subprocess.DEVNULL,stdout=log,stderr=log,creationflags=0x8000000)
    if rc:raise ValueError(tail(path/'pipeline.log',650)[-480:])

def next_attempt(i):
    # One longer cold start with the same mesh, equations, unassisted final window and tolerances.
    if i['stage']!='rejected' or i.get('steps',STEPS)>=2800 or i.get('attempts') or not i.get('mesh_ok') or not i.get('evidence'):return None
    q=i.get('quality') or {}
    reasons=set(q.get('reasons',[]))
    if not reasons or not reasons<={'residual_pass','loads'}:return None
    keep=('sample','vehicle_id','name','body','parts','kmh10','source','asset','original','extra_speed')
    return dict({k:i[k] for k in keep if k in i},tag=uid('q6'),stage='pending',steps=2800,
                attempts=[dict(tag=i['tag'],issues=q['reasons'],evidence=i['evidence'],steps=i.get('steps',STEPS),
                               median_residuals=q['median_residuals'])])

def requeue(bid,prior):
    retry=next_attempt(prior) or extension(prior)
    if not retry:return False
    with sql(True) as c:
        cur=get(KIND,ACTIVE,c)
        if cur['id']!=bid or cur['state'] not in ('running','paused'):return False
        for n,i in enumerate(cur['items']):
            if i['tag']==prior['tag'] and i['stage']=='rejected':
                cur['items'][n]=retry
                put(KIND,ACTIVE,cur,c)
                return True
    return False

def run_phase(b,item):
    path=P6/item['tag'];phase=item['stage']
    try:
        if phase=='pending':
            path.mkdir(exist_ok=False)
            save(b,item,'preparing',started=now())
            prepare(b,item,path)
            save(b,item,'ready')
        elif phase=='restart_ready':
            save(b,item,'solving',started=now())
            restart_case(item,path)
            save(b,item,'solved')
        elif phase=='ready':
            save(b,item,'meshing')
            try:call(path,'mesh')
            except ValueError as exc:
                if not can_repair(path,str(exc)):raise
                item.update(wall_repair_sha=sha(ROOT/'tools/train_wall.py'))
                call(path,'repair')
            save(b,item,'meshed',mesh_ok=True)
        elif phase=='wall_repair':
            save(b,item,'meshing',wall_repair_sha=sha(ROOT/'tools/train_wall.py'))
            call(path,'repair')
            item.pop('error',None)
            item.pop('failed_at',None)
            save(b,item,'meshed',mesh_ok=True)
        elif phase=='meshed':
            save(b,item,'solving')
            call(path,'solve')
            save(b,item,'solved')
        elif phase=='solved':
            save(b,item,'checking')
            call(path,'audit')
            result=check_report(item,path)
            item['evidence']=archive(path)
            save(b,item,result,elapsed=round(now()-item['started'],1))
        else:
            # Fail closed on an unclean worker exit. Never reuse a partial solve.
            with sql(True) as c:
                cur=get(KIND,ACTIVE,c)
                cur.update(state='paused',error='发现中断的计算，请核查 WSL 进程并取消本批后重新创建')
                put(KIND,ACTIVE,cur,c)
    except Exception as exc:
        traceback.print_exc()
        if path.is_dir():
            try:item['evidence']=archive(path)
            except Exception:traceback.print_exc()
        save(b,item,'rejected',error=str(exc)[-500:],failed_at=phase)

def monitor():
    b=get(KIND,ACTIVE,missing=True)
    if not b or b['state'] not in ('running','paused','cancelled'):return
    active=next((i for i in b['items'] if i['stage'] in ('preparing','meshing','checking','solving')),None)
    if not active:return
    row=progress(active)
    return dict(training=True,job_id=active['tag'],name='P6 · '+active['name']+' · '+str(row['kmh'])+' km/h',
                step=row['step'],steps=row['steps'],stage=row['stage'],mpi_ranks=12,backend='cpu',rate=None)

def replenish(b):
    # Preserve rejected rows. Only replace failed single-axis DOE points, never history or the 6-degree reference.
    if b.get('no_replenish') or b.get('scope_locked') or b['kind']!='rear_wing' or b['state'] not in ('running','paused'):return []
    added=[];step=20/b['count']
    grid=[x['rear_wing']['geometric_angle_deg'] for x in sampling('rear_wing',b['count'],b['seed'])]
    for i in list(b['items']):
        if len(b['items'])>=250:break
        if i['stage']!='rejected' or i.get('source') or list(i['parts'])!=['rear_wing'] or i.get('replacement_for'):continue
        angle=i['parts']['rear_wing']['geometric_angle_deg']
        if angle not in grid:continue
        previous=[x for x in b['items'] if x.get('replacement_for')==i['tag']]
        if len(previous)>=2 or any(x['stage']!='rejected' for x in previous):continue
        for offset in (.30,-.30):
            p=normalize({'rear_wing':{'geometric_angle_deg':round(angle+step*offset,2)}})
            key=digest([b['profile'],i['vehicle_id'],i['body'],p,i['kmh10']])
            if any(x['sample']==key for x in b['items']):continue
            n={k:i[k] for k in ['vehicle_id','name','body','kmh10']}
            n.update(sample=key,parts=p,source=None,asset=None,original=None,stage='pending',tag=uid('q6'),
                     replacement_for=i['tag'],steps=2800)
            b['items'].append(n);added.append((i['tag'],n['tag'],p['rear_wing']['geometric_angle_deg']))
            break
    return added

def fill_pending():
    with sql(True) as c:
        b=get(KIND,ACTIVE,c)
        additions=replenish(b)
        if additions:put(KIND,ACTIVE,b,c)
        return additions

def dispatch():
    # Invoked exclusively by app.worker under the existing process lock.
    b=get(KIND,ACTIVE,missing=True)
    if not b or b['state']!='running':return False
    with sql() as c:
        if busy(c):return False
    if b['profile']!=profile():
        control('pause')
        return False
    if not all(i.get('reused') for i in b['items']):
        from app.compute import sample
        from app.schedule import guard
        if guard({},sample(),60):return False
    i=next((x for x in b['items'] if x['stage'] not in TERMINAL),None)
    if i:
        run_phase(b,i)
        if requeue(b['id'],i):return True
    cur=get(KIND,ACTIVE)
    if cur['id']!=b['id']:return True
    if not i or i['stage'] in TERMINAL:
        from app.surrogate import publish_dataset
        if fill_pending():cur=get(KIND,ACTIVE)
        publish_dataset(cur)
    return True

def progress(i,include_log=False):
    path=P6/i['tag']
    s=i['stage']
    stage_log=tail(path/'pipeline.log') if include_log or s in ('meshing','solving') else ''
    stage_log='\n'.join(line for line in stage_log.splitlines() if '�' not in line)
    filename='log.continuation' if i.get('restart') and s=='solving' else 'log.simpleFoam'
    if s in ('meshing','ready') or i.get('failed_at')=='ready':
        files=re.findall(r'RUN (\w+)',stage_log)
        filename='log.'+files[-1] if files else 'pipeline.log'
        if filename=='log.checkMesh':filename='pipeline.log'
    raw=tail(path/filename,4000) if (include_log and s not in ('pending','preparing') or s=='solving') else ''
    nums=re.findall(r'^Time = (\d+)',raw,re.M)
    total=i.get('steps',STEPS)
    step=int(nums[-1]) if nums else total if s in ('solved','checking','accepted') or i.get('quality') else 0
    if i.get('restart') and s=='solving' and not nums:step=total-220
    out=dict(tag=i['tag'],stage=s,source=i.get('source'),vehicle_id=i['vehicle_id'],name=i['name'],
             kmh=i['kmh10']/10,parts=i['parts'],steps=total,attempts=i.get('attempts',[]),replacement_for=i.get('replacement_for'),step=step,activity=filename[4:] if s=='meshing' else '',reused=i.get('reused',False),
             issues=i.get('quality',{}).get('reasons',[]),error=i.get('error',''))
    if include_log:
        out.update(log=(stage_log+'\n'+raw).strip()[-5100:],quality=i.get('quality'),original=i.get('original'),change_N=i.get('change_N'))
    return out

def status(tag=''):
    b=get(KIND,ACTIVE,missing=True)
    if not b:return dict(state='idle',items=[],size=0)
    if tag:
        i=next((x for x in b['items'] if x['tag']==tag),None)
        if not i and any(tag==a['tag'] for x in b['items'] for a in x.get('attempts',[])):
            i=get(KEY,tag,missing=True)
        if not i:raise ValueError('未找到该样本')
        return progress(i,True)
    items=[progress(i) for i in b['items']]
    from app.surrogate import releases
    available={}
    for batch in releases(b):
        for model_id,m in batch.get('models',{}).items():
            if m['approved'] and model_id not in available:
                available[model_id]=dict(m,release=batch['version'])
    for model_id,m in b.get('models',{}).items():
        if model_id not in available:available[model_id]=dict(m,approved=False,release=None)
    return dict(id=b['id'],state=b['state'],error=b.get('error'),size=len(items),items=items,
                done=sum(i['stage'] in TERMINAL for i in items),accepted=sum(i['stage']=='accepted' for i in items),
                historical=sum(bool(i['source']) for i in items),version=b.get('version') if b.get('artifact') else None,
                models=[{k:m[k] for k in ('name','vehicle_id','axes','n','groups','mae','baseline','approved','bounds','parts','release')}
                        for m in available.values()])

def export(version):
    m=get('training_dataset',version)
    return objects.read(m['artifact'])

def complete_speed_grid():
    """Fill missing stock speeds from the same batch's historical grid. Only appends pending items."""
    with sql(True) as c:
        b=get(KIND,ACTIVE,c)
        if b.get('scope_locked') or b['state'] not in ('running','paused') or b['profile']!=profile():raise ValueError('当前批次无法追加工况')
        stock=[i for i in b['items'] if not i['parts']]
        ticks=sorted(set(i['kmh10'] for i in stock))
        extra=[]
        for vid in b['vehicles']:
            originals=[i for i in stock if i['vehicle_id']==vid]
            if not originals:continue
            ref=originals[0]
            for t in ticks:
                if any(i['kmh10']==t for i in originals):continue
                key=digest([b['profile'],vid,ref['body'],{},t])
                extra.append(dict(sample=key,vehicle_id=vid,name=ref['name'],body=ref['body'],parts={},kmh10=t,source=None,
                                  asset=None,original=None,stage='pending',tag=uid('q6'),extra_speed=True))
        if len(b['items'])+len(extra)>250:raise ValueError('超过 250 个工况')
        idx=next((n for n,i in enumerate(b['items']) if i['stage']=='pending' and not i['source']),len(b['items']))
        b['items'][idx:idx]=extra
        put(KIND,ACTIVE,b,c)
        return [(i['vehicle_id'],i['kmh10']/10) for i in extra]

if __name__=='__main__':
    if sys.argv[1:]==['--complete-stock-grid']:print(complete_speed_grid())
    else:raise SystemExit('Use --complete-stock-grid to fill missing stock speeds in the active batch.')
