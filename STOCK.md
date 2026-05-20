# 历史算例 · 987.2 Cayman S · 112 mm 离地假设

这是 112 mm 假设下的旧试算，车底已在[当前版本](UNDERBODY.md)中按原始 OBJ 重建。双击 `Open-Cayman.cmd` 将进入当前版本。旧数据只用于复核处理过程。

[打开 112 mm 历史算例](results/cayman-lsv1ipbs/Cayman.html)。新版查看器只显示末步压力 Cp 和求解表面网格，附带重新从旧速度场提取的车底测站。14 排种子共记录 209 条轨迹，其中 11 条穿过车底的三个判定位置。旧版的[校正 OBJ](stock-geometry/Cayman-S-2011-calibrated.obj) 及[网格输入](stock-geometry/CFD.zip)仅供追溯。

## 几何来源

唯一输入为用户提供的 Porsche_Cayman_S_2011.obj，文件未改写，来源按下载记录标注为 [Nieve5677](https://sketchfab.com/3d-models/porsche-cayman-s-2011-be2ffcfb789a40c5b8ebaa23c880caf6) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。本次变更包括分段形变、轮组定位、法线重算及 CFD 体表简化，见 [署名和文件摘要](stock-geometry/attribution.json)。

| 项目 | 旧版输入或几何 | 校正目标 | 依据 |
|---|---:|---:|---|
| 车长 | 4347 mm | 4347 mm | [保时捷手册第 63 页](https://www.stuttcars.com/wp-content/uploads/2021/05/Cayman-987.2-2011-01-EN.pdf#page=63) |
| 车宽 / 含镜 | 旧封闭表面约 1844 / 2084 mm | 1801 / 1952 mm | 同上 |
| 车高 | OBJ 约 1359 mm | 1306 mm | 同上 |
| 轴距 | 2566 mm | 2415 mm | 同上 |
| 前 / 后轮距 | 约 1500 / 1561 mm | 1486 / 1528 mm | [Excellence 技术数据](https://www.excellence-mag.com/resources/specs/221)，与[厂方英制表](https://pnr-prd2-pub1.newsroom.porsche.com/dam/jcr%3Aea46da02-7daa-4da9-9612-bed398da833e/2011_Cayman_Specifications.pdf.PDF#page=2)一致 |
| 前 / 后轮胎 | 原模型两轴同尺寸 | 235/40 ZR18 与 265/40 ZR18 | [保时捷北美规格表](https://pnr-prd2-pub1.newsroom.porsche.com/dam/jcr%3Aea46da02-7daa-4da9-9612-bed398da833e/2011_Cayman_Specifications.pdf.PDF#page=2) |
| 简化车身最低点 | 约 164 mm | 112 mm | 采用 [Excellence](https://www.excellence-mag.com/resources/specs/221) 标准悬架值作为假设，未测量实车 |

分段单调三次插值调整车长、轮拱、车宽和高度，前后悬分配沿用模型比例。轮胎按标称尺寸重建，以名义半径减 9 mm 得到等效滚动半径，接地边缘局部向下延伸以减少极窄空气缝隙。车身最低点近似代替整车离地间隙。车底、轮拱、冷却通道和胎面仍有简化，未加入改装件、尾翼动作或真实载荷下的悬架形变。尺寸符合选定参考值并不代表拥有原厂 CAD 精度。

## 计算条件和网格

计算域 44.8 × 20 × 10.4 m。30 m/s、零偏航，移动地面，四轮旋转壁面，1.2 kg/m³，运动黏度 1.5×10⁻⁵ m²/s。投影参考面积两档结果分别为 2.057962 和 2.057298 m²，采用后者。前后轴增载按 2.415 m 轴距与地面轴距中点力矩计算。负值代表气动减载。

采用 OpenCFD v2412、12 进程、SIMPLE、稳态 k-ω SST。以势流初始化，动量对流项改为 65% 受限梯度线性迎风与 35% 一阶迎风混合，压力松弛系数 0.20，速度及湍流方程 0.48。数值耗散有所增加，因此不将和旧算例的差异归因于尺寸校正或实际改装。

试验过三种层厚设置。最终保留四层请求，增长率 1.28，末层相对厚度 0.215，车身平均约 3.05 层。初始 805,234 个单元，发现 198 个低行列式单元与 24 个低插值权重面。第一轮局部合并后有三个面未通过四面体检查。回到原网格，为相关的三个单元重新选取邻居后再次合并，保留 805,036 个单元。详见 [初检](results/cayman-lsv1ipbs/logs/log.checkMesh)、[第一次合并](results/cayman-lsv1ipbs/logs/log.join1)、[改选邻居后](results/cayman-lsv1ipbs/logs/log.join2) 和 [有限体积检查](results/cayman-lsv1ipbs/logs/log.quality)。

有限体积检查仅有一个连通域并返回 Mesh OK。最大非正交角 56.98°，最大偏斜度 2.474。扩展几何检查仍有 28,121 个凹单元，另有多共享面和两个翘曲面的提示，见 [log.extended](results/cayman-lsv1ipbs/logs/log.extended)。凹单元绝对数下降，但占比约 3.49%，旧加层网格约 3.36%。不能据此声称全部网格指标均改善。

## 本轮结果与验收

[逐步统计](results/cayman-lsv1ipbs/iterations.csv)　·　[完整数据](results/cayman-lsv1ipbs/summary.json)　·　[压力图](results/cayman-lsv1ipbs/pressure.png)　·　[速度切面与载荷曲线](results/cayman-lsv1ipbs/velocity.png)

本轮求解耗时 395.4 秒。14 排共 210 个种子成功记录 209 条轨迹，页面只绘制实际得到的轨迹。压力视图共 67,227 个顶点、133,247 个三角形。

| 第 901–1000 步 | 均值 | 样本标准差 | 相对上百步的均值变化 |
|---|---:|---:|---:|
| Cd | 0.274080 | 0.000960 | −0.001102 |
| Cl | 0.157209 | 0.003355 | −0.001183 |
| 阻力 / N | 304.49 | 1.07 | −1.22 |
| 向上升力 / N | 174.65 | 3.73 | −1.31 |
| 前轴气动增载 / N | +8.63 | 0.70 | +0.37 |
| 后轴气动增载 / N | −183.28 | 3.66 | +0.95 |

末百步最大相对流量不平衡约 1.30×10⁻⁸，各步系数与单独积分力反算结果的绝对差均小于 10⁻¹⁰。车身与四轮 y⁺ 在 30–100 内的面积占比从上一加层网格的 21.1% 升至 60.9%，车身平均 y⁺ 从 154 降到 113。该区间为本项目目标。局部异常仍需查看体场。

**整体尚未达标。** 总升力和前后轴升力系数均满足均值漂移 ≤ 0.003、标准差 ≤ 0.005 的要求。Cd 标准差小于 0.002，漂移绝对值 0.001102 略超 0.001。末百步压力初始残差中位数 1.38×10⁻³，目标低于 10⁻⁴。除 ω 外其余方程也未全部达到 10⁻⁵ 目标。优先复查轮拱凹单元、尾流非定常性、计算域与网格敏感性，再与实测对照。禁止将本轮与旧算例的 Cd 差值解读为改装收益。

## 复核与重复求解

在本机 PowerShell 中进入 `H:\CodeX\XunAeroTunnel`。原始模型、后处理依赖、前端构建结果和算例包都在本机。最后一行会在新的 WSL 目录中重算 1,000 步。前两行仅验证现有结果并复查解包网格。

```powershell
& 'F:\Anaconda\python.exe' .\tools\verify_stock.py cayman-lsv1ipbs
& 'F:\Anaconda\python.exe' .\run_cayman.py --case stock --check-only
& 'F:\Anaconda\python.exe' .\run_cayman.py --case stock
```

- 启动器核验 `stock-archive.json`，读取 0、constant、system 与 geometry.json。不会将归档终场用作初场。完成时输出新的 results 目录。实跑由 WSL 求解和 Windows 后处理分步执行，快捷复跑入口另做独立解包复检。
- 涉及源几何时，Windows 先加载 `$env:PYTHONPATH="$env:LOCALAPPDATA\AeroTunnel\post-libs"`。按顺序运行 `tools/cayman_geometry.py`（已有旧封闭表面时跳过）、`tools/calibrate.py` 和 `tools/export_stock.py`。依赖见 requirements-windows.txt。
- 从头建网时在 AeroUbuntu 的项目根目录加载 `source /usr/lib/openfoam/openfoam2412/etc/bashrc`，运行 `python3 tools/stock_mesh.py`，记录新的 CASE 名。Windows 运行 `tools/stock_repair.py` 加该目录名，匹配已知缺陷分布时复现局部合并。新网格需独立复核，在 WSL 运行 `python3 tools/stock_run.py ~/aero-runs/新目录名`，最后 Windows 运行 `tools/stock_report.py` 加目录名。初始算例采用这套流程分步执行，修复脚本封装了两次实际合并操作。
- 更改前端时，在 viewer 目录运行 `npm ci` 和 `npm run build`，再运行 `tools/stock_report.py cayman-lsv1ipbs` 更新内嵌页面。测试命令为 `node test.mjs ../results/cayman-lsv1ipbs/Cayman.html`，在独立 Edge 测试窗口检查鼠标、图层、下载、窄屏和软件渲染。Three.js 的许可随页面内嵌，见 [许可文件](viewer/THREE-LICENSE.txt)。
