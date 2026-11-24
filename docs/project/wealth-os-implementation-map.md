# WealthOS 当前实现映射

类型：代码事实快照
状态：维护中
最后核验：2026-10-24（S09 基本运行控制台）
计划引用更新：2026-09-12
权威范围：当前代码到最终 WealthOS 产品模块的复用、改造、缺失和隔离判断

本文只描述代码现状，不定义最终产品。产品目标见[平台总览](../overview/wealth-os-platform.md)，阶段方向见[开发计划](wealth-os-development-plan.md)，逐项需求见[需求追踪矩阵](wealth-os-requirement-traceability.md)。

## 核验基线

- 分支：`codex/scaffold-wealth-os`。
- API router：`apps/api/app/api/v1/` 当前有 29 个 router 模块；`apps/api/app/main.py:177..206` 共执行 30 次注册，其中 health 同时注册无版本与 v1 路径。
- Web 页面：`apps/web/src/app/` 当前包含 39 个 `page.tsx` 和 1 个公开 route handler。
- Web feature：ai、auth、dashboard、data-platform、decisions、market、research、review、settings、trading。
- 自动测试：124 个 API `test_*.py`，56 个 Web `*.test.ts(x)` 文件。
- 当前一级导航事实：`apps/web/src/components/layout/main-navigation.ts` 为工作台、市场、研究、证券、量化、组合、风险、投资决策、复盘、学习、系统；“工作流”已删除，决策与复盘已拆分。

测试数量和路径是核验日快照；实施时必须重新运行 `rg`/`find` 核对。

## 成熟度定义

| 代码 | 含义 | 实施策略 |
| --- | --- | --- |
| STRONG | 领域、API、页面或测试已形成较完整能力 | 优先复用，补产品语义和入口 |
| PARTIAL | 存在相邻能力，但对象、状态、入口或异常闭环不完整 | 先设计兼容映射，再增量改造 |
| MISSING | 没有可作为目标事实所有者的实现 | 新建最小纵向切片 |
| MISALIGNED | 能力存在，但与最终产品边界或信息架构冲突 | 冻结扩展，迁移可用事实，隔离/退役旧路径 |

成熟度描述目标需求与当前实现的距离，不代替现有能力的工程处置。逐项处置使用“复用/改造/退役/待定”四类，详见[当前能力处置清单](wealth-os-current-capability-inventory.md)；`scripts/verify_wealth_os_implementation_map.py` 防止路径漏登、重复归类和无效需求引用。文档不固化易过期的文件数量，实施时以校验脚本结果为准。

状态语义不得从本映射中的成熟度名称推断。[状态语义目录](wealth-os-state-semantics.md)已把对象治理、Task、ProgramRun、业务、确认、连接和数据质量分成 7 层；M6.18C 后当前覆盖 20 个 Python `Enum/StrEnum`、2 个 API `Literal`、50 个 ORM 状态字段、97 个 schema 状态字段和 20 个 Web status-bearing 类型/API 文件；`scripts/verify_wealth_os_state_semantics.py` 阻止新增状态符号或前端映射未登记。

入口存在也不等于目标信息架构已经落地。[URL 迁移与退役清单](wealth-os-url-migration-inventory.md)持续登记当前页面、主导航、workspace/alias、代码深链及其消费者；当前代码已经切换[导航注册表](wealth-os-navigation-registry.md)、权限/响应式契约、`/home` 与 `/decisions/proposals` canonical 页面，拆分决策/复盘，把连接入口收敛到设置，并物理删除容器根页面、`/dashboard`、`/workflows`、`/learning`、`/brokers` 及失效订单/执行兼容页。`scripts/verify_wealth_os_url_migration.py` 防止新增页面、导航或代码深链未指定目标和退役方向。

产品边界文档一致也不能替代代码可达性证明。[产品边界](../overview/product-boundaries.md)定义当前永久非目标，`scripts/verify_wealth_os_product_boundaries.py` 直接校验现行产品与运维文档，不再依赖旧冲突流水或文本快照。[遗留外部执行清单](wealth-os-legacy-execution-inventory.md)以 25 条调用路径记录历史 IBKR FX 写链、broker Worker/Scheduler、凭证/准入/UI 暴露、股票 adapter、QMT/PTrade 壳和合法离线 IBKR/Futu 文件解析，并以 5 组快照覆盖相关源码、运行、测试、allowlist 和迁移文件。当前执行边界门禁阻止新增或重新启用外部写，默认生产装配已经关闭，[最终处置清单](wealth-os-legacy-execution-disposition.md)为 26 张表和 28 个源码路径建立四类处置；物理迁移或销毁仍须独立任务与授权。

## 产品模块映射

### 工作台（HOME）：PARTIAL

当前锚点：

- `apps/api/app/application/dashboard_projection.py`
- `apps/api/app/api/v1/dashboard.py`
- `apps/web/src/features/dashboard/`
- `apps/web/src/app/(main)/home/page.tsx`

可复用：组合摘要、任务/运行摘要、部分数据与风险投影。

主要差距：没有正式全局收件箱、最近工作、保存视图和统一待处理语义；当前投影依赖 Workflow/交易结构。

处置：当前代码已直接切换到 `/home` 并删除 `/dashboard` 页面；通过新的 Home read model 渐进替换，不在工作台复制业务编辑能力。

### 数据管理（DATA）：STRONG

当前锚点：

- `apps/api/app/domain/data/`
- `apps/api/app/application/source_control.py`
- `apps/api/app/application/standard_data_catalog.py`
- `apps/api/app/models/source_control.py`
- `apps/api/app/api/v1/data_platform.py`
- `apps/web/src/features/data-platform/`
- `apps/web/src/app/(main)/data/`

可复用：独立 Source 控制面、平台权限/审计、QuantGateway、标准数据产品目录和业务引用。

当前边界：M6.18C 已删除旧 L1—L4 ORM/repository/migration；标准数据页只发布 27 个 WealthQuant Snapshot 产品，来源控制面只保存平台配置与健康投影。

处置：冻结现有数据契约和黄金样本，将 L1—L4 核心迁往 WealthQuant；WealthOS 只保留来源配置、权限、平台运行、业务引用和 QuantGateway 产品入口。精确范围见[M0 迁移台账](wealth-quant-migration-inventory.md)。

### 投资研究（RES）：PARTIAL

当前锚点：

- `apps/api/app/models/research.py`
- `apps/api/app/models/news.py`
- `apps/api/app/models/watchlist.py`
- `apps/api/app/application/research_*.py`
- `apps/api/app/api/v1/research_*.py`
- `apps/web/src/features/research/`

可复用：ResearchRun、RunArtifact、新闻、来源文档、自选列表、研究数据上下文、因子发布和现有工作区投影。

主要差距：P07-S01 已保存私有 ResearchProject 和 ResearchReference，已支持手工登记 Zotero/Obsidian 定位。P07-S02 已接入 Evidence 与 Hypothesis。P07-S03 已接入结论与人工事件候选，外部同步和自动健康检查按后续轮次接入。

处置：项目关联原材料及固定 ProgramRun，证据与假设消费已有引用。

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

S06 的 `/portfolio/performance` 读本人账户的不可变估值回执。平台授予并冻结账本、日行情和本币汇率输入，数值由唯一 Gateway 调用 WealthQuant 返回。[固定组合估值](wealth-os-portfolio-valuation.md)

S07 从同一工作区消费两端估值、已确认账单及固定指数点位。平台保存现有凭据并校验区间连续性，绩效与金额归因由 WealthQuant 公共契约生成。[固定区间绩效](wealth-os-portfolio-performance.md)

当前锚点：

- `apps/api/app/models/portfolio.py`、`ledger.py`、`policy.py`、`rebalance.py`
- `apps/api/app/application/performance_data.py`、`rebalance.py`
- `apps/api/app/api/v1/portfolios.py`、`policies.py`、`rebalance.py`
- `apps/web/src/features/trading/`

可复用：Portfolio、Account、Position/Lot、CashMovement、账本快照、InvestmentPolicy、TargetPortfolio、绩效、归因、优化和 RebalanceProposal。

主要差距：资金目标不完整；入口和 client 仍命名为 trading；建议模型与 OrderPlan 绑定过深；首次可信组合导入不是自然主路径。

处置：先建立可信组合和只读/手工事实，再把 RebalanceProposal 改造成不依赖订单的 AdjustmentProposal 语义。

### 风险管理（RSK）：STRONG/PARTIAL

S08 用固定估值、日历和价格窗口调用现有风险 Worker，保存独立的业务阈值与人工例外。缺少技术结果或账本版本失效时阻断处置。[组合风险与处置](wealth-os-portfolio-risk.md)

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

主要差距：正式决定、冻结证据和逐行执行核验已接入。跨阶段代表性验收留待 S12。

处置：`/decisions/proposals`、`/decisions/records` 和 `/decisions/external-facts` 提供候选、人工决定及外部事实的入口。历史订单继续按只读事实或档案处理。

### 复盘（REV）：PARTIAL

当前锚点：

- `apps/api/app/models/review.py`
- `apps/api/app/application/reviews.py`、`review_workspace.py`、`performance_data.py`
- `apps/api/app/api/v1/reviews.py`
- `apps/web/src/features/review/`

可复用：日/周/月、交易、回撤、错误复盘，绩效和归因结果。

主要差距：固定决定复盘已回链原输入、已确认成交和改进行动。跨周期统一复盘、反事实、模型回看和任务调度仍待各自轮次。

处置：保留历史具体 review 表只读兼容，先建立统一 read model，再决定合并或迁移。

### AI 助手（AI）：PARTIAL

当前锚点：`apps/web/src/features/ai/global-ai-drawer.tsx` 已提供全局按钮、抽屉外壳、当前页面范围和未发送数据的隐私提示；没有正式 AI router、Gateway 或模型。研究运行中的模型计算不等于 AI 助手。

主要差距：AIRequest、AICandidate、Citation、HumanDisposition、PromptVersion、隐私/模型路由、成本和降级路径均未实现。

处置：保留全局入口外壳；先完成 AI 平台边界与不落事实门禁，再接入上下文、引用、候选和反馈。当前不提供输入或发送动作。

### 连接管理（CONN）：PARTIAL/MISALIGNED

当前锚点：

- `apps/api/app/domain/data/sources.py`、`connectors.py`
- `apps/api/app/models/broker.py`
- `apps/api/app/api/v1/settings.py`
- `apps/web/src/features/settings/settings-connections-panel.tsx`

可复用：数据 Source 的配置、凭证引用、健康检查、同步和成本元数据。

主要差距：没有通用 Connection 聚合；文件位置、Zotero、Obsidian、Git/IDE、AI 与通知服务未纳入统一能力/健康模型。BrokerConnection/Credential 属于错误产品方向，不能作为通用 Connection 基础直接复用。

处置：当前代码已建立 `/settings/connections` 统一入口并从设置聚合移除 broker 状态；后续从 Source 抽取公共契约，重新建设 Connection，broker 模型只进入迁移清单。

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
- `apps/api/app/application/program_run_console.py`
- `apps/api/app/infrastructure/program_runs/console.py`
- `apps/api/app/schemas/run_console.py`
- `apps/web/src/features/program-runs/`
- `apps/web/src/lib/api/program-runs.ts`

迁移输入：JobRun/Step、WorkflowRun/Task/Approval/Audit、DataRun/TaskRun/Attempt、ResearchRun、运行状态、findings、确认和恢复动作。只有映射后仍属于最终 Task/ProgramRun 或领域 run 的事实才继续保留。

当前进展：代码已经建立独立、不可变的用户 Task 领域对象/schema，固定 trigger、业务对象引用、owner/权限、优先级、截止/提醒、六态状态机、等待/阻塞、确认/外部交接动作、关系、连续时间线和恢复动作，并明确排除业务结果与程序状态。ProgramRun 领域对象/schema 已固定 runner/domain run ref、版本化输入、确定性 fingerprint、幂等身份、queue/hashed lease、五态、progress、日志/产物/finding、attempt、checkpoint、取消竞争和失败恢复。一次性迁移计划已经存在，旧 Workflow 产品面已物理删除；七视图列表、Task 普通详情、独立 `VIEW_ADVANCED` 权限与高级诊断投影均已有无持久化契约。

S04 当前实现：`models/program_run.py`、`infrastructure/program_runs/`、`application/program_runs.py` 与 `api/v1/program_runs.py` 已形成风险请求的提交/查询、固定输入/环境、初始 attempt、审计、唯一约束及 CAS。S05 通过 `20260921_0129` 扩展同表发件箱、租约索引和结果投影，复用平台 Worker 接通候选执行；启用开关默认关闭。S06 正式风险任务使用 DockerSandbox 受限容器，新增本人取消入口和退出/回收审计；无需新迁移。S07 经 `20261024_0130` 新增可选保存政策和公共结果引用；独立 I/O 容器保存/只读读取当前运行 store，OS receipt 保留原始字节。S08 经 `20261024_0131` 增加 attempt 派发隔离、有界接管/重跑与投影版本；`application/program_run_recovery.py` 和既有 Worker 组合根提供本人新建重试、原引用恢复与终态投影修复，详见[恢复契约](wealth-os-run-recovery.md)。

S09 在同一表补创建时间与本人排序索引（`20261024_0132`），提供有界列表/详情/事件 DTO；`/tasks/runs` 已接真实提交、阶段/耗时、attempt 日志、结果读取/修复、取消和新建重试，详见[控制台契约](wealth-os-run-console.md)。投影不改变运行状态、不计算量化指标、不展示算法百分比，默认发布开关仍关闭。

主要差距：Task 尚无持久化和命令 API；跨领域七视图及普通/高级详情仍待接入真实查询。一次性映射尚未写入实际数据库，Workflow ORM/表仍等待逐环境审计和验证迁移，旧 Job Worker 的目标处置仍待 S10。RunStep、确认请求独立生命周期、跨类型活动投影和 AutomationPlan 聚合仍缺失，命令权限、幂等、审计和并发留到对应轮次实现。

处置：只沿 Task + ProgramRun 新契约建设；不提供旧运行兼容层、不双写、不直接合表。验证迁移后删除旧 Workflow/Job 遗留代码与表，继续保留承担领域责任的 DataRun/ResearchRun。

### 平台公共功能（SYS）：PARTIAL

当前锚点：

- `apps/api/app/models/auth.py`
- `apps/api/app/api/v1/auth.py`、`system.py`、`settings.py`
- `apps/web/src/features/auth/`、`settings/`
- `infra/backup/`、`scripts/ops/`

可复用：用户、角色、会话、审计、系统健康、配置、已验证的 PostgreSQL custom dump、不可变 manifest/receipt、隔离重复恢复和部分设置。

主要差距：没有全局搜索、统一通知、首次设置、完整数据便携、备份 UI、对象存储/配置恢复、跨模块活动记录和用户可理解的诊断包。

处置：按开发计划补平台壳层、首次设置和工作台所需公共能力，发布前再完成可移植与恢复 UI。

## 目标事实所有权与模型级结论

以下表格是当前模型级入口；ORM 类、写入口、只读投影、重叠事实和逐项迁移方式见[事实所有权与当前模型处置矩阵](wealth-os-fact-ownership.md)。

| 目标事实组 | 唯一 owner | 目标聚合摘要 | 当前结论 |
| --- | --- | --- | --- |
| 数据与证券参考 | 数据管理 | DataAsset、Source、DatasetSnapshot、数据质量、血缘和参考身份 | 当前实现在 WealthOS；目标技术 owner 为 WealthQuant，WealthOS 保留平台配置、引用和投影 |
| 研究证据 | 投资研究 | ResearchProject、MaterialReference、Evidence、Hypothesis、ResearchConclusion | P07 已验收项目、材料与量化制品引用、证据、假设、结论版本及人工事件候选 |
| 量化技术定义、运行与结果 | WealthQuant | StrategyVersion、FactorVersion、Experiment、BacktestRun、ModelEvaluation、Artifact | 部分；技术计算和制品只由基础库产生，平台通过 QuantGateway 调用与引用 |
| 量化工作区与治理 | WealthOS 平台 | QuantProject、业务配置、成员权限、人工采用记录 | 缺失目标项目模型；平台只管理业务关系与采用，页面框架不代表已经持久化 |
| 账户、持仓与交易事实 | 组合管理 | Portfolio、Account、Position、Transaction、Valuation/PerformanceSnapshot | P07 已验收 CNY 账户期初、离线账单确认与冲销、固定估值和单份连续账单绩效 |
| 风险结果 | 风险管理 | RiskDefinition、RiskSnapshot、RiskIssue、RiskAlert、RiskException | P07 已验收固定估值的风险暴露、技术结果、业务阈值和限期例外 |
| 建议、决策与外部事实 | 投资决策 | AdjustmentProposal、Decision、ExternalFactImport、ReconciliationIssue | 固定调整建议、正式决定、外部事实、对账和逐行结果核验已接入 |
| 复盘 | 复盘 | Review、AttributionFinding、ImprovementAction | P07 已验收正式决定关联成交、冻结归因、偏差、追加复核及人工改进行动 |
| 用户任务 | 任务管理 | Task、WaitingReason、ConfirmationRequest、RecoveryAction | 部分；已有纯领域契约，持久化/API 与独立 Confirmation 生命周期留到对应轮次，WorkflowTask 只作迁移来源 |
| 程序运行 | 任务管理 | ProgramRun、RunStep、Finding、ArtifactReference、Attempt | 部分；风险 ProgramRun/attempt 持久化、API、平台 Worker、恢复与基本控制台已接通；RunStep 和跨领域七视图待后续轮次，旧 run 仍只作迁移来源 |
| 连接 | 连接管理 | Connection、Capability、AuthorizationReference、HealthCheck、SyncCursor | 缺失；Source 部分复用，BrokerConnection 不复用 |
| AI 请求与候选 | AI 平台 | AIRequest、AICandidate、Citation、HumanDisposition、PromptVersion | 缺失，完成对应能力前保持禁用 |
| 身份、偏好、通知与诊断 | 平台公共功能 | User、Session、Preference、Notification、Activity、Backup、Diagnostic | 部分；统一公共入口和活动索引 |

工作台和学习没有独立投资业务事实。学习入口归入任务、复盘和 Obsidian 连接；PaperBroker 与真实 connector 不属于产品。历史 Broker/Order 混合事实仍由只读档案临时保管：可证明的分析产物迁往量化，核对后的外部事实迁往投资决策，最终组合事实只能由组合管理追加写入；源码处置不等于合法事实删除授权。

## 当前 URL 到目标模块

除核心产品资料明确指定的 `/home` 外，表中的新 URL 是当前迁移候选，不在完成 URL 台账前视为已批准契约。

| 当前入口 | 当前事实 | 目标与迁移 |
| --- | --- | --- |
| `/home` | 当前可信工作台投影 | 保持 canonical；补齐最终五状态与统一待处理语义 |
| `/workflows` | 旧 WorkflowCenter | 已物理删除且不重定向；后端 API/service/schema 也已删除，Workflow ORM/表只待一次性审计迁移后删除 |
| `/markets`、`/instruments`、`/watchlists`、`/news` | 旧根页面已删除，证券详情已迁到 `/research/instruments/[marketCode]/[symbol]` | 在当前研究工作区内接入正式对象与证据 |
| `/research/[workspace]`、`/quant/[workspace]` | 研究项目、材料、证据和结论通过研究入口管理，量化制品从原运行获得 | 保留两套 canonical 领域入口及固定结果回链 |
| `/portfolio/[workspace]`、`/risk/[workspace]`、`/decisions/[workspace]` | 组合事实、风险、建议、本人决定和外部事实已接入 | 保留各业务 owner 的 canonical 工作区 |
| `/decisions/proposals`、`/decisions/records`、`/decisions/external-facts` | 建议、正式人工决定与离线外部事实入口 | 可从正式决定进入复盘并回读已确认成交 |
| `/settings/connections` | 当前连接入口与授权边界壳层 | 保持 canonical；补 Connection 列表、详情、授权、健康和同步诊断 |
| `/reviews/[workspace]` | 决定复盘已关联正式决定、确认成交、偏差、区间归因与改进行动 | 周期、归因和行动工作区按各自能力维护 |
| `/learning` | 旧一级入口 | 并入复盘改进、Task 和 Obsidian 连接，不保留聚合页 |
| `/tasks/[workspace]`、`/settings/[workspace]` | 任务、运行、通知、搜索及设置公共页面框架 | 接入真实投影；旧 `/system` 跳转页已删除 |

## 必须隔离的代码锚点

- `apps/api/app/models/broker.py`
- `apps/api/app/models/order.py` 中外部订单语义
- `apps/api/app/models/fx_conversion.py` 中 broker submission/event
- `apps/api/app/api/v1/brokers.py`、`orders.py`、部分 `fx_conversions.py`
- `apps/api/app/application/broker_operations.py`、`orders.py`
- `apps/web/src/lib/api/fx-conversion.ts` 中只读历史与人工处置边界；旧 `broker.ts` 已删除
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
