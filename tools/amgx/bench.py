"""Matched continuation from published fields. No production case directory is opened for writing."""
from pathlib import Path
import argparse,sys,os,json,re,hashlib,zipfile,shutil,statistics,tempfile,subprocess
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from gpu_benchmark import run,active,values,sha
import gpu_solver as old
HERE=Path(__file__).resolve().parents[2]
LAB=Path.home()/'aero-gpu/p4'
RANKS=12
FILES=['system/fvSchemes','system/fvSolution','system/decomposeParDict','constant/transportProperties','constant/turbulenceProperties']
FILES+=['constant/polyMesh/'+s for s in ('owner','neighbour','boundary','points','faces')]
FILES+=['1000/'+s for s in ('p','phi','U','nut','omega','k')]
def hardware():
    out=subprocess.check_output(['nvidia-smi','-i','0','--query-gpu=name,driver_version',
                                 '--format=csv,noheader,nounits'],text=True,timeout=5)
    name,driver=[v.strip() for v in out.strip().split(',')]
    gpu=dict(name=name,driver=driver)
    LAB.mkdir(exist_ok=True,parents=True)
    f=LAB/'hardware.json'
    if not f.exists():
        with f.open('x') as fp:json.dump(gpu,fp)
    if json.loads(f.read_text())!=gpu:raise ValueError('GPU or driver changed, start a new benchmark directory')
    return gpu

def control(r,steps):
    return """FoamFile
{
 version 2.0;
 format ascii;
 class dictionary;
 object controlDict;
}
application simpleFoam;
startFrom startTime;
startTime 1000;
stopAt endTime;
endTime %d;
deltaT 1;
writeControl timeStep;
writeInterval 100000;
writeFormat binary;
writePrecision 10;
runTimeModifiable false;
functions
{
 loads
 {
  type forces;
  libs (forces);
  patches (body fl fr rl rr);
  rho rhoInf;
  rhoInf %.12g;
  CofR (0 0 0);
  writeControl timeStep;
  writeInterval 1;
  writePrecision 14;
  log false;
 }
}
"""%(1000+steps,r['rho'])

def partition_sha(tmp):
    names=[p for p in sorted(tmp.glob('processor*/*/*')) if p.is_file()]+sorted(tmp.glob('processor*/constant/polyMesh/*'))
    fingerprint=hashlib.sha256()
    for p in names:
        if p.is_file():fingerprint.update((p.relative_to(tmp).as_posix()+':'+sha(p)).encode())
    return fingerprint.hexdigest()

def prepare(r):
    archive=(HERE/r['archive']).resolve()
    if not archive.is_relative_to(HERE) or archive.name!='case.zip':raise ValueError(str(archive))
    base=LAB/'fields'/r['sha']
    if (base/'ready.json').exists():
        meta=json.loads((base/'ready.json').read_text())
        if meta['archive']!=r['sha'] or not all((base/('processor'+str(i))).is_dir() for i in range(RANKS)):
            raise ValueError('Invalid partition cache')
        return base
    if sha(archive)!=r['sha']:raise ValueError('Invalid archive '+r['run'])
    base.parent.mkdir(parents=True,exist_ok=True)
    tmp=Path(tempfile.mkdtemp(dir=base.parent,prefix='prepare-'))
    with zipfile.ZipFile(archive) as z:
        prefix=next(k for k in z.namelist() if k.endswith('/system/fvSolution'))[:-len('system/fvSolution')]
        for f in FILES:
            if z.getinfo(prefix+f).file_size>512*1024**2:raise ValueError(f)
            b=z.read(prefix+f)
            if any(k in b for k in (b'#include',b'#codeStream',b'#calc',b'codedFixedValue',b'codedMixed',b'codeInclude')):raise ValueError(f)
            p=tmp/f;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b)
    (tmp/'system/controlDict').write_text(control(r,10))
    (tmp/'system/decomposeParDict').write_text('FoamFile\n{ version 2.0; format ascii; class dictionary; object decomposeParDict; }\nnumberOfSubdomains 12;\nmethod scotch;\n')
    dec=run(tmp,'partition',['decomposePar','-time','1000'],180)
    fingerprint=partition_sha(tmp)
    cells=sum(int(x) for x in re.findall(r'Number of cells = (\d+)',(tmp/'log.partition').read_text()))
    meta=dict(archive=r['sha'],partition=fingerprint,decompose_s=dec,cells=cells)
    (tmp/'ready.json').write_text(json.dumps(meta))
    tmp.rename(base)
    return base

def read_loads(r,loads,steps):
    rows=[]
    for f,m in zip(values(loads/'force.dat',steps),values(loads/'moment.dat',steps)):
        rows.append(dict(drag_N=f[1],front_N=-.5*f[3]-m[2]/r['wheelbase'],rear_N=-.5*f[3]+m[2]/r['wheelbase'],
                         Cd=f[1]/(.5*r['rho']*(r['kmh']/3.6)**2*r['area'])))
    return rows

def solve(r,base,engine,steps,series):
    module=old
    if engine=='amgx':
        import amgx_solver as module
    folder=LAB/'runs'/series/r['run']/engine
    output=folder/'result.json'
    if output.exists():
        prev=json.loads(output.read_text())
        if (prev['steps']!=steps or prev['sha']!=r['sha']
                or prev['partition']!=json.loads((base/'ready.json').read_text())['partition']):
            raise ValueError('Series mismatch')
        return prev
    folder.mkdir(parents=True,exist_ok=True)
    tmp=Path(tempfile.mkdtemp(dir=folder,prefix='run-'))
    print('START',r['run'],engine,tmp,flush=True)
    shutil.copytree(base/'system',tmp/'system')
    (tmp/'system/controlDict').write_text(control(r,steps))
    for d in ['constant','1000']+['processor'+str(i) for i in range(RANKS)]:
        (tmp/d).symlink_to(base/d,target_is_directory=True)
    if engine!='cpu':module.configure(tmp,engine,RANKS)
    solver=Path(module.__file__)
    profile=dict(adapter=sha(solver),env=sha(old.ROOT/'env'))
    if engine!='cpu':profile['plugin']=sha(old.ROOT/'lib'/module.LIBS[engine])
    elapsed=run(tmp,'simpleFoam',['mpirun','-np',str(RANKS),'simpleFoam','-parallel'],420)
    log=(tmp/'log.simpleFoam').read_text(errors='replace')
    module.check_log(engine,log,steps)
    module.verify_device(engine,log,(tmp/'petsc-profile.txt').read_text() if engine=='petsc' else '')
    loads=tmp/'postProcessing/loads/1000'
    rows=read_loads(r,loads,steps)
    iters=[int(x) for x in re.findall(r'Solving for p, .*No Iterations (\d+)',log)]
    if len(iters)!=steps:raise ValueError('bad iteration record')
    data={**r,**json.loads((base/'ready.json').read_text()),'series':series,'steps':steps,'backend':engine,
          'seconds':elapsed,'iterations':statistics.mean(iters),'ranks':RANKS,'profile':profile,
          'means':{k:statistics.mean(x[k] for x in rows) for k in rows[0]},'trace':rows,'log':tmp.name,
          'log_sha':sha(tmp/'log.simpleFoam')}
    (tmp/'result.json').write_text(json.dumps(data,allow_nan=False,indent=2))
    (tmp/'result.json').replace(output)
    print('DONE',r['run'],engine,round(elapsed,3),data['iterations'],flush=True)
    return data

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('engines',nargs='+',choices=['cpu','ogl','petsc','amgx','prepare'])
    p.add_argument('--series',default='matched10')
    p.add_argument('--steps',type=int,default=10)
    p.add_argument('--only',nargs='*')
    args=p.parse_args()
    if not re.fullmatch('[a-zA-Z0-9_-]+',args.series) or not 1<=args.steps<=1000 or os.geteuid()==0 or os.environ.get('WM_PROJECT_VERSION')!='v2412':raise ValueError('Invalid lab environment')
    hardware()
    for i,r in enumerate(json.loads((HERE/'work/p4/catalog.json').read_text())):
        if args.only and r['run'] not in args.only:continue
        if not re.fullmatch('[a-z0-9_-]+',r['run']) or not re.fullmatch('[0-9a-f]{64}',r['sha']):raise ValueError('Invalid catalog')
        if active():raise RuntimeError('Other solver is active')
        print('OPEN',r['run'],flush=True)
        base=prepare(r)
        n=i%len(args.engines)
        for engine in args.engines[n:]+args.engines[:n]:
            if engine=='prepare':continue
            if active():raise RuntimeError('Other solver is active')
            solve(r,base,engine,args.steps,args.series)
