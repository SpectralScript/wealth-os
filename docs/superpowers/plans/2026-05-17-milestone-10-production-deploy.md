# 里程碑 10 生产部署 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 让 WealthQuant 可以在家庭服务器上以生产配置运行，并具备部署前备份、部署后健康检查、监控和基础恢复演练能力。

**Architecture:** M10 生产化现有 Docker、Compose 和 Caddy 骨架，不改业务域模型。第一阶段先让当前真实运行依赖 PostgreSQL、Redis、API、Web 和 Caddy 可部署；第二阶段把 ClickHouse、MinIO、Prometheus、Grafana 纳入生产 profile 和运维脚本；第三阶段增加状态页和 GitHub Actions 手动部署门禁。所有生产凭据只通过环境变量或宿主机文件注入，不提交真实密钥。

**Tech Stack:** Docker、Docker Compose、Caddy、PostgreSQL、Redis、ClickHouse、MinIO、Prometheus、Grafana、GitHub Actions、FastAPI、Next.js、pytest、Ruff、mypy、Vitest。

---

## 当前发布状态

```text
当前分支：codex/milestone-10-production-deploy
M9 合并提交：b663385 合并：里程碑 9 订单草稿和模拟交易
本地版本标记：v0.10.0 -> d83b720
远端：origin git@github.com:SpectralScript/wealth-quant.git
推送状态：main 本地领先 origin/main 105 个提交；本计划不自动推送 main 或 v0.10.0
未跟踪文件：.vscode/
```

发布动作单独执行，不混入 M10 代码提交。需要发布时使用：

```bash
git push origin main
git push origin v0.10.0
```

## 文件结构

生产运行：

- Modify: `infra/docker/api.Dockerfile`，从开发镜像改为可生产运行的 API 镜像。
- Modify: `infra/docker/web.Dockerfile`，从 `next dev` 改为 `next build` + `next start`。
- Modify: `apps/web/package.json`，增加 `start` 脚本。
- Create: `.dockerignore`，减少 Docker build context。
- Create: `.env.production.example`，记录生产必需环境变量，不包含真实密钥。
- Create: `compose.prod.yml`，生产 Compose 编排。
- Modify: `infra/caddy/Caddyfile`，支持生产域名、API 反代和压缩。
- Modify: `docs/deployment.md`，记录生产部署流程。

备份、恢复和健康检查：

- Create: `scripts/ops/backup_postgres.sh`。
- Create: `scripts/ops/backup_clickhouse.sh`。
- Create: `scripts/ops/sync_minio.sh`。
- Create: `scripts/ops/restore_postgres.sh`。
- Create: `scripts/ops/healthcheck.sh`。
- Create: `scripts/ops/deploy_local.sh`。
- Create: `infra/backup/README.md`。

监控：

- Create: `infra/prometheus/prometheus.yml`。
- Create: `infra/grafana/provisioning/datasources/prometheus.yml`。
- Create: `infra/grafana/provisioning/dashboards/dashboards.yml`。
- Create: `infra/grafana/dashboards/wealth-quant-overview.json`。

部署 workflow：

- Create: `.github/workflows/deploy-production.yml`。
- Modify: `docs/deployment.md`，记录 GitHub environment、secrets 和 runner 要求。

系统状态页：

- Create: `apps/api/app/api/v1/system.py`。
- Create: `apps/api/app/schemas/system.py`。
- Modify: `apps/api/app/main.py`，注册 system router。
- Create: `apps/api/tests/test_system_api.py`。
- Create: `apps/web/src/types/system.ts`。
- Modify: `apps/web/src/lib/api-client.ts`，增加 system status client。
- Create: `apps/web/src/features/system/system-status.tsx`。
- Create: `apps/web/src/features/system/system-status.test.tsx`。
- Create: `apps/web/src/app/(main)/system/page.tsx`。
- Modify: `apps/web/src/components/layout/main-shell.tsx`，增加“系统”入口。

文档：

- Modify: `docs/testing.md`，记录 M10 验证命令。
- Modify: `docs/implementation_plan.md`，记录 M10 进度。
- Modify: `docs/development_handoff.md`，持续更新分支、提交、验证和下一步。

## 任务 0：发布状态和分支清理

- [x] 确认当前 `main` 头和 `v0.10.0` 标签。
- [x] 确认远端为 `origin git@github.com:SpectralScript/wealth-quant.git`。
- [x] 确认本轮不自动推送 `main` 或 `v0.10.0`。
- [x] 从 `main` 创建 `codex/milestone-10-production-deploy`。
- [x] 更新 `docs/development_handoff.md` 发布状态和当前分支。
- [x] 更新 `docs/implementation_plan.md` 下一步行动为 M10。

验证记录：

```text
git status --short --branch -> ## main...origin/main [ahead 105]，?? .vscode/
git tag --points-at HEAD -> v0.10.0
git remote -v -> origin git@github.com:SpectralScript/wealth-quant.git
git switch -c codex/milestone-10-production-deploy -> created
```

## 任务 1：生产 Docker 镜像基线

**目标：** API 和 Web 镜像使用生产命令启动，不再依赖 dev server。

**Files:**

- Modify: `infra/docker/api.Dockerfile`
- Modify: `infra/docker/web.Dockerfile`
- Modify: `apps/web/package.json`
- Create: `.dockerignore`
- Modify: `docs/deployment.md`

- [x] 写失败检查：确认 Web 镜像当前仍使用 `next dev`

Run:

```bash
rg 'next", "dev"|next dev|npm", "run", "dev' infra/docker/web.Dockerfile
```

Expected:

```text
匹配到当前开发启动命令
```

- [x] 修改 `apps/web/package.json`，增加生产启动脚本

Expected snippet:

```json
{
  "scripts": {
    "dev": "next dev",
    "lint": "eslint . --max-warnings=0",
    "typecheck": "tsc --noEmit",
    "test": "vitest run --passWithNoTests",
    "build": "next build",
    "start": "next start"
  }
}
```

- [x] 修改 `infra/docker/api.Dockerfile`，移除 dev dependency 同步

Expected content:

```dockerfile
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_LINK_MODE=copy

WORKDIR /app

RUN pip install --no-cache-dir uv

COPY apps/api/pyproject.toml apps/api/uv.lock /app/apps/api/
WORKDIR /app/apps/api

RUN uv sync --frozen --no-dev

COPY apps/api /app/apps/api

EXPOSE 8000

CMD ["uv", "run", "--no-dev", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

- [x] 修改 `infra/docker/web.Dockerfile`，使用 `next build` 和 `next start`

Expected content:

```dockerfile
FROM node:22-slim AS deps

ENV NEXT_TELEMETRY_DISABLED=1

WORKDIR /app

COPY package.json package-lock.json /app/
COPY apps/web/package.json /app/apps/web/package.json

RUN npm ci --workspace web

FROM node:22-slim AS builder

ENV NEXT_TELEMETRY_DISABLED=1

WORKDIR /app

COPY --from=deps /app/node_modules /app/node_modules
COPY package.json package-lock.json /app/
COPY apps/web /app/apps/web

RUN npm run build --workspace web

FROM node:22-slim AS runner

ENV NODE_ENV=production \
    NEXT_TELEMETRY_DISABLED=1

WORKDIR /app

COPY --from=builder /app/package.json /app/package-lock.json /app/
COPY --from=builder /app/node_modules /app/node_modules
COPY --from=builder /app/apps/web/package.json /app/apps/web/package.json
COPY --from=builder /app/apps/web/.next /app/apps/web/.next
COPY --from=builder /app/apps/web/public /app/apps/web/public
COPY --from=builder /app/apps/web/next.config.ts /app/apps/web/next.config.ts

EXPOSE 3000

CMD ["npm", "run", "start", "--workspace", "web", "--", "--hostname", "0.0.0.0"]
```

- [x] 创建 `.dockerignore`

Expected content:

```text
.git
.github
.venv
.env
.env.*
!.env.example
!.env.production.example
node_modules
apps/web/.next
apps/web/node_modules
apps/api/.pytest_cache
apps/api/.mypy_cache
apps/api/.ruff_cache
__pycache__
*.pyc
*.db
*.db-journal
docs/_build
```

- [x] 运行镜像构建 smoke

Run:

```bash
docker build -f infra/docker/api.Dockerfile -t wealth-quant-api:m10-smoke .
docker build -f infra/docker/web.Dockerfile -t wealth-quant-web:m10-smoke .
```

Expected:

```text
两个 docker build 均 exit 0
```

验证记录：

```text
rg 'next", "dev"|next dev|npm", "run", "dev' infra/docker/web.Dockerfile -> 匹配旧的 dev 启动命令
docker build -f infra/docker/api.Dockerfile -t wealth-quant-api:m10-smoke . -> exit 0
docker build -f infra/docker/web.Dockerfile -t wealth-quant-web:m10-smoke . -> 首次失败，原因是 npm workspace 依赖提升后不存在 /app/apps/web/node_modules
docker build -f infra/docker/web.Dockerfile -t wealth-quant-web:m10-smoke . -> 移除该 COPY 后 exit 0
```

- [x] 运行常规验证并提交

Run:

```bash
npm run build --workspace web
git diff --check
```

Commit:

```bash
git add .dockerignore apps/web/package.json infra/docker/api.Dockerfile infra/docker/web.Dockerfile docs/deployment.md
git commit -m "部署：生产化 Docker 镜像"
```

验证记录：

```text
npm run build --workspace web -> exit 0，路由列表包含 /orders、/portfolio、/risk、/backtests
git diff --check -> exit 0
```

## 任务 2：生产 Compose 和环境变量模板

**目标：** 提供可审查的生产 Compose 配置，默认暴露 Caddy，不直接暴露数据库、Redis、MinIO Console 或 Grafana 到公网。

**Files:**

- Create: `compose.prod.yml`
- Create: `.env.production.example`
- Modify: `docs/deployment.md`
- Modify: `docs/testing.md`
- Modify: `infra/docker/web.Dockerfile`，增加 `NEXT_PUBLIC_API_BASE_URL` 构建参数，确保生产 API 地址写入 Next.js 构建产物。

- [x] 创建 `.env.production.example`

Expected content:

```text
APP_ENV=production
APP_VERSION=0.10.0
JWT_SECRET_KEY=replace-with-at-least-32-random-bytes
CORS_ORIGINS=https://quant.example.com

POSTGRES_DB=wealth_quant
POSTGRES_USER=wealth_quant
POSTGRES_PASSWORD=replace-with-strong-postgres-password
DATABASE_URL=postgresql+psycopg://wealth_quant:replace-with-strong-postgres-password@postgres:5432/wealth_quant

REDIS_URL=redis://redis:6379/0

NEXT_PUBLIC_API_BASE_URL=https://api.quant.example.com

CADDY_EMAIL=admin@example.com
CADDY_WEB_HOST=quant.example.com
CADDY_API_HOST=api.quant.example.com

BACKUP_ROOT=/backups/wealth-quant
```

- [x] 创建 `compose.prod.yml`

Required services:

```text
postgres, redis, api, web, caddy, clickhouse, minio, prometheus, grafana
```

Required profiles:

```text
clickhouse -> analytics
minio -> object-storage
prometheus/grafana -> monitoring
```

Required behavior:

```text
api depends_on postgres and redis healthchecks
web depends_on api
caddy depends_on web and api
postgres and redis use named volumes
caddy mounts infra/caddy/Caddyfile read-only
grafana and prometheus are not published to host ports by default
```

- [x] 运行 Compose 配置检查

Run:

```bash
docker compose -f compose.prod.yml --env-file .env.production.example config
docker compose -f compose.prod.yml --env-file .env.production.example --profile monitoring config
docker compose -f compose.prod.yml --env-file .env.production.example --profile analytics --profile object-storage config
```

Expected:

```text
三条 config 命令均 exit 0
```

验证记录：

```text
docker compose -f compose.prod.yml --env-file .env.production.example config -> exit 0
docker compose -f compose.prod.yml --env-file .env.production.example --profile monitoring config -> exit 0
docker compose -f compose.prod.yml --env-file .env.production.example --profile analytics --profile object-storage config -> exit 0
docker build -f infra/docker/web.Dockerfile --build-arg NEXT_PUBLIC_API_BASE_URL=https://api.quant.example.com -t wealth-quant-web:m10-compose-smoke . -> exit 0
git diff --check -> exit 0
```

- [x] 提交

```bash
git add compose.prod.yml .env.production.example docs/deployment.md docs/testing.md
git commit -m "部署：增加生产 Compose 配置"
```

## 任务 3：Caddy 生产反向代理

**目标：** Caddy 使用环境变量驱动域名，统一压缩、反代和健康检查路径。

**Files:**

- Modify: `infra/caddy/Caddyfile`
- Modify: `docs/deployment.md`

- [x] 修改 `infra/caddy/Caddyfile`

Expected content:

```caddyfile
{
  email {$CADDY_EMAIL}
}

{$CADDY_WEB_HOST} {
  encode zstd gzip

  reverse_proxy web:3000
}

{$CADDY_API_HOST} {
  encode zstd gzip

  handle /health {
    reverse_proxy api:8000
  }

  handle /api/* {
    reverse_proxy api:8000
  }

  handle /docs* {
    respond "API docs are disabled at the public proxy. Use VPN access." 404
  }

  respond "Not found" 404
}
```

- [x] 运行 Caddy 配置解析

Run:

```bash
docker run --rm -v "$PWD/infra/caddy/Caddyfile:/etc/caddy/Caddyfile:ro" -e CADDY_EMAIL=admin@example.com -e CADDY_WEB_HOST=quant.example.com -e CADDY_API_HOST=api.quant.example.com caddy:2 caddy validate --config /etc/caddy/Caddyfile
```

Expected:

```text
Valid configuration
```

- [x] 运行 Compose config

Run:

```bash
docker compose -f compose.prod.yml --env-file .env.production.example config
```

Expected:

```text
exit 0
```

验证记录：

```text
docker run --rm -v "$PWD/infra/caddy/Caddyfile:/etc/caddy/Caddyfile:ro" -e CADDY_EMAIL=admin@example.com -e CADDY_WEB_HOST=quant.example.com -e CADDY_API_HOST=api.quant.example.com caddy:2 caddy validate --config /etc/caddy/Caddyfile -> exit 0，输出包含 Valid configuration
docker compose -f compose.prod.yml --env-file .env.production.example config -> exit 0
git diff --check -> exit 0
```

- [x] 提交

```bash
git add infra/caddy/Caddyfile docs/deployment.md
git commit -m "部署：配置生产 Caddy 反向代理"
```

## 任务 4：备份、恢复和健康检查脚本

**目标：** 部署前可以执行 dry run，生产环境可以生成 PostgreSQL 备份、同步 MinIO、备份 ClickHouse，并对 PostgreSQL 做测试恢复。

**Files:**

- Create: `scripts/ops/backup_postgres.sh`
- Create: `scripts/ops/backup_clickhouse.sh`
- Create: `scripts/ops/sync_minio.sh`
- Create: `scripts/ops/restore_postgres.sh`
- Create: `scripts/ops/healthcheck.sh`
- Create: `infra/backup/README.md`
- Modify: `docs/deployment.md`
- Modify: `docs/testing.md`

- [x] 创建 `scripts/ops/backup_postgres.sh`

Required interface:

```bash
BACKUP_ROOT=/tmp/wealth-quant-backups \
POSTGRES_CONTAINER=wealth-quant-postgres-1 \
POSTGRES_DB=wealth_quant \
POSTGRES_USER=wealth_quant \
DRY_RUN=1 \
bash scripts/ops/backup_postgres.sh
```

Expected dry-run output includes:

```text
postgres backup dry run
pg_dump
```

- [x] 创建 `scripts/ops/restore_postgres.sh`

Required interface:

```bash
BACKUP_FILE=/tmp/wealth-quant-backups/postgres/example.sql.gz \
POSTGRES_CONTAINER=wealth-quant-postgres-1 \
POSTGRES_DB=wealth_quant_restore \
POSTGRES_USER=wealth_quant \
DRY_RUN=1 \
bash scripts/ops/restore_postgres.sh
```

Expected dry-run output includes:

```text
postgres restore dry run
dropdb
createdb
psql
```

- [x] 创建 `scripts/ops/backup_clickhouse.sh`

Required dry-run output includes:

```text
clickhouse backup dry run
clickhouse-client
```

- [x] 创建 `scripts/ops/sync_minio.sh`

Required dry-run output includes:

```text
minio sync dry run
mc mirror
```

- [x] 创建 `scripts/ops/healthcheck.sh`

Required interface:

```bash
API_HEALTH_URL=http://localhost:8000/health \
WEB_HEALTH_URL=http://localhost:3000 \
bash scripts/ops/healthcheck.sh
```

Expected:

```text
API health OK
Web health OK
```

- [x] 运行 shell 语法和 dry run 验证

Run:

```bash
bash -n scripts/ops/backup_postgres.sh
bash -n scripts/ops/restore_postgres.sh
bash -n scripts/ops/backup_clickhouse.sh
bash -n scripts/ops/sync_minio.sh
bash -n scripts/ops/healthcheck.sh
DRY_RUN=1 bash scripts/ops/backup_postgres.sh
DRY_RUN=1 bash scripts/ops/restore_postgres.sh
DRY_RUN=1 bash scripts/ops/backup_clickhouse.sh
DRY_RUN=1 bash scripts/ops/sync_minio.sh
```

Expected:

```text
所有 bash -n 和 dry run 均 exit 0
```

验证记录：

```text
bash -n scripts/ops/backup_postgres.sh -> exit 0
bash -n scripts/ops/restore_postgres.sh -> exit 0
bash -n scripts/ops/backup_clickhouse.sh -> exit 0
bash -n scripts/ops/sync_minio.sh -> exit 0
bash -n scripts/ops/healthcheck.sh -> exit 0
DRY_RUN=1 bash scripts/ops/backup_postgres.sh -> exit 0，输出包含 postgres backup dry run 和 pg_dump
DRY_RUN=1 bash scripts/ops/restore_postgres.sh -> exit 0，输出包含 postgres restore dry run、dropdb、createdb、psql
DRY_RUN=1 bash scripts/ops/backup_clickhouse.sh -> exit 0，输出包含 clickhouse backup dry run 和 clickhouse-client
DRY_RUN=1 bash scripts/ops/sync_minio.sh -> exit 0，输出包含 minio sync dry run 和 mc mirror
临时 localhost 服务验证 healthcheck.sh -> exit 0，输出 API health OK 和 Web health OK
git diff --check -> exit 0
```

- [x] 提交

```bash
git add scripts/ops infra/backup/README.md docs/deployment.md docs/testing.md
git commit -m "部署：增加备份恢复和健康检查脚本"
```

## 任务 5：Prometheus 和 Grafana 配置

**目标：** 提供可由 `compose.prod.yml --profile monitoring` 启动的监控配置。

**Files:**

- Create: `infra/prometheus/prometheus.yml`
- Create: `infra/grafana/provisioning/datasources/prometheus.yml`
- Create: `infra/grafana/provisioning/dashboards/dashboards.yml`
- Create: `infra/grafana/dashboards/wealth-quant-overview.json`
- Modify: `compose.prod.yml`
- Modify: `docs/deployment.md`

- [x] 创建 Prometheus scrape 配置

Required scrape jobs:

```text
prometheus
api-health
web
```

The `api-health` job should scrape `api:8000/health` through HTTP.

- [x] 创建 Grafana datasource provisioning

Required datasource:

```text
name: Prometheus
type: prometheus
url: http://prometheus:9090
access: proxy
isDefault: true
```

- [x] 创建 overview dashboard JSON

Required panels:

```text
API Health
Web Reachability
Deployment Notes
Backup Status Notes
```

- [x] 运行配置检查

Run:

```bash
docker compose -f compose.prod.yml --env-file .env.production.example --profile monitoring config
```

Expected:

```text
exit 0，输出包含 prometheus 和 grafana services
```

验证记录：

```text
docker compose -f compose.prod.yml --env-file .env.production.example --profile monitoring config -> exit 0，输出包含 prometheus 和 grafana services
docker run --rm --entrypoint promtool -v "$PWD/infra/prometheus/prometheus.yml:/etc/prometheus/prometheus.yml:ro" prom/prometheus:v3.7.3 check config /etc/prometheus/prometheus.yml -> exit 0
python3 -m json.tool infra/grafana/dashboards/wealth-quant-overview.json -> exit 0
git diff --check -> exit 0
```

- [x] 提交

```bash
git add compose.prod.yml infra/prometheus infra/grafana docs/deployment.md
git commit -m "部署：增加监控配置"
```

## 任务 6：系统状态 API 和前端状态页

**目标：** 登录后可以查看 API 健康、应用版本、部署环境、最近备份状态和运维提示。

**Files:**

- Create: `apps/api/app/schemas/system.py`
- Create: `apps/api/app/api/v1/system.py`
- Modify: `apps/api/app/main.py`
- Create: `apps/api/tests/test_system_api.py`
- Create: `apps/web/src/types/system.ts`
- Modify: `apps/web/src/lib/api-client.ts`
- Create: `apps/web/src/features/system/system-status.tsx`
- Create: `apps/web/src/features/system/system-status.test.tsx`
- Create: `apps/web/src/app/(main)/system/page.tsx`
- Modify: `apps/web/src/components/layout/main-shell.tsx`

- [x] 写失败测试：系统状态 API 需要认证并返回部署状态

Expected test shape in `apps/api/tests/test_system_api.py`:

```python
def test_system_status_requires_authentication() -> None:
    with build_api_client() as (client, _):
        response = client.get("/api/v1/system/status")

    assert response.status_code == 401


def test_system_status_returns_runtime_metadata() -> None:
    with build_api_client() as (client, _):
        tokens = register_user(client, "system-status@example.com")

        response = client.get("/api/v1/system/status", headers=auth_headers(tokens))

    assert response.status_code == 200
    payload = response.json()
    assert payload["service"] == "WealthQuant API"
    assert payload["environment"] in {"development", "production", "test"}
    assert payload["database"]["status"] == "ok"
```

Run:

```bash
cd apps/api
uv run pytest tests/test_system_api.py -q
```

Expected:

```text
FAIL because system router does not exist
```

- [x] 实现 system schema 和 router

Required response fields:

```text
service, version, environment, checked_at, database.status, backups.status, deployment.status
```

- [x] 注册 router 并回跑 API 测试

Run:

```bash
cd apps/api
uv run pytest tests/test_system_api.py -q
uv run ruff check app/api/v1/system.py app/schemas/system.py tests/test_system_api.py
uv run mypy app
```

Expected:

```text
tests pass，ruff pass，mypy pass
```

- [x] 写失败测试：前端系统状态页展示 API 结果

Expected test shape in `apps/web/src/features/system/system-status.test.tsx`:

```tsx
it("展示系统状态、备份状态和部署状态", async () => {
  apiMocks.fetchSystemStatus.mockResolvedValue({
    service: "WealthQuant API",
    version: "0.10.0",
    environment: "production",
    checked_at: "2026-05-17T00:00:00Z",
    database: { status: "ok", message: "PostgreSQL reachable" },
    backups: { status: "unknown", message: "No backup manifest yet" },
    deployment: { status: "manual", message: "Manual deployment mode" },
  });

  render(<SystemStatus accessToken="access-token" />);

  expect(await screen.findByText("WealthQuant API")).toBeTruthy();
  expect(screen.getByText("production")).toBeTruthy();
  expect(screen.getByText("No backup manifest yet")).toBeTruthy();
});
```

Run:

```bash
npm run test --workspace web -- src/features/system/system-status.test.tsx
```

Expected:

```text
FAIL because SystemStatus does not exist
```

- [x] 实现前端类型、client、页面和导航入口

Required route:

```text
/system
```

- [x] 回跑前端验证并提交

Run:

```bash
npm run test --workspace web -- src/features/system/system-status.test.tsx
npm run test --workspace web
npm run lint --workspace web
npm run typecheck --workspace web
npm run build --workspace web
```

Commit:

```bash
git add apps/api/app/api/v1/system.py apps/api/app/schemas/system.py apps/api/app/main.py apps/api/tests/test_system_api.py apps/web/src/types/system.ts apps/web/src/lib/api-client.ts apps/web/src/features/system apps/web/src/app/\(main\)/system/page.tsx apps/web/src/components/layout/main-shell.tsx
git commit -m "功能：增加系统状态页"
```

验证记录：

```text
uv run pytest tests/test_system_api.py -q -> 初始失败，/api/v1/system/status 返回 404
npm run test --workspace web -- src/features/system/system-status.test.tsx -> 初始失败，SystemStatus 组件不存在
uv run pytest tests/test_system_api.py -q -> 2 passed
uv run ruff check app/api/v1/system.py app/schemas/system.py tests/test_system_api.py -> All checks passed
uv run mypy app -> Success: no issues found in 83 source files
uv run pytest -q -> exit 0
npm run test --workspace web -- src/features/system/system-status.test.tsx -> 2 passed
npm run test --workspace web -> 54 passed
npm run lint --workspace web -> exit 0
npm run typecheck --workspace web -> exit 0
npm run build --workspace web -> exit 0，路由列表包含 /system
```

## 任务 7：部署 workflow

**目标：** tag 或手动触发后，在受保护 production environment 下执行测试、备份、部署和健康检查。

**Files:**

- Create: `.github/workflows/deploy-production.yml`
- Create: `scripts/ops/deploy_local.sh`
- Modify: `docs/deployment.md`

- [x] 创建 `scripts/ops/deploy_local.sh`

Required flow:

```text
print current git sha
run scripts/ops/backup_postgres.sh
docker compose -f compose.prod.yml --env-file .env.production pull
docker compose -f compose.prod.yml --env-file .env.production up -d
docker compose -f compose.prod.yml --env-file .env.production exec api uv run alembic upgrade head
run scripts/ops/healthcheck.sh
```

`DRY_RUN=1 bash scripts/ops/deploy_local.sh` must print every step without changing services.

- [x] 创建 `.github/workflows/deploy-production.yml`

Required triggers:

```yaml
on:
  workflow_dispatch:
  push:
    tags:
      - "v0.*"
```

Required jobs:

```text
verify: API lint/typecheck/test, Web lint/typecheck/test/build, Compose prod config
deploy: needs verify, environment production, runs-on self-hosted, executes deploy_local.sh
```

- [x] 运行 YAML 和 dry-run 检查

Run:

```bash
bash -n scripts/ops/deploy_local.sh
DRY_RUN=1 bash scripts/ops/deploy_local.sh
git diff --check
```

Expected:

```text
all commands exit 0
```

验证记录：

```text
bash -n scripts/ops/deploy_local.sh -> exit 0
DRY_RUN=1 bash scripts/ops/deploy_local.sh -> exit 0，输出包含 git sha、backup_postgres、docker compose pull、up -d、alembic upgrade head、healthcheck
ruby -e "require 'yaml'; YAML.load_file('.github/workflows/deploy-production.yml')" -> exit 0
git diff --check -> exit 0
```

- [x] 提交

```bash
git add .github/workflows/deploy-production.yml scripts/ops/deploy_local.sh docs/deployment.md
git commit -m "部署：增加生产部署工作流"
```

## 任务 8：M10 收口验证和文档

**目标：** M10 合并前具备可重复验证记录。

**Files:**

- Modify: `docs/deployment.md`
- Modify: `docs/testing.md`
- Modify: `docs/implementation_plan.md`
- Modify: `docs/development_handoff.md`
- Modify: `docs/superpowers/plans/2026-05-17-milestone-10-production-deploy.md`

- [x] 运行完整后端验证

Run:

```bash
cd apps/api
uv run pytest -q
uv run ruff check .
uv run mypy app
uv run alembic upgrade head
```

Expected:

```text
pytest pass，ruff pass，mypy pass，alembic upgrade pass
```

- [x] 运行完整前端验证

Run:

```bash
npm run test --workspace web
npm run lint --workspace web
npm run typecheck --workspace web
npm run build --workspace web
```

Expected:

```text
Vitest pass，lint pass，typecheck pass，Next build pass，路由列表包含 /system
```

- [x] 运行部署验证

Run:

```bash
docker build -f infra/docker/api.Dockerfile -t wealth-quant-api:m10-final .
docker build -f infra/docker/web.Dockerfile -t wealth-quant-web:m10-final .
docker compose -f compose.prod.yml --env-file .env.production.example config
docker compose -f compose.prod.yml --env-file .env.production.example --profile monitoring config
docker compose -f compose.prod.yml --env-file .env.production.example --profile analytics --profile object-storage config
bash -n scripts/ops/backup_postgres.sh
bash -n scripts/ops/restore_postgres.sh
bash -n scripts/ops/backup_clickhouse.sh
bash -n scripts/ops/sync_minio.sh
bash -n scripts/ops/healthcheck.sh
bash -n scripts/ops/deploy_local.sh
DRY_RUN=1 bash scripts/ops/backup_postgres.sh
DRY_RUN=1 bash scripts/ops/restore_postgres.sh
DRY_RUN=1 bash scripts/ops/backup_clickhouse.sh
DRY_RUN=1 bash scripts/ops/sync_minio.sh
DRY_RUN=1 bash scripts/ops/deploy_local.sh
git diff --check
```

Expected:

```text
all commands exit 0
```

- [x] 更新文档验证记录并提交

Commit:

```bash
git add docs/deployment.md docs/testing.md docs/implementation_plan.md docs/development_handoff.md docs/superpowers/plans/2026-05-17-milestone-10-production-deploy.md
git commit -m "文档：收口里程碑 10 生产部署"
```

验证记录：

```text
API:
uv run pytest -q -> exit 0
uv run ruff check . -> All checks passed
uv run mypy app -> Success: no issues found in 83 source files
uv run alembic upgrade head -> exit 0

Web:
npm run test --workspace web -> 54 passed
npm run lint --workspace web -> exit 0
npm run typecheck --workspace web -> exit 0
npm run build --workspace web -> exit 0，路由列表包含 /system

Deployment:
docker build -f infra/docker/api.Dockerfile -t wealth-quant-api:m10-final . -> exit 0
docker build -f infra/docker/web.Dockerfile -t wealth-quant-web:m10-final . -> exit 0，路由列表包含 /system
docker compose -f compose.prod.yml --env-file .env.production.example config -> exit 0
docker compose -f compose.prod.yml --env-file .env.production.example --profile monitoring config -> exit 0
docker compose -f compose.prod.yml --env-file .env.production.example --profile analytics --profile object-storage config -> exit 0
bash -n scripts/ops/backup_postgres.sh -> exit 0
bash -n scripts/ops/restore_postgres.sh -> exit 0
bash -n scripts/ops/backup_clickhouse.sh -> exit 0
bash -n scripts/ops/sync_minio.sh -> exit 0
bash -n scripts/ops/healthcheck.sh -> exit 0
bash -n scripts/ops/deploy_local.sh -> exit 0
DRY_RUN=1 bash scripts/ops/backup_postgres.sh -> exit 0
DRY_RUN=1 bash scripts/ops/restore_postgres.sh -> exit 0
DRY_RUN=1 bash scripts/ops/backup_clickhouse.sh -> exit 0
DRY_RUN=1 bash scripts/ops/sync_minio.sh -> exit 0
DRY_RUN=1 bash scripts/ops/deploy_local.sh -> exit 0
docker run --rm -v "$PWD/infra/caddy/Caddyfile:/etc/caddy/Caddyfile:ro" -e CADDY_EMAIL=admin@example.com -e CADDY_WEB_HOST=quant.example.com -e CADDY_API_HOST=api.quant.example.com caddy:2 caddy validate --config /etc/caddy/Caddyfile -> Valid configuration
docker run --rm --entrypoint promtool -v "$PWD/infra/prometheus/prometheus.yml:/etc/prometheus/prometheus.yml:ro" prom/prometheus:v3.7.3 check config /etc/prometheus/prometheus.yml -> SUCCESS
python3 -m json.tool infra/grafana/dashboards/wealth-quant-overview.json -> exit 0
git diff --check -> exit 0
```

M10 最小闭环已完成：

```text
生产 Docker 镜像 -> 生产 Compose 和 env 模板 -> Caddy 生产反代 -> 备份恢复和健康检查脚本 -> 监控配置 -> 系统状态页 -> 部署 workflow -> 收口验证和文档。
```

## 合并策略

M10 完成后：

```bash
git switch main
git merge --no-ff codex/milestone-10-production-deploy -m "合并：里程碑 10 生产部署"
git tag v0.11.0
```

版本仍保持 `v0.x.x` 大版本。合并前必须确认 `main` 和 `v0.10.0` 是否需要先推送远端；如果远端仍落后，先由用户决定是否执行发布推送。

## 自检记录

```text
规格覆盖：M10 要求的生产 Docker、Compose、Caddy、备份恢复、监控、部署 workflow、健康检查和状态页均已映射到任务 1-8。
占位符扫描：无红旗占位描述。
类型一致性：system status API、前端 SystemStatus、部署脚本和 Compose profile 命名在任务间保持一致。
安全边界：真实密钥不入库；生产数据库、Redis、MinIO Console 和 Grafana 默认不直接暴露公网；实盘下单能力不在 M10 打开。
```
