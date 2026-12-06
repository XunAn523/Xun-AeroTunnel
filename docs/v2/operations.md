# XunAeroTunnel V2 本机运行与恢复

[智能调度、动态气流和训练数据集](p3-p5.md)

[CPU 与 GPU 求解器、性能监控和双车实测](gpu-compute.md)

左侧模型切换、Codex 登录和对话工具范围见[Codex 与 MCP 使用说明](agent-codex.md)。

新增的单点与多车速求解、三维联动、批次控制和任务进度详见[车速曲线与任务日志](speed-curves.md)。

[打开工作台](http://127.0.0.1:18762/)　[实测记录](validation.md)　[设计评审](README.md)　[改装操作](../workbench-guide.md)

![收起历史时保留左侧图标栏，右侧对比 GR86 单尾翼与尾翼加前风刃](chat-workspace.png)

## 启动与日常操作

双击 [Open-Workbench.cmd](../../Open-Workbench.cmd)。启动器会唤醒 AeroUbuntu 的 Docker 服务，检查 Compose 容器、私有桶、数据库、API 身份与关键能力，然后启动本机工作台。浏览器如仍显示旧版，按 Ctrl + F5。桌面默认左侧对话占 30%，右侧风洞占 70%。拖动分隔线可调整比例，浏览器自动记住。双击分隔线恢复默认值，也可聚焦后使用左右方向键调整。浏览器还会单独记住历史栏开合状态。

### 改装装配与底栏高度

![GR86 尾翼和前风刃的组合与参数](assembly-editor.png)

1. 打开右侧「改装装配」。勾选零件决定是否装车，点击名称选中要编辑的零件。取消勾选保留当前参数，「移除」清除该件设置。「重置参数」仅将选中件恢复模板值。
2. 拖动滑块，或直接输入尺寸与角度。尾翼可单独设置端板，前风刃可选择双侧、左侧或右侧。Cayman 使用纵向坐标，GR86 等自动装配车型使用相对前杠安装点的偏移。
3. 上方三维车模实时显示组合，橙色标出已启用的改装件。拖动时保持视角，可以用鼠标旋转或缩放。点「聚焦尾翼」「聚焦前风刃」或「聚焦后扩散器」看近景，点「复位」返回整车。无效输入会保留最后一个有效形状，并暂停提交。
4. 「还原修改」回到当前算例。进入其他数据标签时会显示该算例已保存的结果，返回「改装装配」继续调参。分屏时，A 保持原参照，B 显示草稿。草稿没有压力、流线或载荷，左侧上次计算的结论仅适用于原算例。
5. 选好同车型的参照，直接点击「计算并对比」。正式校验会核对安装面、间隙和实体连通性。已有原车基线时可以单独点「校验装配」生成可复用的正式版本。气动载荷区显示总下压力、前后轴、风阻和气动系数。对比时，轴荷图中的数值为当前方案减去参照，箭头仅表示方向。
6. 新导入车型没有原车基线时也能先调组合。第一次点「计算并对比」时由后台保存点击时的组合。提交成功后可关闭页面。原车核验完成后工作进程按冻结组合提交改装。原车失败或取消，后续计划跳过。见 [P7–P9 操作说明](p7-p9.md)。
7. 拖动标签栏上沿中间的灰色短线调整高度。每个标签的高度在本浏览器中单独保存。双击分隔线恢复自动高度，也可聚焦后按上下方向键微调，按 Enter 重置。右侧箭头可以折叠或重新展开底栏。

![GR86 后扩散器近景与四片导流片](assembly-detail.png)

### 会话侧栏

以 1440 px 宽的窗口为例，左侧共有 432 px。收起历史时图标栏占 48 px，对话占 384 px。展开后历史占 170 px，对话占 262 px，输入框一直可用，右侧的 1008 px 风洞保持原宽。最左侧图标从上到下依次为展开历史、新对话和搜索对话。点击搜索可直接输入关键词。

左侧不足 380 px 时，展开历史会临时让历史和对话占用整个窗口，点「返回风洞」恢复。窗口不超过 970 px 时，点风洞顶部的「对话」进入聊天。手机宽度不超过 540 px 时，历史最多覆盖窗口的 70%，点露出的对话区即可收起。

[展开历史（测试会话）](chat-history.png)　[会话操作菜单](chat-menu-example.png)

车型、导入模型、多车对比、分屏、压力 Cp、表面网格、相机、任务和装配版本都在右侧。计算进度和结论会出现在左侧对话中。

| 想做的事 | 在工作台里的操作 |
|---|---|
| 找回以前的对话 | 点侧栏的搜索图标，按标题或正文查找。点击会话即可续聊，列表保持展开。点顶部侧栏图标或按 Esc 收起历史。Enter 发送，Shift + Enter 换行 |
| 整理改装方向 | 点「文件夹」右侧的新增图标，点文件夹行可展开或收起。用文件夹的「⋯ → 在此新建对话」开始。可把会话拖到文件夹或「最近会话」标题，也可用「⋯ → 移动到文件夹」 |
| 修改标题 | 点击当前对话标题，或在历史列表点「⋯ → 重命名」。标题最多 60 字，文件夹名最多 40 字，同名文件夹会被拒绝 |
| 管理历史 | 「⋯」可以置顶、取消置顶和归档。「已归档」可恢复对话。归档会取消置顶。解散文件夹将其中的记录移回未分类 |
| 问已有数据 | 输入「单尾翼相对原车下压力和阻力是多少？」或「三件组合相对单尾翼的前轴载荷是多少？」。来源按钮可查看原始指标 |
| 只建模 | 输入「给原车加一片翼展 1400 mm、攻角 6° 的尾翼，仅预览」。明确加装或计算的指令默认可以提交试算，只有同装配及工况的核验结果可以复用 |
| 导入技术资料 | 点输入框左下角「＋ → 导入文件」。单份上限 50 MiB，支持文字 PDF、UTF-8 Markdown。加密或超过 500 页的 PDF 不导入，纯扫描页需先做 OCR |
| 查证说法 | 点「＋ → 本地资料库」，输入关键词并按回车。查看章节、行号或 PDF 页码，下载原始版本。对话回答下面的引用也能打开同一证据 |
| 更新文件 | 「本地资料库」中用户文件可更新、重建索引、撤下。解析或编码失败时旧的可用版本继续生效。撤下会从新检索中排除，保留历史引用与审计记录 |

空白新对话在首条消息时才创建。正文和标题在 PostgreSQL 中保存。浏览器保留上次会话标识和界面偏好。未发送草稿仅在当前页面中暂存，关闭页面前请先发送。服务重启会标记未完成的对话轮次，查看「任务」后再决定是否发出新的执行请求。

## 部署结构

| 服务 | 正式环境 | 演练环境 | 恢复环境 |
|---|---|---|---|
| AERO_V2 | live | stage | restore |
| Compose 项目、私有桶 | xunaero-v2 | xunaero-v2-stage | xunaero-v2-restore |
| PostgreSQL | 127.0.0.1 端口 15432 | 15433 | 15434 |
| SeaweedFS S3 | 127.0.0.1 端口 18333 | 18334 | 18335 |
| 本机 HTTP | 18762 | 18766，关闭求解 worker | 默认不启动 |
| 本地部署文件 | local-data/v2 | local-data/v2-stage | local-data/v2-restore |

WSL2 中的 Docker Engine 由 systemd 管理。应用持有一个轻量 WSL 进程，避免空闲休眠中断连接。数据库与对象服务使用 Linux 命名卷，每个容器最多使用 2 核和 2 GiB 内存。Windows 主机运行 FastAPI、MCP、队列协调器、BGE-M3 ONNX CPU 编码和独立 Qwen 推理进程。几何与 OpenFOAM 保持原有运行环境。开发模式、正式模式的数据库和对象卷分离，原始模型与不可变求解文件共用本机缓存。

- [Compose 配置](../../infra/compose.yaml) 使用[固定镜像摘要](../../infra/images.env)。密码和 S3 凭据由初始化脚本随机生成，存放于各自部署目录的 secrets 子目录，Windows ACL 限制当前用户与 SYSTEM。应用使用 aero_app，检索使用 aero_read，引导及迁移使用 aero_bootstrap。避免把部署目录、令牌或备份加入仓库。
- [数据库迁移](../../migrations/versions/001.sql) 包含 vector、pg_trgm、专用业务表、资格视图与检索视图。Aero schema 内的 record 用于兼容原有工具载荷，设计、作业、载荷、对话、引用也有业务表。审批通过的工况才进入 eligible_load。job 同时存储索引和 CFD 作业，统计仿真时仅选择 mesh、solve。
- [对象接口](../../app/objects.py) 以 SHA-256 为内容地址，首次写入后流式核验。相同内容可以对应多个文件名和业务角色。Windows 原有目录继续作为计算输入、导出副本与文件缓存，保留原来的离线 HTML 和下载链接。已发布算例拥有单独三维场景对象。8° 网格另有经校验的 checkpoint.zip，未生成求解载荷。
- [消息与历史](../../app/history.py) 在同一事务保存用户消息、幂等键、待处理记录及事件，完成时另一个事务保存助手回复、任务、证据与修订。相同 request_id 和不同内容发生冲突。标题更新检查 expected_version。跨窗口使用 LISTEN/NOTIFY 唤醒并按 event 序号补读，通知中断后从 Last-Event-ID 继续。
- [队列](../../app/pgstore.py) 使用短事务、SKIP LOCKED、租期 60 秒、约 8 秒心跳、租约代次和单求解槽位索引。已有 Windows worker 互斥锁保留。遗留 wsl-stage.json 时暂停再领取，先核查对应任务和 WSL 进程。不要手工删除运行中的过程标记或直接重复启动求解器。

## 资料与模型

检索来源限定项目文档、已核验方案、比较结论及主动导入资料。历史正文只参与会话搜索。Markdown 按章节，PDF 按页分段，目标每片 450 token，重叠 70。使用 [BGE-M3 ONNX](https://huggingface.co/Xenova/bge-m3/tree/4de13258303883538bd53b696b452bf8099f0858) 固定版本，取 CLS 并归一化为 1024 维向量。jieba 分词后生成 tsvector。精确余弦和词项检索各取 20 条，倒数排名融合常数为 60，每来源至多 2 条。编码器不可用时降级为关键词。资料问答由模型选择证据，再摘录相关原句，避免模型改写技术数字。工况与数值从数据库读取，问答分支不能调用创建或求解工具。

默认使用本地 Qwen2.5-1.5B-Instruct。可在启动前设置 AERO_MODEL=off 禁用本地语言模型。配置 AERO_LLM_URL 为受信任的 HTTPS chat completions 端点、AERO_MODEL_NAME 为模型名，凭据通过 AERO_MODEL_KEY 环境变量注入。重启工作台后，点输入框云朵预览目标主机、问题和资料片段，确认本轮才允许发送。外部模型只返回选段编号，超时退回本机摘录。请自行审核资料内容和对外分享权限。服务不自动发送任何文件或聊天记录。

## 新增工具和适配层

接口通过 `POST /api/tool/{name}`、`/mcp` 和 `python -m app.stdio` 复用同一目录。浏览器需要同源会话，MCP 使用本机 Bearer 令牌。新增工具如下。

| 分组 | 工具 |
|---|---|
| 会话 | conversation_list、conversation_messages、conversation_update |
| 文件夹 | folder_list、folder_create、folder_rename、folder_delete |
| 资料 | knowledge_import、knowledge_list、knowledge_get、knowledge_reindex、knowledge_retire |
| 检索 | knowledge_search、citation_get、external_preview |

`conversation_start` 接受可选 folder_id。`conversation_send` 默认等待回复，新前端使用 wait=false 先接收 turn_id 和 version，按轮次回查。`conversation_update` 的 folder_id 为空字符串表示移回未分类。`conversation_list` 的 folder_id 传减号检索未分类，空字符串表示全部。`POST /api/upload?name=...` 接受原始文件字节，成功后把 artifact_id 传给 knowledge_import。检索可以用 source_ids、run_ids 和 scope 缩小范围。`GET /api/source/{version_id}` 下载原始资料。MCP 没有任意路径上传接口。

## 检查、备份与恢复

以下命令在 Windows PowerShell 项目根目录运行。日常操作可以直接双击启动、停止和备份脚本。

```powershell
Set-Location -LiteralPath 'H:\CodeX\XunAeroTunnel'
$env:PYTHONPATH=''
$env:AERO_V2='live'
$v='.\.venv-v2\Scripts\python.exe'
.\Docker-Workbench.cmd ps
Invoke-RestMethod -Uri 'http://127.0.0.1:18762/health'
& $v -m app.migrate reconcile
.\Backup-Workbench.cmd
```

[停止脚本](../../Stop-Workbench.cmd) 检查活动会话、索引和求解任务后关闭应用，保留服务卷。数据库不可用时请先恢复服务，禁止把 SQLite 旧副本当作新写入端。S3 中断时保留已保存载荷，暂停新核验及新对比。日志位于 local-data/server.log 和 worker.log。`Docker-Workbench.cmd up` 可重新启动容器。

正式工作台运行时每 30 分钟检查当日完整备份。备份目录位于 local-data/v2/backups。每个有效快照含 catalog.dump 和 manifest.json，相邻 blobs 目录按内容摘要去重。首次迁移前的 V1 源码、项目数据库、工具清单、屏幕截图和源文件校验在 before。维护窗口数据库快照在 cutover。独立于 Docker 卷的备份仍在同一台电脑上。请将完整 backups 目录和单独保护的部署配置复制到可信离机介质。工作台长期关闭时不会运行定时备份。每月建议执行以下恢复检查。保留旧备份，不自动清删。

```powershell
$env:AERO_V2='restore'
& $v -m app.infra init
& $v -m app.backup restore verified
# 将下一行替换为本次输出的 verify_ 数据库名
$env:AERO_RESTORE_DATABASE='verify_...'
& $v -m app.migrate reconcile
& $v -m app.restore_files 'H:\CodeX\XunAeroTunnel\work\restored-new'
& $v -m app.infra stop
Remove-Item Env:\AERO_RESTORE_DATABASE
$env:AERO_V2='live'
```

恢复命令创建新数据库并逐对象验证。恢复文件目标必须是新目录。故障回退时先停止工作台，执行 `python -m app.migrate rollback-export rollback-日期`，保留独立 V1 SQLite 与伴随的 V2 备份。用恢复文件副本逐项核对 ID、会话、任务、文件和校验值，再决定是否让旧程序接收写入。V1 无法表达文件夹、向量、引用及版本状态，完整语义保存在 V2 备份中。恢复演练不会替换正式库。

## 在另一套已有 V1 数据的机器上重建

先准备同名 AeroUbuntu、原有 OpenFOAM v2412、几何 Python、Cayman 归档和本地 Qwen。Ubuntu 24.04 中使用 docker.io、docker-cli、docker-compose-v2 包并启用 docker.service。新机缺少原始归档时先从备份恢复。应用依赖在 [requirements-v2.txt](../../requirements-v2.txt)。初始化命令只用于独立环境。迁移器会拒绝已切换的数据库。

```powershell
$env:PYTHONPATH=''
& 'F:\Anaconda\python.exe' -m venv .venv-v2
$v='.\.venv-v2\Scripts\python.exe'
& $v -m pip install -r requirements-v2.txt
& $v -m app.fetch_encoder
$env:AERO_V2='stage'
$env:AERO_PORT='18766'
$env:AERO_NO_WORKER='1'
& $v -m app.infra init
& $v -m app.objects
& $v -m app.migrate snapshot rehearsal
& $v -m app.migrate dry-run
& $v -m app.migrate import rehearsal
& $v -m app.knowledge
& $v -m app.server
```

完成[演练测试](validation.md)后停止演练应用和 V1 写入。清除 AERO_NO_WORKER，改用 AERO_V2=live、AERO_PORT=18762。对空白正式部署重复 init、对象探针、最终快照及导入。执行 `python -m app.migrate cutover` 进行对账并写入切换标记，再由启动器运行。服务启动不执行破坏性迁移。版本升级先在恢复库运行 `python -m app.infra migrate`。