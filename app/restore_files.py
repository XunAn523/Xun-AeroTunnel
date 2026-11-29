"""Reconstruct archived files in a new directory without overwriting local changes."""
from pathlib import Path
from app.infra import ROOT,HOME,PG
from app.database import sql
from app.objects import verify
import sys,hashlib,concurrent.futures
def export_files(dest):
    dest=Path(dest).resolve()
    dest.mkdir(parents=True,exist_ok=False)
    with sql() as c:
        rows=c.execute("""select path,sha from file_index join artifact on artifact.id=file_index.artifact_id
            join blob using(sha) where state='ready'""").fetchall()
    prepared=[]
    for key,sha in rows:
        if ':' in key or '\\' in key:raise ValueError('Invalid file name')
        if not key or Path(key).is_absolute() or '..' in Path(key).parts:raise ValueError('Unsafe path')
        out=dest/key
        out.parent.mkdir(exist_ok=True,parents=True)
        if not out.parent.resolve().is_relative_to(dest):raise ValueError('Unsafe path '+key)
        prepared.append((out,sha))
    def recover(row):
        out,sha=row
        with out.open('xb') as f:verify(sha,f)
    with concurrent.futures.ThreadPoolExecutor(4) as ex:list(ex.map(recover,prepared))
    print('Recovered and verified',len(rows),'files in',dest)
if __name__=='__main__':
    if not PG or len(sys.argv)!=2:raise RuntimeError('Destination required')
    export_files(sys.argv[1])