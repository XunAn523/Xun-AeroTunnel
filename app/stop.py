"""Ask the local application to exit when idle. Never interrupt a CFD job."""
from app.launch import *
def request():
    setup()
    with sql(True) as c:
        pending=[j['job_id'] for j in all_of('job',c) if j['stage'] not in END]
        if PG and c.execute("select 1 from turn where state in ('accepted','running') union all select 1 from job where kind='ingest' and state in ('queued','running')").fetchone():
            print("Active chat or ingestion. Retry after completion.")
            return 1
        if PG:
            batch=get('training_campaign','active',c,True) or {}
            if any(i['stage'] in ('preparing','meshing','solving','checking') for i in batch.get('items',[])):
                print('Active training phase, service left running.')
                return 1
        if pending:
            print('Active jobs, service left running.',*pending)
            return 1
        put('lifecycle','server',{'stop_until':now()+30},c)
    for i in range(50):
        time.sleep(.4)
        if not health() and (os.environ.get('AERO_NO_WORKER')=='1' or not (DATA/'heartbeat').is_file() or now()-(DATA/'heartbeat').stat().st_mtime>40):
            put('lifecycle','server',{'stop_until':0})
            print('Workbench stopped.')
            return 0
    print('Check local-data/server.log and worker.log.')
    return 2
if __name__=='__main__':sys.exit(request())