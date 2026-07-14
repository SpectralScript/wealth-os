# Docker Compose 统一运行架构设计

日期：2026-07-14

## 1. 背景与目标

当前仓库已有开发与生产 Compose、生产 Dockerfile、运维脚本和 GitHub Actions 部署流程，但存在以下问题：

- 开发 Compose 虽然挂载源码，API 和 Web 仍使用生产启动命令，不能可靠热更新。
- 缺少一次性自动测试环境与常驻 staging 环境。
- 构建、启动、测试、迁移、健康检查和部署由多套命令或脚本分别管理。
- CI、本地验证和生产部署未共享同一套入口，存在行为漂移风险。
- 生产部署健康检查默认访问宿主机 `8000` 和 `3000`，但生产 Compose 只公开 Caddy 的 `80/443`。

本次改造的目标是用 Docker Compose 统一管理 development、test、staging、production 四套环境，并提供唯一 Bash CLI 和 Makefile 快捷入口，使本地开发、自动测试、常驻验收及发布部署采用一致且可审查的运行模型。

## 2. 范围

本次改造包括：

- 重组 Compose 文件为公共基础层、环境覆盖层和部署公共层。
- 将 API 与 Web Dockerfile 改为适用于开发、测试和生产的多阶段镜像。
- 提供统一管理 CLI，覆盖配置校验、构建、拉取、启动、停止、日志、执行命令、迁移、测试、健康检查和部署。
- 提供仅作快捷转发的 Makefile。
- 建立四套环境变量示例和真实环境文件加载规则。
- 将本地验证、CI 和部署 workflow 切换到统一入口。
- 更新部署、验证和交接文档。

本次不包括：

- 引入 Kubernetes、Swarm 或其它编排平台。
- 自动回滚镜像或数据库迁移。
- 新增镜像仓库账号、云平台或 secret manager 集成。
- 开启真实券商写入能力。
- 改造现有业务功能。

## 3. 总体架构

### 3.1 Compose 文件分层

Compose 文件按以下职责拆分：

- `compose.yml`：公共基础层，定义 `postgres`、`redis`、`api`、`web` 的公共网络、依赖关系、健康检查、数据卷、镜像和构建上下文。
- `compose.development.yml`：开发覆盖层，选择 development 构建阶段，挂载宿主机源码，启用热更新并发布本地开发端口。
- `compose.test.yml`：一次性测试覆盖层，定义 `api-test`、`web-test` 和临时数据存储策略。
- `compose.deploy.yml`：staging 与 production 共用部署层，定义 Caddy、监控以及可选 ClickHouse、MinIO 服务。
- `compose.staging.yml`：staging 的环境标识及必要的少量覆盖。
- `compose.production.yml`：production 的环境标识及必要的少量覆盖。

管理 CLI 负责根据环境组合文件，调用方不直接维护多组 `docker compose -f` 参数。

### 3.2 环境拓扑

四套环境使用固定且互不冲突的 Compose project name：

| 环境 | Project name | 生命周期 | 对外入口 |
| --- | --- | --- | --- |
| development | `wealth-quant-development` | 常驻、本地开发 | `3000`、`8000`、`5432`、`6379` |
| test | `wealth-quant-test` | 一次性、自动清理 | 不公开业务端口 |
| staging | `wealth-quant-staging` | 常驻、独立服务器 | Caddy `80/443` |
| production | `wealth-quant-production` | 常驻、独立服务器 | Caddy `80/443` |

staging 和 production 部署在不同服务器，使用相同端口和服务拓扑。数据库、Redis、ClickHouse、MinIO、Prometheus 和 Grafana 默认不向公网发布端口。

### 3.3 Dockerfile 分层

API Dockerfile 提供：

- `development`：安装开发依赖，运行 `uvicorn --reload`。
- `test`：安装开发依赖，用于 Ruff、Mypy、Pytest 和迁移验证。
- `production`：只安装生产依赖，以非热更新模式运行 Uvicorn。

Web Dockerfile 提供：

- `development`：安装完整依赖，运行 `next dev`。
- `test`：安装完整依赖，用于 ESLint、TypeScript、Vitest 和构建验证。
- `builder`：生成生产构建产物。
- `production`：只保留生产运行所需文件并运行 `next start`。

staging 与 production 使用相同的 production 构建阶段和运行拓扑。API 镜像可以直接在两套环境复用；Web 的 `NEXT_PUBLIC_API_BASE_URL` 属于构建期配置，因此公开 API 地址不同时需要从同一源码和 Dockerfile 分别构建、标记 Web 镜像。只有公开 API 地址一致时，两套环境才能引用完全相同的 Web 镜像制品。

## 4. 开发环境

development 环境必须满足：

- API 源码从 `apps/api` 挂载到容器内，Uvicorn 监听文件变化并自动重载。
- Web 源码从 `apps/web` 挂载到容器内，Next.js 开发服务器监听文件变化。
- Python 虚拟环境和 Node.js `node_modules` 使用容器内命名卷或匿名卷，避免被宿主机源码挂载覆盖。
- Web 开发环境启用适合 Docker Desktop 的文件轮询配置。
- PostgreSQL 与 Redis 数据使用 development 专属命名卷，日常重启不丢数据。
- `down` 默认保留数据；只有显式传递删除卷参数时才清理开发数据。

## 5. test 与 staging 环境

### 5.1 一次性 test

`test run` 的生命周期为：

1. 校验 test Compose 配置与环境变量。
2. 启动隔离的 PostgreSQL 和 Redis，并等待健康。
3. 根据目标运行 `api-test`、`web-test` 或两者。
4. 汇总退出状态，任一测试容器失败则命令失败。
5. 通过退出 trap 执行 `down --volumes --remove-orphans`，成功和失败都清理测试资源。

测试目标包括：

- `test run api`：运行 API 测试。
- `test run web`：运行 Web 测试。
- `test run all` 或 `test run`：依次运行 API 与 Web 测试。
- `test verify`：运行 API Ruff、Mypy、Pytest，Web ESLint、TypeScript、Vitest、Next.js build，以及管理 CLI 和各环境 Compose 配置验证。

### 5.2 常驻 staging

staging 使用与 production 相同的 production 构建阶段、Caddy 拓扑、健康检查和部署步骤。差异仅来自 `.env.staging` 中的域名、凭据、数据库和镜像版本；是否复用同一 Web 镜像遵循 3.3 节的构建期配置约束。

staging 数据使用 staging 服务器上的独立持久卷，部署或重启不会自动清理。

## 6. 统一管理 CLI

唯一实现入口为：

```bash
./scripts/wealth-quant <environment> <command> [options]
```

环境支持全名和固定简写：

- `development` / `dev`
- `test`
- `staging`
- `production` / `prod`

通用命令：

- `config`：解析并校验最终 Compose 配置。
- `build`：通过 Compose 构建所选环境镜像。
- `pull`：拉取所选环境镜像。
- `up`：启动服务。
- `down`：停止并删除容器和网络，默认保留卷。
- `restart`：重启服务。
- `ps`：显示服务状态。
- `logs [service]`：跟踪全部或指定服务日志。
- `exec <service> <command...>`：在运行中的服务执行命令。
- `migrate`：通过一次性 API 容器执行 `alembic upgrade head`。
- `health`：执行 Compose 状态和应用健康检查。

测试环境专用命令：

- `test run [api|web|all]`
- `test verify`

部署环境专用命令：

- `staging deploy`
- `production deploy`
- `staging deploy --local-build`
- `production deploy --local-build`

通用选项：

- `--profile <name>`：启用一个 Compose profile，可重复提供。
- `--env-file <path>`：显式覆盖默认环境文件，用于 CI 或临时部署。
- `--confirm-production`：允许执行 production 的 `down`、`restart` 等高影响命令。
- `--local-build`：部署时本地构建并禁止拉取镜像。

CLI 对未知环境、未知命令、缺失参数、缺失环境文件、必填变量缺失和 Docker 不可用提供中文错误信息，并以非零状态退出。

## 7. Makefile

Makefile 不实现 Compose 逻辑，只转发常用命令到 `./scripts/wealth-quant`。首批快捷目标包括：

- `dev-config`
- `dev-build`
- `dev-up`
- `dev-down`
- `dev-logs`
- `test`
- `verify`
- `staging-deploy`
- `production-deploy`

profiles、自定义 env file、服务选择等高级用法直接使用 Bash CLI，避免形成第二套参数解析实现。

## 8. 环境变量与镜像

仓库提交以下模板：

- `.env.development.example`
- `.env.test.example`
- `.env.staging.example`
- `.env.production.example`

加载规则：

- development 与 test 优先使用 `.env.development`、`.env.test`；文件不存在时回退到对应 example。
- staging 与 production 必须提供 `.env.staging`、`.env.production`，不得回退到 example。
- `--env-file` 可以覆盖默认选择，但 staging 与 production 仍执行必填变量与弱默认值检查。
- 所有无 `.example` 后缀的环境文件都加入 `.gitignore`。

镜像通过环境文件完整指定：

```dotenv
APP_VERSION=1.2.3
API_IMAGE=ghcr.io/example/wealth-quant-api:1.2.3
WEB_IMAGE=ghcr.io/example/wealth-quant-web:1.2.3
```

默认部署拉取 `API_IMAGE` 和 `WEB_IMAGE`。`--local-build` 使用相同标签在目标服务器构建，然后以 `--pull never` 语义启动，避免意外覆盖本地镜像。

## 9. 可选服务 profiles

部署层保留以下 profiles：

- `analytics`：ClickHouse。
- `object-storage`：MinIO。
- `monitoring`：Prometheus 与 Grafana。

CLI 将重复的 `--profile` 透传给所有相关 Compose 调用，确保配置校验、拉取、构建、启动和状态查询使用相同服务集合。

## 10. 部署流程

staging 与 production 的 `deploy` 按以下顺序执行：

1. 检查 Docker Engine、Docker Compose、真实环境文件和必填变量。
2. 执行最终 Compose 配置校验。
3. 默认拉取指定版本镜像；使用 `--local-build` 时改为 Compose 本地构建。
4. 检测现有 PostgreSQL 服务。存在现有数据库时必须成功备份；首次部署无数据库时明确记录并跳过。
5. 启动 PostgreSQL 与 Redis，并等待健康。
6. 使用新 API 镜像运行一次性数据库迁移。
7. 启动 API、Web、Caddy 及选定 profiles，并等待健康。
8. 检查 Compose 服务健康、容器网络内部 API/Web 端点和 Caddy 对外入口。
9. 输出环境、版本、镜像和容器状态摘要。

任一步骤失败后立即返回非零状态，并保留当前容器、日志、卷及新旧镜像。脚本不自动执行 `down`、镜像回滚或数据库回滚，而是输出对应环境的 `ps`、`logs` 和 `health` 排查命令。

## 11. 健康检查

公共 Compose 为 PostgreSQL、Redis、API 和 Web 定义健康检查，部署层为 Caddy 及可选服务定义健康检查。部署不能依赖未公开的宿主机 `8000` 或 `3000` 端口。

`health` 分为两层：

- 容器层：读取 Compose 服务状态，要求本次启动的核心服务进入 healthy/running 状态。
- 应用层：从容器网络内部访问 API `/health` 和 Web `/`，并按环境文件配置检查 Caddy 入口。

外部域名检查因 DNS 或证书尚未生效而失败时仍视为部署失败，但保留现场供人工判断，不触发自动回滚。

## 12. 安全规则

- staging 与 production 的真实环境文件不得提交 Git。
- JWT、数据库、MinIO、Grafana、TuShare 和券商凭据不得进入镜像 build args 或前端环境变量。
- `BROKER_LIVE_TRADING_ENABLED` 在所有 example 中固定为 `false`，脚本不提供自动开启实盘的快捷参数。
- production 的 `down`、`restart` 等高影响命令要求 `--confirm-production`。
- `deploy` 是明确的发布动作，可在 CI 非交互执行，不额外要求确认参数。
- 日志不得打印完整环境文件或 secret 值。
- 数据库迁移前必须完成适用的备份；首次部署无现有数据库是唯一允许跳过备份的情况。

## 13. CI 与兼容迁移

CI 将调用：

```bash
./scripts/wealth-quant test verify
```

生产部署 workflow 将调用：

```bash
./scripts/wealth-quant production deploy
```

现有 `scripts/ops/deploy_local.sh` 不再保留独立部署逻辑。为降低现有 runner 切换风险，它在一个过渡周期内作为兼容包装器调用新 CLI，并输出迁移提示；文档和 workflow 立即改用新入口。

现有 `compose.dev.yml` 与 `compose.prod.yml` 被新分层文件替代，文档不得继续展示旧命令。

## 14. 测试与验收标准

实现必须覆盖以下自动验证：

- Bash CLI 的环境别名、命令路由、文件组合、env file 选择、profile 透传和 production 保护。
- 默认拉取部署与 `--local-build` 部署生成正确 Compose 调用。
- test 环境在成功和失败时都清理容器及数据卷。
- development 最终配置包含源码挂载、开发启动命令和公开端口。
- test 最终配置包含独立测试服务且不公开业务端口。
- staging 与 production 最终配置包含相同部署拓扑，并分别使用正确 `APP_ENV`。
- API、Web、PostgreSQL、Redis 和 Caddy 均有有效健康检查。
- staging/production 缺失真实 env file、必填 secret 或使用弱示例值时失败。
- `docker compose config` 对四套环境全部通过。
- API 与 Web 原有 lint、typecheck、test 和 build 全部通过。
- GitHub Actions 与部署文档只使用统一 CLI 作为主入口。

## 15. 文档更新

实现完成后同步更新：

- 根 `README.md` 的快速开始与常用命令。
- `docs/operations/deployment.md` 的四环境说明、镜像发布和部署故障处理。
- `docs/operations/verification.md` 的容器化验证入口。
- `docs/planning/handoff.md` 的接手命令。
- `.github/workflows/ci.yml` 与 `.github/workflows/deploy-production.yml`。

文档示例默认使用中文说明，技术标识、命令和环境变量保持英文。
