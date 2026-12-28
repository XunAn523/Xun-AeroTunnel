"""Imported vehicles use the shared revision and solver queue, with a per-vehicle baseline."""
from app.store import *
from app.tools import op

def verified_assembly_run(vid,aid,base):
    with sql() as c:
        row=c.execute("""select r.id from run r join vehicle_load l on r.id=l.id where vehicle_id=%s
                  and assembly_id=%s and baseline_id=%s order by verified_at desc limit 1""",(vid,aid,base)).fetchone()
    if row:
        from app.publication import require_evidence
        require_evidence([row[0]])
        return row[0]

def enqueue(aid,rid,mode,ref,key,force=False,reuse_only=False):
    if mode!='solve':raise ValueError('请选择预览装配或计算整车，导入车型暂不单独导出求解网格')
    assembly=get('assembly',aid);vid=assembly['vehicle_id']
    rid=rid or assembly['revision_id']
    rev=get('revision',rid)
    if rev.get('vehicle_id')!=vid or rev['assembly_id']!=aid:raise ValueError('STALE_ASSEMBLY')
    base=rev['baseline']
    ref=ref or base
    from app.publication import require_evidence
    if res.summary(ref).get('vehicle_id')!=vid:raise ValueError('装配必须与同车型原车或同车历史版本对比')
    require_evidence([base,ref])
    cached=None if force else verified_assembly_run(vid,aid,base)
    if reuse_only and not cached:raise ValueError('当前装配没有通过核验的同工况结果，未启动新求解。')
    if cached:comparison=res.compare(ref,cached)
    def submit(c):
        if stopping(c):raise ValueError('SERVICE_STOPPING')
        row=c.execute("""select payload from job where vehicle_id=%s and assembly_id=%s and compare_to=%s
            and state in ('queued','leased','running')""",(vid,aid,ref)).fetchone()
        if row and not reuse_only:return dict(row[0],deduplicated=True)
        if cached:
            prev=c.execute("""select payload from job where run_id=%s and compare_to=%s and state='completed'
                            order by updated_at desc limit 1""",(cached,ref)).fetchone()
            if prev:return dict(prev[0],cached=True,comparison_id=comparison['comparison_id'],conclusion=comparison['explanation'])
        jid=uid('flow')
        name=res.summary(base)['vehicle_name']+' · '+res.label({'variant':{'parameters':rev['active']}})
        j=dict(job_id=jid,vehicle_id=vid,name=name,stage='queued',created=now(),updated=now(),mode=mode,
               assembly_id=aid,revision_id=rid,baseline=base,compare_to=ref,step=0,run_id=None,cached=False,
               force_recompute=force)
        if cached:j.update(cached=True,stage='completed',run_id=cached,step=1000,comparison_id=comparison['comparison_id'],conclusion=comparison['explanation'])
        return put('job',jid,j,c)
    job=once(key,['fitted',vid,base,aid,rid,mode,ref,force]+(['cached'] if reuse_only else []),submit)
    # A client retry should see the originally scheduled job's current state.
    if job['stage'] not in END:
        return dict(job,**get('job',job['job_id']))
    return job

@op('按同一车型原车创建组合，完整 parts 替换装配，preview 只预览，reuse_only 仅用已核验结果。108 km/h 零偏航，自动给出同车型对比')
def configuration_apply(vehicle_id:str,parts:dict,disabled:list[str]|None=None,reference:str='',preview:bool=False,
                        idempotency_key:str='',force_recompute:bool=False,reuse_only:bool=False)->dict:
    from app.vehicles import vehicle_list
    if reuse_only and force_recompute:raise ValueError('仅复用与强制重算不能同时选择')
    v=next((i for i in vehicle_list()['items'] if i['vehicle_id']==vehicle_id),None)
    if not v:raise ValueError('车型不存在')
    base=v['baseline_id']
    if not base:raise ValueError('请先完成当前车型的原车基线计算')
    ref=reference or base
    if ref not in {r['run_id'] for r in v['runs']}:raise ValueError('请选择同车型参照')
    if set(disabled or [])-parts.keys():raise ValueError('待停用零件不在方案中')
    if vehicle_id!='cayman-987-2' and isinstance(parts.get('rear_diffuser'),dict) and {'entry_x_mm','exit_height_mm'}&parts['rear_diffuser'].keys():
        raise ValueError('自动定位扩散器时请设置 length_mm 和 angle_deg')
    cfg=normalize(parts)
    enabled={k:q for k,q in cfg.items() if k not in (disabled or [])}
    if imported_parts(enabled):
        from app.custom import ensure_all
        ensure_all(enabled)
    identity=[vehicle_id,base,cfg,sorted(set(disabled or [])),ref,preview,force_recompute]+(['cached'] if reuse_only else [])
    design_key='fit-'+digest(idempotency_key) if idempotency_key else ''
    if not enabled:
        if design_key:once(design_key,identity,lambda c:{'run_id':base})
        cmp=res.compare(ref,base) if ref!=base else None
        values=res.values(base)
        text=f"原车基线的总下压力 {values['down_N']:+.2f} N，阻力 {values['drag_N']:.2f} N。"
        return dict(vehicle_id=vehicle_id,stage='completed',run_id=base,baseline_id=base,cached=True,compare_to=ref,
                    values=values,delta=cmp['delta'] if cmp else {k:0.0 for k in values},
                    conclusion=cmp['explanation'] if cmp else text,comparison_id=cmp['comparison_id'] if cmp else None)
    def create(c):
        name=' + '.join(TEMPLATES[k]['name'] for k in enabled)
        # Keep repeated preview, part toggling and calculation on the same immutable revision.
        row=c.execute("""select data from record where kind='revision' and data->>'parent'=%s
            and data->'parts'=%s::jsonb and data->'disabled'=%s::jsonb and data->>'assembly_id'=%s
            order by updated desc limit 1""",(base,pack(cfg),pack(sorted(set(disabled or []))),
            fitted_id(vehicle_id,vsource,enabled,base) if vsource else assembly_id(enabled))).fetchone()
        return row[0] if row else revision(c,name,cfg,base,disabled)
    from app.vehicles import lookup
    vsource=lookup(vehicle_id)['geometry']['stl_sha256']['body'] if vehicle_id!='cayman-987-2' else None
    rev=once(design_key,identity,create)
    asm=prepare(rev['revision_id'])
    if preview:return dict(**asm,stage='preview',compare_to=ref,baseline_id=base)
    j=queue(asm['assembly_id'],rev['revision_id'],'solve',ref,idempotency_key,force_recompute,reuse_only)
    if j['stage']=='completed':
        cmp=res.compare(ref,j['run_id'])
        j=dict(j,conclusion=cmp['explanation'],values=cmp['B'],delta=cmp['delta'])
    return dict(j,revision_id=rev['revision_id'],baseline_id=base,vehicle_id=vehicle_id)
