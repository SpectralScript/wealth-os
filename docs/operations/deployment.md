# Docker Compose 部署手册

类型：运行手册
状态：维护中
最后核验：2026-07-14
权威范围：部署拓扑、镜像交付、staging/production 发布与故障处理

本手册只描述部署环境。development/test 的启动和验证见[本地开发](../development/local-development.md)与[测试指南](../development/testing.md)。

## 统一入口

```bash
./scripts/wealth-quant <environment> <command> [options]
```

部署相关环境为 `staging` 和 `production`（可简写为 `prod`）。常用命令：

```bash
./scripts/wealth-quant staging config
./scripts/wealth-quant staging pull
./scripts/wealth-quant staging deploy
./scripts/wealth-quant production deploy
./scripts/wealth-quant production ps
./scripts/wealth-quant production logs [service]
./scripts/wealth-quant production health
```

Makefile 的 `staging-deploy` 和 `production-deploy` 只是快捷转发；高级参数直接使用统一 CLI。

## Compose 分层

| 文件 | 职责 |
| --- | --- |
| `compose.yml` | PostgreSQL、Redis、API、Web 公共核心服务 |
| `compose.deploy.yml` | Caddy 和可选 ClickHouse、MinIO、监控拓扑 |
| `compose.staging.yml` | staging 环境覆盖 |
| `compose.production.yml` | production 环境覆盖 |

staging 与 production 部署在独立服务器，使用相同 Caddy 拓扑和 `80/443` 入口。数据库、Redis、ClickHouse、MinIO、Prometheus 和 Grafana 默认只在 Compose 网络中可见。

固定 project name：

```text
wealth-quant-staging
wealth-quant-production
```

完整设计取舍见[Compose 架构档案](../archive/2026-07-14-compose-runtime-architecture.md)。

## 环境文件

部署环境必须提供真实文件，不回退 example：

```text
.env.staging
.env.production
```

建议从模板复制后设置权限：

```bash
cp .env.staging.example .env.staging
chmod 600 .env.staging
```

CLI 会拒绝缺失必填项、示例 secret、过短 JWT key、错误 `APP_ENV`，以及未显式设为 `false` 的 `BROKER_LIVE_TRADING_ENABLED`。字段说明见[配置参考](../reference/configuration.md)。

## 镜像交付

环境文件指定不可变版本镜像：

```dotenv
APP_VERSION=1.2.3
API_IMAGE=ghcr.io/example/wealth-quant-api:1.2.3
WEB_IMAGE=ghcr.io/example/wealth-quant-web:1.2.3
```

默认部署拉取镜像：

```bash
./scripts/wealth-quant staging deploy
./scripts/wealth-quant production deploy
```

仅在明确需要目标机从当前源码构建时使用：

```bash
./scripts/wealth-quant staging deploy --local-build
```

`--local-build` 使用环境文件中的相同 tag，并以 `--pull never` 启动，防止刚构建的镜像被远端覆盖。

API 镜像可跨环境复用。`NEXT_PUBLIC_API_BASE_URL` 在 Next.js build 时固化；公开 API 地址不同时，staging 和 production 必须分别构建 Web 镜像。

## 可选 profiles

- `analytics`：ClickHouse。
- `object-storage`：MinIO。
- `monitoring`：Prometheus 与 Grafana。

`--profile` 可重复传入，并作用于配置、拉取、构建、启动和状态查询：

```bash
./scripts/wealth-quant staging deploy \
  --profile monitoring \
  --profile analytics
```

## 发布流程

`deploy` 按固定顺序执行：

1. 检查 Docker、Compose、环境文件和必填变量。
2. 解析最终 Compose 配置。
3. 拉取镜像，或在 `--local-build` 模式构建。
4. 已存在 PostgreSQL 时执行备份；首次部署明确记录跳过。
5. 启动 PostgreSQL、Redis 并等待健康。
6. 使用新 API 镜像执行 `alembic upgrade head`。
7. 启动 API、Web、Caddy 和选定 profiles。
8. 从容器网络检查 API、Web、Caddy 与服务健康。
9. 输出环境、版本、镜像和容器摘要。

发布前后检查见[发布验收](release-validation.md)，备份要求见[备份与恢复](backup-recovery.md)。

## 高影响操作

production 的 `down` 和 `restart` 要求显式确认：

```bash
./scripts/wealth-quant production down --confirm-production
./scripts/wealth-quant production restart --confirm-production
```

`deploy` 本身是明确发布动作，可供 CI 非交互调用，不额外要求确认参数。

## 失败处理

任一步失败会返回非零状态并保留容器、卷、日志和镜像，不自动 `down`、回滚镜像或回滚数据库。先执行：

```bash
./scripts/wealth-quant <environment> ps
./scripts/wealth-quant <environment> logs
./scripts/wealth-quant <environment> health
```

处置顺序：确认失败阶段，保存日志和版本信息，判断数据迁移是否发生，再决定重试、修复前进或按演练方案恢复。不得在未知数据库状态下直接切换旧镜像。

## GitHub Actions 与兼容入口

CI 使用 `./scripts/wealth-quant test verify`，生产 workflow 使用 `./scripts/wealth-quant production deploy`。production env file 由 GitHub Environment secret 写入 self-hosted runner，并设置为 `600`。

`scripts/ops/deploy_local.sh` 和 `scripts/ops/healthcheck.sh` 仅为过渡包装器；新自动化和人工操作直接使用统一 CLI。
