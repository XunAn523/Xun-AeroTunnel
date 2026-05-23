"""Generate an exterior-only CFD working copy of the local 2011 Cayman S OBJ."""
from pathlib import Path
import argparse, json, hashlib
import numpy as np
import trimesh
from scipy import ndimage as nd
from skimage.measure import marching_cubes
from numba import njit
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
OBJ = ROOT/'model/Porsche_Cayman_S_2011/Porsche_Cayman_S_2011.obj'
DIGEST = '409eb324e1f0d8afd8ee293211d3e6467a973061665f5400166b46cc58ad36d8'
PITCH=.008

def read_obj(path):
    if hashlib.sha256(path.read_bytes()).hexdigest()!=DIGEST:
        raise ValueError("Unexpected mesh. Inspect group indices and units before using a new asset.")
    v=[]; f=[]; tags=[]; groups=[]; n=0
    with path.open('rb') as fp:
        for line in fp:
            if line.startswith(b'v '): v.append(tuple(map(float,line.split()[1:4])))
            if line.startswith(b'g '): groups.append(line.split()[1].decode())
            if line.startswith(b'f '):
                ids=[int(s.split(b'/')[0])-1 for s in line.split()[1:]]
                n+=1
                for i in range(1,len(ids)-1):
                    f.append((ids[0],ids[i],ids[i+1]))
                    tags.append(len(groups)-1)
    v=np.array(v); f=np.array(f); tags=np.array(tags)
    if f.min()<0 or f.max()>=len(v): raise ValueError("OBJ index")
    print('vertices, polygons, triangles, groups:',len(v),n,len(f),len(groups),flush=True)
    return v,f,tags,groups

@njit(cache=True)
def sample(v,faces,grid):
    for face in faces:
        a,b,c = v[face[0]],v[face[1]],v[face[2]]
        # Subdivide the triangle into scan lines, sampling at <= half a cell.
        count=int(max(np.linalg.norm(c-a),np.linalg.norm(c-b))*2)+1
        for j in range(count+1):
            t=j/count
            p=a+(c-a)*t
            q=b+(c-b)*t
            m=int(np.linalg.norm(q-p)*2)+1
            for k in range(m+1):
                x=int(p[0]+(q[0]-p[0])*k/m+.5)
                y=int(p[1]+(q[1]-p[1])*k/m+.5)
                z=int(p[2]+(q[2]-p[2])*k/m+.5)
                grid[x,y,z]=True

def views(vox,out,tag):
    for i,axis in enumerate(('front','side','plan')):
        pic=Image.fromarray((255-vox.any(i).T[::-1].astype('uint8')*200))
        pic.resize((pic.width*2,pic.height*2)).save(out/(tag+'-'+axis+'.png'))

def load(out):
    v,f,tags,names=read_obj(OBJ)
    tires=[v[np.unique(f[tags==i])] for i,s in enumerate(names) if s.startswith('tire')]
    centers=np.array([(p.min(0)+p.max(0))/2 for p in tires])
    scale=4.347/np.ptp(v[:,1])
    orig=np.mean(centers,axis=0)
    orig[2]=np.min(v[:,2])
    def transform(x):return ((x-orig)*scale)[:,[1,0,2]]*[1,-1,1]
    v=transform(v)
    tire_verts=list(map(transform,tires))
    centers=transform(centers)
    spec=dict(source_sha256=DIGEST,source=OBJ.name,scale_m_per_unit=scale,origin_obj_units=orig.tolist(),
              source_bounds_m=[v.min(0).tolist(),v.max(0).tolist()],original_centers_m=centers.tolist(),
              wheelbase_m=float(centers[1,0]-centers[0,0]),voxel_pitch_m=PITCH,wheels={})
    print(spec,flush=True)
    use=np.isin(tags,[i for i in range(44) if i not in (8,9)]+[108,110,111])
    skin=trimesh.Trimesh(v,f[use],process=False)
    skin.remove_unreferenced_vertices()
    skin.merge_vertices()
    spec['skin_watertight']=bool(skin.is_watertight)
    spec['skin_triangles']=len(skin.faces)
    spec['skin_open_edges']=int(sum(np.bincount(skin.edges_unique_inverse)==1))
    for name,i in zip(['fl','fr','rl','rr'],[0,2,1,3]):
        p=tire_verts[i]
        r=np.ptp(p[:,2])/2
        loc=centers[i].copy()
        loc[2]=r-.009
        spec['wheels'][name]=dict(center_m=loc.tolist(),radius_m=r,width_m=float(np.ptp(p[:,1])),omega_rad_s=30/loc[2])
    org=np.array([-2.48,-1.2,-.08])
    grid=np.zeros((610,301,200),bool)
    sample((v-org)/PITCH,f[use],grid)
    views(grid,out,'skin')
    (out/'raw.json').write_text(json.dumps(spec,indent=2))
    np.savez_compressed(out/'shell.npz',grid=grid,org=org)
    return grid,org,spec

def tyre(w):
    # Smooth sealed shoulders instead of open spokes. Preserve measured diameter and width.
    r=w['radius_m']; h=w['width_m']/2; b=.025
    t=np.linspace(0,np.pi/2,9)
    a=r-b+b*np.sin(t); c=h-b+b*np.cos(t)
    sec=np.column_stack([np.r_[0,a,a[::-1],0],np.r_[-h,-c,c[::-1],h]])
    m=trimesh.creation.revolve(sec,sections=120)
    m.apply_transform(trimesh.transformations.rotation_matrix(np.pi/2,[1,0,0]))
    m.apply_translation(w['center_m'])
    return m

@njit(cache=True)
def raster(uv,faces,im):
    for f in faces:
        a,b,c=uv[f[0]],uv[f[1]],uv[f[2]]
        u=b-a; v=c-a
        det=u[0]*v[1]-v[0]*u[1]
        if abs(det)<1e-10:continue
        for i in range(max(0,int(np.ceil(min(a[0],b[0],c[0])))),min(im.shape[0],int(np.floor(max(a[0],b[0],c[0])))+1)):
            for j in range(max(0,int(np.ceil(min(a[1],b[1],c[1])))),min(im.shape[1],int(np.floor(max(a[1],b[1],c[1])))+1)):
                y=i-a[0]; z=j-a[1]
                lam=(y*v[1]-z*v[0])/det
                mu=(u[0]*z-u[1]*y)/det
                if lam>=0 and mu>=0 and lam+mu<=1:im[i,j]=True

def convert(out,grid,org,spec):
    # Seal seams and ducts, infill transverse rings and bridge short interruptions.
    g=nd.minimum_filter(nd.maximum_filter(grid,9),9)
    for i in range(len(g)):g[i]=nd.binary_fill_holes(g[i])
    for j in range(g.shape[1]):g[:,j,:]=nd.binary_fill_holes(g[:,j,:])
    g=nd.binary_fill_holes(g)
    x,y,z=np.ogrid[:g.shape[0],:g.shape[1],:g.shape[2]]
    x=org[0]+x*PITCH; y=org[1]+y*PITCH; z=org[2]+z*PITCH
    # Reinstate continuous wheel wells with resolvable clearances.
    for w in spec['wheels'].values():
        xc,yc,zc=w['center_m']
        arch=(x-xc)**2+np.maximum(0,z-zc)**2<(w['radius_m']+.046)**2
        g[arch & ((y-yc)*np.sign(yc)>-w['width_m']/2-.05)]=False
    g=nd.binary_fill_holes(g)
    views(g,out,'sealed')
    im=np.vstack([g[i] for i in (150,310,470)])
    Image.fromarray(255-im.T[::-1].astype('uint8')*200).save(out/'sealed-cuts.png')
    density=nd.gaussian_filter(g.astype('f'),sigma=1.65)
    vs,fs,_,_=marching_cubes(density,level=.5,step_size=2,spacing=(PITCH,)*3,allow_degenerate=False)
    pieces=trimesh.Trimesh(vs+org,fs,process=False).split(only_watertight=False)
    print('shell components:',[(len(p.faces),p.euler_number) for p in pieces][:12])
    body=max(pieces,key=lambda m:len(m.faces))
    body.fix_normals()
    trimesh.smoothing.filter_taubin(body,iterations=8)
    # Break coplanar vertex/edge coincidences on the 8 mm lattice before final relaxation.
    body.vertices+=np.random.default_rng(73).normal(0,.00002,body.vertices.shape)
    trimesh.smoothing.filter_laplacian(body,lamb=.4,iterations=3,volume_constraint=False)
    print('body',body.is_volume,body.volume,body.bounds)
    if not body.is_volume or not 4<body.volume<9:raise ValueError("Check sealing")
    meshes={'body':body,**{k:tyre(w) for k,w in spec['wheels'].items()}}
    spec['body_bounds_m']=body.bounds.tolist()
    spec['body_volume_m3']=float(body.volume)
    spec['stl_sha256']={}
    for key,m in meshes.items():
        if not m.is_volume:raise ValueError(key)
        target=out/(key+'.stl')
        m.export(target)
        spec['stl_sha256'][key]=hashlib.sha256(target.read_bytes()).hexdigest()
    for res in [1000,2000]:
        pixels=np.zeros((int(2.4*res),int(1.6*res)),bool)
        for m in meshes.values():
            raster((np.array(m.vertices)[:,1:]+[1.2,0])*res-.5,np.asarray(m.faces),pixels)
        spec['area_m2_at_'+str(res)]=float(pixels.sum())/res**2
        print('area',res,spec['area_m2_at_'+str(res)])
    Image.fromarray(255-pixels.T[::-1].astype('uint8')*200).resize((720,480)).save(out/'projection.png')
    spec['area_m2']=spec['area_m2_at_2000']
    (out/'geometry.json').write_text(json.dumps(spec,indent=2))

if __name__=='__main__':
    out=ROOT/'work/geometry'
    out.mkdir(parents=True,exist_ok=True)
    if not (out/'shell.npz').exists():
        data=load(out)
    else:
        if hashlib.sha256(OBJ.read_bytes()).hexdigest()!=DIGEST: raise ValueError("Source changed")
        d=np.load(out/'shell.npz')
        data=d['grid'],d['org'],json.loads((out/'raw.json').read_text())
    convert(out,*data)
