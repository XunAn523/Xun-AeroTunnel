import contextlib,threading,time
from psycopg_pool import ConnectionPool
from psycopg.types.json import Jsonb as J
from app.infra import conninfo,PG
lock=threading.Lock()
pools={}
def pool(role='app'):
    if not PG:raise RuntimeError('Explicit V2 environment required')
    with lock:
        if role not in pools:
            pools[role]=ConnectionPool(conninfo(role),min_size=1,max_size=10,timeout=2,reconnect_timeout=8,check=ConnectionPool.check_connection,open=True)
        return pools[role]
@contextlib.contextmanager
def sql(write=False,role='app'):
    with pool(role).connection() as c:
        if write:c.execute('SELECT pg_advisory_xact_lock(9872011)')
        yield c
def check():
    with sql() as c:
        if c.execute("select base_tag from project").fetchone()!=('cayman-qv8oi07i',):raise RuntimeError('数据库配置错误')
        c.execute('select folder_id from conversation limit 0')
def event(kind,key,data,c=None):
    if c is None:
        with sql(True) as db:return event(kind,key,data,db)
    n=c.execute("update project set event_seq=event_seq+1 returning event_seq").fetchone()[0]
    c.execute("insert into event(seq,kind,target_id,payload) values(%s,%s,%s,%s)",(n,kind,key,J(data)))
    c.execute("select pg_notify('aero_events',%s)",(str(n),))
    return n
