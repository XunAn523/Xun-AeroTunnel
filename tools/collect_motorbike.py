"""Collect a finished Linux motorBike run from WSL and build a verified offline bundle."""
import argparse
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED

import motorbike_report


def collect(source, output):
    if output.exists():
        raise FileExistsError(f"Choose a new output directory: {output}")
    timing = json.loads((source / "timing.json").read_text())
    if not 0 < timing["allrun_s"] <= timing["pipeline_s"]:
        raise ValueError("Unexpected elapsed times")
    output.parent.mkdir(parents=True, exist_ok=True)
    # VTK reads a local copy. Do not process or archive processor*/ intermediate data.
    with TemporaryDirectory() as cache, TemporaryDirectory(dir=output.parent) as stage:
        case = Path(cache) / source.name
        case.mkdir()
        for name in ("0.orig", "system", "constant", "500", "postProcessing", "VTK"):
            shutil.copytree(source / name, case / name)
        files = ["Allrun", "Allclean", "motorBike.foam", "timing.json", "run.log", "environment.txt"]
        files.extend(path.name for path in source.glob("log.*"))
        for name in files:
            shutil.copyfile(source / name, case / name)
        for name in ("reconstructParMesh", "reconstructPar", "exportSurface"):
            lines = (case / ("log." + name)).read_text(errors="replace").splitlines()
            if not any(line == "End" or line.startswith("End: ") for line in lines):
                raise ValueError(f"Incomplete stage: {name}")
        report = Path(stage) / "report"
        motorbike_report.main(case, report)
        evidence = report / "evidence"
        evidence.mkdir()
        for name in files[3:]:
            shutil.copyfile(case / name, evidence / name)
        shutil.copyfile(case / "postProcessing/forceCoeffs1/0/coefficient.dat", evidence / "coefficient.dat")
        bundle = report / "motorBike-case.zip"
        with ZipFile(bundle, "w", compression=ZIP_DEFLATED, compresslevel=4) as archive:
            for path in sorted(case.rglob("*")):
                if path.is_file():
                    archive.write(path, (Path("motorBike") / path.relative_to(case)).as_posix())
        with ZipFile(bundle) as archive:
            bad_file = archive.testzip()
            if bad_file:
                raise ValueError(f"Corrupt zip entry: {bad_file}")
        report.rename(output)
        print(output.resolve())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    collect(args.source, args.output)
