# WealthQuant 技术设计文档

状态：设计基线  
更新时间：2026-05-13  
范围：A 股、H 股中低频个人量化交易系统，未来扩展美股及全球资产

## 1. 目标

WealthQuant Personal Trading System 是一个面向个人长期使用的投资操作系统，不是策略脚本或演示项目。系统目标是把数据、研究、策略、回测、风控、订单、复盘和运维串成可持续迭代的闭环。

工程目标：

- 提升长期复利纪律。
- 控制最大回撤和操作风险。
- 降低数据、规则、执行和情绪造成的错误。
- 让策略、数据、回测、风控、订单和复盘记录可追溯、可复现。
- 让家庭小型服务器具备生产级部署、备份、监控和恢复能力。

系统不承诺收益，不以激进满仓为设计导向。默认交易模式是“系统辅助决策 + 人工确认 + 严格风控”。

## 2. 交易模式

默认业务流：

```text
数据采集
  -> 股票跟踪
  -> 新闻公告跟踪
  -> 策略研究
  -> 回测
  -> 信号生成
  -> 风控检查
  -> 订单草稿
  -> 人工确认
  -> 模拟或实盘执行
  -> 收益归因
  -> 复盘改进
```

交易自动化分级：

- L0：研究模式，只做数据、分析、回测。
- L1：信号建议模式，系统生成建议，人手动处理。
- L2：订单草稿 + 人工确认，第一阶段目标。
- L3：小资金自动执行，需要单独开启。
- L4：正式自动交易，需要经过更严格验证。

在里程碑 12 之前，系统都应按 L2 设计。任何真实券商下单能力都必须默认关闭。

## 3. 非目标

早期系统明确不做：

- 高频交易。
- 绕过交易所、券商、数据源或网站规则。
- 未经风控和审计的自动实盘下单。
- 收益承诺。
- 单体 Notebook 式研究工具。
- 面向公众的 SaaS 平台。

## 4. 核心原则

- 市场规则是配置化数据，不写死在策略里。
- 市场规则必须支持生效日期和历史版本。
- 所有数据源都通过 `DataProvider` 接入。
- 所有券商接口都通过 `BrokerAdapter` 接入。
- 策略必须版本化，并保存参数快照。
- 回测必须可由策略版本、数据版本、市场规则版本、费用模型和撮合模型复现。
- 所有交易相关动作都必须经过风控检查。
- `BLOCK` 风控不允许绕过。
- `WARN` 风控必须填写原因。
- 登录、配置变更、策略变更、风控、订单、券商动作必须写审计日志。
- 前端一套代码同时支持桌面端和移动端。
- 家庭服务器按生产环境对待。

## 5. 总体架构

```text
用户
  -> Next.js Web / PWA
    -> FastAPI API Gateway
      -> 领域服务层
        -> PostgreSQL 业务主库
        -> ClickHouse 分析库
        -> Redis 缓存与任务状态
        -> MinIO 对象存储
        -> DataProvider 数据源适配器
        -> BrokerAdapter 券商适配器
      -> Worker / Scheduler 后台任务
  -> Prometheus / Grafana / Backup 运维层
```

核心边界：

- 前端负责交互、确认、图表、报告和移动端任务流。
- FastAPI 负责认证、业务 API、风控、订单状态机和审计入口。
- Worker 负责数据采集、因子计算、策略运行、回测和报告生成。
- PostgreSQL 保存业务事实。
- ClickHouse 保存高容量时序和分析数据。
- Redis 保存短期状态、锁、缓存和任务进度。
- MinIO 保存原始文件、报告、截图、备份和归档。

## 6. 仓库结构

目标结构：

```text
wealth-quant/
  apps/
    web/        Next.js 前端
    api/        FastAPI 后端
  packages/
    shared-types/
    config/
  infra/
    docker/
    caddy/
    prometheus/
    grafana/
  scripts/
  docs/
  compose.dev.yml
  compose.test.yml
  compose.prod.yml
```

当前里程碑 0 已具备：

- `apps/web`：Next.js 基础界面和 API 健康状态面板。
- `apps/api`：FastAPI 应用、配置和健康接口。
- `infra/docker`：API 与 Web 的早期 Dockerfile。
- `compose.dev.yml`：PostgreSQL、Redis、API、Web 开发服务。
- `.github/workflows/ci.yml`：基础 CI。

## 7. 前端设计

### 7.1 技术栈

- React。
- Next.js App Router。
- TypeScript。
- Tailwind CSS。
- shadcn/ui 组件结构。
- TanStack Query。
- TanStack Table。
- Zustand 或 Jotai。
- React Hook Form。
- Zod。
- ECharts 或 Lightweight Charts。
- Vitest。
- Playwright。

### 7.2 目录分层

```text
src/app              路由、布局、页面元数据
src/components/ui    基础 UI 组件
src/components/layout
src/components/charts
src/components/tables
src/components/forms
src/features         业务功能
src/lib              API client、格式化、认证工具
src/stores           客户端 UI 状态
src/types            API 类型和共享类型
```

### 7.3 页面模块

- 认证：登录、注册、退出、设备和会话。
- 今日驾驶舱：组合状态、待办、风险、信号、新闻。
- 自选股：分组、标签、提醒、备注。
- 股票画像：图表、财务、估值、新闻、公告、信号、复盘。
- 新闻公告：雷达、事件分类、原文归档。
- 策略中心：策略、版本、参数、启停、信号。
- 回测中心：回测配置、报告、交易明细、归因。
- 组合：账户、持仓、现金、仓位、暴露。
- 订单：订单草稿、风控结果、确认、模拟成交、券商状态。
- 风控：规则、告警、暴露、熔断。
- 复盘：每日、单笔、月度、错误、回撤。
- 设置：用户、角色、数据源、券商、系统参数。

### 7.4 桌面端体验

桌面端追求高密度、可扫描：

- 多列驾驶舱。
- 表格筛选、排序、保存视图。
- 图表、新闻、信号、风控并列。
- 回测报告长页面。
- 批量自选股和股票池管理。

### 7.5 移动端体验

移动端追求任务流：

- 今天发生了什么。
- 哪些股票需要关注。
- 哪些信号需要确认。
- 哪些风险需要处理。
- 今天是否需要交易。
- 交易后如何复盘。

移动端订单确认更严格：

- 大额订单必须桌面端确认。
- 高风险订单必须二次验证。
- `BLOCK` 不允许绕过。
- `WARN` 必须填写原因。
- 所有确认写审计日志。

### 7.6 前端数据流

```text
Next.js 页面
  -> feature 组件
    -> TanStack Query
      -> typed API client
        -> FastAPI JSON API
```

实时或准实时数据使用 WebSocket 或 SSE：

- 任务进度。
- 信号生成状态。
- 订单状态。
- 风险告警。
- 数据采集状态。

## 8. 后端设计

### 8.1 技术栈

- FastAPI。
- Pydantic / pydantic-settings。
- SQLAlchemy 2.x。
- Alembic。
- PostgreSQL。
- ClickHouse。
- Redis。
- Celery 或 Dramatiq。
- Airflow，第二阶段按需要引入。
- MinIO。
- pytest、pytest-asyncio、httpx、factory-boy、freezegun。
- Ruff、mypy。

### 8.2 应用结构

```text
app/
  main.py
  core/
    config.py
    security.py
    logging.py
    exceptions.py
  api/v1/
    auth.py
    markets.py
    instruments.py
    data.py
    news.py
    watchlists.py
    strategies.py
    backtests.py
    portfolios.py
    risk.py
    orders.py
    reviews.py
  models/
  schemas/
  repositories/
  services/
  workers/
  integrations/
```

API handler 只负责输入校验、调用服务、返回 schema。策略逻辑、券商逻辑、数据清洗逻辑不能写在路由函数里。

### 8.3 服务边界

- Auth：用户、角色、权限、会话、令牌。
- Market：市场、交易所、日历、交易时段、规则版本。
- Instrument：证券主数据、上市状态、分类、A/H 映射。
- Data：数据源、采集、标准化、质量检查。
- News：爬取、解析、去重、分类、归档。
- Factor：因子定义、版本、计算任务。
- Strategy：策略定义、版本、参数、信号生成。
- Backtest：撮合、费用、滑点、报告。
- Portfolio：账户、持仓、现金、目标仓位、收益。
- Risk：规则、检查、证据、熔断。
- Execution：订单草稿、确认、券商适配、状态同步。
- Review：每日、单笔、策略、回撤、月度复盘。

### 8.4 API 约定

- 业务 API 使用 `/api/v1`。
- `/health` 保留给基础设施健康检查。
- 列表接口支持分页、排序、筛选。
- 写接口返回变更后的资源和审计 ID。
- 交易写接口必须支持幂等键。
- 订单和风控接口必须按状态机转换。
- 错误返回包含 code、message、evidence。

示例：

```json
{
  "error": {
    "code": "CN_A_T_PLUS_1_NOT_SELLABLE",
    "message": "该 A 股今日买入，按 T+1 规则不可卖出",
    "evidence": {
      "buy_date": "2026-05-12",
      "trade_date": "2026-05-12"
    }
  }
}
```

## 9. 数据架构

### 9.1 PostgreSQL

PostgreSQL 是业务事实主库：

- 用户、角色、会话。
- 市场、交易所、证券主数据。
- 策略定义和版本。
- 组合、账户、持仓、现金。
- 订单草稿、订单、成交。
- 风控规则和检查结果。
- 复盘。
- 审计日志。
- 系统配置。

核心表组：

```text
users, roles, user_roles, login_sessions, audit_logs
markets, exchanges, instruments, market_calendars, market_rules
data_providers, ingestion_jobs, data_quality_results
watchlists, watchlist_items
strategies, strategy_versions, signals
portfolios, accounts, positions, cash_movements
order_plans, orders, trades
risk_rules, risk_check_results
daily_reviews, trade_reviews, monthly_reviews
performance_daily
```

### 9.2 ClickHouse

ClickHouse 保存高容量分析数据：

- 日 K、周 K、月 K、分钟 K。
- 因子值。
- 信号历史。
- 回测净值曲线和交易明细。
- 新闻公告特征。
- 组合收益时间序列。

表设计按日期分区，按 market、symbol、date/time 排序。历史修正必须保留来源和采集元数据。

### 9.3 Redis

Redis 用于：

- 登录和限流辅助。
- 任务锁。
- 任务进度。
- 行情快照。
- 驾驶舱短缓存。
- WebSocket/SSE 状态。
- 下单前短期风控缓存。

Redis 不能作为交易、风控、订单和审计的唯一存储。

### 9.4 MinIO

MinIO 保存：

- 公告 PDF。
- 新闻 HTML。
- CSV / Parquet 原始文件。
- 回测报告。
- 图表截图。
- 模型文件。
- 日志归档。
- 备份文件。

对象 key 应包含日期、来源、市场、标的和内容哈希等信息。

## 10. DataProvider 设计

所有数据源必须通过适配器进入系统。

```python
class DataProvider:
    async def get_symbols(self, market: str): ...
    async def get_calendar(self, market: str, start, end): ...
    async def get_daily_bars(self, symbols, start, end): ...
    async def get_minute_bars(self, symbols, start, end, interval): ...
    async def get_fundamentals(self, symbols, fields): ...
    async def get_announcements(self, symbols, start, end): ...
    async def get_news(self, symbols, start, end): ...
```

数据源记录：

- 名称。
- 支持市场。
- 能力范围。
- 字段覆盖。
- 频率限制。
- 优先级。
- 健康状态。
- 最近成功时间。
- 最近失败原因。
- 数据质量评分。

策略不能直接调用外部 SDK。

## 11. 市场规则引擎

市场规则模型：

```python
class MarketRuleSet:
    market: str
    exchange: str
    effective_from: date
    effective_to: date | None
    rules: dict
    source: str
```

规则类型：

- 交易日历。
- 交易时段。
- T+0 / T+1 / T+2。
- 每手股数。
- 最小报价单位。
- 涨跌幅限制。
- 停复牌。
- 退市。
- 港股通 / 沪深港通资格。
- 手续费和税费。
- 币种和汇率。

回测和订单风控必须按交易日期选择当时有效的规则版本。

## 12. 策略和因子设计

### 12.1 因子版本

因子定义：

```text
factor_code
factor_name
formula
version
valid_from
valid_to
created_at
```

公式变化必须创建新版本，不能覆盖历史定义。

### 12.2 策略版本

策略包含：

- 策略代码和名称。
- 说明。
- 适用市场。
- 股票池。
- 买入规则。
- 卖出规则。
- 仓位规则。
- 风控规则。
- 参数。
- 版本。
- 状态。
- 回测记录。
- 模拟或实盘记录。
- 停用条件。

信号必须包含策略版本、置信度、目标仓位、理由、风险提示和过期时间。

## 13. 回测设计

回测必须模拟：

- 交易日历和交易时段。
- T+1 / T+0。
- 涨跌停。
- 停牌。
- 退市。
- 每手股数。
- 最小交易单位。
- 手续费、印花税、平台费。
- 滑点。
- 成交量约束。
- 分红、配股、拆股、合股。
- 现金冻结。
- 汇率。
- 订单失败。

回测记录必须保存：

- 策略版本。
- 参数快照。
- 数据版本。
- 市场规则版本。
- 费用模型。
- 滑点模型。
- 撮合假设。
- 订单和成交明细。
- 指标和报告文件。

必须建立 golden dataset，用 CI 检测回测引擎行为漂移。

## 14. 风控设计

风控层级：

- 市场级。
- 组合级。
- 策略级。
- 个股级。
- 订单级。
- 数据级。
- 系统级。

风控结果：

- `PASS`：允许。
- `WARN`：可继续，但必须填写原因并审计。
- `BLOCK`：禁止继续。

检查项：

- 单票仓位。
- 行业暴露。
- 市场暴露。
- 策略资金上限。
- 单日和单周亏损。
- 最大回撤熔断。
- T+1 可卖数量。
- 停牌。
- 涨跌停。
- 现金。
- 流动性。
- 财报或重大事件。
- 黑名单。
- 券商连接。
- 数据新鲜度。

风控结果必须保存证据，方便事后复盘。

## 15. 订单与执行设计

订单状态机：

```text
DRAFT
RISK_CHECKING
RISK_PASSED
WAITING_APPROVAL
APPROVED
SUBMITTED
PARTIALLY_FILLED
FILLED
CANCELLED
REJECTED
FAILED
EXPIRED
```

第一阶段只实现订单草稿、风控、人工确认和模拟成交。

券商接口：

```python
class BrokerAdapter:
    async def get_accounts(self): ...
    async def get_positions(self): ...
    async def get_cash(self): ...
    async def submit_order(self, order): ...
    async def cancel_order(self, broker_order_id): ...
    async def get_order_status(self, broker_order_id): ...
    async def get_trades(self, start, end): ...
```

券商适配器默认禁用，必须显式配置、显式开启。

## 16. 组合和收益归因

组合模块支持：

- 多组合。
- 多账户。
- 多市场。
- 多币种。
- 现金管理。
- 持仓管理。
- 策略分仓。
- 目标仓位。
- 风险预算。
- 再平衡。
- 收益时间序列。

收益归因包括：

- 市场贡献。
- 行业贡献。
- 策略贡献。
- 个股贡献。
- 汇率贡献。
- 费用拖累。
- 滑点拖累。
- 现金拖累。

## 17. 复盘设计

复盘是学习机制，不是普通日记。

复盘类型：

- 每日复盘。
- 每周复盘。
- 每月报告。
- 单笔交易复盘。
- 策略复盘。
- 个股复盘。
- 错误复盘。
- 回撤复盘。
- 错过机会复盘。

单笔复盘关联：

- 信号。
- 风控结果。
- 订单草稿。
- 成交或模拟成交。
- 实际结果。
- 错误类型。
- 改进动作。

## 18. 安全设计

### 18.1 用户安全

- 密码哈希。
- 短期 access token。
- refresh token 轮换。
- 会话和设备记录。
- 登录失败限制。
- 角色权限。
- 高风险操作二次验证预留。

### 18.2 交易安全

- 实盘默认关闭。
- 订单必须风控。
- `BLOCK` 不可绕过。
- `WARN` 必须填写原因。
- 大额订单二次确认。
- 移动端限制高风险订单。
- 券商密钥加密存储。
- 实盘前必须有紧急停止。

### 18.3 系统安全

- `.env` 不进 Git。
- 数据库端口不暴露公网。
- MinIO Console 不暴露公网。
- Grafana 不暴露公网或加额外认证。
- Caddy 或 VPN 控制远程访问。
- API 登录和交易接口限流。
- CI secrets 最小权限。

## 19. 可观测性

健康接口：

```text
GET /health
GET /health/db
GET /health/redis
GET /health/clickhouse
GET /health/minio
GET /health/broker
```

监控指标：

- API 延迟和错误率。
- 登录失败次数。
- 数据任务成功率。
- 任务耗时。
- 数据质量问题数量。
- 策略运行耗时。
- 回测运行耗时。
- 风控告警数量。
- 待确认订单数量。
- 券商同步状态。
- 备份成功和失败。

后端日志应使用结构化 JSON。交易、风控和审计日志必须能独立查询。

## 20. 部署设计

目标生产环境：

- 家庭小型服务器。
- Docker Compose。
- Caddy。
- PostgreSQL。
- ClickHouse。
- Redis。
- MinIO。
- Prometheus。
- Grafana。
- Backup 服务。

推荐访问模式：

```text
局域网访问
  -> VPN / Tailscale
    -> 公网 HTTPS
```

生产部署流程：

```text
CI 测试
  -> 构建镜像
  -> 推送镜像仓库
  -> 手动部署批准
  -> 部署前备份
  -> 拉取镜像
  -> 数据库迁移
  -> 重启服务
  -> 健康检查
  -> 失败回滚
```

## 21. 备份和恢复

备份对象：

- PostgreSQL。
- ClickHouse 关键表。
- MinIO 对象。
- Redis 持久化文件。
- 生产环境变量。
- Caddy 配置。
- 市场规则配置。
- 策略配置。
- 回测报告。

保留策略：

- 7 天每日备份。
- 8 周每周备份。
- 12 个月每月备份。

每月至少做一次恢复演练。没有恢复演练的备份不能视为可靠备份。

## 22. 测试设计

测试层级：

- 纯函数单元测试。
- API 集成测试。
- 回测 golden dataset。
- 数据质量测试。
- 风控场景测试。
- 订单状态机测试。
- 前端组件测试。
- Playwright 桌面和移动端冒烟测试。
- Docker build smoke。

高优先级场景：

- A 股 T+1 不可卖。
- 港股 T+0 可卖。
- 停牌不可交易。
- 涨停无法买入。
- 跌停无法卖出。
- 现金不足阻断。
- 不足一手阻断。
- 单票仓位超限。
- 最大回撤熔断。
- 策略版本变化不影响旧回测复现。

## 23. CI/CD 设计

PR 检查：

- API lint。
- API typecheck。
- API unit test。
- Web lint。
- Web typecheck。
- Web unit test。
- Web build。
- Docker Compose config。

main 或 tag 后续增加：

- 集成测试。
- Playwright smoke。
- Docker image build。
- 镜像扫描。
- Release metadata。
- 手动生产部署批准。

家庭服务器 self-hosted runner 只用于受保护分支或 tag 的部署任务，不运行外部 PR 代码。

## 24. 关键决策

| 决策 | 选择 | 原因 |
| --- | --- | --- |
| 前端框架 | Next.js App Router | 同时支持桌面、移动、报告、未来 PWA。 |
| 后端框架 | FastAPI | 类型友好，API 边界清晰。 |
| 业务库 | PostgreSQL | 适合订单、审计、配置等事务数据。 |
| 分析库 | ClickHouse | 适合行情、因子、回测等时序分析。 |
| 缓存 | Redis | 适合任务状态、锁、快照、限流。 |
| 对象存储 | MinIO | 本地 S3 兼容归档、报告、备份。 |
| 部署 | Docker Compose | 适合个人家庭服务器生产环境。 |
| 交易模式 | 先人工确认 | 降低财务和操作风险。 |

## 25. 待定决策

以下决策推迟到对应里程碑：

- 第一批 A 股和 H 股数据源。
- Celery 还是 Dramatiq。
- Airflow 是否需要提前引入。
- 第一批券商适配器。
- Zustand 还是 Jotai。
- ECharts 和 Lightweight Charts 的具体分工。
- 生产远程访问使用内网、VPN 还是公网 HTTPS。

待定不代表模糊；它们应在真正需要时通过小型技术决策文档确定。

## 26. 文档语言规范

仓库内设计、计划、运维和测试文档默认使用中文。代码、命令、文件路径、API 路径、字段名、类型名、状态枚举和第三方技术名可以保留英文原文。未来新增文档也必须遵守这一规范。
