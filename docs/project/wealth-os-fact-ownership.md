# WealthOS 事实所有权与当前模型处置矩阵

类型：目标事实所有权与模型迁移台账
状态：维护中
最后核验：2026-10-24（P02-S04 宿主输入配置与 Dataset 边界）
计划引用更新：2026-09-12
本文把[目标领域模型](../overview/domain-model.md)与当前 SQLAlchemy ORM 对象逐一对应，定义唯一写入所有者、跨模块只读方式、重叠事实和迁移方向。需求来源见[需求追踪矩阵](wealth-os-requirement-traceability.md)，能力级处置见[当前能力处置清单](wealth-os-current-capability-inventory.md)，owner 内部与跨 owner 状态边界见[状态语义目录](wealth-os-state-semantics.md)，跨模块当前页面的分流见[URL 迁移清单](wealth-os-url-migration-inventory.md)。

当前阶段先建立契约和审计证据，不直接改名或合并仍由 WealthOS 持有的历史业务表。不再进入最终架构的 Workflow API/service/schema 已删除，ORM 仅作为一次性数据审计来源；历史业务数据只有在完整迁移、核验和恢复证据齐备后才能删除。M6.18C 已按绿地边界物理删除旧 L1—L4 技术 ORM、专属 migration 与空 development 表，其审计轨迹由 M6.18C 完成文档和 M0 台账承接，不再冒充“当前 ORM”。名称相近不代表语义相同；当前 `WorkflowTask`、`JobRun`、`BrokerConnection`、`OrderPlan` 等对象不能直接改名冒充目标聚合。

本表的“owner”表示 WealthAtlas 产品事实组，不表示代码必须留在 WealthOS 仓库。`OWN-TGT-DATA` 的 L1—L4 技术事实和 `OWN-TGT-QUANT` 的量化技术事实目标实现均属于 WealthQuant；WealthOS 拥有 QuantProject 工作区、业务配置、权限、人工采用和审计，技术结果只保存稳定引用与可重建投影。旧数据 ORM 已在 M6.18C 删除；技术处置与历史证据以[M0 迁移台账](wealth-quant-migration-inventory.md)和[M6.18C 完成文档](wealth-quant-m6-18c-legacy-data-retirement.md)为准。

实施顺序与每轮范围统一见[开发计划](wealth-os-development-plan.md)；本矩阵只维护事实 owner、当前成熟度和迁移约束。

技术事实 owner 与存储运营者必须分开：WealthQuant 定义量化 Schema、内容身份及公共 writer/reader；
WealthOS 供给运行环境和存储，调用公开接口，并管理容量、权限、备份与恢复。纯计算可以只返回内存结果，
平台保存调用记录或展示投影不要求伪造技术 Run；需要长期留证时按公开编解码/写入契约保存。一个 ProgramRun
可关联零个、一个或多个技术 Run；宿主 attempt/检查点不等于算法状态，不能自行改写或宣称可续算。

S04 的 `InputConfiguration` 由 WealthOS 唯一拥有：保存名称、精确授权来源、选择、公共定义 hash 与环境，`configuration_hash` 属于宿主契约。0136 的 `InputDatasetBinding` 只关联配置、ProgramRun 与真实 Dataset ID；内容身份、技术数据和 writer 仍由 WealthQuant 提供。保存配置不计算，显式构建由同一 Worker 调用库。0135 的 `preparation_run_id` 与 0136 的 `input_versions_json` 只是宿主授权及运行关联，不复制技术事实正文；旧配置不回填假依赖，见[固定 Dataset 边界](wealth-os-fixed-dataset-completion.md)。

S05 的 v3 配置增加宿主选择的公共质量策略与摘要；`dataset.check` 只记录宿主输入验证回执和审计。公共逐项质量通过 Gateway 实时读取，不新建质量事实表、缓存或 writer。0137 只增加 owner/domain_run_ref 查询索引，旧配置和终态不回填，详见[就绪补全](wealth-os-input-readiness-completion.md)。

## 所有权规则

1. 每类正式事实只有一个 owner；其它模块只能保存稳定引用、发出显式命令或构建只读投影。
2. “写入口”表示最终 owner 的 application command 边界；route、Worker、AI、Task 和 read model 都不能绕过该边界直接写事实。
3. ProgramRun 成功、Task 完成、AI 候选被采纳和 WorkflowApproval 通过，都不自动改变业务对象状态。
4. 数据导入拥有来源、映射、质量和批次；通过核验的账户、交易、现金或外部执行事实必须由组合或投资决策 owner 写入并回读。
5. 工作台、搜索、通知和学习入口不拥有投资业务事实；布局、索引、送达和偏好归平台公共功能。
6. 历史执行档案是迁移期间的临时保管位置，不是目标 owner；标记归档或退役不构成立即删除授权。

M6.9 进一步冻结了跨工程机器契约
[`wealth-quant.fact-ownership/v1`](../../apps/api/vendor/wealth-quant-fact-ownership-v1.json)。下表 owner 是
WealthAtlas 产品域；其中 L1—L4/量化技术事实的 canonical writer 位于 WealthQuant，WealthOS 的产品域
只拥有来源控制、业务关系、治理决定和可重建投影。机器契约与本矩阵冲突时应停止发布并先修正文档，
不得通过双写规避冲突。

M6.12 先关闭旧物化、运行、outbox、Snapshot 与分区 writer；M6.18C 随后物理删除这些旧技术
ORM、repository、migration、专属测试和空 development 表。当前 L1—L4 canonical writer 只有
`wealth_quant.data`；WealthOS Data Worker 只写来源健康投影，QuantGateway/Quant Worker 只保存
平台 JobRun 与稳定引用。

M6.13 继续落实 `OWN-CUR-016/020/025/028`：量化风险估计、优化结果、模型、Artifact、策略运行与信号
不再由 WealthOS ORM 新建。历史记录只读；ResearchRun 仅允许人工 review，既有优化候选仅允许人工
采用/驳回，旧 StrategyVersion 仅允许暂停/永久退役。精确字段白名单见
[`wealth-os.quant-orm-disposition/v1`](wealth-quant-m6-13-orm-disposition.json)。

## 目标事实所有者登记

| Owner ID | 事实组 | 唯一 owner | 目标聚合与正式事实 | 当前状态 | 唯一写入口 | 允许的只读投影 | 需求 ID | 后续任务 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| OWN-TGT-DATA | 证券参考、数据来源与版本 | 数据管理 | DataAsset、Source、DatasetSnapshot、DataRun、QualityIssue、AssetRelease、LineageEdge、证券稳定身份与参考事件 | 已有 | `application/data/commands/`；证券参考 command 迁入同一边界 | 工作台数据健康、研究数据上下文、量化输入、组合管理中的输入引用 | DATA-03，DATA-05，DATA-06，DATA-07，DATA-08，DATA-09，DATA-10，DATA-12 | 见[开发计划](wealth-os-development-plan.md) |
| OWN-TGT-RESEARCH | 研究证据 | 投资研究 | ResearchProject、ResearchReference、Evidence、Hypothesis、ResearchConclusion、WatchItem | 部分 | `application/research_projects.py` 保存项目及引用，`application/research_judgments.py` 保存人工证据、假设及处置，`application/research_synthesis.py` 管理结论和人工事件候选 | 证券视图、决策材料、风险论点、搜索和工作台提醒 | RES-02，RES-03，RES-04，RES-05，RES-06，RES-08，RES-12 | 见[开发计划](wealth-os-development-plan.md) |
| OWN-TGT-QUANT | 量化技术定义、运行与结果 | WealthQuant | StrategyVersion、FactorVersion、Experiment、BacktestRun、ModelEvaluation、量化 Artifact | 已有 | `wealth-quant.public/v1`；WealthOS 只经 QuantGateway/Worker 提交 | 研究引用、组合候选、风险模型状态、决策材料 | QNT-01，QNT-02，QNT-04，QNT-05，QNT-06，QNT-07，QNT-09，QNT-10，QNT-12 | M6.9 |
| OWN-TGT-PORTFOLIO | 账户、持仓与交易事实 | 组合管理 | Portfolio、Account、Position、CashBalance、Transaction、CostLot、ValuationSnapshot、PerformanceSnapshot、InvestmentPolicy、TargetAllocation | 部分 | `application/portfolio_opening.py` 保存期初版本及当前投影，已确认历史只追加、冲销或版本化 | 工作台组合摘要、风险输入、决策影响、复盘表现引用 | PTF-01，PTF-02，PTF-03，PTF-04，PTF-05，PTF-07，PTF-08，PTF-11，PTF-12，PTF-13 | 见[开发计划](wealth-os-development-plan.md) |
| OWN-TGT-RISK | 风险结果 | 风险管理 | RiskDefinition、RiskSnapshot、RiskMetric、RiskIssue、RiskAlert、RiskException、ScenarioResult | 部分 | 目标 Risk commands；组合只提供快照引用 | 工作台风险摘要、建议约束、决策材料、复盘事件引用 | RSK-01，RSK-02，RSK-03，RSK-04，RSK-05，RSK-06，RSK-07，RSK-08，RSK-09，RSK-10，RSK-11 | 见[开发计划](wealth-os-development-plan.md) |
| OWN-TGT-DECISION | 建议、决策与外部执行事实 | 投资决策 | AdjustmentProposal、Decision、DecisionEvidence、DecisionOutcome、ExternalFactImport、ManualExecutionRecord、ExternalTradeFact、ReconciliationIssue | 部分 | 已接入固定调整建议、正式人工决定、离线外部事实与逐行核验 | 工作台待确认、组合核对输入、风险引用、复盘决定快照 | DEC-01，DEC-02，DEC-03，DEC-04，DEC-05，DEC-06，DEC-07，DEC-08，DEC-09，DEC-10，DEC-11 | 见[开发计划](wealth-os-development-plan.md) |
| OWN-TGT-REVIEW | 复盘 | 复盘 | Review、ReviewItem、AttributionFinding、MistakeClassification、ImprovementAction | 部分 | 决定复盘和改进行动随核验版本保存。区间计算沿用组合的固定证据 | 工作台最近活动、任务改进行动、研究和模型复核入口 | REV-01，REV-02，REV-03，REV-04，REV-05，REV-06，REV-07，REV-08，REV-09 | 见[开发计划](wealth-os-development-plan.md) |
| OWN-TGT-TASK | 用户任务 | 任务管理 | Task、TaskRelation、WaitingReason、ConfirmationRequest、ExternalHandoff、RecoveryAction、AutomationPlan | 部分 | 领域契约与独立高级查看权限已完成；持久化、确认请求生命周期与命令应用层待对应轮次实现，业务结果仍回到业务 owner | 七视图列表、Task 根详情、高级诊断权限、工作台待处理、通知、业务对象时间线和恢复入口 | TASK-01，TASK-02，TASK-05，TASK-06，TASK-08，TASK-10，TASK-11，TASK-12 | 见[开发计划](wealth-os-development-plan.md) |
| OWN-TGT-RUN | 程序运行 | 任务管理 | ProgramRun、RunStep、Finding、ArtifactReference、Checkpoint、Attempt | 部分 | S04—S08 已实现固定风险快照、持久化 attempt/CAS、平台 Worker/发件箱、结果保存与恢复；S09 仅投影同一事实，领域 run 仅稳定引用 | 本人分页列表/详情、阶段/耗时、脱敏 attempt 事件、输入/环境与原结果入口；七视图及跨领域活动投影待接入 | TASK-03，TASK-04，TASK-07，TASK-09，TASK-10，TASK-12 | 见[开发计划](wealth-os-development-plan.md) |
| OWN-TGT-CONNECTION | 连接 | 连接管理 | Connection、Capability、AuthorizationReference、ConnectionHealthCheck、SyncCursor | 缺失 | 目标 Connection commands；凭证只保存受控引用 | 设置、数据来源、研究材料链接、Task 同步运行和诊断 | CONN-01，CONN-02，CONN-03，CONN-04，CONN-05，CONN-06，CONN-07，CONN-08，CONN-09，CONN-10，CONN-11，CONN-12 | 见[开发计划](wealth-os-development-plan.md) |
| OWN-TGT-AI | AI 请求与候选 | AI 平台 | AIRequest、AICandidate、Citation、HumanDisposition、PromptVersion | 缺失 | AI Gateway commands；接受候选仅请求业务 owner 创建草稿 | 全局 AI 抽屉、业务对象候选历史、审计和反馈 | AI-01，AI-02，AI-03，AI-04，AI-05，AI-06，AI-07，AI-08，AI-09，AI-10，AI-11 | 见[开发计划](wealth-os-development-plan.md) |
| OWN-TGT-PLATFORM | 量化工作区治理、身份、偏好、通知、审计与诊断 | WealthOS 平台 | QuantProject、FactorComparisonView、User、Role、Session、Preference、Notification、SearchIndex、ActivityEvent、BackupRecord、DiagnosticRecord | 部分 | 平台 commands；业务事件由来源 owner 发出 | 页头、设置、工作台公共摘要和诊断入口 | QNT-01，QNT-10，SYS-01，SYS-02，SYS-03，SYS-04，SYS-05，SYS-06，SYS-07，SYS-08，SYS-09，SYS-10 | 见[开发计划](wealth-os-development-plan.md) |

`ARCHIVE-LEGACY` 表示历史券商、订单、外部提交和 Paper 混合记录的临时只读保管。它不是目标事实所有者：可证明的模拟分析产物迁入 `OWN-TGT-QUANT`，已发生且核对过的外部事实迁入 `OWN-TGT-DECISION`，最终组合交易事实由 `OWN-TGT-PORTFOLIO` 追加写入；其余记录按批准后的保留策略归档或删除。

`QuantProject` 及其业务配置、成员权限、量化引用和人工采用记录由 WealthOS 写入，归本表 `OWN-TGT-PLATFORM` 的平台治理范围；该目标项目模型尚未持久化，不能以现有页面框架冒充已实现。WealthQuant 的技术定义、运行、模型评估和制品继续归 `OWN-TGT-QUANT`，平台采用不得修改技术结果。

工作台和学习不出现在 owner 表中，因为二者没有独立投资业务事实。工作台布局、最近访问和固定对象属于 `OWN-TGT-PLATFORM`；学习入口并入复盘改进行动、Task 与 Obsidian Connection，不再保留只读聚合页。

## 当前 ORM 模型处置

| 映射 ID | 当前文件 | 当前 ORM 类 | 当前事实 | 目标 owner | 重叠或风险 | 处置 | 当前写入口 | 当前只读投影 | 消除或迁移任务 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| OWN-CUR-001 | `models/auth.py` | `UserRole`、`User`、`Role`、`LoginSession`、`AuditLog` | 身份、会话与审计 | OWN-TGT-PLATFORM | AuditLog 与各域 audit/timeline 可能重复 | 复用 | `services/auth.py`、auth/session routes | settings、system | 统一活动与审计边界 |
| OWN-CUR-003 | `models/broker.py` | `BrokerConnection`、`BrokerCredential`、`BrokerAccountBinding` | 券商连接、凭证和账户绑定 | ARCHIVE-LEGACY | 与目标 Connection 冲突且包含永久排除的券商登录/写权限 | 归档 | broker services/routes | settings/broker pages | 已分类并隔离；未来连接能力不复用凭证模型 |
| OWN-CUR-004 | `models/broker.py` | `BrokerSafetySwitch`、`BrokerShadowObservation`、`BrokerLiveAdmission`、`BrokerOrderEvent` | 真实交易准入、影子观察和券商回报 | ARCHIVE-LEGACY | 与无自动交易边界冲突 | 退役 | broker services/worker | broker diagnostics | 已冻结扩张并隔离；保留迁移证据，物理删除须单独授权 |
| OWN-CUR-005 | `models/broker.py` | `ReconciliationRun`、`ReconciliationIssue` | 券商订单/成交对账 | OWN-TGT-DECISION | 对账绑定 Broker/Order，而目标只接受手工或只读外部事实 | 迁移 | `services/reconciliation.py` | trading records | 迁入 ExternalFactImport/ReconciliationIssue |
| OWN-CUR-006 | `models/broker_statement.py` | `BrokerStatementImport`、`BrokerStatementEntry` | 账单导入批次与条目 | OWN-TGT-DECISION | 数据导入批次与外部执行事实所有权混在同表 | 拆分 | `services/broker_statement_imports.py` | import preview/read | 保留来源/映射；创建外部事实并保存回执 |
| OWN-CUR-007 | `models/corporate_action.py` | `InstrumentLifecycleEventApplication`、`CorporateActionEntitlement`、`CorporateActionLedgerEvent`、`CorporateActionLotAllocation`、`CorporateActionBrokerSettlement` | 公司行动应用、权益、账本和批次分配 | OWN-TGT-PORTFOLIO | Source/CorporateAction 归数据，应用结果归组合；BrokerSettlement 名称越界 | 拆分 | corporate action services | portfolio/performance | 保留组合账本结果，来源引用 OWN-TGT-DATA，外部结算改为只读事实 |
| OWN-CUR-008 | `models/fx_conversion.py` | `FxConversionPlan` | 外汇换汇计划 | OWN-TGT-DECISION | 计划同时承担建议、批准和外部提交前置 | 迁移 | fx conversion services/routes | trading plans | 迁为 AdjustmentProposal item，不生成券商写请求 |
| OWN-CUR-009 | `models/fx_conversion.py` | `FxConversionExecution` | 外汇执行结果 | OWN-TGT-DECISION | 与组合 CashMovement/交易事实重复 | 拆分 | fx conversion services/routes | trading records | 保存外部事实；核对后命令组合 owner 写 CashMovement |
| OWN-CUR-010 | `models/fx_conversion.py` | `FxConversionSubmission`、`FxConversionBrokerEvent` | 券商换汇提交和回报 | ARCHIVE-LEGACY | 真实外部写路径 | 退役 | broker FX services | broker FX status | 历史可达性已记录并冻结扩张；当前已隔离，后续归档或申请删除 |
| OWN-CUR-011 | `models/job.py` | `JobRun`、`JobStep` | 通用作业运行与步骤 | OWN-TGT-RUN | 与 DataRun、ResearchRun 状态重叠 | 改造 | `application/jobs.py`、`services/jobs.py` | jobs/research | 一对一映射 ProgramRun；Worker/读路径原子切换后删除 Job 模型与服务，不双写 |
| OWN-CUR-012 | `models/ledger.py` | `PortfolioLedgerSnapshot`、`FxRateLedgerSnapshot`、`AccountLedgerSnapshot`、`PositionLedgerSnapshot`、`PositionLotLedgerSnapshot` | 组合账本快照 | OWN-TGT-PORTFOLIO | 与实时 Position/Lot 是快照关系而非第二份当前事实 | 复用 | ledger snapshot services | performance/review | 明确 as_of/source；只按版本引用 |
| OWN-CUR-013 | `models/market.py` | `Market`、`Exchange`、`Instrument`、`InstrumentClassification`、`InstrumentIdentifier`、`CorporateAction`、`InstrumentTradingStatus`、`MarketCalendar`、`MarketSession`、`MarketRule` | 市场、证券身份和参考事件 | OWN-TGT-DATA | CorporateAction 与组合应用结果同名近义 | 复用 | market/instrument/corporate action services | research、portfolio、risk | 统一目录与来源；组合仅保存应用结果引用 |
| OWN-CUR-014 | `models/news.py` | `NewsSource`、`SourceDocument` | 新闻来源与来源文档 | OWN-TGT-DATA | 与 MaterialReference、Zotero 索引边界未分 | 拆分 | news/market import services | research event radar | 保留来源索引，研究 owner 创建材料引用 |
| OWN-CUR-015 | `models/news.py` | `NewsArticle`、`NewsInstrumentLink` | 新闻内容元数据与证券关联 | OWN-TGT-RESEARCH | 当前文章元数据被当作研究证据展示，但无 Evidence 语义 | 迁移 | news services | research overview | 创建 MaterialReference/Evidence 时只引用来源定位 |
| OWN-CUR-017 | `models/order.py` | `OrderPlan` | 订单计划与批准 | OWN-TGT-DECISION | 冒充建议和决定，且结构绑定订单 | 迁移 | order services/routes | trading plans | 迁为 AdjustmentProposal/Decision，不保留自动提交语义 |
| OWN-CUR-018 | `models/order.py` | `Order`、`Trade` | 订单与成交记录 | ARCHIVE-LEGACY | 模拟、Paper 与外部事实混合；Trade 与组合交易账本重叠 | 拆分 | order/broker services | orders/trading records | 已分类；模拟产物进 Quant，核对外部事实进 Decision，再写 Portfolio |
| OWN-CUR-019 | `models/policy.py` | `InvestmentPolicy` | 投资政策与组合约束 | OWN-TGT-PORTFOLIO | 与 Atlas 人类政策原文边界需保持引用 | 改造 | policy services | portfolio/risk/decision | 保存结构化目标政策及外部规则版本引用 |
| OWN-CUR-020 | `models/policy.py` | `RiskBudget` | 风险业务预算 | OWN-TGT-RISK | 风险预算是平台治理事实，技术快照由 WealthQuant 持有 | 改造 | RiskBudget/RiskCheck 可写 | dashboard/trading risk | M6.13 已删除旧技术快照 ORM；只保存稳定 WQ 引用与业务限制结果 |
| OWN-CUR-021 | `models/portfolio.py` | `Portfolio`、`Account`、`Position`、`PositionLot`、`TradeLotAllocation`、`CashMovement` | 组合、账户、持仓、批次、现金与分配 | OWN-TGT-PORTFOLIO | Position 当前值与 ledger snapshots、broker snapshots 可能重复 | 改造 | portfolio/corporate action/statement services | dashboard/trading/performance | 建立可信导入、追加/冲销、守恒和唯一当前事实 |
| OWN-CUR-022 | `models/portfolio.py` | `RiskRule`、`RiskCheckResult` | 风险规则与检查结果 | OWN-TGT-RISK | 物理位于 portfolio 且阻断偏订单；与 policy.RiskSnapshot 重叠 | 迁移 | risk services | risk/dashboard | 迁入风险聚合并改为限制平台动作 |
| OWN-CUR-023 | `models/rebalance.py` | `TargetPortfolio`、`TargetPosition`、`TargetPositionFactorExposure` | 目标组合与目标暴露 | OWN-TGT-PORTFOLIO | 目标政策与量化候选/建议边界不清 | 改造 | rebalance/policy services | portfolio/rebalance | 归入 InvestmentPolicy/TargetAllocation，量化只提供候选引用；旧策略贡献 ORM 已删除 |
| OWN-CUR-024 | `models/rebalance.py` | `RebalanceProposal`、`RebalanceLeg`、`RebalanceFxRequirement`、`RebalanceAdjustment` | 再平衡建议、腿和调整 | OWN-TGT-DECISION | 绑定 OrderPlan、批准和 FX 提交 | 迁移 | rebalance services | trading plans/risk | 迁为 AdjustmentProposal，移除订单依赖和自动执行 |
| OWN-CUR-026 | `models/review.py` | `PerformanceDaily` | 日度组合表现 | OWN-TGT-PORTFOLIO | 与 Review 表同文件导致复盘可能复制计算事实 | 迁移 | performance services | performance/reviews | 归组合计算；Review 只引用版本 |
| OWN-CUR-027 | `models/review.py` | `DailyReview`、`WeeklyReview`、`DrawdownReview`、`TradeReview`、`MonthlyReview`、`MistakeReview` | 多类复盘记录 | OWN-TGT-REVIEW | 缺统一 Review、Decision 引用和当时快照 | 改造 | review services | review workspace/dashboard | 建统一聚合并只读兼容历史表 |
| OWN-CUR-029 | `models/watchlist.py` | `Watchlist`、`WatchlistItem` | 关注列表与条目 | OWN-TGT-RESEARCH | WatchItem 与机会线索/Task 的边界需明确 | 改造 | watchlist services | research/instrument pool | 迁入 ResearchProject/WatchItem 或保留独立研究列表引用 |
| OWN-CUR-030 | `models/workflow.py` | `WorkflowRun`、`WorkflowTask`、`WorkflowApproval`、`WorkflowAuditEvent` | 已停写的工作流历史来源 | OWN-TGT-TASK | WorkflowRun 同时表达业务流程和程序状态；Approval 不能替业务决定 | 迁移 | 无运行时写入；`domain/run_migration.py` 仅生成离线计划 | 无产品消费者 | API/service/schema 已删；映射 Task/Confirmation/Timeline，自动步骤只关联可证明 ProgramRun，验证后删除 ORM 与表 |
| OWN-CUR-044 | `models/source_control.py` | `SourceControlConnection`、`SourceControlHealthObservation`、`SourceControlAuditEvent` | 平台来源授权配置、健康投影和审计 | OWN-TGT-DATA | 不得与 WealthQuant SourceStream、payload、Snapshot 或质量事实重叠 | 复用 | `application/source_control.py` | `/data/sources`、Data Worker | M6.18B 已拆入普通平台库；来源执行只经 QuantGateway |

| OWN-CUR-045 | `models/program_run.py` | `ProgramRunRecord` | 宿主执行请求、输入/环境快照、五态及嵌入 attempt | OWN-TGT-RUN | 不存量化算法状态，不与旧 JobRun 双写 | 复用 | `application/program_runs.py` | `/program-runs` 本人分页、`/{run_id}/console` 安全详情及 `/events` 脱敏事件 | S06 已接容器隔离、取消/回收审计，保留既有 Worker 与同表发件箱；S07—S08 已实现保存、读取与恢复；S09 用创建时间索引接通控制台，不改运行终态 |
| OWN-CUR-046 | `models/fixed_data.py` | `FixedDataAccessReference` | 固定技术版本的平台授权、标签与标准产品引用 | OWN-TGT-PLATFORM | 不保存 Schema、正文、分区索引、来源采集或修订事实；授权引用 ID 不能冒充 DataVersionId | 复用 | `application/fixed_data.py` 的受信任宿主登记，无浏览器 writer | `/data/versions` 列表、详情与有界预览 | P02-S03 已将公共准备结果在运行接收事务登记为精确版本及受管目录引用；原始计划正文由公共 ArtifactStore 保存，不复制技术目录 |
| OWN-CUR-047 | `models/input_configuration.py` | `InputConfiguration`、`InputDatasetBinding` | 精确来源与公共定义选择的不可变宿主配置及已完成 Dataset 的宿主引用 | OWN-TGT-PLATFORM | configuration_hash 属于宿主业务契约，不是 Dataset/Snapshot 身份；技术 Dataset 继续只由 WealthQuant 写入 | 复用 | `application/input_configuration.py` 校验、去重和审计 | `/data/input-configurations` 本人列表、授权回读及检查投影 | S04 已实现配置冻结；S05 只读投影公共血缘、内容验真和本人影响绑定，不持久化第二份质量事实；S04 补全经公共固定输入桥接复用同一 Worker，0136 只登记依赖版本引用和 Dataset 关联，不复制技术事实；S05 冻结公共策略、原样投影 readiness 并复用 Worker 验证，0137 只增加本人消费索引；标签成熟/PIT 与模型策略用途另行准入 |
| OWN-CUR-048 | `models/factor_comparison.py` | `FactorComparisonView` | 本人有序固定运行对的筛选条件、研究判断与清单引用 | OWN-TGT-PLATFORM | 原固定评估技术制品归 WealthQuant | 复用 | `application/factor_comparison.py` 验权后保存 | `/factor-comparisons/views` 及两份原制品验真后的视图回读 | P03-S06 新增 0138 视图表，技术指标仍从原制品读取 |
| OWN-CUR-049 | `models/strategy_version.py` | `StrategyVersion` | 本人策略固定版本、制品登记和可用状态 | OWN-TGT-PLATFORM | WealthQuant 拥有公开技术引用及其摘要算法 | 复用 | `application/strategy_versions.py` 验证归属后登记及变更启停 | `/strategy-versions` 及受管目录验真 | P04-S01 新增 0139，持久化安装回执、启停修订号和审计引用 |
| OWN-CUR-050 | `models/strategy_application.py` | `StrategyExecutionApplication` | 本人执行申请、计划和实际固定输入 | OWN-TGT-PLATFORM | WealthQuant 拥有 Dataset、PortfolioView 技术身份与 Runner | 复用 | `application/strategy_applications.py` 复核授权和预检摘要后保存 | `/strategy-applications` 与后续同一宿主用例的派发前重验 | P04-S02 新增 0140，申请与技术运行分别持有 |
| OWN-CUR-051 | `models/strategy_comparison.py` | `StrategyComparisonReview` | 本人有序运行对、比较摘要、复核结论及理由 | OWN-TGT-PLATFORM | WealthQuant 拥有固定回测技术制品与原生绩效 | 复用 | `application/strategy_comparison.py` 核对两份制品后按版本更新并审计 | ProgramRun 的策略比较与人工复核入口 | P04-S07 新增 0141，人工复核与策略运行分别持有 |
| OWN-CUR-052 | `models/model_experiment.py` | `ModelExperiment` | 本人研究用途、固定模型实验规格、区间与技术摘要引用 | OWN-TGT-PLATFORM | WealthQuant 提供切分、ModelSpec 和模型制品的技术身份 | 复用 | `application/model_experiments.py` 验权、预检和幂等固化 | `/model-experiments`，`/quant/experiments` | P05-S01 新增 0142，保存业务记录及审计；P05-S02 沿用 ProgramRun 接收模型及预测引用，公共制品正文归 WealthQuant；P05-S03 另存开发验证执行及公开证据投影 |
| OWN-CUR-053 | `models/model_comparison.py` | `ModelComparison` | 本人有序验证对照、比较口径摘要和登记时间 | OWN-TGT-PLATFORM | WealthQuant 拥有原生切分、模型、预测和统计制品 | 复用 | `application/model_comparisons.py` 复核本人授权和固定引用 | `/model-comparisons`，`/quant/experiments?view=compare` | P05-S04 新增 0143，只保存 ProgramRun 引用与宿主比较身份 |
| OWN-CUR-054 | `models/strategy_model_decision.py` | `StrategyModelDecision` | 本人策略版本的模型采用、暂停、退役、回滚与理由 | OWN-TGT-PLATFORM | WealthQuant 拥有模型、预测和技术 Registry | 复用 | `application/model_adoptions.py` 核对源码、本人制品和决定修订 | `/strategy-versions/{version_id}/model-decisions`，`/quant/strategies` | P05-S05 以 0144 保存追加式人工决定，原生内容仍从原制品读取 |
| OWN-CUR-055 | `models/automation_plan.py` | `AutomationPlan`、`AutomationOccurrence` | 本人计划时窗、固定输入引用、启停修订、触发记录和实际派发关联 | OWN-TGT-TASK | WealthQuant 提供交易日历、Dataset 与就绪事实 | 复用 | `application/automation_plans.py` | `/automation-plans`，`/quant/strategies` | 0145 保存固定规格，0146 保存原计划日、错过及实际派发信息，ProgramRun 仍单独持有执行状态 |
| OWN-CUR-056 | `models/research_project.py` | `ResearchProject`、`ResearchReference` | 本人项目、可得时间、外部材料定位、原运行摘要及撤回记录 | OWN-TGT-RESEARCH | 外部材料归来源，原生量化结果归 WealthQuant | 复用 | `application/research_projects.py` | `/research/projects`、`/research/materials` | P07-S01 保存研究引用，P07-S02 已沿用引用身份、可得时间和授予状态 |
| OWN-CUR-057 | `models/research_judgment.py` | `ResearchEvidence`、`ResearchHypothesis` | 本人证据、假设期限与处置版本 | OWN-TGT-RESEARCH | 来源定位与制品身份继续沿用正式引用 | 复用 | `application/research_judgments.py` | `/research/projects/[projectId]` | P07-S02 保存人工陈述、处置依据、时间和版本链，S03 消费稳定 ID |
| OWN-CUR-058 | `models/research_synthesis.py` | `ResearchConclusion`、`ResearchEventCandidate` | 私有项目结论版本、事实回链、人工复核及失效 | OWN-TGT-RESEARCH | 来源事实与技术制品继续沿用既有引用 | 复用 | `application/research_synthesis.py` | `/research/projects/[projectId]`、`/research/events` | P07-S03 固定研究材料和判断，保持投资决定与账本独立 |
| OWN-CUR-059 | `models/portfolio_opening.py` | `PortfolioOpeningFact` | 本人真实账户期初及修正版本、凭据和确认人 | OWN-TGT-PORTFOLIO | 账户、持仓、现金与批次为现有当前投影 | 复用 | `application/portfolio_opening.py` | `/portfolio/accounts`、`/portfolio/positions` | P07-S04 追加期初版本，与原现金和批次回链 |
| OWN-CUR-060 | `models/external_fact.py` | `ExternalFactImport` | 原始离线账单、来源哈希、复核差异及归一化事实 | OWN-TGT-DECISION | 已接离线外部事实，正式 Decision 另行交付 | 复用 | `application/external_facts.py` | `/decisions/external-facts`、`/decisions/reconciliation` | P07-S05 保留批次以及当前复核依据 |
| OWN-CUR-061 | `models/external_fact.py` | `ExternalLedgerPosting` | 外部事实的确认、成本分配及冲销回执 | OWN-TGT-PORTFOLIO | 真实余额、持仓及批次继续存于当前账本模型 | 复用 | `application/external_facts.py` | `/decisions/reconciliation`、组合账户和持仓 | P07-S05 追加不可变回执并更新可重建的当前账本 |
| OWN-CUR-062 | `models/portfolio_valuation.py` | `PortfolioValuationRecord` | 真实账户估值口径、账本版本与精确市场数据引用 | OWN-TGT-PORTFOLIO | 原生状态及估值由 WealthQuant 公共契约生成 | 复用 | `application/portfolio_valuation.py` | `/portfolio/performance` | P07-S06 保存不可变业务回执，账户账本只读 |
| OWN-CUR-063 | `models/portfolio_risk.py` | `PortfolioRiskAssessment`、`PortfolioRiskException` | 真实组合风险业务阈值及限期例外 | OWN-TGT-RISK | 原生数值仍由唯一 Gateway 和既有 ProgramRun 返回 | 复用 | `application/portfolio_risk.py` | `/risk/exposures`、`/risk/exceptions` | S08 保存冻结输入、风险运行引用及人工处置 |
| OWN-CUR-064 | `models/adjustment_proposal.py` | `AdjustmentProposal` | 冻结的本人组合调整建议及运行引用 | OWN-TGT-DECISION | WealthQuant 生成目标权重、技术风险与线性成本 | 复用 | `application/adjustment_proposals.py` | `/decisions/proposals` | S09 保存固定候选业务引用和摘要，S10 重新核对适用性后登记正式人工决定 |
| OWN-CUR-065 | `models/investment_decision.py` | `Decision` | 本人正式投资决定、冻结证据与处置履历 | OWN-TGT-DECISION | 原估值、风险、研究及量化事实只读引用 | 复用 | `application/investment_decisions.py` | `/decisions/records` | S11 用决定 ID 和冻结摘要关联已发生外部事实 |
| OWN-CUR-066 | `models/decision_outcome.py` | `DecisionOutcome`、`DecisionOutcomeTrade` | 决定结果核验及外部成交归属 | OWN-TGT-DECISION | 原成交、确认和冲销由外部事实 owner 写入 | 复用 | `application/decision_outcomes.py` | `/reviews/decisions` | 复盘与行动随每份冻结核验登记，S12 串联代表性回放 |

## 重叠事实消除清单

| 冲突 ID | 重叠事实 | 当前来源 | 最终 owner | 消除规则 | 阻断任务 |
| --- | --- | --- | --- | --- | --- |
| OVERLAP-01 | 当前持仓与持仓快照 | Position/PositionLot、LedgerSnapshot、broker snapshot | OWN-TGT-PORTFOLIO | Position/Lot 是当前权威事实；Snapshot 只读冻结；broker 输入只作外部候选 | 见[开发计划](wealth-os-development-plan.md) |
| OVERLAP-02 | 交易与外部成交 | Trade、BrokerStatementEntry、CorporateActionLedgerEvent、CashMovement | OWN-TGT-DECISION → OWN-TGT-PORTFOLIO | Decision 保存外部事实与核对；组合 owner 以幂等 command 追加交易/现金/公司行动结果 | 见[开发计划](wealth-os-development-plan.md) |
| OVERLAP-03 | 研究证据 | SourceDocument/NewsArticle、ResearchRun/Artifact、前端 evidence record | OWN-TGT-RESEARCH | 数据保存来源定位，量化保存运行产物，研究 owner 保存 Evidence 与引用 | 见[开发计划](wealth-os-development-plan.md) |
| OVERLAP-04 | 风险结果 | RiskSnapshot、RiskCheckResult、RiskBudget、strategy health | OWN-TGT-RISK | 组合和量化提供版本输入；风险 owner 保存统一结果、事项和例外 | 见[开发计划](wealth-os-development-plan.md) |
| OVERLAP-05 | 建议与决定 | RebalanceProposal、OrderPlan、WorkflowApproval、OptimizationRun | OWN-TGT-DECISION | 候选计算、建议、本人决定和流程确认分对象保存，任何 approval 不自动生成执行 | 见[开发计划](wealth-os-development-plan.md) |
| OVERLAP-06 | 绩效与复盘 | PerformanceDaily、ledger snapshots、Daily/Monthly/TradeReview | OWN-TGT-PORTFOLIO / OWN-TGT-REVIEW | 组合保存数值与归因版本；Review 只保存引用、评价和行动 | 见[开发计划](wealth-os-development-plan.md) |
| OVERLAP-07 | 业务任务与程序运行 | WorkflowTask/Run、JobRun/Step；旧 DataTaskRun/Attempt 与 ResearchRun 已退役 | OWN-TGT-TASK / OWN-TGT-RUN | Task 保存人的推进；ProgramRun 保存执行证据；领域 run 只保存稳定结果引用；旧 Workflow/Job 完成一次性切换后删除 | 见[开发计划](wealth-os-development-plan.md) |
| OVERLAP-08 | 数据来源与连接 | SourceControlConnection/HealthObservation、BrokerConnection/Credential；旧数据 Source/Connector/Health 已退役 | OWN-TGT-DATA / OWN-TGT-CONNECTION | WealthOS 只保存来源授权配置和健康投影；Connection 保存授权能力和通用健康；broker 写连接不迁入目标 | 见[开发计划](wealth-os-development-plan.md) |
| OVERLAP-09 | 审计与活动 | AuditLog、WorkflowAuditEvent、SourceControlAuditEvent；旧数据 ControlAuditEvent/SourceConfigurationAuditEvent 已退役 | 各来源 owner；OWN-TGT-PLATFORM 只建索引 | 来源审计不可搬移或改写；平台 ActivityEvent 保存定位摘要和权限 | 见[开发计划](wealth-os-development-plan.md) |

## 校验

```bash
python3 scripts/verify_wealth_os_fact_ownership.py
```

校验器扫描 `apps/api/app/models/` 中直接继承 `Base` 的当前平台 ORM；M6.18C 后不再扫描或允许 `DataPlatformBase`，已退役数据 ORM 的历史证据由 M6.18C 文档和 M0 台账承接。每个当前 ORM 类必须各出现且只出现一次；同时检查目标 owner ID 唯一、必需事实组齐全、Connection/AI 明确标记缺失、Decision/Task/ProgramRun 明确标记部分且不得由相邻旧模型冒充、所有当前映射引用合法 owner 或 `ARCHIVE-LEGACY`，并验证写入口、只读投影、处置与迁移任务不为空。
