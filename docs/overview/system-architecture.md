# 系统架构

类型：稳定设计
状态：维护中
最后核验：2026-07-14
权威范围：运行时拓扑、代码分层、数据存储、外部边界与部署结构

## 架构原则

- 单体优先：在个人系统规模下保持 Next.js Web + FastAPI API 的清晰边界，不提前拆微服务。
- 领域隔离：API 层负责协议，service/engine 负责业务规则，model 负责持久化，不把交易规则散落在页面或路由中。
- 事实可追溯：外部数据、策略版本、回测配置、风控、订单和复盘均保存来源或审计证据。
- 安全失效：缺少配置、数据或安全条件时阻断交易，不以隐式默认继续。
- 环境同构：development、test、staging、production 共用 Compose 基础层和统一管理 CLI。

## 运行时全景

```text
用户 / Chrome
  -> Next.js Web
    -> typed API client
      -> FastAPI /api/v1
        -> 认证与审计
        -> 领域服务与状态机
        -> DataHub provider / raw fetcher / adapter
        -> 策略与回测引擎
        -> 风控与 BrokerAdapter
          -> PostgreSQL（核心业务事实）
          -> Redis（运行时基础能力）
          -> ClickHouse（可选分析存储）
          -> MinIO（可选对象存储）

外部数据源 -> DataHub -> 原始证据 -> 标准化事实
外部券商   <- BrokerAdapter <- 安全门 <- 人工确认

Caddy -> Web / API
Prometheus + Grafana -> 可选监控
备份脚本 -> PostgreSQL / ClickHouse / MinIO
```

## 代码分层

### Web

`apps/web` 使用 Next.js App Router、React、TypeScript、Tailwind CSS、shadcn/ui 和 Vitest。

```text
src/app/                 路由、布局和页面装配
src/features/            领域工作区和业务交互
src/components/layout/   跨页面结构与导航
src/components/ui/       shadcn/ui 基础组件与通用组件
src/lib/                 API client、认证和工具
src/types/               API 契约类型
```

页面只负责展示、输入和明确的用户动作。API 请求集中在 typed client；跨页面业务组合放在 `features`，基础组件不得耦合具体交易流程。UI 约束见[前端 UI 开发规范](../development/frontend-ui.md)。

### API

`apps/api` 使用 FastAPI、Pydantic、SQLAlchemy 2、Alembic、pytest、Ruff 和 mypy。

```text
app/main.py              应用和 router 装配
app/api/v1/              HTTP 协议与鉴权入口
app/schemas/             请求和响应契约
app/services/            领域用例与查询
app/models/              SQLAlchemy 持久化模型
app/datahub/             目录、provider、job、adapter、raw fetcher
app/strategies/          策略协议与内置策略
app/backtesting/         回测执行
app/risk/                风控规则与引擎
app/orders/              订单状态机与 BrokerAdapter
app/cli/                 导入、同步和离线操作
tests/                   自动化测试
```

依赖方向应由协议层指向领域层，再指向持久化或外部适配层。路由不得复制 service 中的业务规则；外部 provider 和 broker 不得绕过适配器直接进入业务流程。

## 数据架构

### PostgreSQL

PostgreSQL 是当前核心事实库，保存认证、市场、DataHub、研究、策略、回测、组合、风控、订单、复盘和券商安全状态。Alembic 是数据库结构的唯一演进机制。

### Redis

Redis 是会话或任务等运行时能力的基础设施，不作为需要长期审计的业务事实来源。

### 可选存储

- ClickHouse：面向更大规模时间序列和分析查询；未启用时不改变现有 API 契约。
- MinIO：面向公告原文、研究附件和其它对象；当前不是核心闭环硬依赖。

## 外部数据边界

所有外部数据必须经 DataHub 接入：

```text
provider catalog
  -> provider config / health
  -> data item catalog / source selection
  -> data job
  -> raw snapshot
  -> adapter normalize
  -> 专用业务表或 data_item_records
  -> quality issue / lineage event
```

专表承载稳定、高频使用的核心事实；通用数据项承载仍在探索或来源差异较大的数据。原始响应与标准化结果之间必须能通过 job、snapshot 和 lineage 追溯。

## 交易执行边界

```text
策略信号
  -> 组合上下文
  -> OrderPlan(draft)
  -> RiskCheck
  -> 人工批准
  -> BrokerAdapter 安全检查
  -> Order(submitted)
  -> 成交或状态回报
  -> 绩效与复盘
```

前端不能直接调用券商；API 不能绕过 `BrokerAdapter`；`paper` 与未来真实 adapter 均受总开关、作用域安全开关、紧急停止和审计约束。

## 部署架构

| 环境 | 用途 | 生命周期 | 对外入口 |
| --- | --- | --- | --- |
| development | 本地热更新开发 | 常驻 | Web 3000、API 8000、PostgreSQL 5432、Redis 6379 |
| test | 隔离自动化验证 | 一次性 | 不发布业务端口 |
| staging | 生产同构验收 | 常驻 | Caddy 80/443 |
| production | 正式运行 | 常驻 | Caddy 80/443 |

`compose.yml` 定义公共核心服务，环境覆盖文件负责差异，`scripts/wealth-quant` 是 Compose 组合和发布流程的唯一入口。具体操作见[部署手册](../operations/deployment.md)。

## 扩展规则

- 新数据源：扩展 provider/raw fetcher/adapter，不在页面或业务 service 直接请求第三方。
- 新市场：先补市场主数据、历史规则和数据质量，再接策略与订单。
- 新策略：版本化源码、参数和依赖数据项；回测保存完整输入快照。
- 新券商：实现 `BrokerAdapter` 合约并先通过 sandbox、只读同步和故障演练。
- 新基础设施：必须说明事实归属、失败语义、备份恢复和是否为核心依赖。

领域对象和不变量见[领域模型](domain-model.md)，当前实现成熟度见[当前状态](../project/status.md)。
