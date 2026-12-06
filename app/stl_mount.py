"""Validated local STL solid and repeatable surface mounting in the shared vehicle frame."""
import json,sys,struct
from pathlib import Path
import numpy as np
import trimesh
from app.spec import DATA,sha

def load(path):
    raw=path.read_bytes()
    binary=len(raw)>=84 and 84+50*struct.unpack_from('<I',raw,80)[0]==len(raw)
    if not binary and not raw.lstrip().lower().startswith(b'solid'):raise ValueError('STL 文件头或三角面数量错误')
    if len(raw)>12*1024**2 or (binary and (len(raw)-84)//50>100000):raise ValueError('最多 10 万三角面、12 MiB')
    try:
        mesh=trimesh.load_mesh(path,file_type='stl',process=False)
        if not 4<=len(mesh.faces)<=100000 or not np.isfinite(mesh.vertices).all():raise ValueError()
        mesh.merge_vertices()
        if not mesh.nondegenerate_faces().all() or not mesh.unique_faces().all():raise ValueError()
    except Exception as exc:raise ValueError('无效 STL，检查退化、重复面、坐标和面数') from exc
    if not mesh.is_watertight or mesh.body_count!=1:raise ValueError('仅支持单一封闭实体，请封孔并合并独立壳体')
    mesh.fix_normals()
    if not mesh.is_volume:raise ValueError('无法确定 STL 的封闭体积')
    return mesh

def axis(label):
    return np.eye(3)['XYZ'.index(label[1])]*(1 if label[0]=='+' else -1)

def hit(mesh,at,dim,sign):
    origin=np.array(at);origin[dim]=sign*4.
    coords,_,_=mesh.ray.intersects_location([origin],[-sign*np.eye(3)[dim]])
    if len(coords)<2:return None
    return float((coords[:,dim]*sign).max()*sign)

def mount(shell,body,q,info):
    from app.geometry import box
    path=DATA/'custom-parts'/(q['sha256']+'.stl')
    if not path.exists() or sha(path)!=q['sha256']:raise ValueError('自定义零件缺失或校验不符')
    part=load(path)
    scale={'m':1.,'mm':.001,'cm':.01,'in':.0254}[q['units']]*q['scale_pct']/100
    x,z=axis(q['downstream']),axis(q['up'])
    rot=np.array([x,np.cross(z,x),z])
    pose=trimesh.transformations.rotation_matrix(np.deg2rad(-q['angle_deg']),[0,1,0])
    pose[:3,:3]=pose[:3,:3]@rot*scale
    for key,direction in [('roll_deg',[1,0,0]),('yaw_deg',[0,0,1])]:
        if q.get(key):pose=trimesh.transformations.rotation_matrix(np.deg2rad(q[key]),direction)@pose
    if q.get('mirror'):pose[1]*=-1
    part.apply_transform(pose)
    center_source=part.bounds.mean(axis=0)
    part.apply_translation(-center_source)
    if part.extents.min()<.003 or part.extents.max()>2.45:raise ValueError('零件外形应在 3–2450 mm 范围内，请检查单位与方向')
    zone=q['mount_zone'];top=zone in ('deck','roof')
    side=zone in ('left','right')
    dim=2 if top else 1 if side else 0
    along=0 if top or side else 2
    sign=-1 if zone in ('front','left') else 1
    connection=q.get('connection','auto')
    manual=q.get('anchor_mode')=='manual'
    lo,hi=shell.bounds
    off=q['offset_mm']/1000
    home={'deck':hi[0]-np.clip(shell.extents[0]*.085,.30,.5),'roof':(hi[0]+lo[0])*.5,
          'front':np.clip(hi[2]*.27,.28,.5),'rear':np.clip(hi[2]*.32,.30,.62),
          'left':(hi[0]+lo[0])*.5,'right':(hi[0]+lo[0])*.5}[zone]+off
    if manual:home=q.get('anchor_mm',0)*.001
    mid=q['lateral_mm']/1000
    # Search real intersections on both parts. Each strut must penetrate both solids.
    for step in ([0] if manual else [0,-.025,.025,-.05,.05,-.10,.10]):
        for fraction in ([.24,.16,.09] if part.extents[0 if side else 1]>.22 else [0.]):
            posts=[]
            for y in ([-1,1] if fraction else [0]):
                local=np.zeros(3)
                axis_index=0 if side else 1
                local[axis_index]=y*fraction*part.extents[axis_index]
                face=hit(part,local,dim,-sign)
                if face is None:break
                at=local.copy();at[along]+=home+step
                if side:at[2]=.35+mid
                else:at[1]+=mid
                seat=hit(shell,at,dim,sign)
                if seat is None:break
                at[dim]=seat
                if top and seat<.45:break
                if not top and abs(seat-(lo[dim] if sign<0 else hi[dim]))>.32:break
                posts.append((at,face))
            if len(posts)==(2 if fraction else 1) and np.ptp([a[dim] for a,f in posts])<.12:break
            posts=[]
        if posts:break
    if not posts:raise ValueError('安装区没有连续的连接位置，请调整轴向或偏移')
    origin=np.zeros(3);origin[along]=home+step
    if side:origin[2]=.35+mid
    else:origin[1]=mid
    origin[dim]=sign*(max(sign*a[dim] for a,f in posts)+q['gap_mm']/1000+part.extents[dim]/2)
    if connection!='auto':
        origin[dim]=sign*(max(sign*(a[dim]-face) for a,face in posts)-.008)
    part.apply_translation(origin)
    low,high=part.bounds
    if low[2]<.1 or high[2]>1.95 or abs(part.bounds[:,0]).max()>3.1 or abs(part.bounds[:,1]).max()>1.45:
        raise ValueError('零件超过风洞安装范围或离地不足 100 mm，检查方向和高度')
    def overlap(a,b):
        return trimesh.boolean.intersection([a,b],engine='manifold').volume>1e-10
    if connection=='auto' and overlap(shell,part):raise ValueError('自定义实体与原车干涉，请增大间隙或移动安装点')
    if connection!='auto':
        vol=trimesh.boolean.intersection([shell,part],engine='manifold').volume
        if vol<=1e-10 or vol>=part.volume*.5:raise ValueError('直接连接处悬空或嵌入过深，请调整安装点')
    items=[part];anchors=[]
    for seat,face in posts:
        if connection!='auto':
            anchors.append(seat.tolist());continue
        end=origin[dim]+face
        ext=np.minimum([.052,.032,.04],part.extents*.45)
        ext[dim]=abs(end-seat[dim])+.020
        center=seat.copy();center[dim]=(end+seat[dim])/2
        post=box(ext,center)
        if not overlap(post,shell) or not overlap(post,part):raise ValueError('支架未连接车身和 STL')
        items.append(post);anchors.append(seat.tolist())
    points=part.triangles_center
    witness=points[np.linspace(0,len(points)-1,min(80,len(points)),dtype=int)]
    bounds=np.stack([m.bounds for m in items])
    pose[:3,3]=origin-center_source
    info.update(connection=connection,source_to_world=pose.tolist(),anchors=anchors,origin_m=origin.tolist(),source_sha256=q['sha256'],zone=zone,
                bounds_m=[bounds[:,0].min(axis=0).tolist(),bounds[:,1].max(axis=0).tolist()],
                test_points=witness.tolist(),axes=rot.tolist(),scale=scale,search_offset_m=step)
    return items

if __name__=='__main__':
    solid=load(Path(sys.argv[1]))
    print(json.dumps(dict(triangles=len(solid.faces),extents=solid.extents.tolist(),watertight=True)))
