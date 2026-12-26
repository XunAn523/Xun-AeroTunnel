"""Read-only, whole-vehicle, last-field force and wake diagnostics."""
from pathlib import Path
from app import region_loads as loads
import json, math, re, tempfile, subprocess, shutil, threading, zipfile, gzip
import numpy as np
from app import store, fleet, drag, objects, results, diagnostics, speed
from app.store import ROOT,WSROOT,sql,sha,digest,run_py
SOURCE=ROOT/'tools'/'regionFoam'
FILES=('regionFoam.C','Make/options','Make/files')
_LOCK=threading.Lock()
VERSION='region-2'
NAMES={'nose':'车头及前盖','front_side':'前侧围','cabin':'风挡与车顶','side':'车身侧面',
       'tail':'车尾及后盖','rear_side':'后侧围','floor':'底盘','fl':'左前轮','fr':'右前轮','rl':'左后轮','rr':'右后轮'}
PARTS={'rear_wing':'尾翼','front_canard':'前风刃','rear_diffuser':'后扩散器','custom_stl':'自定义件'}
def build_id():
    return digest([sha(SOURCE/f) for f in FILES])[:16]

def wsl(command,*args):
    cmd=['wsl.exe','-d','AeroUbuntu','-u','aero','--exec','/bin/bash','-c',
         'source /usr/lib/openfoam/openfoam2412/etc/bashrc && test "$WM_PROJECT_VERSION" = v2412 && cd /home/aero/aero-runs && '+command,'xa',*args]
    r=subprocess.run(cmd,capture_output=True,creationflags=0x8000000,timeout=180)
    if r.returncode:
        msg=(r.stdout+r.stderr).decode('utf8','replace').replace('\x00','')
        raise ValueError('OpenFOAM 末场读取失败 '+msg[-450:])

def executable():
    folder=WSROOT/('region-tool-'+build_id())
    if not (folder/'regionFoam').is_file():
        (folder/'Make').mkdir(exist_ok=True,parents=True)
        for f in FILES:shutil.copyfile(SOURCE/f,folder/f)
        wsl('cd "$1" && nice -n 15 wmake',folder.name)
    return folder.name

def extract(path,folder,r,g,*,volume_tool=None):
    """Only read the published mesh and fields. Never run case scripts or function objects."""
    files=['system/fvSolution','system/fvSchemes','constant/turbulenceProperties','constant/transportProperties']
    files+=['constant/polyMesh/'+n for n in ('points','faces','owner','neighbour','boundary')]
    files+=['1000/'+n for n in ('U','p','k','omega','nut','phi')]
    with zipfile.ZipFile(path) as z:
        key=next(k for k in z.namelist() if k.endswith('postProcessing/loads/0/force.dat'))
        prefix=key.split('postProcessing/')[0]
        geom=json.loads(z.read(prefix+'geometry.json'))
        if geom['source_sha256']!=r['source_sha256']:raise ValueError('车型源文件不匹配')
        for name in files:
            dest=folder/name
            dest.parent.mkdir(exist_ok=True,parents=True)
            if z.getinfo(prefix+name).file_size>512*1024**2:raise ValueError('场文件异常')
            data=z.read(prefix+name)
            if any(t in data for t in (b'#codeStream',b'#include',b'#calc',b'codedFixedValue',b'codedMixed',b'codeInclude')):
                raise ValueError('仅支持自包含的标准场文件')
            dest.write_bytes(data)
    (folder/'system/controlDict').write_text("""FoamFile
{
 version 2.0;
 format ascii;
 class dictionary;
 object controlDict;
}
application regionFoam;
startFrom startTime;
startTime 1000;
stopAt endTime;
endTime 1000;
deltaT 1;
writeControl timeStep;
writeInterval 1;
runTimeModifiable false;
""",encoding='ascii')
    low,high=g['body_bounds_m']
    (folder/'region.in').write_text(f"{r['density_kg_m3']} {high[0]} {high[0]-low[0]}",encoding='ascii')
    tool=volume_tool or executable()
    wsl('cd "$1" && nice -n 15 "../$2/regionFoam"',folder.name,tool)
    def load(key,n):
        a=np.fromfile(folder/(key+'.bin'),dtype='<f8').reshape(-1,n)
        if not len(a) or not np.isfinite(a).all():raise ValueError('末场数据缺失或非有限')
        return a
    return geom,np.column_stack((load('walls',12),load('vertical',1))),load('tris',9),load('wake',15)

def parts(r,geom,stock,xyz,widths):
    keys=store.instance_keys(r['parameters'])
    if not keys:return keys,np.zeros(len(xyz),dtype=int)
    aid=r['assembly_id']
    if not re.fullmatch('asm-[a-f0-9]{16}',aid or '') or (geom.get('variant') or {}).get('assembly_id')!=aid:
        raise ValueError('归档装配标识不符')
    folder=store.ASSEMBLIES/aid
    check=store.decode(objects.cache(folder/'checks.json'))
    def checked(k):
        path=objects.cache(folder/(k+'.stl'))
        if sha(path)!=check['parts'][k]['stl_sha256']:raise ValueError('改装件几何签名不符')
        return str(path)
    if geom['variant'].get('original_body')!=sha(stock):raise ValueError('装配原车几何已变更')
    args=dict(stock=str(stock),parts=[checked(k) for k in keys])
    with tempfile.TemporaryDirectory(prefix='xa-zone-') as tmp:
        folderout=Path(tmp)
        (folderout/'parts.json').write_text(json.dumps(args),encoding='utf8')
        np.save(folderout/'candidate.npy',np.column_stack([xyz,np.clip(widths*.65,.006,.022)]))
        run_py('app.region_parts',tmp)
        return keys,np.load(folderout/'matched.npy').astype(int)

def zones(g,w,area):
    # Disjoint partitions in the stock frame, independent of kit size.
    (x0,y0,z0),(x1,y1,z1)=g['body_bounds_m']
    x,y,z=w[:,3:6].T
    axes=[np.mean([g['wheels'][ax+s]['center_m'][0] for s in 'lr']) for ax in 'fr']
    side=(abs(y)>.63*max(abs(y0),abs(y1)))&(np.abs(w[:,7])>.45*area)
    idx=np.select([x<axes[0],x>axes[1]],[np.where(side,1,0),np.where(side,5,4)],np.where(side,3,2))
    idx[(z<z0+.18*(z1-z0))&(w[:,8]>.32*area)]=6
    wheels=w[:,0].astype(int)
    return np.where(wheels>0,wheels+6,idx)

def shear(w,area,q):
    # n points from fluid into the solid. The exported viscous load is fluid on wall.
    n=w[:,6:9]/area[:,None]
    f=w[:,9:12]/area[:,None]
    tangent=f-np.sum(f*n,axis=1)[:,None]*n
    projected=np.sqrt(np.maximum(0,1-n[:,0]**2))
    tau=tangent[:,0]/np.maximum(projected,1e-9)
    ok=(projected>=.50)&(w[:,0]==0)
    # 0 masked, 1 downstream, 2 near zero, 3 reversed. No sign inference at tyres/stagnation.
    state=np.where(ok,np.where(abs(tau)<=.0001*q,2,np.where(tau<0,3,1)),0)
    return tau,state

def clipped_area(points,limits):
    # Clip a triangle against the four sides of the common measurement window.
    verts=list(map(tuple,points))
    for axis,edge,direction in limits:
        if len(verts)<3:return 0.
        out=[]
        a=verts[-1];da=direction*(a[axis]-edge)
        for b in verts:
            db=direction*(b[axis]-edge)
            if (da>=0)!=(db>=0):
                t=da/(da-db)
                out.append((a[0]+t*(b[0]-a[0]),a[1]+t*(b[1]-a[1])))
            if db>=0:out.append(b)
            a,da=b,db
        verts=out
    return abs(sum(a[0]*b[1]-a[1]*b[0] for a,b in zip(verts,verts[1:]+verts[:1])))*.5

def planes(u,g,v):
    (x0,y0,z0),(x1,y1,z1)=g['body_bounds_m']
    length=x1-x0;width=max(abs(y0),abs(y1))*1.3
    stat=[]
    for d in [-1.,.05,.15,.30,.50,1.]:
        sub=u[u[:,0]==d]
        pts=sub[:,6:].reshape(-1,3,3)[:,:,[0 if d<0 else 1,2]]
        left,right=(x1,x1+length) if d<0 else (-width,width)
        limits=[(0,left,1),(0,right,-1),(1,0,1),(1,z1*1.35,-1)]
        inside=np.ones(len(pts),bool);touch=inside.copy()
        for axis,edge,direction in limits:
            mask=(pts[:,:,axis]-edge)*direction>=0
            inside&=mask.all(axis=1);touch&=mask.any(axis=1)
        a,b=(pts[:,1]-pts[:,0]).T,(pts[:,2]-pts[:,0]).T
        weights=np.where(inside,abs(a[0]*b[1]-a[1]*b[0])*.5,0.)
        for i in np.flatnonzero(touch&~inside):weights[i]=clipped_area(pts[i],limits)
        expected=(right-left)*1.35*z1
        if weights.sum()<.95*expected or weights.sum()>1.01*expected:
            raise ValueError('尾流测量窗口覆盖不足或存在重复截面')
        ux=sub[:,3]/v
        stat.append(dict(station=d,area_m2=float(weights.sum()),coverage=float(weights.sum()/expected),
             reverse_m2=float(weights[ux<0].sum()),low_m2=float(weights[ux<.8].sum()),
             mean_ux_ratio=float(np.average(ux,weights=weights))))
    return stat

def pack(tris,rows,u):
    if len(tris)!=len(rows):raise ValueError('壁面三角网格索引错误')
    header=np.array([1,len(tris),len(u)],dtype='<u4')
    # Per triangle: xyz x 3, region, pressure/area, viscous/area, tangential stress, class.
    return gzip.compress(header.tobytes()+np.column_stack((tris,rows)).astype('<f4').tobytes()
                         +u.astype('<f4').tobytes(),compresslevel=3,mtime=0)

def analyse(r):
    from app.device import inputs
    if r['steps']!=1000 or r['yaw_deg']!=0:raise ValueError('当前仅支持第 1000 步、零偏航的已发布壁面归档')
    name,g,stock=inputs(r['vehicle_id'])
    if g.get('source_sha256')!=r['source_sha256']:raise ValueError('原车已重新标定')
    if not math.isclose(g['area_m2'],r['area_m2'],rel_tol=1e-8):raise ValueError('原车参考面积已改变')
    key=digest([VERSION,build_id(),sha(ROOT/'app/region_parts.py'),r['run_id'],r['manifest'],g['stl_sha256'],g['body_bounds_m'],g['wheels'],r['wheelbase_m'],r['dynamic_pressure_Pa'],r['area_m2']])
    with _LOCK:
        old=store.get('region_field',key,missing=True)
        if old:
            try:
                for part in ('artifact','load_artifact'):
                    stored,_,_,size=objects.info(old[part])
                    if objects.s3.head_object(**objects.address(stored))['ContentLength']!=size:break
                else:return old
            except objects.s3.exceptions.ClientError as exc:
                if exc.response['ResponseMetadata']['HTTPStatusCode']!=404:raise
            except ValueError:pass
        proof=drag.analyse(r)
        path=results.path(r['run_id'])/'case.zip'
        with tempfile.TemporaryDirectory(dir=WSROOT,prefix='xa-region-') as tmp:
            geom,w,t,u=extract(path,Path(tmp),r,g)
        if geom.get('variant',{}).get('original_body',geom['stl_sha256']['body'])!=g['stl_sha256']['body']:
            raise ValueError('车身几何与历史模型不匹配')
        with zipfile.ZipFile(path) as z:
            ref=np.array(z.read(next(k for k in z.namelist() if k.endswith('postProcessing/loads/0/force.dat'))).splitlines()[-1].split(),float)
        if ref[0]!=r['steps']:raise ValueError('末步缺失')
        pressure,viscous=w[:,2],w[:,9]
        errors=[abs(float(a.sum()-b)) for a,b in [(pressure,ref[4]),(viscous,ref[7]),(pressure+viscous,ref[1])]]
        if max(errors)>1e-4:raise ValueError(f'末步压力或黏性阻力未闭合，最大误差 {max(errors):.6g} N')
        area=np.linalg.norm(w[:,6:9],axis=1)
        if np.any(area<=0):raise ValueError('零面积壁面')
        q=r['dynamic_pressure_Pa'];refN=q*r['area_m2']
        ids=zones(g,w,area)
        body=w[:,0]==0
        kit,assign=parts(r,geom,stock,w[body,3:6],np.sqrt(area[body]))
        ids[body]=np.where(assign>0,len(NAMES)+assign-1,ids[body])
        labels=dict(NAMES)
        for k in kit:
            kind=store.template_key(k)
            labels[k]=PARTS.get(kind,kind)+(' · '+k.split('__')[1] if '__' in k else '')
        tau,flag=shear(w,area,q)
        vertical=loads.face_loads(w)
        from app.gpu_post import integrate,values
        sums,post_stats=integrate(r,w,ids,len(labels))
        rows=[];notes=[]
        for i,(code,label) in enumerate(labels.items()):
            mask=ids==i
            metrics=values(sums[i],r)
            down,force=metrics['down_N'],metrics['drag_N']
            if code in kit and not mask.any():notes.append(label+' 未能在合并网格中独立定位')
            rows.append(dict(key=code,name=label,faces=int(mask.sum()),**metrics,
                drag_W=force*r['speed_mps'],efficiency=loads.measures(down,force),
                down_coeff=-metrics['Cl'],height_transfer_N=metrics['drag_pitch_Nm']/r['wheelbase_m']))
        if abs(sum(x['drag_N'] for x in rows)-ref[1])>1.e-4:raise ValueError('分区重叠或遗漏')
        summary=dict(post_backend=post_stats['backend'],run_id=r['run_id'],vehicle_id=r['vehicle_id'],name=r['name'],speed_kmh=r['speed_kmh'],
            end_step=r['steps'],mean_drag_N=r['values']['drag_N'],drag_N=float(ref[1]),q_Pa=q,area_m2=r['area_m2'],
            quality=r['quality'],bounds=g['body_bounds_m'],closure_N=max(errors),faces=len(w),regions=rows,
            wake=planes(u,g,r['speed_mps']),notes=notes,case_sha=proof['sha256'],field_id=key)
        errors=loads.verify(path,r,g,vertical,rows)
        summary.update(load_errors=errors,wheelbase_m=r['wheelbase_m'],
            mean_loads={k:r['values'][k] for k in ('drag_N','down_N','pitch_Nm','front_down_N','rear_down_N')},
            pressure_N=float(pressure.sum()),viscous_N=float(viscous.sum()),Cd=float(ref[1])/refN,
            **loads.integrals(vertical,r['wheelbase_m'],refN,r['speed_mps'],float(ref[1])))
        summary['balance_pct']=loads.share(summary['front_down_N'],summary['rear_down_N'])
        field=loads.local_field(w,vertical,area)
        summary['load_artifact']=objects.register(field,'region_load',name=key+'-loads.bin.gz')
        data=pack(t,np.repeat(np.column_stack([ids,pressure/area,viscous/area,tau,flag]),w[:,1].astype(int),axis=0),u)
        summary['artifact']=objects.register(data,'region_field',name=key+'.bin.gz')
        store.put('region_field',key,summary)
        return summary

def report(run_id,reference=''):
    wanted=[run_id]+([reference] if reference and reference!=run_id else [])
    cases={r['run_id']:r for r in fleet.directory(run_ids=wanted)}
    if any(k not in cases for k in wanted):raise ValueError('请使用有完整末步场的已发布算例')
    if len(wanted)>1:
        why=diagnostics.reason(cases[reference],cases[run_id])
        if why:raise ValueError(why)
    b=analyse(cases[run_id])
    a=analyse(cases[reference]) if len(wanted)>1 else None
    if a and (a['bounds']!=b['bounds'] or a['end_step']!=b['end_step']):raise ValueError('分区基准或迭代步不同')
    left={s['key']:s for s in a['regions']} if a else {}
    right={s['key']:s for s in b['regions']}
    fields=(*loads.TOTAL,'reverse_m2')
    rows=[]
    for k in dict.fromkeys([*right,*left]):
        x,y=left.get(k),right.get(k)
        delta=loads.difference(x,y,fields) if a else None
        rows.append(dict(key=k,name=(x or y)['name'],a=x,b=y,delta=delta))
    rows.sort(key=lambda s:-(s['delta'] or s['b'])['drag_N'])
    delta=b['drag_N']-a['drag_N'] if a else None
    delta_loads=loads.compare(a,b,rows)
    mean={k:x-(a['mean_loads'][k] if a else 0) for k,x in b['mean_loads'].items()}
    reversed_sign=[k for k,x in mean.items() if x*(delta_loads or b)[k]<0]
    return dict(mean_loads=mean,opposite_sign=reversed_sign,reference=a,candidate=b,rows=rows,delta_N=delta,delta_loads=delta_loads,ratio_floor_N=loads.MIN_DRAG_N,method=VERSION,submitted=False,training_eligible=False,engineering_release=False,
        note='仅第 1000 步。下压为正，负值为升力。增量效率为新增下压力除以新增阻力，增阻小于 1 N 时不显示。轴荷含阻力俯仰力矩。合并网格按原车分区与零件 STL 近邻归属。分离提示依据逆向壁面剪切，不能判定精确分离线。仅作趋势分析。')

def binary(field_id,vertical=False):
    if not re.fullmatch('[0-9a-f]{64}',field_id):raise ValueError('未知场数据')
    data=store.get('region_field',field_id)
    if data.get('field_id')!=field_id:raise ValueError('分区缓存不匹配')
    return objects.read(data['load_artifact' if vertical else 'artifact'])
