"""Generate a new calibrated external mesh with smaller near-wall cells."""
import cayman_case as case
from pathlib import Path
import os
def configure():
    p=Path('system/snappyHexMeshDict')
    s=p.read_text()
    for a,b in [('maxNonOrtho 61','maxNonOrtho 57'),('Skewness 3.6','Skewness 3.2'),
                ('expansionRatio 1.2; finalLayerThickness 0.32; minThickness 0.12;',
                 'expansionRatio 1.28; finalLayerThickness 0.215; minThickness 0.095;'),
                ('nLayerIter 40','nLayerIter 25'),('featureAngle 55','featureAngle 48'),
                ('nSmoothPatch 4','nSmoothPatch 6'),('minFaceWeight 0.06','minFaceWeight 0.052'),
                ('minDeterminant 0.003','minDeterminant 0.004'),('nSmoothNormals 3','nSmoothNormals 5')]:
        if a not in s:raise ValueError(a)
        s=s.replace(a,b)
    if os.environ.get("LAYER_VARIANT")=="B":
        s=s.replace('expansionRatio 1.28; finalLayerThickness 0.215; minThickness 0.095;',
                    'expansionRatio 1.22; finalLayerThickness 0.254; minThickness 0.12;').replace('nLayerIter 25','nLayerIter 32')
    p.write_text(s)
    case.write('system/meshQualityDict', '''#includeEtc "caseDicts/meshQualityDict"
maxBoundarySkewness 3.3;
maxInternalSkewness 3.3;
maxNonOrtho 58;''')
if __name__=='__main__':
    if os.environ['WM_PROJECT_VERSION']!='v2412':raise ValueError('OpenFOAM v2412')
    case.geo=case.HERE/'work/stock'
    case.mesh(True, configure)
