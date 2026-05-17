# WealthQuant 实施计划

状态：实施基线  
更新时间：2026-05-17
范围：里程碑 0 到里程碑 12

## 1. 执行规则

每个里程碑都必须交付可运行、可测试、可演示的软件。不能因为代码文件存在就视为完成，必须能走通目标业务流程，并通过对应测试。

通用规则：

- 小步提交，小步验证。
- 优先做纵向闭环，不堆孤立模块。
- 高风险逻辑先写测试。
- 市场规则、数据源、券商、策略、风控、订单都必须通过明确接口隔离。
- 模拟、风控、审计、备份、紧急停止没有完成前，不接真实券商自动下单。
- 每个新增运维命令都要写入文档。

## 2. 分支和版本

推荐分支：

- `main`：稳定基线。
- `codex/milestone-N-<topic>`：每个新 milestone 开始前创建对应开发分支，例如 `codex/milestone-3-market-quotes`。
- `codex/<topic>`：非 milestone 的小型维护、文档或修复分支。
- `hotfix/<topic>`：紧急修复。

分支规则：

- 不在 `main` 上直接实现 milestone。
- 进入新 milestone 前先从稳定基线创建对应 `codex/milestone-N-<topic>` 分支。
- 同一 milestone 的连续切片优先留在该 milestone 分支内，小步提交。

版本映射规则：

```text
里程碑 0 从 v0.1.0 开始标记。
因此 v0.<minor>.0 的 minor = 里程碑序号 + 1。
示例：M9 -> v0.10.0，M10 -> v0.11.0。
```

推荐版本：

```text
v0.1.0  里程碑 0 工程基础
v0.2.0  登录注册和基础布局
v0.3.0  市场和证券主数据
v0.4.0  行情数据
v0.5.0  自选股和股票画像
v0.6.0  新闻公告
v0.7.0  策略和信号
v0.8.0  回测
v0.9.0  组合和风控
v0.10.0 订单模拟
v0.11.0 生产部署
v0.12.0 复盘和归因
v0.13.0 小资金实盘准备
```

## 3. 完成定义

所有里程碑都必须满足：

- 代码可编译。
- API 测试通过。
- 前端 lint、typecheck、build 通过。
- 数据库迁移可回滚；不能回滚时写明原因和恢复方案。
- API schema 有文档。
- 安全敏感写操作有审计日志。
- Docker 开发环境仍可用。
- README 或 `docs/` 文档已更新。

交易相关里程碑额外要求：

- 风控测试通过。
- 订单状态机测试通过。
- 人工确认流程可演示。
- `BLOCK` 行为已验证。
- 审计证据可查询。

## 4. 里程碑 0：工程基础

状态：当前分支已实现。

交付：

- Monorepo 结构。
- Next.js 基础首页。
- FastAPI 健康接口。
- Docker Compose 开发环境。
- 基础 CI。
- 架构和运维文档。

验证：

```bash
uv run --project apps/api pytest -q
uv run --project apps/api ruff check .
uv run --project apps/api mypy app
npm run lint --workspace web
npm run typecheck --workspace web
npm run test --workspace web
npm run build --workspace web
docker compose -f compose.dev.yml config
```

## 5. 里程碑 1：登录注册和基础布局

状态：已完成。当前完成后端认证核心、Alembic 初始迁移、登录/注册页面、认证后 dashboard 基础布局、受保护路由强制跳转、前端集中会话 provider、退出流程和设备/会话管理 UI。

目标：建立用户、会话、角色权限和真实应用布局。

后端任务：

- 引入 SQLAlchemy。
- 引入 Alembic。
- 创建用户、角色、用户角色、会话、审计日志表。
- 实现密码哈希。
- 实现 access token 和 refresh token 轮换。
- 实现注册、登录、刷新、退出、当前用户、会话列表接口。
- 定义 `admin`、`trader`、`researcher`、`viewer`。
- 登录、退出、会话撤销写审计日志。

前端任务：

- 初始化 shadcn/ui 基础组件。
- 实现登录页。
- 实现注册页。
- 实现认证后的应用布局。
- 实现集中会话策略：启动恢复、access 失效后 refresh rotation、失败清理。
- 实现桌面侧边栏和移动端导航。
- 实现用户菜单和退出。
- 实现设备/会话管理页面，可查看和撤销 refresh session。
- 实现受保护页面跳转。

测试：

- 注册成功。
- 登录成功。
- 错误密码失败。
- refresh token 轮换。
- 会话撤销。
- 角色守卫。
- 登录和退出写审计。
- 前端表单校验。
- 前端会话存储和 `next` 跳转安全测试。
- 前端受保护路由跳转测试。

完成标准：

- 用户可以注册、登录、进入 dashboard、刷新会话、退出。
- 未登录访问 `(main)` 路由会跳转到 `/login?next=...`。
- 用户可以在 `/settings/sessions` 查看和撤销登录会话。
- 未认证请求被拒绝。
- 认证操作产生审计日志。

## 6. 里程碑 2：市场和证券主数据

状态：收口切片已完成。当前已具备 SQLAlchemy 模型和 Alembic 迁移、市场规则按交易日期查询、交易日历按日期和月份查询、只读 API、证券分页与排序、证券列表分页元数据、规则按 `rule_code` / `exchange` 过滤、非生产环境参考数据种子端点、认证后市场和证券页面、证券列表分页排序、市场日历月份查看、规则筛选查看，以及幂等 CSV 导入服务和 CLI 命令。

目标：建模市场、交易所、证券、交易日历、交易时段和市场规则版本。

后端任务：

- 创建 markets、exchanges、instruments、market_calendars、market_sessions、market_rules。
- 创建 schema、repository、service。
- 实现市场、日历、规则、证券列表、证券详情 API。
- 实现 CSV 导入命令。
- 实现按日期选择市场规则版本。

前端任务：

- 市场列表页。
- 证券列表页。
- 证券详情基础页。
- 市场规则查看页，支持按日期、规则代码和交易所筛选。
- 交易日历查看页，支持按月份查看。

测试：

- 按生效日期选择规则版本。
- 交易日历开闭市判断。
- 证券列表筛选。
- API 分页和排序。
- 前端证券分页和排序。
- 前端市场日历月份查询和规则筛选。
- CSV 导入幂等。

完成标准：

- A 股和 H 股市场可配置。
- 证券可列表和查看。
- 市场规则历史可按日期查询。

## 7. 里程碑 3：行情数据接入

状态：已在 `codex/milestone-3-market-quotes` 分支完成最小导入闭环，包括 CSV 日 K provider、开发存储、导入服务、质量检查、只读 API 和前端行情页。

目标：采集、标准化、存储和校验日 K 数据。

后端任务：

- 定义 `DataProvider` 协议。
- 实现 CSV / 手工导入 provider。
- 创建 data_providers 表。
- 创建 ingestion_jobs 表和任务状态机。
- 创建日 K 数据结构和 ClickHouse 表。
- 在 ClickHouse 未启用时提供开发环境存储策略。
- 实现数据质量检查。
- 实现行情和采集状态 API。

前端任务：

- 数据源设置页。
- 采集任务列表。
- 股票 K 线图。
- 数据质量结果页。

测试：

- provider 合约测试。
- 日 K 标准化。
- 重复数据检测。
- 缺失交易日检测。
- OHLC 合法性。
- 导入幂等。

完成标准：

- 用户可以导入固定小样本数据。
- 股票画像能展示日 K。
- 数据质量报告可查看。

## 8. 里程碑 4：自选股和股票画像

状态：已在 `codex/milestone-4-watchlist-profile` 分支最终收口，包括自选股模型、认证 API、股票画像聚合 API、认证后自选股页面、前端创建列表、添加标的、编辑标的和移除标的交互、证券详情页最近日 K 展示，以及移动端画像页路由冒烟记录。

目标：支持股票跟踪工作流。

后端任务：

- 创建 watchlists、watchlist_items。
- 支持标签、备注、提醒阈值、优先级。
- 实现自选股 API。
- 实现股票画像聚合 API。

前端任务：

- 自选股列表页。
- 自选股详情页。
- 添加、删除、调整自选股。
- 股票画像 tab：图表、信号、新闻、财务估值、复盘。
- 移动端股票画像布局。

测试：

- 自选股 CRUD。
- 防止重复添加。
- 用户隔离。
- 股票画像聚合。
- 移动端冒烟流程。

完成标准：

- 用户可以创建自选股分组，并从桌面或移动端查看股票画像。

## 9. 里程碑 5：新闻公告雷达

状态：已在 `codex/milestone-5-news-radar` 分支完成并收口，合入 `main` 后以 `v0.6.0` 标记。实施计划和收口验证见 `docs/superpowers/plans/2026-05-15-milestone-5-news-radar.md`。

目标：导入、归档、去重、分类和展示新闻公告。

后端任务：

- 已创建 `news_sources`、`source_documents`、`news_articles`、`news_instrument_links`。
- 已实现 CSV 新闻公告导入 CLI：`python -m app.cli.news_import --input-file <csv>`。
- 已实现同来源 `external_id`、`canonical_url`、`content_hash` 去重。
- 已实现新闻与 `market` / `symbol` 的证券关联。
- 已支持 `event_type` 和 `importance` 字段。
- 已实现认证后只读 API：`GET /api/v1/news/articles` 和 `GET /api/v1/news/articles/{article_id}`。
- MinIO 原始文件归档暂未接入，当前保存 `document_url` 作为原文链接。

前端任务：

- 已实现新闻公告雷达页 `/news`。
- 已在证券详情页展示关联新闻公告摘要。
- 已支持按证券代码和事件类型筛选。
- 驾驶舱重要事件块留到 M6/M7 与信号、策略工作流合并设计。

测试：

- 去重。
- 股票映射。
- 原文归档链接。
- 重要性排序。
- 按股票过滤。

完成标准：

- 用户可以导入新闻公告 CSV，认证后查看新闻公告雷达，并在证券详情页查看关联新闻摘要。

## 10. 里程碑 6：策略和信号

状态：已在 `codex/milestone-6-strategy-signals` 分支完成并收口，包括策略和信号模型、内置策略引擎、信号生成服务和 CLI、认证后只读 API、前端策略中心、证券详情和驾驶舱信号摘要、完整验证和 `/strategies` 本地路由冒烟。详细实施计划和验证记录见 `docs/superpowers/plans/2026-05-15-milestone-6-strategy-signals.md`。

目标：定义版本化策略，并生成可解释信号。

后端任务：

- 已创建 strategies、strategy_versions、strategy_runs、signals。
- 已创建 factor_definitions。
- 已验证策略 code、同策略版本号、因子 code、同策略版本/证券/日期/信号类型唯一约束。
- 已实现信号过期状态流转。
- 已实现趋势策略原型：`SimpleMomentumStrategy`。
- 已实现均值反转策略原型：`MeanReversionStrategy`。
- 已实现策略运行服务和 CLI：`python -m app.cli.strategy_run --strategy <code> --market <market> --symbol <symbol>`。
- 已保存信号解释字段和 details JSON。
- 已开放认证后只读 API：`GET /api/v1/strategies`、`GET /api/v1/strategies/{strategy_id}/versions`、`GET /api/v1/signals`、`GET /api/v1/strategy-runs`。

前端任务：

- 已实现策略中心页面 `/strategies`。
- 已展示策略版本参数快照。
- 已实现信号列表、证券代码筛选、状态筛选和空态。
- 已在证券详情页展示当前证券最近策略信号摘要和空态。
- 已在基础驾驶舱展示最新生效策略信号块，登录后通过会话 token 拉取信号。
- 参数编辑表单和独立信号详情页留到 M7/M8 与回测、组合流程合并设计。

测试：

- 已覆盖策略版本唯一约束、参数快照展示、固定数据下信号可复现、信号过期和信号状态流转。
- 已覆盖策略和信号只读 API 的认证、筛选和运行记录查询。
- 已覆盖前端策略中心、证券详情信号摘要、驾驶舱信号块和空态。
- 已完成 Alembic `20260515_0006` 到 `20260515_0005` 的回滚和重新升级验证。

完成标准：

- 用户可以运行两个内置策略，认证后查看带理由的信号，并在策略中心、证券详情和驾驶舱获得只读摘要。

## 11. 里程碑 7：回测系统

状态：已在 `codex/milestone-7-backtesting` 分支完成收口。已完成回测存储模型、确定性回测引擎、回测服务和 CLI、认证后回测 API、前端回测中心、文档更新、完整验证和本地 `/backtests` 路由冒烟。详细实施计划见 `docs/superpowers/plans/2026-05-15-milestone-7-backtesting.md`。

目标：运行可复现回测并查看正式报告。

后端任务：

- 已创建 `backtest_runs`、`backtest_equity_points`、`backtest_trades`、`backtest_reports`。
- 已验证同一回测运行的权益日期唯一、报告一对一、删除运行级联删除权益点、交易和报告。
- 已完成 Alembic `20260515_0007` 到 `20260515_0006` 的回滚和重新升级验证。
- 已实现确定性撮合模拟器，第一版读取已持久化 M6 `Signal` 并使用下一交易日开盘价。
- 已实现费用模型和滑点模型计算。
- 已接入市场规则，覆盖交易日、手数、涨跌停和 A 股 T+1。
- 已实现回测运行服务，持久化运行、权益曲线、交易明细和报告。
- 已实现固定样本 CLI：`python -m app.cli.backtest_run --strategy simple_momentum --market CN --symbol 600000.SS --start 2026-05-11 --end 2026-05-15 --initial-cash 100000`。
- 已开放认证后回测 API：`POST /api/v1/backtests`、`GET /api/v1/backtests`、`GET /api/v1/backtests/{backtest_id}`、`GET /api/v1/backtests/{backtest_id}/equity`、`GET /api/v1/backtests/{backtest_id}/trades`、`GET /api/v1/backtests/{backtest_id}/report`。
- 固定 daily_bars golden dataset 留到后续回测精度增强。

前端任务：

- 已实现回测中心页面 `/backtests`。
- 已支持回测创建表单、回测列表、指标摘要、权益曲线样本和交易明细。
- 已展示策略版本、参数快照、费用模型和滑点模型。
- 归因基础展示保留为报告指标摘要，不在第一版实现复杂多因子归因。

测试：

- 已覆盖 A 股 T+1、涨跌停、手数、费用、滑点和收盘价权益估值。
- 已覆盖回测服务的 completed、无信号和 failed 持久化路径。
- 已覆盖认证后回测 API 的认证、创建、列表筛选、详情、权益曲线和交易明细。
- 已覆盖前端回测中心历史列表、创建表单、选中详情和空态。
- 服务层 golden 回测结果和停牌/非交易日场景留到后续回测精度增强。
- 港股 T+0 在第一版以规则扩展点保留，若样本数据齐备再补 HK 场景。
- 已完成 M7 收口验证：API pytest、Ruff、mypy、Alembic `20260515_0007` 到 `20260515_0006` 回滚/升级、Web Vitest、lint、typecheck、build 和 `/backtests` HTTP 200 均通过。

完成标准：

- 用户可以运行确定性回测，并查看保存后的报告。

## 12. 里程碑 8：组合和风控

状态：已在 `codex/milestone-8-portfolio-risk` 分支完成收口。M7 已合入 `main` 并标记 `v0.8.0`；M8 已完成组合和风控存储模型、组合汇总服务、风控规则引擎、认证后组合和风控 API、前端组合和风控中心、文档更新、完整验证和本地 `/portfolio` / `/risk` 路由冒烟。M8 详细实施计划见 `docs/superpowers/plans/2026-05-15-milestone-8-portfolio-risk.md`。

目标：建模组合并执行风控检查。

后端任务：

- 已创建 portfolios、accounts、positions、cash_movements。
- 已创建 risk_rules、risk_check_results。
- 已验证同一用户组合名称唯一、同一账户持仓市场/代码唯一、同一组合规则代码/生效日唯一、删除 Portfolio 级联删除账户、持仓、现金流水、风控规则和风控结果。
- 已完成 Alembic `20260515_0008` 到 `20260515_0007` 的回滚和重新升级验证。
- 已实现组合摘要和暴露计算。
- 已实现现金流水记录并同步更新账户现金余额和可用现金。
- 已实现风控规则引擎，覆盖单票上限、现金检查、T+1、手数和数据新鲜度。
- 已实现风控检查结果持久化，保存规则、状态、严重程度、主体、证据和消息。
- 已实现风控检查 API。
- 已实现认证后组合 API：`GET /api/v1/portfolios`、`GET /api/v1/portfolios/{portfolio_id}/summary`、`GET /api/v1/portfolios/{portfolio_id}/positions`。
- 已实现认证后风控 API：`POST /api/v1/risk/checks`、`GET /api/v1/risk/checks`。
- 实现回撤和亏损限制。
- 数据新鲜度检查已在风控引擎层覆盖，API 第一版先开放 `cash_check`，后续再接入更多检查类型。

前端任务：

- 已实现组合总览页面 `/portfolio`。
- 已展示现金、持仓市值、总权益、持仓表、市场暴露和行业暴露。
- 已实现风控中心页面 `/risk`。
- 已展示最近风控结果、状态、严重程度、消息和证据摘要。
- 风控结果详情页保留为后续增强，第一版在列表中直接展开核心证据摘要。

测试：

- 单票上限。
- 行业上限。
- 现金检查。
- T+1 检查。
- 手数检查。
- 回撤熔断。
- 数据过期阻断。
- 已完成 M8 收口验证：API pytest、Ruff、mypy、Alembic `20260515_0008` 到 `20260515_0007` 回滚/升级、Web Vitest、lint、typecheck、build 和 `/portfolio` / `/risk` HTTP 200 均通过。

完成标准：

- 用户可以查看组合状态，并得到带证据的风控结果。

## 13. 里程碑 9：订单草稿和模拟交易

状态：已在 `codex/milestone-9-orders-simulation` 分支完成主要闭环。详细实施计划见 `docs/superpowers/plans/2026-05-17-milestone-9-orders-simulation.md`；第一切片已完成订单草稿、订单、成交存储模型，订单状态机基础，Alembic 迁移 `20260517_0009_orders_simulation.py`，以及模型约束、级联删除和状态转换测试。第二切片已完成订单草稿服务和 M8 `cash_check` 风控门禁，覆盖 `PASS` 进入待批准、`BLOCK` 禁止批准、`WARN` 必须填写说明，以及批准/拒绝审计。第三切片已完成模拟券商适配器、订单提交幂等、模拟成交入账、现金流水和持仓更新。第四切片已完成认证后订单 API、订单草稿/订单/成交只读列表 API 和 API 文档。第五切片已完成前端订单中心、订单 API client、历史草稿/订单/成交加载、类型、导航入口和策略中心信号转订单入口。

目标：创建订单草稿、人工确认并模拟执行。

后端任务：

- 已创建 order_plans、orders、trades。
- 已实现订单状态机基础。
- 已实现订单草稿创建、风控检查、批准和拒绝服务。
- 已实现 `BrokerAdapter` 协议、模拟券商适配器、提交幂等和模拟成交入账。
- 已实现批准和拒绝接口。
- 已实现当前用户隔离的订单草稿、订单和成交只读列表接口。
- 已实现模拟券商适配器。
- 已实现交易写接口幂等键。
- 已实现订单批准、拒绝、提交和模拟成交审计。

前端任务：

- 已实现从策略中心生效信号跳转创建订单草稿。
- 已实现订单中心页面 `/orders`。
- 已实现订单草稿列表、风控结果展示、`BLOCK` 禁用批准、`WARN` 说明约束。
- 已实现模拟订单和订单时间线基础展示。
- 已实现订单中心启动加载历史订单草稿、订单和成交。
- 移动端确认流程后续继续增强。

测试：

- 已覆盖订单状态转换合法性。
- 已覆盖订单唯一幂等键约束和订单草稿级联删除订单/成交。
- 已覆盖通过风控后进入待批准。
- 已覆盖 `BLOCK` 不可批准。
- 已覆盖 `WARN` 必须填写原因。
- 已覆盖批准和拒绝写审计。
- 已覆盖模拟成交更新持仓。
- 已覆盖模拟成交更新现金流水和账户现金。
- 已覆盖重复提交相同幂等键返回同一个订单。
- 已覆盖认证后订单 API 的认证、草稿创建、历史列表、风控检查、批准、拒绝和模拟成交。
- 已覆盖前端订单中心草稿列表、历史加载、风险状态、空时间线、`BLOCK` 禁用批准和 `WARN` 说明约束。
- 已覆盖策略中心生效信号创建订单草稿入口。

完成标准：

- 用户可以把信号转为订单草稿，风控通过后人工确认，并产生模拟成交。

## 14. 里程碑 10：生产部署

目标：让系统可部署到家庭服务器，并具备备份、监控和健康检查。

后端和基础设施任务：

- 创建生产 Dockerfile。
- 创建 `compose.prod.yml`。
- 创建 Caddy 生产配置。
- 创建 PostgreSQL 备份脚本。
- 创建 ClickHouse 备份脚本。
- 创建 MinIO 同步脚本。
- 创建恢复演练脚本。
- 创建 Prometheus 配置。
- 创建 Grafana dashboard。
- 创建带手动 approval 的部署 workflow。
- 创建健康检查脚本。

前端任务：

- 系统状态页。
- 备份状态面板。
- 后台任务状态面板。

测试：

- Docker build smoke。
- Compose config。
- 启动后健康检查。
- 备份脚本 dry run。
- 测试库恢复演练。

完成标准：

- tag 发布后可部署到家庭服务器，部署前自动备份，部署后自动健康检查。

## 15. 里程碑 11：复盘和收益归因

状态：已完成并合并到 `main`。详细实施计划见 `docs/superpowers/plans/2026-05-17-milestone-11-review-attribution.md`；M11 polish 见 `docs/superpowers/plans/2026-05-17-milestone-11-review-polish.md`。已完成复盘和收益归因存储模型、服务、认证 API、前端复盘中心、收益归因页、M11 polish 和收口验证。`v0.12.0` 已推送到远端，指向 M11 发布点 2da698e，不包含后续 polish。

目标：形成学习闭环和绩效分析。

后端任务：

- 已创建 daily_reviews、weekly_reviews、monthly_reviews、trade_reviews、mistake_reviews、drawdown_reviews。
- 已创建 performance_daily。
- 已验证每日复盘同一用户/组合/日期唯一、单笔复盘一笔成交唯一、日度绩效同一组合/日期/归因类型唯一、月度复盘同一用户/组合/年月唯一。
- 已验证删除成交级联删除单笔复盘和错误复盘，删除组合级联删除复盘、回撤和日度绩效。
- 已实现每日复盘 upsert、单笔复盘 upsert、错误复盘创建和每日复盘列表服务。
- 已验证每日复盘默认模板、当前用户隔离、成交归属校验和复盘审计日志。
- 已实现收益归因计算。
- 已实现日度绩效记录服务，收益率按 `ending_equity - beginning_equity - cash_flow` 除以期初权益计算。
- 已实现月度复盘聚合服务，汇总交易日数、收益率、已实现盈亏、未实现盈亏、费用、总盈亏和错误分类计数。
- 已实现复盘模板。
- 已实现月度报告生成基础服务。
- 已开放认证后复盘 API：每日复盘列表和 upsert、单笔复盘列表和 upsert、错误复盘创建、日度绩效查询、月度复盘生成。

前端任务：

- 已实现复盘中心 `/reviews`，支持每日复盘表单、历史每日复盘、单笔复盘表单和最近单笔复盘。
- 已完成复盘中心小整理：每日/单笔复盘使用当前本地日期，月报使用当前本地年月，支持组合切换和当前组合最近成交下拉选择。
- 已实现收益和归因页 `/performance`。
- 已实现月度报告生成入口。

测试：

- 已验证创建和更新每日复盘、单笔复盘、错误复盘。
- 已验证单笔复盘只能关联当前用户自己的成交。
- 已验证收益计算、归因合计可对账和月报生成。
- 已验证前端每日复盘、单笔复盘、收益归因摘要和月报生成入口。
- 收口验证已通过：API pytest、Ruff、mypy、Alembic 0011 -> 0009 -> 0011、Web tests、lint、typecheck、build、`/reviews` HTTP 200、`/performance` HTTP 200。
- M11 polish 验证已通过：`review-center.test.tsx` 6 passed、Web Vitest 19 个测试文件 60 passed、lint、typecheck、build。

完成标准：

- 用户可以完成单笔和每日复盘，并生成月度收益归因报告。

## 16. 里程碑 12：券商适配和小资金实盘

状态：已本地合并到 `main`，并作为 `v0.13.0` 小资金实盘准备发布点。合并提交 `f5610a4`。详细实施计划见 `docs/superpowers/plans/2026-05-17-milestone-12-broker-adapter.md`；第一切片已完成 broker connection、credential metadata、safety switch 存储模型和 Alembic 迁移 `20260517_0012_broker_adapter.py`；第二切片已完成 adapter 标准请求/结果合约和 `PaperBrokerAdapter` 幂等提交；第三切片已完成实盘安全门服务；第四切片已完成订单提交接入安全门和 Paper Adapter；第五切片已完成 Broker 状态和安全开关 API；第六切片已完成小资金实盘前置 UI；第七切片已完成完整验证、迁移回滚验证、`/brokers` HTTP 冒烟和收口文档。

目标：在严格安全门后接入真实券商并进行小资金实盘试运行。

前置条件：

- 里程碑 0-11 完成。
- 备份和恢复演练完成。
- 紧急停止完成。
- 风控和订单测试通过。
- 模拟交易记录经过复盘。

已完成范围：

- 已实现券商连接、凭证密文引用和安全开关基础存储模型。
- 已验证同一用户下 broker type/environment 唯一、同一连接下 credential key 唯一、safety switch 默认关闭和组合删除级联。
- 已实现 `BrokerOrderRequest`、`BrokerOrderResult`、`BrokerAccountSnapshot` 和 `PaperBrokerAdapter`。
- 已验证 paper adapter 按 `client_order_id` 幂等提交，不生成真实成交，M9 模拟成交链路保持可用。
- 已实现实盘安全门服务，覆盖 live trading 默认关闭、全局/组合/adapter 紧急停止、单笔额度和标的白名单。
- 已验证安全门检查写 `broker.safety_check` 审计日志，保存触发规则和订单上下文。
- 已实现订单提交接入安全门和 Paper Adapter，默认 simulated 路径保持兼容。
- 已验证 paper 提交默认阻断、安全门通过后创建 submitted 订单、BLOCK 写 `orders.submit_blocked` 且不创建订单、重复 idempotency key 不重复提交 adapter。
- 已开放认证后 Broker 状态和安全开关 API：`GET /api/v1/brokers/status`、`GET /api/v1/brokers/safety-switches`、`POST /api/v1/brokers/safety-switches`。
- 已验证未登录拒绝、状态摘要、安全开关 upsert 和审计日志。
- 已实现认证后 `/brokers` 页面，展示 live trading 开关、紧急停止、券商连接和安全开关列表。
- 已将“券商”加入认证后导航，并验证 Web tests、lint、typecheck、build 和本地 `/brokers` HTTP 200。
- 已完成 M12 收口验证：API pytest、Ruff、mypy、Alembic `20260517_0012` 到 `20260517_0011` 回滚/升级、Web Vitest、lint、typecheck、build、`/brokers` HTTP 200 和 `git diff --check` 均通过。
- 已完成合并后验证：API pytest、Ruff、mypy、Alembic upgrade head、Web Vitest、lint、typecheck、build 和 `git diff --check` 均通过。
- 已准备 `v0.13.0` 发布标签，发布含义限定为“小资金实盘准备”，不代表真实券商下单已开放。

后续后端待办：

- 实现券商凭证加密存储；当前 M12 只落地凭证密文引用和脱敏提示，不保存真实密钥明文。
- 实现第一个真实 `BrokerAdapter`；必须先通过 sandbox/mock 合约测试，不直接开放生产下单。
- 实现账户、现金、持仓只读同步；同步必须幂等、可审计、可重试。
- 实现订单状态同步；根据 broker order id 拉取状态并映射内部订单状态机。
- 完善真实订单提交接口；默认关闭，必须经过 live trading 配置、安全门、紧急停止和人工确认。
- 完善实盘权限模型；区分模拟、sandbox、production 和高风险操作权限。

后续前端待办：

- 券商连接设置。
- 券商同步状态。
- 紧急停止控制。
- 实盘订单额外提示。
- 实盘和模拟环境明显区分。

后续测试待办：

- 券商适配器 mock 或 sandbox 合约测试。
- 凭证加密和脱敏。
- 紧急停止阻断提交。
- 实盘开关默认关闭。
- 订单状态同步幂等。
- 移动端高风险限制。

完成标准：

- 小资金实盘可以被明确开启，并且可以立即停止。

## 17. 横向工作流

### 17.1 API 类型共享

当 API 超出健康接口后，引入类型生成流程：

```text
FastAPI OpenAPI
  -> TypeScript client
  -> 前端 API 层
```

### 17.2 审计日志

里程碑 1 开始引入审计，后续逐步覆盖：

- 登录和退出。
- 会话撤销。
- 角色变化。
- 策略变化。
- 市场规则变化。
- 数据源变化。
- 风控规则变化。
- 风控检查。
- 订单批准、拒绝、提交、撤销。
- 券商凭证变化。
- 紧急停止变化。

### 17.3 后台任务

后台任务逐步具备：

- 任务表。
- 任务状态。
- 重试策略。
- 锁。
- 日志。
- 指标。
- UI 状态。

### 17.4 数据质量

每次数据采集后运行：

- 缺失交易日。
- 重复行情。
- OHLC 异常。
- 成交量异常。
- 涨跌幅异常。
- 停牌不一致。
- 跨数据源差异。
- 数据过期。

### 17.5 文档

每个里程碑更新：

- API 文档。
- schema 变化时更新数据字典。
- runtime 变化时更新部署文档。
- 新增测试套件时更新测试文档。
- 新增规则类型时更新市场规则文档。
- 所有解释性文档使用中文；代码、命令、路径、字段名、API 路径和第三方技术名可保留英文。

## 18. 推荐实施顺序

推荐顺序：

```text
M0 工程基础
M1 登录注册和布局
M2 市场主数据和规则
M3 行情数据和质量检查
M4 自选股和股票画像
M5 新闻公告
M6 策略和信号
M7 回测
M8 组合和风控
M9 订单模拟
M10 生产部署
M11 复盘和归因
M12 小资金实盘
```

如果策略信号需要更早验证，M6 可在 M5 最小闭环后立即进入。如果需要家庭服务器无人值守运行，M10 可以提前。

## 19. 里程碑 10 生产部署收口状态

当前进度：

```text
M10 任务 1 生产 Docker 镜像基线已完成：API 使用生产依赖同步和 uvicorn 启动，Web 使用 next build + next start，多阶段 Dockerfile 和 .dockerignore 已落地。
构建验证：wealth-quant-api:m10-smoke 和 wealth-quant-web:m10-smoke 均已通过 docker build；Web 构建按当前 npm workspace 依赖提升布局只复制根 node_modules。
M10 任务 2 生产 Compose 和环境变量模板已完成：已创建 compose.prod.yml 与 .env.production.example，默认只发布 Caddy 80/443，ClickHouse、MinIO、Prometheus、Grafana 通过 profiles 启用。
M10 任务 3 Caddy 生产反向代理已完成：Caddyfile 使用环境变量配置域名，API 域名只公开 /health 和 /api/*，公网 /docs* 返回 404。
M10 任务 4 备份、恢复和健康检查脚本已完成：PostgreSQL 备份/恢复、ClickHouse 备份、MinIO 同步和 API/Web 健康检查脚本已落地，并通过 bash -n 与 dry run 验证。
M10 任务 5 Prometheus 和 Grafana 配置已完成：monitoring profile 具备 Prometheus scrape 配置、Grafana datasource/dashboard provisioning 和 overview dashboard。
M10 任务 6 系统状态 API 和前端状态页已完成：认证后 `/api/v1/system/status` 和 `/system` 页面已落地，展示数据库、备份和部署状态。
M10 任务 7 部署 workflow 已完成：新增 deploy_local.sh dry-run 部署流程和受 GitHub production environment 保护的手动/tag 部署 workflow。
M10 任务 8 收口验证和文档已完成：后端、前端、Docker、Compose、Caddy、Prometheus、Grafana 和 ops 脚本验证均通过。
M10 已本地合并到 main：dafc9a8 合并：里程碑 10 生产部署。
M10 版本标签按 minor = milestone + 1 的规则对应为 v0.11.0，已在本地创建。
```

建议下一轮直接执行：

1. `main`、`v0.10.0`、`v0.11.0`、`v0.12.0` 已推送到 origin。
2. 下一里程碑按推荐顺序进入 M12 券商适配和小资金实盘；进入前先补充 M12 详细计划。

M10 不接真实券商，不开放实盘下单能力；目标是让家庭服务器部署、备份、恢复、监控和健康检查闭环先变得可验证。

## 20. 风险登记

| 风险 | 影响 | 缓解 |
| --- | --- | --- |
| 数据源不稳定 | 信号和回测不可靠 | provider 健康检查、多源对比、质量评分、来源版本。 |
| 市场规则变化 | 回测和订单检查错误 | 规则版本化、生效日期、场景测试。 |
| 过早自动交易 | 资金损失 | L2 人工确认、紧急停止、实盘默认关闭。 |
| 家庭服务器故障 | 数据丢失或服务中断 | 自动备份、恢复演练、监控告警。 |
| 策略层过早复杂化 | 错误自信 | 先做数据、规则、风控、回测。 |
| 移动端误操作 | 错误订单 | 高风险限制、二次确认、审计。 |

## 21. 里程碑跟踪模板

```markdown
## 范围
- 

## 后端
- 

## 前端
- 

## 数据 / 迁移
- 

## 测试
- 

## 文档
- 

## 完成定义
- 
```
