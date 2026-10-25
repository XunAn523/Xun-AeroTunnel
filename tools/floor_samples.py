"""Sample the solved volume independently of the streamline integration."""
import csv,json,sys
from pathlib import Path
import numpy as np
from vtkmodules.vtkIOGeometry import vtkOpenFOAMReader
from vtkmodules.vtkCommonDataModel import vtkStaticCellLocator
from vtkmodules.util.numpy_support import vtk_to_numpy

def sample(cache,out,steps=1000,reference_speed=30.):
    kinematic_q=.5*reference_speed**2
    spec=json.loads((cache/'geometry.json').read_text())
    reader=vtkOpenFOAMReader()
    reader.SetFileName(str((cache/'Cayman.foam').resolve()));reader.UpdateInformation()
    if steps not in vtk_to_numpy(reader.GetTimeValues()):raise ValueError('Missing time')
    reader.UpdateTimeStep(float(steps))
    grid=reader.GetOutput().GetBlock(0)
    locator=vtkStaticCellLocator();locator.SetDataSet(grid);locator.BuildLocator()
    u=vtk_to_numpy(grid.GetCellData().GetArray('U'))
    p=vtk_to_numpy(grid.GetCellData().GetArray('p'))
    xlist=[-1.80,-1.20,-.60,0.,.60,1.20,1.80]
    # Equal-area midpoint sampling on a fixed-width sub-window wholly in air.
    top=.14 if spec.get('floor') else .09
    if spec.get('inputs'):top=min(.14,round((spec['actual_m']['clearance']-.0225)/.005)*.005)
    ny,nz=50,round(top/.005)
    yy=-.5+(np.arange(ny)+.5)/ny
    zz=(np.arange(nz)+.5)*top/nz
    results=[]
    with (out/'underbody.csv').open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.writer(f)
        w.writerow(['x_m','y_m','z_m','cell_id','Ux_m_s','Uy_m_s','Uz_m_s','speed_m_s','p_Pa','Cp'])
        for x in xlist:
            pairs=[(y,z) for y in yy for z in zz]
            ids=np.array([locator.FindCell([x,y,z]) for y,z in pairs])
            if np.any(ids<0):
                if 'variant' not in spec and 'inputs' not in spec:raise ValueError(f'Missing flow cells at x={x}')
                results.append(dict(x_m=x,available=False,mean_speed_mps=None,partial_Q_m3s=None,
                    excluded_points=int(np.count_nonzero(ids<0)),reason='采样窗口超出流体域'))
                continue
            vel=u[ids].astype(float);speed=np.linalg.norm(vel,axis=1)
            if not np.isfinite(vel).all() or not np.isfinite(p[ids]).all():raise ValueError('Invalid field')
            for (y,z),k,a,b in zip(pairs,ids,vel,speed):
                w.writerow([x,round(y,5),round(z,5),k,*np.round(a,6),round(b,6),round(float(p[k])*1.2,6),round(float(p[k])/kinematic_q,7)])
            # Count actual sampled cells in a single column at the middle of the car.
            line={locator.FindCell([x,.0037,float(z)]) for z in np.arange(.0005,top,.001)}
            if -1 in line:raise ValueError('Air passage interrupted')
            results.append(dict(x_m=x,unique_cells=len(np.unique(ids)),column_cells=len(line),
                   mean_speed_mps=float(speed.mean()),min_speed_mps=float(speed.min()),max_speed_mps=float(speed.max()),
                   mean_Ux_mps=float(vel[:,0].mean()),forward_fraction=float(np.mean(vel[:,0]>0)),
                   partial_Q_m3s=float(vel[:,0].mean()*top),mean_Cp=float(p[ids].mean()/kinematic_q)))
    return dict(method='Equal-area midpoint quadrature of cell U and p in a fixed sub-window, not total underbody flux',
                width_m=1.,height_m=top,points_per_station=ny*nz,step=steps,stations=results)

if __name__=='__main__':
    cache=Path(sys.argv[1]);dest=Path(sys.argv[2]);dest.mkdir(exist_ok=True,parents=True)
    a=sample(cache,dest)
    for row in a['stations']:print(row['x_m'],row['column_cells'],row['mean_speed_mps'],row['partial_Q_m3s'])
