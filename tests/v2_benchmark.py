"""Synthetic performance fixture isolated in a disposable copy of a restored database."""
import os,sys,time,statistics,uuid,psycopg,json,re
from app.infra import MODE,conninfo,ROOT
if MODE!='restore' or not re.fullmatch('verify_[0-9a-f]{13}',sys.argv[1]):raise ValueError('Restored database name required')
target='bench_'+uuid.uuid4().hex[:12]
with psycopg.connect(conninfo('admin'),autocommit=True) as c:c.execute('create database '+target+' template '+sys.argv[1])
os.environ['AERO_RESTORE_DATABASE']=target
from app.database import sql
from app.history import conversation_list
from app.retrieval import knowledge_search
with sql(True) as c:
    c.execute("""insert into conversation(id,title,last_message_at,last_seq) select 'test'||i,'尾翼试验 '||i,now()-i*interval '1 minute',100 from generate_series(1,1000)i;
    insert into turn(id,conversation_id,request_id,request_hash,state)
    select 'test'||i,'test'||i,'test'||i,'test','completed' from generate_series(1,1000)i;
    insert into message select 'test'||i||'-'||n,'test'||i,n,'test'||i,case when n%2>0 then 'user' else 'assistant' end,
    '改装试验下压力与前轴后轴对比分析，案例编号 '||i||' 轮次 '||n,now() from generate_series(1,1000)i cross join generate_series(1,100)n;
    create temp table clone on commit drop as select *,row_number() over(order by id) as rn from searchable_chunk where kind='project_doc';
    create temp table scratch on commit drop as select a.*,i from generate_series(1,10000)i join clone a on a.rn=i%(select count(*) from clone)+1;
    insert into chunk select 'bench'||i,version_id,10000+i,page_from,page_to,heading,locator,body,lexical,content_sha from scratch;
    insert into embedding select profile_id,'bench'||i,value from scratch s join embedding e on e.chunk_id=s.id;
    analyze message;analyze conversation;analyze chunk;analyze embedding;""")
print('fixture',target,flush=True)
out={}
for k,fn in [('history',lambda i:conversation_list(limit=40)),('hybrid',lambda i:knowledge_search(['改装车底流量','尾翼和阻力','改装 Agent','比较车身下压力','安装支架'][i%5]))]:
    times=[]
    for i in range(103):
        start=time.perf_counter()
        result=fn(i)
        assert result['items']
        if i>=3:times.append((time.perf_counter()-start)*1000)
        if i in [3,20,50]:print(k,i,round(times[-1],2),flush=True)
    out[k]={key:round(val,2) for key,val in dict(p95=sorted(times)[94],mean=statistics.mean(times),n=len(times)).items()}
    print(out,flush=True)
(ROOT/'work/v2/benchmark.json').write_text(json.dumps(out))
