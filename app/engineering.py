"""Evidence-backed reports from the production catalog. No study or comparison writes."""
from functools import lru_cache
import json,tempfile,threading
from pathlib import Path
from app.store import run_py,sql
from app.fleet import directory,delta,incompatibility

_lock=threading.Lock()

@lru_cache(maxsize=6)
def mapping(a,b,sha_a,sha_b,q):
    from app.tools import packed
    with tempfile.TemporaryDirectory(prefix='xa-pressure-') as tmp:
        path=Path(tmp)/'walls.json'
        path.write_text(json.dumps(dict(a=packed(a)['wall'],b=packed(b)['wall'],q=q)),encoding='utf8')
        return json.loads(run_py('app.pressure_map',str(path)))

def report(reference,candidate,dense=False):
    from app.publication import require_evidence
    if reference==candidate:raise ValueError('请选择两个不同算例')
    ids=[reference,candidate]
    rows={x['run_id']:x for x in directory(run_ids=ids)}
    if len(rows)!=2:raise ValueError('请选择已核验且载荷完整的算例')
    a,b=map(rows.get,ids)
    require_evidence(ids,include_base=False)
    with sql() as c:
        for tag,diag in c.execute('select id,diagnostics from run where id=any(%s::text[])',(ids,)):
            rows[tag]['checks']={k:diag.get(k) for k in ('cells','checkMesh_fv','checkMesh_allGeometry','residual_pass','loads_pass','median_residuals','peak_nonorthogonality_deg','peak_skewness')}
            rows[tag]['source_sha256']=diag.get('source_sha256')
    reason='不同车型，仅并列显示' if a['vehicle_id']!=b['vehicle_id'] else incompatibility(a,b)
    if not reason and a['dynamic_pressure_Pa']!=b['dynamic_pressure_Pa']:reason='动压不同'
    field=None;changes=None
    summary=reason
    if not reason:
        changes=delta(a,b)
        with _lock:
            raw=mapping(reference,candidate,a['manifest'],b['manifest'],b['dynamic_pressure_Pa'])
        field={k:v for k,v in raw.items() if dense or k!='field'}
        summary='相对 A，'+ '，'.join(name+format(changes[k],'+.2f')+' N' for name,k in
            [('前轴下压力','front_down_N'),('后轴下压力','rear_down_N'),('总下压力','down_N'),('风阻','drag_N')])+'。'
        if b['values']['front_down_N']<0:summary+='B 前轴仍有净升力。'
        if changes['down_N']>0 and changes['drag_N']>0:summary+='下压力增加伴随风阻增加。'
    return dict(reference=a,candidate=b,delta=changes,reason=reason,pressure=field,conclusion=summary,
        quality_warning=a['warning'] or b['warning'],engineering_release=False,
        method='B − A。载荷取第 901–1000 步均值，向下为正。Cp 为末步壁面场。B 顶点投影到 A 邻近 8 个面心对应的三角面，法向余弦 ≥ 0.8、距离 ≤ 15 mm，重心插值。仅统计三顶点均匹配的 B 面，按面积加权。前中后按 B 车长三等分，近地表面 z < 0.30 m，与其他分区重叠。Δp = 动压 × ΔCp。区域平均压差不能代替载荷积分。')
