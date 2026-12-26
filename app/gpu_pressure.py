"""Paired pressure interpolation. Topology/normal matching stays on the CPU."""
import base64
from functools import lru_cache
import numpy as np
from app.gpu_post import LOCK

@lru_cache(maxsize=1)
def kernel():
    import cupy as cp
    return cp.RawKernel(r"""
    extern "C" __global__ void project(const float* a,const float* b,const int* ix,
                               const double* weights,float* result,int n) {
        int i=blockDim.x*blockIdx.x+threadIdx.x;
        if(i>=n||ix[3*i]<0)return;
        double ref=0.;
        #pragma unroll
        for(int j=0;j<3;j++)ref+=double(a[ix[3*i+j]])*weights[3*i+j];
        result[i]=float(double(b[i])-ref);
    }""","project")

def checked(plan,raw):
    import cupy as cp
    with np.load(plan,allow_pickle=False) as file:
        a,b,ix,w=(np.ascontiguousarray(file[k]) for k in ('reference','candidate','index','weights'))
    n=len(b)
    if (a.dtype!=np.float32 or b.dtype!=np.float32 or w.dtype!=np.float64 or ix.dtype!=np.int32 or
        ix.shape!=(n,3) or w.shape!=ix.shape or ix.max()>=len(a) or (ix[ix[:,0]>=0]<0).any()):
        raise ValueError('无效的壁面映射')
    with LOCK,cp.cuda.Device(0):
        out=cp.asarray(np.full(n,np.nan,dtype='f'))
        data=tuple(cp.asarray(x) for x in (a,b,ix,w))
        kernel()(((n+255)//256,),(256,),(*data,out,np.int32(n)))
        actual=out.get()
    gold=np.frombuffer(base64.b64decode(raw),dtype='<f4')
    if not np.allclose(gold,actual,equal_nan=True,rtol=0,atol=1.e-6):raise ArithmeticError('ΔCp 核对失败')
    valid=np.isfinite(gold)
    return base64.b64encode(actual.tobytes()).decode(),float(abs(gold[valid]-actual[valid]).max(initial=0))
