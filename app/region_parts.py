"""Resolve merged patches against the actual assembly and stock STL surfaces."""
import json,sys,numpy as np
from pathlib import Path
from vtkmodules.vtkIOGeometry import vtkSTLReader
from vtkmodules.vtkCommonDataModel import vtkStaticCellLocator
from vtkmodules.vtkCommonCore import reference

def locator(name):
    reader=vtkSTLReader()
    reader.SetFileName(name);reader.Update()
    if not reader.GetOutput().GetNumberOfCells():raise ValueError('零件三角面不可用')
    loc=vtkStaticCellLocator()
    loc.SetDataSet(reader.GetOutput());loc.BuildLocator()
    return loc

def identify(folder):
    args=json.loads((folder/'parts.json').read_text(encoding='utf8'))
    pos=np.load(folder/'candidate.npy')
    result=np.zeros(len(pos),dtype='uint16')
    best=np.full(len(pos),np.inf)
    stock=locator(args['stock'])
    cell,sub,ds=reference(0),reference(0),reference(0.)
    tmp=[0.,0.,0.]
    for i,file in enumerate(args['parts'],1):
        part=locator(file)
        lo,hi=np.array(part.GetDataSet().GetBounds()).reshape(3,2).T
        for j in np.flatnonzero(np.all((pos[:,:3]>lo-.024)&(pos[:,:3]<hi+.024),axis=1)):
            pt=pos[j,:3]
            part.FindClosestPoint(pt,tmp,cell,sub,ds)
            d=float(ds)**.5
            if d>pos[j,3] or d>=best[j]:continue
            stock.FindClosestPoint(pt,tmp,cell,sub,ds)
            if float(ds)**.5>d+.0005:
                best[j]=d;result[j]=i
    np.save(folder/'matched.npy',result)

if __name__=='__main__':identify(Path(sys.argv[1]))
