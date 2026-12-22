"""Single Windows worker independent of the browser and ASGI server."""
from app.store import *
import sys,traceback,shutil
def tail(file,length=4200):
    if not file.is_file():return ''
    with file.open('rb') as f:
        f.seek(max(f.seek(0,2)-length,0))
        return f.read().decode('utf8','replace').replace('\0','')
def ready_mesh(j):
    if j['mode']!='solve' or j.get('force_recompute'):return None
    for old in all_of('job'):
        if old['stage']!='mesh_ready' or old['assembly_id']!=j['assembly_id'] or old.get('mesh_recipe')!=recipe():continue
        tag=old['run_id'];marker=WSROOT/tag/'ready.sha256'
        if marker.is_file() and marker.read_text()==old.get('checkpoint'):return tag
    return None
class Cancelled(Exception):pass
def run_job(j):
    if PG and j.get('device_key'):
        from app.device import execute
        return execute(j)
    if PG and j.get('speed_key'):
        from app.speed import run_point
        return run_point(j)
    if PG and j.get('vehicle_id'):
        from app.vehicles import run_job as run_vehicle
        return run_vehicle(j)
    jid=j['job_id'];folder=DATA/'jobs'/jid;folder.mkdir(exist_ok=True)
    run=None
    def phase(stage,args,linux=False):
        nonlocal run
        if get('job',jid).get('cancel'):raise Cancelled
        job_update(jid,stage=stage)
        logfile=folder/(stage+'.log')
        with logfile.open('wb') as out:
            if linux:
                action,arg=args
                if not re.fullmatch(r'job-[a-f0-9]{14}',jid) or not re.fullmatch('asm-[a-f0-9]{16}|cayman-[a-z0-9_]{8}',arg):raise ValueError('Invalid stage')
                args=['wsl.exe','-d','AeroUbuntu','-u','aero','--cd',str(ROOT),'--exec','bash','-c',
                      'source /usr/lib/openfoam/openfoam2412/etc/bashrc && exec python3 tools/job_stage.py "$@"','workbench',jid,action,arg]
            else:args=[PY,'-u',*args]
            with subprocess.Popen(args,stdout=out,stderr=subprocess.STDOUT,env=env(),cwd=ROOT,creationflags=0x8000000) as proc:
                job_update(jid,phase_pid=proc.pid)
                last=0;stopped=False
                while proc.poll() is None:
                    if os.environ.get('AERO_NO_WORKER')!='1':(DATA/'heartbeat').touch()
                    if get('job',jid).get('cancel'):
                        stopped=True;(folder/'cancel').touch()
                        if not linux and stage in ['postprocessing','verifying']:proc.terminate()
                    if stage in ('meshing','clone_mesh') and not run:
                        m=re.search('CASE /home/aero/aero-runs/(cayman-[a-z0-9_]{8})',tail(logfile))
                        if m:
                            run=m[1];job_update(jid,run_id=run)
                    if stage=='solving' and run:
                        text=tail(WSROOT/run/'log.simpleFoam',13000)
                        steps=re.findall(r'^Time = (\d+)',text,re.M)
                        if steps and int(steps[-1])!=last:
                            last=int(steps[-1]);job_update(jid,step=last)
                    time.sleep(1.8)
                if stopped or get('job',jid).get('cancel'):raise Cancelled
                if proc.returncode:raise ValueError(stage+' '+tail(logfile,1000)[-480:])
                if stage in ('meshing','clone_mesh') and not run:
                    m=re.search('CASE /home/aero/aero-runs/(cayman-[a-z0-9_]{8})',tail(logfile))
                    if m:run=m[1];job_update(jid,run_id=run)
    try:
        if shutil.disk_usage(DATA).free<3*1024**3:raise ValueError('磁盘空间不足')
        job_update(jid,stage='checking')
        subprocess.run(['wsl.exe','-d','AeroUbuntu','-u','aero','--exec','true'],check=True,creationflags=0x8000000)
        a=prepare(j['revision_id'])
        if a['assembly_id']!=j['assembly_id']:raise ValueError('STALE_ASSEMBLY')
        if PG and j['mode']=='solve' and not j.get('force_recompute'):
            # A queued run with a different reference may have finished while this request was waiting.
            from app.publication import catalog,require_evidence
            for item in reversed(catalog()):
                if item['assembly_id']!=a['assembly_id']:continue
                tag=item['run_id']
                if decode(DATA/'verified'/(tag+'.json')).get('recipe')!=recipe():continue
                if decode(res.path(tag)/'logs/geometry.json')['stl_sha256']['body']!=a['geometry_hash']:continue
                require_evidence([tag,j['compare_to']])
                cmp=res.compare(j['compare_to'],tag)
                job_update(jid,stage='completed',step=1000,cached=True,run_id=tag,comparison_id=cmp['comparison_id'],cache_key=res.verify(tag)['cache_key'])
                return
        previous=ready_mesh(j)
        if previous:
            job_update(jid,mesh_source=previous)
            phase('clone_mesh',['clone',previous],True)
        else:phase('meshing',['mesh',j['assembly_id']],True)
        if not run:raise ValueError('Missing WSL case')
        frozen=decode(WSROOT/run/'geometry.json')
        if frozen['variant']['assembly_id']!=a['assembly_id'] or frozen['stl_sha256']['body']!=a['geometry_hash']:raise ValueError('STALE_ASSEMBLY')
        phase('mesh_check',['-m','app.check_mesh',run]+(['--audit-only'] if previous else []))
        if j['mode']=='mesh':
            phase('quality',['quality',run],True)
            phase('snapshot',['snapshot',run],True)
            phase('mesh_export',['-m','app.mesh_preview',run])
            if PG:
                from app.publication import upload,checkpoint
                checkpoint(run);upload(folder)
            job_update(jid,stage='mesh_ready',mesh_recipe=recipe(),checkpoint=(WSROOT/run/'ready.sha256').read_text(),checks=decode(WSROOT/run/'part_checks.json'))
            return
        phase('solving',['run',run],True)
        phase('postprocessing',['tools/stock_report.py',run])
        phase('verifying',['-m','app.certify',run])
        if PG:
            from app.publication import publish,upload
            publish(run);upload(folder)
        job_update(jid,stage='comparing')
        comp=res.compare(j['compare_to'],run)
        job_update(jid,stage='completed',step=1000,comparison_id=comp['comparison_id'])
        link_case(run)
    except Cancelled:job_update(jid,stage='cancelled')
    except Exception as e:
        (folder/'failure.log').write_text(traceback.format_exc(),encoding='utf8')
        stage=get('job',jid)['stage']
        code=next((k for k in ('PART_UNRESOLVED','INVALID_MOUNT','STALE_PART','STALE_ASSEMBLY','MESH_CHECK_FAILED','INCOMPARABLE_RUNS') if k in str(e)),{
            'checking':'ASSEMBLY_FAILED','meshing':'MESH_FAILED','mesh_check':'MESH_CHECK_FAILED','solving':'SOLVER_FAILED',
            'quality':'MESH_CHECK_FAILED','postprocessing':'REPORT_FAILED','verifying':'VERIFICATION_FAILED'}.get(stage,'JOB_FAILED'))
        job_update(jid,stage='failed',failed_at=stage,code=code,error=code+' · '+str(e)[-500:])
def main():
    import msvcrt
    setup()
    with (DATA/'worker.lock').open('a+b') as lock:
        lock.seek(0)
        try:msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
        except OSError:return
        if PG:
            from app.pgstore import claim,lease,renew
            owner=uid('worker')
        def heartbeat():
            while True:
                (DATA/'heartbeat').touch()
                if PG and lease:
                    try:
                        with sql(True) as c:
                            for jid in list(lease):
                                if get('job',jid,c)['stage'] not in END:renew(c,jid)
                    except Exception:traceback.print_exc()
                time.sleep(8)
        threading.Thread(target=heartbeat,daemon=True).start()
        # A server restart leaves the worker intact. Never start another solver over an orphan.
        for job in all_of('job'):
            if job['stage'] not in END and job['stage']!='queued':
                f=DATA/'jobs'/job['job_id'];f.mkdir(exist_ok=True)
                if PG:
                    # Do not fence an existing WSL process by launching a new one.
                    while True:
                        with sql() as c:r=c.execute('select lease_until>now() from job where id=%s',(job['job_id'],)).fetchone()
                        if not r[0] and not (f/'wsl-stage.json').exists():break
                        time.sleep(5)
                    job_update(job['job_id'],stage='interrupted',error='原执行器已退出，请核对任务日志后重试')
                    continue
                (f/'cancel').touch()
                for _ in range(50):
                    if not (f/'wsl-stage.json').exists():break
                    time.sleep(.5)
                job_update(job['job_id'],stage='interrupted',error='执行进程已重启，原任务停止后可重试')
        if PG:
            from concurrent.futures import ThreadPoolExecutor
            workers=ThreadPoolExecutor(max_workers=3,thread_name_prefix='aero')
            futures={}
        while True:
            try:halt=stopping()
            except Exception:
                if not PG:raise
                time.sleep(4);continue
            if halt:
                if PG:workers.shutdown(wait=True)
                (DATA/'heartbeat').unlink(missing_ok=True)
                return
            (DATA/'heartbeat').touch()
            if PG:
                try:
                    from app.vehicles import resume_fit
                    for jid,future in list(futures.items()):
                        if not future.done():continue
                        try:future.result()
                        except Exception as error:
                            traceback.print_exc()
                            if get('job',jid)['stage'] not in END:
                                job_update(jid,stage='failed',error=str(error)[-500:])
                        futures.pop(jid)
                        lease.pop(jid,None)
                    if not futures and resume_fit():continue
                    if len(futures)>=3:
                        time.sleep(.8);continue
                    job=claim(owner)
                    if job:
                        jid=job['job_id']
                        futures[jid]=workers.submit(run_job,job)
                    elif futures:time.sleep(1)
                    else:
                        from app.campaign import dispatch
                        if not dispatch():time.sleep(1.6)
                except Exception:
                    traceback.print_exc();time.sleep(4)
                continue
            queued=sorted([j for j in all_of('job') if j['stage']=='queued'],key=lambda j:j['created'])
            if queued:
                run_job(queued[0])
            else:time.sleep(1.6)
if __name__=='__main__':main()
