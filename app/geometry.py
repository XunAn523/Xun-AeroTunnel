"""Run in the local scientific Python environment. No model code is executed."""
import sys,shutil,os,tempfile
from app.spec import *
import numpy as np
import trimesh
from math import radians,cos,sin,tan
src=ROOT/'work/underbody'
def prism(xz,y0,y1):
    # Closed section lofted along Y. x is strictly increasing along the lower skin.
    pts=np.array([[x,y,z] for y in [y0,y1] for x,z in xz])
    n=len(xz);faces=[]
    for i in range(n):
        j=(i+1)%n
        faces.extend([[i,j,i+n],[i+n,j,j+n]])
    # Ear clipping for nonconvex sections.
    import manifold3d
    tris=manifold3d.triangulate([np.array(xz,dtype=float)])
    faces.extend(tris.tolist());faces.extend((tris+n).tolist())
    m=trimesh.Trimesh(pts,faces)
    m.fix_normals()
    if not m.is_volume:raise ValueError('截面未形成实体')
    return m
def box(ext,at):return trimesh.creation.box(ext).apply_translation(at)
def height(body,x,y):
    p,_,_=body.ray.intersects_location([[x,y,2]],[[0,0,-1]])
    if not len(p):raise ValueError('安装点未命中原车')
    return float(p[:,2].max())
def wing(body,q,meta,station=1.77):
    c=q['chord_mm']/1000; span=q['span_mm']/1000; a=radians(q['geometric_angle_deg'])
    xc=station+q['offset_mm']/1000;zc=height(body,xc,0)+q['height_mm']/1000
    sections=TEMPLATES['rear_wing']['profile']
    def rot(t,u):
        return [xc+c*((t-.25)*cos(a)-u*sin(a)),zc+c*((t-.25)*sin(a)+u*cos(a))]
    xz=[rot(t,l) for t,l,h in sections]+[rot(t,h) for t,l,h in sections[:0:-1]]
    result=[prism(xz,-span/2,span/2)]
    anchors=[]
    for sign in [-1,1]:
        y=sign*q['spacing_mm']/2000;z=height(body,xc,y)
        anchors.append([xc,y,z])
        result.append(box([.098,.064,zc-z+.05],[xc+.008,y,(zc+z-.05)/2]))
        if q['endplates']:
            result.append(box([c+.038,.042,.165],[xc+c*.244,sign*(span/2-.021),zc+c*.24*sin(a)]))
    meta.update(anchors=anchors,quarter_chord_m=[xc,0,zc],span_m=span)
    return result
def canards(body,q,info):
    # Root intersects the bumper. Tips sweep outwards along X to follow both corners.
    info['test_points']=[];out=[]
    sides={'both':[1,-1],'left':[-1],'right':[1]}[q['side']]
    mid=q.get('position_x_mm',-1891)/1000;z0=q['height_mm']/1000;c=q['chord_mm']/1000
    slope=tan(radians(q['angle_deg']))
    for side in sides:
        for n in range(q['count']):
            z=z0+n*.134
            profile=TEMPLATES['front_canard']['profile']
            m=prism([(mid+t*c,z+t*c*slope+dz) for t,dz in profile],.45,.74+q['extension_mm']/1000)
            m.vertices[:,1]+=(m.vertices[:,0]-mid)*.606
            if side<0:m.apply_scale([1,-1,1])
            out.append(m)
            info['test_points'].append([mid,side*(.74+q['extension_mm']/1000-.036),z])
    return out
def diffuser(body,q,info,exit_x=2.06,entry_z=.2,cut_end=2.22):
    x1=exit_x;x0=x1-q['length_mm']/1000;r=q['width_mm']/2000
    slope=tan(radians(q['angle_deg']));z0=entry_z
    z=lambda x:z0+(x-x0)*slope
    # Remove any original material obstructing the new ramp up to the open rear edge.
    cutter=prism([(x0,.09),(cut_end,.09),(cut_end,z(cut_end)),(x0,z0)],-r,r)
    trimmed=trimesh.boolean.difference([body,cutter],engine='manifold')
    ramp=prism([(x0,z0),(x1,z(x1)),(x1,z(x1)+.142),(x0,z0+.142)],-r,r)
    items=[ramp];fins=[]
    for fy in np.linspace(-r,r,q['fins']+2)[1:-1]:
        a=x0+.06;b=x1-.02
        items.append(prism([(a,z(a)-.053),(b,z(b)-.053),(b,z(b)+.04),(a,z(a)+.04)],fy-.022,fy+.022))
        fins.append(float(fy))
    info.update(ramp_x=[x0,x1],sample_y=-r+r/(q['fins']+1),fin_y=fins,
        expected=[z(t) for t in np.linspace(x0+.035,x1-.045,6)],exit_m=z(x1))
    return trimmed,items
def clearance(part,wheel):
    a,b=part.bounds;u,v=wheel.bounds
    return float(np.linalg.norm(np.maximum(np.maximum(a-v,u-b),0)))
def inspect_assembly(folder,meta):
    record={'assembly_id':meta['variant']['assembly_id'],'source_body':meta['variant']['original_body'],
        'frame':'m, right-handed X downstream Z up','parts':{},'final_body':meta['stl_sha256']['body']}
    wheels={k:trimesh.load_mesh(folder/(k+'.stl')) for k in meta['wheels']}
    for k,q in meta['variant']['parameters'].items():
        f=folder/(k+'.stl');part=trimesh.load_mesh(f)
        if not part.is_volume or not part.is_watertight or not part.nondegenerate_faces().all():
            raise ValueError('INVALID_SOLID '+k+' 表面未封闭或存在退化面，请修改尺寸')
        gaps={w:clearance(part,m) for w,m in wheels.items()}
        if min(gaps.values())<TEMPLATES[k]['wheel_clearance_mm']*.001:raise ValueError('WHEEL_CLEARANCE '+k+' 距 '+min(gaps,key=gaps.get)+' 轮胎包围盒不足 10 mm，请调整安装位置')
        ground=float(part.bounds[0,2])
        if ground<TEMPLATES[k]['ground_clearance_mm']*.001:raise ValueError(f'GROUND_CLEARANCE {k} Z={ground:.4f} m，离地不足 100 mm，请提高安装高度')
        mount=meta['variant']['mounts'][k]
        x,y,z=part.bounds.mean(axis=0)
        if template_key(k)=='rear_wing':x,y,z=mount['quarter_chord_m']
        if template_key(k)=='rear_diffuser':x,y,z=mount['ramp_x'][0],0,mount.get('entry_z',.2)
        rotation=np.eye(4)
        if template_key(k)=='rear_wing':
            a=radians(q['geometric_angle_deg'])
            rotation[:3,:3]=[[cos(a),0,-sin(a)],[0,1,0],[sin(a),0,cos(a)]]
        rotation[:3,3]=[x,y,z]
        if template_key(k)=='custom_stl':
            rotation=np.asarray(mount['source_to_world']).copy()
            rotation[:3,:3]/=mount['scale']
            rotation[:3,3]=mount['origin_m']
        record['parts'][k]=dict(wheel_aabb_lower_bound_m=gaps,ground_clearance_m=ground,watertight=True,
            bounds_m=part.bounds.tolist(),mount_frame=rotation.tolist(),stl_sha256=sha(f),
            boolean=['subtract_ramp_cutter','union'] if k=='rear_diffuser' else ['union'])
    if 'vehicle_id' in meta['variant']:
        record.update(vehicle_id=meta['variant']['vehicle_id'],version=meta['variant']['version'])
    encode(folder/'checks.json',record)
def build_part(name,shell,body,q,info,adaptive):
    builder=TEMPLATES[name]['builder']
    if builder=='stl':
        from app.stl_mount import mount
        return body,mount(shell,body,q,info)
    if adaptive:
        from app.fit_geometry import wing_mount,canard_mount,diffuser_mount
        if builder=='diffuser':return diffuser_mount(shell,body,q,info)
        fn={'wing':wing_mount,'canards':canard_mount}.get(builder)
    else:
        if builder=='diffuser':return diffuser(body,q,info)
        fn={'wing':wing,'canards':canards}.get(builder)
    if not fn:raise ValueError('未注册的零件几何 '+builder)
    return body,fn(shell,q,info)

def build_instance(name,shell,body,q,info,adaptive,installed):
    try:
        if template_key(name)=='rear_diffuser' and any(template_key(k)=='rear_diffuser' for k in installed):
            raise ValueError('同一底板切削区域已有扩散器')
        body,items=build_part(name,shell,body,q,info,adaptive)
        piece=trimesh.boolean.union(items,engine='manifold')
        for key,other in installed.items():
            if np.any(piece.bounds[0]>=other.bounds[1]) or np.any(piece.bounds[1]<=other.bounds[0]):continue
            if trimesh.boolean.intersection([piece,other],engine='manifold').volume>1.e-9:
                raise ValueError('与 '+key+' 实体发生干涉，请调整安装点')
        installed[name]=piece
        return body,piece
    except ValueError as e:raise ValueError(name+' · '+str(e)) from e

def assemble(parts):
    parts=normalize(parts);target=ASSEMBLIES/assembly_id(parts)
    if (target/'geometry.json').is_file():
        s=decode(target/'geometry.json')
        if s['variant']['parameters']!=parts or any(sha(target/(k+'.stl'))!=h for k,h in s['stl_sha256'].items()):raise ValueError('装配文件校验失败')
        if not (target/'checks.json').exists():inspect_assembly(target,s)
        evidence=decode(target/'checks.json')
        if evidence['final_body']!=s['stl_sha256']['body'] or any(sha(target/(k+'.stl'))!=evidence['parts'][k]['stl_sha256'] for k in parts):
            raise ValueError('STALE_PART 修改过的零件不能用于试算')
        return target
    ASSEMBLIES.mkdir(exist_ok=True,parents=True)
    tmp=Path(tempfile.mkdtemp(dir=ASSEMBLIES))
    spec=decode(src/'geometry.json')
    if sha(src/'body.stl')!=BODY:raise ValueError('原车哈希变化')
    body=trimesh.load_mesh(src/'body.stl')
    original=body.copy() if extended(parts) else body
    installed={}
    meta={'parameters':parts,'version':VERSION,'assembly_id':target.name,'baseline':BASE,'original_body':BODY,'mounts':{}}
    for name,q in parts.items():
        loc=meta['mounts'][name]={}
        body,piece=build_instance(name,original if extended(parts) else body,body,q,loc,False,installed)
        piece.export(tmp/(name+'.stl'))
        body=trimesh.boolean.union([body,piece],engine='manifold')
        if not body.is_volume or body.body_count!=1:raise ValueError('INVALID_MOUNT '+name+' 安装区未连接或未封闭，请恢复预设高度和位置')
    if parts:body.export(tmp/'body.stl')
    else:shutil.copyfile(src/'body.stl',tmp/'body.stl')
    checked=trimesh.load_mesh(tmp/'body.stl')
    if not checked.is_volume or checked.body_count!=1:raise ValueError('导出未封闭')
    for k in spec['wheels']:
        shutil.copyfile(src/(k+'.stl'),tmp/(k+'.stl'))
    shutil.copyfile(src/'height_checks.csv',tmp/'height_checks.csv')
    spec.update(variant=meta,body_bounds_m=checked.bounds.tolist(),body_volume_m3=checked.volume,notes='Modified sealed body, rolling wheels. Fixed Cayman reference area for coefficient comparison.')
    spec['stl_sha256']['body']=sha(tmp/'body.stl')
    spec['actual_m'].update(length=checked.extents[0],height=checked.bounds[1,2],clearance=checked.bounds[0,2])
    inspect_assembly(tmp,spec)
    encode(tmp/'geometry.json',spec)
    try:tmp.rename(target)
    except FileExistsError:
        if not (target/'geometry.json').is_file():raise
    return target
if __name__=='__main__':
    print(assemble(json.loads(sys.stdin.read())))
