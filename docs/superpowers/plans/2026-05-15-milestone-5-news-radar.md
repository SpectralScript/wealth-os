# 里程碑 5 新闻公告雷达 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 建立认证用户可查看的新闻公告导入、去重、证券关联和雷达展示闭环。

**Architecture:** M5 第一版使用 PostgreSQL 存储新闻来源、原文档、文章、证券关联和事件标签，导入先支持 CSV / 手工 provider，按 URL、内容 hash 和来源原文 ID 幂等去重。API 只做认证后的只读查询，复杂 NLP 抽取、外部数据源定时采集和 MinIO 二进制归档在完成最小闭环后再扩展。

**Tech Stack:** FastAPI、SQLAlchemy 2.x、Alembic、Pydantic、pytest、Next.js、TypeScript、Vitest。

---

## 分支

当前开发分支：

```text
codex/milestone-5-news-radar
```

## 文件结构

后端：

- Create: `apps/api/app/models/news.py`，定义 `NewsSource`、`SourceDocument`、`NewsArticle`、`NewsInstrumentLink`。
- Modify: `apps/api/app/models/__init__.py`，导出新闻公告模型。
- Create: `apps/api/alembic/versions/20260515_0005_news_radar.py`，创建新闻公告表、唯一约束和查询索引。
- Create: `apps/api/app/schemas/news.py`，定义导入、列表和详情响应 schema。
- Create: `apps/api/app/services/news.py`，封装 CSV 导入、去重、证券关联和查询。
- Create: `apps/api/app/api/v1/news.py`，提供认证后只读 API。
- Modify: `apps/api/app/main.py`，注册 news router 和 OpenAPI tag。
- Create: `apps/api/app/cli/news_import.py`，提供 CSV 导入命令。
- Create: `apps/api/tests/fixtures/news_csv/news.csv`，提供固定新闻公告样本。
- Create: `apps/api/tests/test_news_models.py`。
- Create: `apps/api/tests/test_news_import.py`。
- Create: `apps/api/tests/test_news_api.py`。

前端：

- Create: `apps/web/src/types/news.ts`，定义新闻公告前端类型。
- Modify: `apps/web/src/lib/api-client.ts`，增加新闻公告 API client。
- Create: `apps/web/src/features/news/news-radar.tsx`，实现新闻公告雷达页。
- Create: `apps/web/src/features/news/news-radar.test.tsx`，覆盖列表、筛选、空态和错误态。
- Create: `apps/web/src/app/(main)/news/page.tsx`。
- Modify: `apps/web/src/components/layout/main-shell.tsx`，增加“新闻”导航入口。
- Modify: `apps/web/src/features/market/instrument-detail.tsx`，在证券详情页展示关联新闻摘要。
- Modify: `apps/web/src/features/market/instrument-detail.test.tsx`，覆盖画像页新闻摘要空态和有数据态。

文档：

- Modify: `docs/api.md`，记录 news API。
- Modify: `docs/testing.md`，记录 M5 验证命令。
- Modify: `docs/development_handoff.md`，持续更新 M5 进度和 Git 状态。

## 任务 1：新闻公告存储模型

- [x] 写失败测试：同一来源下 `external_id` 不能重复。
- [x] 写失败测试：同一来源下 `canonical_url` 不能重复，但 URL 为空时允许按 `content_hash` 去重。
- [x] 写失败测试：同一文章不能重复关联同一 `market` / `symbol`。
- [x] 创建 `NewsSource`、`SourceDocument`、`NewsArticle`、`NewsInstrumentLink` 模型。
- [x] 创建 Alembic 迁移 `20260515_0005_news_radar.py`。
- [x] 运行并确认迁移可回滚：

```bash
cd apps/api
uv run pytest tests/test_news_models.py -q
uv run alembic upgrade head
uv run alembic downgrade 20260515_0004
uv run alembic upgrade head
```

- [x] 提交：

```bash
git add apps/api/app/models/news.py apps/api/app/models/__init__.py apps/api/alembic/versions/20260515_0005_news_radar.py apps/api/tests/test_news_models.py
git commit -m "功能：增加新闻公告存储模型"
```

## 任务 2：CSV 导入和去重服务

- [x] 创建 fixture `apps/api/tests/fixtures/news_csv/news.csv`，字段固定为 `source_code,external_id,title,summary,published_at,canonical_url,content_hash,market,symbol,event_type,importance,document_url`。
- [x] 写失败测试：首次导入返回 `created=2, updated=0, skipped=0`。
- [x] 写失败测试：重复导入同一 CSV 返回 `created=0, updated=2, skipped=0`。
- [x] 写失败测试：同一文章的证券关联重复出现时只保留一条关联。
- [x] 实现 `apps/api/app/services/news.py`，提供 `import_news_csv(session, input_file)`。
- [x] 实现 `apps/api/app/cli/news_import.py`：

```bash
cd apps/api
uv run python -m app.cli.news_import --input-file tests/fixtures/news_csv/news.csv
```

预期输出包含：

```text
created=2 updated=0 skipped=0
```

- [x] 运行：

```bash
cd apps/api
uv run pytest tests/test_news_import.py -q
uv run ruff check app tests/test_news_import.py
uv run mypy app
```

- [x] 提交：

```bash
git add apps/api/app/services/news.py apps/api/app/cli/news_import.py apps/api/tests/test_news_import.py apps/api/tests/fixtures/news_csv/news.csv
git commit -m "功能：支持新闻公告 CSV 导入"
```

## 任务 3：新闻公告只读 API

- [x] 写失败测试：未登录访问 `/api/v1/news/articles` 返回 403 或 401。
- [x] 写失败测试：列表 API 支持 `market`、`symbol`、`event_type`、`importance_min`、`limit`、`offset`。
- [x] 写失败测试：详情 API 返回文章、来源、原文档和证券关联。
- [x] 创建 `apps/api/app/schemas/news.py`。
- [x] 创建并注册 `apps/api/app/api/v1/news.py`。
- [x] 在 `docs/api.md` 记录：

```text
GET /api/v1/news/articles
GET /api/v1/news/articles/{article_id}
```

- [x] 运行：

```bash
cd apps/api
uv run pytest tests/test_news_api.py -q
uv run pytest -q
uv run ruff check .
uv run mypy app
```

- [x] 提交：

```bash
git add apps/api/app/api/v1/news.py apps/api/app/schemas/news.py apps/api/app/main.py apps/api/tests/test_news_api.py docs/api.md
git commit -m "功能：开放新闻公告 API"
```

## 任务 4：前端新闻公告雷达页

- [x] 写失败测试：`NewsRadar` 展示新闻标题、来源、证券代码、事件类型、重要性和发布时间。
- [x] 写失败测试：用户可以按证券代码和事件类型筛选。
- [x] 写失败测试：API 返回空列表时展示“暂无新闻公告。”。
- [x] 新增 `apps/web/src/types/news.ts`。
- [x] 在 `apps/web/src/lib/api-client.ts` 增加 `fetchNewsArticles`。
- [x] 创建 `/news` 页面，并在主导航增加“新闻”入口。
- [x] 运行：

```bash
npm run test --workspace web -- src/features/news/news-radar.test.tsx
npm run test --workspace web
npm run lint --workspace web
npm run typecheck --workspace web
npm run build --workspace web
```

- [x] 提交：

```bash
git add apps/web/src/types/news.ts apps/web/src/lib/api-client.ts apps/web/src/features/news/news-radar.tsx apps/web/src/features/news/news-radar.test.tsx apps/web/src/app/(main)/news/page.tsx apps/web/src/components/layout/main-shell.tsx
git commit -m "功能：增加新闻公告雷达页"
```

## 任务 5：证券详情页接入新闻摘要

- [x] 写失败测试：证券详情页调用 `fetchNewsArticles({ market, symbol, limit: 5 })` 并展示关联新闻摘要。
- [x] 写失败测试：关联新闻为空时展示“暂无关联新闻公告。”。
- [x] 在 `InstrumentDetail` 增加新闻公告区块，保持现有主数据和日 K 展示不回退。
- [x] 运行：

```bash
npm run test --workspace web -- src/features/market/instrument-detail.test.tsx
npm run test --workspace web
npm run lint --workspace web
npm run typecheck --workspace web
npm run build --workspace web
git diff --check
```

- [x] 提交：

```bash
git add apps/web/src/features/market/instrument-detail.tsx apps/web/src/features/market/instrument-detail.test.tsx apps/web/src/lib/api-client.ts
git commit -m "功能：证券画像接入新闻摘要"
```

## 任务 6：文档和 M5 收口验证

- [x] 更新 `docs/testing.md`，加入 M5 后端、前端和迁移验证命令。
- [x] 更新 `docs/development_handoff.md`，记录当前分支、最近提交、M5 完成切片和下一步。
- [x] 运行完整验证：

```bash
cd apps/api
uv run pytest -q
uv run ruff check .
uv run mypy app
uv run alembic upgrade head
uv run alembic downgrade 20260515_0004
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
curl --noproxy '*' -I http://127.0.0.1:3000/news
```

预期：`/news` 返回 HTTP 200，HTML 包含 `(main)/news/page.js`。

- [x] 提交：

```bash
git add docs/testing.md docs/development_handoff.md docs/superpowers/plans/2026-05-15-milestone-5-news-radar.md
git commit -m "文档：收口里程碑 5 新闻公告雷达"
```

## 执行顺序

1. 任务 1 建模和迁移。
2. 任务 2 导入和去重服务。
3. 任务 3 认证后只读 API。
4. 任务 4 前端新闻公告雷达页。
5. 任务 5 证券详情页新闻摘要。
6. 任务 6 文档、冒烟和最终验证。

## 自检结果

- 规格覆盖：导入、归档字段、去重、证券映射、重要性、事件类型、雷达页、画像页新闻摘要和验证均有对应任务。
- 占位扫描：计划内没有待补字段，所有命令和路径均已明确。
- 类型一致性：后端使用 `NewsArticle` / `NewsInstrumentLink`，前端统一使用 `NewsArticleRead` 语义的 `NewsArticle` 类型。

## 收口验证记录

执行时间：2026-05-15

后端：

```text
uv run pytest -q：67 passed
uv run ruff check .：All checks passed
uv run mypy app：Success: no issues found in 44 source files
uv run alembic upgrade head：通过
uv run alembic downgrade 20260515_0004：通过
uv run alembic upgrade head：通过
```

前端：

```text
npm run test --workspace web：11 files passed，32 tests passed
npm run lint --workspace web：通过
npm run typecheck --workspace web：通过
npm run build --workspace web：通过，包含 /news 路由
git diff --check：通过
```

本地路由冒烟：

```text
npm run dev --workspace web -- --port 3000：Ready in 1545ms
curl --noproxy '*' -I http://127.0.0.1:3000/news：HTTP/1.1 200 OK
HTML 包含：/_next/static/chunks/app/(main)/news/page.js
```
