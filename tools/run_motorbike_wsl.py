"""Launch the local WSL2 v2412 case, then validate and collect it on Windows."""
import argparse
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
DISTRO = "AeroUbuntu"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--full", action="store_true", help="Keep extra tutorial function objects")
    args = parser.parse_args()
    if os.name != "nt":
        parser.error("Use Windows Python or run bash tools/foam_smoke.sh from Linux.")
    libs = Path(os.environ["LOCALAPPDATA"]) / "AeroTunnel" / "post-libs"
    if libs.is_dir():
        sys.path.insert(0, str(libs))
    from collect_motorbike import collect  # Check plotting dependencies before launching CFD.
    # Snapshot the script at launch so ongoing edits cannot change the running job.
    script = ('source /usr/lib/openfoam/openfoam2412/etc/bashrc && '
              'job=$(cat ./tools/foam_smoke.sh) && exec bash -c "$job" foam_smoke.sh')
    if not args.full:
        script += " --match-windows"
    # The script is read from the project. It runs the case under the Linux home.
    cmd = ["wsl.exe", "-d", DISTRO, "-u", "aero", "--cd", str(ROOT), "--exec", "bash", "-lc", script]
    run = None
    with subprocess.Popen(cmd, stdout=subprocess.PIPE, text=True, encoding="utf8", errors="replace") as process:
        for line in process.stdout:
            print(line, end="", flush=True)
            match = re.fullmatch(r"Run directory: /home/aero/aero-runs/(bike-[0-9A-Za-z]{8})", line.strip())
            if match:
                run = match[1]
        code = process.wait()
    if code:
        raise SystemExit(f"OpenFOAM run failed ({code}). See the run directory above.")
    if run is None:
        raise RuntimeError("Cannot identify the completed case. See its Run directory line.")
    source = Path(r"\\wsl.localhost") / DISTRO / "home/aero/aero-runs" / run
    collect(source, ROOT / "results" / run)


if __name__ == "__main__":
    main()
