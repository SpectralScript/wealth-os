# 系统架构

类型：稳定设计
状态：维护中
最后核验：2026-08-09
权威范围：目标运行时拓扑、组件边界、数据存储、任务执行、安全隔离与部署演进

> 本文描述目标架构和必须保持的边界，不表示所有组件已经落地。当前实现与目标之间的差距见[当前状态](../../../project/status.md)，实施顺序见[路线图](../project-history/roadmap.md)。

## 架构目标

WealthOS 采用“模块化单体控制面 + 通用 Workflow Runtime + 隔离 Worker + 可插拔外部适配器”。个人中低频规模下保持单机或家庭服务器可运行，同时把高风险、长耗时和外部连接隔离为独立进程。WealthQuant 作为量化模块运行于同一控制面和 Worker 边界内。

核心原则：

- 控制面单体优先，避免过早微服务化。
- 长任务全部异步、持久化、可取消、可重试和可恢复。
- 研究代码、数据任务和券商连接分别隔离。
- PostgreSQL 保存业务事实，Redis 不保存唯一事实。
- 大规模行情和研究数据使用列式文件，不把所有时序数据写入业务库。
- 研究、回测、模拟和实盘共享领域契约。
- 任何外部副作用都必须幂等、可审计和可对账。

## 目标运行时

```mermaid
flowchart TB
    User["用户"] --> Web["Next.js 决策工作台"]
    Web --> API["FastAPI 控制面"]

    API --> Workflow["WorkflowRun / Task / Approval / Audit"]

    API --> PG["PostgreSQL 业务事实库"]
    API --> Redis["Redis 队列与短期缓存"]
    API --> Objects["对象存储 / 本地制品目录"]

    Redis --> DataWorker["Data Worker"]
    Redis --> ResearchWorker["隔离 Research Worker"]
    Redis --> PortfolioWorker["Portfolio / Risk Worker"]
    Redis --> ExecutionWorker["Execution Worker"]
    Redis --> ReportWorker["Report / Review Worker"]

    DataWorker --> Lake["Parquet 数据湖"]
    ResearchWorker --> Lake
    ResearchWorker --> DuckDB["DuckDB / PyArrow"]
    ResearchWorker --> Engine["统一事件回测引擎"]
    PortfolioWorker --> Engine

    ExecutionWorker --> Gateway["Broker Gateway"]
    Gateway --> Broker["Paper Broker / 券商"]

    DataWorker --> PG
    ResearchWorker --> PG
    PortfolioWorker --> PG
    ExecutionWorker --> PG
    ReportWorker --> PG

    API --> Obs["日志、指标、追踪、告警"]
    DataWorker --> Obs
    ResearchWorker --> Obs
    PortfolioWorker --> Obs
    ExecutionWorker --> Obs
```

### Workflow Runtime

`WorkflowRun` 是跨域编排事实，不替代 ResearchRun、DataRun、TargetPortfolio、RiskSnapshot、Order 或 Review 等领域对象。它通过稳定对象 ID、版本、状态和证据引用现有事实，并集中保存人工确认、唯一下一步、结果位置与回读状态。运行目录固定为 `WA-WF-01..11`，API 不能接受未登记工作流 ID。

## 控制面

### Web

`apps/web` 继续使用 Next.js App Router、React、TypeScript、Tailwind CSS 和 shadcn/ui。前端是投资决策工作台，不承担业务事实推导或券商连接。

```text
src/app/                 路由、布局和页面装配
src/features/            领域工作区和业务交互
src/components/layout/   全局上下文、导航和工作台结构
src/components/ui/       shadcn/ui 基础与通用组件
src/lib/                 typed API client、认证和工具
src/types/               API 契约类型
```

研究代码编辑器采用 CodeMirror 6，金融图表优先使用 ECharts SVG。研究/验收契约版本集中在不导入 numpy、pandas 或 vectorbt 的轻量模块，API 与 Broker Worker 可以复核证据而不加载研究运行时。组件和交互必须遵循[前端 UI 开发规范](../../../development/frontend-ui.md)。

### API

`apps/api` 继续使用 FastAPI、Pydantic、SQLAlchemy 2 和 Alembic。API 负责鉴权、命令接收、查询装配、审批和任务编排，不在 HTTP 请求内执行耗时研究或数据同步。

目标代码边界：

```text
app/api/                 HTTP 协议、鉴权和错误映射
app/application/         用例、命令、查询和事务边界
app/domain/              领域对象、状态机、策略接口和不变量
app/infrastructure/      ORM、队列、对象存储和外部适配器
app/workers/             数据、研究、组合、执行和报告任务入口
app/migrations/          Alembic 迁移
```

现有目录无需一次性搬迁；新增和重构模块逐步向该依赖方向收敛。路由不能复制业务规则，ORM model 不能成为跨层业务接口。

## Worker 平面

| Worker | 负责 | 禁止 |
| --- | --- | --- |
| Data Worker | 数据抓取、标准化、质量、快照和公司行动 | 直接生成投资结论或订单 |
| Research Worker | 因子、回测、参数扫描、walk-forward 和报告 | 访问生产券商凭证、在 API 进程内执行用户代码 |
| Portfolio / Risk Worker | 目标组合、再平衡、优化、风险和压力测试 | 绕过 `InvestmentPolicy` |
| Execution Worker | 订单提交、撤单、状态同步、成交和对账 | 接受未经批准的 `OrderPlan` |
| Report / Review Worker | 绩效、归因、策略健康度和周期报告 | 修改原始订单或成交事实 |

初期使用 Redis + Celery 管理任务。业务运行状态由 PostgreSQL 中的 `JobRun`、`JobStep` 和领域运行对象保存；Redis 丢失时不能丢失已接受的业务事实。若未来任务依赖和恢复复杂度明显超出 Celery 能力，再评估 Prefect 或 Temporal，不提前并存两套编排体系。

当前落地时，官方汇率与 A 股停复牌状态维护使用始终运行的 `data-worker/data-scheduler` 和 `data` 队列，研究任务使用可选的 `research-worker/research-scheduler`，账户快照复核使用独立的 `broker-worker/broker-scheduler` 和 `broker` 队列。Data Worker 当前承接 Federal Reserve H.10 FX 和 TuShare `suspend_d`，后续数据集按相同边界迁入；Research profile 的启停不会影响正式数据维护。Broker Scheduler 只负责发现到期绑定并投递检查，账户绑定、快照、对账运行、差异和安全开关全部以 PostgreSQL 为事实来源；Redis 不保存任何唯一调度事实，各 Scheduler 也不拥有开放实盘的权限。

跨币种资金准备采用“再平衡需求 → 换汇计划 → 一次性结算 → 重算建议”的独立状态机。Portfolio 服务只负责按本位币识别缺口并冻结需求，换汇服务负责汇率/成本报价、审批和账户级事务，证券订单服务只接受重新计算后不再有资金缺口的建议。simulated 结算可在 PostgreSQL 事务内写入双边现金流水；paper/production 必须经券商 connector、外部执行事实和对账状态推进，不能复用本地余额修改。这样不会把估值、资金转换与证券执行压缩成一个不可审计动作。

券商凭证主密钥只注入 API 控制面和需要调用 connector 的 Broker Worker。API 负责权限校验、信封加密和版本管理；Broker Worker 只能在固定 connector 适配边界按需解密。Research Worker/Scheduler、Broker Scheduler、Web、研究容器和供应商 connector 均不接收主密钥。数据库只保存每凭证随机数据密钥的 AES-256-GCM envelope，主密钥由部署 secret manager 保存并使用 current/previous 版本完成无中断重包裹。

## 任务执行契约

所有长任务统一遵守：

1. API 接收请求后校验权限和参数，创建持久化运行记录。
2. 返回 `202 Accepted`、`run_id` 和查询地址，不保持长 HTTP 连接。
3. Worker 通过租约领取任务，定期写入 heartbeat 和结构化进度。
4. 每个步骤声明输入、输出、幂等键、重试策略和超时。
5. 任务可进入 `queued`、`running`、`succeeded`、`failed`、`cancelled`、`timed_out`。
6. 重试只重放安全步骤；外部订单副作用必须先查询后决定是否重试。
7. 结果和制品写入对象存储，摘要和引用写入 PostgreSQL。
8. 日志不得包含 secret、个人敏感数据或券商完整回执。
9. 领域运行根据数据和验收策略计算质量门禁；只有门禁通过后才能由用户批准，复核状态变化必须带版本并写审计。

跨事务发布任务和领域事件时采用 transactional outbox，避免“数据库已提交但任务未发送”或相反情况。

## 研究执行隔离

当前或未来任何 Python 策略源码都不能在 API 进程内直接 `exec`。目标 Research Worker 至少具备：

- 每次运行使用独立容器或等价沙箱。
- 默认禁止网络。
- 只读基础文件系统；数据快照通过受限标准输入传入，或使用只读快照挂载，不使用宿主共享可写目录。
- 单独的临时工作目录。
- CPU、内存、进程数、文件大小和运行时间限制。
- 依赖白名单或版本化研究镜像。
- Numba 编译缓存只能写入任务临时目录；BLAS、OMP、Numba 和表达式引擎固定单线程，吞吐由受控 Worker 并发扩展。
- Research Worker 与研究容器不挂载 Docker socket、应用数据库凭证或券商 secret；若单机部署使用 Docker，socket 只允许由固定命令的独立 Sandbox Gateway 持有。
- 标准输出、异常和制品大小受限。
- 支持取消、超时终止和残留进程清理。

研究环境通过 `environment_hash` 标识，策略结果同时记录 `code_hash`、`dataset_snapshot_id`、`market_rule_version` 和 `cost_model_version`。

## 数据与存储

### PostgreSQL

保存身份、审计、市场主数据、DataHub 元数据、策略与实验元数据、组合、风险、订单、成交、对账、绩效和任务状态。Alembic 是结构演进的唯一方式。

### Parquet 数据湖

保存行情、财务时间序列、因子、特征和大型研究中间结果。推荐分层：

```text
raw/          供应商原始数据或原始文件引用
canonical/    统一证券、字段、时区和精度的数据
feature/      因子和派生特征
snapshot/     冻结的数据集清单与版本引用
artifact/     回测、扫描、图表和报告制品
```

DuckDB、PyArrow 和 Polars/Pandas 用于本地列式查询和转换。核心元数据与清单仍写入 PostgreSQL。

### 对象存储

开发环境可以使用本地目录；staging/production 使用 MinIO 或兼容 S3 的对象存储。保存公告原文、冻结数据快照及 manifest、受限执行日志、研究报告、权益曲线、订单导出和恢复制品。研究快照写入前必须复核 canonical hash；浏览器默认只按需读取 manifest、日志和结果，不自动加载大快照。

### Redis

只用于 Celery broker、短期缓存、互斥和限流。任何需要审计或恢复的状态必须落入 PostgreSQL 或对象存储。

ClickHouse 不作为目标架构的默认核心依赖。只有在 Parquet + DuckDB 无法满足已验证的交互式查询和数据规模时才引入。

## 研究与回测引擎

采用双引擎但统一结果契约：

- 快速研究引擎：vectorbt、NumPy、Polars/Pandas，用于因子分析、参数扫描和候选策略探索。
- 事件验收引擎：项目统一引擎，模拟交易日历、订单、成交、现金、公司行动、费用和市场限制。

两类运行都写入统一的 `ResearchRun` / `BacktestRun` 体系。策略进入模拟盘或实盘前，必须由事件引擎复核；向量化结果不能单独成为上线证据。

当前已有两个互补的 vectorbt 适配边界：

- `vectorbt-order-replay-v1` 接收事件引擎规范成交带，独立重放现金、持仓、费用和逐日估值，按版本化容忍度形成 blocking 一致性门禁。
- `vectorbt-target-weight-scan-v1` 接收策略无副作用输出的纯目标权重矩阵，按“决策日收盘生成、下一交易日开盘执行”的固定语义快速初筛参数；短名单再交给事件引擎按整数手、最低佣金和正式执行语义精确复排。

选中候选必须通过逐交易日截断数据的 point-in-time 前缀审计、目标权重与事件路径信号逐点比较，以及事件订单带重放。快速扫描的比例费用结果只用于排序，不冒充真实成交；全样本探索无论结果多好都不能单独成为上线证据，仍需 v2 walk-forward、人工复核和不可变策略版本晋级。

晋级服务以 `StrategyVersionPromotion` 保存版本化证据，而不是给策略写一个可随意切换的布尔值：

```text
已批准的 vectorbt 双路径探索
  + 已批准的 v2 walk-forward 验收
  + 同一源码 / 市场 / 证券 / 数据依赖 / 稳定参数
  -> 不可变 StrategyVersion
  -> StrategyVersionPromotion
  -> BrokerLiveAdmission 创建时复核
  -> 每次 production 提交再次复核
```

任一关联研究运行重新打开或驳回都会撤销晋级。复核路径重新解析完整结果契约，并比较复核代次、源码哈希、参数和数据依赖；不能只相信历史 `promoted` 状态。Python 版本没有活动晋级即失败关闭，内置版本作为显式兼容类型处理。

策略健康采用“当前摘要 + 不可变历史”双层模型。常驻 Data Scheduler 每日投递轻量数据库任务，不依赖可选 Research Sandbox；Data Worker 复用晋级校验契约，生成日级唯一 `StrategyHealthScanRun` 和版本级 `StrategyHealthCheck`。关注项只进入人工复核队列，阻断项保留根因后自动暂停并审计，系统绝不自动恢复。实盘准入和订单提交仍即时重验，定时扫描是提前发现证据老化的防线，不能替代提交时门禁。

兼容期内旧事件引擎继续保存 `BacktestRun`、权益、交易和报告明细。新建记录必须带 `owner_user_id`，所有查询按用户隔离；迁移前无所有者记录保持只读公共语义。正式 Python 研究以 `ResearchRun + RunArtifact` 为权威事实，客户端不再从任务表读取大结果。

## 外部数据边界

所有数据经 DataHub 接入。数据产品契约、来源政策、管线步骤、快照发布、质量门禁、前端用例和迁移原则以[数据模块架构与用例](../../../overview/data-module-architecture.md)为权威来源；本文只保留运行时边界。

```text
DataProductSpec
  -> SourcePolicyVersion
  -> PipelineRun / JobRun
  -> RawObject
  -> CanonicalPartition
  -> QualityCheckResult
  -> DatasetSnapshot
  -> DatasetRelease
```

DataHub 必须支持：

- `effective_at`、`known_at` 与 `ingested_at` 三时态语义。
- 证券代码变更、退市和跨市场映射。
- 原始价与不同复权口径分离。
- 公司行动和财报披露时间。
- 可版本化交易日历和市场规则。
- 主源、备源、差异比较和新鲜度。

业务服务不能直接依赖 TuShare、AKShare 或其它供应商字段。

目标架构中 API 不在 HTTP 请求内执行真实同步，“立即执行”只改变队列优先级，仍由 Data Worker 通过统一步骤运行。`cn_a_daily_bars` 的产品 API、旧任务兼容入口和 bootstrap 日 K 步骤已满足该边界；其它尚未迁移的旧数据集仍是受控兼容例外。大型 provider payload 写入对象存储，行情、财务、因子和其它规模化时间序列写入 canonical Parquet，PostgreSQL 只保存元数据、清单、小型业务事实和有界读模型。

研究、回测和风险通过冻结 `DatasetSnapshot` 的查询端口读取 Arrow/Parquet 数据；交易只读取通过 `ProductionDataGate` 验证的 production release 或其可重建热投影。获取模式、对象布局、查询契约和各业务域使用规则见[数据模块架构与用例](../../../overview/data-module-architecture.md)。

证券身份解析先把用户输入或 provider symbol 映射到永久 `instrument_id`，再进入行情、研究和交易链。`InstrumentIdentifier` 负责有效期与已知时点，`CorporateAction` 负责不可变事件修订；裸 ticker 只保留在边界兼容层。当前身份查询、画像、日 K、复权因子、基础财务和正式研究快照已使用该层，持仓与订单表的 instrument_id 迁移按 P1 后续切片完成。研究行情会按永久身份跨 ticker 聚合，并把映射写入 protocol v3 snapshot/manifest 和 `ResearchRun.universe`。系统以 `CN` 为 A 股主数据编码，并在 provider 边界兼容 `CN_A`。

当前通用数据项按来源版本追加写入，研究运行以交易日 09:15（Asia/Shanghai）作为日频决策时点：先剔除尚未生效或尚未披露的记录，再按 provider 与业务主键选择当时最新修订。原始版本、选择结果、时间范围、查询规则和证券身份写入 protocol v3 的冻结 snapshot/manifest。该规则解决财务与公告的事后修订覆盖问题；公司行动的 provider 接入和回测处理仍按 P1 后续切片收敛。

日线执行使用 `daily-open-decision-v1`：

```text
上一交易日完整数据
  -> before_trading_start（委托排队）
  -> 当日 open 已知（盘前委托成交）
  -> open / every_bar / handle_data（仅 open 可见并按 open 成交）
  -> 当日完整 OHLCV 已知
  -> close / after_trading_end（委托排队到下一交易日 open）
  -> 收盘净值
```

因此开盘决策的 `history` 不包含当日日线，`current_data` 也不泄漏当日 high、low、close、volume 或 amount。该模型面向日频/周频个人策略，不声称复原真实盘中路径；需要分钟级撮合、涨跌停排队或部分成交时必须使用后续事件引擎。

## 交易执行边界

```text
TargetPortfolio
  -> RebalanceProposal
  -> portfolio risk
  -> OrderPlan
  -> order risk
  -> approval
  -> Execution Worker
  -> BrokerGateway
  -> Order / Trade
  -> reconciliation
```

`PaperBroker` 与真实券商共享 `BrokerGateway` 合约。实盘和模拟只替换最后一段适配器，不能替换前面的组合、风控和审批链路。前端永远不直接调用券商。

账户只读同步另有独立 connector 边界：Broker Worker 按 connection ID 使用最小权限 token 调用固定的 `/v1/accounts/{external_account_id}/snapshot`，connector 只把 QMT（miniQMT）或 PTrade 供应商对象归一为内部快照 schema。核心系统不加载供应商 SDK，也不把数据库、JWT 或下单凭证交给 connector；网络、协议或 schema 失败进入正式对账差异和安全门。

目标 connector 仅包括 QMT（miniQMT）agent 和 PTrade agent，通常运行在受控 Windows 主机并通过受限内部网络与 Broker Worker 通信。两者必须以账户白名单、独立 token、连接级回调密钥和固定协议隔离；只读覆盖不完整时不得形成影子运行证据，真实写入 endpoint 必须经过独立准入。现存 IBKR connector 属于遗留实验实现，不再是部署拓扑或支持路径。

生产提交除全局开关、安全开关和最新完整对账外，还要求活动的版本化 `BrokerLiveAdmission`。准入以 `BrokerShadowObservation` 和正式市场日历证明至少 20 个交易日，固定 production 账户、L2 人工确认、策略版本、标的、市场、单笔/单日金额、时区时段和到期时间；提交路径每次重验，任何缺失都 fail-closed。

## 可观测性与恢复

每个请求、任务、研究运行、再平衡建议和订单链使用相关 id 串联。至少提供：

- JSON 结构化日志和日志脱敏。
- API、Worker、队列、数据新鲜度、任务延迟、订单和对账指标。
- OpenTelemetry 兼容 tracing。
- 失败任务、陈旧 heartbeat、数据质量、对账差异和安全门告警。
- PostgreSQL、对象存储和配置的备份 manifest。
- 定期恢复演练和演练记录。

风险和订单告警必须能区分“需要立即处理”“当日处理”“观察”，避免所有异常都成为同等优先级。

## 部署演进

| 阶段 | 部署形态 |
| --- | --- |
| 开发 | Web、API、PostgreSQL、Redis、本地对象目录和按需 Worker |
| 测试 | 隔离数据库、固定数据快照、无网络研究容器和 PaperBroker |
| staging | 与生产同构的 Compose、MinIO、全部 Worker、模拟券商和监控 |
| production | 单机或家庭服务器 Compose；券商 Gateway 可运行于独立受控主机 |

保持 `scripts/wealth-os` 为环境组合和发布入口；`scripts/wealth-quant` 仅作为保留旧 Compose 命名空间的弃用兼容入口。若券商 SDK 只支持 Windows，可将 Gateway 部署为独立 agent，通过受认证的窄接口与 Execution Worker 通信，核心系统不因此迁移到 Windows。

## 架构决策边界

- 保留 FastAPI、Next.js、PostgreSQL 和 shadcn/ui。
- 引入 Celery、Parquet、DuckDB 和隔离 Worker 是目标架构的必要变化。
- 优先复用成熟量化框架的局部能力，不把整个系统托管给单一框架。
- 暂不引入 Kafka、Kubernetes、服务网格、大量微服务或自研优化器。
- 新基础设施必须说明事实归属、失败语义、备份、恢复、监控和退出方案。

框架复用策略见[量化框架与技术选型](../../../reference/quant-frameworks.md)，领域对象见[领域模型](domain-model.md)。
