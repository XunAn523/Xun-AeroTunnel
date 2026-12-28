"""Time-resolved URANS replay from an existing signed case. Windows CLI, never scheduled."""
import argparse,sys,math,re,zipfile,subprocess,tempfile,json,gzip,struct,hashlib,time,shutil
from pathlib import Path
import numpy as np
HOME=Path(__file__).resolve().parent
sys.path.insert(0,str(HOME.parents[1]))
from app import gpu_archive as arc,transient as tr,regions as rg,results
from app.store import WSROOT,ROOT,sha,sql
LOG=ROOT/'work'/'temporal'
def header(obj):
    return 'FoamFile\n{ version 2.0; format ascii; class dictionary; object '+obj+'; }\n'

def unpack(r,base,d,dt,steps,every,ranks):
    source=results.path(r['run_id'])/'case.zip'
    keep=['system/fvSchemes','constant/turbulenceProperties','constant/transportProperties']
    keep+=['constant/polyMesh/'+n for n in ('faces','points','owner','neighbour','boundary')]
    keep+=['1000/'+n for n in ('U','p','k','omega','nut','phi')]
    with zipfile.ZipFile(source) as z:
        prefix=next(n.split('system/fvSchemes')[0] for n in z.namelist() if n.endswith('/system/fvSchemes'))
        if json.loads(z.read(prefix+'geometry.json'))['source_sha256']!=r['source_sha256']:raise ValueError('geometry mismatch')
        for name in keep:
            if z.getinfo(prefix+name).file_size>512*1024**2:raise ValueError('field too large')
            data=z.read(prefix+name)
            if any(t in data for t in (b'#codeStream',b'#include',b'#calc',b'coded',b'codeInclude',b'#eval')):raise ValueError(name)
            f=d/name;f.parent.mkdir(exist_ok=True,parents=True);f.write_bytes(data)
    system=d/'system'
    f=system/'fvSchemes'
    text=f.read_text()
    if text.count('steadyState;')!=1:raise ValueError('unexpected time scheme')
    f.write_text(text.replace('steadyState;','Euler;').replace('bounded Gauss','Gauss'))
    (system/'controlDict').write_text(header('controlDict')+f"""
application pimpleFoam;
startFrom startTime;
startTime 1000;
endTime {1000+dt*steps:.10f};
stopAt endTime;
deltaT {dt:.10f};
writeControl timeStep;
writeInterval {every};
writeFormat binary;
timePrecision 14;
runTimeModifiable false;
adjustTimeStep no;
""")
    (system/'fvSolution').write_text(header('fvSolution')+"""
solvers
{
 p { solver GAMG; smoother GaussSeidel; tolerance 1e-6; relTol 0.03; }
 pFinal { $p; relTol 0; }
 "(U|k|omega).*" { solver smoothSolver; smoother symGaussSeidel; tolerance 1e-6; relTol 0.01; }
}
PIMPLE
{
 nOuterCorrectors 1;
 nCorrectors 2;
 nNonOrthogonalCorrectors 0;
 pRefCell 0;
 pRefValue 0;
}
""")
    (system/'decomposeParDict').write_text(header('decomposeParDict')+f'numberOfSubdomains {ranks};\nmethod scotch;\n')
    (d/'grid.in').write_text(' '.join(map(str,(*base['dims'],*base['bounds'][0],*base['bounds'][1]))))

def solve(d,ranks,tag):
    cmd='''source /usr/lib/openfoam/openfoam2412/etc/bashrc || exit 1
set -e
cd /home/aero/aero-runs/"$1"
nice -n 12 decomposePar -time 1000 > log.partition 2>&1
nice -n 12 mpirun --bind-to none -np "$2" pimpleFoam -noFunctionObjects -parallel > log.solve 2>&1
'''
    code=subprocess.run(['wsl.exe','-d','AeroUbuntu','-u','aero','--exec','/bin/bash','-c',cmd,'xa',d.name,str(ranks)],capture_output=True,creationflags=0x8000000)
    for n in ('partition','solve'):
        p=d/('log.'+n)
        if p.exists():shutil.copyfile(p,LOG/(tag+'.'+n))
    if code.returncode:raise ValueError(p.read_text(errors='ignore')[-1300:] if p.exists() else (d/'log.partition').read_text()[-1100:])

def mapping(d):
    tool=WSROOT/('xa-grid-'+sha(HOME/'map.C')[:12])
    if not (tool/'indexGrid').is_file():
        (tool/'Make').mkdir(parents=True,exist_ok=True)
        (tool/'Make/files').write_text('map.C\n\nEXE = $(PWD)/indexGrid\n')
        shutil.copyfile(rg.SOURCE/'Make/options',tool/'Make/options')
        shutil.copyfile(HOME/'map.C',tool/'map.C')
        rg.wsl('cd "$1" && nice -n 12 wmake',tool.name)
    rg.wsl('cd "$1" && nice -n 12 "../$2/indexGrid"',d.name,tool.name)
    return np.fromfile(d/'cells.i32','<i4')

def field(p,addr=False):
    data=p.read_bytes()
    pattern=rb'\n([0-9]+)\n\(' if addr else rb'internalField\s+nonuniform List<vector>\s+([0-9]+)\s*\('
    m=re.search(pattern,data[:2048])
    if not m or b'binary' not in data[:1024]:raise ValueError(str(p)+' unsupported '+repr(data[:900]))
    n=int(m[1]);dtype='<i4' if addr else '<f8'
    return np.frombuffer(data,dtype,count=n if addr else n*3,offset=m.end()).reshape((n,) if addr else (n,3))

def pack(d,r,base,raw,dt,steps,every,ranks):
    log=(d/'log.solve').read_text(errors='ignore')
    courant=[float(x) for x in re.findall(r'Courant Number mean: \S+ max: (\S+)',log)]
    if len(courant)<steps or '\nEnd\n' not in log:raise ValueError('incomplete solve')
    if not all(math.isfinite(x) for x in courant) or max(courant)>8:
        raise ValueError('局部 Courant 数超出短回放保护阈值，请缩短时间步')
    cells=mapping(d)
    ref=np.frombuffer(raw,'<f4').reshape(-1,6)
    solid=cells<0
    if not np.array_equal(solid,ref[:,3]<.5):raise ValueError('mask mismatch')
    parts=[d/f'processor{i}' for i in range(ranks)]
    indices=[field(p/'constant/polyMesh/cellProcAddressing',True) for p in parts]
    total=sum(map(len,indices))
    if not np.array_equal(np.sort(np.concatenate(indices)),np.arange(total)):raise ValueError('bad MPI map')
    folders=sorted([f.name for f in parts[0].iterdir() if f.name[0].isdigit()],key=float)
    ts=[round(float(f)-1000,10) for f in folders]
    if len(ts)!=steps//every+1 or not np.allclose(ts,np.arange(len(ts))*dt*every,atol=1e-9):raise ValueError(ts)
    chunks=[];v=np.empty((total,3))
    for i,name in enumerate(folders):
        for p,idx in zip(parts,indices):v[idx]=field(p/name/'U')
        out=v[cells].astype('<f4');out[solid]=0
        if not i and not np.allclose(out,ref[:,:3],atol=1e-5):raise ValueError('velocity mismatch')
        if not np.isfinite(v).all() or np.abs(v).max()>r['speed_mps']*6:raise ValueError('divergent')
        if i:chunks.append((out-ref[:,:3]).astype('<f2').tobytes())
    data=b''.join(chunks)
    meta=dict(format=tr.FORMAT,run=r['run_id'],base=base['field_sha'],manifest=r['manifest'],dims=base['dims'],bounds=base['bounds'],
              times=ts,solver='OpenFOAM v2412 pimpleFoam',dt=dt,cells=total,maxCo=max(courant),sha256=hashlib.sha256(data).hexdigest())
    header=json.dumps(meta,separators=(',',':')).encode()
    target=tr.path(r,base);target.parent.mkdir(exist_ok=True,parents=True)
    tmp=target.with_suffix('.tmp')
    with gzip.open(tmp,'wb',compresslevel=2) as out:out.write(struct.pack('<I',len(header))+header+data)
    try:
        tr.decode(r,base,tmp.read_bytes())
        tmp.replace(target)
    finally:
        tmp.unlink(missing_ok=True)
    return meta

def main():
    cli=argparse.ArgumentParser()
    cli.add_argument('runs',nargs='+')
    cli.add_argument('--dt',type=float,help='Physical step in seconds. Supply --steps and --every together.')
    cli.add_argument('--steps',type=int)
    cli.add_argument('--every',type=int)
    cli.add_argument('--ranks',type=int,default=16)
    args=cli.parse_args()
    manual=any(v is not None for v in (args.dt,args.steps,args.every))
    if manual and not (args.dt and args.steps and args.every and 0<args.dt<=.002 and
                       1<=args.every<=args.steps<=4000 and args.steps%args.every==0 and args.steps//args.every<=48):
        cli.error('请同时指定有效的 --dt --steps --every')
    if not 2<=args.ranks<=24:cli.error('--ranks 需要在 2 到 24 之间')
    LOG.mkdir(parents=True,exist_ok=True)
    for tag in args.runs:
        r=arc.published(tag);base,raw=arc.read(r,True,existing=True)
        if manual:
            dt,steps,every=args.dt,args.steps,args.every
        else:
            # Keep the saved intervals comparable and limit displacement per step.
            every=max(3,math.ceil(r['speed_mps']/10))
            dt,steps=.0015/every,12*every
        if tr.path(r,base).exists():
            tr.read(r,base);print('Cached',tag,flush=True);continue
        with sql() as c:
            if c.execute("select count(*) from job where state in ('queued','running')").fetchone()[0]:raise RuntimeError('active worker')
        rg.wsl('! pgrep -x "simpleFoam|pimpleFoam|snappyHexMesh|decomposePar|reconstructPar"')
        start=time.monotonic()
        with tempfile.TemporaryDirectory(dir=WSROOT,prefix='replay-') as name:
            d=Path(name)
            print('Preparing',tag,d.name,flush=True)
            unpack(r,base,d,dt,steps,every,args.ranks)
            solve(d,args.ranks,tag)
            m=pack(d,r,base,raw,dt,steps,every,args.ranks)
            print('OK',tag,m['maxCo'],m['times'][-1],round(time.monotonic()-start,2),flush=True)
if __name__=='__main__':main()
