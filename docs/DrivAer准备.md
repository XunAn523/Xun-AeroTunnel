# A0 整车基线准备

目标采用 DrivAer 溜背车 `F_S_wM_wW`，包含光滑底板、后视镜与车轮。当前已建好输入目录、[配置草稿](../examples/drivaer_A0.json)及[分件检查脚本](../tools/check_vehicle_surfaces.sh)。尚未取得整车文件，也没有代用户提交模型申请。草稿里的 `null` 等待实测或几何计算填入，不可直接启动求解。

## 模型到位后

1. 从 [TUM DrivAer 几何主页](https://www.epc.ed.tum.de/en/aer/research-groups/automotive/drivaer/geometry/) 获取匹配版本。记录来源、许可、车型代号、原始单位、是否半车和已省略的零件。原始文件单独保存。
2. 将全车转换到米制装配坐标。车头朝 −X，风沿 +X，Z 向上。轴距中点在地面的投影为原点。若拿到半车，先核对对称条件、拼接中面、清除内部封盖，再检查闭合性。参考面积由整车正投影计算。
3. 将车体及四个独立车轮分别导出为 `body.stl`、`fl.stl`、`fr.stl`、`rl.stl`、`rr.stl`。每个文件保留统一的装配坐标和朝向，不对各部件单独居中。车体积分范围要包含后视镜和底板。
4. 在 `\\wsl.localhost\AeroUbuntu\home\aero\aero-data\projects\drivaer-A0\assets` 放入上述五个文件。进入 `wsl -d AeroUbuntu --cd /home/aero` 后运行下方命令。

```bash
bash ~/aero-dev/tools/check_vehicle_surfaces.sh ~/aero-data/projects/drivaer-A0/assets
```

每次检查都创建独立目录 `~/aero-runs/surfaces-…`。`status.txt` 给出缺失项、三角面数、包围盒和连通块数，`log.*` 保存各分件的 OpenFOAM 日志，`SHA256SUMS` 保存输入摘要。脚本对缺件、非法三角面、不闭合和自交返回失败。已用本机样件验证闭合分件通过、三处自交被拦截及缺件失败三种路径。

## 开算前复核

- 逐件检查法向、分离小块和接地处理。用总长、轴距和轮距核对比例与方向，检查轮胎与地面、轮拱、底盘间隙。分件检查不会发现所有部件之间的干涉。
- 填入四轮轮心与滚动半径、整车轴距和迎风面积。用两种分辨率测量轮廓并集面积。不能沿用 motorBike 的 0.75 m²。核对每个车轮最低点的切向速度沿 +X。
- 开发工况暂定 30 m/s、0° 偏航、移动地面、旋转壁面、稳态 k-ω SST。密度 1.2 kg/m³、运动黏度 1.5×10⁻⁵ m²/s、湍流强度 1% 和长度尺度 0.05 m 是方案的初值。复现实验时另建对应的模型尺度、地板、车轮和来流配置。
- 先做 A0 粗网格试算并测资源占用，再做独立重建的 A1。增量判断还要完成 B0、网格与扩域检查。当前脚本只做表面体检，整车字典生成及批处理尚待开发。
