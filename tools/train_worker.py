"""One Windows scientific worker per independently validated CFD sample."""
import os,re,sys,subprocess,json,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
BASE=Path(r'\\wsl.localhost\AeroUbuntu\home\aero\aero-p6')

def stage(tag,action,*args):
    cmd=['wsl.exe','-d','AeroUbuntu','-u','aero','--cd',str(ROOT),'--exec','bash','-c',
         'source /usr/lib/openfoam/openfoam2412/etc/bashrc && exec nice -n 10 python3 -u tools/train_cfd.py "$@"','train',tag,action,*map(str,args)]
    print('STAGE',action,*args,flush=True)
    ok=False
    with subprocess.Popen(cmd,cwd=ROOT,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                          text=True,encoding='utf-8',errors='replace',creationflags=0x8000000) as proc:
        for line in proc.stdout:
            print(line,end='',flush=True)
            if line.strip()=='MESH_OK':ok=True
    if proc.returncode:raise RuntimeError(action+' failed')
    return ok

def mesh(tag):
    path=BASE/tag
    ok=stage(tag,'mesh')
    return repair(tag,ok)

def repair(tag,ok):
    path=BASE/tag
    if not ok:
        from train_mesh import heal,fit,selected
        poly=path/'constant/polyMesh'
        for j in range(1,6):
            if ok or not len(selected(poly,'underdeterminedCells')):break
            heal(poly,path/'healed')
            poly.rename(path/('raw'+str(j)))
            (path/'healed').rename(poly)
            ok=stage(tag,'check',j)
        for i in range(6,12):
            if ok:break
            if not any(len(selected(poly,s)) for s in ['concaveCells','underdeterminedCells']):break
            fit(poly,fixed=i==6)
            ok=stage(tag,'check',i)
        for j in range(12,16):
            if ok:break
            if not any(len(selected(poly,s)) for s in ['lowQualityTetFaces','lowWeightFaces','skewFaces','nonOrthoFaces','underdeterminedCells']):break
            heal(poly,path/'healed')
            poly.rename(path/('raw'+str(j)))
            (path/'healed').rename(poly)
            ok=stage(tag,'check',j)
    if not ok:raise ValueError('MESH_CHECK_FAILED')
    import re
    def count(log):return int(re.search(r'\bcells:\s+(\d+)',(path/log).read_text())[1])
    if count('log.ext')<.998*count('log.ext0'):raise ValueError('Total removed volume cell count too high')
    if json.loads((path/'geometry.json').read_text(encoding='utf8')).get('variant'):
        from app.check_mesh import audit
        audit(path)
    print('WALL_OK',flush=True)

if __name__=='__main__':
    tag=sys.argv[1]
    if not re.fullmatch('q6-[0-9a-f]{14}',tag):raise ValueError(tag)
    if sys.argv[2]=='mesh':mesh(tag)
    elif sys.argv[2]=='solve':stage(tag,'solve')
    else:raise ValueError('stage')
