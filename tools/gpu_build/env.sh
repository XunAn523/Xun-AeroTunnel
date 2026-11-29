export PATH=/usr/local/bin:/usr/bin:/bin:/usr/lib/wsl/lib
export G=$HOME/aero-gpu
source /usr/lib/openfoam/openfoam2412/etc/bashrc
export CUDA_HOME=$G/prefix/usr/local/cuda-12.8
export CUDA_PATH=$CUDA_HOME CUDACXX=$CUDA_HOME/bin/nvcc
export LINUX_LIB=$G/prefix/usr/lib/x86_64-linux-gnu
export PATH=$CUDA_HOME/bin:$G/prefix/usr/bin:$PATH
export PETSC_DIR=$G/src/petsc PETSC_ARCH=arch-xun
export FOAM_MODULE_LIBBIN=$G/lib FOAM_USER_LIBBIN=$G/lib
export LD_LIBRARY_PATH=$G/lib:$G/src/petsc/arch-xun/lib:$G/ogl111/Ginkgo/lib:$CUDA_HOME/lib64:$LINUX_LIB:$LINUX_LIB/blas:$LINUX_LIB/lapack:/usr/lib/wsl/lib:$LD_LIBRARY_PATH
export LIBRARY_PATH=$LINUX_LIB/blas:$LINUX_LIB/lapack:$CUDA_HOME/lib64/stubs:$CUDA_HOME/lib64
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
