# WealthOS 当前实现映射

类型：代码事实快照
状态：维护中
最后核验：2026-08-12
权威范围：当前代码到最终 WealthOS 产品模块的复用、改造、缺失和隔离判断

本文只描述代码现状，不定义最终产品。产品目标见[平台总览](../overview/wealth-os-platform.md)，未来任务见[开发主计划](wealth-os-development-plan.md)，逐项需求见[需求追踪矩阵](wealth-os-requirement-traceability.md)。

## 核验基线

- 分支：`codex/scaffold-wealth-os`。
- API router：`apps/api/app/api/v1/` 当前有 29 个 router 模块；`apps/api/app/main.py:177..206` 共执行 30 次注册，其中 health 同时注册无版本与 v1 路径。
- Web 页面：`apps/web/src/app/` 当前包含 39 个 `page.tsx` 和 1 个公开 route handler。
- Web feature：ai、auth、dashboard、data-platform、decisions、market、research、review、settings、trading。
- 自动测试：124 个 API `test_*.py`，56 个 Web `*.test.ts(x)` 文件。
- 当前一级导航事实：`apps/web/src/components/layout/main-navigation.ts` 为工作台、市场、研究、证券、量化、组合、风险、投资决策、复盘、学习、系统；“工作流”已由 T04 删除，决策与复盘已由 T05 拆分。

测试数量和路径是核验日快照；实施时必须重新运行 `rg`/`find` 核对。

## 成熟度定义

| 代码 | 含义 | 实施策略 |
| --- | --- | --- |
| STRONG | 领域、API、页面或测试已形成较完整能力 | 优先复用，补产品语义和入口 |
| PARTIAL | 存在相邻能力，但对象、状态、入口或异常闭环不完整 | 先设计兼容映射，再增量改造 |
| MISSING | 没有可作为目标事实所有者的实现 | 新建最小纵向切片 |
| MISALIGNED | 能力存在，但与最终产品边界或信息架构冲突 | 冻结扩展，迁移可用事实，隔离/退役旧路径 |

成熟度描述目标需求与当前实现的距离，不代替现有能力的工程处置。`P00-G01-T02` 的逐项处置使用“复用/改造/退役/待定”四类，详见[当前能力处置清单](wealth-os-current-capability-inventory.md)。清单以 68 项互斥规则覆盖 38 个页面、30 个 API/route 入口文件、119 个应用服务文件、58 个模型/领域模型文件、15 个任务运行文件和 28 个运维文件，并逐项回链需求 ID；`scripts/verify_wealth_os_implementation_map.py` 防止路径漏登、重复归类和无效需求引用。

状态语义不得从本映射中的成熟度名称推断。`P00-G01-T04` 的[状态语义目录](wealth-os-state-semantics.md)已把对象治理、Task、ProgramRun、业务、确认、连接和数据质量分成 7 层；T06 后覆盖当前 92 个 Python `Enum/StrEnum`、2 个 API `Literal`、96 个 ORM 状态字段、139 个 schema 状态字段和 25 个 Web status-bearing 类型/API 文件；`scripts/verify_wealth_os_state_semantics.py` 阻止新增状态符号或前端映射未登记。

入口存在也不等于目标信息架构已经落地。`P00-G01-T05` 的[URL 迁移与退役清单](wealth-os-url-migration-inventory.md)持续登记当前页面、主导航、workspace/alias、代码深链及其消费者；`P01-G01-T01..T07` 已建立并切换[最终导航注册表](wealth-os-navigation-registry.md)、权限/响应式契约、`/home` 与 `/decisions` canonical 壳层，拆分决策/复盘，把连接入口收敛到设置，并物理删除 `/dashboard`、`/workflows`、`/learning`、`/brokers` 及失效订单/执行兼容页。`scripts/verify_wealth_os_url_migration.py` 防止新增页面、导航或代码深链未指定目标和退役方向。

产品边界文档一致也不能替代代码可达性证明。`P00-G02-T01/T02` 的[产品边界冲突清单](wealth-os-product-boundary-conflicts.md)逐份审计 5 份产品/架构权威文档和全部 8 份运维 Markdown；一项直接冲突和五项歧义口径均已解决，`scripts/verify_wealth_os_product_boundaries.py` 固定校验来源集合、文本快照和处置回链。`P00-G02-T03` 的[遗留外部执行清单](wealth-os-legacy-execution-inventory.md)以 25 条调用路径证明完整 IBKR FX 写链、默认 broker Worker/Scheduler、凭证/准入/UI 暴露、默认仅 paper 的股票 adapter、QMT/PTrade unavailable 壳和合法离线 IBKR/Futu 文件解析，并以 5 组快照覆盖相关源码、运行、测试、allowlist 和迁移文件。T04 的执行边界门禁阻止新增或重新启用外部写，T05 已关闭默认生产装配，T06 的[最终处置清单](wealth-os-legacy-execution-disposition.md)为 26 张表和 28 个源码路径建立四类处置；BND-004 当前为 `RESOLVED`，物理迁移或销毁仍须独立任务与授权。

## 产品模块映射

### 工作台（HOME）：PARTIAL

当前锚点：

- `apps/api/app/application/dashboard_projection.py`
- `apps/api/app/api/v1/dashboard.py`
- `apps/web/src/features/dashboard/`
- `apps/web/src/app/(main)/home/page.tsx`

可复用：组合摘要、任务/运行摘要、部分数据与风险投影。

主要差距：没有正式全局收件箱、最近工作、保存视图和统一待处理语义；当前投影依赖 Workflow/交易结构。

处置：T03 已直接切换到 `/home` 并删除 `/dashboard` 页面；后续通过新 Home read model 渐进替换，不在工作台复制业务编辑能力。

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

- `apps/web/src/app/(main)/decisions/page.tsx`
- `apps/web/src/features/decisions/`
- `apps/api/app/models/rebalance.py`
- `apps/api/app/models/order.py`
- `apps/api/app/models/workflow.py` 中 WorkflowApproval
- `apps/web/src/features/trading/`

可迁移：建议计算、风险检查、审批记录、计划/实际差异和外部成交事实的部分数据。

主要差距：没有 Decision/DecisionItem/DecisionEvidence/DecisionOutcome 聚合；现有 OrderPlan/Order/Trade 以交易执行为中心，不符合最终产品；没有机会管理、证据完整性、选项比较、决策快照和外部手工交接模型。

处置：T05 已建立 `/decisions` 壳层并只读展示已发生的外部事实；后续新建 Decision 领域，不在 Order 模型上继续叠加产品语义。历史订单只读迁移为外部事实或档案。

### 复盘（REV）：PARTIAL

当前锚点：

- `apps/api/app/models/review.py`
- `apps/api/app/application/reviews.py`、`review_workspace.py`、`performance_data.py`
- `apps/api/app/api/v1/reviews.py`
- `apps/web/src/features/review/`

可复用：日/周/月、交易、回撤、错误复盘，绩效和归因结果。

主要差距：没有统一 Review 聚合与 Decision 引用；“当时可知”快照、过程归因、反事实、模型回看、事件复盘和改进行动到 Task 的闭环不完整。

处置：保留历史具体 review 表只读兼容，先建立统一 read model，再决定合并或迁移。

### AI 助手（AI）：PARTIAL

当前锚点：`apps/web/src/features/ai/global-ai-drawer.tsx` 已提供全局按钮、抽屉外壳、当前页面范围和未发送数据的隐私提示；没有正式 AI router、Gateway 或模型。研究运行中的模型计算不等于 AI 助手。

主要差距：AIRequest、AICandidate、Citation、HumanDisposition、PromptVersion、隐私/模型路由、成本和降级路径均未实现。

处置：保留全局入口外壳；P06 先完成 AI 平台边界与不落事实门禁，再接入上下文、引用、候选和反馈。当前不提供输入或发送动作。

### 连接管理（CONN）：PARTIAL/MISALIGNED

当前锚点：

- `apps/api/app/domain/data/sources.py`、`connectors.py`
- `apps/api/app/models/broker.py`
- `apps/api/app/api/v1/settings.py`
- `apps/web/src/features/settings/settings-connections-panel.tsx`

可复用：数据 Source 的配置、凭证引用、健康检查、同步和成本元数据。

主要差距：没有通用 Connection 聚合；文件位置、Zotero、Obsidian、Git/IDE、AI 与通知服务未纳入统一能力/健康模型。BrokerConnection/Credential 属于错误产品方向，不能作为通用 Connection 基础直接复用。

处置：T06 已建立 `/settings/connections` 统一入口并从设置聚合移除 broker 状态；后续从 Source 抽取公共契约，重新建设 Connection，broker 模型只进入迁移清单。

### 任务管理（TASK）：PARTIAL/MISALIGNED

当前锚点：

- `apps/api/app/domain/task.py`
- `apps/api/app/schemas/task.py`
- `apps/api/app/domain/program_run.py`
- `apps/api/app/domain/run_migration.py`
- `apps/api/app/application/task_list.py`
- `apps/api/app/application/task_detail.py`
- `apps/api/app/application/task_advanced_detail.py`
- `apps/api/app/schemas/program_run.py`
- `apps/api/app/schemas/task_list.py`
- `apps/api/app/schemas/task_detail.py`
- `apps/api/app/schemas/task_advanced_detail.py`
- `apps/api/app/models/job.py`
- `apps/api/app/models/workflow.py`
- `apps/api/app/application/jobs.py`
- `apps/api/app/api/v1/jobs.py`

迁移输入：JobRun/Step、WorkflowRun/Task/Approval/Audit、DataRun/TaskRun/Attempt、ResearchRun、运行状态、findings、确认和恢复动作。只有映射后仍属于最终 Task/ProgramRun 或领域 run 的事实才继续保留。

当前进展：T01 已建立独立、不可变的用户 Task 领域对象/schema，固定 trigger、业务对象引用、owner/权限、优先级、截止/提醒、六态状态机、等待/阻塞、确认/外部交接动作、关系、连续时间线和恢复动作，并明确排除业务结果与程序状态。T02 已建立独立 ProgramRun 领域对象/schema，固定 runner/domain run ref、版本化输入、确定性 fingerprint、幂等身份、queue/hashed lease、五态、progress、日志/产物/finding、attempt、checkpoint、取消竞争和失败恢复。T03 已建立一次性迁移计划，旧 Workflow 产品面已物理删除。T04/T05 分别建立七视图列表和 Task 根普通详情。T06 新增独立 `VIEW_ADVANCED` 权限与高级诊断投影：公开 runner、AutomationPlan、queue/attempt、执行 hash/身份、checkpoint 和 lock version，同时隐藏 worker/token、敏感输入、checkpoint locator 和内部错误正文，普通详情继续零泄露。

主要差距：Task/ProgramRun 尚无持久化、repository、API 或 `/tasks` 页面；T04..T06 都只是目标领域对象的无持久化查询契约。一次性映射尚未写入实际数据库，Workflow ORM/表仍等待逐环境审计和验证迁移，Job Worker 仍等待 ProgramRun 原子切换。RunStep、确认请求独立生命周期、跨类型活动投影和 AutomationPlan 聚合仍缺失，命令权限/幂等/审计/并发待 T07。

处置：只沿 Task + ProgramRun 新契约建设；不提供旧运行兼容层、不双写、不直接合表。验证迁移后删除旧 Workflow/Job 遗留代码与表，继续保留承担领域责任的 DataRun/ResearchRun。

### 平台公共功能（SYS）：PARTIAL

当前锚点：

- `apps/api/app/models/auth.py`
- `apps/api/app/api/v1/auth.py`、`system.py`、`settings.py`
- `apps/web/src/features/auth/`、`settings/`
- `infra/backup/`、`scripts/ops/`

可复用：用户、角色、会话、审计、系统健康、配置、已验证的 PostgreSQL custom dump、不可变 manifest/receipt、隔离重复恢复和部分设置。

主要差距：没有全局搜索、统一通知、首次设置、完整数据便携、备份 UI、对象存储/配置恢复、跨模块活动记录和用户可理解的诊断包。

处置：按 P01/P02 先补平台壳层、首次设置和工作台所需公共能力，发布前再完成可移植与恢复 UI。

## 目标事实所有权与模型级结论

以下表格是 `P00-G01-T03` 的模型级入口；140 个当前 ORM 类、写入口、只读投影、重叠事实和逐项迁移方式见[事实所有权与当前模型处置矩阵](wealth-os-fact-ownership.md)。

| 目标事实组 | 唯一 owner | 目标聚合摘要 | 当前结论 |
| --- | --- | --- | --- |
| 数据与证券参考 | 数据管理 | DataAsset、Source、DatasetSnapshot、数据质量、血缘和参考身份 | 已有，保留数据核心并拆分通用 Connection 授权 |
| 研究证据 | 投资研究 | ResearchProject、MaterialReference、Evidence、Hypothesis、ResearchConclusion | 缺失；ResearchRun/SourceDocument 不是研究聚合 |
| 量化运行与结果 | 量化分析 | QuantProject、Experiment、BacktestRun、ModelEvaluation | 部分；保留计算并重组项目、运行和采用语义 |
| 账户、持仓与交易事实 | 组合管理 | Portfolio、Account、Position、Transaction、Valuation/PerformanceSnapshot | 部分；消除当前值、快照和外部输入的重复事实 |
| 风险结果 | 风险管理 | RiskDefinition、RiskSnapshot、RiskIssue、RiskAlert、RiskException | 部分；从 portfolio/order 语义迁出 |
| 建议、决策与外部事实 | 投资决策 | AdjustmentProposal、Decision、ExternalFactImport、ReconciliationIssue | 缺失；RebalanceProposal/OrderPlan/WorkflowApproval 不能冒充 Decision |
| 复盘 | 复盘 | Review、AttributionFinding、ImprovementAction | 部分；组合数值只按版本引用 |
| 用户任务 | 任务管理 | Task、WaitingReason、ConfirmationRequest、RecoveryAction | 部分；T01 已有纯领域契约，持久化/API 与独立 Confirmation 生命周期待后续，WorkflowTask 只作迁移来源 |
| 程序运行 | 任务管理 | ProgramRun、RunStep、Finding、ArtifactReference、Attempt | 部分；T02 已有纯领域契约，持久化/API 与 RunStep 待后续，Job/Data/Research/Workflow run 只作迁移来源 |
| 连接 | 连接管理 | Connection、Capability、AuthorizationReference、HealthCheck、SyncCursor | 缺失；Source 部分复用，BrokerConnection 不复用 |
| AI 请求与候选 | AI 平台 | AIRequest、AICandidate、Citation、HumanDisposition、PromptVersion | 缺失，P06 前保持禁用 |
| 身份、偏好、通知与诊断 | 平台公共功能 | User、Session、Preference、Notification、Activity、Backup、Diagnostic | 部分；统一公共入口和活动索引 |

工作台和学习没有独立投资业务事实。`DEC-20260812-03` 已确认学习入口并入任务、复盘和 Obsidian 连接，并授权物理删除 PaperBroker 与真实 connector 实现。历史 Broker/Order 混合事实仍由只读档案临时保管：可证明的分析产物迁往量化，核对后的外部事实迁往投资决策，最终组合事实只能由组合管理追加写入；源码授权不等于合法事实删除授权。

## 当前 URL 到目标模块

除核心产品资料明确指定的 `/home` 外，表中的新 URL 是供 `P00-G01-T05` 和 `P01-G01-T01` 评审的候选，不在完成 URL 台账前视为已批准契约。

| 当前入口 | 当前事实 | 目标与迁移 |
| --- | --- | --- |
| `/home` | 当前可信工作台投影 | 保持 canonical；P02-G04 补齐最终五状态与统一待处理语义 |
| `/workflows` | 旧 WorkflowCenter | T04 已物理删除且不重定向；T03 又删除后端 API/service/schema，Workflow ORM/表只待一次性审计迁移后删除 |
| `/markets`、`/instruments`、`/watchlists`、`/news` | 独立旧页面 | 投资研究容器内自然对象入口 |
| `/research/[workspace]` | 研究、证券、量化混合 | 拆为研究项目与量化项目，保留旧深链映射 |
| `/portfolio`、`/trading/[workspace]` | 组合、风险与建议混合 | `/portfolio`、`/risk`、`/decisions` 分属目标模块；T05 已删除旧计划/执行/记录 workspace |
| `/decisions` | 只读外部事实与未来建议/Decision 入口 | 保持 canonical；P05-G03..G05 补正式聚合与对账 |
| `/settings/connections` | 当前连接入口与授权边界壳层 | 保持 canonical；P03-G03 补 Connection 列表、详情、授权、健康和同步诊断 |
| `/reviews/[workspace]` | 复盘/绩效入口 | 保持 `/reviews` 容器；旧 `/performance` redirect 已由 T05 删除 |
| `/learning` | 旧一级入口 | `DEC-20260812-03` 已确认并入复盘改进、Task 和 Obsidian 连接，不保留聚合页 |
| `/settings/[workspace]`、`/system` | 设置与系统混合 | 设置下分连接、偏好、备份、活动和诊断 |

## 必须隔离的代码锚点

- `apps/api/app/models/broker.py`
- `apps/api/app/models/order.py` 中外部订单语义
- `apps/api/app/models/fx_conversion.py` 中 broker submission/event
- `apps/api/app/api/v1/brokers.py`、`orders.py`、部分 `fx_conversions.py`
- `apps/api/app/application/broker_operations.py`、`orders.py`
- `apps/web/src/lib/api/broker.ts`、部分 `fx-conversion.ts`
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
python3 scripts/verify_wealth_os_implementation_map.py
python3 scripts/verify_wealth_os_fact_ownership.py
```

命令输出是重新核验入口，不是验收本身。
