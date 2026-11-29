#!/usr/bin/env bash
# Run from WSL as aero once the production queue has drained.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
test "$(id -u)" != 0
test -f /usr/lib/openfoam/openfoam2412/etc/bashrc
if pgrep -x 'simpleFoam|snappyHexMesh|potentialFoam|decomposePar|reconstructPar' > /dev/null; then echo 'Active CFD process, defer installation'; exit 1; fi
cd "$HOME"
mkdir -p aero-gpu/{src,lib,logs}
cd aero-gpu
if [ -f qualified.json ]; then echo 'Existing qualified environment, preserve it. Use a clean WSL instance for a rebuild.'; exit 1; fi
python3 "$here/download.py"
fetch(){
 local repo="$1" url="$2" sha="$3"
 if [ ! -d "src/$repo/.git" ]; then
   git init -q "src/$repo"
   git -C "src/$repo" fetch --depth=1 "$url" "$sha"
   git -C "src/$repo" checkout --detach "$sha"
 fi
 test "$(git -C "src/$repo" rev-parse HEAD)" = "$sha"
}
fetch petsc https://gitlab.com/petsc/petsc.git 4fffd875f22a68a586639ed113996ff68a3dbdad
fetch petsc4foam https://gitlab.com/petsc/petsc4foam.git cb1badc4978306e7001a4654dcdf53f284a92365
fetch OGL https://github.com/hpsim/OGL.git 8ea635f80522070dbb45e24976d61ac36af9e8e8
fetch ginkgo111 https://github.com/ginkgo-project/ginkgo.git 4c77a5d826bd1597fd093f39c47688f8cc735690
cp "$here/env.sh" env
python3 "$here/shared_faces.py"
bash "$here/build-petsc.sh" 2>&1 | tee logs/petsc.log
bash "$here/build-ogl.sh" 2>&1 | tee logs/ogl.log
