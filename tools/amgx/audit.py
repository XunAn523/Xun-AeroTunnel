"""Read-only by default. Verify all partition files before optionally dropping our isolated field copies."""
import argparse,json,re,shutil,os
from pathlib import Path
from bench import LAB,partition_sha,active

def audit(release):
    if os.geteuid()==0 or active():raise RuntimeError('Idle WSL lab required')
    root=Path.home()/'aero-gpu/p4'
    fields=root/'fields'
    if fields.resolve()!=fields or root!=LAB:raise ValueError('Unexpected cache path')
    results=json.loads((root/'qualified.json').read_text())['results']
    pending={}
    total=0
    for r in results:
        if not re.fullmatch('[0-9a-f]{64}',r['sha']):raise ValueError('Invalid archive digest')
        d=fields/r['sha']
        if not d.exists():continue
        if d.resolve()!=d or d.parent!=fields:raise ValueError('Cache redirected')
        if d not in pending:
            ready=json.loads((d/'ready.json').read_text())
            if ready['archive']!=d.name or ready['partition']!=partition_sha(d):raise ValueError('Changed cache '+d.name)
            if any(p.is_symlink() for p in d.rglob('*')):raise ValueError('Unexpected link in cache')
            pending[d]=ready['partition']
            total+=sum(p.stat().st_size for p in d.rglob('*') if p.is_file())
        if pending[d]!=r['partition']:raise ValueError('Unmatched partition')
    print('Verified partitions',len(pending),'bytes',total)
    if release and pending:
        if active():raise RuntimeError('A solver has started')
        for link in (root/'runs').glob('*/*/*/run-*/*'):
            if link.is_symlink() and link.resolve().parent in pending:link.unlink()
        for directory in pending:shutil.rmtree(directory)
        print('Released temporary fields. Logs, traces and results retained.')

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--release-fields',action='store_true')
    audit(p.parse_args().release_fields)
