"""Read a completed v2412 case. Cross-check dimensional forces, moments and balance."""
from pathlib import Path
import re
import json
import csv
import numpy as np
from vtkmodules.vtkIOGeometry import vtkOpenFOAMReader
from vtkmodules.vtkIOXML import vtkXMLPolyDataReader
from vtkmodules.vtkFiltersCore import vtkTriangleFilter, vtkCellDataToPointData
from vtkmodules.util.numpy_support import vtk_to_numpy
from mesh_audit import inspect

def window(a):
    return dict(mean=float(a[-100:].mean()),sd=float(np.std(a[-100:],ddof=1)),
                drift=float(a[-100:].mean()-a[-200:-100].mean()),
                low=float(a[-100:].min()),high=float(a[-100:].max()))

def get_data(case,out,steps=500,speed=30.):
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
    for key in ['Ux','Uy','Uz','p','k','omega']:
        vec=np.array([float(x) for x in re.findall("Solving for "+key+r", Initial residual = ([^,]+),",log)])
        if vec.shape!=(steps,) or not np.isfinite(vec).all():raise ValueError(key)
        data['res_'+key]=vec
        residuals[key]=float(np.median(vec[-100:]))
    with (out/'iterations.csv').open('w',encoding='utf-8-sig',newline='') as fp:
        w=csv.writer(fp);w.writerow(data);w.writerows(zip(*data.values()))
    stats={k:window(data[k]) for k in ['Cd','Cl','Cl(f)','Cl(r)','CmPitch','Cs','drag_N','lift_N','pitch_Nm','front_down_N','rear_down_N']}
    q=(case/'log.quality').read_text()
    ext=(case/'log.extended').read_text()
    cells=int(re.search(r'\bcells:\s+(\d+)',q)[1])
    reader=vtkOpenFOAMReader()
    reader.SetFileName(str((case/'Cayman.foam').resolve()))
    reader.UpdateInformation()
    if steps not in vtk_to_numpy(reader.GetTimeValues()):raise ValueError("No reconstructed time")
    reader.UpdateTimeStep(float(steps))
    grid=reader.GetOutput().GetBlock(0)
    if cells!=grid.GetNumberOfCells():raise ValueError("Mismatched cell count")
    ranges={}
    for k in ('p','U','k','omega'):
        val=vtk_to_numpy(grid.GetCellData().GetArray(k))
        if len(val)!=cells or not np.isfinite(val).all():raise ValueError(k)
        if k=='U':val=np.linalg.norm(val,axis=1)
        ranges[k]=[float(val.min()),float(val.max())]
    stages=json.loads((case/'stages.json').read_text())
    metrics=dict(case=case.name,scope='pilot_only',engineering_release=False,source_sha256=geom['source_sha256'],
             area_m2=geom['area_m2'],wheelbase_m=l,speed_mps=speed,density_kg_m3=1.2,
             dynamic_pressure_Pa=dynamic_pressure,cells=cells,step_window=[steps-99,steps],stats=stats,volume_ranges=ranges,
             checkMesh_fv='Mesh OK.' in q,checkMesh_allGeometry='Mesh OK.' in ext,face_plane_diagnostic=inspect(case),
             peak_nonorthogonality_deg=float(re.search(r'non-orthogonality Max:\s+([\d.]+)',q)[1]),
             peak_skewness=float(re.search(r'Max skewness = ([\d.]+)',q)[1]),
             max_force_coefficient_errors=errors,median_residuals=residuals,
             residual_pass=all(v<(1e-4 if k=='p' else 1e-5) for k,v in residuals.items()),
             max_flux_error_100=float(np.max(data['relative_imbalance'][-100:])),
             loads_pass={k:abs(stats[k]['drift'])<=(.001 if k=='Cd' else .003) and stats[k]['sd']<=(.002 if k=='Cd' else .005)
                         for k in ['Cd','Cl','Cl(f)','Cl(r)']},
             solver_s=next(stage['elapsed_s'] for stage in stages if stage['log']=='log.simpleFoam'),
             y_plus={},requested_prism_layers=4 if re.search(r'addLayers\s+true', (case/'system/snappyHexMeshDict').read_text()) else 0)
    yp=loads/'yPlus/0/yPlus.dat'
    for line in yp.read_text().splitlines():
        row=line.split()
        if len(row)==5 and row[0]==str(steps):
            metrics['y_plus'][row[1]]=dict(zip(['min','max','mean'],map(float,row[2:])))
    from vtkmodules.vtkFiltersVerdict import vtkCellSizeFilter
    bnd=vtp(next((case/'VTK').rglob("boundary.vtp")))
    sizes=vtkCellSizeFilter();sizes.SetInputData(bnd);sizes.Update()
    surf=vtk_to_numpy(sizes.GetOutput().GetCellData().GetArray("Area"))
    wall=vtk_to_numpy(bnd.GetCellData().GetArray("yPlus"))
    if np.any(surf<=0) or not np.isfinite(wall).all():raise ValueError("Invalid boundary data")
    names=(case/'constant/polyMesh/boundary').read_text()
    start=0
    for name in ['body','fl','fr','rl','rr']:
        count=int(re.search(r'\b'+name+r'\s*\{[^}]*nFaces\s+(\d+)',names)[1])
        sl=slice(start,start+count)
        weights=surf[sl]
        vals=wall[sl]
        if not np.isclose(vals.mean(),metrics['y_plus'][name]['mean'],rtol=1e-4):
            raise ValueError("Check VTK patch order")
        metrics['y_plus'][name]['area_fraction_30_100']=float(np.average((vals>=30)&(vals<=100),weights=weights))
        start+=count
    if start!=len(wall):raise ValueError("Unexpected wall patches")
    metrics['area_fraction_30_100']=float(np.average((wall>=30)&(wall<=100),weights=surf))
    (out/'summary.json').write_text(json.dumps(metrics,indent=2,allow_nan=False))
    return metrics,data

def vtp(path):
    r=vtkXMLPolyDataReader();r.SetFileName(str(path));r.Update()
    g=r.GetOutput()
    if g.GetNumberOfPoints()==0:raise ValueError(path)
    return g

def triangles(path,field):
    g=vtp(path)
    cv=vtkCellDataToPointData()
    if not g.GetPointData().HasArray(field):
        cv.SetInputData(g);cv.Update();g=cv.GetOutput()
    a=vtkTriangleFilter();a.SetInputData(g);a.Update()
    g=a.GetOutput()
    pos=vtk_to_numpy(g.GetPoints().GetData()).copy()
    idx=vtk_to_numpy(g.GetPolys().GetConnectivityArray()).reshape(-1,3).copy()
    val=vtk_to_numpy(g.GetPointData().GetArray(field)).copy()
    if not np.isfinite(val).all() or not np.isfinite(pos).all():raise ValueError(field)
    return pos,idx,val
