"""Pack exterior details from the user's OBJ. No CFD fields are painted on this layer."""
import base64, json, numpy as np, trimesh
from calibrate import OUT,ORIG,OBJ,DIGEST,sha,calibrate,spec_wheels
from cayman_geometry import read_obj

def encode(a,dtype):
    return base64.b64encode(np.ascontiguousarray(a,dtype).tobytes()).decode()

def pack(p,t):
    return dict(x=encode(np.rint(p*10000),'<i2'),i=encode(t,'<u4'))

def corrected():
    if sha(OBJ)!=DIGEST:raise ValueError('Source mismatch')
    xyz,tri,tag,names=read_obj(OBJ)
    xyz=((xyz-ORIG['origin_obj_units'])*ORIG['scale_m_per_unit'])[:,[1,0,2]]*[1,-1,1]
    outside=(tag<52)|(tag>=108)
    skin=np.unique(tri[outside])
    xyz[skin]=calibrate(xyz[skin])
    # Constrain the outermost endpoints of the visual copy to the same floor and roof datums.
    z=xyz[skin,2]
    xyz[skin,2]=.112+(z-z.min())*(1.306-.112)/np.ptp(z)
    # Transform each complete wheel assembly about its own original hub.
    for j,k in enumerate(['fl','rl','fr','rr']):
        it=np.unique(tri[((tag>=84+6*j)&(tag<90+6*j))|((tag>=52+8*j)&(tag<60+8*j))])
        c=ORIG['original_centers_m'][j]
        w=spec_wheels()[k]
        r=w['radius_m']/c[2]
        width=w['width_m']/ORIG['wheels'][k]['width_m']
        xyz[it]=(xyz[it]-c)*[r,width,r]+w['center_m']
        xyz[it,2]=np.maximum(0,xyz[it,2])
    return xyz,tri,tag,names

def build():
    xyz,tri,tag,names=corrected()
    types={'paint':[1,26],'black':[0,2,3,7,8,12,15,17,25,108,109],
           'window':[5,6,10,11,13,14],'chrome':[4,9,19,21,28,29,32,33,38,40,42,43],
           'red':[16,23,24,85,92,98,104],'clear':[18,22,27,31,34,36,39],
           'light':[20,30,35,37,41],'plate':[110,111],
           'rim':[88,95,101,102],'brake':[84,86,87,91,93,94,97,99,100,103,105,106],
           'rubber':[89,90,96,107]}
    data={}
    for mat,groups in types.items():
        t=tri[np.isin(tag,groups)]
        v,inv=np.unique(t.ravel(),return_inverse=True)
        mesh=trimesh.Trimesh(xyz[v],inv.reshape(-1,3),process=False)
        if mat in ['rim','rubber']:
            mesh=mesh.simplify_quadric_decimation(face_count=80000 if mat=='rim' else 56000)
        data[mat]=pack(mesh.vertices,mesh.faces)
        print(mat,len(mesh.faces),flush=True)
    (OUT/'display.json').write_text(json.dumps(data,separators=(',',':')))
if __name__=='__main__':build()
