"""Read the published catalog without creating a study or job. Run under .venv-v2."""
import json,sys
from pathlib import Path
from app import store,fleet,results

def catalog():
    output=[]
    with store.sql() as c:
        for r in fleet.directory():
            tag=r['run_id']
            if r['steps']!=1000:raise ValueError('Need complete step 1000 field: '+tag)
            p=results.path(tag)/'case.zip'
            check=c.execute("select a.sha from run_file f join artifact a on a.id=f.artifact_id where f.run_id=%s and f.role='case.zip'",(tag,)).fetchone()
            if not p.is_file() or not check:raise ValueError(tag)
            output.append(dict(run=tag,vehicle=r['vehicle_id'],model=r['vehicle'],kmh=r['speed_kmh'],quality=r['quality'],
                parts=sorted(r['parameters']),wheelbase=r['wheelbase_m'],area=r['area_m2'],rho=r['density_kg_m3'],yaw=r['yaw_deg'],
                archive=p.relative_to(store.ROOT).as_posix(),sha=check[0]))
    return output

if __name__=='__main__':
    Path(sys.argv[1]).write_text(json.dumps(catalog(),indent=2),encoding='utf8')
