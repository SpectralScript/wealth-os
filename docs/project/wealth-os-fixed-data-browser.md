# OS-P02-S02 固定数据浏览

类型：当轮交付与验收边界
状态：开发范围已完成；验证结果由同名机器证据记录
核验日期：2026-10-24

本轮复用数据资产页、唯一 `QuantGateway` 和现有平台 Worker。新增固定版本列表、详情和查询预览，浏览不触发采集或准备。技术数据仍由 WealthQuant 的公共 `DataVersion`、`WorkspaceData.catalog_versions/describe/query` 提供；平台不保存第二份技术目录，不实现修订选择或技术 writer。

机器记录：[固定数据浏览证据](wealth-os-fixed-data-browser-evidence.json)。前置为 [P02-S01](wealth-os-source-capability-catalog.md) 与 [S10](wealth-os-source-runtime.md)。前置证据的源码及制品绑定在本轮开始时全部复验通过；本轮保留其原始 JSON、文档和附件，不将历史 hash 改成新实现的 hash。

## 输入身份

- WealthOS：`feat/wealth-quant-integration`，HEAD `4090cd04ba07241b9bd52bcbed1920970d826f40`；开始时有 152 项未提交文件，保留既有工作。新增及续改文件见机器记录。本轮不提交 commit、不切分支、不部署。
- 直接 editable 消费相邻 `../wealth-quant`，版本 `0.2.0`，commit `ca38162e57ecd9d10bb69493542a149aa9c37198`，dirty 工作树；2,346 项内容摘要 `7f3d7b1d096c191d93ab9f07ff16f03a0ca916248c9d4b569bc55e94c77068de`。
- 公共事实契约 SHA-256：`c2e0a0dc6b5a2955ee5b201f68d4947ed13463573ca90240cfc1d392e5786306`；开发锁 `e9bd711a2a3881aa27642d5f6927dd42fec94305415c913e2cc99c819a331868`；环境身份 `sha256:3c50993b35415bc42eb03d4fd0a675dffde13f6a5798da8eb568796474d6aeb4`。
- 保留 a6 wheel SHA-256 `45c7ded1abb035e68e2690e39cd2f7339ae0217d7bd356e17dd84d30bd95f9eb`；相邻 0.2.0 wheel SHA-256 `b9b1f422bcb3be2b56a7d216e7b840932f4cc812aa57a3b67486bf01ebf941e1`。两者仅核对历史/候选身份；候选静态预检单独归档，不代替源码验证或发布准入。

## 职责与入口

| 所有者 | 本轮职责 | 明确边界 |
| --- | --- | --- |
| WealthQuant | 技术版本内容身份、DataSpec/Arrow Schema、物理统计、来源及传递谱系、Query 修订选择、扫描校验、公共 writer | 不识别平台用户、共享权限或浏览器游标 |
| WealthOS 应用服务 | `FixedDataBrowser` 的授权登记、标准产品引用、每次访问授权、签名分页和响应预算 | 登记 UUID 不是 DataVersionId；不根据产品旧字段猜测技术 Schema |
| WealthOS 存储 | `fixed_data_access_references`，0133 migration | 仅存 item/version/label/owner/shared/登记时间；没有正文、Schema、技术目录索引或当前版本别名 |
| 唯一 Gateway | `catalog_data_versions`、`describe_data_version`、`query_data_version` | `fixed_data.py` 是同一 adapter 内的读取投影；`fixed_data_fixture.py` 是独立验收样本入口，均无第二个 Gateway |
| 平台 Worker | 继续执行既有风险运行回归；S03 复用同一运行设施接数据准备 | 本轮短时受管读取在 API 内完成，不增加队列或 Worker 框架 |
| 页面 | 沿用数据资产页的固定版本/查询弹窗；字段与单位、修订视图、证券、可知时点、分页、错误及恢复 | 不提供路径、Python 代码、来源调用或技术发布按钮 |

只读角色沿用来源控制面的 `viewer/researcher/operator/trader/admin`。共享引用对这些角色可见，私有引用仅对 owner 可见，admin 也不能读取其他人的私有引用。每次预览和翻页重新校验授权。列表用授权表的 keyset 分页，不扫描技术正文。

HTTP 为 `GET /api/v1/data/versions?item_code=...`、`GET /api/v1/data/versions/{reference_id}`、`POST /api/v1/data/versions/{reference_id}/preview`。本轮无公开登记 writer；受信任宿主通过 `FixedDataBrowser.register` 校验精确标准版本及公共目录后登记，不能传入本地路径。S03 必须绑定准备结果的精确身份和共享意图，并记录相应宿主审计。

游标签名绑定账号、角色、操作、授权引用、精确版本、查询全部参数及 limit；跨用户、跨版本、换字段、换页大小、改签名或把列表游标用于预览均拒绝。前端缓存同样绑定账号及角色，错误后不展示旧结果；关闭后焦点返回原触发按钮。

## 读取预算与语义

| 项目 | 限制与行为 |
| --- | --- |
| 列表 / 数据页 | 列表及 API 数据页最多 50 项；页面版本组为 10 项、数据页为 20 行 |
| 查询范围 | 必须选择实际业务时间字段，日期区间左闭右开，跨度 1 至 366 天；timestamp 业务字段按版本声明的分区时区解释日期边界 |
| 证券与列 | 最多 20 个证券值；证券字段必须为版本中字符串主键；显式选取 1 至 16 个不同字段 |
| 轻量版本 | 编码正文最多 8 MiB、最多 64 个分区；公共 Query 的编码及解码累计扫描预算均为 8 MiB |
| 结果 | `maximum_rows=2000` 是超限失败门槛，不是截断；有界结果按公开主键/known_at 排序后由宿主分页，每页重新执行相同固定查询，不伪装库提供 offset |
| 序列化 | 有界结果行 JSON 预算 512 KiB；字符串单元格最多 4,096 字符；Decimal 和超出 JavaScript 安全整数范围的整数保留字符串，日期/时点保留 ISO 值；缺失为 null，不替换成零 |
| 修订 | 三种视图由公共 Query 执行；PIT 必须有带时区的 as_of，并向库明确要求 `complete` 历史保真度；`current_restated` 不满足时拒绝 |
| 单位 | 只展示 Arrow 字段 metadata 的 `unit`；未声明保持未知，不引用旧产品说明填充 |
| 生命周期 | 每次用公共 `open_workspace` 上下文，显式关闭单次 Query reader；成功、输入/序列化错误及损坏引用均关闭资源；只读前后文件字节不变 |
| 错误 | 不可见/不存在的平台引用 404；无权角色 403；输入、超范围或游标错误 422；失效/损坏技术引用 409；源码/受管环境不可用 503；响应不泄露存储路径 |

8 MiB 是公共扫描约束，**不是进程内存硬限制**：当前库单个分区解码、合并与修订排序仍可能分配额外内存。详情的 64 个谱系节点门槛也在公共 describe 完成遍历后检查，不是库读取前的深度限制。本轮只准入受控小版本，不把该接口推广为任意上传、大表或全市场查询。预览只返回一页给浏览器，行数、扫描和返回字节统计不冒充 readiness 或质量结论。

## 黄金样本与验证

公共 writer 入口为 `apps/api/app/infrastructure/wealth_quant/fixed_data_fixture.py:create_fixed_data_fixture`；冻结规格为 `apps/api/tests/fixtures/wealth_os/fixed_data_browser/expected.json`。样本从独立临时根创建，使用公共 `encode_partition`、`DataRepository.publish` 和 `publish_snapshot`；未复制 IPC/Parquet writer、索引、修订或量化算法。固定 `synthetic_local_fixture` 来源及实际 raw version/SourceSnapshot，不用任意 artifact hash 冒充来源记录。

- 完整历史版本：`sha256:241f856fc298d4c870f5a2a91ea85b573395a91307ac6b57b1a3e834102b7f75`。
- 当前重述版本：`sha256:450cc7761ab4fd2df516a0a92f9ffb91e66fa35cd44e3861fcdb9d9baa37bc33`。
- 两只证券 `000001.SZ/600000.SH`，业务时间 `[2026-10-01,2026-10-13)`；known_at 为 10 月 20/21 日 08:00 UTC，来源登记于 10 月 22 日。采集时间不作为历史可知时间。
- 25 条物理记录、24 条版本内最新记录；首条 close=null、volume=0；10 月 2 日最新 close=42.5，修订前 PIT close=11。全字段最新查询身份为 `sha256:a77588a3aa129ad1fab9fc0b277cf0771a81feadc2ec4703a0403b8d86ec21a3`。

自动测试覆盖直接公共调用与 Gateway 的身份/逐值一致、重复构建、全部物理修订/PIT/左闭右开/证券/空结果、授权撤回、各类游标、缺失 manifest/上游及损坏 blob、超扫描/行数/响应预算、工作区及 reader 关闭。SQLite 验证迁移与目标 ORM，隔离 PostgreSQL 验证 0133、真实 HTTP 授权与分页。既有平台 Worker 再次执行风险任务，保存并回读相同计算值。

Chrome 通过真实插件操作隔离账号，覆盖 1440×900、390×844，20+4 行分页、修订前 PIT、当前重述拒绝、未知单位、缺失与零、无效字段修正、损坏分区失败与原字节恢复、只读账号、空态、键盘及关闭焦点。长表格聚焦分页按钮时保持标题固定；移动端表格局部横向滚动，页面没有横向溢出。具体次数、日志、截图、清理与未验证项以机器证据为准。

CI 迁移包括 M6.12 固定版本消费断言，M6.15/M6.17 对同一 adapter 内三个明确文件的严格导入白名单，M6.24 仅在读取投影、fixture 及其对照测试允许 Arrow 传输类型。依赖仍由 WealthQuant 开发锁提供，没有把 pyarrow 等量化依赖重新声明到平台；唯一 Gateway/组合根、旧 writer 退役和 24 个旧端口失败关闭断言继续执行。M6.20 与迁移测试更新为 0133；平台模型和授权事实纳入能力/所有权台账。

## 原有实现处置与外部缺口

数据资产弹窗已替换旧 `listQuantDataSnapshots`、a6 Snapshot 与旧 Python 示例。旧 `list_data_snapshots/read_data_snapshot/read_canonical_data` 仍拒绝；不把旧 ID 重命名为 DataVersionId。市场、研究、风险、汇率等旧 canonical 消费者继续明确不可用，各自 owner 在消费清单中保留；启用时必须提供其用途的精确字段、版本、PIT 和单位输入，不因本轮浏览已通就自动恢复业务派生投影。

| 编号 / owner | 固定证据与处理 | 阻断点 |
| --- | --- | --- |
| FD-G01 / WealthQuant 公共目录契约 | `WorkspaceData.catalog_versions` 返回完整 tuple，无前置 limit/cursor，data_name 过滤不限制总扫描；fixture 根共有 3 个版本、目标名称 2 个，describe 解析 2 个版本及 1 个来源记录。宿主授权列表已有分页，受信任登记只用于受管小目录且最多返回 256 个目标版本；describe 也仅在遍历后检查最多 64 个节点。这些门槛不限制库返回前的枚举/谱系遍历成本 | S03 接入自动全目录发现或共享大命名空间前，需要库提供真正有界发现/谱系描述，或由宿主限定小命名空间及可信、受限谱系的准备返回引用；不阻断现有小版本浏览 |
| FD-G02 / WealthQuant Query 与宿主资源控制 | 公共 Query 扫描预算在解码后累计检查，不能承诺硬 RAM 上限。fixture 仅 2,272 编码字节、25 行，超预算直接失败 | 首次接任意外来正文、超过轻量预算或大规模查询前，需明确公共有界解码契约及复用既有 Worker/隔离预算；不扩大 API 预算来绕过 |
| 延续 S01 单位/schema 缺口 / WealthQuant | 实际 TuShare daily_prices 部分单位未声明、AK 原始 schema 不完整；本轮只保留未知，fixture 的 CNY/share 是合成声明 | 阻断 S03 对应来源/字段的自动标准化、S04 用途要求明确单位的冻结，以及 S06 对应真实样本验收；不得用旧页面说明补库缺口 |
| G01 与 npm 风险 / 发布所有者 | editable 源码开发不依赖发布包，保留 wheel/hash 不变；npm 门禁单独记录当前结果，不修改风险政策 | 首次非开发发布，最迟 P08-S07；本轮没有部署或放宽门禁 |

没有在线探测、真实来源授权/采集、准备任务、全市场性能、导出、分布式存储或非开发发布验证。现有产品说明、Schema 预览和合成版本不证明相应真实数据已经就绪。

## 下一可开始轮次

复验入口（在仓库根目录执行）：

```sh
cd apps/api
../../infra/quant-development/.venv/bin/python -m pytest tests/test_fixed_data_browser.py
```

**OS-P02-S03 数据准备任务**。精确输入为本轮源码/机器证据、0133 的授权引用、固定 fixture、已有来源配置/凭证解析、唯一 Gateway 与 ProgramRun/Worker 目录。先限定一个公共支持的来源、标准规格、证券及时间范围，冻结版本及历史保真度要求；通过现有 Worker 调用公共准备/构建接口，成功后登记精确引用并在本轮浏览器回读。新增数据 operation 时，必须将实际执行的 adapter helper 纳入该 operation 的代码指纹；本轮风险 operation 仍只固定其实际风险调用代码。不得恢复旧 build_data_snapshot 请求、在 API 采集、复制标准化算法或为了目录列表建设第二份技术索引。FD-G01/FD-G02 按上述触发点解决，真实凭证与小范围真实样本由相应轮次单独核验。
