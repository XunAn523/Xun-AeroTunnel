"""Generate and run an eight-rank OpenFOAM v2412 pilot, using the checked mesh."""
import sys, os, math, re, json, shutil
from pathlib import Path
from cayman_case import run, stages, write, parts, patches, mesh

def inputs(s):
    turns=''
    for k,w in s['wheels'].items():
        center=' '.join(f'{x:.9g}' for x in w['center_m'])
        turns+=f"""
    {k}
    {{
        type rotatingWallVelocity;
        origin ({center});
        axis (0 -1 0);
        omega {w['omega_rad_s']:.10g};
        value uniform (0 0 0);
    }}"""
    k0=1.5*(30*.01)**2
    w0=math.sqrt(k0)/(.09**.25*.05)
    for field,dim,value,wall in [
        ('U','0 1 -1 0 0 0 0','(30 0 0)',''),
        ('p','0 2 -2 0 0 0 0','0','zeroGradient'),
        ('k','0 2 -2 0 0 0 0',str(k0),'kqRWallFunction'),
        ('omega','0 0 -1 0 0 0 0',str(w0),'omegaWallFunction'),
        ('nut','0 2 -1 0 0 0 0','0','nutkWallFunction')]:
        inlet='type fixedValue; value $internalField;'
        outlet='type inletOutlet; inletValue $internalField; value $internalField;'
        walls=f'"(body|fl|fr|rl|rr|ground)" {{type {wall}; value $internalField;}}'
        if field=='p':
            inlet='type zeroGradient;'
            outlet='type fixedValue; value uniform 0;'
        if field=='nut':inlet=outlet='type calculated; value uniform 0;'
        if field=='U':
            outlet='type pressureInletOutletVelocity; value $internalField;'
            walls='ground { type fixedValue; value uniform (30 0 0); }\n    body { type noSlip; }'+turns
        write('0/'+field, f"""
dimensions [{dim}];
internalField uniform {value};
boundaryField
{{
    inlet {{ {inlet} }}
    outlet {{ {outlet} }}
    farfield {{type symmetry;}}
    {walls}
}}
""",'volVectorField' if field=='U' else 'volScalarField')
    write('system/decomposeParDict','numberOfSubdomains 8;\nmethod scotch;')
    fv=Path('system/fvSolution')
    fv.write_text(fv.read_text().replace('consistent yes;', 'consistent no;').replace('equations\n    {','fields { p 0.3; }\n    equations\n    {').replace('U               0.9;', 'U               0.7;'))
    template=Path(os.environ['FOAM_TUTORIALS'])/'incompressible/simpleFoam/motorBike/system'
    shutil.copy(template/'cuttingPlane','system/cuttingPlane')
    flow=(template/'streamLines').read_text().replace('(-1.001 -0.05 0.0011)','(-3.07 -0.073 0.03)').replace('(-1.001 -0.05 1.0011)','(-3.07 -0.073 1.67)').replace('nPoints     20','nPoints     30')
    Path('system/streamLines').write_text(flow)
    monitor=''
    for patch in ['inlet','outlet','ground',*parts]:
        monitor+=f"""
    flux_{patch}
    {{
        type surfaceFieldValue;
        libs (fieldFunctionObjects);
        regionType patch;
        name {patch};
        operation sum;
        fields (phi);
        writeFields false;
        writePrecision 12;
        writeControl timeStep;
        writeInterval 1;
        log false;
    }}
"""
    write('system/controlDict',f"""
application simpleFoam;
startFrom startTime;
startTime 0;
stopAt endTime;
endTime 500;
deltaT 1;
writeControl timeStep;
writeInterval 500;
writeFormat binary;
writePrecision 10;
timePrecision 9;
runTimeModifiable false;
functions
{{
    car
    {{
        type forceCoeffs;
        libs (forces);
        patches ({patches});
        rho rhoInf;
        rhoInf 1.2;
        CofR (0 0 0);
        liftDir (0 0 1);
        dragDir (1 0 0);
        pitchAxis (0 1 0);
        magUInf 30;
        lRef {s["wheelbase_m"]};
        Aref {s["area_m2"]};
        writeControl timeStep;
        writeInterval 1;
        writePrecision 10;
        log false;
    }}
    loads
    {{
        type forces;
        libs (forces);
        patches ({patches});
        rho rhoInf; rhoInf 1.2;
        CofR (0 0 0);
        writeControl timeStep;
        writeInterval 1;
        writePrecision 10;
        log false;
    }}
    yPlus
    {{
        type yPlus;
        libs (fieldFunctionObjects);
        executeControl writeTime;
        writeControl writeTime;
    }}
    #include "cuttingPlane"
    #include "streamLines"
    {monitor}
}}
""")

def assess(pilot):
    # The extended face-plane test additionally flags coplanar subfaces on
    # refinement transitions. Preserve all warnings and never release such a run.
    before=Path('log.checkMesh').read_text()
    if 'under-determined cells' in before or 'Cells with small determinant' in before:
        from repair import decompose
        decompose()
        original=Path('constant/polyMesh')
        original.rename('preRepairMesh')
        Path('constant/fixedMesh/polyMesh').rename(original)
    full=run('extended','checkMesh','-allTopology','-allGeometry')
    if 'Mesh OK.' not in full:
        if not pilot or 'Failed 1 mesh checks.' not in full or '***Concave cells' not in full:
            raise ValueError('Review log.extended')
        Path('PILOT_ONLY.txt').write_text('Extended face-plane concavity check failed. Engineering use blocked.\n')
    write('system/meshQualityDict', '''#includeEtc "caseDicts/meshQualityDict"
maxBoundarySkewness 4;
maxInternalSkewness 4;''')
    checks=run('quality','checkMesh','-allTopology','-meshQuality')
    if 'Mesh OK.' not in checks or 'Number of regions: 1 (OK)' not in checks:
        raise ValueError('Topology or finite volume quality failure')

def solve(frozen=False):
    s=json.loads(Path('geometry.json').read_text())
    if 'Mesh OK.' not in Path('log.quality').read_text():
        raise ValueError('Quality check required')
    b=Path('constant/polyMesh/boundary').read_text()
    for k in parts:
        if not re.search(r'\b'+k+r'\s*\{[^}]*nFaces\s+[1-9]',b):
            raise ValueError('No faces on '+k)
    if Path('processor0').exists():raise ValueError('Already decomposed')
    if not frozen:
        inputs(s)
    run('decomposePar','decomposePar')
    mpi=['mpirun','-np','8']
    run('potentialFoam',*mpi,'potentialFoam','-parallel','-writephi','-noFunctionObjects')
    data=run('simpleFoam',*mpi,'simpleFoam','-parallel')
    if 'Time = 500' not in data or not re.search(r'^End\s*$',data,re.M):
        raise RuntimeError("Incomplete solve")
    run('reconstructPar','reconstructPar','-latestTime')
    run('export','foamToVTK','-latestTime','-no-internal','-one-boundary','-patches','('+patches+')','-fields','(p U yPlus)')
    Path('Cayman.foam').touch()
    print('DONE',Path.cwd(),flush=True)

if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('--pilot',action='store_true')
    parser.add_argument('--mesh',type=Path)
    args=parser.parse_args()
    if args.mesh:
        os.chdir(args.mesh)
        stages.extend(json.loads(Path('stages.json').read_text()))
    else:
        mesh()
    assess(args.pilot)
    solve()
