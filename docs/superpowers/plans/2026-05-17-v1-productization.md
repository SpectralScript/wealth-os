# WealthQuant V1 Productization Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Upgrade WealthQuant from `v0.13.0` small-capital live-trading preparation into V1, a practical system using real data, controlled miniQMT execution, LLM analysis, and multi-level decision dashboards.

**Architecture:** Keep the existing Next.js + FastAPI monorepo and extend it through bounded domains: DataHub, Announcements, Macro, LLM Gateway, QMT Bridge, and V1 dashboard surfaces. Existing auth, market rules, strategy, backtesting, portfolio, risk, order, broker safety, review, deployment, and test infrastructure remain the foundation.

**Tech Stack:** Next.js App Router, React, TypeScript, Tailwind, Vitest, FastAPI, Pydantic, SQLAlchemy, Alembic, PostgreSQL, Redis, optional ClickHouse, optional MinIO, pytest, Ruff, mypy, Docker Compose, XtQuant through a Windows qmt-bridge service.

---

## Current Baseline

Current branch: `main`

Current version state:

```text
M0-M12 complete
v0.13.0 small-capital live-trading preparation
real broker SDK not implemented
real external data providers not implemented
LLM Gateway not implemented
macro domain not implemented
qmt-bridge not implemented
```

Reusable foundations:

- `apps/api/app/providers/market_data.py` has the first `DataProvider` protocol and CSV provider.
- `apps/api/app/models/market_data.py` has `DataProviderRecord`, `IngestionJob`, `DailyBarRecord`, and `DataQualityResult`.
- `apps/api/app/models/news.py` has source document and article storage.
- `apps/api/app/orders/broker.py` has `BrokerAdapter`.
- `apps/api/app/services/broker_safety.py` has live-trading safety gates.
- `apps/api/app/models/order.py` has order plan, order, and trade facts.
- `apps/api/app/models/portfolio.py` has portfolio, account, cash, position, risk rule, and risk result facts.
- `apps/web/src/features/*` already has pages for dashboard, markets, market data, watchlists, news, strategies, backtests, portfolio, risk, orders, reviews, brokers, and system.

## File Structure

Create these backend domain folders:

```text
apps/api/app/datahub/
apps/api/app/datahub/providers/
apps/api/app/datahub/normalizers/
apps/api/app/datahub/validators/
apps/api/app/datahub/lineage/
apps/api/app/datahub/jobs/
apps/api/app/llm/
apps/api/app/llm/providers/
apps/api/app/llm/prompts/
apps/api/app/macro/
apps/api/app/macro/providers/
apps/qmt_bridge/
apps/qmt_bridge/app/
apps/qmt_bridge/tests/
```

Create these backend API/model/schema files as the milestones require them:

```text
apps/api/app/api/v1/data.py
apps/api/app/api/v1/announcements.py
apps/api/app/api/v1/macro.py
apps/api/app/api/v1/llm.py
apps/api/app/api/v1/qmt.py
apps/api/app/models/announcements.py
apps/api/app/models/datahub.py
apps/api/app/models/llm.py
apps/api/app/models/macro.py
apps/api/app/schemas/announcements.py
apps/api/app/schemas/datahub.py
apps/api/app/schemas/llm.py
apps/api/app/schemas/macro.py
apps/api/app/schemas/qmt.py
```

Create these frontend feature folders:

```text
apps/web/src/features/data/
apps/web/src/features/announcements/
apps/web/src/features/macro/
apps/web/src/features/llm/
apps/web/src/features/qmt/
apps/web/src/features/dashboard-v1/
```

Extend these existing files as routes and contracts are added:

```text
apps/api/app/main.py
apps/api/app/models/__init__.py
apps/web/src/lib/api-client.ts
apps/web/src/components/layout/app-shell.tsx
docs/api.md
docs/testing.md
docs/deployment.md
docs/development_handoff.md
```

## Milestone V1-M1: Frontend Production Cleanup and DataHub Skeleton

**Files:**
- Create: `apps/api/app/models/datahub.py`
- Create: `apps/api/app/schemas/datahub.py`
- Create: `apps/api/app/api/v1/data.py`
- Create: `apps/api/app/datahub/registry.py`
- Create: `apps/api/tests/test_datahub_models.py`
- Create: `apps/api/tests/test_datahub_api.py`
- Create: `apps/web/src/features/data/data-center.tsx`
- Create: `apps/web/src/features/data/data-center.test.tsx`
- Modify: `apps/api/app/main.py`
- Modify: `apps/api/app/models/__init__.py`
- Modify: `apps/web/src/lib/api-client.ts`
- Modify: `apps/web/src/components/layout/app-shell.tsx`
- Modify: `apps/web/src/features/market-data/market-data-overview.tsx`
- Modify: `apps/web/src/features/orders/order-center.tsx`
- Modify: `apps/web/src/features/backtest/backtest-center.tsx`

- [x] Step 1: Write model tests for provider health, data jobs, quality issues, and lineage events.

Run:

```bash
uv run --project apps/api pytest apps/api/tests/test_datahub_models.py -q
```

Expected: fails because `app.models.datahub` does not exist.

- [x] Step 2: Add `DataProviderHealth`, `DataJob`, `DataQualityIssue`, and `DataLineageEvent` SQLAlchemy models with UUID string primary keys.

Implementation constraints:

```text
Use String(36) UUID ids to match current models.
Use JSON columns for params, markets, evidence, and lineage payloads.
Index provider_code, dataset, market, symbol, status, severity, and created_at where useful.
Do not remove current DataProviderRecord, IngestionJob, DailyBarRecord, or DataQualityResult.
```

- [x] Step 3: Add Alembic migration for DataHub tables.

Run:

```bash
cd apps/api
uv run alembic revision --autogenerate -m "add datahub tables"
uv run alembic upgrade head
```

Expected: migration succeeds from the development database.

- [x] Step 4: Write API tests for provider listing, health-check, job listing, job run request validation, quality issue listing, and issue resolution.

Run:

```bash
uv run --project apps/api pytest apps/api/tests/test_datahub_api.py -q
```

Expected: fails because routes do not exist.

- [x] Step 5: Implement `/api/v1/data/*` routes and register them in `apps/api/app/main.py`.

Required endpoints:

```text
GET  /api/v1/data/providers
POST /api/v1/data/providers/{code}/health-check
GET  /api/v1/data/jobs
POST /api/v1/data/jobs/run
GET  /api/v1/data/quality/issues
POST /api/v1/data/quality/issues/{issue_id}/resolve
GET  /api/v1/data/lineage
```

- [x] Step 6: Add frontend data center tests covering loading, empty, stale, error, and data quality issue states.

Run:

```bash
npm run test --workspace web -- src/features/data/data-center.test.tsx
```

Expected: fails because the component does not exist.

- [x] Step 7: Implement Data Center page and API client functions.

Required UI behavior:

```text
Show provider health.
Show latest jobs.
Show open quality issues.
Show stale status using last_success_at and last_failure_at.
Never render fake rows when API returns empty arrays.
```

- [x] Step 8: Remove V0 development traces from key pages.

Required cleanup:

```text
Replace "固定样本行情" copy in market-data page.
Remove default CN / 600000.SS order and backtest form values.
Make AppShell navigation clickable.
Replace explanatory "后续" copy with real status and next actions.
```

- [x] Step 9: Run V1-M1 verification.

Run:

```bash
uv run --project apps/api pytest apps/api/tests/test_datahub_models.py apps/api/tests/test_datahub_api.py -q
npm run test --workspace web -- src/features/data/data-center.test.tsx
npm run lint --workspace web
npm run typecheck --workspace web
uv run --project apps/api ruff check .
uv run --project apps/api mypy app
```

Expected: all commands pass.

## Milestone V1-M2: TuShare and AKShare A-Share Real Data

**Files:**
- Create: `apps/api/app/datahub/providers/tushare_provider.py`
- Create: `apps/api/app/datahub/providers/akshare_provider.py`
- Create: `apps/api/app/datahub/validators/daily_bars.py`
- Create: `apps/api/tests/test_tushare_provider.py`
- Create: `apps/api/tests/test_akshare_provider.py`
- Create: `apps/api/tests/test_data_quality_rules.py`
- Modify: `apps/api/app/models/market.py`
- Modify: `apps/api/app/models/market_data.py`
- Modify: `apps/api/app/services/market_data_import.py`
- Modify: `apps/api/app/cli/market_data_import.py`
- Modify: `apps/web/src/features/market/instrument-detail.tsx`
- Modify: `apps/web/src/features/watchlist/watchlist-overview.tsx`

Progress note 2026-05-17:

```text
Completed backend slice:
- TuShare fixture normalizers for A-share instruments, trade calendar, daily bars, and adjustment factors.
- TuShare fixture normalizer for `cn_a_finance_basic`.
- TuShare daily-bar fetch skeleton with injectable transport, default HTTP POST transport, and env settings.
- AKShare supplemental daily-bar normalizer with explicit fallback lineage flag.
- AKShare daily-bar fetch skeleton with injectable client and optional runtime `akshare` import.
- Daily-bar quality validator covering the planned V1-M2 check codes.
- DataJob daily-bar executor that writes `data_jobs`, `daily_bars`, `data_lineage_events`, and `data_quality_issues`.
- API `POST /api/v1/data/jobs/run` can synchronously execute `cn_a_daily_bars` with `execute_now=true`.
- CLI `app.cli.datahub_daily_bars` can run fixture-backed or TuShare-backed A-share daily-bar jobs.
- Market data models and migration for `adjustment_factors` and `finance_basic`.
- Targeted tests and fixtures for the above.

V1-M2 closeout note 2026-05-17:

```text
Completed frontend and operability slice:
- Stock profile API returns `data_freshness` with latest/expected trade date, provider, status, and open quality issue summary.
- Stock profile page displays data freshness and issue types.
- Watchlist entries display daily-bar freshness and open quality issue counts.
- Data Center `/data` page is tracked in Git and displays provider health, jobs, open quality issues, and manual A-share daily-bar sync.
- `.gitignore` now ignores only root `/data/`, not source folders named `data`.
- V1-M2 runbook, API notes, testing checklist, deployment notes, and handoff state document how to run and verify the slice.

Remaining beyond V1-M2 closeout:
- Real provider long-running integration evidence.
- Scheduler/job-template implementation.
- DataHub lineage/job detail drill-down.
- Quality issue resolution frontend workflow.
```
```

- [x] Step 1: Write provider contract tests using stored fixture payloads for TuShare daily bars, trade calendar, instruments, adjustment factors, and AKShare fallback bars.

Run:

```bash
uv run --project apps/api pytest apps/api/tests/test_tushare_provider.py apps/api/tests/test_akshare_provider.py -q
```

Expected: fails because providers do not exist.

- [x] Step 2: Implement TuShare provider with token from secret reference or environment.

Required datasets:

```text
cn_a_instruments
cn_a_trade_calendar
cn_a_daily_bars
cn_a_adj_factors
cn_a_finance_basic
```

- [x] Step 3: Implement AKShare provider as supplemental and validation source.

Required behavior:

```text
Provider health marks AKShare as supplemental.
Provider output never overwrites trusted TuShare core rows unless job params explicitly request fallback mode.
Provider records source and fetch timestamp in lineage.
```

- [x] Step 4: Expand daily bar quality rules.

Required checks:

```text
OHLC_VALID
MISSING_TRADE_DATE
DUPLICATE_BAR
VOLUME_AMOUNT_ANOMALY
PRICE_LIMIT_BREACH
SUSPENSION_MISMATCH
ADJ_FACTOR_JUMP
CROSS_PROVIDER_PRICE_DIFF
STALE_DATA
```

- [x] Step 5: Update stock profile and watchlist to display real data freshness and quality status.

Required UI behavior:

```text
Show latest trade_date and provider.
Show stale warning when latest data is older than expected.
Show data quality issue badge when open issues exist for the symbol.
```

- [x] Step 6: Run V1-M2 verification.

Run:

```bash
uv run --project apps/api pytest apps/api/tests/test_tushare_provider.py apps/api/tests/test_akshare_provider.py apps/api/tests/test_data_quality_rules.py -q
npm run test --workspace web -- src/features/market/instrument-detail.test.tsx src/features/watchlist/watchlist-overview.test.tsx
```

Expected: all commands pass.

- [x] Step 7: Add DataHub manual sync UI, runbook, and handoff docs.

Run:

```bash
uv run --project apps/web npm test -- data-center.test.tsx --run
uv run --project apps/web npm run lint
uv run --project apps/web npm run typecheck
uv run --project apps/web npm run build
git diff --check
```

Expected: all commands pass and `/data` appears in the Next.js build route list.

## Interlude V1-M2.5: System Usability and Real Data Entry

**Branch:** `codex/v1-m2-usability-realdata`

**Reason:** Before moving to V1-M3, the system needs a practical path from empty local database to usable real A-share data. V1-M2 proved the DataHub daily-bar path, but the frontend still exposed only a narrow manual sync and the backend did not provide immediate execution for the other TuShare datasets already normalized in V1-M2.

**Completed slice 2026-05-17:**

- [x] Add `apps/api/app/datahub/jobs/ashare_datasets.py` for `cn_a_instruments`, `cn_a_trade_calendar`, `cn_a_adj_factors`, and `cn_a_finance_basic`.
- [x] Persist A-share market master, calendars, adjustment factors, and finance basics into existing core tables and `data_lineage_events`.
- [x] Extend `TushareProvider` real fetch methods for `stock_basic`, `trade_cal`, `adj_factor`, and `fina_indicator`.
- [x] Extend `POST /api/v1/data/jobs/run` `execute_now=true` to support A-share datasets beyond `cn_a_daily_bars`.
- [x] Extend `/data` manual sync UI to select A-share dataset and generate dataset-specific payloads.

**Completed second V1-M2.5 slice 2026-05-17:**

- [x] Add an operator-friendly bootstrap flow that registers/checks the TuShare provider and guides sync order.
- [x] Make `/data` show `TUSHARE_TOKEN` readiness and provide a one-click A-share startup guide.
- [x] Execute bootstrap steps in order: provider check -> securities master -> trading calendar -> daily bars -> adjustment factors -> finance basics.
- [x] Add runbook/API/testing/handoff docs for the bootstrap flow and missing-token behavior.

**Next checkpoint before V1-M3:**

- [ ] Re-run V1-M2.5 verification, commit the slice, and keep the branch ready for push once external Git upload is explicitly approved.
- [ ] Ask the user for confirmation before creating or switching to a V1-M3 branch.

## Milestone V1-M3: CNINFO A-Share Announcements

**Files:**
- Create: `apps/api/app/models/announcements.py`
- Create: `apps/api/app/schemas/announcements.py`
- Create: `apps/api/app/api/v1/announcements.py`
- Create: `apps/api/app/datahub/providers/cninfo_provider.py`
- Create: `apps/api/app/services/announcements.py`
- Create: `apps/api/tests/test_announcements_models.py`
- Create: `apps/api/tests/test_announcements_api.py`
- Create: `apps/api/tests/test_cninfo_provider.py`
- Create: `apps/web/src/features/announcements/announcement-radar.tsx`
- Create: `apps/web/src/features/announcements/announcement-radar.test.tsx`
- Modify: `apps/api/app/main.py`
- Modify: `apps/api/app/models/__init__.py`
- Modify: `apps/web/src/lib/api-client.ts`
- Modify: `apps/web/src/features/market/instrument-detail.tsx`

- [ ] Step 1: Write model tests for announcements, original object references, content hash uniqueness, and symbol links.

Run:

```bash
uv run --project apps/api pytest apps/api/tests/test_announcements_models.py -q
```

Expected: fails because announcement models do not exist.

- [ ] Step 2: Implement announcement models and migration.

Required tables:

```text
announcements
announcement_instrument_links
```

- [ ] Step 3: Write CNINFO provider fixture tests for list parsing, detail parsing, original URL preservation, and duplicate detection.

Run:

```bash
uv run --project apps/api pytest apps/api/tests/test_cninfo_provider.py -q
```

Expected: fails before provider implementation.

- [ ] Step 4: Implement CNINFO provider and announcement service.

Required behavior:

```text
Persist source_announcement_id and original_url.
Store raw_text and normalized_text.
Compute content_hash.
Create symbol links with confidence.
Create data lineage event for every persisted announcement.
```

- [ ] Step 5: Implement announcement API and frontend radar.

Required endpoints:

```text
GET  /api/v1/announcements
GET  /api/v1/announcements/{announcement_id}
POST /api/v1/announcements/{announcement_id}/analyze
```

- [ ] Step 6: Add stock profile announcement timeline.

Required UI behavior:

```text
Show announcement title, category, published_at, source, importance, sentiment, and analysis status.
Show original document link when available.
Show parse failure state with task log link.
```

- [ ] Step 7: Run V1-M3 verification.

Run:

```bash
uv run --project apps/api pytest apps/api/tests/test_announcements_models.py apps/api/tests/test_announcements_api.py apps/api/tests/test_cninfo_provider.py -q
npm run test --workspace web -- src/features/announcements/announcement-radar.test.tsx src/features/market/instrument-detail.test.tsx
```

Expected: all commands pass.

## Milestone V1-M4: HK Market Data and HKEXnews

**Files:**
- Create: `apps/api/app/datahub/providers/hkexnews_provider.py`
- Create: `apps/api/tests/test_hkexnews_provider.py`
- Create: `apps/api/tests/test_hk_market_rules.py`
- Modify: `apps/api/app/models/market.py`
- Modify: `apps/api/app/backtesting/rules.py`
- Modify: `apps/api/app/risk/engine.py`
- Modify: `apps/web/src/features/market/instrument-detail.tsx`
- Modify: `apps/web/src/features/watchlist/watchlist-overview.tsx`

- [ ] Step 1: Write tests for HK code normalization, lot size, HKD currency, T+0, T+2 settlement metadata, and HKEXnews announcement parsing.

Run:

```bash
uv run --project apps/api pytest apps/api/tests/test_hk_market_rules.py apps/api/tests/test_hkexnews_provider.py -q
```

Expected: fails before implementation.

- [ ] Step 2: Implement HK market master data import extensions.

Required behavior:

```text
Canonical symbol uses five-digit HK code, for example 00700.HK.
Instrument currency is HKD.
Instrument lot_size is stored per symbol.
MarketRule resolves T+0 and T+2 behavior.
```

- [ ] Step 3: Implement HKEXnews provider and announcement persistence through the existing announcement service.

- [ ] Step 4: Add HK lot-size and settlement checks to risk and backtesting rules.

- [ ] Step 5: Run V1-M4 verification.

Run:

```bash
uv run --project apps/api pytest apps/api/tests/test_hk_market_rules.py apps/api/tests/test_hkexnews_provider.py apps/api/tests/test_risk_engine.py apps/api/tests/test_backtest_engine.py -q
```

Expected: all commands pass.

## Milestone V1-M5: Macro and Overseas Monitoring

**Files:**
- Create: `apps/api/app/models/macro.py`
- Create: `apps/api/app/schemas/macro.py`
- Create: `apps/api/app/api/v1/macro.py`
- Create: `apps/api/app/macro/providers/fred_provider.py`
- Create: `apps/api/app/macro/providers/gdelt_provider.py`
- Create: `apps/api/app/macro/providers/eia_provider.py`
- Create: `apps/api/app/macro/impact_rules.py`
- Create: `apps/api/tests/test_macro_models.py`
- Create: `apps/api/tests/test_macro_api.py`
- Create: `apps/api/tests/test_macro_providers.py`
- Create: `apps/web/src/features/macro/macro-dashboard.tsx`
- Create: `apps/web/src/features/macro/macro-dashboard.test.tsx`
- Modify: `apps/api/app/main.py`
- Modify: `apps/web/src/lib/api-client.ts`

- [ ] Step 1: Write model and API tests for macro indicators, points, events, and impact rules.

Run:

```bash
uv run --project apps/api pytest apps/api/tests/test_macro_models.py apps/api/tests/test_macro_api.py -q
```

Expected: fails before models and routes exist.

- [ ] Step 2: Implement macro models, migration, schemas, services, and API.

Required endpoints:

```text
GET /api/v1/macro/overview
GET /api/v1/macro/events
GET /api/v1/macro/indicators
GET /api/v1/macro/indicators/{indicator_code}/points
GET /api/v1/macro/fx
GET /api/v1/macro/global-markets
```

- [ ] Step 3: Implement provider fixture parsers for FRED, GDELT, and EIA.

- [ ] Step 4: Implement impact rules with deterministic mapping before LLM explanation.

- [ ] Step 5: Build macro dashboard covering events, indicators, FX, commodities, and A/H impact score.

- [ ] Step 6: Run V1-M5 verification.

Run:

```bash
uv run --project apps/api pytest apps/api/tests/test_macro_models.py apps/api/tests/test_macro_api.py apps/api/tests/test_macro_providers.py -q
npm run test --workspace web -- src/features/macro/macro-dashboard.test.tsx
```

Expected: all commands pass.

## Milestone V1-M6: LLM Gateway and Analysis Tasks

**Files:**
- Create: `apps/api/app/models/llm.py`
- Create: `apps/api/app/schemas/llm.py`
- Create: `apps/api/app/api/v1/llm.py`
- Create: `apps/api/app/llm/gateway.py`
- Create: `apps/api/app/llm/providers/openai_compatible.py`
- Create: `apps/api/app/llm/cost_control.py`
- Create: `apps/api/app/llm/cache.py`
- Create: `apps/api/app/llm/prompts/announcement_summary.v1.yaml`
- Create: `apps/api/app/llm/prompts/news_event_classification.v1.yaml`
- Create: `apps/api/app/llm/prompts/stock_risk_analysis.v1.yaml`
- Create: `apps/api/app/llm/prompts/strategy_signal_explain.v1.yaml`
- Create: `apps/api/app/llm/prompts/macro_event_impact.v1.yaml`
- Create: `apps/api/app/llm/prompts/daily_report.v1.yaml`
- Create: `apps/api/tests/test_llm_gateway.py`
- Create: `apps/api/tests/test_llm_api.py`
- Create: `apps/web/src/features/llm/llm-center.tsx`
- Create: `apps/web/src/features/llm/llm-center.test.tsx`
- Modify: `apps/api/app/main.py`
- Modify: `apps/web/src/lib/api-client.ts`

- [ ] Step 1: Write gateway tests using a fake OpenAI-compatible HTTP client.

Run:

```bash
uv run --project apps/api pytest apps/api/tests/test_llm_gateway.py -q
```

Expected: fails before gateway exists.

- [ ] Step 2: Implement LLM provider and analysis result models.

Required tables:

```text
llm_providers
llm_analysis_results
```

- [ ] Step 3: Implement prompt loading, schema validation, token/cost recording, and cache keys.

Required safety:

```text
Prompt metadata declares forbidden_actions.
Gateway does not expose order submission tools.
Analysis result stores prompt_version, provider_code, model, input_ref, output_json, evidence, and confidence.
```

- [ ] Step 4: Implement LLM API and frontend center.

Required endpoints:

```text
GET  /api/v1/llm/providers
POST /api/v1/llm/providers/{provider_code}/health-check
POST /api/v1/llm/analyze/announcement
POST /api/v1/llm/analyze/news-event
POST /api/v1/llm/analyze/stock
POST /api/v1/llm/analyze/strategy-signal
POST /api/v1/llm/reports/daily
GET  /api/v1/llm/results
POST /api/v1/llm/results/{result_id}/review
```

- [ ] Step 5: Run V1-M6 verification.

Run:

```bash
uv run --project apps/api pytest apps/api/tests/test_llm_gateway.py apps/api/tests/test_llm_api.py -q
npm run test --workspace web -- src/features/llm/llm-center.test.tsx
```

Expected: all commands pass.

## Milestone V1-M7: miniQMT Bridge Read-Only Sync

**Files:**
- Create: `apps/qmt_bridge/app/main.py`
- Create: `apps/qmt_bridge/app/config.py`
- Create: `apps/qmt_bridge/app/xtdata_client.py`
- Create: `apps/qmt_bridge/app/xttrader_client.py`
- Create: `apps/qmt_bridge/app/account_sync.py`
- Create: `apps/qmt_bridge/app/heartbeat.py`
- Create: `apps/qmt_bridge/tests/test_health.py`
- Create: `apps/qmt_bridge/tests/test_account_sync.py`
- Create: `apps/api/app/schemas/qmt.py`
- Create: `apps/api/app/api/v1/qmt.py`
- Create: `apps/api/app/orders/qmt.py`
- Create: `apps/api/tests/test_qmt_adapter.py`
- Create: `apps/api/tests/test_qmt_api.py`
- Create: `apps/web/src/features/qmt/qmt-status.tsx`
- Create: `apps/web/src/features/qmt/qmt-status.test.tsx`
- Modify: `apps/api/app/main.py`
- Modify: `apps/web/src/lib/api-client.ts`

- [ ] Step 1: Write qmt-bridge tests with fake XtQuant clients for health, accounts, cash, positions, orders, and trades.

Run:

```bash
uv run --project apps/qmt_bridge pytest -q
```

Expected: fails before qmt-bridge project exists.

- [ ] Step 2: Implement qmt-bridge read-only endpoints.

Required bridge endpoints:

```text
GET /qmt/health
GET /qmt/accounts
GET /qmt/accounts/{account_id}/cash
GET /qmt/accounts/{account_id}/positions
GET /qmt/accounts/{account_id}/orders
GET /qmt/accounts/{account_id}/trades
```

- [ ] Step 3: Implement main API QMT client and read-only adapter.

Required behavior:

```text
Main API never imports XtQuant.
Main API reads QMT bridge URL and token from config.
QMT sync stale state becomes a risk input.
```

- [ ] Step 4: Build QMT status page.

Required UI:

```text
Show bridge health.
Show MiniQMT login status.
Show last account sync.
Show positions, cash, orders, and trades summary.
Show stale and offline warnings.
```

- [ ] Step 5: Run V1-M7 verification.

Run:

```bash
uv run --project apps/api pytest apps/api/tests/test_qmt_adapter.py apps/api/tests/test_qmt_api.py -q
npm run test --workspace web -- src/features/qmt/qmt-status.test.tsx
```

Expected: all commands pass.

## Milestone V1-M8: miniQMT Controlled Order Submission

**Files:**
- Create: `apps/qmt_bridge/app/order_service.py`
- Create: `apps/qmt_bridge/app/risk_proxy.py`
- Create: `apps/qmt_bridge/tests/test_order_service.py`
- Create: `apps/api/tests/test_qmt_order_submission.py`
- Create: `apps/api/tests/test_trading_risk_rules.py`
- Modify: `apps/api/app/orders/qmt.py`
- Modify: `apps/api/app/services/orders.py`
- Modify: `apps/api/app/models/order.py`
- Modify: `apps/api/app/risk/engine.py`
- Modify: `apps/web/src/features/orders/order-center.tsx`

- [ ] Step 1: Write qmt-bridge tests for preview, submit, cancel, broker rejection, timeout, and duplicate client order id.

Run:

```bash
uv run --project apps/qmt_bridge pytest apps/qmt_bridge/tests/test_order_service.py -q
```

Expected: fails before order service exists.

- [ ] Step 2: Implement qmt-bridge order endpoints.

Required bridge endpoints:

```text
POST /qmt/orders/preview
POST /qmt/orders/submit
POST /qmt/orders/cancel
GET  /qmt/orders/{broker_order_id}
```

- [ ] Step 3: Extend order model and migration for broker order state.

Required fields:

```text
broker_order_id
broker_status
submitted_payload
broker_raw_response
last_reconciled_at
sync_mismatch_reason
```

- [ ] Step 4: Implement QMT submit path through current safety gates.

Required checks:

```text
BROKER_LIVE_TRADING_ENABLED
emergency_stop
order risk status
WARN reason
QMT account sync freshness
QMT preview result
manual approval
idempotency_key
```

- [ ] Step 5: Add trading risk rules.

Required checks:

```text
TRADING_DAY_CHECK
TRADING_SESSION_CHECK
SUSPENSION_CHECK
PRICE_LIMIT_CHECK
T_PLUS_ONE_SELL_CHECK
LOT_SIZE_CHECK
CASH_AVAILABLE_CHECK
POSITION_AVAILABLE_CHECK
DATA_QUALITY_BLOCK
QMT_SYNC_STALE
```

- [ ] Step 6: Update order center for QMT preview, submit, cancel, and reconciliation states.

- [ ] Step 7: Run V1-M8 verification.

Run:

```bash
uv run --project apps/api pytest apps/api/tests/test_qmt_order_submission.py apps/api/tests/test_trading_risk_rules.py apps/api/tests/test_order_api.py apps/api/tests/test_broker_safety.py -q
npm run test --workspace web -- src/features/orders/order-center.test.tsx
```

Expected: all commands pass.

## Milestone V1-M9: Signal-to-Trade-to-Review Closed Loop

**Files:**
- Create: `apps/api/tests/test_signal_order_plan_flow.py`
- Create: `apps/api/tests/test_llm_review_assistant.py`
- Modify: `apps/api/app/models/strategy.py`
- Modify: `apps/api/app/services/strategy_signals.py`
- Modify: `apps/api/app/services/orders.py`
- Modify: `apps/api/app/services/reviews.py`
- Modify: `apps/web/src/features/strategy/strategy-center.tsx`
- Modify: `apps/web/src/features/review/review-center.tsx`

- [ ] Step 1: Write tests for creating order plans from active strategy signals.

Run:

```bash
uv run --project apps/api pytest apps/api/tests/test_signal_order_plan_flow.py -q
```

Expected: fails before flow exists.

- [ ] Step 2: Extend signal details with target weight, holding days, risk flags, data snapshot ref, and LLM explanation ref.

- [ ] Step 3: Implement signal-to-order-plan service.

Required behavior:

```text
Only active signals can create plans.
Signal source_type is strategy_signal.
Data quality blockers prevent plan creation.
Generated plan must still run ordinary order risk checks.
```

- [ ] Step 4: Implement LLM review assistant for filled trades.

Required behavior:

```text
Input includes plan, order, fills, slippage, market data, announcements, and strategy reason.
Output is a draft review, not final review.
User can edit before saving.
```

- [ ] Step 5: Update strategy and review pages.

- [ ] Step 6: Run V1-M9 verification.

Run:

```bash
uv run --project apps/api pytest apps/api/tests/test_signal_order_plan_flow.py apps/api/tests/test_llm_review_assistant.py apps/api/tests/test_review_api.py -q
npm run test --workspace web -- src/features/strategy/strategy-center.test.tsx src/features/review/review-center.test.tsx
```

Expected: all commands pass.

## Milestone V1-M10: Multi-Level Dashboards and Operations

**Files:**
- Create: `apps/web/src/features/dashboard-v1/today-dashboard.tsx`
- Create: `apps/web/src/features/dashboard-v1/today-dashboard.test.tsx`
- Create: `apps/api/app/api/v1/dashboard.py`
- Create: `apps/api/app/schemas/dashboard.py`
- Create: `apps/api/tests/test_dashboard_api.py`
- Modify: `apps/api/app/api/v1/system.py`
- Modify: `apps/web/src/features/system/system-status.tsx`
- Modify: `docs/api.md`
- Modify: `docs/testing.md`
- Modify: `docs/deployment.md`
- Modify: `docs/development_handoff.md`

- [ ] Step 1: Write dashboard API tests for today overview, macro risk, pending orders, pending reviews, data issues, QMT status, and LLM cost.

Run:

```bash
uv run --project apps/api pytest apps/api/tests/test_dashboard_api.py -q
```

Expected: fails before dashboard API exists.

- [ ] Step 2: Implement dashboard aggregation API.

Required endpoint:

```text
GET /api/v1/dashboard/today
```

- [ ] Step 3: Build Today Dashboard with desktop and mobile layouts.

Required modules:

```text
market status
portfolio status
pending actions
strategy signals
announcement highlights
macro risks
QMT health
data quality issues
LLM daily summary
```

- [ ] Step 4: Extend system page with backup manifest, worker health, scheduler health, provider health, LLM cost, and QMT heartbeat.

- [ ] Step 5: Update documentation for V1 APIs, testing, deployment, operations, and handoff.

- [ ] Step 6: Run V1-M10 verification.

Run:

```bash
uv run --project apps/api pytest apps/api/tests/test_dashboard_api.py apps/api/tests/test_system_api.py -q
npm run test --workspace web -- src/features/dashboard-v1/today-dashboard.test.tsx src/features/system/system-status.test.tsx
npm run lint --workspace web
npm run typecheck --workspace web
npm run build --workspace web
```

Expected: all commands pass.

## Cross-Milestone Verification

Run after every milestone:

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

Expected:

```text
All API tests pass.
Ruff passes.
Mypy passes.
Web lint passes.
Web typecheck passes.
Web tests pass.
Web production build passes.
No whitespace errors.
```

## Release Gate

V1 can be called practical only when this full path works in a controlled environment:

```text
Sync real A-share daily bars
  -> data quality passes
  -> stock profile shows real prices
  -> sync real announcements
  -> LLM generates structured announcement summary
  -> strategy creates signal from real daily bars
  -> signal creates order plan
  -> risk check passes or blocks with evidence
  -> QMT preview succeeds
  -> user approves manually
  -> QMT submit succeeds
  -> fills synchronize back
  -> portfolio updates
  -> review draft is generated
```

Every transition must leave status, logs, and audit evidence.

## Self-Review

Spec coverage:

- Real A/H data: V1-M2, V1-M4.
- CNINFO and HKEXnews announcements: V1-M3, V1-M4.
- DataHub, jobs, quality, lineage: V1-M1 and V1-M2.
- LLM Gateway and analysis tasks: V1-M6 and V1-M9.
- Macro and overseas monitoring: V1-M5.
- miniQMT Bridge: V1-M7 and V1-M8.
- Trading risk and human approval: V1-M8.
- Strategy-to-order-to-review loop: V1-M9.
- Dashboard productionization: V1-M1 and V1-M10.
- Tests, deployment, and operations: cross-milestone verification and V1-M10.

Placeholder scan:

- No placeholder markers were found.
- Every milestone has concrete files, commands, and expected results.
- Every referenced milestone is defined in this plan.

Type consistency:

- New table names use lower snake case.
- Backend module names use lower snake case.
- Market code migration uses `CN_A` and `HK`, while preserving current `CN` compatibility in adapters.
