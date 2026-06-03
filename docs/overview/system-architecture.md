# 系统架构

更新时间：2026-06-03

WealthQuant 使用 monorepo 组织前端、后端、基础设施、运维脚本和文档。V0 已经形成基础交易准备闭环；V1 是正在进行中的优化计划，在 V0 上围绕 DataHub、研究中心、交易中心和真实数据入口继续扩展。

## 运行时现状

```text
Next.js Web
  -> typed API client
    -> FastAPI API
      -> SQLAlchemy services
        -> PostgreSQL
        -> Redis
        -> optional ClickHouse
        -> optional MinIO
      -> DataHub providers / raw fetcher / adapters
      -> BrokerAdapter
```

开发环境默认使用 PostgreSQL 和 Redis。生产 Compose 已提供 Caddy、Prometheus、Grafana、ClickHouse 和 MinIO 的可选 profile，但 ClickHouse/MinIO 目前仍属于可选分析和对象存储能力。

版本边界：

- V0：提供认证、市场、行情、自选股、新闻、策略、回测、组合、风控、订单、复盘、部署和券商安全门。
- V1：在 V0 上新增或强化 DataHub、真实数据入口、数据项治理、研究中心、交易中心和设置中心。

## 领域边界

- `DataHub`：V1 核心能力，统一管理数据源、数据项、任务、质量、血缘、原始抓取和通用数据项落库。
- `DataProvider`：行情、公告、宏观和后续外部数据都必须通过数据源适配器或 raw fetcher 进入。
- `MarketRule`：交易日历、交易时段、手数、tick、价格限制等规则必须版本化，并按交易日期选择。
- `StrategyVersion`：策略必须保存版本、参数和运行记录，信号必须可追溯。
- `BacktestRun`：回测必须保存配置快照、权益曲线、交易明细和报告。
- `Portfolio`：组合、账户、现金、持仓和现金流水是风控和订单确认的事实基础。
- `RiskCheck`：交易相关动作必须生成可审计证据，`BLOCK` 不可绕过。
- `OrderPlan`：真实或模拟执行前都必须先形成订单草稿并经过人工确认。
- `BrokerAdapter`：非模拟券商路径必须经过 adapter 合约、安全门和紧急停止。
- `Review`：每日、单笔、错误和月度复盘承接交易后的学习闭环。

## 前端结构

`apps/web` 使用 Next.js App Router、React、TypeScript、Tailwind 和 Vitest：

```text
src/app                 路由、布局和页面
src/components/ui       可复用基础组件
src/components/layout   应用外壳和导航
src/features            业务功能界面
src/lib                 API client 和工具函数
src/types               API 类型
```

前端 UI 开发必须遵循 [UI 组件规范](../frontend/ui-components.md)：页面层优先组合 shadcn-ui / `src/components/ui`，常见控件、表单、反馈、状态、弹层、表格和卡片不在业务页面重复手写。

当前主要页面：

- `/dashboard`
- `/markets`
- `/instruments`
- `/market-data`
- `/watchlists`
- `/news`
- `/strategies`
- `/backtests`
- `/portfolio`
- `/risk`
- `/orders`
- `/performance`
- `/reviews`、`/reviews/[workspace]`
- `/research`、`/research/[workspace]`
- `/trading`、`/trading/[workspace]`
- `/data`、`/data/items`、`/data/sources`、`/data/runs`
- `/brokers`
- `/system`
- `/settings`、`/settings/[workspace]`、`/settings/sessions`

## 后端结构

`apps/api` 使用 FastAPI、Pydantic、SQLAlchemy、Alembic、pytest、Ruff 和 mypy：

```text
app/main.py        FastAPI 应用入口
app/api/v1         版本化 API
app/core           配置和安全
app/db             engine、session、Base
app/models         SQLAlchemy 模型
app/schemas        Pydantic 请求和响应契约
app/services       领域服务
app/datahub        DataHub catalog、provider、job、adapter 和 raw fetcher
app/strategies     策略协议和内置策略
app/backtesting    回测引擎
app/risk           风控引擎
app/orders         订单状态机和券商 adapter 合约
app/cli            导入和同步 CLI
tests              pytest 测试
```

Alembic 迁移目前从 `20260513_0001` 到 `20260531_0017` 单线推进，覆盖认证、市场、行情、自选股、新闻、策略、回测、组合风控、订单、复盘归因、券商准备、DataHub、A 股扩展、数据源选择、原始快照和通用数据项落库。

## 安全和交易约束

- 真实交易默认关闭。
- 非模拟券商提交受 `BROKER_LIVE_TRADING_ENABLED`、安全门和紧急停止约束。
- 安全开关更新需要 `admin` 或 `trader` 角色。
- 订单输入使用枚举约束：`side` 仅 `buy/sell`，`order_type` 仅 `limit/market`。
- `idempotency_key` 不能为空，重复提交返回同一订单。
- 登录、刷新、退出、风控、订单和券商安全动作写审计日志。
- 生产环境不得提交真实密钥、券商凭证、数据库密码或对象存储密码。

## 后续扩展边界

下一阶段需要在不破坏现有边界的前提下补齐：

- CNINFO 公告和公告原文归档。
- 宏观、指数、资金流、行业和海外数据项。
- LLM Gateway、prompt 版本和分析结果审核。
- 券商凭证加密存储。
- 首个真实券商 sandbox/mock adapter。
- 账户、现金、持仓和订单状态只读同步。
- 实盘权限、审批、开关和演练流程。
- 备份 manifest 和系统状态聚合。
