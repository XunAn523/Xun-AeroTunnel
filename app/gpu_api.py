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
def volume(tag:str,cached:bool=False):
    if not PG:raise HTTPException(404)
    from app import gpu_archive as arc
    row=checked(arc.published,tag)
    def field():
        try:return arc.read(row,True,existing=cached)
        except FileNotFoundError:raise ValueError('没有现成的流场缓存，已跳过读取') from None
    meta,raw=checked(field)
    info={k:meta[k] for k in ('dims','speed','run','bounds','version')}
    from app.speed import car_spec
    _,g=checked(car_spec,row['vehicle_id'])
    lo,hi=g['body_bounds_m']
    info.update(field_sha=meta['field_sha'],manifest=row['manifest'],vehicle_id=row['vehicle_id'],length_m=hi[0]-lo[0],body=[lo,hi],
                axles=[g['wheels'][k]['center_m'] for k in ('fl','rl')],
                wing=any(k.split('__')[0]=='rear_wing' for k in row['parameters']))
    if info['wing']:
        # Prefer verified, installed part coordinates over a roof-height estimate.
        import numpy as np
        from app.road_clearance import surfaces
        wings={k:v for k,v in row['parameters'].items() if k.split('__')[0]=='rear_wing'}
        pieces,missing=surfaces(dict(vehicle_id=row['vehicle_id'],assembly_id=row['assembly_id'],
                                     parts=wings,wings={}),np.empty((3,0)))
        if not missing:
            pts=np.vstack([piece[:,:3] for key,piece in pieces.items() if key!='body'])
            info['wing_bounds']=[pts.min(axis=0).tolist(),pts.max(axis=0).tolist()]
    return Response(gzip.compress(raw,compresslevel=2,mtime=0),media_type='application/octet-stream',
                    headers={'X-Field':json.dumps(info,separators=(',',':')),'Content-Encoding':'gzip'})

@router.get('/replay/{tag}')
def replay(tag:str):
    """Return a verified physical time sequence. No lazy generation or task writes."""
    if not PG:raise HTTPException(404)
    from app import gpu_archive as arc,transient
    row=checked(arc.published,tag)
    def load():
        try:
            base,_=arc.read(row,True,existing=True)
            return transient.read(row,base,compressed=True)
        except FileNotFoundError:raise ValueError('本算例没有瞬态回放缓存') from None
    _,packed=checked(load)
    return Response(packed,media_type='application/octet-stream',
                    headers={'Content-Encoding':'gzip','Cache-Control':'no-store'})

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

@router.post('/road-fit/{vehicle}')
async def road_fit(vehicle:str,request:Request):
    if not PG:raise HTTPException(404)
    from app.road_clearance import draft_response
    size=int(request.headers.get('content-length',0))
    if not 48<=size<=32*1024**2:raise HTTPException(413,'草稿网格超出限制')
    raw=await request.body()
    if len(raw)!=size:raise HTTPException(422,'草稿网格大小不匹配')
    return await asyncio.to_thread(checked,draft_response,vehicle,raw)

