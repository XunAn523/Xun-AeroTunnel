"""Read-only production case directory. Training and estimates never enter this query."""
from collections import defaultdict
import math
from app.store import sql, digest, normalize, res, BASE, get, sha, decode
from app import speed

def directory(vehicle_ids=None, run_ids=None):
    # Preserve eligibility checks for legacy runs. Speed points have a different manifest.
    with sql() as c:
        rows=c.execute("""
            select r.id,r.vehicle_id,v.name,r.assembly_id,r.baseline_id,r.profile_id,r.solver,
                   r.speed_mps,r.yaw_deg,r.ref_area_m2,r.quality,r.first_step,r.last_step,
                   r.diagnostics->'variant',r.diagnostics->'condition',r.diagnostics->'wheelbase_m',
                   r.diagnostics->'density_kg_m3',r.diagnostics->'dynamic_pressure_Pa',
                   j.payload->>'speed_recipe',j.payload->>'backend',j.payload->>'backend_hash',
                   r.manifest_sha, avg(l.front_n),avg(l.rear_n),avg(l.drag_n),-avg(l.lift_n),
                   avg(l.cd),avg(l.cl),avg(l.pitch_nm)
            from run r join vehicle v on v.id=r.vehicle_id
            join load_step l on l.run_id=r.id and l.step between r.first_step and r.last_step
            left join job j on j.id=r.id
            where r.status='verified' and r.yaw_deg=0 and r.first_step=901 and r.last_step=1000
              and r.id in (select id from case_catalog)
              and (%s::text[] is null or r.vehicle_id=any(%s::text[]))
              and (%s::text[] is null or r.id=any(%s::text[]))
            group by r.id,v.name,j.id having count(*)=100 and count(distinct l.step)=100
            order by r.id<>%s,r.verified_at desc,r.id""",
            (vehicle_ids,vehicle_ids,run_ids,run_ids,BASE)).fetchall()
    result=[]
    for row in rows:
        (tag,vid,name,aid,base,profile,solver,v,yaw,area,quality,start,stop,variant,cond,wb,
         rho,q,recipe,backend,backend_hash,manifest,*values)=row
        parts=normalize((cond or {}).get('parts',(variant or {}).get('parameters',{})))
        if bool(parts)!=bool(aid):raise ValueError('装配证据与编号不符 '+tag)
        val=dict(zip(('front_down_N','rear_down_N','drag_N','down_N','Cd','Cl','pitch_Nm'),values))
        val['CdA']=val['Cd']*area
        val['power_W']=val['drag_N']*v
        if not all(math.isfinite(x) for x in val.values()) or not math.isclose(q,.5*(rho or 1.2)*v*v,rel_tol=1e-7):
            raise ValueError('无效载荷或动压 '+tag)
        title=res.label({'variant':{'parameters':parts}})
        result.append(dict(run_id=tag,vehicle_id=vid,vehicle=name,assembly_id=aid,baseline_id=base,
            scheme_id=digest([vid,parts])[:20] if parts else 'stock',parameters=parts,
            name=name+' · '+title,scheme=title,profile_id=profile,recipe=recipe,solver=solver,
            speed_mps=v,speed_kmh=round(v*3.6,1),yaw_deg=yaw,density_kg_m3=rho or 1.2,
            dynamic_pressure_Pa=q,area_m2=area,wheelbase_m=wb,step_window=[start,stop],steps=stop,
            backend=backend or 'cpu',backend_hash=backend_hash,manifest=manifest,
            quality=quality,warning=quality=='QUALITY_WARNING',values=val,down_N=val['down_N'],
            engineering_release=False))
    from app.diagnostics import attach
    return attach(result)

def incompatibility(a,b):
    for key in ('speed_kmh','yaw_deg','density_kg_m3','step_window','solver','backend','backend_hash'):
        if a[key]!=b[key]:return '工况不一致 · '+key
    if a['profile_id']==speed.PROFILE_SPEED or b['profile_id']==speed.PROFILE_SPEED:
        if not a['recipe'] or a['recipe']!=b['recipe']:return '变速求解配置不同或缺失'
    if a['vehicle_id']==b['vehicle_id']:
        if a['profile_id']!=b['profile_id'] or a['area_m2']!=b['area_m2'] or a['wheelbase_m']!=b['wheelbase_m']:
            return '计算设置或参考几何不同'
    return ''

def delta(a,b):
    return {k:x-a['values'][k] for k,x in b['values'].items()}

def compare(run_ids):
    from app.publication import require_evidence
    if not 2<=len(run_ids)<=16 or len(set(run_ids))!=len(run_ids):raise ValueError('请选择 2 至 16 个不同算例')
    by_id={r['run_id']:r for r in directory(run_ids=run_ids)}
    if len(by_id)!=len(run_ids):raise ValueError('算例未发布或缺少完整载荷')
    a=by_id[run_ids[0]]
    rows=[]
    for tag in run_ids:
        b=by_id[tag]
        reason=incompatibility(a,b)
        if reason and (a['vehicle_id']==b['vehicle_id'] or a['speed_kmh']!=b['speed_kmh']):raise ValueError(reason)
        from app.diagnostics import assess
        review=assess(a,b)
        rows.append(dict(b,reason=review['reason'],diagnostic=review,delta=review['delta'],
                         descriptive_delta=delta(a,b) if not reason and a['vehicle_id']!=b['vehicle_id'] else None,
                         comparison='side_by_side' if reason or (review['reason'] and a['vehicle_id']==b['vehicle_id']) else 'same_vehicle' if a['vehicle_id']==b['vehicle_id'] else 'cross_vehicle'))
    require_evidence(run_ids)
    return dict(rows=rows,reference=a['run_id'],speed_mps=a['speed_mps'],yaw_deg=a['yaw_deg'],
                step_window=a['step_window'],engineering_release=False)

def matrix(vehicle_ids=None,speeds_kmh=None,schemes=None,references=None,pins=None,preview_budget=False):
    with sql() as c:names=dict(c.execute('select id,name from vehicle order by created_at,id'))
    ids=list(names) if vehicle_ids is None else list(dict.fromkeys(vehicle_ids))
    if not ids or set(ids)-names.keys():raise ValueError('请选择已登记车型')
    refs=references or {}
    if (set(refs)|set(schemes or {}))-set(ids):raise ValueError('方案所属车型不在选择范围')
    rows=directory(ids)
    ticks=speed.ticks(speeds_kmh) if speeds_kmh is not None else sorted({round(r['speed_kmh']*10) for r in rows}|{1080})
    choices={v:{'stock':dict(scheme_id='stock',name='原车',parameters={})} for v in ids}
    spots=defaultdict(list)
    for r in rows:
        vid=r['vehicle_id'];key=r['scheme_id']
        choices[vid][key]=dict(scheme_id=key,name=r['scheme'],parameters=r['parameters'])
        spots[vid,key,round(r['speed_kmh']*10)].append(r)
    pinned=set(pins or [])
    if pinned-{r['run_id'] for r in rows}:raise ValueError('指定算例不可用')
    def point(vid,key,t):
        group=spots[vid,key,t]
        locked=[r for r in group if r['run_id'] in pinned]
        if len(locked)>1:raise ValueError('同一单元格只能指定一条记录')
        return next(iter(locked or group),None)
    series=[];cars=[];missing=0
    for vid in ids:
        ref=refs.get(vid,'stock')
        picked=list(dict.fromkeys((schemes or {}).get(vid,choices[vid])))
        if not picked or (set(picked)|{ref})-choices[vid].keys():raise ValueError('请检查该车型所选方案和参照')
        cars.append(dict(vehicle_id=vid,name=names[vid],schemes=list(choices[vid].values()),reference=ref))
        for key in picked:
            points=[]
            for t in ticks:
                a=point(vid,ref,t);b=point(vid,key,t)
                from app.diagnostics import assess
                diag=assess(a,b) if a and b else None
                reason='缺少算例' if not b else '缺少同速参照' if not a else diag['reason']
                missing+=int(not b)
                points.append(dict(speed_kmh=t/10,run=b,reference_id=a and a['run_id'],
                    alternatives=[r['run_id'] for r in spots[vid,key,t]],reason=reason,
                    diagnostic=diag if a!=b else None,delta=None if reason else delta(a,b)))
            series.append(dict(vehicle_id=vid,vehicle=names[vid],**choices[vid][key],reference=ref,points=points))
    plan=None
    if preview_budget:
        # Preview only gaps. Independent plans can share the same stock point.
        gaps=defaultdict(set)
        for s in series:
            for p in s['points']:
                if not p['run']:gaps[s['vehicle_id'],s['scheme_id']].add(p['speed_kmh'])
                if not p['reference_id']:gaps[s['vehicle_id'],s['reference']].add(p['speed_kmh'])
        unique={}
        for (vid,key),targets in gaps.items():
            preview=speed.plan(vid,sorted(targets),choices[vid][key]['parameters'],[],'',submit=False,backend='cpu')
            for x in preview['points']:
                cfg=preview['series'][x['index']]
                unique[vid,cfg['key'],x['kmh10']]=x['origin']
        plan=dict(backend='cpu',**{k:list(unique.values()).count(k) for k in ['new','shared','cached']},
                  total=len(unique),includes_stock=True,submitted=False)
    return dict(vehicles=cars,series=series,speeds_kmh=[k/10 for k in ticks],missing=missing,budget=plan,
                available=len(ticks)*len(series)-missing,source='verified CFD',engineering_release=False)

def verify_speed(tag,manifest):
    from app import objects
    path=res.path(tag)
    if sha(objects.cache(path/'checksums.json'))!=manifest:raise ValueError('变速清单校验失败')
    sums=decode(path/'checksums.json')
    for name,h in sums.items():
        if not name or '/' in name or '\\' in name or ':' in name or name in {'.','..'}:raise ValueError('清单文件名无效')
        res.checked(objects.cache(path/name),h)
    j=get('job',tag)
    if j.get('job_id')!=tag or j.get('run_id')!=tag or j.get('stage')!='completed':raise ValueError('缺少已完成的工况任务')
    m,_,rows=speed.inspect_evidence(j,decode(path/'condition.json'))
    db=res.summary(tag)
    if m!=db:raise ValueError('工况与发布记录不一致')
    with sql() as c:
        record=c.execute('select vehicle_id,profile_hash,speed_mps,ref_area_m2,assembly_id,baseline_id from run where id=%s',(tag,)).fetchone()
        if record[:5]!=(j['vehicle_id'],j['speed_key'],j['kmh10']/36,m['area_m2'],j['setup']['asset']):raise ValueError('工况标识或几何不符')
        if not c.execute("""select 1 from run where id=%s and vehicle_id=%s and speed_mps=%s and yaw_deg=0
            and assembly_id is null and status='verified'""",(record[5],record[0],record[2])).fetchone():raise ValueError('同速基线缺失')
        vals=speed.point_values(c,tag)['values']
        for k,n in vals.items():
            if not math.isclose(n,math.fsum(row[k] for row in rows[-100:])/100,abs_tol=1e-7):
                raise ValueError('数据库载荷不符 '+k)
    return dict(run_id=tag,manifest=sums['case.zip'],profile=j['speed_recipe'],cache_key=j['speed_key'],
                valid=True,engineering_release=False)

def answer(cars,speeds,text):
    from app.vehicles import matches_parameters
    import re
    wanted={k for k,expr in [('rear_wing','尾翼|单翼|后翼|翼展'),('front_canard','风刃|风刀'),('rear_diffuser','扩散')] if re.search(expr,text)}
    if '三件' in text:wanted={'rear_wing','front_canard','rear_diffuser'}
    data=matrix([c['vehicle_id'] for c in cars],speeds)
    lines=['独立风洞试算 · 零偏航 · 末 100 步均值 · 下压力向下为正。'];refs=[];seen={}
    for s in data['series']:
        if s['parameters'] and (set(s['parameters'])!=wanted or not matches_parameters(s['parameters'],text)):continue
        for p in s['points']:
            r=p['run']
            label=f"{s['vehicle']} · {s['name']} · {p['speed_kmh']:g} km/h"
            if not r:
                lines.append(label+' 缺少算例，未补算。');continue
            v=r['values'];tag=r['run_id']
            refs.append(dict(run_id=tag,title=label+' · '+tag,field='load_step'))
            lines.append(f"[{len(refs)}] {label} 前轴 {v['front_down_N']:+.2f} N，后轴 {v['rear_down_N']:+.2f} N，整车 {v['down_N']:+.2f} N，风阻 {v['drag_N']:.2f} N，Cd {v['Cd']:.5f}，CdA {v['CdA']:.5f} m²。"+('有质量警告。' if r['warning'] else ''))
            if s['parameters'] and p['delta']:
                d=p['delta']
                lines.append(f"相对同车同速原车，前轴 {d['front_down_N']:+.2f} N，后轴 {d['rear_down_N']:+.2f} N，风阻 {d['drag_N']:+.2f} N。")
            if incompatibility(seen.setdefault(p['speed_kmh'],r),r):
                lines.append('计算配置不同，仅并列显示。')
    if wanted:
        for car in cars:
            if not any(s['vehicle_id']==car['vehicle_id'] and set(s['parameters'])==wanted and matches_parameters(s['parameters'],text) for s in data['series']):
                lines.append(car['name']+' 缺少指定装配的记录。')
    return '\n'.join(lines),refs
