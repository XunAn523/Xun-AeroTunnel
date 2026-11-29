"""V2 transaction boundary for existing operations and normalized history."""
from app.database import sql,J,event,check
from app.spec import *
import re,threading
def setup():
    DATA.mkdir(exist_ok=True);ASSEMBLIES.mkdir(exist_ok=True);(DATA/'jobs').mkdir(exist_ok=True)
    check()
def get(kind,key,c=None,missing=False):
    if c is None:
        with sql() as db:return get(kind,key,db,missing)
    if kind=='conversation':
        from app.history import detail
        return detail(c,key)
    row=c.execute('select data from record where kind=%s and id=%s',(kind,key)).fetchone()
    if row:return row[0]
    if not missing:raise ValueError('NOT_FOUND '+kind)
def all_of(kind,c=None,limit=None):
    if c is None:
        with sql() as db:return all_of(kind,db,limit)
    if kind=='conversation':return [get(kind,r[0],c) for r in c.execute('select id from conversation order by last_message_at desc nulls last limit %s',(limit,)).fetchall()]
    return [r[0] for r in c.execute('select data from record where kind=%s order by updated desc,id desc limit %s',(kind,limit))]
def put(kind,key,d,c=None,stamp=None,quiet=False):
    if c is None:
        with sql(True) as db:return put(kind,key,d,db)
    if kind=='conversation':
        from app.history import create
        return create(c,d)
    if kind=='assembly':
        from app.publication import assembly
        assembly(c,key,d['parts'],d['geometry_hash'],d['checks'])
    if kind=='design':
        c.execute('insert into design values(%s,%s,%s) on conflict(id) do update set head_no=excluded.head_no,name=excluded.name',(key,d['name'],d['revision']))
    if kind=='revision':
        parent=d.get('parent') or None;rp=parent if parent and parent.startswith(('cayman-','flow-')) else None
        c.execute('insert into design values(%s,%s,%s) on conflict do nothing',(d['design_id'],d['name'],d['revision']))
        c.execute('insert into revision values(%s,%s,%s,%s,%s,%s,%s,%s,to_timestamp(%s)) on conflict do nothing',
        (key,d['design_id'],d['revision'],None if rp else parent,rp,J(d['parts']),J(d['disabled']),d['assembly_id'],d['updated']))
    if kind=='job':
        from app.publication import stub,attach
        tag=d.get('run_id');aid=d['assembly_id'];stage=d['stage']
        state={'mesh_ready':'completed','checking':'leased'}.get(stage,stage if stage in ('completed','queued','cancelled','interrupted','failed') else 'running')
        if tag and stage=='mesh_ready':stub(c,tag,aid,data={'checkpoint':d.get('checkpoint')})
        c.execute("""insert into job(id,kind,dedupe_key,stage,state,revision_id,assembly_id,run_id,compare_to,comparison_id,payload,step,cancel_requested,created_at,updated_at)
        values(%s,%s,%s,%s,%s,%s,%s,(select id from run where id=%s),%s,(select id from comparison where id=%s),%s,%s,%s,to_timestamp(%s),to_timestamp(%s))
        on conflict(id) do update set stage=excluded.stage,state=excluded.state,payload=excluded.payload,run_id=excluded.run_id,comparison_id=excluded.comparison_id,
        step=excluded.step,cancel_requested=excluded.cancel_requested,updated_at=excluded.updated_at""",
        (key,d['mode'],d.get('speed_key') or digest([aid or d.get('vehicle_id'),d['mode'],d['compare_to'],PROFILE,VERSION]),stage,state,d['revision_id'],aid,tag,d['compare_to'],d.get('comparison_id'),J(d),d['step'],bool(d.get('cancel')),d['created'],d['updated']))
        if d.get('vehicle_id'):
            c.execute("update job set vehicle_id=%s where id=%s",(d['vehicle_id'],key))
            if state in ('completed','failed','cancelled','interrupted'):
                c.execute('update job set lease_until=null,lease_owner=null where id=%s',(key,))
        if stage=='completed' and d.get('comparison_id'):
            c.execute("update turn_job set comparison_id=%s where job_id=%s and compare_to=%s",(d['comparison_id'],key,d['compare_to']))
        if state in ('completed','failed'):attach(c,'job',key,DATA/'jobs'/key)
    if kind=='view':
        c.execute("insert into view_session values(%s,%s,to_timestamp(%s)+interval '30 seconds') on conflict(id) do update set view_state=excluded.view_state,expires_at=excluded.expires_at",(key,J(d),d['ts']))
    if kind=='ack':
        c.execute("""insert into command_ack values(%s,%s,%s,%s,%s,now()+interval '1 day') on conflict do nothing""",(key,d['view_id'],'ok' if d.get('ok') else 'error',J(d),d.get('artifact_id')))
    c.execute('insert into record values(%s,%s,%s,%s) on conflict(kind,id) do update set data=excluded.data,updated=excluded.updated',(kind,key,J(d),stamp or time.time()))
    if not quiet and kind in ('job','viewCommand','design','import'):event(kind,key,d if kind=='job' else {'id':key},c)
    return d
def once(key,payload,action):
    if key and not re.fullmatch('[a-zA-Z0-9_.:-]{1,145}',key):raise ValueError('Invalid idempotency key')
    with sql(True) as c:
        if key:
            r=c.execute("select request_hash,result_ref from receipt where namespace='app' and idem_key=%s",(key,)).fetchone()
            if r:
                if r[0]!=digest(payload):raise ValueError('IDEMPOTENCY_CONFLICT')
                return r[1]
        d=action(c)
        if key:c.execute("insert into receipt values('app',%s,%s,%s)",(key,digest(payload),J(d)))
        return d
lease={}
def claim(owner):
    from app.schedule import admit
    admitted=admit()
    if not admitted:return
    with sql(True) as c:
        if (get('lifecycle','server',c,True) or {}).get('stop_until',0)>time.time():return
        if c.execute("select 1 from job where kind in ('mesh','solve') and state in ('leased','running')").fetchone():return
        r=c.execute("""select id,payload from job where state='queued' and kind in ('mesh','solve')
            and not coalesce((payload->>'speed_paused')::boolean,false)
            order by created_at,id limit 1 for update skip locked""").fetchone()
        if not r or r[0]!=admitted:return
        jid,d=r;d['stage']='checking'
        epoch=c.execute("update job set lease_owner=%s,lease_until=now()+interval '60 seconds',lease_epoch=lease_epoch+1,attempt=attempt+1 where id=%s returning lease_epoch",(owner,jid)).fetchone()[0]
        lease[jid]=(owner,epoch)
        return put('job',jid,d,c)
def renew(c,jid):
    if jid not in lease:return
    if not c.execute("update job set lease_until=now()+interval '60 seconds' where id=%s and lease_owner=%s and lease_epoch=%s returning id",(jid,*lease[jid])).fetchone():raise RuntimeError('LEASE_LOST')
