"""Recompute a local archived mesh in a fresh WSL directory, ignoring all stored solutions."""
from pathlib import Path
import json,os,argparse,hashlib,tempfile,zipfile
from cayman_case import run,HERE
from cayman_solve import solve

def prepare(tag):
    archive=HERE/'results'/tag/'case.zip'
    index=json.loads((HERE/'archives.json').read_text())
    stock_index=HERE/'stock-archive.json'
    if stock_index.exists():index.update(json.loads(stock_index.read_text()))
    underbody=HERE/'underbody-archive.json'
    if underbody.exists():index.update(json.loads(underbody.read_text()))
    if tag not in index: raise ValueError("Unknown run")
    if hashlib.sha256(archive.read_bytes()).hexdigest()!=index[tag]:raise ValueError("Local archive checksum mismatch")
    if os.geteuid()==0 or os.environ.get('WM_PROJECT_VERSION')!='v2412':
        raise RuntimeError('Use the aero account, with OpenCFD v2412 loaded')
    base=Path.home()/'aero-runs';base.mkdir(exist_ok=True)
    home=Path(tempfile.mkdtemp(prefix='cayman-',dir=base))
    print('CASE',home,flush=True)
    with zipfile.ZipFile(archive) as z:
        for name in z.namelist():
            if not name.startswith('cayman/'):continue
            rel=name[len('cayman/'):]
            if rel in ('geometry.json','floor_source.csv') or rel.startswith(('0/','system/','constant/')):
                dest=(home/rel).resolve()
                if not dest.is_relative_to(home):raise ValueError(name)
                dest.parent.mkdir(exist_ok=True,parents=True)
                dest.write_bytes(z.read(name))
    os.chdir(home)
    Path('source_case.txt').write_text(tag+'\n')
    full=run('extended','checkMesh','-allTopology','-allGeometry')
    if 'Mesh OK.' not in full:
        if 'Failed 1 mesh checks.' not in full or '***Concave cells' not in full:
            raise ValueError('Review log.extended')
        Path('PILOT_ONLY.txt').write_text('Extended concavity check failed. Engineering use blocked.\n')
    ch=run('quality','checkMesh','-allTopology','-meshQuality')
    if 'Mesh OK.' not in ch or 'Number of regions: 1 (OK)' not in ch:raise ValueError('Review log.quality')
    print('READY',home,flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('tag')
    p.add_argument('--check-only',action='store_true')
    a=p.parse_args()
    prepare(a.tag)
    if not a.check_only:
        if json.loads(Path('geometry.json').read_text())['wheelbase_m']==2.415:
            from stock_run import solve as solve_stock
            solve_stock()
        else:solve(frozen=True)