# 部署方向

里程碑 0 提供开发用 Docker Compose 和早期 Dockerfile。生产部署会在专门的生产部署里程碑中完成，当前不提前引入复杂部署自动化。

## 开发服务

```bash
docker compose -f compose.dev.yml up postgres redis
```

开发 compose 文件定义：

- `postgres`
- `redis`
- `api`
- `web`

## 生产方向

目标生产环境是家庭小型服务器，使用 Docker Compose、Caddy、GitHub Actions、备份任务和健康检查管理。

生产部署最终必须包含：

- Caddy HTTPS，或仅通过 VPN 访问。
- CI 构建 API 和 Web 镜像。
- PostgreSQL 和 ClickHouse 备份任务。
- Redis 持久化策略。
- MinIO 对象存储。
- Prometheus 和 Grafana。
- 恢复演练脚本。

## 生产镜像基线

M10 第一阶段先把 API 和 Web 镜像切换为生产启动方式：

- API 镜像使用 `uv sync --frozen --no-dev` 安装生产依赖，并通过 `uvicorn app.main:app` 对外提供服务。
- Web 镜像使用多阶段构建，先执行 `npm run build --workspace web`，运行阶段通过 `npm run start --workspace web` 启动 `next start`。
- Docker build context 通过 `.dockerignore` 排除 Git 元数据、本地缓存、Node 依赖、Next 构建产物和本地环境变量文件。

本地镜像构建冒烟命令：

```bash
docker build -f infra/docker/api.Dockerfile -t wealth-quant-api:m10-smoke .
docker build -f infra/docker/web.Dockerfile -t wealth-quant-web:m10-smoke .
```

## 生产 Compose 基线

生产编排入口：

```bash
docker compose -f compose.prod.yml --env-file .env.production.example config
```

生产环境变量从宿主机 `.env.production` 或部署平台注入，仓库只提交 `.env.production.example`。真实密钥、数据库密码、对象存储密码和 Grafana 管理员密码不得提交。

默认 profile 只启动当前核心链路：

- `postgres`
- `redis`
- `api`
- `web`
- `caddy`

可选 profile：

- `analytics`：启用 ClickHouse。
- `object-storage`：启用 MinIO。
- `monitoring`：启用 Prometheus 和 Grafana。

默认公网入口只发布 Caddy 的 `80` 和 `443`。PostgreSQL、Redis、ClickHouse、MinIO、Prometheus 和 Grafana 不直接发布宿主机端口；Grafana 后续应通过 VPN、内网或受保护反代访问。

常用配置检查：

```bash
docker compose -f compose.prod.yml --env-file .env.production.example config
docker compose -f compose.prod.yml --env-file .env.production.example --profile monitoring config
docker compose -f compose.prod.yml --env-file .env.production.example --profile analytics --profile object-storage config
```

## Caddy 反向代理

生产 Caddyfile 使用环境变量注入域名：

- `CADDY_EMAIL`：证书签发联系邮箱。
- `CADDY_WEB_HOST`：Web 前端域名。
- `CADDY_API_HOST`：API 域名。

Web 域名直接反代到 `web:3000`。API 域名只公开 `/health` 和 `/api/*`，并对公网 `/docs*` 返回 404；需要查看 OpenAPI 文档时应通过 VPN 或内网访问 API 服务。

Caddy 配置验证：

```bash
docker run --rm \
  -v "$PWD/infra/caddy/Caddyfile:/etc/caddy/Caddyfile:ro" \
  -e CADDY_EMAIL=admin@example.com \
  -e CADDY_WEB_HOST=quant.example.com \
  -e CADDY_API_HOST=api.quant.example.com \
  caddy:2 caddy validate --config /etc/caddy/Caddyfile
```

## 备份、恢复和健康检查

运维脚本位于 `scripts/ops/`，备份说明位于 `infra/backup/README.md`。

PostgreSQL 备份 dry run：

```bash
BACKUP_ROOT=/tmp/wealth-quant-backups \
POSTGRES_CONTAINER=wealth-quant-postgres-1 \
POSTGRES_DB=wealth_quant \
POSTGRES_USER=wealth_quant \
DRY_RUN=1 \
bash scripts/ops/backup_postgres.sh
```

PostgreSQL 恢复 dry run：

```bash
BACKUP_FILE=/tmp/wealth-quant-backups/postgres/example.sql.gz \
POSTGRES_CONTAINER=wealth-quant-postgres-1 \
POSTGRES_DB=wealth_quant_restore \
POSTGRES_USER=wealth_quant \
DRY_RUN=1 \
bash scripts/ops/restore_postgres.sh
```

ClickHouse 备份和 MinIO 同步 dry run：

```bash
DRY_RUN=1 bash scripts/ops/backup_clickhouse.sh
DRY_RUN=1 bash scripts/ops/sync_minio.sh
```

部署后健康检查：

```bash
API_HEALTH_URL=http://localhost:8000/health \
WEB_HEALTH_URL=http://localhost:3000 \
bash scripts/ops/healthcheck.sh
```

## 监控配置

启用监控 profile：

```bash
docker compose -f compose.prod.yml --env-file .env.production --profile monitoring up -d prometheus grafana
```

Prometheus 配置位于 `infra/prometheus/prometheus.yml`，当前包含三个 scrape jobs：

- `prometheus`
- `api-health`
- `web`

Grafana provisioning 位于 `infra/grafana/provisioning/`，默认 datasource 为 `Prometheus`，overview dashboard 位于 `infra/grafana/dashboards/wealth-quant-overview.json`。

当前 dashboard 包含：

- `API Health`
- `Web Reachability`
- `Deployment Notes`
- `Backup Status Notes`

## 系统状态页

认证后前端路由 `/system` 展示系统运行状态，数据来自：

```text
GET /api/v1/system/status
```

该接口需要访问令牌，返回：

- 服务名称、版本、部署环境和检查时间。
- 数据库连接状态。
- 备份状态占位信息。
- 部署状态提示。

当前备份状态尚未接入备份 manifest，状态显示为 `unknown`；后续可以由部署脚本写入备份结果文件，再由系统状态 API 聚合展示。

## 部署 Workflow

生产部署 workflow 位于 `.github/workflows/deploy-production.yml`，触发方式：

- 手动 `workflow_dispatch`。
- 推送 `v0.*` 标签。

workflow 包含两个 job：

- `verify`：运行 API lint/typecheck/test、Web lint/typecheck/test/build 和生产 Compose config。
- `deploy`：依赖 `verify`，使用 GitHub `production` environment，在 self-hosted runner 上执行 `scripts/ops/deploy_local.sh`。

生产 runner 需要配置 GitHub Environment：

- environment 名称：`production`
- 推荐开启 required reviewers。
- secret：`WEALTH_QUANT_PRODUCTION_ENV`，内容为完整 `.env.production` 文件。

本地部署脚本 dry run：

```bash
DRY_RUN=1 bash scripts/ops/deploy_local.sh
```

实际部署流程：

```text
打印当前 git sha
执行 PostgreSQL 备份
docker compose pull
docker compose up -d
在 api 容器内执行 alembic upgrade head
执行 API 和 Web 健康检查
```

## 安全要求

- 真实券商凭据绝不能提交到 Git。
- 数据库、Redis、MinIO Console 和 Grafana 不应直接暴露公网。
- 生产部署前必须有备份和恢复验证。
- 实盘下单能力默认关闭，必须通过显式配置开启。
