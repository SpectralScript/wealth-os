# 数据模块彻底重构实施蓝图

类型：动态实施方案
状态：实施中
最后核验：2026-07-30
权威范围：数据模块重构顺序、目标代码与表模型、一次性切换、旧代码清除、测试和退出标准

> 长期稳定的数据架构原则仍以[数据模块架构与用例](../../../overview/data-module-architecture.md)为准。本文不重复维护数据正确性、存储边界和业务消费原则，而是回答：基于当前实现，如何建立一套以数据资产为中心、可物化、可自动化、可发布、可通过 API 与 Python 使用的数据平台。
>
> 具体实施按[数据模块分轮开发计划](data-module-development-plan.md)的 `DM-00A..DM-59` 顺序推进。每轮对话只完成一个小阶段，并更新当前检查点与验证日志。

## 一、结论先行

本次重构应作出六个明确决策：

1. **以 `DataAsset` 作为唯一用户和业务语义。** `cn_a_daily_bars`、`cn_a_adj_factors`、`cn_macro_indicators` 都是数据资产，不是“数据项”、API endpoint 或物理表。新模型直接使用 `DataAsset`、`DataContract` 和对应新表。
2. **使用 `Connector / Source / Stream` 描述采集边界。** TuShare 是 `SourceConnector`；生产环境配置的一组 TuShare 凭证是 `Source`；`daily`、`adj_factor`、`dividend` 是 `StreamDefinition`；某 Source 实际启用的记录流是 `SourceStream`。
3. **使用 `MaterializationDefinition` 描述资产如何生成。** 一个资产可以从一个或多个 SourceStream 采集，也可以依赖已发布的上游资产 Snapshot。不同来源有不同物化定义，但输出必须满足同一个 `DataContract`。
4. **使用 `AutomationPolicy` 描述触发，使用 `Run / TaskRun / ExecutionAttempt` 描述执行。** 手工、单次、cron、interval、交易日历和上游事件只改变触发原因，不改变执行链。API 永不在请求内调用 source。
5. **采集、转换、检查、提交、发布和消费彼此解耦。** RawObject 先持久化；转换只读取冻结输入；AssetCheck 只评估物化结果；DatasetSnapshot 不可变；AssetRelease 只向用途通道追加发布；所有消费者通过统一查询端口读取并获得 `QueryReceipt`。
6. **新系统隔离建设，生产一次切换。** 开发阶段可以按纵向切片完成新系统，但新代码不得调用旧 repository、旧表、旧 route、旧 DTO 或兼容 adapter。上线前使用冻结基线和离线副本验收；生产切换时同时停止旧系统、迁移必要数据、切换全部消费者并删除旧代码。回滚只能整体恢复旧版本和备份，不能由新系统运行时回退读取旧模型。

### 1.1 零旧代码兼容原则

本方案中的“迁移”只表示数据和消费者从旧系统搬到新系统，不表示保留旧代码兼容：

- 不建立旧表 fallback repository、旧 DTO adapter、旧路由重定向或旧状态投影。
- 不允许新旧执行链双写、业务请求双读、缺失时读取旧热表或 `legacy_*` 模式。
- 不保留旧 `execute_now`、`DataJob`、`DataRawSnapshot`、`DataSourceSelection` 或旧 catalog 的运行入口。
- 历史数据通过停机窗口内的离线 ETL 导入新表或对象存储；导入程序是一次性工具，不被应用导入，验收后删除。
- 正确性比较使用切换前冻结的 manifest、导出文件、查询样本和 golden hash，不在生产请求链路中同时调用两套实现。
- 新版本上线包中只包含新架构；旧版本如需应急恢复，只能作为完整部署制品配合数据库备份整体回滚。

目标完成后，系统中不再出现以下并行真相：

- `DataItemSpec`、`DATASET_CATALOG`、`DATA_DIMENSION_CATALOG`、`BUILTIN_PRODUCTS` 分别描述同一个资产；
- `DataJob` 与 `PipelineRun` 分别代表相同的同步运行；
- `DataRawSnapshot.payload` 与 `DataRawObject` 分别保存原始事实；
- `/data/items` 与 `/data/products` 展示不同的状态；
- `execute_now` 既可能请求内执行，也可能异步排队；
- Celery beat 硬编码计划与用户配置计划分别驱动数据同步。

## 二、当前实现诊断

### 2.1 可以迁入新系统的能力与证据

当前实现已经验证下列能力和数据契约。可以把经过测试的算法、fixture、历史证据和通用基础设施迁入新目录，但不能保留旧 API、领域对象、ORM、service 或兼容 import：

- `DataProductSpec`、`DataSourcePolicyVersion`、`DataPipelineRun`、`DataPipelineStepRun`；
- `DataRawObject`、`CanonicalPartition` 及 raw 到 canonical 的输入血缘；
- `DatasetSnapshot`、`DatasetRelease` 和 transactional outbox；
- Data Scheduler、Data Worker、`JobRun` 控制面和异步 `202 Accepted` 路径；
- 对象存储、Parquet、DuckDB / Arrow 查询；
- 日 K、交易日历、停复牌、复权因子、公司行动五个纵向切片；
- research/production Release、`ProductionDataGate` 和下游消费血缘；
- 数据源健康检查、质量问题、前端工作区和基础权限控制。

迁入表示在目标边界重新实现或搬移后删除旧定义；不是让新旧类型长期共存。即使底层算法相同，新系统也只能通过新端口调用。

### 2.2 当前双轨和耦合点

| 问题 | 当前证据 | 后果 | 目标处理 |
| --- | --- | --- | --- |
| 目录多源 | `catalog/control_plane.py`、`catalog/stock_research.py`、`adapters/registry.py`、`application/data_products.py::BUILTIN_PRODUCTS` | schema、来源、SLA、展示文案和执行能力可能漂移 | 单一 typed `AssetDefinition` 编译出资产目录投影 |
| 运行双轨 | `DataJob` 与 `DataPipelineRun` 通过可空 `pipeline_run_id` 兼容 | 状态、重试、取消、统计和 UI 语义重复 | 一个 `Run` 状态机；Worker 细节降为 `ExecutionAttempt` |
| raw 双轨 | `DataRawSnapshot` 在 PostgreSQL 保存 JSON payload；`DataRawObject` 保存对象引用 | 大 payload 进入数据库，重放和保留规则不一致 | 离线迁移必要 payload 后删除 `DataRawSnapshot` 表和全部调用 |
| 数据项记录双轨 | `DataItemRecord` 通用 JSON 与 Parquet/专用热表并存 | 查询、schema 和点时规则按数据集各自实现 | 权威事实统一走 Snapshot；完成离线转换后删除通用 JSON 读写路径 |
| 执行模式不一致 | 旧 API 有 `execute_now`，新产品 API 只有异步 Pipeline | 用户和代码无法准确理解“立即” | `trigger_origin + selection_mode + run_target`，执行路径唯一 |
| 调度硬编码 | `workers/data_celery_app.py` 直接定义多个 crontab | 不能按资产在 UI 管理自动化、暂停和审计 | beat 只运行“到期自动化扫描器”，政策保存在数据库 |
| 转换注册中心静态耦合 | `DataItemAdapterSpec` 同时持有 provider API、normalizer、目标表 | 多 stream 输入、上游资产依赖和版本冻结表达困难 | 版本化 `MaterializationDefinition + MaterializationInput + TransformRef` |
| 应用服务过大 | `application/data_products.py` 同时包含目录、命令、fetch、转换、质量、存储、查询和消费血缘 | 新增资产需要修改中央大文件，回归面过大 | 按 domain/application/infrastructure/worker 分层，并按资产插件化 |
| 前端双语义 | `/data/items` 走旧 DataCenter，`/data/products` 走新 DataProductCenter | 同一数据的状态和动作可能不同 | 只保留新 `/data/assets`；旧 items/products 路由和页面直接删除 |
| Python 无正式 SDK | 内部服务直接使用各自 query helper | 前端、Agent、策略和 notebook 口径易分叉 | 建立薄 SDK，复用同一 API/应用端口和结果引用 |

### 2.3 本次重构不解决的问题

- 不建设通用 tick 流、Kafka、Spark 或独立 lakehouse 集群。
- 不允许用户在 UI 中上传和执行任意 Python 转换代码。
- 不把 Data Worker 拆成多个微服务。
- 不让浏览器直接执行 SQL 或下载无界数据集。
- 不以重构为由改写已冻结的研究、风险、绩效和交易证据。
- 不把券商实时行情、订单和成交混入 DataHub canonical 事实。

## 三、统一术语与边界

### 3.1 核心术语

| 术语 | 定义 | 示例 |
| --- | --- | --- |
| `SourceConnector` | 访问某类外部系统或协议的软件组件 | `tushare`、`akshare`、`http_file` |
| `Source` | 某环境中配置完成、可实际访问的数据来源 | “TuShare 主账号”“交易所文件源” |
| `StreamDefinition` | Connector 声明的一组同类原始记录 | `daily`、`adj_factor`、`dividend` |
| `SourceStream` | 某 Source 实际启用的 stream、额度和覆盖 | “TuShare 主账号的 daily” |
| `DataAsset` | 与来源和物理存储无关的稳定业务数据资产 | `cn_a_daily_bars` |
| `AssetDefinition` | 代码侧聚合定义，用于编译 DataAsset、DataContract、物化、检查和依赖 | 一个资产目录文件 |
| `DataContract` | 资产某一版 schema、键、时间语义和访问约束 | `cn_a_daily_bars@2` |
| `MaterializationDefinition` | 从 stream 或上游 Snapshot 生成资产的版本化定义 | `tushare_daily@2` |
| `SourceSelectionPolicy` | 如何选择主来源、备用来源和交叉校验 | “TuShare 主、AKShare 备” |
| `AutomationPolicy` | 何时、因何条件、按什么范围物化资产 | 每个交易日 18:30 增量 |
| `Run` | 一次编排执行，冻结定义、来源、范围和触发原因 | 某日 K 回补 |
| `TaskRun` | Run 中一个可恢复任务的状态 | `extract / transform / check / commit` |
| `ExecutionAttempt` | Worker 对 TaskRun 的一次执行尝试 | 队列、租约、心跳、重试 |
| `ExtractionEvent` | 一次 SourceStream 请求或文件交付的不可变审计事实 | 请求指纹、响应状态、RawObject 引用 |
| `RawObject` | 不可变原始响应或文件 | source JSON、CSV、PDF |
| `CanonicalPartition` | 满足数据契约的不可变分区 | 某月日 K Parquet |
| `AssetMaterialization` | 某次 Run 为资产产生的分区集合及其证据 | 日 K 2026-07 物化 |
| `DatasetSnapshot` | 冻结一组 canonical 分区的清单 | 日 K 研究快照 |
| `AssetRelease` | 把 Snapshot 发布到用途通道的不可变事件 | `research`、`production` |
| `QueryReceipt` | 消费者实际读取的版本、范围和口径凭据 | Snapshot ID + manifest hash |
| `LineageEvent` | 可与 OpenLineage 对齐的运行输入输出事件 | Job、Run、Dataset 与 facets |
| `AssetCheckDefinition/Result` | 资产质量检查定义及一次不可变结果 | 唯一性、覆盖率、跨源差异 |
| `QualityPolicy` | 按用途组合检查结果并决定发布或使用门禁 | research/production 阈值 |
| `QualityIssue` | 对检查异常进行人工确认、豁免和关闭的工作项 | 负责人、批准人、适用用途、有效期 |
| `AssetHealth` | 资产当前的运行与数据健康摘要 | `healthy / degraded / unhealthy` |
| `FitnessEvaluation` | 特定用途、范围和时点下的数据适用性 | `allowed / review / blocked` |

### 3.2 新旧模型的断开方式

目标只保留 `DataAsset` 这一用户可见数据对象：

- 新建 `data_assets`、`data_contracts` 等目标表，目标 ORM、repository 和 API 不引用旧表。
- 旧 `DataProductSpec` 只作为离线导入来源；迁移脚本完成数据校验后删除，不形成 repository 适配层。
- `/data/assets` 是唯一正式 API；`/data/items`、`/data/products` 不做 alias、代理、308 或迁移提示。
- `DatasetSnapshot` 和 `AssetRelease` 已准确表达可复现版本与用途发布，无需再引入 `DataProduct` 领域对象。

旧对象处置清单：

| 旧对象 | 目标对象 | 处置方式 |
| --- | --- | --- |
| `DataProductSpec` | `DataAsset` + `DataContract` | 离线转换必要记录，删除旧表、ORM、repository 和 service |
| `DataDatasetCatalogItemRead`、`DataDimensionItemRead` | `AssetSummaryRead`、`AssetHealthRead` | 替换所有调用方，删除旧 DTO |
| `DataItemAdapterSpec` | `MaterializationDefinition` | 重新实现 definition，删除旧 registry 和 adapter |
| `DataSourceSelection` | `SourceSelectionPolicy` | 离线转换策略，删除旧表和查询 |
| `DataJob` | `Run` + `TaskRun` + `ExecutionAttempt` | 必要审计记录离线归档，删除旧状态机和 API |
| `DataRawSnapshot` | `RawObject` | payload 写对象存储并校验 hash，删除旧表和 model |
| `DataItemRecord` | `AssetKind` 对应 canonical 存储 | 离线转换必要事实，删除通用 JSON 运行路径 |

### 3.3 命名规则

新代码和数据库命名遵守：

- 用实体真实身份命名：`DataAsset`、Source、Stream，而不是泛化的 `Item`、`Record`、`Object`。
- 用 `Definition` 表示设计时可执行定义，用 `Run`/`Result`/`Attempt` 表示运行时事实。
- 用 `Contract` 表示结构与语义保证，用 `Check` 表示数据内容断言，二者不互称。
- 用 `Snapshot` 表示不可变数据状态，用 `Release` 表示向用途通道发布的事件，不使用含糊的 `Version` 页面对象。
- 用 `AutomationPolicy` 表示自动触发规则；手工操作使用 `RunRequest`，不创建伪计划。
- 用 `Health` 表示当前综合健康，用 `FitnessEvaluation` 表示特定用途下是否适用，不使用全局 `ready`。
- `Connector` 是软件，Source 是已配置外部来源，Stream 是一组同类原始记录；不再使用含混的 `ProviderType / Connection / Endpoint` 组合。
- `Run` 是唯一编排状态机；`TaskRun` 是子任务，`ExecutionAttempt` 是 Worker 尝试，不再并列两个“运行”对象。
- API、表名、Python 类和前端文案使用同一名词根；除历史清除清单外，不出现一物多名。
- PostgreSQL 目标对象统一位于 `data_platform` schema，表名使用复数 `snake_case`；Python 类型使用单数 `PascalCase`，字段、API 参数和枚举值使用 `snake_case`。
- `data_platform` 使用独立 SQLAlchemy `MetaData` 和命名约定；Alembic 以迁移事务内的本地 `search_path` 工作，不持久修改 role/database 配置。SQLite 只允许测试通过显式连接级 `schema_translate_map` 映射目标 schema，部署配置不得启用该映射。
- 数据库 surrogate key 统一为 `id`/`*_id`；跨环境稳定业务标识使用 `asset_key`、`source_key`、`stream_key` 或 `code`，不得用可变 display name 建关联。
- HTTP 路径使用复数资源名，路径参数与 JSON 字段使用 `snake_case`；命令端点只表达无法自然建模为资源创建的动作。
- application command 使用“动词 + 领域对象”，如 `CreateRun`、`PublishAssetRelease`；避免无所有权含义的 `Manager`、`Handler`、`Processor` 和全能 `Service`。
- 新 package、表、类、route 和配置不得使用 `v2`、`new_*`、`*_next` 或 `legacy_*` 等迁移限定词。新旧隔离依靠部署边界和 `data_platform` schema，不把迁移阶段写入长期领域名。

中文界面固定使用“数据资产、数据来源、原始数据流、物化定义、来源策略、自动化、运行、质量检查、快照、发布、适用性评估”。`Connector`、StreamDefinition、ExecutionAttempt 等实现术语只在开发或高级运维视图出现。

## 四、目标架构

```mermaid
flowchart LR
    UI["Web 数据工作台"] --> API["Data Control & Query API"]
    Agent["Agent 工具"] --> API
    SDK["Python SDK"] --> API
    Internal["研究 / 风险 / 交易"] --> Ports["应用查询端口"]
    API --> Ports

    API --> Catalog["Data Asset Catalog"]
    API --> Sources["Source Registry"]
    API --> Automations["Automation Policy Registry"]
    Automations --> Scheduler["Automation Evaluator"]
    API --> Command["Run Command Service"]
    Scheduler --> Command

    Command --> Outbox["Transactional Outbox"]
    Outbox --> Worker["Data Worker"]
    Worker --> Engine["Execution Engine"]

    Engine --> Fetch["Source Connector"]
    Fetch --> Raw["RawObject Store"]
    Raw --> Transform["Materialization Definition"]
    Upstream["Upstream Snapshot"] --> Transform
    Transform --> Materialization["AssetMaterialization"]
    Materialization --> Quality["Asset Checks"]
    Quality --> Snapshot["DatasetSnapshot"]
    Snapshot --> Release["AssetRelease"]

    Release --> Ports
    Raw --> ObjectStore["S3 / MinIO / Local"]
    Materialization --> Lake["Parquet"]
    Catalog --> PG["PostgreSQL metadata"]
    Automations --> PG
    Release --> PG
```

### 4.1 固定依赖方向

```text
domain/data
  <- application/data
  <- infrastructure/data
  <- api / workers
```

- domain 只定义实体、值对象、状态机、契约和端口。
- application 负责用例、事务、权限、幂等、审计和 DTO。
- infrastructure 实现 SQLAlchemy repository、对象存储、source connector、Parquet、DuckDB 和 secret vault。
- API 只做 HTTP 映射。
- Worker 只领取任务并调用 application command。
- materialization 插件依赖 domain contract，不依赖 FastAPI、Session 或 Celery。

## 五、目标领域与表模型

### 5.1 关系总览

```mermaid
erDiagram
    SOURCE_CONNECTOR ||--o{ SOURCE : configures
    SOURCE_CONNECTOR ||--o{ STREAM_DEFINITION : declares
    SOURCE ||--o{ SOURCE_STREAM : enables
    STREAM_DEFINITION ||--o{ SOURCE_STREAM : instantiates
    DATA_ASSET ||--o{ DATA_CONTRACT : contracts
    DATA_CONTRACT ||--o{ MATERIALIZATION_DEFINITION : materializes
    MATERIALIZATION_DEFINITION ||--o{ MATERIALIZATION_INPUT : requires
    SOURCE_STREAM ||--o{ MATERIALIZATION_INPUT : raw_input
    DATA_ASSET ||--o{ MATERIALIZATION_INPUT : upstream_asset
    DATA_ASSET ||--o{ SOURCE_SELECTION_POLICY : selects
    DATA_ASSET ||--o{ AUTOMATION_POLICY : automates
    AUTOMATION_POLICY ||--o{ RUN : triggers
    RUN ||--o{ TASK_RUN : contains
    TASK_RUN ||--o{ EXECUTION_ATTEMPT : attempts
    RUN ||--o{ RUN_PARTITION : plans
    TASK_RUN ||--o{ EXTRACTION_EVENT : extracts
    SOURCE_STREAM ||--o{ EXTRACTION_EVENT : serves
    EXTRACTION_EVENT }o--|| RAW_OBJECT : references
    RUN ||--o{ ASSET_MATERIALIZATION : produces
    EXTRACTION_EVENT }o--o{ CANONICAL_PARTITION : transforms
    ASSET_MATERIALIZATION }o--o{ CANONICAL_PARTITION : includes
    ASSET_MATERIALIZATION ||--o{ ASSET_CHECK_RESULT : checks
    CANONICAL_PARTITION }o--o{ DATASET_SNAPSHOT : freezes
    DATASET_SNAPSHOT ||--o{ ASSET_RELEASE : publishes
```

### 5.2 数据源模型

#### `source_connectors`

主要字段：

- `code`：稳定类型，如 `tushare`；
- `revision`：同一稳定 code 下从 1 开始单调递增的代码目录修订；
- `implementation_ref`：受控代码注册表 key，如 `tushare_connector`，不是 Python import path；
- `connector_version`、`capability_schema`；
- `config_schema`：非 secret 配置 JSON Schema；
- `credential_schema`：secret 名称和类型，不保存 secret 值；
- `status`：`active / deprecated / retired`。

`SourceConnector` 由代码发布，不允许普通用户在数据库中指向任意 import path。
领域对象和数据库约束都只接受小写 `snake_case` registry key，启动时再由受控
registry 解析具体实现。`code + revision` 与 `code + connector_version` 唯一，同一
code 同时只能存在一个 active 修订；定义字段不可原地修改，只能把 active 修订依次
转为 deprecated、retired，并追加新 revision。

#### `data_sources`

主要字段：

- `id`、`source_connector_id`、`source_key`、`name`、`environment`；connector code 和 revision 从受控定义修订取得；
- `credential_ref`：指向 vault，不保存明文 token；
- `config`：base URL、代理、租户等非敏感配置；
- `enabled`、`health_status`、`last_checked_at`；
- `quota_policy`、`compliance_policy`；
- `created_by`、`updated_by`、时间戳和 `lock_version`。

同一个 `SourceConnector` 修订可以配置多个 Source。Run 冻结 `source_id` 和
`lock_version`，不能只记录 connector code。`credential_ref` 只接受无用户信息、
query 和 fragment 的 `vault://<mount>/<path>`；`config`、额度、合规和覆盖 JSON
递归拒绝 token、password、Authorization 等敏感字段。`created_by / updated_by`
保存稳定主体引用，不与旧用户表建立跨 schema 外键。
Source 不保存全局 `primary / backup / validation` 角色；同一 Source 可以在不同资产或覆盖范围中承担不同角色，角色属于版本化的 `SourceSelectionPolicy`。

#### `stream_definitions`

主要字段：

- `id`、`source_connector_id`、`stream_key`、`revision`；
- `capability_code`：跨 Source 可比较的能力，如 `equity_daily_bar`；
- `request_schema`、`response_schema_hash`；
- `pagination_mode`、`page_limit`；
- `default_rate_limit_policy`、`timeout_policy`、`retry_policy`；
- `supports_incremental`、`supports_backfill`；
- `license_scope`、`retention_constraints`；
- `status`；connector code、revision 和软件版本从所属 SourceConnector 修订取得。

StreamDefinition 随 SourceConnector 修订发布，不能由 Source 配置任意改变
request/response 契约。同一 Connector 修订和 stream key 同时只能存在一个 active
StreamDefinition；定义修订同样只能追加和执行受限生命周期转移。

#### `source_streams`

主要字段：

- `id`、`source_id`、`stream_definition_id`、`source_connector_id`；
- `enabled`；
- `rate_limit_override`、`timeout_override`；
- `coverage_constraints`、`permission_evidence`；
- `health_status`、`last_schema_probe_at`；
- `lock_version`、`created_at`、`updated_at`。

同一 StreamDefinition 可以被多个 Source 启用。MaterializationDefinition 描述所需 stream/capability，来源选择政策选择实际 SourceStream，Run 解析并冻结最终输入。
组合外键强制 Source 与 StreamDefinition 属于同一个 SourceConnector 修订，不能靠
应用层约定拼接不相容的来源和 stream。

健康检查追加到 `source_health_checks`，保存 SourceStream、状态、延迟、错误分类、
安全错误代码、配额摘要、schema hash 和检查时间；数据库 trigger 与 ORM 同时禁止
UPDATE/DELETE。Source/SourceStream 上只保存便于工作台读取的当前投影，并以
`lock_version` 做乐观并发，不把投影伪装成历史健康事实。

### 5.3 数据资产与契约

#### `data_assets`

只保存稳定身份：

- `asset_key`、名称、描述、domain、owner；
- `asset_kind`：`reference / timeseries / event / document / derived`；
- `classification`、`visibility`、`status`；
- `created_at`、`updated_at` 和生命周期时间。

稳定 `asset_key` 永不复用。退役使用 `retired`，不删除历史 identity。
`id`、`asset_key`、`asset_kind` 和创建时间属于永久身份；ORM 事件和数据库 trigger
同时禁止修改这些字段，数据库 trigger 也禁止删除资产行。名称、描述、domain、owner、
classification 和 visibility 是目录元数据，可以独立维护，但不能借此改变资产的真实
数据形态。

#### `data_contracts`

冻结业务契约：

- `data_asset_id`、`version`、`status`；
- `schema_definition` 与 `schema_hash`；
- `primary_key`、`entity_keys`、`grain`、`partition_spec`、`sort_spec`；
- `effective_time_field`、`known_time_field`、`ingested_time_field`；
- `timezone`、`frequency`、`currency_semantics`、`normalization_semantics`；
- `contract_constraints`、`freshness_policy`、`retention_policy`；
- `storage_policy`、`preview_policy`、`access_policy`；
- `default_quality_policy_version_id`；
- `compatibility`：相对上一版是 `backward / forward / breaking`；
- `definition_hash`、`created_by`、`published_at`。

状态：

```text
draft -> validating -> active -> deprecated -> retired
```

规则：

- `active` 版本不可原地编辑；修改必须创建新版本。
- breaking schema 不能让既有 release channel 静默切换到不兼容 contract。
- schema 字段必须包含稳定业务名、类型、单位、nullable 和说明。
- source 原始字段名不能成为资产公共字段，除非它本身是行业标准标识。

目标实现使用 `schema_definition.fields[]` 作为可校验的 canonical schema envelope。
每个字段必须显式保存稳定 `name`、`type`、`unit`（无量纲时为 null）、
`nullable` 和业务说明；主键、实体键和三时态字段必须存在于 schema、互不含糊且
不可 nullable。来源原始字段映射不得以 `source_field / raw_field / provider_field`
等属性混入公共契约，而应在后续 MaterializationDefinition 中声明。

`schema_hash` 与 `definition_hash` 都从 canonical JSON 重算并核对。相邻版本发布前
执行确定性的兼容性判断：新增 nullable 字段为 `backward`，只新增必填字段为
`forward`；删除字段，改变类型、单位、nullable、主键、实体键或三时态语义均为
`breaking`。首版没有前序版本，compatibility 必须为空；后续版本必须声明并与计算
结果一致。每个资产同一时刻只允许一个 active contract。draft 是唯一可编辑状态，
active 只允许进入 deprecated；ORM 和 PostgreSQL/SQLite trigger 都禁止 active
定义改写或已发布版本删除，因此 breaking 变更只能追加新 version。

### 5.4 物化定义

#### `materialization_definitions`

主要字段：

- `id`、`data_contract_id`；
- `code`、`version`、`status`；
- `materialization_kind`：`ingestion / transformation / import / document`；
- `transform_ref`：受控代码注册表引用；
- `transform_version`、`code_hash`；
- `parameter_schema`、`default_parameters`；
- `output_schema_hash`；
- `resource_policy`：内存、时限、最大行数；
- `partition_planner_ref`；
- `asset_check_codes`；
- `deterministic`；
- `created_at`、`activated_at`。

状态：

```text
draft -> testing -> active -> deprecated -> retired
```

- `draft` 可以编辑，但不能进入正式自动化政策。
- `testing` 只能执行受限 dry-run，输出隔离到临时或 quarantine 区。
- `active` 不可原地编辑；代码、输入、映射或参数默认值变化必须增加版本。
- 同一个 DataContract 可以同时有多个 active definition，由来源选择政策决定用途和优先级。
- `retired` definition 仍可用于历史血缘解析和 Snapshot 复现，不能被新 Run 选择。

`transform_ref` 与 `partition_planner_ref` 使用小写 `snake_case` 的受控 registry key，
不能保存 Python import path、用户代码或可执行表达式。`parameter_schema` 是关闭的
JSON Schema object（`additionalProperties=false`），默认参数必须是 schema 已声明
且类型、enum 和数值边界合法的值。`resource_policy` 固定声明 memory、timeout、
max rows 和 max output bytes 四类硬上限；定义及全部 JSON 递归拒绝 secret、
queue、具体 Source/SourceStream、Snapshot ID 和 release head。

定义以 `code + version` 唯一，同一 code 同时只能有一个 active revision；同一
DataContract 可以保留多个不同 code 的 active definition，交由后续
SourceSelectionPolicy 选择。`definition_hash` 对代码 hash、参数、资源政策、
输出 schema 和按序输入整体计算 canonical hash。只有 draft 可以修改定义或输入；
进入 testing 后，ORM 事件与 PostgreSQL/SQLite trigger 同时阻止输入、映射、代码
或默认参数原地变化。

#### `materialization_inputs`

每个 MaterializationDefinition 可以有多个输入：

- `materialization_definition_id`、`input_name`、`sequence`；
- `input_kind`：`source_stream / asset_snapshot`；
- `stream_capability_code` 或 `upstream_asset_key`；
- `required`；
- `join_role`：`primary / lookup / enrichment / cross_check`；
- `request_mapping`：canonical scope 到 SourceStream 参数的声明式映射；
- `selection_policy`；
- `required_schema_hash`；
- `allow_empty`、`completeness_rule`。

每个定义至少有一个输入，`input_name` 与 `sequence` 在定义内唯一，sequence 必须
按 `1..N` 连续，并且恰有一个 required primary。数据库 check constraint 强制
`source_stream` 输入只保存 `stream_capability_code`，`asset_snapshot` 输入只保存
具有外键约束的稳定 `upstream_asset_key`；两者都不保存实际 SourceStream 或
Snapshot。`transformation` 定义只能使用上游 asset_snapshot，ingestion、import 和
document 至少有一个 SourceStream capability 输入。

转换代码只接收以下冻结输入：

```python
class MaterializationContext:
    asset: DataAssetRef
    contract: DataContractRef
    definition: MaterializationDefinitionRef
    scope: DataScope
    raw_inputs: Mapping[str, RawObjectRef]
    upstream_inputs: Mapping[str, SnapshotInputRef]
    parameters: Mapping[str, JsonValue]
    clock: RunClock
```

输出固定为：

```python
class MaterializationOutput:
    batches: Iterable[pyarrow.RecordBatch]
    coverage: Coverage
    lineage: Sequence[LineageRef]
    metrics: Mapping[str, int | float | str]
    findings: Sequence[MaterializationFinding]
```

转换函数不得：

- 打开数据库 Session；
- 自行调用 SourceConnector；
- 修改热表；
- 读取未在 Run 开始时冻结的 release channel head；
- 写日志中的 secret；
- 根据 source 字段动态改变公共 schema。

### 5.5 物化定义测试与激活

数据转换“可管理”不等于允许在浏览器中执行任意代码。目标管理流程为：

1. 开发者随应用代码提交 transform 和 fixture，并在 registry 中注册稳定引用。
2. operator 在前端查看输入 SourceStream、字段映射、参数 schema、代码 hash 和目标 contract diff。
3. 对选定的历史 `RawObject` 创建 `materialization_dry_run`，输出进入 quarantine，不生成正式 AssetRelease。
4. 系统执行 schema、主键、确定性、质量和基准样本对账。
5. 有权限的 operator 激活 definition version，并创建或更新 `SourceSelectionPolicy`。
6. 后续正式 Run 冻结该 definition version 和 code hash；新版本不会影响已开始运行。

允许通过前端编辑：

- stream 参数映射中经 schema 允许的默认值；
- 分片大小、超时和资源上限范围内的参数；
- definition 的启用状态和来源选择顺序；
- dry-run 样本、范围和对比基线。

必须通过代码评审和部署修改：

- transform 函数；
- 公共输出 schema；
- 主键、时间语义和 identity 解析；
- 自定义质量逻辑；
- 任意 import path 或外部可执行命令。

### 5.6 来源政策

`source_selection_policies` 目标字段：

- `data_asset_id`、`data_contract_id`、`version`、`status`；
- `selection_granularity`：`run / market / partition / instrument`；
- `fallback_policy`；
- `mixed_source_policy`；
- `quality_thresholds`；
- `quota_budget`；
- `manual_approval_rules`；
- `definition_hash`；
- `activated_at`。

`source_selection_policy_entries` 保存有序候选：

- `source_selection_policy_id`、`role`：`primary / fallback / cross_check`；
- `priority`；
- `materialization_definition_id`；
- `source_id`；
- 可选 `source_stream_id` 和 `coverage_filter`；
- `enabled`。

来源选择政策选择的是 MaterializationDefinition 与 Source/SourceStream 的组合，不是直接选择 connector code，也不把角色写回 Source。

政策 revision 通过复合外键同时绑定 `data_asset_id + data_contract_id`；候选项再用
复合外键保证 MaterializationDefinition 属于同一 contract、可选 SourceStream
属于同一 Source。`priority` 在 policy 内按 `1..N` 连续，primary、fallback 和
cross-check 都只存在于 entry，不向 Source 或 SourceStream 回写角色。

`coverage_filter` 使用可判定的维度集合 DSL：维度之间为 AND，同维度值之间为 OR。
多个 enabled primary 只有在过滤范围可证明两两互斥时才允许，从定义层保证任一分区
至多命中一个主定义。`single_source` 模式只允许一个 enabled primary；
`per_partition` 可按互斥范围选择不同主来源，但必须逐分区写 manifest，永远禁止
同一业务主键或字段级混源。fallback 必须晚于其 primary，标记 degraded，并生成
差异或缺口证据；cross-check 不替换主值。

同一 DataContract 同时只能有一个 active policy，政策内容、候选项和
`definition_hash` 在进入 validating 后冻结。ORM 事件和 PostgreSQL/SQLite trigger
共同禁止 active 原地改写、已发布 revision 删除或非 draft 候选项变更；来源角色、
优先级、覆盖、阈值或混源规则变化必须创建新 version。

默认规则：

- 一个分区只使用一个主 MaterializationDefinition。
- fallback 必须在运行、分区、Snapshot 和 UI 中显式标记。
- 跨源校验只生成质量证据，不自动用备用值覆盖主源。
- 若确需按分区混源，必须由版本化政策允许，并在 manifest 中逐分区记录。

### 5.7 契约与质量模型

结构契约和内容质量分开建模：

#### `asset_check_definitions`

- `id`、`code`、`version`、`status`；
- `target_kind`：`asset / materialization / source / cross_source / serving`；
- `target_ref`；
- `evaluator_ref`：受控通用检查器或资产专属检查器；
- `parameters`；
- `default_severity`；
- `execution_phase`：`pre_transform / post_transform / pre_release / scheduled`；
- `evidence_schema`；
- `definition_hash`。

检查定义额外声明标准化 `quality_dimension`：
`validity / completeness / uniqueness / freshness / coverage / identity /
consistency / cross_source / business_rule`。`evaluator_ref` 只能使用受控 registry
key，不能保存 import path 或可执行用户代码。稳定 `code + version` 唯一，同一 code
只能有一个 active 版本；定义内容进入 validating 后冻结。

#### `quality_policy_versions`

- `id`、`data_contract_id`、`version`、`status`；
- 按顺序引用的 check spec 版本；
- `research_gate`、`production_gate`；
- warning/error 数量和比例阈值；
- freshness、coverage、identity 和 cross-source 门禁；
- waive 权限、最长有效期和批准规则；
- `definition_hash`、`activated_at`。

`quality_policy_check_specs` 对政策中的检查版本进行规范化排序，保存连续
`sequence=1..N`、实际 `asset_check_definition_id + code + version`、required 标记
和可选 severity override。复合外键保证三者对应同一检查定义；检查结果再通过
`quality_policy_version_id + asset_check_definition_id` 复合外键证明该检查实际属于
本次政策版本。production gate 的 finding 数量、比例、必备维度和 critical 行为
不得比 research gate 宽松；同一 DataContract 只能有一个 active 质量政策。

`asset_check_results` 冻结 DataAsset、DataContract、实际检查和政策版本、Run、
AssetMaterialization、可选 PartitionKey、状态、最高严重度、metrics、typed findings、
证据引用、执行时间和 `result_hash`。`DM-11A` 的 `0100` 已用
`run_id + data_asset_id + data_contract_id + quality_policy_version_id` 复合外键闭合
实际 Run 上下文；`DM-11B` 的 `0101` 又以
`asset_materialization_id + run_id + data_asset_id + data_contract_id +
quality_policy_version_id` 复合外键闭合实际物化上下文。其余引用均由复合外键闭合。结果在 ORM 与
PostgreSQL/SQLite trigger 中禁止 UPDATE/DELETE。
`DM-11C` 的 `0102` 进一步要求 DatasetSnapshot 引用同一资产、契约、质量政策和
Run 下的 committed AssetMaterialization，且 manifest 中的 canonical partition
清单必须完整对应该物化。

`quality_issue_result_links` 让一个 QualityIssue 关联一个或多个、且属于同一资产契约
的 AssetCheckResult。Issue 使用 `open / acknowledged / resolved / waived` 显式状态机
和乐观锁；resolved/waived 后关联证据冻结。waived 必须保存 owner、理由、批准人、
适用 Purpose 和到期时间，并受政策允许角色、用途、最长时间及职责分离约束。

分工：

- `DataContract.contract_constraints` 在写 canonical 前校验字段、类型、nullable、主键、实体键、单位和时间语义。
- `AssetCheckDefinition` 校验数据内容、新鲜度、覆盖、跨源差异和业务恒等式。
- `QualityPolicy` 决定不同用途遇到哪些 findings 时允许、关注或阻断；数据库以不可变 version 保存。
- `AssetCheckResult` 必须引用实际 definition/policy 版本；重新执行检查产生新结果，不改写旧结果。
- `QualityIssue` 是人工处置工作项，不是检查结果本身。

定义/政策 revision、政策检查项、检查结果、问题状态与问题结果关联均由 ORM 事件和
数据库 trigger 双层保护；处置或豁免永远不覆盖失败 finding、指标、证据或结果 hash。

`AssetHealthRead` 由 application projection 根据 contract、source、freshness、coverage、quality、release 和 orchestration 七个 facet 计算。`FitnessEvaluationRead` 必须接收 `purpose + scope + decision_time + semantics`，不能从无上下文的静态 `ready` 字段推断。

## 六、资产物化示例

### 6.1 A 股未复权日 K

数据资产及契约：

```yaml
asset: cn_a_daily_bars
contract_version: 2
primary_key: [instrument_id, trade_date]
time_fields:
  effective: trade_date
  known: known_at
  ingested: ingested_at
schema:
  - {name: instrument_id, type: string, nullable: false}
  - {name: trade_date, type: date, nullable: false}
  - {name: open, type: "decimal(18,4)", nullable: false}
  - {name: high, type: "decimal(18,4)", nullable: false}
  - {name: low, type: "decimal(18,4)", nullable: false}
  - {name: close, type: "decimal(18,4)", nullable: false}
  - {name: volume, type: int64, nullable: false}
  - {name: amount, type: "decimal(24,4)", nullable: true}
```

TuShare 物化定义：

```yaml
materialization: tushare_daily
version: 2
inputs:
  bars:
    kind: source_stream
    capability: equity_daily_bar
    stream: daily
    role: primary
  identities:
    kind: asset_snapshot
    asset: cn_a_instruments
    role: lookup
transform_ref: cn_a_daily_bars.tushare:transform
transform_version: 2
```

AKShare 物化定义：

```yaml
materialization: akshare_hist
version: 2
inputs:
  bars:
    kind: source_stream
    capability: equity_daily_bar
    stream: stock_zh_a_hist
    role: primary
  identities:
    kind: asset_snapshot
    asset: cn_a_instruments
    role: lookup
transform_ref: cn_a_daily_bars.akshare:transform
transform_version: 2
```

两个 MaterializationDefinition 的原始字段、参数和分页可以完全不同，但必须输出同一 DataContract 并通过相同核心检查。

### 6.2 派生复权行情

`cn_a_adjusted_daily_bars` 不应再次访问 Source，而应定义为派生资产：

```yaml
materialization: adjusted_daily_bars
version: 1
kind: transformation
inputs:
  bars:
    kind: asset_snapshot
    asset: cn_a_daily_bars
    role: primary
  factors:
    kind: asset_snapshot
    asset: cn_a_adj_factors
    role: enrichment
transform_ref: cn_a_adjusted_daily_bars.from_raw_and_factor:transform
transform_version: 1
```

这样可以精确冻结 raw bar Snapshot 和 factor Snapshot，避免在策略查询时临时拼接出不可复现结果。

### 6.3 一个资产依赖同一 Source 的多个 Stream

财务三表可以使用同一 TuShare Source 的 `income`、`balancesheet` 和 `cashflow` 三个 stream：

- 三个 raw object 分别保存，不合并成不可审计的单一 payload；
- materialization 在 canonical 主键上合并；
- 任一 required 输入不完整时该分区不得发布；
- manifest 记录每个输出分区对应的全部 raw object；
- replay 可以只替换受修订的某一输入，再生成新分区和 Snapshot。

## 七、物化、自动化和运行

### 7.0 三个正交维度

运行命令不能再用一个 `mode` 同时表达触发时间、数据范围和执行阶段。目标模型拆成：

| 维度 | 可选值 | 回答的问题 |
| --- | --- | --- |
| `trigger_origin` | `manual / automation` | 谁或什么机制创建 Run |
| `selection_mode` | `incremental / range / partitions / replay` | 如何选择输入范围 |
| `run_target` | `end_to_end / extract_only / materialize_only / check_only / publish_existing` | Run 执行到哪一步 |

典型组合：

- 用户点击立即增量：`manual + incremental + end_to_end`；
- 今晚执行历史回补：`automation(once) + range + end_to_end`；
- 每个交易日收盘物化：`automation(market_calendar) + incremental + end_to_end`；
- 只保留授权原始交付：`manual + range + extract_only`，其 MaterializationDefinition 类型为 `import`；
- connector 升级后基于既有 raw 重算：`manual + replay + materialize_only`；
- 重新执行检查政策：`manual + replay + check_only`；
- 上游 Snapshot 发布后计算因子：`automation(asset_release) + incremental + end_to_end`，其 MaterializationDefinition 类型为 `transformation`。

受控约束：

- 手工操作通过 `RunRequest` 创建，不需要临时 AutomationPolicy。
- 普通用户只创建 `end_to_end` 或政策允许的 replay。
- `extract_only` 不推进 watermark、不形成 AssetMaterialization。
- `materialize_only` 必须显式冻结 RawObject 或上游 Snapshot。
- `check_only` 生成新的检查事实，但不修改旧结果。
- `publish_existing` 必须引用 fitness 通过的 Snapshot，并再次执行用途权限和并发门禁。

### 7.1 `AutomationPolicy`

自动化触发分为：

| 触发类型 | 语义 | 示例 |
| --- | --- | --- |
| `once` | 在指定时间执行一次 | 今晚 22:00 回补 |
| `cron` | 固定日历表达式 | 每天 18:30 |
| `interval` | 从上次成功发布起按间隔执行 | 每 4 小时 |
| `market_calendar` | 按已发布交易日历和相对时间执行 | 交易日收盘后 30 分钟 |
| `asset_release` | 上游指定 channel 发布后触发 | 日 K production 发布后计算因子 |

`data_automation_policies` 主要字段：

- 稳定 `policy_key`、追加式 `revision` 和 `definition_hash`；
- `data_asset_id`、`data_contract_id`、`source_selection_policy_id`、`quality_policy_version_id`；
- `name`、`status`、`trigger_type`、`trigger_config`；
- `selection_mode` 和 `run_target` 使用 7.0 的正交枚举，不再复用旧含糊 `mode`；
- `scope_template`；
- `release_channel`；
- `priority`；
- `overlap_policy`：`skip / queue / coalesce / cancel_previous`；
- `catchup_policy`；
- `max_concurrent_runs`；
- `created_by`、`next_fire_at`、`last_fire_at`、`lock_version`。

状态：

```text
draft -> enabled <-> paused -> disabled
```

政策修改写审计；已触发 Run 继续使用触发时冻结的 automation revision。

`DM-11A` 已按上述边界建立领域模型、repository 端口、隔离 ORM 和
`data_automation_policies` 表。仅 `draft` revision 可修改定义；进入 operational
生命周期后只能推进 `status`、`next_fire_at`、`last_fire_at` 和乐观锁。
`once` 成功触发后自动进入 `disabled`，事件型触发不伪造 `next_fire_at`。

### 7.2 Scheduler

Celery beat 只保留少量平台级任务：

- 每分钟扫描 `next_fire_at <= now` 的到期自动化；
- 发布 data outbox；
- 扫描失联运行、过期租约和待回收临时对象；
- 周期刷新 Source 健康和配额。

到期自动化评估必须：

1. 使用数据库锁或乐观并发防止重复触发；
2. 生成确定性的 firing key；
3. 在同一事务内创建 `Run + TaskRun + outbox`；
4. 计算下一次 `next_fire_at`；
5. 记录跳过、合并、延迟和 catch-up 原因。

### 7.3 Watermark

`data_watermarks` 至少按以下维度唯一：

```text
data_asset
  + data_contract
  + materialization_definition
  + logical_scope
  + partition_key
  + release_channel
```

字段：

- `effective_through`、`known_through`；
- `snapshot_id`、`release_id`；
- `updated_by_run_id`；
- `updated_at`、`lock_version`。

规则：

- 只有 Snapshot 成功绑定目标 Release 后才推进。
- fetch 完成、canonical 写入或质量通过都不能单独推进。
- backfill 不得意外回退增量 watermark。
- 上游修订使用 replay 生成新代次，不改写历史 watermark 证据。

### 7.4 配额和限流

以 `source + stream` 为粒度保存：

- 每分钟/每天调用上限；
- 行数、字节数和并发上限；
- 当前窗口使用量；
- source 返回的 remaining/reset 证据；
- 退避时间和熔断状态。

分区规划器在运行前估算预算；预算不足时运行进入 `waiting_quota`，而不是循环失败。手工高优先级运行也不能绕过供应商硬限制。

## 八、物化执行内核

### 8.1 统一步骤

```text
resolve_contract
  -> resolve_source_selection
  -> plan_partitions
  -> acquire_quota
  -> extract_raw
  -> commit_raw
  -> transform
  -> run_asset_checks
  -> commit_canonical
  -> assemble_snapshot
  -> publish_asset_release
  -> rebuild_projection
  -> advance_watermark
```

不同 MaterializationDefinition 可以声明不需要的任务，但不能改变以下顺序约束：

- raw 必须先于 transform 持久化；
- asset checks 必须先于 Snapshot 可发布；
- release 必须先于 watermark；
- 热投影必须引用已经发布的 Snapshot；
- 取消不能删除已经提交的 raw 或 canonical 证据。

### 8.2 运行状态

```text
queued
  -> planning
  -> waiting_quota
  -> running
  -> validating
  -> publishing
  -> succeeded

任一活动状态 -> failed / cancelled
validating -> quality_blocked
```

- `quality_blocked` 是数据结果，不等同于 Worker 异常。
- 不使用含糊的 `partial_success` 作为可发布状态；允许降级时使用 `succeeded + degraded=true` 并冻结原因。
- 重试为同一 TaskRun 生成新的 `ExecutionAttempt`，不创建另一条没有关联的 Run。
- 用户重跑失败运行时创建新 `Run`，并通过 `parent_run_id` 关联。

子级事实不建立第二个用户可见运行状态机：

```text
TaskRun:
  pending -> ready -> running -> succeeded
  running -> waiting_retry -> ready
  活动状态 -> failed / cancelled
  pending / ready -> skipped

ExecutionAttempt:
  claimed -> running -> succeeded / failed / cancelled / timed_out / lease_expired
  claimed -> cancelled / lease_expired

AssetMaterialization:
  pending -> writing -> validating -> committed
  validating -> quarantined
  活动状态 -> failed / cancelled
```

`TaskRun.waiting_retry` 回到 `ready` 后追加新的 `ExecutionAttempt`；旧 Attempt
保持终态。`AssetMaterialization.quarantined` 与 `Run.quality_blocked` 对应质量
门禁，不得从 quarantine 原地改为 committed。definition 则按类型选择
`draft -> validating -> active` 或 `draft -> testing -> active`，之后只能
`active -> deprecated -> retired`。

运行表职责：

- `data_runs`：保存 `asset_id`、contract/definition/source/quality/automation policy revision、`trigger_origin`、`selection_mode`、`run_target`、scope、父 Run、请求 hash、幂等键、状态和汇总结果。
- `data_task_runs`：保存 Run 内稳定 `task_key`、可选 partition、输入输出引用、checkpoint、状态和时间；同一逻辑任务只有一条最终状态。
- `data_execution_attempts`：保存 `task_run_id`、`attempt_number`、queue、worker、lease、heartbeat、退出原因和资源统计；重试只追加 attempt。

`Run` 是 API、前端、Agent 和审计面对的唯一运行对象。`TaskRun` 与 `ExecutionAttempt` 是运维详情，不再暴露第二个 JobRun 概念。

`DM-11A` 已建立 `data_runs`、`data_task_runs` 和
`data_execution_attempts`。数据库与领域层共同拒绝终态重开、非法跳转和冻结
上下文改写；同一 TaskRun 同时最多一个 `claimed/running` Attempt。Worker
续租必须原子推进 heartbeat 与 lease 到期时间，过期 lease 不得复活；重试只能
追加连续编号的 Attempt。质量检查事实从本阶段起必须引用真实 `DataRun`。

### 8.3 分区与检查点

新增 `run_partitions`：

- `run_id`、`logical_partition_key`；
- `scope`、`status`；
- `selected_materialization_definition_id`、`source_id`、`source_stream_id`；
- `checkpoint`、`attempt_count`；
- `raw_count`、`row_count`、`byte_count`；
- 统一 `error_code`、`error_message`；
- `started_at`、`finished_at`。

分页 checkpoint 只在 raw object 等持久化证据已提交后更新。checkpoint 从
`version=1` 开始严格递增，保存前一 checkpoint hash、当前 canonical hash、
证据引用和提交时间；只有 `running` TaskRun/RunPartition 可推进。Worker 重启后
从最近已提交页继续，不能依赖进程内游标。`DM-11A` 已在领域、ORM、SQLite 和
PostgreSQL 四层建立该门禁；`DM-11B` 已通过 ExtractionEvent 到 RawObject 的实际
外键闭合已提交提取证据。

### 8.4 幂等键

| 对象 | 推荐幂等键 |
| --- | --- |
| 自动化触发 | `automation_revision + scheduled_for` |
| 手工运行 | 调用方 `Idempotency-Key` |
| 分区 | `run + logical_partition_key` |
| source 请求 | `source + stream + normalized_request + page_cursor` |
| RawObject | `sha256 + media_type + content_encoding + retention_class` |
| canonical 分区 | `contract + materialization_hash + input_hashes + partition_key` |
| Snapshot | 排序后的 partition hash + contract/policy hash |
| AssetRelease | `asset + channel + generation` |

相同 raw payload 跨 Run 复用对象正文，但每次请求仍保留独立 extraction evidence。

### 8.5 错误分类

统一 `RunErrorCode`：

- `AUTHENTICATION_FAILED`
- `PERMISSION_DENIED`
- `QUOTA_EXHAUSTED`
- `RATE_LIMITED`
- `SOURCE_UNAVAILABLE`
- `SOURCE_SCHEMA_CHANGED`
- `INVALID_REQUEST`
- `PARTIAL_RESPONSE`
- `RAW_PERSIST_FAILED`
- `IDENTITY_UNRESOLVED`
- `TRANSFORM_FAILED`
- `CONTRACT_VIOLATION`
- `QUALITY_BLOCKED`
- `CANONICAL_COMMIT_FAILED`
- `RELEASE_CONFLICT`
- `CANCELLED`
- `INTERNAL_ERROR`

API、Worker 日志、前端恢复动作和指标使用同一分类；原始异常仅进入受限日志。

## 九、存储、质量、版本和血缘

### 9.1 RawObject 内容寻址

目标唯一性：

```text
sha256 + media_type + content_encoding + retention_class
```

目标表 `raw_objects` 只保存内容寻址对象：

- `id`、`sha256`、`uri`、`media_type`、`content_encoding`、`byte_size`、`retention_class`；
- `schema_fingerprint`；
- `encryption_key_ref`、`retention_until`；
- `legal_hold`、`created_at`。

目标表 `extraction_events` 保存每次外部交互的不可变证据：

- `id`、`task_run_id`、`run_partition_id`、`source_id`、`source_stream_id`；
- `raw_object_id`，失败且无正文时可为空；
- `request_fingerprint`、脱敏请求摘要、`source_request_id` 和分页游标；
- `requested_at`、`responded_at`、`source_event_at`；
- HTTP/协议状态、`completeness`、行数、配额与限流证据；
- `result`、`error_code`、`connector_code + connector_revision`。

RawObject 可以被多个 ExtractionEvent 引用，使相同正文跨 Run 去重，但不丢失每次请求事实。请求参数必须脱敏；symbol、日期和分页游标可保留，token、签名和 cookie 不得保留。

### 9.2 Canonical 分区

目标表 `canonical_partitions` 为每个不可变分区冻结：

- `id`、`data_asset_id`、`data_contract_id`、`materialization_definition_id`；
- contract/definition version 和 code hash；
- 输入 raw 和上游 Snapshot；
- partition key、覆盖和统计；
- Arrow schema hash；
- 文件 hash 和对象位置；
- 三时态范围；
- connector/source 来源；
- quality summary。

默认不按 symbol 物理分区。小文件合并必须生成新分区和新 Snapshot，不原地覆盖旧对象。

`asset_materializations` 为一次 Run 的资产产出事实，至少保存：

- `run_id`、`data_asset_id`、`data_contract_id`、`materialization_definition_id`；
- canonical partition 清单或 manifest 引用；
- coverage、row/byte/file counts、schema hash 和 input hash；
- `pending / writing / validating / committed / quarantined / failed / cancelled` 状态；
- 创建时间和最终 AssetCheck 汇总。

Materialization 可以因检查失败而保留在 quarantine，但只有 `committed` 物化才能进入 DatasetSnapshot。
`DM-11B` 已在领域、ORM、PostgreSQL 与 SQLite 统一上述状态机；canonical 输出证据
只能在 `writing -> validating` 时一次冻结，任何终态均不可重开。

### 9.3 质量规则分层

| 层级 | 示例 | 所有权 |
| --- | --- | --- |
| 数据契约 | schema、类型、nullable、键和时间语义声明 | `DataContract` |
| 资产检查 | 主键唯一、OHLC、正复权因子、财务恒等式 | `AssetCheckDefinition` |
| 物化检查 | source 特有空值、分页完整性 | `MaterializationDefinition` |
| 跨源检查 | 相同 key 的价格偏差 | `SourceSelectionPolicy` |
| 用途门禁 | research 可关注，production 必须通过 | `QualityPolicy` |

`asset_check_results` 保存 `asset_check_definition_id`、policy revision、Run、AssetMaterialization、可选 partition、结果状态、严重度、指标、findings、证据引用和执行时间。`AssetCheckResult` 不可变，重新检查只追加结果。

`quality_issues` 引用一个或多个 AssetCheckResult，保存状态、负责人、处置结论、批准人、适用用途、创建/关闭时间和豁免过期时间。`QualityIssue` 只承载人工处置；waive 必须有批准人、适用用途和过期时间，不能改写原检查事实。

### 9.4 Snapshot 与 AssetRelease

Snapshot manifest 在现有字段外增加：

- `data_contract_hash`；
- `materialization_definition_id/code/version/definition_hash`；
- `source_provenance`，其中冻结 Source、SourceStream 与 connector revision；
- `automation_policy_id/revision`；
- coverage 与 effective/known/ingested 三类时间范围；
- canonical partition ID 清单及 row/byte/file/schema 证据；
- `input_snapshot_refs`；
- `watermark_before/after`；
- `quality_summary`、`degraded`、原因和 fallback 详情；
- `as_of`、创建原因、manifest URI 与确定性 `manifest_hash`。

AssetRelease 使用追加 generation：

- `research`：允许政策指定的非阻断关注项；
- `production`：必须通过严格质量、覆盖和权限门；
- `preview` 是有界查询行为，不是发布通道，不能被研究或交易隐式解析；
- `staging` 是部署环境，不与用途通道混为同一枚举；需要发布前验收时保存批准证据，
  再向 `production` 追加正式 Release。

物理表职责：

- `dataset_snapshots`：不可变 manifest、content hash、coverage、contract、materialization、quality summary 和创建 Run。
- `asset_releases`：不可变发布事件，保存 `data_asset_id`、`snapshot_id`、`channel`、`generation`、严格前驱、fitness 证据、批准人、原因和发布时间。
- `asset_release_heads`：每个 `data_asset_id + channel` 的当前 Release 投影；使用
  generation 与 lock version 做 compare-and-swap，任何历史查询仍引用具体
  AssetRelease。

`DM-11C` 已以 `0102` 建立上述三表。Snapshot 与 Release 禁止 UPDATE/DELETE；
相同 `data_asset_id + channel + generation` 唯一；Head 只能从 generation 1
初始化，并按相邻 generation 原子推进。SQLite 测试数据库中的旧同名
`dataset_snapshots` 被改名为 `legacy_dataset_snapshots` 以隔离待清除代码，
不构成兼容入口或双写。

### 9.5 血缘

统一血缘图需要回答：

```text
SourceConnector / Source / SourceStream
  -> ExtractionEvent
  -> RawObject
  -> MaterializationDefinition / Transform code hash
  -> Run / TaskRun
  -> AssetMaterialization
  -> AssetCheckResult
  -> Snapshot
  -> AssetRelease
  -> QueryReceipt
  -> Research / Risk / Performance / Rebalance / Order
```

新血缘 API 返回 typed nodes 和 edges，不让前端解析任意 JSON。内部结构与 OpenLineage 的 job/run/input/output 概念对齐：lineage `Job` 身份由 MaterializationDefinition 和目标资产稳定派生，lineage `Run` 直接引用本系统 Run。

`lineage_events` 以追加方式保存 `event_type`、`event_time`、`job_namespace/name`、`run_id`、输入/输出 Dataset 标识、schema/version/quality facets 和事件 hash。对外可以导出 OpenLineage 兼容事件；内部实体仍以本系统 ID 为权威，不让外部 lineage backend 成为运行依赖。

`DM-11D` 已以 `0103` 建立该事件模型：Job name 必须由
`data_asset_id + materialization_definition_id` 稳定派生，Run 必须实际冻结该资产、
契约和定义；Dataset 引用限定为 `source_stream / raw_object /
canonical_partition / dataset_snapshot`，并闭合到对应内部事实。事件 hash 唯一，
ORM 与 PostgreSQL/SQLite trigger 均禁止 UPDATE/DELETE。旧
`DataLineageEvent` 不作为新模型输入、兼容层或双写目标。

## 十、统一访问层

### 10.1 应用端口

保留并明确以下端口：

```python
class AssetCatalogQuery(Protocol): ...
class SnapshotResolver(Protocol): ...
class SnapshotQueryPort(Protocol): ...
class PointInTimeQueryPort(Protocol): ...
class FitnessEvaluator(Protocol): ...
class ProductionDataGate(Protocol): ...
class AssetExportPort(Protocol): ...
```

所有端口返回领域 DTO 和 `QueryReceipt`，不返回 ORM、对象存储路径或 connector SDK 对象。

`QueryReceipt` 是查询完成时生成的不可变访问凭据，至少包含：

- `receipt_id`、consumer type/id 和 purpose；
- `asset_id`、contract version、snapshot ID、AssetRelease/channel generation；
- 请求的 scope、decision time、semantics 和字段；
- `query_hash`、manifest hash、结果行数、是否截断和结果摘要 hash；
- quality/fallback findings 与创建时间。

正式研究、风险、绩效和交易将其持久化到 `data_query_receipts` 并建立消费者血缘；临时预览可以只返回签名 receipt，不长期保存完整查询结果。

`DM-11D` 的 `data_query_receipts` 已冻结具体
`snapshot_id + release_id + channel + generation`，并以复合外键和数据库 trigger
校验实际 Release、Snapshot、contract version、manifest hash 与 release hash。
scope、decision time、semantics、字段、query hash、结果行数/截断标记、结果摘要
hash、质量与 fallback 证据均为不可变字段；表结构明确不包含 SQL、原始结果正文、
对象存储任意路径或 secret。实际查询端口、签名策略和消费者接线仍属于后续阶段。

### 10.1.1 G1 模型里程碑验收

`G1` 已于 2026-07-29 完成聚合验收。`0094..0103` 在 SQLite 与隔离 PostgreSQL
上均通过 `head → 0093 → head` 往返；聚合门禁按迁移归属核对 31 张新表，并将
实际 PostgreSQL 的列顺序、nullable、主键、唯一约束、外键、索引和 partial unique
predicate 与 `DataPlatformBase.metadata` 逐项比较。验收同时确认 27 个
Repository Protocol 由 application 边界显式公开，而新 ORM 只由
`app.infrastructure.data` 注册，不进入旧 `app.models`、旧 metadata 或跨代外键。

这一里程碑只证明目标模型和迁移链闭合，不表示控制面已经可用。应用命令、route、
Worker 接线及生产写入仍需从 G2 起逐阶段建设；期间不增加旧模型 adapter、fallback
repository、双写或兼容 facade。

### 10.1.2 Repository 与事务边界

`DM-12` 已为 G1 的 27 个 Repository Protocol 建立 SQLAlchemy 实现，并由
`SqlAlchemyDataPlatformUnitOfWork` 在单一 Session 中统一装配。领域对象与 ORM
之间采用确定性 codec；版本化定义的有序子项、Connector/Stream 实际外键、
QualityIssue 结果链接、checkpoint 冗余证据、canonical/Snapshot 三时态范围及
QueryReceipt scope hash 使用显式映射，不向 application 泄漏 ORM 或表 ID 细节。

事务规则固定为：

- application command 进入一个 Unit of Work，完成全部读取、CAS 与追加后显式
  commit；
- 正常退出但未 commit、异常退出和提交失败均 rollback；
- 同一 Unit of Work 只能 commit 一次，关闭后或嵌套进入均失败；
- Repository 不暴露 commit、rollback、begin 或嵌套事务；
- `lock_version`、Release Head 的 `generation + lock_version` 和定义状态迁移使用
  数据库条件更新，过期写入返回冲突，不做最后写入者获胜；
- 唯一身份、ORM stale write 和事务并发冲突统一映射为稳定 application error；
- SQLite 只承担显式 test mode 合同测试，生产 Session factory 仍只接受 PostgreSQL。

DM-12 不包含应用用例或生产接线；`DM-13` 起的 definition compiler、catalog deploy
与后续控制面命令只能通过该 Unit of Work 访问 G1 聚合。

### 10.1.3 代码定义与确定性编译

`DM-13` 把 `AssetDefinition` 固定为代码侧资产聚合：一个稳定 `DataAsset`、一个当前
draft `DataContract`、至少一个 draft `MaterializationDefinition`，以及零个或多个
draft `AssetCheckDefinition`。它复用各 G1 聚合已经验证过的 canonical payload 和
hash，不复制第二套 schema 或物化 DSL。资产依赖只从
`MaterializationInput(kind=asset_snapshot)` 推导，避免另存一份容易漂移的依赖清单。

definition compile 的门禁固定为：

- `DefinitionRegistry` 以显式 `AssetKey` 登记仓库内 provider，不接受 import path、
  数据库脚本或 UI 上传代码；
- 每个 provider 在同次编译中独立求值两次，结果或 registry revision 不一致即视为
  非确定性编译；
- 全目录校验 asset key、实体 ID、materialization code/version 和 check
  code/version 唯一性；
- 上游资产必须存在，每个 snapshot 输入的 `required_schema_hash` 必须与上游当前
  contract `schema_hash` 完全一致；
- 依赖图使用稳定字典序的拓扑排序；任何自依赖或跨资产循环都不能产生编译产物；
- `CompiledAssetDefinition` 复用聚合 `definition_hash`，`CompiledCatalog` 对带
  `schema_version` 的拓扑有序产物生成 `catalog_hash`，并在构造边界重新校验
  hash、目录完整性和拓扑顺序。

编译过程是无数据库、无网络、无旧 catalog 导入的纯应用服务。`DM-13` 不登记或激活
任何数据库 revision；`DM-14` 才能通过 Unit of Work 对受控编译产物执行 diff、
dry-run、登记和激活。

### 10.1.4 目录修订、部署与激活

`DM-14` 把代码侧 `CompiledCatalog` 与运行时生效定义之间的边界固定为
`CatalogRevision`。部署命令只接受已经通过 `DM-13` 确定性编译门禁的 typed
artifact；数据库保存 canonical artifact、`catalog_hash` 和按资产建立的 typed
索引，不保存 callable、源码、import path 或可执行表达式，也不从数据库反向加载
代码。

目录部署分成两个显式动作：

1. `deploy` 以当前 active revision 为基线生成资产级 `added / changed /
   unchanged / removed` diff。`dry_run` 只返回计划；正式登记在一个 Unit of Work
   中写入缺失的 draft definition 与只追加 revision。
2. `activate` 重新按 id、code、version 和 definition hash 解析候选 artifact，
   原子推进 contract、materialization 和 check 生命周期，再以 CAS 把旧 active
   revision 标为 `superseded`、候选 revision 标为 `active`。

控制面约束固定为：

- `revision` 与 `catalog_hash` 全局唯一，同一 `catalog_hash` 重复 deploy 返回已有
  revision，不产生重复定义；
- 同时最多存在一个 `registered` 候选和一个 `active` revision，未处理候选会阻断
  后续登记，避免从同一 active 基线分叉；
- 已发布 definition 的相同 code/version 不能改写 hash，任何语义变化必须提升
  contract 或 definition version；永久资产 key 不能换绑实体 ID 或 kind；
- 资产移除属于显式高影响激活动作，必须提供 `allow_removals`，不能由普通 deploy
  隐式生效；
- `created_by`、`activated_by`、`superseded_by` 与对应时间形成完整审计链；
  artifact、身份和历史记录由领域对象、ORM 事件与数据库 trigger 三层禁止改写或
  删除；
- definition 状态变化与 revision 激活共用一个事务；校验、CAS 或 commit 任一步
  失败均整体回滚；
- 历史 Run 不读取“当前 active”来解释旧执行，而是以冻结的 definition
  id/code/version/hash 精确解析；旧 revision 与已废弃 definition 继续可读。

`DM-14` 不开放 HTTP、Worker 或生产写入。Source 管理、Run 创建、outbox 和自动化
调度分别从 `DM-15..18` 建设，也不增加到旧 DataHub catalog 的 adapter、双写或
fallback。

### 10.1.5 Source 控制面、探测与 secret 边界

`DM-15` 将“代码发布的 Connector 能力”与“环境中配置的 Source”固定为两个边界。
Source 只能引用 active `SourceConnector` 修订，SourceStream 只能引用同一 Connector
下 active `StreamDefinition` 的稳定 UUID。Connector 的 `config_schema` 与
`credential_schema` 必须是设置 `additionalProperties=false` 的封闭 object：
前者只声明非敏感运行配置，后者只描述 vault 中应存在的凭证结构，应用和数据库均不
接收凭证值。

控制面写入固定遵循：

- `SourceManager` 是创建、更新、vault 绑定轮换、SourceStream 配置和启停的唯一应用
  服务；每次真实变化与配置审计在同一个 Unit of Work 中提交；
- `SourceRead` 不含 `credential_ref`，只返回 `credential_configured`；命令、
  `SourceProbeTarget`、领域对象默认 repr 隐藏 vault 引用和运行配置；
- `SourceConfigurationAuditEvent` 只追加，只保存排序后的 `changed_fields` 和
  `vault_binding_changed`，不保存 before/after 配置、vault URI 或任意凭证；
- Source 与 SourceStream 均以 `lock_version` compare-and-swap，幂等无变化请求不
  推进版本，也不产生虚假审计；
- ORM 事件、SQLite trigger 与 PostgreSQL trigger 共同拒绝审计事实 UPDATE/DELETE。

健康链固定遵循：

1. 读取 Source、Stream、Connector 与契约，形成带两个 `lock_version` 的探测快照；
2. 退出读事务后，由 `SourceProbeGateway` 调用受控 Connector adapter；
3. 上游异常只转为稳定 `error_category/error_code`，不传播异常正文、响应或凭证；
4. 写事务重新校验版本和启用状态，再追加 `SourceHealthCheck`；
5. 每个 Stream 按检查 kind 选择 `checked_at + id` 最大事实，并以
   `unhealthy > degraded > healthy` 计算状态；无事实为 `unknown`；
6. Source 只汇总已启用 Stream，并使用
   `unhealthy > degraded > unknown > healthy`，因此未探测 Stream 不会被误报为健康；
7. 事实追加与 Source/Stream 投影 CAS 共用一个事务，任一并发失败均不残留事实；
   rebuild 命令可仅凭追加事实修复全部当前投影。

该阶段不开放 HTTP、不解析 vault secret、不执行真实采集，也不接旧 Source/DataHub
模型。`DM-16` 已在此控制面之上建立 CreateRun 与 transactional outbox。
`DM-17` 进一步建立五类 AutomationPolicy 触发计算、确定性 firing key、有界
catch-up/overlap 决策、不可变 AutomationFiring 和多 evaluator 竞争收敛；评估器
仍只创建 Run，不调用 Connector 或 provider。`DM-18` 已建立唯一
`TaskExecutionCoordinator`，以 TaskRun CAS 领取、只保存 hash 的 lease token、
严格前进 heartbeat、同 TaskRun 追加 Attempt 的 retry、失联接管和
Run/Task/Attempt 原子取消构成执行控制面；薄 Worker runtime 只调用 application
command，不直接使用 ORM 或事务，也没有接回旧 Worker/Celery task。

### 10.1.6 G2 控制面里程碑验收

G2 门禁已于 2026-07-29 完成。聚合验收精确核对 `0104..0108`：五张控制面表和
DM-18 三个执行索引的迁移归属、列、空值、主键、唯一约束、外键、索引及 PostgreSQL
partial unique predicate 均与隔离 ORM metadata 一致；SQLite 和 PostgreSQL 都完成
`head → 0103 → head` 整体往返。31 个 Repository 端口全部有 SQLAlchemy 实现且
公开方法签名一致。

控制面纵向证据固定为：

1. CreateRun 在一个 Unit of Work 内创建 Run、初始 Task、来源绑定和 outbox，事务内
   不访问网络；
2. outbox 经 CAS 领取和发布后，Task 由薄 Worker runtime 通过 application command
   领取、续租、失败、重试、失联接管并最终完成；
3. 同一 Run/TaskRun 在故障恢复中保持身份不变，只追加连续 ExecutionAttempt；
4. PostgreSQL 上双 evaluator 竞争只形成一个 Run/AutomationFiring，双 Worker 竞争
   只有一个 lease 所有者，过期所有权不能复活；
5. HTTP route 和旧 Celery Worker 不得导入新 application/infrastructure，薄 Worker
   不得导入 ORM、SQLAlchemy、Celery 或旧 DataHub。

门禁还修正了 DM-16 三个索引名、G2 两个唯一约束名及 Repository 契约矩阵遗漏的
Outbox 端口。G2 不授权接入旧 DataHub、HTTP、消息队列、Connector 数据面或生产写入。

### 10.1.7 DM-19 分区规划、checkpoint、watermark 与配额

`DM-19` 已完成 G3 首个切片，边界固定为：

1. `PartitionPlannerRegistry` 只解析受控 registry key，不执行 import path 或用户代码；
   UTC 日规划器覆盖 `incremental/range/partitions/replay`，保留 `[start, end)`，
   分区数量受领域上限、SourceSelectionPolicy 与 Run execution budget 三重约束；
2. 规划重新读取冻结的 MaterializationDefinition hash、Source 与 SourceStream
   `lock_version`，任一漂移要求创建新 Run，不能以当前配置静默重解释旧请求；
3. Source/Stream 配额由 `SourceQuotaAccount` 当前窗口投影和不可变
   `SourceQuotaLedgerEntry` 组成；分钟/日请求、日行数/字节、并发、provider
   remaining/reset、backoff 与 circuit 均是硬边界，拒绝时 Run 进入
   `WAITING_QUOTA`；
4. `SafeCheckpointCommitter` 必须同时验证 Task/Partition 归属、running 状态、
   ExecutionAttempt 原始 lease token、未过期租约和已提交 RawObject/ExtractionEvent
   证据，再以 CAS 同步推进两个 checkpoint 投影；相同页重试不增加版本；
5. `PublishedWatermarkAdvancer` 必须解析已持久化且上下文完全一致的
   AssetRelease、DatasetSnapshot 与 DataRun。仅 Release 后可推进；range 回补只能
   保持或前进，replay 不写 watermark。

`0109` 新增 `data_watermarks`、`source_quota_accounts` 和
`source_quota_ledger_entries`，以完整上下文唯一约束、外键索引、CAS 版本与
PostgreSQL/SQLite trigger 保护单调和只追加语义。

### 10.1.8 DM-20 RawObjectStore、ExtractionEvent 与可恢复提交

`DM-20` 已完成对象正文落地的最小闭环，边界固定为：

1. `RawObjectStore` 只接收 `bytes` 流并在读取过程中计算 SHA-256 和执行大小上限；
   SourceConnector 不得感知本地路径、bucket、数据库 Session 或 Repository；
2. 本地开发/测试实现把 staging 与最终对象放在同一文件系统，通过 hard-link
   原子创建最终对象，不覆盖并发胜者；提交后重新流式校验大小和 SHA-256；
3. 最终 object key 由正文 hash 与 `media_type + content_encoding +
   retention_class` 身份共同决定，不含 Run 身份；数据库仍以这四项作为
   `RawObject` 唯一内容身份；
4. `RawObjectIngestionService` 使用三个短边界：流式 staging 后登记
   `RawObjectWriteIntent`、事务外提交对象、短事务去重 RawObject 并追加独立
   ExtractionEvent。相同正文的不同请求共享 RawObject，但不共享事件；
5. `RawObjectWriteIntent` 使用 `staged → object_committed → finalized` 或
   `staged/object_committed → reclaiming → reclaimed`。对象成功而数据库失败时，
   确定性 object key、hash、大小和回收期限均已持久化；回收器先用 CAS 领取，再在
   事务外幂等删除，删除失败可从 `reclaiming` 重试；
6. `request_summary`、cursor、quota 和 rate-limit 证据在消费正文流前递归拒绝
   token、Authorization、cookie、signature 等敏感 key；异常只向持久层暴露稳定
   错误码。

`0110` 新增 `raw_object_write_intents`、幂等事件唯一约束、按
`status + reclaim_after + id` 排序的复合回收索引、完整外键和
PostgreSQL/SQLite 状态门禁。当前 `LocalRawObjectStore` 仅用于开发与测试，不代表
生产对象存储适配。下一阶段为 `DM-21`，负责 `RawEnvelope`、SourceConnector
protocol、统一错误/分页/限流证据与 fixture 契约 runner；本阶段没有提前实现
Connector。

### 10.1.9 DM-21 SourceConnector protocol 与契约测试工具

`DM-21` 已冻结所有 provider 必须遵守的数据面边界：

1. `SourceConnectorProtocol.fetch` 只接受 `ConnectorRequest` 并返回单页或单文件
   `RawEnvelope`。请求冻结 Source/SourceStream、Connector/Stream 修订、受控参数、
   当前游标、预期 schema hash、非敏感配置、deadline 和运行期凭证；
2. `ConnectorCredentials` 是不可变运行期包装，仅允许按已知 key 读取；
   `repr/str` 永远只显示 key 和 `<redacted>`。参数、游标、配置和 RawEnvelope
   request summary 在 Connector 执行前递归拒绝敏感 key；
3. `RawEnvelope` 显式携带请求指纹、三段时间、协议状态、分页、配额、限流、
   media type、encoding、compression、source checksum、schema fingerprint、
   connector code/revision/version、row count 与 `bytes` 正文流；
4. `complete / empty / partial / failed` 具有互斥证据。合法 empty 必须
   `row_count=0`，允许零字节正文；partial 必须分类为 `PARTIAL_RESPONSE`；
   failed 必须没有 row count 且有 typed `ConnectorFailure`；
5. 统一分类器把 401、403、429、其它 4xx、5xx、timeout、partial 和 schema
   drift 映射为平台 `RunErrorCode`，只保留稳定 `safe_code`、retryable 和
   retry-after，不保留上游异常消息；
6. `ConnectorRegistry` 只接受显式 `ConnectorImplementationRef → factory`
   注册，可封存且拒绝重复 key；resolve 时要求实现 code/revision/version 与 active
   SourceConnector 定义完全一致，不支持 import path、entry point 或动态加载；
7. `ConnectorContractRunner` 运行无网络 fixture suite，验证 request JSON Schema、
   身份、分页、page limit、deadline、schema drift 分类、source checksum、正文
   SHA-256/大小/chunk、quota/rate-limit 一致性。Connector 抛异常或返回非
   RawEnvelope 均直接失败，且公开异常不保留原异常链。

DM-21 不新增数据库表，Alembic head 保持 `0110`。协议和 runner 静态禁止依赖
SQLAlchemy、Repository/Session、RawObjectStore、DataAsset 和旧 DataHub；本阶段
没有真实 provider 或网络调用。下一阶段为 `DM-22`，仅用新协议实现 TuShare
`daily` 首批 Stream。

### 10.1.10 DM-22 TuShare SourceConnector

`DM-22` 已用新协议完成第一个真实 provider Connector，边界固定为：

1. 发布 `tushare` revision 1 和 `daily` revision 1，只支持官方
   `https://api.tushare.pro` POST JSON 协议；字段冻结为基础 OHLCV 日 K 序列，
   不让上游新增可选字段静默改变平台 schema；
2. `ConnectorRequest` 只接受单一 `trade_date` 或完整 `start_date/end_date`，
   可附带 1..100 个规范 `ts_codes`；offset cursor、page size 与 timeout 均有界，
   page size 不超过官方单次 6000 行上限；
3. `TushareTransport` 是可注入同步边界。`HttpxTushareTransport` 禁止重定向和
   环境代理，只把 token 放入瞬时 JSON body，不放入 URL/header/repr，并限制响应为
   16 MiB；测试只使用静态 transport 或 `httpx.MockTransport`，不访问真实网络；
4. 完整、空响应和分页都保留原始 bytes，并生成 request/row/byte 配额、可用
   rate-limit、source request ID、最新交易日 source event time 和 schema
   fingerprint；满页产生下一 offset cursor；
5. HTTP 状态、Provider code `2002`/`40101`、未知错误、超时、无效 JSON 和字段/行宽
   漂移统一形成 failed `RawEnvelope`；上游 `msg` 与异常正文不进入稳定错误或日志；
6. 冻结 fixture 经 DM-21 契约 runner 验证两页分页、empty、权限、429、
   retry-after、timeout 和 schema drift。静态门禁禁止实现导入 TuShare SDK、旧
   provider/DataHub、数据库、对象存储或业务资产。

协议依据为 TuShare 官方
[A 股日线行情](https://tushare.pro/document/1?doc_id=27)与
[HTTP API](https://tushare.pro/document/1?doc_id=130)文档。DM-22 不新增数据库表，
Alembic head 保持 `0110`，也未接 Worker、HTTP route 或生产执行链。下一阶段为
`DM-23` AKShare SourceConnector。

### 10.1.11 DM-23 AKShare SourceConnector

`DM-23` 已完成日 K 备用/校验来源，并固定以下边界：

1. 发布 `akshare` revision 1 和 `stock_zh_a_hist` revision 1，与 TuShare
   `daily` 共享 `equity_daily_bar` capability，但 Stream key、请求 schema、
   response schema hash 和原始字段保持 source-specific；
2. 请求只接受一个 6 位 AKShare symbol 与完整 `start_date/end_date`，单次最多
   366 个日历日；`period=daily`、`adjust=""` 固定在 Connector 内。SDK 一次返回
   整个有界范围，因此使用 `PaginationMode.NONE`，拒绝任何 cursor；
3. AKShare public Source 的 credential schema 为空，运行时出现任何凭证即失败；
   默认 1 request/second 是平台为公开上游设置的安全政策，不冒充 provider 配额；
4. `AkshareSdkTransport` 只调用官方 `stock_zh_a_hist`，把已锁定 AKShare
   `1.18.63` 的 DataFrame 确定性序列化为 pandas split JSON，保留 `日期`、
   `股票代码`、OHLCV、成交额、振幅、涨跌和换手率等中文源字段，并执行 timeout 和
   16 MiB 上限；
5. 完整、合法空 DataFrame、request/row/byte 配额和最新交易日均写入
   `RawEnvelope`。字段、行宽、值类型、证券、日期范围、split envelope、SDK
   API/版本任一漂移均携带不同 schema fingerprint 并失败关闭；
6. SDK 抽象出的 HTTP 403/429、retry-after、timeout、连接错误和未声明异常统一映射
   到平台错误，不保存异常消息或上游正文。生产 transport 与测试 transport 使用同一
   协议，测试只注入 fake client/DataFrame，不访问真实网络；
7. 静态门禁禁止导入旧 `AKShareProvider`、DataHub、数据库、对象存储或业务资产。
   TuShare 与 AKShare 的 raw 差异留给后续各自 MaterializationDefinition，不在
   Connector 内提前统一成 canonical 日 K。

接口和字段依据 AKShare 官方
[A 股历史行情数据文档](https://akshare.akfamily.xyz/data/stock/stock.html)及
[项目 README](https://github.com/akfamily/akshare)。DM-23 不新增数据库表，
Alembic head 保持 `0110`，也未接 Worker、HTTP route 或生产执行链。下一阶段为
`DM-24` Materialization runner。

### 10.1.12 DM-24..DM-26A 数据面与发布内核

`DM-24..DM-26A` 已将冻结输入推进为可正式引用的不可变发布事实：

1. `MaterializationRunner` 只解析封存 registry、Run 冻结 definition/hash、
   RawObject/Snapshot 内容引用、关闭参数、有界 scope 和固定时钟，输出同 schema
   Arrow batch、coverage、lineage 与确定性指纹；
2. DataContract preflight 在写入前严格验证 Arrow schema 与三时态，受控
   AssetCheck 形成 typed findings 和用途质量决策；通过结果进入内容寻址
   `canonical`，阻断结果进入物理隔离 `quarantine`；
3. `DatasetSnapshotCreator` 只接受 committed AssetMaterialization，并重新对账
   CanonicalPartition 清单、计数、coverage、契约/定义、上游 Snapshot hash、
   Source/SourceStream/connector revision、质量和降级证据；
4. Snapshot manifest 采用 canonical JSON，领域 `manifest_hash` 与文件 SHA-256
   必须一致；本地 store 以 staging + hard-link 提交不可覆盖对象。逻辑 hash 不含
   Snapshot ID、manifest URI 或 created_at，同输入可跨重试稳定复现；
5. `AssetReleasePublisher` 为每次发布追加相邻 generation，并由服务端形成绑定
   Snapshot hash 的质量证据。所有通道拒绝非明确通过结果，production 额外拒绝
   degraded；Head 使用 expected generation 与 lock version 双重 CAS，竞态只有一个
   发布可推进；
6. 新代码不导入旧 DataHub/provider/adapter，不做双写、兼容入口、HTTP route 或
   Worker/Celery 接线。本地对象存储仍只用于开发/测试，不代表生产适配。

Alembic head 保持 `0110`。该阶段未提前接入查询或消费链。

### 10.1.13 DM-26B LineageEvent 与 QueryReceipt 内核

`DM-26B` 已把发布事实推进为可验证的血缘与消费证据：

1. `SnapshotLineageRecorder` 从目标 Snapshot 递归遍历上游 Snapshot，重新核对
   DataRun、committed AssetMaterialization、CanonicalPartition、Source/
   SourceStream revision、成功 ExtractionEvent 与 RawObject 内容哈希；
2. 每个目标 Snapshot 形成一个 OpenLineage 对齐的 COMPLETE 事件，输入包含
   source stream、raw object 和直接上游 Snapshot，输出包含 canonical partition
   和目标 Snapshot；内部 UUID 始终是权威身份；
3. 缺失提取事实、来源配置漂移、RawObject hash 不一致或递归预算超限均失败关闭。
   事件 ID 和内容确定，数据库失败后重试不会生成重复事实；
4. `QueryConsumptionRecorder` 不接受调用方伪造 Snapshot 元数据，而是解析实际
   AssetRelease 与 DatasetSnapshot，冻结 channel/generation、manifest hash、
   purpose、scope、decision time、semantics、字段、查询/结果 hash、消费者和质量；
5. risk/performance/trading 只能使用 production Release，production 不接受
   degraded Snapshot，任何查询范围都必须被 Snapshot coverage 覆盖；
6. 正式消费必须追加 QueryReceipt；仅 `data_preview` 和 `agent_preview` 可在
   research 用途中作为不持久化预览。两类回执均使用 Ed25519 签名；
7. 写入端只持私钥，查询或审计端可以只配置 32-byte 公钥验签。签名绑定 receipt
   hash、算法、稳定 `key_id` 和时间，私钥不进入领域对象、repr、错误或日志；
8. 新实现不导入旧 DataHub、旧 lineage/query facade，不做双写，也未接 HTTP、
   Worker/Celery、生产对象存储、查询或导出实现。

Alembic head 保持 `0110`。该阶段没有把预览回执当作正式审计事实，也没有绕过固定
Snapshot。

### 10.1.14 DM-26C 查询、导出、健康与适用性内核

`DM-26C` 已把发布和访问证据推进为受控数据读取能力：

1. `RepositorySnapshotResolver` 支持固定 Release、固定 Snapshot+channel 和
   channel 选择器；按 decision time 选择当时已发布的最高 generation，不使用后来
   更新的 head 污染历史决策；
2. 每次解析重新验证 DataAsset、精确 DataContract revision/hash、Release 前驱、
   Run、committed AssetMaterialization、CanonicalPartition 清单、统计与 schema，
   并将结果作为长查询唯一版本上下文；
3. DuckDB Snapshot/PIT 端口只接受 DataContract 字段和被 Snapshot coverage 覆盖的
   DataScope；purpose/access/normalization、preview、最多 64 字段、100000 行和
   1 GiB 扫描预算均失败关闭；
4. 本地对象 locator 限定固定 HTTPS 前缀与存储根，拒绝凭证、query、路径穿越和
   symlink 越界；查询前重新计算 Parquet byte size 与 SHA-256；
5. 普通 Snapshot 查询和 PIT 查询均限制 effective、known 与 ingested time；PIT
   进一步按不含 known/ingested 的 primary key 身份选择决策时点最新可知修订；
6. 结果去除 schema metadata、合并 Arrow chunks 后以 IPC stream 计算稳定 hash，
   `UnifiedDataQueryService` 使用同一固定 Release/Snapshot 生成签名 QueryReceipt；
7. `AuditedAssetExporter` 只导出公钥验签成功且版本、行数与结果 hash 一致的内存表，
   Arrow/Parquet artifact 与包含主体、原因、期限和回执证明的 manifest 均不可覆盖；
8. `AssetHealthProjector` 分别计算 contract、source、freshness、coverage、quality、
   release 与 pipeline 七个 facet，不用单一 ready 字段覆盖不同事实；
9. `ContextualFitnessEvaluator` 每次接收 purpose、scope、decision time 和 semantics；
   research 降级结果为 review，production 降级或错误通道为 blocked。
   `StrictProductionDataGate` 只接受 production、非降级且明确 allowed 的风险、
   绩效或交易评估；
10. 新实现不导入旧 DataHub 或旧查询 facade，不接受任意 SQL，也未接 HTTP、
    Worker/Celery、生产对象/导出存储或生产写入。

Alembic head 保持 `0110`。

### 10.1.15 G3 数据面里程碑门禁

G3 已通过聚合门禁并可以进入 G4：

1. 门禁精确对账 `0109..0110` 的四张数据面表、35 个 Repository 端口、阶段导出面、
   route/旧 Worker 隔离和未完成标记；
2. 无网络 fixture 以真实应用服务贯通 extract → raw → transform → check → canonical →
   snapshot → production release → bounded query，最终形成持久化签名 QueryReceipt；
3. 故障矩阵覆盖 Raw intent DB、Raw object store、Raw 状态/完成 DB、canonical
   Parquet/manifest store 与 DB、Snapshot manifest/DB、Release DB、QueryReceipt DB
   共 11 个 durable commit 边界；每个边界都确认实际触发 Worker 退出，再从持久状态
   恢复，且 RawObject、ExtractionEvent、CanonicalPartition、检查结果、Snapshot、
   Release 与 QueryReceipt 均精确一份；
4. 门禁修复 Raw replay 遗留 staging 的跨存储恢复缺口，并让 AssetMaterialization
   与 CanonicalPartition 统一冻结实际 Arrow schema hash，消除纵向流程的 schema
   身份分裂；
5. SQLite `head → 0108 → head`、宿主机和隔离 PostgreSQL/Redis 完整 API、全部数据
   平台与旧模块隔离测试、Ruff、strict mypy、Web lint/typecheck/Vitest/build、CLI、
   四环境 Compose 和 diff 检查均通过。

G3 仍未开放 HTTP、旧 Celery Worker、生产对象/导出存储或生产写入，也没有取得
`DM-59` 生产切换许可。

### 10.1.16 `DM-27` `cn_a_daily_bars` AssetDefinition

首个正式目标资产已于 2026-07-30 建立：

1. DataContract 使用 `instrument_id + trade_date` 主键和
   `trade_date/known_at/ingested_at` 三时态，统一为未复权 CNY Decimal 价格、股数和
   人民币成交额；
2. TuShare 与 AKShare MaterializationDefinition 分别冻结各自 wire schema、字段映射、
   资源政策和 transform code hash；TuShare 手/千元转换为股/元后与 AKShare 输出逐值
   相同的 canonical Arrow schema；
3. 两条物化都把 `cn_a_instruments` Snapshot 作为必填 lookup，按来源标识业务有效期、
   `known_at` 和 `ingested_at` 在 Run decision time 解析永久身份；可变 ticker 不生成
   `instrument_id`；
4. 非空、必填身份、唯一键、OHLC 一致性和请求范围覆盖检查均为可执行 evaluator，
   research/production QualityPolicy 冻结必备维度和不同门限；
5. 来源部署模板固定 TuShare primary、AKShare fallback/cross-check，禁止字段级混源，
   fallback 必须 degraded 且生成差异证据；默认 AutomationPolicy 使用 production
   market-calendar 收市后触发；
6. 新定义、transform 和 evaluator 不导入旧 DataHub、旧 provider、热表或兼容服务。

### 10.1.17 `DM-28` 日 K 隔离端到端与 frozen baseline 对账

正式日 K 已于 2026-07-30 通过隔离数据面验收：

1. 新增来源选择决策内核，要求执行结果与冻结 policy priority 完整一一对应；
   primary 成功优先，fallback 只在 primary 明确 failed 后生效并强制 degraded；
   cross-check 只比较 canonical output/schema/row count，不一致立即质量阻断；
2. fallback 与 cross-check 不可用证据形成确定性 decision hash，同一证据贯穿
   DataRun summary、DatasetSnapshot manifest、research AssetRelease fitness evidence
   与 QueryReceipt；production Release 继续拒绝 degraded Snapshot；
3. `DailyRangePartitionPlanner` 支持受控分区字段和 IANA 时区，正式日 K registry
   使用 Asia/Shanghai `trade_date`，range、incremental 与 replay 生成同一交易日分区；
4. 新增 DM-00B 日 K 离线对账器，把旧 source-centric symbol/provider、TuShare
   手/千元、缺失 ingested time 和旧 Decimal 精度显式投影为永久 UUID、股/CNY、
   UTC 三时态和正式 contract。投影规则不属于差异批准，最终 difference count 与
   approved difference count 均为零；
5. 相同逻辑 Run 重试不会重复来源请求，相同 Snapshot/Release 身份重放不会重复发布；
   replay 只消费冻结 RawObject，不访问来源；
6. 新决策与对账代码只依赖新数据平台。未增加兼容入口、HTTP、旧 Worker/Celery、
   生产对象存储或生产写入。

### 10.1.18 `DM-29` 资产与来源 HTTP API

资产与来源控制面已于 2026-07-30 接入：

1. `DataCatalogService` 在 application 层统一处理权限、allowed actions、过滤、筛选
   指纹绑定 keyset cursor、稳定错误和安全 DTO；
2. 开放资产列表/详情、契约、物化定义、Connector、Source 列表/创建/详情/更新、
   Stream 和健康探测目标路径；route 不导入 ORM、domain、infrastructure 或旧
   DataHub；
3. viewer/researcher/operator/trader/admin 具有显式权限矩阵；operator 可修改非敏感
   Source 配置和探活，只有 admin 可以创建 Source 或更新 credential binding；
4. vault reference 只作为 write-only 输入，Source 响应只返回
   `credential_configured`，Connector 只返回 credential field name；
5. 资产详情区分 lifecycle、无上下文 catalog health 和 contextual fitness；未提供
   release channel/scope 时 fitness 为 null；
6. 资产目录为一条批量查询，Connector/Stream 为两条批量查询；OpenAPI 只引用目标
   DTO，并同步生成 TypeScript 类型。

### 10.1.19 `DM-30A` 自动化与运行 API

AutomationPolicy 与 DataRun 控制面已于 2026-07-30 接入：

1. 开放政策创建、列表、详情、PATCH、立即触发，以及 Run 手工创建、列表、详情、
   取消和重跑；创建型 Run 命令返回 `202` 并要求 `Idempotency-Key`；
2. application 统一计算权限和 allowed actions；研究员只能取消或重跑本人创建的
   手工 Run，operator/admin 管理政策，trader/operator/admin 可管理 Run；
3. Run 列表使用服务端 keyset cursor，详情批量读取 TaskRun、RunPartition 与
   ExecutionAttempt，不返回 lease token 或其 hash；
4. 立即触发形成独立 firing identity，不推进 AutomationPolicy 正常调度游标；
5. 新增通用追加式 `ControlAuditEvent`、Repository/UoW 和 `0111` 迁移，政策与 Run
   写操作在业务事务内记录 actor、reason 和安全字段级变化，数据库拒绝 UPDATE/DELETE；
6. 错误响应使用稳定结构，权限、无效请求、状态/并发冲突与运行时不可用映射到
   `RunErrorCode` 语义，不引入旧 DataHub DTO、route 或兼容 facade。

### 10.1.20 `DM-30B` 质量、Snapshot 与 Release API

质量与发布控制面已于 2026-07-30 接入：

1. 开放 AssetCheckResult、QualityIssue、DatasetSnapshot、候选 FitnessEvaluation
   与 AssetRelease 的目标读取/处置/发布路径；列表使用服务端筛选、keyset cursor
   和批量 Repository；
2. AssetCheckResult 只读且保持数据库不可变；QualityIssue 处置使用 `lock_version`
   乐观锁，不改写关联结果。豁免仅 admin，且批准人不能是异常创建人；
3. Snapshot DTO 只公开 canonical manifest hash，不公开对象存储 URI；Release 继续
   以 generation+lock_version CAS 推进 Head，并把并发收敛为结构化 `409`；
4. FitnessEvaluation 支持 `release_id/release_generation` 同时为空的候选 Snapshot
   评估，按契约用途、范围、语义、质量和 degraded 事实由服务端确定；
5. production 发布仅允许 admin，要求固定 `publish_production` 确认和 15 分钟内的
   allowed FitnessEvaluation；服务端以原评估时点重新计算 hash，再通过
   `StrictProductionDataGate`，不接受客户端自报门禁结论；
6. route 只映射 application、目标 DTO 和稳定错误，不导入 ORM、domain、
   infrastructure、旧 DataHub 或兼容 facade。

### 10.1.21 `DM-30C` 查询、导出与 lineage API

数据访问面已于 2026-07-30 接入：

1. 新增 HTTP 无关 `DataAccessService`，开放固定版本的 bounded query、受审 export
   与 typed lineage graph；route 只映射认证、目标 DTO 和稳定错误；
2. query 只接受 typed Release/Snapshot selector、显式 scope、decision time、
   semantics、selected fields、row limit 与 scan budget，不接受 SQL、对象路径或
   客户端自报 consumer；认证主体和用途共同决定 QueryReceipt 持久化与权限；
3. JSON preview 默认 100 行、最大 1000 行和 256 MiB scan；正式 export 默认
   10000 行、64 MiB artifact、1 小时 TTL，分别受 100000 行、512 MiB、24 小时
   硬上限约束。两者都复用同一 Snapshot/PIT 查询内核并返回签名 QueryReceipt；
4. export 不接受客户端上传的数据或回执，服务端重新执行查询、验证回执签名及
   版本/行数/结果 hash，再不可变写入 Arrow/Parquet；响应仅包含 opaque
   `artifact_ref`、hash、大小和时效，不返回 object/manifest URI 或本地路径；
5. lineage 从已闭合 Snapshot/Run/OpenLineage/QueryReceipt 事实构造 typed
   nodes/edges；事件、回执与节点均有硬上限。上游图对 viewer 开放，下游消费者
   只对 operator/admin 开放；
6. 旧 DataHub 同名 `/data/lineage` route、查询函数和 DTO 已直接删除，没有兼容
   facade、双读或旧响应形状。

### 10.1.22 `DM-31` Python SDK 与 Agent 工具

Python 消费面已于 2026-07-30 接入：

1. 建立独立 `packages/wealth_quant_data` 薄包，提供 typed selector/query/fitness/run
   request、同步与异步 HTTP transport、资产资源接口、结构化错误和 DataRun 轮询；
2. Query/Export 返回 typed 版本投影并无损保留完整 QueryReceipt；Arrow IPC
   stream/file 使用与服务端一致的 canonical table hash 校验，artifact bytes
   独立核对制品 hash，篡改均失败关闭；
3. JSON preview 可转换为 Arrow、Pandas 和可选 Polars，但不使用 JSON 往返后的
   推断 schema 重算或替代服务端 result hash；
4. Agent 首批接口限制为资产列表/详情、contextual fitness、research preview、
   typed lineage、受确认 Run 创建和 Run 状态；preview 最多 100 行、16 字段、
   64 MiB scan，lineage 最多 200 节点且固定不含 consumer；
5. Agent Run 创建必须携带宿主签发的 opaque confirmation ID；构造时注入的 verifier
   核验 `action=create_asset_run` 且确认 reason 与请求 reason 一致，缺少 verifier
   或确认未登记时失败关闭；不提供 export、发布、waive、任意 SQL 或来源/质量写入
   工具；
6. SDK/Agent 只调用目标 OpenAPI，不导入 application/domain/infrastructure、ORM、
   DuckDB、provider 或旧 DataHub，不实现第二套来源选择、质量门或 point-in-time
   规则；SDK 路径/方法由 OpenAPI 契约测试核对，并纳入容器测试入口。

### 10.1.23 G4 日 K 隔离链路里程碑门禁

G4 已于 2026-07-30 通过聚合门禁并可以进入 G5：

1. 聚合验收以真实 FastAPI 应用、`DataAccessService`、
   `RepositorySnapshotResolver` 与 DuckDB 查询内核，分别承接正式
   `cn_a_daily_bars` 的 API、独立 Python SDK 和受限 Agent 消费；
2. 三种入口解析到同一 Snapshot/Release，并严格对账 QueryReceipt 的
   manifest/query/result hash、scope、semantics、fields 与 rows；独立消费事件保留
   各自 receipt ID、签名和时间，不破坏追加式审计；
3. 静态隔离门禁覆盖目标 route、composition、domain/application/infrastructure、
   Worker 与 SDK，确认新运行时不导入旧 DataHub 模块、旧数据表或旧服务；
4. 路由聚合验收确认旧 products/workspace route 仍未切换，而目标
   `/api/v1/data/*` 路径使用新 handler；
5. 宿主机和隔离 PostgreSQL/Redis 的 API+SDK 全量测试、Ruff、strict mypy、Web
   lint/typecheck/Vitest/build、OpenAPI、迁移、CLI 与四环境 Compose 均通过。

G4 仍未获得生产切换许可，也未接入生产对象存储、生产签名密钥、消息队列/Celery
或生产写入。下一阶段为 `DM-32` 前端生成类型、API client 与隔离工作区骨架。

### 10.1.24 G5 新数据工作台里程碑门禁

G5 已于 2026-07-30 完成：

1. 前端以目标 OpenAPI 生成类型、单一 `DataPlatformClient`、稳定 query keys 和
   Query Provider 建立隔离运行边界，不导入旧 data feature、client 或 type；
2. `/data/assets`、`/data/sources`、`/data/automations`、`/data/runs`、
   `/data/quality`、`/data/snapshots` 与 `/data/access` 覆盖七个目标工作区及资产、
   Source、AutomationPolicy、Run、QualityIssue、Snapshot 详情深链；
3. 页面直接消费服务端 lifecycle、health、fitness、allowed actions 和运行事实，
   不推导第二套状态机；secret、对象 URI、文件路径与任意 SQL 不进入界面或复制示例；
4. production 发布必须先获得 allowed Fitness，再填写原因并完成独立危险确认；
   Snapshot 完整性、Release channel/generation 与下游影响保持独立表达；
5. 现有生产工作台仅在 `/data/products` 和 `/data/legacy/*` 暂时隔离保留，新工作台
   没有兼容 facade、双读或旧 API fallback；这些旧页面将在 G8 一次性删除；
6. Chrome 桌面/窄屏、键盘、加载/空/错误/恢复和危险确认，以及 Web/API 自动化、
   构建、类型、OpenAPI 与静态隔离门禁均通过。

G5 仍未获得生产切换许可。下一阶段为 `DM-37` 证券身份资产。

### 10.2 HTTP API

目标资源：

| 方法与路径 | 用途 |
| --- | --- |
| `GET /api/v1/data/assets` | 分页、筛选数据资产 |
| `GET /api/v1/data/assets/{asset_key}` | 契约、健康、适用性和恢复动作 |
| `POST /api/v1/data/assets/{asset_key}/fitness-evaluations` | 按用途、范围、时点和口径评估适用性 |
| `GET /api/v1/data/assets/{asset_key}/contracts` | 数据契约版本 |
| `GET /api/v1/data/assets/{asset_key}/materialization-definitions` | 物化定义、输入和代码版本 |
| `GET /api/v1/data/assets/{asset_key}/materializations` | 历史物化事实、覆盖和检查结果 |
| `GET /api/v1/data/assets/{asset_key}/check-results` | 分页查询不可变资产检查结果 |
| `POST /api/v1/data/assets/{asset_key}/runs` | 创建手工物化 Run |
| `GET /api/v1/data/quality-issues`、`POST /api/v1/data/quality-issues/{id}/dispositions` | 查询并处置质量异常工作项 |
| `GET /api/v1/data/snapshots` | 分页查询 DatasetSnapshot |
| `GET /api/v1/data/releases` | 分页查询 AssetRelease |
| `POST /api/v1/data/snapshots/{id}/releases` | 以 Fitness 门禁发布 Snapshot |
| `GET /api/v1/data/source-connectors` | 查看可用 Connector 和配置 schema |
| `GET/POST/PATCH /api/v1/data/sources` | 管理 Source |
| `GET /api/v1/data/sources/{id}/streams` | 查看 Stream 和配额 |
| `POST /api/v1/data/sources/{id}/health-check` | 探活 |
| `GET/POST/PATCH /api/v1/data/automations` | 管理自动化政策 |
| `POST /api/v1/data/automations/{id}/runs` | 立即按政策触发 |
| `GET /api/v1/data/runs` | 服务端分页运行列表 |
| `GET /api/v1/data/runs/{id}` | 步骤、分区和错误 |
| `POST /api/v1/data/runs/{id}/cancel` | 取消未完成步骤 |
| `POST /api/v1/data/runs/{id}/retry` | 创建关联重跑 |
| `GET /api/v1/data/snapshots` | 快照目录 |
| `POST /api/v1/data/snapshots/{id}/releases` | 向用途通道追加 AssetRelease |
| `POST /api/v1/data/query` | 有界结构化查询 |
| `POST /api/v1/data/exports` | 创建受审导出任务 |
| `GET /api/v1/data/lineage` | typed 血缘和影响分析 |

查询请求示例：

```json
{
  "asset_key": "cn_a_daily_bars",
  "snapshot": {"channel": "research"},
  "as_of": "2026-07-28T09:15:00+08:00",
  "entities": {"instrument_ids": ["..."]},
  "range": {"start": "2025-01-01", "end": "2025-12-31"},
  "fields": ["instrument_id", "trade_date", "close"],
  "normalization": "raw",
  "limit": 10000,
  "format": "arrow"
}
```

响应必须包含：

- `snapshot_id`、`release_id/generation`、manifest hash；
- asset/contract/materialization definition 版本；
- 实际查询范围、行数和是否截断；
- 质量和降级信息；
- `query_hash`；
- JSON preview、Arrow stream 或 export job 引用。

资产摘要和详情必须区分：

- `lifecycle_status`：定义生命周期；
- `health`：七个 facet 及聚合健康；
- `default_fitness`：明确标注默认 purpose/scope/decision time 的工作台投影；
- `allowed_actions`：由后端根据状态和权限生成。

真实研究、风险或交易不得复用 `default_fitness`，必须创建带实际上下文的 FitnessEvaluation。

运行创建请求示例：

```json
{
  "selection_mode": "range",
  "run_target": "end_to_end",
  "scope": {
    "instrument_ids": ["..."],
    "start": "2025-01-01",
    "end": "2025-12-31"
  },
  "source_selection_policy_version": 3,
  "release_channel": "research",
  "reason": "补齐 2025 年研究行情"
}
```

服务端补充并冻结 `trigger_origin=manual`、实际 asset/contract/materialization/source 版本、请求人、优先级和幂等键；调用方不能直接提交 connector 私有参数。

### 10.3 Python SDK

在 `packages/wealth_quant_data/` 建立独立薄包，职责是：

- 身份认证和 API transport；
- typed request/response；
- Arrow IPC 下载和校验；
- 转换为 PyArrow、Polars 或 Pandas；
- 自动保留 `QueryReceipt`；
- 轮询异步运行和导出；
- 不在 SDK 内重写来源选择、质量门或 point-in-time 规则。

建议接口：

```python
from wealth_quant_data import DataClient, SnapshotSelector

client = DataClient(base_url="...", token="...")

asset = client.assets.get("cn_a_daily_bars")

result = client.query(
    asset="cn_a_daily_bars",
    snapshot=SnapshotSelector.channel("research"),
    instrument_ids=["..."],
    start="2025-01-01",
    end="2025-12-31",
    fields=["instrument_id", "trade_date", "close"],
    normalization="raw",
)

table = result.to_arrow()
frame = result.to_polars()
print(result.receipt.snapshot_id, result.receipt.manifest_sha256)
```

策略与 Agent 不得接受“只返回 DataFrame、不返回版本引用”的便捷函数。

### 10.4 Agent 访问

Agent 工具复用应用端口，首批只提供：

- `list_data_assets`
- `describe_data_asset`
- `evaluate_data_fitness`（必须提供 purpose、scope、decision time 和口径）
- `query_data_asset_preview`
- `get_data_lineage`
- `create_asset_run`（需要写权限确认）
- `get_data_run_status`

默认限制：

- 只读工具不能触发下载；
- preview 行数和字段有界；
- 不暴露 secret、raw payload、任意对象 key 或任意 SQL；
- 所有回答携带数据版本和时间口径；
- production 发布、waive 和大规模回补属于重要写操作。

### 10.5 前端消费

前端与 Python SDK 使用同一 OpenAPI schema。切换版本直接使用生成类型或领域友好投影，并删除重复手写类型；禁止 `data.ts` 与 `data-products.ts` 并存描述同一资源。

## 十一、前端信息架构

前端继续遵守[前端 UI 开发规范](../../../development/frontend-ui.md)，使用 shadcn/ui 和现有 `components/ui`。

### 11.1 一级工作区

| 路由 | 核心问题 | 主要动作 |
| --- | --- | --- |
| `/data` | 今天哪些数据阻断研究或交易 | 查看阻断、运行和恢复动作 |
| `/data/assets` | 有哪些数据资产，健康与适用性如何 | 筛选、查看、立即物化 |
| `/data/sources` | 数据来源是否健康、额度如何 | 配置、探活、停用 |
| `/data/automations` | 哪些自动化政策何时运行 | 新建、暂停、立即触发 |
| `/data/runs` | 下载和转换执行到了哪里 | 查看、取消、重跑 |
| `/data/quality` | 哪些质量问题阻断发布 | 查看证据、处置 |
| `/data/snapshots` | 哪些版本可复现和可发布 | 比较、发布、查看消费者 |

`/data/products`、`/data/product-workspace` 及其详情路由直接删除，不设置 308、alias 或兼容页面。

### 11.2 资产详情

`/data/assets/[assetKey]` 使用同一路由内的 tabs：

1. **概览**：lifecycle、分面 health、带上下文 fitness、最新 release、下一步动作；
2. **契约**：schema、主键、三时态、频率、口径、版本兼容；
3. **物化**：不同 MaterializationDefinition、输入 SourceStream/上游资产、转换版本；
4. **自动化**：立即、单次、cron、interval、交易日历和依赖触发；
5. **运行**：按 asset 过滤的 Run；
6. **质量**：规则、最近结果、开放问题；
7. **版本**：Snapshot、Release、manifest、差异；
8. **使用**：API/Python 示例、授权、下游消费者和影响分析。

物化 tab 提供定义版本查看、dry-run、样本对比、激活和来源选择政策管理；不提供任意 Python 编辑器。复杂转换修改必须经过仓库代码评审、测试和部署。

### 11.3 数据源详情

`/data/sources/[sourceId]` 展示：

- 非敏感 Source 配置和凭证是否已配置；
- Stream 能力、许可、分页和限额；
- 健康历史、延迟、错误和熔断；
- 依赖该 SourceStream 的资产和物化定义；
- 最近运行和配额使用；
- 保存配置、测试 Source、停用 Source。

前端不得回显 token。凭证更新使用单独字段并显示“已配置/未配置/待轮换”。

### 11.4 运行详情

运行详情使用时间线和分区表：

- 触发来源、asset/contract/materialization/source/policy 的冻结版本；
- 自动化、提取、raw、转换、检查、发布任务；
- 分区状态、游标、行数、字节数、重试；
- 结构化错误和建议恢复动作；
- raw -> canonical -> Snapshot -> consumer 血缘；
- 取消、重跑和按失败分区重跑。

前端不自行把 Run、TaskRun、ExecutionAttempt 和检查结果合并为新状态机；后端返回 `RunStatusRead` 和允许动作。

### 11.5 页面数据策略

- 每个工作区独立 server-side pagination 和 URL 筛选。
- 首屏只加载摘要，不一次返回所有资产、运行、Snapshot 和 Release。
- 详情 tabs 按需请求。
- mutation 成功后只失效相关 query key。
- 大型 schema、manifest、血缘和日志使用折叠/弹层按需加载。
- 所有空态提供真实恢复动作。

### 11.6 易用性准则

采用渐进披露，而不是把完整平台模型一次暴露给所有用户：

| 层级 | 默认可见内容 | 典型用户 |
| --- | --- | --- |
| 基础 | 数据来源、资产、立即物化、常用自动化、运行结果、可用快照 | 研究者、策略开发者 |
| 运维 | SourceStream、物化定义、分区、检查证据、来源选择、配额、watermark | data operator |
| 开发 | definition hash、代码引用、schema diff、fixture、dry-run 对账 | 数据平台开发者 |

交互要求：

- 首次配置数据来源使用向导：选择 Connector -> 配置 Source -> 测试 -> 发现 Stream -> 推荐可物化资产。
- 创建自动化政策优先提供“交易日收盘后”“每日固定时间”“每周”“只执行一次”等模板，再允许高级表达式。
- 创建回补前显示日期、实体数、预计分区、调用量、对象大小和 release 目标。
- 对危险或昂贵操作提供 dry-run；对 production 发布展示质量、覆盖和下游影响。
- 每个错误返回结构化原因、是否自动重试和唯一主恢复动作。
- 资产“使用”tab 根据当前 Snapshot 生成可复制的 curl 和 Python SDK 示例，并自动带上显式口径。
- 默认隐藏 connector 私有参数、对象 key、manifest 内部结构和 Worker 队列细节。
- 同一动作在 Web、API 和 SDK 使用相同命令名、状态和错误码。

## 十二、目标代码结构

```text
apps/api/app/
  domain/data/
    assets.py
    contracts.py
    sources.py
    materializations.py
    automations.py
    runs.py
    snapshots.py
    quality.py
    queries.py

  application/data/
    commands/
      create_run.py
      manage_source.py
      manage_automation.py
      publish_asset_release.py
      resolve_quality_issue.py
    queries/
      catalog.py
      source_workspace.py
      run_workspace.py
      snapshot_query.py
      lineage.py
    projections/
      overview.py
      fitness.py

  infrastructure/data/
    repositories/
    object_store/
    parquet/
    duckdb/
    secrets/
    connectors/
      tushare/
      akshare/
      http_file/
    materializations/
      cn_a_daily_bars/
      cn_a_adj_factors/
      cn_a_corporate_actions/

  workers/data/
    tasks.py
    scheduler.py
    task_runner.py
    recovery.py

packages/wealth_quant_data/
  pyproject.toml
  src/wealth_quant_data/
    client.py
    models.py
    query.py
    results.py
```

拆分规则：

- 每个资产目录只实现 MaterializationDefinition 和专属 AssetCheck，不复制任务控制。
- SourceConnector 只实现 Stream 请求和 raw envelope。
- `task_runner` 通过 registry 查找 MaterializationDefinition，不使用按 asset key 递增的 `if/elif`。
- repository 负责 ORM，domain 和 materialization 不导入 model。
- 新结构不得导入 `application/data_products.py`；所需行为在新端口重新实现，并在切换提交中删除该文件。
- catalog 由 typed definition 编译；前端文案只在 read model 层补充，不进入 SourceConnector。

### 12.1 定义即代码，运行配置入库

采用 Dagster/dbt 类似的 code-first 资产定义模式：

- `SourceConnector`、`StreamDefinition`、`DataAsset`、`DataContract`、`MaterializationDefinition` 和内置 `AssetCheckDefinition` 在仓库中使用 typed Python 定义；
- CI 执行 definition compile，检查 code 唯一性、依赖 DAG、schema compatibility、引用完整性和 hash；
- 应用启动或显式 catalog deploy 把编译后的不可变 revision 登记到 PostgreSQL；
- 数据库保存已部署定义、激活状态和历史 hash，但不成为任意 Python/SQL 的编辑器；
- Source、SourceStream、secret 引用、AutomationPolicy、来源选择政策激活、Run 和 AssetRelease 属于运行配置与事实，保存在数据库并写审计。

这样可以同时获得：

- Git review、测试、回滚和环境一致性；
- UI 管理 Source、AutomationPolicy 和激活状态的易用性；
- 历史运行能解析当时定义；
- 不把数据库变成不可审查的动态代码平台。

若未来提供低代码映射，只允许表达受控的字段选择、重命名、类型转换、过滤和 lookup；编译后仍生成 definition hash，并通过相同 dry-run 和发布门禁。

### 12.2 内核与插件边界

平台内核负责：

- 定义注册与版本兼容；
- 命令、自动化、事务、outbox 和幂等；
- task/partition/checkpoint/retry；
- raw/canonical/Snapshot/Release 存储协议；
- 通用契约检查和质量框架；
- query/fitness/lineage/audit/RBAC；
- API、SDK 和 UI read model。

插件只负责：

- SourceConnector：把受控请求转换为 `RawEnvelope`；
- MaterializationDefinition：把冻结 raw/上游 Snapshot 转换为 Arrow batch；
- 资产专属 AssetCheck evaluator；
- 极少数 AssetKind-specific partition planner 或 query adapter。

禁止每个资产自行建立：

- Celery task、状态机或任务表；
- 对象存储命名规则；
- Snapshot/Release 逻辑；
- API route 和 SDK 方法；
- secret、重试、watermark 或 fitness 规则。

### 12.3 开发者黄金路径

#### 为现有 Connector 增加 Stream

1. 添加 StreamDefinition 和请求/响应 fixture。
2. 实现 connector 方法并输出 `RawEnvelope`。
3. 通过分页、限额、空响应、schema drift 和脱敏契约测试。
4. 部署 catalog revision。

不需要修改 DataAsset、执行内核、Snapshot 或 UI route。

#### 为现有资产增加新来源

1. 复用或新增 SourceStream。
2. 添加该来源的 `MaterializationDefinition`。
3. 证明输出满足既有 `DataContract`。
4. 用相同样本与主 definition 做 canonical diff。
5. 发布新 `SourceSelectionPolicy`，先作为 cross-check，再按验收结果提升为 fallback/primary。

不创建第二个资产，也不让 source 字段进入公共契约。

#### 增加新的源资产

1. 选择 AssetKind，定义 asset/contract/schema/entity/time/partition。
2. 定义一个或多个 ingestion materialization 和输入 SourceStream。
3. 定义 contract constraints、AssetCheck 和用途门禁。
4. dry-run 后执行小范围 backfill。
5. 发布 research，完成消费者验收后再发布 production。
6. 如需自动更新，只新增 `AutomationPolicy`。

#### 增加派生资产

1. 定义 `derived` AssetKind 和输出契约。
2. 只引用已发布的上游 Snapshot，不调用 SourceConnector。
3. 明确 point-in-time join、窗口、缺失和计算代码版本。
4. 通过上游版本变更影响分析、确定性和未来数据泄漏测试。

#### 增加自动化政策

只创建或修订 `AutomationPolicy`：选择 asset、`selection_mode`、`run_target`、触发条件、来源选择政策、重叠策略和 release channel。不得新增 beat entry 或专用 task。

### 12.4 配置还是代码

| 变化 | 管理方式 |
| --- | --- |
| 凭证、base URL、Source 启停 | UI/API 运行配置 |
| Stream 额度和 Source 级覆盖 | UI/API 受控配置 |
| 自动化时间、范围、优先级、重叠策略 | `AutomationPolicy` |
| primary/fallback/cross-check 激活顺序 | 版本化 `SourceSelectionPolicy` |
| 受 schema 限制的 materialization 参数 | UI/API + 新 policy revision |
| 资产 schema、主键、时间语义、单位 | 代码评审 + 新 DataContract 版本 |
| transform、identity 解析、专属 AssetCheck evaluator | 代码评审 + 新 definition/check 版本 |
| research/production 发布 | 有权限的 UI/API mutation |
| 任意 Python/SQL/import path | 不允许通过 UI 配置 |

## 十三、安全、权限与治理

### 13.1 角色

| 能力 | viewer/researcher | operator | trader | admin |
| --- | --- | --- | --- | --- |
| 查看目录和 research 数据 | 是 | 是 | 是 | 是 |
| 创建有界手工物化 | 可按政策 | 是 | 是 | 是 |
| 管理自动化政策 | 否 | 是 | 可查看 | 是 |
| 配置 source 非敏感字段 | 否 | 是 | 否 | 是 |
| 更新凭证 | 否 | 受限 | 否 | 是 |
| 发布 research | 否 | 是 | 是 | 是 |
| 发布 production | 否 | 否 | 是 | 是 |
| waive 阻断质量 | 否 | 受限 | 受限 | 是 |
| 删除未引用对象 | 否 | 否 | 否 | 受审管理员任务 |

### 13.2 Secret

- secret 值只进入 vault 或现有加密凭证设施；
- 数据库保存 `credential_ref` 和轮换元数据；
- API 写入后不返回明文；
- Worker 按最小权限临时解析；
- materialization 和 sandbox 永远不接触 source secret；
- 日志、错误、raw request summary 和 manifest 统一脱敏。

### 13.3 外部输入

- HTTP 文件抓取继续使用 HTTPS 主机白名单、DNS/重定向/大小/类型限制；
- CSV/JSON/Parquet 导入先写隔离区并校验；
- 文档解析使用无 secret 的受限子进程；
- transform registry 只允许随应用发布的受信代码；
- 对象导出使用短期签名 URL 和审计，不暴露 bucket 凭证。

## 十四、可观测性与运维

### 14.1 指标

至少新增：

- `data_plan_fire_delay_seconds`
- `data_run_duration_seconds{asset,selection_mode,status}`
- `data_partition_count{status}`
- `data_source_request_total{source,stream,result}`
- `data_source_request_latency_seconds`
- `data_source_quota_remaining`
- `data_raw_bytes_total`
- `data_transform_rows_total`
- `data_quality_check_total{check,status,severity}`
- `data_release_lag_seconds{asset,channel}`
- `data_asset_freshness_seconds{asset}`
- `data_snapshot_query_duration_seconds`
- `data_snapshot_query_rows`
- `data_projection_drift_total`

标签不得包含 symbol、用户 ID、run ID 或其它高基数值。

### 14.2 日志和追踪

所有日志包含：

- `run_id`、`task_run_id`、`execution_attempt_id`；
- `asset_key`、`materialization_key`；
- `source_id`、`stream_key`；
- `partition_key_hash`；
- `task_key`、`attempt_number`；
- 结构化 `error_code`。

日志不记录完整 raw、secret 或无界 source 响应。

### 14.3 告警

- production 数据超 SLA；
- enabled AutomationPolicy 连续未触发；
- Source 认证/权限失败；
- schema fingerprint 变化；
- 质量阻断；
- outbox 长时间未发布；
- Worker heartbeat 丢失；
- 对象存储/数据库 hash 对账失败；
- watermark 长时间不推进；
- release channel 并发冲突。

## 十五、分阶段迁移方案

这些 Phase 是开发与验收里程碑，不代表新旧系统在生产运行时共存。新系统在隔离 schema、隔离对象前缀和隔离路由集下建设；正式上线只发生一次原子切换。

### Phase 0：冻结旧系统与建立清除清单

交付：

- 确认本文和稳定架构文档；
- 冻结旧数据模块，除阻断性缺陷外不再增加功能；
- 建立旧 route、service、model、table、task、schedule、前端页面和消费者的完整删除清单；
- 为当前数据冻结 manifest、查询样本、golden hash、数据量、质量结果和业务准入结果；
- 盘点所有直接读取热表、`DataItemRecord`、旧 DTO 或旧 provider adapter 的消费者；
- 定义维护窗口、切换负责人、go/no-go 条件和整体回滚 runbook；
- 建立架构测试，禁止任何新模块导入旧模块。

退出标准：

- 每个旧对象都有唯一处置：离线迁移、审计归档或删除；
- 所有消费者均有新接口替换方案；
- 没有“暂时保留兼容”的未决项。

### Phase 1：建立完全独立的新内核

交付：

- 新建 `domain/data`、`application/data`、`infrastructure/data` 和 `workers/data` 边界；
- 新建目标表、目标 ORM、repository、对象存储前缀和 canonical 路径；
- 建立 `AssetDefinition` 编译、schema compatibility、依赖 DAG 和 definition hash 检查；
- 建立 Run、TaskRun、ExecutionAttempt、outbox、partition、checkpoint、Snapshot、AssetRelease 和 QueryReceipt 内核；
- 使用 fixture 和合成数据完成首个端到端测试，不读取任何旧表。

退出标准：

- 新内核的依赖图不包含旧 data package；
- 新数据库可从空库独立启动；
- 新执行内核可在隔离环境独立完成 extract、materialize、check、snapshot、release 和 query。

### Phase 2：资产、来源、物化与检查定义

交付：

- 建立 `SourceConnector`、Source、StreamDefinition 和 SourceStream；
- 用全新 DataAsset、DataContract、MaterializationDefinition 和 QualityPolicy 定义首批资产；
- 将 token 移出普通 JSON config；
- health、quota 和 capability 按 Source/SourceStream 记录；
- 重新实现受控 connector、materialization 和 asset-check registry；
- 定义 `/data/assets`、`/data/sources` 和 fitness read model。

退出标准：

- 支持同一 SourceConnector 的两个 Source；
- Run 冻结 source ID；
- API 和日志无法回读明文凭证；
- 任一 asset key 只有一个 active contract、来源选择和质量政策真相；
- 全部定义可从空库部署，不需要 `BUILTIN_PRODUCTS` 或旧 catalog。

### Phase 3：自动化、执行与查询服务

交付：

- 实现通用 partition planner、task runner、checkpoint、错误分类和资源策略；
- 建立 AutomationPolicy、revision、firing、watermark、配额和熔断；
- beat 仅保留通用自动化评估器；
- 完成 HTTP、内部查询端口、Arrow、bounded query 和 fitness evaluator；
- 增加多 raw 输入和上游 Snapshot 输入测试。

退出标准：

- 新增同类资产不修改中央 `if/elif`；
- replay 完全使用冻结 raw；
- materialization 不导入 ORM、connector SDK 或旧模块；
- 相同输入和代码生成相同 canonical/Snapshot hash。
- 新增 AutomationPolicy 不修改 Celery 配置。

### Phase 4：在隔离环境重建全部目标资产

推荐顺序：

1. 日 K、交易日历、停复牌、复权因子、公司行动；
2. 证券身份和市场主数据；
3. 财务指标和财务三表；
4. FX、利率和宏观；
5. 指数、行业和 ETF；
6. 新闻、公告和文档；
7. 资金流、龙虎榜、大宗交易、情绪、因子和派生数据。

每项执行：

- 重新定义 DataContract、MaterializationDefinition、SourceSelectionPolicy 和 QualityPolicy；
- 在隔离环境从 Source 或冻结 raw fixture 重新物化；
- 与 Phase 0 的离线基线比较 schema、行数、主键、三时态、canonical hash、质量和业务查询；
- 建立 research/production AssetRelease 和完整消费者用例 fixture；
- 记录差异并由领域 owner 明确接受或阻断。

退出标准：

- 所有计划上线的资产均能由新系统独立生成；
- production gate 结果与冻结基线一致或更严格；
- 不存在依靠旧热表或旧 query helper 才能完成的测试。

### Phase 5：编写一次性离线数据迁移器

交付：

- 为必须保留的目录、策略、raw、时态事实、Snapshot 引用和审计证据编写离线 ETL；
- 每个迁移器具有输入版本、输出版本、checkpoint、幂等键、计数、hash 和审计报告；
- `DataRawSnapshot.payload` 先迁移到对象存储并校验内容 hash；
- `DataItemRecord` 按 AssetKind 转换为明确 schema，不原样复制通用 JSON；
- 不需要继续使用的缓存、派生投影和运行中间状态不迁移，由新系统重建。

退出标准：

- 在生产数据脱敏副本上可重复执行且结果 hash 稳定；
- 每类旧记录都有迁移、归档或删除计数；
- 迁移器不被应用包导入，不提供常驻服务接口。

### Phase 6：一次性切换所有消费者和界面

交付：

- 完成 canonical control/query API 和 `wealth_quant_data` SDK；
- 研究、回测、风险、绩效、再平衡、订单、Python sandbox 和 Agent 全部改用新端口；
- OpenAPI 生成 TypeScript/Python typed models；
- 建立全新数据工作区，只使用 `/data/assets` 等目标 route；
- 新增 automations、materializations 和 SourceStream 视图；
- 删除前端 `DataProductCenter`、旧 `DataCenter` 分支、`data-products.ts` 和重复 types；
- 删除旧 route 的客户端调用，不提供 redirect 或 fallback。

退出标准：

- 全仓调用图中没有消费者指向旧数据模块；
- 同一查询通过内部端口、HTTP、SDK 和 Agent 得到相同 query hash；
- 前端只维护一套 health/fitness/action；
- Chrome 覆盖成功、空、加载、错误、恢复、权限和小屏状态；
- 构建产物不包含旧 route、旧页面和旧客户端模块。

### Phase 7：完整切换演练

在 staging 使用生产规模副本演练：

1. 停止旧 Scheduler、API 写入和 Worker；
2. 冻结数据库 LSN/时间点和对象存储清单；
3. 运行离线迁移器并生成审计报告；
4. 运行新系统完整 smoke、质量门、业务准入和性能测试；
5. 验证旧 route 返回 `404/410`，而不是重定向或兼容响应；
6. 扫描代码、依赖图、OpenAPI、Celery registry 和前端 bundle，确认旧模块为零；
7. 演练整体回滚：恢复旧数据库备份和旧部署制品，不让新代码读取旧表。

退出标准：

- 两次完整演练结果一致；
- 维护窗口、迁移时长和恢复时长满足预算；
- 所有 go/no-go 检查自动化并由负责人签字。

### Phase 8：生产停机、迁移和原子切换

切换顺序：

1. 宣布维护并阻断所有数据写命令；
2. 停止旧 Scheduler、Worker 和旧 API 部署；
3. 创建数据库、对象存储和配置的恢复点；
4. 运行已验收的离线迁移器；
5. 部署只包含新架构的应用、Worker、Scheduler 和前端；
6. 执行 catalog compile、Source 探活、Snapshot/AssetRelease、关键查询和 production gate smoke；
7. 满足 go 条件后恢复流量，否则整体回滚旧制品和备份。

切换期间禁止：

- 新旧 Worker 同时消费数据任务；
- 新旧系统双写；
- 新 API fallback 到旧表；
- 保留旧 route 重定向；
- 手工跳过 hash、计数或质量失败。

### Phase 9：强制删除旧代代码和生产对象

以下内容不是“删除候选”，而是完成重构的强制删除项：

- `DataProductSpec`、`DataJob`、`DataRawSnapshot`、`DataSourceSelection`、旧 `DataItemRecord` 运行路径；
- `BUILTIN_PRODUCTS`、`STOCK_RESEARCH_DATA_ITEM_SPECS`、`DATA_DIMENSION_CATALOG` 及重复 static catalog；
- `DataItemAdapterSpec` 和旧 provider/normalizer registry；
- `application/data_products.py`、旧 DataHub command/query service 和 bootstrap 分支；
- `/data/items`、`/data/products`、`/data/product-workspace`、`/data/jobs/run` 及全部旧 DTO；
- `DataProductCenter`、旧 `DataCenter` 分支、`data-products.ts` 和重复前端类型；
- 硬编码业务 beat schedule、旧 Celery task 名和旧队列；
- 旧表、旧索引、旧外键、旧数据库视图和旧环境变量；
- Phase 5 一次性迁移脚本及其临时凭证。

清除证明：

- `rg`/AST import 扫描找不到旧符号、旧路径和旧 task；
- OpenAPI、Celery task registry、前端 route manifest 与 bundle 不包含旧入口；
- 空库 migration 只创建新表，升级后的生产库不存在旧表；
- 依赖测试禁止重新引入旧模块；
- 运维手册、环境模板和监控不再引用旧指标；
- 旧数据仅存在于受控备份或审计归档，不在生产数据库形成可读取兼容层。

## 十六、数据库迁移策略

采用 `copy -> validate -> stop -> import -> switch -> drop`，不采用 expand-migrate-contract、dual read 或 dual write：

1. **Copy**：从生产恢复点生成隔离副本，新表和新对象前缀不暴露给旧应用。
2. **Validate**：离线迁移并比较记录数、业务主键、时间语义、hash、质量和关键查询。
3. **Stop**：维护窗口内停止旧写入和全部旧 Worker，形成最终一致性边界。
4. **Import**：对最终增量重新执行幂等离线迁移。
5. **Switch**：部署只包含新代码的版本并一次性切换全部流量。
6. **Drop**：验证成功后从生产 schema 删除旧表、视图、函数和权限；恢复能力只保留在外部备份。

注意：

- 必须保留的历史 Snapshot、AssetRelease 和 consumer 证据应转换为新 ID 并保存 `legacy_external_id` 审计字段；新运行时不得按旧 ORM 主键查询旧表。
- `DataRawSnapshot` payload 迁移到对象存储时先写对象、校验 hash，再写映射；不能先清空数据库。
- 大表导入使用有界批次和 checkpoint，不在 Alembic DDL 事务中执行长时间对象上传。
- 一次性迁移程序独立打包、只在维护任务中执行，完成后从仓库和部署制品删除。
- 回滚是整个发布单元回滚：停止新版本、恢复旧备份、重新部署旧制品；禁止在新代码中保留旧表读取分支。

## 十七、测试与验证

### 17.1 契约测试

- 每个 active DataContract 可编译为 Arrow/Pydantic/OpenAPI；
- MaterializationDefinition 输出 schema 与 DataContract 完全匹配；
- SourceStream fixture 变化能检测 schema drift；
- schema compatibility 分类正确；
- source 字段不会泄漏到公共 DTO。

### 17.2 执行内核测试

- 立即、once、cron、interval 和 market calendar 产生相同执行链；
- outbox 重发不重复创建运行；
- raw 保存后 transform 失败仍可 replay；
- Worker 在分页中断后从 checkpoint 恢复；
- quota 不足进入等待而非忙重试；
- 取消不删除已提交证据；
- release 冲突失败关闭；
- watermark 只在 release 后推进。

### 17.3 数据正确性测试

- 主键、schema、三时态和永久身份；
- 同输入确定性 hash；
- fallback 和跨源差异；
- 空数据、部分响应、无权限和上游故障分类；
- point-in-time 不读取未来修订；
- 新 Snapshot 查询与切换前冻结 golden dataset/hash 一致；
- derived asset 冻结全部上游 Snapshot。

### 17.4 API/SDK/Agent 契约测试

- OpenAPI 只包含目标资源，旧路径和旧 schema 必须缺席；
- JSON、Arrow、Polars/Pandas 行数和类型一致；
- 所有结果包含 QueryReceipt；
- 行数、字段、对象大小和超时上限；
- RBAC、secret 脱敏和审计；
- Agent preview 不能触发无界查询或写操作。

### 17.5 前端测试

- asset/source/automation/run/quality/snapshot 的成功、空、加载和错误态；
- AutomationPolicy 创建、暂停、立即触发；
- 运行取消、重跑和质量阻断恢复；
- source 凭证不回显；
- URL 筛选、分页和详情 tabs；
- 键盘、焦点、label、禁用态和响应式布局；
- 按[测试指南](../../../development/testing.md)使用 Chrome 完成图形化验证。

### 17.6 故障注入

- source 429、401、500、超时和 schema 变化；
- Redis/Celery 短时不可用；
- Worker 在 raw commit 前后退出；
- 对象存储写成功但数据库提交失败；
- Parquet hash 不匹配；
- PostgreSQL 主从切换或事务重试；
- 同一 AutomationPolicy 多 Scheduler 竞争；
- production 发布时并发换代。

## 十八、验收指标

### 18.1 架构验收

- 一个 asset key 只有一份 active 业务契约。
- 新增 Source 不修改资产契约。
- 新增某资产的 MaterializationDefinition 不修改通用执行内核。
- 新增 AutomationPolicy 不修改 Celery 配置代码。
- 任何业务消费者都不直接导入 connector SDK、SQLAlchemy data model 或 DuckDB SQL。
- 新 data package 对旧 data package 的静态和运行时依赖数为零。

### 18.2 正确性验收

- 相同 asset/contract/materialization/input/scope 生成相同 canonical 和 Snapshot hash。
- 任一消费结果能追溯到 DataContract、MaterializationDefinition、raw/upstream input、Snapshot、AssetRelease 和 QueryReceipt。
- point-in-time 查询零未来数据泄漏。
- quality blocked 分区零 production 发布。
- 新系统结果与切换前冻结基线的已批准差异为零。

### 18.3 运行验收

- 创建手工物化命令在有界时间内返回 `202`。
- AutomationPolicy 在目标时间容忍窗口内创建 Run，且不重复。
- Worker 异常恢复不重复 source 请求或发布。
- watermark、配额、checkpoint 和重试在 UI 可解释。
- source schema 变化在错误写入 canonical 前被阻断。

### 18.4 体验验收

- 用户能从资产详情完成：选择来源、创建自动化、立即物化、查看定义、处理质量、发布和复制 Python 示例。
- Source 详情能回答：是否可用、有哪些 Stream、哪些资产依赖、额度是否足够。
- 运行详情能回答：正在做什么、卡在哪里、会不会自动恢复、下一步能做什么。
- 前端、Agent 和 Python 对相同 Snapshot 的口径描述一致。

### 18.5 清理验收

- `DataProductSpec`、`DataJob`、`DataRawSnapshot`、`DataSourceSelection` 和旧 `DataItemRecord` 运行代码、表及权限全部删除。
- `/data/items`、`/data/products`、`/data/product-workspace` 和 `/data/jobs/run` 不存在于 OpenAPI、route registry 或前端；请求返回标准不存在响应，不返回迁移提示。
- `BUILTIN_PRODUCTS`、旧 catalog、`DataItemAdapterSpec`、`application/data_products.py` 和旧 Celery task 全部删除。
- 新系统不存在面向旧系统的 fallback、dual-read、dual-write、legacy mode 或兼容 facade；SourceSelectionPolicy 中的 source fallback 不受此限制。
- PostgreSQL 不保存大型 raw JSON，生产 schema 不存在旧表和旧视图。
- 一次性迁移脚本、临时凭证和临时对象前缀已删除。

## 十九、风险和控制

| 风险 | 控制 |
| --- | --- |
| 过度抽象导致首个切片迟迟不能运行 | 每个基础抽象必须由 `cn_a_daily_bars` 纵向切片验证 |
| 动态 materialization 变成任意代码执行平台 | definition 只引用随应用发布的 allowlist registry |
| 迁移改变历史结果 | 切换前冻结 golden dataset/hash，隔离环境离线对账，未批准差异阻断上线 |
| 数据源凭证迁移泄漏 | vault 引用、双人复核、日志扫描和轮换 |
| 自动化重复触发 | firing key、事务锁、outbox 和幂等键 |
| 多源自动补洞掩盖质量问题 | 默认禁止静默混源，fallback/degraded 显式发布 |
| 表模型过多增加运维复杂度 | PostgreSQL 只保存控制面元数据；正文仍在对象存储/Parquet |
| SDK 形成第二套业务规则 | SDK 保持薄封装，服务端解析 release channel、点时和质量 |
| 前端重写范围过大 | 在隔离分支完成完整新工作区，以端到端场景控制切换风险 |
| 原子切换失败 | 维护窗口、两次全量演练、恢复点和旧部署制品整体回滚 |
| 旧代码重新渗入 | 架构依赖测试、旧符号 denylist、OpenAPI/route/task/bundle 负向扫描 |

## 二十、首批开发任务拆解

建议按以下可独立开发、但只随最终切换版本一起上线的切片开始：

1. 建立 `domain/data` 值对象和 `AssetDefinition`，为当前五项写契约测试。
2. 直接建立新 `data_assets`、`data_contracts` 表和编译目录，不读取 `BUILTIN_PRODUCTS`。
3. 建立 materialization protocol 和 registry，重新实现日 K 的 Arrow schema、转换和 AssetCheck。
4. 建立 Source/SourceStream repository，并让日 K Run 冻结 source ID。
5. 建立通用 run partition 和 checkpoint，但先只用于日 K。
6. 建立 AutomationPolicy 和 evaluator，在隔离环境复刻一个业务自动化。
7. 新建 `/data/assets/[assetKey]` 聚合 read model 和全新页面，不连接旧 products/items 页面。
8. 新建 SDK 最小版本，只支持 describe + bounded query + QueryReceipt。
9. 使用冻结 raw 和 golden dataset 完成日 K 离线 hash 对账及消费者回归。
10. 按五个已验证资产的顺序复制模式。
11. 建立旧符号 denylist 和删除清单测试，确保切换提交同时删除旧代码。

每个任务合并前都必须写明：

- 目标事实所有者和必须删除的旧所有者；
- 离线 copy/validate/import/switch/drop 步骤；
- 如何证明没有面向旧系统的双读、双写或 fallback；
- 整体部署与备份回滚方式；
- 定向测试；
- 同一切换提交中删除的旧路径和负向验证。
