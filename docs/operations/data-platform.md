# 数据平台运行手册

类型：运行手册
状态：维护中
最后核验：2026-08-14
适用范围：四层 DataAsset、Source、CoverageEvidence、AutomationPolicy、DataRun、质量、Snapshot/Release、查询与排障

本手册描述当前数据平台操作。27 项持久化标准数据已经统一接入正式的 L1/L2 按需物化链路；旧
DataHub、数据项、数据产品、JSON 行缓存和旧任务入口已从运行时删除，不得按历史路径恢复。
新的 production 发布必须遵守[发布验收](release-validation.md)并取得独立授权。

## 正式运行模型

L1 与 L2 已投入正式运行；L3、L4 接入时复用同一模式。读取首先检查 L2 固定自然分区；缺失或
过期时检查精确绑定请求参数的 L1 分区；只有 L1 不可复用时才调用 TuShare/AKShare。解析后的
完成协议解析的 L1 来源副本行和类型化 L2 标准行分别写入内容寻址、不可覆盖的 Parquet 对象，PostgreSQL 只保存分区
身份、主键定义、对象 hash、来源输入、新鲜度和 Snapshot manifest 等控制面事实。

```text
L2 逻辑请求
  -> 固定自然分区规划
  -> L2 分区查缺
  -> L1 请求身份查缺（只有这里可访问 Source）
  -> L1 Canonical Parquet
  -> 固定转换器
  -> L2 Canonical Parquet
  -> 不可变 StandardDataSnapshot
  -> API / 前端 / 后续消费者
```

稳定用户语义是 `DataAsset`。四层含义以[数据模块架构](../overview/data-module-architecture.md#四层数据体系)
为准。`source_replica_partitions`、`standard_data_partitions` 和 `standard_data_snapshots` 都是追加式
控制面记录；业务行不写入 JSON/JSONB。合法空结果也登记为完整分区，但采用更短 `fresh_until`。
消费者读取一次请求所固定的 `StandardDataSnapshot`；正式研究、训练、回测和生产消费读取经过质量治理的 `DatasetSnapshot`/`Release`。两者都不直接访问 provider 或可变的“最新行集合”。

## 前置条件

- 数据库已升级到 Alembic head `20260814_0124`。
- 对象存储、签名密钥、Redis、Data Worker 与 Scheduler 健康。
- 使用本地对象存储时，API 容器根文件系统保持只读，但
  `/var/lib/wealthquant/artifacts` 命名卷必须以可写方式挂载。标准数据 `/read` 会在请求内同步生成
  L1/L2 不可变对象；把该卷挂载为只读会导致 `.staging` 初始化失败。纯目录查询和实时直取使用
  独立依赖，不会初始化物化对象存储。
- production 使用 S3 兼容对象存储；Source 凭证由服务端加密保存或使用受控 Vault
  引用，API 与日志不得回显 secret，production 不得回退明文配置。
- production 发布前已生成适用的数据库备份和对象存储恢复点。
- WealthOS 永久不提供券商写接口或自动下单；production 数据只服务人工投资决策、
  组合与风险的确定性计算，以及已发生外部事实的核验和对账。

优先使用项目统一脚本：

```bash
./scripts/wealth-os <environment> migrate
./scripts/wealth-os <environment> up
./scripts/wealth-os <environment> ps
```

## 前端入口

浏览器端统一通过 Web 同源路径 `/api-proxy` 访问 API，避免把浏览器所在主机的
`localhost:8000` 错当成 API 容器。Next.js 服务端再使用 `API_INTERNAL_BASE_URL` 转发请求；
Compose 环境固定为 `http://api:8000`。浏览器出现 `network_unavailable` 时应先检查
`/api-proxy/health`，再检查 Web 容器中的内部目标，不能重新改回浏览器跨域直连。

- `/data`：数据平台总览。
- `/data/assets`：标准数据目录、数据详情、只读分区存储与本次读取快照（`StandardDataSnapshot`）接入。
- `/data/sources`：外部来源包、连接配置、凭证、健康与包原生 API 目录。
- `/data/automations`：AutomationPolicy。
- `/data/runs`：DataRun、Task、Partition、Attempt 与恢复动作。
- `/data/quality`：检查结果与 QualityIssue 处置。
- `/data/snapshots`：Snapshot、FitnessEvaluation 与 Release。
- `/data/access`：有界查询、QueryReceipt、导出与 lineage。

旧 `/data/items`、`/data/products`、`/data/legacy/*` 和 `/market-data` 不再存在。

## 日常操作

### 配置来源

1. 打开“数据 → 外部数据源”，在左侧选择平台内置 Connector；这里没有添加或删除数据源的入口。
2. 在右侧保存该连接器的固定配置；每类连接器只有一份配置，用户不再填写或依赖内部 `source_key`。
3. 提交连接超时等非敏感配置；TuShare Token 等凭证由服务端加密保存。首次配置保持禁用。
4. 显式启用配置后执行一次连接检测。启用期间，系统按配置间隔继续检测。禁用后固定来源绑定保持不变，
   不会回退到其他来源；已有 L2 标准数据仍可读取，已有 L1 副本仍可转换，只有需要外部拉取新数据时
   返回 `source_disabled`。手动与定期连接探测同时停止。
5. 在资产详情核对固定来源定义。标准数据优先固定使用 TuShare；TuShare 无法满足契约时才固定使用 AKShare；只有字段确实分别来自两者时才配置必需组合输入。不得配置备用来源、交叉校验或故障时自动切源。

“每类连接器一份固定配置”同时由应用命令和数据库约束保证。管理员始终获得 `configure` 动作；
已配置 Source 根据状态获得 `enable` 或 `disable`，只有启用时才获得 `health_check`。数据库迁移
`20260814_0124` 将原先仅约束活动行的部分唯一索引替换为 `connector_code` 无条件唯一约束。
升级前若存在任何重复历史配置，迁移会中止并要求人工合并，不会猜测哪份 Token 或配置才权威。
历史 L1/L2 不可变分区与 Source 配置生命周期解耦，禁用不会删除已有数据。

连接测试和定期健康检查的每个失败项都返回通用 `error` 详情，包括准确原因、排查建议、
可重试性、技术代码和经过脱敏的原始异常上下文。外部数据源页面与标准数据页面复用同一
错误详情组件；值班人员展开“技术详情”后，应优先记录请求 ID、连接器、来源 API、异常
类型和上游请求标识。Token、密码和 Authorization 等敏感信息会在进入响应前统一隐藏，
不得通过临时改动把这些值加入诊断字段或日志。

### 原生来源包与标准数据转换器的边界

外部数据源只负责四件事：装配来源包、保存连接配置与凭证、执行健康检查、展示包原生
API 能力目录。`SourcePackageRegistry.open_client` 直接返回第三方包提供的对象：AKShare
返回 `akshare` 模块，TuShare 返回官方 `pro_api(token)` 创建的 Pro 客户端。这里不提供
平台自定义的通用 `execute`、`fetch` 或响应转换代理。

标准数据转换器属于具体 `DataAsset` 的生成实现。首批中低频量化目录在
`standard_data_catalog.py` 固定来源 API、字段归属、融合方式、更新频率和最长可接受
数据年龄；`standard_data_converters.py` 直接解释 AKShare DataFrame 或 TuShare Pro
DataFrame，并统一证券标识、日期、金额、成交量和公告时点。外部数据源模块不得预先
猜测这些转换规则，也不得把“已配置数据源”与某个标准数据建立全局绑定。

### 标准数据目录与更新边界

`GET /api/v1/data/standard-items` 返回首批 30 项标准数据，覆盖 A 股基础资料、交易日历、
股票/指数/基金日行情、每日估值、复权、财务、公司行动、指数成分、申万行业、宏观、
利率和三类实时行情。每项定义至少包含：

目录的 `category_path` 固定采用“数据对象 → 市场或范围 → 数据主题”三级结构。一级为
股票、指数、基金、宏观经济和利率；二级为 A 股、中国指数、公募基金或中国等适用范围；
三级使用基础数据、行情数据、估值数据、复权数据、财务数据、公司行为、行业分类、
成分与权重等用途名称。实时与历史数据归入同一数据对象和主题，外部来源包及来源 API
名称不得成为标准数据分类，避免升级 AKShare、TuShare 或新增连接器时改变平台菜单。

- 统一字段、类型、格式、可选值、示例、允许的筛选操作、单位、唯一键和一行数据的业务粒度；
- 固定的来源包、来源 API、字段归属，以及单一固定来源或必需组合输入角色；
- `persisted` 或 `live` 保存方式、存储 scope、有效期和物化触发方式；
- FastAPI 路径、Python SDK 资源和转换器引用。

`persisted` 数据由调用触发。请求先按证券、指数、基金、交易所、市场或指标拆分 scope，再按
数据项声明的业务时区对齐为完整月、年或整项 Snapshot 分区。中国市场自然日/月/年使用
`Asia/Shanghai`，不能先转成 UTC 再确定分区键。服务以等值复合索引检查 L2 `partition_key`、转换器和
`fresh_until`；只对缺失或过期的 L2 分区检查精确 L1 请求身份。L1 不命中时才调用外部 API，随后
按 L1 行主键校验、写入 L1 Parquet，再转换并写入 L2 Parquet。首尾允许有界过取，响应按原始范围
裁剪并形成一个 `StandardDataSnapshot`。对象级数据不得通过后台计划默认拉取全市场。
每行包含 `known_at` 和 `ingested_at`，回测必须按决策时点读取。`live` 数据只允许通过
`/api/v1/data/standard-items/{item_code}/live` 调用目录固定的包 API，每次重新获取且不落库。

`/read` 的 `filters` 只作用于已经完成转换的标准数据：枚举值按目录提供的范围校验，日期
固定为 `YYYY-MM-DD`，日期时间使用包含时区的 RFC 3339，数值和布尔值保持 JSON 原生类型。
字段契约同时声明 `filter_operators`；`in` 用于多选，`gte`/`lte` 用于日期、日期时间和数值
范围，文本可使用 `contains`。前端依据同一契约生成多选、日期选择、数值范围等输入控件。

标准数据对外使用主流来源字段，不生成哈希形式的对象 ID：股票、ETF 和公募基金使用
`ts_code`（例如 `000001.SZ`、`600000.SH`、`510300.SH`、`000001.OF`），指数使用
`index_code`（例如 `000300.SH`），交易所使用 `SSE`、`SZSE`、`BSE`。读取接口允许接收
常见裸代码或市场前缀，并会先规范为上述格式再生成 scope 身份和调用外部 API。交易、持仓等
业务域如需跨代码变更保持长期关联，可以在域内继续使用永久身份，但该内部身份不进入标准
数据契约或返回结果。

标准数据读取采用调用时固定分区查缺。系统按业务对象生成所需的完整自然分区键，精确查询新鲜的
L2 覆盖，只整块物化缺失或 stale 分区；不能仅因为某个业务主键没有对应行就判定需要拉取，因为
该日可能合法无数据。成功空结果以短 TTL 覆盖证据保存。正式 L2 缺失分区只能从已提交的 L1
来源副本分区转换，
不得在 L2 转换器中直接调用 TuShare/AKShare。L1、L2 都以分区为完整性单位，以各自业务主键
校验和去重；PostgreSQL 不保存业务行载荷。

值班判断存储是否完整时必须查看 `partition_key`、`fresh_until` 和输入 hash，不能把
`range_start/range_end` 的重叠视为命中。月分区示例为 `month=2026-07`，年分区为
`year=2026`，整项快照为 `snapshot=all`。

在 `/data/assets` 打开标准数据详情时，必须同时核对三组规则：数据库唯一主键用于行级判重；
逻辑请求分区用于缺口检查，最多 3 维；物理存储分区用于 Parquet 目录裁剪，也最多 3 维。当前
27 个 persisted 项中，普通对象时序统一为“对象字段 + 月/年”的 2 维逻辑分区；宏观 API 和
证券名称历史返回完整历史，按 `snapshot=all` 检查，其中名称历史的 `scope_identity` 仍是证券；
银行间利率支持日期范围，按 `year` 检查。物理存储只按一个
月/年桶，Snapshot 不切目录。若页面出现超过 3 维或按单证券切物理文件，应视为契约错误而不是
继续运行。

目录中的 27 项 `persisted` 数据都必须存在活动 DataContract、
MaterializationDefinition、三类基础质量检查和 QualityPolicy。服务启动后的目录访问会幂等
部署这组定义；已有 AKShare 或 TuShare Source 时，编排侧会把目录固定来源投影为单项活动
SourceSelectionPolicy，该投影不提供备用、交叉核验或运行时选择。若没有配置所需来源，定义仍可查看，但创建更新运行会明确失败并要求
先配置对应外部数据源，不会改用其他连接器。传输响应正文是否保存由来源许可和审计策略决定，
但解析后的 L1 来源副本必须按四层契约落盘。

证券行情、估值、复权、财务、公司行动、指数成分和行业归属直接保留来源的带市场后缀代码，
不依赖预先生成或维护平台内证券 ID 映射。

`stock_zh_a_hist` 和 `daily` Stream 的窄连接器只负责连接健康检测。标准数据运行直接使用
原生来源包客户端和各数据项自己的转换器，不通过 Stream 连接器代理包 API。

AKShare 与 TuShare 都通过 `NativeSourceConnectorSpec` 声明，并由同一个规范注册表生成
包客户端注册、连接器目录展示以及连接器与 Stream 领域定义。两者只有来源包自身要求不同：AKShare
返回公开模块且无需凭证，TuShare 使用 Token 创建官方 Pro 客户端；平台的装配模式、
API 目录格式和标准数据调用边界完全一致。

新增来源包连接器时按以下顺序接入：

1. 提供一个 `NativeSourceConnectorSpec`，声明稳定的 `connector_code`、Python
   distribution、包名称、官方文档和原生客户端工厂。
2. 使用统一 JSON 格式生成官方 API 能力目录，并通过 `load_source_api_groups` 加载；
   页面会自动获得多级分类、搜索、简介、参数和文档跳转，无需新增专属页面组件。
3. 仅在确有现存运行或健康检测需求时提供窄 Stream 定义；不得用 Stream 复制整个包的
   API，也不得增加通用 `execute`/`fetch` 代理。
4. 在内置规范组合根注册一项声明，并增加原生客户端、目录完整性和凭证脱敏测试。未来
   改为外部插件发现时，也必须向同一个规范注册表注册，不得另建第二套连接模式。

### 维护包原生 API 目录

“外部数据源 → 右侧详情 → 查看引用 API”展示所有被标准数据项引用的来源 API，并在每个接口
下列出引用它的标准数据项；实时直取项与持久化项采用同一显示规则。显示集合由
`STANDARD_DATA_SOURCE_REFERENCES_BY_API` 从标准数据目录自动派生，新增标准数据项及其来源
绑定后会自动进入目录。连接器列表中的 `api_count` 采用同一口径。页面保留“查看全部 API
官方文档”入口，供开发者查阅来源包的完整能力。

API 是否显示与是否落库是两个独立事实。只有来源绑定声明了 `source_replica_asset_key`，并已
建立对应 L1 来源副本契约时，目录才显示“已建立 L1 来源副本”和资产 key。当前 27 项持久化标准
数据引用的每个来源 API 都在 `source_replica_catalog.py` 显式登记 L1 资产 key 和行主键；三项
实时 API 只显示引用关系，不标记 L1 存储。页面仍保留官方完整 API 文档入口。

仓库内部仍保留完整官方能力目录，用于校验来源绑定、提供接口说明和文档链接。AKShare
目录当前以官方数据字典和 `akshare==1.18.81` 为基线，共收录 1094 个接口；TuShare 目录
以官方 Pro 文档和本机安装的 `tushare==1.4.29` 为基线，共收录 355 个接口。运行时读取
仓库内生成的 JSON，不依赖文档站点是否在线，但 API 响应会按上述存储引用关系过滤。

官方数据字典更新或升级 AKShare 后，执行：

```bash
cd apps/api
uv run python ../../scripts/generate_akshare_api_catalog.py
uv run python ../../scripts/generate_tushare_api_catalog.py
# TuShare 文档站临时不可用时，仅按当前包补齐并保留已有 Pro 文档目录：
uv run python ../../scripts/generate_tushare_api_catalog.py --package-only
uv lock --upgrade-package akshare --upgrade-package tushare
```

生成后必须核对分组与接口总数、AKShare 接口是否可解析为本地函数，并运行
`test_data_platform_catalog_api.py`、`test_data_platform_akshare_connector.py` 和
`test_data_platform_native_source_packages.py`。接口进入能力目录表示当前来源包能够提供
该调用入口，不表示每个上游站点在任何时刻都可用；实际标准数据仍需由专属转换器、质量
检查和 SourceSelectionPolicy 使用。官方接口名 `stock_zh_a_tick_tx` 在当前 AKShare SDK
顶层未导出，目录校验通过明确兼容映射找到 SDK 内部同源函数；平台不会为此建立运行时
通用调用代理。

### 物理存储与容量管理

四层结构化数据的 production 权威载荷位于 S3 兼容对象存储，使用 Parquet + manifest；本地
开发和测试使用本地 immutable backend。当前 canonical writer 已采用 Zstd、Parquet 2.6、统计
信息、SHA-256 内容寻址和不可覆盖提交，DuckDB 从固定 Snapshot 做列裁剪和分区裁剪。具体数据族
的布局以[R01 物理存储决策矩阵](../development/r01-data-foundation.md#r01-物理存储决策矩阵)为准。
新写入文件还必须包含 `data_layer` 与 `storage_policy_hash` metadata。L1 回放若发现层级、profile
或 Snapshot 对象清单不一致，必须停止转换，不能自动套用最新存储策略。

值班和容量规划必须区分四类用量：

- PostgreSQL：控制面、运行、质量、覆盖、血缘、发布、审计和可重建 typed projection。
- 对象存储 canonical：L1/L2/L3/L4 Parquet、manifest 和仍被 Snapshot/Release 引用的旧版本。
- 对象存储 evidence：许可允许保留的 RawObject、公告正文、来源文件、导出和归档。
- Redis：可丢弃的队列协调和短 TTL 缓存；Redis 容量不能计入数据已持久化证明。

日频事实按市场和交易年月组织，财务事实按报告年或公告年月组织，事件按事件/生效年月组织；
主数据和宏观小序列不为了目录整齐切成大量小文件。production 压缩文件以 64–256 MiB 为调优
目标，但这不是提交门槛。小文件数量持续增长时，只能对同一资产、契约版本和相同分区规则执行
compaction；compaction 必须产生新 Snapshot，不能覆盖已发布文件。

PostgreSQL projection 只能由通过质量门的 Snapshot 构建，并在事务中切换 generation。当前正式
标准数据读取不建立行级 projection；`standard_data_cache_entries` 表和缓存管理 API 已由迁移
`20260814_0122` 删除。核对分区时同时检查对象 hash、行数、主键、L1 输入和生成时间；发现不一致
时从固定 L1 输入重物化，不能从 Connector 直接补写 L2 行。

容量告警至少覆盖 PostgreSQL 数据库与 WAL 增长、对象存储 canonical/evidence/quarantine 分项
字节数、分区文件数量和小文件比例、未引用对象候选量、DuckDB 查询扫描字节数以及分区复用率。
成本异常时先定位资产、Snapshot 和保留引用，不能直接按前缀删除对象或缩短仍在使用的历史版本。

### 运行与恢复

标准数据 `/read` 当前同步完成有界的 L1/L2 按需物化并返回请求级 `StandardDataSnapshot`；该
Snapshot 固定本次读取的分区集合，但不参与分区查缺。较大批次仍通过
`DataRun`/Worker 执行。Data Worker 按 DAG 分别提交各层分区，层间只通过已提交的对象身份和
Snapshot 交接，不能依赖跨任务内存 payload。运行详情必须能看到：

- 冻结的资产、契约、物化、来源和质量政策 revision；
- Task、Partition、Attempt、lease、重试和 checkpoint；
- 外部来源、请求时间、响应哈希、L1 覆盖与行数等审计摘要，以及各层分区和物化结果；
- 检查结果、QualityIssue、Snapshot、Release 与 lineage。

失败时仅使用服务端返回的 `allowed_actions` 执行取消、重跑或恢复。不得手工修改
Run 状态、推进 CoverageEvidence/watermark、覆盖层级对象或复活过期 lease。合法空结果必须显示
`complete_empty` 证据；鉴权失败、限流、schema 漂移和部分分页不得伪装为空结果。

Data Worker 通过 outbox 和 dispatcher 领取 ready TaskRun。五种 `RunTarget` 使用同一
持久化 DAG 编译器；故障恢复必须复用原 Run/TaskRun，由 lease 与 retry policy 决定
后续动作。若 Run 长时间停留在非终态，依次检查 pending outbox、依赖状态、ready
任务、Attempt lease 和 Worker metrics，不能另建 Run 掩盖原故障。

### 质量与发布

1. 先检查追加式 AssetCheckResult。
2. QualityIssue 的 acknowledge、resolve 或 waive 不能改写原始检查证据。
3. waive 必须受用途、批准人、期限和职责分离约束。
4. 候选 Snapshot 先按目标用途生成 FitnessEvaluation。
5. production 发布只允许 admin，要求实时 `allowed` 评估、原因和独立危险确认。
6. Release head 通过 generation 与 lock version 原子推进；冲突必须重新读取。

### 查询与消费

- API 使用 `/api/v1/data/query`、`/api/v1/data/exports` 和
  `/api/v1/data/lineage`。
- 标准数据目录使用 `/api/v1/data/standard-items`；日常按需读取使用
  `/api/v1/data/standard-items/{item_code}/read`，显式提供 `object_ids`、带时区的时间范围、
  物化方式及可选的 typed `filters`；
  实时不落库数据使用 `/live`。
- Python 使用独立 `wealth_quant_data` SDK，通过 `client.standard_data.list/get/read/live`
  浏览目录、按需物化并以 `StandardDataSnapshot` 固定本次读取，或对 live 项实时直取；`StandardDataFilter` 与 FastAPI 使用同一筛选结构。
- 查询必须提供 typed selector、scope、decision time、semantics、fields 和有界预算。
- 导出由服务端重新执行正式查询，只返回 opaque artifact ref 与 hash。
- 前端、Agent 和策略不能提交任意 SQL、对象路径或凭证。
- 探索性研究使用 research Release；进入人工投资决策、组合估值、风险计算或外部事实
  核验的生产级消费者使用 production Release，并逐输入重算 Fitness。production Release
  只表示数据质量准入，不授予任何券商连接、订单提交或自动执行能力。

## 监控与告警

- API 暴露 `/metrics`；Data Worker 在配置的独立端口暴露 metrics，不使用 `/health`
  代替 Prometheus endpoint。
- Grafana 的 Data Platform Dashboard 展示自动化延迟、Run 时长、分区、来源请求与
  额度、临时响应字节、transform rows、质量检查、发布延迟、资产新鲜度、Snapshot 查询
  和 projection drift。
- 告警覆盖 freshness、automation、source auth/schema、quality、outbox、lease、
  hash、watermark 和 release conflict。发布前运行：

```bash
promtool check config infra/prometheus/prometheus.yml
promtool test rules infra/prometheus/tests/data-platform-alerts.test.yml
```

- 指标标签禁止使用 symbol、user ID、run ID、对象 key 或 secret。结构化日志可携带
  受控执行关联字段，但必须经过集中脱敏，禁止记录上游凭证和原始错误正文。

## 排障顺序

1. **目录不可用**：检查 active Contract、MaterializationDefinition、
   SourceSelectionPolicy、QualityPolicyVersion 与 CatalogRevision。
2. **来源失败**：检查 Source/Stream 健康、凭证配置状态、schema hash、额度与重试分类。
3. **Run 排队**：检查 Redis、Scheduler、Data Worker、outbox 与队列。
4. **Attempt 失败**：检查冻结 revision、lease、checkpoint、响应 hash 摘要和错误分类。
5. **物化失败**：检查 schema preflight、三时态、分区范围、输入 manifest 和资源上限。
6. **质量阻断**：处理具体 QualityIssue；不得跳过检查或修改结果。
7. **查询失败**：检查 Snapshot/Release 覆盖、manifest、对象 hash、用途和预算。
8. **生产级数据准入阻断**：逐个 production 输入重算 Fitness，不得回退 research 或旧表；
   该检查只保护人工决策和确定性计算使用的数据，不触发外部交易。

`/read` 返回 0 行但请求成功时，按响应中的三段计数和 `empty_reason` 判断，不要把所有情况都视为
来源没有数据：

- `partition_row_count = 0` / `materialized_partitions_empty`：本次引用的 L2 分区确实为空，核对
  对象、日期、来源接口覆盖和短 TTL 空分区证据。
- `partition_row_count > 0`、`range_row_count = 0` / `no_rows_in_range`：分区内有数据，但请求时间
  不匹配；有效区间数据按 `[valid_from, valid_to]` 与查询区间重叠判断，开放区间的 `valid_to` 为空。
- `range_row_count > 0`、`matched_row_count = 0` / `filters_excluded_all`：时间范围内有数据，但字段
  筛选排除了全部记录，应修改或清除筛选条件。

## 备份、恢复与对象清理

- 数据库恢复按[备份与恢复](backup-recovery.md)执行，默认先恢复到隔离实例验证。
- 最终数据库切换迁移不可 downgrade；回滚只能恢复完整数据库备份与旧应用制品。
- 对象清理只接受带 SHA-256、byte size、`reference_count=0` 和核验证据的精确 key。
- 禁止 glob、前缀扫描、宽目录递归删除或边检查边删除。
- 所有候选对象必须先完整预检；任一对象变化时本批次零删除。

发布准入见[发布验收](release-validation.md)，当前成熟度与外部环境缺口见
[当前状态](../project/status.md)。
