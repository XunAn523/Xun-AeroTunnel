"""Conversation state, append-only turns and folder organization."""
from app.tools import op,uid,now,digest,once,get,re
from app.database import sql,J,event
import base64,json
FIELDS='id,title,folder_id,pinned_at is not null,archived_at is not null,lock_version,extract(epoch from last_message_at)::float8,last_seq'
KEYS='conversation_id title folder_id pinned archived version updated last_seq'.split()
def meta(d):
    return {k:v for k,v in d.items() if k not in KEYS+['messages','job_states','has_more','before_seq','busy','title','next_cursor','reference_id']}
def detail(c,key,limit=None,before=0):
    r=c.execute("select "+FIELDS+",meta from conversation where id=%s",(key,)).fetchone()
    if not r:raise ValueError('NOT_FOUND conversation')
    d={**r[-1],**dict(zip(KEYS,r))}
    if d.get('vehicle_id') and not d.get('run_id'):
        run=c.execute("""select r.id from run r join vehicle_load l on r.id=l.id
                        where r.vehicle_id=%s and r.assembly_id is null order by r.verified_at desc limit 1""",(d['vehicle_id'],)).fetchone()
        if run:d['run_id']=d['baseline']=run[0]
    rows=c.execute("""select u.seq,t.detail,u.content,a.content,t.state,t.request_id,extract(epoch from t.created_at)::float8
        from message u join turn t on t.id=u.turn_id left join message a on a.turn_id=t.id and a.role='assistant'
        where u.conversation_id=%s and u.role='user' and u.seq<%s order by u.seq desc limit %s""",(key,before or 9223372036854775807,limit)).fetchall()
    d['messages']=[dict(x,id=rid,text=text,reply=reply or ('正在处理…' if st in ('accepted','running') else '此轮中断，原消息已保存。'),time=tm,state=st) for _,x,text,reply,st,rid,tm in reversed(rows)]
    d['before_seq']=rows[-1][0] if rows else 0
    d['has_more']=d['before_seq']>1
    d['busy']=bool(rows and rows[0][4] in ('accepted','running'))
    from app.agent_edit import reconcile
    reconcile(c,d)
    return d
def create(c,d):
    key=d['conversation_id'];msgs=d['messages']
    c.execute("""insert into conversation(id,title,active_revision_id,run_id,revision_stack,meta,folder_id,created_at)
         values(%s,%s,%s,%s,%s,%s,%s,to_timestamp(%s)) on conflict do nothing""",
        (key,d.get('title') or '新对话',d['active_revision_id'] or None,d['run_id'],J(d['history']),J(meta(d)),d.get('folder_id') or None,msgs[0]['time'] if msgs else now()))
    for m in msgs:
        t=begin(c,key,m,None)
        if not t:finish(c,d,m,True)
    return detail(c,key)
def version(row,expected):
    if not row:raise ValueError('NOT_FOUND conversation')
    if expected is not None and expected!=row[0]:raise ValueError('STALE_VERSION '+str(row[0]))
def begin(c,key,m,expected):
    rid=m['id'];tid=key+'.'+rid
    fingerprint=digest([m['text'],m['request_scope']]) if 'request_scope' in m else digest(m['text'])
    r=c.execute('select request_hash,state from turn where id=%s',(tid,)).fetchone()
    if r:
        if r[0]!=fingerprint:raise ValueError('IDEMPOTENCY_CONFLICT')
        return r[1]
    row=c.execute("select lock_version,last_seq,archived_at,meta from conversation where id=%s for update",(key,)).fetchone()
    version(row,expected)
    if row[2]:raise ValueError('请先恢复已归档的对话')
    if c.execute("select 1 from turn where conversation_id=%s and state in ('accepted','running')",(key,)).fetchone():raise ValueError('TURN_BUSY')
    seq=row[1]+1
    c.execute("""insert into turn(id,conversation_id,request_id,request_hash,state,detail,context_snapshot,created_at)
          values(%s,%s,%s,%s,'accepted',%s,%s,to_timestamp(%s))""",(tid,key,rid,fingerprint,J({'calls':[],'provider':m.get('provider','local')}),J(row[3]),m['time']))
    c.execute("insert into message values(%s,%s,%s,%s,'user',%s,to_timestamp(%s))",(tid+'.u',key,seq,tid,m['text'],m['time']))
    title=' '.join(m['text'].split())[:44] or '新对话'
    c.execute("""update conversation set title=case when last_seq=0 and title='新对话' then %s else title end,
        last_seq=%s,last_message_at=to_timestamp(%s),lock_version=lock_version+1 where id=%s""",(title,seq,m['time'],key))
    c.execute("insert into outbox(topic,dedupe_key,payload) values('turn',%s,%s)",(tid,J({'conversation_id':key,'request_id':rid})))
    event('turn.accepted',key,{'id':key,'turn_id':rid},c)
def finish(c,d,m,legacy=False):
    key=d['conversation_id'];tid=key+'.'+m['id'];mid=tid+'.a'
    state='clarify' if d.get('clarification') or m.get('edit_question') else 'failed' if m.get('error') else 'completed'
    det={k:v for k,v in m.items() if k not in ['text','reply','time','id','state']}
    cmp=d.get('comparison_id')
    dt=m['time'] if legacy else now()
    if not c.execute("""update turn set state=%s,detail=%s,engine=%s,plan=%s,revision_id=%s,finished_at=to_timestamp(%s),
        comparison_id=(select id from comparison where id=%s) where id=%s and state in ('accepted','running') returning id""",
        (state,J(det),m.get('engine'),J(m.get('plan')),m.get('revision_id') or None,dt,cmp,tid)).fetchone():raise ValueError('TURN_FINISHED')
    seq=c.execute("""update conversation set meta=%s,last_seq=last_seq+1,lock_version=lock_version+1,
        last_message_at=to_timestamp(%s),active_revision_id=%s,revision_stack=%s,pending_clarification=%s,run_id=%s,
        active_comparison_id=(select id from comparison where id=%s),reference_id=(select reference_id from comparison where id=%s)
        where id=%s returning last_seq""",(J(meta(d)),dt,d['active_revision_id'] or None,J(d['history']),J(d.get('clarification')),d['run_id'],cmp,cmp,key)).fetchone()[0]
    c.execute("insert into message values(%s,%s,%s,%s,'assistant',%s,to_timestamp(%s))",(mid,key,seq,tid,m['reply'],dt))
    for i,call in enumerate(m.get('calls',[])):
        ref=call.get('result',{})
        c.execute("insert into tool_call values(%s,%s,%s,%s,%s,%s,%s,null)",(tid,i,call['tool'],J(call.get('parameters',{})),J(ref),int(call['seconds']*1000),call['ok']))
        if ref.get('job_id'):
            c.execute("insert into turn_job select %s,id,compare_to,comparison_id from job where id=%s and compare_to is not null on conflict do nothing",(tid,ref['job_id']))
    for job in d['jobs']:c.execute("insert into conversation_job values(%s,%s,%s) on conflict do nothing",(key,job,tid))
    refs=m.get('citations',[])
    if refs:
        ret=uid('ret')
        c.execute("insert into retrieval values(%s,%s,(select id from embedding_profile where is_active),%s,%s,%s,%s)",(ret,tid,digest(m['text']),J(m.get('filters',{})),m.get('duration_ms'),m['engine']))
        for i,x in enumerate(refs):
            c.execute('insert into citation values(%s,%s,%s,%s,%s,%s,%s,%s,%s)',(mid,i,ret,x.get('chunk_id'),x.get('run_id') if not x.get('chunk_id') else None,x.get('comparison_id') if not x.get('chunk_id') else None,x.get('field'),x.get('score'),J(x)))
    c.execute("update outbox set sent_at=now() where dedupe_key=%s",(tid,))
    event('turn.completed',key,{'id':key,'state':state,'turn_id':m['id']},c)
    return detail(c,key,40)
def recover():
    with sql(True) as c:
        for tid,key in c.execute("update turn set state='interrupted',finished_at=now() where state in ('accepted','running') returning id,conversation_id").fetchall():
            c.execute('update outbox set sent_at=now() where dedupe_key=%s',(tid,))
            c.execute('update conversation set lock_version=lock_version+1 where id=%s',(key,))
            event('turn.completed',key,{'id':key,'state':'interrupted'},c)
@op('按标题或消息正文检索历史，按置顶和最近消息排序。folder_id 传 - 表示未分类')
def conversation_list(query:str='',archived:bool=False,cursor:str='',limit:int=40,folder_id:str='')->dict:
    args=[archived];f=['(archived_at is not null)=%s','last_message_at is not null']
    if query.strip():
        pattern='%'+re.sub(r'([%_\\])',r'\\\1',query.strip()[:120])+'%'
        f.append('(title ilike %s or id in (select conversation_id from message where content ilike %s))');args.extend([pattern,pattern])
    if folder_id=='-':f.append('folder_id is null')
    elif folder_id:f.append('folder_id=%s');args.append(folder_id)
    if cursor:
        pin,date,key=json.loads(base64.urlsafe_b64decode(cursor[:512]))
        f.append('((pinned_at is not null),last_message_at,id)<(%s,%s::timestamptz,%s)');args.extend([pin,date,key])
    limit=max(1,min(limit,100))
    with sql() as c:
        rows=c.execute("""select """+FIELDS+""",last_message_at,(select left(content,90) from message where conversation_id=conversation.id order by seq desc limit 1)
            from conversation where """+' and '.join(f)+' order by (pinned_at is not null) desc,last_message_at desc,id desc limit %s',(*args,limit+1)).fetchall()
        nxt=''
        if len(rows)>limit:
            r=rows[limit-1];nxt=base64.urlsafe_b64encode(json.dumps([r[3],r[-2].isoformat(),r[0]]).encode()).decode()
        return dict(items=[dict(zip(KEYS,r),summary=r[-1],id=r[0]) for r in rows[:limit]],next_cursor=nxt)
@op('按轮读取指定对话，before_seq 用于向前翻页')
def conversation_messages(conversation_id:str,before_seq:int=0,limit:int=40)->dict:
    with sql() as c:return detail(c,conversation_id,max(1,min(limit,100)),before_seq)
@op('更新标题、置顶、归档、恢复或移动文件夹，空文件夹 ID 移回未分类')
def conversation_update(conversation_id:str,expected_version:int,request_id:str='',title:str|None=None,pinned:bool|None=None,archived:bool|None=None,folder_id:str|None=None)->dict:
    key=conversation_id
    def change(c):
        r=c.execute('select lock_version,archived_at from conversation where id=%s for update',(key,)).fetchone()
        version(r,expected_version)
        if title is not None and not 1<=len(title.strip())<=60:raise ValueError('标题长度 1–60')
        if folder_id and not c.execute('select 1 from folder where id=%s',(folder_id,)).fetchone():raise ValueError('文件夹不存在')
        if pinned and (archived or (r[1] and archived is None)):raise ValueError('请先恢复对话')
        row=c.execute("""update conversation set title=coalesce(%s,title),lock_version=lock_version+1,
            folder_id=case when %s then %s else folder_id end,
            pinned_at=case when %s or %s=false then null when %s then now() else pinned_at end,
            archived_at=case when %s then now() when %s=false then null else archived_at end where id=%s returning """+FIELDS,
            (title.strip() if title else None,folder_id is not None,folder_id or None,archived,pinned,pinned,archived,archived,key)).fetchone()
        event('conversation',key,{'id':key},c)
        return dict(zip(KEYS,row))
    return once('history:'+request_id if request_id else '',[key,expected_version,title,pinned,archived,folder_id],change)
@op('列出文件夹和对话数')
def folder_list()->dict:
    with sql() as c:
        return dict(items=[dict(id=i,name=n,version=v,count=k) for i,n,v,k in c.execute("""select f.id,f.name,f.version,count(c.id) from folder f left join conversation c on c.folder_id=f.id and c.archived_at is null and c.last_seq>0 group by f.id order by lower(f.name)""")])
def folder_write(name,key='',expected=None,remove=False):
    name=name.strip()
    with sql(True) as c:
        if key:version(c.execute('select version from folder where id=%s for update',(key,)).fetchone(),expected)
        if remove:
            c.execute('update conversation set folder_id=null,lock_version=lock_version+1 where folder_id=%s',(key,))
            c.execute('delete from folder where id=%s',(key,))
        else:
            if not 1<=len(name)<=40:raise ValueError('文件夹名称长度 1–40')
            if c.execute("select 1 from folder where lower(name)=lower(%s) and id<>%s",(name,key)).fetchone():raise ValueError('文件夹名称已存在')
            key=key or uid('folder')
            c.execute('insert into folder(id,name) values(%s,%s) on conflict(id) do update set name=excluded.name,version=folder.version+1',(key,name))
        event('folder',key,{'id':key},c)
        return dict(id=key,name=name,version=(expected or 0)+1,deleted=remove)
@op('新建会话文件夹')
def folder_create(name:str)->dict:return folder_write(name)
@op('重命名会话文件夹')
def folder_rename(folder_id:str,name:str,expected_version:int)->dict:return folder_write(name,folder_id,expected_version)
@op('解散文件夹，保留所有会话并移回未分类')
def folder_delete(folder_id:str,expected_version:int)->dict:return folder_write('',folder_id,expected_version,True)
