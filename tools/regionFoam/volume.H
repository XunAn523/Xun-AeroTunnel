// Optional read-only raster of the archived last field. Empty cells are masked.
{
    std::ifstream spec("grid.in");
    vector lo,hi;
    label nx,ny,nz;
    if (!(spec>>nx>>ny>>nz>>lo.x()>>lo.y()>>lo.z()>>hi.x()>>hi.y()>>hi.z())) return 7;
    std::ofstream out("volume.bin",std::ios::binary);
    const vector step=cmptDivide(hi-lo,vector(nx,ny,nz));
    for (label k=0;k<nz;++k)
    for (label j=0;j<ny;++j)
    for (label i=0;i<nx;++i)
    {
        const point x=lo+cmptMultiply(step,vector(i+.5,j+.5,k+.5));
        const label c=mesh.findCell(x,polyMesh::CELL_TETS);
        float v[6]={};
        if(c>=0)
        {
            const tensor& a=grad()[c];
            const vector curl( a.yz()-a.zy(),a.zx()-a.xz(),a.xy()-a.yx() );
            v[0]=U[c].x();v[1]=U[c].y();v[2]=U[c].z();v[3]=1;
            v[4]=mag(curl);v[5]=-0.5*tr(a & a);
        }
        out.write(reinterpret_cast<char*>(v),sizeof v);
    }
    if(!out)return 8;
}
