"""Calibrated Cayman S. Execute from the project root in WSL."""
import argparse, os, json, re
from pathlib import Path
from cayman_case import stages, run, parts, patches, write
from cayman_solve import inputs
N=1000
RANKS=12

def change(file, pairs):
    doc=Path(file).read_text()
    for a,b in pairs:
        if a not in doc:raise ValueError((file,a))
        doc=doc.replace(a,b)
    Path(file).write_text(doc)

def settings(spec):
    inputs(spec)
    write('system/decomposeParDict',f'numberOfSubdomains {RANKS};\nmethod scotch;')
    change('system/fvSolution',[('p 0.3;', 'p 0.20;'),('0.7;', '0.48;')])
    change('system/fvSchemes',[('linearUpwindV grad(U);','fixedBlended 0.65 linearUpwindV grad(U) upwind;')])
    seed=Path('system/streamLines').read_text()
    func=[]
    for i,y in enumerate([-.99,-.85,-.705,-.56,-.40,-.23,-.073,.081,.24,.41,.565,.71,.854,.993]):
        func.append(seed.replace('streamLines','rake%02d'%i).replace('particleTracks','paths%02d'%i)
             .replace('-0.073',str(y)).replace('nPoints     30','nPoints     15')
             .replace('nSubCycle   5','nSubCycle   3').replace('lifeTime    10000','lifeTime    4000'))
    if spec.get('floor'):
        # Dedicated low rakes begin ahead of the front bumper. Streamline heights
        # evolve with the solved U field, not a synthetic path along the floor.
        for i in range(17):
            y=-.558+i*.070
            func.append(seed.replace('streamLines','floor%02d'%i).replace('particleTracks','low%02d'%i)
                 .replace('(-3.07 -0.073 0.03)',f'(-2.639 {y:.4f} 0.012)')
                 .replace('(-3.07 -0.073 1.67)',f'(-2.639 {y:.4f} 0.164)')
                 .replace('nPoints     30','nPoints     9')
                 .replace('nSubCycle   5','nSubCycle   3').replace('lifeTime    10000','lifeTime    4000'))
        if sum('(-2.639 ' in a for a in func)!=17:raise ValueError('Check underfloor seed format')
    Path('system/streamLines').write_text('\n'.join(func))
    change('system/controlDict',[('endTime 500;',f'endTime {N};'),('writeInterval 500;',f'writeInterval {N};')])

def check():
    ext=run('extended','checkMesh','-allTopology','-allGeometry')
    print(ext[-1150:],flush=True)
    if 'Mesh OK.' not in ext:
        if 'Failed 1 mesh checks.' not in ext or '***Concave cells' not in ext:
            raise ValueError('Review extended mesh diagnostics')
    q=run('quality','checkMesh','-allTopology','-meshQuality')
    if 'Mesh OK.' not in q or 'Number of regions: 1 (OK)' not in q:raise ValueError(q[-1350:])
    b=Path('constant/polyMesh/boundary').read_text()
    for k in parts:
        if not re.search(r'\b'+k+r'\s*\{[^}]*nFaces\s+[1-9]',b):raise ValueError(k)
    Path('PILOT_ONLY.txt').write_text('Not validated against real-world measurements. Inspect log.extended, log.quality and convergence.\n')

def solve(binding='default'):
    if Path('processor0').exists():raise FileExistsError('Already decomposed')
    run('decomposePar','decomposePar')
    mpi=['mpirun','-np',str(RANKS)]+(['--use-hwthread-cpus'] if RANKS>16 else [])
    run('potentialFoam',*mpi,'potentialFoam','-parallel','-writephi','-noFunctionObjects')
    if binding not in ('default','core','none'):raise ValueError('Invalid MPI binding')
    options=[] if binding=='default' else ['--bind-to',binding]
    if binding=='core':options+=['--map-by','core']
    data=run('simpleFoam',*mpi,*options,'simpleFoam','-parallel')
    if f'Time = {N}' not in data or not re.search(r'^End\s*$',data,re.M):
        raise RuntimeError('Incomplete solver output')
    run('reconstructPar','reconstructPar','-latestTime')
    run('export','foamToVTK','-latestTime','-no-internal','-one-boundary','-patches','('+patches+')','-fields','(p U yPlus)')
    Path('Cayman.foam').touch()
    print('DONE',Path.cwd(),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('case',type=Path)
    p.add_argument('--check-only',action='store_true')
    a=p.parse_args()
    os.chdir(a.case)
    if os.environ.get('WM_PROJECT_VERSION')!='v2412' or os.geteuid()==0:raise ValueError('v2412, standard user required')
    stages.extend(json.loads(Path('stages.json').read_text()))
    spec=json.loads(Path('geometry.json').read_text())
    if spec['wheelbase_m']!=2.415:raise ValueError('Expected calibrated geometry')
    check()
    if not a.check_only:
        if Path('0/U').exists():raise FileExistsError('Existing case')
        settings(spec)
        solve()
