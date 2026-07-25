# 工作台开发、验收与复现

[使用说明](workbench-guide.md)　[原实施方案](agent-workbench.md)　[真实试算记录](workbench-results.md)

> 下文记录 V1。V2 使用 [.venv-v2 与 Compose](v2/operations.md)，数据库已迁到 PostgreSQL。请使用[新版验收命令](v2/validation.md)，避免把旧版脚本接到正式库。

## 代码与数据

| 位置 | 实际职责 |
|---|---|
| `viewer/workbench.html`、`studio.js`、`studio.css` | 正式工作台，直角分栏、会话与任务、A/B 切换与分屏、手动参数、导出 |
| `viewer/scene.html`、`scene.js`、`main.js`、`software.js`、`dashboard.js` | Three.js 与软件渲染、原始网格边线、色标、压力探针、测站与同步相机 |
| `app/spec.py`、`geometry.py`、`mesh_preview.py` | 公制单位、规范化参数、安装区、实体组合、STL、预览与装配检查 |
| `tools/variant_mesh.py`、`app/check_mesh.py` | 按装配 ID 复用已有建网规则，识别实际的低行列式单元，保留原网格备份，复检新增件 |
| `app/worker.py`、`tools/job_stage.py` | Windows 单 worker，WSL 普通用户，受控命令、作业独立进程组、进度及取消 |
| `tools/stock_report.py`、`floor_evidence.py`、`floor_samples.py` | 按几何和工况重新采样，归档完整计算文件、壁面压力、原始边与轨迹 |
| `tools/verify_stock.py`、`app/certify.py`、`results.py`、`matrix.py` | 独立归档核验、工况比对、力平衡和统计、单次对比与离线总表 |
| `app/tools.py`、`views.py`、`agent.py`、`model.py`、`local_llm.py` | 共享操作目录、窗口回执、本地推理、意图校验与 MCP 客户端 |
| `app/store.py`、`server.py`、`stdio.py`、`launch.py` | 修订图、事件与队列、HTTP 和 SSE、MCP 两种接入、Windows 启动器 |
| `local-data/projects.sqlite` | 本机方案、会话、修订与作业。开发测试的 18764 端口使用独立 `workbench.sqlite` |
| `local-data/assemblies/<id>` | `body.stl`、四轮、零件 STL、`geometry.json`、`checks.json`、预览缓存。几何与安装证据分开，原车保持不变 |
| `local-data/jobs/<id>`、`local-data/mesh/<tag>` | 分阶段日志及仅建网的实际车身壁面。没有压力或速度场 |
| `results/<tag>`、`local-data/verified` | 完整算例、迭代 CSV、车底 CSV、五个壁面、可离线查看的 HTML 和校验清单。通过复核后生成本地核验记录 |
| `local-data/comparisons/<A>--<B>` | 每次比较的 `compare.json`、`loads.csv`、`report.html`。切换参照无需重算 |
| WSL `~/aero-runs/<tag>` | 独立网格、字典、中间步骤、求解器日志与终场。Windows 通过 AeroUbuntu 共享读取 |

原车 A 与带改件的 B 采用同一坐标系及工况。原始壁面、轮体哈希、网格和求解字典、统计窗口、装配版本和求解流程均参与检查。新版本在归档核验完成前不会作为已求解结果发布。处理同一方案的重复点击使用幂等键和队列去重。使用 `AERO_NO_WORKER=1` 的测试服务仅作接口验证，手动测试脚本会明确启动自己的可取消作业。

## 本机运行与依赖复现

当前安装已完成。日常使用只需 `Open-Workbench.cmd`。以下 PowerShell 命令供开发者复现环境。项目目录、AeroUbuntu、普通用户 aero、v2412 和基准产物均按当前机器配置。`AERO_PYTHON` 可指向具备科学计算依赖的 Windows 解释器。应用虚拟环境与它相互隔离。

```powershell
Set-Location -LiteralPath 'H:\CodeX\XunAeroTunnel'
$python = 'F:\Anaconda\python.exe'
$env:AERO_PYTHON = $python
$env:PYTHONPATH = ''
& $python -m venv .venv-aero
& .\.venv-aero\Scripts\python.exe -m pip install -r requirements-app.txt
& $python -m pip install --target "$env:LOCALAPPDATA\AeroTunnel\post-libs" -r requirements-windows.txt
Push-Location viewer
npm.cmd ci
npm.cmd run build
Pop-Location
& .\.venv-aero\Scripts\python.exe -m app.healthcheck
& .\Open-Workbench.cmd --no-browser
```

科学环境需保留当前机器已有依赖和模型。仓库忽略 `model`、`work`、`local-data`、`results`、虚拟环境和前端构建目录。单独拷贝源码无法还原原始模型和已算档案。换机时请带上相应的本机数据，保留权属说明，重新配置令牌。重建原车产物见 [UNDERBODY.md](../UNDERBODY.md)，已有可用归档时无需重做校正和建网。

可选的本地模型使用已有 PyTorch 2.2.2 + CUDA 11.8 环境及其通用 Python 依赖。`--no-deps` 适用于当前已配套的 Anaconda 环境。新解释器需要先安装与硬件匹配的 PyTorch 及基础依赖。下载脚本仅接受固定版本和校验值，已安装时仅核对文件。

```powershell
& $python -m pip install --no-deps --target .\local-data\llm-deps -r requirements-agent.txt
& .\.venv-aero\Scripts\python.exe -m app.fetch_model
```

运行 `curl.exe -fsS http://127.0.0.1:18762/health` 查看服务器、模型配置、MCP 工具数量和后台进程心跳。首次打开 HTTP 页面时下发同源会话。服务仅监听 IPv4 本机回环地址。模型名称表示已配置，具体推理是否成功以每一条回复显示的引擎为准。

## 对照验收

| 编号 | 复现入口和检查点 |
|---|---|
| T01 | `tools/verify_stock.py`、`tests/test_workbench.py`、`tests/mcp_accept.py`。校验基准源文件、物理场、Cp、原车网格和 X=0 的 31.73 m/s |
| T02 | `tests/wing_demo.cjs`、`tests/workbench.cjs`、`viewer/test.mjs`。1440、1024、390 px，三维拖动、网格、测站、分屏、下载和软件渲染 |
| T03 | MCP、工作台手动参数和 Agent 均得到 `asm-15d867aedce35d2a`。检查单位、枚举、非法字段、非法文件名、重复键和并发修订 |
| T04 | 1.4 米与 1400 mm 规范化为同一装配。8° 单独生成 `asm-42ead6f71398dc05`。网格预览禁用 Cp |
| T05 | 详见[真实试算记录](workbench-results.md)。三类单件和组合使用四份独立网格、各自的原始力与终场，另有 8° 仅建网结果 |
| T06 | `tests/geometry_controls.py` 使用原车真实壁面的临时副本，故意声明存在尾翼，必须在 X = 1.793 m 处拒绝并返回 `PART_UNRESOLVED`，不得写出通过记录 |
| T07 | `tests/cancel_mesh.py` 创建独立 WSL 作业，等待真实运行后取消，重试后取消新排队项。网页刷新和服务重启后恢复历史。重复请求不重复运行。`tests/checkpoint.py` 在临时队列中复制已有的 8° 网格，核对五份原始网格文件，并在 MPI 之前结束 |
| T08 | `tests/test_workbench.py`。A 与 A 所有差值为零，历史底盘被拒绝 |
| T09 | 用真实单翼结果检查净升力措辞，验证逐步前轴与后轴之和、力矩符号和系数反算 |
| T10 | `tests/external.cjs` 启动独立 Edge 测试页，通过 SDK 调用 49 项工具，涵盖浏览器回执和截屏。`tests/stdio_test.py` 另经 stdio 枚举 49 项、读取测站和摘要 |

### 开发测试

在项目根目录执行。开发实例只使用 18764 端口。先在一个终端运行以下命令，测试结束后可在该终端按 Ctrl+C。

```powershell
$env:PYTHONPATH = ''
$env:AERO_PORT = '18764'
$env:AERO_NO_WORKER = '1'
& .\.venv-aero\Scripts\python.exe -m app.server
```

第二个终端执行下列命令。需要安装 Edge 和 `viewer/node_modules`。`tests.cancel_mesh` 会在 WSL 创建一个临时算例和取消日志。

```powershell
$env:PYTHONPATH = ''
$env:AERO_PORT = '18764'
$env:AERO_NO_WORKER = '1'
& .\.venv-aero\Scripts\python.exe -m unittest tests.test_workbench -v
node tests/workbench.cjs
node tests/wing_demo.cjs
node tests/external.cjs
& .\.venv-aero\Scripts\python.exe -m tests.dialogue
& .\.venv-aero\Scripts\python.exe -m tests.stdio_test
& .\.venv-aero\Scripts\python.exe -m tests.cancel_mesh
$env:PYTHONPATH = "$env:LOCALAPPDATA\AeroTunnel\post-libs"
$python = 'F:\Anaconda\python.exe'
& $python -m tests.geometry_controls
& $python tools/verify_stock.py
Push-Location viewer
node test.mjs
Pop-Location
```

重新核验已有改装结果时使用下列命令。它读取原始文件和归档，不会重新求解。总表要求四个预设装配均有已核验的结果。

```powershell
foreach ($tag in 'cayman-dpnz8f04','cayman-gedr0024','cayman-xvfp60dq','cayman-zt4ns2ji') {
    & $python -m app.certify $tag
    if ($LASTEXITCODE -ne 0) { throw "Verification failed for $tag" }
}
$env:PYTHONPATH = ''
& .\.venv-aero\Scripts\python.exe -m app.matrix
```

## 本机发布检查

测试使用当前机器保留的验收归档、真实单翼示例对话、8° 建网作业和已启动的工作台。请在默认 18762 端口的环境中运行。`tests.release` 核验五份档案、比较文件、链接、访问限制和重启后的示例对话。`tests.offline` 逐页打开总表、单翼、组合分屏与车底视图。`tests.dialogue` 在开发库中验证连续改装、独立单件、歧义澄清和参照切换。

```powershell
$env:AERO_PORT = '18762'
$env:PYTHONPATH = ''
& .\.venv-aero\Scripts\python.exe -m tests.release
node tests/offline.cjs
```

[三件组合与尾翼分屏](../results/agent-plan/kit-vs-wing.png)　[车底测站分屏](../results/agent-plan/underbody-comparison.png)　[8° 网格预览](../results/agent-plan/wing-mesh.png)

## 失败与恢复

- `STALE_REVISION` 表示提交的修订号已落后。重新读 `design_get` 或打开最新历史版本。新版本会保留旧的任务证据。
- `PART_UNRESOLVED` 表示最终网格中找不到预期的零件、间隙或导流通道。根据坐标、支架或安装面提示调整参数。当前精度可能无法保留某些细节，不能跳过该检查。
- `MESH_CHECK_FAILED`、`SOLVER_FAILED` 或 `VERIFICATION_FAILED` 对应不同阶段。打开任务日志可查看原始输出。单独完成 1,000 步不会隐式通过扩展网格及收敛验收。
- `INCOMPARABLE_RUNS` 阻止跨底盘、跨工况比较。`QUALITY_WARNING` 表示可看试算差值，无法作为实车结论。
- 后台与浏览器独立。正常关闭页面不会中止计算。服务重启会重新连接现有 worker。`Stop-Workbench.cmd` 在队列空闲时关闭本机服务与模型进程。worker 异常退出时，原任务进入中断处理，取消标志指向其专属作业组。手动重试生成新任务。重试从不可变装配重新建网求解，不从写到一半的时间步续算。常规「仅建网」完成后再开始计算时，系统优先复用同一装配、同一求解配置的完整网格，逐文件校验后复制到新 WSL 目录，再次抽查壁面。强制重算跳过网格复用。
- 启动问题查看 `local-data/server.log` 和 `worker.log`，推理问题查看 `model-runtime.log`。不要将本机的令牌、会话数据库或模型文件提交到仓库。