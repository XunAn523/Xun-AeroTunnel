"""WSL lab for a matched continuation of existing cases. Never writes to the source case."""
import argparse, csv, json, math, os, re, statistics, subprocess, time, signal, shutil, hashlib, tempfile
from pathlib import Path
from gpu_solver import ROOT, configure, check_log, RANKS

def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def active():
    return any(subprocess.run(['pgrep','-x',name],stdout=subprocess.DEVNULL).returncode==0
               for name in ('simpleFoam','snappyHexMesh','potentialFoam','decomposePar','reconstructPar'))

def run(case,label,cmd,timeout):
    t=time.monotonic()
    with (case/('log.'+label)).open('xb') as log:
        p=subprocess.Popen(cmd,cwd=case,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
        try:
            code=p.wait(timeout)
        except BaseException:
            os.killpg(p.pid,signal.SIGTERM)
            try:p.wait(15)
            except subprocess.TimeoutExpired:
                os.killpg(p.pid,signal.SIGKILL)
                p.wait()
            raise
    if code:raise ValueError(f'{label} exited {code}, see {log.name}')
    return time.monotonic()-t

def values(p,steps):
    rows=[[float(n) for n in line.split()] for line in p.read_text().splitlines() if line.strip() and not line.startswith('#')]
    if [r[0] for r in rows]!=list(range(1001,1001+steps)) or not all(math.isfinite(x) for r in rows for x in r):
        raise ValueError('Incomplete or non-finite force data')
    return rows

def bench(src,backend,steps,ranks,timeout):
    if os.getuid()==0 or os.environ.get('WM_PROJECT_VERSION')!='v2412':raise RuntimeError('Source v2412 as aero')
    if not re.fullmatch(r'cayman-[a-z0-9_]{8}',src) or not 1<=steps<=1000 or not 2<=ranks<=16:raise ValueError('Bad case')
    if active():raise RuntimeError('Existing CFD process detected, wait for an idle worker')
    path=Path.home()/'aero-runs'/src
    cond=json.loads((path/'condition.json').read_text())
    geom=json.loads((path/'geometry.json').read_text())
    if cond['parts'] or cond['yaw_deg']!=0 or not re.search(r'(?m)^End\s*$',(path/'log.simpleFoam').read_text()):raise ValueError('Need completed stock case')
    lab=ROOT/'bench';lab.mkdir(exist_ok=True)
    dest=Path(tempfile.mkdtemp(dir=lab,prefix=src+'-'+backend+'-'))
    print('CASE',dest,flush=True)
    for sub in ['system','constant','1000']:
        shutil.copytree(path/sub,dest/sub)
    files=['constant/polyMesh/'+k for k in ['points','faces','owner','neighbour','boundary']]+['1000/'+k for k in ['U','p','phi','k','omega','nut']]+['system/'+k for k in ['fvSchemes','fvSolution','controlDict']]+['constant/turbulenceProperties','constant/transportProperties']
    fingerprints={k:sha(dest/k) for k in files}
    stamp=hashlib.sha256(json.dumps(fingerprints,sort_keys=True).encode()).hexdigest()
    ctl=dest/'system/controlDict'
    text=ctl.read_text()
    for a,b in [('startTime 0;','startTime 1000;'),('endTime 1000;',f'endTime {1000+steps};'),('writeInterval 1000;',f'writeInterval {steps};')]:
        if text.count(a)!=1:raise ValueError(a)
        text=text.replace(a,b)
    ctl.write_text(text)
    configure(dest,backend,ranks)
    if backend=='cpu' and f'numberOfSubdomains {ranks};' not in (dest/'system/decomposeParDict').read_text():raise ValueError('CPU ranks mismatch')
    data=dict(vehicle=cond['vehicle_name'],kmh=cond['kmh10']/10,backend=backend,mpi=ranks,
              cells=int(re.search(r'cells:\s*(\d+)',(path/'log.checkMesh').read_text())[1]),
              source=src,state_sha=stamp,steps=steps,case=dest.name,solver_sha=sha(Path(__file__).with_name('gpu_solver.py')))
    (dest/'setup.json').write_text(json.dumps({**data,'input':fingerprints},indent=2))
    data['decompose_s']=run(dest,'decomposePar',['decomposePar','-time','1000'],100)
    data['solve_s']=run(dest,'simpleFoam',['mpirun','-np',str(ranks),'simpleFoam','-parallel'],timeout)
    log=(dest/'log.simpleFoam').read_text(errors='replace')
    check_log(backend,log,steps)
    if len(re.findall(r'(?m)^Time = \d+',log))!=steps:raise ValueError('Incorrect step count')
    loads=dest/'postProcessing/loads/1000'
    forces=values(loads/'force.dat',steps)
    moments=values(loads/'moment.dat',steps)
    l=geom['wheelbase_m']
    qA=0.6*(data['kmh']/3.6)**2*geom['area_m2']
    series=[]
    for f,m in zip(forces,moments):
        series.append(dict(step=int(f[0]),drag_N=f[1],front_N=-f[3]/2-m[2]/l,rear_N=-f[3]/2+m[2]/l,Cd=f[1]/qA))
    with (dest/'trace.csv').open('w',newline='') as fp:
        w=csv.DictWriter(fp,fieldnames=series[0])
        w.writeheader();w.writerows(series)
    data.update(s_per_step=data['solve_s']/steps)
    for k in ('drag_N','front_N','rear_N','Cd'):
        data[k]=statistics.mean(r[k] for r in series)
        data['sd_'+k]=statistics.pstdev(r[k] for r in series)
    data['p_iterations']=statistics.mean(int(x) for x in re.findall(r'Solving for p, .*No Iterations (\d+)',log))
    (dest/'result.json').write_text(json.dumps(data,indent=2,allow_nan=False))
    print(json.dumps(data),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('case')
    p.add_argument('backend',choices=list(RANKS))
    p.add_argument('--steps',type=int,default=100)
    p.add_argument('--ranks',type=int)
    p.add_argument('--timeout',type=int,default=1500)
    a=p.parse_args()
    bench(a.case,a.backend,a.steps,a.ranks or RANKS[a.backend],a.timeout)
