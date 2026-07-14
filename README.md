# WealthQuant 个人交易系统

WealthQuant 是一个面向个人长期使用的交易与投资操作系统，服务于 A 股、H 股中低频投资流程，并为后续扩展美股、全球 ETF、基金、债券和多币种资产预留架构空间。

系统目标不是承诺收益，也不是绕过人工判断做无人值守交易；它把数据、研究、策略、回测、组合、风控、订单、复盘和运维串成可审计、可迭代的个人投资闭环。

## 当前状态

- 当前工作分支：`codex/usability-optimization`
- V0 基础框架：已完成，对应 M0-M12 和 `v0.13.0` 小资金实盘准备态
- V1 优化计划：进行中，基于 V0 推进 DataHub、真实数据入口、数据项治理、研究与交易工作流
- 当前安全等级：L2 订单草稿 + 人工确认，向 L3 小资金自动执行做准备
- 明确不包含：真实券商 SDK、真实凭证加密落库、真实账户/持仓同步、生产实盘下单运营流程

真实交易默认关闭。任何非模拟券商提交都必须经过显式配置、人工确认、风控、安全门和紧急停止检查。`BLOCK` 风控结果不允许批准，`WARN` 风控结果必须填写原因。

## 已落地能力

- V0 基础闭环：工程基础、认证会话、市场主数据、行情数据、自选股、新闻公告、策略信号、回测、组合风控、订单模拟、生产部署基线、复盘归因和券商安全门。
- V1 已落地/正在收口的优化切片：DataHub 数据源目录、数据项目录、来源选择、健康检查、任务记录、质量问题、血缘、A 股启动引导、原始抓取快照和通用数据项落库。
- V1 前端工作流：驾驶舱、行情研究、研究中心、交易中心、DataHub 数据项/数据源/运行记录、设置中心、系统状态等认证后页面。
- V0/V1 通用运维：development、test、staging、production 四环境 Compose、多阶段 Dockerfile、统一管理 CLI、Caddy、备份/恢复、健康检查、监控和 GitHub Actions 部署 workflow。

## 仓库结构

```text
apps/
  api/       FastAPI 后端
  web/       Next.js 前端
docs/        当前设计、计划、API、测试、部署、运行手册和交接文档
infra/       Docker、Caddy、Prometheus、Grafana、备份说明
scripts/     本地运维脚本
packages/    后续共享包预留目录
```

## 文档入口

当前文档体系按“总览、计划、参考、运维、前端”分区维护，入口见 [文档中心](docs/README.md)。

高频入口：

- [路线图](docs/planning/roadmap.md)
- [交接指南](docs/planning/handoff.md)
- [开发记录](docs/planning/change-log.md)
- [V0 基础框架](docs/overview/v0-foundation.md)
- [V1 实用化蓝图](docs/overview/v1-blueprint.md)
- [DataHub 运行](docs/operations/datahub.md)
- [API 参考](docs/reference/api.md)

历史逐步实施计划已经合并到计划和记录文档，不再保留为当前事实来源。

## 本地开发

复制可选的本地配置；不复制时会使用安全的 development 示例值：

```bash
cp .env.development.example .env.development
```

构建并启动完整开发环境：

```bash
./scripts/wealth-quant development build
./scripts/wealth-quant development up
```

API 和 Web 源码会挂载到容器内，分别通过 Uvicorn reload 和 Next.js dev 实时反映修改。查看状态和日志：

```bash
./scripts/wealth-quant development ps
./scripts/wealth-quant development logs
```

停止服务默认保留 development 数据卷：

```bash
./scripts/wealth-quant development down
```

一次性测试和完整验证：

```bash
./scripts/wealth-quant test run all
./scripts/wealth-quant test verify
```

常用命令也可通过 `make dev-up`、`make dev-down`、`make test` 和 `make verify` 调用。完整四环境说明见[部署与运行](docs/operations/deployment.md)。

## 健康检查

- `GET /`
- `GET /health`
- `GET /api/v1/health`

健康检查响应结构保持稳定，供 Docker、CI、部署脚本和后续监控复用。

## 文档语言约定

文档默认使用中文说明背景、设计、步骤、测试和运维要求。代码标识、路径、命令、环境变量、API 路径、JSON key、数据库表名、状态枚举和第三方技术名保留英文原文。
