# 部署方向

更新时间：2026-05-17
当前范围：M10 生产部署基线已完成，M12 小资金实盘准备态沿用该部署基础

当前仓库已经具备家庭服务器生产部署基线：生产 Dockerfile、生产 Compose、Caddy 反向代理、备份/恢复脚本、健康检查脚本、监控配置和 GitHub Actions 部署 workflow。

## 开发环境

启动 PostgreSQL 和 Redis：

```bash
docker compose -f compose.dev.yml up postgres redis
```

开发 Compose 服务：

- `postgres`
- `redis`
- `api`
- `web`

## 生产镜像

API 镜像：

- 使用 `uv sync --frozen --no-dev` 安装生产依赖。
- 通过 `uvicorn app.main:app` 启动。

Web 镜像：

- 使用多阶段构建。
- 构建阶段执行 `npm run build --workspace web`。
- 运行阶段通过 `npm run start --workspace web` 启动 `next start`。

镜像构建冒烟：

```bash
docker build -f infra/docker/api.Dockerfile -t wealth-quant-api:smoke .
docker build -f infra/docker/web.Dockerfile -t wealth-quant-web:smoke .
```

## 生产 Compose

生产编排入口：

```bash
docker compose -f compose.prod.yml --env-file .env.production.example config
```

仓库只提交 `.env.production.example`。真实 `.env.production` 由宿主机或部署平台提供，不能提交到 Git。

默认 profile 启动：

- `postgres`
- `redis`
- `api`
- `web`
- `caddy`

可选 profile：

- `analytics`：ClickHouse。
- `object-storage`：MinIO。
- `monitoring`：Prometheus 和 Grafana。

默认公网入口只发布 Caddy 的 `80` 和 `443`。PostgreSQL、Redis、ClickHouse、MinIO、Prometheus 和 Grafana 不直接发布宿主机端口。

常用配置检查：

```bash
docker compose -f compose.prod.yml --env-file .env.production.example config
docker compose -f compose.prod.yml --env-file .env.production.example --profile monitoring config
docker compose -f compose.prod.yml --env-file .env.production.example --profile analytics --profile object-storage config
```

## 环境变量

关键变量：

- `APP_ENV=production`
- `APP_VERSION=0.13.0`
- `JWT_SECRET_KEY`
- `CORS_ORIGINS`
- `DATABASE_URL`
- `REDIS_URL`
- `NEXT_PUBLIC_API_BASE_URL`
- `BROKER_LIVE_TRADING_ENABLED=false`
- `CADDY_EMAIL`
- `CADDY_WEB_HOST`
- `CADDY_API_HOST`
- `BACKUP_ROOT`
- `GRAFANA_ADMIN_PASSWORD`

安全要求：

- `JWT_SECRET_KEY` 必须是强随机值。
- 数据库、对象存储、Grafana 和券商凭据不得提交。
- 真实券商写入默认关闭，生产环境也不得默认开启。

## Caddy

Caddyfile 位于 `infra/caddy/Caddyfile`。

行为：

- Web 域名反代到 `web:3000`。
- API 域名公开 `/health` 和 `/api/*`。
- 公网 `/docs*` 返回 404。
- OpenAPI 文档应通过 VPN、内网或受保护入口访问。

验证：

```bash
docker run --rm \
  -v "$PWD/infra/caddy/Caddyfile:/etc/caddy/Caddyfile:ro" \
  -e CADDY_EMAIL=admin@example.com \
  -e CADDY_WEB_HOST=quant.example.com \
  -e CADDY_API_HOST=api.quant.example.com \
  caddy:2 caddy validate --config /etc/caddy/Caddyfile
```

## 备份、恢复和健康检查

运维脚本位于 `scripts/ops/`，备份说明见 `infra/backup/README.md`。

PostgreSQL 备份 dry run：

```bash
DRY_RUN=1 bash scripts/ops/backup_postgres.sh
```

PostgreSQL 恢复 dry run：

```bash
DRY_RUN=1 bash scripts/ops/restore_postgres.sh
```

ClickHouse 和 MinIO：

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

## 监控

启用监控 profile：

```bash
docker compose -f compose.prod.yml --env-file .env.production --profile monitoring up -d prometheus grafana
```

当前监控文件：

- `infra/prometheus/prometheus.yml`
- `infra/grafana/provisioning/datasources/prometheus.yml`
- `infra/grafana/provisioning/dashboards/dashboards.yml`
- `infra/grafana/dashboards/wealth-quant-overview.json`

验证：

```bash
docker run --rm --entrypoint promtool \
  -v "$PWD/infra/prometheus/prometheus.yml:/etc/prometheus/prometheus.yml:ro" \
  prom/prometheus:v3.7.3 check config /etc/prometheus/prometheus.yml
python3 -m json.tool infra/grafana/dashboards/wealth-quant-overview.json
```

## 系统状态页

认证后 `/system` 调用：

```text
GET /api/v1/system/status
```

当前返回：

- 服务名称、版本、环境和检查时间。
- 数据库状态。
- 备份状态占位。
- 部署状态提示。

备份状态尚未接入真实 manifest，当前仍可能显示 `unknown`。下一阶段应由备份脚本写入 manifest，再由系统状态 API 聚合展示。

## GitHub Actions 部署

部署 workflow 位于 `.github/workflows/deploy-production.yml`。

触发方式：

- 手动 `workflow_dispatch`。
- 推送 `v0.*` 标签。

Job：

- `verify`：API lint/typecheck/test、Web lint/typecheck/test/build、生产 Compose config。
- `deploy`：依赖 `verify`，在 GitHub `production` environment 和 self-hosted runner 上执行 `scripts/ops/deploy_local.sh`。

生产 runner 需要：

- GitHub Environment：`production`
- 推荐开启 required reviewers
- Secret：`WEALTH_QUANT_PRODUCTION_ENV`，内容为完整 `.env.production`

本地部署 dry run：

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

## 实盘安全要求

- 生产部署不等于实盘开放。
- `BROKER_LIVE_TRADING_ENABLED` 必须默认保持 `false`。
- 开启任何非模拟券商提交前，必须先完成凭证加密、sandbox adapter、账户同步、订单状态同步和运营审批流程。
- 紧急停止必须可查询、可审计，并能阻断提交。
