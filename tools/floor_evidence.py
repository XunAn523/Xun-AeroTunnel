"""Compare the solved wall to the original undertray at corresponding XY sites."""
import csv, json, zipfile, hashlib
from pathlib import Path
import numpy as np
import trimesh

ROOT=Path(__file__).resolve().parents[1]
def inspect_floor(cache,out,xyz,tri,geom):
    pairs=cache/'floor_source.csv'
    if not pairs.exists():pairs=ROOT/'work/underbody/height_checks.csv'
    if not pairs.is_file():
        raise ValueError('Run tools/underbody.py to rebuild matched floor samples')
    d=np.genfromtxt(pairs,delimiter=',',names=True)
    current='floor' in geom
    if current and len(d)!=geom['floor']['height_pairs']:raise ValueError('Changed donor')
    origins=np.c_[d['calibrated_x'],d['calibrated_y'],np.zeros(len(d))]
    wall=trimesh.Trimesh(xyz,tri,process=False)
    targets,ids,_=wall.ray.intersects_location(origins,np.tile([0.,0.,1.],(len(d),1)),multiple_hits=False)
    if len(ids)!=len(d) or len(np.unique(ids))!=len(d):raise ValueError('Floor was not continuous at sample sites')
    actual=np.zeros(len(d));actual[ids]=targets[:,2]
    diff=1000*(actual-d['z_obj'])
    if not np.isfinite(diff).all():raise ValueError('Invalid road height')
    if 'variant' in geom:
        changed=np.zeros(len(diff),dtype=bool)
        v=geom['variant']
        if 'rear_diffuser' in v['mounts']:
            changed=(d['calibrated_x']>v['mounts']['rear_diffuser']['ramp_x'][0]-.03)&(abs(d['calibrated_y'])<v['parameters']['rear_diffuser']['width_mm']/2000+.03)
        if np.percentile(abs(diff[~changed]),95)>1:raise ValueError('Unexpected floor change outside the mount')
    stats={'samples':len(diff),'median_signed_mm':float(np.median(diff)),
        'median_abs_mm':float(np.median(abs(diff))),'p95_abs_mm':float(np.percentile(abs(diff),95)),
        'peak_abs_mm':float(np.max(abs(diff))),'minimum_sampled_height_m':float(np.min(actual))}
    if 'variant' in geom:
        stats.update(excluded_design_zone=int(changed.sum()),unmodified_p95_mm=float(np.percentile(abs(diff[~changed]),95)))
    print('Undertray correspondence',stats,flush=True)
    if current:
        with (out/'height_checks.csv').open('w',newline='') as fp:
            w=csv.writer(fp);w.writerow([*d.dtype.names,'z_solved_wall','wall_minus_obj_mm'])
            w.writerows([*list(r),round(z,8),round(de,5)] for r,z,de in zip(d,actual,diff))
        attribution=dict(source=geom['source'],sha256=geom['source_sha256'],author='Nieve5677',
            reference='https://sketchfab.com/3d-models/porsche-cayman-s-2011-be2ffcfb789a40c5b8ebaa23c880caf6',
            license='https://creativecommons.org/licenses/by/4.0/',
            note='Source and license according to download history. Modified, closed CFD surfaces. Body uses original floor elevation and calibrated wheelbase. Wheels approximate rolling contact. Metres, flow +X, up +Z.')
        if 'variant' in geom:
            attribution['note']='Cayman variant with parameterized parts. See geometry.json variant and part_checks.json. Reference area fixed for comparison. Metres, flow +X, up +Z.'
        with zipfile.ZipFile(out/'geometry.zip','w',compression=zipfile.ZIP_DEFLATED) as pack:
            for k,v in geom['stl_sha256'].items():
                stl=cache/'constant/triSurface'/(k+'.stl')
                if hashlib.sha256(stl.read_bytes()).hexdigest()!=v:raise ValueError(stl)
                pack.write(stl,stl.name)
            if 'variant' in geom:pack.write(cache/'part_checks.json','part_checks.json')
            pack.write(cache/'geometry.json','geometry.json')
            pack.write(out/'height_checks.csv','height_checks.csv')
            pack.writestr('attribution.json',json.dumps(attribution,indent=2))
    return stats
