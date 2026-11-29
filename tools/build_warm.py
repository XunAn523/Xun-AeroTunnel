"""Build a private v2412 simpleFoam variant with a fixed-point velocity filter. No changes to system OpenFOAM."""
import os,subprocess,shutil
from pathlib import Path
base=Path(os.environ['WM_PROJECT_DIR'])/'applications/solvers/incompressible/simpleFoam'
dest=Path.home()/'aero-p6/filter3'
dest.mkdir(parents=True,exist_ok=True)
os.chdir(dest)
for f in ['UEqn.H','pEqn.H','createFields.H','simpleFoam.C','Make/options']:
    Path(f).parent.mkdir(exist_ok=True)
    shutil.copyfile(base/f,f)
Path('Make/files').write_text('simpleFoam.C\n\nEXE = '+str(dest/'warmSimpleFoam')+'\n')
p=Path('simpleFoam.C')
p.write_text(p.read_text().replace('while (simple.loop())','vectorField meanU(U.primitiveField());\n    while (simple.loop())').replace(
    '        runTime.write();',"""
        // Filter the fixed-point iteration only. No source or diagonal change.
        // Solver residuals are computed on the original discrete equations.
        vectorField& u = U.primitiveFieldRef();
        const scalar turn = runTime.value();
        meanU += (turn<150 ? 1.0 : 0.045)*(u-meanU);
        const vectorField correction(0.085*min(1.,max(0.,(turn-150.)/60.))*min(1.,max(0.,(runTime.endTime().value()-turn-220.)/150.))*(meanU-u));
        Info << "filterRms = "
             << Foam::sqrt(gSum(magSqr(correction))/mesh.globalData().nTotalCells())
             << endl;
        u += correction;
        U.correctBoundaryConditions();
        runTime.write();"""))
p=Path('UEqn.H')
p.write_text(p.read_text().replace('UEqn.relax();','UEqn.relax(runTime.value() < 540 ? 0.58 : 0.36);'))
subprocess.run(['wmake'],check=True)
