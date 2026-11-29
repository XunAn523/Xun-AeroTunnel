# V2 落地、迁移与验收计划

[返回设计文档](README.md)　[界面预览](agent-preview.html)　[数据库设计](schema.sql)　[检索查询](retrieve.sql)　[基础服务样例](compose.example.yaml)

**实施记录已另行整理。** 参阅[本机运行与恢复](operations.md)、[P0–P6 验收](validation.md)与[生产迁移文件](../../migrations/versions/001.sql)。以下为实施前评审的计划。

**原设计交付边界。** 本次提交设计文档、演示页和可验证的技术样稿。现有站点仍使用原前端、SQLite 和本地文件。未启动 Docker、迁移正式库、上传对象或调用外部推理。下列工作量以一名熟悉当前仓库的开发者估算，包含开发自测，不含下载等待、OCR、多用户、改变求解精度及新一轮风洞计算。

## 1　实施路线

| 阶段 | 人日 | 工作项与退出条件 |
|---|---:|---|
| P0　冻结验收基准 | 0.5–1 | 保存现有 UI 截图、49 项工具定义、正式库快照、源文件与算例哈希、5 个已求解版本、8° 网格、历史档案清单。建立隔离演练目录 |
| P1　服务与数据库 | 1.5–2.5 | 确认 Docker Desktop 的 WSL2 后端或 WSL 内 Docker Engine 二选一。启动 Compose 演练实例，验证 PG 扩展、S3 权限、断电重启、备份与恢复，完成 Alembic 初始版本 |
| P2　圆角左栏和历史 | 2–3 | 实现会话 API、先存后执行、左栏列表和查询，在演练库导入旧会话和相关修订。历史可续聊、任务可定位，右侧零布局变化 |
| P3　算例与对象存储 | 3–5 | 导入结构化载荷与测站，上传并核验对象，迁移作业、修订和事件，旧链接与工具契约兼容。复算基准并演练失败恢复 |
| P4　知识库与检索 | 3–4 | 导入 PDF、Markdown 与项目资料，生成已核验算例摘要，完成切片、索引、资料版本、混合检索和引用跳转 |
| P5　问答与可选外部模型 | 2–3 | 数值路由、文档问答、权限约束、引用校验、外部出站预览、降级和评测。模型无法改变已核验数字 |
| P6　切换与发布 | 1.5–2.5 | 恢复演练、最终增量导入、正式启动器切换、故障回退测试、回归及监控 |

**首个可演示版本 P0–P2 预计 4–6.5 人日，总计 13.5–21 人日。** 第一阶段即可验证最重要的历史交互。正式写入切换统一安排在 P6，避免一半会话在 SQLite、一半在 PG。

## 2　工程改动清单

| 现有位置 | 建议拆分或保留 | 关键测试 |
|---|---|---|
| `viewer/workbench.html`、`studio.css`、`studio.js` | 增加 `viewer/agent/{panel,history,composer,sources}.js` 和局部 CSS。现有 esbuild 增加工作台入口，FastAPI 静态文件白名单同步更新。`scene.js` 和渲染器继续使用原接口 | 会话列表、输入法、断线、Tab 键、左右分隔拖动、原相机和图层状态 |
| `app/store.py` | 拆成 `db/session.py`、`repositories/`、`services/` 和 `migrations/`。替换 SQL 方言、事务和按 JSON 全表遍历的队列；保留业务 ID 与版本冲突错误 | 重复请求、并发改名、两个窗口续聊、500 条以上队列 |
| `app/server.py`、`tools.py`、`views.py`、`stdio.py` | HTTP、MCP、SSE 共用服务。事件、截图、命令回执和附件均改用新存储。静态令牌留在本机受保护目录 | 旧 49 工具、HTTP/stdio、一致错误、重连和截图 |
| `app/agent.py`、`model.py` | 新增只读意图路由、事实提供器和证据检查。保留执行计划、数字规范化、幂等键与 MCP 调用 | 问答不能启动 CFD，明确执行才可写入，模型故障时仍能查询事实 |
| `app/worker.py`、`app/stop.py`、`launch.py` | 增加 PG 租约、作业归属、启动自检和暂停领取。保留 WSL 进程组、检查点和指定作业取消 | 重启、失联、租约超时、原进程仍存活、一机一个 MPI 求解 |
| `results.py`、`certify.py`、`matrix.py`、`mesh_preview.py`、`tools/stock_report.py` | 新增 `storage/s3.py`、`services/publish.py` 与独立场景包。保留归档原件、原车旧入口、已有核验程序和离线导出 | 五个算例逐字段对账，断点读取、对象丢失、离线恢复 |
| 新增 `app/knowledge/` | 导入、去重、解析、分词、编码器、检索与引用。单独依赖锁文件，和仿真科学环境隔离 | 文档替换失败、撤下、中文短词、页码、表格单位、无证据问题 |
| `Open-Workbench.cmd`、`Stop-Workbench.cmd` | 现有入口延续。新版本先探测 Docker 和服务，再启动本机应用。退出时先检查活动作业，默认只停应用，保留数据卷 | 空闲退出、活动作业拒绝关闭、启动失败有可读原因 |

### 对外契约

延续 `POST /api/tool/{name}` 和 `/mcp`。工具输入由同一份类型定义生成，新增能力采用下列拟定工具名。首发前导出实际 `tools/list` 与版本清单，不再让 [launch.py](../../app/launch.py) 通过固定工具总数等于 49 判断启动成功。改用服务身份、API 版本和必需能力子集。`/api/chats` 在过渡期作为只读兼容入口。

| 接口 | 关键字段与行为 |
|---|---|
| `conversation_start / send / get` | 保留旧调用形状。新前端传 `request_id` 与可选 `expected_version`。增加 `conversation_id`、`turn_id`、`version`、`state` 的异步回执。旧客户端默认等待既有响应 |
| `conversation_list / messages` | `query, archived, cursor, limit` 与 `before_seq` 分页。列表只返回 ID、标题、最后时间、摘要、置顶与归档状态。详情按需读工具和引用 |
| `conversation_update` | `conversation_id, expected_version, request_id`，只允许标题、置顶、归档、恢复。版本落后返回 409 及最新版本，不能覆盖已保存消息 |
| `knowledge_import / list / get / reindex / retire` | 浏览器通过受控上传接口取得 `artifact_id`，导入工具仅接收已授权对象 ID。返回 `document_version_id` 和 `job_id`。撤下保留引用历史 |
| `knowledge_search / citation_get` | `text, source_ids, run_ids, scope`。返回出处、片段、版本、位置、可见状态。引用通过本机代理打开 |
| `GET /api/events` | 复用 SSE，增加 `turn.accepted`、`turn.progress`、`turn.completed`、`source.ready` 等事件。窗口重连后按 `Last-Event-ID` 回补。旧游标过期时提示刷新快照 |

### 会话、队列和事件边界

- **写入顺序。** 第一个事务按会话串行检查幂等键、正文摘要与版本，保存用户消息、turn 和 outbox。先返回“已保存”，再进行向量化或执行外部操作。第二个事务持久化助手消息、引用、结果 ID、更新后的修订与事件。并发重复请求返回原状态，同一键不同内容返回冲突。同会话已有生成中的轮次时展示排队提示，首版由客户端保留待发送草稿。
- **长作业。** 生成中的 turn 和长时间求解分离。提交后助手消息即可完成并关联 job，用户可继续修改下一版。任务运行事件属于原修订。变更方案、切换历史或关闭窗口均不得把旧结果写到新版本。
- **领取。** 短事务使用 [FOR UPDATE SKIP LOCKED](https://www.postgresql.org/docs/current/sql-select.html#SQL-FOR-UPDATE-SHARE) 领取排队记录，单 CFD 槽位由数据库唯一索引兜底。抢占失败正常退避。每 10 秒续租、建议租期 60 秒；更新必须带 lease_epoch。租约过期先核对 WSL 作业标识和进程状态，无法确认时暂停同槽位，严禁直接启动第二个求解器。
- **幂等。** 计算键包含装配、源几何、轮体、网格与求解配置、版本和统计窗口。不同参照可复用同一候选解，各自生成比较记录。每个请求保留自己的 compare_to 和关联，避免去重后参照串线。
- **事件。** 模型 token 不逐个写入数据库。长回复按短间隔合并成增量，最终正文持久化。事务末尾在项目计数行分配递增序号，写事件后仅 [NOTIFY 事件键](https://www.postgresql.org/docs/current/sql-notify.html)。服务先提交 [LISTEN](https://www.postgresql.org/docs/current/sql-listen.html)，再补读事件。通知中断时按游标补偿，浏览器按序号去重，不把通知当作持久队列。
- **访问。** 原有本机 Host、Origin、同源会话和 MCP 令牌规则保留。PG 迁移、应用与只读检索分角色。模型没有数据库连接、任意 SQL、文件路径或系统命令权限。对外 API 密钥通过本机环境或凭据库注入，工具审计仅存经筛选的参数与引用。

## 3　Compose 演练与环境

检查时本机没有发现可调用的 Docker CLI 或运行中的 PostgreSQL 服务。正式环境仍可正常使用。未来先确认 [Docker Desktop 与 WSL2 设置](https://docs.docker.com/desktop/features/wsl/)，在独立 Compose 项目中演练。WSL 已装有 OpenFOAM，禁止重置发行版、覆盖现有工作区或让数据库占满求解器资源。

1. 从 [pgvector 镜像列表](https://github.com/pgvector/pgvector#docker) 验证 PostgreSQL 17 的可用镜像，从 [SeaweedFS 官方示例](https://github.com/seaweedfs/seaweedfs#docker) 验证 `mini`、`/bin/sh`、`/usr/bin/weed`、凭证文件和桶创建方式。把测试通过的镜像摘要写入 `AERO_PG_IMAGE`、`AERO_S3_IMAGE`。版本升级须在另一份恢复库演练。
2. 为演练单独创建 `local-data/v2-rehearsal/secrets/` 下的 `pg_admin`、`s3_access`、`s3_secret` 三个无 BOM 单行文件，限制本机 ACL。使用 [Compose secrets](https://docs.docker.com/compose/how-tos/use-secrets/)，凭证不写入样例或 Git。PG 引导账号仅用于建库和授权。应用用独立最小权限凭据。
3. 演练和正式部署必须分开项目名、桶、卷、端口、密钥。命名卷放在 Docker 管理的 Linux 存储中。先检查 Docker 数据盘剩余空间，H 盘的可用空间不能替代该检查。初始容量按每 100 个约 197 MiB 的新算例预留约 19.2 GiB 原始结果，另计原模型、可复用网格、索引、WAL、工作副本及独立备份。首轮不设自动删除。
4. 下列命令用于准备完成后的演练，当前尚未执行。`config --quiet` 先做 Compose 层校验。PG 就绪后还要探测扩展与读写权限，S3 需要带签名的上传、范围读取、下载、哈希回读及匿名访问拒绝测试。不要只以容器已启动为准，参见 [Compose 启动顺序](https://docs.docker.com/compose/how-tos/startup-order/)。

```powershell
Set-Location -LiteralPath 'H:\CodeX\XunAeroTunnel'
$compose = '.\docs\v2\compose.example.yaml'
docker compose -f $compose config --quiet
docker compose -f $compose up -d
docker compose -f $compose ps
docker compose -f $compose exec -T db pg_isready -U aero_bootstrap -d xunaero
```

`schema.sql` 是空库演练设计稿。实施时拆为扩展、核心表、载荷与文件、会话及任务、知识库、查询视图六组 Alembic 迁移，另配角色和授权。数据库使用 UTC 与 timestamptz，界面按本地日期分组。生产与测试使用各自的连接串、桶和凭据。启动时版本落后只显示迁移说明，不偷偷切回 SQLite。

## 4　迁移方案

**保留旧库和旧归档直至恢复演练通过。** 演练环境不接入真实求解队列，避免导入任务被误执行。迁移器拟提供 `inventory / dry-run / import / reconcile / cutover / rollback-export` 子命令，以下是实施规格，当前仓库尚未提供这些命令。

| 数据源 | 落点与处理 | 必须核对 |
|---|---|---|
| `local-data/projects.sqlite` | 使用 SQLite 在线备份 API 生成一致副本，按源主键全量扫描 objects、receipts、events。`workbench.sqlite` 是开发库，禁止混入正式库 | 对象逐类计数、快照哈希、ID 映射、原有幂等回执。不得走只返回 500 行的应用接口 |
| 会话对象 | 旧 messages 每项拆为一条 turn、用户与助手消息、工具调用和结果引用。旧 ID 保留在来源映射。保留 4 条空对象的追溯记录，默认列表隐藏无消息会话 | 正文、顺序、时间、错误、确认状态、参数来源、活动修订、父修订与任务。无历史参照时显示“旧记录未保存”，禁止编造 |
| 车辆、装配、修订、作业 | 先导入基线和模型，再插入装配、版本、任务与关联。使用延迟外键校验处理版本头和父指针。8° 保存为 mesh_only，记录检查点摘要 | 原车 BODY、四轮哈希、装配键、旧 run_id、job_id、导入关系、实际网格文件。没有求解时保持载荷空缺 |
| `results/cayman-*`、`local-data/verified`、比较报告 | 完整核验后导入归档和独立场景包；逐步载荷及测站明细用批量 COPY。旧底盘或未校验版本独立标记，仅供回查 | 当前可比 5 份，各 1,000 步、7 站、9,800 个采样点。检查 SHA-256、时间窗口、单位、空值、正负号和作用面 |
| `model`、`work/underbody`、长期日志与报告 | 上传原始模型、许可证、来源说明、关键校正输入、STL、网格和程序无法重建的原件。核验后写 artifact 角色与关联 | 同一摘要只存一份内容，多处引用均要保留。不能只迁移 HTML 而遗漏原始 case.zip、geometry.zip 与低位通道数据 |
| 项目资料和导入文档 | 审核后建立可检索来源并异步索引。重放按来源、内容摘要、提取器版本和编码器版本去重 | 历史聊天、真实密钥、测试会话和未授权文档不进入向量检索 |

每项写入 `migration_item` 的来源、源键、内容摘要、目标 ID 和状态。迁移中断后只续传缺失或校验失败的内容。对账既比较计数也检查明细与哈希。旧作业、导出物与重复归档按用途分别管理，不能用任务数代替独立求解次数。

### 切换、回退与备份

1. **演练。** 保持 V1 在线，使用快照和不可变归档导入独立数据卷。校验后以只读方式在新端口并列对比。旧服务继续作为唯一写入端。
2. **维护窗口。** 停止领取和接受新任务，等待现有任务结束。再取一致快照，补进变更的会话、作业、事件和文件。核对未完成请求和外键，生成迁移批次清单。禁止将运行中作业当成新队列项直接重放。
3. **只读验收。** 新版先只读。确认打开历史、五份三维结果、下载、A/B 复算、S3 随机抽样恢复和完整备份恢复都通过。失败直接回 V1。通过后切换启动器与配置，开放写入，V1 保留只读副本。
4. **切换后出现故障。** 立即冻结写入与队列。优先修复或恢复 PG 与对象服务。确需回旧程序时，导出切换点后的消息、修订、任务、对象和映射，转换到新的 SQLite 副本与文件目录后逐项对账。无法无损表示的文档、向量及引用另存版本化导出并保持 V2 可恢复。未经对账不启用旧库写入。
5. **备份。** 每日生成 [PG 自定义格式备份](https://www.postgresql.org/docs/current/app-pgdump.html) 与对应的对象哈希清单，对象按清单复制到独立存储。备份期间暂停清理，记录扩展、角色、镜像、索引和编码器版本。每月恢复到新卷并验证五份算例。首版建议 RPO 24 小时、RTO 4 小时，需以恢复演练确认。单机命名卷本身不承担备份。

## 5　验收标准

| 项目 | 必须通过的检查 |
|---|---|
| UI | 1440、1024、390 px；左栏可切换与检索历史，右侧工作区宽度误差不超过 1 px，直角、工具、相机、分屏和原始边线保留。历史搜索不能触发新的求解或重建场景 |
| 历史 | 标题、正文、连续对话、置顶、归档、恢复、浏览器刷新与服务重启。发送后强制停止模型，用户消息仍存在，重试不得重复创建修订和 CFD 任务 |
| 旧数据 | 对照原始正式库，无遗失的非空对话和未解释的外键。重复迁移不增加记录。大文件回读哈希与原件一致；丢失原件时阻止新增结果发布 |
| 数值 | 5,000 条真实载荷、35 站和 49,000 个现场采样点。D 与前后轴合计误差 ≤ 10⁻⁶ N。单翼相对原车 ΔD +173.51 N，Δ阻力 +49.35 N。组合相对单翼 ΔD −98.06 N。A−A 为零 |
| 误用拦截 | 8° 仅建网、112 mm 历史、少一步、不同工况均不得进入当前对比。单翼仍有净升力时不得称已产生净下压力 |
| 知识问答 | 初始标注集 60 题。20 个结构化载荷与工况题、20 个资料定位题、10 个上下文与多来源题、10 个缺证据或越界题。结构化数字与参照全对、拒绝题全对。资料定位题至少 18/20 在前 5 条找到正确章节或页，引用都能回到版本原文 |
| 服务故障 | PG、S3、编码器、外部模型、WSL 逐项停用演练。无法保存时不显示已保存。向量模型故障仍能查数值和关键词。S3 中断可看已有指标，但须显示原件不可用并暂停新增核验。PG 断开暂停新任务 |
| 性能目标 | 在本机 1,000 会话、10 万条消息和 1 万片资料测试集上，预热后执行至少 100 次，历史首屏 P95 ≤ 300 ms，混合检索 P95 ≤ 1.5 s，排除模型生成。若未达标先采集执行计划，再决定加索引或更换模型。以上是目标值 |
| 兼容和权限 | 旧 49 项工具全部回归，新增项按清单逐个调用。验证匿名 S3 访问拒绝、无令牌 MCP 拒绝、外部模型关闭时无推理出站。输入、文档和工具输出均不能越权执行写操作 |

## 6　这次设计验证了什么

- [交互原型](agent-preview.html) 已在本机 Edge 的隔离窗口测试搜索、置顶、改名、归档、恢复、发送、刷新和 1440/1024/390 px 无整页横向溢出。演示页使用独立本地存储，仍需在真实工作台复测右栏尺寸和行为。
- [SQL 验证脚本](verify-design.mjs) 通过 PGlite 0.6.4 的内存 PostgreSQL 19 环境与 vector 1.0.0 执行 [DDL](schema.sql) 和[混合查询](retrieve.sql)。导入五个真实算例 5,000 步载荷，核对单翼差值。另用测试记录验证四类排除、资料范围、撤下、单会话生成和单 CFD 槽位。向量为人工构造，仅验证 SQL 逻辑，未测真实检索质量。
- [Compose 样例](compose.example.yaml) 已做 YAML 语法解析。未做 Docker 启动、目标 PostgreSQL 17 兼容性、S3 联调、正式迁移、数据库并发压测和备份恢复演练。当前尚未接入新的向量编码器、PDF 处理器或外部 API。

在当前项目根目录复现 SQL 样稿验证，可使用 Node.js 与下列隔离目录。脚本仅读取原有 CSV，在内存里创建表和测试数据。

```powershell
npm.cmd install --prefix work/v2-check --ignore-scripts --no-audit --no-fund --save-exact @electric-sql/pglite@0.6.4 @electric-sql/pglite-pgvector@0.2.0
Copy-Item -LiteralPath docs/v2/verify-design.mjs -Destination work/v2-check/verify-design.mjs
node work/v2-check/verify-design.mjs
```