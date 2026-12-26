"""OpenCFD v2412. Run under WSL2, in a fresh Linux directory."""
from pathlib import Path
import json, os, sys, shutil, tempfile, subprocess, time, re, hashlib, math
HERE=Path(__file__).resolve().parents[1]
geo=HERE/'work/geometry'
parts=['body','fl','fr','rl','rr']
patches=' '.join(parts)
stages=[]
def write(rel,content,typ='dictionary'):
    p=Path(rel)
    p.parent.mkdir(exist_ok=True,parents=True)
    head='FoamFile\n{\n    version 2.0;\n    format ascii;\n    class %s;\n    object %s;\n}\n\n'%(typ,p.name)
    p.write_text(head+content.strip()+'\n')

def run(name,*args):
    exe=args[0]
    log=Path('log.'+name)
    start=time.monotonic()
    print('RUN',*args,flush=True)
    with log.open('wb') as f:
        res=subprocess.run(args,stdout=f,stderr=subprocess.STDOUT)
    stages.append(dict(command=list(args),log=log.name,exit_code=res.returncode,elapsed_s=round(time.monotonic()-start,3)))
    Path('stages.json').write_text(json.dumps(stages,indent=2))
    data=log.read_text(errors='replace')
    if res.returncode or 'FOAM FATAL' in data or 'MPI_ABORT' in data:
        raise RuntimeError(data[-1300:])
    return data

def mesh(layers=False, configure=None):
    spec=json.loads((geo/'geometry.json').read_text())
    base=Path.home()/'aero-runs'
    base.mkdir(exist_ok=True)
    d=Path(tempfile.mkdtemp(prefix='cayman-',dir=base))
    os.chdir(d)
    print('CASE',d,flush=True)
    shutil.copy(geo/'geometry.json','geometry.json')
    Path('constant/triSurface').mkdir(parents=True)
    Path('0').mkdir()
    for k in parts:
        file=Path('constant/triSurface')/(k+'.stl')
        shutil.copy(geo/file.name,file)
        if hashlib.sha256(file.read_bytes()).hexdigest()!=spec['stl_sha256'][k]:
            raise ValueError(k)
        s=run('surface.'+k,'surfaceCheck','-checkSelfIntersection','-outputThreshold','0',str(file))
        for check in ('Surface is closed.', 'Surface has no illegal triangles.', 'Surface is not self-intersecting'):
            if check not in s: raise RuntimeError(k+' failed surface check')
    write('system/controlDict','''application simpleFoam;
startFrom startTime; startTime 0; stopAt endTime; endTime 500; deltaT 1;
writeControl timeStep; writeInterval 500; writeFormat binary; writePrecision 10;
runTimeModifiable false;''')
    tut=Path(os.environ['FOAM_TUTORIALS'])/'incompressible/simpleFoam/motorBike'
    for rel in ['system/fvSchemes','system/fvSolution','constant/turbulenceProperties','constant/transportProperties']:
        shutil.copy(tut/rel,rel)
    write('system/blockMeshDict','''
scale 1;
vertices
(
 (-16 -10 0) (28.8 -10 0) (28.8 10 0) (-16 10 0)
 (-16 -10 10.4) (28.8 -10 10.4) (28.8 10 10.4) (-16 10 10.4)
);
blocks (hex (0 1 2 3 4 5 6 7) (112 50 26) simpleGrading (1 1 1));
boundary
(
 inlet {type patch; faces ((0 4 7 3));}
 outlet {type patch; faces ((1 2 6 5));}
 ground {type wall; faces ((0 3 2 1));}
 farfield {type symmetry; faces ((0 1 5 4)(3 7 6 2)(4 5 6 7));}
);
''')
    geom='\n'.join(f'{k}.stl {{type triSurfaceMesh; name {k};}}' for k in parts)
    refinements='\n'.join('%s {level (%d %d); patchInfo {type wall;}}'%(k,l,l) for k,l in zip(parts,[4,5,5,5,5]))
    boxes=[('farWake','-5 -2.7 -0.1','13 2.7 3',1),('wake','-3.2 -1.6 -0.1','8 1.6 2',2),
          ('close','-2.55 -1.22 -0.1','3.65 1.22 1.56',3),('floorBox','-2.36 -1.02 -0.1','2.25 1.02 0.23',4)]
    geom+='\n'+'\n'.join(f'{k} {{type searchableBox; min ({a}); max ({b});}}' for k,a,b,_ in boxes)
    regions='\n'.join(f'{k} {{mode inside; levels ((1e15 {l}));}}' for k,_,_,l in boxes)
    write('system/snappyHexMeshDict',"""
castellatedMesh true;
snap true;
addLayers true;
geometry { @geom }
castellatedMeshControls
{
    maxLocalCells 2600000; maxGlobalCells 3200000;
    minRefinementCells 0; maxLoadUnbalance 0.10;
    nCellsBetweenLevels 3;
    features ();
    refinementSurfaces { @ref }
    resolveFeatureAngle 35;
    refinementRegions { @regs }
    locationInMesh (-8.73 2.11 2.41);
    allowFreeStandingZoneFaces true;
}
snapControls
{
    nSmoothPatch 4; tolerance 1.5; nSolveIter 35; nRelaxIter 6;
    nFeatureSnapIter 0; implicitFeatureSnap false; explicitFeatureSnap false;
    multiRegionFeatureSnap false;
}
addLayersControls
{
    relativeSizes true;
    layers { "(body|fl|fr|rl|rr)" {nSurfaceLayers 4;} }
    expansionRatio 1.2; finalLayerThickness 0.32; minThickness 0.12;
    nGrow 0; featureAngle 55; slipFeatureAngle 30; nRelaxIter 4; nSmoothSurfaceNormals 1;
    nSmoothNormals 3; nSmoothThickness 10; maxFaceThicknessRatio 0.5;
    maxThicknessToMedialRatio 0.3; minMedialAxisAngle 90;
    nBufferCellsNoExtrude 0; nLayerIter 40;
}
meshQualityControls
{
    #includeEtc "caseDicts/meshQualityDict"
    maxBoundarySkewness 3.6; maxInternalSkewness 3.6;
    minFaceWeight 0.06; maxNonOrtho 61; minDeterminant 0.003;
    nSmoothScale 4; errorReduction 0.75;
}
mergeTolerance 1e-6;
""".replace('@geom',geom).replace('@ref',refinements).replace('@regs',regions))
    if not layers:
        snappy=Path('system/snappyHexMeshDict')
        snappy.write_text(snappy.read_text().replace('addLayers true;', 'addLayers false;').replace(
            'minFaceWeight 0.06; maxNonOrtho 61; minDeterminant 0.003;',
            'minFaceWeight 0.035; maxNonOrtho 63;'))
    if configure is not None: configure()
    run('blockMesh','blockMesh')
    if os.environ.get('XUN_MESH_RANKS')=='12':
        from parallel_mesh import generate
        generate(run,write,12)
    else:
        run('snappyHexMesh','snappyHexMesh','-overwrite')
    m=run('checkMesh','checkMesh','-allTopology','-allGeometry')
    print(m[-1600:],flush=True)
    return d

if __name__=='__main__':
    import argparse
    ap=argparse.ArgumentParser()
    ap.add_argument('--layers',action='store_true')
    mesh(ap.parse_args().layers)
