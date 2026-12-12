"""Window diagnostics, never modify solver state, publication or training eligibility."""
from math import isfinite,sqrt
from statistics import fmean
WINDOWS=(50,100,200)
FIELDS=('front_down_N','rear_down_N','down_N','drag_N','pitch_Nm')
NAMES=('前轴','后轴','整车','风阻','俯仰力矩')
RULE='loads-windows-v1'

def describe(values,floor):
    n=len(values);m=fmean(values);x0=(n-1)*.5
    slope=sum((i-x0)*(v-m) for i,v in enumerate(values))/(n*(n*n-1)/12)
    sd=sqrt(fmean((v-m)**2 for v in values))
    move=fmean(values[n//2:])-fmean(values[:n//2])
    drift=slope*(n-1);ref=max(abs(m),floor)
    return dict(mean=m,sd=sd,half_shift=move,slope=slope,drift=drift,drift_ratio=abs(drift)/ref,
        flags=[msg for flag,msg in ((abs(m)<floor,'接近零'),(abs(drift)>max(.02*ref,floor),'持续漂移'),
              (sd>max(.03*ref,floor),'波动大'),(abs(move)>max(.02*ref,floor),'分段偏移')) if flag])

def evaluate(rows,wb,end=1000):
    result=dict(rule=RULE,window_sizes=list(WINDOWS),end=end,complete=False,metrics={},issues=[],
        engineering_release=False,mode='仅提示 · 不早停',thresholds='漂移或分段偏移 2%，波动 3%，绝对下限 1 N 或 1 N·m，试验阈值')
    issues=result['issues']
    if not wb or not isfinite(wb) or wb<=0:issues.append('无效轴距')
    if len(rows)<200 or [r[0] for r in rows[-200:]]!=list(range(end-199,end+1)):
        issues.append('末 200 步不完整或重复')
    if not issues:
        for _,f,r,d,x,m in rows[-200:]:
            if any(a is None or not isfinite(a) for a in (f,r,d,x,m)):issues.append('非有限载荷');break
            if abs(f+r-d)>1e-5 or abs(f-d/2+m/wb)>1e-5:issues.append('轴载或力矩不闭合');break
    if issues:return result
    result['complete']=True
    for i,key in enumerate(FIELDS):
        vals=[r[i+1] for r in rows[-200:]]
        states=[describe(vals[-n:],1.) for n in WINDOWS]
        flags=sorted({f for w in states for f in w['flags']})
        if min(w['mean'] for w in states)<0<max(w['mean'] for w in states):flags.append('窗口变号')
        result['metrics'][key]=dict(label=NAMES[i],unit='N·m' if i==4 else 'N',windows=states,flags=flags)
        if flags:issues.append(NAMES[i]+' '+'、'.join(flags))
    return result

def series(c,ids,first=801):
    from collections import defaultdict
    out=defaultdict(list)
    for tag,*v in c.execute("""select run_id,step,front_n,rear_n,-lift_n,drag_n,pitch_nm from load_step
            where run_id=any(%s::text[]) and step between %s and 1000 order by run_id,step""",(list(ids),first)):
        out[tag].append(v)
    return out

def replay(run_id):
    from app.fleet import directory
    from app.store import sql
    matches=directory(run_ids=[run_id])
    if not matches:raise ValueError('请指定已发布算例')
    record=matches[0]
    with sql() as c: rows=series(c,[run_id],1)[run_id]
    chart=[]
    for step in range(200,1001,25):
        stats=evaluate(rows[step-200:step],record['wheelbase_m'],step)
        if stats['complete']:
            chart.append([step]+[m['windows'][1]['mean'] for m in stats['metrics'].values()])
    return dict(run_id=run_id,vehicle_id=record['vehicle_id'],name=record['name'],speed_kmh=record['speed_kmh'],
        checks=record['checks'],quality=record['quality'],warning=record['warning'],manifest=record['manifest'],
        chart=chart,fields=list(FIELDS),**record['stability'])

def compare(a,b,key):
    try:
        A,B=[r['stability']['metrics'][key] for r in (a,b)]
    except KeyError:return {'deltas':[],'verdict':'缺完整窗口'}
    ds=[v['mean']-u['mean'] for u,v in zip(A['windows'],B['windows'])]
    flags=A['flags']+B['flags']
    if min(ds)<0<max(ds):msg='方向不稳定'
    elif min(ds)<=0<=max(ds):msg='未分出方向'
    elif max(ds)-min(ds)>max(1.,.25*abs(ds[1])):msg='幅度依赖窗口'
    elif flags:msg='载荷有波动或近零'
    else:msg='窗口同向'
    return dict(deltas=ds,verdict=msg)

def live(job,files):
    """Only complete common force/moment records; skip a partially written last step."""
    from app.store import WSROOT,decode
    import re
    if job['stage']!='solving':return
    try:
        reaction=torque=0.
        if job.get('device_key'):
            if not re.fullmatch(r'fan-[a-f0-9]{14}',job['job_id']):return
            folder=WSROOT/job['job_id']
            if job.get('ride_pass'):folder=folder/('pass-'+str(int(job['ride_pass'])))
            g=decode(folder/'device.json')
            from app.ride import loads
            for force,moment,*_ in loads(g['metadata']['fans'],g['metadata'].get('pose')):
                reaction+=force;torque+=moment
        else:
            src=files.get('log.simpleFoam')
            if not src or isinstance(src,tuple):return
            folder=src.parent
            g=decode(folder/'geometry.json')
        L=g['wheelbase_m']
        def read(name):
            data={}
            with (folder/'postProcessing'/'loads'/'0'/name).open() as f:
                for line in f:
                    if not line.endswith(chr(10)) or line.startswith('#'):continue
                    v=line.split()
                    if len(v)>=10:data[int(v[0])]=list(map(float,v[1:4]))
            return data
        F=read('force.dat');M=read('moment.dat')
        ts=sorted(F.keys()&M.keys())[-200:]
        if len(ts)<200:return dict(complete=False,issues=['窗口积累 '+str(len(ts))+'/200'])
        rows=[]
        for i in ts:
            d=reaction-F[i][2];m=torque+M[i][1]
            rows.append((i,d/2-m/L,d/2+m/L,d,F[i][0],m))
        result=evaluate(rows,L,ts[-1])
        result['chart']=rows
        return result
    except (OSError,ValueError,KeyError,TypeError,ZeroDivisionError):
        return dict(complete=False,issues=['等待载荷记录'])
