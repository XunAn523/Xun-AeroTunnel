"""Content-addressed user parts. All storage access stays in the service process."""
import json,tempfile,threading
from pathlib import Path
from app.store import DATA,put,run_py,get,pack
from app.spec import sha,publish,normalize,extended,imported_parts

def inspect(raw):
    if not 40<=len(raw)<=12*1024**2:raise ValueError('STL 大小不符，最多 12 MiB')
    with tempfile.TemporaryDirectory(prefix='xa-import-') as tmp:
        p=Path(tmp)/'source.stl'
        p.write_bytes(raw)
        return json.loads(run_py('app.stl_mount',str(p),timeout=60))

def register(raw,name):
    from app import objects
    if not name or len(name)>135 or Path(name).name!=name or not name.lower().endswith('.stl'):raise ValueError('请选择 STL 零件')
    meta=inspect(raw)
    aid=objects.register(raw,'custom_part',name)
    rec=dict(meta,artifact_id=aid,name=name,sha256=objects.info(aid)[0],size=len(raw))
    return put('custom_part',aid,rec)

def ensure(q):
    from app import objects
    q=normalize({'custom_stl':q})['custom_stl']
    aid=q['artifact_id'];h=q['sha256']
    rec=get('custom_part',aid)
    key,_,kind,_=objects.info(aid)
    if rec['sha256']!=h or key!=h or kind!='custom_part':raise ValueError('STL 来源与校验码不匹配')
    dest=DATA/'custom-parts'/(h+'.stl')
    if not dest.is_file() or sha(dest)!=h:
        dest.parent.mkdir(exist_ok=True,parents=True)
        publish(dest,objects.read(aid))

def ensure_all(parts):
    for q in imported_parts(parts).values():ensure(q)

_lock=threading.Lock()
def preview(vehicle_id,parts):
    from app.vehicles import lookup,restore
    lookup(vehicle_id)
    enabled=normalize(parts)
    if not enabled:raise ValueError('请选择零件')
    with _lock:
        if vehicle_id!='cayman-987-2':restore(vehicle_id)
        return json.loads(run_py('app.refit',payload=pack(dict(vehicle_id=vehicle_id,parts=enabled,preview=True))).strip().splitlines()[-1])
