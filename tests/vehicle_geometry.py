"""Run with the scientific interpreter. Use only the licensed demo, no registered objects."""
import tempfile
from app.vehicle_shape import *
from app.spec import ROOT,DATA
from numpy.testing import assert_allclose

def main():
    root=ROOT/'model/Toyota_GR86_ZN8'
    params=decode(root/'spec.json')
    original=decode(DATA/'vehicles/gr86-zn8/geometry.json')
    src=root/'GR86.glb'
    points,faces=read(src)
    print('GLB',len(points),len(faces),flush=True)
    mesh=trimesh.Trimesh(points,faces,process=False)
    with tempfile.TemporaryDirectory() as tmp:
        p=Path(tmp)
        for fmt in ['obj','stl']:
            f=p/('demo.'+fmt)
            mesh.export(f)
            a,b=read(f)
            assert len(b)==len(faces)
            assert_allclose(np.ptp(points,axis=0),np.ptp(a,axis=0),rtol=1e-5)
            print(fmt,len(b),'PASS',flush=True)
        broken=p/'broken.glb'
        broken.write_bytes(b'bad input')
        try:read(broken)
        except ValueError:pass
        else:raise AssertionError('bad input accepted')
        try:orient(points,'+Y','-Y')
        except ValueError:pass
        else:raise AssertionError('parallel axes accepted')
        out=p/'shell'
        out.mkdir()
        opt=dict(params,**{k:float(v) for k,v in params.items() if k.endswith('_mm')})
        build(src,out,opt)
        copy=decode(out/'geometry.json')
        assert original['stl_sha256']==copy['stl_sha256']
        assert original['area_m2']==copy['area_m2']
        view=decode(out/'wall.json')
        assert view['meta']['preview'] and not view['lines'] and 'cp' not in view['wall']
        print('Rebuilt 5 STL hashes, frontal area, no fake pressure PASS')
if __name__=='__main__':main()