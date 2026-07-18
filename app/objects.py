"""Content addressed, verified storage and replaceable local caches."""
import boto3,hashlib,io,mimetypes,time,os,threading,tempfile,uuid,httpx
from botocore.config import Config
from app.infra import HOME,BUCKET,S3_PORT,cred,ROOT
from app.database import sql,J
from pathlib import Path
URL=f'http://127.0.0.1:{S3_PORT}'
def connect():
    return boto3.client('s3',endpoint_url=URL,region_name='us-east-1',
          aws_access_key_id=cred('s3_access'),aws_secret_access_key=cred('s3_secret'),
          config=Config(proxies={},connect_timeout=2,read_timeout=90,signature_version='s3v4',
              request_checksum_calculation='when_required',retries={'total_max_attempts':2},s3={'addressing_style':'path'}))
s3=connect()
def address(sha):return dict(Bucket=BUCKET,Key='sha256/'+sha[:2]+'/'+sha)
def ready():
    try:s3.head_bucket(Bucket=BUCKET);return True
    except Exception:return False
def probe():
    if not ready():s3.create_bucket(Bucket=BUCKET)
    data=os.urandom(4096)
    key=dict(Bucket=BUCKET,Key='probe/'+uuid.uuid4().hex)
    s3.put_object(**key,Body=data)
    try:
        if s3.get_object(**key,Range='bytes=4-12')['Body'].read()!=data[4:13]:raise RuntimeError('range')
        if s3.get_object(**key)['Body'].read()!=data:raise RuntimeError('content')
        r=httpx.get(URL+'/'+BUCKET+'/'+key['Key'],trust_env=False)
        if r.status_code not in (401,403):raise RuntimeError('anonymous access '+str(r.status_code))
        print(BUCKET,'signed read/write, range, anonymous denied',r.status_code)
    finally:s3.delete_object(**key)
def verify(sha,output=None):
    h=hashlib.sha256()
    with s3.get_object(**address(sha))['Body'] as stream:
        while b:=stream.read(1024*1024):
            h.update(b)
            if output is not None:output.write(b)
    if sha!=h.hexdigest():raise ValueError('对象校验失败 '+sha[:12])
def checksum(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def register(source,kind,name='',key='',meta=None,expected=None):
    raw=isinstance(source,bytes)
    if not raw:
        source=Path(source)
        name=name or source.name
        key=key or source.relative_to(ROOT).as_posix()
    sha=hashlib.sha256(source).hexdigest() if raw else checksum(source)
    if expected and sha!=expected:raise ValueError('归档内容变化 '+key)
    size=len(source) if raw else source.stat().st_size
    aid='file-'+hashlib.sha256((key+'|'+kind+'|'+name+'|'+sha).encode()).hexdigest()[:32]
    mime=mimetypes.guess_type(name)[0] or 'application/octet-stream'
    with sql() as c:
        found=c.execute("select 1 from blob where sha=%s and state='ready'",(sha,)).fetchone()
    if found:
        try:found=s3.head_object(**address(sha))['ContentLength']==size
        except Exception:found=False
    if not found:
        with io.BytesIO(source) if raw else source.open('rb') as f:
            s3.put_object(**address(sha),Body=f,ContentLength=size,ContentType=mime,Metadata={'sha256':sha})
        verify(sha)
    with sql() as c:
        c.execute("""insert into blob(sha,bytes,media_type,bucket,object_key,state,verified_at)
        values(%s,%s,%s,%s,%s,'ready',now()) on conflict(sha) do update set state='ready',verified_at=now()""",
        (sha,size,mime,BUCKET,address(sha)['Key']))
        c.execute("insert into artifact(id,sha,kind,display_name,meta) values(%s,%s,%s,%s,%s) on conflict do nothing",(aid,sha,kind,name,J(meta or {})))
        if key:
            c.execute("insert into file_index values(%s,%s) on conflict(path) do update set artifact_id=excluded.artifact_id",(key,aid))
            c.execute("insert into migration_item values('file',%s,%s,%s,'verified') on conflict do nothing",(key,sha,aid))
    return aid
def info(aid):
    with sql() as c:r=c.execute("select a.sha,a.display_name,a.kind,b.bytes from artifact a join blob b using(sha) where a.id=%s and b.state='ready'",(aid,)).fetchone()
    if not r:raise ValueError('ARTIFACT_MISSING')
    return r
def read(aid):
    sha=info(aid)[0];out=io.BytesIO();verify(sha,out);return out.getvalue()
def cache(path):
    path=Path(path).resolve()
    key=path.relative_to(ROOT.resolve()).as_posix()
    with sql() as c:r=c.execute("select a.sha from file_index i join artifact a on a.id=i.artifact_id where i.path=%s",(key,)).fetchone()
    if not r:raise ValueError('UNPUBLISHED_FILE')
    if path.is_file() and checksum(path)==r[0]:return path
    path.parent.mkdir(exist_ok=True,parents=True)
    tmp=path.with_name(path.name+'.'+uuid.uuid4().hex+'.part')
    try:
        with tmp.open('xb') as f:verify(r[0],f)
        tmp.replace(path)
    finally:tmp.unlink(missing_ok=True)
    return path
if __name__=='__main__':probe()