"""Collect fields from the finished WSL case, using the vehicle's own reference geometry."""
from app.spec import *
from app.vehicle_compute import WSROOT
import re,shutil,sys,zipfile,tempfile
sys.path.insert(0,str(ROOT/'tools'))
from analyze_cayman import get_data
from stock_report import rakes,wall_data,sample

def archive(dest,folder):
    with zipfile.ZipFile(dest,'w',zipfile.ZIP_DEFLATED,compresslevel=3) as z:
        for f in sorted(folder.rglob('*')):
            if f.is_file():z.write(f,'vehicle/'+f.relative_to(folder).as_posix())

def render(vid,jid,tag,aid=''):
    if not re.fullmatch('flow-[a-z0-9-]{6,40}',jid) or not re.fullmatch('cayman-[a-z0-9_]{8}',tag) or not re.fullmatch('[a-z0-9-]{3,50}',vid):raise ValueError('Invalid case')
    source=WSROOT/tag
    folder=DATA/'vehicle-runs'/jid
    if aid and not re.fullmatch('asm-[0-9a-f]{16}',aid):raise ValueError('Invalid assembly')
    condition=decode(source/'condition.json') if (source/'condition.json').exists() else None
    speed=condition['kmh10']/36 if condition else 30.
    geom=ASSEMBLIES/aid if aid else ROOT/'work/underbody' if vid=='cayman-987-2' else DATA/'vehicles'/vid
    if not (source/'Cayman.foam').exists() or sha(source/'geometry.json')!=sha(geom/'geometry.json'):raise ValueError('Incomplete or wrong vehicle')
    out=folder/'result'
    out.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        cache=Path(tmp)
        for k in ['0','system','constant/polyMesh','constant/triSurface','1000','postProcessing','VTK']:
            shutil.copytree(source/k,cache/k)
        for f in source.iterdir():
            if f.is_file():shutil.copyfile(f,cache/f.name)
        for k in ['turbulenceProperties','transportProperties']:
            shutil.copyfile(source/'constant'/k,cache/'constant'/k)
        g=decode(cache/'geometry.json')
        m,d=get_data(cache,out,1000,speed)
        wall,nt,nf,h,_=wall_data(cache,out,g,speed)
        lines,low,files,sources,rejected=rakes(cache,1000)
        if not m['checkMesh_fv'] or files!=31 or sources!=17:raise ValueError('Incomplete mesh or streamlines')
        m.update(case=jid,vehicle_id=vid,vehicle_name=condition['vehicle_name'] if condition else g['inputs']['name'],profile_id='road-speed-v1' if condition else 'road-108-v1',yaw_deg=0,
                 mesh_clearance_m=h,streamlines=len(lines)+len(low),underbody_tracks=len(low),
                 viewer_triangles=nt,wall_faces=nf,seed_rakes=files,floor_rakes=sources,unclassified_low_seeds=rejected,
                 underbody=sample(cache,out,reference_speed=speed),clearance_m=g['actual_m']['clearance'],floor_geometry=g['floor'])
        if condition:
            m['condition']=condition
            encode(out/'condition.json',condition)
        if aid:
            v=g['variant']
            if v['assembly_id']!=aid or v.get('vehicle_id','cayman-987-2')!=vid:raise ValueError('Invalid installed parts')
            checks=decode(cache/'part_checks.json')
            if set(v['parameters'])-set(checks):raise ValueError('PART_UNRESOLVED')
            m.update(variant=v,part_checks=checks)
            import numpy as np,trimesh
            from tools.cayman_geometry import raster
            pixels=np.zeros((5600,4000),bool)
            for name in g['stl_sha256']:
                body=trimesh.load_mesh(geom/(name+'.stl'))
                raster((np.array(body.vertices)[:,1:]+[1.4,0])*2000-.5,np.asarray(body.faces),pixels)
            m['variant_projected_area_m2']=float(pixels.sum()/4000000)
        encode(out/'summary.json',m)
        encode(out/'scene.json',dict(meta=m,wall=wall,lines=lines,low=low,
                series={k:d[k].round(8).tolist() for k in ['Cd','Cl','front_down_N','rear_down_N']}))
        print(m['vehicle_name'],m['cells'],m['stats']['lift_N'],flush=True)
        archive(out/'case.zip',cache)
        with zipfile.ZipFile(out/'geometry.zip','w',zipfile.ZIP_DEFLATED) as z:
            for k in ['geometry.json',*[key+'.stl' for key in g['stl_sha256']],*(['checks.json']+[name+'.stl' for name in g['variant']['parameters']] if aid else [])]:z.write(geom/k,k)
    encode(out/'checksums.json',{p.name:sha(p) for p in out.iterdir() if p.name!='checksums.json'})
if __name__=='__main__':render(*sys.argv[1:])
