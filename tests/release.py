"""Final acceptance of five solved archives, restored dialogue and local exports."""
from app.matrix import *
from app.store import all_of,END
import httpx
from html.parser import HTMLParser
from urllib.parse import unquote,urlsplit

class Links(HTMLParser):
    def __init__(self,page):
        super().__init__()
        self.page=page
    def handle_starttag(self,tag,attrs):
        for key,value in attrs:
            if key not in ('src','href') or urlsplit(value).scheme:continue
            target=self.page.parent/unquote(urlsplit(value).path)
            assert target.exists(),(self.page,value)

def run():
    assert all(j['stage'] in END for j in all_of('job'))
    archive=RESULTS/'agent-plan'
    export()
    for name in ('summary.html','wing.html','diffuser.html','canard.html','kit.html','kit-vs-wing.html'):
        f=archive/name
        Links(f).feed(f.read_text(encoding='utf8'))
    with open(archive/'summary.csv',encoding='utf-8-sig') as f:table=list(csv.DictReader(f))
    assert len(table)==5 and len({r['run_id'] for r in table})==5
    browser=httpx.Client(base_url=HOST,timeout=70,trust_env=False)
    assert browser.post('/api/tool/project_get',json={}).status_code==401
    assert browser.get('/mcp').status_code==401
    assert browser.get('/',headers={'Origin':'https://untrusted.invalid'}).status_code==403
    browser.get('/').raise_for_status()
    def request(k,**kwargs):
        r=browser.post('/api/tool/'+k,json=kwargs)
        r.raise_for_status()
        return r.json()
    health=browser.get('/health').json()
    assert health['worker'] and health['mcp']==(71 if PG else 49) and health['model'].startswith('Qwen')
    assert len(request('project_get')['tools'])==health['mcp']
    chats=browser.get('/api/chats').json()['items']
    assert any(any('173.51' in m['reply'] for m in request('conversation_get',conversation_id=c['id'])['messages']) for c in chats)
    for row in table:
        tag=row['run_id']
        proof=request('case_verify',run_id=tag)
        assert proof['valid'] and not proof['engineering_release']
        m=summary(tag)
        for col,actual in values(tag).items():
            assert abs(float(row[col])-actual)<1e-7,(tag,col)
            assert abs(float(row['delta_'+col])-(actual-values(BASE)[col]))<1e-7,(tag,'delta_'+col)
        assert math.isclose(float(row['down_N']),-m['stats']['lift_N']['mean'],abs_tol=1e-7)
        assert len(m['underbody']['stations'])==7
        assert len(request('load_series',run_id=tag)['rows'])==100
        if tag!=BASE:
            cmp=request('comparison_create',candidate=tag)
            assert abs(float(row['delta_down_N'])-cmp['delta']['down_N'])<1e-7
            assert abs(float(row['delta_drag_N'])-cmp['delta']['drag_N'])<1e-7
            assert abs(float(row['delta_front_down_N'])+float(row['delta_rear_down_N'])-float(row['delta_down_N']))<1e-7
            for kind in ('html','json','csv'):
                ref=request('report_export',comparison_id=cmp['comparison_id'],format=kind)
                data=browser.get(ref['url']).raise_for_status().content
                assert hashlib.sha256(data).hexdigest()==ref['sha256']
        print(tag,'ok',m['cells'],m['underbody_tracks'],flush=True)
    assert request('job_get',job_id='job-dd677fe32fe94c')['stage']=='mesh_ready'
    print('PASS 5 archived solutions, 8-degree mesh, history, loopback ACL, matrix and exports')
if __name__=='__main__':run()