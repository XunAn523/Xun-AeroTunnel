"""WSL test. Source OpenFOAM 2412, then run python3 tests/speed_fields.py."""
from pathlib import Path
import sys,shutil,json,re,math,os,tempfile,contextlib
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from speed_case import configure
tutorial=Path(os.environ['FOAM_TUTORIALS'])/'incompressible/simpleFoam/motorBike'
for folder in [ROOT/'work/underbody',ROOT/'local-data/vehicles/gr86-zn8']:
    g=json.loads((folder/'geometry.json').read_text())
    for n in [200,723,1080,2400]:
        with tempfile.TemporaryDirectory() as temp,contextlib.chdir(temp):
            for p in ['system','0','constant']:Path(p).mkdir()
            for name in ['fvSchemes','fvSolution']:
                shutil.copyfile(tutorial/'system'/name,'system/'+name)
            configure(g,dict(kmh10=n,yaw_deg=0))
            v=n/36
            u=Path('0/U').read_text()
            assert u.count(f'({v:.14g} 0 0)')==2
            assert f'magUInf {v:.14g};' in Path('system/controlDict').read_text()
            values=sorted(float(k) for k in re.findall(r'\bomega\s+([\d.eE+-]+);',u))
            omega=sorted(v/w['center_m'][2] for w in g['wheels'].values())
            assert len(values)==4 and all(math.isclose(a,b,rel_tol=1e-8) for a,b in zip(values,omega))
            k=1.5*(v*.01)**2
            assert f'internalField uniform {k:.14g};' in Path('0/k').read_text()
            assert f'internalField uniform {k**.5/(.09**.25*.05):.14g};' in Path('0/omega').read_text()
            assert json.loads(Path('condition.json').read_text())['kmh10']==n
print('PASS • 2 geometries x 4 speeds, wall speeds, U, turbulence and normalization')
