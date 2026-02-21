#!/usr/bin/env bash
# Run the bundled motorBike case in a new directory, after sourcing v2412.
set -eo pipefail
fail() { printf 'ERROR: %s\n' "$1" >&2; exit 1; }
[[ "$(uname -s)" == Linux ]] || fail 'Use Ubuntu under WSL2 or native Linux.'
[[ "${WM_PROJECT_VERSION:-}" == v2412 || "${WM_PROJECT_VERSION:-}" == 2412 ]] ||
    fail 'Source /usr/lib/openfoam/openfoam2412/etc/bashrc first.'
[[ -n "${FOAM_TUTORIALS:-}" ]] || fail 'FOAM_TUTORIALS is missing.'
[[ "$EUID" != 0 ]] || fail 'Use a normal user account for MPI.'
set -u
for name in blockMesh snappyHexMesh checkMesh simpleFoam mpirun reconstructPar foamToVTK python3; do
    command -v "$name" >/dev/null || fail "Missing $name"
done
src="$FOAM_TUTORIALS/incompressible/simpleFoam/motorBike"
[[ -f "$src/Allrun" && -f "$src/system/decomposeParDict.6" ]] ||
    fail 'The expected v2412 motorBike tutorial is missing.'
[[ "$(nproc)" -ge 6 ]] || fail 'Provide at least 6 logical processors for the example.'
[[ $# == 0 || ( $# == 1 && $1 == --match-windows ) ]] || fail 'Usage: bash foam_smoke.sh [--match-windows]'
base="$HOME/aero-runs"
mkdir -p "$base"
case_dir="$(mktemp -d "$base/bike-XXXXXXXX")"
printf 'Run directory: %s\n' "$case_dir"
cp -R "$src/." "$case_dir/"
cd "$case_dir"
# Match the meshing limits of the Windows reference case, without changing
# the tutorial installation or relaxing the independent mesh checks.
printf '\nmaxBoundarySkewness 3.8;\nmaxInternalSkewness 3.8;\n' >> system/meshQualityDict
if [[ ${1:-} == --match-windows ]]; then
    # Match the function objects kept by run_motorbike_windows.py.
    sed -i -E '/#include "(wallBoundedStreamLines|ensightWrite|solverInfo|graphFunctionObject|foamReport)"/d' system/controlDict
fi
# The utility may return success even when one of its mesh checks failed.
# Check the verdict before launching the expensive stage, not just afterwards.
grep -q '^runParallel .*checkMesh ' Allrun || fail 'Unexpected Allrun in this release'
sed -i '/^runParallel .*checkMesh /a grep -Fq "Mesh OK." log.checkMesh || { echo "Mesh failed, inspect log.checkMesh"; exit 1; }' Allrun
{
    date -u
    printf 'OpenFOAM %s\n' "$WM_PROJECT_VERSION"
    command -v simpleFoam
    dpkg-query -W 'openfoam2412*' || true
    echo 'Tutorial copy: internal and boundary skewness limited to 3.8'
    echo "Outputs: ${1:-full}"
    uname -r
    mpirun --version
    nproc
    free -h
    df -h .
} > environment.txt
# WSL may resynchronise the guest wall clock during a run.
elapsed_clock() { python3 -c 'import time; print(time.monotonic())'; }
start=$(elapsed_clock)
bash ./Allrun 2>&1 | tee run.log
end=$(elapsed_clock)
grep -Fq 'Mesh OK' log.checkMesh || fail 'Inspect log.checkMesh.'
grep -Eq '^[[:space:]]*End[[:space:]]*$' log.simpleFoam || fail 'Inspect log.simpleFoam.'
grep -Eq '^[[:space:]]*End[[:space:]]*$' log.reconstructPar || fail 'Inspect log.reconstructPar.'
[[ -s 500/U && -s 500/p ]] || fail 'Expected reconstructed U and p fields at step 500.'
# A normal OpenFOAM header can say "Enabling floating point exception trapping".
if grep -Ei 'FOAM FATAL|floating point exception|MPI_ABORT' log.* run.log |
    grep -Eiv 'enabling floating point exception trapping|floating point exception trapping enabled'; then
    fail 'A fatal error was found. Check logs.'
fi
coeff="$(find postProcessing/forceCoeffs1 -type f -name '*coeff*.dat' -print -quit)"
[[ -s "$coeff" ]] || fail 'No force coefficient data was written.'
awk 'NF && $1 !~ /^#/ {n++; if ($1 != n || NF != 13 || tolower($0) ~ /nan|inf/) bad=1}
     END {exit (n==500 && !bad) ? 0 : 1}' "$coeff" || fail 'Expected 500 consecutive coefficient records.'
foamToVTK -latestTime -no-internal -one-boundary -patches '("motorBike.*")' -fields '(p U)' > log.exportSurface 2>&1
[[ -n "$(find VTK -name boundary.vtp -size +0c -print -quit)" ]] || fail 'Missing VTK boundary'
touch motorBike.foam
python3 - "$start" "$end" <<'PY'
import sys, json, pathlib, time
start, stop = map(float, sys.argv[1:])
timing = {"allrun_s":round(stop-start, 3), "pipeline_s":round(time.monotonic()-start, 3),
          "clock":"monotonic"}
pathlib.Path("timing.json").write_text(json.dumps(timing, indent=2))
PY
printf 'Tutorial pipeline completed. This is not vehicle validation.\n%s/%s\n' "$case_dir" "$coeff"
tail -n 3 "$coeff"
