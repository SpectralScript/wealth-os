# 架构概览

WealthQuant 使用 monorepo 组织前端、后端、基础设施、脚本和文档。每个子系统保持清晰边界，方便长期迭代。

## 运行时现状

```text
Next.js Web 应用
  -> FastAPI API
      -> PostgreSQL 基础服务
      -> Redis 基础服务
```

里程碑 0 保持运行时轻量。PostgreSQL 和 Redis 通过 Docker Compose 提供，市场数据、策略、风控、订单等领域模块作为后续边界逐步引入。

里程碑 1 已加入认证、用户、角色、会话、审计日志和受保护前端布局。

## 长期边界

- `DataProvider`：行情、财务、公告和新闻数据都必须通过数据源适配器进入系统。
- `BrokerAdapter`：所有券商连接都必须通过券商适配器进入系统。
- `MarketRuleSet`：市场规则必须版本化，并按生效日期选择。
- `StrategyVersion`：策略必须可由参数、数据和规则快照复现。
- `RiskCheck`：每个交易动作都必须生成可审计的风控证据。
- `OrderPlan`：早期交易流程只生成订单草稿，由用户人工确认后再执行。

## 前端

`apps/web` 使用 Next.js App Router，并保留兼容 shadcn/ui 的目录结构：

- `src/app`：路由、布局和页面。
- `src/components/ui`：可复用 UI 基础组件。
- `src/components/layout`：应用外壳和导航。
- `src/features`：业务功能界面。
- `src/lib`：API client 和工具函数。
- `src/types`：面向 API 的类型。

## 后端

`apps/api` 使用 FastAPI、Pydantic、SQLAlchemy 和 Alembic：

- `app/main.py`：创建 FastAPI 应用。
- `app/api/v1`：版本化 API 路由。
- `app/core`：配置、安全和共享基础设施。
- `app/db`：数据库会话和基础模型。
- `app/models`：SQLAlchemy 数据模型。
- `app/schemas`：Pydantic 请求和响应契约。
- `app/services`：领域服务逻辑。
- `tests`：pytest 测试。

## 设计约束

- 市场规则不能写死在策略或订单逻辑里。
- 所有交易相关动作必须经过风控。
- 真实交易默认关闭。
- 文档说明默认使用中文；代码标识、命令、API 路径和第三方技术名可保留英文。
