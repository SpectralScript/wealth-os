# Docker Compose 运行与部署

更新时间：2026-07-14

WealthQuant 使用 Docker Compose 统一管理 development、test、staging、production 四套环境。所有 Compose 文件组合、project name、env file、profiles 和发布步骤都由 `scripts/wealth-quant` 管理，不需要手写多组 `docker compose -f` 参数。

## 统一命令

```bash
./scripts/wealth-quant <environment> <command> [options]
```

环境支持：

- `development` 或 `dev`
- `test`
- `staging`
- `production` 或 `prod`

通用命令：

```bash
./scripts/wealth-quant development config
./scripts/wealth-quant development build
./scripts/wealth-quant development up
./scripts/wealth-quant development down
./scripts/wealth-quant development restart
./scripts/wealth-quant development ps
./scripts/wealth-quant development logs [service]
./scripts/wealth-quant development exec <service> <command...>
./scripts/wealth-quant development migrate
./scripts/wealth-quant development health
```

Makefile 仅提供常用快捷入口：

```bash
make dev-up
make dev-down
make test
make verify
```

## Compose 分层

| 文件 | 职责 |
| --- | --- |
| `compose.yml` | PostgreSQL、Redis、API、Web 公共定义 |
| `compose.development.yml` | 开发镜像、源码挂载、热更新和本地端口 |
| `compose.test.yml` | 一次性 API/Web 测试容器 |
| `compose.deploy.yml` | Caddy、监控、ClickHouse、MinIO 部署拓扑 |
| `compose.staging.yml` | staging 环境覆盖 |
| `compose.production.yml` | production 环境覆盖 |

CLI 使用固定 project name 隔离网络、容器和数据卷：

```text
wealth-quant-development
wealth-quant-test
wealth-quant-staging
wealth-quant-production
```

## development

development 默认使用 `.env.development`；文件不存在时回退到 `.env.development.example`。

```bash
./scripts/wealth-quant development build
./scripts/wealth-quant development up
./scripts/wealth-quant development logs
```

运行特性：

- `apps/api` 挂载到 API 容器，Uvicorn 使用 `--reload`。
- `apps/web` 挂载到 Web 容器，Next.js 使用开发服务器和文件轮询。
- Python `.venv`、Node.js `node_modules` 和 `.next` 使用容器卷，避免宿主机挂载覆盖依赖。
- 默认发布 Web `3000`、API `8000`、PostgreSQL `5432`、Redis `6379`。
- `down` 保留数据卷；如需清空开发数据，显式执行：

```bash
./scripts/wealth-quant development down --volumes
```

## test

test 默认使用 `.env.test`；文件不存在时回退到 `.env.test.example`。

```bash
./scripts/wealth-quant test run api
./scripts/wealth-quant test run web
./scripts/wealth-quant test run all
./scripts/wealth-quant test verify
```

`run` 启动隔离的 PostgreSQL 和 Redis，执行所选测试容器，然后清理容器、网络和测试数据卷。`verify` 进一步执行：

- API Ruff、Mypy、Pytest。
- Web ESLint、TypeScript、Vitest、Next.js build。
- 统一 CLI 测试。
- 四环境 Compose 配置测试。

测试成功或失败都会清理 test 资源。

## staging 与 production

staging 与 production 部署在独立服务器，使用相同 Caddy 拓扑和 `80/443` 端口。数据库、Redis、ClickHouse、MinIO、Prometheus 和 Grafana 默认只在 Compose 网络内可见。

真实环境文件必须存在，不能回退到 example：

```text
.env.staging
.env.production
```

建议从 example 复制到服务器的安全路径后修改，并设置权限：

```bash
cp .env.staging.example .env.staging
chmod 600 .env.staging
```

CLI 会拒绝缺失必填项、示例 secret、短 JWT secret、错误 `APP_ENV`，以及未显式设置为 `false` 的 `BROKER_LIVE_TRADING_ENABLED`。

## 镜像构建与交付

环境文件完整指定镜像：

```dotenv
APP_VERSION=1.2.3
API_IMAGE=ghcr.io/example/wealth-quant-api:1.2.3
WEB_IMAGE=ghcr.io/example/wealth-quant-web:1.2.3
```

目标服务器默认拉取已发布镜像：

```bash
./scripts/wealth-quant staging deploy
./scripts/wealth-quant production deploy
```

需要在目标服务器从当前源码构建时使用：

```bash
./scripts/wealth-quant staging deploy --local-build
./scripts/wealth-quant production deploy --local-build
```

本地构建使用环境文件中的相同镜像标签，并在启动时使用 `--pull never`，避免重新拉取覆盖刚构建的镜像。

API 镜像可以在 staging 与 production 之间复用。Web 的 `NEXT_PUBLIC_API_BASE_URL` 会在 Next.js build 时固化；两套环境的公开 API 地址不同时，应分别构建并标记 Web 镜像。

## 部署步骤

`deploy` 自动执行：

1. 检查 Docker Engine、Docker Compose、真实环境文件和必填变量。
2. 执行最终 Compose 配置校验。
3. 拉取镜像，或在 `--local-build` 模式构建镜像。
4. 检测正在运行的 PostgreSQL；存在时完成备份，首次部署则明确跳过。
5. 启动 PostgreSQL、Redis 并等待健康。
6. 使用新 API 镜像执行 `alembic upgrade head`。
7. 启动 API、Web、Caddy 和已启用 profiles，并等待健康。
8. 从容器内部检查 API、Web 和 Caddy。
9. 输出版本、镜像与 Compose 状态摘要。

任一步失败会返回非零状态并保留容器、数据卷、日志和镜像，不自动执行 `down` 或回滚。排查命令：

```bash
./scripts/wealth-quant production ps
./scripts/wealth-quant production logs
./scripts/wealth-quant production health
```

production 的 `down` 和 `restart` 需要额外确认：

```bash
./scripts/wealth-quant production down --confirm-production
./scripts/wealth-quant production restart --confirm-production
```

`deploy` 本身已经是显式发布动作，可供 CI 非交互调用，不要求确认参数。

## profiles

可选服务：

- `analytics`：ClickHouse。
- `object-storage`：MinIO。
- `monitoring`：Prometheus 与 Grafana。

`--profile` 可重复使用，并会透传给配置、构建、拉取、启动和状态命令：

```bash
./scripts/wealth-quant staging up \
  --profile monitoring \
  --profile analytics
```

## 安全要求

- `.env.staging`、`.env.production` 及其它真实 `.env.*` 不得提交 Git。
- JWT、数据库、对象存储、Grafana、TuShare 和券商凭据不得写入镜像 build args 或前端变量。
- `TUSHARE_TOKEN` 不得写入日志。
- `BROKER_LIVE_TRADING_ENABLED` 默认保持 `false`；生产部署不等于开放实盘。
- 开启任何非模拟券商提交前，必须完成凭证加密、sandbox adapter、账户同步、订单同步与运营审批。

## GitHub Actions

CI 与生产部署使用同一 CLI：

```bash
./scripts/wealth-quant test verify
./scripts/wealth-quant production deploy
```

生产 workflow 从 GitHub Environment secret `WEALTH_QUANT_PRODUCTION_ENV` 写入权限为 `600` 的 `.env.production`，随后在 self-hosted runner 上执行默认拉取部署。镜像发布可以由独立 release workflow 或外部 registry pipeline 完成；目标服务器也可显式选择 `--local-build`。

## 兼容脚本

`scripts/ops/deploy_local.sh` 和 `scripts/ops/healthcheck.sh` 在过渡期保留，但只转发到 `scripts/wealth-quant` 并输出迁移提示。新文档、CI 和运维操作应直接使用统一 CLI。
