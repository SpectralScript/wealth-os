# 当前代码状态

类型：当前事实
状态：维护中
最后核验：2026-08-23
权威范围：当前仓库已经实现的能力、可用入口、明确缺口和下一阶段位置

本文的总览、技术结构和领域章节描述当前代码。中间保留一段已关闭迁移摘要，仅用于链接机器证据；
摘要中的阶段版本和当时状态不是当前运行事实。未来方向见[开发计划](wealth-os-development-plan.md)。

## 总览

| 领域 | 当前状态 | 主要判断 |
| --- | --- | --- |
| 工程运行 | 可验证 | FastAPI、Next.js、PostgreSQL、Redis、Worker、对象存储、Compose、CI 和备份脚本已经建立 |
| 运维身份 | development 已清理 | PostgreSQL/SQLite/CI/备份等平台身份统一为 `wealth_os`；WealthQuant runtime/artifact 技术身份继续保留，staging/production 首次部署前重验 |
| 数据平台 | WealthQuant L1—L4 权威已接入 | 外部来源配置、secret、健康与标准目录留在 WealthOS；manifest、Parquet、质量、lineage 和构建/读取只走 WealthQuant，旧 L1/L2 writer 已从 API/Web/Worker/CLI 断开 |
| 量化 | WealthQuant 权威接入已建立 | `/quant/projects` 等项目、实验、模型评估、制品页面已建立；结构化量化请求由 WealthOS 自有 QuantGateway/Quant Worker 在进程内导入 WealthQuant，任意 Python 策略仅在独立本地项目运行 |
| 量化决策支持闭环 | 尚未形成 | 完整闭环尚未形成：PIT Universe/Feature、环境 Context、多周期 Alpha 与独立风险、可靠度/OOD、结构化事件、HumanInsight、建议分类和 PaperPortfolio 尚未作为统一版本化链路上线 |
| 投资研究 | 部分可用 | 证券、行情、自选股、新闻和研究运行可用；ResearchProject、材料、证据、假设和结论尚未形成正式事实模型 |
| 组合管理 | 部分可用 | 组合、账户、持仓、成本批次、现金、账单导入、账本、估值和对账已有实现，首次使用流程仍需按实际需求整理 |
| 风险与建议 | 平台治理与历史投影可用 | RiskBudget、RiskCheck、历史风险/优化候选与再平衡仍在平台；新风险估计和优化只走 WealthQuant，尚需把 WQ 引用正式接入业务 RiskSnapshot/Decision |
| 投资决策 | 壳层与相邻事实可用 | `/decisions/proposals` 等具体工作区已存在，但正式 Decision 聚合、版本和人工决定流程尚未落地 |
| 复盘 | 部分可用 | 日度、交易、月度、绩效和归因能力已有实现，尚未与正式 Decision 形成完整关系 |
| Task/ProgramRun | 契约与页面框架完成 | `/tasks/attention`、`/tasks/runs`、notifications、search 页面已建立；仍没有目标 ORM、repository 和 API |
| 搜索、通知、AI | 尚未正式实现 | 独立 WealthAgent 已有 development 进程与协议基线，但 WealthOS 全局 AI 仍是关闭入口；Agent client、搜索、通知和 AI 产品治理尚未形成正式能力 |
| 外部自动交易 | 永久排除 | 券商登录、券商写 connector、自动下单和 PaperBroker 不属于产品，现有门禁阻止重新装配 |

## 当前技术结构

```text
apps/api
  WealthOS 内部 domain / application / infrastructure
  FastAPI API 与 Worker
  QuantGateway application port 与唯一 WealthQuant infrastructure adapter
  SQLAlchemy + Alembic
  Celery Worker 与数据/研究执行

apps/web
  Next.js App Router
  React + TypeScript
  TanStack Query
  shadcn/ui + Radix UI + Tailwind CSS

apps/api/vendor/wealth_quant-0.1.0a6-py3-none-any.whl
  经验证的独立 WealthQuant 发布制品；WealthOS 只通过唯一 QuantGateway 使用

infra / compose*.yml / scripts
  PostgreSQL、Redis、S3 兼容存储
  WealthOS Data Worker、Quant Worker、Prometheus、Grafana
  CI、部署和备份恢复入口
```

数据库事实仍有部分历史模型与目标模型并存。不能因为名称相近就直接合表或删表；每轮开发应先确认事实 owner、真实数据和未来用途。

后端已通过版本化 wheel 建立唯一 `QuantGateway`、兼容预检 API 和风险/优化/回测映射；旧
`wealth_os` 进程内门面、`wealth_quant_data` client 及 Python 研究/回测执行链已移出工程。平台继续
保留数据目录、历史研究/回测读取、风险业务语义和治理事实，不得把这些平台职责误删或反向迁入 WQ。详见
[集成架构](../overview/wealth-quant-integration.md)、[兼容矩阵](wealth-quant-compatibility-matrix.md)与
[迁移关闭记录](wealth-quant-migration-plan.md)。

## 已关闭迁移摘要（历史证据）

以下 M6 摘要按各记录完成时点解释。当前发布身份为 WealthQuant `0.1.0a6`，签名 tag
`v0.1.0a6` 已发布；WealthOS 远端分支已建立。当前依赖、数据库身份和运行边界以本文其它章节、
[兼容矩阵](wealth-quant-compatibility-matrix.md)及实际 lock/Compose 为准。

M6.1 已提供生产强制只读盘点 CLI：数据库会话固定 `default_transaction_read_only=on`，对象存储仅
允许 `ListObjectsV2/GetObject`。项目所有者已确认从未部署 production/staging，当前只进行
development；内容寻址决策将状态更新为 `NOT_APPLICABLE_GREENFIELD`，development 数据继续保留，
首次非开发部署前必须恢复真实盘点。详见[M6.1 状态](wealth-quant-m6-1-production-readonly-inventory.md)。

M6.2 已在独立 WealthQuant `0.1.0a1` 补齐 AKShare/Tushare、fsspec/S3、并发 manifest、native
Qlib、稳定 vectorbt、CVXPY、线性因子风险和旧 identity 只读迁移计划的首个生产适配切片，并更新
本工程固定 wheel。当前仍没有 production/staging 目标证据；这些能力尚未切换旧 writer，详见
[M6.2 状态](wealth-quant-m6-2-production-adapters.md)。

M6.3 已扩展唯一 QuantGateway：兼容预检现在区分代码能力和 optional dependency；平台 DTO 已映射
确定性/CVXPY 优化、线性因子风险、vectorbt 白名单筛选和旧 identity 只读迁移计划。外部来源、对象
发布和 native Qlib 长任务仍必须经受控 Worker，不新增同步 HTTP 计算入口，也不解除 production
cutover 门禁。详见[M6.3 状态](wealth-quant-m6-3-quant-gateway.md)。

M6.4 已建立逐能力 `legacy / shadow / wealth_quant` 路由、hash-only 差异证据、样本 assessment 与
fail-closed 门禁，并把组合优化接为首条真实 API/service 双跑链路。`NOT_APPLICABLE_GREENFIELD` 只在
development 且绑定绿地决定时满足不存在的生产门禁；staging/production 会拒绝该状态。详见
[M6.4 状态](wealth-quant-m6-4-shadow-cutover.md)。

M6.5 已完成绿地边界重审和零阻断退役计划：旧公共 Python 表面一组已 retired；其余九组 API/ORM/
业务编排、审计投影、迁移历史、development 数据和对象均按 WealthOS 平台职责 `KEEP`。当前报告为
`COMPLETE`（1 retired、9 retained、0 blocked、0 ready），没有数据库或对象写入。详见
[M6.5 状态](wealth-quant-m6-5-retirement.md)。

M6.6 已在独立 WealthQuant 工程完成 `open_quant` 稳定 facade、安全 CLI 和 public/v1 API diff 门禁；
数据、实验、模型、制品、回测、风险和组合均可在不启动 WealthOS 时通过普通 Python 调用。WealthOS
该阶段保持当时的 wheel/API 主版本兼容；平台全能力接线已由 M6.7 完成。详见
[M6.6 状态](wealth-quant-m6-6-stable-public-api.md)。

M6.7 已将平台 wheel 精确升级到 `0.1.0a3`，QuantGateway 现覆盖数据、Experiment/Run、模型、
Artifact、Qlib、回测、风险和组合；Snapshot 构建、模型训练、Qlib workflow 和事件回测统一进入
`wealth_os.quant.execute` Worker，并复用 JobRun 的幂等、取消、超时和 stale recovery。API 与 Worker
共享显式 runtime 持久卷，WQ 错误被映射为平台稳定错误码；该阶段建立的可切换基础设施已由 M6.8
在 development 启用。详见[M6.7 状态](wealth-quant-m6-7-gateway-worker.md)。

M6.8 已在 development-only 绿地边界内将可迁移量化核心切到 WealthQuant 权威：新增统一 `/quant`
数据、实验、制品、风险、vectorbt 与原生任务入口，组合优化服从同一决定，旧事件回测与旧 Qlib 创建
入口失败关闭但历史结果继续可读。决定、精确能力和回滚绑定内容哈希；staging/production 明确禁用。
详见[M6.8 状态](wealth-quant-m6-8-development-authority.md)。

M6.9 已将技术事实和平台事实冻结到随 wheel 发布的机器契约，删除旧同步事件回测和平台内 Qlib
执行链、专用镜像与前端旧入口；当前消费 WealthQuant `0.1.0a6` 独立 release manifest。WealthOS
policy 会验证唯一 wheel、内容 hash、精确 lock、禁止反向依赖和旧实现不可恢复。详见
[M6.9 状态](wealth-quant-m6-9-ownership-cleanup-release.md)。

M6.11 已进一步删除 WealthOS 旧 Python runner、参数/vectorbt 扫描、walk-forward 验收、旧 Research
Celery task、Sandbox Gateway 和四个创建 API；历史运行、制品、回测与人工治理继续只读保留。新量化
计算只通过 WealthQuant 公共接口，本地策略直接导入 WealthQuant。详见
[M6.11 状态](wealth-quant-m6-11-python-research-backtest-retirement.md)。

M6.12 已完成 development 的 L1—L4 数据事实切换：标准数据页只读 WealthQuant Snapshot/分区，旧
`/data/standard-items/{code}/read|partitions` 与 Data Worker 技术 writer 已关闭，来源健康、目录、权限
和实时不落库查询继续由 WealthOS 负责。历史表/对象没有删除。详见
[M6.12 状态](wealth-quant-m6-12-l1-l4-data-fact-cutover.md)。

M6.13 已关闭 WealthOS 剩余量化 ORM 技术 writer：RiskSnapshot、PortfolioOptimizationRun、
FactorModelRelease、RunArtifact 和旧 Python Strategy/Signal 不再产生新技术事实；历史查询、研究复核、
既有候选采用/驳回及策略暂停/退役保留。QuantGateway 已补齐原生优化与 Model Registry 事件链。详见
[M6.13 状态](wealth-quant-m6-13-risk-model-artifact-orm-closure.md)。

M6.15 已完成迁移关闭审计，状态为 `CLOSED_DEVELOPMENT_SCOPE`。15 项控制确认 WealthQuant 独立运行、
单向依赖、不可变发布消费、唯一 Gateway/Worker、L1—L4 与全部量化技术事实归属、旧 writer 关闭及
历史数据保护；development 没有未处置 blocker。项目从未部署 staging/production。WealthQuant a6
签名提交已 fast-forward 到远端 `main`，远端 workflow 已移除 PyPI environment、OIDC 写权限和发布命令；
该记录完成时尚未创建 a6 tag 或推送 WealthOS，随后已完成签名 `v0.1.0a6` tag 与 WealthOS 分支发布。
release workflow 仍只构建验证制品，不向 PyPI 发布。详见
[M6.15 关闭审计](wealth-quant-m6-15-migration-closure-audit.md)。

M6.16 已完成前端消费面纠偏：标的详情、再平衡和研究 client 不再调用已删除的 Strategy、Signal、
Backtest、FactorModelRelease 与 PortfolioOptimization API；旧组件和类型已物理删除。新增的 OpenAPI
路径门禁会在全局 policy 中阻断不存在或已退役的前端 API。详见
[M6.16 前端消费面收口](wealth-quant-m6-16-frontend-consumer-closure.md)。

M6.17 已完成单一量化权威收口：WealthQuant 是唯一量化技术事实与计算 owner；WealthOS 删除
legacy/shadow 路由和组合优化后端选择，只能通过唯一 QuantGateway/Quant Worker 消费公共 API。
非开发准入证据继续失败关闭，但不能选择或恢复平台量化后端。详见
[M6.17 单一量化权威](wealth-quant-m6-17-single-authority.md)。

M6.18A 已完成 12 个旧 ORM 消费者拆除：外围量化数据读取不再接触旧 DataAsset、Snapshot、Release、
QualityIssue、SourceSelectionPolicy 或 consumer query port；QuantGateway 新增契约注册表驱动的
canonical catalog + 有界分区读取。底层旧 ORM、repository、migration 与表已在 M6.18C 物理删除。
详见[M6.18A 记录](wealth-quant-m6-18a-old-orm-consumers.md)。

M6.18B 已把外部来源配置、凭证引用、启停、健康投影和审计迁入普通平台库的独立控制面表；FastAPI
来源路由和 Data Worker 不再装配旧 Connector registry、SourceStream 探针或 DataPlatform UOW，
连接测试只经 QuantGateway 调用 WealthQuant 来源 adapter。详见
[M6.18B 记录](wealth-quant-m6-18b-source-control-plane.md)。

M6.18C 已物理删除旧 `domain|application|infrastructure/data`、consumer/runtime、cutover 工具、
专属测试与 30 个 `wealth_data` migration；Alembic 收敛到平台 `Base.metadata` 和四个必要迁移节点。
3 个没有 WealthQuant Snapshot/有界读取契约的旧 live 项已退役，禁止恢复平台 provider proxy。
至此 M6.18A/B/C/D 全部完成。详见
[M6.18C 记录](wealth-quant-m6-18c-legacy-data-retirement.md)。

M6.19 已完成 development 数据库归零：Docker Desktop 正常恢复后，正式入口精确校验 Compose
project/service 标签和数据库 identifier，仅 drop/create `wealth_quant` 并迁移到 `20260819_0126`
head，没有删除 PostgreSQL、Redis、WealthQuant runtime 或制品 volume。运行验收确认 51 个已退役旧表
和 5 个旧 lineage 列均不存在，129 个当前表中除 `alembic_version` 外的业务表全部为空；实际证据见
[M6.19 记录](wealth-quant-m6-19-development-database-reset.md)。该动作发生在 M6.18C 之前，数据库归零
与源码/迁移物理退役分别保留独立证据。

M6.20 已完成数据库结构清理：新增 `20260820_0127`，删除 12 个失效或冗余索引/约束，补齐
10 个当前 ORM 索引。development PostgreSQL 从空库完整重放到 0127 后 `alembic check` 为零漂移，
已清除对象残留为 `0`、所需索引为 `10`、精确重复索引组为 `0`，旧量化表/schema 保持为 `0`。
0127 migration 不删除业务表或业务行；最终绿地验证按批准范围归零了 development 数据库，但未删除
volume，也未触碰 test/staging/production。服务已恢复健康；详见
[M6.20 记录](wealth-os-m6-20-database-structure-cleanup.md)。

M6.21 已修复前端 OpenAPI 契约门禁的三类漏检：路径族前缀不再冒充已发布 endpoint，模板字符串会
解析完整动态参数及其后缀，GET/POST/PUT/PATCH/DELETE 必须与 OpenAPI operation 一致。Data Platform
客户端已收敛为完整 `/api/v1/*` 路径；错误后缀、错误方法、动态不可审计路径和仅前缀命中四类负向
样本均进入 required policy。运行时 OpenAPI manifest、生成 TypeScript schema 和前端实际调用现已
形成闭环；详见 [M6.21 记录](wealth-os-m6-21-contract-gates.md)。

M6.22 已完成 development 发布准入固化：所有架构与 production 显式安装 WealthQuant
`optimization` extra，Qlib 继续只在 AMD64 安装；已无执行对象的旧 Data Platform S3 job/skip 同步
退役，核心 API 要求零 pytest skip。ARM64 完整容器门禁、不可变 PostgreSQL 备份与双目标恢复、
0127 catalog 零漂移、全栈健康和 Chrome 登录→标准数据→WealthQuant Snapshot 空状态路径均已通过。
该记录不代表 staging/production 已部署；详见
[M6.22 记录](wealth-os-m6-22-delivery-freeze.md)。

## 当前 Web 入口

认证后当前存在的主要页面：

- 工作台：`/home`。
- 数据：`/data/sources`（外部数据源）与 `/data/assets`（标准数据）；其它旧数据页面已删除。
- 研究：`/research/projects`、materials、evidence、hypotheses、events、watchlists、instruments；证券详情位于 `/research/instruments/[marketCode]/[symbol]`。
- 量化：`/quant/projects`、experiments、models、artifacts；项目创建入口为 `/quant/projects/new`。
- 组合：`/portfolio/accounts`、positions、targets、performance。
- 风险：`/risk/issues`、alerts、exposures、exceptions。
- 决策：`/decisions/proposals`、records、external-facts、reconciliation。
- 复盘：`/reviews/decisions`、periodic、attribution、actions。
- 任务：`/tasks/attention`、runs、notifications、search。
- 设置：`/settings/onboarding`、security、connections、preferences、backups、activity、system。

主导航使用工作台、数据管理、投资研究、量化分析、组合管理、风险管理、投资决策、复盘、任务管理和设置十个入口；除工作台外，一级入口只展开或收起二级菜单，具体工作区页面可直接访问。

已经退役的 `/dashboard`、`/workflows`、`/learning`、`/orders`、`/brokers`、`/performance`、`/markets`、`/news`、`/watchlists`、`/strategies`、`/backtests`、`/system`、`/settings/sessions` 和旧交易执行路径不提供兼容跳转。

## 数据能力

当前标准数据目录包含 27 项 WealthQuant Snapshot 产品投影，覆盖证券身份、交易日历、日 K、停复牌、复权因子、公司行动、财务、指数、基金、宏观与利率等量化输入。原 3 项 live 契约已在 M6.18C 退役；平台不再提供通用 DataAsset 目录或第二套 L1—L4 分区物化链路。

当前 WealthOS 保留的平台数据能力：

- 独立来源控制面：WealthQuant capability 投影、凭证引用、启停、健康观察与配置审计。
- 27 项标准产品目录投影，以及通过 QuantGateway 进行的 Snapshot catalog、manifest 分区和有界读取。
- 数据/研究 Job 的平台编排、幂等、取消、超时、恢复、审计和用户可见状态。
- WealthQuant runtime 与 artifact reference 的持久化挂载、健康检查和结构化错误映射。
- 平台权限、secret 最小注入、来源配置审计和业务对象对量化制品的稳定引用。

DataContract、Parquet、manifest、质量、lineage、PIT、DatasetSnapshot 和 QueryReceipt 的核心实现与
技术事实均归 WealthQuant；它们不再由 WealthOS ORM、旧 Data Worker 或平台第三方来源包直接实现。

当前主要问题不是在 WealthOS 内继续扩建数据平台，而是把已冻结的现有时间/数据契约接入 WealthQuant，并证明直接 Python 与平台 adapter 能生成相同的历史 Universe、Feature 与 DatasetSnapshot。WealthQuant M3 已用完全合成样本证明历史 PIT、L3 Universe/Feature/Label、L4 精确血缘和泄漏门禁；WealthOS 的 `cn_a_universe` 仍只有平台代码侧定义，尚未通过 QuantGateway 使用该能力，也未完成真实数据的 L3 分区持久化、生产物化或 Release 切换。

## 量化与研究能力

已经实现的量化底座包括：

- Strategy、StrategyVersion、StrategyRun 和 Signal 历史只读/治理投影；不再是新技术事实 writer。
- BacktestRun、净值点、成交和报告历史投影；新回测结果只归 WealthQuant。
- WealthQuant 原生事件回测、vectorbt 结构化初筛、walk-forward 验证与前视审计。
- WealthQuant 原生 Qlib 工作流、模型与安全制品；WealthOS 保留历史 ResearchRun、RunArtifact 和 FactorModelRelease 投影。
- 历史研究人工 review、既有策略暂停/退役和历史健康检查读取；旧晋级与健康重算已关闭。
- 数据治理快照（DatasetSnapshot）/Release、代码、参数、环境和结果 hash 证据。

旧研究页面中的内部恢复链接已经改到正式量化模块，后续按已确定的中低频目标链路把仍有价值的能力接入 `/quant/projects` 等具体工作区。

兄弟工程 WealthQuant 已完成固定 L4 上的 Experiment/Run、失败记录、安全内容寻址 Artifact、Ridge、参数扰动、Validation、append-only Model Registry、Qlib 受控端口与回测闭环，并已通过唯一 QuantGateway/Quant Worker 接入平台。现有 WealthOS ResearchRun/RunArtifact 只承担历史读取与业务治理，旧 writer 失败关闭。

OS-P01 首个纵向切片已经形成：WealthQuant `0.1.0a6` 可从固定 L2 STANDARD 历史执行 PIT，生成
UniverseSnapshot、简单动量 FeatureSnapshot 和 inference DatasetSnapshot，再生成研究信号并在下一
交易日进入事件回测。WealthOS 只通过 QuantGateway 映射这一公共能力；直连与 Gateway 的三个 manifest、
信号、回测和 workflow hash 已由同一黄金样本证明一致，重复运行复用 manifest，同日执行失败关闭。

当前代码中的 walk-forward、Qlib、风险预算、优化和再平衡可作为新量化蓝图的实现起点，但不能据此声称已经具备完整决策支持链。特别是 5/20/40 日横截面与独立下侧风险、环境路由/模型可靠度/OOD、结构化事件/HumanInsight、建议状态和 PaperPortfolio 仍需按 OS-P01—OS-P04 分轮设计、实现和验收。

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

现有 JobRun、DataRun 和 ResearchRun 继续承担当前执行。Task 产品化位于开发计划 OS-P06，具体设计到对应开发轮次再确认。

## 当前主要缺口

按当前开发顺序：

1. OS-P01：首个 PIT → UniverseSnapshot → DatasetSnapshot → 简单信号 → T+1 回测纵向切片已完成；下一步接入 A 股真实契约、复权/财务/证券历史、质量阻断和恢复演练，再形成平台查询回执与页面回读。
2. OS-P02：在现有量化页面框架中接入可复现运行、比较、复核和采用方式。
3. OS-P03：在现有研究页面框架中接入研究项目、材料、证据、假设和人工结论。
4. OS-P04：在组合、风险和决策页面框架中接入可信事实与人工决定流程。
5. OS-P05：在复盘与工作台框架中接入决定、结果和改进行动。
6. OS-P06：在任务页面框架中实现 Task、ProgramRun、通知和搜索。
7. OS-P07：最后实现受控 AI、完整导出恢复和发布验收。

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
3. [WealthQuant 集成架构](../overview/wealth-quant-integration.md)
4. 本文
5. [开发计划](wealth-os-development-plan.md)
6. [测试指南](../development/testing.md)
7. 涉及前端时完整阅读[前端 UI 开发规范](../development/frontend-ui.md)

只有在处理首次非开发部署、回滚或迁移审计时，才额外阅读[迁移关闭记录](wealth-quant-migration-plan.md)和对应 M6 证据。

代码、迁移、测试、运维和用户流程一致后，能力才能标记为可用。历史测试数字和旧计划结论不能替代当前工作树验证。
