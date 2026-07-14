# Docker Compose 统一运行架构实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 用单一 Bash CLI 和 Docker Compose 分层配置统一管理 development、test、staging、production 的构建、启动、测试与部署。

**Architecture:** `compose.yml` 定义核心服务，development/test 通过环境覆盖文件特殊化，staging/production 通过共用 `compose.deploy.yml` 和各自小型覆盖文件复用部署拓扑。`scripts/wealth-quant` 是唯一命令实现，Makefile、CI 和旧部署脚本只负责转发。

**Tech Stack:** Bash、Docker Compose v2、Docker 多阶段构建、FastAPI/Uvicorn/uv、Next.js/npm、GitHub Actions、Caddy。

## Global Constraints

- 面向用户和开发者的新增文案、脚本输出、测试描述与文档默认使用中文。
- `scripts/wealth-quant` 是唯一 Compose 参数组合和部署流程实现。
- development 必须挂载源码并启用 API/Web 热更新。
- test 必须使用独立 project name，成功和失败都清理容器与卷。
- staging 与 production 部署在独立服务器，复用端口和部署拓扑。
- 默认部署拉取不可变镜像；`--local-build` 保留服务器本地构建能力。
- 部署失败保留现场，不自动回滚或执行 `down`。
- `BROKER_LIVE_TRADING_ENABLED` 默认且示例配置始终为 `false`。
- 不修改现有未提交的策略、回测、研究中心和 API client 业务文件。

---

### Task 1: 建立统一 CLI 的测试骨架与命令路由

**Files:**
- Create: `scripts/tests/test_wealth_quant_cli.sh`
- Create: `scripts/wealth-quant`

**Interfaces:**
- Consumes: `docker compose` CLI；仓库根目录中的 Compose/env 文件。
- Produces: `./scripts/wealth-quant <environment> <command> [options]`；标准化环境名、project name、Compose 文件列表和 env file。

- [ ] **Step 1: 编写 CLI 失败测试**

测试脚本使用临时目录中的 fake `docker` 记录参数，并覆盖以下行为：

```bash
run_cli dev ps
assert_log_contains "compose --project-name wealth-quant-development"
assert_log_contains "--env-file .env.development.example"

run_cli prod down
assert_failure_contains "production 环境执行 down 必须提供 --confirm-production"

run_cli unknown ps
assert_failure_contains "不支持的运行环境"

run_cli test run invalid
assert_failure_contains "test run 仅支持 api、web 或 all"
```

- [ ] **Step 2: 运行测试并确认 RED**

Run: `bash scripts/tests/test_wealth_quant_cli.sh`

Expected: FAIL，原因是 `scripts/wealth-quant` 尚不存在。

- [ ] **Step 3: 实现最小 CLI 路由**

脚本必须包含边界清晰的环境标准化逻辑：

```bash
normalize_environment() {
  case "$1" in
    dev|development) printf '%s\n' development ;;
    test) printf '%s\n' test ;;
    staging) printf '%s\n' staging ;;
    prod|production) printf '%s\n' production ;;
    *) fail "不支持的运行环境：$1" ;;
  esac
}
```

同时实现 `resolve_env_file`、`compose_files_for_environment`、`build_compose_command`、`require_production_confirmation`、`dispatch_command` 和 `main`，完成 `config/build/pull/up/down/restart/ps/logs/exec/migrate/health` 的基础路由、环境别名、`--profile`、`--env-file`、`--confirm-production` 和中文错误输出。所有 Compose 调用都通过数组执行，禁止 `eval`。

- [ ] **Step 4: 运行测试并确认 GREEN**

Run: `bash scripts/tests/test_wealth_quant_cli.sh`

Expected: PASS，输出 `CLI 测试通过`。

- [ ] **Step 5: 验证脚本语法**

Run: `bash -n scripts/wealth-quant scripts/tests/test_wealth_quant_cli.sh`

Expected: exit 0，无输出。

### Task 2: 建立多阶段镜像与四环境 Compose 分层

**Files:**
- Create: `compose.yml`
- Create: `compose.development.yml`
- Create: `compose.test.yml`
- Create: `compose.deploy.yml`
- Create: `compose.staging.yml`
- Create: `compose.production.yml`
- Delete: `compose.dev.yml`
- Delete: `compose.prod.yml`
- Modify: `infra/docker/api.Dockerfile`
- Modify: `infra/docker/web.Dockerfile`
- Create: `scripts/tests/test_compose_config.sh`

**Interfaces:**
- Consumes: `API_IMAGE`、`WEB_IMAGE`、数据库/Redis/Caddy 环境变量和 build args。
- Produces: development 热更新服务、一次性 `api-test`/`web-test` 服务、staging/production 相同部署拓扑。

- [ ] **Step 1: 编写 Compose 结构失败测试**

测试通过 CLI 解析最终 YAML，并断言：

```bash
assert_config_contains development "target: development"
assert_config_contains development "source: ./apps/api"
assert_config_contains development "published: \"8000\""
assert_config_contains test "api-test:"
assert_config_absent test "published: \"8000\""
assert_config_contains staging "caddy:"
assert_config_contains production "caddy:"
assert_config_contains production "BROKER_LIVE_TRADING_ENABLED: \"false\""
```

staging/production 测试创建权限为 `600` 的临时 env file，填入非示例 secret 和测试镜像标签。

- [ ] **Step 2: 运行结构测试并确认 RED**

Run: `bash scripts/tests/test_compose_config.sh`

Expected: FAIL，原因是新的 Compose 文件和 Dockerfile target 尚不存在。

- [ ] **Step 3: 改造 API Dockerfile**

实现 `base`、`development`、`test`、`production` 阶段：development/test 执行 `uv sync --frozen --dev`，production 执行 `uv sync --frozen --no-dev`；development 默认命令为：

```dockerfile
CMD ["uv", "run", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]
```

- [ ] **Step 4: 改造 Web Dockerfile**

实现 `deps`、`development`、`test`、`builder`、`production` 阶段；development 默认命令为：

```dockerfile
CMD ["npm", "run", "dev", "--workspace", "web", "--", "--hostname", "0.0.0.0"]
```

production 保留 `next start`，test 阶段保留完整 devDependencies。

- [ ] **Step 5: 实现公共与环境 Compose 文件**

公共核心服务使用以下依赖关系：

```text
postgres(healthy) ─┐
                   ├─> api(healthy) ─> web(healthy) ─> caddy
redis(healthy) ────┘
```

development 覆盖 build target、command、ports、bind mounts 和依赖卷；test 提供不发布端口的测试服务；deploy 提供 Caddy 及 `analytics`、`object-storage`、`monitoring` profiles。

- [ ] **Step 6: 运行结构测试并确认 GREEN**

Run: `bash scripts/tests/test_compose_config.sh`

Expected: PASS，四套最终配置均可解析且断言成立。

- [ ] **Step 7: 验证 Dockerfile 和 Compose 静态配置**

Run: `bash -n scripts/tests/test_compose_config.sh && git diff --check`

Expected: exit 0。

### Task 3: 环境模板、secret 校验和 test 生命周期

**Files:**
- Create: `.env.development.example`
- Create: `.env.test.example`
- Create: `.env.staging.example`
- Modify: `.env.production.example`
- Delete: `.env.example`
- Modify: `.gitignore`
- Modify: `scripts/wealth-quant`
- Modify: `scripts/tests/test_wealth_quant_cli.sh`

**Interfaces:**
- Consumes: 默认 env file 或 `--env-file <path>`。
- Produces: development/test 安全回退；staging/production 真实文件强制要求；test 自动清理。

- [ ] **Step 1: 增加环境与生命周期失败测试**

新增断言：

```bash
run_cli staging config
assert_failure_contains "staging 环境必须提供真实环境文件"

run_cli production config --env-file weak.env
assert_failure_contains "JWT_SECRET_KEY 不能使用示例值"

run_cli test run all
assert_log_order "up -d --wait postgres redis" "run --rm api-test" "run --rm web-test" "down --volumes --remove-orphans"
```

fake docker 在 API 测试失败时返回非零，仍断言最后执行测试环境清理。

- [ ] **Step 2: 运行 CLI 测试并确认 RED**

Run: `bash scripts/tests/test_wealth_quant_cli.sh`

Expected: FAIL，原因是 secret 校验和 test trap 尚未实现。

- [ ] **Step 3: 实现环境文件和校验**

每个 example 明确设置对应 `APP_ENV`、`APP_VERSION`、`API_IMAGE`、`WEB_IMAGE`。staging/production 校验至少覆盖：

```text
JWT_SECRET_KEY
POSTGRES_PASSWORD
DATABASE_URL
API_IMAGE
WEB_IMAGE
CADDY_EMAIL
CADDY_WEB_HOST
CADDY_API_HOST
```

禁止 `change-me`、`replace-with`、`example.com` 等示例值进入 deploy；`BROKER_LIVE_TRADING_ENABLED` 缺省或非 `false` 时部署拒绝继续。

- [ ] **Step 4: 实现 test run/verify 生命周期**

`run_test_environment` 用 trap 保证：

```bash
cleanup_test_environment() {
  "${COMPOSE_COMMAND[@]}" down --volumes --remove-orphans
}
trap cleanup_test_environment EXIT
```

`run` 执行测试套件，`verify` 额外执行 API lint/typecheck、Web lint/typecheck/build、CLI 测试和 Compose 配置测试。

- [ ] **Step 5: 运行测试并确认 GREEN**

Run: `bash scripts/tests/test_wealth_quant_cli.sh && bash scripts/tests/test_compose_config.sh`

Expected: 两个脚本均 PASS。

### Task 4: 实现可审查的 staging/production 部署流程

**Files:**
- Modify: `scripts/wealth-quant`
- Modify: `scripts/tests/test_wealth_quant_cli.sh`
- Modify: `scripts/ops/healthcheck.sh`
- Modify: `scripts/ops/deploy_local.sh`

**Interfaces:**
- Consumes: staging/production Compose command、真实 env file、`--local-build`、profiles。
- Produces: config → pull/build → backup → dependencies → migration → services → health → summary 的部署流水线。

- [ ] **Step 1: 编写部署顺序失败测试**

默认模式断言：

```text
config --quiet
pull
backup_postgres.sh
up -d --wait postgres redis
run --rm api uv run alembic upgrade head
up -d --wait
health
ps
```

本地构建模式断言执行 `build`、不执行 `pull`，启动命令带 `--pull never`。模拟 health 失败时断言返回非零且未执行 `down`。

- [ ] **Step 2: 运行部署测试并确认 RED**

Run: `bash scripts/tests/test_wealth_quant_cli.sh`

Expected: FAIL，原因是 deploy pipeline 尚未实现。

- [ ] **Step 3: 实现部署 pipeline**

部署函数按以下顺序组合：

```bash
deploy_environment() {
  preflight_deploy
  prepare_images
  backup_existing_database
  start_dependencies
  run_migrations
  start_application
  run_healthcheck
  print_deploy_summary
}
```

任何失败由 `set -euo pipefail` 立即中止，不设置自动清理 trap。首次部署检测不到 PostgreSQL 容器时输出中文跳过说明。

- [ ] **Step 4: 改造健康检查与兼容包装器**

`healthcheck.sh` 接受由 CLI 传入的 Compose 上下文，从容器网络内部检查 API/Web/Caddy，不依赖宿主机 `8000/3000`。`deploy_local.sh` 只输出迁移提示并 `exec ./scripts/wealth-quant production deploy "$@"`。

- [ ] **Step 5: 运行部署测试并确认 GREEN**

Run: `bash scripts/tests/test_wealth_quant_cli.sh`

Expected: PASS，默认和本地构建顺序、失败保留现场均满足断言。

- [ ] **Step 6: 验证所有 shell 脚本语法**

Run: `find scripts -type f -name '*.sh' -exec bash -n {} + && bash -n scripts/wealth-quant`

Expected: exit 0。

### Task 5: 接入 Makefile、CI 和文档

**Files:**
- Create: `Makefile`
- Modify: `.github/workflows/ci.yml`
- Modify: `.github/workflows/deploy-production.yml`
- Modify: `README.md`
- Modify: `docs/operations/deployment.md`
- Modify: `docs/operations/verification.md`
- Modify: `docs/planning/handoff.md`

**Interfaces:**
- Consumes: `scripts/wealth-quant`。
- Produces: Make 快捷入口、容器化 CI、统一部署 workflow 和四环境运行手册。

- [ ] **Step 1: 编写入口一致性失败测试**

在 `scripts/tests/test_compose_config.sh` 中断言旧命令不再出现在主文档/workflow，并断言 Makefile 目标只调用统一 CLI：

```bash
assert_file_contains Makefile "./scripts/wealth-quant development up"
assert_file_contains .github/workflows/ci.yml "./scripts/wealth-quant test verify"
assert_file_contains .github/workflows/deploy-production.yml "./scripts/wealth-quant production deploy"
assert_files_absent_text "compose.dev.yml|compose.prod.yml" README.md docs/operations docs/planning/handoff.md .github/workflows
```

- [ ] **Step 2: 运行入口测试并确认 RED**

Run: `bash scripts/tests/test_compose_config.sh`

Expected: FAIL，原因是 Makefile 不存在且文档/workflow 仍引用旧入口。

- [ ] **Step 3: 实现 Makefile 与 workflow 转发**

Makefile 目标为：

```makefile
dev-up:
	./scripts/wealth-quant development up

test:
	./scripts/wealth-quant test run all

verify:
	./scripts/wealth-quant test verify
```

补齐设计中其余快捷目标。CI 安装 Docker Buildx/Compose 所需能力后调用 `test verify`；production workflow 写入 `.env.production` 后调用 `production deploy`。

- [ ] **Step 4: 更新运行与验证文档**

README 提供开发快速开始；deployment 文档覆盖四环境、profiles、镜像拉取/本地构建、失败排查；verification 文档以 `test verify` 为完整验证主入口；handoff 使用新 CLI。

- [ ] **Step 5: 运行入口测试并确认 GREEN**

Run: `bash scripts/tests/test_compose_config.sh`

Expected: PASS，不再存在旧 Compose 主入口引用。

### Task 6: 完整验证与变更审计

**Files:**
- Verify only: all files changed by Tasks 1-5

**Interfaces:**
- Consumes: 完整改造结果。
- Produces: 可交付的验证证据和未受影响的用户业务改动清单。

- [ ] **Step 1: 运行静态与单元验证**

Run: `bash scripts/tests/test_wealth_quant_cli.sh && bash scripts/tests/test_compose_config.sh`

Expected: PASS。

- [ ] **Step 2: 运行四环境 Compose 配置验证**

Run: `./scripts/wealth-quant development config && ./scripts/wealth-quant test config`

staging/production 使用测试生成的安全临时 env file 运行 `config`。Expected: 四套均 exit 0。

- [ ] **Step 3: 在 Docker Engine 可用时执行容器验证**

Run: `./scripts/wealth-quant test verify`

Expected: API Ruff/Mypy/Pytest 与 Web ESLint/TypeScript/Vitest/build 全部通过，测试环境随后被清理。若 Docker Engine 不可用，明确记录为环境限制，不得宣称容器验证通过。

- [ ] **Step 4: 审计 diff 和用户改动隔离**

Run: `git diff --check && git status --short && git diff --stat`

Expected: 无空白错误；本次基础设施文件与用户已有策略/回测/研究中心改动清晰区分，未覆盖或回退用户修改。
