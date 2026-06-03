# 工程设计

状态：当前设计总结
更新时间：2026-06-03
范围：A 股、H 股中低频个人交易系统；V0 基础框架已完成，V1 优化计划正在推进

## 1. 目标

WealthQuant 是面向个人长期使用的投资操作系统，不是策略脚本、Notebook 集合或收益承诺工具。系统目标是把数据、研究、策略、回测、风控、订单、复盘和运维串成可持续迭代的闭环。

核心目标：

- 提升长期执行纪律。
- 控制回撤和操作风险。
- 降低数据、规则、执行和情绪错误。
- 让数据、策略、回测、风控、订单和复盘可追溯。
- 让家庭小型服务器具备生产部署、备份、监控和恢复基础。

默认交易模式：

```text
系统辅助决策
  + 人工确认
  + 严格风控
  + 全程审计
```

## 2. 当前业务流

```text
DataHub 数据接入与质量治理
  -> 研究中心
  -> 自选股和股票画像
  -> 新闻公告和后续宏观数据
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

交易自动化分级：

- L0：研究模式，只做数据、分析、回测。
- L1：信号建议模式，系统生成建议，人手动处理。
- L2：订单草稿 + 人工确认，当前稳定闭环。
- L3：小资金自动执行，需要凭证加密、sandbox adapter、账户同步、订单状态同步和运营流程。
- L4：正式自动交易，需要更严格验证和风控。

V0 已稳定在 L2 订单草稿 + 人工确认；V1 正在为 L3 小资金自动执行做准备，但当前不开放真实自动下单。

## 3. 非目标

V0 和当前 V1 均不做：

- 高频交易。
- 绕过交易所、券商、数据源或网站规则。
- 未经风控和审计的自动实盘下单。
- 收益承诺。
- 面向公众的 SaaS 平台。
- 真实券商 SDK 和真实凭证保存。

## 4. 核心原则

- 市场规则是配置化数据，不写死在策略、回测、风控或订单逻辑里。
- 市场规则必须支持生效日期和历史版本。
- V0 外部数据通过基础 provider/导入链路接入；V1 外部数据通过 DataHub provider、raw fetcher 或 adapter 接入。
- 所有券商接口都通过 `BrokerAdapter` 接入。
- 策略必须版本化，并保存参数快照。
- 回测必须可由策略版本、数据、市场规则、费用模型和撮合模型复现。
- 所有交易相关动作必须经过风控检查。
- `BLOCK` 风控不允许绕过。
- `WARN` 风控必须填写原因。
- 登录、会话、配置、风控、订单、券商安全动作必须写审计日志。
- 真实交易默认关闭。

## 5. 总体架构

```text
用户
  -> Next.js Web
    -> FastAPI API
      -> 领域服务层
        -> PostgreSQL
        -> Redis
        -> optional ClickHouse
        -> optional MinIO
        -> DataHub
        -> BrokerAdapter
  -> Caddy / Prometheus / Grafana / Backup
```

当前实现重点：

- 前端负责页面、表单、确认动作和可扫描信息展示。
- FastAPI 负责认证、业务 API、DataHub、风控、订单状态机和审计入口。
- PostgreSQL 保存当前业务事实。
- Redis 作为开发和后续任务状态基础。
- ClickHouse、MinIO 和监控服务由生产 Compose profile 提供，不是当前业务闭环的硬依赖。

## 6. 前端设计

技术栈：

- Next.js App Router
- React
- TypeScript
- Tailwind CSS
- shadcn-ui
- Vitest

目录：

```text
src/app
src/components/ui
src/components/layout
src/features
src/lib
src/types
```

组件约定：

- 前端 UI 开发必须遵循 [UI 组件规范](../frontend/ui-components.md)。
- `src/components/ui` 是 shadcn-ui 基础组件落点，新增通用 UI 优先通过 `npx shadcn@latest add <component>` 引入。
- 页面层优先组合已有 shadcn-ui 组件，避免为按钮、表单、提示、状态标签、表格、卡片等常见控件重复手写样式。
- 业务页面不要直接书写原生 `<button>`、`<input>`、`<select>`、`<textarea>`、`<table>`、`<label>`，这些应封装在 `components/ui` 中。
- Tailwind 样式优先使用项目语义 token，保持主题和可维护性一致。

页面按工作流组织：

- 数据：数据项、数据源、同步与运行记录。
- 研究：行情、新闻、策略、回测和股票画像。
- 交易：组合、风控、订单、券商状态和成交线索。
- 设置：账户、会话、系统状态和安全边界。
- 复盘：每日、单笔、收益归因、月报。

## 7. 后端设计

技术栈：

- FastAPI
- Pydantic / pydantic-settings
- SQLAlchemy 2.x
- Alembic
- PostgreSQL
- pytest
- Ruff
- mypy

目录：

```text
app/main.py
app/core/
app/db/
app/models/
app/schemas/
app/services/
app/api/v1/
app/datahub/
app/strategies/
app/backtesting/
app/risk/
app/orders/
app/cli/
tests/
```

API 模块：

- `auth`
- `markets`
- `market_data`
- `data`
- `watchlists`
- `news`
- `strategies`
- `backtests`
- `portfolios`
- `risk`
- `orders`
- `trading`
- `brokers`
- `reviews`
- `settings`
- `system`

## 8. 数据模型边界

当前主要事实表：

- 认证：users、roles、user_roles、login_sessions、audit_logs。
- 市场：markets、exchanges、instruments、market_calendars、market_sessions、market_rules。
- 行情：data_providers、ingestion_jobs、daily_bars、data_quality_results、adjustment_factors、finance_basic。
- DataHub：data_provider_health、data_jobs、data_quality_issues、data_lineage_events、data_source_selections、data_raw_snapshots、data_item_records。
- 自选股：watchlists、watchlist_items。
- 新闻：news_sources、news_documents、news_articles、news_instrument_links。
- 策略：strategies、strategy_versions、factor_definitions、strategy_runs、signals。
- 回测：backtest_runs、backtest_equity_points、backtest_trades。
- 组合风控：portfolios、accounts、positions、cash_movements、risk_rules、risk_check_results。
- 订单：order_plans、orders、trades。
- 复盘：daily_reviews、weekly_reviews、monthly_reviews、trade_reviews、mistake_reviews、drawdown_reviews、performance_daily。
- 券商：broker_connections、broker_credentials、broker_safety_switches。

## 9. DataHub 设计

DataHub 负责把外部数据变成可审计的内部事实：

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

设计要求：

- provider 配置只在后端保存，前端不得展示 token 明文。
- 原始抓取先写 `data_raw_snapshots`，再按 adapter 转换。
- 专表数据优先写业务表，探索性数据先写 `data_item_records`。
- 每次任务必须有 job 状态、写入统计和 lineage 证据。
- 质量问题必须支持定位、处理和复查。

## 10. 交易安全设计

订单草稿：

- 创建时状态为 `draft`，风控状态为 `PENDING`。
- 风控通过后进入 `risk_checked`。
- 人工确认后进入 `approved` 并提交。
- 提交后进入 `submitted`。
- 模拟成交后进入 `filled`。

关键约束：

- `side` 仅 `buy` / `sell`。
- `order_type` 仅 `limit` / `market`。
- `idempotency_key` 不能为空。
- `BLOCK` 不可批准。
- `WARN` 必须有 `warn_reason`。
- 订单提交写审计。

券商安全门：

- `broker_live_trading_enabled=false` 时，非模拟提交阻断。
- 支持 global、portfolio、adapter 三类 emergency stop。
- 安全检查写 `broker.safety_check` 审计。
- 安全开关更新写 `broker.safety_switch_upsert` 审计。
- 安全开关更新需要 `admin` 或 `trader`。

## 11. 部署设计

生产基线：

- API 和 Web 生产 Dockerfile。
- `compose.prod.yml`。
- Caddy HTTPS 反代。
- PostgreSQL、Redis 默认核心服务。
- ClickHouse、MinIO、Prometheus、Grafana 通过 profile 启用。
- 备份、恢复、同步和健康检查脚本。
- GitHub Actions production workflow。

公网暴露：

- 默认只暴露 Caddy `80` 和 `443`。
- 数据库、Redis、ClickHouse、MinIO、Prometheus、Grafana 不直接暴露公网。
- API `/docs` 不直接公网开放。

## 12. 当前风险和下一阶段

当前剩余风险集中在真实数据规模化和实盘前：

- 外部数据源额度、限流、字段漂移和合规约束需要持续治理。
- 凭证加密存储尚未完成。
- 真实券商 adapter 尚未实现。
- 账户、现金和持仓同步尚未实现。
- 订单状态同步尚未实现。
- 备份 manifest 尚未接入系统状态页。
- 实盘权限和运营审批流程尚未设计。

下一阶段推荐顺序：

1. DataHub 当前切片完整验证和文档收口。
2. CNINFO 公告接入和归档。
3. 宏观、指数、资金流和新闻事件数据项。
4. LLM Gateway 和分析审核。
5. 凭证加密、sandbox adapter、账户同步和订单状态同步。
6. 生产备份 manifest 和恢复演练记录。
