"""Optional NVIDIA Warp. Same kernels on GPU and CPU."""
import warp as wp
import numpy as np
wp.config.quiet=True

@wp.kernel
def scan(mesh:wp.uint64, xyz:wp.array(dtype=wp.vec3), metrics:wp.array(dtype=wp.vec4)):
    j=wp.tid()
    a=xyz[3*j]
    b=xyz[3*j+1]
    c=xyz[3*j+2]
    quality=wp.length(wp.cross(b-a,c-a))
    near=float(1000.0)
    deck=float(1000.0)
    for k in range(3):
        p=xyz[3*j+k]
        q=wp.mesh_query_point_no_sign(mesh,p,500.0)
        if q.result:
            loc=wp.mesh_eval_position(mesh,q.face,q.u,q.v)
            near=wp.min(near,wp.length(p-loc))
        ray=wp.mesh_query_ray(mesh,p,wp.vec3(0.0,0.0,-1.0),10.0)
        if ray.result:
            deck=wp.min(deck,ray.t)
    query=wp.mesh_query_aabb(mesh,wp.min(a,wp.min(b,c)),wp.max(a,wp.max(b,c)))
    face=int(0)
    touch=float(0.)
    while wp.mesh_query_aabb_next(query,face):
        if wp.intersect_tri_tri(a,b,c,wp.mesh_get_point(mesh,3*face),wp.mesh_get_point(mesh,3*face+1),wp.mesh_get_point(mesh,3*face+2))!=0:
            touch=1.0
            break
    metrics[j]=wp.vec4(near,touch,quality,deck)

@wp.kernel
def seats(mesh:wp.uint64,starts:wp.array(dtype=wp.vec3),direction:wp.vec3,depth:wp.array(dtype=float)):
    j=wp.tid()
    ray=wp.mesh_query_ray(mesh,starts[j],direction,200.)
    depth[j]=wp.where(ray.result,ray.t,-1.)

def anchor(mesh,lo,hi,x,zone):
    # Search seats on the actual preview shell. Minimise shift then seat mismatch.
    top=zone in ('deck','roof')
    side=zone in ('left','right')
    dim=2 if top else 1 if side else 0
    along=0 if top or side else 2
    sign=-1 if zone in ('left','front') else 1
    axis=0 if side else 1
    direction=np.zeros(3,dtype='f')
    direction[dim]=-sign
    mid=(x.min(axis=0)+x.max(axis=0))/2
    mid[dim]=(hi if sign>0 else lo)[dim]+sign*.25
    width=float(np.ptp(x[:,axis]))
    offset=width*.18 if width>.22 else 0.
    start=np.tile(mid,(9,2,1))
    start[:,:,along]+=np.linspace(-.10,.10,9)[:,None]
    start[:,:,axis]+=[-offset,offset]
    out=wp.empty(18,dtype=float)
    wp.launch(seats,18,inputs=[mesh.id,wp.array(start.reshape(-1,3),dtype=wp.vec3),wp.vec3(*direction),out])
    lengths=out.numpy().reshape(9,2)
    points=start+lengths[:,:,None]*direction
    good=(lengths>0).all(axis=1)&(abs(lengths[:,0]-lengths[:,1])<.12)
    if top:good&=(points[:,:,dim]>.45).all(axis=1)
    else:good&=(lengths<.57).all(axis=1)
    if not good.any():return None
    score=abs(np.arange(9)-4)*.0125+abs(lengths[:,0]-lengths[:,1])
    chosen=np.where(good,score,np.inf).argmin()
    return points[chosen].mean(axis=0).tolist()

def inspect(p,i,parts,dev,zones=()):
    with wp.ScopedDevice(dev):
        def mesh(x,idx):
            return wp.Mesh(points=wp.array(x,dtype=wp.vec3),indices=wp.array(idx,dtype=wp.int32))
        def probe(m,x):
            buf=wp.empty(len(x)//3,dtype=wp.vec4)
            wp.launch(scan,len(buf),inputs=[m.id,x,buf])
            return buf.numpy().copy()
        body=mesh(p,i)
        lo,hi=p.min(axis=0),p.max(axis=0)
        objects=[];rows=[]
        for index,part in enumerate(parts):
            x=wp.array(part,dtype=wp.vec3)
            near,touch,quality,deck=probe(body,x).T
            pairs=[j for j,m in enumerate(objects) if probe(m,x)[:,1].any()]
            # Discard degenerate faces in the temporary collision BVH only.
            valid=part.reshape(-1,3,3)[quality>1e-11].reshape(-1,3)
            if not len(valid):raise ValueError('零件没有有效三角形')
            # Weld identical vertices, remove duplicate faces in the preview BVH.
            nodes,ids=np.unique(valid,axis=0,return_inverse=True)
            faces=ids.reshape(-1,3)
            _,use=np.unique(np.sort(faces,axis=1),axis=0,return_index=True)
            objects.append(mesh(nodes,faces[use].ravel().astype('i4')))
            seat=anchor(body,lo,hi,part,zones[index]) if zones and zones[index] else None
            rows.append(dict(anchor=seat,duplicates=len(faces)-len(use),vertex_mm=float(near.min()*1000),crossings=int(touch.sum()),pairs=pairs,
                  drop_mm=float(deck.min()*1000) if deck.min()<10 else None,degenerate=int((quality<=1.e-11).sum())))
        return rows
