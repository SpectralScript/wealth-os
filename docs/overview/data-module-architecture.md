# 数据模块架构与用例

类型：稳定设计
状态：维护中
最后核验：2026-07-25
权威范围：数据模块目标架构、数据产品契约、事实与存储边界、前后端职责、核心用例和迁移原则

> 本文描述数据模块的长期目标和必须保持的边界，不表示全部对象和页面已经落地。当前完成度见[当前状态](../project/status.md)，实施优先级见[路线图](../project/roadmap.md)，运行步骤见 [DataHub 运行手册](../operations/datahub.md)。

## 当前落地边界

截至 2026-07-25，`cn_a_daily_bars`、`cn_a_trade_calendar`、`cn_a_trading_statuses`、`cn_a_adj_factors` 和 `cn_a_corporate_actions` 五条数据产品切片已落地：

- PostgreSQL 已保存 `DataProductSpec`、`SourcePolicyVersion`、`PipelineRun`、步骤、分区、质量结果、`DatasetSnapshot`、`DatasetRelease` 和 transactional outbox 元数据。
- API 创建命令只提交 `JobRun + PipelineRun + outbox` 并返回 `202`；Data Scheduler 发布 outbox，Data Worker 执行物化。
- `incremental` / `backfill` 由 Worker 调用受控 raw adapter。日 K 和复权因子支持 TuShare/AKShare，交易日历、停复牌和公司行动使用 TuShare；原始响应先以 JSON 写入对象存储并登记 `DataRawObject`，再标准化、校验、更新兼容热投影并写入 canonical Parquet。标准化失败时已提交的 raw 仍保留。
- `replay` 显式引用既有 `DataRawObject`，不重新请求 provider；`CanonicalPartitionInput`、manifest 和血缘查询固定 raw、canonical 分区、Snapshot 与 Release 的关联。
- `snapshot` 模式支持从对应兼容热投影冻结指定范围；所有模式都写入 Zstandard Parquet、SHA-256 分区证据和 JSON manifest。日 K 检查非空、主键唯一与 OHLC 一致性；交易日历检查日期覆盖与唯一性；停复牌检查允许状态、点时唯一性和逐证券当日基线；复权因子检查正数、来源版本唯一和永久证券身份；公司行动检查来源事件修订、点时时间和永久身份。公司行动属于稀疏事件产品，完整 Raw 响应可以发布零事件区间，覆盖范围取请求边界而不是事件最早/最晚日期。只有质量门通过才追加 Snapshot 和 `research` / `production` Release 代次。
- `SnapshotQueryPort` 已使用 DuckDB 对本地 Parquet 执行证券、日期和行数条件下推；非本地对象先受下载大小与 hash 约束，再注册 Arrow table 查询。`ProductionDataGate` 只接受覆盖指定日期且质量通过的最新 `production` Release。
- API 已提供产品工作区、产品详情、运行、血缘、Snapshot、Release、生产门禁和有界条件查询；前端已提供产品、来源、Pipeline 运行、质量及 Snapshot 工作区，并可创建获取 Pipeline 和查看输入输出血缘。`/data/items` 保留兼容入口。
- 旧 `POST /api/v1/data/jobs/run` 的 `cn_a_daily_bars` 命令已通过兼容适配器接入同一异步 Pipeline。兼容 `DataJob` 以 `pipeline_run_id` 关联领域运行，Worker 会同步回写运行、完成、失败和取消状态；旧 `execute_now=true` 不再在 HTTP 请求内抓取数据。
- A 股 bootstrap 中的证券、日历等未迁移步骤仍沿用原流程，日 K 步骤已改为创建异步 Pipeline，并明确返回 `queued`，不再把“已入队”报告为“已完成”。
- Python 回测、参数扫描、滚动验收和 Qlib 研究在任务入队前分别解析日 K 与复权因子 `research` Release，并把实际 `DatasetSnapshot`、Release、查询范围和 manifest hash 冻结到 `JobRun`。Worker 通过 DuckDB 读取日 K；系统生成下一交易日收益标签时，通过同一查询端口读取点时复权因子。两者都与同范围兼容热投影做规范化 hash 对账，不一致时失败关闭。任一产品的首个 Release 尚未建立时会分别记录 `legacy_hot_projection`，不把兼容读取伪装成 Snapshot。
- `ResearchRun.dataset_query_summary`、研究 dataset manifest 和 Pipeline 血缘保存日 K主引用及复权因子嵌套引用，两个 Pipeline 都可反查实际研究消费者。
- 标准 deterministic 事件回测在执行前解析公司行动 `research` Release；可显式选择已发布的历史 Snapshot，也可使用当前 research 别名。服务按完整回测区间和区间结束知识截止经 DuckDB 读取公司行动，与兼容热投影双读后，把具体行交给 `raw` 价格事件账本处理应收现金、派付现金和整股证券变化。`BacktestRun.rule_snapshot` 保存实际 Snapshot/Release、manifest、查询与双读 hash；公司行动 Pipeline 可反查事件回测消费者。首个 Release 尚未建立时显式保留兼容模式。
- 组合风险快照默认解析日 K、复权因子和公司行动三个最新 `production` Release，使用 DuckDB 读取具体 Snapshot，并分别与同范围点时热投影对账；任一不一致时失败关闭。日 K主引用保存在 `RiskSnapshot` 专用字段，复权因子和公司行动引用及双读 hash 进入 `data_lineage`，对应 Pipeline 血缘均可反查风险消费者；首个 Release 尚未建立时分别显式记录兼容模式。
- 日度绩效重建同时冻结账本快照、日 K、复权因子和公司行动 `production` Snapshot。服务通过 DuckDB 读取截至绩效日的正式原始收盘价，只选择每个永久证券标识最近两条记录参与估值，再按这些交易日形成复权/公司行动查询窗口；三类产品分别与点时热投影做规范化 hash 对账。`PerformanceDaily` 保存主行情引用，以及复权因子、公司行动的嵌套 Snapshot/Release、读取模式、查询摘要和双读证据。
- 绩效估值明确使用 `raw_close_plus_corporate_action_ledger`：复权因子只校验价格口径，不修改估值输入；公司行动产品证明 provider 来源事实，现金和证券变化仍只来自不可变 entitlement、账本事件及 FIFO 批次分配。这样既能重放源数据，又不会对原始收盘价重复派息或重复送转。
- 再平衡计算同时冻结日 K、交易日历、停复牌、复权因子和公司行动五类最新 `production` Release。日 K 按永久证券标识提供估值和流动性窗口；复权因子与公司行动使用同一实际价格窗口和知识截止，仅证明原始交易价及事件源事实，不二次调整可执行价格或重复修改账户账本。五类产品分别经 DuckDB Snapshot 与兼容热投影规范化双读，`RebalanceProposal` 保存实际引用、查询窗口、hash 和 `raw_price_plus_corporate_action_ledger` 口径，转换出的 `OrderPlan` 原样继承。手工订单在风控检查时按实际两根价格证据窗口建立同样绑定；批准、转单和 production 提交会重放冻结查询并确认 Release 未换代，缺失、覆盖不足、质量失败、双读漂移或 Release 更新均失败关闭。
- 数据血缘对话框可反查最多 50 个研究运行、事件回测、风险快照、日度绩效、再平衡建议和订单草稿消费者，形成从数据发布到研究、风险、绩效及交易的下游影响分析。

以下仍属于后续切片，不应从上述状态推断为已完成：

- 旧 `/data/jobs/run` 中除 `cn_a_daily_bars` 外的立即执行命令和 A 股 bootstrap 的其余步骤尚未改为创建统一 Pipeline；交易日历和停复牌已经有正式产品入口，但旧命令仍作为兼容写入路径。旧 `DataRawSnapshot` 与 canonical 热表继续服务未迁移用例和迁移期双读。
- 当前产品切片按请求保留 raw object，尚未实现跨运行 payload 内容寻址去重、分页检查点、provider 配额治理和 watermark 表。
- Python 研究、标准事件回测、组合风险、日度绩效、再平衡和订单已完成各自决策窗口内的 Snapshot 双读切片；研究收益标签绑定复权因子，标准 `raw` 事件回测绑定公司行动，风险、绩效与交易决策均绑定复权因子和公司行动，交易另绑定正式日历与停复牌。FX、行业、因子模型和实时/收盘估值仍使用原有点时版本证据。首个 Release 尚未建立时仍显式标记兼容模式，但真实 production 交易失败关闭；删除热投影兼容路径前还需迁移旧命令/bootstrap 并完成稳定期验收。

## 目标与非目标

WealthQuant 的数据模块服务个人和家庭规模的中低频量化投资，必须优先保证时间点正确、可复现、可审计和故障可恢复，而不是追求超低延迟或无边界的数据规模。

目标形态是：

```text
模块化单体控制面
  + 异步 Data Worker
  + 不可变 DatasetSnapshot
  + PostgreSQL 元数据与小型业务事实
  + 对象存储中的原始载荷
  + Parquet 规范化数据
  + DuckDB / Arrow 研究查询
```

当前阶段的非目标：

- 不把数据模块拆成独立微服务群。
- 不默认引入 Kafka、Spark、ClickHouse、Feast 服务集群或独立 lakehouse 平台。
- 不为尚未验证的分钟级、tick 级或多用户高并发需求提前建设复杂基础设施。
- 不允许研究、风险、交易或复盘直接依赖 TuShare、AKShare 等供应商字段。
- 不允许前端根据局部响应自行推导数据是否可用于研究或交易。

## 核心原则

### 数据产品优先

用户和业务消费者面对的是带契约的数据产品，不是供应商 API、数据库表或同步脚本。每个数据产品必须声明稳定 code、schema、时间语义、主键、质量门禁、来源政策、更新频率和消费方式。

### 控制面与数据面分离

- 控制面负责目录、配置、命令、查询、权限、审批、任务状态和发布状态。
- 数据面负责抓取、标准化、质量检查、分区写入、快照发布和批量查询。
- API 不在 HTTP 请求内执行真实同步；“立即执行”只表示高优先级投递。
- PostgreSQL 不保存大型原始响应和大规模时序事实。

### 不可变事实与可变投影分离

原始对象、来源修订、质量检查结果、规范化分区和数据快照均不可变。`current`、`research`、`production` 等发布别名，以及工作台摘要和问题处置状态可以变化，但必须保留版本和审计。

### 时间点正确

所有可进入历史研究、风险计算或绩效重建的数据必须支持：

- `effective_at`：事实对业务生效的时间。
- `known_at`：市场或系统能够知道该事实的时间。
- `ingested_at`：系统实际接收该事实的时间。

历史查询必须显式提供决策时点，并只选择当时已经生效且已经可知的来源版本。

### 永久证券身份

证券数据先解析到永久 `instrument_id`，再进入 canonical、snapshot 和业务消费链。ticker、provider symbol 和券商 symbol 只在边界和历史证据中保留。

### 显式数据口径

价格复权、连续合约映射、交易时区、频率、是否填充、常规或盘前盘后时段均属于查询契约，不得成为不可见的全局默认值。交易与事件回测使用原始价格和公司行动事实；研究转换使用显式 `raw`、`qfq`、`hfq` 或其它版本化口径。

## 目标架构

```mermaid
flowchart LR
    Web["数据决策工作台"] --> API["Data Control API"]
    API --> Catalog["Data Product Catalog"]
    API --> Runs["PipelineRun / JobRun"]
    API --> Releases["DatasetSnapshot / Release"]

    Runs --> Outbox["Transactional Outbox"]
    Outbox --> Worker["Data Worker"]
    Worker --> Provider["Provider Adapter"]
    Provider --> Raw["RawObject"]
    Raw --> Normalize["Canonical Transform"]
    Normalize --> Quality["Quality Gate"]
    Quality --> Publish["原子发布 Snapshot"]

    Raw --> Objects["对象存储"]
    Publish --> Lake["Canonical Parquet"]
    Publish --> PG["PostgreSQL 元数据"]

    Research["研究 / 回测 / 风险"] --> Query["Snapshot Query Port"]
    Query --> DuckDB["DuckDB / Arrow"]
    DuckDB --> Lake
```

数据流固定为：

```text
DataProductSpec
  -> SourcePolicyVersion
  -> PipelineRun
  -> RawObject
  -> CanonicalPartition
  -> QualityCheckResult
  -> DatasetSnapshot
  -> DatasetRelease
  -> Research / Risk / Trading / Review
```

任何消费者都不能跳过 canonical 和 snapshot 直接读取 provider 响应。

## 核心领域对象

| 对象 | 主要职责 | 不变量 |
| --- | --- | --- |
| `DataProductSpec` | 定义数据产品契约 | 已发布版本不可原地修改 |
| `ProviderSpec` | 定义供应商能力、认证、额度和合规信息 | 供应商字段不能泄漏到业务契约 |
| `SourcePolicyVersion` | 定义主源、备源、交叉校验和故障策略 | 来源切换必须产生新版本 |
| `PipelineRun` | 表示一次同步、回补、重放、校验或发布 | 与执行任务一一建立可追溯关联 |
| `PipelineStepRun` | 保存 fetch、normalize、validate、publish 等步骤 | 每步有输入、输出、幂等键和检查点 |
| `RawObject` | 保存不可变原始载荷引用 | 内容由 hash 标识，正文不写入 PostgreSQL |
| `CanonicalPartition` | 保存标准化 Parquet 分区元数据 | schema、分区和转换版本明确 |
| `QualityCheckResult` | 保存不可变质量检查事实 | 不能因问题已处理而改写检查结果 |
| `DataQualityIssue` | 保存人工处置工作流 | 解决问题不删除原检查证据 |
| `DatasetSnapshot` | 冻结可复现的数据版本清单 | 内容不可修改，修复生成新快照 |
| `DatasetRelease` | 管理 `current`、`research`、`production` 等别名 | 切换必须乐观并发并写审计 |
| `DataLineageEvent` | 关联 dataset、job、run、input 和 output | 能从下游反查受影响上游版本 |

`PipelineRun` 是数据领域运行，说明“同步了什么、为什么同步、产出了什么”；`JobRun` 是执行控制面，说明“由哪个 Worker 执行、进度、心跳、取消和重试”。两者不能合并为一个含混状态，也不能各自维护没有映射的状态机。

## 数据产品契约

每个 `DataProductSpec` 至少声明：

- `code`、名称、描述、owner 和 schema version；
- 数据粒度、业务主键和永久实体键；
- 市场、资产类别、频率、时区和币种；
- `effective_at`、`known_at`、`ingested_at` 字段；
- 价格复权、填充和交易时段口径；
- canonical 字段、类型、精度、单位和 nullable 约束；
- 分区与排序策略；
- 支持的 provider 和 adapter；
- 新鲜度、覆盖率和保留策略；
- schema、唯一性、完整性、合理性和跨源质量规则；
- 允许的消费者和授权边界；
- 依赖的交易日历、市场规则、公司行动或上游数据产品。

契约定义应使用可校验的 Pydantic/Python 模型，并按能力域拆分目录。不得继续把所有 provider API、数据项、字段映射、SLA 和页面文案集中在一个超大目录文件中。

## 来源政策与修订

`SourcePolicyVersion` 必须明确：

- primary provider；
- fallback provider；
- cross-check provider；
- 最大陈旧期、请求限额和失败阈值；
- 是否允许降级发布；
- 跨源差异容忍度；
- 选择粒度是整个数据产品、市场、证券还是分区；
- 何时必须人工批准。

系统不得在运行时跨 provider 静默补洞。若使用 fallback：

1. 运行和分区标记 `degraded`；
2. 快照冻结实际来源和策略版本；
3. 生成跨源差异或缺口证据；
4. 下游门禁根据用途决定允许、关注或阻断。

同一业务主键发生上游修订时追加来源版本，不覆盖旧事实。默认查询可以返回指定决策时点的最新可知修订，但必须能够回查所有物理版本。

## 数据获取方式

### 获取模式

所有外部和派生数据通过统一 `DataFetchRequest` 或派生运行进入数据管线，不允许业务服务临时调用 provider。支持以下模式：

| 模式 | 触发方式 | 适用场景 | 关键约束 |
| --- | --- | --- | --- |
| `incremental` | Data Scheduler 按日历和 SLA 发现到期产品 | 日 K、停复牌、FX、财务和公告增量 | 从已发布 watermark 继续，成功发布后才推进 watermark |
| `backfill` | 用户或管理员指定历史范围 | 新增市场、首次初始化、历史缺口 | 先生成分片计划，限制单片范围、并发和 provider 配额 |
| `replay` | 上游修订、adapter 升级或质量问题触发 | 重算受影响分区 | 必须引用原 raw object 或新来源版本，不覆盖旧产出 |
| `file_import` | 受控上传或对象存储交付 | GICS、ETF 持仓、交易所或授权 provider 文件 | 先校验许可、文件 hash、schema 和整批原子性 |
| `document_fetch` | 公告/新闻元数据产生归档任务 | PDF、HTML、公告附件 | 使用 HTTPS 白名单、大小/类型限制和独立解析进程 |
| `derived` | 上游 snapshot 发布或显式研究命令 | 因子、特征、指数派生和聚合 | 只能读取已发布上游 snapshot，冻结计算代码和参数 |

当前中低频范围不建设通用 tick 流。若未来需要盘中实时数据，实时订阅只能形成独立的 ephemeral feed 和分钟级产品，不能把 Redis 或 WebSocket 消息当作唯一历史事实。

### 获取请求契约

`DataFetchRequest` 至少包含：

- `product_code` 和目标 schema version；
- `provider_code` 和 `source_policy_version_id`；
- `mode`、优先级和触发原因；
- 市场、`instrument_id` 集合或受控 universe 引用；
- `start_at`、`end_at` 和请求知识截止时间；
- 分页、分片和 provider-specific 参数的受控映射；
- `requested_by`、权限范围和审计上下文；
- 稳定幂等键；
- 最大行数、最大对象大小、超时和重试预算。

provider-specific 参数只能存在于 adapter 输入，不进入研究、风险和交易领域。用户提交 ticker 时，应用层必须在创建运行前解析为 `instrument_id`；原始 provider symbol 作为请求证据保留。

### Provider Adapter 输出

所有 adapter 输出统一 `RawEnvelope`，至少包含：

- provider、API 或交付包标识；
- 规范化请求摘要和 provider request ID；
- 请求开始、响应结束和实际获取时间；
- provider 声明的事件时间、发布时间或数据日期；
- HTTP 状态、分页游标、配额和限流证据；
- 媒体类型、编码、压缩方式、行数和完整性状态；
- payload SHA-256；
- `RawObject` URI；
- adapter version；
- `complete / partial / empty / failed` 状态和结构化错误分类。

adapter 必须先把原始响应完整写入对象存储并验证 hash，再返回成功。数据库和日志不得保存 token、Authorization header、签名 URL、完整 cookie 或 provider secret。

### 获取与发布步骤

```text
discover
  -> plan partitions
  -> fetch page/file
  -> persist RawObject
  -> normalize canonical batch
  -> resolve permanent identity
  -> validate contract and quality
  -> write CanonicalPartition
  -> build DatasetSnapshot
  -> publish DatasetRelease
  -> advance watermark
```

具体规则：

1. Scheduler 只发现到期产品和创建运行，不直接抓取。
2. backfill 先依据市场日历、provider 限额和目标分区生成 `PipelineStepRun`。
3. 每一页或每一文件先落 raw，再标准化；标准化失败时 raw 仍可用于重放。
4. `partial` 响应不得冒充完整分区；只有契约允许时才可形成降级 snapshot。
5. watermark 以“已发布 canonical 覆盖到哪里”为准，不以 provider 已响应或任务已开始为准。
6. 重试从最近安全检查点继续；重复 payload hash 和幂等键必须复用已有 raw object。
7. provider 返回空集时必须区分“合法空数据”“无权限”“请求参数错误”和“上游故障”。
8. 质量阻断只把目标分区放入 quarantine，不删除 raw、步骤和检查结果。

## 存储边界

### PostgreSQL

保存：

- 数据产品、provider、来源政策和授权元数据；
- pipeline/job 状态、步骤、租约、心跳和统计；
- raw object、canonical partition、snapshot 和 release 清单；
- 质量检查摘要、问题处置和血缘；
- 市场主数据、证券身份、交易日历、市场规则和小型业务事实；
- 面向前端的有界读模型。

不得长期保存大型 provider payload、大规模行情、财务时间序列、因子矩阵或研究中间结果。

### 对象存储

保存供应商原始响应、授权交付文件、公告和文档、压缩日志、manifest 及其它不可变对象。数据库只保存 URI、媒体类型、大小、hash、加密和保留信息。

### Parquet 数据湖

目录语义保持：

```text
raw/          原始对象或原始文件引用
canonical/    统一身份、字段、时间、单位和精度
feature/      因子和派生特征
snapshot/     快照 manifest 与受控导出
artifact/     研究、风险和报告制品
quarantine/   未通过发布门禁的分区
```

分区优先使用数据产品、市场、频率和日期桶，避免按 symbol 产生高基数小文件。写入过程先生成临时对象并校验 hash，最后以 manifest 原子提交；读者只能看到已提交快照。

### DuckDB / Arrow

研究和批量查询通过内部 `SnapshotQueryPort` 访问 Arrow table、Arrow batches 或受控 DataFrame。API 只提供目录、摘要、预览和小型聚合，不通过浏览器下载完整数据集。

只有在 Parquet + DuckDB 无法满足已量化的数据量、延迟或并发指标时，才评估 Iceberg、Delta Lake 或 ClickHouse。

### 事实所有权

| 数据形态 | 权威存储 | PostgreSQL 中允许保存的内容 |
| --- | --- | --- |
| provider 原始响应或文件 | 对象存储 `RawObject` | URI、hash、大小、媒体类型、请求摘要和保留策略 |
| 大规模 canonical 时间序列 | Parquet + `DatasetSnapshot` | 分区清单、统计、质量摘要和 release 指针 |
| 证券身份、日历、规则和公司行动等小型时态事实 | PostgreSQL 专用时态表 | 完整领域事实，同时可导出到 snapshot |
| 因子、特征和大型派生结果 | feature Parquet + snapshot | 定义、版本、覆盖和制品引用 |
| 前端概览、最新状态和小型查询表 | PostgreSQL 可重建 read model | 投影值、`as_of`、来源 snapshot 和重建版本 |
| Pipeline 执行事实 | PostgreSQL `PipelineRun` / `JobRun` | 状态、步骤、租约、进度、错误和统计 |
| 临时缓存 | Redis 或进程内缓存 | 不保存唯一事实 |

专用 PostgreSQL 表若是 canonical 数据的热查询投影，必须满足：

- 由指定 snapshot 确定性重建；
- 每行保存或可追溯到 `snapshot_id`、partition 和 source hash；
- 不允许业务写路径绕过 snapshot 单独修改；
- 与 Parquet 不一致时以已发布 snapshot 为准并触发重建。

### 对象与分区命名

推荐对象 key：

```text
raw/{product_code}/{provider_code}/ingest_date=YYYY-MM-DD/
  run={pipeline_run_id}/part-{sequence}-{sha256}.{ext}

canonical/{product_code}/schema={schema_version}/
  market={market}/frequency={frequency}/year=YYYY/month=MM/
  part-{sha256}.parquet

feature/{product_code}/schema={schema_version}/
  as_of=YYYY-MM-DD/part-{sha256}.parquet

snapshot/{product_code}/{snapshot_id}/manifest.json

quarantine/{product_code}/{pipeline_run_id}/
  part-{sha256}.parquet
```

对象 key 不包含 token、用户邮箱、券商账号、签名参数或其它 secret。默认不按 symbol 分区，避免产生大量小文件；symbol 和 `instrument_id` 通过 Parquet 统计与排序实现裁剪。

canonical 行至少包含产品业务字段，以及适用时的：

- `instrument_id` 或其它稳定实体键；
- `effective_at`、`known_at`、`ingested_at`；
- `provider_code`；
- `source_hash` 和 `raw_object_id`；
- schema/transform version；
- 质量标记。

### 保留、压缩和删除

- raw 对象默认压缩保存；具体期限由产品许可和 `DataProductSpec.retention_policy` 决定。
- 被任一 snapshot、审计、研究运行或交易证据引用的对象不得删除。
- canonical 和 feature Parquet 使用适合分析查询的列式压缩，默认优先 Zstandard。
- 临时写入对象必须在发布成功后清理，失败残留由独立回收任务按有限 TTL 处理。
- quarantine 数据在问题解决、重新发布和审计保留期结束前不得删除。
- 删除只能从“未被引用的对象清单”执行，不能对 bucket、产品根目录或未解析 glob 做递归删除。
- 备份 manifest 必须同时覆盖 PostgreSQL 元数据、对象存储版本和 snapshot manifest。

## `DatasetSnapshot` 与发布

`DatasetSnapshot.manifest` 至少冻结：

- `product_code` 和 `schema_version`；
- `source_policy_version_id`；
- snapshot 的 `as_of` 和创建原因；
- `instrument_id`、市场和时间覆盖；
- `effective_at`、`known_at`、`ingested_at` 范围；
- canonical partition URI、行数、min/max、文件 hash 和 schema hash；
- provider、raw object 和 pipeline run 引用；
- 转换代码版本与参数；
- 复权、时区、交易日历和市场规则版本；
- 质量门禁结果、开放问题和降级状态；
- 上游 snapshot；
- manifest 自身的 canonical hash。

发布流程：

```text
draft
  -> validating
  -> blocked / ready
  -> released
  -> superseded
```

`blocked` 快照不能绑定到 `production`。`research` 可以按政策接受非阻断的关注项，但研究运行必须继续冻结 findings。release alias 切换不修改 snapshot 内容。

## 数据使用方式

### 统一消费端口

数据按用途通过不同端口消费：

| 端口 | 消费者 | 返回内容 | 禁止 |
| --- | --- | --- | --- |
| `DataCatalogQuery` | Web、运维和应用查询 | 产品、schema、覆盖、质量、release 和恢复动作 | 返回完整大数据集 |
| `SnapshotQueryPort` | 研究、回测、风险和批量分析 | Arrow table、Arrow batches 或受控 DataFrame | 读取未发布分区或 provider 原始字段 |
| `PointInTimeQueryPort` | 因子、财务、公告和历史决策 | 按 decision time 折叠后的最新可知版本及版本证据 | 仅按 `effective_at` 选择最新记录 |
| `ProductionDataGate` | 交易、组合和日终任务 | readiness、生产 release、阻断和精确事实引用 | 自动接受 research 或 degraded release |
| `DataPreviewQuery` | 浏览器产品详情 | 有界行数、脱敏字段和摘要统计 | 下载完整 raw payload 或任意 SQL |
| `ArtifactExport` | 授权导出和复现 | 指定 snapshot 的受控文件或短期下载地址 | 无审计、无范围的 bucket 访问 |

业务代码只依赖这些应用端口及其领域 DTO，不依赖 SQLAlchemy model、Parquet 路径、DuckDB SQL 或 provider SDK。

### 查询契约

`SnapshotQuery` 至少要求：

- `product_code`；
- 显式 `snapshot_id`，或可在查询开始时解析并冻结的 release alias；
- `as_of` / decision time；
- 市场和 `instrument_id` / universe；
- 起止时间、频率和字段；
- `raw / qfq / hfq` 等 normalization；
- fill policy、交易时段和时区；
- 日历、市场规则和公司行动版本要求；
- 允许的最大行数和输出格式。

查询响应必须携带：

- 实际 `snapshot_id` 和 manifest hash；
- 数据覆盖范围与返回行数；
- normalization 和执行语义版本；
- 使用的上游 snapshot、日历、规则和公司行动引用；
- 质量状态、缺口、降级和截断说明；
- 可用于研究运行 input hash 的规范查询摘要。

release alias 只能在查询或运行开始时解析一次。长任务开始后即使 `current` 指向新快照，也必须继续读取已冻结的 snapshot。

### 各业务域的使用规则

#### 研究与因子

- 研究运行必须显式创建或绑定 snapshot，不读取“数据库当前最新值”。
- 迁移期只有在尚无 `research` Release 时才允许显式 `legacy_hot_projection`；一旦 Release 存在，提交时必须冻结具体 Snapshot，覆盖不足、质量未通过或双读不一致均失败关闭。
- Python sandbox 只接收受控 Arrow/JSON snapshot 或只读挂载，不接收对象存储写权限和应用数据库凭证。
- 财务、公告、行业和其它低频数据通过 `PointInTimeQueryPort` 按每个决策时点选择版本。
- notebook 探索可以查询 `research` release，但提交正式运行时必须冻结具体 snapshot。
- 因子和特征形成新数据产品，必须发布自己的 snapshot 并记录所有上游 snapshot，不能只保存在 notebook 临时文件中。

#### 回测

- 事件回测使用 `raw` 价格、公司行动和版本化市场规则，避免对复权价格再次派息或拆股。
- 向量化研究可以使用显式复权序列，但结果契约必须记录 normalization。
- 同一回测内的行情、日历、证券身份、公司行动、FX 和成本模型必须有一致的知识截止。
- fill-forward、停牌日、缺失值和退市后的处理由版本化执行语义决定，不能由 DataFrame 默认行为决定。

#### 风险与组合

- 风险计算绑定明确 snapshot 或当时的 `production` release，并冻结实际解析结果。
- 当前迁移切片中，显式 Snapshot 必须属于 `production` Release；未建立首个 `production` Release 的环境才允许 `legacy_hot_projection`，并在风险快照和前端明确显示迁移状态。一旦存在 Release，覆盖不足、质量未通过或双读不一致均失败关闭。
- 收益率计算必须声明价格口径、观察窗口和缺失处理。
- 风险门禁返回所用分区、FX、行业、因子和新鲜度证据，不能只返回一个数值。
- optimization 产生的派生矩阵和候选结果作为运行制品保存，不反写原始市场数据。

#### 交易与日终任务

- 交易只能使用 `production` release 和 `ProductionDataGate` 返回的最新 readiness。
- 停复牌、价格限制、FX、公司行动和市场规则缺失或陈旧时失败关闭。
- 订单提交使用 raw 可交易价格；研究用 qfq/hfq 不得进入订单价格。
- 为降低提交延迟可以读取 PostgreSQL 热投影，但每条投影必须可追溯到 production snapshot 和 `as_of`。
- 交易执行中的券商报价、订单和成交属于执行领域事实，不混入 DataHub canonical 行情。

#### 绩效与复盘

- 历史重建读取账本快照和当日冻结的数据引用，不读取今天的 current release。
- 日度绩效保存实际使用的行情、FX、公司行动、基准和 snapshot lineage。
- 原始收盘价负责估值，复权因子只提供口径证据，公司行动产品只提供源事实证据；现金、股份和成本基础变化只读取不可变公司行动账本，三者不得交叉重复计算。
- 数据修订不会静默重写已对账绩效；需要重建时创建新 generation 并保留旧结果。

#### Web 工作台

- 首屏只读取有界 read model，展示 readiness、覆盖、新鲜度、质量和恢复动作。
- 产品详情的小型预览默认不超过契约上限，并显示 snapshot、时间口径和是否截断。
- 浏览器不直接执行 DuckDB SQL，不读取对象存储 secret，也不下载完整 raw 响应。
- mutation 只创建命令或处置记录；页面刷新后以服务端投影为准。

### 按数据类型的获取、存储与使用矩阵

| 数据类型 | 主要获取方式 | 权威存储 | 主要使用方式 |
| --- | --- | --- | --- |
| 市场、交易所、证券身份 | provider API、受控 CSV、权威生命周期文件 | PostgreSQL 时态表；研究导出形成 snapshot | 身份解析、universe、交易准入和历史代码映射 |
| 交易日历和市场规则 | 交易所/provider API、受控规则维护 | PostgreSQL 版本事实 + snapshot | 调度、回测时钟、订单门禁和缺口检查 |
| 日 K、分钟线、成交量和金额 | provider 增量 API、历史回补 | raw object + canonical Parquet + production 热投影 | 研究、回测、风险、估值和交易前价格证据 |
| 复权因子 | provider API、公司行动派生校验 | canonical Parquet 或小型版本表 + snapshot | 显式生成 qfq/hfq；交易仍读取 raw |
| 公司行动和停复牌 | provider API、交易所/发行人权威文件 | PostgreSQL 不可变时态事实 + snapshot | 回测事件、账户 entitlement、交易门禁和绩效 |
| 财务报表和财务指标 | provider API、授权文件 | raw object + canonical Parquet；小型读投影 | point-in-time 因子、研究证据和风险分类 |
| FX 与利率 | 官方 API、provider API | canonical Parquet/版本表 + snapshot | 估值、换汇、风险、绩效和现金门禁 |
| 行业、指数和 ETF 持仓 | 授权文件、发行人/指数 provider API | raw object + canonical Parquet；ETF 小型快照事实 | 行业暴露、基准、ETF 穿透和组合限制 |
| 新闻、公告和文档 | provider API、HTTPS 白名单归档 | 原文对象存储 + PostgreSQL 检索/关联投影 | 事件雷达、研究证据和影响分析 |
| 因子、特征和模型输入 | Data Worker 从已发布 snapshot 派生 | feature Parquet + DatasetSnapshot | 训练、打分、因子风险和研究复现 |

## 任务与发布一致性

所有数据命令均遵守：

1. API 校验权限、数据产品、范围和幂等键。
2. 在同一事务内创建 `PipelineRun`、`JobRun` 和 outbox event。
3. 返回 `202 Accepted`、`run_id` 和查询地址。
4. Worker 通过租约领取任务并持续写 heartbeat。
5. 步骤完成后保存不可变输入、输出和检查点。
6. 可安全重试的步骤按幂等键重放。
7. publish 只切换 manifest 或 release，不逐行修改已发布数据。
8. 取消只停止未完成步骤，不删除已形成的原始证据。

目标状态下，“立即执行”与“排队执行”使用同一 Worker 路径，只在优先级和调度时间上不同。当前 `cn_a_daily_bars` 已满足该边界；未迁移数据集仍是显式兼容例外，不得据此新增请求内同步实现。

## 质量、隔离与血缘

发布前至少覆盖：

- schema 与类型；
- 主键唯一性和来源版本幂等；
- 交易日历完整性、日期缺口和重复；
- OHLC、成交量、金额、汇率和财务恒等式；
- 异常跳变与零值；
- 公司行动和复权一致性；
- 永久证券身份解析覆盖率；
- 跨源差异；
- 新鲜度和发布时间；
- 分区行数、文件大小和 hash。

质量检查结果不可变，问题处置单独记录 `open / acknowledged / resolved / waived`。`waived` 必须说明用途、有效期和批准人，且不能删除阻断证据。

血缘模型至少能够回答：

- 哪个 provider 请求和 raw object 生成了该分区；
- 哪次 run、哪个 adapter 和哪个 schema 生成了该 snapshot；
- 哪些研究、风险、绩效和交易证据消费了该 snapshot；
- provider 修订或质量问题会影响哪些下游结果。

内部事件结构应兼容 OpenLineage 的 dataset、job、run、input 和 output 概念，但当前不要求部署独立 OpenLineage 服务。

## 后端代码边界

目标目录按依赖方向收敛：

```text
app/domain/data/
  products.py
  source_policies.py
  snapshots.py
  quality.py
  runs.py

app/application/data/
  commands/
  queries/
  projections/

app/infrastructure/data/
  repositories/
  object_store/
  parquet/
  providers/
  query/

app/workers/data/
  tasks.py
  step_runner.py
```

规则：

- HTTP route 只处理鉴权、参数、状态码和错误映射。
- application command 持有事务、权限、幂等和审计边界。
- domain 不导入 FastAPI、SQLAlchemy、Celery 或 provider SDK。
- provider adapter 只输出标准 raw envelope，不直接写业务表。
- transform 只接受版本化输入并输出 canonical batch。
- Worker 只调用 application 用例，不直接拼装 ORM 和提交事务。

## 前端信息架构

保留“数据”一级导航，内部围绕投资用例组织：

| 路由 | 用户问题 |
| --- | --- |
| `/data` | 哪些数据能力可用，当前先处理什么 |
| `/data/products` | 系统有哪些数据产品，覆盖和状态如何 |
| `/data/products/[code]` | 该产品的契约、来源、质量、快照和消费者是什么 |
| `/data/sources` | provider 是否可用，凭证、额度和能力如何 |
| `/data/runs` | 哪些同步、回补或发布正在运行，如何恢复失败 |
| `/data/quality` | 哪些问题阻断研究或交易，如何处置 |
| `/data/snapshots` | 哪些数据版本可复现，如何创建、比较和发布 |

产品详情按需加载以下视图：

- 概览与下一步动作；
- 覆盖、新鲜度和缺口；
- schema 与时间语义；
- 来源政策和跨源差异；
- 质量检查与问题；
- snapshot 与 release；
- 血缘、下游消费者和影响分析；
- 小型记录预览。

前端只展示后端提供的 `DataProductStatus`、`ReadinessFinding` 和恢复动作。筛选、分页和选中对象进入 URL；每个 route 独立拥有 query 和 mutation；服务端状态使用统一 query key 管理，写命令成功后精确失效相关 read model。大列表服务端分页，血缘和记录详情按需读取。

所有控件、状态、表格、反馈和可访问性继续遵循[前端 UI 开发规范](../development/frontend-ui.md)。

## 核心用例

| 用例 | 命令或查询 | 完成标准 |
| --- | --- | --- |
| 空库初始化 | 创建 bootstrap pipeline | 依赖有序、步骤可续跑、失败可恢复 |
| 日常增量同步 | 以水位线和交易日历创建 run | 重放幂等，不重复发布 |
| 历史回补 | 按市场、证券和日期分片 | 可暂停、续跑、限额和查看覆盖 |
| 上游修订 | 重放受影响分区 | 追加新版本，不覆盖历史已知事实 |
| 主备源切换 | 发布新来源政策 | 不静默混源，降级和差异可见 |
| 跨源校验 | 比较相同 canonical key | 保存容忍度、差异和处置结论 |
| 质量隔离 | 校验并 quarantine | 坏分区不进入已发布 snapshot |
| 研究快照 | 按 `as_of + universe + products` 创建 | manifest 可重算、hash 稳定 |
| 结果复现 | 使用指定 snapshot 重跑 | 输入版本、口径和身份一致 |
| 交易前门禁 | 查询 production readiness | 新鲜度、停复牌、FX、公司行动和规则均可证明 |
| provider 故障 | 按来源政策降级或阻断 | 决策、证据和恢复路径明确 |
| 影响分析 | 从问题或 snapshot 反查消费者 | 能定位受影响研究、风险、绩效和订单证据 |

## 迁移原则

不进行一次性重写，使用数据产品纵向切片：

1. 先建立契约、`PipelineRun`、`DatasetSnapshot`、release 和 outbox。
2. 以 `cn_a_daily_bars` 打通 raw object、canonical Parquet、质量门禁、snapshot、DuckDB 查询和产品详情。
3. 将旧日 K 命令和 bootstrap 日 K 步骤接入同一 Pipeline，通过 `pipeline_run_id` 保留兼容查询与取消能力。
4. 迁移复权、交易日历、证券身份、公司行动和停复牌，形成完整 A 股日频闭环。
5. 迁移财务、FX、行业和 ETF，再迁移新闻公告和另类数据。
6. 因子和派生特征只消费已经发布的上游 snapshot。
7. 每个产品完成迁移后再删除旧双写和旧读取路径。

每条切片必须先记录：

- 当前事实所有者和目标事实所有者；
- 双读或双写的临时期限；
- 一致性比较方法；
- 回滚方式；
- 删除旧路径的完成标准。

## 验收指标

- 所有真实同步 API 在有界时间内返回 `202`，不等待 provider 网络和批量落库。
- 任一发布快照可以通过 manifest 和文件 hash 验证。
- 相同输入、代码和策略生成相同 snapshot hash。
- point-in-time 查询不会读取决策时点之后才可知的修订。
- provider 字段不会出现在研究、风险和交易领域接口中。
- PostgreSQL 不保存新的大型 raw payload 或大规模 canonical 时间序列。
- 坏分区不会污染已发布 snapshot。
- 数据问题能够反查下游消费者和影响范围。
- 数据工作区首屏只读取有界 read model，详情和大列表按需加载。
- 前端不维护第二套数据 readiness 状态机。

## 行业设计参考

本文借鉴但不直接复制以下设计：

- [QuantConnect LEAN 数据请求与复权模式](https://www.quantconnect.com/docs/v2/writing-algorithms/securities/asset-classes/us-equity/requesting-data)：数据频率、交易时段、填充和复权口径必须显式。
- [Feast point-in-time joins](https://docs.feast.dev/getting-started/concepts/point-in-time-joins)：历史特征按实体决策时间选择当时可见版本。
- [OpenLineage](https://openlineage.io/)：以 dataset、job、run、input 和 output 表达血缘。
- [Apache Iceberg Spec](https://iceberg.apache.org/spec/)：以 manifest 和快照隔离支持原子提交及 schema/partition evolution；当前仅借鉴概念，不引入运行依赖。
