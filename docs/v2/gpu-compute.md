# GPU 风洞计算与后端对照

新版入口与 15 个算例的四后端复核见 [P4 · AmgX](p4-amgx.md)。下文保留早期双车基准的原始测量口径。

## 日常使用

打开[本机工作台](http://127.0.0.1:18762/)，在三维视图下方点击 **CPU** 或 **GPU**，通过「新任务求解器」切换。面板数字依次显示整机 CPU 和 GPU 占用率。点开可看近 90 秒曲线、内存、显存、温度、功耗和当前任务迭代速度。页面可见时每 3 秒取样，后台暂停。GPU 利用率包含桌面、三维渲染和本地推理。是否使用 GPU 求解以当前任务的后端和日志为准。

- 改装参数页点击「计算并对比」，GPU 使用 108 km/h 的单点批次并显示待提交工况。其他速度在「车速曲线 → 新计算」中输入，支持全部在册车型、原车和装配。两处切换共用本浏览器偏好。原有 CPU 装配流程、建网和预览保留。
- 历史批次、已提交的任务和重试保留创建时的后端。新方案和同速参照使用同一后端。批次和报告可见后端，CSV 含 backend。CPU 原有缓存键保持不变。GPU 结果按求解器版本单独缓存，只有校验后的网格可以跨后端复用。
- MCP 的 `study_plan` 与 `study_submit` 接受 `backend`，可选 `auto`、`cpu`、`petsc`、`ogl`、`amgx`。省略时为智能调度。浏览器偏好只影响手动按钮，不会改写独立 Agent 或 API 的请求。可以在对话框先输入 `/mcp study_plan {"vehicle_id":"gr86-zn8","speeds_kmh":[90,108],"parts":{},"backend":"ogl"}`。提交仍需用户确认。
- GPU 仅处理 simpleFoam 的压力方程。几何、网格、速度初始化、其他方程和后处理保留在 CPU。GPU 不可用、插件签名变化或计算失败时，页面会提示不可用或失败。重新选择 CPU 并新建批次即可继续。系统不把 CPU 计算标成 GPU，也不在失败后自动重复执行。
- 监控读数来自 Windows GetSystemTimes、GlobalMemoryStatusEx、nvidia-smi 与工作台队列。第一帧 CPU 占用和迭代速度需要等第二次采样。接口 `GET /api/compute` 复用工作台会话认证。

## 对照方法

在同一台 i9-13900KF、64 GB RAM、RTX 4090 24 GB、WSL2 AeroUbuntu 上，使用 OpenCFD v2412、双精度、12 个 MPI 进程、scotch 分区、k-ω SST 和零偏航。每车复用原车 90 km/h 第 1000 步已重建的场。Cayman S 源算例为 `flow-65c52107ce084c`，GR86 为 `flow-f825474d4bf846`。同一辆车的三个输入指纹应完全一致。

每组在新目录中重新分区，保留移动地面、旋转轮壁、来流速度、离散格式、压力绝对容差 1e-7 和相对容差 0.01、相同输出频率。顺序运行，计时由 Python monotonic 完成，避免 WSL 时钟校准影响。求解用时从启动 mpirun 至退出，包含加载、100 次稳态迭代和末步写盘，不含分区、建网、后处理与上传。按 1001–1100 步平均，计算前轴下压力 −Fz/2 − My/L、后轴下压力 −Fz/2 + My/L、风阻 Fx 和 Cd。负下压力表示上升力。每组仅测一次，不将小幅用时差解读为稳定的加速比。

CPU 使用 GAMG。PETSc4FOAM 使用 CUDA AIJCUSPARSE、CG 和 Jacobi，12 个进程共用单张卡。OGL 以 GKOCG、块大小 1 的 Jacobi、CUDA executor 和 ranksPerGPU=12 运行。Open MPI 不启用 GPU 直通，跨进程传输使用主机缓冲区。这里比较的是两套实际配置，未穷举求解器和预条件器组合。

两车的 log.extended 分别提示 1 和 2 处相邻单元共享多面。PETSc4FOAM 上游版本在矩阵中将重复坐标合并后仍按原始序号写入，Cayman S 首次测试初始压力残差约 0.145。构建脚本中的 `shared_faces.py` 将相同坐标映射到同一 CSR 位置，每次更新前清零并累加，修复后首步约 0.0026。只修改独立编译的插件源文件。OGL 和 Ginkgo 使用固定兼容版本。两套后端均在 GR86 完成了从第 0 步初始化、短求解和重建检查。

通过标准为压力求解达到容差、程序正常完成、实际使用 GPU、与 CPU 同一输入、两车的平均 Cd 与风阻误差分别不超过 1%，前后轴各自误差不超过 max(1 N, 该轴下压力绝对值的 2%)。PETSc 检查 log_view 中 MatMult、KSPSolve 的 GPU 浮点运算占比，OGL 检查每步的 cuda 求解器记录。这里的比较只验证后端对同一离散问题的求解一致性。源算例有收敛质量警告，应保留这些警告，不能用作实车精度证明。

## 本机实测与选择

Cayman S 含 1,308,132 个体单元，GR86 含 1,247,741 个体单元。表中给出 100 步总耗时、CPU 用时除以当前用时、压力方程每步平均线性迭代数，以及同一段内的平均载荷。倍率大于 1 表示更快。

| 车 | 后端 | 用时 (s) | 相对 CPU | 压力迭代 | 风阻 (N) | 前轴下压力 (N) | 后轴下压力 (N) | Cd |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Cayman S | CPU · GAMG | 85.80 | 1.000× | 4.82 | 210.4573 | -58.1091 | -174.8519 | 0.2816865 |
| Cayman S | OGL | 92.54 | 0.927× | 135.94 | 210.4505 | -58.1093 | -174.8452 | 0.2816774 |
| Cayman S | PETSc4FOAM | 162.28 | 0.529× | 135.09 | 210.4489 | -58.1092 | -174.8464 | 0.2816752 |
| GR86 | CPU · GAMG | 83.78 | 1.000× | 4.93 | 249.7105 | 98.5810 | -12.6097 | 0.3393171 |
| GR86 | OGL | 95.06 | 0.881× | 145.92 | 249.7170 | 98.5746 | -12.6029 | 0.3393261 |
| GR86 | PETSc4FOAM | 166.49 | 0.503× | 142.42 | 249.7195 | 98.5789 | -12.5979 | 0.3393294 |

下表为 GPU 结果减去 CPU 结果。

| 车 | 后端 | 耗时变化 | Δ 风阻 (N) | Δ 前轴 (N) | Δ 后轴 (N) | Δ Cd |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Cayman S | OGL | +7.8% | -0.00687 | -0.00023 | +0.00676 | -0.00000919 |
| GR86 | OGL | +13.5% | +0.00657 | -0.00638 | +0.00676 | 0.00000893 |
| Cayman S | PETSc4FOAM | +89.1% | -0.00845 | -0.00011 | +0.00552 | -0.00001131 |
| GR86 | PETSc4FOAM | +98.7% | +0.00902 | -0.00209 | +0.01171 | 0.00001225 |

两套 GPU 后端均通过本机一致性检查。四组比较中，风阻、前轴、后轴的最大绝对差分别为 0.00902 N、0.00638 N、0.01171 N，Cd 最大绝对差为 0.00001225。表中保留多位小数供核对数值差异，这些小数位不能代表实车测量精度。

**默认使用 CPU · GAMG**。这两辆车在当前网格、工况与硬件上均以 CPU 耗时最短。要试用 GPU 可优先选 OGL，保留 PETSc4FOAM 供对照。压力方程线性迭代数、矩阵组装与传输、MPI 通信以及在 CPU 上运行的方程都会影响总时间。尚未分离各项开销。更大网格、其他速度、改装组合及完整冷启动需要单独复测。

[实测汇总 CSV](gpu-comparison.csv) · [逐步载荷 CSV，共 600 条](gpu-traces.csv) · [性能面板截图](gpu-monitor.png)

## 环境与恢复

运行目录为 WSL 的 `/home/aero/aero-gpu`。本机直接使用 `source ~/aero-gpu/env` 启用该终端的 CUDA 12.8、PETSc 和 Ginkgo 动态库。工作台仅在 GPU 求解阶段自动加载该文件。保留 Windows 驱动、系统 OpenFOAM 和原有 CPU 路径。

| 包 | 固定版本或提交 |
| --- | --- |
| CUDA 开发包 | 12.8，sm_89，36 个 CUDA 和 Ubuntu 依赖包的地址、大小、摘要见 [packages.json](../../tools/gpu_build/packages.json) |
| [PETSc](https://gitlab.com/petsc/petsc) | v3.24.5 |
| [PETSc4FOAM](https://gitlab.com/petsc/petsc4foam) | cb1badc 加本项目共享面修复 |
| [Ginkgo](https://github.com/ginkgo-project/ginkgo) | v1.11.0 |
| [OGL](https://github.com/hpsim/OGL) | 8ea635f |

在新的 Ubuntu 24.04 WSL2 环境中，先安装 OpenCFD v2412 开发包、Open MPI 开发包、gcc/g++、make、git、curl、Python 3.12，确认 WSL 能访问 RTX 4090。在项目根目录以 aero 用户运行 `bash tools/gpu_build/install.sh`。该脚本用于同架构重建，不会升级系统驱动或改动 OpenFOAM 全局配置。网络、源站旧包可用性和项目工具链版本会影响重建。现有已验收环境不需要再次安装。

复测应在队列空闲时进行，避免同时提交其他计算。以下命令只适用于本机现有的两组原车目录。每轮在 `~/aero-gpu/bench` 下生成独立目录，并打印路径。重建场需要事先就绪。请勿把生产算例目录改名或覆盖。

```bash
source ~/aero-gpu/env
set -e
cd /mnt/h/CodeX/XunAeroTunnel
runs=()
for car in cayman-9w41caxj cayman-xfvf2gsk; do
  for engine in cpu ogl petsc; do
    result=$(python3 tools/gpu_benchmark.py "$car" "$engine" --steps 100)
    echo "$result"
    runs+=("$(echo "$result" | tail -1 | python3 -c 'import json,sys;print(json.load(sys.stdin)["case"])')")
  done
done
python3 tools/gpu_qualify.py "${runs[@]}"
```

最后一条命令生成本机 comparison.json 和 comparison.csv，不会启用后端。核查后用相同参数再加 `--enable` 可原子更新 `qualified.json`。后端会校验两辆车的对照结果、适配器代码、运行环境和插件文件摘要。切换回 CPU 不依赖 GPU 插件，不需要卸载驱动。重建前应备份专用运行目录和现有报告。

## 交付检查

- Python 单元测试和数据库回滚测试覆盖硬件缺失、插件变更、CPU 旧键兼容、三后端缓存和幂等隔离、同后端任务共享、未达容差和 GPU 证据缺失。
- `node tests/compute-ui.cjs` 在浏览器内读取实际状态，检查切换、单点确认、批次预检和窄屏布局。测试阻止提交求解，刷新前恢复当前测试标签页的 CPU 选择。
- 当前对照使用生产源算例的独立副本。汇总值和每步载荷保存在报告旁的 CSV，运行机的测试日志与配置在 `~/aero-gpu/bench`。复测需重新从原件创建副本。
