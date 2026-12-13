"""Inspect the actual OpenFOAM wall after local mesh repair, before any CFD run."""
from app.spec import *
import sys,re,subprocess
sys.path.insert(0,str(ROOT/'tools'))
from mesh_audit import read
from join_cells import join
import numpy as np
import trimesh
import base64

def fix(loc):
    print('Inspecting checkMesh and local face quality',flush=True)
    raw=(loc/'log.checkMesh').read_text()
    if 'Mesh OK.' in raw or ('Failed 1 mesh checks.' in raw and '***Concave cells' in raw):return
    errors=[x for x in raw.splitlines() if '***' in x]
    if not errors or any(not re.search(r'Concave cells|small determinant|small interpolation weight',e,re.I) for e in errors):
        raise ValueError(f'MESH_CHECK_FAILED {errors}')
    poly=loc/'constant/polyMesh'
    if not (poly/'sets/underdeterminedCells').exists():raise ValueError('MESH_CHECK_FAILED inspect log.checkMesh')
    if (loc/'prejoin1').exists():raise ValueError('Existing repair. Start on a fresh mesh.')
    for n in (1,2):
        print('Repair pass',n,'of 2',flush=True)
        dst=loc/f'candidate{n}'
        join(poly if n==1 else loc/'prejoin1',dst,True,None if n==1 else poly)
        backup=loc/f'prejoin{n}'
        poly.rename(backup)
        try:dst.rename(poly)
        except BaseException:
            backup.rename(poly);raise
        cmd=f'source /usr/lib/openfoam/openfoam2412/etc/bashrc && cd ~/aero-runs/{loc.name} && checkMesh -allTopology -allGeometry >log.join{n}'
        subprocess.run(['wsl.exe','-d','AeroUbuntu','-u','aero','--exec','bash','-c',cmd],check=True)
        current=(loc/f'log.join{n}').read_text()
        if 'Mesh OK.' in current or ('Failed 1 mesh checks.' in current and '***Concave cells' in current):return
        if '***Error in face tets' not in current:break
    raise ValueError('MESH_CHECK_FAILED inspect log.join'+str(n)+' '+str([x for x in current.splitlines() if '***' in x]))
def wall(poly):
    bd=(poly/'boundary').read_text()
    item=re.search(r'\bbody\s*\{([^}]*)\}',bd)[1]
    start=int(re.search(r'startFace\s+(\d+)',item)[1]);n=int(re.search(r'nFaces\s+(\d+)',item)[1])
    offsets,j=read(poly/'faces'); all_ids=read(poly/'faces',off=j)[0]
    xyz=read(poly/'points',True)[0].reshape((-1,3))
    off=offsets[start:start+n+1]
    inds,ids=np.unique(all_ids[off[0]:off[-1]],return_inverse=True)
    ids=ids.ravel();off=off-off[0]
    pts=xyz[inds]
    ends=np.roll(ids,-1);ends[off[1:]-1]=ids[off[:-1]]
    edges=np.unique(np.sort(np.stack([ids,ends],axis=1),axis=1),axis=0)
    j=np.arange(len(ids));first=np.repeat(off[:-1],np.diff(off))
    j=j[(j>first)&(ends!=ids[first])]
    tri=np.column_stack([ids[first[j]],ids[j],ends[j]])
    return pts,tri,edges
def audit(loc):
    # The CUDA mesh optimiser and the ray tracer load different OpenMP runtimes on Windows.
    # Inspect the final written mesh in a clean scientific process.
    if 'torch' in sys.modules and re.fullmatch(r'q6-[0-9a-f]{14}',loc.name):
        subprocess.run([sys.executable,'-m','app.check_mesh',loc.name,'--audit-only'],
                       cwd=ROOT,stdin=subprocess.DEVNULL,check=True)
        return decode(loc/'part_checks.json')
    print('Checking part continuity on the final wall',flush=True)
    spec=decode(loc/'geometry.json');variant=spec['variant']
    pts,tri,edges=wall(loc/'constant/polyMesh')
    surface=trimesh.Trimesh(pts,tri,process=False)
    record={'minimum_m':float(pts[:,2].min()),'wall_triangles':len(tri)}
    def ray(x,y):
        p,_,_=surface.ray.intersects_location([[x,y,2]],[[0,0,-1]])
        return sorted(round(float(z),6) for z in p[:,2])
    def need(ok,msg):
        if not ok: raise ValueError('PART_UNRESOLVED '+msg+'。当前网格未解析该位置，请检查安装高度、角度或恢复预设。')
    for number,(k,info) in enumerate(variant['mounts'].items(),1):
        print('Wall check',number,'/',len(variant['mounts']),k,flush=True)
        q=variant['parameters'][k]
        from app.spec import TEMPLATES
        mesh=TEMPLATES[k]['mesh']
        if mesh=='wing':
            x,_,z=info['quarter_chord_m']
            w={}
            for y in [0,-info['span_m']*.424,info['span_m']*.424]:
                hits=ray(x+.023,y)
                need(len(hits)>=4 and hits[-2]-hits[-3]>.08 and hits[-1]-hits[-2]>.019 and abs(hits[-1]-z)<.07,f'尾翼间隙 X={x+.023:.3f}, Y={y:.3f} m '+str(hits))
                w[str(y)]=hits
            for _,y,b in info['anchors']:
                near=(abs(pts[:,1]-y)<.063)&(abs(pts[:,0]-x)<.075)&(pts[:,2]>b+.045)&(pts[:,2]<z-.078)
                need(near.sum()>6,'尾翼支架 '+str(y))
                w['support_'+str(y)]=int(near.sum())
            if q['endplates']:
                for sign in [-1,1]:
                    need(np.any((pts[:,1]*sign>info['span_m']/2-.05)&(pts[:,2]>z+.052)&(pts[:,0]>x-.07)),'端板')
            record[k]=w
        elif mesh=='stl':
            from scipy.spatial import cKDTree
            dist=cKDTree(pts).query(info['test_points'])[0]
            fraction=float(np.mean(dist<.025))
            need(fraction>=.75,'自定义 STL 表面 '+str(round(fraction*100))+'%')
            record[k]={'wall_fraction':fraction,'points':len(dist)}
        elif mesh=='canards':
            record[k]=[]
            for x,y,z in info['test_points']:
                hits=ray(x,y)
                need(sum(abs(v-z)<.065 for v in hits)>=2,'前风刃 '+str([x,y,z,hits]))
                record[k].append(hits)
        elif mesh=='diffuser':
            x0,x1=info['ramp_x'];y=info['sample_y']
            ramp=[]
            for x in np.linspace(x0+.035,x1-.045,6):
                hits=ray(x,y)
                need(hits,f'扩散器 X={x:.3f}, Y={y:.3f} m')
                ramp.append(hits[0])
            need(min(ramp)>.14 and ramp[-1]-ramp[0]>.032 and max(abs(a-b) for a,b in zip(ramp,info['expected']))<.024,'扩散器通道 '+str(ramp))
            for fy in info['fin_y']:
                hits=ray(x0+.115,fy)
                need(hits and hits[0]<ramp[1]-.021,'导流片 Y='+str(fy))
            record[k]=ramp
        else:raise ValueError('未注册的网格检查 '+k)
    print(record,flush=True)
    encode(loc/'part_checks.json',record)
    return record
if __name__=='__main__':
    tag=sys.argv[1]
    if re.fullmatch(r'q6-[0-9a-f]{14}',tag) and sys.argv[2:]==['--audit-only']:
        case=Path(r'\\wsl.localhost\AeroUbuntu\home\aero\aero-p6')/tag
        if any('Mesh OK.' not in (case/log).read_text() for log in ('log.ext','log.quality')):
            raise ValueError('Mesh checks required')
        audit(case)
        sys.exit(0)
    if not re.fullmatch('cayman-[a-z0-9_]{8}',tag):raise ValueError(tag)
    loc=Path(r'\\wsl.localhost\AeroUbuntu\home\aero\aero-runs')/tag
    if not decode(loc/'geometry.json').get('variant'):raise ValueError('Variants only')
    if '--audit-only' not in sys.argv:
        if (loc/'0/U').exists():raise ValueError('Existing run')
        fix(loc)
    audit(loc)
