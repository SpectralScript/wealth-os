# 里程碑 0 工程基础设计

## 目的

里程碑 0 为 WealthQuant 建立可运行的工程基础。它应让仓库从第一天起就像一个长期生产项目，同时避免过早实现策略、券商、回测或真实交易逻辑。

第一阶段范围刻意保持收敛：

- 建立 Web、API、基础设施、脚本和文档的 monorepo 结构。
- 建立可渲染响应式基础界面的 Next.js 前端。
- 建立带类型配置和健康检查的 FastAPI 后端。
- 建立包含 PostgreSQL 和 Redis 的 Docker Compose 开发环境。
- 建立覆盖前后端检查、测试和构建的 CI。
- 建立架构、部署、测试和运维原则文档。

## 推荐方案

使用保守的 monorepo 脚手架：

- `apps/web` 负责 Next.js 应用。
- `apps/api` 负责 FastAPI 应用。
- `infra` 负责 Dockerfile 和服务配置。
- `scripts` 负责本地运维脚本。
- `docs` 负责项目架构和操作指南。

这样可以贴合长期架构，又不会提前创建所有未来子系统的运行时代码。

## 架构

首个可运行系统在开发环境中包含四类服务：

- `web`：Next.js App Router、TypeScript、Tailwind CSS，以及兼容 shadcn/ui 的结构。
- `api`：FastAPI 应用，暴露 `/health`、`/api/v1/health` 和组件健康状态。
- `postgres`：后续 SQLAlchemy/Alembic 集成的业务数据库基础。
- `redis`：后续任务和实时状态使用的缓存与任务状态基础。

前端通过可配置 API base URL 调用后端。后端健康检查响应保持稳定，供 CI、Docker health check 和后续监控复用。

## 前端设计

初始前端不是完整驾驶舱，只需要提供：

- 响应式应用外壳。
- 清晰的 WealthQuant 产品识别。
- 数据、策略、风控、订单和运维等里程碑状态卡片。
- 一个可连接 API 的健康状态面板。

UI 应保持清爽、专业、克制，并适合后续扩展为 shadcn/ui 组件体系。目录应预留 `components/ui`、`components/layout`、`features`、`lib`、`stores` 和 `types`。

## 后端设计

初始后端提供：

- `app/main.py`：FastAPI 应用工厂。
- `app/core/config.py`：Pydantic 配置。
- `app/schemas/health.py`：健康检查响应模型。
- `app/api/v1/health.py`：健康检查端点。
- 健康检查相关 pytest 覆盖。

数据库和缓存检查可以先是配置感知的 stub，但路由结构必须允许后续替换为真实依赖检查而不破坏客户端。

## Docker 设计

开发 Compose 应支持：

- 稳定运行 PostgreSQL 和 Redis。
- 在依赖安装后运行 API 和 Web 服务。
- 使用具名 volume 保存数据库和缓存状态。
- 为低成本、稳定的服务添加健康检查。

生产 Dockerfile 只作为基础存在，生产部署本身留到后续里程碑。

## CI 设计

CI 从实用检查开始：

- Web：安装依赖、lint、typecheck、存在单元测试时运行测试、build。
- API：安装依赖、lint、typecheck、pytest。

工作流使用最小权限。部署、镜像发布和 self-hosted runner 留到后续里程碑。

## 文档

里程碑 0 应包含简洁文档：

- 架构概览。
- 开发环境启动。
- API 约定。
- 部署方向。
- 测试策略。
- 市场规则原则。

文档必须保留产品计划中的核心约束：

- 市场规则版本化并按日期生效。
- 数据源使用 `DataProvider` 抽象。
- 券商使用 `BrokerAdapter` 抽象。
- 策略、信号、订单、风控和审计都必须可版本化或可追溯。
- 真实交易在后续明确里程碑前保持关闭。

## 错误处理

初始实现不应隐藏故障：

- API 健康检查返回明确状态字段。
- 前端健康调用展示加载中、在线、降级或不可达状态。
- Docker 服务使用适合开发环境的重启策略。
- CI 在构建或测试错误时失败。

## 测试

里程碑 0 的最低测试：

- API 健康检查返回预期 schema。
- API 根路径能识别服务。
- Web build 成功。
- CI 配置引用的包管理器和命令与本地一致。

## 不在范围内

里程碑 0 明确不做：

- 认证。
- 行情数据采集。
- SQLAlchemy 模型和迁移。
- ClickHouse 与 MinIO 运行时集成。
- 策略、回测、组合、风控、订单、券商和复盘领域逻辑。
- 生产部署自动化。
- 真实交易或券商连接。

## 完成标准

里程碑 0 完成时应满足：

- 仓库具备计划中的 monorepo 结构。
- API 可以运行并响应健康检查。
- Web 可以运行并渲染基础界面。
- Docker Compose 可以启动本地基础设施。
- CI 可以防护基础回归。
- 文档说明项目后续如何生长。
