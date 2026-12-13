"""Exercise the production geometry branch using temporary solids only."""
import json,sys,tempfile
from pathlib import Path
from app import stl_mount,refit
from app.spec import sha,ASSEMBLIES,normalize
import trimesh
def check(raw,units,vehicles,zones):
    with tempfile.TemporaryDirectory() as tmp:
        stl_mount.DATA=Path(tmp)
        p=Path(tmp)/'custom-parts';p.mkdir()
        sample=p/'input.stl';sample.write_bytes(raw)
        h=sha(sample);sample.rename(p/(h+'.stl'))
        for vid in vehicles:
            for zone in zones:
                params=dict(artifact_id='file-'+'a'*32,sha256=h,units=units,mount_zone=zone,gap_mm=75 if units=='m' else 110)
                parts=normalize(dict(custom_stl=params,**({'front_canard':{}} if zone=='deck' else {})))
                r=refit.validate(vid,parts,True)
                assert r['valid'] and r['checks']['custom_stl']['watertight'] and r['triangles']
                print(vid,zone,len(r['triangles']),r['mounts']['custom_stl']['anchors'],flush=True)
                if '--export' in sys.argv:
                    folder=Path('work/p101112');folder.mkdir(exist_ok=True,parents=True)
                    (folder/(vid+'-'+zone+'.json')).write_text(json.dumps(r))
if __name__=='__main__':
    cars=['cayman-987-2','gr86-zn8']
    check((ASSEMBLIES/'asm-1113a079becd7725/rear_wing.stl').read_bytes(),'m',cars,['deck'])
    check(trimesh.creation.box([160,1120,36]).export(file_type='stl'),'mm',cars,['deck','roof','front','rear'])
