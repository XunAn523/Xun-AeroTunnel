"""Read-only local diagnostics, separate from meshing and solve jobs."""
from fastapi import APIRouter,HTTPException,Request
from fastapi.responses import Response
from typing import Literal
import asyncio,json,gzip,logging
from app.infra import PG
router=APIRouter(prefix='/api/gpu')

def checked(fn,*args):
    if not PG:raise HTTPException(404)
    try:return fn(*args)
    except ValueError as e:raise HTTPException(422,str(e)[:250]) from None
    except Exception:
        logging.exception('GPU diagnostics failed')
        raise HTTPException(503,'场数据或计算组件不可用，请查看服务日志') from None

@router.get('/volume/{tag}')
def volume(tag:str):
    if not PG:raise HTTPException(404)
    from app import gpu_archive as arc
    meta,raw=checked(arc.read,checked(arc.published,tag),True)
    info={k:meta[k] for k in ('dims','speed','run','bounds','version')}
    return Response(gzip.compress(raw,compresslevel=2,mtime=0),media_type='application/octet-stream',
                    headers={'X-Field':json.dumps(info,separators=(',',':')),'Content-Encoding':'gzip'})

@router.post('/loads')
def loads(tags:list[str],backend:Literal['auto','cuda','cpu']='auto'):
    if not PG:raise HTTPException(404)
    from app.gpu_post import batch
    return checked(batch,tags,backend)

@router.post('/fit/{vehicle}')
async def fit(vehicle:str,request:Request,front:float=0,rear:float=0,zones:str='',backend:Literal['auto','cuda','cpu']='auto'):
    if not PG:raise HTTPException(404)
    from app.gpu_fit import check
    size=int(request.headers.get('content-length',0))
    if not 48<=size<=32*1024**2:raise HTTPException(413,'预览网格超出限制')
    raw=await request.body()
    return await asyncio.to_thread(checked,check,vehicle,raw,front,rear,backend,zones)
