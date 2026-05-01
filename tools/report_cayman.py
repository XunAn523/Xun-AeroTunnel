"""Collect and render a self-contained Chinese report on Windows."""
import os,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
libs=Path(os.environ['LOCALAPPDATA'])/'AeroTunnel/post-libs'
sys.path.insert(0,str(libs))
import argparse, json, re, shutil, zipfile, base64, csv
import numpy as np
import matplotlib as mpl
mpl.use('Agg')
from matplotlib import pyplot as plt
from matplotlib.font_manager import FontProperties
from matplotlib.tri import Triangulation
import plotly.graph_objects as go
from analyze_cayman import get_data,triangles,vtp,vtk_to_numpy

def collect(tag,steps=500,custom_render=None):
    if not re.fullmatch(r'cayman-[A-Za-z0-9_]{8}',tag): raise ValueError(tag)
    src=Path(r'\\wsl.localhost\AeroUbuntu\home\aero\aero-runs')/tag
    cache=ROOT/'work'/tag
    out=ROOT/'results'/tag
    if not (src/'Cayman.foam').exists():raise ValueError('Expected a finished case')
    if not (cache/'.copied').exists():
        cache.mkdir(exist_ok=True,parents=True)
        for k in ['0','system','constant/polyMesh','constant/triSurface',str(steps),'postProcessing','VTK']:
            shutil.copytree(src/k,cache/k,dirs_exist_ok=True)
        for p in src.iterdir():
            if p.is_file():shutil.copyfile(p,cache/p.name)
        for k in ['turbulenceProperties','transportProperties']:
            shutil.copyfile(src/'constant'/k,cache/'constant'/k)
        (cache/'.copied').touch()
    out.mkdir(parents=True,exist_ok=True)
    m,d=get_data(cache,out,steps)
    print('ITERATIONS',len(d['Time']),'CELLS',m['cells'],'Cd',m['stats']['Cd'],'Cl',m['stats']['Cl'],flush=True)
    from pressure_view import draw
    draw(cache,out)
    (custom_render or render)(cache,out,m,d)
    target=out/'case.zip'
    evidence=out/'logs';evidence.mkdir(exist_ok=True)
    for file in cache.iterdir():
        if file.is_file() and file.suffix not in ['.foam'] and not file.name.startswith('.'):
            shutil.copyfile(file,evidence/file.name)
    if not target.exists():
        with zipfile.ZipFile(target,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=3) as z:
            for file in sorted(cache.rglob('*')):
                if file.is_file() and file.name!='.copied':
                    z.write(file,'cayman/'+file.relative_to(cache).as_posix())
        with zipfile.ZipFile(target) as z:
            bad=z.testzip()
            if bad:raise ValueError(bad)
    print('RESULT',out,flush=True)

def charts(cache,out,m,d):
    steps=m['step_window'][1]
    pts,tr,vel=triangles(cache/f'postProcessing/cuttingPlane/{steps}/yNormal.vtp','U')
    speed=np.linalg.norm(vel,axis=1)
    mesh=Triangulation(pts[:,0],pts[:,2],tr)
    mpl.rcParams.update({'font.family':FontProperties(fname='C:/Windows/Fonts/msyh.ttc').get_name(),
                         'axes.unicode_minus':False,'font.size':10,'axes.spines.right':False,
                         'axes.spines.top':False,'axes.edgecolor':'#c9d1d4','axes.labelcolor':'#526571',
                         'ytick.color':'#526571','xtick.color':'#526571','text.color':'#122c39'})
    fig=plt.figure(figsize=(12.5,7.2),facecolor='#ffffff')
    fig.text(.061,.937,'Cayman S   /   中央纵剖面速度',weight='bold',size=18)
    fig.text(.061,.887,f'2011  ·  108 km/h  ·  0° 偏航  ·  {m["cells"]:,} 个体单元  ·  第 {steps} 步  ·  仅供模型试算',size=11,color='#51636c')
    ax=fig.add_axes([.062,.489,.817,.36])
    ax.set_facecolor('#e4eaeb')
    pcm=ax.tripcolor(mesh,speed,shading='gouraud',vmin=0,vmax=45,cmap='turbo')
    ax.set(xlim=(-3.3,6.0),ylim=(0,2.3),xlabel='X (m)',ylabel='Z (m)')
    ax.set_aspect('equal',adjustable='box')
    ax.annotate('来流 30 m/s',xy=(-1.65,1.86),xytext=(-3.07,1.86),va='center',
                arrowprops={'arrowstyle':'->','lw':1.6,'color':'#183549'})
    bar=fig.colorbar(pcm,cax=fig.add_axes([.905,.525,.014,.274]))
    bar.set_label('速度大小 (m/s)')
    for i,key,title,col in [(0,'Cd','阻力系数 Cd','#007370'),(1,'Cl','升力系数 Cl','#c06029')]:
        a=fig.add_axes([.078+.475*i,.12,.385,.21])
        a.axvspan(steps-99,steps,color='#edf2f3')
        a.plot(d['Time'][49:],d[key][49:],lw=1.7,c=col)
        mu=m['stats'][key]['mean']
        a.axhline(mu,color=col,ls='--',lw=1)
        a.set_xlim(50,steps); a.set_xlabel('迭代步')
        a.set_title(f'{title}      /      末 100 步均值 {mu:.5f}',loc='left',fontsize=11,pad=9)
        a.grid(axis='y',alpha=.25)
    fig.text(.06,.018,'车头朝左，气流向右。灰色实体为求解网格切出的车身。载荷曲线从第 50 步开始显示，阴影区为末 100 步。',size=9,color='#51636c')
    fig.savefig(out/'velocity.png',dpi=144)
    plt.close(fig)

def webgl(cache):
    pts,cells,press=triangles(next((cache/'VTK').rglob('boundary.vtp')),'p')
    if len(cells)<1000 or np.ptp(pts[:,0])<4 or np.ptp(pts[:,0])>5:raise ValueError("Unexpected patches")
    fig=go.Figure(go.Mesh3d(x=pts[:,0],y=pts[:,1],z=pts[:,2],i=cells[:,0],j=cells[:,1],k=cells[:,2],
        intensity=press/450,colorscale='RdBu',reversescale=True,cmin=-1.5,cmax=1,name='表面压力',
        colorbar=dict(title='Cp',len=.72,thickness=13),lighting=dict(ambient=.69,diffuse=.63,specular=.1,roughness=.9),
        hovertemplate='Cp %{intensity:.3f}<extra></extra>',showlegend=False))
    p=vtp(next((cache/'postProcessing/sets/streamLines/500').rglob('*.vtp')))
    offsets=vtk_to_numpy(p.GetLines().GetOffsetsArray()); ids=vtk_to_numpy(p.GetLines().GetConnectivityArray())
    lines=vtk_to_numpy(p.GetPoints().GetData()); tracks=[]
    for a,b in zip(offsets[:-1],offsets[1:]):
        line=lines[ids[a:b]]
        tracks.extend(line[line[:,0]<=4.5][::2].tolist())
        tracks.append([None]*3)
    x,y,z=zip(*tracks)
    fig.add_trace(go.Scatter3d(x=x,y=y,z=z,mode='lines',line=dict(color='#08837a',width=3),name='纵向流线',showlegend=True,hoverinfo='skip'))
    scene=dict(aspectmode='data',xaxis=dict(range=[-3.2,4.5],title='X / m'),
               yaxis=dict(range=[-1.25,1.25],title='Y / m'),zaxis=dict(range=[0,2],title='Z / m'),
               camera=dict(eye=dict(x=-.94,y=-1.38,z=.64)),bgcolor='#f3f6f7')
    fig.update_layout(showlegend=True,height=510,margin=dict(l=0,r=0,t=0,b=0),scene=scene,paper_bgcolor='#f3f6f7',
                      font=dict(family='Microsoft YaHei, sans-serif',color='#345266'),
                      legend=dict(x=.01,y=.98))
    return fig.to_html(include_plotlyjs=True,full_html=False,config=dict(displaylogo=False,scrollZoom=True,responsive=True))

def render(cache,out,m,d):
    charts(cache,out,m,d)
    plot=webgl(cache)
    png=base64.b64encode((out/'velocity.png').read_bytes()).decode()
    static=base64.b64encode((out/'pressure.png').read_bytes()).decode()
    stats=m['stats']
    def avg(k):return stats[k]['mean']
    rows=''
    for name,key in [('阻力系数','Cd'),('升力系数','Cl'),('俯仰力矩系数','CmPitch'),('阻力 / N','drag_N'),('向上升力 / N','lift_N'),
                     ('俯仰力矩 / N·m','pitch_Nm'),('前轴增载 / N','front_down_N'),('后轴增载 / N','rear_down_N')]:
        fmt='.5f' if key.startswith('C') else '.2f'
        rows+='<tr><th>'+name+'</th>'+''.join('<td>'+format(stats[key][k],fmt)+'</td>' for k in ['mean','sd','drift','low','high'])+'</tr>'
    label='含近壁层' if m['requested_prism_layers'] else '无棱柱层'
    med='　'.join(f'{k} {v:.2e}' for k,v in m['median_residuals'].items())
    yplus='　'.join(f'{k} {v["mean"]:.0f}' for k,v in m['y_plus'].items() if k!='ground')
    check=lambda ok:'通过' if ok else '未通过'
    flags=m.get('face_plane_diagnostic',{})
    ext=f"扩展几何检查{check(m['checkMesh_allGeometry'])}。"
    if flags:ext+=f"凹单元检查标出 {flags['flagged']:,} 个单元，独立复核发现其中 {flags['near_coplanar']:,} 个接近共面。"
    html=f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>2011 Cayman S · 数值风洞</title><style>
*{{box-sizing:border-box}}body{{font:15px/1.8 "Microsoft YaHei",sans-serif;color:#193446;background:#f3f6f7;margin:0}}
main{{max-width:1110px;margin:auto;background:white;padding:3.6% 4%}}h1,h2{{line-height:1.35;letter-spacing:-.02em}}
h1{{font-size:clamp(26px,4.4vw,46px);margin:12px 0}}h2{{font-size:22px;margin-top:2.2em}}
small{{color:#147771;letter-spacing:1px}}.warn{{border-left:4px solid #cc832a;padding:12px 18px;background:#fff5e6}}
.metrics{{background:#123342;color:white;display:grid;grid-template-columns:repeat(4,1fr);gap:16px;padding:20px;margin:24px 0}}
.metrics strong{{font:600 clamp(17px,4vw,28px)/1.5 Consolas,monospace;display:block}}table{{width:100%;border-collapse:collapse;text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}}
th,td{{padding:7px 12px;border-bottom:1px solid #dbe3e6}}tr>*:first-child{{text-align:left}}
a{{color:#006965}}img{{width:100%}}.scroll{{overflow-x:auto}}footer{{font-size:13px;color:#526570;border-top:1px solid #ccd7da;margin-top:35px;padding-top:15px}}
@media(max-width:700px){{.metrics{{grid-template-columns:repeat(2,1fr)}}}} </style></head><body><main>
<small>XUN AERO TUNNEL　 /　OPENFOAM v2412　 /　{m['case']}</small>
<h1>2011 Cayman S · 三维风洞试算</h1>
<p>108 km/h　·　零偏航　·　移动地面　·　旋转车轮　·　稳态 k-ω SST　·　{m['cells']:,} 个单元　·　{label}</p>
<div class="warn"><b>仅用于这份 OBJ 的流程测试。</b> 按车长等比换算后的轮心间距为 {m['wheelbase_m']:.3f} m，标称轴距为 2.415 m。{ext}
初始残差检查{check(m['residual_pass'])}。尚未完成网格独立性、扩域或实测验证，不能用于判定实车性能或改装收益。</div>
<div class="metrics"><div>阻力系数 Cd<strong>{avg('Cd'):.4f}</strong></div><div>升力系数 Cl<strong>{avg('Cl'):+.4f}</strong></div>
<div>阻力 / N<strong>{avg('drag_N'):.1f}</strong></div><div>向上升力 / N<strong>{avg('lift_N'):+.1f}</strong></div></div>
<h2>01　车身压力与流线</h2><p>拖动旋转，滚轮缩放，点击图例可切换绿色流线。第 500 步车身与轮面压力插值到顶点，按出口表压折算 Cp，色标限于 −1.5 至 1。流线由求解速度场提取，在 X = 4.5 m 处截断显示。</p>
<details><summary style="cursor:pointer;color:#006965">查看静态压力图（无需 WebGL）</summary><img src="data:image/png;base64,{static}" alt="车身表面压力系数"></details>
{plot}
<h2>02　尾流与载荷变化</h2>
<img alt="中央切面和系数曲线" src="data:image/png;base64,{png}">
<div class="scroll"><table><tr><th>指标</th><th>末 100 步均值</th><th>标准差</th><th>均值漂移</th><th>最小值</th><th>最大值</th></tr>{rows}</table></div>
<p>统计第 401–500 步。漂移为该窗口均值减去第 301–400 步均值。迭代序号不表示物理时间。轴荷按轴距中点地面投影的俯仰力矩换算，正值表示增载，负值表示减载。</p>
<h2>03　数值检查</h2>
<p>有限体积网格检查{check(m['checkMesh_fv'])}，最大偏斜度 {m['peak_skewness']:.3f}，最大非正交角 {m['peak_nonorthogonality_deg']:.2f}°。{ext}求解器耗时 {m['solver_s']:.1f} 秒。</p>
<p>末 100 步的边界净流量与入口流量之比最大为 {m['max_flux_error_100']:.2e}。载荷漂移及波动检查{check(all(m['loads_pass'].values()))}。两套基准网格均有相邻单元共享多个面的提示。加层网格另有 6 个面存在非连续共享点，详情见 log.extended。初始残差中位数目标为 p 低于 10⁻⁴，其余低于 10⁻⁵。</p>
<p>{med}</p><p>第 500 步的各壁面平均 y⁺　{yplus or '缺少记录'}。按壁面面积加权，车身和四轮有 {m["area_fraction_30_100"]:.1%} 落在本项目的 30–100 目标范围内。</p>
<h2>04　几何与假设</h2>
<p>用户提供的 Porsche_Cayman_S_2011.obj 以 4.347 m 车长等比缩放，保留原车轮位置及车身比例。车体按 8 mm 栅格封闭、平滑，封闭进气与冷却流路，简化轮拱、车底与轮辐。四轮按原模型轮胎包络设置旋转壁面，接地压入 9 mm。未模拟轮辐运动、冷却流量和主动尾翼动作。</p>
<p>模型迎风面积 {m['area_m2']:.5f} m²，空气密度 1.2 kg/m³，动压 540 Pa。车头朝 −X，来流沿 +X，竖直向上为 +Z。系数针对全车及四轮。阻力、升力和俯仰力矩均经有量纲积分数据交叉核对。</p>
<footer>模型来源按本次下载记录标注　<a href="https://sketchfab.com/3d-models/porsche-cayman-s-2011-be2ffcfb789a40c5b8ebaa23c880caf6">Porsche Cayman S 2011 · Nieve5677</a> · <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>。源 OBJ 不含授权元数据。<a href="https://www.stuttcars.com/wp-content/uploads/2021/05/Cayman-987.2-2011-01-EN.pdf#page=63">尺寸参考</a>。本页图形及数据可离线查看。</footer>
</main></body></html>"""
    (out/'Cayman.html').write_text(html,encoding='utf8')

if __name__=='__main__':
    collect(sys.argv[1])
