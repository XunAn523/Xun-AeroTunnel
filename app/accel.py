"""Versioned mesh and solver choices. Planning never changes a queued job."""
import json,math,os,re
from app.spec import ROOT,digest
from app.store import PG,get,put,sql

DEFAULTS={'parallel_mesh':False,'mpi':'auto','cuda':'auto','overlap':True}
FILES=('tools/cayman_case.py','tools/parallel_mesh.py','tools/stock_run.py','tools/job_stage.py','tools/p567/runtime.py')
MANUAL=('8','16','20','24')
def settings(c=None):
    value=(get('scheduler','execution',c,True) or {}) if PG else {}
    return {k:value.get(k,v) for k,v in DEFAULTS.items()}

def update(parallel_mesh,mpi,cuda,overlap):
    if not PG:raise ValueError('需要 V2 服务')
    if type(parallel_mesh)!=bool or type(overlap)!=bool or mpi not in ('auto','baseline','tuned',*MANUAL) or cuda not in ('auto','sync','async'):
        raise ValueError('执行策略无效')
    if mpi in MANUAL and int(mpi)>(os.cpu_count() or 1):raise ValueError('进程数超过本机逻辑 CPU 数量')
    with sql(True) as c:
        return put('scheduler','execution',dict(parallel_mesh=parallel_mesh,mpi=mpi,cuda=cuda,overlap=overlap),c)

def hashes():
    from app.compute import signature
    return {f:signature(ROOT/f) for f in FILES}

def cpu_name():
    if os.name=='nt':
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,r'HARDWARE\DESCRIPTION\System\CentralProcessor\0') as key:
            return winreg.QueryValueEx(key,'ProcessorNameString')[0].strip()
    with open('/proc/cpuinfo') as f:return re.search(r'model name\s*: (.*)',f.read())[1].strip()

def evidence():
    from app.compute import LAB,signature
    try:
        data=json.loads((LAB/'p567/qualified.json').read_text(encoding='utf8'))
        if (data['version']!=1 or data['files']!=hashes() or data['env']!=signature(LAB/'env')
            or data['logical']!=os.cpu_count() or data['cpu_model']!=cpu_name() or not data['vehicles']):return {}
        meshes=data['meshes']
        if not meshes['total'] or meshes['total']!=meshes['passed'] or not all(0<meshes[k]<1e6 for k in ('serial_s','parallel_s')):return {}
        batch=data['batch']
        if not batch['count'] or sum(r['count'] for r in data['vehicles'].values())!=batch['count']:return {}
        if not all(0<batch[k]<86400 for k in ('sequential','overlap')):return {}
        if not re.fullmatch('[a-f0-9]{64}',data['plugin']):return {}
        for key,row in data['vehicles'].items():
            if (not key or type(row['count'])!=int or row['count']<1
                or any(type(row[k])!=bool for k in ('cpu_ok','cpu_auto','async_ok','async_auto'))
                or (row['mode']=='core' and row['ranks']>16) or row['ranks']>data['logical']
                or (row['cpu_auto'] and not row['cpu_ok']) or (row['async_auto'] and not row['async_ok']) or row['ranks'] not in (4,8,12,16,20,24,32)
                or row['mode'] not in ('default','core','none')
                or any(not math.isfinite(row[k]) or row[k]<=0 for k in ('baseline','tuned','amgx','pipeline'))):return {}
            checks=row['confirm']
            if any(type(t['passed'])!=bool or not 0<t['seconds']<1e5 for t in checks.values()):return {}
            for kind,candidate,reference in [('cpu','tuned','baseline'),('async','pipeline','amgx')]:
                if not row[kind+'_auto']:continue
                a,b=checks[candidate],checks[reference]
                if row['count']<3 or not a['passed'] or not b['passed'] or a['seconds']>.95*b['seconds']:return {}
        try:valid=data['plugin']==signature(LAB/'lib/libXunPipeline.so')
        except OSError:valid=False
        if not valid:
            for row in data['vehicles'].values():row.update(async_auto=False,async_ok=False)
        data['plugin_valid']=valid
        return data
    except (IndexError,KeyError,TypeError,ValueError,OSError,AttributeError):return {}

def resolve(backend,row,setting,manual_async=False):
    n,bind,async_mode=12,'default',False
    if row and backend=='cpu' and row['cpu_ok'] and (setting['mpi']=='tuned' or setting['mpi']=='auto' and row['cpu_auto']):
        n,bind=row['ranks'],row['mode']
    if backend=='amgx' and row and row['async_ok'] and (setting['cuda']=='async' or setting['cuda']=='auto' and row['async_auto']):
        async_mode=True
    if backend=='cpu' and setting['mpi'] in MANUAL:
        target=int(setting['mpi'])
        if target<=(os.cpu_count() or 1) and not (row and target==row['ranks'] and not row['cpu_ok']):n,bind=target,'default'
    if backend=='amgx' and not row and manual_async and setting['cuda']=='async':async_mode=True
    return {'ranks':n,'bind':bind,'async':async_mode,'mesh':12 if setting['parallel_mesh'] else 1}

def can_try(data):
    return bool(data.get('plugin_valid') and any(x['async_ok'] for x in data['vehicles'].values()))

def picked(base,vid):
    if not PG:return base
    setting=settings()
    if base['backend'] not in ('cpu','amgx'):
        if not setting['parallel_mesh']:return base
        return bind_profile(base,{'ranks':base['mpi_ranks'],'bind':'default','async':False,'mesh':12})
    data=evidence()
    row=data.get('vehicles',{}).get(vid)
    perf=resolve(base['backend'],row,setting,can_try(data))
    if base['backend']=='amgx' and setting['cuda']=='async' and not perf['async']:
        raise ValueError('异步插件或数值复核未通过，请使用同步 AmgX')
    if base['backend']=='cpu' and setting['mpi'] in MANUAL and int(setting['mpi'])!=perf['ranks']:
        raise ValueError('该进程数超过预算或未通过当前车型的精度复核')
    if perf['async']:
        from app.compute import LAB,signature
        try:valid=signature(LAB/'lib/libXunPipeline.so')==data['plugin']
        except OSError:valid=False
        if valid:perf['plugin']=data['plugin']
        elif setting['cuda']=='async':raise ValueError('异步求解库已变更，请切换到同步模式')
        else:perf['async']=False
    if perf=={'mesh':1,'ranks':12,'bind':'default','async':False}:return base
    return bind_profile(base,perf)

def bind_profile(base,perf):
    from app.compute import signature,LAB
    if perf['async'] and (base['backend']!='amgx' or perf['plugin']!=signature(LAB/'lib/libXunPipeline.so')):
        raise ValueError('异步 AmgX 配置发生变化')
    return dict(backend=base['backend'],mpi_ranks=perf['ranks'],perf=perf,
                backend_hash=digest([base,perf,hashes()]))

def mesh_key(item,engine):
    # A parallel mesh can differ in topology. Never publish it under a serial mesh key.
    if (engine.get('perf') or {}).get('mesh')==12:
        return digest([item['key'],'parallel-12',hashes()])
    return item['key']

def public(vid):
    data=evidence() if PG else {}
    row=data.get('vehicles',{}).get(vid)
    saved=settings()
    return dict(settings=saved,measurements=row,meshes=data.get('meshes',{}),batch=data.get('batch',{}),
        cpu=resolve('cpu',row,saved),amgx=resolve('amgx',row,saved,can_try(data)),can_try_async=can_try(data))
