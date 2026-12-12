"""Standalone regular-grid, full-vehicle screening mesh. Coordinates in metres."""
from pathlib import Path
import numpy as np
import math
from app import ride

def heights(body,x,y,hits=None):
    """Vertical intersections with the registered binary STL, conservative column envelope."""
    nx,ny=len(x),len(y)
    low=np.full(nx*ny,np.inf);high=-low.copy()
    tri=np.memmap(body,dtype=[('n','<3f4'),('t','<f4',(3,3)),('tag','<u2')],mode='r',offset=84)['t']
    for start in range(0,len(tri),25000):
        t=tri[start:start+25000].astype(float)
        lo=t.min(1);hi=t.max(1)
        a,b=np.searchsorted(x,lo[:,0]),np.searchsorted(y,lo[:,1])
        w=np.searchsorted(x,hi[:,0],'right')-a
        count=w*(np.searchsorted(y,hi[:,1],'right')-b)
        k=np.repeat(np.arange(len(t)),count)
        if not len(k):continue
        m=np.arange(len(k))-(count.cumsum()-count)[k]
        i=a[k]+m%w[k];j=b[k]+m//w[k]
        r=t[k,0];u=t[k,1]-r;v=t[k,2]-r
        dx=x[i]-r[:,0];dy=y[j]-r[:,1]
        det=u[:,0]*v[:,1]-v[:,0]*u[:,1]
        with np.errstate(divide='ignore',invalid='ignore'):
            s=(dx*v[:,1]-dy*v[:,0])/det
            q=(dy*u[:,0]-dx*u[:,1])/det
            ok=(s>=-1e-8)&(q>=-1e-8)&(s+q<=1.00000001)
        ids=(i*ny+j)[ok]
        z=r[ok,2]+s[ok]*u[ok,2]+q[ok]*v[ok,2]
        if hits is not None and len(ids):hits.append((ids,z))
        np.minimum.at(low,ids,z);np.maximum.at(high,ids,z)
    return low.reshape(nx,ny),high.reshape(nx,ny)

def layered_body(hits,shape,Z):
    # One solid interval per pair of distinct intersections. A single envelope
    # from sill to wing would block the entire gap under a rear foil.
    nx,ny,nz=shape
    solids=np.zeros((nx*ny,nz),dtype='i1')
    if not hits:raise ValueError('未命中车身表面')
    idx,h=[np.concatenate(v) for v in zip(*hits)]
    order=np.lexsort((h,idx));idx,h=idx[order],h[order]
    keep=np.r_[True,(np.diff(idx)!=0)|(np.diff(h)>1e-6)]
    idx,h=idx[keep],h[keep]
    centers=(Z[:-1]+Z[1:])/2
    start=np.flatnonzero(np.r_[True,np.diff(idx)!=0])
    ends=np.r_[start[1:],len(idx)]
    if np.count_nonzero((ends-start)%2)>max(2,.005*len(start)):
        raise ValueError('装配体剖面不闭合，请检查车身网格')
    for a,b in zip(start,ends):
        # Ignore isolated grazing hits, reject ambiguous through-body columns.
        if b==a+1:continue
        if (b-a)%2:raise ValueError('装配体存在不明确的实体交界，请调整安装位置')
        for lo,hi in zip(h[a:b:2],h[a+1:b:2]):
            l,r=np.searchsorted(centers,[lo,hi])
            if l==r:
                l=np.clip(np.searchsorted(Z,(lo+hi)/2)-1,0,nz-1)
                r=l+1
            solids[idx[a],l:r]=1
    if not solids.any():raise ValueError('装配体未形成有效网格')
    return solids.reshape(shape)

def layout(g,body,p):
    axles=[np.mean([g['wheels'][pair+k]['center_m'][0] for k in 'lr']) for pair in 'fr']
    L=axles[1]-axles[0]
    if abs(L-g['wheelbase_m'])>.005 or abs(sum(axles))>.01:raise ValueError('车轴坐标不符合中点基准')
    x0=axles[0]+L*p['position_pct']/100
    length,width,gap=[p[k]/1000 for k in ('length_mm','width_mm','gap_mm')]
    a,b=length/2,width/2
    xs=np.linspace(x0-a,x0+a,49);ys=np.linspace(-b,b,41)
    low,_=heights(body,xs,ys)
    warnings=[]
    if not np.isfinite(low).all():warnings.append('装配轮廓超出连续底板，需缩小尺寸或调整位置')
    floor=float(low.min()) if np.isfinite(low).any() else 0.
    for name,w in g['wheels'].items():
        x,y,z=w['center_m']
        if abs(x-x0)<a+w['radius_m']+.03 and abs(y)<b+w['width_m']/2+.03:
            warnings.append(name+' 轮胎包络不足 30 mm')
    depth=min(.126,floor-gap-.002)
    if depth<.054:warnings.append('底板至喷口净高不足 54 mm，请减小离地间隙或更改安装区')
    if np.isfinite(low).all() and low.max()-floor>.12:warnings.append('局部底板高度差超过 120 mm，需自定义支架')
    if p.get('road_only'):
        warnings=[];gap=min(.05,g['body_bounds_m'][0][2]*.36);depth=.09
    return dict(center_x_m=x0,reference_m=[0,0,0],floor_min_m=floor,gap_m=gap,depth_m=depth,
        extent_m=[[x0-a,-b,gap],[x0+a,b,gap+max(0.,depth)]],floor_probes=low.size,
        issues=warnings,valid=not warnings,axles_m=axles,
        floor_map_mm=[[round(float(v)*1000) if np.isfinite(v) else None for v in row] for row in low[::4,::4].T])

def extend(start,stop,step,near,far,dist):
    seq=[start];sign=1 if stop>start else -1
    while abs(stop-seq[-1])>1.45*step:
        seq.append(seq[-1]+sign*step)
        step=min(step*1.28,near if abs(seq[-1]-start)<dist else far)
    seq.append(stop)
    return seq

def grid(g,body,p,plan,st=None):
    (x1,y1,z1),(x2,y2,z2)=plan['extent_m']
    (bx,by,bz),(ex,ey,ez)=g['body_bounds_m']
    L=ex-bx
    def axis(low,high,n,left,right,band):
        h=(high-low)/n
        return np.array(extend(low,left,h,.078,.82,band)[::-1][:-1]+list(np.linspace(low,high,n+1))+
                     extend(high,right,h,.078,.82,band)[1:])
    # Each physical opening keeps its dimensions under integer grid refinement.
    r=p['resolution']
    X=axis(x1,x2,36*r,bx-2.5*L,ex+5*L,max(x1-bx,ex-x2)+.1)
    Y=axis(y1,y2,32*r,by-2*L,ey+2*L,max(-by,ey)+.1)
    dz=(z2-z1)/(6*r)
    Z=np.array(list(np.linspace(0,z1,4*r+1))[:-1]+list(np.linspace(z1,z2,6*r+1))[:-1]+
        extend(z2,ez+2*L,dz,.075,.85,ez))
    x,y,z=[(e[1:]+e[:-1])/2 for e in (X,Y,Z)]
    if len(x)*len(y)*len(z)>2500000:raise ValueError('设备网格超出单机试验上限')
    layers=[] if p.get('layered') or p.get('parts') else None
    lo,hi=heights(body,x,y,layers)
    I=x[:,None,None];J=y[None,:,None];K=z[None,None,:]
    cells=(layered_body(layers,(len(x),len(y),len(z)),Z) if layers is not None else
           np.where((K>=lo[:,:,None])&(K<=hi[:,:,None]),1,0).astype('i1'))
    patches=['fluid','body','fl','fr','rl','rr','housing']
    if st:
        I,K=ride.transform(I,J,K,st)
    for n,key in enumerate(patches[2:6],2):
        w=g['wheels'][key];cx,cy,cz=w['center_m']
        cells[((I-cx)**2+(K-cz)**2<=w['radius_m']**2)&(abs(J-cy)<=w['width_m']/2)]=n
    ia,ja,ka=[int(np.searchsorted(e,b)) for e,b in zip((X,Y,Z),(x1,y1,z1))]
    fans=[];boxes=[]
    def box(u,v,w,l,h,d,name):
        start=[ia+u*r,ja+v*r,ka+w*r];end=[ia+l*r,ja+h*r,ka+d*r]
        boxes.append(dict(name=name,min=[float(s[t]) for s,t in zip((X,Y,Z),start)],
                            max=[float(s[t]) for s,t in zip((X,Y,Z),end)]))
        return tuple(slice(a,b) for a,b in zip(start,end))
    def fan(name,u,v,l,h,sign):
        sl=box(u,v,1,l,h,1,name)
        fans.append((name,sl[0],sl[1],ka+r,sign))
    if p['state']!='stock':
        housing=box(0,0,0,36,32,6,'housing')
        if cells[housing].any():raise ValueError('设备与车身重叠，调整离地高度或位置')
        cells[housing]=6
        # Central intake, transverse double exhaust. Closed roof, open side ports.
        vent=p.get('exhaust','both')
        cells[box(15,11 if vent=='right' else 0,2,21,21 if vent=='left' else 32,5,'exhaust')]=0
        cells[box(15,11,0,21,21,2,'intake')]=0
        fan('extractor',15,11,21,21,1)
        # U-shaped channels: inward pickup -> header -> downward perimeter jets.
        for name,u,v,l,h,ax,sign in [
            ('fore',1,2,7,30,0,-1),('aft',29,2,35,30,0,1),
            ('leftF',8,1,14,7,1,-1),('leftR',22,1,28,7,1,-1),
            ('rightF',8,25,14,31,1,1),('rightR',22,25,28,31,1,1)]:
            cells[box(u,v,2,l,h,5,name+'Header')]=0
            for side in (-1,1):
                m=[u,v,l,h]
                if side==-1:m[ax+2]=m[ax]+2
                else:m[ax]=m[ax+2]-2
                a,b,c,d=m
                cells[box(a,b,0,c,d,2,name+('Jet' if side==sign else 'Pickup'))]=0
                if side==sign:fan(name,a,b,c,d,-1)
        # Support pads bridge the residual headroom to the local underbody.
        for u in (8,25):
            for v in (9,21):
                i,j=ia+u*r,ja+v*r
                for ii in range(i,i+3*r):
                    for jj in range(j,j+2*r):
                        if not np.isfinite(lo[ii,jj]):raise ValueError('找不到支架安装面')
                        cells[ii,jj,ka+6*r:np.searchsorted(z,lo[ii,jj])]=6
                boxes.append(dict(name='mount',min=[X[i],Y[j],z2],max=[X[i+3*r],Y[j+2*r],lo[i,j]]))
    return (X,Y,Z),cells,patches,fans,boxes

def header(name,typ):
    return 'FoamFile\n{\nversion 2.0;\nformat ascii;\nclass '+typ+';\nobject '+name+';\n}\n'

def write_mesh(folder,axes,cells,patches,fans,st=None):
    root=folder/'constant/polyMesh';root.mkdir(parents=True,exist_ok=True)
    shape=np.array(cells.shape)
    points=np.indices(shape+1,dtype=np.int32).reshape(3,-1)
    pid=np.arange(points.shape[1],dtype=np.int32).reshape(tuple(shape+1))
    indices=np.full(cells.shape,-1,dtype=np.int32)
    indices[cells==0]=np.arange((cells==0).sum())
    blocks={};internal=[];areas={}
    for axis in range(3):
        normal=np.eye(3,dtype=int)[axis]
        u=np.roll(normal,1);v=np.roll(normal,2)
        def corners(pos,reverse=False):
            co=np.column_stack([pid[tuple(pos+s[:,None])] for s in (0*normal,u,u+v,v)])
            return co[:,[0,3,2,1]] if reverse else co
        low,high=[tuple(slice(1,None) if d and k else slice(None,-1) if d else slice(None) for d in normal) for k in (0,1)]
        a,b=indices[low],indices[high]
        inner=(a>=0)&(b>=0)
        if axis==2:
            for name,i,j,k,sign in fans:
                assert inner[i,j,k-1].all()
                inner[i,j,k-1]=False
                sel=np.zeros_like(inner);sel[i,j,k-1]=True
                pos=np.array(np.nonzero(sel))+normal[:,None]
                for flag in (0,1):
                    rev=(sign<0)^bool(flag)
                    blocks[name+str(flag)]=[((b if rev else a)[sel],corners(pos,rev))]
                X,Y,Z=axes
                areas[name]=dict(area=(X[i.stop]-X[i.start])*(Y[j.stop]-Y[j.start]),
                    x=(X[i.start]+X[i.stop])/2,y=(Y[j.start]+Y[j.stop])/2,z=Z[k],sign=sign)
        pos=np.array(np.nonzero(inner))+normal[:,None]
        internal.append(np.column_stack((a[inner],b[inner],corners(pos))))
        for rev in (False,True):
            solid=cells[low if rev else high]
            mask=((b>=0)&(a<0)) if rev else ((a>=0)&(b<0))
            for val in np.unique(solid[mask]):
                sel=mask&(solid==val)
                pos=np.array(np.nonzero(sel))+normal[:,None]
                blocks.setdefault(patches[val],[]).append(((b if rev else a)[sel],corners(pos,rev)))
            idx=[slice(None)]*3;idx[axis]=slice(0,1) if rev else slice(-1,None)
            edge=indices[tuple(idx)]
            pos=np.array(np.nonzero(edge>=0))
            if not rev:pos[axis]+=shape[axis]
            key=(('outlet','inlet'),('far','far'),('far','ground'))[axis][int(rev)]
            if st and st['crosswind_ms'] and axis==1:
                key='sideLeft' if rev else 'sideRight'
            blocks.setdefault(key,[]).append((edge[edge>=0],corners(pos,rev)))
    t=np.vstack(internal);t=t[np.lexsort((t[:,1],t[:,0]))]
    owners=[t[:,0]];faces=[t[:,2:]];off=len(t)
    bounds=[]
    for name,parts in blocks.items():
        data=np.concatenate([p[0] for p in parts]);owners.append(data);faces.extend(p[1] for p in parts)
        typ='wall' if name in patches+['ground'] else 'patch'
        if name[:-1] in areas:typ='cyclic; neighbourPatch '+name[:-1]+str(1-int(name[-1]))+'; transform noOrdering'
        bounds.append(f'{name}\n{{ type {typ}; nFaces {len(data)}; startFace {off}; }}')
        off+=len(data)
    (root/'boundary').write_text(header('boundary','polyBoundaryMesh')+f'{len(bounds)}\n(\n'+'\n'.join(bounds)+'\n)\n')
    faceids=np.vstack(faces)
    used=np.zeros(points.shape[1],bool);used[faceids]=True
    xyz=np.column_stack([ax[ids[used]] for ax,ids in zip(axes,points)])
    if st:
        xyz[:,0],xyz[:,2]=ride.transform(*xyz.T,st)
    for file,typ,array,fmt in [('points','vectorField',xyz,'(%.10g %.10g %.10g)'),
             ('faces','faceList',(used.cumsum()-1)[faceids],'4(%d %d %d %d)'),
             ('owner','labelList',np.concatenate(owners),'%d'),('neighbour','labelList',t[:,1],'%d')]:
        with (root/file).open('w',newline='\n') as f:
            f.write(header(file,typ)+str(len(array))+'\n(\n')
            np.savetxt(f,array,fmt=fmt)
            f.write(')\n')
    return areas,list(blocks)

def dictionaries(folder,p,g,areas,names,steps,st=None):
    v=p['speed_kmh']/3.6
    def emit(name,s,cls='dictionary'):
        f=folder/name;f.parent.mkdir(parents=True,exist_ok=True)
        f.write_text(header(f.name,cls)+s+'\n',encoding='ascii',newline='\n')
    emit('constant/transportProperties','transportModel Newtonian;\nnu [0 2 -1 0 0 0 0] 1.5e-05;')
    emit('constant/turbulenceProperties','simulationType RAS;\nRAS { RASModel kOmegaSST; turbulence on; printCoeffs on; }')
    emit('system/fvSchemes','''ddtSchemes { default steadyState; }
gradSchemes { default cellLimited Gauss linear 1; }
divSchemes { default none; div(phi,U) bounded Gauss upwind; div(phi,k) bounded Gauss upwind;
 div(phi,omega) bounded Gauss upwind; div((nuEff*dev2(T(grad(U))))) Gauss linear; }
laplacianSchemes { default Gauss linear corrected; }
interpolationSchemes { default linear; }
snGradSchemes { default corrected; }
wallDist { method meshWave; }''')
    emit('system/fvSolution','''solvers
{
 p {solver GAMG; smoother GaussSeidel; tolerance 1e-7; relTol 0.02; }
 "(U|k|omega)" {solver smoothSolver; smoother symGaussSeidel; tolerance 1e-8; relTol 0.1;}
}
SIMPLE { nNonOrthogonalCorrectors 0; consistent no; }
relaxationFactors { fields { p 0.24; } equations { ".*" 0.55; } }''')
    for key,a in areas.items():
        active=p['state'] in (('extract','both') if key=='extractor' else ('curtain','both'))
        if key!='extractor':
            zone=p.get('curtains','all')
            active=active and (zone=='all' or (zone=='lateral' and key not in ('fore','aft'))
                  or zone=='ends' and key in ('fore','aft') or zone=='front' and key=='fore'
                  or zone=='rear' and key=='aft')
        a['pa']=(p['fan_pa'] if key=='extractor' else p['jet_pa']) if active else 0.
    xyz=lambda a:'('+' '.join(str(float(x)) for x in a)+')'
    lat=st['crosswind_ms'] if st else 0.
    out_side='sideRight' if lat>0 else 'sideLeft'
    k=max(.003,1.5*(.01*math.hypot(v,lat))**2)
    for field,dim,init,wall in [
        ('U','0 1 -1',xyz([v,lat,0]),'noSlip'),('p','0 2 -2','0','zeroGradient'),
        ('k','0 2 -2',str(k),'kqRWallFunction'),('omega','0 0 -1',str(math.sqrt(k)/.0274),'omegaWallFunction'),
        ('nut','0 2 -1','0','nutkWallFunction')]:
        s=f'dimensions [{dim} 0 0 0 0];\ninternalField uniform {init};\nboundaryField\n{{\n'
        for name in names:
            typ=wall;opts='';value='value uniform '+init+';'
            if name[:-1] in areas:
                typ='cyclic'
                if field=='p':
                    a=areas[name[:-1]];typ='fan'
                    opts=f'patchType cyclic; mode volumeFlowRate; jump uniform 0; jumpTable constant {a["pa"]/1.2:.12g};'
            elif name in ('inlet','outlet','far','sideLeft','sideRight'):
                if field=='nut':typ='calculated'
                elif not v or name in ('outlet',out_side):
                    typ='fixedValue' if field=='p' else 'pressureInletOutletVelocity' if field=='U' else 'inletOutlet'
                    if typ=='inletOutlet':opts='inletValue uniform '+init+';'
                elif name=='far':typ='slip'
                else:typ='zeroGradient' if field=='p' else 'fixedValue'
            elif field=='U':
                value='value uniform (0 0 0);'
                if name=='ground':
                    typ='fixedValue';value='value uniform '+xyz([v,0,0])+';'
                elif name in g['wheels']:
                    w=g['wheels'][name];typ='rotatingWallVelocity'
                    opts='origin '+xyz(w['center_m'])+f'; axis (0 -1 0); omega {v/w["center_m"][2]};'
            s+=f'{name} {{ type {typ}; {opts} {value} }}\n'
        emit('0/'+field,s+'}', 'volVectorField' if field=='U' else 'volScalarField')
    walls=' '.join(n for n in names if n in ('body','housing',*g['wheels']))
    s=f'''application simpleFoam; startFrom startTime; startTime 0; stopAt endTime; endTime {steps};
deltaT 1; writeControl timeStep; writeInterval {steps}; writeFormat ascii; writePrecision 9; runTimeModifiable false;
functions
{{
 loads {{ type forces; libs (forces); patches ({walls}); rho rhoInf; rhoInf 1.2;
   CofR (0 0 0); writeControl timeStep; writeInterval 1; log false; }}
'''
    for key in [n+'0' for n in areas]+['inlet','outlet','far']+(['sideLeft','sideRight'] if lat else []):
        s+=f''' flux_{key} {{ type surfaceFieldValue; libs (fieldFunctionObjects); regionType patch; name {key};
          writeFields false; fields (phi); operation sum; writeControl timeStep; writeInterval 1; log false; }}
'''
    emit('system/controlDict',s+'}')

def build(folder,p,g,body,steps=240,extra=(0.,0.)):
    plan=layout(g,body,p)
    if not plan['valid']:raise ValueError(' / '.join(plan['issues']))
    st=None
    if p.get('ride'):
        st=ride.pose(p['ride'],p['speed_kmh'],g['wheelbase_m'],extra)
        ride.inspect(g,ride.probes(g,body),plan,st,not p.get('road_only'))
    axes,cells,patches,fans,boxes=grid(g,body,p,plan,st)
    probe=probe_slice(axes,cells,plan,p)
    if st:
        x,y,_=plan['extent_m'][0]
        i=int(np.searchsorted(axes[0],x));j=int(np.searchsorted(axes[1],y))
        xx,yy=[(a[1:]+a[:-1])*.5 for a in axes[:2]]
        heights=ride.transform(xx[i:i+36*p['resolution'],None],yy[None,j:j+32*p['resolution']],probe['z_m'],st)[1]
        probe['z_range_m']=[float(heights.min()),float(heights.max())]
    areas,names=write_mesh(folder,axes,cells,patches,fans,st)
    dictionaries(folder,p,g,areas,names,steps,st)
    return dict(plan=plan,boxes=boxes,fans=areas,probe=probe,pose=st,cell_count=int((cells==0).sum()),steps=steps)

def probe_slice(axes,cells,plan,p):
    r=p['resolution'];x,y,_=plan['extent_m'][0]
    i=int(np.searchsorted(axes[0],x));j=int(np.searchsorted(axes[1],y))
    k=2*r-1
    idx=(np.cumsum(cells==0).reshape(cells.shape)-1)[i:i+36*r,j:j+32*r,k]
    if cells[i:i+36*r,j:j+32*r,k].any():raise ValueError('底部探测面遇到障碍物')
    return dict(z_m=float((axes[2][k]+axes[2][k+1])/2),ids=idx.T.tolist())
