"""Scientific Python integration test. Each assembly is built in an isolated temporary directory."""
from itertools import combinations
from pathlib import Path
import tempfile
from app.spec import ASSEMBLIES,DATA,TEMPLATES,decode,normalize,fitted_id,sha
from app.fit_geometry import fit

def check():
    vehicle='gr86-zn8'
    baseline='flow-gr86-001'
    src=DATA/'vehicles'/vehicle
    original=decode(src/'geometry.json')
    h=original['stl_sha256']['body']
    ids=set()
    with tempfile.TemporaryDirectory(dir=ASSEMBLIES) as scratch:
        for n in range(1,4):
            for group in combinations([k for k in TEMPLATES if k!='custom_stl'],n):
                params=normalize({key:{} for key in group})
                key=fitted_id(vehicle,h,params,baseline)
                assert key not in ids
                ids.add(key)
                target=Path(scratch)/key
                fit(src,target,vehicle,baseline,params)
                g=decode(target/'geometry.json')
                assert g['stl_sha256']['body']!=h and g['variant']['original_body']==h
                assert g['area_m2']==original['area_m2']
                assert g['wheelbase_m']==original['wheelbase_m']
                assert set(g['variant']['mounts'])==set(group)
                assert (target/'wall.json').is_file()
                for wheel in original['wheels']:
                    assert sha(target/(wheel+'.stl'))==original['stl_sha256'][wheel]
                checks=decode(target/'checks.json')['parts']
                for name in group:
                    item=checks[name]
                    assert item['watertight'] and item['ground_clearance_m']>=.10
                    assert min(item['wheel_aabb_lower_bound_m'].values())>=.01
                if 'rear_wing' in group:
                    w=g['variant']['mounts']['rear_wing']
                    assert w['min_pad_gap_m']>=.09 and len(w['anchors'])==2
                    assert abs(w['anchors'][0][1]+w['anchors'][1][1])<1e-8
                print('PASS',key,','.join(group),flush=True)
    assert len(ids)==7 and sha(src/'body.stl')==h

if __name__=='__main__':check()
