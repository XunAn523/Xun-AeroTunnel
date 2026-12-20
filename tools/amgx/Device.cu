// SPDX-License-Identifier: GPL-3.0-or-later
#include <amgx_c.h>
#include <cuda_runtime.h>
#include <cstdio>
#include <stdexcept>
#include <string>
#include "Device.H"

namespace {
void check(AMGX_RC rc, const char* func){
    if(rc==AMGX_RC_OK)return;
    char msg[4096]={};
    AMGX_get_error_string(rc,msg,sizeof(msg));
    throw std::runtime_error(std::string(func)+": "+msg);
}
void check(cudaError_t rc,const char *func){
    if(rc!=cudaSuccess)throw std::runtime_error(std::string(func)+": "+cudaGetErrorString(rc));
}
#define OK(call) check((call),#call)

// The fine matrix has one entry per distinct cell pair. Assemble duplicate
// faces deterministically, with each internal face uploaded only once.
__global__ void expand(const int n,const int *offsets,const int *indices,
                       const double *input,double *entries) {
    const int i=threadIdx.x+blockDim.x*blockIdx.x;
    if(i<n){
        double sum=0;
        for(int j=offsets[i];j<offsets[i+1];++j)sum+=input[indices[j]];
        entries[i]=sum;
    }
}
int* resident(const std::vector<int>& a){
    int* p=nullptr;
    OK(cudaMalloc(&p,a.size()*sizeof(int)));
    OK(cudaMemcpy(p,a.data(),a.size()*sizeof(int),cudaMemcpyHostToDevice));
    return p;
}
const char *options=R"json({
 "config_version":2, "determinism_flag":1,
 "solver":{"scope":"main","solver":"PCG","max_iters":300,
 "monitor_residual":1,"print_solve_stats":0,"norm":"L1",
 "convergence":"RELATIVE_INI","tolerance":0.0095,
 "preconditioner":{"scope":"amg","solver":"AMG","algorithm":"AGGREGATION",
 "selector":"SIZE_8","max_levels":20,"min_coarse_rows":48,
 "cycle":"V","presweeps":2,"postsweeps":2,"max_iters":1,
 "structure_reuse_levels":3,"coarse_solver":"DENSE_LU_SOLVER",
 "smoother":{"scope":"smooth","solver":"BLOCK_JACOBI","relaxation_factor":0.75}}}
})json";
}
struct Device::Impl {
    AMGX_config_handle cfg;
    AMGX_resources_handle resources;
    AMGX_matrix_handle matrix;
    AMGX_vector_handle b,x;
    AMGX_solver_handle solver;
    int *offsets,*indices;
    std::vector<int> rows,cols;
    double *compact,*full;
    bool uploaded=false;
};
Device::Device(int size,int cnt,const std::vector<int>& rows,const std::vector<int>& cols,
               const std::vector<int>& offsets,const std::vector<int>& indices):
    impl(new Impl),count(cnt),nnz(cols.size()),n(size)
{
    Impl& a=*impl;
    OK(cudaSetDevice(0));
    OK(AMGX_initialize());
    OK(AMGX_config_create(&a.cfg,options));
    OK(AMGX_resources_create_simple(&a.resources,a.cfg));
    OK(AMGX_matrix_create(&a.matrix,a.resources,AMGX_mode_dDDI));
    OK(AMGX_vector_create(&a.b,a.resources,AMGX_mode_dDDI));
    OK(AMGX_vector_create(&a.x,a.resources,AMGX_mode_dDDI));
    OK(AMGX_solver_create(&a.solver,a.resources,AMGX_mode_dDDI,a.cfg));
    OK(cudaMallocHost(&input,count*sizeof(double)));
    OK(cudaMallocHost(&rhs,n*sizeof(double)));
    OK(cudaMallocHost(&solution,n*sizeof(double)));
    OK(cudaMalloc(&a.compact,count*sizeof(double)));
    OK(cudaMalloc(&a.full,nnz*sizeof(double)));
    a.offsets=resident(offsets);a.indices=resident(indices);
    a.rows=rows;a.cols=cols;
}
int Device::solve(bool setup){
    Impl& a=*impl;
    OK(cudaMemcpy(a.compact,input,count*sizeof(double),cudaMemcpyHostToDevice));
    expand<<<(nnz+255)/256,256>>>(nnz,a.offsets,a.indices,a.compact,a.full);
    OK(cudaGetLastError());
    if(!a.uploaded){
        OK(AMGX_matrix_upload_all(a.matrix,n,nnz,1,1,a.rows.data(),a.cols.data(),a.full,nullptr));
        a.uploaded=true;
        std::vector<int>().swap(a.rows);std::vector<int>().swap(a.cols);
    }else{
        OK(AMGX_matrix_replace_coefficients(a.matrix,n,nnz,a.full,nullptr));
    }
    OK(AMGX_vector_upload(a.b,n,1,rhs));
    if(setup){OK(AMGX_solver_setup(a.solver,a.matrix));}
    else{OK(AMGX_solver_resetup(a.solver,a.matrix));}
    // The zero-guess flag avoids a residual SpMV, it does not clear old corrections.
    OK(AMGX_vector_set_zero(a.x,n,1));
    OK(AMGX_solver_solve_with_0_initial_guess(a.solver,a.b,a.x));
    AMGX_SOLVE_STATUS status;
    OK(AMGX_solver_get_status(a.solver,&status));
    if(status!=AMGX_SOLVE_SUCCESS)throw std::runtime_error("AmgX failed to converge");
    int it=0; OK(AMGX_solver_get_iterations_number(a.solver,&it));
    OK(AMGX_vector_download(a.x,solution));
    return it;
}
Device::~Device(){
    Impl& a=*impl;
    AMGX_solver_destroy(a.solver);AMGX_vector_destroy(a.x);AMGX_vector_destroy(a.b);
    AMGX_matrix_destroy(a.matrix);AMGX_resources_destroy(a.resources);AMGX_config_destroy(a.cfg);
    AMGX_finalize();
    cudaFreeHost(input);cudaFreeHost(rhs);cudaFreeHost(solution);
    cudaFree(a.compact);cudaFree(a.full);cudaFree(a.offsets);cudaFree(a.indices);
    delete impl;
}
