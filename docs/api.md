# API 指南

API 以稳定健康检查和版本化路由组为基础，后续按领域逐步扩展。

## 当前端点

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
DELETE /api/v1/auth/sessions/{id}
GET /api/v1/markets
GET /api/v1/markets/{market_code}
GET /api/v1/markets/{market_code}/calendar
GET /api/v1/markets/{market_code}/sessions
GET /api/v1/markets/{market_code}/rules
GET /api/v1/instruments
GET /api/v1/instruments/{market_code}/{symbol}
GET /api/v1/instruments/{market_code}/{symbol}/profile
GET /api/v1/market-data/daily-bars
GET /api/v1/market-data/ingestion-jobs
GET /api/v1/market-data/quality-results
GET /api/v1/watchlists
POST /api/v1/watchlists
POST /api/v1/watchlists/{watchlist_id}/items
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
POST /api/v1/dev/seed-market-reference
```

`/health` 和 `/api/v1/health` 返回相同结构：

```json
{
  "service": "WealthQuant API",
  "environment": "development",
  "status": "OK",
  "version": "0.1.0",
  "checked_at": "2026-05-13T00:00:00Z",
  "components": [
    {
      "name": "api",
      "status": "OK",
      "message": "FastAPI 应用正在处理请求。"
    }
  ]
}
```

## 通用约定

- 公开业务 API 使用 `/api/v1` 前缀。
- 根路径健康检查保留给基础设施使用。
- 响应模型使用 Pydantic 声明。
- Access token 使用 `Authorization: Bearer <token>`。
- Refresh token 是不透明随机字符串，服务端只保存哈希。
- 前端通过统一会话 provider 保存当前 token pair，不允许页面组件直接散落写入 `localStorage`。
- 如果 `/auth/me` 拒绝已保存的 access token，前端会尝试一次 `/auth/refresh`，持久化轮换后的 token pair，然后恢复认证状态。
- 未来交易相关路由必须写审计事件。
- 未来订单相关路由在批准或提交前必须调用风控检查。

## 认证

注册和登录返回：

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
    "roles": ["admin"]
  }
}
```

Refresh 会轮换 refresh token。Logout 和 session 删除会撤销 refresh session。前端设备/会话管理页面位于 `/settings/sessions`。

Session 列表包含 token hint 和设备元数据：

```json
{
  "id": "uuid",
  "refresh_token_hint": "ab12cd34",
  "user_agent": "Mozilla/5.0 ...",
  "ip_address": "127.0.0.1",
  "created_at": "2026-05-14T00:00:00Z",
  "last_used_at": "2026-05-14T00:00:00Z",
  "expires_at": "2026-06-13T00:00:00Z",
  "revoked_at": null
}
```

## 市场与证券主数据

市场主数据端点均为只读查询，开发环境额外提供参考数据种子端点：

```text
GET /api/v1/markets
GET /api/v1/markets/{market_code}
GET /api/v1/markets/{market_code}/calendar
GET /api/v1/markets/{market_code}/sessions
GET /api/v1/markets/{market_code}/rules
GET /api/v1/instruments
GET /api/v1/instruments/{market_code}/{symbol}
GET /api/v1/instruments/{market_code}/{symbol}/profile
POST /api/v1/dev/seed-market-reference
```

查询参数：

- `GET /api/v1/markets/{market_code}/calendar` 支持 `start` 和 `end` 日期过滤，也支持 `month=YYYY-MM` 按自然月查询。
- `GET /api/v1/markets/{market_code}/rules` 支持 `trade_date`，传入后返回该日期有效的规则版本；也支持 `rule_code` 和 `exchange` 过滤。
- `GET /api/v1/instruments` 支持 `market`、`q`、`limit`、`offset` 和 `sort`。`limit` 范围为 1 到 200，`offset` 从 0 开始；`sort` 可取 `market`、`-market`、`symbol`、`-symbol`、`name`、`-name`。

证券列表响应包含分页元数据：

```json
{
  "items": [
    {
      "id": "uuid",
      "symbol": "00700.HK",
      "name": "Tencent Holdings",
      "instrument_type": "stock",
      "lot_size": 100,
      "tick_size": "0.01",
      "listing_status": "listed",
      "market": {
        "id": "uuid",
        "code": "HK",
        "name": "Hong Kong",
        "currency": "HKD",
        "timezone": "Asia/Hong_Kong"
      },
      "exchange": {
        "id": "uuid",
        "code": "HKEX",
        "name": "Hong Kong Exchanges"
      }
    }
  ],
  "total": 1,
  "limit": 20,
  "offset": 0,
  "has_next": false
}
```

证券详情响应包含嵌套的 `market` 和 `exchange` 信息，方便前端直接展示市场、币种、时区和交易所名称。市场规则必须按 `market`、`exchange`、`rule_code` 和交易日期选择有效版本。

股票画像第一版端点：

```text
GET /api/v1/instruments/{market_code}/{symbol}/profile
```

响应包含 `instrument` 和 `daily_bars`。`instrument` 使用证券详情结构；`daily_bars` 返回最近日 K，按交易日倒序排列。缺少行情时 `daily_bars` 返回空数组，前端应展示空态而不是报错。

`POST /api/v1/dev/seed-market-reference` 仅用于非生产环境，写入 A 股、港股、交易所、交易时段和基础市场规则参考数据；`APP_ENV=production` 时返回 404。

## 行情数据

行情数据端点用于查看 M3 导入闭环产生的日 K、采集任务和质量检查结果：

```text
GET /api/v1/market-data/daily-bars
GET /api/v1/market-data/ingestion-jobs
GET /api/v1/market-data/quality-results
```

查询参数：

- `GET /api/v1/market-data/daily-bars` 要求 `market` 和 `symbol`，可选 `start`、`end` 和 `limit`。
- `GET /api/v1/market-data/ingestion-jobs` 支持 `status` 和 `limit`。
- `GET /api/v1/market-data/quality-results` 支持 `severity`、`check_code` 和 `limit`。

日 K 当前使用 PostgreSQL 开发 fallback 保存，后续接入 ClickHouse 时保持 API 契约稳定。

## 自选股

自选股端点均要求 `Authorization: Bearer <access_token>`，并按当前用户隔离：

```text
GET /api/v1/watchlists
POST /api/v1/watchlists
POST /api/v1/watchlists/{watchlist_id}/items
PATCH /api/v1/watchlists/{watchlist_id}/items/{item_id}
DELETE /api/v1/watchlists/{watchlist_id}/items/{item_id}
```

`POST /api/v1/watchlists` 请求示例：

```json
{
  "name": "核心持仓",
  "description": "长期跟踪"
}
```

`POST /api/v1/watchlists/{watchlist_id}/items` 请求示例：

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

`PATCH /api/v1/watchlists/{watchlist_id}/items/{item_id}` 请求示例：

```json
{
  "note": "更新后的备注",
  "priority": 3,
  "target_price": "13.2500",
  "stop_loss_price": "9.7500"
}
```

条目编辑只允许更新备注、优先级、目标价和止损价；`market` 和 `symbol` 不通过该端点修改。

同一用户下自选股列表名称不能重复；同一列表内同一 `market` / `symbol` 不能重复。冲突时返回 409，并使用中文 `detail` 供前端展示。

## 新闻公告

新闻公告端点均要求 `Authorization: Bearer <access_token>`：

```text
GET /api/v1/news/articles
GET /api/v1/news/articles/{article_id}
```

`GET /api/v1/news/articles` 支持 `market`、`symbol`、`event_type`、`importance_min`、`limit` 和 `offset`。列表按 `published_at` 倒序返回，响应包含来源、原文档和关联证券，供新闻雷达页和股票画像摘要复用。

详情端点返回单篇新闻公告、来源、原文档归档字段和关联证券。找不到文章时返回 404。

## 策略和信号

策略和信号端点均要求 `Authorization: Bearer <access_token>`。M6 第一版只提供只读查询，不生成订单草稿，不接真实交易。

```text
GET /api/v1/strategies
GET /api/v1/strategies/{strategy_id}/versions
GET /api/v1/signals
GET /api/v1/strategy-runs
```

查询参数：

- `GET /api/v1/strategies` 返回策略基础信息和当前启用版本的参数快照。
- `GET /api/v1/strategies/{strategy_id}/versions` 返回指定策略的全部版本参数快照。
- `GET /api/v1/signals` 支持 `market`、`symbol`、`status`、`direction`、`strategy_code`、`limit` 和 `offset`。
- `GET /api/v1/strategy-runs` 支持 `status`、`strategy_code`、`limit` 和 `offset`。

信号响应包含 `strategy_code`、`strategy_version`、`signal_type`、`direction`、`confidence`、`status`、`reason`、`expires_at` 和 `details`。前端直接展示给用户的方向、状态和原因应转成中文文案；接口字段名和枚举值保持英文契约。

## 回测

回测端点均要求 `Authorization: Bearer <access_token>`。M7 第一版使用已持久化策略信号、日 K、市场规则、费用模型和滑点模型生成研究回测，不生成订单草稿，不接真实交易。

```text
POST /api/v1/backtests
GET /api/v1/backtests
GET /api/v1/backtests/{backtest_id}
GET /api/v1/backtests/{backtest_id}/equity
GET /api/v1/backtests/{backtest_id}/trades
GET /api/v1/backtests/{backtest_id}/report
```

`POST /api/v1/backtests` 请求示例：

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

查询参数：

- `GET /api/v1/backtests` 支持 `strategy_code`、`status`、`limit` 和 `offset`。
- `GET /api/v1/backtests/{backtest_id}` 返回配置快照、状态和报告摘要。
- `GET /api/v1/backtests/{backtest_id}/equity` 返回逐日权益曲线和持仓快照。
- `GET /api/v1/backtests/{backtest_id}/trades` 返回模拟成交明细。
- `GET /api/v1/backtests/{backtest_id}/report` 返回指标报告。

回测运行响应包含 `strategy_code`、`strategy_version`、`universe`、`parameters`、`fee_model`、`slippage_model`、`rule_snapshot` 和 `report`。`report.metrics` 第一版包含 `total_return`、`annualized_return`、`max_drawdown`、`trade_count`、`win_rate` 和 `final_equity`。

## 组合和风控

组合和风控端点均要求 `Authorization: Bearer <access_token>`，并按当前用户隔离组合：

```text
GET /api/v1/portfolios
GET /api/v1/portfolios/{portfolio_id}/summary
GET /api/v1/portfolios/{portfolio_id}/positions
POST /api/v1/risk/checks
GET /api/v1/risk/checks
```

`GET /api/v1/portfolios` 返回当前用户的组合列表。`GET /api/v1/portfolios/{portfolio_id}/summary` 返回现金余额、可用现金、持仓市值、总权益、持仓数量、市场暴露和行业暴露。`GET /api/v1/portfolios/{portfolio_id}/positions` 返回组合持仓，按市场和证券代码排序。

`POST /api/v1/risk/checks` 第一版支持 `cash_check`，请求示例：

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

风控检查会选择该组合在交易日期有效的 `risk_rules`，执行后保存 `risk_check_results`。响应包含 `status`、`severity`、`subject_type`、`subject_id`、`evidence` 和 `message`。`GET /api/v1/risk/checks` 支持 `portfolio_id`、`status`、`limit` 和 `offset`。

## 订单草稿和模拟交易

订单端点均要求 `Authorization: Bearer <access_token>`，并按当前用户隔离组合和订单：

```text
GET /api/v1/orders/plans
POST /api/v1/orders/plans
POST /api/v1/orders/plans/{plan_id}/risk-check
POST /api/v1/orders/plans/{plan_id}/approve
POST /api/v1/orders/plans/{plan_id}/reject
GET /api/v1/orders
GET /api/v1/orders/trades
POST /api/v1/orders/{order_id}/simulate-fill
```

`GET /api/v1/orders/plans`、`GET /api/v1/orders` 和 `GET /api/v1/orders/trades` 返回当前用户的历史订单草稿、模拟订单和成交记录，均支持 `limit` 和 `offset`；`limit` 范围为 1 到 100，`offset` 从 0 开始。草稿和订单按创建时间倒序返回，成交按成交时间倒序返回。

`POST /api/v1/orders/plans` 创建订单草稿，初始 `status=draft`、`risk_status=PENDING`：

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

`POST /api/v1/orders/plans/{plan_id}/risk-check` 请求示例：

```json
{
  "trade_date": "2026-05-15"
}
```

第一版复用 M8 `cash_check`，风控 `PASS` / `WARN` 会把订单草稿推进到 `risk_checked`，`BLOCK` 保留风控结果但不允许批准。

`POST /api/v1/orders/plans/{plan_id}/approve` 负责人工确认并创建模拟券商订单：

```json
{
  "account_id": "uuid",
  "idempotency_key": "manual-confirm-20260517-0001",
  "warn_reason": null
}
```

批准规则：

- `BLOCK` 风控结果返回 400，不创建订单。
- `WARN` 风控结果必须填写 `warn_reason`。
- 重复提交相同 `idempotency_key` 返回同一订单。
- 批准和提交都会写审计日志。

`POST /api/v1/orders/plans/{plan_id}/reject` 请求示例：

```json
{
  "reason": "价格不合适。"
}
```

`POST /api/v1/orders/{order_id}/simulate-fill` 对已提交订单生成模拟成交，写入 `trades`，同步更新账户现金、现金流水和持仓，并写审计日志。M9 第一版仅支持 `broker_type=simulated`，不接真实券商。

## 券商状态和安全开关

券商端点均要求 `Authorization: Bearer <access_token>`。M12 第一版只提供状态和安全开关 API，不接入真实券商 SDK，不开放自动实盘下单：

```text
GET /api/v1/brokers/status
GET /api/v1/brokers/safety-switches
POST /api/v1/brokers/safety-switches
```

`GET /api/v1/brokers/status` 返回当前用户的券商连接、安全开关摘要和实盘写入总开关：

```json
{
  "live_trading_enabled": false,
  "emergency_stop_active": true,
  "connections": [
    {
      "id": "uuid",
      "broker_type": "paper",
      "environment": "sandbox",
      "display_name": "Paper Sandbox",
      "status": "connected",
      "capabilities": {"submit_order": true}
    }
  ],
  "safety_switches": [
    {
      "id": "uuid",
      "scope_type": "portfolio",
      "scope_id": "portfolio-uuid",
      "broker_type": "*",
      "environment": "*",
      "switch_code": "emergency_stop",
      "is_active": true,
      "reason": "组合暂停。"
    }
  ]
}
```

`POST /api/v1/brokers/safety-switches` 创建或更新安全开关，并写入 `broker.safety_switch_upsert` 审计日志：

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

`scope_type=portfolio` 时，`scope_id` 必须等于当前用户自己的 `portfolio_id`。`scope_type=global` 和 `scope_type=adapter` 用于后续全局和 adapter 级安全门控制。

## 复盘和收益归因

复盘端点均要求 `Authorization: Bearer <access_token>`，并按当前用户隔离组合、成交和复盘记录：

```text
GET /api/v1/reviews/daily
POST /api/v1/reviews/daily
GET /api/v1/reviews/trades
POST /api/v1/reviews/trades
POST /api/v1/reviews/mistakes
GET /api/v1/reviews/performance
POST /api/v1/reviews/monthly
```

`GET /api/v1/reviews/daily` 支持 `portfolio_id`、`limit` 和 `offset`，按复盘日期倒序返回当前用户每日复盘。`POST /api/v1/reviews/daily` 按当前用户、组合和日期执行 upsert：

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

`GET /api/v1/reviews/trades` 支持 `trade_id`、`limit` 和 `offset`。`POST /api/v1/reviews/trades` 只能复盘当前用户自己的成交，同一成交重复提交会更新原单笔复盘：

```json
{
  "trade_id": "uuid",
  "review_date": "2026-05-17",
  "thesis": "策略信号转订单。",
  "execution_notes": "按计划成交。",
  "outcome": "followed_plan",
  "lessons": ["继续执行风控"]
}
```

`POST /api/v1/reviews/mistakes` 创建错误复盘，可关联单笔复盘：

```json
{
  "portfolio_id": "uuid",
  "trade_review_id": "uuid",
  "mistake_type": "execution_delay",
  "severity": "medium",
  "description": "确认耗时过长。",
  "root_cause": "盘前准备不足。",
  "prevention": "提前生成候选订单。",
  "occurred_on": "2026-05-17"
}
```

`GET /api/v1/reviews/performance` 要求 `portfolio_id`，支持 `start`、`end`、`attribution_type`、`limit` 和 `offset`，返回日度收益率、盈亏、费用和归因明细。

`POST /api/v1/reviews/monthly` 聚合指定组合、年月内的日度绩效和错误复盘，生成或更新月度复盘摘要：

```json
{
  "portfolio_id": "uuid",
  "year": 2026,
  "month": 5
}
```

## 后续 API 方向

后续里程碑会继续加入真实券商账户同步、订单状态同步和小资金实盘前置 UI。复盘和收益归因 API 已在 M11 提供第一版；券商状态和安全开关 API 已在 M12 提供第一版。
