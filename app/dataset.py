"""One row per validated CFD condition. Diagnostic warnings never enter the strict export."""
import csv,io,json,hashlib,math,time,zipfile,logging,asyncio
from collections import Counter
from app.spec import TEMPLATES,digest
TEMPLATES={k:v for k,v in TEMPLATES.items() if k!='custom_stl'}
from app.database import sql
from app.pgstore import get,put
from app import objects

VERSION='xa-tabular-v1'
TARGETS=('front_down_N','rear_down_N','drag_N','down_N','Cd','Cl','pitch_Nm')
SIGNALS=('front_n','rear_n','drag_n','lift_n','cd','cl','pitch_nm')
FIELDS=['run_id','vehicle_id','vehicle_name','assembly_id','model_sha','manifest_sha','profile_id',
        'profile_hash','backend','group_id','sample_id','split','quality','eligible','warnings',
        'step_begin','step_end','cells','speed_kmh','speed_mps','yaw_deg','area_m2','wheelbase_m','density_kg_m3']
FEATURES=['speed_mps','yaw_deg','area_m2','wheelbase_m','density_kg_m3']
for part,p in TEMPLATES.items():
    FEATURES.extend([part+'_enabled',*[part+'_'+k for k in p['fields']]])
COLUMNS=FIELDS+[k for k in FEATURES if k not in FIELDS]+['parts_json']+list(TARGETS)+[k+'_sd' for k in TARGETS]
QUERY="""select r.id,r.vehicle_id,v.name,r.assembly_id,a.params,r.profile_id,r.profile_hash,r.manifest_sha,
    r.quality,r.first_step,r.last_step,r.speed_mps,r.yaw_deg,r.ref_area_m2,r.diagnostics,
    s.n,s.complete,s.gap,"""+','.join('s.'+k+',s.sd_'+k for k in SIGNALS)+"""
    from run r join vehicle v on v.id=r.vehicle_id left join assembly a on a.id=r.assembly_id
    cross join lateral (select count(distinct step) n,count(*) filter(where
    front_n is not null and rear_n is not null and drag_n is not null and lift_n is not null
    and cd is not null and cl is not null and pitch_nm is not null) complete,
    max(abs(lift_n+front_n+rear_n)) gap,"""+','.join(
    'avg('+k+' order by step) '+k+',stddev_pop('+k+' order by step) sd_'+k for k in SIGNALS)+"""
    from load_step where run_id=r.id and step between r.first_step and r.last_step) s
    where r.status='verified' order by r.verified_at desc,r.id"""
def make_row(raw):
    (tag,vid,name,aid,params,profile,recipe,manifest,quality,first,last,speed,yaw,area,
     d,count,complete,gap,*values)=raw
    if (first,last,count,complete)!=(901,1000,100,100):raise ValueError('末百步不完整')
    if not all(math.isfinite(v) for v in [speed,yaw,area,gap,*values]) or gap>.01:raise ValueError('载荷异常')
    if not d.get('checkMesh_fv'):raise ValueError('网格未通过')
    model=d['source_sha256']
    cond=d.get('condition') or {}
    parts=params or {}
    if set(parts)-TEMPLATES.keys():raise ValueError('当前训练特征不包含自定义 STL')
    if bool(aid)!=bool(parts) or parts!=((d.get('variant') or {}).get('parameters') or {}) or cond.get('parts',parts)!=parts:
        raise ValueError('装配参数不符')
    if d.get('vehicle_id',vid)!=vid or len(model)!=64 or len(manifest)!=64:raise ValueError('来源不全')
    if not math.isclose(d['speed_mps'],speed) or not math.isclose(d['area_m2'],area) or not math.isclose(d.get('yaw_deg',yaw),yaw):
        raise ValueError('工况不符')
    if not all(math.isfinite(x) and x>0 for x in (area,speed,d['wheelbase_m'],d['density_kg_m3'])):raise ValueError('缺少尺度')
    reasons=[]
    if quality not in ('PASS','QUALITY_PASS','RELEASED','VERIFIED'):reasons.append(quality)
    if not d.get('residual_pass'):reasons.append('residual')
    if not d.get('checkMesh_allGeometry'):reasons.append('mesh_geometry')
    checks=d.get('loads_pass') or {}
    if not checks or not all(checks.values()):reasons.append('load_stability')
    if not d.get('engineering_release'):reasons.append('unreleased')
    # Never split a physical setup across speeds, backends, or duplicate executions.
    group=digest([model,parts])
    sample=digest([vid,group,speed,yaw,area,d['density_kg_m3']])
    row=dict(run_id=tag,vehicle_id=vid,vehicle_name=name,assembly_id=aid or '',model_sha=model,
        manifest_sha=manifest,profile_id=profile,profile_hash=recipe,backend=cond.get('backend','cpu'),
        group_id=group,sample_id=sample,quality=quality,eligible=int(not reasons),warnings='|'.join(reasons),
        step_begin=first,step_end=last,cells=d['cells'],speed_kmh=round(speed*3.6,6),speed_mps=speed,
        yaw_deg=yaw,area_m2=area,wheelbase_m=d['wheelbase_m'],density_kg_m3=d['density_kg_m3'],
        parts_json=json.dumps(parts,sort_keys=True,separators=(',',':'),allow_nan=False))
    for part,spec in TEMPLATES.items():
        row[part+'_enabled']=int(part in parts)
        # Leave missing legacy/default fields blank rather than inventing measurements.
        for k in spec['fields']:
            value=parts.get(part,{}).get(k,'')
            row[part+'_'+k]=int(value) if isinstance(value,bool) else value
    for i,key in enumerate(TARGETS):
        row[key]=values[2*i]*(-1 if key=='down_N' else 1)
        row[key+'_sd']=values[2*i+1]
        published=(d.get('stats') or {}).get(key,{}).get('mean')
        if published is not None and not math.isclose(row[key],published,abs_tol=.0001,rel_tol=.00001):
            raise ValueError('结果与报告不符')
    return row

def collect(raw):
    chosen={}; rejected={}
    for record in raw:
        try:r=make_row(record)
        except (KeyError,TypeError,ValueError,OverflowError) as e:
            rejected[record[0]]=str(e)[:100];continue
        k=r['sample_id']
        if k in chosen:
            if chosen[k]['eligible']>=r['eligible']:
                rejected[r['run_id']]='重复工况';continue
            rejected[chosen[k]['run_id']]='重复工况'
        chosen[k]=r
    return sorted(chosen.values(),key=lambda r:r['sample_id']),rejected

def partition(rows):
    result=[]
    groups=sorted({r['group_id'] for r in rows})
    # Reproducible for each fixed snapshot. No synthetic held-out examples.
    n=max(1,round(len(groups)*.15)) if len(groups)>=3 else 0
    index={g:'test' if i<n else 'validation' if i<2*n else 'train' for i,g in enumerate(groups)}
    for row in rows:result.append(dict(row,split=index[row['group_id']]))
    return result

def bundle(rows,version,mode,excluded):
    rows=partition(rows)
    text=io.StringIO(newline='')
    w=csv.DictWriter(text,fieldnames=COLUMNS,lineterminator='\n');w.writeheader()
    for row in rows:
        # Escape spreadsheet formula prefixes in free-text model names.
        name=row['vehicle_name']
        w.writerow(dict(row,vehicle_name="'"+name if name.lstrip().startswith(('=','+','-','@')) else name))
    data=text.getvalue().encode('utf-8-sig')
    manifest=dict(schema=VERSION,snapshot=version,mode=mode,count=len(rows),excluded=excluded,
        sha256=hashlib.sha256(data).hexdigest(),split=dict(Counter(r['split'] for r in rows)),
        vehicles=dict(Counter(r['vehicle_id'] for r in rows)),features=FEATURES,targets=list(TARGETS),
        group='model_sha + parts_json across speeds; keep group_id intact; split applies to this snapshot only',
        units='m, s, N, Nm, kg/m3, degrees. Downforce is positive toward the ground. Cd and Cl are dimensionless.',
        notes='One row is one 901–1000 mean. *_sd is population standard deviation. Blank = absent or not recorded. Include vehicle geometry/ID for conditioning. Never use targets, IDs, diagnostics or *_sd as predictive features.',
        warning='含未通过质量检查的研究样本，禁止用于正式训练。' if mode=='research' else '仅含全部检查合格且已放行的样本。')
    out=io.BytesIO()
    with zipfile.ZipFile(out,'w') as z:
        for name,payload in [('samples.csv',data),('manifest.json',json.dumps(manifest,sort_keys=True,ensure_ascii=False,indent=2).encode())]:
            z.writestr(zipfile.ZipInfo(name),payload,compress_type=zipfile.ZIP_DEFLATED)
    return out.getvalue(),manifest

def status():
    current=get('dataset','active',missing=True) or {}
    return {k:v for k,v in current.items() if k!='artifacts'}

def sync():
    with sql() as c:
        if c.execute("select 1 from job where kind in ('mesh','solve') and state in ('leased','running') limit 1").fetchone():return
        rows,excluded=collect(c.execute(QUERY).fetchall())
        prev=get('dataset','active',c,True) or {}
    version=digest([VERSION,COLUMNS,rows,excluded])[:24]
    if version==prev.get('version'):return
    strict=[r for r in rows if r['eligible']]
    state=dict(version=version,generated=time.time(),rows=len(rows),eligible=len(strict),warnings=len(rows)-len(strict),
        excluded=len(excluded),vehicles=dict(Counter(r['vehicle_id'] for r in rows)),artifacts={},exports={})
    for mode,items in [('strict',strict),('research',rows)]:
        omit=excluded if mode=='research' else {**excluded,**{r['run_id']:r['warnings'] for r in rows if not r['eligible']}}
        raw,meta=bundle(items,version,mode,omit)
        fname=f'xa-{version}-{mode}.zip'
        aid=objects.register(raw,'training',name=fname,key='local-data/v2/datasets/'+fname,meta=dict(version=version,mode=mode))
        state['artifacts'][mode]=aid
        state['exports'][mode]=dict(url=f'/api/dataset/{version}/{mode}',count=len(items),split=meta['split'],sha256=hashlib.sha256(raw).hexdigest())
    # A snapshot becomes visible only after both content-addressed uploads succeed.
    with sql(True) as c:
        put('dataset',version,state,c)
        put('dataset','active',state,c)
    return state

def download(version,mode):
    state=get('dataset',version,missing=True)
    if not state or mode not in ('strict','research') or state.get('version')!=version:raise ValueError('找不到此版本')
    raw=objects.read(state['artifacts'][mode])
    if hashlib.sha256(raw).hexdigest()!=state['exports'][mode]['sha256']:raise ValueError('导出校验失败')
    return raw

def table(version,mode):
    with zipfile.ZipFile(io.BytesIO(download(version,mode))) as z:
        data=z.read('samples.csv')
        schema=json.loads(z.read('manifest.json'))
    if (schema['sha256']!=hashlib.sha256(data).hexdigest() or schema['snapshot']!=version or schema['mode']!=mode):
        raise ValueError('数据集与清单不符')
    return {'manifest':schema,'csv':data.decode('utf-8-sig')}

async def loop():
    while True:
        try:await asyncio.to_thread(sync)
        except Exception:logging.exception('Dataset sync deferred')
        await asyncio.sleep(45)
