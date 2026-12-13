"""Read-only comparison contract shared by the workbench, agent and engineering reviews."""
from app.store import sql
from math import isfinite
from app import convergence

RULE='review-2'
METRICS={'front_down_N':('前轴下压力','Cl(f)'), 'rear_down_N':('后轴下压力','Cl(r)'),
         'down_N':('整车下压力','Cl'),'drag_N':('风阻','Cd')}
CHECKS=('cells','checkMesh_fv','checkMesh_allGeometry','residual_pass','loads_pass','median_residuals','peak_nonorthogonality_deg','peak_skewness')

def attach(rows):
    by={r['run_id']:r for r in rows}
    if not by:return rows
    with sql() as c:
        for tag,diag in c.execute("select id,diagnostics from run where id=any(%s::text[])",(list(by),)):
            r=by[tag];r['checks']={k:diag.get(k) for k in CHECKS}
            r['source_sha256']=diag.get('source_sha256')
            r['windows']=[]
        for tag,ids in c.execute("select run_id,array_agg(id order by updated_at desc) from job where run_id=any(%s::text[]) and kind='solve' group by run_id",(list(by),)):
            by[tag]['job_ids']=ids
        for tag,second,n,nsteps,front,rear,down,drag in c.execute("""select run_id,step>950,count(*),count(distinct step) filter(where front_n is not null and rear_n is not null and lift_n is not null and drag_n is not null),
              avg(front_n),avg(rear_n),-avg(lift_n),avg(drag_n)
              from load_step where run_id=any(%s::text[]) and step between 901 and 1000
              group by 1,2 order by 2""",(list(by),)):
            values=dict(zip(METRICS,(front,rear,down,drag)))
            if n==nsteps==50 and all(x is not None and isfinite(x) for x in values.values()):
                by[tag]['windows'].append(values)
        history=convergence.series(c,by)
        for tag,r in by.items():
            r['stability']=convergence.evaluate(history[tag],r.get('wheelbase_m'))
    return rows

def reason(a,b):
    from app.fleet import incompatibility
    if a['vehicle_id']!=b['vehicle_id']:return '不同车型，仅并列显示'
    if not a.get('source_sha256') or a['source_sha256']!=b.get('source_sha256'):return '原车来源不一致或缺失'
    if a.get('dynamic_pressure_Pa')!=b.get('dynamic_pressure_Pa'):return '动压不同'
    return incompatibility(a,b)

def assess(a,b):
    from app.fleet import delta
    why=reason(a,b)
    out=dict(rule=RULE,reference=a['run_id'],candidate=b['run_id'],reason=why,delta=None,
             status='side_by_side' if why else 'trend_only',metrics={},notices=[],engineering_release=False,
             quality_warning=bool(a['warning'] or b['warning']),conclusion=why)
    out['sources']=[{k:r.get(k) for k in ('run_id','job_ids','manifest','source_sha256','quality','checks','profile_id')} for r in (a,b)]
    if why:return out
    d=out['delta']=delta(a,b)
    complete=all(len(r.get('windows',[]))==2 for r in (a,b))
    summary=[];notes=out['notices']
    for k,(label,test) in METRICS.items():
        passed=[(r['checks'].get('loads_pass') or {}).get(test) is True for r in (a,b)]
        parts=[w[k]-v[k] for v,w in zip(a['windows'],b['windows'])] if complete else []
        direction='缺少完整步段' if not complete else '该段未分出方向' if 0 in parts else '方向不稳定' if parts[0]*parts[1]<0 else '两段同向'
        if direction!='两段同向' and direction!=convergence.compare(a,b,k)['verdict']:
            notes.append(label+' '+direction+('（'+ ' / '.join(f'{v:+.2f}' for v in parts)+' N）' if parts else ''))
        if not all(passed):notes.append(label+'稳定性未通过（'+ '、'.join(x for x,p in zip('AB',passed) if not p)+'）')
        out['metrics'][k]=dict(label=label,delta=d[k],halves=parts,judgement=direction,loads_pass=passed,
            means=[[seg[k] for seg in r['windows']] for r in (a,b)] if complete else [[],[]],
            absolute=[r['values'][k] for r in (a,b)])
        trend=convergence.compare(a,b,k)
        out['metrics'][k]['trend']=trend
        if trend['verdict']!='窗口同向':
            notes.append(label+' '+trend['verdict']+'（末 50/100/200 步 '+ ' / '.join(f'{n:+.3f}' for n in trend['deltas'])+' N）')
        summary.append(f'{label} {d[k]:+.2f} N')
    for k,axle in [('front_down_N','前轴'),('rear_down_N','后轴')]:
        if b['values'][k]<0:summary.append(f"B {axle}净升力 {-b['values'][k]:.2f} N")
    out['conclusion']='B − A，'+'，'.join(summary)+'。'+('。'.join(notes)+'。' if notes else '')+'仅供趋势筛选。'
    return out

def read(reference,candidate):
    from app.fleet import directory
    if reference==candidate:raise ValueError('请选择两个不同算例')
    rows={r['run_id']:r for r in directory(run_ids=[reference,candidate])}
    if len(rows)!=2:raise ValueError('缺少完整且已发布的算例')
    a,b=rows[reference],rows[candidate]
    return dict(reference=a,candidate=b,diagnostic=assess(a,b))

def enrich(record):
    if record['reference']==record['candidate']:return record
    review=read(record['reference'],record['candidate'])['diagnostic']
    rec=dict(record,diagnostic=review)
    if review['reason']:
        rec['explanation']=review['reason']+'，原始数值不代表改装增益。'
        rec['descriptive_delta']=rec.get('delta')
    else:
        rec['explanation']=review['conclusion']+(' 存在质量警告。' if review['quality_warning'] else '')
        if rec.get('small_changes'):rec['explanation']+='部分变化未超出末段标准差或漂移。'
    return rec
