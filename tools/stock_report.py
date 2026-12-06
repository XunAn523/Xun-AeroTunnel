"""Bundle CFD wall pressure, original polygon edges, verified low tracks and volume samples."""
from report_cayman import ROOT,collect,charts
from analyze_cayman import triangles,vtp,vtk_to_numpy
from floor_samples import sample
from floor_evidence import inspect_floor
from cayman_geometry import DIGEST
from hashlib import sha256
import numpy as np
import base64, json, sys, shutil
from pathlib import Path

def encode(a,dtype):
    return base64.b64encode(np.ascontiguousarray(a,dtype).tobytes()).decode()

def wall_data(cache,out,geom,speed=30.):
    path=next((cache/'VTK').rglob('boundary.vtp'))
    pts,t,p=triangles(path,'p')
    orig=vtp(path)
    # Preserve original polygons for the wireframe. Filling Cp is the only triangulation.
    if not np.array_equal(vtk_to_numpy(orig.GetPoints().GetData()),pts):
        raise ValueError('Unexpected point reordering')
    off=vtk_to_numpy(orig.GetPolys().GetOffsetsArray())
    ids=vtk_to_numpy(orig.GetPolys().GetConnectivityArray())
    nxt=np.roll(ids,-1);nxt[off[1:]-1]=ids[off[:-1]]
    edges=np.unique(np.sort(np.column_stack((ids,nxt)),axis=1),axis=0)
    import re
    bd=(cache/'constant/polyMesh/boundary').read_text()
    count=int(re.search(r'\bbody\s*\{[^}]*nFaces\s+(\d+)',bd)[1])
    # Export patch order is checked independently against each patch's yPlus.
    height=float(pts[ids[:off[count]],2].min())
    if abs(height-geom['actual_m']['clearance'])>.015:raise ValueError('Check patch order or clearance')
    return dict(x=encode(np.rint(pts*10000),'<i2'),i=encode(t,'<u4'),edges=encode(edges,'<u4'),
                cp=encode(p/(.5*speed**2),'<f4')),len(t),len(off)-1,height,(None if geom.get('inputs') else inspect_floor(cache,out,pts,t,geom))

def rakes(cache,steps):
    sets=sorted((cache/'postProcessing/sets').glob('*/'+str(steps)+'/**/*.vtp'))
    low=[];upper=[];rejected=0;sources=0
    for f in sets:
        g=vtp(f)
        pos=vtk_to_numpy(g.GetPoints().GetData())
        u=vtk_to_numpy(g.GetPointData().GetArray('U'))
        ids=vtk_to_numpy(g.GetLines().GetConnectivityArray())
        offsets=vtk_to_numpy(g.GetLines().GetOffsetsArray())
        floor=f.parents[1].name.startswith('floor')
        sources+=int(floor)
        for i,j in zip(offsets[:-1],offsets[1:]):
            take=ids[i:j]
            take=take[(pos[take,0]>=-3.1)&(pos[take,0]<4.7)]
            if len(take)<2:continue
            p=pos[take];vel=np.linalg.norm(u[take],axis=1)
            s=np.r_[0.,np.cumsum(np.linalg.norm(np.diff(p,axis=0),axis=1))]
            if not np.isfinite(s[-1]) or not np.all(np.isfinite(vel)):raise ValueError(f)
            if s[-1]<.1:continue
            # Use the measured path, not just its starting position, to classify tracks.
            in_gap=(abs(p[:,1])<.65)&(p[:,2]>.0001)&(p[:,2]<.20)
            passes=all(np.any(in_gap & (np.abs(p[:,0]-x)<.055)) for x in [-1.,0.,1.])
            if floor and not passes:
                rejected+=1
                continue
            grid=np.linspace(0,s[-1],min(650,max(30,int(s[-1]/.016))))
            array=np.column_stack([np.interp(grid,s,a) for a in [*p.T,vel]])
            (low if passes else upper).append(encode(array,'<f4'))
    if not upper or not low:raise ValueError('Missing airflow paths')
    rng=np.random.default_rng(51)
    rng.shuffle(low);rng.shuffle(upper)
    return upper,low,len(sets),sources,rejected

def viewer(cache,out,m,d):
    step=m['step_window'][1]
    geom=json.loads((cache/'geometry.json').read_text())
    wall,nt,nf,min_wall,heights=wall_data(cache,out,geom)
    lines,low,files,sources,rejected=rakes(cache,step)
    new='floor' in geom
    variant=geom.get('variant')
    if variant:
        m.update(variant=variant,part_checks=json.loads((cache/'part_checks.json').read_text()),profile_id='cayman-108-v1')
        if set(variant['parameters'])-m['part_checks'].keys():raise ValueError('Missing part validation')
        from calibrate import raster
        import trimesh
        pixels=np.zeros((4400,3000),bool)
        for k in geom['stl_sha256']:
            mesh=trimesh.load_mesh(cache/'constant/triSurface'/(k+'.stl'))
            raster((np.array(mesh.vertices)[:,1:]+[1.1,0])*2000-.5,np.asarray(mesh.faces),pixels)
        m['variant_projected_area_m2']=float(pixels.sum()/4000000)
    if m['source_sha256']!=DIGEST or abs(m['wheelbase_m']-2.415)>1.e-5 or (not variant and len(lines)<150):
        raise ValueError('Check car and field data')
    if new and (sources!=17 or files!=31 or (not variant and len(low)<50)):raise ValueError((files,sources,len(low)))
    sections=sample(cache,out,step)
    m['floor_agreement']=heights
    m['mesh_clearance_m']=min_wall
    m.update(streamlines=len(lines)+len(low),underbody_tracks=len(low),seed_rakes=files,
             floor_rakes=sources,unclassified_low_seeds=rejected,viewer_triangles=nt,wall_faces=nf,
             underbody=sections,clearance_m=geom['actual_m']['clearance'],floor_geometry=geom.get('floor'))
    (out/'summary.json').write_text(json.dumps(m,indent=2,allow_nan=False))
    print('Boundary',nf,'rakes',files,'upper',len(lines),'floor',len(low),flush=True)
    keys=['Cd','Cl','front_down_N','rear_down_N']
    inputs=dict(meta=m,wall=wall,lines=lines,low=low,series={key:np.asarray(d[key]).round(8).tolist() for key in keys})
    template=(ROOT/'viewer/layout.html').read_text(encoding='utf8')
    notice=(ROOT/'viewer/THREE-LICENSE.txt').read_text(encoding='utf8')
    template=template.replace('</head>','<!-- '+notice+' -->\n</head>')
    js=(ROOT/'viewer/build/app.js').read_text(encoding='utf8').replace('</script','<\\/script')
    html=template.replace('__DATA__',json.dumps(inputs,allow_nan=False,separators=(',',':'))).replace('__APP__',js)
    if variant:
        html=html.replace('<h2>Cayman S</h2>','<h2>Cayman S · '+ ' + '.join({'rear_wing':'尾翼','rear_diffuser':'扩散器','front_canard':'前风刃','custom_stl':'自定义 STL'}[k.split('__')[0]] for k in variant['parameters'])+'</h2>')
        html=html.replace('</head>','<style>*{border-radius:0!important;box-shadow:none!important}</style></head>')
    (out/'Cayman.html').write_text(html,encoding='utf8')

def render(cache,out,m,d):
    charts(cache,out,m,d)
    viewer(cache,out,m,d)
def finalize(tag):
    collect(tag,1000,render)
    out=ROOT/'results'/tag
    files={}
    for path in sorted(out.iterdir()):
        if path.is_file() and path.name!='checksums.json':
            with path.open('rb') as fp:
                h=sha256()
                for block in iter(lambda:fp.read(1048576),b''):h.update(block)
            files[path.name]=h.hexdigest()
    (out/'checksums.json').write_text(json.dumps(files,indent=2))
    if tag=='cayman-qv8oi07i':
        (ROOT/'underbody-archive.json').write_text(json.dumps({tag:files['case.zip']},indent=2))
    print(files['case.zip'])
if __name__=='__main__':finalize(sys.argv[1])
