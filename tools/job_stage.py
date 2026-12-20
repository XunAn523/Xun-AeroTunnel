"""WSL entry point. Cancel only the process group owned by this specific job."""
import subprocess,os,sys,signal,re,json,time
from pathlib import Path
job,action,arg=sys.argv[1:4]
imported=bool(re.fullmatch(r'flow-[a-f0-9]{14}',job))
if imported:
    expected={'mesh':r'car-[0-9a-f]{18}|gr86-zn8|asm-[0-9a-f]{16}','solve':r'cayman-[a-z0-9_]{8}'}
    expected.update(gpu_run=r'cayman-[a-z0-9_]{8}',speed_clone=r'mesh',speed_stock=r'stock',speed_run=r'cayman-[a-z0-9_]{8}',speed_cayman=r'asm-[0-9a-f]{16}')
    if action not in expected or not re.fullmatch(expected[action],arg):raise ValueError('Invalid vehicle stage')
elif not re.fullmatch(r'job-[a-f0-9]{14}',job) or not re.fullmatch('asm-[a-f0-9]{16}|cayman-[a-z0-9_]{8}',arg):
    raise ValueError('Invalid job or asset ID')
base=Path('local-data/jobs')/job
os.environ.pop('XUN_MESH_RANKS',None)
condition=base/'condition.json'
perf=json.loads(condition.read_text()).get('perf') if imported and condition.is_file() else None
if perf and action in ('mesh','speed_stock','speed_cayman') and perf['mesh']==12:
    os.environ['XUN_MESH_RANKS']='12'
if imported and perf and (action=='speed_run' or (action=='gpu_run' and json.loads(condition.read_text())['backend']=='amgx')):
    cmd=['python3','-u','tools/p567/runtime.py',job,'speed_run',arg]
elif imported and action=='gpu_run':
    backend=json.loads((base/'condition.json').read_text())['backend']
    driver='tools/amgx_solver.py' if backend=='amgx' else 'tools/gpu_solver.py'
    cmd=['python3','-u',driver,job,'speed_run',arg]
elif imported and action=='speed_cayman':
    cmd=['python3','-u','tools/variant_mesh.py',arg]
elif imported and action.startswith('speed_'):
    cmd=['python3','-u','tools/speed_case.py',job,action,arg]
elif imported:
    cmd=['python3','-u','tools/vehicle_case.py',action,arg]
elif action=='mesh':
    cmd=['python3','-u','tools/variant_mesh.py',arg]
elif action in ('snapshot','clone'):
    cmd=['python3','-u','tools/mesh_checkpoint.py',action,arg]
elif action in ('run','quality'):
    cmd=['python3','-u','tools/stock_run.py',str(Path.home()/'aero-runs'/arg)]
    if action=='quality':cmd+=['--check-only']
else:raise ValueError('Invalid stage')
p=subprocess.Popen(cmd,start_new_session=True)
record=base/'wsl-stage.json'
record.write_text(json.dumps({'job':job,'phase':action,'asset':arg,'pid':p.pid}))
with (base/'processes.log').open('a') as history:
    history.write(record.read_text()+'\n')
try:
    while p.poll() is None:
        if (base/'cancel').exists():
            os.killpg(p.pid,signal.SIGTERM)
            try:p.wait(12)
            except subprocess.TimeoutExpired:os.killpg(p.pid,signal.SIGKILL)
            p.wait()
            sys.exit(130)
        time.sleep(.8)
finally:
    if p.poll() is None:
        os.killpg(p.pid,signal.SIGTERM)
        p.wait()
    record.unlink(missing_ok=True)
sys.exit(p.returncode)
