# Cayman S 987.2 · 原模型底盘与车底通流

打开[离线三维风洞](results/cayman-qv8oi07i/Cayman.html)，或双击 `Open-Cayman.cmd`。左键拖动旋转，滚轮缩放，右键平移，双击复位。压力 Cp 模式可悬停读取局部数值。表面网格模式绘制 OpenFOAM 车身和四轮原始多边形边线。仅压力填色需要三角化。页面已内嵌 Three.js 和计算数据，导出时请保留同目录文件。

点击「底盘气流」，从下往上看，车头朝左。选择「车底通流」的一根柱子定位测站。可单独调节车底和外围流线、可见数量、方向标记与尺寸标注。标记速度只用于辨别方向。关闭流线可检查板面压力或网格。页面采用 [LangAlpha](https://github.com/ginlix-ai/LangAlpha) 浅色布局作为视觉参考。压力、流速各自使用独立色标。

[整体视图](results/cayman-qv8oi07i/preview.png) · [底盘测站](results/cayman-qv8oi07i/underbody-preview.png) · [表面网格](results/cayman-qv8oi07i/mesh-preview.png)

## 从原始 OBJ 保留底盘高度

唯一输入为本机 `model/Porsche_Cayman_S_2011/Porsche_Cayman_S_2011.obj`，SHA-256 为 `409eb324e1f0d8afd8ee293211d3e6467a973061665f5400166b46cc58ad36d8`。按下载记录署名 [Nieve5677 · Porsche Cayman S 2011](https://sketchfab.com/3d-models/porsche-cayman-s-2011-be2ffcfb789a40c5b8ebaa23c880caf6)，许可 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。本次保留源文件，修改派生的求解几何和网格。

1. 以原模型车轮最低处为地面，按 4.347 m 车长等比换算。读取 `down` 组的下表面，最低点为 **163.85 mm**，原始中心处约 177.93 mm。取消上轮采用的 112 mm 假设。以上数字仅描述下载模型的几何，实车上需按载荷与悬架状态测量。
2. 采用[前一阶段的尺寸依据](STOCK.md#几何来源)，车长、车宽、含镜宽、车高和轴距依次为 4347、1801、1952、1306、2415 mm。保留水平尺寸校正，300 mm 以下取消竖直缩放，300–730 mm 之间平滑过渡到已校正上车体。
3. 用 1 mm 采样间隔提取原始下表面。在相距 14 mm 以内、法向朝下的区域按原始高度调整 17,340 个顶点，保持接缝封闭。轮拱、轮胎接地和冷却通道仍有简化。按新表面重算参考面积为 1.992355 m²。
4. [几何包](results/cayman-qv8oi07i/geometry.zip)中有车身、四轮 STL 和参数。封闭车身最低点 163.85 mm。用[底板高度对照表](results/cayman-qv8oi07i/height_checks.csv)追溯原始坐标、校正后坐标和三份高度。单位为 m，末列偏差为 mm。匹配点覆盖底板中部，不能代表轮拱和所有局部细节。

实际求解壁面最低点为 **164.04 mm**，较原模型高 0.19 mm。1,978 个底板对应点的高度绝对误差第 95 百分位为 0.122 mm，最大值 2.22 mm。对照旧网格同一组对应点，旧版有符号偏差中位数为 −56.44 mm。这里是几何传递误差，无法推导实车或气动力精度。

## 第 1000 步车底流场

来流与移动地面均沿 +X，速度 30 m/s（108 km/h），零偏航，四轮为旋转壁面。坐标原点在轴距中点的地面投影，车头位于负 X，向上为 +Z。稳态 RANS，k-ω SST，SIMPLE，12 个 MPI 进程。密度 1.2 kg/m³，动压 540 Pa，出口零表压。用运动学表压除以 450 得到 Cp，表压为 540 Cp Pa。壁面压力为终场插值，颜色在 −1.5 和 +1 处截断，探针保留原值。

- 保留 14 排常规流线起点，增加 17 排低位起点，每排 9 个，高度 12–164 mm。OpenFOAM 对终场速度积分。只有经过 X 为 −1、0、+1 m 附近的三个车底位置才归入车底组，筛选范围为 |ΔX| < 55 mm、|Y| < 650 mm、0.1 < Z < 200 mm。总计显示数据 322 条，其中车底 126 条，外围 196 条。旧版同一判据下有 11 条，画面还会抽稀。种子和网格都已变化，流线数量无法衡量通流量。
- [车底采样 CSV](results/cayman-qv8oi07i/underbody.csv) 直接取终场体单元数据。每个窗口横向从 −0.5 到 0.5 m，竖向从地面到 140 mm，按 50 × 28 等面积格子的中点取值。全部 9,800 个样点均找到流体单元。多个点可能共用同一单元。表中最后一列为近中线 Y = 3.7 mm 处、窗口内竖向经过的不同单元数。
- 平均流速为速度模的算术平均，局部流量用平均纵向速度乘 0.14 m² 近似。窗口只覆盖中央通道的一部分，沿程还存在侧向与竖向流动。**这些流量只用于比较相同位置的采样窗口，不能作为全底盘总流量。** 上一版窗口仅高 90 mm，两次的局部流量也不能直接比较。

| X / m | 平均流速 / (m/s) | 局部流量 / (m³/s) | 竖向单元数 |
|---:|---:|---:|---:|
| -1.8 | 32.08 | 4.481 | 12 |
| -1.2 | 33.06 | 4.628 | 13 |
| -0.6 | 33.39 | 4.672 | 12 |
| 0.0 | 31.73 | 4.442 | 12 |
| 0.6 | 30.52 | 4.273 | 12 |
| 1.2 | 31.55 | 4.414 | 12 |
| 1.8 | 30.46 | 4.252 | 13 |

## 网格与收敛

中央车底在 X = −2.13 至 2.14 m、|Y| ≤ 0.55 m、Z ≤ 0.205 m 采用 5 级局部加密，名义尺寸 12.5 mm。请求四层近壁网格，车身平均 3.39 层。对 194 个低行列式单元做局部合并，保留 1,307,938 个流体单元。最终车身与车轮有 79,992 个壁面多边形。[有限体积检查](results/cayman-qv8oi07i/logs/log.quality)通过，流体域连通。最大非正交角 56.99°，最大偏斜度 2.759。[扩展检查](results/cayman-qv8oi07i/logs/log.extended)仍有 32,845 个凹单元，另有 7 个翘曲面等提示。车身平均 y⁺ 为 99.5，车身和轮面 y⁺ 在 30–100 区间的面积占比为 45.1%，上轮为 60.9%，近壁分辨率仍需检查。

本次 [simpleFoam 求解](results/cayman-qv8oi07i/logs/log.simpleFoam)耗时 724.5 s。稳态步数不代表物理时间。以下为 901–1000 步均值、样本标准差和相对 801–900 步的均值变化。正升力向上，轴荷为负表示减载。

| 指标 | 均值 | 标准差 | 均值变化 |
|---|---:|---:|---:|
| Cd | 0.281554 | 0.000572 | +0.000176 |
| Cl | +0.319856 | 0.005985 | −0.002786 |
| 阻力 / N | 302.92 | 0.62 | +0.19 |
| 向上升力 / N | 344.12 | 6.44 | −3.00 |
| 前轴气动增载 / N | −86.00 | 0.63 | +0.02 |
| 后轴气动增载 / N | −258.13 | 6.91 | +2.98 |

**工程验收未通过。** 末百步最大边界相对流量不平衡为 3.27×10⁻⁸。Cd 和前轴升力系数通过项目载荷稳定性检查。总升力和后轴升力系数标准差分别为 0.005985、0.006425，均超过 0.005 目标。压力初始残差中位数 2.66×10⁻³，目标低于 10⁻⁴，速度与 k 残差也未达标。几何、参考面积、网格同时变化，不能将两次载荷差解释为改装收益。后续需检查轮拱与近壁层、网格敏感性和尾流非定常性，再用实测数据验证。

## 文件与复跑

[完整算例](results/cayman-qv8oi07i/case.zip) · [每步数据](results/cayman-qv8oi07i/iterations.csv) · [统计与检测](results/cayman-qv8oi07i/summary.json) · [文件校验](results/cayman-qv8oi07i/checksums.json)

解压算例到独立目录，在 ParaView 打开 `cayman/Cayman.foam`，选择第 1000 步可查看体场。Windows 端使用本机 Python 环境，求解使用 WSL2 AeroUbuntu、用户 aero、OpenCFD OpenFOAM v2412。下面的 PowerShell 命令依次核对报告、解包复查网格。取消最后一行注释可重新求解。

```powershell
Set-Location 'H:\CodeX\XunAeroTunnel'
$env:PYTHONPATH = "$env:LOCALAPPDATA\AeroTunnel\post-libs"
$python = 'F:\Anaconda\python.exe'
& $python .\tools\verify_stock.py
& $python .\run_cayman.py --case underbody --check-only
# & $python .\run_cayman.py --case underbody
```

复跑时会检查 `underbody-archive.json`，在 WSL 的 `~/aero-runs` 新建目录，读取初场、网格、字典、几何参数与底盘高度配对数据，舍弃存档终场。`READY` 表示通过试算启动检查。完整复跑将新建报告目录，默认入口仍指向本次归档。

需要调整代码时按以下顺序操作。运行脚本的起点均为项目根目录。

1. Windows 生成几何时使用上面的 Python 环境。依次运行 `tools/cayman_geometry.py`、`tools/calibrate.py`、`tools/underbody.py`。已有与原始文件匹配的 `work/geometry` 与 `work/stock` 时可直接运行最后一个脚本。
2. 在 AeroUbuntu 项目目录执行 `source /usr/lib/openfoam/openfoam2412/etc/bashrc` 后运行 `python3 tools/floor_mesh.py`，记下 CASE 目录名。Windows 运行 `tools/stock_repair.py`，参数为该目录名。该修复仅适用于已知缺陷分布，几何或网格变化后需要重新评估。
3. 在已加载 OpenFOAM 的 WSL 终端运行 `python3 tools/stock_run.py ~/aero-runs/新目录名`，可附加 `--check-only` 仅复检。求解成功后在 Windows 运行 `tools/stock_report.py`，参数为新目录名。通过 `tools/verify_stock.py 新目录名` 核对结果。
4. 修改前端时在 `viewer` 目录运行 `npm ci` 和 `npm run build`。回项目根目录运行 `tools/stock_report.py cayman-qv8oi07i` 重新打包，再在 `viewer` 目录运行 `node test.mjs`。脚本用本机 Edge 测试鼠标、图层、测站、导出、窄屏及软件渲染。Three.js [许可](viewer/THREE-LICENSE.txt)随页面内嵌。
