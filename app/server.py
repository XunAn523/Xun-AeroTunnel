"""Local-only HTTP, SSE and Streamable HTTP MCP adapters for the same operation catalog."""
from app.agent import *
from app import views,model
from contextlib import asynccontextmanager
from pathlib import Path
import secrets,asyncio,base64,inspect,sys
from fastapi import FastAPI,Request,HTTPException
from fastapi.responses import FileResponse,JSONResponse,StreamingResponse,HTMLResponse
from fastapi.staticfiles import StaticFiles
from mcp.server.fastmcp import FastMCP
import uvicorn
setup()
if PG:
    from app import history,knowledge,objects
    from app.database import pool
    from app.infra import MODE,conninfo
def secret(name):
    loc=DATA/name
    if not loc.exists():loc.write_text(secrets.token_urlsafe(36))
    return loc.read_text().strip()
KEY=secret('mcp.token')
SESSION=secret('workbench.token')
mcp=FastMCP('XunAeroTunnel',host='127.0.0.1',port=PORT,json_response=True,stateless_http=True)
for name,fn in OPS.items():
    mcp.add_tool(fn,name=name,description=fn.__doc__,structured_output=True)

@mcp.resource('aero://runs/{run_id}/summary')
def result_summary(run_id:str)->str:return pack(res.summary(run_id))
@mcp.resource('aero://runs/{run_id}/streamlines')
def result_tracks(run_id:str)->str:
    data=packed(run_id)
    return pack({'encoding':'base64, little endian float32, x y z speed','low':data['low'],'lines':data['lines']})
@mcp.resource('aero://comparisons/{comparison_id}/table')
def result_comparison(comparison_id:str)->str:return pack(comparison_get(comparison_id))

async def maintenance():
    import logging
    from app.backup import backup
    while True:
        await asyncio.sleep(1800)
        today=time.strftime('%Y%m%d')
        root=DATA/'v2/backups'
        if not any(time.strftime('%Y%m%d',time.localtime(p.stat().st_mtime))==today for p in root.glob('*/manifest.json')):
            try:await asyncio.to_thread(backup,root/('daily-'+time.strftime('%Y%m%d-%H%M%S')))
            except Exception:logging.exception('Daily backup failed')
async def index_completed():
    while True:
        try:items=await asyncio.to_thread(lambda:case_list('cayman-987-2')['items'])
        except Exception:
            await asyncio.sleep(4);continue
        for i in items:
            if i.get('profile_id')=='road-speed-v1':continue
            try:await asyncio.to_thread(link_case,i['run_id'])
            except Exception as e:event('index_error',i['run_id'],{'error':str(e)})
        await asyncio.sleep(15)
async def lifecycle():
    while True:
        try:halt=await asyncio.to_thread(stopping)
        except Exception:
            await asyncio.sleep(3);continue
        if halt:
            if 'runtime' in globals():runtime.should_exit=True
            return
        if model.process and time.monotonic()-model.last_use>600:
            await asyncio.to_thread(model.suspend)
        await asyncio.sleep(2)
async def supervise_worker():
    while True:
        with (DATA/'worker.log').open('ab') as logfile:
            child=subprocess.Popen([sys.executable,'-m','app.worker'],cwd=ROOT,stdin=subprocess.DEVNULL,
                   stdout=logfile,stderr=logfile,creationflags=0x8000000)
        while child.poll() is None:await asyncio.sleep(5)
        # A second launcher exits normally if another worker holds the same file lock.
        while (DATA/'heartbeat').exists() and time.time()-(DATA/'heartbeat').stat().st_mtime<40:await asyncio.sleep(8)
        await asyncio.sleep(5)
@asynccontextmanager
async def life(app):
    if PG:
        history.recover()
        knowledge.resume()
    async with mcp.session_manager.run():
        tasks=[asyncio.create_task(index_completed()),asyncio.create_task(lifecycle())]
        if PG and MODE=='live':
            from app import dataset
            tasks.extend([asyncio.create_task(maintenance()),asyncio.create_task(dataset.loop())])
        if os.environ.get('AERO_NO_WORKER')!='1':
            tasks.append(asyncio.create_task(supervise_worker()))
        yield
        for t in tasks:t.cancel()
        if pending_tasks:await asyncio.gather(*pending_tasks,return_exceptions=True)
        model.stop()
app=FastAPI(lifespan=life,docs_url=None,openapi_url=None,redoc_url=None)
from app.gpu_api import router as gpu_router
app.include_router(gpu_router)
@app.middleware('http')
async def protect(r:Request,nxt):
    if r.headers.get('host')!=f'127.0.0.1:{PORT}' or r.headers.get('origin',HOST)!=HOST:
        return JSONResponse({'error':'Invalid host or origin'},status_code=403)
    uri=r.url.path
    auth=secrets.compare_digest(r.headers.get('authorization','').encode(),('Bearer '+KEY).encode())
    if uri.startswith('/mcp') and not auth:return JSONResponse({'error':'MCP token required'},401)
    if not auth:
        navigation=uri=='/' and r.method=='GET' and r.headers.get('sec-fetch-mode')=='navigate'
        if not navigation and r.headers.get('sec-fetch-site','none') not in ('same-origin','none'):return JSONResponse({'error':'Local only'},403)
        if uri not in ('/','/health','/favicon.ico') and not secrets.compare_digest(r.cookies.get('xa','').encode(),SESSION.encode()):return JSONResponse({'error':'Open the local workbench first'},401)
    if int(r.headers.get('content-length',0))>(33554432 if uri.startswith('/api/gpu/fit/') else 10000000 if uri=='/api/ack' else 12582912 if uri=='/api/part-upload' else 104857600 if uri=='/api/vehicle-upload' else 52428800 if uri=='/api/upload' else 300000):return JSONResponse({'error':'Request too large'},413)
    response=await nxt(r)
    if uri=='/':response.set_cookie('xa',SESSION,httponly=True,samesite='strict',path='/')
    response.headers.update({'X-Content-Type-Options':'nosniff','X-Frame-Options':'SAMEORIGIN','Referrer-Policy':'no-referrer','Cache-Control':'no-cache'})
    return response
@app.get('/')
def home():return FileResponse(ROOT/'viewer/workbench.html')
@app.get('/health')
def health():
    if PG:
        with sql() as c:c.execute('select 1')
    return {'api':2 if PG else 1,'environment':MODE if PG else 'off','capabilities':list(OPS),'external':bool(os.getenv('AERO_LLM_URL','').startswith('https://') and os.getenv('AERO_MODEL_NAME')),'storage':objects.ready() if PG else False,'project':'XunAeroTunnel','version':VERSION,'mcp':len(OPS),'chat_bridge':PG,'model':model.available(),'worker':os.getenv('AERO_NO_WORKER')!='1' and (DATA/'heartbeat').exists() and time.time()-(DATA/'heartbeat').stat().st_mtime<40}
@app.get('/favicon.ico')
def icon():return HTMLResponse('',status_code=204)
@app.get('/api/compute')
def compute_status(vehicle_id:str=''):
    from app.schedule import monitor
    return monitor(vehicle_id)

@app.get('/api/training/{version}')
def training_download(version:str):
    if not PG or not re.fullmatch('[0-9a-f]{24}',version):raise HTTPException(404)
    from app.campaign import export
    from fastapi.responses import Response
    try:data=export(version)
    except ValueError:raise HTTPException(404)
    return Response(data,media_type='application/zip',headers={'Content-Disposition':f'attachment; filename="p6-{version}.zip"'})

@app.get('/api/dataset')
def dataset_status():
    if not PG:raise HTTPException(404)
    from app.dataset import status
    return status()

@app.get('/api/dataset/{version}/{mode}/table')
def dataset_table(version:str,mode:str):
    if not PG or not re.fullmatch('[0-9a-f]{24}',version) or mode not in ('strict','research'):raise HTTPException(404)
    from app.dataset import table
    try:return table(version,mode)
    except ValueError:raise HTTPException(404)

@app.get('/api/dataset/{version}/{mode}')
def dataset_file(version:str,mode:str):
    if not PG or not re.fullmatch('[0-9a-f]{24}',version) or mode not in ('strict','research'):raise HTTPException(404)
    from app.dataset import download
    from fastapi.responses import Response
    try:content=download(version,mode)
    except ValueError:raise HTTPException(404)
    return Response(content,media_type='application/zip',headers={'Content-Disposition':f'attachment; filename="xa-{version}-{mode}.zip"'})

@app.get('/api/agent/status')
def agent_status(fresh:bool=False):
    if not PG:raise HTTPException(404)
    from app import codex_runtime
    return dict(codex=codex_runtime.status(fresh),local=model.available())

@app.get('/api/agent/tools')
async def agent_tools():
    if not PG:raise HTTPException(404)
    from app.chat_tools import discover,catalog
    async with client() as session:return catalog(await discover(session))

@app.get('/ui/{name}')
def asset(name:str):
    if name not in ('road-lab.js','road-dock.js','gpu-regions.js','gpu-panel.js','gpu-panel.css','workbench-shell.js','workbench-shell.css','workbench-session.js','efficiency.js','efficiency.css','regions.js','regions.css','region-view.js','drag.js','drag.css','ride.js','ride.css','performance.js','performance.css','device.js','device.css','appearance.css','appearance.js','review.js','garage.js','review.css','engineering.js','engineering.css','custom.js','center.js','fleet.js','fleet.css','compute.js','compute.css','agent-tools.js','agent-tools.css','speed.js','speed.css','studio.js','studio.css','app.js','preview.js','scene.html','scene.js','agent.css','agent.js','vehicles.js','vehicles.css'):raise HTTPException(404)
    f=ROOT/'viewer'/('build' if name in ('app.js','preview.js') else '')/name
    return FileResponse(f)
@app.get('/api/region-field/{field_id}')
def region_file(field_id:str,vertical:bool=False):
    from app.regions import binary
    from fastapi.responses import Response
    if not PG:raise HTTPException(404)
    try:raw=binary(field_id,vertical=vertical)
    except ValueError:raise HTTPException(404)
    return Response(raw,media_type='application/octet-stream',
        headers={'Content-Encoding':'gzip','Cache-Control':'private, max-age=86400, immutable'})

@app.get('/api/pressure')
def pressure(reference:str,candidate:str,backend:str='auto'):
    from app.engineering import report
    if not PG:raise HTTPException(404)
    try:return report(reference,candidate,True,backend)
    except ValueError as e:return JSONResponse({'error':str(e)},422)
@app.get('/data/{tag}')
def scene(tag:str):return JSONResponse(packed(tag))
@app.get('/assembly/{aid}/{name}')
def stl(aid:str,name:str):
    if not re.fullmatch('asm-[a-f0-9]{16}',aid) or (not (name.endswith('.stl') and template_key(name[:-4]) in TEMPLATES) and name not in ['body.stl','fl.stl','fr.stl','rl.stl','rr.stl','geometry.json','wall.json','checks.json',*[k+'.stl' for k in TEMPLATES]]):raise HTTPException(404)
    f=ASSEMBLIES/aid/name
    if PG:
        try:f=objects.cache(f)
        except ValueError:raise HTTPException(404)
    if not f.is_file():raise HTTPException(404)
    return FileResponse(f)
@app.get('/engineering-file/{aid}')
def engineering_file(aid:str):
    from urllib.parse import quote
    if not PG:raise HTTPException(404)
    _,name,kind,_=objects.info(aid)
    if kind!='engineering_report':raise HTTPException(404)
    return Response(objects.read(aid),media_type='application/octet-stream',headers={'Content-Disposition':"attachment; filename*=UTF-8''"+quote(name)})
@app.get('/artifact/{tag}/{name}')
def artifact(tag:str,name:str):
    try:artifact_get(name,tag)
    except ValueError:raise HTTPException(404)
    return FileResponse(objects.cache(res.path(tag)/name) if PG else res.path(tag)/name,filename=name if name.endswith(('.csv','.zip')) else None)
@app.get('/comparison/{cid}/{file}')
def comp(cid:str,file:str):
    if file not in ('compare.json','report.html','loads.csv'):raise HTTPException(404)
    return FileResponse(objects.cache(comp_path(cid)/file) if PG else comp_path(cid)/file,filename=file if file.endswith('.csv') else None)
@app.get('/capture/{name}')
def captured(name:str):
    if not re.fullmatch(r'vc-[a-f0-9]{14}\.png',name):raise HTTPException(404)
    path=DATA/'captures'/name
    return FileResponse(objects.cache(path) if PG else path)
@app.get('/wall/{job_id}')
def rawmesh(job_id:str):
    j=job_get(job_id)
    if j['stage']!='mesh_ready':raise HTTPException(404)
    path=DATA/'mesh'/j['run_id']/'wall.json'
    return FileResponse(objects.cache(path) if PG else path)
@app.post('/api/tool/{name}')
async def command(name:str,args:dict):
    if name not in OPS:raise HTTPException(404)
    try:return await OPS[name](**args)
    except Exception as e:
        conflict=str(e).startswith(('STALE_','TURN_BUSY','IDEMPOTENCY_CONFLICT'))
        return JSONResponse({'error':str(e)[:520] if isinstance(e,ValueError) else '服务暂不可用，请检查服务日志'},409 if conflict else 503 if '存储服务' in str(e) else 422)
@app.get('/api/workbench/{chat_id}')
def workspace_state(chat_id:str):
    if not PG:raise HTTPException(404)
    from app.store import get
    return get('workbench_state',chat_id,missing=True) or {}

@app.put('/api/workbench/{chat_id}')
def save_workspace_state(chat_id:str,state:dict):
    if not PG:raise HTTPException(404)
    from app.store import get,put,sql
    import json,math
    allowed={'active','ref','tool','view','draft','disabled','selected','camera','layers','mode','split',
             'rig','conditions','zone','data','job','revision','version','stamp','vehicle','partsState','assemblyRef'}
    try:
        if set(state)-allowed or not isinstance(state.get('draft'),dict) or len(json.dumps(state,allow_nan=False))>120000:
            raise ValueError()
        if not isinstance(state.get('stamp'),int) or not 0<state['stamp']<2**53:raise ValueError()
    except (ValueError,TypeError):raise HTTPException(422,'Invalid workspace')
    with sql(True) as c:
        row=c.execute('select lock_version from conversation where id=%s for update',(chat_id,)).fetchone()
        if not row:raise HTTPException(404)
        old=get('workbench_state',chat_id,c,missing=True) or {}
        if old.get('stamp',0)>state['stamp']:raise HTTPException(409,'Newer workspace exists')
        put('workbench_state',chat_id,state,c)
    return {'saved':True}

@app.get('/api/chats')
def list_chats():
    if PG:return history.conversation_list()
    return {'items':[dict(id=c['conversation_id'],title=c['messages'][0]['text']) for c in all_of('conversation') if c['messages']]}
@app.post('/api/session')
def set_view(data:dict):
    vid=data.get('view_id','')
    if not re.fullmatch(r'view-[a-zA-Z0-9-]{6,60}',vid):raise HTTPException(400)
    put('view',vid,{**data,'ts':now()})
    return {'ok':True}
@app.post('/api/ack')
def ack(data:dict):
    cid=data['id'];cmd=get('viewCommand',cid)
    if cmd['view_id']!=data['view_id']:raise HTTPException(400)
    if 'image' in data:
        b=base64.b64decode(data.pop('image').split(',')[-1],validate=True)
        if not b.startswith(b'\x89PNG\r\n\x1a\n'):raise HTTPException(400)
        target=DATA/'captures';target.mkdir(exist_ok=True)
        (target/(cid+'.png')).write_bytes(b)
        data['url']='/capture/'+cid+'.png'
        if PG:data['artifact_id']=objects.register(target/(cid+'.png'),'capture')
    return put('ack',cid,data)
@app.post('/api/review-capture')
def review_capture(data:dict):
    from app.projects import capture
    if not PG:raise HTTPException(404)
    try:return capture(data.get('image'))
    except ValueError as exc:return JSONResponse({'error':str(exc)},422)

@app.post('/api/part-upload')
async def upload_part(request:Request,name:str):
    from app.custom import register
    if not PG:raise HTTPException(404)
    raw=bytearray()
    async for b in request.stream():
        if len(raw)+len(b)>12582912:return JSONResponse({'error':'零件超过 12 MiB'},413)
        raw.extend(b)
    try:return await asyncio.to_thread(register,bytes(raw),name)
    except ValueError as exc:return JSONResponse({'error':str(exc)},422)

@app.post('/api/part-preview')
def part_preview(vehicle_id:str,parts:dict):
    from app.custom import preview
    if not PG:raise HTTPException(404)
    try:return preview(vehicle_id,parts)
    except ValueError as exc:return JSONResponse({'error':str(exc)},422)

@app.post('/api/vehicle-upload')
async def vehicle_upload(request:Request,name:str):
    if not PG or not name or len(name)>135 or Path(name).name!=name or Path(name).suffix.lower() not in ('.glb','.obj','.stl'):
        raise HTTPException(400,'请选择单文件 GLB、OBJ 或 STL')
    raw=bytearray()
    async for b in request.stream():
        if len(raw)+len(b)>104857600:raise HTTPException(413,'模型超过 100 MiB')
        raw.extend(b)
    if len(raw)<84:raise HTTPException(400,'模型文件不完整')
    return {'artifact_id':await asyncio.to_thread(objects.register,bytes(raw),'vehicle_upload',name)}
@app.post('/api/upload')
async def upload_file(request:Request,name:str):
    if not PG or not name or len(name)>135 or Path(name).name!=name or Path(name).suffix.lower() not in ('.pdf','.md','.markdown'):raise HTTPException(400,'仅支持 PDF 和 Markdown')
    raw=bytearray()
    async for b in request.stream():
        if len(raw)+len(b)>52428800:raise HTTPException(413)
        raw.extend(b)
    if not raw or (name.lower().endswith('.pdf') and not raw.startswith(b'%PDF-')):raise HTTPException(400,'文件格式不符')
    if not name.lower().endswith('.pdf'):
        try:raw.decode('utf-8-sig')
        except UnicodeError:raise HTTPException(400,'Markdown 需采用 UTF-8 编码')
    return {'artifact_id':await asyncio.to_thread(objects.register,bytes(raw),'upload',name)}
@app.get('/api/source/{vid}')
def source_file(vid:str):
    if not PG:raise HTTPException(404)
    with sql() as c:r=c.execute('select raw_artifact from document_version where id=%s',(vid,)).fetchone()
    if not r:raise HTTPException(404)
    aid=r[0];name=objects.info(aid)[1]
    from urllib.parse import quote
    from fastapi.responses import Response
    return Response(objects.read(aid),media_type='application/octet-stream',headers={'Content-Disposition':"attachment; filename*=UTF-8''"+quote(name)})
async def pgstream(request,view_id):
    import psycopg
    idx=int(request.headers.get('last-event-id') or 0)
    connected=False
    while not await request.is_disconnected():
        try:
            async with await psycopg.AsyncConnection.connect(conninfo(),autocommit=True) as db:
                await db.execute('listen aero_events')
                if not connected and not idx:idx=(await (await db.execute("select event_seq from project")).fetchone())[0]
                connected=True
                yield ': connected\n\n'
                while not await request.is_disconnected():
                    changes=await (await db.execute("select seq,kind,target_id,payload from event where seq>%s order by seq limit 128",(idx,))).fetchall()
                    for n,k,key,obj in changes:
                        idx=n
                        if k=='viewCommand':
                            obj=get('viewCommand',key)
                            if obj['view_id']!=view_id or obj['ts']<now()-9:continue
                        elif k not in ('job','design','conversation','import','folder','turn.accepted','turn.progress','turn.completed','source.ready','source.failed','source.retired'):continue
                        yield f'id: {n}\nevent: {k}\ndata: {pack(obj)}\n\n'
                    if len(changes)==128:continue
                    async for _ in db.notifies(timeout=8,stop_after=1):break
                    else:yield ': heartbeat\n\n'
        except psycopg.Error:await asyncio.sleep(2)
@app.get('/api/events')
async def events(request:Request,view_id:str):
    if PG:return StreamingResponse(pgstream(request,view_id),media_type="text/event-stream")
    with sql() as c:
        idx=int(request.headers.get('last-event-id') or c.execute('select ifnull(max(seq),0) from events').fetchone()[0])
    async def push():
        nonlocal idx
        beat=0
        yield ': connected\n\n'
        while not await request.is_disconnected() and not stopping():
            with sql() as c:
                changes=c.execute('select seq,kind,target,data from events where seq>? order by seq limit 128',(idx,)).fetchall()
                for n,k,key,value in changes:
                    idx=n
                    if k=='viewCommand':
                        obj=get('viewCommand',key,c)
                        if obj['view_id']!=view_id or obj['ts']<now()-9:continue
                    elif k in ('job','design','conversation','import'):obj=json.loads(value)
                    else:continue
                    yield f'id: {n}\nevent: {k}\ndata: {pack(obj)}\n\n'
            beat+=1
            if beat%35==0:yield ': heartbeat\n\n'
            await asyncio.sleep(.27)
    return StreamingResponse(push(),media_type='text/event-stream')
app.mount('/',mcp.streamable_http_app())
if __name__=='__main__':
    if PG:
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
        hold=subprocess.Popen(['wsl.exe','-d','AeroUbuntu','-u','aero','--exec','cat'],stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=0x8000000)
    runtime=uvicorn.Server(uvicorn.Config(app,host='127.0.0.1',port=PORT,access_log=False,log_level='warning',timeout_graceful_shutdown=8))
    try:asyncio.run(runtime.serve())
    finally:
        if PG:hold.stdin.close()
