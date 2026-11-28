# 测试指南

类型：开发指南
状态：维护中
最后核验：2026-10-24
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

开发直接消费源码时，先执行 `./scripts/wealth-os-ci development`，核对 editable 来源、开发锁、
源码摘要、公共黄金样本及源码消费守卫。该入口是依赖装配检查，不代替完整 API/Worker/Chrome 验收。
`test` 镜像与 API 门禁均使用 `infra/quant-development` 源码锁。`apps/api` 的 a6 vendor/锁仅保留历史发布身份，
不能用其测试结果替代当前源码兼容性；实际运行验收与边界见[S10 源码运行时](../project/wealth-os-source-runtime.md)。

首选从仓库根目录运行隔离 test Compose：

```bash
./scripts/wealth-os test verify
```

它执行 API Ruff、mypy、pytest，Web ESLint、TypeScript、Vitest、Next.js build，以及统一 CLI 和四环境 Compose 配置测试。test 环境成功或失败后都会清理容器和数据卷。

`pyqlib==0.9.7` 没有 Linux arm64 wheel。WealthOS 在 `linux/amd64` 通过 `quant-qlib` 安装
`wealth-quant[qlib]`，不再声明或测试平台内 Qlib 实现；Linux arm64 运行核心平台测试但不具备 Qlib
Worker 能力。WealthQuant 自己负责 Qlib extra 的原生测试和独立发布门禁，WealthOS 在开发验证实际源码公共契约与
QuantGateway/Worker 接线；非开发发布另验不可变制品。

需要直接使用宿主机依赖时，等价的核心检查为：

```bash
uv sync --project infra/quant-development --frozen --dev --extra quant-sources-cn --extra quant-optimization
(cd apps/api && ../../infra/quant-development/.venv/bin/python -m ruff check .)
(cd apps/api && ../../infra/quant-development/.venv/bin/python -m mypy app)
(cd apps/api && ../../infra/quant-development/.venv/bin/python -m pytest tests)
npm run lint --workspace web
npm run typecheck --workspace web
npm run test --workspace web
npm run build --workspace web
git diff --check
```

Python 命令必须以 `apps/api` 为工作目录，才能加载该项目的 Ruff/Mypy/pytest 配置，并让
`tests` 与 `app` 路径含义和容器一致。如果仓库或 `.venv` 曾被移动，先检查
`head -1 infra/quant-development/.venv/bin/pytest`；若 shebang 仍指向旧路径，执行
`uv sync --project infra/quant-development --frozen --dev --reinstall`。此时应重新同步完整项目环境，不要通过安装
单个缺失包掩盖入口损坏。

历史验证结果不能替代当前工作树验证。日期、命令、结果和残余风险应保存在当前 PR、CI 或发布制品中，不在仓库维护重复的验证流水。

## CI 等价门禁

GitHub Actions 与本地开发共用以下入口，不要在 workflow 中复制另一套测试命令：

```bash
./scripts/wealth-os-ci development
./scripts/wealth-os-ci policy
./scripts/wealth-os-ci api
./scripts/wealth-os-ci web
./scripts/wealth-os-ci full
```

`development` 是源码装配与消费检查；`policy`、`api`、`web` 继续保留完整门禁，不能因增加源码检查而跳过其失败。
`full` 在 linux/arm64 周度和手工执行。M6.18C
删除旧 Data Platform S3 实现后，对应外部 S3 测试、独立 job 与条件 skip 已一并退役；核心 API
测试不允许 pytest skip。API job 在所有架构安装 `quant-sources-cn` 与 `quant-optimization`，amd64
另外安装 `quant-qlib`，以源码声明的 WealthQuant extras 提供来源、优化和 Qlib 运行时；WealthOS
不再直接声明 AKShare、Tushare 或量化数值依赖，也不登记平台内 Qlib 测试或 arm64 Qlib skip。

门禁、runner、冷/热预算、超时、skip 和 npm advisory 的机器权威是
[CI policy](../../.github/ci-policy.json)。
新增或隔离不稳定测试时，必须登记精确测试、owner、原因、平台、复审日期与独立阻断入口；
禁止全局 ignore、自动重跑掩盖或 `continue-on-error`。

## 后端定向测试

按改动领域选择最小集合，再根据依赖关系扩大范围：

```bash
(cd apps/api && ../../infra/quant-development/.venv/bin/python -m pytest tests/test_python_package_architecture.py tests/test_standalone_standard_data_runtime.py -q)
(cd apps/api && ../../infra/quant-development/.venv/bin/python -m pytest tests/test_auth.py -q)
(cd apps/api && ../../infra/quant-development/.venv/bin/python -m pytest tests/test_data_platform_catalog_api.py tests/test_standard_data_module.py -q)
(cd apps/api && ../../infra/quant-development/.venv/bin/python -m pytest tests/test_source_control_plane.py tests/test_wealth_quant_gateway.py -q)
(cd apps/api && ../../infra/quant-development/.venv/bin/python -m pytest tests/test_source_capability_catalog.py tests/test_quant_candidate_probe.py -q)
(cd apps/api && ../../infra/quant-development/.venv/bin/python -m pytest tests/test_watchlist_api.py tests/test_news_api.py -q)
(cd apps/api && ../../infra/quant-development/.venv/bin/python -m pytest tests/test_portfolio_api.py tests/test_risk_api.py -q)
(cd apps/api && ../../infra/quant-development/.venv/bin/python -m pytest tests/test_order_state_machine.py tests/test_trading_api.py -q)
(cd apps/api && ../../infra/quant-development/.venv/bin/python -m pytest tests/test_review_api.py -q)
(cd apps/api && ../../infra/quant-development/.venv/bin/python -m pytest tests/test_settings_api.py tests/test_system_api.py -q)
(cd apps/api && ../../infra/quant-development/.venv/bin/python -m pytest tests/test_broker_api.py -q)
```

任何新增或重构后端功能都必须执行 Python 包架构守卫。测试需要证明公共 `wealth_os`
导入不加载 FastAPI，功能层没有反向导入 API，并且至少一个进程内入口可在 Web 服务未启动时
工作。具体实现规范见[WealthOS 后端开发规范](backend-architecture.md)，量化核心的独立测试由 `../wealth-quant` 工程负责。

### 数据平台与最终切换

数据模块变化至少覆盖标准数据目录、外部来源、物化、SDK
和最终切换的零兼容边界中受影响的链路：

```bash
(cd apps/api && ../../infra/quant-development/.venv/bin/python -m pytest \
  tests/test_data_platform_catalog_api.py \
  tests/test_standard_data_module.py \
  tests/test_data_platform_g7_milestone.py \
  tests/test_data_cutover_backend_switch.py \
  tests/test_data_module_legacy_inventory.py \
  -q)
```

验收重点是标准数据目录、来源配置、不可变分区与读取快照保持可追溯，来源或转换失败不会静默变成成功。运行和排障见[数据平台手册](../operations/data-platform.md)。

### 风控与订单

```bash
(cd apps/api && ../../infra/quant-development/.venv/bin/python -m pytest \
  tests/test_risk_engine.py \
  tests/test_order_state_machine.py \
  tests/test_broker_safety.py \
  tests/test_broker_adapter.py \
  -q)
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
npm run test --workspace web -- src/features/data-platform/data-sources-workspace.test.tsx
npm run test --workspace web -- src/features/data-platform/data-operations-workspace.test.tsx
npm run test --workspace web -- src/features/research/research-center.test.tsx
npm run test --workspace web -- src/features/trading/trading-rebalance-panel.test.tsx
npm run test --workspace web -- src/features/settings/settings-connections-panel.test.tsx
npm run test --workspace web -- src/features/review/review-center.test.tsx
npm run test --workspace web -- src/test/page-state-catalog.test.ts
npm run test --workspace web -- src/components/layout/main-shell.test.tsx
```

改动 API schema 时同时核对 `src/types`、API client、错误映射和组件测试；改动路由、服务端组件或依赖时追加 `npm run build --workspace web`。

## 前端图形化测试

需要真实浏览器交互、截图核验或视觉回归时，优先通过 Use Computer 或 Chrome 插件操作桌面 Chrome。遇到锁屏、插件无法连接或桌面工具不可用时，直接使用 Playwright 的无界面 Chrome。若本机没有可用的 Chrome，可使用 Playwright 的无界面 Chromium。使用独立浏览器会话和当前开发环境，按相同的步骤验收。

1. 启动真实 development 环境。
2. 覆盖主要成功路径、空态、加载态、错误态和恢复动作。
3. 检查键盘操作、焦点、表单标签、禁用态和响应式布局。
4. 分别按首次访问和日常使用检查共享布局、页头与页面各状态。确认页面范围、字段提示、关键口径和恢复路径易于理解，辅助说明与控件正确关联，主要内容容易找到。
5. 记录浏览器与运行方式、访问路径、操作步骤、预期与实际结果。必要时保留截图；涉及系统菜单、原生弹窗等仅能在桌面确认的步骤，单独标记待验证。

## 文档与结构验证

文档调整至少执行：

```bash
git diff --check
rg -n "<旧文件名或旧路径>" README.md AGENTS.md docs scripts
```

还应检查 Markdown 相对链接、入口可达性和唯一权威来源。新增测试说明必须写明目的、命令、预期结果和失败处理。
