"""Run the OpenCFD v2412 motorBike case with a local, portable Windows install."""
import datetime
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import uuid


def main():
    base = Path(os.environ["LOCALAPPDATA"]) / "AeroTunnel"
    home = base / "portable/msys64/home/ofuser"
    project = home / "OpenFOAM/OpenFOAM-v2412"
    binary = project / "platforms/win64MingwDPInt32Opt/bin"
    mpi = base / "mpi64"
    tutorials = project / "tutorials"
    env = dict(os.environ)
    env.update(WM_PROJECT="OpenFOAM", WM_PROJECT_VERSION="v2412",
               WM_PROJECT_DIR=str(project), HOME=str(home), FOAM_SIGFPE="1",
               FOAM_TUTORIALS=str(tutorials))
    root = Path(os.environ["SystemRoot"])
    env["PATH"] = os.pathsep.join(map(str, [binary, mpi, root / "System32", root]))
    if not (binary / "simpleFoam.exe").is_file() or not (mpi / "mpiexec.exe").is_file():
        raise RuntimeError("Portable OpenCFD v2412 / x64 MPI installation is missing")
    run = base / "runs" / ("motorBike-" + datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
                           + "-" + uuid.uuid4().hex[:5])
    print(run, flush=True)
    shutil.copytree(tutorials / "incompressible/simpleFoam/motorBike", run)
    surface = run / "constant/triSurface"
    surface.mkdir(exist_ok=True)
    shutil.copy2(tutorials / "resources/geometry/motorBike.obj.gz", surface)
    shutil.copy2(run / "system/decomposeParDict.6", run / "system/decomposeParDict")
    # Keep checkMesh's standard threshold. The tutorial's default meshing
    # limit of 20 on boundary faces can otherwise leave faces above 4.
    with (run / "system/meshQualityDict").open("a", encoding="ascii") as quality:
        quality.write("\nmaxBoundarySkewness 3.8;\nmaxInternalSkewness 3.8;\n")
    # Keep the flow functions used by this report. The full set of optional
    # exporters raised an MPI shutdown error with the Windows v2412 build.
    control = run / "system/controlDict"
    settings = control.read_text(encoding="utf8")
    for item in ("wallBoundedStreamLines", "ensightWrite", "solverInfo",
                 "graphFunctionObject", "foamReport"):
        settings = settings.replace('#include "' + item + '"', '')
    control.write_text(settings, encoding="utf8")
    records = []

    def execute(name, *args, parallel=False):
        command = [str(binary / (name + ".exe")), *args]
        if parallel:
            command = [str(mpi / "mpiexec.exe"), "-n", "6", *command, "-parallel"]
        stamp = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
        print(stamp, name, flush=True)
        logfile = run / ("log." + name)
        start = time.monotonic()
        with logfile.open("wb") as log:
            job = subprocess.run(command, env=env, cwd=run, stdout=log, stderr=subprocess.STDOUT)
        records.append(dict(start=stamp, command=command, code=job.returncode,
                            seconds=round(time.monotonic()-start, 3)))
        (run / "stages.json").write_text(json.dumps(records, indent=2), encoding="utf8")
        if job.returncode:
            print(logfile.read_text(encoding="utf8", errors="replace")[-2000:], file=sys.stderr)
            raise RuntimeError("Failed: " + name)

    execute("surfaceFeatureExtract")
    execute("blockMesh")
    execute("decomposePar")
    execute("snappyHexMesh", "-overwrite", parallel=True)
    execute("topoSet", parallel=True)
    for i in range(6):
        shutil.copytree(run / "0.orig", run / ("processor%d" % i) / "0", dirs_exist_ok=True)
    execute("patchSummary", parallel=True)
    execute("potentialFoam", "-writephi", parallel=True)
    execute("checkMesh", "-writeFields", "(nonOrthoAngle)", "-constant", parallel=True)
    if "Mesh OK" not in (run / "log.checkMesh").read_text(errors="replace"):
        raise RuntimeError("Mesh quality check failed. See log.checkMesh")
    execute("simpleFoam", parallel=True)
    execute("reconstructParMesh", "-constant")
    execute("reconstructPar", "-latestTime")
    if not (run / "500/U").is_file() or not (run / "500/p").is_file():
        raise RuntimeError("Missing final fields. Inspect solver and reconstruction logs.")
    (run / "motorBike.foam").touch()
    execute("foamToVTK", "-latestTime", "-no-internal", "-one-boundary",
            "-patches", '("motorBike.*")', "-fields", "(p U)")
    if not list((run / "VTK").rglob("boundary.vtp")):
        raise RuntimeError("Missing motorBike surface export.")
    print("Completed:", run, flush=True)


if __name__ == "__main__":
    main()
