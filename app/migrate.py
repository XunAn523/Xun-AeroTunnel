"""Snapshot migration and invariant checks. Does not enable V2 automatically."""
from app.pgstore import *
from app.infra import MODE,HOME,PG
from app import publication as pub,archive
import sqlite3,sys,hashlib
def snapshot(name):
    f=DATA/'v2/backups'/name/'projects.sqlite'
    f.parent.mkdir(exist_ok=True,parents=True)
    with sqlite3.connect((DATA/'projects.sqlite').as_uri()+'?mode=ro',uri=True) as src,sqlite3.connect(f) as dst:src.backup(dst)
def merge_events(c,events):
    # First preserve all unoccupied source sequence numbers. Remap collisions after the source range.
    c.execute("update project set event_seq=greatest(event_seq,coalesce((select max(seq) from event),0),%s)",(max((r[0] for r in events),default=0),))
    added=0
    for seq,ts,k,key,s in events:
        payload=json.loads(s);h=digest([seq,ts,k,key,payload])
        target=c.execute("""select seq from event where kind=%s and target_id=%s and payload=%s and
            abs(extract(epoch from created_at)-%s)<0.00001 and
            (seq=%s or seq in (select target_id::bigint from migration_item where source_kind='event' and source_key=%s)) limit 1""",(k,key,J(payload),ts,seq,str(seq))).fetchone()
        if target:dest=target[0]
        else:
            dest=seq
            if c.execute('select 1 from event where seq=%s',(seq,)).fetchone():
                dest=c.execute('update project set event_seq=event_seq+1 returning event_seq').fetchone()[0]
            c.execute("insert into event values(%s,%s,%s,%s,to_timestamp(%s))",(dest,k,key,J(payload),ts))
            added+=1
        c.execute("""insert into migration_item values('event',%s,%s,%s,'verified') on conflict do nothing""",(str(seq),h,str(dest)))
    print('events verified',len(events),'appended',added)
def reconcile_events(name):
    with sqlite3.connect((DATA/'v2/backups'/name/'projects.sqlite').as_uri()+'?mode=ro',uri=True) as src,sql(True) as c:
        merge_events(c,src.execute('select seq,ts,kind,target,data from events order by seq').fetchall())
def transfer(name='before'):
    with sqlite3.connect((DATA/'v2/backups'/name/'projects.sqlite').as_uri()+'?mode=ro',uri=True) as src,sql(True) as c:
        if c.execute("select 1 from preference where key='released'").fetchone():raise RuntimeError('Already released')
        objs=src.execute("select kind,id,data,updated from objects order by case kind when 'assembly' then 0 when 'design' then 1 when 'revision' then 2 when 'job' then 3 when 'conversation' then 4 else 5 end").fetchall()
        events=src.execute('select seq,ts,kind,target,data from events order by seq').fetchall()
        merge_events(c,events)
        for key,h,v in src.execute('select * from receipts'):
            c.execute("insert into receipt values('app',%s,%s,%s) on conflict do nothing",(key,h,J(json.loads(v))))
        for k,key,s,ts in objs:
            d=json.loads(s)
            if k=='job' and d['stage'] not in ['completed','mesh_ready','failed','interrupted','cancelled']:raise RuntimeError('Active CFD job')
            h=hashlib.sha256(s.encode()).hexdigest()
            if c.execute("select 1 from migration_item where source_kind=%s and source_key=%s and source_hash=%s",(k,key,h)).fetchone():continue
            put(k,key,d,c,stamp=ts,quiet=True)
            c.execute("insert into migration_item values(%s,%s,%s,%s,'verified')",(k,key,h,key))
        for k,key,s,ts in objs:
            d=json.loads(s);r=get(k,key,c)
            for field,v in d.items():
                if field=='messages':
                    for m,n in zip(v,r[field],strict=True):
                        if any(n.get(a)!=b for a,b in m.items()):raise RuntimeError('Message mismatch '+key)
                elif v!=r[field]:raise RuntimeError(k+' mismatch '+field)
        print('source matched',len(objs),len(events))
def reconcile():
    with sql() as c:
        counts={k:c.execute('select count(*) from '+k).fetchone()[0] for k in ['record','conversation','message','job','run','eligible_load','load_step','station','station_sample','blob','file_index','embedding']}
        print(counts)
        if any(counts[k]<n for k,n in [('eligible_load',5),('load_step',5000),('station',35),('station_sample',49000)]):raise ValueError('counts')
        wing='cayman-dpnz8f04';kit='cayman-zt4ns2ji'
        for a,b,x,y in [(BASE,wing,173.51,49.35),(wing,kit,-98.06,None),(BASE,BASE,0,0)]:
            A=pub.metrics(a);B=pub.metrics(b)
            if round(B['down_N']-A['down_N'],2)!=x or (y!=None and round(B['drag_N']-A['drag_N'],2)!=y):raise ValueError('delta')
        if c.execute("select count(*) from eligible_load where id='cayman-6t3qo7je'").fetchone()[0]:raise ValueError('mesh')
        for tag, in c.execute('select id from eligible_load').fetchall():
            data=list(pub.res.rows(tag))[-100:]
            for k,v in pub.metrics(tag).items():
                if abs(v-sum(r[k] for r in data)/100)>1e-6:raise ValueError('metrics mismatch')
        print('verified')
if __name__=='__main__':
    command=sys.argv[1];name=sys.argv[2] if len(sys.argv)>2 else 'before'
    if command=='snapshot':snapshot(name)
    elif command in ('inventory','dry-run'):print(len(list(archive.inventory())),sum((ROOT/k).stat().st_size for k in archive.inventory()))
    elif command=='import':archive.sync();pub.import_runs();transfer(name);reconcile()
    elif command=='transfer':transfer(name);reconcile()
    elif command=='reconcile':reconcile()
    elif command=='reconcile-events':reconcile_events(name)
    elif command=='rollback-export':
        from app.backup import export_v1
        export_v1(DATA/'v2/backups'/name)
    elif command=='cutover' and MODE=='live':
        reconcile();archive.probe()
        with sql(True) as c:c.execute("""insert into preference values('released','true') on conflict do nothing""")
        (HOME/'enabled').write_text('001')
    else:raise ValueError('Unknown command or environment')
