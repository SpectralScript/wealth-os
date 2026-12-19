# WealthOS

WealthOS 是面向个人投资者的专业投资管理工作台。它把可信数据、投资研究、量化分析、组合、风险、投资决策、外部手工执行事实和复盘组织为可追溯、可复现、可恢复的闭环。

WealthOS 负责策略上架、账户授权、实盘运行、任务和审计。量化核心、研究和历史回测由独立的 `wealth-quant` 工程提供。按系列查阅[策略总目录](strategies/README.md)和[代码与数据分工](docs/development/strategy-series.md)。

## 从这里开始

| 目标 | 入口 |
| --- | --- |
| 按操作场景了解功能取舍 | [功能取舍与使用路径](docs/project/wealth-os-product-workflows.md) |
| 理解产品定位与模块 | [平台总览](docs/overview/wealth-os-platform.md) |
| 确认产品永久边界 | [产品边界](docs/overview/product-boundaries.md) |
| 理解完整投资闭环 | [投资管理工作流](docs/overview/investment-workflow.md) |
| 理解功能和事实归属 | [系统功能架构](docs/overview/system-function-architecture.md) |
| 理解运行时和技术边界 | [系统架构](docs/overview/system-architecture.md) |
| 查看当前代码状态 | [当前状态](docs/project/status.md) |
| 查看开发结项与发布条件 | [WealthOS 开发计划与结项](docs/project/wealth-os-development-plan.md) |
| 启动开发环境 | [本地开发](docs/development/local-development.md) |
| 运行测试 | [测试指南](docs/development/testing.md) |
| 查找全部文档 | [文档中心](docs/README.md) |

## 产品闭环

```text
可信数据
  -> 研究证据与假设
  -> 可复现量化结果
  -> 组合与风险
  -> 调整建议
  -> 用户投资决策
  -> 外部手工执行
  -> 事实导入与对账
  -> 复盘与改进
```

WealthOS 不替代用户决策，不处理券商登录或验证码，不调用券商写接口，也不自动下单。AI 只生成带来源的候选内容，确定性金额、收益和风险由代码计算。

## 仓库结构

```text
apps/api/        FastAPI API、应用用例、领域模型、迁移与测试
apps/web/        Next.js 前端、业务工作区与测试
packages/        WealthOS 自有的受限 SDK 和共享契约；量化核心不在此处
infra/           容器、监控、备份和部署资源
scripts/         统一开发、测试和运维入口
docs/            当前权威文档；历史通过 Git 查询
```

量化核心位于兄弟工程 `../wealth-quant`。两个工程分别维护依赖、版本、测试和发布；跨工程只通过 WealthQuant 公开 Python API、CLI、manifest 和制品协作。

## 快速启动

需要 Docker Engine 与 Docker Compose v2：

```bash
cp .env.development.example .env.development
./scripts/wealth-os development build
./scripts/wealth-os development up
```

默认入口：

- Web：`http://localhost:3000`
- API：`http://localhost:8000`
- OpenAPI：`http://localhost:8000/docs`

常用命令：

```bash
./scripts/wealth-os development ps
./scripts/wealth-os development logs
./scripts/wealth-os development down
./scripts/wealth-os test run all
./scripts/wealth-os test verify
```

完整说明见[本地开发](docs/development/local-development.md)和[部署手册](docs/operations/deployment.md)。

## 安全底线

- 真实券商写入与自动交易必须保持不可用；历史环境变量和代码不代表产品支持。
- 高风险导入、迁移、恢复和发布必须预览、确认、审计并可回滚。
- 真实密钥、数据库密码、数据源 token 和个人资料不得进入 Git、前端变量或日志。
- AI 不得直接修改事实、金额、风险结果或批准状态。
- production 切换必须有明确目标、备份点、维护窗口和用户授权。

文档、界面文案、日志、错误提示、测试描述和协作说明默认使用中文；技术标识保留英文。
