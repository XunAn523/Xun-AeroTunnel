"""Calibrate a separate 987.2 working copy. All computation in metres."""
from pathlib import Path
import json, hashlib
import numpy as np
import trimesh
from scipy.interpolate import PchipInterpolator
from cayman_geometry import ROOT, OBJ, DIGEST, raster, tyre

OUT=ROOT/'work/stock'
SRC=ROOT/'work/geometry'
ORIG=json.loads((SRC/'geometry.json').read_text())
FRONT,REAR=-1.2075,1.2075
nose=FRONT-(4.347-2.415)*(.94275/(4.347-ORIG['wheelbase_m']))
tail=nose+4.347
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def measure(v):
    x,y,z=v.T
    f=(x<-.62)|(x>.1)|(z<.725)
    return dict(length=np.ptp(x),width=np.ptp(y[f]),mirrors=np.ptp(y),height=z.max(),clearance=z.min())

def calibrate(v):
    x,y,z=v.T
    # Preserve the front/rear overhang ratio. Smooth in the neighbourhood of both axles.
    ax=ORIG['wheelbase_m']/2
    X=PchipInterpolator([x.min(),-ax-.36,-ax,-ax+.36,ax-.36,ax,ax+.36,x.max()],
        [nose,FRONT-.354,FRONT,FRONT+.354,REAR-.362,REAR,REAR+.362,tail])(x)
    # The mirror tips extend beyond the fenders and use a separate width constraint.
    mask=(X<-.62)|(X>.1)|(z<.748)
    Y=PchipInterpolator([y.min(),y[mask].min(),0,y[mask].max(),y.max()],
        [-.976,-.9005,0,.9005,.976])(y)
    Z=PchipInterpolator([z.min(),.400,.730,z.max()],[.112,.365,.700,1.306])(z)
    return np.column_stack([X,Y,Z])

def spec_wheels():
    data={}
    for name in ['fl','fr','rl','rr']:
        front=name[0]=='f'
        w=.235 if front else .265
        radius=.018*25.4/2+w*.4
        z=radius-.009
        c=[FRONT if front else REAR,(-1 if name[1]=='l' else 1)*(.743 if front else .764),z]
        data[name]=dict(center_m=c,width_m=w,radius_m=radius,omega_rad_s=30/z)
    return data

def generate():
    OUT.mkdir(exist_ok=True,parents=True)
    if sha(OBJ)!=DIGEST or sha(SRC/'body.stl')!=ORIG['stl_sha256']['body']:raise ValueError('Unexpected source')
    m=trimesh.load_mesh(SRC/'body.stl')
    before=measure(m.vertices)
    m.vertices=calibrate(np.array(m.vertices))
    target=dict(length=4.347,width=1.801,mirrors=1.952,height=1.306,clearance=.112)
    spec=dict(source_sha256=DIGEST,source=OBJ.name,base_stl_sha256=ORIG['stl_sha256']['body'],
        before_m=before,target_m=target,body_bounds_m=m.bounds.tolist(),body_volume_m3=m.volume,
        wheels=spec_wheels(),wheelbase_m=2.415,track_m=[1.486,1.528],stl_sha256={},
        notes='Standard suspension clearance assumption, 9 mm static radius offset, contact shoulder extended below ground. Rotating wall, closed ducts and smooth floor.')
    meshes={'body':m}
    for k,w in spec['wheels'].items():
        wheel=tyre(w)
        # Steepen the tread/road intersection locally to keep cells out of the contact cusp.
        xyz=np.array(wheel.vertices)
        xyz[:,2]-=.032*np.clip(1-xyz[:,2]/.045,0,1)**2
        wheel.vertices=xyz
        meshes[k]=wheel
    for k,g in meshes.items():
        p=OUT/(k+'.stl')
        if not g.is_volume:raise ValueError(k)
        g.export(p)
        spec['stl_sha256'][k]=sha(p)
    body=trimesh.load_mesh(OUT/'body.stl')
    spec['actual_m']=measure(body.vertices)
    print('Stock body',spec['actual_m'])
    for key,val in target.items():
        if abs(spec['actual_m'][key]-val)>.0002:raise ValueError(key)
    centers=[]
    for name in spec['wheels']:
        t=trimesh.load_mesh(OUT/(name+'.stl'))
        centers.append(t.bounds.mean(0)[:2])
    xy=np.array(centers)
    dim=np.r_[xy[2:,0].mean()-xy[:2,0].mean(),xy[1::2,1]-xy[::2,1]]
    if not np.allclose(dim,[2.415,1.486,1.528],atol=1e-6):raise ValueError(dim)
    spec['measured_wheelbase_and_tracks_m']=dim.tolist()
    for res in [1000,2000]:
        pixels=np.zeros((int(2.2*res),int(1.5*res)),bool)
        for g in meshes.values():
            raster((np.array(g.vertices)[:,1:]+[1.1,0])*res-.5,np.asarray(g.faces),pixels)
        spec['area_m2_at_'+str(res)]=pixels.sum()/res**2
    spec['area_m2']=spec['area_m2_at_2000']
    print('Frontal area',spec['area_m2'])
    (OUT/'geometry.json').write_text(json.dumps(spec,indent=2))
if __name__=='__main__':generate()
