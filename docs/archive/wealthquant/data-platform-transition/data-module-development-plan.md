# 数据模块分轮开发计划

类型：动态开发计划
状态：G9 已完成，等待独立生产切换授权
最后核验：2026-07-31（第三次全链路验收）
权威范围：每轮对话的开发边界、依赖顺序、验收证据、切换批次和阶段交接

> 领域模型、术语和最终架构以[数据模块架构与用例](../../../overview/data-module-architecture.md)为准；表模型、API、SDK、UI、迁移和旧代码清除要求以[数据模块彻底重构实施蓝图](data-module-refactoring-plan.md)为准。本文只回答“下一轮具体开发什么、做到什么程度才可以进入下一轮”。

## 一、执行约定

### 1.1 一轮对话只完成一个阶段

- 用户说“继续开发数据模块”且没有指定阶段时，执行“当前检查点”中的下一阶段。
- 不在同一轮提前实现下一阶段；发现后续优化只记入阶段日志或风险清单。
- 每轮开始先检查工作树、上一阶段证据和本阶段依赖，不覆盖用户已有修改。
- 每轮结束必须留下可运行、可测试、可继续的工作树；不得以“后续会补测试”结束阶段。
- 阶段完成后更新本文的当前检查点和实施日志，再把下一阶段作为唯一建议入口。
- 除非用户明确要求，不自动创建分支、暂存、提交、推送或部署。

### 1.2 当前检查点

| 字段 | 当前值 |
| --- | --- |
| 阶段总数 | 80 个小阶段（含字母子阶段） |
| 下一阶段 | `DM-59`，但仅在用户对具体 production 环境、制品版本和维护窗口作出独立明确授权后执行 |
| 进行中 | 无 |
| 最近完成 | `DM-64` 第三次生产等价全链路验收 |
| 可部署状态 | **工程制品满足发布准入**。`DM-61..DM-64` 已闭合 durable 执行、production 数据面、可观测性和第三次全链路验收；这表示制品可进入经批准的切换流程，不表示已经部署到真实 production |
| 生产切换许可 | **未授权、未执行**。本轮请求只覆盖 `DM-61..DM-64`，不得据此执行 `DM-59` |

### 1.3 阶段完成契约

每个阶段同时满足以下条件才可标记完成：

1. **范围完整**：阶段交付物全部实现，没有只建空壳、TODO 或未接线的伪完成。
2. **依赖单向**：目标代码不导入旧 data model、repository、route、DTO、catalog、task 或兼容 facade。
3. **测试充分**：新增行为有失败先行或等价回归测试；执行本阶段定向命令。
4. **静态健康**：相关 Ruff、mypy、前端 lint/typecheck 通过，无新增忽略规则掩盖错误。
5. **迁移安全**：涉及数据库时验证空库 upgrade；高风险迁移额外验证 downgrade/upgrade 或明确不可逆边界。
6. **中文一致**：用户文案、日志、错误和测试描述遵循仓库中文规范，技术标识保持约定英文。
7. **文档同步**：更新必要的开发、运维、OpenAPI 或变更记录；本文追加阶段日志。
8. **交接明确**：最终说明已改文件、验证命令、残余风险和下一阶段 ID。

任何一项不满足时，该阶段保持“进行中”或“阻塞”，不能为了推进编号而标记完成。

### 1.4 通用验证基线

每轮至少运行：

```bash
git diff --check
uv run --project apps/api ruff check <本轮后端文件>
uv run --project apps/api mypy --config-file apps/api/pyproject.toml apps/api/app
uv run --project apps/api pytest <本轮定向测试> -q
```

涉及前端时追加：

```bash
npm run lint --workspace web
npm run typecheck --workspace web
npm run test --workspace web -- <本轮定向测试>
```

涉及路由、构建、依赖或切换时追加：

```bash
npm run build --workspace web
```

每个里程碑末尾执行：

```bash
./scripts/wealth-quant test verify
```

前端用户流程变化按[测试指南](../../../development/testing.md)使用 Chrome 完成图形化验证。工具不可用时先说明限制并取得确认，不用静态检查冒充浏览器验收。

## 二、阶段依赖总览

```mermaid
flowchart LR
    G0["G0 基线与边界<br/>DM-00A..04"]
    G1["G1 元数据模型<br/>DM-05..11D"]
    G2["G2 控制面<br/>DM-12..18"]
    G3["G3 数据面<br/>DM-19..26C"]
    G4["G4 首个纵向切片<br/>DM-27..31"]
    G5["G5 Web 工作台<br/>DM-32..36"]
    G6["G6 资产扩展<br/>DM-37..45B"]
    G7["G7 消费者迁移<br/>DM-46..49"]
    G8["G8 离线迁移与清除<br/>DM-50..58"]
    G9["G9 最终验收收敛<br/>DM-60..64"]
    DM59["DM-59 生产原子切换<br/>单独授权"]

    G0 --> G1 --> G2 --> G3 --> G4 --> G5 --> G6 --> G7 --> G8 --> G9 --> DM59
```

不得跳过里程碑门禁。可以在同一里程碑内重新排序没有依赖关系的阶段，但必须先修改本文并说明原因。

## 三、G0：基线、隔离与领域内核

### `DM-00A` 盘点旧对象与建立清除清单

目标：让旧系统的删除范围可以被机器检查。

交付：

- 新建机器可读的旧符号、旧 route、旧表、旧 Celery task 和旧前端路径清单。
- 盘点直接读取旧热表、`DataItemRecord`、`DataRawSnapshot`、旧 Snapshot/Release 和 provider adapter 的消费者。
- 建立“旧符号只能减少、不能增加”的初始测试，但此阶段不删除旧实现。

主要区域：

- `apps/api/tests/`
- `apps/api/tests/fixtures/datahub/`
- `docs/project/`
- 新建受控基线/denylist 文件

验收：

- denylist 能发现一次故意注入的旧符号。
- 清单覆盖 `app/datahub`、旧 application service、API、worker、ORM、Alembic、Web route/client/type。

### `DM-00B` 冻结数据正确性基线

目标：为新旧离线对账建立与旧运行代码解耦的 golden evidence。

交付：

- 为当前五个已验证资产冻结原始 fixture、canonical 输出、schema、行数和主键摘要。
- 冻结三时态范围、覆盖、质量结果、Snapshot/Release manifest 与 canonical hash。
- 建立只读取固定导出物的确定性校验器，不在未来新系统测试中调用旧 application service。

验收：

- 连续两次生成的 canonical hash 和 manifest hash 一致。
- 每个基线文件有来源、生成命令、时间语义和适用范围说明。
- 篡改一行数据、schema 或时间字段时校验器能够失败。

### `DM-01` 建立新 package 骨架与依赖边界

目标：创建完全独立的新代码边界，不实现业务行为。

交付：

- 建立 `domain/data`、`application/data`、`infrastructure/data`、`workers/data` 目标目录。
- 为各层建立只包含公开协议的 `__init__.py`，不从旧模块 re-export。
- 扩展架构边界测试：domain 不依赖 FastAPI、SQLAlchemy、Celery；application 不依赖 HTTP route；新 package 不依赖旧 data package。

验收：

- 新目录可导入。
- 旧依赖注入测试能准确失败。
- 不新增 `v2`、`new_*`、`*_next`、`legacy_*` 命名或兼容 facade。

### `DM-02` 建立通用值对象与稳定标识

目标：冻结跨模块共享的最小领域语言。

交付：

- `AssetKey`、`SourceKey`、`StreamKey`、`DefinitionCode`、`ContractVersion`。
- `DataScope`、`TimeRange`、`PartitionKey`、`Purpose`、`ReleaseChannel`。
- `SnapshotRef`、`SourceRef`、`MaterializationRef` 和稳定 hash 规范。
- 格式、大小、时区、空范围和序列化测试。

验收：

- 相同逻辑输入产生相同 canonical JSON/hash。
- 无效 key、无界范围、时区不明确和非法 channel 被领域层拒绝。

### `DM-03` 建立生命周期与运行状态机

目标：先验证状态语义，再引入 ORM。

交付：

- definition lifecycle、Run、TaskRun、ExecutionAttempt、AssetMaterialization 状态机。
- 合法转移、终态、取消、重跑、quality blocked 与 degraded 规则。
- `trigger_origin`、`selection_mode`、`run_target`、`materialization_kind` 正交枚举。

验收：

- 状态转移表覆盖全部枚举。
- 不存在 `partial_success`、全局 `ready` 或第二个运行状态机。
- 手工运行不需要临时 AutomationPolicy。

### `DM-04` 建立 `data_platform` schema 与迁移测试底座

目标：让新表可以隔离创建，同时保持现有 PostgreSQL/SQLite 测试链可验证。

交付：

- PostgreSQL 创建 `data_platform` schema 的 Alembic 基础迁移。
- SQLAlchemy metadata/schema 约定。
- SQLite 测试通过受控 `schema_translate_map` 或等价测试适配映射到默认 schema；生产不得降级到默认 schema。
- 空库 upgrade、近期 downgrade/upgrade 和 schema 存在性测试。

验收：

- PostgreSQL SQL 明确创建独立 schema、权限和 search path 策略。
- SQLite 迁移测试不跳过新表。
- 旧应用模型没有外键指向新 schema，新模型没有外键指向旧数据表。

里程碑门禁：

- 完整后端静态检查和测试通过。
- 新 package 对旧数据模块静态依赖为零。
- 只有通过门禁后才能创建目标业务表。

## 四、G1：目标元数据与运行事实模型

### `DM-05` SourceConnector 与 StreamDefinition 模型

交付 `source_connectors`、`stream_definitions` ORM、迁移、唯一约束、生命周期和 repository 协议。Connector 只保存受控实现引用和 schema，不保存凭证或运行健康。

验收重点：稳定 code 唯一、active revision 不可原地修改、任意 import path 被拒绝。

### `DM-06` Source、SourceStream 与健康事实模型

交付 `data_sources`、`source_streams`、`source_health_checks`。凭证只保存 vault reference；Source 不保存全局 primary/backup 角色。

验收重点：多 Source 可复用同一 Connector；角色只能存在于来源选择政策；API/日志序列化不泄漏 secret。

### `DM-07` DataAsset 与 DataContract 模型

交付 `data_assets`、`data_contracts`，包含 AssetKind、schema、键、三时态、partition、storage/access/retention policy 和 compatibility。

验收重点：asset key 永不复用；active contract 不可原地改写；breaking 变更必须新版本。

### `DM-08` MaterializationDefinition 与输入模型

交付 `materialization_definitions`、`materialization_inputs`，冻结 transform ref/version/code hash、参数 schema、资源政策和多输入关系。

验收重点：输入只能是 SourceStream capability 或上游 Snapshot；definition 不保存 secret、queue 或 release head。

### `DM-09` SourceSelectionPolicy 模型

交付 `source_selection_policies`、`source_selection_policy_entries`，表达 primary/fallback/cross-check、有序优先级、覆盖过滤和混源约束。

验收重点：Source 角色按资产与契约版本生效；政策 revision 不可变；同一分区默认只有一个主定义。

### `DM-10` 质量定义、政策和处置模型

交付 `asset_check_definitions`、`quality_policy_versions`、`asset_check_results`、`quality_issues`。

验收重点：DataContract 只声明结构，AssetCheckResult 保存内容检查事实，QualityIssue 处置不改写原结果，waive 有批准人、用途和期限。

### `DM-11A` 编排运行事实模型

交付：

- `data_automation_policies`
- `data_runs`
- `data_task_runs`
- `data_execution_attempts`
- `run_partitions`

验收重点：Run/TaskRun/ExecutionAttempt 没有重复终态所有权；冻结 revision、幂等键、租约和 checkpoint 约束完整。

### `DM-11B` 提取与 canonical 事实模型

交付：

- `raw_objects`
- `extraction_events`
- `canonical_partitions`
- `asset_materializations`

验收重点：RawObject 内容与 ExtractionEvent 请求事实分离；canonical 与 AssetMaterialization 不可原地覆盖。

### `DM-11C` Snapshot 与 Release 模型

交付：

- `dataset_snapshots`
- `asset_releases`
- `asset_release_heads`

验收重点：Snapshot 与 Release 追加不可变；`asset_release_heads` 使用 generation/乐观并发；相同 asset/channel/generation 唯一。

### `DM-11D` Lineage 与查询凭据模型

交付：

- `lineage_events`
- `data_query_receipts`

验收重点：

- lineage 事件 hash、Job/Run/Dataset 标识和 facets 可序列化。
- QueryReceipt 冻结 Snapshot、Release generation、scope、semantics、query/manifest/result hash。
- 两类事实都只追加，不保存原始查询结果正文或 secret。

里程碑门禁：

- 空库 upgrade 和本里程碑 migrations round-trip 通过。
- 表、索引、唯一约束、外键与蓝图逐项对账。
- 新 ORM 不出现在旧 `app.models` 聚合导出中；由新基础设施边界显式注册。

## 五、G2：目录与控制面服务

### `DM-12` Repository、Unit of Work 与事务边界

为 G1 聚合建立 repository 实现和 Unit of Work。application command 持有事务；route、Worker、Connector 和 materialization 不提交事务。

验收：repository 契约测试、回滚测试、并发版本冲突测试通过。

### `DM-13` AssetDefinition 编译器

实现 typed `AssetDefinition`、definition registry、依赖 DAG、稳定 hash 和编译产物；首批只使用最小示例资产，不接旧 catalog。

验收：重复 key、循环依赖、缺失引用、不兼容 schema 和非确定性编译均失败。

### `DM-14` Catalog deploy 与 definition 激活

实现编译 revision 登记、diff、dry-run、激活和历史解析命令。数据库只接收受控编译产物，不执行任意代码。

验收：相同 revision 幂等；active definition 变更形成新 revision；历史 Run 可解析旧 hash。

### `DM-15` Source 管理、探活和 secret 边界

实现 Source 创建/更新、凭证引用、SourceStream 启用、schema probe 和健康追加事实；暂不开放 HTTP。

验收：凭证不出现在 DTO、日志、异常和审计 diff；health projection 可从事实重建。

### `DM-16` CreateRun 与 transactional outbox

实现 `RunRequest -> Run + TaskRun + outbox` 单事务命令，冻结 contract、definition、policy、source、scope 和 idempotency key。

验收：重复请求复用同一 Run；API 式调用不执行外部网络；事务失败不残留半条 Run。

### `DM-17` AutomationPolicy evaluator

实现 once/cron/interval/market_calendar/asset_release 触发计算、firing key、overlap/catchup policy 和 next_fire_at 更新。

验收：多 evaluator 竞争只产生一个 Run；暂停政策不触发；修改政策不影响已创建 Run。

### `DM-18` TaskRun、租约、取消与恢复

实现 task 领取、ExecutionAttempt、lease、heartbeat、超时回收、取消和 retry；Worker 只调用 application command。

验收：失联 Worker 可安全接管；同一 TaskRun 只有一个最终状态；重试追加 attempt，不新建无关联 Run。

里程碑门禁：

- CreateRun 到 outbox 发布的无网络测试通过。
- Automation 并发与 Worker 故障注入通过。
- 无 route 或 Celery task 直接写 ORM。

## 六、G3：采集、物化、质量与查询数据面

### `DM-19` 分区规划、watermark 与配额

实现 incremental/range/partitions/replay 分区规划，安全 checkpoint，Source/Stream 配额账本和 watermark 提交条件。

验收：watermark 只在 Release 成功后推进；回补有界；重试不重复已提交页。

### `DM-20` RawObjectStore 与 ExtractionEvent

实现流式写入、SHA-256、内容去重、临时对象提交、ExtractionEvent 审计和失败清理。

验收：相同正文复用 RawObject，但每次请求保留独立事件；对象成功/数据库失败可回收；secret 已脱敏。

### `DM-21` SourceConnector protocol 与契约测试工具

实现 `RawEnvelope`、错误分类、分页、限流证据、fixture runner 和 connector registry，不接真实 provider。

验收：Connector 不依赖数据库、对象存储实现或业务资产；空响应、partial、429、401、500、超时和 schema drift 可统一分类。

### `DM-22` TuShare SourceConnector

用新 protocol 重新实现首批所需 TuShare Stream，不导入旧 provider/adapter。先覆盖日 K 所需 `daily`，其它 Stream 后续按资产阶段增加。

验收：fixture、分页、配额、脱敏和 RawEnvelope 契约通过；不触发真实网络测试。

### `DM-23` AKShare SourceConnector

用相同 protocol 实现日 K 备用/校验 Stream。

验收：与 TuShare 输出保持 source-specific raw 差异，但 capability 和错误语义一致。

### `DM-24` Materialization runner

实现 definition 查找、冻结输入加载、受控参数、Arrow batch 输出、资源限制和确定性指标。

验收：runner 不按 asset key 写 `if/elif`；transform 不能开 Session、调用 Connector 或解析可变 release head。

### `DM-25` Contract/AssetCheck、canonical commit 与 quarantine

实现 schema preflight、通用检查器、专属 evaluator registry、canonical Parquet 原子提交和 quality blocked 隔离。

验收：结构不符在写 canonical 前失败；坏分区不进入 Snapshot；修复生成新 partition，不覆盖旧文件。

### `DM-26A` Snapshot 与 Release 内核

实现：

- Snapshot manifest 与 canonical hash；
- AssetRelease 追加及 head compare-and-swap；
- 发布质量门和 generation 冲突处理。

验收：相同输入产生相同 Snapshot hash；production 不接受阻断结果；并发发布只有一个 head 更新成功。

### `DM-26B` LineageEvent 与 QueryReceipt 内核

实现：

- LineageEvent；
- 查询和消费事件的追加接口；
- QueryReceipt 构造、签名与持久化政策。

验收：任一 Snapshot 可反查输入 Run/Source/RawObject；任一正式查询可反查固定 Snapshot 和消费者。

### `DM-26C` 查询、导出、健康与适用性内核

实现：

- SnapshotResolver、SnapshotQueryPort、PointInTimeQueryPort；
- 有界 Arrow/DuckDB 查询和受审导出；
- AssetHealth projection 和带上下文 FitnessEvaluation。

验收：长查询冻结具体 Snapshot；production gate 不接受 research/degraded；DuckDB 查询有范围、字段和行数限制；fitness 必须提供 purpose/scope/decision_time/semantics。

里程碑门禁：

- 使用纯 fixture 完成一次 extract → raw → transform → check → canonical → snapshot → release → query。
- Worker 在每个提交边界退出的故障注入通过。
- 执行完整验证。

## 七、G4：日 K 纵向切片与访问契约

### `DM-27` `cn_a_daily_bars` AssetDefinition

建立日 K DataAsset/DataContract、TuShare/AKShare MaterializationDefinition、SourceSelectionPolicy、AssetCheckDefinition 和 AutomationPolicy 模板。

验收：两个来源的转换输出相同 canonical schema；永久 instrument_id、三时态、OHLC、唯一性和覆盖检查明确。

### `DM-28` 日 K 隔离端到端与冻结基线对账

在 `data_platform` 隔离环境运行 incremental、range、replay、fallback 和 cross-check，和 DM-00B golden baseline 比较。

验收：批准差异为零；重复运行不重复请求或发布；fallback/degraded 在 Run、Snapshot、Release 和查询凭据中可见。

### `DM-29` 资产与来源 HTTP API

开放 assets、contracts、materialization definitions、sources、streams、health check 的目标 API 和权限。

验收：OpenAPI 只有目标 DTO；route 只映射 application；分页、过滤、错误和 allowed actions 有测试。

### `DM-30A` 自动化与运行 API

开放 automations 与 runs，包括创建、列表、详情、取消、重跑和按政策立即触发。

验收：手工 Run 返回 `202`；写操作审计且鉴权；状态和错误码与 RunErrorCode 一致。

### `DM-30B` 质量、Snapshot 与 Release API

开放 asset check results、quality issues、snapshots、fitness evaluations 和 releases。

验收：处置不改写检查结果；production 发布需要明确确认、权限和通过的 FitnessEvaluation；并发冲突返回结构化错误。

### `DM-30C` 查询、导出与 lineage API

开放 query、exports 和 lineage。

验收：查询和导出默认有界；响应携带 QueryReceipt；lineage 返回 typed nodes/edges；不暴露对象存储任意路径或 SQL。

### `DM-31` Python SDK 与 Agent 工具

建立 `packages/wealth_quant_data` 薄 SDK 和受限 Agent 工具，复用 OpenAPI/应用端口。

验收：Arrow hash 校验、QueryReceipt 保留、异步轮询、preview 限制和权限确认通过；SDK/Agent 不实现第二套来源、质量或 point-in-time 规则。

里程碑门禁：

- 日 K 可通过 API、SDK 和 Agent 获取同一 Snapshot，并得到一致 QueryReceipt。
- 旧 route 尚未切换，但新实现完全不读取旧表或旧服务。
- 执行完整验证。

完成记录：G4 已于 2026-07-30 通过。聚合验收使用真实 FastAPI 应用、
`DataAccessService`、`RepositorySnapshotResolver` 和 DuckDB 查询内核，让 API、
SDK 与 Agent 分别消费同一正式日 K Snapshot；独立消费事件保留各自的 receipt
identity、签名和时间，同时严格对账 Snapshot/Release、manifest/query/result hash、
scope、semantics、fields 与 rows 等证据。静态门禁确认目标 route、composition、
domain/application/infrastructure、Worker 和 SDK 均不导入旧 DataHub 模块或旧表，
并确认旧 products/workspace route 未切换、目标 `/data/*` route 使用新 handler。
下一阶段为 `DM-32`。

## 八、G5：新数据工作台

> 开始本里程碑前必须完整复核[前端 UI 开发规范](../../../development/frontend-ui.md)。

### `DM-32` 前端生成类型、API client 与隔离工作区骨架

生成目标 OpenAPI 类型，建立单一 data client、query keys、错误映射和新工作区 frame。新页面暂不替换生产导航。

验收：不存在新的手写重复 DTO；client 不调用旧 products/items API。

### `DM-33A` 资产目录与详情页面

实现 `/data/assets` 和资产详情 tabs 的概览、契约、物化和使用基础视图，覆盖 loading/empty/error/permission 状态。

验收：health 与 fitness 分开显示；定义、运行事实和发布版本不混为同一状态。

### `DM-33B` 来源目录与详情页面

实现 `/data/sources`、Source 详情、Stream、健康、额度和依赖资产。

验收：Source 角色不被前端全局化；secret 永不回显；探活与配置修改有权限和恢复反馈。

### `DM-34` 自动化与运行页面

实现 AutomationPolicy 列表/表单、Run 列表/详情、步骤时间线、分区、取消和重跑。

验收：触发、范围、执行目标三个维度分开；前端不推导第二套状态机；恢复动作来自服务端。

### `DM-35A` 质量检查与问题处置页面

实现检查结果、QualityIssue 列表/详情和确认、解决、豁免流程。

验收：waive 收集用途/批准/期限；处置后仍可查看原始不可变检查证据。

### `DM-35B` Snapshot、Release 与发布页面

实现 Snapshot/Release 列表、manifest 摘要、版本比较和 production 发布确认。

验收：发布展示覆盖、质量、适用性和下游影响；Snapshot 与 Release 状态不混用。

### `DM-35C` 数据使用页面

实现 API/Python 示例、查询预览、QueryReceipt 和消费者影响视图。

验收：示例冻结显式口径和 Snapshot；预览有界；复制代码不包含 secret。

### `DM-36` 图形化、可访问性与构建验收

使用 Chrome 覆盖桌面/窄屏、键盘、焦点、表单标签、成功/空/加载/错误/恢复和危险确认流程。

验收：定向 Vitest、lint、typecheck、Next build 和图形化记录全部通过。

里程碑门禁：

- 新工作台在隔离入口完成日 K 全流程。
- 旧页面仍可供现有生产使用，但新页面没有任何旧 client/type/import。

完成记录：G5 已于 2026-07-30 通过。新建只依赖目标 OpenAPI 契约的
data platform client、query keys、错误映射与 Query Provider，在 `/data/assets`、
`/data/sources`、`/data/automations`、`/data/runs`、`/data/quality`、
`/data/snapshots` 和 `/data/access` 形成完整隔离工作台；资产、来源、运行、
质量问题、Snapshot 详情均具有稳定深链。页面按服务端事实分别表达 catalog health、
contextual fitness、Run/Task/Partition/Attempt、不可变检查证据以及 Snapshot/Release，
production 发布要求实时 allowed Fitness、原因和独立确认。旧生产页面仅暂时隔离到
`/data/products` 与 `/data/legacy/*`，未建立兼容 facade、双读或旧类型回流。
Chrome 桌面/390×844 窄屏、键盘、加载/空/错误/恢复和危险确认，以及 Vitest、
ESLint、TypeScript、Next.js build、目标 API、Ruff、strict mypy 和 OpenAPI
一致性验证全部通过。详细证据见
[G5 图形化验收记录](data-module-g5-acceptance.md)。下一阶段为 `DM-37`。

## 九、G6：资产逐项迁入

每个资产阶段统一完成 Definition、Connector Stream、Materialization、AssetCheck、Snapshot、Query、golden baseline 和消费者 fixture；不得只登记目录。

### `DM-37` 证券身份资产

迁入永久 instrument identity、identifier 历史和 point-in-time 解析。验收重点是代码变更、退市和跨市场标识不破坏稳定 identity。

完成记录：`DM-37` 已于 2026-07-30 完成。新增不接受路径、URL、凭证或动态代码的
受控身份登记 Connector/Stream，以 opaque delivery ref、发布时点和 SHA-256
校验完整交付；正式 `cn_a_instruments` 契约冻结永久 UUID、市场、交易所、币种、
证券类型、标识命名空间、闭区间有效期以及 known/ingested 双系统时点。转换拒绝跨
证券标识有效期重叠，代码变更、退市和跨市场标识都保留同一 `instrument_id`；
统一 point-in-time resolver 同时应用业务有效期、known_at 和 ingested_at，日 K
物化已改为直接消费该正式契约而非测试片段。Definition、SourceSelection、严格
QualityPolicy、自动化、Transform/Check registry、真实 Parquet Snapshot/Release、
DuckDB point-in-time query、冻结 golden baseline 和日 K consumer fixture 均通过。
下一阶段为 `DM-38`。

### `DM-38` 交易日历与市场规则资产

迁入 calendar/session/rule。验收重点是 market-calendar 自动化、半日市、节假日修订和历史决策时钟。

完成记录：`DM-38` 已于 2026-07-30 完成。正式 `cn_a_trade_calendar`
契约统一 calendar/session/rule，明确 open、closed、half_day、UTC 开闭市、
结算日、规则有效期及 known/ingested 修订时钟；受控 Stream、严格质量政策、
日 K market-calendar 自动化、节假日修订 point-in-time resolver、真实
Snapshot/Release、DuckDB 查询和冻结基线均已通过。

### `DM-39` 停复牌资产

迁入 trading status。验收重点是逐证券当日基线、已知时间和 production 交易门禁。

完成记录：`DM-39` 已于 2026-07-30 完成。新增
`cn_a_trading_status`，以永久证券身份、交易日和 known_at 为版本键，冻结
tradable/suspended/resumed/terminated 语义和逐证券日基线；production
交易门禁只接受点时可见且状态为 tradable 的事实。

### `DM-40` 复权因子资产

迁入 adjustment factor。验收重点是正值、来源修订、raw/qfq/hfq 语义和点时选择。

完成记录：`DM-40` 已于 2026-07-30 完成。新增
`cn_a_adjustment_factors`，强制 raw/qfq/hfq 因子严格为正，按生效日及
known/ingested 双时钟保留来源修订，并提供拒绝未知模式的统一点时解析器。

### `DM-41` 公司行动资产

迁入 corporate action。验收重点是稀疏零事件覆盖、修订、永久身份、回测事件和账户 entitlement 证据。

完成记录：`DM-41` 已于 2026-07-30 完成。新增
`cn_a_corporate_actions`，保存稳定 action UUID、永久证券身份、除权/登记/支付日、
现金和比例权益证据；受控 Stream 允许显式零事件分区，质量政策将其视为完整覆盖
而非缺数，并保留全部修订供回测和账户 entitlement 使用。

### `DM-42` 财务资产

使用 income/balancesheet/cashflow 多 Stream 物化财务事实。验收重点是 required input、合并主键、发布时间和未来数据泄漏。

完成记录：`DM-42` 已于 2026-07-30 完成。新增
`cn_a_financial_facts`，income_statement、balance_sheet 和
cash_flow_statement 三个 Stream 均为 required input；合并主键包含永久证券、
报告期、报表类型、科目与修订时点，published_at 晚于 decision time 的事实无法
进入点时查询。

### `DM-43` FX 资产

迁入 FX 与必要利率数据。验收重点是 currency pair、报价方向、时区、新鲜度和风险/估值口径。

完成记录：`DM-43` 已于 2026-07-30 完成。将 FX 与估值利率科学拆分为
`fx_rates` 和 `interest_rates` 两个资产：前者固定 BASE/QUOTE 报价方向并要求
正汇率，后者固定币种、期限、十进制年化利率和 day-count；两者均以 UTC
有效/已知/摄取时钟及新鲜度政策服务风险和估值。

### `DM-44A` GICS 分类资产

迁入授权文件型分类资产。验收重点是文件许可/hash、整批原子性、有效期和历史分类查询。

完成记录：`DM-44A` 已于 2026-07-30 完成。新增
`gics_classifications`，授权文件 SHA-256 与 license_ref 为必填，按整批
原子分区提交，保存分类层级、闭区间有效期和修订时点，支持历史分类点时查询。

### `DM-44B` ETF 持仓资产

迁入 ETF 持仓快照。验收重点是披露日期、成分身份、权重/数量口径、整批原子性和穿透计算输入。

完成记录：`DM-44B` 已于 2026-07-30 完成。新增 `etf_holdings`，ETF 与成分
均使用永久证券 UUID，按 ETF/披露日/修订整批原子提交；权重限定在 0..1 且同批
合计不超过 1，数量、市值不得为负，并明确币种以供组合穿透计算。

### `DM-45A` 公告、新闻与文档资产

迁入 document/event 资产。验收重点是白名单 HTTPS、原文归档、受限解析、正文权限、零信任文件处理和检索投影可重建。

完成记录：`DM-45A` 已于 2026-07-30 完成。新增 `market_documents`，
只接受交易所/法定披露站点白名单 HTTPS，拒绝用户信息和非白名单主机；每份原文
必须携带内容寻址 archive hash，正文权限仅允许 restricted/internal，契约冻结
无网络沙箱解析和可重建检索投影语义。

### `DM-45B` 派生行情、因子与特征资产

以已发布上游 Snapshot 生成复权行情、因子、特征和模型输入，不访问 SourceConnector。

验收重点：冻结全部上游 Snapshot、计算代码和参数；point-in-time join 无未来数据泄漏；上游修订能做影响分析并生成新 Snapshot，不覆盖历史产物。

完成记录：`DM-45B` 已于 2026-07-30 完成。新增
`derived_market_features`，物化只接受日 K、复权因子、财务事实和交易状态四个
不可变 Snapshot 输入，定义中不存在 Source Stream；输出逐行冻结上游 manifest
聚合 hash、计算代码 hash 和参数 hash，known/ingested 时钟阻断未来数据，新的
上游修订只生成新的内容寻址 Snapshot。

里程碑门禁：

- 目标资产目录完整，依赖 DAG 无环。
- 每个资产都有 active contract、至少一个可用 materialization、quality policy、research Snapshot 和查询测试。
- 执行完整验证和全资产 frozen baseline 对账。

## 十、G7：业务消费者改造

这些阶段只在隔离装配和测试环境绑定新端口；生产入口到 G8 才一次切换。

### `DM-46A` 研究与 Qlib 消费者

改造正式研究、参数扫描和 Qlib 为显式 Snapshot/QueryReceipt 输入。验收研究复现、标签 point-in-time 和数据 manifest 冻结。

完成记录：`DM-46A` 已于 2026-07-30 完成。研究运行、参数扫描和 Qlib
统一接收固定 Snapshot/Release/QueryReceipt 数据集；冻结代码、参数、输入 manifest
与复现 key，并对标签 `known_at`、`ingested_at` 执行决策时点门禁。

### `DM-46B` 回测与 Python sandbox 消费者

改造事件/向量化回测与 sandbox 数据挂载，删除新路径中的热表、旧 helper 和 fallback。验收公司行动语义和 sandbox 无数据库/对象写权限。

完成记录：`DM-46B` 已于 2026-07-30 完成。事件驱动与向量化回测共用冻结
数据 manifest，强制行情、复权、公司行动和交易状态输入；公司行动要求显式零事件
覆盖。sandbox 只读挂载 Arrow 输入，仅开放隔离 scratch，并拒绝数据库、对象写、
网络和宿主文件系统能力。

### `DM-47A` 风险消费者

改造行情、复权、公司行动、FX 和因子输入。验收 RiskSnapshot 冻结实际 Snapshot/Release/receipt，差异失败关闭。

完成记录：`DM-47A` 已于 2026-07-30 完成。RiskSnapshot 强制冻结行情、复权、
公司行动、FX 与派生因子的实际 Snapshot/Release/receipt 证据；资产间业务时间范围、
实体集合或决策时钟不一致时失败关闭。

### `DM-47B` 绩效消费者

改造行情、FX、公司行动和基准输入。验收日度绩效及归因保存实际 Snapshot/Release/receipt，历史重建不解析今天的 channel head。

完成记录：`DM-47B` 已于 2026-07-30 完成。日度绩效及归因制品冻结行情、FX、
公司行动、基准和账本版本，历史重建选择器只能使用制品中保存的固定 Snapshot/Release，
不表达或解析当前 channel head。

### `DM-48` 交易与市场状态消费者

改造 ProductionDataGate、停复牌、价格、FX、公司行动和规则输入。验收只能使用 production Release，fitness 按真实范围与时点重新评估。

完成记录：`DM-48` 已于 2026-07-30 完成。交易数据束强制使用 production Release，
覆盖停复牌、价格、FX、公司行动和市场规则；逐输入以实际固定 Release、scope、
decision time 和 semantics 调用正式 FitnessEvaluator，再经 ProductionDataGate
校验 allowed 结论，并对评估返回的 Snapshot/Release/manifest 身份二次闭合。

### `DM-49` Dashboard、Research Overview 与跨域影响分析

改造聚合 read model 和 lineage 反查。验收首页只读有界 projection，能从 Source/检查/Snapshot 反查研究、风险、绩效和交易影响。

完成记录：`DM-49` 已于 2026-07-30 完成。建立只读且限制 1..100 条的 Dashboard
与 Research Overview projection，并从消费者制品的真实证据反查 Source、检查结果或
Snapshot 对研究、风险、绩效和交易的影响；超限结果显式标记截断。

里程碑门禁：

- 所有业务消费者在隔离测试中只依赖新端口。
- 静态扫描确认新消费者不导入旧 data application/model/provider。
- 全领域定向测试和完整验证通过。

## 十一、G8：离线迁移、切换与强制清除

`DM-50` 至 `DM-58` 属于同一个不可拆分部署的 cutover batch。可以分多轮对话开发和提交，但任何中间状态都不得部署到生产。

### `DM-50` 一次性导出器与冻结 manifest

实现只读旧系统的离线导出工具，导出配置、历史审计、必要 raw/canonical/snapshot 映射和 hash；应用运行时不得 import。

验收：重复导出结果一致；导出不修改生产；secret 只输出 vault 引用。

完成记录：`DM-50` 已于 2026-07-30 完成。新增只读、确定性的离线 export bundle，
按冻结旧清单导出记录、disposition、payload/table/manifest hash 与缺失表证据；
重复导出一致，已存在的不同 bundle 禁止覆盖，敏感值删除且只允许保留 vault 引用。

### `DM-51` 控制面离线导入器

导入 Source、Stream、DataAsset、Contract、Definition、Policy 和必要审计映射。

验收：导入幂等；每条旧对象都有 imported/recomputed/archived/dropped 明确处置。

完成记录：`DM-51` 已于 2026-07-30 完成。控制面导入器只接受已验 hash 的 bundle，
对 Source、Stream、DataAsset、Contract、Definition、Policy 与审计映射执行幂等
导入；未分类、篡改或 disposition 不闭合时失败，不建立运行时旧模型适配器。

### `DM-52` 数据事实离线导入与重建器

把旧 raw payload 写入新 RawObjectStore，重建 ExtractionEvent、canonical partition、Snapshot、Release 和 lineage；不原样复制通用 JSON 查询路径。

验收：对象 hash、行数、schema、三时态、覆盖和 manifest 与冻结基线一致。

完成记录：`DM-52` 已于 2026-07-30 完成。数据事实重建器把旧 raw 转为内容寻址
RawObject，重建 ExtractionEvent、canonical 物化、Snapshot/Release 与 lineage，
并闭合对象 hash、行数、schema、三时态、覆盖和 manifest；通用 JSON 查询记录只按
处置归档或删除，不复制为目标查询路径。

### `DM-53` 切换编排器、备份与恢复演练

实现 maintenance mode、停止旧 Scheduler/Worker/API 写入、最终增量导出、导入、验证、应用切换和整体恢复脚本。

验收：在生产副本完成第一次全流程演练；任一步失败可恢复旧制品与备份，不需要新系统读取旧表。

完成记录：`DM-53` 已于 2026-07-30 完成。建立十步显式切换状态机、不可覆盖 journal、
逐步 evidence hash、数据库备份与旧制品恢复引用；第一次 production-equivalent
副本演练通过，并以 `verify_target` 故障注入验证整栈恢复且
`legacy_reads_required=false`。

### `DM-54` 切换后端、Worker 与业务装配

在 cutover branch 将 main router、Worker、Scheduler、CLI、研究、风险、绩效和交易正式装配到新系统；旧实现保留但不可达，等待后续阶段删除。

验收：OpenAPI、Celery registry、CLI 和依赖图只暴露新入口；所有消费者测试通过。

完成记录：`DM-54` 已于 2026-07-30 完成。main router、Data Worker/Scheduler、
Celery registry、CLI、研究、风险、绩效和交易已装配到目标 Catalog/Run/Query/
Fitness/Release 端口；OpenAPI、task registry、CLI 和运行时依赖图不暴露旧入口。

### `DM-55` 切换前端并删除旧前端

将新工作台接入正式导航，删除 items/products/product-workspace 页面、旧 feature、client、types 和测试。

验收：前端 bundle 不包含旧 route、旧 API 字符串或旧类型；浏览器完整工作流和 production build 通过。

完成记录：`DM-55` 已于 2026-07-30 完成。主导航直接使用资产、来源、自动化、运行、
质量、Snapshot/Release 与查询接入七个工作区；items/products/market-data/legacy
页面、旧 feature/client/type/test 和统一兼容 client 已删除，bundle 负向扫描、
全量 Web 测试、Chrome 验收与 production build 通过。

### `DM-56` 删除旧后端代码与运行配置

删除旧 route、application service、DataHub catalog/provider/adapter/job、旧 worker task、旧 ORM 导出、CLI、环境变量和文档入口。

验收：旧符号 denylist 全部归零；旧 API 返回标准不存在响应；新代码不存在 fallback/dual-read/dual-write/compatibility facade。

完成记录：`DM-56` 已于 2026-07-30 完成。删除旧 route、application service、
DataHub catalog/provider/adapter/job、旧 worker task、ORM 导出、CLI、旧通用
DataItemRecord Python 访问和文档入口；冻结旧清单只作为审计证据保留。旧符号、
路径与 import denylist 归零，旧 API 返回 404，没有 fallback、dual-read、
dual-write 或 compatibility facade。

### `DM-57` 删除旧表、视图、权限和对象前缀

建立最终 Alembic 清除迁移及对象清理 manifest，删除旧数据表、视图、函数和权限；对象只按已验证的未引用清单清理。

验收：空库直接 upgrade 得到纯目标 schema；生产副本从旧 head upgrade 后无旧对象；禁止未解析 glob 或宽目录递归删除。

完成记录：`DM-57` 已于 2026-07-30 完成。新增不可逆 Alembic `0112` 终局迁移，
显式解除业务外键并删除旧表、视图/函数清单与权限；空库直升和旧 head 副本升级均
得到纯目标 schema。对象清理只接受带 hash、大小、零引用和核验证据的精确 key，
完整预检后删除，拒绝 glob、目录、上级路径或宽前缀操作。

### `DM-58` 第二次全量演练与发布准入

在新的生产副本按正式 runbook 完成第二次演练，执行完整测试、迁移验证、OpenAPI/route/task/bundle 负向扫描、备份恢复和浏览器验收。

验收：两次演练步骤和结果一致；RTO/恢复点、批准人、维护窗口、停止条件与回滚条件明确。

完成记录：`DM-58` 已于 2026-07-30 完成。第二个独立 production-equivalent 副本按
正式十步 runbook 演练，步骤与状态和第一次一致；固化第二次演练精确对象清理
manifest，完成故障恢复、迁移、完整 API/SDK/Web、OpenAPI/route/task/bundle 负向
扫描、production build 与浏览器工作流验收。运行手册明确 120 分钟维护窗口、
40 分钟 RTO、旧写入停止后的零损失恢复点、80 分钟停止线、角色批准和整体回滚条件。
原记录曾据此判定“可发布”；该判定已由 `DM-60` 最终验收撤销。`DM-59` 未授权、
未执行。

原 `DM-58` “可发布”结论已在最终验收复核中撤销。离线迁移、旧代码清除和
全栈界面验收证据仍有效，但不能替代正式执行链、生产存储和可观测性验收。

### `DM-59` 生产原子切换与临时工具清理

只有用户明确授权生产操作后才能执行：

1. 进入维护窗口并停止旧写入。
2. 创建最终备份与冻结 manifest。
3. 执行最终增量迁移和验证。
4. 部署只包含新系统的制品。
5. 验证 API、Worker、Scheduler、Web 和核心消费者。
6. 达到观察门禁后删除一次性迁移工具、临时凭证和临时对象前缀。

若失败，只整体恢复旧部署和数据库备份；不得开启新系统到旧表的运行时 fallback。

## 十二、G9：最终验收缺口收敛

### `DM-60` 最终契约对账与发布门禁纠偏

逐项对照实施蓝图、开发计划、OpenAPI、运行装配和部署制品，撤销与实际代码不符的
完成声明；补齐资产物化历史 API，清除残留旧 tag，形成最终验收报告。

验收：蓝图 API 表面与 OpenAPI 一致；报告列出每个发布阻断项的代码证据、修复阶段和
重新验收条件；开发计划不再声称当前制品可发布。

完成记录：`DM-60` 已于 2026-07-30 完成。新增
`GET /data/assets/{asset_key}/materializations`，同步 OpenAPI manifest 和前端生成
类型，删除无 route 的 `market-data` tag；最终验收确认执行与运维存在实质缺口并撤销
`DM-58` 发布准入。证据见
[数据模块最终验收报告](data-module-final-acceptance.md)。

### `DM-61` durable outbox、TaskRun DAG 与 Worker 执行闭环

实现 outbox 领取/发布、按 `RunTarget` 生成完整且幂等的 TaskRun DAG、依赖就绪推进、
通用 Worker dispatcher、全部 TaskKind handler、Run/Partition/Materialization 终态
汇总和重启恢复。Worker 只调用 application command，不直接访问 ORM。

验收：真实 `POST /data/runs` 创建的 Run 可由部署中的 Data Worker 完成
`plan -> extract -> raw -> transform -> check -> canonical -> snapshot -> release ->
watermark`；每个 durable commit 边界故障后可恢复；没有依赖的 Run 不会停留在
`running`；outbox 最终为 `published` 或受控失败。

完成记录：`DM-61` 已于 2026-07-31 完成。新增按五种 `RunTarget` 编译的幂等
TaskRun DAG、transactional outbox publisher、通用 dispatcher、production 数据面
executor 和 Celery Worker 入口；依赖任务只在前置成功后激活，重试复用原
Run/TaskRun，RunPartition 和 DataRun 由持久化事实聚合终态。真实 HTTP 创建 Run、
发布 outbox、Worker 领取执行和同一 Run 查询形成集成证据；全部目标均覆盖成功与
首次失败后恢复。

### `DM-62` 生产数据面适配器与安全装配

实现生产对象存储的 raw/canonical/manifest/export 端口、受限凭证解析端口、
Connector/transform/check registry 组合根和 Source 探活 gateway；production 不得
回退本地路径或返回“运行时未配置”。

验收：S3 兼容隔离环境完成写入、hash 校验、查询和受审导出；Worker 临时解析 secret，
API/日志/审计不可回读；TuShare、AKShare 与受控文件来源均由同一装配执行；Source
health check 不返回 503。

完成记录：`DM-62` 已于 2026-07-31 完成。目标端口新增 S3 兼容的不可覆盖
raw/canonical/manifest/export store、canonical locator 与本地有界缓存，新增 Vault
KV v2 凭证解析、受控 Connector/transform/check registry、Source probe 和 production
组合根。production query/export 与 Worker 使用同一对象事实，不回退本地路径；
真实 MinIO 隔离实例重复执行验证写入、hash、查询、导出和幂等，凭证仅在执行边界
解析且不进入 DTO、日志或审计。

### `DM-63` 指标、结构化日志、Dashboard 与告警

实现蓝图 14 项低基数指标、全链路结构化执行上下文、Prometheus `/metrics`、
Grafana 数据平台面板和十类告警规则，并建立敏感/高基数标签负向门禁。

验收：生产等价流程能产生非零指标；Prometheus scrape 与 rules 校验通过；告警故障
注入覆盖 freshness、automation、source auth/schema、quality、outbox、lease、hash、
watermark 和 release conflict；指标与日志不含 symbol、user ID、run ID 或 secret。

完成记录：`DM-63` 已于 2026-07-31 完成。集中定义并接入 14 项低基数 Prometheus
指标，API 暴露 `/metrics`，Worker 启动独立 metrics server；执行、查询和 outbox
使用统一结构化日志上下文并由负向测试约束敏感/高基数字段。Prometheus 抓取配置、
Grafana 数据平台 Dashboard、十类告警与 `promtool` 故障注入规则全部落地。

### `DM-64` 第三次生产等价全链路验收

在新的 production-equivalent 环境从空库和隔离对象存储执行真实 HTTP、Scheduler、
outbox、Worker、查询、SDK、Agent、Web、监控和恢复流程，并重新运行全部质量门禁。

验收：所有 `RunTarget` 有成功与失败恢复用例；首批全部资产至少一次正式发布并可由
四类消费者读取；API/SDK/Agent receipt 一致；生产配置不存在 503 fallback；
OpenAPI、迁移、Ruff、strict mypy、API/SDK/Web 全量测试、构建、Chrome、Prometheus
和恢复演练全部通过。只有此阶段完成后才能恢复“可发布”状态并等待 `DM-59` 授权。

完成记录：`DM-64` 已于 2026-07-31 完成。新的隔离 PostgreSQL 数据库和真实 MinIO
对象存储完成 HTTP/outbox/Worker、五种 RunTarget 故障恢复、production registry、
Source probe、query/export、API/SDK/Agent receipt、13 个资产正式 research 基线和
四类消费者验收。PostgreSQL 空库迁移复核同时修正 `0112` 的 schema 歧义与删除顺序，
PostgreSQL 契约测试改为每例独立数据库。权威一键 `test verify`、完整后端与 SDK、
Web lint/typecheck/Vitest/build、CLI/Compose、Prometheus rules 和 headed Google
Chrome 桌面/移动端验收全部通过。工程制品恢复发布准入，但 `DM-59` 仍未授权、未执行。

## 十三、阶段状态与日志规则

阶段状态只使用：

- `待开始`
- `进行中`
- `已完成`
- `阻塞`

每轮完成后在本节追加一行：

| 日期 | 阶段 | 状态 | 主要交付 | 验证证据 | 下一阶段 |
| --- | --- | --- | --- | --- | --- |
| 2026-07-28 | 计划建立 | 已完成 | 建立含子阶段的 `DM-00A..DM-59` 分轮计划 | 文档链接、代码块与结构检查 | `DM-00A` |
| 2026-07-28 | `DM-00A` | 已完成 | 冻结旧 package、直接消费者、路由、Celery task、数据库表和前端删除目标；建立只减不增门禁 | Ruff；strict mypy 306 files；legacy inventory + architecture 37 tests；JSON/计数/diff 检查 | `DM-00B` |
| 2026-07-28 | `DM-00B` | 已完成 | 冻结五资产 Raw/canonical、schema、主键、三时态、覆盖、质量及 Snapshot/Release manifest；建立纯标准库独立校验器和篡改门禁 | Ruff；strict mypy 306 files；golden + legacy inventory 17 tests；连续两次 manifest/canonical hash 一致；数据行/schema/三类时间字段篡改测试 | `DM-01` |
| 2026-07-28 | `DM-01` | 已完成 | 建立 domain/application/infrastructure/workers 四层数据 package 空白公开边界；移除 Worker package 的隐式 Celery 导入；增加固定依赖方向、旧模块隔离和迁移限定命名门禁 | Ruff；strict mypy 312 files；新边界、旧清单、golden 与既有架构 61 tests；故意注入 FastAPI/SQLAlchemy/Celery/HTTP/Worker/旧 DataHub 均被拒绝 | `DM-02` |
| 2026-07-28 | `DM-02` | 已完成 | 建立稳定 key、契约版本、有界范围、分区、用途、发布通道、不可变引用及独立 canonical JSON/SHA-256 规范 | Ruff；strict mypy 316 files；值对象、依赖边界、旧清单、golden 与既有架构 110 tests；固定 digest、时区等价、集合顺序等价及全部非法输入门禁 | `DM-03` |
| 2026-07-28 | `DM-03` | 已完成 | 建立 definition、Run、Task、ExecutionAttempt、AssetMaterialization 显式状态机及 trigger/selection/target/kind 正交运行意图 | Ruff；strict mypy 318 files；状态机、值对象、依赖边界、旧清单、golden 与既有架构 154 tests；完整转移矩阵、取消、重跑、质量阻断、quarantine 和 degraded 门禁 | `DM-04` |
| 2026-07-28 | `DM-04` | 已完成 | 建立 `data_platform` 独立 PostgreSQL schema、权限与事务级 search path；独立 SQLAlchemy metadata/命名约定；显式 SQLite 测试 schema 映射；Alembic 配置解耦完整应用 settings；测试镜像携带机器清单 | PostgreSQL 实际 schema/权限与离线 DDL；SQLite 空库 upgrade、近期 downgrade/upgrade；Ruff；strict mypy 319 files；完整后端 pytest；Web lint/typecheck、378 tests 与 production build；CLI/Compose 测试；`./scripts/wealth-quant test verify` | `DM-05` |
| 2026-07-29 | `DM-05` | 已完成 | 建立 SourceConnector/StreamDefinition 不可变领域修订、受控 registry key、repository 端口、隔离 ORM、active partial unique index 与 `0094` 迁移；明确 Connector 定义不保存凭证、来源配置或健康投影 | Ruff；strict mypy 322 files；领域、ORM、迁移、分层和旧代码隔离 141 tests；SQLite 空库 upgrade/downgrade/upgrade；真实 PostgreSQL schema、权限与 partial unique index 22 tests；import path、双 active 与原地修订篡改门禁 | `DM-06` |
| 2026-07-29 | `DM-06` | 已完成 | 建立 Source、SourceStream、SourceHealthCheck 领域模型与 repository 端口；vault-only 凭证引用、递归 secret 字段门禁、乐观锁、同 Connector 组合外键、健康投影和不可变追加事实；增加 `0095` 迁移 | Ruff；strict mypy 324 files；领域、ORM、迁移、分层和旧代码隔离组合回归；SQLite 空库 upgrade/downgrade/upgrade；真实 PostgreSQL schema、组合外键、trigger 存在性与实际 UPDATE 拒绝 11 tests；多 Source 复用、并发冲突、日志脱敏和角色缺失门禁 | `DM-07` |
| 2026-07-29 | `DM-07` | 已完成 | 建立来源无关 DataAsset 永久身份、DataContract canonical schema/双 hash、键、grain、三时态、partition 与 storage/access/retention policy；实现相邻版本 compatibility 计算、repository 端口、单 active 约束、ORM/数据库不可变门禁和 `0096` 迁移 | Ruff；strict mypy 325 files；领域、ORM、迁移、分层和旧代码隔离组合回归；SQLite 空库 upgrade/downgrade/upgrade；真实 PostgreSQL 22 tests，验证 schema、partial unique index、资产永久身份及 active contract trigger 实际拒绝；nullable/required 新字段和 breaking 版本门禁 | `DM-08` |
| 2026-07-29 | `DM-08` | 已完成 | 建立 MaterializationDefinition 版本聚合、受控 transform/planner registry key、代码与 definition hash、关闭参数 schema、类型化资源上限及 capability/upstream asset 多输入；增加 repository 端口、单 code active 约束、输入目标外键、ORM/数据库冻结门禁和 `0097` 迁移 | Ruff；strict mypy 326 files；领域、ORM、迁移、分层和旧代码隔离组合回归；SQLite 空库 upgrade/downgrade/upgrade；真实 PostgreSQL 26 tests，验证 partial unique index、definition/input trigger 实际拒绝；secret、queue、Source/Snapshot/release head、任意 import path 和输入类型混用门禁 | `DM-09` |
| 2026-07-29 | `DM-09` | 已完成 | 建立 SourceSelectionPolicy 版本聚合、有序 primary/fallback/cross-check 候选、可判定覆盖 DSL、显式 fallback/degraded 证据和 single-source/per-partition 混源政策；增加 repository 端口、资产/契约/definition/source-stream 复合外键、单 contract active 约束、ORM/数据库冻结门禁和 `0098` 迁移 | Ruff；strict mypy 327 files；领域、ORM、迁移、分层和旧代码隔离组合回归；SQLite 空库 upgrade/downgrade/upgrade；真实 PostgreSQL 27 tests，验证 composite FK、partial unique index、policy/entry trigger 实际拒绝；Source 无角色、primary 覆盖互斥、fallback 顺序与显式归因门禁 | `DM-10` |
| 2026-07-29 | `DM-10` | 已完成 | 建立 AssetCheckDefinition、QualityPolicyVersion、AssetCheckResult 与 QualityIssue 领域聚合；增加质量维度、research/production 数量和比例门禁、用途受限且强制审批的 waive 政策、有序检查版本与问题结果规范化关联；增加四类 repository 端口、单 active 约束、复合外键、只追加事实、处置状态机、ORM/数据库冻结门禁和 `0099` 迁移 | Ruff；strict mypy 328 files；DM10/数据库/迁移 26 tests；SQLite 空库 upgrade/downgrade/upgrade；真实 PostgreSQL 26 tests，验证 definition/policy partial unique、检查版本与政策检查 composite FK、六类 trigger 及实际 UPDATE 拒绝；production 不宽于 research、waive 批准人/用途/期限/职责分离和原检查结果不改写门禁 | `DM-11A` |
| 2026-07-29 | `DM-11A` | 已完成 | 建立版本化 AutomationPolicy、DataRun、RunPartition、DataTaskRun 与追加式 DataExecutionAttempt 领域聚合和 repository 端口；冻结触发/范围/定义/政策 revision 与幂等证据；建立安全 checkpoint hash 链、单 active Attempt、原子 lease/heartbeat、显式错误分类和无重复终态所有权；增加五张隔离 ORM 表、AssetCheckResult 到实际 Run 的引用、数据库状态机/不可变守卫和 `0100` 迁移 | Ruff；strict mypy 331 files；DM01–DM11A 组合回归；SQLite 空库 `0099 ↔ 0100` 及完整主链 upgrade/downgrade/upgrade；真实 PostgreSQL 联合测试，验证五表、复合外键、两个 partial unique index、五类 trigger 和 AssetCheckResult Run FK；ORM mapper 零警告；旧 package 依赖门禁无新增 | `DM-11B` |
| 2026-07-29 | `DM-11B` | 已完成 | 建立内容寻址 RawObject、独立 ExtractionEvent、不可变 CanonicalPartition 与显式状态机 AssetMaterialization 领域模型和四类 repository 端口；冻结请求指纹、脱敏摘要、connector revision、typed input、契约/定义/code hash、三时态、对象与 manifest 证据；增加四张隔离 ORM 表、同 Run 任务/来源上下文守卫、AssetCheckResult 到实际物化的复合外键和 `0101` 迁移；SQLite 测试映射将待清除的旧同名 canonical 表移出正式物理名称，不增加兼容 API 或双写 | Ruff；strict mypy 333 files；DM01–DM11B、迁移与旧代码隔离组合回归；SQLite 空库 `0100 ↔ 0101` 及完整主链 upgrade/downgrade/upgrade；隔离 PostgreSQL 26 tests，验证四表、六类 trigger、Run/definition/materialization 复合外键及 RawObject 实际 UPDATE 拒绝；ORM mapper 零警告 | `DM-11C` |
| 2026-07-29 | `DM-11C` | 已完成 | 建立不可变 DatasetSnapshot、追加式 AssetRelease、带 generation/lock version 的 AssetReleaseHead 领域模型与三类 repository 端口；Snapshot 冻结契约、定义、政策、Run、canonical 分区、三时态、来源、watermark、质量与 degraded/fallback 证据，并只接受 committed AssetMaterialization；Release 冻结用途适配证据和严格前驱链；增加三张隔离 ORM 表、复合外键、数据库不可变/CAS 门禁和 `0102` 迁移；SQLite 将待清除的旧同名 Snapshot 表改名隔离，不提供兼容 API、facade 或双写 | Ruff；新增边界 strict mypy；DM-11C、数据库、物化、编排和主迁移组合回归；SQLite 空库完整 upgrade/downgrade/upgrade；隔离 PostgreSQL 26 tests，验证三表、五类 trigger、schema 权限和新迁移实际执行；Snapshot hash/篡改、committed-only、Release generation、Head CAS、secret 与 ORM/SQLite 不可变门禁 | `DM-11D` |
| 2026-07-29 | `DM-11D` | 已完成 | 建立 OpenLineage 对齐但以内建 UUID 为权威的 LineageDatasetRef/LineageEvent，以及冻结消费者、用途、契约、具体 Snapshot/Release generation、有界 scope、decision time、semantics、字段、query/manifest/release/result/receipt hash 和质量降级证据的 QueryReceipt；增加两类追加式 repository 端口、`lineage_events`/`data_query_receipts` 隔离 ORM、复合外键、内部 Dataset 引用校验、无结果正文门禁和 `0103` 迁移；不复用旧 `DataLineageEvent`、旧查询路径或兼容 facade | Ruff；28 个新数据平台源文件 strict mypy；DM-11D、Snapshot/Release、数据库、物化、编排和主迁移组合回归；SQLite 空库 `0102 ↔ 0103` 与完整主链往返及实际 UPDATE/DELETE/错误引用拒绝；隔离 PostgreSQL 23 tests，验证两表、四类 trigger、复合 Release 上下文 FK、schema 权限及 JSONB trigger 实际编译；event/query/receipt hash 篡改、secret、fallback 和结果正文缺失门禁 | `G1` 里程碑门禁 |
| 2026-07-29 | `G1` 里程碑门禁 | 已完成 | 建立可重复执行的 G1 聚合验收，按 `0094..0103` 对账 31 张表的创建归属、列、主键、唯一约束、外键、索引和 PostgreSQL partial unique predicate；验证 27 个 Repository 端口、新旧 ORM metadata/聚合导出完全隔离；修正 ORM 与迁移的显式索引名漂移，并补齐质量事实 PostgreSQL 夹具的物化上下文 | SQLite 空库 `head → 0093 → head`；隔离 PostgreSQL 真实 schema 全量审计及 `head → 0093 → head`；全部数据平台、旧模块清单和迁移组合测试；API Ruff、strict mypy 337 files、mapper 警告即错误、单 Alembic head、完整 API pytest 与 `git diff --check` 全部通过 | `DM-12` |
| 2026-07-29 | `DM-12` | 已完成 | 为 G1 全部 27 个端口建立结构化 SQLAlchemy Repository；增加通用 canonical JSON/值对象 codec 和 Connector/Stream 外键、版本化子聚合、checkpoint、三时态范围、QualityIssue 结果链接等专用映射；补齐 QualityIssue 乐观锁领域语义；建立应用层 DataPlatformUnitOfWork 及 SQLAlchemy 实现，唯一负责一次性 commit、未提交/异常 rollback 和稳定并发错误映射；Repository、Worker 和其他新边界没有事务提交能力，不接旧模型或兼容层 | 27/27 runtime Protocol 与逐方法签名契约；SQLite commit/round-trip、无提交/异常 rollback、唯一冲突、重复提交、定义 CAS 和过期 lock version 测试；既有各阶段领域 fixture 横向 codec round-trip；隔离 PostgreSQL DM-12 8 tests 及全部数据平台/旧清单/迁移组合回归；API Ruff、strict mypy 341 files、mapper 警告即错误、完整 API pytest 与 `git diff --check` 全部通过 | `DM-13` |
| 2026-07-29 | `DM-13` | 已完成 | 建立 typed AssetDefinition/AssetDependency 聚合，复用 G1 contract/materialization/check canonical 定义；建立显式 AssetKey provider registry、双次求值确定性门禁、全局 key 唯一性、缺失引用和上游 schema hash 校验、稳定拓扑排序及带 schema version 的 CompiledAssetDefinition/CompiledCatalog 双层 hash；只用两个最小示例资产验证，不导入旧 catalog，不登记数据库 revision | 8 个编译器契约测试，覆盖固定 catalog digest、登记顺序等价、检查聚合、typed decorator、重复 asset/component key、缺失上游、不兼容 schema、循环依赖与非确定性 provider；全部数据平台与旧清单组合回归；API Ruff、strict mypy 343 files、完整 API pytest、分层/旧代码隔离和 `git diff --check` 全部通过 | `DM-14` |
| 2026-07-29 | `DM-14` | 已完成 | 建立只接受 typed `CompiledCatalog` 的 `CatalogDeployer`，支持资产级 diff、dry-run、受控 definition 持久化、幂等 deploy、版本/身份/待激活冲突门禁和显式资产移除许可；新增只追加 `CatalogRevision` 聚合、typed asset index、`registered → active → superseded` 生命周期、创建/激活/替代主体审计、全局单 active/registered 约束、CAS Repository、ORM/数据库不可变门禁与 `0104` 迁移；激活时原子推进 contract/materialization/check，历史解析器按 Run 冻结 id/code/version/hash 解析已废弃定义；不接旧 catalog、任意 import path、动态代码、route 或 Worker | 11 个 DM-14 契约测试及 DM-13 联合回归，覆盖 dry-run 无写入、相同 catalog 幂等、active definition 新版本、新旧 revision 审计、历史 Run 旧 hash、篡改拒绝、发布版本复用、资产移除许可、pending revision、非法主体事务回滚、过期 CAS、结构漂移和数据库 UPDATE/DELETE 门禁；SQLite 空库 `head → 0103 → head`；隔离 PostgreSQL 实际 trigger/约束；全部数据平台、旧清单与迁移组合回归；API Ruff、strict mypy 347 files、完整 API pytest 与 `git diff --check` 全部通过 | `DM-15` |
| 2026-07-29 | `DM-15` | 已完成 | 建立无 HTTP 的 `SourceManager` 与 `SourceHealthService`，实现 Source 创建/更新、vault 绑定轮换、SourceStream 配置/启停、封闭 JSON Schema 校验和安全 read DTO；增加只记录字段名与 vault 绑定变化标记的 `SourceConfigurationAuditEvent`、Repository、ORM 不可变门禁与 `0105` 迁移；探测在数据库事务外通过 `SourceProbeGateway` 执行，写入时用 Source/Stream 版本快照拒绝配置竞态；Schema hash 漂移和 Connector 异常转为稳定分类，不携带上游异常正文；Source/Stream 当前健康完全由每类最新追加事实确定性重建，不接旧 Source、route、Worker 或兼容入口 | DM-15 10 个契约/迁移用例及全部数据平台组合回归，覆盖 DTO/repr/异常/审计凭证脱敏、未知配置拒绝、vault 轮换、过期 CAS、SourceStream 配置、Schema probe/drift、异常和配额摘要消毒、竞态无残留事实、投影 CAS 失败整体回滚及错误投影重建；SQLite 空库 `0105 → 0104 → 0105` 与实际 UPDATE/DELETE trigger；隔离 PostgreSQL DM-15/G1/Repository 23 tests 和实际 trigger；单 Alembic head；API Ruff、strict mypy 349 files、宿主机与 PostgreSQL 完整 API pytest、`git diff --check` 全部通过 | `DM-16` |
| 2026-07-29 | `DM-16` | 已完成 | 建立 typed `RunRequest` 与无网络 `RunCreator`，先按服务端命名空间和 canonical request hash 处理幂等，再在同一 Unit of Work 精确解析 active asset/contract/materialization/source-selection/quality/automation revision；新增规范化 `FrozenSourceBinding`，冻结每个 enabled policy entry 实际 Source/SourceStream `lock_version`；原子创建 `DataRun + PLAN_PARTITIONS TaskRun + data_run.queued outbox`。新增独立 `DataOutboxEvent` 领域状态、Repository 与 CAS 投递端口，以及 `data_run_source_bindings`、`outbox_events` ORM/不可变数据库门禁和 `0106` 迁移；明确不复用旧默认 schema 的 `data_outbox_events`，不增加 route、旧 DataHub facade、双写或兼容字段 | 6 个 DM-16 专属契约/迁移用例覆盖同请求精确复用、同 key 异请求冲突、来源限定、Source/Stream 版本冻结、socket 断言零网络、outbox 失败四表零残留、ORM 不可变和 SQLite 实际迁移/trigger；原编排/目录/血缘/发布测试适配必填来源快照；SQLite 数据平台与完整 API pytest、Ruff、strict mypy 351 files 全部通过；隔离 PostgreSQL `0106` 全链往返、metadata 审计与 DM-16/数据库/G1/Repository 34 tests 通过；单 Alembic head | `DM-17` |
| 2026-07-29 | `DM-17` | 已完成 | 建立无网络 `AutomationPolicyEvaluator` 与 `AutomationScheduleCalculator`，支持 `once`、五段 `cron` + IANA 时区/DST、`interval`、已发布 `market_calendar` 和 `asset_release`；以 policy key/revision、UTC 计划时间和事件引用生成确定性 firing key，实施有界 `skip/latest/all` catch-up 与 `skip/queue/coalesce/cancel_previous` overlap，并原子推进 `next_fire_at/last_fire_at`。新增不可变 `AutomationFiring` 决策事实、Repository/UOW 端口、运行中 Run 查询、`automation_firings` ORM/数据库门禁和 `0107` 迁移，完整记录创建、复用、跳过、合并、阻塞及原因；`RunCreator` 增加调用方事务入口和受控 UOW flush，保证真实 FK 下先落 Run 主聚合，再写 Task/outbox/firing；不接旧 Scheduler、route、Worker、provider 或兼容字段 | 23 个 DM-17 专属用例覆盖五类触发、cron 非法字段与 DST 空洞、同刻不同 Release、三类 catch-up、四类 overlap、过期补跑审计、暂停政策、双 evaluator 竞争、revision 冻结及 SQLite 实际迁移/不可变 trigger；隔离 PostgreSQL 真实竞争只产生一个 Run/AutomationFiring，并通过 schema 全链往返和 UOW/CAS 回归；完整 API pytest、全部数据平台组合回归、Ruff、strict mypy 352 files 与单 Alembic head 全部通过 | `DM-18` |
| 2026-07-29 | `DM-18` | 已完成 | 建立唯一 Task 执行控制面 `TaskExecutionCoordinator` 与薄 `DataTaskWorkerRuntime`，实现 READY Task 的 CAS 领取、原始 token 仅返回 Worker 且数据库只存 SHA-256、claimed/running lease、严格前进 heartbeat、Worker 完成权、确定性有界退避、WAITING_RETRY 释放、失联 lease 回收和 Run/Task/Attempt 原子取消；retry 始终复用同一 Run/TaskRun 并追加连续 Attempt。`cancel_previous` 复用同一取消原语，不再只改 Run；Repository 增加可领取、到期重试和过期 Attempt 扫描；`0108` 增加复合索引与租约防倒退 trigger，并修复 PostgreSQL `json` checkpoint trigger 的等值比较；不接旧 Worker/Celery task、旧 DataHub、route、provider、双写或兼容字段 | 8 个 DM-18 专属用例覆盖 token 隐藏与所有权、start/heartbeat/success、同 Task/Run 重试追加 Attempt、失联接管、重试耗尽、唯一终态、原子取消、双 Worker 竞争、Worker/ORM 边界及 SQLite 实际迁移/trigger；隔离 PostgreSQL 真实双 Worker 竞争只有一个胜者，失联安全回收，并通过完整 schema/metadata 与 UOW/CAS 回归；本地 DM-18 及编排、Repository、Run、Automation、G1、数据库、迁移组合回归通过 | `G2` 里程碑门禁 |
| 2026-07-29 | `G2` 里程碑门禁 | 已完成 | 建立可重复执行的 G2 聚合验收，精确核对 `0104..0108` 的五张控制面表和 DM-18 三个索引归属；对账列、空值、主键、唯一约束、外键和索引；验证 31 个 Repository 端口全部有 SQLAlchemy 实现与一致签名；以无网络纵向流程贯通 CreateRun、outbox 领取/发布、Worker lease 失效、重试、接管和成功；静态禁止新 application/infrastructure 被 HTTP route 或旧 Celery Worker 接入，并禁止薄 Worker 直接依赖 ORM、SQLAlchemy 或 Celery。门禁发现并修正 DM-16 三个索引名、G2 两个唯一约束名及遗漏的 Outbox Repository 契约登记 | SQLite 空库 `head → 0103 → head` 与 G2 schema/metadata 全量对账；隔离 PostgreSQL `head → 0103 → head`、partial unique predicate、双 Automation evaluator 竞争和双 Worker 故障接管真实验证；全部数据平台、旧模块清单、迁移和完整 API 回归；API Ruff、strict mypy、单 Alembic head、`git diff --check` 与 `./scripts/wealth-quant test verify` 全部通过 | `DM-19` |
| 2026-07-29 | `DM-19` | 已完成 | 新增显式 `PartitionPlannerRegistry` 与 UTC 日分区规划器，完整支持 `incremental/range/partitions/replay`，按 Run 冻结定义 hash、Source/Stream `lock_version`、逻辑范围、政策预算和请求预算失败关闭；回补最多 1000 个分区。新增 Source/Stream 当前窗口配额账户、只追加配额账本、provider remaining/reset、backoff/circuit 与 `WAITING_QUOTA`，手工优先级不能绕过硬限制，重试按窗口与账户版本幂等。新增带 live lease 和持久证据校验的 Task/Partition 原子 checkpoint 提交；同一页重试复用已提交版本。新增只接受已持久化 `AssetRelease → DatasetSnapshot → DataRun` 完整证据的 watermark 推进器，replay 永不推进、range 回补不得倒退。新增 3 个 Repository/UoW 端口、3 张表、CAS/不可变 trigger 和 `0109` 迁移；未接旧 DataHub、provider、HTTP、Worker/Celery 或生产写入 | 8 个 DM-19 专属行为/迁移用例覆盖四模式、有界回补、配额预留与拒绝、手工不可绕过、来源漂移、checkpoint lease/证据/同页幂等、Release 门禁、replay 和 watermark 防倒退、SQLite `head → 0108 → head`；Repository 扩展到 34 个端口；宿主机及隔离 PostgreSQL 完整 API pytest 通过；Ruff、strict mypy 357 files、单 Alembic head 与 `git diff --check` 通过 | `DM-20` |
| 2026-07-29 | `DM-20` | 已完成 | 新增同步流式 `RawObjectStore` 端口和本地内容寻址实现，边读边计算 SHA-256、执行字节上限、同文件系统 hard-link 原子提交、提交后重新校验及安全 staging 清理；对象 key 同时包含正文 hash 与 media type/content encoding/retention class 身份 hash。新增 `RawObjectIngestionService`，以短事务登记 `RawObjectWriteIntent`、对象存储事务外提交、再用 CAS 完成 RawObject 去重和独立 ExtractionEvent；相同正文跨请求复用 RawObject，同幂等请求精确重放。新增 `staged → object_committed → finalized` 与 `staged/object_committed → reclaiming → reclaimed` 恢复状态机、过期回收器、Repository/UoW 端口、复合回收索引、状态 trigger 和 `0110` 迁移；失败 ExtractionEvent 可独立追加，所有请求/配额/限流 JSON 在读取正文前执行递归 secret 门禁；未接 Connector、旧 provider/DataHub、HTTP、Worker/Celery 或生产对象存储 | 5 个 DM-20 专属用例覆盖分块哈希、跨请求内容去重、独立事件、同幂等重放、secret 预检、超限 staging 清理、对象成功/数据库失败后的持久意图与回收、SQLite 迁移/索引/trigger；Repository 契约扩展到 35 个端口；宿主机及隔离 PostgreSQL 完整 API pytest 通过；全量 Ruff、strict mypy 361 files、单 Alembic head `0110` 与 `git diff --check` 通过 | `DM-21` |
| 2026-07-29 | `DM-21` | 已完成 | 新增 provider-neutral `SourceConnectorProtocol` 与单页/单文件 `RawEnvelope`，显式冻结 Source/Stream/Connector 修订、规范请求指纹和摘要、三段时间、协议状态、media/encoding/compression、row count、source checksum、schema fingerprint 与正文流。新增 typed `PaginationEvidence`、`RateLimitEvidence`、`QuotaEvidence`、`ConnectorFailure` 和统一分类器，把 partial、401、403、429、4xx、5xx、timeout、schema drift 收敛到既有 `RunErrorCode`；成功、合法零字节 empty、partial 和 failed 具有互斥证据门禁。新增不可变且 `repr/str` 脱敏的 `ConnectorCredentials`、禁止动态 import 的显式 `ConnectorRegistry`，并校验实现 code/revision/version 与 active 发布定义一致。新增 `ConnectorContractRunner`/fixture suite，验证封闭 JSON Schema、身份、分页、page limit、deadline、schema drift、checksum、正文 chunk/size/hash 和配额计数；Connector 异常必须转成 failed RawEnvelope，公开异常不保留上游异常链。协议及 runner 不导入数据库、ORM、对象存储、业务资产或旧 DataHub，也未接真实 provider、HTTP route、Worker/Celery | 13 个 DM-21 专属契约用例覆盖分页完整响应、零字节合法空响应、partial、401、429、500、timeout、schema drift、统一错误表、registry 重复/封存/定义错配、凭证不可变脱敏、敏感请求预检、异常隔离、checksum、schema 未分类失败、静态依赖边界及保留等级；Connector/Source/架构/Repository 组合回归通过；宿主机与隔离 PostgreSQL 完整 API pytest 通过；全量 Ruff、strict mypy 363 files、Alembic head 保持 `0110`、无真实网络 | `DM-22` |
| 2026-07-29 | `DM-22` | 已完成 | 仅用新协议实现 TuShare `daily` SourceConnector 与已发布 Connector/Stream 定义；冻结官方 HTTPS endpoint、基础日 K 字段序列、请求 JSON、6000 行页上限、offset cursor、超时/重试/限流/许可/保留政策。可注入 transport 只把 token 放入瞬时 JSON body，拒绝非官方 URL，生产 `httpx` 实现限制重定向和 16 MiB 响应；Connector 规范化单日或日期范围及股票代码，保留原始 response bytes、请求指纹、分页、row/byte/request 配额、可用 rate-limit、source request/event time 和 schema fingerprint。HTTP/Provider 错误、权限、429、超时、无效 JSON 和 schema drift 均收敛为稳定 RawEnvelope；不记录上游 `msg`，不导入 TuShare SDK、旧 provider/DataHub、数据库、对象存储或业务资产 | 9 个 DM-22 专属离线用例使用冻结响应 fixture 和 DM-21 runner 覆盖两页分页、empty、2002 权限、429/retry-after、timeout、schema drift、请求校验、registry、mock HTTPS、token 脱敏与静态依赖边界；Connector/Source/架构组合回归、宿主机与隔离 PostgreSQL 完整 API pytest 通过；全量 Ruff、strict mypy 365 files、Alembic head 保持 `0110`，测试不访问真实网络 | `DM-23` |
| 2026-07-29 | `DM-23` | 已完成 | 用新协议实现公开 `akshare` revision 1 与 `stock_zh_a_hist` revision 1，和 TuShare 共享 `equity_daily_bar` capability，但保留单证券/日期范围、无服务端分页、中文源字段及 pandas split JSON 原始正文。请求必须是一个 6 位 symbol 和不超过 366 天的有效范围，禁止 cursor、凭证、复权及未知配置；发布 1 request/second 的平台安全限流政策。可注入 `AkshareTransport` 与生产 `AkshareSdkTransport` 冻结已锁定 SDK `1.18.63`、官方函数参数、DataFrame 序列化、timeout 与 16 MiB 上限。HTTP 403/429、timeout、未知异常、SDK/API/版本变化、正文 envelope/字段/行类型/证券/日期范围漂移均形成统一 failed RawEnvelope，不保留上游异常正文。实现不导入旧 provider/DataHub、数据库、对象存储或业务资产；同时补齐 TuShare 对未声明 transport 异常的安全收敛 | 12 个 DM-23 专属无网络用例覆盖定义/capability 差异、完整与 empty fixture、无分页、配额、403、429/retry-after、timeout、schema drift、请求有界性、registry、mock SDK、真实 pandas DataFrame、SDK 版本漂移、异常脱敏和静态边界；DM-21/22/Source/架构组合回归、宿主机与隔离 PostgreSQL 完整 API pytest 通过；全量 Ruff、strict mypy 366 files、Alembic head 保持 `0110`，测试不访问真实 AKShare 网络 | `DM-24` |
| 2026-07-29 | `DM-24` | 已完成 | 新增受控 `TransformRegistry`，必须显式注册并封存，执行时同时核对 `transform_ref`、version 与 code hash；`MaterializationRunner` 精确查找 Run 冻结的 definition/hash，并按 production/dry-run 状态边界执行。Run 只提交显式 RawObject/Snapshot 不可变引用、关闭参数 schema、有界 scope 与固定时钟；runner 在 transform 前校验 contract、参数、输入种类/schema、RawObject byte size/content hash、Snapshot row count，加载后只暴露只读内存 payload/Arrow batch，不暴露 Session、Connector、对象存储、repository 或 release head。输出只接受同 schema 的 `pyarrow.RecordBatch`，强制 coverage/lineage 完整，执行 max rows/max bytes/memory/timeout 上限，生成 Arrow schema hash、output hash、参数 hash和资源指标；可选双跑确定性复验使用完全相同的冻结上下文并比较内容、coverage、lineage、metrics 与 findings 指纹。TuShare 与 AKShare fixture 通过各自转换产生相同日 K Arrow contract，runner 不含 asset key 分支；未实现 DM-25 的 schema preflight、质量检查、canonical commit 或 quarantine | 14 个 DM-24 专属用例覆盖双来源转换、registry 重复/封存/代码漂移、definition/status、关闭参数与 secret、RawObject/Snapshot 冻结校验、row/bytes/memory/timeout、Arrow schema/lineage、异常隔离、确定性漂移和静态边界；Materialization/Connector/架构组合回归、宿主机与隔离 PostgreSQL 完整 API pytest 通过；全量 Ruff、strict mypy 367 files、Alembic head 保持 `0110` 与 `git diff --check` 通过 | `DM-25` |
| 2026-07-29 | `DM-25` | 已完成 | 新增 `ArrowContractPreflight`，把版本化 DataContract 类型映射为严格 Arrow schema，写前校验字段顺序/数量、类型、nullable、非空数据、UTC 三时态及禁止动态 metadata，结构不符时对象存储调用数为零。新增封存的 `AssetCheckEvaluatorRegistry`、通用 `row_count/not_null/unique_key/numeric_range` evaluator 和受控专属 evaluator 扩展点；`AssetCheckRunner` 统一应用 policy severity、typed findings、evidence schema、异常脱敏和不可变结果，`QualityGateEvaluator` 按 research/production 阈值、必备维度、critical 与 required evaluator error 形成决策。新增命令层 `CanonicalCommitService`：精确核对冻结 contract definition/schema hash、policy hash、materialization definition hash、check revision/target，检查后才选择 `canonical` 或 `quarantine` 前缀；本地存储以 staging + hard-link 写不可覆盖的内容寻址 Parquet 与 partition manifest，并嵌入 contract 元数据。单一 UoW 追加 AssetCheckResult/CanonicalPartition 并以两次 CAS 推进 `writing → validating → committed/quarantined`；数据库失败不形成可见事实，同 partition_id 重试复用已提交内容。坏分区只关联 quarantined 物化，既有 Snapshot 约束仅接受 committed；修复必须使用新物化、新输入与新 partition，旧文件保持不变。未实现 DM-26A Snapshot/Release | 8 个 DM-25 专属用例覆盖结构/nullable 写前失败、通过提交、Parquet 元数据、幂等重放、质量隔离、修复追加、自定义 evaluator、evaluator 异常脱敏、数据库故障恢复和静态边界；Contract/Quality/Materialization/Snapshot/Repository/架构组合回归、宿主机与隔离 PostgreSQL 完整 API pytest 通过；全量 Ruff、strict mypy 371 files、Alembic head 保持 `0110` 与 `git diff --check` 通过 | `DM-26A` |
| 2026-07-29 | `DM-26A` | 已完成 | 新增 `DatasetSnapshotCreator`，只从已持久化 Run、committed AssetMaterialization、完整 CanonicalPartition 集合及内容绑定的上游 Snapshot 派生契约/定义、三时态、coverage、计数、schema、来源、质量与降级证据；调用方只能提交水位、`as_of`、创建原因和 fallback 详情。Snapshot manifest 使用 canonical JSON，领域 hash 与物理 SHA-256 必须一致；本地 store 以 staging + hard-link 写入 `snapshots/manifests/sha256` 不可覆盖对象，数据库失败后同 snapshot_id 重试复用内容，Snapshot ID、URI 和 created_at 不影响逻辑 hash。新增 `AssetReleasePublisher`，由服务端生成冻结 manifest hash 的质量门证据，任何通道拒绝非明确 `blocked=false`，production 额外拒绝 degraded；Release generation 从当前 Head 严格推导，调用方提交 expected generation/lock_version，首发唯一约束与后续双版本 CAS 均将竞态收敛为稳定冲突，重放按 release_id 精确复用。未接 LineageEvent/QueryReceipt、HTTP、Worker/Celery、旧 DataHub 或生产对象存储 | 6 个 DM-26A 专属用例覆盖相同输入 hash/字节、只接受 committed 且汇总一致的事实、数据库失败恢复、blocked/degraded production 门禁、research 降级发布、release 幂等及旧 head 双发布单胜；41 个 Snapshot/Release/Canonical/架构组合回归通过；宿主机与隔离 PostgreSQL/Redis 完整 API pytest、全量 Ruff、strict mypy 373 files、单 Alembic head `0110` 通过 | `DM-26B` |
| 2026-07-29 | `DM-26B` | 已完成 | 新增 `SnapshotLineageRecorder`，从目标 Snapshot 递归解析上游 Snapshot，并逐项核对 Run、AssetMaterialization、CanonicalPartition、Source/SourceStream revision、ExtractionEvent 与 RawObject hash，形成 OpenLineage 对齐的追加式 COMPLETE 事件；缺失提取事实、来源漂移或内容引用不闭合均失败关闭，事件 ID 与内容确定且数据库故障后可安全重试。新增 `QueryConsumptionRecorder`，由服务端解析实际 Release/Snapshot、用途、范围、质量/降级证据和消费者，构造冻结 generation、manifest/query/result hash 的 QueryReceipt；风险/绩效/交易只接受 production Release，production 禁止 degraded，查询范围不得超出 Snapshot coverage。正式消费必须追加持久化，受控 research 预览仅可短暂返回；所有回执均以 Ed25519 签名，写端持私钥，读端可用独立公钥验签，私钥不进入 repr、回执或日志。未接查询端口、DuckDB、导出、健康/适用性、HTTP、Worker/Celery、旧 DataHub 或生产对象存储 | 10 个 DM-26B 专属用例覆盖直接/递归血缘、来源或提取证据缺失、数据库故障恢复、正式回执持久化与幂等、公钥验签和篡改拒绝、预览不持久化、通道/范围失败关闭及静态边界；51 个 Lineage/Receipt/Snapshot/Release/架构专项回归、宿主机与隔离 PostgreSQL/Redis 完整 API pytest、全量 Ruff、strict mypy 375 files、单 Alembic head `0110` 与 `git diff --check` 通过 | `DM-26C` |
| 2026-07-29 | `DM-26C` | 已完成 | 新增 `RepositorySnapshotResolver`，支持固定 Release、固定 Snapshot+channel 或 channel head，并按 decision time 选择当时已发布的最高 generation；解析时重新闭合资产、契约 hash、Release 前驱、Run、committed Materialization、完整 CanonicalPartition 清单、统计与 schema。新增统一查询服务和 DuckDB Snapshot/PIT 端口：字段必须来自 DataContract，scope 必须被覆盖，purpose/access/normalization、preview、行数与扫描字节均有上限；本地 locator 限定存储根，查询前复核文件 byte size/SHA-256，PIT 同时约束 known/ingested time 并按事实版本键折叠，结果使用确定性 Arrow IPC hash 生成签名 QueryReceipt。新增绑定公钥验签回执的 Arrow/Parquet 受审导出及不可覆盖本地 store；新增 contract/source/freshness/coverage/quality/release/pipeline 七维 AssetHealth、带 purpose/scope/decision_time/semantics 的 FitnessEvaluation 和只接受 production、非降级、allowed 结果的 ProductionDataGate。未接 HTTP、Worker/Celery、旧 DataHub、生产对象/导出存储或生产写入 | 11 个 DM-26C 专属用例覆盖历史时点解析、显式 Snapshot、未来 Release/统计漂移拒绝、DuckDB 行/字段/scope/扫描预算、固定回执、PIT 修订折叠、文件篡改、contextual fitness、research degraded/production 阻断、七维健康聚合、签名导出幂等/篡改及静态边界；查询/血缘/发布/Repository/架构组合回归、宿主机与隔离 PostgreSQL/Redis 完整 API pytest、全量 Ruff、strict mypy 381 files、单 Alembic head `0110` 与 `git diff --check` 通过 | `G3` 里程碑门禁 |
| 2026-07-29 | `G3` 数据面里程碑门禁 | 已完成 | 建立可重复执行的 G3 聚合验收，精确核对 `0109..0110` 的四张数据面表、35 个 Repository 端口、G3 应用/基础设施导出面和 route/旧 Worker 静态隔离；用无网络 SourceConnector fixture 贯通 extract → RawObject/ExtractionEvent → 冻结输入 Arrow transform → DataContract preflight/AssetCheck → canonical Parquet → DatasetSnapshot → production AssetRelease → 有界 DuckDB query/签名 QueryReceipt。逐项在 Raw intent DB、Raw object store、Raw 状态与完成 DB、canonical Parquet/manifest store、canonical DB、Snapshot manifest/DB、Release DB 和 QueryReceipt DB 共 11 个 durable commit 边界注入 Worker 退出，全部可按同一身份恢复且只有一份最终事实。门禁发现并修复 Raw replay 遗留旧 staging，以及 AssetMaterialization 使用逻辑 contract schema hash、CanonicalPartition 使用物理 Arrow schema hash导致真实链路漂移的问题；同时稳定完整验证中的既有异步前端断言 | G3 15 项聚合用例、全部数据平台与旧模块隔离测试、宿主机完整 API pytest、隔离 PostgreSQL/Redis 完整 API pytest、API Ruff 与 strict mypy 381 files、Web ESLint/TypeScript/378 Vitest/Next.js production build、CLI 与四环境 Compose 配置、SQLite `head → 0108 → head`、单 Alembic head `0110` 和 `git diff --check` 全部通过 | `DM-27` |
| 2026-07-30 | `DM-27` | 已完成 | 建立正式 `cn_a_daily_bars` AssetDefinition：冻结 `instrument_id/trade_date` 主键、`trade_date/known_at/ingested_at` 三时态、未复权 CNY 价格、股数和人民币成交额口径；TuShare `daily` 与 AKShare `stock_zh_a_hist` 分别保留 wire schema/字段差异，但统一输出 Decimal Arrow contract。两条物化都把 `cn_a_instruments` Snapshot 作为必填 lookup，按业务有效期及 known/ingested decision time 解析永久 `instrument_id`，不从可变证券代码生成身份。新增非空、必填身份、唯一键、OHLC 一致性和 scope coverage 可执行检查及 research/production QualityPolicy；来源模板固定 TuShare primary、AKShare fallback/cross-check，禁止字段级混源并要求 degraded/difference evidence；自动化模板由 production market-calendar 收市后触发。全部定义、transform 和 evaluator 只使用新数据平台，不导入旧 DataHub | 7 个 DM-27 专属用例覆盖稳定编译及身份依赖 DAG、Connector wire schema hash、双来源逐值一致转换、Arrow preflight、永久身份 lookup、质量通过与重复键/非法 OHLC/范围外失败、来源和自动化模板及旧代码隔离；定义/物化/质量/来源/自动化/Connector/架构组合回归；完整 API pytest、全量 Ruff、383 个源文件 strict mypy 通过；Alembic head 保持 `0110` | `DM-28` |
| 2026-07-30 | `DM-28` | 已完成 | 新增确定性 `SourceSelectionDecisionEngine`，候选结果必须与冻结 policy priority 完整对应；primary 成功优先，fallback 仅在 primary 明确 failed 后按优先级选择并标记 degraded，cross-check 不替换选中值且 canonical output/schema/row count 不一致立即质量阻断，不可用则形成显式降级证据。新增日 K DM-00B 离线对账器，把旧 symbol/provider、TuShare 手/千元、缺失 ingested time 和旧精度显式投影为永久 UUID、股/CNY、UTC 三时态及正式 Decimal contract，投影规则不是差异豁免，最终差异和批准差异均为零。`DailyRangePartitionPlanner` 增加受控分区字段与 IANA 时区，正式日 K 使用 Asia/Shanghai `trade_date`；Release fitness evidence 继承完整 fallback 详情。隔离夹具贯通 range、incremental、replay、primary、fallback、cross-check、质量规则、重复逻辑 Run 和发布幂等，fallback 证据贯穿 Run/Snapshot/research Release/QueryReceipt；未接 HTTP、Worker/Celery、生产存储或旧 DataHub | 10 个 DM-28 来源选择/端到端专属用例及规划、frozen baseline、Run 创建、Snapshot/Release、查询和 G3 组合回归通过；完整 API pytest、全量 Ruff、385 个源文件 strict mypy、DM-00B 原始 bundle 校验、单 Alembic head `0110` 与 `git diff --check` 通过 | `DM-29` |
| 2026-07-30 | `DM-29` | 已完成 | 新增 HTTP 无关 `DataCatalogService`，统一处理 viewer/researcher/operator/trader/admin 权限、allowed actions、过滤、筛选指纹绑定 keyset cursor、稳定错误和安全 DTO；新增资产/详情/契约/物化定义、Connector、Source CRUD、Stream 与健康探测共 9 个目标路径。Source 凭证引用仅作为 write-only 输入，响应只返回 `credential_configured`；Connector 只返回凭证字段名。资产详情把 lifecycle、七维 catalog health 和未计算的 contextual fitness 明确分开。Repository 增加批量目录读取，资产列表固定 1 条 SQL、Connector+Stream 固定 2 条 SQL；route 不导入 ORM/domain/infrastructure/旧 DataHub。新增 operator 角色并同步 OpenAPI manifest/TypeScript 类型，旧 route 保持原状等待 G8 清除 | 5 个 DM-29 专属用例覆盖游标/过滤、详情健康、权限矩阵、secret 隔离、健康网关不可用、N+1、OpenAPI 目标 DTO 和 route 静态边界；完整 API pytest、全量 Ruff、390 个源文件 strict mypy、G2/G3/旧清单门禁、OpenAPI manifest/TypeScript 校验通过；Alembic head 保持 `0110` | `DM-30A` |
| 2026-07-30 | `DM-30A` | 已完成 | 新增 `DataOperationsService` 及独立目标 DTO，开放 AutomationPolicy 创建/列表/详情/PATCH/立即触发和 DataRun 手工创建/列表/详情/取消/重跑；手工运行、立即触发和重跑返回 `202` 并使用 `Idempotency-Key`。viewer/researcher/operator/trader/admin 权限、研究员仅操作本人手工 Run、allowed actions、筛选绑定游标和 Run 状态机由 application 统一决定。立即触发使用独立 firing identity，不推进政策正常调度游标。新增通用追加式 `ControlAuditEvent`、第 36 个 Repository/UoW 端口、数据库不可变守卫与 `0111` 迁移；Run 创建/重跑/取消和政策创建/修改/状态变化/立即触发均与业务事实原子审计。运行详情批量返回 Task/Partition/Attempt 且不暴露 lease token/hash，不导入旧 DataHub 或兼容入口 | 5 个 DM-30A 专属用例覆盖 `202`、幂等冲突、过滤游标、详情聚合、权限/所有权、取消/重跑、政策生命周期、立即触发游标隔离、审计和 SQLite UPDATE/DELETE 拒绝；Run/Automation/Repository/目录 API 组合回归、完整 API pytest、全量 Ruff、393 个源文件 strict mypy、OpenAPI manifest/TypeScript 生成和 Alembic head `0111` 全部通过 | `DM-30B` |
| 2026-07-30 | `DM-30B` | 已完成 | 新增 `DataPublicationService` 及目标 DTO，开放资产检查结果、质量异常列表/详情/处置、DatasetSnapshot 列表/详情、候选 Snapshot FitnessEvaluation、AssetRelease 列表与发布。四类列表使用服务端筛选绑定 keyset cursor 和批量 Repository；Snapshot 响应只公开 manifest hash，不公开对象 URI。QualityIssue 以 lock_version 处置，检查结果保持追加不可变；豁免仅 admin 且批准人不能是异常创建人。现有 FitnessEvaluation 扩展为同时表达已发布 Release 和未发布候选 Snapshot；候选评估按契约用途、范围、口径、质量和 degraded 证据由服务端计算。production 发布只允许 admin，要求固定 `publish_production` 确认、15 分钟内的候选评估，并按原时点重算 hash 后通过 `StrictProductionDataGate`；Release head 继续使用 generation+lock_version CAS，冲突返回稳定结构。不导入旧 DataHub、旧 DTO 或兼容 facade | 6 个 DM-30B 专属用例覆盖处置不改检查结果、过期 lock_version、权限/显式确认、候选 Fitness 重验、production 发布、旧 generation 冲突、筛选绑定分页、目标 OpenAPI、manifest URI 隔离、route 边界和 QualityIssue 批量加载固定 2 条 SQL；Snapshot/Release/G3/全部数据平台/旧清单/OpenAPI 组合回归和完整 API pytest 通过；全量 Ruff、394 个源文件 strict mypy、OpenAPI manifest/TypeScript 生成、Alembic head `0111` 与 `git diff --check` 通过 | `DM-30C` |
| 2026-07-30 | `DM-30C` | 已完成 | 新增 `DataAccessService` 及独立目标 DTO，开放 `POST /data/query`、`POST /data/exports` 与 `GET /data/lineage`。query 只接受 typed selector、显式 scope/semantics/fields 和有界预算，消费者身份由认证主体派生；服务端固定 Release/Snapshot 后复用 DuckDB Snapshot/PIT 内核，并返回完整签名 QueryReceipt。export 不接受客户端数据或回执，必须重新执行正式查询并验签后写不可变 Arrow/Parquet，只公开 opaque `artifact_ref` 与 hash，不返回对象 URI/path。lineage 从已闭合事实生成 typed nodes/edges，事件、回执和节点数均有硬上限；下游 consumer 只对 operator/admin 开放。旧 DataHub `/data/lineage` route、查询函数和 DTO 直接删除，不保留兼容分支；目标 route 不导入 domain、infrastructure、ORM 或旧 DataHub | 4 个 DM-30C 专属 API 用例覆盖真实 DuckDB preview、默认/硬上限、服务端身份、Ed25519 回执、导出重新查询/验签、opaque ref、typed lineage、consumer 权限、截断、任意 SQL/路径隔离和目标 OpenAPI；Query/Fitness、Lineage/Receipt、质量发布、运行、目录、G3、旧清单和 OpenAPI 组合回归通过；全量 Ruff、strict mypy、完整 API pytest、OpenAPI manifest/TypeScript 生成、Alembic head `0111` 与 `git diff --check` 通过 | `DM-31` |
| 2026-07-30 | `DM-31` | 已完成 | 建立独立 `packages/wealth_quant_data` 薄包，提供 `SnapshotSelector`、typed query/fitness/run request、同步与异步 `DataClient`、资产资源接口、结构化 transport/API/contract 错误、DataRun 非阻塞轮询，以及 JSON preview 到 Arrow/Pandas/Polars 的单向投影。Query/Export 结果同时暴露常用 typed 版本字段并无损保留完整 QueryReceipt；Arrow IPC stream/file 使用与服务端一致的去 metadata、合并 chunk、canonical IPC SHA-256 校验，导出 bytes 另按 artifact hash 失败关闭。首批 `RestrictedDataTools` 精确限制为资产列表/详情、contextual fitness、research preview、typed lineage、经宿主明确确认的 Run 创建和 Run 状态；preview 固定 100 行、16 字段、64 MiB，lineage 不允许 consumer。Run 写入使用 opaque confirmation ID，并由构造时注入的宿主 verifier 核验 action/reason；未配置 verifier 或确认未登记时失败关闭，不提供 export、发布、waive、任意 SQL、来源或质量写入口。SDK 只依赖目标 HTTP 契约，不导入 `app`、ORM、DuckDB、provider 或旧 DataHub；CI test image 纳入 SDK 测试 | 11 个 SDK/Agent/OpenAPI 专属用例覆盖认证脱敏、完整回执前向字段保留、结构化错误、异步轮询、Arrow 与 artifact 篡改拒绝、preview/lineage 硬上限、写确认和静态能力面；目标 API/查询/血缘/运行/质量/目录/架构/旧清单组合回归及完整 API+SDK 1380 tests 通过；API 395 files 与 SDK 7 files strict mypy、全量 Ruff、Web TypeScript、OpenAPI 清单/生成类型、Alembic `0111`、Compose 配置、独立 wheel/sdist 构建和 `git diff --check` 通过 | `G4` 里程碑门禁 |
| 2026-07-30 | `G4` 日 K 隔离链路里程碑门禁 | 已完成 | 新增可重复执行的 G4 聚合验收：以真实 FastAPI、目标应用服务、Repository resolver 和 DuckDB 内核贯通正式 `cn_a_daily_bars` 的 API、SDK 与 Agent 三种消费入口，确认三者解析到同一 Snapshot/Release，并对账 QueryReceipt 的 manifest/query/result hash、scope、semantics、fields 和 rows；独立消费事件仍保持各自 receipt ID、签名和时间。新增目标运行时静态隔离清单，覆盖 route、composition、domain/application/infrastructure、Worker 与 SDK，拒绝旧 DataHub 模块、旧数据表和旧服务导入；同时确认旧 products/workspace route 尚未切换，目标 `/data/*` route 使用新 handler。测试入口进一步把 SDK Ruff、strict mypy 和 pytest 纳入统一隔离验证 | 3 个 G4 聚合用例及 DM-27..31 组合回归通过；宿主机与隔离 PostgreSQL/Redis 完整 API+SDK 共 1383 tests 通过；API 395 files 与 SDK 7 files strict mypy、全量 Ruff、Web ESLint/TypeScript/378 Vitest/Next.js production build、OpenAPI 清单/TypeScript 生成、Alembic head `0111`、CLI、四环境 Compose 和 `git diff --check` 全部通过 | `DM-32` |
| 2026-07-30 | `DM-32` | 已完成 | 建立目标 OpenAPI 生成类型之上的单一 `DataPlatformClient`、结构化错误、稳定 query keys、Query Provider 和隔离工作区 frame；加入资产、来源、自动化、运行、质量、版本发布与查询接入七个独立入口。旧生产工作台路由显式移至 `/data/legacy/*`，新入口不使用旧 data client、类型或 feature | foundation 定向测试覆盖 client URL/请求头/错误、query keys、Provider 和 frame；OpenAPI 类型一致性、TypeScript、ESLint 与 Next.js build 通过 | `DM-33A` |
| 2026-07-30 | `DM-33A` | 已完成 | 实现资产目录筛选、分页、空态与错误恢复，以及资产详情的概览、契约、物化、来源政策、健康和使用入口；将 lifecycle、七维 catalog health 与尚未评估的 contextual fitness 分开表达 | 资产目录/详情组件测试覆盖 loading、empty、error、权限动作和状态语义；Chrome 桌面与窄屏检查通过 | `DM-33B` |
| 2026-07-30 | `DM-33B` | 已完成 | 实现 Source 目录、创建、详情、配置修改、Stream 启停、健康探测、额度摘要与依赖资产；Source 角色只存在于具体来源政策上下文，凭证仅显示是否已配置且永不回显引用或 secret | Source 定向测试覆盖目录状态、write-only credential、权限、探活失败恢复和详情证据；Chrome 表单标签检查通过 | `DM-34` |
| 2026-07-30 | `DM-34` | 已完成 | 实现 AutomationPolicy 列表/创建/详情/修改/暂停/立即触发，以及 DataRun 列表/手工创建/详情/取消/重跑；触发、范围和执行目标分别建模，Task、Partition 与 Attempt 使用服务端状态和 allowed actions 呈现 | Operations 定向测试覆盖表单、幂等键、运行时间线、取消/重跑、空态和错误恢复；未在前端复制运行状态机 | `DM-35A` |
| 2026-07-30 | `DM-35A` | 已完成 | 实现 AssetCheckResult 与 QualityIssue 列表、详情及 acknowledge/resolve/waive 处置；waive 显式收集用途、批准人、期限和原因，处置后继续展示原始不可变检查证据 | Quality 定向测试覆盖处置动作、权限、乐观版本、waive 字段、不可变证据与错误恢复 | `DM-35B` |
| 2026-07-30 | `DM-35B` | 已完成 | 实现 Snapshot 与 Release 分离列表、Snapshot manifest/coverage/quality/lineage/发布历史详情、候选 FitnessEvaluation 和 research/production 发布；production 必须具备 allowed 评估、原因及独立危险确认，非法 JSON 以可恢复表单错误呈现 | Snapshot/Release 定向测试覆盖状态分离、详情证据、Fitness、发布门禁、非法 JSON 和权限；Chrome 验证危险按钮禁用/启用且未实际发布 | `DM-35C` |
| 2026-07-30 | `DM-35C` | 已完成 | 实现有界查询预览、显式 Release/Snapshot selector、scope、decision time、semantics 与 fields，展示完整 QueryReceipt 和 API/Python 示例；lineage consumer 仅按服务端权限显示，复制内容不含凭证 | Access 定向测试覆盖查询预算、冻结版本、回执证据、示例脱敏、lineage 权限和恢复状态 | `DM-36` |
| 2026-07-30 | `DM-36` | 已完成 | 完成 Chrome 桌面/390×844 窄屏、键盘焦点、表单标签、成功/空/加载/错误/恢复、下游影响和 production 危险确认验收；增加 G5 路由、导入和旧 API 静态门禁及非破坏性验收记录 | G5 定向 8 files/26 tests、Web 全量 62 files/404 tests、ESLint 零 warning、TypeScript、Next.js production build、目标 API 20 tests、API Ruff/strict mypy 395 files、OpenAPI 一致性通过；Chrome 记录见 G5 验收文档 | `G5` 里程碑门禁 |
| 2026-07-30 | `G5` 新数据工作台里程碑门禁 | 已完成 | 聚合验证七个隔离工作区与详情深链完整存在；生产组件、目标 client/query keys/type 不导入旧 `features/data`、旧 client/type，也不调用旧 products/items API。现有生产工作台只在 `/data/products` 与 `/data/legacy/*` 暂时隔离保留，未建立兼容 facade、双读或生产导航切换；G8 负责直接删除。日 K 成功态覆盖 Snapshot/Release、manifest、coverage、质量、lineage consumer、Fitness 与发布影响 | G5 静态门禁 4 tests；定向及 Web/API 全量验证、构建和 Chrome 验收通过；全量 API+SDK 隔离回归见同日变更记录；`git diff --check` 通过 | `DM-37` |
| 2026-07-30 | `DM-37` | 已完成 | 新增受控身份登记 Connector/Stream，只接受 opaque delivery ref、发布时间与 SHA-256，不接受路径、URL、凭证或动态代码；建立正式 `cn_a_instruments` Definition、永久 UUID 与标识有效期三时态契约、单一权威来源政策、不可 waive 质量政策、自动化、Transform/Check registry 和统一 point-in-time resolver。代码变更、退市与跨市场标识保持同一 identity；日 K 删除测试身份片段依赖并直接使用正式契约 | DM-37 与日 K 组合 16 tests；Arrow contract preflight、质量门、真实 Parquet research Snapshot/Release、DuckDB point-in-time query、冻结 golden hash、编译 DAG 和 consumer fixture 通过；定向 Ruff/strict mypy 通过 | `DM-38` |
| 2026-07-30 | `DM-38` | 已完成 | 建立交易日历、完整/半日/休市 session、结算日与规则有效期契约；节假日修订同时受 known/ingested 历史时钟约束，日 K 自动化绑定正式 calendar asset | 4 项专属测试覆盖受控 Stream、半日市、修订、严格政策、真实 research Snapshot/Release、PIT 查询与 frozen baseline | `DM-39` |
| 2026-07-30 | `DM-39` | 已完成 | 建立逐证券逐日 trading status 基线及 production tradable gate | 专用转换、非法状态、known/ingested PIT、Snapshot/Query、consumer fixture 与 baseline 通过 | `DM-40` |
| 2026-07-30 | `DM-40` | 已完成 | 建立 raw/qfq/hfq 正值复权因子、来源修订和统一模式解析 | 零/负因子失败关闭；三模式、PIT、Snapshot/Query 与 baseline 通过 | `DM-41` |
| 2026-07-30 | `DM-41` | 已完成 | 建立永久身份公司行动、除权/登记/支付日及账户权益证据；显式零事件分区合法 | 负金额拒绝、零事件覆盖、Snapshot/Query、consumer fixture 与 baseline 通过 | `DM-42` |
| 2026-07-30 | `DM-42` | 已完成 | 三个 required 财务 Stream 合并为统一事实，冻结报表类型、科目、发布时间和修订主键 | 缺任一 required input 失败；发布时间未来泄漏门禁、Snapshot/Query 与 baseline 通过 | `DM-43` |
| 2026-07-30 | `DM-43` | 已完成 | 分离 `fx_rates` 与 `interest_rates`，冻结报价方向、UTC、新鲜度、期限、年化单位和 day-count | 非法货币对、非正汇率和非法 day-count 拒绝；两资产 Snapshot/Query 与 baseline 通过 | `DM-44A` |
| 2026-07-30 | `DM-44A` | 已完成 | 建立授权 GICS 文件 hash/license、整批原子提交、有效期和历史分类 | 非法 hash/有效期拒绝；PIT、Snapshot/Query、consumer fixture 与 baseline 通过 | `DM-44B` |
| 2026-07-30 | `DM-44B` | 已完成 | 建立 ETF 披露日持仓快照，ETF/成分均使用永久身份，冻结权重/数量/市值/币种 | 权重范围与同批合计、数量/市值、整批提交、Snapshot/Query 与 baseline 通过 | `DM-45A` |
| 2026-07-30 | `DM-45A` | 已完成 | 建立白名单 HTTPS 文档事件、内容寻址原文归档、正文权限、无网络沙箱解析与可重建投影契约 | HTTP/非白名单/非法 hash/权限失败关闭；Snapshot/Query、consumer fixture 与 baseline 通过 | `DM-45B` |
| 2026-07-30 | `DM-45B` | 已完成 | 派生特征只接受四个冻结上游 Snapshot，冻结 manifest、代码和参数 hash；禁止 Source/Raw 输入并执行 PIT join | 缺任一上游或 Raw 输入失败；复权特征结果、Snapshot lineage、Snapshot/Query 与 baseline 通过 | `G6` 里程碑门禁 |
| 2026-07-30 | `G6` 资产逐项迁入里程碑门禁 | 已完成 | 完成 13 个正式资产、11 个受控 Stream 和 9 个受控 Connector 定义；完整目录 DAG 无环。隔离数据库真实 deploy/activate 后逐资产存在 active contract、active materialization、active checks 和 active quality policy；所有资产均有真实 Parquet research Snapshot/Release、DuckDB PIT query 和冻结 baseline；新增目录静态拒绝旧 DataHub/旧模型 | G6 定向 47 tests、G6/日 K组合 47 tests、完整 API pytest 全绿；全量 Ruff、401 个应用源文件 strict mypy、全资产 frozen baseline、旧依赖负向扫描和 `git diff --check` 通过 | `DM-46A` |
| 2026-07-30 | `DM-46A` | 已完成 | 建立正式研究、参数扫描和 Qlib 冻结消费者，显式固定 Snapshot/Release/QueryReceipt、代码、参数、PIT 标签与复现 manifest | 相同输入/代码/参数复现 key 一致；未来标签、缺失输入、回执/结果漂移失败关闭；G7 专项通过 | `DM-46B` |
| 2026-07-30 | `DM-46B` | 已完成 | 建立事件/向量化回测数据 manifest 与 Python sandbox 只读挂载政策；强制公司行动及显式零事件覆盖，拒绝数据库、对象写、网络和宿主文件系统 | 双引擎、公司行动语义、只读 mount、隔离 scratch 和 deny capabilities 专项通过；静态无热表、旧 helper 或双读入口 | `DM-47A` |
| 2026-07-30 | `DM-47A` | 已完成 | 风险消费者冻结行情、复权、公司行动、FX、因子和组合版本，RiskSnapshot 保存五条实际 Snapshot/Release/receipt 证据 | manifest/result/evidence hash 全闭合；业务 scope 或决策时钟差异失败关闭 | `DM-47B` |
| 2026-07-30 | `DM-47B` | 已完成 | 绩效与归因消费者冻结行情、FX、公司行动、基准和账本版本，历史重建只使用固定 Snapshot/Release | 四条实际 receipt 证据、固定版本选择器和无 release head 静态门禁通过 | `DM-48` |
| 2026-07-30 | `DM-48` | 已完成 | 交易消费者强制 production Release；停复牌、价格、FX、公司行动和规则逐输入按真实 scope/time/semantics 重算正式 FitnessEvaluation 并通过严格 ProductionDataGate | 五输入逐项评估；research Release 和漂移 Fitness 身份失败关闭；评估 hash 与 Snapshot/Release/manifest 证据冻结 | `DM-49` |
| 2026-07-30 | `DM-49` | 已完成 | 建立有界 Dashboard/Research Overview projection 和 Source/检查/Snapshot 反向影响读模型，贯通研究、风险、绩效和交易四域 | 1..100 上限、truncated 语义及四域 Source/check/Snapshot 反查专项通过 | `G7` 里程碑门禁 |
| 2026-07-30 | `G7` 业务消费者改造里程碑门禁 | 已完成 | 新增只依赖新数据平台 query、fitness、gate 和制品端口的隔离消费者层；所有业务输入闭合固定 Snapshot、Release、QueryReceipt 与 Arrow result hash；静态依赖图拒绝旧 data application/model/provider、基础设施、热表、双读和 channel head；生产装配明确留到 G8 原子切换 | G7 专项与里程碑 16 tests、全部 `test_data_platform_*` 回归、全量 Ruff、409 个应用源文件 strict mypy、完整 API pytest、Web ESLint/TypeScript/62 files 404 tests/Next.js production build、CLI、Compose 和 `git diff --check` 全部通过 | `DM-50` |
| 2026-07-30 | `DM-50..DM-53` | 已完成 | 建立确定性旧系统离线导出、控制面幂等导入、数据事实重建与十步切换/整栈恢复编排；所有旧对象具有明确 disposition，secret 不进入 bundle，journal 不可覆盖 | cutover export/control-plane/data-facts/orchestrator 定向回归；两次确定性导出；第一次 production-equivalent 副本成功演练；故障注入恢复旧制品与备份且无需新系统读取旧表 | `DM-54` |
| 2026-07-30 | `DM-54..DM-56` | 已完成 | 后端、Worker、Scheduler、CLI、四类业务消费者和正式导航切到目标数据平台；删除旧前后端、DataHub、ORM、task、CLI、通用数据项 Python 访问、统一兼容 client 与文档入口，不保留 fallback/双读/双写/facade | OpenAPI/task/CLI/import/route/bundle denylist 归零；旧 API 404；完整 API 与 Web 回归通过 | `DM-57` |
| 2026-07-30 | `DM-57` | 已完成 | 新增不可逆 `0112` 终局迁移，显式删除旧表、权限和业务引用；建立只按精确零引用对象清单清理的安全端口 | 空库直升与旧 head 升级均得到纯目标 schema；迁移/对象清理定向测试通过；glob、目录、引用变化与 hash 变化均失败关闭 | `DM-58` |
| 2026-07-30 | `DM-58` | 阻塞 | 在第二个 production-equivalent 副本执行正式十步 runbook，固化演练对象 manifest、RTO、恢复点、角色批准、维护窗口、停止与整体回滚条件；当时形成的发布准入结论已由 `DM-60` 撤销 | 两次离线步骤/状态、恢复注入、API/SDK/Web、静态检查、构建与 Chrome 证据保留；未覆盖正式 Worker、production 存储/查询和监控 | `DM-60` 最终复核 |
| 2026-07-30 | `G8` 离线迁移、切换与强制清除 | 阻塞 | `DM-50..DM-58` 的离线迁移和旧代码/页面/表清除完成；原“可发布”结论由 `DM-60` 撤销 | [G8 复核记录](data-module-g8-acceptance.md)与[最终验收报告](data-module-final-acceptance.md)；`DM-59` 未授权、未执行 | `DM-60` |
| 2026-07-30 | `DM-60` 最终契约对账与发布门禁纠偏 | 已完成 | 从部署入口复核完整数据链，确认 Worker/outbox、production 数据访问/存储、Source health 和可观测性未闭合，撤销 `DM-58` 发布准入；补齐资产物化历史 API、生成契约并清除残留 tag | 目录与 G1 定向测试通过；OpenAPI manifest/TypeScript 已生成；[最终验收报告](data-module-final-acceptance.md)提供逐项代码证据和重新准入条件 | `DM-61` |
| 2026-07-31 | `DM-61` 执行闭环 | 已完成 | durable outbox publisher、五种 RunTarget 的幂等 TaskRun DAG、dispatcher、production executor、Celery Worker、依赖推进与终态聚合 | 17 个执行闭环专项、23 个 HTTP/执行组合用例；全部目标覆盖成功与首次失败原地恢复 | `DM-62` |
| 2026-07-31 | `DM-62` 生产数据面 | 已完成 | S3 raw/canonical/manifest/export、locator/cache、Vault KV v2 resolver、production registries/runtime 和 Source probe | 真实 MinIO 重复运行及 production runtime/catalog 10 个用例；API/SDK/Agent 与四类消费者组合回归通过 | `DM-63` |
| 2026-07-31 | `DM-63` 可观测性 | 已完成 | 14 项指标、JSON 结构化日志、API/Worker metrics endpoint、Prometheus、Grafana 和十类告警 | observability 专项通过；`promtool check config` 与十类 rules 故障注入通过 | `DM-64` |
| 2026-07-31 | `DM-64` 第三次生产等价全链路验收 | 已完成 | 隔离 PostgreSQL/MinIO 全链复核、迁移纠偏、每例 PostgreSQL 隔离、13 资产发布基线、Chrome 桌面/移动验收与最终文档对账 | `./scripts/wealth-quant test verify` 全部通过；PostgreSQL 18 项、Web 53 files/289 tests、build、Prometheus、Chrome 和 `git diff --check` 通过 | `DM-59`（等待独立授权） |

若阶段阻塞，记录：

- 已完成的安全工作；
- 精确阻塞条件；
- 已尝试的验证；
- 需要用户决定或外部状态；
- 恢复后仍从同一阶段继续，不跳到下一阶段。

## 十四、范围控制与变更机制

- 新发现的必要工作优先加入现有阶段；若会让阶段跨越两个独立能力，则新增子阶段，例如 `DM-24A`，并更新依赖图。
- 不因为实现困难而弱化零兼容、不可变事实、point-in-time、权限、审计或质量门禁。
- 不提前引入 Kafka、Spark、Dagster runtime、Iceberg 表格式或通用低代码执行平台。
- 不在开发阶段将隔离的新旧系统同时作为生产真相。
- 架构术语变化必须先更新稳定架构文档，再更新实施蓝图和本文，禁止只在代码中产生第三套名字。
