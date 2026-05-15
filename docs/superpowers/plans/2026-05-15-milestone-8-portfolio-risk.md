# 里程碑 8 组合和风控 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 建立组合、账户、持仓和风控检查闭环，让用户能查看组合状态并获得可审计的风控证据。

**Architecture:** M8 第一版只做本地持仓和规则检查，不生成订单草稿，也不接真实券商。组合模块用 PostgreSQL 保存账户、现金、持仓和现金流水，风控模块读取组合状态、市场规则和最新行情生成 `PASS` / `WARN` / `BLOCK` 结果，并把规则参数和证据快照持久化。后续 M9 订单草稿会复用 M8 风控检查结果，不在 M8 引入异步队列或券商连接。

**Tech Stack:** FastAPI、SQLAlchemy 2.x、Alembic、Pydantic、pytest、Ruff、mypy、Next.js、TypeScript、Vitest。

---

## 分支

当前开发分支：

```text
codex/milestone-8-portfolio-risk
```

## 文件结构

后端：

- Create: `apps/api/app/models/portfolio.py`，定义 `Portfolio`、`Account`、`Position`、`CashMovement`、`RiskRule`、`RiskCheckResult`。
- Modify: `apps/api/app/models/auth.py`，增加用户到组合的关系。
- Modify: `apps/api/app/models/__init__.py`，导出 M8 模型。
- Create: `apps/api/alembic/versions/20260515_0008_portfolio_risk.py`，创建组合和风控表。
- Create: `apps/api/app/services/portfolio.py`，封装组合查询、汇总、持仓暴露和现金流水。
- Create: `apps/api/app/risk/__init__.py`。
- Create: `apps/api/app/risk/base.py`，定义风控输入、结果和规则 dataclass。
- Create: `apps/api/app/risk/engine.py`，实现单票上限、现金检查、T+1、手数、数据新鲜度和最大回撤检查。
- Create: `apps/api/app/services/risk.py`，封装规则创建、规则查询、检查执行和结果持久化。
- Create: `apps/api/app/schemas/portfolio.py`，定义组合 API schema。
- Create: `apps/api/app/schemas/risk.py`，定义风控 API schema。
- Create: `apps/api/app/api/v1/portfolios.py`，提供认证后组合 API。
- Create: `apps/api/app/api/v1/risk.py`，提供认证后风控 API。
- Modify: `apps/api/app/main.py`，注册 portfolios 和 risk router。
- Create: `apps/api/tests/test_portfolio_models.py`。
- Create: `apps/api/tests/test_portfolio_service.py`。
- Create: `apps/api/tests/test_risk_engine.py`。
- Create: `apps/api/tests/test_portfolio_api.py`。
- Create: `apps/api/tests/test_risk_api.py`。

前端：

- Create: `apps/web/src/types/portfolio.ts`。
- Create: `apps/web/src/types/risk.ts`。
- Modify: `apps/web/src/lib/api-client.ts`，新增组合和风控 API client。
- Create: `apps/web/src/features/portfolio/portfolio-overview.tsx`。
- Create: `apps/web/src/features/portfolio/portfolio-overview.test.tsx`。
- Create: `apps/web/src/features/risk/risk-center.tsx`。
- Create: `apps/web/src/features/risk/risk-center.test.tsx`。
- Create: `apps/web/src/app/(main)/portfolio/page.tsx`。
- Create: `apps/web/src/app/(main)/risk/page.tsx`。
- Modify: `apps/web/src/components/layout/main-shell.tsx`，增加“组合”入口并接通已有“风控”入口。

文档：

- Modify: `docs/api.md`，记录 portfolios 和 risk API。
- Modify: `docs/testing.md`，记录 M8 验证命令。
- Modify: `docs/implementation_plan.md`，记录 M8 进度。
- Modify: `docs/development_handoff.md`，记录当前分支、最近提交、M8 进度和下一步。

## 数据契约

第一版模型字段：

```text
portfolios:
  id, user_id, name, description, base_currency, status, created_at, updated_at

accounts:
  id, portfolio_id, name, account_type, currency, cash_balance,
  available_cash, created_at, updated_at

positions:
  id, portfolio_id, account_id, market, symbol, quantity,
  available_quantity, average_cost, last_price, market_value,
  industry, updated_at, created_at

cash_movements:
  id, account_id, movement_date, amount, currency, movement_type,
  reference_type, reference_id, note, created_at

risk_rules:
  id, portfolio_id, rule_code, name, severity, status,
  parameters JSON, effective_from, effective_to, created_at, updated_at

risk_check_results:
  id, portfolio_id, risk_rule_id, check_type, status, severity,
  subject_type, subject_id, evidence JSON, message, checked_at, created_at
```

第一版枚举/代码值：

```text
portfolios.status: active, archived
accounts.account_type: cash, margin, simulated
cash_movements.movement_type: deposit, withdrawal, adjustment, trade
risk_rules.severity: info, warning, critical
risk_rules.status: active, disabled
risk_check_results.status: PASS, WARN, BLOCK
```

## 风控规则边界

M8 第一版规则：

- 单票仓位上限：持仓市值 / 组合总权益超过阈值时 `WARN` 或 `BLOCK`。
- 现金检查：交易意图所需现金超过可用现金时 `BLOCK`。
- T+1 检查：卖出数量超过 `available_quantity` 时 `BLOCK`。
- 手数检查：交易数量不能被 `Instrument.lot_size` 整除时 `BLOCK`。
- 数据新鲜度：最新日 K 日期早于要求日期时 `WARN` 或 `BLOCK`。
- 最大回撤：组合当前权益相对峰值超过阈值时 `BLOCK`。
- 每条结果必须保存参数、输入和计算过程证据。

## 任务 1：组合和风控存储模型

- [x] 写失败测试：同一用户下 `Portfolio.name` 不能重复。
- [x] 写失败测试：同一账户下 `Position.market + Position.symbol` 不能重复。
- [x] 写失败测试：同一组合下 `RiskRule.rule_code + effective_from` 不能重复。
- [x] 写失败测试：删除 `Portfolio` 会级联删除账户、持仓、风控规则和风控结果。
- [x] 创建 `Portfolio`、`Account`、`Position`、`CashMovement`、`RiskRule`、`RiskCheckResult` 模型。
- [x] 在 `apps/api/app/models/auth.py` 增加 `User.portfolios` 关系。
- [x] 在 `apps/api/app/models/__init__.py` 导出新模型。
- [x] 创建 Alembic 迁移 `20260515_0008_portfolio_risk.py`。
- [x] 运行并确认迁移可回滚：

```bash
cd apps/api
uv run pytest tests/test_portfolio_models.py -q
uv run alembic upgrade head
uv run alembic downgrade 20260515_0007
uv run alembic upgrade head
uv run ruff check app/models/portfolio.py app/models/auth.py app/models/__init__.py tests/test_portfolio_models.py alembic/versions/20260515_0008_portfolio_risk.py
uv run mypy app
```

验证记录：

```text
uv run pytest tests/test_portfolio_models.py -q -> 4 passed
uv run alembic upgrade head -> 20260515_0007 -> 20260515_0008
uv run alembic downgrade 20260515_0007 -> 20260515_0008 -> 20260515_0007
uv run alembic upgrade head -> 20260515_0007 -> 20260515_0008
uv run ruff check app/models/portfolio.py app/models/auth.py app/models/__init__.py tests/test_portfolio_models.py alembic/versions/20260515_0008_portfolio_risk.py -> passed
uv run mypy app -> passed
uv run pytest -q -> passed
```

- [x] 提交：

```bash
git add apps/api/app/models/portfolio.py apps/api/app/models/auth.py apps/api/app/models/__init__.py apps/api/alembic/versions/20260515_0008_portfolio_risk.py apps/api/tests/test_portfolio_models.py
git commit -m "功能：增加组合和风控存储模型"
```

## 任务 2：组合汇总服务

- [x] 写失败测试：组合汇总返回现金、持仓市值、总权益和持仓数量。
- [x] 写失败测试：按行业和市场计算暴露占比。
- [x] 写失败测试：现金流水会更新账户现金余额和可用现金。
- [x] 实现 `apps/api/app/services/portfolio.py`：

```text
create_portfolio(db, user_id, payload)
list_portfolios(db, user_id)
get_portfolio(db, user_id, portfolio_id)
summarize_portfolio(db, portfolio)
list_positions(db, portfolio)
record_cash_movement(db, account, payload)
```

- [x] 运行：

```bash
cd apps/api
uv run pytest tests/test_portfolio_service.py -q
uv run pytest -q
uv run ruff check app/services/portfolio.py tests/test_portfolio_service.py
uv run mypy app
```

验证记录：

```text
uv run pytest tests/test_portfolio_service.py -q -> 4 passed
uv run pytest -q -> passed
uv run ruff check app/services/portfolio.py tests/test_portfolio_service.py -> passed
uv run mypy app -> passed
```

- [x] 提交：

```bash
git add apps/api/app/services/portfolio.py apps/api/tests/test_portfolio_service.py
git commit -m "功能：支持组合汇总服务"
```

## 任务 3：风控规则引擎

- [x] 写失败测试：单票仓位超过上限返回 `BLOCK` 并记录权重证据。
- [x] 写失败测试：买入所需现金超过可用现金返回 `BLOCK`。
- [x] 写失败测试：卖出数量超过 T+1 可卖数量返回 `BLOCK`。
- [x] 写失败测试：交易数量不满足手数返回 `BLOCK`。
- [x] 写失败测试：行情数据日期过旧返回 `WARN` 或 `BLOCK`。
- [x] 实现 `apps/api/app/risk/base.py`。
- [x] 实现 `apps/api/app/risk/engine.py`。
- [x] 实现 `apps/api/app/services/risk.py` 持久化检查结果。
- [x] 运行：

```bash
cd apps/api
uv run pytest tests/test_risk_engine.py -q
uv run pytest -q
uv run ruff check app/risk app/services/risk.py tests/test_risk_engine.py
uv run mypy app
```

验证记录：

```text
uv run pytest tests/test_risk_engine.py -q -> 6 passed
uv run pytest -q -> passed
uv run ruff check app/risk app/services/risk.py tests/test_risk_engine.py -> passed
uv run mypy app -> passed
```

- [x] 提交：

```bash
git add apps/api/app/risk apps/api/app/services/risk.py apps/api/tests/test_risk_engine.py
git commit -m "功能：增加组合风控引擎"
```

## 任务 4：组合和风控 API

- [x] 写失败测试：未登录访问组合和风控 API 被拒绝。
- [x] 写失败测试：`GET /api/v1/portfolios` 返回当前用户组合列表。
- [x] 写失败测试：`GET /api/v1/portfolios/{portfolio_id}/summary` 返回组合汇总。
- [x] 写失败测试：`GET /api/v1/portfolios/{portfolio_id}/positions` 返回持仓列表。
- [x] 写失败测试：`POST /api/v1/risk/checks` 执行风控检查并保存结果。
- [x] 写失败测试：`GET /api/v1/risk/checks` 支持按 `portfolio_id` 和 `status` 查询。
- [x] 创建 `apps/api/app/schemas/portfolio.py` 和 `apps/api/app/schemas/risk.py`。
- [x] 创建并注册 `apps/api/app/api/v1/portfolios.py` 和 `apps/api/app/api/v1/risk.py`。
- [x] 更新 `docs/api.md`。
- [x] 运行：

```bash
cd apps/api
uv run pytest tests/test_portfolio_api.py tests/test_risk_api.py -q
uv run pytest -q
uv run ruff check .
uv run mypy app
```

验证记录：

```text
uv run pytest tests/test_portfolio_api.py tests/test_risk_api.py -q -> 7 passed
uv run pytest -q -> passed
uv run ruff check . -> passed
uv run mypy app -> passed
```

- [x] 提交：

```bash
git add apps/api/app/api/v1/portfolios.py apps/api/app/api/v1/risk.py apps/api/app/schemas/portfolio.py apps/api/app/schemas/risk.py apps/api/app/main.py apps/api/tests/test_portfolio_api.py apps/api/tests/test_risk_api.py docs/api.md
git commit -m "功能：开放组合和风控 API"
```

## 任务 5：前端组合和风控中心

- [x] 写失败测试：组合页展示现金、持仓市值、总权益和持仓列表。
- [x] 写失败测试：组合页展示市场和行业暴露。
- [x] 写失败测试：风控页展示最近检查结果、状态、严重程度和证据摘要。
- [x] 写失败测试：无风控结果时展示“暂无风控检查结果。”。
- [x] 新增 `apps/web/src/types/portfolio.ts` 和 `apps/web/src/types/risk.ts`。
- [x] 在 `apps/web/src/lib/api-client.ts` 增加组合和风控 client。
- [x] 创建 `apps/web/src/features/portfolio/portfolio-overview.tsx` 和 `/portfolio` 页面。
- [x] 创建 `apps/web/src/features/risk/risk-center.tsx` 和 `/risk` 页面。
- [x] 运行：

```bash
npm run test --workspace web -- src/features/portfolio/portfolio-overview.test.tsx src/features/risk/risk-center.test.tsx
npm run test --workspace web
npm run lint --workspace web
npm run typecheck --workspace web
npm run build --workspace web
```

验证记录：

```text
npm run test --workspace web -- src/features/portfolio/portfolio-overview.test.tsx src/features/risk/risk-center.test.tsx -> 4 passed
npm run test --workspace web -> 47 passed
npm run lint --workspace web -> passed
npm run typecheck --workspace web -> passed
npm run build --workspace web -> passed，包含 /portfolio 和 /risk
```

- [x] 提交：

```bash
git add apps/web/src/types/portfolio.ts apps/web/src/types/risk.ts apps/web/src/lib/api-client.ts apps/web/src/features/portfolio apps/web/src/features/risk apps/web/src/app/(main)/portfolio apps/web/src/app/(main)/risk apps/web/src/components/layout/main-shell.tsx
git commit -m "功能：增加组合和风控中心页面"
```

## 任务 6：文档和 M8 收口验证

- [x] 更新 `docs/testing.md`，加入 M8 后端、前端和迁移验证命令。
- [x] 更新 `docs/implementation_plan.md`，记录 M8 完成范围。
- [x] 更新 `docs/development_handoff.md`，记录当前分支、最近提交、M8 完成切片和下一步。
- [x] 运行完整验证：

```bash
cd apps/api
uv run pytest -q
uv run ruff check .
uv run mypy app
uv run alembic upgrade head
uv run alembic downgrade 20260515_0007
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
uv run alembic downgrade 20260515_0007 -> 20260515_0008 -> 20260515_0007
uv run alembic upgrade head -> 20260515_0007 -> 20260515_0008
npm run test --workspace web -> 47 passed
npm run lint --workspace web -> passed
npm run typecheck --workspace web -> passed
npm run build --workspace web -> passed，包含 /portfolio 和 /risk
git diff --check -> passed
```

- [x] 补本地路由冒烟记录：

```bash
npm run dev --workspace web -- --port 3000
curl --noproxy '*' -I http://127.0.0.1:3000/portfolio
curl --noproxy '*' -I http://127.0.0.1:3000/risk
```

预期：`/portfolio` 和 `/risk` 返回 HTTP 200。

验证记录：

```text
npm run dev --workspace web -- --port 3000 -> Ready in 1581ms
curl --noproxy '*' -I http://127.0.0.1:3000/portfolio -> HTTP/1.1 200 OK
curl --noproxy '*' -I http://127.0.0.1:3000/risk -> HTTP/1.1 200 OK
dev server 已停止，端口 3000 无监听进程
```

- [x] 提交：

```bash
git add docs/testing.md docs/implementation_plan.md docs/development_handoff.md docs/superpowers/plans/2026-05-15-milestone-8-portfolio-risk.md
git commit -m "文档：收口里程碑 8 组合和风控"
```

## 执行顺序

1. 任务 1 组合和风控存储模型。
2. 任务 2 组合汇总服务。
3. 任务 3 风控规则引擎。
4. 任务 4 认证后组合和风控 API。
5. 任务 5 前端组合和风控中心。
6. 任务 6 文档、冒烟和最终验证。

## 自检结果

- 规格覆盖：组合、账户、持仓、现金流水、风控规则、风控结果、单票上限、现金、T+1、手数、数据新鲜度、API 和前端页面均有对应任务。
- 占位扫描：计划内没有未定义文件，命令、路径、模型字段和接口均已明确。
- 类型一致性：后端统一使用 `Portfolio` / `Account` / `Position` / `CashMovement` / `RiskRule` / `RiskCheckResult`，前端统一使用 `PortfolioRead`、`PortfolioSummaryRead`、`PositionRead`、`RiskCheckResultRead`。
