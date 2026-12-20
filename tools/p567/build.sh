#!/bin/bash
source "$HOME/aero-gpu/env"
set -eo pipefail
src="$(cd "$(dirname "$0")/../amgx" && pwd)"
work="$G/p567/build"
mkdir -p "$work/Make"
cp "$src"/{XunAmgx.C,Device.H,Device.cu} "$work/"
sed 's/libXunAmgx/libXunPipeline/' "$src/Make/files" > "$work/Make/files"
sed 's/^EXE_INC =/EXE_INC = -DXUN_ASYNC /' "$src/Make/options" > "$work/Make/options"
cd "$work"
export XUN_MPI_INC="$(mpicxx --showme:compile)"
nvcc -DXUN_ASYNC -arch=sm_89 -O3 -std=c++17 -Xcompiler=-fPIC -I"$G/amgx/include" -c Device.cu -o Device.o
wmake libso
ldd "$G/lib/libXunPipeline.so"
