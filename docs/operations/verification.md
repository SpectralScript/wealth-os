# 验证指南

更新时间：2026-06-03

测试强度随交易风险增长。V0 的最低收口标准是 API 全量测试、API lint/typecheck、Web lint/typecheck/test/build、迁移冒烟和 `git diff --check`；V1 每个切片还需要补充对应 DataHub、真实数据或工作流验证。

## 当前完整验证

在仓库根目录执行：

```bash
uv run --project apps/api pytest -q
uv run --project apps/api ruff check .
uv run --project apps/api mypy app
npm run lint --workspace web
npm run typecheck --workspace web
npm run test --workspace web
npm run build --workspace web
git diff --check
```

结果记录写入 [开发记录](../planning/change-log.md)。当前最近完整结果早于部分最新 DataHub 可用性提交，发布或合并前必须重新运行完整验证。

## DataHub 当前切片验收

用于验证 V1 DataHub 数据项、数据源、运行记录、原始抓取和通用落库：

```bash
uv run --project apps/api pytest \
  apps/api/tests/test_datahub_api.py \
  apps/api/tests/test_datahub_ashare_master_job.py \
  apps/api/tests/test_datahub_daily_bar_job.py \
  apps/api/tests/test_stock_research_catalog.py \
  apps/api/tests/test_stock_research_raw_job.py \
  apps/api/tests/test_stock_research_adapter_job.py \
  apps/api/tests/test_datahub_models.py \
  -q
uv run --project apps/api ruff check apps/api/app/datahub apps/api/app/api/v1/data.py
cd apps/api && uv run mypy app
npm run test --workspace web -- src/features/data/data-center.test.tsx src/features/data/data-item-model.test.ts src/features/data/data-dimension-filters.test.ts
npm run build --workspace web
git diff --check
```

预期：

- A 股主数据、交易日历、日 K、复权因子和基础财务可以通过 DataHub job 服务写入。
- 数据项 catalog、provider catalog、source selection、job workbench、quality issue 和 lineage API 通过。
- 股票投研 raw job 可以写入 raw snapshot，并通过 adapter 写入 `data_item_records`。
- 前端 `/data/items`、`/data/sources`、`/data/runs` 相关测试通过。
- Web build 输出包含 `/data`、`/data/items`、`/data/sources`、`/data/runs` route。

失败处理方向：

- provider 测试失败：先检查 provider catalog、配置字段、token 状态和 health check。
- DataJob 测试失败：检查 provider record、job 状态、写入统计、lineage 和 quality issue。
- raw job 测试失败：检查 `DataItemSpec`、`ProviderApiSpec`、raw fetcher、adapter registry 和 key_hash。
- DataCenter 测试失败：检查工作区路由、筛选状态、默认选中和 API client payload。

## 数据库迁移验证

使用临时 SQLite 文件做迁移冒烟：

```bash
cd apps/api
DATABASE_URL=sqlite:////private/tmp/wealth_quant_alembic.sqlite uv run alembic upgrade head
DATABASE_URL=sqlite:////private/tmp/wealth_quant_alembic.sqlite uv run alembic downgrade 20260530_0016
DATABASE_URL=sqlite:////private/tmp/wealth_quant_alembic.sqlite uv run alembic upgrade head
```

预期：

- 空库可以升级到最新 head。
- 最新 DataHub 通用数据项迁移可以回滚到 `20260530_0016`。
- 回滚后可以重新升级到 head。

## 关键后端测试

按领域定向验证：

```bash
uv run --project apps/api pytest apps/api/tests/test_auth.py -q
uv run --project apps/api pytest apps/api/tests/test_market_master_data.py -q
uv run --project apps/api pytest apps/api/tests/test_market_data_import.py -q
uv run --project apps/api pytest apps/api/tests/test_datahub_models.py apps/api/tests/test_datahub_api.py -q
uv run --project apps/api pytest apps/api/tests/test_tushare_provider.py apps/api/tests/test_akshare_provider.py -q
uv run --project apps/api pytest apps/api/tests/test_data_quality_rules.py apps/api/tests/test_datahub_daily_bar_job.py apps/api/tests/test_datahub_ashare_master_job.py -q
uv run --project apps/api pytest apps/api/tests/test_stock_research_catalog.py apps/api/tests/test_stock_research_raw_job.py apps/api/tests/test_stock_research_adapter_job.py -q
uv run --project apps/api pytest apps/api/tests/test_watchlist_api.py -q
uv run --project apps/api pytest apps/api/tests/test_news_api.py -q
uv run --project apps/api pytest apps/api/tests/test_strategy_api.py -q
uv run --project apps/api pytest apps/api/tests/test_backtest_api.py -q
uv run --project apps/api pytest apps/api/tests/test_portfolio_api.py apps/api/tests/test_risk_api.py -q
uv run --project apps/api pytest apps/api/tests/test_order_api.py -q
uv run --project apps/api pytest apps/api/tests/test_trading_api.py -q
uv run --project apps/api pytest apps/api/tests/test_review_api.py -q
uv run --project apps/api pytest apps/api/tests/test_settings_api.py apps/api/tests/test_system_api.py -q
uv run --project apps/api pytest apps/api/tests/test_broker_api.py -q
```

交易相关重点：

```bash
uv run --project apps/api pytest apps/api/tests/test_risk_engine.py -q
uv run --project apps/api pytest apps/api/tests/test_order_state_machine.py -q
uv run --project apps/api pytest apps/api/tests/test_order_service.py -q
uv run --project apps/api pytest apps/api/tests/test_broker_safety.py -q
uv run --project apps/api pytest apps/api/tests/test_broker_adapter.py -q
```

必须覆盖：

- `BLOCK` 风控不能批准订单。
- `WARN` 风控批准前必须填写说明。
- 订单重复 `idempotency_key` 不重复创建。
- 非法 `side`、非法 `order_type` 和空 `idempotency_key` 被 schema 拒绝。
- `broker_live_trading_enabled=false` 时非模拟提交被阻断。
- 全局、组合和 adapter 紧急停止可阻断提交。
- viewer 角色不能更新券商安全开关。

## 关键前端测试

全量：

```bash
npm run test --workspace web
```

定向：

```bash
npm run test --workspace web -- src/features/data/data-center.test.tsx
npm run test --workspace web -- "src/app/(main)/workflow-centers.test.tsx"
npm run test --workspace web -- "src/app/(main)/legacy-redirects.test.ts"
npm run test --workspace web -- src/components/layout/main-shell.test.tsx
npm run test --workspace web -- src/features/research/research-center.test.tsx
npm run test --workspace web -- src/features/trading/trading-center.test.tsx
npm run test --workspace web -- src/features/settings/settings-center.test.tsx
npm run test --workspace web -- src/features/review/review-center.test.tsx
```

必须覆盖：

- DataHub 拆分为数据项管理、数据源管理、同步与运行记录。
- 数据项页负责来源选择、质量处理和按需同步。
- 数据源页负责连接配置、探活证据和原始接口。
- 运行记录页负责任务状态、过滤、分页和审计。
- 研究中心、交易中心和设置中心能稳定展示工作区入口。
- 交易中心拆分账户与持仓、交易计划、订单执行、成交记录、风控与安全，并保留旧 `/orders`、`/portfolio`、`/risk` 入口重定向。
- 设置中心覆盖交易接入、系统状态、账户安全和旧 `/brokers`、`/system`、`/settings/sessions` 入口重定向。
- `BLOCK` 禁用批准按钮，`WARN` 填写说明后才允许批准。
- 复盘中心切换组合后按当前组合加载复盘和绩效。

## 前端图形化测试工具

当前端变更需要进行真实浏览器交互、截图核验、视觉检查或图形化冒烟时，统一使用 Use Computer 或 Chrome 插件，并调用 Chrome 进行测试。

执行要求：

- 优先通过 Chrome 完成页面打开、点击、输入、截图和状态核验。
- 不要随机改用其他浏览器自动化、截图或图形化测试方式。
- 如果 Use Computer 和 Chrome 插件不可用，必须先说明不可用原因，并在用户确认后再采用替代方案。

## CLI 和导入验证

市场主数据 dry run：

```bash
cd apps/api
uv run python -m app.cli.market_import --input-dir tests/fixtures/market_master_csv --dry-run
```

日 K 导入：

```bash
cd apps/api
uv run python -m app.cli.market_data_import --input-file tests/fixtures/daily_bars_csv/daily_bars.csv
```

DataHub A 股日 K fixture 同步：

```bash
cd apps/api
DATABASE_URL=sqlite:////private/tmp/wealth_quant_datahub_daily_bars.db uv run alembic upgrade head
uv run python -m app.cli.datahub_daily_bars \
  --fixture-file tests/fixtures/datahub/tushare/daily.json \
  --symbols 600000.SH \
  --start 2026-05-14 \
  --end 2026-05-14 \
  --database-url sqlite:////private/tmp/wealth_quant_datahub_daily_bars.db
```

详细运行和排障见 [DataHub 运行](datahub.md)。

新闻导入：

```bash
cd apps/api
uv run python -m app.cli.news_import --input-file tests/fixtures/news_csv/news.csv
```

策略运行：

```bash
cd apps/api
uv run python -m app.cli.strategy_run \
  --strategy simple_momentum \
  --market CN \
  --symbol 600000.SS \
  --database-url sqlite:////private/tmp/wealth_quant_strategy_cli.db
```

回测运行：

```bash
cd apps/api
uv run python -m app.cli.backtest_run \
  --strategy simple_momentum \
  --market CN \
  --symbol 600000.SS \
  --start 2026-05-11 \
  --end 2026-05-15 \
  --initial-cash 100000 \
  --database-url sqlite:////private/tmp/wealth_quant_backtest_cli.db
```

## 生产配置验证

生产 Compose：

```bash
docker compose -f compose.prod.yml --env-file .env.production.example config
docker compose -f compose.prod.yml --env-file .env.production.example --profile monitoring config
docker compose -f compose.prod.yml --env-file .env.production.example --profile analytics --profile object-storage config
```

镜像构建：

```bash
docker build -f infra/docker/api.Dockerfile -t wealth-quant-api:smoke .
docker build -f infra/docker/web.Dockerfile -t wealth-quant-web:smoke .
```

运维脚本语法和 dry run：

```bash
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
```

## 路由冒烟

启动本地 Web 后检查关键页面：

```bash
npm run dev --workspace web -- --port 3000
curl --noproxy '*' -I http://127.0.0.1:3000/dashboard
curl --noproxy '*' -I http://127.0.0.1:3000/data/items
curl --noproxy '*' -I http://127.0.0.1:3000/data/sources
curl --noproxy '*' -I http://127.0.0.1:3000/data/runs
curl --noproxy '*' -I http://127.0.0.1:3000/research
curl --noproxy '*' -I http://127.0.0.1:3000/trading
curl --noproxy '*' -I http://127.0.0.1:3000/settings
curl --noproxy '*' -I http://127.0.0.1:3000/settings/system
```

预期均返回 `HTTP/1.1 200 OK` 或等效 200 响应。

旧入口重定向可选检查：

```bash
curl --noproxy '*' -I http://127.0.0.1:3000/system
curl --noproxy '*' -I http://127.0.0.1:3000/orders
curl --noproxy '*' -I http://127.0.0.1:3000/portfolio
curl --noproxy '*' -I http://127.0.0.1:3000/risk
```

预期返回 `307`、`308` 或等效重定向响应，并指向对应的新工作流入口。

## 文档要求

新增或修改测试文档时，必须说明：

- 测试目的。
- 执行命令。
- 预期结果。
- 失败后的处理方向。

命令、路径、工具名、API path 和 enum 值保留英文原文。
