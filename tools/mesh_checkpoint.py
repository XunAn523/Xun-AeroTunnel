"""WSL. Preserve checked meshes as immutable inputs and clone only a matching, complete checkpoint."""
import sys,re,json,hashlib,shutil,tempfile
from pathlib import Path

def files(src):
    for name in ('geometry.json','stages.json','part_checks.json','floor_source.csv','log.extended','log.quality',
            'log.blockMesh','log.snappyHexMesh','log.checkMesh','PILOT_ONLY.txt'):
        yield src/name
    yield from sorted(src.glob('log.join*'))
    yield from sorted(src.glob('log.surface.*'))
    for name in ('constant','system'):
        yield from sorted(p for p in (src/name).rglob('*') if p.is_file())

def manifest(src):
    if (src/'0/U').exists() or (src/'processor0').exists():raise ValueError('This case has already started solving')
    if 'Mesh OK.' not in (src/'log.quality').read_text():raise ValueError('Missing quality gate')
    h=hashlib.sha256()
    for file in files(src):
        if not file.resolve().is_relative_to(src.resolve()):raise ValueError('Invalid path')
        h.update(str(file.relative_to(src)).encode()+b'\0')
        with file.open('rb') as f:
            for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    return h.hexdigest()

def checkpoint(action,tag):
    if not re.fullmatch('cayman-[a-z0-9_]{8}',tag):raise ValueError('Invalid source')
    root=Path.home()/'aero-runs';src=root/tag
    record=src/'ready.sha256';actual=manifest(src)
    if action=='snapshot':
        if record.exists() and record.read_text()!=actual:raise ValueError('STALE_MESH')
        record.write_text(actual)
        print('CHECKPOINT',actual,flush=True)
    elif action=='clone':
        if record.read_text()!=actual:raise ValueError('STALE_MESH')
        dst=Path(tempfile.mkdtemp(prefix='cayman-',dir=root))
        (dst/'0').mkdir()
        for file in files(src):
            target=dst/file.relative_to(src)
            target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(file,target)
        if manifest(dst)!=actual:raise ValueError('INCOMPLETE_MESH_COPY')
        print('CASE',dst,flush=True)
    else:raise ValueError('Invalid checkpoint action')
if __name__=='__main__':checkpoint(*sys.argv[1:])