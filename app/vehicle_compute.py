"""Launch only the fixed local external-aero workflow; source files are never executed."""
from app.spec import *
import subprocess,sys,re
WSROOT=Path(r'\\wsl.localhost\AeroUbuntu\home\aero\aero-runs')
def compute(vid,folder,on_stage=print,progress=None):
    if not re.fullmatch('[a-z0-9-]{3,50}',vid):raise ValueError('vehicle')
    folder.mkdir(exist_ok=True,parents=True)
    job=folder.name
    if not re.fullmatch(r'flow-[a-f0-9]{14}',job):raise ValueError('job')
    control=DATA/'jobs'/job
    control.mkdir(exist_ok=True,parents=True)
    def stage(name,key):
        command=['wsl.exe','-d','AeroUbuntu','-u','aero','--cd',str(ROOT),'--exec','bash','-c',
        'source /usr/lib/openfoam/openfoam2412/etc/bashrc && exec python3 -u tools/job_stage.py "$@"','vehicle',job,name,key]
        logfile=folder/(name+'.log')
        with logfile.open('xb') as f:
            proc=subprocess.Popen(command,stdout=f,stderr=subprocess.STDOUT,creationflags=0x8000000)
            while True:
                try:code=proc.wait(timeout=3);break
                except subprocess.TimeoutExpired:
                    if progress:
                        try:
                            if progress():(control/'cancel').touch()
                        except Exception:pass
        if (control/'cancel').exists():raise InterruptedError()
        if code:raise ValueError(logfile.read_text(encoding='utf-8',errors='replace')[-550:])
        return logfile.read_text(encoding='utf-8',errors='replace')
    on_stage('meshing')
    log=stage('mesh',vid)
    tag=re.search('CASE /home/aero/aero-runs/(cayman-[a-z0-9_]{8})',log)[1]
    loc=WSROOT/tag
    geom=ASSEMBLIES/vid if vid.startswith('asm-') else DATA/'vehicles'/vid
    if sha(loc/'geometry.json')!=sha(geom/'geometry.json'):raise ValueError('Geometry mismatch')
    (folder/'case.txt').write_text(tag)
    on_stage('mesh_check')
    py=os.getenv('AERO_PYTHON',r'F:\Anaconda\python.exe')
    env={**os.environ,'PYTHONPATH':str(Path(os.environ['LOCALAPPDATA'])/'AeroTunnel/post-libs'),'AERO_SCIENCE':'1','PYTHONIOENCODING':'utf-8'}
    with (folder/'repair.log').open('xb') as f:
        subprocess.run([py,'-m','app.vehicle_compute','check',tag],stdout=f,stderr=subprocess.STDOUT,env=env,cwd=ROOT,check=True,creationflags=0x8000000)
    on_stage('solving')
    stage('solve',tag)
    return tag
if __name__=='__main__':
    if sys.argv[1]=='check':
        if not re.fullmatch('cayman-[a-z0-9_]{8}',sys.argv[2]):raise ValueError('Invalid case')
        loc=WSROOT/sys.argv[2]
        from app.vehicle_repair import validate
        validate(loc)
        if 'variant' in decode(loc/'geometry.json'):
            from app.check_mesh import audit
            audit(loc)
    else:compute(sys.argv[1],Path(sys.argv[2]))
