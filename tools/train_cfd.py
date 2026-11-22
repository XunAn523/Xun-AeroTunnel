"""Isolated v2412 CFD training campaign. Operates only in ~/aero-p6, never modifies the production case."""
import re,os,sys,json,shutil,hashlib,math
from pathlib import Path
from cayman_case import write,parts,run,stages,HERE
import speed_case,stock_run
ROOT=Path.home()/'aero-p6'
PROFILE=HERE/'tools/train_profile'
def read(p):return json.loads(Path(p).read_text())
def change(path,options):stock_run.change(path,list(options.items()))
def validate(tag):
    if not re.fullmatch('q6-[0-9a-f]{14}',tag):raise ValueError(tag)
    return ROOT/tag

def setup(c,cache):
    source=HERE/c['geometry']
    g=read(source/'geometry.json')
    if g['stl_sha256']!=c['stl'] or g.get('variant',{}).get('parameters',{})!=c['parts']:raise ValueError('geometry changed')
    if not 0<g['wheelbase_m']<7 or not 0<g['area_m2']<12:raise ValueError('outside tunnel envelope')
    Path('0').mkdir()
    Path('constant/triSurface').mkdir(parents=True)
    Path('system').mkdir()
    shutil.copyfile(source/'geometry.json','geometry.json')
    for k in parts:
        f=Path('constant/triSurface')/(k+'.stl')
        shutil.copyfile(source/f.name,f)
        if hashlib.sha256(f.read_bytes()).hexdigest()!=c['stl'][k]:raise ValueError(k)
        if not cache:
            info=run('surface.'+k,'surfaceCheck','-checkSelfIntersection','-outputThreshold','0',str(f))
            if any(s not in info for s in ('Surface is closed.','Surface has no illegal triangles.','Surface is not self-intersecting')):
                raise ValueError('invalid solid '+k)
    for key in ['system/fvSolution','system/fvSchemes','constant/transportProperties','constant/turbulenceProperties']:
        shutil.copyfile(Path(os.environ['FOAM_TUTORIALS'])/'incompressible/simpleFoam/motorBike'/key,key)
    write('system/controlDict','application simpleFoam; startFrom startTime; startTime 0; stopAt endTime; endTime 1000; deltaT 1; writeControl timeStep; writeInterval 1000; writeFormat binary; writePrecision 10;')
    for k in ['blockMeshDict','meshQualityDict','snappyHexMeshDict']:shutil.copyfile(PROFILE/k,'system/'+k)
    if cache:
        src=validate(cache)
        m=read(src/'condition.json')
        if m['stl']!=c['stl'] or m['mesh_version']!=c['mesh_version']:raise ValueError('stale mesh cache')
        shutil.copyfile(src/'system/snappyHexMeshDict','system/snappyHexMeshDict')
        dest=Path('constant/polyMesh');dest.mkdir()
        for file in ('boundary','owner','neighbour','faces','points'):
            shutil.copyfile(src/dest/file,dest/file)
        return
    for n,box in enumerate(c.get('boxes',[])):
        name='part%d'%n
        start,end,level=box
        pt=lambda a:'('+' '.join(map(str,a))+')'
        change('system/snappyHexMeshDict',{'geometry {':f'geometry {{ {name} {{type searchableBox; min {pt(start)}; max {pt(end)};}}\n',
            'refinementRegions {':f'refinementRegions {{ {name} {{mode inside; levels ((1e15 {level}));}}\n'})
    run('blockMesh','blockMesh')
    run('snappyHexMesh','snappyHexMesh','-overwrite')

def check(attempt):
    poly=Path('constant/polyMesh')
    if (poly/'sets').exists():(poly/'sets').rename('sets.'+str(attempt))
    ext=run('ext'+str(attempt),'checkMesh','-allTopology','-allGeometry')
    ok='Mesh OK.' in ext and 'Number of regions: 1 (OK)' in ext
    if ok:
        q=run('quality'+str(attempt),'checkMesh','-allTopology','-meshQuality')
        ok='Mesh OK.' in q
        if ok:
            for patch in parts:
                if not re.search(r'\b'+patch+r'\s*\{[^}]*nFaces\s+[1-9]',(poly/'boundary').read_text()):raise ValueError(patch)
            for name in ('ext','quality'):shutil.copyfile(f'log.{name}{attempt}','log.'+name)
    print('\n'.join(s for s in ext.splitlines() if '***' in s or 'cells:' in s),flush=True)
    print('MESH_OK' if ok else 'REPAIR_REQUIRED',flush=True)

def solve(c):
    if Path('processor0').exists() or Path('0/U').exists():raise ValueError('not a fresh solve')
    for f in ('log.ext','log.quality'):
        if 'Mesh OK.' not in Path(f).read_text():raise ValueError('mesh check incomplete')
    stock_run.RANKS=c['ranks']
    stock_run.N=c['steps']
    speed_case.configure(read('geometry.json'),c)
    change('system/controlDict',{'#include "cuttingPlane"':'','#include "streamLines"':''})
    change('system/fvSchemes',{'fixedBlended 0.65 linearUpwindV grad(U) upwind':c['scheme']})
    change('system/fvSolution',{'0.48;':str(c['relax'])+';','p 0.20;':'p '+str(c['p_relax'])+';'})
    change('system/fvSchemes',{'corrected;':'limited 0.33;'})
    if c['turbulence']=='kEpsilon':
        change('constant/turbulenceProperties',{'kOmegaSST':'kEpsilon'})
        for f in ['system/fvSchemes','system/fvSolution']:change(f,{'omega':'epsilon'})
        p=Path('0/omega')
        t=p.read_text().replace('omega','epsilon').replace('[0 0 -1 0 0 0 0]','[0 2 -3 0 0 0 0]')
        k=1.5*(c['kmh10']/36*.01)**2
        Path('0/epsilon').write_text(re.sub('internalField uniform [^;]+;',f'internalField uniform {.09**.75*k**1.5/.05:.14g};',t))
        p.rename('originalOmega')
    mpi=['mpirun','-np',str(c['ranks']),'--bind-to','none']
    run('decompose','decomposePar')
    run('potential','%s'%mpi[0],*mpi[1:],'potentialFoam','-parallel','-writephi','-noFunctionObjects')
    solver=ROOT/'filter3/warmSimpleFoam'
    if hashlib.sha256(solver.read_bytes()).hexdigest()!=c['solver_sha']:raise ValueError('solver changed')
    data=run('simpleFoam',*mpi,str(solver),'-parallel')
    if not re.search('^End\\s*$',data,re.M) or f"Time = {c['steps']}" not in data:raise ValueError('incomplete')
    run('reconstruct','reconstructPar','-latestTime')
    if not (Path(str(c['steps']))/'U').exists():raise ValueError('reconstruction missing')
    Path('case.foam').touch()
    print('FINISHED',flush=True)

if __name__=='__main__':
    if os.geteuid()==0 or os.environ.get('WM_PROJECT_VERSION')!='v2412':raise RuntimeError('OpenFOAM v2412 required')
    tag,action=sys.argv[1:3]
    os.chdir(validate(tag))
    if Path('stages.json').exists():stages.extend(read('stages.json'))
    c=read('condition.json')
    if c['tag']!=tag:raise ValueError('wrong case')
    if action=='mesh':
        setup(c,c.get('cache'))
        check(0)
    elif action=='check':check(int(sys.argv[3]))
    elif action=='solve':solve(c)
    else:raise ValueError(action)
