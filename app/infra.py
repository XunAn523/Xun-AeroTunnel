"""Explicit WSL2 Compose environments. Only local loopback ports are published."""
from pathlib import Path
import subprocess as sp,time,os,sys,secrets,contextlib,functools
ROOT=Path(__file__).resolve().parents[1]
def profile():
    if os.getenv('AERO_SCIENCE')=='1':return 'off'
    return os.getenv('AERO_V2','live' if (ROOT/'local-data/v2/enabled').exists() and os.getenv('AERO_PORT','18762')=='18762' else 'off')
MODE=profile()
PG=MODE in ('live','stage','restore')
if MODE not in ('live','stage','restore','off'):raise RuntimeError('Unknown AERO_V2')
offset={'live':0,'stage':1,'restore':2}.get(MODE,0)
DEPLOY=['v2','v2-stage','v2-restore'][offset]
HOME=ROOT/'local-data'/DEPLOY
BUCKET='xunaero-'+DEPLOY
DB_PORT=15432+offset
S3_PORT=18333+offset
def cred(name):return (HOME/'secrets'/name).read_text().strip()
def wsl(*args,**kw):
    return sp.run(['wsl.exe','-d','AeroUbuntu','-u','root','--cd',str(ROOT),'--exec',*args],check=True,creationflags=0x8000000,**kw)
def compose(*args,**kw):
    return wsl('docker','compose','-p',BUCKET,'--env-file','local-data/'+DEPLOY+'/compose.env','-f','infra/compose.yaml',*args,**kw)
def init():
    if not PG:raise RuntimeError('Set AERO_V2=stage or live')
    folder=HOME/'secrets'
    folder.mkdir(exist_ok=True,parents=True)
    sid=sp.check_output(['whoami','/user','/fo','csv','/nh']).decode(errors='ignore').strip().split('"')[-2]
    sp.run(['icacls',str(folder),'/inheritance:r','/grant:r','*'+sid+':(OI)(CI)F','*S-1-5-18:(OI)(CI)F'],check=True,stdout=sp.DEVNULL)
    for k in ['pg_admin','s3_access','s3_secret','pg_app','pg_read']:
        if not (folder/k).exists():(folder/k).write_text(secrets.token_hex(10 if k=='s3_access' else 28))
    env=HOME/'compose.env'
    if not env.exists():
        env.write_text((ROOT/'infra/images.env').read_text()+f'\nDEPLOY={DEPLOY}\nBUCKET={BUCKET}\nDB_PORT={DB_PORT}\nS3_PORT={S3_PORT}\n')
def conninfo(role='app'):
    from psycopg.conninfo import make_conninfo
    return make_conninfo(host='127.0.0.1',port=DB_PORT,dbname=os.getenv('AERO_RESTORE_DATABASE','xunaero') if MODE=='restore' else 'xunaero',user='aero_bootstrap' if role=='admin' else 'aero_'+role,
                    password=cred('pg_'+role),connect_timeout=4,options='-c timezone=UTC -c search_path=aero,public')
def up():
    if not PG:raise RuntimeError('V2 is disabled')
    wsl('systemctl','start','docker',stderr=sp.DEVNULL)
    compose('config','--quiet',stderr=sp.DEVNULL)
    compose('up','-d','--wait','--wait-timeout','100')
def migrate_if_needed():
    import psycopg
    from alembic.script import ScriptDirectory
    head=ScriptDirectory(str(ROOT/'migrations')).get_current_head()
    with psycopg.connect(conninfo('admin')) as c:
        if c.execute("select to_regclass('public.alembic_version') is not null").fetchone()[0]:
            if c.execute("select version_num from public.alembic_version").fetchall()==[(head,)]:return
    migrate()

def migrate():
    import psycopg
    from alembic.config import Config
    from alembic import command
    from psycopg import sql
    with psycopg.connect(conninfo('admin')) as c:
        for name in ['app','read']:
            if not c.execute('select 1 from pg_roles where rolname=%s',('aero_'+name,)).fetchone():
                c.execute(sql.SQL('CREATE ROLE {} LOGIN PASSWORD {}').format(sql.Identifier('aero_'+name),sql.Literal(cred('pg_'+name))))
    cfg=Config()
    cfg.set_main_option('script_location',str(ROOT/'migrations'))
    command.upgrade(cfg,'head')
    with psycopg.connect(conninfo('admin')) as c:
        c.execute("""REVOKE CREATE ON SCHEMA public FROM public;
        GRANT USAGE ON SCHEMA aero TO aero_app,aero_read;
        GRANT SELECT,INSERT,UPDATE,DELETE ON ALL TABLES IN SCHEMA aero TO aero_app;
        GRANT USAGE,SELECT ON ALL SEQUENCES IN SCHEMA aero TO aero_app;
        GRANT SELECT ON aero.eligible_load,aero.searchable_chunk,aero.embedding,aero.embedding_profile TO aero_read;""")
if __name__=='__main__':
    if not PG:sys.exit('Set AERO_V2=stage, restore or live')
    if sys.argv[1:] == ['init']:init();up();migrate()
    elif sys.argv[1:]==['up']:up()
    elif sys.argv[1:]==['migrate']:migrate()
    else:compose(*sys.argv[1:])