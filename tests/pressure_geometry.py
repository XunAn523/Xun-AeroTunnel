"""Analytic planar patch with a linear field, offset, reversed normals and a missing region."""
import base64,numpy as np
from app.pressure_map import project

def wall(x,cp,reverse=False):
    def b(v,d):return base64.b64encode(np.asarray(v,d).tobytes()).decode()
    return dict(x=b(np.rint(np.array(x)*1e4),'<i2'),cp=b(cp,'<f4'),i=b([0,2,1] if reverse else [0,1,2],'<u4'))

def main():
    a=wall([[0,0,0],[1,0,0],[0,1,0]],[0,1,2])
    points=np.array([[.1,.1,.005],[.6,.1,.005],[.1,.6,.005]])
    b=wall(points,[.4,.9,1.4])
    result=project(a,b,540)
    assert result['matched_vertices']==3
    assert abs(result['regions']['整车']['mean_dp_Pa']-54)<1.e-4
    assert abs(result['median_distance_mm']-5)<1.e-6
    for bad in [wall(points,[.4,.9,1.4],True),wall(points+[0,0,.05],[0,0,0])]:
        result=project(a,bad,540)
        assert result['matched_vertices']==0 and result['regions']['整车']['mean_dcp'] is None
    assert project(a,a,540)['regions']['整车']['mean_abs_dcp']==0
    print('PASS linear interpolation, pressure units, normal gate, distance gate, identity')

if __name__=='__main__':main()
