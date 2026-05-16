# 里程碑 9 订单草稿和模拟交易 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 建立订单草稿、人工确认和模拟成交闭环，让 M6 信号、M8 风控和组合持仓可以进入可审计的 L2 交易流程。

**Architecture:** M9 第一版只做模拟交易，不接真实券商。订单草稿先绑定用户、组合、证券和交易意图，提交确认前必须复用 M8 风控检查；`BLOCK` 结果不允许批准，`WARN` 结果必须填写人工说明，批准、拒绝和模拟成交写审计日志。模拟成交通过本地 `BrokerAdapter` 边界更新订单、成交、组合持仓和现金流水，所有交易写接口预留幂等键。

**Tech Stack:** FastAPI、SQLAlchemy 2.x、Alembic、Pydantic、pytest、Ruff、mypy、Next.js、TypeScript、Vitest。

---

## 分支

当前开发分支：

```text
codex/milestone-9-orders-simulation
```

## 文件结构

后端：

- Create: `apps/api/app/models/order.py`，定义 `OrderPlan`、`Order`、`Trade`。
- Modify: `apps/api/app/models/auth.py`，增加用户到订单草稿、订单和成交的关系。
- Modify: `apps/api/app/models/portfolio.py`，增加组合到账户订单、成交的关系。
- Modify: `apps/api/app/models/__init__.py`，导出 M9 模型。
- Create: `apps/api/alembic/versions/20260517_0009_orders_simulation.py`，创建订单草稿、订单和成交表。
- Create: `apps/api/app/orders/state_machine.py`，封装订单草稿和订单状态转换。
- Create: `apps/api/app/orders/broker.py`，定义 `BrokerAdapter` 协议和模拟成交结果。
- Create: `apps/api/app/orders/simulated.py`，实现模拟券商适配器。
- Create: `apps/api/app/services/orders.py`，封装草稿创建、风控检查、批准、拒绝、模拟执行、幂等键和审计。
- Create: `apps/api/app/schemas/order.py`，定义订单 API schema。
- Create: `apps/api/app/api/v1/orders.py`，提供认证后订单 API。
- Modify: `apps/api/app/api/v1/orders.py`，提供订单草稿、订单和成交只读列表 API。
- Modify: `apps/api/app/main.py`，注册 orders router。
- Create: `apps/api/tests/test_order_models.py`。
- Create: `apps/api/tests/test_order_state_machine.py`。
- Create: `apps/api/tests/test_order_service.py`。
- Create: `apps/api/tests/test_order_api.py`。

前端：

- Create: `apps/web/src/types/order.ts`。
- Modify: `apps/web/src/lib/api-client.ts`，新增订单 API client。
- Create: `apps/web/src/features/orders/order-center.tsx`。
- Create: `apps/web/src/features/orders/order-center.test.tsx`。
- Create: `apps/web/src/app/(main)/orders/page.tsx`。
- Modify: `apps/web/src/components/layout/main-shell.tsx`，增加“订单”入口。
- Modify: `apps/web/src/features/strategy/strategy-center.tsx`，提供从信号进入订单草稿的入口。

文档：

- Modify: `docs/api.md`，记录 orders API。
- Modify: `docs/testing.md`，记录 M9 验证命令。
- Modify: `docs/implementation_plan.md`，记录 M9 进度。
- Modify: `docs/development_handoff.md`，记录当前分支、M9 进度和下一步。

## 数据契约

第一版模型字段：

```text
order_plans:
  id, user_id, portfolio_id, source_type, source_id, market, symbol, side,
  order_type, quantity, limit_price, estimated_amount, status,
  risk_status, risk_result_id, warn_reason, submitted_at, approved_at,
  rejected_at, created_at, updated_at

orders:
  id, user_id, portfolio_id, account_id, order_plan_id, broker_type,
  client_order_id, idempotency_key, market, symbol, side, order_type,
  quantity, limit_price, status, submitted_at, filled_at, canceled_at,
  rejection_reason, created_at, updated_at

trades:
  id, user_id, portfolio_id, account_id, order_id, broker_type,
  execution_id, market, symbol, side, quantity, price, amount, fee,
  currency, traded_at, created_at
```

第一版状态值：

```text
order_plans.status: draft, risk_checked, approved, rejected, submitted, filled
order_plans.risk_status: PENDING, PASS, WARN, BLOCK
orders.status: pending_submit, submitted, partially_filled, filled, rejected, canceled
orders.broker_type: simulated
orders.side: buy, sell
orders.order_type: limit, market
```

## 任务 1：订单存储模型和状态机基础

- [x] 写失败测试：同一用户下 `Order.client_order_id` 不能重复。
- [x] 写失败测试：同一用户下 `Order.idempotency_key` 不能重复。
- [x] 写失败测试：删除 `OrderPlan` 会级联删除关联 `Order` 和 `Trade`。
- [x] 写失败测试：订单草稿非法状态转换会抛出 `InvalidOrderStateTransition`。
- [x] 写失败测试：订单非法状态转换会抛出 `InvalidOrderStateTransition`。
- [x] 创建 `OrderPlan`、`Order`、`Trade` 模型。
- [x] 在 `apps/api/app/models/auth.py` 增加用户关系。
- [x] 在 `apps/api/app/models/portfolio.py` 增加组合和账户关系。
- [x] 在 `apps/api/app/models/__init__.py` 导出新模型。
- [x] 创建 Alembic 迁移 `20260517_0009_orders_simulation.py`。
- [x] 运行并确认迁移可回滚：

```bash
cd apps/api
uv run pytest tests/test_order_models.py tests/test_order_state_machine.py -q
uv run alembic upgrade head
uv run alembic downgrade 20260515_0008
uv run alembic upgrade head
uv run ruff check app/models/order.py app/models/auth.py app/models/portfolio.py app/models/__init__.py app/orders tests/test_order_models.py tests/test_order_state_machine.py alembic/versions/20260517_0009_orders_simulation.py
uv run mypy app
```

验证记录：

```text
uv run pytest tests/test_order_models.py tests/test_order_state_machine.py -q -> 7 passed
uv run pytest -q -> passed
uv run alembic upgrade head -> 20260515_0008 -> 20260517_0009
uv run alembic downgrade 20260515_0008 -> 20260517_0009 -> 20260515_0008
uv run alembic upgrade head -> 20260515_0008 -> 20260517_0009
uv run ruff check app/models/order.py app/models/auth.py app/models/portfolio.py app/models/__init__.py app/orders tests/test_order_models.py tests/test_order_state_machine.py alembic/versions/20260517_0009_orders_simulation.py -> passed
uv run mypy app -> passed，76 个源文件检查通过
```

- [x] 提交：

```bash
git add apps/api/app/models/order.py apps/api/app/models/auth.py apps/api/app/models/portfolio.py apps/api/app/models/__init__.py apps/api/app/orders apps/api/alembic/versions/20260517_0009_orders_simulation.py apps/api/tests/test_order_models.py apps/api/tests/test_order_state_machine.py docs/superpowers/plans/2026-05-17-milestone-9-orders-simulation.md
git commit -m "功能：增加订单存储模型和状态机"
```

提交记录：

```text
4b4984d 功能：增加订单存储模型和状态机
```

## 任务 2：订单草稿服务和风控门禁

- [x] 写失败测试：从信号或手工输入创建订单草稿，初始状态为 `draft`，风控状态为 `PENDING`。
- [x] 写失败测试：执行风控后 `PASS` 草稿进入 `risk_checked`。
- [x] 写失败测试：风控 `BLOCK` 草稿不能批准。
- [x] 写失败测试：风控 `WARN` 草稿没有 `warn_reason` 时不能批准。
- [x] 写失败测试：批准和拒绝都会写 `AuditLog`。
- [x] 实现 `apps/api/app/services/orders.py` 草稿创建、风控检查、批准和拒绝。
- [x] 运行：

```bash
cd apps/api
uv run pytest tests/test_order_service.py -q
uv run pytest -q
uv run ruff check app/services/orders.py tests/test_order_service.py
uv run mypy app
```

验证记录：

```text
uv run pytest tests/test_order_service.py -q -> 5 passed
uv run pytest -q -> passed
uv run ruff check app/services/orders.py tests/test_order_service.py -> passed
uv run mypy app -> passed，77 个源文件检查通过
```

## 任务 3：模拟券商和成交入账

- [x] 写失败测试：批准后的买入订单可模拟成交并生成 `Trade`。
- [x] 写失败测试：模拟买入成交会扣减账户现金并创建 `CashMovement`。
- [x] 写失败测试：模拟卖出成交会增加账户现金并减少 `Position.quantity`。
- [x] 写失败测试：重复提交相同 `idempotency_key` 返回同一个订单。
- [x] 实现 `BrokerAdapter` 协议和 `SimulatedBrokerAdapter`。
- [x] 在 `orders.py` 服务中接入模拟成交和组合更新。
- [x] 运行：

```bash
cd apps/api
uv run pytest tests/test_order_service.py -q
uv run pytest -q
uv run ruff check app/orders app/services/orders.py tests/test_order_service.py
uv run mypy app
```

验证记录：

```text
uv run pytest tests/test_order_service.py -q -> 9 passed
uv run pytest -q -> passed
uv run ruff check app/orders app/services/orders.py tests/test_order_service.py -> passed
uv run mypy app -> passed，79 个源文件检查通过
```

## 任务 4：认证后订单 API

- [x] 写失败测试：未登录访问订单 API 被拒绝。
- [x] 写失败测试：`POST /api/v1/orders/plans` 创建订单草稿。
- [x] 写失败测试：`POST /api/v1/orders/plans/{plan_id}/risk-check` 执行风控。
- [x] 写失败测试：`POST /api/v1/orders/plans/{plan_id}/approve` 按 `PASS` / `WARN` / `BLOCK` 规则批准。
- [x] 写失败测试：`POST /api/v1/orders/plans/{plan_id}/reject` 拒绝草稿。
- [x] 写失败测试：`POST /api/v1/orders/{order_id}/simulate-fill` 生成模拟成交。
- [x] 创建并注册 `apps/api/app/api/v1/orders.py`。
- [x] 更新 `docs/api.md`。
- [x] 运行：

```bash
cd apps/api
uv run pytest tests/test_order_api.py -q
uv run pytest -q
uv run ruff check app/api/v1/orders.py app/schemas/order.py tests/test_order_api.py
uv run mypy app
```

验证记录：

```text
uv run pytest tests/test_order_api.py -q -> 7 passed
uv run pytest -q -> passed
uv run ruff check app/api/v1/orders.py app/schemas/order.py tests/test_order_api.py -> passed
uv run mypy app -> passed，81 个源文件检查通过
```

## 任务 5：前端订单中心

- [x] 写失败测试：订单中心展示草稿列表、风险状态和订单时间线空态。
- [x] 写失败测试：`BLOCK` 草稿禁用批准动作。
- [x] 写失败测试：`WARN` 草稿批准前必须填写说明。
- [x] 实现订单 API client 和类型。
- [x] 实现 `/orders` 页面和导航入口。
- [x] 实现策略中心生效信号创建订单草稿入口，订单中心支持 URL 参数预填。
- [x] 运行：

```bash
npm run test --workspace web -- src/features/orders/order-center.test.tsx
npm run test --workspace web
npm run lint --workspace web
npm run typecheck --workspace web
npm run build --workspace web
```

验证记录：

```text
npm run test --workspace web -- src/features/orders/order-center.test.tsx -> 3 passed
npm run test --workspace web -- src/features/strategy/strategy-center.test.tsx src/features/orders/order-center.test.tsx -> 8 passed
npm run test --workspace web -> 51 passed
npm run lint --workspace web -> passed
npm run typecheck --workspace web -> passed
npm run build --workspace web -> passed，路由列表包含 /orders
本地 /orders 路由冒烟：curl --noproxy '*' -I http://localhost:3000/orders -> HTTP/1.1 200 OK
dev server 已停止，端口 3000 无监听进程
```

## 任务 6：M9 收口

- [x] 更新 `docs/testing.md`、`docs/implementation_plan.md`、`docs/development_handoff.md`。
- [x] 运行完整验证：

```bash
cd apps/api
uv run pytest -q
uv run ruff check .
uv run mypy app
uv run alembic upgrade head
uv run alembic downgrade 20260515_0008
uv run alembic upgrade head
cd ../..
npm run test --workspace web
npm run lint --workspace web
npm run typecheck --workspace web
npm run build --workspace web
git diff --check
```

- [x] 本地 `/orders` 路由 HTTP 200 冒烟。
- [x] 提交收口文档。

验证记录：

```text
uv run pytest -q -> passed
uv run ruff check . -> passed
uv run mypy app -> passed，81 个源文件检查通过
uv run alembic upgrade head -> passed
uv run alembic downgrade 20260515_0008 -> 20260517_0009 -> 20260515_0008
uv run alembic upgrade head -> 20260515_0008 -> 20260517_0009
npm run test --workspace web -> 51 passed
npm run lint --workspace web -> passed
npm run typecheck --workspace web -> passed
npm run build --workspace web -> passed，路由列表包含 /orders 和 /strategies
本地 /orders 路由冒烟：curl --noproxy '*' -I http://localhost:3000/orders -> HTTP/1.1 200 OK
dev server 已停止，端口 3000 无监听进程
git diff --check -> passed
```

## 任务 7：M9 合并前订单历史增强

- [x] 写失败测试：`GET /api/v1/orders/plans` 只返回当前用户订单草稿历史。
- [x] 写失败测试：`GET /api/v1/orders` 和 `GET /api/v1/orders/trades` 只返回当前用户订单和成交历史。
- [x] 写失败测试：订单中心启动时加载历史草稿、订单和成交，并展示在订单时间线。
- [x] 实现 `list_order_plans`、`list_orders`、`list_trades` 服务查询。
- [x] 实现订单草稿、订单和成交只读列表 API，支持 `limit` / `offset`。
- [x] 实现前端 API client 和订单中心历史加载。
- [x] 更新 `docs/api.md`、`docs/testing.md` 和 `docs/implementation_plan.md`。
- [x] 运行合并前完整验证并提交。

验证记录：

```text
uv run pytest tests/test_order_api.py -q -> 9 passed
uv run ruff check app/api/v1/orders.py app/services/orders.py tests/test_order_api.py -> passed
uv run pytest -q -> passed
uv run ruff check . -> passed
uv run mypy app -> passed，81 个源文件检查通过
uv run alembic upgrade head -> passed
uv run alembic downgrade 20260515_0008 -> 20260517_0009 -> 20260515_0008
uv run alembic upgrade head -> 20260515_0008 -> 20260517_0009
npm run test --workspace web -- src/features/orders/order-center.test.tsx -> 4 passed
npm run test --workspace web -> 52 passed
npm run lint --workspace web -> passed
npm run typecheck --workspace web -> passed
npm run build --workspace web -> passed，路由列表包含 /orders
git diff --check -> passed
```

## 自检记录

```text
规格覆盖：M9 要求的订单草稿、状态机、风控门禁、人工批准/拒绝、模拟成交、幂等键和审计均已映射到任务 1-4；前端订单确认页和导航映射到任务 5；文档和验证映射到任务 6；合并前订单历史列表增强映射到任务 7。
占位符扫描：无 TBD/TODO/implement later。
类型一致性：OrderPlan、Order、Trade、risk_status、idempotency_key、BrokerAdapter 命名在任务间保持一致。
```
