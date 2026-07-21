# WealthQuant 个人投资与交易系统

WealthQuant 面向个人长期、中低频证券投资，当前聚焦 A 股与 H 股。系统把数据治理、研究、策略、回测、组合、风控、订单、复盘和运维组织成可审计、可迭代的工作闭环。

系统不承诺收益，也不以无人值守实盘交易为当前目标。真实交易默认关闭；当前稳定边界是 L2“订单草稿 + 风控检查 + 人工确认”。

## 从这里开始

| 目标 | 入口 |
| --- | --- |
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
./scripts/wealth-quant development build
./scripts/wealth-quant development up
```

默认入口：

- Web：`http://localhost:3000`
- API：`http://localhost:8000`
- API 文档：`http://localhost:8000/docs`

常用命令：

```bash
./scripts/wealth-quant development ps
./scripts/wealth-quant development logs
./scripts/wealth-quant development down
./scripts/wealth-quant test run all
./scripts/wealth-quant test verify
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
