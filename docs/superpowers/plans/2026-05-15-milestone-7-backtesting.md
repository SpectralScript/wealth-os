# 里程碑 7 回测系统 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 建立可复现的策略回测闭环，基于已导入日 K、市场规则和 M6 策略版本生成持久化回测报告。

**Architecture:** M7 第一版只做 L0 研究回测，不生成订单草稿，不接真实券商。回测引擎从 PostgreSQL `daily_bars` 和市场主数据读取确定性样本，按策略版本参数生成信号，再用简化撮合、费用、滑点和市场规则模拟交易，最终保存运行、权益曲线、交易明细和指标报告。后续 M8/M9 会复用这些结果做组合和风控，不在 M7 引入异步队列或 ClickHouse 强依赖。

**Tech Stack:** FastAPI、SQLAlchemy 2.x、Alembic、Pydantic、pytest、Ruff、mypy、Next.js、TypeScript、Vitest。

---

## 分支

当前开发分支：

```text
codex/milestone-7-backtesting
```

## 文件结构

后端：

- Create: `apps/api/app/models/backtest.py`，定义 `BacktestRun`、`BacktestEquityPoint`、`BacktestTrade`、`BacktestReport`。
- Modify: `apps/api/app/models/__init__.py`，导出回测模型。
- Create: `apps/api/alembic/versions/20260515_0007_backtesting.py`，创建回测运行、权益、交易和报告表。
- Create: `apps/api/app/backtesting/__init__.py`。
- Create: `apps/api/app/backtesting/base.py`，定义回测配置、订单意图、成交、权益快照 dataclass。
- Create: `apps/api/app/backtesting/rules.py`，封装交易日、手数、涨跌停和 T+1 规则读取。
- Create: `apps/api/app/backtesting/execution.py`，实现确定性撮合、费用和滑点计算。
- Create: `apps/api/app/backtesting/engine.py`，按策略信号驱动回测并生成权益曲线、交易明细和报告指标。
- Create: `apps/api/app/services/backtests.py`，封装回测创建、运行、查询和持久化。
- Create: `apps/api/app/cli/backtest_run.py`，提供固定样本回测命令。
- Create: `apps/api/app/schemas/backtest.py`，定义回测 API 请求和响应 schema。
- Create: `apps/api/app/api/v1/backtests.py`，提供认证后回测 API。
- Modify: `apps/api/app/main.py`，注册 backtests router 和 OpenAPI tag。
- Create: `apps/api/tests/test_backtest_models.py`。
- Create: `apps/api/tests/test_backtest_engine.py`。
- Create: `apps/api/tests/test_backtest_service.py`。
- Create: `apps/api/tests/test_backtest_api.py`。

前端：

- Create: `apps/web/src/types/backtest.ts`。
- Modify: `apps/web/src/lib/api-client.ts`，新增 `fetchBacktests`、`createBacktest`、`fetchBacktestDetail`、`fetchBacktestEquity`、`fetchBacktestTrades`。
- Create: `apps/web/src/features/backtest/backtest-center.tsx`。
- Create: `apps/web/src/features/backtest/backtest-center.test.tsx`。
- Create: `apps/web/src/app/(main)/backtests/page.tsx`。
- Modify: `apps/web/src/components/layout/main-shell.tsx`，增加“回测”入口。

文档：

- Modify: `docs/api.md`，记录 backtests API。
- Modify: `docs/testing.md`，记录 M7 验证命令。
- Modify: `docs/development_handoff.md`，记录当前分支、M7 进度和下一步。
- Modify: `docs/implementation_plan.md`，M7 收口时更新状态。

## 数据契约

第一版模型字段：

```text
backtest_runs:
  id, strategy_version_id, name, status, market, universe JSON,
  start_date, end_date, initial_cash, cash, holdings JSON,
  parameters JSON, fee_model JSON, slippage_model JSON, rule_snapshot JSON,
  started_at, finished_at, message, created_at

backtest_equity_points:
  id, backtest_run_id, trade_date, cash, market_value, total_equity,
  daily_return, drawdown, positions JSON, created_at

backtest_trades:
  id, backtest_run_id, market, symbol, side, trade_date, price,
  quantity, gross_amount, fee, slippage, net_amount, reason,
  signal_id, created_at

backtest_reports:
  id, backtest_run_id, metrics JSON, summary, created_at
```

第一版枚举/代码值：

```text
backtest_runs.status: running, completed, failed
backtest_trades.side: buy, sell
```

第一版默认参数：

```json
{
  "initial_cash": "100000.00",
  "fee_model": {
    "commission_bps": "2.5",
    "min_fee": "5.00"
  },
  "slippage_model": {
    "slippage_bps": "5.0"
  },
  "execution": {
    "price": "next_open",
    "buy_t_plus": 1,
    "sell_t_plus": 1
  }
}
```

## 回测规则边界

M7 第一版规则：

- 信号在 `signal_date` 生成，交易在下一可交易日开盘价撮合。
- 买入金额按可用现金扣除费用后尽量买入整手，低于一手时跳过。
- 卖出数量不超过已可卖持仓；A 股默认 T+1，买入当日不可卖。
- 若开盘价相对前一交易日收盘价触及 `price_limit_pct`，对应方向成交跳过并记录原因。
- 日终权益使用当日收盘价估值。
- 指标第一版包含 `total_return`、`annualized_return`、`max_drawdown`、`trade_count`、`win_rate`、`final_equity`。

## 任务 1：回测存储模型

- [x] 写失败测试：同一 `BacktestRun` 的 `BacktestEquityPoint.trade_date` 不能重复。
- [x] 写失败测试：`BacktestReport.backtest_run_id` 唯一，确保一个运行只有一份报告。
- [x] 写失败测试：删除 `BacktestRun` 会级联删除权益点、交易和报告。
- [x] 创建 `BacktestRun`、`BacktestEquityPoint`、`BacktestTrade`、`BacktestReport` 模型。
- [x] 在 `apps/api/app/models/__init__.py` 导出新模型。
- [x] 创建 Alembic 迁移 `20260515_0007_backtesting.py`。
- [x] 运行并确认迁移可回滚：

```bash
cd apps/api
uv run pytest tests/test_backtest_models.py -q
uv run alembic upgrade head
uv run alembic downgrade 20260515_0006
uv run alembic upgrade head
uv run ruff check app/models/backtest.py app/models/__init__.py tests/test_backtest_models.py alembic/versions/20260515_0007_backtesting.py
uv run mypy app
```

验证记录：

```text
uv run pytest tests/test_backtest_models.py -q -> 3 passed
uv run alembic upgrade head -> 20260515_0006 -> 20260515_0007
uv run alembic downgrade 20260515_0006 -> 20260515_0007 -> 20260515_0006
uv run alembic upgrade head -> 20260515_0006 -> 20260515_0007
uv run ruff check app/models/backtest.py app/models/strategy.py app/models/__init__.py tests/test_backtest_models.py alembic/versions/20260515_0007_backtesting.py -> passed
uv run mypy app -> passed
```

- [x] 提交：

```bash
git add apps/api/app/models/backtest.py apps/api/app/models/__init__.py apps/api/alembic/versions/20260515_0007_backtesting.py apps/api/tests/test_backtest_models.py
git commit -m "功能：增加回测存储模型"
```

## 任务 2：确定性回测引擎

- [x] 创建 `apps/api/app/backtesting/base.py`，包含 `BacktestConfig`、`OrderIntent`、`ExecutedTrade`、`EquitySnapshot` dataclass。
- [x] 写失败测试：买入信号在下一交易日开盘价撮合，并扣除佣金和滑点。
- [x] 写失败测试：买入数量按 `Instrument.lot_size` 向下取整到整手。
- [x] 写失败测试：A 股 T+1 下，买入当日不能被卖出信号卖出。
- [x] 写失败测试：触及涨停时买入跳过，触及跌停时卖出跳过。
- [x] 写失败测试：权益曲线按收盘价计算 `cash + market_value`。
- [x] 实现 `apps/api/app/backtesting/rules.py`，提供：

```text
get_open_trade_dates(db, market, start_date, end_date)
get_instrument_rule_snapshot(db, market, symbol, trade_date)
get_lot_size(db, market, symbol)
is_price_limited(previous_close, open_price, direction, price_limit_pct)
```

- [x] 实现 `apps/api/app/backtesting/execution.py`，提供：

```text
calculate_fee(gross_amount, fee_model)
apply_slippage(price, direction, slippage_model)
quantity_for_cash(cash, price, lot_size, fee_model)
```

- [x] 实现 `apps/api/app/backtesting/engine.py`，提供：

```text
run_backtest_engine(db, strategy_version, config) -> BacktestResult
```

- [x] 运行：

```bash
cd apps/api
uv run pytest tests/test_backtest_engine.py -q
uv run ruff check app/backtesting tests/test_backtest_engine.py
uv run mypy app
```

验证记录：

```text
uv run pytest tests/test_backtest_engine.py -q -> 5 passed
uv run ruff check app/backtesting tests/test_backtest_engine.py -> passed
uv run mypy app -> passed
```

- [x] 提交：

```bash
git add apps/api/app/backtesting apps/api/tests/test_backtest_engine.py
git commit -m "功能：增加确定性回测引擎"
```

## 任务 3：回测服务和 CLI

- [x] 写失败测试：`run_backtest` 会创建 `completed` 的 `BacktestRun`、权益曲线、交易明细和报告。
- [x] 写失败测试：样本无信号时仍生成权益曲线和 `trade_count=0` 报告。
- [x] 写失败测试：运行失败会保存 `failed` 状态和错误消息。
- [x] 实现 `apps/api/app/services/backtests.py`：

```text
run_backtest(db, strategy_code, version, market, symbols, start_date, end_date, initial_cash, fee_model, slippage_model)
list_backtests(db, filters)
get_backtest(db, backtest_id)
list_backtest_equity(db, backtest_id)
list_backtest_trades(db, backtest_id)
get_backtest_report(db, backtest_id)
```

- [x] 实现 CLI：

```bash
cd apps/api
uv run python -m app.cli.backtest_run --strategy simple_momentum --market CN --symbol 600000.SS --start 2026-05-11 --end 2026-05-15 --initial-cash 100000 --database-url sqlite:///./dev.db
```

预期输出包含：

```text
strategy=simple_momentum
status=completed
final_equity=
trade_count=
```

- [x] 运行：

```bash
cd apps/api
uv run pytest tests/test_backtest_service.py -q
uv run python -m app.cli.backtest_run --strategy simple_momentum --market CN --symbol 600000.SS --start 2026-05-11 --end 2026-05-15 --initial-cash 100000 --database-url sqlite:////private/tmp/wealth_quant_backtest_cli.db
uv run ruff check app tests/test_backtest_service.py
uv run mypy app
```

验证记录：

```text
uv run pytest tests/test_backtest_service.py -q -> 3 passed
uv run python -m app.cli.backtest_run --strategy simple_momentum --market CN --symbol 600000.SS --start 2026-05-11 --end 2026-05-15 --initial-cash 100000 --database-url sqlite:////private/tmp/wealth_quant_backtest_cli.db -> status=completed, trade_count=1
uv run ruff check app tests/test_backtest_service.py -> passed
uv run mypy app -> passed
uv run pytest -q -> passed
```

- [x] 提交：

```bash
git add apps/api/app/services/backtests.py apps/api/app/cli/backtest_run.py apps/api/tests/test_backtest_service.py
git commit -m "功能：支持回测运行服务"
```

## 任务 4：回测 API

- [x] 写失败测试：未登录访问 `/api/v1/backtests` 返回 401 或 403。
- [x] 写失败测试：`POST /api/v1/backtests` 使用策略代码、市场、证券、日期和初始资金创建回测。
- [x] 写失败测试：`GET /api/v1/backtests` 返回回测运行列表，支持 `strategy_code`、`status`、`limit`、`offset`。
- [x] 写失败测试：`GET /api/v1/backtests/{backtest_id}` 返回配置快照和报告摘要。
- [x] 写失败测试：`GET /api/v1/backtests/{backtest_id}/equity` 返回权益曲线。
- [x] 写失败测试：`GET /api/v1/backtests/{backtest_id}/trades` 返回交易明细。
- [x] 创建 `apps/api/app/schemas/backtest.py`。
- [x] 创建并注册 `apps/api/app/api/v1/backtests.py`。
- [x] 在 `docs/api.md` 记录：

```text
POST /api/v1/backtests
GET /api/v1/backtests
GET /api/v1/backtests/{backtest_id}
GET /api/v1/backtests/{backtest_id}/equity
GET /api/v1/backtests/{backtest_id}/trades
GET /api/v1/backtests/{backtest_id}/report
```

- [x] 运行：

```bash
cd apps/api
uv run pytest tests/test_backtest_api.py -q
uv run pytest -q
uv run ruff check .
uv run mypy app
```

验证记录：

```text
uv run pytest tests/test_backtest_api.py -q -> 6 passed
uv run pytest -q -> passed
uv run ruff check . -> passed
uv run mypy app -> passed
```

- [x] 提交：

```bash
git add apps/api/app/api/v1/backtests.py apps/api/app/schemas/backtest.py apps/api/app/main.py apps/api/tests/test_backtest_api.py docs/api.md
git commit -m "功能：开放回测 API"
```

## 任务 5：前端回测中心

- [x] 写失败测试：回测中心展示历史回测名称、策略、状态、区间和最终权益。
- [x] 写失败测试：用户可提交策略代码、市场、证券、日期和初始资金创建回测。
- [x] 写失败测试：选中回测后展示指标、权益曲线样本和交易明细。
- [x] 写失败测试：无回测记录时展示“暂无回测记录。”。
- [x] 新增 `apps/web/src/types/backtest.ts`。
- [x] 在 `apps/web/src/lib/api-client.ts` 增加 `fetchBacktests`、`createBacktest`、`fetchBacktestDetail`、`fetchBacktestEquity`、`fetchBacktestTrades`。
- [x] 创建 `apps/web/src/features/backtest/backtest-center.tsx`。
- [x] 创建 `/backtests` 页面，并在主导航增加“回测”入口。
- [x] 运行：

```bash
npm run test --workspace web -- src/features/backtest/backtest-center.test.tsx
npm run test --workspace web
npm run lint --workspace web
npm run typecheck --workspace web
npm run build --workspace web
```

验证记录：

```text
npm run test --workspace web -- src/features/backtest/backtest-center.test.tsx -> 4 passed
npm run test --workspace web -> 43 passed
npm run lint --workspace web -> passed
npm run typecheck --workspace web -> passed
npm run build --workspace web -> passed，包含 /backtests
curl --noproxy '*' -I http://127.0.0.1:3000/backtests -> HTTP/1.1 200 OK
```

- [x] 提交：

```bash
git add apps/web/src/types/backtest.ts apps/web/src/lib/api-client.ts apps/web/src/features/backtest/backtest-center.tsx apps/web/src/features/backtest/backtest-center.test.tsx apps/web/src/app/(main)/backtests/page.tsx apps/web/src/components/layout/main-shell.tsx
git commit -m "功能：增加回测中心页面"
```

## 任务 6：文档和 M7 收口验证

- [x] 更新 `docs/testing.md`，加入 M7 后端、前端和迁移验证命令。
- [x] 更新 `docs/implementation_plan.md`，记录 M7 完成范围。
- [x] 更新 `docs/development_handoff.md`，记录当前分支、最近提交、M7 完成切片和下一步。
- [x] 运行完整验证：

```bash
cd apps/api
uv run pytest -q
uv run ruff check .
uv run mypy app
uv run alembic upgrade head
uv run alembic downgrade 20260515_0006
uv run alembic upgrade head
cd ../..
npm run test --workspace web
npm run lint --workspace web
npm run typecheck --workspace web
npm run build --workspace web
git diff --check
```

验证记录：

```text
uv run pytest -q -> passed
uv run ruff check . -> passed
uv run mypy app -> passed
uv run alembic upgrade head -> passed
uv run alembic downgrade 20260515_0006 -> 20260515_0007 -> 20260515_0006
uv run alembic upgrade head -> 20260515_0006 -> 20260515_0007
npm run test --workspace web -> 43 passed
npm run lint --workspace web -> passed
npm run typecheck --workspace web -> passed
npm run build --workspace web -> passed，包含 /backtests
```

- [x] 补本地路由冒烟记录：

```bash
npm run dev --workspace web -- --port 3000
curl --noproxy '*' -I http://127.0.0.1:3000/backtests
```

预期：`/backtests` 返回 HTTP 200，HTML 包含 `(main)/backtests/page.js`。

验证记录：

```text
npm run dev --workspace web -- --port 3000 -> Ready
curl --noproxy '*' -I http://127.0.0.1:3000/backtests -> HTTP/1.1 200 OK
dev server 已停止，端口 3000 无监听进程
```

- [x] 提交：

```bash
git add docs/testing.md docs/implementation_plan.md docs/development_handoff.md docs/superpowers/plans/2026-05-15-milestone-7-backtesting.md
git commit -m "文档：收口里程碑 7 回测系统"
```

## 执行顺序

1. 任务 1 回测模型和迁移。
2. 任务 2 确定性回测引擎。
3. 任务 3 回测服务和 CLI。
4. 任务 4 认证后回测 API。
5. 任务 5 前端回测中心。
6. 任务 6 文档、冒烟和最终验证。

## 自检结果

- 规格覆盖：持久化回测、确定性撮合、费用、滑点、A 股 T+1、涨跌停、手数、报告、API 和前端回测中心均有对应任务。
- 占位扫描：计划内没有未定义文件，命令、路径、模型字段和接口均已明确。
- 类型一致性：后端统一使用 `BacktestRun` / `BacktestEquityPoint` / `BacktestTrade` / `BacktestReport`，前端统一使用 `BacktestRunRead`、`BacktestEquityPointRead`、`BacktestTradeRead`、`BacktestReportRead`。
