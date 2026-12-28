# XunAeroTunnel · 多车型数值风洞

[开发分支、提交规范与构建](CONTRIBUTING.md)　[历史重建与版本说明](CONTRIBUTING.md#历史来源)

[Codex 对话改装与自动计算](docs/v2/agent-codex.md)　[打开 Cayman S 四片前风刃验收对话](http://127.0.0.1:18762/?chat=chat-735bca47891b4c)

[瞬态 CFD 回放、WebGPU 尾流近似与双车同步](docs/v2/transient-wake.md)　[Cayman S 双车实时演示](http://127.0.0.1:18762/?run=cayman-dpnz8f04&tab=loads&flow=smoke&compare=stock)　[GPU 烟丝录像](work/smoke-transport/Cayman-wake.mp4)　[打开已有瞬态 CFD 回放](http://127.0.0.1:18762/?run=cayman-dpnz8f04&tab=loads&flow=smoke&compare=stock&source=replay)　[OpenFOAM 回放录像](work/smoke-transport/Cayman-OpenFOAM.mp4)

[右侧三维视图、GPU 快捷操作与同级导航](docs/v2/workbench-right-scene.md)　[打开工作台](http://127.0.0.1:18762/?run=flow-15d8d05b19544c&tab=loads)

[P11–P13 · 双车同步、四轮响应与改装件动态间隙](docs/v2/gpu-p11-p13-implementation.md)　[进入车辆动态](http://127.0.0.1:18762/?run=flow-15d8d05b19544c&tab=lines)　[动态复验](docs/v2/gpu-p1213-motion.csv)　[CPU 与 CUDA 对照](docs/v2/gpu-p1213-clearance.csv)

[P8–P10 · WebGPU 烟雾、车辆动态与改装工程预览](docs/v2/p8910.md)　[打开流场与车辆动态](http://127.0.0.1:18762/?run=flow-15d8d05b19544c&tab=lines)　[打开改装工程预览](http://127.0.0.1:18762/?run=flow-15d8d05b19544c&tab=parts)　[75 组动态复验](docs/v2/p910-physics.csv)

[CPU 与 GPU P5–P7 · 并行建网、异步 AmgX 与任务调度](docs/v2/p567.md)　[15 个算例实测](docs/v2/p56-solver.csv)　[批次对照](docs/v2/p7-batch.csv)

[GPU P4 · AmgX 接入与智能调度](docs/v2/p4-amgx.md)　[四后端风洞实测](docs/v2/p4-amgx.csv)

[GPU P0–P3 使用与验证](docs/v2/gpu-workbench.md)　[打开三维流场面板](http://127.0.0.1:18762/?run=flow-15d8d05b19544c&tab=lines)　[15 个算例积分对照](docs/v2/gpu-post.csv)　[GPU 渲染性能](docs/v2/gpu-render.csv)　[装配预检](docs/v2/gpu-fit.csv)

[单工作台 P0–P3 使用与验收](docs/v2/single-workbench-implementation.md)　[暖白工作台与五区实测](docs/v2/workbench-warm-review.md)　[设计图与实测对照](docs/v2/workbench-visual-review.md)　[进入空力分析](http://127.0.0.1:18762/?run=flow-15d8d05b19544c&tab=loads3d)　[进入多件装配](http://127.0.0.1:18762/?run=flow-15d8d05b19544c&tab=parts)

[分区下压力、效率与轴荷平衡](docs/v2/region-efficiency.md)　[GR86 空力效率](http://127.0.0.1:18762/?run=flow-15d8d05b19544c&tab=efficiency)　[Cayman S 轴荷](http://127.0.0.1:18762/?run=cayman-l_k0qul9&tab=balance)　[15 个算例与 24 组对比](docs/v2/efficiency-evidence.csv)

[分区阻力、尾流与分离迹象](docs/v2/region-wake.md)　[GR86 三维分区对比](http://127.0.0.1:18762/?run=flow-15d8d05b19544c&tab=regions)　[Cayman S 尾流对比](http://127.0.0.1:18762/?run=cayman-l_k0qul9&tab=wake)

在「气动载荷 → 分区与效率」选择同车型、同工况的参照方案。点选车身、散点图或表格，查看各部位的下压力变化、阻力代价和前后轴贡献。也可查看逆剪切与尾流截面，导出各项差值。

[整车 Cd、CdA 与阻力分解](docs/v2/vehicle-drag.md)　[15 个算例核验表](docs/v2/drag-evidence.csv)　[GR86 对比](http://127.0.0.1:18762/?run=flow-15d8d05b19544c&tab=drag)　[Cayman S 对比](http://127.0.0.1:18762/?run=cayman-l_k0qul9&tab=drag)

在「气动载荷 → 阻力分解」核对压力与黏性阻力，查看原车和改装的差值。在「车速曲线 → 性能工作台」查看 Cd、CdA 曲线和导出数据。

[P22–P24 姿态、侧风与悬架](docs/v2/p22-p24-implementation.md)　[GR86 姿态工作台](http://127.0.0.1:18762/?run=flow-gr86-001&tab=ride)　[Cayman S 姿态工作台](http://127.0.0.1:18762/?run=cayman-qv8oi07i&tab=ride)

在「车速曲线 → 性能工作台 → 姿态与侧风」设置车高、俯仰、偏航或固定横风。可按车速输入轴行程，或输入整轴刚度回放历史载荷。预览和预检均不启动求解。变姿态 CFD 为独立 CPU 试验，具备相同工况实算点时才显示气动力。

[P19–P21 性能工作台说明](docs/v2/p19-p21-implementation.md)　[GR86 多车速性能](http://127.0.0.1:18762/?run=flow-gr86-001&tab=performance)　[Cayman S 多车速性能](http://127.0.0.1:18762/?run=cayman-qv8oi07i&tab=performance)

打开「车速曲线 → 性能工作台」，选择原车、历史方案或当前草稿。实心点显示 CFD 结果，虚线显示估算。需要风机与常规零件共同求解时，选择「联合风道 → 多车速 CFD」，先核对预检预算。

[P16–P18 使用与验证](docs/v2/p16-p18-implementation.md)　[GR86 风道试验对照](http://127.0.0.1:18762/?run=flow-gr86-001&tab=parts&device=1&proof=proof-bbca08ee16fa52)　[Cayman S 风道装配](http://127.0.0.1:18762/?run=cayman-qv8oi07i&tab=parts&device=1)

在「任务中心 → 收敛」回放多窗口载荷，在「改装装配 → 风道」预检车底净空与气幕覆盖。主动装置采用独立稳态试验，当前停机与联动对照仍有收敛警告，只供趋势筛选，未写入正式算例库或训练集。

[双车三方案复盘](http://127.0.0.1:18762/?tab=projects)　[P13–P15 使用与验证](docs/v2/p13-p15-implementation.md)

[仿真任务中心](http://127.0.0.1:18762/?tab=jobs)　[双视图与工程报告](http://127.0.0.1:18762/?tab=engineering)　[导入自定义 STL](http://127.0.0.1:18762/?tab=parts)　[P10–P12 操作与验证](docs/v2/p10-p12.md)

在「改装装配」中选择 **自定义 STL → 导入 / 件库**，指定模型单位、轴向和安装区域。系统按当前车型重新定位支架，几何检查完成后显示预览。每套方案可组合多个模板件与自定义 STL 实例，单个 STL 仍要求封闭实体。进入「压力对比」可选择已发布 A、B 算例，查看原始 Cp、匹配区域 ΔCp 和分区压差，导出带来源与质量警告的离线工程报告。

[GR86 单尾翼与原车实算](docs/gr86-wing.md)　[导入车型与批量求解](docs/vehicles.md)　[下压力数据与质量检查](docs/vehicle-results.md)　[查看 GR86 与 Cayman 对比](http://127.0.0.1:18762/?run=flow-gr86-001&reference=cayman-qv8oi07i&split=1)

[直接调试 GR86 装配](http://127.0.0.1:18762/?run=flow-gr86-001&tab=parts)　[三维实时装配](docs/v2/assembly-editor.png)　[扩散器近景](docs/v2/assembly-detail.png)　[零件组合与底栏高度操作](docs/v2/operations.md#改装装配与底栏高度)

**改装装配** 支持按车型定位单尾翼、后扩散器和前风刃。勾选零件、拖动滑块或输入有效数值就能在上方车模看到橙色改装件。点「聚焦」查看安装位置，点「复位」回到整车。调参只生成本地几何草稿。点击 **计算并对比** 后默认与同车型原车比较，也可以选择该车的已完成装配为参照。完成核验后自动显示前后轴载荷、总下压力和阻力的变化与判断。

新导入车型可以立即调参。首次计算并对比时，后端保存原车和后续装配的依赖关系。提交成功后可以关闭浏览器。原车取消或失败时，后续装配停止。

[多车、多方案、多速度工作台](http://127.0.0.1:18762/?tab=fleetLab)　[使用说明与验证记录](docs/v2/p7-p9.md)

右侧顶部可切换已登记的车型，导入 GLB、OBJ 或 STL。选择“多车对比”查看实际载荷、同车方案差值和缺项。装配区的“迁移与检查”可将一组设计参数重新适配到另一辆车。

[![Cayman S 与 GR86 的三维压力图](docs/v2/vehicle-split.png)](docs/vehicle-results.md)

## 当前版本 · 改装 Agent 与本机三维工作台

[新版使用与运维](docs/v2/operations.md)　[验收记录](docs/v2/validation.md)　[对话与三维分屏实景](docs/v2/chat-workspace.png)　[展开历史（示例会话）](docs/v2/chat-history.png)　[历史菜单](docs/v2/chat-menu-example.png)

工作台使用 WSL2 Docker Engine、PostgreSQL 17、pgvector 和 SeaweedFS。桌面默认左侧对话占 30%，右侧风洞占 70%。拖动分隔线可调整并记住宽度，双击恢复默认比例。

工作台首次打开跟随系统深浅色。点击右上角「导出」旁的月亮或太阳切换主题，浏览器会记住选择。窄屏进入对话后，主题按钮在「返回风洞」旁边。切换时保留三维视角、对话草稿和压力色标。

拖动三维区下方的横向分隔线可调整数据区高度，双击恢复当前标签的默认高度。每个标签分别记忆设置，窗口缩放时按可用高度调整。手机竖屏的 A/B 视图上下排列，横屏并排显示。

点最左侧的侧栏图标展开历史，当前对话和输入框仍可使用。收起时保留 48 px 图标栏，可直接新建或搜索。点击会话后历史保持展开，刷新会记住开合状态。输入框的「＋」可导入 PDF、Markdown 或打开本地资料库。空间不足时点「返回风洞」恢复三维区。已打开的旧页面请按 Ctrl + F5 刷新。

双击 [Open-Workbench.cmd](Open-Workbench.cmd)，或在服务已启动时[打开工作台](http://127.0.0.1:18762/)。在左侧选择 Codex 后输入下面的要求即可开始。仅修改零件时默认显示装配预览。

> 给原车加一片尾翼，翼展 1400 mm、弦长 300 mm、攻角 6°，计算并与原车比较前后轴下压力和阻力。

[使用说明](docs/workbench-guide.md)　[改装试算数据与限制](docs/workbench-results.md)　[验收与开发说明](docs/workbench-acceptance.md)　[改装报告总表](results/agent-plan/summary.html)　[打开单翼算例](http://127.0.0.1:18762/?run=cayman-dpnz8f04)

- 2011 Cayman S 保留原基线，支持单独或组合装配尾翼、后扩散器、前风刃。新导入车型目前支持整车求解。
- 本机 V2 注册 124 个 MCP 工具，其中 113 个可由对话 Agent 调用，另 11 个由工作台管理。预览、建网和求解相互区分。已核验的同装配同工况结果可复用。
- Cayman S 在 108 km/h 下，单片尾翼使整车升力减少 173.51 N，后轴增载 202.01 N，前轴减载 28.50 N，阻力增加 49.35 N。改装车仍有 170.61 N 净升力。**仅作试算趋势筛选，残差与网格检查有警告，未经实车验证。**

[![单翼工作台](results/agent-plan/wing-mvp.png)](results/agent-plan/wing-comparison.png)

本机模型、已算档案、依赖及会话数据库不进 Git。旧的离线入口与可编辑工作台可同时使用。

## 原车归档 · 987.2 原模型底盘高度

双击 `Open-Cayman.cmd` 或打开[三维风洞](results/cayman-qv8oi07i/Cayman.html)。左键拖动旋转，滚轮缩放。点击「底盘气流」观察车底，点右侧柱形图定位测站。两种表面模式为「压力 Cp」和「表面网格」。数据来自本机 OpenFOAM 试算，尚未通过工程验收。

- [底盘高度、流量、数值诊断和复跑步骤](UNDERBODY.md) · [试算数据](results/cayman-qv8oi07i/summary.json) · [逐步载荷](results/cayman-qv8oi07i/iterations.csv)
- [车底速度采样](results/cayman-qv8oi07i/underbody.csv) · [底板高度核验](results/cayman-qv8oi07i/height_checks.csv) · [封闭 STL](results/cayman-qv8oi07i/geometry.zip) · [原始算例](results/cayman-qv8oi07i/case.zip)
- 默认复跑参数为 `--case underbody`。复核[历史 112 mm 试算](STOCK.md)请指定 `--case stock`。本机模型与报告按项目设置留在本地。

---

## 第一阶段 · 尺寸校正前的历史试算

本机已用同一份 2011 Cayman S OBJ 完成两套全车三维 OpenFOAM 试算，各 500 步。此阶段用于核对几何处理、建网、求解和载荷统计。**两套结果都尚未收敛，车模尺寸也需要校正，不能作为实车性能或改装收益的依据。**

## 查看结果

直接打开 [双网格对照页](results/index.html)。点击车图查看静态压力和中央纵剖面，点击「旋转三维结果」查看第 500 步车身表面压力系数和流线。三维报告可离线查看，旋转功能需要 WebGL。没有 WebGL 时可展开静态压力图。

| 算例 | 三维报告 | 逐步载荷和残差 | 复核数据 | OpenFOAM 算例 |
|---|---|---|---|---|
| 无棱柱层 | [报告](results/cayman-k1kvo_ro/Cayman.html) | [CSV](results/cayman-k1kvo_ro/iterations.csv) | [JSON](results/cayman-k1kvo_ro/summary.json) | [ZIP](results/cayman-k1kvo_ro/case.zip) |
| 增加近壁层 | [报告](results/cayman-oMriZpWU/Cayman.html) | [CSV](results/cayman-oMriZpWU/iterations.csv) | [JSON](results/cayman-oMriZpWU/summary.json) | [ZIP](results/cayman-oMriZpWU/case.zip) |

在 ParaView 中查看全场时，先将一个 ZIP 完整解压到独立目录，打开其中的 `cayman/Cayman.foam`，选择时间 500 并应用。归档保存初始场、最终网格、重构终场、字典、表面几何、切面、流线、壁面 VTK、函数对象数据及日志。中间步只记录载荷、残差和边界通量。WSL 的原始运行目录在 `/home/aero/aero-runs/` 下，以报告中的算例 ID 区分。

## 试算结果

第 401–500 步的算术平均值如下。单元数、标准差、y⁺ 及耗时均单独统计。稳态迭代序号不代表物理时间。

| 指标 | 基础网格 | 增加近壁层 |
|---|---:|---:|
| 体单元 | 658,649 | 891,800 |
| Cd | 0.30397 | 0.30495 |
| Cl | +0.14417 | +0.13162 |
| 阻力 / N | 348.1 | 349.2 |
| 向上升力 / N | 165.1 | 150.7 |
| 前轴气动增载 / N | −29.4 | −27.2 |
| 后轴气动增载 / N | −135.7 | −123.6 |
| 升力标准差 / N | 14.5 | 31.6 |
| 车身平均 y⁺ | 461.3 | 154.0 |
| 车身和轮面 y⁺ 在 30–100 的面积占比 | 1.6% | 21.1% |
| 末百步最大边界相对流量不平衡 | 3.50×10⁻⁷ | 2.14×10⁻⁷ |
| simpleFoam 求解耗时 / s | 214.4 | 282.1 |

两组的阻力均值相差约 1.1 N，升力均值相差约 14.4 N。加层算例末百步升力在 99.9–205.9 N 之间振荡。第二组还调整了贴体控制和轮胎接地处网格，这些差异不能归因于某一个参数，也不足以证明网格无关性。

## 在本机复跑

Windows 使用 Python 3.12、现有 Anaconda 和 `%LOCALAPPDATA%\AeroTunnel\post-libs` 中的后处理库。相关版本见 [requirements-windows.txt](requirements-windows.txt)。求解环境为 WSL2 的 AeroUbuntu、普通用户 aero、OpenCFD OpenFOAM v2412、8 个 MPI 进程。

在 PowerShell 运行以下命令可核验文件并复检加层网格。完整求解时，取消最后两行中所选算例前的注释。

```powershell
Set-Location 'H:\CodeX\XunAeroTunnel'
$python = 'F:\Anaconda\python.exe'
& $python .\tools\verify_results.py
& $python .\run_cayman.py --case layered --check-only
# & $python .\run_cayman.py --case layered
# & $python .\run_cayman.py --case coarse
```

- `verify_results.py` 在本地核对源文件、ZIP 哈希与 CRC、五个表面文件、原始载荷、轴荷平衡、统计量、网页数据及链接。它不判定物理可信度。
- `--check-only` 会依据 [archives.json](archives.json) 校验归档，在 WSL 新建目录，仅解出 `0`、`constant`、`system` 和 `geometry.json`，再次检查网格。在控制台看到 `READY` 表示可以按试算模式启动求解，详细诊断在输出目录的 `log.quality` 和 `log.extended`。两套归档都已通过这一步，已知的凹单元失败仍按试算保留。
- 省略 `--check-only` 时执行分区、势流初始化、500 步求解、重构和后处理。要复跑第一阶段加层网格请明确选择 --case layered。结果写入新的 `results/cayman-…` 目录，原始对照页仍指向最初两次计算。Windows 启动器已测试到独立解包与复检。两次完整求解由 WSL 的 `tools/cayman_solve.py` 和 Windows 的 `tools/report_cayman.py` 分步完成。
- 本机模型、报告、归档和缓存默认被 `.gitignore` 排除。只复制代码时需另行准备本机输入或匹配的归档。没有上传模型或结果。

## 几何来源与简化

只读取 `model/Porsche_Cayman_S_2011/Porsche_Cayman_S_2011.obj`，原始文件保持不变。其 SHA-256 为 `409eb324e1f0d8afd8ee293211d3e6467a973061665f5400166b46cc58ad36d8`。根据本次下载记录，模型署名为 [Nieve5677 · Porsche Cayman S 2011](https://sketchfab.com/3d-models/porsche-cayman-s-2011-be2ffcfb789a40c5b8ebaa23c880caf6)，页面许可为 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。本地 OBJ 未附许可元数据，文件哈希只用于追踪本地版本。

1. 按 [2011 Cayman 产品手册第 63 页](https://www.stuttcars.com/wp-content/uploads/2021/05/Cayman-987.2-2011-01-EN.pdf#page=63) 的 4.347 m 车长等比缩放。由原文件四个轮胎组测得轴距约 2.566 m，比标称 2.415 m 长约 151 mm（6.25%）。原始外包络高约 1.359 m。保留模型比例和轮心平面位置，没有单独拉伸轴距。
2. 提取外壳后存在 13,370 条开边。以 8 mm 栅格封闭、填充和平滑，简化底盘、轮拱、进气口和冷却通道。车身形成 219,676 个三角面。按轮胎包络重建四个光滑轮体，不解析轮辐运动。未加入改装件或主动尾翼动作。
3. 胎半径约 346 mm，宽约 253.5 mm。轮胎压入地面 9 mm，按有效半径设置约 89.02 rad/s 的旋转壁面。每个 STL 单独通过 `surfaceCheck -checkSelfIntersection`。迎风投影面积在每米 1000 和 2000 像素时分别约 2.12044 和 2.12084 m²，系数使用 2.120838 m²。

## 工况和符号

- 车头朝 −X，来流与地面速度沿 +X，均为 30 m/s（108 km/h），偏航 0°。竖直向上为 +Z。计算域为 X ∈ [−16, 28.8] m，Y ∈ [−10, 10] m，Z ∈ [0, 10.4] m，迎风阻塞比约 1.02%。
- 全车外流场，稳态不可压缩 RANS，SIMPLE，k-ω SST，壁面函数。入口湍流强度 1%，长度尺度 0.05 m。密度 1.2 kg/m³，运动黏度 1.5×10⁻⁵ m²/s，动压 540 Pa。出口表压为零，顶面和侧面使用对称边界。
- 积分范围包括车身与四轮，不计地面。Cd = Fx/(540 A)，Cl = Fz/(540 A)。OpenFOAM 输出运动学压力，图示 Cp = p/450。压力色标固定在 −1.5 至 1，流线显示到 X = 4.5 m。
- 以轴距中点的地面投影为力矩原点，L 为模型轴距，My 为绕 +Y 的俯仰力矩。前轴气动增载为 −Fz/2 − My/L，后轴为 −Fz/2 + My/L。负值表示减载，不包含车辆静载、悬架和轮胎响应。

## 网格修复记录

优先使用前面的归档复跑命令，它保留已修复的最终网格。下面的过程用于追溯建网，单独执行初始建网脚本不会自动复现所有人工筛选。

- Windows 中的 `tools/cayman_geometry.py` 核验固定的源文件哈希，首次提取外壳后把中间文件和五个 STL 放在 `work/geometry`。已有 `shell.npz` 时使用本地采样缓存。
- 在 WSL 加载 `/usr/lib/openfoam/openfoam2412/etc/bashrc` 后，`tools/cayman_case.py` 创建独立的 Linux 目录，调用 `blockMesh` 和 `snappyHexMesh`。加 `--layers` 请求四层棱柱。`tools/cayman_solve.py` 实现检查和求解，原始流程通过 `--mesh` 读取已有建网目录，并显式选择 `--pilot` 以保留凹单元告警。归档复跑由 `tools/replay.py` 读取已冻结的初始场和字典。
- 基础网格从 657,753 个单元起步。回退一次范围过大的分解试验后，用 `tools/repair.py` 和 OpenFOAM 的 `cellDecomposer` 对 196 个低行列式单元局部分解，最终为 658,649 个单元。见 [原始检查](results/cayman-k1kvo_ro/logs/log.checkMesh) 与 [最终检查](results/cayman-k1kvo_ro/logs/log.extended)。
- 加层网格从 892,149 个单元起步，车身实际平均约 3.32 层。使用 `tools/join_cells.py` 把 168 个低行列式单元并入共享面面积最大的合格邻居。剩余小单元集中在接地缝隙，逐轮用 `topoSet` 对当轮 `underdeterminedCells` 取反，再以 `subsetMesh -overwrite -patches "(fl fr rl rr)" fluid` 收紧轮胎接地区域。五轮分别去除 77、78、16、8、2 个流体单元，共 181 个，最终为 891,800 个单元。这一局部处理改变了离散接地边界，不能用于推断真实轮胎变形。
- 加层网格的 [首次检查](results/cayman-oMriZpWU/logs/log.premerge)、[合并后检查](results/cayman-oMriZpWU/logs/log.join1)、`log.step1` 至 `log.step4` 和 [最终检查](results/cayman-oMriZpWU/logs/log.extended) 记录各阶段。`stages.json` 只记录脚本调用，部分检查曾重试，不能将其中各阶段加总为端到端耗时。

## 当前验收边界

两套网格的 `checkMesh -allTopology -meshQuality` 均报告单一连通域和 Mesh OK。`-allGeometry` 扩展检查仍分别标记 16,653 和 29,995 个凹单元。两套均有相邻单元共享多个面的提示，加层网格另有 6 个面涉及非连续共享点。见 [加层质量检查](results/cayman-oMriZpWU/logs/log.quality)。归档均带 `PILOT_ONLY.txt`。

检查第 500 步全域 p、U、k、ω 均为有限值。按每步有量纲力和力矩反算系数，与 OpenFOAM 输出的最大绝对误差小于 10⁻⁹。边界净流量很小，仍需单独检验求解稳定性。

本项目暂取末百步初始残差中位数目标为 p < 10⁻⁴、其他变量 < 10⁻⁵。两段相邻百步的 Cd 均值漂移绝对值目标 ≤ 0.001，标准差 ≤ 0.002。Cl 和前后轴升力系数的相应目标为 0.003 和 0.005。两组均未通过整体验收。下一步应先校正轴距、车高、车底和接地几何，提高近壁网格覆盖率，复核凹单元与载荷振荡，再开展网格、计算域及实测对标。
