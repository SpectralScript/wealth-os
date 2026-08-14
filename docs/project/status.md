# 当前代码状态

类型：当前事实
状态：维护中
最后核验：2026-08-13
权威范围：当前仓库已经实现的能力、可用入口、明确缺口和下一阶段位置

本文只描述当前代码，不复述旧开发阶段、旧任务编号或历史验收流水。未来方向见[开发路线](wealth-os-development-plan.md)。

## 总览

| 领域 | 当前状态 | 主要判断 |
| --- | --- | --- |
| 工程运行 | 可验证 | FastAPI、Next.js、PostgreSQL、Redis、Worker、对象存储、Compose、CI 和备份脚本已经建立 |
| 数据平台 | L1/L2 正式链路较完整 | 固定来源配置、L1/L2 分区物化、本次读取快照（StandardDataSnapshot）、治理快照（DatasetSnapshot）/Release、质量、lineage、查询回执、SDK 和运维页面均已实现；L3/L4 的同类存储机制待具体数据项接入时实现 |
| 量化 | 页面框架完成，计算能力较强 | `/quant` 与项目、实验、模型评估、制品页面已建立；回测、Python 策略、参数扫描、vectorbt、walk-forward、Qlib、产物和复核能力待 R02 接入统一产品契约 |
| 量化决策支持闭环 | 尚未形成 | 完整闭环尚未形成：PIT Universe/Feature、环境 Context、多周期 Alpha 与独立风险、可靠度/OOD、结构化事件、HumanInsight、建议分类和 PaperPortfolio 尚未作为统一版本化链路上线 |
| 投资研究 | 部分可用 | 证券、行情、自选股、新闻和研究运行可用；ResearchProject、材料、证据、假设和结论尚未形成正式事实模型 |
| 组合管理 | 部分可用 | 组合、账户、持仓、成本批次、现金、账单导入、账本、估值和对账已有实现，首次使用流程仍需按实际需求整理 |
| 风险与建议 | 部分可用 | 风险预算、风险快照、暴露、情景、优化和再平衡建议已有实现，需要进一步形成用户认可的使用闭环 |
| 投资决策 | 壳层与相邻事实可用 | `/decisions` 已存在，但正式 Decision 聚合、版本和人工决定流程尚未落地 |
| 复盘 | 部分可用 | 日度、交易、月度、绩效和归因能力已有实现，尚未与正式 Decision 形成完整关系 |
| Task/ProgramRun | 契约与页面框架完成 | `/tasks` 及 attention、runs、notifications、search 页面已建立；仍没有目标 ORM、repository 和 API |
| 搜索、通知、AI | 尚未正式实现 | 全局 AI 目前只是关闭状态的入口；搜索、通知和模型 Gateway 均未形成产品能力 |
| 外部自动交易 | 永久排除 | 券商登录、券商写 connector、自动下单和 PaperBroker 不属于产品，现有门禁阻止重新装配 |

## 当前技术结构

```text
apps/api
  FastAPI API
  domain / application / infrastructure
  SQLAlchemy + Alembic
  Celery Worker 与数据/研究执行

apps/web
  Next.js App Router
  React + TypeScript
  TanStack Query
  shadcn/ui + Radix UI + Tailwind CSS

packages/wealth_quant_data
  数据访问 SDK 与受限 Agent 工具

infra / compose*.yml / scripts
  PostgreSQL、Redis、S3 兼容存储
  Worker、Sandbox、Prometheus、Grafana
  CI、部署和备份恢复入口
```

数据库事实仍有部分历史模型与目标模型并存。不能因为名称相近就直接合表或删表；每轮开发应先确认事实 owner、真实数据和未来用途。

## 当前 Web 入口

认证后当前存在的主要页面：

- 工作台：`/home`。
- 数据：`/data` 及 assets、sources、automations、runs、quality、snapshots、access 子页面。
- 研究：`/research` 及 projects、materials、evidence、hypotheses、events、watchlists、instruments；证券详情位于 `/research/instruments/[marketCode]/[symbol]`。
- 量化：`/quant` 及 projects、experiments、models、artifacts；项目创建入口为 `/quant/projects/new`。
- 组合：`/portfolio` 及 accounts、positions、targets、performance。
- 风险：`/risk` 及 issues、alerts、exposures、exceptions。
- 决策：`/decisions` 及 proposals、records、external-facts、reconciliation。
- 复盘：`/reviews` 及 decisions、periodic、attribution、actions。
- 任务：`/tasks` 及 attention、runs、notifications、search。
- 设置：`/settings` 及 onboarding、security、connections、preferences、backups、activity、system。

主导航使用工作台、数据管理、投资研究、量化分析、组合管理、风险管理、投资决策、复盘、任务管理和设置十个入口；全部入口和工作区页面框架可直接访问。

已经退役的 `/dashboard`、`/workflows`、`/learning`、`/orders`、`/brokers`、`/performance`、`/markets`、`/news`、`/watchlists`、`/strategies`、`/backtests`、`/system`、`/settings/sessions` 和旧交易执行路径不提供兼容跳转。

## 数据能力

当前 L2 正式标准数据目录包含 27 项 persisted 契约和 3 项 live 契约，覆盖证券身份、交易日历、日 K、停复牌、复权因子、公司行动、财务、指数、基金、宏观与利率等量化输入。通用 DataAsset 目录仍可登记其他治理资产；其中已有的派生特征、GICS、ETF 持仓或市场文档元数据，不代表 L3/L4 已具备与当前 L1/L2 相同的正式分区物化链路。

已经实现：

- Connector/Stream、Source/SourceStream 和版本化控制面。
- DataContract、MaterializationDefinition、SourceSelectionPolicy、QualityPolicy 和 AutomationPolicy。
- DataRun、TaskRun DAG、分区、lease、checkpoint、重试、outbox 和独立 Worker。
- 可选 RawObject 传输证据、分层 Canonical Parquet、物化结果、质量结果、QualityIssue、DatasetSnapshot 和 AssetRelease。
- 固定治理快照（DatasetSnapshot）/Release 的 DuckDB/Arrow 查询和完整 QueryReceipt。
- development/local 与 production 数据面的明确分离，production 使用 S3 兼容对象存储和受控缓存。
- Python SDK、受限 Agent 工具、Prometheus 指标、Grafana Dashboard 和告警规则。

当前主要问题不是重新建设数据平台，而是在 R01 固定时间与数据契约，补齐 A 股 PIT 数据闭环，并证明现有平台能够生成可恢复的历史 Universe、Feature 与 DatasetSnapshot。

## 量化与研究能力

已经实现的量化底座包括：

- Strategy、StrategyVersion、StrategyRun 和 Signal。
- BacktestRun、净值点、成交、报告和成本/滑点处理。
- Python 异步回测、参数扫描、vectorbt 初筛和事件引擎复核。
- walk-forward 样本外验证和前视审计。
- Qlib 原生研究工作流、ResearchRun、RunArtifact 和 FactorModelRelease。
- 研究运行质量检查、人工 review、策略晋级和健康检查。
- 数据治理快照（DatasetSnapshot）/Release、代码、参数、环境和结果 hash 证据。

旧研究页面中的内部恢复链接已经改到正式量化模块，后续按已确定的中低频目标链路把仍有价值的能力接入 `/quant` 工作区。

当前代码中的 walk-forward、Qlib、风险预算、优化和再平衡可作为新量化蓝图的实现起点，但不能据此声称已经具备完整决策支持链。特别是 PIT 动态 Universe/Feature、5/20/40 日横截面与独立下侧风险、环境路由/模型可靠度/OOD、结构化事件/HumanInsight、建议状态和 PaperPortfolio 仍需按 R01—R04 分轮设计、实现和验收。

研究方面已经具备证券、自选股、行情、新闻和运行结果，但尚无正式的项目—材料—证据—假设—结论事实链。代表性 fixture 只用于验证目标语义，不代表这些产品能力已经上线。

## 组合、风险、决定与复盘

当前已有：

- Portfolio、Account、Position、Lot、CashMovement 和 ledger snapshot。
- 离线 broker statement 导入、公司行动事实、外部已发生事实和 reconciliation。
- 多币种估值、TWR、XIRR、Brinson、因子归因、基准和回撤。
- InvestmentPolicy、RiskBudget、RiskSnapshot、风险规则和检查结果。
- PortfolioOptimizationRun、RebalanceProposal 和调整前后分析。
- 日度、交易和月度 Review 页面与服务。

这些能力中仍有历史 order/trading 命名和模型。未来是否保留，以“是否服务手工投资管理、历史事实和确定性分析”为准；任何券商写入或自动交易能力都不恢复。

## 任务与运行

当前 `app/domain/task.py` 和 `app/domain/program_run.py` 已定义 Task 与 ProgramRun 的独立状态和证据边界；列表、普通详情和高级详情的纯 read model 也已存在。

尚未实现：

- 目标持久化模型和 Alembic migration。
- repository、事务命令和 HTTP API。
- 真实业务事件到 Task 的生成规则。
- Task/ProgramRun 页面所需的真实投影、通知和搜索能力。

现有 JobRun、DataRun 和 ResearchRun 继续承担当前执行。Task 产品化位于开发计划 R06，具体设计到对应开发轮次再确认。

## 当前主要缺口

按当前开发顺序：

1. R01：先完成契约基线纵向切片（来源事实 → PIT → UniverseSnapshot → DatasetSnapshot → 简单信号 → T+1 回测 → 可恢复审计），再形成 A 股行情/复权/财务 PIT、证券历史、动态 Universe 和冻结 Snapshot 的完整数据闭环。
2. R02：在现有量化页面框架中接入可复现运行、比较、复核和采用方式。
3. R03：在现有研究页面框架中接入研究项目、材料、证据、假设和人工结论。
4. R04：在组合、风险和决策页面框架中接入可信事实与人工决定流程。
5. R05：在复盘与工作台框架中接入决定、结果和改进行动。
6. R06：在任务页面框架中实现 Task、ProgramRun、通知和搜索。
7. R07：最后实现受控 AI、完整导出恢复和发布验收。

每一阶段的具体字段、API、页面、迁移和生产参数由用户在开发轮次开始时确认；中低频蓝图的核心链路和永久边界不再作为可任意删除的候选。

## 开始下一轮开发

从仓库根目录执行：

```bash
git status --short --branch
git log --oneline --decorate -8
./scripts/wealth-os development config
```

然后阅读：

1. [产品边界](../overview/product-boundaries.md)
2. [系统架构](../overview/system-architecture.md)
3. 本文
4. [开发路线](wealth-os-development-plan.md)
5. [测试指南](../development/testing.md)
6. 涉及前端时完整阅读[前端 UI 开发规范](../development/frontend-ui.md)

代码、迁移、测试、运维和用户流程一致后，能力才能标记为可用。历史测试数字和旧计划结论不能替代当前工作树验证。
