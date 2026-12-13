"""Solver queue policy shared by the dashboard, admission check and the transactional claim."""
from collections import Counter,defaultdict
import time,statistics
from app.store import get,put,sql,once,END
from app.progress import labels

def control(job_id,action,key=''):
    def apply(c):
        j=get('job',job_id,c)
        if j['stage']!='queued' or j.get('cancel'):raise ValueError('任务已开始或取消，只能调整等待中的任务')
        if action in ('hold','resume'):j['queue_hold']=action=='hold'
        elif action in ('promote','normal'):j['priority']=int(action=='promote')
        else:raise ValueError('无效队列操作')
        j['updated']=time.time()
        put('job',job_id,j,c)
        return {k:j.get(k) for k in ('job_id','stage','priority','queue_hold','speed_paused')}
    return once(key,['queue',job_id,action],apply)

def blocked(j,c):
    if j.get('cancel'):return '取消中'
    if j.get('speed_paused'):return '批次已暂停'
    if j.get('queue_hold'):return '单项已暂停'
    if not j.get('base_point'):return ''
    study=get('speed_study',j['study_id'],c,True) or {}
    point=next((p for p in study.get('points',[]) if p['index']==0 and p['kmh10']==j['kmh10']),None)
    if not point:return '缺少同速原车记录'
    if not point.get('run_id'):
        base=get('job',point['job_id'],c,True) or {}
        if base.get('stage')!='completed':
            failed=base.get('stage') in END or not base
            return ('请先重试原车 ' if failed else '等待原车 ')+str(point['job_id'])
    return ''

def waiting(c,lock=False):
    return c.execute("""select id,payload from job where state='queued' and kind in ('mesh','solve')
      order by coalesce((payload->>'priority')::int,0) desc,created_at,id"""+
      (' for update skip locked' if lock else '')).fetchall()

def head(c,lock=False):
    return next(((jid,j) for jid,j in waiting(c,lock) if not blocked(j,c)),None)

def snapshot(offset=0,limit=100,detail_id='*'):
    if offset<0 or not 1<=limit<=500:raise ValueError('页范围错误')
    from app.schedule import monitor
    from app.tools import job_list
    jobs=job_list()['items']
    hardware=monitor()
    phases=defaultdict(list)
    with sql() as c:
        names=dict(c.execute('select id,name from vehicle'))
        identity=dict(c.execute('''select j.id,case when j.vehicle_id is not null and r.vehicle_id is not null and j.vehicle_id<>r.vehicle_id then 'conflict' else coalesce(j.vehicle_id,r.vehicle_id) end from job j left join run r on j.run_id=r.id where j.kind in ('mesh','solve')'''))
        reasons={jid:blocked(j,c) for jid,j in waiting(c)}
        order={key:i+1 for i,key in enumerate(k for k,v in reasons.items() if not v)}
        for jid,stage,t in c.execute("""select target_id,payload->>'stage',min(case when payload->>'stage' in ('queued','checking') then extract(epoch from created_at)::float8
          else coalesce((payload->>'updated')::float8,extract(epoch from created_at)::float8) end)
          from event where kind='job' and target_id=any(%s::text[]) and (%s='*' or target_id=%s or payload->>'stage'='checking') group by 1,2 order by 3""",([j['job_id'] for j in jobs],detail_id,detail_id)):
            if stage:phases[jid].append((stage,t))
    history=defaultdict(list)
    rows=[];now=time.time()
    for job in jobs:
        jid=job['job_id'];stage=job['stage'];vid=job.get('vehicle_id') or identity.get(jid) or 'unknown'
        if identity.get(jid) and vid!=identity[jid]:vid='conflict'
        reason=reasons.get(jid,'')
        state=('paused' if '暂停' in reason else 'blocked' if reason else 'queued') if stage=='queued' else (
            'running' if stage not in END else 'done' if stage in ('completed','mesh_ready') else 'cancelled' if stage=='cancelled' else 'failed')
        start=job.get('created') or now
        last=(job.get('updated') or start) if stage in END else now
        times=[(s,t) for s,t in phases[jid] if start-2<=t<=last+2]
        actual=next((t for s,t in times if s not in END and s!='queued'),None)
        duration=max(0,round(last-actual)) if actual else None
        route='cached' if job.get('cached') else 'reuse' if job.get('mesh_source') else 'fresh'
        key=(vid,job.get('mode'),route,job.get('backend','cpu'))
        if state=='done' and duration and route!='cached':history[key].append(duration)
        timeline=[dict(stage=s,label=labels.get(s,s),seconds=max(0,round((times[i+1][1] if i+1<len(times) else last)-t))) for i,(s,t) in enumerate(times) if s not in END]
        rows.append(dict(job_id=jid,vehicle_id=vid,vehicle=names.get(vid,vid),state=state,label=labels.get(stage,stage),
            mesh_route=route,position=order.get(jid),reason=reason,elapsed_s=duration,age_s=max(0,round(last-start)),timeline=timeline if detail_id in ('*',jid) else [],
            key=key,stage=stage,backend=key[-1],name=job.get('name'),run_id=job.get('run_id'),study_id=job.get('study_id'),
            priority=job.get('priority',0),queue_hold=job.get('queue_hold',False),step=job.get('step',0)))
    rows.sort(key=lambda r:(['running','queued','blocked','paused','failed','done','cancelled'].index(r['state']),r['position'] or 0))
    for r in rows:
        past=history[r.pop('key')]
        r['history_count']=len(past)
        r['estimate_range_s']=[min(past),max(past)] if len(past)>=2 else None
        r['estimate_s']=round(statistics.median(past)) if len(past)>=2 and r['state'] in ('queued','running') else None
    # Estimates describe execution time, not a deadline. Do not project past an unknown duration.
    ahead=0
    for r in rows:
        if r['state'] not in ('running','queued'):continue
        r['wait_estimate_s']=ahead
        val=r['estimate_s']
        spent=r['elapsed_s'] or 0
        ahead=ahead+val-spent if ahead is not None and val and val>spent else None
    hardware.pop('comparison',None)
    return dict(items=rows[offset:offset+limit],total=len(rows),offset=offset,counts=dict(Counter(r['state'] for r in rows)),hardware=hardware)
