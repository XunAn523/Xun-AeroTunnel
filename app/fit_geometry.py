"""Fit installed parts to a sealed vehicle in the common rearward X, upward Z frame."""
from app.geometry import *
from app.mesh_preview import render
import re

def wing_mount(shell,q,info):
    low,high=shell.bounds
    rear=high[0];length=rear-low[0]
    x0=rear-np.clip(length*.082,.30,.44)
    radius=q['spacing_mm']*.0005
    delta=q['offset_mm']*.001
    if radius+.06>q['span_mm']*.0005:raise ValueError('INVALID_MOUNT 支架间距超出翼面')
    for inset in np.arange(0,.201,.025):
        station=x0-inset
        x=station+delta
        if x<.51*rear:break
        try:
            center=height(shell,x,0)
            pads=[[height(shell,x+t,y+sign*.02) for t in (-.036,0,.036) for sign in (-1,1)] for y in [-radius,radius]]
        except ValueError:continue
        if max(np.ptp(a) for a in pads)>.075 or abs(np.mean(pads[0])-np.mean(pads[1]))>.055:continue
        if max(abs(np.mean(p)-center) for p in pads)>.13:continue
        if center+q['height_mm']*.001>1.88:raise ValueError('INVALID_MOUNT 尾翼超出风洞当前可用高度')
        info['deck_x_m']=float(station)
        info['rear_setback_m']=float(rear-x)
        result=wing(shell,q,info,float(station))
        # Test the underside over the entire span independently from the two mounting struts.
        slab=result[0]
        xs=np.linspace(slab.bounds[0,0]+.01,slab.bounds[1,0]-.01,8)
        pts=np.array([[xi,y,2.] for xi in xs for y in np.linspace(-info['span_m']*.48,info['span_m']*.48,11)])
        down=np.tile([0.,0.,-1.],(len(pts),1))
        v,i,_=shell.ray.intersects_location(pts,down)
        if not len(i):continue
        gap=slab.bounds[0,2]-v[:,2].max()
        if gap<.09:raise ValueError('INVALID_MOUNT 尾翼距车身太近，请提高安装高度')
        info['min_pad_gap_m']=float(gap)
        return result
    raise ValueError('INVALID_MOUNT 尾部缺少两个连续的安装面，请调整支架间距或尾翼位置')

def canard_mount(shell,q,info):
    low,high=shell.bounds
    x=low[0]+.078*(high[0]-low[0])+(q.get('position_x_mm',-1891)+1891)*.001
    info.update(test_points=[],station_x_m=float(x))
    slope=tan(radians(q['angle_deg']));c=q['chord_mm']*.001
    pieces=[]
    for sign in {'both':[-1,1],'left':[-1],'right':[1]}[q['side']]:
        for level in range(q['count']):
            z=q['height_mm']*.001+level*.134
            samples=np.array([[x+t,sign*1.45,z+t*slope] for t in (-c*.4,0,c*.4)])
            pts,ids,_=shell.ray.intersects_location(samples,np.tile([0,-sign,0],(3,1)))
            if len(np.unique(ids))!=3:raise ValueError('INVALID_MOUNT 前杠表面缺失，请调整风刃位置')
            ys=[np.max(pts[ids==i,1]*sign) for i in range(3)]
            if min(ys)<.25 or np.ptp(ys)>.32:raise ValueError('INVALID_MOUNT 前杠曲率过大')
            outer=ys[1]+q['extension_mm']*.001
            mid=ys[1]-.21
            section=[(-.5,-.015),(-.39,-.027),(.33,-.025),(.5,-.017),(.5,.017),(-.39,.025),(-.5,.015)]
            part=prism([(x+t*c,z+t*c*slope+dz) for t,dz in section],mid,outer)
            part.vertices[:,1]+=(part.vertices[:,0]-x)*np.clip((ys[-1]-ys[0])/(.8*c),-.9,.9)
            if sign<0:part.apply_scale([1,-1,1])
            info['test_points'].append([float(x),float(sign*(outer-.036)),z])
            pieces.append(part)
    return pieces

def fit(src,target,vid,base,parts):
    g=decode(src/'geometry.json')
    h=g['stl_sha256']['body']
    if target.name!=fitted_id(vid,h,parts,base):raise ValueError('ID_MISMATCH')
    if (target/'geometry.json').exists():
        old=decode(target/'geometry.json')
        if old['variant']['parameters']!=parts or old['variant']['original_body']!=h:raise ValueError('STALE_PART')
        check=decode(target/'checks.json')
        for k,v in {**old['stl_sha256'],**{k:check['parts'][k]['stl_sha256'] for k in parts}}.items():
            if sha(target/(k+'.stl'))!=v:raise ValueError('STALE_PART '+k)
        render(target,None)
        return
    for k,v in g['stl_sha256'].items():
        if sha(src/(k+'.stl'))!=v:raise ValueError('STALE_GEOMETRY')
    shell=trimesh.load_mesh(src/'body.stl')
    body=shell.copy()
    meta=dict(assembly_id=target.name,parameters=parts,version=FIT_VERSION,baseline=base,vehicle_id=vid,original_body=h,mounts={})
    with tempfile.TemporaryDirectory(dir=ASSEMBLIES) as temp:
        out=Path(temp)/'geometry';out.mkdir()
        for k,q in parts.items():
            info=meta['mounts'][k]={}
            if k=='rear_wing':items=wing_mount(shell,q,info)
            elif k=='front_canard':items=canard_mount(shell,q,info)
            elif k=='rear_diffuser':
                end=float(shell.bounds[1,0]-.058)
                start=end-q['length_mm']*.001
                y=np.linspace(-q['width_mm']*.00041,q['width_mm']*.00041,9)
                v,idx,_=shell.ray.intersects_location([[start,t,0] for t in y],np.tile([0,0,1.],(len(y),1)))
                if len(np.unique(idx))!=len(y):raise ValueError('INVALID_MOUNT 扩散器入口超出底板')
                entry=float(max(.16,np.median([v[idx==i,2].min() for i in range(len(y))])+.018))
                if entry>.32:raise ValueError('INVALID_MOUNT 扩散器入口过高')
                info['entry_z']=entry
                body,items=diffuser(body,q,info,end,entry,end+.16)
            piece=trimesh.boolean.union(items,engine='manifold')
            piece.export(out/(k+'.stl'))
            body=trimesh.boolean.union([body,piece],engine='manifold')
            if k=='rear_diffuser' and body.is_volume and body.body_count>1:
                shells=body.split(only_watertight=False)
                exterior=[s for s in shells if s.volume>0]
                if len(exterior)==1 and all(s.is_watertight for s in shells):
                    # Closed inner cavities have reversed orientation and no freestream path.
                    info['sealed_voids']=len(shells)-1
                    body=exterior[0]
            if not body.is_volume or body.body_count!=1:raise ValueError('INVALID_MOUNT '+k+' 与车身未连通，请调整位置或尺寸')
        body.export(out/'body.stl')
        for k in g['wheels']:shutil.copyfile(src/(k+'.stl'),out/(k+'.stl'))
        b=trimesh.load_mesh(out/'body.stl')
        if not b.is_volume or b.body_count!=1 or not b.is_watertight:raise ValueError('INVALID_SOLID')
        g.update(variant=meta,body_bounds_m=b.bounds.tolist(),body_volume_m3=float(b.volume))
        g['actual_m'].update(length=float(b.extents[0]),height=float(b.bounds[1,2]),clearance=float(b.bounds[0,2]))
        g['stl_sha256']['body']=sha(out/'body.stl')
        if g['stl_sha256']['body']==h:raise ValueError('BASE_GEOMETRY_REUSED')
        inspect_assembly(out,g)
        encode(out/'geometry.json',g)
        render(out,None)
        out.rename(target)

if __name__=='__main__':
    vid,base=sys.argv[1:]
    if not re.fullmatch('gr86-zn8|car-[a-f0-9]{18}',vid) or not re.fullmatch('(?:flow-[a-z0-9-]{6,40}|geometry-[a-f0-9]{14})',base):raise ValueError('Invalid vehicle or baseline')
    parts=normalize(json.load(sys.stdin))
    src=DATA/'vehicles'/vid
    aid=fitted_id(vid,decode(src/'geometry.json')['stl_sha256']['body'],parts,base)
    fit(src,ASSEMBLIES/aid,vid,base,parts)
    print(aid)
