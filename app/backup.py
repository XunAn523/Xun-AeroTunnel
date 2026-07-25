"""Consistent catalog snapshots with immutable S3 data. Restore only into a fresh database."""
from app.infra import *
from app.objects import s3,verify,address,checksum,probe
from app.database import sql
from app.spec import DATA
import concurrent.futures,json,hashlib,uuid,sqlite3,psycopg,datetime
def copy_out(args):
    sha,dest=args
    p=dest/sha
    if p.exists() and checksum(p)==sha:return
    t=p.with_suffix('.'+uuid.uuid4().hex+'.tmp')
    with t.open('xb') as f:verify(sha,f)
    t.replace(p)
def backup(folder):
    folder.mkdir(parents=True,exist_ok=False)
    vault=folder.parent/'blobs';vault.mkdir(exist_ok=True)
    with psycopg.connect(conninfo('admin')) as c:
        c.execute('set transaction isolation level repeatable read,read only')
        snap=c.execute('select pg_export_snapshot()').fetchone()[0]
        items=c.execute("select sha,bytes from blob where state='ready' order by sha").fetchall()
        versions=c.execute("select extname,extversion from pg_extension").fetchall()
        with (folder/'catalog.dump').open('xb') as f:
            compose('exec','-T','db','pg_dump','-U','aero_bootstrap','-d',c.info.dbname,'-Fc','--snapshot='+snap,stdout=f)
    with concurrent.futures.ThreadPoolExecutor(4) as ex:list(ex.map(copy_out,((sha,vault) for sha,size in items)))
    manifest=dict(bucket=BUCKET,images=(HOME/'compose.env').read_text(),extensions=versions,blobs=items,catalog_sha=checksum(folder/'catalog.dump'))
    (folder/'manifest.json').write_text(json.dumps(manifest,indent=1))
    print('complete',folder,len(items),sum(b for _,b in items))
def restore(folder):
    if MODE!='restore':raise RuntimeError('Use an isolated restore project')
    manifest=json.loads((folder/'manifest.json').read_bytes())
    if checksum(folder/'catalog.dump')!=manifest['catalog_sha']:raise ValueError('Dump mismatch')
    probe();dbname='verify_'+uuid.uuid4().hex[:13]
    with psycopg.connect(conninfo('admin'),autocommit=True) as c:
        c.execute('create database '+dbname)
    with (folder/'catalog.dump').open('rb') as f:compose('exec','-T','db','pg_restore','--exit-on-error','-U','aero_bootstrap','-d',dbname,stdin=f)
    os.environ['AERO_RESTORE_DATABASE']=dbname
    def load(pair):
        sha,size=pair;p=folder.parent/'blobs'/sha
        if p.stat().st_size!=size or checksum(p)!=sha:raise ValueError('Missing blob '+sha)
        try:verify(sha)
        except Exception:
            with p.open('rb') as f:s3.put_object(**address(sha),Body=f,ContentLength=size)
            verify(sha)
    with concurrent.futures.ThreadPoolExecutor(4) as ex:list(ex.map(load,manifest['blobs']))
    with sql(True) as c:
        c.execute('update blob set bucket=%s',(BUCKET,))
        if c.execute("select count(*) from blob where state='ready'").fetchone()[0]!=len(manifest['blobs']):raise ValueError('Object mismatch')
    from app.migrate import reconcile
    reconcile()
    print('restored',dbname,len(manifest['blobs']))
def export_v1(folder):
    folder.mkdir(parents=True,exist_ok=False)
    with sqlite3.connect(folder/'projects.sqlite') as dst,sql(True) as c:
        from app.history import detail,meta
        dst.executescript('''create table objects(kind text,id text,data text,updated real,primary key(kind,id));
           create table receipts(key text primary key,signature text,response text);
           create table events(seq integer primary key,ts real,kind text,target text,data text);''')
        for kind,key,d,stamp in c.execute('select * from record').fetchall():
            dst.execute('insert into objects values(?,?,?,?)',(kind,key,json.dumps(d),stamp))
        for key,stamp in c.execute("select id,extract(epoch from coalesce(last_message_at,created_at))::float8 from conversation").fetchall():
            d=detail(c,key);x=dict(meta(d),conversation_id=key,messages=d['messages'])
            dst.execute('insert into objects values(?,?,?,?)',('conversation',key,json.dumps(x),stamp))
        for k,h,r in c.execute("select idem_key,request_hash,result_ref from receipt where namespace='app'"):
            dst.execute("insert into receipts values(?,?,?)",(k,h,json.dumps(r)))
        for n,ts,k,key,v in c.execute("select seq,extract(epoch from created_at)::float8,kind,target_id,payload from event"):
            dst.execute("insert into events values(?,?,?,?,?)",(n,ts,k,key,json.dumps(v)))
        print(dst.execute('pragma integrity_check').fetchone())
    backup(folder.parent/(folder.name+'-v2'))
if __name__=='__main__':
    if not PG:raise RuntimeError('Missing environment')
    name=sys.argv[2] if len(sys.argv)>2 else datetime.datetime.now().strftime('%Y%m%d-%H%M%S')
    if name!=Path(name).name:raise ValueError('Snapshot name only')
    folder=DATA/'v2/backups'/name
    {'backup':backup,'restore':restore,'rollback-export':export_v1}[sys.argv[1]](folder)
