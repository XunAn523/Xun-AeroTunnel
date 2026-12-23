"""Verify every input and retain the evidence. Only generated P5–P7 data are releasable."""
import os,json,re,shutil,argparse
from flow_lab import ROOT,CAT,ref,sha,active,write
from report import mesh,measured,confirm,passed
from batch_lab import compare

def require(cond,label):
    if not cond:raise RuntimeError(str(label))

def directory(path,root):
    require(path.is_relative_to(root) and path.is_dir() and path.resolve()==path and path!=root,path)
    return path

def audit(release):
    require(os.geteuid()!=0 and ROOT==ROOT.resolve() and not active(),'Expected idle WSL benchmark')
    data=json.loads((ROOT/'qualified.json').read_text())
    results=measured()
    repeats=confirm(results)
    batch=compare()
    grids=mesh()
    require(data['batch']==batch and batch['count']==batch['passed']==len(CAT),'Batch audit failed')
    hashes=set()
    for src in CAT:
        archive=(ref.HERE/src['archive']).resolve()
        require(archive.is_relative_to(ref.HERE) and archive.name=='case.zip' and sha(archive)==src['sha'],archive)
        hashes.add(src['sha'])
        print('ARCHIVE OK',src['run'],flush=True)
    scratch=directory(ROOT/'flow/fields',ROOT)
    if (ROOT/'released.json').is_file():
        require(not list(scratch.iterdir()),'Unexpected new fields')
        print('Already released')
        return
    targets=[]
    links=[]
    partitions=set()
    for p in scratch.iterdir():
        directory(p,scratch)
        require(re.fullmatch('[a-f0-9]{64}(-(4|8|16|20|24|32))?',p.name),p)
        meta=json.loads((p/'ready.json').read_text())
        require(meta['archive']==p.name[:64] and meta['archive'] in hashes,p)
        require(ref.partition_sha(p)==meta['partition'],p)
        for l in (x for x in p.iterdir() if x.is_symlink()):
            require(l.name in ('constant','1000') and l.resolve()==scratch/meta['archive']/l.name,l)
        partitions.add(meta['partition'])
        targets.append(p)
    require(partitions and all(r['partition'] in partitions for r in results+repeats),'Partitions')
    for name in ('screen','pilot','matched','sequential','overlap','confirm'):
        if not (ROOT/name).exists():continue
        parent=directory(ROOT/name,ROOT)
        for r in parent.glob('*/*/result.json'):
            record=json.loads(r.read_text())
            require(record['partition'] in partitions and record['sha'] in hashes,r)
            require(re.fullmatch('trial-[a-z0-9_]{8}',record['log']),r)
            trial=directory(r.parent/record['log'],parent)
            require(sha(trial/'log.simpleFoam')==record['log_sha'],trial)
            for l in trial.iterdir():
                if not l.is_symlink():continue
                require(re.fullmatch('constant|1000|processor[0-9]+',l.name) and l.resolve().is_relative_to(scratch),l)
                links.append(l)
    for g in grids:
        base=directory(ROOT/'mesh'/g['run']/'12',ROOT)
        meta=json.loads((base/'result.json').read_text())
        require(meta['archive'] in hashes and meta['run']==g['run'] and g['checks_passed'],base)
        trial=directory(base/meta['folder'],base)
        for p in trial.iterdir():
            if re.fullmatch('constant|prejoin[1-9]|before_optimization',p.name):
                targets.append(directory(p,trial))
    total=sum(p.stat().st_size for d in targets for p in d.rglob('*') if not p.is_symlink() and p.is_file())
    summary=dict(archives=len(hashes),partitions=len(partitions),fields=len(list(scratch.iterdir())),mesh_count=len(grids),
                 links=len(links),bytes=total,solvers=len(results),repeats=len(repeats),batch=batch['count'])
    print(summary)
    if release:
        require(not active(),'A new CFD process started')
        for l in links:l.unlink()
        for p in targets:shutil.rmtree(directory(p,ROOT))
        write(ROOT/'released.json',summary)
        print('Released input copies only. Results, logs and qualification records retained.')
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--release-fields',action='store_true')
    audit(parser.parse_args().release_fields)
