# WealthOS 事实所有权与当前模型处置矩阵

类型：目标事实所有权与模型迁移台账
状态：维护中
最后核验：2026-08-13
本文把[目标领域模型](../overview/domain-model.md)与当前 SQLAlchemy ORM 对象逐一对应，定义唯一写入所有者、跨模块只读方式、重叠事实和迁移方向。需求来源见[需求追踪矩阵](wealth-os-requirement-traceability.md)，能力级处置见[当前能力处置清单](wealth-os-current-capability-inventory.md)，owner 内部与跨 owner 状态边界见[状态语义目录](wealth-os-state-semantics.md)，跨模块当前页面的分流见[URL 迁移清单](wealth-os-url-migration-inventory.md)。

当前阶段先建立契约和审计证据，不直接改名或合并历史表。不再进入最终架构的 Workflow API/service/schema 已删除，ORM 仅作为一次性数据审计来源；历史数据只有在完整迁移、核验和恢复证据齐备后才能删除。名称相近不代表语义相同；当前 `WorkflowTask`、`JobRun`、`BrokerConnection`、`OrderPlan` 等对象不能直接改名冒充目标聚合。

## 所有权规则

1. 每类正式事实只有一个 owner；其它模块只能保存稳定引用、发出显式命令或构建只读投影。
2. “写入口”表示最终 owner 的 application command 边界；route、Worker、AI、Task 和 read model 都不能绕过该边界直接写事实。
3. ProgramRun 成功、Task 完成、AI 候选被采纳和 WorkflowApproval 通过，都不自动改变业务对象状态。
4. 数据导入拥有来源、映射、质量和批次；通过核验的账户、交易、现金或外部执行事实必须由组合或投资决策 owner 写入并回读。
5. 工作台、搜索、通知和学习入口不拥有投资业务事实；布局、索引、送达和偏好归平台公共功能。
6. 历史执行档案是迁移期间的临时保管位置，不是目标 owner；标记归档或退役不构成立即删除授权。

## 目标事实所有者登记

| Owner ID | 事实组 | 唯一 owner | 目标聚合与正式事实 | 当前状态 | 唯一写入口 | 允许的只读投影 | 需求 ID | 后续任务 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| OWN-TGT-DATA | 证券参考、数据来源与版本 | 数据管理 | DataAsset、Source、DatasetSnapshot、DataRun、QualityIssue、AssetRelease、LineageEdge、证券稳定身份与参考事件 | 已有 | `application/data/commands/`；证券参考 command 迁入同一边界 | 工作台数据健康、研究数据上下文、量化输入、组合管理中的输入引用 | DATA-03，DATA-05，DATA-06，DATA-07，DATA-08，DATA-09，DATA-10，DATA-12 | R01、R04 |
| OWN-TGT-RESEARCH | 研究证据 | 投资研究 | ResearchProject、MaterialReference、Evidence、Hypothesis、ResearchConclusion、WatchItem | 缺失 | R03 新建 Research application commands | 证券视图、决策材料、风险论点、搜索和工作台提醒 | RES-02，RES-03，RES-04，RES-05，RES-06，RES-08，RES-12 | R03 |
| OWN-TGT-QUANT | 量化运行与结果 | 量化分析 | QuantProject、StrategyVersion、FactorVersion、Experiment、BacktestRun、ModelEvaluation、量化 Artifact | 部分 | 目标 Quant commands；当前 strategy/backtest services 仅作兼容入口 | 研究引用、组合候选、风险模型状态、决策材料 | QNT-01，QNT-02，QNT-04，QNT-05，QNT-06，QNT-07，QNT-09，QNT-10，QNT-12 | R02 |
| OWN-TGT-PORTFOLIO | 账户、持仓与交易事实 | 组合管理 | Portfolio、Account、Position、CashBalance、Transaction、CostLot、ValuationSnapshot、PerformanceSnapshot、InvestmentPolicy、TargetAllocation | 部分 | 目标 Portfolio/Ledger commands；已确认历史只追加、冲销或版本化 | 工作台组合摘要、风险输入、决策影响、复盘表现引用 | PTF-01，PTF-02，PTF-03，PTF-04，PTF-05，PTF-07，PTF-08，PTF-11，PTF-12，PTF-13 | R01、R04、R04 |
| OWN-TGT-RISK | 风险结果 | 风险管理 | RiskDefinition、RiskSnapshot、RiskMetric、RiskIssue、RiskAlert、RiskException、ScenarioResult | 部分 | 目标 Risk commands；组合只提供快照引用 | 工作台风险摘要、建议约束、决策材料、复盘事件引用 | RSK-01，RSK-02，RSK-03，RSK-04，RSK-05，RSK-06，RSK-07，RSK-08，RSK-09，RSK-10，RSK-11 | R04 |
| OWN-TGT-DECISION | 建议、决策与外部执行事实 | 投资决策 | AdjustmentProposal、Decision、DecisionEvidence、DecisionOutcome、ExternalFactImport、ManualExecutionRecord、ExternalTradeFact、ReconciliationIssue | 缺失 | 目标 Decision/ExternalFact commands；本人确认后仍须由本 owner 写入 | 工作台待确认、组合核对输入、风险引用、复盘决定快照 | DEC-01，DEC-02，DEC-03，DEC-04，DEC-05，DEC-06，DEC-07，DEC-08，DEC-09，DEC-10，DEC-11 | R04 |
| OWN-TGT-REVIEW | 复盘 | 复盘 | Review、ReviewItem、AttributionFinding、MistakeClassification、ImprovementAction | 部分 | 目标 Review commands；组合计算只按版本引用 | 工作台最近活动、任务改进行动、研究和模型复核入口 | REV-01，REV-02，REV-03，REV-04，REV-05，REV-06，REV-07，REV-08，REV-09 | R05 |
| OWN-TGT-TASK | 用户任务 | 任务管理 | Task、TaskRelation、WaitingReason、ConfirmationRequest、ExternalHandoff、RecoveryAction、AutomationPlan | 部分 | 领域契约与独立高级查看权限已完成；持久化、确认请求生命周期与命令应用层待 R06 逐轮确认，业务结果仍回到业务 owner | 七视图列表、Task 根详情、高级诊断权限、工作台待处理、通知、业务对象时间线和恢复入口 | TASK-01，TASK-02，TASK-05，TASK-06，TASK-08，TASK-10，TASK-11，TASK-12 | R06 |
| OWN-TGT-RUN | 程序运行 | 任务管理 | ProgramRun、RunStep、Finding、ArtifactReference、Checkpoint、Attempt | 部分 | ProgramRun 领域命令已完成；持久化、RunStep 和命令应用层待 R06 逐轮确认，领域 run 通过稳定引用关联 | 七视图列表、普通证据、runner/attempt/checkpoint 高级诊断、业务运行详情和活动记录 | TASK-03，TASK-04，TASK-07，TASK-09，TASK-10，TASK-12 | R06 |
| OWN-TGT-CONNECTION | 连接 | 连接管理 | Connection、Capability、AuthorizationReference、ConnectionHealthCheck、SyncCursor | 缺失 | 目标 Connection commands；凭证只保存受控引用 | 设置、数据来源、研究材料链接、Task 同步运行和诊断 | CONN-01，CONN-02，CONN-03，CONN-04，CONN-05，CONN-06，CONN-07，CONN-08，CONN-09，CONN-10，CONN-11，CONN-12 | R03 |
| OWN-TGT-AI | AI 请求与候选 | AI 平台 | AIRequest、AICandidate、Citation、HumanDisposition、PromptVersion | 缺失 | AI Gateway commands；接受候选仅请求业务 owner 创建草稿 | 全局 AI 抽屉、业务对象候选历史、审计和反馈 | AI-01，AI-02，AI-03，AI-04，AI-05，AI-06，AI-07，AI-08，AI-09，AI-10，AI-11 | R07 |
| OWN-TGT-PLATFORM | 身份、偏好、通知、审计与诊断 | 平台公共功能 | User、Role、Session、Preference、Notification、SearchIndex、ActivityEvent、BackupRecord、DiagnosticRecord | 部分 | 平台 commands；业务事件由来源 owner 发出 | 页头、设置、工作台公共摘要和诊断入口 | SYS-01，SYS-02，SYS-03，SYS-04，SYS-05，SYS-06，SYS-07，SYS-08，SYS-09，SYS-10 | R01、R04、R06、R07 |

`ARCHIVE-LEGACY` 表示历史券商、订单、外部提交和 Paper 混合记录的临时只读保管。它不是目标事实所有者：可证明的模拟分析产物迁入 `OWN-TGT-QUANT`，已发生且核对过的外部事实迁入 `OWN-TGT-DECISION`，最终组合交易事实由 `OWN-TGT-PORTFOLIO` 追加写入；其余记录按批准后的保留策略归档或删除。

工作台和学习不出现在 owner 表中，因为二者没有独立投资业务事实。工作台布局、最近访问和固定对象属于 `OWN-TGT-PLATFORM`；学习入口并入复盘改进行动、Task 与 Obsidian Connection，不再保留只读聚合页。

## 当前 ORM 模型处置

| 映射 ID | 当前文件 | 当前 ORM 类 | 当前事实 | 目标 owner | 重叠或风险 | 处置 | 当前写入口 | 当前只读投影 | 消除或迁移任务 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| OWN-CUR-001 | `models/auth.py` | `UserRole`、`User`、`Role`、`LoginSession`、`AuditLog` | 身份、会话与审计 | OWN-TGT-PLATFORM | AuditLog 与各域 audit/timeline 可能重复 | 复用 | `services/auth.py`、auth/session routes | settings、system | R06、R07 统一活动与审计边界 |
| OWN-CUR-002 | `models/backtest.py` | `BacktestRun`、`BacktestEquityPoint`、`BacktestTrade`、`BacktestReport` | 回测运行、曲线、模拟交易与报告 | OWN-TGT-QUANT | 运行状态与 JobRun/ResearchRun 重叠；BacktestTrade 不是组合交易事实 | 改造 | `services/backtests.py` | research/backtest projections | R02 映射 Experiment/BacktestRun 与 ProgramRun |
| OWN-CUR-003 | `models/broker.py` | `BrokerConnection`、`BrokerCredential`、`BrokerAccountBinding` | 券商连接、凭证和账户绑定 | ARCHIVE-LEGACY | 与目标 Connection 冲突且包含永久排除的券商登录/写权限 | 归档 | broker services/routes | settings/broker pages | 已分类并隔离；未来连接能力不复用凭证模型 |
| OWN-CUR-004 | `models/broker.py` | `BrokerSafetySwitch`、`BrokerShadowObservation`、`BrokerLiveAdmission`、`BrokerOrderEvent` | 真实交易准入、影子观察和券商回报 | ARCHIVE-LEGACY | 与无自动交易边界冲突 | 退役 | broker services/worker | broker diagnostics | 已冻结扩张并隔离；保留迁移证据，物理删除须单独授权 |
| OWN-CUR-005 | `models/broker.py` | `ReconciliationRun`、`ReconciliationIssue` | 券商订单/成交对账 | OWN-TGT-DECISION | 对账绑定 Broker/Order，而目标只接受手工或只读外部事实 | 迁移 | `services/reconciliation.py` | trading records | R04 迁入 ExternalFactImport/ReconciliationIssue |
| OWN-CUR-006 | `models/broker_statement.py` | `BrokerStatementImport`、`BrokerStatementEntry` | 账单导入批次与条目 | OWN-TGT-DECISION | 数据导入批次与外部执行事实所有权混在同表 | 拆分 | `services/broker_statement_imports.py` | import preview/read | R01、R04 保留来源/映射；R04 创建外部事实并保存回执 |
| OWN-CUR-007 | `models/corporate_action.py` | `InstrumentLifecycleEventApplication`、`CorporateActionEntitlement`、`CorporateActionLedgerEvent`、`CorporateActionLotAllocation`、`CorporateActionBrokerSettlement` | 公司行动应用、权益、账本和批次分配 | OWN-TGT-PORTFOLIO | Source/CorporateAction 归数据，应用结果归组合；BrokerSettlement 名称越界 | 拆分 | corporate action services | portfolio/performance | R01、R04 保留组合账本结果，来源引用 OWN-TGT-DATA，外部结算改为只读事实 |
| OWN-CUR-008 | `models/fx_conversion.py` | `FxConversionPlan` | 外汇换汇计划 | OWN-TGT-DECISION | 计划同时承担建议、批准和外部提交前置 | 迁移 | fx conversion services/routes | trading plans | R04 迁为 AdjustmentProposal item，不生成券商写请求 |
| OWN-CUR-009 | `models/fx_conversion.py` | `FxConversionExecution` | 外汇执行结果 | OWN-TGT-DECISION | 与组合 CashMovement/交易事实重复 | 拆分 | fx conversion services/routes | trading records | R04 保存外部事实；核对后命令组合 owner 写 CashMovement |
| OWN-CUR-010 | `models/fx_conversion.py` | `FxConversionSubmission`、`FxConversionBrokerEvent` | 券商换汇提交和回报 | ARCHIVE-LEGACY | 真实外部写路径 | 退役 | broker FX services | broker FX status | 历史可达性已记录并冻结扩张；当前已隔离，后续归档或申请删除 |
| OWN-CUR-011 | `models/job.py` | `JobRun`、`JobStep` | 通用作业运行与步骤 | OWN-TGT-RUN | 与 DataRun、ResearchRun 状态重叠 | 改造 | `application/jobs.py`、`services/jobs.py` | jobs/research | R06 一对一映射 ProgramRun；Worker/读路径原子切换后删除 Job 模型与服务，不双写 |
| OWN-CUR-012 | `models/ledger.py` | `PortfolioLedgerSnapshot`、`FxRateLedgerSnapshot`、`AccountLedgerSnapshot`、`PositionLedgerSnapshot`、`PositionLotLedgerSnapshot` | 组合账本快照 | OWN-TGT-PORTFOLIO | 与实时 Position/Lot 是快照关系而非第二份当前事实 | 复用 | ledger snapshot services | performance/review | R01、R04 明确 as_of/source；R05/R07 只按版本引用 |
| OWN-CUR-013 | `models/market.py` | `Market`、`Exchange`、`Instrument`、`InstrumentClassification`、`InstrumentIdentifier`、`CorporateAction`、`InstrumentTradingStatus`、`MarketCalendar`、`MarketSession`、`MarketRule` | 市场、证券身份和参考事件 | OWN-TGT-DATA | CorporateAction 与组合应用结果同名近义 | 复用 | market/instrument/corporate action services | research、portfolio、risk | R01、R04 统一目录与来源；组合仅保存应用结果引用 |
| OWN-CUR-014 | `models/news.py` | `NewsSource`、`SourceDocument` | 新闻来源与来源文档 | OWN-TGT-DATA | 与 MaterialReference、Zotero 索引边界未分 | 拆分 | news/market import services | research event radar | R03 保留来源索引，研究 owner 创建材料引用 |
| OWN-CUR-015 | `models/news.py` | `NewsArticle`、`NewsInstrumentLink` | 新闻内容元数据与证券关联 | OWN-TGT-RESEARCH | 当前文章元数据被当作研究证据展示，但无 Evidence 语义 | 迁移 | news services | research overview | R03 创建 MaterialReference/Evidence 时只引用来源定位 |
| OWN-CUR-016 | `models/optimization.py` | `PortfolioOptimizationRun` | 组合优化运行 | OWN-TGT-QUANT | 采用/拒绝状态与 Decision/ModelEvaluation 混用 | 改造 | portfolio optimization services | trading/research | R02 建 ModelEvaluation；R04 结果仅作为建议输入 |
| OWN-CUR-017 | `models/order.py` | `OrderPlan` | 订单计划与批准 | OWN-TGT-DECISION | 冒充建议和决定，且结构绑定订单 | 迁移 | order services/routes | trading plans | R04 迁为 AdjustmentProposal/Decision，不保留自动提交语义 |
| OWN-CUR-018 | `models/order.py` | `Order`、`Trade` | 订单与成交记录 | ARCHIVE-LEGACY | 模拟、Paper 与外部事实混合；Trade 与组合交易账本重叠 | 拆分 | order/broker services | orders/trading records | 已分类；模拟产物进 Quant，核对外部事实进 Decision，再写 Portfolio |
| OWN-CUR-019 | `models/policy.py` | `InvestmentPolicy` | 投资政策与组合约束 | OWN-TGT-PORTFOLIO | 与 Atlas 人类政策原文边界需保持引用 | 改造 | policy services | portfolio/risk/decision | R04 保存结构化目标政策及外部规则版本引用 |
| OWN-CUR-020 | `models/policy.py` | `RiskBudget`、`RiskSnapshot` | 风险预算与快照 | OWN-TGT-RISK | RiskBudget 同时是投资政策输入；RiskSnapshot 依赖组合版本 | 拆分 | risk budget/risk services | dashboard/trading risk | R04 风险 owner 保存结果，政策与组合仅提供版本引用 |
| OWN-CUR-021 | `models/portfolio.py` | `Portfolio`、`Account`、`Position`、`PositionLot`、`TradeLotAllocation`、`CashMovement` | 组合、账户、持仓、批次、现金与分配 | OWN-TGT-PORTFOLIO | Position 当前值与 ledger snapshots、broker snapshots 可能重复 | 改造 | portfolio/corporate action/statement services | dashboard/trading/performance | R01、R04 建立可信导入、追加/冲销、守恒和唯一当前事实 |
| OWN-CUR-022 | `models/portfolio.py` | `RiskRule`、`RiskCheckResult` | 风险规则与检查结果 | OWN-TGT-RISK | 物理位于 portfolio 且阻断偏订单；与 policy.RiskSnapshot 重叠 | 迁移 | risk services | risk/dashboard | R04 迁入风险聚合并改为限制平台动作 |
| OWN-CUR-023 | `models/rebalance.py` | `TargetPortfolio`、`TargetPosition`、`TargetPositionFactorExposure`、`TargetStrategyContribution` | 目标组合与目标暴露 | OWN-TGT-PORTFOLIO | 目标政策与量化候选/建议边界不清 | 改造 | rebalance/policy services | portfolio/rebalance | R04 归入 InvestmentPolicy/TargetAllocation，量化只提供候选引用 |
| OWN-CUR-024 | `models/rebalance.py` | `RebalanceProposal`、`RebalanceLeg`、`RebalanceFxRequirement`、`RebalanceAdjustment` | 再平衡建议、腿和调整 | OWN-TGT-DECISION | 绑定 OrderPlan、批准和 FX 提交 | 迁移 | rebalance services | trading plans/risk | R04 迁为 AdjustmentProposal，移除订单依赖和自动执行 |
| OWN-CUR-025 | `models/research.py` | `ResearchRun`、`RunArtifact`、`FactorModelRelease` | 研究/模型程序运行、产物与因子发布 | OWN-TGT-QUANT | ResearchRun 名称易被误认 ResearchProject；运行证据与 ProgramRun 重叠 | 拆分 | research run/factor services | research workspace | ResearchRun 通过稳定引用关联 Job 对应的唯一 ProgramRun；R02 建 Quant 聚合且保留领域结果，不建兼容 run |
| OWN-CUR-026 | `models/review.py` | `PerformanceDaily` | 日度组合表现 | OWN-TGT-PORTFOLIO | 与 Review 表同文件导致复盘可能复制计算事实 | 迁移 | performance services | performance/reviews | R04 归组合计算；Review 只引用版本 |
| OWN-CUR-027 | `models/review.py` | `DailyReview`、`WeeklyReview`、`DrawdownReview`、`TradeReview`、`MonthlyReview`、`MistakeReview` | 多类复盘记录 | OWN-TGT-REVIEW | 缺统一 Review、Decision 引用和当时快照 | 改造 | review services | review workspace/dashboard | R05 建统一聚合并只读兼容历史表 |
| OWN-CUR-028 | `models/strategy.py` | `Strategy`、`StrategyVersion`、`StrategyHealthScanRun`、`StrategyHealthCheck`、`StrategyHealthAlertDelivery`、`StrategyVersionPromotion`、`FactorDefinition`、`StrategyRun`、`Signal` | 策略、因子、运行、健康和晋级 | OWN-TGT-QUANT | 晋级部分以 Paper/交易准入为目标；运行与 ProgramRun 重叠 | 改造 | strategy services/workers | research/quant/risk | R02 统一版本、评估与人工采用，移除交易准入语义 |
| OWN-CUR-029 | `models/watchlist.py` | `Watchlist`、`WatchlistItem` | 关注列表与条目 | OWN-TGT-RESEARCH | WatchItem 与机会线索/Task 的边界需明确 | 改造 | watchlist services | research/instrument pool | R03 迁入 ResearchProject/WatchItem 或保留独立研究列表引用 |
| OWN-CUR-030 | `models/workflow.py` | `WorkflowRun`、`WorkflowTask`、`WorkflowApproval`、`WorkflowAuditEvent` | 已停写的工作流历史来源 | OWN-TGT-TASK | WorkflowRun 同时表达业务流程和程序状态；Approval 不能替业务决定 | 迁移 | 无运行时写入；`domain/run_migration.py` 仅生成离线计划 | 无产品消费者 | API/service/schema 已删；映射 Task/Confirmation/Timeline，自动步骤只关联可证明 ProgramRun，验证后删除 ORM 与表 |
| OWN-CUR-031 | `infrastructure/data/catalog_models.py` | `CatalogRevisionModel` | 数据目录修订 | OWN-TGT-DATA | 无跨域重复 | 复用 | data catalog commands | data catalog | R01、R04 保持不可变修订 |
| OWN-CUR-032 | `infrastructure/data/control_audit_models.py` | `ControlAuditEventModel` | 数据控制面审计 | OWN-TGT-DATA | 与平台 AuditLog/ActivityEvent 有投影重叠 | 复用 | data commands | data audit/平台活动投影 | R06 只聚合引用，不搬移数据审计事实 |
| OWN-CUR-033 | `infrastructure/data/lineage_models.py` | `LineageEventModel`、`QueryReceiptModel` | 血缘与查询回执 | OWN-TGT-DATA | 其它模块可能复制来源描述 | 复用 | data query/lineage commands | research、quant、portfolio receipts | R01、R04 统一稳定引用和影响分析 |
| OWN-CUR-034 | `infrastructure/data/materialization_fact_models.py` | `RawObjectModel`、`ExtractionEventModel`、`AssetMaterializationModel`、`CanonicalPartitionModel`、`SourceReplicaCoverageEvidenceModel`、`StandardDataCoverageEvidenceModel` | 原始对象、提取、物化、canonical 分区和 L1/L2 覆盖证据 | OWN-TGT-DATA | 业务模块不得直接写这些输入事实；覆盖证据不能替代业务载荷 | 复用 | raw ingestion/materialization/source replica/standard data coverage commands | data runs/lineage/coverage diagnostics | 保持数据 owner，外域只读 Snapshot/Release；覆盖只追加且按固定 scope/fingerprint 复用 |
| OWN-CUR-035 | `infrastructure/data/models.py` | `SourceConnectorModel`、`StreamDefinitionModel`、`SourceModel`、`SourceStreamModel`、`SourceHealthCheckModel`、`DataAssetModel`、`DataContractModel`、`MaterializationDefinitionModel`、`MaterializationInputModel`、`SourceSelectionPolicyModel`、`SourceSelectionPolicyEntryModel`、`AssetCheckDefinitionModel`、`QualityPolicyVersionModel`、`QualityPolicyCheckSpecModel`、`AssetCheckResultModel`、`QualityIssueModel`、`QualityIssueResultLinkModel` | 数据来源业务配置、资产、契约、质量和健康 | OWN-TGT-DATA | Source 授权/健康与目标 Connection 部分重叠 | 拆分 | data source/catalog/quality commands | data workspaces、dashboard | R01、R04 保留数据业务配置；R03 抽取授权能力和通用连接健康引用 |
| OWN-CUR-036 | `infrastructure/data/orchestration_models.py` | `AutomationPolicyModel`、`AutomationFiringModel` | 数据自动化政策与触发事实 | OWN-TGT-TASK | 领域触发条件与通用 AutomationPlan 所有权重叠 | 迁移 | data automation commands | data automations/tasks | R06 建 AutomationPlan；数据 owner 保留被引用的领域条件 |
| OWN-CUR-037 | `infrastructure/data/orchestration_models.py` | `DataRunModel`、`DataRunSourceBindingModel` | 数据领域运行与输入来源 | OWN-TGT-DATA | 运行生命周期与 ProgramRun 重叠 | 拆分 | data run commands | data run detail | R06 建 ProgramRun 关联；DataRun 保留领域结果和输入快照 |
| OWN-CUR-038 | `infrastructure/data/orchestration_models.py` | `DataOutboxEventModel`、`RunPartitionModel`、`DataTaskRunModel`、`DataExecutionAttemptModel` | 数据运行投递、分区、任务和 attempt | OWN-TGT-RUN | DataTaskRun 名称与业务 Task 冲突；执行证据局限于数据域 | 改造 | data workflow execution commands | data advanced run detail | R06 映射 ProgramRun/Step/Attempt，保留内部 outbox 不变量 |
| OWN-CUR-039 | `infrastructure/data/planning_models.py` | `DataWatermarkModel`、`SourceQuotaAccountModel`、`SourceQuotaLedgerEntryModel` | 水位与来源配额账本 | OWN-TGT-DATA | Connection 可展示成本但不拥有配额事实 | 复用 | data planning commands | source health/cost | R03 Connection 只引用健康和成本摘要 |
| OWN-CUR-040 | `infrastructure/data/raw_ingestion_models.py` | `RawObjectWriteIntentModel` | 原始对象写入意图 | OWN-TGT-DATA | 不是业务 Task 或外部执行事实 | 复用 | raw ingestion commands | data run advanced detail | 保持 data internal，禁止跨域直接写 |
| OWN-CUR-041 | `infrastructure/data/release_models.py` | `DatasetSnapshotModel`、`AssetReleaseModel`、`AssetReleaseHeadModel` | 数据快照、发布与 head | OWN-TGT-DATA | “最新 head”不得替代固定版本引用 | 复用 | snapshot/release commands | data、research、quant、portfolio | R01、R04 强制生产消费者固定 Snapshot/Release |
| OWN-CUR-042 | `infrastructure/data/source_control_models.py` | `SourceConfigurationAuditEventModel` | 数据来源配置审计 | OWN-TGT-DATA | 与 Connection 活动和平台审计仅投影重叠 | 复用 | data source commands | source detail/activity | R03 Connection 引用，不复制配置审计 |
| OWN-CUR-043 | `infrastructure/data/materialized_standard_data.py` | `SourceReplicaPartitionModel`、`StandardDataPartitionModel`、`StandardDataSnapshotModel` | L1/L2 分区与本次读取快照（StandardDataSnapshot）控制面事实 | OWN-TGT-DATA | 对象 hash、上游输入和 Snapshot manifest 必须不可变且可追溯 | 复用 | layered materialization/runtime | 标准数据正式读取与后续量化输入 | R01 已删除 JSON 行缓存并统一为正式物化链路 |

## 重叠事实消除清单

| 冲突 ID | 重叠事实 | 当前来源 | 最终 owner | 消除规则 | 阻断任务 |
| --- | --- | --- | --- | --- | --- |
| OVERLAP-01 | 当前持仓与持仓快照 | Position/PositionLot、LedgerSnapshot、broker snapshot | OWN-TGT-PORTFOLIO | Position/Lot 是当前权威事实；Snapshot 只读冻结；broker 输入只作外部候选 | R01、R04 |
| OVERLAP-02 | 交易与外部成交 | Trade、BrokerStatementEntry、CorporateActionLedgerEvent、CashMovement | OWN-TGT-DECISION → OWN-TGT-PORTFOLIO | Decision 保存外部事实与核对；组合 owner 以幂等 command 追加交易/现金/公司行动结果 | R04 |
| OVERLAP-03 | 研究证据 | SourceDocument/NewsArticle、ResearchRun/Artifact、前端 evidence record | OWN-TGT-RESEARCH | 数据保存来源定位，量化保存运行产物，研究 owner 保存 Evidence 与引用 | R03 |
| OVERLAP-04 | 风险结果 | RiskSnapshot、RiskCheckResult、RiskBudget、strategy health | OWN-TGT-RISK | 组合和量化提供版本输入；风险 owner 保存统一结果、事项和例外 | R04 |
| OVERLAP-05 | 建议与决定 | RebalanceProposal、OrderPlan、WorkflowApproval、OptimizationRun | OWN-TGT-DECISION | 候选计算、建议、本人决定和流程确认分对象保存，任何 approval 不自动生成执行 | R04 |
| OVERLAP-06 | 绩效与复盘 | PerformanceDaily、ledger snapshots、Daily/Monthly/TradeReview | OWN-TGT-PORTFOLIO / OWN-TGT-REVIEW | 组合保存数值与归因版本；Review 只保存引用、评价和行动 | R04、R05 |
| OVERLAP-07 | 业务任务与程序运行 | WorkflowTask/Run、JobRun/Step、DataTaskRun/Attempt、ResearchRun | OWN-TGT-TASK / OWN-TGT-RUN | Task 保存人的推进；ProgramRun 保存执行证据；领域 run 保存领域结果引用；旧 Workflow/Job 完成一次性切换后删除 | R06 |
| OVERLAP-08 | 数据来源与连接 | Source/Connector/Health、BrokerConnection/Credential | OWN-TGT-DATA / OWN-TGT-CONNECTION | Data Source 保存业务配置；Connection 保存授权能力和通用健康；broker 写连接不迁入目标 | R01、R04、R03 |
| OVERLAP-09 | 审计与活动 | AuditLog、WorkflowAuditEvent、ControlAuditEvent、SourceConfigurationAuditEvent | 各来源 owner；OWN-TGT-PLATFORM 只建索引 | 来源审计不可搬移或改写；平台 ActivityEvent 保存定位摘要和权限 | R06、R07 |

## 校验

```bash
python3 scripts/verify_wealth_os_fact_ownership.py
```

校验器扫描 `apps/api/app/models/` 中直接继承 `Base` 的类，以及 `apps/api/app/infrastructure/data/` 中直接继承 `DataPlatformBase` 的类，要求 141 个当前 ORM 类各出现且只出现一次；同时检查目标 owner ID 唯一、必需事实组齐全、Decision/Connection/AI 明确标记缺失、Task/ProgramRun 明确标记部分且不得由相邻旧模型冒充、所有当前映射引用一个合法 owner 或 `ARCHIVE-LEGACY`，并验证写入口、只读投影、处置与迁移任务不为空。
