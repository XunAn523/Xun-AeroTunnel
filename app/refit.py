"""Isolated mechanical checks. Never publish a design, mesh or solver task."""
import json
import sys
import tempfile
from pathlib import Path
from app.spec import DATA, ROOT, BASE, decode, fitted_id, normalize

def validate(vid,parts,preview=False,export=None):
    from app import geometry,fit_geometry
    src=ROOT/'work/underbody' if vid=='cayman-987-2' else DATA/'vehicles'/vid
    g=decode(src/'geometry.json')
    with tempfile.TemporaryDirectory(prefix='xa-fit-') as temp:
        # This command runs in a dedicated scientific process, separate from the workbench.
        geometry.ASSEMBLIES=fit_geometry.ASSEMBLIES=Path(temp)
        if vid=='cayman-987-2':
            folder=geometry.assemble(parts)
        else:
            parent='geometry-'+g['stl_sha256']['body'][:14]
            folder=Path(temp)/fitted_id(vid,g['stl_sha256']['body'],parts,parent)
            fit_geometry.fit(src,folder,vid,parent,parts)
        checked=decode(folder/'checks.json')
        installed=decode(folder/'geometry.json')['variant']['mounts']
        extra={}
        if export:
            import shutil
            target=Path(export).resolve()
            if target.parent!=Path(tempfile.gettempdir()).resolve() or not target.name.startswith('xa-hybrid-'):
                raise ValueError('Invalid temporary assembly destination')
            for name in ('body.stl','geometry.json','checks.json'):
                shutil.copyfile(folder/name,target/name)
        if preview:
            import base64,trimesh
            extra['pieces']={}
            for key in parts:
                mesh=trimesh.load_mesh(folder/(key+'.stl'))
                extra['pieces'][key]=base64.b64encode(mesh.triangles.astype('<f4').tobytes()).decode()
            if 'custom_stl' in parts:extra['triangles']=extra['pieces']['custom_stl']
        return dict(**extra,valid=True,mounts=installed,checks=checked['parts'],
                    body=g['stl_sha256']['body'],result_body=checked['final_body'])

if __name__=='__main__':
    req=json.load(sys.stdin)
    try:
        result=validate(req['vehicle_id'],normalize(req['parts']),req.get('preview',False),req.get('export'))
    except ValueError as exc:
        result=dict(valid=False,error=str(exc)[:380])
    print(json.dumps(result,ensure_ascii=False,allow_nan=False))
