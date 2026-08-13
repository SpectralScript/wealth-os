# 数据模块架构与用例

类型：稳定数据架构
状态：维护中
最后核验：2026-08-13
权威范围：DataAsset、Source、运行、质量、Snapshot/Release、PIT、血缘、查询和消费边界

## 目标

WealthOS 数据平台为研究、量化、组合、风险、决策和复盘提供可识别、可验证、可冻结、可重放的数据。它优先保证时间点正确、来源透明、质量可解释和故障可恢复，不追求超低延迟或无边界规模。

第一代中低频系统以 A 股日频为落地市场。结构化数据和公告索引优先使用已获授权的 TuShare 能力，关键事件仍以交易所公告、公司正式财报和监管文件原文为事实来源。来源按用途分级，而不是把所有文本等权送入模型：

| 级别 | 来源 | 首要用途 |
| --- | --- | --- |
| S | 交易所公告、公司正式财报、监管文件 | 事实确认和风险判断 |
| A | TuShare 行情、复权、财务、指标和行业 | 核心量化 |
| B | 权威新闻、产业政策、公司正式互动 | 事件增强 |
| C | 普通财经媒体和研报 | 研究线索 |
| D | 社交媒体和短视频观点 | 不进入第一代核心模型 |

全市场历史新闻不是数据底座的前置条件；全市场历史公告只有在权限、许可、存储和恢复均通过验收后才纳入长期留存。

## 核心对象

| 对象 | 责任 | 关键不变量 |
| --- | --- | --- |
| DataAsset | 定义一种稳定数据产品及其 schema | code 和语义版本稳定 |
| Source | 定义来源实例、能力和非秘密配置 | 凭证只保存受限引用或密文 |
| SourceStream | 描述来源中的具体数据流 | 与资产映射显式、可版本化 |
| DataContract | 字段、类型、键、时间和兼容规则 | 变化必须可检测和迁移 |
| MaterializationDefinition | 从来源到 canonical 的确定性转换 | 固定版本、无隐式外部状态 |
| DataRun | 一次获取、物化、检查或发布请求 | 幂等、可取消、可恢复 |
| TaskRun/ExecutionAttempt | DAG 任务与单次执行 | lease、checkpoint 和尝试历史完整 |
| RawObject | 来源原始响应或文件证据 | 内容寻址、不可覆盖 |
| CanonicalPartition | 标准化列式分区 | schema、分区和 hash 可验证 |
| AssetCheckResult/QualityIssue | 质量检查和问题 | 不用一个全局 ready 掩盖上下文 |
| DatasetSnapshot | 一组不可变资产版本 | manifest 固定、可时间旅行 |
| AssetRelease | 面向 research/production 的命名发布 | 只指向合格 Snapshot |
| QueryReceipt | 一次读取的输入与结果证据 | 保存 release、范围、hash 和时间点 |
| LineageEvent | 对象间生产与消费关系 | 可追踪上游和受影响下游 |

## 数据生命周期

```text
DataAsset + SourceStream
  -> DataRun
  -> RawObject + ExtractionEvent
  -> CanonicalPartition / Materialization
  -> AssetCheckResult / QualityIssue
  -> DatasetSnapshot
  -> AssetRelease
  -> QueryReceipt
  -> Research / Quant / Portfolio / Risk / Decision / Review
```

原始对象成功提交后才推进提取 checkpoint；canonical 与质量结果完成后才创建 Snapshot；只有满足指定用途质量政策的 Snapshot 才能进入 Release。

## 时间语义

- `event_time`：来源事实发生或适用的时间。
- `as_of`：业务查询或结果所代表的时间点。
- `known_at`：该事实最早可被系统知道的时间。
- `ingested_at`：进入 WealthOS 的时间。
- `published_at`：进入特定 Release 的时间。

对财务、公告和会修订的来源，记录还应按资产契约明确：

- `observation_time`：数据描述的经济时点或报告期。
- `source_published_at`：原始来源发布时间。
- `available_at`：按来源和系统截止规则最早允许被决策使用的时间。
- `valid_from` / `valid_to`：同一事实版本的有效区间。
- `revision_id`、`source_id` 和 `content_hash`：修订、来源与内容身份。

财务 DataContract 至少映射 `report_period`、`ann_date`、`f_ann_date`、`update_flag` 和 `report_type`。PIT 读取只能从 `available_at <= decision_time` 的版本中选择当时最新有效版本，绝不能按报告期取得当前数据库里的最新修订。

现有 `event_time/as_of/known_at/ingested_at/published_at` 仍是平台通用时间语义；上述字段通过具体 DataContract 映射，不能为了蓝图另建一套并行时间系统。PIT 查询必须同时限制业务时点与 `known_at/available_at`，不得按报告期读取当前最新修订。

## 面向量化的分层与证券范围

```text
来源证据 / RawObject（受许可与当前来源实现约束）
  -> CanonicalPartition
  -> PIT View
  -> Feature Snapshot
  -> Dataset Snapshot
  -> 当前 Signal / Decision / Paper State
```

来源许可或当前标准数据实现不允许保存完整原始响应时，至少保存响应哈希、来源、请求时间、行数和转换审计；不得为了追求“Raw 永久保存”绕过授权或推翻已经验收的 canonical-first 实现。CSV 只用于临时导出和人工检查，训练读取 Parquet/Arrow Snapshot。

证券主数据按时点维护代码与名称历史、上市退市、风险警示、停复牌、行业归属、股本、复权、交易板块和可交易状态。量化 Universe 由历史日的资格、流动性、数据覆盖和风险状态动态生成；约 1,000—2,000 只或按 60 日成交额保留约 1,500 只只是首批 A 股实验候选，不是固定契约。

第一代 Universe 规则以“达到最低上市观察期、最近流动性不在最差区间、可交易、关键行情和财务字段完整、无明确风险警示”为目标口径；规则版本、入选原因、排除原因和每日成员必须进入 UniverseSnapshot。市场与环境指标可以使用全市场，个股训练和纸面组合只能使用对应历史日的动态 Universe。

研究和历史分析必须同时约束 `as_of` 与 `known_at`，不能用后来披露的数据污染当时判断。`latest` 只能用于探索界面；正式运行必须固定 Snapshot/Release。

## 获取与物化

1. API 创建 DataRun、任务图和 outbox 后立即返回。
2. Worker 根据 SourceSelectionPolicy 选择允许来源。
3. 来源响应先写 RawObject，计算媒体类型、大小和 SHA-256。
4. 版本化转换器生成 canonical 记录和分区。
5. 质量策略检查 schema、唯一性、覆盖、时间、异常值和跨源差异。
6. 失败保存 finding、影响和恢复动作，不推进 watermark。
7. 成功结果以不可变 manifest 创建 Snapshot，并由显式操作发布 Release。

重复请求使用稳定 fingerprint 复用安全结果。分页 checkpoint 只在 raw 和 canonical 证据均已提交时推进。

## 存储边界

### PostgreSQL

保存控制面、关系、状态、版本、质量、运行、manifest 元数据和审计。它不保存大规模原始正文或 canonical 列式内容。

### 对象存储

保存 RawObject、Parquet/Arrow 分区、Snapshot manifest、导出和归档文档。对象 key 不包含 token、个人身份、账户号、签名参数或其它 secret。

### Redis

用于队列和短期协调，不保存数据平台权威状态。任务能够从 PostgreSQL/outbox 和对象存储恢复。

## 质量与适用性

质量不是单一红绿灯。`FitnessEvaluation` 至少包含：

- 目标用途：exploration、research、portfolio、risk 等。
- 时间范围、市场、证券范围和所需字段。
- 输入 Snapshot/Release 与评估政策版本。
- `pass`、`review` 或 `blocked` 结论。
- findings、受影响对象和恢复动作。

同一数据可以适合探索但不适合正式回测；工作台摘要不能替代任务开始时针对真实范围的重新评估。

进入每日特征或推理前执行以下最低门控；每项动作是目标语义，具体阈值由版本化质量策略保存：

| 检查 | 失败动作 |
| --- | --- |
| 交易日错误 | 停止当日流程 |
| 行情覆盖异常 | 停止新增候选 |
| 重复主键 | 停止特征生成 |
| 复权因子异常跳变 | 隔离相关证券 |
| 财务版本违反时间顺序 | 阻止相关数据进入训练 |
| 行业成分缺失 | 降低行业模型置信度 |
| 公告重复或时间异常 | 不进入事件因子 |
| 特征缺失率突增 | 建立数据告警和复核任务 |
| 超过最大允许陈旧时间 | 输出 `SYSTEM_HALT`，不生成新增候选 |

阻断级问题将受影响运行标记为不可用并保留上一份成功结果、截至时间和影响范围；恢复后必须重新生成快照和所有受影响下游结果。

## 查询契约

- 用户和服务通过 typed selector 查询，不提交任意 SQL 或对象路径。
- 查询必须固定 DataAsset、Snapshot/Release、字段、过滤、排序和上限。
- 返回数据同时返回 QueryReceipt 或等价引用。
- 大结果生成有界导出产物，不在 HTTP 内无限流式返回。
- Python SDK 只依赖公开 HTTP 契约，不导入服务端 ORM、provider 或基础设施。
- 搜索索引和缓存可以重建，不成为新的数据事实来源。

## 业务消费

| 消费者 | 必须保存的证据 |
| --- | --- |
| 投资研究 | 材料/数据引用、QueryReceipt、时间点和来源 |
| 量化分析 | Snapshot/Release、代码、参数、日历、费用和运行产物 |
| 组合估值 | 价格、汇率、时间点、缺失和陈旧状态 |
| 风险计算 | 组合快照、数据版本、模型版本和计算窗口 |
| 投资决策 | 被引用的研究、量化、组合和风险结果版本 |
| 复盘 | 当时可知的历史 Snapshot/Release，而非后来数据 |

数据平台不拥有研究结论、组合估值、风险结果或投资决定。它提供输入事实、质量和血缘。

## 前端工作区

数据管理至少提供：

- 资产目录和详情。
- 来源与数据流配置，但连接授权由设置模块拥有。
- 自动化策略和计划。
- 运行、步骤、日志摘要、取消、重试和恢复。
- 质量问题、影响分析和处置。
- Snapshot/Release、比较、发布和回滚。
- 查询、血缘和受影响消费者。

页面必须覆盖无来源、无数据、运行中、部分成功、质量阻断、发布等待和恢复状态。

## 安全与恢复

- 凭证不进入前端、日志、RawObject 元数据、Task payload 或导出。
- 外部文档抓取使用 HTTPS 主机白名单、大小限制、重定向限制和隔离解析。
- Worker 使用 lease、heartbeat、attempt 和 checkpoint 处理崩溃恢复。
- 发布、waive、回滚和删除要求明确权限、理由、预览和审计。
- 备份必须覆盖 PostgreSQL 控制面与对象存储内容，并在隔离环境验证恢复。

## 当前实现和历史

当前实现、成熟度和缺口见[当前状态](../project/status.md)，运行操作见[数据平台运行手册](../operations/data-platform.md)，后续方向见[开发主计划](../project/wealth-os-development-plan.md)。旧 DataHub 和数据平台重构计划已经删除，当前代码、测试和负向门禁是唯一有效依据。
