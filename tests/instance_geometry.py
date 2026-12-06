"""Isolated geometric regression. No registry writes or mesh/solver calls."""
import tempfile
from pathlib import Path
import trimesh
from app import stl_mount,refit
from app.spec import sha,normalize,DATA,ROOT,decode


def fixture(path,size):
    src=path/'new.stl'
    trimesh.creation.box(size).export(src)
    key=sha(src);src.rename(path/(key+'.stl'))
    return dict(artifact_id='file-'+'f'*32,sha256=key,units='mm',gap_mm=65)

def main():
    with tempfile.TemporaryDirectory() as tmp:
        stl_mount.DATA=Path(tmp)
        p=Path(tmp)/'custom-parts';p.mkdir()
        side=fixture(p,[460,65,70]);wing=fixture(p,[180,1100,36])
        for size in [(5.05,1.90,1.20),(4.35,1.88,1.65)]:
            shell=trimesh.creation.box(size);shell.apply_translation([0,0,.14+size[2]/2])
            parts=normalize({'custom_stl':dict(side,mount_zone='left'),'custom_stl__r':dict(side,mount_zone='right',mirror=True)})
            fitted=[trimesh.boolean.union(stl_mount.mount(shell,shell,part,{}),engine='manifold') for part in parts.values()]
            assert all(a.is_volume for a in fitted)
            assert abs(fitted[0].centroid[1]+fitted[1].centroid[1])<.001
            for ax,d,x in [('front',.6,-1.43),('rear',.72,1.26)]:
                from app.geometry import clearance
                tyre=trimesh.creation.box([d,.25,d]);tyre.apply_translation([x,.77,d/2])
                assert min(clearance(part,tyre) for part in fitted)>.1
            bad=normalize({'custom_stl':dict(side,anchor_mode='manual',anchor_mm=2890)})['custom_stl']
            try:stl_mount.mount(shell,shell,bad,{})
            except ValueError as exc:assert '安装区' in str(exc)
            else:raise AssertionError('Outside mount accepted')
            print('fixture',size,'mirror, axle clearance, invalid anchor OK',flush=True)
        for vid in ['cayman-987-2','gr86-zn8']:
            for title,cfg in [
              ('mirror',dict(custom_stl=dict(side,mount_zone='left'),custom_stl__b=dict(side,mount_zone='right',mirror=True))),
              ('mixed',dict(front_canard={},custom_stl=dict(wing,mount_zone='deck'),custom_stl__roof=dict(wing,mount_zone='roof'))),
              ('repeated',dict(front_canard={'side':'left'},front_canard__b={'side':'right'})),
              ('manual',dict(custom_stl=dict(wing,mount_zone='roof',connection='direct',anchor_mode='manual',anchor_mm=0)))]:
                r=refit.validate(vid,normalize(cfg),True)
                assert r['valid'] and set(r['checks'])==set(r['pieces'])==set(cfg)
                print(vid,title,'OK',flush=True)
            try:refit.validate(vid,normalize(dict(custom_stl=wing,custom_stl__b=wing)))
            except ValueError as exc:
                print(vid,'conflict',str(exc),flush=True)
                assert 'custom_stl__b' in str(exc) and '干涉' in str(exc)
            else:raise AssertionError('overlap accepted')
if __name__=='__main__':main()
