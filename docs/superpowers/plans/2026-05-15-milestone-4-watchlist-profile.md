# 里程碑 4 自选股和股票画像实施计划

> **给 agentic worker 的要求：** 实施本计划时必须使用 `superpowers:subagent-driven-development`（推荐）或 `superpowers:executing-plans`，并按 checkbox 步骤逐项推进。

**目标：** 建立认证用户的自选股跟踪闭环，并提供最小股票画像聚合入口。

**架构：** M4 先使用 PostgreSQL 保存自选股列表和条目，所有 API 都通过 `get_current_user` 鉴权并按 `user_id` 隔离。股票画像第一版复用 M2 证券主数据和 M3 日 K 样本，缺少行情时返回可展示空态，复杂信号、新闻和财务估值留给后续 milestone。

**技术栈：** FastAPI、SQLAlchemy 2.x、Alembic、Pydantic、pytest、Next.js、TypeScript、Vitest。

---

## 分支

当前开发分支：

```text
codex/milestone-4-watchlist-profile
```

## 文件结构

后端：

- 已创建：`apps/api/app/models/watchlist.py`，定义 `Watchlist` 和 `WatchlistItem`。
- 已修改：`apps/api/app/models/__init__.py`，导出 M4 模型。
- 已创建：`apps/api/alembic/versions/20260515_0004_watchlists.py`。
- 已创建：`apps/api/app/schemas/watchlist.py`，定义请求和响应 schema。
- 已创建：`apps/api/app/services/watchlist.py`，封装当前用户下的列表、添加、编辑、删除和画像查询。
- 已创建：`apps/api/app/api/v1/watchlists.py`，提供认证 API。
- 已修改：`apps/api/app/main.py`，注册 watchlists router 和 OpenAPI tag。
- 已创建：`apps/api/tests/test_watchlist_models.py`。
- 已创建：`apps/api/tests/test_watchlist_api.py`。

前端：

- 已创建：`apps/web/src/types/watchlist.ts`。
- 已修改：`apps/web/src/lib/api-client.ts`，包含自选股列表查询、创建、添加条目和删除条目 client。
- 已修改：`apps/web/src/lib/api-client.ts`，包含自选股条目编辑 client。
- 已修改：`apps/web/src/lib/api-client.ts`，包含证券画像 profile client。
- 已创建：`apps/web/src/features/watchlist/watchlist-overview.tsx`，并已增强为支持创建列表、添加标的、编辑标的和移除标的。
- 已创建：`apps/web/src/features/watchlist/watchlist-overview.test.tsx`，覆盖列表展示、空态、创建、添加、编辑和移除交互。
- 已修改：`apps/web/src/features/market/instrument-detail.tsx`，证券详情页接入 profile API 并展示最近日 K。
- 已创建：`apps/web/src/features/market/instrument-detail.test.tsx`，覆盖有日 K 和无日 K 空态。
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
git commit -m "功能：增加自选股存储模型"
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
git commit -m "功能：开放自选股 API"
```

## 任务 3：股票画像最小聚合

- [x] 写失败测试：`GET /api/v1/instruments/{market}/{symbol}/profile` 返回证券主数据和最近日 K。
- [x] 写失败测试：没有日 K 时 `daily_bars` 为空数组且响应仍为 200。
- [x] 在服务层组合 `Instrument` 和 `DailyBarRecord` 查询。
- [x] 注册画像 API，并使用中文 OpenAPI summary / description。
- [x] 运行：

```bash
cd apps/api
uv run pytest tests/test_watchlist_api.py tests/test_market_data_api.py -q
uv run ruff check app tests
uv run mypy app
```

- [x] 提交：

```bash
git commit -m "功能：增加证券画像 API"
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
git commit -m "功能：增加自选股页面"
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
git commit -m "文档：收口里程碑 4 自选股"
```

2026-05-15 收口验证已通过：

```text
uv run pytest -q：55 passed
uv run ruff check .：全部检查通过
uv run mypy app：39 个源文件检查通过
uv run alembic upgrade head / downgrade 20260515_0003 / upgrade head：通过
npm run test --workspace web：20 passed
npm run lint --workspace web：通过
npm run typecheck --workspace web：通过
npm run build --workspace web：通过，包含 /watchlists
git diff --check：通过
```

## 任务 6：前端自选股增删交互增强

- [x] 写失败测试：用户可以在 `/watchlists` 创建新的自选股列表。
- [x] 写失败测试：用户可以向已有自选股列表添加标的、备注、优先级、目标价和止损价。
- [x] 写失败测试：用户可以从自选股列表移除已有标的。
- [x] 增加 `createWatchlist`、`addWatchlistItem` 和 `deleteWatchlistItem` 前端 API client。
- [x] 在 `WatchlistOverview` 增加创建列表表单、添加标的表单和条目移除按钮。
- [x] 请求成功后更新本地页面状态，失败时展示中文错误。
- [x] 运行：

```bash
npm run test --workspace web -- src/features/watchlist/watchlist-overview.test.tsx
npm run test --workspace web
npm run lint --workspace web
npm run typecheck --workspace web
npm run build --workspace web
git diff --check
```

2026-05-15 切片验证已通过：

```text
npm run test --workspace web -- src/features/watchlist/watchlist-overview.test.tsx：5 passed
npm run test --workspace web：23 passed
npm run lint --workspace web：通过
npm run typecheck --workspace web：通过
npm run build --workspace web：通过，包含 /watchlists
git diff --check：通过
```

本地页面冒烟：

```text
Next.js dev server 已在 http://localhost:3000 启动。
GET /watchlists 返回 HTTP 200，页面 HTML 包含 (main)/watchlists/page.js。
受保护路由服务端首屏显示“正在恢复安全会话...”，后续交互依赖浏览器会话状态。
本轮 Browser Node REPL 控制工具不可用，未执行点击级截图冒烟。
```

## 任务 7：证券详情页接入画像日 K

- [x] 写失败测试：证券详情页调用 `fetchInstrumentProfile` 并展示最近日 K。
- [x] 写失败测试：profile 返回空 `daily_bars` 时展示“暂无日 K 数据。”。
- [x] 新增 `InstrumentProfileRead` 前端类型。
- [x] 增加 `fetchInstrumentProfile` API client。
- [x] 将 `InstrumentDetail` 数据源从证券详情 API 切换到 profile API。
- [x] 在证券详情页展示最近日 K 行情区。
- [x] 运行：

```bash
npm run test --workspace web -- src/features/market/instrument-detail.test.tsx
npm run test --workspace web
npm run lint --workspace web
npm run typecheck --workspace web
npm run build --workspace web
git diff --check
```

2026-05-15 切片验证已通过：

```text
npm run test --workspace web -- src/features/market/instrument-detail.test.tsx：2 passed
npm run test --workspace web：25 passed
npm run lint --workspace web：通过
npm run typecheck --workspace web：通过
npm run build --workspace web：通过，包含 /instruments/[marketCode]/[symbol]
git diff --check：通过
```

## 任务 8：自选股条目编辑

- [x] 写失败测试：`PATCH /api/v1/watchlists/{watchlist_id}/items/{item_id}` 可以更新备注、优先级、目标价和止损价。
- [x] 写失败测试：其他用户不能编辑不属于自己的自选股条目。
- [x] 增加 `WatchlistItemUpdate` 后端 schema。
- [x] 增加自选股条目查询和更新服务。
- [x] 注册 PATCH 自选股条目 API。
- [x] 写失败测试：前端可以打开编辑态、保存条目并更新本地展示。
- [x] 增加 `updateWatchlistItem` 前端 API client。
- [x] 在 `WatchlistOverview` 增加条目编辑态和保存/取消操作。
- [x] 运行：

```bash
cd apps/api
uv run pytest tests/test_watchlist_api.py -q
uv run pytest -q
uv run ruff check .
uv run mypy app
cd ../..
npm run test --workspace web -- src/features/watchlist/watchlist-overview.test.tsx
npm run test --workspace web
npm run lint --workspace web
npm run typecheck --workspace web
npm run build --workspace web
git diff --check
```

2026-05-15 切片验证已通过：

```text
uv run pytest tests/test_watchlist_api.py -q：6 passed
uv run pytest -q：57 passed
uv run ruff check .：全部检查通过
uv run mypy app：39 个源文件检查通过
npm run test --workspace web -- src/features/watchlist/watchlist-overview.test.tsx：6 passed
npm run test --workspace web：26 passed
npm run lint --workspace web：通过
npm run typecheck --workspace web：通过
npm run build --workspace web：通过，包含 /watchlists
git diff --check：通过
```

## 任务 9：移动端画像页冒烟记录

- [x] 尝试使用 Browser 插件做移动端点击级冒烟。
- [x] 确认当前会话没有可用的 Browser Node REPL 控制工具，无法执行截图级移动端交互。
- [x] 启动本地 Next.js dev server。
- [x] 使用 iPhone Safari User-Agent 请求 `/instruments/CN/600000.SS`。
- [x] 确认响应 HTTP 200，HTML 包含 `(main)/instruments/[marketCode]/[symbol]/page.js` 页面 bundle 和 `viewport width=device-width`。
- [x] 停止本地 dev server。

2026-05-15 移动端路由冒烟记录：

```text
GET /instruments/CN/600000.SS，iPhone Safari User-Agent：HTTP 200
HTML 包含移动 viewport meta：width=device-width, initial-scale=1
HTML 加载证券详情页面 bundle：app/(main)/instruments/[marketCode]/[symbol]/page.js
受保护路由服务端首屏显示“正在恢复安全会话...”，后续画像内容依赖登录会话和 API。
当前会话 Browser Node REPL 控制工具不可用，未执行移动端截图级点击冒烟。
```

## M4 最终收口验证

2026-05-15 最终收口验证已通过：

```text
uv run pytest -q：57 passed
uv run ruff check .：全部检查通过
uv run mypy app：39 个源文件检查通过
uv run alembic upgrade head / downgrade 20260515_0003 / upgrade head：通过
npm run test --workspace web：26 passed
npm run lint --workspace web：通过
npm run typecheck --workspace web：通过
npm run build --workspace web：通过，包含 /watchlists 和 /instruments/[marketCode]/[symbol]
git diff --check：通过
```
