# 里程碑 11 复盘和收益归因 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 建立单笔、每日、周期复盘和收益归因闭环，让交易记录能沉淀为可查询、可对账的月度分析报告。

**Architecture:** M11 延续现有 FastAPI + SQLAlchemy + Alembic + Next.js 分层，先建立复盘和绩效归因存储模型，再实现可审计服务、认证 API 和前端复盘中心。收益归因第一版从已持久化组合、订单、成交和日 K 中计算日度绩效，再聚合到月报，复杂多因子归因先保留扩展字段。

**Tech Stack:** FastAPI、SQLAlchemy 2.x、Alembic、PostgreSQL、pytest、Ruff、mypy、Next.js App Router、TypeScript、Vitest。

---

## 当前发布状态

```text
起始分支：main
当前开发分支：codex/milestone-11-review-attribution
M10 合并提交：dafc9a8 合并：里程碑 10 生产部署
本地版本标记：v0.11.0 指向包含 M10 合并状态与版本映射规则的最新本地提交
远端：origin git@github.com:SpectralScript/wealth-quant.git
推送状态：main 本地领先 origin/main；本计划不自动推送 main 或标签
未跟踪文件：.vscode/
```

## 文件结构

存储模型：

- Create: `apps/api/app/models/review.py`，定义 `DailyReview`、`WeeklyReview`、`MonthlyReview`、`TradeReview`、`MistakeReview`、`DrawdownReview`、`PerformanceDaily`。
- Modify: `apps/api/app/models/__init__.py`，导出 M11 模型。
- Modify: `apps/api/app/models/auth.py`，给 `User` 增加复盘关系。
- Modify: `apps/api/app/models/portfolio.py`，给 `Portfolio` 增加复盘和绩效关系。
- Modify: `apps/api/app/models/order.py`，给 `Trade` 增加单笔复盘关系。
- Create: `apps/api/alembic/versions/20260517_0011_review_attribution.py`，创建 M11 表。
- Test: `apps/api/tests/test_review_models.py`，覆盖唯一约束、关联和级联删除。

服务和 API：

- Create: `apps/api/app/services/reviews.py`，封装复盘创建、更新、绩效计算和月报聚合。
- Create: `apps/api/app/schemas/review.py`，定义复盘和绩效请求/响应 schema。
- Create: `apps/api/app/api/v1/reviews.py`，开放认证后复盘 API。
- Modify: `apps/api/app/main.py`，注册 reviews router。
- Test: `apps/api/tests/test_review_service.py`。
- Test: `apps/api/tests/test_review_api.py`。

前端：

- Create: `apps/web/src/types/review.ts`。
- Modify: `apps/web/src/lib/api-client.ts`，增加 reviews client。
- Create: `apps/web/src/features/review/review-center.tsx`。
- Create: `apps/web/src/features/review/review-center.test.tsx`。
- Create: `apps/web/src/app/(main)/reviews/page.tsx`。
- Create: `apps/web/src/app/(main)/performance/page.tsx`。
- Modify: `apps/web/src/components/layout/main-shell.tsx`，增加“复盘”和“归因”入口。

文档：

- Modify: `docs/api.md`，记录复盘 API。
- Modify: `docs/testing.md`，记录 M11 验证命令。
- Modify: `docs/implementation_plan.md`，同步 M11 状态。
- Modify: `docs/development_handoff.md`，持续更新分支、提交、验证和下一步。

## 任务 0：分支和计划基线

- [x] 从 `main` 创建 `codex/milestone-11-review-attribution`。
- [x] 新增本计划文档。
- [x] 更新 `docs/implementation_plan.md` 的 M11 状态为进行中。
- [x] 更新 `docs/development_handoff.md` 当前分支和下一步。

验证：

```bash
git status --short --branch
```

Expected:

```text
## codex/milestone-11-review-attribution
?? .vscode/
```

## 任务 1：复盘和归因存储模型

**目标：** 建立 M11 后续 API 和归因计算依赖的数据库事实表。

**Files:**

- Create: `apps/api/tests/test_review_models.py`
- Create: `apps/api/app/models/review.py`
- Modify: `apps/api/app/models/__init__.py`
- Modify: `apps/api/app/models/auth.py`
- Modify: `apps/api/app/models/portfolio.py`
- Modify: `apps/api/app/models/order.py`
- Create: `apps/api/alembic/versions/20260517_0011_review_attribution.py`

- [x] 写失败测试：每日复盘同一用户、组合和日期唯一。

Run:

```bash
cd apps/api
uv run pytest tests/test_review_models.py::test_daily_review_is_unique_by_user_portfolio_and_review_date -q
```

Expected:

```text
FAIL，模型尚未定义或唯一约束尚未实现
```

- [x] 实现 `DailyReview` 最小模型和导出。
- [x] 运行同一个测试，确认通过。
- [x] 写失败测试：单笔复盘一笔成交只能关联一条复盘。
- [x] 实现 `TradeReview`、`MistakeReview` 和 `Trade` 关系。
- [x] 写失败测试：月度绩效同一组合、月份和归因类型唯一。
- [x] 实现 `PerformanceDaily`、`WeeklyReview`、`MonthlyReview`、`DrawdownReview` 和组合/用户关系。
- [x] 写失败测试：删除组合会级联删除复盘、回撤和日度绩效；删除成交会级联删除单笔复盘和错误复盘。
- [x] 创建 Alembic 迁移 `20260517_0011_review_attribution.py`，`down_revision` 指向 `20260517_0009`。
- [x] 运行任务级验证。

Run:

```bash
cd apps/api
uv run pytest tests/test_review_models.py -q
uv run ruff check app/models/review.py app/models/auth.py app/models/portfolio.py app/models/order.py app/models/__init__.py tests/test_review_models.py alembic/versions/20260517_0011_review_attribution.py
uv run mypy app
uv run alembic upgrade head
uv run alembic downgrade 20260517_0009
uv run alembic upgrade head
```

Expected:

```text
所有命令 exit 0
```

## 任务 2：复盘模板和 CRUD 服务

**目标：** 让后端可以创建和更新每日、单笔和错误复盘，并写入审计日志。

**Files:**

- Create: `apps/api/app/services/reviews.py`
- Create: `apps/api/tests/test_review_service.py`
- Modify: `apps/api/app/models/review.py`

- [x] 写失败测试：每日复盘创建时生成默认模板字段。
- [x] 实现每日复盘 upsert 服务。
- [x] 写失败测试：单笔复盘必须归属当前用户的成交。
- [x] 实现单笔复盘创建和更新服务。
- [x] 写失败测试：复盘创建和更新写 `AuditLog`。
- [x] 实现审计日志写入。
- [x] 运行任务级验证。

## 任务 3：收益归因计算和月报聚合

**目标：** 生成可对账的日度绩效、月度绩效摘要和归因贡献。

**Files:**

- Modify: `apps/api/app/services/reviews.py`
- Create: `apps/api/tests/test_performance_attribution_service.py`

- [x] 写失败测试：日度收益率等于当日总权益变动除以前一日总权益。
- [x] 实现日度绩效计算。
- [x] 写失败测试：交易盈亏、费用和现金流归因合计可对账。
- [x] 实现第一版归因字段写入 `PerformanceDaily.attribution`。
- [x] 写失败测试：月报聚合包含收益率、盈亏、费用和错误分类计数。
- [x] 实现月报聚合服务。
- [x] 运行任务级验证。

## 任务 4：认证后复盘 API

**目标：** 通过 API 暴露每日复盘、单笔复盘、错误复盘、绩效和月报。

**Files:**

- Create: `apps/api/app/schemas/review.py`
- Create: `apps/api/app/api/v1/reviews.py`
- Modify: `apps/api/app/main.py`
- Create: `apps/api/tests/test_review_api.py`
- Modify: `docs/api.md`

- [x] 写失败测试：未认证访问复盘 API 被拒绝。
- [x] 实现 router 注册和依赖。
- [x] 写失败测试：当前用户可以创建、更新并查询每日复盘。
- [x] 实现每日复盘 API。
- [x] 写失败测试：当前用户可以创建单笔复盘并按成交查询。
- [x] 实现单笔复盘 API。
- [x] 写失败测试：绩效 API 支持 portfolio_id 和日期范围筛选。
- [x] 实现绩效查询 API。
- [x] 更新 API 文档。
- [x] 运行任务级验证。

## 任务 5：前端复盘和归因页面

**目标：** 认证后用户可以在界面完成每日复盘、查看单笔复盘入口和收益归因摘要。

**Files:**

- Create: `apps/web/src/types/review.ts`
- Modify: `apps/web/src/lib/api-client.ts`
- Create: `apps/web/src/features/review/review-center.tsx`
- Create: `apps/web/src/features/review/review-center.test.tsx`
- Create: `apps/web/src/app/(main)/reviews/page.tsx`
- Create: `apps/web/src/app/(main)/performance/page.tsx`
- Modify: `apps/web/src/components/layout/main-shell.tsx`

- [x] 写失败测试：复盘页加载每日复盘列表和空态。
- [x] 实现复盘页面数据加载和空态。
- [x] 写失败测试：每日复盘表单可以提交重点、纪律评分和下一步。
- [x] 实现每日复盘表单。
- [x] 写失败测试：归因页展示日度收益、归因摘要和月报入口。
- [x] 实现归因页面。
- [x] 收口前补充单笔复盘入口：按成交 ID 创建单笔复盘、展示最近单笔复盘，并补充前端测试。
- [x] 运行 Web 验证并本地冒烟 `/reviews` 和 `/performance`。

## 任务 6：M11 收口

- [x] 全量后端验证：`uv run pytest -q`、`uv run ruff check .`、`uv run mypy app`、Alembic 回滚/升级。
- [x] 全量前端验证：`npm run test --workspace web`、`npm run lint --workspace web`、`npm run typecheck --workspace web`、`npm run build --workspace web`。
- [x] 更新 `docs/testing.md`、`docs/implementation_plan.md` 和 `docs/development_handoff.md`。
- [x] 本地路由冒烟并记录结果。
- [x] 小步提交收口。

收口验证记录：

```text
API pytest：通过。
API ruff：All checks passed。
API mypy：87 个源文件检查通过。
Alembic 0011 -> 0009 -> 0011：通过。
Web Vitest：19 个测试文件、58 个测试通过。
Web lint：通过。
Web typecheck：通过。
Web build：通过，路由列表包含 /reviews 和 /performance。
本地 /reviews：HTTP 200。
本地 /performance：HTTP 200。
dev server 已停止，端口 3000 无监听进程。
git diff --check：通过。
```

## 自检记录

- Spec coverage：计划覆盖复盘存储、复盘模板、收益归因、月报、认证 API、前端复盘页和归因页。
- Placeholder scan：未保留 TBD/TODO/implement later。
- Type consistency：模型名、文件路径和迁移版本按现有项目命名规则对齐。
