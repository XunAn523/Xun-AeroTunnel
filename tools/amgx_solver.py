"""Pressure-only OpenFOAM adapter for the single-device XunAmgx plugin."""
import ctypes,json,os,re,sys,math
from pathlib import Path
ROOT=Path.home()/'aero-gpu'
LIBS={'amgx':'libXunAmgx.so'}
RANKS=12

def configure(folder,engine,ranks):
    if engine!='amgx' or ranks!=RANKS:raise ValueError('Unexpected AmgX profile')
    if not (ROOT/'lib'/LIBS[engine]).is_file():raise ValueError('Missing AmgX plugin')
    os.environ.update(CUDA_VISIBLE_DEVICES='0',OMP_NUM_THREADS='1',OMPI_MCA_opal_cuda_support='false')
    if ctypes.CDLL('libcuda.so.1').cuInit(0):raise RuntimeError('CUDA unavailable')
    sol=folder/'system/fvSolution'
    ctl=folder/'system/controlDict'
    text=sol.read_text()
    p=re.search(r'(?ms)^    p\s*\{([^{}]*)\}',text)
    if not p or text.count('$p;')!=1:raise ValueError('Unsupported pressure equation')
    body,k=re.subn(r'solver\s+GAMG;\s+smoother\s+GaussSeidel;','solver XunAmgx;',p[1])
    if k!=1:raise ValueError('Expected CPU GAMG template')
    decomp=(folder/'system/decomposeParDict').read_text()
    if not re.search(r'numberOfSubdomains\s+12;',decomp):raise ValueError('Expected 12 ranks')
    sol.write_text((text[:p.start(1)]+body+text[p.end(1):]).replace('$p;',p[1].strip()))
    ctl.write_text(ctl.read_text()+'\nlibs ("libXunAmgx.so");\n')

def check_log(engine,text,steps):
    if engine!='amgx' or not re.search(r'(?m)^End\s*$',text) or re.search(r'FOAM FATAL|MPI_ABORT|AMGX ERROR',text):
        raise RuntimeError('Incomplete AmgX solve')
    lines=[s for s in text.splitlines() if 'Solving for p,' in s]
    if not steps or len(lines)!=steps:raise RuntimeError('Missing pressure steps')
    for line in lines:
        m=re.search(r'XunAmgx:\s+Solving for p, Initial residual = ([^,]+), Final residual = ([^,]+), No Iterations (\d+)',line)
        if not m:raise RuntimeError('Unexpected solver '+line[:120])
        a,b=map(float,m.groups()[:2])
        if not (math.isfinite(a) and a>=0 and 0<=b<=max(1.0001e-7,.01001*a) and int(m[3])<1000):
            raise RuntimeError('Pressure tolerance failed '+line[:150])

def verify_device(engine,text,perf=''):
    rows=re.findall(r'XUN_AMGX_CUDA pass=(\d+) phase=(setup|resetup) h2d=(\d+) d2h=(\d+)',text)
    if engine!='amgx' or text.count('XUN_AMGX_RESIDENT rows=')!=1 or not rows:
        raise RuntimeError('Missing resident AmgX CUDA evidence')
    if len(rows)<len(re.findall(r'Solving for p, .*No Iterations [1-9]',text)):
        raise RuntimeError('Incomplete AmgX device trace')
    for i,(seq,phase,up,down) in enumerate(rows):
        if int(seq)!=i+1 or phase!=('resetup' if i else 'setup') or not int(up)>int(down)>0:
            raise RuntimeError('Bad AmgX transfer evidence')

def solve_job(job,action,key):
    import speed_case,stock_run
    if os.environ.get('WM_PROJECT_VERSION')!='v2412' or os.geteuid()==0:raise ValueError('Require v2412 and unprivileged user')
    if action!='speed_run' or not re.fullmatch('flow-[a-f0-9]{14}',job) or not re.fullmatch('cayman-[a-z0-9_]{8}',key):
        raise ValueError('Invalid job')
    c=json.loads((speed_case.case.HERE/'local-data/jobs'/job/'condition.json').read_text())
    if c.get('backend')!='amgx' or c.get('mpi_ranks')!=RANKS:raise ValueError('AmgX profile mismatch')
    root=Path.home()/'aero-runs'/key
    os.chdir(root)
    g=json.loads(Path('geometry.json').read_text())
    if Path('0/U').exists() or g['stl_sha256']!=c['stl']:raise ValueError('Unused matching mesh required')
    speed_case.case.stages.extend(json.loads(Path('stages.json').read_text()))
    stock_run.check()
    stock_run.RANKS=RANKS
    speed_case.configure(g,c)
    configure(root,'amgx',RANKS)
    stock_run.solve()
    log=Path('log.simpleFoam').read_text(errors='replace')
    check_log('amgx',log,stock_run.N)
    verify_device('amgx',log)

if __name__=='__main__':solve_job(*sys.argv[1:])
