"""One unfiltered restart in a new directory. Never alter a failed CFD sample."""
import json,re,shutil,os,sys,hashlib
from pathlib import Path
from train_cfd import validate,run,change,stages,read,parts,check,ROOT

def extend(tag):
    dest=validate(tag)
    c=read(dest/'condition.json')
    src=validate(c['restart'])
    original=read(src/'condition.json')
    steps=original['steps']
    if c['tag']!=tag or c['steps']!=steps+220 or original.get('restart'):raise ValueError('Invalid continuation')
    for k in ['stl','mesh_version','kmh10','yaw_deg','parts','ranks','solver_sha','p_relax','relax','scheme','turbulence']:
        if c[k]!=original[k]:raise ValueError('Changed '+k)
    reasons=read(src/'quality.json')['reasons']
    if not reasons or set(reasons)-{'residual_pass','loads'}:raise ValueError('Not a convergence failure')
    solver=ROOT/'filter3/warmSimpleFoam'
    if hashlib.sha256(solver.read_bytes()).hexdigest()!=c['solver_sha']:raise ValueError('solver changed')
    os.chdir(dest)
    for name in ('system','0','constant'):
        shutil.copytree(src/name,name)
    for rank in range(c['ranks']):
        path=Path('processor'+str(rank))
        for k in ('constant',str(steps)):
            shutil.copytree(src/path/k,path/k)
    for f in ['geometry.json','part_checks.json','log.ext0']:
        if (src/f).is_file():shutil.copyfile(src/f,f)
    if read('geometry.json')['stl_sha256']!=c['stl']:raise ValueError('STL')
    if c['parts'] and not Path('part_checks.json').is_file():raise ValueError('Missing wall test')
    stages.extend(read(src/'stages.json'))
    check(30)
    if not Path('log.quality').is_file():raise ValueError('Mesh check failed on restart')
    change('system/controlDict',{'startFrom startTime;':'startFrom latestTime;',
           'endTime %d;'%steps:'endTime %d;'%c['steps'],'writeInterval %d;'%steps:'writeInterval %d;'%c['steps']})
    log=run('continuation','mpirun','-np',str(c['ranks']),'--bind-to','none',str(solver),'-parallel')
    if not re.search('^End\\s*$',log,re.M) or list(map(int,re.findall(r'^Time = (\d+)',log,re.M)))!=list(range(steps+1,steps+221)):
        raise ValueError('Unexpected time sequence')
    if list(map(float,re.findall(r'^filterRms = (\S+)',log,re.M)))!=[0.]*220:
        raise ValueError('Filter was enabled')
    run('reconstruct','reconstructPar','-latestTime')
    (Path('case.foam')).touch()
    if not (Path(str(c['steps']))/'U').exists():raise ValueError('No reconstruction')
    for f in (src/'postProcessing').glob('*/0/*.dat'):
        target=f.relative_to(src)
        add=target.parent.parent/str(steps)/f.name
        lines=[l for l in add.read_text().splitlines() if l.strip() and not l.startswith('#')]
        # yPlus logs only write times. All load and flux timestamps are checked by train_quality.
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_text(f.read_text().rstrip()+'\n'+'\n'.join(lines)+'\n')
    Path('log.simpleFoam').write_text((src/'log.simpleFoam').read_text()+'\n'+log)
    print('RESTART_COMPLETE',flush=True)

if __name__=='__main__':
    if os.geteuid()==0 or os.environ.get('WM_PROJECT_VERSION')!='v2412':raise RuntimeError('Expected v2412 and non-root user')
    extend(sys.argv[1])
