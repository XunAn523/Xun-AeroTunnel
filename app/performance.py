"""Performance curves and explicit CFD batches. Estimates never enter the run catalog."""
from collections import defaultdict
from decimal import Decimal
from app import device, speed, fleet, ride, drag
from app.store import digest, normalize, sql, get, put, once, uid, now, res
import math

LOADS=('front_down_N','rear_down_N','drag_N','pitch_Nm')
EXTRA=('side_N','drag_wind_N','roll_Nm','yaw_Nm')
POWER=('fluid_W','electric_W')
FIELDS=(*LOADS,'Cd','CdA','Cd_wind','CdA_wind','down_N','balance_pct','drag_W',*POWER,*EXTRA)
MODES={'cfd':'CFD 实算','coefficient':'系数插值','linear':'载荷插值','square':'平方估算',
       'still':'静止解析值','missing':'缺少依据','proof':'独立试算'}
VERSION='performance-1'

def points(raw,maximum,limit):
    if not isinstance(raw,list) or not raw:raise ValueError('请指定车速')
    out=set()
    for v in raw:
        if type(v) not in (float,int) or not math.isfinite(v) or not 0<=v<=maximum or Decimal(str(v))*10!=int(round(v*10)):
            raise ValueError(f'车速为 0–{maximum} km/h，最多一位小数')
        out.add(round(v*10)/10)
    if len(out)>limit:raise ValueError(f'本次最多 {limit} 个车速')
    return sorted(out)

def metrics(data,v):
    front,rear=data['front_down_N'],data['rear_down_N']
    total=front+rear
    balance=100*front/total if total>=1 and min(front,rear)>=0 else None
    return dict(**{k:data.get(k) for k in (*LOADS,*POWER,*EXTRA)},down_N=total,balance_pct=balance,drag_W=data['drag_N']*v/3.6)

def anchor(v,tag,grp,values,warn=True,kind='cfd'):
    return dict(speed_kmh=v,source=tag,group=grp,values=metrics(values,v),warning=warn,kind=kind)

def sample(series,v,active=False,estimate=True):
    def make(kind,data,src):
        return dict(kind=kind,label=MODES[kind],values=data,source_ids=[x['source'] for x in src],
                    anchors=[x['speed_kmh'] for x in src],group=src[0]['group'] if src else None,
                    warning=kind not in ('cfd','still') or any(x['warning'] for x in src))
    exact=next((x for x in series if v==x['speed_kmh']),None)
    if exact:return make(exact['kind'],exact['values'],[exact])
    if not estimate:return make('missing',None,[])
    if not active and v==0:return make('still',metrics(dict.fromkeys(LOADS,0.),0),[])
    clusters=defaultdict(dict)
    for x in series:
        if x['kind']=='proof' or (not active and not x['speed_kmh']):continue
        clusters[x['group']].setdefault(x['speed_kmh'],x)
    spans=[]
    for bank in clusters.values():
        lo=max((u for u in bank if u<v),default=None)
        hi=min((u for u in bank if u>v),default=None)
        if lo is not None and hi is not None:spans.append((hi-lo,lo,hi,bank))
    if spans:
        size,l,h,bank=min(spans,key=lambda t:t[0])
        a,b=bank[l],bank[h];t=(v-l)/size
        data={}
        for k in (*LOADS,*POWER):
            x,y=a['values'][k],b['values'][k]
            if x is None or y is None:continue
            data[k]=x*(1-t)+y*t if active else ((x/l**2)*(1-t)+(y/h**2)*t)*v**2
        return make('linear' if active else 'coefficient',metrics(data,v),[a,b])
    if not active and clusters:
        x=min((r for b in clusters.values() for u,r in b.items()),key=lambda r:abs(v-r['speed_kmh']))
        return make('square',metrics({k:x['values'][k]*(v/x['speed_kmh'])**2 for k in LOADS},v),[x])
    return make('missing',None,[])

def passive(rows,parts):
    result=[]
    for r in rows:
        if r['parameters']!=parts or not r.get('source_sha256'):continue
        if r['profile_id']==speed.PROFILE_SPEED and not r['recipe']:continue
        grp=digest([r[k] for k in ('vehicle_id','source_sha256','profile_id','recipe','solver','backend',
                    'backend_hash','area_m2','density_kg_m3','wheelbase_m','yaw_deg','step_window')])
        item=anchor(r['speed_kmh'],r['run_id'],grp,r['values'],r['warning'] or bool(r['stability']['issues']))
        item.update(area_m2=r['area_m2'],density_kg_m3=r['density_kg_m3'])
        result.append(item)
    return result

def params(p):
    return {k:v for k,v in p.items() if k!='speed_kmh'}

def active_sources(vid,g,cfg):
    with sql() as c:
        rows=c.execute("""select j.id,j.payload->'device',j.payload->>'device_group',r.data->'values',
                          r.data->'fluid_W',r.data->'electric_W',r.data->>'geometry_sha',r.data->'pose',r.data->'equilibrium_ok'
                from job j join record r on r.kind='device_result' and r.id=j.id
                where j.vehicle_id=%s and j.state='completed' and j.payload ? 'device_key'
                order by j.updated_at desc""",(vid,)).fetchall()
    out=[]
    for tag,p,key,val,w,e,geo,pose,equilibrium in rows:
        if equilibrium is False or (p.get('ride') and not pose):continue
        if geo!=g['stl_sha256']['body'] or params(p)!=params(cfg) or device.group_key(vid,g,p)!=key:continue
        item=anchor(p['speed_kmh'],tag,VERSION+'-joint',dict(**val,fluid_W=w,electric_W=e))
        item['pose']=pose
        out.append(item)
    return out

def setup(vid,parts,disabled,reference,act,ref_state,conditions=None):
    cfg=normalize(parts)
    if set(disabled or [])-cfg.keys():raise ValueError('未知停用件')
    candidate={k:v for k,v in cfg.items() if k not in (disabled or [])}
    name,g=speed.car_spec(vid)
    rows=fleet.directory([vid])
    a={}
    if reference:
        found=next((r for r in rows if r['run_id']==reference),None)
        if not found:raise ValueError('参照算例不属于当前车型')
        a=found['parameters']
    if act is None:
        if ref_state!='stock':raise ValueError('被动方案不包含风机状态')
        if conditions is None:return name,g,rows,[a,candidate],None
    elif not isinstance(act,dict) or {'parts','layered','ride','road_only'}&act.keys():
        raise ValueError('请在 parts 和 conditions 中指定被动件与姿态')
    p=device.Setup.model_validate(act if act is not None else {'state':'stock'}).model_dump()
    if act is not None and p['speed_kmh']>200:raise ValueError('风道车速不超过 200 km/h')
    if ref_state not in device.STATES:raise ValueError('未知风机状态')
    if ref_state!='stock':
        if reference:raise ValueError('切换风机状态时保持相同的被动件')
        a=candidate
    joint=bool(a or candidate)
    configs=[dict(p,parts=v,layered=joint,state=s) for v,s in ((a,ref_state),(candidate,p['state']))]
    if conditions is not None:
        if not isinstance(conditions,dict) or 'candidate' not in conditions or conditions.keys()-{'reference','candidate'}:
            raise ValueError('conditions 需要 candidate，可选 reference')
        for c,key in zip(configs,['reference','candidate']):
            profile=ride.Ride.model_validate(conditions.get(key,conditions['candidate'])).model_dump()
            c.update(ride=profile,road_only=act is None,layered=True)
    return name,g,rows,[a,candidate],configs

def label(parts,p):
    base=res.label({'variant':{'parameters':parts}}) if parts else '原车'
    if p and p.get('ride'):
        q=p['ride'];wind=f"{q['crosswind_ms']:+g} m/s" if q['crosswind_ms'] else f"{q['yaw_deg']:+g}°"
        base+=f" · {q['height_mm']:+g} mm / {q['pitch_deg']:+g}° / 风 {wind}"
    return base if not p or p.get('road_only') else base+' · '+('无风道' if p['state']=='stock' else device.STATES[p['state']])

def curve(vid,speeds,parts,disabled=None,reference='',act=None,ref_state='stock',estimate=True,proof_id='',conditions=None):
    name,g,history,kits,configs=setup(vid,parts,disabled,reference,act,ref_state,conditions)
    if proof_id:
        if conditions is not None or act is not None or any(kits) or reference:raise ValueError('独立试算只可单独查看')
        item=get('device_evidence',proof_id)
        if item['vehicle_id']!=vid or item['geometry_sha']!=g['stl_sha256']['body']:raise ValueError('试算车型或几何不匹配')
        records=[item['results'][key] for key in ('off','both')]
        configs=[r['params'] for r in records]
        series=[[anchor(r['params']['speed_kmh'],proof_id,proof_id,dict(**r['values'],fluid_W=r['fluid_W'],
                  electric_W=r['electric_W']),True,'proof')] for r in records]
    elif configs:series=[active_sources(vid,g,c) for c in configs]
    else:series=[passive(history,k) for k in kits]
    target=points(speeds,200 if act is not None or proof_id else 240,320)
    labels=[label(k,configs[i] if configs else None) for i,k in enumerate(kits)]
    shape=None
    if conditions is not None:
        _,_,base_body=device.inputs(vid)
        shape=ride.silhouette(g,base_body)
    basis={item['source']:item for group in series for item in group}
    rows=[]
    for v in target:
        a,b=[sample(s,v,bool(configs),estimate and conditions is None) for s in series]
        if conditions is not None:
            for point,config,source in zip([a,b],configs,series):
                point['pose']=next((x['pose'] for x in source if x['speed_kmh']==v),None)
                if not point['pose']:
                    try:
                        if config.get('road_only') and v<20:raise ValueError('道路姿态工况从 20 km/h 开始')
                        st=ride.pose(config['ride'],v,g['wheelbase_m'])
                        st['preview_body_mm']=1000*min(st['h']-st['s']*x+st['c']*z for x,z,_ in shape)
                        point['pose']=st
                    except ValueError as exc:point['limit']=str(exc)
        for point in (a,b):
            values=point['values']
            if not values:continue
            src=basis.get(next(iter(point['source_ids']),''),{})
            area=src.get('area_m2',g['area_m2'])
            rho=src.get('density_kg_m3',1.2)
            st=point.get('pose')
            q=st['q_Pa'] if st else .5*rho*(v/3.6)**2
            if st and st['yaw_deg'] and values.get('drag_wind_N') is None:raise ValueError('偏航工况缺少风轴投影')
            point.update(area_m2=area,density_kg_m3=rho,q_Pa=q)
            values.update(drag.coefficients(values['drag_N'],q,area,values.get('drag_wind_N')))
        why='缺少同速依据' if not (a['values'] and b['values']) else '求解配置不同，仅并列' if a['group']!=b['group'] else ''
        delta=None if why else {k:b['values'][k]-a['values'][k] if None not in (a['values'][k],b['values'][k]) else None for k in FIELDS}
        rows.append(dict(speed_kmh=v,a=a,b=b,delta=delta,reason=why))
    return dict(version=VERSION,vehicle_id=vid,name=name,labels=labels,configs=configs,parts=kits,conditions=conditions,wheelbase_m=g['wheelbase_m'],
                rows=rows,outline=shape,available=[sorted(set(x['speed_kmh'] for x in s)) for s in series],
                engineering_release=False,training_eligible=False,submitted=False,proof_id=proof_id)

def options(vid):
    name,g=speed.car_spec(vid)
    runs=[];seen=set()
    for r in sorted(fleet.directory([vid]),key=lambda x:x['profile_id']==speed.PROFILE_SPEED):
        if not r['parameters'] or r['scheme_id'] in seen:continue
        seen.add(r['scheme_id'])
        runs.append(dict(id=r['run_id'],name=r['scheme'],parts=r['parameters'],referenceable=r['speed_kmh']==108 and r['profile_id']!=speed.PROFILE_SPEED))
    with sql() as c:
        proofs=[dict(id=i,name=t,speed_kmh=v) for i,t,v in c.execute("""select id,data->>'title',data#>'{results,both,params,speed_kmh}' from record where kind='device_evidence'
          and data->>'vehicle_id'=%s and data->>'geometry_sha'=%s""",(vid,g['stl_sha256']['body']))]
        batches=[data for data, in c.execute("""select data from record where kind='performance_batch'
                      and data->>'vehicle_id'=%s order by updated desc limit 100""",(vid,))]
    records=[dict(id=r['run_id'],speed_kmh=r['speed_kmh'],label=r['scheme'],parts=r['parameters']) for r in fleet.directory([vid])]
    return dict(vehicle_id=vid,name=name,runs=runs,records=records,proofs=proofs,batches=batches,wheelbase_m=g['wheelbase_m'],bounds=g['body_bounds_m'],wheels=g['wheels'])

def plan(vid,speeds,parts,disabled=None,reference='',act=None,ref_state='stock',backend='cpu',
         submit=False,key='',expected='',conditions=None):
    if submit and (not expected or not key):raise ValueError('提交前需要完整预检与请求标识')
    name,g,_,kits,configs=setup(vid,parts,disabled,reference,act,ref_state,conditions)
    target=points(speeds,200 if act is not None else 240,60)
    data=dict(vehicle_id=vid,speeds_kmh=target,parts=parts,disabled=list(disabled or []),
              reference=reference,device=act,ref_state=ref_state,backend=backend)
    if conditions is not None:data['conditions']=conditions
    fingerprint=[VERSION,data,g['stl_sha256'],kits]
    if not configs:
        preview=speed.plan(vid,target,parts,disabled or [],reference,backend=backend)
        token=digest(fingerprint+[preview['recipe'],preview['backend'],preview.get('backend_hash')])
        if submit and expected!=token:raise ValueError('配置或后端已改变，请重新预检')
        if submit:
            preview=speed.plan(vid,target,parts,disabled or [],reference,True,key,backend,expected_profile=preview)
        return dict(plan_id=token,vehicle_id=vid,counts=preview['counts'],total=preview['total'],
                    study_id=preview['study_id'] if submit else None,steps=1000,backend=preview['backend'],execution_text=preview['execution_text'],
                    speeds_kmh=target,submitted=submit,labels=[x['name'] for x in preview['series']])
    if backend!='cpu':raise ValueError('姿态与联合装配仅支持 CPU')
    unique=[]
    for p in configs:
        if p not in unique:unique.append(p)
    trials=[]
    for config in unique:
        if conditions is not None:
            checks=device.ride_checks(vid,config,target)
        else:
            check=device.preflight(vid,config)
            if not check['valid']:raise ValueError(' / '.join(check['issues']))
            checks=[check]*len(target)
        trials.append(checks)
    entries=[]
    for n,v in enumerate(target):
        for i,checks in enumerate(trials):
            item=checks[n]
            p=dict(item['params'],speed_kmh=v)
            group=device.group_key(vid,g,p)
            entries.append(dict(vehicle_id=vid,name=name,params=p,group=group,role=i,
                                pose=item.get('pose'),cells=item['cells'],wheelbase_m=g['wheelbase_m'],
                                device_key=digest([group,p['state']])))
    token=digest(fingerprint+[[e['device_key'] for e in entries]])
    if submit and expected!=token:raise ValueError('装配或工况变化，请重新预检')
    labels=[label(p['parts'],p) for p in unique]
    def build(c):
        counts=dict(new=0,cached=0,shared=0)
        pid=uid('perf') if submit else None
        ids=[e['device_key'] for e in entries]
        if submit:
            for dk in sorted(set(ids)):
                c.execute('select pg_advisory_xact_lock(hashtextextended(%s,0))',(dk,))
        existing={k:j for k,j in c.execute("""select dedupe_key,payload from job where dedupe_key=any(%s::text[])
                and state in ('queued','leased','running','completed')""",(ids,))}
        jobs=[]
        for e in entries:
            p=e['params'];old=existing.get(e['device_key'])
            status='new' if not old else 'cached' if old['stage']=='completed' else 'shared'
            counts[status]+=1
            j=device.enqueue(c,e,pid) if submit else old
            jobs.append(dict(speed_kmh=p['speed_kmh'],index=e['role'],status=status,pose=e.get('pose'),cells=e.get('cells'),
                             max_passes=ride.MAX_PASSES if (p.get('ride') or {}).get('mode')=='elastic' else 1,
                             job_id=j['job_id'] if j else None,stage=j['stage'] if j else None))
        out=dict(vehicle_id=vid,batch_id=pid,plan_id=token,steps=device.STEPS,backend='cpu',counts=counts,
                 speeds_kmh=target,labels=labels,total=len(entries),jobs=jobs,submitted=submit,
                 cells=[t[0]['cells'] for t in trials],max_solves=sum(x['max_passes'] for x in jobs if x['status']=='new'),
                 engineering_release=False,training_eligible=False)
        if submit:put('performance_batch',pid,dict(batch_id=pid,vehicle_id=vid,created=now(),config=data,labels=labels,jobs=jobs),c)
        return out
    if submit:return once(key,['joint',token],build)
    with sql() as c:return build(c)

def batch_detail(pid):
    with sql() as c:
        b=get('performance_batch',pid,c)
        ids=[p['job_id'] for p in b['jobs']]
        state={i:(s,n,t) for i,s,n,t in c.execute("select id,stage,step,payload->'total_steps' from job where id=any(%s::text[])",(ids,))}
    for p in b['jobs']:p['stage'],p['step'],p['total_steps']=state[p['job_id']]
    b['done']=sum(p['stage']=='completed' for p in b['jobs'])
    b['total']=len(b['jobs'])
    return b
