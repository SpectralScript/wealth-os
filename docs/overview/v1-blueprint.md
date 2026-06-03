# V1 实用化蓝图

更新时间：2026-06-03

本文件说明 V1 的设计边界和落地原则；V0 基础框架见 [V0 基础框架](v0-foundation.md)，当前进度和下一步以 [路线图](../planning/roadmap.md) 为准。

## 目标

V1 是正在进行中的优化计划，不替代 V0，而是在 V0 `v0.13.0` 小资金实盘准备态上继续推进真实可用的个人投资系统：

- 使用真实数据，而不是只依赖 fixture 或手工 CSV。
- 通过 DataHub 统一管理数据源、数据项、任务、质量、血缘和原始证据。
- 把研究、交易、复盘和设置收敛成可扫描的工作流中心。
- 在进入真实券商自动执行前，先完成凭证、账户同步、订单状态同步和运营流程。

## 非目标

V1 当前不做：

- 高频交易。
- 绕过交易所、券商、数据源或网站规则。
- 未经风控、人工确认和审计的实盘自动下单。
- 面向公众的 SaaS。
- 收益承诺。

## 目标运行时

```text
Next.js Web
  -> typed API client
    -> FastAPI API
      -> PostgreSQL
      -> Redis
      -> DataHub providers
      -> BrokerAdapter
      -> optional ClickHouse / MinIO / Prometheus / Grafana
```

PostgreSQL 保存当前业务事实。ClickHouse、MinIO 和监控服务通过生产 profile 提供，不作为当前业务闭环硬依赖。

## DataHub 设计

DataHub 是 V1 的核心基础设施；V0 的基础行情和 CSV 导入能力保留为底座：

```text
provider catalog
  -> provider config / health
  -> data item catalog
  -> source selections
  -> data jobs
  -> raw snapshots
  -> adapters
  -> target tables / data_item_records
  -> quality issues
  -> lineage events
```

当前数据项分为两类：

- 专表数据：如证券、交易日历、日 K、复权因子、基础财务，直接写入业务表。
- 通用数据项：先保留原始快照，再通过 adapter 写入 `data_item_records`，适合股票投研、宏观、公告、新闻和资金流等逐步扩展的数据。

设计约束：

- 所有外部数据源必须通过 provider 或 raw fetcher 接入。
- 原始抓取必须可审计，关键任务写入 `data_raw_snapshots` 和 `data_lineage_events`。
- 数据源选择由数据项驱动，前端不直接暴露任意底层任务给普通使用路径。
- 质量问题必须能回到具体 dataset、symbol、issue type、severity 和处理状态。

## 前端工作流

V1 前端以工作流为中心，在 V0 单点页面基础上收敛为更可扫描的工作台：

- `/data/items`：数据项治理，负责来源选择、同步、质量和记录。
- `/data/sources`：数据源治理，负责配置、探活、接口证据和依赖数据项。
- `/data/runs`：同步与运行记录，负责任务状态、筛选、错误和审计。
- `/research`：研究中心，聚合行情、新闻、策略、回测和股票画像。
- `/trading`：交易中心，聚合组合、风控、订单、券商状态和成交线索。
- `/settings`：设置中心，聚合账户、会话、系统状态和安全边界。

前端新增或重构 UI 必须遵循 [UI 组件规范](../frontend/ui-components.md)。

## 交易安全

交易自动化分级：

- L0：研究模式，只做数据、分析和回测。
- L1：信号建议模式，系统生成建议，人手动处理。
- L2：订单草稿 + 人工确认，当前稳定闭环。
- L3：小资金自动执行，需要凭证加密、sandbox adapter、账户同步、订单状态同步和运营流程。
- L4：正式自动交易，需要更严格验证、风控和运营审查。

当前系统处于 L2 到 L3 的准备阶段。进入 L3 前必须完成：

- 凭证加密存储和脱敏展示。
- mock/sandbox broker adapter 合约测试。
- 账户、现金、持仓只读同步。
- 订单状态同步。
- 实盘权限、审批、开关和演练流程。

## V1 后续路线

下一批 V1 能力建议按以下顺序推进：

1. CNINFO A 股公告：公告列表、详情、原文归档、证券关联、基础解析和质量规则。
2. 港股数据和 HKEXnews：港股行情、公司行动、公告和市场规则补齐。
3. 宏观和海外监控：宏观指标、重要事件、汇率、全球指数和风险映射。
4. LLM Gateway：provider 配置、prompt 版本、分析任务、结果审核和成本控制。
5. miniQMT 只读同步：账户、现金、持仓和订单状态只读接入。
6. miniQMT 受控下单：在安全门、人工审批和演练流程完成后才进入。
7. 多层看板：今日驾驶舱、数据健康、交易风险、复盘和运维状态。

## 发布门槛

数据门槛：

- 关键数据项有明确主源、备源、质量状态和血缘证据。
- 空库能通过 DataHub 运行手册启动核心 A 股数据。
- 质量问题能被定位、处理和复查。

交易门槛：

- 真实交易默认关闭。
- 非模拟提交受安全门、紧急停止、人工确认和审计约束。
- `BLOCK` 不可批准，`WARN` 必须填写原因。

运维门槛：

- 完整验证通过。
- 生产 Compose config、镜像构建、健康检查和备份脚本可验证。
- 备份 manifest 和恢复演练记录逐步接入系统状态。

## 文档维护

- 当前进度写入 [路线图](../planning/roadmap.md)。
- 分支和验证记录写入 [开发记录](../planning/change-log.md)。
- DataHub 运行步骤写入 [DataHub 运行](../operations/datahub.md)。
- API、测试、部署分别维护在对应文档中。
