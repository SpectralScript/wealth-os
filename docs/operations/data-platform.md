# 数据平台运行手册

类型：运行手册
状态：维护中
最后核验：2026-08-11
适用范围：DataAsset、Source、AutomationPolicy、DataRun、质量、Snapshot/Release、查询与排障

本手册只描述当前数据平台。旧 DataHub、数据项、数据产品、兼容热投影和旧任务
入口已从运行时删除，不得按历史路径恢复。已完成的 G8/G9 切换与验收证据位于
[数据平台迁移档案](../archive/wealthquant/data-platform-transition/)，不再作为当前操作手册。
新的 production 发布必须遵守[发布验收](release-validation.md)并取得独立授权。

## 运行模型

```text
DataAsset + MaterializationDefinition
  -> AutomationPolicy / 手工 Run
  -> Source + SourceStream（按生成规则临时读取）
  -> DataRun / TaskRun / ExecutionAttempt
  -> CanonicalPartition / AssetMaterialization
  -> AssetCheckResult / QualityIssue
  -> DatasetSnapshot
  -> AssetRelease
  -> API / Python SDK / Agent / 业务消费者
```

稳定用户语义是 `DataAsset`。拉取必须从目标标准数据及其 `MaterializationDefinition`
发起，来源差异由 `SourceSelectionPolicy` 承接。外部响应只在单个标准数据生成任务的
内存中短暂存在，不写入数据库或对象存储；平台只持久化转换、契约预检和质量检查后的
`CanonicalPartition`。消费者必须固定具体 Snapshot/Release，并保存 QueryReceipt；不得
直接访问 provider、外部响应、热表或当前 Release head。

## 前置条件

- 数据库已升级到 Alembic head `20260801_0115`。
- 对象存储、签名密钥、Redis、Data Worker 与 Scheduler 健康。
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

- `/data`：数据平台总览。
- `/data/assets`：标准数据目录、数据详情、缓存管理与查询接入。
- `/data/sources`：外部来源包、连接配置、凭证、健康与包原生 API 目录。
- `/data/automations`：AutomationPolicy。
- `/data/runs`：DataRun、Task、Partition、Attempt 与恢复动作。
- `/data/quality`：检查结果与 QualityIssue 处置。
- `/data/snapshots`：Snapshot、FitnessEvaluation 与 Release。
- `/data/access`：有界查询、QueryReceipt、导出与 lineage。

旧 `/data/items`、`/data/products`、`/data/legacy/*` 和 `/market-data` 不再存在。

## 日常操作

### 配置来源

1. 在“数据 → 外部数据源”创建 Source，并选择受控 Connector。
2. 提交连接超时等非敏感配置；TuShare Token 等凭证由服务端加密保存。
3. 设置定期健康检查间隔并执行一次正式连接检测；数据源健康取自最近一次正式检测结果。
4. 在资产详情核对 SourceSelectionPolicy。外部数据源没有全局启停或主来源；来源角色只属于具体标准数据，可以按需要配置主来源、备用来源、交叉校验，或由 AKShare、TuShare 等多个来源共同构建。

连接测试和定期健康检查的每个失败项都返回通用 `error` 详情，包括准确原因、排查建议、
可重试性、技术代码和经过脱敏的原始异常上下文。外部数据源页面与标准数据页面复用同一
错误详情组件；值班人员展开“技术详情”后，应优先记录请求 ID、连接器、原始 API、异常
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

`GET /api/v1/data/standard-items` 返回首批 18 项标准数据，覆盖 A 股基础资料、交易日历、
股票/指数/基金日行情、每日估值、复权、财务、公司行动、指数成分、申万行业、宏观、
利率和三类实时行情。每项定义至少包含：

目录的 `category_path` 固定采用“数据对象 → 市场或范围 → 数据主题”三级结构。一级为
股票、指数、基金、宏观经济和利率；二级为 A 股、中国指数、公募基金或中国等适用范围；
三级使用基础数据、行情数据、估值数据、复权数据、财务数据、公司行为、行业分类、
成分与权重等用途名称。实时与历史数据归入同一数据对象和主题，外部来源包及原始 API
名称不得成为标准数据分类，避免升级 AKShare、TuShare 或新增连接器时改变平台菜单。

- 统一字段、类型、格式、可选值、示例、允许的筛选操作、单位、唯一键和一行数据的业务粒度；
- 固定的来源包、原始 API、字段归属、主来源/补充/交叉核对角色；
- `persisted` 或 `live` 保存方式、缓存范围、缓存有效期和更新触发方式；
- FastAPI 路径、Python SDK 资源和转换器引用。

`persisted` 数据默认由调用触发。服务先按证券、指数、基金、交易所、市场或指标检查
PostgreSQL 缓存，`fresh_until` 尚未到期时直接返回；仅对缓存缺失或过期的请求对象调用
外部 API，并把转换后的标准数据写回缓存。对象级数据不得通过后台计划默认拉取全市场。
每行包含 `known_at` 和 `ingested_at`，回测必须按决策时点读取。`live` 数据只允许通过
`/api/v1/data/standard-items/{item_code}/live` 调用目录固定的包 API，每次重新获取且不落库。

`/read` 的 `filters` 只作用于已经完成转换的标准数据：枚举值按目录提供的范围校验，日期
固定为 `YYYY-MM-DD`，日期时间使用包含时区的 RFC 3339，数值和布尔值保持 JSON 原生类型。
字段契约同时声明 `filter_operators`；`in` 用于多选，`gte`/`lte` 用于日期、日期时间和数值
范围，文本可使用 `contains`。前端依据同一契约生成多选、日期选择、数值范围等输入控件。

标准数据对外使用主流来源字段，不生成哈希形式的对象 ID：股票、ETF 和公募基金使用
`ts_code`（例如 `000001.SZ`、`600000.SH`、`510300.SH`、`000001.OF`），指数使用
`index_code`（例如 `000300.SH`），交易所使用 `SSE`、`SZSE`、`BSE`。读取接口允许接收
常见裸代码或市场前缀，并会先规范为上述格式再生成缓存键和调用外部 API。交易、持仓等
业务域如需跨代码变更保持长期关联，可以在域内继续使用永久身份，但该内部身份不进入标准
数据契约或返回结果。

目录中的 15 项 `persisted` 数据都必须存在活动 DataContract、
MaterializationDefinition、三类基础质量检查和 QualityPolicy。服务启动后的目录访问会幂等
部署这组定义；已有 AKShare 或 TuShare Source 时，还会按每项数据固定的主来源建立活动
SourceSelectionPolicy。若没有配置所需来源，定义仍可查看，但创建更新运行会明确失败并要求
先配置对应外部数据源，不会改用其他连接器或保存来源原始响应。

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

“外部数据源 → 详情 → 查看原始 API 目录”按来源包展示本地能力。AKShare 目录
当前以官方数据字典和 `akshare==1.18.81` 为基线，共收录 1094 个接口，覆盖股票、期货、
债券、期权、外汇、基金、指数、宏观及包中其他公开函数。官方文档提供分类、用途、参数和
说明链接；包中已公开但文档目录尚未收录的函数由本地函数签名补齐。运行时只读取仓库内
生成的 JSON，不依赖文档站点是否在线。

TuShare 目录以官方 Pro 文档和本机安装的 `tushare==1.4.29` 为基线，共收录 355 个接口：
14 个 Pro 主题下的 238 个动态接口，以及 117 个不重复的包级函数。Pro 客户端的动态方法
以官方文档为能力依据，传统包级接口则以实际函数和签名为准。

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

### 运行与恢复

实时（立即）、定时、周期、交易日历和上游标准数据发布触发都生成同一 `DataRun`。
API 只创建任务，不在请求内抓取数据。Data Worker 在同一个标准数据任务中完成来源
读取、内存转换和标准分区提交，外部响应不会跨任务落盘。运行详情必须能看到：

- 冻结的资产、契约、物化、来源和质量政策 revision；
- Task、Partition、Attempt、lease、重试和 checkpoint；
- 外部来源、请求时间、响应哈希和行数等审计摘要，以及 CanonicalPartition 和物化结果；
- 检查结果、QualityIssue、Snapshot、Release 与 lineage。

失败时仅使用服务端返回的 `allowed_actions` 执行取消、重跑或恢复。不得手工修改
Run 状态、推进 watermark、覆盖 canonical 对象或复活过期 lease。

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
  缓存方式及可选的 typed `filters`；
  实时不落库数据使用 `/live`。
- Python 使用独立 `wealth_quant_data` SDK，通过 `client.standard_data.list/get/read/live`
  浏览目录、按需读取缓存或实时直取；`StandardDataFilter` 与 FastAPI 使用同一筛选结构。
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

## 备份、恢复与对象清理

- 数据库恢复按[备份与恢复](backup-recovery.md)执行，默认先恢复到隔离实例验证。
- G8 最终数据库迁移不可 downgrade；回滚只能恢复完整数据库备份与旧应用制品。
- 对象清理只接受带 SHA-256、byte size、`reference_count=0` 和核验证据的精确 key。
- 禁止 glob、前缀扫描、宽目录递归删除或边检查边删除。
- 所有候选对象必须先完整预检；任一对象变化时本批次零删除。

发布准入见[发布验收](release-validation.md)，当前成熟度与外部环境缺口见
[当前状态](../project/status.md)。
