# 开发交接状态

更新时间：2026-05-17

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
docs/superpowers/plans/2026-05-15-milestone-5-news-radar.md
docs/superpowers/plans/2026-05-15-milestone-6-strategy-signals.md
docs/superpowers/plans/2026-05-15-milestone-7-backtesting.md
docs/superpowers/plans/2026-05-15-milestone-8-portfolio-risk.md
docs/superpowers/plans/2026-05-17-milestone-9-orders-simulation.md
docs/superpowers/plans/2026-05-17-milestone-10-production-deploy.md
docs/superpowers/plans/2026-05-17-milestone-11-review-attribution.md
docs/superpowers/plans/2026-05-17-milestone-11-review-polish.md
docs/market_master_csv.md
```

## 当前 Git 状态

当前分支：

```text
main
```

本地分支命名已统一为 `codex/...`：

```text
codex/milestone-0-foundation
codex/milestone-1-auth-layout
codex/milestone-2-market-data
codex/milestone-3-market-quotes
codex/milestone-4-watchlist-profile
codex/milestone-5-news-radar
codex/milestone-6-strategy-signals
codex/milestone-7-backtesting
codex/milestone-8-portfolio-risk
codex/milestone-9-orders-simulation
codex/milestone-10-production-deploy
codex/milestone-11-review-attribution
codex/milestone-11-review-polish
main
```

分支约定：

```text
每个新 milestone 开始前创建对应分支。
命名格式：codex/milestone-N-<topic>
示例：codex/milestone-3-market-quotes
同一 milestone 的连续切片优先在该 milestone 分支内小步提交。
```

最近提交参考：

```text
e505a33 文档：记录 M12 本地合并
f5610a4 合并：里程碑 12 券商适配
01dc55e 文档：记录 M12 收口验证
84877f5 文档：记录 M12 前置页面提交
1e15de4 功能：增加券商状态前置页面
```

当前工作区状态：

```text
git status --short --branch
## main...origin/main
?? .vscode/
```

发布状态：

```text
main 状态：本次交接文档保存后应与 origin/main 对齐；精确提交以 `git log --oneline -8` 为准
M11 polish 功能状态提交：e2e571b 文档：记录 M11 polish 合并状态
M12 发布状态提交：本发布记录提交，精确提交以 `git log --oneline -1` 为准
远端版本标记：v0.10.0 指向 d83b720
远端版本标记：v0.11.0 指向 4907026
远端版本标记：v0.12.0 指向 tag object 99469a2，peeled commit 为 2da698e
远端版本标记：v0.13.0 对应 M12 小资金实盘准备发布点，指向本发布记录提交
注意：v0.12.0 仍指向 2da698e，不包含后续 M11 polish 合并；polish 可作为后续 patch 基线处理
版本映射规则：M0 -> v0.1.0，因此 M12 -> v0.13.0；不要移动既有 v0.12.0
远端：origin git@github.com:SpectralScript/wealth-quant.git
推送状态：main、v0.10.0、v0.11.0、v0.12.0、v0.13.0 已推送；未创建 PR，未移动 v0.12.0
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

M4 已最终收口：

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
M4 可选增强第一切片已完成：自选股页面支持创建列表、添加标的和移除标的
前端自选股增删交互测试已补充，详见 M4 实施计划任务 6
M4 可选增强第二切片已完成：证券详情页接入 profile API 并展示最近日 K
前端证券详情画像日 K 测试已补充，详见 M4 实施计划任务 7
M4 可选增强第三切片已完成：自选股条目支持编辑备注、优先级、目标价和止损价
后端 PATCH API 和前端编辑交互测试已补充，详见 M4 实施计划任务 8
M4 移动端画像页路由冒烟记录已补充，详见 M4 实施计划任务 9
M4 最终收口验证已通过，可创建 M5 分支进入新闻公告雷达
```

M5 已完成：

```text
新闻公告雷达分支：codex/milestone-5-news-radar
已合入 main：eb4ccf3 合并：里程碑 5 新闻公告雷达
版本标记：v0.6.0
M5 实施计划：docs/superpowers/plans/2026-05-15-milestone-5-news-radar.md
第一切片已完成：新闻公告存储模型、迁移和唯一约束测试
第二切片已完成：CSV 新闻公告导入、重复导入更新和重复证券关联去重
第三切片已完成：认证后新闻公告只读 API：/api/v1/news/articles 和 /api/v1/news/articles/{article_id}
第四切片已完成：认证后新闻公告雷达页：/news
第五切片已完成：证券详情页展示关联新闻公告摘要
第六切片已完成：文档、完整验证、本地 /news 路由冒烟和 M5 收口记录
Alembic migration：20260515_0005_news_radar.py
CSV 导入 CLI：python -m app.cli.news_import --input-file <csv>
新闻公告 API：/api/v1/news/articles
新闻公告详情 API：/api/v1/news/articles/{article_id}
认证后新闻公告页面：/news
证券详情页已接入关联新闻公告摘要
```

M6 已完成收口：

```text
策略和信号分支：codex/milestone-6-strategy-signals
已合入 main：0320047 合并：里程碑 6 策略和信号
版本标记：v0.7.0
M6 实施计划：docs/superpowers/plans/2026-05-15-milestone-6-strategy-signals.md
第一切片已完成：策略、策略版本、因子定义、策略运行和信号存储模型
Alembic migration：20260515_0006_strategy_signals.py
已验证唯一约束：Strategy.code、同一策略下 StrategyVersion.version、FactorDefinition.code、同一策略版本/市场/证券/日期/signal_type 的 Signal
功能提交：1020643 功能：增加策略和信号存储模型
第二切片已完成：策略协议和 simple_momentum / mean_reversion 两个内置策略
功能提交：e2e3bae 功能：增加内置策略引擎
第三切片已完成：信号生成服务和 CLI
CLI：python -m app.cli.strategy_run --strategy simple_momentum --market CN --symbol 600000.SS
已验证：默认策略种子、固定 daily_bars 样本生成 active 信号、重复运行 upsert、过期信号置为 expired
功能提交：240c946 功能：支持策略信号生成
第四切片已完成：认证后策略和信号只读 API
API：GET /api/v1/strategies、GET /api/v1/strategies/{strategy_id}/versions、GET /api/v1/signals、GET /api/v1/strategy-runs
功能提交：a7a92c8 功能：开放策略和信号 API
第五切片已完成：前端策略中心页面 /strategies
前端策略中心支持：策略卡片、当前版本参数、信号列表、证券代码筛选、状态筛选、最近运行和空态
功能提交：c95185e 功能：增加策略中心页面
第六切片已完成：证券详情和驾驶舱接入信号摘要
证券详情页支持：按当前市场和证券代码查询最近 5 条策略信号，展示策略代码、方向、状态、理由、日期和空态
基础驾驶舱支持：登录后通过会话 token 拉取最新 active 信号，展示方向、证券、日期和理由；未登录时显示登录提示
功能提交：4fbd39d 功能：接入策略信号摘要
第七切片已完成：M6 文档收口、完整后端/前端验证和本地 /strategies 路由冒烟
收口验证：API 84 tests passed、Ruff 通过、mypy 通过、Alembic 0006 -> 0005 -> 0006 通过、Web 39 tests passed、lint/typecheck/build 通过、/strategies HTTP 200
最小闭环顺序已完成：模型迁移 -> 策略协议和内置策略 -> 信号生成服务和 CLI -> 认证后只读 API -> 前端策略中心 -> 证券详情和驾驶舱信号摘要 -> 文档和收口验证
```

M7 已完成收口：

```text
回测系统分支：codex/milestone-7-backtesting
已合入 main：f647a00 合并：里程碑 7 回测系统
版本标记：v0.8.0
M7 实施计划：docs/superpowers/plans/2026-05-15-milestone-7-backtesting.md
目标：基于已导入日 K、市场规则和 M6 策略版本生成可复现回测运行、权益曲线、交易明细和指标报告
第一版范围：确定性撮合、费用模型、滑点模型、A 股 T+1、涨跌停、手数、认证后回测 API、前端回测中心
第一切片已完成：回测存储模型、唯一约束测试和 Alembic 迁移
Alembic migration：20260515_0007_backtesting.py
已验证：同一 BacktestRun 的权益日期唯一、BacktestReport.backtest_run_id 唯一、删除 BacktestRun 级联删除权益点/交易/报告
回滚验证：Alembic 0007 -> 0006 -> 0007 通过
第二切片已完成：确定性回测引擎
回测引擎模块：apps/api/app/backtesting
已验证：下一交易日开盘撮合、佣金和滑点、按 lot_size 整手买入、A 股 T+1、涨跌停跳过、按收盘价生成权益曲线
第三切片已完成：回测服务和 CLI
回测服务：apps/api/app/services/backtests.py
CLI：python -m app.cli.backtest_run --strategy simple_momentum --market CN --symbol 600000.SS --start 2026-05-11 --end 2026-05-15 --initial-cash 100000
已验证：completed 回测持久化权益曲线/交易/报告、无信号生成 trade_count=0 报告、失败保存 failed 状态和错误消息、CLI 固定样本回测输出 status=completed 和 trade_count
第四切片已完成：认证后回测 API
API：POST /api/v1/backtests、GET /api/v1/backtests、GET /api/v1/backtests/{backtest_id}、GET /api/v1/backtests/{backtest_id}/equity、GET /api/v1/backtests/{backtest_id}/trades、GET /api/v1/backtests/{backtest_id}/report
已验证：未登录拒绝、创建回测、按 strategy_code/status/limit/offset 查询列表、详情配置快照和报告摘要、权益曲线、交易明细
第五切片已完成：前端回测中心页面 /backtests
前端回测中心支持：回测创建表单、历史回测列表、指标摘要、权益曲线样本、交易明细和空态
已验证：Web 43 tests passed、lint/typecheck/build 通过、/backtests HTTP 200
第六切片已完成：M7 文档收口、完整后端/前端验证和本地 /backtests 路由冒烟
收口验证：API pytest 通过、Ruff 通过、mypy 通过、Alembic 0007 -> 0006 -> 0007 通过、Web 43 tests passed、lint/typecheck/build 通过、/backtests HTTP 200
最小闭环顺序已完成：模型迁移 -> 确定性回测引擎 -> 回测服务和 CLI -> 认证后 API -> 前端回测中心 -> 文档和收口验证
```

M8 已完成收口：

```text
组合和风控分支：codex/milestone-8-portfolio-risk
已合入 main：f33b208 合并：里程碑 8 组合和风控
版本标记：v0.9.0
M8 实施计划：docs/superpowers/plans/2026-05-15-milestone-8-portfolio-risk.md
目标：建模组合、账户、持仓、现金流水、风控规则和风控结果，提供组合汇总与可审计风控检查
第一版范围：组合/账户/持仓/现金存储、组合汇总、单票上限、现金检查、T+1、手数、数据新鲜度、认证后组合和风控 API、前端组合和风控中心
第一切片已完成：组合和风控存储模型、唯一约束测试和 Alembic 迁移
Alembic migration：20260515_0008_portfolio_risk.py
已验证：同一用户组合名称唯一、同一账户持仓市场/代码唯一、同一组合规则代码/生效日唯一、删除 Portfolio 级联删除账户/持仓/现金流水/风控规则/风控结果
回滚验证：Alembic 0008 -> 0007 -> 0008 通过
第二切片已完成：组合汇总服务
组合汇总服务：apps/api/app/services/portfolio.py
已验证：现金余额、可用现金、持仓市值、总权益、持仓数量、市场/行业暴露占比、现金流水更新账户余额
第三切片已完成：风控规则引擎
风控模块：apps/api/app/risk
风控服务：apps/api/app/services/risk.py
已验证：单票仓位超过上限 BLOCK、买入现金不足 BLOCK、卖出数量超过 T+1 可卖数量 BLOCK、数量不满足手数 BLOCK、行情数据过期 WARN、风控证据持久化
第四切片已完成：认证后组合和风控 API
API：GET /api/v1/portfolios、GET /api/v1/portfolios/{portfolio_id}/summary、GET /api/v1/portfolios/{portfolio_id}/positions、POST /api/v1/risk/checks、GET /api/v1/risk/checks
已验证：未登录拒绝、当前用户组合列表、组合汇总、持仓列表、cash_check 执行并保存 BLOCK 结果、按 portfolio_id/status 查询风控结果
第五切片已完成：前端组合和风控中心页面 /portfolio 和 /risk
前端组合页支持：组合列表首项加载、现金余额、可用现金、持仓市值、总权益、持仓列表、市场暴露和行业暴露
前端风控页支持：最近检查结果、PASS/WARN/BLOCK 中文状态、严重程度、消息、主体和证据摘要、空态
已验证：Web 47 tests passed、lint/typecheck/build 通过、build 路由列表包含 /portfolio 和 /risk
第六切片已完成：M8 文档收口、完整后端/前端验证和本地 /portfolio /risk 路由冒烟
收口验证：API pytest 通过、Ruff 通过、mypy 通过、Alembic 0008 -> 0007 -> 0008 通过、Web 47 tests passed、lint/typecheck/build 通过、/portfolio HTTP 200、/risk HTTP 200
最小闭环顺序已完成：模型迁移 -> 组合汇总服务 -> 风控规则引擎 -> 认证后 API -> 前端组合和风控中心 -> 文档和收口验证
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
内部/开发者契约中会被代码或外部工具依赖的标识保持英文：
- 路径
- 字段名
- enum/code 值
- 服务名
- action code
- 内部角色 name

开发文档和说明性记录统一使用中文：
- 注释和 docstring
- OpenAPI title、tags、summary、description
- schema 字段说明
- CLI help
- 示例 commit message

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

2026-05-17 M9 订单草稿和模拟交易第一切片已运行：

```bash
cd apps/api
uv run pytest tests/test_order_models.py tests/test_order_state_machine.py -q
uv run pytest -q
uv run ruff check app/models/order.py app/models/auth.py app/models/portfolio.py app/models/__init__.py app/orders tests/test_order_models.py tests/test_order_state_machine.py alembic/versions/20260517_0009_orders_simulation.py
uv run mypy app
uv run alembic upgrade head
uv run alembic downgrade 20260515_0008
uv run alembic upgrade head
uv run pytest -q
uv run ruff check .
uv run mypy app
cd ../..
git diff --check
```

结果：

```text
订单模型和状态机 pytest：7 passed
API pytest：通过
API ruff：All checks passed
API mypy：76 个源文件检查通过
Alembic 0009 -> 0008 -> 0009：通过
```

当前尚未运行 Web 验证，因为 M9 第一切片只改动后端模型、状态机、迁移和文档。

2026-05-17 M9 订单草稿服务和风控门禁切片已运行：

```bash
cd apps/api
uv run pytest tests/test_order_service.py -q
uv run pytest -q
uv run ruff check app/services/orders.py tests/test_order_service.py
uv run mypy app
```

结果：

```text
订单服务 pytest：5 passed
API pytest：通过
API ruff：All checks passed
API mypy：77 个源文件检查通过
```

2026-05-17 M9 模拟券商和成交入账切片已运行：

```bash
cd apps/api
uv run pytest tests/test_order_service.py -q
uv run pytest -q
uv run ruff check app/orders app/services/orders.py tests/test_order_service.py
uv run mypy app
```

结果：

```text
订单服务 pytest：9 passed
API pytest：通过
API ruff：All checks passed
API mypy：79 个源文件检查通过
```

2026-05-17 M9 认证后订单 API 切片已运行：

```bash
cd apps/api
uv run pytest tests/test_order_api.py -q
uv run pytest -q
uv run ruff check app/api/v1/orders.py app/schemas/order.py tests/test_order_api.py
uv run mypy app
```

结果：

```text
订单 API pytest：7 passed
API pytest：通过
API ruff：All checks passed
API mypy：81 个源文件检查通过
```

2026-05-17 M9 前端订单中心切片已运行：

```bash
npm run test --workspace web -- src/features/orders/order-center.test.tsx
npm run test --workspace web
npm run lint --workspace web
npm run typecheck --workspace web
npm run build --workspace web
```

结果：

```text
order-center.test.tsx：3 passed
strategy-center.test.tsx + order-center.test.tsx：8 passed
Web Vitest：51 passed
Web lint：通过
Web typecheck：通过
Web build：通过，路由列表包含 /orders
本地 /orders：HTTP 200
dev server 已停止，端口 3000 无监听进程
```

浏览器说明：

```text
本轮尝试加载 Browser 能力未发现可用的本地浏览器控制工具；已使用 Next.js dev server + curl 完成本地 /orders 路由冒烟。
```

最近一次 M7 回测系统收口验证已通过：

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

测试规模：

```text
API pytest：通过
Web Vitest：43 passed
API ruff：All checks passed
API mypy：Success
Web lint / typecheck / build：通过，build 路由列表包含 /backtests
Alembic 0007 -> 0006 -> 0007：通过
git diff --check：通过
```

本地 `/backtests` 路由冒烟：

```text
npm run dev --workspace web -- --port 3000：Ready
curl --noproxy '*' -I http://127.0.0.1:3000/backtests：HTTP/1.1 200 OK
dev server 已停止，端口 3000 无监听进程
```

上一轮 M4 自选股和股票画像最终收口验证记录：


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
API pytest：57 passed
市场主数据 pytest：22 passed
M3 DataProvider pytest：2 passed
M3 market data import pytest：6 passed
M3 market data API pytest：3 passed
M3 targeted pytest：11 passed
M4 watchlist model pytest：2 passed
M4 watchlist API pytest：6 passed
M4 instrument profile pytest：2 passed
M4 watchlist frontend vitest：6 passed
Web vitest：26 passed
```

移动端画像页冒烟：本轮曾启动 Next.js dev server，并使用 iPhone Safari User-Agent 请求 `/instruments/CN/600000.SS`，响应 HTTP 200，HTML 包含移动 viewport meta 和证券详情页面 bundle。当前会话没有可用的 Browser Node REPL 控制工具，未执行移动端截图级点击冒烟。

## 本轮增量验证

2026-05-15 自选股前端增删交互切片已运行：

```bash
npm run test --workspace web -- src/features/watchlist/watchlist-overview.test.tsx
npm run test --workspace web
npm run lint --workspace web
npm run typecheck --workspace web
npm run build --workspace web
git diff --check
```

结果：

```text
watchlist-overview.test.tsx：5 passed
web vitest：23 passed
web lint：通过
web typecheck：通过
web build：通过，包含 /watchlists
git diff --check：通过
本地 /watchlists：HTTP 200
```

浏览器说明：

```text
Next.js dev server 已在 http://localhost:3000 启动。
本轮未执行点击级 Browser 冒烟，因为当前会话没有可用的 Browser Node REPL 控制工具。
```

## 当前增量验证

2026-05-17 M11 复盘和收益归因存储模型切片已运行：

```bash
cd apps/api
uv run pytest tests/test_review_models.py::test_daily_review_is_unique_by_user_portfolio_and_review_date -q
uv run pytest tests/test_review_models.py::test_trade_review_is_unique_by_trade -q
uv run pytest tests/test_review_models.py::test_performance_daily_is_unique_by_portfolio_date_and_attribution_type -q
uv run pytest tests/test_review_models.py::test_monthly_review_is_unique_by_user_portfolio_year_and_month -q
uv run pytest tests/test_review_models.py::test_trade_delete_cascades_to_trade_and_mistake_reviews -q
uv run pytest tests/test_review_models.py::test_portfolio_delete_cascades_to_reviews_and_performance -q
uv run pytest tests/test_review_models.py -q
uv run ruff check app/models/review.py app/models/auth.py app/models/portfolio.py app/models/order.py app/models/__init__.py tests/test_review_models.py alembic/versions/20260517_0011_review_attribution.py
uv run mypy app
uv run alembic upgrade head
uv run alembic downgrade 20260517_0009
uv run alembic upgrade head
```

结果：

```text
按 TDD 逐条确认失败后实现。
review_models pytest：6 passed
API targeted ruff：All checks passed
API mypy：84 个源文件检查通过
Alembic 0011 -> 0009 -> 0011：通过
API pytest 全量：通过
API ruff 全量：All checks passed
git diff --check：通过
```

当前 M11 第一切片已完成：

```text
实施计划：docs/superpowers/plans/2026-05-17-milestone-11-review-attribution.md
新增模型：DailyReview、WeeklyReview、MonthlyReview、TradeReview、MistakeReview、DrawdownReview、PerformanceDaily
新增迁移：apps/api/alembic/versions/20260517_0011_review_attribution.py
新增测试：apps/api/tests/test_review_models.py
下一步：进入 M11 第二切片，按 TDD 实现复盘模板和 CRUD 服务，不接真实券商，不开放自动实盘。
```

2026-05-17 M11 复盘模板和 CRUD 服务切片已运行：

```bash
cd apps/api
uv run pytest tests/test_review_service.py::test_create_daily_review_uses_default_template_fields -q
uv run pytest tests/test_review_service.py::test_daily_review_upsert_updates_existing_review_and_writes_audit -q
uv run pytest tests/test_review_service.py::test_create_trade_review_requires_current_user_trade -q
uv run pytest tests/test_review_service.py::test_trade_review_upsert_updates_existing_review_and_writes_audit -q
uv run pytest tests/test_review_service.py::test_create_mistake_review_links_trade_review_and_writes_audit -q
uv run pytest tests/test_review_service.py::test_list_daily_reviews_is_user_scoped_and_ordered_by_date_desc -q
uv run pytest tests/test_review_service.py -q
uv run ruff check app/services/reviews.py tests/test_review_service.py
uv run mypy app
uv run pytest -q
uv run ruff check .
cd ../..
git diff --check
```

结果：

```text
按 TDD 逐条确认失败后实现。
review_service pytest：6 passed
API targeted ruff：All checks passed
API mypy：85 个源文件检查通过
API pytest 全量：通过
API ruff 全量：All checks passed
git diff --check：通过
```

当前 M11 第二切片已完成：

```text
新增服务：apps/api/app/services/reviews.py
新增测试：apps/api/tests/test_review_service.py
已支持：每日复盘默认模板、每日复盘 upsert、单笔复盘成交归属校验、单笔复盘 upsert、错误复盘创建、每日复盘列表和审计日志。
下一步：进入 M11 第三切片，按 TDD 实现收益归因计算和月报聚合服务。
```

2026-05-17 M11 收益归因和月报聚合服务切片已运行：

```bash
cd apps/api
uv run pytest tests/test_performance_attribution_service.py::test_record_daily_performance_calculates_return_rate_excluding_cash_flow -q
uv run pytest tests/test_performance_attribution_service.py::test_aggregate_monthly_review_summarizes_performance_and_mistakes -q
uv run pytest tests/test_performance_attribution_service.py -q
uv run ruff check app/services/reviews.py tests/test_performance_attribution_service.py
uv run mypy app
uv run pytest -q
uv run ruff check .
cd ../..
git diff --check
```

结果：

```text
按 TDD 逐条确认失败后实现。
performance_attribution_service pytest：2 passed
API targeted ruff：All checks passed
API mypy：85 个源文件检查通过
API pytest 全量：通过
API ruff 全量：All checks passed
git diff --check：通过
```

当前 M11 第三切片已完成：

```text
服务扩展：apps/api/app/services/reviews.py
新增测试：apps/api/tests/test_performance_attribution_service.py
已支持：日度绩效记录、扣除现金流后的收益率计算、归因明细写入、月度复盘聚合、错误分类计数和月报审计。
下一步：进入 M11 第四切片，按 TDD 实现认证后复盘 API。
```

2026-05-17 M11 认证后复盘 API 切片已运行：

```bash
cd apps/api
uv run pytest tests/test_review_api.py::test_reviews_require_authentication -q
uv run pytest tests/test_review_api.py::test_daily_review_can_be_created_updated_and_listed_for_current_user -q
uv run pytest tests/test_review_api.py::test_trade_review_can_be_created_updated_and_queried_by_trade -q
uv run pytest tests/test_review_api.py::test_performance_api_filters_by_portfolio_and_date_range -q
uv run pytest tests/test_review_api.py::test_mistake_review_can_be_created_from_trade_review -q
uv run pytest tests/test_review_api.py::test_monthly_review_api_generates_report_summary -q
uv run pytest tests/test_review_api.py -q
uv run ruff check app/api/v1/reviews.py app/schemas/review.py app/services/reviews.py tests/test_review_api.py
uv run mypy app
uv run pytest -q
uv run ruff check .
cd ../..
git diff --check
```

结果：

```text
按 TDD 逐条确认失败后实现。
review_api pytest：6 passed
API targeted ruff：All checks passed
API mypy：87 个源文件检查通过
API pytest 全量：通过
API ruff 全量：All checks passed
git diff --check：通过
```

当前 M11 第四切片已完成：

```text
新增 API：apps/api/app/api/v1/reviews.py
新增 schema：apps/api/app/schemas/review.py
新增测试：apps/api/tests/test_review_api.py
API 文档：docs/api.md 已记录复盘和收益归因端点。
已支持：每日复盘列表和 upsert、单笔复盘列表和 upsert、错误复盘创建、日度绩效查询、月度复盘生成。
下一步：进入 M11 第五切片，按 TDD 实现前端复盘和归因页面。
```

2026-05-17 M11 前端复盘和归因页面切片已运行：

```bash
npm run test --workspace web -- src/features/review/review-center.test.tsx
npm run test --workspace web
npm run lint --workspace web
npm run typecheck --workspace web
npm run build --workspace web
npm run dev --workspace web -- --port 3000
curl --noproxy '*' -I http://127.0.0.1:3000/reviews
curl --noproxy '*' -I http://127.0.0.1:3000/performance
```

结果：

```text
review-center.test.tsx：3 passed
Web Vitest：57 passed
Web lint：通过
Web typecheck：通过
Web build：通过，路由列表包含 /reviews 和 /performance
本地 /reviews：HTTP 200
本地 /performance：HTTP 200
dev server 已停止
```

浏览器说明：

```text
本轮已按 Browser 技能尝试发现 in-app browser 所需 JavaScript 执行工具，但当前会话未暴露 node_repl/js 工具；因此使用 Next.js dev server + curl 完成本地路由冒烟。
```

当前 M11 第五切片已完成：

```text
新增类型：apps/web/src/types/review.ts
新增页面：apps/web/src/app/(main)/reviews/page.tsx、apps/web/src/app/(main)/performance/page.tsx
新增组件：apps/web/src/features/review/review-center.tsx
新增测试：apps/web/src/features/review/review-center.test.tsx
前端 API client：已接入每日复盘、日度绩效和月报生成 API。
下一步：收口前发现前端缺少单笔复盘入口，先补齐单笔复盘表单和 API client。
```

2026-05-17 M11 单笔复盘入口补齐切片已运行：

```bash
npm run test --workspace web -- src/features/review/review-center.test.tsx
npm run test --workspace web
npm run lint --workspace web
npm run typecheck --workspace web
npm run build --workspace web
npm run dev --workspace web -- --port 3000
curl --noproxy '*' -I http://127.0.0.1:3000/reviews
curl --noproxy '*' -I http://127.0.0.1:3000/performance
git diff --check
```

结果：

```text
按 TDD 先补失败测试，再实现单笔复盘类型、API client 和 UI。
review-center.test.tsx：4 passed
Web Vitest：58 passed
Web lint：通过
Web typecheck：通过
Web build：通过，路由列表包含 /reviews 和 /performance
本地 /reviews：HTTP 200
本地 /performance：HTTP 200
dev server 已停止
git diff --check：通过
```

当前 M11 单笔复盘入口补齐切片已完成：

```text
提交：519ce00 功能：补充单笔复盘入口
类型：apps/web/src/types/review.ts 已增加 TradeReviewCreate / TradeReviewRead。
前端 API client：已接入 fetchTradeReviews / createTradeReview。
复盘中心：已支持按成交 ID 创建单笔复盘，记录交易逻辑、执行复盘、交易结论和经验教训，并展示最近单笔复盘。
下一步：M11 收口，更新文档并合并前复核。
```

2026-05-17 M11 收口验证已运行：

```bash
cd apps/api
uv run pytest -q
uv run ruff check .
uv run mypy app
uv run alembic upgrade head
uv run alembic downgrade 20260517_0009
uv run alembic upgrade head
cd ../..
npm run test --workspace web
npm run lint --workspace web
npm run typecheck --workspace web
npm run build --workspace web
npm run dev --workspace web -- --port 3000
curl --noproxy '*' -I http://127.0.0.1:3000/reviews
curl --noproxy '*' -I http://127.0.0.1:3000/performance
git diff --check
```

结果：

```text
API pytest：通过
API ruff：All checks passed
API mypy：87 个源文件检查通过
Alembic 0011 -> 0009 -> 0011：通过
Web Vitest：58 passed
Web lint：通过
Web typecheck：通过
Web build：通过，路由列表包含 /reviews 和 /performance
本地 /reviews：HTTP 200
本地 /performance：HTTP 200
dev server 已停止，端口 3000 无监听进程
git diff --check：通过
```

当前 M11 已完成收口：

```text
完成范围：复盘/归因模型、复盘服务、收益归因服务、认证 API、前端复盘中心、收益归因页、单笔复盘入口和月报入口。
开发分支：codex/milestone-11-review-attribution
当前状态：已合并到 main，并以 v0.12.0 发布到远端；v0.12.0 指向 2da698e，不包含后续 polish。
不要处理未跟踪 .vscode/，除非用户明确要求。
```

2026-05-15 证券详情画像日 K 切片已运行：

```bash
npm run test --workspace web -- src/features/market/instrument-detail.test.tsx
npm run test --workspace web
npm run lint --workspace web
npm run typecheck --workspace web
npm run build --workspace web
git diff --check
```

结果：

```text
instrument-detail.test.tsx：2 passed
web vitest：25 passed
web lint：通过
web typecheck：通过
web build：通过，包含 /instruments/[marketCode]/[symbol]
git diff --check：通过
```

## 当前开发进度

新会话接续点：

```text
当前应停在 main。
先读本文件，再读 docs/implementation_plan.md。
M11 复盘和收益归因已完成、已合并到 main，并已发布远端 v0.12.0 标签。
M11 小整理已合并到 main：b689b01 合并：里程碑 11 复盘中心整理。
M11 polish 文档状态提交：e2e571b 文档：记录 M11 polish 合并状态。
M11 小整理分支：codex/milestone-11-review-polish 保留为本地分支。
M11 小整理计划：docs/superpowers/plans/2026-05-17-milestone-11-review-polish.md。
M10 已合并到 `main`：dafc9a8 合并：里程碑 10 生产部署。
M11 已合并到 `main`：336c80e 合并：里程碑 11 复盘和收益归因。
`v0.10.0`、`v0.11.0`、`v0.12.0` 已推送到 origin。
`v0.12.0` 指向 2da698e（远端 tag object 99469a2 的 peeled commit），这是 M11 发布点。
`v0.12.0` 不包含后续 M11 polish 合并；如需发布 polish，可后续创建 v0.12.1。
版本和里程碑对应关系已确认：M9 -> v0.10.0，M10 -> v0.11.0，M11 -> v0.12.0。
当前推荐下一步：
1. 新会话先确认 `git status --short --branch` 仍只有未跟踪 `.vscode/`。
2. 若要发布 M11 polish，先决定是否创建 v0.12.1 标签；不要移动 v0.12.0。
3. 进入 M12 前先制定计划；不直接接真实券商，不开放自动实盘，重点是实盘安全门、紧急停止和券商 adapter 合约。
不要处理未跟踪 .vscode/，除非用户明确要求。
不要默认创建 v0.12.1 或移动既有标签；任何新发布动作都需要用户明确确认。
```

2026-05-17 M11 复盘中心小整理切片已运行：

```bash
npm run test --workspace web -- src/features/review/review-center.test.tsx
npm run test --workspace web
npm run lint --workspace web
npm run typecheck --workspace web
npm run build --workspace web
npm run dev --workspace web -- --port 3000
curl --noproxy '*' -I http://127.0.0.1:3000/reviews
curl --noproxy '*' -I http://127.0.0.1:3000/performance
```

结果：

```text
按 TDD 先补失败测试，再实现动态日期、组合选择、成交选择和当前组合成交过滤。
review-center.test.tsx：6 passed
Web Vitest：60 passed
Web lint：通过
Web typecheck：通过
Web build：通过，路由列表包含 /reviews 和 /performance
本地 /reviews：HTTP 200
本地 /performance：HTTP 200
dev server 已停止，端口 3000 无监听进程
```

当前 M11 小整理已完成：

```text
开发分支：codex/milestone-11-review-polish
计划文档：docs/superpowers/plans/2026-05-17-milestone-11-review-polish.md
前端复盘中心：每日复盘和单笔复盘使用当前本地日期，月报使用当前本地年月。
前端复盘中心：已增加组合选择器，切换组合后重新加载每日复盘和收益归因。
前端复盘中心：单笔复盘从最近成交列表选择成交，不再手工输入成交 ID。
前端复盘中心：最近成交下拉只展示当前组合成交，切换组合时清空旧成交选择。
```

2026-05-17 M10 生产部署历史启动记录：

```text
开发分支：codex/milestone-10-production-deploy
实施计划：docs/superpowers/plans/2026-05-17-milestone-10-production-deploy.md
当前目标：先建立生产部署详细计划，拆分 Docker/Compose、Caddy、备份恢复、监控、部署 workflow 和系统状态页。
当前约束：本轮只确认本地发布状态，不推送远端；未跟踪 .vscode/ 保持不变。
```

2026-05-17 M10 生产 Docker 镜像基线切片已完成：

```text
API Dockerfile：使用 `uv sync --frozen --no-dev` 安装生产依赖，运行命令改为 `uv run --no-dev uvicorn app.main:app --host 0.0.0.0 --port 8000`。
Web package：增加 `start` 脚本，命令为 `next start`。
Web Dockerfile：改为 deps / builder / runner 多阶段构建，builder 执行 `npm run build --workspace web`，runner 执行 `npm run start --workspace web -- --hostname 0.0.0.0`。
.dockerignore：排除 Git 元数据、本地依赖、缓存、构建产物和环境变量文件，同时保留 `.env.example` 与 `.env.production.example`。
部署文档：补充生产镜像基线和构建冒烟命令。
注意：当前 npm workspace 依赖提升到根 `node_modules`，Web Dockerfile 不复制不存在的 `/app/apps/web/node_modules`。
```

验证记录：

```bash
rg 'next", "dev"|next dev|npm", "run", "dev' infra/docker/web.Dockerfile
docker build -f infra/docker/api.Dockerfile -t wealth-quant-api:m10-smoke .
docker build -f infra/docker/web.Dockerfile -t wealth-quant-web:m10-smoke .
npm run build --workspace web
git diff --check
```

结果：

```text
失败检查：匹配旧的 Web dev 启动命令。
API docker build：通过。
Web docker build：首次发现 workspace node_modules 路径问题；修正后通过。
Web build：通过，路由列表包含 /orders、/portfolio、/risk、/backtests。
git diff --check：通过。
```

2026-05-17 M10 已本地合并到 main：

```text
合并前分支：codex/milestone-10-production-deploy
目标分支：main
合并提交：dafc9a8 合并：里程碑 10 生产部署
合并方式：git merge --no-ff codex/milestone-10-production-deploy -m "合并：里程碑 10 生产部署"
未处理文件：.vscode/ 保持未跟踪。
远端：历史记录生成时未推送；截至 2026-05-17 当前交接状态，main 和 v0.10.0 / v0.11.0 / v0.12.0 已推送到 origin。
```

合并后验证：

```bash
cd apps/api
uv run pytest -q
uv run ruff check .
uv run mypy app
cd ../..
npm run test --workspace web
npm run lint --workspace web
npm run typecheck --workspace web
npm run build --workspace web
```

结果：

```text
API pytest：通过。
API ruff：All checks passed。
API mypy：83 个源文件检查通过。
Web Vitest：54 passed。
Web lint：通过。
Web typecheck：通过。
Web build：通过，路由列表包含 /system。
```

2026-05-17 M10 生产 Compose 和环境变量模板切片已完成：

```text
已创建 `.env.production.example`，记录生产环境变量占位值，不包含真实密钥。
已创建 `compose.prod.yml`，默认核心服务为 PostgreSQL、Redis、API、Web、Caddy。
默认公网入口只发布 Caddy `80` 和 `443`。
ClickHouse 使用 `analytics` profile，MinIO 使用 `object-storage` profile，Prometheus / Grafana 使用 `monitoring` profile。
PostgreSQL、Redis、ClickHouse、MinIO、Prometheus 和 Grafana 不直接发布宿主机端口。
Web Dockerfile 增加 `NEXT_PUBLIC_API_BASE_URL` build arg，避免生产构建把 API 地址固定为 localhost。
```

验证记录：

```bash
docker compose -f compose.prod.yml --env-file .env.production.example config
docker compose -f compose.prod.yml --env-file .env.production.example --profile monitoring config
docker compose -f compose.prod.yml --env-file .env.production.example --profile analytics --profile object-storage config
docker build -f infra/docker/web.Dockerfile --build-arg NEXT_PUBLIC_API_BASE_URL=https://api.quant.example.com -t wealth-quant-web:m10-compose-smoke .
git diff --check
```

结果：

```text
三条 Compose config 均通过。
Web build-arg 镜像构建通过。
git diff --check：通过。
```

2026-05-17 M10 Caddy 生产反向代理切片已完成：

```text
Caddyfile 改为 `CADDY_EMAIL`、`CADDY_WEB_HOST`、`CADDY_API_HOST` 环境变量驱动。
Web 域名启用 zstd/gzip 压缩并反代到 `web:3000`。
API 域名启用 zstd/gzip 压缩，只公开 `/health` 和 `/api/*` 反代到 `api:8000`。
公网 `/docs*` 返回 404，API 文档查看应走 VPN 或内网。
```

验证记录：

```bash
docker run --rm -v "$PWD/infra/caddy/Caddyfile:/etc/caddy/Caddyfile:ro" -e CADDY_EMAIL=admin@example.com -e CADDY_WEB_HOST=quant.example.com -e CADDY_API_HOST=api.quant.example.com caddy:2 caddy validate --config /etc/caddy/Caddyfile
docker compose -f compose.prod.yml --env-file .env.production.example config
git diff --check
```

结果：

```text
Caddy validate：通过，输出包含 Valid configuration。
Compose config：通过。
git diff --check：通过。
```

2026-05-17 M10 备份、恢复和健康检查脚本切片已完成：

```text
新增 `scripts/ops/backup_postgres.sh`，支持 PostgreSQL 备份和 dry run。
新增 `scripts/ops/restore_postgres.sh`，默认恢复到 `wealth_quant_restore`，支持 dry run。
新增 `scripts/ops/backup_clickhouse.sh`，支持 ClickHouse BACKUP DATABASE 命令 dry run。
新增 `scripts/ops/sync_minio.sh`，支持 `mc mirror` 同步 dry run。
新增 `scripts/ops/healthcheck.sh`，检查 API 和 Web URL。
新增 `infra/backup/README.md`，记录备份、恢复、同步和健康检查用法。
```

验证记录：

```bash
bash -n scripts/ops/backup_postgres.sh
bash -n scripts/ops/restore_postgres.sh
bash -n scripts/ops/backup_clickhouse.sh
bash -n scripts/ops/sync_minio.sh
bash -n scripts/ops/healthcheck.sh
DRY_RUN=1 bash scripts/ops/backup_postgres.sh
DRY_RUN=1 bash scripts/ops/restore_postgres.sh
DRY_RUN=1 bash scripts/ops/backup_clickhouse.sh
DRY_RUN=1 bash scripts/ops/sync_minio.sh
API_HEALTH_URL=http://127.0.0.1:18000/health WEB_HEALTH_URL=http://127.0.0.1:18001 bash scripts/ops/healthcheck.sh
git diff --check
```

结果：

```text
所有 bash -n：通过。
PostgreSQL backup dry run：通过，输出包含 pg_dump。
PostgreSQL restore dry run：通过，输出包含 dropdb、createdb、psql。
ClickHouse backup dry run：通过，输出包含 clickhouse-client。
MinIO sync dry run：通过，输出包含 mc mirror。
healthcheck.sh：使用临时 localhost 服务验证通过，输出 API health OK 和 Web health OK。
git diff --check：通过。
```

2026-05-17 M10 Prometheus 和 Grafana 配置切片已完成：

```text
新增 `infra/prometheus/prometheus.yml`，包含 prometheus、api-health、web 三个 scrape jobs。
新增 Grafana Prometheus datasource provisioning。
新增 Grafana dashboard provisioning。
新增 `infra/grafana/dashboards/wealth-quant-overview.json`，包含 API Health、Web Reachability、Deployment Notes、Backup Status Notes 四个面板。
```

验证记录：

```bash
docker compose -f compose.prod.yml --env-file .env.production.example --profile monitoring config
docker run --rm --entrypoint promtool -v "$PWD/infra/prometheus/prometheus.yml:/etc/prometheus/prometheus.yml:ro" prom/prometheus:v3.7.3 check config /etc/prometheus/prometheus.yml
python3 -m json.tool infra/grafana/dashboards/wealth-quant-overview.json
git diff --check
```

结果：

```text
monitoring Compose config：通过，输出包含 prometheus 和 grafana services。
promtool check config：通过。
Grafana dashboard JSON：通过。
git diff --check：通过。
```

2026-05-17 M10 系统状态 API 和前端状态页切片已完成：

```text
新增认证后 API：GET /api/v1/system/status。
响应包含 service、version、environment、checked_at、database、backups、deployment。
数据库状态通过当前 SQLAlchemy session 执行 `SELECT 1` 检查。
备份状态暂为 unknown，提示尚未接入最近备份状态文件。
前端新增类型、API client、SystemStatus 组件和 `/system` 页面。
主导航新增“系统”入口。
```

验证记录：

```bash
uv run pytest tests/test_system_api.py -q
uv run ruff check app/api/v1/system.py app/schemas/system.py tests/test_system_api.py
uv run mypy app
uv run pytest -q
npm run test --workspace web -- src/features/system/system-status.test.tsx
npm run test --workspace web
npm run lint --workspace web
npm run typecheck --workspace web
npm run build --workspace web
```

结果：

```text
系统 API 测试：2 passed。
API ruff：通过。
API mypy：83 个源文件检查通过。
API pytest：通过。
系统状态页测试：2 passed。
Web Vitest：54 passed。
Web lint：通过。
Web typecheck：通过。
Web build：通过，路由列表包含 /system。
```

2026-05-17 M10 部署 workflow 切片已完成：

```text
新增 `scripts/ops/deploy_local.sh`，支持 DRY_RUN，流程为打印 git sha、执行 PostgreSQL 备份、docker compose pull、up -d、api 容器内 Alembic upgrade、健康检查。
新增 `.github/workflows/deploy-production.yml`，支持手动触发和 `v0.*` 标签触发。
workflow verify job 执行 API lint/typecheck/test、Web lint/typecheck/test/build、生产 Compose config。
workflow deploy job 使用 self-hosted runner 和 GitHub production environment，并从 `WEALTH_QUANT_PRODUCTION_ENV` secret 写入 `.env.production`。
```

验证记录：

```bash
bash -n scripts/ops/deploy_local.sh
DRY_RUN=1 bash scripts/ops/deploy_local.sh
ruby -e "require 'yaml'; YAML.load_file('.github/workflows/deploy-production.yml')"
git diff --check
```

结果：

```text
deploy_local.sh 语法检查：通过。
deploy_local.sh dry run：通过，输出包含备份、pull、up、alembic 和健康检查步骤。
workflow YAML 解析：通过。
git diff --check：通过。
```

2026-05-17 M10 生产部署收口验证已完成：

```text
生产 Docker 镜像、生产 Compose、Caddy、备份恢复、监控、部署 workflow、健康检查和系统状态页均已完成。
生产环境变量模板不包含真实密钥；真实 `.env.production` 仍由宿主机或 GitHub environment secret 注入。
生产数据库、Redis、ClickHouse、MinIO、Prometheus 和 Grafana 默认不直接发布宿主机端口；公网入口只发布 Caddy 80/443。
实盘下单能力没有在 M10 打开。
```

收口验证：

```bash
cd apps/api
uv run pytest -q
uv run ruff check .
uv run mypy app
uv run alembic upgrade head
cd ../..
npm run test --workspace web
npm run lint --workspace web
npm run typecheck --workspace web
npm run build --workspace web
docker build -f infra/docker/api.Dockerfile -t wealth-quant-api:m10-final .
docker build -f infra/docker/web.Dockerfile -t wealth-quant-web:m10-final .
docker compose -f compose.prod.yml --env-file .env.production.example config
docker compose -f compose.prod.yml --env-file .env.production.example --profile monitoring config
docker compose -f compose.prod.yml --env-file .env.production.example --profile analytics --profile object-storage config
bash -n scripts/ops/backup_postgres.sh
bash -n scripts/ops/restore_postgres.sh
bash -n scripts/ops/backup_clickhouse.sh
bash -n scripts/ops/sync_minio.sh
bash -n scripts/ops/healthcheck.sh
bash -n scripts/ops/deploy_local.sh
DRY_RUN=1 bash scripts/ops/backup_postgres.sh
DRY_RUN=1 bash scripts/ops/restore_postgres.sh
DRY_RUN=1 bash scripts/ops/backup_clickhouse.sh
DRY_RUN=1 bash scripts/ops/sync_minio.sh
DRY_RUN=1 bash scripts/ops/deploy_local.sh
docker run --rm -v "$PWD/infra/caddy/Caddyfile:/etc/caddy/Caddyfile:ro" -e CADDY_EMAIL=admin@example.com -e CADDY_WEB_HOST=quant.example.com -e CADDY_API_HOST=api.quant.example.com caddy:2 caddy validate --config /etc/caddy/Caddyfile
docker run --rm --entrypoint promtool -v "$PWD/infra/prometheus/prometheus.yml:/etc/prometheus/prometheus.yml:ro" prom/prometheus:v3.7.3 check config /etc/prometheus/prometheus.yml
python3 -m json.tool infra/grafana/dashboards/wealth-quant-overview.json
git diff --check
```

结果：

```text
API pytest：通过。
API ruff：All checks passed。
API mypy：83 个源文件检查通过。
Alembic upgrade head：通过。
Web Vitest：54 passed。
Web lint/typecheck/build：通过，build 路由列表包含 /system。
API/Web Docker build：通过。
三条生产 Compose config：通过。
所有 ops 脚本 bash -n 和 dry run：通过。
Caddy validate：Valid configuration。
Prometheus promtool：SUCCESS。
Grafana dashboard JSON：通过。
git diff --check：通过。
```

2026-05-17 M9 订单草稿和模拟交易已完成并合入 main：

```text
开发分支：codex/milestone-9-orders-simulation
合并提交：b663385 合并：里程碑 9 订单草稿和模拟交易
版本标记：v0.10.0
实施计划：docs/superpowers/plans/2026-05-17-milestone-9-orders-simulation.md
第一切片已完成：OrderPlan / Order / Trade 模型、用户/组合/账户关系、Alembic 迁移、订单草稿状态机和订单状态机
已验证：同一用户 client_order_id 唯一、同一用户 idempotency_key 唯一、删除 OrderPlan 级联删除 Order 和 Trade、非法状态转换被拒绝、合法状态转换通过
第二切片已完成：订单草稿服务、M8 cash_check 风控门禁、批准/拒绝服务和审计日志
已验证：草稿初始状态 draft/PENDING、PASS 后进入 risk_checked、BLOCK 禁止批准、WARN 无说明禁止批准、批准/拒绝写 AuditLog
第三切片已完成：BrokerAdapter 协议、SimulatedBrokerAdapter、订单提交幂等、模拟成交、现金流水和持仓更新
已验证：批准后买入订单可模拟成交并生成 Trade、买入扣减现金并创建 CashMovement、卖出增加现金并减少 Position、重复 idempotency_key 返回同一 Order
第四切片已完成：认证后订单 API、订单 schema、主应用路由注册和 API 文档
API：GET /api/v1/orders/plans、POST /api/v1/orders/plans、POST /api/v1/orders/plans/{plan_id}/risk-check、POST /api/v1/orders/plans/{plan_id}/approve、POST /api/v1/orders/plans/{plan_id}/reject、GET /api/v1/orders、GET /api/v1/orders/trades、POST /api/v1/orders/{order_id}/simulate-fill
已验证：未登录拒绝、创建草稿、当前用户隔离的草稿/订单/成交历史列表、执行风控、批准创建 submitted 模拟订单、BLOCK 禁止批准、拒绝草稿、模拟成交生成 Trade
第五切片已完成：前端订单中心 /orders、订单 API client、订单类型和主导航入口
已验证：草稿列表、历史订单和成交加载、风险状态、订单时间线空态、BLOCK 禁用批准、WARN 必须填写说明、策略中心生效信号可跳转到 /orders 预填草稿、/orders HTTP 200
第六切片已完成：M9 收口验证和文档整理
收口验证：API pytest、Ruff、mypy、Alembic 0009 -> 0008 -> 0009、Web Vitest、lint、typecheck、build、/orders HTTP 200 和 git diff --check 均通过
第七切片已完成：合并前订单历史增强
增强验证：订单 API 测试 9 passed、Web Vitest 52 passed、Ruff、mypy、Alembic、Web lint/typecheck/build 和 git diff --check 均通过
```

下一步建议：按 M10 计划先执行生产 Docker/Compose 基线，再进入 Caddy、备份恢复、监控和部署 workflow；账户选择 API 和移动端二次确认可留到后续里程碑。

2026-05-15 自选股条目编辑切片已运行：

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

结果：

```text
watchlist API：6 passed
API pytest：57 passed
API ruff：全部检查通过
API mypy：39 个源文件检查通过
watchlist-overview.test.tsx：6 passed
web vitest：26 passed
web lint：通过
web typecheck：通过
web build：通过，包含 /watchlists
git diff --check：通过
```

## 下一步建议

M11 已完成、M11 polish 已合并到 main，且 main / v0.10.0 / v0.11.0 / v0.12.0 已推送到 origin。下一轮建议：

```text
优先事项 1：确认是否要把 M11 polish 作为 v0.12.1 发布；不要移动 v0.12.0。
优先事项 2：如继续开发，先为 M12 创建实施计划，再创建 codex/milestone-12-broker-adapter 分支。
优先事项 3：M12 第一切片建议从 broker adapter 合约、paper/sandbox adapter、交易安全门和紧急停止开始。
```

M12 建议目标：

```text
在严格安全门后接入券商适配层，为小资金实盘做准备：
1. 先定义 broker adapter 合约和能力边界。
2. 先落地 paper/sandbox adapter，不直接开启真实下单。
3. 所有真实下单路径必须经过 L2 人工确认、风险检查和紧急停止。
4. 生产默认关闭实盘写入能力，发布前必须可回滚、可审计、可停止。
```

M12 建议切片：

```text
1. broker adapter 协议、错误模型、幂等 client_order_id 和审计字段。
2. paper/sandbox adapter 与契约测试。
3. 交易安全门：组合额度、单笔额度、标的白名单、市场时段、价格偏离、频率限制。
4. 紧急停止：全局开关、组合开关、adapter 开关和前端状态展示。
5. 小资金实盘前置 UI：只读券商状态、手动确认面板、下单预检结果。
6. 文档和验证：更新 implementation_plan、testing、development_handoff 和 M12 plan。
```

## M12 当前开发进度

当前分支：

```text
codex/milestone-12-broker-adapter
```

M12 实施计划：

```text
docs/superpowers/plans/2026-05-17-milestone-12-broker-adapter.md
```

已完成：

```text
第一切片：Broker 基础存储模型。
提交：3e7289f 功能：增加 M12 券商基础模型。
新增模型：BrokerConnection、BrokerCredential、BrokerSafetySwitch。
新增迁移：apps/api/alembic/versions/20260517_0012_broker_adapter.py。
新增测试：apps/api/tests/test_broker_models.py。
已验证：同一用户 broker_type/environment 唯一、同一连接 credential key 唯一、凭证只保存密文引用和脱敏提示、safety switch 默认关闭、global/portfolio/adapter scope、删除 Portfolio 级联删除 portfolio safety switch。

第二切片：Adapter 合约和 Paper Adapter。
提交：9bcaebc 功能：增加 Paper 券商适配器。
新增类型：BrokerOrderRequest、BrokerOrderResult、BrokerAccountSnapshot、BrokerAdapterError。
新增 adapter：apps/api/app/orders/paper.py。
新增测试：apps/api/tests/test_broker_adapter.py。
已验证：标准订单请求返回 broker_order_id/client_order_id/status/raw_response，同一 client_order_id 幂等返回同一结果，paper adapter 不产生真实成交，M9 模拟成交链路保持可用。

第三切片：实盘安全门服务。
提交：7ecb4ef 功能：增加券商提交安全门。
新增配置：broker_live_trading_enabled，默认 False。
新增服务：apps/api/app/services/broker_safety.py。
新增测试：apps/api/tests/test_broker_safety.py。
已验证：live trading 默认关闭阻断 live/production，全局 emergency stop 阻断所有提交，portfolio scope 只阻断对应组合，adapter scope 只阻断对应 broker_type/environment，max_order_amount 和 allowed_symbols 会产生 BLOCK，安全门检查写 broker.safety_check 审计日志。

第四切片：订单提交接入安全门和 Paper Adapter。
提交：62708dd 功能：订单提交接入券商安全门。
修改服务：submit_order_plan 支持 broker_type、environment、adapter 和 settings；broker_type=simulated 默认路径保持兼容。
修改 API：订单草稿批准请求支持 broker_type 和 environment，可继续默认 simulated。
新增测试：订单服务覆盖 paper 默认阻断、安全门通过后提交、BLOCK 审计和 idempotency adapter 幂等。
已验证：paper 提交默认被安全门阻断，安全门通过后创建 broker_type=paper 的 submitted 订单，BLOCK 写 orders.submit_blocked 且不创建订单，重复 idempotency key 返回同一个订单且 adapter 只提交一次。

第五切片：Broker 状态和安全开关 API。
提交：dfbe38c 功能：增加券商状态和安全开关 API。
新增 API：GET /api/v1/brokers/status、GET /api/v1/brokers/safety-switches、POST /api/v1/brokers/safety-switches。
新增 schema：apps/api/app/schemas/broker.py。
新增测试：apps/api/tests/test_broker_api.py。
已验证：未登录访问 broker status 被拒绝，status 返回当前用户连接、安全开关、紧急停止摘要和 live trading 默认关闭，safety switch upsert 写 broker.safety_switch_upsert 审计日志。

第六切片：小资金实盘前置 UI。
提交：1e15de4 功能：增加券商状态前置页面。
新增页面：/brokers。
新增组件：apps/web/src/features/brokers/broker-status.tsx。
新增类型：apps/web/src/types/broker.ts。
新增测试：apps/web/src/features/brokers/broker-status.test.tsx。
修改 API client：fetchBrokerStatus。
修改导航：认证后主导航新增“券商”入口。
已验证：页面展示 live trading 默认关闭、paper adapter 状态、紧急停止状态、安全开关原因和最近更新时间；未登录展示登录提示。
```

本轮验证：

```bash
cd apps/api
uv run pytest tests/test_broker_models.py -q
uv run ruff check app/models/broker.py app/models/__init__.py app/models/auth.py app/models/portfolio.py tests/test_broker_models.py alembic/versions/20260517_0012_broker_adapter.py
uv run mypy app
uv run alembic upgrade head
uv run alembic downgrade 20260517_0011
uv run alembic upgrade head
cd ../..
git diff --check
```

结果：

```text
broker_models pytest：4 passed
API targeted ruff：All checks passed
API mypy：88 个源文件检查通过
Alembic 0012 -> 0011 -> 0012：通过
git diff --check：通过
```

2026-05-17 M12 小资金实盘前置 UI 切片已运行：

```bash
npm run test --workspace web -- src/features/brokers/broker-status.test.tsx
npm run test --workspace web
npm run lint --workspace web
npm run typecheck --workspace web
npm run build --workspace web
npm run dev --workspace web -- --port 3000
curl --noproxy '*' -I http://localhost:3000/brokers
git diff --check
```

结果：

```text
broker-status.test.tsx：3 passed
Web Vitest：20 个测试文件、63 个测试通过
Web lint：通过
Web typecheck：通过
Web build：通过，路由列表包含 /brokers
本地 /brokers：HTTP 200
Browser 工具未提供本地浏览器控制能力，本轮使用 Next.js dev server + curl HTTP 冒烟
dev server 已停止，端口 3000 无监听进程
git diff --check：通过
```

2026-05-17 M12 Broker 状态和安全开关 API 切片已运行：

```bash
cd apps/api
uv run pytest tests/test_broker_api.py -q
uv run pytest -q
uv run ruff check app/api/v1/brokers.py app/schemas/broker.py tests/test_broker_api.py app/main.py
uv run mypy app
cd ../..
git diff --check
```

结果：

```text
broker_api pytest：3 passed
API pytest 全量：通过
API targeted ruff：All checks passed
API mypy：92 个源文件检查通过
git diff --check：通过
```

2026-05-17 M12 订单提交接入安全门和 Paper Adapter 切片已运行：

```bash
cd apps/api
uv run pytest tests/test_order_service.py -q
uv run pytest tests/test_order_api.py -q
uv run pytest tests/test_broker_safety.py -q
uv run ruff check app/services/orders.py app/api/v1/orders.py app/schemas/order.py tests/test_order_service.py tests/test_order_api.py
uv run mypy app
cd ../..
git diff --check
```

结果：

```text
order_service pytest：13 passed
order_api pytest：9 passed
broker_safety 回归 pytest：7 passed
API targeted ruff：All checks passed
API mypy：90 个源文件检查通过
git diff --check：通过
```

2026-05-17 M12 实盘安全门服务切片已运行：

```bash
cd apps/api
uv run pytest tests/test_broker_safety.py -q
uv run ruff check app/services/broker_safety.py tests/test_broker_safety.py app/core/config.py
uv run mypy app
cd ../..
git diff --check
```

结果：

```text
broker_safety pytest：7 passed
API targeted ruff：All checks passed
API mypy：90 个源文件检查通过
git diff --check：通过
```

2026-05-17 M12 Adapter 合约和 Paper Adapter 切片已运行：

```bash
cd apps/api
uv run pytest tests/test_broker_adapter.py -q
uv run pytest tests/test_order_service.py -q
uv run ruff check app/orders/broker.py app/orders/paper.py app/services/orders.py tests/test_broker_adapter.py
uv run mypy app
cd ../..
git diff --check
```

结果：

```text
broker_adapter pytest：4 passed
order_service 回归 pytest：9 passed
API targeted ruff：All checks passed
API mypy：89 个源文件检查通过
git diff --check：通过
```

下一步：

```text
M12 小资金实盘前置闭环已本地合并到 main，等待是否推送/打后续版本标签的决策。
不要移动 v0.12.0。
不要处理未跟踪 .vscode/，除非用户明确要求。
```

2026-05-17 M12 收口验证已运行：

```bash
cd apps/api
uv run pytest -q
uv run ruff check .
uv run mypy app
uv run alembic upgrade head
uv run alembic downgrade 20260517_0011
uv run alembic upgrade head
cd ../..
npm run test --workspace web
npm run lint --workspace web
npm run typecheck --workspace web
npm run build --workspace web
npm run dev --workspace web -- --port 3000
curl --noproxy '*' -I http://localhost:3000/brokers
git diff --check
```

结果：

```text
API pytest：通过
API ruff：All checks passed
API mypy：Success: no issues found in 92 source files
Alembic 0012 -> 0011 -> 0012：通过
Web Vitest：20 个测试文件、63 个测试通过
Web lint：通过
Web typecheck：通过
Web build：通过，路由列表包含 /brokers
本地 /brokers：HTTP 200
Browser 工具未提供本地浏览器控制能力，本轮使用 Next.js dev server + curl HTTP 冒烟
dev server 已停止，端口 3000 无监听进程
git diff --check：通过
```

当前 M12 已完成收口：

```text
当前分支：main
本地合并提交：f5610a4 合并：里程碑 12 券商适配
已删除本地 feature 分支：codex/milestone-12-broker-adapter
完成范围：broker 存储模型、adapter 合约、PaperBrokerAdapter、安全门、订单提交接入、Broker 状态/安全开关 API、/brokers 前置页面、完整验证和文档。
未完成且不可误读为已完成：真实券商 SDK/adapter、凭证加密存储、账户同步、持仓同步、真实下单开关运营流程。
已知工作区状态：.vscode/ 为既有未跟踪目录，本轮未处理。
合并后验证：API pytest、Ruff、mypy、Alembic upgrade head、Web Vitest、lint、typecheck、build 和 git diff --check 均通过。
建议下一步：进入下一里程碑计划；建议先做券商凭证加密、只读账户/现金/持仓同步和订单状态同步，不直接开放真实下单。
```

## 注意事项

```text
不要把市场规则写死在策略逻辑里。
不要把 DataProvider 调用写进策略里。
不要把开发者契约字段改成中文。
不要让前端直接展示英文错误 detail。
不要在脏工作区上继续大改；先确认 git status。
```
