# 里程碑 12 券商适配和小资金实盘准备 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 在不默认开启真实下单的前提下，建立券商适配、安全门、紧急停止和小资金实盘前置工作流。

**Architecture:** 复用 M9 订单状态机和模拟成交链路，新增 broker domain 存储连接状态、安全开关和凭证元数据。真实或 sandbox 提交流程必须经过安全门服务，再交给 `BrokerAdapter`；生产默认关闭真实写入，紧急停止可全局、组合和 adapter 分层阻断。

**Tech Stack:** FastAPI、SQLAlchemy 2.x、Alembic、Pydantic、Next.js App Router、React、TypeScript、Vitest。

---

## 当前基线

```text
起始分支：main
开发分支：codex/milestone-12-broker-adapter
前置里程碑：M0-M11 已完成，M11 polish 已合并到 main
版本边界：不要移动 v0.12.0；M12 对应后续 v0.13.0
安全边界：不接入真实券商 SDK，不提交真实订单，先实现合约、安全门和 paper/sandbox adapter
未跟踪文件：.vscode/ 保持不处理
```

## 文件结构

- Create: `apps/api/app/models/broker.py`，保存 broker connection、credential metadata、safety switch。
- Modify: `apps/api/app/models/__init__.py`，导出新增模型。
- Modify: `apps/api/app/models/auth.py`、`apps/api/app/models/portfolio.py`，补充关系类型。
- Create: `apps/api/alembic/versions/20260517_0012_broker_adapter.py`，新增 M12 基础表。
- Create: `apps/api/tests/test_broker_models.py`，覆盖唯一约束、级联和默认关闭。
- Modify: `apps/api/app/orders/broker.py`，扩展 adapter 合约和结果类型。
- Create: `apps/api/app/orders/paper.py`，实现 paper broker adapter。
- Create: `apps/api/tests/test_broker_adapter.py`，覆盖 adapter 合约和幂等返回。
- Create: `apps/api/app/services/broker_safety.py`，集中执行实盘安全门。
- Create: `apps/api/tests/test_broker_safety.py`，覆盖默认关闭、紧急停止、额度、白名单。
- Modify: `apps/api/app/services/orders.py`，订单提交前调用安全门并写审计。
- Modify: `apps/api/app/api/v1/orders.py`、`apps/api/app/schemas/order.py`，暴露 submit mode 和安全门结果。
- Create: `apps/api/app/api/v1/brokers.py`、`apps/api/app/schemas/broker.py`，提供 broker 状态和开关 API。
- Modify: `apps/api/app/api/v1/__init__.py`、`apps/api/app/main.py`，注册 brokers router。
- Create: `apps/web/src/features/brokers/broker-status.tsx`，小资金实盘准备页。
- Create: `apps/web/src/features/brokers/broker-status.test.tsx`，覆盖默认关闭和紧急停止展示。
- Create: `apps/web/src/app/(main)/brokers/page.tsx`，路由入口。
- Modify: `apps/web/src/components/layout/app-shell.tsx`，增加“券商”导航入口。
- Modify: `apps/web/src/lib/api.ts`，增加 brokers API client。
- Modify: `docs/api.md`、`docs/testing.md`、`docs/implementation_plan.md`、`docs/development_handoff.md`，记录 M12 进度、API 和验证。

## 任务 1：Broker 基础存储模型

- [x] 写失败测试：同一用户下 `broker_connections` 的 `broker_type + environment` 唯一。
- [x] 写失败测试：同一连接下 `broker_credentials.key_name` 唯一，密文只保存引用和脱敏提示。
- [x] 写失败测试：`broker_safety_switches` 默认为 disabled，且支持 `global`、`portfolio`、`adapter` 三种 scope。
- [x] 写失败测试：删除 Portfolio 会级联删除 portfolio scope safety switch。
- [x] 实现 `BrokerConnection`、`BrokerCredential`、`BrokerSafetySwitch` 模型和关系。
- [x] 编写 Alembic 0012 迁移，包含索引、唯一约束和 downgrade。
- [x] 运行任务级验证。
- [x] 小步提交。

验证：

```bash
cd apps/api
uv run pytest tests/test_broker_models.py -q
uv run ruff check app/models/broker.py app/models/__init__.py app/models/auth.py app/models/portfolio.py tests/test_broker_models.py alembic/versions/20260517_0012_broker_adapter.py
uv run mypy app
uv run alembic upgrade head
uv run alembic downgrade 20260517_0011
uv run alembic upgrade head
cd ../..
git diff --check
```

预期结果：

```text
broker_models pytest：通过
API targeted ruff：All checks passed
API mypy：通过
Alembic 0012 -> 0011 -> 0012：通过
git diff --check：通过
```

实际结果：

```text
按 TDD 逐条确认失败后实现。
broker_models pytest：4 passed。
API targeted ruff：All checks passed。
API mypy：88 个源文件检查通过。
Alembic 0012 -> 0011 -> 0012：通过。
git diff --check：通过。
提交：3e7289f 功能：增加 M12 券商基础模型。
```

## 任务 2：Adapter 合约和 Paper Adapter

- [x] 写失败测试：`BrokerAdapter.submit_order()` 接收标准订单请求并返回 broker_order_id、client_order_id、status 和 raw_response。
- [x] 写失败测试：同一 `client_order_id` 重复提交到 paper adapter 返回同一个结果。
- [x] 写失败测试：paper adapter 不产生真实成交，返回 `accepted` 或 `rejected` 状态供订单状态同步使用。
- [x] 实现 `BrokerOrderRequest`、`BrokerOrderResult`、`BrokerAccountSnapshot`、`BrokerAdapterError`。
- [x] 实现 `PaperBrokerAdapter` 的内存幂等提交和账户快照。
- [x] 保留 `SimulatedBrokerAdapter.simulate_fill()` 给 M9 模拟成交链路使用。
- [x] 运行任务级验证。
- [x] 小步提交。

验证：

```bash
cd apps/api
uv run pytest tests/test_broker_adapter.py -q
uv run ruff check app/orders/broker.py app/orders/paper.py tests/test_broker_adapter.py
uv run mypy app
cd ../..
git diff --check
```

预期结果：

```text
broker_adapter pytest：通过
API targeted ruff：All checks passed
API mypy：通过
git diff --check：通过
```

实际结果：

```text
按 TDD 确认 app.orders.paper 不存在后实现。
broker_adapter pytest：4 passed。
order_service 回归 pytest：9 passed。
API targeted ruff：All checks passed。
API mypy：89 个源文件检查通过。
git diff --check：通过。
提交：9bcaebc 功能：增加 Paper 券商适配器。
```

## 任务 3：实盘安全门服务

- [x] 写失败测试：未启用 live trading 配置时，`live` broker submit 被 `BLOCK`。
- [x] 写失败测试：全局 emergency stop active 时，所有 broker submit 被 `BLOCK`。
- [x] 写失败测试：portfolio scope safety switch active 时，仅对应组合被 `BLOCK`。
- [x] 写失败测试：adapter scope safety switch active 时，仅对应 `broker_type/environment` 被 `BLOCK`。
- [x] 写失败测试：单笔金额超过 `max_order_amount` 被 `BLOCK`。
- [x] 写失败测试：标的不在 `allowed_symbols` 白名单时被 `BLOCK`。
- [x] 实现 `BrokerSafetyDecision` 和 `check_broker_submit_safety()`。
- [x] 安全门结果写入审计日志，details 包含触发规则和订单上下文。
- [x] 运行任务级验证。
- [x] 小步提交。

验证：

```bash
cd apps/api
uv run pytest tests/test_broker_safety.py -q
uv run ruff check app/services/broker_safety.py tests/test_broker_safety.py
uv run mypy app
cd ../..
git diff --check
```

预期结果：

```text
broker_safety pytest：通过
API targeted ruff：All checks passed
API mypy：通过
git diff --check：通过
```

实际结果：

```text
按 TDD 确认 app.services.broker_safety 不存在后实现。
broker_safety pytest：7 passed。
API targeted ruff：All checks passed。
API mypy：90 个源文件检查通过。
git diff --check：通过。
提交：7ecb4ef 功能：增加券商提交安全门。
```

## 任务 4：订单提交接入安全门和 Paper Adapter

- [x] 写失败测试：默认 `submit_order_plan(..., broker_type="paper", environment="sandbox")` 因安全门未开启返回 `OrderApprovalError`。
- [x] 写失败测试：安全门通过后提交 paper adapter，订单保存 `broker_type="paper"`、`client_order_id` 和 submitted 状态。
- [x] 写失败测试：安全门 `BLOCK` 时写 `orders.submit_blocked` 审计，且不创建订单。
- [x] 写失败测试：重复 idempotency key 返回同一个订单，不重复调用 adapter。
- [x] 修改 `submit_order_plan()` 参数，增加 `environment` 和可注入 adapter。
- [x] 将 M9 simulated 默认路径保持兼容，模拟成交继续走 `simulate_fill_order()`。
- [x] 运行订单服务和 API 回归验证。
- [x] 小步提交。

验证：

```bash
cd apps/api
uv run pytest tests/test_order_service.py -q
uv run pytest tests/test_order_api.py -q
uv run ruff check app/services/orders.py tests/test_order_service.py tests/test_order_api.py
uv run mypy app
cd ../..
git diff --check
```

预期结果：

```text
order_service/order_api pytest：通过
API targeted ruff：All checks passed
API mypy：通过
git diff --check：通过
```

实际结果：

```text
按 TDD 确认 submit_order_plan 不支持 environment/adapter/settings 后实现。
order_service pytest：13 passed。
order_api pytest：9 passed。
broker_safety 回归 pytest：7 passed。
API targeted ruff：All checks passed。
API mypy：90 个源文件检查通过。
git diff --check：通过。
提交：62708dd 功能：订单提交接入券商安全门。
```

## 任务 5：Broker 状态和安全开关 API

- [x] 写失败测试：未登录访问 broker 状态 API 被拒绝。
- [x] 写失败测试：broker 状态 API 返回连接状态、安全门摘要、紧急停止状态和 live trading 默认关闭。
- [x] 写失败测试：启用或关闭 safety switch 会写审计日志。
- [x] 实现 broker schema、service helper 和 `/api/v1/brokers/status`。
- [x] 实现 `/api/v1/brokers/safety-switches` 列表和 upsert。
- [x] 更新 `docs/api.md`。
- [x] 运行任务级验证。
- [x] 小步提交。

验证：

```bash
cd apps/api
uv run pytest tests/test_broker_api.py -q
uv run pytest -q
uv run ruff check app/api/v1/brokers.py app/schemas/broker.py tests/test_broker_api.py
uv run mypy app
cd ../..
git diff --check
```

预期结果：

```text
broker_api pytest：通过
API pytest 全量：通过
API targeted ruff：All checks passed
API mypy：通过
git diff --check：通过
```

实际结果：

```text
按 TDD 确认 /api/v1/brokers/* 未注册返回 404 后实现。
broker_api pytest：3 passed。
API pytest 全量：通过。
API targeted ruff：All checks passed。
API mypy：92 个源文件检查通过。
git diff --check：通过。
提交：dfbe38c 功能：增加券商状态和安全开关 API。
```

## 任务 6：小资金实盘前置 UI

- [x] 写失败测试：`/brokers` 展示 live trading 默认关闭、paper adapter 状态和紧急停止状态。
- [x] 写失败测试：当全局 emergency stop active 时，页面展示阻断状态和最近更新时间。
- [x] 实现 brokers API client。
- [x] 实现 `BrokerStatus` 页面组件。
- [x] 将“券商”加入认证后导航。
- [x] 运行前端任务级验证。
- [x] 小步提交。

验证：

```bash
npm run test --workspace web -- src/features/brokers/broker-status.test.tsx
npm run test --workspace web
npm run lint --workspace web
npm run typecheck --workspace web
npm run build --workspace web
git diff --check
```

预期结果：

```text
broker-status.test.tsx：通过
Web Vitest：通过
Web lint/typecheck/build：通过，路由列表包含 /brokers
git diff --check：通过
```

实际结果：

```text
按 TDD 确认 broker-status 组件不存在后实现。
broker-status.test.tsx：3 passed。
Web Vitest：20 个测试文件、63 个测试通过。
Web lint：通过。
Web typecheck：通过。
Web build：通过，路由列表包含 /brokers。
本地 /brokers：HTTP 200。
Browser 工具未提供本地浏览器控制能力，本轮使用 Next.js dev server + curl HTTP 冒烟。
dev server 已停止，端口 3000 无监听进程。
git diff --check：通过。
提交：1e15de4 功能：增加券商状态前置页面。
```

## 任务 7：M12 收口文档和完整验证

- [x] 更新 `docs/testing.md`，记录 broker model、adapter、安全门、API 和前端验证命令。
- [x] 更新 `docs/implementation_plan.md`，将 M12 状态改为前置闭环已完成并记录已完成切片。
- [x] 更新 `docs/development_handoff.md`，记录当前分支、最近提交、验证结果、下一步和不要移动 v0.12.0。
- [x] 运行完整后端验证。
- [x] 运行完整前端验证。
- [x] 运行 Alembic 0012 -> 0011 -> 0012 回滚验证。
- [x] 运行本地 `/brokers` 路由 HTTP 冒烟。
- [x] 小步提交。

验证：

```bash
cd apps/api
uv run pytest -q
uv run ruff check .
uv run mypy app
uv run alembic upgrade head
uv run alembic downgrade 20260517_0011
uv run alembic upgrade head
cd ../..
npm run test --workspace web
npm run lint --workspace web
npm run typecheck --workspace web
npm run build --workspace web
npm run dev --workspace web -- --port 3000
curl --noproxy '*' -I http://127.0.0.1:3000/brokers
git diff --check
```

预期结果：

```text
API pytest：通过
API ruff：All checks passed
API mypy：Success: no issues found in 92 source files
Alembic 0012 -> 0011 -> 0012：通过
Web Vitest：20 个测试文件、63 个测试通过
Web lint/typecheck/build：通过，build 路由列表包含 /brokers
/brokers：HTTP 200
Browser 工具未提供本地浏览器控制能力，本轮使用 Next.js dev server + curl HTTP 冒烟
git diff --check：通过
dev server 已停止，端口 3000 无监听进程
```

## 自检记录

- Spec coverage：覆盖 M12 建议目标中的 adapter 合约、paper/sandbox adapter、安全门、紧急停止、只读状态 UI、文档和验证。
- Placeholder scan：未使用 TBD、TODO、implement later 或未定义函数名。
- Type consistency：`broker_type`、`environment`、`client_order_id`、`scope_type`、`scope_id`、`is_active` 在模型、服务、API 和前端计划中保持一致。
