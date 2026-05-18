# WealthQuant 技术设计文档

状态：当前大版本设计总结
更新时间：2026-05-17
范围：A 股、H 股中低频个人交易系统；当前完成到 M12 小资金实盘准备态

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
市场和行情数据
  -> 自选股和股票画像
  -> 新闻公告雷达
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

当前 M12 处于 L2 到 L3 的准备阶段，不开放真实自动下单。

## 3. 非目标

当前大版本不做：

- 高频交易。
- 绕过交易所、券商、数据源或网站规则。
- 未经风控和审计的自动实盘下单。
- 收益承诺。
- 面向公众的 SaaS 平台。
- 真实券商 SDK 和真实凭证保存。

## 4. 核心原则

- 市场规则是配置化数据，不写死在策略、回测、风控或订单逻辑里。
- 市场规则必须支持生效日期和历史版本。
- 所有数据源都通过 `DataProvider` 接入。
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
        -> DataProvider
        -> BrokerAdapter
  -> Caddy / Prometheus / Grafana / Backup
```

当前实现重点：

- 前端负责页面、表单、确认动作和可扫描信息展示。
- FastAPI 负责认证、业务 API、风控、订单状态机和审计入口。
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
src/app              路由和页面
src/components/ui    基础 UI
src/components/layout 应用外壳和导航
src/features         业务功能
src/lib              API client 和工具函数
src/types            API 类型
```

组件约定：

- 前端 UI 开发必须遵循 [前端 UI 开发规范](frontend_ui_guidelines.md)。
- `src/components/ui` 是 shadcn-ui 基础组件落点，新增通用 UI 优先通过 `npx shadcn@latest add <component>` 引入。
- 页面层优先组合已有 shadcn-ui 组件，避免为按钮、表单、提示、状态标签、表格、卡片等常见控件重复手写样式。
- 业务页面不要直接书写原生 `<button>`、`<input>`、`<select>`、`<textarea>`、`<table>`、`<label>`，这些应封装在 `components/ui` 中。
- Tailwind 样式优先使用项目语义 token，保持主题和可维护性一致。

页面：

- 认证：登录、注册、设备会话。
- 驾驶舱：基础状态和信号摘要。
- 市场：市场、证券、规则、日历。
- 行情：日 K、导入任务、质量检查。
- 自选股：列表、条目和股票画像入口。
- 新闻：公告雷达。
- 策略：策略、版本、信号和运行记录。
- 回测：运行、权益、交易和报告。
- 组合：账户、现金、持仓和摘要。
- 风控：检查结果和证据。
- 订单：草稿、风控、人工确认、模拟成交。
- 复盘：每日、单笔、收益归因、月报。
- 券商：连接状态、实盘总开关、安全开关。
- 系统：数据库、备份和部署状态。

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
- `watchlists`
- `news`
- `strategies`
- `backtests`
- `portfolios`
- `risk`
- `orders`
- `reviews`
- `brokers`
- `system`

## 8. 数据模型边界

当前主要事实表：

- 认证：users、roles、user_roles、login_sessions、audit_logs。
- 市场：markets、exchanges、instruments、market_calendars、market_sessions、market_rules。
- 行情：data_providers、ingestion_jobs、daily_bars、data_quality_results。
- 自选股：watchlists、watchlist_items。
- 新闻：news_sources、news_documents、news_articles、news_instrument_links。
- 策略：strategies、strategy_versions、factor_definitions、strategy_runs、signals。
- 回测：backtest_runs、backtest_equity_points、backtest_trades。
- 组合风控：portfolios、accounts、positions、cash_movements、risk_rules、risk_check_results。
- 订单：order_plans、orders、trades。
- 复盘：daily_reviews、weekly_reviews、monthly_reviews、trade_reviews、mistake_reviews、drawdown_reviews、performance_daily。
- 券商：broker_connections、broker_credentials、broker_safety_switches。

## 9. 交易安全设计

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

## 10. 部署设计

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

## 11. 当前风险和下一阶段

当前剩余风险集中在实盘前：

- 凭证加密存储尚未完成。
- 真实券商 adapter 尚未实现。
- 账户、现金和持仓同步尚未实现。
- 订单状态同步尚未实现。
- 备份 manifest 尚未接入系统状态页。
- 实盘权限和运营审批流程尚未设计。

下一阶段推荐顺序：

1. 凭证加密存储和脱敏展示。
2. mock/sandbox broker adapter 合约测试。
3. 账户、现金和持仓只读同步。
4. 订单状态同步。
5. 实盘权限、开关、审批和演练流程。
6. 生产备份 manifest 和恢复演练记录。
