# 里程碑 6 策略和信号 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 建立版本化策略、固定日 K 样本信号生成、认证后信号查询和前端策略中心的最小闭环。

**Architecture:** M6 第一版只做 L0/L1 研究和建议，不生成订单草稿，不触碰真实交易。策略运行从 PostgreSQL `daily_bars` 读取已导入日 K，使用纯 Python 策略协议生成可解释 `signals`，并通过认证后只读 API 和前端页面展示。策略版本、参数快照和信号理由必须可追溯，后续 M7 回测和 M9 风控会复用这些表。

**Tech Stack:** FastAPI、SQLAlchemy 2.x、Alembic、Pydantic、pytest、Next.js、TypeScript、Vitest。

---

## 分支

当前开发分支：

```text
codex/milestone-6-strategy-signals
```

## 文件结构

后端：

- Create: `apps/api/app/models/strategy.py`，定义 `Strategy`、`StrategyVersion`、`FactorDefinition`、`StrategyRun`、`Signal`。
- Modify: `apps/api/app/models/__init__.py`，导出策略和信号模型。
- Create: `apps/api/alembic/versions/20260515_0006_strategy_signals.py`，创建策略、版本、因子、运行和信号表。
- Create: `apps/api/app/strategies/__init__.py`。
- Create: `apps/api/app/strategies/base.py`，定义策略协议、输入 bars 和候选信号 dataclass。
- Create: `apps/api/app/strategies/momentum.py`，实现 `SimpleMomentumStrategy`。
- Create: `apps/api/app/strategies/mean_reversion.py`，实现 `MeanReversionStrategy`。
- Create: `apps/api/app/services/strategy_signals.py`，封装默认策略种子、策略运行、信号 upsert、查询和状态流转。
- Create: `apps/api/app/cli/strategy_run.py`，提供固定样本策略运行命令。
- Create: `apps/api/app/schemas/strategy.py`，定义策略、版本、运行和信号响应 schema。
- Create: `apps/api/app/api/v1/strategies.py`，提供认证后只读 API。
- Modify: `apps/api/app/main.py`，注册 strategies router 和 OpenAPI tag。
- Create: `apps/api/tests/test_strategy_models.py`。
- Create: `apps/api/tests/test_strategy_engine.py`。
- Create: `apps/api/tests/test_strategy_signal_service.py`。
- Create: `apps/api/tests/test_strategy_api.py`。

前端：

- Create: `apps/web/src/types/strategy.ts`。
- Modify: `apps/web/src/lib/api-client.ts`，新增 `fetchStrategies`、`fetchStrategyVersions`、`fetchSignals`、`fetchStrategyRuns`。
- Create: `apps/web/src/features/strategy/strategy-center.tsx`。
- Create: `apps/web/src/features/strategy/strategy-center.test.tsx`。
- Create: `apps/web/src/app/(main)/strategies/page.tsx`。
- Modify: `apps/web/src/components/layout/main-shell.tsx`，保留并接通“策略”入口。
- Modify: `apps/web/src/features/market/instrument-detail.tsx`，展示当前证券最近信号摘要。
- Modify: `apps/web/src/features/market/instrument-detail.test.tsx`，覆盖信号摘要有数据和空态。
- Modify: `apps/web/src/features/dashboard/foundation-dashboard.tsx`，增加最新信号块。
- Create or Modify: `apps/web/src/features/dashboard/foundation-dashboard.test.tsx`，覆盖驾驶舱信号块。

文档：

- Modify: `docs/api.md`，记录 strategies 和 signals API。
- Modify: `docs/testing.md`，记录 M6 验证命令。
- Modify: `docs/development_handoff.md`，记录当前分支、M6 进度和下一步。
- Modify: `docs/implementation_plan.md`，M6 收口时更新状态。

## 数据契约

第一版模型字段：

```text
strategies:
  id, code, name, description, is_active, created_at

strategy_versions:
  id, strategy_id, version, parameters JSON, description, is_active, created_at

factor_definitions:
  id, code, name, description, formula, created_at

strategy_runs:
  id, strategy_version_id, run_type, status, universe JSON,
  start_date, end_date, started_at, finished_at, message, created_at

signals:
  id, strategy_version_id, strategy_run_id, market, symbol, signal_date,
  signal_type, direction, confidence, status, reason, expires_at, details JSON, created_at
```

第一版枚举/代码值：

```text
strategy_runs.run_type: manual
strategy_runs.status: running, completed, failed
signals.signal_type: strategy_signal
signals.direction: buy, sell
signals.status: active, expired, dismissed
```

策略参数第一版：

```json
{
  "lookback": 3,
  "threshold": "0.03",
  "expires_days": 5
}
```

## 任务 1：策略和信号存储模型

- [x] 写失败测试：`Strategy.code` 不能重复。
- [x] 写失败测试：同一策略下 `StrategyVersion.version` 不能重复。
- [x] 写失败测试：`FactorDefinition.code` 不能重复。
- [x] 写失败测试：同一策略版本、市场、证券、日期和 `signal_type` 只能有一条信号。
- [x] 创建 `Strategy`、`StrategyVersion`、`FactorDefinition`、`StrategyRun`、`Signal` 模型。
- [x] 在 `apps/api/app/models/__init__.py` 导出新模型。
- [x] 创建 Alembic 迁移 `20260515_0006_strategy_signals.py`。
- [x] 运行并确认迁移可回滚：

```bash
cd apps/api
uv run pytest tests/test_strategy_models.py -q
uv run alembic upgrade head
uv run alembic downgrade 20260515_0005
uv run alembic upgrade head
```

- [x] 提交：

```bash
git add apps/api/app/models/strategy.py apps/api/app/models/__init__.py apps/api/alembic/versions/20260515_0006_strategy_signals.py apps/api/tests/test_strategy_models.py
git commit -m "功能：增加策略和信号存储模型"
```

验证记录：

```text
uv run pytest tests/test_strategy_models.py -q：4 passed
uv run pytest -q：71 passed
uv run ruff check app/models/strategy.py app/models/__init__.py tests/test_strategy_models.py alembic/versions/20260515_0006_strategy_signals.py：通过
uv run mypy app：通过，45 个源文件
uv run alembic upgrade head：通过，0005 -> 0006
uv run alembic downgrade 20260515_0005：通过，0006 -> 0005
uv run alembic upgrade head：通过，0005 -> 0006
git diff --check：通过
提交：1020643 功能：增加策略和信号存储模型
```

## 任务 2：策略协议和两个内置策略

- [x] 创建 `apps/api/app/strategies/base.py`，包含：

```python
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Protocol

from app.models import DailyBarRecord


@dataclass(frozen=True)
class SignalCandidate:
    market: str
    symbol: str
    signal_date: date
    signal_type: str
    direction: str
    confidence: Decimal
    reason: str
    details: dict[str, object]


class StrategyEngine(Protocol):
    code: str

    def generate(
        self,
        *,
        bars: list[DailyBarRecord],
        parameters: dict[str, object],
    ) -> list[SignalCandidate]:
        ...
```

- [x] 写失败测试：`SimpleMomentumStrategy` 在最近收盘价较窗口首日上涨超过阈值时生成 `buy` 信号。
- [x] 写失败测试：`SimpleMomentumStrategy` 在下跌超过阈值时生成 `sell` 信号。
- [x] 写失败测试：`MeanReversionStrategy` 在最近收盘价低于均值阈值时生成 `buy` 信号。
- [x] 写失败测试：样本不足 `lookback` 时不生成信号。
- [x] 实现 `apps/api/app/strategies/momentum.py`。
- [x] 实现 `apps/api/app/strategies/mean_reversion.py`。
- [x] 运行：

```bash
cd apps/api
uv run pytest tests/test_strategy_engine.py -q
uv run ruff check app/strategies tests/test_strategy_engine.py
uv run mypy app
```

- [x] 提交：

```bash
git add apps/api/app/strategies apps/api/tests/test_strategy_engine.py
git commit -m "功能：增加内置策略引擎"
```

验证记录：

```text
uv run pytest tests/test_strategy_engine.py -q：4 passed
uv run pytest -q：75 passed
uv run ruff check app/strategies tests/test_strategy_engine.py：通过
uv run mypy app：通过，49 个源文件
git diff --check：通过
提交：e2e3bae 功能：增加内置策略引擎
```

## 任务 3：信号生成服务和 CLI

- [x] 写失败测试：默认策略种子会创建 `simple_momentum` 和 `mean_reversion` 两个策略及 `v1` 版本。
- [x] 写失败测试：固定 `daily_bars` 样本运行 `simple_momentum` 后创建 `StrategyRun` 和一条 `active` 信号。
- [x] 写失败测试：重复运行同一策略、同一证券和同一信号日期会更新信号，不重复插入。
- [x] 写失败测试：`expire_old_signals(db, as_of=...)` 会把过期 active 信号置为 `expired`。
- [x] 实现 `apps/api/app/services/strategy_signals.py`：

```text
seed_default_strategies(db)
list_daily_bars_for_strategy(db, market, symbol, limit)
run_strategy_version(db, strategy_code, version, market, symbols)
upsert_signal(db, run, version, candidate, expires_days)
expire_old_signals(db, as_of)
list_signals(db, filters)
list_strategies(db)
list_strategy_versions(db, strategy_id)
list_strategy_runs(db, filters)
```

- [x] 实现 CLI：

```bash
cd apps/api
uv run python -m app.cli.strategy_run --strategy simple_momentum --market CN --symbol 600000.SS
```

预期输出包含：

```text
strategy=simple_momentum
created_or_updated_signals=
status=completed
```

- [x] 运行：

```bash
cd apps/api
uv run pytest tests/test_strategy_signal_service.py -q
uv run python -m app.cli.strategy_run --strategy simple_momentum --market CN --symbol 600000.SS --database-url sqlite:///./dev.db
uv run ruff check app tests/test_strategy_signal_service.py
uv run mypy app
```

- [x] 提交：

```bash
git add apps/api/app/services/strategy_signals.py apps/api/app/cli/strategy_run.py apps/api/tests/test_strategy_signal_service.py
git commit -m "功能：支持策略信号生成"
```

验证记录：

```text
uv run pytest tests/test_strategy_signal_service.py -q：4 passed
uv run python -m app.cli.strategy_run --strategy simple_momentum --market CN --symbol 600000.SS --database-url sqlite:////private/tmp/wealth_quant_strategy_cli.db：输出包含 strategy=simple_momentum、created_or_updated_signals=0、status=completed
uv run pytest -q：79 passed
uv run ruff check app tests/test_strategy_signal_service.py：通过
uv run mypy app：通过，51 个源文件
git diff --check：通过
提交：240c946 功能：支持策略信号生成
```

## 任务 4：策略和信号只读 API

- [x] 写失败测试：未登录访问 `/api/v1/signals` 返回 401 或 403。
- [x] 写失败测试：`GET /api/v1/strategies` 返回策略和当前版本摘要。
- [x] 写失败测试：`GET /api/v1/strategies/{strategy_id}/versions` 返回版本参数快照。
- [x] 写失败测试：`GET /api/v1/signals` 支持 `market`、`symbol`、`status`、`direction`、`strategy_code`、`limit`、`offset`。
- [x] 写失败测试：`GET /api/v1/strategy-runs` 返回运行状态和消息。
- [x] 创建 `apps/api/app/schemas/strategy.py`。
- [x] 创建并注册 `apps/api/app/api/v1/strategies.py`。
- [x] 在 `docs/api.md` 记录：

```text
GET /api/v1/strategies
GET /api/v1/strategies/{strategy_id}/versions
GET /api/v1/signals
GET /api/v1/strategy-runs
```

- [x] 运行：

```bash
cd apps/api
uv run pytest tests/test_strategy_api.py -q
uv run pytest -q
uv run ruff check .
uv run mypy app
```

- [x] 提交：

```bash
git add apps/api/app/api/v1/strategies.py apps/api/app/schemas/strategy.py apps/api/app/main.py apps/api/tests/test_strategy_api.py docs/api.md
git commit -m "功能：开放策略和信号 API"
```

验证记录：

```text
uv run pytest tests/test_strategy_api.py -q：5 passed
uv run pytest -q：84 passed
uv run ruff check .：通过
uv run mypy app：通过，53 个源文件
git diff --check：通过
提交：a7a92c8 功能：开放策略和信号 API
```

## 任务 5：前端策略中心

- [x] 写失败测试：策略中心展示策略名称、代码、版本和启用状态。
- [x] 写失败测试：信号列表展示证券、方向、置信度、状态、理由和日期。
- [x] 写失败测试：用户可以按证券代码和信号状态筛选。
- [x] 写失败测试：API 返回空信号时展示“暂无策略信号。”。
- [x] 新增 `apps/web/src/types/strategy.ts`。
- [x] 在 `apps/web/src/lib/api-client.ts` 增加 `fetchStrategies`、`fetchStrategyVersions`、`fetchSignals`、`fetchStrategyRuns`。
- [x] 创建 `apps/web/src/features/strategy/strategy-center.tsx`。
- [x] 创建 `/strategies` 页面，并确认主导航“策略”入口指向该页。
- [x] 运行：

```bash
npm run test --workspace web -- src/features/strategy/strategy-center.test.tsx
npm run test --workspace web
npm run lint --workspace web
npm run typecheck --workspace web
npm run build --workspace web
```

- [x] 提交：

```bash
git add apps/web/src/types/strategy.ts apps/web/src/lib/api-client.ts apps/web/src/features/strategy/strategy-center.tsx apps/web/src/features/strategy/strategy-center.test.tsx apps/web/src/app/(main)/strategies/page.tsx apps/web/src/components/layout/main-shell.tsx
git commit -m "功能：增加策略中心页面"
```

验证记录：

```text
npm run test --workspace web -- src/features/strategy/strategy-center.test.tsx：4 passed
npm run test --workspace web：12 files passed，36 tests passed
npm run lint --workspace web：通过
npm run typecheck --workspace web：通过
npm run build --workspace web：通过，包含 /strategies
git diff --check：通过
本地 /strategies 路由冒烟：HTTP 200，HTML 包含 /_next/static/chunks/app/(main)/strategies/page.js
Browser/IAB 说明：当前会话未暴露 Browser 插件导航工具，已用 Next dev server + curl 冒烟替代。
提交：c95185e 功能：增加策略中心页面
```

## 任务 6：证券详情和驾驶舱接入信号摘要

- [x] 写失败测试：证券详情页调用 `fetchSignals({ market, symbol, limit: 5 })` 并展示最近策略信号。
- [x] 写失败测试：证券详情页信号为空时展示“暂无策略信号。”。
- [x] 写失败测试：驾驶舱展示最新策略信号块，包含方向、证券和理由。
- [x] 在 `InstrumentDetail` 增加“策略信号”区块，保持主数据、日 K 和新闻公告展示不回退。
- [x] 在 `FoundationDashboard` 增加最新信号块，并从会话上下文读取 access token。
- [x] 运行：

```bash
npm run test --workspace web -- src/features/market/instrument-detail.test.tsx
npm run test --workspace web -- src/features/dashboard/foundation-dashboard.test.tsx
npm run test --workspace web
npm run lint --workspace web
npm run typecheck --workspace web
npm run build --workspace web
git diff --check
```

- [x] 提交：

```bash
git add apps/web/src/features/market/instrument-detail.tsx apps/web/src/features/market/instrument-detail.test.tsx apps/web/src/features/dashboard/foundation-dashboard.tsx apps/web/src/features/dashboard/foundation-dashboard.test.tsx
git commit -m "功能：接入策略信号摘要"
```

验证记录：

```text
npm run test --workspace web -- src/features/market/instrument-detail.test.tsx：6 passed
npm run test --workspace web -- src/features/dashboard/foundation-dashboard.test.tsx：1 passed
npm run test --workspace web：13 files passed，39 tests passed
npm run lint --workspace web：通过
npm run typecheck --workspace web：通过
npm run build --workspace web：通过，包含 / 和 /instruments/[marketCode]/[symbol]
git diff --check：通过
提交：4fbd39d 功能：接入策略信号摘要
```

## 任务 7：文档和 M6 收口验证

- [x] 更新 `docs/testing.md`，加入 M6 后端、前端和迁移验证命令。
- [x] 更新 `docs/implementation_plan.md`，记录 M6 完成范围。
- [x] 更新 `docs/development_handoff.md`，记录当前分支、最近提交、M6 完成切片和下一步。
- [x] 运行完整验证：

```bash
cd apps/api
uv run pytest -q
uv run ruff check .
uv run mypy app
uv run alembic upgrade head
uv run alembic downgrade 20260515_0005
uv run alembic upgrade head
cd ../..
npm run test --workspace web
npm run lint --workspace web
npm run typecheck --workspace web
npm run build --workspace web
git diff --check
```

- [x] 补本地路由冒烟记录：

```bash
npm run dev --workspace web -- --port 3000
curl --noproxy '*' -I http://127.0.0.1:3000/strategies
```

预期：`/strategies` 返回 HTTP 200，HTML 包含 `(main)/strategies/page.js`。

- [x] 提交：

```bash
git add docs/testing.md docs/implementation_plan.md docs/development_handoff.md docs/superpowers/plans/2026-05-15-milestone-6-strategy-signals.md
git commit -m "文档：收口里程碑 6 策略和信号"
```

收口验证记录：

```text
uv run pytest -q：84 passed
uv run ruff check .：All checks passed
uv run mypy app：通过，53 个源文件
uv run alembic upgrade head：通过
uv run alembic downgrade 20260515_0005：通过，0006 -> 0005
uv run alembic upgrade head：通过，0005 -> 0006
npm run test --workspace web：13 files passed，39 tests passed
npm run lint --workspace web：通过
npm run typecheck --workspace web：通过
npm run build --workspace web：通过，包含 /strategies
git diff --check：通过
本地 /strategies 路由冒烟：HTTP 200，HTML 包含 /_next/static/chunks/app/(main)/strategies/page.js
提交：本节文档提交
```

## 执行顺序

1. 任务 1 建模和迁移。
2. 任务 2 策略协议和内置策略。
3. 任务 3 信号生成服务和 CLI。
4. 任务 4 认证后只读 API。
5. 任务 5 前端策略中心。
6. 任务 6 证券详情和驾驶舱信号摘要。
7. 任务 7 文档、冒烟和最终验证。

## 自检结果

- 规格覆盖：策略版本、参数快照、两个内置策略、信号解释、状态流转、API、策略中心、画像页和驾驶舱入口均有对应任务。
- 占位扫描：计划内没有未定义字段，命令、路径、模型字段和接口均已明确。
- 类型一致性：后端统一使用 `Strategy` / `StrategyVersion` / `StrategyRun` / `Signal`，前端统一使用 `StrategyRead`、`StrategyVersionRead`、`StrategyRunRead`、`SignalRead`。
