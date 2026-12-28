"""Local persistent revision graph, audit events and durable job queue."""
import os,sqlite3,time,uuid,re,threading,contextlib,subprocess
from app.spec import *
from app.infra import PG
from app import results as res
DB=DATA/('workbench.sqlite' if os.environ.get('AERO_PORT')=='18764' else 'projects.sqlite')
PY=os.environ.get('AERO_PYTHON',r'F:\Anaconda\python.exe')
PORT=int(os.environ.get('AERO_PORT','18762'))
HOST=f'http://127.0.0.1:{PORT}'
WSROOT=Path(r'\\wsl.localhost\AeroUbuntu\home\aero\aero-runs')
END=('failed','completed','cancelled','mesh_ready','interrupted')
def uid(prefix):return prefix+'-'+uuid.uuid4().hex[:14]
def pack(obj):return json.dumps(obj,separators=(',',':'),ensure_ascii=False,allow_nan=False)
def now():return round(time.time(),3)
def setup():
    DATA.mkdir(exist_ok=True);ASSEMBLIES.mkdir(exist_ok=True);(DATA/'jobs').mkdir(exist_ok=True)
    with sql() as c:
        c.execute('PRAGMA journal_mode=WAL')
        c.executescript('''
        CREATE TABLE IF NOT EXISTS objects(kind TEXT,id TEXT,data TEXT,updated REAL,PRIMARY KEY(kind,id));
        CREATE TABLE IF NOT EXISTS receipts(key TEXT PRIMARY KEY,signature TEXT,response TEXT);
        CREATE TABLE IF NOT EXISTS events(seq INTEGER PRIMARY KEY,ts REAL,kind TEXT,target TEXT,data TEXT);
        ''')
@contextlib.contextmanager
def sql(write=False):
    c=sqlite3.connect(DB,timeout=20)
    try:
        if write:c.execute('BEGIN IMMEDIATE')
        yield c
        c.commit()
    finally:c.close()
def stopping(c=None):
    command=get('lifecycle','server',c,True)
    return bool(command and command['stop_until']>now())
def get(kind,key,c=None,missing=False):
    if c is None:
        with sql() as conn:return get(kind,key,conn,missing)
    r=c.execute('select data from objects where kind=? and id=?',(kind,key)).fetchone()
    if not r:
        if missing:return None
        raise ValueError('NOT_FOUND '+kind)
    return json.loads(r[0])
def all_of(kind,c=None,limit=500):
    if c is None:
        with sql() as conn:return all_of(kind,conn,limit)
    return [json.loads(r[0]) for r in c.execute('select data from objects where kind=? order by updated desc,rowid desc limit ?',(kind,limit))]
def event(kind,key,data,c=None):
    if c is None:
        with sql(True) as conn:return event(kind,key,data,conn)
    c.execute('insert into events(ts,kind,target,data) values(?,?,?,?)',(now(),kind,key,pack(data)))
def put(kind,key,obj,c=None):
    if c is None:
        with sql(True) as conn:return put(kind,key,obj,conn)
    c.execute('insert or replace into objects values(?,?,?,?)',(kind,key,pack(obj),now()))
    if kind in ('job','viewCommand','conversation','design','import'):
        event(kind,key,obj if kind=='job' else {'id':key},c)
    return obj
def once(key,payload,action):
    if key and not re.fullmatch('[a-zA-Z0-9_.:-]{1,145}',key):raise ValueError('Invalid idempotency key')
    with sql(True) as c:
        if key:
            row=c.execute('select signature,response from receipts where key=?',(key,)).fetchone()
            if row:
                if row[0]!=digest(payload):raise ValueError('IDEMPOTENCY_CONFLICT')
                return json.loads(row[1])
        data=action(c)
        if key:c.execute('insert into receipts values(?,?,?)',(key,digest(payload),pack(data)))
        return data
if PG:
    from app.pgstore import setup,sql,get,put,event,all_of,once
def revision(c,name,parts,parent=None,disabled=None,design=None):
    if not isinstance(name,str) or not 1<=len(name.strip())<=68:raise ValueError('方案名称长度 1–68')
    parts=normalize(parts)
    did=design['design_id'] if design else uid('design')
    rev=design['revision']+1 if design else 0
    disabled=sorted(set(disabled or []).intersection(parts))
    active={k:v for k,v in parts.items() if k not in disabled}
    entry=dict(design_id=did,revision=rev,revision_id=did+'-r'+str(rev),name=name,
        parts=parts,disabled=disabled,active=active,parent=parent,assembly_id=assembly_id(active),updated=now())
    source=design or (get('revision',parent,c) if parent and parent.startswith('design-') else {})
    if res.imported(parent):
        m=res.summary(parent)
        source=dict(vehicle_id=m['vehicle_id'],baseline=m.get('variant',{}).get('baseline',parent))
    if source.get('vehicle_id'):
        from app.vehicles import lookup
        vid=source['vehicle_id'];base=source['baseline']
        h=lookup(vid)['geometry']['stl_sha256']['body']
        entry.update(vehicle_id=vid,baseline=base,assembly_id=fitted_id(vid,h,active,base))
    put('revision',entry['revision_id'],entry,c)
    return put('design',did,entry,c)
def change(action,design_id,expected_revision,kind,params,enabled=True,key=''):
    def apply(c):
        d=get('design',design_id,c)
        if d['revision']!=expected_revision:raise ValueError('STALE_REVISION 版本已经改变，请刷新')
        parts=d['parts'];disabled=set(d['disabled'])
        if template_key(kind) not in TEMPLATES:raise ValueError('INVALID_TEMPLATE')
        if d.get('vehicle_id') and kind=='rear_diffuser' and isinstance(params,dict) and {'entry_x_mm','exit_height_mm'}&params.keys():
            raise ValueError('自动定位扩散器时请设置 length_mm 和 angle_deg')
        if action=='add':
            if kind in parts:raise ValueError('PART_EXISTS 请编辑已安装的零件')
            parts[kind]=params
        elif kind not in parts:raise ValueError('PART_MISSING '+kind)
        elif action=='remove':parts.pop(kind)
        elif action=='update':parts[kind].update(param_patch(kind,params,parts[kind]))
        elif action=='toggle':
            if enabled:disabled.discard(kind)
            else:disabled.add(kind)
        else:raise ValueError('Unknown operation')
        return revision(c,d['name'],parts,d['revision_id'],disabled,d)
    return once(key,[action,design_id,expected_revision,kind,params,enabled],apply)
def env():
    return {**os.environ,'AERO_SCIENCE':'1','PYTHONIOENCODING':'utf-8','PYTHONPATH':str(Path(os.environ['LOCALAPPDATA'])/'AeroTunnel/post-libs')}
def run_py(module,*args,payload='',timeout=240):
    if PG and module in ('app.geometry','app.fit_geometry','app.refit') and payload:
        cfg=json.loads(payload)
        if module=='app.refit':cfg=cfg['parts']
        if imported_parts(cfg):
            from app.custom import ensure_all
            ensure_all(cfg)
    r=subprocess.run([PY,'-m',module,*args],cwd=ROOT,env=env(),input=payload,text=True,capture_output=True,
                     encoding='utf8',errors='replace',timeout=timeout,creationflags=0x8000000)
    if r.returncode:raise ValueError((r.stderr or r.stdout).strip().splitlines()[-1][:350])
    return r.stdout
geometry_lock=threading.Lock()
def prepare(revision_id):
    d=get('revision',revision_id)
    if not d['active']:raise ValueError('EMPTY_ASSEMBLY 原车已有计算结果，请添加或启用部件')
    with geometry_lock:
        p=ASSEMBLIES/d['assembly_id']
        if d.get('vehicle_id'):
            from app.vehicles import restore
            restore(d['vehicle_id'])
            run_py('app.fit_geometry',d['vehicle_id'],d['baseline'],payload=pack(d['active']))
        else:run_py('app.geometry',payload=pack(d['active']))
        if not (p/'wall.json').is_file() or not (p/'outline.v1').is_file():run_py('app.mesh_preview',p.name)
        g=decode(p/'geometry.json')
        if g['variant']['parameters']!=d['active']:raise ValueError('STALE_ASSEMBLY')
        result=dict(assembly_id=d['assembly_id'],revision_id=revision_id,geometry_hash=g['stl_sha256']['body'],parts=d['active'],
                mounts=g['variant']['mounts'],checks=decode(p/'checks.json'),status='solid_checked',bounds_m=g['body_bounds_m'])
        if d.get('vehicle_id'):result.update(vehicle_id=d['vehicle_id'],baseline=d['baseline'])
        if PG:
            from app.publication import upload
            upload(p)
        put('assembly',d['assembly_id'],result)
        return result
def link_case(tag):
    if tag==BASE:return
    if get('import',tag,missing=True):return
    m=res.summary(tag)
    if 'variant' not in m:return
    res.verify(tag);v=m['variant'];p=v['parameters']
    with sql(True) as c:
        if get('import',tag,c,True):return
        rid=None
        for j in all_of('job',c):
            if j.get('run_id')==tag:rid=j['revision_id'];break
        if not rid:
            d=revision(c,res.label(m)+' · 验证',p)
            rid=d['revision_id']
            jid=uid('job')
            put('job',jid,dict(job_id=jid,revision_id=rid,run_id=tag,assembly_id=v['assembly_id'],compare_to=BASE,
                            stage='completed',mode='solve',created=now(),updated=now(),cached=True,source='reference_test',
                            comparison_id=BASE+'--'+tag,step=1000),c)
        put('import',tag,{'revision_id':rid,'run_id':tag},c)
def queue(asm,rid,mode,compare_to,key,force=False,reuse_only=False):
    if PG and get('assembly',asm).get('vehicle_id'):
        from app.fit_jobs import enqueue
        return enqueue(asm,rid,mode,compare_to,key,force,reuse_only)
    if res.imported(compare_to):raise ValueError('装配对比请选择同车型的参照')
    if mode not in ['solve','mesh']:raise ValueError('INVALID_MODE')
    res.summary(compare_to)
    a=get('assembly',asm)
    d=get('revision',rid or a['revision_id'])
    if d['assembly_id']!=asm:raise ValueError('STALE_REVISION')
    rid=d['revision_id']
    if PG:
        from app.publication import require_evidence,catalog
        require_evidence([compare_to])
    matched=next((i['run_id'] for i in reversed(catalog() if PG else res.runs()) if i['assembly_id']==asm),None)
    if matched and not force and mode=='solve':
        if decode(res.path(matched)/'logs/geometry.json')['stl_sha256']['body']!=a['geometry_hash']:raise ValueError('STALE_GEOMETRY')
        if PG:require_evidence([matched])
        comp=res.compare(compare_to,matched)
        cert=decode(DATA/'verified'/(matched+'.json'))
        if cert.get('recipe')!=recipe():matched=None
    else:matched=None
    if reuse_only and not matched:raise ValueError('当前装配没有通过核验的同工况结果，未启动新求解。')
    def insert(c):
        if stopping(c):raise ValueError('SERVICE_STOPPING')
        if PG and not reuse_only:
            existing=c.execute("""select payload from job where state in ('queued','leased','running') and kind=%s
                                   and assembly_id=%s and compare_to=%s limit 1""",(mode,asm,compare_to)).fetchone()
            if existing:return {**existing[0],'deduplicated':True}
        elif not PG:
            for j in all_of('job',c):
                if j['stage'] not in END and j['assembly_id']==asm and j['mode']==mode and j['compare_to']==compare_to:
                    return {**j,'deduplicated':True}
        jid=uid('job')
        job=dict(job_id=jid,revision_id=rid,assembly_id=asm,compare_to=compare_to,mode=mode,
            created=now(),updated=now(),stage='queued',step=0,cached=False,run_id=None,force_recompute=force)
        if matched:
            job.update(cached=True,cache_key=res.verify(matched)['cache_key'],stage='completed',run_id=matched,comparison_id=comp['comparison_id'],step=1000)
        return put('job',jid,job,c)
    return once(key,['run',asm,rid,mode,compare_to,force]+(['cached'] if reuse_only else []),insert)
def job_update(jid,**fields):
    with sql(True) as c:
        d=get('job',jid,c)
        if d['stage'] in END:return d
        if PG:
            from app.pgstore import renew
            renew(c,jid)
        d.update(fields,updated=now())
        return put('job',jid,d,c)
def cancel(jid):
    with sql(True) as c:
        d=get('job',jid,c)
        if d['stage'] in END:return d
        d.update(cancel=True,updated=now())
        if d['stage']=='queued':d['stage']='cancelled'
        return put('job',jid,d,c)
