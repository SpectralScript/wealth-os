# API 参考

类型：契约参考
状态：维护中
最后核验：2026-07-15
权威范围：HTTP 路由、认证、主要请求响应语义和跨领域约束

API 使用 FastAPI 和 Pydantic 声明契约。公开业务路由统一使用 `/api/v1` 前缀，健康检查保留根路径和无版本路径供基础设施使用。

注意：`/api/v1` 是 API 版本号，覆盖 V0 基础框架接口和 V1 已落地接口；它不等同于产品开发计划里的 V1。

## 当前端点总览

```text
GET /
GET /health
GET /api/v1/health

POST   /api/v1/auth/register
POST   /api/v1/auth/login
POST   /api/v1/auth/refresh
POST   /api/v1/auth/logout
GET    /api/v1/auth/me
GET    /api/v1/auth/sessions
DELETE /api/v1/auth/sessions/{session_id}

GET  /api/v1/markets
GET  /api/v1/markets/{market_code}
GET  /api/v1/markets/{market_code}/calendar
GET  /api/v1/markets/{market_code}/sessions
GET  /api/v1/markets/{market_code}/rules
GET  /api/v1/instruments
GET  /api/v1/instruments/{market_code}/{symbol}
GET  /api/v1/instruments/{market_code}/{symbol}/profile
POST /api/v1/dev/seed-market-reference

GET /api/v1/market-data/daily-bars
GET /api/v1/market-data/ingestion-jobs
GET /api/v1/market-data/quality-results

GET  /api/v1/data/provider-catalog
GET  /api/v1/data/overview
GET  /api/v1/data/dimensions
PUT  /api/v1/data/dimensions/{dimension_code}/source-selections
GET  /api/v1/data/providers
PUT  /api/v1/data/providers/{code}/config
POST /api/v1/data/providers/health-checks
POST /api/v1/data/providers/{code}/health-check
GET  /api/v1/data/jobs
GET  /api/v1/data/jobs/workbench
POST /api/v1/data/jobs/run
GET  /api/v1/data/bootstrap/ashare
POST /api/v1/data/bootstrap/ashare/run
GET  /api/v1/data/quality/issues
POST /api/v1/data/quality/issues/{issue_id}/resolve
GET  /api/v1/data/items/{data_item_code}/records
GET  /api/v1/data/lineage

GET    /api/v1/watchlists
POST   /api/v1/watchlists
POST   /api/v1/watchlists/{watchlist_id}/items
PATCH  /api/v1/watchlists/{watchlist_id}/items/{item_id}
DELETE /api/v1/watchlists/{watchlist_id}/items/{item_id}

GET /api/v1/news/articles
GET /api/v1/news/articles/{article_id}

GET /api/v1/strategies
POST /api/v1/strategies/python
GET /api/v1/strategies/{strategy_id}/versions
GET /api/v1/signals
GET /api/v1/strategy-runs

POST /api/v1/backtests
POST /api/v1/backtests/python
POST /api/v1/backtests/python/parameter-scan
GET  /api/v1/backtests
GET  /api/v1/backtests/{backtest_id}
GET  /api/v1/backtests/{backtest_id}/equity
GET  /api/v1/backtests/{backtest_id}/trades
GET  /api/v1/backtests/{backtest_id}/report

GET  /api/v1/portfolios
POST /api/v1/portfolios
GET /api/v1/portfolios/{portfolio_id}/summary
GET /api/v1/portfolios/{portfolio_id}/positions

POST /api/v1/risk/checks
GET  /api/v1/risk/checks

GET  /api/v1/orders/plans
GET  /api/v1/orders
GET  /api/v1/orders/trades
POST /api/v1/orders/plans
POST /api/v1/orders/plans/{plan_id}/risk-check
POST /api/v1/orders/plans/{plan_id}/approve
POST /api/v1/orders/plans/{plan_id}/reject
POST /api/v1/orders/{order_id}/simulate-fill

GET /api/v1/trading/overview

GET  /api/v1/brokers/status
GET  /api/v1/brokers/safety-switches
POST /api/v1/brokers/safety-switches

GET  /api/v1/reviews/overview
GET  /api/v1/reviews/daily
POST /api/v1/reviews/daily
GET  /api/v1/reviews/trades
POST /api/v1/reviews/trades
GET  /api/v1/reviews/mistakes
POST /api/v1/reviews/mistakes
GET  /api/v1/reviews/performance
GET  /api/v1/reviews/monthly
POST /api/v1/reviews/monthly

GET /api/v1/settings/overview
GET /api/v1/system/status
```

## 通用约定

- 业务 API 默认要求 `Authorization: Bearer <access_token>`，除健康检查、注册、登录和刷新外。
- 响应和请求字段保持英文契约，面向用户的错误消息使用中文。
- 列表端点通常支持 `limit` 和 `offset`。
- 认证、风控、订单和券商安全动作写审计日志。
- 交易相关输入使用受限枚举，不接受随意字符串。

## 健康检查

`/health` 和 `/api/v1/health` 返回相同结构，供 Docker、CI、部署脚本和监控使用。

## 认证

注册和登录返回 access token、refresh token 和当前用户。Refresh 会轮换 refresh token。Logout 和 session 删除会撤销 refresh session。前端设备会话页面位于 `/settings/sessions`。

## 市场和证券

市场主数据端点只读，开发环境额外提供 seed：

- calendar 支持 `start`、`end` 和 `month=YYYY-MM`。
- rules 支持 `trade_date`、`rule_code` 和 `exchange`。
- instruments 支持 `market`、`q`、`limit`、`offset` 和 `sort`。
- profile 返回证券画像、最近日 K、新闻、信号和 DataHub freshness 摘要。

`POST /api/v1/dev/seed-market-reference` 在 `APP_ENV=production` 时返回 404。

## 行情数据

- `GET /api/v1/market-data/daily-bars` 要求 `market` 和 `symbol`，可选 `start`、`end`、`limit`。
- `GET /api/v1/market-data/ingestion-jobs` 支持 `status`、`limit`。
- `GET /api/v1/market-data/quality-results` 支持 `severity`、`check_code`、`limit`。

当前日 K 使用 PostgreSQL fallback 保存。ClickHouse 是后续分析存储扩展，不改变 API 契约。

## DataHub

DataHub 端点需要认证，属于 V1 优化计划已落地能力，用于数据项、数据源、数据任务、质量问题、原始抓取和血缘管理。

核心端点：

- `GET /api/v1/data/provider-catalog` 返回内置数据源候选、配置字段和同步数据目录。
- `GET /api/v1/data/overview` 返回数据中心快照。
- `GET /api/v1/data/dimensions` 返回数据项目录，支持关键词、分类、状态、重要级别、质量状态和问题类型筛选。
- `PUT /api/v1/data/dimensions/{dimension_code}/source-selections` 保存数据项主数据源选择。
- `GET /api/v1/data/providers` 返回数据源注册信息和最近健康状态。
- `PUT /api/v1/data/providers/{code}/config` 保存数据源启用状态和配置字段，并执行健康检查。
- `POST /api/v1/data/providers/health-checks` 批量注册缺失 provider 并执行健康检查。
- `POST /api/v1/data/providers/{code}/health-check` 对单个数据源执行健康检查。
- `GET /api/v1/data/jobs` 返回任务列表。
- `GET /api/v1/data/jobs/workbench` 返回可分页任务、过滤后总数和运行摘要。
- `POST /api/v1/data/jobs/run` 创建数据任务；`execute_now=true` 时可同步执行当前支持的 A 股数据集。
- `GET /api/v1/data/bootstrap/ashare` 返回 A 股启动引导状态。
- `POST /api/v1/data/bootstrap/ashare/run` 一键执行 A 股启动引导。
- `GET /api/v1/data/quality/issues` 返回质量问题。
- `POST /api/v1/data/quality/issues/{issue_id}/resolve` 将质量问题标记为已处理。
- `GET /api/v1/data/items/{data_item_code}/records` 查询通用数据项记录。
- `GET /api/v1/data/lineage` 返回数据血缘事件。

创建数据任务示例：

```json
{
  "job_code": "manual_cn_daily_bar_sync",
  "provider_code": "tushare",
  "dataset": "cn_a_daily_bars",
  "market": "CN_A",
  "symbols": ["600000.SH"],
  "job_type": "manual_sync",
  "execute_now": true,
  "params": {
    "start": "2026-05-14",
    "end": "2026-05-14"
  }
}
```

立即执行路径支持：

- `cn_a_instruments`
- `cn_a_trade_calendar`
- `cn_a_daily_bars`
- `cn_a_adj_factors`
- `cn_a_finance_basic`

当前立即执行支持 `provider_code=tushare` 和 `provider_code=akshare`。不支持立即执行的数据集会创建排队任务，后续由 CLI、worker 或专项执行器消费。

DataHub 运行步骤见 [DataHub 运行](../operations/datahub.md)。

## 自选股

自选股按当前用户隔离。编辑条目只允许更新备注、优先级、目标价和止损价；`market` 和 `symbol` 不通过 PATCH 修改。

## 新闻公告

`GET /api/v1/news/articles` 支持 `market`、`symbol`、`event_type`、`importance_min`、`limit` 和 `offset`。列表按 `published_at` 倒序返回。

## 策略和信号

策略端点提供策略、版本、信号和运行记录查询。`GET /api/v1/signals` 支持 `market`、`symbol`、`status`、`direction`、`strategy_code`、`limit` 和 `offset`。

实验性 Python 策略接口：

- `POST /api/v1/strategies/python` 保存策略 code、name、version、source_code、parameters 和依赖 `data_items`。
- 策略版本响应增加 `language`、`source_code`、`runtime` 和 `data_items`。

这些字段和端点只用于研究，不构成生产可信插件接口。实验能力的当前成熟度见[当前状态](../project/status.md)。

## 回测

回测端点使用策略版本、日 K、市场规则、费用模型和滑点模型生成研究回测。回测报告包含 `total_return`、`annualized_return`、`max_drawdown`、`trade_count`、`win_rate` 和 `final_equity`。

实验性 Python 回测接口：

- `POST /api/v1/backtests/python`：输入源码、市场、symbol、日期、初始资金、依赖数据项和参数，返回即时回测的 metrics、equity、trades、records 与数据依赖状态。
- `POST /api/v1/backtests/python/parameter-scan`：在相同输入上展开 `parameter_grid`，按 `sort_metric` 排序并返回候选结果。

日期范围、初始资金、symbol、依赖数据和参数由 schema 校验；执行错误返回 400。接口只面向研究执行，不得直接连接订单流程。资源限制和安全隔离的当前成熟度见[当前状态](../project/status.md)。

## 组合和风控

组合端点提供组合初始化、组合列表、组合摘要和持仓查询。`POST /api/v1/portfolios` 会原子创建一个投资组合和一个 `simulated` 现金账户；请求包含 `name`、`account_name`、`base_currency` 和 `initial_cash`。该接口只初始化模拟投资账本，不创建券商连接，也不开放实盘交易。风控端点提供风险检查创建和查询，交易相关检查会写入审计证据。

## 订单和交易中心

订单端点覆盖订单草稿、风控检查、批准、拒绝、订单查询和成交查询。订单批准可创建 `simulated` 或 `paper` 券商订单；模拟成交仅适用于 `simulated` 已提交订单。

`TradeRead` 除成交事实外返回 `order_plan_id`、`source_type` 和 `source_id`，用于从成交追溯订单计划及研究信号。来源字段通过订单计划派生，不允许客户端在成交阶段重新声明。

交易中心端点：

- `GET /api/v1/trading/overview`

该端点聚合当前账户持仓、交易计划、订单执行、成交记录和风控约束状态，支持 `portfolio_id`、`account_id`、`trade_date`、`broker_type` 和 `environment` 查询参数。

交易约束：

- `BLOCK` 风控不可批准。
- `WARN` 风控必须填写说明。
- `idempotency_key` 不能为空。
- 非模拟提交必须通过券商安全门。
- `paper` 订单进入执行后等待券商回报，不允许走模拟成交端点。

## 券商状态和安全开关

- `GET /api/v1/brokers/status` 返回 live trading 总开关、连接状态、紧急停止和最近安全检查。
- `GET /api/v1/brokers/safety-switches` 返回安全开关。
- `POST /api/v1/brokers/safety-switches` 创建或更新安全开关，要求 `admin` 或 `trader` 角色。

## 复盘和收益归因

复盘端点覆盖每日复盘、单笔复盘、错误复盘、绩效、收益归因和月度复盘。

## 设置和系统状态

- `GET /api/v1/settings/overview` 聚合当前用户、投资账户、交易连接、会话和系统运行状态。
- `GET /api/v1/system/status` 返回服务、数据库、备份和部署状态。

备份状态尚未接入真实 manifest，当前仍可能显示 `unknown`。
