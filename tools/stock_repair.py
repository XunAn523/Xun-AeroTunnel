"""Reproduce the two-pass neighbour selection on a NEW, matching v2412 mesh."""
from pathlib import Path
import json,subprocess,sys,re
from join_cells import join
def repair(tag):
    if not re.fullmatch(r'cayman-[A-Za-z0-9_]{8}',tag):raise ValueError(tag)
    loc=Path(r'\\wsl.localhost\AeroUbuntu\home\aero\aero-runs')/tag
    raw=loc/'log.checkMesh'
    if any((loc/p).exists() for p in ['prejoin1','prejoin2','processor0','0/U','Cayman.foam']):
        raise ValueError('New mesh only')
    spec=json.loads((loc/'geometry.json').read_text())
    if spec['wheelbase_m']!=2.415:raise ValueError('Source')
    log=raw.read_text()
    if spec.get('floor'):
        matches=[r'cells:\s+1308132\b',r'small determinant .*number of cells: 194\b',r'Face interpolation weight check OK']
    else:
        matches=[r'cells:\s+805234\b',r'small determinant .*number of cells: 198\b',r'small interpolation weight .*number of faces: 24\b']
    if not all(re.search(exp,log) for exp in matches):
        raise ValueError('New mesh differs. Review all defects and local topology before repair.')
    poly=loc/'constant/polyMesh'
    for n in [1,2]:
        candidate=loc/f'candidate{n}'
        backup=loc/f'prejoin{n}'
        join(poly if n==1 else loc/'prejoin1',candidate,True,None if n==1 else poly)
        poly.rename(backup)
        try:candidate.rename(poly)
        except Exception:
            backup.rename(poly);raise
        cmd=f'source /usr/lib/openfoam/openfoam2412/etc/bashrc && cd ~/aero-runs/{tag} && checkMesh -allTopology -allGeometry >log.join{n}'
        subprocess.run(['wsl.exe','-d','AeroUbuntu','-u','aero','--exec','bash','-c',cmd],check=True)
        current=(loc/f'log.join{n}').read_text()
        if 'Failed 1 mesh checks.' in current and '***Concave cells' in current:break
        if 'Mesh OK.' in current:break
        if n==2 or '***Error in face tets' not in current:raise ValueError('Review mesh. Do not solve.')
    print('Local repair complete; run stock_run.py for independent mesh checks before solving.')
if __name__=='__main__':repair(sys.argv[1])
