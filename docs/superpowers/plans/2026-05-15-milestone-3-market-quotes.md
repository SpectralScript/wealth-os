# 里程碑 3 行情数据接入实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 建立日 K 行情数据的最小导入、校验、存储和查询闭环。

**Architecture:** 所有行情数据通过 `DataProvider` 协议进入系统，第一阶段使用 CSV provider 和 PostgreSQL 开发 fallback，暂不强依赖 ClickHouse。后续 ClickHouse 接入时保持 provider、ingestion job 和质量检查接口不变。

**Tech Stack:** FastAPI、SQLAlchemy 2.x、Alembic、Python `csv` / `decimal`、pytest、Next.js、TypeScript。

---

## 分支

当前开发分支：

```text
codex/milestone-3-market-quotes
```

## 文件结构

后端：

- 已创建：`apps/api/app/providers/market_data.py`，定义 `DataProvider`、`DailyBar` 和 `CsvDailyBarProvider`。
- 已创建：`apps/api/tests/test_market_data_provider.py`，覆盖 CSV provider 的 symbol 和日 K 查询。
- 已创建：`apps/api/tests/fixtures/daily_bars_csv/daily_bars.csv`，提供最小日 K fixture。
- 已创建：`apps/api/app/models/market_data.py`，保存 `DataProviderRecord`、`IngestionJob`、`DailyBarRecord`、`DataQualityResult`。
- 已创建：`apps/api/alembic/versions/20260515_0003_market_quotes.py`。
- 已创建：`apps/api/app/services/market_data_import.py`，负责从 provider 导入日 K 并生成质量结果。
- 已创建：`apps/api/app/cli/market_data_import.py`。
- 已创建：`apps/api/app/api/v1/market_data.py`。
- 已创建：`apps/api/app/schemas/market_data.py`。
- 已创建：`apps/api/tests/test_market_data_import.py` 和 `apps/api/tests/test_market_data_api.py`。

前端：

- 已创建：`apps/web/src/types/market-data.ts`。
- 已修改：`apps/web/src/lib/api-client.ts`。
- 已创建：`apps/web/src/features/market-data/market-data-overview.tsx`。
- 已创建：`apps/web/src/app/(main)/market-data/page.tsx`。
- 已修改：`apps/web/src/components/layout/main-shell.tsx`。

文档：

- 已修改：`docs/api.md`。
- 已修改：`docs/testing.md`。
- 已修改：`docs/development_handoff.md`。

## 任务 1：DataProvider 与 CSV 日 K Provider

状态：已完成第一版。

- [x] 写失败测试：`CsvDailyBarProvider.get_daily_bars()` 按 symbol 和日期过滤。
- [x] 写失败测试：`CsvDailyBarProvider.get_symbols()` 按 market 返回去重 symbol。
- [x] 实现 `DailyBar` dataclass、`DataProvider` Protocol 和 `CsvDailyBarProvider`。
- [x] 运行：

```bash
cd apps/api
uv run pytest tests/test_market_data_provider.py -q
```

预期：`2 passed`。

## 任务 2：PostgreSQL 开发存储模型

- [x] 写失败测试：`DataProviderRecord`、`IngestionJob`、`DailyBarRecord`、`DataQualityResult` 可以持久化。
- [x] 写失败测试：同一 `market`、`symbol`、`trade_date` 的日 K 不能重复。
- [x] 创建 `apps/api/app/models/market_data.py`。
- [x] 导出模型到 `apps/api/app/models/__init__.py`。
- [x] 创建 Alembic 迁移 `20260515_0003_market_quotes.py`。
- [x] 运行模型测试和迁移升降级。
- [x] 提交：

```bash
git commit -m "feat: add market quote storage models"
```

## 任务 3：日 K 导入服务与质量检查

- [x] 写失败测试：从 `CsvDailyBarProvider` 导入固定 fixture 后生成 `IngestionJob` 和 `DailyBarRecord`。
- [x] 写失败测试：重复导入相同 fixture 幂等更新，不重复插入。
- [x] 写失败测试：OHLC 非法时生成 `DataQualityResult`，例如 `high < low` 或 `close > high`。
- [x] 写失败测试：按交易日历发现缺失交易日。
- [x] 创建 `apps/api/app/services/market_data_import.py`。
- [x] 运行：

```bash
cd apps/api
uv run pytest tests/test_market_data_import.py -q
uv run ruff check app tests/test_market_data_import.py
uv run mypy app
```

- [x] 提交：

```bash
git commit -m "feat: import daily bars from provider"
```

## 任务 4：CLI 与只读 API

- [x] 写失败测试：`python -m app.cli.market_data_import --input-file <csv>` 可导入 fixture 并输出中文摘要。
- [x] 写失败测试：`GET /api/v1/market-data/daily-bars?market=CN&symbol=600000.SS` 返回日 K。
- [x] 写失败测试：`GET /api/v1/market-data/ingestion-jobs` 返回采集任务。
- [x] 写失败测试：`GET /api/v1/market-data/quality-results` 返回质量结果。
- [x] 创建 CLI、schema 和 router。
- [x] 注册 router 到 `apps/api/app/main.py`。
- [x] 提交：

```bash
git commit -m "feat: expose market data import APIs"
```

## 任务 5：前端最小页面

- [x] 写失败测试：页面加载采集任务、日 K 表格和质量结果空态。
- [x] 增加 API client 和类型。
- [x] 创建 `/market-data` 页面。
- [x] 在主导航增加“行情数据”入口。
- [x] 运行：

```bash
npm run test --workspace web -- src/features/market-data
npm run lint --workspace web
npm run typecheck --workspace web
npm run build --workspace web
```

- [x] 提交：

```bash
git commit -m "feat: add market data dashboard page"
```

## 收口验证

```bash
cd apps/api
uv run pytest -q
uv run ruff check .
uv run mypy app
uv run alembic upgrade head
uv run alembic downgrade 20260514_0002
uv run alembic upgrade head
cd ../..
npm run test --workspace web
npm run lint --workspace web
npm run typecheck --workspace web
npm run build --workspace web
git diff --check
```

2026-05-15 收口验证已通过：

```text
uv run pytest -q：47 passed
uv run ruff check .：All checks passed
uv run mypy app：35 source files clean
uv run alembic upgrade head / downgrade 20260514_0002 / upgrade head：通过
npm run test --workspace web：18 passed
npm run lint --workspace web：通过
npm run typecheck --workspace web：通过
npm run build --workspace web：通过，包含 /market-data
git diff --check：通过
```
