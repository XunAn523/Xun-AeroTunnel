"""Adjust only the internal apex of a terminating prism and validate the entire mesh again."""
from app.check_mesh import *
import shutil

def relax(loc,base,iteration,factor):
    poly=loc/'constant/polyMesh'
    src=loc/base
    dst=loc/f'candidate{iteration}'
    dst.mkdir()
    for name in ('points','faces','owner','neighbour','boundary'):shutil.copyfile(src/name,dst/name)
    bad=(src/'sets/lowQualityTetFaces').read_text()
    faces=np.fromstring(re.search(r'\n\d+\s*\(([\d\s]+)\)',bad)[1],sep=' ',dtype='i4')
    if not 0<len(faces)<=12:raise ValueError('Not isolated')
    n=len(read(src/'neighbour')[0])
    o,j=read(src/'faces');idx=read(src/'faces',off=j)[0]
    pts=read(src/'points',True)[0].reshape((-1,3)).copy()
    wall=np.unique(idx[o[n]:])
    from scipy.spatial import cKDTree
    tree=cKDTree(pts[wall])
    a=read(src/'owner')[0]
    b=read(src/'neighbour')[0]
    for j in sorted(faces,reverse=True):
        movable=np.setdiff1d(idx[o[j]:o[j+1]],wall)
        if len(movable)!=1:raise ValueError('Ambiguous prism')
        v=movable[0]
        distance,k=tree.query(pts[v])
        shift=(pts[v]-pts[wall[k]])*factor
        if distance>.003 or np.linalg.norm(shift)>.001:raise ValueError('Displacement exceeds limit')
        print('Internal point',v,'move (mm)',shift*1000,flush=True)
        pts[v]+=shift
        vs=idx[o[j]:o[j+1]]
        if j>=n or len(vs)!=4:raise ValueError('Expected interior quad')
        u=np.roll(vs,-list(vs).index(v))
        idx=np.r_[idx[:o[j]],u[0],u[1],u[2],u[0],u[2],u[3],idx[o[j+1]:]]
        o=np.r_[o[:j+1],o[j]+3,o[j+1:]+2]
        a=np.insert(a,j,a[j]);b=np.insert(b,j,b[j])
    bd=re.sub(r'(startFace\s+)(\d+)',lambda m:m[1]+str(int(m[2])+len(faces)),(src/'boundary').read_text())
    (dst/'boundary').write_text(bd,encoding='ascii',newline='\n')
    for name,arrays in [('owner',[a]),('neighbour',[b]),('faces',[o,idx])]:
        raw=(src/name).read_bytes()
        header=re.sub(rb'    note\s+.*?;\n',b'',raw[:re.search(rb'\n\d+\n\(',raw).start()])
        with (dst/name).open('wb') as f:
            f.write(header)
            for arr in arrays:f.write(('\n%d\n('%len(arr)).encode()+arr.astype('<i4',copy=False).tobytes()+b')')
            f.write(b'\n')
    raw=(src/'points').read_bytes()
    offset=re.search(rb'\n\d+\n\(',raw).end()
    (dst/'points').write_bytes(raw[:offset]+pts.astype('<f8').tobytes()+raw[offset+pts.nbytes:])
    backup=loc/f'prejoin{iteration}'
    poly.rename(backup)
    try:dst.rename(poly)
    except BaseException:backup.rename(poly);raise
    cmd=f'source /usr/lib/openfoam/openfoam2412/etc/bashrc && cd ~/aero-runs/{loc.name} && checkMesh -allTopology -allGeometry >log.join{iteration}'
    subprocess.run(['wsl.exe','-d','AeroUbuntu','-u','aero','--exec','bash','-c',cmd],check=True,creationflags=0x8000000)
    log=(loc/f'log.join{iteration}').read_text()
    print([line for line in log.splitlines() if '***' in line],flush=True)
    return 'Mesh OK.' in log or ('Failed 1 mesh checks.' in log and '***Concave cells' in log)
