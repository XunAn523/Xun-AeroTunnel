"""One-sided wall repair after a failed post-snap check. Preserve every diagnostic and require fresh v2412 checks."""
from train_worker import stage,BASE
from train_mesh import read,selected,heal
import re,sys,shutil,json
import numpy as np

def wall_cells(poly):
    a=read(poly/'owner')[0];b=read(poly/'neighbour')[0];n=len(b)
    sizes=[int(x) for x in re.findall(r'nFaces\s+(\d+)',(poly/'boundary').read_text())]
    if len(sizes)!=9:raise ValueError('Unexpected surface IDs')
    wall=np.full(max(a.max(),b.max())+1,-1,'i4')
    np.maximum.at(wall,a[n:],np.repeat(np.arange(9),sizes))
    result=set(selected(poly,'underdeterminedCells').tolist())
    for name in ('lowQualityTetFaces','lowWeightFaces','lowVolRatioFaces','skewFaces','nonOrthoFaces'):
        for face in selected(poly,name):
            cells=[a[face]]+([b[face]] if face<n else [])
            onwall=[int(i) for i in cells if wall[i]>=4]
            if not onwall:raise ValueError('Internal face cannot be healed using a wall')
            result.update(onwall)
    if not result or min(wall[list(result)])<4:raise ValueError('No repairable wall defect')
    return sorted(result)

def repair(tag):
    if not re.fullmatch('q6-[0-9a-f]{14}',tag):raise ValueError(tag)
    path=BASE/tag;poly=path/'constant/polyMesh'
    if (path/'0/U').exists() or (path/'processor0').exists() or (path/'log.ext').exists():
        raise RuntimeError('Requires an unverified, unused mesh')
    for j in range(20,24):
        cells=wall_cells(poly)
        # heal() consumes an explicit removal list in its input directory. Source checkMesh sets stay intact.
        work=path/f'wall-selection-{j}'
        work.mkdir();(work/'sets').mkdir()
        for name in ('owner','neighbour','boundary','faces','points'):shutil.copyfile(poly/name,work/name)
        (work/'sets/underdeterminedCells').write_text('\n%d\n(\n%s\n)\n'%(len(cells),'\n'.join(map(str,cells))))
        print('Boundary cells',cells[:32],flush=True)
        heal(work,path/'repaired')
        poly.rename(path/f'pre-wall-{j}')
        (path/'repaired').rename(poly)
        if stage(tag,'check',j):break
    else:raise ValueError('Mesh still fails extended checks')
    def count(log):return int(re.search(r'\bcells:\s+(\d+)',(path/log).read_text())[1])
    if count('log.ext')<.998*count('log.ext0'):raise ValueError('Too many rejected cells')
    if json.loads((path/'geometry.json').read_text(encoding='utf8')).get('variant'):
        from app.check_mesh import audit
        audit(path)
    print('WALL_OK',flush=True)

if __name__=='__main__':repair(sys.argv[1])
