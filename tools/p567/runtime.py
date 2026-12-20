"""WSL v2412 tuned pressure profiles. Independent of the original P4 plugin."""
import os,sys,re,json,math,hashlib
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import amgx_solver
LIB='libXunPipeline.so'
RANKS=(4,8,12,16,20,24,32)

def configure(folder):
    amgx_solver.configure(folder,'amgx',12)
    if not (amgx_solver.ROOT/'lib'/LIB).is_file():raise RuntimeError('Async library missing')
    path=folder/'system/controlDict'
    s=path.read_text()
    if s.count('libXunAmgx.so')!=1:raise ValueError('Pressure library conflict')
    path.write_text(s.replace('libXunAmgx.so',LIB))

def evidence(log,steps):
    amgx_solver.check_log('amgx',log,steps)
    amgx_solver.verify_device('amgx',log)
    rows=re.findall(r'XUN_PIPELINE pass=(\d+) map_bytes=(\d+) upload_ms=(\S+) expand_ms=(\S+) rhs_window_s=(\S+)',log)
    times=re.findall(r'XUN_PIPELINE_RETURN pass=(\d+) elapsed_s=(\S+)',log)
    topo=re.findall(r'RESIDENT rows=(\d+) nnz=(\d+) compact=(\d+) duplicates=(\d+)',log)
    if len(topo)!=1 or not rows or len(rows)!=len(times) or len(rows)!=log.count('XUN_AMGX_CUDA '):
        raise RuntimeError('Incomplete asynchronous pressure trace')
    n,nnz,count,duplicates=map(int,topo[0])
    m=int(rows[0][1])
    for i,((k,mem,*values),(index,t)) in enumerate(zip(rows,times),1):
        if int(k)!=i or int(index)!=i or int(mem)!=m or not 4*nnz<=m<=(nnz+3*duplicates+1)*4:
            raise RuntimeError('Bad resident slot map')
        if not all(math.isfinite(float(s)) and float(s)>=0 for s in [*values,t]) or not float(t)>0:
            raise RuntimeError('Invalid stage timers')
    return dict(passes=len(rows),map_bytes=m,old_map_bytes=4*(2*nnz+duplicates+1),
        upload_ms=sum(float(r[2]) for r in rows)/len(rows),expand_ms=sum(float(r[3]) for r in rows)/len(rows),
        rhs_ms=1000*sum(float(r[4]) for r in rows)/len(rows),pressure_comm_s=sum(float(t) for _,t in times))

def solve_job(job,action,key):
    import speed_case,stock_run,gpu_solver
    if os.environ.get('WM_PROJECT_VERSION')!='v2412' or os.geteuid()==0:raise ValueError('v2412 standard user required')
    if action!='speed_run' or not re.fullmatch('flow-[a-f0-9]{14}',job) or not re.fullmatch('cayman-[a-z0-9_]{8}',key):raise ValueError('Bad job')
    c=json.loads((speed_case.case.HERE/'local-data/jobs'/job/'condition.json').read_text())
    n=c['mpi_ranks'];perf=c['perf'];e=c['backend']
    if n not in RANKS or n!=perf['ranks'] or e not in ('cpu','amgx') or (e=='amgx' and n!=12):raise ValueError('Bad tuned profile')
    if perf['async'] and e!='amgx':raise ValueError('Expected AmgX')
    if perf['async'] and gpu_hash()!=perf['plugin']:raise ValueError('Async library changed after planning')
    folder=Path.home()/'aero-runs'/key
    os.chdir(folder)
    g=json.loads(Path('geometry.json').read_text())
    if Path('0/U').exists() or g['stl_sha256']!=c['stl']:raise ValueError('Fresh matching mesh required')
    speed_case.case.stages.extend(json.loads(Path('stages.json').read_text()))
    stock_run.check()
    stock_run.RANKS=n
    speed_case.configure(g,c)
    if perf['async']:configure(folder)
    elif e=='amgx':amgx_solver.configure(folder,e,n)
    print('PROFILE',e,n,perf['bind'],'asynchronous',perf['async'],flush=True)
    stock_run.solve(binding=perf['bind'])
    log=Path('log.simpleFoam').read_text(errors='replace')
    if 'failed to bind' in log.lower():raise ValueError('MPI binding failed')
    if perf['async']:evidence(log,stock_run.N)
    elif e=='amgx':
        amgx_solver.check_log(e,log,stock_run.N)
        amgx_solver.verify_device(e,log)
    else:gpu_solver.check_log(e,log,stock_run.N)

def gpu_hash():
    with (amgx_solver.ROOT/'lib'/LIB).open('rb') as fp:return hashlib.file_digest(fp,'sha256').hexdigest()

if __name__=='__main__':solve_job(*sys.argv[1:])
