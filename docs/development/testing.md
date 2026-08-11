# 测试指南

类型：开发指南
状态：维护中
最后核验：2026-07-30
权威范围：测试分层、开发期验证、领域定向测试和前端图形化测试

本文件回答“代码改动应该怎样验证”。数据库发布迁移、生产配置和部署后冒烟见[发布验收](../operations/release-validation.md)。

## 测试分层

| 层级 | 目的 | 触发时机 |
| --- | --- | --- |
| 单元测试 | 验证纯函数、规则、状态机和组件行为 | 开发过程中持续运行 |
| 领域/API 测试 | 验证数据库、权限、事务和 HTTP 契约 | 修改对应领域时 |
| 静态检查 | 发现格式、类型和依赖边界问题 | 提交前 |
| 构建验证 | 验证生产编译、路由和依赖完整性 | 影响 Web、依赖或发布时 |
| 图形化验证 | 验证真实浏览器交互、布局和视觉状态 | 影响用户流程或视觉时 |
| 完整验证 | 防止跨领域回归 | 合并或发布前 |

交易、安全、认证和迁移相关变化不能只依赖组件测试或人工点击。

## 完整验证

首选从仓库根目录运行隔离 test Compose：

```bash
./scripts/wealth-os test verify
```

它执行 API Ruff、mypy、pytest，Web ESLint、TypeScript、Vitest、Next.js build，以及统一 CLI 和四环境 Compose 配置测试。test 环境成功或失败后都会清理容器和数据卷。

`pyqlib==0.9.7` 没有 Linux arm64 wheel。隔离 test 镜像因此仅在 `linux/amd64` 安装
`qlib-native` 并执行原生 Qlib 冒烟；在 Linux arm64 上执行同一完整验证时，核心测试集仍必须全部通过，
原生 Qlib 用例会明确标记为可选跳过。Qlib 发布镜像仍须在受支持的 `linux/amd64` 构建机单独构建和验收，
不能把 arm64 上的跳过记录当作 Qlib production 准入。

需要直接使用宿主机依赖时，等价的核心检查为：

```bash
uv sync --project apps/api --frozen --dev
uv run --directory apps/api ruff check . ../../packages/wealth_quant_data/src
uv run --directory apps/api mypy app ../../packages/wealth_quant_data/src/wealth_quant_data
uv run --directory apps/api pytest tests ../../packages/wealth_quant_data/tests
npm run lint --workspace web
npm run typecheck --workspace web
npm run test --workspace web
npm run build --workspace web
git diff --check
```

Python 命令必须以 `apps/api` 为工作目录，才能加载该项目的 Ruff/Mypy/pytest 配置，并让
`tests` 与 `app` 路径含义和容器一致。如果仓库或 `.venv` 曾被移动，先检查
`head -1 apps/api/.venv/bin/pytest`；若 shebang 仍指向旧路径，执行
`uv sync --project apps/api --frozen --dev --reinstall`，不要通过安装单个缺失包掩盖环境
入口损坏。完整根因与结果见[API 工程绿色基线](../project/wealth-os-api-engineering-baseline.md)。

历史验证结果不能替代当前工作树验证。完成重要切片后将日期、命令类别、结果和残余风险写入[变更记录](../project/change-log.md)。

## CI 等价门禁

GitHub Actions 与本地开发共用以下入口，不要在 workflow 中复制另一套测试命令：

```bash
./scripts/wealth-os-ci policy
./scripts/wealth-os-ci api
./scripts/wealth-os-ci web
./scripts/wealth-os-ci full
```

`policy`、`api`、`web` 是每次变更必过集合；`full` 在 linux/arm64 周度和手工执行。外部 S3
验收由 `./scripts/wealth-os-ci s3` 在配置受保护 `DM64_S3_*` 凭据后执行，缺凭据必须失败，
不得退化为 skip。amd64 API job 必须安装 `qlib-native` 并实际执行 Qlib 冒烟；arm64 只允许
policy 登记的单个 Qlib skip。

门禁、runner、冷/热预算、超时、skip 和 npm advisory 的机器权威是
[CI policy](../../.github/ci-policy.json)，设计与实测见[最小 CI 与耗时基线](../project/wealth-os-ci-baseline.md)。
新增或隔离不稳定测试时，必须登记精确测试、owner、原因、平台、复审日期与独立阻断入口；
禁止全局 ignore、自动重跑掩盖或 `continue-on-error`。

## 后端定向测试

按改动领域选择最小集合，再根据依赖关系扩大范围：

```bash
uv run --directory apps/api pytest tests/test_auth.py -q
uv run --directory apps/api pytest tests/test_data_platform_catalog_api.py tests/test_data_platform_operations_api.py -q
uv run --directory apps/api pytest tests/test_data_platform_quality_release_api.py tests/test_data_platform_access_api.py -q
uv run --directory apps/api pytest tests/test_data_platform_tushare_connector.py tests/test_data_platform_akshare_connector.py -q
uv run --directory apps/api pytest tests/test_watchlist_api.py tests/test_news_api.py -q
uv run --directory apps/api pytest tests/test_portfolio_api.py tests/test_risk_api.py -q
uv run --directory apps/api pytest tests/test_order_state_machine.py tests/test_trading_api.py -q
uv run --directory apps/api pytest tests/test_review_api.py -q
uv run --directory apps/api pytest tests/test_settings_api.py tests/test_system_api.py -q
uv run --directory apps/api pytest tests/test_broker_api.py -q
```

### 数据平台与 G8

数据平台变化至少覆盖目录、来源、运行、质量、物化、Snapshot/Release、查询、SDK
和 G8 零兼容边界中受影响的链路：

```bash
uv run --directory apps/api pytest \
  tests/test_data_platform_catalog_api.py \
  tests/test_data_platform_operations_api.py \
  tests/test_data_platform_quality_release_api.py \
  tests/test_data_platform_access_api.py \
  tests/test_data_platform_g7_milestone.py \
  tests/test_data_cutover_backend_switch.py \
  tests/test_data_module_legacy_inventory.py \
  -q
```

验收重点是写入结果能通过 Run、Snapshot/Release、QueryReceipt 和 lineage 追溯，质量失败不会静默变成成功。运行和排障见[数据平台手册](../operations/data-platform.md)。

### 风控与订单

```bash
uv run --directory apps/api pytest \
  tests/test_risk_engine.py \
  tests/test_order_state_machine.py \
  tests/test_broker_safety.py \
  tests/test_broker_adapter.py \
  -q
```

必须覆盖：`BLOCK` 不可批准、`WARN` 需要原因、幂等提交、输入枚举、危险操作确认、恢复动作和角色权限。迁移期还必须证明遗留券商写入与自动交易能力保持不可达。

### Python 策略与回测

源码执行、即时回测或参数扫描变化必须覆盖：

- 策略源码、版本、参数和固定 Snapshot/Release/QueryReceipt 依赖持久化。
- 数据缺失、语法错误、运行错误和非法参数网格。
- 参数组合排序与返回结果一致性。
- 权限、执行超时、资源限制和隔离边界。
- 研究执行结果不会绕过风控直接进入订单流程。

## 前端定向测试

全量 Vitest：

```bash
npm run test --workspace web
```

常用定向集合：

```bash
npm run test --workspace web -- src/features/data-platform/data-platform-g5-milestone.test.ts
npm run test --workspace web -- src/features/data-platform/data-assets-workspace.test.tsx
npm run test --workspace web -- src/features/data-platform/data-operations-workspace.test.tsx
npm run test --workspace web -- src/features/research/research-center.test.tsx
npm run test --workspace web -- src/features/trading/trading-center.test.tsx
npm run test --workspace web -- src/features/settings/settings-center.test.tsx
npm run test --workspace web -- src/features/review/review-center.test.tsx
npm run test --workspace web -- "src/app/(main)/workflow-centers.test.tsx"
npm run test --workspace web -- src/components/layout/main-shell.test.tsx
```

改动 API schema 时同时核对 `src/types`、API client、错误映射和组件测试；改动路由、服务端组件或依赖时追加 `npm run build --workspace web`。

## 前端图形化测试

需要真实浏览器交互、截图核验或视觉回归时，统一使用 Use Computer 或 Chrome 插件，并通过 Chrome 完成：

1. 启动真实 development 环境。
2. 覆盖主要成功路径、空态、加载态、错误态和恢复动作。
3. 检查键盘操作、焦点、表单标签、禁用态和响应式布局。
4. 记录访问路径、操作步骤、预期与实际结果；必要时保留截图。

如 Use Computer 和 Chrome 插件不可用，先说明限制并征得用户确认，再选择替代方式。

## 文档与结构验证

文档调整至少执行：

```bash
git diff --check
rg -n "<旧文件名或旧路径>" README.md AGENTS.md docs scripts
```

还应检查 Markdown 相对链接、入口可达性和唯一权威来源。新增测试说明必须写明目的、命令、预期结果和失败处理。
