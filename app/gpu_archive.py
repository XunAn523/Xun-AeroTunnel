"""Bounded disposable local cache, derived only from signed published archives."""
import gzip, hashlib, json, threading, tempfile, os, re
from pathlib import Path
import numpy as np
from app import regions as rg, device, results, drag, fleet
from app.store import ROOT,WSROOT,digest,sha

DIMS=(160,64,40)
CACHE=ROOT/'work'/'gpu-field-cache'
LOCK=threading.Lock()
EXTRA=rg.SOURCE/'volume.H'

def version():
    return digest([rg.build_id(),sha(EXTRA),DIMS,'cell-1'])[:16]

def executable():
    folder=WSROOT/('field-tool-'+version())
    if not (folder/'regionFoam').is_file():
        (folder/'Make').mkdir(exist_ok=True,parents=True)
        for f in rg.FILES:
            source=(rg.SOURCE/f).read_text()
            if f=='regionFoam.C':
                source=source.replace('    return wake?0:6;',EXTRA.read_text()+'\n    return wake?0:6;')
            (folder/f).write_text(source,encoding='utf8',newline='\n')
        rg.wsl('cd "$1" && nice -n 15 wmake',folder.name)
    return folder.name

def published(tag):
    rows=fleet.directory(run_ids=[tag])
    if not rows or rows[0]['run_id']!=tag:raise ValueError('请先选择已发布的 CFD 算例')
    return rows[0]

def cache(r,*,existing=False):
    if r['steps']!=1000 or r['yaw_deg']!=0:raise ValueError('目前需要有第 1000 步完整零偏航场的归档')
    _,g,stock=device.inputs(r['vehicle_id'])
    if g['source_sha256']!=r['source_sha256']:raise ValueError('车辆标定已变化')
    path=results.path(r['run_id'])/'case.zip'
    key=digest([version(),r['run_id'],r['manifest'],g['stl_sha256'],g['body_bounds_m'],g['wheels'],sha(ROOT/'app/region_parts.py'),rg.VERSION])
    folder=CACHE/key
    with LOCK:
        if (folder/'meta.json').is_file():
            if not existing:os.utime(folder,None)
            return folder
        if existing:raise FileNotFoundError('尚无已核验的壁面缓存')
        drag.analyse(r)
        folder.mkdir(parents=True,exist_ok=True)
        lo,hi=g['body_bounds_m']
        L=hi[0]-lo[0];radius=max(abs(lo[1]),abs(hi[1]))*1.55
        bounds=[[lo[0]-.21*L,-radius,0],[hi[0]+1.12*L,radius,hi[2]*1.65]]
        with tempfile.TemporaryDirectory(dir=WSROOT,prefix='xa-volume-') as tmp:
            loc=Path(tmp)
            (loc/'grid.in').write_text(' '.join(map(str,(*DIMS,*bounds[0],*bounds[1]))))
            geom,w,t,u=rg.extract(path,loc,r,g,volume_tool=executable())
            raw=(loc/'volume.bin').read_bytes()
            v=np.frombuffer(raw,'<f4').reshape(*DIMS[::-1],6)
            if not np.isfinite(v).all() or v[...,3].mean()<.4:raise ValueError('三维场缺失或异常')
        if geom.get('variant',{}).get('original_body',geom['stl_sha256']['body'])!=g['stl_sha256']['body']:
            raise ValueError('车型几何签名不符')
        area=np.linalg.norm(w[:,6:9],axis=1)
        if np.any(area<=0):raise ValueError('存在无效壁面')
        ids=rg.zones(g,w,area)
        b=w[:,0]==0
        kit,assign=rg.parts(r,geom,stock,w[b,3:6],np.sqrt(area[b]))
        ids[b]=np.where(assign>0,len(rg.NAMES)+assign-1,ids[b])
        meta=dict(bounds=bounds,dims=DIMS,run=r['run_id'],speed=r['speed_mps'],zones=[*rg.NAMES,*kit],
                  field_sha=hashlib.sha256(raw).hexdigest(),version=version())
        np.savez(folder/'walls.npz',w=w,ids=ids.astype('i4'))
        (folder/'volume.gz').write_bytes(gzip.compress(raw,compresslevel=2,mtime=0))
        meta['wall_sha']=sha(folder/'walls.npz')
        (folder/'tmp.json').write_text(json.dumps(meta))
        os.replace(folder/'tmp.json',folder/'meta.json')
        # Only prune our own reproducible cache files, never archives or database objects.
        valid=(x for x in CACHE.iterdir() if re.fullmatch('[0-9a-f]{64}',x.name)
               and x.is_dir() and not x.is_symlink() and not x.is_junction() and (x/'meta.json').is_file())
        for old in sorted(valid,key=lambda x:x.stat().st_mtime,reverse=True)[32:]:
            for name in ['meta.json','walls.npz','volume.gz']:(old/name).unlink(missing_ok=True)
        return folder

def read(r,volume=False,*,existing=False):
    folder=cache(r,existing=True) if existing else cache(r)
    with LOCK:
        meta=json.loads((folder/'meta.json').read_text())
        if volume:
            raw=gzip.decompress((folder/'volume.gz').read_bytes())
            if hashlib.sha256(raw).hexdigest()!=meta['field_sha']:raise ValueError('流场缓存校验失败')
            return meta,raw
        if sha(folder/'walls.npz')!=meta['wall_sha']:raise ValueError('壁面缓存校验失败')
        with np.load(folder/'walls.npz',allow_pickle=False) as f:return meta,f['w'],f['ids']
