# 开发交接状态

更新时间：2026-05-15

## 新会话启动指令

新会话开始后，建议先执行：

```bash
git status --short
git branch --show-current
git log --oneline -8
```

然后阅读本文件，以及：

```text
docs/technical_design.md
docs/implementation_plan.md
docs/superpowers/plans/2026-05-14-milestone-2-market-master-data.md
docs/superpowers/plans/2026-05-14-milestone-2-csv-import.md
docs/superpowers/plans/2026-05-15-milestone-3-market-quotes.md
docs/superpowers/plans/2026-05-15-milestone-4-watchlist-profile.md
docs/market_master_csv.md
```

## 当前 Git 状态

当前开发分支：

```text
codex/milestone-4-watchlist-profile
```

本地分支命名已统一为 `codex/...`：

```text
codex/milestone-0-foundation
codex/milestone-1-auth-layout
codex/milestone-2-market-data
codex/milestone-3-market-quotes
codex/milestone-4-watchlist-profile
main
```

分支约定：

```text
每个新 milestone 开始前创建对应分支。
命名格式：codex/milestone-N-<topic>
示例：codex/milestone-3-market-quotes
同一 milestone 的连续切片优先在该 milestone 分支内小步提交。
```

最近提交：

```text
83a4164 docs: close milestone 4 watchlists
f42068d feat: add watchlist page
6f2dac0 feat: add instrument profile API
a681d68 feat: expose watchlist APIs
bd8c537 feat: add watchlist storage models
87ad2ca docs: plan milestone 4 watchlists
```

本轮开始时工作区确认是干净状态：

```text
git status --short
# 无输出
```

## 已完成内容

M0 已完成：

```text
monorepo 基础结构
Next.js 前端基础
FastAPI 后端基础
Docker Compose 开发环境
PostgreSQL / Redis 基础服务配置
健康检查
基础测试与 CI 结构
```

M1 已完成：

```text
注册、登录、退出登录
JWT access token
refresh token 会话轮换
受保护路由强制跳转
设备/会话管理 UI
前端会话状态管理
审计日志基础
桌面端/移动端基础布局
```

M2 第二切片已完成：

```text
市场主数据模型
Alembic migration
市场、交易所、证券、交易日历、交易时段、市场规则基础表结构
市场规则支持 rule_code、effective_from、effective_to、rules JSON
后端模型测试
市场规则按交易日期选择服务
交易日历开闭市服务
市场、日历、交易时段、规则、证券列表、证券详情只读 API
证券列表 API 支持 limit / offset 分页和 sort 排序
证券列表 API 返回 total / has_next / limit / offset 分页元数据
交易日历 API 支持 month=YYYY-MM 按月份查询
规则 API 支持 rule_code / exchange 过滤
非生产环境 A 股和港股参考数据种子端点
认证后市场主数据页面
认证后证券列表和证券详情页面
认证后证券列表支持分页、排序、总数展示和 URL 筛选状态保持
认证后市场页面支持交易日历月份查看和规则筛选查看
幂等 CSV 导入服务
CSV 导入 CLI：python -m app.cli.market_import --input-dir <dir>
CSV 导入 CLI 支持 --dry-run 试运行，不提交数据库事务
CSV 导入错误会包含文件名、CSV 行号和英文字段名
示例 CSV fixture：apps/api/tests/fixtures/market_master_csv
CSV 格式文档：docs/market_master_csv.md
```

M3 第一切片已收口：

```text
DataProvider 协议
DailyBar dataclass
CSV 日 K provider
日 K CSV fixture：apps/api/tests/fixtures/daily_bars_csv/daily_bars.csv
data_providers / ingestion_jobs / daily_bars / data_quality_results PostgreSQL 开发 fallback 模型
Alembic migration：20260515_0003_market_quotes.py
market_data_import service：创建 IngestionJob、幂等 upsert DailyBarRecord、写入 OHLC 和缺失交易日质量结果
CSV 日 K 导入 CLI：python -m app.cli.market_data_import --input-file <csv>
行情只读 API：/api/v1/market-data/daily-bars
采集任务 API：/api/v1/market-data/ingestion-jobs
数据质量 API：/api/v1/market-data/quality-results
认证后行情数据页面：/market-data
前端行情页面展示采集任务、日 K 样本和质量结果
M3 实施计划：docs/superpowers/plans/2026-05-15-milestone-3-market-quotes.md
```

M4 已启动：

```text
自选股和股票画像分支：codex/milestone-4-watchlist-profile
M4 实施计划：docs/superpowers/plans/2026-05-15-milestone-4-watchlist-profile.md
第一切片已完成：watchlists / watchlist_items 模型、迁移和基础约束测试
Alembic migration：20260515_0004_watchlists.py
第二切片已完成：认证后自选股列表 API、条目添加 API、条目删除 API
第三切片已完成：股票画像最小聚合 API：/api/v1/instruments/{market_code}/{symbol}/profile
第四切片已完成：认证后自选股页面：/watchlists
前端自选股页面展示列表、条目、价格阈值和画像入口
M4 收口验证已完成，详见 M4 实施计划的收口验证记录
```

## 中文化边界约定

文档：

```text
项目文档统一使用中文。
未来新增 docs/ 内容也默认使用中文。
```

前端：

```text
前端界面、按钮、导航、错误提示、会话管理、驾驶舱文案使用中文。
```

后端与 API：

```text
内部/开发者契约保持英文：
- 路径
- 字段名
- enum/code 值
- OpenAPI title、tags、summary、description
- schema 字段说明
- 服务名
- action code
- 内部角色 name

前端可直接展示的字段使用中文：
- message
- status_text
- display_name
- role_names
```

示例：

```json
{
  "status": "OK",
  "status_text": "正常",
  "roles": ["admin"],
  "role_names": ["管理员"]
}
```

## 最近一次完整验证

最近一次 M4 自选股和股票画像收口验证已通过：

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

测试规模：

```text
API pytest：55 passed
市场主数据 pytest：22 passed
M3 DataProvider pytest：2 passed
M3 market data import pytest：6 passed
M3 market data API pytest：3 passed
M3 targeted pytest：11 passed
M4 watchlist model pytest：2 passed
M4 watchlist API pytest：4 passed
M4 instrument profile pytest：2 passed
M4 watchlist frontend vitest：2 passed
Web vitest：20 passed
```

浏览器冒烟：本轮曾启动 Next.js dev server，服务可运行；由于当前 `node_modules` 未安装 `playwright` / `@playwright/test`，未执行页面级 Playwright 冒烟，也未临时安装新依赖。

## 下一步建议

M4 自选股和股票画像已完成最小闭环。

优先顺序：

1. M4 可选增强

```text
补新增/删除自选股的前端交互表单，或为 /instruments 详情页接入 profile API 的最近日 K。
```

2. 下一里程碑

```text
如果暂不增强 M4，可进入 M6 策略和信号。
```

3. 测试重点

```text
同一用户下自选股列表名称唯一
同一自选股列表内同一 market / symbol 不能重复
自选股 API 必须鉴权并按当前用户隔离
股票画像缺少行情时返回可展示空态，而不是 500
前端展示字段保持中文
```

## 注意事项

```text
不要把市场规则写死在策略逻辑里。
不要把 DataProvider 调用写进策略里。
不要把开发者契约字段改成中文。
不要让前端直接展示英文错误 detail。
不要在脏工作区上继续大改；先确认 git status。
```
