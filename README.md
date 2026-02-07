# 汽车虚拟风洞

用于乘用车改装前的气动方案筛选。首期目标是在同一工况下比较原车 A 与改装车 B 的阻力和前后轴气动载荷。

## 第一阶段进度

**WSL2、Ubuntu 24.04.5、OpenCFD v2412 与六进程 MPI 已实跑。** 本机通过 motorBike 教程完成三维建网、稳态求解、重构、系数计算、流线和压力表面导出。最新一轮从建网到导出用时 154.36 秒，三次 Linux 求解的力系数文件及最终 U、p、k、omega、phi 一致。

- [打开三维交互报告](results/bike-F72S8bgw/motorBike.html) · 在支持 WebGL 的浏览器里拖动、缩放、切换流线。报告可离线使用。
- [速度切面与载荷曲线](results/bike-F72S8bgw/velocity.png) · [500 步数据](results/bike-F72S8bgw/iterations.csv) · [统计摘要](results/bike-F72S8bgw/summary.json) · [质量检查](results/bike-F72S8bgw/quality.json)
- [网格日志](results/bike-F72S8bgw/evidence/log.checkMesh) · [求解日志](results/bike-F72S8bgw/evidence/log.simpleFoam) · [重构算例归档](results/bike-F72S8bgw/motorBike-case.zip)
- [环境、复跑与 Windows 对比](docs/WSL2续装.md) · [Windows 版报告](results/motorBike-win/motorBike.html) · [DrivAer 整车准备](docs/DrivAer准备.md)
- [离线实施方案](汽车虚拟风洞实施方案.html) · [方案源文档](docs/实施方案.md)

本次对象是摩托车与骑手，来流 20 m/s，353,779 个体单元，稳态 k-ω SST。末 100 步平均 Cd 为 0.41443，Cl 为 0.06432。收紧工作副本的偏斜控制后，标准网格检查通过，仍有局部非流形提示。载荷窗口通过初筛，残差未达标。本次交付用于验证工具链。乘用车基线、改装比较、网格独立性和实验验证还未完成。

## 本机复跑

在项目根目录的 PowerShell 执行。每次运行都创建新目录。终端最后会打印 Windows 报告路径。

```powershell
& 'F:\Anaconda\python.exe' tools/run_motorbike_wsl.py
```

进入 Linux 终端使用 `wsl -d AeroUbuntu --cd /home/aero`。Windows 启动器读取当前项目的脚本，WSL 工作副本在 `~/aero-runs`。解压归档后可用 ParaView 打开 `motorBike/motorBike.foam`，选择 500。归档保留重构场、网格和后处理输出，未包含中间的 processor 目录。

## 轴荷与质量检查测试

以下命令只需 Python 3.8 以上的标准库。Linux 同步副本位于 `~/aero-dev`，可用 `.venv/bin/python` 运行。

```powershell
python tools/compare.py examples/axle_pair.json
python -m unittest discover -s tests -v
```

[合成数据](examples/axle_pair.json)用于检查单位和力矩符号。预期阻力增加 11.88 N，总下压力增加 300 N，前轴减载 50 N，后轴增载 350 N。单元测试也覆盖边界流量、残差与载荷判定。完整的整车开发工况见 [A0 草稿](examples/drivaer_A0.json)，缺失尺寸由实际几何确定。

## Windows 独立计算与文档维护

Windows 参考算例 `motorBike-20261226-212800-8dbde` 的原始目录位于 `%LOCALAPPDATA%\AeroTunnel\runs`。Windows 版直接运行 `python tools/run_motorbike_windows.py`。它使用便携 OpenFOAM 及 x64 Microsoft MPI。完整输出曾在 MPI 退出时出错，最终有效运行保留气动力、三维流场、中央剖面和空间流线。报告用 `tools/motorbike_report.py` 生成，参数依次是计算目录与报告目录。

修改 `docs/实施方案.md` 后用 `F:\Anaconda\python.exe tools/render_plan.py` 再生成离线阅读版。`aero-mvp-start.zip` 是源代码与文档起步包，大型结果文件在项目 `results` 下单独保存。
