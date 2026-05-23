# API 指南

更新时间：2026-05-17
当前范围：M0-M12 + V1-M1 + V1-M2 A 股 DataHub 收口态 + V1-M2.5 可用性/真实数据入口

API 使用 FastAPI 和 Pydantic 声明契约。公开业务路由统一使用 `/api/v1` 前缀，健康检查保留根路径和无版本路径供基础设施使用。

## 当前端点总览

```text
GET /
GET /health
GET /api/v1/health

POST /api/v1/auth/register
POST /api/v1/auth/login
POST /api/v1/auth/refresh
POST /api/v1/auth/logout
GET /api/v1/auth/me
GET /api/v1/auth/sessions
DELETE /api/v1/auth/sessions/{session_id}

GET /api/v1/markets
GET /api/v1/markets/{market_code}
GET /api/v1/markets/{market_code}/calendar
GET /api/v1/markets/{market_code}/sessions
GET /api/v1/markets/{market_code}/rules
GET /api/v1/instruments
GET /api/v1/instruments/{market_code}/{symbol}
GET /api/v1/instruments/{market_code}/{symbol}/profile
POST /api/v1/dev/seed-market-reference

GET /api/v1/market-data/daily-bars
GET /api/v1/market-data/ingestion-jobs
GET /api/v1/market-data/quality-results

GET  /api/v1/data/providers
POST /api/v1/data/providers/{code}/health-check
GET  /api/v1/data/jobs
POST /api/v1/data/jobs/run
GET  /api/v1/data/quality/issues
POST /api/v1/data/quality/issues/{issue_id}/resolve
GET  /api/v1/data/lineage

GET /api/v1/watchlists
POST /api/v1/watchlists
POST /api/v1/watchlists/{watchlist_id}/items
PATCH /api/v1/watchlists/{watchlist_id}/items/{item_id}
DELETE /api/v1/watchlists/{watchlist_id}/items/{item_id}

GET /api/v1/news/articles
GET /api/v1/news/articles/{article_id}

GET /api/v1/strategies
GET /api/v1/strategies/{strategy_id}/versions
GET /api/v1/signals
GET /api/v1/strategy-runs

POST /api/v1/backtests
GET /api/v1/backtests
GET /api/v1/backtests/{backtest_id}
GET /api/v1/backtests/{backtest_id}/equity
GET /api/v1/backtests/{backtest_id}/trades
GET /api/v1/backtests/{backtest_id}/report

GET /api/v1/portfolios
GET /api/v1/portfolios/{portfolio_id}/summary
GET /api/v1/portfolios/{portfolio_id}/positions

POST /api/v1/risk/checks
GET /api/v1/risk/checks

GET /api/v1/orders/plans
POST /api/v1/orders/plans
POST /api/v1/orders/plans/{plan_id}/risk-check
POST /api/v1/orders/plans/{plan_id}/approve
POST /api/v1/orders/plans/{plan_id}/reject
GET /api/v1/orders
GET /api/v1/orders/trades
POST /api/v1/orders/{order_id}/simulate-fill

GET /api/v1/brokers/status
GET /api/v1/brokers/safety-switches
POST /api/v1/brokers/safety-switches

GET /api/v1/reviews/daily
POST /api/v1/reviews/daily
GET /api/v1/reviews/trades
POST /api/v1/reviews/trades
POST /api/v1/reviews/mistakes
GET /api/v1/reviews/performance
POST /api/v1/reviews/monthly

GET /api/v1/system/status
```

## 通用约定

- 业务 API 默认要求 `Authorization: Bearer <access_token>`，除健康检查、注册、登录和刷新外。
- 响应和请求字段保持英文契约，面向用户的错误消息使用中文。
- 列表端点通常支持 `limit` 和 `offset`。
- 认证、风控、订单和券商安全动作写审计日志。
- 交易相关输入使用受限枚举，不接受随意字符串。

## 健康检查

`/health` 和 `/api/v1/health` 返回相同结构：

```json
{
  "service": "WealthQuant API",
  "environment": "development",
  "status": "OK",
  "version": "0.13.0",
  "checked_at": "2026-05-17T00:00:00Z",
  "components": [
    {
      "name": "api",
      "status": "OK",
      "message": "FastAPI 应用正在处理请求。"
    }
  ]
}
```

## 认证

注册和登录返回 access token、refresh token 和当前用户：

```json
{
  "access_token": "jwt",
  "refresh_token": "opaque-token",
  "token_type": "bearer",
  "user": {
    "id": "uuid",
    "email": "investor@example.com",
    "display_name": "Long Term Investor",
    "is_active": true,
    "roles": ["admin"],
    "role_names": ["管理员"]
  }
}
```

Refresh 会轮换 refresh token。Logout 和 session 删除会撤销 refresh session。前端设备会话页面位于 `/settings/sessions`。

## 市场和证券

市场主数据端点只读，开发环境额外提供 seed：

- `GET /api/v1/markets`
- `GET /api/v1/markets/{market_code}`
- `GET /api/v1/markets/{market_code}/calendar`
- `GET /api/v1/markets/{market_code}/sessions`
- `GET /api/v1/markets/{market_code}/rules`
- `GET /api/v1/instruments`
- `GET /api/v1/instruments/{market_code}/{symbol}`
- `GET /api/v1/instruments/{market_code}/{symbol}/profile`
- `POST /api/v1/dev/seed-market-reference`

常用查询：

- calendar 支持 `start`、`end` 和 `month=YYYY-MM`。
- rules 支持 `trade_date`、`rule_code` 和 `exchange`。
- instruments 支持 `market`、`q`、`limit`、`offset` 和 `sort`。

`POST /api/v1/dev/seed-market-reference` 在 `APP_ENV=production` 时返回 404。

## 行情数据

- `GET /api/v1/market-data/daily-bars` 要求 `market` 和 `symbol`，可选 `start`、`end`、`limit`。
- `GET /api/v1/market-data/ingestion-jobs` 支持 `status`、`limit`。
- `GET /api/v1/market-data/quality-results` 支持 `severity`、`check_code`、`limit`。

当前日 K 使用 PostgreSQL fallback 保存。ClickHouse 是后续分析存储扩展，不改变 API 契约。

## DataHub

DataHub 端点需要认证，用于 V1 数据项、数据源、数据任务、质量问题和血缘管理：

- `GET /api/v1/data/overview` 返回数据中心快照，聚合数据项、同步数据、数据源选择、任务和质量摘要。
- `GET /api/v1/data/dimensions` 返回数据项目录，支持 `q`、`category`、`status`、`importance`、`quality_status`、`issue_type`。
- `PUT /api/v1/data/dimensions/{dimension_code}/source-selections` 按数据项保存主数据源选择，并映射到该数据项关联的同步数据。
- `GET /api/v1/data/providers` 返回数据源注册信息和最近健康状态，支持 `enabled`。
- `POST /api/v1/data/providers/{code}/health-check` 对已注册数据源执行轻量健康检查。
- `GET /api/v1/data/bootstrap/ashare` 返回 A 股启动引导状态、TuShare token 配置状态和同步步骤。
- `POST /api/v1/data/bootstrap/ashare/run` 按顺序执行 A 股启动数据引导。
- `GET /api/v1/data/jobs` 返回 DataHub 任务，支持 `provider_code`、`dataset`、`status_filter`、`limit`。
- `POST /api/v1/data/jobs/run` 创建数据任务；默认创建 `queued` 任务，A 股 TuShare 数据集可用 `execute_now=true` 同步执行。
- `GET /api/v1/data/quality/issues` 返回质量问题，支持 `status_filter`、`severity`、`dataset`、`symbol`、`limit`。
- `POST /api/v1/data/quality/issues/{issue_id}/resolve` 将质量问题标记为 `RESOLVED`。
- `GET /api/v1/data/lineage` 返回数据血缘事件，支持 `dataset`、`source_provider`、`target_table`、`limit`。

创建数据任务示例：

```json
{
  "job_code": "manual_cn_daily_bar_sync",
  "provider_code": "tushare",
  "dataset": "cn_a_daily_bars",
  "market": "CN_A",
  "symbols": ["600000.SH"],
  "job_type": "manual_sync",
  "execute_now": false,
  "params": {
    "trade_date": "2026-05-16"
  }
}
```

响应状态为 `202 Accepted`，初始任务状态为 `queued`。如果 `provider_code` 未注册，返回 404。

立即执行 A 股日 K 任务示例：

```json
{
  "job_code": "manual_cn_a_daily_bars_sync",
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

- `cn_a_instruments`：写入 `markets`、`exchanges`、`instruments` 和 `data_lineage_events`。
- `cn_a_trade_calendar`：写入 `market_calendars` 和 `data_lineage_events`，要求 `params.start/end`。
- `cn_a_daily_bars`：写入 `daily_bars`、`data_lineage_events`，并把质量规则发现写入 `data_quality_issues`，要求 `symbols` 和 `params.start/end`。
- `cn_a_adj_factors`：写入 `adjustment_factors` 和 `data_lineage_events`，要求 `symbols` 和 `params.start/end`。
- `cn_a_finance_basic`：写入 `finance_basic` 和 `data_lineage_events`，要求 `symbols`。

立即执行 A 股证券主数据示例：

```json
{
  "job_code": "manual_cn_a_instruments_sync",
  "provider_code": "tushare",
  "dataset": "cn_a_instruments",
  "market": "CN_A",
  "symbols": [],
  "job_type": "manual_sync",
  "execute_now": true,
  "params": {}
}
```

查看 A 股启动引导：

```http
GET /api/v1/data/bootstrap/ashare
Authorization: Bearer <access_token>
```

响应会明确返回：

```json
{
  "provider_code": "tushare",
  "provider_registered": true,
  "provider_active": true,
  "provider_ready": true,
  "tushare_token_configured": true,
  "tushare_base_url": "https://api.tushare.pro",
  "steps": [
    {"step_code": "provider_check", "status": "completed"},
    {"step_code": "cn_a_instruments", "status": "pending"},
    {"step_code": "cn_a_trade_calendar", "status": "pending"},
    {"step_code": "cn_a_daily_bars", "status": "pending"},
    {"step_code": "cn_a_adj_factors", "status": "pending"},
    {"step_code": "cn_a_finance_basic", "status": "pending"}
  ]
}
```

一键启动 A 股数据：

```json
{
  "symbols": ["600000.SH", "000001.SZ"],
  "start": "2026-05-14",
  "end": "2026-05-16"
}
```

该接口会先注册/启用 `tushare` provider record 并检查 `TUSHARE_TOKEN`，然后按 `provider_check -> cn_a_instruments -> cn_a_trade_calendar -> cn_a_daily_bars -> cn_a_adj_factors -> cn_a_finance_basic` 执行。`TUSHARE_TOKEN` 未配置时，响应会标记后续步骤为 `blocked`，不会尝试真实同步。

V1-M2.5 验收约束：

- 立即执行只支持 `provider_code=tushare`。
- 需要日期范围的数据集使用 `params.start` 和 `params.end`，格式为 `YYYY-MM-DD`。
- `provider_code=tushare` 必须已经注册且 `is_active=true`。
- TuShare token 缺失时，CLI fixture 模式可运行；真实 fetch 会失败并写入 job error。
- `/api/v1/data/bootstrap/ashare` 只暴露 token 是否配置，不返回 token 明文。
- `/api/v1/data/bootstrap/ashare/run` 是当前推荐的空库启动路径。
- 前端 `/data` 手动同步入口提供数据集选择，固定使用 `manual_sync` 和 `tushare`，避免把任意任务创建暴露给普通使用路径。
- 运行手册见 `docs/datahub_v1_m2_runbook.md`。

## 自选股

自选股按当前用户隔离：

```json
{
  "name": "核心持仓",
  "description": "长期跟踪"
}
```

添加条目：

```json
{
  "market": "CN",
  "symbol": "600000.SS",
  "note": "银行样本",
  "priority": 1,
  "target_price": "12.5000",
  "stop_loss_price": "9.5000"
}
```

编辑条目只允许更新备注、优先级、目标价和止损价；`market` 和 `symbol` 不通过 PATCH 修改。

## 新闻公告

`GET /api/v1/news/articles` 支持：

- `market`
- `symbol`
- `event_type`
- `importance_min`
- `limit`
- `offset`

列表按 `published_at` 倒序返回，详情端点返回单篇新闻公告、来源、原文档归档字段和关联证券。

## 策略和信号

M6 第一版只提供策略和信号查询，不生成订单草稿：

- `GET /api/v1/strategies`
- `GET /api/v1/strategies/{strategy_id}/versions`
- `GET /api/v1/signals`
- `GET /api/v1/strategy-runs`

`GET /api/v1/signals` 支持 `market`、`symbol`、`status`、`direction`、`strategy_code`、`limit` 和 `offset`。

## 回测

回测端点使用策略版本、日 K、市场规则、费用模型和滑点模型生成研究回测：

```json
{
  "strategy_code": "simple_momentum",
  "version": "v1",
  "market": "CN",
  "symbols": ["600000.SS"],
  "start_date": "2026-05-11",
  "end_date": "2026-05-15",
  "initial_cash": "100000.00",
  "fee_model": {
    "commission_bps": "2.5",
    "min_fee": "5.00"
  },
  "slippage_model": {
    "slippage_bps": "5.0"
  }
}
```

回测报告包含 `total_return`、`annualized_return`、`max_drawdown`、`trade_count`、`win_rate` 和 `final_equity`。

## 组合和风控

组合端点返回当前用户的组合、摘要和持仓。风控第一版支持 `cash_check`：

```json
{
  "portfolio_id": "uuid",
  "check_type": "cash_check",
  "market": "CN",
  "symbol": "600000.SS",
  "side": "buy",
  "quantity": 1000,
  "price": "12.00",
  "trade_date": "2026-05-15"
}
```

风控结果包含 `status`、`severity`、`subject_type`、`subject_id`、`evidence` 和 `message`。`BLOCK` 结果不可批准订单。

## 订单草稿和模拟交易

订单创建：

```json
{
  "portfolio_id": "uuid",
  "source_type": "manual",
  "source_id": null,
  "market": "CN",
  "symbol": "600000.SS",
  "side": "buy",
  "order_type": "limit",
  "quantity": "1000",
  "limit_price": "10.5000"
}
```

约束：

- `side` 仅允许 `buy` 或 `sell`。
- `order_type` 仅允许 `limit` 或 `market`。
- `quantity` 必须大于 0。

风险检查：

```json
{
  "trade_date": "2026-05-15"
}
```

批准订单：

```json
{
  "account_id": "uuid",
  "idempotency_key": "manual-confirm-20260517-0001",
  "warn_reason": null,
  "broker_type": "simulated",
  "environment": "sandbox"
}
```

约束：

- `idempotency_key` 不能为空，最大 120 字符。
- `broker_type` 仅允许 `simulated` 或 `paper`。
- `environment` 仅允许 `sandbox` 或 `production`。
- `BLOCK` 返回 400，不创建订单。
- `WARN` 必须填写 `warn_reason`。
- 重复 `idempotency_key` 返回同一订单。

`POST /api/v1/orders/{order_id}/simulate-fill` 只对已提交订单生成模拟成交，写入成交、现金流水和持仓，并写审计日志。

## 券商状态和安全开关

M12 第一版只提供小资金实盘准备能力，不接真实 SDK。

状态查询：

```json
{
  "live_trading_enabled": false,
  "emergency_stop_active": true,
  "connections": [],
  "safety_switches": []
}
```

安全开关 upsert：

```json
{
  "scope_type": "portfolio",
  "scope_id": "portfolio-uuid",
  "portfolio_id": "portfolio-uuid",
  "broker_type": "*",
  "environment": "*",
  "switch_code": "emergency_stop",
  "is_active": true,
  "reason": "人工紧急停止。"
}
```

约束：

- 安全开关更新需要 `admin` 或 `trader` 角色。
- `scope_type` 仅允许 `global`、`portfolio`、`adapter`。
- `switch_code` 当前仅允许 `emergency_stop`。
- `broker_type` 允许 `*`、`simulated`、`paper`、`live`。
- `environment` 允许 `*`、`sandbox`、`production`。
- `scope_type=portfolio` 时，`scope_id` 必须等于当前用户自己的 `portfolio_id`。

## 复盘和收益归因

每日复盘 upsert：

```json
{
  "portfolio_id": "uuid",
  "review_date": "2026-05-17",
  "market_summary": "按计划控制仓位。",
  "discipline_score": 5,
  "mood_score": 4,
  "key_decisions": ["暂停追高"],
  "action_items": ["复查订单费用"]
}
```

单笔复盘：

```json
{
  "trade_id": "uuid",
  "review_date": "2026-05-17",
  "thesis": "策略信号转订单。",
  "execution_notes": "按计划成交。",
  "outcome": "win",
  "lessons": ["继续执行风控"]
}
```

月度复盘：

```json
{
  "portfolio_id": "uuid",
  "year": 2026,
  "month": 5
}
```

复盘 API 按当前用户隔离组合、成交和复盘记录。单笔复盘只能关联当前用户自己的成交。

## 系统状态

`GET /api/v1/system/status` 要求认证，返回服务版本、环境、数据库状态、备份状态占位和部署状态提示。当前备份状态尚未接入真实 manifest。
