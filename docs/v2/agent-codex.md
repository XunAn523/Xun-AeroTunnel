# 工作台对话接入 Codex 和 MCP

打开[本机工作台](http://127.0.0.1:18762/)，在左侧输入框下方点「本地 Qwen」或「本地规则」，选择 **Codex**。模型选择保存在当前浏览器标签页，刷新后保留。切回本地可继续原会话。既有的单次外部资料问答保持独立。

![模型菜单](agent-codex-menu.png)

## 开始使用

- 查现有数据可以问「读取当前 GR86 的已核验气动结果，给我前后轴下压力和风阻」。
- 批量预检可以问「对当前组合预检 60、90、108、120 和 150 km/h，需要新算几个工况？只预检」。
- 需要改装时可以输入「在当前组合上增加默认单尾翼，仅预览」。检查待执行卡片中的车型、参数和操作，再点「确认执行」。提交计算、取消任务和修改数据等动作需要确认。新的对话轮次会使之前的待确认动作失效。
- 输入框下方的 **MCP** 目录支持搜索、筛选和插入可编辑的命令。直接输入 `/mcp job_list`、`/mcp result_get`、`/mcp study_list` 或 `/mcp view_set_camera {"preset":"rear"}` 即可本机调用，使用本地模型时也能用。星号表示必填字段。
- 展开回复的「工具调用」可核对参数、结果摘要、状态和耗时。任务和批次可从回复进入对应日志或曲线。算例数值请核对原始结果和质量警告。

## 模型及数据范围

- 默认本地处理。Codex 模式使用本机已登录的 Codex CLI 进行联网推理，会消耗所登录账号的用量。选择 Codex 时会显示数据范围。不要把密钥、个人隐私或未经授权的资料粘贴进问题。
- 发给 Codex 的内容包括本次消息、当前车型和装配上下文、近期任务或工况标识、允许调用的工具签名、结果摘要和本会话至多两轮近期 Codex 问答。历史本地聊天、原始模型文件、完整求解日志、资料正文和 MCP 凭据不作为模型上下文。资料搜索可返回索引和本地引用。日志命令直接在本机显示。
- CLI 在独立临时目录运行，采用只读、临时会话和 JSON Schema 输出。模型返回工具名与参数，由本机后端校验、调用项目 MCP 并保存记录。每轮最多执行 4 次模型选定的调用，等待用户确认的操作在新轮次执行。直接命令同样经过校验。CLI 失败时会显示错误，不会自动切换模型重试有副作用的操作。
- 现有对话仍使用 PostgreSQL 持久化。原有本地自然语言流程保留，覆盖范围与 Codex 的工具选择能力不同。

## 连接检查

进入模型菜单，点击「重新检测」。本机验收使用 `codex-cli 0.180.0-alpha.5.1`。若登录过期，可在同一个 Windows 用户账户下运行 `codex login`，再检查 `codex login status`。默认使用 Codex CLI 的默认模型。需要设置特定模型时，工作台进程可读取 `AERO_CODEX_MODEL`。如果程序未找到 CLI，可将 `AERO_CODEX_CLI` 设为本机 `codex.exe` 的绝对路径，再重新启动工作台。具体参数见 [OpenAI 非交互模式说明](https://developers.openai.com/codex/noninteractive/)。

## 验收

- 通过实际工作台对话完成 Codex → MCP `template_get` → Codex 答复，核对 `rear_wing.v1` 默认翼展 1400 mm。确认了历史恢复、模型切换、同车速批次预检、取消待确认操作、目录搜索与窄屏显示。
- `tests/test_agent_tools.py` 使用模拟工具返回检查确认参数、拒绝重复执行、视图绑定、范围隔离、凭据过滤和完整目录分类。`node tests/agent-tools.cjs` 执行只读浏览器检查。可选的 `--smoke` 模式会调用真实 Codex，在当前工作台创建一段测试对话并归档。
- 目录来自实际 MCP 服务的 `tools/list`。验收覆盖完整分类和代表性链路。没有逐个执行所有写操作。

## 工具权限

原本地对话执行代码直接引用 20 个 MCP 工具。以下是新版工具选择范围。运行时目录与页面接口在 `/api/agent/tools`，模型检测接口在 `/api/agent/status`，均复用本机工作台会话。


### 可直接查询（38）

| 工具 | 用途 |
| --- | --- |
| `artifact_get` | 获取受控文件引用 |
| `artifact_list` | 列出归档、CSV、STL、数据和报告 |
| `baseline_get` | 读取原车 A 的真实基线 |
| `case_list` | 列出可比较的已完成算例 |
| `case_verify` | 复核文件、归档、工况及基线一致性 |
| `citation_get` | 查看引用原文、页码、行号与版本状态 |
| `comparison_explain` | 从结构化结果解读净下压力、前后轴与风阻代价 |
| `comparison_get` | 读取既有对比表 |
| `design_get` | 获取当前方案或指定修订 |
| `design_list` | 列出方案或指定方案的完整修订历史 |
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
| `plan_preview` | 把中文改装要求转为可检查的计划，不启动建模或计算 |
| `profile_get` | 冻结工况、网格、坐标与参考面积 |
| `project_get` | 查看工作台默认项目、支持的车型和工具 |
| `report_export` | 导出对比 HTML、CSV 或 JSON |
| `result_get` | 获取末百步载荷和几何信息 |
| `result_quality` | 获取网格、近壁和收敛检查 |
| `station_get` | 读取离指定位置最近的车底测站。局部流量为中央窗口内的纵向分量 |
| `streamlines_get` | 三维流线的真实轨迹资源。可指定一条读取坐标与速度 |
| `study_get` | 按车速读取批次状态和末百步前后轴下压力、风阻、质量提示 |
| `study_list` | 列出该车最近的车速曲线 |
| `study_plan` | 预检零偏航车速序列，返回复用、共享和新算点数 |
| `surface_probe` | 最近壁面压力顶点，返回坐标 m、Cp、表压 Pa 和距离 m |
| `template_get` | 查看零件模板及默认参数 |
| `template_list` | 列出参数模板。数值范围按默认值、下限、上限排列 |
| `vehicle_compare` | 并列对比 2 至 16 台车的已完成算例，按输入顺序以第一台为参照。每台车均独立求解 |
| `vehicle_get` | 获取单车原始参数、方向、模型出处和网格几何证据 |
| `vehicle_list` | 列出车型、各车基线和独立的已核验算例。载荷正值向下 |
| `view_get` | 读取活动窗口相机、图层、方案、标签页 |

### 可直接调整当前视图（5）

| 工具 | 用途 |
| --- | --- |
| `view_set_camera` | 视角、自动旋转或自定义相机坐标。相机与目标点单位 m |
| `view_set_layers` | 设置外围流线、低位流线、地面、方向标记、尺寸、数量 |
| `view_set_layout` | 控制数据面板、左右分屏、全屏请求和 Agent 栏 |
| `view_set_mode` | 压力或原始表面网格 |
| `view_set_station` | 转到底盘视角并定位最近的测站 |

### 确认后执行（23）

| 工具 | 用途 |
| --- | --- |
| `assembly_check` | 实体布尔组合、封闭性检查。求解壁面将在建网后另行检查 |
| `assembly_preview` | 生成版本化 STL 与组件，返回网格预览引用 |
| `comparison_create` | 计算真实 B − A，校验工况并生成报告 |
| `configuration_apply` | 按同一车型原车创建组合，选择启用的部件。预览或计算后自动生成相对原车或指定同车型算例的结论 |
| `design_create` | 从原车、修订或已完成算例派生独立设计 |
| `design_restore` | 将旧修订恢复为新的当前修订，原记录保留 |
| `job_cancel` | 仅取消指定作业 |
| `job_retry` | 重试失败、取消或中断的作业，生成新作业 |
| `knowledge_import` | 导入本机已上传的 PDF 或 Markdown，指定来源可添加版本 |
| `knowledge_reindex` | 重新索引指定资料版本 |
| `knowledge_retire` | 撤下资料，保留既有引用 |
| `part_add` | 生成参数化零件定义，单个模板为一个可编辑部件。支持 rear_wing.v1、rear_diffuser.v1、front_canard.v1 |
| `part_remove` | 从新版本移除选定零件 |
| `part_set_enabled` | 切换零件是否参与装配 |
| `part_update` | 仅更新选中的参数，单位 mm 和度 |
| `run_submit` | 提交异步作业，mesh 仅建网，solve 从装配到 1000 步比较。默认复用已验证结果 |
| `study_control` | 暂停批次后续派发、继续、取消或补算异常点。传 job_id 可指向单个工况 |
| `study_submit` | 为同一套装配提交零偏航多车速 OpenFOAM 作业。每个车速独立求解，含同速原车基线 |
| `vehicle_batch` | 批量提交 2 到 16 台车型，已有有效结果时复用；其余作业排入同一求解队列 |
| `vehicle_import` | 导入已上传的自包含 GLB、OBJ 或 STL。spec 使用毫米，包含车头 front、向上 up、车长宽高、轴距、前后轮距、轮胎直径与宽、离地和前悬。 |
| `vehicle_solve` | 串行提交单车三维风洞求解，已有有效结果时复用。通过 job_get 查询进度。 |
| `view_capture` | 让当前前端保存真实三维视图并返回 PNG 引用 |
| `view_set_case` | 将活动视图切换到已求解算例 |

### 工作台管理，禁止模型直接调用（11）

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
