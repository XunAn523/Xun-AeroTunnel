"""Local ingestion, retrieval and grounded answers. Documents have no tool access."""
from app.tools import op,uid,BASE,DATA,ROOT,sha,now,digest,pack,get
from app import objects,publication
from app.database import sql,J,event
from app.fetch_encoder import rev
import concurrent.futures,threading,os,re,io,logging,time,hashlib,json,functools
from pathlib import Path
import httpx
PROFILE_ID='bge-m3-onnx-q8-'+rev[:12]
PARSER='md-pdf-v1-'+PROFILE_ID
KINDS=['user_pdf','user_md','project_doc','verified_run','comparison']
executor=concurrent.futures.ThreadPoolExecutor(1,thread_name_prefix='encoder')
mutex=threading.RLock()
def terms(text):
    import jieba
    jieba.setLogLevel(logging.ERROR)
    return list(dict.fromkeys(w.lower() for w in jieba.cut_for_search(text) if re.fullmatch(r'[\w.]+',w) and w not in ('的','了','和','哪','请','有','怎么','如何','什么','吗','是','在','与','为什么','多少','查询','介绍','中','我','.','_')))
@functools.lru_cache(1)
def tokenizer():
    from tokenizers import Tokenizer
    t=Tokenizer.from_file(str(DATA/'v2/encoder/tokenizer.json'))
    t.no_truncation();t.no_padding()
    return t
@functools.lru_cache(1)
def encoder():
    import onnxruntime as ort
    opts=ort.SessionOptions();opts.intra_op_num_threads=4;opts.inter_op_num_threads=1
    return ort.InferenceSession(str(DATA/'v2/encoder/model_quantized.onnx'),opts,providers=['CPUExecutionProvider'])
def dense(texts):
    if os.getenv('AERO_NO_ENCODER')=='1':raise RuntimeError('offline')
    import numpy as np
    with mutex:
        batch=[tokenizer().encode(x).ids[:512] for x in texts];n=max(map(len,batch))
        X=np.ones((len(batch),n),dtype=np.int64);M=np.zeros_like(X)
        for i,ids in enumerate(batch):X[i,:len(ids)]=ids;M[i,:len(ids)]=1
        v=encoder().run(None,{'input_ids':X,'attention_mask':M})[0][:,0,:]
        v=v/np.maximum(1e-9,np.linalg.norm(v,axis=1,keepdims=True))
        if not np.isfinite(v).all():raise ValueError('INVALID_VECTOR')
        return [json.dumps(z.tolist()) for z in v]
def sections(raw,pdf):
    if pdf:
        from pypdf import PdfReader
        f=PdfReader(io.BytesIO(raw),strict=False)
        if f.is_encrypted or len(f.pages)>500:raise ValueError('PDF 加密或超出 500 页')
        for i,page in enumerate(f.pages,1):
            text=page.extract_text(extraction_mode='layout') or ''
            if text.strip():yield (f'第 {i} 页',text,i,1)
    else:
        text=raw.decode('utf-8-sig')
        pos=1;group=[];heading='正文'
        for n,line in enumerate(text.splitlines(),1):
            if re.match(r'^#{1,6}\s+',line):
                if group:yield (heading,'\n'.join(group),None,pos)
                group=[];heading=line.lstrip('# ').strip()[:110];pos=n
            group.append(line)
        if group:yield (heading,'\n'.join(group),None,pos)
def chunks(raw,pdf):
    total=0
    for h,text,page,line in sections(raw,pdf):
        text=text.replace('\x00','')
        total+=len(text)
        if total>3000000:raise ValueError('文档超过 300 万字符')
        for base in range(0,len(text),80000):
            section=text[base:base+80000];offsets=tokenizer().encode(section,add_special_tokens=False).offsets
            for i in range(0,len(offsets),380):
                start=offsets[i][0];end=offsets[min(len(offsets),i+450)-1][1]
                body=section[start:end].strip()
                if body:
                    locator={'heading':h,'page':page,'line':line+text.count('\n',0,base+start),'end_line':line+text.count('\n',0,base+end)}
                    yield (h,body,page,locator)
                if i+450>=len(offsets):break
def ingest(vid,jid):
    try:
        with sql(True) as c:
            aid,sid,kind,title=c.execute("""select raw_artifact,s.id,s.kind,s.title from document_version v join source s on s.id=v.source_id where v.id=%s""",(vid,)).fetchone()
            c.execute("update document_version set state=case when state='active' then state else 'indexing' end,error=null where id=%s",(vid,))
            c.execute("update job set state='running',stage='indexing' where id=%s",(jid,))
        raw=objects.read(aid);parts=list(chunks(raw,kind=='user_pdf'))
        if not parts:raise ValueError('needs_ocr' if kind=='user_pdf' else '资料没有可检索的内容')
        if len(parts)>5000:raise ValueError('资料分段超过上限')
        vecs=[]
        for i in range(0,len(parts),4):vecs.extend(dense([title+' '+h+'\n'+body for h,body,_,_ in parts[i:i+4]]))
        with sql(True) as c:
            c.execute("""insert into embedding_profile values(%s,'Xenova/bge-m3',%s,1024,%s,true) on conflict do nothing""",
                (PROFILE_ID,rev,J({'pool':'cls','normalize':True,'quantization':'int8','tokens':512})))
            if not c.execute('select 1 from source where id=%s and retired_at is null',(sid,)).fetchone():raise ValueError('资料已经撤下')
            for n,((h,body,page,loc),vec) in enumerate(zip(parts,vecs,strict=True)):
                cid=vid+'.'+str(n)
                c.execute("""insert into chunk values(%s,%s,%s,%s,%s,%s,%s,%s,to_tsvector('simple',%s),%s) on conflict do nothing""",
                    (cid,vid,n,page,page,h,J(loc),body,' '.join(terms(title+' '+h+' '+body)),digest(body)))
                c.execute("insert into embedding values(%s,%s,%s::vector) on conflict(profile_id,chunk_id) do update set value=excluded.value",(PROFILE_ID,cid,vec))
            c.execute("update document_version set state='superseded' where source_id=%s and state='active' and id<>%s",(sid,vid))
            c.execute("update document_version set state='active' where id=%s",(vid,))
            c.execute("update job set stage='indexed',state='completed',updated_at=now() where id=%s",(jid,))
            event('source.ready',sid,{'id':sid,'version_id':vid},c)
        print(title,len(parts),flush=True)
    except Exception as exc:
        state='needs_ocr' if str(exc)=='needs_ocr' else 'failed'
        with sql(True) as c:
            c.execute("update document_version set state=case when state='active' then state else %s end,error=%s where id=%s",(state,(str(exc) or type(exc).__name__)[:180],vid))
            c.execute("update job set stage=%s,state='failed',updated_at=now() where id=%s",(state,jid))
            event('source.failed',vid,{'id':vid,'state':state},c)
        if __name__=='__main__':raise
def schedule(aid,title,kind,sid='',run=None,cmp=None,force=False,sync=False):
    h=objects.info(aid)[0]
    with sql(True) as c:
        if not sid:sid='src-'+digest([kind,title])[:24]
        c.execute("insert into source(id,kind,title,run_id,comparison_id) values(%s,%s,%s,%s,%s) on conflict do nothing",(sid,kind,title,run,cmp))
        if not c.execute('select 1 from source where id=%s and kind=%s',(sid,kind)).fetchone():raise ValueError('来源类型不匹配')
        if not kind.startswith('user_') and c.execute('select retired_at from source where id=%s',(sid,)).fetchone()[0]:
            return dict(source_id=sid,state='retired')
        if not force and kind.startswith('user_'):c.execute('update source set retired_at=null where id=%s',(sid,))
        vid='doc-'+digest([sid,h,PARSER])[:28]
        c.execute("insert into document_version(id,source_id,raw_artifact,content_sha,parser_version,state) values(%s,%s,%s,%s,%s,'pending') on conflict do nothing",(vid,sid,aid,h,PARSER))
        state=c.execute('select state from document_version where id=%s',(vid,)).fetchone()[0]
        old=c.execute("select id,state from job where kind='ingest' and dedupe_key=%s order by created_at desc limit 1",(vid,)).fetchone()
        result=dict(source_id=sid,document_version_id=vid)
        if old and ((state=='active' and not force) or old[1] in ('queued','running')):return dict(result,job_id=old[0],state=state)
        jid=uid('ingest')
        c.execute("insert into job(id,kind,dedupe_key,stage,state,payload) values(%s,'ingest',%s,'pending','queued',%s)",(jid,vid,J(result)))
    if sync:ingest(vid,jid)
    else:executor.submit(ingest,vid,jid)
    return dict(result,job_id=jid,state='active' if sync else 'pending')
def resume():
    with sql() as c:jobs=c.execute("select dedupe_key,id from job where kind='ingest' and state in ('queued','running') order by created_at").fetchall()
    for row in jobs:executor.submit(ingest,*row)
@op('导入本机已上传的 PDF 或 Markdown，指定来源可添加版本')
def knowledge_import(artifact_id:str,source_id:str='')->dict:
    h,name,kind,size=objects.info(artifact_id)
    if kind!='upload':raise ValueError('仅接受上传区文件')
    return schedule(artifact_id,name,'user_pdf' if name.lower().endswith('.pdf') else 'user_md',source_id)
@op('列出知识库来源和当前版本')
def knowledge_list(include_retired:bool=False)->dict:
    with sql() as c:
        rows=c.execute("""select s.id,s.title,s.kind,s.retired_at is not null,v.id,v.state,v.error,
        (select count(*) from chunk where version_id=v.id),(select id from document_version where source_id=s.id and state='active')
        from source s join lateral (select * from document_version where source_id=s.id order by created_at desc limit 1) v on true
        where %s or s.retired_at is null order by v.created_at desc""",(include_retired,)).fetchall()
        return {'items':[dict(zip('source_id title kind retired document_version_id state error chunks active_id'.split(),r)) for r in rows]}
@op('查看文档版本、处理状态和内容摘要')
def knowledge_get(source_id:str)->dict:
    with sql() as c:
        rows=c.execute("select id,state,content_sha,parser_version,error,created_at::text from document_version where source_id=%s order by created_at desc",(source_id,))
        return dict(versions=[dict(zip('id state sha parser error created_at'.split(),r)) for r in rows])
@op('重新索引指定资料版本')
def knowledge_reindex(document_version_id:str)->dict:
    with sql() as c:
        row=c.execute("""select raw_artifact,title,kind,s.id,run_id,comparison_id from document_version v join source s on s.id=v.source_id where v.id=%s and retired_at is null""",(document_version_id,)).fetchone()
    if not row:raise ValueError('资料不存在或已撤下')
    return schedule(*row,force=True)
@op('撤下资料，保留既有引用')
def knowledge_retire(source_id:str)->dict:
    with sql(True) as c:
        if not c.execute("update source set retired_at=now() where id=%s returning id",(source_id,)).fetchone():raise ValueError('来源不存在')
        c.execute("update document_version set state='retired' where source_id=%s and state='active'",(source_id,))
        event('source.retired',source_id,{'id':source_id},c)
    return {'retired':True}
@op('查看引用原文、页码、行号与版本状态')
def citation_get(chunk_id:str)->dict:
    with sql() as c:
        r=c.execute("""select c.body,c.locator,s.title,v.id,v.state,s.retired_at is not null,v.content_sha,s.id,c.content_sha
          from chunk c join document_version v on v.id=c.version_id join source s on s.id=v.source_id where c.id=%s""",(chunk_id,)).fetchone()
    if not r:raise ValueError('引用不存在')
    return dict(zip('body locator title version_id state retired sha source_id chunk_sha'.split(),r),url='/api/source/'+r[3])
def seed():
    for f in ['README.md','STOCK.md','UNDERBODY.md','docs/workbench-guide.md','docs/workbench-results.md','docs/agent-workbench.md','docs/v2/README.md','docs/v2/rollout.md','docs/v2/operations.md']:
        p=ROOT/f
        if p.is_file():schedule(objects.register(p,'project_doc'),f,'project_doc',sync=True)
    seed_results(True)
def seed_results(sync=False,missing_only=False):
    with sql() as c:
        rows=c.execute("select id,diagnostics from run where id in (select id from case_catalog)" + (" and not exists (select 1 from source s where s.run_id=run.id and s.kind='verified_run')" if missing_only else '')).fetchall()
        comps=[] if missing_only else c.execute("select id,values_json from comparison").fetchall()
    for tag,d in rows:
        title=(d.get('vehicle_name') or publication.res.label(d))+' · '+tag
        text=title+f' {d["speed_mps"]*3.6:g} km/h 901–1000 步。仅供趋势筛选。\n'+pack(d.get('condition',{}).get('parts',d.get('variant',{}).get('parameters',{})))+'\n'+pack(publication.metrics(tag))
        schedule(objects.register(text.encode(),'verified_run',tag+'.md'),title,'verified_run',run=tag,sync=sync)
    for cid,d in comps:
        title=d['candidate_name']+' 相对 '+d['reference_name']+' · '+cid
        text=title+'\n'+d['explanation']+'\n'+pack(d['delta'])
        schedule(objects.register(text.encode(),'comparison',cid+'.md'),title,'comparison',cmp=cid,sync=sync)
if __name__=='__main__':seed()
