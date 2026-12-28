// SPDX-License-Identifier: GPL-3.0-or-later
// One fixed Eulerian map for every time in a static mesh replay.
#include "fvCFD.H"
#include <fstream>
using namespace Foam;
int main(int argc, char *argv[])
{
    argList::noParallel();
    #include "setRootCase.H"
    #include "createTime.H"
    #include "createMesh.H"
    vector lo,hi;
    label nx,ny,nz;
    std::ifstream in("grid.in");
    if (!(in>>nx>>ny>>nz>>lo.x()>>lo.y()>>lo.z()>>hi.x()>>hi.y()>>hi.z())) return 2;
    const vector step=cmptDivide(hi-lo,vector(nx,ny,nz));
    std::ofstream out("cells.i32",std::ios::binary);
    for(label k=0;k<nz;++k)
    for(label j=0;j<ny;++j)
    for(label i=0;i<nx;++i)
    {
        const auto x=lo+cmptMultiply(step,vector(i+.5,j+.5,k+.5));
        const int32_t c=mesh.findCell(x,polyMesh::CELL_TETS);
        out.write(reinterpret_cast<const char*>(&c),sizeof c);
    }
    return out.good()?0:3;
}
