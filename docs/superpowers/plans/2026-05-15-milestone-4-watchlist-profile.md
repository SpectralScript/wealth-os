# 里程碑 4 自选股和股票画像实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 建立认证用户的自选股跟踪闭环，并提供最小股票画像聚合入口。

**Architecture:** M4 先使用 PostgreSQL 保存自选股列表和条目，所有 API 都通过 `get_current_user` 鉴权并按 `user_id` 隔离。股票画像第一版复用 M2 证券主数据和 M3 日 K 样本，缺少行情时返回可展示空态，复杂信号、新闻和财务估值留给后续 milestone。

**Tech Stack:** FastAPI、SQLAlchemy 2.x、Alembic、Pydantic、pytest、Next.js、TypeScript、Vitest。

---

## 分支

当前开发分支：

```text
codex/milestone-4-watchlist-profile
```

## 文件结构

后端：

- 待创建：`apps/api/app/models/watchlist.py`，定义 `Watchlist` 和 `WatchlistItem`。
- 待修改：`apps/api/app/models/__init__.py`，导出 M4 模型。
- 待创建：`apps/api/alembic/versions/20260515_0004_watchlists.py`。
- 待创建：`apps/api/app/schemas/watchlist.py`，定义请求和响应 schema。
- 待创建：`apps/api/app/services/watchlist.py`，封装当前用户下的列表、添加、删除和画像查询。
- 待创建：`apps/api/app/api/v1/watchlists.py`，提供认证 API。
- 待修改：`apps/api/app/main.py`，注册 watchlists router 和 OpenAPI tag。
- 待创建：`apps/api/tests/test_watchlist_models.py`。
- 待创建：`apps/api/tests/test_watchlist_api.py`。

前端：

- 已创建：`apps/web/src/types/watchlist.ts`。
- 已修改：`apps/web/src/lib/api-client.ts`。
- 已创建：`apps/web/src/features/watchlist/watchlist-overview.tsx`。
- 已创建：`apps/web/src/features/watchlist/watchlist-overview.test.tsx`。
- 已创建：`apps/web/src/app/(main)/watchlists/page.tsx`。
- 已修改：`apps/web/src/components/layout/main-shell.tsx`。

文档：

- 已修改：`docs/api.md`。
- 已修改：`docs/testing.md`。
- 已修改：`docs/development_handoff.md`。

## 任务 1：自选股存储模型

- [x] 写失败测试：同一用户下 `Watchlist.name` 不能重复，不同用户可使用相同名称。
- [x] 写失败测试：同一列表内同一 `market` / `symbol` 不能重复。
- [x] 创建 `Watchlist` 和 `WatchlistItem` 模型。
- [x] 导出模型到 `apps/api/app/models/__init__.py`。
- [x] 创建 Alembic 迁移 `20260515_0004_watchlists.py`。
- [x] 运行：

```bash
cd apps/api
uv run pytest tests/test_watchlist_models.py -q
uv run alembic upgrade head
uv run alembic downgrade 20260515_0003
uv run alembic upgrade head
```

- [x] 提交：

```bash
git commit -m "feat: add watchlist storage models"
```

## 任务 2：自选股服务与认证 API

- [x] 写失败测试：未登录访问 `/api/v1/watchlists` 返回 403 或 401。
- [x] 写失败测试：创建列表后只在当前用户下可见。
- [x] 写失败测试：向列表添加同一证券第二次返回冲突。
- [x] 写失败测试：删除条目后列表响应不再包含该证券。
- [x] 创建 `apps/api/app/services/watchlist.py`。
- [x] 创建 `apps/api/app/schemas/watchlist.py`。
- [x] 创建并注册 `apps/api/app/api/v1/watchlists.py`。
- [x] 运行：

```bash
cd apps/api
uv run pytest tests/test_watchlist_api.py -q
uv run ruff check app tests/test_watchlist_api.py
uv run mypy app
```

- [x] 提交：

```bash
git commit -m "feat: expose watchlist APIs"
```

## 任务 3：股票画像最小聚合

- [x] 写失败测试：`GET /api/v1/instruments/{market}/{symbol}/profile` 返回证券主数据和最近日 K。
- [x] 写失败测试：没有日 K 时 `daily_bars` 为空数组且响应仍为 200。
- [x] 在服务层组合 `Instrument` 和 `DailyBarRecord` 查询。
- [x] 注册画像 API，保持 OpenAPI summary / description 为英文。
- [x] 运行：

```bash
cd apps/api
uv run pytest tests/test_watchlist_api.py tests/test_market_data_api.py -q
uv run ruff check app tests
uv run mypy app
```

- [x] 提交：

```bash
git commit -m "feat: add instrument profile API"
```

## 任务 4：前端自选股最小页面

- [x] 写失败测试：页面展示自选股列表空态、列表项和画像入口。
- [x] 增加 watchlist API client 和类型。
- [x] 创建 `/watchlists` 页面。
- [x] 在主导航增加“自选股”入口。
- [x] 运行：

```bash
npm run test --workspace web -- src/features/watchlist
npm run lint --workspace web
npm run typecheck --workspace web
npm run build --workspace web
```

- [x] 提交：

```bash
git commit -m "feat: add watchlist page"
```

## 任务 5：文档和收口验证

- [x] 更新 `docs/api.md`，记录 watchlists 和 profile 端点。
- [x] 更新 `docs/testing.md`，记录 M4 测试命令。
- [x] 更新 `docs/development_handoff.md`，记录 M4 当前状态和下一步。
- [x] 运行：

```bash
cd apps/api
uv run pytest -q
uv run ruff check .
uv run mypy app
uv run alembic upgrade head
uv run alembic downgrade 20260515_0003
uv run alembic upgrade head
cd ../..
npm run test --workspace web
npm run lint --workspace web
npm run typecheck --workspace web
npm run build --workspace web
git diff --check
```

- [x] 提交：

```bash
git commit -m "docs: update watchlist milestone handoff"
```

2026-05-15 收口验证已通过：

```text
uv run pytest -q：55 passed
uv run ruff check .：All checks passed
uv run mypy app：39 source files clean
uv run alembic upgrade head / downgrade 20260515_0003 / upgrade head：通过
npm run test --workspace web：20 passed
npm run lint --workspace web：通过
npm run typecheck --workspace web：通过
npm run build --workspace web：通过，包含 /watchlists
git diff --check：通过
```

浏览器冒烟：

```text
已启动本地 Next.js dev server 验证服务可运行。
未完成 Playwright 页面冒烟，因为当前 node_modules 未安装 playwright / @playwright/test。
未临时安装新依赖。
```
