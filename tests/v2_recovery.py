"""Stage only. No real solver jobs are launched."""
from app.infra import MODE
from app import pgstore,history,agent,retrieval,objects,publication
from app.store import *
from unittest.mock import patch
import asyncio
assert MODE=='stage' and PORT==18766 and os.getenv('AERO_NO_WORKER')=='1'
def run():
    c=agent.conversation_start()
    cid=c['conversation_id'];rid=uid('turn');m=dict(id=rid,text='原车阻力',time=now())
    with sql(True) as db:
        assert not history.begin(db,cid,m,0)
        assert history.detail(db,cid)['busy']
    history.recover()
    d=asyncio.run(agent.conversation_send(cid,m['text'],request_id=rid))
    assert d['state']=='interrupted' and len(d['conversation']['messages'])==1
    assert not d['conversation']['jobs']
    wing=get('import','cayman-dpnz8f04')['revision_id']
    a=get('revision',wing)['assembly_id']
    j=queue(a,wing,'mesh',BASE,uid('lease'))
    from app import worker
    try:
        owner=uid('test')
        q=pgstore.claim(owner)
        assert q['job_id']==j['job_id'] and not pgstore.claim(uid('another'))
        with sql(True) as db:
            pgstore.renew(db,q['job_id'])
            db.execute('savepoint stale_lease')
            db.execute('update job set lease_epoch=lease_epoch+1 where id=%s',(q['job_id'],))
            try:pgstore.renew(db,q['job_id'])
            except RuntimeError as e:assert 'LEASE_LOST' in str(e)
            else:raise AssertionError('stale lease')
            db.execute('rollback to stale_lease')
        with patch('app.worker.subprocess.run',side_effect=OSError('WSL fault injection')):
            worker.run_job(q)
        assert get('job',q['job_id'])['stage']=='failed'
    finally:
        if get('job',j['job_id'])['stage'] not in END:job_update(j['job_id'],stage='cancelled')
    print('PASS interrupted message, replay, lease fencing and simulated WSL outage')
    with patch.dict(os.environ,{'AERO_LLM_URL':'https://invalid.example/models','AERO_MODEL_NAME':'mock','AERO_MODEL':'off'}):
        text='车底测站的局部流量如何计算？'
        with patch('app.retrieval.httpx.Client.post',side_effect=TimeoutError('simulated')) as post:
            outbound=retrieval.external_preview(cid,text)
            assert not post.called and outbound['enabled']
            arg={'text':text};retrieval.answer(c,arg)
            assert not post.called
            arg={'text':text};retrieval.answer(c,arg,outbound['external_token'])
            assert post.call_count==1 and '本机摘录' in arg['engine'] and arg['citations']
    print('PASS preview, default no egress, simulated API failure and citation fallback')
if __name__=='__main__':run()