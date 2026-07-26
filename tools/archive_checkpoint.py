"""Archive a verified, unsolved checkpoint without solver scratch files."""
from pathlib import Path
from tools.mesh_checkpoint import files,manifest
import sys,re,zipfile,os,uuid
def archive(tag):
    if not re.fullmatch('cayman-[a-z0-9_]{8}',tag):raise ValueError('Invalid checkpoint ID')
    src=Path.home()/'aero-runs'/tag
    h=manifest(src)
    if (src/'ready.sha256').read_text()!=h:raise ValueError('STALE_MESH')
    dest=Path('local-data/mesh')/tag/'checkpoint.zip'
    if dest.is_file():
        with zipfile.ZipFile(dest) as f:
            if f.read('ready.sha256').decode()==h and f.testzip() is None:return
        raise ValueError('CHECKPOINT_CONFLICT')
    tmp=dest.with_suffix('.'+uuid.uuid4().hex+'.tmp')
    with zipfile.ZipFile(tmp,'x',zipfile.ZIP_DEFLATED,compresslevel=2) as f:
        for p in [*files(src),src/'ready.sha256']:f.write(p,p.relative_to(src))
    if manifest(src)!=h:raise ValueError('Mesh changed')
    tmp.rename(dest)
if __name__=='__main__':archive(sys.argv[1])
