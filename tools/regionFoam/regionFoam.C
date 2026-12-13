// SPDX-License-Identifier: GPL-3.0-or-later
// Serial reader for archived OpenFOAM v2412 incompressible SIMPLE fields.
// Same traction convention as functionObjects::forces. No time loop or solve.
#include "fvCFD.H"
#include "singlePhaseTransportModel.H"
#include "turbulentTransportModel.H"
#include "cuttingPlane.H"
#include <fstream>
using namespace Foam;

static void put(std::ofstream& out,const vector& a)
{
    double v[] = {a.x(),a.y(),a.z()};
    out.write(reinterpret_cast<char*>(v),sizeof v);
}

int main(int argc,char *argv[])
{
    argList::noParallel();
    #include "setRootCase.H"
    #include "createTime.H"
    #include "createMesh.H"
    const auto io=[&](const word& name) {
        return IOobject(name,runTime.timeName(),mesh,IOobject::MUST_READ,IOobject::NO_WRITE);
    };
    volVectorField U(io("U"),mesh);
    volScalarField p(io("p"),mesh);
    surfaceScalarField phi(io("phi"),mesh);
    singlePhaseTransportModel transport(U,phi);
    autoPtr<incompressible::turbulenceModel> turbulence
        =incompressible::turbulenceModel::New(U,phi,transport);
    std::ifstream params("region.in");
    scalar rho,tail,length;
    if (!(params>>rho>>tail>>length)) return 2;
    std::ofstream walls("walls.bin",std::ios::binary),tris("tris.bin",std::ios::binary);
    std::ofstream normalLoad("vertical.bin",std::ios::binary);
    const auto grad=fvc::grad(U);
    const wordList names({"body","fl","fr","rl","rr"});
    forAll(names,k)
    {
        const label patch=mesh.boundaryMesh().findPatchID(names[k]);
        if (patch<0) return 3;
        const auto& faces=mesh.boundaryMesh()[patch];
        const auto& centre=mesh.Cf().boundaryField()[patch];
        const auto& area=mesh.Sf().boundaryField()[patch];
        const vectorField fp(rho*area*p.boundaryField()[patch]);
        const symmTensorField stress(-rho*turbulence->nuEff(patch)*devTwoSymm(grad().boundaryField()[patch]));
        const vectorField fv(area & stress);
        forAll(faces,i)
        {
            const face& f=faces[i];
            put(walls,vector(k,f.size()-2,fp[i].x()));
            const double pressureZ = fp[i].z();
            normalLoad.write(reinterpret_cast<const char*>(&pressureZ),sizeof pressureZ);
            put(walls,centre[i]); put(walls,area[i]); put(walls,fv[i]);
            for(label j=1;j+1<f.size();++j)
            {
                put(tris,mesh.points()[f[0]]);
                put(tris,mesh.points()[f[j]]);
                put(tris,mesh.points()[f[j+1]]);
            }
        }
    }
    if (!walls || !tris || !normalLoad) return 4;
    // The stationing is shared by all variants of one car. Retain native
    // cell intersections and velocities. No streamline or flow computation.
    std::ofstream wake("wake.bin",std::ios::binary);
    for(double d : {-1.,.05,.15,.30,.50,1.})
    {
        const bool side=d<0;
        const plane pl(side?point(0,0.001,0):point(tail+d*length,0,0),
                       side?vector(0,1,0):vector(1,0,0));
        const cuttingPlane cut(pl,mesh,true);
        const auto& faces=cut;
        forAll(faces,i)
        {
            const face& f=faces[i];
            if (f.size()!=3) return 5;
            const point& a=cut.points()[f[0]];
            if (a.x()<tail-1.3*length || a.x()>tail+1.4*length || mag(a.y())>.9*length || a.z()>.8*length) continue;
            put(wake,vector(d,0,0));
            put(wake,U[cut.meshCells()[i]]);
            forAll(f,j) put(wake,cut.points()[f[j]]);
        }
    }
    return wake?0:6;
}
