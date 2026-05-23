# WSL2 安装与复跑记录

**环境已就绪。** Windows 重启后已确认虚拟机监控程序运行。Ubuntu 已导入为 WSL2 发行版 `AeroUbuntu`。默认计算用户 `aero`，交互式 Bash 自动加载 OpenCFD v2412。没有设置开机或登录任务。

## 直接使用

在 Windows 项目根目录的 PowerShell 运行下方命令。启动器先检查 Windows 报告依赖，在 WSL 的 Linux 文件系统里建网和求解，然后在项目下新建 `results/bike-随机串`，保留日志、报告和算例归档。重复运行会用新目录。

```powershell
& 'F:\Anaconda\python.exe' tools/run_motorbike_wsl.py
```

默认与 Windows 参考算例一样保留力系数、中央切面和空间流线，加 `--full` 则保留附壁流线、EnSight、统计和报告等全部教程输出。计算结束后还会导出车体与骑手的表面数据。若只想进入 Linux 终端或核对环境，运行以下命令。

```powershell
wsl -l -v
wsl -d AeroUbuntu --cd /home/aero
```

在 Ubuntu 的交互式 Bash 里可查看工具版本或单独复跑，不会自动生成 Windows 报告。

```bash
whoami
echo "$WM_PROJECT_VERSION"
command -v simpleFoam snappyHexMesh checkMesh
mpirun --version
cd ~/aero-dev
.venv/bin/python -m unittest discover -s tests -v
bash tools/foam_smoke.sh --match-windows
```

若求解完成后 Windows 报告被中断，可对已有 Linux 目录单独收集。下面用已完成的算例演示，输出路径须为空缺，以保护原始记录。

```powershell
$env:PYTHONPATH = Join-Path $env:LOCALAPPDATA 'AeroTunnel\post-libs'
$case = '\\wsl.localhost\AeroUbuntu\home\aero\aero-runs\bike-F72S8bgw'
& 'F:\Anaconda\python.exe' tools/collect_motorbike.py $case results/recovered-F72S8bgw
```

## 安装记录

| 项目 | 本机已核实的值 |
|---|---|
| WSL | 3.0.5.0，虚拟机架构 2，Linux 6.18.58.1-microsoft-standard-WSL2 |
| Ubuntu | 24.04.5 LTS，amd64，32 逻辑处理器，约 31 GiB 内存，8 GiB 交换空间 |
| OpenFOAM | OpenCFD v2412，Noble 包 2412.260127-1，Open MPI 4.1.6，6 个 MPI 进程已实跑 |
| Linux 环境 | `/usr/lib/openfoam/openfoam2412/etc/bashrc`，Python 3.12.3，项目虚拟环境 `~/aero-dev/.venv` |
| Windows 报告 | `F:\Anaconda\python.exe`，NumPy 1.26.4、Matplotlib 3.9.2、Plotly 5.24.1、VTK 9.4.2 |
| 数据位置 | 计算目录 `~/aero-runs`，发行版及安装缓存 `%LOCALAPPDATA%\AeroTunnel`，最新报告在项目 `results/bike-F72S8bgw` |

安装时核对了 Ubuntu 镜像 [SHA256SUMS](https://releases.ubuntu.com/noble/SHA256SUMS)，使用 `wsl --import` 导入专用发行版。[安装脚本](../tools/setup_ubuntu_2412.sh) 使用 OpenCFD 的签名索引核对软件包。因默认 Ubuntu 源下载较慢，本次安装临时使用中科大镜像获取依赖，保留原有 Ubuntu 系统源。日志在 `/var/log/aero-install.log`，`dpkg --audit` 无待修复项。默认账户通过 `wsl --manage AeroUbuntu --set-default-user aero` 设置。无需再次导入或安装。

启动时有时会看到 localhost 代理无法镜像到 WSL 的提示。本机已正常完成下载和求解，没有修改宿主网络或全局 WSL 设置。运行中曾观察到来宾时钟跳变，因此最新脚本用单调时钟计时，避免按日志的日期和时间相减。绝对时间仅供定位。

## T0 复核

| 运行 | 观察结果 |
|---|---|
| `stock-19fcsIGw` | 保留官方参数，建网 353,724 个单元。最大偏斜 8.82139，14 个高偏斜面，[网格检查未通过](../results/motorBike-wsl/evidence/log.checkMesh.stock)，停在求解前 |
| `bike-2SMc4iaP` | 仅在副本收紧内外部面偏斜上限到 3.8，保留与 Windows 相同的输出，500 步完成，[首轮报告](../results/motorBike-wsl/motorBike.html) |
| `bike-BgAwIGbh` | 保留全部教程函数对象。求解与重构结束后，运行中的脚本被更新，导出中断。单独重做 `foamToVTK` 成功。此轮仅作输出复核 |
| `bike-F72S8bgw` | 启动器固定本轮脚本后，从头执行至报告和归档，退出码 0。[最终报告](../results/bike-F72S8bgw/motorBike.html) 和 [质量数据](../results/bike-F72S8bgw/quality.json) |

三次完成求解的 Linux 作业均从新目录建网，比较文件内容确认 `postProcessing/forceCoeffs1/0/coefficient.dat` 的 500 行系数及第 500 步 `U`、`p`、`k`、`omega`、`phi` 完全相同。原版教程目录保留原样。独立检查仍使用标准 `checkMesh` 判据。保留 10 条局部边与 16 个非流形点提示，未放宽判据来消除警告。

### 同一工作站的两次有效运行

来流 20 m/s，稳态 k-ω SST，6 个 MPI 进程，分区 `hierarchical (3 2 1)`。核对过几何解压结果和主要字典，包括初始条件、湍流模型、建网、求解格式、分区及力系数参考量。两边的 OpenCFD 构建和 MPI 实现不同。数据来自第 401 至 500 次迭代，差值为 WSL2 减 Windows。

| 指标 | Windows | WSL2 | 差值 |
|---|---:|---:|---:|
| 单元数 | 353,779 | 353,779 | 0 |
| Cd 均值 | 0.413725 | 0.414434 | +0.000709 |
| Cl 均值 | 0.064890 | 0.064319 | −0.000570 |
| 前轴等效升力系数 | 0.188411 | 0.188671 | +0.000259 |
| 后轴等效升力系数 | −0.123522 | −0.124351 | −0.000830 |
| 俯仰力矩系数 | 0.155967 | 0.156511 | +0.000545 |
| 建网到表面导出 | 236.75 s | 154.36 s | −82.39 s |

差值按未舍入值计算。Cd 比 Windows 高 0.17%，Cl 低 0.88%。Windows 用[各阶段耗时之和](../results/motorBike-win/evidence/stages.json)，包含额外一次表面导出尝试，Linux 取[单调时钟](../results/bike-F72S8bgw/evidence/timing.json)。用时不含 HTML 生成及压缩。两次记录用于本机资源估算，不能外推到整车或其他设备。

### 可用范围

- 重构后逐单元读取 353,779 个体单元的速度、运动学压力、湍动能及比耗散率，全部为有限值。已核对 500 步前后轴等效升力系数的和以及与俯仰力矩的关系。
- WSL2 的 Cd、Cl 末 100 步样本标准差分别为 0.001050 和 0.001178。对比前一窗口，均值变化 +0.000817 和 −0.000445。两端的载荷窗口都满足项目初筛要求。
- WSL2 的压力初始残差中位数为 1.86×10⁻³，高于 10⁻⁴ 目标。U 各分量、k 和 ω 也未达到 10⁻⁵。第 500 步对 72 个边界汇总的相对流量不平衡为 6.67×10⁻⁸，只核验了这一时刻。
- 缺少末 100 步逐步边界流量、壁面 y⁺ 复核、网格独立性、扩域和实验验证。可以复用的是工作流程，不能据此判断乘用车改装效果。[下一步准备 DrivAer](DrivAer准备.md)。

参考资料包括 [微软 WSL 命令](https://learn.microsoft.com/zh-cn/windows/wsl/basic-commands) 和 [OpenCFD Noble 软件包](https://dl.openfoam.com/repos/deb/dists/noble/main/pool/)。
