# WealthOS 当前实现映射

类型：代码事实快照
状态：维护中
最后核验：2026-08-11
权威范围：当前代码到最终 WealthOS 产品模块的复用、改造、缺失和隔离判断

本文只描述代码现状，不定义最终产品。产品目标见[平台总览](../overview/wealth-os-platform.md)，未来任务见[开发主计划](wealth-os-development-plan.md)，逐项需求见[需求追踪矩阵](wealth-os-requirement-traceability.md)。

## 核验基线

- 分支：`codex/scaffold-wealth-os`。
- API router：`apps/api/app/main.py:177..206` 当前装配 30 组 router。
- Web 页面：`apps/web/src/app/` 当前包含 42 个 `page.tsx` 和 1 个公开 route handler。
- Web feature：auth、dashboard、data-platform、market、research、review、settings、trading、workflows。
- 自动测试：124 个 API `test_*.py`，57 个 Web `*.test.ts(x)` 文件。
- 当前一级导航事实：`apps/web/src/components/layout/main-navigation.ts` 仍为今日、工作流、市场、研究、证券、量化、组合、风险、决策与复盘、学习、系统。

测试数量和路径是核验日快照；实施时必须重新运行 `rg`/`find` 核对。

## 成熟度定义

| 代码 | 含义 | 实施策略 |
| --- | --- | --- |
| STRONG | 领域、API、页面或测试已形成较完整能力 | 优先复用，补产品语义和入口 |
| PARTIAL | 存在相邻能力，但对象、状态、入口或异常闭环不完整 | 先设计兼容映射，再增量改造 |
| MISSING | 没有可作为目标事实所有者的实现 | 新建最小纵向切片 |
| MISALIGNED | 能力存在，但与最终产品边界或信息架构冲突 | 冻结扩展，迁移可用事实，隔离/退役旧路径 |

## 产品模块映射

### 工作台（HOME）：PARTIAL

当前锚点：

- `apps/api/app/application/dashboard_projection.py`
- `apps/api/app/api/v1/dashboard.py`
- `apps/web/src/features/dashboard/`
- `apps/web/src/app/(main)/dashboard/page.tsx`

可复用：组合摘要、任务/运行摘要、部分数据与风险投影。

主要差距：目标入口应为 `/home`；没有正式全局收件箱、最近工作、保存视图和统一待处理语义；当前投影依赖 Workflow/交易结构。

处置：通过新 Home read model 渐进替换，保留 `/dashboard` 临时跳转，不在工作台复制业务编辑能力。

### 数据管理（DATA）：STRONG

当前锚点：

- `apps/api/app/domain/data/`
- `apps/api/app/application/data/`
- `apps/api/app/api/v1/data_platform.py`
- `apps/web/src/features/data-platform/`
- `apps/web/src/app/(main)/data/`

可复用：DataAsset、Source/Stream、DataRun/TaskRun/Attempt、RawObject、canonical、Quality、Snapshot/Release、PIT、QueryReceipt、lineage、automation 和影响投影。

主要差距：缺少面向普通用户的通用文件导入/字段映射/对象匹配闭环；Zotero 资料索引未形成；Source 业务配置与通用 Connection 授权尚未分离；部分术语仍来自旧数据平台工程视角。

处置：不重写数据核心；用 P02-G02/P02-G05 纵向补齐导入和产品入口。

### 投资研究（RES）：PARTIAL

当前锚点：

- `apps/api/app/models/research.py`
- `apps/api/app/models/news.py`
- `apps/api/app/models/watchlist.py`
- `apps/api/app/application/research_*.py`
- `apps/api/app/api/v1/research_*.py`
- `apps/web/src/features/research/`

可复用：ResearchRun、RunArtifact、新闻、来源文档、自选列表、研究数据上下文、因子发布和现有工作区投影。

主要差距：没有 ResearchProject、MaterialReference、Evidence、Hypothesis、ResearchConclusion 的正式事实模型；当前“证据与假设”主要是运行上下文展示，不足以承担研究治理；缺少 Zotero/Obsidian 连接。

处置：先建新研究聚合与兼容引用，不把 ResearchRun 直接改名冒充 ResearchProject。

### 量化分析（QNT）：STRONG/PARTIAL

当前锚点：

- `apps/api/app/models/strategy.py`
- `apps/api/app/models/backtest.py`
- `apps/api/app/models/research.py`
- `apps/api/app/application/strategy_*.py`
- `apps/api/app/application/backtest_projections.py`
- `apps/api/app/api/v1/strategies.py`、`backtests.py`、`research_runs.py`
- `apps/web/src/features/research/`

可复用：Strategy/Version、FactorDefinition/Release、StrategyRun、BacktestRun/Report、walk-forward、模型晋级、健康检查、隔离研究运行与产物。

主要差距：缺少 QuantProject 和通用 Experiment；运行比较的可比性仍散落；量化一级入口与研究 workspace 混合；部分生命周期以 Paper/交易准入为目标，必须改为“已采用模型作为决策输入”。

处置：保留数值与复现能力，重组对象和 IA，删除交易晋级语义。

### 组合管理（PTF）：STRONG/PARTIAL

当前锚点：

- `apps/api/app/models/portfolio.py`、`ledger.py`、`policy.py`、`rebalance.py`
- `apps/api/app/application/performance_data.py`、`rebalance.py`
- `apps/api/app/api/v1/portfolios.py`、`policies.py`、`rebalance.py`
- `apps/web/src/features/trading/`

可复用：Portfolio、Account、Position/Lot、CashMovement、账本快照、InvestmentPolicy、TargetPortfolio、绩效、归因、优化和 RebalanceProposal。

主要差距：资金目标不完整；入口和 client 仍命名为 trading；建议模型与 OrderPlan 绑定过深；首次可信组合导入不是自然主路径。

处置：先建立可信组合和只读/手工事实，再把 RebalanceProposal 改造成不依赖订单的 AdjustmentProposal 语义。

### 风险管理（RSK）：STRONG/PARTIAL

当前锚点：

- `apps/api/app/models/policy.py` 中 RiskBudget/RiskSnapshot
- `apps/api/app/models/portfolio.py` 中 RiskRule/RiskCheckResult
- `apps/api/app/application/risk_data.py`
- `apps/api/app/api/v1/risk.py`、`risk_budgets.py`
- `apps/web/src/features/trading/`

可复用：组合暴露、预算、部分市场/流动性/情景指标、规则检查和数据证据。

主要差距：投资论点风险、模型风险治理、警报去重/静默/恢复、例外生命周期和跨模块影响关系不完整；风险阻断当前偏向订单提交，应迁移为限制建议批准、决策或数据发布等平台动作。

### 投资决策（DEC）：MISSING/PARTIAL

相邻锚点：

- `apps/api/app/models/rebalance.py`
- `apps/api/app/models/order.py`
- `apps/api/app/models/workflow.py` 中 WorkflowApproval
- `apps/web/src/features/trading/`

可迁移：建议计算、风险检查、审批记录、计划/实际差异和外部成交事实的部分数据。

主要差距：没有 Decision/DecisionItem/DecisionEvidence/DecisionOutcome 聚合；现有 OrderPlan/Order/Trade 以交易执行为中心，不符合最终产品；没有机会管理、证据完整性、选项比较、决策快照和外部手工交接模型。

处置：新建 Decision 领域，不在 Order 模型上继续叠加产品语义。历史订单只读迁移为外部事实或档案。

### 复盘（REV）：PARTIAL

当前锚点：

- `apps/api/app/models/review.py`
- `apps/api/app/application/reviews.py`、`review_workspace.py`、`performance_data.py`
- `apps/api/app/api/v1/reviews.py`
- `apps/web/src/features/review/`

可复用：日/周/月、交易、回撤、错误复盘，绩效和归因结果。

主要差距：没有统一 Review 聚合与 Decision 引用；“当时可知”快照、过程归因、反事实、模型回看、事件复盘和改进行动到 Task 的闭环不完整。

处置：保留历史具体 review 表只读兼容，先建立统一 read model，再决定合并或迁移。

### AI 助手（AI）：MISSING

当前锚点：没有正式 AI router、Gateway、模型或前端 feature。研究运行中的模型计算不等于 AI 助手。

主要差距：AIRequest、AICandidate、Citation、HumanDisposition、PromptVersion、隐私/模型路由、成本和降级路径均未实现。

处置：P06 前保持禁用；先完成 AI 平台边界与不落事实门禁，再开发全局抽屉场景。

### 连接管理（CONN）：PARTIAL/MISALIGNED

当前锚点：

- `apps/api/app/domain/data/sources.py`、`connectors.py`
- `apps/api/app/models/broker.py`
- `apps/api/app/api/v1/settings.py`、`brokers.py`
- `apps/web/src/features/settings/`

可复用：数据 Source 的配置、凭证引用、健康检查、同步和成本元数据。

主要差距：没有通用 Connection 聚合；文件位置、Zotero、Obsidian、Git/IDE、AI 与通知服务未纳入统一能力/健康模型。BrokerConnection/Credential 属于错误产品方向，不能作为通用 Connection 基础直接复用。

处置：从 Source 抽取公共契约，重新建设 Connection；broker 模型只进入迁移清单。

### 任务管理（TASK）：PARTIAL/MISALIGNED

当前锚点：

- `apps/api/app/models/job.py`
- `apps/api/app/models/workflow.py`
- `apps/api/app/application/jobs.py`
- `apps/api/app/api/v1/jobs.py`、`workflows.py`
- `apps/web/src/features/workflows/`

可复用：JobRun/Step、WorkflowRun/Task/Approval/Audit、运行状态、findings、确认和恢复动作。

主要差距：业务 Task 与程序运行未明确分层；Workflow 作为一级用户入口；缺少统一工作事项、外部交接、输入快照、跨类型活动时间线和自动化计划语义。

处置：建立 Task + ProgramRun 目标契约和兼容映射，不直接合表或批量改名。

### 平台公共功能（SYS）：PARTIAL

当前锚点：

- `apps/api/app/models/auth.py`
- `apps/api/app/api/v1/auth.py`、`system.py`、`settings.py`
- `apps/web/src/features/auth/`、`settings/`
- `infra/backup/`、`scripts/ops/`

可复用：用户、角色、会话、审计、系统健康、配置、备份/恢复脚本和部分设置。

主要差距：没有全局搜索、统一通知、首次设置、完整数据便携、备份 UI、跨模块活动记录和用户可理解的诊断包。

处置：按 P01/P02 先补平台壳层、首次设置和工作台所需公共能力，发布前再完成可移植与恢复 UI。

## 当前 URL 到目标模块

除核心产品资料明确指定的 `/home` 外，表中的新 URL 是供 `P00-G01-T05` 和 `P01-G01-T01` 评审的候选，不在完成 URL 台账前视为已批准契约。

| 当前入口 | 当前事实 | 目标与迁移 |
| --- | --- | --- |
| `/dashboard` | 今日投影 | `/home`，旧路径临时跳转 |
| `/workflows` | WorkflowRun 中心 | `/tasks` 或任务管理；Workflow 仅高级详情 |
| `/markets`、`/instruments`、`/watchlists`、`/news` | 独立旧页面 | 投资研究容器内自然对象入口 |
| `/research/[workspace]` | 研究、证券、量化混合 | 拆为研究项目与量化项目，保留旧深链映射 |
| `/portfolio`、`/trading/[workspace]` | 组合、风险、计划、执行混合 | `/portfolios`、`/risk`、`/decisions` 分属目标模块 |
| `/orders`、`/brokers` | 历史交易能力 | 不进入目标导航；迁移外部事实后隔离/退役 |
| `/reviews/[workspace]`、`/performance` | 多种复盘/绩效入口 | `/reviews` 容器；绩效事实仍归组合 |
| `/learning` | 旧一级入口 | 默认并入复盘改进、Task 和 Obsidian 连接，等待用户决策 |
| `/settings/[workspace]`、`/system` | 设置与系统混合 | 设置下分连接、偏好、备份、活动和诊断 |

## 必须隔离的代码锚点

- `apps/api/app/models/broker.py`
- `apps/api/app/models/order.py` 中外部订单语义
- `apps/api/app/models/fx_conversion.py` 中 broker submission/event
- `apps/api/app/api/v1/brokers.py`、`orders.py`、部分 `fx_conversions.py`
- `apps/api/app/application/broker_operations.py`、`orders.py`
- `apps/web/src/lib/api/broker.ts`、部分 `trading.ts`/`fx-conversion.ts`
- `apps/web/src/app/(main)/brokers/`、`orders/`
- Compose、Docker 和环境文件中的 Broker Worker/Scheduler/connector/credential 配置

隔离不等于立即删除。先执行调用图、数据分类、默认关闭、架构门禁、历史迁移和用户批准。

## 实施时的核验命令

```bash
rg --files apps/api/app apps/api/tests apps/web/src | sort
rg -n "include_router|APIRouter" apps/api/app
rg -n "Broker|Order|LiveAdmission|WorkflowRun|JobRun" apps/api apps/web/src
find apps/web/src/app -name 'page.tsx' -o -name 'route.ts'
find apps/api/tests -name 'test_*.py'
find apps/web \( -name '*.test.ts' -o -name '*.test.tsx' \)
```

命令输出是重新核验入口，不是验收本身。
