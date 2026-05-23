"""Restore the original OBJ undertray elevations while keeping the calibrated axles and envelope."""
import json, shutil
from pathlib import Path
import numpy as np
from scipy.interpolate import PchipInterpolator
from numba import njit
import trimesh
from calibrate import SRC,ORIG,ROOT,sha,OBJ,DIGEST,measure,calibrate,raster
from cayman_geometry import read_obj

OUT=ROOT/'work/underbody'
STOCK=ROOT/'work/stock'

@njit
def envelope(v,t,bottom):
    for tri in t:
        a,b,c=v[tri[0]],v[tri[1]],v[tri[2]]
        if min(a[2],b[2],c[2])>.34:continue
        u=b-a;w=c-a
        det=u[0]*w[1]-u[1]*w[0]
        if abs(det)<1.e-12:continue
        for i in range(max(0,int(np.ceil(min(a[0],b[0],c[0])))),min(bottom.shape[0],int(np.floor(max(a[0],b[0],c[0])))+1)):
            for j in range(max(0,int(np.ceil(min(a[1],b[1],c[1])))),min(bottom.shape[1],int(np.floor(max(a[1],b[1],c[1])))+1)):
                x=i-a[0];y=j-a[1];s=(x*w[1]-y*w[0])/det;r=(u[0]*y-u[1]*x)/det
                if s>=-1.e-8 and r>=-1.e-8 and s+r<=1+1.e-8:
                    bottom[i,j]=min(bottom[i,j],a[2]+s*u[2]+r*w[2])
def uv(v):
    return (v[:,:2]+[2.30,1.1])*1000
def heightmap(v,t):
    h=np.full((4601,2201),np.inf,dtype='f')
    envelope(np.column_stack([uv(v),v[:,2]]),t,h)
    return h
def restore():
    if sha(OBJ)!=DIGEST or sha(SRC/'body.stl')!=ORIG['stl_sha256']['body']:raise ValueError('Unexpected source')
    OUT.mkdir(exist_ok=True,parents=True)
    v,f,g,n=read_obj(OBJ)
    v=((v-ORIG['origin_obj_units'])*ORIG['scale_m_per_unit'])[:,[1,0,2]]*[1,-1,1]
    assert n[108]=='down'
    down=f[g==108]
    minz=v[down,2].min()
    h=heightmap(v,down)
    m=trimesh.load_mesh(SRC/'body.stl')
    raw=m.vertices.copy();p=calibrate(raw);z=raw[:,2]
    # No vertical scaling below 300 mm. Blend the upper shell to the calibrated roof.
    blend=np.clip((z-.30)/.43,0,1);blend=blend**2*(3-2*blend)
    p[:,2]=z+(p[:,2]-z)*blend
    at=np.rint(uv(raw)).astype(int)
    dz=h[at[:,0],at[:,1]]-z
    # Transfer only the outward-facing, nearby original lower envelope. Retain sealed seams.
    w=np.clip((-m.vertex_normals[:,2]-.15)/.6,0,1)*np.clip((.30-z)/.032,0,1)
    close=np.isfinite(dz)&(abs(dz)<.014)&(w>0)
    p[close,2]+=dz[close]*w[close]
    p[:,2]+= (minz-p[:,2].min())*np.clip((.175-p[:,2])/.010,0,1)
    m.vertices=p
    if not m.is_volume:raise ValueError('Volume check failed')
    m.export(OUT/'body.stl')
    meshes={'body':trimesh.load_mesh(OUT/'body.stl')}
    spec=json.loads((STOCK/'geometry.json').read_text())
    for k in spec['wheels']:
        if sha(STOCK/(k+'.stl'))!=spec['stl_sha256'][k]:raise ValueError(k)
        shutil.copyfile(STOCK/(k+'.stl'),OUT/(k+'.stl'))
        meshes[k]=trimesh.load_mesh(OUT/(k+'.stl'))
    spec['target_m']['clearance']=minz
    spec.update(notes='Original OBJ down group lower envelope. Keep original Z below 0.30 m. Calibrated XY, axles, roof and wheel surfaces. Closed ducts, approximated wheel wells and road contact.',
                actual_m=measure(meshes['body'].vertices),body_bounds_m=m.bounds.tolist(),body_volume_m3=m.volume)
    spec['stl_sha256']['body']=sha(OUT/'body.stl')
    dh=heightmap(meshes['body'].vertices,meshes['body'].faces)
    # Sample the donor and closed shell in matching coordinates, excluding wheel openings.
    s=np.array([[x,y,.20] for x in np.arange(-1.9,1.95,.05) for y in np.arange(-.525,.53,.025)])
    r=calibrate(np.vstack([raw,s]))[-len(s):]
    x,y=np.rint(uv(s)).astype(int).T; xx,yy=np.rint(uv(r)).astype(int).T
    valid=(h[x,y]<.31)&(dh[xx,yy]<.31)
    err=abs(h[x[valid],y[valid]]-dh[xx[valid],yy[valid]])
    spec['floor']=dict(source_group='down',source_min_m=minz,restored_vertices=int(close.sum()),
        height_pairs=int(valid.sum()),median_abs_error_mm=float(np.median(err)*1000),p95_abs_error_mm=float(np.percentile(err,95)*1000),
        original_center_m=float(h[2300,1100]),closed_center_m=float(dh[2300,1100]))
    np.savetxt(OUT/'height_checks.csv',np.c_[s[valid,:2],r[valid,:2],h[x[valid],y[valid]],dh[xx[valid],yy[valid]]],delimiter=',',header='donor_x,donor_y,calibrated_x,calibrated_y,z_obj,z_stl',comments='',fmt='%.7f')
    for ref in [1000,2000]:
        pixels=np.zeros((int(2.2*ref),int(1.5*ref)),bool)
        for a in meshes.values():raster((np.array(a.vertices)[:,1:]+[1.1,0])*ref-.5,np.asarray(a.faces),pixels)
        spec['area_m2_at_'+str(ref)]=pixels.sum()/ref**2
    spec['area_m2']=spec['area_m2_at_2000']
    print(spec['actual_m'],spec['floor'],spec['area_m2'])
    if any(abs(spec['actual_m'][k]-val)>.0002 for k,val in spec['target_m'].items()):raise ValueError('Dimensions')
    (OUT/'geometry.json').write_text(json.dumps(spec,indent=2,allow_nan=False))
if __name__=='__main__':restore()
