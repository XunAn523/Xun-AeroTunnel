"""Evidence-backed reports from the production catalog. No study or comparison writes."""
from functools import lru_cache
import json,tempfile,threading,os
from pathlib import Path
from app.store import run_py,sql
from app.fleet import directory,delta,incompatibility

_lock=threading.Lock()
MAPPING_VERSION='triangles-2'
try:COVERAGE=float(os.getenv('AERO_COVERAGE_HINT','0.80'))
except ValueError:COVERAGE=.80
if not 0<COVERAGE<=1:COVERAGE=.80

@lru_cache(maxsize=6)
def mapping(a,b,sha_a,sha_b,q,version=MAPPING_VERSION,accelerate=False):
    from app.tools import packed
    with tempfile.TemporaryDirectory(prefix='xa-pressure-') as tmp:
        path=Path(tmp)/'walls.json'
        path.write_text(json.dumps(dict(a=packed(a)['wall'],b=packed(b)['wall'],q=q)),encoding='utf8')
        raw=json.loads(run_py('app.pressure_map',str(path),*(['--plan'] if accelerate else [])))
        raw['interpolation']='cpu'
        if accelerate:
            try:
                from app.gpu_pressure import checked
                raw['field'],raw['max_abs_error']=checked(str(path)+'.npz',raw['field'])
                raw['interpolation']='cuda'
            except Exception as exc:
                raw['fallback']=type(exc).__name__
        return raw

def report(reference,candidate,dense=False,backend='auto'):
    from app.publication import require_evidence
    from app.diagnostics import read
    result=read(reference,candidate)
    a,b,review=(result[k] for k in ('reference','candidate','diagnostic'))
    reason=review['reason']
    field=None;error=''
    if not reason:
        try:
            require_evidence([reference,candidate],include_base=False)
            from app.gpu_post import budget
            accelerate=dense and backend!='cpu' and not budget()
            with _lock:
                raw=mapping(reference,candidate,a['manifest'],b['manifest'],b['dynamic_pressure_Pa'],MAPPING_VERSION,accelerate)
            field={k:v for k,v in raw.items() if dense or k!='field'}
            field.update(mapping_version=MAPPING_VERSION,coverage_hint=COVERAGE)
            field['coverage_notice']=f'面积覆盖不足 {COVERAGE:.0%} 的区域仅作局部参考，阈值仅用于提示'
            field['low_coverage']=[k for k,v in raw['regions'].items() if v['coverage']<COVERAGE]
        except Exception as exc:
            error='壁面映射或原件核验失败，仅列出数据库载荷。'+(str(exc)[:140] if isinstance(exc,ValueError) else '')
    return dict(**result,delta=review['delta'],reason=reason,pressure=field,pressure_error=error,conclusion=review['conclusion'],
        quality_warning=a['warning'] or b['warning'],engineering_release=False,
        method='B − A。载荷取第 901–1000 步均值，向下为正。Cp 为末步壁面场。B 顶点投影到 A 邻近 8 个面心对应的三角面，法向余弦 ≥ 0.8、距离 ≤ 15 mm，重心插值。仅统计三顶点均匹配的 B 面，按面积加权。前中后按 B 车长三等分，近地表面 z < 0.30 m，与其他分区重叠。Δp = 动压 × ΔCp。区域平均压差不能代替载荷积分。')
