#!/usr/bin/env bash
# Preflight the five individual, already assembled STL files for vehicle A0.
set -euo pipefail
[[ $# == 1 && -d $1 ]] || { echo "Usage: bash check_vehicle_surfaces.sh INPUT_DIR" >&2; exit 2; }
command -v surfaceCheck >/dev/null || { echo "Load OpenCFD v2412 first" >&2; exit 2; }
src=$(realpath -- "$1")
mkdir -p "$HOME/aero-runs"
audit=$(mktemp -d "$HOME/aero-runs/surfaces-XXXXXXXX")
cd "$audit"
printf 'Inspection directory: %s\n' "$audit"
failed=0
for part in body fl fr rl rr; do
    input="$src/$part.stl"
    if [[ ! -s $input ]]; then
        echo "MISSING $part.stl" | tee -a status.txt
        failed=1
        continue
    fi
    cp -- "$input" "./$part.stl"
    sha256sum "$part.stl" >> SHA256SUMS
    log="log.$part"
    if surfaceCheck -checkSelfIntersection -outputThreshold 0 "$part.stl" >"$log" 2>&1 &&
       grep -Fq 'Surface has no illegal triangles.' "$log" &&
       grep -Fq 'Surface is closed.' "$log" &&
       grep -Fq 'Surface is not self-intersecting' "$log" &&
       grep -q '^End$' "$log"; then
        echo "TOPOLOGY OK $part.stl" | tee -a status.txt
    else
        echo "CHECK $part.stl (see $log)" | tee -a status.txt
        failed=1
    fi
    grep -E '^(Triangles |Bounding Box |Number of unconnected parts |Number of zones )' "$log" | tee -a status.txt || true
done
echo 'Manual review still required for units, orientation, components, clearances, axle geometry and reference area.' | tee -a status.txt
exit "$failed"
