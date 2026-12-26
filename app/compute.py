"""Read-only system telemetry and locally qualified pressure-solver profiles."""
import ctypes, json, os, re, shutil, subprocess, threading, time
from functools import lru_cache
from app import pressure
from app.spec import ROOT, sha, digest
from app.store import WSROOT, PG, END, all_of
LAB=WSROOT.parent/'aero-gpu'
ENGINES={'cpu':'CPU · GAMG','petsc':'GPU · PETSc4FOAM','ogl':'GPU · OGL','amgx':'GPU · AmgX'}
LIBS={'petsc':'libpetscFoam.so','ogl':'libOGL.so','amgx':'libXunAmgx.so'}
_lock=threading.Lock()
_ticks=None
_last=None
_sample={}
_when=-100

def system():
    global _ticks
    if os.name!='nt':return None,None
    kernel=ctypes.windll.kernel32
    idle,kernel_time,user=(ctypes.c_ulonglong() for i in range(3))
    cpu=None
    if kernel.GetSystemTimes(ctypes.byref(idle),ctypes.byref(kernel_time),ctypes.byref(user)):
        total=kernel_time.value+user.value
        if _ticks and total>_ticks[0]:
            cpu=max(0,min(100,round(100*(1-(idle.value-_ticks[1])/(total-_ticks[0])),1)))
        _ticks=total,idle.value
    class Memory(ctypes.Structure):
        _fields_=[('length',ctypes.c_uint32),('load',ctypes.c_uint32)]+[(x,ctypes.c_uint64) for x in ('total','available','pf','apf','virt','avirt','ext')]
    m=Memory()
    m.length=ctypes.sizeof(m)
    ram=dict(total=round(m.total/2**30,1),used=round((m.total-m.available)/2**30,1)) if kernel.GlobalMemoryStatusEx(ctypes.byref(m)) else None
    return cpu,ram

def guest():
    # WSL memory may be capped far below Windows RAM. Read both budgets.
    if os.name!='nt' or not PG:return None
    try:
        root=WSROOT.parents[2]
        with (root/'proc/meminfo').open() as f:info=f.read(4096)
        values={k:int(v)/2**20 for k,v in re.findall(r'^(MemTotal|MemAvailable):\s+(\d+) kB',info,re.M)}
        threads=0
        with (root/'sys/devices/system/cpu/online').open() as f:
            for group in f.read(256).strip().split(','):
                ends=list(map(int,group.split('-')))
                threads+=ends[-1]-ends[0]+1
        return dict(total=round(values['MemTotal'],2),used=round(values['MemTotal']-values['MemAvailable'],2),threads=threads)
    except (OSError,KeyError,ValueError,IndexError):return None

def nvidia():
    exe=shutil.which('nvidia-smi')
    if not exe:return None
    try:
        out=subprocess.check_output([exe,'-i','0','--query-gpu=name,driver_version,utilization.gpu,memory.used,memory.total,temperature.gpu,power.draw','--format=csv,noheader,nounits'],
            text=True,stderr=subprocess.DEVNULL,timeout=3,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        name,driver,*values=[s.strip() for s in out.strip().split(',')]
        if len(values)!=5:return None
        def number(v):return float(v) if re.fullmatch(r'[\d]+(?:\.\d+)?',v) else None
        return dict(name=name,driver=driver,**dict(zip(('percent','used','total','temp','power'),map(number,values))))
    except (OSError,subprocess.SubprocessError,ValueError):return None

@lru_cache(maxsize=24)
def _signature(path,stamp,size):
    # Hash the large runtime where it lives, without copying it over the WSL share.
    if os.name=='nt' and path==WSROOT.parent/'aero-gpu/amgx/lib/libamgxsh.so':
        try:
            result=subprocess.check_output(['wsl.exe','-d','AeroUbuntu','-u','aero','--exec',
                '/usr/bin/sha256sum','/home/aero/aero-gpu/amgx/lib/libamgxsh.so'],
                stderr=subprocess.DEVNULL,timeout=10,creationflags=subprocess.CREATE_NO_WINDOW)
            code=result.split(maxsplit=1)[0].decode('ascii')
            if re.fullmatch('[0-9a-f]{64}',code):return code
        except (OSError,subprocess.SubprocessError,IndexError,ValueError):pass
    return sha(path)

def signature(path):
    stat=path.stat()
    return _signature(path,stat.st_mtime_ns,stat.st_size)

def same_gpu(doc,gpu):
    return doc['gpu']=={k:(gpu or {}).get(k) for k in ('name','driver')}

def profile(engine,gpu=None):
    if engine=='cpu':return dict(backend='cpu',mpi_ranks=12)
    if engine not in LIBS:raise ValueError('未知求解器')
    try:
        if engine=='amgx':
            doc=pressure.evidence(LAB)
            if not same_gpu(doc,gpu or nvidia()):raise ValueError('GPU changed')
            hashes=pressure.validate(engine,doc,LAB,LIBS,signature)
            return dict(backend=engine,mpi_ranks=12,backend_hash=digest([engine,12,hashes,doc['gpu']]))
        path=LAB/'qualified.json'
        data=json.loads(path.read_text(encoding='utf8'))
        row=data['engines'][engine]
        if (not (LAB/'lib'/LIBS[engine]).is_file() or not (LAB/'env').is_file() or
            row['library_sha']!=signature(LAB/'lib'/LIBS[engine]) or row['environment_sha']!=signature(LAB/'env') or
            row['solver_sha']!=signature(ROOT/'tools/gpu_solver.py') or len(set(row['vehicles']))<2 or
            type(row['mpi_ranks'])!=int or not 2<=row['mpi_ranks']<=16 or not row['passed']):
            raise ValueError()
        return dict(backend=engine,mpi_ranks=row['mpi_ranks'],backend_hash=digest([engine,row['mpi_ranks'],row['solver_sha'],row['environment_sha'],row['library_sha']]))
    except (KeyError,TypeError,ValueError,OSError):
        raise ValueError(ENGINES[engine]+' 尚未通过本机对照测试或环境已变化，请使用 CPU') from None

def comparisons(options,gpu=None):
    if len(options)<2:return []
    try:
        if (LAB/'p4/qualified.json').exists():
            doc=pressure.evidence(LAB)
            if not same_gpu(doc,gpu or nvidia()):return []
            return pressure.comparisons(doc,options,LAB,LIBS,signature)
        rows=json.loads((LAB/'qualified.json').read_text(encoding='utf8'))['results']
        return [dict(backend=r['backend'],model=r['vehicle'],vehicle=r['vehicle'],
                     seconds=round(r['solve_s'],1),ratio=round(r['speedup'],2),
                     max_delta_N=max(abs(r['delta_'+k]) for k in ('drag_N','front_N','rear_N')))
                for r in rows if r['passed'] and r['backend'] in options and r['steps']==100 and r['kmh']==90]
    except (ValueError,OSError,KeyError,TypeError):return []

def sample():
    global _sample,_when,_last
    with _lock:
        t=time.monotonic()
        if t-_when<1.8:return _sample
        cpu,mem=system()
        gpu=nvidia()
        options=['cpu']
        if PG and gpu:
            for engine in LIBS:
                try:profile(engine,gpu)
                except ValueError:continue
                options.append(engine)
        task=None
        tasks=[]
        if PG:
            active=[j for j in all_of('job') if j['stage'] not in END and j['stage']!='queued']
            if active:
                from app.pipeline import lane
                active.sort(key=lambda a:({'solver':0,'prep':1,'report':2}[lane(a)],a['job_id']))
                tasks=[dict(job_id=a['job_id'],name=a.get('name') or a['job_id'],stage=a['stage'],lane=lane(a),
                    backend=a.get('backend','cpu'),ranks=a.get('mpi_ranks',12),step=a.get('step',0),
                    perf=a.get('perf'),wait=a.get('lane_wait','')) for a in active]
                j=active[0]
                task={k:j.get(k) for k in ('name','job_id','stage','step')}
                task.update(backend=j.get('backend','cpu'),mpi_ranks=j.get('mpi_ranks',12),rate=None)
                key=(j['job_id'],j['stage'])
                step=j.get('step') or 0
                if j['stage']=='solving' and _last and key==_last[0] and t-_last[1]<30 and step>=_last[2]:
                    task['rate']=round((step-_last[2])/(t-_last[1]),2)
                _last=(key,t,step)
        if not task:_last=None
        _sample=dict(cpu=cpu,ram=mem,wsl=guest(),gpu=gpu,options=options,labels=ENGINES,comparison=comparisons(options,gpu),task=task,tasks=tasks,sampled_at=time.time())
        _when=t
        return _sample
