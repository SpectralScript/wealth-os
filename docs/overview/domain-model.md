# 领域模型

类型：稳定领域设计
状态：维护中
最后核验：2026-08-13
权威范围：目标聚合、事实归属、核心关系、状态分层和跨域不变量

## 聚合目录

| 领域 | 聚合根 | 关键子对象 |
| --- | --- | --- |
| 数据 | DataAsset、Source、DatasetSnapshot | DataRun、QualityIssue、AssetRelease、LineageEdge |
| 研究 | ResearchProject | MaterialReference、Evidence、Hypothesis、ResearchConclusion |
| 量化 | QuantProject、StrategyVersion、FactorVersion、ModelVersion | FeatureSnapshot、UniverseSnapshot、LabelDefinition、Experiment、BacktestRun、ModelEvaluation、PredictionSnapshot、RiskPrediction、ContextSignal、Artifact |
| 组合 | Portfolio、Account | Position、CashBalance、Transaction、ValuationSnapshot、PerformanceSnapshot |
| 政策 | InvestmentPolicy | TargetAllocation、Constraint、RiskBudget |
| 风险 | RiskDefinition、RiskSnapshot | RiskMetric、RiskIssue、ScenarioResult |
| 智能事件 | StructuredEvent、HumanInsight | EventFact、Assessment、EvidenceLocator、Falsification、Expiry、HumanDisposition |
| 建议 | AdjustmentProposal、DecisionCandidate、PaperPortfolio | ProposalItem、ProposalEvidence、ImpactEstimate、EligibilityResult、ConfidenceResult、RiskUnit、ConstraintResult |
| 决策 | Decision | DecisionItem、DecisionEvidence、DecisionOutcome |
| 外部事实 | ExternalFactImport | ManualExecutionRecord、ExternalTradeFact、ReconciliationIssue |
| 复盘 | Review | ReviewItem、AttributionFinding、ImprovementAction |
| 任务 | Task | TaskRelation、WaitingReason、RecoveryAction |
| 运行 | ProgramRun | RunStep、Finding、ArtifactReference、Checkpoint |
| 连接 | Connection | Capability、AuthorizationReference、HealthCheck、SyncCursor |
| AI | AIRequest | AICandidate、Citation、HumanDisposition、PromptVersion、AgentRunReference |

数据库中暂存的旧表和类不等于目标聚合。迁移与退役顺序由[开发计划](../project/wealth-os-development-plan.md)管理。

## 关键关系

```text
DataAsset -> DatasetSnapshot -> Experiment/BacktestRun
DatasetSnapshot -> FeatureSnapshot/UniverseSnapshot -> ModelVersion -> PredictionSnapshot/ContextSignal
ResearchProject -> Evidence -> Hypothesis -> ResearchConclusion
MaterialReference -> StructuredEvent -> ResearchProject/DecisionCandidate
HumanInsight -> ResearchProject/RiskIssue/DecisionCandidate
Portfolio -> ValuationSnapshot -> RiskSnapshot
InvestmentPolicy + Portfolio + RiskSnapshot -> AdjustmentProposal
ResearchConclusion + ModelEvaluation + PredictionSnapshot + AdjustmentProposal -> DecisionCandidate + PaperPortfolio -> Decision
Decision -> DecisionItem -> ManualExecutionRecord/ExternalTradeFact
Decision + ExternalTradeFact + historical snapshots -> Review
Review -> ImprovementAction -> Task
Task -> ProgramRun -> ArtifactReference
```

箭头表示引用或输入，不表示下游对象拥有上游事实。

## 行情对象与个人自选

- 证券目录登记股票、ETF、基金、债券等对象。对象角色和直接交易资格分别记录，交易资格取自已登记的对象类型。
- 行业、题材和自定义板块描述证券的成员关系。行业和题材保留各自分类口径与成分时点，自定义板块使用用户维护的股票分组。证券资料中的上市板别来自每日受管股票名录。
- 指数提供独立的度量序列。已发布指数保留编制方类型，自定义股票分组关联现有等权指数。行情、资金、情绪、技术指标和因子在适用的对象详情或市场分析中读取，量化计算复用 WealthQuant。
- 自选是账号与对象的收藏关系，身份由对象类型和代码共同确定。默认自选股沿用已有股票跟踪记录，股票分组轮动使用用户明确创建的自定义板块。

## 中低频量化对象最小语义

第一代目标链路使用现有聚合，不另建平行“交易系统”状态。关键对象至少保存：

| 对象 | 最小语义 |
| --- | --- |
| UniverseSnapshot | `as_of`、规则版本、证券成员、入选/排除原因、可交易状态、来源 Snapshot |
| FeatureSnapshot | `as_of/known_at`、Universe、特征集版本、处理步骤、质量、输入 DatasetSnapshot |
| LabelDefinition | 5/20/40 日周期、模拟进入时点、退出估值时点、基准/行业口径、MAE/分位定义 |
| PredictionSnapshot | 模型原始输出、周期、排名/收益目标、校准、适用范围、ModelVersion |
| RiskPrediction | `PredictedVol20`、`PredictedMAE20`、`PredictedReturnQ10_20`、流动性和拥挤风险 |
| ContextSignal | MarketState、StyleState、IndustryState、证据、稳定性和适用时点 |
| ModelEvaluation | Walk-Forward 窗口、全部 trial、样本外指标、成本压力、参数敏感性、市场状态分解 |
| ConfidenceResult | DataQuality、ModelAgreement、RegimeSupport、ModelStability、OODAdjustment 及组合结果 |
| DecisionCandidate | 四层门控结果、机会/风险分解、建议分类、RiskUnit、下一项人工动作和失效条件 |
| PaperPortfolio | 输入候选、约束、目标风险单元、模拟权重、换手/成本、前一版本和差异 |

### StructuredEvent

StructuredEvent 将来源事实与模型判断分开。最小字段包括 `event_type`、`entities`、`published_at/available_at`、`facts[]`、`assessment`、`risk_flags[]`、`affected_factors[]`、`falsification[]`、来源定位、内容哈希和抽取版本。`facts[]` 的每个值必须带原文证据片段或稳定 locator；`assessment` 才可以包含 direction、materiality、novelty、certainty 和 horizon。

第一代事件枚举为 `EARNINGS`、`ORDER_DEMAND`、`CAPEX`、`PRODUCT_TECH`、`POLICY_REGULATION`、`FINANCING_MA`、`GOVERNANCE`、`LEGAL_RISK` 和 `SUPPLY_CHAIN`。事件可派生 `event_positive_score`、`event_negative_score`、`earnings_surprise`、`one_off_risk`、`policy_support`、`regulatory_risk`、`capex_signal`、`order_signal` 和 `technology_signal`，按 `EventFeature_t = InitialScore * exp(-days_since_event / half_life)` 衰减；派生值不能覆盖原事件。

### HumanInsight

HumanInsight 至少保存 `insight_id`、symbol/industry/topic、`created_at`、`insight_type`、direction、strength、confidence、horizon、evidence、causal_chain、falsification、`expires_at`、`review_date`、author 和 status。类型覆盖 Data Correction、Event Interpretation、Structural Hypothesis、Risk Veto 和 Model Proposal。

Data Correction 可以生成带审计的数据修正候选，其余类型不修改原始数据或机器特征。人工 overlay 保存机器原值、人工调整和决策层结果三者，例如 `DecisionFundamental = MachineFundamental + HumanQualityOverlay`；负面洞察可以降低风险预算或禁止增加，正面洞察只提高研究优先级或有限调整置信度。系统应跟踪 overlay 后结果、人工判断校准度、主题命中率和正负不对称性；只有同类洞察积累到足够一致的历史后，才可提议独立 Meta Model。

### 建议分类与 RiskUnit

| 建议分类 | 目标 RiskUnit | 语义 |
| --- | ---: | --- |
| `SYSTEM_HALT` | 0 | 系统、数据或生产版本不可用 |
| `BLOCK` | 0 | 证券不具备资格 |
| `RESEARCH` | 0 | 重要信息仍待确认 |
| `WAIT` | 0 | 条件不足 |
| `PAPER_WATCH` | 0 | 只进入纸面跟踪 |
| `REVIEW_ENTRY` | 0.25 | 请求人工评估初始风险暴露 |
| `HOLD_REVIEW` | 当前值 | 原逻辑尚未失效 |
| `REVIEW_INCREASE` | 0.50—1.00 | 新确认信息支持人工复核增加风险 |
| `NO_INCREASE` | 不提高 | 机会仍在但风险上升 |
| `REVIEW_REDUCE` | 下调 | 逻辑或风险恶化 |
| `EXIT_CANDIDATE` | 0 | 假设明显失效 |

RiskUnit 乘以用户预先批准的单标的最大风险预算，才得到纸面目标风险；它永远不是实际账户仓位百分比。

## 状态分层

### 对象治理状态

适用于假设、结论、模型版本、建议、决定等可审批对象：

```text
DRAFT -> CANDIDATE -> VALIDATED -> APPROVED
                       |             |
                       v             v
                    REJECTED     SUPERSEDED
```

不同对象可以只使用其中适用的子集，但含义不得改变。

### Task 状态

```text
OPEN -> IN_REVIEW -> WAITING_HUMAN -> COMPLETED
  |         |             |
  +------> BLOCKED <-------+
  +------> CANCELLED
```

### ProgramRun 状态

```text
QUEUED -> RUNNING -> SUCCEEDED
              |----> FAILED
              |----> CANCELLED
```

业务状态、确认状态、连接健康和数据质量分别定义，不能复用上述枚举仅为了减少字段。

## 核心不变量

### 数据

- 所有生产读取固定具体 Snapshot/Release，不读取含义漂移的“最新数据”。
- `as_of` 表示事实适用时间，`known_at` 表示系统已知时间，两者不得互换。
- 发布只推进已通过质量策略的不可变版本。

### 研究与量化

- Evidence 必须定位来源，并说明支持/反对对象。
- ResearchConclusion 不自动成为 Decision。
- BacktestRun 冻结数据、代码、参数、环境、费用、日历和基准。
- 模型晋级必须是显式人工行为，历史运行不可被新政策改写。
- ContextSignal、PredictionSnapshot、RiskPrediction、DecisionCandidate 和 PaperPortfolio 分开版本化；路由、可靠度、模型一致性和 OOD 调整不能覆盖单模型原始输出。
- HumanInsight 不修改 FeatureSnapshot 或模型输出；它以带期限、证据和证伪条件的 overlay 参与研究、风险或候选解释。

### 组合与风险

- 现金、持仓和交易使用 Decimal 与明确币种，不用二进制浮点保存权威金额。
- 已确认交易事实通过追加或冲销修正，不原地覆盖。
- 估值和风险结果必须保存时间点、价格/汇率来源和模型版本。
- 汇总金额必须能回算到账户和底层事实。

### 建议与决策

- AdjustmentProposal 是建议，不是订单。
- Decision 必须保存当时引用的证据版本和人工理由。
- 已批准 Decision 只能撤回或被新版本取代，不能静默编辑。
- 系统不会从 Decision 生成券商写请求。
- DecisionCandidate 的 `SYSTEM_HALT/BLOCK/RESEARCH/WAIT/PAPER_WATCH/REVIEW_*` 等值属于建议分类，不复用对象治理、Task、ProgramRun、DecisionOutcome 或外部执行状态。
- RiskUnit 只用于比较纸面或建议风险，不等同于真实账户仓位；进入、保持和退出的滞回阈值由版本化规则定义并需人工采用。

### 外部事实与对账

- 导入先预览后应用，使用文件哈希、来源 ID 和幂等键去重。
- 模糊证券或执行匹配只能生成候选，不能静默落库。
- 部分执行、计划外交易和未匹配事实必须保留。
- 对账完成后通过 Task 触发组合、绩效和风险重算。

### 任务与 AI

- Task 完成不等于其关联的业务对象获得批准。
- ProgramRun 成功只表示程序契约完成，不表示结果有效。
- AICandidate 永远不是业务事实；接受后创建的也只是相应业务草稿。
- AgentRun 是独立 WealthAgent 进程的技术事实；WealthOS 只保存稳定引用和校验结果，AgentRun 成功不自动创建或接受 AICandidate。
- AI 不能改变金额、风险、批准或外部执行状态。
