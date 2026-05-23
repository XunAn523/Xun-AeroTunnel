"""Generate a local comparison of the two archived mesh trials on the same geometry."""
from pathlib import Path
import json
from html import escape
base=Path(__file__).resolve().parents[1]/'results'
ids=['cayman-k1kvo_ro','cayman-oMriZpWU']
def page():
    a,b=[json.loads((base/key/'summary.json').read_text()) for key in ids]
    for name in ['area_m2','wheelbase_m','speed_mps','source_sha256','density_kg_m3','step_window']:
        if a[name]!=b[name]:raise ValueError('Inconsistent '+name)
    rows=''
    def row(name,x,y,dec=3):
        nonlocal rows
        rows+=f'<tr><th>{name}</th><td>{x:,.{dec}f}</td><td>{y:,.{dec}f}</td><td>{y-x:+,.{dec}f}</td></tr>'
    row("单元数",a['cells'],b['cells'],0)
    for key,title,prec in [('Cd','阻力系数 Cd',5),('Cl','升力系数 Cl',5),('drag_N','阻力 / N',1),
                           ('lift_N','升力 / N',1),('pitch_Nm','俯仰力矩 / N·m',1),
                           ('front_down_N','前轴增载 / N',1),('rear_down_N','后轴增载 / N',1)]:
        row(title,a['stats'][key]['mean'],b['stats'][key]['mean'],prec)
    row('阻力标准差 / N',a['stats']['drag_N']['sd'],b['stats']['drag_N']['sd'],1)
    row('升力标准差 / N',a['stats']['lift_N']['sd'],b['stats']['lift_N']['sd'],1)
    row('车身平均 y⁺',a['y_plus']['body']['mean'],b['y_plus']['body']['mean'],1)
    row('y⁺ 达到 30–100 的面积占比 / %',100*a['area_fraction_30_100'],100*b['area_fraction_30_100'],1)
    row('求解器耗时 / s',a['solver_s'],b['solver_s'],1)
    panel=''
    for i,(run,desc) in enumerate(zip([a,b],['基础网格','增加近壁层'])):
        link=run['case']
        panel+=f"""<section><div class="title"><h2>{desc}</h2><a href="{link}/Cayman.html">旋转三维结果 ↗</a></div>
        <a href="{link}/pressure.png"><img src="{link}/pressure.png" alt="{desc}表面压力"></a>
        <a href="{link}/velocity.png"><img src="{link}/velocity.png" alt="{desc}中央切面与载荷"></a>
        <p><a href="{link}/iterations.csv">逐步载荷</a>　<a href="{link}/summary.json">数值复核</a>　<a href="{link}/case.zip">完整重构算例</a></p>
        </section>"""
    html=f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
    <title>Cayman S · 两套网格试算对照</title><style>
    *{{box-sizing:border-box}}body{{margin:0;background:#f1f4f5;color:#1b3746;font:16px/1.8 "Microsoft YaHei",sans-serif}}
    main{{max-width:1350px;padding:2.7% 4%;margin:0 auto}}small,a{{color:#086c66}}a{{text-underline-offset:4px}}
    h1,h2{{line-height:1.4}}h1{{font-size:clamp(26px,3.4vw,46px);margin:12px 0}}.note{{padding:14px 20px;background:#fff4df;border-left:4px solid #d69133}}
    .pair{{display:grid;grid-template-columns:1fr 1fr;gap:18px;margin:24px 0}}section{{background:white;padding:14px 22px}}
    img{{width:100%}}.title{{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap}}.title a{{font-size:14px}}
    .scroll{{overflow:auto}}table{{border-collapse:collapse;width:100%;text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums}}
    td,th{{padding:10px 15px;border-bottom:1px solid #dbe4e8}}tr>*:first-child{{text-align:left}}
    tr>*:nth-child(3){{background:#eaf5f2}}.sub{{font-size:14px;color:#506573}}
    @media(max-width:860px){{.pair{{grid-template-columns:1fr}} section{{padding:12px}}}}</style><main>
    <small>XUN AERO TUNNEL　 /　01　 /　网格敏感性</small><h1>2011 Cayman S　·　两套网格试算</h1>
    <p>108 km/h　·　零偏航　·　稳态 k-ω SST　·　移动地面与旋转车轮　·　8 进程</p>
    <p class="note"><b>仅限同一份 OBJ 的数值流程测试。</b> 按车长 4.347 m 等比缩放后，模型轴距为 2.566 m，比<a href="https://www.stuttcars.com/wp-content/uploads/2021/05/Cayman-987.2-2011-01-EN.pdf#page=63">标称轴距</a>长 151 mm。两套网格的扩展几何检查均有凹单元，残差仍高于目标。请勿据此推断实车升力或评价改装收益。</p>
    <section><h2>第 401–500 步均值与计算质量</h2>
    <p>两套网格的平均阻力相差 {abs(a['stats']['drag_N']['mean']-b['stats']['drag_N']['mean']):.1f} N，平均升力相差 {abs(a['stats']['lift_N']['mean']-b['stats']['lift_N']['mean']):.1f} N。加层算例的升力在 {b['stats']['lift_N']['low']:.1f} 至 {b['stats']['lift_N']['high']:.1f} N 间振荡，仍未收敛。这里按迭代步统计，不能把曲线当成实车载荷随时间的变化。</p><div class="scroll"><table><tr><th>指标</th><th>基础网格</th><th>增加近壁层</th><th>两者之差</th></tr>{rows}</table></div>
    <p>正升力指向上方。前后轴数值为负时表示气动减载。差值取右列减左列，表示网格处理变化带来的差异，两个算例都没有加装尾翼。</p>
    <p class="sub">第二轮同时调整了贴体控制与轮胎接地缝隙。未做三档网格、扩域及风洞实测对标。y⁺ 占比按车身和四轮表面积加权，地面不计入。</p></section>
    <div class="pair">{panel}</div><section><h2>质量复核</h2>
    <p>表面压力和中央速度两组图分别采用统一色标。点击图像查看原图，载荷曲线各自适应取值范围。</p>
    <p>基础网格有 {a['face_plane_diagnostic']['flagged']:,} 个单元被扩展检查标出，增加近壁层后为 {b['face_plane_diagnostic']['flagged']:,} 个。两次通过有限体积质量检查。两套网格均有相邻单元共享多个面的提示，加层网格另有 6 个面存在非连续共享点。末 100 步边界流量相对不平衡最大值分别为 {a['max_flux_error_100']:.2e} 和 {b['max_flux_error_100']:.2e}。</p>
    <p class="sub">模型文件为 Porsche_Cayman_S_2011.obj。<a href="https://sketchfab.com/3d-models/porsche-cayman-s-2011-be2ffcfb789a40c5b8ebaa23c880caf6">Nieve5677 · Porsche Cayman S 2011</a> · <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>。采用本地文件生成封闭的简化外流场模型，文件内未附许可声明。</p>
    </section></main></html>"""
    current=base/'cayman-qv8oi07i'/'Cayman.html'
    if current.is_file():
        html=html.replace('<main>', '<main><section style="margin-bottom:22px"><a href="cayman-qv8oi07i/Cayman.html"><b>打开新版 · Cayman S 原始底盘高度与三维气流 ↗</b></a>　下方保留第一阶段校正前的两次试算。</section>')
    (base/'index.html').write_text(html,encoding='utf8')
if __name__=='__main__':page()
