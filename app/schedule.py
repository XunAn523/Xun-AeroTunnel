"""Admission for the next CFD job. Running jobs, cached results and solver signatures are immutable."""
import time
from statistics import median
from app.store import PG, get, put

RAM_MIN=6      # GiB of available system RAM
CUDA_MIN=6144  # MiB; conservative local guard, not a memory forecast
AI_MIN=5120
BUSY=92
COOLDOWN=45

def free(g):
    if not g or None in (g.get('total'),g.get('used')):return None
    return g['total']-g['used']

def paired(rows,options):
    # Startup dominates short repeats. Require a per-vehicle long check and
    # no systematic regression across different meshes, speeds and assemblies.
    base={(r['run'],r['steps']):r['seconds'] for r in rows if r['backend']=='cpu'}
    n=sum(steps==10 for _,steps in base)
    if n<3:return 'cpu','同车型配对算例不足 3 组，沿用 CPU 基线'
    warm={r['run']:r['next_exec_s'] for r in rows if r['backend']=='cpu' and r['steps']==10}
    scores={}
    reason='缺少同车型百步复核，沿用 CPU 基线'
    for engine in options:
        if engine=='cpu':continue
        cases=[r for r in rows if r['backend']==engine]
        if not cases:continue
        if not all(r['passed'] and r['steps_passed'] for r in cases):
            reason='有同车型对照超出载荷容差，保留 CPU'
            continue
        ratios={(r['run'],r['steps']):r['seconds']/base[r['run'],r['steps']] for r in cases}
        short=[v for (_,steps),v in ratios.items() if steps==10]
        long=[v for (_,steps),v in ratios.items() if steps>=100]
        if len(short)!=n or not long:continue
        # The first step includes building the GPU hierarchy. Treat OpenFOAM's
        # subsequent CPU timers only as a consistency gate, never as wall time.
        stable=sum(r['next_exec_s']<warm[r['run']] for r in cases if r['steps']==10)
        if max(long)>.95:
            gain=100*(1-max(long))
            reason=f'{engine if engine!="amgx" else "AmgX"} 百步用时'+(f'减少 {gain:.1f}%' if gain>=0 else f'增加 {-gain:.1f}%')+'，未达到节时 5% 的切换条件'
            continue
        if median(short)>1.10 or stable*3<2*n:
            reason='短测启动损耗过大或连续迭代优势不足，保留 CPU'
            continue
        scores[engine]=median(long)
    if scores:
        winner=min(scores,key=scores.get)
        return winner,f'同车型 {n} 组短测稳定，100 步配对耗时降低 {(1-scores[winner])*100:.1f}%'
    return 'cpu',f'同车型 {n} 组对照，{reason}'

def choose(metrics,vehicle,vehicle_id=''):
    gpu=metrics.get('gpu')
    if not gpu or not any(k!='cpu' for k in metrics['options']):
        return 'cpu','没有就绪的 GPU 求解器'
    if (free(gpu) or 0)<CUDA_MIN or (gpu.get('percent') or 0)>=BUSY:
        return 'cpu','为桌面、渲染和已有 GPU 任务保留显存'
    evidence=metrics.get('comparison',[])
    if any('steps' in r for r in evidence):
        matching=[r for r in evidence if (r['vehicle']==vehicle_id if vehicle_id else r['model']==vehicle)]
        return paired(matching,metrics['options'])
    rows={r['backend']:r['seconds'] for r in metrics.get('comparison',[]) if
          r.get('model')==vehicle and r.get('seconds',0)>0 and r['backend'] in metrics['options']}
    if 'cpu' not in rows or len(rows)<2:
        return 'cpu','此车型尚无同机对照，沿用 CPU 基线'
    winner=min(rows,key=rows.get)
    if winner!='cpu' and rows[winner]<=rows['cpu']*.95:
        return winner,'同车型压力求解对照具有至少 5% 的耗时优势'
    return 'cpu','本机同车型对照中 GPU 未节省 5% 以上时间'

def recommend(metrics,vehicle,vehicle_id=''):
    selected,reason=choose(metrics,vehicle,vehicle_id)
    if not PG or not vehicle_id or selected not in ('cpu','amgx'):return selected,reason
    from app.accel import public
    return refine(selected,reason,public(vehicle_id))

def refine(selected,reason,profile):
    row=profile['measurements']
    if not row or not row['cpu_auto'] or profile['settings']['mpi'] not in ('tuned','auto'):
        return selected,reason
    ranks=profile['cpu']['ranks']
    if ranks!=row['ranks']:return selected,reason
    checks=row.get('confirm',{})
    if selected=='cpu':
        if reason.startswith('同车型') and checks.get('tuned') and checks.get('baseline'):
            base=checks['baseline']['seconds']
            candidate=checks['tuned']['seconds']
            return selected,f'百步复核 · CPU 12 进程 {base:.1f} s，{ranks} 进程 {candidate:.1f} s，节时 {(1-candidate/base)*100:.1f}%'
        return selected,reason+f'，使用已复核的 {ranks} 进程'
    gpu=checks.get('pipeline' if profile['amgx']['async'] else 'amgx')
    cpu=checks.get('tuned')
    if not cpu or not gpu or not cpu['passed']:return selected,reason
    if not gpu['passed']:return 'cpu','百步对照超出载荷容差，保留调优 CPU'
    why=f"百步复核 · CPU {ranks} 进程 {cpu['seconds']:.1f} s，AmgX {gpu['seconds']:.1f} s"
    if gpu['seconds']>.95*cpu['seconds']:return 'cpu',why+'，GPU 未再节时 5%'
    return selected,why

def inference(metrics,reserved=False):
    gpu=metrics.get('gpu') or {}
    pressure=reserved or (metrics.get('task') or {}).get('backend','cpu')!='cpu'
    pressure=pressure or any(t.get('backend','cpu')!='cpu' and t.get('lane')!='report' for t in metrics.get('tasks',[]))
    return 'cpu' if pressure or (free(gpu) or 0)<AI_MIN or (gpu.get('percent') or 0)>=BUSY else 'cuda'

def guard(job,metrics,waited):
    guest=free(metrics.get('wsl'))
    if guest is not None and guest<RAM_MIN:return 'WSL 可用内存低于 6 GiB'
    ram=free(metrics.get('ram'))
    if ram is not None and ram<RAM_MIN:return '可用内存低于 6 GiB'
    if job.get('backend','cpu')!='cpu':
        gpu=metrics.get('gpu')
        if gpu and free(gpu) is not None and free(gpu)<CUDA_MIN:return '可用显存低于 6 GiB'
        if gpu and (gpu.get('percent') or 0)>=BUSY and waited<COOLDOWN:return 'GPU 正忙，短暂让行'
    if (metrics.get('cpu') or 0)>=96 and waited<COOLDOWN:return 'CPU 正忙，短暂让行'
    return ''

from app.center import head

def admit():
    # Take telemetry outside the lease transaction. Never hold a PG write lock over nvidia-smi.
    from app.database import sql
    from app.compute import sample
    with sql() as c:
        from app.pipeline import candidate,resources,live
        from app.accel import settings
        running=live(c)
        entry,lane_reason=candidate(c,running,settings(c)['overlap'])
        if not entry:return None
        before=get('scheduler','wait',c,True) or {}
    jid,job=entry
    start=before.get('since') if before.get('id')==jid else time.time()
    metrics=sample()
    reason=lane_reason or resources(job,running,metrics) or guard(job,metrics,time.time()-start)
    update=dict(id=jid,since=start,reason=reason) if reason else {}
    if before!=update:put('scheduler','wait',update)
    return None if reason else jid

def status(metrics,vehicle=''):
    if not PG:return dict(queued=0,reason='',inference='cpu',auto='cpu',why='离线模式')
    from app.database import sql
    with sql() as c:
        from app.accel import settings
        from app.pipeline import candidate,live
        pending,_=candidate(c,live(c),settings(c)['overlap'])
        queued=c.execute("select count(*) from job where kind in ('mesh','solve') and state='queued'").fetchone()[0]
        wait=(get('scheduler','wait',c,True) or {}) if pending else {}
        model=c.execute('select name from vehicle where id=%s',(vehicle,)).fetchone() if vehicle else None
    engine,why=recommend(metrics,model[0] if model else '',vehicle)
    return dict(queued=queued,reason=wait.get('reason','') if pending and pending[0]==wait.get('id') else '',
        next=(pending[1].get('backend','cpu') if pending else None),auto=engine,why=why,
        inference=inference(metrics,pending and pending[1].get('backend','cpu')!='cpu'),
        render_fps=30 if (metrics['task'] or {}).get('backend','cpu')!='cpu' or
            ((metrics.get('gpu') or {}).get('percent') or 0)>=BUSY else 60)

def monitor(vehicle=''):
    from app.compute import sample
    metrics=sample()
    if PG and not metrics['task']:
        from app.campaign import monitor as training_monitor
        metrics={**metrics,'task':training_monitor()}
    from app.accel import public
    return {**metrics,'schedule':status(metrics,vehicle),'execution':public(vehicle)}
