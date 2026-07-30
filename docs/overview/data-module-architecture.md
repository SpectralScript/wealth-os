# 数据模块架构与用例

类型：稳定设计
状态：维护中
最后核验：2026-07-31
权威范围：数据模块目标架构、数据资产与发布契约、事实与存储边界、前后端职责、核心用例和迁移原则

> 本文描述数据模块的长期目标和必须保持的边界。`DM-61..DM-64` 已闭合正式 Worker、
> production 数据面、可观测性和第三次全链路验收，工程制品恢复发布准入；`DM-59`
> 仍未授权、未执行。当前完成度见[当前状态](../project/status.md)，实施优先级见
> [路线图](../project/roadmap.md)，验收证据见
> [数据模块最终验收报告](../project/data-module-final-acceptance.md)。
>
> 当前旧 DataHub 的清除方式，以及新数据资产平台的统一命名、目标表模型、API/Python SDK/前端契约和切换门禁，见[数据模块彻底重构实施蓝图](../project/data-module-refactoring-plan.md)。

## 当前落地边界

目标数据平台是仓库内唯一数据代码边界，旧运行时已清除。`data_platform` schema、
领域、Repository/UoW、Catalog、Source、Automation、Run/Task/Attempt、
RawObject/ExtractionEvent、CanonicalPartition/AssetMaterialization、质量、
DatasetSnapshot/AssetRelease、LineageEvent/QueryReceipt、API/SDK/Agent、七个前端
工作区和四类业务消费者均已建立。正式 Worker 通过 transactional outbox 和幂等
TaskRun DAG 闭合五种 RunTarget；production 组合根提供 S3 不可变存储、Vault 凭证
解析、查询/导出和 Source health，并由 14 项指标、结构化日志、Dashboard 与告警
覆盖。

G8 已删除旧 DataHub、DataItem/DataProduct、旧 provider/adapter/job、旧 route/task/
CLI、旧前端和兼容 client；Alembic `20260730_0112` 删除旧表、权限和业务引用。系统
没有 fallback、dual-read、dual-write 或 compatibility facade。真实 production
原子切换属于 `DM-59`；虽然 `DM-61..DM-64` 已通过，它仍需具体 environment、制品
版本、维护窗口和操作范围的独立授权。当前“可发布”表示工程准入，不表示已经部署到
真实 production。

## 历史落地记录

以下里程碑记录用于解释目标不变量如何形成。较早记录中出现的“隔离”“尚未接入”
或旧兼容路径只描述当时状态，已被本节的 G8 当前边界取代，不得作为现行运行说明。

G1 聚合门禁已于 2026-07-29 完成：`0094..0103` 共 10 个迁移在 SQLite 和隔离
PostgreSQL 上完成空库升级、整体降级到 `0093` 和重新升级；31 张新表的列、主键、
唯一约束、外键、索引及 partial unique predicate 已与隔离 ORM metadata 逐项对账。
27 个 Repository 端口均由 application 边界显式导出；新 ORM 只由
`app.infrastructure.data` 注册，不进入旧 `app.models`，两套 metadata 不共享表或
外键。

`DM-12` 已为上述 27 个 application Repository 端口建立完整 SQLAlchemy 实现。
领域对象与 ORM 之间使用确定性 codec，Connector/Stream 关系、版本化子聚合、
checkpoint、三时态范围和质量问题结果链接由显式专用映射闭合。后续应用命令必须
通过 `DataPlatformUnitOfWork` 获得同一 Session 下的全部 Repository；只有 Unit of
Work 可以 commit 或 rollback，Repository、route、Worker、Connector 与
materialization 均没有事务提交能力。乐观并发更新统一使用 `lock_version` 或
`generation + lock_version` compare-and-swap，事务唯一冲突和 ORM stale write 映射为
稳定的应用错误。

`DM-13` 已建立 typed `AssetDefinition`、显式 provider registry、schema 引用门禁、
稳定依赖 DAG 和确定性 `CompiledCatalog`；`DM-14` 已建立只接受该受控编译产物的
`CatalogDeployer`。目录可执行资产级 diff 与 dry-run，并以只追加
`CatalogRevision` 登记和单向激活 definition；相同 catalog hash 幂等，发布后语义
变化必须提升版本，历史 Run 仍按冻结 hash 解析旧定义。数据库不保存或执行源码、
callable、任意 import path 或旧 catalog 适配信息。

`DM-15` 已建立无 HTTP 的 Source 控制面。`SourceManager` 只接受 active Connector
与 StreamDefinition，以封闭 JSON Schema 校验非敏感配置；凭证始终是
`vault://` 引用，安全 DTO 只返回 `credential_configured`。配置变化写入只包含字段名
和 vault 绑定变化标记的追加式审计事实。`SourceHealthService` 在数据库事务外调用
受控 `SourceProbeGateway`，写事务通过 Source/Stream `lock_version` 快照拒绝探测
期间的配置竞态；Schema hash 漂移和 Connector 异常转为稳定错误分类，不保存上游
错误正文。SourceStream 健康由每种检查的最新追加事实决定，Source 健康再汇总所有
已启用 Stream；当前投影可删除后仅凭事实确定性重建。

`DM-16` 已建立 typed `RunRequest` 和无网络 `RunCreator`。服务端先以触发来源、
主体、资产和稳定 idempotency key 定位既有 Run，再在单一 Unit of Work 中解析
active contract、MaterializationDefinition、SourceSelectionPolicy、
QualityPolicyVersion 及可选 AutomationPolicy revision。新 Run 除冻结既有定义和
范围外，还通过规范化 `data_run_source_bindings` 冻结每个候选的 Source 与
SourceStream `lock_version`；同一事务创建唯一初始 `PLAN_PARTITIONS` TaskRun 和
`data_run.queued` outbox。数据平台使用隔离 schema 内的 `outbox_events`，不复用
旧默认 schema 的 `data_outbox_events`；业务载荷和来源版本快照均不可修改，投递
状态通过乐观锁单向推进。重复请求返回原 Run、Task 与 outbox，改变请求内容但复用
幂等身份会失败关闭，任一写入失败不会留下部分 Run。

`DM-17` 已建立无网络 `AutomationPolicyEvaluator`。`once`、五段 `cron` +
IANA 时区、`interval`、已发布 `market_calendar` 和 `asset_release` 都先归一为
UTC `AutomationOccurrence`，再由 policy key/revision、计划时间和事件引用形成
确定性 firing key。时间型触发按有界 `skip/latest/all` catch-up 推进游标；运行
重叠按 `skip/queue/coalesce/cancel_previous` 决策。每次结果都写入不可变
`AutomationFiring`，包括没有创建新 Run 的跳过、合并和阻塞原因。

Evaluator 只读取控制面与已发布日历，不调用 Connector、provider 或外部网络。
policy CAS、Run 幂等身份和 firing 唯一约束共同处理多 evaluator 竞争；胜者在同一
Unit of Work 创建 Run、初始 TaskRun、outbox 与 firing 并推进 `next_fire_at`，
败者读取同一胜者。`once` 成功决策后自动禁用，暂停 policy 不参与评估，已创建 Run
继续冻结原 AutomationPolicy revision。

`DM-18` 已建立唯一 Task 执行控制面 `TaskExecutionCoordinator`。领取先以 TaskRun
`lock_version` 做 compare-and-swap，再追加连续编号的 `ExecutionAttempt`；原始
lease token 只返回当前 Worker，数据库只保存 SHA-256。Worker 必须经 application
command 执行 start、严格前进 heartbeat 和终态完成，薄
`DataTaskWorkerRuntime` 不接触 ORM、Repository 或事务。

失败、超时和 lease 失联都由版本化 retry policy 决定：可重试任务进入
`WAITING_RETRY`，到期后恢复 `READY`，下一 Worker 在同一 Run/TaskRun 追加 Attempt；
重试耗尽才将 Task 与 Run 置为失败。过期 token 不可复活或完成，取消命令在一个
Unit of Work 中同时取消 Run、全部活动 Task 和 Attempt，Automation 的
`cancel_previous` 复用同一原语。数据库索引支持领取、到期重试和过期 lease 扫描，
trigger 拒绝 lease 到期时间倒退。

G2 聚合门禁已于 2026-07-29 完成：`0104..0108` 的五张控制面表、列、空值、主键、
唯一约束、外键、索引和 PostgreSQL partial unique predicate 已与隔离 ORM metadata
逐项对账，并完成 SQLite 与 PostgreSQL 的 `head → 0103 → head` 往返。31 个
Repository 端口均有结构化 SQLAlchemy 实现；聚合用例以无网络方式贯通
CreateRun、outbox 发布、Worker lease 失效、retry、接管和成功，真实 PostgreSQL
同时验证双 Automation evaluator 竞争和双 Worker 故障恢复只收敛到一个 Run/Task。
架构门禁继续禁止新 application/infrastructure 被 HTTP route 或旧 Celery Worker
接入，并禁止薄 Worker 直接依赖 ORM、SQLAlchemy 或 Celery。

`DM-19` 已建立 G3 的首个数据面控制切片：受控 registry 将
`incremental/range/partitions/replay` 解析为有界逻辑分区，规划时重新核对 Run
冻结的 definition hash 与 Source/SourceStream `lock_version`；Source/Stream 当前
窗口配额账户以 CAS 更新，只追加账本保留预留或拒绝证据，硬 provider 限制使 Run
进入 `WAITING_QUOTA`，手工触发也不能绕过。

分页 checkpoint 只有在 Task、RunPartition 和 live ExecutionAttempt lease 一致且
RawObject/ExtractionEvent 持久证据存在时，才在同一事务中同步推进；相同 cursor 与
证据的重试复用已提交 checkpoint。Watermark 只接受已经持久化且上下文一致的
`AssetRelease → DatasetSnapshot → DataRun`，位置严格单调，回补不得倒退，replay
永不改写历史位置。

`DM-20..DM-23` 已继续补齐可恢复 RawObject 提交、provider-neutral
`SourceConnectorProtocol`/`RawEnvelope`、显式 Connector registry 和无网络 fixture
契约 runner，并用新协议实现 TuShare `daily` 与 AKShare `stock_zh_a_hist` 两个
日 K Connector。二者共享 `equity_daily_bar` capability、统一错误和证据语义，
但 TuShare 保留 HTTP offset 与英文字段，AKShare 保留单证券 SDK 调用、无分页和
中文 DataFrame 字段；原始差异只能由各自 MaterializationDefinition 转换。token
只进入 TuShare 瞬时请求体，AKShare public Source 不接受凭证；两者均不导入旧
provider/DataHub、数据库或对象存储。

`DM-24` 已实现独立于 asset key 的 Materialization runner。Run 通过稳定引用冻结
definition/code hash、DataContract、scope、RawObject/Snapshot、关闭参数和固定时钟；
runner 在 transform 外完成精确查找、内容 hash/row count 校验及有界加载，transform
只获得只读 payload/Arrow batch，不能从执行上下文打开 Session、调用 Connector、
对象存储或解析 release head。显式封存的 `TransformRegistry` 同时校验 ref、version
和 code hash；输出固定为同 schema 的 `pyarrow.RecordBatch`，coverage 与 lineage
必须和冻结上下文一致，并受 max rows、max bytes、memory 和 timeout 限制。每次执行
形成 Arrow schema/output/parameter hash 与资源指标；dry-run 可在同一冻结上下文
双跑并比较内容、coverage、lineage、metrics 和 findings。TuShare 与 AKShare fixture
分别解析各自字段后产生同一日 K Arrow contract。

`DM-25` 已把内存 Arrow 输出接入写前结构与内容质量边界。`ArrowContractPreflight`
从 DataContract 生成严格 Arrow schema，核对字段顺序、类型、nullable、实际 null、
UTC 三时态并拒绝 transform 动态 metadata；失败发生在任何 Parquet staging 之前。
封存的 `AssetCheckEvaluatorRegistry` 内置 row count、not-null、unique key 和 numeric
range 通用 evaluator，并允许代码评审后的专属 evaluator 使用稳定 ref 注册；异常
只形成脱敏 error 结果。QualityPolicy 按用途阈值、critical、必备维度及 required
检查错误决定通过或隔离。

通过与阻断输出分别进入物理隔离的 `canonical/`、`quarantine/` 内容寻址前缀；本地
实现以同文件系统 staging + hard-link 原子提交不可覆盖的 Parquet 和 partition
manifest，并把 contract definition/schema hash 写入 Parquet metadata。命令层协调器
在单一 UoW 中追加 AssetCheckResult 与 CanonicalPartition，再以 CAS 推进
`writing → validating → committed/quarantined`。对象已落盘但数据库失败时不会形成
可见分区，同一 partition_id 可安全重试并复用内容；修复使用新输入和新 partition，
不会覆盖 quarantine 文件。DatasetSnapshot 既有约束仍只接受 committed
AssetMaterialization。当前对象存储仅用于开发/测试；`DM-26A` 已实现
只从 committed 物化及完整 canonical 事实派生的 DatasetSnapshot manifest。
manifest 使用 canonical JSON，逻辑 hash 与物理 SHA-256 一致，并以内容寻址、
不可覆盖方式提交；相同输入不受 Snapshot ID、URI 或创建时间影响。AssetRelease
按用途通道只追加相邻 generation，production 拒绝阻断或降级 Snapshot，Head 以
generation 与 lock version 双版本 CAS 推进。`DM-26B` 已实现 Snapshot 反向血缘
闭合和查询消费证据：目标 Snapshot 可递归追溯上游 Snapshot、Run、Source/
SourceStream、ExtractionEvent 与 RawObject；任一来源 revision、提取事实或内容
哈希不闭合均失败关闭。正式消费由服务端冻结具体 Release/Snapshot、generation、
范围、口径、消费者、质量和结果摘要，追加 QueryReceipt 并以 Ed25519 私钥签名；
独立读取端只需公钥即可验签，受控 research 预览只短暂返回签名回执。`DM-26C`
已实现按决策时点冻结历史 Release 的 SnapshotResolver、有界 DuckDB/Arrow 和
point-in-time 查询、绑定签名回执的不可变受审导出、七维 AssetHealth、contextual
FitnessEvaluation 与严格 ProductionDataGate。查询前重新验证分区 byte size/hash，
PIT 同时限制 known/ingested time；production 不接受 research、degraded 或非
allowed 评估。G3 聚合门禁已用纯 fixture 贯通 extract → raw → transform → check →
canonical → snapshot → release → query，并在 11 个数据库或对象存储 durable commit
边界逐一注入 Worker 退出后验证精确恢复。门禁同时统一了 AssetMaterialization 与
CanonicalPartition 的物理 Arrow schema hash，并修复 Raw replay 的 staging 清理。
当前仍未接生产对象/导出存储、HTTP 或消息派发，上述能力仍不是生产访问或写入入口。

`DM-27` 已于 2026-07-30 建立首个正式目标资产 `cn_a_daily_bars`。它使用
`instrument_id + trade_date` 作为来源无关业务主键，以 `trade_date`、`known_at`、
`ingested_at` 表达三时态；TuShare 手/千元和 AKShare 股/元分别在来源专属 transform
中归一为股、人民币和同一 Decimal Arrow schema。两条 MaterializationDefinition
均把冻结的 `cn_a_instruments` Snapshot 作为必填 lookup，按标识有效期及
known/ingested decision time 解析永久 `instrument_id`，禁止从当前 ticker 直接生成
身份。核心 AssetCheck 覆盖非空、身份、唯一键、OHLC 关系和请求 scope，来源模板固定
TuShare primary、AKShare fallback/cross-check，fallback 必须标记 degraded 并保存差异
证据；默认自动化按 production 交易日历在收市后三小时触发。

`DM-28` 已于 2026-07-30 完成正式日 K 隔离闭环。来源候选执行结果按冻结 policy
priority 完整对齐，primary 成功优先；fallback 只允许在 primary 明确失败后选择，并把
同一份 degraded 决策证据传入 Run、Snapshot、research Release 与 QueryReceipt。
cross-check 只校验、不替换选中值；canonical output/schema/row count 不一致直接质量
阻断，不可用则显式降级。日分区规划同时冻结字段和 IANA 时区，日 K 使用
Asia/Shanghai 的 `trade_date`，避免 UTC 自然日切错交易日。DM-00B source-centric
fixture 只在离线 verifier 中经过永久身份、TuShare 手/千元、三时态和 Decimal 精度的
显式语义投影，投影后差异与批准差异均为零；该 verifier 不导入或兼容旧运行时代码。
range、incremental、RawObject replay 和相同逻辑 Run/Release 重放均已验证。

`DM-29` 已于 2026-07-30 开放资产与来源目标控制面。`DataCatalogService` 在
application 层统一处理 viewer/researcher/operator/trader/admin 权限、allowed actions、
过滤、筛选指纹绑定 keyset cursor 和稳定错误；route 只做认证、参数、状态码与 DTO
映射，不导入 ORM、domain、infrastructure 或旧 DataHub。资产详情分别展示 lifecycle、
不带查询上下文的七维 catalog health，以及明确为空的 contextual fitness，禁止伪造
全局 ready。Source 凭证引用只作为 write-only 输入，响应只返回
`credential_configured`；Connector 只公开凭证字段名。资产目录读取固定一条 SQL，
Connector/Stream 目录固定两条 SQL，不随结果数量增长。

`DM-30A` 已于 2026-07-30 开放 AutomationPolicy 与 DataRun 控制面。手工 Run、
按政策立即触发和重跑使用明确的 `Idempotency-Key` 并返回 `202`；Run 是唯一用户
可见运行状态机，Task/Partition/Attempt 仅作为详情证据，lease token/hash 不进入
目标 DTO。立即触发形成独立 AutomationFiring，且不改变正常调度的
`last_fire_at/next_fire_at`。政策与 Run 的创建、修改、状态变化、触发、取消和重跑
在同一事务内写入追加式 `ControlAuditEvent`，数据库拒绝更新或删除。下一阶段为
`DM-30B` 质量、Snapshot 与 Release API。

`DM-30B` 已于 2026-07-30 开放 AssetCheckResult、QualityIssue、DatasetSnapshot、
候选 FitnessEvaluation 与 AssetRelease 目标 API。检查结果和 Snapshot/Release 保持
追加不可变，质量处置只以 `lock_version` 推进 QualityIssue；Snapshot DTO 只公开
manifest hash，不公开对象存储 URI。候选 FitnessEvaluation 在 Release 创建前按
DataContract 用途、范围、语义、质量与 degraded 证据计算，以 `release_id=null`
明确区别于消费端对既有 Release 的评估。production 发布只允许 admin，要求固定
确认短语和 15 分钟内的 allowed 评估；服务端按原 `evaluated_at` 重新计算 hash，
再经 `StrictProductionDataGate` 与 generation+lock_version CAS 发布。

`DM-30C` 已于 2026-07-30 开放统一数据访问面。`POST /data/query` 只接受 typed
Release/Snapshot selector、显式范围/时点/口径/字段和行数/扫描预算；服务端派生
consumer identity，固定一次不可变版本并返回带结果 hash 的 Ed25519 QueryReceipt。
`POST /data/exports` 不信任客户端结果或回执，而是重新执行正式查询、验签并核对版本、
行数和结果 hash 后提交不可变 Arrow/Parquet；外部只得到 opaque artifact ref，
不会得到 object URI、文件路径或内部 SQL。`GET /data/lineage` 从已闭合事实生成
有界 typed nodes/edges，下游 consumer 只对 operator/admin 可见。旧 DataHub 同名
lineage route、查询函数与 DTO 已直接删除。生产对象存储与生产签名密钥仍未装配；
随后进入 `DM-31`。

`DM-31` 已于 2026-07-30 建立独立 `packages/wealth_quant_data` 薄 SDK。同步/异步
client、typed selector/request、资产资源、DataRun 轮询、Query/Export 结果投影均
只复用目标 OpenAPI；完整 QueryReceipt 原样保留，Arrow IPC 使用与服务端相同的
canonical hash 校验。JSON preview 可转为 Arrow/Pandas/Polars，但不重算或替代
服务端版本证据。受限 Agent 工具只提供资产目录、contextual fitness、research
preview、typed lineage、经宿主确认的 Run 创建和状态查询；preview、字段、扫描量
和 lineage 节点均有硬上限，不开放 export、发布、waive、任意 SQL 或来源/质量写入。
SDK 与 Agent 不导入服务端实现，也不实现第二套来源选择、质量门或 point-in-time
规则。

G4 日 K 隔离链路里程碑已于 2026-07-30 通过。聚合验收用真实 FastAPI 应用、
目标应用服务、Repository resolver 与 DuckDB 内核分别承接 API、SDK 和 Agent
消费，三种入口解析到同一 Snapshot/Release，并对账 QueryReceipt 的
manifest/query/result hash、scope、semantics、fields 和 rows。每次消费仍保留独立
receipt identity 与签名，以维持追加式审计语义。静态门禁覆盖目标 route、
composition、domain/application/infrastructure、Worker 和 SDK，确认新运行时不导入
旧 DataHub 模块、旧表或旧服务；旧 products/workspace route 仍未切换。下一阶段为
`DM-32` 前端生成类型、API client 与隔离工作区骨架。

G6 资产迁入里程碑已于 2026-07-30 通过。目标目录包含
`cn_a_instruments`、`cn_a_trade_calendar`、`cn_a_daily_bars`、
`cn_a_trading_status`、`cn_a_adjustment_factors`、
`cn_a_corporate_actions`、`cn_a_financial_facts`、`fx_rates`、
`interest_rates`、`gics_classifications`、`etf_holdings`、
`market_documents` 与 `derived_market_features` 共 13 个正式资产。
来源型资产使用冻结 Stream schema、永久身份、三时态和专用失败关闭规则；公司行动
支持显式零事件覆盖，财务三表全部 required，文档只接受白名单 HTTPS 与内容寻址
原文。派生特征的 MaterializationDefinition 不含 Source Stream，只接受四个不可变
上游 Snapshot，并冻结 manifest、计算代码和参数 hash。完整目录 DAG 无环；隔离
deploy/activate、active quality policy、逐资产 research Snapshot/Release、
DuckDB point-in-time query 与 frozen baseline 均已验证。

以下是截至 2026-07-25 的 G8 前迁移历史，仅用于说明被替换系统的演进，不属于当前
运行时：`cn_a_daily_bars`、`cn_a_trade_calendar`、`cn_a_trading_statuses`、
`cn_a_adj_factors` 和 `cn_a_corporate_actions` 五条旧数据产品切片曾落地：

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
- Python 研究、标准事件回测、组合风险、日度绩效、再平衡和订单已完成各自决策窗口内的 Snapshot 双读切片；研究收益标签绑定复权因子，标准 `raw` 事件回测绑定公司行动，风险、绩效与交易决策均绑定复权因子和公司行动，交易另绑定正式日历与停复牌。FX、行业、因子模型和实时/收盘估值仍使用原有点时版本证据。首个 Release 尚未建立时仍显式标记兼容模式，但真实 production 交易失败关闭；这些旧路径将在彻底重构的原子切换中直接删除，不进入新系统。

以上兼容入口、双读和热投影是当前实现事实，不是目标架构能力。彻底重构时必须按实施蓝图一次性切换并删除，不得把它们包装成长期兼容层。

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

### 数据资产是唯一用户语义

用户、前端、Agent 和策略面对的稳定业务语义统一称为“数据资产”(`DataAsset`)。资产可以是一张表、一组时序、事件集合、文档集合或派生特征，但不等于字段、单条记录、物理表或 SourceStream。每个资产通过版本化 `DataContract` 定义与来源无关的 schema、主键、三时态、质量、存储和访问契约；来源差异由 `MaterializationDefinition` 承接。

当前 `DataProductSpec` 是必须清除的旧实现名。目标架构直接建立 `DataAsset`、`DataContract` 及新表，不提供 ORM、repository、DTO 或 route 兼容。`DatasetSnapshot` 表达不可变数据版本，`AssetRelease` 表达某用途通道的一次发布，不再增加第二套用户可见“产品”语义。

数据源边界明确区分：

- `SourceConnector`：TuShare、AKShare 或文件协议的软件连接器；
- `Source`：某环境实际配置的一组访问参数、凭证、额度和用途；
- `StreamDefinition`：connector 声明的一组同类原始记录，例如 API resource、表或文件集合；
- `SourceStream`：某 Source 实际启用的 stream 及其覆盖、额度和连接级配置；
- `MaterializationDefinition`：从一个或多个 SourceStream，或从已发布的上游资产 Snapshot，生成目标资产的版本化定义。

### 带契约的数据资产优先

用户和业务消费者面对的是带契约的数据资产，不是供应商 API、数据库表或同步脚本。每个资产必须声明稳定 asset key、`DataContract`、时间语义、主键、质量门禁、来源选择政策、更新目标和消费方式。

### 控制面与数据面分离

- 控制面负责目录、配置、命令、查询、权限、审批、任务状态和发布状态。
- 数据面负责抓取、标准化、质量检查、分区写入、快照发布和批量查询。
- API 不在 HTTP 请求内执行真实同步；“立即执行”只表示高优先级投递。
- PostgreSQL 不保存大型原始响应和大规模时序事实。

### 不可变事实与可变投影分离

原始对象、来源修订、质量检查结果、规范化分区和数据快照均不可变。`research`、`production` 等 release channel 的当前投影，以及工作台摘要和问题处置状态可以变化，但必须保留发布代次和审计。

### 时间点正确

所有可进入历史研究、风险计算或绩效重建的数据必须支持：

- `effective_at`：事实对业务生效的时间。
- `known_at`：市场或系统能够知道该事实的时间。
- `ingested_at`：系统实际接收该事实的时间。

历史查询必须显式提供决策时点，并只选择当时已经生效且已经可知的来源版本。

### 永久证券身份

证券数据先解析到永久 `instrument_id`，再进入 canonical、snapshot 和业务消费链。ticker、source symbol 和券商 symbol 只在边界和历史证据中保留。

### 显式数据口径

价格复权、连续合约映射、交易时区、频率、是否填充、常规或盘前盘后时段均属于查询契约，不得成为不可见的全局默认值。交易与事件回测使用原始价格和公司行动事实；研究转换使用显式 `raw`、`qfq`、`hfq` 或其它版本化口径。

## 体系化参考模型

### 最小用户心智模型

内部可以有完整的版本、分区、步骤、血缘和质量对象，但普通用户只需要理解五个一级对象：

| 用户对象 | 回答的问题 | 默认动作 |
| --- | --- | --- |
| 数据来源 `Source` | 数据从哪里来，访问是否可用 | 配置、探活、查看额度 |
| 数据资产 `DataAsset` | 系统提供什么稳定业务数据 | 查看契约、覆盖、质量和用法 |
| 自动化 `AutomationPolicy` | 何时、因为什么条件物化资产 | 立即运行、定时、暂停 |
| 运行 `Run` | 本次下载和转换执行到哪里 | 查看进度、取消、重跑 |
| 快照 `DatasetSnapshot` | 哪一版不可变数据可用于研究或生产 | 预览、比较、发布、追溯 |

`MaterializationDefinition`、SourceStream、asset check、partition、watermark 和 manifest 属于详情或高级管理能力，不应成为首次使用数据模块的前置知识。

前端遵循“一项一页”：

- 资产详情聚合契约、物化定义、自动化、运行、质量、快照和使用方式；
- 数据源详情聚合 source、stream、健康、额度和依赖资产；
- 顶层运行、质量和快照工作区只处理跨资产的运维队列；
- 页面永远优先展示“是否可用、为什么、下一步做什么”，再展示底层证据。

### 数据资产层级

数据模块采用主流 asset-oriented 模式，把“数据是什么”置于“任务怎么跑”之前：

```text
DataAsset
  -> DataContract                  结构、语义和访问契约
  -> MaterializationDefinition     如何由来源或上游资产生成
  -> AssetMaterialization          某次 Run 生成的 canonical 分区集合
  -> DatasetSnapshot       不可变数据版本
  -> AssetRelease          research / production 等发布通道的追加历史
  -> QueryReceipt          某个消费者实际读取的版本和查询摘要
```

关键区分：

- `DataAsset` 是逻辑资产，不等于数据库表、Parquet 路径或 SourceStream。
- `DataContract` 和 `MaterializationDefinition` 是设计时定义，`AssetMaterialization` 和 `DatasetSnapshot` 是运行时事实。
- `MaterializationDefinition` 类似 asset definition 或 model，`Run` 是一次执行。
- `MaterializationDefinition` 只保存受控 transform/planner registry key、代码 hash、
  参数与资源契约以及 capability/upstream asset 输入；不保存 secret、queue、具体
  SourceStream、Snapshot 或 release head。
- `DatasetSnapshot` 永久不可变，`AssetRelease` 是把 Snapshot 发布到用途通道的追加事件。
- `QueryReceipt` 属于访问和血缘证据，不是另一个数据副本。

任何正式物化都冻结一个版本向量：

```text
data contract version
  + materialization definition version / code hash
  + source selection policy version
  + quality policy version
  + Source / SourceStream revision
  + upstream snapshot references
  + scope / parameters
  -> canonical partitions
  -> dataset snapshot
```

只有版本向量和输入都相同，系统才可以复用确定性产物。

### 资产类型

所有资产共享同一生命周期和查询证据，但不强迫它们使用相同的物理存储。`AssetKind` 表达资产的真实数据形态，并选择默认策略；它不创建平行执行框架：

| `AssetKind` | 典型数据 | 默认权威存储 | 默认分区/查询 |
| --- | --- | --- | --- |
| `reference` | 证券身份、交易日历、市场规则 | PostgreSQL 专用时态表 + Snapshot | 市场/有效期，点时查询 |
| `timeseries` | 日 K、FX、估值、因子 | canonical Parquet + Snapshot | 日期桶，列式批量查询 |
| `event` | 公司行动、停复牌、公告元数据 | 稀疏 Parquet 或专用时态表 + Snapshot | 事件日期/实体，点时查询 |
| `document` | PDF、HTML、授权文件 | 原文对象存储 + 检索投影 + Snapshot | 文档 ID/发布时间，受限正文读取 |
| `derived` | 复权行情、特征、模型输入 | feature Parquet + Snapshot | 上游 Snapshot 和 as-of 分区 |

`AssetKind` 可以预置 partition、retention、preview、quality 和 serving policy；`DataContract` 可以显式覆盖。选择类型不改变 `DataAsset`、Run、Snapshot、Release 或 lineage 契约。

### 生命周期、健康和用途就绪分离

系统不得用一个 `status` 同时表达配置状态、运行状态、数据质量和交易准入：

| 概念 | 含义 | 示例 |
| --- | --- | --- |
| lifecycle | 定义是否可被新运行使用 | `draft / active / deprecated / retired` |
| run status | 某次执行处于什么阶段 | `queued / running / quality_blocked / succeeded / failed` |
| health | 数据资产当前总体运行健康 | `healthy / degraded / unhealthy / unknown` |
| fitness | 对特定用途、范围和时点是否适用 | `allowed / review / blocked` |

`AssetHealth` 是后端生成的多维 read model，至少包含：

- contract：是否存在可用 active 版本和 materialization definition；
- source：Source、SourceStream、凭证和额度是否可用；
- freshness：最近成功发布是否满足 SLA；
- coverage：默认观察范围是否完整；
- quality：最近相关检查是否通过；
- release：目标用途是否存在可解析版本；
- pipeline：最近运行是否连续失败或积压。

`fitness` 不是 `DataAsset` 的静态字段，而是函数：

```text
evaluate_fitness(
  asset,
  purpose,
  required_scope,
  decision_time,
  requested_semantics
) -> allowed / review / blocked + findings + resolved_snapshot
```

该结果称为 `FitnessEvaluation`，表达“特定数据是否适合特定用途”，而不是含义模糊的全局 ready 状态。工作台可以缓存“默认范围 + 当前时点 + research/production 用途”的摘要，但必须标注评估上下文。研究、风险和交易调用方仍在任务开始或提交前按真实范围重新评估，不能信任过期的首页绿灯。

### Schema 演进

数据契约发布前执行类似 API contract 的兼容性检查：

- 增加 nullable 字段、扩大允许值且不改变口径，通常为 backward-compatible；
- 删除或重命名字段、改变主键/实体键/时间语义、缩窄类型或改变单位，属于 breaking；
- source 原始 schema 改变只影响 stream/materialization definition，不自动改变公共数据契约；
- breaking 变更必须创建新 `DataContract` 版本，并明确旧 Release 和消费者迁移期；
- materialization 在写 canonical 前执行 schema preflight，名称、类型、nullable、单位和语义不匹配即失败；
- DataContract 验证结构，AssetCheck 验证数据内容，二者不得互相替代。

### 设计时与运行时分离

| 类别 | 对象 | 变化方式 |
| --- | --- | --- |
| 设计时目录 | `SourceConnector`、`StreamDefinition`、`DataAsset` | 随代码或受控目录变更 |
| 设计时版本 | `DataContract`、`MaterializationDefinition`、`AssetCheckDefinition`、`SourceSelectionPolicy` | 发布新版本，不原地修改 active 版本 |
| 运行配置 | `Source`、`SourceStream`、`AutomationPolicy` | vault 引用、权限控制、乐观并发和审计 |
| 运行事实 | `Run`、`TaskRun`、`RunPartition`、`ExecutionAttempt`、`ExtractionEvent`、`AssetCheckResult` | 追加记录，不回写历史事实 |
| 数据事实 | `RawObject`、`CanonicalPartition`、`DatasetSnapshot` | 内容寻址或不可变 manifest |
| 可变引用 | `asset_release_heads`、fitness、watermark、工作台摘要 | 保存代次、来源和变更审计 |
| 消费证据 | `QueryReceipt`、消费者 lineage | 随研究、风险、绩效或交易运行追加 |

### 五个平面

```mermaid
flowchart TB
    Catalog["资产与契约平面<br/>DataAsset / Contract / Materialization Definition / Check"]
    Source["采集平面<br/>Connector / Source / Stream / Secret / Quota"]
    Orchestration["编排平面<br/>Automation / Run / Task / Partition / Watermark"]
    Storage["存储与版本平面<br/>Raw / Canonical / Materialization / Snapshot / Release"]
    Serving["服务与治理平面<br/>Query / SDK / Agent / RBAC / Lineage / Audit"]

    Source --> Orchestration
    Catalog --> Orchestration
    Orchestration --> Storage
    Catalog --> Storage
    Storage --> Serving
    Catalog --> Serving
```

各平面只能通过明确端口协作：

- 目录不保存运行状态；
- Source 不定义资产公共 schema；
- Scheduler 不执行 Source 请求；
- materialization 不选择 secret、队列或 release channel；
- 存储层不决定某 Snapshot 是否可用于交易；
- Web、SDK 和 Agent 不重写 point-in-time、来源选择或质量门。

### 三个闭环

#### 定义闭环

```text
注册 SourceConnector
  -> 配置 Source
  -> 发现/启用 SourceStream
  -> 定义 DataAsset 与 DataContract
  -> 注册 MaterializationDefinition 与 AssetCheckDefinition
  -> dry-run
  -> 激活 SourceSelectionPolicy
```

#### 物化闭环

```text
AutomationPolicy / 手工物化请求
  -> Run
  -> RawObject
  -> AssetMaterialization
  -> AssetCheckResult
  -> DatasetSnapshot
  -> AssetRelease
  -> watermark
```

#### 消费闭环

```text
消费者声明用途、实体、决策时点和口径
  -> 解析并冻结 Release/Snapshot
  -> 有界查询
  -> 返回数据 + QueryReceipt
  -> 保存消费者血缘
  -> 质量或来源修订时反查影响范围
```

### 十条设计不变量

1. 数据资产稳定身份与 source、物理存储和某次运行解耦。
2. 设计时定义与运行时实例分离；active 定义不可原地修改。
3. 触发时间、数据范围和执行目标是三个正交维度。
4. schema/主键/时间语义属于契约，数据内容断言属于质量检查。
5. 原始对象和已发布 canonical 事实不可变，修订形成新版本。
6. Snapshot 是不可变内容，Release 是带用途和代次的命名引用。
7. release channel 只在查询或 Run 开始时解析一次，长任务不漂移。
8. 资产依赖形成 DAG，但中间 task 不必冒充独立资产。
9. source-specific 字段、参数和错误只能存在于 connector/materialization 边界。
10. Web、Python SDK、Agent 和内部业务端口共享一套服务端查询语义和版本证据。

### 主流系统模式映射

WealthQuant 借鉴成熟概念，但不引入相应平台作为运行依赖：

| 主流模式 | 对应系统 | WealthQuant 映射 | 保留差异 |
| --- | --- | --- | --- |
| connector、configured source、stream、connection/sync | Airbyte | `SourceConnector`、Source、`StreamDefinition`、`SourceStream`、`AutomationPolicy + Run` | 目标存储和 canonical 发布固定，不建设任意 destination |
| software-defined asset、dependency、materialization、partition、asset check、automation | Dagster | `DataAsset`、`MaterializationDefinition`、AssetMaterialization、RunPartition、AssetCheck、AutomationPolicy | 复用现有 Celery/Worker，不引入 Dagster runtime |
| model contract、model version、data test、exposure | dbt | `DataContract`、兼容性策略、AssetCheckDefinition、消费者血缘 | materialization 可由 Python/source/raw 驱动，不限 SQL model |
| immutable snapshot、time travel、branch/tag、write-audit-publish | Apache Iceberg | `DatasetSnapshot`、显式 Snapshot 查询、AssetRelease、staging 质量门 | 当前使用 Parquet + manifest，不提前引入 Iceberg 表格式 |
| Dataset、Job、Run 和可扩展 facets | OpenLineage | DataAsset/physical dataset、MaterializationDefinition、Run、schema/quality/version facets | 内部先实现对齐的事件模型，可后续接外部 lineage backend |
| Entity、FeatureView、historical retrieval、point-in-time join | Feast | `entity_keys`、派生资产、`PointInTimeQueryPort` | 不建设在线特征服务；保留投资领域三时态和 Snapshot 证据 |

这一映射的目的，是采用行业已经验证的边界和命名，而不是把多个平台的全部对象机械复制进项目。

## 目标架构

```mermaid
flowchart LR
    Web["数据决策工作台"] --> API["Data Control API"]
    Agent["Agent 工具"] --> API
    SDK["Python SDK"] --> API
    API --> Catalog["Data Asset Catalog"]
    API --> Runs["Run / TaskRun"]
    API --> Releases["DatasetSnapshot / AssetRelease"]

    Runs --> Outbox["Transactional Outbox"]
    Outbox --> Worker["Data Worker"]
    Worker --> Connector["SourceConnector"]
    Connector --> Extract["ExtractionEvent"]
    Extract --> Raw["RawObject"]
    Raw --> Materialize["MaterializationDefinition"]
    Materialize --> Quality["AssetCheck / QualityPolicy"]
    Quality --> Publish["原子提交 Snapshot / AssetRelease"]

    Raw --> Objects["对象存储"]
    Publish --> Lake["Canonical Parquet"]
    Publish --> PG["PostgreSQL 元数据"]

    API --> Query["统一查询与 Fitness 端口"]
    Research["研究 / 回测 / 风险 / 交易"] --> Query
    Query --> DuckDB["DuckDB / Arrow"]
    DuckDB --> Lake
```

数据流固定为：

```text
DataAsset
  + DataContract
  + MaterializationDefinition
  + SourceSelectionPolicy
  + AutomationPolicy / Manual Request
  -> Run
  -> ExtractionEvent
  -> RawObject
  -> AssetMaterialization
  -> AssetCheckResult
  -> DatasetSnapshot
  -> AssetRelease
  -> Research / Risk / Trading / Review
```

任何消费者都不能跳过 canonical 和 Snapshot 直接读取 Source 响应。

## 核心领域对象

| 对象 | 主要职责 | 不变量 |
| --- | --- | --- |
| `DataAsset` | 定义逻辑数据资产的稳定身份 | asset key 永不复用，不绑定 source 或物理表 |
| `DataContract` | 定义 schema、主键、三时态和访问契约 | active 版本不可原地修改 |
| `SourceConnector` | 定义供应商或协议的接入软件 | 只保存受控 registry key；稳定 code 下修订只追加 |
| `Source` | 定义环境中的访问配置、凭证引用和额度 | secret 不进入普通 config、API 或日志 |
| `StreamDefinition/SourceStream` | 定义原始记录集合及某 Source 的实际启用配置 | stream schema 与 source 级额度分离 |
| `MaterializationDefinition` | 定义从 raw 或上游 Snapshot 生成资产 | 输入、代码 hash 和输出契约版本明确 |
| `SourceSelectionPolicy` | 定义主源、备源、交叉校验和故障策略 | 来源切换必须产生新版本 |
| `AutomationPolicy` | 定义触发、范围、物化目标和重叠策略 | 已触发运行冻结 policy revision |
| `Run` | 表示一次物化、回补、重放、校验或发布 | 冻结定义、输入、范围和触发原因 |
| `TaskRun` | 保存 extract、transform、check、commit 等任务 | 每步有输入、输出、幂等键和检查点 |
| `ExecutionAttempt` | 保存 Worker 对某任务的一次执行尝试 | 记录队列、租约、心跳、重试和取消 |
| `RunPartition` | 保存逻辑分区、游标、来源选择和恢复点 | checkpoint 只在安全提交后推进 |
| `ExtractionEvent` | 保存一次 SourceStream 请求或交付的不可变事实 | 请求、响应、来源和 RawObject 引用不可丢失 |
| `RawObject` | 保存不可变原始载荷引用 | 只按内容 hash 标识，可被多个 ExtractionEvent 引用 |
| `CanonicalPartition` | 保存标准化 Parquet 分区元数据 | schema、分区和转换版本明确 |
| `AssetMaterialization` | 记录一次 Run 对资产产生的分区集合 | 引用 contract、definition、input 和 partition |
| `AssetCheckDefinition` | 定义内容、跨源和用途质量规则 | 与 DataContract 分离并版本化 |
| `AssetCheckResult` | 保存不可变检查事实 | 不能因问题已处理而改写检查结果 |
| `QualityIssue` | 保存人工确认、豁免与关闭工作流 | 处置问题不删除原检查证据 |
| `DatasetSnapshot` | 冻结可复现的数据版本清单 | 内容不可修改，修复生成新快照 |
| `AssetRelease` | 把 Snapshot 发布到 `research`、`production` 等通道 | 发布必须乐观并发并写审计 |
| `LineageEvent` | 关联 Dataset、Job、Run、input 和 output | 能从下游反查受影响上游版本 |
| `QueryReceipt` | 保存消费者实际读取的版本、范围和口径 | 结果必须可复现且 release channel 已冻结 |

`Run` 是用户可见的编排实例，说明“为什么执行、物化了什么、产出了什么”；`ExecutionAttempt` 是 Worker 级尝试，说明“由哪个 Worker 在哪个队列执行、租约、心跳和重试”。一个 TaskRun 可以有多次 ExecutionAttempt，但只有一个最终任务状态，避免两个并行运行状态机。

状态机必须由领域层的显式转移表约束：Run 的终态为 `succeeded / failed /
cancelled / quality_blocked`；TaskRun 重试使用 `waiting_retry` 并追加
ExecutionAttempt；Attempt 退出后不可重开；物化质量失败进入 `quarantined`
而非 committed。`degraded` 不是状态，只能附着在 `succeeded` 上并冻结原因。
用户按失败重跑时创建新的 queued Run 并关联原 Run，不能重开原终态记录。

## 数据契约

每个 `DataAsset` 声明 asset key、名称、描述、domain、owner、`AssetKind`、可见性和数据分级。每个 `DataContract` 至少声明：

- 所属 `asset_key`、contract version 和 schema；
- 数据粒度、业务主键和永久实体键；
- 市场、资产类别、频率、时区和币种；
- `effective_at`、`known_at`、`ingested_at` 字段；
- 价格复权、填充和交易时段口径；
- canonical 字段、类型、精度、单位和 nullable 约束；
- 分区与排序策略；
- 支持的 SourceConnector 和 SourceStream capability；
- 新鲜度、覆盖率和保留策略；
- schema、nullable、主键、实体键、单位和时间字段等结构约束；
- 关联的 AssetCheckDefinition 和 QualityPolicy 版本；
- 允许的消费者和授权边界；
- 依赖的交易日历、市场规则、公司行动或上游资产。

契约定义应使用可校验的 Pydantic/Python 模型，并按能力域拆分目录。不得继续把所有 connector、asset、字段映射、SLA 和页面文案集中在一个超大目录文件中。

## 来源政策与修订

`SourceSelectionPolicy` 必须明确：

- primary Source；
- fallback Source；
- cross-check Source；
- 最大陈旧期、请求限额和失败阈值；
- 是否允许降级发布；
- 跨源差异容忍度；
- 选择粒度是整个资产、市场、证券还是分区；
- 何时必须人工批准。

政策候选以 `MaterializationDefinition + Source + 可选 SourceStream` 为最小绑定，
并通过资产/契约、definition/契约、stream/source 复合外键防止跨上下文拼接。覆盖
过滤必须采用可判定的维度集合；多个 primary 只有覆盖互斥时才可同时启用，因此每个
分区至多解析出一个主定义。来源角色、优先级和覆盖只存在于版本化政策项，不是 Source
的固有属性。

系统不得在运行时跨 Source 静默补洞。若使用 fallback：

1. 运行和分区标记 `degraded`；
2. 快照冻结实际来源和策略版本；
3. 生成跨源差异或缺口证据；
4. 下游门禁根据用途决定允许、关注或阻断。

同一业务主键发生上游修订时追加来源版本，不覆盖旧事实。默认查询可以返回指定决策时点的最新可知修订，但必须能够回查所有物理版本。

## 资产物化方式

### 输入选择与物化类型

所有外部和派生数据通过统一 `RunRequest` 进入执行内核，不允许业务服务临时调用 SourceConnector。请求只选择目标与范围，资产如何生成由 MaterializationDefinition 决定：

| `selection_mode` | 适用场景 | 关键约束 |
| --- | --- | --- |
| `incremental` | 日 K、停复牌、FX、财务和公告增量 | 从已发布 watermark 继续，成功发布后才推进 watermark |
| `range` | 新增市场、首次初始化、历史回补 | 显式范围，限制单片范围、并发和 source 配额 |
| `partitions` | 定向修复已知分区 | 必须提供稳定 partition key，不扩大范围 |
| `replay` | 上游修订、connector 升级或质量问题重算 | 必须引用冻结 RawObject 或上游 Snapshot，不覆盖旧产出 |

MaterializationDefinition 的 `materialization_kind` 独立取值：

| 类型 | 真实用途 | 关键约束 |
| --- | --- | --- | --- |
| `ingestion` | 从 SourceStream 提取并标准化结构化记录 | RawObject 必须先提交 |
| `import` | 受控文件或对象交付 | 校验许可、文件 hash、schema 和整批原子性 |
| `document` | PDF、HTML、公告附件 | HTTPS 白名单、大小/类型限制和独立解析进程 |
| `transformation` | 因子、特征、指数派生和聚合 | 只能读取已发布上游 Snapshot，冻结代码和参数 |

当前中低频范围不建设通用 tick 流。若未来需要盘中实时数据，实时订阅只能形成独立的 ephemeral feed 和分钟级资产，不能把 Redis 或 WebSocket 消息当作唯一历史事实。

### 运行请求契约

`RunRequest` 至少包含：

- `asset_key` 和目标 contract version；
- `source_id` 和 `source_selection_policy_id`；
- `trigger_origin`、`selection_mode`、`run_target`、优先级和触发原因；
- 市场、`instrument_id` 集合或受控 universe 引用；
- `start_at`、`end_at` 和请求知识截止时间；
- 分页、分片和 connector-specific 参数的受控映射；
- `requested_by`、权限范围和审计上下文；
- 稳定幂等键；
- 最大行数、最大对象大小、超时和重试预算。

connector-specific 参数只能存在于 SourceConnector 输入，不进入研究、风险和交易领域。用户提交 ticker 时，应用层必须在创建 Run 前解析为 `instrument_id`；原始 source symbol 作为请求证据保留。

### SourceConnector 输出

所有 SourceConnector 输出统一 `RawEnvelope`，至少包含：

- Source、Stream 或交付包标识；
- 规范化请求摘要和 source request ID；
- 请求开始、响应结束和实际获取时间；
- Source 声明的事件时间、发布时间或数据日期；
- HTTP 状态、分页游标、配额和限流证据；
- 媒体类型、编码、压缩方式、行数和完整性状态；
- Source 提供的 checksum（如有）；
- connector version；
- `complete / partial / empty / failed` 状态和结构化错误分类。

Execution Engine 通过 `RawObjectStore` 端口把 Connector 响应流写入对象存储、计算并验证 hash，再提交 `RawObject + ExtractionEvent`。SourceConnector 不感知对象存储实现；只有原始正文和提取证据都安全提交后，提取任务才可成功。数据库和日志不得保存 token、Authorization header、签名 URL、完整 cookie 或 source secret。

### 物化与发布步骤

```text
discover
  -> plan partitions
  -> fetch page/file
  -> persist RawObject
  -> normalize canonical batch
  -> resolve permanent identity
  -> validate contract and quality
  -> write CanonicalPartition
  -> assemble DatasetSnapshot
  -> publish AssetRelease
  -> advance watermark
```

具体规则：

1. Automation Evaluator 只发现到期 AutomationPolicy 并创建 Run，不直接抓取。
2. backfill 先依据市场日历、source 限额和目标分区生成 `TaskRun`。
3. 每一页或每一文件先落 raw，再标准化；标准化失败时 raw 仍可用于重放。
4. `partial` 响应不得冒充完整分区；只有契约允许时才可形成降级 snapshot。
5. watermark 以“已发布 canonical 覆盖到哪里”为准，不以 Source 已响应或任务已开始为准。
6. 重试从最近安全检查点继续；重复 payload hash 和幂等键必须复用已有 raw object。
7. Source 返回空集时必须区分“合法空数据”“无权限”“请求参数错误”和“上游故障”。
8. 质量阻断只把目标分区放入 quarantine，不删除 raw、步骤和检查结果。

## 存储边界

### PostgreSQL

保存：

- 数据资产、source、来源选择政策和授权元数据；
- pipeline/job 状态、步骤、租约、心跳和统计；
- raw object、canonical partition、snapshot 和 release 清单；
- 质量检查摘要、问题处置和血缘；
- 市场主数据、证券身份、交易日历、市场规则和小型业务事实；
- 面向前端的有界读模型。

不得长期在 PostgreSQL 保存大型 source payload、大规模行情、财务时间序列、因子矩阵或研究中间结果。

目标数据平台对象统一使用独立的 `data_platform` schema 和独立 SQLAlchemy
`MetaData`。schema 由 Alembic 创建并归当前迁移角色所有；迁移事务只使用
`SET LOCAL search_path TO data_platform, public`，不修改数据库或角色的持久
`search_path`。`PUBLIC` 不具有该 schema 的 `CREATE` 权限，应用部署角色必须显式
获得 `USAGE`，迁移角色才具有 `CREATE`。新旧 metadata 之间禁止跨 schema 外键，
切换关系通过离线迁移证据而非运行时数据库耦合建立。

目标目录中的 `DataAsset` key 是永久身份，资产退役只改变生命周期，不删除或复用
key。`DataContract` 使用 `(data_asset_id, version)` 唯一版本、canonical schema/
definition hash 和每资产单 active 约束。字段 schema、业务键、三时态、grain、
partition、storage、access、retention 与 compatibility 都冻结在契约修订中；
active 修订不可原地改写，breaking 变更必须追加新版本。上述约束由领域验证、
SQLAlchemy 生命周期事件和数据库 trigger 共同执行，不依赖未来页面或 API 自律。

SQLite 只承担自动化测试，不是目标部署数据库。测试进程必须显式启用
`DATA_PLATFORM_SCHEMA_TRANSLATE_FOR_TESTS=1`，再以连接级
`schema_translate_map` 将 `data_platform` 映射到默认 schema；该选项不得出现在
development、staging 或 production 的运行配置中。空库迁移测试必须执行完整
Alembic 链，不能通过跳过目标表来伪造兼容。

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

分区优先使用资产、市场、频率和日期桶，避免按 symbol 产生高基数小文件。写入过程先生成临时对象并校验 hash，最后以 manifest 原子提交；读者只能看到已提交快照。

### DuckDB / Arrow

研究和批量查询通过内部 `SnapshotQueryPort` 访问 Arrow table、Arrow batches 或受控 DataFrame。API 只提供目录、摘要、预览和小型聚合，不通过浏览器下载完整数据集。

只有在 Parquet + DuckDB 无法满足已量化的数据量、延迟或并发指标时，才评估 Iceberg、Delta Lake 或 ClickHouse。

### 事实所有权

| 数据形态 | 权威存储 | PostgreSQL 中允许保存的内容 |
| --- | --- | --- |
| Source 原始响应或文件 | 对象存储 `RawObject` | URI、hash、大小、媒体类型、请求摘要和保留策略 |
| 大规模 canonical 时间序列 | Parquet + `DatasetSnapshot` | 分区清单、统计、质量摘要和 release 指针 |
| 证券身份、日历、规则和公司行动等小型时态事实 | PostgreSQL 专用时态表 | 完整领域事实，同时可导出到 snapshot |
| 因子、特征和大型派生结果 | feature Parquet + snapshot | 定义、版本、覆盖和制品引用 |
| 前端概览、最新状态和小型查询表 | PostgreSQL 可重建 read model | 投影值、`as_of`、来源 snapshot 和重建版本 |
| 编排执行事实 | PostgreSQL `Run` / `TaskRun` / `ExecutionAttempt` | 状态、任务、租约、进度、错误和统计 |
| 临时缓存 | Redis 或进程内缓存 | 不保存唯一事实 |

专用 PostgreSQL 表若是 canonical 数据的热查询投影，必须满足：

- 由指定 snapshot 确定性重建；
- 每行保存或可追溯到 `snapshot_id`、partition 和 source hash；
- 不允许业务写路径绕过 snapshot 单独修改；
- 与 Parquet 不一致时以已发布 snapshot 为准并触发重建。

### 对象与分区命名

推荐对象 key：

```text
raw/{asset_key}/{source_key}/ingest_date=YYYY-MM-DD/
  run={run_id}/part-{sequence}-{sha256}.{ext}

canonical/{asset_key}/contract={contract_version}/
  market={market}/frequency={frequency}/year=YYYY/month=MM/
  part-{sha256}.parquet

feature/{asset_key}/contract={contract_version}/
  as_of=YYYY-MM-DD/part-{sha256}.parquet

snapshot/{asset_key}/{snapshot_id}/manifest.json

quarantine/{asset_key}/{run_id}/
  part-{sha256}.parquet
```

对象 key 不包含 token、用户邮箱、券商账号、签名参数或其它 secret。默认不按 symbol 分区，避免产生大量小文件；symbol 和 `instrument_id` 通过 Parquet 统计与排序实现裁剪。

canonical 行至少包含资产业务字段，以及适用时的：

- `instrument_id` 或其它稳定实体键；
- `effective_at`、`known_at`、`ingested_at`；
- `source_key`；
- `source_hash` 和 `raw_object_id`；
- schema/transform version；
- 质量标记。

### 稳定标识与 canonical hash

- `AssetKey`、`SourceKey`、`StreamKey` 和 `DefinitionCode` 使用小写
  `snake_case` ASCII 标识；稳定身份不使用 display name、数据库 surrogate key
  或迁移限定词。
- `ContractVersion` 和各类 revision 从 1 开始，历史版本不得复用。
- `TimeRange` 固定使用非空、有界的 `[start, end)` 语义；输入必须带明确时区，
  进入领域对象后归一化到 UTC。
- `PartitionKey` 由排序后的有限维度集合组成；`DataScope` 冻结 TimeRange、
  有限分区和有限实体集合，相同集合不因调用方输入顺序不同而改变身份。
- canonical JSON 使用 UTF-8、object key 字典序、紧凑分隔符和原始 Unicode；
  禁止 NaN、Infinity、非字符串 object key、无序集合及未声明的任意对象。
- aware datetime 归一化为 UTC、六位微秒和 `Z` 后缀；Decimal 归一化为无冗余
  尾零的十进制字符串。领域值对象必须显式声明自己的 canonical 表示。
- 稳定内容哈希只使用 `sha256:<64 位小写十六进制>`。相同逻辑输入必须产生
  相同 canonical JSON 和 hash；修改类型语义、时间、版本、范围或引用必须改变
  所在 manifest 的 hash。

### 保留、压缩和删除

- raw 对象默认压缩保存；具体期限由数据许可和 `DataContract.retention_policy` 决定。
- 被任一 snapshot、审计、研究运行或交易证据引用的对象不得删除。
- canonical 和 feature Parquet 使用适合分析查询的列式压缩，默认优先 Zstandard。
- 临时写入对象必须在发布成功后清理，失败残留由独立回收任务按有限 TTL 处理。
- quarantine 数据在问题解决、重新发布和审计保留期结束前不得删除。
- 删除只能从“未被引用的对象清单”执行，不能对 bucket、资产根目录或未解析 glob 做递归删除。
- 备份 manifest 必须同时覆盖 PostgreSQL 元数据、对象存储版本和 snapshot manifest。

## `DatasetSnapshot` 与发布

`DatasetSnapshot.manifest` 至少冻结：

- `asset_key` 和 `contract_version`；
- `source_selection_policy_version_id`；
- snapshot 的 `as_of` 和创建原因；
- `instrument_id`、市场和时间覆盖；
- `effective_at`、`known_at`、`ingested_at` 范围；
- canonical partition URI、行数、min/max、文件 hash 和 schema hash；
- Source、RawObject 和 Run 引用；
- 转换代码版本与参数；
- 复权、时区、交易日历和市场规则版本；
- 质量门禁结果、开放问题和降级状态；
- 上游 snapshot；
- manifest 自身的 canonical hash。

快照生成与发布流程：

```text
AssetMaterialization
  -> AssetCheckResult
  -> quality blocked: quarantine
  -> quality passed: DatasetSnapshot
  -> FitnessEvaluation
  -> AssetRelease
  -> compare-and-swap asset_release_heads
```

`DatasetSnapshot` 创建后永久不可变，不再承载 `ready`、`released` 或 `superseded` 等混合状态。是否允许发布由带用途与范围上下文的 `FitnessEvaluation` 决定；`research` 可以按政策接受非阻断关注项，但研究运行必须继续冻结 findings。发布只追加 `AssetRelease` 并以 compare-and-swap 更新 `asset_release_heads`，不修改 Snapshot 或历史 Release。

## 数据使用方式

### 统一消费端口

数据按用途通过不同端口消费：

| 端口 | 消费者 | 返回内容 | 禁止 |
| --- | --- | --- | --- |
| `AssetCatalogQuery` | Web、运维和应用查询 | 资产、contract、覆盖、质量、release 和恢复动作 | 返回完整大数据集 |
| `SnapshotQueryPort` | 研究、回测、风险和批量分析 | Arrow table、Arrow batches 或受控 DataFrame | 读取未发布分区或 source 原始字段 |
| `PointInTimeQueryPort` | 因子、财务、公告和历史决策 | 按 decision time 折叠后的最新可知版本及版本证据 | 仅按 `effective_at` 选择最新记录 |
| `ProductionDataGate` | 交易、组合和日终任务 | fitness、production release、阻断和精确事实引用 | 自动接受 research 或 degraded release |
| `DataPreviewQuery` | 浏览器资产详情 | 有界行数、脱敏字段和摘要统计 | 下载完整 raw payload 或任意 SQL |
| `ArtifactExport` | 授权导出和复现 | 指定 snapshot 的受控文件或短期下载地址 | 无审计、无范围的 bucket 访问 |

业务代码只依赖这些应用端口及其领域 DTO，不依赖 SQLAlchemy model、Parquet 路径、DuckDB SQL 或 connector SDK。

### 查询契约

`SnapshotQuery` 至少要求：

- `asset_key`；
- 显式 `snapshot_id`，或可在查询开始时解析并冻结的 release channel；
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

release channel 只能在查询或 Run 开始时解析一次。长任务开始后即使 channel head 指向新快照，也必须继续读取已冻结的 Snapshot。

### 各业务域的使用规则

#### 研究与因子

- 研究运行必须显式创建或绑定 snapshot，不读取“数据库当前最新值”。
- 没有满足范围和质量要求的 `research` Release 时直接阻断，不允许 `legacy_hot_projection`、旧热表 fallback 或运行时双读。
- Python sandbox 只接收受控 Arrow/JSON snapshot 或只读挂载，不接收对象存储写权限和应用数据库凭证。
- 财务、公告、行业和其它低频数据通过 `PointInTimeQueryPort` 按每个决策时点选择版本。
- notebook 探索可以查询 `research` release，但提交正式运行时必须冻结具体 snapshot。
- 因子和特征形成新的派生资产，必须发布自己的 Snapshot 并记录所有上游 Snapshot，不能只保存在 notebook 临时文件中。

#### 回测

- 事件回测使用 `raw` 价格、公司行动和版本化市场规则，避免对复权价格再次派息或拆股。
- 向量化研究可以使用显式复权序列，但结果契约必须记录 normalization。
- 同一回测内的行情、日历、证券身份、公司行动、FX 和成本模型必须有一致的知识截止。
- fill-forward、停牌日、缺失值和退市后的处理由版本化执行语义决定，不能由 DataFrame 默认行为决定。

#### 风险与组合

- 风险计算绑定明确 snapshot 或当时的 `production` release，并冻结实际解析结果。
- 显式 Snapshot 必须属于 `production` Release；未建立 Release、覆盖不足或质量未通过时直接失败关闭，不允许读取旧热投影。
- 收益率计算必须声明价格口径、观察窗口和缺失处理。
- 风险门禁返回所用分区、FX、行业、因子和新鲜度证据，不能只返回一个数值。
- optimization 产生的派生矩阵和候选结果作为运行制品保存，不反写原始市场数据。

#### 交易与日终任务

- 交易只能使用 `production` release 和 `ProductionDataGate` 返回的最新 fitness evaluation。
- 停复牌、价格限制、FX、公司行动和市场规则缺失或陈旧时失败关闭。
- 订单提交使用 raw 可交易价格；研究用 qfq/hfq 不得进入订单价格。
- 为降低提交延迟可以读取 PostgreSQL 热投影，但每条投影必须可追溯到 production snapshot 和 `as_of`。
- 交易执行中的券商报价、订单和成交属于执行领域事实，不混入 DataHub canonical 行情。

#### 绩效与复盘

- 历史重建读取账本快照和当日冻结的数据引用，不重新解析今天的 release channel head。
- 日度绩效保存实际使用的行情、FX、公司行动、基准和 snapshot lineage。
- 原始收盘价负责估值，复权因子只提供口径证据，公司行动产品只提供源事实证据；现金、股份和成本基础变化只读取不可变公司行动账本，三者不得交叉重复计算。
- 数据修订不会静默重写已对账绩效；需要重建时创建新 generation 并保留旧结果。

#### Web 工作台

- 首屏只读取有界 read model，展示 health、fitness、覆盖、新鲜度、质量和恢复动作。
- 资产详情的小型预览默认不超过契约上限，并显示 Snapshot、时间口径和是否截断。
- 浏览器不直接执行 DuckDB SQL，不读取对象存储 secret，也不下载完整 raw 响应。
- mutation 只创建命令或处置记录；页面刷新后以服务端投影为准。

### 按数据类型的获取、存储与使用矩阵

| 数据类型 | 主要获取方式 | 权威存储 | 主要使用方式 |
| --- | --- | --- | --- |
| 市场、交易所、证券身份 | 外部 Source API、受控 CSV、权威生命周期文件 | PostgreSQL 时态表；研究导出形成 snapshot | 身份解析、universe、交易准入和历史代码映射 |
| 交易日历和市场规则 | 交易所/Source API、受控规则维护 | PostgreSQL 版本事实 + snapshot | 调度、回测时钟、订单门禁和缺口检查 |
| 日 K、分钟线、成交量和金额 | Source 增量 API、历史回补 | raw object + canonical Parquet + production 热投影 | 研究、回测、风险、估值和交易前价格证据 |
| 复权因子 | Source API、公司行动派生校验 | canonical Parquet 或小型版本表 + snapshot | 显式生成 qfq/hfq；交易仍读取 raw |
| 公司行动和停复牌 | Source API、交易所/发行人权威文件 | PostgreSQL 不可变时态事实 + snapshot | 回测事件、账户 entitlement、交易门禁和绩效 |
| 财务报表和财务指标 | Source API、授权文件 | raw object + canonical Parquet；小型读投影 | point-in-time 因子、研究证据和风险分类 |
| FX 与利率 | 官方 API、Source API | canonical Parquet/版本表 + snapshot | 估值、换汇、风险、绩效和现金门禁 |
| 行业、指数和 ETF 持仓 | 授权文件、发行人/指数 Source API | raw object + canonical Parquet；ETF 小型快照事实 | 行业暴露、基准、ETF 穿透和组合限制 |
| 新闻、公告和文档 | Source API、HTTPS 白名单归档 | 原文对象存储 + PostgreSQL 检索/关联投影 | 事件雷达、研究证据和影响分析 |
| 因子、特征和模型输入 | Data Worker 从已发布 snapshot 派生 | feature Parquet + DatasetSnapshot | 训练、打分、因子风险和研究复现 |

## 任务与发布一致性

所有数据命令均遵守：

1. API 校验权限、资产、范围和幂等键。
2. 在同一事务内创建 `Run`、首批 `TaskRun` 和 outbox event；Worker 每次领取任务时追加 `ExecutionAttempt`。
3. 返回 `202 Accepted`、`run_id` 和查询地址。
4. Worker 通过租约领取任务并持续写 heartbeat。
5. 步骤完成后保存不可变输入、输出和检查点。
6. 可安全重试的步骤按幂等键重放。
7. publish 只切换 manifest 或 release，不逐行修改已发布数据。
8. 取消只停止未完成步骤，不删除已形成的原始证据。

目标状态下，“立即执行”与“自动化触发”使用同一 Run/Task 路径，只在触发原因、优先级和计划时间上不同。不存在未迁移数据集的兼容例外；未进入资产目录的数据不可执行。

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

质量检查定义按 `validity / completeness / uniqueness / freshness / coverage /
identity / consistency / cross_source / business_rule` 标准维度分类。质量政策通过有序
check spec 冻结实际检查 `id + code + version`，分别声明 research 与 production 的
warning/error 数量、比例和必备维度；production gate 不得比 research gate 更宽松。

`AssetCheckResult` 冻结实际 DataContract、AssetCheckDefinition、QualityPolicyVersion、
Run、AssetMaterialization、可选 PartitionKey、metrics、findings、证据引用、执行时间
和结果 hash，是禁止 UPDATE/DELETE 的追加事实。重新检查产生新 result，不能把原失败
改为通过。

问题处置通过规范化关联单独记录 `open / acknowledged / resolved / waived`。
`QualityIssue` 只能关联同一资产契约的现有结果；resolved/waived 后证据关联冻结。
`waived` 必须说明负责人、理由、用途、有效期和批准人，并通过政策限定批准角色、
最长时限和职责分离，且不能删除或改写阻断证据。

血缘模型至少能够回答：

- 哪个 ExtractionEvent、SourceStream 请求和 RawObject 生成了该分区；
- 哪次 Run、哪个 SourceConnector、哪个 MaterializationDefinition 和哪个 DataContract 生成了该 Snapshot；
- 哪些研究、风险、绩效和交易证据消费了该 snapshot；
- Source 修订或质量问题会影响哪些下游结果。

内部事件结构应与 OpenLineage 的 dataset、job、run、input 和 output 概念对齐，但当前不要求部署独立 OpenLineage 服务。

## 后端代码边界

目标目录按依赖方向收敛：

```text
app/domain/data/
  assets.py
  contracts.py
  sources.py
  materializations.py
  automations.py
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
  connectors/
  materializations/
  query/

app/workers/data/
  tasks.py
  scheduler.py
  task_runner.py
```

规则：

- HTTP route 只处理鉴权、参数、状态码和错误映射。
- application command 持有事务、权限、幂等和审计边界。
- domain 不导入 FastAPI、SQLAlchemy、Celery 或 connector SDK。
- SourceConnector 只输出标准 raw envelope，不直接写业务表。
- materialization 只接受版本化输入并输出 canonical batch。
- Worker 只调用 application 用例，不直接拼装 ORM 和提交事务。

## 前端信息架构

保留“数据”一级导航，内部围绕投资用例组织：

| 路由 | 用户问题 |
| --- | --- |
| `/data` | 哪些数据能力可用，当前先处理什么 |
| `/data/assets` | 系统有哪些数据资产，覆盖和状态如何 |
| `/data/assets/[assetKey]` | 该资产的契约、物化、质量、快照和消费者是什么 |
| `/data/automations` | 哪些自动化规则何时运行，如何暂停或触发 |
| `/data/sources` | Source 是否可用，凭证、额度和 Stream 如何 |
| `/data/runs` | 哪些同步、回补或发布正在运行，如何恢复失败 |
| `/data/quality` | 哪些问题阻断研究或交易，如何处置 |
| `/data/snapshots` | 哪些数据版本可复现，如何创建、比较和发布 |

资产详情按需加载以下视图：

- 概览与下一步动作；
- 覆盖、新鲜度和缺口；
- schema 与时间语义；
- 来源政策和跨源差异；
- 质量检查与问题；
- snapshot 与 release；
- 血缘、下游消费者和影响分析；
- 小型记录预览。

前端只展示后端提供的 `AssetHealthRead`、`FitnessEvaluationRead` 和恢复动作。筛选、分页和选中对象进入 URL；每个 route 独立拥有 query 和 mutation；服务端状态使用统一 query key 管理，写命令成功后精确失效相关 read model。大列表服务端分页，血缘和记录详情按需读取。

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
| 研究快照 | 按 `as_of + universe + assets` 创建 | manifest 可重算、hash 稳定 |
| 结果复现 | 使用指定 snapshot 重跑 | 输入版本、口径和身份一致 |
| 交易前门禁 | 查询 production fitness | 新鲜度、停复牌、FX、公司行动和规则均可证明 |
| Source 故障 | 按来源选择政策降级或阻断 | 决策、证据和恢复路径明确 |
| 影响分析 | 从问题或 snapshot 反查消费者 | 能定位受影响研究、风险、绩效和订单证据 |

## 迁移原则

采用“隔离建设、离线验证、停机迁移、原子切换、强制清除”：

1. 新架构使用独立 package、表、对象前缀和 route 建设，不导入旧代码。
2. 以纵向切片在隔离环境完成全部目标资产，但不把新旧系统同时部署为生产真相。
3. 正确性验证读取切换前冻结的 golden dataset、manifest 和 hash，不在业务请求中双读。
4. 维护窗口内停止旧 Scheduler、Worker 和写 API，执行幂等离线数据迁移。
5. 一次性切换 API、前端、Agent、SDK、研究、风险、绩效和交易消费者。
6. 同一发布删除旧 route、service、model、task、catalog、页面和环境配置；生产 schema 删除旧表。
7. 回滚只允许整体恢复旧部署制品和数据库备份，新代码不得保留旧表 fallback。

每条开发切片必须记录目标事实所有者、离线验证基线、最终删除的旧对象、切换检查和整体回滚步骤。不存在双读期、双写期或兼容窗口。

## 验收指标

- 所有手工物化 API 在有界时间内返回 `202`，不等待 Source 网络和批量落库。
- 任一发布快照可以通过 manifest 和文件 hash 验证。
- 相同输入、代码和策略生成相同 snapshot hash。
- point-in-time 查询不会读取决策时点之后才可知的修订。
- source 原始字段不会出现在研究、风险和交易领域接口中。
- PostgreSQL 不保存新的大型 raw payload 或大规模 canonical 时间序列。
- 坏分区不会污染已发布 snapshot。
- 数据问题能够反查下游消费者和影响范围。
- 数据工作区首屏只读取有界 read model，详情和大列表按需加载。
- 前端不维护第二套数据 fitness 状态机。

## 行业设计参考

本文借鉴但不直接复制以下设计：

- [QuantConnect LEAN 数据请求与复权模式](https://www.quantconnect.com/docs/v2/writing-algorithms/securities/asset-classes/us-equity/requesting-data)：数据频率、交易时段、填充和复权口径必须显式。
- [Airbyte Sync Modes](https://docs.airbyte.com/platform/using-airbyte/core-concepts/sync-modes)：将源端读取方式与目标端写入语义正交组合；本项目进一步把触发、范围和执行目标分离。
- [Dagster Assets](https://docs.dagster.io/guides/build/assets/defining-assets) 与 [Asset Checks](https://docs.dagster.io/guides/test/asset-checks)：以逻辑数据资产、依赖、物化、分区、自动化和检查组织数据平台。
- [dbt Model Contracts](https://docs.getdbt.com/docs/mesh/govern/model-contracts) 与 [Data Tests](https://docs.getdbt.com/docs/build/data-tests)：结构契约和数据内容断言分别建模，breaking change 显式版本化。
- [Feast point-in-time joins](https://docs.feast.dev/getting-started/concepts/point-in-time-joins)：历史特征按实体决策时间选择当时可见版本。
- [OpenLineage Object Model](https://openlineage.io/docs/spec/object-model/)：以 Dataset、Job、Run 和 extensible facets 表达设计时与运行时血缘。
- [Apache Iceberg](https://iceberg.apache.org/docs/latest/) 与 [Branching and Tagging](https://iceberg.apache.org/docs/latest/branching/)：以 manifest、不可变快照、命名引用和审计分支支持原子提交、时间旅行及发布；当前仅借鉴概念，不引入运行依赖。
