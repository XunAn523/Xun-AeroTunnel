"""Verify every scene, tool output and download after a restore without new conversations or jobs."""
import httpx,hashlib,json
from app.store import HOST,BASE
from app.infra import MODE
from app.database import sql
assert MODE in ('stage','restore','live')
with httpx.Client(base_url=HOST,timeout=90,trust_env=False) as client:
    client.get('/').raise_for_status()
    def call(k,**data):
        r=client.post('/api/tool/'+k,json=data);r.raise_for_status()
        return r.json()
    runs=call('case_list')['items']
    assert len(runs)>=5
    for item in runs:
        tag=item['run_id'];d=call('result_get',run_id=tag)
        assert 'values' in d
        scene=client.get('/data/'+tag);scene.raise_for_status()
        m=scene.json()
        assert m['low'] and m['wall']['cp'] and m['lines']
        for name in ['case.zip','geometry.zip','iterations.csv','underbody.csv']:
            ref=call('artifact_get',run_id=tag,name=name)
            h=hashlib.sha256()
            with client.stream('GET',ref['url']) as stream:
                stream.raise_for_status()
                for block in stream.iter_bytes():h.update(block)
            assert h.hexdigest()==ref['sha256']
        print('verified',tag,round(d['values']['down_N'],2),len(scene.content),flush=True)
    conv=call('conversation_get',conversation_id='chat-5f03f0d4467144')
    assert conv['messages'] and conv['jobs']
    print('PASS history and',len(runs),'archives')
