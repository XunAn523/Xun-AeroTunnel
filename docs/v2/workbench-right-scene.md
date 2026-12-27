# 风洞工作台 · 右侧三维视图与同级导航

[打开 GR86](http://127.0.0.1:18762/?run=flow-15d8d05b19544c&tab=loads)　[打开 Cayman S](http://127.0.0.1:18762/?run=cayman-dpnz8f04&tab=loads)　[查看装配](http://127.0.0.1:18762/?run=flow-15d8d05b19544c&tab=parts)

桌面从左向右依次为会话、功能栏、当前参数和三维视图。拖动参数区右边界改变宽度，向右拖动放宽参数区，双击恢复。展开三维时保留功能栏。竖屏将功能栏放在顶部，参数区在画面下方。较窄的手机横屏保留参数与车模并排，点击底部标签看明细，再点「恢复视图」返回。

![GR86 粒子与实时渲染信息](right-scene-particles.png)

[全截面自适应粒子、体积烟雾和原车同步对比](gpu-flow-zones.md) 可直接从三维区下沿开启。

## 操作路径

- 三维画面下方可以直接切换「车身」「粒子」「烟雾」，右侧显示帧率与输运秒数。暂停时刻保持不变。车身保留原有 Cp 和表面网格。点击「流场」可调发射位置、粒子数量、画质和同步方式。左下角的渲染后端和底栏的 CFD 求解器各自标记，选用 CPU 求解器时也可以用 WebGPU 查看已有速度场。
- 在「空力分析 → 三维」查看设备、车身后端、三维流场模式、渲染尺寸和帧率。显示设备信息以浏览器提供的数据为准。无有效流场或草稿正在编辑时保留入口，说明不可用原因。切回有归档的构型再播放。示踪采用存档速度场，不会计算新的气动力。
- 「三维、流场、分区、效率图、轴荷平衡、车速曲线」保留在同一行。分区内部另设单车、双车与指标选择。工况、对比和分析入口可直接横向切换。计算预检把清单作为附加标签，保留装配清单、安装检查、装配版本和日志。
- 「装配」的撤销、重做、保存方案常驻参数区顶部，参数和参照方案在其下方独立滚动。改装草稿不自动调用求解、网格生成、采样或训练。

[装配实屏](right-scene-parts.png)　[分区分析](right-scene-zone.png)　[手机竖屏](right-scene-flow-390.png)　[手机横屏](right-scene-flow-568.png)

## 本地验证

在仓库根目录启动现有服务后执行。自动化脚本使用独立浏览器上下文、测试会话和只读的已有算例。覆盖两款车型、软硬件渲染、分区、深浅主题、速度曲线、装配、任务、工程项目和对话工作流。禁止提交作业、实际导入和保存方案。不会对删除、提交、上传等写操作进行真实点击确认。

```powershell
node tests/single-workbench.cjs --gpu --capture --right-scene
node tests/single-workbench.cjs --gpu
node tests/single-workbench.cjs --gpu --capture --p111213
node tests/single-workbench.cjs --webgl --scene
node tests/single-workbench.cjs --webgl --areas
node tests/single-workbench.cjs --agent
node tests/single-workbench.cjs
```

[布局与导航](../../viewer/workbench-shell.js) · [布局样式](../../viewer/workbench-shell.css) · [渲染控制](../../viewer/gpu-panel.js) · [浏览器操作回归](../../tests/scene-navigation.cjs)

