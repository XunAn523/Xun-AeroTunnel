"""WSL OpenFOAM adapter. The shared motorBike dictionary and the solver settings stay frozen."""
import json,os,re,sys
from pathlib import Path
import cayman_case as case
import stock_mesh,stock_run
def configure():
    stock_mesh.configure()
    p=Path('system/snappyHexMeshDict')
    s=p.read_text().replace('geometry { ','geometry { undertray {type searchableBox; min (-2.13 -0.55 -0.025); max (2.14 0.55 0.205);}\n')
    s=s.replace('refinementRegions { ','refinementRegions { undertray {mode inside; levels ((1e15 5));}\n')
    p.write_text(s)
def main(action,key):
    if os.environ.get('WM_PROJECT_VERSION')!='v2412' or os.geteuid()==0:raise ValueError('v2412 required')
    if action=='mesh':
        if not re.fullmatch('[a-z0-9-]{3,50}',key):raise ValueError('vehicle')
        case.geo=case.HERE/('local-data/assemblies' if key.startswith('asm-') else 'local-data/vehicles')/key
        os.environ['LAYER_VARIANT']='B'
        case.mesh(True,configure)
    elif action=='solve':
        if not re.fullmatch('cayman-[a-z0-9_]{8}',key):raise ValueError('case')
        os.chdir(Path.home()/'aero-runs'/key)
        spec=json.loads(Path('geometry.json').read_text())
        if not spec.get('inputs') or Path('0/U').exists():raise ValueError('Expected unused imported vehicle mesh')
        case.stages.extend(json.loads(Path('stages.json').read_text()))
        stock_run.check()
        stock_run.settings(spec)
        stock_run.solve()
    else:raise ValueError(action)
if __name__=='__main__':main(*sys.argv[1:])