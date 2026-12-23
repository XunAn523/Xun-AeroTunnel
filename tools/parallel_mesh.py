"""Shared WSL mesh stages. Reconstruct before the normal mesh checks and repairs."""
from pathlib import Path
import shutil

def generate(run,write,ranks):
    if ranks not in (4,8,12,16):raise ValueError('Invalid mesh rank count')
    if list(Path.cwd().glob('processor*')):raise ValueError('Fresh mesh folder required')
    write('system/decomposeParDict',f'numberOfSubdomains {ranks};\nmethod scotch;')
    run('decomposeMesh','decomposePar','-no-fields')
    run('snappyHexMesh','mpirun','--bind-to','none','-np',str(ranks),'snappyHexMesh','-parallel','-overwrite')
    run('reconstructMesh','reconstructParMesh','-constant','-noZero')
    for i in range(ranks):
        p=Path.cwd()/('processor'+str(i))
        if p.is_symlink() or p.resolve().parent!=Path.cwd():raise ValueError('Bad processor folder')
        shutil.rmtree(p)
