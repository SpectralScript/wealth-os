# 路线图

更新时间：2026-06-03

本文件是 WealthQuant 当前开发计划的唯一事实来源。历史逐步实施文档已经合并到这里和 [开发记录](change-log.md)，不再单独维护。

## 状态摘要

- V0 基础框架：M0-M12 已完成，发布语义为 `v0.13.0` 小资金实盘准备态。
- V1 优化计划：进行中，在 V0 上围绕真实数据、DataHub 治理、研究中心、交易中心和受控实盘准备推进。
- 当前分支：`codex/usability-optimization`。
- 当前安全等级：L2 订单草稿 + 人工确认；L3 小资金自动执行仍需补齐凭证、真实券商 adapter、账户同步、订单状态同步和运营流程。

## 版本与里程碑

V0 基础框架：

```text
v0.1.0   M0   工程基础
v0.2.0   M1   登录注册和基础布局
v0.3.0   M2   市场和证券主数据
v0.4.0   M3   行情数据接入
v0.5.0   M4   自选股和股票画像
v0.6.0   M5   新闻公告雷达
v0.7.0   M6   策略和信号
v0.8.0   M7   回测
v0.9.0   M8   组合和风控
v0.10.0  M9   订单模拟
v0.11.0  M10  生产部署基线
v0.12.0  M11  复盘和收益归因
v0.13.0  M12  小资金实盘准备
```

V1 进行中优化计划：

```text
V1-M1    DataHub 基础和前端生产化清理
V1-M2    A 股真实数据入口
V1-M2.5  空库启动、数据项/数据源/运行记录工作台和原始抓取能力
V1-M3+   公告、宏观、LLM、miniQMT 和多层看板
```

`v0.13.0` 代表 V0 “实盘准备闭环具备基础安全边界”，不代表真实券商下单已开放。V1 是在该基础框架上继续优化，不改变 V0 的安全边界。

## V0 基础框架

V0 已形成可运行的个人交易准备闭环：

```text
市场和行情数据
  -> 自选股和新闻
  -> 策略信号
  -> 回测
  -> 组合和风控
  -> 订单草稿
  -> 人工确认
  -> simulated / paper 提交
  -> 模拟成交
  -> 收益归因
  -> 复盘
  -> 系统状态和部署基线
```

已完成能力包括：

- monorepo、Next.js Web、FastAPI API、Docker Compose、健康检查和基础 CI。
- 用户、角色、会话、审计日志、JWT、refresh token 轮换和受保护路由。
- 市场、交易所、证券、交易日历、交易时段、市场规则和 CSV 幂等导入。
- CSV 日 K provider、导入任务、日 K 存储、质量检查和行情数据页面。
- 自选股 CRUD、股票画像、最近日 K、关联新闻和信号摘要。
- 新闻公告模型、CSV 导入、只读 API 和新闻雷达。
- 策略、策略版本、内置策略、信号生成服务、CLI、API 和策略中心。
- 研究回测引擎、回测运行、权益曲线、交易明细、报告指标和回测中心。
- 组合、账户、现金、持仓、现金流水、风险规则、风险检查和风控页面。
- 订单草稿、订单、成交、状态机、幂等提交、风控审批和模拟成交。
- 生产 Dockerfile、生产 Compose、Caddy、备份恢复脚本、健康检查、监控配置和部署 workflow。
- 每日复盘、单笔复盘、错误复盘、月度复盘、日度绩效和收益归因。
- 券商连接、安全开关、`BrokerAdapter` 合约、`PaperBrokerAdapter`、实盘安全门和券商状态页。

## V1 当前进展

V1 是正在进行中的开发计划，目标是把 V0 的“基础功能闭环”推进到“真实可用”。当前已落地或正在收口的切片包括：

- DataHub 基础表：`data_provider_health`、`data_jobs`、`data_quality_issues`、`data_lineage_events`、`data_source_selections`、`data_raw_snapshots`、`data_item_records`。
- DataHub API：provider catalog、overview、dimensions、source selections、providers、provider config、health checks、jobs、jobs workbench、A 股 bootstrap、quality issues、item records 和 lineage。
- A 股数据执行器：证券主数据、交易日历、日 K、复权因子和基础财务。
- TuShare provider：fixture normalizer、真实 fetch contract、token/base URL 配置、可注入 transport。
- AKShare provider：补充日 K normalizer、可选运行时加载和部分原始接口支持。
- 原始抓取链路：provider API spec、通用 raw fetcher、raw snapshot 审计、股票投研 raw job runner、adapter registry 和通用数据项落库。
- 前端 DataHub：`/data/items`、`/data/sources`、`/data/runs` 三个工作台，支持数据项检索、来源选择、质量诊断、按需同步、数据源配置、探活证据、原始接口和运行记录筛选。
- 工作流中心：`/research`、`/trading`、`/settings` 及其子工作区，用于把研究、交易和设置入口从零散页面收敛为可扫描工作流。

## 当前 API 和页面范围

业务 API 以 `/api/v1` 为前缀。这里的 `v1` 是 API 版本号，不等同于产品 V1 计划；当前端点覆盖 V0 基础能力和 V1 已落地能力：

- auth
- markets / instruments
- market-data
- data
- watchlists
- news
- strategies / signals / strategy-runs
- backtests
- portfolios
- risk
- orders
- trading
- brokers
- reviews
- settings
- system

认证后 Web 页面覆盖：

- `/dashboard`
- `/markets`
- `/instruments`
- `/market-data`
- `/watchlists`
- `/news`
- `/strategies`
- `/backtests`
- `/portfolio`
- `/risk`
- `/orders`
- `/performance`
- `/reviews`、`/reviews/[workspace]`
- `/research`、`/research/[workspace]`
- `/trading`、`/trading/[workspace]`
- `/data`、`/data/items`、`/data/sources`、`/data/runs`
- `/brokers`
- `/system`
- `/settings`、`/settings/[workspace]`、`/settings/sessions`

## 安全边界

当前仍不包含：

- 真实券商 SDK。
- 真实券商凭证加密存储和轮换。
- 真实账户、现金和持仓同步。
- 真实订单状态同步。
- 可运营的生产实盘下单流程。

交易相关约束：

- `BROKER_LIVE_TRADING_ENABLED` 默认关闭。
- `broker_type=simulated` 保持模拟路径。
- `broker_type=paper` 走 paper adapter 和安全门。
- 非模拟提交必须通过安全门和紧急停止检查。
- 安全开关更新需要 `admin` 或 `trader` 角色。
- `BLOCK` 风控不可批准，`WARN` 必须填写说明。
- 订单输入使用受限枚举，`idempotency_key` 不能为空。

## 验证基线

当前完整验证命令：

```bash
uv run --project apps/api pytest -q
uv run --project apps/api ruff check .
uv run --project apps/api mypy app
npm run lint --workspace web
npm run typecheck --workspace web
npm run test --workspace web
npm run build --workspace web
git diff --check
```

最近记录的完整验证结果见 [开发记录](change-log.md)。每次合并或发布前应重新运行完整验证，并把结果写入开发记录。

## 下一阶段建议

优先级从高到低：

1. 收口 DataHub 数据源配置、原始接口、数据项落库和运行记录的端到端验证。
2. 为 V1-M3 公告数据创建独立分支，补齐 CNINFO 公告抓取、归档、解析和质量规则。
3. 扩展宏观、指数、行业、资金流和新闻事件数据项，继续通过 raw snapshot + adapter + `data_item_records` 方式接入。
4. 设计 LLM Gateway、prompt 版本、分析结果审核和成本控制。
5. 在凭证加密、sandbox adapter、账户同步和订单状态同步完成前，不进入真实券商自动下单。
6. 补齐备份 manifest、恢复演练记录和系统状态聚合。

## 文档维护规则

- 本文件只保留 V0/V1 当前计划、状态和下一步，不记录逐步执行细节。
- 执行记录、验证结果、分支状态写入 [开发记录](change-log.md)。
- 新增运行方式写入对应 runbook 或 [验证指南](../operations/verification.md)。
- 架构、API、测试、部署、交接文档必须与本文件状态一致。
