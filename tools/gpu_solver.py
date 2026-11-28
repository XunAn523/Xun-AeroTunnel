"""WSL solver adapters. Only the p equation is offloaded. No implicit fallback."""
from pathlib import Path
import ctypes, json, os, re, sys
ROOT = Path.home()/'aero-gpu'
LIBS = {'petsc':'libpetscFoam.so', 'ogl':'libOGL.so'}
RANKS = {'cpu':12, 'petsc':12, 'ogl':12}

def cuda_check(engine):
    if engine not in LIBS: raise ValueError('Unknown GPU backend')
    if not (ROOT/'lib'/LIBS[engine]).is_file(): raise RuntimeError('Missing '+LIBS[engine])
    drv=ctypes.CDLL('libcuda.so.1')
    n=ctypes.c_int()
    if drv.cuInit(0) or drv.cuDeviceGetCount(ctypes.byref(n)) or n.value<1:
        raise RuntimeError('CUDA device unavailable')
    os.environ['CUDA_VISIBLE_DEVICES']='0'
    os.environ['OMP_NUM_THREADS']='1'
    os.environ['PETSC_OPTIONS']='-use_gpu_aware_mpi 0 -log_view :petsc-profile.txt'
    os.environ['OMPI_MCA_opal_cuda_support']='false'

def configure(folder,engine,ranks):
    """Change only a new, isolated case. Phi is still initialized with the original GAMG settings."""
    if engine=='cpu':return
    cuda_check(engine)
    sol=folder/'system/fvSolution'
    ctl=folder/'system/controlDict'
    s=sol.read_text()
    p=re.search(r'(?ms)^    p\s*\{([^{}]*)\}',s)
    if not p or not re.search(r'solver\s+GAMG;',p[1]):raise ValueError('Unexpected pressure dictionary')
    if engine=='petsc':
        method='''solver petsc;
        petsc
        {
            options
            {
                ksp_type "cg";
                ksp_converged_reason "ascii:stdout";
                ksp_error_if_not_converged "true";
                mat_type "aijcusparse";
                pc_type "jacobi";
            }
            caching { matrix always; preconditioner auto; }
        }'''
    elif engine=='ogl':
        method=f'''solver GKOCG;
        executor cuda;
        forceHostBuffer true;
        ranksPerGPU {ranks};
        updateInitGuess true;
        matrixFormat Csr;
        preconditioner BJ;
        preconditionerMaxBlockSize 1;
        verbose 1;'''
    else:raise ValueError('Unknown GPU backend')
    body,n=re.subn(r'solver\s+GAMG;\s+smoother\s+GaussSeidel;',method,p[1])
    if n!=1 or s.count('$p;')!=1:raise ValueError('Unsupported solver setup')
    s=(s[:p.start(1)]+body+s[p.end(1):]).replace('$p;',p[1].strip())
    sol.write_text(s)
    ctl.write_text(ctl.read_text()+'\nlibs ("'+LIBS[engine]+'");\n')
    decomp=folder/'system/decomposeParDict'
    decomp.write_text(re.sub(r'numberOfSubdomains\s+\d+;',f'numberOfSubdomains {ranks};',decomp.read_text()))

def check_log(engine,text,steps):
    pattern={'petsc':'PETSc','ogl':'GKO','cpu':'GAMG'}[engine]
    rows=re.findall(r'(?m)^.*Solving for p, Initial residual = .*$', text)
    if len(rows)!=steps or not all(pattern.lower() in r.lower() for r in rows):
        raise RuntimeError('Pressure solver not verified: '+str(rows[:1]))
    if re.search(r'(nan|inf)\b|FOAM FATAL|PETSC ERROR|MPI_ABORT', '\n'.join(rows),re.I) or re.search(r'FOAM FATAL|PETSC ERROR|MPI_ABORT',text):
        raise RuntimeError('Pressure solver error')
    if engine!='cpu':
        if 'DIVERGED_' in text:raise RuntimeError('Pressure solve diverged')
        for row in rows:
            v=re.search(r'Initial residual = ([^,]+), Final residual = ([^,]+)',row)
            if not v or not (0 <= float(v[2]) <= max(1.0001e-7,0.01001*float(v[1]))):
                raise RuntimeError('Pressure tolerance failed: '+row[:220])
    if not re.search(r'(?m)^End\s*$',text): raise RuntimeError('Incomplete solver log')
    if any(re.search(r'No Iterations (?:1000|[1-9]\d{3,})\b',row) for row in rows):
        raise RuntimeError('Pressure iteration cap reached')

def verify_device(engine,text,perf=''):
    if engine=='petsc':
        # PETSc log_view, final column GPU %F. Require actual non-zero MatMult and KSPSolve work.
        for op in ('MatMult','KSPSolve'):
            if not any(row.split()[0]==op and row.split()[-1].isdigit() and int(row.split()[-1])>0
                       for row in perf.splitlines() if row.strip()):
                raise RuntimeError('No PETSc GPU evidence for '+op)
    elif engine=='ogl' and not re.search('cuda.*Solving for p,',text,re.I):
        raise RuntimeError('Missing OGL CUDA executor')

def solve_job(job,action,key):
    import speed_case, stock_run
    if os.environ.get('WM_PROJECT_VERSION')!='v2412' or os.geteuid()==0:raise ValueError('v2412 required')
    if action!='speed_run' or not re.fullmatch(r'flow-[a-f0-9]{14}',job) or not re.fullmatch(r'cayman-[a-z0-9_]{8}',key):
        raise ValueError('Invalid GPU job')
    c=json.loads((speed_case.case.HERE/'local-data/jobs'/job/'condition.json').read_text())
    engine=c['backend']
    if engine not in LIBS or RANKS[engine]!=c['mpi_ranks']: raise ValueError('Invalid solver profile')
    root=Path.home()/'aero-runs'/key
    os.chdir(root)
    g=json.loads(Path('geometry.json').read_text())
    if Path('0/U').exists() or g['stl_sha256']!=c['stl']:raise ValueError('Unused matching mesh required')
    speed_case.case.stages.extend(json.loads(Path('stages.json').read_text()))
    stock_run.check()
    stock_run.RANKS=RANKS[engine]
    speed_case.configure(g,c)
    configure(root,engine,stock_run.RANKS)
    print('GPU pressure solver:',engine,stock_run.RANKS,'MPI ranks',flush=True)
    stock_run.solve()
    log=Path('log.simpleFoam').read_text(errors='replace')
    check_log(engine,log,stock_run.N)
    verify_device(engine,log,Path('petsc-profile.txt').read_text() if engine=='petsc' else '')

if __name__=='__main__':solve_job(*sys.argv[1:])
