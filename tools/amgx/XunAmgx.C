// SPDX-License-Identifier: GPL-3.0-or-later
// Fixed-grid, world communicator, scalar symmetric pressure systems, one GPU.
#include <mpi.h>
#ifdef XUN_ASYNC
#include <thread>
#include <chrono>
#endif
#include <algorithm>
#include <vector>
#include <memory>
#include <stdexcept>
#include "lduMatrix.H"
#include "processorLduInterface.H"
#include "Device.H"

namespace {
using Ints=std::vector<int>;
using Scalars=std::vector<double>;
using namespace Foam;
static_assert(sizeof(scalar)==8 && sizeof(label)==4,"Use OpenFOAM DP Int32");
Ints prefix(const Ints& sizes){
    Ints start(sizes.size()+1);
    for(size_t i=0;i<sizes.size();++i)start[i+1]=start[i]+sizes[i];
    return start;
}
struct Assembly {
    int rank=0,ranks=0,steps=0,nLocal=0,nFaces=0;
    Ints counts,base,sizes,start;
    Scalars coefficients,correction;
    std::unique_ptr<Device> gpu;
    const lduAddressing* address=nullptr;

    Assembly(const lduMatrix& A,const lduInterfaceFieldPtrsList& patches){
        MPI_Comm_rank(MPI_COMM_WORLD,&rank);
        MPI_Comm_size(MPI_COMM_WORLD,&ranks);
        if(A.mesh().comm()!=UPstream::worldComm || ranks!=UPstream::nProcs())
            throw std::runtime_error("AmgX requires world communicator");
        address=&A.lduAddr();
        nLocal=A.diag().size();nFaces=A.upper().size();
        counts.resize(ranks);sizes.resize(ranks);
        MPI_Allgather(&nLocal,1,MPI_INT,counts.data(),1,MPI_INT,MPI_COMM_WORLD);
        base=prefix(counts);
        Ints peerCounts(ranks,0);
        forAll(patches,k)if(patches.set(k)){
            const auto& face=patches[k].interface();
            auto* proc=dynamic_cast<const processorLduInterface*>(&face);
            if(!proc || peerCounts.at(proc->neighbProcNo()))
                throw std::runtime_error("Unsupported coupled boundary or multiple interfaces to one neighbour");
            peerCounts[proc->neighbProcNo()]=face.faceCells().size();
        }
        Ints peerPos=prefix(peerCounts),send(peerPos.back()),recv(peerPos.back());
        forAll(patches,k)if(patches.set(k)){
            const auto& face=patches[k].interface();
            const auto& cells=face.faceCells();
            const int begin=peerPos[dynamic_cast<const processorLduInterface&>(face).neighbProcNo()];
            forAll(cells,i)send[begin+i]=base[rank]+cells[i];
        }
        MPI_Alltoallv(send.data(),peerCounts.data(),peerPos.data(),MPI_INT,
                      recv.data(),peerCounts.data(),peerPos.data(),MPI_INT,MPI_COMM_WORLD);
        const int m=nLocal+nFaces+peerPos.back();
        MPI_Allgather(&m,1,MPI_INT,sizes.data(),1,MPI_INT,MPI_COMM_WORLD);
        start=prefix(sizes);
        coefficients.resize(m);correction.resize(nLocal);
        // One compact entry per internal face. Processor faces contribute to the local row only.
        Ints left(m),right(m);
        for(int i=0;i<nLocal;i++)left[i]=right[i]=base[rank]+i;
        for(int j=0;j<nFaces;j++){
            left[nLocal+j]=base[rank]+address->lowerAddr()[j];
            right[nLocal+j]=base[rank]+address->upperAddr()[j];
        }
        int at=nLocal+nFaces;
        forAll(patches,k)if(patches.set(k)){
            const auto& face=patches[k].interface();
            const int begin=peerPos[dynamic_cast<const processorLduInterface&>(face).neighbProcNo()];
            forAll(face.faceCells(),i){
                left[at]=send[begin+i];right[at++]=recv[begin+i];
            }
        }
        Ints lo(rank==0?start.back():0),hi(lo.size());
        MPI_Gatherv(left.data(),m,MPI_INT,lo.data(),sizes.data(),start.data(),MPI_INT,0,MPI_COMM_WORLD);
        MPI_Gatherv(right.data(),m,MPI_INT,hi.data(),sizes.data(),start.data(),MPI_INT,0,MPI_COMM_WORLD);
        if(rank==0)build(lo,hi);
    }

    void build(const Ints& lo,const Ints& hi){
        const int n=base.back();
        Ints degree(n,0);
        // Both endpoints of an internal face have global indices in the same rank block.
        auto walk=[&](auto insert){
            for(int p=0;p<ranks;p++)for(int j=start[p];j<start[p+1];j++){
                insert(lo[j],hi[j],j);
                if(lo[j]!=hi[j] && hi[j]>=base[p] && hi[j]<base[p+1])
                    insert(hi[j],lo[j],j);
            }
        };
        walk([&](int i,int col,int j){degree.at(i)++;});
        Ints begin=prefix(degree),next=begin;
        std::vector<std::pair<int,int>> entries(begin.back());
        walk([&](int i,int col,int j){entries[next[i]++]={col,j};});
        Ints row(n+1),cols,offsets,indices;
        cols.reserve(entries.size());indices.reserve(entries.size());offsets.reserve(entries.size()+1);
        for(int i=0;i<n;i++){
            row[i]=cols.size();
            std::sort(entries.begin()+begin[i],entries.begin()+begin[i+1]);
            int previous=-1;
            for(int j=begin[i];j<begin[i+1];j++){
                const auto& entry=entries[j];
                if(entry.first!=previous){
                    offsets.push_back(indices.size());cols.push_back(entry.first);previous=entry.first;
                }
                indices.push_back(entry.second);
            }
        }
        row[n]=cols.size();offsets.push_back(indices.size());
        gpu.reset(new Device(n,start.back(),row,cols,offsets,indices));
        Info<<"XUN_AMGX_RESIDENT rows="<<n<<" nnz="<<int(cols.size())<<" compact="<<start.back()
            <<" duplicates="<<int(indices.size()-cols.size())<<endl;
    }

    int apply(const lduMatrix& A,const FieldField<Field,scalar>& bou,
              const lduInterfaceFieldPtrsList& patches,scalarField& residual,scalarField& psi){
        if(address!=&A.lduAddr()||A.diag().size()!=nLocal||A.upper().size()!=nFaces)
            throw std::runtime_error("AmgX topology changed");
        const double scale=A.diag()[0]<0?-1.:1.;
        for(int i=0;i<nLocal;i++)coefficients[i]=scale*A.diag()[i];
        for(int i=0;i<nFaces;i++)coefficients[nLocal+i]=scale*A.upper()[i];
        int at=nLocal+nFaces;
        forAll(patches,k)if(patches.set(k)){
            forAll(bou[k],j)coefficients.at(at++)=-scale*bou[k][j];
        }
        if(at!=sizes[rank])throw std::runtime_error("Unexpected interface size");
        if(scale<0)residual*=-1.;
        const double t=MPI_Wtime();
        MPI_Gatherv(coefficients.data(),at,MPI_DOUBLE,rank?nullptr:gpu->input,
                    sizes.data(),start.data(),MPI_DOUBLE,0,MPI_COMM_WORLD);
#ifdef XUN_ASYNC
        const double posted=MPI_Wtime();
        MPI_Request rhsRequest;
        MPI_Igatherv(residual.begin(),nLocal,MPI_DOUBLE,rank?nullptr:gpu->rhs,
                    counts.data(),base.data(),MPI_DOUBLE,0,MPI_COMM_WORLD,&rhsRequest);
        if(!rank)gpu->stage();
        MPI_Wait(&rhsRequest,MPI_STATUS_IGNORE);
#else
        MPI_Gatherv(residual.begin(),nLocal,MPI_DOUBLE,rank?nullptr:gpu->rhs,
                    counts.data(),base.data(),MPI_DOUBLE,0,MPI_COMM_WORLD);
#endif
        int iterations=0;
        const double s=MPI_Wtime();
        if(rank==0){
            const bool setup=steps==0;
            iterations=gpu->solve(setup);
            Info<<"XUN_AMGX_CUDA pass="<<++steps<<" phase="<<(setup?"setup":"resetup")
                <<" h2d="<<8*(gpu->count+gpu->n)<<" d2h="<<8*gpu->n
                <<" gather_s="<<s-t<<" device_s="<<MPI_Wtime()-s<<endl;
        }
#ifdef XUN_ASYNC
        if(!rank)Info<<"XUN_PIPELINE pass="<<steps<<" map_bytes="<<gpu->mapBytes
            <<" upload_ms="<<gpu->transferMs<<" expand_ms="<<gpu->expandMs
            <<" rhs_window_s="<<s-posted<<endl;
        // Avoid spinning all CPU ranks throughout the single-device solve.
        MPI_Request ready;
        MPI_Ibcast(&iterations,1,MPI_INT,0,MPI_COMM_WORLD,&ready);
        int done=0;
        do {
            MPI_Test(&ready,&done,MPI_STATUS_IGNORE);
            if(!done)std::this_thread::sleep_for(std::chrono::microseconds(100));
        }while(!done);
#else
        MPI_Bcast(&iterations,1,MPI_INT,0,MPI_COMM_WORLD);
#endif
        MPI_Scatterv(rank?nullptr:gpu->solution,counts.data(),base.data(),MPI_DOUBLE,
                     correction.data(),nLocal,MPI_DOUBLE,0,MPI_COMM_WORLD);
        for(int i=0;i<nLocal;i++)psi[i]+=correction[i];
#ifdef XUN_ASYNC
        if(!rank)Info<<"XUN_PIPELINE_RETURN pass="<<steps<<" elapsed_s="<<MPI_Wtime()-t<<endl;
#endif
        return iterations;
    }
};
}

namespace Foam {
class XunAmgx final : public lduMatrix::solver {
public:
    TypeName("XunAmgx");
    using lduMatrix::solver::solver;
    solverPerformance solve(scalarField& psi,const scalarField& source,const direction cmpt=0) const override {
        solverPerformance perf(typeName,fieldName_);
        try {
            if(!UPstream::parRun()||fieldName_!="p")throw std::runtime_error("Only parallel p is supported");
            scalarField Ax(psi.size()),tmp(psi.size());
            matrix_.Amul(Ax,psi,interfaceBouCoeffs_,interfaces_,cmpt);
            scalarField r(source-Ax);
            matrix_.setResidualField(r,fieldName_,true);
            const scalar norm=normFactor(psi,source,Ax,tmp);
            const int comm=matrix_.mesh().comm();
            perf.initialResidual()=gSumMag(r,comm)/norm;
            perf.finalResidual()=perf.initialResidual();
            if(!perf.checkConvergence(tolerance_,relTol_,log_)){
                static Assembly persistent(matrix_,interfaces_);
                for(int pass=0;pass<3;++pass){
                    perf.nIterations()+=persistent.apply(matrix_,interfaceBouCoeffs_,interfaces_,r,psi);
                    matrix_.Amul(Ax,psi,interfaceBouCoeffs_,interfaces_,cmpt);
                    r=source-Ax;
                    perf.finalResidual()=gSumMag(r,comm)/norm;
                    if(perf.checkConvergence(tolerance_,relTol_,log_))break;
                    Info<<"XUN_AMGX_CORRECT residual="<<perf.finalResidual()
                        <<" initial="<<perf.initialResidual()<<endl;
                }
                if(!perf.checkConvergence(tolerance_,relTol_,log_))
                    throw std::runtime_error("OpenFOAM normalized pressure tolerance not met");
            }
            matrix_.setResidualField(r,fieldName_,false);
        }catch(const std::exception& ex){
            FatalErrorInFunction<<ex.what()<<abort(FatalError);
        }
        return perf;
    }
};
defineTypeNameAndDebug(XunAmgx,0);
lduMatrix::solver::addsymMatrixConstructorToTable<XunAmgx> addXunAmgx;
}
