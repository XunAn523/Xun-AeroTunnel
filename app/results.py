"""Recompute report numbers from archived, dimensional load rows. No model estimates."""
from app.spec import *
from app.infra import PG
import csv,io,re,statistics,zipfile,functools,base64,struct,html,os
from array import array
from pathlib import Path
FILTER=re.compile(r'cayman-[a-z0-9_]{8}')
FIELDS={'down_N':'总下压力 / N','front_down_N':'前轴增载 / N','rear_down_N':'后轴增载 / N','drag_N':'阻力 / N','Cd':'Cd','Cl':'Cl','pitch_Nm':'俯仰力矩 / N·m'}
FIXED=['0/'+k for k in ['U','p','k','omega','nut']]+['system/'+k for k in ['controlDict','fvSchemes','fvSolution','blockMeshDict','snappyHexMeshDict','meshQualityDict','streamLines','decomposeParDict']]+['constant/transportProperties','constant/turbulenceProperties']
def imported(tag):
    return isinstance(tag,str) and bool(re.fullmatch('flow-[a-z0-9-]{6,40}',tag))
def vehicle_label(m):
    if m.get('vehicle_name'):return m['vehicle_name']+' · '+label(m)
    return 'Cayman S · '+label(m)
def path(tag):
    if imported(tag):return DATA/'vehicle-runs'/tag/'result'
    if not isinstance(tag,str) or not FILTER.fullmatch(tag):raise ValueError('INVALID_RUN_ID')
    return RESULTS/tag
def summary(tag,allow_pending=False):
    if imported(tag) and PG and not allow_pending:
        from app.database import sql
        with sql() as c:r=c.execute("select diagnostics from run where id=%s and id in (select id from case_catalog)",(tag,)).fetchone()
        if not r:raise ValueError('车辆算例尚未发布')
        return r[0]
    p=path(tag)
    if not (p/'checksums.json').is_file():raise ValueError('RUN_NOT_COMPLETE')
    m=decode(p/'summary.json')
    if imported(tag):return m
    if tag!=BASE and m.get('variant',{}).get('baseline')!=BASE:raise ValueError('INCOMPARABLE_RUNS 底盘或车型不一致')
    if tag!=BASE and not allow_pending:
        record=DATA/'verified'/(tag+'.json')
        if not record.is_file() or decode(record).get('manifest')!=sha(p/'checksums.json'):raise ValueError('PENDING_VERIFICATION 归档尚未通过核验')
        checked(p/'summary.json',decode(p/'checksums.json')['summary.json'])
    return m
def label(m):
    return ' + '.join(TEMPLATES[k]['name'] for k in m.get('variant',{}).get('parameters',{})) or '原车'
def runs():
    items=[]
    for file in sorted(RESULTS.glob('cayman-*/checksums.json'),key=lambda p:p.stat().st_mtime):
        tag=file.parent.name
        try:m=summary(tag)
        except (OSError,ValueError):continue
        items.append(dict(run_id=tag,name=label(m),assembly_id=m.get('variant',{}).get('assembly_id'),
                parameters=m.get('variant',{}).get('parameters',{}),steps=m['step_window'][-1]))
    return sorted(items,key=lambda a:a['run_id']!=BASE)
@functools.lru_cache(24)
def verify_hash(p,mtime,length,expected):
    if sha(p)!=expected:raise ValueError('CHECKSUM_MISMATCH '+p.name)
    return True
def checked(p,h):
    s=p.stat()
    return verify_hash(p,s.st_mtime_ns,s.st_size,h)
def verify(tag,full=False,allow_pending=False):
    if imported(tag):
        from app.vehicles import verify_run
        return verify_run(tag,full,allow_pending)
    m=summary(tag,allow_pending);p=path(tag);sums=decode(p/'checksums.json')
    if tag==BASE and sums['case.zip']!=decode(ROOT/'underbody-archive.json')[BASE]:raise ValueError('BASELINE_HASH')
    for k in (sums if full else ['summary.json','iterations.csv','case.zip']):
        if Path(k).name!=k:raise ValueError('INVALID_MANIFEST')
        checked(p/k,sums[k])
    with zipfile.ZipFile(p/'case.zip') as z:
        g=json.loads(z.read('cayman/geometry.json'))
        files={k:hashlib.sha256(z.read('cayman/'+k)).hexdigest() for k in FIXED}
        if full and z.testzip():raise ValueError('CORRUPT_ZIP')
        if not m['checkMesh_fv'] or m['step_window']!=[901,1000] or m['case']!=tag or m['area_m2']!=1.992355 or m['wheelbase_m']!=2.415 or m['speed_mps']!=30 or m['dynamic_pressure_Pa']!=540:raise ValueError('INCOMPARABLE_RUNS 配置不匹配')
        if g.get('variant')!=m.get('variant'):raise ValueError('GEOMETRY_MISMATCH')
        if tag!=BASE:
            v=g['variant']
            if v['original_body']!=BODY or v['assembly_id']!=assembly_id(v['parameters']) or not set(v['parameters']).issubset(m['part_checks']):raise ValueError('PART_UNRESOLVED or stale template')
            if g['stl_sha256']['body']==BODY:raise ValueError('BASE_GEOMETRY_REUSED')
        elif g['stl_sha256']['body']!=BODY:raise ValueError('BASELINE_HASH')
        files.update({k:v for k,v in g['stl_sha256'].items() if k!='body'})
        for key in ['1000/U','1000/p','constant/polyMesh/faces','postProcessing/loads/0/force.dat']:
            if not z.getinfo('cayman/'+key).file_size:raise ValueError('MISSING_FIELDS')
    key=digest([VERSION,PROFILE,'v2412',g['stl_sha256'],files,m.get('variant',{}).get('assembly_id'),m.get('step_window')])
    return {'run_id':tag,'manifest':sums['case.zip'],'profile':digest(files),'cache_key':key,'valid':True,'engineering_release':False}
def rows(tag):
    m=summary(tag,True) if imported(tag) else {}
    wb=m.get('wheelbase_m',2.415)
    area=m.get('area_m2',1.992355)
    q=m.get('dynamic_pressure_Pa',540.)
    with (path(tag)/'iterations.csv').open(encoding='utf-8-sig') as f:
        for r in csv.DictReader(f):
            rec={k:float(r[k]) for k in ['Time','lift_N','front_down_N','rear_down_N','drag_N','Cd','Cl','pitch_Nm','res_p']}
            rec['down_N']=-rec['lift_N']
            if not all(math.isfinite(v) for v in rec.values()) or abs(rec['down_N']-rec['front_down_N']-rec['rear_down_N'])>1e-6 or abs(rec['front_down_N']-rec['down_N']/2+rec['pitch_Nm']/wb)>1e-6:raise ValueError('LOAD_BALANCE')
            if abs(rec['drag_N']-rec['Cd']*q*area)>1e-6 or abs(rec['lift_N']-rec['Cl']*q*area)>1e-6:raise ValueError('COEFFICIENT_MISMATCH')
            yield rec
def values(tag):
    if PG and os.getenv('AERO_SCIENCE')!='1':
        from app.publication import metrics
        return metrics(tag)
    d=list(rows(tag))
    if len(d)!=1000 or any(i!=r['Time'] for i,r in enumerate(d,1)):raise ValueError('RUN_INCOMPLETE')
    return {k:statistics.fmean(r[k] for r in d[-100:]) for k in FIELDS}
def quality(tag):
    m=summary(tag)
    return {k:m[k] for k in ['cells','loads_pass','residual_pass','median_residuals','checkMesh_fv','checkMesh_allGeometry','max_flux_error_100','engineering_release','face_plane_diagnostic','step_window','stats','area_m2','mesh_clearance_m']}
def explain(a,b,delta,speed_mps=30):
    d=delta['down_N']
    if abs(d)<.005:s='整车下压力无可显示变化'
    elif a['down_N']>=0 and b['down_N']<0:s=f'整车转为净升力 {abs(b["down_N"]):.2f} N'
    elif b['down_N']<0:s='向上升力'+('减少' if d>0 else '增加')+f' {abs(d):.2f} N，仍有 {abs(b["down_N"]):.2f} N 净升力'
    else:s=f'净下压力 {b["down_N"]:.2f} N，相对参照 {d:+.2f} N'
    def axle(name,key):
        d=delta[key]
        return name+('无可显示变化' if abs(d)<.005 else ('增载' if d>0 else '减载')+f' {abs(d):.2f} N')
    return (s+'。'+axle('前轴','front_down_N')+'，'+axle('后轴','rear_down_N')+'。'
            f'阻力变化 {delta["drag_N"]:+.2f} N，气动功率变化 {delta["drag_N"]*speed_mps:+.0f} W。'
            '仅供趋势筛选。基准存在升力波动、残差和网格检查警告，未做实车验证。')
def compare(a,b):
    if PG and os.getenv('AERO_SCIENCE')!='1':
        from app import objects,publication
        from app.database import sql
        with sql() as c:
            cached=c.execute('select values_json from comparison where reference_id=%s and candidate_id=%s and calc_version=%s',(a,b,VERSION)).fetchone()
        if cached:
            for tag in set([a,b]):publication.metrics(tag)
            from app.diagnostics import enrich
            return enrich(cached[0])
        publication.require_evidence([a,b])
    fleet=imported(a) or imported(b)
    proofs=[verify(k) for k in dict.fromkeys([a,b] if fleet else [BASE,a,b])]
    if not fleet and len({o['profile'] for o in proofs})!=1:raise ValueError('INCOMPARABLE_RUNS 工况或建网规则不同')
    ma,mb=summary(a),summary(b)
    if fleet:
        from app.fleet import directory,incompatibility
        rows={r['run_id']:r for r in directory(run_ids=[a,b])}
        if not {a,b}<=rows.keys():raise ValueError('INCOMPARABLE_RUNS 未发布')
        reason=incompatibility(rows[a],rows[b])
        if reason:raise ValueError('INCOMPARABLE_RUNS '+reason+'。请使用方案对比并列查看')
    velocity=ma['speed_mps']
    A,B=values(a),values(b)
    delta={k:B[k]-A[k] for k in FIELDS}
    stations=[]
    for s,t in zip(ma['underbody']['stations'],mb['underbody']['stations']):
        ok=all(ma['underbody'][k]==mb['underbody'][k] for k in ['height_m','width_m']) and s['x_m']==t['x_m'] and s.get('available',True) and t.get('available',True)
        stations.append({'x_m':s['x_m'],'available':ok,'delta_speed_mps':t['mean_speed_mps']-s['mean_speed_mps'] if ok else None,
                         'delta_partial_Q_m3s':t['partial_Q_m3s']-s['partial_Q_m3s'] if ok else None})
    obj=dict(comparison_id=a+'--'+b,reference=a,candidate=b,reference_name=label(ma),candidate_name=label(mb),
           A=A,B=B,delta=delta,power_change_W=delta['drag_N']*velocity,speed_kmh=round(velocity*3.6,1),stations=stations,proof=proofs,condition=PROFILE,status='QUALITY_WARNING',
           diagnostics={'A':quality(a),'B':quality(b)},explanation=explain(A,B,delta,velocity))
    if fleet:
        obj.update(reference_name=vehicle_label(ma),candidate_name=vehicle_label(mb),condition=ma.get('profile_id') or 'road-108-v1')
        if ma.get('vehicle_id')==mb.get('vehicle_id'):
            obj['explanation']=vehicle_label(mb)+' 相对 '+label(ma)+'。'+obj['explanation']
        else:obj['explanation']='各车独立计算，差值包含车身和几何处理差异。'+obj['explanation']
    obj['small_changes']=[k for k in ('down_N','front_down_N','rear_down_N','drag_N') if abs(delta[k])>0 and abs(delta[k])<=max(abs(m['stats']['lift_N' if k=='down_N' else k][f]) for m in (ma,mb) for f in ('sd','drift'))]
    if obj['small_changes']:
        obj['explanation']+='、'.join(FIELDS[k].split(' /')[0] for k in obj['small_changes'])+'的变化未超出至少一组的末段标准差或漂移，不宜判定改善。'
    if PG and os.getenv('AERO_SCIENCE')!='1':
        from app.diagnostics import enrich
        obj=enrich(obj)
    folder=DATA/'comparisons'/obj['comparison_id'];folder.mkdir(parents=True,exist_ok=True)
    encode(folder/'compare.json',obj)
    from io import StringIO
    with StringIO(newline='') as f:
        w=csv.writer(f);w.writerow(['metric',a+' (A)',b+' (B)','B - A','sd_A','sd_B','drift_A','drift_B'])
        for k in FIELDS:
            attr='lift_N' if k=='down_N' else k
            w.writerow([k,A[k],B[k],delta[k],*[m['stats'][attr][f]*(-1 if k=='down_N' and f=='drift' else 1) for f in ['sd','drift'] for m in [ma,mb]]])
        publish(folder/'loads.csv',f.getvalue().encode('utf-8-sig'))
    publish(folder/'report.html',report(obj).encode('utf8'))
    if PG and os.getenv('AERO_SCIENCE')!='1':
        publication.comparison(obj)
        from app.knowledge import executor,seed_results
        executor.submit(seed_results)
    return obj
def report(c):
    s=['<!doctype html><html lang=zh-CN><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>XunAeroTunnel · 对比</title><style>body{font:15px/1.8 Segoe UI,Microsoft YaHei,sans-serif;max-width:1070px;margin:auto;padding:4vw;color:#202224}h1{font-size:26px}table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}td,th{text-align:right;padding:8px;border-bottom:1px solid #ddd}td:first-child,th:first-child{text-align:left}th{background:#f4f4f4}p{border-left:3px solid #b45309;padding-left:16px}div{overflow:auto}pre{white-space:pre-wrap;overflow-wrap:anywhere}</style><b>XunAeroTunnel　/　风洞对比</b>']
    s.append(f'<h1>{html.escape(c["candidate_name"])} 相对 {html.escape(c["reference_name"])} · {c.get("speed_kmh",108):g} km/h</h1><p>{html.escape(c["explanation"])}</p>')
    s.append('A '+c['reference']+'　 B '+c['candidate']+'　 ·　 第 901–1000 步　·　下压力正值向下，负值表示减载。')
    s.append('<div><table><tr><th>指标<th>A<th>B<th>Δ B − A<th>σ A<th>σ B<th>漂移 A<th>漂移 B')
    for k,name in FIELDS.items():
        n=5 if k in ['Cd','Cl'] else 2
        s.append('<tr><td>'+name+''.join(f'<td>{c[f][k]:.{n}f}' for f in ['A','B','delta']))
        for f in ['sd','drift']:
            for j in 'AB':
                d=c['diagnostics'][j]['stats']['lift_N' if k=='down_N' else k][f]
                s.append(f'<td>{d*(-1 if k=="down_N" and f=="drift" else 1):.{n}f}')
    s.append('</table></div><h3>车底测站变化 · 仅比较同尺寸采样窗口</h3><table><tr><th>X / m<th>Δ 速度 / m/s<th>Δ 局部流量 / m³/s')
    for row in c['stations']:
        s.append(f'<tr><td>{row["x_m"]:.1f}'+(f'<td>{row["delta_speed_mps"]:+.3f}<td>{row["delta_partial_Q_m3s"]:+.4f}' if row['available'] else '<td colspan=2>窗口不可比'))
    s.append('</table><h3>参数和证据</h3>零偏航，移动地面，旋转轮面。增量对应整车，参考面积随车型确定。σ 为样本标准差，漂移相对于前百步。')
    for j,tag in [('A',c['reference']),('B',c['candidate'])]:
        m=summary(tag)
        passed='、'.join(k for k,v in m['loads_pass'].items() if not v) or '无'
        s.append(f'<p>{j} · {tag}　{m["cells"]:,} 单元　载荷窗口未通过项 {passed}　压力初始残差中位数 {m["median_residuals"]["p"]:.3g}　凹单元 {m["face_plane_diagnostic"].get("flagged",0)}　参考面积 {m["area_m2"]:.6f} m²　计算投影面积 {m.get("variant_projected_area_m2",m["area_m2"]):.5f} m²</p><pre>'+html.escape(json.dumps(m.get('variant',{}).get('parameters',{}),indent=2,ensure_ascii=False))+'</pre>')
    s.append('<pre>'+html.escape(json.dumps(c['proof'],indent=2))+'</pre></html>')
    return ''.join(s)
