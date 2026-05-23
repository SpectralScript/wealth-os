# 测试指南

更新时间：2026-05-21
当前范围：M0-M12 + V1-M1 + V1-M2 A 股 DataHub 收口态 + V1-M2.5 可用性/真实数据入口

测试强度随交易风险增长。当前大版本的最低收口标准是 API 全量测试、API lint/typecheck、Web lint/typecheck/test/build、迁移冒烟和 `git diff --check`。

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

最近一次结果：

```text
API pytest：203 passed
API ruff：All checks passed
API mypy：97 source files passed
Web lint：passed
Web typecheck：passed
Web Vitest：21 files / 71 tests passed
Web build：passed
git diff --check：passed
```

## V1-M2 DataHub A 股收口验收

用于验证当前 `codex/v1-m2-ashare-datahub` 分支是否达到“可运行、可验收、可交接”：

```bash
uv run --project apps/api pytest apps/api/tests/test_market_data_models_v1.py apps/api/tests/test_market_data_provider.py apps/api/tests/test_market_data_import.py apps/api/tests/test_datahub_api.py apps/api/tests/test_tushare_provider.py apps/api/tests/test_akshare_provider.py apps/api/tests/test_data_quality_rules.py apps/api/tests/test_datahub_daily_bar_job.py apps/api/tests/test_market_data_api.py -q
uv run --project apps/api ruff check .
cd apps/api && uv run mypy app
uv run --project apps/web npm test -- data-center.test.tsx instrument-detail.test.tsx watchlist-overview.test.tsx --run
uv run --project apps/web npm run lint
uv run --project apps/web npm run typecheck
uv run --project apps/web npm run build
git diff --check
```

预期：

- API targeted pytest 全部通过。
- API ruff 和 mypy 通过。
- Web DataCenter、股票画像、自选股 targeted Vitest 全部通过。
- Web lint、typecheck、build 通过，build 输出包含 `/data` route。
- `git diff --check` 无输出。

失败处理方向：

- provider 测试失败：先检查 fixture normalizer、字段名和 symbol 归一化。
- DataJob 测试失败：检查 provider record、job 状态、lineage 和 quality issue 写入。
- profile freshness 测试失败：检查 market calendar、latest daily bar 和 open issue 查询。
- DataCenter 测试失败：检查 `runDataJob` payload 是否仍使用 `params.start/end`。

## V1-M2.5 系统可用性和真实数据入口验收

用于验证当前 `codex/v1-m2-usability-realdata` 分支是否把 DataHub 从“日 K 单点同步”推进到“前端可选择同步真实 A 股基础数据集，并可一键启动 A 股数据引导”：

```bash
uv run --project apps/api pytest apps/api/tests/test_datahub_ashare_master_job.py apps/api/tests/test_tushare_provider.py apps/api/tests/test_datahub_api.py -q
uv run --project apps/api ruff check apps/api/app/datahub/jobs/ashare_datasets.py apps/api/app/datahub/providers/tushare_provider.py apps/api/app/api/v1/data.py apps/api/tests/test_datahub_ashare_master_job.py apps/api/tests/test_tushare_provider.py apps/api/tests/test_datahub_api.py
cd apps/api && uv run mypy app
uv run --project apps/web npm test -- data-center.test.tsx --run
uv run --project apps/web npm run lint
uv run --project apps/web npm run typecheck
uv run --project apps/web npm run build
git diff --check
```

预期：

- `cn_a_instruments`、`cn_a_trade_calendar`、`cn_a_adj_factors`、`cn_a_finance_basic` 可以通过 DataHub job 服务落表并写 lineage。
- TuShare provider 可通过注入 transport 拉取证券主数据、交易日历、复权因子和基础财务。
- `POST /api/v1/data/jobs/run` 的 `execute_now=true` 支持 A 股主数据集，不再只支持 `cn_a_daily_bars`。
- 前端 `/data` 手动同步表单可以选择 A 股数据集，并为不同数据集生成正确 payload。
- `/api/v1/data/bootstrap/ashare` 返回 `TUSHARE_TOKEN` 是否配置、provider 是否 ready 和六步引导状态。
- `/api/v1/data/bootstrap/ashare/run` 按 `provider_check -> cn_a_instruments -> cn_a_trade_calendar -> cn_a_daily_bars -> cn_a_adj_factors -> cn_a_finance_basic` 顺序执行。
- 前端 `/data` 显示 `TUSHARE_TOKEN 已配置/未配置`，token 未配置时禁用“一键启动数据”。

## 数据库迁移验证

使用临时 SQLite 文件做迁移冒烟：

```bash
cd apps/api
DATABASE_URL=sqlite:////private/tmp/wealth_quant_alembic.sqlite uv run alembic upgrade head
DATABASE_URL=sqlite:////private/tmp/wealth_quant_alembic.sqlite uv run alembic downgrade 20260517_0011
DATABASE_URL=sqlite:////private/tmp/wealth_quant_alembic.sqlite uv run alembic upgrade head
```

预期：

- 空库可以升级到最新 head。
- 最新 M12 迁移可以回滚到 `20260517_0011`。
- 回滚后可以重新升级到 head。

## 关键后端测试

按领域定向验证：

```bash
uv run --project apps/api pytest apps/api/tests/test_auth.py -q
uv run --project apps/api pytest apps/api/tests/test_market_master_data.py -q
uv run --project apps/api pytest apps/api/tests/test_market_data_import.py -q
uv run --project apps/api pytest apps/api/tests/test_datahub_models.py apps/api/tests/test_datahub_api.py -q
uv run --project apps/api pytest apps/api/tests/test_market_data_models_v1.py -q
uv run --project apps/api pytest apps/api/tests/test_tushare_provider.py apps/api/tests/test_akshare_provider.py apps/api/tests/test_data_quality_rules.py apps/api/tests/test_datahub_daily_bar_job.py -q
uv run --project apps/api pytest apps/api/tests/test_watchlist_api.py -q
uv run --project apps/api pytest apps/api/tests/test_news_api.py -q
uv run --project apps/api pytest apps/api/tests/test_strategy_api.py -q
uv run --project apps/api pytest apps/api/tests/test_backtest_api.py -q
uv run --project apps/api pytest apps/api/tests/test_portfolio_api.py apps/api/tests/test_risk_api.py -q
uv run --project apps/api pytest apps/api/tests/test_order_api.py -q
uv run --project apps/api pytest apps/api/tests/test_review_api.py -q
uv run --project apps/api pytest apps/api/tests/test_broker_api.py -q
uv run --project apps/api pytest apps/api/tests/test_system_api.py -q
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
npm run test --workspace web -- src/features/orders/order-center.test.tsx
npm run test --workspace web -- src/features/review/review-center.test.tsx
npm run test --workspace web -- src/features/brokers/broker-status.test.tsx
npm run test --workspace web -- src/features/system/system-status.test.tsx
npm run test --workspace web -- src/features/data/data-center.test.tsx
```

必须覆盖：

- 订单中心展示草稿、风险状态和订单时间线。
- `BLOCK` 禁用批准按钮。
- `WARN` 填写说明后才允许批准。
- 复盘中心切换组合后按当前组合加载复盘和绩效。
- 成交列表刷新后会清空已不存在的单笔复盘成交。
- 券商状态页展示实盘写入开关、紧急停止、连接和安全开关。
- 数据中心拆分为数据项管理、数据源管理、同步与运行记录；数据项页负责来源选择、质量处理和按需同步，数据源页负责连接配置、探活证据和依赖数据项，运行记录页负责任务状态和审计。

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

如果使用新的临时 SQLite 文件，先对同一个 URL 执行 Alembic 迁移；否则 CLI 会因缺少 `data_providers` 等表失败。

TuShare-backed DataHub A 股日 K 同步：

```bash
cd apps/api
TUSHARE_TOKEN=<your-token> uv run python -m app.cli.datahub_daily_bars \
  --provider-code tushare \
  --job-code manual_cn_a_daily_bars \
  --symbols 600000.SH,000001.SZ \
  --start 2026-05-14 \
  --end 2026-05-16
```

详细运行和排障见 `docs/datahub_v1_m2_runbook.md`。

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

监控配置：

```bash
docker run --rm --entrypoint promtool \
  -v "$PWD/infra/prometheus/prometheus.yml:/etc/prometheus/prometheus.yml:ro" \
  prom/prometheus:v3.7.3 check config /etc/prometheus/prometheus.yml
python3 -m json.tool infra/grafana/dashboards/wealth-quant-overview.json
```

## 路由冒烟

启动本地 Web 后检查关键页面：

```bash
npm run dev --workspace web -- --port 3000
curl --noproxy '*' -I http://127.0.0.1:3000/dashboard
curl --noproxy '*' -I http://127.0.0.1:3000/orders
curl --noproxy '*' -I http://127.0.0.1:3000/reviews
curl --noproxy '*' -I http://127.0.0.1:3000/brokers
curl --noproxy '*' -I http://127.0.0.1:3000/system
```

预期均返回 `HTTP/1.1 200 OK` 或等效 200 响应。

## 文档要求

新增或修改测试文档时，必须说明：

- 测试目的。
- 执行命令。
- 预期结果。
- 失败后的处理方向。

命令、路径、工具名、API path 和 enum 值保留英文原文。
