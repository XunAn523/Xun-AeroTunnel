"""Scientific interpreter. Mislabel an isolated copy of the real base wall as a wing to test the stop gate."""
from app.spec import *
from app.check_mesh import audit
from app.geometry import assemble
from pathlib import Path
import tempfile,zipfile,shutil
def run():
    wing=assemble(WING);g=decode(wing/'geometry.json')
    evidence=decode(wing/'checks.json')
    assert evidence['final_body']==sha(wing/'body.stl')
    assert evidence['parts']['rear_wing']['watertight']
    assert len(g['variant']['mounts']['rear_wing']['anchors'])==2
    assert g['variant']['mounts']['rear_wing']['span_m']==1.4
    unchanged=sha(ROOT/'work/underbody/body.stl')
    assert unchanged==BODY
    with tempfile.TemporaryDirectory() as d:
        folder=Path(d)
        shutil.copyfile(wing/'geometry.json',folder/'geometry.json')
        mesh=folder/'constant/polyMesh';mesh.mkdir(parents=True)
        with zipfile.ZipFile(RESULTS/BASE/'case.zip') as z:
            for n in ('boundary','points','faces'):
                (mesh/n).write_bytes(z.read('cayman/constant/polyMesh/'+n))
        try:audit(folder)
        except ValueError as e:
            print('Expected rejection',e)
            assert str(e).startswith('PART_UNRESOLVED') and 'X=' in str(e)
            assert not (folder/'part_checks.json').exists()
        else:raise AssertionError('A wing must not be detected on the original mesh')
    assert sha(ROOT/'work/underbody/body.stl')==unchanged
    print('PASS geometry negative control')
if __name__=='__main__':run()