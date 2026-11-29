"""Admission for the next CFD job. Running jobs, cached results and solver signatures are immutable."""
import time
from app.store import PG, get, put

RAM_MIN=6      # GiB of available system RAM
CUDA_MIN=6144  # MiB; conservative local guard, not a memory forecast
AI_MIN=5120
BUSY=92
COOLDOWN=45

def free(g):
    if not g or None in (g.get('total'),g.get('used')):return None
    return g['total']-g['used']

def choose(metrics,vehicle):
    gpu=metrics.get('gpu')
    if not gpu or not any(k!='cpu' for k in metrics['options']):
        return 'cpu','没有就绪的 GPU 求解器'
    if (free(gpu) or 0)<CUDA_MIN or (gpu.get('percent') or 0)>=BUSY:
        return 'cpu','为桌面、渲染和已有 GPU 任务保留显存'
    rows={r['backend']:r['seconds'] for r in metrics.get('comparison',[]) if
          r.get('model')==vehicle and r.get('seconds',0)>0 and r['backend'] in metrics['options']}
    if 'cpu' not in rows or len(rows)<2:
        return 'cpu','此车型尚无同机对照，沿用 CPU 基线'
    winner=min(rows,key=rows.get)
    if winner!='cpu' and rows[winner]<=rows['cpu']*.95:
        return winner,'同车型压力求解对照具有至少 5% 的耗时优势'
    return 'cpu','本机同车型对照中 GPU 未节省 5% 以上时间'

def inference(metrics,reserved=False):
    gpu=metrics.get('gpu') or {}
    pressure=reserved or (metrics.get('task') or {}).get('backend','cpu')!='cpu'
    return 'cpu' if pressure or (free(gpu) or 0)<AI_MIN or (gpu.get('percent') or 0)>=BUSY else 'cuda'

def guard(job,metrics,waited):
    ram=free(metrics.get('ram'))
    if ram is not None and ram<RAM_MIN:return '可用内存低于 6 GiB'
    if job.get('backend','cpu')!='cpu':
        gpu=metrics.get('gpu')
        if gpu and free(gpu) is not None and free(gpu)<CUDA_MIN:return '可用显存低于 6 GiB'
        if gpu and (gpu.get('percent') or 0)>=BUSY and waited<COOLDOWN:return 'GPU 正忙，短暂让行'
    if (metrics.get('cpu') or 0)>=96 and waited<COOLDOWN:return 'CPU 正忙，短暂让行'
    return ''

def head(c):
    return c.execute("""select id,payload from job where state='queued' and kind in ('mesh','solve')
       and not coalesce((payload->>'speed_paused')::boolean,false) and not cancel_requested
       order by created_at,id limit 1""").fetchone()

def admit():
    # Take telemetry outside the lease transaction. Never hold a PG write lock over nvidia-smi.
    from app.database import sql
    from app.compute import sample
    with sql() as c:
        entry=head(c)
        if not entry:return None
        before=get('scheduler','wait',c,True) or {}
    jid,job=entry
    start=before.get('since') if before.get('id')==jid else time.time()
    reason=guard(job,sample(),time.time()-start)
    update=dict(id=jid,since=start,reason=reason) if reason else {}
    if before!=update:put('scheduler','wait',update)
    return None if reason else jid

def status(metrics,vehicle=''):
    if not PG:return dict(queued=0,reason='',inference='cpu',auto='cpu',why='离线模式')
    from app.database import sql
    with sql() as c:
        pending=head(c)
        queued=c.execute("select count(*) from job where kind in ('mesh','solve') and state='queued'").fetchone()[0]
        wait=(get('scheduler','wait',c,True) or {}) if pending else {}
        model=c.execute('select name from vehicle where id=%s',(vehicle,)).fetchone() if vehicle else None
    engine,why=choose(metrics,model[0] if model else '')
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
    return {**metrics,'schedule':status(metrics,vehicle)}
