# 工作台对话接入 Codex 和 MCP

打开[本机工作台](http://127.0.0.1:18762/)，在左侧输入框下方点「本地 Qwen」或「本地规则」，选择 **Codex**。模型选择保存在当前浏览器标签页，刷新后保留。切回本地可继续原会话。既有的单次外部资料问答保持独立。

![模型菜单](agent-codex-menu.png)

## 开始使用

- 查现有数据可以问「读取当前 GR86 的已核验气动结果，给我前后轴下压力和风阻」。
- 批量预检可以问「对当前组合预检 60、90、108、120 和 150 km/h，需要新算几个工况？只预检」。
- 在左侧选 Codex，右侧选择车辆和要修改的装配。模型识别改装要求，工作台合并当前草稿、核对车型和参数，调用 MCP 生成实际几何。明确要求在标准工况计算时自动提交。只改零件时预览，数量含糊时先追问。
- 取消、批次计算、强制重算、资料管理以及直接输入的写入命令等仍按原规则确认。待确认操作会随下一条消息失效。
- 输入框下方的 **MCP** 目录支持搜索、筛选和插入可编辑的命令。直接输入 `/mcp job_list`、`/mcp result_get`、`/mcp study_list` 或 `/mcp view_set_camera {"preset":"rear"}` 即可本机调用，使用本地模型时也能用。星号表示必填字段。
- 展开回复的「工具调用」可核对参数、结果摘要、状态和耗时。任务和批次可从回复进入对应日志或曲线。算例数值请核对原始结果和质量警告。

## 从一条对话完成装配和试算

选择[已求解的 Cayman S 单尾翼版](http://127.0.0.1:18762/?run=cayman-dpnz8f04)，在输入框下方选择 Codex。使用下列第一条指令可以复现本次验收。再次请求相同装配和工况时优先复用已核验结果。

| 输入 | 工作台行为 |
| --- | --- |
| 保留尾翼，前风刃改为左右各两片，其他参数默认。按 108 km/h 计算并与当前方案对比，显示三维压力。 | 从当前已求解方案继承尾翼，装四片前风刃，参照为单尾翼版。校验通过后自动提交一次或复用 |
| 增加一对前风刃，对比下压力变化 | 询问是否允许计算，可直接回复“开始计算”“只用已有结果”或“只预览” |
| 把前风刃改为一对，只预览 | 左右各一片，检查装配并显示网格，不提交求解 |
| 把前风刃数量改成 2 | 先问总数还是每侧数量，可直接回复“左右各一片”或“每侧两片”。中途更换装配或参照后需重述 |
| 尾翼翼展改为 1450 mm，攻角改为 8 度 | 修改两个参数，保留其余参数与其他零件，先看预览 |
| 把后扩散器导流片改为 3 片，计算并和原车对比 | 按本车型原车参照提交标准工况 |
| 按当前装配计算并与工作台已选参照对比，只使用已有结果，不新增求解 | 启用仅复用模式，没有匹配结果就停止 |
| 开始计算，和原车对比 | 将已预览的当前组合提交，若用户未指定参照则默认原车 |

### 自动执行的范围

- 适用于本机已登记、具备原车基线且通过装配检查的车型。单车标准工况为 108 km/h、零偏航，移动地面、旋转车轮。多车速、偏航和主动装置继续走各自的预检与确认流程。
- 前风刃支持左右对称或单侧，每侧 1 至 2 片。尾翼和扩散器支持现有参数。已装配的自定义 STL 可以修改已有安装参数。自由造型需要先制作并导入 STL。当前未提供任意文字到 CAD 的建模器。
- 专用流程通过 `template_list` 读取模板，Codex 提供增量。后端负责车型、参照、单位、范围、增删零件、停用状态和幂等键。完整快照交给 `configuration_apply`。几何检查失败时无法进入求解队列。算例缺失且启用 `reuse_only` 时不会退回新求解。
- 同一请求重试复用原来的请求标识。队列中有同一装配和参照的活动任务时可共享。正常完成后读取已核验的对比结果，数值来自 OpenFOAM 和项目的计算逻辑。
- 任务执行与浏览器保持独立。在回复内点“打开任务日志”查看进度。计算结束时按对话、装配修订、任务、参照和结果编号核对，自动更新这条回复。原装配仍在查看时，工作台显示该算例的表面 Cp 和载荷对比。已切换会话或编辑了新草稿时，保留当前操作。可从原消息点“查看该版本”。失败、取消或中断时只返回真实状态和日志。
- [本次验收对话](http://127.0.0.1:18762/?chat=chat-735bca47891b4c)仅指向本机工作台。临时会话状态和推理上下文不会写入链接。

### 本机实算记录

从 Codex 输入单条指令，MCP 先读取模板，再生成装配并提交一次新求解。实际对话为 [Cayman S 四片前风刃](http://127.0.0.1:18762/?chat=chat-735bca47891b4c)。[三维压力对比](http://127.0.0.1:18762/?run=cayman-jjowxt2t&reference=cayman-dpnz8f04&split=1)使用单尾翼版为参照。

- 任务 `job-67e62fde715f4d`，装配 `asm-359b9dafbbe8c606`，结果 `cayman-jjowxt2t`。1,318,300 个单元，OpenFOAM v2412，12 进程，1000 步，108 km/h，零偏航。载荷取 901 至 1000 步均值。
- 翼展 1400 mm，弦长 300 mm，安装高度 345 mm，攻角 6°。两侧前风刃各两片，弦长 245 mm、外伸 130 mm、角度 9°，两层中心高度分别为 400 和 534 mm。最终壁面检查确认两侧各两层和尾翼支架均保留。
- 下表负下压力表示净升力。差值由未舍入数据计算。

| 方案 | 前轴下压力 N | 后轴下压力 N | 整车下压力 N | 风阻 N | Cd |
| --- | ---: | ---: | ---: | ---: | ---: |
| 原车 | −86.00 | −258.13 | −344.12 | 302.92 | 0.28155 |
| 单尾翼 | −114.49 | −56.12 | −170.61 | 352.27 | 0.32743 |
| 尾翼与一对前风刃 | −95.65 | −66.20 | −161.85 | 352.72 | 0.32784 |
| 尾翼与两对前风刃 | −83.54 | −68.33 | −151.88 | 360.35 | 0.33494 |

从一对增加至两对，前轴下压力增加 12.10 N，后轴减少 2.13 N，整车增加 9.98 N，风阻增加 7.63 N。与单尾翼相比，前轴下压力增加 30.95 N，后轴减少 12.22 N，整车增加 18.74 N，风阻增加 8.08 N。末 50、100、200 步三个统计窗口中，四项差值的方向一致。新装配前轴仍有 83.54 N 向上的净升力。

有限体积网格检查和载荷窗口检查通过，残差与扩展几何检查仍有警告。结果可用于趋势筛选，未通过实车验证。原始证据见[按窗口复算的数据](../../work/agent-flow/audit.json)和[工作台完成画面](../../work/agent-flow/completed.png)。

## 模型及数据范围

- 默认本地处理。Codex 模式使用本机已登录的 Codex CLI 进行联网推理，会消耗所登录账号的用量。选择 Codex 时会显示数据范围。不要把密钥、个人隐私或未经授权的资料粘贴进问题。
- 发给 Codex 的内容包括本次消息、当前车型和装配上下文、近期任务或工况标识、允许调用的工具签名、结果摘要和本会话至多两轮近期 Codex 问答。历史本地聊天、原始模型文件、完整求解日志、资料正文和 MCP 凭据不作为模型上下文。资料搜索可返回索引和本地引用。日志命令直接在本机显示。
- CLI 在独立临时目录运行，采用只读、临时会话和 JSON Schema 输出。模型返回工具名与参数，由本机后端校验、调用项目 MCP 并保存记录。常规工具选择每轮最多执行 4 次模型选定的调用。标准改装流程在校验后直接预览或按明确请求提交。其他需要确认的操作在新轮次执行。直接命令同样经过校验。CLI 失败时会显示错误，不会自动切换模型重试有副作用的操作。
- 现有对话仍使用 PostgreSQL 持久化。原有本地自然语言流程保留，覆盖范围与 Codex 的工具选择能力不同。

## 连接检查

进入模型菜单，点击「重新检测」。本机验收使用 `codex-cli 0.180.0-alpha.5.1`。若登录过期，可在同一个 Windows 用户账户下运行 `codex login`，再检查 `codex login status`。默认使用 Codex CLI 的默认模型。需要设置特定模型时，工作台进程可读取 `AERO_CODEX_MODEL`。如果程序未找到 CLI，可将 `AERO_CODEX_CLI` 设为本机 `codex.exe` 的绝对路径，再重新启动工作台。具体参数见 [OpenAI 非交互模式说明](https://developers.openai.com/codex/noninteractive/)。

## 验收

- 运行 `python -m unittest tests.test_agent_edit tests.test_agent_tools tests.test_fit tests.test_workbench_state` 检查 V2 规划、权限、模板、历史与装配。离线模式用单独的进程运行 `python -m unittest tests.test_workbench`。
- 运行 `node tests/agent-result.cjs chat-735bca47891b4c` 恢复本机验收会话。核对参照、修订、工作台实际载入的场景、压力模式和结论。测试不提交计算。
- 在 GR86 上用真实 Codex 与 MCP 验证数量澄清、仅预览、按工作台已选参照复用历史结果，测试前后没有新增 GR86 求解。Cayman S 另做一次临时试装，验证更改翼展、攻角和扩散器导流片数量时保留前风刃。

- 通过实际工作台对话完成 Codex → MCP `template_get` → Codex 答复，核对 `rear_wing.v1` 默认翼展 1400 mm。确认了历史恢复、模型切换、同车速批次预检、取消待确认操作、目录搜索与窄屏显示。
- `tests/test_agent_tools.py` 使用模拟工具返回检查确认参数、拒绝重复执行、视图绑定、范围隔离、凭据过滤和完整目录分类。`node tests/agent-tools.cjs` 执行只读浏览器检查。可选的 `--smoke` 模式会调用真实 Codex，在当前工作台创建一段测试对话并归档。
- 目录来自实际 MCP 服务的 `tools/list`。验收覆盖完整分类和代表性链路。没有逐个执行所有写操作。

## 工具权限

本机实际注册 124 个工具，对话开放 113 个。最新目录可在工作台工具列表和本机 `/api/agent/tools` 查看。以下分类针对常规工具调用。单车标准工况的自然语言装配按上文的专用规则执行。

### 可直接查询（71）

| 工具 | 用途 |
| --- | --- |
| `artifact_get` | 获取受控文件引用 |
| `artifact_list` | 列出归档、CSV、STL、数据和报告 |
| `assembly_kit_list` | 读取可复用装配套件，可选 kit_id |
| `assembly_transfer` | 跨车型迁移零件设计，重新求安装点，临时校验实体、轮胎和离地间隙。不建网、不排队、不保存修订 |
| `assembly_validate` | 在多辆已登记车上分别试装一份组合。仅检查几何，不提交求解。支持模板名__实例号 |
| `baseline_get` | 读取原车 A 的真实基线 |
| `case_list` | 列出可比较的已完成算例 |
| `case_verify` | 复核文件、归档、工况及基线一致性 |
| `citation_get` | 查看引用原文、页码、行号与版本状态 |
| `comparison_diagnostics` | 同车载荷分段与稳定性诊断。末100步对半复核，保留质量警告。跨车仅并列 |
| `comparison_explain` | 从结构化结果解读净下压力、前后轴与风阻代价 |
| `comparison_get` | 读取既有对比表 |
| `compute_get` | 读取硬件负载、排队原因、各并行通道与本车型智能调度建议 |
| `custom_part_list` | 读取已验证的自定义 STL 件库，包含原始包围盒、artifact_id 和 sha256，配合 assembly_transfer 使用 |
| `dataset_get` | 读取已核验风洞训练集版本、质量分层、车型计数和本机下载地址 |
| `design_get` | 获取当前方案或指定修订 |
| `design_list` | 列出方案或指定方案的完整修订历史 |
| `device_preflight` | 检查风道与抽吸装置。params 支持 parts 被动件、 position_pct、length_mm、width_mm、gap_mm、fan_pa、jet_pa、speed_kmh、efficiency、resolution、exhaust（both/left/right）、curtains（all/lateral/ends/front/rear）、state。只预览 |
| `device_result` | 读取主动风道试验进度、每台风机流量与反力、能耗及同条件对照 |
| `diagnostics_replay` | 只读逐项收敛回放。指定正式算例，读取末50/100/200步载荷、漂移与力矩 |
| `drag_report` | 只读核验已发布算例的整车阻力系数 Cd、阻力面积 CdA、压力和黏性分量、动压与窗口质量。reference 可选同工况参照 run_id |
| `engineering_cases` | 列出已发布且载荷完整的可对比算例，含车型、速度与方案 |
| `engineering_preview` | 改装工程预览。按当前车型匹配已发布工况或平板近似，返回轴荷、风阻增量与尾翼双支架等效梁形变。parts 省略时沿用算例。仅预览。 |
| `engineering_report` | 两份已核验算例的工程报告，返回前后轴载荷、压力分区、结论、质量与来源。跨车或工况不匹配仅并列 |
| `fleet_matrix` | 只读多车型多方案多速度对比。默认全部已发布记录。schemes 按车型传方案编号列表，references 按车型传参照编号，stock 为原车。缺失不补算 |
| `geometry_export` | 导出实际装配或单个零件 STL |
| `help_get` | 工作台帮助与单位 |
| `job_get` | 读取作业、真实阶段和迭代步数 |
| `job_list` | 列出排队中、活动和历史任务 |
| `job_log` | 按游标读取任务日志。cursor=-1 从末尾读取 |
| `job_progress` | 读取作业真实阶段和可用的最新网格、求解进度 |
| `knowledge_get` | 查看文档版本、处理状态和内容摘要 |
| `knowledge_list` | 列出知识库来源和当前版本 |
| `knowledge_search` | 混合检索本地文档与已核验算例。可按来源、算例及类型限定范围 |
| `load_series` | 按迭代步数获取载荷序列，最多 200 步 |
| `performance_batch` | 按联合试验 batch_id 查询多速度工况、任务 ID 和实时进度 |
| `performance_curve` | 只读性能曲线。parts 为被动件字典，device 为空走常规风洞，或传含 state 的风道参数。ref_state=stock 与原车对比，off 与同装配停机对比。区分实算和估算 |
| `performance_options` | 列出当前车型可比较的历史装配、独立证据及联合批次 |
| `performance_plan` | 统一多车速 CFD 预检，返回 plan_id 和新算、缓存及共享任务数。姿态 CPU 工况传 conditions.candidate 和可选 reference。height_mm 车高变化、pitch_deg 抬头正、yaw_deg 或 crosswind_ms、mode=fixed/table/elastic。front_mm/rear_mm 正为压缩，table 为 speed_kmh/front_mm/rear_mm 数组，弹性用 front_rate/rear_rate 整轴 N/mm。风道 0–200，普通 20–240 km/h |
| `plan_preview` | 把中文改装要求转为可检查的计划，不启动建模或计算 |
| `pressure_compare` | 同车同工况末步壁面 ΔCp 与压差统计，按 B 三角面匹配面积加权 |
| `profile_get` | 冻结工况、网格、坐标与参考面积 |
| `project_get` | 查看工作台默认项目、支持的车型和工具 |
| `project_snapshot_get` | 读取固定的工程复盘版本，不替换历史算例。version 为 0 时取最新 |
| `project_snapshot_list` | 列出工程项目与当前版本，支持查询归档 |
| `region_report` | 读取已发布算例第 1000 步原始场，分区积分下压力、阻力代价、空力效率、前后轴贡献与平衡变化、尾流低速面积与逆向壁面剪切。reference 可选同车型同工况算例。只做后处理 |
| `report_export` | 导出对比 HTML、CSV 或 JSON |
| `result_get` | 获取末百步载荷和几何信息 |
| `result_quality` | 获取网格、近壁和收敛检查 |
| `station_get` | 读取离指定位置最近的车底测站。局部流量为中央窗口内的纵向分量 |
| `streamlines_get` | 三维流线的真实轨迹资源。可指定一条读取坐标与速度 |
| `study_budget` | 只读风机试验预检、历史 A–E 工况、可比差值、缺失工况。不会提交任务 |
| `study_get` | 按车速读取批次状态和末百步前后轴下压力、风阻、质量提示 |
| `study_list` | 列出该车最近的车速曲线 |
| `study_plan` | 预检零偏航车速序列与压力后端（智能、GAMG、OGL、PETSc4FOAM、AmgX），返回复用、共享和新算点数 |
| `study_review` | 只读工程复盘。selection 可传 vehicle_ids、schemes、speeds_kmh、references、pins。mode 为 stock、fixed 或 previous。example=true 选原车、尾翼和尾翼加风刃 |
| `surface_probe` | 最近壁面压力顶点，返回坐标 m、Cp、表压 Pa 和距离 m |
| `surrogate_predict` | 只在验证达标且参数位于插值区间时估计风阻和前后轴下压力，属于代理模型估计，非 CFD 实测 |
| `suspension_replay` | 按历史 run_id 和前后整轴刚度 N/mm 只读回放静态挠度，不求解新流场 |
| `task_center` | 查询所有车型仿真队列、依赖、阶段耗时和设备负载 |
| `template_get` | 查看零件模板及默认参数 |
| `template_list` | 列出参数模板。数值范围按默认值、下限、上限排列 |
| `training_get` | 查看 P6 训练批次、合格数据和按车型分组验证。指定 tag 可查原始警告及复算日志 |
| `training_plan` | 只读预检明确选中的车型与训练预算，返回计划编号，不提交任务 |
| `vehicle_calibrate` | 检查自包含车模尺寸方向和轮位。上传后只读试配，尚未登记车型 |
| `vehicle_compare` | 并列对比 2 至 16 台车的已完成算例，按输入顺序以第一台为参照。每台车均独立求解 |
| `vehicle_get` | 获取单车原始参数、方向、模型出处和网格几何证据 |
| `vehicle_list` | 列出车型、各车基线和独立的已核验算例。载荷正值向下 |
| `vehicle_response` | 四轮动态、零轮载与限位事件、同组多速度气动插值、逐步净空。strict 禁止外推，contact 可选 point 或 envelope。可选 brake 制动、launch 加速、steady 匀速、bump 路面起伏、left 左侧起伏。settings 为质量、轮心刚度、阻尼等演示参数，frames=true 附 6 秒时间轴。 |
| `vehicle_rig_get` | 读取当前车型的车辆动态和尾翼材料参数档案。未保存时返回演示值。 |
| `view_get` | 读取活动窗口相机、图层、方案、标签页 |

### 可调整当前视图（7）

| 工具 | 用途 |
| --- | --- |
| `view_compare_pressure` | 打开指定的双三维压力视图。difference=true 将 B 切换为差值，仅同车同工况可用 |
| `view_set_camera` | 视角、自动旋转或自定义相机坐标。相机与目标点单位 m |
| `view_set_lab` | 在当前工作台控制 WebGPU 烟雾、车辆动态或装配受力预览。烟雾自动显示来流抵达后的旋转结构。速度场可选 steady 稳态、replay 短时续算回放或 gpu 近似。默认 tunnel 为全截面自适应来流。局部喷口可指定流场框内归一化 XYZ 坐标 origin。只更新显示，不提交计算。 |
| `view_set_layers` | 设置外围流线、低位流线、地面、动态气流、尺寸、数量、播放倍率 0.25–3 |
| `view_set_layout` | 控制数据面板、左右分屏、全屏请求和 Agent 栏 |
| `view_set_mode` | 压力或原始表面网格 |
| `view_set_station` | 转到底盘视角并定位最近的测站 |

### 直接写入命令需确认（35）

| 工具 | 用途 |
| --- | --- |
| `assembly_check` | 实体布尔组合、封闭性检查。求解壁面将在建网后另行检查 |
| `assembly_kit_save` | 保存独立的多件装配套件，保留启停、名称与锁定状态。不计算 |
| `assembly_preview` | 生成版本化 STL 与组件，返回网格预览引用 |
| `comparison_create` | 计算真实 B − A，校验工况并生成报告 |
| `compute_tune` | 修改本机后续风洞批次的并行网格、MPI、AmgX 异步与任务重叠策略。不会重启求解或创建任务 |
| `configuration_apply` | 按同一车型原车创建组合，完整 parts 替换装配，preview 只预览，reuse_only 仅用已核验结果。108 km/h 零偏航，自动给出同车型对比 |
| `custom_part_import` | 将已上传的 STL 原件导入自定义件库，校验网格，不建网、不启动计算 |
| `design_create` | 从原车、修订或已完成算例派生独立设计 |
| `design_restore` | 将旧修订恢复为新的当前修订，原记录保留 |
| `device_submit` | 确认后提交单次独立主动气动试验。params.state 为 stock 原车、off 停机、extract 抽吸、curtain 气幕、both 联动。可带 parts 被动件，禁止自动批量提交 |
| `job_cancel` | 仅取消指定作业 |
| `job_control` | 调整排队中单项任务，hold 暂停、resume 恢复、promote 优先、normal 普通。不会打断运行中的任务 |
| `job_retry` | 重试失败、取消或中断的作业，生成新作业 |
| `knowledge_import` | 导入本机已上传的 PDF 或 Markdown，指定来源可添加版本 |
| `knowledge_reindex` | 重新索引指定资料版本 |
| `knowledge_retire` | 撤下资料，保留既有引用 |
| `part_add` | 创建独立实例。支持 rear_wing、rear_diffuser、front_canard、custom_stl。重复实例可用 front_canard__b.v1 等，后缀限小写字母和数字 |
| `part_remove` | 从新版本移除选定零件 |
| `part_set_enabled` | 切换零件是否参与装配 |
| `part_update` | 仅更新选中的参数，单位 mm 和度 |
| `performance_submit` | 用户确认后仅提交列出的 CFD 车速，plan_id 来自 performance_plan。联合工况与训练集隔离 |
| `project_report` | 将固定版本的跨车型工程报告导出到本机对象存储，支持 html、csv、json |
| `project_snapshot_archive` | 归档或恢复工程项目，不删除历史数据 |
| `project_snapshot_save` | 保存工程项目快照。新项目不传 project_id，更新需要 expected_version。绝不补算 |
| `run_submit` | 提交异步作业，mesh 仅建网，solve 从装配到 1000 步比较。默认复用已验证结果 |
| `study_control` | 暂停批次后续派发、继续、取消或补算异常点。传 job_id 可指向单个工况 |
| `study_submit` | 为同一套装配提交零偏航多车速 OpenFOAM 作业。每个车速独立求解，含同速原车基线 |
| `training_control` | 在本阶段完成后暂停、恢复或取消训练批次，不终止求解器 |
| `training_submit` | 按预检编号和明确车型提交一次固定范围批次，不自动补点 |
| `vehicle_batch` | 批量提交 2 到 16 台车型，已有有效结果时复用，其余作业排入同一求解队列 |
| `vehicle_import` | 导入已上传的自包含 GLB、OBJ 或 STL。spec 使用毫米，包含车头 front、向上 up、车长宽高、轴距、前后轮距、轮胎直径与宽、离地和前悬。 |
| `vehicle_rig_save` | 按车型更新并保存动力学与结构参数档案，单位沿用 vehicle_rig_get。不会创建求解任务。 |
| `vehicle_solve` | 串行提交单车三维风洞求解，已有有效结果时复用。通过 job_get 查询进度。 |
| `view_capture` | 让当前前端保存真实三维视图并返回 PNG 引用 |
| `view_set_case` | 将活动视图切换到已求解算例 |

### 工作台专用（11）

| 工具 | 用途 |
| --- | --- |
| `conversation_get` | 读取对话记录与任务结果 |
| `conversation_list` | 按标题或消息正文检索历史，按置顶和最近消息排序。folder_id 传 - 表示未分类 |
| `conversation_messages` | 按轮读取指定对话，before_seq 用于向前翻页 |
| `conversation_send` | 对话式改装与只读问答。wait=false 可在消息保存后立即返回 |
| `conversation_start` | 创建独立对话，默认基于 2011 Cayman S |
| `conversation_update` | 更新标题、置顶、归档、恢复或移动文件夹，空文件夹 ID 移回未分类 |
| `external_preview` | 预览一次外部资料问答将发送的正文和片段，无网络请求 |
| `folder_create` | 新建会话文件夹 |
| `folder_delete` | 解散文件夹，保留所有会话并移回未分类 |
| `folder_list` | 列出文件夹和对话数 |
| `folder_rename` | 重命名会话文件夹 |

