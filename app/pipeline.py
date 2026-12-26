"""Stages of the local single-node CFD worker. Leases and transitions use one PG write lock."""
import time
from app.store import END,get,put,sql

PREP={'checking','assembling','meshing','clone_mesh','mesh_check'}
REPORT={'postprocessing','verifying'}

def lane(job):
    if 'speed_key' in job:
        if job['stage'] in PREP:return 'prep'
        if job['stage'] in REPORT:return 'report'
    return 'solver'

def live(c):
    return [r[0] for r in c.execute("""select payload from job where kind in ('mesh','solve')
        and state in ('leased','running') order by created_at,id""")]

def available(job,running,enabled):
    if not running:return ''
    if not enabled or not job.get('speed_key') or any(not x.get('speed_key') for x in running):
        return '等待独占任务结束'
    if any(lane(x)=='prep' for x in running):return '网格准备通道占用中'
    key=job.get('mesh_key') or (job.get('setup') or {}).get('key')
    if not key:return '缺少网格身份，等待独占执行'
    uses_original=(job.get('setup') or {}).get('legacy_run') and key==job['setup']['key']
    for x in running:
        other=x.get('mesh_key') or (x.get('setup') or {}).get('key')
        if key==other and not x.get('mesh_source') and not uses_original:
            return '等待同一装配的首份网格发布'
    return ''

def candidate(c,running,enabled,lock=False):
    # A mesh that is still being generated must not stall unrelated assemblies.
    from app.center import waiting,blocked
    first=None
    for entry in waiting(c,lock):
        job=entry[1]
        if blocked(job,c):continue
        reason=available(job,running,enabled)
        if not reason:return entry,''
        if not first:first=entry,reason
        if reason!='等待同一装配的首份网格发布':break
    return first or (None,'')

def resources(job,running,m):
    if not running:return ''
    from app.schedule import free
    if 'wsl' in m and (free(m['wsl']) or 0)<12:return '等待 WSL 至少 12 GiB 可用内存'
    if (free(m.get('ram')) or 0)<12:return '并行准备至少需要 12 GiB 可用内存'
    if m.get('cpu') is None:return '等待 CPU 负载信息'
    if m['cpu']>=82:return 'CPU 繁忙，暂缓并行准备'
    if any(lane(x)=='solver' for x in running):
        slots=max(x.get('mpi_ranks',12) for x in running if lane(x)=='solver')
        mesh=(job.get('perf') or {}).get('mesh',1)
        if (job.get('setup') or {}).get('legacy_run') and job.get('mesh_key')==job['setup']['key']:mesh=1
        import os
        budget=os.cpu_count() or 1
        if m.get('wsl'):budget=min(budget,m['wsl']['threads'])
        if slots+mesh+2>budget:return 'CPU 进程预算不足'
    return ''

def enter(jid,stage,**extra):
    # The worker keeps its current lane and lease until the next lane is available.
    # There is no PG lock during telemetry, waiting or launching an external process.
    from app.pgstore import renew
    from app.compute import sample
    from app.schedule import guard
    start=time.monotonic()
    while True:
        metrics=sample() if stage=='solving' else None
        with sql(True) as c:
            job=get('job',jid,c)
            if job.get('cancel') or job['stage'] in END:raise InterruptedError()
            renew(c,jid)
            target=lane(dict(job,stage=stage))
            busy=any(j.get('job_id')!=jid and lane(j)==target for j in live(c))
            why=('等待求解通道' if target=='solver' else '等待报告通道') if busy else ''
            if not why and metrics is not None:why=guard(job,metrics,time.monotonic()-start)
            if not why:
                job.pop('lane_wait',None)
                job.update(stage=stage,updated=time.time(),**extra)
                put('job',jid,job,c)
                return
            if job.get('lane_wait')!=why:
                job.update(lane_wait=why,updated=time.time())
                put('job',jid,job,c)
        time.sleep(1)
