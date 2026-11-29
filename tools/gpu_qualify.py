"""Qualify a matched pair of 100-step *continuations* per engine. Never replaces CPU as default."""
import argparse,csv,hashlib,json,math,re,statistics
from pathlib import Path
if __package__:
    from .gpu_solver import ROOT,RANKS,LIBS,check_log,verify_device
else:
    from gpu_solver import ROOT,RANKS,LIBS,check_log,verify_device

def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()

def vehicle(row):
    name=row['vehicle'].lower()
    if 'cayman' in name:return 'cayman-987-2'
    if 'gr86' in name:return 'gr86-zn8'
    raise ValueError(name)

def read_case(name):
    if not re.fullmatch('cayman-[a-z0-9_]{8}-(cpu|petsc|ogl)-[a-z0-9_]{8}',name):raise ValueError(name)
    d=ROOT/'bench'/name
    r=json.loads((d/'result.json').read_text())
    b=r['backend']
    if (r['case']!=name or r['steps']!=100 or r['mpi']!=RANKS[b] or r['kmh']!=90
        or r['solve_s']<=0 or r['cells']<1_000_000):raise ValueError('Invalid benchmark: '+name)
    log=(d/'log.simpleFoam').read_text(errors='replace')
    check_log(b,log,100)
    if b!='cpu' and r['solver_sha']!=digest(Path(__file__).with_name('gpu_solver.py')):
        raise ValueError('Adapter changed after benchmark')
    verify_device(b,log,(d/'petsc-profile.txt').read_text() if b=='petsc' else '')
    return r

def compare(reference,row):
    for k in ['state_sha','source','vehicle','kmh','steps','cells']:
        if reference[k]!=row[k]:raise ValueError('Mismatched input '+k)
    out={**row,'speedup':reference['solve_s']/row['solve_s'],'passed':True}
    for k in ('drag_N','front_N','rear_N','Cd'):
        delta=row[k]-reference[k]
        limit=(.01*abs(reference[k]) if k in ('Cd','drag_N') else max(1,.02*abs(reference[k])))
        if not math.isfinite(delta) or abs(delta)>limit:out['passed']=False
        out['delta_'+k]=delta
    return out

def report(cases):
    data={}
    for name in cases:
        row=read_case(name)
        key=(vehicle(row),row['backend'])
        if key in data:raise ValueError('Duplicate result for '+str(key))
        data[key]=row
    engines={}
    results=[]
    for engine in sorted({b for _,b in data}):
        pair=[]
        for car in ('cayman-987-2','gr86-zn8'):
            score=compare(data[car,'cpu'],data[car,engine])
            results.append(score)
            pair.append(score)
        if engine!='cpu':
            engines[engine]=dict(mpi_ranks=RANKS[engine],passed=all(r['passed'] for r in pair),
                vehicles=[vehicle(r) for r in pair],solver_sha=pair[0]['solver_sha'],
                library_sha=digest(ROOT/'lib'/LIBS[engine]),
                environment_sha=digest(ROOT/'env'),
                mean_speedup=statistics.geometric_mean(s['speedup'] for s in pair),
                bench=[r['case'] for r in pair])
    return dict(engines=engines,results=results)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('cases',nargs='+')
    p.add_argument('--enable',action='store_true')
    args=p.parse_args()
    result=report(args.cases)
    text=json.dumps(result,allow_nan=False,indent=2)
    (ROOT/'comparison.json').write_text(text)
    with (ROOT/'comparison.csv').open('w',newline='') as f:
        csvout=csv.DictWriter(f,fieldnames=list(result['results'][0]))
        csvout.writeheader()
        csvout.writerows(result['results'])
    if args.enable:
        if not result['engines']:raise ValueError('No GPU results')
        tmp=ROOT/'qualified.json.tmp'
        tmp.write_text(text)
        tmp.replace(ROOT/'qualified.json')
    for r in result['results']:
        print(r['vehicle'],r['backend'],r['passed'],*[round(r[k],5) for k in ('solve_s','speedup','Cd','drag_N','front_N','rear_N')])
