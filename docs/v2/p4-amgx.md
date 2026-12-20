# P4 · NVIDIA AmgX 压力求解与本机调度

[本机工作台](http://127.0.0.1:18762/)　[逐算例 CSV](p4-amgx.csv)　[此前的双车基准](gpu-compute.md)

本机实测后，Cayman S 的无缓存常规新批次优先尝试 AmgX，GR86 继续采用 CPU GAMG。全部 64 次计入报告的续算通过精度检查。15 份正式原始归档的 SHA-256 在测试前后一致，未新增采样和训练任务。

## 如何使用

打开工作台，点击风洞底部的「智能 / CPU / GPU」性能按钮。也可在「任务」中点「性能与数据集」。右侧「新任务求解器」可以选择智能调度、CPU · GAMG、GPU · AmgX、GPU · OGL、GPU · PETSc4FOAM。展开「本机实测」可查看车型均值，选择任一原车或改装算例可以直接看到带符号的风阻、前轴、后轴差值。100 步复核单独显示，避免混入 10 步均值。

- 对所有使用标准固定网格模板的注册车型和导入车型开放，原车与被动装配可走同一条零偏航单点或多速度流程。参照与方案使用相同后端。无同车型实测时，自动模式用 CPU。手动指定 AmgX 须通过本机插件和结果验证。主动风机、空气幕、非零偏航和姿态联合装配继续走原有专用 CPU 流程。
- 在 Agent 中调用 `compute_get` 查看调度。只预检可用 `/mcp study_plan {"vehicle_id":"gr86-zn8","speeds_kmh":[90,108],"parts":{},"backend":"amgx"}`。可将车型 ID 换为其他在册车型。`study_plan` 与 `study_submit` 均支持 `auto`、`cpu`、`amgx`、`ogl`、`petsc`。
- 用户的后端偏好只作用于新任务。已排队、在运行和重试的任务沿用原后端。CPU 的缓存键保持不变。GPU 结果按后端、MPI 进程数、适配器、插件、环境与 AmgX 运行库摘要分开保存。已选 GPU 校验或求解失败时明确报错，避免把 CPU 结果记作 GPU 结果。

![工作台本机实测面板](p4-amgx-panel.png)

## 15 个算例的配对测试

机器为 i9-13900KF、64 GB 内存、RTX 4090 24 GB、驱动 610.88。WSL2 AeroUbuntu，OpenFOAM v2412 DP Int32，12 个 MPI 进程，单卡。15 个已发布归档分别为 Cayman S 11 个、GR86 4 个，含原车、尾翼、风刃、扩散器及组合。网格 1,247,447 至 1,318,638 个单元。所有归档保留原有 `QUALITY_WARNING`。这里验证同输入下的数值一致性，未做实车校准或物理精度认证。

每个 case.zip 对照 PostgreSQL 的 SHA-256，提取原网格与第 1000 步的 p、U、phi、k、omega、nut，共用一次 Scotch 分区并核对分区指纹。每次从同一状态独立运行 simpleFoam，记录第 1001–1010 步。每个后端、每个工况跑一次。CPU、OGL、PETSc4FOAM 轮换顺序，AmgX 单独串行。计时从拉起 mpirun 到退出，含读场、初始化、全部方程和逐步力与力矩输出。排除解压、分区、末步全场写盘、重构和渲染。本次没有调用正式任务队列、额外流场采样或训练。桌面负载、文件缓存与测试顺序可能带来波动。

| 后端 | 10 步平均用时 | 相对 CPU 耗时 | 压力平均迭代数/步 | 最大全车风阻偏差 N | 最大前轴偏差 N | 最大后轴偏差 N | 最大 Cd 偏差 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| CPU GAMG | 9.459 s | 基准 | 4.58 | 0 | 0 | 0 | 0 |
| AmgX | 9.732 s | +2.9% | 9.31 | 0.0437 | 0.1018 | 0.4052 | 0.0000412 |
| OGL | 11.757 s | +24.3% | 131.67 | 0.0631 | 0.0595 | 0.1964 | 0.0000461 |
| PETSc4FOAM | 18.077 s | +91.1% | 129.61 | 0.0621 | 0.0750 | 0.4060 | 0.0000449 |

表内偏差为每组 10 步均值之差取绝对值再跨算例取最大值。逐步比较最大单项载荷偏差为 AmgX 1.105 N、OGL 1.125 N、PETSc4FOAM 1.715 N。短测全部通过均值和逐步判据。不同算法每次迭代的工作量不同，选型依据是实测总用时。CPU 在 12 组短测中最快，AmgX 在 3 组最快。

| 车型 | 组数 | CPU GAMG | AmgX | OGL | PETSc4FOAM |
| --- | ---: | ---: | ---: | ---: | ---: |
| Cayman S | 11 | 9.547 s | 9.828 s | 11.893 s | 17.876 s |
| GR86 | 4 | 9.217 s | 9.466 s | 11.384 s | 18.628 s |

## 100 步复核与选型

两款车都使用已归档的原车 90 km/h、零偏航工况，从第 1000 步重新开始。各做一次 AmgX 和 CPU 对照，运行顺序为 AmgX、CPU。前述 15 个算例短测已包含该工况。此处只复核有竞争力的 GPU 候选。结果只适用于本机这套求解器配置。100 步续算不等价于正式任务从初场完整运行 1000 步。

| 90 km/h 原车 | CPU GAMG | AmgX | 节时 | 平均风阻差 N | 平均前轴差 N | 平均后轴差 N | 最大逐步载荷差 N | 无缓存且显卡空闲时 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Cayman S | 88.873 s | 84.244 s | 5.21% | −0.0019 | +0.0018 | −0.0043 | 0.319 | AmgX |
| GR86 | 83.839 s | 82.139 s | 2.03% | +0.0063 | −0.0027 | +0.0443 | 0.821 | CPU GAMG |

差值为 AmgX 减 CPU。两组 100 步均值与逐步校验合格。Cayman S 的节时仅高于切换门槛 0.21 个百分点，单次复核不足以证明各种改装与车速都能稳定提速。保留手动选项，其他车型按证据独立决策。

[板卡遥测](p4-board.csv) 使用 nvidia-smi 约每两秒读取一次，按各次运行跳过头尾各一次读数。Cayman S 在 AmgX 与 CPU 运行时的整卡显存中位数分别为 8237 和 7020 MiB，GR86 分别为 8226 和 7032 MiB。差值约 1.2 GiB，包含桌面与其他程序的影响。功率、显存和利用率均为整卡读数，无法单独归属于求解器。

### 调度规则

1. 先看本机可用后端、显存和 GPU 利用率。缺少显卡信息、可用显存低于 6144 MiB 或利用率达到 92% 时自动保持 CPU。继续沿用 CPU 负载、系统内存和队列让行策略。
2. 以车型 ID、归档和分区匹配 CPU。需要至少 3 组 10 步对照、同车型 100 步配对证据、所有配对均值与逐步误差合格。保留原先节时至少 5% 的门槛，要求每组 100 步实际墙钟用时满足门槛。
3. 短测中，GPU 与 CPU 总用时的配对比值中位数不得大于 1.10，并要求至少三分之二的算例在首步后有稳定优势。后者用 OpenFOAM 主进程的第 2–10 步平均 ExecutionTime 作辅助判断。AmgX 在 Cayman S 的 10/11 组和 GR86 的 4/4 组满足此项。CPU 的首步进程时间均值 1.391 s，AmgX 为 1.908 s。随后平均分别为 0.837 和 0.794 s/步。进程计时受等待和 MPI 影响，最终决策仍使用 100 步墙钟。
4. 多个后端均合格时选择百步配对用时比中位数最低的后端。缺少长测、超差、签名改变或未覆盖车型时优先 CPU。沿用原有双车对照文件作为尚未部署 P4 证据时的兼容路径。显卡型号、驱动版本或运行库摘要变化后，P4 成绩不再用于自动选型。
5. 预检整个同车型批次。如果使用 CPU 能复用更多已验证工况或队列任务，智能模式优先减少新增点数，保留整批同一后端。手动指定的后端不受此规则影响。

### 精度与校验

- 取车轮和车身所有受力面，原点为项目的轴距中点，按 `D = Fx`、`Df = -Fz/2 - My/L`、`Dr = -Fz/2 + My/L` 和 `Cd = D/(0.5 ρ U² A)` 计算。轴距、迎风面积、密度与速度来自各自算例。下压力以向下为正。与 CPU 配对，风阻及 Cd 偏差上限为 CPU 绝对值的 1%，前后轴分别取 1 N 与 CPU 绝对值的 2% 中较大者。逐步和均值判据分开记录。
- 检查每步压力求解器、残差、完成标志和力矩记录。AmgX 校正后用 OpenFOAM 原矩阵再次计算归一化残差，要求绝对容差 1e-7 或相对容差 0.01，最多校正 3 次。OGL 要求 CUDA 执行器，PETSc 要求 MatMult、KSPSolve 有非零 GPU 工作记录。初次 AmgX 调试在第二步被真实残差检查拦截，修正每次清零校正向量后重新运行，失败记录未计入成绩。
- CSV 中 `seconds` 是墙钟，`speedup` 为 CPU 用时除以后端用时。`delta_*` 是均值的有符号差，`peak_*` 是逐步绝对差峰值，`passed` 与 `steps_passed` 分别是均值和逐步校验。`sha`、`partition`、`log_sha` 可定位和核对输入与日志。各运行日志在 WSL 的 `~/aero-gpu/p4/runs/<series>/<run>/<backend>/<log>/`。隔离试验不计入 PG 的正式算例。

## 显存与数据传输

[OpenFOAM 插件](../../tools/amgx/XunAmgx.C) 将对称压力矩阵映射为单卡问题。12 个 MPI 进程只在第一次交换处理器边界编号，主进程排序并合并重复面，保留拓扑、固定页主机缓冲区和设备缓冲区。每次仅收集对角项、内部面的单份系数、分区边界系数、压力残差。CUDA 核函数在显卡上恢复完整 CSR 数值，解出压力校正量后分发回各进程。其余动量、湍流、初始化、网格和载荷积分仍由 CPU 处理。

[CUDA 实现](../../tools/amgx/Device.cu) 使用 [NVIDIA AmgX](https://github.com/NVIDIA/AMGX) 的 [C API](https://github.com/NVIDIA/AMGX/blob/main/examples/amgx_capi.c)，双精度 PCG、聚合 AMG、SIZE_8、V 循环、前后各 2 次松弛、BLOCK_JACOBI。使用 `AMGX_matrix_replace_coefficients` 和 `AMGX_solver_resetup`，配置最多复用 3 层结构。固定拓扑始终留在设备，每步更新数值并重新设置预条件器。当前实现仅适用单卡、静态网格、世界通信器、DP Int32、标准处理器边界及对称 p 方程。

15 组 AmgX 短测共 150 次压力校正，每组 1 次 setup 和 9 次 resetup。主进程收集均值 9.44 ms，设备调用首轮 149.31 ms，后续 59.98 ms。设备调用含上传、设置、求解及下载，不含首次分配和拓扑构建，不能把首轮差额全部归因于某项优化。

每轮平均上传 51.94 MB、回传 10.37 MB，采用十进制 MB。以每次上传全部非零系数、右端项和初猜并下载解的双精度方案作参照，显式双向数值载荷减少约 39.71%。计算为 `1 - (compact + 2 × rows) / (nnz + 3 × rows)`。这是按接口数组长度核算的有效载荷，未包含首次结构传输、MPI 通信、库内复制或 PCIe 协议开销，不代表整机加速百分比。

## 安装与复现

本机已安装在 AeroUbuntu 用户 aero 的 `~/aero-gpu`，沿用 [GPU 基础环境](../../tools/gpu_build/env.sh)。[conda-forge 的 libamgx](https://anaconda.org/conda-forge/libamgx) 为 NVIDIA AmgX 2.5.0 无 MPI 的 CUDA 12.9 构建，MPI 汇总在 OpenFOAM 插件中完成。实际链接的是该 WSL 环境已有的 CUDA 12.8 库。以下测试覆盖当前组合。更换显卡、驱动、工具链或库后应重新验证。编译命令针对本机 sm_89。

首次安装在 WSL 项目根目录执行，已有安装无需重装。`install.py` 验证固定包的 SHA-256。重建库前确保没有活动求解。保持 shell 文件为 LF。

```bash
source ~/aero-gpu/env
mkdir -p work/p4
for name in libamgx-2.5.0-nompi_hc1e8995_102.conda libamgx-devel-2.5.0-nompi_h31cc52c_102.conda; do
  curl --fail --location "https://conda.anaconda.org/conda-forge/linux-64/$name" -o "work/$name"
  python3 tools/amgx/install.py "work/$name"
done
bash tools/amgx/build.sh
```

准备目录时在 Windows 项目根目录使用现有 V2 连接。读取在册的完整归档和元数据。每个归档都需先有本机可核验的 case.zip 及第 1000 步字段。

```powershell
$env:AERO_V2='live'
New-Item -Force -ItemType Directory work/p4
& .\.venv-v2\Scripts\python.exe -m tools.amgx.catalog work/p4/catalog.json
& .\.venv-v2\Scripts\python.exe -m unittest tests.test_amgx tests.test_compute.AdapterTests tests.test_p345.Routing
```

WSL 中在空闲时顺序执行。默认系列有已完成结果时会复用。需要独立复测时使用干净的测试目录，保留旧 `~/aero-gpu/p4` 及其证据，避免混合不同的输入、版本或轮次。若使用其他车型，把百步列表换成目录中已有的原车 90 km/h 算例。没有可配对的百步复核时只生成短测记录，不自动升级 GPU。

```bash
source ~/aero-gpu/env
python3 tools/amgx/templates.py
python3 tools/amgx/bench.py cpu ogl petsc
python3 tools/amgx/bench.py amgx
python3 tools/amgx/bench.py cpu amgx --series confirm100 --steps 100 --only flow-65c52107ce084c flow-f825474d4bf846
python3 tools/amgx/qualify.py --confirm
python3 tools/amgx/audit.py
```

验证文件为 `~/aero-gpu/p4/qualified.json`。校验器从原始力与力矩日志重算指标，再检查插件、环境、分区、求解器与 CUDA 记录。可用 `python3 tools/amgx/audit.py --release-fields` 复核后仅释放本轮隔离的解压场与分区缓存。原始归档、CSV、日志与逐步载荷保留。重新生成报告只需运行 `qualify.py --confirm`。前端回归使用 `node tests/single-workbench.cjs --amgx`，依赖本机双车数据及服务，拦截提交操作，使用临时会话。

