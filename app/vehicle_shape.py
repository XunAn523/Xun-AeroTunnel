"""Convert a self-contained source into a separate closed road-car CFD shell."""
from app.spec import ROOT,DATA,sha,encode,decode
import sys,io,struct,json,math,re,os
from pathlib import Path
import numpy as np
import trimesh
from scipy import ndimage as nd
from skimage.measure import marching_cubes
from tools.cayman_geometry import sample,tyre,raster,views
P=.008
def read(path):
    raw=path.read_bytes()
    fmt=path.suffix.lower()[1:]
    if fmt=='glb':
        if len(raw)<32 or raw[:4]!=b'glTF' or struct.unpack_from('<II',raw,4)!=(2,len(raw)) or raw[16:20]!=b'JSON':raise ValueError('GLB 2.0 文件头无效')
        n=struct.unpack_from('<I',raw,12)[0]
        if n>12000000:raise ValueError('GLB 描述过长')
        meta=json.loads(raw[20:20+n])
        if any('uri' in x for k in ['buffers','images'] for x in meta.get(k,[])) or len(meta['buffers'])!=1:raise ValueError('请导出单文件 GLB，移除外部依赖')
        if meta.get('extensionsRequired') or len(meta.get('nodes',[]))>2500:raise ValueError('请导出未压缩 GLB')
        if sum(x['count'] for x in meta['accessors'])>18000000:raise ValueError('请先简化源模型')
    elif fmt=='obj':
        raw=b'\n'.join(x for x in raw.splitlines() if x.lstrip().startswith((b'v ',b'f ',b'vn ',b'vt ')))
    elif fmt!='stl':raise ValueError('仅支持 GLB、OBJ 和 STL')
    scene=trimesh.load_scene(io.BytesIO(raw),file_type=fmt,process=False,skip_materials=True,allow_remote=False)
    if sum(len(scene.geometry[scene.graph[k][1]].faces) for k in scene.graph.nodes_geometry)>1800000:raise ValueError('最多允许 180 万个三角面')
    mesh=scene.to_geometry()
    v=np.asarray(mesh.vertices);f=np.asarray(mesh.faces,dtype=np.int64)
    if len(f)<50 or f.ndim!=2 or f.shape[1]!=3 or f.min()<0 or f.max()>=len(v) or not np.isfinite(v).all():raise ValueError('模型数据无效或不是完整车身')
    return v,f
def orient(v,up,front):
    def axis(k):return np.eye(3)['XYZ'.index(k[1])]*(1 if k[0]=='+' else -1)
    x=-axis(front);z=axis(up)
    if x@z:raise ValueError('车头和向上轴不能平行')
    return v@np.column_stack((x,np.cross(z,x),z))
def build(path,out,opt):
    v,f=read(path)
    v=orient(v,opt['up'],opt['front'])
    l,w,h,wb,ft,rt,diam,width,gap,nose=[opt[k]*.001 for k in ('length_mm','width_mm','height_mm','wheelbase_mm','front_track_mm','rear_track_mm','diameter_mm','tyre_mm','clearance_mm','overhang_mm')]
    bounds=np.ptp(v,axis=0)
    if min(bounds)<=0:raise ValueError('退化尺寸')
    factor=l/bounds[0]
    if abs(bounds[1]*factor/w-1)>.32 or abs(bounds[2]*factor/h-1)>.24:raise ValueError('长宽高比例异常，请核对方向并移除场景和地面')
    v=(v-(v.max(0)+v.min(0))/2)*factor;v[:,0]+=l/2-wb/2-nose
    v[:,2]-=v[:,2].min()
    # Fit pitch to both axle contact bands, removing only pose from the imported model.
    rear_diam=(opt.get('rear_diameter_mm') or opt['diameter_mm'])*.001
    rear_width=(opt.get('rear_tyre_mm') or opt['tyre_mm'])*.001
    low=[v[(abs(v[:,0]-a)<d*.28)&(abs(v[:,1])>w*.29),2] for a,d in [(-wb/2,diam),(wb/2,rear_diam)]]
    if not all(len(t) for t in low) or any(t.min()>.095 for t in low):raise ValueError('无法定位车轮。请核对车头、轴距、前悬和模型是否含四轮')
    levels=np.array([a.min() for a in low])
    slope=(levels[1]-levels[0])/wb
    v[:,2]-=levels.mean()+slope*v[:,0]
    v[:,2]*=h/v[:,2].max()
    body_band=(v[:,2]<.53*h)&(v[:,2]>.18*h)
    v[:,1]*=w/np.ptp(v[body_band,1])
    if abs(v[:,1]).max()>1.33 or abs(v[:,0]).max()>3.02:raise ValueError('超出乘用车风洞范围')
    wheels={}
    for k,ax,t in [('fl',-wb/2,ft),('fr',-wb/2,ft),('rl',wb/2,rt),('rr',wb/2,rt)]:
        d,tw=(diam,width) if k[0]=='f' else (rear_diam,rear_width)
        yc=(-1 if k[1]=='l' else 1)*t/2
        mask=(abs(v[:,0]-ax)<.15)&(abs(v[:,1]-yc)<tw*.7)&(v[:,2]<.08)
        if not mask.any() or abs(v[mask,0].mean()-ax)>.13:raise ValueError('原始车轮位置与输入不符 '+k)
        r=d/2;zc=r-.009
        wheels[k]=dict(center_m=[ax,yc,zc],width_m=tw,radius_m=r,omega_rad_s=30/zc)
    def profile(points):
        # Original and CFD side silhouettes in the same calibrated frame (mm).
        xx=np.linspace(v[:,0].min(),v[:,0].max(),101)
        idx=np.clip(np.searchsorted(xx,points[:,0])-1,0,len(xx)-2)
        high=np.full(len(xx)-1,-np.inf);low=np.full(len(xx)-1,np.inf)
        np.maximum.at(high,idx,points[:,2]);np.minimum.at(low,idx,points[:,2])
        return [[round(500*(xx[i]+xx[i+1])),round(1000*low[i]),round(1000*z)] for i,z in enumerate(high) if np.isfinite(z)]
    original=profile(v)
    org=np.floor((v.min(0)-.095)/P)*P
    shape=np.ceil((v.max(0)-org+.095)/P).astype(int)
    if np.prod(shape)>65000000:raise ValueError('体素规模超限')
    grid=np.zeros(tuple(shape),bool)
    coords=(v-org)/P
    if coords.min()<1 or np.any(coords.max(0)+1>=shape):raise ValueError('坐标范围')
    if np.linalg.norm(np.cross(coords[f[:,1]]-coords[f[:,0]],coords[f[:,2]]-coords[f[:,0]]),axis=1).sum()>14000000:raise ValueError('模型表面重复过多')
    sample(coords,f,grid)
    x,y,z=np.ogrid[:shape[0],:shape[1],:shape[2]]
    x=org[0]+x*P;y=org[1]+y*P;z=org[2]+z*P
    grid[:,:,np.where(z.ravel()<gap-.008)[0]]=False
    g=nd.minimum_filter(nd.maximum_filter(grid,9),9)
    # Seal the interior while retaining the model's non-planar lower envelope.
    for i in range(len(g)):g[i]=nd.binary_fill_holes(g[i])
    for j in range(g.shape[1]):g[:,j,:]=nd.binary_fill_holes(g[:,j,:])
    g=nd.binary_fill_holes(g)
    for wh in wheels.values():
        xc,yc,zc=wh['center_m']
        arch=(x-xc)**2+np.maximum(0,z-zc)**2<(wh['radius_m']+.046)**2
        g[arch&((y-yc)*np.sign(yc)>-wh['width_m']/2-.05)]=False
    g=nd.binary_fill_holes(g)
    views(g,out,'sealed')
    vs,fs,_,_=marching_cubes(nd.gaussian_filter(g.astype('f'),1.65),.5,step_size=2,spacing=(P,)*3,allow_degenerate=False)
    components=trimesh.Trimesh(vs+org,fs,process=False).split(only_watertight=False)
    body=max(components,key=lambda m:len(m.faces))
    body.fix_normals()
    trimesh.smoothing.filter_taubin(body,iterations=8)
    body.vertices+=np.random.default_rng(73).normal(0,.00002,body.vertices.shape)
    trimesh.smoothing.filter_laplacian(body,lamb=.4,iterations=3,volume_constraint=False)
    a=body.vertices
    a[:,0]=(a[:,0]-a[:,0].min())*l/np.ptp(a[:,0])-wb/2-nose
    band=(a[:,2]<.53*h)&(a[:,2]>.18*h)
    a[:,1]*=w/np.ptp(a[band,1])
    # Restore the specified ground clearance, roof height excluding small roof accessories.
    a[:,2]=gap+(a[:,2]-a[:,2].min())*(h-gap)/np.ptp(a[:,2])
    body.vertices=a
    print('volume',body.volume,'bounds',body.bounds,'wheelbase',wb,flush=True)
    if not body.is_volume or not .305<body.volume/(l*w*h)<.79:raise ValueError('外壳封闭失败或体积异常，请补齐玻璃、底板和车身')
    meshes={'body':body,**{k:tyre(w) for k,w in wheels.items()}}
    spec=dict(source_sha256=sha(path),inputs=opt,voxel_pitch_m=P,skin_triangles=len(f),wheelbase_m=wb,wheels=wheels,
        body_bounds_m=body.bounds.tolist(),body_volume_m3=body.volume,actual_m=dict(length=l,width=w,mirrors=np.ptp(a[:,1]),height=h,clearance=gap),
        floor=dict(source='sealed mesh',pitch_correction=float(slope)),stl_sha256={})
    for key,m in meshes.items():
        if not m.is_volume:raise ValueError(key)
        file=out/(key+'.stl');m.export(file);spec['stl_sha256'][key]=sha(file)
    for res in [1000,2000]:
        pixels=np.zeros((int(2.8*res),int(2.0*res)),bool)
        for m in meshes.values():raster((np.array(m.vertices)[:,1:]+[1.4,0])*res-.5,np.asarray(m.faces),pixels)
        spec['area_m2_at_'+str(res)]=float(pixels.sum())/res**2
    spec['area_m2']=spec['area_m2_at_2000']
    print('projected area',spec['area_m2'],flush=True)
    spec['calibration']=dict(original=original,sealed=profile(body.vertices),discarded_components=len(components)-1,
                             source_scale_m=float(factor),ground_mm=[round(float(x)*1000,2) for x in levels])
    encode(out/'geometry.json',spec)
    from app.mesh_preview import render
    render(out,None)
if __name__=='__main__':
    build(Path(sys.argv[1]),Path(sys.argv[2]),decode(Path(sys.argv[3])))
