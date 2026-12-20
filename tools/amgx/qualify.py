"""Re-validate WSL logs, force traces, partitions and binaries before publishing local evidence."""
import argparse,csv,json,math,re,statistics,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from bench import HERE,LAB,RANKS,old,sha,read_loads,hardware
import amgx_solver
ENGINES=('cpu','amgx','ogl','petsc')
LOADS=('drag_N','front_N','rear_N','Cd')

def compare(ref,row,*,different_decomposition=False):
    identity=('run','vehicle','sha','steps','cells','kmh','parts','series','area','rho','yaw','wheelbase')
    if not different_decomposition:identity+=('partition','ranks')
    for k in identity:
        if ref[k]!=row[k]:raise ValueError('Different inputs: '+k)
    if len(row['trace'])!=row['steps'] or len(ref['trace'])!=ref['steps']:
        raise ValueError('Mismatched steps')
    out={'passed':True,'steps_passed':True,'speedup':ref['seconds']/row['seconds']}
    for k in LOADS:
        delta=row['means'][k]-ref['means'][k]
        def within(d,cpu):
            limit=.01*abs(cpu) if k in ('Cd','drag_N') else max(1.,.02*abs(cpu))
            return math.isfinite(d) and abs(d)<=limit
        out['delta_'+k]=delta
        out['passed'] &= within(delta,ref['means'][k])
        pairs=[(v[k]-r[k],r[k]) for v,r in zip(row['trace'],ref['trace'])]
        out['peak_'+k]=max(abs(d) for d,_ in pairs)
        out['steps_passed'] &= all(within(d,v) for d,v in pairs)
    out['max_delta_N']=max(abs(out['delta_'+k]) for k in LOADS[:3])
    out['max_step_N']=max(out['peak_'+k] for k in LOADS[:3])
    return out

def telemetry(log,cells):
    n,nnz,count,dups=map(int,re.search(r'RESIDENT rows=(\d+) nnz=(\d+) compact=(\d+) duplicates=(\d+)',log).groups())
    rows=re.findall(r'phase=(?:re)?setup h2d=(\d+) d2h=(\d+) gather_s=(\S+) device_s=(\S+)',log)
    if not rows or n!=cells or len(rows)!=log.count('XUN_AMGX_CUDA ') or not n<count<nnz:
        raise ValueError('Missing transfer evidence')
    h2d,d2h=8*(count+n),8*n
    if not all(int(up)==h2d and int(down)==d2h for up,down,*_ in rows):raise ValueError('Transfer size mismatch')
    return dict(nnz=nnz,compact=count,duplicates=dups,passes=len(rows),h2d=h2d,d2h=d2h,
        payload_saving=1-(count+2*n)/(nnz+3*n),gather_s=statistics.mean(float(x[2]) for x in rows),
        device_first_s=float(rows[0][3]),device_next_s=statistics.mean(float(x[3]) for x in rows[1:]) if len(rows)>1 else None)

def profiles():
    result={}
    for e in ENGINES:
        module=amgx_solver if e=='amgx' else old
        hashes=dict(adapter=sha(Path(module.__file__)),env=sha(old.ROOT/'env'))
        if e!='cpu':hashes['plugin']=sha(old.ROOT/'lib'/module.LIBS[e])
        result[e]=hashes
    return result

def read(source,series,steps,engine,profile):
    base=LAB/'runs'/series/source['run']/engine
    row=json.loads((base/'result.json').read_text())
    expected={**source,'archive':source['sha'],'backend':engine,'series':series,'steps':steps,'ranks':RANKS,'profile':profile}
    if any(row.get(k)!=v for k,v in expected.items()) or not re.fullmatch('run-[a-z0-9_]{8}',row['log']):
        raise ValueError('Invalid profile '+str(base))
    if not (math.isfinite(row['seconds']) and row['seconds']>0 and row['cells']>0):raise ValueError('Invalid measurements')
    path=base/row['log']
    if sha(path/'log.simpleFoam')!=row['log_sha']:raise ValueError('Log changed')
    log=(path/'log.simpleFoam').read_text(errors='replace')
    solver=amgx_solver if engine=='amgx' else old
    solver.check_log(engine,log,steps)
    residuals=re.findall(r'Solving for p, Initial residual = ([^,]+), Final residual = ([^,]+), No Iterations (\d+)',log)
    if len(residuals)!=steps or any(not (0<=float(b)<=max(1.0001e-7,0.01001*float(a))) for a,b,_ in residuals):
        raise ValueError('Pressure threshold not met')
    if statistics.mean(int(i) for _,_,i in residuals)!=row['iterations']:raise ValueError('Iteration history changed')
    row['max_final_residual']=max(float(b) for _,b,_ in residuals)
    solver.verify_device(engine,log,(path/'petsc-profile.txt').read_text() if engine=='petsc' else '')
    trace=read_loads(source,path/'postProcessing/loads/1000',steps)
    if trace!=row['trace'] or any(statistics.mean(t[k] for t in trace)!=row['means'][k] for k in LOADS):
        raise ValueError('Force history changed')
    blocks=re.split(r'(?m)^Time = \d+\s*$',log)[1:]
    times=[float(re.findall(r'ExecutionTime = (\S+) s',block)[-1]) for block in blocks]
    if len(times)!=steps or not times[-1]>times[0]>0:raise ValueError('Invalid solver timers')
    row.update(first_exec_s=times[0],next_exec_s=(times[-1]-times[0])/(steps-1))
    if engine=='amgx':row.update(telemetry(log,row['cells']))
    return row

def collect(catalog,series,steps,engines,hashes):
    results=[]
    for source in catalog:
        ref=None
        for engine in engines:
            row=read(source,series,steps,engine,hashes[engine])
            if engine=='cpu':ref=row
            score=compare(ref,row)
            results.append({**{k:v for k,v in row.items() if k not in ('profile','trace','means','archive')},
                            **row['means'],**score,'parts':'+'.join(row['parts']) or 'stock'})
    return results

def publish(include_long):
    catalog=json.loads((HERE/'work/p4/catalog.json').read_text())
    if not catalog or len({r['run'] for r in catalog})!=len(catalog):raise ValueError('Empty or duplicate runs')
    gpu=hardware()
    hashes=profiles()
    rows=collect(catalog,'matched10',10,ENGINES,hashes)
    if include_long:
        confirmation=[r for r in catalog if not r['parts'] and r['kmh']==90 and not r['yaw']]
        rows+=collect(confirmation,'confirm100',100,('cpu','amgx'),hashes)
        for r in rows:
            if r['steps']==100 and not any(t['steps']==10 and t['run']==r['run'] and t['partition']==r['partition'] for t in rows):
                raise ValueError('Confirmation partition mismatch')
    for series in ('matched10','confirm100'):
        for e in ENGINES:
            group=[r for r in rows if r['backend']==e and r['series']==series]
            if not group:continue
            print(series,e,len(group),'mean_s',round(statistics.mean(r['seconds'] for r in group),4),
                'mean_pass',sum(r['passed'] for r in group),'steps_pass',sum(r['steps_passed'] for r in group),
                'max_N',round(max(r['max_delta_N'] for r in group),5))
    filename=HERE/'docs/v2/p4-amgx.csv'
    with filename.open('w',encoding='utf-8-sig',newline='') as f:
        fields=list(dict.fromkeys(k for r in rows for k in r))
        writer=csv.DictWriter(f,fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    hashes['amgx']['runtime']=sha(old.ROOT/'amgx/lib/libamgxsh.so')
    data=dict(version=1,ranks=RANKS,gpu=gpu,profiles=hashes,catalog={r['run']:r['vehicle'] for r in catalog},results=rows)
    tmp=LAB/'qualified.tmp'
    tmp.write_text(json.dumps(data,allow_nan=False,indent=2))
    tmp.replace(LAB/'qualified.json')

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--confirm',action='store_true')
    publish(p.parse_args().confirm)
