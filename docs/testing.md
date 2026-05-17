# 测试指南

测试强度应随风险增长。交易规则、回测、风控和订单状态流转在后续里程碑中必须具备更严格覆盖。

## 当前检查

API：

```bash
uv run --project apps/api pytest -q
uv run --project apps/api pytest tests/test_market_master_data.py -q
uv run --project apps/api pytest tests/test_market_data_provider.py -q
uv run --project apps/api pytest tests/test_market_data_import.py -q
uv run --project apps/api pytest tests/test_market_data_api.py -q
uv run --project apps/api pytest tests/test_market_data_api.py tests/test_watchlist_api.py -q
uv run --project apps/api pytest tests/test_watchlist_models.py -q
uv run --project apps/api pytest tests/test_watchlist_api.py -q
uv run --project apps/api pytest tests/test_watchlist_api.py::test_update_watchlist_item_changes_editable_fields -q
uv run --project apps/api pytest tests/test_news_models.py -q
uv run --project apps/api pytest tests/test_news_import.py -q
uv run --project apps/api pytest tests/test_news_api.py -q
uv run --project apps/api pytest tests/test_strategy_models.py -q
uv run --project apps/api pytest tests/test_strategy_engine.py -q
uv run --project apps/api pytest tests/test_strategy_signal_service.py -q
uv run --project apps/api pytest tests/test_strategy_api.py -q
uv run --project apps/api ruff check app tests/test_market_data_import.py
uv run --project apps/api python -m app.cli.market_import --input-dir /path/to/market-csv
uv run --project apps/api python -m app.cli.market_data_import --input-file tests/fixtures/daily_bars_csv/daily_bars.csv
uv run --project apps/api python -m app.cli.news_import --input-file tests/fixtures/news_csv/news.csv
uv run --project apps/api python -m app.cli.strategy_run --strategy simple_momentum --market CN --symbol 600000.SS --database-url sqlite:////private/tmp/wealth_quant_strategy_cli.db
uv run --project apps/api python -m app.cli.market_import --input-dir tests/fixtures/market_master_csv --dry-run
uv run --project apps/api ruff check .
uv run --project apps/api mypy app
uv run --project apps/api pytest tests/test_auth.py -q
```

市场主数据迁移冒烟：

```bash
cd apps/api
uv run alembic upgrade head
uv run alembic downgrade 20260513_0001
uv run alembic upgrade head
```

Web：

```bash
npm run lint --workspace web
npm run typecheck --workspace web
npm run test --workspace web
npm run test --workspace web -- src/features/market/market-format.test.ts
npm run test --workspace web -- src/features/market/instrument-list.test.tsx src/features/market/market-overview.test.tsx
npm run test --workspace web -- src/features/market/instrument-detail.test.tsx
npm run test --workspace web -- src/features/market-data/market-data-overview.test.tsx
npm run test --workspace web -- src/features/news/news-radar.test.tsx
npm run test --workspace web -- src/features/strategy/strategy-center.test.tsx
npm run test --workspace web -- src/features/system/system-status.test.tsx
npm run test --workspace web -- src/features/watchlist/watchlist-overview.test.tsx
npm run test --workspace web -- src/features/auth/session-storage.test.ts src/features/auth/session-navigation.test.ts src/components/layout/protected-route.test.tsx
npm run build --workspace web
```

M10 生产部署配置验证：

```bash
docker build -f infra/docker/api.Dockerfile -t wealth-quant-api:m10-smoke .
docker build -f infra/docker/web.Dockerfile -t wealth-quant-web:m10-smoke .
docker compose -f compose.prod.yml --env-file .env.production.example config
docker compose -f compose.prod.yml --env-file .env.production.example --profile monitoring config
docker compose -f compose.prod.yml --env-file .env.production.example --profile analytics --profile object-storage config
docker run --rm --entrypoint promtool -v "$PWD/infra/prometheus/prometheus.yml:/etc/prometheus/prometheus.yml:ro" prom/prometheus:v3.7.3 check config /etc/prometheus/prometheus.yml
python3 -m json.tool infra/grafana/dashboards/wealth-quant-overview.json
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

预期结果：

- API 和 Web 生产镜像可以构建。
- 默认生产 Compose 只发布 Caddy 的 `80` 和 `443`。
- `monitoring` profile 可解析 Prometheus / Grafana 服务，且不发布宿主机端口。
- `analytics` 和 `object-storage` profiles 可解析 ClickHouse / MinIO 服务，且不发布宿主机端口。
- Prometheus 配置通过 `promtool check config`。
- Grafana overview dashboard JSON 可解析。
- 备份、恢复、MinIO 同步和健康检查脚本语法检查通过。
- 备份、恢复、MinIO 同步 dry run 输出计划执行的关键命令。
- 部署脚本 dry run 输出备份、拉取、启动、迁移和健康检查步骤。
- `git diff --check` 通过。

M10 系统状态页验证：

```bash
cd apps/api
uv run pytest tests/test_system_api.py -q
uv run ruff check app/api/v1/system.py app/schemas/system.py tests/test_system_api.py
uv run mypy app
uv run pytest -q
cd ../..
npm run test --workspace web -- src/features/system/system-status.test.tsx
npm run test --workspace web
npm run lint --workspace web
npm run typecheck --workspace web
npm run build --workspace web
git diff --check
```

预期结果：

- 系统状态 API 未登录拒绝，登录后返回 service、version、environment、checked_at、database、backups、deployment。
- 前端 `/system` 页面展示数据库、备份和部署状态。
- Web build 路由列表包含 `/system`。

M11 复盘和收益归因存储模型验证：

```bash
cd apps/api
uv run pytest tests/test_review_models.py -q
uv run ruff check app/models/review.py app/models/auth.py app/models/portfolio.py app/models/order.py app/models/__init__.py tests/test_review_models.py alembic/versions/20260517_0011_review_attribution.py
uv run mypy app
uv run alembic upgrade head
uv run alembic downgrade 20260517_0009
uv run alembic upgrade head
```

预期结果：

- 复盘模型测试覆盖每日复盘、单笔复盘、月度复盘、日度绩效唯一约束。
- 删除成交会级联删除单笔复盘和错误复盘。
- 删除组合会级联删除每日、周度、月度、回撤复盘和日度绩效。
- Alembic `20260517_0011` 可以回滚到 `20260517_0009` 并重新升级。

M11 复盘服务验证：

```bash
cd apps/api
uv run pytest tests/test_review_service.py -q
uv run ruff check app/services/reviews.py tests/test_review_service.py
uv run mypy app
```

预期结果：

- 每日复盘创建时生成默认模板字段。
- 同一用户、组合和日期重复保存每日复盘时更新原记录并写审计。
- 单笔复盘只能关联当前用户自己的成交。
- 同一成交重复保存单笔复盘时更新原记录并写审计。
- 错误复盘能关联当前用户的单笔复盘并写审计。
- 每日复盘列表按当前用户隔离，并按日期倒序返回。

M11 收益归因服务验证：

```bash
cd apps/api
uv run pytest tests/test_performance_attribution_service.py -q
uv run ruff check app/services/reviews.py tests/test_performance_attribution_service.py
uv run mypy app
```

预期结果：

- 日度收益率按扣除现金流后的权益变化计算。
- 第一版归因明细写入 `PerformanceDaily.attribution`。
- 月度复盘聚合交易日数、收益率、已实现盈亏、未实现盈亏、费用、总盈亏和错误分类计数。

M11 复盘 API 验证：

```bash
cd apps/api
uv run pytest tests/test_review_api.py -q
uv run ruff check app/api/v1/reviews.py app/schemas/review.py app/services/reviews.py tests/test_review_api.py
uv run mypy app
```

预期结果：

- 未认证访问复盘 API 被拒绝。
- 当前用户可以创建、更新并查询每日复盘。
- 当前用户可以创建、更新并按成交查询单笔复盘。
- 当前用户可以创建错误复盘。
- 日度绩效 API 按组合和日期范围筛选，并拒绝访问其他用户组合。
- 月度复盘 API 可以聚合日度绩效和错误分类。

M11 前端复盘和归因页面验证：

```bash
npm run test --workspace web -- src/features/review/review-center.test.tsx
npm run test --workspace web
npm run lint --workspace web
npm run typecheck --workspace web
npm run build --workspace web
npm run dev --workspace web -- --port 3000
curl --noproxy '*' -I http://127.0.0.1:3000/reviews
curl --noproxy '*' -I http://127.0.0.1:3000/performance
```

预期结果：

- 复盘中心展示每日复盘空态。
- 每日复盘表单使用当前本地日期，可以提交市场摘要、纪律评分和下一步。
- 组合下拉切换后，会按当前组合重新加载每日复盘和收益归因。
- 单笔复盘表单可以从当前组合的最近成交下拉选择成交，并提交交易逻辑、执行复盘、交易结论和经验教训。
- 收益归因摘要展示最近日收益率、盈亏和费用。
- 月报生成按钮使用当前本地年月调用月报 API 并展示成功状态。
- Web build 路由列表包含 `/reviews` 和 `/performance`。

M11 收口验证结果：

```text
API pytest：通过。
API ruff：All checks passed。
API mypy：87 个源文件检查通过。
Alembic 0011 -> 0009 -> 0011：通过。
review-center.test.tsx：4 passed。
Web Vitest：19 个测试文件、58 个测试通过。
Web lint：通过。
Web typecheck：通过。
Web build：通过，路由列表包含 /reviews 和 /performance。
本地 /reviews：HTTP 200。
本地 /performance：HTTP 200。
dev server 已停止，端口 3000 无监听进程。
git diff --check：通过。
```

M11 复盘中心小整理验证结果：

```text
review-center.test.tsx：6 passed。
Web Vitest：19 个测试文件、60 个测试通过。
Web lint：通过。
Web typecheck：通过。
Web build：通过，路由列表包含 /reviews 和 /performance。
本地 /reviews：HTTP 200。
本地 /performance：HTTP 200。
dev server 已停止，端口 3000 无监听进程。
```

M12 Broker 基础存储模型验证：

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

- broker connection 在同一用户下按 `broker_type + environment` 唯一。
- broker credential 在同一连接下按 `key_name` 唯一，只保存密文引用和脱敏提示。
- broker safety switch 默认为关闭，支持 `global`、`portfolio`、`adapter` scope。
- 删除组合会级联删除 portfolio scope safety switch。
- Alembic `20260517_0012` 可以回滚到 `20260517_0011` 并重新升级。

当前结果：

```text
broker_models pytest：4 passed。
API targeted ruff：All checks passed。
API mypy：88 个源文件检查通过。
Alembic 0012 -> 0011 -> 0012：通过。
git diff --check：通过。
```

M12 Adapter 合约和 Paper Adapter 验证：

```bash
cd apps/api
uv run pytest tests/test_broker_adapter.py -q
uv run pytest tests/test_order_service.py -q
uv run ruff check app/orders/broker.py app/orders/paper.py app/services/orders.py tests/test_broker_adapter.py
uv run mypy app
cd ../..
git diff --check
```

预期结果：

- `BrokerAdapter.submit_order()` 接收标准订单请求并返回 broker order 结果。
- paper adapter 对同一 `client_order_id` 幂等返回同一个结果。
- paper adapter 不产生真实成交，返回 `accepted` 和 `filled_quantity=0`。
- M9 `SimulatedBrokerAdapter.simulate_fill()` 模拟成交链路保持可用。

当前结果：

```text
broker_adapter pytest：4 passed。
order_service 回归 pytest：9 passed。
API targeted ruff：All checks passed。
API mypy：89 个源文件检查通过。
git diff --check：通过。
```

M12 实盘安全门服务验证：

```bash
cd apps/api
uv run pytest tests/test_broker_safety.py -q
uv run ruff check app/services/broker_safety.py tests/test_broker_safety.py app/core/config.py
uv run mypy app
cd ../..
git diff --check
```

预期结果：

- `broker_live_trading_enabled` 未开启时，`live/production` 提交被 `BLOCK`。
- 全局 emergency stop 阻断所有 broker submit。
- portfolio scope safety switch 只阻断对应组合。
- adapter scope safety switch 只阻断对应 `broker_type/environment`。
- 单笔金额超过 `max_order_amount` 被 `BLOCK`。
- 标的不在 `allowed_symbols` 白名单时被 `BLOCK`。
- 每次安全门检查写 `broker.safety_check` 审计日志，details 包含订单上下文和触发规则。

当前结果：

```text
broker_safety pytest：7 passed。
API targeted ruff：All checks passed。
API mypy：90 个源文件检查通过。
git diff --check：通过。
```

M12 订单提交接入安全门和 Paper Adapter 验证：

```bash
cd apps/api
uv run pytest tests/test_order_service.py -q
uv run pytest tests/test_order_api.py -q
uv run pytest tests/test_broker_safety.py -q
uv run ruff check app/services/orders.py app/api/v1/orders.py app/schemas/order.py tests/test_order_service.py tests/test_order_api.py
uv run mypy app
cd ../..
git diff --check
```

预期结果：

- 默认 `broker_type=paper` / `environment=sandbox` 提交因 broker submit 未启用被 `OrderApprovalError` 阻断。
- 安全门通过后，paper adapter 接收提交，订单保存为 `broker_type=paper`、`client_order_id=paper-<idempotency_key>` 和 `submitted`。
- 安全门 `BLOCK` 时写 `orders.submit_blocked` 审计日志，不创建订单。
- 重复 idempotency key 返回同一个订单，不重复调用 adapter。
- 原 M9 simulated 默认路径和 `simulate_fill_order()` 保持可用。

当前结果：

```text
order_service pytest：13 passed。
order_api pytest：9 passed。
broker_safety 回归 pytest：7 passed。
API targeted ruff：All checks passed。
API mypy：90 个源文件检查通过。
git diff --check：通过。
```

M12 Broker 状态和安全开关 API 验证：

```bash
cd apps/api
uv run pytest tests/test_broker_api.py -q
uv run pytest -q
uv run ruff check app/api/v1/brokers.py app/schemas/broker.py tests/test_broker_api.py app/main.py
uv run mypy app
cd ../..
git diff --check
```

预期结果：

- 未登录访问 `GET /api/v1/brokers/status` 返回 401。
- broker status API 返回当前用户 broker connections、安全开关、紧急停止摘要和 live trading 默认关闭。
- `POST /api/v1/brokers/safety-switches` 可以创建或更新安全开关，并写 `broker.safety_switch_upsert` 审计日志。
- portfolio scope safety switch 只能绑定当前用户自己的组合。

当前结果：

```text
broker_api pytest：3 passed。
API pytest 全量：通过。
API targeted ruff：All checks passed。
API mypy：92 个源文件检查通过。
git diff --check：通过。
```

M12 小资金实盘前置 UI 验证：

```bash
npm run test --workspace web -- src/features/brokers/broker-status.test.tsx
npm run test --workspace web
npm run lint --workspace web
npm run typecheck --workspace web
npm run build --workspace web
npm run dev --workspace web -- --port 3000
curl --noproxy '*' -I http://localhost:3000/brokers
git diff --check
```

预期结果：

- `/brokers` 展示 live trading 默认关闭、紧急停止状态、paper adapter 连接状态和安全开关列表。
- 全局 emergency stop active 时，页面展示阻断状态、原因和最近更新时间。
- 未登录时展示登录提示，不请求 broker status API。
- 认证后导航包含“券商”入口。
- Web build 路由列表包含 `/brokers`。

当前结果：

```text
broker-status.test.tsx：3 passed。
Web Vitest：20 个测试文件、63 个测试通过。
Web lint：通过。
Web typecheck：通过。
Web build：通过，路由列表包含 /brokers。
本地 /brokers：HTTP 200。
Browser 工具未提供本地浏览器控制能力，本轮使用 Next.js dev server + curl HTTP 冒烟。
dev server 已停止，端口 3000 无监听进程。
git diff --check：通过。
```

2026-05-17 M12 收口验证结果：

```text
API pytest：通过。
API ruff：All checks passed。
API mypy：Success: no issues found in 92 source files。
Alembic 0012 -> 0011 -> 0012：通过。
Web Vitest：20 个测试文件、63 个测试通过。
Web lint：通过。
Web typecheck：通过。
Web build：通过，路由列表包含 /brokers。
本地 /brokers：HTTP 200。
Browser 工具未提供本地浏览器控制能力，本轮使用 Next.js dev server + curl HTTP 冒烟。
dev server 已停止，端口 3000 无监听进程。
git diff --check：通过。
```

备注：

- 首次 Web 全量 Vitest 曾出现一次 `review-center.test.tsx` 的非复现失败；单文件重跑通过，第二次全量重跑 20 个测试文件、63 个测试通过，未改生产代码。

2026-05-17 M12 本地合并后验证结果：

```text
合并提交：f5610a4 合并：里程碑 12 券商适配。
API pytest：通过。
API ruff：All checks passed。
API mypy：Success: no issues found in 92 source files。
Alembic upgrade head：通过。
Web Vitest：20 个测试文件、63 个测试通过。
Web lint：通过。
Web typecheck：通过。
Web build：通过，路由列表包含 /brokers。
git diff --check：通过。
```

2026-05-17 M10 收口验证结果：

```text
API pytest：通过。
API ruff：All checks passed。
API mypy：83 个源文件检查通过。
Alembic upgrade head：通过。
Web Vitest：54 passed。
Web lint：通过。
Web typecheck：通过。
Web build：通过，路由列表包含 /system。
API Docker build：通过。
Web Docker build：通过，路由列表包含 /system。
三条生产 Compose config：通过。
备份、恢复、MinIO、健康检查和部署脚本 bash -n：通过。
备份、恢复、ClickHouse、MinIO 和 deploy dry run：通过。
Caddy validate：Valid configuration。
Prometheus promtool：SUCCESS。
Grafana dashboard JSON：通过。
git diff --check：通过。
```

M5 新闻公告雷达收口验证：

```bash
cd apps/api
uv run pytest -q
uv run ruff check .
uv run mypy app
uv run alembic upgrade head
uv run alembic downgrade 20260515_0004
uv run alembic upgrade head
cd ../..
npm run test --workspace web
npm run lint --workspace web
npm run typecheck --workspace web
npm run build --workspace web
git diff --check
```

M6 策略和信号建模切片验证：

```bash
cd apps/api
uv run pytest tests/test_strategy_models.py -q
uv run pytest -q
uv run ruff check app/models/strategy.py app/models/__init__.py tests/test_strategy_models.py alembic/versions/20260515_0006_strategy_signals.py
uv run mypy app
uv run alembic upgrade head
uv run alembic downgrade 20260515_0005
uv run alembic upgrade head
cd ../..
git diff --check
```

M6 策略引擎切片验证：

```bash
cd apps/api
uv run pytest tests/test_strategy_engine.py -q
uv run pytest -q
uv run ruff check app/strategies tests/test_strategy_engine.py
uv run mypy app
cd ../..
git diff --check
```

M6 策略信号生成切片验证：

```bash
cd apps/api
uv run pytest tests/test_strategy_signal_service.py -q
uv run python -m app.cli.strategy_run --strategy simple_momentum --market CN --symbol 600000.SS --database-url sqlite:////private/tmp/wealth_quant_strategy_cli.db
uv run pytest -q
uv run ruff check app tests/test_strategy_signal_service.py
uv run mypy app
cd ../..
git diff --check
```

M6 策略和信号 API 切片验证：

```bash
cd apps/api
uv run pytest tests/test_strategy_api.py -q
uv run pytest -q
uv run ruff check .
uv run mypy app
cd ../..
git diff --check
```

M6 前端策略中心切片验证：

```bash
npm run test --workspace web -- src/features/strategy/strategy-center.test.tsx
npm run test --workspace web
npm run lint --workspace web
npm run typecheck --workspace web
npm run build --workspace web
npm run dev --workspace web -- --port 3000
curl --noproxy '*' -I http://127.0.0.1:3000/strategies
git diff --check
```

M6 证券详情和驾驶舱信号摘要切片验证：

```bash
npm run test --workspace web -- src/features/market/instrument-detail.test.tsx
npm run test --workspace web -- src/features/dashboard/foundation-dashboard.test.tsx
npm run test --workspace web
npm run lint --workspace web
npm run typecheck --workspace web
npm run build --workspace web
git diff --check
```

M6 策略和信号收口验证：

```bash
cd apps/api
uv run pytest -q
uv run ruff check .
uv run mypy app
uv run alembic upgrade head
uv run alembic downgrade 20260515_0005
uv run alembic upgrade head
cd ../..
npm run test --workspace web
npm run lint --workspace web
npm run typecheck --workspace web
npm run build --workspace web
npm run dev --workspace web -- --port 3000
curl --noproxy '*' -I http://127.0.0.1:3000/strategies
curl --noproxy '*' http://127.0.0.1:3000/strategies
git diff --check
```

预期结果：

- API 测试、Ruff、mypy 和 Alembic 回滚/升级全部通过。
- Web 测试、lint、typecheck 和 build 全部通过，build 路由列表包含 `/strategies`。
- `/strategies` 本地路由返回 HTTP 200，HTML 包含 `/_next/static/chunks/app/(main)/strategies/page.js`。

M7 回测系统收口验证命令：

```bash
cd apps/api
uv run pytest tests/test_backtest_models.py -q
uv run pytest tests/test_backtest_engine.py -q
uv run pytest tests/test_backtest_service.py -q
uv run pytest tests/test_backtest_api.py -q
uv run python -m app.cli.backtest_run --strategy simple_momentum --market CN --symbol 600000.SS --start 2026-05-11 --end 2026-05-15 --initial-cash 100000 --database-url sqlite:////private/tmp/wealth_quant_backtest_cli.db
uv run pytest -q
uv run ruff check .
uv run mypy app
uv run alembic upgrade head
uv run alembic downgrade 20260515_0006
uv run alembic upgrade head
cd ../..
npm run test --workspace web -- src/features/backtest/backtest-center.test.tsx
npm run test --workspace web
npm run lint --workspace web
npm run typecheck --workspace web
npm run build --workspace web
npm run dev --workspace web -- --port 3000
curl --noproxy '*' -I http://127.0.0.1:3000/backtests
git diff --check
```

预期结果：

- 回测模型、引擎、服务和 API 测试全部通过。
- 回测 CLI 输出包含 `strategy=simple_momentum`、`status=completed`、`final_equity=`、`trade_count=`。
- Alembic 可从 M7 回滚到 `20260515_0006` 并重新升级。
- Web 回测中心测试、lint、typecheck 和 build 全部通过。
- `/backtests` 本地路由返回 HTTP 200。

2026-05-15 M7 收口验证结果：

```text
API pytest：通过
API ruff：All checks passed
API mypy：通过
Alembic 0007 -> 0006 -> 0007：通过
Web Vitest：43 passed
Web lint / typecheck / build：通过，build 路由列表包含 /backtests
本地 /backtests：HTTP/1.1 200 OK
git diff --check：通过
```

M8 组合和风控收口验证命令：

```bash
cd apps/api
uv run pytest tests/test_portfolio_models.py -q
uv run pytest tests/test_portfolio_service.py -q
uv run pytest tests/test_risk_engine.py -q
uv run pytest tests/test_portfolio_api.py tests/test_risk_api.py -q
uv run pytest -q
uv run ruff check .
uv run mypy app
uv run alembic upgrade head
uv run alembic downgrade 20260515_0007
uv run alembic upgrade head
cd ../..
npm run test --workspace web -- src/features/portfolio/portfolio-overview.test.tsx src/features/risk/risk-center.test.tsx
npm run test --workspace web
npm run lint --workspace web
npm run typecheck --workspace web
npm run build --workspace web
npm run dev --workspace web -- --port 3000
curl --noproxy '*' -I http://127.0.0.1:3000/portfolio
curl --noproxy '*' -I http://127.0.0.1:3000/risk
git diff --check
```

预期结果：

- 组合模型、组合服务、风控引擎和组合/风控 API 测试全部通过。
- Alembic 可从 M8 回滚到 `20260515_0007` 并重新升级。
- Web 组合和风控中心测试、lint、typecheck 和 build 全部通过。
- `/portfolio` 和 `/risk` 本地路由返回 HTTP 200。

2026-05-15 M8 收口验证结果：

```text
API pytest：通过
API ruff：All checks passed
API mypy：通过
Alembic 0008 -> 0007 -> 0008：通过
Web Vitest：47 passed
Web lint / typecheck / build：通过，build 路由列表包含 /portfolio 和 /risk
本地 /portfolio：HTTP/1.1 200 OK
本地 /risk：HTTP/1.1 200 OK
git diff --check：通过
```

M9 订单草稿和模拟交易收口验证命令：

```bash
cd apps/api
uv run pytest tests/test_order_models.py -q
uv run pytest tests/test_order_state_machine.py -q
uv run pytest tests/test_order_service.py -q
uv run pytest tests/test_order_api.py -q
uv run pytest -q
uv run ruff check .
uv run mypy app
uv run alembic upgrade head
uv run alembic downgrade 20260515_0008
uv run alembic upgrade head
cd ../..
npm run test --workspace web -- src/features/orders/order-center.test.tsx
npm run test --workspace web
npm run lint --workspace web
npm run typecheck --workspace web
npm run build --workspace web
npm run dev --workspace web -- --port 3000
curl --noproxy '*' -I http://localhost:3000/orders
git diff --check
```

预期结果：

- 订单模型、状态机、服务和 API 测试全部通过。
- 订单 API 覆盖当前用户隔离的草稿、订单和成交历史列表。
- Alembic 可从 M9 回滚到 `20260515_0008` 并重新升级。
- Web 订单中心历史加载测试、lint、typecheck 和 build 全部通过。
- build 路由列表包含 `/orders`。
- `/orders` 本地路由返回 HTTP 200。

2026-05-17 M9 收口验证结果：

```text
API pytest：通过
API ruff：All checks passed
API mypy：通过，81 个源文件检查通过
Alembic 0009 -> 0008 -> 0009：通过
Web Vitest：52 passed
Web lint / typecheck / build：通过，build 路由列表包含 /orders 和 /strategies
本地 /orders：HTTP/1.1 200 OK
git diff --check：通过
```

Docker：

```bash
docker compose -f compose.dev.yml config
```

## 后续必备测试套件

- 市场规则场景测试。
- 数据质量检查。
- 策略信号测试。
- 回测 golden dataset 一致性测试。
- 风控规则测试。
- 订单状态机测试。
- 前端桌面端和移动端冒烟测试。

## 文档要求

新增测试文档必须使用中文说明测试目的、命令、预期结果和失败处理方式。命令、路径和工具名可保留英文。
