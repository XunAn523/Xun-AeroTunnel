"""Windows. Run the normal repair, part audit and strict OpenFOAM checks in a private test directory."""
import json,subprocess,sys,time,re,uuid,os,traceback
from pathlib import Path
from app.store import ROOT,WSROOT,PY,env
LAB=WSROOT.parent/'aero-gpu/p567/mesh'
def wsl(*argv):
    return subprocess.run(['wsl.exe','-d','AeroUbuntu','-u','aero','--exec',*argv],check=True,stderr=subprocess.PIPE,timeout=240)
def verify(r,n):
    if not re.fullmatch('[a-z0-9_-]+',r['run']):raise ValueError()
    base=LAB/r['run']/str(n)
    data=json.loads((base/'result.json').read_text())
    assert data['archive']==r['sha'] and re.fullmatch('trial-[a-z0-9_]{8}',data['folder'])
    tmp=base/data['folder']
    tag='cayman-'+uuid.uuid4().hex[:8]
    folder='/home/aero/aero-gpu/p567/mesh/'+r['run']+'/'+str(n)+'/'+tmp.name
    link='/home/aero/aero-runs/'+tag
    # Windows UNC cannot traverse a WSL directory link. Stage only this freshly
    # generated trial under the normal name for the duration of the repair.
    if tmp.resolve().parent!=base.resolve() or tmp.is_symlink():raise ValueError('Invalid trial path')
    move='import pathlib,sys;src,dst=map(pathlib.Path,sys.argv[1:]);assert src.resolve()==src and dst.resolve()==dst and src.is_dir() and not dst.exists() and not dst.is_symlink();src.rename(dst)'
    wsl('python3','-c',move,folder,link)
    tmp=WSROOT/tag
    record=dict(passed=False)
    start=time.monotonic()
    try:
        with (tmp/'validation.log').open('w') as log:
            module=['app.check_mesh',tag] if r['vehicle']=='cayman-987-2' and r['parts'] else ['app.vehicle_compute','check',tag]
            subprocess.run([PY,'-u','-m',*module],cwd=ROOT,env=env(),check=True,stdout=log,stderr=subprocess.STDOUT,timeout=420)
        wsl('bash','-c', 'cd "$1" && shift && source /usr/lib/openfoam/openfoam2412/etc/bashrc && checkMesh -allGeometry -allTopology >log.extended && checkMesh -allTopology -meshQuality >log.quality','verify',link)
        ext=(tmp/'log.extended').read_text()
        q=(tmp/'log.quality').read_text()
        if 'Mesh OK.' not in ext and ('Failed 1 mesh checks.' not in ext or '***Concave cells' not in ext):raise ValueError('extended')
        if 'Mesh OK.' not in q or 'Number of regions: 1 (OK)' not in q:raise ValueError('quality')
        record.update(passed=True,cells=int(re.search(r'cells:\s+(\d+)',q)[1]))
    except Exception as exc:
        record['error']=str(exc)
        traceback.print_exc()
    finally:
        wsl('python3','-c',move,link,folder)
    record['seconds']=time.monotonic()-start
    (base/'checks.json').write_text(json.dumps(record))
    print(r['run'],record,flush=True)
if __name__=='__main__':
    n=int(sys.argv[1]);catalog=json.loads((ROOT/'work/p4/catalog.json').read_text())
    for k in sys.argv[2:]:
        r=catalog[int(k)]
        d=LAB/r['run']/str(n)
        deadline=time.monotonic()+540
        while not (d/'result.json').is_file():
            if time.monotonic()>deadline:raise TimeoutError(str(d))
            time.sleep(3)
        if not (d/'checks.json').is_file() or not json.loads((d/'checks.json').read_text())['passed']:verify(r,n)
