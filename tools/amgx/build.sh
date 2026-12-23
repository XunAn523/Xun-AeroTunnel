#!/bin/bash
source "$HOME/aero-gpu/env"
set -e
src="$(cd "$(dirname "$0")" && pwd)"
work="$G/amgx/build"
mkdir -p "$work/Make"
cp "$src"/{XunAmgx.C,Device.H,Device.cu} "$work/"
cp "$src/Make/"{files,options} "$work/Make/"
cd "$work"
export XUN_MPI_INC="$(mpicxx --showme:compile)"
nvcc -arch=sm_89 -O3 -std=c++17 -Xcompiler=-fPIC -I"$G/amgx/include" -c Device.cu -o Device.o
wmake libso
ldd "$G/lib/libXunAmgx.so"
