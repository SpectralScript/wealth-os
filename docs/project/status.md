# 当前状态

类型：项目状态
状态：维护中
最后核验：2026-08-12
权威范围：当前实现成熟度、进行中工作、已知缺口与接手信息

## 状态摘要

| 维度 | 状态 | 说明 |
| --- | --- | --- |
| WealthOS 平台升格 | P01-G01 完成，P01-G02 进行中 | 最终壳层与十个一级入口已完成；G02-T01..T06 已建立 Task、ProgramRun、一次性迁移、列表、普通详情与独立高级诊断，下一切片为恢复命令规则 |
| 工程基础 | P00-G04 COMPLETE，工程、CI 与备份恢复基线绿色 | [工程基线快照](wealth-os-engineering-baseline.md)冻结 dirty worktree、工具/依赖和 CLI；[API 工程绿色基线](wealth-os-api-engineering-baseline.md)恢复宿主 API/SDK；[全栈运行验证基线](wealth-os-full-stack-validation-baseline.md)记录 T03 Docker verify `532.49s`；[最小 CI 与耗时基线](wealth-os-ci-baseline.md)建立三层 required、arm64/S3/备份恢复扩展、精确 skip 与 audit 门禁；[PostgreSQL 备份恢复基线](wealth-os-backup-restore-baseline.md)进一步验证 migration head、不可变 manifest/checksum、保护性恢复和同一备份连续恢复两次。T04 linux/arm64 full `465.82s` 返回 0：API/SDK 1,068 passed/2 skipped、Web 319/319；T05 Docker 演练的合成数据计数/hash、表数与 Alembic revision 一致且资源已清理 |
| 文档体系 | 当前权威已重建 | 产品、架构、开发、运维、参考、项目和历史七类职责已分离；129 项需求可与 12 份权威产品文件自动对照，当前 290 个能力文件均已回链需求并标记复用/改造/退役/待定；旧路线、迁移证据、券商/自动交易方案和旧设计资产集中归档，未来任务从开发主计划选择 |
| 事实所有权 | Task/ProgramRun 领域契约部分建立，持久化迁移未执行 | 12 个目标事实组均有唯一 owner，43 项映射覆盖 140 个当前 ORM 类；Task 与 ProgramRun 已有独立纯领域契约，Decision、Connection 和 AI 仍明确缺失，当前重叠事实须按阶段任务迁移 |
| 状态语义 | Task/ProgramRun 目标状态与读模型分层已实现，其余冲突继续受控 | 7 个状态层分别定义转换、终态和恢复；Task 六态与 ProgramRun 五态/attempt 状态机已落地，T04..T06 均保持 Task/ProgramRun/attempt/证据状态独立，旧 Workflow schema 已删除；当前 92 个 Python 枚举、2 个 API Literal、96 个 ORM 字段、139 个 schema 字段及 25 个 Web 文件可自动追踪 |
| URL 迁移 | 最终一级导航已切换，其余 canonical 子页面待分片实施 | 38 个页面、31 个主导航路径、20 个 workspace/alias、16 个深链根路径和全部路由消费者/字面量生产文件已有 canonical 去向；registry 只解析 canonical path，`/dashboard`、`/workflows`、`/learning`、`/orders`、`/brokers`、`/performance` 及旧交易计划/执行/记录路径均直接 404。量化与任务两个计划一级入口保持禁用且无 href |
| 产品边界审计 | P00-G02 COMPLETE | T01..T07 已解决文档冲突并物理删除 PaperBroker、真实券商 connector、凭证/准入 UI 与执行装配；执行边界扫描的外部 HTTP 写、adapter、调度、Compose 服务、公开配置和券商 SDK 导入均为 0，离线账单与合法历史事实保持受保护 |
| 代表性产品证据 | P00-G03 COMPLETE | T01..T05 已建立可信组合、导入失败/恢复、研究、量化和决策复盘事实；T06 将最终十个一级入口与全局 AI 冻结为 77 个正式页面状态、桌面/窄屏契约和五条恢复旅程。目标页面仍待 P01..P07 实施，状态 fixture 不冒充已上线能力 |
| 数据平台 | G9 已完成，满足发布准入 | 13 个正式 DataAsset、durable Worker/outbox、production 数据面、API/SDK/Agent、七个工作区、四类消费者和可观测性均已闭合；旧系统已清除 |
| 生产切换 | 未授权、未执行 | `DM-64` 第三次全链路验收已通过；`DM-59` 仍需对具体 production 环境、制品版本和维护窗口单独授权 |
| 研究流程 | 可用并持续增强 | 自选股、新闻、策略、信号、回测、参数扫描、Qlib、冻结数据证据和人工复核 |
| 历史交易流程 | 外部执行实现已物理删除 | 组合、持仓、再平衡建议、风险、历史记录、离线账单和无副作用分析保留；PaperBroker、真实 connector、券商凭证/准入、真实 FX 自动提交和外部 adapter 端口已删除，模拟订单只允许 `simulated/sandbox` |
| 复盘流程 | 可用并持续增强 | 日度、单笔、错误、月度、FIFO/币种归因、TWR、基准和回撤 |
| 用户任务编排 | Task/ProgramRun、迁移、列表、普通与高级详情契约完成，产品面未上线 | 普通详情提供业务对象、时间线、逐次运行和恢复摘要；[Task/ProgramRun 高级运行详情读模型](wealth-os-task-advanced-detail-read-model.md)以独立 `VIEW_ADVANCED` 权限提供 runner、AutomationPlan、attempt、checkpoint 和执行身份并严格脱敏。尚无持久化、目标 API 或 `/tasks` 页面；命令待 T07，Workflow 产品面已删除，Job 待原子切换 |
| 生产运行 | 本地基线已验收 | 四环境 Compose、独立 Worker/Scheduler、可选强隔离 Sandbox Gateway、监控与备份恢复；目标环境现场验收待完成 |
| 真实自动交易 | 永久排除，已授权物理删除实现 | WealthOS 不处理券商登录、验证码、券商写接口或自动下单；运行装配已关闭，用户确认 connector 无历史数据并授权 T07 物理删除真实 connector 与 PaperBroker；合法离线事实能力不受影响 |

## 当前用户路径

认证后侧栏固定为工作台、数据管理、投资研究、量化分析、组合管理、风险管理、投资决策、复盘、任务管理和设置；量化分析、任务管理仅展示 planned 原因，不生成页面 href。当前主要工作区：

- 工作台与运行：`/home` 是唯一工作台入口；旧 `/dashboard` 和 `/workflows` 均已删除且不重定向。工作台保留业务决策流程并把待办送回原业务对象；未来任务和运行证据由 `/tasks`、Task 与 ProgramRun 实现。Workflow API/service/schema 已删除，ORM/表只为逐环境一次性数据审计迁移暂留，验证后删除。
- 市场与证券：有效能力并入投资研究；`/instruments`、`/watchlists` 及详情深链待后续切换 research canonical 子路径，不再显示独立一级项。
- 数据：`/data`、`/data/assets`、`/data/sources`、`/data/automations`、
  `/data/runs`、`/data/quality`、`/data/snapshots`、`/data/access` 及详情深链。
- 研究：`/research`、`/research/[workspace]`，以及行情、证券、自选股、新闻、策略和
  回测页面。
- 组合与风险：`/trading` 及 overview、positions、rebalance、risk 工作区；仍有未来用途的组合、持仓、调整建议和风险能力继续保留。
- 投资决策：`/decisions` 独立于复盘，当前只读展示已发生的外部事实并链接有效建议/风险能力；不提供订单计划、模拟执行或券商写入。
- 复盘：`/reviews`、`/reviews/[workspace]`；旧 `/performance` 不再提供兼容跳转。
- 设置：`/settings`、`/settings/connections`、账户安全、组合账户与系统状态；连接中心只开放已有数据源入口，知识/工具连接等待公共契约。AI 由所有页面顶部的全局按钮打开抽屉，当前不发送数据。

`/learning` 聚合页已删除且不提供兼容跳转；学习改进行动进入复盘，未来事项由 Task 承接，Obsidian 连接留在设置连接管理。

旧 `/data/items`、`/data/products`、`/data/legacy/*`、`/market-data` 以及相应 API
不存在，也不提供重定向、facade、fallback、dual-read 或 dual-write。

## 数据平台稳定能力

- 正式目录包含证券身份、交易日历、日 K、停复牌、复权因子、公司行动、财务事实、
  FX、利率曲线、GICS、ETF 持仓、市场文档和派生特征共 13 个 DataAsset。
- Connector/Stream、Source/SourceStream、DataContract、
  MaterializationDefinition、SourceSelectionPolicy、QualityPolicyVersion 和
  AutomationPolicy 都是版本化控制面对象。
- 手工、立即、定时、周期和发布触发统一创建 DataRun；outbox publisher、五种
  `RunTarget` 的 TaskRun DAG、RunPartition、lease、checkpoint、重试、dispatcher 和
  Worker 已形成可恢复执行闭环，Snapshot 发布后才推进 watermark。
- 原始对象内容寻址，ExtractionEvent 独立记录每次提取；canonical Parquet、
  AssetMaterialization、AssetCheckResult、QualityIssue、DatasetSnapshot 和
  AssetRelease 都具有不可变或追加式语义。
- development/local 与 production 查询都固定具体 Snapshot/Release，通过
  DuckDB/Arrow 返回完整 QueryReceipt；production 使用 S3 兼容 canonical locator、
  有界缓存和不可变 export store，不回退本地数据路径。
- production 发布需要实时 FitnessEvaluation、权限、原因和独立危险确认；交易逐输入
  使用 production Release 并经 StrictProductionDataGate 失败关闭。
- Python `wealth_quant_data` SDK 和受限 Agent 工具只使用目标 HTTP 契约，不导入服务端
  ORM、provider 或基础设施，也不提供任意 SQL、发布、waive 或来源写入。
- Dashboard 与 Research Overview 只读有界 projection；Source、检查、Snapshot 可
  反查研究、风险、绩效和交易影响。
- Vault KV v2 resolver、production Connector/transform/check registry 和 Source
  probe 已进入组合根；API、日志和审计不回显来源 secret。
- 14 项低基数指标、结构化执行日志、API/Worker metrics endpoint、Prometheus、
  Grafana Dashboard 和十类数据平台告警已建立。
- 目标运行时、OpenAPI、Celery registry、CLI、前端 bundle 和数据库 schema 均不含旧
  数据模块入口。冻结旧清单只作为审计和切换证据。

## G8 清除与 G9 最终收敛

`DM-50..DM-58` 的离线迁移与清除成果包括：

- 确定性、只读旧系统导出，secret 只保留 vault 引用；
- 控制面幂等导入和逐对象 disposition；
- RawObject、canonical、Snapshot/Release 与 lineage 重建；
- 十步切换状态机、不可覆盖 journal、备份和整栈恢复；
- 后端、Scheduler、CLI、消费者和前端目标入口装配；
- 旧 route/service/DataHub/provider/adapter/job/ORM/task/CLI/config/UI/client/type
  强制删除；
- Alembic `20260730_0112` 终局迁移与精确零引用对象清理；
- 两次离线 production-equivalent 副本演练、完整回归、负向扫描、production build
  与浏览器验收。

`DM-60` 曾据部署入口撤销原发布准入；`DM-61..DM-64` 随后逐项闭合 durable
Worker/outbox、production 数据面、Source health、可观测性和第三次全链路验收。
独立 PostgreSQL、真实 MinIO、完整 API/SDK/Web、Prometheus 与 headed Chrome
证据均已通过，工程制品现恢复发布准入。完整证据见
[历史最终验收报告](../archive/wealthquant/data-platform-transition/data-module-final-acceptance.md)。

`DM-59` 仍不是已授权动作。只有用户对目标 production 环境、制品版本、维护窗口和
操作范围作出新的明确授权后，才可按切换运行手册执行。

## 其它稳定能力

- 用户、角色、JWT、refresh session 和审计日志。
- 永久证券身份、ticker 有效期、交易所、市场规则和公司行动账本。
- Python 回测、vectorbt 初筛、事件引擎复排、walk-forward、Qlib 原生研究和统一
  ResearchRun 人工复核。
- 目标组合、InvestmentPolicy、RiskBudget、优化候选、再平衡建议、风险检查、订单、
  模拟成交、券商对账和紧急停止。
- 日度绩效、FIFO 批次、TWR、XIRR、Brinson、因子归因、基准和水下回撤。
- development/test/staging/production 统一 Compose CLI；健康检查覆盖 PostgreSQL、
  Redis 与制品存储。

## 已知缺口

### 数据与研究

- 真实 GICS 授权交付、发行人/交易所/SEC 文档 adapter、HTML/OCR、正式搜索索引与
  内容级质量检查仍待完成。
- Sandbox Gateway 已有本机隔离基线；目标 registry、主机和告警链路仍需现场验收。
- LLM Gateway、prompt 版本、成本控制和结果审核尚未实现。
- 永久证券身份已贯穿核心事实与交易，部分外围信号、自选股和新闻关联仍保留
  `market + symbol` 业务字段。

### 历史交易代码与安全

- [产品边界冲突清单](wealth-os-product-boundary-conflicts.md)中的 BND-001..007 已解决；[遗留外部执行清单](wealth-os-legacy-execution-inventory.md)保留旧 IBKR FX 写链曾经条件可达的审计证据，当前公开入口、调度、部署和配置装配均已关闭。
- QMT（miniQMT）、PTrade、IBKR Client Portal/agent、HTTP 账户快照 connector 与 PaperBroker 已由 CARD-26/T07 物理删除，不再保留 Paper 执行兼容或可重新装配的外部 adapter 端口。
- 用户确认真实 connector 没有需迁移的历史数据；当前 SQLite 的相关跟踪表亦为零行。另一个已停止旧项目 PostgreSQL 数据卷仍保持隔离且不在本次概括性源码删除授权内；若精确删除任务触及表、secret 或 volume，非零数据/引用必须失败关闭且不得回显 secret。
- 券商 secret、生产 key ceremony、影子观察和实盘准入已退出产品范围，不再作为上线缺口；通用数据来源 secret 仍按 Vault 与最小权限基线管理。
- 日线模型不模拟分钟路径、集合竞价、涨跌停排队或部分成交；需要更细粒度策略时必须
  使用后续事件引擎，不能从日 K 猜测。

### 运维

- `DM-59` 真实生产原子切换仍需用户对目标环境、制品版本和维护窗口另行明确授权。
- PostgreSQL 已有不可变 manifest、checksum、receipt 和周度/手工隔离恢复演练；manifest 尚未聚合到系统状态页，演练记录仍需稳定留存系统。
- 对象存储、配置/secret、角色/grant 和用户可见备份恢复入口尚未建立；不得用 PostgreSQL 演练冒充完整系统恢复。
- staging/production 真实环境、TLS、S3、监控和告警必须现场验收；本机结果不能冒充
  目标环境上线。
- 构建链依赖 advisory 需在独立升级切片评估，禁止无回归地强制升级。

## 接手检查

从仓库根目录执行：

```bash
git status --short --branch
git log --oneline --decorate -8
./scripts/wealth-os development config
```

若工作区存在未提交内容，先确认归属，不回退或覆盖。然后依次阅读：

1. [产品边界](../overview/product-boundaries.md)
2. [系统架构](../overview/system-architecture.md)
3. 本文
4. [数据模块架构](../overview/data-module-architecture.md)
5. [WealthOS 开发主计划](wealth-os-development-plan.md)
6. [工程基线快照](wealth-os-engineering-baseline.md)
7. [API 工程绿色基线](wealth-os-api-engineering-baseline.md)
8. [遗留外部执行清单](wealth-os-legacy-execution-inventory.md)与[最终处置清单](wealth-os-legacy-execution-disposition.md)
9. [数据平台运行手册](../operations/data-platform.md)
10. [测试指南](../development/testing.md)

能力只有在代码、迁移、测试、操作说明和安全边界一致后才能标记稳定。测试通过但缺少
迁移、恢复、权限或现场证据时，不得宣称已生产上线。
