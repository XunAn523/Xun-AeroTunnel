"""Fit the UI's elongated, unregistered car in a process-local temporary directory."""
import sys,tempfile,json
from pathlib import Path
import trimesh
from app import refit
from app.spec import normalize,DATA,decode,encode,sha

def preview(parts):
    src=DATA/'vehicles/gr86-zn8'
    vid='car-100000000000000001'
    with tempfile.TemporaryDirectory(prefix='xa-long-') as tmp:
        refit.DATA=Path(tmp)
        dest=refit.DATA/'vehicles'/vid
        dest.mkdir(parents=True)
        g=decode(src/'geometry.json')
        for k in g['stl_sha256']:
            m=trimesh.load_mesh(src/(k+'.stl'))
            if k=='body':
                m.apply_scale([1.11,1,1]);g['body_bounds_m']=m.bounds.tolist()
            else:
                x=g['wheels'][k]['center_m'][0]
                m.apply_translation([.11*x,0,0]);g['wheels'][k]['center_m'][0]*=1.11
            file=dest/(k+'.stl');m.export(file);g['stl_sha256'][k]=sha(file)
        g['wheelbase_m']*=1.11
        g['actual_m']['length']*=1.11
        encode(dest/'geometry.json',g)
        return refit.validate(vid,normalize(parts),True)

if __name__=='__main__':
    print(json.dumps(preview(json.load(sys.stdin)),allow_nan=False))
