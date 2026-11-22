"""Read a completed v2412 case. Cross-check dimensional forces, moments and balance."""
from pathlib import Path
import re
import json
import csv
import numpy as np
from vtkmodules.vtkIOGeometry import vtkOpenFOAMReader
from vtkmodules.util.numpy_support import vtk_to_numpy


def window(a):
    return dict(mean=float(a[-100:].mean()),sd=float(np.std(a[-100:],ddof=1)),
                drift=float(a[-100:].mean()-a[-200:-100].mean()),
                low=float(a[-100:].min()),high=float(a[-100:].max()))

def get_data(case,out,steps=500,speed=30.):
    if steps<1000:raise ValueError('insufficient steps')
    geom=json.loads((case/'geometry.json').read_text())
    loads=case/'postProcessing'
    def table(file):
        d=np.loadtxt(loads/file)
        if len(d)!=steps or not np.isfinite(d).all() or not np.array_equal(d[:,0],np.arange(1,steps+1)):
            raise ValueError(file)
        return d
    a=table('car/0/coefficient.dat')
    header=next(l[1:].split() for l in (loads/'car/0/coefficient.dat').read_text().splitlines() if l.startswith('# Time'))
    data=dict(zip(header,a.T))
    f=table('loads/0/force.dat')
    m=table('loads/0/moment.dat')
    dynamic_pressure=.6*speed*speed
    ref=dynamic_pressure*geom['area_m2']
    l=geom['wheelbase_m']
    data['drag_N']=f[:,1];data['lift_N']=f[:,3];data['pitch_Nm']=m[:,2]
    data['front_down_N']=-f[:,3]/2-m[:,2]/l
    data['rear_down_N']=-f[:,3]/2+m[:,2]/l
    errors={}
    for key,v in [('Cd',f[:,1]/ref),('Cl',f[:,3]/ref),('CmPitch',m[:,2]/(ref*l)),
                  ('Cl(f)',-data['front_down_N']/ref),('Cl(r)',-data['rear_down_N']/ref)]:
        errors[key]=float(np.max(abs(data[key]-v)))
    if max(errors.values())>1e-6:raise ValueError(errors)
    flux={}
    for patch in ['inlet','outlet','body','ground','fl','fr','rl','rr']:
        flux[patch]=table(f'flux_{patch}/0/surfaceFieldValue.dat')[:,1]
        data['phi_'+patch+'_m3s']=flux[patch]
    if not np.all(flux['inlet']<0): raise ValueError('Inlet orientation')
    data['relative_imbalance']=np.abs(sum(flux.values()))/np.abs(flux['inlet'])
    log=(case/'log.simpleFoam').read_text(errors='replace')
    if not re.search(r'^End\s*$',log,re.M) or re.search('FOAM FATAL|MPI_ABORT|Floating point exception \\(core',log):
        raise ValueError('Incomplete solve')
    residuals={}
    for key in ['Ux','Uy','Uz','p','k','epsilon']:
        vec=np.array([float(x) for x in re.findall("Solving for "+key+r", Initial residual = ([^,]+),",log)])
        if vec.shape!=(steps,) or not np.isfinite(vec).all() or np.any(vec<0):raise ValueError(key)
        data['res_'+key]=vec
        residuals[key]=float(np.median(vec[-100:]))
    with (out/'iterations.csv').open('w',encoding='utf-8-sig',newline='') as fp:
        w=csv.writer(fp);w.writerow(data);w.writerows(zip(*data.values()))
    stats={k:window(data[k]) for k in ['Cd','Cl','Cl(f)','Cl(r)','CmPitch','Cs','drag_N','lift_N','pitch_Nm','front_down_N','rear_down_N']}
    q=(case/'log.quality').read_text()
    ext=(case/'log.ext').read_text()
    cells=int(re.search(r'\bcells:\s+(\d+)',q)[1])
    reader=vtkOpenFOAMReader()
    reader.SetFileName(str((case/'case.foam').resolve()))
    reader.UpdateInformation()
    if steps not in vtk_to_numpy(reader.GetTimeValues()):raise ValueError("No reconstructed time")
    reader.UpdateTimeStep(float(steps))
    grid=reader.GetOutput().GetBlock(0)
    if cells!=grid.GetNumberOfCells():raise ValueError("Mismatched cell count")
    ranges={}
    for k in ('p','U','k','epsilon'):
        val=vtk_to_numpy(grid.GetCellData().GetArray(k))
        if len(val)!=cells or not np.isfinite(val).all():raise ValueError(k)
        if k=='U':val=np.linalg.norm(val,axis=1)
        ranges[k]=[float(val.min()),float(val.max())]
    if ranges['k'][0]<0 or ranges['epsilon'][0]<=0:raise ValueError('nonphysical turbulence')
    filter_rms=np.array([float(x) for x in re.findall(r'^filterRms = (\S+)',log,re.M)])
    if len(filter_rms)!=steps or not np.isfinite(filter_rms).all():raise ValueError('filter logs')
    effect=float(filter_rms[-100:].max()/speed)
    mass=float(np.max(data['relative_imbalance'][-100:]))
    yp={}
    for line in (loads/'yPlus/0/yPlus.dat').read_text().splitlines():
        row=line.split()
        if len(row)==5 and row[0]==str(steps):yp[row[1]]=list(map(float,row[2:]))
    if 'body' not in yp:raise ValueError('missing wall statistics')
    checks=dict(checkMesh_fv='Mesh OK.' in q,checkMesh_allGeometry='Mesh OK.' in ext and 'Number of regions: 1 (OK)' in ext,
        filter_correction=effect<1.e-5 and not np.any(filter_rms[-200:]),flux=mass<1e-6,force_balance=max(errors.values())<=1e-6,drag_positive=stats['Cd']['low']>0,
        residual_pass=all(v<(1e-4 if k=='p' else 1e-5) for k,v in residuals.items()))
    loads_pass={k:abs(stats[k]['drift'])<=(.001 if k=='Cd' else .003) and stats[k]['sd']<=(.002 if k=='Cd' else .005)
                for k in ['Cd','Cl','Cl(f)','Cl(r)']}
    checks['loads']=all(loads_pass.values())
    report=dict(case=case.name,engineering_release=False,scope='numerical_screening',cells=cells,
        checks=checks,loads_pass=loads_pass,stats=stats,median_residuals=residuals,volume_ranges=ranges,
        area_m2=geom['area_m2'],wheelbase_m=l,max_flux_error_100=mass,max_force_coefficient_errors=errors,
        y_plus=yp,max_filter_fraction=effect,eligible=all(checks.values()),reasons=[k for k,v in checks.items() if not v])
    (out/'quality.json').write_text(json.dumps(report,allow_nan=False,indent=2))
    return report

if __name__=='__main__':
    import sys
    from train_worker import BASE
    tag=sys.argv[1]
    if not re.fullmatch('q6-[0-9a-f]{14}',tag):raise ValueError(tag)
    case=BASE/tag
    c=json.loads((case/'condition.json').read_text())
    if c['tag']!=tag:raise ValueError('mismatched run')
    print(get_data(case,case,c['steps'],c['kmh10']/36)['checks'])
