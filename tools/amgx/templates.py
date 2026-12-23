"""Validate the production speed dictionaries on each published geometry without starting any solver."""
from pathlib import Path
import json,os,tempfile,shutil,zipfile,subprocess
from bench import HERE,RANKS
import speed_case,amgx_solver

def validate(source):
    archive=(HERE/source['archive']).resolve()
    if not archive.is_relative_to(HERE) or archive.name!='case.zip':raise ValueError('Unexpected archive')
    with zipfile.ZipFile(archive) as z:
        key=next(f for f in ('vehicle/geometry.json','cayman/geometry.json') if f in z.namelist())
        g=json.loads(z.read(key))
    template=Path(os.environ['FOAM_TUTORIALS'])/'incompressible/simpleFoam/motorBike/system'
    condition=dict(kmh10=round(source['kmh']*10),yaw_deg=source['yaw'])
    with tempfile.TemporaryDirectory() as tmp:
        os.chdir(tmp)
        try:
            for name in ['0','system','constant']:Path(name).mkdir()
            for name in ('fvSolution','fvSchemes'):shutil.copy(template/name,Path('system')/name)
            speed_case.configure(g,condition)
            amgx_solver.configure(Path(tmp),'amgx',RANKS)
            for field,expected in [('p','XunAmgx'),('Phi','GAMG')]:
                result=subprocess.check_output(['foamDictionary','system/fvSolution','-entry','solvers.'+field+'.solver','-value'],text=True,env={**os.environ,'PWD':tmp})
                if result.strip()!=expected:raise ValueError((source['run'],field,result))
        finally:os.chdir(HERE)

if __name__=='__main__':
    catalog=json.loads((HERE/'work/p4/catalog.json').read_text())
    for r in catalog:validate(r)
    print('Dictionaries verified',len(catalog))
