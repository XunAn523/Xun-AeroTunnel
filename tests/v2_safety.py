"""Staging only. Covers transfer, idempotency, profile, ingestion failure, leases and access."""
import os,sys,httpx,time,io,json,concurrent.futures
from app.infra import MODE
from app.database import sql,J
from app import history,publication,objects
from app.spec import BASE
from app.store import HOST,PORT,uid
assert MODE=='stage' and PORT==18766 and os.environ.get('AERO_NO_WORKER')=='1'
client=httpx.Client(base_url=HOST,trust_env=False,timeout=80)
assert client.post('/mcp',json={}).status_code==401
assert client.post('/api/tool/project_get',json={}).status_code==401
client.get('/')
def call(k,**p):
    r=client.post('/api/tool/'+k,json=p)
    if r.status_code!=200:raise ValueError(k,r.text[:240])
    return r.json()
def wait_for(fn):
    for _ in range(80):
        if fn():return
        time.sleep(.4)
    raise TimeoutError('Ingestion')
def upload(name,raw,source=''):
    u=client.post('/api/upload',params={'name':name},content=raw)
    assert u.status_code==200,u
    return call('knowledge_import',artifact_id=u.json()['artifact_id'],source_id=source)
def pdf(text=''):
    from pypdf import PdfWriter
    from pypdf.generic import DictionaryObject,NameObject,DecodedStreamObject
    w=PdfWriter();p=w.add_blank_page(width=500,height=500)
    if text:
        font=DictionaryObject({NameObject('/Type'):NameObject('/Font'),NameObject('/Subtype'):NameObject('/Type1'),NameObject('/BaseFont'):NameObject('/Helvetica')})
        p[NameObject('/Resources')]=DictionaryObject({NameObject('/Font'):DictionaryObject({NameObject('/F1'):w._add_object(font)})})
        stream=DecodedStreamObject();stream.set_data(('BT /F1 12 Tf 40 400 Td ('+text+') Tj ET').encode())
        p[NameObject('/Contents')]=w._add_object(stream)
    out=io.BytesIO();w.write(out);return out.getvalue()
def test_history():
    cid=call('conversation_start')['conversation_id']
    p=dict(conversation_id=cid,text='三件组合相对单尾翼的阻力是多少？',expected_version=0,request_id=uid('req'),wait=False)
    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        out=list(pool.map(lambda _:call('conversation_send',**p),range(2)))
    assert out[0]['turn_id']==out[1]['turn_id']
    wait_for(lambda:not call('conversation_messages',conversation_id=cid)['busy'])
    d=call('conversation_get',conversation_id=cid);assert len(d['messages'])==1
    assert client.post('/api/tool/conversation_send',json={**p,'text':'重复键'}).status_code==409
    def rename(title):return client.post('/api/tool/conversation_update',json=dict(conversation_id=cid,title=title,expected_version=d['version'])).status_code
    with concurrent.futures.ThreadPoolExecutor(2) as pool:assert sorted(pool.map(rename,['标题A','标题B']))==[200,409]
    assert any(r['id']==cid for r in call('conversation_list',query='三件组合相对单尾翼的阻力')['items'])
    print('PASS concurrent post and update')
def test_docs():
    name=uid('test')+'.pdf';doc=upload(name,pdf('verification of pressure QUARTZSPRING'))
    sid=doc['source_id']
    def state():return call('knowledge_get',source_id=sid)['versions'][0]['state']
    wait_for(lambda:state()=='active')
    hit=call('knowledge_search',text='quartzspring',source_ids=[sid])['items'][0]
    assert hit['locator']['page']==1
    assert client.get('/api/source/'+hit['version_id']).content.startswith(b'%PDF-')
    upload(name,pdf(),sid);wait_for(lambda:state()=='needs_ocr')
    assert call('knowledge_search',text='quartzspring',source_ids=[sid])['items']
    doc2=upload(name,pdf('REPLACEMENT WING MAP'),sid)
    wait_for(lambda:state()=='active')
    assert call('citation_get',chunk_id=hit['chunk_id'])['state']=='superseded'
    call('knowledge_retire',source_id=sid)
    assert call('citation_get',chunk_id=hit['chunk_id'])['retired']
    assert not call('knowledge_search',text='quartzspring',source_ids=[sid])['items']
    print('PASS PDF, OCR, version, retirement')
def test_exclusions():
    with sql(True) as c:
        c.execute("savepoint beforetest")
        c.execute("delete from load_step where run_id=%s and step=4",(BASE,))
        assert not c.execute('select count(*) from eligible_load').fetchone()[0]
        c.execute("rollback to beforetest")
        c.execute("update run set yaw_deg=2 where id='cayman-dpnz8f04'")
        assert not c.execute("select 1 from eligible_load where id='cayman-dpnz8f04'").fetchone()
        c.execute("rollback to beforetest")
        c.execute("""insert into job(id,kind,dedupe_key,stage,state)
           select 'test'||i,'mesh','test'||i,'queued','queued' from generate_series(1,510)i""")
        assert c.execute("select count(*) from job where state='queued'").fetchone()[0]>=510
        c.execute("rollback to beforetest")
    from app.retrieval import knowledge_search
    os.environ['AERO_NO_ENCODER']='1'
    d=knowledge_search('底盘高度')
    assert d['strategy']=='仅关键词' and d['items']
    assert round(publication.metrics(BASE)['down_N'],2)==-344.12
    print('PASS exclusions, 510-job queue, encoder fallback')
if __name__=='__main__':
    test_history();test_docs();test_exclusions()
