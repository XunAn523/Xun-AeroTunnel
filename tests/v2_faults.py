"""Exercise service outages only in the isolated rehearsal project."""
from app.infra import *
from app.store import BASE,PORT,HOST,uid
from app.database import sql
import httpx,time
assert MODE=='stage' and PORT==18766 and os.getenv('AERO_NO_WORKER')=='1'
http=httpx.Client(trust_env=False,base_url=HOST,timeout=22)
http.get('/').raise_for_status()
def post(k,**kw):return http.post('/api/tool/'+k,json=kw)
assert not http.get('/health').json()['worker']
def restart():
    compose('up','-d','--wait',stderr=sp.DEVNULL)
    for _ in range(15):
        try:
            if http.get('/health').json().get('storage'):break
        except Exception:pass
        time.sleep(1)
try:
    compose('stop','objects',stderr=sp.DEVNULL)
    r=post('result_get',run_id=BASE)
    assert r.status_code==200 and round(r.json()['values']['down_N'],2)==-344.12
    assert post('case_verify',run_id=BASE).status_code>=400
    print('PASS S3 outage, saved metrics available, no new verification',flush=True)
finally:restart()
try:
    compose('stop','db',stderr=sp.DEVNULL)
    r=post('conversation_start')
    assert not r.is_success
    print('PASS DB unavailable, write refused',r.status_code,flush=True)
finally:restart()
assert post('conversation_list').is_success
from app import objects
objects.probe()
print('PASS services restarted')
