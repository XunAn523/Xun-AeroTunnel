"""Inventory of project originals. Excludes credentials, models used for inference and scratch jobs."""
from app.objects import *
import json,concurrent.futures
def inventory():
    for d in ['model','results','work/underbody','local-data/assemblies','local-data/mesh','local-data/verified','local-data/comparisons','local-data/captures','local-data/jobs']:
        for f in (ROOT/d).rglob('*'):
            if f.is_file() and not f.is_symlink() and (d!='local-data/jobs' or f.suffix in ['.log','.json','.txt']):
                yield f.relative_to(ROOT).as_posix()
def sync(manifest=None):
    files=manifest or dict.fromkeys(inventory())
    def upload(key):
        p=ROOT/key
        kind=key.split('/')[0 if not key.startswith('local-data') else 1]
        return register(p,kind,expected=files[key][1] if files[key] else None)
    with concurrent.futures.ThreadPoolExecutor(4) as t:
        for i,_ in enumerate(t.map(upload,sorted(files,key=lambda k:-(ROOT/k).stat().st_size))):
            if i%50==0:print(i,len(files),flush=True)
    with sql() as c:print(c.execute('select count(*),sum(bytes) from blob').fetchone())
if __name__=='__main__':sync()