"""Integration test. Uses a new dev job and terminates only the WSL process group created for it."""
from app.tools import *
from app.worker import run_job
from concurrent.futures import ThreadPoolExecutor
import urllib.request
assert PORT==18764 and os.getenv('AERO_NO_WORKER')=='1'
d=design_create(name='取消建网流程测试')
d=part_add(d['design_id'],d['revision'],'rear_wing')
a=assembly_check(d['revision_id'])
j=run_submit(a['assembly_id'],d['revision_id'],mode='mesh',force_recompute=True)
assert j['stage']=='queued' and not j.get('deduplicated')
key=j['job_id']
with ThreadPoolExecutor(1) as pool:
    fut=pool.submit(run_job,j)
    try:
        for i in range(150):
            job=job_get(key)
            if job.get('run_id') and job['stage']=='meshing':break
            if fut.done():raise RuntimeError(job)
            time.sleep(.5)
        assert job.get('run_id')
        print('live',key,job['run_id'],flush=True)
        req=urllib.request.Request(HOST+'/api/tool/job_get',data=pack({'job_id':key}).encode(),headers={
            'Authorization':'Bearer '+(DATA/'mcp.token').read_text().strip(),'Content-Type':'application/json'})
        client=urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with client.open(req,timeout=10) as r:assert json.load(r)['run_id']==job['run_id']
    finally:job_cancel(key)
    fut.result(timeout=60)
assert job_get(key)['stage']=='cancelled'
retry=job_retry(key)
assert retry['job_id']!=key
assert job_cancel(retry['job_id'])['stage']=='cancelled'
print('PASS cancel running, retry and queue cancellation')
