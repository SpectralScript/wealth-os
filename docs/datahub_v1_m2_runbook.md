# V1-M2 DataHub A 股日 K 运行手册

更新时间：2026-05-17
适用分支：`codex/v1-m2-ashare-datahub`
当前状态：可运行、可验收、可交接的 V1-M2 收口态

本手册用于把 V1-M2 A 股 DataHub 从“代码已实现”推进到“新会话或接手者可以实际跑通、验证和排障”的状态。

## 范围

V1-M2 已覆盖：

- TuShare A 股证券、交易日历、日 K、复权因子、基础财务 fixture normalizer。
- TuShare 日 K真实 fetch 骨架，支持 `TUSHARE_TOKEN` 和 `TUSHARE_BASE_URL`。
- AKShare A 股日 K supplemental provider，当前用于 fallback/交叉校验设计，默认不覆盖 TuShare 主源。
- 日 K DataJob 执行器，写入 `data_jobs`、`daily_bars`、`data_lineage_events` 和 `data_quality_issues`。
- `POST /api/v1/data/jobs/run` 的 `execute_now=true` 同步执行路径。
- `app.cli.datahub_daily_bars` fixture-backed 和 TuShare-backed 运行入口。
- 股票画像、自选股和数据中心的 freshness / quality / manual sync UI。

V1-M2 不覆盖：

- 真实 provider 长周期联调结果背书。
- 分布式 worker/scheduler。
- 数据质量 issue resolution 前端工作流。
- 港股、公告、宏观、LLM 和 miniQMT。

## 环境变量

本地 `.env` 或生产 `.env.production` 需要：

```bash
DATABASE_URL=sqlite:///./wealth_quant.db
TUSHARE_TOKEN=
TUSHARE_BASE_URL=https://api.tushare.pro
NEXT_PUBLIC_API_BASE_URL=http://localhost:8000
```

说明：

- `TUSHARE_TOKEN` 为空时，TuShare health 会返回 `DEGRADED`，fixture 模式仍可运行。
- `TUSHARE_BASE_URL` 默认是 `https://api.tushare.pro`，测试可覆盖为注入 transport 或 mock URL。
- AKShare 当前不是 API 生产依赖；如要真实调用 supplemental provider，需要在运行环境额外安装 `akshare`，或在测试中注入兼容 client。

## 数据库准备

空库或新环境先执行迁移：

```bash
cd apps/api
uv run alembic upgrade head
```

如果只想离线验证 V1-M2，可使用临时 SQLite。后续 CLI 必须使用同一个 `DATABASE_URL`，否则会连到未迁移的新库：

```bash
cd apps/api
DATABASE_URL=sqlite:////private/tmp/wealth_quant_v1m2_runbook.sqlite uv run alembic upgrade head
```

## 离线 fixture 验证

fixture 模式不需要 TuShare token。
以下命令复用上一步已迁移的临时 SQLite：

```bash
cd apps/api
uv run python -m app.cli.datahub_daily_bars \
  --fixture-file tests/fixtures/datahub/tushare/daily.json \
  --symbols 600000.SH \
  --start 2026-05-14 \
  --end 2026-05-14 \
  --database-url sqlite:////private/tmp/wealth_quant_v1m2_runbook.sqlite
```

预期输出包含：

```text
DataHub 日 K 同步完成：
records_fetched=
records_inserted=
records_updated=
quality_issues=
```

该命令会自动创建或启用 `data_providers.code=tushare`，并写入 DataJob、日 K、血缘和质量问题。
如果报 `no such table: data_providers`，说明当前 `--database-url` 指向的库还没有执行 Alembic 迁移。

## TuShare 真实同步

准备 `.env`：

```bash
TUSHARE_TOKEN=<your-token>
TUSHARE_BASE_URL=https://api.tushare.pro
```

执行：

```bash
cd apps/api
uv run python -m app.cli.datahub_daily_bars \
  --provider-code tushare \
  --job-code manual_cn_a_daily_bars \
  --symbols 600000.SH,000001.SZ \
  --start 2026-05-14 \
  --end 2026-05-16
```

验收点：

- 命令退出码为 0。
- `data_jobs.status=completed`。
- `records_fetched` 大于 0。
- `daily_bars` 出现目标 symbol/date。
- `data_lineage_events.source_provider=tushare`。
- 如有质量问题，`data_quality_issues.status=OPEN`。

失败方向：

- `TuShare token is not configured.`：检查 `TUSHARE_TOKEN` 是否进入 API/CLI 运行环境。
- TuShare 返回错误码：检查 token 权限、接口额度、symbol 和日期参数。
- `Data provider does not exist`：CLI 会自动创建 provider；API 路径需要先存在 active provider record。
- SQLite 锁或旧数据干扰：换新的 `/private/tmp/*.sqlite` 临时库复测。

## API 手动同步

前端 `/data` 的“立即同步”表单调用同一个 API：

```http
POST /api/v1/data/jobs/run
Authorization: Bearer <access_token>
Content-Type: application/json
```

```json
{
  "job_code": "manual_cn_a_daily_bars_sync",
  "provider_code": "tushare",
  "dataset": "cn_a_daily_bars",
  "market": "CN_A",
  "symbols": ["600000.SH", "000001.SZ"],
  "job_type": "manual_sync",
  "execute_now": true,
  "params": {
    "start": "2026-05-14",
    "end": "2026-05-16"
  }
}
```

当前限制：

- `execute_now=true` 只支持 `provider_code=tushare`。
- `execute_now=true` 支持 `cn_a_instruments`、`cn_a_trade_calendar`、`cn_a_daily_bars`、`cn_a_adj_factors`、`cn_a_finance_basic`。
- `cn_a_trade_calendar`、`cn_a_daily_bars`、`cn_a_adj_factors` 的 `params.start` 和 `params.end` 必须是 `YYYY-MM-DD`。
- `cn_a_daily_bars`、`cn_a_adj_factors`、`cn_a_finance_basic` 需要 `symbols`。
- API 路径依赖已注册且启用的 provider record。

成功后，数据中心会刷新最近任务和开放质量问题。

同步 A 股证券主数据示例：

```json
{
  "job_code": "manual_cn_a_instruments_sync",
  "provider_code": "tushare",
  "dataset": "cn_a_instruments",
  "market": "CN_A",
  "symbols": [],
  "job_type": "manual_sync",
  "execute_now": true,
  "params": {}
}
```

该路径会补齐 `CN_A` 市场、SSE/SZSE/BSE 交易所、证券主数据，并写入 `data_jobs` 和 `data_lineage_events`。

## 一键启动数据引导

V1-M2.5 后，前端 `/data` 会显示 “A 股启动引导”。该引导用于空库或新环境初始化真实 A 股数据，并明确展示 `TUSHARE_TOKEN` 是否配置。

状态查询：

```http
GET /api/v1/data/bootstrap/ashare
Authorization: Bearer <access_token>
```

一键执行：

```http
POST /api/v1/data/bootstrap/ashare/run
Authorization: Bearer <access_token>
Content-Type: application/json
```

```json
{
  "symbols": ["600000.SH", "000001.SZ"],
  "start": "2026-05-14",
  "end": "2026-05-16"
}
```

执行顺序固定为：

```text
provider_check
  -> cn_a_instruments
  -> cn_a_trade_calendar
  -> cn_a_daily_bars
  -> cn_a_adj_factors
  -> cn_a_finance_basic
```

`TUSHARE_TOKEN` 未配置时，接口只会完成 provider record 注册/检查，并把后续步骤标记为 `blocked`，不会尝试真实 TuShare 同步。

## Freshness 验收

证券画像：

```text
GET /api/v1/instruments/{market_code}/{symbol}/profile
```

响应包含：

```json
{
  "data_freshness": {
    "latest_trade_date": "2026-05-15",
    "latest_provider_code": "tushare",
    "expected_latest_trade_date": "2026-05-16",
    "status": "stale",
    "open_quality_issue_count": 1,
    "worst_quality_severity": "warning",
    "quality_issue_types": ["STALE_DATA"]
  }
}
```

前端验收：

- 股票画像页显示“数据新鲜度”。
- 自选股条目显示“数据正常 / 数据滞后 / 数据缺失”。
- 有开放质量问题时显示问题数量。
- `/data` 页面可看到任务和开放质量问题。

## 最小验收命令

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

## 交接检查清单

- 当前分支是 `codex/v1-m2-ashare-datahub`。
- 工作区 clean。
- `docs/development_handoff.md` 记录最新 HEAD 主题和验证结果。
- `docs/superpowers/plans/2026-05-17-v1-productization.md` 的 V1-M2 状态与实际一致。
- `.env.example` / `.env.production.example` 包含 `TUSHARE_TOKEN` 和 `TUSHARE_BASE_URL`。
- 如准备远端备份，执行 `git push -u origin codex/v1-m2-ashare-datahub`。
