# WealthOS 状态语义目录与枚举冲突矩阵

类型：状态契约与迁移台账
状态：维护中
最后核验：2026-08-11
任务：`P00-G01-T04`

本文定义 WealthOS 的状态分层，并把数据库字符串字段、Python `Enum/StrEnum`、Pydantic `Literal` 和前端类型/文案映射接到同一目录。目标语义来自[领域模型](../overview/domain-model.md)和[投资工作流](../overview/investment-workflow.md)，当前事实范围来自[实现映射](wealth-os-implementation-map.md)，状态恢复入口的 URL 迁移见[URL 迁移清单](wealth-os-url-migration-inventory.md)。

本切片只建立契约、冲突处置和自动门禁，不批量修改现有 enum/string、不迁移数据库，也不为缺少证据的历史记录推断状态。

## 状态分层规则

1. 状态必须先回答“谁的状态”：业务对象、Task、ProgramRun、Confirmation、Connection 或数据质量；禁止只写“status 表示当前状态”。
2. ProgramRun 成功只证明程序契约完成；Task 完成只证明工作事项结束；Confirmation 通过只记录人的处置；三者都不得自动批准业务对象。
3. 业务对象由事实 owner 定义自己的生命周期；对象治理枚举仅适用于可版本化、可评审对象，不强迫 Portfolio、Position、Connection 等对象套用。
4. 质量检查结果是不可变事实，问题处置才有生命周期；健康状态是当前观测，不应伪装成一次运行结果。
5. 终态对象如需恢复，默认创建新版本、新 Task、新 ProgramRun、新确认请求或新检查结果；不得原地把历史终态改回运行态。
6. 数据库可暂时保留裸 `String`，但 application/domain 必须约束写入；API 和 Web 不得自行发明数据库不存在的正式状态。

## 目标状态层

| Layer ID | 所属对象 | 目标枚举 | 允许转换 | 终态 | 恢复动作 | 唯一写入者 | 当前映射 | 迁移风险 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| STATE-LAYER-OBJECT | 可版本化业务对象的治理阶段 | `DRAFT / CANDIDATE / VALIDATED / APPROVED / REJECTED / SUPERSEDED` | `DRAFT -> CANDIDATE`；`CANDIDATE -> DRAFT/VALIDATED/REJECTED`；`VALIDATED -> CANDIDATE/APPROVED/REJECTED`；`APPROVED -> SUPERSEDED` | `REJECTED`、`SUPERSEDED`；`APPROVED` 可被后继版本 supersede | 从被拒对象创建修订版本；从已批准对象创建后继版本 | 对象所属业务 owner | 各业务 owner 输出对象特定映射；已退役 Workflow schema 不再作为输入接口 | 把 `approved` 当作确认结果或把 `active` 当作批准会越权 |
| STATE-LAYER-TASK | 用户理解和推进的工作事项 | `OPEN / IN_REVIEW / WAITING_HUMAN / BLOCKED / COMPLETED / CANCELLED` | `OPEN -> IN_REVIEW/WAITING_HUMAN/BLOCKED/COMPLETED/CANCELLED`；`IN_REVIEW -> OPEN/WAITING_HUMAN/BLOCKED/COMPLETED/CANCELLED`；`WAITING_HUMAN/BLOCKED -> OPEN/CANCELLED` | `COMPLETED`、`CANCELLED` | 新建后继 Task，或对非终态 Task 执行明确的 resume/unblock | Task domain command；应用入口待 T07 | T03 只通过离线快照迁移 Workflow 状态；运行时不接受旧 Workflow/data Task 状态 | `running/succeeded/failed` 是程序语义，迁入 Task 会丢失人工等待含义 |
| STATE-LAYER-PROGRAM-RUN | 可取消、失败、重试的程序执行 | `QUEUED / RUNNING / SUCCEEDED / FAILED / CANCELLED` | `QUEUED -> RUNNING/FAILED/CANCELLED`；`RUNNING -> SUCCEEDED/FAILED/CANCELLED` | `SUCCEEDED`、`FAILED`、`CANCELLED` | 活动 run 追加新 Attempt；终态创建引用原 run 的新 ProgramRun，不回拨终态 | ProgramRun domain command；应用入口待 T07 | T02 已建立独立纯领域契约；`JobStatus` 等只作迁移输入，DataRun 细状态保留在领域层 | 抹平 `QUALITY_BLOCKED`、lease、publish 等细节会损失诊断，必须保留领域子状态 |
| STATE-LAYER-BUSINESS | Portfolio、Decision、Research、Quant、Risk 等正式业务事实 | 不设通用枚举；每个聚合单独定义，例如 Decision 可有 `DRAFT/APPROVED/REJECTED/DEFERRED/WITHDRAWN` | 只能由所属聚合状态机声明；跨 owner 事件只能请求转换 | 由聚合定义，已确认历史优先不可变 | 新版本、冲销、撤回、纠错命令或显式 reopen；动作必须写审计 | [事实所有权矩阵](wealth-os-fact-ownership.md)中的唯一 owner | 当前大量 ORM `status: String` 属于本层且取值散落 | 建一个“万能 status enum”会把批准、执行、可用性和业务结果混为一谈 |
| STATE-LAYER-CONFIRMATION | 一次明确问题的人工确认请求 | `PENDING / APPROVED / REJECTED / REVISION_REQUIRED / EXPIRED / CANCELLED` | 仅 `PENDING -> APPROVED/REJECTED/REVISION_REQUIRED/EXPIRED/CANCELLED` | 除 `PENDING` 外均为终态 | 创建新确认请求；`REVISION_REQUIRED` 产生修订 Task，不回写原请求 | Confirmation application command | WorkflowApproval 只作离线迁移来源；研究 `review_status` 需拆分业务评审与请求事实 | 同一个 `approved` 同时写确认和业务对象会绕过业务 owner |
| STATE-LAYER-CONNECTION | 外部工具/数据源连接生命周期与当前健康 | 生命周期 `ACTIVE / PAUSED / RETIRED`；健康 `UNKNOWN / HEALTHY / DEGRADED / UNAVAILABLE` | 生命周期 `ACTIVE <-> PAUSED`、`ACTIVE/PAUSED -> RETIRED`；健康由每次检查覆盖，不作审批状态机 | 生命周期 `RETIRED`；健康无终态 | resume、重新授权、修复配置、重新检查或创建替代 Connection | Connection application command；健康检查只写观测 | `SourceHealthStatus`、`AssetHealthStatus` 可映射健康；broker `connected` 仅属历史连接 | 把 `failed`、`blocked` 或 HTTP 状态当连接生命周期会导致错误恢复动作 |
| STATE-LAYER-DATA-QUALITY | 不可变质量检查结果与问题处置 | 结果 `UNKNOWN / PASSED / WARNING / FAILED / SKIPPED`；问题 `OPEN / ACKNOWLEDGED / RESOLVED / WAIVED` | 结果不可变；问题 `OPEN -> ACKNOWLEDGED/RESOLVED/WAIVED`，`ACKNOWLEDGED -> RESOLVED/WAIVED` | 每次结果均不可变；问题 `RESOLVED/WAIVED` | 新检查产生新结果；已解决问题复发时创建或关联新问题 | 数据质量 command | `AssetCheckResultStatus`、`QualityIssueStatus` 基本兼容；`QUALITY_BLOCKED` 是运行被质量门禁阻断 | 把 `failed` 同时解释为程序崩溃和质量不通过会给出错误重试动作 |

目标枚举是后续领域契约的基线，不授权批量替换当前值。Task 与 ProgramRun 已分别由 `P01-G02-T01/T02` 固化；旧状态映射必须等待 `T03`，不能让迁移输入反向扩张新枚举。

## 当前生命周期、结果与健康枚举

“转换来源”为“无”表示当前值是不可变结果/观测或源码没有状态机，不能由调用方猜转换。“目标映射”是迁移方向，不是当前 API 已实现保证。

| ID | 当前源码枚举与值 | 所属层 | 当前转换来源 | 当前终态/稳定值 | 恢复动作 | 目标映射 | 迁移风险 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| ST-CUR-001 | `apps/api/app/application/data/commands/canonical_commit.py::CanonicalDisposition`：`canonical/quarantine` | STATE-LAYER-DATA-QUALITY | 无，不可变提交处置 | 两者均不可变 | 修复后创建新物化 | 质量结果 + 物化事实，不升级为业务批准 | `canonical` 不等于 `approved` |
| ST-CUR-002 | `apps/api/app/application/data/commands/catalog.py::CatalogChangeKind`：`added/changed/unchanged/removed` | STATE-LAYER-BUSINESS | 无，diff 结果 | 全部不可变 | 重新比较版本 | 保持目录差异结果 | `removed` 不是对象删除状态 |
| ST-CUR-003 | `apps/api/app/application/data/connectors.py::RawEnvelopeStatus`：`complete/partial/empty/failed` | STATE-LAYER-DATA-QUALITY | 无，提取结果 | 全部不可变 | 新 ProgramRun 重试提取 | 映射质量/完整性结果 | `failed` 不得直接映射 ProgramRun failed |
| ST-CUR-004 | `apps/api/app/application/data/source_selection.py::SourceCandidateStatus`：`succeeded/failed/skipped` | STATE-LAYER-PROGRAM-RUN | 无，候选尝试结果 | 全部不可变 | 新 attempt/候选 | ProgramRun attempt 子状态 | 不得把候选成功当整次 run 成功 |
| ST-CUR-005 | `apps/api/app/domain/data/assets.py::AssetStatus`：`active/deprecated/retired` | STATE-LAYER-BUSINESS | domain 方法 | `retired` | 新版本/替代资产 | 保留 DataAsset 生命周期 | `active` 不是 `APPROVED` |
| ST-CUR-006 | `apps/api/app/domain/data/automation.py::AutomationPolicyStatus`：`draft/enabled/paused/disabled` | STATE-LAYER-BUSINESS | domain 方法 | `disabled` | 新策略或显式启用/恢复 | 保留自动化策略生命周期 | `paused` 与 Task blocked 不同 |
| ST-CUR-007 | `apps/api/app/domain/data/automation.py::AutomationFiringOutcome`：`run_created/run_reused/skipped/coalesced/blocked` | STATE-LAYER-PROGRAM-RUN | 无，触发结果 | 全部不可变 | 调整策略后新触发 | ProgramRun 创建结果 | `blocked` 不是 Task blocked |
| ST-CUR-008 | `apps/api/app/domain/data/catalog.py::CatalogRevisionStatus`：`registered/active/superseded` | STATE-LAYER-BUSINESS | domain 方法 | `superseded` | 创建新修订 | 目录对象特定生命周期 | `active` 不能泛化为对象批准 |
| ST-CUR-009 | `apps/api/app/domain/data/connectors.py::PublishedDefinitionStatus`：`active/deprecated/retired` | STATE-LAYER-BUSINESS | domain 方法 | `retired` | 新定义版本 | 定义对象生命周期 | 与 `DefinitionStatus` 同义但粒度不同 |
| ST-CUR-010 | `apps/api/app/domain/data/materialization_facts.py::ExtractionResult`：`succeeded/failed` | STATE-LAYER-PROGRAM-RUN | 无，不可变事实 | 两者均不可变 | 新 extraction attempt | ProgramRun 子结果 | `succeeded` 不等于数据可用 |
| ST-CUR-011 | `apps/api/app/domain/data/materialization_facts.py::ExtractionCompleteness`：`complete/partial/empty/unknown` | STATE-LAYER-DATA-QUALITY | 无，不可变事实 | 全部不可变 | 新检查/提取 | 数据质量结果 | `complete` 不等于 Task completed |
| ST-CUR-012 | `apps/api/app/domain/data/outbox.py::OutboxEventStatus`：`pending/publishing/published/dead_letter` | STATE-LAYER-PROGRAM-RUN | outbox repository/worker | `published/dead_letter` | dead letter 重放创建新 attempt | 基础设施投递子状态 | 不得暴露为用户 Task 状态 |
| ST-CUR-013 | `apps/api/app/domain/data/planning.py::QuotaCircuitStatus`：`closed/open/half_open` | STATE-LAYER-CONNECTION | circuit breaker | 无，均可继续观测变化 | 等待冷却/探测 | Connection 能力健康细节 | `open` 与 Task OPEN 完全不同义 |
| ST-CUR-014 | `apps/api/app/domain/data/quality.py::AssetCheckResultStatus`：`passed/failed/error/skipped` | STATE-LAYER-DATA-QUALITY | 无，不可变结果 | 全部不可变 | 新检查；`error` 另建运行诊断 | 质量结果 | `failed` 与程序失败同名不同义 |
| ST-CUR-015 | `apps/api/app/domain/data/quality.py::QualityIssueStatus`：`open/acknowledged/resolved/waived` | STATE-LAYER-DATA-QUALITY | domain 方法 | `resolved/waived` | 复发新建/关联问题 | 质量问题生命周期 | `open` 与 Task OPEN 同名不同义 |
| ST-CUR-016 | `apps/api/app/domain/data/raw_ingestion.py::RawObjectWriteStatus`：`staged/object_committed/reclaiming/finalized/reclaimed` | STATE-LAYER-BUSINESS | domain 方法 | `finalized/reclaimed` | 新 write intent | 原始对象写入子状态 | 不能映射为 ProgramRun 五态后丢失回收语义 |
| ST-CUR-017 | `apps/api/app/domain/data/runs.py::RunPartitionStatus`：`pending/running/succeeded/failed/cancelled/skipped/quality_blocked` | STATE-LAYER-PROGRAM-RUN | orchestration command | `succeeded/failed/cancelled/skipped/quality_blocked` | 新 partition attempt/run | ProgramRun 细粒度子状态 | `quality_blocked` 必须保留原因而非压成 failed |
| ST-CUR-018 | `apps/api/app/domain/data/serving.py::AssetHealthStatus`：`healthy/degraded/unhealthy/unknown` | STATE-LAYER-DATA-QUALITY | 每次健康投影覆盖 | 无终态 | 新检查/修复来源 | 数据可用性健康观测 | 与 Connection 健康值近义但 owner 不同 |
| ST-CUR-019 | `apps/api/app/domain/data/serving.py::FitnessDecision`：`allowed/review/blocked` | STATE-LAYER-DATA-QUALITY | 无，适用性决策 | 全部不可变 | 新快照/新判断 | 数据适用性结果 | `review` 不是 Confirmation pending |
| ST-CUR-020 | `apps/api/app/domain/data/sources.py::SourceHealthStatus`：`healthy/degraded/unhealthy/unknown` | STATE-LAYER-CONNECTION | 每次健康检查覆盖 | 无终态 | 重新授权/配置/检查 | ConnectionHealth；`unhealthy -> unavailable` 投影 | 改名时须保留历史原值 |
| ST-CUR-021 | `apps/api/app/domain/data/state_machines.py::DefinitionStatus`：`draft/validating/testing/active/deprecated/retired` | STATE-LAYER-BUSINESS | `definition_transition_table()` | `retired` | 创建新定义版本 | 对象特定生命周期 | validating/testing 是 ProgramRun 阶段而非治理状态，后续需拆分 |
| ST-CUR-022 | `apps/api/app/domain/data/state_machines.py::RunStatus`：`queued/planning/waiting_quota/running/validating/publishing/succeeded/failed/cancelled/quality_blocked` | STATE-LAYER-PROGRAM-RUN | `RUN_TRANSITIONS` | `succeeded/failed/cancelled/quality_blocked` | `create_rerun()` 创建新 run | 五态 ProgramRun 投影 + 领域 phase/block reason | 直接缩枚举会丢失等待配额和发布阶段 |
| ST-CUR-023 | `apps/api/app/domain/data/state_machines.py::TaskStatus`：`pending/ready/running/waiting_retry/succeeded/failed/cancelled/skipped` | STATE-LAYER-PROGRAM-RUN | `TASK_TRANSITIONS` | `succeeded/failed/cancelled/skipped` | 新 data task attempt | 改名为 DataTaskRunStatus，映射 ProgramRun step | 名称 `TaskStatus` 会误导为用户 Task |
| ST-CUR-024 | `apps/api/app/domain/data/state_machines.py::ExecutionAttemptStatus`：`claimed/running/succeeded/failed/cancelled/timed_out/lease_expired` | STATE-LAYER-PROGRAM-RUN | `EXECUTION_ATTEMPT_TRANSITIONS` | 除 `claimed/running` 外 | 新 attempt | ProgramRun Attempt 子状态 | lease 过期不能覆盖为普通 failed |
| ST-CUR-025 | `apps/api/app/domain/data/state_machines.py::AssetMaterializationStatus`：`pending/writing/validating/committed/quarantined/failed/cancelled` | STATE-LAYER-PROGRAM-RUN | `ASSET_MATERIALIZATION_TRANSITIONS` | `committed/quarantined/failed/cancelled` | 新 materialization | ProgramRun phase + 数据发布结果 | committed 不等于 succeeded 或 approved |
| ST-CUR-026 | `apps/api/app/jobs/types.py::JobStatus`：`queued/running/succeeded/failed/cancelled/timed_out` | STATE-LAYER-PROGRAM-RUN | job service/worker | `succeeded/failed/cancelled/timed_out` | 新 JobRun/attempt | ProgramRun 五态；timed_out 映射 failed reason | 历史 JobRun 缺输入快照时不得伪造证据 |
| ST-CUR-027 | `apps/api/app/schemas/health.py::HealthStatus`：`OK/DEGRADED/FAILED` | STATE-LAYER-CONNECTION | 只读聚合 | 无终态 | 修复组件后重新探测 | 系统健康 read model，不作为 Connection 事实 | 大写值与 Web 小写状态并存 |
| ST-CUR-028 | `apps/api/app/domain/task.py::TaskStatus`：`OPEN/IN_REVIEW/WAITING_HUMAN/BLOCKED/COMPLETED/CANCELLED` | STATE-LAYER-TASK | `TASK_TRANSITIONS` 与 immutable domain command | `COMPLETED/CANCELLED` | 非终态 resume/unblock 回到 `OPEN`；终态创建 `FOLLOWS` 后继 Task | 目标 Task 状态，不接受 ProgramRun 状态 | 旧 Workflow/data Task 只通过 T03 离线映射，不提供运行时兼容 |
| ST-CUR-029 | `apps/api/app/domain/program_run.py::ProgramRunStatus`：`QUEUED/RUNNING/SUCCEEDED/FAILED/CANCELLED` | STATE-LAYER-PROGRAM-RUN | `PROGRAM_RUN_TRANSITIONS` 与 immutable domain command | `SUCCEEDED/FAILED/CANCELLED` | 活动 run 追加 attempt；终态创建带 `retry_of_run_id` 的新 ProgramRun | 目标 ProgramRun 五态，不拥有业务结果 | 旧 run 细状态必须显式投影，不能扩张目标枚举 |
| ST-CUR-030 | `apps/api/app/domain/program_run.py::ProgramAttemptStatus`：`QUEUED/RUNNING/SUCCEEDED/FAILED/CANCELLED` | STATE-LAYER-PROGRAM-RUN | ProgramRun attempt commands | `SUCCEEDED/FAILED/CANCELLED` | retryable failure 在预算内追加连续编号 attempt | ProgramRun 内部 attempt 生命周期 | attempt 成功不能单独推断整个 ProgramRun 或业务成功 |

## 当前 API `Literal` 状态

| ID | API 符号与值 | 所属层 | 允许转换/来源 | 终态与恢复 | 目标处置 | 风险 |
| --- | --- | --- | --- | --- | --- | --- |
| ST-LIT-006 | `apps/api/app/schemas/dashboard.py::DashboardWorkflowStatus`：`completed/action/waiting/blocked` | STATE-LAYER-TASK | 只读投影 | 不适用；跳转事实详情恢复 | 改为 Task 分组 view，不落库 | `action` 是 UI 分组而非正式状态 |
| ST-LIT-007 | `apps/api/app/schemas/system.py::SystemStatusCode`：`ok/warning/failed/unknown` | STATE-LAYER-CONNECTION | 只读聚合 | 无终态；重新探测 | 保持系统健康 read model | 与 `HealthStatus` 大小写和值不同但语义近似 |

## 非状态 Enum 边界

下列 62 个枚举是格式、类型、策略、严重度、事件或错误分类，不具有生命周期转换、终态或恢复动作。它们保留当前枚举，不得因为值中出现 `running`、`failed`、`rejected` 等词就并入通用状态。

| 当前源码符号 | 语义分类 | 状态处置 |
| --- | --- | --- |
| `apps/api/app/application/data/commands/access_evidence.py::ReceiptSignatureAlgorithm`、`apps/api/app/application/data/commands/access_evidence.py::QueryReceiptPersistence` | 签名算法、回执持久化模式 | 非状态；保持枚举 |
| `apps/api/app/application/data/commands/canonical_commit.py::CanonicalArtifactKind` | 产物类型 | 非状态；保持枚举 |
| `apps/api/app/application/data/commands/catalog.py::CatalogDeployBlockerCode` | 阻断原因码 | 非状态；作为 reason/code |
| `apps/api/app/application/data/exports.py::AssetExportFormat` | 导出格式 | 非状态；保持枚举 |
| `apps/api/app/application/data/materialization_runner.py::MaterializationExecutionMode`、`apps/api/app/application/data/materialization_runner.py::MaterializationFindingSeverity`、`apps/api/app/application/data/materialization_runner.py::MaterializationLineageKind` | 运行模式、发现严重度、血缘类型 | 非状态；分别作为 mode/severity/kind |
| `apps/api/app/application/data/querying.py::SnapshotQueryMode` | 查询模式 | 非状态；保持枚举 |
| `apps/api/app/domain/data/assets.py::AssetKind`、`apps/api/app/domain/data/assets.py::DataClassification`、`apps/api/app/domain/data/assets.py::AssetVisibility`、`apps/api/app/domain/data/assets.py::ContractCompatibility` | 资产类型、密级、可见性、兼容性 | 非状态；保持枚举 |
| `apps/api/app/domain/data/automation.py::AutomationTriggerType`、`apps/api/app/domain/data/automation.py::AutomationOverlapPolicy`、`apps/api/app/domain/data/automation.py::AutomationCatchupMode` | 调度配置 | 非状态；保持枚举 |
| `apps/api/app/domain/data/connectors.py::PaginationMode` | 分页协议 | 非状态；保持枚举 |
| `apps/api/app/domain/data/control_audit.py::ControlAuditResourceType`、`apps/api/app/domain/data/control_audit.py::ControlAuditAction` | 审计对象与动作 | 非状态；保持枚举 |
| `apps/api/app/domain/data/lineage.py::LineageEventType`、`apps/api/app/domain/data/lineage.py::LineageDatasetKind` | 血缘事件/数据集类型 | 非状态；事件不可变，不作为当前状态 |
| `apps/api/app/domain/data/materialization_facts.py::RawRetentionClass`、`apps/api/app/domain/data/materialization_facts.py::CanonicalInputKind` | 保留级别、输入类型 | 非状态；保持枚举 |
| `apps/api/app/domain/data/materializations.py::MaterializationInputKind`、`apps/api/app/domain/data/materializations.py::MaterializationJoinRole` | 物化输入与角色 | 非状态；保持枚举 |
| `apps/api/app/domain/data/orchestration.py::TriggerOrigin`、`apps/api/app/domain/data/orchestration.py::SelectionMode`、`apps/api/app/domain/data/orchestration.py::RunTarget`、`apps/api/app/domain/data/orchestration.py::MaterializationKind` | 编排参数 | 非状态；保持枚举 |
| `apps/api/app/domain/data/outbox.py::OutboxAggregateType`、`apps/api/app/domain/data/outbox.py::OutboxEventType` | outbox 聚合/事件类型 | 非状态；保持枚举 |
| `apps/api/app/domain/data/planning.py::QuotaLedgerEventType` | 配额账本事件 | 非状态；不可变事件 |
| `apps/api/app/domain/data/quality.py::AssetCheckTargetKind`、`apps/api/app/domain/data/quality.py::AssetCheckExecutionPhase`、`apps/api/app/domain/data/quality.py::QualityDimension`、`apps/api/app/domain/data/quality.py::QualitySeverity`、`apps/api/app/domain/data/quality.py::QualityEvidenceKind` | 质量检查元数据 | 非状态；保持枚举 |
| `apps/api/app/domain/data/runs.py::RunErrorCode`、`apps/api/app/domain/data/runs.py::DataTaskKind` | 失败原因码、步骤类型 | 非状态；与 ProgramRun 状态并列保存 |
| `apps/api/app/domain/data/scope.py::Purpose`、`apps/api/app/domain/data/scope.py::ReleaseChannel` | 使用目的与发布通道 | 非状态；保持枚举 |
| `apps/api/app/domain/data/serving.py::FitnessFindingSeverity` | 发现严重度 | 非状态；保持枚举 |
| `apps/api/app/domain/data/source_selection.py::SelectionGranularity`、`apps/api/app/domain/data/source_selection.py::SourceSelectionRole`、`apps/api/app/domain/data/source_selection.py::MixedSourceMode` | 来源选择配置 | 非状态；保持枚举 |
| `apps/api/app/domain/data/sources.py::SourceEnvironment`、`apps/api/app/domain/data/sources.py::HealthCheckKind`、`apps/api/app/domain/data/sources.py::HealthErrorCategory`、`apps/api/app/domain/data/sources.py::SourceConfigurationAction` | 环境、检查类型、错误类别、审计动作 | 非状态；保持枚举 |
| `apps/api/app/domain/data/state_machines.py::DefinitionValidationMode` | 验证模式 | 非状态；决定 Definition 转换路径 |
| `apps/api/app/domain/task.py::TaskPriority`、`apps/api/app/domain/task.py::TaskTriggerType`、`apps/api/app/domain/task.py::WaitingReasonKind`、`apps/api/app/domain/task.py::TaskActionKind`、`apps/api/app/domain/task.py::TaskPermission`、`apps/api/app/domain/task.py::TaskRelationType`、`apps/api/app/domain/task.py::TaskTimelineEventType` | Task 优先级、来源、原因、动作、权限、关系和事件分类 | 非状态；作为 Task 状态机的不可变上下文，不得独立驱动生命周期 |
| `apps/api/app/domain/program_run.py::RunnerType`、`apps/api/app/domain/program_run.py::LogLevel`、`apps/api/app/domain/program_run.py::FindingSeverity`、`apps/api/app/domain/program_run.py::FailureCategory` | runner、日志、finding 严重度与失败类别 | 非状态；作为 ProgramRun 证据分类，不能驱动业务对象或 Task 生命周期 |
| `apps/api/app/jobs/types.py::JobType` | 作业类型 | 非状态；保持枚举 |

## 数据库通用 `status` 字段登记

当前 ORM 的 96 个 `status/*_status` 字段均为 `String` 或整数传输元数据，没有数据库 enum 约束。下表逐项登记语义；具体合法值暂由现有 application/service 负责，后续迁移必须先固化领域枚举再改数据库。

| 当前文件 | 字段 | 语义层 | 权威来源与处置 |
| --- | --- | --- | --- |
| `apps/api/app/models/backtest.py` | `apps/api/app/models/backtest.py::BacktestRun.status` | STATE-LAYER-PROGRAM-RUN | 回测运行子状态；映射 ProgramRun，保留量化细节 |
| `apps/api/app/models/broker.py` | `apps/api/app/models/broker.py::BrokerConnection.status`、`apps/api/app/models/broker.py::BrokerCredential.status`、`apps/api/app/models/broker.py::BrokerAccountBinding.status`、`apps/api/app/models/broker.py::BrokerShadowObservation.status`、`apps/api/app/models/broker.py::BrokerLiveAdmission.status`、`apps/api/app/models/broker.py::BrokerOrderEvent.broker_status`、`apps/api/app/models/broker.py::BrokerOrderEvent.apply_status`、`apps/api/app/models/broker.py::ReconciliationRun.status`、`apps/api/app/models/broker.py::ReconciliationIssue.status` | 连接、运行、业务与历史外部事实混合 | 历史 broker 语义按 P00-G02 分类；禁止统一映射或用于新 Connection |
| `apps/api/app/models/broker_statement.py` | `apps/api/app/models/broker_statement.py::BrokerStatementImport.status` | STATE-LAYER-PROGRAM-RUN | 导入业务批次状态映射 Task/ProgramRun，导入事实另存 |
| `apps/api/app/models/corporate_action.py` | `apps/api/app/models/corporate_action.py::InstrumentLifecycleEventApplication.status`、`apps/api/app/models/corporate_action.py::CorporateActionEntitlement.status`、`apps/api/app/models/corporate_action.py::CorporateActionBrokerSettlement.match_status`、`apps/api/app/models/corporate_action.py::CorporateActionBrokerSettlement.review_status` | STATE-LAYER-BUSINESS / CONFIRMATION | 组合 owner 管应用/权益；匹配和评审拆为候选结果与确认请求 |
| `apps/api/app/models/fx_conversion.py` | `apps/api/app/models/fx_conversion.py::FxConversionPlan.status`、`apps/api/app/models/fx_conversion.py::FxConversionSubmission.reservation_status`、`apps/api/app/models/fx_conversion.py::FxConversionSubmission.status`、`apps/api/app/models/fx_conversion.py::FxConversionSubmission.broker_status` | STATE-LAYER-BUSINESS / 历史外部状态 | 计划迁 Decision；提交/券商值只读归档，不进入目标执行路径 |
| `apps/api/app/models/job.py` | `apps/api/app/models/job.py::JobRun.status`、`apps/api/app/models/job.py::JobStep.status` | STATE-LAYER-PROGRAM-RUN | `JobStatus`/worker 是当前权威；映射 ProgramRun/RunStep |
| `apps/api/app/models/ledger.py` | `apps/api/app/models/ledger.py::PortfolioLedgerSnapshot.status`、`apps/api/app/models/ledger.py::PositionLotLedgerSnapshot.status` | STATE-LAYER-BUSINESS | 快照生成/可用性状态，不能代表 Portfolio 生命周期 |
| `apps/api/app/models/market.py` | `apps/api/app/models/market.py::Instrument.listing_status`、`apps/api/app/models/market.py::CorporateAction.status`、`apps/api/app/models/market.py::InstrumentTradingStatus.status` | STATE-LAYER-BUSINESS | 数据 owner 的证券/市场事实；不映射对象治理批准 |
| `apps/api/app/models/optimization.py` | `apps/api/app/models/optimization.py::PortfolioOptimizationRun.solver_status`、`apps/api/app/models/optimization.py::PortfolioOptimizationRun.status`、`apps/api/app/models/optimization.py::PortfolioOptimizationRun.decision_status` | PROGRAM-RUN / BUSINESS 混合 | solver/run 映射 ProgramRun；decision_status 迁 Decision，不允许运行成功即采纳 |
| `apps/api/app/models/order.py` | `apps/api/app/models/order.py::OrderPlan.status`、`apps/api/app/models/order.py::OrderPlan.risk_status`、`apps/api/app/models/order.py::Order.broker_status`、`apps/api/app/models/order.py::Order.status`、`apps/api/app/models/order.py::Order.reservation_status` | 历史 BUSINESS / 外部状态 | 按历史执行清单迁移或归档；不得用作目标自动交易状态机 |
| `apps/api/app/models/policy.py` | `apps/api/app/models/policy.py::InvestmentPolicy.status`、`apps/api/app/models/policy.py::RiskBudget.status`、`apps/api/app/models/policy.py::RiskSnapshot.status`、`apps/api/app/models/policy.py::RiskSnapshot.factor_risk_status`、`apps/api/app/models/policy.py::RiskSnapshot.factor_industry_control_status`、`apps/api/app/models/policy.py::RiskSnapshot.specific_risk_status` | STATE-LAYER-BUSINESS / DATA-QUALITY | policy/budget 由所属 owner 定义；风险计算可用性映射不可变检查结果 |
| `apps/api/app/models/portfolio.py` | `apps/api/app/models/portfolio.py::Portfolio.status`、`apps/api/app/models/portfolio.py::PositionLot.status`、`apps/api/app/models/portfolio.py::RiskRule.status`、`apps/api/app/models/portfolio.py::RiskCheckResult.status` | STATE-LAYER-BUSINESS / DATA-QUALITY | Portfolio/Lot 与 Risk 分 owner；检查结果不可变 |
| `apps/api/app/models/rebalance.py` | `apps/api/app/models/rebalance.py::TargetPortfolio.status`、`apps/api/app/models/rebalance.py::RebalanceProposal.status`、`apps/api/app/models/rebalance.py::RebalanceLeg.status`、`apps/api/app/models/rebalance.py::RebalanceLeg.recommendation_status`、`apps/api/app/models/rebalance.py::RebalanceFxRequirement.status` | STATE-LAYER-BUSINESS | 目标配置归 Portfolio，建议/处置归 Decision；不与确认状态合并 |
| `apps/api/app/models/research.py` | `apps/api/app/models/research.py::ResearchRun.status`、`apps/api/app/models/research.py::ResearchRun.review_status`、`apps/api/app/models/research.py::ResearchRun.quality_status`、`apps/api/app/models/research.py::FactorModelRelease.status`、`apps/api/app/models/research.py::FactorModelRelease.factor_risk_status`、`apps/api/app/models/research.py::FactorModelRelease.industry_control_status`、`apps/api/app/models/research.py::FactorModelRelease.specific_risk_status` | PROGRAM-RUN / CONFIRMATION / DATA-QUALITY / BUSINESS | 四类语义必须拆映射；review approval 不自动批准模型版本 |
| `apps/api/app/models/review.py` | `apps/api/app/models/review.py::DrawdownReview.status`、`apps/api/app/models/review.py::PerformanceDaily.status` | STATE-LAYER-BUSINESS | Review 与表现快照分别由 Review/Portfolio owner 定义 |
| `apps/api/app/models/strategy.py` | `apps/api/app/models/strategy.py::StrategyVersion.lifecycle_status`、`apps/api/app/models/strategy.py::StrategyVersion.health_status`、`apps/api/app/models/strategy.py::StrategyHealthScanRun.status`、`apps/api/app/models/strategy.py::StrategyHealthCheck.status`、`apps/api/app/models/strategy.py::StrategyHealthAlertDelivery.status`、`apps/api/app/models/strategy.py::StrategyHealthAlertDelivery.response_status`、`apps/api/app/models/strategy.py::StrategyVersionPromotion.status`、`apps/api/app/models/strategy.py::StrategyRun.status`、`apps/api/app/models/strategy.py::Signal.status` | OBJECT/BUSINESS、DATA-QUALITY、PROGRAM-RUN、投递元数据混合 | `response_status` 是 HTTP 整数而非领域状态；其它按版本、健康、运行、通知分别映射 |
| `apps/api/app/models/workflow.py` | `apps/api/app/models/workflow.py::WorkflowRun.object_status`、`apps/api/app/models/workflow.py::WorkflowRun.status`、`apps/api/app/models/workflow.py::WorkflowRun.result_object_status`、`apps/api/app/models/workflow.py::WorkflowRun.result_write_status`、`apps/api/app/models/workflow.py::WorkflowTask.status` | OBJECT / TASK / PROGRAM-RUN 混合 | 只读迁移来源；无 API/schema/service，按 T03 一次性映射后删除 |
| `apps/api/app/infrastructure/data/catalog_models.py` | `apps/api/app/infrastructure/data/catalog_models.py::CatalogRevisionModel.status` | STATE-LAYER-BUSINESS | `CatalogRevisionStatus` |
| `apps/api/app/infrastructure/data/materialization_fact_models.py` | `apps/api/app/infrastructure/data/materialization_fact_models.py::ExtractionEventModel.protocol_status`、`apps/api/app/infrastructure/data/materialization_fact_models.py::AssetMaterializationModel.status` | 外部协议元数据 / PROGRAM-RUN | protocol_status 保持来源原值；物化状态由 `AssetMaterializationStatus` 约束 |
| `apps/api/app/infrastructure/data/models.py` | `apps/api/app/infrastructure/data/models.py::SourceConnectorModel.status`、`apps/api/app/infrastructure/data/models.py::StreamDefinitionModel.status`、`apps/api/app/infrastructure/data/models.py::SourceModel.health_status`、`apps/api/app/infrastructure/data/models.py::SourceStreamModel.health_status`、`apps/api/app/infrastructure/data/models.py::SourceHealthCheckModel.status`、`apps/api/app/infrastructure/data/models.py::DataAssetModel.status`、`apps/api/app/infrastructure/data/models.py::DataContractModel.status`、`apps/api/app/infrastructure/data/models.py::MaterializationDefinitionModel.status`、`apps/api/app/infrastructure/data/models.py::SourceSelectionPolicyModel.status`、`apps/api/app/infrastructure/data/models.py::AssetCheckDefinitionModel.status`、`apps/api/app/infrastructure/data/models.py::QualityPolicyVersionModel.status`、`apps/api/app/infrastructure/data/models.py::AssetCheckResultModel.status`、`apps/api/app/infrastructure/data/models.py::QualityIssueModel.status` | BUSINESS / CONNECTION / DATA-QUALITY | 定义修订由对象特定生命周期约束；来源健康映射 Connection；检查结果与问题处置保持分层 |
| `apps/api/app/infrastructure/data/orchestration_models.py` | `apps/api/app/infrastructure/data/orchestration_models.py::AutomationPolicyModel.status`、`apps/api/app/infrastructure/data/orchestration_models.py::DataRunModel.status`、`apps/api/app/infrastructure/data/orchestration_models.py::DataOutboxEventModel.status`、`apps/api/app/infrastructure/data/orchestration_models.py::RunPartitionModel.status`、`apps/api/app/infrastructure/data/orchestration_models.py::DataTaskRunModel.status`、`apps/api/app/infrastructure/data/orchestration_models.py::DataExecutionAttemptModel.status` | BUSINESS / PROGRAM-RUN | 分别由 Automation、Run、Outbox、Partition、DataTaskRun、Attempt 枚举/状态机约束 |
| `apps/api/app/infrastructure/data/planning_models.py` | `apps/api/app/infrastructure/data/planning_models.py::SourceQuotaAccountModel.circuit_status` | STATE-LAYER-CONNECTION | `QuotaCircuitStatus`，仅是 circuit health |
| `apps/api/app/infrastructure/data/raw_ingestion_models.py` | `apps/api/app/infrastructure/data/raw_ingestion_models.py::RawObjectWriteIntentModel.status` | STATE-LAYER-BUSINESS | `RawObjectWriteStatus` |

## API schema 状态投影登记

以下 132 个 Pydantic 字段是数据库/领域状态的输入或投影。裸 `str` 只表示当前 schema 未收紧，不能视为开放扩展点。

| Schema 文件 | 字段 | 来源与前端映射规则 |
| --- | --- | --- |
| `apps/api/app/schemas/backtest.py` | `apps/api/app/schemas/backtest.py::QlibWorkflowRead.status`、`apps/api/app/schemas/backtest.py::PythonBacktestDataDependencyRead.status`、`apps/api/app/schemas/backtest.py::PythonBacktestRunRead.status`、`apps/api/app/schemas/backtest.py::PythonBacktestParameterScanRead.status`、`apps/api/app/schemas/backtest.py::PythonEngineComparisonFoldRead.status`、`apps/api/app/schemas/backtest.py::PythonPointInTimeAuditRead.status`、`apps/api/app/schemas/backtest.py::PythonVectorizedSignalComparisonRead.status`、`apps/api/app/schemas/backtest.py::PythonVectorizedParameterScanRead.status`、`apps/api/app/schemas/backtest.py::PythonVectorizedParameterScanRead.contract_status`、`apps/api/app/schemas/backtest.py::PythonEngineComparisonRead.status`、`apps/api/app/schemas/backtest.py::PythonStrategyValidationRead.status`、`apps/api/app/schemas/backtest.py::PythonStrategyValidationRead.acceptance_status`、`apps/api/app/schemas/backtest.py::BacktestRunRead.status` | Quant 运行/检查投影；Web 只能映射显示，不回写新值 |
| `apps/api/app/schemas/broker.py` | `apps/api/app/schemas/broker.py::BrokerConnectionRead.status`、`apps/api/app/schemas/broker.py::BrokerCredentialRead.status`、`apps/api/app/schemas/broker.py::BrokerAccountBindingCreate.status`、`apps/api/app/schemas/broker.py::BrokerAccountBindingUpdate.status`、`apps/api/app/schemas/broker.py::BrokerAccountBindingRead.status`、`apps/api/app/schemas/broker.py::BrokerShadowObservationRead.status`、`apps/api/app/schemas/broker.py::BrokerLiveAdmissionRead.status`、`apps/api/app/schemas/broker.py::BrokerOrderEventCreate.broker_status`、`apps/api/app/schemas/broker.py::BrokerOrderEventRead.broker_status`、`apps/api/app/schemas/broker.py::BrokerOrderEventRead.apply_status`、`apps/api/app/schemas/broker.py::BrokerOrderSnapshot.status`、`apps/api/app/schemas/broker.py::ReconciliationIssueRead.status`、`apps/api/app/schemas/broker.py::ReconciliationIssueResolve.status`、`apps/api/app/schemas/broker.py::ReconciliationRunRead.status` | 历史 broker/对账投影；按 P00-G02 处置，不扩展新写路径 |
| `apps/api/app/schemas/broker_fx.py` | `apps/api/app/schemas/broker_fx.py::BrokerFxSubmissionRead.status`、`apps/api/app/schemas/broker_fx.py::BrokerFxSubmissionRead.broker_status`、`apps/api/app/schemas/broker_fx.py::BrokerFxStatusRead.status`、`apps/api/app/schemas/broker_fx.py::BrokerFxStatusRead.broker_status`、`apps/api/app/schemas/broker_fx.py::FxConversionSubmissionRead.reservation_status`、`apps/api/app/schemas/broker_fx.py::FxConversionSubmissionRead.status`、`apps/api/app/schemas/broker_fx.py::FxConversionSubmissionRead.broker_status` | 历史外部提交投影；只读/归档 |
| `apps/api/app/schemas/broker_statement.py` | `apps/api/app/schemas/broker_statement.py::BrokerStatementImportRead.status` | 导入 Task/ProgramRun 投影 |
| `apps/api/app/schemas/corporate_action.py` | `apps/api/app/schemas/corporate_action.py::CorporateActionBrokerSettlementRead.match_status`、`apps/api/app/schemas/corporate_action.py::CorporateActionBrokerSettlementRead.review_status`、`apps/api/app/schemas/corporate_action.py::CorporateActionEntitlementRead.status`、`apps/api/app/schemas/corporate_action.py::InstrumentLifecycleEventApplicationRead.status` | 匹配、确认和业务事实分层显示 |
| `apps/api/app/schemas/dashboard.py` | `apps/api/app/schemas/dashboard.py::DashboardDatasetRead.status`、`apps/api/app/schemas/dashboard.py::DashboardWorkflowStepRead.status` | 只读聚合；必须携带事实链接，不落库 |
| `apps/api/app/schemas/data_platform/__init__.py` | `apps/api/app/schemas/data_platform/__init__.py::DataAssetRead.lifecycle_status`、`apps/api/app/schemas/data_platform/__init__.py::CachedStandardDataRead.cache_status`、`apps/api/app/schemas/data_platform/__init__.py::DataAssetHealthFacetRead.status`、`apps/api/app/schemas/data_platform/__init__.py::DataAssetHealthRead.status`、`apps/api/app/schemas/data_platform/__init__.py::DataContractRead.lifecycle_status`、`apps/api/app/schemas/data_platform/__init__.py::MaterializationDefinitionRead.lifecycle_status`、`apps/api/app/schemas/data_platform/__init__.py::AssetMaterializationRead.status`、`apps/api/app/schemas/data_platform/__init__.py::StreamDefinitionRead.lifecycle_status`、`apps/api/app/schemas/data_platform/__init__.py::SourceConnectorRead.lifecycle_status`、`apps/api/app/schemas/data_platform/__init__.py::DataSourceRead.health_status`、`apps/api/app/schemas/data_platform/__init__.py::DataSourceStreamRead.health_status`、`apps/api/app/schemas/data_platform/__init__.py::SourceHealthCheckRead.status`、`apps/api/app/schemas/data_platform/__init__.py::SourceConnectionTestItemRead.status`、`apps/api/app/schemas/data_platform/__init__.py::AutomationPolicyUpdate.status`、`apps/api/app/schemas/data_platform/__init__.py::AutomationPolicyRead.status`、`apps/api/app/schemas/data_platform/__init__.py::ExecutionAttemptRead.status`、`apps/api/app/schemas/data_platform/__init__.py::DataTaskRunRead.status`、`apps/api/app/schemas/data_platform/__init__.py::RunPartitionRead.status`、`apps/api/app/schemas/data_platform/__init__.py::DataRunRead.status`、`apps/api/app/schemas/data_platform/__init__.py::AssetCheckResultRead.status`、`apps/api/app/schemas/data_platform/__init__.py::QualityIssueRead.status` | 数据对象、Connection、ProgramRun、质量四层；Web presenter 必须按字段名分派 |
| `apps/api/app/schemas/fx_conversion.py` | `apps/api/app/schemas/fx_conversion.py::FxConversionPlanRead.status` | 历史业务计划投影 |
| `apps/api/app/schemas/health.py` | `apps/api/app/schemas/health.py::ComponentHealth.status`、`apps/api/app/schemas/health.py::HealthResponse.status` | 系统健康 read model，由 `HealthStatus` 约束 |
| `apps/api/app/schemas/job.py` | `apps/api/app/schemas/job.py::JobStepRead.status`、`apps/api/app/schemas/job.py::JobRunRead.status` | 当前有效 Job 执行投影；切换后直接由 ProgramRun 替代 |
| `apps/api/app/schemas/market.py` | `apps/api/app/schemas/market.py::InstrumentRead.listing_status`、`apps/api/app/schemas/market.py::InstrumentDataFreshnessRead.status`、`apps/api/app/schemas/market.py::CorporateActionRead.status` | 证券业务事实与数据新鲜度分开 |
| `apps/api/app/schemas/optimization.py` | `apps/api/app/schemas/optimization.py::PortfolioOptimizationRunRead.solver_status`、`apps/api/app/schemas/optimization.py::PortfolioOptimizationRunRead.status`、`apps/api/app/schemas/optimization.py::PortfolioOptimizationRunRead.decision_status` | ProgramRun 与 Decision 分开 |
| `apps/api/app/schemas/order.py` | `apps/api/app/schemas/order.py::OrderPlanRead.status`、`apps/api/app/schemas/order.py::OrderPlanRead.risk_status`、`apps/api/app/schemas/order.py::OrderRead.broker_status`、`apps/api/app/schemas/order.py::OrderRead.status`、`apps/api/app/schemas/order.py::OrderRead.reservation_status` | 历史执行只读投影 |
| `apps/api/app/schemas/policy.py` | `apps/api/app/schemas/policy.py::InvestmentPolicyRead.status`、`apps/api/app/schemas/policy.py::RiskBudgetRead.status` | Portfolio/Risk 业务状态 |
| `apps/api/app/schemas/portfolio.py` | `apps/api/app/schemas/portfolio.py::PortfolioRead.status`、`apps/api/app/schemas/portfolio.py::PositionLotRead.status` | Portfolio 聚合业务状态 |
| `apps/api/app/schemas/rebalance.py` | `apps/api/app/schemas/rebalance.py::TargetPortfolioRead.status`、`apps/api/app/schemas/rebalance.py::RebalanceLegRead.status`、`apps/api/app/schemas/rebalance.py::RebalanceLegRead.recommendation_status`、`apps/api/app/schemas/rebalance.py::RebalanceFxRequirementRead.status`、`apps/api/app/schemas/rebalance.py::RebalanceProposalRead.status` | Portfolio 目标与 Decision 建议分开 |
| `apps/api/app/schemas/research.py` | `apps/api/app/schemas/research.py::ResearchRunRead.status`、`apps/api/app/schemas/research.py::ResearchRunRead.review_status`、`apps/api/app/schemas/research.py::ResearchRunRead.quality_status`、`apps/api/app/schemas/research.py::ResearchRunReviewRequest.review_status`、`apps/api/app/schemas/research.py::FactorModelReleaseRead.status`、`apps/api/app/schemas/research.py::FactorModelReleaseRead.factor_risk_status`、`apps/api/app/schemas/research.py::FactorModelReleaseRead.industry_control_status`、`apps/api/app/schemas/research.py::FactorModelReleaseRead.specific_risk_status`、`apps/api/app/schemas/research.py::ResearchHistoryItemRead.status`、`apps/api/app/schemas/research.py::ResearchHistoryItemRead.review_status`、`apps/api/app/schemas/research.py::ResearchHistoryItemRead.quality_status` | ProgramRun、Confirmation、质量和模型业务状态分别映射 |
| `apps/api/app/schemas/review.py` | `apps/api/app/schemas/review.py::PerformanceDailyRead.status`、`apps/api/app/schemas/review.py::LedgerSnapshotRead.status`、`apps/api/app/schemas/review.py::PerformanceFactorModelRelease.industry_control_status`、`apps/api/app/schemas/review.py::PerformanceFactorDailyPoint.status`、`apps/api/app/schemas/review.py::PerformanceFactorAttribution.status`、`apps/api/app/schemas/review.py::PerformanceXirrAnalysis.status`、`apps/api/app/schemas/review.py::PerformanceBrinsonDailyPoint.status`、`apps/api/app/schemas/review.py::PerformanceBrinsonAttribution.status`、`apps/api/app/schemas/review.py::PerformanceAnalyticsRead.status` | 表现数据可用性/计算结果；不冒充 Review 生命周期 |
| `apps/api/app/schemas/risk.py` | `apps/api/app/schemas/risk.py::RiskCheckResultRead.status`、`apps/api/app/schemas/risk.py::RiskSnapshotRead.status`、`apps/api/app/schemas/risk.py::RiskSnapshotRead.factor_risk_status`、`apps/api/app/schemas/risk.py::RiskSnapshotRead.factor_industry_control_status`、`apps/api/app/schemas/risk.py::RiskSnapshotRead.specific_risk_status` | Risk 业务事实与检查可用性分开 |
| `apps/api/app/schemas/settings.py` | `apps/api/app/schemas/settings.py::SettingsOverviewRead.system_status` | 系统健康只读聚合；通用连接状态等待独立 Connection 契约 |
| `apps/api/app/schemas/task.py` | `apps/api/app/schemas/task.py::TaskRead.status`、`apps/api/app/schemas/task.py::TaskTimelineEventRead.from_status`、`apps/api/app/schemas/task.py::TaskTimelineEventRead.to_status`、`apps/api/app/schemas/task.py::TaskTransitionCommand.target_status` | 目标 Task 状态、连续时间线与转换命令；只接受独立 Task 枚举，不接受 ProgramRun 或旧 Workflow 状态 |
| `apps/api/app/schemas/program_run.py` | `apps/api/app/schemas/program_run.py::ProgramRunRead.status`、`apps/api/app/schemas/program_run.py::ProgramAttemptRead.status` | 目标 ProgramRun 与 attempt 状态只读投影；创建命令不能提交状态，也不接受 Task/业务状态 |
| `apps/api/app/schemas/task_list.py` | `apps/api/app/schemas/task_list.py::TaskListItemRead.task_status`、`apps/api/app/schemas/task_list.py::TaskListItemRead.program_run_status` | T04 统一列表只读分组；两字段必须且只能出现一个，view 不得回写或合并来源状态 |
| `apps/api/app/schemas/task_detail.py` | `apps/api/app/schemas/task_detail.py::TaskDetailRead.task_status`、`apps/api/app/schemas/task_detail.py::TaskDetailProgramRunRead.program_run_status`、`apps/api/app/schemas/task_detail.py::TaskDetailTimelineEventRead.from_status`、`apps/api/app/schemas/task_detail.py::TaskDetailTimelineEventRead.to_status` | T05 Task 根详情投影；Task 当前/时间线状态与 ProgramRun 状态保持独立，证据状态不能回写任何生命周期 |
| `apps/api/app/schemas/task_advanced_detail.py` | `apps/api/app/schemas/task_advanced_detail.py::TaskAdvancedDetailRead.task_status`、`apps/api/app/schemas/task_advanced_detail.py::TaskAdvancedProgramRunRead.program_run_status`、`apps/api/app/schemas/task_advanced_detail.py::TaskAdvancedAttemptRead.status` | T06 独立高级诊断；Task、ProgramRun 与 attempt 状态继续分层，AutomationPlan 引用可读性不属于生命周期状态 |
| `apps/api/app/schemas/strategy.py` | `apps/api/app/schemas/strategy.py::StrategyVersionRead.lifecycle_status`、`apps/api/app/schemas/strategy.py::StrategyVersionRead.health_status`、`apps/api/app/schemas/strategy.py::StrategyVersionRead.promotion_status`、`apps/api/app/schemas/strategy.py::StrategyVersionLifecycleUpdate.target_status`、`apps/api/app/schemas/strategy.py::StrategyHealthCheckRead.status`、`apps/api/app/schemas/strategy.py::StrategyVersionPromotionRead.status`、`apps/api/app/schemas/strategy.py::SignalRead.status`、`apps/api/app/schemas/strategy.py::StrategyRunRead.status` | 对象治理/业务、质量、ProgramRun 分开；promotion 不等于 confirmation |
| `apps/api/app/schemas/system.py` | `apps/api/app/schemas/system.py::SystemComponentStatus.status` | 系统健康 read model |
| `apps/api/app/schemas/trading.py` | `apps/api/app/schemas/trading.py::TradingTimelineItemRead.status`、`apps/api/app/schemas/trading.py::TradingOverviewRead.broker_status` | 历史业务事件/连接状态只读投影 |

## 前端类型与文案映射

`openapi.generated.ts` 是 schema 生成投影，不是前端自有状态源。功能层只能把 API 值映射为 label、tone、分组和恢复入口；`StatusPill` 的 tone 不是领域状态。以下当前 status-bearing 类型/API 文件均纳入门禁：

| 前端入口 | 角色 | 迁移规则 |
| --- | --- | --- |
| `apps/web/src/types/openapi.generated.ts` | OpenAPI 生成类型 | 由 API schema 生成，禁止手工定义新正式值 |
| `apps/web/src/types/backtest.ts`、`apps/web/src/types/job.ts`、`apps/web/src/types/research.ts`、`apps/web/src/types/strategy.ts` | Quant/运行类型 | 映射 ProgramRun、业务对象和质量层，不能以 `status: string` 合并 |
| `apps/web/src/types/broker.ts`、`apps/web/src/types/broker-statement.ts`、`apps/web/src/types/fx-conversion.ts`、`apps/web/src/types/order.ts`、`apps/web/src/types/trading.ts` | 历史外部执行类型 | 保持只读兼容，禁止扩展自动执行状态 |
| `apps/web/src/types/corporate-action.ts`、`apps/web/src/types/market.ts`、`apps/web/src/types/portfolio.ts`、`apps/web/src/types/rebalance.ts`、`apps/web/src/types/optimization.ts`、`apps/web/src/types/risk.ts`、`apps/web/src/types/review.ts` | 业务与质量投影 | 按字段 owner 映射；同名值使用不同 label/recovery |
| `apps/web/src/types/dashboard.ts` | 工作台分组投影 | dashboard 分组不是正式状态；不得由分组值推断 Task/ProgramRun 状态 |
| `apps/web/src/types/health.ts`、`apps/web/src/types/system.ts`、`apps/web/src/types/settings.ts` | Connection/系统健康 | 大小写规范化只发生在 presenter，保留原 API 值用于诊断 |
| `apps/web/src/lib/api/core.ts` | HTTP transport | HTTP `response.status` 是协议元数据，不得进入领域状态目录 |
| `apps/web/src/lib/api/corporate-actions.ts`、`apps/web/src/lib/api/data-platform.ts`、`apps/web/src/lib/api/research.ts` | API filter/command | 只能发送对应 schema 接受的值；不得拼接未知字符串 |

## 同名不同义冲突

| 字面值 | 当前含义 | 必须保留的区分 | 处置 |
| --- | --- | --- | --- |
| `open` | Task 可开始、质量问题未解决、quota circuit 拒绝流量 | 工作事项 / 问题处置 / 连接能力 | API 使用字段名和 schema 类型区分；UI 文案分别为“待处理”“未解决”“熔断” |
| `pending` | 等待调度、等待确认、outbox 待发布、外部提交待处理 | ProgramRun / Confirmation / 基础设施 / 历史外部业务 | 禁止单独用 `pending` 推断恢复动作 |
| `running` | ProgramRun、数据步骤、扫描或业务计算进行中 | run 与 step 的粒度 | 统一五态只作为 read projection，保留 domain phase |
| `failed` | 程序失败、质量不通过、连接探测失败、结果写入失败 | 执行 / 质量 / 健康 / artifact | 分别提供 retry、修复数据、修复连接、重写产物动作 |
| `approved` | 对象治理批准、人工确认通过、研究评审通过 | Object / Confirmation / 业务评审 | Confirmation 只发命令请求 owner 转换，不直接双写 |
| `blocked` | Task 阻塞、数据质量门禁、适用性阻断、连接不可用 | 人工推进 / 数据 / 决策结果 / 健康 | 必须携带 `reason_code`、owner 和恢复动作 |
| `completed/complete/committed/published/succeeded/passed` | 工作完成、数据完整、写入提交、事件发布、程序成功、质量通过 | Task / 结果 / storage / delivery / ProgramRun / quality | 不做字符串同义归一；只按目标层映射 |
| `active/enabled/healthy/ready/ok` | 业务生命周期、开关、健康、可执行、系统汇总 | business / policy / health / readiness / projection | UI 可以同色但不能互相驱动转换 |

## 迁移与新增约束

1. 新增状态前，先在本目录选择 Layer；没有合适 Layer 时新增对象特定业务状态并说明 owner，不得复用最相近字符串。
2. 新增 Python Enum、Pydantic 状态 `Literal`、ORM/schema `status/*_status` 字段或 Web status-bearing 类型文件时，同一变更必须更新本目录。
3. 历史裸字符串迁移必须先统计真实值和未知值；未知值保留 `legacy_raw_status`/迁移异常，不映射成看似成功的目标状态。
4. 数据库迁移采用“停旧写 -> dry-run -> 回填可证明记录 -> 逐行核验 -> 原子切读写 -> 删除”，禁止双写和无证据覆盖；证据不足的记录失败关闭。
5. 前端未知值显示“未知状态（原值）”和诊断入口，不能默认套用 success/error tone。
6. 自动校验命令：`python3 scripts/verify_wealth_os_state_semantics.py`；统一入口：`./scripts/wealth-os test verify`。
