"""Pack unsolved geometry without any pressure or flow data."""
from app.spec import *
import base64,sys,re
import numpy as np
def to64(a,dt):
    return base64.b64encode(np.asarray(a,dtype=dt).tobytes()).decode()
def render(target,mesh):
    if (target/'wall.json').is_file() and (mesh or (target/'outline.v1').exists()):return
    outline=[]
    if mesh:
        from app.check_mesh import wall
        src=Path(r'\\wsl.localhost\AeroUbuntu\home\aero\aero-runs')/mesh
        p,t,e=wall(src/'constant/polyMesh')
        label='建网完成 · 车身壁面'
    else:
        import trimesh
        g=trimesh.util.concatenate([trimesh.load_mesh(target/(name+'.stl')) for name in ['body','fl','fr','rl','rr']])
        p,t,e=g.vertices,g.faces,g.edges_unique
        spec=decode(target/'geometry.json')
        for k in spec.get('variant',{}).get('parameters',{}):
            added=trimesh.load_mesh(target/(k+'.stl'))
            feature=added.face_adjacency_edges[added.face_adjacency_angles>.145]
            outline.extend(added.vertices[feature].round(5).tolist())
        label='橙色虚线为新增件 · 待建网' if 'variant' in spec else '封闭车身与四轮 · 待建网'
    target.mkdir(exist_ok=True,parents=True)
    wallobj=dict(x=to64(np.rint(p*10000),'<i2'),i=to64(t,'<u4'),edges=to64(e,'<u4'))
    dest=target/'preview.tmp'
    encode(dest,dict(wall=wallobj,lines=[],low=[],meta=dict(preview=label,wall_faces=len(t),outline=outline)))
    dest.replace(target/'wall.json')
    if not mesh:(target/'outline.v1').touch()
if __name__=='__main__':
    tag=sys.argv[1]
    if re.fullmatch('cayman-[a-z0-9_]{8}',tag):render(DATA/'mesh'/tag,tag)
    elif re.fullmatch('asm-[0-9a-f]{16}',tag):render(ASSEMBLIES/tag,None)
    else:raise ValueError('Invalid ID')
