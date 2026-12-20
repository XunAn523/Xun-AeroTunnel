"""Bounded three-stage replay, without database job rows or VTK sampling."""
import time,json,math
from concurrent.futures import ThreadPoolExecutor
from flow_lab import CAT,ROOT,ref,solve,prepare,write,sha
from report import read,score,export

def pre(src):
    base=prepare(src)
    if sha(ref.HERE/src['archive'])!=src['sha']:raise ValueError('Archive changed')
    if ref.partition_sha(base)!=json.loads((base/'ready.json').read_text())['partition']:
        raise ValueError('Input partition changed')

def replay(series,overlap):
    output=ROOT/series
    if output.exists():raise ValueError('Do not mix replay timing series')
    output.mkdir(parents=True)
    t0=time.perf_counter()
    def stage(i,step):
        src=CAT[i]
        t=time.perf_counter()
        path=output/src['run']/'cpu-12-default/result.json'
        if step==0:pre(src)
        if step==1:solve(src,'cpu',12,3,'default',series)
        if step==2:read(src,path,3)
        return dict(run=src['run'],stage=step,started=t-t0,elapsed=time.perf_counter()-t)
    timeline=[]
    with ThreadPoolExecutor(max_workers=3 if overlap else 1) as jobs:
        for i in range(len(CAT)+(2 if overlap else 0)):
            batch=[jobs.submit(stage,i-k if overlap else i,k) for k in range(3) if not overlap or 0<=i-k<len(CAT)]
            timeline.extend(f.result() for f in batch)
    elapsed=time.perf_counter()-t0
    write(output/'timing.json',dict(wall=elapsed,timeline=timeline))
    print(series,'elapsed',elapsed,flush=True)

def validate(series):
    timing=json.loads((ROOT/series/'timing.json').read_text())
    trace=timing['timeline']
    wall=timing['wall']
    if len(trace)!=3*len(CAT) or not 0<wall<86400:raise ValueError('Invalid batch trace')
    times={}
    for row in trace:
        start,duration=row['started'],row['elapsed']
        if not math.isfinite(duration) or not 0<=start<start+duration<=wall:raise ValueError('Invalid stage clock')
        times[row['run'],row['stage']]=(start,start+duration)
    for i,src in enumerate(CAT):
        checks=[times[src['run'],k] for k in range(3)]
        if any(b[0]<a[1] for a,b in zip(checks,checks[1:])):raise ValueError('Dependency violation')
        if i:
            last=CAT[i-1]['run']
            if any(checks[k][0]<times[last,k][1] for k in range(3)):raise ValueError('Stage collision')
            if series=='sequential' and checks[0][0]<times[last,2][1]:raise ValueError('Baseline overlapped')
    if series=='overlap' and not any(times[curr['run'],0][0]<times[prev['run'],1][1] and
        times[curr['run'],0][1]>times[prev['run'],1][0] for prev,curr in zip(CAT,CAT[1:])):
        raise ValueError('No observed overlap')
    return timing

def compare():
    timings={s:validate(s) for s in ('sequential','overlap')}
    rows=[]
    for src in CAT:
        a,b=[read(src,ROOT/s/src['run']/'cpu-12-default/result.json',3) for s in ['sequential','overlap']]
        if a['series']!='sequential' or b['series']!='overlap':raise ValueError()
        v=score(dict(a,series='batch'),dict(b,series='batch'))
        keys=('run','vehicle','partition','passed','steps_passed','max_delta_N','max_step_N','delta_Cd')
        result={k:v[k] for k in keys}
        for s in ('sequential','overlap'):
            times=timings[s]
            result[s+'_wall_s']=times['wall']
            for p in times['timeline']:
                if p['run']==src['run']:
                    name=['input','solver','verify'][p['stage']]
                    result[s+'_'+name+'_s']=p['elapsed']
                    result[s+'_'+name+'_start_s']=p['started']
        rows.append(result)
    export('p7-batch.csv',rows)
    summary=dict(count=len(rows),passed=sum(r['passed'] and r['steps_passed'] for r in rows),peak=max(r['max_step_N'] for r in rows),
        **{s:t['wall'] for s,t in timings.items()})
    print('paired',summary)
    return summary
if __name__=='__main__':
    replay('sequential',False)
    replay('overlap',True)
    compare()
