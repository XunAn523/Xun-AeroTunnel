"""Preserve the rolling-road gap and resolve the central undertray passage."""
from pathlib import Path
import os
import cayman_case as case
import stock_mesh

def configure():
    stock_mesh.configure()
    import shutil
    shutil.copyfile(case.geo/'height_checks.csv','floor_source.csv')
    p=Path('system/snappyHexMeshDict')
    s=p.read_text()
    if os.environ.get('FLOOR_FINE','1')=='1':
        s=s.replace('geometry { ','geometry { undertray {type searchableBox; min (-2.13 -0.55 -0.025); max (2.14 0.55 0.205);}\n')
        s=s.replace('refinementRegions { ','refinementRegions { undertray {mode inside; levels ((1e15 5));}\n')
        if s.count('undertray')!=2:raise RuntimeError("Expected undertray refinement")
    p.write_text(s)

if __name__=='__main__':
    os.environ.setdefault('LAYER_VARIANT','B')
    case.geo=case.HERE/'work/underbody'
    case.mesh(True,configure)
