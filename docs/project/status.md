# 当前状态

类型：项目状态
状态：维护中
最后核验：2026-08-11
权威范围：当前实现成熟度、进行中工作、已知缺口与接手信息

## 状态摘要

| 维度 | 状态 | 说明 |
| --- | --- | --- |
| WealthOS 平台升格 | 工程入口已升格，产品结构待纠偏 | 已建立平台身份、十一个现有入口、WorkflowRun/Task/Approval/Audit 持久化与运行中心；现有入口和能力分区不等于 `50_WealthOS` 最终产品信息架构，后续以[开发主计划](wealth-os-development-plan.md)迁移 |
| 工程基础 | 已建立 | monorepo、API、Web、Alembic、测试、Compose、CI 与运维脚本均以 WealthOS 为主入口；旧 CLI 仅保留兼容包装 |
| 文档体系 | 当前权威已重建 | 产品、架构、开发、运维、参考、项目和历史七类职责已分离；旧路线、迁移证据、券商/自动交易方案和旧设计资产集中归档，未来任务从开发主计划选择 |
| 数据平台 | G9 已完成，满足发布准入 | 13 个正式 DataAsset、durable Worker/outbox、production 数据面、API/SDK/Agent、七个工作区、四类消费者和可观测性均已闭合；旧系统已清除 |
| 生产切换 | 未授权、未执行 | `DM-64` 第三次全链路验收已通过；`DM-59` 仍需对具体 production 环境、制品版本和维护窗口单独授权 |
| 研究流程 | 可用并持续增强 | 自选股、新闻、策略、信号、回测、参数扫描、Qlib、冻结数据证据和人工复核 |
| 历史交易流程 | 可运行但待隔离与重组 | 组合、目标、再平衡、风险、订单草稿、人工批准、simulated/paper 路径来自 WealthQuant；组合、风险、建议、手工执行事实和对账可迁移复用，真实外部写入不得进入 WealthOS |
| 复盘流程 | 可用并持续增强 | 日度、单笔、错误、月度、FIFO/币种归因、TWR、基准和回撤 |
| 用户任务编排 | P0 已完成，P1 持续增强 | 服务端投影生成今日任务、阻断和恢复动作；长任务使用统一状态面 |
| 生产运行 | 本地基线已验收 | 四环境 Compose、独立 Worker/Scheduler、可选强隔离 Sandbox Gateway、监控与备份恢复；目标环境现场验收待完成 |
| 真实自动交易 | 永久排除 | 最终 WealthOS 产品边界不处理券商登录、验证码、券商写接口或自动下单；现有相关设计和代码须按开发主计划冻结、审计、隔离或退役 |

## 当前用户路径

认证后主要工作区：

- 今日与运行：`/dashboard`、`/workflows`；工作流目录覆盖 `WA-WF-01..11`。
- 市场与证券：`/market`、`/instruments` 及详情深链。
- 学习：`/learning`；当前为与 WealthAtlas 学习闭环对齐的入口页，领域投影待后续接入。
- 数据：`/data`、`/data/assets`、`/data/sources`、`/data/automations`、
  `/data/runs`、`/data/quality`、`/data/snapshots`、`/data/access` 及详情深链。
- 研究：`/research`、`/research/[workspace]`，以及行情、证券、自选股、新闻、策略和
  回测页面。
- 交易：`/trading`、`/trading/[workspace]`，以及组合、风控、订单与券商页面。
- 复盘：`/reviews`、`/reviews/[workspace]`、`/performance`。
- 设置：`/settings`、`/settings/[workspace]`、`/settings/sessions` 与系统状态。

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

- QMT（miniQMT）、PTrade、broker/order adapter、凭证和 L2/L3 自动化相关代码仍需
  完成调用图审计、默认关闭、架构门禁、历史事实迁移与退役决策；不得继续补建订单写入。
- 真实 secret manager、生产 key ceremony、影子观察和 20 个正式市场日证据仍需现场
  建立。
- 日线模型不模拟分钟路径、集合竞价、涨跌停排队或部分成交；需要更细粒度策略时必须
  使用后续事件引擎，不能从日 K 猜测。

### 运维

- `DM-59` 真实生产原子切换仍需用户对目标环境、制品版本和维护窗口另行明确授权。
- 备份 manifest 尚未聚合到系统状态页；恢复演练记录仍需稳定留存系统。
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
6. [数据平台运行手册](../operations/data-platform.md)
7. [测试指南](../development/testing.md)

能力只有在代码、迁移、测试、操作说明和安全边界一致后才能标记稳定。测试通过但缺少
迁移、恢复、权限或现场证据时，不得宣称已生产上线。
