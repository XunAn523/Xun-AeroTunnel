"""Matched P5/P6 continuation and mesh audit. No production writes or sampling."""
import json,sys,csv,statistics as st,re,math,os
from flow_lab import ROOT,CAT,CARS,ref,sha,write,runtime,solve
from qualify import compare as compare_same

from qualify import telemetry
import amgx_solver,zipfile
from bench import old


docs=ref.HERE/'docs/v2'
def export(file,rows):
    with (docs/file).open('w',newline='',encoding='utf-8-sig') as fp:
        w=csv.DictWriter(fp,fieldnames=list(dict.fromkeys(k for r in rows for k in r)))
        w.writeheader();w.writerows(rows)

def read(src,path,steps):
    r=json.loads(path.read_text())
    e=r['backend']
    if any(r[k]!=src[k] for k in src if k!='archive') or r['steps']!=steps or not math.isfinite(r['seconds']) or r['seconds']<=0:raise ValueError(str(path))
    if not re.fullmatch('trial-[a-z0-9_]{8}',r['log']) or r['archive']!=src['sha']:raise ValueError('Input reference')
    if path.parent.name!=f"{e}-{r['ranks']}-{r['mode']}":raise ValueError('Backend mismatch')
    d=path.parent/r['log']
    if sha(d/'log.simpleFoam')!=r['log_sha']:raise ValueError('Log mismatch')
    log=(d/'log.simpleFoam').read_text(errors='replace')
    if e=='async':
        if r['plugin']!=sha(old.ROOT/'lib'/runtime.LIB):raise ValueError('Plugin changed')
        if any(v!=r[k] for k,v in runtime.evidence(log,steps).items()):raise ValueError('Missing CUDA evidence')
    elif e=='amgx':
        if r['plugin']!=sha(old.ROOT/'lib'/amgx_solver.LIBS['amgx']):raise ValueError('Plugin changed')
        amgx_solver.check_log(e,log,steps);amgx_solver.verify_device(e,log)
    else:old.check_log(e,log,steps)
    residuals=re.findall(r'Solving for p, Initial residual = ([^,]+), Final residual = ([^,]+), No Iterations (\d+)',log)
    if len(residuals)!=steps or any(not 0<=float(b)<=max(1.0001e-7,.01001*float(a)) for a,b,_ in residuals):raise ValueError('Pressure tolerance')
    r['max_final_residual']=max(float(b) for a,b,_ in residuals)
    if e in ('amgx','async'):r.update(telemetry(log,r['cells']))
    trace=ref.read_loads(src,d/'postProcessing/loads/1000',steps)
    if trace!=r['trace'] or any(st.mean(t[k] for t in trace)!=v for k,v in r['means'].items()):raise ValueError('Trace mismatch')
    return r

def score(cpu,r):
    vals=compare_same(cpu,r,different_decomposition=cpu['ranks']!=r['ranks'])
    return {**{k:v for k,v in r.items() if k not in ('trace','means','archive')},'parts':'+'.join(r['parts']) or 'stock',**r['means'],**vals}

def screen():
    picked={};out=[]
    for src in CARS:
        base=ROOT/'screen'/src['run']
        cpu=read(src,base/'cpu-12-default/result.json',4)
        rows=[score(cpu,read(src,p,4)) for p in sorted(base.glob('*/result.json'))]
        if not set(runtime.RANKS)<={r['ranks'] for r in rows}:raise ValueError('Incomplete rank sweep')
        good=[r for r in rows if r['passed'] and r['steps_passed'] and (r['ranks'],r['mode'])!=(12,'default')]
        fastest=min(good,key=lambda r:r['seconds'])
        picked[src['vehicle']]={k:fastest[k] for k in ('ranks','mode')}
        out+=rows
        print(src['model'],[(r['ranks'],r['mode'],round(r['seconds'],2),r['steps_passed']) for r in rows])
    export('p5-mpi.csv',out)
    write(ROOT/'selected.json',picked)
    print(picked)

def mesh():
    out=[]
    geometries={}
    for src in CAT:
        with zipfile.ZipFile(ref.HERE/src['archive']) as z:
            g=json.loads(z.read(next(p for p in z.namelist() if p.endswith('/geometry.json'))))
            files=[next(p for p in z.infolist() if p.filename.endswith('/constant/polyMesh/'+k)) for k in ['points','faces','owner','neighbour','boundary']]
            key=(src['vehicle'],tuple(sorted(g['stl_sha256'].items())),tuple((p.CRC,p.file_size) for p in files))
            geometries.setdefault(key,[]).append(src['run'])
    for src in CAT:
        base=ROOT/'mesh'/src['run']/'12'
        if not (base/'result.json').exists():continue
        r=json.loads((base/'result.json').read_text())
        q=json.loads((base/'checks.json').read_text())
        if r['archive']!=src['sha'] or r['ranks']!=12 or not re.fullmatch('trial-[a-z0-9_]{8}',r['folder']):raise ValueError('Mesh mismatch')
        folder=base/r['folder']
        quality=(folder/'log.quality').read_text()
        ext=(folder/'log.extended').read_text()
        concave=re.search(r'Concave cells.*number of cells: (\d+)',ext)
        if not q['passed'] or 'Mesh OK.' not in quality or 'Number of regions: 1 (OK)' not in quality or q['cells']!=int(re.search(r'cells:\s+(\d+)',quality)[1]):
            raise ValueError('Mesh did not meet project thresholds')
        if 'Mesh OK.' not in ext and not (concave and 'Failed 1 mesh checks.' in ext):raise ValueError('Unexpected extended check')
        with zipfile.ZipFile(ref.HERE/src['archive']) as z:
            history=json.loads(z.read(next(k for k in z.namelist() if k.endswith('/stages.json'))))
        serial=next(t['elapsed_s'] for t in history if t['log']=='log.snappyHexMesh')
        stages={t['log'][4:]:t['elapsed_s'] for t in r['stages']}
        new=sum(stages[k] for k in ['snappyHexMesh','reconstructMesh','decomposeMesh'])
        cells=next(int(x['cells']) for x in csv.DictReader((docs/'p4-amgx.csv').open(encoding='utf-8-sig')) if x['run']==src['run'])
        covers=next(v for v in geometries.values() if src['run'] in v)
        out.append(dict(run=src['run'],covers=','.join(covers),model=src['model'],vehicle=src['vehicle'],serial_snappy_s=serial,**stages,
            parallel_with_partition_s=new,ratio=serial/new,archive_cells=cells,raw_cells=r['cells'],final_cells=q.get('cells'),
            delta_cells=q['cells']-cells if q['passed'] else None,checks_passed=q['passed'],checks_s=q['seconds'],extended_ok='Mesh OK.' in ext,concave_cells=int(concave[1]) if concave else 0))
    if sorted(k for row in out for k in row['covers'].split(','))!=sorted(r['run'] for r in CAT):
        raise ValueError('Incomplete mesh coverage')
    export('p5-mesh.csv',out)
    return out

def measured():
    out=[]
    chosen=json.loads((ROOT/'selected.json').read_text())
    for src in CAT:
        base=ROOT/'matched'/src['run']
        cpu=read(src,base/'cpu-12-default/result.json',10)
        sync=read(src,base/'amgx-12-default/result.json',10)
        for label,e,n,mode in [('baseline','cpu',12,'default'),('tuned','cpu',chosen[src['vehicle']]['ranks'],chosen[src['vehicle']]['mode']),
                               ('amgx','amgx',12,'default'),('pipeline','async',12,'default')]:
            r=read(src,base/f'{e}-{n}-{mode}/result.json',10)
            if r['series']!='matched':raise ValueError('series')
            row=dict(candidate=label,**score(cpu,r))
            if e=='async':
                delta=score(sync,r)
                row.update(vs_sync_mean_N=delta['max_delta_N'],vs_sync_peak_N=delta['max_step_N'],
                           vs_sync_Cd=delta['delta_Cd'],vs_sync_ok=delta['passed'] and delta['steps_passed'])
            out.append(row)
    export('p56-solver.csv',out)
    for v in ['all',*chosen]:
        for label in ('baseline','tuned','amgx','pipeline'):
            a=[r for r in out if r['candidate']==label and v in ('all',r['vehicle'])]
            print(v,label,len(a),round(st.mean(x['seconds'] for x in a),3),sum(r['passed'] and r['steps_passed'] for r in a),
                  round(max(r['max_delta_N'] for r in a),6),round(max(r['max_step_N'] for r in a),6))
    return out

if __name__=='__main__':
    if sys.argv[1]=='screen':screen()
    elif sys.argv[1]=='mesh':print(mesh())
    elif sys.argv[1]=='measured':measured()

def stable(a,b):
    ratios=[u['seconds']/v['seconds'] for u,v in zip(a,b)]
    return len(a)>=3 and st.median(ratios)<=.95 and sum(r<1 for r in ratios)*3>=2*len(a) and st.mean(ratios)<=.95

def cohort(rows,vid):
    return {k:[r for r in rows if r['vehicle']==vid and r['candidate']==k] for k in ('baseline','tuned','amgx','pipeline')}

def passed(rows):
    return bool(rows) and all(r['passed'] and r['steps_passed'] and r.get('vs_sync_ok',True) for r in rows)

def confirm(short,run=False):
    """Require a fresh 100-step repeat for any proposed default. Use existing 90 km/h fields."""
    picks=json.loads((ROOT/'selected.json').read_text())
    out=[]
    for i,src in enumerate(CARS):
        vid=src['vehicle']
        group=cohort(short,vid)
        pick=picks[vid]
        cpu=passed(group['tuned']) and stable(group['tuned'],group['baseline'])
        gpu=passed(group['pipeline']) and stable(group['pipeline'],group['amgx'])
        if not (cpu or gpu):continue
        tests=[('baseline','cpu',12,'default'),('amgx','amgx',12,'default')]
        if cpu:tests.append(('tuned','cpu',pick['ranks'],pick['mode']))
        if gpu:tests.append(('pipeline','async',12,'default'))
        runs={}
        for label,backend,n,mode in tests[::1-2*i]:
            if run:solve(src,backend,n,100,mode,'confirm')
            p=ROOT/'confirm'/src['run']/f'{backend}-{n}-{mode}/result.json'
            result=read(src,p,100)
            if result['series']!='confirm':raise ValueError('Incorrect repeat')
            runs[label]=result
        for label,r in runs.items():
            row=dict(candidate=label,**score(runs['baseline'],r))
            if label=='pipeline':
                compare=score(runs['amgx'],r)
                row.update(vs_sync_peak_N=compare['max_step_N'],vs_sync_ok=passed([compare]))
            out.append(row)
            print('100 steps',vid,label,round(r['seconds'],3),passed([row]),row['max_step_N'])
    if out:export('p56-confirm.csv',out)
    return out

def publish():
    """Only make decisions from complete matched runs. Keep the signed P4 profile untouched."""
    from batch_lab import compare
    batch=compare()
    grid=mesh()
    if not grid or not all(x['checks_passed'] for x in grid):raise ValueError('Missing mesh tests')
    out=measured()
    selected=json.loads((ROOT/'selected.json').read_text())
    repeats=confirm(out)
    vehicles={}
    for vid,pick in selected.items():
        groups=cohort(out,vid)
        long=cohort(repeats,vid)
        cpu_ok=passed(groups['tuned']+long['tuned'])
        async_ok=passed(groups['pipeline']+long['pipeline'])
        def gains(a,b):
            return bool(passed(long[a]) and passed(long[b]) and long[a][0]['seconds']<=.95*long[b][0]['seconds']
                        and stable(groups[a],groups[b]))
        vehicles[vid]=dict(**pick,count=len(groups['baseline']),cpu_ok=cpu_ok,async_ok=async_ok,
           cpu_auto=cpu_ok and gains('tuned','baseline'),
           async_auto=async_ok and gains('pipeline','amgx'),
           confirm={k:{'seconds':a[0]['seconds'],'passed':passed(a)} for k,a in long.items() if a},
           **{k:st.mean(r['seconds'] for r in a) for k,a in groups.items()})
    files=('tools/cayman_case.py','tools/parallel_mesh.py','tools/stock_run.py','tools/job_stage.py','tools/p567/runtime.py')
    cpu_model=re.search('model name[ \t]*: (.*)',open('/proc/cpuinfo').read())[1].strip()
    data=dict(version=1,vehicles=vehicles,cpu_model=cpu_model,batch=batch,files={f:sha(ref.HERE/f) for f in files},env=sha(old.ROOT/'env'),
        plugin=sha(old.ROOT/'lib'/runtime.LIB),logical=len(os.sched_getaffinity(0)),
        meshes=dict(total=len(grid),passed=sum(m['checks_passed'] for m in grid),
                    serial_s=st.median(r['serial_snappy_s'] for r in grid),parallel_s=st.median(r['parallel_with_partition_s'] for r in grid)))
    write(ROOT/'qualified.json',data)
    print('Qualified',vehicles)

if __name__=='__main__' and sys.argv[1]=='confirm':confirm(measured(),True)
if __name__=='__main__' and sys.argv[1]=='publish':publish()
