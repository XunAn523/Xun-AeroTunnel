from app.spec import *
if __name__=='__main__':
    import numpy,scipy,trimesh,manifold3d,vtk,numba
    assert sha(ROOT/'work/underbody/body.stl')==BODY
    print('Cayman geometry, VTK, Trimesh, Manifold and NumPy OK')