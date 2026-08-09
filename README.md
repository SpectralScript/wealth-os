# WealthOS：WealthAtlas 核心数字运行平台

WealthOS 是 WealthAtlas 的核心数字运行平台，面向个人长期、中低频证券投资，当前聚焦 A 股与港股通。它以通用 `WorkflowRun` 承载 WealthAtlas 十一条工作流，把 WealthData、研究、WealthQuant、组合、风险、决策、人工执行记录与复盘组织成可追溯、可恢复、可审计的闭环。

WealthQuant 继续作为 WealthOS 的量化功能模块，保留现有因子、实验、回测、策略、信号和量化归因能力。WealthOS 不替代 WealthAtlas 规则、Zotero 原始来源、Obsidian 中人的理解或 Human 的最终判断，也不承诺收益，不提供自动下单或券商写接口。

平台当前按 `WA-ARCH-20260809-04 / WA-OPS-20260809-11` 对齐 WealthAtlas。每个 WorkflowRun 都记录对象、来源与版本、实际执行者、人工确认、正式结果位置、写入与回读状态，以及唯一下一步。

## 从这里开始

| 目标 | 入口 |
| --- | --- |
| 进入十一条工作流运行中心 | Web `/workflows` |
| 理解 WealthOS 与 WealthAtlas 的边界 | [产品边界](docs/overview/product-boundaries.md) |
| 理解 WealthQuant 在 WealthAtlas 中的地位和客观门禁 | [产品边界](docs/overview/product-boundaries.md#与-wealthatlas-主体系的集成边界) |
| 了解长期产品定位和安全边界 | [产品边界](docs/overview/product-boundaries.md) |
| 理解每日、每周和周期投资闭环 | [投资决策工作流](docs/overview/investment-workflow.md) |
| 理解功能分层和前后端职责 | [系统功能架构](docs/overview/system-function-architecture.md) |
| 理解目标运行时与技术架构 | [系统架构](docs/overview/system-architecture.md) |
| 查看目标架构的渐进实施顺序 | [路线图](docs/project/roadmap.md) |
| 首次启动开发环境 | [本地开发](docs/development/local-development.md) |
| 查看当前完成情况和工作重点 | [当前状态](docs/project/status.md) |
| 运行测试或准备发布 | [测试指南](docs/development/testing.md) |
| 查找全部文档 | [文档中心](docs/README.md) |

## 核心闭环

```text
DataHub 数据接入与治理
  -> 可复现研究与策略验收
  -> 信号与目标组合
  -> 再平衡建议
  -> 组合与订单风控
  -> 人工审批
  -> simulated / paper 执行
  -> 对账、绩效归因与复盘
```

以上闭环已经具备可日常演练的 simulated/paper 主链，包括目标组合、正式再平衡、隔离研究 Worker、订单预占、部分成交、两阶段撤单和自动账户对账。真实交易的供应商白名单仅包含 QMT（miniQMT）和 PTrade，两条路径尚未完成生产接入；IBKR、富途及其它 Gateway 不属于真实交易支持范围。建设顺序见[路线图](docs/project/roadmap.md)，准确边界见[当前状态](docs/project/status.md)。

## 仓库结构

```text
apps/api/        FastAPI 后端、领域服务、迁移与测试
apps/web/        Next.js 前端、工作流页面与测试
docs/            分层文档体系
infra/           Docker、Caddy、监控与备份资源
scripts/         统一运行、验证和运维脚本
packages/        共享包预留目录
```

## 快速启动

需要 Docker Engine 与 Docker Compose v2。可选复制本地配置；不复制时使用安全的 development 示例值：

```bash
cp .env.development.example .env.development
./scripts/wealth-os development build
./scripts/wealth-os development up
```

默认入口：

- Web：`http://localhost:3000`
- API：`http://localhost:8000`
- API 文档：`http://localhost:8000/docs`

常用命令：

```bash
./scripts/wealth-os development ps
./scripts/wealth-os development logs
./scripts/wealth-os development down
./scripts/wealth-os test run all
./scripts/wealth-os test verify
```

完整环境、数据保留和排障说明见[本地开发](docs/development/local-development.md)与[部署手册](docs/operations/deployment.md)。

## 安全底线

- `BROKER_LIVE_TRADING_ENABLED` 默认且示例配置必须为 `false`。
- `BLOCK` 风控结果不可批准；`WARN` 必须填写原因。
- 非模拟提交必须经过券商适配器、安全门和紧急停止检查。
- 真实密钥、数据库密码、数据源 token 与券商凭证不得进入 Git、前端变量或日志。
- 当前已完成 paper 订单事件、连接级回调验签、账户同步对账和安全阻断；QMT（miniQMT）与 PTrade connector、生产主机演练和实盘运营流程尚未完成，任何遗留 IBKR/Futu 路径都不得用于 production。

## 文档与语言

文档、界面文案、日志、错误提示、测试描述和协作说明默认使用中文；代码标识、路径、命令、环境变量、API 字段、数据库字段、枚举值和第三方技术名保留英文。文档分层、权威来源和维护规则见[文档中心](docs/README.md)。
