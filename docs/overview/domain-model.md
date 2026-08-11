# 领域模型

类型：稳定领域设计
状态：维护中
最后核验：2026-08-11
权威范围：目标聚合、事实归属、核心关系、状态分层和跨域不变量

## 聚合目录

| 领域 | 聚合根 | 关键子对象 |
| --- | --- | --- |
| 数据 | DataAsset、Source、DatasetSnapshot | DataRun、QualityIssue、AssetRelease、LineageEdge |
| 研究 | ResearchProject | MaterialReference、Evidence、Hypothesis、ResearchConclusion |
| 量化 | QuantProject、StrategyVersion、FactorVersion | Experiment、BacktestRun、ModelEvaluation、Artifact |
| 组合 | Portfolio、Account | Position、CashBalance、Transaction、ValuationSnapshot、PerformanceSnapshot |
| 政策 | InvestmentPolicy | TargetAllocation、Constraint、RiskBudget |
| 风险 | RiskDefinition、RiskSnapshot | RiskMetric、RiskIssue、ScenarioResult |
| 建议 | AdjustmentProposal | ProposalItem、ProposalEvidence、ImpactEstimate |
| 决策 | Decision | DecisionItem、DecisionEvidence、DecisionOutcome |
| 外部事实 | ExternalFactImport | ManualExecutionRecord、ExternalTradeFact、ReconciliationIssue |
| 复盘 | Review | ReviewItem、AttributionFinding、ImprovementAction |
| 任务 | Task | TaskRelation、WaitingReason、RecoveryAction |
| 运行 | ProgramRun | RunStep、Finding、ArtifactReference、Checkpoint |
| 连接 | Connection | Capability、AuthorizationReference、HealthCheck、SyncCursor |
| AI | AIRequest | AICandidate、Citation、HumanDisposition、PromptVersion |

数据库中暂存的旧表和类不等于目标聚合。迁移与退役顺序由[开发主计划](../project/wealth-os-development-plan.md)管理。

## 关键关系

```text
DataAsset -> DatasetSnapshot -> Experiment/BacktestRun
ResearchProject -> Evidence -> Hypothesis -> ResearchConclusion
Portfolio -> ValuationSnapshot -> RiskSnapshot
InvestmentPolicy + Portfolio + RiskSnapshot -> AdjustmentProposal
ResearchConclusion + ModelEvaluation + AdjustmentProposal -> Decision
Decision -> DecisionItem -> ManualExecutionRecord/ExternalTradeFact
Decision + ExternalTradeFact + historical snapshots -> Review
Review -> ImprovementAction -> Task
Task -> ProgramRun -> ArtifactReference
```

箭头表示引用或输入，不表示下游对象拥有上游事实。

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

### 外部事实与对账

- 导入先预览后应用，使用文件哈希、来源 ID 和幂等键去重。
- 模糊证券或执行匹配只能生成候选，不能静默落库。
- 部分执行、计划外交易和未匹配事实必须保留。
- 对账完成后通过 Task 触发组合、绩效和风险重算。

### 任务与 AI

- Task 完成不等于其关联的业务对象获得批准。
- ProgramRun 成功只表示程序契约完成，不表示结果有效。
- AICandidate 永远不是业务事实；接受后创建的也只是相应业务草稿。
- AI 不能改变金额、风险、批准或外部执行状态。
