"""Replay the unique meshes of the published cohort, outside the job system."""
import os,sys,json,zipfile,shutil,tempfile,re,traceback
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import cayman_case as case
from parallel_mesh import generate
from gpu_benchmark import active,sha
ROOT=Path.home()/'aero-gpu/p567'
def run(src,ranks):
    dest=ROOT/'mesh'/src['run']/str(ranks)
    if (dest/'result.json').is_file():return
    if active():raise RuntimeError('Non-idle lab')
    archive=case.HERE/src['archive']
    if not archive.resolve().is_relative_to(case.HERE) or sha(archive)!=src['sha']:raise ValueError('archive')
    dest.mkdir(parents=True,exist_ok=True)
    d=Path(tempfile.mkdtemp(dir=dest,prefix='trial-'))
    print('START',src['run'],d,flush=True)
    os.chdir(d)
    case.stages.clear()
    Path('0').mkdir()
    with zipfile.ZipFile(archive) as z:
        prefix=next(k for k in ('vehicle/','cayman/') if k+'geometry.json' in z.namelist())
        for f in ['system/blockMeshDict','system/meshQualityDict','system/snappyHexMeshDict','geometry.json']+['constant/triSurface/'+k+'.stl' for k in case.parts]:
            p=Path(f);p.parent.mkdir(exist_ok=True,parents=True);p.write_bytes(z.read(prefix+f))
    case.write('system/controlDict','application simpleFoam; startFrom startTime; startTime 0; stopAt endTime; endTime 500; deltaT 1; writeControl timeStep; writeInterval 500; writeFormat binary; writePrecision 10; runTimeModifiable false;')
    tut=Path(os.environ['FOAM_TUTORIALS'])/'incompressible/simpleFoam/motorBike'
    for rel in ['system/fvSchemes','system/fvSolution','constant/turbulenceProperties','constant/transportProperties']:
        shutil.copy(tut/rel,rel)
    case.run('blockMesh','blockMesh')
    generate(case.run,case.write,ranks)
    report=case.run('checkMesh','checkMesh','-allTopology','-allGeometry')
    data=dict(run=src['run'],archive=src['sha'],ranks=ranks,folder=d.name,stages=case.stages,
              cells=int(re.search(r'cells:\s+(\d+)',report)[1]))
    (dest/'result.json').write_text(json.dumps(data))
    print('DONE',src['run'],data['cells'],report[-155:],flush=True)

if __name__=='__main__':
    if os.geteuid()==0 or os.environ.get('WM_PROJECT_VERSION')!='v2412':raise ValueError()
    src=json.loads((case.HERE/'work/p4/catalog.json').read_text())
    for index in sys.argv[2:]:
        run(src[int(index)],int(sys.argv[1]))
