# WealthQuant 个人交易系统

WealthQuant 是一个面向个人长期使用的交易与投资操作系统，服务于 A 股、H 股中低频投资流程，并为后续扩展美股、全球 ETF、基金、债券和多币种资产预留架构空间。

当前大版本完成到 M12，对应 `v0.13.0` 小资金实盘准备态。它不是“真实券商自动下单已开放”，而是已经具备从数据、策略、回测、组合、风控、订单草稿、人工确认、模拟成交、复盘、部署到券商安全门的完整准备闭环。

## 当前状态

- 当前主线：`main`
- 当前版本目标：`v0.13.0`
- 当前范围：M0 到 M12
- 发布含义：小资金实盘准备态
- 明确不包含：真实券商 SDK、真实凭证加密落库、券商账户/持仓同步、生产实盘下单运营流程

真实交易默认关闭。任何非模拟券商提交都必须经过显式配置、人工确认、风控、安全门和紧急停止检查。`BLOCK` 风控结果不允许批准，`WARN` 风控结果必须填写原因。

## 已完成能力

- 工程基础：monorepo、Next.js Web、FastAPI API、Docker Compose、CI 基础。
- 认证和会话：注册、登录、刷新、退出、设备会话和受保护路由。
- 市场主数据：市场、交易所、证券、交易日历、交易时段、市场规则版本和 CSV 导入。
- 行情数据：CSV 日 K provider、导入任务、质量检查和行情数据页面。
- 自选股和股票画像：自选股 CRUD、证券详情、最近日 K、关联新闻和信号摘要。
- 新闻公告：新闻公告模型、CSV 导入、只读 API 和新闻雷达页面。
- 策略信号：策略版本、内置策略、信号生成服务、CLI、API 和策略中心。
- 回测：研究回测引擎、回测 API、报告和回测中心页面。
- 组合风控：组合、账户、现金、持仓、风险规则、风险检查和风控页面。
- 订单模拟：订单草稿、风控检查、人工确认、幂等提交、模拟成交和审计。
- 生产部署基线：生产 Dockerfile、Compose、Caddy、备份脚本、健康检查、监控配置和部署 workflow。
- 复盘归因：每日复盘、单笔复盘、错误复盘、日度绩效、月度复盘和收益归因页面。
- 券商准备：Broker 存储模型、Paper adapter、安全门、紧急停止、安全开关 API 和券商状态页面。

## 仓库结构

```text
apps/
  api/       FastAPI 后端
  web/       Next.js 前端
docs/        当前设计、API、测试、部署和交接文档
infra/       Docker、Caddy、Prometheus、Grafana、备份说明
scripts/     本地运维脚本
packages/    后续共享包预留目录
```

## 文档入口

- [当前大版本总结和实施状态](docs/implementation_plan.md)
- [V1 实用化落地蓝图](docs/v1_practicalization_blueprint.md)
- [V1 实施计划](docs/superpowers/plans/2026-05-17-v1-productization.md)
- [开发交接状态](docs/development_handoff.md)
- [架构概览](docs/architecture.md)
- [技术设计文档](docs/technical_design.md)
- [前端 UI 开发规范](docs/frontend_ui_guidelines.md)
- [API 指南](docs/api.md)
- [测试指南](docs/testing.md)
- [部署方向](docs/deployment.md)
- [市场主数据 CSV 导入](docs/market_master_csv.md)
- [市场规则](docs/market_rules.md)

历史执行计划保留在 `docs/superpowers/plans/`，仅作为里程碑实施记录，不再作为当前状态的唯一事实来源。

## 本地开发

安装依赖：

```bash
npm install
uv sync --project apps/api --dev
```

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
npm run dev --workspace web
```

常用检查：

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

## 健康检查

- `GET /`
- `GET /health`
- `GET /api/v1/health`

健康检查响应结构保持稳定，供 Docker、CI、部署脚本和后续监控复用。

## 文档语言约定

文档默认使用中文说明背景、设计、步骤、测试和运维要求。代码标识、路径、命令、环境变量、API 路径、JSON key、数据库表名、状态枚举和第三方技术名保留英文原文。
