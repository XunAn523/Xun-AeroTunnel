"""Read the real v2412 motorBike outputs and produce an offline verification report."""
import argparse
import csv
import io
import json
from pathlib import Path
import re
import base64

import numpy as np
import matplotlib as mpl
mpl.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.font_manager import FontProperties
from matplotlib.tri import Triangulation
import plotly.graph_objects as go
from vtkmodules.vtkIOXML import vtkXMLPolyDataReader
from vtkmodules.vtkIOGeometry import vtkOpenFOAMReader
from vtkmodules.vtkFiltersCore import vtkTriangleFilter, vtkCellDataToPointData
from vtkmodules.util.numpy_support import vtk_to_numpy
from motorbike_quality import assess


def read_vtp(path):
    r = vtkXMLPolyDataReader()
    r.SetFileName(str(path))
    r.Update()
    mesh = r.GetOutput()
    if mesh.GetNumberOfPoints() == 0:
        raise RuntimeError("Missing polydata at " + str(path))
    return mesh


def triangles(mesh):
    t = vtkTriangleFilter()
    t.SetInputData(mesh)
    t.Update()
    tri = t.GetOutput()
    indices = vtk_to_numpy(tri.GetPolys().GetConnectivityArray()).reshape(-1, 3).copy()
    xyz = vtk_to_numpy(tri.GetPoints().GetData()).copy()
    return xyz, indices


def field(mesh, name):
    if not mesh.GetPointData().HasArray(name):
        if not mesh.GetCellData().HasArray(name):
            raise ValueError("Missing field " + name)
        convert = vtkCellDataToPointData()
        convert.SetInputData(mesh)
        convert.Update()
        mesh = convert.GetOutput()
    v = vtk_to_numpy(mesh.GetPointData().GetArray(name)).copy()
    if not np.isfinite(v).all():
        raise ValueError("Non-finite points in " + name)
    return v


def read_coefficients(path):
    text = path.read_text(encoding="utf8")
    header = next(line[1:].split() for line in text.splitlines() if line.startswith("# Time"))
    data = np.loadtxt(io.StringIO(text))
    if data.shape != (500, len(header)) or not np.array_equal(data[:, 0], np.arange(1, 501)):
        raise ValueError("Expected steps 1 through 500")
    if not np.isfinite(data).all():
        raise ValueError("Incomplete coefficients")
    return dict(zip(header, data.T))


def windows(v):
    return {"mean": float(v[-100:].mean()), "sd": float(v[-100:].std(ddof=1)),
            "drift": float(v[-100:].mean()-v[-200:-100].mean()), "last": float(v[-1])}


def check_fields(case, cells):
    reader = vtkOpenFOAMReader()
    reader.SetFileName(str((case / "motorBike.foam").resolve()))
    reader.UpdateInformation()
    if 500 not in vtk_to_numpy(reader.GetTimeValues()):
        raise ValueError("No step 500 in the reconstructed case")
    reader.UpdateTimeStep(500.0)
    mesh = reader.GetOutput().GetBlock(0)
    if mesh.GetNumberOfCells() != cells:
        raise ValueError("Mismatch between checkMesh and final volume field")
    ranges = {}
    for name in ("U", "p", "k", "omega"):
        values = vtk_to_numpy(mesh.GetCellData().GetArray(name))
        if len(values) != cells or not np.isfinite(values).all():
            raise ValueError("Invalid volume field: " + name)
        if name == "U":
            values = np.linalg.norm(values, axis=1)
        ranges[name] = [float(values.min()), float(values.max())]
    return ranges


def main(case, out):
    out.mkdir(parents=True, exist_ok=True)
    pp = case / "postProcessing"
    meshtxt = (case / "log.checkMesh").read_text(errors="replace")
    if "Mesh OK." not in meshtxt:
        raise ValueError("Check mesh first")
    cells = int(re.search(r"\bcells:\s+(\d+)", meshtxt)[1])
    log = (case / "log.simpleFoam").read_text(errors="replace")
    if re.search("job aborted|FOAM FATAL|MPI_ABORT|exited without calling finalize", log, re.I):
        raise ValueError("Aborted run: check solver shutdown and MPI logs")
    if not re.search(r"^End\s*$", log, re.M) or not (case / "500/U").is_file():
        raise ValueError("Missing final step or reconstruction")
    data = read_coefficients(pp / "forceCoeffs1/0/coefficient.dat")
    if np.max(np.abs(data["Cl"] - data["Cl(f)"] - data["Cl(r)"])) > 2e-6:
        raise ValueError("Front + rear lift inconsistent")
    if np.max(np.abs(data["Cl(f)"] - data["Cl"]/2 - data["CmPitch"])) > 2e-6:
        raise ValueError("Lift and pitch moment inconsistent")
    residuals = {}
    for name in ("Ux", "Uy", "Uz", "p", "k", "omega"):
        arr = np.array([float(x) for x in re.findall(
            "Solving for " + name + r", Initial residual = ([^,]+),", log)])
        if arr.shape != (500,) or not np.isfinite(arr).all():
            raise ValueError("Unexpected residual count: " + name)
        residuals[name] = arr
    merged = {**data, **{"res_" + k: v for k, v in residuals.items()}}
    with (out / "iterations.csv").open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow(merged)
        writer.writerows(zip(*merged.values()))
    summary = {name: windows(data[name]) for name in ("Cd", "Cl", "Cl(f)", "Cl(r)", "CmPitch")}
    summary["volume_ranges_si_U_magnitude_p_kinematic"] = check_fields(case, cells)
    summary["median_initial_residuals"] = {name: float(np.median(v[-100:])) for name, v in residuals.items()}
    summary.update(cells=cells, case=case.name, window="401-500", u_mps=20, ref_area_m2=0.75,
                   ref_length_m=1.42, rho_kg_m3=1, method="steady RANS kOmegaSST", status="tutorial")
    quality = assess(summary, meshtxt, (case / "500/phi").read_bytes())
    (out / "quality.json").write_text(json.dumps(quality, indent=2, allow_nan=False), encoding="utf8")
    (out / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf8")
    print(json.dumps(summary, indent=2))
    sec = read_vtp(pp / "cuttingPlane/500/yNormal.vtp")
    xyz, faces = triangles(sec)
    speed = np.linalg.norm(field(sec, "U"), axis=1)
    x, z = xyz[:, 0], xyz[:, 2]
    tri = Triangulation(x, z, faces)
    font = Path("C:/Windows/Fonts/msyh.ttc")
    if font.is_file():
        mpl.rcParams["font.family"] = FontProperties(fname=font).get_name()
    mpl.rcParams.update({"text.color":"#173244","axes.labelcolor":"#234455",
                         "axes.spines.top":False, "axes.spines.right":False,
                         "axes.edgecolor":"#afbfca","axes.unicode_minus":False,
                         "xtick.color":"#35586b","ytick.color":"#35586b"})
    fig = plt.figure(figsize=(12.5,7.6),facecolor="white")
    fig.text(.065,.94,"三维风洞  /  纵向速度切面",fontsize=20,weight="bold")
    fig.text(.065,.892,f"motorBike     •     20 m/s     •     {cells:,} 个单元     •     Y = 0 m     •     第 500 步",fontsize=11)
    ax = fig.add_axes([.065,.465,.82,.385])
    ax.set_facecolor("#e9eef1")
    pcm = ax.tripcolor(tri,speed,shading="gouraud",cmap="turbo",vmin=0,vmax=30,rasterized=True)
    ax.set(xlim=(-1.2,5.2),ylim=(0,1.82),xlabel="X (m)",ylabel="Z (m)")
    ax.set_aspect("equal",adjustable="box")
    ax.annotate("来流  20 m/s",xy=(-.35,1.51),xytext=(-1.11,1.51),va="center",color="#142838",
                arrowprops={"arrowstyle":"->","color":"#142838","lw":1.6})
    cb=fig.colorbar(pcm,cax=fig.add_axes([.909,.505,.014,.30]))
    cb.set_label("速度大小 (m/s)")
    for i,(key,lab,col) in enumerate([("Cd","阻力系数 Cd","#006d73"),("Cl","升力系数 Cl","#b95620")]):
        ax=fig.add_axes([.07+i*.47,.112,.395,.199])
        ax.axvspan(401,500,color="#e2efef")
        ax.plot(data["Time"][20:],data[key][20:],color=col,lw=1.5)
        ax.axhline(summary[key]["mean"],color=col,lw=1,ls="--")
        ax.grid(axis="y",alpha=.20)
        ax.set_xlim(21,500)
        ax.set_title(lab+"   /   末 100 步均值 %.5f" % summary[key]["mean"],loc="left",fontsize=11)
        ax.set_xlabel("迭代步")
    fig.text(.065,.012,"曲线从第 21 步起显示，浅色区为第 401–500 步。稳态迭代序号不代表物理时间。",fontsize=9,color="#546b79")
    fig.savefig(out/"velocity.png",dpi=155)
    plt.close(fig)
    surf = read_vtp(next((case / "VTK").rglob("boundary.vtp")))
    pts, idx = triangles(surf)
    cp = field(surf,"p") / 200.0
    lines = read_vtp(pp / "sets/streamLines/500/track0.vtp")
    offsets = vtk_to_numpy(lines.GetLines().GetOffsetsArray())
    ids = vtk_to_numpy(lines.GetLines().GetConnectivityArray())
    tracks = vtk_to_numpy(lines.GetPoints().GetData())
    vertices = []
    for a,b in zip(offsets[:-1],offsets[1:]):
        line = tracks[ids[a:b]]
        vertices.extend(line[line[:,0]<4][::2].tolist())
        vertices.append([None]*3)
    sx,sy,sz = zip(*vertices)
    fig=go.Figure()
    fig.add_trace(go.Mesh3d(x=pts[:,0],y=pts[:,1],z=pts[:,2],i=idx[:,0],j=idx[:,1],k=idx[:,2],
                             intensity=cp, colorscale="RdBu",reversescale=True,cmin=-1.5,cmax=1,
                             name="表面压力",colorbar=dict(title="Cp",len=.72,thickness=12),
                             lighting=dict(ambient=.65,diffuse=.6,specular=.12,roughness=.7),
                             hovertemplate="Cp %{intensity:.3f}<extra></extra>",showlegend=False))
    fig.add_trace(go.Scatter3d(x=sx,y=sy,z=sz,mode="lines",line=dict(color="#137a77",width=3),
                               name="速度场流线",hoverinfo="skip"))
    fig.update_layout(margin=dict(l=0,r=0,b=0,t=0),height=520,paper_bgcolor="#f2f6f9",
                      legend=dict(x=.02,y=.95),scene=dict(aspectmode="data",bgcolor="#f2f6f9",
                      xaxis=dict(title="X (m)",range=[-1.05,3.55]), yaxis=dict(title="Y (m)",range=[-.7,.7]),
                      zaxis=dict(title="Z (m)",range=[0,1.7]),camera=dict(eye=dict(x=-.88,y=-1.35,z=.56))))
    plot=fig.to_html(full_html=False,include_plotlyjs=True,config={"displaylogo":False,"scrollZoom":True,"responsive":True})
    png=base64.b64encode((out/"velocity.png").read_bytes()).decode("ascii")
    table="".join("<tr><th>"+k+"</th>"+"".join(f"<td>{summary[k][metric]:.6f}</td>"
                  for metric in ("mean","sd","drift","last"))+"</tr>" for k in ("Cd","Cl","Cl(f)","Cl(r)","CmPitch"))
    med=summary["median_initial_residuals"]
    residual_text="　".join(f"{k} {v:.2e}" for k,v in med.items())
    residual_ok=all(quality["initial_residual_pass"].values())
    stable_label="通过" if all(quality["load_window_pass"].values()) else "未通过"
    flux=quality["flux_step_500"]
    residual_label="通过" if residual_ok else "未通过"
    page=f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
    <title>motorBike · 三维风洞试算</title><style>
    body{{font:16px/1.75 "Microsoft YaHei",sans-serif;color:#16354a;margin:2rem auto;padding:0 4%;max-width:1080px}}
    h1,h2{{line-height:1.4}}small{{color:#527182}}b{{color:#056a68}}.grid{{overflow-x:auto}}img,table{{width:100%}}
    table{{border-collapse:collapse;text-align:right;font-variant-numeric:tabular-nums}}td,th{{padding:8px;border-bottom:1px solid #c8d7df}}
    p{{margin:.6em 0 1.5em}}.note{{background:#fef4e2;border-left:4px solid #d09138;padding:14px}}
    </style><small>OPENFOAM v2412　 /　{case.name}</small>
    <h1>摩托车与骑手的三维外流场</h1>
    <p>来流 20 m/s（72 km/h）　·　{cells:,} 个体单元　·　6 进程　·　稳态 k-ω SST　·　500 步</p>
    <p class="note">本页用于验证计算流程。独立网格检查通过，仍有局部非流形边警告。末 100 步初始残差中位数检查{residual_label}。尚未进行三档网格、扩域和实测验证，不据此判断汽车改装效果。</p>
    <h2>01　车体与骑手表面压力</h2>
    <p>拖动旋转，滚轮缩放，单击图例可隐藏流线。颜色按表压相对出口零压换算 Cp，使用顶点插值，显示范围限于 −1.5 到 1。绿色流线从求解的速度场提取，显示至 X 约 4 m。</p>
    {plot}<h2>02　速度切面与气动力系数</h2>
    <img alt="速度切面与载荷收敛曲线" src="data:image/png;base64,{png}">
    <div class="grid"><table><tr><th>系数</th><th>末 100 步均值</th><th>样本标准差</th><th>相邻窗口均值差</th><th>第 500 步</th></tr>{table}</table></div>
    <p>相邻窗口均值差取 401–500 步减 301–400 步。Cl 正值向上，f 与 r 分别为前后轴等效分量。教程参考面积 0.75 m²，轴距 1.42 m，力矩原点 (0.72, 0, 0) m，密度参数 1 kg/m³。</p>
    <h2>03　初始残差中位数</h2><p>{residual_text}</p>
    <p>本项目初筛目标为 p 低于 10⁻⁴，U 各分量、k 和 ω 低于 10⁻⁵。窗口使用最后 100 次迭代。载荷漂移与波动检查{stable_label}。</p>
    <h2>04　网格与体积流量</h2>
    <p>最大偏斜度 {quality["max_skewness"]:.5f}，最大非正交角 {quality["max_nonorthogonality_deg"]:.4f}°。
    第 500 步对 {flux["patches"]} 个边界汇总，入口 {flux["inlet_m3_s"]:.6f} m³/s，出口 {flux["outlet_m3_s"]:.6f} m³/s。
    净流量绝对值占总入流的 {flux["relative_imbalance"]:.3e}。仅抽查末步，尚未逐步核验末 100 步。</p></html>"""
    (out / "motorBike.html").write_text(page,encoding="utf8")


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("case",type=Path)
    ap.add_argument("out",type=Path)
    args=ap.parse_args()
    main(args.case,args.out)
