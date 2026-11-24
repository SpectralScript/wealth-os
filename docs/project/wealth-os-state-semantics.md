# WealthOS 状态语义目录与枚举冲突矩阵

类型：状态契约与迁移台账
状态：维护中
最后核验：2026-08-20
计划引用更新：2026-09-12
本文定义 WealthOS 的状态分层，并把数据库字符串字段、Python `Enum/StrEnum`、Pydantic `Literal` 和前端类型/文案映射接到同一目录。目标语义来自[领域模型](../overview/domain-model.md)和[投资工作流](../overview/investment-workflow.md)，当前事实范围来自[实现映射](wealth-os-implementation-map.md)，状态恢复入口的 URL 迁移见[URL 迁移清单](wealth-os-url-migration-inventory.md)。

本目录只建立契约、冲突处置和自动门禁，不批量修改现有 enum/string、不迁移数据库，也不为缺少证据的历史记录推断状态。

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
| STATE-LAYER-TASK | 用户理解和推进的工作事项 | `OPEN / IN_REVIEW / WAITING_HUMAN / BLOCKED / COMPLETED / CANCELLED` | `OPEN -> IN_REVIEW/WAITING_HUMAN/BLOCKED/COMPLETED/CANCELLED`；`IN_REVIEW -> OPEN/WAITING_HUMAN/BLOCKED/COMPLETED/CANCELLED`；`WAITING_HUMAN/BLOCKED -> OPEN/CANCELLED` | `COMPLETED`、`CANCELLED` | 新建后继 Task，或对非终态 Task 执行明确的 resume/unblock | Task domain command；应用入口按[开发计划](wealth-os-development-plan.md)在对应轮次实现 | 只通过离线快照迁移 Workflow 状态；旧 data Task 已随 M6.18C 退役 | `running/succeeded/failed` 是程序语义，迁入 Task 会丢失人工等待含义 |
| STATE-LAYER-PROGRAM-RUN | 可取消、失败、重试的程序执行 | `QUEUED / RUNNING / SUCCEEDED / FAILED / CANCELLED` | `QUEUED -> RUNNING/FAILED/CANCELLED`；`RUNNING -> SUCCEEDED/FAILED/CANCELLED` | `SUCCEEDED`、`FAILED`、`CANCELLED` | 活动 run 追加新 Attempt；终态创建引用原 run 的新 ProgramRun，不回拨终态 | ProgramRun domain command；应用入口按[开发计划](wealth-os-development-plan.md)在对应轮次实现 | 已建立独立纯领域契约；`JobStatus` 只作迁移输入，旧 DataRun 已随 M6.18C 退役 | 抹平 timeout、lease、publish 等细节会损失诊断，必须保留领域子状态 |
| STATE-LAYER-BUSINESS | Portfolio、Decision、Research、Quant、Risk 等正式业务事实 | 不设通用枚举；每个聚合单独定义，例如 Decision 可有 `DRAFT/APPROVED/REJECTED/DEFERRED/WITHDRAWN` | 只能由所属聚合状态机声明；跨 owner 事件只能请求转换 | 由聚合定义，已确认历史优先不可变 | 新版本、冲销、撤回、纠错命令或显式 reopen；动作必须写审计 | [事实所有权矩阵](wealth-os-fact-ownership.md)中的唯一 owner | 当前大量 ORM `status: String` 属于本层且取值散落 | 建一个“万能 status enum”会把批准、执行、可用性和业务结果混为一谈 |
| STATE-LAYER-CONFIRMATION | 一次明确问题的人工确认请求 | `PENDING / APPROVED / REJECTED / REVISION_REQUIRED / EXPIRED / CANCELLED` | 仅 `PENDING -> APPROVED/REJECTED/REVISION_REQUIRED/EXPIRED/CANCELLED` | 除 `PENDING` 外均为终态 | 创建新确认请求；`REVISION_REQUIRED` 产生修订 Task，不回写原请求 | Confirmation application command | WorkflowApproval 只作离线迁移来源；研究 `review_status` 需拆分业务评审与请求事实 | 同一个 `approved` 同时写确认和业务对象会绕过业务 owner |
| STATE-LAYER-CONNECTION | 外部工具/数据源连接生命周期与当前健康 | 生命周期 `ACTIVE / PAUSED / RETIRED`；健康 `UNKNOWN / HEALTHY / DEGRADED / UNAVAILABLE` | 生命周期 `ACTIVE <-> PAUSED`、`ACTIVE/PAUSED -> RETIRED`；健康由每次检查覆盖，不作审批状态机 | 生命周期 `RETIRED`；健康无终态 | resume、重新授权、修复配置、重新检查或创建替代 Connection | Connection application command；健康检查只写观测 | SourceControl 配置与健康投影保持独立；broker `connected` 仅属历史连接 | 把 `failed`、`blocked` 或 HTTP 状态当连接生命周期会导致错误恢复动作 |
| STATE-LAYER-DATA-QUALITY | 不可变质量检查结果与问题处置 | 结果 `UNKNOWN / PASSED / WARNING / FAILED / SKIPPED`；问题 `OPEN / ACKNOWLEDGED / RESOLVED / WAIVED` | 结果不可变；问题 `OPEN -> ACKNOWLEDGED/RESOLVED/WAIVED`，`ACKNOWLEDGED -> RESOLVED/WAIVED` | 每次结果均不可变；问题 `RESOLVED/WAIVED` | 新检查产生新结果；已解决问题复发时创建或关联新问题 | 数据质量 command | WealthQuant 提供量化数据质量结果；WealthOS 只保留业务限制结果和稳定引用 | 把 `failed` 同时解释为程序崩溃和质量不通过会给出错误重试动作 |

目标枚举是后续领域契约的基线，不授权批量替换当前值。Task 与 ProgramRun 已有纯领域契约；S04 将 ProgramRun 五态及 attempt 原子持久化并使用 CAS。`QUEUED` 表示已登记等待执行，派发事实另以 `dispatch_status` 表示，不新增第六态。旧状态只能通过一次性迁移映射，不能让迁移输入反向扩张新枚举。

## 当前生命周期、结果与健康枚举

“转换来源”为“无”表示当前值是不可变结果/观测或源码没有状态机，不能由调用方猜转换。“目标映射”是迁移方向，不是当前 API 已实现保证。

| ID | 当前源码枚举与值 | 所属层 | 当前转换来源 | 当前终态/稳定值 | 恢复动作 | 目标映射 | 迁移风险 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| ST-CUR-026 | `apps/api/app/jobs/types.py::JobStatus`：`queued/running/succeeded/failed/cancelled/timed_out` | STATE-LAYER-PROGRAM-RUN | job service/worker | `succeeded/failed/cancelled/timed_out` | 新 JobRun/attempt | ProgramRun 五态；timed_out 映射 failed reason | 历史 JobRun 缺输入快照时不得伪造证据 |
| ST-CUR-027 | `apps/api/app/schemas/health.py::HealthStatus`：`OK/DEGRADED/FAILED` | STATE-LAYER-CONNECTION | 只读聚合 | 无终态 | 修复组件后重新探测 | 系统健康 read model，不作为 Connection 事实 | 大写值与 Web 小写状态并存 |
| ST-CUR-028 | `apps/api/app/domain/task.py::TaskStatus`：`OPEN/IN_REVIEW/WAITING_HUMAN/BLOCKED/COMPLETED/CANCELLED` | STATE-LAYER-TASK | `TASK_TRANSITIONS` 与 immutable domain command | `COMPLETED/CANCELLED` | 非终态 resume/unblock 回到 `OPEN`；终态创建 `FOLLOWS` 后继 Task | 目标 Task 状态，不接受 ProgramRun 状态 | 旧 Workflow/data Task 只通过离线迁移映射，不提供运行时兼容 |
| ST-CUR-029 | `apps/api/app/domain/program_run.py::ProgramRunStatus`：`QUEUED/RUNNING/SUCCEEDED/FAILED/CANCELLED` | STATE-LAYER-PROGRAM-RUN | `PROGRAM_RUN_TRANSITIONS` 与 immutable domain command | `SUCCEEDED/FAILED/CANCELLED` | 活动 run 追加 attempt；终态创建带 `retry_of_run_id` 的新 ProgramRun | 目标 ProgramRun 五态，不拥有业务结果 | 旧 run 细状态必须显式投影，不能扩张目标枚举 |
| ST-CUR-030 | `apps/api/app/domain/program_run.py::ProgramAttemptStatus`：`QUEUED/RUNNING/SUCCEEDED/FAILED/CANCELLED` | STATE-LAYER-PROGRAM-RUN | ProgramRun attempt commands | `SUCCEEDED/FAILED/CANCELLED` | retryable failure 在预算内追加连续编号 attempt | ProgramRun 内部 attempt 生命周期 | attempt 成功不能单独推断整个 ProgramRun 或业务成功 |

## 当前 API `Literal` 状态

| ID | API 符号与值 | 所属层 | 允许转换/来源 | 终态与恢复 | 目标处置 | 风险 |
| --- | --- | --- | --- | --- | --- | --- |
| ST-LIT-006 | `apps/api/app/schemas/dashboard.py::DashboardWorkflowStatus`：`completed/action/waiting/blocked` | STATE-LAYER-TASK | 只读投影 | 不适用；跳转事实详情恢复 | 改为 Task 分组 view，不落库 | `action` 是 UI 分组而非正式状态 |
| ST-LIT-007 | `apps/api/app/schemas/system.py::SystemStatusCode`：`ok/warning/failed/unknown` | STATE-LAYER-CONNECTION | 只读聚合 | 无终态；重新探测 | 保持系统健康 read model | 与 `HealthStatus` 大小写和值不同但语义近似 |

## 非状态 Enum 边界

下列 15 个枚举是格式、类型、策略、严重度、事件、证据结果或错误分类，不具有生命周期转换、终态或恢复动作。它们保留当前枚举，不得因为值中出现 `running`、`failed`、`rejected` 等词就并入通用状态。

| 当前源码符号 | 语义分类 | 状态处置 |
| --- | --- | --- |
| `apps/api/app/application/quant_gateway.py::QuantOptimizationEngine` | 量化优化引擎选择 | 非状态；作为单次计算的显式执行策略，不表示运行、求解或业务采用状态 |
| `apps/api/app/application/quant_authority.py::QuantCapability` | WealthOS 可消费的 WealthQuant 公共能力标识 | 非状态；M6.17 后后端恒为 WealthQuant，不再存在路由模式或 shadow 生命周期 |
| `apps/api/app/application/quant_purpose.py::QuantPurpose` | WealthOS 调用 WealthQuant 时的平台业务用途标签 | 非状态；用于权限、审计和 Gateway 调用上下文，不表示量化运行或业务对象生命周期 |
| `apps/api/app/domain/task.py::TaskPriority`、`apps/api/app/domain/task.py::TaskTriggerType`、`apps/api/app/domain/task.py::WaitingReasonKind`、`apps/api/app/domain/task.py::TaskActionKind`、`apps/api/app/domain/task.py::TaskPermission`、`apps/api/app/domain/task.py::TaskRelationType`、`apps/api/app/domain/task.py::TaskTimelineEventType` | Task 优先级、来源、原因、动作、权限、关系和事件分类 | 非状态；作为 Task 状态机的不可变上下文，不得独立驱动生命周期 |
| `apps/api/app/domain/program_run.py::RunnerType`、`apps/api/app/domain/program_run.py::LogLevel`、`apps/api/app/domain/program_run.py::FindingSeverity`、`apps/api/app/domain/program_run.py::FailureCategory` | runner、日志、finding 严重度与失败类别 | 非状态；作为 ProgramRun 证据分类，不能驱动业务对象或 Task 生命周期 |
| `apps/api/app/jobs/types.py::JobType` | 作业类型 | 非状态；保持枚举 |

## 数据库通用 `status` 字段登记

当前 ORM 状态字段逐项登记如下。S04 的 ProgramRunRecord 使用五态检查约束，其余既有字段主要为 String 或整数传输元数据。下表逐项登记语义；具体合法值暂由现有 application/service 负责，后续迁移必须先固化领域枚举再改数据库。

| 当前文件 | 字段 | 语义层 | 权威来源与处置 |
| --- | --- | --- | --- |
| `apps/api/app/models/broker.py` | `apps/api/app/models/broker.py::BrokerConnection.status`、`apps/api/app/models/broker.py::BrokerCredential.status`、`apps/api/app/models/broker.py::BrokerAccountBinding.status`、`apps/api/app/models/broker.py::BrokerShadowObservation.status`、`apps/api/app/models/broker.py::BrokerLiveAdmission.status`、`apps/api/app/models/broker.py::BrokerOrderEvent.broker_status`、`apps/api/app/models/broker.py::BrokerOrderEvent.apply_status`、`apps/api/app/models/broker.py::ReconciliationRun.status`、`apps/api/app/models/broker.py::ReconciliationIssue.status` | 连接、运行、业务与历史外部事实混合 | 历史 broker 语义按当前处置清单分类；禁止统一映射或用于新 Connection |
| `apps/api/app/models/broker_statement.py` | `apps/api/app/models/broker_statement.py::BrokerStatementImport.status` | STATE-LAYER-PROGRAM-RUN | 导入业务批次状态映射 Task/ProgramRun，导入事实另存 |
| `apps/api/app/models/external_fact.py` | `apps/api/app/models/external_fact.py::ExternalFactImport.status` | STATE-LAYER-BUSINESS | review / blocked 可重核，confirmed 只通过追加冲销进入 reversed；保留原始账单和回执 |
| `apps/api/app/models/corporate_action.py` | `apps/api/app/models/corporate_action.py::InstrumentLifecycleEventApplication.status`、`apps/api/app/models/corporate_action.py::CorporateActionEntitlement.status`、`apps/api/app/models/corporate_action.py::CorporateActionBrokerSettlement.match_status`、`apps/api/app/models/corporate_action.py::CorporateActionBrokerSettlement.review_status` | STATE-LAYER-BUSINESS / CONFIRMATION | 组合 owner 管应用/权益；匹配和评审拆为候选结果与确认请求 |
| `apps/api/app/models/fx_conversion.py` | `apps/api/app/models/fx_conversion.py::FxConversionPlan.status`、`apps/api/app/models/fx_conversion.py::FxConversionSubmission.reservation_status`、`apps/api/app/models/fx_conversion.py::FxConversionSubmission.status`、`apps/api/app/models/fx_conversion.py::FxConversionSubmission.broker_status` | STATE-LAYER-BUSINESS / 历史外部状态 | 计划迁 Decision；提交/券商值只读归档，不进入目标执行路径 |
| `apps/api/app/models/program_run.py` | `apps/api/app/models/program_run.py::ProgramRunRecord.status` | STATE-LAYER-PROGRAM-RUN | S04 复用领域五态，聚合与索引同事务更新 |
| `apps/api/app/models/strategy_model_decision.py` | `apps/api/app/models/strategy_model_decision.py::StrategyModelDecision.status` | STATE-LAYER-BUSINESS | P05-S05 人工模型决定，状态为 active、paused 或 retired。WealthQuant 技术验证状态独立回读。 |
| `apps/api/app/models/investment_decision.py` | `Decision.outcome`、`Decision.lifecycle` | STATE-LAYER-BUSINESS | 人工选择接受、拒绝或推迟。当前版本可撤回或被新决定取代，原证据和理由保留。 |
| `apps/api/app/models/decision_outcome.py` | `apps/api/app/models/decision_outcome.py::DecisionOutcome.status`、`DecisionOutcome.superseded_at` | STATE-LAYER-BUSINESS | 核验结论为全部完成、部分完成、未执行或存在偏差。追加复核保留原结论与外部事实，来源冲销单独提示。 |
| `apps/api/app/models/job.py` | `apps/api/app/models/job.py::JobRun.status`、`apps/api/app/models/job.py::JobStep.status` | STATE-LAYER-PROGRAM-RUN | `JobStatus`/worker 是当前权威；映射 ProgramRun/RunStep |
| `apps/api/app/models/ledger.py` | `apps/api/app/models/ledger.py::PortfolioLedgerSnapshot.status`、`apps/api/app/models/ledger.py::PositionLotLedgerSnapshot.status` | STATE-LAYER-BUSINESS | 快照生成/可用性状态，不能代表 Portfolio 生命周期 |
| `apps/api/app/models/market.py` | `apps/api/app/models/market.py::Instrument.listing_status`、`apps/api/app/models/market.py::CorporateAction.status`、`apps/api/app/models/market.py::InstrumentTradingStatus.status` | STATE-LAYER-BUSINESS | 数据 owner 的证券/市场事实；不映射对象治理批准 |
| `apps/api/app/models/order.py` | `apps/api/app/models/order.py::OrderPlan.status`、`apps/api/app/models/order.py::OrderPlan.risk_status`、`apps/api/app/models/order.py::Order.broker_status`、`apps/api/app/models/order.py::Order.status`、`apps/api/app/models/order.py::Order.reservation_status` | 历史 BUSINESS / 外部状态 | 按历史执行清单迁移或归档；不得用作目标自动交易状态机 |
| `apps/api/app/models/policy.py` | `apps/api/app/models/policy.py::InvestmentPolicy.status`、`apps/api/app/models/policy.py::RiskBudget.status` | STATE-LAYER-BUSINESS | policy/budget 由所属 owner 定义；技术风险计算状态由 WealthQuant 持有 |
| `apps/api/app/models/portfolio.py` | `apps/api/app/models/portfolio.py::Portfolio.status`、`apps/api/app/models/portfolio.py::PositionLot.status`、`apps/api/app/models/portfolio.py::RiskRule.status`、`apps/api/app/models/portfolio.py::RiskCheckResult.status` | STATE-LAYER-BUSINESS / DATA-QUALITY | Portfolio/Lot 与 Risk 分 owner；检查结果不可变 |
| `apps/api/app/models/rebalance.py` | `apps/api/app/models/rebalance.py::TargetPortfolio.status`、`apps/api/app/models/rebalance.py::RebalanceProposal.status`、`apps/api/app/models/rebalance.py::RebalanceLeg.status`、`apps/api/app/models/rebalance.py::RebalanceLeg.recommendation_status`、`apps/api/app/models/rebalance.py::RebalanceFxRequirement.status` | STATE-LAYER-BUSINESS | 目标配置归 Portfolio，建议/处置归 Decision；不与确认状态合并 |
| `apps/api/app/models/review.py` | `apps/api/app/models/review.py::DrawdownReview.status`、`apps/api/app/models/review.py::PerformanceDaily.status` | STATE-LAYER-BUSINESS | Review 与表现快照分别由 Review/Portfolio owner 定义 |
| `apps/api/app/models/source_control.py` | `apps/api/app/models/source_control.py::SourceControlConnection.health_status`、`apps/api/app/models/source_control.py::SourceControlHealthObservation.status` | STATE-LAYER-CONNECTION | Connection 的最新健康投影与单次 WealthQuant 探测观察；不得写回来源数据质量或 Snapshot disposition |
| `apps/api/app/models/workflow.py` | `apps/api/app/models/workflow.py::WorkflowRun.object_status`、`apps/api/app/models/workflow.py::WorkflowRun.status`、`apps/api/app/models/workflow.py::WorkflowRun.result_object_status`、`apps/api/app/models/workflow.py::WorkflowRun.result_write_status`、`apps/api/app/models/workflow.py::WorkflowTask.status` | OBJECT / TASK / PROGRAM-RUN 混合 | 只读迁移来源；无 API/schema/service，完成一次性映射后删除 |

## API schema 状态投影登记

以下 Pydantic 字段是数据库/领域状态的输入或投影。裸 `str` 只表示当前 schema 未收紧，不能视为开放扩展点。

| Schema 文件 | 字段 | 来源与前端映射规则 |
| --- | --- | --- |
| `apps/api/app/schemas/broker.py` | `apps/api/app/schemas/broker.py::BrokerConnectionRead.status`、`apps/api/app/schemas/broker.py::BrokerCredentialRead.status`、`apps/api/app/schemas/broker.py::BrokerAccountBindingCreate.status`、`apps/api/app/schemas/broker.py::BrokerAccountBindingUpdate.status`、`apps/api/app/schemas/broker.py::BrokerAccountBindingRead.status`、`apps/api/app/schemas/broker.py::BrokerShadowObservationRead.status`、`apps/api/app/schemas/broker.py::BrokerLiveAdmissionRead.status`、`apps/api/app/schemas/broker.py::BrokerOrderEventCreate.broker_status`、`apps/api/app/schemas/broker.py::BrokerOrderEventRead.broker_status`、`apps/api/app/schemas/broker.py::BrokerOrderEventRead.apply_status`、`apps/api/app/schemas/broker.py::BrokerOrderSnapshot.status`、`apps/api/app/schemas/broker.py::ReconciliationIssueRead.status`、`apps/api/app/schemas/broker.py::ReconciliationIssueResolve.status`、`apps/api/app/schemas/broker.py::ReconciliationRunRead.status` | 历史 broker/对账投影；按当前处置清单管理，不扩展新写路径 |
| `apps/api/app/schemas/broker_fx.py` | `apps/api/app/schemas/broker_fx.py::BrokerFxSubmissionRead.status`、`apps/api/app/schemas/broker_fx.py::BrokerFxSubmissionRead.broker_status`、`apps/api/app/schemas/broker_fx.py::BrokerFxStatusRead.status`、`apps/api/app/schemas/broker_fx.py::BrokerFxStatusRead.broker_status`、`apps/api/app/schemas/broker_fx.py::FxConversionSubmissionRead.reservation_status`、`apps/api/app/schemas/broker_fx.py::FxConversionSubmissionRead.status`、`apps/api/app/schemas/broker_fx.py::FxConversionSubmissionRead.broker_status` | 历史外部提交投影；只读/归档 |
| `apps/api/app/schemas/broker_statement.py` | `apps/api/app/schemas/broker_statement.py::BrokerStatementImportRead.status` | 导入 Task/ProgramRun 投影 |
| `apps/api/app/schemas/corporate_action.py` | `apps/api/app/schemas/corporate_action.py::CorporateActionBrokerSettlementRead.match_status`、`apps/api/app/schemas/corporate_action.py::CorporateActionBrokerSettlementRead.review_status`、`apps/api/app/schemas/corporate_action.py::CorporateActionEntitlementRead.status`、`apps/api/app/schemas/corporate_action.py::InstrumentLifecycleEventApplicationRead.status` | 匹配、确认和业务事实分层显示 |
| `apps/api/app/schemas/dashboard.py` | `apps/api/app/schemas/dashboard.py::DashboardDatasetRead.status`、`apps/api/app/schemas/dashboard.py::DashboardWorkflowStepRead.status` | 只读聚合；必须携带事实链接，不落库 |
| `apps/api/app/schemas/data_platform/__init__.py` | `apps/api/app/schemas/data_platform/__init__.py::DataAssetRead.lifecycle_status`、`apps/api/app/schemas/data_platform/__init__.py::StandardDataRead.materialization_status`、`apps/api/app/schemas/data_platform/__init__.py::DataAssetHealthFacetRead.status`、`apps/api/app/schemas/data_platform/__init__.py::DataAssetHealthRead.status`、`apps/api/app/schemas/data_platform/__init__.py::DataContractRead.lifecycle_status`、`apps/api/app/schemas/data_platform/__init__.py::MaterializationDefinitionRead.lifecycle_status`、`apps/api/app/schemas/data_platform/__init__.py::AssetMaterializationRead.status`、`apps/api/app/schemas/data_platform/__init__.py::StreamDefinitionRead.lifecycle_status`、`apps/api/app/schemas/data_platform/__init__.py::SourceConnectorRead.lifecycle_status`、`apps/api/app/schemas/data_platform/__init__.py::DataSourceRead.health_status`、`apps/api/app/schemas/data_platform/__init__.py::SourceAvailabilityRead.health_status`、`apps/api/app/schemas/data_platform/__init__.py::DataSourceStreamRead.health_status`、`apps/api/app/schemas/data_platform/__init__.py::SourceHealthCheckRead.status`、`apps/api/app/schemas/data_platform/__init__.py::SourceConnectionTestItemRead.status`、`apps/api/app/schemas/data_platform/__init__.py::QualityIssueRead.status` | 数据对象、来源连接与质量状态；Web presenter 必须按字段名分派 |
| `apps/api/app/schemas/fx_conversion.py` | `apps/api/app/schemas/fx_conversion.py::FxConversionPlanRead.status` | 历史业务计划投影 |
| `apps/api/app/schemas/health.py` | `apps/api/app/schemas/health.py::ComponentHealth.status`、`apps/api/app/schemas/health.py::HealthResponse.status` | 系统健康 read model，由 `HealthStatus` 约束 |
| `apps/api/app/schemas/job.py` | `apps/api/app/schemas/job.py::JobStepRead.status`、`apps/api/app/schemas/job.py::JobRunRead.status` | 当前有效 Job 执行投影；切换后直接由 ProgramRun 替代 |
| `apps/api/app/schemas/market.py` | `apps/api/app/schemas/market.py::InstrumentRead.listing_status`、`apps/api/app/schemas/market.py::InstrumentDataFreshnessRead.status`、`apps/api/app/schemas/market.py::CorporateActionRead.status` | 证券业务事实与数据新鲜度分开 |
| `apps/api/app/schemas/quant_runtime.py` | `apps/api/app/schemas/quant_runtime.py::QuantDataSnapshotRead.quality_status`、`apps/api/app/schemas/quant_runtime.py::QuantResearchRunRead.status`、`apps/api/app/schemas/quant_runtime.py::QuantModelRegistrationRead.status`、`apps/api/app/schemas/quant_runtime.py::QuantModelRegistrationRead.validation_status` | 数据质量、ResearchRun 与 Model Registration 状态来自 WealthQuant；模型 transition 只写 WQ append-only 事件链，`approved` 必须携带人工批准上下文，validation 通过不能自动批准平台业务对象 |
| `apps/api/app/schemas/order.py` | `apps/api/app/schemas/order.py::OrderPlanRead.status`、`apps/api/app/schemas/order.py::OrderPlanRead.risk_status`、`apps/api/app/schemas/order.py::OrderRead.broker_status`、`apps/api/app/schemas/order.py::OrderRead.status`、`apps/api/app/schemas/order.py::OrderRead.reservation_status` | 历史执行只读投影 |
| `apps/api/app/schemas/policy.py` | `apps/api/app/schemas/policy.py::InvestmentPolicyRead.status`、`apps/api/app/schemas/policy.py::RiskBudgetRead.status` | Portfolio/Risk 业务状态 |
| `apps/api/app/schemas/portfolio.py` | `apps/api/app/schemas/portfolio.py::PortfolioRead.status`、`apps/api/app/schemas/portfolio.py::PositionLotRead.status` | Portfolio 聚合业务状态 |
| `apps/api/app/schemas/rebalance.py` | `apps/api/app/schemas/rebalance.py::TargetPortfolioRead.status`、`apps/api/app/schemas/rebalance.py::RebalanceLegRead.status`、`apps/api/app/schemas/rebalance.py::RebalanceLegRead.recommendation_status`、`apps/api/app/schemas/rebalance.py::RebalanceFxRequirementRead.status`、`apps/api/app/schemas/rebalance.py::RebalanceProposalRead.status` | Portfolio 目标与 Decision 建议分开 |
| `apps/api/app/schemas/review.py` | `apps/api/app/schemas/review.py::PerformanceDailyRead.status`、`apps/api/app/schemas/review.py::LedgerSnapshotRead.status`、`apps/api/app/schemas/review.py::PerformanceFactorModelRelease.industry_control_status`、`apps/api/app/schemas/review.py::PerformanceFactorDailyPoint.status`、`apps/api/app/schemas/review.py::PerformanceFactorAttribution.status`、`apps/api/app/schemas/review.py::PerformanceXirrAnalysis.status`、`apps/api/app/schemas/review.py::PerformanceBrinsonDailyPoint.status`、`apps/api/app/schemas/review.py::PerformanceBrinsonAttribution.status`、`apps/api/app/schemas/review.py::PerformanceAnalyticsRead.status` | 表现数据可用性/计算结果；不冒充 Review 生命周期 |
| `apps/api/app/schemas/risk.py` | `apps/api/app/schemas/risk.py::RiskCheckResultRead.status` | Risk 业务限制结果；技术快照状态从 WealthQuant 引用读取 |
| `apps/api/app/schemas/settings.py` | `apps/api/app/schemas/settings.py::SettingsOverviewRead.system_status` | 系统健康只读聚合；通用连接状态等待独立 Connection 契约 |
| `apps/api/app/schemas/task.py` | `apps/api/app/schemas/task.py::TaskRead.status`、`apps/api/app/schemas/task.py::TaskTimelineEventRead.from_status`、`apps/api/app/schemas/task.py::TaskTimelineEventRead.to_status`、`apps/api/app/schemas/task.py::TaskTransitionCommand.target_status` | 目标 Task 状态、连续时间线与转换命令；只接受独立 Task 枚举，不接受 ProgramRun 或旧 Workflow 状态 |
| `apps/api/app/schemas/risk_execution.py` | `apps/api/app/schemas/risk_execution.py::RiskExecutionRead.dispatch_status` | S05 使用 not_dispatched/pending/published 表示派发事实，不扩张 ProgramRun 五态 |
| `apps/api/app/schemas/run_console.py` | `apps/api/app/schemas/run_console.py::RunConsoleSummary.status`、`apps/api/app/schemas/run_console.py::RunConsoleAttempt.status` | 本人控制台只读投影；phase 由五态、取消请求和当前 attempt 推导，等待重试不是新生命周期状态 |
| `apps/api/app/domain/strategy_comparison.py` | `apps/api/app/domain/strategy_comparison.py::StrategyComparisonRead.benchmark_status` | 策略比较的基准证据可用性，两个固定回测均未绑定基准 |
| `apps/api/app/schemas/program_run.py` | `apps/api/app/schemas/program_run.py::ProgramRunRead.status`、`apps/api/app/schemas/program_run.py::ProgramAttemptRead.status` | 目标 ProgramRun 与 attempt 状态只读投影；创建命令不能提交状态，也不接受 Task/业务状态 |
| `apps/api/app/schemas/task_list.py` | `apps/api/app/schemas/task_list.py::TaskListItemRead.task_status`、`apps/api/app/schemas/task_list.py::TaskListItemRead.program_run_status` | 统一列表只读分组；两字段必须且只能出现一个，view 不得回写或合并来源状态 |
| `apps/api/app/schemas/task_detail.py` | `apps/api/app/schemas/task_detail.py::TaskDetailRead.task_status`、`apps/api/app/schemas/task_detail.py::TaskDetailProgramRunRead.program_run_status`、`apps/api/app/schemas/task_detail.py::TaskDetailTimelineEventRead.from_status`、`apps/api/app/schemas/task_detail.py::TaskDetailTimelineEventRead.to_status` | Task 根详情投影；Task 当前/时间线状态与 ProgramRun 状态保持独立，证据状态不能回写任何生命周期 |
| `apps/api/app/schemas/task_advanced_detail.py` | `apps/api/app/schemas/task_advanced_detail.py::TaskAdvancedDetailRead.task_status`、`apps/api/app/schemas/task_advanced_detail.py::TaskAdvancedProgramRunRead.program_run_status`、`apps/api/app/schemas/task_advanced_detail.py::TaskAdvancedAttemptRead.status` | 独立高级诊断；Task、ProgramRun 与 attempt 状态继续分层，AutomationPlan 引用可读性不属于生命周期状态 |
| `apps/api/app/schemas/system.py` | `apps/api/app/schemas/system.py::SystemComponentStatus.status` | 系统健康 read model |
| `apps/api/app/schemas/trading.py` | `apps/api/app/schemas/trading.py::TradingTimelineItemRead.status`、`apps/api/app/schemas/trading.py::TradingOverviewRead.broker_status` | 历史业务事件/连接状态只读投影 |

## 前端类型与文案映射

`openapi.generated.ts` 是 schema 生成投影，不是前端自有状态源。功能层只能把 API 值映射为 label、tone、分组和恢复入口；`StatusPill` 的 tone 不是领域状态。以下当前 status-bearing 类型/API 文件均纳入门禁：

| 前端入口 | 角色 | 迁移规则 |
| --- | --- | --- |
| `apps/web/src/lib/api/program-runs.ts` | 本人运行 API 与生成控制台类型 | 只消费五态及宿主 phase 投影，中文文案不回写生命周期 |
| `apps/web/src/types/openapi.generated.ts` | OpenAPI 生成类型 | 由 API schema 生成，禁止手工定义新正式值 |
| `apps/web/src/types/job.ts` | 平台运行类型 | 映射 ProgramRun 和任务执行层，不能以 `status: string` 合并；旧 Strategy/Backtest 状态类型已由 M6.16 删除 |
| `apps/web/src/types/broker.ts`、`apps/web/src/types/broker-statement.ts`、`apps/web/src/types/fx-conversion.ts`、`apps/web/src/types/order.ts`、`apps/web/src/types/trading.ts` | 历史外部执行类型 | 保持只读兼容，禁止扩展自动执行状态 |
| `apps/web/src/types/corporate-action.ts`、`apps/web/src/types/market.ts`、`apps/web/src/types/portfolio.ts`、`apps/web/src/types/rebalance.ts`、`apps/web/src/types/risk.ts`、`apps/web/src/types/review.ts` | 业务与质量投影 | 按字段 owner 映射；同名值使用不同 label/recovery；旧 Optimization 技术状态已由 M6.16 删除 |
| `apps/web/src/types/dashboard.ts` | 工作台分组投影 | dashboard 分组不是正式状态；不得由分组值推断 Task/ProgramRun 状态 |
| `apps/web/src/types/health.ts`、`apps/web/src/types/system.ts`、`apps/web/src/types/settings.ts` | Connection/系统健康 | 大小写规范化只发生在 presenter，保留原 API 值用于诊断 |
| `apps/web/src/lib/api/core.ts` | HTTP transport | HTTP `response.status` 是协议元数据，不得进入领域状态目录 |
| `apps/web/src/lib/api/corporate-actions.ts`、`apps/web/src/lib/api/data-platform.ts` | API filter/command | 只能发送对应 schema 接受的值；不得拼接未知字符串；研究 client 现为无状态只读查询 |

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

P02-S01 的来源能力目录把依赖安装、配置启停、宿主操作准入和最近连接健康分别投影。`SourceAvailabilityRead.health_status` 只复用已记录连接健康，不表示数据质量或数据已经就绪；缺依赖和未接通不能展示为来源健康失败。
