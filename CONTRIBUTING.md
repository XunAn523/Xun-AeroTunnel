# XunAeroTunnel 开发与发布

## 历史来源

本仓库在 2026 年 12 月 29 日（北京时间）首次导入。正式目录此前没有 Git 元数据，早期工作区只有空仓库。初次导入使用早期 MVP、20 组局部源码快照和当前项目文件重建功能演进。自首次提交至 `snapshot/05-workbench` 的作者日期、提交日期和合并关系采用模拟日程，覆盖 2026 年的 10 个活跃月份，主要集中在 12 月 4 日以后。这些时间不能用于推断实际工时、交付日期或当时的依赖可用性。

按快照能恢复的粒度组织变更。历史节点可能缺少后续才保存的依赖与文件，未逐一验证可构建性。`snapshot/*` 仅定位重建阶段。工程结论应以算例清单、工况、日志和校验记录为准。导入后的日常提交使用实际系统时间。

## 分支

| 分支 | 起点 | 用途及合并方式 |
| --- | --- | --- |
| `main` | 初始导入 | 默认与稳定分支。通过 PR 接收 dev、release 或 hotfix，保留合并节点。 |
| `dev` | main | 日常集成。功能和修复先合入这里，保持可构建。 |
| `feat/*`、`fix/*`、`perf/*` | dev | 每个分支围绕一个可验证的变化，合入 dev 后删除。 |
| `refactor/*`、`docs/*`、`test/*`、`ci/*`、`build/*`、`chore/*` | dev | 维护、测试和工具调整，流程同上。 |
| `release/X.Y.Z` | dev | 需要冻结测试时创建。只做修复、版本说明和验收。通过后合入 main。 |
| `hotfix/*` | main | 紧急修复直接向 main 提 PR，随后同步回 dev。 |

常驻分支只保留 main 和 dev。短分支按需创建，使用小写英文、数字和连字符。禁止对共享分支强推或改写已发布历史。需要撤销时用 `git revert`。

## 日常操作

首次克隆后在项目根目录执行下列命令。钩子依赖 Git 自带的 sh 和 PATH 中的 Python 3.8 以上版本。

```sh
git switch dev
git pull --ff-only
git config --local core.hooksPath .githooks
git switch -c feat/canard-spacing
```

一次提交只处理一件可独立解释的变化。提交前检查暂存区。下面的文件名仅用于说明一次修改的范围。

```sh
git add app/agent_edit.py tests/test_agent_edit.py
git diff --cached --check
git diff --cached
git commit -m "feat(agent): 支持按车型设置前风刃间距"
git push -u origin HEAD
```

在 GitHub 将功能分支合入 dev。将同一功能的临时提交 squash 为一条，多个有独立意义的提交可以保留。发布时从 dev 或 release 分支向 main 提 PR，合并后从 main 向 dev 同步发布修复。合并后在本地更新 dev 再开始下一项。

## 提交与审查

- 标题使用 `type(scope): 摘要`，最长 72 个字符。可用 `feat(api)!: 更新装配请求字段` 标记不兼容改动，正文说明迁移步骤。PR 标题遵循同样的格式。
- 类型采用 feat、fix、perf、refactor、docs、test、build、ci、chore、revert。范围按模块选用 agent、mcp、cfd、mesh、vehicle、gpu、viewer、db、infra 等。
- 正文说明动机、验证、未覆盖风险和回滚方式。求解器或物理算法变更注明车型、工况、参照、误差及质量门槛。涉及数据库时附迁移和恢复步骤。
- 本地钩子检查分支、标题、暂存路径和文件体积，并阻止直接推送 main、删除 dev 或对 dev 非快进推送。原生合并及撤回消息可以保留。检查只在已启用钩子的克隆中生效。GitHub Actions 检查 PR 来源分支、标题、当前文件树、离线测试与前端构建。
- 不提交密钥、个人配置、数据库、对象存储、原始模型、计算目录和二进制构建产物。单文件上限为 10 MiB，较大的工程文件放在对象存储，通过清单关联。文档截图和脱敏统计表可随代码审查。
- 首次导入时，当前私有仓库套餐不支持服务端分支规则。PR 流程属于团队约定。其他克隆也要启用本地钩子。日后启用服务端规则时，应禁止强推和删除 main、dev，并把 Verify 的 verify 检查作为合并条件。

## 构建与验证

使用独立 Python 3.12 环境和 Node.js 22。以下命令适用于 PowerShell，运行时不要求启动 Docker、OpenFOAM 或 GPU。

```powershell
python -m venv .venv-ci
$env:AERO_V2 = 'off'
.\.venv-ci\Scripts\python.exe -m pip install -r requirements-ci.txt
.\.venv-ci\Scripts\python.exe tools/git_policy.py tree
.\.venv-ci\Scripts\python.exe -m compileall -q app migrations tests tools
.\.venv-ci\Scripts\python.exe -m tests.offline_suite
npm --prefix viewer ci --no-audit --no-fund
npm --prefix viewer run build
Remove-Item Env:AERO_V2
```

只在独立终端或干净副本中运行构建，避免替换运行中工作台的前端依赖。V2 专属工具目录一致性测试在离线模式下跳过。依赖 PostgreSQL、WSL、完整算例或 GPU 的验收按改动范围在本机执行，记录实测结果。CI 不提交 CFD、采样或训练任务。

## 版本

完成发布验收后在 main 的合并提交打带说明的 `vX.Y.Z` 标签。修复递增补丁号，兼容功能递增次版本，不兼容变化递增主版本。预发布可使用 `vX.Y.Z-rc.1`。不得移动已发布标签。首次重建仅建立阶段快照标签，正式版本从完成首次发布验收时开始。
