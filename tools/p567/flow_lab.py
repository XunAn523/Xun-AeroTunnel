"""Read-only, matched continuations of the original published step 1000 fields."""
import json,sys,os,time,shutil,re,statistics,tempfile,subprocess,csv,argparse
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'amgx'))
import bench as ref
import runtime
import amgx_solver
from gpu_benchmark import run,sha,active
ROOT=Path.home()/'aero-gpu/p567'
ref.LAB=ROOT/'flow'
CAT=json.loads((ref.HERE/'work/p4/catalog.json').read_text())
CARS=[s for s in CAT if not s['parts'] and s['kmh']==90]
def write(path,data):
    t=path.with_suffix('.tmp')
    t.write_text(json.dumps(data,allow_nan=False,indent=2))
    t.replace(path)

def prepare(src,n=12):
    if n not in runtime.RANKS or not re.fullmatch('[a-z0-9_-]+',src['run']) or not re.fullmatch('[a-f0-9]{64}',src['sha']):raise ValueError()
    base=ref.prepare(src)
    if n==12:return base
    path=base.parent/(base.name+'-'+str(n))
    if (path/'ready.json').exists():return path
    d=Path(tempfile.mkdtemp(dir=path.parent,prefix='prep-'))
    for name in ['constant','1000']:(d/name).symlink_to(base/name,target_is_directory=True)
    shutil.copytree(base/'system',d/'system')
    p=d/'system/decomposeParDict'
    p.write_text(p.read_text().replace('numberOfSubdomains 12;',f'numberOfSubdomains {n};'))
    dec=run(d,'partition',['decomposePar','-time','1000'],180)
    cells=sum(map(int,re.findall(r'Number of cells = (\d+)',(d/'log.partition').read_text())))
    if cells!=json.loads((base/'ready.json').read_text())['cells']:raise ValueError('Changed cells')
    write(d/'ready.json',dict(archive=src['sha'],partition=ref.partition_sha(d),decompose_s=dec,cells=cells))
    d.rename(path)
    return path

def launch(n,mode):
    if n not in runtime.RANKS or mode not in ('default','core','none'):raise ValueError('Invalid MPI profile')
    return ['mpirun','-np',str(n)]+(['--use-hwthread-cpus'] if n>16 else [])+([] if mode=='default' else ['--bind-to',mode])+(['--map-by','core'] if mode=='core' else [])+['simpleFoam','-parallel']

def solve(src,e,n,steps=10,mode='default',series='matched'):
    key=f'{e}-{n}-{mode}'
    output=ROOT/series/src['run']/key
    d=prepare(src,n)
    meta=json.loads((d/'ready.json').read_text())
    if (output/'result.json').exists():
        prev=json.loads((output/'result.json').read_text())
        if prev['steps']!=steps or prev['partition']!=meta['partition']:raise ValueError('Mismatched continuation')
        return prev
    if active():raise RuntimeError('Another CFD solver active')
    output.mkdir(exist_ok=True,parents=True)
    tmp=Path(tempfile.mkdtemp(dir=output,prefix='trial-'))
    shutil.copytree(d/'system',tmp/'system')
    (tmp/'system/controlDict').write_text(ref.control(src,steps))
    for name in ['constant','1000']+['processor'+str(i) for i in range(n)]:
        (tmp/name).symlink_to(d/name,target_is_directory=True)
    plugin=''
    if e=='async':
        runtime.configure(tmp)
        plugin=sha(ref.old.ROOT/'lib'/runtime.LIB)
    elif e=='amgx':
        amgx_solver.configure(tmp,'amgx',n)
        plugin=sha(ref.old.ROOT/'lib'/amgx_solver.LIBS['amgx'])
    elif e!='cpu':raise ValueError(e)
    print('START',series,src['run'],key,tmp,flush=True)
    duration=run(tmp,'simpleFoam',launch(n,mode),420)
    text=(tmp/'log.simpleFoam').read_text(errors='replace')
    evidence={}
    if e=='async':evidence=runtime.evidence(text,steps)
    elif e=='amgx':
        amgx_solver.check_log(e,text,steps)
        amgx_solver.verify_device(e,text)
    else:ref.old.check_log('cpu',text,steps)
    if 'failed to bind' in text.lower():raise ValueError('Cannot bind ranks')
    residuals=re.findall(r'Solving for p, Initial residual = ([^,]+), Final residual = ([^,]+), No Iterations (\d+)',text)
    if len(residuals)!=steps or any(not 0<=float(b)<=max(1.0001e-7,.01001*float(a)) for a,b,_ in residuals):raise ValueError('Pressure tolerance')
    trace=ref.read_loads(src,tmp/'postProcessing/loads/1000',steps)
    data={**src,**meta,**evidence,'series':series,'backend':e,'mode':mode,'ranks':n,'steps':steps,'seconds':duration,
          'trace':trace,'means':{k:statistics.mean(t[k] for t in trace) for k in trace[0]},
          'iterations':statistics.mean(int(i) for _,_,i in residuals),'plugin':plugin,'log_sha':sha(tmp/'log.simpleFoam'),'log':tmp.name}
    write(output/'result.json',data)
    print('DONE',series,src['run'],key,round(duration,3),flush=True)
    return data

if __name__=='__main__':
    if os.geteuid()==0 or os.environ.get('WM_PROJECT_VERSION')!='v2412':raise ValueError('Require v2412')
    action=sys.argv[1]
    if action=='prep':
        for src in CAT:
            print('INPUT',src['run'],flush=True)
            prepare(src)
        for src in CARS:
            for n in runtime.RANKS:prepare(src,n)
    elif action=='pilot':solve(CARS[0],'async',12)
    elif action=='screen':
        for i,src in enumerate(CARS):
            variants=[(n,'default') for n in runtime.RANKS]+[(8,'core'),(12,'core'),(12,'none')]
            for n,mode in variants[::1-2*i]:
                try:solve(src,'cpu',n,4,mode,'screen')
                except Exception as exc:
                    if mode!='core':raise
                    print('UNBOUND',n,exc)
    elif action=='matched':
        selected=json.loads((ROOT/'selected.json').read_text())
        for i,src in enumerate(CAT):
            pick=selected[src['vehicle']]
            cases=list(dict.fromkeys([('cpu',12,'default'),('cpu',pick['ranks'],pick['mode']),('amgx',12,'default'),('async',12,'default')]))
            j=i%len(cases)
            for e,n,mode in cases[j:]+cases[:j]:solve(src,e,n,10,mode)
    else:raise ValueError(action)
