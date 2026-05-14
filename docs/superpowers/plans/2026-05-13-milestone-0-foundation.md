# 里程碑 0 工程基础实施计划

> **给 agentic worker 的要求：** 实施本计划时必须使用 `superpowers:subagent-driven-development`（推荐）或 `superpowers:executing-plans`，并按 checkbox 步骤逐项推进。

**目标：** 建立 WealthQuant 可运行的 monorepo 工程基础。

**架构：** 使用保守的 monorepo：Next.js Web、FastAPI API、Docker 开发服务、CI 和项目文档。领域模块只记录为后续边界，不在本里程碑实现运行时代码。

**技术栈：** Next.js、React、TypeScript、Tailwind CSS、FastAPI、Pydantic、pytest、Docker Compose、GitHub Actions。

---

## 文件结构

- 创建根 `package.json` 和基础配置。
- 创建 `apps/web` 作为 Next.js App Router 前端。
- 创建 `apps/api` 作为 FastAPI 后端和测试目录。
- 创建 `infra/docker` 存放 Dockerfile，`infra/caddy` 存放后续反向代理配置。
- 创建 `compose.dev.yml` 作为本地服务编排。
- 创建 `.github/workflows/ci.yml` 作为基础验证工作流。
- 扩展 `README.md`，并在 `docs/` 下补充项目文档。

## 任务 1：根 monorepo 元数据

**文件：**

- 创建：`package.json`
- 创建：`.editorconfig`
- 修改：`.gitignore`

步骤：

- [ ] 创建根 `package.json`，配置 `apps/*` 和 `packages/*` workspace。
- [ ] 创建 `.editorconfig`，统一换行、缩进和结尾换行。
- [ ] 更新 `.gitignore`，忽略 Node、Python、env、build 和本地 volume 产物。
- [ ] 运行 `npm --version`，确认 npm 可用。

## 任务 2：FastAPI 基础

**文件：**

- 创建：`apps/api/pyproject.toml`
- 创建：`apps/api/app/main.py`
- 创建：`apps/api/app/api/v1/health.py`
- 创建：`apps/api/app/core/config.py`
- 创建：`apps/api/app/schemas/health.py`
- 创建：`apps/api/tests/test_health.py`

步骤：

- [ ] 添加 FastAPI、Pydantic settings、pytest、ruff 和 mypy 配置。
- [ ] 先写失败测试，覆盖 `/`、`/health`、`/api/v1/health` 的稳定 JSON。
- [ ] 实现 `Settings`、`HealthStatus`、`ComponentHealth` 和 `HealthResponse`。
- [ ] 实现根路径和健康检查端点。
- [ ] 运行 `uv run --project apps/api pytest -q`，预期 API 测试通过。

## 任务 3：Next.js 前端基础

**文件：**

- 创建：`apps/web/package.json`
- 创建：`apps/web/next.config.ts`
- 创建：`apps/web/tsconfig.json`
- 创建：`apps/web/postcss.config.mjs`
- 创建：`apps/web/tailwind.config.ts`
- 创建：`apps/web/src/app/layout.tsx`
- 创建：`apps/web/src/app/page.tsx`
- 创建：`apps/web/src/app/globals.css`
- 创建：`apps/web/src/components/layout/app-shell.tsx`
- 创建：`apps/web/src/components/ui/status-pill.tsx`
- 创建：`apps/web/src/features/dashboard/foundation-dashboard.tsx`
- 创建：`apps/web/src/lib/api-client.ts`
- 创建：`apps/web/src/types/health.ts`

步骤：

- [ ] 添加 `dev`、`lint`、`typecheck`、`test`、`build` 脚本。
- [ ] 配置 Next.js、TypeScript、Tailwind、PostCSS 和全局 CSS token。
- [ ] 实现类型化 API client，从 `NEXT_PUBLIC_API_BASE_URL` 获取健康状态，默认 `http://localhost:8000`。
- [ ] 实现响应式基础界面：应用外壳、产品识别、里程碑卡片和 API 健康状态面板。
- [ ] 运行 `npm run build --workspace web`，预期 Next.js 生产构建成功。

## 任务 4：Docker 开发基础

**文件：**

- 创建：`compose.dev.yml`
- 创建：`infra/docker/api.Dockerfile`
- 创建：`infra/docker/web.Dockerfile`
- 创建：`infra/caddy/Caddyfile`
- 创建：`.env.example`

步骤：

- [ ] 在开发 compose 中定义 `postgres`、`redis`、`api`、`web` 服务和具名 volume。
- [ ] 添加 API 和 Web Dockerfile；生产镜像优化留到部署里程碑。
- [ ] 在 `.env.example` 记录 API、Web、Postgres 和 Redis 设置。
- [ ] 运行 `docker compose -f compose.dev.yml config`，预期 compose 配置可渲染。

## 任务 5：CI 和文档

**文件：**

- 创建：`.github/workflows/ci.yml`
- 修改：`README.md`
- 创建：`docs/architecture.md`
- 创建：`docs/api.md`
- 创建：`docs/deployment.md`
- 创建：`docs/market_rules.md`
- 创建：`docs/testing.md`

步骤：

- [ ] 添加 pull request 和 main 分支 CI，权限使用 `contents: read`。
- [ ] README 说明项目目标、本地开发、服务结构和安全立场。
- [ ] 架构文档记录里程碑 0 架构和未来子系统边界。
- [ ] API、测试、部署和市场规则文档记录端点约定、本地验证、Docker 方向和测试策略。
- [ ] 运行最终验证：

```bash
uv run --project apps/api pytest -q
npm run typecheck --workspace web
npm run build --workspace web
docker compose -f compose.dev.yml config
git status --short
```

预期：测试、构建和 compose config 通过，git status 只包含里程碑 0 的有意改动。
