# 开发交接状态

更新时间：2026-05-17
当前范围：M0-M12 + V1-M1 + V1-M2 A 股 DataHub 收口态 + V1-M2.5 系统可用性/真实数据入口
当前版本目标：`v0.13.0` 小资金实盘准备态；V1-M1 DataHub 基础已完成，V1-M2 已收口，当前先在 V1-M2.5 修复系统可用性和真实数据入口，再继续 V1-M3

本文件用于新会话快速接手当前仓库。历史逐步执行记录已压缩，详细过程见 `docs/superpowers/plans/`。

## 新会话启动

建议先执行：

```bash
git status --short --branch
git branch --show-current
git log --oneline --decorate -8
```

然后阅读：

```text
README.md
docs/implementation_plan.md
docs/v1_practicalization_blueprint.md
docs/superpowers/plans/2026-05-17-v1-productization.md
docs/architecture.md
docs/api.md
docs/testing.md
docs/deployment.md
```

## 当前 Git 状态判断

当前主线是 `main`。如果接手时存在未提交改动，应先判断改动是否属于本轮收口：

- `.env.production.example` 的 `APP_VERSION=0.13.0` 属于当前版本整理。
- 订单和券商 API schema/权限修复属于当前收口修复。
- 复盘中心 stale trade 修复属于当前收口修复。
- `.vscode/` 是本地编辑器设置，除非用户明确要求，否则不要纳入发布提交。

Milestone 分支管理规则：

- 每个新 milestone 开始时创建独立分支，命名建议为 `codex/<milestone>-<short-scope>`。
- 不要继续在上一 milestone 分支上开发下一 milestone。
- 如果发现已在旧分支上推进了新 milestone，先从当前 HEAD 创建新 milestone 分支继续；不要重置旧分支，除非用户明确要求。
- 每个 milestone 分支完成阶段性验证后单独提交，并在本文件记录当前分支、HEAD 和验证结果。

V1-M1 / V1-M2 分支状态：

- V1-M1 基础提交为 `5305438 feat: add v1 datahub foundation`，包含 V1 规划文档、DataHub 基础实现、前端数据中心和关键生产化清理。
- V1-M2 当前工作分支为 `codex/v1-m2-ashare-datahub`。
- V1-M2 当前 HEAD 为 V1-M2 收口文档提交；具体 hash 以 `git log --oneline -1` 为准。
- 由于 V1-M2 起步时曾在 `codex/v1-m1-datahub` 上继续开发，`codex/v1-m1-datahub` 当前也指向 `8180b13`；不要回退该分支，除非用户明确要求。
- 当前分支新增 TuShare/AKShare provider、日 K质量规则、DataHub 日 K执行器、API `execute_now`、CLI 接线、A 股复权/财务基础模型、股票画像/自选股 freshness 展示和数据中心手动同步入口。
- V1-M2 远端 push 曾因外部 GitHub remote 上传风险被执行策略拦截；如用户再次明确批准，可执行 `git push -u origin codex/v1-m2-ashare-datahub`。

V1-M2.5 分支状态：

- 当前工作分支为 `codex/v1-m2-usability-realdata`，从 `253f84a docs: close out v1 m2 datahub runbook` 创建。
- 当前 HEAD 已提交为 `feat: add ashare bootstrap data guide`；接手时以 `git log --oneline -1` 为准。
- 当前目标：先解决“前端启动后不实用、后端真实数据入口不足”的问题，让系统能通过 `/data` 选择并同步 A 股基础数据集，再继续 V1-M3。
- 已新增 DataHub A 股 dataset job 服务：`cn_a_instruments`、`cn_a_trade_calendar`、`cn_a_adj_factors`、`cn_a_finance_basic` 可落表并写 lineage。
- 已扩展 TuShare provider 真实 fetch 方法：`stock_basic`、`trade_cal`、`adj_factor`、`fina_indicator`。
- 已扩展 `POST /api/v1/data/jobs/run` 的 `execute_now=true` 路径，不再只支持 `cn_a_daily_bars`。
- 已扩展前端 `/data` 手动同步表单，可选择 A 股证券主数据、交易日历、日 K、复权因子和基础财务。
- 已新增 `/api/v1/data/bootstrap/ashare` 和 `/api/v1/data/bootstrap/ashare/run`，用于展示 `TUSHARE_TOKEN` 是否配置并按固定顺序一键启动 A 股数据。
- 已在 `/data` 增加 “A 股启动引导”，顺序为 provider 检查、证券主数据、交易日历、日 K、复权因子、基础财务。

版本标签注意事项：

- `v0.12.0` 是 M11 发布点，不要移动。
- `v0.13.0` 是 M12 小资金实盘准备态目标标签。
- 在本次收口修复和文档整理提交前，不要把 `v0.13.0` 视为最终发布点。
- 提交完成后再确认是否重打或移动 `v0.13.0` 标签。

## 当前完成状态

已完成 M0-M12：

```text
M0  工程基础
M1  登录注册和基础布局
M2  市场和证券主数据
M3  行情数据接入
M4  自选股和股票画像
M5  新闻公告雷达
M6  策略和信号
M7  回测
M8  组合和风控
M9  订单草稿和模拟交易
M10 生产部署基线
M11 复盘和收益归因
M12 券商适配和小资金实盘准备
```

当前系统已经形成个人交易准备闭环：

```text
市场和行情数据
  -> 自选股和新闻
  -> 策略信号
  -> 回测
  -> 组合和风控
  -> 订单草稿
  -> 人工确认
  -> 模拟或 paper 提交
  -> 模拟成交
  -> 收益归因
  -> 复盘
  -> 系统状态和部署基线
```

V1-M1 已完成：

```text
V1-M1  前端生产化清理与 DataHub 骨架
```

V1-M1 当前新增能力：

- DataHub 表：`data_provider_health`、`data_jobs`、`data_quality_issues`、`data_lineage_events`。
- DataHub API：`/api/v1/data/providers`、`/api/v1/data/jobs`、`/api/v1/data/quality/issues`、`/api/v1/data/lineage`。
- 前端页面：`/data` 数据中心。
- 前端清理：移除关键固定样本行情展示和订单/回测固定默认证券。

V1-M2 当前进展：

- 已新增 TuShare fixture normalizer：A 股证券、交易日历、日 K、复权因子。
- 已新增 TuShare `cn_a_finance_basic` fixture normalizer。
- 已新增 TuShare 日 K fetch 骨架：支持 env token/base URL、可注入 transport 和默认 HTTP POST transport。
- 已新增 AKShare supplemental 日 K normalizer，并在 lineage 中标记 fallback 策略。
- 已新增 AKShare 日 K fetch 骨架：支持注入 client，运行环境安装 `akshare` 时可动态加载。
- 已新增日 K 质量规则 validator，覆盖 `OHLC_VALID`、`MISSING_TRADE_DATE`、`DUPLICATE_BAR`、`VOLUME_AMOUNT_ANOMALY`、`PRICE_LIMIT_BREACH`、`SUSPENSION_MISMATCH`、`ADJ_FACTOR_JUMP`、`CROSS_PROVIDER_PRICE_DIFF`、`STALE_DATA`。
- 已新增 DataJob 日 K 执行器：调用 provider fetch、upsert `daily_bars`、写 `data_jobs`、`data_lineage_events` 和 `data_quality_issues`。
- 已接入 `POST /api/v1/data/jobs/run` 的 `execute_now=true` 日 K同步路径，目前仅支持 `dataset=cn_a_daily_bars` 和 `provider_code=tushare`。
- 已新增 `app.cli.datahub_daily_bars`，支持 fixture-backed 本地验证和 TuShare-backed 同步。
- 已新增 `adjustment_factors` 和 `finance_basic` 表，以及 Alembic 迁移 `20260517_0014`。
- 已新增 provider、质量规则和 DataJob 执行器 fixture 测试。
- 已扩展证券画像 API，返回日 K 最新交易日、预期交易日、provider、fresh/stale/missing/unknown 状态和开放质量问题摘要。
- 已在股票画像页展示数据新鲜度、开放质量问题数量和 issue type。
- 已在自选股列表按条目读取 profile freshness，并内联展示日 K 状态和开放质量问题数量。
- 已修正 `.gitignore` 的 `data/` 规则为 `/data/`，避免误忽略 `apps/web/src/features/data/` 和 `/data` 页面。
- 已将数据中心页面和测试纳入 Git，避免前端 DataHub 实现只存在于本地工作区。
- 已在数据中心新增 A 股日 K 手动同步入口：市场、证券列表、开始/结束日期 -> `POST /api/v1/data/jobs/run` with `execute_now=true` -> 刷新最近任务和开放质量问题。
- 已新增 `docs/datahub_v1_m2_runbook.md`，说明 fixture/TuShare/API/UI 运行、验收和排障。
- 已更新 `docs/api.md`、`docs/testing.md`、`docs/deployment.md`、`docs/v1_practicalization_blueprint.md` 和 V1 productization plan，使 V1-M2 状态可交接。
- V1-M2 后续增强：真实 provider 长周期联调、批量调度策略、DataHub lineage/job detail drill-down、quality issue resolution frontend workflow。

V1-M2.5 当前进展：

- 已新增 `apps/api/app/datahub/jobs/ashare_datasets.py`，复用现有市场、证券、复权因子和基础财务表，补齐 `CN_A` 市场和交易所，按 dataset 写入 `data_jobs` 与 `data_lineage_events`。
- 已新增 `apps/api/tests/test_datahub_ashare_master_job.py`，覆盖证券主数据、交易日历、复权因子和基础财务落表。
- 已扩展 `apps/api/tests/test_tushare_provider.py` 和 `apps/api/tests/test_datahub_api.py`，覆盖 TuShare 真实 fetch contract 和 API 立即执行主数据同步。
- 已扩展 `apps/web/src/features/data/data-center.tsx` 和测试，数据中心同步表单支持数据集选择。
- 已新增 A 股启动引导 API 和 UI：显示 `TUSHARE_TOKEN` 状态，一键按 `provider_check -> cn_a_instruments -> cn_a_trade_calendar -> cn_a_daily_bars -> cn_a_adj_factors -> cn_a_finance_basic` 执行。

## 关键安全边界

- 真实交易默认关闭。
- 非模拟券商提交需要 `BROKER_LIVE_TRADING_ENABLED=true`，且仍受安全门和紧急停止约束。
- 安全开关更新需要 `admin` 或 `trader` 角色。
- 当前安全开关只允许 `global`、`portfolio`、`adapter` scope。
- 当前 `switch_code` 只允许 `emergency_stop`。
- 订单 `side` 只允许 `buy` / `sell`。
- 订单 `order_type` 只允许 `limit` / `market`。
- 订单批准的 `idempotency_key` 不能为空。
- `BLOCK` 风控结果不可批准，`WARN` 必须填写说明。

## 当前验证基线

最近一次完整验证：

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

结果：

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

最近一次 V1-M2 后端切片验证：

```bash
uv run --project apps/api pytest apps/api/tests/test_market_data_models_v1.py apps/api/tests/test_market_data_provider.py apps/api/tests/test_market_data_import.py apps/api/tests/test_datahub_api.py apps/api/tests/test_tushare_provider.py apps/api/tests/test_akshare_provider.py apps/api/tests/test_data_quality_rules.py apps/api/tests/test_datahub_daily_bar_job.py -q
uv run --project apps/api ruff check .
cd apps/api && uv run mypy app
cd apps/api && DATABASE_URL=sqlite:////private/tmp/wealth_quant_v1m2_alembic.sqlite uv run alembic upgrade head
cd apps/api && DATABASE_URL=sqlite:////private/tmp/wealth_quant_v1m2_alembic.sqlite uv run alembic downgrade 20260517_0013
cd apps/api && DATABASE_URL=sqlite:////private/tmp/wealth_quant_v1m2_alembic.sqlite uv run alembic upgrade head
```

结果：

```text
API targeted pytest：33 passed
API ruff：All checks passed
API mypy：106 source files passed
Alembic：0013 -> 0014 -> 0013 -> 0014 passed
```

最近一次 V1-M2 股票画像/自选股 freshness 切片验证：

```bash
uv run --project apps/api pytest apps/api/tests/test_market_data_api.py::test_instrument_profile_returns_master_data_and_recent_daily_bars apps/api/tests/test_market_data_api.py::test_instrument_profile_returns_data_quality_summary apps/api/tests/test_market_data_api.py::test_instrument_profile_returns_empty_daily_bars_when_quotes_are_missing -q
uv run --project apps/api ruff check apps/api/app/services/market.py apps/api/app/schemas/market.py apps/api/app/api/v1/markets.py apps/api/tests/test_market_data_api.py
cd apps/api && uv run mypy app
uv run --project apps/web npm test -- instrument-detail.test.tsx watchlist-overview.test.tsx --run
uv run --project apps/web npm run lint
uv run --project apps/web npm run typecheck
```

结果：

```text
API targeted pytest：3 passed
API targeted ruff：All checks passed
API mypy：106 source files passed
Web targeted Vitest：2 files / 14 tests passed
Web lint：passed
Web typecheck：passed
```

最近一次 V1-M2 DataHub 手动同步入口验证：

```bash
uv run --project apps/web npm test -- data-center.test.tsx --run
uv run --project apps/web npm run lint
uv run --project apps/web npm run typecheck
uv run --project apps/web npm run build
git diff --check
```

结果：

```text
Web DataCenter Vitest：1 file / 6 tests passed
Web lint：passed
Web typecheck：passed
Web build：passed，`/data` route generated
git diff --check：passed
```

最近一次 V1-M2 收口文档验证：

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

结果：API 39 个目标测试通过，API ruff/mypy 通过；Web 3 个目标测试文件 20 个测试通过，lint/typecheck/build 通过；`git diff --check` 通过。

V1-M2 runbook 冒烟：

```bash
cd apps/api
DATABASE_URL=sqlite:////private/tmp/wealth_quant_v1m2_runbook_verify.sqlite uv run alembic upgrade head
uv run python -m app.cli.datahub_daily_bars --fixture-file tests/fixtures/datahub/tushare/daily.json --symbols 600000.SH --start 2026-05-14 --end 2026-05-14 --database-url sqlite:////private/tmp/wealth_quant_v1m2_runbook_verify.sqlite
```

结果：fixture CLI 输出 `records_fetched=1 records_inserted=1 records_updated=0 quality_issues=0`。

迁移闭环验证：

```bash
cd apps/api
DATABASE_URL=sqlite:////private/tmp/wealth_quant_v1m2_closeout_cycle.sqlite uv run alembic upgrade head
DATABASE_URL=sqlite:////private/tmp/wealth_quant_v1m2_closeout_cycle.sqlite uv run alembic downgrade 20260517_0013
DATABASE_URL=sqlite:////private/tmp/wealth_quant_v1m2_closeout_cycle.sqlite uv run alembic upgrade head
```

结果：新库升级到 head、`20260517_0014 -> 20260517_0013` 回退、`20260517_0013 -> 20260517_0014` 升级均通过。

最近一次 V1-M2.5 系统可用性/真实数据入口验证：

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

结果：API targeted pytest 19 passed；API ruff 通过；API mypy 107 source files 通过；Web DataCenter Vitest 1 file / 9 tests passed；Web lint/typecheck/build 通过，build 输出包含 `/data` route；本地 Next dev server `/data` HTTP 200 冒烟通过；`git diff --check` 通过。

## 常用本地命令

启动开发基础设施：

```bash
docker compose -f compose.dev.yml up postgres redis
```

启动 API：

```bash
uv run --project apps/api uvicorn app.main:app --reload
```

启动 Web：

```bash
npm run dev --workspace web
```

生产配置检查：

```bash
docker compose -f compose.prod.yml --env-file .env.production.example config
docker compose -f compose.prod.yml --env-file .env.production.example --profile monitoring config
docker compose -f compose.prod.yml --env-file .env.production.example --profile analytics --profile object-storage config
```

## 重要文件

- `apps/api/app/main.py`：API router 注册。
- `apps/api/app/api/v1/data.py`：V1 DataHub provider、job、quality 和 lineage API。
- `apps/api/app/api/v1/markets.py`：市场、证券和股票画像 API，V1-M2 profile freshness 入口。
- `apps/api/app/services/market.py`：市场/证券查询和股票画像 freshness 汇总。
- `apps/api/app/cli/datahub_daily_bars.py`：V1-M2 DataHub 日 K 同步 CLI。
- `apps/api/app/datahub/jobs/ashare_datasets.py`：V1-M2.5 DataHub A 股证券、交易日历、复权因子和基础财务同步执行器。
- `apps/api/app/datahub/jobs/daily_bars.py`：V1-M2 DataJob 日 K 执行器。
- `apps/api/app/datahub/providers/tushare_provider.py`：V1-M2 TuShare fixture normalizer。
- `apps/api/app/datahub/providers/akshare_provider.py`：V1-M2 AKShare supplemental fixture normalizer。
- `apps/api/app/datahub/validators/daily_bars.py`：V1-M2 日 K 质量规则。
- `apps/api/app/models/market_data.py`：日 K、复权因子和基础财务模型。
- `apps/api/app/core/config.py`：环境配置。
- `apps/api/app/models/datahub.py`：V1 DataHub 健康、任务、质量问题和血缘模型。
- `apps/api/app/schemas/order.py`：订单请求/响应契约。
- `apps/api/app/schemas/broker.py`：券商安全开关契约。
- `apps/api/app/api/v1/brokers.py`：券商状态和安全开关 API。
- `apps/api/app/services/orders.py`：订单审批、提交、模拟成交。
- `apps/api/app/services/broker_safety.py`：券商提交安全门。
- `apps/web/src/lib/api-client.ts`：前端 API client。
- `apps/web/src/features/data/data-center.tsx`：V1 数据中心页面。
- `apps/web/src/app/(main)/data/page.tsx`：数据中心路由页。
- `apps/web/src/features/market/instrument-detail.tsx`：股票画像页，展示日 K、信号、新闻和数据新鲜度。
- `apps/web/src/features/watchlist/watchlist-overview.tsx`：自选股页面，展示条目价格阈值和 profile freshness 摘要。
- `apps/web/src/features/orders/order-center.tsx`：订单中心。
- `apps/web/src/features/review/review-center.tsx`：复盘中心。
- `apps/web/src/features/brokers/broker-status.tsx`：券商状态页。
- `docs/implementation_plan.md`：当前大版本总结。
- `docs/testing.md`：当前验证手册。
- `docs/datahub_v1_m2_runbook.md`：V1-M2 DataHub A 股日 K 运行、验收和排障手册。

## 不要误读为已完成

以下仍属于下一阶段：

- 真实券商 SDK 或 production adapter。
- 真实凭证加密保存和轮换。
- 真实账户、现金、持仓同步。
- 真实订单状态同步。
- 小资金实盘开关运营流程。
- 生产备份 manifest 聚合。
- 系统状态页真实备份结果接入。
- V1-M2 当前 provider fetch 骨架已接入 API/CLI，但尚未做真实外部源联调。
- V1-M2 当前质量规则已可写 DataHub issue，并已接入股票画像/自选股 freshness 展示；尚未完成 issue resolution workflow。

## 下一步建议

1. 如用户明确批准外部 GitHub 上传风险，先 push V1-M2 分支：`git push -u origin codex/v1-m2-ashare-datahub`。
2. 如准备合入主线，先按 `docs/testing.md` 的“V1-M2.5 系统可用性和真实数据入口验收”跑完整验证。
3. V1-M2.5 收口后，进入 V1-M3 前必须先向用户确认；不要自动创建或切换到 V1-M3 分支。
4. 用户确认后，新 milestone 必须新建分支，建议 `codex/v1-m3-cninfo-announcements`。
