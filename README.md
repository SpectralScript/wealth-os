# WealthQuant 个人交易系统

WealthQuant 是一个面向个人长期使用的交易与投资操作系统，服务于 A 股、H 股中低频投资流程，并为后续扩展美股、全球 ETF、基金、债券和多币种资产预留架构空间。

本项目不是策略演示，也不是 Notebook 脚本集合。它的目标是把数据、研究、策略、回测、风控、订单确认、复盘和运维串成一个可持续迭代的个人投资基础设施。

## 文档语言约定

本仓库所有文档默认使用中文编写。未来新增或修改文档时，也应使用中文说明背景、设计、步骤、测试和运维要求。

以下内容可保留英文原文：

- 代码、类型名、函数名、文件路径、环境变量、命令和 API 路径。
- 第三方产品和技术名，例如 `Next.js`、`FastAPI`、`Docker Compose`。
- 协议字段、JSON key、数据库表名和状态枚举。

## 安全立场

真实交易默认关闭。早期里程碑只做研究、模拟、订单草稿、人工确认、审计记录和不可绕过的风控检查。券商连接和小资金自动化属于后续明确里程碑，不能提前混入基础能力。

默认交易模式：

```text
系统辅助决策
+ 人工确认
+ 严格风控
+ 全程审计
```

## 当前工程基础

当前仓库已经建立：

- `Next.js` 前端应用和响应式基础界面。
- `FastAPI` 后端应用、健康检查和认证基础。
- `Docker Compose` 开发环境，包含 PostgreSQL 和 Redis。
- Web 与 API 的基础 CI 检查。
- 架构、API、部署、市场规则、测试和实施计划文档。

## 仓库结构

```text
apps/
  api/       FastAPI 后端
  web/       Next.js 前端
docs/        架构、设计、测试、部署和实施计划文档
infra/       Docker 与反向代理配置
scripts/     本地运维脚本
packages/    后续里程碑预留的共享包
```

## 设计文档

- [技术设计文档](docs/technical_design.md)
- [实施计划](docs/implementation_plan.md)
- [架构概览](docs/architecture.md)
- [API 指南](docs/api.md)
- [市场规则](docs/market_rules.md)
- [测试指南](docs/testing.md)
- [部署方向](docs/deployment.md)

## 本地开发

启动基础设施：

```bash
docker compose -f compose.dev.yml up postgres redis
```

启动 API：

```bash
uv run --project apps/api uvicorn app.main:app --reload
```

启动 Web：

```bash
npm install
npm run dev --workspace web
```

常用检查：

```bash
uv run --project apps/api pytest -q
npm run typecheck --workspace web
npm run build --workspace web
docker compose -f compose.dev.yml config
```

## 健康检查

- `GET /`
- `GET /health`
- `GET /api/v1/health`

健康检查响应结构应保持稳定，供 Docker、CI 和后续监控系统复用。
