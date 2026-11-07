source ./env
set -e
cd "$PETSC_DIR"
./configure --with-cc=mpicc --with-cxx=mpicxx --with-fc=0 --with-debugging=0 --with-x=0 --with-cuda=1 --with-cuda-dir="$CUDA_HOME" --with-cuda-arch=89 --with-cxx-dialect=C++17 --with-shared-libraries=1 --with-precision=double --with-64-bit-indices=0 --with-make-np=3 --with-blaslapack-lib="[$LINUX_LIB/lapack/liblapack.so,$LINUX_LIB/blas/libblas.so]" COPTFLAGS="-O2" CXXOPTFLAGS="-O2" CUDAOPTFLAGS="-O2"
make -j${JOBS:-3} all
cd "$G/src/petsc4foam/src/petsc4Foam"
export PETSC_INC_DIR="$PETSC_DIR/include $PETSC_DIR/$PETSC_ARCH/include" PETSC_LIB_DIR="$PETSC_DIR/$PETSC_ARCH/lib"
wmake -j2 libso
ls -lt "$G/lib"