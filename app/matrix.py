"""Generate an offline release index only from certified, comparable assemblies."""
from app.results import *
from app.store import HOST
from html import escape
import shutil
KIT={k:{} for k in TEMPLATES if k!='custom_stl'}
DEFAULTS=[WING,{'rear_diffuser':{}},{'front_canard':{}},KIT]
def export():
    available=runs()
    tags=[BASE]+[next((r['run_id'] for r in reversed(available) if r['assembly_id']==assembly_id(p)),None) for p in DEFAULTS]
    if None in tags:raise ValueError('Four verified default assemblies are required')
    root=RESULTS/'agent-plan'
    root.mkdir(exist_ok=True)
    items=[compare(BASE,k) for k in tags]
    previous=compare(tags[1],tags[-1])
    def copy_files(c,slug):
        src=DATA/'comparisons'/c['comparison_id']
        for name in ('loads.csv','report.html','compare.json'):
            publish(root/(slug+Path(name).suffix),(src/name).read_bytes())
    dest=io.StringIO(newline='')
    csvfile=csv.writer(dest)
    csvfile.writerow(['variant','run_id',*FIELDS,*('delta_'+x for x in FIELDS),'delta_power_W','cells','tracks','p_median','loads_failed','release'])
    names=['原车','单片尾翼','后扩散器','左右前风刃','三件组合']
    rows=[];details=[];diag=[]
    for i,(name,c) in enumerate(zip(names,items)):
        tag=c['candidate'];d=c['delta'];v=c['B'];m=summary(tag);q=quality(tag)
        failed='、'.join(k for k,ok in m['loads_pass'].items() if not ok) or '无'
        csvfile.writerow([name,tag,*(v[k] for k in FIELDS),*(d[k] for k in FIELDS),c['power_change_W'],m['cells'],m['underbody_tracks'],q['median_residuals']['p'],failed,False])
        data=[f'{v[k]:.2f}' for k in ['down_N','front_down_N','rear_down_N','drag_N']]
        data+=[f'{d[k]:+.2f}' if i else '—' for k in ['down_N','front_down_N','rear_down_N','drag_N']]
        data+=[f'{c["power_change_W"]/1000:+.3f}' if i else '—']
        rows.append(f'<tr><td><a href="../{tag}/Cayman.html">{name} ↗</a>'+''.join('<td>'+k for k in data))
        diag.append(f'<tr><td>{name}<td>{m["cells"]:,}<td>{m["underbody_tracks"]}<td>{m["mesh_clearance_m"]*1000:.2f}<td>{m["median_residuals"]["p"]:.3g}<td>{m["face_plane_diagnostic"]["flagged"]:,}<td>{failed}<td><a href="../{tag}/summary.json">{tag}</a>')
        if i:
            slug=['','wing','diffuser','canard','kit'][i]
            copy_files(c,slug)
            details.append(f'<section><h3>{name}<span><a href="{slug}.html">详细对比</a>　<a href="{slug}.csv">CSV</a>　<a href="{slug}.json">JSON</a>　<a href="{HOST}/?run={tag}">打开工作台 ↗</a></span></h3><p>{escape(c["explanation"])}</p></section>')
    copy_files(previous,'kit-vs-wing')
    publish(root/'summary.csv',dest.getvalue().encode('utf-8-sig'))
    body="""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Cayman S · 改装试算对比</title><style>
    *{box-sizing:border-box}body{margin:0;color:#202426;font:15px/1.72 "Segoe UI","Microsoft YaHei",sans-serif}main{max-width:1210px;margin:auto;padding:0 4vw 60px}
    header{border-bottom:1px solid #d6d9de;padding:13px 4vw;font-weight:bold}header b{color:#a55015}h1{font-size:clamp(24px,3vw,36px);font-weight:600;line-height:1.4;margin:30px 0 6px}h2{font-weight:500;font-size:21px;margin-top:32px}
    h3{font-size:16px;margin:16px 0 4px;display:flex;justify-content:space-between;flex-wrap:wrap;gap:6px}span{font-size:13px;font-weight:400}p{max-width:990px;margin:5px 0 15px;color:#48525e}aside{border-left:3px solid #b45309;padding-left:15px;color:#8c4612;margin:20px 0}section{border-top:1px solid #ddd}a{color:#245789;text-decoration:none}a:hover{text-decoration:underline}div{overflow:auto}
    table{border-collapse:collapse;min-width:100%;text-align:right;font:14px/1.5 Consolas,"Microsoft YaHei",monospace;white-space:nowrap}th,td{padding:11px;border-bottom:1px solid #ddd}th{background:#f5f5f5;font-weight:400}td:first-child,th:first-child{text-align:left}tbody tr:nth-child(2){background:#fff8f0}td:nth-child(6){font-weight:bold}
    footer{color:#67717a;border-top:1px solid #ccc;margin-top:27px;padding:16px 0;font-size:13px}img{width:100%;border:1px solid #ddd}
    </style><header><b>///</b>　XunAeroTunnel　 /　 Cayman S　 987.2</header><main>
    <h1>单片尾翼与三类改装的整车载荷</h1>
    <p>2011 Cayman S　 /　108 km/h　 /　零偏航　 /　移动地面与旋转轮面　 /　OpenFOAM v2412</p>
    <aside>试算趋势，尚未实车验证。下压力 D 正值向下，负值代表净升力。Δ 为改装车相对原车的变化，正值代表向下的力增加。阻力增加会提高维持同一车速所需的气动功率。</aside>"""
    body+=f'<a href="summary.csv">全表 CSV ↗</a>　<a href="wing.html">单尾翼报告 ↗</a>　<a href="{HOST}/?run={tags[1]}">本机三维工作台 ↗</a>'
    body+='<h2>载荷对照　<span>力为 N，功率为 kW。点方案名查看离线三维结果。</span></h2><div><table><thead><tr><th>方案<th>D<th>前轴<th>后轴<th>阻力<th>Δ D<th>Δ 前轴<th>Δ 后轴<th>Δ 阻力<th>Δ 功率</thead><tbody>'+''.join(rows)+'</tbody></table></div>'
    body+='<p>各方案独立建网并完成 1,000 步稳态求解。表中为第 901–1000 步均值。先求差再取整，轴荷之和可能有 0.01 N 显示差。各改装的变化均为整车气动载荷。</p>'
    body+='<h2>各方案的变化</h2>'+''.join(details)
    body+='<section><h3>三件组合相对单尾翼<span><a href="kit-vs-wing.html">组合 − 尾翼 ↗</a>　<a href="kit-vs-wing.csv">CSV</a></span></h3><p>'+escape(previous['explanation'])+' 此处仅说明在单翼基础上增加其余两件的共同影响。三件组合的载荷取自独立求解。</p></section>'
    body+='<h2>核验与局限</h2><div><table><thead><tr><th>方案<th>单元数<th>车底轨迹<th>壁面最低点 mm<th>压力残差<th>凹单元<th>载荷未达标项<th>核验数据</thead><tbody>'+''.join(diag)+'</tbody></table></div>'
    body+='<p>面积统一取 1.992355 m²。压力残差为末百步初始残差中位数。载荷窗口、残差和扩展网格检查独立判断。车底轨迹条数用于显示，不等于流量。扩散器导流片会改变安装区的最低点。</p>'
    if (root/'wing-mvp.png').exists():body+='<h2>工作台实录</h2><a href="wing-comparison.png"><img src="wing-mvp.png" alt="单尾翼运行与对比"></a>'
    body+='<footer>原模型 <a href="https://sketchfab.com/3d-models/porsche-cayman-s-2011-be2ffcfb789a40c5b8ebaa23c880caf6">Porsche Cayman S 2011 · Nieve5677</a>，依 <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a> 标注。已校正尺寸、封闭表面、保留底板并装配参数化改件。工作台链接需要本地服务，其他结果文件可离线打开。</footer></main></html>'
    publish(root/'summary.html',body.encode('utf8'))
    for c in items:print(c['candidate'],c['candidate_name'],*[round(c['delta'][k],3) for k in ('down_N','front_down_N','rear_down_N','drag_N')])
    print(root/'summary.html')
if __name__=='__main__':export()