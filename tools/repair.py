"""Split only flagged cells into pyramids and rerun the complete quality check in a new region."""
import re, json, sys, os
from pathlib import Path
from cayman_case import run, stages, write

def decompose(mode='pyramid'):
    src=Path('constant/polyMesh/sets')
    selected=set()
    for name in ['underdeterminedCells','twoInternalFacesCells']:
        p=src/name
        if p.exists():
            t=p.read_text()
            data=re.search(r'\n(\d+)\s*\(([\s0-9]*)\)',t)
            if not data or len(data[2].split())!=int(data[1]):raise ValueError(p)
            selected.update(map(int,data[2].split()))
    print('Splitting',len(selected),'cells',flush=True)
    if not selected: raise ValueError("No cells selected")
    write(src/'repairCells',str(len(selected))+'\n(\n'+'\n'.join(map(str,sorted(selected)))+'\n)','cellSet')
    Path('system/splitSelected').write_text('''
type cellDecomposer;
libs (fieldFunctionObjects);
fields ();
mapRegion fixedMesh;
selectionMode cellSet;
cellSet repairCells;
decomposeType '''+mode+';\n')
    run('split','postProcess','-time','0','-func','splitSelected')
    data=run('fixed','checkMesh','-region','fixedMesh','-allTopology','-allGeometry')
    print(data[-1550:])

if __name__=='__main__':
    os.chdir(sys.argv[1])
    stages.extend(json.loads(Path('stages.json').read_text()))
    decompose(sys.argv[2] if len(sys.argv)>2 else 'pyramid')
